"""Firewall: welcher Dienst schützt, welche Ports sind offen und für wen – lesend; Ein/Aus nur über polkit (pkexec) mit Passwort."""
import re
from pathlib import Path

DIENSTE = (("ufw", "ufw.service"), ("firewalld", "firewalld.service"), ("nftables", "nftables.service"))
BEKANNT = {20: "FTP", 21: "FTP", 22: "SSH", 25: "Mail (SMTP)", 53: "DNS", 67: "DHCP", 80: "Web (HTTP)", 111: "RPC", 123: "Zeit (NTP)",
           137: "Windows-Namen", 139: "Windows-Freigabe", 143: "Mail (IMAP)", 443: "Web (HTTPS)", 445: "Windows-Freigabe",
           548: "Mac-Freigabe", 631: "Druckdienst (CUPS)", 1900: "UPnP", 2049: "NFS", 3000: "Entwicklungsserver",
           3306: "MariaDB", 5353: "mDNS (Gerätenamen)", 5432: "PostgreSQL", 5900: "VNC", 6379: "Redis/Valkey",
           8080: "Web (alternativ)", 8443: "Web (HTTPS alternativ)", 11434: "Ollama", 41641: "Tailscale"}
# Nur über localhost erreichbar? Dann geht davon keine Gefahr aus dem Netz aus.


def bereich(adresse: str) -> tuple[str, str]:
    """(Bereich, Text): wer kann diesen Port erreichen?"""
    a = adresse.split("%")[0].strip("[]")
    if a in ("127.0.0.1", "::1") or a.startswith("127."):
        return "lokal", "nur dieser Rechner"
    if a in ("*", "0.0.0.0", "::", ""):
        return "alle", "alle Adressen · die Firewall entscheidet, ob es durchkommt"
    if a.startswith(("224.", "239.", "ff0", "ff1", "ff2")):
        return "multicast", "Namensdienst im Netz (Multicast)"
    return "netz", f"nur das Netz von {a}"


def ports(text: str) -> list[dict]:
    """`ss -H -tulnp` → je Protokoll, Port und Bereich ein Eintrag mit Programm."""
    erg: dict[tuple, dict] = {}
    for z in text.split("\n"):
        f = z.split()
        if len(f) < 5 or f[0] not in ("tcp", "udp"):
            continue
        adresse, _, port = f[4].rpartition(":")
        if not port.isdigit():
            continue
        b, text_ = bereich(adresse)
        prog = re.search(r'\(\("([^"]+)"', z)
        schluessel = (f[0], int(port), b)
        e = erg.setdefault(schluessel, {"protokoll": f[0], "port": int(port), "bereich": b, "wer": text_,
                                        "adresse": adresse.split("%")[0], "programme": [], "dienst": BEKANNT.get(int(port), "")})
        if prog and prog.group(1) not in e["programme"]:
            e["programme"].append(prog.group(1))
    rang = {"alle": 0, "netz": 1, "multicast": 2, "lokal": 3}
    return sorted(erg.values(), key=lambda e: (rang.get(e["bereich"], 9), e["port"], e["protokoll"]))


def dienste(dateien: str, aktiv: dict[str, str]) -> list[dict]:
    """`systemctl list-unit-files` + `is-active` je Dienst."""
    vorhanden = {}
    for z in dateien.split("\n"):
        f = z.split()
        if len(f) >= 2 and f[0].endswith(".service"):
            vorhanden[f[0]] = f[1]
    erg = []
    for name, unit in DIENSTE:
        if unit in vorhanden:
            erg.append({"name": name, "installiert": True, "aktiv": aktiv.get(name, "") == "active",
                        "beim_start": vorhanden[unit] == "enabled"})
        else:
            erg.append({"name": name, "installiert": False, "aktiv": False, "beim_start": False})
    return erg


def regeln_firewalld(text: str) -> str:
    return text.strip()[:4000]


def ufw_eingerichtet(datei: Path = Path("/etc/ufw/ufw.conf")) -> bool:
    """Steht ufw auf „ENABLED=yes"? Das sagt nur, dass es eingeschaltet wurde, nicht dass es gerade läuft."""
    try:
        return re.search(r"^ENABLED=yes\s*$", datei.read_text(), re.M) is not None
    except OSError:
        return False


def stand(run, conf: Path = Path("/etc/ufw/ufw.conf")) -> dict:
    def versuch(*befehl, zeit=8):
        try:
            return run(*befehl, zeit=zeit)
        except Exception:  # noqa: BLE001
            return ""
    aktiv = {}
    for name, unit in DIENSTE:
        aktiv[name] = versuch("systemctl", "is-active", unit, zeit=5).strip()
    d = dienste(versuch("systemctl", "list-unit-files", *[u for _, u in DIENSTE], "--no-legend", "--no-pager"), aktiv)
    p = ports(versuch("ss", "-H", "-tulnp"))
    regeln = regeln_firewalld(versuch("firewall-cmd", "--list-all")) if aktiv.get("firewalld") == "active" else ""
    hinweise = []
    wirksam = [x for x in d if x["aktiv"]]
    offen = [x for x in p if x["bereich"] == "alle"]
    if not wirksam and ufw_eingerichtet(conf):
        hinweise.append("ufw ist zwar eingeschaltet, aber der Dienst läuft nicht (nach einem Neustart wäre der Rechner offen). "
                        "„ufw einschalten“ startet ihn und lässt ihn bei jedem Start laufen.")
    elif not wirksam:
        hinweise.append("Es läuft keine Firewall (ufw, firewalld oder nftables). Wer im Netz ist, erreicht jeden offenen Port.")
    return {"dienste": d, "ports": p, "regeln": regeln, "offen": len(offen), "wirksam": [x["name"] for x in wirksam],
            "hinweise": hinweise, "ufw_schaltbar": any(x["name"] == "ufw" and x["installiert"] for x in d)}


def schalten(an: bool, run) -> str:
    """ufw ein oder aus – ändert das Sicherheitsverhalten des Rechners, deshalb nur mit polkit-Passwortabfrage.
    Dauerhaft: Regeln laden UND den Dienst beim Start einschalten (sonst ist die Firewall nach einem Neustart weg und
    die Anzeige, die den Dienst prüft, sagt „keine Firewall“)."""
    if not isinstance(an, bool):
        raise ValueError("an oder aus, sonst nichts.")
    if an:
        run("pkexec", "sh", "-c", "ufw --force enable && systemctl enable --now ufw.service", zeit=120)
    else:
        run("pkexec", "sh", "-c", "ufw --force disable; systemctl disable --now ufw.service", zeit=120)
    laeuft = run("systemctl", "is-active", "ufw.service", zeit=10).strip() == "active" if an else None
    if an and not laeuft:
        raise ValueError("ufw wurde eingeschaltet, der Dienst startet aber nicht. Mehr dazu: journalctl -u ufw")
    return "ufw ist jetzt " + ("an und startet bei jedem Systemstart" if an else "aus")


def regeln_ufw(run) -> str:
    """Regeln lesen braucht root: ebenfalls über polkit."""
    return run("pkexec", "ufw", "status", "verbose", zeit=120).strip()[:6000]
