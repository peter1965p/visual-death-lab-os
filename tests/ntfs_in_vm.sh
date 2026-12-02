#!/bin/sh
# NUR in einer Wegwerf-VM als root: echte NTFS-Partition mit nachgestelltem Windows bauen, lesend einhängen, sichern.
set -e
cd "$(dirname "$0")"
rm -f windows.raw usb.raw; truncate -s 300M windows.raw; truncate -s 500M usb.raw
mkfs.ntfs -q -F -L Windows windows.raw
mkfs.ext4 -q -L USBSTICK -E root_owner=1000:1000 usb.raw
m=$(mktemp -d); mount -t ntfs3 -o loop windows.raw "$m"
b="$m/Users/Anna"
mkdir -p "$b/Documents/Steuer" "$b/Pictures" "$b/Music" "$b/AppData/Roaming/Mozilla/Firefox/Profiles/a1.default" "$m/Windows/System32" "$m/Projekte"
echo "Hallo aus Windows" > "$b/Documents/Brief an Sylvi äöü.txt"; echo 2026 > "$b/Documents/Steuer/erklaerung.txt"
head -c 3000000 /dev/urandom > "$b/Pictures/urlaub.jpg"; head -c 5000000 /dev/urandom > "$b/Music/lied.mp3"
echo 'user_pref("a", 1);' > "$b/AppData/Roaming/Mozilla/Firefox/Profiles/a1.default/prefs.js"
echo plan > "$m/Projekte/plan.txt"; echo x > "$m/Windows/System32/x.dll"
umount "$m"
vorher=$(sha256sum windows.raw | cut -d' ' -f1)
mount -t ntfs3 -o ro,loop windows.raw "$m"; z=$(mktemp -d)
python3 -B - "$m" "$z" <<'PY'
import sys; from pathlib import Path; import kern
w, z = Path(sys.argv[1]), Path(sys.argv[2])
a = [x for p in kern.benutzer(w) for x in kern.angebot(w, p)]
print("gefunden:", sorted(x["kennung"] for x in a))
paket, fehler = kern.sichern(a, z / "..", name="probe") if False else kern.sichern(a, z, name="probe")
heim = z / "heim"
f2 = kern.zuruecklegen(paket, heim, ordner=lambda n, e: heim / e)
ok = not fehler and not f2 and (heim / "Dokumente/Brief an Sylvi äöü.txt").read_text() == "Hallo aus Windows\n" \
     and (heim / "Bilder/urlaub.jpg").read_bytes() == (w / "Users/Anna/Pictures/urlaub.jpg").read_bytes()
print("NTFS-Durchlauf:", "OK" if ok else f"FEHLER {fehler} {f2}")
PY
umount "$m"
[ "$vorher" = "$(sha256sum windows.raw | cut -d' ' -f1)" ] && echo "Windows-Partition unverändert: OK" || echo "Windows-Partition verändert: FEHLER"
rm -rf "$z"; chmod 644 windows.raw usb.raw
