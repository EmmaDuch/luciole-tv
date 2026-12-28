"""Guide TV : grille des programmes (chaînes en lignes, heures en colonnes), fiche d'un programme.

Souris : clic sur un programme = sa fiche ; molette = défiler, Maj+molette = avancer dans le temps.
Clavier / télécommande : flèches pour aller de programme en programme, Entrée = fiche, Page préc./suiv. = 2 h.
"""
import time
from urllib.parse import quote

from PySide6.QtCore import Qt, QRect, QRectF, Signal, QTimer, QPoint
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPixmap, QPen
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel, QComboBox, QPushButton, QScrollArea,
                               QDialog, QFrame, QAbstractScrollArea)

from . import theme

ROW = 66          # hauteur d'une chaîne
HEAD = 40         # bandeau des heures
CHW = 230         # colonne des chaînes
PX_MIN = 6        # pixels par minute (3 h = 1080 px)
HOURS = 6         # durée chargée d'un coup


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


JOURS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")


def day(ts):
    t = time.localtime(ts)
    today = time.localtime()
    if t.tm_yday == today.tm_yday and t.tm_year == today.tm_year:
        return "Aujourd'hui"
    return "%s %02d/%02d" % (JOURS[t.tm_wday], t.tm_mday, t.tm_mon)


