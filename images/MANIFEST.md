# Documentation images

Every picture used by the documentation, with the screen it must show. To replace one, **keep the same file name**:
the documentation follows by itself.

- **TV**: the TV app, 1920 × 1080. Real captures are taken from the TV app opened in Chromium on a PC (see below),
  in English (Settings › Language › English).
- **Web**: the web page in a browser window about 1440 pixels wide, in English (language button at the top),
  one section at a time.
- **Composed**: made from other pictures (`python3 outils/presentation.py`).

Nothing personal may show: provider address, username, password, real IP addresses, provider bouquet names,
subscription names. They are masked before publication: subscriptions are shown as "Sunrise TV" and "Jasmine TV",
the server as 192.168.1.20.

## Taking the TV captures on a PC

```sh
cd tv && python -m http.server 8798
chromium --app=http://localhost:8798/index.html --start-fullscreen --user-data-dir=/tmp/luciole-captures
```

Type the server's address, then Settings › Language › English. Keys: arrows, Enter = OK, Esc = Back,
Page Up / Page Down = P+ / P−, `r` red, `v` green, `j` yellow, `b` blue, `i` Info, `g` Guide.
In a PC browser, the TV app plays the streams through the server's MP4 copy (ffmpeg), so the picture shows.

## The list

| File | Kind | Used in | What it must show |
|---|---|---|---|
| `presentation-en.png` | composed | README | The presentation visual in English (1280 × 640): logo, tagline, three captures |
| `presentation-fr.png` | composed | LISEZMOI | The same in French |
| `tv-first-launch.png` | TV | Usage | The first launch: server address, or "Without a server (simple player)" |
| `tv-add-subscription.png` | TV | Usage | Settings › Add a subscription: the QR code to scan with the phone |
| `tv-home.png` | TV | README, Usage | Home: the banner of a new title, rows below (recent channels, continue watching) |
| `tv-live.png` | TV | README, Usage | Live TV: categories, channel list with the programmes, a channel playing in the preview |
| `tv-guide.png` | TV | README, Usage | The full-screen grid guide |
| `tv-player.png` | TV | Usage | A channel full screen with the channel list over the picture (Left key) |
| `tv-mosaic.png` | TV | Usage | The mosaic (Right key during live TV) |
| `tv-movie.png` | TV | Usage | A movie sheet: backdrop, summary, Watch, Library… |
| `tv-series.png` | TV | Usage | A series sheet: seasons and episodes |
| `tv-library.png` | TV | Usage | The Library: categories and posters |
| `tv-settings.png` | TV | Usage | Settings: server, subscriptions, language, theme… |
| `tv-screensaver.png` | TV | Usage | The screen saver: a new title full screen |
| `web-dashboard.png` | Web | README, Server | The dashboard: carousel of new titles and last channel watched |
| `web-player.png` | Web | Server | Live TV playing in the browser, with the channel list |
| `web-configuration.png` | Web | Server | Configuration › Subscriptions: one card per subscription |
| `web-iptv-editor.png` | Web | Server | The IPTV editor, Bouquets tab: one of your bouquets open |
| `web-library-editor.png` | Web | Server | The library editor: collections, titles, a title's sheet |
