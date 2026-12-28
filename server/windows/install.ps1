# Luciole : installation (ou mise à jour) du serveur sur un PC Windows 10 ou 11.
# Lancé par « installer-windows.cmd » (double-clic). À la main :
#   powershell -ExecutionPolicy Bypass -File windows\install.ps1 [-AuDemarrage] [-Desinstaller [-Tout]]
#
#   -AuDemarrage   le serveur démarre avec le PC, sans ouvrir de session (compte SYSTEM).
#                  Par défaut, il démarre à l'ouverture de VOTRE session : il voit alors vos lecteurs réseau.
#   -Desinstaller  retire le serveur ; vos réglages et votre base restent, sauf avec -Tout.
#
# Tout va dans C:\ProgramData\Luciole : config.toml (vos identifiants), data\ (base, images),
# app\ (le programme), ffmpeg\, luciole.log (le journal).
param([switch]$AuDemarrage, [switch]$Desinstaller, [switch]$Tout)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
# 1.1.0 : messages en français si Windows est en français, en anglais sinon
$FR = (Get-UICulture).Name -like 'fr*'
function L($en, $fr) { if ($FR -and $fr) { $fr } else { $en } }
# une erreur inattendue s'affiche (au lieu de fermer la fenêtre) : on peut la photographier
trap {
    Write-Host ''
    Write-Host "$(L 'ERROR' 'ERREUR') : $_" -ForegroundColor Red
    Write-Host $_.InvocationInfo.PositionMessage -ForegroundColor DarkGray
    if (-not $env:LUCIOLE_CMD) { Read-Host (L 'Press Enter to close' 'Appuyez sur Entrée pour fermer') }
    exit 1
}
# un programme externe (winget, pip, python) qui écrit sur sa sortie d'erreur ne doit pas tout arrêter
# winget peut rester bloqué (première utilisation, magasin injoignable) : 10 minutes au plus, puis on passe
function WinGet([string[]]$argv, $secs = 600) {
    try {
        $p = Start-Process winget.exe -ArgumentList $argv -NoNewWindow -PassThru
        if (-not $p.WaitForExit($secs * 1000)) { try { $p.Kill() } catch { }; Warn 'winget does not respond: carrying on without it' 'winget ne répond pas : on continue sans lui'; return 1 }
        return $p.ExitCode
    } catch { return 1 }
}
function Native($exe, [string[]]$argv) {
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & $exe @argv 2>&1 | Out-Null; return $LASTEXITCODE } catch { return 1 } finally { $ErrorActionPreference = $old }
}

# ---- droits d'administrateur (pare-feu, tâche planifiée, dossier commun)
$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]$me).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
    if ($AuDemarrage) { $a += '-AuDemarrage' }
    if ($Desinstaller) { $a += '-Desinstaller' }
    if ($Tout) { $a += '-Tout' }
    Start-Process powershell.exe -Verb RunAs -ArgumentList $a
    exit
}

$Pkg = Split-Path -Parent $PSScriptRoot            # le dossier décompressé
$Root = Join-Path $env:ProgramData 'Luciole'
$App = Join-Path $Root 'app'
$Data = Join-Path $Root 'data'
$Conf = Join-Path $Root 'config.toml'
$Ff = Join-Path $Root 'ffmpeg\bin'
$Log = Join-Path $Root 'luciole.log'
$Task = 'Luciole'
$User = "$env:USERDOMAIN\$env:USERNAME"

function Say($en, $fr) { Write-Host "== $(L $en $fr)" -ForegroundColor Green }
function Note($en, $fr) { Write-Host "   $(L $en $fr)" }
function Warn($en, $fr) { Write-Host "   $(L $en $fr)" -ForegroundColor Yellow }
function Done($code) {
    Write-Host ''
    if (-not $env:LUCIOLE_CMD) { Read-Host (L 'Press Enter to close' 'Appuyez sur Entrée pour fermer') }    # sinon : « pause » du .cmd
    exit $code
}
function Stop-Luciole {
    try { Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue } catch { }
    Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -eq 'cmd.exe' -and $_.CommandLine -match 'luciole\.cmd') -or
        ($_.Name -like 'python*' -and $_.CommandLine -match 'luciole\.(server|winrun)')
    } | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch { } }
    Start-Sleep -Seconds 1
}

