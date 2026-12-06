# Changements

## Remix 83 (TV seule, 1.0.129) — écran « épisode suivant »

- À la fin d'un épisode, un écran plein écran remplace la petite boîte posée sur la barre du lecteur : fond de la
  série flouté, vignette de l'épisode suivant avec le compte à rebours dans un anneau (10 s), nom de la série, titre,
  saison, épisode, durée et résumé ; boutons « Regarder maintenant » et « Revenir à la série ». La barre du lecteur
  s'efface.

## Remix 82 (serveur seul) — ajouter des titres d'une catégorie masquée

- Éditeur IPTV › un bouquet de films ou de séries › « Ajouter des films / séries » : une catégorie du fournisseur
  non cochée (masquée) affiche maintenant ses titres, pour en reprendre dans un bouquet sans fusion (par exemple
  « TOP 100 » dans « TOP 100 TEST »). Le verrou parental reste appliqué.
- Les titres y sont dans l'ordre du fournisseur (le classement d'un TOP 100 est gardé quand on coche tout).

## Remix 81 (TV seule, 1.0.128) — l'affiche tout de suite, sans voir le bandeau remplacé

- Liste des chaînes du lecteur : la fiche TMDB du programme de la chaîne survolée est demandée d'avance (après
  0,35 s sur la chaîne) et gardée dans l'appli ; OK maintenu ouvre la fiche directement avec son affiche.