class Grid(QAbstractScrollArea):
    """Toute la grille dessinée à la main (rapide même avec des centaines de chaînes)."""
    picked = Signal(dict, dict)          # chaîne, programme
    wantMore = Signal(int)               # +1 : plus tard, -1 : plus tôt

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.chans, self.start, self.end = [], 0, 0
        self.sel = (0, None)             # (ligne, début du programme)
        self.logos = {}
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.hover = None
        self.horizontalScrollBar().valueChanged.connect(self.viewport().update)
        self.verticalScrollBar().valueChanged.connect(self.viewport().update)
        self.verticalScrollBar().setSingleStep(ROW // 2)
        self.horizontalScrollBar().setSingleStep(60)
        self.tick = QTimer(self, interval=30000, timeout=self.viewport().update)
        self.tick.start()

    # --- données ---
    def set_data(self, chans, start, end):
        self.chans, self.start, self.end = chans, start, end
        for ch in chans:
            if ch.get("logo") and ch["id"] not in self.logos:
                self.app.api.pixmap(ch["logo"], lambda pm, cid=ch["id"]: self._logo(cid, pm))
        self._ranges()
        self.viewport().update()

    def _logo(self, cid, pm):
        self.logos[cid] = pm
        self.viewport().update()

    def _ranges(self):
        w = int((self.end - self.start) / 60 * PX_MIN)
        h = len(self.chans) * ROW
        self.verticalScrollBar().setRange(0, max(0, h - (self.viewport().height() - HEAD)))
        self.verticalScrollBar().setPageStep(self.viewport().height() - HEAD)
        self.horizontalScrollBar().setRange(0, max(0, w - (self.viewport().width() - CHW)))
        self.horizontalScrollBar().setPageStep(self.viewport().width() - CHW)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._ranges()

    def x_of(self, ts):
        return CHW + (ts - self.start) / 60 * PX_MIN - self.horizontalScrollBar().value()

    def ts_of(self, x):
        return self.start + (x - CHW + self.horizontalScrollBar().value()) / PX_MIN * 60

    def scroll_to_time(self, ts):
        self.horizontalScrollBar().setValue(int(max(0, (ts - self.start) / 60 * PX_MIN - 60)))

    def now(self):
        return time.time() + self.app.api.skew

    # --- dessin ---
    def paintEvent(self, _e):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        vw, vh = self.viewport().width(), self.viewport().height()
        p.fillRect(0, 0, vw, vh, QColor(theme.BG))
        f = QFont(self.font())
        top = self.verticalScrollBar().value()
        first = max(0, top // ROW)
        last = min(len(self.chans), (top + vh) // ROW + 2)
        t0, t1 = self.ts_of(CHW), self.ts_of(vw)
        for r in range(first, last):
            y = HEAD + r * ROW - top
            ch = self.chans[r]
            p.setPen(QColor(theme.LINE))
            p.drawLine(0, y + ROW - 1, vw, y + ROW - 1)
            p.setClipRect(CHW, HEAD, vw - CHW, vh - HEAD)
            for pg in ch.get("programmes") or []:
                if pg["stop"] <= t0 or pg["start"] >= t1:
                    continue
                x0 = max(CHW, self.x_of(pg["start"]))
                x1 = min(vw, self.x_of(pg["stop"]))
                rect = QRectF(x0 + 2, y + 4, max(0, x1 - x0 - 4), ROW - 9)
                live = pg["start"] <= self.now() < pg["stop"]
                sel = self.sel == (r, pg["start"]) and self.hasFocus()
                hov = self.hover == (r, pg["start"])
                p.setPen(QPen(QColor(theme.ACCENT), 2) if sel else Qt.NoPen)
                p.setBrush(QColor("#2C3A20" if sel else "#22301B" if live else "#1E2521" if hov else "#171D19"))
                p.drawRoundedRect(rect, 8, 8)
                if rect.width() > 24:
                    f.setPixelSize(14)
                    f.setWeight(QFont.DemiBold)
                    p.setFont(f)
                    p.setPen(QColor(theme.ACCENT if sel else "#F0F4F1" if live else theme.TEXT))
                    tr = rect.adjusted(10, 6, -8, -24).toRect()
                    p.drawText(tr, Qt.AlignLeft | Qt.AlignTop, QFontMetrics(f).elidedText(pg.get("title") or "", Qt.ElideRight, tr.width()))
                    f.setWeight(QFont.Normal)
                    f.setPixelSize(12)
                    p.setFont(f)
                    p.setPen(QColor(theme.MUTED))
                    sub = "%s – %s" % (hm(pg["start"]), hm(pg["stop"]))
                    if pg.get("rec"):
                        sub = "● " + sub
                    p.drawText(rect.adjusted(10, 28, -8, -4).toRect(), Qt.AlignLeft | Qt.AlignTop,
                               QFontMetrics(f).elidedText(sub, Qt.ElideRight, int(rect.width()) - 18))
                    if live:
                        pct = (self.now() - pg["start"]) / max(1, pg["stop"] - pg["start"])
                        p.setPen(Qt.NoPen)
                        p.setBrush(QColor(theme.ACCENT))
                        p.drawRect(QRectF(rect.left() + 8, rect.bottom() - 5, (rect.width() - 16) * pct, 3))
            p.setClipping(False)
            # colonne des chaînes
            p.fillRect(0, y, CHW, ROW - 1, QColor("#0B0F0D"))
            f.setPixelSize(13)
            p.setFont(f)
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRect(6, y, 36, ROW), Qt.AlignVCenter | Qt.AlignRight, str(ch.get("num") or ""))
            pm = self.logos.get(ch["id"])
            if pm is not None and not pm.isNull():
                sp = pm.scaled(64, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                p.drawPixmap(50 + (64 - sp.width()) // 2, y + (ROW - sp.height()) // 2, sp)
            f.setPixelSize(14)
            p.setFont(f)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRect(122, y, CHW - 128, ROW), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(f).elidedText(ch.get("name") or "", Qt.ElideRight, CHW - 130))
        # bandeau des heures
        p.fillRect(0, 0, vw, HEAD, QColor("#0B0F0D"))
        f.setPixelSize(13)
        p.setFont(f)
        ts = int(t0 // 1800 * 1800)
        while ts < t1:
            x = self.x_of(ts)
            if x >= CHW - 1:
                p.setPen(QColor(theme.LINE))
                p.drawLine(int(x), HEAD - 8, int(x), HEAD)
                p.setPen(QColor(theme.SOFT))
                p.drawText(QRect(int(x) + 6, 0, 80, HEAD), Qt.AlignVCenter | Qt.AlignLeft, hm(ts))
            ts += 1800
        p.setPen(QColor(theme.SOFT))
        p.drawText(QRect(14, 0, CHW - 20, HEAD), Qt.AlignVCenter | Qt.AlignLeft, day(t0 + 60))
        # trait de l'heure actuelle
        xn = self.x_of(self.now())
        if CHW <= xn <= vw:
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.drawLine(int(xn), HEAD - 6, int(xn), vh)

    # --- choix d'un programme ---
    def at(self, pos):
        if pos.x() < CHW or pos.y() < HEAD:
            return None
        r = (pos.y() - HEAD + self.verticalScrollBar().value()) // ROW
        if r >= len(self.chans):
            return None
        ts = self.ts_of(pos.x())
        pg = next((g for g in self.chans[r].get("programmes") or [] if g["start"] <= ts < g["stop"]), None)
        return (r, pg) if pg else None

    def mouseMoveEvent(self, e):
        hit = self.at(e.position().toPoint())
        h = (hit[0], hit[1]["start"]) if hit else None
        if h != self.hover:
            self.hover = h
            self.viewport().update()

    def mousePressEvent(self, e):
        hit = self.at(e.position().toPoint())
        if hit:
            self.sel = (hit[0], hit[1]["start"])
            self.viewport().update()
            self.picked.emit(self.chans[hit[0]], hit[1])

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ShiftModifier or abs(e.angleDelta().x()) > abs(e.angleDelta().y()):
            d = e.angleDelta().x() or e.angleDelta().y()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d)
        else:
            super().wheelEvent(e)
        self._edges()

    def _edges(self):
        hb = self.horizontalScrollBar()
        if hb.maximum() and hb.value() >= hb.maximum() - 5:
            self.wantMore.emit(1)

    def _cur(self):
        r, st = self.sel
        if not self.chans:
            return None, None
        r = max(0, min(r, len(self.chans) - 1))
        progs = self.chans[r].get("programmes") or []
        pg = next((g for g in progs if g["start"] == st), None)
        return r, pg

    def _select(self, r, ts):
        r = max(0, min(r, len(self.chans) - 1))
        progs = self.chans[r].get("programmes") or []
        pg = next((g for g in progs if g["start"] <= ts < g["stop"]), None) or \
            (min(progs, key=lambda g: abs(g["start"] - ts)) if progs else None)
        self.sel = (r, pg["start"] if pg else None)
        # garder le programme visible
        vb = self.verticalScrollBar()
        y = r * ROW
        if y < vb.value():
            vb.setValue(y)
        elif y + ROW > vb.value() + self.viewport().height() - HEAD:
            vb.setValue(y + ROW - (self.viewport().height() - HEAD))
        if pg:
            x0, x1 = self.x_of(pg["start"]), self.x_of(pg["stop"])
            hb = self.horizontalScrollBar()
            if x0 < CHW and x1 < CHW + 200:
                hb.setValue(int(hb.value() + x0 - CHW - 20))
            elif x0 > self.viewport().width() - 120:
                hb.setValue(int(hb.value() + x0 - CHW - 60))
        self._edges()
        self.viewport().update()

    def keyPressEvent(self, e):
        k = e.key()
        r, pg = self._cur()
        if r is None:
            return super().keyPressEvent(e)
        ref = pg["start"] if pg else self.now()
        mid = (max(pg["start"], self.ts_of(CHW)) + 1) if pg else self.now()
        if k == Qt.Key_Down:
            return self._select(r + 1, mid)
        if k == Qt.Key_Up:
            if r == 0 and self.verticalScrollBar().value() == 0:
                return self.focusNextPrevChild(False)
            return self._select(r - 1, mid)
        if k == Qt.Key_Right:
            return self._select(r, (pg["stop"] if pg else ref) + 1)
        if k == Qt.Key_Left:
            if pg and pg["start"] <= self.start + 60:
                return self.wantMore.emit(-1)
            return self._select(r, (pg["start"] if pg else ref) - 1)
        if k in (Qt.Key_PageDown,):
            return self._select(r + max(1, (self.viewport().height() - HEAD) // ROW - 1), mid)
        if k in (Qt.Key_PageUp,):
            return self._select(r - max(1, (self.viewport().height() - HEAD) // ROW - 1), mid)
        if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and pg:
            return self.picked.emit(self.chans[r], pg)
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        if self.sel[1] is None and self.chans:
            self._select(self.sel[0], self.now())
        super().focusInEvent(e)


class ProgramDialog(QDialog):
    """Fiche d'un programme : regarder, enregistrer, revoir (replay)."""

    def __init__(self, app, ch, pg):
        super().__init__(app)
        self.app, self.ch, self.pg = app, ch, pg
        self.setWindowTitle(pg.get("title") or "")
        self.setModal(True)
        self.setMinimumWidth(620)
        self.setStyleSheet("QDialog{background:%s}" % theme.PANEL)
        v = QVBoxLayout(self)
        v.setContentsMargins(26, 22, 26, 22)
        v.setSpacing(10)
        self.img = QLabel()
        self.img.hide()
        v.addWidget(self.img)
        meta = QLabel("%s · %s %s – %s%s" % (ch.get("name"), day(pg["start"]), hm(pg["start"]), hm(pg["stop"]),
                                             (" · " + pg["categ"]) if pg.get("categ") else ""))
        meta.setObjectName("soft")
        v.addWidget(meta)
        t = QLabel(pg.get("title") or "")
        t.setObjectName("h1")
        t.setWordWrap(True)
        v.addWidget(t)
        d = QLabel(pg.get("desc") or "")
        d.setWordWrap(True)
        d.setStyleSheet("font-size:15px")
        v.addWidget(d)
        row = QHBoxLayout()
        now = time.time() + app.api.skew
        self.buttons = []
        if pg["start"] <= now < pg["stop"]:
            self._btn(row, "▶  Regarder", self.watch, primary=True)
        if pg["stop"] <= now and ch.get("archive"):
            self._btn(row, "▶  Revoir (replay)", self.replay, primary=True)
        if pg["stop"] > now:
            self._btn(row, "●  Enregistrer", lambda: self.record("auto"))
            if ch.get("archive"):
                self._btn(row, "⤓  Après la diffusion", lambda: self.record("replay"))
        elif ch.get("archive"):
            self._btn(row, "⤓  Récupérer", lambda: self.record("auto"))
        row.addStretch(1)
        self._btn(row, "Fermer", self.reject)
        v.addLayout(row)
        if pg.get("image"):
            app.api.pixmap(pg["image"].replace("w=480", "w=1280"), self._img)
        if self.buttons:
            self.buttons[0].setFocus()

    def _btn(self, row, text, fn, primary=False):
        b = QPushButton(text)
        if primary:
            b.setObjectName("primary")
        b.clicked.connect(fn)
        row.addWidget(b)
        self.buttons.append(b)

    def _img(self, pm):
        w = 568
        if pm.height() > pm.width():      # affiche en hauteur : entière, en vignette
            self.img.setPixmap(pm.scaledToHeight(min(300, pm.height()), Qt.SmoothTransformation))
        elif pm.width() < 400:            # petite image du guide : vignette nette plutôt qu'agrandie
            self.img.setPixmap(pm)
        else:
            self.img.setPixmap(pm.scaledToWidth(w, Qt.SmoothTransformation))
        self.img.show()

    def watch(self):
        self.accept()
        self.app.watch_channel(self.ch)

    def replay(self):
        self.accept()
        self.app.play_replay(self.ch, self.pg)

    def record(self, mode):
        pg, ch = self.pg, self.ch

        def ok(d):
            self.app.toast("Déjà programmé" if d.get("already") else
                           "Récupération lancée : voir Enregistrements" if d.get("past") else
                           "Programmé : récupéré depuis le replay après la diffusion" if d.get("mode") == "replay" else
                           "Programmé : enregistré sur le serveur")
            pg["rec"] = True
            self.accept()

        def ko(e):
            self.app.toast("Enregistrement impossible : %s" % e)
        self.app.api.post("/api/recordings/add", {"chan": ch["id"], "start": pg["start"], "stop": pg["stop"],
                                                   "title": pg.get("title") or "", "mode": mode}, ok, ko)


class GuidePage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cat, self.start, self.loaded = None, 0, False
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 14, 14, 8)
        head = QHBoxLayout()
        t = QLabel("Guide TV")
        t.setObjectName("h1")
        head.addWidget(t)
        head.addSpacing(14)
        self.cats = QComboBox()
        self.cats.setMinimumWidth(240)
        self.cats.currentIndexChanged.connect(self._cat_changed)
        head.addWidget(self.cats)
        head.addStretch(1)
        for label, fn in (("◀  Plus tôt", lambda: self.shift(-1)), ("Maintenant", self.to_now),
                          ("Plus tard  ▶", lambda: self.shift(1))):
            b = QPushButton(label)
            b.clicked.connect(fn)
            head.addWidget(b)
        v.addLayout(head)
        self.grid = Grid(app)
        self.grid.picked.connect(self.open_prog)
        self.grid.wantMore.connect(self.shift)
        v.addWidget(self.grid, 1)
        self.state = QLabel("")
        self.state.setObjectName("muted")
        v.addWidget(self.state)

    def load(self):
        if self.loaded:
            return self.grid.setFocus()
        self.loaded = True

        def got(cats):
            self.cats.blockSignals(True)
            self.cats.clear()
            for c in [{"id": "fav", "name": "Favoris"}, {"id": "all", "name": "Toutes les chaînes"}] + list(cats or []):
                if not c.get("locked"):
                    self.cats.addItem(c["name"], str(c["id"]))

            def pick(p):
                v = (p or {}).get("live_start") or "all"
                if v in ("cats", "last", "replay"):
                    v = self.app.settings.value("live/lastCat", "all")
                i = self.cats.findData(str(v))
                self.cats.setCurrentIndex(i if i >= 0 else max(0, self.cats.findData("all")))
                self.cats.blockSignals(False)
                self.to_now()
            self.app.api.get("/api/home/prefs", pick, lambda e: pick(None))
        self.app.api.get("/api/categories?kind=live", got, lambda e: self.state.setText("Erreur : %s" % e))

    def _cat_changed(self):
        self.fetch(self.start or self._now_slot(), keep_time=True)

    def _now_slot(self):
        return int((time.time() + self.app.api.skew - 1800) // 1800 * 1800)

    def to_now(self):
        self.fetch(self._now_slot(), focus_now=True)

    def shift(self, step):
        """Fenêtre de 6 h : on avance ou recule de 3 h."""
        if self.state.text() == "Chargement…":
            return
        hb = self.grid.horizontalScrollBar()
        center = self.grid.ts_of(CHW + (self.grid.viewport().width() - CHW) / 2)
        self.fetch(self.start + step * 3 * 3600, center=center + step * 2 * 3600)

    def fetch(self, start, focus_now=False, keep_time=False, center=None):
        cat = self.cats.currentData() or "all"
        self.state.setText("Chargement…")
        chans = []
        old_center = self.grid.ts_of(CHW + 300) if keep_time and self.grid.chans else None

        def page(offset):
            def ok(d):
                chans.extend(d.get("channels") or [])
                if len(chans) < (d.get("total") or 0) and offset + 150 < 1500:
                    return page(offset + 150)
                self.start = start
                self.grid.set_data(chans, start, start + HOURS * 3600)
                self.state.setText("" if chans else "Aucune chaîne dans cette catégorie.")
                when = self.grid.now() if focus_now else center or old_center or self.grid.now()
                self.grid.scroll_to_time(when - 1800 if not focus_now else when - 900)
                if focus_now or not self.grid.sel[1]:
                    self.grid.sel = (0, None)
                    self.grid._select(0, self.grid.now())
                self.grid.setFocus()
            self.app.api.get("/api/guide?cat=%s&start=%d&hours=%d&limit=150&offset=%d"
                             % (quote(cat), start, HOURS, offset), ok,
                             lambda e: self.state.setText("Erreur : %s" % e))
        page(0)

    def open_prog(self, ch, pg):
        ProgramDialog(self.app, ch, pg).exec()
        self.grid.viewport().update()
        self.grid.setFocus()