# ---------------------------------------------------------------- désinstallation
if ($Desinstaller) {
    Say 'Stopping the server' 'Arrêt du serveur'
    Stop-Luciole
    Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
    Get-NetFirewallRule -DisplayName 'Luciole' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    foreach ($d in @([Environment]::GetFolderPath('CommonDesktopDirectory'), (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs'))) {
        if ($d) { Remove-Item (Join-Path $d 'Luciole.url'), (Join-Path $d 'Luciole.lnk') -Force -ErrorAction SilentlyContinue }
    }
    Remove-Item 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Luciole' -Recurse -Force -ErrorAction SilentlyContinue
    if ($Tout) {
        Remove-Item $Root -Recurse -Force -ErrorAction SilentlyContinue
        Note 'Everything is deleted, settings and database included.' 'Tout est effacé, réglages et base compris.'
    } else {
        Remove-Item $App -Recurse -Force -ErrorAction SilentlyContinue
        Note "Program removed. Your settings and database stay in $Root" "Programme retiré. Vos réglages et votre base restent dans $Root"
        Note '(to delete everything: desinstaller-windows.cmd all)' '(pour tout effacer : desinstaller-windows.cmd tout)'
    }
    Done 0
}

if (-not (Test-Path (Join-Path $Pkg 'luciole\server.py'))) {
    Warn "The luciole\ folder is not next to this script ($Pkg). Unpack the whole package, then run it again." "Le dossier luciole\ est introuvable à côté de ce script ($Pkg). Décompressez tout le paquet, puis relancez."
    Done 1
}
$winget = Get-Command winget.exe -ErrorAction SilentlyContinue

# ---------------------------------------------------------------- Python 3.11 ou plus récent
Say 'Python'
function Find-Python {
    $ErrorActionPreference = 'Continue'
    $cands = @()
    foreach ($c in @('py.exe', 'python.exe')) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notmatch 'WindowsApps') { $cands += $cmd.Source }
    }
    $cands += Get-ChildItem "$env:ProgramFiles\Python3*\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    foreach ($c in $cands) {
        try {
            $args_ = if ($c -match 'py\.exe$') { @('-3', '-c') } else { @('-c') }
            $out = & $c @args_ 'import sys; print(sys.version_info >= (3, 11), sys.executable)' 2>$null
            if ($out -match '^True (.+)$') { return $Matches[1].Trim() }
        } catch { }
    }
    return $null
}
$Py = Find-Python
if (-not $Py) {
    if ($winget) {
        Note 'Python 3.12 missing: installing (a few minutes)…' 'Python 3.12 absent : installation (quelques minutes)…'
        WinGet @('install', '-e', '--id', 'Python.Python.3.12', '--scope', 'machine', '--silent', '--accept-package-agreements', '--accept-source-agreements') | Out-Null
        $Py = Find-Python
    }
    if (-not $Py) {
        Warn 'Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/windows/' 'Python 3.11 ou plus récent est nécessaire. Installez-le depuis https://www.python.org/downloads/windows/'
        Warn '(tick "Add python.exe to PATH"), then run installer-windows.cmd again.' '(cochez « Add python.exe to PATH »), puis relancez installer-windows.cmd.'
        Done 1
    }
}
Note "found: $Py" "trouvé : $Py"
Note 'modules: images (Pillow) and time zones (tzdata)…' 'modules : images (Pillow) et fuseaux horaires (tzdata)…'
$rc = Native $Py @('-m', 'pip', 'install', '--upgrade', '--quiet', '--disable-pip-version-check', 'pillow', 'tzdata')
if ($rc -ne 0) { Warn 'Pillow could not be installed: posters will be served without being resized.' 'Pillow n''a pas pu être installé : les affiches seront servies sans être réduites.' }

