#!/bin/sh
# Installs (or updates) the Luciole server on Debian 12/13: Proxmox LXC container, Raspberry Pi OS (64-bit) or PC.
# Installation (ou mise à jour) du serveur Luciole sur Debian 12/13 : conteneur LXC Proxmox, Raspberry Pi OS ou PC.
# Run as root, from the unpacked folder / à lancer en root, depuis le dossier décompressé : sh install.sh
#
# Optional variables / variables facultatives :
#   LUCIOLE_TZ=Europe/London sh install.sh   time zone, applied only if the machine is still on UTC
#                                            (without it, the script asks) / fuseau horaire, si la machine est en UTC
#   LUCIOLE_MDNS=no sh install.sh            do not publish luciole.local / ne pas publier luciole.local
#   LUCIOLE_ECRITURE=yes|no sh install.sh    media library writable (sound conversion) or read-only;
#                                            without it, the question is asked at the first installation
# Messages are in French when the system language is French (LANG=fr_…), in English otherwise.
set -eu

case "${LC_ALL:-${LANG:-}}" in fr*) FR=1 ;; *) FR=0 ;; esac
say() { if [ "$FR" = 1 ]; then echo "$2"; else echo "$1"; fi; }
ask() { if [ "$FR" = 1 ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }

if [ "$(id -u)" -ne 0 ]; then
    say "Run this script as root." "Lancez ce script en root." >&2
    exit 1
fi
cd "$(dirname "$0")"
TZ_WANTED=${LUCIOLE_TZ:-}
case "${LUCIOLE_MDNS:-oui}" in non|no|n|false) MDNS=non ;; *) MDNS=oui ;; esac

say "== Packages" "== Paquets"
apt-get update -q
PKGS="python3 python3-pil ca-certificates tzdata nodejs npm"   # nodejs, npm : grabber du guide (remix 123)
[ "$MDNS" = oui ] && PKGS="$PKGS avahi-daemon avahi-utils"
# shellcheck disable=SC2086
apt-get install -y -q $PKGS

say "== Time zone" "== Fuseau horaire"
# un conteneur neuf est en UTC : les heures du guide et des enregistrements seraient décalées
CURRENT=$(cat /etc/timezone 2>/dev/null || readlink /etc/localtime 2>/dev/null | sed 's#.*/zoneinfo/##' || echo UTC)
case "$CURRENT" in
    UTC|Etc/UTC|Etc/Universal|"")
        if [ -z "$TZ_WANTED" ] && [ -t 0 ]; then
            ask "   This machine is on UTC. Your time zone (for example Europe/London, Europe/Paris, America/New_York; empty: keep UTC): " \
                "   Cette machine est en UTC. Votre fuseau horaire (par exemple Europe/Brussels, Europe/Paris ; vide : garder UTC) : "
            read -r TZ_WANTED || TZ_WANTED=""
        fi
        if [ -n "$TZ_WANTED" ] && [ -f "/usr/share/zoneinfo/$TZ_WANTED" ]; then
            if command -v timedatectl >/dev/null 2>&1 && timedatectl set-timezone "$TZ_WANTED" 2>/dev/null; then :
            else
                ln -sf "/usr/share/zoneinfo/$TZ_WANTED" /etc/localtime
                echo "$TZ_WANTED" > /etc/timezone
            fi
            say "   time zone set to $TZ_WANTED" "   fuseau réglé sur $TZ_WANTED"
        elif [ -n "$TZ_WANTED" ]; then
            say "   unknown time zone: $TZ_WANTED (kept UTC)" "   fuseau inconnu : $TZ_WANTED (UTC conservé)"
        else
            say "   kept UTC (LUCIOLE_TZ=Europe/London sh install.sh to change it)" "   UTC conservé (LUCIOLE_TZ=Europe/Brussels sh install.sh pour le changer)"
        fi ;;
    *)  say "   time zone kept: $CURRENT" "   fuseau conservé : $CURRENT" ;;
esac

