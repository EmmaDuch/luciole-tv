"""Fenêtre principale de Luciole pour ordinateur : lecture seulement (la configuration reste dans la page web)."""
import locale
import os
import sys
import time

from PySide6.QtCore import Qt, QSettings, QTimer, QUrl
from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QDesktopServices, QSurfaceFormat
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QStackedWidget, QLineEdit, QPushButton, QFrame, QCheckBox,
                               QInputDialog, QMessageBox)

from . import VERSION, theme
from .api import Api, normalize
from .live import LivePage
from .player import PlayerPage
from .remote import Remote
from .vod import CatalogPage, LibraryPage
from .guide import GuidePage
from .recordings import RecordingsPage

HERE = os.path.dirname(os.path.abspath(__file__))


class ConnectPage(QWidget):
    """Première ouverture (ou serveur injoignable) : l'adresse du serveur Luciole."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(520)
        v = QVBoxLayout(card)
        v.setContentsMargins(36, 32, 36, 32)
        v.setSpacing(12)
        t = QLabel("Luciole")
        t.setObjectName("h1")
        v.addWidget(t)
        s = QLabel("Adresse du serveur Luciole de la maison. La configuration (abonnements, bouquets, guide) "
                   "se fait dans sa page web.")
        s.setObjectName("soft")
        s.setWordWrap(True)
        v.addWidget(s)
        self.addr = QLineEdit()
        self.addr.setPlaceholderText("192.168.1.10  (port 8765 par défaut)")
        self.addr.returnPressed.connect(self.go)
        v.addWidget(self.addr)
        self.token = QLineEdit()
        self.token.setPlaceholderText("Jeton (seulement s'il est réglé sur le serveur)")
        self.token.setEchoMode(QLineEdit.Password)
        self.token.returnPressed.connect(self.go)
        v.addWidget(self.token)
        self.msg = QLabel("")
        self.msg.setObjectName("err")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        b = QPushButton("Se connecter")
        b.setObjectName("primary")
        b.clicked.connect(self.go)
        v.addWidget(b)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

    def fill(self, msg=""):
        self.addr.setText(self.app.settings.value("server", ""))
        self.token.setText(self.app.settings.value("token", ""))
        self.msg.setText(msg)
        self.addr.setFocus()

    def go(self):
        base = normalize(self.addr.text())
        if not base:
            return self.msg.setText("Indiquez l'adresse du serveur.")
        self.msg.setText("Connexion…")
        self.app.try_connect(base, self.token.text().strip(), on_error=self.msg.setText)


class Placeholder(QWidget):
    def __init__(self, title, text):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(40, 30, 40, 30)
        t = QLabel(title)
        t.setObjectName("h1")
        v.addWidget(t)
        s = QLabel(text)
        s.setObjectName("soft")
        s.setWordWrap(True)
        v.addWidget(s)
        v.addStretch(1)


class SettingsPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        v.setContentsMargins(40, 30, 40, 30)
        v.setSpacing(14)
        t = QLabel("Réglages")
        t.setObjectName("h1")
        v.addWidget(t)
        self.srv = QLabel("")
        self.srv.setObjectName("soft")
        v.addWidget(self.srv)
        self.fs = QCheckBox("Démarrer en plein écran (PC de salon)")
        self.fs.setChecked(app.settings.value("ui/fullscreen", False, bool))
        self.fs.toggled.connect(lambda on: app.settings.setValue("ui/fullscreen", on))
        v.addWidget(self.fs)
        self.tint = QCheckBox("Logos des chaînes dans la couleur du thème (sinon : couleurs d'origine)")
        self.tint.setChecked(app.settings.value("ui/logoTint", False, bool))
        self.tint.toggled.connect(self._tint)
        v.addWidget(self.tint)
        row = QHBoxLayout()
        b1 = QPushButton("Changer de serveur")
        b1.clicked.connect(lambda: app.show_connect(""))
        b2 = QPushButton("Ouvrir la configuration (page web)")
        b2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(app.api.base + "/reglages")))
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        v.addLayout(row)
        keys = QLabel(
            "<b>Raccourcis</b><br>"
            "Entrée : regarder · F ou F11 : plein écran · Échap : revenir<br>"
            "Direct : ↑ ↓ chaîne précédente / suivante, chiffres : numéro de chaîne<br>"
            "Films et séries : ← → 10 s, ↑ ↓ 1 min, N : épisode suivant<br>"
            "O (ou clic droit) : son et sous-titres, R : enregistrer le programme en cours (direct)<br>"
            "Espace : pause, A : piste son suivante, S : sous-titres, M : muet, + / - : volume, I : infos techniques<br>"
            "Menus : Échap revient au menu de gauche, → ou Entrée entre dans la page")
        keys.setObjectName("soft")
        keys.setTextFormat(Qt.RichText)
        v.addWidget(keys)
        v.addStretch(1)
        ver = QLabel("Luciole pour ordinateur %s" % VERSION)
        ver.setObjectName("muted")
        v.addWidget(ver)

    def _tint(self, on):
        self.app.settings.setValue("ui/logoTint", on)
        self.app.api.tint = theme.ACCENT.lstrip("#") if on else ""
        self.app.toast("Les logos changent au prochain chargement des listes")

    def refresh(self):
        self.srv.setText("Serveur : %s" % self.app.api.base)


class Main(QMainWindow):
    def __init__(self, qapp):
        super().__init__()
        self.qapp = qapp
        self.settings = QSettings("Luciole", "Luciole")
        self.api = Api()
        if self.settings.value("ui/logoTint", False, bool):
            self.api.tint = theme.ACCENT.lstrip("#")
        # chaînes dont le son n'apparaît qu'avec l'analyse normale du flux (retenues d'une fois sur l'autre)
        self.slow_probe = set(int(x) for x in str(self.settings.value("live/slowProbe", "") or "").split(",") if x.strip().isdigit())
        self.setWindowTitle("Luciole")
        icon = os.path.join(HERE, "icon.png")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))
        self.resize(1440, 860)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.connectPage = ConnectPage(self)
        self.stack.addWidget(self.connectPage)

        # l'appli : menu à gauche, pages à droite
        self.shell = QWidget()
        self.shell.setObjectName("root")
        h = QHBoxLayout(self.shell)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(230)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 12)
        brand = QLabel("●  Luciole")
        brand.setObjectName("brand")
        brand.setStyleSheet("QLabel#brand{color:#F4F7F4}")
        sv.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        sv.addWidget(self.nav, 1)
        h.addWidget(side)
        self.pages = QStackedWidget()
        h.addWidget(self.pages, 1)
        self.stack.addWidget(self.shell)

        self.live = LivePage(self)
        self.live.watch.connect(self.watch_live)
        self.settingsPage = SettingsPage(self)
        soon = "Arrive à l'étape suivante de l'application."
        self.films = CatalogPage(self, "vod")
        self.series = CatalogPage(self, "series")
        self.guide = GuidePage(self)
        self.recs = RecordingsPage(self)
        self.library = LibraryPage(self)
        for name, page in (("Direct", self.live),
                           ("Guide TV", self.guide),
                           ("Films", self.films),
                           ("Séries", self.series),
                           ("Enregistrements", self.recs),
                           ("Bibliothèque", self.library),
                           ("Réglages", self.settingsPage)):
            self.nav.addItem(QListWidgetItem(name))
            self.pages.addWidget(page)
        self.nav.currentRowChanged.connect(self._nav)
        self.nav.installEventFilter(self)          # au clavier : → ou Entrée entre dans la page

        self.player = PlayerPage(self)
        self.player.closed.connect(self.close_player)
        self.remote = Remote(self)
        self.stack.addWidget(self.player)

        # petit message en bas de la fenêtre
        self.toastL = QLabel(self)
        self.toastL.setObjectName("toast")
        self.toastL.hide()
        self.toastT = QTimer(self, singleShot=True, timeout=self.toastL.hide)

        QShortcut(QKeySequence(Qt.Key_F11), self, activated=self.toggle_fullscreen)

        if self.settings.value("ui/fullscreen", False, bool):
            QTimer.singleShot(0, self.showFullScreen)
        base = self.settings.value("server", "")
        if base:
            self.try_connect(base, self.settings.value("token", ""),
                             on_error=lambda m: self.show_connect("Serveur injoignable : %s" % m))
        else:
            self.show_connect("")

    # ---------- connexion ----------
    def show_connect(self, msg):
        self.stack.setCurrentWidget(self.connectPage)
        self.connectPage.fill(msg)

    def try_connect(self, base, token, on_error):
        self.api.base, self.api.token = base, token

        def ok(d):
            self.settings.setValue("server", base)
            self.settings.setValue("token", token)
            self.stack.setCurrentWidget(self.shell)
            self.settingsPage.refresh()
            self.nav.setCurrentRow(0)
            self.live.load()
            self.remote.start()             # télécommande par le serveur : un autre outil peut voir et commander l'appli
            if d.get("setup"):
                self.toast("Le serveur n'a pas encore d'abonnement : ajoutez-le dans sa page web.")

        def ko(e):
            on_error("le jeton n'est pas le bon" if e.status in (401, 403) else str(e))
        self.api.get("/api/status", ok, ko, timeout=8000)

    def _nav(self, row):
        self.pages.setCurrentIndex(row)
        w = self.pages.currentWidget()
        if w is self.live:
            self.live.focus_list()
        elif isinstance(w, CatalogPage) or w in (self.guide, self.recs):
            w.load()

    def focus_page(self):
        w = self.pages.currentWidget()
        if w is self.live:
            self.live.focus_list()
        elif isinstance(w, CatalogPage):
            (w.detail.bPlay if w.stack.currentWidget() is w.detail else w.grid).setFocus()
        elif w is self.guide:
            w.grid.setFocus()
        elif w is self.recs:
            w.list.setFocus()
        else:
            w.setFocus()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is self.nav and ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter):
            self.focus_page()
            return True
        return super().eventFilter(obj, ev)

    # ---------- lecture ----------
    def watch_live(self, channels, idx):
        self.stack.setCurrentWidget(self.player)
        self.player.setFocus()
        self.player.open_live(channels, idx)

    def play_movie(self, d, from_start=False):
        facts = " · ".join(str(x) for x in (d.get("year"), d.get("genre")) if x)
        self.stack.setCurrentWidget(self.player)
        self.player.setFocus()
        self.player.open_vod({"title": d.get("name") or "", "sub": facts,
                              "q": "/api/play?kind=movie&id=%s&maxh=0" % d["id"],
                              "progress": {"kind": "movie", "id": d["id"]}, "from_start": from_start})

    def play_episodes(self, info, eps, i, from_start=False):
        ep = eps[i]
        nxt = (lambda: self.play_episodes(info, eps, i + 1, True)) if i + 1 < len(eps) else None
        self.stack.setCurrentWidget(self.player)
        self.player.setFocus()
        self.player.open_vod({
            "title": info.get("name") or "",
            "sub": "Saison %s · Épisode %s  %s" % (ep.get("season"), ep.get("episode"), ep.get("title") or ""),
            "q": "/api/play?kind=episode&id=%s&ext=%s&series=%s" % (ep["id"], ep.get("ext") or "mp4", info["id"]),
            "progress": {"kind": "episode", "id": ep["id"], "series_id": info["id"]},
            "from_start": from_start, "next": nxt})

    def play_file(self, title, url, start=0, sub="", progress=None):
        """Fichier du serveur (enregistrement…) : reprise et position enregistrée."""
        self.stack.setCurrentWidget(self.player)
        self.player.setFocus()
        self.player.open_vod({"title": title, "sub": sub, "url": url, "start": start, "progress": progress})

    def play_replay(self, ch, pg):
        self.stack.setCurrentWidget(self.player)
        self.player.setFocus()
        self.player.open_vod({"title": pg.get("title") or "", "sub": "%s · replay" % (ch.get("name") or ""),
                              "q": "/api/play?kind=replay&id=%s&start=%d&stop=%d" % (ch["id"], pg["start"], pg["stop"])})

    def watch_channel(self, ch):
        """Depuis le guide : la chaîne, avec sa liste pour zapper (celle du guide)."""
        chans = self.guide.grid.chans or [ch]
        idx = next((i for i, c in enumerate(chans) if c.get("id") == ch.get("id")), 0)
        live = []
        now = time.time() + self.api.skew
        for c in chans:                      # le guide donne les programmes : on en tire « en cours » et « ensuite »
            progs = c.get("programmes") or []
            cur = next((p for p in progs if p["start"] <= now < p["stop"]), None)
            nxt = next((p for p in progs if p["start"] >= now), None)
            live.append(dict(c, now=cur or {}, next=nxt or {}))
        self.watch_live(live, idx)

    def close_player(self):
        self.stack.setCurrentWidget(self.shell)
        w = self.pages.currentWidget()
        if isinstance(w, CatalogPage):
            # la fiche montre la nouvelle position de lecture (Reprendre…, épisodes vus)
            QTimer.singleShot(600, w.detail.refresh)
            w.detail.bPlay.setFocus()
        elif w is self.recs:
            QTimer.singleShot(600, self.recs.load)
            self.recs.list.setFocus()
        elif w is self.guide:
            self.guide.grid.setFocus()
        else:
            self.live.focus_list()

    def keyPressEvent(self, e):
        w = self.pages.currentWidget()
        if e.key() in (Qt.Key_Escape, Qt.Key_Back, Qt.Key_Backspace) and self.stack.currentWidget() is self.shell:
            if isinstance(w, CatalogPage) and w.back():
                return
            if not self.nav.hasFocus():          # Échap : retour au menu de gauche (télécommande, clavier)
                return self.nav.setFocus()
            if self.isFullScreen():
                return self.showNormal()
        super().keyPressEvent(e)

    # ---------- utilitaires ----------
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def toast(self, text, ms=3500):
        self.toastL.setText(text)
        self.toastL.adjustSize()
        self.toastL.move((self.width() - self.toastL.width()) // 2, self.height() - self.toastL.height() - 40)
        self.toastL.show()
        self.toastL.raise_()
        self.toastT.start(ms)

    def ask_pin(self, then, cancel=None):
        """Contenu verrouillé par le code parental : on demande le code, puis on refait la demande."""
        pin, ok = QInputDialog.getText(self, "Code parental", "Code :", QLineEdit.Password)
        if not ok or not pin:
            if cancel:
                cancel()
            return

        def good(r):
            self.api.unlock = r.get("token") or ""
            then()

        def bad(e):
            QMessageBox.warning(self, "Code parental", "Code refusé : %s" % e)
            if cancel:
                cancel()
        self.api.post("/api/lock/unlock", {"pin": pin}, good, bad)

    def closeEvent(self, e):
        self.player.shutdown()
        super().closeEvent(e)


def main():
    # mpv dessine en OpenGL dans la fenêtre Qt
    fmt = QSurfaceFormat.defaultFormat()
    fmt.setSwapInterval(1)
    QSurfaceFormat.setDefaultFormat(fmt)
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    qapp = QApplication(sys.argv)
    qapp.setApplicationName("Luciole")
    qapp.setDesktopFileName("luciole")
    qapp.setStyleSheet(theme.QSS)
    locale.setlocale(locale.LC_NUMERIC, "C")       # exigé par libmpv
    w = Main(qapp)
    w.show()
    return qapp.exec()
