"""Films et séries : catalogue en affiches, fiche, saisons et épisodes, reprise et favoris."""
from urllib.parse import quote

from PySide6.QtCore import Qt, QRect, QSize, Signal, QTimer, QEvent
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPixmap, QLinearGradient, QPainterPath
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel, QListWidget, QListWidgetItem, QListView,
                               QStyledItemDelegate, QStyle, QLineEdit, QComboBox, QPushButton, QScrollArea, QFrame,
                               QSizePolicy, QStackedWidget, QAbstractItemView)

from . import theme

ROLE_IT = Qt.UserRole + 1
ROLE_PM = Qt.UserRole + 2
PAGE = 120

SORTS = (("recent", "Ajoutés récemment"), ("name", "Titre A → Z"), ("year", "Année"), ("rating", "Note"),
         ("server", "Ordre du fournisseur"))


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def clock(s):
    s = int(max(0, s or 0))
    return ("%d h %02d" % (s // 3600, s // 60 % 60)) if s >= 3600 else "%d min" % (s // 60)


def _pct(it):
    p = (it or {}).get("progress") or {}
    if p.get("pct"):
        return p["pct"] / 100.0
    if p.get("duration"):
        return min(1.0, (p.get("position") or 0) / p["duration"])
    return 0.0


# ---------------------------------------------------------------- affiches
class PosterDelegate(QStyledItemDelegate):
    W, H = 168, 252          # affiche ; la case ajoute le titre dessous

    def sizeHint(self, opt, idx):
        return QSize(self.W + 16, self.H + 58)

    def paint(self, p, opt, idx):
        it = idx.data(ROLE_IT) or {}
        r = opt.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        pr = QRect(r.left() + 8, r.top() + 6, self.W, self.H)
        sel = opt.state & QStyle.State_Selected
        hov = opt.state & QStyle.State_MouseOver
        path = QPainterPath()
        path.addRoundedRect(pr, 12, 12)
        p.setClipPath(path)
        p.fillRect(pr, QColor("#1A201C"))
        pm = idx.data(ROLE_PM)
        if isinstance(pm, QPixmap) and not pm.isNull():
            sp = pm.scaled(pr.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(pr, sp, QRect((sp.width() - pr.width()) // 2, (sp.height() - pr.height()) // 2,
                                       pr.width(), pr.height()))
        else:
            p.setPen(QColor(theme.MUTED))
            p.drawText(pr.adjusted(10, 10, -10, -10), Qt.AlignCenter | Qt.TextWordWrap, it.get("name") or "")
        pct = _pct(it)
        if pct > 0.01:
            p.fillRect(QRect(pr.left(), pr.bottom() - 5, pr.width(), 6), QColor(0, 0, 0, 160))
            p.fillRect(QRect(pr.left(), pr.bottom() - 5, int(pr.width() * pct), 6), QColor(theme.ACCENT))
        p.setClipping(False)
        if it.get("fav"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawEllipse(QRect(pr.right() - 34, pr.top() + 8, 26, 26))
            p.setPen(QColor(theme.ACCENT))
            p.drawText(QRect(pr.right() - 34, pr.top() + 8, 26, 26), Qt.AlignCenter, "★")
        if sel or hov:
            p.setBrush(Qt.NoBrush)
            from PySide6.QtGui import QPen
            p.setPen(QPen(QColor(theme.ACCENT if sel else "#55615A"), 3))
            p.drawRoundedRect(pr.adjusted(-1, -1, 1, 1), 13, 13)
        f = QFont(opt.font)
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(QColor(theme.ACCENT if sel else theme.TEXT))
        fm = QFontMetrics(f)
        name = fm.elidedText(it.get("name") or "", Qt.ElideRight, self.W * 2 - 10)
        p.drawText(QRect(pr.left(), pr.bottom() + 6, self.W, 40), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, name)
        p.restore()


class PosterGrid(QListWidget):
    """Grille d'affiches : Entrée ou double-clic ouvre la fiche."""
    opened = Signal(dict)
    nearEnd = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setSpacing(6)
        self.setMouseTracking(True)
        self.setWordWrap(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(40)
        self.setItemDelegate(PosterDelegate(self))
        self.itemActivated.connect(lambda it: self.opened.emit(it.data(ROLE_IT)))
        self.verticalScrollBar().valueChanged.connect(self._scrolled)

    def _scrolled(self, v):
        sb = self.verticalScrollBar()
        if sb.maximum() and v > sb.maximum() - 900:
            self.nearEnd.emit()

    def add(self, items):
        for x in items:
            it = QListWidgetItem()
            it.setData(ROLE_IT, x)
            it.setToolTip(x.get("name") or "")
            self.addItem(it)
            if x.get("poster"):
                self.app.api.pixmap(x["poster"], lambda pm, it=it: _safe_set(it, ROLE_PM, pm))


def _safe_set(it, role, val):
    try:
        it.setData(role, val)
    except RuntimeError:
        pass


# ---------------------------------------------------------------- catalogue
class CatalogPage(QWidget):
    """kind : « vod » (films) ou « series »."""

    def __init__(self, app, kind):
        super().__init__()
        self.app, self.kind = app, kind
        self.ikind = "movie" if kind == "vod" else "series"
        self.cats, self.cat = [], "all"
        self.total, self.offset, self.loading, self._req = 0, 0, False, 0
        self.loaded = False

        self.stack = QStackedWidget(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.stack)

        browse = QWidget()
        root = QHBoxLayout(browse)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        left = QWidget()
        left.setFixedWidth(280)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(8, 18, 4, 8)
        t = QLabel("CATÉGORIES")
        t.setObjectName("h2")
        t.setContentsMargins(14, 0, 0, 6)
        lv.addWidget(t)
        self.catList = QListWidget()
        self.catList.itemClicked.connect(self._pick)
        self.catList.itemActivated.connect(self._pick)
        self.catList.installEventFilter(self)
        lv.addWidget(self.catList, 1)
        root.addWidget(left)

        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(8, 14, 14, 8)
        head = QHBoxLayout()
        self.title = QLabel("Films" if kind == "vod" else "Séries")
        self.title.setObjectName("h1")
        head.addWidget(self.title, 1)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        head.addWidget(self.count)
        mv.addLayout(head)
        tools = QHBoxLayout()
        self.tools = tools
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher un film…" if kind == "vod" else "Rechercher une série…")
        self.searchT = QTimer(self, singleShot=True, interval=400, timeout=self.reload)
        self.search.textChanged.connect(lambda _t: self.searchT.start())
        tools.addWidget(self.search, 1)
        self.sort = QComboBox()
        for k, label in SORTS:
            self.sort.addItem(label, k)
        i = self.sort.findData(app.settings.value("vod/sort/" + kind, "recent"))
        self.sort.setCurrentIndex(max(0, i))
        self.sort.currentIndexChanged.connect(self._sort_changed)
        tools.addWidget(self.sort)
        mv.addLayout(tools)
        self.grid = PosterGrid(app)
        self.grid.opened.connect(self.open_item)
        self.grid.nearEnd.connect(self.more)
        self.grid.installEventFilter(self)
        mv.addWidget(self.grid, 1)
        self.state = QLabel("")
        self.state.setObjectName("muted")
        mv.addWidget(self.state)
        root.addWidget(mid, 1)
        self.stack.addWidget(browse)

        self.detail = DetailPage(app, self)
        self.stack.addWidget(self.detail)

    # --- catégories ---
    def load(self):
        if self.loaded:
            return self.grid.setFocus()
        self.loaded = True
        self.app.api.get("/api/categories?kind=" + self.kind, self._got_cats, self._err)

    def _err(self, e):
        if getattr(e, "status", 0) == 423:
            return self.app.ask_pin(self.reload)
        self.state.setText("Erreur : %s" % e)

    def _got_cats(self, d):
        self.cats = [{"id": "@continue", "name": "En cours"}, {"id": "@fav", "name": "Favoris"},
                     {"id": "@list", "name": "Ma liste"}, {"id": "all", "name": "Tout"}] + list(d or [])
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
        self.reload()

    def _pick(self, it):
        c = it.data(Qt.UserRole)
        if c == self.cat and self.grid.count():
            return self.grid.setFocus()
        self.cat = c
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.reload()

    def _sort_changed(self):
        self.app.settings.setValue("vod/sort/" + self.kind, self.sort.currentData())
        self.reload()

    # --- contenu ---
    def reload(self):
        self._req += 1
        self.grid.clear()
        self.offset, self.total, self.loading = 0, 0, False
        c = next((x for x in self.cats if str(x["id"]) == self.cat), None)
        self.title.setText(c["name"] if c else ("Films" if self.kind == "vod" else "Séries"))
        self.more()

    def more(self):
        if self.loading or (self.offset and self.offset >= self.total):
            return
        me = self._req
        term = self.search.text().strip()
        self.loading = True
        self.state.setText("Chargement…")

        def done(items, total):
            if me != self._req:
                return
            self.loading = False
            self.total = total
            self.offset += len(items)
            self.grid.add(items)
            self.count.setText("%d titres" % total if total else "")
            self.state.setText("" if self.grid.count() else "Rien à afficher ici.")
        if term:
            if self.offset:
                self.loading = False
                return
            self.app.api.get("/api/search?q=" + quote(term),
                             lambda d: done(d.get("vod" if self.kind == "vod" else "series") or [],
                                            len(d.get("vod" if self.kind == "vod" else "series") or [])), self._err)
        elif self.cat == "@continue":
            def got(d):
                xs = [x for x in d.get("continue") or [] if x.get("kind") == self.ikind]
                done(xs, len(xs))
            self.app.api.get("/api/home", got, self._err)
        elif self.cat in ("@fav", "@list"):
            flt = "fav" if self.cat == "@fav" else ("movies" if self.kind == "vod" else "series")

            def got(d):
                xs = [x for x in d.get("items") or [] if x.get("kind") == self.ikind]
                done(xs, len(xs))
            self.app.api.get("/api/watchlist?filter=%s&sort=added" % flt, got, self._err)
        else:
            path = "/api/vod" if self.kind == "vod" else "/api/series"
            self.app.api.get("%s?cat=%s&limit=%d&offset=%d&sort=%s" % (path, quote(self.cat), PAGE, self.offset,
                                                                    self.sort.currentData()),
                             lambda d: done(d.get("items") or [], d.get("total") or 0), self._err)

    # --- fiche ---
    def open_item(self, it):
        self.detail.show_item(it)
        self.stack.setCurrentWidget(self.detail)

    def close_detail(self, changed=False):
        self.stack.setCurrentIndex(0)
        if changed and self.cat.startswith("@"):
            self.reload()
        self.grid.setFocus()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.KeyPress:
            k = ev.key()
            if obj is self.catList and k == Qt.Key_Left:
                self.app.nav.setFocus()          # mode salon : retour au menu de gauche
                return True
            if obj is self.catList and k == Qt.Key_Right:
                it = self.catList.currentItem()
                if it and it.data(Qt.UserRole) != self.cat:
                    self._pick(it)
                self.grid.setFocus()
                return True
            if obj is self.grid and k == Qt.Key_Left and self.grid.currentRow() >= 0:
                r = self.grid.visualItemRect(self.grid.currentItem())
                if r.left() < 30:                    # déjà sur la première colonne : vers les catégories
                    self.catList.setFocus()
                    return True
        return super().eventFilter(obj, ev)

    def back(self):
        """Échap dans la page : fiche -> catalogue."""
        if self.stack.currentWidget() is self.detail:
            self.close_detail(True)
            return True
        return False


# ---------------------------------------------------------------- fiche
class Backdrop(QWidget):
    def __init__(self):
        super().__init__()
        self.pm = None
        self.setFixedHeight(380)

    def set_pixmap(self, pm):
        self.pm = pm
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = self.rect()
        p.fillRect(r, QColor(theme.BG))
        if self.pm and not self.pm.isNull():
            sp = self.pm.scaled(r.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(0, 0, sp, (sp.width() - r.width()) // 2, max(0, (sp.height() - r.height()) // 3), r.width(), r.height())
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, QColor(14, 18, 16, 40))
        g.setColorAt(0.6, QColor(14, 18, 16, 170))
        g.setColorAt(1, QColor(14, 18, 16, 255))
        p.fillRect(r, g)


class EpisodeDelegate(QStyledItemDelegate):
    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), 104)

    def paint(self, p, opt, idx):
        ep = idx.data(ROLE_IT) or {}
        r = opt.rect.adjusted(0, 4, 0, -4)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        sel = opt.state & QStyle.State_Selected
        if sel or opt.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#26331C" if sel else "#1B221E"))
            p.drawRoundedRect(r, 12, 12)
        tr = QRect(r.left() + 10, r.top() + 8, 142, r.height() - 16)
        path = QPainterPath()
        path.addRoundedRect(tr, 8, 8)
        p.setClipPath(path)
        p.fillRect(tr, QColor("#1A201C"))
        pm = idx.data(ROLE_PM)
        if isinstance(pm, QPixmap) and not pm.isNull():
            sp = pm.scaled(tr.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(tr, sp, QRect((sp.width() - tr.width()) // 2, (sp.height() - tr.height()) // 2, tr.width(), tr.height()))
        pct = _pct(ep)
        if pct > 0.01:
            p.fillRect(QRect(tr.left(), tr.bottom() - 4, int(tr.width() * pct), 5), QColor(theme.ACCENT))
        p.setClipping(False)
        x = tr.right() + 16
        w = r.right() - x - 14
        f = QFont(opt.font)
        f.setPixelSize(16)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.ACCENT if sel else "#F4F7F4"))
        title = "%s. %s" % (ep.get("episode") or "", ep.get("title") or "")
        p.drawText(QRect(x, r.top() + 10, w, 22), Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(f).elidedText(title, Qt.ElideRight, w))
        f.setWeight(QFont.Normal)
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor(theme.SOFT))
        meta = (("%d min" % ep["duration"]) if ep.get("duration") else "")
        prog = ep.get("progress") or {}
        if prog.get("done"):
            meta += ("  ·  " if meta else "") + "vu"
        elif prog.get("remaining"):
            meta += ("  ·  " if meta else "") + "reste %d min" % prog["remaining"]
        p.drawText(QRect(x, r.top() + 34, w, 18), Qt.AlignLeft | Qt.AlignVCenter, meta)
        p.setPen(QColor(theme.MUTED))
        plot = QFontMetrics(f).elidedText((ep.get("plot") or "").replace("\n", " "), Qt.ElideRight, w * 2 - 40)
        p.drawText(QRect(x, r.top() + 54, w, 40), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, plot)
        p.restore()


class DetailPage(QScrollArea):
    def __init__(self, app, catalog):
        super().__init__()
        self.app, self.catalog = app, catalog
        self.it, self.info, self.changed = None, None, False
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName("root")
        self.setWidget(body)
        v = QVBoxLayout(body)
        v.setContentsMargins(0, 0, 0, 30)
        v.setSpacing(0)
        self.back = Backdrop()
        v.addWidget(self.back)
        content = QWidget()
        cv = QHBoxLayout(content)
        cv.setContentsMargins(40, 0, 40, 0)
        cv.setSpacing(30)
        self.poster = QLabel()
        self.poster.setFixedSize(220, 330)
        self.poster.setStyleSheet("background:#1A201C;border-radius:14px")
        cv.addWidget(self.poster, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(10)
        self.name = QLabel("")
        self.name.setObjectName("h1")
        self.name.setStyleSheet("font-size:34px")
        self.name.setWordWrap(True)
        col.addWidget(self.name)
        self.facts = QLabel("")
        self.facts.setObjectName("soft")
        col.addWidget(self.facts)
        self.plot = QLabel("")
        self.plot.setWordWrap(True)
        self.plot.setStyleSheet("font-size:16px;line-height:150%")
        self.plot.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        col.addWidget(self.plot)
        self.people = QLabel("")
        self.people.setObjectName("muted")
        self.people.setWordWrap(True)
        col.addWidget(self.people)
        btns = QHBoxLayout()
        self.bPlay = QPushButton("▶  Lecture")
        self.bPlay.setObjectName("primary")
        self.bPlay.clicked.connect(lambda: self.play(False))
        self.bStart = QPushButton("↺  Depuis le début")
        self.bStart.clicked.connect(lambda: self.play(True))
        self.bFav = QPushButton("☆  Favori")
        self.bFav.clicked.connect(self.toggle_fav)
        self.bList = QPushButton("+  Ma liste")
        self.bList.clicked.connect(self.toggle_list)
        self.bBack = QPushButton("←  Retour")
        self.bBack.clicked.connect(lambda: self.catalog.close_detail(self.changed))
        for b in (self.bPlay, self.bStart, self.bFav, self.bList):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(self.bBack)
        col.addLayout(btns)
        # séries : saisons et épisodes
        self.seasonRow = QHBoxLayout()
        self.seasonL = QLabel("Saison")
        self.seasonL.setObjectName("h2")
        self.season = QComboBox()
        self.season.currentIndexChanged.connect(self._fill_episodes)
        self.seasonRow.addWidget(self.seasonL)
        self.seasonRow.addWidget(self.season)
        self.seasonRow.addStretch(1)
        col.addSpacing(10)
        col.addLayout(self.seasonRow)
        self.episodes = QListWidget()
        self.episodes.setItemDelegate(EpisodeDelegate(self.episodes))
        self.episodes.setMouseTracking(True)
        self.episodes.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.episodes.itemActivated.connect(self._play_episode)
        col.addWidget(self.episodes)
        col.addStretch(1)
        cv.addLayout(col, 1)
        v.addWidget(content)

    # --- affichage ---
    def show_item(self, it):
        self.it, self.info, self.changed = it, None, False
        self.verticalScrollBar().setValue(0)
        self.name.setText(it.get("name") or "")
        self.facts.setText("")
        self.plot.setText("Chargement…")
        self.people.setText("")
        self.back.set_pixmap(None)
        self.poster.setPixmap(QPixmap())
        self._series_ui(False)
        self._buttons()
        if it.get("poster"):
            self.app.api.pixmap(it["poster"].replace("w=240", "w=480"), self._set_poster)
        series = it.get("kind") == "series"
        path = ("/api/series/detail?id=%s" if series else "/api/movie?id=%s") % it["id"]
        self.app.api.get(path, self._got, self._err)
        self.bPlay.setFocus()

    def _err(self, e):
        if getattr(e, "status", 0) == 423:
            return self.app.ask_pin(lambda: self.show_item(self.it), lambda: self.catalog.close_detail())
        self.plot.setText("Erreur : %s" % e)

    def _set_poster(self, pm):
        self.poster.setPixmap(pm.scaled(self.poster.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))

    def _got(self, d):
        self.info = d
        self.it.update({k: d[k] for k in ("fav", "watchlist", "progress") if k in d})
        facts = [str(d.get("year") or ""), d.get("genre") or "", ("★ %s" % d["rating"]) if d.get("rating") else "",
                 ("%d min" % d["duration"]) if d.get("duration") and d.get("kind") != "series" else ""]
        self.facts.setText("   ·   ".join(x for x in facts if x))
        self.plot.setText(d.get("plot") or "")
        ppl = []
        if d.get("director"):
            ppl.append(("Création : " if d.get("kind") == "series" else "Réalisation : ") + d["director"])
        if d.get("cast"):
            cast = d["cast"] if isinstance(d["cast"], str) else ", ".join(d["cast"])
            ppl.append("Avec " + cast)
        self.people.setText("\n".join(ppl))
        if d.get("backdrop"):
            self.app.api.pixmap(d["backdrop"], self.back.set_pixmap)
        if d.get("kind") == "series":
            self._series_ui(True)
            self.season.blockSignals(True)
            self.season.clear()
            pick = 0
            res = d.get("resume") or {}
            for i, s in enumerate(d.get("seasons") or []):
                self.season.addItem("Saison %s  (%d épisodes)" % (s.get("season"), len(s.get("episodes") or [])), i)
                if res.get("season") == s.get("season"):
                    pick = i
            self.season.setCurrentIndex(pick)
            self.season.blockSignals(False)
            self._fill_episodes()
        self._buttons()

    def _series_ui(self, on):
        for w in (self.seasonL, self.season, self.episodes):
            w.setVisible(on)

    def _fill_episodes(self):
        self.episodes.clear()
        seasons = (self.info or {}).get("seasons") or []
        i = self.season.currentData()
        if i is None or i >= len(seasons):
            return
        eps = seasons[i].get("episodes") or []
        res = (self.info or {}).get("resume") or {}
        cur = 0
        for n, ep in enumerate(eps):
            it = QListWidgetItem()
            it.setData(ROLE_IT, ep)
            self.episodes.addItem(it)
            if ep.get("thumb"):
                self.app.api.pixmap(ep["thumb"], lambda pm, it=it: _safe_set(it, ROLE_PM, pm))
            if ep.get("id") == res.get("episode_id"):
                cur = n
        self.episodes.setCurrentRow(cur)
        self.episodes.setFixedHeight(max(1, len(eps)) * 104 + 8)

    def _buttons(self):
        it, d = self.it or {}, self.info or {}
        series = it.get("kind") == "series"
        if series:
            res = d.get("resume") or {}
            if res.get("episode_id"):
                verb = "Épisode suivant" if res.get("next") else "Reprendre"
                self.bPlay.setText("▶  %s  S%s E%s" % (verb, res.get("season"), res.get("episode")))
            else:
                self.bPlay.setText("▶  Lecture  S1 E1")
            self.bStart.hide()
        else:
            p = d.get("progress") or it.get("progress") or {}
            if p.get("position") and not p.get("done"):
                self.bPlay.setText("▶  Reprendre (%s)" % clock(p["position"]))
                self.bStart.show()
            else:
                self.bPlay.setText("▶  Lecture")
                self.bStart.hide()
        self.bFav.setText("★  Favori" if it.get("fav") else "☆  Favori")
        self.bList.setText("✓  Dans ma liste" if it.get("watchlist") else "+  Ma liste")

    # --- favoris, liste ---
    def toggle_fav(self):
        it = self.it
        on = not it.get("fav")

        def ok(_d):
            it["fav"] = on
            it["watchlist"] = on or it.get("watchlist")
            self.changed = True
            self._buttons()
            self.app.toast("Ajouté aux favoris" if on else "Retiré des favoris")
        self.app.api.post("/api/watchlist", {"kind": it["kind"], "id": it["id"], "fav": on}, ok, self._err)

    def toggle_list(self):
        it = self.it

        def ok(_d, on):
            it["watchlist"] = on
            if not on:
                it["fav"] = False
            self.changed = True
            self._buttons()
            self.app.toast("Ajouté à ma liste" if on else "Retiré de ma liste")
        if it.get("watchlist"):
            self.app.api.delete("/api/watchlist?kind=%s&id=%s" % (it["kind"], it["id"]), lambda d: ok(d, False), self._err)
        else:
            self.app.api.post("/api/watchlist", {"kind": it["kind"], "id": it["id"], "fav": bool(it.get("fav"))},
                              lambda d: ok(d, True), self._err)

    # --- lecture ---
    def play(self, from_start):
        it, d = self.it or {}, self.info or {}
        self.changed = True
        if it.get("kind") == "series":
            res = d.get("resume") or {}
            eps, idx = self._all_episodes()
            if not eps:
                return
            i = next((n for n, e in enumerate(eps) if e.get("id") == res.get("episode_id")), 0)
            if res.get("next") and i + 1 < len(eps):
                i += 1
            return self.app.play_episodes(d, eps, i, from_start)
        self.app.play_movie(d or it, from_start)

    def _all_episodes(self):
        eps = []
        for s in (self.info or {}).get("seasons") or []:
            for e in s.get("episodes") or []:
                eps.append(dict(e, season=s.get("season")))
        return eps, 0

    def _play_episode(self, item):
        ep = item.data(ROLE_IT)
        eps, _ = self._all_episodes()
        i = next((n for n, e in enumerate(eps) if e.get("id") == ep.get("id")), 0)
        self.changed = True
        self.app.play_episodes(self.info, eps, i, False)

    def refresh(self):
        if self.it:
            keep = self.season.currentIndex()
            self.app.api.get(("/api/series/detail?id=%s" if self.it.get("kind") == "series" else "/api/movie?id=%s")
                             % self.it["id"], lambda d: (self._got(d), self.season.setCurrentIndex(keep)
                                                         if self.it.get("kind") == "series" else None), self._err)


# ---------------------------------------------------------------- bibliothèque
LIB_SORTS = (("added", "Ajout récent"), ("year", "Date de sortie"), ("name", "De A à Z"))


class LibraryPage(CatalogPage):
    """Ma bibliothèque (rangée par genre sur le serveur) : films ou séries, mêmes fiches que le catalogue."""

    def __init__(self, app):
        super().__init__(app, "vod")
        self.libkind = app.settings.value("lib/kind", "movie")
        self.title.setText("Bibliothèque")
        self.search.setPlaceholderText("Filtrer par titre…")
        self.sort.blockSignals(True)
        self.sort.clear()
        for k, label in LIB_SORTS:
            self.sort.addItem(label, k)
        self.sort.setCurrentIndex(max(0, self.sort.findData(app.settings.value("lib/sort", "added"))))
        self.sort.blockSignals(False)
        self.kindBox = QComboBox()
        self.kindBox.addItem("Films", "movie")
        self.kindBox.addItem("Séries", "series")
        self.kindBox.setCurrentIndex(0 if self.libkind == "movie" else 1)
        self.kindBox.currentIndexChanged.connect(self._kind)
        self.tools.insertWidget(0, self.kindBox)
        self.all_items = []

    def _kind(self):
        self.libkind = self.kindBox.currentData()
        self.app.settings.setValue("lib/kind", self.libkind)
        self.cat = "all"
        self.loaded = False
        self.load()

    def _sort_changed(self):
        self.app.settings.setValue("lib/sort", self.sort.currentData())
        self.reload()

    def load(self):
        if self.loaded:
            return self.grid.setFocus()
        self.loaded = True
        self.app.api.get("/api/library?kind=%s&cat=-1" % self.libkind,
                         lambda d: self._got_cats([c for c in d.get("cats") or [] if c.get("count")]), self._err)

    def _got_cats(self, cats):
        self.cats = [{"id": "all", "name": "Tout"}] + [dict(c, id=str(c["id"])) for c in cats]
        self.catList.clear()
        for c in self.cats:
            it = QListWidgetItem(c["name"] + ("   %d" % c["count"] if c.get("count") else ""))
            it.setData(Qt.UserRole, str(c["id"]))
            self.catList.addItem(it)
            if str(c["id"]) == self.cat:
                self.catList.setCurrentItem(it)
        self.reload()

    def more(self):
        if self.loading or self.offset:
            return                       # la bibliothèque arrive en une fois
        me = self._req
        self.loading = True
        self.state.setText("Chargement…")
        term = self.search.text().strip().lower()
        cat = "" if self.cat == "all" else "&cat=" + quote(self.cat)

        def ok(d):
            if me != self._req:
                return
            items = [x for x in d.get("items") or [] if not term or term in (x.get("name") or "").lower()]
            self.loading = False
            self.offset = self.total = len(items)
            self.grid.add(items)
            self.count.setText("%d titres" % len(items))
            self.state.setText("" if items else "Rien dans la bibliothèque ici : ajoutez-y des titres depuis la TV ou la page web.")
        self.app.api.get("/api/library?kind=%s&sort=%s%s" % (self.libkind, self.sort.currentData(), cat), ok, self._err)

    def reload(self):
        super().reload()
        self.title.setText("Bibliothèque" + ("" if self.cat == "all" else " · " +
                                             next((c["name"] for c in self.cats if c["id"] == self.cat), "")))