say "== User and folders" "== Utilisateur et dossiers"
id luciole >/dev/null 2>&1 || useradd --system --home-dir /var/lib/luciole --shell /usr/sbin/nologin luciole
install -d -o luciole -g luciole -m 750 /var/lib/luciole
install -d -m 755 /opt/luciole /opt/luciole/luciole
rm -f /opt/luciole/luciole/*.py /opt/luciole/luciole/*.pyc
install -m 644 luciole/*.py luciole/*.html luciole/*.js luciole/*.css /opt/luciole/luciole/

install -d -m 750 -g luciole /etc/luciole
if [ ! -f /etc/luciole/config.toml ]; then
    install -m 640 -g luciole config.example.toml /etc/luciole/config.toml
    NEW_CONFIG=1
else
    NEW_CONFIG=0
fi

say "== Media library: read or write" "== Médiathèque : lecture ou écriture"
CONF=/etc/luciole/config.toml
CURRENT_W=$(sed -n 's/^[[:space:]]*ecriture[[:space:]]*=[[:space:]]*\(true\|false\).*/\1/p' "$CONF" | head -n 1)
WANT_W=""
case "${LUCIOLE_ECRITURE:-}" in
    oui|o|yes|y|true) WANT_W=true ;;
    non|n|no|false) WANT_W=false ;;
esac
if [ -z "$WANT_W" ] && [ -z "$CURRENT_W" ]; then
    WANT_W=false
    if [ -t 0 ]; then
        say "   By default, Luciole only READS your movies and series." "   Par défaut, Luciole ne fait que LIRE vos films et séries."
        say "   If it may also WRITE to your folders, the web page offers to convert sound the TV" "   S'il peut aussi ÉCRIRE dans vos dossiers, la page web propose de convertir"
        say "   cannot play (DTS, TrueHD) to AC3. Luciole never re-encodes the video:" "   le son que le téléviseur ne lit pas (DTS, TrueHD) en AC3. La vidéo n'est jamais"
        say "   that is done elsewhere (HandBrake, for example)." "   réencodée par Luciole : ça se fait en dehors (HandBrake, par exemple)."
        ask "   Allow writing to the media library folders? [y/N] " "   Autoriser l'écriture dans les dossiers de la médiathèque ? [o/N] "
        read -r REP || REP=""
        case "$REP" in o|O|oui|Oui|OUI|y|Y|yes) WANT_W=true ;; esac
    fi
fi
if [ -n "$WANT_W" ]; then
    if grep -q '^[[:space:]]*ecriture[[:space:]]*=' "$CONF"; then
        sed -i "s/^[[:space:]]*ecriture[[:space:]]*=.*/ecriture = $WANT_W/" "$CONF"
    elif grep -q '^\[medias\]' "$CONF"; then
        sed -i "/^\[medias\]/a ecriture = $WANT_W" "$CONF"
    else
        printf '\n[medias]\necriture = %s\n' "$WANT_W" >> "$CONF"
    fi
    CURRENT_W=$WANT_W
fi
if [ "$CURRENT_W" = true ]; then
    say "   writing allowed: sound conversion offered on the web page" "   écriture autorisée : conversion du son proposée sur la page web"
    command -v ffmpeg >/dev/null 2>&1 || apt-get install -y -q ffmpeg
    say "   remember to mount your folders writable for the luciole user (see README.md)" "   pensez à monter vos dossiers en écriture pour l'utilisateur luciole (voir LISEZMOI.md)"
else
    say "   read-only (LUCIOLE_ECRITURE=yes sh install.sh to change it)" "   lecture seule (LUCIOLE_ECRITURE=oui sh install.sh pour changer)"
fi
say "== Network shares (SMB/NFS) managed from the web page" "== Partages réseau (SMB/NFS) gérés depuis la page web"
install -d -m 755 /mnt/luciole
install -d -o luciole -g luciole -m 750 /var/lib/luciole/partages
for P in cifs-utils nfs-common; do
    dpkg -s "$P" >/dev/null 2>&1 || { say "   installing $P" "   installation de $P"; apt-get install -y -q "$P" >/dev/null || say "   $P not installed: $P shares unavailable" "   $P non installé : partages $P indisponibles"; }
