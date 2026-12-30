# Luciole for Android

*[Version française](LISEZMOI.md)*

Two apps, built from this folder, that talk to the same Luciole server as the Samsung TV app: same bouquets,
favourites, resume points and parental code.

| | File | For |
|---|---|---|
| **Android TV** | `Luciole-androidtv-<version>.apk` | Android TV and Google TV: TV boxes and sticks (Xiaomi, Chromecast with Google TV, Nvidia Shield…) and TVs (Sony, Philips, TCL…) |
| **Phone** | `Luciole-phone-<version>.apk` | Android phones and tablets |

Both apps are in English and French: they follow the language of the device.

## Android TV

The Android TV app **is the Samsung TV app**: the same screens, settings and remote keys, shown in Android's web
view, with Android's own video player (Media3) under the page. It works with the Luciole server or **without a
server**, as a simple player, exactly like on a Samsung TV.

What changes with an Android remote, which usually has no colour or channel keys:

- **Up and Down** change channel in full-screen live TV, while only the small bar is shown (as P+ and P−).
- The **menu key (≡)**, when there is one, acts as the Info key.
- **Typing** (server address, search, credentials) opens an Android text box with the on-screen keyboard: what you
  type goes into Luciole as you type, **OK** confirms, **Back** cancels.
- **Automatic start** is not offered: it relies on a feature of Samsung TVs.

### Installing on Android TV

Android TV apps that are not in the Play Store are installed from their APK file ("sideloading"). The easiest way,
without developer mode:

1. On the TV box, install **Downloader** (by AFTVnews) from the Play Store.
2. In Downloader, type **`luciole-tv.com/atv`** and press Go. This short address always leads to the latest
   version (the full address is
   `https://github.com/EmmaDuch/luciole-tv/releases/latest/download/Luciole-androidtv.apk`).
3. When Android asks, allow Downloader to install apps (**Settings › Apps › Security & restrictions › Unknown
   sources**), then confirm the installation.
4. Luciole appears in your apps. On the first launch, type the address of your server (for example
   `192.168.1.20`), or choose **Without a server**.

A new version installs over the old one and keeps your settings.

With developer mode and adb, `adb install Luciole-androidtv-<version>.apk` works too.

## Phone

<p><img src="../images/phone-home.jpg" width="200" alt="Home"> <img src="../images/phone-live.jpg" width="200" alt="Live TV"> <img src="../images/phone-movie.jpg" width="200" alt="A movie page"> <img src="../images/phone-library.jpg" width="200" alt="The Library"></p>

<p><img src="../images/phone-player.jpg" width="640" alt="The player, with the subtitle choice"></p>

- **Home**: featured, continue watching, your channels, new movies, new series.
- **Live**: categories, channels with the current programme; full-screen player.
- **Movies** and **Series**: categories, posters that load as you scroll, pages with resume; episodes play one
  after the other.
- **Library**: your selection of movies and series, by category; add or remove a title from its page.
- **Search** (magnifier at the top): channels, guide programmes (on now → live, past → catch-up), movies, series.
- **Player**: landscape, picture-in-picture (Home button while playing), audio and subtitle tracks, resume saved
  on the server.

The phone app needs the Luciole server.

To install it, open `Luciole-phone-<version>.apk` on the phone (from the Releases page, or from your computer) and
allow the browser or the file manager to install apps when Android asks.

### Away from home

The app has two addresses, **At home** and **Away from home**. It tries the first, then the second, and looks
again when the phone changes network (home Wi-Fi to 4G, or back).

Away from home, go through a **VPN** rather than opening the server to the Internet. With a VPN that leads into
your home network (WireGuard on the router), the **At home** address is enough. See
[docs/AWAY.md](../docs/AWAY.md), with the case of a router placed behind the internet provider's box.

## Building the APKs

GitHub Actions does it (`.github/workflows/android.yml`):

1. Once, create the signing key and give it to GitHub: `sh outils/cle-android.sh` (it needs `keytool`, package
   `jdk-openjdk`, and `gh` signed in). Keep a copy of `~/.config/luciole-android/`: without this key, updates no
   longer install over the old version.
2. Push the code (`git push`): the "Android" job builds both APKs, to download from the **Actions** tab (section
   *Artifacts*). With each release (`gh release create`), the APKs are also added to the release.

To build them yourself: Android Studio, or `gradle -p android assembleRelease` with the Android SDK.

- `android/app`: the phone app (Kotlin, Jetpack Compose, Media3).
- `android/tv`: the Android TV app. It packs the `tv/` folder of the repository as it is; `tv/js/androidtv.js`
  stands in for the few Samsung APIs the app uses (player, keys, exit), and `NativePlayer.kt` plays the streams.
