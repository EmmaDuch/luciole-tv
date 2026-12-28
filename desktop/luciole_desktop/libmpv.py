"""Liaison minimale avec libmpv (ctypes), sans dépendance Python en plus.

Linux : libmpv.so.2 (paquet « mpv » d'Arch). Windows, plus tard : mpv-2.dll / libmpv-2.dll posée à côté de l'appli.

On n'utilise que ce dont Luciole a besoin :
  - le client (options, commandes, propriétés, événements) ;
  - le rendu OpenGL (mpv dessine dans la zone OpenGL de Qt : marche sous Wayland comme sous X11).
"""
import ctypes
import ctypes.util
import os
import sys
import threading

# ---------- chargement de la bibliothèque ----------


def _load():
    names = []
    if sys.platform.startswith("win"):
        here = os.path.dirname(os.path.abspath(sys.argv[0] or __file__))
        for n in ("libmpv-2.dll", "mpv-2.dll", "mpv-1.dll"):
            names += [os.path.join(here, n), n]
    elif sys.platform == "darwin":
        names = ["libmpv.2.dylib", "libmpv.dylib"]
    else:
        names = ["libmpv.so.2", "libmpv.so.1", "libmpv.so"]
        found = ctypes.util.find_library("mpv")
        if found:
            names.insert(0, found)
    err = None
    for n in names:
        try:
            return ctypes.CDLL(n)
        except OSError as e:
            err = e
    raise OSError("libmpv introuvable (installez le paquet « mpv ») : %s" % err)


_lib = None


def lib():
    global _lib
    if _lib is None:
        _lib = _load()
        _setup(_lib)
    return _lib


# ---------- types C ----------

FMT_NONE, FMT_STRING, FMT_OSD_STRING, FMT_FLAG, FMT_INT64, FMT_DOUBLE, FMT_NODE = 0, 1, 2, 3, 4, 5, 6

EV_NONE, EV_SHUTDOWN, EV_LOG, EV_GET_REPLY, EV_SET_REPLY, EV_CMD_REPLY = 0, 1, 2, 3, 4, 5
EV_START_FILE, EV_END_FILE, EV_FILE_LOADED = 6, 7, 8
EV_IDLE, EV_TICK = 11, 14
EV_CLIENT_MESSAGE, EV_VIDEO_RECONFIG, EV_AUDIO_RECONFIG = 16, 17, 18
EV_SEEK, EV_PLAYBACK_RESTART, EV_PROPERTY_CHANGE = 20, 21, 22

END_EOF, END_STOP, END_QUIT, END_ERROR, END_REDIRECT = 0, 2, 3, 4, 5


class Event(ctypes.Structure):
    _fields_ = [("event_id", ctypes.c_int), ("error", ctypes.c_int),
                ("reply_userdata", ctypes.c_uint64), ("data", ctypes.c_void_p)]


class EventProperty(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("format", ctypes.c_int), ("data", ctypes.c_void_p)]


class EventEndFile(ctypes.Structure):
    _fields_ = [("reason", ctypes.c_int), ("error", ctypes.c_int)]


class LogMessage(ctypes.Structure):
    _fields_ = [("prefix", ctypes.c_char_p), ("level", ctypes.c_char_p), ("text", ctypes.c_char_p),
                ("log_level", ctypes.c_int)]


# rendu
R_INVALID, R_API_TYPE, R_OPENGL_INIT, R_OPENGL_FBO, R_FLIP_Y = 0, 1, 2, 3, 4


class RenderParam(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("data", ctypes.c_void_p)]


GET_PROC = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)
UPDATE_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p)


class OpenGLInit(ctypes.Structure):
    _fields_ = [("get_proc_address", GET_PROC), ("get_proc_address_ctx", ctypes.c_void_p)]


class OpenGLFbo(ctypes.Structure):
    _fields_ = [("fbo", ctypes.c_int), ("w", ctypes.c_int), ("h", ctypes.c_int), ("internal_format", ctypes.c_int)]


