# Luciole – le serveur

*[English version](README.md)*

Le serveur fait tout le travail lourd à la place des écrans :

- toutes les 6 heures, il récupère le catalogue de chaque abonnement (Xtream ou liste M3U) et le guide des programmes ;
- il redimensionne affiches et logos, retire le fond noir des logos et garde tout en cache ;
- il retient l'historique, la reprise de lecture, la Bibliothèque, les favoris et vos bouquets ;
- il enregistre, télécharge, relaie les flux vers le navigateur et peut ouvrir Luciole quand le téléviseur s'allume ;
- il sert la page web (`http://luciole.local:8765`) et répond à l'appli TV et à l'appli pour ordinateur.

Il tourne avec Python 3.11 ou plus et Pillow (paquets Debian), ffmpeg pour la lecture dans le navigateur et les
enregistrements, et Node.js pour le grabber du guide. Le script d'installation s'occupe de tout.

Sous Windows, voir [windows/LISEZMOI-WINDOWS.md](windows/LISEZMOI-WINDOWS.md).

## Où l'installer

N'importe quelle machine allumée en permanence sur le réseau de la maison, sous **Debian 12 ou 13** :

| Machine | Remarques |
|---|---|
| **Conteneur LXC sur Proxmox** | la solution la plus confortable : sauvegardes, redémarrage automatique, aucune machine en plus |
| **Raspberry Pi 4 ou 5** (Raspberry Pi OS 64 bits) | convient bien. La **première synchronisation est lente** (plusieurs minutes) : chaque image du catalogue est redimensionnée une fois. Préférez une carte SD rapide ou, mieux, un SSD en USB |
| **Un PC ou un mini-PC** sous Debian | comme le conteneur, sans Proxmox |

Comptez 1 Go de mémoire (2 Go avec de gros guides ou le grabber), et quelques Go de disque pour le cache des images.
Les enregistrements et téléchargements vont où vous voulez, un NAS par exemple.

La machine a besoin d'une **adresse fixe** : réservez-la dans votre modem (rubrique DHCP, souvent « adresse IP fixe »
ou « bail permanent »). Le téléviseur doit toujours la retrouver au même endroit.

## Exemple 1 : un conteneur Proxmox

Dans le shell de l'hôte Proxmox (adaptez le numéro 105 et le stockage `local-lvm`) :

```sh
pveam update
pveam available --section system | grep debian-13
pveam download local debian-13-standard_XXX_amd64.tar.zst      # le nom exact affiché juste avant

pct create 105 local:vztmpl/debian-13-standard_XXX_amd64.tar.zst \
  --hostname luciole --cores 2 --memory 1024 --swap 512 \
  --rootfs local-lvm:8 --net0 name=eth0,bridge=vmbr0,ip=dhcp \
  --unprivileged 1 --features nesting=1 --onboot 1
pct start 105
```

Le nom `luciole` donne directement l'adresse `luciole.local`. Un conteneur existant peut être renommé :
`pct set 105 --hostname luciole`, puis `pct reboot 105`.

Envoyez l'archive sur l'hôte Proxmox, puis poussez-la dans le conteneur (depuis votre ordinateur) :

```sh
scp luciole-server-1.2.0.tar.gz root@192.168.1.10:/root/
ssh root@192.168.1.10 "pct push 105 /root/luciole-server-1.2.0.tar.gz /root/luciole-server-1.2.0.tar.gz"
```

Puis, dans la console du conteneur (`pct enter 105`) :

```sh
cd /root && tar xzf luciole-server-1.2.0.tar.gz && cd luciole-server
LANG=fr_FR.UTF-8 sh install.sh
```

À la fin, le script affiche une adresse comme `http://192.168.1.x:8765/assistant` : ouvrez-la dans un navigateur.
L'**assistant d'installation** demande l'abonnement, la clé TMDB (facultative), le dossier des téléchargements et
explique le réglage du téléviseur. Rien à éditer à la main.

## Exemple 2 : un Raspberry Pi ou un PC

Sur un Raspberry Pi OS 64 bits ou une Debian fraîchement installée, en root :

```sh
cd /root && tar xzf luciole-server-1.2.0.tar.gz && cd luciole-server
sh install.sh
```

puis l'assistant dans le navigateur, comme ci-dessus. Le Raspberry Pi garde son propre nom ; `luciole.local`
pointe vers lui en plus.

## Ce que fait le script d'installation

- parle français si le système est en français (`LANG=fr_…`), anglais sinon ;
- installe `python3`, `python3-pil`, `nodejs` et `npm` (grabber du guide), `ffmpeg`, et `avahi-daemon` pour
  l'adresse `luciole.local` ;
- si la machine est encore en UTC, demande le fuseau horaire (sinon les heures du guide et des enregistrements
  seraient décalées). Sans question : `LUCIOLE_TZ=Europe/Brussels sh install.sh` ;
- copie Luciole dans `/opt/luciole`, la configuration dans `/etc/luciole`, les données dans `/var/lib/luciole` ;
- demande, à la première installation, si la médiathèque reste **en lecture seule** (par défaut) ou si Luciole peut
  **écrire** dans vos dossiers pour convertir le son (voir « Conversion du son »). Sans question :
  `LUCIOLE_ECRITURE=oui sh install.sh` ou `=non` ;
- installe les services `luciole`, `luciole-sync` (toutes les 6 heures) et, si besoin, `luciole-mdns` ;
- installe `cifs-utils` et `nfs-common`, crée `/mnt/luciole` et le petit service root `luciole-partages` qui monte
  les partages réseau choisis dans la page web ;
- installe l'outil `luciole-tester-chaines` (voir à la fin).

Pour ne pas publier `luciole.local` : `LUCIOLE_MDNS=non sh install.sh`.