# ---------------------------------------------------------------- ffmpeg (enregistrements, téléchargements, lecture web)
Say 'ffmpeg'
New-Item -ItemType Directory -Force -Path $Ff | Out-Null
if (-not (Test-Path (Join-Path $Ff 'ffmpeg.exe'))) {
    $sys = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    $found = $null
    if ($sys) { $found = Split-Path -Parent $sys.Source }
    elseif ($winget) {
        Note 'ffmpeg missing: installing…' 'ffmpeg absent : installation…'
        WinGet @('install', '-e', '--id', 'Gyan.FFmpeg', '--silent', '--accept-package-agreements', '--accept-source-agreements') 300 | Out-Null
        $exe = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages", "$env:ProgramFiles\WinGet\Packages" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($exe) { $found = $exe.DirectoryName }
    }
    if (-not ($found -and (Test-Path (Join-Path $found 'ffprobe.exe')))) {
        # remix 114 : sans winget (ou s'il n'a rien donné), on télécharge ffmpeg directement (environ 100 Mo)
        $zip = Join-Path $env:TEMP 'luciole-ffmpeg.zip'
        $tmp = Join-Path $env:TEMP 'luciole-ffmpeg'
        # GitHub d'abord (rapide) ; curl.exe (fourni avec Windows 10 et 11) montre l'avancement
        foreach ($u in @('https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip',
                         'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip')) {
            try {
                Note "downloading ffmpeg from $($u.Split('/')[2]) (about 100 MB)…" "téléchargement de ffmpeg depuis $($u.Split('/')[2]) (environ 100 Mo)…"
                Remove-Item $zip -Force -ErrorAction SilentlyContinue
                $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
                if ($curl) {
                    & $curl.Source -L --fail --progress-bar --connect-timeout 20 --speed-limit 20000 --speed-time 60 -o $zip $u
                    if ($LASTEXITCODE -ne 0) { throw (L "download interrupted (curl $LASTEXITCODE)" "téléchargement interrompu (curl $LASTEXITCODE)") }
                } else {
                    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                    Invoke-WebRequest $u -OutFile $zip -UseBasicParsing
                }
                Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
                Expand-Archive $zip -DestinationPath $tmp -Force
                $exe = Get-ChildItem $tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1
                if ($exe -and (Test-Path (Join-Path $exe.DirectoryName 'ffprobe.exe'))) { $found = $exe.DirectoryName; break }
            } catch { Warn "failed: $($_.Exception.Message)" "échec : $($_.Exception.Message)" }
        }
    }
    if ($found -and (Test-Path (Join-Path $found 'ffprobe.exe'))) {
        Copy-Item (Join-Path $found 'ffmpeg.exe'), (Join-Path $found 'ffprobe.exe') $Ff -Force
        Remove-Item (Join-Path $env:TEMP 'luciole-ffmpeg.zip'), (Join-Path $env:TEMP 'luciole-ffmpeg') -Recurse -Force -ErrorAction SilentlyContinue
        Note "copied to $Ff" "copié dans $Ff"
    } else {
        Warn "ffmpeg not found. Download 'ffmpeg-release-essentials.zip' from https://www.gyan.dev/ffmpeg/builds/" "ffmpeg introuvable. Téléchargez « ffmpeg-release-essentials.zip » sur https://www.gyan.dev/ffmpeg/builds/"
        Warn "and put ffmpeg.exe and ffprobe.exe in $Ff (without ffmpeg: no live TV in the browser, no recordings)." "et posez ffmpeg.exe et ffprobe.exe dans $Ff (sans ffmpeg : pas de direct dans le navigateur, ni d'enregistrement)."
    }
} else { Note 'already there' 'déjà là' }

