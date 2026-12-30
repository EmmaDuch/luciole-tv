"""Fabrique le site de Luciole, en anglais (index.html) et en français (fr/index.html).

    python3 site/build.py                         adresses relatives (aperçu, essais)
    python3 site/build.py https://luciole.example  avec l'adresse du site (aperçus sur les réseaux sociaux)

Le site est statique : le dossier site/ se copie tel quel sur n'importe quel serveur web.
"""
import html
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = (sys.argv[1] if len(sys.argv) > 1 else "").rstrip("/")
VERSION = "1.2.0"
REPO = "https://github.com/EmmaDuch/luciole-tv"
RELEASE = REPO + "/releases/latest"
BLOB = REPO + "/blob/main/"
DL = REPO + "/releases/latest/download/"

T = {
    "en": {
        "lang": "en", "other": "fr", "other_label": "Français", "other_href": "fr/",
        "title": "Luciole: live TV, movies and series from your IPTV subscriptions",
        "desc": "A free, open-source IPTV player for Samsung TVs, Android TV, phones, the browser and Linux, with a small home server "
                "for the guide, recordings and your library.",
        "skip": "Skip to content",
        "nav": [("#screens", "Screens"), ("#features", "Features"), ("#install", "Install"), (REPO, "GitHub")],
        "h1": "Small light,<br><i>big screen.</i>",
        "lede": "Luciole brings the live TV, movies and series of your IPTV subscriptions to your Samsung or Android TV, "
                "your phone, your browser and your computer, with an interface made for the remote control.",
        "get": "Download Luciole " + VERSION, "guide": "Read the install guide",
        "free": "Free and open source (GPL-3.0). Luciole provides no channels and no subscription: it plays the ones you already have.",
        "hero_alt": "The Luciole home screen on a TV: the banner of a new series, then the channels watched recently",
        "screens_h": "One server at home, every screen",
        "screens_p": "A small server does the heavy lifting: catalogue, programme guide, pictures, recordings. The screens "
                     "only display and play. The TV app also works on its own, as a simple player.",
        "th": ("Where", "What it is", "Status"),
        "rows": [
            ("Samsung TVs", "The TV app (Tizen), in the Apps2Samsung catalogue", "ok", "Available"),
            ("Android TV", "The same TV app, for Android TV and Google TV boxes, sticks and TVs", "ok", "Available"),
            ("Android phones", "With the server, at home or away through a VPN", "ok", "Available"),
            ("Any browser", "Watch, organise and configure, from a PC, a tablet or a phone", "ok", "Available"),
            ("Linux PC", "A desktop app with mpv, for the desk or the living room", "ok", "Available"),
            ("The server", "Debian (Proxmox container, Raspberry Pi, PC) or Windows 10 and 11", "ok", "Available"),
            ("LG TVs", "The same app, for more TVs", "soon", "Coming"),
        ],
        "f": [
            ("tv-live", "Live TV with the picture next to the list",
             ["Categories on the left, your channels with what's on now, and the channel playing large on the right. "
              "OK once to preview, twice for full screen."],
             ["Several subscriptions mixed in one list, each with its own badge",
              "Backup sources: if a channel drops, another one takes over",
              "The mosaic of every channel, one key away"],
             "Live TV: the categories, the channel list and a film playing in the preview"),
            ("tv-guide", "A real grid guide",
             ["Channels down the side, hours across, the programme's summary below. Watch, record, or go back in "
              "time with catch-up when the channel has it."],
             ["Summaries and pictures fetched each night from TV websites, by the built-in guide grabber",
              "Record a programme or a time slot, on the server, never on the TV"],
             "The full-screen guide, with a programme selected"),
            ("tv-movie", "Movies and series that look the part",
             ["Large backdrops, cast, trailer, resume where you stopped, and the next episode by itself."],
             ["Your own movies and series from a NAS, next to the catalogue",
              "Kodi, Plex and Jellyfin folder layouts understood",
              "The Library: your own selection, in your own categories"],
             "A movie sheet with its backdrop, the buttons to watch and the cast"),
            ("web-dashboard", "And in the browser",
             ["The server also runs a web page: watch live TV and movies, read the guide, and set everything up "
              "without a terminal."],
             ["Bouquets by drag and drop, merged across providers",
              "Add a subscription from your phone with a QR code",
              "Backup and restore of every setting"],
             "The web dashboard: a new movie in the carousel, the last channel watched below"),
        ],
        "phone_h": "In your pocket too",
        "phone_p": "The Android phone app plays from the same server: your channels, the guide, movies and series, "
                   "resume where you stopped on the TV, and your Library. At home on Wi-Fi, or away through a VPN.",
        "phone_alt": ("The phone app's home: featured title, continue watching, your channels",
                      "A movie page on the phone, with Resume and Add to Library",
                      "The Library on the phone: horror movies by category"),
        "install_h": "Up and running in three steps", "how": "Show me how", "close": "Close", "more": "Every detail is in the full guide on GitHub.",
        "steps": [
            ("Install the server",
             "On a machine that stays on at home: a Proxmox container, a Raspberry Pi or a PC running Debian, or a "
             "Windows PC. One command, then a setup assistant in your browser.",
             "<h4>On Debian, Raspberry Pi OS or a Proxmox container</h4>"
             "<p>Download <a href=\"" + DL + "luciole-server-" + VERSION + ".tar.gz\">luciole-server-" + VERSION + ".tar.gz</a>, "
             "copy it to the machine, then as root:</p>"
             "<pre><code>tar xzf luciole-server-" + VERSION + ".tar.gz\ncd luciole-server\nsh install.sh</code></pre>"
             "<p>At the end, open the address it shows (<code>http://…:8765/assistant</code>): the assistant asks for your "
             "subscription and explains the TV setup.</p>"
             "<h4>On Windows 10 or 11</h4>"
             "<p>Download <a href=\"" + DL + "luciole-server-" + VERSION + "-windows.zip\">luciole-server-" + VERSION + "-windows.zip</a>, "
             "extract it, double-click <code>installer-windows.cmd</code> and accept the administrator prompt. "
             "Python and ffmpeg are installed if they are missing, and the page opens by itself.</p>"
             "<p class=\"tip\">Give the machine a fixed address in your router: the TV must always find it.</p>",
             "server/README.md"),
            ("Install the TV app",
             "On a Samsung TV, with Apps2Samsung from its catalogue. On Android TV, with Downloader: type "
             "luciole-tv.com/atv.",
             "<h4>Samsung TV: developer mode</h4>"
             "<p>Open the TV's Apps panel and type <strong>1 2 3 4 5</strong> on the remote. Turn Developer mode on, "
             "enter the IP address of the computer or phone you install from, then restart the TV.</p>"
             "<h4>Samsung TV: Apps2Samsung</h4>"
             "<p>Get <a href=\"https://apps2samsung.com/\">Apps2Samsung</a> (Windows, macOS, Linux, Android, iPhone), "
             "choose your TV, find <strong>Luciole</strong> in the catalogue and press Install. New releases then "
             "arrive as updates.</p>"
             "<h4>Android TV and Google TV</h4>"
             "<p>Install <strong>Downloader</strong> from the Play Store, type <code>luciole-tv.com/atv</code> and press Go. "
             "Allow Downloader to install apps when Android asks, then confirm. Up and Down change channel, and the "
             "menu key acts as Info.</p>"
             "<h4>First launch</h4>"
             "<p>Type the server's IP address (for example <code>192.168.1.20</code>), or choose "
             "<strong>Without a server</strong> to use Luciole as a simple player.</p>",
             "tv/README.md"),
            ("Add your subscription",
             "Xtream or M3U. Scan the QR code shown on the TV, type the details on your phone, and the catalogue "
             "arrives by itself.",
             "<h4>From your phone</h4>"
             "<p>On the TV, open <strong>Settings › Add a subscription</strong>: a QR code appears. Scan it with a phone "
             "on the same Wi-Fi, choose <strong>Xtream</strong> or <strong>M3U</strong>, type the address and the "
             "credentials from your provider, then tap <strong>Add to Luciole</strong>.</p>"
             "<p>Channels, movies and series arrive on the TV within a few minutes.</p>"
             "<h4>From the web page</h4>"
             "<p>Open <code>http://luciole.local:8765</code>, then the cog › <strong>Server</strong> › Subscriptions. "
             "<strong>Test the connection</strong> tries it before saving.</p>"
             "<p class=\"tip\">Your credentials stay on your server: the page never shows them again.</p>",
             "docs/USAGE.md"),
        ],
        "alone": "<strong>No server?</strong> The TV app can read your Xtream subscriptions or M3U playlists by itself, as "
                 "a simple player: live TV, the provider's guide, movies, series, favourites and resume. Recordings, "
                 "downloads and the Library need the server.",
        "away_h": "Away from home",
        "away_p": "The phone app follows you outside through a VPN, a private tunnel back to your home network: WireGuard "
                  "on your router, or Tailscale. The server is never opened to the Internet.",
        "away_how": "<h4>WireGuard on the router</h4>"
            "<p>If your router can do it (a FRITZ!Box, for example), add a WireGuard connection for your phone, scan "
            "the QR code it shows with the WireGuard app, and turn the tunnel on when you are out. In Luciole, the "
            "<strong>At home</strong> address is then enough.</p>"
            "<h4>Behind your provider's box</h4>"
            "<p>If your router is plugged behind the provider's modem, the tunnel works on home Wi-Fi but not on 4G. "
            "Forward the WireGuard <strong>UDP</strong> port to your router in the provider's box, and use a "
            "dynamic DNS name (DuckDNS, for example) as the tunnel's endpoint.</p>"
            "<h4>Tailscale</h4>"
            "<p>Nothing to set on the router: install Tailscale on the server machine and on the phone, then put the "
            "server's Tailscale address in <strong>Away from home</strong>.</p>"
            "<p class=\"tip\">Never open the server's port 8765 on your router: the VPN is the only door.</p>",
        "away_doc": "docs/AWAY.md",
        "privacy_h": "Your credentials stay home",
        "privacy_p": "Subscription credentials live in the server's configuration file. The web page never shows them, "
                     "backups never contain them, and nothing leaves your network except the streams you watch.",
        "foot1": "Luciole is free software under the GPL-3.0 licence.",
        "foot2": "It provides no content and no subscription.",
        "foot_links": [(REPO, "Source code"), (REPO + "/releases", "Releases"), (BLOB + "CHANGELOG.md", "What's new")],
    },
    "fr": {
        "lang": "fr", "other": "en", "other_label": "English", "other_href": "../",
        "title": "Luciole : le direct, les films et les séries de vos abonnements IPTV",
        "desc": "Un lecteur IPTV libre et gratuit pour téléviseurs Samsung, Android TV, téléphones, navigateur et Linux, avec un petit serveur "
                "à la maison pour le guide, les enregistrements et votre bibliothèque.",
        "skip": "Aller au contenu",
        "nav": [("#screens", "Écrans"), ("#features", "Fonctions"), ("#install", "Installer"), (REPO, "GitHub")],
        "h1": "Petite lumière,<br><i>grand écran.</i>",
        "lede": "Luciole met le direct, les films et les séries de vos abonnements IPTV sur votre téléviseur Samsung ou "
                "Android TV, votre téléphone, votre navigateur et votre ordinateur, avec une interface pensée pour la télécommande.",
        "get": "Télécharger Luciole " + VERSION, "guide": "Lire le guide d'installation",
        "free": "Libre et gratuit (GPL-3.0). Luciole ne fournit ni chaînes ni abonnement : il lit ceux que vous avez déjà.",
        "hero_alt": "L'accueil de Luciole sur un téléviseur : le bandeau d'une nouvelle série, puis les chaînes regardées récemment",
        "screens_h": "Un serveur à la maison, tous les écrans",
        "screens_p": "Un petit serveur fait le travail lourd : catalogue, guide des programmes, images, enregistrements. "
                     "Les écrans, eux, ne font qu'afficher et lire. L'appli TV fonctionne aussi seule, en lecteur simple.",
        "th": ("Où", "Ce que c'est", "État"),
        "rows": [
            ("Téléviseurs Samsung", "L'appli TV (Tizen), dans le catalogue Apps2Samsung", "ok", "Disponible"),
            ("Android TV", "La même appli TV, pour les boîtiers, clés et téléviseurs Android TV et Google TV", "ok", "Disponible"),
            ("Téléphones Android", "Avec le serveur, à la maison ou dehors par un VPN", "ok", "Disponible"),
            ("Tout navigateur", "Regarder, ranger et configurer, depuis un PC, une tablette ou un téléphone", "ok", "Disponible"),
            ("PC sous Linux", "Une appli de bureau avec mpv, pour le bureau ou le salon", "ok", "Disponible"),
            ("Le serveur", "Debian (conteneur Proxmox, Raspberry Pi, PC) ou Windows 10 et 11", "ok", "Disponible"),
            ("Téléviseurs LG", "La même appli, pour plus de téléviseurs", "soon", "À venir"),
        ],
        "f": [
            ("tv-live", "Le direct, avec l'image à côté de la liste",
             ["Les catégories à gauche, vos chaînes avec ce qui passe, et la chaîne en grand à droite. OK une fois "
              "pour l'aperçu, deux fois pour le plein écran."],
             ["Plusieurs abonnements mélangés dans une seule liste, chacun avec sa pastille",
              "Sources de secours : si une chaîne coupe, une autre prend le relais",
              "La mosaïque de toutes les chaînes, à une touche"],
             "La TV en direct : les catégories, la liste des chaînes et un film dans l'aperçu"),
            ("tv-guide", "Un vrai guide en grille",
             ["Les chaînes en colonne, les heures en ligne, le résumé du programme en dessous. Regarder, enregistrer, "
              "ou remonter le temps avec le replay quand la chaîne en a un."],
             ["Résumés et images récupérés chaque nuit sur les sites TV, par le grabber intégré",
              "Enregistrer un programme ou une plage horaire, sur le serveur, jamais sur la TV"],
             "Le guide plein écran, un programme choisi"),
            ("tv-movie", "Des films et des séries qui ont de l'allure",
             ["Grands fonds, acteurs, bande-annonce, reprise là où vous en étiez, et l'épisode suivant tout seul."],
             ["Vos films et séries d'un NAS, à côté du catalogue",
              "Arborescences Kodi, Plex et Jellyfin comprises",
              "La Bibliothèque : votre sélection, dans vos catégories"],
             "La fiche d'un film avec son fond, les boutons pour regarder et les acteurs"),
            ("web-dashboard", "Et dans le navigateur",
             ["Le même serveur sert une page web : regarder le direct et les films, lire le guide, et tout régler "
              "sans terminal."],
             ["Les bouquets au glisser-déposer, fusionnés entre fournisseurs",
              "Un abonnement s'ajoute depuis le téléphone, par code QR",
              "Sauvegarde et restauration de tous les réglages"],
             "Le tableau de bord web : un nouveau film dans le carrousel, la dernière chaîne regardée en dessous"),
        ],
        "phone_h": "Dans la poche aussi",
        "phone_p": "L'appli Android pour téléphone lit depuis le même serveur : vos chaînes, le guide, les films et les "
                   "séries, la reprise là où vous vous êtes arrêté sur la TV, et votre Bibliothèque. À la maison en "
                   "Wi-Fi, ou dehors par un VPN.",
        "phone_alt": ("L'accueil de l'appli téléphone : titre à l'affiche, reprise, vos chaînes",
                      "La fiche d'un film sur le téléphone, avec Reprendre et Ajouter à la Bibliothèque",
                      "La Bibliothèque sur le téléphone : les films d'horreur par catégorie"),
        "install_h": "En route en trois étapes", "how": "Voir comment", "close": "Fermer", "more": "Tous les détails sont dans le guide complet sur GitHub.",
        "steps": [
            ("Installer le serveur",
             "Sur une machine allumée en permanence : un conteneur Proxmox, un Raspberry Pi ou un PC sous Debian, ou "
             "un PC Windows. Une commande, puis un assistant dans le navigateur.",
             "<h4>Sous Debian, Raspberry Pi OS ou dans un conteneur Proxmox</h4>"
             "<p>Téléchargez <a href=\"" + DL + "luciole-server-" + VERSION + ".tar.gz\">luciole-server-" + VERSION + ".tar.gz</a>, "
             "copiez-le sur la machine, puis en root :</p>"
             "<pre><code>tar xzf luciole-server-" + VERSION + ".tar.gz\ncd luciole-server\nsh install.sh</code></pre>"
             "<p>À la fin, ouvrez l'adresse affichée (<code>http://…:8765/assistant</code>) : l'assistant demande votre "
             "abonnement et explique le réglage du téléviseur.</p>"
             "<h4>Sous Windows 10 ou 11</h4>"
             "<p>Téléchargez <a href=\"" + DL + "luciole-server-" + VERSION + "-windows.zip\">luciole-server-" + VERSION + "-windows.zip</a>, "
             "décompressez-le, double-cliquez sur <code>installer-windows.cmd</code> et acceptez la demande "
             "d'administrateur. Python et ffmpeg s'installent s'ils manquent, et la page s'ouvre toute seule.</p>"
             "<p class=\"tip\">Donnez à la machine une adresse fixe dans votre modem : le téléviseur doit toujours la retrouver.</p>",
             "server/LISEZMOI.md"),
            ("Installer l'appli TV",
             "Sur une TV Samsung, avec Apps2Samsung depuis son catalogue. Sur Android TV, avec Downloader : tapez "
             "luciole-tv.com/atv.",
             "<h4>TV Samsung : le mode développeur</h4>"
             "<p>Ouvrez le panneau Applications du téléviseur et tapez <strong>1 2 3 4 5</strong> sur la télécommande. "
             "Activez Developer mode, indiquez l'adresse IP de l'ordinateur ou du téléphone qui installe, puis "
             "redémarrez la TV.</p>"
             "<h4>TV Samsung : Apps2Samsung</h4>"
             "<p>Installez <a href=\"https://apps2samsung.com/\">Apps2Samsung</a> (Windows, macOS, Linux, Android, iPhone), "
             "choisissez votre TV, cherchez <strong>Luciole</strong> dans le catalogue et appuyez sur Installer. Les "
             "nouvelles versions arrivent ensuite en mise à jour.</p>"
             "<h4>Android TV et Google TV</h4>"
             "<p>Installez <strong>Downloader</strong> depuis le Play Store, tapez <code>luciole-tv.com/atv</code> et appuyez "
             "sur Go. Autorisez Downloader à installer des applis quand Android le demande, puis confirmez. Haut et Bas "
             "changent de chaîne, et la touche menu sert d'Info.</p>"
             "<h4>Premier lancement</h4>"
             "<p>Tapez l'adresse IP du serveur (par exemple <code>192.168.1.20</code>), ou choisissez "
             "<strong>Sans serveur</strong> pour utiliser Luciole en lecteur simple.</p>",
             "tv/LISEZMOI.md"),
            ("Ajouter votre abonnement",
             "Xtream ou M3U. Scannez le code QR affiché sur la TV, tapez les informations sur le téléphone, et le "
             "catalogue arrive tout seul.",
             "<h4>Depuis le téléphone</h4>"
             "<p>Sur la TV, ouvrez <strong>Réglages › Ajouter un abonnement</strong> : un code QR s'affiche. Scannez-le "
             "avec un téléphone sur le même Wi-Fi, choisissez <strong>Xtream</strong> ou <strong>M3U</strong>, tapez "
             "l'adresse et les identifiants de votre fournisseur, puis <strong>Ajouter à Luciole</strong>.</p>"
             "<p>Chaînes, films et séries arrivent sur la TV en quelques minutes.</p>"
             "<h4>Depuis la page web</h4>"
             "<p>Ouvrez <code>http://luciole.local:8765</code>, puis la roue dentée › <strong>Serveur</strong> › "
             "Abonnements. <strong>Tester la connexion</strong> l'essaie avant d'enregistrer.</p>"
             "<p class=\"tip\">Vos identifiants restent sur votre serveur : la page ne les montre plus jamais.</p>",
             "docs/UTILISATION.md"),
        ],
        "alone": "<strong>Pas de serveur ?</strong> L'appli TV peut lire elle-même vos abonnements Xtream ou listes M3U, en "
                 "lecteur simple : direct, guide du fournisseur, films, séries, favoris et reprise. Les enregistrements, "
                 "les téléchargements et la Bibliothèque demandent le serveur.",
        "away_h": "Hors de la maison",
        "away_p": "L'appli téléphone vous suit dehors grâce à un VPN, un tunnel privé vers le réseau de la maison : "
                  "WireGuard sur votre box, ou Tailscale. Le serveur n'est jamais ouvert sur Internet.",
        "away_how": "<h4>WireGuard sur la box</h4>"
            "<p>Si votre box sait le faire (une FRITZ!Box, par exemple), ajoutez une connexion WireGuard pour votre "
            "téléphone, scannez le code QR affiché avec l'appli WireGuard, et activez le tunnel quand vous êtes dehors. "
            "Dans Luciole, l'adresse <strong>À la maison</strong> suffit alors.</p>"
            "<h4>Derrière la box du fournisseur</h4>"
            "<p>Si votre routeur est branché derrière le modem du fournisseur, le tunnel marche sur le Wi-Fi de la "
            "maison mais pas en 4G. Dans la box du fournisseur, redirigez le port <strong>UDP</strong> de WireGuard "
            "vers votre routeur, et prenez un nom de DNS dynamique (DuckDNS, par exemple) comme point de terminaison "
            "du tunnel.</p>"
            "<h4>Tailscale</h4>"
            "<p>Rien à régler sur la box : installez Tailscale sur la machine du serveur et sur le téléphone, puis "
            "mettez l'adresse Tailscale du serveur dans <strong>À l'extérieur</strong>.</p>"
            "<p class=\"tip\">N'ouvrez jamais le port 8765 du serveur dans votre box : le VPN est la seule porte.</p>",
        "away_doc": "docs/EXTERIEUR.md",
        "privacy_h": "Vos identifiants restent à la maison",
        "privacy_p": "Les identifiants des abonnements vivent dans le fichier de configuration du serveur. La page web ne "
                     "les montre jamais, les sauvegardes ne les contiennent jamais, et rien ne sort de chez vous à part "
                     "les flux que vous regardez.",
        "foot1": "Luciole est un logiciel libre, sous licence GPL-3.0.",
        "foot2": "Il ne fournit aucun contenu ni aucun abonnement.",
        "foot_links": [(REPO, "Code source"), (REPO + "/releases", "Versions"), (BLOB + "CHANGELOG.fr.md", "Nouveautés")],
    },
}


