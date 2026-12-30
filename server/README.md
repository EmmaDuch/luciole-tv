# Luciole – the server

*[Version française](LISEZMOI.md)*

The server does all the heavy lifting for the screens:

- every 6 hours, it fetches the catalogue of each subscription (Xtream or M3U playlist) and the programme guide;
- it resizes posters and logos, removes the black background of logos and keeps everything in cache;
- it remembers history, resume points, the Library, favourites and your bouquets;
- it records, downloads, relays streams to the browser and can open Luciole when the TV turns on;
- it serves the web page (`http://luciole.local:8765`) and answers the TV app and the desktop app.

It runs on Python 3.11 or newer with Pillow (Debian packages), ffmpeg for playback in the browser and recordings,
and Node.js for the guide grabber. The install script takes care of everything.

On Windows, see [windows/README-WINDOWS.md](windows/README-WINDOWS.md).

## Where to install it

Any machine that stays on, on your home network, running **Debian 12 or 13**:

| Machine | Notes |
|---|---|
| **LXC container on Proxmox** | the most comfortable choice: backups, automatic restart, no extra machine |
| **Raspberry Pi 4 or 5** (Raspberry Pi OS 64-bit) | works well. The **first synchronisation is slow** (several minutes): every catalogue picture is resized once. Prefer a fast SD card or, better, a USB SSD |
| **A PC or a mini PC** on Debian | like the container, without Proxmox |

Allow 1 GB of memory (2 GB with large guides or the grabber), and a few GB of disk for the picture cache.
Recordings and downloads go wherever you like, a NAS for example.

The machine needs a **fixed address**: reserve it in your router (DHCP section, often "fixed IP address" or
"permanent lease"). The TV must always find it in the same place.

## Example 1: a Proxmox container

In the shell of the Proxmox host (adjust the number 105 and the `local-lvm` storage):

```sh
pveam update
pveam available --section system | grep debian-13
pveam download local debian-13-standard_XXX_amd64.tar.zst      # the exact name shown just before

pct create 105 local:vztmpl/debian-13-standard_XXX_amd64.tar.zst \
  --hostname luciole --cores 2 --memory 1024 --swap 512 \
  --rootfs local-lvm:8 --net0 name=eth0,bridge=vmbr0,ip=dhcp \
  --unprivileged 1 --features nesting=1 --onboot 1
pct start 105
```

The name `luciole` gives the `luciole.local` address directly. An existing container can be renamed:
`pct set 105 --hostname luciole`, then `pct reboot 105`.

Send the archive to the Proxmox host, then push it into the container (from your computer):

```sh
scp luciole-server-1.2.0.tar.gz root@192.168.1.10:/root/
ssh root@192.168.1.10 "pct push 105 /root/luciole-server-1.2.0.tar.gz /root/luciole-server-1.2.0.tar.gz"
```

Then, in the container's console (`pct enter 105`):

```sh
cd /root && tar xzf luciole-server-1.2.0.tar.gz && cd luciole-server
sh install.sh
```

At the end, the script shows an address like `http://192.168.1.x:8765/assistant`: open it in a browser.
The **setup assistant** asks for the subscription, the TMDB key (optional) and the downloads folder, and explains
how to set up the TV. Nothing to edit by hand.

## Example 2: a Raspberry Pi or a PC

On Raspberry Pi OS 64-bit or a freshly installed Debian, as root:

```sh
cd /root && tar xzf luciole-server-1.2.0.tar.gz && cd luciole-server
sh install.sh
```

then the assistant in the browser, as above. The Raspberry Pi keeps its own name; `luciole.local` points to it as well.

## What the install script does

- speaks French if the system is in French (`LANG=fr_…`), English otherwise;
- installs `python3`, `python3-pil`, `nodejs` and `npm` (guide grabber), `ffmpeg`, and `avahi-daemon` for the
  `luciole.local` address;
- if the machine is still on UTC, asks for the time zone (otherwise guide and recording times would be off).
  Without the question: `LUCIOLE_TZ=Europe/London sh install.sh`;
- copies Luciole to `/opt/luciole`, the configuration to `/etc/luciole`, the data to `/var/lib/luciole`;
- asks, at the first installation, whether the media library stays **read-only** (the default) or whether Luciole may
  **write** to your folders to convert sound (see "Sound conversion"). Without the question:
  `LUCIOLE_ECRITURE=yes sh install.sh` or `=no`;
