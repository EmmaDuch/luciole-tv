"""Relais de lecture pour la page web (tableau de bord).

Le navigateur ne lit pas le .ts d'un abonnement : ffmpeg le recopie en MP4 fragmenté (la vidéo telle quelle,
le son converti en AAC) et le serveur le passe au navigateur au fil de l'eau.

Une seule connexion par abonnement : avant d'en ouvrir une nouvelle, l'ancienne est fermée et on attend que
ffmpeg soit vraiment sorti. C'est ce qui manquait à l'ancien essai « lecteur-web » : avec un abonnement limité
à une connexion, la deuxième chaîne restait noire tant que la première tenait encore la place.
"""
import logging
import json
import os
import re
import shutil
import tempfile
import time
import subprocess
import threading
import urllib.request

log = logging.getLogger("luciole.relay")

_lock = threading.Lock()
_current = {}            # src -> processus ffmpeg en cours


def have_ffmpeg():
    return shutil.which("ffmpeg") is not None


class Direct:
    """Connexion directe vers le fournisseur (sans ffmpeg) : on la ferme pour libérer la place."""
    def __init__(self, resp):
        self.resp = resp
        self.closed = False

    def poll(self):
        return 0 if self.closed else None

    def terminate(self):
        self.closed = True
        try:
            self.resp.close()
        except Exception:      # déjà fermée, ou fermée pendant une lecture dans l'autre fil
            pass

    def wait(self, timeout=None):
        return 0

    kill = terminate


def _stop(proc):
    f = getattr(proc, "_errf", None)
    if f and proc.poll() is not None:
        f.close()
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
    if f:
        f.close()


def stop_src(src):
    """Ferme la lecture en cours sur cet abonnement (bouton Arrêter, ou avant une autre chaîne)."""
    with _lock:
        old = _current.pop(src, None)
    if old:
        _stop(old)
        log.info("relais : connexion fermée (abonnement %s)", src)
    return bool(old)


def stop_all():
    with _lock:
        srcs = list(_current)
    return sum(1 for src in srcs if stop_src(src))


def open_direct(src, url, user_agent, rng=None, timeout=20):
    """Ouvre le flux tel quel (relais « direct ») : pas de conversion, démarrage plus rapide.
    rng : l'en-tête Range du navigateur, pour avancer dans un film."""
    if src is not None:
        stop_src(src)
    headers = {"User-Agent": user_agent}
    if rng:
        headers["Range"] = rng
    resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)
    handle = Direct(resp)
    if src is not None:
        with _lock:
            _current[src] = handle
    log.info("relais direct : lecture ouverte (abonnement %s)", src)
    return resp, handle


SUBS_DIR = os.path.join(tempfile.gettempdir(), "luciole-subs")
TEXT_SUBS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text", "microdvd", "subviewer"}


def subs_path(key):
    """Fichier WebVTT d'une lecture (clé donnée par la page : lettres et chiffres seulement)."""
    if not re.fullmatch(r"[A-Za-z0-9]{6,40}", key or ""):
        return None
    return os.path.join(SUBS_DIR, key + ".vtt")


def _clean_subs():
    """Les sous-titres de plus de 12 h sont effacés."""
    try:
        for f in os.listdir(SUBS_DIR):
            p = os.path.join(SUBS_DIR, f)
            if time.time() - os.path.getmtime(p) > 12 * 3600:
                os.remove(p)
    except OSError:
        pass