# empreinte de la feuille de style : chaque changement donne une nouvelle adresse, que ni Cloudflare ni le
# navigateur n'ont en cache
CSS_V = __import__("hashlib").sha1(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "style.css"), "rb").read()).hexdigest()[:8]


def img(base, name, alt, cls="", eager=False):
    return ('<img src="%sassets/img/%s-1600.jpg" srcset="%sassets/img/%s-960.jpg 960w, %sassets/img/%s-1600.jpg 1600w" '
            'sizes="(max-width: 900px) 100vw, 60vw" width="1600" height="900" alt="%s"%s%s>'
            % (base, name, base, name, base, name, html.escape(alt), ' class="%s"' % cls if cls else "",
               "" if eager else ' loading="lazy" decoding="async"'))


def page(t):
    base = "" if t["lang"] == "en" else "../"
    url = (SITE + ("/" if t["lang"] == "en" else "/fr/")) if SITE else ""
    other_url = (SITE + ("/fr/" if t["lang"] == "en" else "/")) if SITE else ""
    social = (SITE + "/assets/img/social-%s.jpg" % t["lang"]) if SITE else base + "assets/img/social-%s.jpg" % t["lang"]
    e = html.escape
    out = ['<!doctype html>', '<html lang="%s">' % t["lang"], "<head>", '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           "<title>%s</title>" % e(t["title"]), '<meta name="description" content="%s">' % e(t["desc"]),
           '<meta name="theme-color" content="#0E1310">',
           '<link rel="icon" type="image/png" href="%sassets/img/icon.png">' % base,
           '<link rel="stylesheet" href="%sassets/style.css?v=%s">' % (base, CSS_V),
           '<meta property="og:type" content="website">', '<meta property="og:title" content="%s">' % e(t["title"]),
           '<meta property="og:description" content="%s">' % e(t["desc"]),
           '<meta property="og:image" content="%s">' % e(social), '<meta name="twitter:card" content="summary_large_image">']
    if url:
        out += ['<link rel="canonical" href="%s">' % url, '<meta property="og:url" content="%s">' % url,
                '<link rel="alternate" hreflang="%s" href="%s">' % (t["lang"], url),
                '<link rel="alternate" hreflang="%s" href="%s">' % (t["other"], other_url)]
    out += ["</head>", "<body>", '<a class="skip" href="#main">%s</a>' % e(t["skip"]),
            '<header class="wrap top"><a class="brand" href="%s"><span class="dot" aria-hidden="true"></span>luciole</a><nav>'
            % ("./" if t["lang"] == "en" else "./")]
    out += ['<a href="%s">%s</a>' % (h, e(l)) for h, l in t["nav"]]
    out += ['<a class="lang" href="%s" hreflang="%s" lang="%s">%s</a>' % (t["other_href"], t["other"], t["other"], t["other_label"]),
            "</nav></header>", '<main id="main">',
            '<div class="wrap hero"><h1>%s</h1><p class="lede">%s</p>' % (t["h1"], e(t["lede"])),
            '<div class="actions"><a class="btn main" href="%s">%s</a><a class="btn" href="#install">%s</a></div>'
            % (RELEASE, e(t["get"]), e(t["guide"])),
            '<p class="small">%s</p>' % e(t["free"]),
            '<figure class="tv" style="margin-bottom:0"><div class="screen">%s</div><div class="stand" aria-hidden="true"></div></figure></div>'
            % img(base, "tv-home", t["hero_alt"], eager=True)]
    # plateformes
    out += ['<section id="screens" class="wrap"><h2>%s</h2><p class="intro">%s</p><table><thead><tr>%s</tr></thead><tbody>'
            % (e(t["screens_h"]), e(t["screens_p"]), "".join("<th>%s</th>" % e(h) for h in t["th"]))]
    for a, b, k, s in t["rows"]:
        out.append('<tr><td>%s</td><td>%s</td><td class="%s">%s</td></tr>' % (e(a), e(b), k, e(s)))
    out.append("</tbody></table></section>")
    # fonctions
    out.append('<section id="features" class="wrap" style="padding-top:8px">')
    for i, (shot, h, ps, items, alt) in enumerate(t["f"]):
        out.append('<div class="feature%s"><div class="copy"><h2>%s</h2>%s<ul>%s</ul></div><div class="shot">%s</div></div>'
                   % (" flip" if i % 2 else "", e(h), "".join("<p>%s</p>" % e(p) for p in ps),
                      "".join("<li>%s</li>" % e(x) for x in items), img(base, shot, alt)))
    out.append("</section>")
    # le téléphone : trois captures dans un cadre de téléphone
    out.append('<section id="phone" class="wrap"><h2>%s</h2><p class="intro">%s</p><div class="phones">%s</div></section>'
               % (e(t["phone_h"]), e(t["phone_p"]), "".join(
                   '<figure class="phone"><img src="%sassets/img/%s-540.jpg" width="540" height="1200" alt="%s" '
                   'loading="lazy" decoding="async"></figure>' % (base, n, e(a))
                   for n, a in zip(("phone-home", "phone-movie", "phone-library"), t["phone_alt"]))))
    # installation
    out.append('<section id="install" class="wrap"><h2>%s</h2><ol class="steps">' % e(t["install_h"]))
    dialogs = []
    for i, (h, p, how, doc) in enumerate(t["steps"], 1):
        out.append('<li><h3>%s</h3><p>%s</p><button class="how" type="button" data-open="how%d">%s</button></li>'
                   % (e(h), e(p), i, e(t["how"])))
        dialogs.append('<dialog id="how%d" aria-labelledby="how%d-t"><div class="dlg"><header><span class="num">%d</span>'
                       '<h3 id="how%d-t">%s</h3><button class="x" type="button" data-close aria-label="%s">&times;</button></header>'
                       '%s<p class="more"><a href="%s" target="_blank" rel="noopener">%s</a></p></div></dialog>'
                       % (i, i, i, i, e(h), e(t["close"]), how, BLOB + doc, e(t["more"])))
    out.append('</ol><div class="note"><p>%s</p></div></section>' % t["alone"])
    # hors de la maison : un paragraphe, et sa fenêtre « Voir comment »
    out.append('<section id="away" class="wrap"><h2>%s</h2><p class="intro">%s</p>'
               '<button class="how" type="button" data-open="away-dlg">%s</button></section>'
               % (e(t["away_h"]), e(t["away_p"]), e(t["how"])))
    dialogs.append('<dialog id="away-dlg" aria-labelledby="away-t"><div class="dlg"><header>'
                   '<h3 id="away-t">%s</h3><button class="x" type="button" data-close aria-label="%s">&times;</button></header>'
                   '%s<p class="more"><a href="%s" target="_blank" rel="noopener">%s</a></p></div></dialog>'
                   % (e(t["away_h"]), e(t["close"]), t["away_how"], BLOB + t["away_doc"], e(t["more"])))
    out += dialogs
    out.append('''<script>
{ // fenêtres « Voir comment » : ouvrir, fermer (bouton, Échap, clic à côté)
  for (const b of document.querySelectorAll('[data-open]')) b.addEventListener('click', () => document.getElementById(b.dataset.open).showModal());
  for (const d of document.querySelectorAll('dialog')) {
    d.addEventListener('click', ev => { if (ev.target === d || ev.target.closest('[data-close]')) d.close(); });
  }
}
</script>''')
    out.append('<section class="wrap"><h2>%s</h2><p class="intro">%s</p></section>' % (e(t["privacy_h"]), e(t["privacy_p"])))
    out += ["</main>", '<footer><div class="wrap"><div><a class="brand" href="%s"><span class="dot" aria-hidden="true"></span>luciole</a>'
            % ("./"), '<p style="margin-top:16px">%s %s</p></div><nav>%s</nav></div></footer>'
            % (e(t["foot1"]), e(t["foot2"]), "".join('<a href="%s">%s</a>' % (u, e(l)) for u, l in t["foot_links"])),
            "</body>", "</html>", ""]
    return "\n".join(out)


for lang, t in T.items():
    path = os.path.join(HERE, "index.html" if lang == "en" else os.path.join("fr", "index.html"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page(t))
    print(path)
