# Luciole pour ordinateur

*[English version](README.md)*

Lecteur de votre serveur Luciole pour Linux (Windows ensuite) : direct, guide, films, séries,
enregistrements. La lecture passe par **mpv** (tous les formats, décodage matériel) ; la configuration
reste dans la page web du serveur.

## Arch Linux

```sh
tar xzf luciole-desktop-0.4.0-arch.tar.gz
cd luciole-desktop-0.4.0-arch
makepkg -si          # installe aussi pyside6 et mpv si besoin
```

Puis lancez **Luciole** depuis les applications GNOME (ou `luciole` dans un terminal).

Essai sans installer : `sudo pacman -S --needed pyside6 mpv`, puis dans le dossier des sources :
`python -m luciole_desktop`.

Le paquet se fabrique depuis le dépôt avec `sh outils/paquet-desktop.sh`.

## Touches

- Menus : ↑ ↓ pour choisir, → ou Entrée pour entrer dans la page, Échap pour revenir au menu de gauche
- Entrée : regarder · F ou F11 : plein écran · Échap : revenir
- Direct : ↑ ↓ (ou molette) chaîne précédente / suivante, chiffres : numéro de chaîne, R : enregistrer le programme en cours
- Films et séries : ← → 10 s, ↑ ↓ 1 min, N : épisode suivant
- O, T, touche Menu ou clic droit : menu Son et sous-titres (choix retenu : par chaîne en direct, par langue ailleurs)
- Espace : pause · A : piste son suivante · S : sous-titres · M : muet · + / - : volume · I : infos techniques
- Guide : flèches de programme en programme, Entrée : fiche (regarder, enregistrer, replay), Maj+molette : avancer dans le temps
- Enregistrements : Entrée regarder, Menu ou clic droit : plus de choix, Suppr : supprimer