- installs the `luciole` and `luciole-sync` (every 6 hours) services and, if needed, `luciole-mdns`;
- installs `cifs-utils` and `nfs-common`, creates `/mnt/luciole` and the small root service `luciole-partages` that
  mounts the network shares chosen in the web page;
- installs the `luciole-tester-chaines` tool (see the end).

To not publish `luciole.local`: `LUCIOLE_MDNS=no sh install.sh`.

**Updating**: unpack the new archive and run `sh install.sh` again. Configuration, data and settings are kept; the
database upgrades itself.

## Checking

Open **`http://luciole.local:8765`** in a browser (or `http://ADDRESS:8765`).

If `luciole.local` does not answer:

- **Windows 10 and 11, macOS, iPhone, recent Android**: it works directly.
- **Linux**: you need `nss-mdns`. On Arch: `pacman -S nss-mdns`, then in `/etc/nsswitch.conf`, on the `hosts:` line,
  add `mdns_minimal [NOTFOUND=return]` before `resolve`. On Debian/Ubuntu: `apt install libnss-mdns`.
- **The TV** does not know `.local` addresses: in the app, type the server's IP address.

If a counter stays at 0, look at the log:

```sh
journalctl -u luciole -u luciole-sync -n 50
```

| Action | Command |
|---|---|
| Synchronise right now | `systemctl start luciole-sync` (or **Synchronise now** in the web page) |
| Next planned synchronisation | `systemctl list-timers luciole-sync.timer` |
| Restart the server | `systemctl restart luciole` |
| Update Luciole | unpack the new archive, then `sh install.sh` |

## The web page

**`http://luciole.local:8765`** opens the **dashboard**: the new titles in a carousel and the last channel watched.
On the left, the icon bar for watching: Dashboard, Live TV, Favourite channels, TV guide, Catch-up, Recordings,
Movies, Series, Library, Downloads. At the top: search (Ctrl+K), theme, logos and language, specific to this browser.
The cog, bottom left, opens the **Configuration**.

![The dashboard](../images/web-dashboard.png)

### Watching in the browser

Live TV, catch-up, movies, series and recordings play in the page, with audio language, subtitles, seeking, and
resume from one device to another. In **Configuration › Playback**:

- **Player**: HTML5 (the lightest), Video.js (fuller controls) or ArtPlayer (picture-in-picture, settings).
  Specific to this browser;
- **Relay through the server**: *Automatic* (the stream as it is, ffmpeg only if the browser cannot play it),
  *Always direct* or *Always ffmpeg* (slower to start, but plays almost anything: AC3 sound, .mkv…).

Video.js, ArtPlayer and mpegts.js (for live .ts streams) are loaded from the Internet (jsDelivr) by the browser.
Without Internet, the page stays on the HTML5 player and ffmpeg conversion.

A subscription often allows only one connection: the web page, the TV and recordings share it.

![Watching in the browser](../images/web-player.png)

### The Configuration

| Section | What you set there |
|---|---|
| **Subscriptions** | the status of each subscription: expiry, days left, connections, last synchronisation and last error, badge (letter and colour) |
| **Server** | subscriptions (add, change, test), network, TMDB, synchronisation, home, backup, administration password |
| **Storage** | network shares, downloads and recordings folders |
| **Playback** | the web page's player and stream relay |
| **TV** | automatic start of Luciole with the TV |
| **My library** | the library editor, in its own page |
| **IPTV editor** | bouquets, channels, guide, grabber, names, parental code, in its own page |

![The Configuration](../images/web-configuration.png)

### Server: subscriptions, network, TMDB, backup

The `config.toml` file, without a terminal:

- **Subscriptions**: Xtream (address, username, password, live format TS or M3U8) or **M3U playlist** (one address).
  Under *Advanced settings*: XMLTV guide, internal identifier, letter, colour, catch-up, number offset, and
  "Identify as" for a provider that refuses unknown players. **Test the connection** tries the subscription before
  saving. A subscription can also be added **from your phone**, with the QR code shown here or on the TV.
- **Network**: listening address and port. After changing the port, set the new address on the TV.
- **TMDB**: key, language, timeout. **Synchronisation**: hours of guide, timeout.
- **Home**: the language of titles, the bouquets watched for new titles (banner, rows, screen saver), and the bouquet
  opened first in Live TV, for every device.

