"""Relais de lecture pour la page web (tableau de bord).

Le navigateur ne lit pas le .ts d'un abonnement : ffmpeg le recopie en MP4 fragmenté (la vidéo telle quelle,
le son converti en AAC) et le serveur le passe au navigateur au fil de l'eau.

Une seule connexion par abonnement : avant d'en ouvrir une nouvelle, l'ancienne est fermée et on attend que
ffmpeg soit vraiment sorti. C'est ce qui manquait à l'ancien essai « lecteur-web » : avec un abonnement limité
à une connexion, la deuxième chaîne restait noire tant que la première tenait encore la place.
"""
import logging
import shutil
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


def start(src, url, user_agent, ss=0):
    """Lance ffmpeg sur l'adresse du flux, après avoir libéré la place sur cet abonnement.
    ss : position de départ en secondes (reprise d'un film)."""
    if src is not None:
        stop_src(src)
    local = not url.startswith(("http://", "https://"))
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    if not local:
        cmd += ["-user_agent", user_agent, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
    if ss:
        cmd += ["-ss", str(int(ss))]
    cmd += ["-i", url, "-map", "0:v:0?", "-map", "0:a:0?",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ac", "2",
           "-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            bufsize=0)
    if src is not None:
        with _lock:
            _current[src] = proc
    log.info("relais : lecture ouverte (abonnement %s)", src)
    return proc


def release(src, proc):
    """Le navigateur a fermé la lecture : on libère la connexion, si c'est toujours la nôtre."""
    with _lock:
        if src is not None and _current.get(src) is proc:
            del _current[src]
    _stop(proc)
