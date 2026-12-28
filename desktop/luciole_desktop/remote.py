"""Télécommande par le serveur : un autre outil (domotique…) voit ce que l'appli lit et lui envoie des ordres
(lire une chaîne, un film, un épisode ; chaîne + / − ; pause ; arrêt). L'appli attend ses ordres par une longue
requête au serveur et lui dit ce qu'elle lit quand ça change."""
import random
import socket
import string
from urllib.parse import quote

from PySide6.QtCore import QObject, QTimer


class Remote(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.running = False
        self.fails = 0
        self.last = ""
        self.dev = app.settings.value("remote/id", "")
        if not self.dev:
            self.dev = "pc-" + "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))
            app.settings.setValue("remote/id", self.dev)
        self.reportT = QTimer(self, interval=2000, timeout=lambda: self.report(False))
        self.beatT = QTimer(self, interval=30000, timeout=lambda: self.report(True))

    def name(self):
        n = self.app.settings.value("remote/name", "")
        if n:
            return n
        try:
            host = socket.gethostname().split(".")[0]
        except OSError:
            host = ""
        return "Ordinateur" + (" · " + host if host else "")

    def start(self):
        if self.running:
            return
        self.running = True
        self.reportT.start()
        self.beatT.start()
        self._poll()
        self.report(True)

    # ---------- attente des ordres ----------
    def _poll(self):
        if not self.running or not self.app.api.base:
            self.running = False
            return
        path = "/api/remote/poll?wait=25&kind=desktop&dev=%s&name=%s" % (quote(self.dev), quote(self.name()))

        def ok(d):
            self.fails = 0
            for c in d.get("cmds") or []:
                try:
                    self.run(c)
                except Exception as e:          # un ordre raté ne bloque pas les suivants
                    self.app.toast("Ordre de la télécommande impossible : %s" % e)
            QTimer.singleShot(50, self._poll)

        def ko(e):
            self.fails += 1
            QTimer.singleShot(min(60000, 2000 * self.fails), self._poll)
        self.app.api.get(path, ok, ko, timeout=40000)

    # ---------- ce que l'appli lit ----------
    def _now(self):
        a = self.app
        p = a.player
        if a.stack.currentWidget() is not p or not p.ctx:
            return "idle", None
        try:
            paused = bool(p.video.player.get_flag("pause"))
        except Exception:
            paused = False
        st = "paused" if paused else ("playing" if p.playing else "buffering")
        if p.live:
            ch = p.cur() or {}
            return st, {"kind": "live", "id": ch.get("id")}
        prog = p.ctx.get("progress") or {}
        if not prog.get("id"):
            return st, {"kind": "file", "id": 0, "title": p.ctx.get("title") or ""}
        m = {"kind": prog.get("kind"), "id": prog.get("id"), "title": p.ctx.get("title") or ""}
        if prog.get("series_id"):
            m["series"] = prog["series_id"]
        try:
            m["position"] = round(p.video.player.get_float("time-pos") or 0)
            m["duration"] = round(p.video.player.get_float("duration") or 0)
        except Exception:
            pass
        return st, m

    def report(self, force):
        if not self.running:
            return
        st, media = self._now()
        key = "%s|%s" % (st, "%s:%s" % (media["kind"], media["id"]) if media else "")
        if not force and key == self.last:
            return
        self.last = key
        self.app.api.post("/api/remote/state", {"dev": self.dev, "name": self.name(), "kind": "desktop",
                                                 "state": st, "media": media}, lambda d: None, lambda e: None)

    # ---------- un ordre reçu ----------
    def run(self, c):
        a, p = self.app, self.app.player
        on = a.stack.currentWidget() is p and p.ctx
        cmd = c.get("cmd")
        if cmd == "stop":
            if on:
                p.back()
            return
        if cmd in ("pause", "resume"):
            if on:
                paused = bool(p.video.player.get_flag("pause"))
                if paused == (cmd == "resume"):
                    p.video.toggle_pause()
            return
        if cmd in ("next", "prev"):
            if on and p.live:
                p.zap(1 if cmd == "next" else -1)
            return
        if cmd != "play":
            return
        kind, item = c.get("kind"), c.get("id")
        if kind == "live":
            if on and p.live:
                chans = p.ctx["channels"]
                i = next((n for n, x in enumerate(chans) if x.get("id") == item), None)
                if i is not None:
                    p.ctx["idx"] = i
                    p.skip, p.src, p.retries = [], None, 0
                    return p._start()

            def got(d):
                chans = d.get("channels") or []
                i = next((n for n, x in enumerate(chans) if x.get("id") == item), None)
                if i is None:
                    return a.api.get("/api/channel?id=%s" % item, lambda ch: a.watch_live([ch], 0), self._err)
                a.watch_live(chans, i)
            a.api.get("/api/live?cat=all", got, self._err)
        elif kind == "movie":
            a.api.get("/api/movie?id=%s" % item, lambda d: a.play_movie(d), self._err)
        elif kind == "episode":
            def got_series(d):
                eps = [dict(e, season=s.get("season")) for s in d.get("seasons") or [] for e in s.get("episodes") or []]
                i = next((n for n, e in enumerate(eps) if e.get("id") == item), None)
                if i is None:
                    return a.toast("Épisode introuvable")
                a.play_episodes(d, eps, i)
            a.api.get("/api/series/detail?id=%s" % c.get("series"), got_series, self._err)

    def _err(self, e):
        self.app.toast(str(e))
