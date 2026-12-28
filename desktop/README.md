# Luciole for computers

*[Version française](LISEZMOI.md)*

A player for your Luciole server, on Linux (Windows later): live TV, guide, movies, series, recordings, Library.
Playback goes through **mpv** (every format, hardware decoding); the configuration stays in the server's web page.
Its interface is in French for now; English comes in a next version.

## Arch Linux

```sh
tar xzf luciole-desktop-0.4.0-arch.tar.gz
cd luciole-desktop-0.4.0-arch
makepkg -si          # also installs pyside6 and mpv if needed
```

Then start **Luciole** from the GNOME apps (or `luciole` in a terminal).

Try it without installing: `sudo pacman -S --needed pyside6 mpv`, then in the source folder:
`python -m luciole_desktop`.

The package is built from the repository with `sh outils/paquet-desktop.sh`.

## Keys

- Menus: ↑ ↓ to choose, → or Enter to enter the page, Esc to go back to the left menu
- Enter: watch · F or F11: full screen · Esc: back
- Live TV: ↑ ↓ (or the mouse wheel) previous / next channel, digits: channel number, R: record the current programme
- Movies and series: ← → 10 s, ↑ ↓ 1 min, N: next episode
- O, T, the Menu key or right-click: Sound and subtitles menu (choice remembered: per channel in live TV, per language elsewhere)
- Space: pause · A: next sound track · S: subtitles · M: mute · + / -: volume · I: technical info
- Guide: arrows from programme to programme, Enter: sheet (watch, record, catch-up), Shift+wheel: move in time
- Recordings: Enter to watch, Menu or right-click: more choices, Del: delete
