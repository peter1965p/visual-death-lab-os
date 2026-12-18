"""Erreichbarkeit prüfen: Ping auf Geräte, die HomeNet im eigenen Netz kennt.

Es wird nur gepingt, was in der aktuellen Karte steht (Geräte und der Router) – HomeNet ist kein Pinger für beliebige Ziele.
Der Aufruf ist fest (`ping -n -c … -W … <Adresse>`), die Adresse wird als private IPv4 geprüft."""
import ipaddress
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor


class PruefFehler(ValueError):
    pass


def adresse(ip, erlaubt) -> str:
    try:
        a = ipaddress.IPv4Address(str(ip))
    except ValueError as e:
        raise PruefFehler("Das ist keine IPv4-Adresse.") from e
    if not a.is_private or a.is_loopback or str(a) not in erlaubt:
        raise PruefFehler("Diese Adresse gehört nicht zu den bekannten Geräten im eigenen Netz.")
    return str(a)


def _ping(ip: str, anzahl: int, warte: int, run, zeit: int) -> str:
    try:
        r = run(["ping", "-n", "-c", str(anzahl), "-W", str(warte), "-i", "0.25" if anzahl > 1 else "1", ip], capture_output=True, text=True, timeout=zeit,
                env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    except FileNotFoundError as e:
        raise PruefFehler("ping ist nicht installiert.") from e
    except subprocess.TimeoutExpired:
        return ""
    return r.stdout or ""


def lesen(text: str) -> dict:
    """Ergebnis eines Ping-Laufs: Verlust in Prozent und Laufzeiten in ms (None, wenn nichts ankam)."""
    v = re.search(r"(\d+(?:\.\d+)?)% packet loss", text)
    t = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/", text)
    verlust = round(float(v.group(1))) if v else 100
    zeiten = [float(x) for x in t.groups()] if t else [None, None, None]
    return {"ok": verlust < 100, "verlust": verlust, "min": zeiten[0], "avg": zeiten[1], "max": zeiten[2]}


def ping(ip, erlaubt, run=subprocess.run) -> dict:
    """Vier Pings an ein Gerät: Verlust und Laufzeit (min/Ø/max)."""
    ip = adresse(ip, erlaubt)
    return {"ip": ip, **lesen(_ping(ip, 4, 1, run, 8))}


def alle(ips, erlaubt, run=subprocess.run) -> dict:
    """Ein Ping an jedes bekannte Gerät, gleichzeitig: {ip: {ok, ms}}."""
    liste = sorted({adresse(i, erlaubt) for i in ips})

    def eins(ip):
        r = lesen(_ping(ip, 1, 1, run, 4))
        return ip, {"ok": r["ok"], "ms": r["avg"]}
    with ThreadPoolExecutor(max_workers=16) as pool:
        return dict(pool.map(eins, liste))
