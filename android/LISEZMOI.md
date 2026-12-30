# Luciole pour Android

*[English version](README.md)*

Deux applis, fabriquées depuis ce dossier, qui parlent au même serveur Luciole que l'appli de la TV Samsung :
mêmes bouquets, favoris, reprises et code parental.

| | Fichier | Pour |
|---|---|---|
| **Android TV** | `Luciole-androidtv-<version>.apk` | Android TV et Google TV : boîtiers et clés TV (Xiaomi, Chromecast avec Google TV, Nvidia Shield…) et téléviseurs (Sony, Philips, TCL…) |
| **Téléphone** | `Luciole-phone-<version>.apk` | téléphones et tablettes Android |

Les deux applis sont en français et en anglais : elles suivent la langue de l'appareil.

## Android TV

L'appli Android TV **est l'appli de la TV Samsung** : les mêmes écrans, réglages et touches, affichés dans la vue
web d'Android, avec le lecteur vidéo d'Android (Media3) sous la page. Elle fonctionne avec le serveur Luciole ou
**sans serveur**, en lecteur simple, exactement comme sur une TV Samsung.

Ce qui change avec une télécommande Android, qui n'a souvent ni touches de couleur ni touches de chaîne :

- **Haut et Bas** changent de chaîne dans le direct en plein écran, tant que seule la petite barre est affichée
  (comme P+ et P−).
- La **touche menu (≡)**, quand il y en a une, sert de touche Info.
- **La saisie** (adresse du serveur, recherche, identifiants) ouvre une fenêtre de saisie Android avec le clavier à
  l'écran : le texte arrive dans Luciole au fur et à mesure, **OK** valide, **Retour** annule.
- **Le démarrage automatique** n'est pas proposé : il repose sur une fonction des TV Samsung.

### Installer sur Android TV

Les applis Android TV absentes du Play Store s'installent depuis leur fichier APK. Le plus simple, sans mode
développeur :

1. Sur le boîtier TV, installez **Downloader** (de AFTVnews) depuis le Play Store.
2. Dans Downloader, tapez **`luciole-tv.com/atv`** et appuyez sur Go. Cette adresse courte mène toujours à la
   dernière version (l'adresse complète est
   `https://github.com/EmmaDuch/luciole-tv/releases/latest/download/Luciole-androidtv.apk`).
3. Quand Android le demande, autorisez Downloader à installer des applis (**Paramètres › Applis › Sécurité et
   restrictions › Sources inconnues**), puis confirmez l'installation.
4. Luciole apparaît dans vos applis. Au premier lancement, tapez l'adresse de votre serveur (par exemple
   `192.168.1.20`), ou choisissez **Sans serveur**.

Une nouvelle version s'installe par-dessus l'ancienne et garde vos réglages.

Avec le mode développeur et adb, `adb install Luciole-androidtv-<version>.apk` marche aussi.

## Téléphone

<p><img src="../images/phone-home.jpg" width="200" alt="Accueil"> <img src="../images/phone-live.jpg" width="200" alt="Direct"> <img src="../images/phone-movie.jpg" width="200" alt="La fiche d'un film"> <img src="../images/phone-library.jpg" width="200" alt="La Bibliothèque"></p>

<p><img src="../images/phone-player.jpg" width="640" alt="Le lecteur, avec le choix des sous-titres"></p>

- **Accueil** : à l'affiche, « Continuer », vos chaînes, nouveaux films, nouvelles séries.
- **Direct** : catégories, chaînes avec le programme en cours ; lecture plein écran.
- **Films** et **Séries** : catégories, affiches qui se chargent en défilant, fiches avec reprise ; les épisodes
  s'enchaînent tout seuls.
- **Bibliothèque** : votre sélection de films et de séries, par catégorie ; ajout ou retrait depuis la fiche d'un
  titre.
- **Recherche** (loupe en haut) : chaînes, programmes du guide (en cours → direct, passé → replay), films, séries.
- **Lecteur** : paysage, image dans l'image (bouton accueil pendant la lecture), pistes audio et sous-titres,
  reprise enregistrée sur le serveur.

L'appli téléphone a besoin du serveur Luciole.

Pour l'installer, ouvrez `Luciole-phone-<version>.apk` sur le téléphone (depuis la page Releases, ou depuis votre
ordinateur) et autorisez le navigateur ou le gestionnaire de fichiers à installer des applis quand Android le
demande.

### Depuis l'extérieur de la maison

L'appli a deux adresses, **À la maison** et **À l'extérieur**. Elle essaie la première, puis la seconde, et
cherche à nouveau quand le téléphone change de réseau (Wi-Fi de la maison vers la 4G, ou l'inverse).

Hors de la maison, passez par un **VPN** plutôt que d'ouvrir le serveur sur Internet. Avec un VPN qui mène dans
votre réseau (WireGuard sur la box), l'adresse **À la maison** suffit. Voir
[docs/EXTERIEUR.md](../docs/EXTERIEUR.md), avec le cas d'un routeur placé derrière la box du fournisseur.

## Fabriquer les APK

GitHub Actions s'en charge (`.github/workflows/android.yml`) :

1. Une seule fois, créer la clé de signature et la confier à GitHub : `sh outils/cle-android.sh` (il faut
   `keytool`, paquet `jdk-openjdk`, et `gh` connecté). Gardez une copie de `~/.config/luciole-android/` : sans
   cette clé, les mises à jour ne s'installent plus par-dessus l'ancienne version.
2. Envoyer le code (`git push`) : le travail « Android » fabrique les deux APK, à télécharger dans l'onglet
   **Actions** (rubrique *Artifacts*). À chaque publication (`gh release create`), les APK sont aussi ajoutés à la
   publication.

Pour les construire soi-même : Android Studio, ou `gradle -p android assembleRelease` avec le SDK Android.

- `android/app` : l'appli téléphone (Kotlin, Jetpack Compose, Media3).
- `android/tv` : l'appli Android TV. Elle embarque tel quel le dossier `tv/` du dépôt ; `tv/js/androidtv.js`
  remplace les quelques fonctions Samsung dont l'appli se sert (lecteur, touches, quitter), et `NativePlayer.kt`
  lit les flux.
