"""Luciole : serveur IPTV pour téléviseur Samsung Tizen."""
__version__ = "1.2.0"
UA = "Luciole/" + __version__

# ---------- remix 113 : se présenter comme une application de lecture IPTV ----------
# Certains fournisseurs refusent (erreur 401 ou 403) les applications qu'ils ne connaissent pas. Luciole essaie alors,
# tout seul, de se présenter comme un lecteur courant, et retient celui qui marche, par adresse de fournisseur.
# Un abonnement peut aussi en imposer un (user_agent = "vlc", "smarters", "tivimate", "okhttp", ou un texte libre).
PLAYER_UAS = (("vlc", "VLC/3.0.21 LibVLC/3.0.21"),
              ("smarters", "IPTVSmartersPlayer"),
              ("tivimate", "TiviMate/5.1.6 (Android 11)"),
              ("okhttp", "okhttp/4.12.0"))
_ua_host = {}
_ua_file = None


def ua_value(v):
    """Valeur de la configuration -> en-tête User-Agent (None : celui de Luciole, ou celui trouvé tout seul)."""
    v = (v or "").strip()
    if not v or v.lower() in ("luciole", "auto"):
        return None
    return dict(PLAYER_UAS).get(v.lower(), v)


def _host(url):
    import urllib.parse
    try:
        return urllib.parse.urlsplit(url).netloc.lower()
    except ValueError:
        return ""


def ua_for(url):
    """L'en-tête à envoyer à ce fournisseur (pour l'API, les flux, ffmpeg)."""
    return _ua_host.get(_host(url), UA) if url else UA


def set_ua(url_or_host, ua, save=True):
    host = url_or_host if "/" not in url_or_host else _host(url_or_host)
    if not host:
        return
    _ua_host[host] = ua
    if save and _ua_file:
        import json
        try:
            with open(_ua_file, "w", encoding="utf-8") as f:
                json.dump({h: u for h, u in _ua_host.items() if u != UA}, f)
        except OSError:
            pass


def load_ua(path):
    """Les lecteurs trouvés lors des démarrages précédents (data/ua.json)."""
    global _ua_file
    _ua_file = path
    import json
    try:
        with open(path, encoding="utf-8") as f:
            _ua_host.update(json.load(f))
    except (OSError, ValueError):
        pass

import os as _os
if _os.name == "nt":
    # Windows : le serveur tourne sans fenêtre (pythonw) ; sans ce réglage, chaque ffmpeg lancé (enregistrement,
    # téléchargement, lecture web) ouvrirait une fenêtre noire
    import subprocess as _sp

    class _NoWindow(_sp.Popen):
        def __init__(self, *a, **k):
            k.setdefault("creationflags", 0x08000000)       # CREATE_NO_WINDOW
            super().__init__(*a, **k)

    _sp.Popen = _NoWindow