# ---------------------------------------------------------------- programme
Say 'Node.js (guide grabber)' 'Node.js (grabber du guide)'
# remix 123 : le grabber du guide intégré (facultatif) a besoin de Node.js 18.18 ou plus récent
$node = Get-Command node.exe -ErrorAction SilentlyContinue
if (-not $node -and (Test-Path "$env:ProgramFiles\nodejs\node.exe")) { $node = Get-Item "$env:ProgramFiles\nodejs\node.exe" }
if ($node) { Note 'Node.js already there' 'Node.js déjà présent' }
elseif ($winget) {
    Note 'Node.js missing: installing (about 30 MB)…' 'Node.js absent : installation (environ 30 Mo)…'
    WinGet @('install', '-e', '--id', 'OpenJS.NodeJS.LTS', '--scope', 'machine', '--silent', '--accept-package-agreements', '--accept-source-agreements') 600 | Out-Null
    if (Test-Path "$env:ProgramFiles\nodejs\node.exe") { Note 'Node.js installed' 'Node.js installé' }
    else { Warn 'Node.js could not be installed: the guide grabber will not work (everything else will)' "Node.js n'a pas pu être installé : le grabber du guide ne marchera pas (le reste oui)" }
} else { Warn 'winget missing: install Node.js LTS (nodejs.org) for the guide grabber' 'winget absent : installez Node.js LTS (nodejs.org) pour le grabber du guide' }

Say 'Program' 'Programme'
$update = Test-Path $App
if ($update) { Note 'update: stopping the server' 'mise à jour : arrêt du serveur'; Stop-Luciole }
New-Item -ItemType Directory -Force -Path $Root, $Data, (Join-Path $App 'luciole') | Out-Null
Remove-Item (Join-Path $App 'luciole\*') -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem (Join-Path $Pkg 'luciole') -File | Where-Object { $_.Extension -in '.py', '.html', '.js', '.css' } |
    Copy-Item -Destination (Join-Path $App 'luciole') -Force
Note "installed in $App" "installé dans $App"

# ---------------------------------------------------------------- configuration
Say 'Configuration' 'Configuration'
if (-not (Test-Path $Conf)) {
    $c = [IO.File]::ReadAllText((Join-Path $Pkg 'config.example.toml'), [Text.Encoding]::UTF8)
    $c = $c -replace '(?m)^# Fichier à placer dans /etc/luciole/config.toml.*$', "# Fichier : $Conf"
    $c = $c -replace '(?m)^data_dir\s*=.*$', "data_dir = '$Data'"
    Note 'By default, Luciole only READS your movies and series.' 'Par défaut, Luciole ne fait que LIRE vos films et séries.'
    Note 'If it may also WRITE to your folders, the web page offers to convert sound the TV' 'S''il peut aussi ÉCRIRE dans vos dossiers, la page web propose de convertir le son que'
    Note 'cannot play (DTS, TrueHD) to AC3.' 'le téléviseur ne lit pas (DTS, TrueHD) en AC3.'
    $rep = Read-Host (L '   Allow writing to the media library folders? [y/N]' '   Autoriser l''écriture dans les dossiers de la médiathèque ? [o/N]')
    $w = if ($rep -match '^(o|oui|y|yes)$') { 'true' } else { 'false' }
    if ($c -match '(?m)^\s*ecriture\s*=') { $c = $c -replace '(?m)^\s*ecriture\s*=.*$', "ecriture = $w" }
    else { $c = $c -replace '(?m)^\[medias\]\s*$', "[medias]`necriture = $w" }
    [IO.File]::WriteAllText($Conf, $c, (New-Object Text.UTF8Encoding $false))
    Note "created: $Conf" "créée : $Conf"
    $first = $true
} else { Note "kept: $Conf" "gardée : $Conf"; $first = $false }
# le serveur tourne sous votre compte (ou SYSTEM) : il doit pouvoir écrire dans son dossier
$runAs = if ($AuDemarrage) { '*S-1-5-18' } else { $User }
Native 'icacls' @($Root, '/grant', "${runAs}:(OI)(CI)M", '/T', '/C', '/Q') | Out-Null
# vos identifiants : lisibles seulement par les administrateurs, SYSTEM et le compte du serveur
Native 'icacls' @($Conf, '/inheritance:r', '/grant:r', '*S-1-5-32-544:F', '*S-1-5-18:F', "${runAs}:M", '/C', '/Q') | Out-Null

