"""Zone vidéo : mpv dessine dans un QOpenGLWidget (Wayland comme X11, sans fenêtre à part)."""
import ctypes
import ctypes.util
import os
import sys

from PySide6.QtCore import Qt, Signal, Slot, QTimer
from PySide6.QtGui import QOpenGLContext
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from . import libmpv

UA = "VLC/3.0.20 LibVLC/3.0.20"      # un lecteur courant : certains fournisseurs refusent les inconnus


def _native_gpa():
    """Adresse des fonctions OpenGL quand Qt ne la donne pas : EGL (Wayland), puis GLX (X11), puis Windows."""
    fns = []
    if sys.platform.startswith("win"):
        try:
            gl = ctypes.WinDLL("opengl32")
            wgl = gl.wglGetProcAddress
            wgl.restype, wgl.argtypes = ctypes.c_void_p, [ctypes.c_char_p]

            def f(name):
                a = wgl(name)
                if not a or a in (1, 2, 3, -1):
                    try:
                        a = ctypes.cast(getattr(gl, name.decode()), ctypes.c_void_p).value
                    except AttributeError:
                        a = 0
                return a or 0
            fns.append(f)
        except OSError:
            pass
    else:
        for libname, fn in (("EGL", "eglGetProcAddress"), ("GL", "glXGetProcAddressARB")):
            path = ctypes.util.find_library(libname)
            if not path:
                continue
            try:
                g = getattr(ctypes.CDLL(path), fn)
                g.restype, g.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
                fns.append(lambda name, g=g: g(name) or 0)
            except (OSError, AttributeError):
                pass
    return fns


LANGS = {"fre": "Français", "fra": "Français", "fr": "Français", "eng": "Anglais", "en": "Anglais",
         "dut": "Néerlandais", "nld": "Néerlandais", "nl": "Néerlandais", "ger": "Allemand", "deu": "Allemand",
         "de": "Allemand", "spa": "Espagnol", "es": "Espagnol", "ita": "Italien", "it": "Italien",
         "qad": "Audiodescription", "und": "", "mul": "Plusieurs langues", "por": "Portugais", "ara": "Arabe"}


def _lang(code):
    return LANGS.get((code or "").lower(), code or "")


