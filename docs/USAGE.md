# Using Luciole on the TV

*[Version française](UTILISATION.md)*

Everything is done with the remote. The arrows move the selection, **OK** confirms, **Back** goes back.
On the Home screen, pressing Back twice closes Luciole.

This guide follows the Samsung remote. On **Android TV**, the app is the same; remotes there often have no colour
or channel keys: **Up and Down** change channel in full-screen live TV, the **menu key (≡)** acts as Info, and
typing opens an Android text box. See [android/README.md](../android/README.md).

## First launch

Luciole asks how it should work:

- **With a server**: type the address of your Luciole server, for example `192.168.1.20`. Port 8765 is added by
  itself. The password is only needed if you set one on the server (`token`). Leave it empty otherwise.
- **Without a server (simple player)**: add an Xtream subscription or an M3U playlist; the TV reads it by itself.

Both can be changed later in **Settings**.

![First launch](../images/tv-first-launch.png)

## Adding a subscription from your phone

**Settings › Add a subscription** shows a QR code. Scan it with your phone (on the same Wi-Fi as the server),
choose **Xtream** or **M3U**, then type the address and the credentials of your provider and press
**Add to Luciole**. The catalogue arrives on the TV by itself a few minutes later.

![Adding a subscription with the QR code](../images/tv-add-subscription.png)

## The side menu

On the left, always: **Home**, **TV**, **Recordings**, **Movies**, **Series**, **Favourites**, **History**,
**Library**, **Downloads**, **Search** and **Settings**. Without a server, Recordings, Library and Downloads are
not shown. Right enters the page, Left comes back to the menu.

## Home

At the top, a large banner shows the **new titles of your subscriptions**, one after the other: picture, summary,
**Watch** and the details. Below: the live channels you watched recently, **Continue watching**, the new movies,
the new series and your favourite channels.

![Home](../images/tv-home.png)

## Live TV

On the left, the categories: **Favourites**, **All channels**, **With catch-up**, your own bouquets, then those of
your providers. OK opens a category, Left or Back comes back to the list of categories.

In a category, the channels are listed with what is on now and its progress. Stop on a channel: it starts in the
large preview on the right, with the programme, its summary and what comes next. **OK** a second time watches it
full screen. The buttons under the preview: **Full screen**, **TV guide**, **Catch-up**, favourite and the channel page.

| Key | In Live TV |
|---|---|
| OK | preview, then full screen |
| Yellow | add to or remove from favourites |
| Green | catch-up of the channel |
| Blue | change the channel's number or name (on one of your bouquets: rename it) |
| Info | channel page |
| Guide | grid guide |
| 0 to 9 | go to a channel number |

**Settings › Category on opening** chooses what TV opens directly: the server's choice, the category list, the last
category used, Favourites, All channels or one bouquet.

### Several subscriptions

With several subscriptions, each channel carries a **badge**: the letter of its subscription on its colour.
All channels are mixed in one list, sorted by number. The letter and colour of each subscription are chosen on
the web page.

![Live TV](../images/tv-live.png)

## The grid guide

The **Guide** key, or the **TV guide** button, opens the guide full screen: channels down the side, hours across.
Left and Right move from programme to programme, Up and Down (or P+ and P−) from channel to channel.
OK on a programme opens its sheet: watch, **Record**, or catch-up for a past programme when the channel has it.

| Key | In the guide |
|---|---|
| Arrows | move in the grid |
| OK | programme sheet |
| Yellow | favourite channel |
| Green | catch-up |
| Info | channel page |
| Guide or Back | close the guide |

![The grid guide](../images/tv-guide.png)

## Watching a channel

When a channel starts, a discreet bar shows the channel, the programme and the time left. It fades after a few seconds.

| Key | During live TV |
|---|---|
| Up, P+ | next channel: 1, 2, 3… After the last one, back to the first |
| Down, P− | previous channel |
| 0 to 9 | go to a number |
| Left | the channel list, over the picture |
| Right | the **mosaic** |
| OK | the full bar: Home, Guide, Mosaic, From the start, Catch-up, Record, channel page, favourite, audio and subtitles |
| Guide | the guide of the channel, over the picture |
| Red | record the channel now (Red again: stop) |
| Yellow | favourite |
| Green | catch-up |
| Info | channel page |
| Back | fold the bar, then leave the player |

Up and Down go through the list you started from: the category chosen in Live TV. At the top of the channel list
(Left), you can **change bouquet** without leaving playback.

The floating list and guide let the picture show through; **Settings › Window transparency** chooses how much.
If a channel drops, Luciole restarts it, then switches to a **backup source** when one is set (another subscription
or another quality).

![The player](../images/tv-player.png)

## The mosaic

During live TV, the **Right key** opens the mosaic: every channel of the list as a tile, with the programme, its
progress and the next one. The channel you were watching carries on in the frame at the top right.

| Key | In the mosaic |
|---|---|
| Arrows | choose a channel |
| OK | watch it |
| 0 to 9 | go straight to a number, then OK |
| P+ / P− | one row down or up |
| Yellow | favourite |
| Blue | change bouquet |
| Back | back to live TV |

