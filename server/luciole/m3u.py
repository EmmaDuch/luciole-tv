"""Abonnement donné par une liste M3U (remix 88) plutôt que par l'API Xtream.

La liste est lue en entier à chaque synchronisation, puis gardée dans le dossier des données (m3u-<id>.json) :
les adresses des flux y sont, et le serveur les retrouve après un redémarrage sans la retélécharger.

Le client a la même allure que xtream.Xtream (login, api, open_epg, live_url…) : la synchronisation, la lecture
et les fiches n'ont pas à savoir d'où vient le catalogue. Ce qu'une liste M3U ne donne pas (fiches détaillées,
replay, état du compte) répond vide.

Rangement des entrées :
- l'adresse dit souvent ce que c'est (…/movie/…, …/series/…, …/live/…, comme les listes « m3u_plus ») ;
- sinon, une vidéo (.mp4, .mkv…) est un film, ou un épisode quand le nom porte S01E02 ; le reste est du direct.
Les épisodes d'un même titre forment une série. Le groupe (group-title) devient la catégorie.
Les numéros sont tirés de l'adresse (crc32) : ils ne bougent pas d'une synchronisation à l'autre, ce qui garde
les favoris, les reprises et les bouquets.
"""
import json
import os
import re
import threading
import urllib.parse
import urllib.request
import zlib

from . import PLAYER_UAS, UA, set_ua, ua_for, ua_value
from .xtream import XtreamError

ATTR = re.compile(r'([\w-]+)="([^"]*)"')
EP = re.compile(r"(?i)^(.*?)[\s._-]*S(\d{1,2})[\s._-]*E(\d{1,3})\b")
VIDEO_EXT = re.compile(r"(?i)\.(mp4|mkv|avi|mov|m4v|wmv|mpg|mpeg|webm)(?:$|\?)")
URL_KIND = re.compile(r"(?i)/(movie|series|live)/")


def is_xtream_link(url):
    """Une liste « get.php?username=…&password=… » d'un serveur Xtream : (serveur, identifiant, mot de passe)."""
    try:
        u = urllib.parse.urlsplit(url.strip())
        q = urllib.parse.parse_qs(u.query)
    except ValueError:
        return None
    if not u.path.endswith("get.php") or not q.get("username") or not q.get("password"):
        return None
    return "%s://%s" % (u.scheme or "http", u.netloc), q["username"][0], q["password"][0]


def _id(text):
    return zlib.crc32(text.encode("utf-8", "replace")) & 0x7FFFFFFF


def parse(text):
    """Les entrées d'une liste M3U : [{name, url, logo, group, tvg_id, kind}], et l'adresse du guide (url-tvg)."""
    entries, guide, cur = [], "", None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#EXTM3U"):
            a = dict(ATTR.findall(line))
            guide = a.get("url-tvg") or a.get("x-tvg-url") or ""
            guide = guide.split(",")[0].strip()
        elif line.startswith("#EXTINF"):
            head, _, title = line.partition(",")
            a = dict(ATTR.findall(head))
            cur = {"name": (title or a.get("tvg-name") or "").strip(), "logo": a.get("tvg-logo") or "",
                   "group": a.get("group-title") or "", "tvg_id": a.get("tvg-id") or ""}
        elif line.startswith("#EXTGRP:") and cur is not None:
            cur["group"] = cur["group"] or line[8:].strip()
        elif line.startswith("#"):
            continue
        else:
            e = cur or {"name": line.rsplit("/", 1)[-1], "logo": "", "group": "", "tvg_id": ""}
            e["url"] = line
            m = URL_KIND.search(urllib.parse.urlsplit(line).path)
            if m:
                e["kind"] = {"movie": "vod", "series": "episode", "live": "live"}[m.group(1).lower()]
            elif VIDEO_EXT.search(line):
                e["kind"] = "episode" if EP.match(e["name"]) else "vod"
            else:
                e["kind"] = "live"
            if e["kind"] == "episode" and not EP.match(e["name"]):
                e["kind"] = "vod"
            entries.append(e)
            cur = None
    return entries, guide