def _setup(L):
    vp, cp, ci = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
    L.mpv_create.restype = vp
    L.mpv_initialize.argtypes = [vp]
    L.mpv_terminate_destroy.argtypes = [vp]
    L.mpv_set_option_string.argtypes = [vp, cp, cp]
    L.mpv_set_property_string.argtypes = [vp, cp, cp]
    L.mpv_set_property.argtypes = [vp, cp, ci, vp]
    L.mpv_get_property.argtypes = [vp, cp, ci, vp]
    L.mpv_command.argtypes = [vp, ctypes.POINTER(cp)]
    L.mpv_command_async.argtypes = [vp, ctypes.c_uint64, ctypes.POINTER(cp)]
    L.mpv_observe_property.argtypes = [vp, ctypes.c_uint64, cp, ci]
    L.mpv_wait_event.argtypes = [vp, ctypes.c_double]
    L.mpv_wait_event.restype = ctypes.POINTER(Event)
    L.mpv_wakeup.argtypes = [vp]
    L.mpv_free.argtypes = [vp]
    L.mpv_error_string.argtypes = [ci]
    L.mpv_error_string.restype = cp
    L.mpv_request_log_messages.argtypes = [vp, cp]
    L.mpv_render_context_create.argtypes = [ctypes.POINTER(vp), vp, ctypes.POINTER(RenderParam)]
    L.mpv_render_context_render.argtypes = [vp, ctypes.POINTER(RenderParam)]
    L.mpv_render_context_set_update_callback.argtypes = [vp, UPDATE_CB, vp]
    L.mpv_render_context_update.argtypes = [vp]
    L.mpv_render_context_update.restype = ctypes.c_uint64
    L.mpv_render_context_report_swap.argtypes = [vp]
    L.mpv_render_context_free.argtypes = [vp]


class MpvError(Exception):
    pass


def _b(s):
    return s if isinstance(s, bytes) else str(s).encode("utf-8")


class Mpv:
    """Un lecteur mpv. on_event(nom, données) est appelé depuis un fil à part : à relayer vers Qt (signal)."""

    def __init__(self, on_event=None, **options):
        L = lib()
        self.L = L
        self.h = L.mpv_create()
        if not self.h:
            raise MpvError("mpv_create a échoué")
        for k, v in options.items():
            self.set_option(k.replace("_", "-"), v)
        self._check(L.mpv_initialize(self.h), "initialize")
        self.on_event = on_event
        self._props = {}
        self._alive = True
        self._thread = threading.Thread(target=self._loop, name="mpv-events", daemon=True)
        self._thread.start()

    def _check(self, rc, what):
        if rc < 0:
            raise MpvError("%s : %s" % (what, self.L.mpv_error_string(rc).decode("utf-8", "replace")))
        return rc

    # --- options, propriétés, commandes ---
    def set_option(self, name, value):
        if isinstance(value, bool):
            value = "yes" if value else "no"
        self._check(self.L.mpv_set_option_string(self.h, _b(name), _b(value)), "option " + name)

    def set(self, name, value):
        if isinstance(value, bool):
            value = "yes" if value else "no"
        rc = self.L.mpv_set_property_string(self.h, _b(name), _b(value))
        return rc >= 0

    def get_str(self, name):
        p = ctypes.c_char_p()
        if self.L.mpv_get_property(self.h, _b(name), FMT_STRING, ctypes.byref(p)) < 0 or not p.value:
            return None
        v = p.value.decode("utf-8", "replace")
        self.L.mpv_free(ctypes.cast(p, ctypes.c_void_p))
        return v

    def get_float(self, name):
        d = ctypes.c_double()
        if self.L.mpv_get_property(self.h, _b(name), FMT_DOUBLE, ctypes.byref(d)) < 0:
            return None
        return d.value

    def get_flag(self, name):
        f = ctypes.c_int()
        if self.L.mpv_get_property(self.h, _b(name), FMT_FLAG, ctypes.byref(f)) < 0:
            return None
        return bool(f.value)

    def command(self, *args):
        arr = (ctypes.c_char_p * (len(args) + 1))(*[_b(a) for a in args], None)
        return self.L.mpv_command(self.h, arr) >= 0

    def command_async(self, *args):
        arr = (ctypes.c_char_p * (len(args) + 1))(*[_b(a) for a in args], None)
        return self.L.mpv_command_async(self.h, 0, arr) >= 0

    def observe(self, name, fmt=FMT_DOUBLE):
        n = len(self._props) + 1
        self._props[n] = name
        self.L.mpv_observe_property(self.h, n, _b(name), fmt)

    # --- événements (fil à part) ---
    def _loop(self):
        L = self.L
        while self._alive:
            h = self.h
            if not h:
                break
            ev = L.mpv_wait_event(h, 1.0).contents
            eid = ev.event_id
            if eid == EV_NONE:
                continue
            if eid == EV_SHUTDOWN:
                break
            data = None
            name = None
            if eid == EV_PROPERTY_CHANGE and ev.data:
                pr = ctypes.cast(ev.data, ctypes.POINTER(EventProperty)).contents
                name = pr.name.decode("utf-8", "replace")
                if pr.data:
                    if pr.format == FMT_DOUBLE:
                        data = ctypes.cast(pr.data, ctypes.POINTER(ctypes.c_double)).contents.value
                    elif pr.format == FMT_FLAG:
                        data = bool(ctypes.cast(pr.data, ctypes.POINTER(ctypes.c_int)).contents.value)
                    elif pr.format == FMT_INT64:
                        data = ctypes.cast(pr.data, ctypes.POINTER(ctypes.c_int64)).contents.value
                    elif pr.format == FMT_STRING:
                        s = ctypes.cast(pr.data, ctypes.POINTER(ctypes.c_char_p)).contents.value
                        data = s.decode("utf-8", "replace") if s else None
                self._emit("prop", (name, data))
            elif eid == EV_END_FILE and ev.data:
                ef = ctypes.cast(ev.data, ctypes.POINTER(EventEndFile)).contents
                msg = L.mpv_error_string(ef.error).decode("utf-8", "replace") if ef.error < 0 else ""
                self._emit("end", (ef.reason, msg))
            elif eid == EV_LOG and ev.data:
                lm = ctypes.cast(ev.data, ctypes.POINTER(LogMessage)).contents
                self._emit("log", ((lm.level or b"").decode(), (lm.prefix or b"").decode(),
                                   (lm.text or b"").decode("utf-8", "replace").rstrip()))
            elif eid == EV_FILE_LOADED:
                self._emit("loaded", None)
            elif eid == EV_PLAYBACK_RESTART:
                self._emit("restart", None)
            elif eid == EV_VIDEO_RECONFIG:
                self._emit("video", None)
            elif eid == EV_IDLE:
                self._emit("idle", None)

    def _emit(self, name, data):
        if self.on_event:
            try:
                self.on_event(name, data)
            except Exception:       # un souci côté interface ne doit pas tuer le fil de mpv
                pass

    def request_log(self, level="warn"):
        self.L.mpv_request_log_messages(self.h, _b(level))

    def close(self):
        if not self.h:
            return
        self._alive = False
        self.L.mpv_wakeup(self.h)                 # le fil des événements sort de son attente…
        self._thread.join(3)                      # … et s'arrête avant que la poignée disparaisse
        h, self.h = self.h, None
        self.L.mpv_terminate_destroy(h)


