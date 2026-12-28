"""itlab-programm-einrichten: Release mit Prüfsumme, Menüeintrag, nur Fehlendes nachladen."""
import hashlib
import importlib.machinery
import importlib.util
import tarfile
from pathlib import Path

import pytest

LAUF = Path(__file__).resolve().parent.parent / "overlay/usr/local/bin/itlab-programm-einrichten"
lader = importlib.machinery.SourceFileLoader("programm", str(LAUF))
pe = importlib.util.module_from_spec(importlib.util.spec_from_loader("programm", lader))
lader.exec_module(pe)


def release(tmp: Path, falsch=False):
    (tmp / "bau/VisualDeathMail/vdmail").mkdir(parents=True)
    (tmp / "bau/VisualDeathMail/vdmail/__main__.py").write_text("")
    with tarfile.open(tmp / "p.tar.gz", "w:gz") as t:
        t.add(tmp / "bau/VisualDeathMail", arcname="VisualDeathMail")
    summe = "0" * 64 if falsch else hashlib.sha256((tmp / "p.tar.gz").read_bytes()).hexdigest()

    def hole(url, ziel):
        ziel.write_bytes(f"{summe}  p.tar.gz\n".encode() if url.endswith("SHA256SUMS.txt") else (tmp / "p.tar.gz").read_bytes())
    return hole


def test_release_entpacken_und_eintrag(tmp_path):
    (tmp_path / "a").mkdir()
    ort = pe.aus_release("x/y", tmp_path / "a", release(tmp_path))
    assert (ort / "vdmail/__main__.py").is_file()
    eintrag = pe.menueeintrag("mail", ort, tmp_path / "heim").read_text()
    assert "Name=Visual Death Mail" in eintrag and f"PYTHONPATH={ort}" in eintrag and "-m vdmail" in eintrag


def test_falsche_pruefsumme_installiert_nichts(tmp_path):
    (tmp_path / "a").mkdir()
    with pytest.raises(SystemExit):
        pe.aus_release("x/y", tmp_path / "a", release(tmp_path, falsch=True))
    assert not (tmp_path / "a/entpackt").exists()


def test_nur_fehlendes_nachladen():
    assert pe.fehlende("json>=1\n# x\npytest>=8\ngibtesnicht_xyz==2\n") == ["gibtesnicht_xyz==2"]


def test_katalog_und_skript_passen_zusammen():
    import sys
    sys.path.insert(0, str(LAUF.parents[4] / "installer"))
    from itlab import katalog
    assert set(pe.PROGRAMME) == set(katalog.FEST) - {"dbstudio", "vds", "vdnet", "phone", "firewall"} | {"term"}
    for k, (name, repo, ordner, _, _) in pe.PROGRAMME.items():
        assert (name, ordner) == (katalog.FEST[k][0], katalog.FEST[k][2]) and repo == katalog.FEST[k][1]


def test_live_start_kopiert_nur_vorhandene_icons():
    """Ein gestrichenes Icon darf im Live-Dienst nicht stehen bleiben, sonst scheitert er beim Booten."""
    import re
    w = __import__("pathlib").Path(__file__).resolve().parent.parent
    dienst = (w / "iso/airootfs/etc/systemd/system/itlab-live.service").read_text()
    namen = re.findall(r"/usr/share/applications/([\w.-]+\.desktop)", dienst)
    assert namen
    for n in namen:
        assert (w / "overlay/usr/share/applications" / n).exists() or (w / "iso/airootfs/usr/share/applications" / n).exists(), n


def test_systemname(tmp_path):
    import subprocess
    w = __import__("pathlib").Path(__file__).resolve().parent.parent
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/vdlab-release").write_text("Visual Death OS 0.2\n")
    (tmp_path / "etc/os-release").symlink_to("../usr/lib/os-release")
    subprocess.run(["sh", str(w / "overlay/usr/local/bin/itlab-name"), str(tmp_path)], check=True)
    ziel = tmp_path / "etc/os-release"
    assert not ziel.is_symlink()
    assert 'PRETTY_NAME="Visual Death OS 0.2"' in ziel.read_text() and "ID_LIKE=arch" in ziel.read_text()