class VideoWidget(QOpenGLWidget):
    """Événements de mpv relayés en signaux Qt (dans le fil de l'interface)."""
    mpvEvent = Signal(str, object)
    _redraw = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setMinimumSize(160, 90)
        self.setFocusPolicy(Qt.NoFocus)
        self.player = libmpv.Mpv(
            on_event=lambda n, d: self.mpvEvent.emit(n, d),
            vo="libmpv", hwdec="auto-safe", keep_open="no", idle="yes",
            user_agent=UA, cache="yes", demuxer_max_bytes="64MiB",
            network_timeout="15", input_default_bindings="no", input_vo_keyboard="no",
            msg_level="all=warn")
        # LUCIOLE_DEBUG=1 luciole : le journal de mpv dans le terminal (adresses masquées)
        self.player.request_log("v" if os.environ.get("LUCIOLE_DEBUG") else "error")
        for name in ("time-pos", "duration"):
            self.player.observe(name, libmpv.FMT_DOUBLE)
        for name in ("pause", "paused-for-cache", "core-idle", "seeking"):
            self.player.observe(name, libmpv.FMT_FLAG)
        self.player.observe("cache-buffering-state", libmpv.FMT_INT64)
        self.ctx = None
        self._gpa_native = None
        self._redraw.connect(self.update, Qt.QueuedConnection)

    # --- OpenGL ---
    def _gpa(self, name):
        c = QOpenGLContext.currentContext()
        addr = 0
        if c is not None:
            try:
                addr = c.getProcAddress(name)
                addr = int(addr) if addr else 0
            except (TypeError, ValueError):
                addr = 0
        if not addr:
            if self._gpa_native is None:
                self._gpa_native = _native_gpa()
            for f in self._gpa_native:
                addr = f(name)
                if addr:
                    break
        return addr

    def initializeGL(self):
        self.ctx = libmpv.RenderContext(self.player, self._gpa)
        self.ctx.on_update(self._redraw.emit)        # depuis le fil de mpv : on repasse par un signal

    def paintGL(self):
        if not self.ctx:
            return
        r = self.devicePixelRatioF()
        self.ctx.render(self.defaultFramebufferObject(), self.width() * r, self.height() * r, flip=True)

    # --- lecture ---
    def play(self, url, start=0, live=False, fast=True, aid="auto"):
        self.player.set("start", "+%d" % int(start) if start else "none")
        # piste son choisie d'avance (retenue pour cette chaîne) : pas de changement en cours de lecture,
        # donc pas de saccade ni de décalage
        self.player.set("aid", str(aid or "auto"))
        # direct : petite mémoire tampon pour démarrer vite ; films : plus large pour ne pas couper
        self.player.set("cache-secs", "6" if live else "30")
        # direct : mpv analyse le flux moins longtemps avant d'afficher l'image (démarrage plus rapide)
        # (fast=False : analyse normale, pour les chaînes dont le son arrive tard dans le flux)
        # direct sans son au démarrage rapide : analyse longue (le son de certaines chaînes arrive tard)
        self.player.set("demuxer-lavf-analyzeduration", ("1" if fast else "8") if live else "0")
        self.player.set("demuxer-lavf-probesize", "5000000" if fast or not live else "20000000")   # 5 Mo : valeur de libav
        self.player.set("demuxer-readahead-secs", "1" if live else "10")
        self.player.command("loadfile", url, "replace")
        self.player.set("pause", False)

    def has_audio(self):
        """Une piste son est-elle lue ? (None : on ne sait pas encore)"""
        n = self.player.get_str("track-list/count")
        if n is None:
            return None
        return self.player.get_str("current-tracks/audio/id") is not None

    def tech(self):
        """Ce que mpv lit : codecs, pistes, sortie son (touche I du lecteur)."""
        g = self.player.get_str
        out = []
        vc, w, h = g("current-tracks/video/codec"), g("width"), g("height")
        out.append("Vidéo : %s%s" % (vc or "aucune", " %sx%s" % (w, h) if w else ""))
        n = int(g("track-list/count") or 0)
        auds = []
        for i in range(n):
            if g("track-list/%d/type" % i) == "audio":
                auds.append("%s%s%s" % (g("track-list/%d/codec" % i) or "?",
                                        " " + g("track-list/%d/lang" % i) if g("track-list/%d/lang" % i) else "",
                                        " ✓" if g("track-list/%d/selected" % i) == "yes" else ""))
        out.append("Pistes son : %s" % (", ".join(auds) if auds else "aucune trouvée dans le flux"))
        ac = g("current-tracks/audio/codec")
        out.append("Son lu : %s · sortie %s · %s" % (ac or "aucun", g("current-ao") or "aucune",
                                                    g("audio-params/hr-channels") or g("audio-params/channels") or "?"))
        if g("mute") == "yes":
            out.append("(muet)")
        return "\n".join(out)

    def audio_tracks(self):
        """[(id, libellé, choisie)] des pistes son du flux."""
        return self.tracks("audio")

    def tracks(self, kind):
        """[(id, libellé, choisie)] des pistes « audio » ou « sub » du flux."""
        g = self.player.get_str
        out = []
        for i in range(int(g("track-list/count") or 0)):
            if g("track-list/%d/type" % i) != kind:
                continue
            tid = g("track-list/%d/id" % i)
            ch = g("track-list/%d/demux-channel-count" % i)
            lab = " ".join(x for x in (_lang(g("track-list/%d/lang" % i)), g("track-list/%d/title" % i),
                                       g("track-list/%d/codec" % i), ("%s canaux" % ch) if ch and ch != "2" else "",
                                       "(forcés)" if g("track-list/%d/forced" % i) == "yes" else "") if x)
            out.append((tid, lab or ("piste " + str(tid)), g("track-list/%d/selected" % i) == "yes"))
        return out

    def stop(self):
        self.player.command("stop")

    def toggle_pause(self):
        p = self.player.get_flag("pause")
        self.player.set("pause", not p)

    def seek(self, secs):
        self.player.command("seek", str(secs), "relative")

    def seek_to(self, pos):
        self.player.command("seek", str(pos), "absolute")

    def position(self):
        return self.player.get_float("time-pos") or 0

    def duration(self):
        return self.player.get_float("duration") or 0

    def volume_step(self, d):
        v = self.player.get_float("volume") or 100
        self.player.set("volume", str(max(0, min(130, v + d))))

    def cycle(self, what):
        self.player.command("cycle", what)

    def shutdown(self):
        self.makeCurrent()
        if self.ctx:
            self.ctx.free()
            self.ctx = None
        self.doneCurrent()
        self.player.close()
