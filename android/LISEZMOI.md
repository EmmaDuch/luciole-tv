# Luciole pour Android (téléphone)

Une vraie application Android (Kotlin, Jetpack Compose, lecteur Media3/ExoPlayer) qui parle au même serveur
Luciole que l'application de la TV Samsung : mêmes bouquets, favoris, reprises et code parental.

## Ce qu'elle fait (version 1)

- **Accueil** : à l'affiche, « Continuer », vos chaînes, nouveaux films, nouvelles séries.
- **Direct** : catégories en pastilles, chaînes avec le programme en cours ; lecture plein écran, zapping ▲ ▼.
- **Films** et **Séries** : catégories, affiches qui se chargent en défilant, fiches avec reprise ;
  les épisodes s'enchaînent tout seuls.
- **Recherche** : chaînes, programmes du guide (en cours → direct, passé → replay), films, séries.
- **Lecteur** : paysage, image dans l'image (bouton accueil pendant la lecture), reprise enregistrée sur le serveur.

## Depuis l'extérieur de la maison

L'application a deux adresses : **À la maison** et **À l'extérieur**. Elle essaie la maison, puis l'extérieur.
Pour l'extérieur, passez par un **VPN** (WireGuard de la box, Tailscale…) plutôt que d'ouvrir le serveur sur
Internet : l'adresse « extérieur » est alors celle du serveur vue à travers le VPN.

## Fabriquer l'APK

GitHub Actions s'en charge (`.github/workflows/android.yml`) :

1. Une seule fois, créer la clé de signature et la confier à GitHub : `sh outils/cle-android.sh`
   (il faut `keytool`, paquet `jdk-openjdk`, et `gh` connecté). Gardez une copie de
   `~/.config/luciole-android/` : sans cette clé, les mises à jour ne s'installent plus.
2. Envoyer le code (`git push`) : le travail « Android » fabrique `Luciole-<version>.apk`, à télécharger dans
   l'onglet **Actions** (rubrique *Artifacts*). À chaque publication (`gh release create`), l'APK est aussi
   ajouté à la publication.

Pour le construire soi-même : Android Studio, ou `gradle -p android assembleRelease` avec le SDK Android.

Sur le téléphone : autoriser l'installation d'applications depuis le navigateur ou le gestionnaire de fichiers,
puis ouvrir l'APK.
