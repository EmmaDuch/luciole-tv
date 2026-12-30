# Changelog

*[Version française](CHANGELOG.fr.md)*

## 1.2.0

Luciole arrives on **Android TV**, and the phone app grows up. The server, the Samsung TV app and their settings
carry over from 1.1.0.

### Android TV (new)

- `Luciole-androidtv.apk`: the TV app for Android TV and Google TV (TV boxes, sticks and TVs). It is the Samsung TV
  app itself, with the same screens and settings, played by Android's own video player. It works with the server or
  without one, as a simple player.
- Made for Android remotes, which often have no colour or channel keys: Up and Down change channel in full-screen
  live TV, the menu key acts as Info, a long press on OK works as on Samsung TVs, and typing opens an Android text
  box with the on-screen keyboard.
- Installed with Downloader on the TV: type `luciole-tv.com/atv`. See [android/README.md](android/README.md).

### Phone app

- In **English and French**, following the phone's language.
- New **Library** tab, and an "Add to Library" button on movie and series pages. Search moves to the top of the screen.
- Durations and time left are right ("1 h 41", "1 h 21 left"): they were seconds shown as minutes.
- **Subtitles**: the player shows its subtitle button when the video has subtitles.
- **Away from home**: when the phone changes network (Wi-Fi to 4G and VPN), the app finds the server again by
  itself. A new guide explains WireGuard, including a router behind the provider's box:
  [docs/AWAY.md](docs/AWAY.md).
- A tab no longer reopens Settings or Search left open on it.

### Releases

- Two APKs with each release, `Luciole-androidtv.apk` and `Luciole-phone.apk`, also under a fixed name so that
  the "latest" link never changes.

## 1.1.0

Version 1.1.0 gathers more than a hundred development builds. Luciole gets a new look, inspired by IPTVnator,
a much richer web page and a Windows server. The server, the TV app and their settings carry over from 1.0:
install the new server over the old one and the new app over the old one.

### TV app

- **New interface**: a fixed side menu (Home, TV, Movies, Series, Favourites, History, Library, Search, Settings),
  focus in the theme colour, the current channel and the time at the bottom of the menu.
- **Home**: a wide banner with the new movies and series of your subscriptions (summary, Watch, Details), then
  rows for recent channels, resume watching, movies, series and favourite channels.
- **Live TV**: categories on the left, the channel list with the current programme and its progress, and a large
  preview on the right. A full-screen **grid guide** (now, earlier, later, day by day).
- **Player**: floating channel list and floating guide over the picture (adjustable transparency), quick menu,
  **Record** button, programme sheets with a short summary and the full one in large type, a "next episode" screen,
  cleaner subtitles (no more `{\an8}` codes, top-aligned subtitles shown at the top).
- **Without a server**: the app can also read your Xtream subscriptions or M3U playlists by itself, as a simple player
  (live TV, provider guide, movies and series, favourites, resume, backup sources). Recordings, downloads and the
  Library need the server.
- **Add a subscription from your phone**: the TV shows a QR code, you type the address and credentials on the phone.
- **Screensaver**, and a subscription gauge in the theme colour that turns orange 30 days before the end and red 7 days before.
- Sorting for movies, series and the Library; actors and video quality on the sheets; the programme picture while zapping.
- The language follows the TV: French if the TV is in French, English otherwise (it can still be changed in Settings).

### Web page

- **Redesigned**: an icon bar to watch (Dashboard, Live TV, Favourite channels, TV guide, Catch-up, Recordings,
  Movies, Series, Library, Downloads), a top bar with search (Ctrl+K), theme and language. Everything else is under the cog, in **Configuration**.
- **Dashboard**: a carousel of the new titles and the last channel watched in large (programme, summary, progress).
- **Watch in the browser**: live TV, replay, movies and series, with three players to choose from (HTML5, Video.js,
  ArtPlayer), a direct relay for a fast start and ffmpeg as a fallback (AC3 sound, .mkv…), audio language and
  subtitles, seeking, resume from one device to another.
- **Grid guide**, Movies and Series by category, Library by category, title sheets with Watch, Resume and From the start.
- **Configuration without a terminal**: subscriptions (Xtream or M3U playlist, typed on your phone with a QR code),
  network, TMDB, synchronisation, an optional administration password, and **backup and restore** of all settings.
