"""Téléchargements sur le serveur et enregistrements de programmes TV.

Tout se passe sur le serveur, jamais sur le téléviseur.

Une connexion par abonnement : un fournisseur coupe le flux en trop. Luciole tient donc le compte
de ce qui occupe chaque abonnement (Busy) :
  - une lecture sur la TV (signalée par /api/play puis un battement toutes les minutes) ;
  - une lecture dans la page web (le relais du serveur) ;
  - un enregistrement en direct.
Un téléchargement s'efface devant une lecture : il s'arrête, garde ce qu'il a déjà reçu, et reprend
au même octet quand l'abonnement est libre (en-tête Range ; sinon il recommence).

Les fichiers en cours vivent dans <dossier>/.luciole/ et ne prennent leur nom définitif qu'une fois
complets :
  Films/<Titre (Année)>/<Titre (Année)>.mkv
  Séries/<Série>/Saison 01/<Série> - S01E02 - <Titre>.mkv
  Enregistrements/<Chaîne>/<Programme> - 2026-11-28 20h55.ts

Enregistrer un programme :
  - « direct » : ffmpeg recopie le flux de la chaîne (sans réencodage) de quelques minutes avant le
    début à quelques minutes après la fin ; l'abonnement est occupé pendant ce temps ;
  - « replay » (chaînes qui en ont un) : après la diffusion, le programme est récupéré depuis le replay,
    comme un téléchargement — rien n'est bloqué pendant l'émission.
"""
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import UA, relay
from .common import connect, now, to_int

log = logging.getLogger("luciole.downloads")

TMP = ".luciole"
DL_KEY, REC_KEY = "dl_dir", "rec_dir"
CHUNK = 512 * 1024
BEAT = 150                 # une lecture sur la TV occupe l'abonnement tant qu'elle bat (toutes les 60 s)


def get_dir(db, key, raw=False):
    """Le dossier choisi ; sans dossier d'enregistrements, celui des téléchargements (sauf raw)."""
    r = db.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
    v = r["v"] if r and r["v"] else ""
    if not v and key == REC_KEY and not raw:
        return get_dir(db, DL_KEY)
    return v


def set_dir(db, key, path):
    with db:
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, path or ""))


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
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            cr = r.headers.get("Content-Range") or ""
            if "/" in cr:
                return to_int(cr.rsplit("/", 1)[1])
            return to_int(r.headers.get("Content-Length")) if r.status == 200 else 0
    except (OSError, urllib.error.URLError, ValueError):
        return 0