- Si la fiche TMDB n'est pas encore arrivée (guide, appui très rapide), le bandeau attend la réponse au lieu de
  s'afficher puis d'être remplacé : il n'apparaît que s'il n'y a pas d'affiche (au plus 1,5 s d'attente).

## Remix 80 (TV seule, 1.0.127) — l'affiche à la place du bandeau

- Fiche d'un programme : quand TMDB trouve une affiche, elle remplace le bandeau du haut et s'affiche en grand
  (150 × 225) à côté des infos (année, genres, note, distribution sur trois lignes) ; la place gagnée revient au
  résumé. Sans affiche, le bandeau reste (image du guide, sinon fond TMDB).

## Remix 79 (TV seule, 1.0.126) — image du haut des fiches de programme

- L'image du haut d'une fiche de programme se faisait écraser quand la fiche était bien remplie (fiche TMDB,
  résumé, deux rangées de boutons) et le cadrage au centre coupait les têtes. Elle garde maintenant sa hauteur
  (c'est le résumé, qui défile, qui cède la place) et le cadrage favorise le haut de l'image, où sont les visages.

## Remix 78 (TV seule, 1.0.125) — titre du bandeau sans bout de troisième ligne

- Bandeau de l'accueil, économiseur et fiches : un titre long limité à deux lignes laissait apparaître le haut de
  la troisième (« … Fêtes (2026) ») par-dessus « Ajouté hier ». Les lettres qui descendent (g, p, q) sont
  maintenant protégées par l'interligne plutôt que par une marge sous le titre.

## Remix 77 (TV seule, 1.0.124) — faire défiler le résumé d'une fiche de programme

- Fiche d'un programme (lecteur, guide) : depuis les boutons, ↑ entre dans le résumé (encadré), puis ↑ / ↓ le font
  défiler ; ↓ arrivé en bas revient aux boutons. Un dégradé signale qu'il y a une suite, et un rappel
  « ↑ ↓ : faire défiler le résumé » s'affiche quand le texte dépasse.

## Remix 76 (TV seule, 1.0.123) — OK maintenu sur la télécommande Samsung

- L'appui long sur OK (fiche du programme depuis la liste des chaînes du lecteur) se reconnaissait aux répétitions
  de la touche ; la télécommande Samsung n'en envoie pas (un appui, puis un relâchement). Un OK encore tenu au bout
  de 0,6 s est maintenant un appui long. Si la télécommande n'a jamais envoyé de relâchement, seules les
  répétitions comptent, pour ne jamais prendre un appui court pour un long.

## Remix 75 (serveur seul) — accueil web : rangées sans barre de défilement

- « Nouveaux films » et « Nouvelles séries » : plus de barre de défilement ; des flèches ‹ › apparaissent au survol
  (seulement s'il reste des affiches de ce côté), et la molette ou le glisser restent possibles. Le cadre de
  l'affiche survolée n'est plus rogné en haut.

## Remix 74 (serveur seul) — plus d'affiches TMDB, sans rien demander de plus au fournisseur

- Synchronisation : le numéro TMDB que beaucoup de fournisseurs donnent dans leurs listes de films et de séries est
  gardé. Il sert aux affiches, aux fonds, aux résumés et aux doublons des bouquets fusionnés, sans aucune demande
  de plus au fournisseur.
- Affiches TMDB d'un titre sans année ni numéro : retenues seulement si TMDB n'a qu'un seul titre de ce nom exact
  (« Challengers (4K) ») ; s'il y en a plusieurs, on ne devine toujours pas.
- Les titres restés sans affiche TMDB sont repris une fois.

## Remix 73 (serveur seul) — titres lus correctement pour TMDB

- Correction d'un vieux défaut : deux motifs d'année portaient le même nom et le second remplaçait le premier.
  Un titre contenant une année hors parenthèses (« 1917 », « Blade Runner 2049 »…) faisait échouer la recherche
  TMDB (« int() argument must be… », library.py:96) : ces titres sont maintenant traités (affiches, fonds,
  résumés), et l'année d'un titre n'est plus cherchée que dans les parenthèses ou crochets à la fin.
- Titre envoyé à TMDB plus propre : « Les Tuche 4 (UHD) » → « Les Tuche 4 » (plus de parenthèse vide),
  « Dune (2021) [4K MULTI] » → « Dune », 2021.

## Remix 72 (serveur seul) — affiches TMDB : compteur juste, numéros TMDB inexistants

- Le pourcentage « du catalogue parcouru » ne compte plus que les titres concernés (catégories affichées et
  bouquets personnels) : il ne dépasse plus 100 % après avoir masqué des catégories.
- Un numéro TMDB donné par le fournisseur qui n'existe pas sur TMDB (réponse 404) n'est plus traité comme une
  panne : le titre est noté « sans affiche » (il garde celle du fournisseur) au lieu d'être réessayé à chaque passage.

## Remix 71 (serveur seul) — ménager le fournisseur

- Le travail de fond (numéros TMDB des bouquets fusionnés, affiches TMDB, fonds du carrousel, fiches lues
  d'avance) demande les fiches au fournisseur avec ménagement : une toutes les 1,5 s au plus par fournisseur,
  1 500 par jour, et 15 minutes de pause dès qu'il ne répond plus. Avant, ces demandes rapprochées pouvaient finir
  par le faire ne plus répondre, y compris pour ouvrir un film.
- Affiches TMDB : la fiche du fournisseur n'est plus demandée que pour les titres de vos bouquets (avant : aussi
  pour toutes les nouveautés des 60 derniers jours).
- Fiche d'un film : si le fournisseur ne répond pas, elle s'ouvre quand même au bout de 15 s (au lieu d'une
  minute puis d'une erreur), avec le catalogue et TMDB, et le film peut être lancé. La fiche lue en arrière-plan
  est gardée et sert à l'ouverture suivante.
- Page web, fiche : la pastille du fournisseur est alignée avec le texte.

## Remix 70 (TV 1.0.122 + serveur) — accueil, économiseur, fiches des programmes

- Accueil TV : direct récemment regardé, chaînes favorites, reprise de lecture, puis « Nouveaux films » et
  « Nouvelles séries ». Page web : mêmes rangées, « Nouveaux films » et « Nouvelles séries » ajoutées sous les
  favoris.
- Nouveautés de l'accueil (bandeau, rangées, économiseur) en version française seulement, sans les VOST ; réglage
  « Accueil › Nouveautés » (Réglages › Serveur) pour revenir à toutes les versions (d'autres langues ou pays plus
  tard).
- Économiseur : suit l'accueil (il reçoit ses nouveautés à chaque rafraîchissement, et relit la liste à chaque tour
  si elle date de plus de 3 minutes) ; le genre s'affiche aussi pour les films (fiche du fournisseur, sinon TMDB).
- Fiches des programmes du guide (TV : lecteur et guide ; web : grille) complétées par TMDB pour les films et les
  séries : affiche, fond, année, genres, note, distribution, réalisation ou création, résumé (celui du guide reste,
  celui de TMDB le complète). Titre identique seulement, sinon rien. Gardé 30 jours.
- TheTVDB (facultatif, Réglages › Serveur) : clé API v4 (et PIN pour une clé personnelle) ; les émissions absentes
  de TMDB (magazines, jeux, documentaires…) y sont cherchées, résumé dans la langue choisie.
- Lecteur, liste des chaînes (touche ←) : OK maintenu (ou INFO) sur une chaîne ouvre la fiche de son programme en
  cours sans changer de chaîne ; OK court change de chaîne comme avant. L'appui long n'est actif que là où il sert.

## Remix 69 (serveur seul) — affiches TMDB : erreur localisée

- Une erreur sur un titre indique maintenant le titre et l'endroit exact du code (Réglages › Serveur › TMDB), et
  le détail complet va dans le journal (trois fois au plus d'affilée).
- L'année d'un titre est relue plus prudemment (champ « year » du fournisseur parfois vide ou en date complète).

## Remix 68 (serveur seul) — affiches TMDB dès qu'un bouquet change

- Créer un bouquet de films ou de séries (fusionné ou non), modifier sa règle, y ajouter des titres ou une
  catégorie, remettre un titre retiré : la recherche des affiches TMDB démarre quelques secondes après, même pour
  des titres venus d'une catégorie masquée.
- Ce qui arrive pendant une recherche déjà en cours est pris au passage suivant, sans attendre la synchronisation
  (chaque titre n'est tenté qu'une fois par recherche).

## Remix 67 (serveur seul) — affiches TMDB : seulement ce qu'on voit

- Les affiches TMDB ne sont cherchées que pour les films et séries des catégories affichées (non masquées dans
  l'Éditeur IPTV), plus les titres de vos bouquets personnels même s'ils viennent d'une catégorie masquée. Le
  compteur de Réglages › Serveur › TMDB ne compte plus que ces titres.
- Réafficher une catégorie lance la recherche de ses affiches quelques secondes après.

## Remix 66 (serveur seul) — affiches TMDB sur un gros catalogue

- La liste des titres à traiter est calculée une seule fois par passage (0,1 s pour 160 000 titres) au lieu d'une
  requête très lente à chaque lot ; index ajouté sur le contenu des bouquets.
- Une erreur sur un titre (base occupée pendant une synchro, TMDB qui sature, réseau coupé) n'arrête plus tout :
  le titre est passé, le rythme ralentit puis reprend. La dernière erreur s'affiche dans Réglages › Serveur › TMDB.
- Avancement noté dans le journal tous les 1 000 titres.

## Remix 65 (TV 1.0.121 + serveur) — affiches TMDB, sans bandeau

- Films et séries : l'affiche du fournisseur (souvent barrée d'un bandeau « MULTI VFF », « VOSTFR »…) est remplacée
  par celle de TMDB, en français quand elle existe (500 px). Une affiche choisie à la main l'emporte toujours ;
  sans affiche TMDB, celle du fournisseur reste.
- Le titre est reconnu par son numéro TMDB (fiche du fournisseur, lue pour les nouveautés et les bouquets
  personnels), sinon par une recherche stricte (même titre, même année) ; sans année ni numéro, rien n'est deviné.
- En arrière-plan : titres des bouquets personnels d'abord, puis les plus récents, puis tout le catalogue ; une
  seule fois par titre (un titre sans affiche est réessayé au bout de deux semaines). Démarre 45 s après le serveur
  et 30 s après chaque synchronisation.
- La version disparue avec le bandeau est affichée par Luciole : petites étiquettes VF, MULTI, VOST, VFQ et 4K en bas
  à gauche de l'affiche (TV et web) et sur la fiche, lues dans le nom d'origine du fournisseur.
- Réglages › Serveur › TMDB : « Affiches TMDB » (activé par défaut), avec l'avancement ; le décocher remet tout de
  suite les affiches des fournisseurs.

## Remix 64 (serveur seul) — noms de films et séries nettoyés, bouquets refaits au démarrage

- Trois nouvelles règles de nettoyage des noms, livrées et activées (Réglages › Noms, désactivables) :
  « (MULTI) », « (VFF) », « (VFQ) »… enlevés ; « MULTI », « VFF »… en fin de nom enlevés ; un titre double
  « Titre original / Titre français » garde le second (« Wśród nocnej ciszy / Douce Nuit (2026) » → « Douce Nuit
  (2026) »). « (VOST) » reste affiché. Le nom du fournisseur est gardé à part : doublons, VOST et qualité
  continuent d'être lus dessus.
- Les bouquets fusionnés sont refaits au démarrage du serveur (donc juste après une mise à jour), sans attendre la
  prochaine synchronisation.

## Remix 63 (TV 1.0.120 + serveur) — d'où vient un titre, et moins de doublons

- TV et page web : quand il y a plusieurs abonnements, chaque affiche de film ou de série porte la pastille de son
  fournisseur (en haut à gauche), et la fiche affiche son nom.
- Bouquets fusionnés, doublons mieux reconnus :
  - un nom qui porte deux titres (« Wśród nocnej ciszy / Douce Nuit (2026) ») rejoint chacun d'eux
    (« Douce Nuit (MULTI) ») ;
  - deux titres au même numéro TMDB sont un doublon même si leurs noms n'ont rien à voir (« Le Bureau des
    légendes » et « The Bureau »). Ce numéro est lu en arrière-plan dans la fiche du fournisseur (une toutes les
    0,4 s, après chaque synchronisation et une minute après le démarrage), puis le bouquet est refait ;
  - entre deux copies, la plus simple à lire est gardée (sans « / »), après la version française et la qualité.
- Fiche, bouton « Sources » : les copies dont le nom porte un titre alternatif sont aussi trouvées.

## Remix 62 (branche remix, serveur seul) — séparer les versions françaises des VOST

- Bouquets fusionnés de films et de séries : nouveau choix **Versions** : toutes, **françaises seulement (sans les
  VOST)** ou **VOST seulement**. La VOST est reconnue dans le nom du titre chez le fournisseur (« (VOST) »,
  « VOSTFR », « [VO] », « SUB »…).
- Doublons : entre la version française et la VOST d'un même titre, la française est gardée.
- Carrousel des nouveautés : un bouquet « VOST seulement » n'y est pas utilisé, même s'il s'appelle « Nouveautés… ».

## Remix 61 (branche remix, serveur seul) — le bon titre quand plusieurs portent le même nom

- Carrousel et économiseur : le fond (et le résumé) TMDB d'un titre vient d'abord du numéro TMDB donné par la fiche
  du fournisseur, lue en arrière-plan si elle n'a pas encore été ouverte, comme la fiche détaillée. « Alice »
  (2025) ne prend plus le fond de la série « Alice » de 1976.
- Sans numéro TMDB ni année, entre plusieurs titres identiques, le plus récent l'emporte (un titre qui vient
  d'arriver chez le fournisseur est presque toujours le plus récent).
- Les fonds et résumés trouvés automatiquement sont recherchés à nouveau une fois ; ceux choisis à la main ne
  bougent pas.

## Remix 60 (branche remix, serveur seul) — résumés en français, bon titre sur TMDB, résumé corrigeable

- Résumés : quand celui du fournisseur n'est pas en français (séries et films en VOST), Luciole prend celui de
  TMDB en français ; sans version française sur TMDB, le résumé anglais plutôt que rien. Partout : fiche TV et
  web, carrousel des nouveautés, économiseur. Gardé en base (relu au bout de 30 jours).
- TMDB : la recherche ne prend plus le premier résultat les yeux fermés (« Secrets » donnait « Harry Potter et la
  Chambre des secrets ») : le titre ou le titre original doit correspondre, l'année départage. Les fonds trouvés
  avant sont recherchés à nouveau une fois ; ceux choisis à la main ne bougent pas. Même règle pour la
  médiathèque (sauf même année) et, dans le gestionnaire de fichiers, le bon titre est proposé en premier.
- Fiche web d'un film ou d'une série : un crayon à côté du résumé permet de le corriger ; « Résumé automatique »
  revient à celui du fournisseur ou de TMDB.
- Réglages › Modifier la fiche : le résumé affiché (éventuellement celui de TMDB) n'est enregistré comme
  « corrigé à la main » que si on l'a changé.

## Remix 59 (branche remix, serveur seul) — bouquets fusionnés

- Mes bouquets : **Fusionner** réunit des catégories de un ou plusieurs fournisseurs (direct, films ou séries) dans
  un bouquet au nom de votre choix, **refait à chaque synchronisation** : les ajouts du fournisseur arrivent, ses
  retraits disparaissent.
- **Sans doublon** : un même titre (même nom et même année) ou une même chaîne (sans pays ni qualité) n'apparaît
  qu'une fois ; on garde la meilleure qualité ou le fournisseur choisi. Aperçu du nombre de titres et de doublons
  dans la fenêtre.
- Chaînes : les doublons écartés deviennent les sources de secours de la chaîne gardée (sauf sources déjà
  choisies à la main).
- Retouches gardées : un titre retiré à la main ne revient pas (liste « Retirés », avec « Remettre ») ; un titre
  ajouté à la main reste ; un ordre fait au glisser-déposer est gardé, les nouveautés en tête.
- Un bouquet existant peut se mettre à suivre des catégories (**Fusionner…**) en gardant son contenu ; **Ne plus
  suivre** le fige tel quel.
- Carrousel des nouveautés (TV, web, économiseur) : un bouquet personnel nommé « Nouveautés… » passe en premier,
  même si les catégories « Nouveautés » des fournisseurs sont masquées.

## Remix 58 (branche remix, serveur seul) — programmes TV à jour sur la page web

- TV en direct : la liste des chaînes met à jour toute seule le programme en cours, le suivant et les barres de
  progression (chaque minute) ; le guide est relu toutes les 20 minutes, sans perdre la position dans la liste
  ni la chaîne choisie. Le panneau d'infos de la chaîne suit aussi.
- Guide TV : relu toutes les 20 minutes pour aujourd'hui (programmes et enregistrements programmés), à la même
  position dans la grille.

## Remix 57 (branche remix) — renommage en groupe, accueil web à jour tout seul, nouveautés 6 + 6

- Gestionnaire de fichiers : **Renommer en groupe** (dossier ouvert, sous-dossiers au choix, dossiers et/ou
  fichiers) : « Retirer les {…} » en un clic, ou Rechercher / remplacer (texte ou expression régulière, majuscules
  au choix) ; l'extension n'est pas touchée par défaut. Aperçu « avant → après » à cocher ; noms en conflit
  signalés et non cochés ; renommage du plus profond au moins profond.
- Page web : l'accueil se **met à jour tout seul** toutes les 2 minutes (et au retour sur l'onglet), sans recharger
  la page ; le carrousel garde le titre affiché si la liste n'a pas changé.
- Nouveautés (accueil TV et web, économiseur) : **6 films et 6 séries**, les plus récents ajouts du fournisseur
  (dernier jour d'abord, puis les précédents pour compléter) ; **15 s** par titre ; sur la page web, pause quand la
  souris est sur le carrousel.

## Remix 56 (branche remix, serveur seul) — fenêtre « Déplacer » lisible

- Gestionnaire de fichiers : dans la fenêtre « Déplacer », le chemin de destination s'étirait en une grande zone
  vide qui repoussait la liste des dossiers en bas ; il tient maintenant sur une ligne, la liste juste en dessous.

## Remix 55 (branche remix, serveur seul) — infos TMDB aux noms standard

- Film : toujours movie.nfo, poster.jpg, fanart.jpg, clearlogo.png (noms reconnus par Jellyfin, Plex et Kodi,
  valables pour toutes les versions du film).
- La médiathèque de Luciole lit aussi « movie.nfo » quand il n'y a pas de .nfo au nom de la vidéo
  (les images poster.jpg, fanart.jpg, clearlogo.png étaient déjà lues).

## Remix 54 (branche remix, serveur seul) — infos TMDB d'un film en plusieurs versions

- Un dossier de film avec plusieurs vidéos (4K, 1080p, SD…) reçoit des noms communs à toutes les versions :
  movie.nfo, poster.jpg, fanart.jpg, clearlogo.png. Avec une seule vidéo, les noms suivent toujours la vidéo.

## Remix 53 (branche remix, serveur seul) — infos TMDB : noms comme la vidéo, choix des fichiers et des images

- Film : les fichiers sont nommés d'après la vidéo : « Titre (2002) {tmdb-170}-poster.jpg », « -fanart.jpg »,
  « -clearlogo.png », « Titre (2002) {tmdb-170}.nfo » (la plus grosse vidéo s'il y en a plusieurs).
  Série : noms standard (tvshow.nfo, poster.jpg…), inchangés.
- Après le choix du titre : choix de l'affiche, du fond et du logo parmi toutes les images TMDB (langue indiquée),
  et cases pour écrire ou non chaque fichier (affiche, fond, logo, .nfo ; pour une série : affiches des saisons,
  .nfo et vignettes des épisodes).

## Remix 52 (branche remix, serveur seul) — « Choisir la fiche » sans faux bouton

- Ma bibliothèque › Corriger la fiche › Choisir la fiche : le bouton vert s'appelait « Annuler » et fermait la
  fenêtre. Il disparaît : un clic sur le bon titre le choisit (« Annuler » reste pour fermer).

## Remix 51 (branche remix, serveur seul) — icône des fichiers texte

- Gestionnaire de fichiers : les fichiers texte (.nfo, .txt, .srt…) ont de nouveau une icône (page de texte).

## Remix 50 (branche remix, serveur seul) — infos des vidéos et infos TMDB dans les dossiers

- Gestionnaire de fichiers : bouton ⓘ sur les vidéos (et dans la fenêtre de lecture) : durée, taille, débit,
  conteneur ; vidéo (résolution, codec, images/s, HDR10/HLG/Dolby Vision) ; pistes son (langue, codec, canaux) et
  sous-titres intégrés (forcés, par défaut). Lu par ffprobe.
- Bouton ★ « Infos TMDB » sur un dossier de film ou de série (et en haut d'un tel dossier) : recherche sur TMDB
  (Film ou Série, titre modifiable), choix du bon titre, puis les anciennes images et anciens .nfo du dossier et des
  saisons sont supprimés et remplacés, noms Kodi / Jellyfin : movie.nfo ou tvshow.nfo, poster.jpg, fanart.jpg,
  clearlogo.png, seasonNN-poster.jpg, et pour chaque épisode (SxxEyy ou 1x02) son .nfo et sa vignette -thumb.jpg.
  Vidéos et sous-titres jamais touchés. Barre de progression.

## Remix 49 (branche remix, serveur seul) — lire les fichiers texte dans /fichiers

- Gestionnaire de fichiers : un clic sur un .nfo, .txt, .srt, .log, README… l'affiche dans la page (police à chasse
  fixe, retour à la ligne au choix, bouton Télécharger). Les .nfo en CP437 (cadres ASCII art) et les textes en
  Windows-1252 s'affichent avec leurs bons caractères ; au-delà de 2 Mo, seul le début est montré.

## Remix 48 (branche remix, serveur seul) — guide TV en grille sur la page web, logo cliquable

- Page web : **Guide TV en grille** (entrée dans la barre de gauche et bouton dans TV en direct) : chaînes en lignes,
  heures en colonnes, trait de l'heure actuelle ; catégorie au choix (votre bouquet par défaut, retenue) ; jours d'hier
  à J+6 ; « Maintenant ». Clic sur une émission : fiche avec Regarder, Depuis le début, Enregistrer, Après la
  diffusion, Regarder en replay ou Récupérer selon le cas ; les émissions programmées portent un point rouge.
  Clic sur une chaîne : lecture en direct.
- Éditeur IPTV : un clic sur le logo d'une chaîne ouvre le choix du logo (crayon au survol) ; le bouton « Logo » disparaît.

## Remix 47 (branche remix, serveur seul) — où est rangé un téléchargement

- Page web › Téléchargements : un téléchargement terminé affiche « Rangé dans Films gardés › Titre », avec un lien qui
  ouvre ce dossier dans le gestionnaire de fichiers ; « Était rangé dans… » si le fichier a été déplacé ou supprimé.

## Remix 46 (branche remix, serveur seul) — page du code des fichiers

- Le texte d'aide des cases du code n'est plus coupé (« Nouveau code », « Retapez le code »).

## Remix 45 (branche remix, serveur seul) — gestionnaire de fichiers

- Nouvelle page **/fichiers** (pas de lien dans le menu) : dossiers de Luciole (téléchargements, enregistrements,
  films et séries gardés) et partages montés. Parcourir, lire une vidéo ou une image, télécharger, renommer,
  déplacer (y compris d'un partage à l'autre), nouveau dossier, supprimer (avec confirmation), envoyer des fichiers
  (glisser-déposer, barre de progression).
- Le dossier de travail du serveur (/var/lib/luciole) est visible **en lecture seule**, sans la base de données,
  la configuration ni les identifiants des partages. /etc/luciole n'est jamais accessible. Chemins vérifiés (pas de
  sortie par « .. » ni par un lien).
- Protégée par un **code de 4 à 8 chiffres** choisi à la première visite (gardé haché ; 5 essais faux = 5 minutes
  d'attente) ; le navigateur le retient 30 jours. Changement du code depuis la page.

## Remix 44 (branche remix, serveur seul) — lueur du bloc direct sans bords

- Page web : la lueur derrière l'image de la chaîne n'est plus coupée en haut et en bas par son bloc ; elle déborde
  et s'éteint d'elle-même (flou plus large). Plus de lignes horizontales.

## Remix 43 (branche remix, appli TV seule) — bas des lettres des grands titres

- Accueil, carrousel et fiches : les grands titres limités à deux lignes coupaient le bas des lettres (g, j, p, q, y).

## Remix 42 (branche remix, serveur seul) — fondu du carrousel web, suite

- L'image du carrousel s'efface elle-même vers le bas, et la lueur du bloc direct n'est plus coupée net par son bord
  du haut : plus aucune ligne entre les nouveautés et le direct, même sur les images claires à droite.

## Remix 41 (branche remix) — corrections visuelles

- Page web : le carrousel des nouveautés se fond dans la page (dégradé plus long vers le fond, sans ligne avec le
  bloc du direct) ; le nom des titres perd le préfixe du fournisseur (|FR|, [FR], FR |).
- TV, fiche d'un programme dans le lecteur : les boutons passent à la ligne au lieu d'être coupés
  (« Récupérer après la diffusion » entier). Économiseur : même nettoyage des noms.

## Remix 40 (branche remix, serveur seul) — chaînes de nouveau rapides à s'ouvrir

- Depuis le remix 34, après chaque zapping de la TV, le serveur attendait jusqu'à 15 s que le fournisseur annonce
  la connexion libérée avant de donner l'adresse de la chaîne suivante. Cette attente n'est plus faite qu'après la fin
  d'un enregistrement (30 s au plus après), le seul cas où elle sert.

## Remix 39 (branche remix) — sources de secours des chaînes

- Page web › Éditeur IPTV › bouquet : bouton **+ Secours** sur chaque chaîne. On y range, dans l'ordre, d'autres
  sources de la même chaîne (autre fournisseur, autre qualité FHD/HD/SD). Luciole propose celles qui portent le même
  nom une fois le pays et la qualité retirés ; une recherche permet d'en ajouter d'autres.
- TV, direct : démarrage sur la première source fiable ; si l'image **se coupe, se fige plus de 8 s, charge plus
  de 8 s ou se répète**, passage automatique à la source suivante (message, badge orange « Secours · fournisseur »).
  On y reste jusqu'au prochain zapping.
- Chaque coupure est notée : une source qui a coupé 3 fois en 24 h passe en dernier au démarrage suivant.
  Le journal du serveur indique les coupures et les lectures sur une source de secours.
- Les enregistrements ne basculent pas encore.

## Remix 38 (branche remix) — nouveautés du jour, carrousel web, économiseur d'écran TV

- Le carrousel (accueil TV, accueil web, économiseur) montre **les ajouts du fournisseur le jour de sa dernière mise
  à jour**, et seulement eux : 8 ce jour-là, 8 titres ; 3, 3 titres (au plus 20 films et 20 séries). Bouquet
  « Nouveautés » du fournisseur s'il existe ; un même titre chez deux fournisseurs n'apparaît qu'une fois.
- Page web : **carrousel des nouveautés** en haut de l'accueil (fond TMDB, titre, année, note, résumé ; Regarder,
  Voir la fiche ; points et flèches ; défilement toutes les 9 s, en pause quand un film ou une fiche est ouvert).
- TV : **économiseur d'écran** en plein écran, sans le menu, après 5 minutes sans télécommande (Réglages :
  désactivé, 2, 5, 10 ou 15 min). Jamais pendant une lecture ou un aperçu. OK ouvre la fiche du titre affiché,
  toute autre touche ramène où l'on était.

## Remix 37 (branche remix, appli TV seule) — bouton Enregistrer dans le lecteur, catégorie à l'ouverture

- Barre du lecteur en direct : bouton **Enregistrer** après Replay (comme la touche rouge) ; pendant l'enregistrement,
  il devient **Arrêter l'enregistrement** avec le point rouge qui clignote.
- Réglages › **Catégorie à l'ouverture** : Choisir la catégorie (comme avant), La dernière utilisée, Favoris, Toutes les
  chaînes, Avec replay ou une de vos catégories. TV ouvre directement la liste de ses chaînes ; Retour revient aux
  catégories. Une catégorie verrouillée n'est pas ouverte d'office.
- Les petits menus de choix défilent quand ils sont longs.

## Remix 36 (branche remix, serveur seul) — fonds TMDB pour le carrousel de l'accueil

- Le carrousel de l'accueil (nouveautés films et séries) prend le **fond TMDB en haute définition** au lieu de la
  jaquette ou du fond du fournisseur : un fond sans texte d'abord, au moins 1920 px si possible.
  Un fond corrigé à la main reste prioritaire.
- Recherche en arrière-plan (l'accueil n'attend jamais), lancée aussi juste après chaque synchronisation ; gardée en
  base, redemandée au bout de 30 jours si TMDB n'a rien. Il faut la clé TMDB dans la configuration.
- Les grandes images (1280 px et plus) sont enregistrées en meilleure qualité JPEG.

## Remix 35 (branche remix) — avancer dans la vidéo sur la page web, boutons de la fiche

- Page web, films, épisodes, enregistrements et « Regarder et garder » : **barre de lecture sur toute la durée**.
  Un clic saute à ce moment-là, aussi quand le serveur convertit avec ffmpeg (la lecture repart de là, même langue et
  mêmes sous-titres). Boutons **−10 s / +30 s**, flèches ← →, espace pour la pause, F pour le plein écran, M pour le son.
  La durée vient de ffprobe quand le fournisseur ne la donne pas.
- TV, fiche film et série : « Depuis le début » devient un bouton **↺** (bulle « Depuis le début »), la flèche devient
  **« Télécharger »** en toutes lettres, « Autres sources » devient « Sources » ; si la rangée est trop longue, elle
  **défile** avec la télécommande : plus de bouton coupé.

## Remix 34 (branche remix) — regarder pendant l'enregistrement, REC, séries en « Regarder et garder »

- Enregistrer la chaîne qu'on regarde (touche rouge, ou fiche du programme) : la TV lâche sa connexion, le serveur
  enregistre tout de suite et la TV regarde **depuis l'enregistrement** (plus de coupure ni de tentatives de reconnexion).
  Une chaîne qui s'enregistre ne passe plus jamais par l'adresse du fournisseur gardée en mémoire.
- **Point rouge clignotant REC** dans la barre du lecteur ; la touche rouge **arrête** l'enregistrement (aussi dans la
  fiche du programme). Page web : point REC et « Arrêter l'enregistrement » dans TV en direct.
- Émission déjà commencée, chaîne avec replay : le **début** est récupéré depuis le replay et collé devant.
- **Téléchargés** ne montre plus que les films et les séries ; ce qui est programmé est dans **Enregistrés**
  (web : Enregistrements).
- Regarder et garder : **Garder** range dans Films gardés / Séries gardées et retire le titre de Téléchargés (le
  dossier doit être choisi) ; un titre déjà là se relit **sans nouveau téléchargement** ni doublon ; pour une série,
  le menu propose l'**épisode suivant** et les épisodes **s'enchaînent** en Regarder et garder, avec une seule question.
- Journal : début et fin des enregistrements, téléchargements, lecture depuis l'enregistrement.

## Remix 33 (branche remix) — enregistrements, « Regarder et garder », plage horaire, corrections du test

- **Écran Enregistrements** : « Enregistrés » dans le menu de la TV (sous TV), « Enregistrements » sur la page web
  (sous Replay). Par chaîne et par date, avec image, résumé, reprise, « vu » et Supprimer. Ils ne vont plus dans
  « Ma bibliothèque » (Configuration › Stockage propose de retirer l'ancien dossier).
- **Deux choix** pour une émission à venir sur une chaîne avec replay : « Enregistrer » (en direct, par défaut) ou
  « Récupérer après la diffusion ». **Récupérer** une émission passée depuis le replay. Une récupération interrompue
  reprend à la minute près.
- **Regarder une chaîne pendant son enregistrement** : depuis l'enregistrement en cours, sans seconde connexion.
- **Barres de progression** des enregistrements (heure de fin, temps restant, début manqué en grisé, taille qui grandit)
  et des récupérations ; la tâche interne du replay ne s'affiche plus en double sur la TV.
- **MKV** : les enregistrements sont rangés en MKV sans réencodage, à partir de la première image complète (plus de
  début gris dans VLC ; on peut avancer). Réglage pour garder le TS.
- **Regarder et garder** : le serveur télécharge pendant la lecture ; à la fin Garder, Supprimer ou Plus tard
  (« À trier », effacé au bout de 30 jours).
- **Plage horaire des téléchargements** (Stockage) et « Lancer maintenant ».
- Dossiers **Films gardés / Séries gardées** : les téléchargements et les films gardés y sont rangés.
- Le serveur **patiente et réessaie** quand le fournisseur n'a pas encore libéré la connexion (lecture et reprise d'un
  téléchargement) ; les erreurs de lecture de la page web vont dans le journal.
- Page web : le direct en **M3U8** passe directement par la copie MP4 du serveur.
- TV : plus de pastille « En cours » dans le menu ; l'heure, plus grande, y est centrée.
- Stockage : cartes des partages plus larges ; l'explication LXC seulement en cas d'échec ; date du service de montage
  corrigée. Ma bibliothèque : un long chemin ne passe plus sous « Retirer ».

## Remix 32 (branche remix) — téléchargements, enregistrements, partages réseau, assistant d'installation

- **Téléchargements sur le serveur** : bouton Télécharger dans la fiche d'un film ou d'une série (TV et page web),
  avec la taille avant de lancer (film, saison, série entière) et la place libre. Rangement Films / Séries par titre
  et saison. Pause automatique quand l'abonnement sert à regarder, reprise là où ça s'était arrêté.
- **Enregistrements** d'émissions à venir : depuis le guide et la fiche d'un programme sur la TV, depuis TV en direct
  sur la page web. Récupéré depuis le replay après la diffusion quand la chaîne en a un, sinon enregistré en direct.
- Nouvel écran **Téléchargés** sur la TV et page **Téléchargements** sur le web : progression, pause, reprise, annulation.
- Configuration › **Stockage** : partages SMB/NFS montés dans `/mnt/luciole` par un petit service root
  (`luciole-partages`), choix des dossiers avec un explorateur, ajout automatique à « Ma bibliothèque ».
- **Assistant d'installation** dans la page web (`/assistant`) : à la première installation, plus besoin de `nano`.
  Mot de passe d'administration, abonnement (testé avant d'enregistrer), clé TMDB, dossier des téléchargements,
  puis l'adresse à taper sur le téléviseur. Relançable depuis Configuration › Serveur.