Passwords and the TMDB key never come back to the page: an empty field keeps the saved one.
**Save and restart the server** checks everything as at start-up, keeps the previous version in
`/var/lib/luciole/config.toml.bak`, rewrites the file, then restarts the server. Comments of the original file are
not kept; anything the page does not know is copied as it is.

**Backup**: a file with your bouquets and their rules, the ticked categories, the changed names and logos, backup
channels, the parental code, favourites, resume points, the library and the guide. **Restore…** starts again
identically on another Luciole server. Subscription credentials and keys are never in the file.

An optional **administration password** protects the Configuration: without it, any device on your network can open
it. Forgotten, it is removed on the server:

```
runuser -u luciole -- python3 -c "import sqlite3; d=sqlite3.connect('/var/lib/luciole/luciole.db'); d.execute(\"DELETE FROM meta WHERE k='admin_pw'\"); d.commit()"
```

By hand, everything is in `/etc/luciole/config.toml`, one `[[xtream]]` block per subscription:

```toml
[[xtream]]
nom = "Home"
id = "home"
server = "http://provider-address:8080"
username = "your_username"
password = "your_password"
decalage = 0
```

- **`id`** ties your favourites, history, bouquets and Library to this subscription. Choose it once, in lower case,
  and never change it.
- **`decalage`** is added to every channel number of the subscription: with `decalage = 1000`, channel 1 of the
  second provider becomes 1001.
- After a change by hand: `systemctl restart luciole`, then a synchronisation.

**Removing a subscription**: at its next synchronisation, its channels, movies and series disappear. Added back later
with the same `id`, it finds its favourites and its place in the bouquets again.

### Storage: network shares, downloads and recordings

*Configuration › Storage.*

Movies, series and recorded programmes are stored **on the server**, never on the TV.

- **Network shares**: type (SMB for a Synology/Xpenology NAS or a Windows share, or NFS), server, share name, user and
  password (SMB). **Test the server** checks that it answers; **Save and mount** mounts it in `/mnt/luciole/<name>`,
  at start-up too. The password stays in `/etc/luciole/partages`, readable by root only.
- In an **unprivileged LXC container** (Proxmox), the kernel refuses any mount: mount the share on the Proxmox host,
  pass it to the container (`pct set 105 -mp0 /mnt/pve/nas,mp=/mnt/nas`), then simply choose `/mnt/nas/…` as the
  folder. Mind the permissions: the container's `luciole` user must be able to write there. In a **privileged**
  container, tick Options › Features › SMB/CIFS and NFS: Luciole then mounts by itself.
- **Folders**: downloads, recordings (empty: the same), and **kept movies** and **kept series** (for example the
  Movies and Series folders of your library on the NAS; empty: `Films` and `Séries` in the downloads folder).
  **Browse…** opens a small explorer; **New folder** creates one. The "My library" box adds the Movies and Series
  folders to it: what is downloaded shows up there by itself.
- **Time slot**: for example from 1 am to 7 am. Outside it, downloads wait; "Launch now" overrides it. Recordings
  always keep their time.
- **Recording format**: MKV (default) or TS.

Layout: `Films/Title/Title.mkv`, `Séries/Series/Saison 01/Series - S01E02 - Title.mkv`,
`Enregistrements/Channel/Programme - 2026-11-28 20h00.mkv`. Files in progress stay in a hidden `.luciole` folder.

**Download** (movie or series sheet, on the TV and in the web page) gives the size before starting: the movie, one
season or the whole series, with the free space. A subscription often allows one connection at a time: the download
**pauses** while someone watches on that subscription (TV, web page or recording), then **resumes** where it left
off. The provider sometimes takes about twenty seconds to free the connection: Luciole waits and tries again by itself.

**Watch and keep** (movie or episode sheet): the server downloads the movie while you watch it from the server (one
connection only; skipping ahead fetches that part first). For a series, the next episodes follow the same way, and the
menu offers the episode after the last one watched or kept. At the end, one question only: **Keep** (filed in Kept
movies / Kept series, then it leaves Downloads), **Delete**, or **Later**: it waits in "To sort" and is erased after
30 days. A title already kept plays again without being downloaded twice. Keep needs Kept movies / Kept series to be set.

**Record** (TV guide, programme sheet, or the Record button of live TV in the web page):
- **Record**: live on the server, from 2 minutes before to 5 minutes after. The subscription is busy, but the channel
  can be watched **from the recording in progress**, a few seconds behind (and from the start of the programme, in
  Recordings). On the TV, while watching a channel: the **Red** key records it at once (the TV switches to the
  recording); a blinking red **REC** dot shows, and the Red key **stops** the recording. On a channel with catch-up,
  the start of a programme already under way is fetched from catch-up and joined in front;