class Busy:
    """Ce qui occupe chaque abonnement."""

    def __init__(self):
        self.lock = threading.Lock()
        self.until = {}            # src -> fin de la lecture TV (battements)
        self.recording = {}        # src -> nombre d'enregistrements en direct

    def mark(self, src, secs=BEAT):
        if src is None:
            return
        with self.lock:
            self.until[src] = max(self.until.get(src, 0), time.time() + secs)

    def release(self, src):
        with self.lock:
            self.until.pop(src, None)

    def rec(self, src, delta):
        with self.lock:
            self.recording[src] = max(0, self.recording.get(src, 0) + delta)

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
        self.stop_flags = {}       # id -> raison d'arrêt demandée ('pause', 'annule', 'occupe')
        self.current = None
        self.current_src = None
        self.rec_procs = {}        # id d'enregistrement -> processus ffmpeg
        self.wake = threading.Event()
        self.alive = True
        for target in (self._downloads, self._recordings):
            threading.Thread(target=target, daemon=True).start()

    def claim(self, src, wait=4.0):
        """Une lecture va commencer sur cet abonnement : le téléchargement en cours dessus s'arrête d'abord."""
        if src is None:
            return
        self.busy.mark(src)
        t = time.time()
        while self.current is not None and self.current_src == src and time.time() - t < wait:
            time.sleep(0.1)

    # ------------------------------------------------------------ file d'attente
    def add(self, db, job):
        """job : kind, ref, series, season, episode, ext, title, dest (relatif au dossier), src, size, start, stop, chan"""
        same = db.execute("SELECT id FROM download WHERE kind=? AND ref=? AND COALESCE(start,0)=? "
                          "AND state NOT IN ('fini','annule','erreur')",
                          (job["kind"], job["ref"], job.get("start") or 0)).fetchone()
        if same:
            return same["id"]
        with db:
            cur = db.execute(
                "INSERT INTO download(kind, ref, series, season, episode, ext, title, dest, size, done, state, added, src, "
                "start, stop, chan) VALUES (?,?,?,?,?,?,?,?,?,0,'attente',?,?,?,?,?)",
                (job["kind"], job["ref"], job.get("series"), job.get("season"), job.get("episode"), job.get("ext") or "",
                 job["title"], job["dest"], job.get("size") or 0, now(), job.get("src"), job.get("start"), job.get("stop"),
                 job.get("chan")))
        self.wake.set()
        return cur.lastrowid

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
                db.execute("UPDATE download SET state='attente', error='', reason='' WHERE id=?", (job_id,))
        elif act == "cancel" and row["state"] not in ("fini",):
            self.stop_flags[job_id] = "annule"
            with db:
                db.execute("UPDATE download SET state='annule' WHERE id=?", (job_id,))
            self._drop_part(db, row)
        elif act == "remove" and row["state"] in ("fini", "annule", "erreur"):
            with db:
                db.execute("DELETE FROM download WHERE id=?", (job_id,))
        elif act == "clear":
            with db:
                db.execute("DELETE FROM download WHERE state IN ('fini','annule')")
        self.wake.set()
        return True

    def _part(self, base, row):
        return os.path.join(base, TMP, "%d.part" % row["id"])

    def _drop_part(self, db, row):
        base = get_dir(db, REC_KEY if row["kind"] == "replay" else DL_KEY)
        try:
            os.remove(self._part(base, row))
        except OSError:
            pass

    def _downloads(self):
        db = connect(self.cfg)
        while self.alive:
            self.wake.wait(5)
            self.wake.clear()
            try:
                rows = db.execute("SELECT * FROM download WHERE state IN ('attente','encours') ORDER BY "
                                  "(state='encours') DESC, id").fetchall()
                for row in rows:
                    why = self.busy.why(row["src"])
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
        q = {"kind": row["kind"], "id": str(row["ref"]), "_dl": "1", "preview": "1"}
        if row["kind"] == "episode":
            q.update({"series": str(row["series"] or ""), "ext": row["ext"] or ""})
        if row["kind"] == "replay":
            q.update({"start": str(row["start"]), "stop": str(row["stop"])})
        try:
            t = self.app.relay_target(q)
        except Exception as e:
            with db:
                db.execute("UPDATE download SET state='erreur', error=? WHERE id=?", ("adresse introuvable : %s" % e, row["id"]))
            return
        with db:
            db.execute("UPDATE download SET state='encours', reason='', error='' WHERE id=?", (row["id"],))
        self.current, self.current_src = row["id"], row["src"]
        self.stop_flags.pop(row["id"], None)
        part = self._part(base, row)
        try:
            if row["kind"] == "replay":
                ok = self._ffmpeg(db, row, t["input"], part, (row["stop"] or 0) - (row["start"] or 0))
            else:
                ok = self._http(db, row, t["input"], part)
        except Exception as e:                       # réseau, disque plein…
            log.warning("téléchargement %s : %s", row["id"], e)
            with db:
                db.execute("UPDATE download SET state='erreur', error=? WHERE id=?", (str(e)[:300], row["id"]))
            ok = None
        finally:
            self.current = self.current_src = None
            self.speed.pop(row["id"], None)
        if ok:
            final = os.path.join(base, row["dest"])
            os.makedirs(os.path.dirname(final), exist_ok=True)
            if os.path.exists(final):
                stem, ext = os.path.splitext(final)
                final = "%s (%d)%s" % (stem, row["id"], ext)
            shutil.move(part, final)
            size = os.path.getsize(final)
            with db:
                db.execute("UPDATE download SET state='fini', finished=?, done=?, size=?, dest=? WHERE id=?",
                           (now(), size, size, os.path.relpath(final, base), row["id"]))
                db.execute("UPDATE recording SET state='fini', path=?, size=? WHERE job=?", (final, size, row["id"]))
            self.app.after_download(final)
        elif ok is False:
            flag = self.stop_flags.pop(row["id"], "")
            if flag == "occupe":
                with db:
                    db.execute("UPDATE download SET state='attente', reason=? WHERE id=?",
                               (self.busy.why(row["src"]) or "connexion occupée", row["id"]))

    def _stopped(self, row):
        """Faut-il s'arrêter ? (pause, annulation, ou une lecture qui réclame l'abonnement)"""
        if row["id"] in self.stop_flags:
            return True
        if self.busy.why(row["src"]):
            self.stop_flags[row["id"]] = "occupe"
            return True
        return not self.alive

    def _http(self, db, row, url, part):
        """Téléchargement direct, repris là où il s'était arrêté si le fournisseur le permet."""
        if not url.startswith(("http://", "https://")):
            raise IOError("ce titre est déjà un fichier du serveur")
        os.makedirs(os.path.dirname(part), exist_ok=True)
        have = os.path.getsize(part) if os.path.exists(part) else 0
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=%d-" % have})
        resp = urllib.request.urlopen(req, timeout=30)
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
            db.execute("UPDATE download SET size=?, done=? WHERE id=?", (total or row["size"] or 0, done, row["id"]))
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

    def _ffmpeg(self, db, row, url, part, duration):
        """Replay : ffmpeg recopie le flux (sans réencodage). Pas de reprise : il recommence si on l'arrête."""
        os.makedirs(os.path.dirname(part), exist_ok=True)
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
        if url.startswith(("http://", "https://")):
            cmd += ["-user_agent", UA, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "8"]
        cmd += ["-i", url, "-map", "0", "-c", "copy"]
        if duration:
            cmd += ["-t", str(int(duration))]
        cmd += ["-f", "mpegts", part]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        last_t, last_b = time.time(), 0
        while proc.poll() is None:
            time.sleep(1)
            if self._stopped(row):
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                try:
                    os.remove(part)
                except OSError:
                    pass
                return False
            size = os.path.getsize(part) if os.path.exists(part) else 0
            t = time.time()
            if t - last_t >= 2:
                self.speed[row["id"]] = int((size - last_b) / (t - last_t))
                last_t, last_b = t, size
                with db:
                    db.execute("UPDATE download SET done=? WHERE id=?", (size, row["id"]))
        err = (proc.stderr.read() or b"").decode("utf-8", "replace").strip()
        if proc.returncode != 0 or not os.path.exists(part) or os.path.getsize(part) < 256 * 1024:
            raise IOError("le replay n'a pas pu être récupéré" + (" : " + err.splitlines()[-1][:200] if err else ""))
        return True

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
                self._start_rec(db, r, end - t)
            elif r["state"] == "encours" and r["id"] not in self.rec_procs:
                # le serveur a redémarré pendant l'enregistrement : on repart pour le temps qui reste
                if t < end - 30:
                    self._start_rec(db, r, end - t)
                else:
                    with db:
                        db.execute("UPDATE recording SET state='erreur', error='interrompu (redémarrage du serveur)' WHERE id=?",
                                   (r["id"],))
        for rid, (proc, part, final, src) in list(self.rec_procs.items()):
            if proc.poll() is None:
                continue
            del self.rec_procs[rid]
            self.busy.rec(src, -1)
            self.wake.set()
            ok = os.path.exists(part) and os.path.getsize(part) > 100 * 1024
            with db:
                if ok:
                    os.makedirs(os.path.dirname(final), exist_ok=True)
                    shutil.move(part, final)
                    db.execute("UPDATE recording SET state='fini', path=?, size=? WHERE id=?",
                               (final, os.path.getsize(final), rid))
                else:
                    err = (proc.stderr.read() or b"").decode("utf-8", "replace").strip().splitlines()
                    db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?",
                               ("le flux n'a rien donné" + (" : " + err[-1][:200] if err else ""), rid))
            if ok:
                self.app.after_download(final)

    def rec_name(self, r):
        when = time.strftime("%Y-%m-%d %Hh%M", time.localtime(r["start"]))
        return os.path.join("Enregistrements", safe(r["chan_name"]), "%s - %s.ts" % (safe(r["title"], 90), when))

    def _start_rec(self, db, r, seconds):
        base = get_dir(db, REC_KEY)
        err = check_dir(base)
        if err:
            with db:
                db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?", (err, r["id"]))
            return
        try:
            tgt = self.app.relay_target({"kind": "live", "id": str(r["chan"]), "_dl": "1", "preview": "1"})
        except Exception as e:
            with db:
                db.execute("UPDATE recording SET state='erreur', error=? WHERE id=?", ("chaîne introuvable : %s" % e, r["id"]))
            return
        src = tgt["src"]
        # l'enregistrement passe avant un téléchargement sur le même abonnement
        self.busy.rec(src, +1)
        part = os.path.join(base, TMP, "rec-%d.ts" % r["id"])
        os.makedirs(os.path.dirname(part), exist_ok=True)
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
        url = tgt["input"]
        if url.startswith(("http://", "https://")):
            cmd += ["-user_agent", UA, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_at_eof", "1",
                    "-reconnect_delay_max", "8"]
        cmd += ["-i", url, "-map", "0", "-c", "copy", "-t", str(int(max(30, seconds))), "-f", "mpegts", part]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.rec_procs[r["id"]] = (proc, part, os.path.join(base, self.rec_name(r)), src)
        with db:
            db.execute("UPDATE recording SET state='encours', error='' WHERE id=?", (r["id"],))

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
            p[0].terminate()            # ce qui est déjà enregistré est gardé
        if r["job"]:
            self.action(db, r["job"], "cancel")
        if r["state"] in ("prevu", "attente"):
            with db:
                db.execute("UPDATE recording SET state='annule' WHERE id=?", (rid,))