# ---------------------------------------------------------------- lanceur
# pythonw.exe -m luciole.winrun : sans fenêtre, sans script caché (les antivirus s'en méfient)
Say 'Automatic start' 'Démarrage automatique'
Remove-Item (Join-Path $Root 'luciole.cmd'), (Join-Path $Root 'luciole.vbs') -Force -ErrorAction SilentlyContinue
$Pyw = Join-Path (Split-Path -Parent $Py) 'pythonw.exe'
if (-not (Test-Path $Pyw)) { $Pyw = $Py }
Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$act = New-ScheduledTaskAction -Execute $Pyw -Argument '-m luciole.winrun' -WorkingDirectory $App
if ($AuDemarrage) {
    $trig = New-ScheduledTaskTrigger -AtStartup
    $pr = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Note 'when the PC starts (SYSTEM account)' 'au démarrage du PC (compte SYSTEM)'
} else {
    $trig = New-ScheduledTaskTrigger -AtLogOn -User $User
    $pr = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
    Note "when $User signs in" "à l'ouverture de la session de $User"
}
Register-ScheduledTask -TaskName $Task -Action $act -Trigger $trig -Settings $set -Principal $pr -Force | Out-Null

# ---------------------------------------------------------------- pare-feu
Say 'Firewall' 'Pare-feu'
$port = 8765
$m = [regex]::Match([IO.File]::ReadAllText($Conf), '(?m)^\s*port\s*=\s*(\d+)')
if ($m.Success) { $port = [int]$m.Groups[1].Value }
Get-NetFirewallRule -DisplayName 'Luciole' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'Luciole' -Description 'Serveur Luciole (TV, page web)' -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort $port -Profile Private, Domain | Out-Null
Note "port $port open on private networks" "port $port ouvert sur les réseaux privés"
$pub = Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object { $_.NetworkCategory -eq 'Public' }
if ($pub) {
    Warn "Your network '$($pub[0].Name)' is set to 'public': no matter on this PC alone, but a TV or a phone will not see the server." "Votre réseau « $($pub[0].Name) » est réglé en « public » : sans importance sur ce PC seul, mais une TV ou un téléphone ne verront pas le serveur."
    Warn 'Settings > Network & internet > (your connection) > Network profile type: Private.' 'Paramètres > Réseau et Internet > (votre connexion) > Type de profil réseau : Privé.'
}

# ---------------------------------------------------------------- raccourcis (sur le bureau et dans le menu Démarrer)
# Luciole s'ouvre dans sa propre fenêtre, comme une application : Edge (ou Chrome) en « mode application »,
# sans barre d'adresse ni onglets
Say 'Shortcuts' 'Raccourcis'
Copy-Item (Join-Path $PSScriptRoot 'luciole.ico') (Join-Path $Root 'luciole.ico') -Force -ErrorAction SilentlyContinue
$browser = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
             "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
             "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