- **Fetch after broadcast** (channels with catch-up): nothing is blocked during the programme; it is fetched from
  catch-up about ten minutes after the end, like a download. Interrupted, it resumes to the minute;
- **Fetch** a past programme: from catch-up (Catch-up in the web page, catch-up or sheet of a past programme on the
  TV), as long as the provider keeps it.

At the end, the recording is stored as MKV, cut just before the first complete picture: VLC and other players open it
cleanly and can seek in it. Programmes have their own screen, **Recordings** on the TV and in the web page: by channel
and date, with resume, "watched" and **Delete** (erases the file). What is scheduled is there too; **Downloads** only
shows movies and series.

### TV

*Configuration › TV.*

The automatic start, as on the TV (Settings › Automatic start), plus **Launch now** to try it, and the list of apps
installed on the TV.

1. Give the TV a **fixed address** in your router.
2. Turn it on, type its address, click **Ask for permission** and accept the window on the screen.
3. Check that the app is `LucioleApp.Luciole` (**Choose** button in the list).
4. **Launch now**: Luciole should open on the TV.
5. Tick **Open Luciole when the TV turns on**.

The server polls the TV every 3 seconds when it is off, every 15 when it is on. When it turns on, it waits for the
**delay**, asks to open Luciole, checks four seconds later that it is on screen, and tries again up to the number of
**attempts**. The permission is kept in `/var/lib/luciole/tv-token.json`.

| What the page says | What to do |
| --- | --- |
| "TV: unreachable" while it is on | the address is wrong, or the TV is not on the same network |
| "not authorised yet" | **Ask for permission** and accept the window on the screen |
| "Luciole is not on screen" after launching | raise the **attempts**, and the **delay** if the TV is slow |
| nothing at wake-up, but "Launch now" works | the TV drops off the network in standby: raise the delay |

## The IPTV editor

*Configuration › IPTV editor* opens in its own page, with one tab per subject.

![The IPTV editor](../images/web-iptv-editor.png)

### Bouquets

Three columns: on the left **your bouquets** and the **provider bouquets**, in the middle the content of the chosen
one (or the whole catalogue), on the right the bouquet being built. A Live / Movies / Series selector switches type.
On the TV, your bouquets come before those of the providers, and a bouquet can mix channels from several subscriptions.

- **+** creates a bouquet; drag rows onto it, or double-click a row to add it.
- Rows are ordered by drag and drop. For live TV, **Renumber** gives numbers in that order.
- **Each bouquet has its own numbering**: the same channel can be 2 in "My channels" and 105 in "Belgium". On the TV,
  the number shown and the 0–9 keys follow the open bouquet.
- **From categories…** creates a bouquet that follows one or more categories, from one or several providers:
  a **merged bouquet**.
- Provider bouquets can be hidden one by one: a hidden bouquet no longer appears on the TV or in the web page.
- Deleting a bouquet deletes neither channels, nor movies, nor series.

#### Merged bouquets

A merged bouquet follows its categories: **at every synchronisation**, it is rebuilt from them. What the provider adds
arrives, what it removes disappears.

- **No duplicates** (ticked by default): the same title at both providers, or in several qualities, appears only once.
  Movies and series: same title and same year ("Dune" 1984 and 2021 stay two movies). Channels: same name once the
  country and quality are removed ("FR | TF1 FHD" and "TF1 HD").
