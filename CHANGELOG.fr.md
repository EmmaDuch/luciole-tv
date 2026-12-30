# Changements

*[English version](CHANGELOG.md)*

## 1.2.0

Luciole arrive sur **Android TV**, et l'appli téléphone grandit. Le serveur, l'appli de la TV Samsung et leurs
réglages se reprennent tels quels depuis la 1.1.0.

### Android TV (nouveau)

- `Luciole-androidtv.apk` : l'appli TV pour Android TV et Google TV (boîtiers, clés et téléviseurs). C'est l'appli
  de la TV Samsung elle-même, avec les mêmes écrans et réglages, lue par le lecteur vidéo d'Android. Elle
  fonctionne avec le serveur ou sans, en lecteur simple.
- Faite pour les télécommandes Android, qui n'ont souvent ni touches de couleur ni touches de chaîne : Haut et Bas
  changent de chaîne dans le direct en plein écran, la touche menu sert d'Info, l'appui long sur OK marche comme
  sur les TV Samsung, et la saisie ouvre une fenêtre Android avec le clavier à l'écran.
- S'installe avec Downloader sur la télé : tapez `luciole-tv.com/atv`. Voir [android/LISEZMOI.md](android/LISEZMOI.md).

### Appli téléphone

- En **français et en anglais**, selon la langue du téléphone.
- Nouvel onglet **Bibliothèque**, et un bouton « Ajouter à la Bibliothèque » sur les fiches des films et des séries.
  La recherche passe en haut de l'écran.
- Les durées et le temps restant sont justes (« 1 h 41 », « 1 h 21 restantes ») : c'étaient des secondes affichées
  comme des minutes.
- **Sous-titres** : le lecteur affiche son bouton des sous-titres quand la vidéo en a.
- **Hors de la maison** : quand le téléphone change de réseau (Wi-Fi vers 4G et VPN), l'appli retrouve le serveur
  toute seule. Un nouveau guide explique WireGuard, y compris avec un routeur derrière la box du fournisseur :
  [docs/EXTERIEUR.md](docs/EXTERIEUR.md).
- Un onglet ne rouvre plus les Réglages ou la Recherche laissés ouverts dessus.

### Publications

- Deux APK à chaque version, `Luciole-androidtv.apk` et `Luciole-phone.apk`, aussi sous un nom fixe pour que le
  lien « dernière version » ne change jamais.

## 1.1.0

La version 1.1.0 rassemble plus d'une centaine de versions de travail. Luciole change de visage, inspiré d'IPTVnator,
gagne une page web bien plus riche et un serveur pour Windows. Le serveur, l'appli TV et leurs réglages reprennent
ceux de la 1.0 : installez le nouveau serveur par-dessus l'ancien et la nouvelle appli par-dessus l'ancienne.

### Appli TV

- **Nouvelle interface** : un menu fixe à gauche (Accueil, TV, Films, Séries, Favoris, Historique, Bibliothèque,
  Recherche, Réglages), le focus dans la couleur du thème, la chaîne en cours et l'heure en bas du menu.
- **Accueil** : un large bandeau des nouveaux films et séries de vos abonnements (résumé, Regarder, Fiche), puis
  des rangées chaînes récentes, reprise de lecture, films, séries et chaînes favorites.
- **TV en direct** : les catégories à gauche, la liste des chaînes avec le programme en cours et sa progression, un
  grand aperçu à droite. Un **guide en grille** plein écran (maintenant, avant, après, jour par jour).
