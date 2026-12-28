# Luciole – the app for Samsung TVs

The app is a single file, `Luciole.wgt`, for Samsung TVs running Tizen. It is installed in **developer mode**
with **Apps2Samsung**, like any Tizen app that does not come from the Samsung store.

App identifier: **`LucioleApp.Luciole`** (package `LucioleApp`). The automatic start asks for it.

*[Version française](LISEZMOI.md)*

## 1. Developer mode on the TV

1. Open the TV's **Apps** panel.
2. On the remote, type **1 2 3 4 5**: a "Developer mode" window opens.
3. Set **Developer mode** to **On**, and enter the **IP address of the computer or phone** you will install from.
4. Turn the TV off completely (unplug it for a few seconds), then turn it back on.

## 2. Install with Apps2Samsung

Apps2Samsung runs on Windows, macOS, Linux, Android and iPhone: see [apps2samsung.com](https://apps2samsung.com/).
It finds the TV, makes the signing certificate and installs the app.

- **From the catalogue**: look for **Luciole** and press Install.
- **If Luciole is not in the catalogue yet**: add its GitHub link as a source, in Apps2Samsung under
  **Settings › Installing › Your sources**: `https://github.com/EmmaDuch/luciole-tv`. Luciole then shows up in the
  catalogue, and Apps2Samsung offers each new release as an update.
- **Or by hand**: download `Luciole.wgt` from the [Releases](https://github.com/EmmaDuch/luciole-tv/releases) page
  and choose it as your own file in Apps2Samsung.

Luciole appears in the TV's Apps panel. Move it to the front of the list if you like.

## 3. First launch

Two choices:

- **With a Luciole server**: type the server's IP address (for example `192.168.1.20`). The TV does not know
  `luciole.local` addresses: it needs the IP address. The password is only needed if you set one on the server.
- **Without a server (simple player)**: the TV reads your Xtream subscriptions or M3U playlists by itself. Live TV,
  the provider's guide, movies, series, favourites and resume work; recordings, downloads and the Library need
  the server. You can switch between the two at any time in **Settings**.

Then [docs/USAGE.md](../docs/USAGE.md) describes every screen and every key.

## Updating

Install the new `Luciole.wgt` over the old one, the same way. Settings, favourites and resume points are kept.

## Building the .wgt file

The file is a plain zip of the `tv/` folder:

```sh
cd tv && zip -r -X ../Luciole.wgt config.xml index.html icon.png css js
```

`outils/paquets.sh` builds it together with the server packages. The icon is remade with
`python3 outils/icone.py tv/icon.png`.
