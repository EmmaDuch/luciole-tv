"""Dialogue avec le serveur Luciole (le même que l'appli TV), sans bloquer l'interface."""
import json
from urllib.parse import quote

from PySide6.QtCore import QObject, QUrl, QByteArray, Signal, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply


def normalize(addr):
    """« 192.168.1.10 » -> « http://192.168.1.10:8765 » (comme l'appli TV)."""
    addr = (addr or "").strip().rstrip("/")
    if not addr:
        return ""
    if not addr.lower().startswith(("http://", "https://")):
        addr = "http://" + addr
    host = addr.split("://", 1)[1]
    if ":" not in host.split("/")[0]:
        addr += ":8765"
    return addr


class ApiError(Exception):
    def __init__(self, msg, status=0):
        super().__init__(msg)
        self.status = status


class Api(QObject):
    """api.get(chemin, ok, ko) ; ok(données), ko(ApiError). Les réponses arrivent dans le fil de l'interface."""
    skewChanged = Signal()

    def __init__(self, base="", token=""):
        super().__init__()
        self.base, self.token, self.unlock = base, token, ""
        self.skew = 0
        self.tint = ""
        self.nam = QNetworkAccessManager(self)
        self._img_cache = {}

    # --- adresses ---
    def url(self, path):
        return self.base + path

    def media(self, path):
        """Fichier servi par le serveur (enregistrement, bibliothèque) : adresse complète avec le jeton."""
        if not path:
            return ""
        if path.startswith(("http://", "https://")):
            return path
        u = self.base + path
        if self.token:
            u += ("&" if "?" in u else "?") + "token=" + quote(self.token)
        return u

    def img(self, path):
        # logos d'une seule couleur, celle du thème (Réglages de l'appli) : le serveur les fabrique
        if self.tint and path and ("?m=logo" in path or "&m=logo" in path):
            path += "&t=" + self.tint
        return self.media(path)

    # --- requêtes ---
    def _req(self, method, path, body=None, ok=None, ko=None, base=None, timeout=20000):
        req = QNetworkRequest(QUrl((base or self.base) + path))
        req.setTransferTimeout(timeout)
        if self.token:
            req.setRawHeader(b"X-Luciole-Token", self.token.encode())
        if self.unlock:
            req.setRawHeader(b"X-Luciole-Unlock", self.unlock.encode())
        data = None
        if body is not None:
            req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
            data = QByteArray(json.dumps(body).encode())
        if method == "GET":
            rep = self.nam.get(req)
        elif method == "POST":
            rep = self.nam.post(req, data or QByteArray(b"{}"))
        elif method == "DELETE":
            rep = self.nam.deleteResource(req)
        else:
            rep = self.nam.sendCustomRequest(req, method.encode(), data or QByteArray())

        def done():
            status = rep.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) or 0
            raw = bytes(rep.readAll())
            err = rep.error()
            rep.deleteLater()
            try:
                d = json.loads(raw.decode("utf-8")) if raw else {}
            except ValueError:
                d = {}
            if err != QNetworkReply.NetworkError.NoError and not status:
                if ko:
                    msg = "le serveur ne répond pas" if err in (QNetworkReply.NetworkError.OperationCanceledError,
                                                                QNetworkReply.NetworkError.TimeoutError) \
                        else "serveur injoignable"
                    ko(ApiError(msg, 0))
                return
            if status >= 400:
                if ko:
                    ko(ApiError((d.get("error") if isinstance(d, dict) else None) or "erreur %d" % status, status))
                return
            if isinstance(d, dict) and isinstance(d.get("now"), (int, float)):
                import time
                self.skew = int(d["now"] - time.time())
            if ok:
                ok(d)
        rep.finished.connect(done)
        return rep

    def get(self, path, ok=None, ko=None, **kw):
        return self._req("GET", path, None, ok, ko, **kw)

    def post(self, path, body=None, ok=None, ko=None, **kw):
        return self._req("POST", path, body or {}, ok, ko, **kw)

    def delete(self, path, ok=None, ko=None):
        return self._req("DELETE", path, None, ok, ko)

    # --- images (logos, affiches) ---
    def pixmap(self, path, cb):
        """cb(QPixmap) quand l'image est là (gardée en mémoire pour la suite)."""
        u = self.img(path)
        if not u:
            return
        pm = self._img_cache.get(u)
        if pm is not None:
            cb(pm)
            return
        rep = self.nam.get(QNetworkRequest(QUrl(u)))

        def done():
            raw = rep.readAll()
            rep.deleteLater()
            p = QPixmap()
            if p.loadFromData(raw):
                if len(self._img_cache) > 1500:
                    self._img_cache.clear()
                self._img_cache[u] = p
                cb(p)
        rep.finished.connect(done)