- **Lecteur** : liste des chaînes et guide flottants sur l'image (transparence réglable), menu rapide, bouton
  **Enregistrer**, fiches de programme avec un résumé court et le complet en grand, écran « épisode suivant »,
  sous-titres plus propres (plus de codes `{\an8}`, les sous-titres « en haut » s'affichent en haut).
- **Sans serveur** : l'appli peut aussi lire elle-même vos abonnements Xtream ou listes M3U, en lecteur simple
  (direct, guide du fournisseur, films et séries, favoris, reprise, sources de secours). Les enregistrements,
  les téléchargements et la Bibliothèque demandent le serveur.
- **Ajouter un abonnement depuis le téléphone** : la TV affiche un code QR, l'adresse et les identifiants se tapent sur le téléphone.
- **Économiseur d'écran**, et une jauge d'abonnement dans la couleur du thème, orange 30 jours avant la fin, rouge 7 jours avant.
- Tris pour les films, les séries et la Bibliothèque ; acteurs et qualité vidéo sur les fiches ; l'image du programme pendant le zapping.
- La langue suit celle du téléviseur : français si la TV est en français, anglais sinon (toujours modifiable dans les Réglages).

### Page web

- **Refaite** : une barre d'icônes pour regarder (Tableau de bord, TV en direct, Chaînes favorites, Guide TV, Replay,
  Enregistrements, Films, Séries, Bibliothèque, Téléchargements), une barre du haut avec la recherche (Ctrl+K), le thème et la langue. Tout le reste est sous la
  roue dentée, dans **Configuration**.
- **Tableau de bord** : un carrousel des nouveautés et la dernière chaîne regardée en grand (programme, résumé, progression).
- **Regarder dans le navigateur** : direct, replay, films et séries, avec trois lecteurs au choix (HTML5, Video.js,
  ArtPlayer), un relais direct pour démarrer vite et ffmpeg en secours (son AC3, .mkv…), langue audio et sous-titres,
  avance et recul, reprise d'un appareil à l'autre.
- **Guide en grille**, Films et Séries par catégorie, Bibliothèque par catégorie, fiches avec Regarder, Reprendre et Depuis le début.
- **Configuration sans terminal** : abonnements (Xtream ou liste M3U, à taper sur le téléphone via un QR code),
  réseau, TMDB, synchronisation, un mot de passe d'administration facultatif, et **sauvegarde et restauration**
  de tous les réglages.
- **Éditeurs** : vos bouquets par glisser-déposer, **bouquets fusionnés** entre plusieurs fournisseurs, chaînes masquées
  une à une, sources de secours pour une chaîne, règles de noms (nettoyage, séparation des versions originales),
  affiches et fonds TMDB, code parental.
- **Enregistrements et téléchargements** : enregistrer un programme ou une plage horaire, regarder pendant
  l'enregistrement, « Regarder et garder » pour les séries ; partages réseau.
- **Gestionnaire de fichiers** (`/fichiers`) : parcourir les dossiers de la médiathèque, lire les fichiers texte, écrire
  les informations TMDB (.nfo et images) à côté d'un film ou d'une série.
- **Récupérateur de guide intégré** (iptv-org/epg) : pays des chaînes, test et classement des sites de guide, choix chaîne par chaîne.
- Logos teintés dans la couleur du thème (par appareil), quatre thèmes de couleur en plus, et l'outil
  `luciole-tester-chaines`, qui teste toutes les chaînes d'un bouquet sur toutes leurs sources.
- La langue suit celle du navigateur : français si le navigateur est en français, anglais sinon. Toute la page est
  désormais traduite en anglais, gestionnaire de fichiers et page d'ajout d'abonnement sur le téléphone compris.

### Serveur

- **Version Windows** : un zip avec `installer-windows.cmd`, qui installe lui-même Python et ffmpeg.
- **Commande à distance des appareils** (`/api/remote/…`) : l'appli TV, la page web et l'appli de bureau disent ce
  qu'elles lisent, et un autre outil (domotique…) peut leur envoyer une chaîne, un film ou un épisode, et lecture,
  pause, suivant, précédent ou arrêt. Un ordre de lecture peut demander de partir du début.
- Le fournisseur est ménagé : moins de requêtes, une connexion par abonnement, des sessions bien fermées.

### Appli de bureau (Linux)

- **Nouveau** : Luciole pour ordinateur (Qt + mpv) : direct et guide, films et séries, enregistrements, Bibliothèque,
  choix de la piste audio et des sous-titres. Un paquet Arch Linux se construit avec `outils/paquet-desktop.sh`.

### Appli Android pour téléphone (aperçu)

