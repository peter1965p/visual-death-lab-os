"""Gäste eines Proxmox-Hosts: Liste, Auslastung, Start/Stopp.

Weg: SSH (Eintrag in ~/.ssh/config, Schlüssel ohne Passwortabfrage). Ein kleines Skript auf dem Host gibt NUR Name, Art,
Zustand, Auslastung, Adresse und Brücke zurück; aus den Konfigurationsdateien wird nichts anderes gelesen."""
import json
import re
import subprocess
import threading
import time

SKRIPT = r'''import json, re, subprocess
def lauf(*b): return subprocess.run(b, capture_output=True, text=True, timeout=15)
r = lauf("pvesh", "get", "/cluster/resources", "--type", "vm", "--output-format", "json")
r.check_returncode()
aus = []
for g in json.loads(r.stdout):
    art, nr = g.get("type"), int(g.get("vmid", 0))
    if art not in ("lxc", "qemu") or g.get("template"):
        continue
    e = {k: g.get(k) for k in ("vmid", "type", "name", "status", "cpu", "maxcpu", "mem", "maxmem")}
    try:
        kopf = open("/etc/pve/%s/%d.conf" % ("lxc" if art == "lxc" else "qemu-server", nr)).read().split("\n[")[0]
    except OSError:
        kopf = ""
    netz = next((z for z in kopf.split("\n") if z.startswith("net0:")), "")
    m = re.search(r"\bbridge=([\w.-]+)", netz)
    e["bruecke"] = m.group(1) if m else ""
    m = re.search(r"\bip=([\d.]+)/", netz)
    e["ip"] = m.group(1) if m else ""
    if not e["ip"] and art == "lxc" and g.get("status") == "running":
        # Docker im Container bringt eigene 172er-Adressen mit, die niemand erreichen kann
        alle = [a for a in lauf("lxc-info", "-n", str(nr), "-iH").stdout.split() if "." in a]
        e["ip"] = next((a for a in alle if not a.startswith(("172.17.", "172.18."))), "")
    aus.append(e)
print(json.dumps(aus))
'''
ZIEL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,59}")
BEFEHL = {"start": "start", "stopp": "shutdown", "neustart": "reboot"}


def sauber(text) -> str:
    return re.sub(r"[^\w .-]", "", str(text or ""))[:60]


def pruefen(roh: str) -> list[dict]:
    """JSON vom Host → Zeilen der Übersicht; alles Unbekannte fällt weg."""
    try:
        daten = json.loads(roh)
        assert isinstance(daten, list)
    except (ValueError, AssertionError) as e:
        raise ValueError("Proxmox hat keine lesbare Gästeliste geliefert.") from e
    aus = []
    for g in daten[:500]:
        try:
            nr, art, laeuft = int(g["vmid"]), g["type"], g["status"] == "running"
            if art not in ("lxc", "qemu") or not 100 <= nr <= 999999999:
                continue
            kerne = int(g.get("maxcpu") or 0)
            aus.append({"id": f"pve:{nr}", "name": sauber(g.get("name")) or str(nr), "art": "Container" if art == "lxc" else "VM",
                        "laeuft": laeuft, "cpu": max(0.0, min(100.0, float(g.get("cpu") or 0) * 100)) if laeuft else None,
                        "ram": int(g.get("mem") or 0) if laeuft else 0, "ram_max": int(g.get("maxmem") or 0),
                        "ip": str(g.get("ip") or "") if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", str(g.get("ip") or "")) else "",
                        "netze": [sauber(g["bruecke"])] if g.get("bruecke") else [],
                        "info": f"Proxmox · {'CT' if art == 'lxc' else 'VM'} {nr} · {kerne} vCPU", "fern": True})
        except (KeyError, ValueError, TypeError):
            continue
    return aus


class Gaeste:
    aktionen = BEFEHL

    def __init__(self, ziel, run=None, takt: int = 8, jetzt=time.monotonic):
        self.ziel, self.run, self.takt, self.jetzt = ziel, run, takt, jetzt
        self._stand = None  # (Zeit, Ziel, Liste oder Fehler)
        self.schloss = threading.Lock()

    def _ssh(self, *befehl, eingabe=None, zeit=40) -> str:
        ziel = self.ziel()
        if not ZIEL.fullmatch(ziel or ""):
            raise ValueError("Proxmox: SSH-Name in den Einstellungen prüfen.")
        try:
            r = (self.run or subprocess.run)(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", ziel, *befehl],
                                             input=eingabe, capture_output=True, text=True, timeout=zeit)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValueError("Proxmox ist nicht erreichbar.") from e
        if r.returncode:
            raise ValueError("Proxmox ist nicht erreichbar (SSH) oder hat den Befehl abgelehnt.")
        return r.stdout

    def gaeste(self) -> list[dict]:
        """Höchstens alle `takt` Sekunden neu fragen, auch bei Fehlern."""
        ziel = self.ziel()
        if not ziel:
            return []
        with self.schloss:
            if not self._stand or self._stand[1] != ziel or self.jetzt() - self._stand[0] >= self.takt:
                try:
                    wert = pruefen(self._ssh("python3 -", eingabe=SKRIPT))
                except ValueError as e:
                    wert = e
                self._stand = (self.jetzt(), ziel, wert)
            wert = self._stand[2]
        if isinstance(wert, Exception):
            raise ValueError(str(wert))
        return [dict(g) for g in wert]

    def aktion(self, nummer: str, aktion: str):
        g = next((g for g in self.gaeste() if g["id"] == f"pve:{nummer}"), None)
        if g is None or aktion not in BEFEHL:
            raise ValueError("Diesen Gast oder diese Aktion gibt es nicht.")
        werkzeug = "pct" if g["art"] == "Container" else "qm"
        try:
            self._ssh(f"{werkzeug} {BEFEHL[aktion]} {int(nummer)}", zeit=120)
        finally:
            self._stand = None