- Le service peut écrire dans `/mnt`, `/media` et `/srv` (dossiers des téléchargements) ; mettre à jour avec `install.sh`.

## Remix 31 (branche remix) — surfaces et fenêtres aux couleurs du thème

- TV et page web : fonds, cartes, menu latéral et grille du guide prennent un tout petit reflet de la couleur du thème
  (vert pour Luciole, bleu pour Océan, etc.) au lieu d'un gris-vert fixe.
- Toutes les fenêtres partagent la même surface teintée, un léger reflet en haut, le même bord et la même ombre :
  sur la TV les petits menus, le guide, la fiche d'un programme, la liste des chaînes, le choix du bouquet et les
  dialogues (code parental…) ; sur la page web les fiches, le menu des pistes, le code parental et les listes
  déroulantes. La transparence réglable s'applique à toutes celles de la TV.
- Les derniers panneaux collés au bord (fiche d'un programme dans TV en direct, choix du bouquet) deviennent flottants.

## Remix 30 (branche remix, TV seulement) — liste des chaînes flottante, transparence réglable

- La liste des chaînes du lecteur (← pendant le direct) devient une fenêtre flottante à gauche ; ← remonte toujours au
  choix du bouquet et la liste tourne en boucle.
- Réglages › **Transparence des fenêtres** : Opaques, Légère (par défaut), Moyenne ou Forte. S'applique aux petits menus,
  au guide, à la fiche d'un programme et à la liste des chaînes.

## Remix 29 (branche remix, TV seulement) — guide du lecteur en fenêtre flottante

- Dans le lecteur du direct, le guide de la chaîne et la fiche d'un programme s'ouvrent en fenêtres flottantes
  (coins arrondis, marges autour) au lieu d'un panneau collé au bord droit de l'écran.

## Remix 28 (branche remix, TV seulement) — liste des chaînes du lecteur

- Liste des chaînes ouverte avec ← pendant le direct : un nouvel appui sur ← remonte d'un coup au choix du bouquet,
  même au milieu de la liste.
- La liste tourne en boucle : ↓ sur la dernière chaîne revient à la première, ↑ sur le choix du bouquet mène à la
  dernière chaîne.

## Remix 27 (branche remix) — bouquet des autres sources, petit menu du lecteur

- « Autres sources » (TV) et « Aussi disponible » (page web) affichent aussi le nom du bouquet du fournisseur de chaque
  copie, qui porte souvent la qualité (« 4K HDR », « FHD »…) ; sur la TV, le bouquet de la copie affichée est rappelé
  en tête du menu, pour comparer.
- Lecteur TV (films, séries et direct) : « Image, son et sous-titres » s'ouvre en petit menu au-dessus du bouton, au
  lieu du panneau à droite de l'écran.

## Remix 26 (branche remix, serveur seulement) — décalage image et son

- Lecture web par ffmpeg à partir d'une position (reprise d'un film, changement de langue ou de sous-titres) : l'image,
  copiée telle quelle, repartait de l'image clé précédente, parfois plusieurs secondes avant, alors que le son
  repartait pile à la position demandée — l'image était en retard sur le son. Image et son repartent maintenant
  ensemble de l'image clé (quelques secondes plus tôt que demandé), et les sous-titres sont recalés dessus.