def build(entries):
    """Le catalogue rangé comme les réponses de l'API Xtream, et les adresses de chaque flux."""
    cats = {"live": {}, "vod": {}, "series": {}}
    lists = {"live": [], "vod": [], "series": []}
    urls = {"live": {}, "vod": {}, "episode": {}}
    shows = {}

    def cat(kind, group):
        g = group or "Sans catégorie"
        c = cats[kind]
        if g not in c:
            c[g] = {"category_id": str(_id(kind + ":" + g)), "category_name": g}
        return c[g]["category_id"]

    num = 0
    for e in entries:
        k = e["kind"]
        if k == "live":
            sid = _id(e["url"])
            num += 1
            urls["live"][str(sid)] = e["url"]
            lists["live"].append({"stream_id": sid, "num": num, "name": e["name"], "stream_icon": e["logo"],
                                  "category_id": cat("live", e["group"]), "epg_channel_id": e["tvg_id"]})
        elif k == "vod":
            sid = _id(e["url"])
            urls["vod"][str(sid)] = e["url"]
            ext = (VIDEO_EXT.search(e["url"]) or [None, "mp4"])[1]
            lists["vod"].append({"stream_id": sid, "name": e["name"], "stream_icon": e["logo"],
                                 "category_id": cat("vod", e["group"]), "container_extension": ext.lower(),
                                 "added": 0})
        else:
            m = EP.match(e["name"])
            title = re.sub(r"[\s._-]+$", "", m.group(1)).strip() or e["name"]
            key = title.lower()
            sh = shows.get(key)
            if sh is None:
                sid = _id("series:" + key)
                sh = shows[key] = {"series_id": sid, "name": title, "cover": e["logo"],
                                   "category_id": cat("series", e["group"]), "episodes": {}}
                lists["series"].append(sh)
            eid = _id(e["url"])
            urls["episode"][str(eid)] = e["url"]
            ext = (VIDEO_EXT.search(e["url"]) or [None, "mp4"])[1]
            season, ep = int(m.group(2)), int(m.group(3))
            sh["episodes"].setdefault(str(season), []).append({
                "id": str(eid), "episode_num": ep, "season": season, "title": e["name"],
                "container_extension": ext.lower(), "info": {"movie_image": e["logo"]}})
    for sh in lists["series"]:
        for eps in sh["episodes"].values():
            eps.sort(key=lambda x: x["episode_num"])
    return {"cats": {k: list(v.values()) for k, v in cats.items()}, "lists": lists, "urls": urls}


