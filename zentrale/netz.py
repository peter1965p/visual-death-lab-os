"""Netzwerkverbindungen im Cockpit: ansehen und IPv4 einstellen, alles über NetworkManager.

Übernommen wird mit „device reapply“, die Verbindung bleibt dabei oben (wichtig für Brücken mit VMs dahinter).
Jede Änderung liefert ihren Rückweg mit; WLAN-Passwörter gibt man im Terminal direkt bei nmcli ein."""
import ipaddress
import re

from fehler import Fehler

ARTEN = {"802-3-ethernet": "Kabel", "802-11-wireless": "WLAN", "bridge": "Brücke", "vpn": "VPN",
         "wireguard": "WireGuard", "gsm": "Mobilfunk"}
FREMD = re.compile(r"(docker|virbr|veth|tap|tun|lo$)")  # verwalten andere Programme
FELDER = ("ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns")


def _felder(zeile: str) -> list[str]:
    return [f.replace("\x00", ":") for f in zeile.replace("\\:", "\x00").split(":")]


class Netz:
    def __init__(self, run, oeffnen):
        self.run, self.oeffnen = run, oeffnen

    def _ip4(self, uuid: str) -> list[str]:
        zeilen = self.run("nmcli", "-g", ",".join(FELDER), "connection", "show", uuid).split("\n")
        return [z.replace("\\:", ":").replace(" ", "") for z in (zeilen + [""] * 4)[:4]]

    def _verbindungen(self) -> list[dict]:
        liste = []
        for z in self.run("nmcli", "-t", "-f", "NAME,UUID,TYPE,DEVICE,AUTOCONNECT", "connection", "show").split("\n"):
            f = _felder(z)
            if len(f) == 5 and f[2] in ARTEN and not FREMD.match(f[3]):
                liste.append({"name": f[0], "id": f[1], "art": ARTEN[f[2]], "karte": f[3], "auto": f[4] == "yes"})
        return liste

    def lesen(self) -> dict:
        liste = self._verbindungen()
        for v in liste:
            teil = self.run("nmcli", "-g", "connection.master", "connection", "show", v["id"]).strip()
            v["teil_von"] = teil
            if teil:
                continue
            methode, adressen, tor, dns = self._ip4(v["id"])
            v.update(methode=methode, adresse=adressen, gateway=tor, dns=dns)
            if v["karte"]:
                jetzt = self.run("nmcli", "-g", "IP4.ADDRESS,IP4.GATEWAY", "device", "show", v["karte"], gut=(0, 10))
                zeilen = (jetzt.split("\n") + ["", ""])[:2]
                v["jetzt"], v["jetzt_gateway"] = zeilen[0].replace(" | ", ", "), zeilen[1]
        wlan, funde = None, []
        if re.search(r":wifi$", self.run("nmcli", "-t", "-f", "DEVICE,TYPE", "device"), re.M):
            wlan = self.run("nmcli", "radio", "wifi").strip() == "enabled"
            gesehen = set()
            for z in self.run("nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", gut=(0, 10)).split("\n"):
                f = _felder(z)
                if len(f) == 3 and f[0] and f[0] not in gesehen:
                    gesehen.add(f[0])
                    funde.append({"ssid": f[0], "staerke": int(f[1] or 0), "offen": not f[2]})
        return {"verbindungen": liste, "wlan": wlan, "funde": funde[:20]}

    def _finden(self, uuid: str) -> dict:
        v = next((v for v in self._verbindungen() if v["id"] == uuid), None)
        if v is None:
            raise Fehler("Diese Verbindung gibt es nicht.")
        return v

    def _anwenden(self, v: dict, werte: list[str]) -> None:
        self.run("nmcli", "connection", "modify", v["id"], *[x for paar in zip(FELDER, werte) for x in paar])
        if v["karte"]:
            self.run("nmcli", "device", "reapply", v["karte"])

    def adresse_pruefen(self, wert) -> list[str]:
        if not isinstance(wert, dict) or wert.get("methode") not in ("auto", "manual"):
            raise Fehler("Bitte „automatisch“ oder „fest“ wählen.")
        if wert["methode"] == "auto":
            return ["auto", "", "", ""]
        try:
            adresse, tor = str(wert.get("adresse", "")).strip(), str(wert.get("gateway", "")).strip()
            if "/" not in adresse:
                raise ValueError
            ipaddress.IPv4Interface(adresse)
            if tor:
                ipaddress.IPv4Address(tor)
            dns = [str(ipaddress.IPv4Address(d)) for d in re.split(r"[,\s]+", str(wert.get("dns", "")).strip()) if d]
        except ValueError as e:
            raise Fehler("Adresse mit Länge angeben (z. B. 192.168.1.20/24), Gateway und DNS als IP.") from e
        return ["manual", adresse, tor, ",".join(dns)]

    def ip_aendern(self, uuid: str, wert):
        """Stellt um und gibt den Rückweg als Funktion zurück."""
        v, neu = self._finden(uuid), self.adresse_pruefen(wert)
        alt = self._ip4(uuid)

        def zurueck():
            self._anwenden(v, alt)

        try:
            self._anwenden(v, neu)
        except Fehler:
            zurueck()
            raise
        return zurueck

    def setzen(self, was: str, wert, uuid: str):
        if was == "suchen":
            return self.run("nmcli", "device", "wifi", "rescan", gut=(0, 1, 10))
        if was == "wlan_verbinden":
            if uuid not in [f["ssid"] for f in self.lesen()["funde"]]:
                raise Fehler("Dieses WLAN wird gerade nicht gesehen.")
            return self.oeffnen(["konsole", "--nofork", "--hold", "-e", "nmcli", "--ask", "device", "wifi", "connect", uuid])
        v = self._finden(uuid)
        if was == "auto":
            self.run("nmcli", "connection", "modify", uuid, "connection.autoconnect", "yes" if wert else "no")
        elif was == "verbinden":
            self.run("nmcli", "connection", "up" if wert else "down", uuid)
        elif was == "loeschen" and not v["karte"]:
            self.run("nmcli", "connection", "delete", uuid)
        else:
            raise Fehler("Unbekannte Einstellung.")