- **Editors**: your bouquets by drag and drop, **merged bouquets** across several providers, channels hidden one by one,
  backup sources for a channel, name rules (cleaning, separating original-language versions), posters and
  backdrops from TMDB, a parental code.
- **Recordings and downloads**: record a programme or a time slot, watch while recording, "Watch and keep" for
  series; network shares.
- **File manager** (`/fichiers`): browse your media folders, read text files, write TMDB information (.nfo and
  images) next to a movie or a series.
- **Built-in guide grabber** (iptv-org/epg): the channels' country, test and ranking of the guide sites, choice per channel.
- Logos tinted in the theme colour (per device), four more colour themes, and the `luciole-tester-chaines` tool,
  which tests every channel of a bouquet on all its sources.
- The language follows the browser: French if the browser is in French, English otherwise. The whole page is now
  translated into English, the file manager and the phone page for adding a subscription included.

### Server

- **Windows version**: a zip with `installer-windows.cmd`, which installs Python and ffmpeg itself.
- **Device remote control** (`/api/remote/…`): the TV app, the web page and the desktop app report what they
  are playing, and another tool (home automation…) can send them a channel, a movie or an episode, and play,
  pause, next, previous or stop. A play order can ask to start from the beginning.
- The provider is spared: fewer requests, one connection per subscription, sessions closed properly.

### Desktop app (Linux)

- **New**: Luciole for computers (Qt + mpv): live TV and guide, movies and series, recordings, Library, audio track
  and subtitle choice. An Arch Linux package is built with `outils/paquet-desktop.sh`.

### Android phone app (preview)

- `Luciole-1.1.0.apk` is an **early preview** of Luciole for Android phones (Kotlin, Media3): home, live TV, movies,
  series, search, picture-in-picture and resume. It is built automatically from the repository with each release.
- It **needs the Luciole server**, is **in French only** for now, and has not received the new 1.1.0 interface yet.
  It is not made for Android TV: an Android TV version of the TV app is planned next.

## 1.0.1 — 21 November 2026

- Player: a title or an information line that is too long scrolls slowly instead of being cut.
- Sheets: director and cast on series too; TMDB fills in when the provider gives no names.
- Live: the channel number on the left of the player bar and its logo in large on the right.
- A **title logo** on movie and series sheets (chosen by hand, the `clearlogo.png` next to the file, or TMDB's).
- **Trailer by hand**: a YouTube link on the sheet (web page) replaces the provider's or TMDB's.
- Live: after a cut, the channel restarts at once, and a frozen picture is detected sooner.
- Live: the channel list shows up-to-date programmes as soon as it opens and closes after 10 seconds without a
  key press; the mosaic closes after 30 seconds.
- Media library: versions of a movie are better told apart (edition name, duration of each version, **Name the version**).
- Home: the large banner only shows the new titles of the subscriptions (four movies and four series).
- **Add a channel by hand** from the web page: a stream link or an M3U playlist, in the "My links" bouquet.
- Series player: the picture next to the title is the episode's.
- The image cache empties itself (images not shown for 30 days), except images chosen by hand.
- **Parental code**: lock bouquets from the web page; their titles appear nowhere and do not play without the code.
- **Audio language and subtitles chosen in advance**, separately for live TV, movies and series.
- **Picture format** in the player: whole with black bars, full screen, or from the video.
- **Live buffer** adjustable (3, 8, 15 or 30 seconds) and **subtitle size** adjustable.
- Home: the background is a real HD movie backdrop.
- **Change bouquet during live TV** without leaving playback.
- Subscriptions: the last error shows its date and time.

## 1.0 — Luciole

First public version.

- **Several IPTV subscriptions** in one installation; live TV mixes every channel in one list, with a source badge
  and a filter per subscription.
- **Subscription status**: status, expiry date, days left, connections used out of allowed.
- **Library**: your own selection of movies and series, in categories you create, pre-filled from the TMDB genre.
- **Mosaic** in live TV (right key): every channel as a thumbnail, the channel being watched carries on in a frame.
- **Automatic start set from the TV**; two dark themes (Luciole green and Amber); **French and English**.
- **Logos** prepared by the server; a home web page and the `http://luciole.local:8765` address (Avahi).
- **Media library**: your own movies and series next to the catalogue, several versions of a movie, Kodi / Plex /
  Jellyfin folder layouts (trailers and extras recognised), sound conversion (DTS, TrueHD → AC3).
- **Live TV as thumbnails**, numbering per bouquet, Library sorting, summary during playback.