**Mettre à jour** : décompresser la nouvelle archive et relancer `sh install.sh`. Configuration, données et réglages
sont conservés ; la base se met à niveau toute seule.

## Vérifier

Ouvrez **`http://luciole.local:8765`** dans un navigateur (ou `http://ADRESSE:8765`).

Si `luciole.local` ne répond pas :

- **Windows 10 et 11, macOS, iPhone, Android récent** : ça marche directement.
- **Linux** : il faut `nss-mdns`. Sur Arch : `pacman -S nss-mdns`, puis dans `/etc/nsswitch.conf`, sur la ligne
  `hosts:`, ajoutez `mdns_minimal [NOTFOUND=return]` avant `resolve`. Sur Debian/Ubuntu : `apt install libnss-mdns`.
- **Le téléviseur** ne connaît pas les adresses `.local` : dans l'appli, tapez l'adresse IP du serveur.

Si un compteur reste à 0, consultez le journal :

```sh
journalctl -u luciole -u luciole-sync -n 50
```

| Action | Commande |
|---|---|
| Relancer une synchronisation tout de suite | `systemctl start luciole-sync` (ou **Synchroniser maintenant** dans la page web) |
| Prochaine synchronisation prévue | `systemctl list-timers luciole-sync.timer` |
| Redémarrer le serveur | `systemctl restart luciole` |
| Mettre à jour Luciole | décompresser la nouvelle archive puis `sh install.sh` |

## La page web

**`http://luciole.local:8765`** ouvre le **tableau de bord** : les nouveautés en carrousel et la dernière chaîne
regardée. À gauche, la barre d'icônes pour regarder : Tableau de bord, TV en direct, Chaînes favorites, Guide TV,
Replay, Enregistrements, Films, Séries, Bibliothèque, Téléchargements. En haut : la recherche (Ctrl+K), le thème,
les logos et la langue, propres à ce navigateur. La roue dentée, en bas à gauche, ouvre la **Configuration**.

![Le tableau de bord](../images/web-dashboard.png)

### Regarder dans le navigateur

Le direct, le replay, les films, les séries et les enregistrements se lisent dans la page, avec la langue audio, les
sous-titres, l'avance et le recul, et la reprise d'un appareil à l'autre. Dans **Configuration › Lecture** :

- **Lecteur** : HTML5 (le plus léger), Video.js (commandes plus complètes) ou ArtPlayer (image dans l'image,
  réglages). Réglage propre à ce navigateur ;
- **Relais par le serveur** : *Automatique* (le flux tel quel, ffmpeg seulement si le navigateur ne sait pas le lire),
  *Toujours direct* ou *Toujours ffmpeg* (plus lent à démarrer, mais lit presque tout : son AC3, .mkv…).

Video.js, ArtPlayer et mpegts.js (pour le direct en .ts) sont chargés depuis internet (jsDelivr) par le navigateur.
Sans internet, la page reste sur le lecteur HTML5 et la conversion par ffmpeg.

Un abonnement ne permet souvent qu'une connexion : la page web, la TV et les enregistrements se la partagent.

![Regarder dans le navigateur](../images/web-player.png)

### La Configuration

| Rubrique | Ce qu'on y règle |
|---|---|
| **Abonnements** | l'état de chaque abonnement : échéance, jours restants, connexions, dernière synchronisation et dernière erreur, pastille (lettre et couleur) |
| **Serveur** | abonnements (ajout, modification, test), réseau, TMDB, synchronisation, accueil, sauvegarde, mot de passe d'administration |
| **Stockage** | partages réseau, dossiers des téléchargements et des enregistrements |
| **Lecture** | le lecteur de la page web et le relais des flux |
| **Téléviseur** | le démarrage automatique de Luciole avec le téléviseur |
| **Ma bibliothèque** | l'éditeur de la bibliothèque, dans sa propre page |
| **Éditeur IPTV** | bouquets, chaînes, guide, grabber, noms, code parental, dans sa propre page |

![La Configuration](../images/web-configuration.png)

### Serveur : abonnements, réseau, TMDB, sauvegarde

Le fichier `config.toml`, sans terminal :

- **Abonnements** : Xtream (adresse, identifiant, mot de passe, format du direct TS ou M3U8) ou **liste M3U**
  (une adresse). Dans *Réglages avancés* : guide XMLTV, identifiant interne, lettre, couleur, replay, décalage des
  numéros, et « Se présenter comme » pour un fournisseur qui refuse les lecteurs inconnus. **Tester la connexion**
  essaie l'abonnement avant d'enregistrer. Un abonnement s'ajoute aussi **depuis le téléphone**, avec le code QR
  affiché ici ou sur la TV.
- **Réseau** : adresse d'écoute et port. Après un changement de port, réglez la nouvelle adresse sur le téléviseur.
- **TMDB** : clé, langue, délai. **Synchronisation** : heures de guide, délai.
- **Accueil** : la langue des titres, les bouquets surveillés pour les nouveautés (bandeau, rangées, économiseur), et
  le bouquet ouvert d'office dans le direct, pour tous les appareils.

Les mots de passe et la clé TMDB ne reviennent jamais vers la page : un champ vide garde celui enregistré.
**Enregistrer et redémarrer le serveur** vérifie tout comme au démarrage, garde l'ancienne version dans
`/var/lib/luciole/config.toml.bak`, réécrit le fichier puis redémarre le serveur. Les commentaires du fichier
d'origine ne sont pas conservés ; ce que la page ne connaît pas est recopié tel quel.

