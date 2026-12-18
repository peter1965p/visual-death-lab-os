#!/usr/bin/env python3
"""Erzeugt Farbschemata, Hintergrundbild und Boot-Logo aus den DB-Studio-Farben in die Overlay-Ordner."""
import shutil
import subprocess
from pathlib import Path

W = Path(__file__).resolve().parent.parent
O = W / "overlay"
DUNKEL = dict(bg="1a1c22", seite="1c1e24", karte="252833", feld="1d1f26", rand="383b47", text="e7e8ec", dim="9a9eab",
              akzent="f5a623", aktiv="2c303b", blau="5aa0e6", ok="3ecf8e", fehler="f0716a", auf="1a1c22")
HELL = dict(bg="f4f5f7", seite="ebedf1", karte="ffffff", feld="f7f8fa", rand="d5d8df", text="1f2229", dim="5f6470",
            akzent="b86e00", aktiv="dcdfe6", blau="1f5fa8", ok="116b43", fehler="b3261e", auf="ffffff")


def rgb(h):
    return ",".join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))


def schema(name, titel, f):
    teile = []

    def gruppe(g, hg, wechsel, text=None):
        werte = dict(BackgroundNormal=hg, BackgroundAlternate=wechsel, ForegroundNormal=text or f["text"],
                     ForegroundInactive=f["dim"], ForegroundActive=f["akzent"], ForegroundLink=f["blau"],
                     ForegroundVisited=f["blau"], ForegroundNegative=f["fehler"], ForegroundNeutral=f["akzent"],
                     ForegroundPositive=f["ok"], DecorationFocus=f["akzent"], DecorationHover=f["blau"])
        teile.append(f"[{g}]\n" + "".join(f"{k}={rgb(v)}\n" for k, v in werte.items()))

    gruppe("Colors:Window", f["bg"], f["seite"])
    gruppe("Colors:View", f["feld"], f["karte"])
    gruppe("Colors:Button", f["karte"], f["aktiv"])
    gruppe("Colors:Selection", f["akzent"], f["akzent"], f["auf"])
    gruppe("Colors:Tooltip", f["karte"], f["seite"])
    gruppe("Colors:Header", f["seite"], f["bg"])
    gruppe("Colors:Complementary", f["seite"], f["bg"])
    teile.append(f"[General]\nColorScheme={name}\nName={titel}\n")
    teile.append(f"[WM]\nactiveBackground={rgb(f['seite'])}\nactiveForeground={rgb(f['text'])}\n"
                 f"inactiveBackground={rgb(f['bg'])}\ninactiveForeground={rgb(f['dim'])}\n")
    ziel = O / "usr/share/color-schemes" / f"{name}.colors"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text("\n".join(teile))


def magick(*a):
    subprocess.run(["magick", *map(str, a)], check=True)


def anmeldung():
    """Vorgaben für den Anmeldebildschirm (COSMIC-Greeter): Er liest sie je Benutzer, deshalb kommen sie nach /etc/skel."""
    def srgb(h, alpha=False):
        teile = [f"    {n}: {int(h[i:i + 2], 16) / 255:.7f}," for n, i in (("red", 0), ("green", 2), ("blue", 4))]
        return "Some((\n" + "\n".join(teile + (["    alpha: 1.0,"] if alpha else [])) + "\n))\n"

    skel = O / "etc/skel"
    builder = skel / ".config/cosmic/com.system76.CosmicTheme.Dark.Builder/v2"
    werte = {"accent": srgb(DUNKEL["akzent"]), "bg_color": srgb(DUNKEL["bg"], True),
             "primary_container_bg": srgb(DUNKEL["karte"], True), "neutral_tint": srgb(DUNKEL["dim"]),
             "success": srgb(DUNKEL["ok"]), "destructive": srgb(DUNKEL["fehler"]), "warning": srgb(DUNKEL["akzent"])}
    dateien = {builder / k: v for k, v in werte.items()}
    dateien[skel / ".config/cosmic/com.system76.CosmicTheme.Mode/v1/is_dark"] = "true\n"
    dateien[skel / ".config/cosmic/com.system76.CosmicAppletTime/v1/military_time"] = "true\n"
    # Der Greeter ordnet Hintergründe nach Bildschirmnamen zu
    ausgaenge = [f"{a}-{i}" for a, n in (("Virtual", 2), ("eDP", 2), ("DP", 8), ("HDMI-A", 4), ("DVI-D", 2), ("DVI-I", 2),
                                         ("VGA", 2), ("LVDS", 1)) for i in range(1, n + 1)]
    dateien[skel / ".local/state/cosmic/com.system76.CosmicBackground/v1/wallpapers"] = "[\n" + "".join(
        f'    ("{a}", Path("/usr/share/wallpapers/ITLab-Anmeldung.png")),\n' for a in ausgaenge) + "]\n"
    # Fertig gebautes Thema (das liest der Greeter): COSMIC-Dunkel mit unseren Farben
    tausch = {"#63D0DF": "#F5A623", "#63BAC6": "#E0981F", "#3C737A": "#7A5311", "#326870": "#6B480F",
              "#1B1B1B": "#" + DUNKEL["bg"].upper(), "#2E2E2E": "#" + DUNKEL["karte"].upper()}
    for vorlage in sorted((W / "theme/vorlagen/cosmic-dark").iterdir()):
        if vorlage.name == "palette":
            continue
        inhalt = vorlage.read_text()
        for alt, neu in tausch.items():
            inhalt = inhalt.replace(alt, neu)
        dateien[skel / ".config/cosmic/com.system76.CosmicTheme.Dark/v2" / vorlage.name] = inhalt
    for pfad, inhalt in dateien.items():
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt)


