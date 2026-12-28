"""Téléchargements sur le serveur et enregistrements de programmes TV.

Tout se passe sur le serveur, jamais sur le téléviseur.

Une connexion par abonnement : un fournisseur coupe le flux en trop. Luciole tient donc le compte
de ce qui occupe chaque abonnement (Busy) :
  - une lecture sur la TV (signalée par /api/play puis un battement toutes les minutes) ;
  - une lecture dans la page web (le relais du serveur) ;
  - un enregistrement en direct.
Un téléchargement s'efface devant une lecture : il s'arrête, garde ce qu'il a déjà reçu, et reprend
au même octet quand l'abonnement est libre (en-tête Range ; sinon il recommence). Un fournisseur met
souvent quelques secondes à libérer la connexion : une connexion refusée juste après une lecture
remet le téléchargement en attente au lieu de le mettre en erreur.

Les fichiers en cours vivent dans <dossier>/.luciole/ et ne prennent leur nom définitif qu'une fois
complets :
  Films/<Titre (Année)>/<Titre (Année)>.mkv
  Séries/<Série>/Saison 01/<Série> - S01E02 - <Titre>.mkv
  Enregistrements/<Chaîne>/<Programme> - 2026-11-28 20h55.mkv

Enregistrer un programme :
  - « direct » : ffmpeg recopie le flux de la chaîne (sans réencodage) de quelques minutes avant le
    début à quelques minutes après la fin ; l'abonnement est occupé pendant ce temps, mais la chaîne
    se regarde depuis l'enregistrement en cours (une seule connexion) ;
  - « replay » (chaînes qui en ont un) : après la diffusion, le programme est récupéré depuis le replay,
    comme un téléchargement — rien n'est bloqué pendant l'émission. Interrompu, il reprend à la minute
    atteinte. Une émission passée se récupère de la même façon, tout de suite.
À la fin, l'enregistrement est rangé en MKV (sans réencodage), coupé juste avant la première image
complète : VLC et les autres lecteurs l'ouvrent proprement et peuvent y avancer.

« Regarder et garder » : le serveur télécharge le film pendant que la TV (ou la page web) le lit
depuis le serveur. Le téléchargement suit la lecture : un saut en avant fait chercher ce passage en
premier (fichier à trous, morceaux reçus notés dans `ranges`). Ensuite : Garder (rangé dans la
bibliothèque), Supprimer, ou « À trier » (effacé au bout de 30 jours).
"""
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import UA, ua_for, backups, relay
from .common import connect, now, to_int

log = logging.getLogger("luciole.downloads")

TMP = ".luciole"
SORT_DIR = "À trier"
DL_KEY, REC_KEY = "dl_dir", "rec_dir"
KEEP_MOVIES, KEEP_SERIES = "keep_movies", "keep_series"
WINDOW_KEY, REC_FMT_KEY = "dl_window", "rec_format"
SORT_DAYS = 30
CHUNK = 512 * 1024
BEAT = 150                 # une lecture sur la TV occupe l'abonnement tant qu'elle bat (toutes les 60 s)
GRACE = 90                 # après une lecture, une connexion refusée est sans doute encore tenue par le fournisseur
REFUSED = (401, 403, 404, 405, 429, 456, 458, 503, 509, 512, 513)


def get_meta(db, key, default=""):
    r = db.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
    return r["v"] if r and r["v"] is not None and r["v"] != "" else default


def set_meta(db, key, value):
    with db:
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, "" if value is None else str(value)))


def get_dir(db, key, raw=False):
    """Le dossier choisi ; sans dossier d'enregistrements, celui des téléchargements (sauf raw).
    Sans dossier « films gardés » / « séries gardées » : Films / Séries du dossier des téléchargements."""
    v = get_meta(db, key)
    if not v and not raw:
        if key == REC_KEY:
            return get_dir(db, DL_KEY)
        if key in (KEEP_MOVIES, KEEP_SERIES):
            d = get_dir(db, DL_KEY)
            return os.path.join(d, "Films" if key == KEEP_MOVIES else "Séries") if d else ""
    return v


def set_dir(db, key, path):
    set_meta(db, key, path or "")


def check_dir(path):
    """Le dossier existe-t-il et Luciole peut-il y écrire ? (message en clair sinon)"""
    if not path:
        return "aucun dossier choisi"
    if not os.path.isdir(path):
        return "dossier introuvable sur le serveur : " + path
    try:
        os.makedirs(os.path.join(path, TMP), exist_ok=True)
        probe = os.path.join(path, TMP, ".essai-%d-%d" % (os.getpid(), threading.get_ident()))  # appels simultanés
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
    except OSError as e:
        return "Luciole ne peut pas écrire dans ce dossier : %s" % (e.strerror or e)
    return ""


def safe(name, limit=120):
    """Un nom de fichier propre pour Windows, macOS et le NAS."""
    name = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', " ", str(name or "")).strip(" .")
    name = re.sub(r"\s{2,}", " ", name)
    return (name[:limit].rstrip(" .") or "Sans titre")


def strip_prefix(name):
    """« FR | Drive (2011) » → « Drive (2011) » ; les étiquettes [MULTI] et 4K partent aussi."""
    n = re.sub(r"^\s*[\[(|]?\s*[A-Za-z]{2,4}\s*[\])|:]\s*-?\s*", "", str(name or ""))
    n = re.sub(r"\s*[\[(](multi|vff|vfq|vostfr|vf|4k|uhd|fhd|hd|sd|hdr)[\])]\s*", " ", n, flags=re.I)
    return n.strip() or str(name or "")


def remote_size(url, timeout=8):
    """Taille exacte d'un fichier chez le fournisseur (lecture d'un seul octet). 0 si inconnue."""
    if not url.startswith(("http://", "https://")):
        try:
            return os.path.getsize(url)
        except OSError:
            return 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": ua_for(url), "Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            cr = r.headers.get("Content-Range") or ""
            if "/" in cr:
                return to_int(cr.rsplit("/", 1)[1])
            return to_int(r.headers.get("Content-Length")) if r.status == 200 else 0
    except (OSError, urllib.error.URLError, ValueError):
        return 0