![The mosaic](../images/tv-mosaic.png)

## Catch-up and recordings

For channels whose provider keeps past programmes: the days at the top, the programmes below. On a programme on
now, **From the start** plays it from its beginning.

**Record** (in the guide, on a programme sheet, or the Red key during live TV) records on the server, never on the TV.
**Recordings** in the menu lists what is recorded, by channel and date, with resume, "watched" and **Delete**, and
what is scheduled.

## Movies and series

The categories at the top, the catalogue below, with a sort chip. **Favourites** in the menu gathers your
favourites and the titles put aside for later; **History** the movies and series you watched or started.

A movie sheet offers **Watch** (or **Resume**), **From the start**, **Trailer** when there is one, **Library**,
**Download** and **Watch and keep** (with a server), and the favourite. A series sheet resumes where you were or moves
to the next episode, with the seasons and episodes below. At the end of an episode, the next one starts after ten seconds.

![A movie sheet](../images/tv-movie.png)

![A series sheet](../images/tv-series.png)

### A movie in several versions

Movies from your media library that exist in several files (4K, 1080p, 720p…) have **one sheet**. The sheet shows
the version that will start ("1080p · H.264 — 3 versions"); OK on it to choose another one, or **Automatic**: the
best version the TV can play. If a version does not start, Luciole moves to the next one by itself.

### Extras, trailer and logo

For media library titles laid out the Kodi, Plex or Jellyfin way: a `…-trailer.mp4` file plays before YouTube,
`Deleted Scenes`, `Interviews`, `Featurettes`… folders appear behind an **Extras** button, and a `…-clearlogo.png`
replaces the written title on the sheet.

## During a movie or an episode

| Key | Effect |
|---|---|
| OK | pause, play |
| Left, Right on the time bar | back 10 s, forward 30 s |
| ◀◀, ▶▶ | the same, without the time bar |
| **Down** | the **summary** panel: year, genre, duration, director, story, cast |
| Up or Back | close the summary |
| P− | next episode |

## The Library

The Library is **your selection**: the movies and series you want to keep at hand, filed in your own categories.
The full catalogue of your providers stays in Movies and Series.

**Add**: on a movie or series sheet, the **Library** button. Luciole looks up the title's genre and files it in the
matching category, created if needed. Press the button again to change the category or remove the title.

| Key | On a poster | On a category |
|---|---|---|
| OK | open the sheet | show this category |
| Yellow | change category | |
| Blue | | rename the category |
| Red | remove from the Library | |

To reorder categories, delete some or file many titles at once: the library editor of the web page.

![The Library](../images/tv-library.png)

## Search

Channels, movies and series at once, from two letters. Accents do not matter.

## Settings

- **Luciole server**: the server's address, or **Without a server (simple player)**.
- **Add a subscription**: the QR code for your phone.
- One line per subscription: status, expiry date, connections in use out of those allowed.
- **Automatic start**: see below.
- **Language** (English or French), **Theme** (six colours), **Channel logos** (original colours or the theme
  colour), **Window transparency**, **Screen saver** (the new movies and series full screen when the remote is idle).
- **Audio language and subtitles**, chosen in advance for live TV, movies and series.
- **Live TV buffer**: minimal for the fastest zapping, longer for fewer drops on an irregular stream.
- **Subtitle size**, **Quality of media library movies**, **Video preview in the guide**, **Category on opening**.
- **Parental code**: close the locked bouquets again.
- **Update the catalogue now**.

The TV's language follows the TV itself: French if the TV is in French, English otherwise, until you choose.

![Settings](../images/tv-settings.png)

## Parental code

On the web page (IPTV editor › Parental code), choose a code of 4 to 8 digits, then lock bouquets or channels.
On the TV, a locked bouquet keeps its name with a padlock. Its channels and titles appear nowhere else: not in All
channels, search, Home, resume or favourites. Opening it asks for the code, typed with the remote's digits. Once
typed, everything stays open until Luciole closes; **Settings › Parental code** closes it earlier.

It is a parental control, not a safe: it stops access with the remote. The web page sees everything (that is where
it is set), and changing a lock or the code asks for the current code.

## Automatic start

Samsung TVs only (on Android TV, this setting is not shown).

Tizen does not let an app installed in developer mode open by itself when the TV turns on. The server works around
this: it watches the TV and, as soon as it turns on, asks it to open Luciole.

In **Settings › Automatic start**:

1. **TV address**: OK takes the address of this TV, as the server sees it. Give the TV a fixed address in your
   router, or it will change one day.
2. **Authorise the server**: a Samsung window opens; accept it with the remote. Once only.
3. **Open Luciole when the TV turns on**: OK to turn it on.

**Wait after power-on** and **Attempts** change with OK. If Samsung TV Plus stays on screen when the TV wakes
up, raise the attempts. If the call comes too early, raise the wait. The same settings are on the web page
(Configuration › TV).

## Screen saver

When the remote has not been used for a while (5 minutes by default), the new movies and series of your
subscriptions scroll full screen. Any key brings you back where you were.

![The screen saver](../images/tv-screensaver.png)
