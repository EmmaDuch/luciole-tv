"""Enregistrements : ceux du serveur (terminés ou en cours) et ceux qui sont programmés."""
import time

from PySide6.QtCore import Qt, QRect, QSize, QTimer, QEvent
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPixmap, QPainterPath
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QStyledItemDelegate, QStyle, QMenu, QMessageBox, QComboBox)

from . import theme

ROLE = Qt.UserRole + 1
ROLE_PM = Qt.UserRole + 2
PLANNED = ("prevu", "attente", "recupere", "tete", "range", "erreur", "manque")
STATE = {"prevu": "programmé", "attente": "en attente de la diffusion", "recupere": "récupération en cours",
         "tete": "récupération du début", "range": "rangement", "erreur": "erreur", "manque": "manqué",
         "annule": "annulé"}


JOURS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def day(ts):
    t, now = time.localtime(ts), time.localtime()
    if t.tm_year == now.tm_year and t.tm_yday == now.tm_yday:
        return "Aujourd'hui"
    if t.tm_year == now.tm_year and t.tm_yday == now.tm_yday - 1:
        return "Hier"
    return "%s %d %s" % (JOURS[t.tm_wday], t.tm_mday, MOIS[t.tm_mon - 1])


def dur(s):
    s = int(max(0, s))
    return ("%d h %02d" % (s // 3600, s // 60 % 60)) if s >= 3600 else "%d min" % (s // 60)


class RecDelegate(QStyledItemDelegate):
    def sizeHint(self, opt, idx):
        r = idx.data(ROLE)
        return QSize(opt.rect.width(), 44 if r is None or r.get("_head") else 108)

    def paint(self, p, opt, idx):
        r = idx.data(ROLE) or {}
        rr = opt.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(opt.font)
        if r.get("_head"):
            f.setPixelSize(13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor(theme.MUTED))
            p.drawText(rr.adjusted(16, 0, 0, 0), Qt.AlignLeft | Qt.AlignBottom, r["_head"].upper())
            p.restore()
            return
        box = rr.adjusted(8, 4, -8, -4)
        sel = opt.state & QStyle.State_Selected
        if sel or opt.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#26331C" if sel else "#1B221E"))
            p.drawRoundedRect(box, 12, 12)
        art = QRect(box.left() + 10, box.top() + 8, 160, box.height() - 16)
        path = QPainterPath()
        path.addRoundedRect(art, 8, 8)
        p.setClipPath(path)
        p.fillRect(art, QColor("#1A201C"))
        pm = idx.data(ROLE_PM)
        if isinstance(pm, QPixmap) and not pm.isNull():
            sp = pm.scaled(art.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation) if r.get("image") \
                else pm.scaled(art.size() - QSize(30, 30), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(art.left() + (art.width() - sp.width()) // 2, art.top() + (art.height() - sp.height()) // 2, sp)
        p.setClipping(False)
        if r.get("state") == "encours":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#E5484D"))
            p.drawRoundedRect(QRect(art.left() + 6, art.top() + 6, 86, 20), 6, 6)
            f.setPixelSize(11)
            f.setWeight(QFont.Bold)
            p.setFont(f)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRect(art.left() + 6, art.top() + 6, 86, 20), Qt.AlignCenter, "● EN COURS")
        x = art.right() + 16
        w = box.right() - x - 12
        f.setPixelSize(16)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.ACCENT if sel else "#F4F7F4"))
        p.drawText(QRect(x, box.top() + 10, w, 22), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(r.get("title") or "", Qt.ElideRight, w))
        f.setWeight(QFont.Normal)
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor(theme.SOFT))
        meta = [r.get("chan_name") or "", "%s %s" % (day(r["start"]), hm(r["start"])) if r.get("start") else "",
                dur((r.get("stop") or 0) - (r.get("start") or 0))]
        if r.get("_planned"):
            meta.append(STATE.get(r.get("state"), r.get("state") or ""))
        elif r.get("state") == "encours":
            meta.append("enregistrement en cours")
        elif r.get("seen"):
            meta.append("vu")
        elif (r.get("pos") or 0) > 30:
            meta.append("reste %s" % dur(max(0, (r.get("end", 0) - r.get("begin", 0)) - r["pos"])))
        p.drawText(QRect(x, box.top() + 34, w, 18), Qt.AlignLeft | Qt.AlignVCenter, "  ·  ".join(m for m in meta if m))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRect(x, box.top() + 56, w, 36), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   QFontMetrics(f).elidedText((r.get("desc") or "").replace("\n", " "), Qt.ElideRight, w * 2 - 30))
        total = max(1, (r.get("end") or 0) - (r.get("begin") or 0))
        if not r.get("_planned") and not r.get("seen") and (r.get("pos") or 0) > 30:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRect(QRect(art.left(), art.bottom() - 4, int(art.width() * min(1, r["pos"] / total)), 4))
        p.restore()


class RecordingsPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.items, self.sched, self.chan = [], [], 0
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 14, 14, 8)
        head = QHBoxLayout()
        t = QLabel("Enregistrements")
        t.setObjectName("h1")
        head.addWidget(t, 1)
        self.chanBox = QComboBox()
        self.chanBox.setMinimumWidth(220)
        self.chanBox.currentIndexChanged.connect(self._chan)
        head.addWidget(self.chanBox)
        v.addLayout(head)
        help_ = QLabel("Entrée : regarder · clic droit ou touche Menu : plus de choix · Suppr : supprimer")
        help_.setObjectName("muted")
        v.addWidget(help_)
        self.list = QListWidget()
        self.list.setItemDelegate(RecDelegate(self.list))
        self.list.setMouseTracking(True)
        self.list.itemActivated.connect(self._activate)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda pos: self._menu(self.list.itemAt(pos)))
        self.list.installEventFilter(self)
        v.addWidget(self.list, 1)
        self.state = QLabel("")
        self.state.setObjectName("muted")
        v.addWidget(self.state)
        self.timer = QTimer(self, interval=10000, timeout=self._poll)

    def load(self):
        got = {}

        def done():
            if len(got) < 2:
                return
            self.items = got["lib"].get("recordings") or []
            self.sched = [r for r in got["sch"].get("recordings") or [] if r.get("state") in PLANNED]
            if got["sch"].get("problem") and not self.items:
                self.state.setText("Dossier des enregistrements : %s (à régler dans la page web, Configuration › Stockage)"
                                   % got["sch"]["problem"])
            else:
                self.state.setText("")
            self._fill_chans()
            self.render()
        self.app.api.get("/api/recordings/library", lambda d: (got.__setitem__("lib", d), done()), self._err)
        self.app.api.get("/api/recordings", lambda d: (got.__setitem__("sch", d), done()), self._err)
        self.timer.start()

    def _poll(self):
        if self.isVisible() and (self.sched or any(r.get("state") == "encours" for r in self.items)):
            self.load()

    def _err(self, e):
        self.state.setText("Erreur : %s" % e)

    def _fill_chans(self):
        keep = self.chan
        self.chanBox.blockSignals(True)
        self.chanBox.clear()
        self.chanBox.addItem("Toutes les chaînes", 0)
        seen = set()
        for r in self.items:
            if r.get("chan") not in seen:
                seen.add(r.get("chan"))
                self.chanBox.addItem(r.get("chan_name") or "?", r.get("chan"))
        i = self.chanBox.findData(keep)
        self.chanBox.setCurrentIndex(max(0, i))
        self.chanBox.blockSignals(False)

    def _chan(self):
        self.chan = self.chanBox.currentData() or 0
        self.render()

    def render(self):
        cur = self.list.currentItem().data(ROLE).get("id") if self.list.currentItem() and self.list.currentItem().data(ROLE) else None
        self.list.clear()
        rows = []
        plan = [dict(r, _planned=True) for r in self.sched if not self.chan or r.get("chan") == self.chan]
        if plan:
            rows.append({"_head": "Programmés"})
            rows += plan
        last = None
        for r in self.items:
            if self.chan and r.get("chan") != self.chan:
                continue
            d = day(r["start"])
            if d != last:
                rows.append({"_head": d})
                last = d
            rows.append(r)
        pick = None
        for r in rows:
            it = QListWidgetItem()
            it.setData(ROLE, r)
            if r.get("_head"):
                it.setFlags(Qt.NoItemFlags)
            else:
                art = r.get("image") or r.get("logo")
                if art:
                    self.app.api.pixmap(art, lambda pm, it=it: _safe(it, pm))
                if pick is None or r.get("id") == cur:
                    pick = it
            self.list.addItem(it)
        if pick:
            self.list.setCurrentItem(pick)
        if not rows:
            self.state.setText("Aucun enregistrement. Dans le guide, choisissez un programme puis « Enregistrer ».")
        self.list.setFocus()

    # --- actions ---
    def _activate(self, it):
        r = it.data(ROLE) if it else None
        if not r or r.get("_head"):
            return
        if r.get("_planned"):
            return self._menu(it)
        self.play(r, from_start=False)

    def play(self, r, from_start):
        url = r.get("url") or ""
        if r.get("state") == "encours":
            url += "?from=start"
        start = 0 if from_start or r.get("seen") else (r.get("pos") or 0)
        sub = "%s · %s %s – %s" % (r.get("chan_name") or "", day(r["start"]), hm(r["start"]), hm(r["stop"]))
        self.app.play_file(r.get("title") or "", self.app.api.media(url), start, sub,
                           progress={"kind": "rec", "id": r["id"]})

    def _menu(self, it):
        r = it.data(ROLE) if it else None
        if not r or r.get("_head"):
            return
        m = QMenu(self)
        if r.get("_planned"):
            if r.get("state") in ("prevu", "attente", "recupere", "tete"):
                m.addAction("Annuler l'enregistrement", lambda: self._act(r, "cancel"))
            if r.get("state") in ("erreur", "annule", "manque"):
                m.addAction("Retirer de la liste", lambda: self._act(r, "remove"))
        else:
            if (r.get("pos") or 0) > 30 and not r.get("seen"):
                m.addAction("Reprendre", lambda: self.play(r, False))
                m.addAction("Depuis le début", lambda: self.play(r, True))
            else:
                m.addAction("Regarder", lambda: self.play(r, True))
            m.addAction("Marquer comme non vu" if r.get("seen") else "Marquer comme vu",
                        lambda: self._act(r, "unseen" if r.get("seen") else "seen"))
            if r.get("state") != "encours":
                m.addSeparator()
                m.addAction("Supprimer…", lambda: self._delete(r))
        if m.actions():
            rect = self.list.visualItemRect(it)
            m.exec(self.list.viewport().mapToGlobal(rect.center()))

    def _act(self, r, action):
        self.app.api.post("/api/recordings/action", {"id": r["id"], "action": action}, lambda d: self.load(),
                          lambda e: self.app.toast(str(e)))

    def _delete(self, r):
        if QMessageBox.question(self, "Supprimer", "Supprimer « %s » ?\nLe fichier est effacé du serveur." %
                                (r.get("title") or "")) == QMessageBox.Yes:
            self._act(r, "delete")

    def eventFilter(self, obj, ev):
        if obj is self.list and ev.type() == QEvent.KeyPress:
            it = self.list.currentItem()
            if ev.key() in (Qt.Key_Menu, Qt.Key_M):
                self._menu(it)
                return True
            if ev.key() == Qt.Key_Delete and it and it.data(ROLE) and not it.data(ROLE).get("_planned"):
                self._delete(it.data(ROLE))
                return True
        return super().eventFilter(obj, ev)


def _safe(it, pm):
    try:
        it.setData(ROLE_PM, pm)
    except RuntimeError:
        pass
