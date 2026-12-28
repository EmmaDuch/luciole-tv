"""Écran Direct : catégories, chaînes avec le programme en cours, fiche de la chaîne."""
import time
from urllib.parse import quote

from PySide6.QtCore import Qt, QRect, QSize, Signal, QTimer, QEvent
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap, QFontMetrics
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QStyledItemDelegate, QStyle, QPushButton, QFrame, QLineEdit)

from . import theme

ROLE_CH = Qt.UserRole + 1
ROLE_LOGO = Qt.UserRole + 2


def now():
    return time.time()


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


class ChannelDelegate(QStyledItemDelegate):
    H = 76

    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), self.H)

    def paint(self, p, opt, idx):
        ch = idx.data(ROLE_CH) or {}
        r = opt.rect.adjusted(0, 3, 0, -3)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        sel = opt.state & QStyle.State_Selected
        hov = opt.state & QStyle.State_MouseOver
        if sel or hov:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#26331C" if sel else "#1B221E"))
            p.drawRoundedRect(r, 12, 12)
        # numéro
        f = QFont(opt.font)
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRect(r.left() + 6, r.top(), 44, r.height()), Qt.AlignVCenter | Qt.AlignRight, str(ch.get("num") or ""))
        # logo
        lr = QRect(r.left() + 60, r.top() + 10, 76, r.height() - 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1A201C"))
        p.drawRoundedRect(lr, 8, 8)
        pm = idx.data(ROLE_LOGO)
        if isinstance(pm, QPixmap) and not pm.isNull():
            sp = pm.scaled(lr.size() - QSize(8, 8), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(lr.left() + (lr.width() - sp.width()) // 2, lr.top() + (lr.height() - sp.height()) // 2, sp)
        # nom et programme
        x = lr.right() + 14
        w = r.right() - x - 12
        f.setPixelSize(16)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.ACCENT if sel else "#F4F7F4"))
        name = QFontMetrics(f).elidedText(ch.get("name") or "", Qt.ElideRight, w)
        p.drawText(QRect(x, r.top() + 10, w, 22), Qt.AlignLeft | Qt.AlignVCenter, name)
        nw = ch.get("now") or {}
        f.setWeight(QFont.Normal)
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(QColor(theme.SOFT))
        t = nw.get("title") or "Pas d'information sur le programme"
        p.drawText(QRect(x, r.top() + 33, w, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(t, Qt.ElideRight, w))
        if nw.get("start") and nw.get("stop"):
            pct = max(0.0, min(1.0, (now() - nw["start"]) / max(1, nw["stop"] - nw["start"])))
            bar = QRect(x, r.bottom() - 13, min(w, 260), 4)
            p.setBrush(QColor("#2A332E"))
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRect(bar.left(), bar.top(), int(bar.width() * pct), 4), 2, 2)
        if ch.get("fav"):
            p.setPen(QColor(theme.ACCENT))
            p.drawText(QRect(r.right() - 34, r.top(), 24, r.height()), Qt.AlignCenter, "★")
        p.restore()


class LivePage(QWidget):
    """Choisir une chaîne. watch(chaînes, index) part vers le lecteur."""
    watch = Signal(list, int)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cats, self.cat, self.chans = [], "all", []
        self._first = True
        self._req = 0

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # catégories
        left = QWidget()
        left.setFixedWidth(280)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(8, 18, 4, 8)
        t = QLabel("CATÉGORIES")
        t.setObjectName("h2")
        t.setContentsMargins(14, 0, 0, 6)
        lv.addWidget(t)
        self.catList = QListWidget()
        self.catList.itemActivated.connect(self._pick_cat)
        self.catList.itemClicked.connect(self._pick_cat)
        self.catList.installEventFilter(self)
        lv.addWidget(self.catList, 1)
        root.addWidget(left)

        # chaînes
        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(8, 14, 8, 8)
        head = QHBoxLayout()
        self.title = QLabel("Toutes les chaînes")
        self.title.setObjectName("h1")
        head.addWidget(self.title, 1)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        head.addWidget(self.count)
        mv.addLayout(head)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrer les chaînes…")
        self.filter.textChanged.connect(self._render_chans)
        mv.addWidget(self.filter)
        self.chanList = QListWidget()
        self.chanList.setObjectName("channels")
        self.chanList.setItemDelegate(ChannelDelegate(self.chanList))
        self.chanList.setMouseTracking(True)
        self.chanList.setUniformItemSizes(True)
        self.chanList.currentItemChanged.connect(self._show_info)
        self.chanList.itemActivated.connect(self._play_item)
        self.chanList.installEventFilter(self)
        mv.addWidget(self.chanList, 1)
        root.addWidget(mid, 1)

        # fiche de la chaîne
        right = QFrame()
        right.setObjectName("card")
        right.setFixedWidth(380)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(22, 22, 22, 22)
        rv.setSpacing(10)
        self.iLogo = QLabel()
        self.iLogo.setFixedHeight(90)
        self.iLogo.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        rv.addWidget(self.iLogo)
        self.iName = QLabel("")
        self.iName.setObjectName("h1")
        self.iName.setWordWrap(True)
        rv.addWidget(self.iName)
        self.iNow = QLabel("")
        self.iNow.setWordWrap(True)
        self.iNow.setTextFormat(Qt.RichText)
        rv.addWidget(self.iNow)
        self.iDesc = QLabel("")
        self.iDesc.setObjectName("soft")
        self.iDesc.setWordWrap(True)
        self.iDesc.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        rv.addWidget(self.iDesc)
        self.iNext = QLabel("")
        self.iNext.setObjectName("muted")
        self.iNext.setWordWrap(True)
        rv.addWidget(self.iNext)
        rv.addStretch(1)
        self.bWatch = QPushButton("▶  Regarder")
        self.bWatch.setObjectName("primary")
        self.bWatch.clicked.connect(lambda: self._play_item(self.chanList.currentItem()))
        rv.addWidget(self.bWatch)
        self.bFav = QPushButton("☆  Ajouter aux favoris")
        self.bFav.clicked.connect(self._toggle_fav)
        rv.addWidget(self.bFav)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(8, 14, 14, 14)
        wl.addWidget(right)
        root.addWidget(wrap)

        self.state = QLabel("")
        self.state.setObjectName("muted")
        mv.addWidget(self.state)

        # les barres de progression avancent toutes seules
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.chanList.viewport().update)
        self.tick.start(30000)

    # --- chargement ---
    def load(self):
        self.app.api.get("/api/categories?kind=live", self._got_cats, self._err)

    def _err(self, e):
        if e.status == 423:
            return self.app.ask_pin(self.load)
        self.state.setText("Erreur : %s" % e)

    def _got_cats(self, d):
        self.cats = [{"id": "fav", "name": "Favoris"}, {"id": "all", "name": "Toutes les chaînes"},
                     {"id": "replay", "name": "Avec replay"}] + list(d or [])
        if self._first:
            self._first = False
            # bouquet choisi sur le serveur (Réglages › Serveur › Accueil), ou la dernière catégorie utilisée
            def pick(p):
                v = (p or {}).get("live_start") or "cats"
                if v == "last":
                    v = self.app.settings.value("live/lastCat", "all")
                if v == "cats":
                    v = self.app.settings.value("live/lastCat", "all")
                if not any(str(c["id"]) == str(v) and not c.get("locked") for c in self.cats):
                    v = "all"
                self.cat = str(v)
                self._render_cats()
                self.load_chans()
            self.app.api.get("/api/home/prefs", pick, lambda e: pick(None))
        else:
            self._render_cats()

    def _render_cats(self):
        self.catList.clear()
        for c in self.cats:
            label = c["name"] + ("   🔒" if c.get("locked") else "")
            if c.get("count"):
                label += "   %d" % c["count"]
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, str(c["id"]))
            self.catList.addItem(it)
            if str(c["id"]) == self.cat:
                self.catList.setCurrentItem(it)

    def _pick_cat(self, it):
        if it.data(Qt.UserRole) == self.cat and self.chans and self.chanList.count():
            return self.chanList.setFocus()          # même catégorie (clic puis activation) : rien à recharger
        self.cat = it.data(Qt.UserRole)
        self.app.settings.setValue("live/lastCat", self.cat)
        self.load_chans()

    def load_chans(self):
        self._req += 1
        me = self._req
        c = next((x for x in self.cats if str(x["id"]) == self.cat), None)
        self.title.setText(c["name"] if c else "Chaînes")
        self.state.setText("Chargement…")

        def ok(d):
            if me != self._req:
                return
            self.chans = d.get("channels") or []
            self.state.setText("" if self.chans else "Aucune chaîne dans cette catégorie.")
            self._render_chans()
        self.app.api.get("/api/live?cat=" + quote(self.cat), ok, self._err)

    def _visible(self):
        f = self.filter.text().strip().lower()
        return [c for c in self.chans if not f or f in (c.get("name") or "").lower()]

    def _render_chans(self):
        keep = self.chanList.currentItem().data(ROLE_CH).get("id") if self.chanList.currentItem() else None
        self.chanList.clear()
        vis = self._visible()
        self.count.setText("%d chaînes" % len(vis))
        for ch in vis:
            it = QListWidgetItem()
            it.setData(ROLE_CH, ch)
            self.chanList.addItem(it)
            if ch.get("logo"):
                self.app.api.pixmap(ch["logo"], lambda pm, it=it: self._set_logo(it, pm))
        row = next((i for i, c in enumerate(vis) if c.get("id") == keep), 0)
        if vis:
            self.chanList.setCurrentRow(row)

    def _set_logo(self, it, pm):
        try:
            it.setData(ROLE_LOGO, pm)
        except RuntimeError:            # la liste a changé entre-temps
            pass

    # --- fiche ---
    def _show_info(self, it, _prev=None):
        ch = it.data(ROLE_CH) if it else None
        if not ch:
            return
        self.iName.setText(ch.get("name") or "")
        pm = it.data(ROLE_LOGO)
        self.iLogo.setPixmap(pm.scaled(160, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                             if isinstance(pm, QPixmap) else QPixmap())
        nw, nx = ch.get("now") or {}, ch.get("next") or {}
        if nw.get("title"):
            self.iNow.setText('<span style="color:%s">%s – %s</span>&nbsp;&nbsp;<b>%s</b>'
                              % (theme.ACCENT, hm(nw["start"]), hm(nw["stop"]), _esc(nw["title"])))
        else:
            self.iNow.setText('<span style="color:%s">Pas d\'information sur le programme</span>' % theme.MUTED)
        self.iDesc.setText(nw.get("desc") or "")
        self.iNext.setText(("Ensuite %s  %s" % (hm(nx["start"]), nx.get("title") or "")) if nx.get("start") else "")
        self.bFav.setText("★  Retirer des favoris" if ch.get("fav") else "☆  Ajouter aux favoris")

    def _toggle_fav(self):
        it = self.chanList.currentItem()
        ch = it.data(ROLE_CH) if it else None
        if not ch:
            return

        def ok(_d):
            ch["fav"] = not ch.get("fav")
            it.setData(ROLE_CH, ch)
            self._show_info(it)
            self.app.toast("Ajoutée aux favoris" if ch["fav"] else "Retirée des favoris")
        self.app.api.post("/api/favchannels", {"id": ch["id"], "on": not ch.get("fav")}, ok, self._err)

    def _play_item(self, it):
        if not it:
            return
        vis = self._visible()
        ch = it.data(ROLE_CH)
        idx = next((i for i, c in enumerate(vis) if c.get("id") == ch.get("id")), 0)
        self.watch.emit(vis, idx)

    def focus_list(self):
        self.chanList.setFocus()

    def eventFilter(self, obj, ev):
        """Au clavier ou à la télécommande : ← vers les catégories, → vers les chaînes."""
        if ev.type() == QEvent.KeyPress:
            k = ev.key()
            if obj is self.chanList and k == Qt.Key_Left:
                self.catList.setFocus()
                return True
            if obj is self.catList and k == Qt.Key_Left:
                self.app.nav.setFocus()          # mode salon : retour au menu de gauche
                return True
            if obj is self.catList and k == Qt.Key_Right:
                it = self.catList.currentItem()
                if it and it.data(Qt.UserRole) != self.cat:
                    self._pick_cat(it)
                self.chanList.setFocus()
                return True
        return super().eventFilter(obj, ev)


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
