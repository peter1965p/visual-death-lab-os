#!/usr/bin/env python3
"""Erzeugt das Symbolthema „visualdeath“: die Systemsymbole der Leiste (aus breeze-dark) in Blau und Orange.
Alles andere erbt es von breeze-dark. Ergebnis liegt im Repo; neu erzeugen nur nach Änderungen an diesem Skript."""
import re
import shutil
from pathlib import Path

QUELLE = Path("/usr/share/icons/breeze-dark")
ZIEL = Path(__file__).resolve().parent.parent / "overlay/usr/share/icons/visualdeath"
MUSTER = re.compile(r"^(klipper|edit-paste|audio-volume|audio-headphones|audio-headset|microphone-sensitivity|network-wired|network-wireless|"
                    r"network-offline|network-mobile|video-display-brightness|brightness-|device-notifier|user-desktop|battery|bluetooth|"
                    r"preferences-system-bluetooth|input-keyboard|media-removable|drive-removable|applications-(office|utilities|development|graphics|internet|multimedia|system|games|education|other)(-symbolic)?$)")
VERLAUF = ('<defs><linearGradient id="vd" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{m}" y2="{m}">'
           '<stop offset="0.25" stop-color="#2f7df6"/><stop offset="0.75" stop-color="#ff8a1f"/></linearGradient></defs>')


def faerben(svg: str) -> str:
    m = re.search(r'viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+)', svg)
    groesse = m.group(1) if m else (re.search(r'<svg[^>]*?\bwidth="([\d.]+)', svg) or [0, "22"])[1]
    svg = re.sub(r"<style[^>]*>.*?</style>", "", svg, flags=re.S)

    def tag(m):  # je Element genau eine Füllfarbe; Warnfarben bleiben Warnfarben
        e = m.group(0)
        k = re.search(r'\sclass="ColorScheme-(\w+)"', e)
        if k:
            farbe = {"Text": "url(#vd)", "NegativeText": "#ff3b30", "NeutralText": "#ffb000", "PositiveText": "#2ecc71"}.get(k.group(1), "url(#vd)")
            e = e.replace(k.group(0), "")
            e = re.sub(r'\sfill="currentColor"', "", e)
            e = re.sub(r"fill:\s*currentColor;?", "", e)
            if not re.search(r'\sfill="|fill:', e):
                e = re.sub(r"^<([\w:]+)", lambda n: f'<{n.group(1)} fill="{farbe}"', e)
        return e.replace("currentColor", "url(#vd)")

    svg = re.sub(r"<[\w:]+\b[^<>]*>", tag, svg)
    return re.sub(r"(<svg[^>]*>)", lambda t: t.group(1) + VERLAUF.format(m=groesse), svg, count=1)


shutil.rmtree(ZIEL, ignore_errors=True)
ordner = set()
for datei in sorted(QUELLE.glob("*/*/*.svg")):
    if not MUSTER.match(datei.stem) or not (datei.parts[-2] in ("16", "22", "24", "32") or (datei.stem.startswith("applications-") and datei.parts[-2].isdigit())):
        continue
    text = datei.resolve().read_text()
    if "ColorScheme-Text" not in text:
        continue
    ziel = ZIEL / datei.relative_to(QUELLE)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(faerben(text))
    ordner.add(ziel.parent.relative_to(ZIEL).as_posix())
kopf = f"[Icon Theme]\nName=Visual Death\nInherits=breeze-dark,hicolor\nDirectories={','.join(sorted(ordner))}\nFollowsColorScheme=false\n"
(ZIEL / "index.theme").write_text(kopf + "".join(f"\n[{o}]\nSize={o.split('/')[1]}\nType=Fixed\n" for o in sorted(ordner)))
print(len(list(ZIEL.glob("*/*/*.svg"))), "Symbole")