- A duplicate is also recognised when a name carries two titles ("Wśród nocnej ciszy / Douce Nuit") or when two titles
  have the same TMDB number (read in the background from the provider's sheet), even if their names differ.
- **For duplicates, keep**: the best quality (FHD first, then 4K, HD, no mention, SD), or one provider first.
- **Versions** (movies and series): all, French only (without subtitled versions) or subtitled only, from the title's
  name at the provider. Two bouquets following the same "New" category thus separate the dubbed and subtitled
  versions; a duplicate keeps the dubbed one.
- **Order**: newest first (movies, series), the provider's order, or alphabetical. Dragging a row switches to
  "My order": your order is kept, and what arrives goes to the top.
- For channels, the duplicates left out become the **backup sources** of the channel kept (the TV switches to them by
  itself if the picture drops), except for a channel whose sources you already chose.
- **Your edits stay**: a title removed by hand does not come back (even if it reappears at the other provider); a
  title added by hand stays. The **Rule** window lists the removed titles, with **Put back**.
- **Stop following** (in **Rule**) keeps the content as it is and stops the updates.
- A bouquet whose name contains "Nouveautés" (new titles) feeds the new-titles carousel (TV and web home, screen
  saver), before the providers' "new" categories. You can therefore hide those and keep only your merged bouquet.
- Like any bouquet of yours, it can be chosen as the category opened first on the TV.

### Channels

Every channel, with a search and filters (changed, no guide, with backups, hidden, locked). The channel's sheet, on
the right:

- **Name and number**: empty, they go back to the provider's (the name goes through the name rules);
- **Logo**: from the PC or a web address, or by dropping a picture on the logo. Every logo gets the same treatment:
  the plain black background is removed, the logo is cropped, then centred on a transparent square;
- **Programme guide**: the channel matched in the guides, chosen by hand if needed;
- **Backup sources**: other channels (another subscription, another quality) that take over if this one drops.
  Luciole suggests the same channel found elsewhere;
- **On the TV**: hide the channel, or lock it with the parental code.

Several ticked channels can be hidden, added to a bouquet or numbered at once.

**Add a channel** adds a stream that does not come from a subscription: **a link** (name, stream address
`http(s)://…`, optional logo and number) or **an M3U playlist** (its address, or its pasted content). These channels
go into the **My links** bouquet, then are handled like the others. The TV plays the stream as it is: it must be
unencrypted (no DRM) and in a format the TV can play (HLS, MPEG-TS…).

### TV guide

The providers' guide is often poor. Add **XMLTV sources** (`.xml` or `.xml.gz`): they often give a summary and a
picture per programme. Luciole matches each channel by its name; **Match** fixes by hand the ones it did not
recognise. A channel without an external guide keeps its provider's.

### Grabber

The **guide grabber** (the free iptv-org/epg project, installed by Luciole) fetches the programmes of your channels from
TV websites by itself, every night, with summaries and large pictures.

1. Choose the **channel countries** (a Belgian channel can be on a French site).
2. **Test the sites** tries every possible site for each of your channels over one day: programmes, summaries,
   pictures. The best site is then chosen automatically, with a second site to fill what is missing.
3. **Enable (every night)**, or **Fetch now**.

For each channel in your bouquets, the list shows the chosen site; "None" leaves the channel to the other guide
sources. A channel without programmes falls back to the next source, then to the provider's guide.

### Names

Providers often prefix their titles ("FR", "BE" between vertical bars) and add "HD" at the end. Rules remove all
that, with a before / after preview. They apply to channels, movies, series and bouquet names. A name typed by hand
is never touched.

### Parental code

A code of 4 to 8 digits, then **Lock** on the bouquets concerned (or on a channel, in its sheet). Changing a lock or
the code asks for the current code. On the TV, see [docs/USAGE.md](../docs/USAGE.md).

To sort provider categories in bulk, rules in `/etc/luciole/config.toml`, `[filtres]` section:

```toml
[filtres]
direct_garder  = ["BE *", "FR *"]          # only the categories starting with BE or FR
direct_masquer = ["*adult*", "*24/7*"]
films_masquer  = ["AR *", "TR *"]
```

`*` stands for any text; case and accents do not matter. A choice made by hand comes first.

## The library editor

*Configuration › My library* opens in its own page.

**Library**: on the left the collections (your categories: create, rename, delete), in the middle their titles, on the
right the **sheet** of the chosen title: title, year, summary, poster and backdrop (from TMDB, a web address or the PC),
TMDB identification, and for a series its seasons and episodes. **Add titles** searches the catalogue or your folders;
**File in…** and **By genre** sort several titles at once. Corrections are kept apart from the catalogue: a
synchronisation does not overwrite them.

A title the provider removes from its catalogue disappears from the Library, and comes back if the provider puts it back.

![The library editor](../images/web-library-editor.png)

### Media library: your movie and series folders

*Configuration › My library, My folders tab.*

Your movies and series stored on a NAS appear next to the subscriptions' catalogue, in Movies and Series. The server
reads the folders, recognises the titles, fetches details and posters, then sends the file to the TV.

**Mounting the share.** On Proxmox, the unprivileged container does not mount a network share by itself: mount it on
the host, then pass it to the container. **On the Proxmox host**:

```bash
apt install -y cifs-utils
mkdir -p /mnt/media
printf 'username=YOUR_USER\npassword=YOUR_PASSWORD\n' > /root/.smb-nas
chmod 600 /root/.smb-nas
echo '//192.168.1.40/my-share /mnt/media cifs credentials=/root/.smb-nas,ro,uid=100000,gid=100000,iocharset=utf8,vers=3.0,_netdev,nofail 0 0' >> /etc/fstab
mount -a
pct set 105 -mp0 /mnt/media,mp=/mnt/media,ro=1
pct reboot 105
```

On a Raspberry Pi or a PC, the same `/etc/fstab` line is enough, with the `uid=` and `gid=` of the `luciole` user
(`id luciole`), and without the `pct` step.

**Declare the folders** in the My folders tab, one per type (`/mnt/media/Movies` as "Movies", `/mnt/media/Series`
as "Series"), then **Scan**.

**The TMDB key, if needed** (Configuration › Server, or by hand). A media library already organised by
tinyMediaManager, Jellyfin or Kodi needs nothing: Luciole reads the `{tmdb-170}` identifier in the folder name (or
`{tmdbid-170}`, `[tmdbid-170]`, `{id - 170}`), the `.nfo` files and the pictures already there. A TMDB key (free, on
themoviedb.org, *Settings > API*, **v3** key) is used for untagged files, the editor's posters, and guessing the
Library category:

```toml
[medias]
tmdb_key = "your_key"
```

**Naming your files.** What works well:

```
Movies/Dune (2021)/Dune (2021).mkv
Movies/The.Big.Lebowski.1998.1080p.mkv
Series/The Office (2005)/Season 1/The.Office.S01E01.mkv
Series/Baraki/Baraki.1x01.mkv
Movies/28 Days Later (2002) {tmdb-170}/28 Days Later (2002) {tmdb-170}.mkv
```

**Several versions of a movie.** A movie in 4K, 1080p and 720p has only one sheet. Files are grouped by TMDB
identifier (`{tmdb-…}` or found by the server), or by same title and same year in the same folder, the Jellyfin way:
`Dune (2021).mkv`, `Dune (2021) - 4K.mkv`, `Dune (2021) - Director's Cut.mkv`. The TV starts the best version it can
play (within the limit chosen in its settings); the sheet lets you choose another one. In the movie list of the My
folders tab, each version says so, with **Start this one** to fix it. Two files grouped by mistake are separated with
**Fix details**.

Each version carries its definition, codec, duration and the name of its **edition**, read from the file name:
`{edition-The Remus Cut}` (Plex, Jellyfin), `Movie (2024) - Director's Cut`, or what is between brackets when it is
neither the year nor a technical mention: `Alien - Romulus (The Remus Cut) (2024).mkv`,
`Matrix [35 MM Version] (1999).mkv`. If the name does not suit, **Name this version** replaces it.

**Extras, trailers, pictures.** The Kodi, Plex and Jellyfin layout is understood:

```
Movies/Drive (2011) {tmdb-64690}/
    Drive (2011) {tmdb-64690}.mkv
    Drive (2011) {tmdb-64690}.nfo
    Drive (2011) {tmdb-64690}-poster.jpg        poster
    Drive (2011) {tmdb-64690}-fanart.jpg        backdrop
    Drive (2011) {tmdb-64690}-clearlogo.png     title logo on the sheet
    Drive (2011) {tmdb-64690}-trailer.mp4       trailer, played instead of YouTube
    Deleted Scenes/…  Interviews/…  Featurettes/…  Behind The Scenes/…  Extras/…  Trailers/…
```

Extras (the subfolders above, or files ending in `-trailer`, `-featurette`, `-interview`, `-deleted`,
`-behindthescenes`, `-scene`, `-short`, `-sample`, `-extra`…) never become movies: they are attached to the movie or
series of the folder, behind an **Extras** button on the sheet. An extras folder is only recognised inside the folder
of a movie or a series: a `Shorts` folder at the root of Movies stays a movie folder.

**What the TV can play.** Nothing is transcoded: MKV or MP4 in H.264, H.265, MPEG-2, MPEG-4, VP9 or AV1, with AAC,
AC3, EAC3, MP3, Opus or FLAC sound. DTS does not play. With `ffmpeg` on the server (installed by the script), the scan
marks the files that will cause trouble as "unplayable", in the **To check** view.

**Sound conversion.** DTS or Dolby TrueHD sound does not play on the TV. If you allow it, Luciole converts it to
**AC3** (5.1 at most, 640 kb/s), which the TV plays and passes to the sound bar. Picture, subtitles, chapters and the
other sound tracks are copied as they are: it is quick (a few minutes per movie, mostly reading and writing the file)
and with no loss of picture. **Luciole never re-encodes the video**: a file whose picture does not play is converted
elsewhere, with HandBrake for example.

By default, Luciole only **reads** your folders. To allow writing:

1. The install script asks at the first installation. To change your mind later: `LUCIOLE_ECRITURE=yes sh install.sh`
   (or `no`). You can also write `ecriture = true` in the `[medias]` section of `/etc/luciole/config.toml` and restart
   Luciole.
2. The share must be mounted **writable for the `luciole` user**. On Proxmox, find its number in the container
   (`pct exec 105 -- id -u luciole`, for example `999`), add 100000 (`100999`), and on the host mount the share with
   that number, without `ro`, then pass it to the container without `ro=1`:

   ```bash
   # in the host's /etc/fstab, instead of the read-only line
   //192.168.1.40/my-share /mnt/media cifs credentials=/root/.smb-nas,uid=100999,gid=100999,file_mode=0664,dir_mode=0775,iocharset=utf8,vers=3.0,_netdev,nofail 0 0
   umount /mnt/media && mount -a
   pct set 105 -mp0 /mnt/media,mp=/mnt/media
   pct reboot 105
   ```

   The NAS account given in `/root/.smb-nas` must also be allowed to write to the share.

Then, in the My folders tab: a **Convert audio** button on each file concerned in the **To check** view, and a button
to convert a whole folder under the folder list. Files go one after the other, the progress shows, and the page can be
closed. Each converted file is checked (same duration, same tracks, no unplayable sound left) before replacing the
original, under the same name: the sheet, resume and Library do not move. The original is **deleted**; tick the box
to keep it to store it instead in the folder's hidden `.luciole-originaux` folder, which you empty yourself.
A folder marked "read-only for Luciole" is not mounted writable. To check it, on the host:
`pct exec 105 -- su -s /bin/sh luciole -c 'touch /mnt/media/.t && rm /mnt/media/.t && echo OK'`.
If it says "OK" but the page still says "read-only", run `sh install.sh` again: with writing allowed, it also loosens
the service's lock (`/etc/systemd/system/luciole.service.d/ecriture.conf`).

The scan runs again at every synchronisation and only reads new or changed files. If the NAS is off, Luciole notices
and removes nothing.

## Catch-up

Channels whose provider keeps past programmes are marked "Catch-up". If a catch-up does not start:

1. try `replay_format = "php"` in the subscription's block;
2. if the programme starts an hour off, set `replay_timezone` (for example `"Europe/London"` or `"UTC"`).

Both settings are also in Configuration › Server (advanced settings of the subscription).

## Where the data is

- `/etc/luciole/config.toml`: the configuration, with the subscriptions' credentials;
- `/var/lib/luciole/luciole.db`: catalogue, guide, history, Library, lists and settings;
- `/var/lib/luciole/img/`: the picture cache. A picture not used for 30 days is erased at the synchronisation; the
  folder can also be deleted, it rebuilds itself;
- `/var/lib/luciole/art/`: the posters, backdrops and logos you chose. **This one does not rebuild itself**;
- your video files are neither copied nor changed: the server reads them where they are. Only sound conversion (if
  you allow it) and the file manager write to them.

On Proxmox, the container backup is enough. Elsewhere, back up `/etc/luciole` and `/var/lib/luciole`.

## Good to know

- If a subscription does not answer, its old catalogue is kept and the others are updated normally.
- If some channels drop, try the M3U8 live format (Configuration › Server, or `live_format = "m3u8"`).
- Do not publish port 8765 to the Internet on your router. For extra protection, set a password in `token`
  (`[server]` section): the app asks for it at first launch, and the web page then opens with `?token=…` at the end of
  the address.

## API

For the Luciole apps, and for anyone who would like to use it elsewhere. Everything is JSON.

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/status` | status, last synchronisations, counters, version, subscriptions (name, letter, colour) |
| POST | `/api/sync` | starts a synchronisation; `{src}` for a single subscription |
| GET | `/api/providers` | subscriptions: status, expiry, connections, badge |
| POST | `/api/providers/set` | `{src, letter, color}` (empty = automatic) |
| GET | `/api/home` | home: resume, favourite channels, recent additions |
| GET | `/api/categories?kind=live\|vod\|series&all=1&src=` | visible categories (or all), optionally of one subscription |
| GET | `/api/live?cat=all\|fav\|replay\|<id>&src=` | channels with the current and next programme |
| GET | `/api/guide?cat=&src=&start=&hours=&offset=&limit=` | guide grid |
| GET | `/api/channel?id=` | channel page |
| GET | `/api/epg?id=&hours=&back=` | guide of one channel |
| GET | `/api/vod`, `/api/series` | movies, series (`cat`, `sort`, `offset`, `limit`) |
| GET | `/api/movie?id=`, `/api/series/detail?id=` | details, with `library` |
| GET | `/api/search?q=` | accent-insensitive search |
| GET | `/api/play?kind=live\|movie\|episode\|replay&id=` | playback address and resume position |
| POST | `/api/progress` | `{kind, id, position, duration, series_id}` |
| GET / DELETE | `/api/history` | history |
| GET / POST / DELETE | `/api/watchlist` | watch later |
| POST | `/api/favchannels` | `{id, on}` |
| GET | `/api/library?cat=&kind=&sort=` | Library: categories and titles |
| POST | `/api/library/add` | `{kind, id, lang}`: category guessed from the genre; `{cat}` to set it |
| POST | `/api/library/move`, `/api/library/remove` | change category, remove |
| POST | `/api/movie/version` | `{id, file}`: the version that starts (`file = 0`: automatic) |
| POST | `/api/library/add_many`, `/api/library/remove_many` | `{kind, ids, cat}`: several titles at once (20 per call advised) |
| GET | `/api/medias/titles?kind=&root=&q=&state=` | movies or series from the folders, with their Library category |
| GET / POST | `/api/medias/convert` | queue status; `{ids}` or `{root}`: convert the sound (if `ecriture = true`) |
| POST | `/api/medias/convert/cancel`, `/forget`, `/keep` | stop, clear the list, `{keep}` keep the originals |
| POST / DELETE | `/api/library/cats…` | create, rename, move, delete a category |
| GET / POST | `/api/tv`, `/api/tv/set`, `/api/tv/pair`, `/api/tv/test` | automatic start |
| GET | `/img?u=&w=&m=logo` | resized image; `m=logo`: prepared logo (background removed, transparent square) |
| GET / POST | `/api/recordings…`, `/api/downloads…` | recordings and downloads |
| GET | `/api/backup/export` ; POST `/api/backup/restore` | backup and restore of the settings |
| GET / POST | `/api/grabber…` | guide grabber: status, settings, matching, start |

The identifiers of channels, movies, series and episodes are Luciole's own:
`subscription number × 10,000,000,000 + provider identifier`. Categories are written `subscription:identifier`.

### Remote control of the devices

The TV app, the web page and the desktop app report to the server and say what they are playing. Another tool at home
(home automation, a script…) can use it.

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/remote/devices` | known devices, online or not, and what they play (channel, programme, poster) |
| POST | `/api/remote/send` | `{dev, cmd}`: `play` (with `kind` live, movie or episode, `id`, `series`, and `debut: true` to start from the beginning), `next`, `prev`, `pause`, `resume`, `stop` |
| POST | `/api/remote/forget` | `{dev}`: forget a device |

A `play` order sent to a TV that is off or on another app opens Luciole first, if the automatic start is set up. With
an access password (`token`), each call carries the `X-Luciole-Token` header.

## File manager

The `http://<server address>:8765/files` page (or `/fichiers`) has no link in the menu. It gives access to Luciole's folders and the
mounted shares (browse, download, rename, move, delete, upload, rename in bulk, write TMDB info next to a movie or a
series), and to the server's working folder, read-only. The database, the configuration and the credentials never
appear there. A code of 4 to 8 digits is chosen at the first visit.

## Testing a bouquet's channels

On the server machine, preferably when nobody is watching:

```sh
luciole-tester-chaines                # lists your bouquets
luciole-tester-chaines "MY TV"        # tests each channel on its main source and its backups
luciole-tester-chaines "MY TV" --chaine BBC
```

For each source: response, video (H.264/HEVC, definition), sound tracks and **silent** tracks (the TV freezes the
picture when the first sound track is silent). The report suggests the best main source; changes are then made in the
editor. No address or credential is shown.
