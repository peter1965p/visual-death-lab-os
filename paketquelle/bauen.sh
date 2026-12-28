#!/bin/bash
# Baut alle Pakete unter pkgbuilds/, signiert Pakete und Datenbank und lädt die Paketquelle nach R2 (erreichbar über den Worker vd-downloads).
#   sh paketquelle/bauen.sh            bauen + hochladen
#   sh paketquelle/bauen.sh --nur-bauen  nur lokal bauen (Ergebnis in $VD_REPO_ARBEIT/x86_64)
# Der Signaturschlüssel liegt nur auf dem Bau-Rechner (GNUPGHOME unten), nie im Repository; der öffentliche Teil ist visualdeath.gpg.
set -euo pipefail
HIER=$(cd "$(dirname "$0")" && pwd)
export GNUPGHOME=${VD_REPO_GNUPG:-$HOME/.config/visual-death/paketquelle-gnupg}
SCHLUESSEL=$(cat "$HIER/schluessel.txt")
ARBEIT=${VD_REPO_ARBEIT:-$HOME/Dev/paketquelle-arbeit}
ZIEL="$ARBEIT/x86_64"
BAU="$ARBEIT/bau"
REMOTE=${VD_REPO_REMOTE:-r2dl:visual-death-downloads/repo/x86_64}
mkdir -p "$ZIEL" "$BAU"

gpg --list-secret-keys "$SCHLUESSEL" >/dev/null 2>&1 || { echo "Signaturschlüssel $SCHLUESSEL fehlt in $GNUPGHOME" >&2; exit 1; }

for d in "$HIER"/pkgbuilds/*/; do
    name=$(basename "$d")
    work="$BAU/$name"
    rm -rf "$work" && mkdir -p "$work" && cp -r "$d". "$work"/
    (
        cd "$work"
        # immer die neueste Version: sonst veraltet die Quelle (Weiterleitung statt GitHub-API)
        url=$(sed -n 's/^url="\(.*\)"/\1/p' PKGBUILD)
        if grep -qE 'releases/download|archive/refs/tags' PKGBUILD; then
            neu=$(curl -sI "$url/releases/latest" | tr -d '\r' | sed -n 's#^[Ll]ocation: .*/tag/v##p')
            [ -n "$neu" ] && sed -i "s/^pkgver=.*/pkgver=$neu/" PKGBUILD
        fi
        rm -f "$ZIEL/$name"-[0-9]*.pkg.tar.zst*
        # Prüfsumme der Quelle aus SHA256SUMS.txt des Releases übernehmen (die Programme veröffentlichen sie selbst)
        if grep -q '^sha256sums=(SKIP)' PKGBUILD && grep -q 'releases/download' PKGBUILD; then
            pkgver=$(sed -n 's/^pkgver=//p' PKGBUILD); url=$(sed -n 's/^url="\(.*\)"/\1/p' PKGBUILD)
            datei=$(grep -o 'releases/download/v\$pkgver/[A-Za-z.-]*' PKGBUILD | head -1 | sed 's|.*/||')
            summe=$(curl -fsSL "$url/releases/download/v$pkgver/SHA256SUMS.txt" | awk -v f="$datei" '$2 == f {print $1}')
            [ -n "$summe" ] || { echo "$name: keine Prüfsumme für $datei im Release v$pkgver" >&2; exit 1; }
            sed -i "s/^sha256sums=(SKIP).*/sha256sums=($summe)/" PKGBUILD
        fi
        # arch=any, reines Python: die Abhängigkeiten müssen auf dem Bau-Rechner nicht installiert sein
        PKGDEST="$ZIEL" SRCDEST="$BAU/quellen" makepkg -f -d --sign --key "$SCHLUESSEL" --noconfirm
    )
    echo "gebaut: $name"
done

cd "$ZIEL"
rm -f visualdeath.db* visualdeath.files*
repo-add --sign --key "$SCHLUESSEL" visualdeath.db.tar.zst ./*.pkg.tar.zst
cp "$HIER/visualdeath.gpg" "$HIER/visualdeath.asc" . 

if [ "${1:-}" = "--nur-bauen" ]; then echo "Fertig (nicht hochgeladen): $ZIEL"; exit 0; fi
rclone sync -L --checksum "$ZIEL" "$REMOTE" --exclude '*.tmp' --exclude 'bau/**'
echo "Hochgeladen nach $REMOTE"