class RenderContext:
    """Rendu OpenGL : mpv dessine dans le tampon d'image (FBO) que Qt lui donne."""

    def __init__(self, player, get_proc_address):
        L = lib()
        self.L = L
        self._gpa = GET_PROC(lambda _ctx, name: get_proc_address(name) or 0)
        self._init = OpenGLInit(self._gpa, None)
        api = ctypes.c_char_p(b"opengl")
        params = (RenderParam * 3)(
            RenderParam(R_API_TYPE, ctypes.cast(api, ctypes.c_void_p)),
            RenderParam(R_OPENGL_INIT, ctypes.cast(ctypes.pointer(self._init), ctypes.c_void_p)),
            RenderParam(R_INVALID, None))
        self._api = api
        self.ctx = ctypes.c_void_p()
        rc = L.mpv_render_context_create(ctypes.byref(self.ctx), player.h, params)
        if rc < 0:
            raise MpvError("rendu OpenGL : %s" % L.mpv_error_string(rc).decode())
        self._cb = None

    def on_update(self, fn):
        self._cb = UPDATE_CB(lambda _d: fn())
        self.L.mpv_render_context_set_update_callback(self.ctx, self._cb, None)

    def render(self, fbo, w, h, flip=True):
        f = OpenGLFbo(int(fbo), int(w), int(h), 0)
        flip_v = ctypes.c_int(1 if flip else 0)
        params = (RenderParam * 3)(
            RenderParam(R_OPENGL_FBO, ctypes.cast(ctypes.pointer(f), ctypes.c_void_p)),
            RenderParam(R_FLIP_Y, ctypes.cast(ctypes.pointer(flip_v), ctypes.c_void_p)),
            RenderParam(R_INVALID, None))
        self.L.mpv_render_context_render(self.ctx, params)

    def report_swap(self):
        self.L.mpv_render_context_report_swap(self.ctx)

    def free(self):
        if self.ctx:
            self.L.mpv_render_context_set_update_callback(self.ctx, UPDATE_CB(0), None)
            self.L.mpv_render_context_free(self.ctx)
            self.ctx = None
