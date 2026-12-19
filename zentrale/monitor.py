"""Messwerte für den Systemmonitor im Cockpit. Liest nur /proc und /sys, braucht kein Root.

Raten (Last, Netz, Platten, Prozesse) entstehen aus dem Unterschied zum vorigen Aufruf."""
import os
import re
import threading
import time
from pathlib import Path

SEKTOR = 512
SENSOREN = {"k10temp": "Prozessor", "coretemp": "Prozessor", "amdgpu": "Grafik", "nouveau": "Grafik",
            "nvme": "NVMe", "drivetemp": "Festplatte", "acpitz": "Gehäuse"}
GRENZEN = {"Prozessor": 95, "Grafik": 95, "NVMe": 80, "Festplatte": 55, "Gehäuse": 90}


def _text(datei: Path, sonst: str = "") -> str:
    try:
        return datei.read_text(errors="replace").strip()
    except OSError:
        return sonst


def _zahl(datei: Path) -> int | None:
    try:
        return int(datei.read_text())
    except (OSError, ValueError):
        return None


class Monitor:
    def __init__(self, wurzel="/", uhr=time.monotonic):
        self.wurzel, self.uhr = Path(wurzel), uhr
        self.vorher: dict = {}
        self.schloss = threading.Lock()

    def lesen(self) -> dict:
        with self.schloss:
            jetzt = self.uhr()
            dauer = jetzt - self.vorher.get("zeit", jetzt)
            self.vorher["zeit"] = jetzt
            kerne = self._kerne()
            return {"cpu": self._cpu(kerne), "kerne": kerne, "temperaturen": self._temperaturen(),
                    "speicher": self._speicher(), "netz": self._netz(dauer), "platten": self._platten(dauer),
                    "prozesse": self._prozesse(), "last": _text(self.wurzel / "proc/loadavg").split()[:3],
                    "laufzeit": int(float((_text(self.wurzel / "proc/uptime") or "0").split()[0])),
                    "kernel": _text(self.wurzel / "proc/sys/kernel/osrelease")}

    def _kerne(self) -> list[dict]:
        zeiten = {}
        for z in _text(self.wurzel / "proc/stat").split("\n"):
            if re.match(r"cpu\d+ ", z):
                name, *werte = z.split()
                werte = [int(w) for w in werte[:8]]
                zeiten[int(name[3:])] = (sum(werte) - werte[3] - werte[4], sum(werte))
        alt, self.vorher["kerne"] = self.vorher.get("kerne", {}), zeiten
        liste = []
        for nummer in sorted(zeiten):
            arbeit, gesamt = zeiten[nummer]
            a0, g0 = alt.get(nummer, (arbeit, gesamt))
            khz = _zahl(self.wurzel / f"sys/devices/system/cpu/cpu{nummer}/cpufreq/scaling_cur_freq")
            liste.append({"last": round(100 * (arbeit - a0) / (gesamt - g0)) if gesamt > g0 else 0,
                          "ghz": round(khz / 1_000_000, 2) if khz else None})
        return liste

    def _cpu(self, kerne: list[dict]) -> dict:
        modell = next((z.split(":", 1)[1].strip() for z in _text(self.wurzel / "proc/cpuinfo").split("\n")
                       if z.startswith("model name")), "Prozessor")
        freq = self.wurzel / "sys/devices/system/cpu"
        spitze = _zahl(freq / "cpu0/cpufreq/cpuinfo_max_freq")
        takte = [k["ghz"] for k in kerne if k["ghz"]]
        boost = _zahl(freq / "cpufreq/boost")
        return {"modell": re.sub(r"\s+with Radeon.*$", "", modell),
                "last": round(sum(k["last"] for k in kerne) / len(kerne)) if kerne else 0,
                "ghz": round(sum(takte) / len(takte), 2) if takte else None,
                "max": round(spitze / 1_000_000, 1) if spitze else None,
                "regler": _text(freq / "cpu0/cpufreq/scaling_governor"),
                "boost": None if boost is None else bool(boost)}

    def _temperaturen(self) -> list[dict]:
        liste = []
        for ordner in sorted((self.wurzel / "sys/class/hwmon").glob("hwmon*")):
            name = SENSOREN.get(_text(ordner / "name"))
            wert = _zahl(ordner / "temp1_input")
            if not name or wert is None:
                continue
            krit = _zahl(ordner / "temp1_crit")
            grenze = round(krit / 1000) if krit and 40_000 < krit < 120_000 else GRENZEN[name]
            liste.append({"name": name, "grad": round(wert / 1000), "grenze": grenze})
        return sorted(liste, key=lambda t: list(GRENZEN).index(t["name"]))

    def _speicher(self) -> dict:
        m = {}
        for z in _text(self.wurzel / "proc/meminfo").split("\n"):
            if ":" in z:
                name, rest = z.split(":", 1)
                m[name] = int(rest.split()[0]) * 1024
        gesamt, frei = m.get("MemTotal", 0), m.get("MemAvailable", 0)
        cache = m.get("Buffers", 0) + m.get("Cached", 0) + m.get("SReclaimable", 0)
        return {"gesamt": gesamt, "belegt": gesamt - frei, "cache": min(cache, frei),
                "swap_gesamt": m.get("SwapTotal", 0), "swap": m.get("SwapTotal", 0) - m.get("SwapFree", 0)}

    def _raten(self, art: str, staende: dict, dauer: float) -> list[dict]:
        alt, self.vorher[art] = self.vorher.get(art, {}), staende
        liste = []
        for name, (rein, raus) in sorted(staende.items()):
            r0, a0 = alt.get(name, (rein, raus))
            liste.append({"name": name, "rein": max(0, round((rein - r0) / dauer)) if dauer > 0 else 0,
                          "raus": max(0, round((raus - a0) / dauer)) if dauer > 0 else 0})
        return liste

    def _netz(self, dauer: float) -> list[dict]:
        """Nur echte Netzwerkkarten – Brücken und Container zählten den Verkehr sonst doppelt."""
        staende = {}
        for z in _text(self.wurzel / "proc/net/dev").split("\n"):
            if ":" not in z:
                continue
            name, werte = z.split(":", 1)
            name = name.strip()
            if (self.wurzel / "sys/class/net" / name / "device").exists():
                f = werte.split()
                staende[name] = (int(f[0]), int(f[8]))
        return self._raten("netz", staende, dauer)

    def _platten(self, dauer: float) -> list[dict]:
        staende, modelle = {}, {}
        for z in _text(self.wurzel / "proc/diskstats").split("\n"):
            f = z.split()
            if len(f) < 10:
                continue
            geraet = self.wurzel / "sys/block" / f[2]
            if (geraet / "device").exists():  # ganze Platten, keine Partitionen und kein zram
                staende[f[2]] = (int(f[5]) * SEKTOR, int(f[9]) * SEKTOR)
                modelle[f[2]] = _text(geraet / "device/model")
        return [{**p, "modell": modelle[p["name"]]} for p in self._raten("platten", staende, dauer)]

    def _prozesse(self) -> dict:
        takt = sum(v[1] for v in self.vorher.get("kerne", {}).values())
        d_takt = takt - self.vorher.get("takt", takt)
        self.vorher["takt"] = takt
        seite = os.sysconf("SC_PAGE_SIZE")
        zeiten, gruppen = {}, {}
        for ordner in (self.wurzel / "proc").iterdir():
            if not ordner.name.isdigit():
                continue
            roh = _text(ordner / "stat")
            if ")" not in roh:
                continue
            name = roh[roh.index("(") + 1:roh.rindex(")")]
            f = roh[roh.rindex(")") + 2:].split()
            zeit, ram = int(f[11]) + int(f[12]), int(f[21]) * seite
            zeiten[ordner.name] = zeit
            g = gruppen.setdefault(name, {"name": name, "anzahl": 0, "cpu": 0, "ram": 0})
            g["anzahl"] += 1
            g["ram"] += ram
            g["cpu"] += max(0, zeit - self.vorher.get("prozesse", {}).get(ordner.name, zeit))
        self.vorher["prozesse"] = zeiten
        for g in gruppen.values():
            g["cpu"] = round(100 * g["cpu"] / d_takt, 1) if d_takt > 0 else 0
        return {"cpu": sorted((g for g in gruppen.values() if g["cpu"] > 0), key=lambda g: -g["cpu"])[:8],
                "ram": sorted(gruppen.values(), key=lambda g: -g["ram"])[:8]}
