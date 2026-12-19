#!/bin/bash
# ISO bauen: Quellen in die Bau-VM kopieren, dort bauen, ISO zurückholen (out/). Auf dem Wirt ohne root.
set -euo pipefail
cd "$(dirname "$0")/.."
VM=build/vm.sh
NAME=visual-death-os-0.2
TEILE="build iso installer overlay homelab zentrale theme wuerfel"
# Visual Death Haushalt ist privat: aus dem lokalen Stand beilegen
HAUSHALT=${HAUSHALT:-$HOME/Dev/visual-death-haushalt}
if [ -d "$HAUSHALT/.git" ]; then
  rm -rf lokal/programme && mkdir -p lokal/programme/haushalt
  git -C "$HAUSHALT" archive HEAD | tar x -C lokal/programme/haushalt
fi
# lokal/ (nicht im Git): eigener SSH-Schlüssel, dann eigener Dateiname, damit das Abbild nicht versehentlich veröffentlicht wird
# CachyOS: Schlüssel und Spiegellisten vom Bau-Rechner (dort von pacman geprüft); ohne sie entsteht eine Arch-ISO
rm -rf lokal/cachyos
for p in cachyos-keyring cachyos-mirrorlist cachyos-v3-mirrorlist; do
  f=$(ls /var/cache/pacman/pkg/$p-[0-9]*.pkg.tar.zst 2>/dev/null | sort -V | tail -1)
  if [ -n "$f" ]; then mkdir -p lokal/cachyos && cp "$f" lokal/cachyos/; fi
done
if [ -f lokal/ssh.pub ] || [ -d lokal/programme ] || [ -d lokal/cachyos ]; then NAME=$NAME-fernzugriff; TEILE="$TEILE lokal"; fi
$VM run 'sudo rm -rf src && mkdir src'
tar cz --exclude=__pycache__ $TEILE | $VM run 'tar xz -C src'
# mit noch nicht eingecheckten Änderungen: „stash create“ legt nur ein Objekt an und verändert nichts
SU=${SYSUPDATE:-$HOME/Dev/auto-update-gui}
STAND=$(git -C "$SU" stash create)
git -C "$SU" archive --format=tar --prefix=sysupdate/ "${STAND:-HEAD}" files | $VM run 'tar x -C src'
$VM run 'sudo bash src/build/in-vm.sh > build.log 2>&1' || { $VM run 'tail -40 build.log'; exit 1; }
mkdir -p out
$VM run 'cat /var/tmp/itlab-out/*.iso' > "out/$NAME.iso"
[ "$($VM run 'sha256sum /var/tmp/itlab-out/*.iso' | cut -d' ' -f1)" = "$(sha256sum "out/$NAME.iso" | cut -d' ' -f1)" ]
ls -lh out/