# ---------------------------------------------------------------- plage horaire
def parse_window(text):
    """« 01:00-07:00 » → (60, 420) en minutes ; None sans plage."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", text or "")
    if not m:
        return None
    a, b = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
    if a == b or a >= 1440 or b > 1440:
        return None
    return a, b


def in_window(win, t=None):
    if not win:
        return True
    lt = time.localtime(t or time.time())
    m = lt.tm_hour * 60 + lt.tm_min
    a, b = win
    return a <= m < b if a < b else (m >= a or m < b)      # 23:00-06:00 passe minuit


def window_label(win):
    return "%02d:%02d–%02d:%02d" % (win[0] // 60, win[0] % 60, win[1] // 60 % 24, win[1] % 60) if win else ""


# ---------------------------------------------------------------- morceaux reçus (Regarder et garder)
def merge(ranges, a, b):
    """Ajoute [a, b[ à une liste triée de morceaux, en fusionnant ce qui se touche."""
    out, placed = [], False
    for x, y in ranges:
        if y < a:
            out.append([x, y])
        elif b < x:
            if not placed:
                out.append([a, b])
                placed = True
            out.append([x, y])
        else:
            a, b = min(a, x), max(b, y)
    if not placed:
        out.append([a, b])
    out.sort()
    return out


def covered_until(ranges, pos):
    """Fin du morceau qui contient pos (pos lui-même s'il n'est pas reçu)."""
    for x, y in ranges:
        if x <= pos < y:
            return y
    return pos


def next_gap(ranges, pos, total):
    """Premier octet manquant à partir de pos (puis depuis le début) ; None si tout est reçu."""
    for start in (pos, 0):
        p = start
        for x, y in ranges:
            if y <= p:
                continue
            if x > p:
                return p
            p = y
        if p < total:
            return p
    return None


# ---------------------------------------------------------------- MKV propre
def first_keyframe(path):
    """Secondes entre le début du fichier et la première image complète (0 si inconnu)."""
    try:
        st = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", path],
                            capture_output=True, timeout=60).stdout.decode().strip()
        kf = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
                             "-show_entries", "frame=pts_time", "-read_intervals", "%+30", "-of", "csv=p=0", path],
                            capture_output=True, timeout=120).stdout.decode().split()
        first = next((float(x.strip(",")) for x in kf if re.match(r"^-?\d+(\.\d+)?,?$", x)), None)
        if first is None or not st or st == "N/A":
            return 0.0
        return max(0.0, first - float(st))
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0


def to_mkv(src, dst):
    """Recopie src (MPEG-TS) en MKV sans réencodage, à partir de la première image complète.
    Si le son ne passe pas tel quel dans un MKV, il est converti en AAC (la vidéo jamais). True si réussi."""
    ss = first_keyframe(src)
    tmp = dst + ".tmp.mkv"
    base = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    if ss > 0.05:
        base += ["-ss", "%.3f" % ss]
    base += ["-fflags", "+genpts+discardcorrupt", "-i", src, "-map", "0:v?", "-map", "0:a?"]
    for codecs in (["-c", "copy"], ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]):
        try:
            r = subprocess.run(base + codecs + ["-avoid_negative_ts", "make_zero", "-f", "matroska", tmp],
                               capture_output=True, timeout=3600)
        except (OSError, subprocess.SubprocessError):
            break
        if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0.5 * os.path.getsize(src):
            os.replace(tmp, dst)
            return True
        log.info("MKV : %s", (r.stderr or b"").decode("utf-8", "replace").strip()[-300:])
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False


def finish_rec(part, final, fmt):
    """Range un enregistrement terminé : MKV propre (par défaut) ou le .ts tel quel. Renvoie le chemin final."""
    os.makedirs(os.path.dirname(final), exist_ok=True)
    stem = os.path.splitext(final)[0]
    if fmt != "ts":
        dst = stem + ".mkv"
        if os.path.exists(dst):
            dst = "%s (%d).mkv" % (stem, int(time.time()) % 100000)
        if to_mkv(part, dst):
            try:
                os.remove(part)
            except OSError:
                pass
            return dst
    dst = stem + ".ts"
    if os.path.exists(dst):
        dst = "%s (%d).ts" % (stem, int(time.time()) % 100000)
    shutil.move(part, dst)
    return dst


def seg_duration(path, default=0.0):
    """Durée d'un morceau MPEG-TS déjà écrit (secondes)."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, timeout=60).stdout.decode().strip()
        return float(out) if out and out != "N/A" else default
    except (OSError, subprocess.SubprocessError, ValueError):
        return default


def last_line(path):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 2000))
            lines = f.read().decode("utf-8", "replace").strip().splitlines()
        return hide_urls(lines[-1])[:200] if lines else ""
    except OSError:
        return ""


def hide_urls(text):
    """Les adresses de flux contiennent les identifiants de l'abonnement : jamais dans un journal ni une page."""
    return re.sub(r"[a-zA-Z][\w+.-]*://\S+?(?=[\s'\"]|\.?$)", "<flux>", text)


class Busy:
    """Ce qui occupe chaque abonnement."""

    def __init__(self):
        self.lock = threading.Lock()
        self.until = {}            # src -> fin de la lecture TV (battements)
        self.recording = {}        # src -> nombre d'enregistrements en direct
        self.freed = {}            # src -> moment où une lecture ou un téléchargement a lâché la connexion
        self.rec_freed = {}        # src -> fin d'un enregistrement : seule attente imposée à la lecture TV qui suit

    def mark(self, src, secs=BEAT):
        if src is None:
            return
        with self.lock:
            self.until[src] = max(self.until.get(src, 0), time.time() + secs)

    def release(self, src):
        with self.lock:
            if self.until.pop(src, None):
                self.freed[src] = time.time()

    def rec(self, src, delta):
        with self.lock:
            self.recording[src] = max(0, self.recording.get(src, 0) + delta)
            if not self.recording[src]:
                self.freed[src] = self.rec_freed[src] = time.time()

    def just_freed(self, src):
        return time.time() - self.freed.get(src, 0) < GRACE

    def rec_just_ended(self, src, secs=30):
        """Un enregistrement vient de lâcher la connexion (pas la TV elle-même en zappant)."""
        return time.time() - self.rec_freed.get(src, 0) < secs

    def why(self, src):
        """Pourquoi l'abonnement est occupé ('' s'il est libre)."""
        if src is None:
            return ""
        with self.lock:
            if self.recording.get(src):
                return "enregistrement en cours"
            if self.until.get(src, 0) > time.time():
                return "lecture en cours sur la TV"
        if src in relay._current:
            return "lecture en cours dans la page web"
        return ""