**Sauvegarde** : un fichier avec vos bouquets et leurs règles, les catégories cochées, les noms et logos changés, les
chaînes de secours, le code parental, les favoris, les reprises, la bibliothèque et le guide. **Restaurer…** repart à
l'identique sur un autre serveur Luciole. Les identifiants des abonnements et les clés ne sont jamais dans le fichier.

Un **mot de passe d'administration**, facultatif, protège la Configuration : sans lui, tout appareil de votre réseau
peut l'ouvrir. Oublié, il se retire sur le serveur :

```
runuser -u luciole -- python3 -c "import sqlite3; d=sqlite3.connect('/var/lib/luciole/luciole.db'); d.execute(\"DELETE FROM meta WHERE k='admin_pw'\"); d.commit()"
```

À la main, tout est dans `/etc/luciole/config.toml`, un bloc `[[xtream]]` par abonnement :

```toml
[[xtream]]
nom = "Maison"
id = "maison"
server = "http://adresse-du-fournisseur:8080"
username = "votre_identifiant"
password = "votre_mot_de_passe"
decalage = 0
```

- **`id`** relie vos favoris, votre historique, vos bouquets et votre Bibliothèque à cet abonnement.
  Choisissez-le une fois, en minuscules, et n'y touchez plus.
- **`decalage`** s'ajoute à tous les numéros de chaînes de l'abonnement : avec `decalage = 1000`, la chaîne 1 du
  second fournisseur devient la 1001.
- Après une modification à la main : `systemctl restart luciole`, puis une synchronisation.

**Retirer un abonnement** : à sa synchronisation suivante, ses chaînes, films et séries disparaissent. Remis plus
tard avec le même `id`, il retrouve ses favoris et sa place dans les bouquets.

### Stockage : partages réseau, téléchargements et enregistrements

*Configuration › Stockage.*

Films, séries et émissions enregistrées sont rangés **sur le serveur**, jamais sur le téléviseur.

- **Partages réseau** : type (SMB pour un NAS Synology/Xpenology ou un partage Windows, ou NFS), serveur, nom du
  partage, utilisateur et mot de passe (SMB). **Tester le serveur** vérifie qu'il répond ; **Enregistrer et monter**
  le monte dans `/mnt/luciole/<nom>`, au démarrage aussi. Le mot de passe reste dans `/etc/luciole/partages`, lisible
  par root seulement.
- Dans un **conteneur LXC non privilégié** (Proxmox), le noyau refuse tout montage : montez le partage sur l'hôte
  Proxmox, passez-le au conteneur (`pct set 105 -mp0 /mnt/pve/nas,mp=/mnt/nas`), puis choisissez simplement
  `/mnt/nas/…` comme dossier. Pensez aux droits : l'utilisateur `luciole` du conteneur doit pouvoir y écrire.
  Dans un conteneur **privilégié**, cochez Options › Features › SMB/CIFS et NFS : Luciole monte alors lui-même.
- **Dossiers** : celui des téléchargements, celui des enregistrements (vide : le même), et ceux des **films gardés** et
  **séries gardées** (par exemple les dossiers Films et Séries de votre bibliothèque sur le NAS ; vide : `Films` et
  `Séries` du dossier des téléchargements). **Parcourir…** ouvre un petit explorateur ; **Nouveau dossier** en crée un.
  La case « Ma bibliothèque » y ajoute les dossiers Films et Séries : ce qui est téléchargé y apparaît tout seul.
- **Plage horaire** : par exemple de 1 h à 7 h. En dehors, les téléchargements attendent ; « Lancer maintenant » passe
  outre. Les enregistrements gardent toujours leur heure.
- **Format des enregistrements** : MKV (par défaut) ou TS.

Rangement : `Films/Titre/Titre.mkv`, `Séries/Série/Saison 01/Série - S01E02 - Titre.mkv`,
`Enregistrements/Chaîne/Émission - 2026-11-28 20h00.mkv`. Les fichiers en cours restent dans un dossier caché `.luciole`.

**Télécharger** (fiche d'un film ou d'une série, sur la TV et sur la page web) donne la taille avant de lancer :
le film, une saison ou toute la série, avec la place libre. Un abonnement ne permet souvent qu'une connexion à la
fois : le téléchargement **se met en pause** quand on regarde sur cet abonnement (téléviseur, page web ou
enregistrement), puis **reprend** où il en était. Le fournisseur met parfois une vingtaine de secondes à libérer la
connexion : Luciole patiente et réessaie tout seul.

**Regarder et garder** (fiche d'un film ou d'un épisode) : le serveur télécharge le film pendant que vous le regardez
depuis le serveur (une seule connexion ; un saut en avant fait chercher ce passage en premier). Pour une série, les
épisodes suivants s'enchaînent de la même façon, et le menu propose l'épisode qui suit le dernier vu ou gardé. À la
fin, une seule question : **Garder** (rangé dans Films gardés / Séries gardées, puis il quitte Téléchargements),
**Supprimer**, ou **Plus tard** : il attend dans « À trier » et s'efface au bout de 30 jours. Un titre déjà gardé se
relit sans être téléchargé une deuxième fois. Garder demande d'avoir choisi Films gardés / Séries gardées.