- `Luciole-1.1.0.apk` est un **premier aperçu** de Luciole pour téléphone Android (Kotlin, Media3) : accueil, direct,
  films, séries, recherche, image dans l'image et reprise. Il est fabriqué automatiquement depuis le dépôt à chaque
  version.
- Il **demande le serveur Luciole**, est **en français seulement** pour l'instant et n'a pas encore reçu la nouvelle
  interface de la 1.1.0. Il n'est pas fait pour Android TV : une version Android TV de l'appli TV est la prochaine étape.

## 1.0.1 — 21 novembre 2026

- Lecteur : un **titre ou une ligne d'infos trop longs défilent** lentement au lieu d'être coupés.
- Fiches : **réalisation et distribution** aussi sur les séries (« Création : … · Avec : … ») ; quand le fournisseur
  ne donne aucun nom, TMDB complète (films et séries).
- Direct : la barre du lecteur montre le **numéro de la chaîne à gauche et son logo en grand à droite**, sans répéter le nom
  (le nom reste quand la chaîne n'a pas de logo).
- **Logo du titre** sur les fiches des films et des séries (abonnements et médiathèque) : celui choisi à la main,
  sinon le `clearlogo.png` posé à côté, sinon celui de TMDB (langue de l'interface, puis anglais). Il se choisit
  dans la page web parmi tous les logos TMDB, par adresse web ou depuis le PC.
- **Bande-annonce à la main** : un lien YouTube dans la fiche (page web) remplace celle du fournisseur ou de TMDB.
- Direct : après une coupure, la chaîne est **relancée tout de suite** (avant les essais espacés), et une image figée
  est repérée plus vite (10 s plus la durée du tampon, au lieu de 20 s).
- Direct : la **liste des chaînes** affiche les programmes à jour dès l'ouverture (plus seulement ceux des chaînes
  déjà regardées) et se ferme seule après 10 secondes sans appui ; la **mosaïque** se ferme seule après 30 secondes.
- Médiathèque, **versions d'un film** mieux distinguées : le nom de l'édition est lu aussi entre parenthèses ou crochets
  (« (The Remus Cut) », « [Version 35 MM] ») et dans `{edition-…}`, la durée de chaque version est affichée,
  et **Nommer la version** (page web, Médiathèque) permet de lui donner un nom à la main.
- Accueil : le grand bandeau ne montre plus que **les nouveautés des abonnements** : quatre films et quatre séries,
  pris dans le bouquet « Nouveautés » du fournisseur s'il en a un, sinon les derniers ajoutés (la médiathèque
  n'y figure pas). La reprise reste dans la rangée « Reprendre la lecture » juste en dessous.
- **Ajouter une chaîne à la main** depuis la page web (onglet Chaînes) : un lien de flux, ou une liste M3U
  (adresse ou contenu collé). Elles arrivent dans le bouquet « Mes liens » et peuvent aller directement
  dans un de vos bouquets ; nom, numéro, logo et guide se règlent comme pour les autres.
- Lecteur, séries : l'image à côté du titre est celle de l'épisode ; à défaut l'affiche de la série si elle est bien en hauteur, sinon rien (plus d'image mal rognée).
- Le cache d'images se vide tout seul : une image qui n'a pas été affichée depuis 30 jours est effacée
  à la synchronisation (vignettes de programmes passés surtout). Les images choisies à la main ne sont jamais touchées.
- **Code parental** : depuis la page web, choisissez un code et verrouillez des bouquets (chaînes, films ou séries).
  Sur la TV, ils gardent un cadenas ; leurs titres n'apparaissent nulle part (recherche, accueil, reprise, favoris)
  et ne se lisent pas sans le code. Une fois tapé, tout reste ouvert jusqu'à la fermeture de l'appli.
- **Langue audio et sous-titres choisis d'avance**, séparément pour le direct, les films et les séries
  (Réglages › Langue audio et sous-titres). Dans une série, un changement fait pendant un épisode
  est gardé pour les épisodes suivants.
- **Format de l'image** dans le lecteur : entière avec bandes noires, plein écran (étirée), ou d'après la vidéo.
  Retenu chaîne par chaîne en direct, une fois pour toutes en films et séries.
