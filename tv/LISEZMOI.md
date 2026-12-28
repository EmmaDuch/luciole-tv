# Luciole – l'appli pour téléviseur Samsung

L'appli est un seul fichier, `Luciole.wgt`, pour les téléviseurs Samsung sous Tizen. Elle s'installe en
**mode développeur** avec **Apps2Samsung**, comme toute appli Tizen qui ne vient pas de la boutique Samsung.

Identifiant de l'appli : **`LucioleApp.Luciole`** (paquet `LucioleApp`). C'est celui que demande le démarrage automatique.

*[English version](README.md)*

## 1. Le mode développeur du téléviseur

1. Ouvrez le panneau **Applications** du téléviseur.
2. Sur la télécommande, tapez **1 2 3 4 5** : une fenêtre « Developer mode » s'ouvre.
3. Mettez **Developer mode** sur **On**, et indiquez l'**adresse IP de l'ordinateur ou du téléphone** depuis lequel
   vous installerez.
4. Éteignez complètement le téléviseur (débranchez-le quelques secondes), puis rallumez-le.

## 2. Installer avec Apps2Samsung

Apps2Samsung tourne sous Windows, macOS, Linux, Android et iPhone : voir [apps2samsung.com](https://apps2samsung.com/).
Il trouve le téléviseur, fabrique le certificat de signature et installe l'appli.

- **Depuis le catalogue** : cherchez **Luciole** et appuyez sur Installer.
- **Si Luciole n'est pas encore dans le catalogue** : ajoutez son lien GitHub comme source, dans Apps2Samsung sous
  **Settings › Installing › Your sources** : `https://github.com/EmmaDuch/luciole-tv`. Luciole apparaît alors dans
  le catalogue, et Apps2Samsung propose chaque nouvelle version en mise à jour.
- **Ou à la main** : téléchargez `Luciole.wgt` sur la page [Releases](https://github.com/EmmaDuch/luciole-tv/releases)
  et choisissez-le comme fichier à vous dans Apps2Samsung.

Luciole apparaît dans le panneau Applications. Déplacez-la en tête de liste si vous voulez.

## 3. Premier lancement

Deux choix :

- **Avec un serveur Luciole** : tapez l'adresse IP du serveur (par exemple `192.168.1.20`). Le téléviseur ne connaît
  pas les adresses `luciole.local` : c'est l'adresse IP qu'il faut. Le mot de passe ne sert que si vous en avez mis
  un sur le serveur.
- **Sans serveur (lecteur simple)** : la TV lit elle-même vos abonnements Xtream ou listes M3U. Le direct, le guide
  du fournisseur, les films, les séries, les favoris et la reprise fonctionnent ; les enregistrements, les
  téléchargements et la Bibliothèque demandent le serveur. On passe de l'un à l'autre à tout moment dans les **Réglages**.

Ensuite, [docs/UTILISATION.md](../docs/UTILISATION.md) décrit chaque écran et chaque touche.

## Mettre à jour

Installez le nouveau `Luciole.wgt` par-dessus l'ancien, de la même façon. Réglages, favoris et reprises sont gardés.

## Fabriquer le fichier .wgt

Le fichier est un simple zip du dossier `tv/` :

```sh
cd tv && zip -r -X ../Luciole.wgt config.xml index.html icon.png css js
```

`outils/paquets.sh` le fabrique avec les paquets du serveur. L'icône se refait avec `python3 outils/icone.py tv/icon.png`.
