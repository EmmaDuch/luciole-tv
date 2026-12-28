# Luciole on a Windows PC

*[Version française](LISEZMOI-WINDOWS.md)*

The Luciole server also runs on a Windows 10 or 11 PC. You can use it **on the PC alone**, without a TV: everything
happens in the browser (live TV, guide, movies, series, recordings, library). A Samsung TV or a phone at home can
connect to it too.

## Installing

1. Unpack `luciole-server-…-windows.zip` into a folder, for example `Downloads\luciole-server`
   (right-click › Extract All…).
2. Double-click **`installer-windows.cmd`**, then accept the administrator prompt.

The script speaks English, or French on a French Windows. It:

- installs Python 3.12, ffmpeg and Node.js if they are missing (with `winget`, present on up-to-date Windows 10 and 11);
- copies the program to `C:\ProgramData\Luciole\app`;
- creates `C:\ProgramData\Luciole\config.toml`. This file holds your credentials and is readable only by the
  administrators and your account;
- makes Luciole start when you sign in, without a window;
- opens port 8765 in the firewall, for private networks only;
- puts a **Luciole** icon on the desktop and in the Start menu. It opens Luciole in its own window, like an app,
  without address bar or tabs (Edge, or Chrome, in "app mode"). It can be pinned to the taskbar. In an ordinary
  browser, the address is `http://localhost:8765`;
- starts the server and opens the page.

Then add your subscription in the page that opens: **Configuration**.

## Updating

Unpack the new version and run `installer-windows.cmd` again. Your settings and your database are kept.

## Starting with the PC, without signing in

By default, Luciole starts when **you** sign in. It then sees your network drives (for example `Z:` or `\\nas\Videos`).

To make it start as soon as the PC turns on, run in an administrator terminal:

```
powershell -ExecutionPolicy Bypass -File windows\install.ps1 -AuDemarrage
```

It then runs under the SYSTEM account. Movie folders on a NAS must then be given by their network path
(`\\nas\Videos`), and the NAS must accept the computer.

## Movies and series on a NAS

On Windows, Luciole does not mount network shares by itself (the "Network shares" section of the web page is for the
Linux server). Open the share once in File Explorer, ticking "Remember my credentials". Then give its path as a media
library folder:

- either a network drive: `Z:\Movies`
- or the full network path: `\\nas\Videos\Movies`

## Good to know

- **Sleep:** used on the PC alone, Luciole stops and starts again with the session. For a TV or a phone at home, or for
  a scheduled recording, the PC must stay on and not go to sleep. Setting: Settings › System › Power.
- **Public network:** no matter on the PC alone. For a TV or a phone at home: if the connection is set to "public",
  they do not see the server. Set it to "private": Settings › Network & internet › your connection › Network profile type.
- **Log:** `C:\ProgramData\Luciole\luciole.log`
- **Stopping or restarting:** Task Scheduler › "Luciole" task.

## Uninstalling

Settings › Apps › Installed apps › **Luciole** › Uninstall. Your settings are kept.

Or, from the unpacked folder:

- `desinstaller-windows.cmd` removes the program, the task and the firewall rule, and keeps your settings.
- `desinstaller-windows.cmd all` also erases your settings and the database.