def konsole():
    farben = ["16181d", "f0716a", "9fd36b", "f5a623", "5aa0e6", "b58be8", "5fc7d6", "e7e8ec"]  # Töne aus dem SQL-Editor von DB Studio
    grell = ["6b7080", "ff8f88", "b9e88c", "ffbe4d", "8cc4ff", "cba8f5", "82dbe8", "ffffff"]
    teile = [f"[Background]\nColor={rgb('16181d')}\n", f"[Foreground]\nColor={rgb(DUNKEL['text'])}\n"]
    for i, (a, b) in enumerate(zip(farben, grell)):
        teile += [f"[Color{i}]\nColor={rgb(a)}\n", f"[Color{i}Intense]\nColor={rgb(b)}\n"]
    teile.append("[General]\nDescription=Visual Death\nOpacity=1\n")
    ordner = O / "usr/share/konsole"
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "ITLab.colorscheme").write_text("\n".join(teile))
    (ordner / "ITLab.profile").write_text("[Appearance]\nColorScheme=ITLab\n\n[General]\nName=Visual Death\nParent=FALLBACK/\n")
    (O / "etc/xdg").mkdir(parents=True, exist_ok=True)
    for ziel in (O / "etc/xdg/konsolerc", O / "etc/skel/.config/konsolerc"):
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("[Desktop Entry]\nDefaultProfile=ITLab.profile\n")


konsole()
anmeldung()
schema("ITLabDunkel", "Visual Death Dunkel", DUNKEL)
schema("ITLabHell", "Visual Death Hell", HELL)
logo = W / "homelab/web/logo-hell.png"
share = O / "usr/share/itlab"
share.mkdir(parents=True, exist_ok=True)
shutil.copy(logo, share / "logo-hell.png")
shutil.copy(W / "homelab/web/icon.png", share / "icon.png")
wand = O / "usr/share/wallpapers/ITLab.png"
wand.parent.mkdir(parents=True, exist_ok=True)
magick("-size", "2560x1440", "xc:#1a1c22",
       "(", "-size", "2560x1440", "radial-gradient:#5aa0e640-#5aa0e600", "-roll", "-760-380", ")", "-composite",
       "(", "-size", "2560x1440", "radial-gradient:#f5a62330-#f5a62300", "-roll", "+820+420", ")", "-composite",
       "(", logo, "-resize", "760x", ")", "-gravity", "center", "-composite",
       "-font", "/usr/share/fonts/noto/NotoSans-Bold.ttf", "-pointsize", "54", "-fill", "#f5a623",
       "-annotate", "+0+210", "Visual Death OS", wand)
anmeldebild = O / "usr/share/wallpapers/ITLab-Anmeldung.png"  # Logo unten, die Anmeldekarte liegt oben
magick("-size", "2560x1440", "xc:#1a1c22",
       "(", "-size", "2560x1440", "radial-gradient:#5aa0e640-#5aa0e600", "-roll", "-760-380", ")", "-composite",
       "(", "-size", "2560x1440", "radial-gradient:#f5a62330-#f5a62300", "-roll", "+820+420", ")", "-composite",
       "(", logo, "-resize", "520x", ")", "-gravity", "south", "-geometry", "+0+170", "-composite",
       "-font", "/usr/share/fonts/noto/NotoSans-Bold.ttf", "-pointsize", "44", "-fill", "#f5a623",
       "-annotate", "+0+90", "Visual Death OS", anmeldebild)
ply = O / "usr/share/plymouth/themes/itlab"
ply.mkdir(parents=True, exist_ok=True)
# Startbild: Logo, darunter der Name; die Schrift ist eingebacken, damit beim Booten keine Schriftart fehlen kann
magick("-background", "none", "(", logo, "-resize", "460x", ")",
       "(", "-size", "460x74", "xc:none", "-font", "/usr/share/fonts/noto/NotoSans-Bold.ttf", "-pointsize", "34",
       "-fill", "#f5a623", "-gravity", "south", "-annotate", "+0+0", "Visual Death OS", ")",
       "-gravity", "center", "-append", ply / "logo.png")
# Laufpunkte: Farben von Orange über Blau nach Violett, je eine Bilddatei pro Zwischenton
STUFEN = 32
toene = [(0xf5, 0xa6, 0x23), (0x5a, 0xa0, 0xe6), (0xb5, 0x7b, 0xee)]
for n in range(STUFEN):
    x = n / (STUFEN - 1) * (len(toene) - 1)
    i = min(int(x), len(toene) - 2)
    f = "#%02x%02x%02x" % tuple(round(toene[i][k] + (toene[i + 1][k] - toene[i][k]) * (x - i)) for k in range(3))
    magick("-size", "16x16", "xc:none", "-fill", f, "-draw", "circle 7.5,7.5 7.5,1", ply / f"punkt-{n}.png")
(ply / "punkt.png").unlink(missing_ok=True)
