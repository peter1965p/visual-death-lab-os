#!/bin/bash
# ISO bauen: Quellen in die Bau-VM kopieren, dort bauen, ISO zurückholen (out/). Auf dem Wirt ohne root.
set -euo pipefail
cd "$(dirname "$0")/.."
VM=build/vm.sh
$VM run 'sudo rm -rf src && mkdir src'
tar cz --exclude=__pycache__ build iso installer overlay homelab theme umzug zentrale | $VM run 'tar xz -C src'
git -C "${SYSUPDATE:-$HOME/Dev/auto-update-gui}" archive --format=tar --prefix=sysupdate/ HEAD files | $VM run 'tar x -C src'
$VM run 'sudo bash src/build/in-vm.sh > build.log 2>&1' || { $VM run 'tail -40 build.log'; exit 1; }
mkdir -p out
$VM run 'cat /var/tmp/itlab-out/*.iso' > out/visual-death-lab-os-0.1.iso
[ "$($VM run 'sha256sum /var/tmp/itlab-out/*.iso' | cut -d' ' -f1)" = "$(sha256sum out/visual-death-lab-os-0.1.iso | cut -d' ' -f1)" ]
ls -lh out/