def probe(url, user_agent, timeout=10):
    """Pistes son et sous-titres d'un film ou d'un épisode, et sa durée (ffprobe ne lit que le début du fichier)."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", "-probesize", "8M", "-analyzeduration", "6M"]
    if url.startswith(("http://", "https://")):
        cmd += ["-user_agent", user_agent]
    try:
        r = subprocess.run(cmd + [url], capture_output=True, timeout=timeout)
        info = json.loads(r.stdout or b"{}")
        streams = info.get("streams") or []
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    audio, subs = [], []
    for st in streams:
        tags, disp = st.get("tags") or {}, st.get("disposition") or {}
        lang = (tags.get("language") or "").lower()
        title = tags.get("title") or tags.get("handler_name") or ""
        if st.get("codec_type") == "audio":
            audio.append({"i": len(audio), "lang": lang, "title": title, "codec": st.get("codec_name") or "",
                          "channels": st.get("channels") or 0, "default": bool(disp.get("default"))})
        elif st.get("codec_type") == "subtitle":
            subs.append({"i": len(subs), "lang": lang, "title": title, "codec": st.get("codec_name") or "",
                         "text": (st.get("codec_name") or "") in TEXT_SUBS,
                         "forced": bool(disp.get("forced")), "default": bool(disp.get("default"))})
    try:                                                 # durée totale : la barre de la page web en a besoin
        dur = float((info.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0
    return {"audio": audio, "subs": subs, "duration": int(dur) if dur > 0 else 0}


def keyframe_before(url, user_agent, ss, timeout=8):
    """Temps de l'image clé où ffmpeg reprendra la lecture pour une position ss (la première après le saut)."""
    cmd = ["ffprobe", "-v", "error", "-read_intervals", "%d%%+#1" % int(ss), "-select_streams", "v:0",
           "-show_entries", "packet=pts_time", "-of", "csv=p=0"]
    if url.startswith(("http://", "https://")):
        cmd += ["-user_agent", user_agent]
    try:
        out = subprocess.run(cmd + [url], capture_output=True, timeout=timeout).stdout.decode().split()
        return float(out[0].strip(",")) if out else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def start(src, url, user_agent, ss=0, audio=0, sub=None, subkey=None):
    """Lance ffmpeg sur l'adresse du flux, après avoir libéré la place sur cet abonnement.
    ss : position de départ en secondes (reprise d'un film) ; audio : numéro de la piste son ;
    sub + subkey : une piste de sous-titres texte, écrite au fur et à mesure en WebVTT (une seule lecture du flux)."""
    if src is not None:
        stop_src(src)
    local = not url.startswith(("http://", "https://"))
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    if not local:
        cmd += ["-user_agent", user_agent, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
    vtt = subs_path(subkey) if sub is not None else None
    shift = 0.0
    if ss:
        # La vidéo copiée telle quelle ne peut repartir que d'une image clé, souvent quelques secondes avant ss.
        # Sans -noaccurate_seek, le son, lui, repartait pile à ss : image en retard sur le son (décalage).
        # Avec, image et son repartent ensemble de l'image clé.
        cmd += ["-noaccurate_seek", "-ss", str(int(ss))]
        if vtt:
            kf = keyframe_before(url, user_agent, ss)
            if kf is not None and 0 <= ss - kf < 60:
                shift = ss - kf             # les sous-titres se calent sur l'image clé, comme la vidéo
    cmd += ["-i", url, "-map", "0:v:0?", "-map", "0:a:%d?" % max(0, int(audio or 0)),
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ac", "2",
           # negative_cts_offsets : sans liste de montage (MP4 en flux), réduit le retard de l'image sur le son
           # dû aux images B
           "-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof+negative_cts_offsets", "pipe:1"]
    if vtt:
        os.makedirs(SUBS_DIR, exist_ok=True)
        _clean_subs()
        cmd += ["-map", "0:s:%d" % int(sub), "-c:s", "webvtt", "-flush_packets", "1"]
        if shift:
            cmd += ["-output_ts_offset", "%.3f" % shift]
        cmd += ["-f", "webvtt", "-y", vtt]
    errf = tempfile.TemporaryFile()               # la dernière erreur de ffmpeg, pour le journal (pas de tuyau à vider)
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errf, bufsize=0)
    proc._errf = errf
    if src is not None:
        with _lock:
            _current[src] = proc
    log.info("relais : lecture ouverte (abonnement %s)", src)
    return proc


def last_error(proc):
    """La dernière ligne écrite par ffmpeg sur sa sortie d'erreur ('' sinon)."""
    f = getattr(proc, "_errf", None)
    if not f:
        return ""
    try:
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            pass
        f.seek(0)
        lines = f.read().decode("utf-8", "replace").strip().splitlines()
        # l'adresse du flux contient les identifiants : on ne la garde jamais dans un message
        return re.sub(r"https?://\S+", "<adresse>", lines[-1])[:200] if lines else ""
    except (OSError, ValueError):
        return ""


def release(src, proc):
    """Le navigateur a fermé la lecture : on libère la connexion, si c'est toujours la nôtre."""
    with _lock:
        if src is not None and _current.get(src) is proc:
            del _current[src]
    _stop(proc)
