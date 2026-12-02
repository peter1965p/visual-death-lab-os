"""Router und Internetanschluss erkennen: Standardgateway, dann UPnP (nur lesend). Eigene Angabe geht immer vor."""
import json
import re
import socket
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ARTEN = ["Glasfaser", "DSL", "Kabel", "LTE / 5G", "T1 / Standleitung", "Satellit", "Sonstiges"]
EINSTELLUNG = Path.home() / ".config" / "visual-death-homelab" / "router.json"
GRENZE = 200_000
# Übliche Adressen der Gerätebeschreibung, falls die Suche per Rundruf nichts liefert (Firewall, Brücke)
BEKANNT = ("http://{}:49000/igddesc.xml", "http://{}:5000/rootDesc.xml", "http://{}:1900/igd.xml")


def gateway(routen: str | None = None) -> tuple[str, str]:
    """(Adresse, Netzwerkkarte) der Standardroute aus /proc/net/route."""
    text = Path("/proc/net/route").read_text() if routen is None else routen
    beste = None
    for z in text.split("\n")[1:]:
        f = z.split()
        if len(f) > 7 and f[1] == "00000000" and f[7] == "00000000":
            kandidat = (int(f[6]), socket.inet_ntoa(bytes.fromhex(f[2])[::-1]), f[0])
            beste = min(beste or kandidat, kandidat)
    return (beste[1], beste[2]) if beste else ("", "")


def suchen(ziel: str, dauer: float = 2.5) -> list[str]:
    """SSDP-Suche; es zählen nur Antworten des Gateways selbst, die auf das Gateway zeigen."""
    adressen = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.5)
        for art in ("urn:schemas-upnp-org:device:InternetGatewayDevice:1", "urn:schemas-upnp-org:device:InternetGatewayDevice:2"):
            nachricht = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: {art}\r\n\r\n'
            s.sendto(nachricht.encode(), ("239.255.255.250", 1900))
        ende = time.monotonic() + dauer
        while time.monotonic() < ende:
            try:
                daten, absender = s.recvfrom(4096)
            except TimeoutError:
                continue
            m = re.search(r"(?im)^location:\s*(\S+)", daten.decode(errors="replace"))
            if absender[0] == ziel and m and erlaubt(m.group(1), ziel) and m.group(1) not in adressen:
                adressen.append(m.group(1))
    return adressen


def erlaubt(url: str, ziel: str) -> bool:
    teile = urlsplit(url)
    return teile.scheme == "http" and teile.hostname == ziel


class _KeineUmleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def holen(url: str, koerper: bytes | None = None, kopf: dict | None = None) -> bytes:
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}), _KeineUmleitung)
    with oeffner.open(urllib.request.Request(url, data=koerper, headers=kopf or {}), timeout=4) as a:
        return a.read(GRENZE)


def _xml(roh: bytes):
    if b"<!DOCTYPE" in roh or b"<!ENTITY" in roh:
        raise ValueError("unerwartetes XML")
    wurzel = ET.fromstring(roh)
    for e in wurzel.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]
    return wurzel


def beschreibung(url: str, ziel: str, hole=holen) -> dict:
    wurzel = _xml(hole(url))
    geraet = wurzel.find("device")
    info = {"modell": (geraet.findtext("modelName") or geraet.findtext("friendlyName") or "").strip()[:80],
            "hersteller": (geraet.findtext("manufacturer") or "").strip()[:60]}
    for dienst in wurzel.iter("service"):
        art = dienst.findtext("serviceType") or ""
        if "WANCommonInterfaceConfig" not in art:
            continue
        steuer = urljoin(url, dienst.findtext("controlURL") or "")
        if not erlaubt(steuer, ziel):
            continue
        rumpf = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                 's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                 f'<u:GetCommonLinkProperties xmlns:u="{art}"/></s:Body></s:Envelope>')
        a = _xml(hole(steuer, rumpf.encode(), {"Content-Type": 'text/xml; charset="utf-8"',
                                               "SOAPAction": f'"{art}#GetCommonLinkProperties"'}))
        info["zugang"] = (next((e.text for e in a.iter("NewWANAccessType")), "") or "").strip()[:30]
        for schluessel, feld in (("down", "NewLayer1DownstreamMaxBitRate"), ("up", "NewLayer1UpstreamMaxBitRate")):
            wert = next((e.text for e in a.iter(feld)), "")
            info[schluessel] = round(int(wert) / 1e6, 1) if str(wert).isdigit() else None
        break
    return info


def raten(modell: str, zugang: str, karte: str) -> tuple[str, bool]:
    """(Anschlussart, sicher?) – Modellname und Netzwerkkarte sagen oft mehr als die UPnP-Angabe."""
    m = modell.lower()
    if karte.startswith(("wwan", "wwp")) or re.search(r"\b(lte|5g)\b|speedport.*(lte|5g)", m):
        return "LTE / 5G", True
    if re.search(r"fib(er|re)|glasfaser|gpon|xgs", m):
        return "Glasfaser", True
    if re.search(r"cable|kabel|docsis|fritz!box 6[5-6]\d\d", m):
        return "Kabel", True
    z = zugang.lower()
    if z == "dsl":
        return "DSL", True
    if z == "cable":
        return "Kabel", True
    if z in ("t1", "e1", "leased line"):
        return "T1 / Standleitung", True
    if "starlink" in m:
        return "Satellit", True
    return "Sonstiges", False  # „Ethernet“ kann Glasfaser, ein Modem davor oder alles Mögliche sein


def eigene() -> dict:
    try:
        return json.loads(EINSTELLUNG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def setzen(art: str) -> None:
    if art and art not in ARTEN:
        raise ValueError("Unbekannte Anschlussart.")
    EINSTELLUNG.parent.mkdir(parents=True, exist_ok=True)
    EINSTELLUNG.write_text(json.dumps({"art": art} if art else {}), encoding="utf-8")


def erkennen(finde=suchen, hole=holen, weg=gateway) -> dict:
    ziel, karte = weg()
    info = {"gateway": ziel, "karte": karte, "modell": "", "hersteller": "", "zugang": "", "down": None, "up": None}
    if ziel:
        try:
            gefunden = finde(ziel)[:3]
        except OSError:
            gefunden = []
        for url in [*gefunden, *(b.format(ziel) for b in BEKANNT)]:
            try:
                info.update(beschreibung(url, ziel, hole))
            except (OSError, ValueError, ET.ParseError, AttributeError):
                continue
            if info["zugang"]:
                break
    erkannt, sicher = raten(info["modell"], info["zugang"], karte)
    gewaehlt = eigene().get("art")
    info.update(art=gewaehlt or erkannt, erkannt=erkannt, sicher=bool(gewaehlt) or sicher, von_hand=bool(gewaehlt), arten=ARTEN)
    return info