done
# lecture des chaînes dans la page web : ffmpeg recopie le flux en MP4 pour le navigateur
command -v ffmpeg >/dev/null 2>&1 || { say "   installing ffmpeg (playback in the browser)" "   installation de ffmpeg (lecture dans le navigateur)"; apt-get install -y -q ffmpeg; }

say "== Tools" "== Outils"
# luciole-tester-chaines "MA TV" : teste chaque chaîne d'un bouquet sur toutes ses sources (remix 121)
printf '#!/bin/sh\n# Teste les chaînes d'"'"'un bouquet sur chacune de leurs sources (voir --help)\ncd /opt/luciole && exec python3 -m luciole.testchaines "$@"\n' \
    > /usr/local/bin/luciole-tester-chaines
chmod 755 /usr/local/bin/luciole-tester-chaines
say "   luciole-tester-chaines: tests the sources of a bouquet's channels" "   luciole-tester-chaines : test des sources des chaînes d'un bouquet"

say "== Services" "== Services"
# le service peut réécrire ce fichier depuis la page web (onglet Configuration) ; personne d'autre ne le lit
chgrp luciole /etc/luciole/config.toml
chmod 660 /etc/luciole/config.toml
install -m 644 systemd/luciole.service systemd/luciole-sync.service systemd/luciole-sync.timer \
    systemd/luciole-partages.path systemd/luciole-partages.service /etc/systemd/system/
# le service est enfermé en lecture seule hors de /var/lib/luciole ; pour convertir le son,
# il doit pouvoir écrire dans les dossiers montés (/mnt, /media, /srv…). /usr, /boot et /etc restent protégés.
if [ "$CURRENT_W" = true ]; then
    install -d -m 755 /etc/systemd/system/luciole.service.d
    printf '[Service]\n# écrit par install.sh : médiathèque en écriture (conversion du son)\nProtectSystem=full\n' \
        > /etc/systemd/system/luciole.service.d/ecriture.conf
else
    rm -f /etc/systemd/system/luciole.service.d/ecriture.conf
fi
systemctl daemon-reload
systemctl enable luciole-sync.timer >/dev/null
systemctl enable luciole.service >/dev/null
systemctl enable --now luciole-partages.path >/dev/null 2>&1 || true

IP=$(hostname -I | awk '{print $1}')
WEB="http://$IP:8765"
if [ "$MDNS" = oui ]; then
    say "== luciole.local address" "== Adresse luciole.local"
    install -m 644 avahi/luciole.service /etc/avahi/services/luciole.service
    if [ "$(hostname -s)" = luciole ]; then
        rm -f /etc/systemd/system/luciole-mdns.service
    else
        # la machine garde son nom ; on annonce en plus « luciole.local » sur le réseau
        install -m 644 systemd/luciole-mdns.service /etc/systemd/system/
        systemctl daemon-reload
        systemctl enable luciole-mdns.service >/dev/null
        systemctl restart luciole-mdns.service || true
    fi
    systemctl enable avahi-daemon >/dev/null 2>&1 || true
    systemctl restart avahi-daemon || true
    if [ "$FR" = 1 ]; then WEB="http://luciole.local:8765  (ou $WEB)"; else WEB="http://luciole.local:8765  (or $WEB)"; fi
fi

if [ "$NEW_CONFIG" = 1 ]; then
    # première installation : le serveur démarre tout de suite ; l'assistant de la page web
    # demande l'abonnement, la clé TMDB et le dossier des téléchargements (rien à éditer à la main)
    systemctl start luciole luciole-sync.timer
    echo
    say "Installed. Finish the setup in your browser:" "Installé. Terminez la configuration dans votre navigateur :"
    echo "    http://$IP:8765/assistant"
else
    systemctl restart luciole
    systemctl start luciole-sync.timer
    echo
    say "Updated and restarted." "Mis à jour et redémarré."
fi
say "Home page: $WEB" "Page d'accueil : $WEB"
say "Address to type on the TV: $IP" "Adresse à taper sur le téléviseur : $IP"