$Places = @([Environment]::GetFolderPath('CommonDesktopDirectory'), (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs'))
$Link = $null
foreach ($d in $Places) {
    if (-not $d -or -not (Test-Path $d)) { continue }
    Remove-Item (Join-Path $d 'Luciole.url') -Force -ErrorAction SilentlyContinue      # ancien raccourci (remix 110)
    if ($browser) {
        $l = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Luciole.lnk'))
        $l.TargetPath = $browser
        $l.Arguments = "--app=http://localhost:$port/"
        $l.Description = 'Luciole : télévision, films et séries'
        if (Test-Path (Join-Path $Root 'luciole.ico')) { $l.IconLocation = (Join-Path $Root 'luciole.ico') + ',0' }
        $l.Save()
        if (-not $Link) { $Link = Join-Path $d 'Luciole.lnk' }
    } else {
        [IO.File]::WriteAllText((Join-Path $d 'Luciole.url'), "[InternetShortcut]`r`nURL=http://localhost:$port/`r`n", [Text.Encoding]::ASCII)
    }
}
if ($browser) { Note "'Luciole' on the desktop and in the Start menu: opens in its own window ($(Split-Path -Leaf $browser))" "« Luciole » sur le bureau et dans le menu Démarrer : s'ouvre dans sa propre fenêtre ($(Split-Path -Leaf $browser))" }
else { Note '"Luciole" on the desktop and in the Start menu: opens Luciole in the browser' '« Luciole » sur le bureau et dans le menu Démarrer : ouvre Luciole dans le navigateur' }

# ---------------------------------------------------------------- Paramètres > Applications
# Luciole apparaît dans la liste des applications installées (avec « Désinstaller »), comme un programme ordinaire
Say 'Installed apps' 'Applications installées'
$Tools = Join-Path $Root 'outils'
New-Item -ItemType Directory -Force -Path (Join-Path $Tools 'windows') | Out-Null
if ($PSScriptRoot -ne (Join-Path $Tools 'windows')) {
    Copy-Item $PSCommandPath, (Join-Path $PSScriptRoot 'luciole.ico') (Join-Path $Tools 'windows') -Force -ErrorAction SilentlyContinue
    Copy-Item (Join-Path $Pkg 'desinstaller-windows.cmd') $Tools -Force -ErrorAction SilentlyContinue
}
$ver = '?'
$vm = [regex]::Match([IO.File]::ReadAllText((Join-Path $App 'luciole\__init__.py')), '__version__\s*=\s*"([^"]+)"')
if ($vm.Success) { $ver = $vm.Groups[1].Value }
$Key = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Luciole'
New-Item -Path $Key -Force | Out-Null
$props = @{
    DisplayName = 'Luciole'; DisplayVersion = $ver; Publisher = 'Luciole'
    DisplayIcon = (Join-Path $Root 'luciole.ico'); InstallLocation = $Root
    UninstallString = "`"$Tools\desinstaller-windows.cmd`""; NoModify = 1; NoRepair = 1
}
foreach ($k in $props.Keys) {
    $type = if ($props[$k] -is [int]) { 'DWord' } else { 'String' }
    New-ItemProperty -Path $Key -Name $k -Value $props[$k] -PropertyType $type -Force | Out-Null
}
Note 'Settings > Apps > Installed apps: "Luciole"' 'Paramètres > Applications > Applications installées : « Luciole »'

# ---------------------------------------------------------------- lancement
Say 'Starting' 'Lancement'
Start-ScheduledTask -TaskName $Task
$ok = $false
for ($i = 0; $i -lt 20 -and -not $ok; $i++) {
    Start-Sleep -Seconds 1
    try { Invoke-WebRequest "http://127.0.0.1:$port/api/status" -UseBasicParsing -TimeoutSec 2 | Out-Null; $ok = $true }
    catch { if ($_.Exception.Response) { $ok = $true } }      # 401 : il répond, avec un mot de passe
}
$ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' -and $_.PrefixOrigin -in 'Dhcp', 'Manual' } |
    Select-Object -First 1 -ExpandProperty IPAddress
if (-not $ip) { $ip = (L 'the IP address of this PC' 'l''adresse IP de ce PC') }
if ($ok) {
    Write-Host ''
    Write-Host "   $(L 'Luciole is running.' 'Luciole tourne.')" -ForegroundColor Green
    Note '"Luciole" icon on the desktop or in the Start menu of this PC' 'Sur ce PC : icône « Luciole » du bureau ou du menu Démarrer'
    Note "From another device at home: http://${ip}:$port (on a Samsung TV: address $ip)" "Depuis un autre appareil de la maison : http://${ip}:$port (sur une TV Samsung : adresse $ip)"
    if ($first) { Note 'Add your subscription in the page that opens.' 'Ajoutez votre abonnement dans la page qui s''ouvre : Configuration.' }
    if ($Link) { Start-Process $Link } else { Start-Process "http://localhost:$port/" }

} else {
    Warn "The server does not respond yet. Look at the log: $Log" "Le serveur ne répond pas encore. Regardez le journal : $Log"
}
Note "Log: $Log" "Journal : $Log"
Note 'Luciole runs while the session is open; for a TV or a phone at home, the PC must stay on.' 'Luciole tourne tant que la session est ouverte ; pour une TV ou un téléphone de la maison, le PC doit rester allumé.'
Done 0
