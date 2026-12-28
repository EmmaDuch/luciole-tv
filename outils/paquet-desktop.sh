#!/bin/sh
# Fabrique le paquet Arch Linux de l'appli pour ordinateur, dans dist/ :
#   luciole-desktop-<version>-arch.tar.gz   (PKGBUILD + sources ; makepkg -si pour installer)
set -eu
cd "$(dirname "$0")/.."
V=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' desktop/luciole_desktop/__init__.py)
D="dist/luciole-desktop-$V-arch"
rm -rf "$D" && mkdir -p "$D" "dist/tmp/luciole-desktop-$V"
cp -r desktop/README.md desktop/LISEZMOI.md desktop/luciole_desktop desktop/packaging "dist/tmp/luciole-desktop-$V/"
find "dist/tmp" -name '__pycache__' -prune -exec rm -rf {} +
(cd dist/tmp && tar czf "../../$D/luciole-desktop-$V.tar.gz" --owner=0 --group=0 "luciole-desktop-$V")
sed "s/^pkgver=.*/pkgver=$V/" desktop/packaging/arch/PKGBUILD > "$D/PKGBUILD"
cp desktop/README.md desktop/LISEZMOI.md "$D/"
rm -rf dist/tmp
(cd dist && tar czf "luciole-desktop-$V-arch.tar.gz" --owner=0 --group=0 "luciole-desktop-$V-arch" && rm -rf "luciole-desktop-$V-arch")
ls -la dist
