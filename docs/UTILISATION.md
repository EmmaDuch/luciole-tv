# Utiliser Luciole sur le téléviseur

*[English version](USAGE.md)*

Tout se fait à la télécommande. Les flèches déplacent la sélection, **OK** valide, **Retour** revient en arrière.
Sur l'accueil, deux appuis sur Retour ferment Luciole.

Ce guide suit la télécommande Samsung. Sur **Android TV**, l'appli est la même ; les télécommandes n'y ont souvent
ni touches de couleur ni touches de chaîne : **Haut et Bas** changent de chaîne dans le direct en plein écran, la
**touche menu (≡)** sert d'Info, et la saisie ouvre une fenêtre de saisie Android. Voir
[android/LISEZMOI.md](../android/LISEZMOI.md).

## Premier lancement

Luciole demande comment travailler :

- **Avec un serveur** : tapez l'adresse de votre serveur Luciole, par exemple `192.168.1.20`. Le port 8765 est
  ajouté tout seul. Le mot de passe ne sert que si vous en avez mis un sur le serveur (`token`). Laissez-le vide sinon.
- **Sans serveur (lecteur simple)** : ajoutez un abonnement Xtream ou une liste M3U ; la TV le lit elle-même.

Les deux se changent plus tard dans les **Réglages**.

![Premier lancement](../images/tv-first-launch.png)

## Ajouter un abonnement depuis le téléphone

**Réglages › Ajouter un abonnement** affiche un code QR. Scannez-le avec le téléphone (sur le même Wi-Fi que le
serveur), choisissez **Xtream** ou **M3U**, tapez l'adresse et les identifiants de votre fournisseur, puis
**Ajouter à Luciole**. Le catalogue arrive tout seul sur la TV quelques minutes plus tard.

![Ajouter un abonnement avec le code QR](../images/tv-add-subscription.png)

## Le menu de gauche

Toujours là : **Accueil**, **TV**, **Enregistrés**, **Films**, **Séries**, **Favoris**, **Historique**,
**Bibliothèque**, **Téléchargés**, **Recherche** et **Réglages**. Sans serveur, Enregistrés, Bibliothèque et
Téléchargés n'apparaissent pas. Droite entre dans la page, Gauche revient au menu.

## L'accueil

En haut, un grand bandeau montre les **nouveautés de vos abonnements**, l'une après l'autre : image, résumé,
**Regarder** et la fiche. En dessous : la TV en direct récemment regardée, **Reprendre la lecture**, les nouveaux
films, les nouvelles séries et vos chaînes favorites.