- **Mémoire tampon du direct** réglable (3, 8, 15 ou 30 secondes) : moins de coupures sur un flux irrégulier.
- **Taille des sous-titres** réglable : petite, moyenne, grande, très grande.
- Accueil : le fond est un vrai fond de film en HD (1920 px), demandé au fournisseur en arrière-plan
  la première fois ; la petite jaquette étirée n'est plus qu'un dernier recours.
- Pendant le direct, **changer de bouquet** sans quitter la lecture : en tête de la liste rapide (Gauche),
  ou touche bleue dans la mosaïque. Haut et Bas suivent ensuite le nouveau bouquet.
- Accueil : le bouton « Voir la fiche » est de nouveau atteignable avec la flèche droite.
- Abonnements : la dernière erreur porte sa date et son heure, pour savoir si elle est plus récente que la dernière synchronisation réussie.

## 1.0 — Luciole

Première version publique.

### Fonctions

- **Plusieurs abonnements IPTV** dans une seule installation : un bloc `[[xtream]]` par abonnement.
  Le direct mélange toutes les chaînes dans une liste, avec une pastille de provenance (lettre sur couleur)
  et un filtre par abonnement. Option `decalage` pour séparer les numéros de chaînes.
- **État des abonnements** : statut, date d'expiration, jours restants, connexions utilisées sur autorisées.
  Sur la page web et dans les réglages du téléviseur.
- **Bibliothèque** : une sélection personnelle de films et de séries, dans des catégories que vous créez,
  pré-remplies d'après le genre TMDB (ou celui du fournisseur), traduit, puis corrigeable.
- **Mosaïque** en direct, sur la touche droite : toutes les chaînes en vignettes, programme en cours et suivant,
  la chaîne regardée continue dans un cadre.
- **Démarrage automatique réglable depuis le téléviseur**, avec l'adresse du téléviseur proposée d'office.
- **Deux thèmes** sombres, Luciole (vert) et Ambre, et **français / anglais** dans l'appli et la page web.
- **Logos** préparés par le serveur : fond noir retiré, rognés, taille homogène, sur fond transparent.
- **Page d'accueil web** à la racine, et adresse `http://luciole.local:8765` (Avahi).
- Installation documentée sur Proxmox, Raspberry Pi ou PC ; fuseau horaire réglé par le script d'installation.
- **Médiathèque → Bibliothèque** depuis la page web : cocher des films ou des séries de vos dossiers
  et les ranger d'un coup, selon leur genre ou dans la catégorie choisie. Un clic sur un dossier ne montre que lui.
- **Conversion du son** (DTS, TrueHD → AC3) depuis la page web, si l'installation autorise l'écriture
  dans la médiathèque. La vidéo n'est pas touchée ; l'original est supprimé, ou gardé sur demande.
- **Plusieurs versions d'un film** (4K, 1080p, 720p) : une seule fiche, la meilleure version lisible démarre,
  une autre se choisit sur la fiche, et Luciole passe à la suivante si une version ne démarre pas.
  Limite de qualité réglable sur le téléviseur.
- **Arborescence Kodi / Plex / Jellyfin** : bandes-annonces et bonus reconnus (plus jamais pris pour des films),
  bouton **Bonus** sur la fiche, bande-annonce locale lue avant YouTube, logo `clearlogo` à la place du titre.
- **En direct en vignettes** : l'image du programme en cours (XMLTV) ou le logo de la chaîne, à la place des blocs
  de la grille ; la grille horaire reste à un OK, sur la ligne « Affichage ».
- **Numérotation par bouquet** : chaque bouquet a ses numéros, la TV les suit (touches 0–9 comprises).
- **Tri de la Bibliothèque** : ajout récent, date de sortie, ou de A à Z.
- **Résumé pendant la lecture** d'un film ou d'un épisode : la touche Bas ouvre un volet sous les commandes.
- En-tête : loupe, réglages et heure sur la ligne du logo ; la pastille de la chaîne en cours à droite des onglets.