- Les images B ne retardent plus l'image d'un ou deux dixièmes de seconde (MP4 en flux sans liste de montage).

## Remix 25 (branche remix, serveur seulement) — langue et sous-titres dans la page web

- Films et épisodes (fournisseur et médiathèque) : bouton **« Langue et sous-titres »** en haut du lecteur plein écran.
  Le serveur lit la liste des pistes au lancement (ffprobe, gardée 12 h) : langues avec codec et canaux, sous-titres
  texte (SRT, ASS, WebVTT…). Les sous-titres en image (PGS, DVD) sont listés mais pas pris en charge.
- Une piste son ou des sous-titres choisis : la lecture repart au même endroit par ffmpeg, qui envoie la bonne piste
  son et écrit les sous-titres au fil de la lecture (une seule connexion au fournisseur). Ils s'affichent dans les
  trois lecteurs, plein écran compris.
- Le dernier choix (langue et sous-titres) est retenu par le navigateur et repris quand le titre suivant les propose.

## Remix 24 (branche remix, serveur seulement) — replay dans la page web

- Nouvelle entrée **Replay** dans la barre de gauche : les chaînes avec replay ; un clic sur une chaîne ouvre ses
  émissions passées, rangées par jour (aujourd'hui, hier, …), avec l'heure, le titre et le résumé.
- Bouton **Replay** aussi sur toute chaîne qui en a, dans TV en direct.
- Un clic sur une émission la lit dans le lecteur plein écran de la page (avance et recul possibles), par le relais
  du serveur comme le reste : flux direct si le navigateur sait le lire, sinon copie MP4 par ffmpeg.

## Remix 23 (branche remix, serveur seulement) — « Avec replay »

- La catégorie « Avec replay » du direct prend aussi les chaînes rangées dans vos bouquets personnels. Elle ne
  regardait que les bouquets visibles du fournisseur : quand ils sont tous masqués, elle restait vide.

## Remix 22 (branche remix) — quatre thèmes de couleur en plus

- En plus de Luciole (vert) et Ambre : **Océan** (bleu), **Violet**, **Corail** (rose-orangé) et **Menthe** (turquoise),
  sur la TV et sur la page web, choisis séparément. Seule la couleur d'accent change, la base reste sombre.
- TV : le réglage Thème ouvre un petit menu avec une pastille de couleur par thème (au lieu d'alterner à chaque OK).

## Remix 21 (branche remix, serveur seulement) — listes déroulantes aux couleurs du thème

- Page web : les listes déroulantes (tri, thème, langue, versions…) s'ouvrent aux couleurs de Luciole, la surbrillance
  suit le vert ou l'ambre au lieu du bleu du système (Chrome et Edge récents ; les autres navigateurs gardent leur liste).
- Cases à cocher et boutons radio aussi dans la couleur du thème.

## Remix 20 (branche remix) — un titre sur tous les emplacements

- **Recherche** : vos fichiers (médiathèque) sont toujours trouvés, même si leur catégorie « Mes films » ou « Mes séries »
  est masquée dans les listes ; la ponctuation ne compte plus (« 28 jours » trouve « 28.Jours.Plus.Tard »).
- **Autres sources** dans la fiche d'un film ou d'une série (TV : bouton et petit menu ; page web : « Aussi disponible ») :
  le même titre chez un autre fournisseur ou dans la médiathèque, avec sa qualité (4K, FHD…, ou la définition réelle du
  fichier) et ses étiquettes (MULTI, VFF…). Un choix ouvre la fiche de cette copie. Le titre est reconnu par son nom
  nettoyé (sans « FR | », année ni étiquettes) et son année, à un an près.

## Remix 19 (branche remix, serveur seulement) — recherche et Bibliothèque

- La recherche trouve maintenant les titres de la Bibliothèque même quand leur catégorie du fournisseur est masquée
  (avant, seuls les titres rangés dans un bouquet personnel échappaient à ce filtre). Ils sortent en tête des
  résultats, suivis des titres de la médiathèque, puis du reste du catalogue.

## Remix 18 (branche remix, serveur seulement) — recherche et médiathèque

- La recherche (TV et page web) montre maintenant les films et séries de votre médiathèque en premier. Les résultats
  étaient limités à 40 et triés par date d'ajout : vos fichiers, datés du fichier, passaient souvent derrière les
  nouveautés du fournisseur et disparaissaient de la liste. La limite passe aussi à 60 titres.

## Remix 17 (branche remix, TV seulement) — tri de la Bibliothèque harmonisé

- La Bibliothèque reprend le bouton de tri de Films et Séries : en haut à droite, petit menu, touche verte
  (au lieu de la puce qui changeait de tri à chaque OK).

## Remix 16 (branche remix, TV seulement) — bouton de tri accessible

- Le bouton de tri des Films et des Séries était placé au bout de la rangée des catégories : avec beaucoup de
  catégories, la télécommande ne l'atteignait presque pas. Il passe en haut à droite : depuis la grille, ↑ mène aux
  catégories, puis ↑ au tri. La touche verte ouvre aussi le tri.

## Remix 15 (branche remix) — trier les films et les séries

- Films et Séries du fournisseur se trient, sur la TV (bouton à droite des catégories, petit menu) et sur la page web
  (liste à côté de la recherche) : ajout récent, ordre du serveur, de A à Z, de Z à A, année (récent ou ancien d'abord),
  mieux notés. Le choix est retenu séparément pour les films et les séries.
- La synchronisation garde l'ordre du fournisseur et l'année de chaque titre (champ du fournisseur, sinon l'année écrite
  dans le nom). Les titres déjà en base reçoivent l'année de leur nom dès le démarrage ; l'ordre du serveur arrive à la
  synchronisation suivante.
- Un bouquet personnel de films ou de séries garde son ordre choisi à la main, sauf si un autre tri est demandé.

## Remix 14 (branche remix) — acteurs, qualité, zapping, image du programme

- **Acteurs avec photos** dans la fiche des films et des séries, sur la TV et sur la page web (photos et rôles de TMDB,
  gardés 30 jours). Sur la TV : une rangée de portraits en bas de la fiche d'un film ; bouton « Distribution » sur une série.
  Sans fiche TMDB, la liste des noms du fournisseur reste affichée comme avant.
- **Qualité réelle** des titres de la bibliothèque dans la fiche : 4K, 1080p, 720p ou SD, d'après le fichier, avec les codecs
  vidéo et son. Une série affiche la définition de la plupart de ses épisodes. Les titres du fournisseur ne changent pas.
- **Zapping plus rapide** sur la TV : l'adresse des chaînes voisines est préparée pendant la lecture, une seule pression sur
  P+/P− part presque tout de suite (les pressions rapprochées attendent toujours la dernière), et la mémoire tampon du direct
  propose « Minimal (1 s) ».
- **Tableau de bord web** : l'image du programme en cours remplace le grand logo de la chaîne en tête, et le petit logo
  dans les cartes des chaînes (le logo reste en coin). Sans image dans le guide, le logo revient.

## Remix 13 (branche remix) — code parental dans la page web

- Ouvrir un bouquet verrouillé dans la page web (Direct, Films, Séries, Favoris) demande maintenant le code parental
  au lieu d'afficher « verrouillé par le code parental ». L'ouverture vaut pour l'onglet : un bouton « 🔓 Refermer »
  apparaît en haut, et fermer l'onglet referme aussi. La lecture (relais direct ou ffmpeg) suit cette ouverture.
- Le nombre affiché à côté du nom d'une catégorie n'est plus celui de la catégorie précédente.

## Remix 12 (branche remix) — page « Error response 501 »

- La page web affichait parfois « Error code: 501 — Unsupported method ('{}GET') ». Le serveur répondait à certaines
  requêtes POST (arrêt du relais à la fermeture du lecteur, jeton refusé, adresse inconnue) sans lire leur contenu `{}` ;
  sur la même connexion, ce reste se collait devant la page suivante. Le contenu est maintenant toujours lu.

## Remix 11 (branche remix) — Configuration de la page web

- **Éditeur IPTV** : une seule fenêtre en 3 colonnes remplace Mes bouquets, Chaînes, Noms, Guide et Bouquets du fournisseur.
  À gauche vos bouquets et ceux du fournisseur (« Voir › » ouvre une catégorie), au centre la liste des chaînes ou des titres
  à éditer, à droite les outils (code parental, association au guide, sources du guide, règles des noms).
  Un sélecteur Direct / Films / Séries en tête. Les fonctions d'édition sont inchangées.
- **Ma bibliothèque** : une seule fenêtre remplace Bibliothèque, Films et séries et Médiathèque : catégories et dossiers
  à gauche, titres rangés, choix de titres ou fichiers au centre. Sélecteur Films / Séries.
- Sur un écran moyen, le menu de la Configuration se réduit à ses icônes et les outils passent sous la liste.
- Le rouge du tableau de bord (direct, barres de progression) suit la couleur du thème (vert ou ambre).
- Onglets « Serveur » (ex-Configuration) et « Lecture » ; anciens liens (#chans, #lib…) redirigés vers les éditeurs.

## Remix (branche remix) — accueil de la TV

- Bannière : chaque nouveauté est une couche d'images posée invisible ; le texte ne change qu'une fois ces images
  chargées par le téléviseur, puis la couche apparaît en fondu : le texte et l'image changent **ensemble**
  (sur la TV, l’image arrivait une à deux secondes après le résumé).
- Bannière sans vrai fond (ou fond introuvable) : la jaquette n'est plus étirée et floue ; elle **flotte, nette, à droite**,
  sur un fond flouté tiré d'elle.
- Les programmes des chaînes récentes et favorites se mettent à jour toutes les 3 minutes et au réveil du téléviseur
  (ils restaient ceux de la veille). La pastille « En cours » suit aussi l'heure.

## Remix (branche remix) — page web : regarder, et Configuration à part

- La barre d'icônes sert à **regarder** : Tableau de bord, TV en direct, Chaînes favorites, puis **Films**, **Séries**
  et **Bibliothèque**. Tout le réglage est sous l'engrenage, qui ouvre la **Configuration** (l'ancien onglet
  « Configuration », qui édite config.toml, s'appelle maintenant « Serveur »).
- Films et Séries : catégories à gauche (avec filtre), affiches à droite (recherche, chargement au fil du défilement) ;
  Bibliothèque : Films / Séries et vos catégories. Un clic ouvre la **fiche** (fond, affiche ou logo, résumé,
  distribution, version pour les films de la médiathèque, saisons et épisodes) ; **Regarder**, **Reprendre**, **Depuis le début**.
  La progression est enregistrée comme sur la TV (reprise d'un appareil à l'autre).
- **Trois lecteurs** au choix, comme IPTVnator : HTML5, Video.js, ArtPlayer (Configuration → Lecture, par navigateur).
- **Relais direct** : le serveur passe le flux tel quel et le navigateur le décode (mpegts.js pour le direct en .ts,
  lecture native pour les films en MP4, avance rapide comprise) : démarrage nettement plus rapide.
  En automatique, si rien ne démarre, la page repasse d'elle-même par **ffmpeg** (son AC3, .mkv…). Toujours une seule
  connexion par abonnement. Les fichiers lisibles de la médiathèque sont lus sans relais.
- Video.js, ArtPlayer et mpegts.js sont chargés depuis jsDelivr par le navigateur ; sans internet, HTML5 et ffmpeg.

## Remix (branche remix) — retouches

- TV : le choix de la version, la liste des **bonus** et la **catégorie de la Bibliothèque** s'ouvrent en **petit menu sous leur bouton**
  (ou sous l'affiche, dans la Bibliothèque), plus en panneau à droite.
- TV, lecteur du direct : le carré du logo est **semi-transparent**, l'image passe à travers.

## Remix (branche remix) — étapes 4 et 5

- Page web façon IPTVnator, couleur Luciole : **barre d'icônes** à gauche (Tableau de bord, TV en direct, Chaînes
  favorites, Bibliothèque, Chaînes, Guide, Médiathèque, Paramètres) et **barre du haut** avec la recherche (Ctrl+K),
  le thème et la langue.
- **Tableau de bord** : la dernière chaîne regardée en grand (programme, résumé, progression, « Regarder en direct »),
  les chaînes récentes et favorites en cartes, puis l'état du serveur (abonnements, catalogue, téléviseur, Bibliothèque).
- **TV en direct** dans la page : catégories avec leur nombre de chaînes (et un filtre), chaînes avec programme,
  progression, favori (cœur) et infos, tri de A à Z, et le **lecteur** à droite. La recherche du haut cherche les chaînes.
- **Lecture dans le navigateur par le serveur** : ffmpeg recopie le flux en MP4 (vidéo telle quelle, son en AAC).
  Une seule connexion par abonnement : avant chaque nouvelle chaîne, l'ancienne est fermée et ffmpeg arrêté ;
  fermer la page ou « Arrêter » libère aussi la connexion. `install.sh` installe ffmpeg s'il manque.
- **Paramètres** : les onglets deviennent un menu de sections à gauche (Application, Bibliothèque, Chaînes et guide)
  avec un titre et une description ; la recherche du haut filtre les sections. Rien ne change dans les sections.
- Correction : l'onglet Abonnements affichait les fiches de la Configuration (deux fonctions portaient le même nom).

## Remix (branche remix) — étape 3

- TV : les autres écrans prennent le style du remix. Films, Séries, Bibliothèque, Favoris, Historique, Recherche
  et Réglages ont un grand titre avec une ligne d'information (nombre de titres, version…) ; les puces, boutons,
  réglages et champs ont le focus de la couleur du thème. Historique et Favoris ne sont plus des tuiles en tête
  des grilles Films / Séries : ils sont dans le menu.
- TV, lecteur du direct : le logo de la chaîne, à droite de la barre d'information, est dans un carré sombre,
  à la même échelle que les logos des listes.
- TV : les jaquettes des abonnements sont de nouveau affichées entières (bandeaux VFF, 4K… compris).

## Remix (branche remix) — étape 2

- TV, écran **Télévision en direct** façon IPTVnator : à gauche les catégories (Favoris, Toutes les chaînes,
  Avec replay, vos bouquets, ceux du fournisseur), OK ouvre la liste des chaînes (numéro, logo, programme en cours
  et progression). Gauche ou Retour revient aux catégories. À droite, un grand cadre d'aperçu :
  OK lance l'aperçu, OK encore passe en plein écran. Sous l'aperçu : le programme, la suite et les boutons
  Plein écran, Guide TV, Favori, Replay et la fiche de la chaîne. Touches de couleur et chiffres comme avant.
- TV, **Guide TV en grille plein écran** : Maintenant, −1 jour, Plus tôt, Plus tard, +1 jour, la date et le créneau
  affichés, une ligne pour l'heure ; en bas, le détail du programme choisi avec Regarder en direct (ou en replay)
  et Actualiser le guide.
- TV, accueil : la bannière tourne vraiment toutes les 8 secondes (elle ne s'arrête que 8 secondes après un appui
  sur ses boutons). Les rangées Films et Séries ne montrent que les abonnements, plus la médiathèque.
  Plus d'étiquette FILM / SÉRIE ; sur les jaquettes des abonnements, le bandeau du haut (VFF, 4K, VOSTFR…)
  est laissé hors cadre.
- Au démarrage d'un écran, le focus va dans le contenu, pas dans le menu.

## Remix (branche remix) — étape 1

- TV : **menu latéral fixe** à gauche (Accueil, TV, Films, Séries, Favoris, Historique, Bibliothèque, Recherche,
  Réglages), à la place des onglets du haut. La pastille de la chaîne en cours et l'heure passent en bas du menu.
  Gauche depuis le bord d'un écran ouvre le menu sur l'écran affiché ; droite y revient où on était.
- TV, accueil façon IPTVnator : grande bannière sur toute la largeur avec le **résumé**, **trois films et trois séries**
  des Nouveautés (bouquet « Nouveautés » du fournisseur, sinon les derniers ajouts), qui tournent toutes les 8 secondes.
  Boutons « Regarder » et « Découvrir » (la fiche) ; droite sur « Découvrir » passe à la nouveauté suivante.
- TV, accueil : rangées **Chaînes récentes**, Reprendre la lecture, Films, Séries, Chaînes favorites. Les chaînes
  ont des cartes avec logo, nom, programme en cours et progression ; les affiches portent l'étiquette FILM ou SÉRIE.
  La rangée choisie remonte en haut de l'écran.
- TV : le focus prend la couleur du thème (vert Luciole ou ambre) ; fond légèrement vert.
- Serveur : les chaînes regardées sont retenues (30 au plus) pour la rangée « Chaînes récentes » ;
  un aperçu dans le guide ne compte pas.

## Prochaine version (branche configurateur)

- Page web, onglet **Configuration** : abonnements (avec test de connexion), réseau, TMDB et synchronisation
  se règlent sans terminal. Mots de passe et clé TMDB jamais renvoyés à la page ; tout est vérifié avant
  d'écrire, l'ancienne version est gardée (`config.toml.bak`) et le serveur redémarre tout seul.
  Mot de passe d'administration facultatif pour cet onglet.
- `install.sh` donne au service le droit d'écrire `/etc/luciole/config.toml`.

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