class M3u:
    """Un abonnement M3U : x est une entrée [[xtream]] avec type = "m3u" et l'adresse de la liste dans « m3u »."""

    def __init__(self, x, timeout=60, data_dir=None):
        self.url = x.get("m3u") or ""
        self.x = x
        self.live_format = "ts"
        self.epg_url = x.get("epg_url") or ""
        self.timeout = timeout
        self.cache = os.path.join(data_dir, "m3u-%s.json" % x.get("id")) if data_dir else None
        self.data = None
        self.guide = ""
        self.mtime = 0          # la liste gardée sur disque, relue quand une synchronisation l'a refaite
        self._lock = threading.Lock()

    def _open(self, url, timeout=None, ua=None):
        req = urllib.request.Request(url, headers={"User-Agent": ua or ua_for(url), "Accept-Encoding": "identity"})
        return urllib.request.urlopen(req, timeout=timeout or self.timeout)

    def fetch(self):
        """Télécharge et range la liste ; XtreamError si elle est injoignable ou vide."""
        fixed = ua_value(self.x.get("user_agent"))
        if fixed:
            set_ua(self.url, fixed, save=False)
        raw = None
        try:
            with self._open(self.url) as r:
                raw = r.read()
        except Exception as e:
            if getattr(e, "code", None) in (401, 403) and not fixed:
                for name, ua in PLAYER_UAS:             # remix 113 : présenté comme un lecteur IPTV courant
                    try:
                        with self._open(self.url, ua=ua) as r:
                            raw = r.read()
                        set_ua(self.url, ua)
                        break
                    except Exception:
                        continue
            if raw is None:
                # l'adresse contient souvent l'identifiant et le mot de passe : jamais dans le message
                raise XtreamError("liste M3U injoignable (%s)" % (getattr(e, "code", None) or e.__class__.__name__)) from None
        if raw[:2] == b"\x1f\x8b":
            import gzip
            raw = gzip.decompress(raw)
        entries, guide = parse(raw.decode("utf-8", "replace"))
        if not entries:
            raise XtreamError("la liste M3U ne contient aucune chaîne ni vidéo")
        data = build(entries)
        data["guide"] = guide
        with self._lock:
            self.data, self.guide = data, guide
        if self.cache:
            try:
                tmp = self.cache + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
                os.replace(tmp, self.cache)
                self.mtime = os.path.getmtime(self.cache)
            except OSError:
                pass
        return data

    def _get(self):
        mt = 0
        if self.cache:
            try:
                mt = os.path.getmtime(self.cache)
            except OSError:
                mt = 0
        with self._lock:
            if self.data is not None and mt <= self.mtime:
                return self.data
        if mt:
            try:
                with open(self.cache, encoding="utf-8") as f:
                    data = json.load(f)
                with self._lock:
                    self.data, self.guide, self.mtime = data, data.get("guide") or "", mt
                return data
            except (OSError, ValueError):
                pass
        return self.fetch()

    # ---------- la même allure que le client Xtream ----------
    def login(self):
        data = self.fetch()
        n = {k: len(v) for k, v in data["lists"].items()}
        return {"user_info": {"auth": 1, "status": "M3U"}, "server_info": {},
                "m3u": {"live": n["live"], "vod": n["vod"], "series": n["series"]}}

    def api(self, action=None, _timeout=None, **params):
        if not action:
            return self.login()
        d = self._get()
        if action == "get_live_categories":
            return d["cats"]["live"]
        if action == "get_vod_categories":
            return d["cats"]["vod"]
        if action == "get_series_categories":
            return d["cats"]["series"]
        if action == "get_live_streams":
            return d["lists"]["live"]
        if action == "get_vod_streams":
            return d["lists"]["vod"]
        if action == "get_series":
            return [{k: v for k, v in s.items() if k != "episodes"} for s in d["lists"]["series"]]
        if action == "get_series_info":
            sid = int(params.get("series_id") or 0)
            for s in d["lists"]["series"]:
                if int(s["series_id"]) == sid:
                    return {"info": {"name": s["name"], "cover": s.get("cover") or ""},
                            "seasons": [{"season_number": int(k), "name": "Saison %s" % k} for k in sorted(s["episodes"], key=int)],
                            "episodes": s["episodes"]}
            return {}
        if action == "get_vod_info":
            vid = str(params.get("vod_id") or "")
            for v in d["lists"]["vod"]:
                if str(v["stream_id"]) == vid:
                    return {"info": {"name": v["name"], "movie_image": v.get("stream_icon") or ""},
                            "movie_data": {"stream_id": v["stream_id"], "name": v["name"],
                                           "container_extension": v.get("container_extension") or "mp4"}}
            return {}
        return {}                    # guide court, replay… : rien dans une liste M3U

    def open_epg(self):
        self._get()
        url = self.epg_url or self.guide
        if not url:
            raise XtreamError("la liste M3U n'indique pas de guide (url-tvg) : ajoutez-en un dans les réglages avancés")
        return self._open(url)

    def _url(self, kind, sid):
        u = self._get()["urls"][kind].get(str(sid))
        if not u:
            raise XtreamError("flux absent de la liste M3U (synchronisez de nouveau)")
        return u

    def live_url(self, stream_id):
        return self._url("live", stream_id)

    def movie_url(self, stream_id, ext):
        return self._url("vod", stream_id)

    def episode_url(self, episode_id, ext):
        return self._url("episode", episode_id)

    def replay_url(self, stream_id, start_ts, minutes, provider_tz=""):
        raise XtreamError("pas de replay avec une liste M3U")
