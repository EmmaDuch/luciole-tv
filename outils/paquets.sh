#!/bin/sh
# Fabrique les paquets d'une version, dans dist/ :
#   luciole-server-<version>.tar.gz          le serveur Linux, avec son script d'installation
#   luciole-server-<version>-windows.zip     le même serveur pour Windows (installer-windows.cmd)
#   Luciole.wgt                              l'appli du téléviseur (à installer avec Apps2Samsung)
#   luciole-tv-<version>-source.zip          tout le dépôt
#   luciole-desktop-<version>-arch.tar.gz    l'appli pour ordinateur (outils/paquet-desktop.sh)
set -eu
cd "$(dirname "$0")/.."
V=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' server/luciole/__init__.py)
rm -rf dist && mkdir -p dist/luciole-server/luciole dist/luciole-server-windows/luciole dist/luciole-server-windows/windows

# serveur Linux
cp -r server/install.sh server/config.example.toml server/README.md server/LISEZMOI.md server/systemd server/avahi dist/luciole-server/
cp server/luciole/*.py server/luciole/*.html server/luciole/*.js server/luciole/*.css dist/luciole-server/luciole/

# serveur Windows : même dossier luciole/, installation par PowerShell
cp server/luciole/*.py server/luciole/*.html server/luciole/*.js server/luciole/*.css dist/luciole-server-windows/luciole/
cp server/config.example.toml server/windows/README-WINDOWS.md server/windows/LISEZMOI-WINDOWS.md server/windows/installer-windows.cmd \
   server/windows/desinstaller-windows.cmd dist/luciole-server-windows/
cp server/windows/install.ps1 server/windows/luciole.ico dist/luciole-server-windows/windows/

(cd dist && tar czf "luciole-server-$V.tar.gz" --owner=0 --group=0 luciole-server && rm -rf luciole-server)
(cd dist && zip -q -r -X "luciole-server-$V-windows.zip" luciole-server-windows && rm -rf luciole-server-windows)

# téléviseur
(cd tv && zip -q -r -X ../dist/Luciole.wgt config.xml index.html icon.png css js)

# appli pour ordinateur (paquet Arch Linux)
sh outils/paquet-desktop.sh >/dev/null

# sources
git ls-files -z 2>/dev/null | xargs -0 zip -q "dist/luciole-tv-$V-source.zip" 2>/dev/null \
  || zip -q -r "dist/luciole-tv-$V-source.zip" . -x 'dist/*' '.git/*' '*/__pycache__/*' 'maquette/.cache/*'
ls -la dist
