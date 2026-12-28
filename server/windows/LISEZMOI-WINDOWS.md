# Luciole sur un PC Windows

*[English version](README-WINDOWS.md)*

Le serveur Luciole tourne aussi sur un PC Windows 10 ou 11. On peut s'en servir **sur le PC seul**, sans téléviseur : tout se fait dans le navigateur (direct, guide, films, séries, enregistrements, bibliothèque). Une TV Samsung ou un téléphone de la maison peuvent s'y brancher aussi.

## Installer

1. Décompressez `luciole-server-…-windows.zip` dans un dossier, par exemple `Téléchargements\luciole-server`
   (clic droit › Extraire tout…).
2. Double-cliquez sur **`installer-windows.cmd`**, puis acceptez la demande d'administrateur.

Le script parle français sur un Windows en français, anglais sinon. Il :

- installe Python 3.12, ffmpeg et Node.js s'ils manquent (avec `winget`, présent sur Windows 10 et 11 à jour) ;
- copie le programme dans `C:\ProgramData\Luciole\app` ;
- crée `C:\ProgramData\Luciole\config.toml`. Ce fichier contient vos identifiants et n'est lisible que par les administrateurs et par votre compte ;
- fait démarrer Luciole à l'ouverture de votre session, sans fenêtre ;
- ouvre le port 8765 dans le pare-feu, pour les réseaux privés seulement ;
- pose une icône **Luciole** sur le bureau et dans le menu Démarrer. Elle ouvre Luciole dans sa propre fenêtre, comme une application, sans barre d'adresse ni onglets (Edge, ou Chrome, en « mode application »). On peut l'épingler à la barre des tâches. Dans un navigateur ordinaire, l'adresse est `http://localhost:8765` ;
- lance le serveur et ouvre la page.

Ajoutez ensuite votre abonnement dans la page qui s'ouvre : **Configuration**.

## Mettre à jour

Décompressez la nouvelle version et relancez `installer-windows.cmd`. Vos réglages et votre base sont gardés.

## Démarrer avec le PC, sans ouvrir de session

Par défaut, Luciole démarre quand **vous** ouvrez votre session. Il voit alors vos lecteurs réseau (par exemple `Z:` ou `\\nas\Videos`).

Pour qu'il démarre dès l'allumage du PC, lancez dans un terminal administrateur :

```
powershell -ExecutionPolicy Bypass -File windows\install.ps1 -AuDemarrage
```

Il tourne alors sous le compte SYSTEM. Les dossiers de films sur un NAS doivent dans ce cas être indiqués par leur chemin réseau (`\\nas\Videos`), et le NAS doit accepter l'ordinateur.

## Films et séries sur un NAS

Sous Windows, Luciole ne monte pas lui-même les partages réseau (la rubrique « Partages » de la page web sert au serveur Linux). Ouvrez le partage une fois dans l'Explorateur, en cochant « mémoriser mes identifiants ». Indiquez ensuite son chemin comme dossier de la médiathèque :

- soit un lecteur réseau : `Z:\Films`
- soit le chemin réseau complet : `\\nas\Videos\Films`

## Bon à savoir

- **Veille :** utilisé sur le PC seul, Luciole s'arrête et repart avec la session. Pour une TV ou un téléphone de la maison, ou pour un enregistrement programmé, le PC doit rester allumé et ne pas se mettre en veille. Réglage : Paramètres › Système › Alimentation.
- **Réseau public :** sans importance sur le PC seul. Pour une TV ou un téléphone de la maison : si la connexion est réglée en « public », ils ne voient pas le serveur. Passez-la en « privé » : Paramètres › Réseau et Internet › votre connexion › Type de profil réseau.
- **Journal :** `C:\ProgramData\Luciole\luciole.log`
- **Arrêter ou relancer :** Planificateur de tâches › tâche « Luciole ».

## Désinstaller

Paramètres › Applications › Applications installées › **Luciole** › Désinstaller. Vos réglages sont gardés.

Ou, depuis le dossier décompressé :

- `desinstaller-windows.cmd` retire le programme, la tâche et la règle du pare-feu, et garde vos réglages.
- `desinstaller-windows.cmd tout` (ou `all`) efface aussi vos réglages et la base.