**Enregistrer** (guide de la TV, fiche d'un programme, ou le bouton Enregistrer du direct sur la page web) :
- **Enregistrer** : en direct sur le serveur, de 2 minutes avant à 5 minutes après. L'abonnement est occupé, mais la
  chaîne se regarde **depuis l'enregistrement en cours**, avec quelques secondes de retard (et depuis le début de
  l'émission, dans Enregistrés). Sur la TV, en regardant une chaîne : touche **rouge** pour l'enregistrer tout de
  suite (la TV passe aussitôt par l'enregistrement) ; un point rouge clignotant **REC** s'affiche, et la touche rouge
  **arrête** l'enregistrement. Sur une chaîne avec replay, le début d'une émission déjà commencée est récupéré depuis
  le replay et collé devant ;
- **Récupérer après la diffusion** (chaînes avec replay) : rien n'est bloqué pendant l'émission ; elle est récupérée
  depuis le replay une dizaine de minutes après la fin, comme un téléchargement. Interrompue, elle reprend à la minute
  près ;
- **Récupérer** une émission passée : depuis le replay (Replay sur la page web, replay ou fiche d'un programme
  passé sur la TV), tant que le fournisseur la garde.

À la fin, l'enregistrement est rangé en MKV, coupé juste avant la première image complète : VLC et les autres lecteurs
l'ouvrent proprement et on peut y avancer. Les émissions ont leur propre écran, **Enregistrés** sur la TV (sous TV) et
**Enregistrements** sur la page web : par chaîne et par date, avec reprise de la lecture, « vu » et
**Supprimer** (efface le fichier). Ce qui est programmé y figure aussi ; **Téléchargés** ne montre que les films et les séries.

### Téléviseur

*Configuration › Téléviseur.*

Le démarrage automatique, comme sur le téléviseur (Réglages › Démarrage automatique), avec en plus
**Lancer maintenant** pour essayer, et la liste des applications installées sur le téléviseur.

1. Donnez au téléviseur une **adresse fixe** dans votre modem.
2. Allumez-le, saisissez son adresse, cliquez sur **Demander l'autorisation** et acceptez la fenêtre sur l'écran.
3. Vérifiez que l'application est `LucioleApp.Luciole` (bouton **Choisir** dans la liste).
4. **Lancer maintenant** : Luciole doit s'ouvrir sur le téléviseur.
5. Cochez **Ouvrir Luciole quand le téléviseur s'allume**.

Le serveur interroge le téléviseur toutes les 3 secondes quand il est éteint, toutes les 15 quand il est allumé.
À l'allumage, il attend le **délai**, demande l'ouverture de Luciole, vérifie quatre secondes plus tard qu'il est bien à l'écran,
et recommence jusqu'au nombre d'**essais**. L'autorisation est gardée dans `/var/lib/luciole/tv-token.json`.

| Ce que dit la page | Ce qu'il faut faire |
| --- | --- |
| « Téléviseur : injoignable » alors qu'il est allumé | l'adresse est fausse, ou le téléviseur n'est pas sur le même réseau |
| « pas encore autorisé » | **Demander l'autorisation** et accepter la fenêtre sur l'écran |
| « Luciole n'est pas à l'écran » après le lancement | augmentez les **essais**, et le **délai** si le téléviseur est lent |
| rien au réveil, mais « Lancer maintenant » fonctionne | le téléviseur se coupe du réseau en veille : augmentez le délai |


## L'éditeur IPTV

*Configuration › Éditeur IPTV* s'ouvre dans sa propre page, avec un onglet par sujet.

![L'éditeur IPTV](../images/web-iptv-editor.png)

### Bouquets

Trois colonnes : à gauche **vos bouquets** et les **bouquets des fournisseurs**, au milieu le contenu de celui
choisi (ou tout le catalogue), à droite le bouquet en cours de montage. Un sélecteur Direct / Films / Séries passe
d'un type à l'autre. Sur la TV, vos bouquets passent avant ceux des fournisseurs, et un bouquet peut mélanger des
chaînes de plusieurs abonnements.

- **+** crée un bouquet ; glissez des lignes dessus, ou double-cliquez sur une ligne pour l'ajouter.
- Les lignes se rangent au glisser-déposer. Pour le direct, **Renuméroter** attribue les numéros dans cet ordre.
- **Chaque bouquet a sa propre numérotation** : la même chaîne peut être la 2 dans « Mes chaînes » et la 105 dans
  « Belgique ». Sur la TV, le numéro affiché et les touches 0–9 suivent le bouquet ouvert.
- **Depuis des catégories…** crée un bouquet qui suit une ou plusieurs catégories, de un ou de plusieurs
  fournisseurs : un **bouquet fusionné**.
- Les bouquets des fournisseurs se masquent un par un : un bouquet masqué n'apparaît plus sur la TV ni sur la page web.
- Supprimer un bouquet n'efface ni les chaînes, ni les films, ni les séries.

#### Bouquets fusionnés

Un bouquet fusionné suit ses catégories : **à chaque synchronisation**, il est refait à partir d'elles. Ce que le
fournisseur ajoute arrive, ce qu'il retire disparaît.

- **Sans doublon** (case cochée par défaut) : un même titre présent chez les deux fournisseurs, ou en plusieurs
  qualités, n'apparaît qu'une fois. Films et séries : même titre et même année (« Dune » 1984 et 2021 restent deux
  films). Chaînes : même nom une fois le pays et la qualité retirés (« FR | TF1 FHD » et « TF1 HD »).
- Un doublon est aussi reconnu quand un nom porte deux titres (« Wśród nocnej ciszy / Douce Nuit ») ou quand deux
  titres ont le même numéro TMDB (lu en arrière-plan dans la fiche du fournisseur), même si leurs noms diffèrent.
- **En cas de doublon, garder** : la meilleure qualité (FHD d'abord, puis 4K, HD, sans mention, SD), ou un
  fournisseur en priorité.
- **Versions** (films et séries) : toutes, françaises seulement (sans les VOST) ou VOST seulement, d'après le nom
  du titre chez le fournisseur. Deux bouquets suivant la même catégorie « Nouveautés » séparent ainsi le français
  et la VOST ; un doublon garde la version française.
- **Ordre** : les plus récents d'abord (films, séries), l'ordre du fournisseur, ou alphabétique. Glisser une ligne
  passe en « Mon ordre » : votre ordre est gardé, ce qui arrive se place en tête.
- Pour les chaînes, les doublons écartés deviennent les **sources de secours** de la chaîne gardée (la TV y passe
  toute seule si l'image coupe), sauf pour une chaîne dont vous avez déjà choisi les sources.
- **Vos retouches restent** : un titre retiré à la main ne revient pas (même s'il réapparaît chez l'autre
  fournisseur) ; un titre ajouté à la main reste. La fenêtre **Règle** liste les titres retirés, avec **Remettre**.
- **Ne plus suivre** (dans **Règle**) garde le contenu tel quel et arrête les mises à jour.
- Un bouquet dont le nom contient « Nouveautés » sert au carrousel des nouveautés (accueil TV et web,
  économiseur), avant les catégories « Nouveautés » des fournisseurs. Vous pouvez donc masquer ces dernières
  et ne garder que votre bouquet réuni.
- Comme tout bouquet personnel, il peut être choisi comme catégorie ouverte au démarrage sur la TV.

### Chaînes

Toutes les chaînes, avec une recherche et des filtres (modifiées, sans guide, avec secours, masquées, verrouillées).
La fiche d'une chaîne, à droite :

- **Nom et numéro** : vide, ils reviennent à ceux du fournisseur (le nom passe par les règles des noms) ;
- **Logo** : depuis le PC ou une adresse web, ou en déposant une image sur le logo. Tous les logos passent par la
  même préparation : le fond noir uni est retiré, le logo est rogné puis centré sur un carré transparent ;
- **Guide des programmes** : la chaîne associée dans les guides, choisie à la main au besoin ;
- **Sources de secours** : d'autres chaînes (autre abonnement, autre qualité) qui prennent le relais si celle-ci
  coupe. Luciole propose la même chaîne trouvée ailleurs ;
- **Sur la TV** : masquer la chaîne, ou la verrouiller par le code parental.

Plusieurs chaînes cochées se masquent, s'ajoutent à un bouquet ou se numérotent d'un coup.

**Ajouter une chaîne** ajoute un flux qui ne vient pas d'un abonnement : **un lien** (nom, adresse du flux
`http(s)://…`, logo et numéro facultatifs) ou **une liste M3U** (son adresse, ou son contenu collé). Ces chaînes vont
dans le bouquet **Mes liens**, puis se gèrent comme les autres. Le téléviseur lit le flux tel quel : il doit être en
clair (pas de DRM) et dans un format que la TV sait lire (HLS, MPEG-TS…).

### Guide TV

Le guide des fournisseurs est souvent pauvre. Ajoutez des **sources XMLTV** (`.xml` ou `.xml.gz`) : elles donnent
souvent un résumé et une image par programme. Luciole associe chaque chaîne par son nom ; **Associer** corrige à la
main celles qu'il n'a pas reconnues. Une chaîne sans guide externe garde celui de son fournisseur.

### Grabber

Le **grabber du guide** (le projet libre iptv-org/epg, installé par Luciole) va chercher lui-même, chaque nuit, les
programmes de vos chaînes sur les sites TV, avec résumés et grandes images.

1. Choisissez les **pays des chaînes** (une chaîne belge peut se trouver sur un site français).
2. **Tester les sites** essaie chaque site possible de chacune de vos chaînes sur une journée : programmes, résumés,
   images. Le meilleur site est ensuite choisi tout seul, avec un second site pour combler ce qui manque.
3. **Activer (chaque nuit)**, ou **Récupérer maintenant**.

Pour chaque chaîne de vos bouquets, la liste dit le site retenu ; « Aucun » laisse la chaîne aux autres sources du
guide. Une chaîne sans programme reprend la source suivante, puis le guide du fournisseur.

### Noms

Les fournisseurs préfixent souvent leurs titres (« FR », « BE » entre barres verticales) et ajoutent « HD » à la fin.
Des règles enlèvent tout ça, avec un aperçu avant / après. Elles s'appliquent aux chaînes, films, séries et noms de
bouquets. Un nom tapé à la main n'est jamais touché.

### Code parental

Un code de 4 à 8 chiffres, puis **Verrouiller** sur les bouquets concernés (ou sur une chaîne, dans sa fiche). Changer
un verrou ou le code demande le code actuel. Sur la TV, voir [docs/UTILISATION.md](../docs/UTILISATION.md).

Pour trier en masse les catégories des fournisseurs, des règles dans `/etc/luciole/config.toml`, section `[filtres]` :

```toml
[filtres]
direct_garder  = ["BE *", "FR *"]          # seulement les catégories qui commencent par BE ou FR
direct_masquer = ["*adult*", "*24/7*"]
films_masquer  = ["AR *", "TR *"]
```

`*` remplace n'importe quel texte ; majuscules et accents ne comptent pas. Un choix fait à la main passe avant.

## L'éditeur de la bibliothèque

*Configuration › Ma bibliothèque* s'ouvre dans sa propre page.

**Bibliothèque** : à gauche les collections (vos catégories : créer, renommer, supprimer), au milieu leurs titres, à
droite la **fiche** du titre choisi : titre, année, résumé, jaquette et fond (depuis TMDB, une adresse web ou le PC),
identification TMDB, et pour une série ses saisons et épisodes. **Ajouter des titres** cherche dans le catalogue ou
dans vos dossiers ; **Ranger dans…** et **Selon le genre** classent plusieurs titres d'un coup. Les corrections sont
rangées à part du catalogue : une synchronisation ne les écrase pas.

Un titre que le fournisseur retire de son catalogue disparaît de la Bibliothèque, et revient s'il le remet.

![L'éditeur de la bibliothèque](../images/web-library-editor.png)

### Médiathèque : vos dossiers de films et de séries

*Configuration › Ma bibliothèque, onglet Mes dossiers.*

Vos films et séries posés sur un NAS apparaissent à côté du catalogue des abonnements, dans Films et Séries.
Le serveur lit les dossiers, reconnaît les titres, va chercher fiche et jaquette, puis envoie le fichier au téléviseur.

**Monter le partage.** Sur Proxmox, le conteneur non privilégié ne monte pas lui-même un partage réseau :
on le monte sur l'hôte, puis on le passe au conteneur. **Sur l'hôte Proxmox** :

```bash
apt install -y cifs-utils
mkdir -p /mnt/medias
printf 'username=VOTRE_UTILISATEUR\npassword=VOTRE_MOT_DE_PASSE\n' > /root/.smb-nas
chmod 600 /root/.smb-nas
echo '//192.168.1.40/mon-partage /mnt/medias cifs credentials=/root/.smb-nas,ro,uid=100000,gid=100000,iocharset=utf8,vers=3.0,_netdev,nofail 0 0' >> /etc/fstab
mount -a
pct set 105 -mp0 /mnt/medias,mp=/mnt/medias,ro=1
pct reboot 105
```

Sur un Raspberry Pi ou un PC, la même ligne `/etc/fstab` suffit, avec `uid=` et `gid=` de l'utilisateur `luciole`
(`id luciole`), et sans l'étape `pct`.

**Déclarer les dossiers** dans l'onglet Mes dossiers, un par type (`/mnt/medias/Films` en « Films »,
`/mnt/medias/Séries` en « Séries »), puis **Analyser**.

**La clé TMDB, si besoin** (Configuration › Serveur, ou à la main). Une médiathèque déjà rangée par tinyMediaManager, Jellyfin ou Kodi n'a besoin de rien :
Luciole lit l'identifiant `{tmdb-170}` dans le nom du dossier (ou `{tmdbid-170}`, `[tmdbid-170]`, `{id - 170}`), les `.nfo` et les images déjà présentes.
Une clé TMDB (gratuite, sur themoviedb.org, *Paramètres > API*, clé **v3**) sert aux fichiers non balisés,
aux jaquettes de l'éditeur, et à deviner la catégorie de la Bibliothèque :

```toml
[medias]
tmdb_key = "votre_cle"
```

**Nommer ses fichiers.** Ce qui marche bien :

```
Films/Dune (2021)/Dune (2021).mkv
Films/Le.Grand.Bain.2018.FRENCH.1080p.mkv
Séries/Le Bureau des légendes (2015)/Saison 1/Le.Bureau.des.legendes.S01E01.mkv
Séries/Baraki/Baraki.1x01.mkv
Films/28 Jours plus tard (2002) {tmdb-170}/28 Jours plus tard (2002) {tmdb-170}.mkv
```

**Plusieurs versions d'un film.** Un film en 4K, 1080p et 720p n'a qu'une fiche. Les fichiers sont regroupés
par identifiant TMDB (`{tmdb-…}` ou trouvé par le serveur), ou par même titre et même année dans le même dossier,
à la manière de Jellyfin : `Dune (2021).mkv`, `Dune (2021) - 4K.mkv`, `Dune (2021) - Director's Cut.mkv`.
Le téléviseur démarre la meilleure version qu'il sait lire (dans la limite choisie dans ses réglages) ;
la fiche permet d'en choisir une autre. Dans la liste des films de l'onglet Mes dossiers, chaque version l'indique,
avec **Démarrer celle-ci** pour la fixer. Deux fichiers regroupés à tort se séparent avec **Corriger la fiche**.

Chaque version porte sa définition, son codec, sa durée et le nom de son **édition**, lu dans le nom du fichier :
`{edition-The Remus Cut}` (Plex, Jellyfin), `Film (2024) - Director's Cut`, ou ce qui est entre parenthèses ou crochets
quand ce n'est ni l'année ni une mention technique : `Alien - Romulus (The Remus Cut) (2024).mkv`,
`Matrix [Version 35 MM] (1999).mkv`. Si le nom ne convient pas, **Nommer la version** le remplace.

**Bonus, bandes-annonces, images.** L'arborescence de Kodi, Plex et Jellyfin est comprise :

```
Films/Drive (2011) {tmdb-64690}/
    Drive (2011) {tmdb-64690}.mkv
    Drive (2011) {tmdb-64690}.nfo
    Drive (2011) {tmdb-64690}-poster.jpg        affiche
    Drive (2011) {tmdb-64690}-fanart.jpg        fond
    Drive (2011) {tmdb-64690}-clearlogo.png     logo du titre sur la fiche
    Drive (2011) {tmdb-64690}-trailer.mp4       bande-annonce, lue à la place de YouTube
    Deleted Scenes/…  Interviews/…  Featurettes/…  Behind The Scenes/…  Extras/…  Trailers/…
```

Les bonus (sous-dossiers ci-dessus, ou fichiers terminés par `-trailer`, `-featurette`, `-interview`, `-deleted`,
`-behindthescenes`, `-scene`, `-short`, `-sample`, `-extra`…) ne deviennent jamais des films : ils sont rattachés
au film ou à la série du dossier, derrière un bouton **Bonus** de la fiche. Un dossier de bonus n'est reconnu
qu'à l'intérieur du dossier d'un film ou d'une série : un dossier `Shorts` à la racine des Films reste un dossier de films.

**Ce que le téléviseur sait lire.** Rien n'est transcodé : MKV ou MP4 en H.264, H.265, MPEG-2, MPEG-4, VP9 ou AV1,
son AAC, AC3, EAC3, MP3, Opus ou FLAC. Le DTS ne passe pas. Avec `ffmpeg` installé sur le serveur
(`apt install ffmpeg`), l'analyse marque « illisible » les fichiers qui poseront problème, dans la vue **À vérifier**.

**Conversion du son.** Le son DTS ou Dolby TrueHD ne passe pas sur le téléviseur. Si vous l'y autorisez,
Luciole le convertit en **AC3** (5.1 au plus, 640 kb/s), que le téléviseur lit et transmet à la barre de son.
L'image, les sous-titres, les chapitres et les autres pistes son sont recopiés tels quels : c'est rapide
(quelques minutes par film, surtout le temps de relire et réécrire le fichier) et sans perte d'image.
**La vidéo n'est jamais réencodée par Luciole** : un fichier dont l'image ne passe pas se convertit en dehors,
avec HandBrake par exemple.

Par défaut, Luciole ne fait que **lire** vos dossiers. Pour autoriser l'écriture :

1. Le script d'installation pose la question à la première installation. Pour changer d'avis ensuite :
   `LUCIOLE_ECRITURE=oui sh install.sh` (ou `non`). Il installe aussi `ffmpeg`.
   On peut aussi écrire `ecriture = true` dans la section `[medias]` de `/etc/luciole/config.toml`,
   installer `ffmpeg` et redémarrer Luciole.
2. Le partage doit être monté **en écriture pour l'utilisateur `luciole`**. Sur Proxmox, cherchez son numéro
   dans le conteneur (`pct exec 105 -- id -u luciole`, par exemple `999`), ajoutez 100000 (`100999`),
   et sur l'hôte montez le partage avec ce numéro, sans `ro`, puis passez-le au conteneur sans `ro=1` :

   ```bash
   # dans /etc/fstab de l'hôte, à la place de la ligne en lecture seule
   //192.168.1.40/mon-partage /mnt/medias cifs credentials=/root/.smb-nas,uid=100999,gid=100999,file_mode=0664,dir_mode=0775,iocharset=utf8,vers=3.0,_netdev,nofail 0 0
   umount /mnt/medias && mount -a
   pct set 105 -mp0 /mnt/medias,mp=/mnt/medias
   pct reboot 105
   ```

   Le compte du NAS indiqué dans `/root/.smb-nas` doit lui aussi avoir le droit d'écrire sur le partage.

Ensuite, dans l'onglet Mes dossiers : un bouton **Convertir le son** sur chaque fichier concerné de la vue
**À vérifier**, et **Convertir le son de ce dossier** sous la liste des dossiers. Les fichiers passent l'un après
l'autre, l'avancement s'affiche, et la page peut être fermée. Chaque fichier converti est vérifié (même durée,
mêmes pistes, plus de son illisible) avant de remplacer l'original, sous le même nom : la fiche, la reprise
et la Bibliothèque ne bougent pas. L'original est **supprimé** ; cochez **Garder l'original** pour le ranger
plutôt dans le dossier caché `.luciole-originaux` du dossier, que vous viderez vous-même.
Un dossier marqué « lecture seule pour Luciole » n'est pas monté en écriture. Pour le vérifier, sur l'hôte :
`pct exec 105 -- su -s /bin/sh luciole -c 'touch /mnt/medias/.t && rm /mnt/medias/.t && echo OK'`.
Si c'est « OK » mais que la page dit encore « lecture seule », relancez `sh install.sh` : avec l'écriture
autorisée, il desserre aussi le verrou du service (`/etc/systemd/system/luciole.service.d/ecriture.conf`).


L'analyse est relancée à chaque synchronisation et ne relit que les fichiers nouveaux ou modifiés.
Si le NAS est éteint, Luciole le remarque et ne retire rien.

## Replay

Les chaînes dont le fournisseur garde les émissions passées sont marquées « Replay ». Si un replay ne démarre pas :

1. essayez `replay_format = "php"` dans le bloc de l'abonnement ;
2. si l'émission démarre avec une heure de décalage, réglez `replay_timezone` (par exemple `"Europe/Paris"` ou `"UTC"`).

Ces deux réglages sont aussi dans Configuration › Serveur (réglages avancés de l'abonnement).

## Où sont les données

- `/etc/luciole/config.toml` : la configuration, avec les identifiants des abonnements ;
- `/var/lib/luciole/luciole.db` : catalogue, guide, historique, Bibliothèque, listes et réglages ;
- `/var/lib/luciole/img/` : le cache des images. Une image qui n'a pas servi depuis 30 jours y est effacée à la synchronisation ; le dossier peut aussi être supprimé, il se reconstruit ;
- `/var/lib/luciole/art/` : les jaquettes, fonds et logos que vous avez choisis. **Celui-là ne se reconstruit pas** ;
- vos fichiers vidéo ne sont ni copiés ni modifiés : le serveur les lit sur place. Seules la conversion du son
  (si vous l'autorisez) et le gestionnaire de fichiers y écrivent.

Sur Proxmox, la sauvegarde du conteneur suffit. Ailleurs, sauvegardez `/etc/luciole` et `/var/lib/luciole`.

## Bon à savoir

- Si un abonnement ne répond pas, son ancien catalogue est conservé et les autres sont mis à jour normalement.
- Si certaines chaînes coupent, essayez le format du direct M3U8 (Configuration › Serveur, ou `live_format = "m3u8"`).
- Ne publiez pas le port 8765 sur Internet dans votre modem. Pour une protection en plus, mettez un mot de passe
  dans `token` (section `[server]`) : l'appli le demande au premier lancement, et la page web s'ouvre alors
  avec `?token=…` au bout de l'adresse.

## API

Pour les applis Luciole, et pour qui voudrait s'en servir ailleurs. Tout est en JSON.

| Méthode | Adresse | Rôle |
|---|---|---|
| GET | `/api/status` | état, dernières synchronisations, compteurs, version, abonnements (nom, lettre, couleur) |
| POST | `/api/sync` | lance une synchronisation ; `{src}` pour un seul abonnement |
| GET | `/api/providers` | abonnements : état, expiration, connexions, pastille |
| POST | `/api/providers/set` | `{src, letter, color}` (vide = automatique) |
| GET | `/api/home` | accueil : reprendre, chaînes favorites, ajouts récents |
| GET | `/api/categories?kind=live\|vod\|series&all=1&src=` | catégories visibles (ou toutes), éventuellement d'un seul abonnement |
| GET | `/api/live?cat=all\|fav\|replay\|<id>&src=` | chaînes avec programme en cours et suivant |
| GET | `/api/guide?cat=&src=&start=&hours=&offset=&limit=` | grille du guide |
| GET | `/api/channel?id=` | page d'une chaîne |
| GET | `/api/epg?id=&hours=&back=` | guide d'une chaîne |
| GET | `/api/vod`, `/api/series` | films, séries (`cat`, `sort`, `offset`, `limit`) |
| GET | `/api/movie?id=`, `/api/series/detail?id=` | fiches, avec `library` |
| GET | `/api/search?q=` | recherche sans accents |
| GET | `/api/play?kind=live\|movie\|episode\|replay&id=` | adresse de lecture et position de reprise |
| POST | `/api/progress` | `{kind, id, position, duration, series_id}` |
| GET / DELETE | `/api/history` | historique |
| GET / POST / DELETE | `/api/watchlist` | à regarder plus tard |
| POST | `/api/favchannels` | `{id, on}` |
| GET | `/api/library?cat=&kind=&sort=` | Bibliothèque : catégories et titres |
| POST | `/api/library/add` | `{kind, id, lang}` : catégorie devinée d'après le genre ; `{cat}` pour la fixer |
| POST | `/api/library/move`, `/api/library/remove` | changer de catégorie, retirer |
| POST | `/api/movie/version` | `{id, file}` : la version qui démarre (`file = 0` : automatique) |
| POST | `/api/library/add_many`, `/api/library/remove_many` | `{kind, ids, cat}` : plusieurs titres d'un coup (20 par appel conseillé) |
| GET | `/api/medias/titles?kind=&root=&q=&state=` | films ou séries des dossiers, avec leur catégorie de Bibliothèque |
| GET / POST | `/api/medias/convert` | état de la file ; `{ids}` ou `{root}` : convertir le son (si `ecriture = true`) |
| POST | `/api/medias/convert/cancel`, `/forget`, `/keep` | arrêter, effacer la liste, `{keep}` garder les originaux |
| POST / DELETE | `/api/library/cats…` | créer, renommer, déplacer, supprimer une catégorie |
| GET / POST | `/api/tv`, `/api/tv/set`, `/api/tv/pair`, `/api/tv/test` | démarrage automatique |
| GET | `/img?u=&w=&m=logo` | image redimensionnée ; `m=logo` : logo préparé (fond retiré, carré transparent) |
| GET / POST | `/api/recordings…`, `/api/downloads…` | enregistrements et téléchargements |
| GET | `/api/backup/export` ; POST `/api/backup/restore` | sauvegarde et restauration des réglages |
| GET / POST | `/api/grabber…` | grabber du guide : état, réglages, association, lancement |

Les identifiants des chaînes, films, séries et épisodes sont propres à Luciole :
`numéro de l'abonnement × 10 000 000 000 + identifiant du fournisseur`. Les catégories s'écrivent `abonnement:identifiant`.


### Commande à distance des appareils

L'appli TV, la page web et l'appli pour ordinateur se signalent au serveur et disent ce qu'elles lisent.
Un autre outil de la maison (domotique, script…) peut s'en servir.

| Méthode | Adresse | Rôle |
|---|---|---|
| GET | `/api/remote/devices` | appareils connus, en ligne ou non, et ce qu'ils lisent (chaîne, programme, affiche) |
| POST | `/api/remote/send` | `{dev, cmd}` : `play` (avec `kind` live, movie ou episode, `id`, `series`, et `debut: true` pour partir du début), `next`, `prev`, `pause`, `resume`, `stop` |
| POST | `/api/remote/forget` | `{dev}` : oublier un appareil |

Un ordre `play` envoyé à un téléviseur éteint ou sur une autre appli ouvre d'abord Luciole, si le démarrage
automatique est réglé. Avec un mot de passe d'accès (`token`), chaque appel porte l'en-tête `X-Luciole-Token`.

## Gestionnaire de fichiers

La page `http://<adresse du serveur>:8765/fichiers` (ou `/files`) n'a pas de lien dans le menu. Elle donne accès aux
dossiers de Luciole et aux partages montés (parcourir, télécharger, renommer, déplacer, supprimer, envoyer, renommer en
groupe, écrire les infos TMDB à côté d'un film ou d'une série), et au dossier de travail du serveur en lecture seule.
La base de données, la configuration et les identifiants n'y apparaissent jamais. Un code de 4 à 8 chiffres est
choisi à la première visite.

## Tester les chaînes d'un bouquet

Sur la machine du serveur, de préférence quand personne ne regarde :

```sh
luciole-tester-chaines                # liste vos bouquets
luciole-tester-chaines "MA TV"        # teste chaque chaîne sur sa source principale et ses secours
luciole-tester-chaines "MA TV" --chaine RTL
```

Pour chaque source : réponse, vidéo (H.264/HEVC, définition), pistes son et pistes **muettes**
(la TV fige l'image quand la première piste son est muette). Le rapport conseille la meilleure source
principale ; les changements se font ensuite dans l'éditeur. Aucune adresse ni identifiant n'est affiché.
