#!/bin/bash
# Läuft in der Bau-VM als root: Profil zusammensetzen und ISO bauen.
set -euo pipefail
Q=$(cd "$(dirname "$0")/.." && pwd)
P=/var/tmp/itlab-profil
R=/usr/share/archiso/configs/releng
rm -rf "$P" /var/tmp/itlab-work /var/tmp/itlab-out
mkdir -p "$P"
cp -r "$R/efiboot" "$R/syslinux" "$P/"
rm -f "$P"/efiboot/loader/entries/*
cp -r "$Q/iso/efiboot/." "$P/efiboot/"
cp "$Q"/iso/syslinux/*.cfg "$P/syslinux/"
sed -i 's/^MENU TITLE .*/MENU TITLE Visual Death Lab OS/' "$P/syslinux/archiso_head.cfg"
cp "$Q/iso/splash.png" "$P/syslinux/splash.png"

A="$P/airootfs"
Z="$Q/ziel"; rm -rf "$Z"; mkdir -p "$Z"
# 1. Dateien, die auch ins installierte System wandern
cp -a "$Q/overlay/." "$Z/"
S="$Q/sysupdate/files"
install -Dm755 "$S/auto-update-run" "$S/auto-update-apply" "$S/auto-update-self" "$S/auto-update-gui" -t "$Z/usr/local/bin/"
mkdir -p "$Z/usr/local/lib/auto-update-gui" && cp -r "$S/softcenter" "$Z/usr/local/lib/auto-update-gui/"
install -Dm644 "$S/auto-update.service" "$S/auto-update.timer" -t "$Z/etc/systemd/system/"
install -Dm644 "$S/auto-update-gui.desktop" -t "$Z/usr/share/applications/"
install -Dm644 "$S/auto-update-gui-autostart.desktop" "$Z/etc/xdg/autostart/auto-update-gui.desktop"
install -Dm644 "$S/visual-death-sysupdate.png" -t "$Z/usr/share/icons/hicolor/256x256/apps/"
mkdir -p "$Z/usr/share/itlab/homelab" && cp -r "$Q/homelab/web" "$Q/homelab/desktop.py" "$Q/homelab/dienst.py" "$Q/homelab/anlegen.py" "$Q/homelab/router.py" "$Z/usr/share/itlab/homelab/"
mkdir -p "$Z/usr/share/itlab/zentrale" && cp -r "$Q/zentrale/web" "$Q/zentrale/dienst.py" "$Q/zentrale/desktop.py" "$Z/usr/share/itlab/zentrale/"
mkdir -p "$Z/usr/share/itlab/umzug" && cp "$Q/umzug/kern.py" "$Q/umzug/fenster.py" "$Z/usr/share/itlab/umzug/"
python3 - "$Q/installer/itlab/oberflaeche.py" > "$Z/usr/share/itlab/umzug/stil.py" <<'PY'
import re, sys
print(re.search(r'^QSS = """.*?"""', open(sys.argv[1], encoding="utf-8").read(), re.S | re.M).group(0))
PY
find "$Z" -name __pycache__ -prune -exec rm -rf {} +
chown -R root:root "$Z"
chmod -R u=rwX,go=rX "$Z"
chmod 755 "$Z"/usr/local/bin/*
mkdir -p "$A" && cp -a "$Z/." "$A/"
(cd "$Z" && find . -type f -o -type l | sed 's#^\./##' | sort) > "$A/usr/share/itlab/overlay-dateien"
# 2. nur Live-System
cp -r "$Q/iso/airootfs/." "$A/"
mkdir -p "$A/usr/share/itlab/installer" && cp -r "$Q/installer/itlab" "$A/usr/share/itlab/installer/"
U="$A/etc/systemd/system"
mkdir -p "$A/etc/mkinitcpio.conf.d" "$A/etc/pacman.d/hooks" "$U/multi-user.target.wants" "$U/systemd-logind.service.d" "$A/etc/systemd/logind.conf.d"
cat > "$A/etc/mkinitcpio.conf.d/archiso.conf" <<'E'
HOOKS=(base udev plymouth microcode modconf kms memdisk archiso archiso_loop_mnt block filesystems keyboard)
COMPRESSION="zstd"
E
cp "$R"/airootfs/etc/pacman.d/hooks/*.hook "$A/etc/pacman.d/hooks/"
cp "$R/airootfs/etc/systemd/system/pacman-init.service" "$R/airootfs/etc/systemd/system/etc-pacman.d-gnupg.mount" "$U/"
cp "$R/airootfs/etc/systemd/logind.conf.d/do-not-suspend.conf" "$A/etc/systemd/logind.conf.d/"
for d in pacman-init itlab-live; do ln -sf "/etc/systemd/system/$d.service" "$U/multi-user.target.wants/"; done
for d in NetworkManager bluetooth; do ln -sf "/usr/lib/systemd/system/$d.service" "$U/multi-user.target.wants/"; done
ln -sf /usr/lib/systemd/system/greetd.service "$U/display-manager.service"
ln -sf /usr/share/zoneinfo/Europe/Berlin "$A/etc/localtime"
# pacman.conf mit multilib (Gaming), für Bau, Live und Installation
cp "$R/pacman.conf" "$P/pacman.conf"
printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' >> "$P/pacman.conf"
sed -i 's/^#Color/Color/' "$P/pacman.conf"
install -Dm644 "$P/pacman.conf" "$A/usr/share/itlab/pacman.conf"
(cd "$Q/installer" && python3 -c 'from itlab import katalog; print("\n".join(katalog.GRUND))') > "$P/packages.x86_64"
printf '%s\n' mkinitcpio-archiso syslinux arch-install-scripts qemu-guest-agent konsole >> "$P/packages.x86_64"
cat > "$P/profiledef.sh" <<'E'
#!/usr/bin/env bash
iso_name="visual-death-lab-os"
iso_label="ITLAB_$(date +%Y%m)"
iso_publisher="Paeffgen IT <https://www.paeffgen-it.de>"
iso_application="Visual Death Lab OS Live"
iso_version="0.1"
install_dir="itlab"
buildmodes=('iso')
bootmodes=('bios.syslinux' 'uefi.systemd-boot')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '15' '-b' '1M')
file_permissions=(
  ["/etc/sudoers.d"]="0:0:750"
  ["/etc/sudoers.d/00-itlab-live"]="0:0:440"
  ["/usr/local/bin/itlab-installer"]="0:0:755"
  ["/usr/local/bin/itlab-look"]="0:0:755"
  ["/usr/local/bin/auto-update-run"]="0:0:755"
  ["/usr/local/bin/auto-update-apply"]="0:0:755"
  ["/usr/local/bin/auto-update-self"]="0:0:755"
  ["/usr/local/bin/auto-update-gui"]="0:0:755"
)
E
# mkarchiso setzt alle Rechte zurück: jedes Programm muss hier als ausführbar stehen, sonst fehlt es auch nach der Installation
for f in "$A"/usr/local/bin/*; do
  printf 'file_permissions["/usr/local/bin/%s"]="0:0:755"\n' "$(basename "$f")" >> "$P/profiledef.sh"
done
chown -R root:root "$P"
mkarchiso -v -w /var/tmp/itlab-work -o /var/tmp/itlab-out "$P"
