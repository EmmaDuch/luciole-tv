"""Partages réseau (SMB/CIFS ou NFS) gérés depuis la page web.

Le service Luciole tourne sous un utilisateur sans droits, dans un bac à sable : il ne peut pas monter
un partage lui-même. Le travail est coupé en deux :

  1. le service écrit la liste voulue dans <données>/partages/demande.json (mots de passe compris,
     le temps d'un aller-retour : le dossier des données n'est lisible que par Luciole) ;
  2. un petit service root, luciole-partages.service, déclenché par luciole-partages.path dès que
     ce fichier change, applique la demande (python3 -m luciole.shares --appliquer) :
       - les mots de passe vont dans /etc/luciole/partages/<nom>.cred (lisible par root seul)
         et disparaissent de la demande ;
       - chaque partage devient une unité de montage systemd, /mnt/luciole/<nom>, montée au
         démarrage, en écriture pour l'utilisateur luciole (SMB) ;
       - le résultat (monté ou l'erreur exacte) est écrit dans <données>/partages/etat.json.

Rien d'autre n'est accepté : noms, adresses et options sont vérifiés des deux côtés.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time

WINDOWS = os.name == "nt"
# Windows : pas de montage par Luciole ; on choisit un dossier du PC, un lecteur réseau ou \\nas\partage
MOUNT_BASE = os.environ.get("USERPROFILE", "C:\\") if WINDOWS else "/mnt/luciole"
ETC_DIR = "/etc/luciole/partages"
UNIT_DIR = "/etc/systemd/system"
MARK = "# luciole-partage"
TYPES = ("smb", "nfs")
SMB_VERS = ("", "3.1.1", "3.0", "2.1", "2.0", "1.0")
NAME_RE = re.compile(r"^[a-z0-9]{1,24}$")
HOST_RE = re.compile(r"^[A-Za-z0-9.\-:\[\]]{1,253}$")
SHARE_RE = re.compile(r"^[^\x00-\x1f,\"'\\$`;|&<>]{1,200}$")
USER_RE = re.compile(r"^[^\x00-\x1f,\"'\\$`;|&<>=]{0,128}$")


class ShareError(ValueError):
    pass


def folder(data_dir):
    return os.path.join(data_dir, "partages")


def mount_point(name):
    return os.path.join(MOUNT_BASE, name)


def clean(s, keep_password=True):
    """Vérifie et normalise un partage ; lève ShareError avec un message pour la page."""
    name = str(s.get("name") or "").strip().lower()
    if not NAME_RE.match(name):
        raise ShareError("nom : lettres minuscules et chiffres seulement (24 au plus)")
    typ = str(s.get("type") or "smb").lower()
    if typ not in TYPES:
        raise ShareError("type : smb ou nfs")
    host = str(s.get("host") or "").strip()
    if not HOST_RE.match(host):
        raise ShareError("adresse du serveur invalide (exemple : 192.168.1.20)")
    share = str(s.get("share") or "").strip().strip("/")
    if not share or not SHARE_RE.match(share) or ".." in share.split("/"):
        raise ShareError("nom du partage ou chemin invalide")
    out = {"name": name, "type": typ, "host": host, "share": share, "ro": bool(s.get("ro"))}
    if typ == "smb":
        user = str(s.get("user") or "").strip()
        dom = str(s.get("domain") or "").strip()
        if not USER_RE.match(user) or not USER_RE.match(dom):
            raise ShareError("identifiant ou domaine invalide")
        vers = str(s.get("vers") or "")
        if vers not in SMB_VERS:
            raise ShareError("version SMB inconnue")
        out.update({"user": user, "domain": dom, "vers": vers})
        pw = s.get("password")
        if keep_password and pw:
            if "\n" in str(pw) or "\r" in str(pw):
                raise ShareError("mot de passe invalide")
            out["password"] = str(pw)
        out["has_password"] = bool(s.get("has_password") or pw)
    return out


# ---------------------------------------------------------------- côté service (sans droits)
def load(data_dir):
    """Liste des partages voulus, sans les mots de passe, avec leur état."""
    want = _read(os.path.join(folder(data_dir), "demande.json"), {}).get("shares") or []
    state = _read(os.path.join(folder(data_dir), "etat.json"), {})
    out = []
    for s in want:
        s = dict(s)
        if s.pop("password", None):
            s["has_password"] = True
        st = (state.get("shares") or {}).get(s.get("name")) or {}
        s.update({"path": mount_point(s.get("name") or ""), "state": st.get("state") or "attente",
                  "message": st.get("message") or "", "ts": st.get("ts") or 0,
                  "mounted": os.path.ismount(mount_point(s.get("name") or ""))})
        out.append(s)
    return {"shares": out, "helper": _read(os.path.join(folder(data_dir), "etat.json"), {}).get("ts") or 0,
            "pending": bool(state.get("seq") != _read(os.path.join(folder(data_dir), "demande.json"), {}).get("seq"))}


def save(data_dir, shares):
    """Écrit la demande ; un mot de passe laissé vide garde celui déjà enregistré."""
    if WINDOWS and shares:
        raise ShareError("Sous Windows, Luciole ne monte pas les partages : ouvrez-le une fois dans l’Explorateur "
                         "(\\\\nas\\Videos ou un lecteur réseau), puis choisissez ce chemin comme dossier")
    os.makedirs(folder(data_dir), mode=0o750, exist_ok=True)
    before = {s.get("name"): s for s in _read(os.path.join(folder(data_dir), "demande.json"), {}).get("shares") or []}
    seen, out = set(), []
    for s in shares:
        c = clean(s)
        if c["name"] in seen:
            raise ShareError("deux partages portent le nom « %s »" % c["name"])
        seen.add(c["name"])
        if c["type"] == "smb" and "password" not in c and (before.get(c["name"]) or {}).get("has_password"):
            c["has_password"] = True
        out.append(c)
    data = {"seq": int(time.time() * 1000), "shares": out}
    _write(os.path.join(folder(data_dir), "demande.json"), data, 0o640)
    return data["seq"]


def probe(host, typ, timeout=4):
    """Le serveur répond-il ? (port 445 pour SMB, 2049 pour NFS) — ne monte rien."""
    if not HOST_RE.match(host or ""):
        return False, "adresse invalide"
    port = 445 if typ == "smb" else 2049
    try:
        with socket.create_connection((host.strip("[]"), port), timeout=timeout):
            return True, "le serveur répond (port %d)" % port
    except OSError as e:
        return False, "pas de réponse sur le port %d : %s" % (port, e.strerror or e)


def browse(path, base=MOUNT_BASE, extra=()):
    """Sous-dossiers d'un dossier, pour choisir où ranger téléchargements et enregistrements.
    Seulement sous /mnt/luciole, /mnt, /media, /srv et les dossiers de la médiathèque."""
    if WINDOWS:
        # le PC de la maison : n'importe quel dossier existant (disques, lecteurs réseau, \\nas\partage)
        path = os.path.realpath(path if path and os.path.isdir(path) else base)
        try:
            names = sorted(n for n in os.listdir(path) if not n.startswith((".", "$")) and os.path.isdir(os.path.join(path, n)))
        except OSError as e:
            raise ShareError("lecture impossible : %s" % (e.strerror or e))
        up = os.path.dirname(path)
        return {"path": path, "parent": "" if up == path else up, "dirs": names[:500], "writable": os.access(path, os.W_OK)}
    path = os.path.realpath(path or base)
    allowed = [os.path.realpath(p) for p in (base, "/mnt", "/media", "/srv") + tuple(extra)]
    if not any(path == a or path.startswith(a.rstrip("/") + "/") for a in allowed):
        raise ShareError("dossier non autorisé")
    try:
        names = sorted(n for n in os.listdir(path) if not n.startswith(".") and os.path.isdir(os.path.join(path, n)))
    except OSError as e:
        raise ShareError("lecture impossible : %s" % (e.strerror or e))
    return {"path": path, "parent": os.path.dirname(path) if path not in allowed else "",
            "dirs": names[:500], "writable": os.access(path, os.W_OK)}


# ---------------------------------------------------------------- côté root (luciole-partages.service)
def _unit_name(path):
    r = subprocess.run(["systemd-escape", "-p", "--suffix=mount", path], capture_output=True, text=True)
    return r.stdout.strip()


def _uid_gid(user="luciole"):
    import pwd
    try:
        p = pwd.getpwnam(user)
        return p.pw_uid, p.pw_gid
    except KeyError:
        return 0, 0


def unit_text(s, cred):
    where = mount_point(s["name"])
    if s["type"] == "smb":
        what = "//%s/%s" % (s["host"], s["share"])
        uid, gid = _uid_gid()
        opts = ["credentials=" + cred, "uid=%d" % uid, "gid=%d" % gid, "file_mode=0664", "dir_mode=0775",
                "iocharset=utf8", "_netdev", "nofail", "ro" if s.get("ro") else "rw"]
        if s.get("vers"):
            opts.append("vers=" + s["vers"])
        typ = "cifs"
    else:
        what = "%s:/%s" % (s["host"], s["share"])
        opts = ["_netdev", "nofail", "soft", "timeo=150", "retrans=3", "ro" if s.get("ro") else "rw"]
        typ = "nfs"
    return ("%s\n[Unit]\nDescription=Luciole : partage %s\nAfter=network-online.target\nWants=network-online.target\n\n"
            "[Mount]\nWhat=%s\nWhere=%s\nType=%s\nOptions=%s\nTimeoutSec=30\n\n[Install]\nWantedBy=remote-fs.target\n"
            % (MARK, s["name"], what, where, typ, ",".join(opts)))


def apply(data_dir, unit_dir=UNIT_DIR, etc_dir=ETC_DIR, run=True):
    """Applique demande.json (root). run=False : écrit les fichiers sans appeler systemctl (tests)."""
    req_path = os.path.join(folder(data_dir), "demande.json")
    req = _read(req_path, {})
    os.makedirs(etc_dir, mode=0o700, exist_ok=True)
    os.makedirs(MOUNT_BASE if run else os.path.join(unit_dir, "mnt"), mode=0o755, exist_ok=True)
    state, wanted, had_pw = {}, set(), False
    units = {}
    for raw in req.get("shares") or []:
        try:
            s = clean(raw)
        except ShareError as e:
            state[str(raw.get("name"))] = {"state": "erreur", "message": str(e), "ts": int(time.time())}
            continue
        cred = os.path.join(etc_dir, s["name"] + ".cred")
        if s["type"] == "smb":
            if "password" in s or not os.path.exists(cred):
                had_pw = had_pw or "password" in s
                lines = ["username=" + (s.get("user") or "guest"), "password=" + (s.get("password") or "")]
                if s.get("domain"):
                    lines.append("domain=" + s["domain"])
                fd = os.open(cred, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write("\n".join(lines) + "\n")
        unit = _unit_name(mount_point(s["name"])) if run else "mnt-luciole-%s.mount" % s["name"]
        wanted.add(unit)
        text = unit_text(s, cred)
        path = os.path.join(unit_dir, unit)
        old = open(path).read() if os.path.exists(path) else None
        if old != text:
            with open(path, "w") as f:
                f.write(text)
            units[unit] = (s, True)
        else:
            units[unit] = (s, False)
        if run:
            os.makedirs(mount_point(s["name"]), mode=0o755, exist_ok=True)
    # partages retirés de la page : démontés, unité et identifiants effacés
    for f in os.listdir(unit_dir):
        p = os.path.join(unit_dir, f)
        if f.endswith(".mount") and f not in wanted and os.path.isfile(p):
            try:
                if not open(p).read().startswith(MARK):
                    continue
            except OSError:
                continue
            if run:
                subprocess.run(["systemctl", "disable", "--now", f], capture_output=True)
            os.remove(p)
            name = f[len("mnt-luciole-"):-len(".mount")]
            for x in (os.path.join(etc_dir, name + ".cred"),):
                if os.path.exists(x):
                    os.remove(x)
    if run:
        subprocess.run(["systemctl", "daemon-reload"], capture_output=True)
    for unit, (s, changed) in units.items():
        name = s["name"]
        if not run:
            state[name] = {"state": "ecrit", "message": "", "ts": int(time.time())}
            continue
        subprocess.run(["systemctl", "enable", unit], capture_output=True)
        verb = "restart" if changed or not os.path.ismount(mount_point(name)) else "start"
        r = subprocess.run(["systemctl", verb, unit], capture_output=True, text=True, timeout=60)
        if os.path.ismount(mount_point(name)):
            state[name] = {"state": "monte", "message": "", "ts": int(time.time())}
        else:
            state[name] = {"state": "erreur", "message": _why(unit, r.stderr), "ts": int(time.time())}
    _write(os.path.join(folder(data_dir), "etat.json"), {"seq": req.get("seq"), "ts": int(time.time()), "shares": state}, 0o644)
    if had_pw:
        # les mots de passe sont rangés à part : on les retire de la demande
        for s in req.get("shares") or []:
            if s.pop("password", None):
                s["has_password"] = True
        _write(req_path, req, 0o640, keep_owner=True)
    return state


def _why(unit, err):
    """La raison d'un échec, en clair si on la reconnaît (journal du montage)."""
    log = ""
    try:
        log = subprocess.run(["journalctl", "-u", unit, "-n", "12", "--no-pager", "-o", "cat"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        pass
    text = (log or "") + "\n" + (err or "")
    low = text.lower()
    if "permission denied" in low and ("mount error(13)" in low or "error(13)" in low):
        return "identifiant ou mot de passe refusé par le serveur (erreur 13)"
    if "operation not permitted" in low or "must be superuser" in low:
        return ("le système refuse de monter un partage ici : dans un conteneur Proxmox non privilégié, c'est "
                "normal. Montez le partage sur l'hôte Proxmox et donnez-le au conteneur (point de montage), "
                "ou activez « Montage CIFS/NFS » dans les options du conteneur.")
    if "no such file" in low or "error(2)" in low:
        return "partage introuvable sur le serveur (vérifiez son nom exact)"
    if "host is down" in low or "no route" in low or "error(112)" in low or "error(113)" in low:
        return "serveur injoignable"
    if "wrong fs type" in low or "unknown filesystem" in low or "bad option" in low:
        return "outil de montage absent : relancez install.sh (paquets cifs-utils et nfs-common)"
    if "error(95)" in low or "operation not supported" in low:
        return "version SMB refusée par le serveur : choisissez-en une autre"
    last = [l for l in text.strip().splitlines() if l.strip()]
    return last[-1][:300] if last else "échec du montage"


def _read(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, data, mode, keep_owner=False):
    st = os.stat(path) if keep_owner and os.path.exists(path) else None
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, mode)
    if st is not None:
        try:
            os.chown(tmp, st.st_uid, st.st_gid)
        except OSError:
            pass
    os.replace(tmp, path)


def main(argv):
    if "--appliquer" not in argv:
        print("usage : python3 -m luciole.shares --appliquer [dossier des données]")
        return 2
    data_dir = next((a for a in argv[1:] if not a.startswith("--")), "/var/lib/luciole")
    st = apply(data_dir)
    for k, v in st.items():
        print("%s : %s %s" % (k, v.get("state"), v.get("message") or ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
