"""Gestionnaire de fichiers de la page /fichiers (remix 45).

On n'y voit que :
  - les partages montés (/mnt/luciole/<nom>) et les dossiers de Luciole (téléchargements, enregistrements,
    films et séries gardés) : parcourir, télécharger, lire, renommer, déplacer, nouveau dossier, supprimer, envoyer ;
  - le dossier de travail du serveur (/var/lib/luciole) en lecture seule, sans la base de données, sans la
    configuration ni les identifiants (partages, jetons…).
Jamais /etc/luciole. Tout chemin est résolu (liens compris) et doit rester dans sa racine.
Un code à 4 chiffres (ou plus) protège la page ; il est choisi à la première visite et gardé haché.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import threading
import time

from . import downloads, shares


class ApiError(Exception):          # remplacée au chargement par celle du serveur (server.py), pour les réponses HTTP
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status

HIDE = re.compile(r"^(\..*|@eaDir|#recycle|#snapshot|lost\+found|Thumbs\.db|desktop\.ini)$", re.I)
SECRET = re.compile(r"(\.db(-wal|-shm|-journal)?|\.json|\.lock|\.conf|\.cfg|\.ini|\.toml|\.ya?ml|\.key|\.pem|\.crt"
                    r"|\.env|\.secret|\.token|\.sqlite\d?)$|token|jeton|secret|passw|cred|demande|etat", re.I)
DATA_HIDDEN_DIRS = {"partages"}          # identifiants des partages
SESSION_DAYS = 30
MAX_TRIES, LOCK_SECS = 5, 300


class Files:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.tries = []                   # moments des codes faux récents

    # ---------- code et sessions ----------
    def _db(self):
        return self.app.db

    def has_code(self):
        return bool(downloads.get_meta(self._db(), "files_code"))

    @staticmethod
    def _hash(code, salt):
        return hashlib.pbkdf2_hmac("sha256", code.encode(), salt.encode(), 120000).hex()

    def _new_session(self):
        tok = secrets.token_urlsafe(24)
        db = self._db()
        with self.lock:
            sess = json.loads(downloads.get_meta(db, "files_sessions", "{}") or "{}")
            now = time.time()
            sess = {k: v for k, v in sess.items() if v > now}
            sess[hashlib.sha256(tok.encode()).hexdigest()] = now + SESSION_DAYS * 86400
            downloads.set_meta(db, "files_sessions", json.dumps(sess))
        return tok

    def check(self, tok):
        if not tok:
            raise ApiError(401, "code demandé")
        sess = json.loads(downloads.get_meta(self._db(), "files_sessions", "{}") or "{}")
        if sess.get(hashlib.sha256(tok.encode()).hexdigest(), 0) < time.time():
            raise ApiError(401, "code demandé")

    def set_code(self, code, tok=None):
        code = str(code or "").strip()
        if not re.fullmatch(r"\d{4,8}", code):
            raise ApiError(400, "le code doit faire de 4 à 8 chiffres")
        if self.has_code():
            self.check(tok)                       # changer le code : il faut déjà être entré
        salt = secrets.token_hex(8)
        downloads.set_meta(self._db(), "files_code", salt + "$" + self._hash(code, salt))
        downloads.set_meta(self._db(), "files_sessions", "{}")   # les autres navigateurs devront le retaper
        return self._new_session()

    def login(self, code):
        now = time.time()
        self.tries = [t for t in self.tries if now - t < LOCK_SECS]
        if len(self.tries) >= MAX_TRIES:
            raise ApiError(429, "trop d'essais : réessayez dans 5 minutes")
        stored = downloads.get_meta(self._db(), "files_code")
        if not stored:
            raise ApiError(400, "aucun code choisi")
        salt, h = stored.split("$", 1)
        if not secrets.compare_digest(self._hash(str(code or ""), salt), h):
            self.tries.append(now)
            raise ApiError(403, "code incorrect")
        self.tries = []
        return self._new_session()

    # ---------- racines ----------
    def roots(self):
        out, seen = [], set()

        def add(rid, label, path, kind, ro=False):
            if not path:
                return
            real = os.path.realpath(path)
            if real in seen or not os.path.isdir(real):
                return
            seen.add(real)
            out.append({"id": rid, "label": label, "path": real, "kind": kind, "ro": ro})

        db = self._db()
        for key, label in (("dl_dir", "Téléchargements"), ("rec_dir", "Enregistrements"),
                           ("keep_movies", "Films gardés"), ("keep_series", "Séries gardées")):
            try:
                add(key, label, downloads.get_dir(db, key, raw=True), "luciole")
            except Exception:
                pass
        data = self.app.cfg["server"]["data_dir"]
        try:
            for s in shares.load(data)["shares"]:
                if s.get("mounted"):
                    add("share:" + s["name"], s["name"], s["path"], "share")
        except Exception:
            pass
        if os.path.isdir(shares.MOUNT_BASE):                     # montages faits à la main sous /mnt/luciole
            for n in sorted(os.listdir(shares.MOUNT_BASE)):
                p = os.path.join(shares.MOUNT_BASE, n)
                if os.path.ismount(p):
                    add("share:" + n, n, p, "share")
        add("data", "Dossier du serveur Luciole", data, "data", ro=True)
        return out

    def _root(self, rid):
        for r in self.roots():
            if r["id"] == rid:
                return r
        raise ApiError(404, "dossier inconnu")

    def resolve(self, rid, rel, must_exist=True):
        r = self._root(rid)
        rel = (rel or "").strip("/")
        parts = [p for p in rel.split("/") if p]
        for p in parts:
            if p in (".", "..") or HIDE.match(p) or self._secret(r, p, parts):
                raise ApiError(403, "accès refusé")
        full = os.path.realpath(os.path.join(r["path"], *parts))
        if full != r["path"] and not full.startswith(r["path"] + os.sep):
            raise ApiError(403, "accès refusé")
        if must_exist and not os.path.exists(full):
            raise ApiError(404, "introuvable")
        return r, full, "/".join(parts)

    @staticmethod
    def _secret(root, name, parts=()):
        if root["kind"] != "data":
            return False
        if parts and parts[0] in DATA_HIDDEN_DIRS:
            return True
        return name in DATA_HIDDEN_DIRS or bool(SECRET.search(name))

    @staticmethod
    def _writable(r):
        if r["ro"]:
            raise ApiError(403, "ce dossier est en lecture seule")

    # ---------- lecture ----------
    def listing(self, rid, rel):
        r, full, rel = self.resolve(rid, rel)
        if not os.path.isdir(full):
            raise ApiError(400, "ce n'est pas un dossier")
        items = []
        with os.scandir(full) as it:
            for e in it:
                if HIDE.match(e.name) or self._secret(r, e.name, rel.split("/") if rel else [e.name]):
                    continue
                try:
                    st = e.stat()
                    isdir = e.is_dir()
                except OSError:
                    continue
                items.append({"name": e.name, "dir": isdir, "size": 0 if isdir else st.st_size, "mtime": int(st.st_mtime)})
        items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
        try:
            du = shutil.disk_usage(full)
            free = {"free": du.free, "total": du.total}
        except OSError:
            free = None
        return {"root": {k: r[k] for k in ("id", "label", "kind", "ro")}, "path": rel, "items": items, "disk": free}

    def file_path(self, rid, rel):
        r, full, rel = self.resolve(rid, rel)
        if not os.path.isfile(full):
            raise ApiError(404, "introuvable")
        return full

    # ---------- changements ----------
    @staticmethod
    def _name(name):
        name = (name or "").strip()
        if not name or name in (".", "..") or "/" in name or "\0" in name or len(name) > 240 or HIDE.match(name):
            raise ApiError(400, "nom invalide")
        return name

    def mkdir(self, rid, rel, name):
        r, full, _ = self.resolve(rid, rel)
        self._writable(r)
        target = os.path.join(full, self._name(name))
        if os.path.exists(target):
            raise ApiError(409, "ce nom existe déjà")
        os.mkdir(target)
        return {"ok": True}

    def rename(self, rid, rel, name):
        r, full, relp = self.resolve(rid, rel)
        self._writable(r)
        if not relp:
            raise ApiError(400, "impossible de renommer la racine")
        target = os.path.join(os.path.dirname(full), self._name(name))
        if os.path.exists(target):
            raise ApiError(409, "ce nom existe déjà")
        os.rename(full, target)
        return {"ok": True}

    def move(self, rid, rel, to_rid, to_rel):
        r, full, relp = self.resolve(rid, rel)
        r2, dest_dir, _ = self.resolve(to_rid, to_rel)
        self._writable(r); self._writable(r2)
        if not relp:
            raise ApiError(400, "impossible de déplacer la racine")
        if not os.path.isdir(dest_dir):
            raise ApiError(400, "la destination n'est pas un dossier")
        target = os.path.join(dest_dir, os.path.basename(full))
        if os.path.exists(target):
            raise ApiError(409, "un élément du même nom existe déjà dans la destination")
        if os.path.isdir(full) and (dest_dir + os.sep).startswith(full + os.sep):
            raise ApiError(400, "impossible de déplacer un dossier dans lui-même")
        shutil.move(full, target)                 # même disque : immédiat ; sinon copie puis suppression
        return {"ok": True}

    def delete(self, rid, rel):
        r, full, relp = self.resolve(rid, rel)
        self._writable(r)
        if not relp:
            raise ApiError(400, "impossible de supprimer la racine")
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
        else:
            os.remove(full)
        return {"ok": True}

    def upload_target(self, rid, rel, name):
        r, full, _ = self.resolve(rid, rel)
        self._writable(r)
        if not os.path.isdir(full):
            raise ApiError(400, "la destination n'est pas un dossier")
        target = os.path.join(full, self._name(name))
        if os.path.exists(target):
            raise ApiError(409, "un fichier du même nom existe déjà")
        return target


    # ---------- renommage en groupe (aperçu, puis application des lignes cochées) ----------
    BULK_MAX = 5000

    @classmethod
    def bulk_name(cls, name, opts, isdir=False):
        """Nouveau nom ; pour un fichier, l'extension (.mkv, .jpg…) reste intacte sauf si keep_ext vaut false."""
        if not isdir and opts.get("keep_ext", True):
            stem, ext = os.path.splitext(name)
            if stem and ext:
                n = cls._bulk(stem, opts).rstrip()
                return n + ext if n else ""
        return cls._bulk(name, opts)

    @staticmethod
    def _bulk(name, opts):
        if opts.get("mode") == "tags":
            n = re.sub(r"\s*\{[^}]*\}", "", name)           # « Film (2002) {tmdb-170}-poster.jpg » → « Film (2002)-poster.jpg »
        else:
            find, repl = opts.get("find") or "", opts.get("repl") or ""
            if not find:
                return name
            flags = 0 if opts.get("case") else re.I
            try:
                pat = re.compile(find if opts.get("regex") else re.escape(find), flags)
                n = pat.sub(repl if opts.get("regex") else repl.replace("\\", "\\\\"), name)
            except (re.error, IndexError) as e:
                raise ApiError(400, "expression invalide : %s" % e)
        n = re.sub(r"\s{2,}", " ", n).strip()
        n = re.sub(r"\s+(\.[A-Za-z0-9]{1,5})$", r"\1", n)   # pas d'espace avant l'extension
        return n

    def bulk_preview(self, rid, rel, opts):
        r, full, relp = self.resolve(rid, rel)
        self._writable(r)
        if not os.path.isdir(full):
            raise ApiError(400, "ce n'est pas un dossier")
        want_dirs, want_files, rec = opts.get("dirs", True), opts.get("files", True), opts.get("recursive", True)
        out = []

        def walk(d, drel):
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name.lower())
            except OSError:
                return
            for e in entries:
                if HIDE.match(e.name):
                    continue
                erel = (drel + "/" if drel else "") + e.name
                isdir = e.is_dir(follow_symlinks=False)
                if isdir and rec:
                    walk(e.path, erel)
                if (isdir and want_dirs) or (not isdir and want_files):
                    n = self.bulk_name(e.name, opts, isdir)
                    if n != e.name:
                        bad = "" if n and "/" not in n and n not in (".", "..") else "nom vide ou invalide"
                        if not bad and os.path.exists(os.path.join(d, n)) and n.lower() != e.name.lower():
                            bad = "existe déjà"
                        out.append({"path": erel, "name": e.name, "new": n, "dir": isdir, "problem": bad})
                if len(out) >= self.BULK_MAX:
                    return
        walk(full, relp)
        # deux éléments qui prendraient le même nom dans le même dossier
        seen = {}
        for it in out:
            k = (os.path.dirname(it["path"]), it["new"].lower())
            if k in seen and not it["problem"]:
                it["problem"] = "même nom qu'un autre"
            seen[k] = 1
        return {"items": out, "truncated": len(out) >= self.BULK_MAX}

    def bulk_apply(self, rid, items):
        r = self._root(rid)
        self._writable(r)
        done, errors = 0, []
        # le plus profond d'abord : renommer un dossier ne casse pas les chemins de son contenu
        for it in sorted(items or [], key=lambda x: -str(x.get("path", "")).count("/")):
            try:
                _, full, relp = self.resolve(rid, it.get("path"))
                if not relp:
                    continue
                n = self._name(it.get("new"))
                target = os.path.join(os.path.dirname(full), n)
                if os.path.exists(target) and n.lower() != os.path.basename(full).lower():
                    raise ApiError(409, "existe déjà")
                os.rename(full, target)
                done += 1
            except (ApiError, OSError) as e:
                errors.append({"path": it.get("path"), "error": str(e)})
        return {"renamed": done, "errors": errors[:50]}