class Manager:
    """La file des téléchargements (un à la fois) et le programmateur des enregistrements."""

    def __init__(self, app):
        self.app = app
        self.cfg = app.cfg
        self.busy = Busy()
        self.speed = {}            # id -> octets/s
        self.secs = {}             # id -> secondes reçues (replay en cours)
        self.stop_flags = {}       # id -> raison d'arrêt demandée ('pause', 'annule', 'occupe', 'cede')
        self.current = None
        self.current_src = None
        self.current_watch = False
        self.rec_procs = {}        # id d'enregistrement -> (processus ffmpeg, .ts en cours, nom final, abonnement)
        self.lock = threading.Lock()
        self.ranges = {}           # id -> morceaux reçus (Regarder et garder)
        self.want = {}             # id -> octet demandé par la lecture
        self.wake = threading.Event()
        self.alive = True
        self.last_purge = 0
        self.finishing = set()     # enregistrements en cours de rangement (MKV)
        for target in (self._downloads, self._recordings):
            threading.Thread(target=target, daemon=True).start()

    def claim(self, src, wait=4.0):
        """Une lecture va commencer sur cet abonnement : le téléchargement en cours dessus s'arrête d'abord,
        puis on attend que le fournisseur ait vraiment libéré la connexion. True si un téléchargement a cédé."""
        if src is None:
            return False
        self.busy.mark(src)
        if self.current is None or self.current_src != src:
            return False
        t = time.time()
        while self.current is not None and self.current_src == src and time.time() - t < wait:
            time.sleep(0.1)
        self.app.wait_slot(src, 20)
        return True

    # ------------------------------------------------------------ file d'attente
    def add(self, db, job):
        """job : kind, ref, series, season, episode, ext, title, dest (relatif au dossier), src, size, start, stop, chan,
        watch (Regarder et garder)"""
        same = db.execute("SELECT id, watch FROM download WHERE kind=? AND ref=? AND COALESCE(start,0)=? "
                          "AND state NOT IN ('fini','annule','erreur')",
                          (job["kind"], job["ref"], job.get("start") or 0)).fetchone()
        if same and (same["watch"] or not job.get("watch")):
            return same["id"]
        with db:
            if same:                                   # un téléchargement ordinaire du même titre devient « Regarder et garder »
                db.execute("UPDATE download SET state='annule' WHERE id=?", (same["id"],))
                self.stop_flags[same["id"]] = "annule"
            cur = db.execute(
                "INSERT INTO download(kind, ref, series, season, episode, ext, title, dest, size, done, state, added, src, "
                "start, stop, chan, watch, force, sort_until) VALUES (?,?,?,?,?,?,?,?,?,0,'attente',?,?,?,?,?,?,?,?)",
                (job["kind"], job["ref"], job.get("series"), job.get("season"), job.get("episode"), job.get("ext") or "",
                 job["title"], job["dest"], job.get("size") or 0, now(), job.get("src"), job.get("start"), job.get("stop"),
                 job.get("chan"), 1 if job.get("watch") else 0, 1 if job.get("watch") or job.get("force") else 0,
                 now() + SORT_DAYS * 86400 if job.get("watch") else None))
        jid = cur.lastrowid
        if job.get("watch") and self.current is not None and not self.current_watch:
            self.stop_flags[self.current] = "cede"     # la lecture passe avant le téléchargement en cours
        self.wake.set()
        return jid

    def action(self, db, job_id, act):
        row = db.execute("SELECT * FROM download WHERE id=?", (job_id,)).fetchone()
        if not row:
            return False
        if act == "pause" and row["state"] in ("attente", "encours"):
            self.stop_flags[job_id] = "pause"
            with db:
                db.execute("UPDATE download SET state='pause', reason='' WHERE id=?", (job_id,))
        elif act == "resume" and row["state"] in ("pause", "erreur"):
            with db:
                db.execute("UPDATE download SET state='attente', error='', reason='', tries=0 WHERE id=?", (job_id,))
        elif act == "now" and row["state"] in ("attente", "pause", "erreur"):
            with db:
                db.execute("UPDATE download SET state='attente', force=1, error='', reason='', tries=0 WHERE id=?", (job_id,))
        elif act == "cancel" and row["state"] not in ("fini",):
            self.stop_flags[job_id] = "annule"
            with db:
                db.execute("UPDATE download SET state='annule' WHERE id=?", (job_id,))
            self._drop_part(db, row)
        elif act == "remove" and row["state"] in ("fini", "annule", "erreur") and not (row["watch"] and row["keep"] in ("", "trier")
                                                                                     and row["state"] == "fini"):
            with db:
                db.execute("DELETE FROM download WHERE id=?", (job_id,))
        elif act == "clear":
            with db:
                db.execute("DELETE FROM download WHERE state='annule' OR (state='fini' AND NOT (watch=1 AND keep IN ('','trier')))")
        elif act in ("keep", "discard", "later") and row["watch"]:
            self.decide(db, row, act)
        self.wake.set()
        return True

    # ------------------------------------------------------------ Regarder et garder : la décision
    def watch_path(self, db, row):
        """Où est le fichier d'un « Regarder et garder » en ce moment."""
        if row["state"] == "fini" and row["keep"] in ("trier", "garde") and row["dest"] and os.path.isabs(row["dest"]):
            return row["dest"]
        return self._part(get_dir(db, DL_KEY), row)

    def decide(self, db, row, act):
        if act == "discard":
            self.stop_flags[row["id"]] = "annule"
            path = self.watch_path(db, row)
            with db:
                db.execute("UPDATE download SET state='annule', keep='supprime' WHERE id=?", (row["id"],))
            for p in (path, self._part(get_dir(db, DL_KEY), row)):
                try:
                    os.remove(p)
                except OSError:
                    pass
            self.ranges.pop(row["id"], None)
            return
        if act == "later":
            with db:
                db.execute("UPDATE download SET keep='trier' WHERE id=? AND keep IN ('', 'trier')", (row["id"],))
            if row["state"] == "fini":
                self._place(db, dict(row, keep="trier"))
            return
        with db:                                        # garder
            db.execute("UPDATE download SET keep='garder' WHERE id=?", (row["id"],))
        if row["state"] == "fini":
            self._place(db, dict(row, keep="garder"))
        elif row["state"] in ("pause", "erreur"):
            self.action(db, row["id"], "now")           # on finit de le télécharger

    def _place(self, db, row):
        """Déplace un « Regarder et garder » terminé : dans la bibliothèque (garder) ou dans « À trier »."""
        src = self.watch_path(db, row)
        if not os.path.exists(src):
            return
        if row["keep"] == "garder":
            # dest : Films/<Titre>/<Titre>.mkv ou Séries/<Série>/Saison 01/… (ou le chemin dans « À trier »)
            final = self._library_path(db, row)
            state = "garde"
        else:
            final = os.path.join(get_dir(db, DL_KEY), SORT_DIR, os.path.basename(row["dest"] or src))
            state = "trier"
        if os.path.abspath(final) == os.path.abspath(src):
            return
        os.makedirs(os.path.dirname(final), exist_ok=True)
        if os.path.exists(final):
            if os.path.getsize(final) == os.path.getsize(src):
                os.remove(src)                        # déjà rangé, identique : pas de doublon
                with db:
                    db.execute("UPDATE download SET dest=?, keep=? WHERE id=?", (final, state, row["id"]))
                return
            stem, ext = os.path.splitext(final)
            final = "%s (%d)%s" % (stem, row["id"], ext)
        try:
            shutil.move(src, final)                   # même partage : instantané
        except OSError as e:
            log.warning("rangement de %s : %s", src, e)
            return
        with db:
            db.execute("UPDATE download SET dest=?, keep=? WHERE id=?", (final, state, row["id"]))
        log.info("regarder et garder %s : %s", row["id"], "gardé dans " + os.path.dirname(final) if state == "garde" else "à trier")
        if state == "garde":
            self.app.after_download(final)

    def _purge(self, db):
        """« À trier » : ce qui n'a pas été décidé en 30 jours est effacé."""
        if time.time() - self.last_purge < 600:
            return
        self.last_purge = time.time()
        for row in db.execute("SELECT * FROM download WHERE watch=1 AND keep IN ('', 'trier') AND sort_until < ? "
                              "AND state IN ('fini', 'pause', 'erreur', 'attente')", (now(),)).fetchall():
            log.info("À trier : %s effacé après %d jours", row["title"], SORT_DAYS)
            self.decide(db, row, "discard")

    # ------------------------------------------------------------ fichiers
    def _part(self, base, row):
        return os.path.join(base, TMP, "%d.part" % row["id"])

    def _drop_part(self, db, row):
        base = get_dir(db, REC_KEY if row["kind"] == "replay" else DL_KEY)
        part = self._part(base, row)
        for p in (part, part + ".log", part + ".prog"):
            try:
                os.remove(p)
            except OSError:
                pass
        shutil.rmtree(part + ".d", ignore_errors=True)

    # ------------------------------------------------------------ le fil des téléchargements
    def _downloads(self):
        db = connect(self.cfg)
        while self.alive:
            self.wake.wait(5)
            self.wake.clear()
            try:
                self._purge(db)
                win = parse_window(get_meta(db, WINDOW_KEY))
                rows = db.execute("SELECT * FROM download WHERE state IN ('attente','encours') ORDER BY "
                                  "watch DESC, (state='encours') DESC, id").fetchall()
                for row in rows:
                    why = self.busy.why(row["src"])
                    if not why and win and not row["force"] and row["kind"] != "replay" and not in_window(win):
                        why = "plage horaire " + window_label(win)
                    if not why and row["reason"] == "connexion pas encore libérée" and time.time() - (row["finished"] or 0) < 15:
                        why = row["reason"]                # on laisse au fournisseur le temps de fermer
                    if why:
                        if row["reason"] != why or row["state"] != "attente":
                            with db:
                                db.execute("UPDATE download SET state='attente', reason=? WHERE id=?", (why, row["id"]))
                        continue
                    self._run(db, row)
                    self.wake.set()            # au suivant, sans attendre
                    break
            except Exception:                  # le fil ne doit jamais mourir
                log.exception("téléchargements")
                time.sleep(5)

    def _run(self, db, row):
        base = get_dir(db, REC_KEY if row["kind"] == "replay" else DL_KEY)
        err = check_dir(base)
        if err:
            with db:
                db.execute("UPDATE download SET state='erreur', error=? WHERE id=?", (err, row["id"]))
            return
        if self.busy.just_freed(row["src"]):
            self.app.wait_slot(row["src"], 20)         # une lecture vient de s'arrêter : le fournisseur la ferme encore
        with db:
            db.execute("UPDATE download SET state='encours', reason='', error='' WHERE id=?", (row["id"],))
        log.info("téléchargement %s : %s%s", row["id"], row["title"], " (regarder et garder)" if row["watch"] else "")
        self.current, self.current_src, self.current_watch = row["id"], row["src"], bool(row["watch"])
        self.stop_flags.pop(row["id"], None)
        part = self._part(base, row)
        ok = None
        try:
            if row["kind"] == "replay":
                ok = self._replay(db, row, part)
            else:
                t = self.app.relay_target(self._query(row))
                ok = (self._http_ranges if row["watch"] else self._http)(db, row, t["input"], part)
        except urllib.error.HTTPError as e:
            ok = self._refused(db, row, "le fournisseur refuse (code %d)" % e.code, e.code in REFUSED)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            ok = self._refused(db, row, "fournisseur injoignable : %s" % getattr(e, "reason", e), True)
        except Exception as e:                       # disque plein, adresse introuvable…
            log.warning("téléchargement %s : %s", row["id"], e)
            with db:
                db.execute("UPDATE download SET state='erreur', error=? WHERE id=?", (str(e)[:300], row["id"]))
            ok = None
        finally:
            self.current = self.current_src = None
            self.current_watch = False
            self.speed.pop(row["id"], None)
            self.secs.pop(row["id"], None)
        if ok:
            self._done(db, row, base, part)
        elif ok is False:
            flag = self.stop_flags.pop(row["id"], "")
            log.info("téléchargement %s interrompu (%s)", row["id"], {"occupe": "abonnement occupé", "cede": "lecture prioritaire",
                                                                       "pause": "pause", "annule": "annulé"}.get(flag, flag or "arrêt"))
            if flag in ("occupe", "cede"):
                with db:
                    db.execute("UPDATE download SET state='attente', reason=? WHERE id=?",
                               ("" if flag == "cede" else (self.busy.why(row["src"]) or "connexion occupée"), row["id"]))

    def _query(self, row):
        q = {"kind": row["kind"], "id": str(row["ref"]), "_dl": "1", "preview": "1"}
        if row["kind"] == "episode":
            q.update({"series": str(row["series"] or ""), "ext": row["ext"] or ""})
        return q

    def _refused(self, db, row, msg, temporary):
        """Connexion refusée : juste après une lecture, c'est le fournisseur qui n'a pas encore fermé ;
        on réessaie (5 fois) avant de déclarer une erreur."""
        tries = (row["tries"] or 0) + 1
        log.info("téléchargement %s : %s (essai %d)", row["id"], msg, tries)
        with db:
            if temporary and tries <= 5:
                db.execute("UPDATE download SET state='attente', reason='connexion pas encore libérée', tries=?, finished=? "
                           "WHERE id=?", (tries, now(), row["id"]))
            else:
                db.execute("UPDATE download SET state='erreur', error=?, tries=? WHERE id=?", (msg, tries, row["id"]))
        return None

    def _done(self, db, row, base, part):
        with db:
            db.execute("UPDATE download SET tries=0 WHERE id=?", (row["id"],))
        if row["watch"]:
            size = os.path.getsize(part) if os.path.exists(part) else 0
            with db:
                db.execute("UPDATE download SET state='fini', finished=?, done=?, size=? WHERE id=?", (now(), size, size, row["id"]))
            fresh = db.execute("SELECT * FROM download WHERE id=?", (row["id"],)).fetchone()
            if fresh["keep"] in ("garder", "trier"):
                self._place(db, fresh)
            return
        if row["kind"] == "replay":
            head = db.execute("SELECT id FROM recording WHERE head=? AND state='tete'", (row["id"],)).fetchone()
            if head:                                     # c'était le début d'une émission enregistrée en direct
                with db:
                    db.execute("UPDATE download SET state='fini', finished=? WHERE id=?", (now(), row["id"]))
                self._assemble(db, head["id"], part)
                return
            final = os.path.join(base, row["dest"])
            rid = (db.execute("SELECT id FROM recording WHERE job=?", (row["id"],)).fetchone() or {"id": 0})["id"]
            with db:
                db.execute("UPDATE download SET state='fini', finished=?, size=?, done=? WHERE id=?",
                           (now(), os.path.getsize(part), os.path.getsize(part), row["id"]))
                db.execute("UPDATE recording SET state='range' WHERE job=?", (row["id"],))
            fmt = get_meta(db, REC_FMT_KEY, "mkv")
            threading.Thread(target=self._finish_rec_bg, args=(rid, part, final, fmt), daemon=True).start()
            return
        final = self._library_path(db, row)            # Films / Séries choisis dans Stockage (sinon ceux du dossier)
        os.makedirs(os.path.dirname(final), exist_ok=True)
        if os.path.exists(final):
            stem, ext = os.path.splitext(final)
            final = "%s (%d)%s" % (stem, row["id"], ext)
        shutil.move(part, final)
        size = os.path.getsize(final)
        with db:
            db.execute("UPDATE download SET state='fini', finished=?, done=?, size=?, dest=? WHERE id=?",
                       (now(), size, size, os.path.relpath(final, base) if final.startswith(base + os.sep) else final, row["id"]))
        self.app.after_download(final)

    def _library_path(self, db, row):
        """Où ranger un film ou un épisode : dossier « Films gardés » / « Séries gardées » + Titre/… ou Série/Saison/…"""
        base = get_dir(db, KEEP_SERIES if row["kind"] == "episode" else KEEP_MOVIES)
        dest = row["dest"] or ""
        if not os.path.isabs(dest):
            parts = dest.split(os.sep)                  # Films/<Titre>/<fichier> ou Séries/<Série>/Saison 01/<fichier>
            return os.path.join(base, *parts[1:]) if len(parts) > 1 else os.path.join(base, parts[0])
        name = os.path.basename(dest)                   # déjà rangé ailleurs (« À trier ») : on retrouve le classement
        m = re.match(r"^(.*?) - S(\d+)E\d+", name)
        if row["kind"] == "episode" and m:
            return os.path.join(base, m.group(1), "Saison %02d" % int(m.group(2)), name)
        return os.path.join(base, os.path.splitext(name)[0], name)

    def _stopped(self, row):
        """Faut-il s'arrêter ? (pause, annulation, ou une lecture qui réclame l'abonnement)"""
        if row["id"] in self.stop_flags:
            return True
        if self.busy.why(row["src"]):
            self.stop_flags[row["id"]] = "occupe"
            return True
        return not self.alive

    def _open(self, url, start):
        req = urllib.request.Request(url, headers={"User-Agent": ua_for(url), "Range": "bytes=%d-" % start})
        return urllib.request.urlopen(req, timeout=30)

    def _http(self, db, row, url, part):
        """Téléchargement direct, repris là où il s'était arrêté si le fournisseur le permet."""
        if not url.startswith(("http://", "https://")):
            raise IOError("ce titre est déjà un fichier du serveur")
        os.makedirs(os.path.dirname(part), exist_ok=True)
        have = os.path.getsize(part) if os.path.exists(part) else 0
        resp = self._open(url, have)
        total = 0
        cr = resp.headers.get("Content-Range") or ""
        if resp.status == 206 and "/" in cr:
            total = to_int(cr.rsplit("/", 1)[1])
        else:
            have = 0                                   # le fournisseur ne reprend pas : on recommence
            total = to_int(resp.headers.get("Content-Length"))
        mode = "ab" if have else "wb"
        last_t, last_b, done = time.time(), have, have
        with db:
            db.execute("UPDATE download SET size=?, done=?, tries=0 WHERE id=?", (total or row["size"] or 0, done, row["id"]))
        with open(part, mode) as f, resp:
            while True:
                if self._stopped(row):
                    with db:
                        db.execute("UPDATE download SET done=? WHERE id=?", (done, row["id"]))
                    return False
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                t = time.time()
                if t - last_t >= 2:
                    self.speed[row["id"]] = int((done - last_b) / (t - last_t))
                    last_t, last_b = t, done
                    with db:
                        db.execute("UPDATE download SET done=? WHERE id=?", (done, row["id"]))
        if total and done < total:
            raise IOError("transfert interrompu (%d %% reçus) : il reprendra" % (100 * done // total))
        return True

    # ------------------------------------------------------------ Regarder et garder : téléchargement à trous
    def got(self, job_id):
        with self.lock:
            return [list(r) for r in self.ranges.get(job_id, [])]

    def _http_ranges(self, db, row, url, part):
        """Télécharge en suivant la lecture : d'abord là où la lecture en est, puis les trous qui restent."""
        if not url.startswith(("http://", "https://")):
            raise IOError("ce titre est déjà un fichier du serveur")
        total = row["size"] or remote_size(url)
        if not total:
            return self._http(db, row, url, part)      # taille inconnue : du début à la fin, sans saut
        os.makedirs(os.path.dirname(part), exist_ok=True)
        jid = row["id"]
        with self.lock:
            if jid not in self.ranges:
                try:
                    self.ranges[jid] = [list(r) for r in json.loads(row["ranges"] or "[]")]
                except ValueError:
                    self.ranges[jid] = []
        if not os.path.exists(part):
            with open(part, "wb") as f:
                f.truncate(total)                      # fichier à trous : chaque morceau s'écrit à sa place
        with db:
            db.execute("UPDATE download SET size=?, tries=0 WHERE id=?", (total, jid))
        pos, last_save = 0, time.time()
        last_t, last_b, got_bytes = time.time(), 0, 0

        def save():
            rs = self.got(jid)
            with db:
                db.execute("UPDATE download SET ranges=?, done=? WHERE id=?",
                           (json.dumps(rs), sum(b - a for a, b in rs), jid))

        with open(part, "r+b") as f:
            while True:
                w = self.want.get(jid)
                rs = self.got(jid)
                if w is not None and covered_until(rs, w) == w and w < total:
                    pos = w
                else:
                    pos = next_gap(rs, pos, total)
                if pos is None:
                    break
                resp = self._open(url, pos)
                if resp.status != 206:                 # le fournisseur ne sait pas reprendre ailleurs qu'au début
                    resp.close()
                    with self.lock:
                        self.ranges[jid] = []
                    f.seek(0)
                    return self._http_plain_into(db, row, url, f, total)
                with resp:
                    f.seek(pos)
                    while True:
                        if self._stopped(row):
                            save()
                            return False
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        end = min(pos + len(chunk), total)
                        f.write(chunk[:end - pos])
                        with self.lock:
                            self.ranges[jid] = merge(self.ranges.get(jid, []), pos, end)
                            rs = self.ranges[jid]
                        got_bytes += end - pos
                        pos = end
                        t = time.time()
                        if t - last_t >= 2:
                            self.speed[jid] = int((got_bytes - last_b) / (t - last_t))
                            last_t, last_b = t, got_bytes
                        if t - last_save >= 2:
                            f.flush()
                            save()
                            last_save = t
                        if pos >= total:
                            break
                        # on rattrape un morceau déjà reçu, ou la lecture a sauté ailleurs : on change d'endroit
                        if covered_until(rs, pos) > pos:
                            break
                        w = self.want.get(jid)
                        if w is not None and covered_until(rs, w) == w and not (pos <= w < pos + 16 * CHUNK):
                            break
                f.flush()
        save()
        self.want.pop(jid, None)
        rs = self.got(jid)
        if next_gap(rs, 0, total) is not None:
            raise IOError("transfert interrompu : il reprendra")
        return True

    def _http_plain_into(self, db, row, url, f, total):
        resp = self._open(url, 0)
        done = 0
        with resp:
            while True:
                if self._stopped(row):
                    return False
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                with self.lock:
                    self.ranges[row["id"]] = [[0, done + len(chunk)]]
                done += len(chunk)
        with self.lock:
            self.ranges[row["id"]] = [[0, done]]
        return True

    # ------------------------------------------------------------ replay : par morceaux, repris à la minute près
    def _replay(self, db, row, part):
        """Récupère un programme depuis le replay. Chaque reprise ajoute un morceau qui commence où le
        précédent s'est arrêté ; à la fin, les morceaux sont mis bout à bout (MPEG-TS)."""
        total = (row["stop"] or 0) - (row["start"] or 0)
        segs = part + ".d"
        os.makedirs(segs, exist_ok=True)
        done = float(row["secs"] or 0)
        if done < total - 3:
            at = int(row["start"] + done)
            fetch = at - at % 60                         # le replay se demande à la minute
            t = self.app.relay_target({"kind": "replay", "id": str(row["ref"]), "start": str(fetch),
                                       "stop": str(row["stop"]), "_dl": "1", "preview": "1"})
            n = len([x for x in os.listdir(segs) if x.endswith(".ts")])
            seg = os.path.join(segs, "%03d.ts" % n)
            prog = part + ".prog"
            try:
                os.remove(prog)                          # ffmpeg écrit à la suite : pas de chiffres d'une reprise précédente
            except OSError:
                pass
            cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
            url = t["input"]
            if url.startswith(("http://", "https://")):
                cmd += ["-user_agent", ua_for(url), "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "8"]
            cmd += ["-i", url, "-map", "0", "-c", "copy"]
            if at - fetch > 0:
                cmd += ["-ss", str(at - fetch)]
            cmd += ["-t", str(int(total - done) + 1), "-progress", prog, "-f", "mpegts", seg]
            with open(part + ".log", "ab") as errlog:
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errlog)
            got, last_t, last_b = 0.0, time.time(), 0
            while proc.poll() is None:
                time.sleep(1)
                got = self._progress(prog, got)
                self.secs[row["id"]] = done + got
                size = os.path.getsize(seg) if os.path.exists(seg) else 0
                tm = time.time()
                if tm - last_t >= 2:
                    self.speed[row["id"]] = int((size - last_b) / (tm - last_t))
                    last_t, last_b = tm, size
                    with db:
                        db.execute("UPDATE download SET done=?, secs=? WHERE id=?",
                                   (self._segs_size(segs), done + got, row["id"]))
                if self._stopped(row):
                    proc.terminate()
                    try:
                        proc.wait(5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    got = seg_duration(seg, self._progress(prog, got))   # ce que le morceau contient vraiment
                    if got < 2 and os.path.exists(seg):
                        os.remove(seg)
                        got = 0
                    with db:
                        db.execute("UPDATE download SET secs=?, done=? WHERE id=?", (done + got, self._segs_size(segs), row["id"]))
                    return False
            got = self._progress(prog, got)
            if proc.returncode != 0 or not os.path.exists(seg) or os.path.getsize(seg) < 256 * 1024:
                if os.path.exists(seg) and os.path.getsize(seg) < 256 * 1024:
                    os.remove(seg)
                if done > 60 and proc.returncode == 0:
                    pass                                 # le replay s'arrête un peu avant l'heure prévue : on garde
                else:
                    err = last_line(part + ".log")
                    raise IOError("le replay n'a pas pu être récupéré" + (" : " + err if err else ""))
        # bout à bout
        with open(part, "wb") as out:
            for name in sorted(x for x in os.listdir(segs) if x.endswith(".ts")):
                with open(os.path.join(segs, name), "rb") as f:
                    shutil.copyfileobj(f, out, 4 * 1024 * 1024)
        shutil.rmtree(segs, ignore_errors=True)
        for p in (part + ".prog", part + ".log"):
            try:
                os.remove(p)
            except OSError:
                pass
        with db:
            db.execute("UPDATE download SET secs=? WHERE id=?", (total, row["id"]))
        return True

    @staticmethod
    def _progress(path, default):
        """Secondes écrites par ffmpeg (fichier -progress)."""
        try:
            with open(path, "rb") as f:
                f.seek(max(0, os.path.getsize(path) - 4000))
                vals = re.findall(rb"out_time_us=(\d+)", f.read())
            return int(vals[-1]) / 1e6 if vals else default
        except (OSError, ValueError):
            return default

    @staticmethod
    def _segs_size(d):
        try:
            return sum(os.path.getsize(os.path.join(d, x)) for x in os.listdir(d))
        except OSError:
            return 0

    # ------------------------------------------------------------ enregistrements
    def _recordings(self):
        db = connect(self.cfg)
        while self.alive:
            try:
                self._tick(db)
            except Exception:
                log.exception("enregistrements")
            time.sleep(10)

    def _tick(self, db):
        t = now()
        for r in db.execute("SELECT * FROM recording WHERE state IN ('prevu','encours')").fetchall():
            begin, end = r["start"] - (r["before"] or 0), r["stop"] + (r["after"] or 0)
            if r["mode"] == "replay":
                # le fournisseur a besoin de quelques minutes pour publier le replay
                if t >= end + 300 and r["state"] == "prevu":
                    self._replay_job(db, r)
                continue
            if r["state"] == "prevu" and t >= end:
                with db:
                    db.execute("UPDATE recording SET state='manque', error='le serveur n’était pas disponible à l’heure prévue' "
                               "WHERE id=?", (r["id"],))
            elif r["state"] == "prevu" and t >= begin:
                if r["id"] not in self._rec_starting:
                    self._start_rec(db, r, end - t)
            elif r["state"] == "encours" and r["id"] not in self.rec_procs and r["id"] not in self._rec_starting:
                # le serveur a redémarré pendant l'enregistrement : on repart pour le temps qui reste
                if t < end - 30:
                    self._start_rec(db, r, end - t)
                else:
                    with db:
                        db.execute("UPDATE recording SET state='erreur', error='interrompu (redémarrage du serveur)' WHERE id=?",
                                   (r["id"],))
        # rangement interrompu (redémarrage du serveur) : on le refait
        for r in db.execute("SELECT r.*, d.id AS jid FROM recording r LEFT JOIN download d ON d.id = r.job "
                            "WHERE r.state='range'").fetchall():
            if r["id"] in self.finishing:
                continue
            base = get_dir(db, REC_KEY)
            part = os.path.join(base, TMP, ("%d.part" % r["jid"]) if r["jid"] else "rec-%d.ts" % r["id"])
            if os.path.exists(part):
                threading.Thread(target=self._finish_rec_bg, args=(r["id"], part, os.path.join(base, self.rec_name(r)),
                                                                   get_meta(db, REC_FMT_KEY, "mkv")), daemon=True).start()
            else:
                with db:
                    db.execute("UPDATE recording SET state='erreur', error='fichier introuvable' WHERE id=?", (r["id"],))
        for rid, (proc, part, final, src) in list(self.rec_procs.items()):
            if proc.poll() is None:
                # 40 s sans rien recevoir : cette source ne marche pas, on passe à la suivante s'il y en a une
                got = os.path.getsize(part) if os.path.exists(part) else 0
                age = time.time() - self._rec_t0.get(rid, time.time())
                why = self._ff_why(part) if got < 100 * 1024 else ""
                refused = bool(why) and why[0] != "("        # ffmpeg a signalé une erreur (refus, introuvable…)
                if got < 100 * 1024 and (age > 25 or (refused and age > 8)) and self._rec_next(db, rid):
                    tried = self._rec_tried.get(rid, [])
                    if refused and len(tried) == 1:
                        tried.append(tried[0])               # refus net : pas de second essai sur la même source
                    if self._rec_next(db, rid):
                        log.info("enregistrement %s : rien reçu (%s), essai suivant", rid, why)
                        proc.terminate()
                continue
            del self.rec_procs[rid]
            self.busy.rec(src, -1)
            self.wake.set()
            ok = os.path.exists(part) and os.path.getsize(part) > 100 * 1024
            r = db.execute("SELECT * FROM recording WHERE id=?", (rid,)).fetchone()
            if not ok and r and rid not in self._rec_stopped and r["state"] == "encours" and self._rec_next(db, rid):
                end = r["stop"] + (r["after"] or 0)
                if now() < end - 30:
                    self.busy.freed[src] = self.busy.rec_freed[src] = time.time()
                    self._start_rec(db, r, end - now())
                    continue
            self._rec_chan.pop(rid, None)
            self._rec_tried.pop(rid, None)
            self._rec_t0.pop(rid, None)
            self._rec_src.pop(rid, None)
            self._rec_stopped.discard(rid)
            log.info("enregistrement %s terminé : %s", rid, "%d Mo" % (os.path.getsize(part) // 1000000) if ok else "rien reçu (%s)" % self._ff_why(part))
            with db:
                if ok:
                    db.execute("UPDATE recording SET state='range', size=? WHERE id=?", (os.path.getsize(part), rid))
                else:
                    err = last_line(part + ".log")
                    db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?",
                               ("le flux n'a rien donné" + (" : " + err if err else ""), rid))
            if ok and self._want_head(db, rid):
                continue                                  # le début arrive depuis le replay, puis on range le tout
            if ok:
                fmt = get_meta(db, REC_FMT_KEY, "mkv")
                threading.Thread(target=self._finish_rec_bg, args=(rid, part, final, fmt), daemon=True).start()
        # début récupéré (ou impossible) : on assemble
        for r in db.execute("SELECT r.*, d.state AS hstate FROM recording r JOIN download d ON d.id = r.head "
                            "WHERE r.state='tete'").fetchall():
            if r["hstate"] in ("erreur", "annule"):
                log.info("enregistrement %s : début introuvable dans le replay, rangé sans lui", r["id"])
                with db:
                    db.execute("UPDATE recording SET state='range' WHERE id=?", (r["id"],))

    def _want_head(self, db, rid):
        """Émission déjà commencée quand l'enregistrement a démarré, sur une chaîne avec replay : on va chercher le début
        (du début prévu jusqu'au démarrage) pour le coller devant. True si la récupération est lancée."""
        r = db.execute("SELECT r.*, l.archive, l.archive_days FROM recording r LEFT JOIN live l ON l.id = r.chan "
                       "WHERE r.id=?", (rid,)).fetchone()
        if not r or r["mode"] != "direct" or not r["archive"] or not r["began"]:
            return False
        begin = r["start"] - (r["before"] or 0)
        if r["began"] - begin < 60:
            return False
        if r["archive_days"] and begin < now() - r["archive_days"] * 86400:
            return False
        jid = self.add(db, {"kind": "replay", "ref": r["chan"], "chan": r["chan"], "title": r["title"] + " (début)",
                            "dest": self.rec_name(r) + ".debut", "src": self.app.src_of("live", r["chan"]),
                            "start": begin, "stop": r["began"] + 5})
        with db:
            db.execute("UPDATE recording SET state='tete', head=? WHERE id=?", (jid, rid))
        log.info("enregistrement %s : récupération du début (%d min) depuis le replay", rid, (r["began"] - begin) // 60)
        return True

    def _assemble(self, db, rid, head_part):
        """Colle le début (replay) devant la suite (direct), puis range le tout."""
        base = get_dir(db, REC_KEY)
        r = db.execute("SELECT * FROM recording WHERE id=?", (rid,)).fetchone()
        body = os.path.join(base, TMP, "rec-%d.ts" % rid)
        whole = os.path.join(base, TMP, "rec-%d-tout.ts" % rid)
        lst = os.path.join(base, TMP, "rec-%d.txt" % rid)
        with open(lst, "w") as f:
            for p in (head_part, body):
                f.write("file '%s'\n" % p.replace("'", "'\\''"))
        ok = False
        try:
            res = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                                  "-i", lst, "-map", "0", "-c", "copy", "-f", "mpegts", whole], capture_output=True, timeout=3600)
            ok = res.returncode == 0 and os.path.exists(whole) and os.path.getsize(whole) > os.path.getsize(body)
        except (OSError, subprocess.SubprocessError):
            ok = False
        for p in (lst, head_part):
            try:
                os.remove(p)
            except OSError:
                pass
        if ok:
            os.replace(whole, body)
        log.info("enregistrement %s : début %s", rid, "collé devant" if ok else "non collé (fichiers incompatibles)")
        with db:
            db.execute("UPDATE recording SET state='range' WHERE id=?", (rid,))
        threading.Thread(target=self._finish_rec_bg, args=(rid, body, os.path.join(base, self.rec_name(r)),
                                                          get_meta(db, REC_FMT_KEY, "mkv")), daemon=True).start()

    def _finish_rec_bg(self, rid, part, final, fmt):
        """Rangement d'un enregistrement (MKV propre) sans bloquer les autres fils."""
        with self.lock:
            if rid in self.finishing:
                return
            self.finishing.add(rid)
        db = connect(self.cfg)
        try:
            path = finish_rec(part, final, fmt)
            with db:
                db.execute("UPDATE recording SET state='fini', path=?, size=? WHERE id=?", (path, os.path.getsize(path), rid))
            for p in (part + ".log",):
                try:
                    os.remove(p)
                except OSError:
                    pass
        except Exception as e:
            log.warning("rangement de l'enregistrement %s : %s", rid, e)
            with db:
                db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?", ("rangement impossible : %s" % e, rid))
        finally:
            self.finishing.discard(rid)
            db.close()

    def rec_name(self, r):
        when = time.strftime("%Y-%m-%d %Hh%M", time.localtime(r["start"]))
        return os.path.join("Enregistrements", safe(r["chan_name"]), "%s - %s.ts" % (safe(r["title"], 90), when))

    def live_rec(self, chan):
        """L'enregistrement en direct en cours sur cette chaîne (pour la regarder sans seconde connexion)."""
        for rid, (proc, part, final, src) in list(self.rec_procs.items()):
            if proc.poll() is None and self._rec_chan.get(rid) == chan:
                return rid, part
        # il démarre (attente de la connexion libérée par la TV) : on l'attend plutôt que de reprendre la place
        t0 = time.time()
        while any(self._rec_chan.get(x) == chan for x in list(self._rec_starting)) and time.time() - t0 < 25:
            time.sleep(0.3)
            for rid, (proc, part, final, src) in list(self.rec_procs.items()):
                if proc.poll() is None and self._rec_chan.get(rid) == chan:
                    return rid, part
        return None, None

    _rec_chan = {}
    _rec_src = {}            # enregistrement -> abonnement utilisé (gardé pendant un nouvel essai)

    def rec_src_of(self, rid):
        return self._rec_src.get(rid)

    _rec_starting = set()
    _rec_lock = threading.Lock()
    _rec_tried = {}          # enregistrement -> sources déjà essayées
    _rec_t0 = {}             # enregistrement -> heure de lancement de ffmpeg
    _rec_stopped = set()     # arrêtés à la demande : pas de nouvel essai

    def _start_rec(self, db, r, seconds):
        """Un seul démarrage à la fois par enregistrement (remix 100) : le bouton REC de la TV et le tour des
        10 s pouvaient le lancer deux fois pendant l'attente de la connexion ; deux ffmpeg sur un abonnement à
        une connexion, et l'enregistrement finissait en « rien reçu »."""
        with self._rec_lock:
            if r["id"] in self._rec_starting or (r["id"] in self.rec_procs and self.rec_procs[r["id"]][0].poll() is None):
                return
            self._rec_starting.add(r["id"])
            self._rec_chan[r["id"]] = r["chan"]
        try:
            self._start_rec_now(db, r, seconds)
        finally:
            with self._rec_lock:
                self._rec_starting.discard(r["id"])

    def _start_rec_now(self, db, r, seconds):
        base = get_dir(db, REC_KEY)
        err = check_dir(base)
        if err:
            with db:
                db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?", (err, r["id"]))
            return
        # la source : celle que la TV lisait (bouton REC), sinon la première fiable parmi la chaîne et ses sources
        # de secours ; une source qui ne donne rien est remplacée par la suivante (remix 101)
        tried = self._rec_tried.setdefault(r["id"], [])
        cands = [tried[0]] if len(tried) == 1 else []      # 2e essai : la même source, une fois libérée
        # remix 103 : l'abonnement principal enregistre, la TV regarde en direct sur une source de secours d'un
        # autre abonnement ; la source que lisait la TV ne vient qu'après
        more = []
        for c in backups.order(db, r["chan"]) + ([r["source"]] if "source" in r.keys() and r["source"] else []):
            if c and c not in cands and c not in more and (c not in tried or len(tried) == 1):
                more.append(c)
        # une source qui vient de couper (20 min) passe après les autres (tri stable)
        cands += sorted(more, key=lambda c: backups.fails(db, c, hours=1 / 3.0) > 0)
        pick = cands[0] if cands else r["chan"]
        tried.append(pick)
        if pick != r["chan"]:
            log.info("enregistrement %s : sur la source %s", r["id"], pick)
        try:
            tgt = self.app.relay_target({"kind": "live", "id": str(pick), "_dl": "1", "preview": "1", "_norec": "1"})
        except Exception as e:
            with db:
                db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?", ("chaîne introuvable : %s" % e, r["id"]))
            return
        src = tgt["src"]
        # l'enregistrement passe avant un téléchargement sur le même abonnement, et avant une lecture web
        self.busy.rec(src, +1)
        if src is not None and src in relay._current:
            relay.stop_src(src)
        if self.current is not None and self.current_src == src:
            t0 = time.time()
            while self.current is not None and self.current_src == src and time.time() - t0 < 5:
                time.sleep(0.1)
        tv = False
        with self.busy.lock:
            tv = self.busy.until.get(src, 0) > time.time()
        if tv:
            # remix 102 : la TV vient de lire sur cet abonnement (bouton REC) ; le fournisseur garde sa connexion
            # ouverte quelques secondes après l'arrêt, et ffmpeg arrivé trop tôt est refusé (« rien reçu »)
            self.busy.release(src)
            log.info("enregistrement %s : attente que le fournisseur libère la connexion de la TV", r["id"])
            time.sleep(2)
            self.app.wait_slot(src, 12)
        elif self.busy.just_freed(src):
            self.app.wait_slot(src, 20)
        part = os.path.join(base, TMP, "rec-%d.ts" % r["id"])
        os.makedirs(os.path.dirname(part), exist_ok=True)
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
        url = tgt["input"]
        if url.endswith(".m3u8") and "/live/" in url:
            # remix 105 : abonnement réglé en HLS (m3u8) : ffmpeg l'ouvre mal (« Error opening input ») ;
            # le même flux en .ts, continu, s'enregistre bien
            url = url[:-5] + ".ts"
        if url.startswith(("http://", "https://")):
            cmd += ["-user_agent", ua_for(url), "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_at_eof", "1",
                    "-reconnect_delay_max", "8"]
        cmd += ["-i", url, "-map", "0", "-c", "copy", "-t", str(int(max(30, seconds))), "-f", "mpegts", part]
        with open(part + ".log", "ab") as errlog:        # pas de tuyau : un long enregistrement le remplirait
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errlog)
        self.rec_procs[r["id"]] = (proc, part, os.path.join(base, self.rec_name(r)), src)
        self._rec_chan[r["id"]] = r["chan"]
        self._rec_t0[r["id"]] = time.time()
        self._rec_src[r["id"]] = src
        log.info("enregistrement %s démarré : %s, %s (%d min)", r["id"], r["chan_name"], r["title"], seconds // 60)
        with db:
            db.execute("UPDATE recording SET state='encours', error='', began=COALESCE(began, ?) WHERE id=?", (now(), r["id"]))

    def _rec_next(self, db, rid):
        """Reste-t-il une source à essayer ? La première est retentée une fois (connexion pas encore libérée)."""
        r = db.execute("SELECT chan, source FROM recording WHERE id=?", (rid,)).fetchone()
        if not r:
            return False
        tried = self._rec_tried.get(rid, [])
        if len(tried) == 1:
            return True
        return any(c not in tried for c in [r["source"]] + backups.order(db, r["chan"]) if c)

    @staticmethod
    def _ff_why(part):
        """Dernière ligne d'erreur de ffmpeg pour cet enregistrement (pour le journal)."""
        try:
            with open(part + ".log", "rb") as f:
                f.seek(max(0, os.path.getsize(part + ".log") - 600))
                lines = [l.strip() for l in f.read().decode("utf-8", "replace").splitlines() if l.strip()]
            if not lines:
                return "(ffmpeg n'a rien signalé)"
            # jamais l'adresse du flux dans le journal : elle contient les identifiants de l'abonnement
            return hide_urls(lines[-1])[-200:]
        except OSError:
            return "(pas de journal ffmpeg)"

    def start_now(self, db, rid):
        """Enregistrement lancé depuis le lecteur : il démarre tout de suite (sans attendre le prochain tour)."""
        r = db.execute("SELECT * FROM recording WHERE id=?", (rid,)).fetchone()
        if r and r["state"] == "prevu" and r["mode"] == "direct" and rid not in self.rec_procs:
            self._start_rec(db, r, r["stop"] + (r["after"] or 0) - now())
        return rid in self.rec_procs or rid in self._rec_starting

    def live_list(self):
        """Les enregistrements en direct en cours : {chaîne: id}."""
        return {self._rec_chan.get(rid): rid for rid, p in list(self.rec_procs.items()) if p[0].poll() is None}

    def _replay_job(self, db, r):
        jid = self.add(db, {"kind": "replay", "ref": r["chan"], "chan": r["chan"], "title": r["title"],
                            "dest": self.rec_name(r), "src": self.app.src_of("live", r["chan"]),
                            "start": r["start"] - (r["before"] or 0), "stop": r["stop"] + (r["after"] or 0)})
        with db:
            db.execute("UPDATE recording SET state='attente', job=? WHERE id=?", (jid, r["id"]))

    def cancel_rec(self, db, rid):
        r = db.execute("SELECT * FROM recording WHERE id=?", (rid,)).fetchone()
        if not r:
            return
        p = self.rec_procs.get(rid)
        if p:
            self._rec_stopped.add(rid)
            log.info("enregistrement %s arrêté à la demande", rid)
            p[0].terminate()            # ce qui est déjà enregistré est gardé
            try:
                p[0].wait(5)
            except subprocess.TimeoutExpired:
                p[0].kill()
            self.busy.freed[p[3]] = self.busy.rec_freed[p[3]] = time.time()   # la lecture qui suit laisse au fournisseur le temps de fermer
        if r["job"]:
            self.action(db, r["job"], "cancel")
        if r["state"] == "tete" and r["head"]:
            self.action(db, r["head"], "cancel")   # sans le début : la suite est rangée seule
        if r["state"] in ("prevu", "attente"):
            with db:
                db.execute("UPDATE recording SET state='annule' WHERE id=?", (rid,))
