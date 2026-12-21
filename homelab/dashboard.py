"""Geräteliste vom eigenen Dashboard lesen (Verbindungsart, Geschwindigkeit, System, Anzeigename aus der FRITZ!Box).

Der Weg ist der, den der Rechner ohnehin zum Dashboard-Container hat: SSH auf den Proxmox-Host (Eintrag in ~/.ssh/config,
Schlüssel ohne Passwortabfrage), dort `pct exec <Container> -- python -`. Das kleine Skript läuft im Container, benutzt dessen
vorhandene Konfiguration und gibt NUR die Geräteliste als JSON zurück. Zugangsdaten verlassen den Container nie und stehen
weder hier noch in den Einstellungen. Nur lesend. Standardmäßig aus; ssh-Ziel und Container-Nummer stehen in den Einstellungen."""
import ipaddress
import json
import re
import subprocess

SKRIPT = '''import asyncio, json, re, sys
sys.path.insert(0, "/opt/dashboard/app")
import httpx
import app

async def main():
    async with httpx.AsyncClient(timeout=8, verify=False) as c:
        await app.geraete_liste(c)  # stößt die Hintergrundprüfung (System, Proxmox-Gäste) an ...
        lauf = app.erkennung._laeuft
        if lauf is not None:
            try:
                await asyncio.wait_for(asyncio.shield(lauf), 15)
            except Exception:
                pass
        liste = await app.geraete_liste(c)  # ... und liest danach das Ergebnis
    gaeste = {m: list(w) for m, w in app.erkennung._pve.items()}  # Proxmox: MAC -> (System, "CT 101 name")
    mobil = ""  # Mobilrufnummer der Box (Nummer vom Typ eGSM); ohne Mobilfunk-Telefonie bleibt es leer
    try:
        async with httpx.AsyncClient(timeout=8, verify=False) as c2:
            n = await app.soap(c2, "X_VoIP:1", "X_AVM-DE_GetNumbers")
        for it in re.findall(r"<Item>(.*?)</Item>", n.get("NewNumberList") or "", re.S):
            t = re.search(r"<Type>([^<]*)", it)
            z = re.search(r"<Number>([^<]*)", it)
            if t and z and t.group(1).strip().lower() == "egsm":
                mobil = z.group(1).strip()
                break
    except Exception:
        pass
    print(json.dumps({"geraete": liste, "gaeste": gaeste, "mobil": mobil}, ensure_ascii=False))
asyncio.run(main())
'''
MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}")
NUMMER = re.compile(r"\+?[0-9][0-9 ()/-]{4,24}")


class Liste(list):
    """Die Geräteliste; `mobil` ist die Mobilrufnummer der FRITZ!Box (leer, wenn es keine gibt)."""
    mobil = ""


def pruefen(roh: str) -> list[dict]:
    """JSON → nur bekannte, bereinigte Felder je Gerät. Alles andere (auch unerwartete Zusatzfelder) fällt weg."""
    try:
        daten = json.loads(roh)
    except ValueError as e:
        raise ValueError("Das Dashboard hat keine lesbare Geräteliste geliefert.") from e
    gaeste = daten.get("gaeste") if isinstance(daten, dict) else None
    liste = daten.get("geraete") if isinstance(daten, dict) else daten
    if not isinstance(liste, list):
        raise ValueError("Das Dashboard hat keine lesbare Geräteliste geliefert.")
    aus = []
    for e in liste[:500]:
        try:
            mac, ip = str(e["mac"]).lower().replace("-", ":"), str(e["ip"])
            ipaddress.IPv4Address(ip)
            if not MAC.fullmatch(mac):
                continue
            speed = str(e.get("speed", "0"))
            port = str(e.get("port", "0"))
            aus.append({
                "mac": mac, "ip": ip, "online": bool(e.get("online")),
                "name": re.sub(r"[\x00-\x1f]", "", str(e.get("anzeige") or e.get("name") or ""))[:60],
                "art": e.get("art") if e.get("art") in ("802.11", "Ethernet") else "",
                "port": int(port) if port.isdigit() and int(port) < 100 else 0,
                "speed": int(speed) if speed.isdigit() and int(speed) < 100000 else 0,
                "system": re.sub(r"[\x00-\x1f]", "", str(e.get("system") or ""))[:60],
                "gast_name": re.sub(r"[^\w .-]", "", str(e.get("gast_name") or ""))[:60],
                "gast": bool(e.get("gast")), "gesperrt": bool(e.get("gesperrt")),
            })
        except (KeyError, ValueError, TypeError):
            continue
    # Proxmox-Gäste, die die FRITZ!Box nicht kennt (feste Adresse, nie Verkehr über die Box): nur über die MAC zuzuordnen
    bekannt = {e["mac"] for e in aus}
    for mac, w in list(gaeste.items() if isinstance(gaeste, dict) else [])[:500]:
        try:
            mac = str(mac).lower().replace("-", ":")
            system, wer = str(w[0]), str(w[1])
        except (IndexError, TypeError):
            continue
        g = re.fullmatch(r"(CT|VM) (\d{3,9}) ([\w .-]{1,50})", wer)
        if MAC.fullmatch(mac) and mac not in bekannt and g:
            aus.append({"mac": mac, "ip": "", "online": False, "name": g.group(3), "art": "", "port": 0, "speed": 0, "system": re.sub(r"[^\w .-]", "", system)[:60],
                        "gast_name": wer, "gast": False, "gesperrt": False})
    erg = Liste(aus)
    mobil = str(daten.get("mobil") or "").strip() if isinstance(daten, dict) else ""
    erg.mobil = mobil if NUMMER.fullmatch(mobil) else ""
    return erg


def verbindung(e: dict) -> str:
    """„WLAN · 72 Mbit/s“, „LAN 4 · 1000 Mbit/s“ – leer, wenn das Gerät nicht verbunden ist."""
    if not e.get("online") or not e.get("art"):
        return ""
    ziel = "WLAN" if e["art"] == "802.11" else f"LAN {e['port']}" if e.get("port") else "LAN"
    return f"{ziel} · {e['speed']} Mbit/s" if e.get("speed") else ziel


def lesen(ssh: str, container: int, run=None, zeit: int = 40) -> list[dict]:
    """Holt die Liste. `ssh` ist ein Eintrag aus ~/.ssh/config (kein Optionsanfang), `container` die Nummer des Dashboard-Containers."""
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,59}", ssh or "") or not isinstance(container, int) or isinstance(container, bool) or not 100 <= container <= 999999999:
        raise ValueError("Dashboard-Zugang: SSH-Name und Container-Nummer prüfen.")
    befehl = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", ssh, f"pct exec {container} -- /opt/dashboard/venv/bin/python -"]
    try:
        r = (run or subprocess.run)(befehl, input=SKRIPT, capture_output=True, text=True, timeout=zeit)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError("Das Dashboard ist nicht erreichbar.") from e
    if r.returncode:
        raise ValueError("Das Dashboard ist nicht erreichbar (SSH oder Container).")
    return pruefen(r.stdout)
