#!/bin/sh
# Luciole pour ordinateur : lecteur du serveur Luciole (Qt + mpv)
export PYTHONPATH="/usr/lib/luciole-desktop${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m luciole_desktop "$@"