def test_aussehen_ist_vollstaendig():
    """Alles, was die Voreinstellungen nennen, muss auch auf der ISO liegen."""
    w = __import__("pathlib").Path(__file__).resolve().parent.parent
    o = w / "overlay"
    kwin = (o / "etc/xdg/kwinrc").read_text()
    assert "__aurorae__svg__VisualDeath" in kwin and (o / "usr/share/aurorae/themes/VisualDeath/decoration.svg").is_file()
    assert (o / "usr/share/plasma/desktoptheme/visualdeath/metadata.json").is_file()
    assert (o / "usr/share/plasma/plasmoids/eu.visualdeath.pager/metadata.json").is_file()
    for e in ("kwin/effects/vdkonsole", "kwin/scripts/vdkonsoleoben"):
        assert (o / "usr/share" / e / "metadata.json").is_file()
    assert (o / "usr/share/konsole/Visual Death.profile").is_file()


def test_chat_nimmt_whatsapp_aufrufe_an_und_andere_programme_nicht(tmp_path):
    ort = tmp_path / "Programme/visual-death-chat"
    (ort / "vdchat").mkdir(parents=True)
    chat = pe.menueeintrag("chat", ort, tmp_path / "heim").read_text()
    assert "-m vdchat %U" in chat and "MimeType=x-scheme-handler/whatsapp;" in chat and "InstantMessaging" in chat
    mail = pe.menueeintrag("mail", tmp_path / "x", tmp_path / "heim2").read_text()
    assert "MimeType" not in mail and "%U" not in mail


def test_term_erscheint_als_terminal_im_menue(tmp_path):
    ort = tmp_path / "Programme/visual-death-term"
    (ort / "vdterm").mkdir(parents=True)
    t = pe.menueeintrag("term", ort, tmp_path / "heim").read_text()
    assert "-m vdterm %U" in t and "TerminalEmulator" in t and "StartupWMClass=visual-death-term" in t
    assert "whatsapp" not in t and "X-KDE-Shortcuts=Ctrl+Alt+T" in t


def test_terminal_standard_setzt_und_stellt_zurueck(tmp_path):
    import shutil
    import subprocess
    if not shutil.which("kwriteconfig6") and not shutil.which("kwriteconfig5"):
        import pytest
        pytest.skip("kwriteconfig fehlt")
    heim = tmp_path / "heim"
    (heim / "Programme/visual-death-term/vdterm").mkdir(parents=True)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(heim), "XDG_CONFIG_HOME": str(heim / ".config")}
    skript = Path(__file__).resolve().parent.parent / "overlay/usr/local/bin/itlab-terminal-standard"
    subprocess.run(["sh", str(skript)], env=env, check=True)
    g = (heim / ".config/kdeglobals").read_text()
    assert "TerminalApplication=visual-death-term" in g and "TerminalService=visual-death-term.desktop" in g
    assert (heim / ".config/xdg-terminals.list").read_text().strip() == "visual-death-term.desktop"
    k = (heim / ".config/kglobalshortcutsrc").read_text()
    assert "_launch=none,Ctrl+Alt+T,Konsole" in k and "_launch=Ctrl+Alt+T,Ctrl+Alt+T,Visual Death Term" in k
    subprocess.run(["sh", str(skript), "--zurueck"], env=env, check=True)
    assert "TerminalApplication" not in (heim / ".config/kdeglobals").read_text()
    assert not (heim / ".config/xdg-terminals.list").exists()
    assert "_launch=Ctrl+Alt+T,Ctrl+Alt+T,Konsole" in (heim / ".config/kglobalshortcutsrc").read_text()


def test_terminal_standard_tut_nichts_ohne_installiertes_term(tmp_path):
    import shutil
    import subprocess
    if not shutil.which("kwriteconfig6") and not shutil.which("kwriteconfig5"):
        import pytest
        pytest.skip("kwriteconfig fehlt")
    heim = tmp_path / "heim"
    heim.mkdir()
    env = {"PATH": "/usr/bin:/bin", "HOME": str(heim), "XDG_CONFIG_HOME": str(heim / ".config")}
    skript = Path(__file__).resolve().parent.parent / "overlay/usr/local/bin/itlab-terminal-standard"
    subprocess.run(["sh", str(skript)], env=env, check=True)
    assert not (heim / ".config/kdeglobals").exists()
