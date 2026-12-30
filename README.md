# Luciole

![Luciole: small light, big screen](images/presentation-en.png)

Website: **[luciole-tv.com](https://luciole-tv.com)**

**Luciole** brings the live TV, movies and series of your IPTV subscriptions to your TV, your browser and your
computer, with an interface made for the remote control. A small server at home does the heavy lifting: catalogue,
programme guide, pictures, recordings. The screens only display and play.

*[Version française](LISEZMOI.md)*

## What you get

| | Where | Status |
|---|---|---|
| **TV app** | Samsung TVs (Tizen), in the Apps2Samsung catalogue | available |
| **TV app for Android TV** | Android TV and Google TV boxes, sticks and TVs | available |
| **Phone app** | Android phones and tablets, at home or away through a VPN | available |
| **Web page** | any browser at home: watch, organise, configure | available |
| **Server** | Debian (Proxmox container, Raspberry Pi, PC) or Windows 10/11 | available |
| **Desktop app** | Linux (Qt + mpv) | available |
| LG TVs (webOS), desktop app for Windows | | coming |

The TV app also works **without a server**, as a simple player that reads your subscriptions by itself. The server
adds recordings, downloads, the Library, the full guide and the web page.

## Features

**On the TV**

- A side menu, a home screen with the new movies and series of your subscriptions, then your recent channels,
  what to resume, movies, series and favourite channels.
- **Live TV** with categories, the channel list with what's on and a large preview; a full-screen **grid guide**;
  the **mosaic** of every channel on the Right key.
- A player with a floating channel list and guide over the picture, catch-up and "from the start", audio and
  subtitle tracks, picture format, and a **Record** button.
- **Several subscriptions at once** (Xtream Codes or M3U playlists), mixed in one channel list, with a badge for
  each one. Add a subscription **from your phone** by scanning a QR code.
- The **Library**: your own selection of movies and series, in your own categories.
- **Your own media**: movies and series from a NAS, next to the catalogue, with posters and details (Kodi, Plex and
  Jellyfin folder layouts understood).
- Resume, history, favourites, parental code, screen saver, six colour themes, English and French.
- **Automatic start**: when the TV turns on, Luciole opens instead of the Samsung home.

**In the browser**

- Watch live TV, catch-up, movies and series in the browser, with the grid guide and a dashboard.
- **Configuration without a terminal**: subscriptions, network, TMDB, storage, backup and restore.
- **Editors** for your bouquets (drag and drop, merged bouquets across providers, backup sources for a channel),
  channel names, logos, posters, guide matching and parental locks.
- **Recordings and downloads** to the server or a network share, "Watch and keep" for series.
- A built-in **guide grabber** that fetches programme summaries and pictures from TV websites.

![Home screen on the TV](images/tv-home.png)

![Live TV with the preview](images/tv-live.png)

![The grid guide](images/tv-guide.png)

![The dashboard in the browser](images/web-dashboard.png)

## Getting started

1. **Install the server**, on a Linux machine that stays on ([server/README.md](server/README.md)), or on a
   Windows PC ([server/windows/README-WINDOWS.md](server/windows/README-WINDOWS.md)).
2. **Install the TV app**: with Apps2Samsung on a Samsung TV ([tv/README.md](tv/README.md)), or from its APK on
   Android TV ([android/README.md](android/README.md)). The phone app is there too.
3. **Add your subscription**: from the web page, or from your phone with the QR code shown on the TV.
4. Every screen and every key of the remote: [docs/USAGE.md](docs/USAGE.md). Away from home:
   [docs/AWAY.md](docs/AWAY.md).

The files are on the [Releases](https://github.com/EmmaDuch/luciole-tv/releases) page:
`luciole-server-1.2.0.tar.gz` (Linux server), `luciole-server-1.2.0-windows.zip` (Windows server),
`Luciole.wgt` (Samsung TV app), `Luciole-androidtv.apk` (Android TV app), `Luciole-phone.apk` (phone app) and
`luciole-desktop-0.4.0-arch.tar.gz` (Linux desktop app, Arch Linux package).

What you need:

- an IPTV subscription in the **Xtream Codes** format (address, username, password) or an **M3U playlist**;
- a **Samsung TV running Tizen** in developer mode, or an **Android TV / Google TV** box or TV;
- for the server: a machine on your home network, **Debian 12 or 13** (or Raspberry Pi OS 64-bit), or
  **Windows 10 or 11**.

## Privacy and security

- Your subscription credentials stay in the server's configuration file. The web page never shows them, and
  backups never contain them.
- The server is made for your home network. Do not open its port (8765) to the Internet on your router: away
  from home, go through a VPN ([docs/AWAY.md](docs/AWAY.md)).
- An optional administration password protects the configuration, and an optional access password (`token`)
  protects the whole server if other people use your network.

## More

- [CHANGELOG.md](CHANGELOG.md): what's new in each version.
- [desktop/README.md](desktop/README.md): the desktop app for Linux.
- [android/README.md](android/README.md): the Android TV and phone apps.
- [maquette/](maquette/): fake providers and a fake TMDB, to try Luciole and remake the screenshots without a real
  subscription.

## Licence

GPL-3.0. See [LICENSE](LICENSE).

Luciole provides no content and no subscription: it plays the subscriptions you already have.
