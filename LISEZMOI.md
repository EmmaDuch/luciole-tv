# Luciole

![Luciole : petite lumière, grand écran](images/presentation-fr.png)

Site : **[luciole-tv.com/fr](https://luciole-tv.com/fr/)**

**Luciole** met le direct, les films et les séries de vos abonnements IPTV sur votre téléviseur, dans votre
navigateur et sur votre ordinateur, avec une interface pensée pour la télécommande. Un petit serveur à la maison
fait le travail lourd : catalogue, guide des programmes, images, enregistrements. Les écrans, eux, ne font
qu'afficher et lire.

*[English version](README.md)*

## Ce que vous obtenez

| | Où | État |
|---|---|---|
| **Appli TV** | téléviseurs Samsung (Tizen), dans le catalogue Apps2Samsung | disponible |
| **Appli TV pour Android TV** | boîtiers, clés et téléviseurs Android TV et Google TV | disponible |
| **Appli téléphone** | téléphones et tablettes Android, à la maison ou dehors par un VPN | disponible |
| **Page web** | n'importe quel navigateur de la maison : regarder, organiser, configurer | disponible |
| **Serveur** | Debian (conteneur Proxmox, Raspberry Pi, PC) ou Windows 10/11 | disponible |
| **Appli pour ordinateur** | Linux (Qt + mpv) | disponible |
| Téléviseurs LG (webOS), appli pour ordinateur sous Windows | | à venir |

L'appli TV fonctionne aussi **sans serveur**, en lecteur simple qui lit vos abonnements lui-même. Le serveur ajoute
les enregistrements, les téléchargements, la Bibliothèque, le guide complet et la page web.

## Fonctions

**Sur le téléviseur**

- Un menu latéral, un accueil avec les nouveaux films et séries de vos abonnements, puis vos chaînes récentes,
  ce qui est à reprendre, les films, les séries et les chaînes favorites.
- La **TV en direct** avec les catégories, la liste des chaînes et ce qui passe, un grand aperçu ; un **guide en
  grille** plein écran ; la **mosaïque** de toutes les chaînes sur la touche droite.
- Un lecteur avec la liste des chaînes et le guide flottants sur l'image, le replay et « depuis le début », les
  pistes audio et sous-titres, le format de l'image et un bouton **Enregistrer**.
- **Plusieurs abonnements à la fois** (Xtream Codes ou listes M3U), mélangés dans une seule liste de chaînes, avec
  une pastille pour chacun. Un abonnement s'ajoute **depuis le téléphone** en scannant un code QR.
- La **Bibliothèque** : votre propre sélection de films et de séries, dans vos propres catégories.
- **Vos médias** : les films et séries d'un NAS, à côté du catalogue, avec affiches et fiches (arborescences Kodi,
  Plex et Jellyfin comprises).
- Reprise, historique, favoris, code parental, économiseur d'écran, six thèmes de couleur, français et anglais.
- **Démarrage automatique** : quand le téléviseur s'allume, c'est Luciole qui s'ouvre, pas l'accueil Samsung.

**Dans le navigateur**

- Regarder le direct, le replay, les films et les séries dans le navigateur, avec le guide en grille et un tableau de bord.
- **Configuration sans terminal** : abonnements, réseau, TMDB, stockage, sauvegarde et restauration.
- Des **éditeurs** pour vos bouquets (glisser-déposer, bouquets fusionnés entre fournisseurs, sources de secours
  d'une chaîne), les noms des chaînes, les logos, les affiches, l'association au guide et les verrous parentaux.
- **Enregistrements et téléchargements** sur le serveur ou un partage réseau, « Regarder et garder » pour les séries.
- Un **grabber du guide** intégré, qui va chercher résumés et images des programmes sur les sites TV.

![L'accueil sur le téléviseur](images/tv-home.png)

![La TV en direct avec l'aperçu](images/tv-live.png)

![Le guide en grille](images/tv-guide.png)

![Le tableau de bord dans le navigateur](images/web-dashboard.png)

## Pour commencer

1. **Installer le serveur**, sur une machine Linux toujours allumée ([server/LISEZMOI.md](server/LISEZMOI.md)),
   ou sur un PC Windows ([server/windows/LISEZMOI-WINDOWS.md](server/windows/LISEZMOI-WINDOWS.md)).
2. **Installer l'appli TV** : avec Apps2Samsung sur une TV Samsung ([tv/LISEZMOI.md](tv/LISEZMOI.md)), ou depuis
   son APK sur Android TV ([android/LISEZMOI.md](android/LISEZMOI.md)). L'appli téléphone s'y trouve aussi.
3. **Ajouter votre abonnement** : depuis la page web, ou depuis votre téléphone avec le code QR affiché sur la TV.
4. Chaque écran et chaque touche de la télécommande : [docs/UTILISATION.md](docs/UTILISATION.md). Hors de la
   maison : [docs/EXTERIEUR.md](docs/EXTERIEUR.md).

Les fichiers sont sur la page [Releases](https://github.com/EmmaDuch/luciole-tv/releases) :
`luciole-server-1.2.0.tar.gz` (serveur Linux), `luciole-server-1.2.0-windows.zip` (serveur Windows),
`Luciole.wgt` (appli TV Samsung), `Luciole-androidtv.apk` (appli Android TV), `Luciole-phone.apk` (appli
téléphone) et `luciole-desktop-0.4.0-arch.tar.gz` (appli pour ordinateur, paquet Arch Linux).

Ce qu'il faut :

- un abonnement IPTV au format **Xtream Codes** (adresse, identifiant, mot de passe) ou une **liste M3U** ;
- un téléviseur **Samsung sous Tizen** en mode développeur, ou un boîtier ou téléviseur **Android TV / Google TV** ;
- pour le serveur : une machine sur le réseau de la maison, sous **Debian 12 ou 13** (ou Raspberry Pi OS 64 bits),
  ou sous **Windows 10 ou 11**.

## Vie privée et sécurité

- Vos identifiants d'abonnement restent dans le fichier de configuration du serveur. La page web ne les montre
  jamais, et les sauvegardes ne les contiennent jamais.
- Le serveur est fait pour le réseau de la maison. N'ouvrez pas son port (8765) sur Internet dans votre modem :
  hors de la maison, passez par un VPN ([docs/EXTERIEUR.md](docs/EXTERIEUR.md)).
- Un mot de passe d'administration, facultatif, protège la configuration, et un mot de passe d'accès (`token`),
  facultatif lui aussi, protège tout le serveur si d'autres personnes utilisent votre réseau.

## Pour aller plus loin

- [CHANGELOG.fr.md](CHANGELOG.fr.md) : ce qui change à chaque version.
- [desktop/LISEZMOI.md](desktop/LISEZMOI.md) : l'appli pour ordinateur sous Linux.
- [android/LISEZMOI.md](android/LISEZMOI.md) : les applis Android TV et téléphone.
- [maquette/](maquette/) : de faux fournisseurs et un faux TMDB, pour essayer Luciole et refaire les captures sans
  vrai abonnement.

## Licence

GPL-3.0. Voir [LICENSE](LICENSE).

Luciole ne fournit aucun contenu ni aucun abonnement : il lit les abonnements que vous possédez déjà.