![L'accueil](../images/tv-home.png)

## La TV en direct

À gauche, les catégories : **Favoris**, **Toutes les chaînes**, **Avec replay**, vos bouquets, puis ceux de vos
fournisseurs. OK ouvre une catégorie, Gauche ou Retour revient à la liste des catégories.

Dans une catégorie, les chaînes s'affichent avec le programme en cours et sa progression. Arrêtez-vous sur une
chaîne : elle démarre dans le grand aperçu à droite, avec le programme, son résumé et la suite. **OK** une seconde
fois la passe en plein écran. Sous l'aperçu : **Plein écran**, **Guide TV**, **Replay**, favori et la page de la chaîne.

| Touche | Dans la TV en direct |
|---|---|
| OK | aperçu, puis plein écran |
| Jaune | ajouter ou retirer des favoris |
| Vert | replay de la chaîne |
| Bleu | changer le numéro ou le nom de la chaîne (sur un de vos bouquets : le renommer) |
| Info | page de la chaîne |
| Guide | guide en grille |
| 0 à 9 | aller à un numéro de chaîne |

**Réglages › Catégorie à l'ouverture** choisit ce que TV ouvre directement : le choix du serveur, la liste des
catégories, la dernière utilisée, Favoris, Toutes les chaînes ou un bouquet.

### Plusieurs abonnements

Avec plusieurs abonnements, chaque chaîne porte une **pastille** : la lettre de son abonnement sur sa couleur.
Toutes les chaînes sont mélangées dans une seule liste, rangées par numéro. Lettre et couleur se choisissent sur
la page web.

![La TV en direct](../images/tv-live.png)

## Le guide en grille

La touche **Guide**, ou le bouton **Guide TV**, ouvre le guide en plein écran : les chaînes en colonne, les heures
en ligne. Gauche et Droite passent d'un programme à l'autre, Haut et Bas (ou P+ et P−) d'une chaîne à l'autre.
OK sur un programme ouvre sa fiche : regarder, **Enregistrer**, ou le replay d'un programme passé quand la chaîne en a un.

| Touche | Dans le guide |
|---|---|
| Flèches | se déplacer dans la grille |
| OK | fiche du programme |
| Jaune | chaîne favorite |
| Vert | replay |
| Info | page de la chaîne |
| Guide ou Retour | fermer le guide |

![Le guide en grille](../images/tv-guide.png)

## Regarder une chaîne

Au lancement d'une chaîne, une barre discrète montre la chaîne, le programme et le temps restant.
Elle s'efface au bout de quelques secondes.

| Touche | Pendant le direct |
|---|---|
| Haut, P+ | chaîne suivante : 1, 2, 3… En fin de liste, on revient à la première |
| Bas, P− | chaîne précédente |
| 0 à 9 | aller à un numéro |
| Gauche | la liste des chaînes, sur l'image |
| Droite | la **mosaïque** |
| OK | la barre complète : Accueil, Guide, Mosaïque, Depuis le début, Replay, Enregistrer, page de la chaîne, favori, audio et sous-titres |
| Guide | le guide de la chaîne, sur l'image |
| Rouge | enregistrer la chaîne tout de suite (Rouge encore : arrêter) |
| Jaune | favori |
| Vert | replay |
| Info | page de la chaîne |
| Retour | replier la barre, puis quitter le lecteur |

Haut et Bas parcourent la liste d'où vous êtes parti : la catégorie choisie dans la TV en direct. En tête de la
liste des chaînes (Gauche), on **change de bouquet** sans quitter la lecture.

La liste et le guide flottants laissent voir l'image ; **Réglages › Transparence des fenêtres** règle combien.
Si une chaîne coupe, Luciole la relance, puis passe sur une **source de secours** quand il y en a une (autre
abonnement ou autre qualité).

![Le lecteur](../images/tv-player.png)

## La mosaïque

En direct, la **touche droite** ouvre la mosaïque : toutes les chaînes de la liste en vignettes, avec le programme,
sa progression et le suivant. La chaîne que vous regardiez continue dans le cadre en haut à droite.

| Touche | Dans la mosaïque |
|---|---|
| Flèches | choisir une chaîne |
| OK | la regarder |
| 0 à 9 | aller directement à un numéro, puis OK |
| P+ / P− | une rangée plus bas ou plus haut |
| Jaune | favori |
| Bleu | changer de bouquet |
| Retour | revenir au direct |

![La mosaïque](../images/tv-mosaic.png)

## Replay et enregistrements

Pour les chaînes dont le fournisseur garde les émissions passées : les jours en haut, les programmes en dessous.
Sur un programme en cours, **Depuis le début** le reprend à son début.

**Enregistrer** (dans le guide, sur la fiche d'un programme, ou la touche Rouge pendant le direct) enregistre sur le
serveur, jamais sur le téléviseur. **Enregistrés**, dans le menu, liste ce qui est enregistré, par chaîne et par
date, avec la reprise, « vu » et **Supprimer**, ainsi que ce qui est programmé.

## Films et séries

Les catégories en haut, le catalogue en dessous, avec une puce de tri. **Favoris**, dans le menu, réunit vos favoris
et les titres mis de côté ; **Historique**, les films et séries vus ou commencés.

La fiche d'un film propose **Regarder** (ou **Reprendre**), **Depuis le début**, **Bande-annonce** quand il y en a une,
**Bibliothèque**, **Télécharger** et **Regarder et garder** (avec un serveur), et le favori. La fiche d'une série
reprend là où vous en étiez ou passe à l'épisode suivant, avec les saisons et les épisodes en dessous. À la fin d'un
épisode, le suivant démarre après dix secondes.

![La fiche d'un film](../images/tv-movie.png)

![La fiche d'une série](../images/tv-series.png)

### Un film en plusieurs versions

Les films de votre médiathèque en plusieurs fichiers (4K, 1080p, 720p…) n'ont qu'**une fiche**. Elle montre la
version qui démarrera (« 1080p · H.264 — 3 versions ») ; OK dessus pour en choisir une autre, ou **Automatique** :
la meilleure version que le téléviseur sait lire. Si une version ne démarre pas, Luciole passe tout seul à la suivante.

### Bonus, bande-annonce et logo

Pour les titres de la médiathèque rangés à la manière de Kodi, Plex ou Jellyfin : un fichier `…-trailer.mp4` est lu
avant YouTube, les dossiers `Deleted Scenes`, `Interviews`, `Featurettes`… apparaissent derrière un bouton **Bonus**,
et un `…-clearlogo.png` remplace le titre écrit sur la fiche.

## Pendant un film ou un épisode

| Touche | Effet |
|---|---|
| OK | pause, lecture |
| Gauche, Droite sur la barre de temps | reculer de 10 s, avancer de 30 s |
| ◀◀, ▶▶ | idem, sans passer par la barre |
| **Bas** | le volet du **résumé** : année, genre, durée, réalisation, histoire, acteurs |
| Haut ou Retour | refermer le résumé |
| P− | épisode suivant |

## La Bibliothèque

La Bibliothèque est **votre sélection** : les films et séries que vous voulez garder sous la main, rangés dans vos
catégories. Le catalogue complet des fournisseurs reste dans Films et Séries.

**Ajouter** : sur la fiche d'un film ou d'une série, bouton **Bibliothèque**. Luciole cherche le genre du titre et le
range dans la catégorie correspondante, créée au besoin. Un nouvel appui sur le bouton change la catégorie ou retire le titre.

| Touche | Sur une affiche | Sur une catégorie |
|---|---|---|
| OK | ouvrir la fiche | afficher cette catégorie |
| Jaune | changer de catégorie | |
| Bleu | | renommer la catégorie |
| Rouge | retirer de la Bibliothèque | |

Pour ranger les catégories autrement, en supprimer ou ranger beaucoup de titres d'un coup : l'éditeur de la
bibliothèque, sur la page web.

![La Bibliothèque](../images/tv-library.png)

## La recherche

Chaînes, films et séries d'un coup, dès deux lettres. Les accents ne comptent pas.

## Les réglages

- **Serveur Luciole** : l'adresse du serveur, ou **Sans serveur (lecteur simple)**.
- **Ajouter un abonnement** : le code QR pour le téléphone.
- Une ligne par abonnement : état, date d'expiration, connexions utilisées sur le nombre permis.
- **Démarrage automatique** : voir plus bas.
- **Langue** (français ou anglais), **Thème** (six couleurs), **Logos des chaînes** (couleurs d'origine ou couleur du
  thème), **Transparence des fenêtres**, **Économiseur d'écran** (les nouveaux films et séries en plein écran quand
  la télécommande ne sert plus).
- **Langue audio et sous-titres**, choisis d'avance pour le direct, les films et les séries.
- **Mémoire tampon du direct** : minimale pour le zapping le plus rapide, plus longue pour moins de coupures sur un
  flux irrégulier.
- **Taille des sous-titres**, **Qualité des films de la médiathèque**, **Aperçu vidéo dans le guide**,
  **Catégorie à l'ouverture**.
- **Code parental** : refermer les bouquets verrouillés.
- **Mettre à jour le catalogue maintenant**.

La langue suit celle du téléviseur : français si la TV est en français, anglais sinon, tant que vous n'en choisissez pas.

![Les réglages](../images/tv-settings.png)

## Code parental

Sur la page web (Éditeur IPTV › Code parental), choisissez un code de 4 à 8 chiffres, puis verrouillez des bouquets
ou des chaînes. Sur la TV, un bouquet verrouillé garde son nom avec un cadenas. Ses chaînes et ses titres
n'apparaissent nulle part ailleurs : ni dans Toutes les chaînes, ni dans la recherche, l'accueil, la reprise ou les
favoris. L'ouvrir demande le code, tapé avec les chiffres de la télécommande. Une fois tapé, tout reste ouvert
jusqu'à la fermeture de Luciole ; **Réglages › Code parental** referme plus tôt.

C'est un contrôle parental, pas un coffre-fort : il empêche d'y arriver avec la télécommande. La page web voit
tout (c'est de là qu'on règle), et changer un verrou ou le code demande le code actuel.

## Démarrage automatique

TV Samsung seulement (sur Android TV, ce réglage n'apparaît pas).

Tizen ne laisse pas une appli installée en mode développeur s'ouvrir toute seule à l'allumage. Le serveur contourne
cela : il surveille le téléviseur et, dès qu'il s'allume, lui demande d'ouvrir Luciole.

Dans **Réglages › Démarrage automatique** :

1. **Adresse du téléviseur** : OK reprend l'adresse de ce téléviseur, vue par le serveur. Donnez-lui une adresse
   fixe dans votre modem, sinon elle changera un jour.
2. **Autoriser le serveur** : une fenêtre Samsung s'ouvre ; acceptez-la avec la télécommande. Une seule fois.
3. **Ouvrir Luciole quand le téléviseur s'allume** : OK pour activer.

**Attente après l'allumage** et **Essais** se changent par OK. Si Samsung TV Plus reste à l'écran au réveil,
augmentez les essais. Si l'appel arrive trop tôt, augmentez l'attente. Les mêmes réglages sont sur la page web
(Configuration › Téléviseur).

## Économiseur d'écran

Quand la télécommande ne sert plus depuis un moment (5 minutes par défaut), les nouveaux films et séries de vos
abonnements défilent en plein écran. N'importe quelle touche vous ramène où vous étiez.

![L'économiseur d'écran](../images/tv-screensaver.png)
