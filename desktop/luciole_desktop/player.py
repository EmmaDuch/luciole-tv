"""Lecteur : la vidéo (mpv) avec, par-dessus, les infos de la chaîne et les commandes.

Direct : zapping ↑/↓ (ou Page préc./suiv.), numéro au clavier, secours automatique quand le flux coupe.
Touches : Espace pause, F plein écran, Échap/Retour revenir, ←/→ ±10 s hors direct, M muet, A piste audio,
S sous-titres, + / - volume, I infos.
"""
import os
import re
import time
from urllib.parse import quote

from PySide6.QtCore import Qt, QTimer, Signal, QEvent
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QProgressBar, QStackedLayout,
                               QSizePolicy)

from . import libmpv
from .video import VideoWidget

RETRY = (2000, 5000, 10000)


def _hide(text):
    """Pas d'identifiants du fournisseur dans le terminal : les adresses sont masquées."""
    return re.sub(r"https?://\S+", "<adresse>", text or "")          # nouvel essai sur la même source (pas de secours)


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def clock(s):
    s = int(max(0, s or 0))
    return ("%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


class PlayerPage(QWidget):
    closed = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.ctx = None              # {"live": True, "channels": [...], "idx": n} ou {"item": {...}, "kind": "movie"}
        self.src = None              # source jouée en direct (réponse du serveur)
        self.skip = []               # sources écartées pour cette chaîne
        self.retries = 0
        self.beat = None
        self.last_pos, self.last_tick = -1, time.time()
        self.digits = ""
        self.live = False
        self.playing = False

        lay = QStackedLayout(self)
        lay.setStackingMode(QStackedLayout.StackAll)
        self.video = VideoWidget(self)
        self.video.mpvEvent.connect(self._on_mpv)
        self.video.setMouseTracking(True)
        self.video.installEventFilter(self)

        # infos par-dessus la vidéo
        self.osd = QWidget(self)
        self.osd.setObjectName("osd")
        self.osd.setAttribute(Qt.WA_TranslucentBackground)
        self.osd.setMouseTracking(True)
        self.osd.installEventFilter(self)
        self.osd.setFocusPolicy(Qt.NoFocus)
        ov = QVBoxLayout(self.osd)
        ov.setContentsMargins(28, 24, 28, 24)
        top = QFrame()
        top.setObjectName("osdTop")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(20, 14, 20, 14)
        self.oNum = QLabel("")
        self.oNum.setObjectName("osdBig")
        self.oNum.setStyleSheet("font-size:34px")
        tl.addWidget(self.oNum)
        tv = QVBoxLayout()
        self.oTitle = QLabel("")
        self.oTitle.setObjectName("osdTitle")
        self.oSub = QLabel("")
        self.oSub.setObjectName("osdSub")
        self.oSub.setWordWrap(True)
        tv.addWidget(self.oTitle)
        tv.addWidget(self.oSub)
        tl.addLayout(tv, 1)
        self.oSrc = QLabel("")
        self.oSrc.setObjectName("osdSub")
        tl.addWidget(self.oSrc, 0, Qt.AlignTop)
        ov.addWidget(top)
        ov.addStretch(1)
        self.oStatus = QLabel("")
        self.oStatus.setObjectName("toast")
        self.oStatus.setAlignment(Qt.AlignCenter)
        self.oStatus.hide()
        ov.addWidget(self.oStatus, 0, Qt.AlignCenter)
        ov.addStretch(1)
        bot = QFrame()
        bot.setObjectName("osdBottom")
        bl = QHBoxLayout(bot)
        bl.setContentsMargins(20, 12, 20, 12)
        self.oPos = QLabel("")
        self.oPos.setObjectName("osdSub")
        self.oBar = QProgressBar()
        self.oBar.setTextVisible(False)
        self.oBar.setRange(0, 1000)
        self.oBar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.oDur = QLabel("")
        self.oDur.setObjectName("osdSub")
        self.oHelp = QLabel("")
        self.oHelp.setObjectName("osdSub")
        bl.addWidget(self.oPos)
        bl.addWidget(self.oBar, 1)
        bl.addWidget(self.oDur)
        bl.addSpacing(16)
        bl.addWidget(self.oHelp)
        ov.addWidget(bot)

        lay.addWidget(self.osd)
        lay.addWidget(self.video)
        self.osd.raise_()

        self.hideT = QTimer(self, singleShot=True, timeout=self._hide_osd)
        self.digitT = QTimer(self, singleShot=True, timeout=self._digits_go)
        self.beatT = QTimer(self, interval=60000, timeout=self._beat)
        self.healthT = QTimer(self, interval=1000, timeout=self._health)
        self.retryT = QTimer(self, singleShot=True, timeout=self._start)
        self.saveT = QTimer(self, interval=15000, timeout=self._save)
        self.uiT = QTimer(self, interval=1000, timeout=self._refresh_bar)

    # ---------- ouverture ----------
    def open_live(self, channels, idx):
        self.ctx = {"live": True, "channels": channels, "idx": idx}
        self.live = True
        self.skip, self.src, self.retries = [], None, 0
        self._start()

    def open_url(self, title, url, start=0, sub=""):
        """Fichier déjà résolu (enregistrement, fichier de la bibliothèque)."""
        self.ctx = {"live": False, "title": title, "url": url, "start": start, "sub": sub}
        self.live = False
        self.retries = 0
        self._start()

    def open_vod(self, ctx):
        """Film ou épisode : ctx = {title, sub, q (demande /api/play), progress {kind, id…}, from_start, next}."""
        self.ctx = dict(ctx, live=False)
        self.live = False
        self.retries = 0
        self._start()

    def cur(self):
        c = self.ctx or {}
        return c["channels"][c["idx"]] if c.get("live") else None

    def _start(self):
        self._stop_stream(release=False)
        self.retryT.stop()
        self._status("Chargement…")
        self.last_pos, self.last_tick = -1, time.time()
        if not self.live:
            self._fill_vod()
            self._show_osd()
            c = self.ctx
            if c.get("url"):
                return self._go_vod(c["url"], c.get("start") or 0)
            mine = c

            def ok(d):
                if self.ctx is not mine:
                    return
                url = self.app.api.media(d["url"]) if d.get("local") else d.get("url")
                if d.get("local") and d.get("playable") is False and d.get("note"):
                    self.app.toast(d["note"])
                self._set_beat(d.get("beat"))
                start = 0 if mine.get("from_start") else (d.get("start") or 0)
                mine["from_start"] = False          # un nouvel essai reprend où l'on en était
                self._go_vod(url, start)

            def ko(e):
                if e.status == 423:
                    return self.app.ask_pin(self._start, self.back)
                self._failed(str(e), final=e.status in (404, 409))
            self.app.api.get(c["q"], ok, ko)
            return
        ch = self.cur()
        self._fill_live(ch)
        self._show_osd()
        q = "/api/play?kind=live&id=%s" % ch["id"]
        if self.skip:
            q += "&skip=" + ",".join(str(s) for s in self.skip)
        want = ch["id"]

        def ok(d):
            if not self.ctx or not self.live or self.cur().get("id") != want:
                return
            self.src = d.get("source")
            self._fill_live(ch)
            url = self.app.api.media(d["url"]) if d.get("local") else d.get("url")
            if d.get("recording"):
                self.app.toast("Lecture depuis l'enregistrement en cours")
            self._set_beat(d.get("beat"))
            self.live_url = url
            # chaîne déjà vue sans son au démarrage rapide : analyse normale du flux d'office
            slow = ch["id"] in self.app.slow_probe
            aid = self._aid_for(ch)
            self.video.play(url, live=True, fast=not slow, aid=aid)
            self.audio_checked = slow and aid == "auto"
            self.playing = True
            self.healthT.start()
            self.uiT.start()

        def ko(e):
            if e.status == 423:
                return self.app.ask_pin(self._start, self.back)
            # 409 : aucun abonnement libre (enregistrement ou autre appareil) — réessayer ne sert à rien
            self._failed(str(e), final=e.status == 409)
        self.app.api.get(q, ok, ko)

    def _go_vod(self, url, start):
        ra = self.ctx.pop("resume_at", None)
        if ra:
            start = ra                                # nouvel essai après une coupure : on reprend au même endroit
        # langues retenues (dernier choix dans le menu Audio et sous-titres)
        self.video.player.set("alang", self.app.settings.value("audio/lang", "fre,fra,fr") + ",fre,fra,fr")
        sl = self.app.settings.value("sub/lang", "")
        self.video.player.set("slang", "" if sl == "no" else sl)
        self.video.player.set("sid", "no" if sl == "no" else "auto")
        self.video.play(url, start=start)
        self.playing = True
        self.last_pos, self.last_tick = -1, time.time()
        self.healthT.start()
        self.uiT.start()
        self.saveT.start()

    # ---------- infos ----------
    def _fill_live(self, ch):
        self.oNum.setText(str(ch.get("num") or ""))
        self.oNum.show()
        self.oTitle.setText(ch.get("name") or "")
        nw, nx = ch.get("now") or {}, ch.get("next") or {}
        sub = ""
        if nw.get("title"):
            sub = "%s – %s   %s" % (hm(nw["start"]), hm(nw["stop"]), nw["title"])
            if nx.get("title"):
                sub += "\nEnsuite %s   %s" % (hm(nx["start"]), nx["title"])
        self.oSub.setText(sub or "Pas d'information sur le programme")
        s = self.src or {}
        self.oSrc.setText(("Secours · " + " ".join(x for x in (s.get("provider"), s.get("quality")) if x))
                          if s.get("backup") else "")
        self.oHelp.setText("↑↓ chaînes · R enregistrer · O son et sous-titres · F plein écran · Échap retour")
        self._refresh_bar()

    def _fill_vod(self):
        self.oNum.hide()
        self.oTitle.setText(self.ctx.get("title") or "")
        self.oSub.setText(self.ctx.get("sub") or "")
        self.oSrc.setText("")
        self.oHelp.setText("←→ 10 s · ↑↓ 1 min · O son et sous-titres · F plein écran · Échap retour"
                           + (" · N épisode suivant" if self.ctx.get("next") else ""))

    def _refresh_bar(self):
        if self.live:
            nw = (self.cur() or {}).get("now") or {}
            if nw.get("start") and nw.get("stop"):
                t = time.time() + self.app.api.skew
                self.oBar.setValue(int(1000 * max(0, min(1, (t - nw["start"]) / max(1, nw["stop"] - nw["start"])))))
                self.oPos.setText(hm(nw["start"]))
                self.oDur.setText(hm(nw["stop"]))
            else:
                self.oBar.setValue(0)
                self.oPos.setText("")
                self.oDur.setText("")
            return
        pos, dur = self.video.position(), self.video.duration()
        self.oBar.setValue(int(1000 * pos / dur) if dur else 0)
        self.oPos.setText(clock(pos))
        self.oDur.setText("-" + clock(dur - pos) if dur else "")

    def _status(self, text):
        self.oStatus.setText(text)
        self.oStatus.setVisible(bool(text))

    def _show_osd(self, persist=False):
        self.osd.show()
        self.setCursor(Qt.ArrowCursor)
        self.hideT.stop()
        if not persist:
            self.hideT.start(4500)

    def _hide_osd(self):
        if self.oStatus.isVisible():
            return self.hideT.start(2000)
        self.osd.hide()
        if self.isFullScreenish():
            self.setCursor(Qt.BlankCursor)

    def isFullScreenish(self):
        return self.window().isFullScreen()

    # ---------- événements de mpv ----------
    def _on_mpv(self, name, data):
        if name == "prop":
            prop, val = data
            if prop == "time-pos" and val is not None:
                if abs(val - self.last_pos) > 0.05:
                    self.last_pos, self.last_tick = val, time.time()
                    if self.oStatus.text() in ("Chargement…", "Mise en mémoire…", "Recherche du son…", "Changement de piste son…"):
                        self._status("")
            elif prop == "paused-for-cache":
                if val:
                    self._status("Mise en mémoire…")
                elif self.oStatus.text() == "Mise en mémoire…":
                    self._status("")
        elif name == "restart":
            if self.live and not getattr(self, "audio_checked", True):
                self.audio_checked = True
                QTimer.singleShot(1500, self._check_audio)
            self.last_tick = time.time()
            if self.oStatus.text() == "Chargement…":
                self._status("")
            QTimer.singleShot(60000, self._healthy)
        elif name == "end":
            reason, msg = data
            if not self.playing:
                return
            if reason == libmpv.END_ERROR:
                self._failed(msg or "lecture impossible")
            elif reason == libmpv.END_EOF:
                if self.live:
                    self._failed("le flux s'est arrêté")
                else:
                    self._save(done=True)
                    nxt = (self.ctx or {}).get("next")
                    if nxt:
                        self._stop_stream(release=True)
                        self.app.toast("Épisode suivant")
                        nxt()
                    else:
                        self.back()
        elif name == "log":
            level, prefix, text = data
            if level in ("fatal", "error") or os.environ.get("LUCIOLE_DEBUG"):
                print("mpv %s [%s] %s" % (level, prefix, _hide(text)), flush=True)

    def _check_audio(self):
        """Démarrage rapide (analyse courte) : sur certaines chaînes, la piste son n'a pas encore été vue.
        Pas de son -> on relance la chaîne avec l'analyse normale, et on s'en souvient pour elle."""
        if not self.playing or not self.live:
            return
        if self.video.has_audio() is False:
            ch = self.cur()
            if self._aid_for(ch) != "auto":
                # la piste retenue n'existe pas sur cette source (secours) : piste par défaut
                self.app.settings.remove("audio/%s" % ch["id"])
                self.audio_checked = False
                self._status("Recherche du son…")
                return self.video.play(self.live_url, live=True, fast=ch["id"] not in self.app.slow_probe)
            self.app.slow_probe.add(ch["id"])
            self.app.settings.setValue("live/slowProbe", ",".join(str(x) for x in self.app.slow_probe))
            self._status("Recherche du son…")
            self.video.play(self.live_url, live=True, fast=False, aid=self._aid_for(ch))

    def _aid_for(self, ch):
        return self.app.settings.value("audio/%s" % ch["id"], "auto")

    def next_audio(self):
        """Piste son suivante. En direct, elle est retenue pour la chaîne et le flux est rouvert avec elle
        (changer de piste en pleine lecture donne des saccades et un son décalé sur certains flux)."""
        tracks = self.video.audio_tracks()
        if len(tracks) < 2:
            return self.app.toast("Une seule piste son sur cette chaîne" if tracks else "Aucune piste son")
        cur = next((i for i, t in enumerate(tracks) if t[2]), -1)
        tid, label, _ = tracks[(cur + 1) % len(tracks)]
        self.app.toast("Son : %s" % label)
        if not self.live:
            return self.video.player.set("aid", tid)
        ch = self.cur()
        self.app.settings.setValue("audio/%s" % ch["id"], tid)
        self._status("Changement de piste son…")
        self.video.play(self.live_url, live=True, fast=ch["id"] not in self.app.slow_probe, aid=tid)

    def tracks_menu(self):
        """Menu Audio et sous-titres (touche O, T ou Menu ; clic droit sur la vidéo)."""
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.setStyleSheet("QMenu{background:#151A17;border:1px solid #252D28;padding:6px;font-size:15px}"
                        "QMenu::item{padding:8px 26px 8px 14px;border-radius:8px}"
                        "QMenu::item:selected{background:#26331C;color:#B6F23A}")
        auds = self.video.tracks("audio")
        subs = self.video.tracks("sub")
        t = m.addAction("SON")
        t.setEnabled(False)
        for tid, label, on in auds:
            a = m.addAction(("✓  " if on else "     ") + label)
            a.triggered.connect(lambda _c=False, tid=tid: self._set_audio(tid))
        if not auds:
            m.addAction("     aucune piste son").setEnabled(False)
        m.addSeparator()
        t = m.addAction("SOUS-TITRES")
        t.setEnabled(False)
        none_on = not any(on for _t, _l, on in subs)
        a = m.addAction(("✓  " if none_on else "     ") + "Aucun")
        a.triggered.connect(lambda: self._set_sub("no"))
        for tid, label, on in subs:
            a = m.addAction(("✓  " if on else "     ") + label)
            a.triggered.connect(lambda _c=False, tid=tid: self._set_sub(tid))
        self._show_osd(persist=True)
        m.exec(self.mapToGlobal(self.rect().center() - m.sizeHint().center()))
        self._show_osd()
        self.setFocus()

    def _set_audio(self, tid):
        if self.live:
            ch = self.cur()
            self.app.settings.setValue("audio/%s" % ch["id"], tid)
            self._status("Changement de piste son…")
            return self.video.play(self.live_url, live=True, fast=ch["id"] not in self.app.slow_probe, aid=tid)
        self.video.player.set("aid", tid)
        lang = self.video.player.get_str("current-tracks/audio/lang")
        if lang:
            self.app.settings.setValue("audio/lang", lang)      # films et séries : la langue préférée

    def _set_sub(self, tid):
        self.video.player.set("sid", tid)
        lang = self.video.player.get_str("current-tracks/sub/lang") if tid != "no" else "no"
        if not self.live and lang:
            self.app.settings.setValue("sub/lang", lang)

    def record_now(self):
        """R pendant le direct : enregistre le programme en cours, sur la source qu'on regarde."""
        ch = self.cur()
        nw = ch.get("now") or {}
        if not nw.get("start"):
            return self.app.toast("Pas d'information sur le programme : enregistrement impossible")

        def ok(d):
            self.app.toast("Déjà programmé" if d.get("already") else "Enregistrement de « %s » lancé" % nw.get("title"))

        self.app.api.post("/api/recordings/add", {
            "chan": ch["id"], "start": nw["start"], "stop": nw["stop"], "title": nw.get("title") or "",
            "mode": "direct", "now": 1, "source": (self.src or {}).get("id") or 0},
            ok, lambda e: self.app.toast("Enregistrement impossible : %s" % e))

    def _healthy(self):
        if self.playing and time.time() - self.last_tick < 5:
            self.retries = 0

    def _health(self):
        """Image figée : en direct, au bout de 12 s (8 s s'il y a un secours), on considère la coupure ;
        en film, au bout de 40 s (on garde la position pour le nouvel essai)."""
        if not self.playing:
            return
        if not self.live:
            if self.video.player.get_flag("pause") or self.video.player.get_flag("seeking"):
                self.last_tick = time.time()
            elif time.time() - self.last_tick > (40 if self.last_pos >= 0 else 45):
                self._failed("la lecture s'est figée")
            return
        if self.video.player.get_flag("pause"):
            self.last_tick = time.time()
            return
        limit = 8 if self._has_backup() else 12
        if self.last_pos >= 0 and time.time() - self.last_tick > limit:
            self._failed("le flux s'est figé")
        elif self.last_pos < 0 and time.time() - self.last_tick > 25:
            self._failed("le flux ne démarre pas")

    def _has_backup(self):
        return bool(self.live and self.src and (self.src.get("left") or 0) > 0)

    def _failed(self, msg, final=False):
        if not self.live and self.ctx and self.last_pos > 5:
            self.ctx["resume_at"] = self.last_pos
        self._stop_stream(release=True)
        if self.live and not final and self._has_backup():
            ch = self.cur()
            self.app.api.post("/api/live/fail", {"id": self.src.get("id"), "main": ch["id"], "why": msg or ""})
            self.skip.append(self.src.get("id"))
            self.app.toast("%s : coupure, passage sur une autre source" % ch.get("name"))
            self._status("Passage sur une autre source…")
            self.retryT.start(300)
            return
        if not final and self.retries < len(RETRY):
            d = RETRY[self.retries]
            self.retries += 1
            self._status("%s — nouvel essai dans %d s" % (msg, d // 1000))
            self._show_osd(persist=True)
            self.retryT.start(d)
            return
        self._status("Lecture impossible : %s" % msg)
        self._show_osd(persist=True)

    # ---------- abonnement occupé (le serveur met ses téléchargements en pause) ----------
    def _set_beat(self, b):
        self._release_beat()
        if b:
            self.beat = b
            self.beatT.start()

    def _beat(self):
        if self.beat:
            self.app.api.get("/api/beat?b=" + quote(str(self.beat)))

    def _release_beat(self):
        if self.beat:
            self.app.api.get("/api/beat?stop=1&b=" + quote(str(self.beat)))
        self.beat = None
        self.beatT.stop()

    def _stop_stream(self, release=True):
        self.playing = False
        self.healthT.stop()
        self.uiT.stop()
        self.video.stop()
        if release:
            self._release_beat()

    # ---------- progression (films, épisodes, enregistrements) ----------
    def _save(self, done=False):
        c = self.ctx or {}
        prog = c.get("progress")
        if self.live or not prog:
            return
        d = self.video.duration() or prog.get("duration") or 0
        pos = d if done else self.video.position()
        if not d or pos < 5:
            return
        body = dict(prog, position=pos, duration=d)
        self.app.api.post("/api/progress", body)

    # ---------- commandes ----------
    def zap(self, step):
        if not self.live:
            return
        c = self.ctx
        c["idx"] = (c["idx"] + step) % len(c["channels"])
        self.skip, self.src, self.retries = [], None, 0
        self._start()

    def _digits_go(self):
        if not self.live or not self.digits:
            return
        n = int(self.digits)
        self.digits = ""
        chans = self.ctx["channels"]
        i = next((i for i, c in enumerate(chans) if c.get("num") == n), None)
        if i is None:
            self.app.toast("Pas de chaîne n° %d dans cette liste" % n)
            self._fill_live(self.cur())
            return
        self.ctx["idx"] = i
        self.skip, self.src, self.retries = [], None, 0
        self._start()

    def back(self):
        self._save()
        self._stop_stream(release=True)
        self.retryT.stop()
        self.saveT.stop()
        self._status("")
        self.setCursor(Qt.ArrowCursor)
        self.closed.emit()

    def keyPressEvent(self, e):
        k, t = e.key(), e.text()
        self._show_osd()
        if k in (Qt.Key_Escape, Qt.Key_Backspace, Qt.Key_Back):
            if self.window().isFullScreen() and k == Qt.Key_Escape and self.app.settings.value("ui/fsExitFirst", True, bool):
                return self.app.toggle_fullscreen()
            return self.back()
        if k in (Qt.Key_Space, Qt.Key_MediaPlay, Qt.Key_MediaPause, Qt.Key_MediaTogglePlayPause, Qt.Key_K):
            return self.video.toggle_pause()
        if k == Qt.Key_F or k == Qt.Key_F11:
            return self.app.toggle_fullscreen()
        if k in (Qt.Key_Up, Qt.Key_PageUp):
            return self.zap(-1) if self.live else self.video.seek(60)
        if k in (Qt.Key_Down, Qt.Key_PageDown):
            return self.zap(1) if self.live else self.video.seek(-60)
        if k == Qt.Key_Left and not self.live:
            return self.video.seek(-10)
        if k == Qt.Key_Right and not self.live:
            return self.video.seek(10)
        if k == Qt.Key_N and not self.live and (self.ctx or {}).get("next"):
            self._save()
            self._stop_stream(release=True)
            return self.ctx["next"]()
        if k == Qt.Key_M or k == Qt.Key_VolumeMute:
            return self.video.cycle("mute")
        if k in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_VolumeUp):
            return self.video.volume_step(5)
        if k in (Qt.Key_Minus, Qt.Key_VolumeDown):
            return self.video.volume_step(-5)
        if k == Qt.Key_A:
            return self.next_audio()
        if k in (Qt.Key_O, Qt.Key_Menu, Qt.Key_T):
            return self.tracks_menu()
        if k == Qt.Key_R and self.live:
            return self.record_now()
        if k == Qt.Key_S:
            return self.video.cycle("sid")
        if k == Qt.Key_I:
            # infos techniques : ce que mpv a trouvé dans le flux (pour comprendre une chaîne sans son)
            self._status(self.video.tech())
            QTimer.singleShot(8000, lambda: self.oStatus.text().startswith("Vidéo :") and self._status(""))
            return self._show_osd(persist=False)
        if t and t.isdigit() and self.live:
            self.digits = (self.digits + t)[-4:]
            self.oNum.setText(self.digits + "–")
            self.digitT.start(1500)
            return
        super().keyPressEvent(e)

    def eventFilter(self, obj, ev):
        et = ev.type()
        if et == QEvent.MouseMove:
            self._show_osd()
        elif et == QEvent.MouseButtonPress and ev.button() == Qt.RightButton:
            self.tracks_menu()
            return True
        elif et == QEvent.MouseButtonDblClick:
            self.app.toggle_fullscreen()
            return True
        elif et == QEvent.Wheel and self.live:
            self.zap(-1 if ev.angleDelta().y() > 0 else 1)
            return True
        return super().eventFilter(obj, ev)

    def mouseMoveEvent(self, e):
        self._show_osd()
        super().mouseMoveEvent(e)

    def shutdown(self):
        self._release_beat()
        self.video.shutdown()
