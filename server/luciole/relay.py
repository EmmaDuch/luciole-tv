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

log = logging.getLogger("luciole.relay")

_lock = threading.Lock()
_current = {}            # src -> processus ffmpeg en cours


def have_ffmpeg():
    return shutil.which("ffmpeg") is not None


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


def start(src, url, user_agent):
    """Lance ffmpeg sur l'adresse du flux, après avoir libéré la place sur cet abonnement."""
    stop_src(src)
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-user_agent", user_agent,
           "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4",
           "-i", url, "-map", "0:v:0?", "-map", "0:a:0?",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ac", "2",
           "-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            bufsize=0)
    with _lock:
        _current[src] = proc
    log.info("relais : lecture ouverte (abonnement %s)", src)
    return proc


def release(src, proc):
    """Le navigateur a fermé la lecture : on libère la connexion, si c'est toujours la nôtre."""
    with _lock:
        mine = _current.get(src) is proc
        if mine:
            del _current[src]
    _stop(proc)
