"""Serveur Luciole : API JSON pour l'appli TV.

Lancement : python3 -m luciole.server
"""
import base64
import gzip
import json
import sqlite3
import subprocess
import mimetypes
import logging
import os
import re
import shutil
import threading
import urllib.parse
import urllib.error
import sys
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import UA, ua_for, load_ua, __version__, common, m3u, qr, relay, artwork, backups, sauvegarde, downloads, files, fusion, posters, progs, scrape, shares, bouquets, config_edit, convert, custom, epg_ext, filters, grabber, library, lock, manual, medias, providers, remote, sync, tvwake, xtream
from .common import CONFIG_PATH, connect, load_config, merge_hosts, norm, now, simp, title_key, to_float, to_int, year_of
from .filters import visible
from .images import ImageCache
from .xtream import XtreamError

log = logging.getLogger("luciole.server")

INFO_TTL = 6 * 3600
DONE_RATIO = 0.92


_YT = re.compile(r"(?:v=|youtu\.be/|embed/|shorts/)?([A-Za-z0-9_-]{11})(?:[?&#].*)?$")


def _youtube_id(value):
    """Accepte un identifiant YouTube ou une adresse complète ; renvoie l'identifiant ou ''."""
    value = (value or "").strip()
    if not value:
        return ""
    m = _YT.search(value)
    return m.group(1) if m else ""


def _b64(value):
    """Le guide complet Xtream encode titres et résumés en base64."""
    if not value:
        return ""
    try:
        text = base64.b64decode(value, validate=True).decode("utf-8").strip()
        if text and all(c.isprintable() or c in "\n\t" for c in text):
            return text
    except Exception:
        pass
    return str(value).strip()


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


files.ApiError = ApiError           # le gestionnaire de fichiers répond avec les mêmes erreurs


_QUALITY = re.compile(r"\b(4K|UHD|FHD|HD|SD)\b", re.IGNORECASE)
_QNAMES = {"4K": "4K", "UHD": "4K", "FHD": "FHD", "HD": "HD", "SD": "SD"}


def _quality(name):
    """Qualité annoncée par le fournisseur dans le nom de la chaîne."""
    found = [_QNAMES[m.group(1).upper()] for m in _QUALITY.finditer(name or "")]
    for q in ("4K", "FHD", "HD", "SD"):
        if q in found:
            return q
    return ""


def _ext(value):
    value = re.sub(r"[^A-Za-z0-9]", "", value or "")
    return value[:5] or "mp4"


def restart_soon(delay=1.0):
    """Relance le serveur (nouvelle configuration) juste après avoir répondu à la page."""
    def go():
        time.sleep(delay)
        log.info("redémarrage pour appliquer la nouvelle configuration")
        logging.shutdown()
        if os.name == "nt":
            os._exit(3)          # Windows : le lanceur (luciole.cmd) relance le serveur quand il sort avec le code 3
        os.execv(sys.executable, list(getattr(sys, "orig_argv", None) or [sys.executable, "-m", "luciole.server"]))
    threading.Thread(target=go, daemon=True).start()


class Luciole:
    """Toute la logique de l'API, séparée du transport HTTP."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._local = threading.local()
        load_ua(os.path.join(cfg["server"]["data_dir"], "ua.json"))   # lecteurs IPTV retenus par fournisseur
        self.reg = providers.Registry(cfg, self.db)
        self.images = ImageCache(cfg, lambda: self.db)
        self._sync_thread = None
        self._prefetching = set()
        self._back_fetching = set()
        self.media_job = None
        self.converter = convert.Converter(cfg)
        self.dl = downloads.Manager(self)       # téléchargements et enregistrements, sur le serveur
        self.remote = remote.Remote(os.path.join(cfg["server"]["data_dir"], "appareils.json"))   # télécommande des appareils
        self.files = files.Files(self)          # page /fichiers
        self.scraper = scrape.Scraper(self)     # infos TMDB écrites dans les dossiers (page /fichiers)
        self.watcher = None
        manual.publish(self.db)
        filters.apply(self.db, cfg)  # la config a pu changer depuis la dernière synchro
        custom.seed_rules(self.db)
        epg_ext.set_grabber_file(grabber.guide_file(cfg))   # guide récupéré par le grabber intégré
        epg_ext.apply_map(self.db)
        medias.ensure_categories(self.db)
        medias.allow_tmdb_images(self.db, cfg)

    def start_watcher(self):
        """Surveille le téléviseur dans un fil à part : au premier plan il n'y a rien à faire."""
        if self.watcher and self.watcher.is_alive():
            return self.watcher
        # le fil a sa propre connexion : sqlite n'aime pas être partagé entre fils
        self.watcher = tvwake.Watcher(self.cfg, self.cfg["server"]["data_dir"], connect(self.cfg))
        self.watcher.start()
        return self.watcher

    @property
    def db(self):
        db = getattr(self._local, "db", None)
        if db is None:
            db = self._local.db = connect(self.cfg)
        return db

    # ---------- utilitaires ----------
    def _resolve(self, item_id):
        """Client Xtream et identifiant du fournisseur pour un identifiant global."""
        try:
            return self.reg.resolve(item_id)
        except KeyError:
            self.reg.refresh(self.db)          # configuration rechargée entre-temps ?
            try:
                return self.reg.resolve(item_id)
            except KeyError:
                raise ApiError(404, "cet abonnement n'est plus dans la configuration") from None

    def _tz(self, src):
        row = self.db.execute("SELECT tz FROM provider WHERE src=?", (src,)).fetchone()
        return (row["tz"] if row else "") or ""

    @staticmethod
    def img(url, width):
        if not url:
            return ""
        # « photo affiche » : deux adresses séparées par une espace (guide du grabber) ; la seconde en secours
        url, _, alt = url.partition(" ")
        return f"/img?w={width}&u={urllib.parse.quote(url, safe='')}" + \
            (f"&f={urllib.parse.quote(alt, safe='')}" if alt else "")

    @staticmethod
    def logo(url, width=160):
        """Logo de chaîne : fond retiré, rogné et posé sur un carré transparent (voir images.py)."""
        if not url:
            return ""
        return f"/img?w={width}&m=logo&u={urllib.parse.quote(url, safe='')}"

    def _info(self, kind, item_id):
        """Fiche détaillée (série ou film), en cache ; une fiche périmée sert de secours."""
        row = self.db.execute("SELECT json, fetched FROM info_cache WHERE kind=? AND id=?",
                              (kind, item_id)).fetchone()
        if item_id >= medias.BASE:                      # médiathèque : la fiche ne périme pas
            if not row:
                raise ApiError(404, "fiche inconnue")
            return json.loads(row["json"])
        if row and now() - row["fetched"] < INFO_TTL:
            return json.loads(row["json"])
        try:
            xt, raw, src = self._resolve(item_id)
            # une fiche ouverte à la télécommande n'attend pas une minute : 15 s au plus
            if kind == "series":
                data = xt.api("get_series_info", series_id=raw, _timeout=15)
            else:
                data = xt.api("get_vod_info", vod_id=raw, _timeout=15)
        except XtreamError:
            if row:
                return json.loads(row["json"])
            raise ApiError(502, "le fournisseur ne répond pas")
        if not isinstance(data, dict):
            data = {}
        if kind == "series":
            # les épisodes reçoivent eux aussi un identifiant global, propre à cet abonnement
            for ep in self._episodes_flat(data):
                if ep.get("id") not in (None, ""):
                    ep["id"] = providers.gid(src, to_int(ep.get("id")))
        self._store_info(self.db, kind, item_id, data)
        return data

    def _store_info(self, db, kind, item_id, data):
        """Fiche détaillée en cache, et les serveurs de ses images ajoutés à ceux qu'on a le droit de relayer.
        Seulement un cache : si la base est occupée (synchronisation, guide), on s'en passe (remix 97)."""
        try:
            self._store_info_now(db, kind, item_id, data)
        except sqlite3.OperationalError as e:
            log.info("fiche %s %s pas mise en cache (%s)", kind, item_id, e)

    def _store_info_now(self, db, kind, item_id, data):
        with db:
            db.execute("INSERT OR REPLACE INTO info_cache VALUES (?,?,?,?)",
                            (kind, item_id, json.dumps(data), now()))
            hosts = set()
            for ep in self._episodes_flat(data) if kind == "series" else []:
                hosts.add(urllib.parse.urlsplit((ep.get("info") or {}).get("movie_image") or "").hostname)
            info = data.get("info") or {}
            for key in ("cover", "movie_image", "cover_big"):
                hosts.add(urllib.parse.urlsplit(info.get(key) or "").hostname)
            for b in info.get("backdrop_path") or []:
                hosts.add(urllib.parse.urlsplit(b or "").hostname)
            hosts.discard(None)
            hosts.discard("")
            merge_hosts(db, hosts)

    # ---------- fiches du fournisseur lues en arrière-plan (remix 71) ----------
    BG_GAP = 1.5            # secondes entre deux fiches demandées en arrière-plan à un même fournisseur
    BG_DAY = 1500           # fiches au plus par jour et par fournisseur pour le travail de fond
    BG_PAUSE = 15 * 60      # le fournisseur ne répond plus : le travail de fond le laisse tranquille 15 minutes

    def _bg_info(self, db, kind, item_id):
        """La fiche d'un titre demandée au fournisseur pour un travail de fond (numéro TMDB, année…), avec
        ménagement : une fiche toutes les 1,5 s au plus, 1 500 par jour, et 15 minutes de pause dès qu'il ne
        répond plus (sinon il finit par ne plus répondre à la TV non plus). None : pas demandée (pause, quota)."""
        if item_id >= medias.BASE:
            return None
        try:
            xt, raw, src = self.reg.resolve(item_id)
        except Exception:
            return None
        lock_ = self.__dict__.setdefault("_bg_lock", threading.Lock())
        st_all = self.__dict__.setdefault("_bg_state", {})
        with lock_:
            st = st_all.setdefault(src, {"next": 0.0, "pause": 0.0, "day": "", "n": 0})
            day = time.strftime("%Y-%m-%d")
            if st["day"] != day:
                st["day"], st["n"] = day, 0
            t = time.time()
            if t < st["pause"] or st["n"] >= self.BG_DAY:
                return None
            wait = st["next"] - t
            st["next"] = max(t, st["next"]) + self.BG_GAP
            st["n"] += 1
        if wait > 0:
            time.sleep(wait)
        try:
            data = xt.api("get_vod_info" if kind == "vod" else "get_series_info", _timeout=20,
                          **({"vod_id": raw} if kind == "vod" else {"series_id": raw}))
        except Exception as e:
            with lock_:
                st["pause"] = time.time() + self.BG_PAUSE
            log.info("fournisseur %s : pas de réponse (%s), travail de fond en pause 15 min", src, e)
            return None
        if not isinstance(data, dict):
            return {}
        if kind == "vod":
            try:
                self._store_info(db, kind, item_id, data)       # la fiche servira aussi à l'ouverture du film
            except Exception:
                pass
        return data.get("info") or {} if isinstance(data.get("info"), dict) else {}

    def _prefetch_info(self, kind, ids):
        """Fiches demandées au fournisseur en arrière-plan (l'accueil n'attend pas) : au passage suivant,
        leur vrai fond est connu."""
        todo = [i for i in ids if i and i < medias.BASE and i not in self._prefetching]
        if not todo:
            return
        self._prefetching.update(todo)

        def run():
            db = connect(self.cfg)
            try:
                for item_id in todo:
                    if db.execute("SELECT 1 FROM info_cache WHERE kind=? AND id=?", (kind, item_id)).fetchone():
                        continue
                    self._bg_info(db, kind, item_id)
            finally:
                db.close()
                self._prefetching.difference_update(todo)

        threading.Thread(target=run, name="fiches", daemon=True).start()

    @staticmethod
    def _episodes_flat(data):
        eps = data.get("episodes") or {}
        if isinstance(eps, dict):
            for lst in eps.values():
                yield from lst or []
        else:
            yield from eps

    def _seasons(self, data):
        by_season = {}
        for ep in self._episodes_flat(data):
            by_season.setdefault(to_int(ep.get("season"), 1), []).append(ep)
        seasons = []
        for n in sorted(by_season):
            eps = sorted(by_season[n], key=lambda e: to_int(e.get("episode_num")))
            seasons.append((n, eps))
        return seasons

    def _progress_map(self, kind, ids):
        if not ids:
            return {}
        q = f"SELECT * FROM progress WHERE kind=? AND id IN ({','.join('?' * len(ids))})"
        return {r["id"]: r for r in self.db.execute(q, (kind, *ids))}

    @staticmethod
    def _prog(row):
        if not row:
            return None
        dur = row["duration"] or 0
        pct = min(100, round(100 * row["position"] / dur)) if dur else 0
        return {"position": row["position"], "duration": dur, "pct": 100 if row["done"] else pct,
                "remaining": max(0, round(dur - row["position"])) if dur else None, "done": bool(row["done"])}

    def _watch_flags(self, kind, ids):
        if not ids:
            return {}
        q = f"SELECT id, fav FROM watchlist WHERE kind=? AND id IN ({','.join('?' * len(ids))})"
        return {r["id"]: bool(r["fav"]) for r in self.db.execute(q, (kind, *ids))}

    def _now_next(self, epg_ids):
        t = now()
        ids = sorted({i for i in epg_ids if i})
        res = {}
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            q = (f"SELECT channel, start, stop, title, descr, icon, categ FROM epg "
                 f"WHERE channel IN ({','.join('?' * len(chunk))})"
                 " AND stop > ? AND start < ? ORDER BY channel, start")
            for r in self.db.execute(q, (*chunk, t, t + 12 * 3600)):
                lst = res.setdefault(r["channel"], [])
                if len(lst) < 2:
                    lst.append({"start": r["start"], "stop": r["stop"], "title": r["title"], "desc": r["descr"],
                                "image": self.img(r["icon"], 480), "categ": r["categ"] or ""})
        return res

    def _channels(self, rows):
        rows = list(rows)
        epg = self._now_next([(r["epg_key"] or r["epg_id"]) for r in rows])
        favs = {r["id"] for r in self.db.execute("SELECT id FROM fav_channels")}
        bk = {r["chan"]: r["n"] for r in self.db.execute("SELECT chan, COUNT(*) n FROM chan_backup GROUP BY chan")}
        out = []
        for r in rows:
            progs = epg.get(r["epg_key"] or r["epg_id"], [])
            num = r["bq_num"] if "bq_num" in r.keys() else r["num"]
            out.append({"id": r["id"], "num": num, "name": r["name"], "src": r["src"],
                        "num_own": num != r["num"],
                        "logo": self.logo(r["logo"] or r["alt_logo"]),
                        "cat": r["cat"], "fav": r["id"] in favs, "archive": bool(r["archive"]),
                        "archive_days": r["archive_days"] or 0, "orig_name": r["orig_name"], "orig_num": r["orig_num"],
                        "quality": _quality(r["orig_name"]), "backups": bk.get(r["id"], 0),
                        "now": progs[0] if progs else None, "next": progs[1] if len(progs) > 1 else None})
        return out

    def _hero_backdrop(self, kind, row, tmdb=False):
        """Le fond de l'accueil : un fond corrigé à la main, sinon (tmdb=True, carrousel) le fond TMDB en
        haute définition, sinon un fond déjà connu (fiche du fournisseur en cache), sinon la jaquette en grand.
        Jamais d'attente ici : TMDB et le fournisseur sont interrogés en arrière-plan, l'accueil reste rapide."""
        o = self.db.execute("SELECT backdrop FROM item_override WHERE kind=? AND id=?", (kind, row["id"])).fetchone()
        if o and o["backdrop"]:
            return self.img(o["backdrop"], 1920)
        if tmdb:
            b = self._tmdb_back(kind, row)
            if b:
                return self.img(b, 1920)
        if row["backdrop"]:
            return self.img(row["backdrop"], 1920)
        c = self.db.execute("SELECT json FROM info_cache WHERE kind=? AND id=?", (kind, row["id"])).fetchone()
        if c:
            try:
                info = json.loads(c["json"]).get("info") or {}
                b = info.get("backdrop_path")
                b = b[0] if isinstance(b, list) and b else (b if isinstance(b, str) else None)
                if b:
                    return self.img(b, 1920)
            except (ValueError, AttributeError):
                pass
        elif kind == "vod":
            self._prefetch_info(kind, [row["id"]])
        return self.img(row["poster"], 780)

    def _tmdb_back(self, kind, row):
        """Fond TMDB déjà trouvé pour ce titre ; sinon None et la recherche part en arrière-plan.
        Un titre sans fond sur TMDB est redemandé au bout de 30 jours, une erreur au bout d'un jour."""
        r = self.db.execute("SELECT url, ts FROM tmdb_back WHERE kind=? AND id=?", (kind, row["id"])).fetchone()
        if r and (r["url"] or now() - r["ts"] < 30 * 86400):
            return r["url"] or None
        self._fetch_backs([(kind, row["id"], row["name"])])
        return None

    # ---------- résumé en français (remix 60) ----------
    def _plot_fresh(self, db, kind, item_id):
        r = db.execute("SELECT plot, ts, tmdb, genre FROM tmdb_plot WHERE kind=? AND id=?", (kind, item_id)).fetchone()
        # une fiche lue avant le remix 70 n'a pas ses genres : elle est relue une fois
        if r and r["tmdb"] and r["genre"] is None:
            return False
        return bool(r and (now() - r["ts"] < (30 if r["plot"] else 7) * 86400))

    def _hero_genre(self, kind, row):
        """Le genre du bandeau et de l'économiseur : celui du fournisseur (séries), sinon celui de sa fiche,
        sinon ceux de TMDB."""
        if "genre" in row.keys() and row["genre"]:
            return row["genre"]
        c = self.db.execute("SELECT json FROM info_cache WHERE kind=? AND id=?", (kind, row["id"])).fetchone()
        if c:
            try:
                g = (json.loads(c["json"]).get("info") or {}).get("genre")
                if g:
                    return str(g)
            except (ValueError, AttributeError):
                pass
        r = self.db.execute("SELECT genre FROM tmdb_plot WHERE kind=? AND id=?", (kind, row["id"])).fetchone()
        return (r["genre"] or "") if r else ""

    def _store_plot(self, db, tm, kind, item_id, tid):
        """Lit sur TMDB le résumé et les genres dans la langue de l'interface (le résumé en anglais s'il n'existe
        pas dans cette langue), et les garde en base."""
        k = "movie" if kind == "vod" else "tv"
        lang = (tm.lang or "fr")[:2]
        plot, plang, genre, ts = "", "", "", now()
        try:
            d = tm._get("/%s/%d" % (k, tid))
            plot, plang = (d.get("overview") or "").strip(), lang
            genre = ", ".join(g.get("name") for g in (d.get("genres") or [])[:3] if g.get("name"))
            if not plot and lang != "en":
                plot, plang = tm.overview(k, tid, "en-US"), "en"
        except Exception as e:                      # TMDB injoignable : on réessaiera demain
            log.info("résumé TMDB %s %s : %s", kind, item_id, e)
            plot, plang, genre, ts = "", "", None, now() - 6 * 86400
        with db:
            db.execute("INSERT OR REPLACE INTO tmdb_plot(kind, id, tmdb, plot, lang, ts, genre) VALUES (?,?,?,?,?,?,?)",
                       (kind, item_id, tid, plot, plang, ts, genre))
        return plot, plang

    def _tmdb_match(self, kind, item_id, name, tid=0):
        """L'identifiant TMDB d'un titre : celui du fournisseur, sinon celui déjà trouvé, sinon une recherche
        (le bon titre, pas le premier résultat)."""
        if tid:
            return tid
        for t in ("tmdb_back", "tmdb_plot"):
            r = self.db.execute(f"SELECT tmdb FROM {t} WHERE kind=? AND id=? AND tmdb > 0", (kind, item_id)).fetchone()
            if r:
                return r["tmdb"]
        if item_id < medias.BASE:
            # la fiche du fournisseur déjà en cache seulement (la redemander doublerait l'attente s'il ne répond pas)
            tid = fusion.known_tmdb(self.db, kind, [item_id]).get(item_id, 0)
            if tid:
                return tid
        tm = medias.Tmdb(self.cfg)
        title, year = library.clean_title(name or "")
        if not tm.ready() or not title:
            return 0
        try:
            res = tm.search_movie(title, year) if kind == "vod" else tm.search_tv(title, year)
        except Exception as e:
            log.info("recherche TMDB %s : %s", name, e)
            return 0
        found = medias.best_match(res, title, year, recent=True)
        return to_int(found.get("id")) if found else 0

    def _tmdb_plot(self, kind, item_id, name, tid=0, wait=False):
        """(résumé, langue) TMDB du titre ; wait=False : seulement ce qui est déjà en base."""
        r = self.db.execute("SELECT plot, lang, ts FROM tmdb_plot WHERE kind=? AND id=?", (kind, item_id)).fetchone()
        if r and self._plot_fresh(self.db, kind, item_id):
            return r["plot"] or "", r["lang"] or ""
        if not wait:
            return (r["plot"] or "", r["lang"] or "") if r else ("", "")
        tm = medias.Tmdb(self.cfg)
        if not tm.ready() or item_id >= medias.BASE:
            return "", ""
        tid = self._tmdb_match(kind, item_id, name, tid)
        if not tid:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO tmdb_plot(kind, id, tmdb, plot, lang, ts) VALUES (?,?,0,'','',?)",
                                (kind, item_id, now()))
            return "", ""
        return self._store_plot(self.db, tm, kind, item_id, tid)

    def _best_plot(self, kind, item_id, name, provider, tid=0, wait=False):
        """Le résumé affiché : celui corrigé à la main ; sinon celui du fournisseur s'il est dans la langue de
        l'interface ; sinon celui de TMDB dans cette langue ; sinon le plus complet des deux (souvent l'anglais).
        Renvoie (résumé, corrigé à la main)."""
        o = custom.item_override(self.db, kind, item_id).get("plot")
        if o:
            return o, True
        provider = (provider or "").strip()
        lang = (medias.Tmdb(self.cfg).lang or "fr")[:2]
        if provider and medias.looks_lang(provider, lang):
            return provider, False
        if item_id >= medias.BASE:
            return provider, False
        plot, plang = self._tmdb_plot(kind, item_id, name, tid, wait)
        if plot and plang == lang:
            return plot, False
        return provider or plot, False

    def _fetch_backs(self, todo):
        todo = [t for t in todo if (t[0], t[1]) not in self._back_fetching]
        if not todo or not medias.Tmdb(self.cfg).ready():
            return
        self._back_fetching.update((t[0], t[1]) for t in todo)

        def tmdb_id(db, kind, item_id):
            c = db.execute("SELECT json FROM info_cache WHERE kind=? AND id=?", (kind, item_id)).fetchone()
            try:
                info = json.loads(c["json"]).get("info") or {} if c else {}
            except (ValueError, AttributeError):
                info = {}
            return to_int(info.get("tmdb_id") or info.get("tmdb"))

        def provider_info(kind, item_id):
            """La fiche du fournisseur, lue sans attendre l'ouverture du titre : elle donne souvent le numéro TMDB
            (le bon « Alice », pas la série de 1976 du même nom) et l'année."""
            return self._bg_info(db_ref[0], kind, item_id) or {}

        db_ref = [None]

        def run():
            db = connect(self.cfg)
            db_ref[0] = db
            tm = medias.Tmdb(self.cfg)
            lang = (tm.lang or "fr")[:2]
            try:
                for kind, item_id, name in todo:
                    k = "movie" if kind == "vod" else "tv"
                    url, tid, ts = "", 0, now()
                    try:
                        tid = tmdb_id(db, kind, item_id)
                        found = None
                        pinfo = {}
                        if not tid and item_id < medias.BASE:
                            pinfo = provider_info(kind, item_id)
                            tid = to_int(pinfo.get("tmdb_id") or pinfo.get("tmdb"))
                        if not tid:
                            title, year = library.clean_title(name)
                            year = year or to_int((pinfo.get("releaseDate") or pinfo.get("releasedate")
                                                   or pinfo.get("release_date") or "")[:4]) or None
                            res = (tm.search_movie(title, year) if k == "movie" else tm.search_tv(title, year)) if title else []
                            found = medias.best_match(res, title, year, recent=True)
                            tid = to_int(found.get("id")) if found else 0
                        if tid:
                            # un fond sans texte d'abord, puis la langue de l'interface, puis l'anglais ;
                            # à égalité, les grandes images (au moins 1920 px) et les mieux notées
                            order = {None: 0, lang: 1, "en": 2}
                            imgs = sorted((tm.images(k, tid).get("backdrops") or []),
                                          key=lambda i: (order.get(i.get("iso_639_1"), 3), (i.get("width") or 0) < 1920,
                                                         -(i.get("vote_average") or 0)))
                            path = imgs[0].get("file_path") if imgs else (found or {}).get("backdrop_path")
                            url = tm.poster(path)
                    except Exception as e:                  # TMDB injoignable : on réessaiera demain
                        log.info("fond TMDB %s %s : %s", kind, item_id, e)
                        url, ts = "", now() - 29 * 86400
                    with db:
                        db.execute("INSERT OR REPLACE INTO tmdb_back(kind, id, tmdb, url, ts) VALUES (?,?,?,?,?)",
                                   (kind, item_id, tid, url, ts))
                    if not self._plot_fresh(db, kind, item_id):
                        if tid:
                            self._store_plot(db, tm, kind, item_id, tid)
                        elif ts > now() - 3600:      # titre introuvable sur TMDB (pas une panne de TMDB)
                            with db:
                                db.execute("INSERT OR REPLACE INTO tmdb_plot(kind, id, tmdb, plot, lang, ts) "
                                           "VALUES (?,?,0,'','',?)", (kind, item_id, now()))
            finally:
                db.close()
                self._back_fetching.difference_update((t[0], t[1]) for t in todo)

        threading.Thread(target=run, name="fonds-tmdb", daemon=True).start()

    # ---------- langue des nouveautés de l'accueil (remix 70) ----------
    HOME_LANGS = ("fr", "all")

    def _home_lang(self):
        r = self.db.execute("SELECT v FROM meta WHERE k='home_lang'").fetchone()
        return r["v"] if r and r["v"] in self.HOME_LANGS else "fr"

    def _home_ok(self, r):
        """Nouveautés de l'accueil (bandeau, rangées, économiseur) : en version française seulement, sans les
        VOST, sauf si « toutes les versions » est choisi. (Plus tard : d'autres langues ou pays.)"""
        if getattr(self, "_hl_cache", None) is None or self._hl_cache[1] < now() - 30:
            self._hl_cache = (self._home_lang(), now())
        return self._hl_cache[0] == "all" or not fusion.is_vost(r)

    def _home_bq(self):
        """Bouquets surveillés pour l'accueil, choisis dans Réglages (remix 88) : {"vod": [ids], "series": [ids]} ;
        une liste vide (ou absente) : le choix automatique, vos bouquets dont le nom contient « Nouveautés »."""
        r = self.db.execute("SELECT v FROM meta WHERE k='home_bq'").fetchone()
        try:
            d = json.loads(r["v"]) if r else {}
        except ValueError:
            d = {}
        return {k: [to_int(i) for i in (d.get(k) or []) if to_int(i)] for k in ("vod", "series")}

    def home_prefs(self, q):
        chosen = self._home_bq()
        choices = {}
        for kind in ("vod", "series"):
            choices[kind] = [{"id": r["id"], "name": r["name"], "count": r["n"], "vost": r["lang"] == "vost",
                              "auto": bool(self._NEW_CAT.search(r["name"] or "")) and r["lang"] != "vost"}
                             for r in self.db.execute(
                                 "SELECT b.id, b.name, COALESCE(r.lang, 'all') AS lang, "
                                 "(SELECT COUNT(*) FROM bouquet_items i WHERE i.bouquet = b.id) AS n "
                                 "FROM bouquets b LEFT JOIN bouquet_rule r ON r.bouquet = b.id WHERE b.kind=? "
                                 "ORDER BY b.pos, b.name", (kind,))]
        ls = self.db.execute("SELECT v FROM meta WHERE k='live_start'").fetchone()
        return {"lang": self._home_lang(), "bouquets": chosen, "choices": choices,
                # remix 116 : bouquet ouvert d'office dans le Direct, pour tous les appareils
                "live_start": (ls["v"] if ls else "") or "cats"}

    def home_prefs_set(self, q, body):
        if "lang" in body:
            lang = body.get("lang")
            if lang not in self.HOME_LANGS:
                raise ApiError(400, "langue inconnue")
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('home_lang', ?)", (lang,))
            self._hl_cache = None
        if "live_start" in body:
            v = str(body.get("live_start") or "cats").strip()[:64] or "cats"
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('live_start', ?)", (v,))
        if isinstance(body.get("bouquets"), dict):
            cur = self._home_bq()
            for kind in ("vod", "series"):
                if kind in body["bouquets"]:
                    ids = [to_int(i) for i in body["bouquets"][kind] or []]
                    ok = {r["id"] for r in self.db.execute("SELECT id FROM bouquets WHERE kind=?", (kind,))}
                    cur[kind] = [i for i in ids if i in ok]
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('home_bq', ?)", (json.dumps(cur),))
        return self.home_prefs(q)

    def _newest(self, kind, n, fill=True):
        """Les titres les plus récemment ajoutés, pris d'abord dans votre bouquet « Nouveautés » (sauf un bouquet
        « VOST seulement »), puis dans les catégories « Nouveautés » des fournisseurs. fill : compléter avec le
        reste du catalogue s'il en manque (le carrousel) ; sinon (les rangées de l'accueil), seulement le
        bouquet ou les catégories « Nouveautés » quand il y en a. Un même titre chez deux fournisseurs : une fois."""
        table, col = ("vod", "added") if kind == "vod" else ("series", "updated")
        cats = [r["id"] for r in self.db.execute(
            "SELECT id, name FROM categories WHERE kind=? AND src>0 AND hidden=0", (kind,)) if self._NEW_CAT.search(r["name"] or "")]
        base = f"{visible(table)} AND id < ? AND {col} > 0"
        mine = [i for i in self._home_bq()[kind]
                if self.db.execute("SELECT 1 FROM bouquets WHERE id=? AND kind=?", (i, kind)).fetchone()]
        if mine:                            # vos bouquets choisis dans Réglages › Serveur › Accueil
            cats = []
        else:                               # automatique : ceux dont le nom contient « Nouveautés »
            mine = [r["id"] for r in self.db.execute(
                "SELECT b.id, b.name FROM bouquets b LEFT JOIN bouquet_rule r ON r.bouquet = b.id "
                "WHERE b.kind=? AND COALESCE(r.lang, 'all') != 'vost'", (kind,))
                    if self._NEW_CAT.search(r["name"] or "")]
        own = (f"id < ? AND {col} > 0 AND {lock.sql(kind, 'cat')} AND id IN (SELECT chan FROM bouquet_items "
               f"WHERE bouquet IN ({','.join('?' * len(mine))}))") if mine else None
        steps = []
        if own:
            steps.append((own, [medias.BASE] + mine))
        if cats and (fill or not own):
            steps.append((base + f" AND cat IN ({','.join('?' * len(cats))})", [medias.BASE] + cats))
        if fill or not steps:
            steps.append((base, [medias.BASE]))
        rows, seen = [], set()
        for where, args in steps:
            if len(rows) >= n:
                break
            for r in self.db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY {col} DESC LIMIT ?", args + [n * 8]):
                k = title_key(r["name"])
                if k in seen or not self._home_ok(r):
                    continue
                seen.add(k); rows.append(r)
                if len(rows) >= n:
                    break
        return rows

    NEW_ROW = 10

    def _recent_movies(self):
        # les 10 derniers films de votre bouquet « Nouveautés » (remix 84) ; la médiathèque a sa propre entrée
        rows = self._newest("vod", self.NEW_ROW, fill=False)
        items = self._vod_items(rows)
        for it, r in zip(items[:4], rows[:4]):          # les quatre premiers passent en grand à l'accueil
            it["backdrop"] = self._hero_backdrop("vod", r, tmdb=True)
        return items

    _NEW_CAT = re.compile(r"nouveaut|new release|recently added|derniers? ajouts?|latest", re.I)

    def _hero_plot(self, kind, row):
        """Le résumé du bandeau : corrigé à la main, sinon en français (fournisseur ou TMDB), sinon ce qu'on a.
        Jamais d'attente : le résumé TMDB est lu en arrière-plan avec le fond."""
        prov = row["plot"] if "plot" in row.keys() else ""
        if not prov:
            c = self.db.execute("SELECT json FROM info_cache WHERE kind=? AND id=?", (kind, row["id"])).fetchone()
            if c:
                try:
                    info = json.loads(c["json"]).get("info") or {}
                    prov = (info.get("plot") or info.get("description") or "").strip()
                except (ValueError, AttributeError):
                    pass
        plot, _ = self._best_plot(kind, row["id"], row["name"], prov)
        if row["id"] < medias.BASE and not self._plot_fresh(self.db, kind, row["id"]) \
                and not custom.item_override(self.db, kind, row["id"]).get("plot"):
            # le fond et le résumé TMDB sont cherchés ensemble ; le fond déjà connu doit être redemandé
            with self.db:
                self.db.execute("DELETE FROM tmdb_back WHERE kind=? AND id=? AND url=''", (kind, row["id"]))
            self._fetch_backs([(kind, row["id"], row["name"])])
        return plot

    HERO_MAX = 6

    def _hero(self, n=None):
        """Le carrousel (accueil TV et web, économiseur) : 6 films et 6 séries, les plus récemment ajoutés par le
        fournisseur (ceux du jour de sa dernière mise à jour d'abord, puis les ajouts précédents pour compléter).
        Pris d'abord dans son bouquet « Nouveautés » s'il existe. Un même titre chez deux fournisseurs : une fois.
        Films et séries alternés."""
        n = n or self.HERO_MAX

        movies, shows = self._newest("vod", n), self._newest("series", n)
        out = []
        for i in range(max(len(movies), len(shows))):
            for kind, rows, col in (("movie", movies, "added"), ("series", shows, "updated")):
                if i < len(rows):
                    r = rows[i]
                    back = self._hero_backdrop("vod" if kind == "movie" else "series", r, tmdb=True)
                    out.append({"kind": kind, "id": r["id"], "name": r["name"], "poster": self.img(r["poster"], 240),
                                "backdrop": back,
                                # pas de vrai fond : la TV met la jaquette en avant au lieu de l'étirer
                                "poster_only": back == self.img(r["poster"], 780),
                                "poster_big": self.img(r["poster"], 780),
                                "plot": self._hero_plot("vod" if kind == "movie" else "series", r),
                                "rating": r["rating"] or 0, "year": year_of(r["name"]) or None,
                                "genre": self._hero_genre("vod" if kind == "movie" else "series", r),
                                "added": r[col] or 0, "local": False})
        return out

    def _vod_items(self, rows):
        rows = list(rows)
        ids = [r["id"] for r in rows]
        prog, wl = self._progress_map("movie", ids), self._watch_flags("movie", ids)
        return [{"kind": "movie", "id": r["id"], "name": r["name"], "poster": self.img(r["poster"], 240),
                 "src": 0 if r["id"] >= medias.BASE else r["src"],
                 "vtags": self._vtags(r),
                 "rating": r["rating"], "added": r["added"], "progress": self._prog(prog.get(r["id"])),
                 "watchlist": r["id"] in wl, "fav": wl.get(r["id"], False)} for r in rows]

    def _series_items(self, rows):
        rows = list(rows)
        wl = self._watch_flags("series", [r["id"] for r in rows])
        return [{"kind": "series", "id": r["id"], "name": r["name"], "poster": self.img(r["poster"], 240),
                 "src": 0 if r["id"] >= medias.BASE else r["src"], "vtags": self._vtags(r), "genre": r["genre"], "rating": r["rating"], "watchlist": r["id"] in wl,
                 "fav": wl.get(r["id"], False)} for r in rows]

    @staticmethod
    def _vtags(r):
        """La version (VF, MULTI, VOST, 4K), quand l'affiche affichée n'est plus celle du fournisseur et son
        bandeau : lue dans le nom d'origine."""
        if r["id"] >= medias.BASE or not r["poster"] or r["poster"] == r["orig_poster"]:
            return []
        return posters.vtags(r["orig_name"], r["name"])

    def _series_resume(self, series_id):
        """Épisode à reprendre : le dernier commencé, ou le suivant s'il est fini."""
        last = self.db.execute("SELECT * FROM progress WHERE kind='episode' AND series_id=? ORDER BY updated DESC "
                               "LIMIT 1", (series_id,)).fetchone()
        if not last:
            return None
        if not last["done"]:
            return {"episode_id": last["id"], "season": last["season"], "episode": last["episode"],
                    "title": library.episode_title(last["title"]), "progress": self._prog(last), "next": False, "updated": last["updated"]}
        try:
            data = self._info("series", series_id)
        except ApiError:
            return None
        flat = [(n, ep) for n, eps in self._seasons(data) for ep in eps]
        for i, (n, ep) in enumerate(flat):
            if to_int(ep.get("id")) == last["id"] and i + 1 < len(flat):
                n2, nxt = flat[i + 1]
                return {"episode_id": to_int(nxt.get("id")), "season": n2, "episode": to_int(nxt.get("episode_num")),
                        "title": library.episode_title(nxt.get("title")), "progress": None, "next": True, "updated": last["updated"]}
        return None

    # ---------- points d'API ----------
    def status(self, q):
        meta = {r["k"]: r["v"] for r in self.db.execute("SELECT k, v FROM meta WHERE k LIKE '%sync'")}
        count = lambda t: self.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
        return {"now": now(), "catalog_sync": to_int(meta.get("catalog_sync")) or None,
                "epg_sync": to_int(meta.get("epg_sync")) or None,
                "syncing": bool(self._sync_thread and self._sync_thread.is_alive()),
                "counts": {"live": count("live"), "vod": count("vod"), "series": count("series"),
                           "epg": count("epg")},
                "version": __version__,
                "setup": not self.cfg["xtream"],          # aucun abonnement : l'assistant de la page web prend la main
                "providers": self.providers_brief()}

    def providers_brief(self):
        """Ce que l'appli TV a besoin de savoir des abonnements : nom, lettre, couleur."""
        return [{"src": p["src"], "name": p["name"], "letter": p["letter"], "color": p["color"]}
                for p in providers.listing(self.db, self.cfg)]

    def providers_list(self, q):
        return {"providers": providers.listing(self.db, self.cfg), "now": now()}

    def provider_set(self, q, body):
        src = to_int(body.get("src"))
        if not self.db.execute("SELECT 1 FROM provider WHERE src=?", (src,)).fetchone():
            raise ApiError(404, "abonnement inconnu")
        providers.customize(self.db, src, body.get("letter"), body.get("color"))
        self.reg.refresh(self.db)
        return self.providers_list(q)

    def start_sync(self, q, body):
        if not (self._sync_thread and self._sync_thread.is_alive()):
            only = to_int((body or {}).get("src")) or None
            self._sync_thread = threading.Thread(target=self._sync, args=(only,), daemon=True)
            self._sync_thread.start()
        return {"syncing": True}

    def _fusion_tmdb(self, delay=0):
        """Bouquets fusionnés : lit en arrière-plan, dans la fiche du fournisseur, le numéro TMDB des titres qui
        n'en ont pas encore. Deux titres au même numéro sont un doublon même si leurs noms diffèrent
        (« Douce Nuit (MULTI) » et « Wśród nocnej ciszy / Douce Nuit »). Une fiche toutes les 0,4 s ; le bouquet
        est refait à la fin si des numéros ont été trouvés."""
        if getattr(self, "_ftm_busy", False):
            return
        self._ftm_busy = True

        def run():
            db = None
            try:
                if delay:
                    time.sleep(delay)
                db = connect(self.cfg)
                if delay:                       # démarrage (et mise à jour) : les bouquets sont refaits tout de suite
                    fusion.rebuild_all(db, log)
                todo, found = fusion.needs_tmdb(db), 0
                for kind, item_id in todo:
                    info = self._bg_info(db, kind, item_id)
                    if info is None:
                        continue                # pause ou quota : ce titre sera repris plus tard
                    tid = to_int(info.get("tmdb_id") or info.get("tmdb"))
                    with db:
                        db.execute("INSERT OR REPLACE INTO item_tmdb(kind, id, tmdb, ts) VALUES (?,?,?,?)",
                                   (kind, item_id, tid, now()))
                    found += 1 if tid else 0
                if found:
                    fusion.rebuild_all(db, log)
                    log.info("bouquets fusionnés : %d numéros TMDB lus sur %d fiches", found, len(todo))
            except Exception as e:
                log.info("numéros TMDB des bouquets fusionnés : %s", e)
            finally:
                if db:
                    db.close()
                self._ftm_busy = False

        threading.Thread(target=run, name="fusion-tmdb", daemon=True).start()

    def _poster_worker(self, delay=0):
        """Affiches TMDB en arrière-plan : bouquets personnels et nouveautés d'abord, puis tout le catalogue,
        une seule fois par titre (TMDB limite à quelques demandes par seconde)."""
        if getattr(self, "_post_busy", False):
            return
        self._post_busy = True

        def run():
            db = None
            try:
                if delay:
                    time.sleep(delay)
                db = connect(self.cfg)
                tm = medias.Tmdb(self.cfg)
                if not tm.ready():
                    return
                recent = now() - 60 * 86400
                n = errors = 0
                self._post_err = ""
                # passages successifs : ce qui arrive pendant un passage (bouquet créé, catégorie réaffichée,
                # synchro) est pris au passage suivant, sans attendre ; chaque titre n'est tenté qu'une fois
                attempted = set()

                def pending():
                    while posters.enabled(db):
                        batch = [x for x in posters.queue(db, medias.BASE) if (x[0], x[1]) not in attempted]
                        if not batch:
                            return
                        for x in batch:
                            attempted.add((x[0], x[1]))
                            yield x
                for kind, item_id, mine in pending():
                    if not posters.enabled(db):
                        break
                    try:
                        n += self._poster_one(db, tm, kind, item_id, mine, recent)
                        errors = 0
                        if n and n % 1000 == 0:
                            log.info("affiches TMDB : %d titres traités", n)
                    except medias.TmdbError as e:
                        self._post_err = str(e)
                        if "401" in str(e):
                            log.info("affiches TMDB : clé refusée")
                            return                      # clé refusée : inutile d'insister
                        errors += 1
                        time.sleep(min(60, 5 * errors))   # TMDB débordé ou réseau coupé : on ralentit
                    except Exception as e:              # un titre en erreur (base occupée…) n'arrête pas le reste
                        import traceback
                        tb = traceback.extract_tb(e.__traceback__)
                        where = ("%s:%s" % (os.path.basename(tb[-1].filename), tb[-1].lineno)) if tb else ""
                        self._post_err = "%s (titre %s, %s)" % (e, item_id, where)
                        if errors < 3:                  # le détail complet dans le journal, sans l'inonder
                            log.exception("affiche TMDB %s", item_id)
                        errors += 1
                        time.sleep(min(60, 2 * errors))
                if n:
                    log.info("affiches TMDB : %d titres traités", n)
            except Exception as e:
                self._post_err = str(e)
                log.info("affiches TMDB : %s", e)
            finally:
                if db:
                    db.close()
                self._post_busy = False

        threading.Thread(target=run, name="affiches-tmdb", daemon=True).start()

    def _poster_one(self, db, tm, kind, item_id, mine, recent):
        """Cherche l'affiche TMDB d'un titre ; renvoie 1 si le titre a été traité."""
        col = "added" if kind == "vod" else "updated"
        r = db.execute(f"SELECT id, name, orig_name, year, {col} AS d FROM {kind} WHERE id=?", (item_id,)).fetchone()
        if not r:
            return 0
        k = "movie" if kind == "vod" else "tv"
        tid = fusion.known_tmdb(db, kind, [item_id]).get(item_id, 0)
        if not tid and mine:
            # titre d'un de vos bouquets : la fiche du fournisseur donne le numéro TMDB (avec ménagement)
            info = self._bg_info(db, kind, item_id)
            if info is None and not (library.clean_title(r["orig_name"] or r["name"])[1] or r["year"]):
                return 0                        # pause ou quota, et pas d'année : repris au prochain passage
            if info is not None:
                tid = to_int(info.get("tmdb_id") or info.get("tmdb"))
                with db:
                    db.execute("INSERT OR REPLACE INTO item_tmdb(kind, id, tmdb, ts) VALUES (?,?,?,?)",
                               (kind, item_id, tid, now()))
        if not tid:
            # sans numéro : recherche stricte, seulement avec l'année (sinon on ne devine pas)
            title, year = library.clean_title(r["orig_name"] or r["name"])
            year = to_int(year) or to_int(str(r["year"] or "")[:4]) or year_of(r["orig_name"] or "") or None
            if title and year:
                res = tm.search_movie(title, year) if k == "movie" else tm.search_tv(title, year)
                found = medias.best_match(res, title, year)
                ry = to_int(((found or {}).get("release_date") or (found or {}).get("first_air_date") or "")[:4])
                tid = to_int(found.get("id")) if found and abs(ry - year) <= 1 else 0
                if not tid:
                    # remix 131 : TMDB filtre sur l'année exacte ; une sortie datée de l'année d'avant chez TMDB
                    # (festival, autre pays) n'apparaît alors pas. Même recherche sans année, même exigence.
                    res = tm.search_movie(title) if k == "movie" else tm.search_tv(title)
                    found = medias.best_match(res, title, year)
                    ry = to_int(((found or {}).get("release_date") or (found or {}).get("first_air_date") or "")[:4])
                    tid = to_int(found.get("id")) if found and ry and abs(ry - year) <= 1 else 0
            elif title and len(title) >= 3:
                # sans année : seulement si TMDB n'a qu'un seul titre de ce nom exact (sinon on ne devine pas)
                res = tm.search_movie(title) if k == "movie" else tm.search_tv(title)
                same = [x for x in res if progs._same(x.get("title") or x.get("name"), title)
                        or progs._same(x.get("original_title") or x.get("original_name"), title)]
                tid = to_int(same[0].get("id")) if len(same) == 1 else 0
        url = ""
        if tid:
            try:
                d = tm._get("/%s/%d" % (k, tid))
            except medias.TmdbError as e:
                if "404" not in str(e):
                    raise
                # numéro TMDB du fournisseur inexistant (ou celui d'un film donné pour une série) : pas d'affiche,
                # ce n'est pas une panne ; le titre garde l'affiche du fournisseur
                d = {}
            if d.get("poster_path"):
                url = posters.size_url(tm.img, d["poster_path"])
        posters.store(db, kind, item_id, tid, url)
        return 1

    def posters_state(self, q):
        return dict(posters.counts(self.db, medias.BASE), enabled=posters.enabled(self.db),
                    running=bool(getattr(self, "_post_busy", False)), tmdb=medias.Tmdb(self.cfg).ready(),
                    error=getattr(self, "_post_err", ""))

    def posters_set(self, q, body):
        posters.set_enabled(self.db, bool(body.get("enabled")))
        custom.apply(self.db)                       # affiches TMDB ou affiches du fournisseur, partout
        if posters.enabled(self.db):
            self._poster_worker()
        return self.posters_state(q)

    def _sync(self, only=None):
        try:
            sync.run(self.cfg, only)
        finally:
            self._fusion_tmdb()
            self._poster_worker(delay=30)
            self.reg.refresh(connect(self.cfg))
            try:                     # les nouveautés du carrousel : leurs fonds TMDB sont cherchés tout de suite
                self._hero(); self._recent_movies()
            except Exception as e:
                log.info("fonds de l'accueil : %s", e)

    def categories(self, q):
        kind = q.get("kind", "live")
        if kind not in ("live", "vod", "series"):
            raise ApiError(400, "kind doit valoir live, vod ou series")
        everything = q.get("all") == "1"
        src = to_int(q.get("src"))
        own = bouquets.listing(self.db, kind)
        rows = self.db.execute(
            f"SELECT c.id, c.name, c.orig_name, c.hidden, c.src, COUNT(t.id) AS n FROM categories c "
            f"JOIN {kind} t ON t.cat = c.id WHERE c.kind = ? {'' if everything else 'AND c.hidden = 0'} "
            f"{'AND c.src = ?' if src else ''} GROUP BY c.id ORDER BY c.src = 0 DESC, c.src, c.pos",
            (kind, src) if src else (kind,))
        manual = {r["id"] for r in self.db.execute("SELECT id FROM cat_override WHERE kind=?", (kind,))}
        locked = lock.refs(self.db, kind)
        for b in own:
            b["locked"] = lock.bouquet_ref(b["bouquet"]) in locked
        return own + [{"id": r["id"], "name": r["name"], "orig_name": r["orig_name"] or r["name"], "count": r["n"],
                       "hidden": bool(r["hidden"]), "manual": r["id"] in manual, "own": False, "src": r["src"],
                       "locked": str(r["id"]) in locked}
                      for r in rows]

    # ---------- personnalisation : noms et numéros ----------
    def rename_category(self, q, body):
        kind, cat_id = body.get("kind"), str(body.get("id", ""))
        if kind not in ("live", "vod", "series") or not cat_id:
            raise ApiError(400, "kind (live|vod|series) et id sont requis")
        custom.rename_category(self.db, kind, cat_id, body.get("name"))
        return {"ok": True}

    def edit_channel(self, q, body):
        chan_id = to_int(body.get("id"))
        if not self.db.execute("SELECT 1 FROM live WHERE id=?", (chan_id,)).fetchone():
            raise ApiError(404, "chaîne inconnue")
        num = body.get("num")
        if num not in (None, "") and (not str(num).strip().isdigit() or int(num) > 999999):
            raise ApiError(400, "le numéro doit être un nombre entier")
        custom.edit_channel(self.db, chan_id, body.get("name"), num)
        row = self.db.execute("SELECT name FROM live WHERE num = (SELECT num FROM live WHERE id=?) AND id != ? LIMIT 1",
                              (chan_id, chan_id)).fetchone()
        return {"ok": True, "same_number": row["name"] if row else None}

    def set_channel_logo(self, q, body):
        """Logo collé à la main ; adresse vide : retour au logo du fournisseur."""
        chan_id = to_int(body.get("id"))
        r = self.db.execute("SELECT logo, orig_logo, alt_logo FROM live WHERE id=?", (chan_id,)).fetchone()
        if not r:
            raise ApiError(404, "chaîne inconnue")
        url = (body.get("url") or "").strip()
        if url:
            try:
                data = artwork.fetch(url, self.cfg["sync"]["timeout"])
            except ValueError as e:
                raise ApiError(400, str(e))
            return {"ok": True, "logo": self.logo(self._store_art("live", chan_id, "logo", data))}
        custom.set_channel_logo(self.db, chan_id, None)
        artwork.forget(self.cfg, "live", chan_id, "logo")
        back = self.db.execute("SELECT logo, alt_logo FROM live WHERE id=?", (chan_id,)).fetchone()
        return {"ok": True, "logo": self.logo(back["logo"] or back["alt_logo"])}

    def channels_admin(self, q):
        """Toutes les chaînes, bouquets masqués compris (page de réglages)."""
        cat, term = q.get("cat", "all"), norm(q.get("q", "")).strip()
        where, args = [], []
        if cat != "all":
            where.append("l.cat = ?"); args.append(cat)
        if term:
            where.append("(l.norm LIKE ? OR l.orig_name LIKE ?)"); args += ["%" + term + "%", "%" + term + "%"]
        bq = bouquets.parse_id(cat)
        if bq is not None:
            where, args = ["l.id IN (SELECT chan FROM bouquet_items WHERE bouquet = ?)"], [bq]
        if to_int(q.get("src")):
            where.append("l.src = ?"); args.append(to_int(q.get("src")))
        sql = ("SELECT l.*, c.name AS cat_name, c.hidden AS cat_hidden, o.id AS custom, "
               "       m.xid AS xid, m.auto AS xauto, e.name AS xname FROM live l "
               "LEFT JOIN categories c ON c.kind = 'live' AND c.id = l.cat "
               "LEFT JOIN chan_override o ON o.id = l.id "
               "LEFT JOIN epg_map m ON m.chan = l.id "
               "LEFT JOIN epg_chan e ON e.src = m.src AND e.xid = m.xid "
               + ("WHERE " + " AND ".join(where) if where else "")
               + " GROUP BY l.id ORDER BY l.num, l.src, l.name LIMIT 3000")
        return [{"id": r["id"], "num": r["num"], "name": r["name"], "orig_num": r["orig_num"], "src": r["src"],
                 "orig_name": r["orig_name"], "logo": self.logo(r["logo"] or r["alt_logo"], 96), "cat": r["cat"],
                 "cat_name": r["cat_name"] or "", "hidden": bool(r["cat_hidden"]),
                 "custom": r["custom"] is not None, "archive": bool(r["archive"]), "manual": manual.is_manual(r["id"]),
                 "quality": _quality(r["orig_name"]), "epg": r["xname"] or ("" if r["xid"] else ""),
                 "epg_manual": bool(r["xid"]) and not r["xauto"]}
                for r in self.db.execute(sql, args)]

    # ---------- chaînes ajoutées à la main ----------
    def manual_list(self, q):
        return manual.listing(self.db)

    def _manual_done(self, ids, bouquet):
        """Après un ajout : publication, guide associé par le nom si possible, et bouquet choisi."""
        manual.publish(self.db)
        filters.apply(self.db, self.cfg)
        epg_ext.apply_map(self.db)
        added = 0
        if bouquet:
            bid = self._bq({"id": bouquet})
            if (bouquets.kind_of(self.db, bid) or "live") != "live":
                raise ApiError(400, "ce bouquet ne contient pas de chaînes")
            added = bouquets.add(self.db, bid, ids)
        return {"ok": True, "added": len(ids), "in_bouquet": added, "ids": ids}

    def manual_add(self, q, body):
        try:
            gid = manual.add(self.db, body.get("name"), body.get("url"), body.get("logo") or "", body.get("num"))
        except ValueError as e:
            raise ApiError(400, str(e))
        return self._manual_done([gid], to_int(body.get("bouquet")))

    def manual_import(self, q, body):
        text = body.get("text") or ""
        if not text.strip() and body.get("url"):
            try:
                text = manual.fetch_m3u(body["url"], self.cfg["sync"]["timeout"] * 2)
            except ValueError as e:
                raise ApiError(400, str(e))
            except Exception as e:
                raise ApiError(502, "liste injoignable : %s" % e)
        entries = manual.parse_m3u(text)
        if not entries:
            raise ApiError(400, "aucune chaîne trouvée dans cette liste (format #EXTINF attendu)")
        have = {m["url"] for m in manual.listing(self.db)}
        ids = [manual.add(self.db, name, url, logo) for name, url, logo, _ in entries if url not in have]
        return self._manual_done(ids, to_int(body.get("bouquet")))

    def manual_edit(self, q, body):
        chan_id = to_int(body.get("id"))
        if not manual.is_manual(chan_id) or not manual.url_of(self.db, chan_id):
            raise ApiError(404, "chaîne inconnue")
        try:
            manual.edit(self.db, chan_id, url=body.get("url"))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"ok": True}

    def manual_remove(self, q, body):
        n = manual.remove(self.db, body.get("ids") or [])
        manual.publish(self.db)
        return {"ok": True, "removed": n}

    # ---------- bouquets personnels ----------
    def bouquets_list(self, q):
        kind = q.get("kind", "live")
        if kind == "all":
            return {"bouquets": sum((bouquets.listing(self.db, k) for k in bouquets.KINDS), [])}
        try:
            return {"bouquets": bouquets.listing(self.db, kind)}
        except ValueError as e:
            raise ApiError(400, str(e))

    def _bq(self, body):
        bid = to_int(body.get("id"))
        if not self.db.execute("SELECT 1 FROM bouquets WHERE id=?", (bid,)).fetchone():
            raise ApiError(404, "bouquet inconnu")
        return bid

    def bouquet_create(self, q, body):
        kind = body.get("kind", "live")
        try:
            if body.get("follow"):
                # bouquet fusionné : il suit des catégories d'un ou plusieurs fournisseurs
                rule = fusion.clean_rule(body["follow"], bouquets.check_kind(kind))
                bid = bouquets.create(self.db, body.get("name") or "Nouveau bouquet", kind)
                fusion.set_rule(self.db, bid, rule)
                fusion.rebuild(self.db, bid, kind)
                self._fusion_tmdb()
            elif body.get("cats"):
                bid = bouquets.from_category(self.db, body.get("name") or "Nouveau bouquet", body["cats"], kind)
            else:
                bid = bouquets.create(self.db, body.get("name"), kind)
        except ValueError as e:
            raise ApiError(400, str(e))
        self._bq_posters(kind=kind)
        return {"id": bid, "cat": bouquets.cat_id(bid), "kind": kind}

    # ---------- bouquets fusionnés ----------
    def bouquet_rule(self, q):
        bid = self._bq({"id": q.get("id")})
        kind = bouquets.kind_of(self.db, bid) or "live"
        rule = fusion.get_rule(self.db, bid)
        names = {}
        if rule:
            ph = ",".join("?" * len(rule["cats"]))
            names = {r["id"]: {"id": r["id"], "name": r["name"], "src": r["src"]} for r in self.db.execute(
                f"SELECT id, name, src FROM categories WHERE kind=? AND id IN ({ph})", [kind] + rule["cats"])} if ph else {}
        return {"id": bid, "kind": kind, "follow": rule,
                # une catégorie disparue chez le fournisseur reste dans la règle (elle peut revenir)
                "cats": [names.get(c) or {"id": c, "name": None, "src": None, "gone": True} for c in (rule or {}).get("cats", [])],
                "excluded": fusion.excluded(self.db, bid) if rule else []}

    def bouquet_rule_set(self, q, body):
        bid = self._bq(body)
        kind = bouquets.kind_of(self.db, bid) or "live"
        try:
            rule = fusion.clean_rule(body["follow"], kind) if body.get("follow") else None
        except ValueError as e:
            raise ApiError(400, str(e))
        if rule is None:
            with self.db:
                self.db.execute("DELETE FROM chan_backup WHERE auto=?", (bid,))
        elif fusion.get_rule(self.db, bid) is None:
            # un bouquet fait à la main qui se met à suivre des catégories garde ce qu'il contenait déjà
            # (les éléments actuels deviennent « ajoutés à la main »)
            with self.db:
                self.db.execute("INSERT OR IGNORE INTO bouquet_pin(bouquet, chan) "
                                "SELECT bouquet, chan FROM bouquet_items WHERE bouquet=?", (bid,))
        fusion.set_rule(self.db, bid, rule)
        n = fusion.rebuild(self.db, bid, kind)
        if rule:
            self._fusion_tmdb()
            self._bq_posters(kind=kind)
        return {"count": n}

    def bouquet_preview(self, q, body):
        kind = body.get("kind") or "live"
        try:
            bid = to_int(body.get("id")) or None
            return fusion.preview(self.db, bouquets.check_kind(kind), fusion.clean_rule(body.get("follow") or {}, kind), bid)
        except ValueError as e:
            raise ApiError(400, str(e))

    def bouquet_restore(self, q, body):
        bid = self._bq(body)
        n = fusion.restore(self.db, bid, [str(k) for k in body.get("keys") or []])
        self._bq_posters(bid)
        return {"count": n}

    def bouquet_rename(self, q, body):
        try:
            bouquets.rename(self.db, self._bq(body), body.get("name"))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"ok": True}

    def bouquet_delete(self, q, body):
        bouquets.delete(self.db, to_int(q.get("id")))
        return {"ok": True}

    def bouquet_move(self, q, body):
        bouquets.move(self.db, self._bq(body), to_int(body.get("delta"), 1))
        return {"ok": True}

    def bouquet_order(self, q, body):
        try:
            bouquets.reorder(self.db, body.get("kind", "live"), [to_int(i) for i in body.get("ids") or []])
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"ok": True}

    def bouquet_items(self, q, body):
        bid = self._bq(body)
        n = bouquets.set_items(self.db, bid, body.get("channels") or [])
        self._bq_posters(bid)
        return {"count": n}

    def _bq_posters(self, bid=None, kind=None):
        """Films et séries ajoutés à un bouquet : leurs affiches TMDB sont cherchées tout de suite (même s'ils
        viennent d'une catégorie masquée), sans attendre la prochaine synchronisation."""
        kind = kind or (bouquets.kind_of(self.db, bid) if bid else None)
        if kind in ("vod", "series"):
            self._poster_worker(delay=3)

    def bouquet_add(self, q, body):
        bid = self._bq(body)
        kind = bouquets.kind_of(self.db, bid) or "live"
        ids = body.get("channels") or []
        if body.get("cat"):
            order = "num, name" if kind == "live" else "norm"
            ids += [r["id"] for r in self.db.execute(f"SELECT id FROM {kind} WHERE cat=? ORDER BY {order}",
                                                     (str(body["cat"]),))]
        added = bouquets.add(self.db, bid, ids)
        self._bq_posters(kind=kind)
        return {"added": added}

    def bouquet_remove(self, q, body):
        bouquets.remove(self.db, self._bq(body), body.get("channels") or [])
        return {"ok": True}

    def bouquet_number(self, q, body):
        """Numéro d'une seule chaîne dans un bouquet ({id, chan, num}, num vide : le numéro habituel)."""
        num = body.get("num")
        if num not in (None, "") and (not str(num).strip().isdigit() or int(num) > 99999):
            raise ApiError(400, "numéro invalide")
        if not bouquets.set_number(self.db, self._bq(body), to_int(body.get("chan")), num):
            raise ApiError(404, "chaîne absente du bouquet")
        return {"ok": True}

    def bouquet_renumber(self, q, body):
        try:
            n = bouquets.renumber(self.db, self._bq(body), to_int(body.get("start"), 1),
                                  max(1, to_int(body.get("step"), 1)), bool(body.get("everywhere")))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"renumbered": n}

    def numbers_reset(self, q, body):
        bouquets.reset_numbers(self.db)
        return {"ok": True}

    # ---------- règles de nettoyage des noms ----------
    def rules_list(self, q):
        return {"rules": custom.list_rules(self.db),
                "preview": custom.preview(self.db, kind=q.get("preview", "live"))}

    def rules_set(self, q, body):
        try:
            custom.set_rule(self.db, to_int(body.get("id")) or None, body.get("pattern"), body.get("repl"),
                            body.get("enabled"))
        except re.error as e:
            raise ApiError(400, "règle mal écrite : %s" % e)
        return {"ok": True}

    def rules_delete(self, q, body):
        custom.delete_rule(self.db, to_int(q.get("id")))
        return {"ok": True}

    def names_reset(self, q, body):
        custom.reset_names(self.db, (body or {}).get("kind", "all"))
        return {"ok": True}

    def rename_item(self, q, body):
        kind, item_id = body.get("kind"), to_int(body.get("id"))
        if kind not in ("vod", "series"):
            raise ApiError(400, "kind doit valoir vod ou series")
        if not self.db.execute(f"SELECT 1 FROM {kind} WHERE id=?", (item_id,)).fetchone():
            raise ApiError(404, "titre inconnu")
        custom.rename_item(self.db, kind, item_id, body.get("name"))
        return {"ok": True}

    # ---------------------------------------------------------------- médiathèque

    @staticmethod
    def _media_url(f):
        """Chemin relatif : l'application y ajoute l'adresse du serveur et le jeton."""
        ext = os.path.splitext(f["path"])[1].lower() or ".mkv"
        return "/media/%d%s" % (f["id"], ext)

    def medias_roots(self, q):
        last = self.db.execute("SELECT v FROM meta WHERE k='medias_last'").fetchone()
        roots = [dict(r) for r in self.db.execute("SELECT * FROM media_root ORDER BY id")]
        fix = {}
        for f in self.db.execute("SELECT root, vcodec, acodec FROM media_file WHERE playable = 0 AND kind <> 'extra'"):
            if convert.fixable(f):
                fix[f["root"]] = fix.get(f["root"], 0) + 1
        on = convert.enabled(self.cfg)
        for r in roots:
            r["fixable"] = fix.get(r["id"], 0)
            r["writable"] = convert.writable(r["path"]) if on and os.path.isdir(r["path"]) else None
        return {"roots": roots,
                "convert": {"enabled": on, "ffmpeg": convert.have_ffmpeg() if on else False,
                            "keep": convert.keep_original(self.db)},
                "last": json.loads(last["v"]) if last else None,
                "tmdb": bool((self.cfg.get("medias") or {}).get("tmdb_key")),
                "ffprobe": medias.have_probe(),
                "running": bool(self.media_job and self.media_job.is_alive())}

    # ---------- démarrage automatique sur le téléviseur ----------
    def tv_status(self, q):
        out = tvwake.status(self.cfg, self.cfg["server"]["data_dir"], self.db, self.watcher)
        # l'adresse de qui demande : quand c'est le téléviseur lui-même, il peut la proposer
        out["client"] = q.get("_ip", "")
        return out

    def tv_set(self, q, body):
        vals = {}
        for k in ("host", "app", "nom"):
            if k in body:
                vals[k] = str(body[k] or "").strip()
        for k in ("delai", "essais"):
            if k in body:
                vals[k] = max(0 if k == "delai" else 1, to_int(body[k], 6))
        if "auto" in body:
            vals["auto"] = bool(body["auto"])
        if vals:
            tvwake.enregistrer(self.db, vals)
        if vals.get("auto") and not (self.watcher and self.watcher.is_alive()):
            self.start_watcher()
        return self.tv_status(q)

    def tv_pair(self, q, body):
        """Demande l'autorisation au téléviseur : une fenêtre s'affiche dessus."""
        tv = tvwake.Tv(self.cfg, self.cfg["server"]["data_dir"], self.db)
        if not tv.host:
            raise ApiError(400, "renseignez d'abord l'adresse du téléviseur")
        try:
            apps = tv.apps()
        except Exception as e:
            raise ApiError(502, "appairage impossible : %s" % tvwake._short(e))
        return {"paired": bool(tv.token()), "apps": sorted(apps, key=lambda a: (a["name"] or "").lower())}

    def tv_test(self, q, body):
        """Lance Luciole tout de suite, pour vérifier que la procédure marche."""
        tv = tvwake.Tv(self.cfg, self.cfg["server"]["data_dir"], self.db)
        if not tv.host or not tv.app:
            raise ApiError(400, "renseignez l'adresse du téléviseur et l'application")
        if tv.power_state() != "on":
            raise ApiError(409, "le téléviseur est éteint ou en veille")
        try:
            how = tv.launch()
        except Exception as e:
            raise ApiError(502, "lancement impossible : %s" % tvwake._short(e))
        return {"ok": True, "how": how, "front": tv.au_premier_plan()}

    def medias_add(self, q, body):
        path = (body.get("path") or "").strip()
        kind = body.get("kind") or "auto"
        if not path:
            raise ApiError(400, "chemin requis")
        if not os.path.isdir(path):
            path = self._find_dir(path)
        try:
            rid = medias.add_root(self.db, path, kind, body.get("name") or "")
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"ok": True, "id": rid}

    @staticmethod
    def _find_dir(path):
        """Un chemin tapé à la main qui ne correspond pas tout à fait (majuscules, accents écrits autrement, espace
        en trop, « Films musicaux » pour « Films Musicaux ») : on retrouve le vrai dossier, morceau par morceau.
        Sinon, l'erreur dit jusqu'où le chemin existe et propose les dossiers qui ressemblent (remix 96)."""
        import difflib
        import unicodedata

        def key(n):
            return " ".join(unicodedata.normalize("NFC", n).casefold().split())

        full = os.path.normpath(path.strip())
        drive, rest = os.path.splitdrive(full)          # Windows : « D: » ou « \\\\nas\\Videos »
        parts = [p for p in re.split(r"[\\/]", rest) if p]
        cur = (drive + os.sep) if drive else "/"
        for i, part in enumerate(parts):
            nxt = os.path.join(cur, part)
            if os.path.isdir(nxt):
                cur = nxt
                continue
            try:
                subs = sorted(e.name for e in os.scandir(cur) if e.is_dir() and not e.name.startswith("."))
            except OSError as e:
                raise ApiError(400, "dossier illisible sur le serveur : %s (%s)" % (cur, e.strerror or e))
            same = [n for n in subs if key(n) == key(part)]
            if len(same) == 1:
                cur = os.path.join(cur, same[0])
                continue
            near = difflib.get_close_matches(part, subs, n=4, cutoff=0.5) or \
                [n for n in subs if key(part)[:4] and key(n).startswith(key(part)[:4])][:4]
            msg = "dossier introuvable sur le serveur : « %s » n'existe pas dans %s" % (part, cur)
            if near:
                msg += ". Dossiers proches : " + ", ".join("« %s »" % n for n in near)
            elif os.path.exists(nxt):
                msg = "%s existe mais ce n'est pas un dossier" % nxt
            raise ApiError(400, msg)
        return cur

    def medias_remove(self, q, body):
        medias.remove_root(self.db, to_int(body.get("id")))
        return {"ok": True}

    def medias_scan(self, q, body):
        if self.media_job and self.media_job.is_alive():
            return {"ok": True, "running": True}
        force = bool((body or {}).get("force"))

        def run():
            db = connect(self.cfg)
            try:
                medias.refresh(db, self.cfg, force)
            except Exception:
                log.exception("analyse de la médiathèque")
            finally:
                db.close()

        self.media_job = threading.Thread(target=run, name="medias", daemon=True)
        self.media_job.start()
        return {"ok": True, "running": True}

    def medias_items(self, q):
        kind = q.get("kind", "movie")
        if kind not in ("movie", "episode", "probleme"):
            raise ApiError(400, "kind doit valoir movie, episode ou probleme")
        term = norm(q.get("q", "")).strip()
        where, args = [], []
        if kind == "probleme":
            where.append("f.kind <> 'extra' AND (f.playable = 0 OR f.matched = 0)")
        else:
            where.append("f.kind = ?")
            args.append(kind)
        if to_int(q.get("root")):
            where.append("f.root = ?")
            args.append(to_int(q.get("root")))
        if term:
            where.append("(LOWER(f.title) LIKE ? OR LOWER(f.path) LIKE ?)")
            args += ["%" + term + "%", "%" + term + "%"]
        sql = ("SELECT f.*, s.name AS show_name,"
               " (SELECT v.name FROM vod v WHERE v.id = ? + COALESCE(f.grp, f.id)) AS vod_name,"
               " (SELECT COUNT(*) FROM media_file g WHERE f.kind = 'movie' AND g.grp = f.grp) AS nver,"
               " (SELECT p.file FROM media_pref p WHERE p.vod = ? + COALESCE(f.grp, f.id)) AS pref,"
               " (SELECT x.name FROM series x WHERE x.id = ? + f.show) AS serie_name"
               " FROM media_file f LEFT JOIN media_show s ON s.id = f.show"
               + (" WHERE " + " AND ".join(where) if where else "")
               + " ORDER BY f.title, f.season, f.episode LIMIT 400")
        args = [medias.BASE, medias.BASE, medias.BASE] + args
        out = []
        for r in self.db.execute(sql, args):
            out.append({"id": r["id"], "path": r["path"], "kind": r["kind"], "show": r["show"],
                        "title": r["show_name"] or r["title"], "year": r["year"],
                        "published": (r["serie_name"] if r["kind"] == "episode" else r["vod_name"]) or "",
                        "season": r["season"], "episode": r["episode"], "eptitle": r["eptitle"],
                        "matched": bool(r["matched"]), "tmdb": r["tmdb"],
                        "video": r["vcodec"] or "", "audio": r["acodec"] or "",
                        "height": r["height"], "playable": bool(r["playable"]), "note": r["note"] or "",
                        "fixable": not r["playable"] and convert.fixable(r),
                        "versions": r["nver"] or 1, "vod": medias.BASE + (r["grp"] or r["id"]) if r["kind"] == "movie" else 0,
                        "version_label": medias.version_label(r) if r["kind"] == "movie" else "",
                        "pref": bool(r["pref"]) and r["pref"] == r["id"], "has_pref": bool(r["pref"]),
                        "vlabel": r["vlabel"] or "", "edition": medias.edition(r["path"]) if r["kind"] == "movie" else "",
                        "size": r["size"]})
        return {"items": out}

    def medias_titles(self, q):
        """Films ou séries publiés depuis les dossiers, avec leur place dans la Bibliothèque (page web)."""
        kind = q.get("kind", "movie")
        if kind not in library.KINDS:
            raise ApiError(400, "kind doit valoir movie ou series")
        root, term, state = to_int(q.get("root")) or None, norm(q.get("q", "")).strip(), q.get("state", "all")
        B = medias.BASE
        if kind == "movie":
            sql = ("SELECT v.id, v.name, v.poster, f.year,"
                   " (SELECT GROUP_CONCAT(DISTINCT g.root) FROM media_file g WHERE g.grp = f.id OR g.id = f.id) AS roots,"
                   " (SELECT COUNT(*) FROM media_file g WHERE g.grp = f.id OR g.id = f.id) AS files,"
                   " i.cat AS lib_cat, c.name AS lib_name, ic.json AS info"
                   " FROM media_file f JOIN vod v ON v.id = ? + f.id"
                   " LEFT JOIN lib_item i ON i.kind = 'movie' AND i.id = v.id LEFT JOIN lib_cat c ON c.id = i.cat"
                   " LEFT JOIN info_cache ic ON ic.kind = 'vod' AND ic.id = v.id"
                   " WHERE f.kind = 'movie'")
            args = [B]
            if root:
                sql += " AND EXISTS(SELECT 1 FROM media_file g WHERE (g.grp = f.id OR g.id = f.id) AND g.root = ?)"
                args.append(root)
        else:
            sql = ("SELECT x.id, x.name, x.poster, s.year, x.genre,"
                   " (SELECT GROUP_CONCAT(DISTINCT f.root) FROM media_file f WHERE f.show = s.id) AS roots,"
                   " (SELECT COUNT(*) FROM media_file f WHERE f.show = s.id) AS files,"
                   " i.cat AS lib_cat, c.name AS lib_name"
                   " FROM media_show s JOIN series x ON x.id = ? + s.id"
                   " LEFT JOIN lib_item i ON i.kind = 'series' AND i.id = x.id LEFT JOIN lib_cat c ON c.id = i.cat"
                   " WHERE 1")
            args = [B]
            if root:
                sql += " AND EXISTS(SELECT 1 FROM media_file f WHERE f.show = s.id AND f.root = ?)"; args.append(root)
        if term:
            sql += " AND " + ("v" if kind == "movie" else "x") + ".norm LIKE ?"; args.append("%" + term + "%")
        if state == "in":
            sql += " AND i.cat IS NOT NULL"
        elif state == "out":
            sql += " AND i.cat IS NULL"
        sql += " ORDER BY " + ("v" if kind == "movie" else "x") + ".norm LIMIT 3000"
        out = []
        for r in self.db.execute(sql, args):
            if kind == "movie":
                try:
                    genre = ((json.loads(r["info"] or "{}").get("info") or {}).get("genre") or "")
                except ValueError:
                    genre = ""
            else:
                genre = r["genre"] or ""
            out.append({"id": r["id"], "name": r["name"], "year": r["year"], "genre": genre,
                        "poster": self.img(r["poster"], 200), "files": r["files"],
                        "roots": [to_int(x) for x in str(r["roots"] or "").split(",") if x],
                        "lib_cat": r["lib_cat"], "lib_name": r["lib_name"] or ""})
        return {"kind": kind, "items": out, "cats": library.categories(self.db, kind)}

    # ---------- conversion du son (seulement si l'écriture est autorisée) ----------
    def _need_convert(self):
        if not convert.enabled(self.cfg):
            raise ApiError(403, "conversion désactivée : la médiathèque est en lecture seule")
        if not convert.have_ffmpeg():
            raise ApiError(400, "ffmpeg n'est pas installé sur le serveur")

    def medias_convert_state(self, q):
        out = self.converter.state()
        out["enabled"] = convert.enabled(self.cfg)
        out["keep"] = convert.keep_original(self.db)
        return out

    def medias_convert(self, q, body):
        """{ids: [fichiers]} ou {root: dossier} (0 : tous) : met en file les sons illisibles."""
        self._need_convert()
        if body.get("ids"):
            ids = [to_int(i) for i in body["ids"]][:2000]
            rows = [r for r in self.db.execute(
                "SELECT * FROM media_file WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)] if ids else []
        else:
            root = to_int(body.get("root"))
            rows = list(self.db.execute("SELECT * FROM media_file WHERE playable = 0 AND kind <> 'extra'"
                                        + (" AND root = ?" if root else "") + " ORDER BY path",
                                        (root,) if root else ()))
        rows = [r for r in rows if convert.fixable(r)]
        added = self.converter.add(rows)
        out = self.medias_convert_state(q)
        out["added"] = added
        return out

    def medias_convert_cancel(self, q, body):
        self.converter.cancel()
        return self.medias_convert_state(q)

    def medias_convert_forget(self, q, body):
        self.converter.forget()
        return self.medias_convert_state(q)

    def medias_convert_keep(self, q, body):
        self._need_convert()
        convert.set_keep_original(self.db, bool(body.get("keep")))
        return self.medias_convert_state(q)

    def medias_search(self, q):
        """Recherche TMDB, pour corriger une fiche à la main."""
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            raise ApiError(400, "aucune clé TMDB dans la configuration")
        term, kind = (q.get("q") or "").strip(), q.get("kind", "movie")
        if len(term) < 2:
            return {"results": []}
        try:
            res = tm.search_movie(term) if kind == "movie" else tm.search_tv(term)
        except medias.TmdbError as e:
            raise ApiError(502, str(e))
        return {"results": [{"id": to_int(r.get("id")),
                             "title": r.get("title") or r.get("name") or "",
                             "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
                             "poster": self.img(tm.poster(r.get("poster_path")), 240) if r.get("poster_path") else "",
                             "plot": (r.get("overview") or "")[:300]} for r in res[:12]]}

    def medias_match(self, q, body):
        """Force la fiche d'un film ou d'une série."""
        tmdb_id, kind = to_int(body.get("tmdb")), body.get("kind", "movie")
        tm = medias.Tmdb(self.cfg)
        if kind == "movie":
            f = self.db.execute("SELECT * FROM media_file WHERE id=?", (to_int(body.get("id")),)).fetchone()
            if not f:
                raise ApiError(404, "fichier inconnu")
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO media_match(path, tmdb, kind) VALUES (?,?, 'movie')",
                                (f["path"], tmdb_id))
                self.db.execute("UPDATE media_file SET matched=0, tmdb=? WHERE id=?", (tmdb_id, f["id"]))
            # seulement ce film (remix 94) : avant, toute la médiathèque était repassée et, avec des centaines de
            # fichiers sans fiche, le choix semblait ne rien faire pendant de longues minutes
            medias.group_movies(self.db)
            g = self.db.execute("SELECT COALESCE(grp, id) FROM media_file WHERE id=?", (f["id"],)).fetchone()[0]
            medias.publish_movies(self.db, tm, True, only=[g])
            custom.apply(self.db)
        else:
            show = to_int(body.get("show"))
            if not self.db.execute("SELECT 1 FROM media_show WHERE id=?", (show,)).fetchone():
                raise ApiError(404, "série inconnue")
            with self.db:
                self.db.execute("UPDATE media_show SET tmdb=?, matched=0 WHERE id=?", (tmdb_id, show))
            medias.publish_shows(self.db, tm, force=True, only=[show])
        return {"ok": True}

    def items_admin(self, q):
        """Films ou séries, bouquets masqués compris (page de réglages)."""
        kind = q.get("kind", "vod")
        if kind not in ("vod", "series"):
            raise ApiError(400, "kind doit valoir vod ou series")
        cat, term = q.get("cat", "all"), norm(q.get("q", "")).strip()
        where, args = [], []
        if cat != "all":
            where.append("t.cat = ?"); args.append(cat)
        if term:
            where.append("(t.norm LIKE ? OR t.orig_name LIKE ?)"); args += ["%" + term + "%", "%" + term + "%"]
        sql = (f"SELECT t.id, t.name, t.orig_name, t.cat, t.poster, c.name AS cat_name, o.name AS manual, "
               f"(o.plot IS NOT NULL OR o.poster IS NOT NULL OR o.backdrop IS NOT NULL) AS edited "
               f"FROM {kind} t LEFT JOIN categories c ON c.kind = ? AND c.id = t.cat "
               f"LEFT JOIN item_override o ON o.kind = ? AND o.id = t.id "
               + ("WHERE " + " AND ".join(where) + " " if where else "")
               + "ORDER BY t.name LIMIT 400")
        rows = self.db.execute(sql, (kind, kind, *args))
        return {"items": [{"id": r["id"], "name": r["name"], "orig_name": r["orig_name"] or r["name"],
                           "cat": r["cat"], "cat_name": r["cat_name"] or "", "manual": bool(r["manual"]),
                           "poster": self.img(r["poster"], 240), "edited": bool(r["edited"]),
                           "local": r["id"] >= medias.BASE}
                          for r in rows]}

    # ---------- éditeurs en plein écran (remix 106) : chaînes, bouquets, bibliothèque ----------
    def _prov_names(self):
        return {r["src"]: r["name"] or r["slug"] or "" for r in self.db.execute("SELECT src, name, slug FROM provider")}

    def editor_channels(self, q):
        """Chaînes pour l'éditeur : tout (masquées, verrouillées), par page, avec ce qu'on peut y régler."""
        cat, term = q.get("cat", "all"), norm(q.get("q", "")).strip()
        flt = q.get("flt", "")
        offset, limit = max(0, to_int(q.get("offset"))), min(500, max(1, to_int(q.get("limit"), 200)))
        where, args, order, join = [], [], "l.num, l.src, l.name", ""
        bq = bouquets.parse_id(cat)
        if bq is not None:
            join = "JOIN bouquet_items i ON i.chan = l.id AND i.bouquet = %d " % bq
            order = "i.pos, l.num"
        elif cat == "fav":
            join, order = "JOIN fav_channels f ON f.id = l.id ", "f.pos, l.num"
        elif cat != "all":
            where.append("l.cat = ?"); args.append(cat)
        if term:
            where.append("(l.norm LIKE ? OR LOWER(l.orig_name) LIKE ?)"); args += ["%" + term + "%", "%" + term + "%"]
        if to_int(q.get("src")):
            where.append("l.src = ?"); args.append(to_int(q.get("src")))
        if flt == "hidden":
            where.append("l.id IN (SELECT id FROM chan_hidden)")
        elif flt == "locked":
            where.append("'c' || l.id IN (SELECT ref FROM locked WHERE kind='live')")
        elif flt == "noepg":
            where.append("(m.xid IS NULL AND COALESCE(l.epg_id, '') = '')")
        elif flt == "backup":
            where.append("l.id IN (SELECT chan FROM chan_backup)")
        elif flt == "custom":
            where.append("o.id IS NOT NULL")
        base = ("FROM live l " + join +
                "LEFT JOIN categories c ON c.kind = 'live' AND c.id = l.cat "
                "LEFT JOIN chan_override o ON o.id = l.id "
                "LEFT JOIN epg_map m ON m.chan = l.id "
                "LEFT JOIN epg_chan e ON e.src = m.src AND e.xid = m.xid "
                + ("WHERE " + " AND ".join(where) + " " if where else ""))
        total = self.db.execute("SELECT COUNT(DISTINCT l.id) " + base, args).fetchone()[0]
        sel = ("SELECT l.*, c.name AS cat_name, c.hidden AS cat_hidden, o.id AS custom, m.xid AS xid, m.auto AS xauto, "
               "e.name AS xname" + (", i.num AS bq_num" if bq is not None else "") + " ")
        rows = self.db.execute(sel + base + "GROUP BY l.id ORDER BY " + order + " LIMIT ? OFFSET ?", (*args, limit, offset))
        hidden = {r[0] for r in self.db.execute("SELECT id FROM chan_hidden")}
        locked = lock.refs(self.db, "live")
        nb = {r[0]: r[1] for r in self.db.execute("SELECT chan, COUNT(*) FROM chan_backup GROUP BY chan")}
        prov = self._prov_names()
        items = []
        for r in rows:
            d = {"id": r["id"], "num": r["num"], "orig_num": r["orig_num"], "name": r["name"],
                 "orig_name": r["orig_name"] or r["name"], "src": r["src"], "provider": prov.get(r["src"], ""),
                 "logo": self.logo(r["logo"] or r["alt_logo"], 96), "cat": r["cat"], "cat_name": r["cat_name"] or "",
                 "cat_hidden": bool(r["cat_hidden"]), "custom": r["custom"] is not None, "archive": bool(r["archive"]),
                 "quality": _quality(r["orig_name"]), "epg": r["xname"] or "", "epg_manual": bool(r["xid"]) and not r["xauto"],
                 "epg_id": r["epg_id"] or "", "hidden": r["id"] in hidden, "locked": lock.chan_ref(r["id"]) in locked,
                 "backups": nb.get(r["id"], 0), "manual": manual.is_manual(r["id"])}
            if bq is not None:
                d["bq_num"] = r["bq_num"]
            items.append(d)
        return {"total": total, "offset": offset, "items": items}

    def editor_channel(self, q, body):
        """Masquer / verrouiller une chaîne (une ou plusieurs : ids)."""
        ids = [to_int(x) for x in (body.get("ids") or [body.get("id")]) if to_int(x)]
        if not ids:
            raise ApiError(400, "id attendu")
        if body.get("locked") is not None:
            if not lock.has_pin(self.db):
                raise ApiError(400, "choisissez d'abord un code parental (Réglages)")
            self._need_pin(body)
            for i in ids:
                lock.set_locked(self.db, "live", lock.chan_ref(i), bool(body["locked"]))
        if "hidden" in body:
            with self.db:
                for i in ids:
                    if body["hidden"]:
                        self.db.execute("INSERT OR IGNORE INTO chan_hidden(id) VALUES (?)", (i,))
                    else:
                        self.db.execute("DELETE FROM chan_hidden WHERE id=?", (i,))
        return {"ok": True, "count": len(ids)}

    def editor_catalog(self, q):
        """Films ou séries pour l'éditeur des bouquets (par page) ; chaînes : editor_channels."""
        kind = q.get("kind", "vod")
        if kind == "live":
            return self.editor_channels(q)
        if kind not in ("vod", "series"):
            raise ApiError(400, "kind doit valoir live, vod ou series")
        cat, term = q.get("cat", "all"), norm(q.get("q", "")).strip()
        offset, limit = max(0, to_int(q.get("offset"))), min(500, max(1, to_int(q.get("limit"), 200)))
        where, args, join, order = [], [], "", "t.norm"
        bq = bouquets.parse_id(cat)
        if bq is not None:
            join, order = "JOIN bouquet_items i ON i.chan = t.id AND i.bouquet = %d " % bq, "i.pos, t.norm"
        elif cat == "local":
            where.append("t.id >= %d" % medias.BASE)
        elif cat != "all":
            where.append("t.cat = ?"); args.append(cat)
        if term:
            where.append("t.norm LIKE ?"); args.append("%" + term + "%")
        if q.get("sort") == "added" and bq is None:
            order = ("t.added DESC" if kind == "vod" else "t.updated DESC") + ", t.norm"
        base = (f"FROM {kind} t {join}LEFT JOIN categories c ON c.kind = ? AND c.id = t.cat "
                + ("WHERE " + " AND ".join(where) + " " if where else ""))
        total = self.db.execute("SELECT COUNT(*) " + base, (kind, *args)).fetchone()[0]
        prov = self._prov_names()
        out = []
        for r in self.db.execute(f"SELECT t.id, t.name, t.orig_name, t.poster, t.year, t.src, c.name AS cat_name " + base +
                                 f"ORDER BY {order} LIMIT ? OFFSET ?", (kind, *args, limit, offset)):
            out.append({"id": r["id"], "name": r["name"], "orig_name": r["orig_name"] or r["name"],
                        "poster": self.img(r["poster"], 160), "year": r["year"] or "", "cat_name": r["cat_name"] or "",
                        "local": r["id"] >= medias.BASE,
                        "provider": "Mes dossiers" if r["id"] >= medias.BASE else prov.get(r["src"], "")})
        return {"total": total, "offset": offset, "items": out}

    def editor_bouquet(self, q):
        """Contenu d'un bouquet personnel, dans son ordre, sans rien masquer."""
        bid = to_int(q.get("id"))
        kind = bouquets.kind_of(self.db, bid)
        if not kind:
            raise ApiError(404, "bouquet inconnu")
        if kind == "live":
            d = self.editor_channels({"cat": bouquets.cat_id(bid), "limit": "500", "offset": q.get("offset", "0")})
            for it in d["items"]:
                it["num_own"] = it.get("bq_num") is not None
                it["num"] = it["bq_num"] if it.get("bq_num") is not None else it["num"]
            return dict(d, kind=kind)
        return dict(self.editor_catalog({"kind": kind, "cat": bouquets.cat_id(bid), "limit": "500",
                                         "offset": q.get("offset", "0")}), kind=kind)

    def editor_item(self, q):
        """Fiche complète pour l'éditeur de la bibliothèque : fiche, année, place, épisodes."""
        kind, item_id = q.get("kind", "vod"), to_int(q.get("id"))
        d = self.item_detail({"kind": kind, "id": item_id})
        r = self.db.execute(f"SELECT year, cat FROM {kind} WHERE id=?", (item_id,)).fetchone()
        o = self.db.execute("SELECT year FROM item_override WHERE kind=? AND id=?", (kind, item_id)).fetchone()
        d["year"] = r["year"] or ""
        d["year_manual"] = bool(o and o["year"])
        lk = "movie" if kind == "vod" else "series"
        li = self.db.execute("SELECT i.cat, c.name FROM lib_item i LEFT JOIN lib_cat c ON c.id = i.cat "
                             "WHERE i.kind=? AND i.id=?", (lk, item_id)).fetchone()
        d["lib_cat"] = li["cat"] if li else None
        d["lib_name"] = (li["name"] or "") if li else ""
        d["tmdb"] = 0
        if item_id >= medias.BASE:
            if kind == "vod":
                f = self.db.execute("SELECT id, tmdb, path FROM media_file WHERE id=?", (item_id - medias.BASE,)).fetchone()
                d["tmdb"], d["file"] = (f["tmdb"] or 0, f["id"]) if f else (0, 0)
                d["path"] = f["path"] if f else ""
            else:
                sh = self.db.execute("SELECT id, tmdb, folder FROM media_show WHERE id=?", (item_id - medias.BASE,)).fetchone()
                d["tmdb"], d["show"] = (sh["tmdb"] or 0, sh["id"]) if sh else (0, 0)
                d["path"] = (sh["folder"] or "") if sh else ""
        else:
            t = self.db.execute("SELECT tmdb FROM tmdb_poster WHERE kind=? AND id=?", (kind, item_id)).fetchone()
            d["tmdb"] = (t["tmdb"] or 0) if t else 0
        if kind == "series":
            seasons = {}
            if item_id >= medias.BASE:
                over = {r["file"]: r for r in self.db.execute("SELECT * FROM ep_override")}
                try:
                    eps = (self._info("series", item_id) or {}).get("episodes") or {}
                except ApiError:
                    eps = {}
                titles = {to_int(e.get("id")) - medias.BASE: e.get("title") for lst in eps.values() for e in lst}
                for f in self.db.execute("SELECT id, season, episode, eptitle, path FROM media_file "
                                         "WHERE show=? AND kind='episode' ORDER BY season, episode", (item_id - medias.BASE,)):
                    seasons.setdefault(str(f["season"] or 0), []).append(
                        {"file": f["id"], "season": f["season"], "episode": f["episode"],
                         "title": titles.get(f["id"]) or f["eptitle"] or "", "path": f["path"],
                         "manual": f["id"] in over})
                d["editable_eps"] = True
            else:
                try:
                    eps = (self._info("series", item_id) or {}).get("episodes") or {}
                except ApiError:
                    eps = {}
                for sn, lst in eps.items():
                    seasons[str(sn)] = [{"season": to_int(sn), "episode": to_int(e.get("episode_num")),
                                         "title": e.get("title") or ""} for e in lst]
                d["editable_eps"] = False
            d["seasons"] = [{"season": to_int(k), "episodes": v} for k, v in sorted(seasons.items(), key=lambda x: to_int(x[0]))]
        return d

    def editor_item_set(self, q, body):
        """Nom, résumé, année d'une fiche (champ vide : retour à l'origine)."""
        kind, item_id = body.get("kind", "vod"), to_int(body.get("id"))
        if kind not in ("vod", "series") or not self.db.execute(f"SELECT 1 FROM {kind} WHERE id=?", (item_id,)).fetchone():
            raise ApiError(404, "fiche inconnue")
        changes = {k: body[k] for k in ("name", "plot") if k in body}
        if changes:
            try:
                custom.edit_item(self.db, kind, item_id, **changes)
            except ValueError as e:
                raise ApiError(400, str(e))
        if "year" in body:
            y = str(body.get("year") or "").strip()
            if y and (not y.isdigit() or not 1880 <= int(y) <= 2100):
                raise ApiError(400, "année invalide")
            custom.set_year(self.db, kind, item_id, int(y) if y else None)
        return self.editor_item({"kind": kind, "id": item_id})

    def editor_tmdb(self, q, body):
        """Corrige l'identification TMDB : dossiers → la fiche est refaite ; fournisseur → nom, résumé, année,
        jaquette et fond de TMDB deviennent des corrections manuelles."""
        kind, item_id, tid = body.get("kind", "vod"), to_int(body.get("id")), to_int(body.get("tmdb"))
        if not tid:
            raise ApiError(400, "titre TMDB manquant")
        if item_id >= medias.BASE:
            if kind == "vod":
                self.medias_match({}, {"kind": "movie", "id": item_id - medias.BASE, "tmdb": tid})
            else:
                self.medias_match({}, {"kind": "series", "show": item_id - medias.BASE, "tmdb": tid})
            return self.editor_item({"kind": kind, "id": item_id})
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            raise ApiError(400, "aucune clé TMDB dans la configuration")
        try:
            data = tm.movie(tid) if kind == "vod" else tm.tv(tid)
        except medias.TmdbError as e:
            raise ApiError(502, str(e))
        # seulement ce que TMDB donne : un champ vide garderait celui du fournisseur (vide = retour à l'origine)
        fields = {k: v for k, v in (("name", data.get("title") or data.get("name")), ("plot", data.get("overview"))) if v}
        if fields:
            custom.edit_item(self.db, kind, item_id, **fields)
        y = (data.get("release_date") or data.get("first_air_date") or "")[:4]
        if y.isdigit():
            custom.set_year(self.db, kind, item_id, int(y))
        for slot, path in (("poster", data.get("poster_path")), ("backdrop", data.get("backdrop_path"))):
            url = tm.poster(path) if path else ""
            if url:
                try:
                    self._store_art(kind, item_id, slot, artwork.fetch(url, self.cfg["sync"]["timeout"]))
                except (ValueError, ApiError):
                    pass
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO tmdb_poster(kind, id, tmdb, url, ts) VALUES (?,?,?,?,?)",
                            (kind, item_id, tid, tm.poster(data.get("poster_path")) if data.get("poster_path") else "", now()))
        return self.editor_item({"kind": kind, "id": item_id})

    def editor_episode(self, q, body):
        """Saison, numéro et titre d'un épisode d'une série des dossiers (vide : comme le fichier)."""
        fid = to_int(body.get("file"))
        f = self.db.execute("SELECT id, show FROM media_file WHERE id=? AND kind='episode'", (fid,)).fetchone()
        if not f:
            raise ApiError(404, "épisode inconnu")
        def num(k):
            v = str(body.get(k) if body.get(k) is not None else "").strip()
            if v and not v.isdigit():
                raise ApiError(400, "numéro invalide")
            return int(v) if v else None
        season, episode, title = num("season"), num("episode"), (body.get("title") or "").strip() or None
        with self.db:
            if season is None and episode is None and not title:
                self.db.execute("DELETE FROM ep_override WHERE file=?", (fid,))
            else:
                self.db.execute("INSERT OR REPLACE INTO ep_override(file, season, episode, title) VALUES (?,?,?,?)",
                                (fid, season, episode, title))
        medias.publish_shows(self.db, medias.Tmdb(self.cfg), force=True, only=[f["show"]])
        custom.apply(self.db)
        return self.editor_item({"kind": "series", "id": medias.BASE + f["show"]})

    def item_detail(self, q):
        """Fiche complète d'un film ou d'une série, pour l'éditeur de la page de réglages."""
        kind, item_id = q.get("kind", "vod"), to_int(q.get("id"))
        if kind not in ("vod", "series"):
            raise ApiError(400, "kind doit valoir vod ou series")
        r = self.db.execute(f"SELECT * FROM {kind} WHERE id=?", (item_id,)).fetchone()
        if not r:
            raise ApiError(404, "fiche inconnue")
        row = dict(r)
        plot = row.get("plot") or ""
        backdrop = row.get("backdrop")
        if kind == "vod" and (not plot or not backdrop):
            # comme la page du film sur la TV : la fiche du fournisseur complète ce qui manque
            try:
                info = self._info("vod", item_id).get("info") or {}
            except ApiError:
                info = {}
            plot = plot or info.get("plot") or info.get("description") or ""
            backdrop = backdrop or (info.get("backdrop_path") or [None])[0]
        over = custom.item_override(self.db, kind, item_id)
        try:
            plot = self._best_plot(kind, item_id, row.get("name"), row.get("orig_plot") or plot, wait=True)[0] or plot
        except Exception:
            pass
        return {"kind": kind, "id": item_id, "name": row.get("name") or "",
                "orig_name": row.get("orig_name") or "", "plot": plot,
                "orig_plot": row.get("orig_plot") or "",
                "poster": self.img(row.get("poster"), 320), "backdrop": self.img(backdrop, 640),
                "logo": self.img(over.get("logo") or "", 400), "trailer": over.get("trailer") or "",
                "local": item_id >= medias.BASE,
                "manual": {k: bool(v) for k, v in over.items()}}

    def edit_item(self, q, body):
        """Corrige une fiche. Un champ absent n'est pas touché, un champ vide revient au fournisseur."""
        kind, item_id = body.get("kind", "vod"), to_int(body.get("id"))
        changes = {k: body[k] for k in ("name", "plot", "poster", "backdrop", "trailer") if k in body}
        if (changes.get("trailer") or "").strip() and not _youtube_id(changes["trailer"]):
            raise ApiError(400, "lien YouTube non reconnu (https://www.youtube.com/watch?v=…, https://youtu.be/…)")
        if not item_id:
            raise ApiError(400, "id est requis")
        try:
            custom.edit_item(self.db, kind, item_id, **changes)
        except ValueError as e:
            raise ApiError(400, str(e))
        for slot in ("poster", "backdrop", "logo"):
            if slot in changes and not (changes[slot] or "").strip():
                artwork.forget(self.cfg, kind, item_id, slot)
        return self.item_detail({"kind": kind, "id": item_id})

    # ---------- images choisies à la main ----------
    ART_WIDTH = {"poster": 320, "backdrop": 640, "logo": 128}

    def _art_now(self, kind, slot, item_id):
        """Ce qui s'affiche pour cette image après la modification."""
        if kind == "live":
            r = self.db.execute("SELECT logo, alt_logo FROM live WHERE id=?", (item_id,)).fetchone()
            src = (r["logo"] or r["alt_logo"]) if r else ""
        elif slot == "logo":
            return {"ok": True, "img": self.img(custom.item_override(self.db, kind, item_id).get("logo") or "", 400)}
        else:
            r = self.db.execute(f"SELECT {slot} AS src FROM {kind} WHERE id=?", (item_id,)).fetchone()
            src = r["src"] if r else ""
        if slot == "logo":
            return {"ok": True, "img": self.logo(src)}
        return {"ok": True, "img": self.img(src, self.ART_WIDTH[slot])}

    def _store_art(self, kind, item_id, slot, data):
        try:
            url = artwork.save(self.cfg, kind, item_id, slot, data)
        except ValueError as e:
            raise ApiError(400, str(e))
        if kind == "live":
            custom.set_channel_logo(self.db, item_id, url)
        else:
            custom.edit_item(self.db, kind, item_id, **{slot: url})
        return url

    def _art_target(self, kind, slot, item_id):
        try:
            artwork.check(kind, slot)
        except ValueError as e:
            raise ApiError(400, str(e))
        table = "live" if kind == "live" else kind
        if not item_id or not self.db.execute(f"SELECT 1 FROM {table} WHERE id=?", (item_id,)).fetchone():
            raise ApiError(404, "fiche inconnue")

    def art_upload(self, q, raw):
        """Image envoyée depuis le PC : le corps de la requête est le fichier lui-même."""
        kind, slot, item_id = q.get("kind", "vod"), q.get("slot", "poster"), to_int(q.get("id"))
        self._art_target(kind, slot, item_id)
        self._store_art(kind, item_id, slot, raw)
        return self._art_now(kind, slot, item_id)

    def art_fetch(self, q, body):
        """Image prise sur le web (adresse collée, ou vignette TMDB choisie)."""
        kind, slot, item_id = body.get("kind", "vod"), body.get("slot", "poster"), to_int(body.get("id"))
        self._art_target(kind, slot, item_id)
        try:
            data = artwork.fetch(body.get("url"), self.cfg["sync"]["timeout"])
        except ValueError as e:
            raise ApiError(400, str(e))
        self._store_art(kind, item_id, slot, data)
        return self._art_now(kind, slot, item_id)

    def art_reset(self, q, body):
        """Retour à l'image du fournisseur."""
        kind, slot, item_id = body.get("kind", "vod"), body.get("slot", "poster"), to_int(body.get("id"))
        self._art_target(kind, slot, item_id)
        if kind == "live":
            custom.set_channel_logo(self.db, item_id, None)
        else:
            custom.edit_item(self.db, kind, item_id, **{slot: None})
        artwork.forget(self.cfg, kind, item_id, slot)
        return self._art_now(kind, slot, item_id)

    def art_search(self, q):
        """Jaquettes et fonds proposés par TMDB pour un titre."""
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            raise ApiError(400, "aucune clé TMDB dans la configuration")
        term = (q.get("q") or "").strip()
        kind = "movie" if q.get("kind", "vod") == "vod" else "tv"
        if len(term) < 2:
            return {"results": []}
        try:
            res = tm.search_movie(term) if kind == "movie" else tm.search_tv(term)
        except medias.TmdbError as e:
            raise ApiError(502, str(e))
        out = []
        for r in res[:12]:
            poster, back = tm.poster(r.get("poster_path")), tm.poster(r.get("backdrop_path"))
            out.append({"id": to_int(r.get("id")), "title": r.get("title") or r.get("name") or "",
                        "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
                        "plot": r.get("overview") or "",
                        "poster_url": poster, "backdrop_url": back,
                        "poster": self.img(poster, 240) if poster else "",
                        "backdrop": self.img(back, 480) if back else ""})
        return {"results": out}

    def art_images(self, q):
        """Toutes les images TMDB d'un titre, pour choisir un autre fond ou une autre jaquette."""
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            raise ApiError(400, "aucune clé TMDB dans la configuration")
        tid = to_int(q.get("tmdb"))
        kind = "movie" if q.get("kind", "vod") == "vod" else "tv"
        slot = q.get("slot") if q.get("slot") in ("backdrop", "logo") else "poster"
        if not tid:
            raise ApiError(400, "titre TMDB manquant")
        try:
            data = tm.images(kind, tid)
        except medias.TmdbError as e:
            raise ApiError(502, str(e))
        lang = (tm.lang or "fr")[:2]
        if slot == "backdrop":       # un fond sans texte d'abord, puis la langue de l'interface
            order = {None: 0, lang: 1, "en": 2}
        else:                        # une jaquette dans la langue de l'interface d'abord
            order = {lang: 0, "en": 1, None: 2}
        imgs = sorted(data.get({"backdrop": "backdrops", "logo": "logos"}.get(slot, "posters")) or [],
                      key=lambda i: (order.get(i.get("iso_639_1"), 3), -(i.get("vote_average") or 0)))
        out = []
        for i in imgs[:48]:
            url = tm.poster(i.get("file_path"))
            if url:
                out.append({"url": url, "img": self.img(url, 480 if slot != "poster" else 240),
                            "lang": i.get("iso_639_1") or "", "w": i.get("width"), "h": i.get("height")})
        return {"images": out}

    # ---------- guide externe ----------
    # ---------- grabber du guide intégré (remix 123) ----------
    def grabber_status(self, q):
        out = grabber.status(self.db, self.cfg)
        out["channels"] = grabber.plan(self.db, self.cfg)
        out["site_names"] = grabber.SITE_NAMES
        out["test_running"] = out["busy"] == "test"
        return out

    def grabber_settings(self, q, body):
        kw = {}
        if "enabled" in body:
            kw["enabled"] = bool(body["enabled"])
        if "days" in body:
            kw["days"] = max(1, min(7, to_int(body["days"], 3)))
        if "hour" in body:
            kw["hour"] = max(0, min(23, to_int(body["hour"], 4)))
        if isinstance(body.get("countries"), list):
            kw["countries"] = [str(c).lower()[:3] for c in body["countries"] if str(c).strip()][:20]
        s = grabber.save_settings(self.db, **kw)
        if "enabled" in body:
            with self.db:          # désactivé : sa source de guide aussi (les autres sources reprennent la main)
                self.db.execute("UPDATE epg_src SET enabled=? WHERE url=?", (1 if s["enabled"] else 0, grabber.URL))
            epg_ext.automap(self.db)
        return {"settings": s}

    def grabber_start(self, q, body):
        what = body.get("what") if body.get("what") in ("install", "test") else "run"
        if what != "install" and not grabber.node_info()[0]:
            raise ApiError(400, "Node.js 18.18 ou plus récent est nécessaire sur le serveur (réinstallez Luciole : "
                                "install.sh l'ajoute)")
        if what == "run" and not grabber.settings(self.db).get("enabled"):
            grabber.save_settings(self.db, enabled=True)      # premier lancement : il continue chaque nuit
        if not grabber.start(self.cfg, connect, what, force_install=bool(body.get("update"))):
            raise ApiError(409, "le grabber travaille déjà")
        return {"ok": True}

    def grabber_map(self, q, body):
        grabber.set_choice(self.db, to_int(body.get("chan")), body.get("site"), body.get("site_id"),
                           auto=bool(body.get("auto")))
        return {"ok": True}

    def epg_sources(self, q):
        return {"sources": epg_ext.list_sources(self.db), "status": epg_ext.map_status(self.db)}

    def epg_source_add(self, q, body):
        try:
            sid = epg_ext.add_source(self.db, body.get("url"), body.get("name"))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"id": sid}

    def epg_source_set(self, q, body):
        epg_ext.set_source(self.db, to_int(body.get("id")), body.get("enabled"), body.get("name"), body.get("url"))
        return {"ok": True}

    def epg_source_delete(self, q, body):
        epg_ext.delete_source(self.db, to_int(q.get("id")))
        return {"ok": True}

    def epg_refresh(self, q, body):
        if self._sync_thread and self._sync_thread.is_alive():
            return {"syncing": True}
        hours = self.cfg["sync"]["epg_hours"]
        timeout = self.cfg["sync"]["timeout"] * 3
        cfg = self.cfg

        def run():
            db = connect(cfg)
            try:
                epg_ext.fetch_all(db, hours, timeout)
            finally:
                db.close()
        self._sync_thread = threading.Thread(target=run, daemon=True)
        self._sync_thread.start()
        return {"syncing": True}

    def epg_automap(self, q, body):
        return {"mapped": epg_ext.automap(self.db)}

    def epg_search(self, q):
        return {"results": epg_ext.search_channels(self.db, q.get("q", ""))}

    def epg_map_set(self, q, body):
        chan = to_int(body.get("chan"))
        if body.get("auto"):
            epg_ext.clear_map(self.db, chan)
        else:
            epg_ext.set_map(self.db, chan, body.get("src"), body.get("xid"))
        return {"ok": True}

    # ---------- replay ----------
    def replay(self, q):
        ch = self.db.execute("SELECT * FROM live WHERE id=?", (to_int(q.get("id")),)).fetchone()
        if not ch:
            raise ApiError(404, "chaîne inconnue")
        if not ch["archive"]:
            return {"now": now(), "days": 0, "programmes": []}
        days = max(1, min(14, ch["archive_days"] or 1))
        lo, t = now() - days * 86400, now()
        progs = {}
        # 1) guide complet du fournisseur (indique aussi ce qui est réellement enregistré)
        row = self.db.execute("SELECT json, fetched FROM info_cache WHERE kind='epgfull' AND id=?", (ch["id"],)).fetchone()
        data = json.loads(row["json"]) if row and t - row["fetched"] < 1200 else None
        if data is None:
            try:
                xt, raw, _ = self._resolve(ch["id"])
                data = xt.api("get_simple_data_table", stream_id=raw) or {}
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO info_cache VALUES ('epgfull', ?, ?, ?)",
                                    (ch["id"], json.dumps(data), t))
            except XtreamError:
                data = json.loads(row["json"]) if row else {}
        for p in (data.get("epg_listings") if isinstance(data, dict) else None) or []:
            start, stop = to_int(p.get("start_timestamp")), to_int(p.get("stop_timestamp"))
            if not start or stop <= lo or start > t:
                continue
            progs[start] = {"start": start, "stop": stop, "title": _b64(p.get("title")),
                            "desc": _b64(p.get("description"))[:600], "available": str(p.get("has_archive", "1")) != "0"}
        # 2) à défaut, notre propre guide
        if not progs and (ch["epg_key"] or ch["epg_id"]):
            for r in self.db.execute("SELECT start, stop, title, descr FROM epg WHERE channel=? AND stop > ? AND start <= ? "
                                     "ORDER BY start", (ch["epg_key"] or ch["epg_id"], lo, t)):
                progs[r["start"]] = {"start": r["start"], "stop": r["stop"], "title": r["title"], "desc": r["descr"],
                                     "available": True}
        items = sorted(progs.values(), key=lambda p: -p["start"])
        return {"now": t, "days": days, "programmes": items}

    def _replay_url(self, chan_id, start, stop):
        ch = self.db.execute("SELECT archive FROM live WHERE id=?", (chan_id,)).fetchone()
        if not ch:
            raise ApiError(404, "chaîne inconnue")
        if not ch["archive"]:
            raise ApiError(400, "pas de replay sur cette chaîne")
        if not start or start > now():
            raise ApiError(400, "début de programme invalide")
        stop = max(stop or 0, start + 60)
        minutes = (stop - start + 59) // 60 + 1
        xt, raw, src = self._resolve(chan_id)
        return xt.replay_url(raw, start, minutes, self._tz(src))

    def set_visibility(self, q, body):
        """{kind, ids: [...], hidden: true | false | null}  (null = revenir aux règles automatiques)"""
        kind, ids, hidden = body.get("kind"), body.get("ids"), body.get("hidden")
        if kind not in ("live", "vod", "series") or not isinstance(ids, list):
            raise ApiError(400, "kind (live|vod|series) et ids (liste) sont requis")
        ids = [str(i) for i in ids]
        with self.db:
            if hidden is None:
                self.db.executemany("DELETE FROM cat_override WHERE kind=? AND id=?", [(kind, i) for i in ids])
            else:
                self.db.executemany("INSERT OR REPLACE INTO cat_override VALUES (?,?,?)",
                                    [(kind, i, 1 if hidden else 0) for i in ids])
        filters.apply(self.db, self.cfg)
        if kind in ("vod", "series") and hidden is not True:
            self._poster_worker(delay=5)        # une catégorie réaffichée : ses affiches TMDB sont cherchées
        return {"ok": True}

    def home(self, q):
        cont = []
        for r in self.db.execute("SELECT * FROM progress WHERE kind='movie' AND done=0 AND position > 30 "
                                 "ORDER BY updated DESC LIMIT 12"):
            v = self.db.execute("SELECT * FROM vod WHERE id=?", (r["id"],)).fetchone()
            if v and not lock.blocked(self.db, "vod", v["id"], v["cat"]):
                cont.append({"kind": "movie", "id": v["id"], "name": v["name"], "poster": self.img(v["poster"], 240),
                             "backdrop": self._hero_backdrop("vod", v), "progress": self._prog(r),
                             "updated": r["updated"]})
        for r in self.db.execute("SELECT series_id, MAX(updated) AS u FROM progress WHERE kind='episode' "
                                 "GROUP BY series_id ORDER BY u DESC LIMIT 12"):
            s = self.db.execute("SELECT * FROM series WHERE id=?", (r["series_id"],)).fetchone()
            resume = s and not lock.blocked(self.db, "series", s["id"], s["cat"]) and self._series_resume(s["id"])
            if resume:
                cont.append({"kind": "series", "id": s["id"], "name": s["name"], "poster": self.img(s["poster"], 240),
                             "backdrop": self.img(s["backdrop"] or s["poster"], 1280), "resume": resume,
                             "progress": resume["progress"], "updated": resume["updated"]})
        cont.sort(key=lambda x: -x["updated"])
        fav = self.db.execute("SELECT l.* FROM live l JOIN fav_channels f ON f.id = l.id "
                              f"WHERE {lock.sql('live', 'l.cat')} ORDER BY f.pos, l.num, l.src")
        recent = self.db.execute("SELECT l.* FROM live l JOIN recent_live r ON r.id = l.id "
                                 f"WHERE {lock.sql('live', 'l.cat')} ORDER BY r.ts DESC LIMIT 12")
        return {"now": now(), "continue": cont[:12], "channels": self._channels(fav),
                "recent_channels": self._channels(recent),
                "hero": self._hero(),
                "recent_movies": self._recent_movies(),
                "recent_series": self._series_items(self._newest("series", self.NEW_ROW, fill=False))}

    def _live_sql(self, cat, src=0):
        """Requête des chaînes d'une catégorie, d'un bouquet personnel ou de tout le direct.
        src : seulement les chaînes de cet abonnement (0 = tous, mélangés)."""
        only = (" AND l.src = %d" % int(src) if src else "") + " AND " + lock.sql("live", "l.cat")
        order = "l.num, l.src, l.name"
        bq = bouquets.parse_id(cat)
        if bq is not None:
            # le numéro propre au bouquet passe avant le numéro habituel
            return ("SELECT l.*, COALESCE(i.num, l.num) AS bq_num FROM bouquet_items i JOIN live l ON l.id = i.chan "
                    "WHERE i.bouquet = ?" + only + " ORDER BY i.pos, " + order), (bq,)
        if cat == "fav":
            return ("SELECT l.* FROM live l JOIN fav_channels f ON f.id = l.id WHERE 1" + only +
                    " ORDER BY f.pos, " + order), ()
        if cat == "all":
            if not self.db.execute("SELECT 1 FROM categories WHERE kind='live' AND hidden=0 LIMIT 1").fetchone():
                # tous les bouquets du fournisseur sont masqués : on montre l'union des bouquets personnels
                return ("SELECT DISTINCT l.* FROM live l JOIN bouquet_items i ON i.chan = l.id WHERE 1" + only +
                        " ORDER BY " + order), ()
            return f"SELECT l.* FROM live l WHERE {visible('live', 'l.cat')}{only} ORDER BY {order}", ()
        if cat == "replay":
            # les chaînes avec replay des bouquets visibles du fournisseur, et celles rangées dans vos bouquets
            # (quand les bouquets du fournisseur sont masqués, la liste était vide)
            return (f"SELECT l.* FROM live l WHERE l.archive = 1 AND ({visible('live', 'l.cat')} "
                    f"OR l.id IN (SELECT i.chan FROM bouquet_items i JOIN bouquets b ON b.id = i.bouquet "
                    f"WHERE b.kind = 'live')){only} ORDER BY {order}"), ()
        return (f"SELECT l.* FROM live l WHERE l.cat=? AND {visible('live', 'l.cat')}{only} ORDER BY {order}",
                (str(cat),))

    def live(self, q):
        self._cat_closed("live", q.get("cat", "all"))
        sql, args = self._live_sql(q.get("cat", "all"), to_int(q.get("src")))
        return {"now": now(), "channels": self._channels(self.db.execute(sql, args))}

    def guide(self, q):
        """Grille du guide : les chaînes d'une catégorie et leurs programmes sur une tranche d'heures."""
        start = to_int(q.get("start")) or (now() // 1800 * 1800)
        hours = min(8, max(1, to_int(q.get("hours"), 3)))
        end = start + hours * 3600
        limit = min(150, max(1, to_int(q.get("limit"), 60)))
        offset = max(0, to_int(q.get("offset")))
        self._cat_closed("live", q.get("cat", "all"))
        sql, args = self._live_sql(q.get("cat", "all"), to_int(q.get("src")))
        total = self.db.execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
        rows = list(self.db.execute(f"{sql} LIMIT ? OFFSET ?", (*args, limit, offset)))
        keys = sorted({(r["epg_key"] or r["epg_id"]) for r in rows if (r["epg_key"] or r["epg_id"])})
        progs = {}
        for i in range(0, len(keys), 400):
            chunk = keys[i:i + 400]
            for p in self.db.execute(
                    f"SELECT channel, start, stop, title, descr, icon, categ FROM epg "
                    f"WHERE channel IN ({','.join('?' * len(chunk))}) AND stop > ? AND start < ? "
                    "ORDER BY channel, start", (*chunk, start, end)):
                progs.setdefault(p["channel"], []).append(
                    {"start": p["start"], "stop": p["stop"], "title": p["title"], "desc": p["descr"],
                     "image": self.img(p["icon"], 480), "categ": p["categ"] or ""})
        favs = {r["id"] for r in self.db.execute("SELECT id FROM fav_channels")}
        out = []
        for r in rows:
            out.append({"id": r["id"], "num": r["bq_num"] if "bq_num" in r.keys() else r["num"],
                        "name": r["name"], "src": r["src"],
                        "logo": self.logo(r["logo"] or r["alt_logo"]), "fav": r["id"] in favs,
                        "archive": bool(r["archive"]), "archive_days": r["archive_days"] or 0,
                        "quality": _quality(r["orig_name"]), "orig_name": r["orig_name"], "orig_num": r["orig_num"],
                        "programmes": progs.get(r["epg_key"] or r["epg_id"], [])})
        return {"now": now(), "start": start, "hours": hours, "total": total, "channels": out}

    def channel(self, q):
        """Page d'une chaîne : description, programme en cours et suivant."""
        r = self.db.execute("SELECT * FROM live WHERE id=?", (to_int(q.get("id")),)).fetchone()
        if not r:
            raise ApiError(404, "chaîne inconnue")
        self._closed("live", r["id"], r["cat"])
        item = self._channels([r])[0]
        desc = self.db.execute("SELECT name FROM epg_chan c JOIN epg_map m ON m.src = c.src AND m.xid = c.xid "
                               "WHERE m.chan = ? LIMIT 1", (r["id"],)).fetchone()
        item["guide_name"] = desc["name"] if desc else ""
        cat = self.db.execute("SELECT name FROM categories WHERE kind='live' AND id=?", (r["cat"],)).fetchone()
        item["cat_name"] = cat["name"] if cat else ""
        # avec plusieurs abonnements, la page de la chaîne dit d'où elle vient
        if len(self.reg.items) > 1:
            p = self.db.execute("SELECT name FROM provider WHERE src=?", (r["src"],)).fetchone()
            item["provider"] = p["name"] if p else ""
        sql, args = self._live_sql(r["cat"])
        others = [c for c in self._channels(self.db.execute(f"{sql} LIMIT 14", args)) if c["id"] != r["id"]]
        item["others"] = others[:10]
        return item

    def epg(self, q):
        ch = self.db.execute("SELECT epg_id, epg_key FROM live WHERE id=?", (to_int(q.get("id")),)).fetchone()
        if not ch:
            raise ApiError(404, "chaîne inconnue")
        self._closed("live", to_int(q.get("id")))
        hours = min(48, max(1, to_int(q.get("hours"), 24)))
        back = min(12, max(0, to_int(q.get("back"))))
        rows = self.db.execute("SELECT start, stop, title, descr, icon, categ FROM epg "
                               "WHERE channel=? AND stop > ? AND start < ? ORDER BY start",
                               (ch["epg_key"] or ch["epg_id"], now() - back * 3600, now() + hours * 3600))
        return {"now": now(), "programmes": [{"start": r["start"], "stop": r["stop"], "title": r["title"],
                                              "desc": r["descr"], "image": self.img(r["icon"], 480),
                                              "categ": r["categ"] or ""} for r in rows]}

    def epg_info(self, q):
        """La fiche d'un programme du guide (film, série, émission) : TMDB, et TheTVDB pour les émissions si une
        clé est renseignée. {found: false} si rien de sûr n'est trouvé (titre exact seulement)."""
        title = (q.get("title") or "").strip()
        if not title:
            raise ApiError(400, "title est requis")
        card = progs.lookup(self.db, self.cfg, title, q.get("categ") or "", q.get("desc") or "")
        if not card:
            return {"found": False}
        out = dict(card, found=True)
        out["poster"] = self.img(card.get("poster"), 500) if card.get("poster") else ""
        out["backdrop"] = self.img(card.get("backdrop"), 1280) if card.get("backdrop") else ""
        return out

    def _paged(self, q, table, recent_col):
        cat = q.get("cat", "all")
        self._cat_closed("vod" if table == "vod" else "series", cat)
        limit = min(200, max(1, to_int(q.get("limit"), 60)))
        offset = max(0, to_int(q.get("offset")))
        sort = q.get("sort") or "recent"
        order = {"recent": f"{recent_col} DESC", "server": "pos IS NULL, pos, norm", "name": "norm", "name_desc": "norm DESC",
                 "year": "year IS NULL OR year = 0, year DESC, norm", "year_asc": "year IS NULL OR year = 0, year, norm",
                 "rating": "rating IS NULL, rating DESC, norm"}.get(sort, f"{recent_col} DESC")
        kind = "vod" if table == "vod" else "series"
        bid = bouquets.parse_id(cat)
        if bid is not None:
            if bouquets.kind_of(self.db, bid) != kind:
                raise ApiError(404, "bouquet inconnu")
            shut = lock.sql(kind, "t.cat")
            total = self.db.execute("SELECT COUNT(*) FROM bouquet_items i "
                                    f"JOIN {table} t ON t.id = i.chan WHERE i.bouquet = ? AND {shut}", (bid,)).fetchone()[0]
            # un bouquet personnel garde l'ordre choisi à la main, sauf si un autre tri est demandé
            border = "i.pos" if sort in ("recent", "server") else re.sub(r"\b(pos|norm|year|rating)\b", r"t.\1", order)
            rows = self.db.execute("SELECT t.* FROM bouquet_items i "
                                   f"JOIN {table} t ON t.id = i.chan WHERE i.bouquet = ? AND {shut} "
                                   f"ORDER BY {border} LIMIT ? OFFSET ?", (bid, limit, offset))
            return total, rows
        if cat in ("all", "recent"):
            # « Tous les films » / « Toutes les séries » : ce que vous avez choisi, pas tout le catalogue des
            # fournisseurs (remix 85) — les catégories cochées et vos bouquets (« Nouveautés », « Top 100 »…),
            # même quand leurs catégories d'origine ne sont pas cochées
            where = (f"WHERE ({visible(kind)} OR (id IN (SELECT i.chan FROM bouquet_items i "
                     f"JOIN bouquets b ON b.id = i.bouquet WHERE b.kind = '{kind}') AND {lock.sql(kind, 'cat')}))")
            args = ()
        elif q.get("admin") == "1":
            # Éditeur IPTV (« Ajouter des films ») : une catégorie masquée (non cochée) se parcourt aussi,
            # pour en reprendre des titres dans un bouquet ; le verrou parental reste
            where, args = f"WHERE cat = ? AND {lock.sql(kind, 'cat')}", (cat,)
        else:
            where, args = f"WHERE cat = ? AND {visible(kind)}", (cat,)
        total = self.db.execute(f"SELECT COUNT(*) FROM {table} {where}", args).fetchone()[0]
        rows = self.db.execute(f"SELECT * FROM {table} {where} ORDER BY {order} LIMIT ? OFFSET ?",
                               (*args, limit, offset))
        return total, rows

    def vod(self, q):
        total, rows = self._paged(q, "vod", "added")
        return {"total": total, "items": self._vod_items(rows)}

    def series_list(self, q):
        total, rows = self._paged(q, "series", "updated")
        return {"total": total, "items": self._series_items(rows)}

    def _tmdb_logo(self, kind, tmdb):
        """Logo transparent du titre sur TMDB (kind : movie ou tv), gardé en base ; '' s'il n'y en a pas.
        Un titre sans logo est redemandé au bout de 30 jours, une erreur au bout d'un jour."""
        if not tmdb:
            return ""
        t = now()
        r = self.db.execute("SELECT url, ts FROM tmdb_logo WHERE kind=? AND tmdb=?", (kind, tmdb)).fetchone()
        if r and (r["url"] or t - r["ts"] < 30 * 86400):
            return r["url"]
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            return ""
        try:
            url = tm.poster(medias.pick_logo(tm.images(kind, tmdb), tm.lang or "fr"))
            ts = t
        except Exception as e:                      # TMDB injoignable : on réessaiera demain
            log.info("logo TMDB %s %s : %s", kind, tmdb, e)
            url, ts = "", t - 29 * 86400
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO tmdb_logo(kind, tmdb, url, ts) VALUES (?,?,?,?)", (kind, tmdb, url, ts))
        return url

    def _tmdb_people(self, kind, tmdb):
        """(réalisation, distribution) d'un titre sur TMDB, gardés en base comme les logos."""
        if not tmdb:
            return "", ""
        t = now()
        r = self.db.execute("SELECT director, cast_, ts FROM tmdb_people WHERE kind=? AND tmdb=?", (kind, tmdb)).fetchone()
        if r and ((r["director"] or r["cast_"]) or t - r["ts"] < 30 * 86400):
            return r["director"] or "", r["cast_"] or ""
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            return "", ""
        try:
            direct, cast = medias._people(tm.movie(tmdb) if kind == "movie" else tm.tv(tmdb))
            ts = t
        except Exception as e:
            log.info("distribution TMDB %s %s : %s", kind, tmdb, e)
            direct, cast, ts = "", "", t - 29 * 86400
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO tmdb_people(kind, tmdb, director, cast_, ts) VALUES (?,?,?,?,?)",
                            (kind, tmdb, direct, cast, ts))
        return direct, cast

    VCODEC = {"hevc": "HEVC", "h265": "HEVC", "h264": "H.264", "avc": "H.264", "av1": "AV1", "vp9": "VP9",
              "mpeg4": "MPEG-4", "mpeg2video": "MPEG-2"}
    ACODEC = {"aac": "AAC", "ac3": "Dolby Digital", "eac3": "Dolby Digital+", "truehd": "Dolby TrueHD", "dts": "DTS",
              "mp3": "MP3", "flac": "FLAC", "opus": "Opus"}

    @classmethod
    def _quality(cls, width, height, vcodec, acodec):
        """Qualité réelle d'un fichier de la bibliothèque, pour la fiche : définition, codecs vidéo et son."""
        t = medias.tier(width, height)
        if not t:
            return None
        v, a = (vcodec or "").lower(), (acodec or "").lower()
        return {"tier": t, "label": medias.TIER_LABEL.get(t, ""), "width": to_int(width), "height": to_int(height),
                "video": cls.VCODEC.get(v, v.upper()), "audio": cls.ACODEC.get(a, a.upper())}

    def _tmdb_cast(self, kind, tmdb):
        """Distribution d'un titre sur TMDB avec photos, gardée 30 jours en base (comme les logos)."""
        if not tmdb:
            return []
        t = now()
        r = self.db.execute("SELECT json, ts FROM tmdb_cast WHERE kind=? AND tmdb=?", (kind, tmdb)).fetchone()
        if r and t - r["ts"] < 30 * 86400:
            return json.loads(r["json"] or "[]")
        tm = medias.Tmdb(self.cfg)
        if not tm.ready():
            return json.loads(r["json"] or "[]") if r else []
        try:
            cast, ts = medias.cast_list(tm.movie(tmdb) if kind == "movie" else tm.tv(tmdb), img=tm.img), t
        except Exception as e:
            log.info("distribution TMDB %s %s : %s", kind, tmdb, e)
            if r:
                return json.loads(r["json"] or "[]")
            cast, ts = [], t - 29 * 86400          # nouvel essai le lendemain
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO tmdb_cast(kind, tmdb, json, ts) VALUES (?,?,?,?)",
                            (kind, tmdb, json.dumps(cast, ensure_ascii=False), ts))
        return cast

    def _people_list(self, kind, tmdb, names):
        """Acteurs de la fiche : ceux de TMDB (photo et rôle), sinon les noms donnés par le fournisseur."""
        cast = self._tmdb_cast(kind, tmdb)
        if cast:
            return [{"name": c["name"], "role": c.get("role") or "",
                     "photo": self.img(c["photo"], 240) if c.get("photo") else ""} for c in cast]
        return [{"name": n.strip(), "role": "", "photo": ""} for n in (names or "").split(",") if n.strip()][:15]

    def _same_title(self, kind, item_id, name, year):
        """Le même titre ailleurs : chez un autre fournisseur, ou dans la médiathèque. Reconnu par son nom nettoyé
        (sans « FR | », année ni étiquettes) et son année (à un an près). Pour passer d'une copie à l'autre."""
        table = "vod" if kind == "vod" else "series"
        key = title_key(name)
        if len(key) < 2:
            return []
        y = year or year_of(name)
        # un nom à deux titres (« Wśród nocnej ciszy / Douce Nuit ») est cherché sous chacun d'eux
        keys = fusion._parts(name) | {key}
        rows, got = [], set()
        for k in keys:
            word = max(k.split(), key=len)     # tri rapide d'abord (le mot le plus long), le nettoyage ensuite
            for r in self.db.execute(f"SELECT * FROM {table} WHERE id != ? AND norm LIKE ? AND simp(norm) LIKE ? AND {lock.sql(table)} LIMIT 300",
                                     (item_id, "%" + word + "%", "%" + k + "%")):
                if r["id"] not in got:
                    got.add(r["id"])
                    rows.append(r)
        provs = {r["src"]: r["name"] for r in self.db.execute("SELECT src, name FROM provider")}
        ckind = "vod" if kind == "vod" else "series"
        cats = {r["id"]: r["name"] or r["orig_name"] or "" for r in
                self.db.execute("SELECT id, name, orig_name FROM categories WHERE kind=?", (ckind,))}
        out = []
        for r in rows:
            if not ((fusion._parts(r["name"]) | fusion._parts(r["orig_name"] or "") | {title_key(r["name"])}) & keys):
                continue
            y2 = (r["year"] if "year" in r.keys() else 0) or year_of(r["name"])
            if y and y2 and abs(y - y2) > 1:
                continue
            local = r["id"] >= medias.BASE
            q = ""
            if local and kind == "vod":
                v = medias.versions(self.db, r["id"])
                q = medias.TIER_LABEL.get(medias.tier(v[0]["width"], v[0]["height"]), "") if v else ""
            elif not local:
                q = _quality(r["orig_name"] or r["name"])
            tags = [] if local else [t for t in ("MULTI", "VFF", "VFQ", "VOSTFR", "VF") if re.search(r"\b%s\b" % t, (r["orig_name"] or r["name"]).upper())][:2]
            out.append({"kind": "movie" if kind == "vod" else "series", "id": r["id"], "name": r["name"],
                        "where": "Médiathèque" if local else (provs.get(r["src"]) or "Fournisseur"), "local": local,
                        "src": 0 if local else r["src"], "quality": q, "tags": tags,
                        # le nom du bouquet du fournisseur : il porte souvent la qualité (« 4K HDR », « FHD »…)
                        "bouquet": "" if local else cats.get(str(r["cat"]), ""),
                        "poster": self.img(r["poster"], 240) if r["poster"] else ""})
        out.sort(key=lambda o: (not o["local"], o["where"]))
        return out[:8]

    def _title_extras(self, kind, item_id, item, tmdb, local_logo=""):
        """Logo du titre et bande-annonce : ce qui est choisi à la main, sinon le fichier posé à côté,
        sinon TMDB."""
        over = custom.item_override(self.db, kind, item_id)
        logo = over.get("logo") or local_logo or self._tmdb_logo("movie" if kind == "vod" else "tv", tmdb)
        item["logo"] = self.img(logo, 800) if logo else ""
        if not item.get("director") and not item.get("cast"):
            item["director"], item["cast"] = self._tmdb_people("movie" if kind == "vod" else "tv", tmdb)
        item["people"] = self._people_list("movie" if kind == "vod" else "tv", tmdb, item.get("cast"))
        item["downloadable"] = item_id < medias.BASE and relay.have_ffmpeg() is not None
        row = self.db.execute(f"SELECT name, year FROM {'vod' if kind == 'vod' else 'series'} WHERE id=?", (item_id,)).fetchone()
        item["others"] = self._same_title(kind, item_id, row["name"], row["year"]) if row else []
        if item["others"] and item_id < medias.BASE:     # le bouquet de la copie affichée, pour comparer
            c = self.db.execute(f"SELECT c.name, c.orig_name FROM {'vod' if kind == 'vod' else 'series'} t "
                                "JOIN categories c ON c.kind = ? AND c.id = t.cat WHERE t.id = ?",
                                ("vod" if kind == "vod" else "series", item_id)).fetchone()
            item["bouquet"] = (c["name"] or c["orig_name"] or "") if c else ""
        if over.get("trailer"):
            item["trailer"] = _youtube_id(over["trailer"])

    def movie(self, q):
        mid = to_int(q.get("id"))
        v = self.db.execute("SELECT * FROM vod WHERE id=?", (mid,)).fetchone()
        if not v:
            raise ApiError(404, "film inconnu")
        self._closed("vod", mid, v["cat"])
        try:
            info = (self._info("vod", mid).get("info") or {})
        except ApiError as e:
            if e.status != 502:
                raise
            # le fournisseur ne répond pas : la fiche s'ouvre quand même (catalogue et TMDB), le film se lance
            info = {}
        # ce qui a été corrigé à la main passe devant la fiche du fournisseur
        backdrop = (v["backdrop"] or (info.get("backdrop_path") or [None])[0]
                    or info.get("cover_big") or v["poster"])
        item = self._vod_items([v])[0]
        plot, plot_manual = self._best_plot("vod", mid, v["name"], info.get("plot") or info.get("description") or "",
                                            to_int(info.get("tmdb_id") or info.get("tmdb")), wait=True)
        item.update({"plot": plot, "plot_manual": plot_manual, "edit_kind": "vod",
                     "src": 0 if mid >= medias.BASE else v["src"], "vtags": self._vtags(v),
                     "genre": info.get("genre") or "",
                     "year": (info.get("releasedate") or info.get("release_date") or "")[:4],
                     "duration": to_int(info.get("duration_secs")) or None,
                     "director": info.get("director") or "", "cast": info.get("cast") or info.get("actors") or "",
                     "backdrop": self.img(backdrop, 1920), "trailer": _youtube_id(info.get("youtube_trailer")),
                     "library": library.entry(self.db, "movie", mid)})
        if mid >= medias.BASE:
            vers = medias.versions(self.db, mid)
            pref = medias.preferred(self.db, mid)
            best = medias.pick_version(vers, to_int(q.get("maxh")), pref)
            item["versions"] = [{"id": v["id"], "label": medias.version_label(v), "tier": medias.tier(v["width"], v["height"]),
                                 "size": v["size"], "playable": bool(v["playable"]), "note": v["note"] or "",
                                 "audio": v["acodec"] or ""} for v in vers]
            item["version"] = best["id"] if best else 0
            if best:
                item["quality"] = self._quality(best["width"], best["height"], best["vcodec"], best["acodec"])
            item["version_pref"] = pref if any(v["id"] == pref for v in vers) else 0
            # bonus et bandes-annonces posés à côté (Kodi, Plex, Jellyfin), logo du titre
            ex = medias.extras(self.db, sorted({os.path.dirname(v["path"]) for v in vers}))
            item["extras"] = [{"id": e["id"], "title": e["title"], "kind": e["eptitle"], "duration": int(e["dur"] or 0) or None,
                               "playable": bool(e["playable"])} for e in ex]
            tr_ = next((e for e in ex if e["eptitle"] == "trailer" and e["playable"]), None)
            item["local_trailer"] = tr_["id"] if tr_ else 0
            logo = next((medias.local_logo(v["path"]) for v in vers if medias.local_logo(v["path"])), "")
            tmdb = next((v["tmdb"] for v in vers if v["tmdb"]), 0)
        else:
            logo, tmdb = "", to_int(info.get("tmdb_id") or info.get("tmdb"))
        self._title_extras("vod", mid, item, tmdb, logo)
        return item

    def movie_version(self, q, body):
        """La version qui démarre pour ce film ; file = 0 : la meilleure lisible (automatique)."""
        mid, fid = to_int(body.get("id")), to_int(body.get("file"))
        vers = medias.versions(self.db, mid)
        if not vers:
            raise ApiError(404, "film inconnu")
        if fid and not any(v["id"] == fid for v in vers):
            raise ApiError(400, "cette version n'appartient pas au film")
        medias.set_preferred(self.db, mid, fid)
        return {"ok": True, "version_pref": fid}

    def movie_version_label(self, q, body):
        """Nom donné à la main à une version (« Version 35 mm »…) ; vide : celui lu dans le nom du fichier."""
        fid = to_int(body.get("file"))
        if not self.db.execute("SELECT 1 FROM media_file WHERE id=? AND kind='movie'", (fid,)).fetchone():
            raise ApiError(404, "fichier inconnu")
        medias.set_label(self.db, fid, str(body.get("label") or ""))
        return {"ok": True}

    def series(self, q):
        sid = to_int(q.get("id"))
        s = self.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
        if not s:
            raise ApiError(404, "série inconnue")
        self._closed("series", sid, s["cat"])
        data = self._info("series", sid)
        flat_ids = [to_int(ep.get("id")) for ep in self._episodes_flat(data)]
        prog = self._progress_map("episode", flat_ids)
        seasons = []
        for n, eps in self._seasons(data):
            seasons.append({"season": n, "episodes": [
                {"id": to_int(ep.get("id")), "episode": to_int(ep.get("episode_num")), "title": library.episode_title(ep.get("title")),
                 "plot": (ep.get("info") or {}).get("plot") or "",
                 "duration": to_int((ep.get("info") or {}).get("duration_secs")) or None,
                 "thumb": self.img((ep.get("info") or {}).get("movie_image") or "", 480),
                 "ext": _ext(ep.get("container_extension")),
                 "progress": self._prog(prog.get(to_int(ep.get("id"))))} for ep in eps]})
        item = self._series_items([s])[0]
        sinfo = data.get("info") or {}
        plot, plot_manual = self._best_plot("series", sid, s["name"], s["orig_plot"] or sinfo.get("plot") or "",
                                            to_int(sinfo.get("tmdb") or sinfo.get("tmdb_id")), wait=True)
        item.update({"plot": plot, "plot_manual": plot_manual, "edit_kind": "series",
                     "src": 0 if sid >= medias.BASE else s["src"], "vtags": self._vtags(s),
                     "backdrop": self.img(s["backdrop"] or s["poster"], 1920),
                     "seasons": seasons, "resume": self._series_resume(sid),
                     "trailer": _youtube_id((data.get("info") or {}).get("youtube_trailer")),
                     "director": (data.get("info") or {}).get("director") or "",
                     "cast": (data.get("info") or {}).get("cast") or (data.get("info") or {}).get("actors") or "",
                     "library": library.entry(self.db, "series", sid)})
        if sid >= medias.BASE:
            # bonus de la série : dans son dossier, ou dans ceux des saisons
            show = self.db.execute("SELECT folder FROM media_show WHERE id=?", (sid - medias.BASE,)).fetchone()
            dirs = {os.path.dirname(r["path"]) for r in self.db.execute(
                "SELECT path FROM media_file WHERE kind='episode' AND show=?", (sid - medias.BASE,))}
            if show and show["folder"]:
                dirs.add(show["folder"])
            ex = medias.extras(self.db, sorted(dirs))
            item["extras"] = [{"id": e["id"], "title": e["title"], "kind": e["eptitle"], "duration": int(e["dur"] or 0) or None,
                               "playable": bool(e["playable"])} for e in ex]
            tr_ = next((e for e in ex if e["eptitle"] == "trailer" and e["playable"]), None)
            item["local_trailer"] = tr_["id"] if tr_ else 0
            # qualité : la définition la plus courante des épisodes (puis la plus haute à égalité)
            rows = self.db.execute("SELECT width, height, vcodec, acodec FROM media_file WHERE kind='episode' AND show=? AND playable=1",
                                   (sid - medias.BASE,)).fetchall()
            if rows:
                count = {}
                for r in rows:
                    k = medias.tier(r["width"], r["height"])
                    count[k] = count.get(k, 0) + 1
                top = max(count, key=lambda k: (count[k], k))
                r = next(r for r in rows if medias.tier(r["width"], r["height"]) == top)
                item["quality"] = self._quality(r["width"], r["height"], r["vcodec"], r["acodec"])
            tmdb = self.db.execute("SELECT tmdb FROM media_show WHERE id=?", (sid - medias.BASE,)).fetchone()
            tmdb = tmdb["tmdb"] if tmdb else 0
            logo = medias.local_logo(os.path.join(show["folder"], "x")) if show and show["folder"] else ""
        else:
            inf = data.get("info") or {}
            logo, tmdb = "", to_int(inf.get("tmdb_id") or inf.get("tmdb"))
        self._title_extras("series", sid, item, tmdb, logo)
        return item

    def search(self, q):
        term = norm(q.get("q", "")).strip()
        if len(term) < 2:
            return {"live": [], "progs": [], "vod": [], "series": []}
        like = "%" + term.replace("%", "").replace("_", "") + "%"
        start = term.replace("%", "").replace("_", "") + "%"
        loose = "%" + simp(term) + "%"         # « 28 jours » trouve aussi « 28.Jours.Plus.Tard »
        # visibles, ou rangés dans un de vos bouquets (même si la catégorie du fournisseur est masquée) ;
        # jamais les lignes de séparation des fournisseurs (« ▼--- |FR| V O D ---▼ », « ##### … »)
        mine = "id IN (SELECT chan FROM bouquet_items)"
        sep = ("name NOT LIKE '%---%' AND name NOT LIKE '%▼%' AND name NOT LIKE '%►%' AND name NOT LIKE '%###%'"
               " AND name NOT LIKE '%===%' AND name NOT LIKE '%***%' AND name NOT LIKE '%═%' AND name NOT LIKE '%~~%'"
               " AND name NOT LIKE '%●★%' AND name NOT LIKE '%★●%'")
        def q_(table, extra, order, limit):
            # vos titres passent devant ceux du fournisseur : la Bibliothèque, puis la médiathèque (dossiers).
            # Un titre de la Bibliothèque se trouve même si sa catégorie du fournisseur est masquée.
            if table == "live":
                own, first = mine, ""
            else:
                lib = "id IN (SELECT id FROM lib_item WHERE kind='%s')" % ("movie" if table == "vod" else "series")
                # vos fichiers (médiathèque) se trouvent toujours, même si « Mes films » est masqué dans les listes
                own = f"{mine} OR {lib} OR id >= {int(medias.BASE)}"
                first = f"({lib}) DESC, (id >= {int(medias.BASE)}) DESC, "
            return self.db.execute(f"SELECT * FROM {table} WHERE (norm LIKE ? OR simp(norm) LIKE ?) AND ({visible(table)} OR {own}) "
                                   f"AND {lock.sql(table)} AND {sep}"
                                   f" ORDER BY {first}(norm LIKE ?) DESC, {order} LIMIT {limit}", (like, loose, start))
        return {"live": self._channels(q_("live", "", "num, src", 20)),
                "progs": self._search_progs(like, loose, sep, mine),
                "vod": self._vod_items(q_("vod", "", "added DESC", 60)),
                "series": self._series_items(q_("series", "", "updated DESC", 60))}

    def _search_progs(self, like, loose, sep, mine, limit=40):
        """Programmes du guide dont le titre correspond (remix 93) : en cours et à venir (7 jours), puis ceux déjà
        passés qu'une chaîne avec replay garde encore. Chaque programme une fois, sur une de vos chaînes."""
        t = now()
        # les titres distincts du guide, simplifiés une fois pour toutes (quelques milliers pour des centaines de
        # milliers de programmes) : la recherche reste rapide à chaque lettre tapée
        cache = self.__dict__.setdefault("_epg_titles", {})
        if len(cache) > 300000:
            cache.clear()
        a, b = like.strip("%").lower(), loose.strip("%")
        hits = []
        for (title,) in self.db.execute("SELECT DISTINCT title FROM epg WHERE stop > ? AND start < ?",
                                        (t - 7 * 86400, t + 7 * 86400)):
            if not title:
                continue
            sv = cache.get(title)
            if sv is None:
                sv = cache[title] = simp(title)
            if (a and a in title.lower()) or (b and b in sv):
                hits.append(title)
                if len(hits) >= 300:
                    break
        if not hits:
            return []
        rows = []
        for i in range(0, len(hits), 300):
            chunk = hits[i:i + 300]
            rows += list(self.db.execute(
                f"SELECT channel, start, stop, title, descr, icon, categ FROM epg WHERE stop > ? AND start < ? "
                f"AND title IN ({','.join('?' * len(chunk))})", (t - 7 * 86400, t + 7 * 86400, *chunk)))
        rows.sort(key=lambda r: (r["stop"] <= t, r["start"]))
        rows = rows[:400]
        if not rows:
            return []
        keys = sorted({r["channel"] for r in rows})
        chans = {}
        for i in range(0, len(keys), 400):
            chunk = keys[i:i + 400]
            ph = ",".join("?" * len(chunk))
            # vos chaînes : d'un bouquet d'abord, puis les catégories cochées ; une seule par chaîne du guide
            for r in self.db.execute(
                    f"SELECT * FROM live WHERE COALESCE(NULLIF(epg_key, ''), epg_id) IN ({ph}) "
                    f"AND ({visible('live')} OR {mine}) AND {lock.sql('live')} AND {sep} "
                    f"ORDER BY ({mine}) DESC, archive DESC, num", chunk):
                k = r["epg_key"] or r["epg_id"]
                chans.setdefault(k, r)
        out, seen, objs = [], set(), {}
        for r in rows:
            ch = chans.get(r["channel"])
            if ch is None or (r["channel"], r["start"]) in seen:
                continue
            past = r["stop"] <= t
            if past and not (ch["archive"] and r["start"] >= t - (ch["archive_days"] or 0) * 86400):
                continue                      # passé, et pas (ou plus) en replay
            seen.add((r["channel"], r["start"]))
            out.append((r, ch))
            if len(out) >= limit:
                break
        for c in self._channels({ch["id"]: ch for _, ch in out}.values()):
            objs[c["id"]] = c
        return [{"start": r["start"], "stop": r["stop"], "title": r["title"], "desc": r["descr"],
                 "image": self.img(r["icon"], 480), "categ": r["categ"] or "", "channel": objs[ch["id"]],
                 "state": "past" if r["stop"] <= t else ("now" if r["start"] <= t else "next")}
                for r, ch in out if ch["id"] in objs]

    # ---------- code parental ----------
    # ---------- configuration (onglet Configuration de la page web) ----------
    def _admin(self, body):
        if not config_edit.admin_ok(self.db, body.get("admin")):
            raise ApiError(401, "mot de passe d'administration incorrect")

    def config_read(self, q, body):
        self._admin(body)
        out = config_edit.public(CONFIG_PATH)
        out.update({"admin": config_edit.has_admin(self.db), "writable": os.access(CONFIG_PATH, os.W_OK),
                    "path": CONFIG_PATH})
        return out

    def config_check(self, q, body):
        """Accès à la page : dit seulement s'il faut un mot de passe."""
        return {"admin": config_edit.has_admin(self.db)}

    def config_test(self, q, body):
        """Teste un abonnement avant d'enregistrer ; sans mot de passe saisi, on prend celui du fichier."""
        self._admin(body)
        return self._sub_test(body.get("xtream") or {})

    # ---------- ajout d'un abonnement depuis un téléphone, par code QR (remix 90) ----------
    PAIR_TTL = 20 * 60

    def _pairs(self):
        p = self.__dict__.setdefault("_pair_codes", {})
        for c in [c for c, v in p.items() if v["exp"] < time.time()]:
            del p[c]
        return p

    def pair_start(self, q, body):
        """Un code à usage unique (20 minutes) et le code QR de la page /ajout pour le téléphone."""
        import secrets
        pairs = self._pairs()
        if len(pairs) > 8:
            pairs.pop(min(pairs, key=lambda c: pairs[c]["exp"]))
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
        pairs[code] = {"exp": time.time() + self.PAIR_TTL, "state": "attente", "name": ""}
        host = (q.get("_host") or "").strip() or "%s:%s" % (q.get("_srv") or "127.0.0.1", self.cfg["server"]["port"])
        url = "http://%s/ajout?c=%s" % (host, code)
        tok = self.cfg["server"].get("token") or ""
        if tok:
            url += "&token=" + urllib.parse.quote(tok)
        return {"code": code, "url": url, "short": "http://%s/ajout" % host, "svg": qr.svg(url),
                "expires": int(pairs[code]["exp"])}

    def _pair(self, body, need_admin=True):
        code = str(body.get("c") or "").strip().upper()
        p = self._pairs().get(code)
        if not p:
            raise ApiError(403, "code expiré : affichez un nouveau code QR sur la TV ou la page de réglages")
        if need_admin and config_edit.has_admin(self.db):
            self._admin(body)
        return p

    def pair_status(self, q):
        code = str(q.get("c") or "").strip().upper()
        p = self._pairs().get(code)
        if p:
            return {"state": p["state"], "name": p["name"]}
        r = self.db.execute("SELECT v FROM meta WHERE k='pair_done'").fetchone()
        if r and r["v"].split("|")[0] == code:         # ajouté, puis le serveur a redémarré
            return {"state": "ajoute", "name": r["v"].split("|", 1)[1] if "|" in r["v"] else ""}
        return {"state": "expire", "name": ""}

    def pair_hello(self, q, body):
        """Le téléphone a ouvert la page : la TV le montre ; dit s'il faut le mot de passe d'administration."""
        p = self._pair(body, need_admin=False)
        if p["state"] == "attente":
            p["state"] = "ouvert"
        subs = config_edit.public(CONFIG_PATH)["xtream"]
        return {"admin": config_edit.has_admin(self.db),
                "subs": [x.get("nom") or "" for x in subs if not x.get("exemple")]}

    def pair_test(self, q, body):
        self._pair(body)
        e = dict(body.get("xtream") or {})
        e.pop("_was", None)
        return self._sub_test(e)

    def pair_add(self, q, body):
        """Ajoute l'abonnement à la configuration (les autres ne changent pas), puis redémarre et synchronise."""
        p = self._pair(body)
        e = dict(body.get("xtream") or {})
        e["_was"] = -1
        try:
            raw = config_edit.read_raw(CONFIG_PATH)
            before = raw.get("xtream") or []
            if isinstance(before, dict):
                before = [before]
            keep = [{"_was": i, "type": "m3u" if str(x.get("type") or "") == "m3u" else "xtream"}
                    for i, x in enumerate(before) if not common.is_example(x)]
            new = config_edit.merge(raw, {"xtream": keep + [e]})
            text = config_edit.dumps(new)
            config_edit.check(text, self.cfg["server"]["data_dir"])
            config_edit.write(CONFIG_PATH, text, self.cfg["server"]["data_dir"])
        except config_edit.ConfigError as ex:
            raise ApiError(400, str(ex))
        name = str(e.get("nom") or "").strip() or "Nouvel abonnement"
        code = str(body.get("c") or "").strip().upper()
        p["state"], p["name"] = "ajoute", name
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('pair_done', ?)", ("%s|%s" % (code, name),))
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('sync_on_start', '1')")
        log.info("abonnement « %s » ajouté depuis un téléphone (%s)", name, q.get("_ip"))
        restart_soon(2.5)
        return {"ok": True, "name": name}

    def _sub_test(self, e):
        if str(e.get("type") or "") == "m3u":            # liste M3U (remix 88) : on la lit et on compte
            url = str(e.get("m3u") or "").strip()
            if not url:
                before = config_edit.read_raw(CONFIG_PATH).get("xtream") or []
                j = to_int(e.get("_was"), -1)
                url = str(before[j].get("m3u") or "") if 0 <= j < len(before) else ""
            if not url:
                raise ApiError(400, "adresse de la liste nécessaire")
            if "://" not in url:
                url = "http://" + url
            try:
                info = m3u.M3u({"m3u": url, "id": "test"}, timeout=30).login()
            except XtreamError as ex:
                return {"ok": False, "error": str(ex)}
            return {"ok": True, "m3u": info["m3u"], "xtream": bool(m3u.is_xtream_link(url))}
        x = {"server": str(e.get("server") or "").strip().rstrip("/"), "username": str(e.get("username") or "").strip(),
             "password": str(e.get("password") or ""), "live_format": "ts"}
        if not x["password"]:
            before = config_edit.read_raw(CONFIG_PATH).get("xtream") or []
            j = to_int(e.get("_was"), -1)
            if 0 <= j < len(before):
                x["password"] = str(before[j].get("password") or "")
        if not x["server"] or not x["username"] or not x["password"]:
            raise ApiError(400, "adresse, identifiant et mot de passe nécessaires")
        if "://" not in x["server"]:
            x["server"] = "http://" + x["server"]
        try:
            info = xtream.Xtream(x, timeout=12).login()
        except xtream.XtreamError as e:
            return {"ok": False, "error": str(e)}
        u = info.get("user_info") or {}
        exp = to_int(u.get("exp_date"))
        return {"ok": True, "status": u.get("status") or "", "exp": exp or None,
                "max": to_int(u.get("max_connections")), "active": to_int(u.get("active_cons"))}

    def config_save(self, q, body):
        self._admin(body)
        try:
            raw = config_edit.read_raw(CONFIG_PATH)
            new = config_edit.merge(raw, body.get("config") or {})
            text = config_edit.dumps(new)
            config_edit.check(text, self.cfg["server"]["data_dir"])
            config_edit.write(CONFIG_PATH, text, self.cfg["server"]["data_dir"])
        except config_edit.ConfigError as e:
            raise ApiError(400, str(e))
        restart_soon()
        return {"ok": True, "restart": True}

    # ---------- sauvegarde et restauration (remix 87) ----------
    def backup_export(self, q, body):
        """Le fichier de sauvegarde, en base64 (la page le propose au téléchargement)."""
        self._admin(body)
        raw, counts = sauvegarde.export(self.db, caches=body.get("caches", True) is not False)
        log.info("sauvegarde : %d octets (%s)", len(raw), ", ".join("%s %d" % kv for kv in counts.items() if kv[1]))
        return {"name": "luciole-sauvegarde-%s.luciole" % time.strftime("%Y-%m-%d"), "size": len(raw),
                "data": sauvegarde.encode(raw)}

    def backup_restore(self, q, body):
        """{data: base64} : sans « confirm », ce que contient le fichier ; avec, la restauration."""
        self._admin(body)
        try:
            data = sauvegarde.read(sauvegarde.decode(body.get("data")))
        except ValueError as e:
            raise ApiError(400, str(e))
        info = sauvegarde.check(self.db, data)
        if not body.get("confirm"):
            return info
        done = sauvegarde.restore(self.db, data)
        log.info("restauration d'une sauvegarde du %s : %s", time.strftime("%d/%m/%Y %H:%M", time.localtime(info["created"] or 0)),
                 ", ".join("%s %d" % kv for kv in done.items() if kv[1]))
        # tout ce qui découle des choix : catégories cochées, noms, affiches, bouquets fusionnés, bibliothèque
        filters.apply(self.db, self.cfg)
        custom.apply(self.db)
        self._hl_cache = None

        def after():
            try:
                fusion.rebuild_all(self.db, log)
            except Exception:
                log.exception("restauration : bouquets fusionnés")
            try:
                self.medias_scan({}, {})
            except Exception:
                log.exception("restauration : bibliothèque")
            if posters.enabled(self.db):
                self._poster_worker()
        threading.Thread(target=after, name="restauration", daemon=True).start()
        return dict(info, restored=done)

    def config_admin(self, q, body):
        """{admin: actuel, new: nouveau ou "" pour retirer}"""
        self._admin(body)
        try:
            config_edit.set_admin(self.db, str(body.get("new") or ""))
        except config_edit.ConfigError as e:
            raise ApiError(400, str(e))
        return {"ok": True, "admin": config_edit.has_admin(self.db)}

    def lock_status(self, q):
        return {"pin": lock.has_pin(self.db), "open": lock.is_open(),
                "locked": {k: sorted(lock.refs(self.db, k)) for k in ("live", "vod", "series")}}

    def lock_unlock(self, q, body):
        tok = lock.unlock(self.db, str(body.get("pin") or ""))
        if not tok:
            raise ApiError(403, "code incorrect")
        return {"token": tok}

    def lock_close(self, q, body):
        lock.forget(str(body.get("token") or ""))
        return {"ok": True}

    def _need_pin(self, body):
        """Changer les verrous ou le code demande le code actuel, s'il y en a un."""
        if lock.has_pin(self.db) and not lock.check_pin(self.db, str(body.get("current") or "")):
            raise ApiError(403, "code actuel incorrect")

    def lock_pin(self, q, body):
        """{pin, current} : nouveau code (4 à 8 chiffres) ; pin vide retire le code et tous les verrous."""
        self._need_pin(body)
        pin = str(body.get("pin") or "")
        if pin and not lock.valid_pin(pin):
            raise ApiError(400, "le code doit compter 4 à 8 chiffres")
        lock.set_pin(self.db, pin)
        return {"pin": bool(pin)}

    def lock_set(self, q, body):
        """{kind, id, on, current} : id d'une catégorie du fournisseur, ou « b12 » pour un bouquet personnel."""
        if not lock.has_pin(self.db):
            raise ApiError(400, "choisissez d'abord un code parental")
        self._need_pin(body)
        kind, ref = body.get("kind"), str(body.get("id") or "")
        if kind not in ("live", "vod", "series") or not ref:
            raise ApiError(400, "kind et id attendus")
        lock.set_locked(self.db, kind, ref, bool(body.get("on")))
        return {"ok": True, "locked": sorted(lock.refs(self.db, kind))}

    def _cat_closed(self, kind, cat):
        """Ouvrir un bouquet verrouillé demande le code (423) au lieu d'une liste vide."""
        if not lock.is_open() and str(cat) in lock.refs(self.db, kind):
            raise ApiError(423, "verrouillé par le code parental")

    def _closed(self, kind, item_id, cat=None):
        """423 : ce titre est fermé par le code parental (le téléviseur demande alors le code)."""
        if lock.blocked(self.db, kind, item_id, cat):
            raise ApiError(423, "verrouillé par le code parental")

    # ---------- remix 109 : la TV passe en lecteur simple, sans serveur ----------
    def standalone_export(self, q):
        """Ce que la TV garde pour lire sans serveur : les abonnements (adresse et identifiants, comme dans la
        configuration), les sources de secours et les chaînes favorites. Jamais écrit dans le journal."""
        subs = []
        for p in self.reg.items:
            d = {"src": p["src"], "name": p.get("nom") or "", "letter": p.get("letter") or "", "color": p.get("color") or "",
                 "type": "m3u" if p.get("type") == "m3u" else "xtream"}
            if d["type"] == "m3u":
                d["m3u"] = p.get("m3u") or ""
            else:
                d.update(server=p.get("server") or "", user=p.get("username") or "", password=p.get("password") or "",
                         live_format=p.get("live_format") or "ts")
            subs.append(d)
        backs = {}
        for r in self.db.execute("SELECT chan, alt FROM chan_backup ORDER BY chan, pos"):
            backs.setdefault(str(r["chan"]), []).append(r["alt"])
        favs = [r["id"] for r in self.db.execute("SELECT id FROM fav_channels ORDER BY pos")]
        log.info("lecteur sans serveur : la TV a copié %d abonnement(s)", len(subs))
        return {"subs": subs, "backups": backs, "favs": favs}

    # ---------- remix 108 : qui lit quoi, sur quel abonnement (avec deux abonnements ou plus) ----------
    _viewers = {}                 # adresse de l'appareil -> (abonnement, fin, ce qu'il lit)
    _vlock = threading.Lock()

    def _multi(self):
        return len(self.reg.items) > 1

    def _viewer_set(self, ip, src, secs, what=""):
        if not ip or src in (None, 0, "manual"):
            return
        with self._vlock:
            self._viewers[ip] = (src, time.time() + secs, what)

    def _viewer_drop(self, ip, src=None):
        with self._vlock:
            v = self._viewers.get(ip)
            if v and (src is None or v[0] == src):
                del self._viewers[ip]

    def _src_cap(self, src):
        r = self.db.execute("SELECT info FROM provider WHERE src=?", (src,)).fetchone()
        try:
            mx = to_int(((json.loads(r["info"]) if r and r["info"] else {}).get("user_info") or {}).get("max_connections"))
        except ValueError:
            mx = 0
        return mx or 1

    def _src_users(self, src, me):
        """Ce qui occupe l'abonnement, sans compter l'appareil qui demande : [« enregistrement… », « lecture… »]."""
        out = []
        for rid, p in list(self.dl.rec_procs.items()):
            if p[0].poll() is None and p[3] == src:
                r = self.db.execute("SELECT title FROM recording WHERE id=?", (rid,)).fetchone()
                out.append("enregistrement de « %s »" % (r["title"] if r else "un programme"))
        t = time.time()
        with self._vlock:
            for ip, (vsrc, until, what) in list(self._viewers.items()):
                if until < t:
                    del self._viewers[ip]
                elif vsrc == src and ip != me:
                    out.append("lecture sur un autre appareil" + (" (%s)" % what if what else ""))
        return out

    def _busy_for(self, me):
        """Abonnements pleins pour cet appareil (deux abonnements ou plus seulement) : {abonnement: raison}."""
        if not self._multi():
            return {}
        out = {}
        for src in [r["src"] for r in self.db.execute("SELECT src FROM provider")]:
            users = self._src_users(src, me)
            if users and len(users) >= self._src_cap(src):
                out[src] = users
        return out

    def _no_source(self, busy):
        names = {r["src"]: r["name"] for r in self.db.execute("SELECT src, name FROM provider")}
        parts = []
        for s_, users in sorted(busy.items()):
            recs = [u for u in users if u.startswith("enregistrement")]
            plays = [u for u in users if not u.startswith("enregistrement")]
            bits = recs[:]
            if len(plays) == 1:
                bits.append(plays[0])
            elif plays:
                bits.append("%d lectures sur d'autres appareils" % len(plays))
            parts.append("« %s » : %s" % (names.get(s_) or "abonnement %s" % s_, ", ".join(bits)))
        return "Aucune source disponible. " + " ; ".join(parts) + "."

    def _twin(self, q, busy):
        """Film ou épisode : la même chose chez un abonnement libre (ou dans la médiathèque), sinon None."""
        kind, item_id = q.get("kind"), to_int(q.get("id"))
        if kind == "movie":
            r = self.db.execute("SELECT name, year FROM vod WHERE id=?", (item_id,)).fetchone()
            if not r:
                return None
            for o in self._same_title("vod", item_id, r["name"], r["year"]):
                if o["local"] or o["src"] not in busy:
                    return dict(q, id=str(o["id"]), version="")
            return None
        if kind == "episode":
            sid = to_int(q.get("series"))
            r = self.db.execute("SELECT name, year FROM series WHERE id=?", (sid,)).fetchone()
            if not r:
                return None
            try:
                eps = (self._info("series", sid) or {}).get("episodes") or {}
            except ApiError:
                return None
            me = next(((to_int(e.get("season") or sn), to_int(e.get("episode_num")))
                       for sn, lst in eps.items() for e in lst if to_int(e.get("id")) == item_id), None)
            if not me:
                return None
            for o in self._same_title("series", sid, r["name"], r["year"]):
                if not (o["local"] or o["src"] not in busy):
                    continue
                try:
                    oe = (self._info("series", o["id"]) or {}).get("episodes") or {}
                except ApiError:
                    continue
                for sn, lst in oe.items():
                    for e in lst:
                        if (to_int(e.get("season") or sn), to_int(e.get("episode_num"))) == me:
                            return dict(q, id=str(to_int(e.get("id"))), series=str(o["id"]),
                                        ext=e.get("container_extension") or q.get("ext") or "")
            return None
        return None

    def play(self, q):
        kind = q.get("kind")
        me = q.get("_ip") or ""
        busy_now = {} if q.get("_dl") else self._busy_for(me)
        if kind in ("movie", "episode") and busy_now and to_int(q.get("id")) < medias.BASE \
                and self._relay_src(kind, to_int(q.get("id"))) in busy_now:
            # remix 108 : l'abonnement de ce titre est pris par un autre appareil (ou un enregistrement) : la
            # même chose chez l'autre abonnement, sans rien demander
            alt = self._twin(q, busy_now)
            if not alt:
                src0 = self._relay_src(kind, to_int(q.get("id")))
                pname = self.db.execute("SELECT name FROM provider WHERE src=?", (src0,)).fetchone()
                raise ApiError(409, ("Aucune source disponible : ce titre n'est que chez « %s », déjà utilisé (%s)."
                                     % (pname["name"] if pname else "l'abonnement", ", ".join(busy_now[src0])))
                               if len(busy_now) == 1 else self._no_source(busy_now))
            log.info("%s %s : abonnement occupé, lu sur %s", kind, q.get("id"), alt["id"])
            q = alt
        if kind == "live" and not q.get("_dl"):
            # la chaîne s'enregistre en ce moment : on la regarde depuis l'enregistrement (aucune seconde connexion)
            rid, part = self.dl.live_rec(to_int(q.get("id")))
            busy = {}
            if not rid:
                # remix 99 : la même chaîne sous un autre numéro (chez l'autre abonnement, dans un bouquet, en
                # source de secours) compte aussi ; et un abonnement pris par un enregistrement est noté
                rid, busy = self._rec_match(to_int(q.get("id")))
            # remix 108 : les abonnements pris par un autre appareil comptent aussi (deux abonnements ou plus)
            for bs in busy_now:
                busy.setdefault(bs, self._no_source(busy_now))
            main = to_int(q.get("id"))
            skip = {to_int(x) for x in (q.get("skip") or "").split(",") if x}
            beside = None
            if rid:
                # remix 103 : un autre abonnement a la chaîne en source de secours ? la TV la regarde en direct
                # dessus pendant que l'abonnement de l'enregistrement enregistre (deux fournisseurs, deux connexions)
                rsrc = self.dl.rec_src_of(rid)
                beside = [c for c in backups.order(self.db, main, skip)
                          if rsrc is not None and self._relay_src("live", c) not in (rsrc, None)
                          and not self._src_full(self._relay_src("live", c))
                          and self._relay_src("live", c) not in busy_now]
            if rid and not beside:
                self._play(dict(q, _probe="1"))          # « Chaînes récentes », verrous
                log.info("chaîne %s regardée depuis l'enregistrement %s", q.get("id"), rid)
                return {"url": "/rec/live/%d.ts" % rid, "local": True, "playable": True, "recording": rid, "start": 0}
            # sources de secours : la première fiable, sans celles que la TV a déjà essayées (skip)
            alts = backups.alternates(self.db, main)
            info = None
            if beside:
                log.info("chaîne %s : enregistrée sur un abonnement, regardée en direct sur un autre", main)
                skip = skip | {c for c in [main] + alts if c not in beside}
            if busy and self._relay_src("live", main) in busy:
                # l'abonnement de cette chaîne enregistre autre chose : une source sur un abonnement libre, sinon
                # un message clair (au lieu de six essais qui ne peuvent pas réussir)
                free = [c for c in backups.order(self.db, main, skip) if self._relay_src("live", c) not in busy]
                if not free:
                    raise ApiError(409, self._no_source(busy_now) if busy_now else busy[self._relay_src("live", main)])
                alts = alts or [c for c in free if c != main]
                skip = skip | {c for c in [main] + backups.alternates(self.db, main) if c not in free}
            if alts or skip:
                todo = backups.order(self.db, main, skip)
                if not todo:
                    raise ApiError(503, "toutes les sources de cette chaîne ont échoué")
                if busy_now:
                    # coupure sur la TV : elle ne prend pas l'abonnement d'un autre appareil ; une autre qualité
                    # du même abonnement (source de secours), sinon on s'arrête avec un message
                    todo = [c for c in todo if self._relay_src("live", c) not in busy_now]
                    if not todo:
                        raise ApiError(409, self._no_source(busy_now))
                pick = todo[0]
                allsrc = [main] + alts
                info = dict(backups.describe(self.db, [pick])[0], index=allsrc.index(pick) if pick in allsrc else 0,
                            total=len(allsrc), backup=pick != main, left=len(todo) - 1)
                if pick != main:
                    log.info("chaîne %s : lecture sur la source de secours %s (%s)", main, pick, info.get("provider"))
                q = dict(q, id=str(pick), _main=main)
            src = self._relay_src("live", to_int(q.get("id")))
            # seulement après la fin d'un enregistrement : le fournisseur ferme encore sa connexion.
            # (remix 34 attendait aussi après chaque zapping de la TV, jusqu'à 15 s : chaînes lentes à s'ouvrir)
            if self.dl.busy.rec_just_ended(src):
                self.wait_slot(src, 15)
            d = self._play(q)
            if info:
                d["source"] = info
                d["sources"] = len(alts) + 1
        else:
            d = self._play(q)
        if not q.get("_dl") and not d.get("local") and kind in ("live", "movie", "episode", "replay"):
            # une lecture réclame l'abonnement : un téléchargement sur le même abonnement s'efface
            src = self._relay_src(kind, to_int(q.get("id")))
            self.dl.claim(src)
            d["beat"] = str(src)
            if self._multi():
                self._viewer_set(me, src, 45 if q.get("preview") else downloads.BEAT, self._what(kind, q))
        return d

    def _what(self, kind, q):
        """Ce qu'un appareil lit, pour le message « aucune source disponible »."""
        try:
            if kind in ("live", "replay"):
                r = self.db.execute("SELECT name FROM live WHERE id=?", (to_int(q.get("_main") or q.get("id")),)).fetchone()
            elif kind == "movie":
                r = self.db.execute("SELECT name FROM vod WHERE id=?", (to_int(q.get("id")),)).fetchone()
            else:
                r = self.db.execute("SELECT name FROM series WHERE id=?", (to_int(q.get("series")),)).fetchone()
            return r["name"] if r else ""
        except Exception:
            return ""

    def _rec_watching(self, chan):
        """Un enregistrement de cette chaîne tourne ou démarre (remix 105)."""
        if chan in list(self.dl._rec_chan.values()):
            return True
        return bool(self._rec_match(chan)[0])

    def _src_full(self, src):
        """Toutes les connexions de cet abonnement sont prises par des enregistrements (inconnu : 1)."""
        n = sum(1 for rid, p in list(self.dl.rec_procs.items()) if p[0].poll() is None and p[3] == src)
        if not n:
            return False
        r = self.db.execute("SELECT info FROM provider WHERE src=?", (src,)).fetchone()
        try:
            mx = to_int(((json.loads(r["info"]) if r and r["info"] else {}).get("user_info") or {}).get("max_connections"))
        except ValueError:
            mx = 0
        return n >= (mx or 1)

    def _rec_match(self, chan):
        """Un enregistrement en direct de cette chaîne sous un autre numéro : même nom de chaîne (sans pays ni
        qualité), ou reliée comme source de secours. Renvoie (id de l'enregistrement ou None, abonnements pris
        par un enregistrement : {abonnement: message})."""
        running = [(rid, self.dl._rec_chan.get(rid), p[3]) for rid, p in list(self.dl.rec_procs.items())
                   if p[0].poll() is None]
        if not running:
            return None, {}
        me = self.db.execute("SELECT name, orig_name FROM live WHERE id=?", (chan,)).fetchone()
        mine = {backups.key(me["orig_name"] or me["name"]), backups.key(me["name"])} if me else set()
        mine.discard("")
        linked = set(backups.alternates(self.db, chan)) | {r["chan"] for r in self.db.execute(
            "SELECT chan FROM chan_backup WHERE alt=?", (chan,))}
        busy, per_src = {}, {}
        for _, _, src in running:
            per_src[src] = per_src.get(src, 0) + 1

        def full(src):
            """Toutes les connexions de l'abonnement sont prises par des enregistrements (inconnu : 1)."""
            r = self.db.execute("SELECT info FROM provider WHERE src=?", (src,)).fetchone()
            try:
                mx = to_int(((json.loads(r["info"]) if r and r["info"] else {}).get("user_info") or {}).get("max_connections"))
            except ValueError:
                mx = 0
            return per_src.get(src, 0) >= (mx or 1)
        for rid, rchan, src in running:
            r = self.db.execute("SELECT name, orig_name FROM live WHERE id=?", (rchan,)).fetchone()
            keys = {backups.key(r["orig_name"] or r["name"]), backups.key(r["name"])} if r else set()
            if rchan in linked or (mine & keys):
                return rid, {}
            if not full(src):
                continue
            rec = self.db.execute("SELECT title, chan_name, stop, after FROM recording WHERE id=?", (rid,)).fetchone()
            pname = self.db.execute("SELECT name FROM provider WHERE src=?", (src,)).fetchone()
            busy[src] = ("« %s » enregistre « %s » sur %s jusqu'à %s, et n'accepte qu'une connexion à la fois. "
                         "Regardez une chaîne d'un autre abonnement, ou arrêtez l'enregistrement." % (
                             pname["name"] if pname else "L'abonnement", rec["title"] if rec else "un programme",
                             rec["chan_name"] if rec else "une autre chaîne",
                             time.strftime("%H:%M", time.localtime((rec["stop"] + (rec["after"] or 0)) if rec else now()))))
        return None, busy

    # ---------- gestionnaire de fichiers (page /fichiers, sans lien dans le menu, protégée par un code) ----------
    def files_state(self, q):
        ok = False
        try:
            self.files.check(q.get("_ftok")); ok = True
        except ApiError:
            pass
        return {"has_code": self.files.has_code(), "ok": ok}

    def files_setcode(self, q, body):
        return {"token": self.files.set_code(body.get("code"), q.get("_ftok"))}

    def files_login(self, q, body):
        return {"token": self.files.login(body.get("code"))}

    def files_roots(self, q):
        self.files.check(q.get("_ftok"))
        return {"roots": [{k: r[k] for k in ("id", "label", "kind", "ro")} for r in self.files.roots()]}

    def files_list(self, q):
        self.files.check(q.get("_ftok"))
        d = self.files.listing(q.get("root"), q.get("path"))
        # pastille « infos TMDB » des dossiers de films et de séries (remix 86)
        r, full, rel = self.files.resolve(q.get("root"), q.get("path"))
        for it in d["items"]:
            if it["dir"]:
                it["tmdb"] = scrape.state(os.path.join(full, it["name"]))
        return d

    def _group_dirs(self, src, names=None):
        """Les dossiers de films et de séries directement dans le dossier ouvert (ou ceux de « names »)."""
        r, full, rel = self.files.resolve(src.get("root"), src.get("path"))
        if not os.path.isdir(full):
            raise ApiError(400, "ce n'est pas un dossier")
        out = []
        for it in self.files.listing(src.get("root"), src.get("path"))["items"]:
            if not it["dir"] or (names is not None and it["name"] not in names):
                continue
            p = os.path.join(full, it["name"])
            if scrape.state(p) is not None:
                out.append(((rel + "/" if rel else "") + it["name"], p))
        return r, out

    def files_scrape_group(self, q, body):
        """Infos TMDB en groupe. Sans « items » : la recherche de chaque dossier (aperçu, tâche) ;
        avec « items » [{name, kind, id}] : l'écriture des dossiers cochés (tâche)."""
        self.files.check(q.get("_ftok"))
        try:
            if body.get("items") is None:
                r, dirs = self._group_dirs(body)
                if body.get("only_todo", True):
                    dirs = [(a, b) for a, b in dirs if scrape.state(b) == "todo"]
                return self.scraper.group_search(dirs)
            want = {}
            for it in body.get("items") or []:
                if it.get("kind") in ("movie", "tv") and to_int(it.get("id")):
                    want[str(it.get("name"))] = (it["kind"], to_int(it["id"]))
            r, dirs = self._group_dirs(body, set(want))
            self.files._writable(r)
            todo = [(a, b) + want[os.path.basename(a)] for a, b in dirs]
            log.info("fichiers : infos TMDB en groupe, %d dossier(s) dans %s/%s", len(todo), body.get("root"), body.get("path") or "")
            return self.scraper.group_apply(todo)
        except RuntimeError as e:
            raise ApiError(502, str(e))

    def files_bulk(self, q, body):
        """Renommage en groupe : sans « items », l'aperçu ; avec, l'application des lignes cochées."""
        self.files.check(q.get("_ftok"))
        if body.get("items") is not None:
            r = self.files.bulk_apply(body.get("root"), body.get("items"))
            log.info("fichiers : renommage en groupe dans %s/%s : %d renommés, %d erreurs", body.get("root"), body.get("path") or "",
                     r["renamed"], len(r["errors"]))
            return r
        return self.files.bulk_preview(body.get("root"), body.get("path"), body)

    def files_info(self, q):
        """Infos techniques d'une vidéo (ffprobe lit l'en-tête du fichier)."""
        self.files.check(q.get("_ftok"))
        path = self.files.file_path(q.get("root"), q.get("path"))
        try:
            r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
                               capture_output=True, timeout=40)
            info = json.loads(r.stdout or b"{}")
        except (OSError, subprocess.TimeoutExpired, ValueError) as e:
            raise ApiError(500, "ffprobe n'a pas pu lire ce fichier : %s" % e)
        if not info.get("streams"):
            raise ApiError(400, "ffprobe ne reconnaît pas ce fichier comme une vidéo")
        f = info.get("format") or {}
        tags = lambda x: {k.lower(): v for k, v in (x.get("tags") or {}).items()}

        def fps(v):
            try:
                a, b = (v or "0/1").split("/")
                return round(int(a) / int(b), 3) if int(b) else 0
            except ValueError:
                return 0
        out = {"name": os.path.basename(path), "size": to_int(f.get("size")) or os.path.getsize(path),
               "duration": float(f.get("duration") or 0), "bitrate": to_int(f.get("bit_rate")),
               "format": f.get("format_long_name") or f.get("format_name") or "", "title": tags(f).get("title", ""),
               "video": [], "audio": [], "subs": [], "chapters": 0}
        for st in info["streams"]:
            t, ct = tags(st), st.get("codec_type")
            disp = st.get("disposition") or {}
            if ct == "video" and not disp.get("attached_pic"):
                trc = st.get("color_transfer") or ""
                hdr = "Dolby Vision" if any((sd.get("side_data_type") or "").startswith("DOVI") for sd in st.get("side_data_list") or []) else \
                      "HDR10" if trc == "smpte2084" else "HLG" if trc == "arib-std-b67" else ""
                out["video"].append({"codec": (st.get("codec_name") or "").upper(), "profile": st.get("profile") or "",
                                     "width": st.get("width"), "height": st.get("height"), "fps": fps(st.get("avg_frame_rate") or st.get("r_frame_rate")),
                                     "pix": st.get("pix_fmt") or "", "hdr": hdr, "bitrate": to_int(st.get("bit_rate")) or to_int(t.get("bps")),
                                     "dar": st.get("display_aspect_ratio") or ""})
            elif ct == "audio":
                out["audio"].append({"codec": (st.get("codec_name") or "").upper(), "profile": st.get("profile") or "",
                                     "channels": st.get("channels") or 0, "layout": st.get("channel_layout") or "",
                                     "lang": t.get("language", ""), "title": t.get("title", ""), "rate": to_int(st.get("sample_rate")),
                                     "bitrate": to_int(st.get("bit_rate")) or to_int(t.get("bps")), "default": bool(disp.get("default"))})
            elif ct == "subtitle":
                out["subs"].append({"codec": st.get("codec_name") or "", "lang": t.get("language", ""), "title": t.get("title", ""),
                                    "forced": bool(disp.get("forced")), "default": bool(disp.get("default"))})
        return out

    def _scrape_dir(self, q, body=None):
        src = body if body is not None else q
        self.files.check(q.get("_ftok"))
        r, full, rel = self.files.resolve(src.get("root"), src.get("path"))
        if not os.path.isdir(full):
            raise ApiError(400, "choisissez le dossier du film ou de la série")
        if body is not None:
            self.files._writable(r)
        return full

    def files_scrape_search(self, q):
        full = self._scrape_dir(q)
        try:
            return self.scraper.search(full, q.get("kind"), (q.get("q") or "").strip() or None)
        except (RuntimeError, medias.TmdbError) as e:
            raise ApiError(502, str(e))

    def files_scrape(self, q, body):
        full = self._scrape_dir(q, body)
        kind = body.get("kind")
        if kind not in ("movie", "tv") or not to_int(body.get("id")):
            raise ApiError(400, "choisissez le titre sur TMDB")
        opts = {k: body[k] for k in ("poster", "fanart", "logo", "nfo", "seasons", "episodes") if k in body}
        for k in ("poster", "fanart", "logo"):
            if k in opts and opts[k] not in ("", None) and not re.fullmatch(r"/[A-Za-z0-9_.-]+\.(jpg|png|svg|webp)", str(opts[k])):
                raise ApiError(400, "image TMDB invalide")
        job = self.scraper.start(full, kind, to_int(body.get("id")), opts)
        log.info("fichiers : infos TMDB %s %s → %s/%s", kind, body.get("id"), body.get("root"), body.get("path"))
        return job

    def files_scrape_images(self, q):
        self.files.check(q.get("_ftok"))
        if q.get("kind") not in ("movie", "tv") or not to_int(q.get("id")):
            raise ApiError(400, "titre TMDB manquant")
        try:
            return self.scraper.images(q.get("kind"), to_int(q.get("id")))
        except (RuntimeError, medias.TmdbError) as e:
            raise ApiError(502, str(e))

    def files_scrape_status(self, q):
        self.files.check(q.get("_ftok"))
        j = self.scraper.jobs.get(q.get("job") or "")
        if not j:
            raise ApiError(404, "tâche inconnue")
        return j

    def files_op(self, q, body):
        self.files.check(q.get("_ftok"))
        op, rid, rel = body.get("op"), body.get("root"), body.get("path")
        try:
            if op == "mkdir":
                r = self.files.mkdir(rid, rel, body.get("name"))
            elif op == "rename":
                r = self.files.rename(rid, rel, body.get("name"))
            elif op == "move":
                r = self.files.move(rid, rel, body.get("to_root"), body.get("to_path"))
            elif op == "delete":
                r = self.files.delete(rid, rel)
            else:
                raise ApiError(400, "action inconnue")
        except OSError as e:
            raise ApiError(500, "le système a refusé : %s" % (e.strerror or e))
        log.info("fichiers : %s %s/%s%s", op, rid, rel, (" -> " + str(body.get("name") or body.get("to_path") or "")) if op in ("rename", "move") else "")
        return r

    # ---------- sources de secours d'une chaîne ----------
    def live_sources(self, q):
        cid = to_int(q.get("id"))
        if not self.db.execute("SELECT 1 FROM live WHERE id=?", (cid,)).fetchone():
            raise ApiError(404, "chaîne inconnue")
        return {"main": backups.describe(self.db, [cid])[0], "sources": backups.describe(self.db, backups.alternates(self.db, cid)),
                "suggest": backups.suggest(self.db, cid), "fails_day": backups.FAILS_DAY}

    def live_sources_set(self, q, body):
        cid = to_int(body.get("id"))
        if not self.db.execute("SELECT 1 FROM live WHERE id=?", (cid,)).fetchone():
            raise ApiError(404, "chaîne inconnue")
        alts = backups.set_alternates(self.db, cid, body.get("alts") or [])
        return {"ok": True, "sources": backups.describe(self.db, alts)}

    def live_fail(self, q, body):
        """La TV a quitté une source (coupure, image figée) : notée pour l'ordre des prochains démarrages."""
        cid, main = to_int(body.get("id")), to_int(body.get("main"))
        if cid and self._rec_watching(main or cid):
            # la TV lisait l'enregistrement en cours (ou il démarrait) : ce n'est pas la source qui a coupé
            log.info("chaîne %s : coupure pendant un enregistrement, source %s non pénalisée", main or cid, cid)
            return {"ok": True}
        if cid:
            backups.note_fail(self.db, cid)
            log.info("chaîne %s : coupure sur la source %s (%s)", main or cid, cid, body.get("why") or "?")
        return {"ok": True}

    def wait_slot(self, src, timeout=20):
        """Attend que le fournisseur ait fermé la connexion précédente (compteur de connexions de l'abonnement).
        Sans réponse du fournisseur, on laisse quelques secondes et on tente quand même."""
        if src is None or src == "manual":
            return True
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                u = (self.reg.client(src).api() or {}).get("user_info") or {}
                mx, act = to_int(u.get("max_connections")), to_int(u.get("active_cons"))
                if not mx or act < mx:
                    return True
            except Exception:
                time.sleep(3)
                return False
            time.sleep(2)
        return False

    def local_url(self, path):
        """Adresse d'un flux du serveur pour ffmpeg (relais de la page web)."""
        host = self.cfg["server"]["listen"]
        host = "127.0.0.1" if host in ("", "0.0.0.0", "::") else host
        tok = self.cfg["server"].get("token") or ""
        return "http://%s:%s%s%s" % (host, self.cfg["server"]["port"], path,
                                     ("&" if "?" in path else "?") + "token=" + urllib.parse.quote(tok) if tok else "")

    def beat(self, q):
        """La TV signale qu'elle lit encore (toutes les minutes), ou qu'elle s'est arrêtée (stop=1)."""
        b = q.get("b") or ""
        src = b if b == "manual" else to_int(b, None)
        if src is None:
            return {"ok": False}
        if q.get("stop"):
            self.dl.busy.release(src)
            self.dl.wake.set()
            self._viewer_drop(q.get("_ip"), src)
        else:
            self.dl.busy.mark(src)
            if self._multi():
                with self._vlock:
                    v = self._viewers.get(q.get("_ip"))
                    if v and v[0] == src:
                        self._viewers[q.get("_ip")] = (src, time.time() + downloads.BEAT, v[2])
        return {"ok": True}

    # ---------- télécommande des appareils ----------
    def remote_poll(self, q):
        cmds = self.remote.poll(q.get("dev") or "", q.get("name"), q.get("kind"), q.get("_ip"),
                                wait=to_int(q.get("wait"), remote.WAIT))
        return {"cmds": cmds}

    def remote_state(self, q, body):
        media = body.get("media") if isinstance(body.get("media"), dict) else None
        if media:
            media = {k: media.get(k) for k in ("kind", "id", "series", "position", "duration", "title")
                     if media.get(k) not in (None, "")}
            media["key"] = "%s:%s" % (media.get("kind"), media.get("id"))
        self.remote.state(str(body.get("dev") or ""), body.get("name"), body.get("kind"), q.get("_ip"),
                          body.get("state") or "idle", media)
        return {"ok": True}

    def _remote_media(self, m):
        """Ce qu'un appareil lit, complété par le serveur : nom, logo ou affiche, programme en cours."""
        kind, item_id = m.get("kind"), to_int(m.get("id"))
        out = {"kind": kind, "id": item_id, "position": to_float(m.get("position"), 0),
               "duration": to_float(m.get("duration"), 0), "title": m.get("title") or ""}
        try:
            if kind in ("live", "replay"):
                r = self.db.execute("SELECT * FROM live WHERE id=?", (item_id,)).fetchone()
                if r:
                    ch = self._channels([r])[0]
                    out.update({"channel": ch["name"], "num": ch["num"], "logo": ch["logo"],
                                "now": ch["now"], "next": ch["next"]})
                    if kind == "live":
                        out["title"] = (ch["now"] or {}).get("title") or ch["name"]
            elif kind == "movie":
                r = self.db.execute("SELECT * FROM vod WHERE id=?", (item_id,)).fetchone()
                if r:
                    out.update({"title": r["name"], "year": r["year"], "image": self.img(r["poster"], 500)})
            elif kind == "episode":
                sid = to_int(m.get("series"))
                r = self.db.execute("SELECT * FROM series WHERE id=?", (sid,)).fetchone()
                if r:
                    out.update({"series": sid, "series_name": r["name"], "image": self.img(r["poster"], 500)})
                    out["title"] = out["title"] or r["name"]
        except Exception as e:                                  # une fiche absente ne doit pas vider la liste
            log.debug("télécommande : %s", e)
        return out

    def remote_devices(self, q):
        devs = self.remote.listing()
        for d in devs:
            if d["media"]:
                d["media"] = self._remote_media(d["media"])
        return {"devices": devs, "now": now()}

    def remote_send(self, q, body):
        dev, cmd = str(body.get("dev") or ""), body.get("cmd")
        if cmd not in remote.CMDS:
            raise ApiError(400, "ordre inconnu : %s (%s)" % (cmd, ", ".join(remote.CMDS)))
        c = {"cmd": cmd}
        if cmd == "play":
            kind = body.get("kind") or "live"
            if kind not in ("live", "movie", "episode"):
                raise ApiError(400, "kind doit valoir live, movie ou episode")
            c.update({"kind": kind, "id": to_int(body.get("id"))})
            if kind == "episode":
                c["series"] = to_int(body.get("series"))
            if body.get("debut") and kind != "live":
                c["start"] = True                  # remix 136 : depuis le début (sinon reprise)
            if not c["id"]:
                raise ApiError(400, "id manquant")
        if not self.remote.send(dev, c):
            raise ApiError(404, "appareil inconnu : %s" % dev)
        out = {"ok": True, "online": self.remote.online(dev)}
        if cmd == "play" and not out["online"] and self.remote.kind_of(dev) == "tv":
            # Luciole n'est pas ouvert sur la TV : on l'ouvre (réglages › Téléviseur), l'ordre attend son arrivée
            tv = tvwake.Tv(self.cfg, self.cfg["server"]["data_dir"], self.db)
            if tv.host and tv.app:
                def go():
                    try:
                        if tv.power_state() == "on":
                            log.info("télécommande : ouverture de Luciole sur la TV (%s)", tv.launch())
                        else:
                            log.info("télécommande : la TV est éteinte, Luciole ne peut pas être ouvert")
                    except Exception as e:
                        log.info("télécommande : ouverture de Luciole impossible : %s", tvwake._short(e))
                threading.Thread(target=go, daemon=True).start()
                out["launching"] = True
        return out

    def remote_forget(self, q, body):
        return {"ok": self.remote.forget(str(body.get("dev") or ""))}

    def src_of(self, kind, item_id):
        return self._relay_src(kind, item_id)

    def _play(self, q):
        kind, item_id = q.get("kind"), to_int(q.get("id"))
        if kind in ("live", "replay"):
            self._closed("live", item_id)
        elif kind == "movie":
            self._closed("vod", item_id)
        elif kind == "episode" and q.get("series"):
            self._closed("series", to_int(q.get("series")))
        if kind == "live":
            if not self.db.execute("SELECT 1 FROM live WHERE id=?", (item_id,)).fetchone():
                raise ApiError(404, "chaîne inconnue")
            if not q.get("preview"):           # un aperçu dans le guide ne compte pas comme « regardée »
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO recent_live VALUES (?,?)", (to_int(q.get("_main")) or item_id, now()))
                    self.db.execute("DELETE FROM recent_live WHERE id NOT IN "
                                    "(SELECT id FROM recent_live ORDER BY ts DESC LIMIT 30)")
            if manual.is_manual(item_id):
                return {"url": manual.url_of(self.db, item_id)}
            xt, raw, _ = self._resolve(item_id)
            return {"url": xt.live_url(raw)}
        if kind == "extra":
            f = self.db.execute("SELECT * FROM media_file WHERE id=? AND kind='extra'", (item_id,)).fetchone()
            if not f:
                raise ApiError(404, "fichier inconnu")
            return {"url": self._media_url(f), "local": True, "playable": bool(f["playable"]),
                    "note": f["note"] or "", "start": 0}
        if kind in ("movie", "episode") and item_id >= medias.BASE:
            out = {}
            if kind == "movie":
                # plusieurs versions : celle choisie, sinon la meilleure lisible sous la limite du téléviseur ;
                # « skip » : versions déjà essayées sans succès
                vers = medias.versions(self.db, item_id)
                skip = {to_int(x) for x in (q.get("skip") or "").split(",") if x}
                f = medias.pick_version(vers, to_int(q.get("maxh")), medias.preferred(self.db, item_id),
                                        skip if q.get("version") is None else ())
                if q.get("version"):
                    f = next((v for v in vers if v["id"] == to_int(q.get("version"))), f)
                if not f:
                    raise ApiError(404, "aucune autre version")
                out = {"version": f["id"], "version_label": medias.version_label(f, dur=False), "versions": len(vers),
                       "left": len([v for v in vers if v["id"] not in skip and v["id"] != f["id"]])}
            else:
                f = medias.file_for(self.db, kind, item_id)
            if not f:
                raise ApiError(404, "fichier inconnu")
            p = self._prog(self._progress_map(kind, [item_id]).get(item_id))
            out.update({"url": self._media_url(f), "local": True, "playable": bool(f["playable"]),
                        "note": f["note"] or "", "start": p["position"] if p and not p["done"] else 0})
            return out
        if kind == "movie":
            v = self.db.execute("SELECT ext FROM vod WHERE id=?", (item_id,)).fetchone()
            if not v:
                raise ApiError(404, "film inconnu")
            p = self._prog(self._progress_map("movie", [item_id]).get(item_id))
            xt, raw, _ = self._resolve(item_id)
            return {"url": xt.movie_url(raw, _ext(v["ext"])),
                    "start": p["position"] if p and not p["done"] else 0}
        if kind == "episode":
            p = self._prog(self._progress_map("episode", [item_id]).get(item_id))
            xt, raw, _ = self._resolve(item_id)
            return {"url": xt.episode_url(raw, _ext(q.get("ext"))),
                    "start": p["position"] if p and not p["done"] else 0}
        if kind == "replay":
            start, stop = to_int(q.get("start")), to_int(q.get("stop"))
            return {"url": self._replay_url(item_id, start, stop), "start": 0}
        raise ApiError(400, "kind doit valoir live, movie, episode ou replay")

    # ---------- téléchargements et enregistrements (sur le serveur) ----------
    def _dl_jobs(self, kind, item_id, series=0, season=None):
        """Ce qu'il faut télécharger : un film, un épisode, une saison ou toute une série (fournisseur seulement).
        Taille estimée sans ouvrir de flux : débit annoncé par le fournisseur × durée."""
        jobs = []
        if kind == "movie":
            if item_id >= medias.BASE:
                raise ApiError(400, "ce film est déjà sur le serveur")
            v = self.db.execute("SELECT name, ext FROM vod WHERE id=?", (item_id,)).fetchone()
            if not v:
                raise ApiError(404, "film inconnu")
            info = (self._info("vod", item_id).get("info") or {})
            title = downloads.strip_prefix(v["name"])
            ext = _ext(v["ext"])
            size = to_int(info.get("bitrate")) * 125 * to_int(info.get("duration_secs"))   # kbit/s → octets
            jobs.append({"kind": "movie", "ref": item_id, "ext": ext, "title": title, "size": size,
                         "dest": os.path.join("Films", downloads.safe(title), downloads.safe(title) + "." + ext),
                         "src": self._relay_src("movie", item_id)})
            return jobs
        sid = series or item_id
        if sid >= medias.BASE:
            raise ApiError(400, "cette série est déjà sur le serveur")
        srow = self.db.execute("SELECT name FROM series WHERE id=?", (sid,)).fetchone()
        if not srow:
            raise ApiError(404, "série inconnue")
        show = downloads.safe(downloads.strip_prefix(srow["name"]))
        data = self._info("series", sid)
        src = self._resolve(sid)[2]
        for ep in self._episodes_flat(data):
            eid, sn, en = to_int(ep.get("id")), to_int(ep.get("season"), 1), to_int(ep.get("episode_num"))
            if kind == "episode" and eid != item_id:
                continue
            if season is not None and sn != season:
                continue
            info = ep.get("info") or {}
            ext = _ext(ep.get("container_extension"))
            et = downloads.strip_prefix(ep.get("title") or "")
            # le titre d'épisode du fournisseur répète souvent la série et le numéro : on ne garde que la fin
            et = re.sub(r"^.*?S\d+\s*E\d+\s*[-–:]?\s*", "", et, flags=re.I).strip()
            name = "%s - S%02dE%02d%s.%s" % (show, sn, en, (" - " + downloads.safe(et, 80)) if et else "", ext)
            jobs.append({"kind": "episode", "ref": eid, "series": sid, "season": sn, "episode": en, "ext": ext,
                         "title": "%s S%02dE%02d" % (show, sn, en), "src": src,
                         "size": to_int(info.get("bitrate")) * 125 * to_int(info.get("duration_secs")),
                         "dest": os.path.join("Séries", show, "Saison %02d" % sn, name)})
        if not jobs:
            raise ApiError(404, "aucun épisode à télécharger")
        return jobs

    def download_estimate(self, q):
        kind = q.get("kind") or "movie"
        season = to_int(q.get("season"), None) if q.get("season") not in (None, "") else None
        jobs = self._dl_jobs("series" if kind in ("season", "series") else kind, to_int(q.get("id")),
                             to_int(q.get("series")), season if kind == "season" else None)
        # pas de débit annoncé : on demande la taille exacte au fournisseur, si l'abonnement est libre
        # (quelques fichiers seulement ; le reste est extrapolé)
        if not any(j["size"] for j in jobs) and not self.dl.busy.why(jobs[0]["src"]) and self.dl.current_src != jobs[0]["src"]:
            for j in jobs[:6]:
                try:
                    t = self.relay_target({"kind": j["kind"], "id": str(j["ref"]), "series": str(j.get("series") or ""),
                                           "ext": j["ext"], "_dl": "1", "preview": "1"})
                    j["size"], j["exact"] = downloads.remote_size(t["input"]), True
                except ApiError:
                    pass
        known = [j["size"] for j in jobs if j["size"]]
        total = sum(known)
        if known and len(known) < len(jobs):                       # quelques épisodes sans débit : on extrapole
            total = int(total / len(known) * len(jobs))
        d = downloads.get_dir(self.db, downloads.DL_KEY)
        free = shutil.disk_usage(d).free if d and os.path.isdir(d) else 0
        exact = all(j.get("exact") for j in jobs) and len(known) == len(jobs)
        return {"count": len(jobs), "size": total, "estimated": not exact, "known": bool(known), "free": free,
                "dir": d, "ready": not downloads.check_dir(d), "problem": downloads.check_dir(d)}

    def download_add(self, q, body):
        kind = body.get("kind") or "movie"
        d = downloads.get_dir(self.db, downloads.DL_KEY)
        err = downloads.check_dir(d)
        if err:
            raise ApiError(400, "dossier des téléchargements : " + err)
        season = to_int(body.get("season"), None) if body.get("season") not in (None, "") else None
        jobs = self._dl_jobs("series" if kind in ("season", "series") else kind, to_int(body.get("id")),
                             to_int(body.get("series")), season if kind == "season" else None)
        ids = [self.dl.add(self.db, j) for j in jobs]
        return {"ok": True, "added": len(ids)}

    def download_list(self, q):
        """La file des téléchargements. Les récupérations de replay (tâches internes des enregistrements) n'y
        figurent pas : elles s'affichent sur la ligne de leur enregistrement."""
        rows = self.db.execute("SELECT * FROM download WHERE kind != 'replay' "
                               "AND NOT (watch=1 AND keep IN ('garde', 'supprime')) "     # gardé : il est dans la bibliothèque
                               "ORDER BY (state IN ('fini','annule')), id DESC LIMIT 300").fetchall()
        provs = {r["src"]: r["name"] for r in self.db.execute("SELECT src, name FROM provider")}
        jobs = []
        dl_base = downloads.get_dir(self.db, downloads.DL_KEY)
        froots = None
        for r in rows:
            j = {"id": r["id"], "kind": r["kind"], "title": r["title"], "state": r["state"], "reason": r["reason"] or "",
                 "error": r["error"] or "", "size": r["size"] or 0, "done": r["done"] or 0,
                 "dest": r["dest"] if not os.path.isabs(r["dest"] or "") else os.path.basename(r["dest"]),
                 "speed": self.dl.speed.get(r["id"], 0), "added": r["added"], "finished": r["finished"],
                 "provider": provs.get(r["src"], ""), "watch": bool(r["watch"]), "keep": r["keep"] or "",
                 "force": bool(r["force"]), "ref": r["ref"], "series": r["series"], "season": r["season"],
                 "episode": r["episode"], "ext": r["ext"] or ""}
            if r["state"] == "fini" and r["dest"]:
                # où le fichier a été rangé : dossier connu du gestionnaire de fichiers (lien vers /fichiers)
                if froots is None:
                    try:
                        froots = [x for x in self.files.roots() if not x["ro"]]
                    except Exception:
                        froots = []
                full = os.path.realpath(r["dest"] if os.path.isabs(r["dest"]) else os.path.join(dl_base or "", r["dest"]))
                best = None
                for fr in froots:
                    if full.startswith(fr["path"] + os.sep) and (not best or len(fr["path"]) > len(best["path"])):
                        best = fr
                if best:
                    rel = os.path.relpath(os.path.dirname(full), best["path"])
                    j["where"] = {"root": best["id"], "label": best["label"], "dir": "" if rel == "." else rel,
                                  "exists": os.path.exists(full)}
            if r["watch"]:
                rs = self.dl.got(r["id"])
                if rs:
                    j["done"] = sum(b - a for a, b in rs)
                if (r["keep"] or "") in ("", "trier"):
                    j["days_left"] = max(0, ((r["sort_until"] or now()) - now() + 86399) // 86400)
            jobs.append(j)
        dl, rec = downloads.get_dir(self.db, downloads.DL_KEY), downloads.get_dir(self.db, downloads.REC_KEY)
        win = downloads.parse_window(downloads.get_meta(self.db, downloads.WINDOW_KEY))
        return {"jobs": jobs, "dir": dl, "rec_dir": rec, "problem": downloads.check_dir(dl) if dl else "aucun dossier choisi",
                "window": downloads.window_label(win), "in_window": downloads.in_window(win)}

    def download_action(self, q, body):
        act = body.get("action") or ""
        if act == "keep":
            row = self.db.execute("SELECT kind FROM download WHERE id=?", (to_int(body.get("id")),)).fetchone()
            key = downloads.KEEP_SERIES if row and row["kind"] == "episode" else downloads.KEEP_MOVIES
            if not downloads.get_dir(self.db, key, raw=True):
                raise ApiError(400, "choisissez d'abord où ranger les %s gardés : page web, Configuration › Stockage "
                                    "(« %s »). Il reste dans « À trier » en attendant."
                               % (("épisodes", "Séries gardées") if key == downloads.KEEP_SERIES else ("films", "Films gardés")))
        ok = self.dl.action(self.db, to_int(body.get("id")), act)
        return {"ok": ok}

    def keep_start(self, q, body):
        """« Regarder et garder » : {kind: movie|episode, id, series, ext} → le téléchargement qui démarre tout de suite
        et l'adresse à lire sur le serveur (la lecture suit le téléchargement)."""
        kind = body.get("kind") or "movie"
        if kind not in ("movie", "episode"):
            raise ApiError(400, "kind doit valoir movie ou episode")
        d = downloads.get_dir(self.db, downloads.DL_KEY)
        err = downloads.check_dir(d)
        if err:
            raise ApiError(400, "dossier des téléchargements : " + err)
        jobs = self._dl_jobs(kind, to_int(body.get("id")), to_int(body.get("series")))
        job = jobs[0]
        if kind == "episode":
            job = next((j for j in jobs if j["ref"] == to_int(body.get("id"))), job)
        # la taille exacte permet de lire pendant le téléchargement et d'avancer dans le film
        try:
            t = self.relay_target({"kind": job["kind"], "id": str(job["ref"]), "series": str(job.get("series") or ""),
                                   "ext": job["ext"], "_dl": "1", "preview": "1"})
            if not self.dl.busy.why(job["src"]):
                job["size"] = downloads.remote_size(t["input"]) or job["size"]
            else:
                job["size"] = 0
        except ApiError:
            job["size"] = 0
        job["watch"] = True
        # une lecture en cours sur cet abonnement (TV) s'arrête : c'est le serveur qui va lire le film
        self.dl.busy.release(job["src"])
        old = None
        for r in self.db.execute("SELECT * FROM download WHERE watch=1 AND kind=? AND ref=? AND state != 'annule' "
                                 "AND keep != 'supprime' ORDER BY id DESC", (job["kind"], job["ref"])).fetchall():
            if r["state"] != "fini" or os.path.exists(self.dl.watch_path(self.db, r)):
                old = r
                break
        if old:                                          # déjà téléchargé (gardé, à trier) ou en cours : on le relit
            jid = old["id"]
            if old["state"] != "fini":
                self.dl.action(self.db, jid, "now")
            log.info("regarder et garder %s : déjà là, relu sans nouveau téléchargement", job["title"])
        else:
            jid = self.dl.add(self.db, job)
        row = self.db.execute("SELECT * FROM download WHERE id=?", (jid,)).fetchone()
        if not row["size"] and job["size"]:
            with self.db:
                self.db.execute("UPDATE download SET size=? WHERE id=?", (job["size"], jid))
        p = self._prog(self._progress_map(job["kind"], [job["ref"]]).get(job["ref"]))
        return {"ok": True, "job": jid, "url": "/keep/%d.%s" % (jid, job["ext"]), "ext": job["ext"],
                "start": p["position"] if p and not p["done"] else 0, "title": job["title"],
                "kept": bool(old and old["keep"] == "garde")}

    def keep_series(self, q):
        """Les épisodes d'une série déjà pris avec « Regarder et garder » : {refs: {id_épisode: état}}
        (gardé, à trier, en cours) — la TV propose ensuite l'épisode qui suit."""
        out = {}
        for r in self.db.execute("SELECT ref, keep, state FROM download WHERE watch=1 AND kind='episode' AND series=? "
                                 "AND state != 'annule' AND keep != 'supprime'", (to_int(q.get("id")),)):
            out[str(r["ref"])] = "garde" if r["keep"] == "garde" else "trier" if r["state"] == "fini" else "encours"
        return {"refs": out}

    def _rec_row(self, r):
        st, err = r["state"], r["error"] or ""
        secs = 0
        if st == "attente" and r["jstate"]:
            st = {"encours": "recupere", "erreur": "erreur", "annule": "annule", "pause": "attente"}.get(r["jstate"], "attente")
            err = r["jerror"] or (r["jreason"] if r["jstate"] != "encours" else "") or err
            secs = self.dl.secs.get(r["job"]) or r["jsecs"] or 0
        size = r["size"] or r["jdone"] or 0
        if st == "encours":
            p = self.dl.rec_procs.get(r["id"])
            if p and os.path.exists(p[1]):
                size = os.path.getsize(p[1])
        begin, end = r["start"] - (r["before"] or 0), r["stop"] + (r["after"] or 0)
        return {"id": r["id"], "chan": r["chan"], "chan_name": r["chan_name"], "title": r["title"],
                "start": r["start"], "stop": r["stop"], "before": r["before"], "after": r["after"],
                "begin": begin, "end": end, "began": r["began"] or 0, "secs": secs,
                "mode": r["mode"], "state": st, "error": err, "size": size, "pos": r["pos"] or 0, "seen": bool(r["seen"]),
                "path": os.path.basename(r["path"] or ""), "ext": os.path.splitext(r["path"] or "")[1].lstrip(".") or "ts"}

    _REC_SQL = ("SELECT r.*, d.state AS jstate, d.error AS jerror, d.reason AS jreason, d.done AS jdone, d.secs AS jsecs "
                "FROM recording r LEFT JOIN download d ON d.id = r.job ")

    def recording_list(self, q):
        """Le suivi : programmés, en cours, récupérations, et ce qui s'est terminé ces derniers jours."""
        rows = self.db.execute(self._REC_SQL + "WHERE r.state NOT IN ('fini', 'annule') OR r.created > ? "
                               "ORDER BY r.start DESC LIMIT 200", (now() - 3 * 86400,)).fetchall()
        out = [self._rec_row(r) for r in rows]
        rec = downloads.get_dir(self.db, downloads.REC_KEY)
        return {"recordings": out, "dir": rec, "problem": downloads.check_dir(rec) if rec else "aucun dossier choisi",
                "now": now()}

    def recording_library(self, q):
        """L'écran Enregistrements : tout ce qui est enregistré (fichier présent), du plus récent au plus ancien,
        avec le logo de la chaîne et le résumé du guide."""
        rows = self.db.execute(self._REC_SQL + "WHERE r.state IN ('fini', 'encours') ORDER BY r.start DESC").fetchall()
        out = []
        for r in rows:
            if r["state"] == "fini" and (not r["path"] or not os.path.exists(r["path"])):
                continue                                 # effacé depuis le NAS
            item = self._rec_row(r)
            ch = self.db.execute("SELECT logo, alt_logo, epg_key, epg_id FROM live WHERE id=?", (r["chan"],)).fetchone()
            item["logo"] = self.logo((ch["logo"] or ch["alt_logo"]) if ch else "")
            ep = self.db.execute("SELECT descr, icon FROM epg WHERE channel=? AND start=? LIMIT 1",
                                 ((ch["epg_key"] or ch["epg_id"]) if ch else "", r["start"])).fetchone()
            item["desc"] = (ep["descr"] if ep else "") or ""
            item["image"] = self.img(ep["icon"], 480) if ep and ep["icon"] else ""
            item["url"] = "/rec/live/%d.ts" % r["id"] if r["state"] == "encours" else "/rec/%d.%s" % (r["id"], item["ext"])
            out.append(item)
        return {"recordings": out}

    def recording_add(self, q, body):
        """{chan, start, stop, title, mode: auto|direct|replay, before, after}
        auto : en direct (à venir), depuis le replay (passé). replay : récupéré après la diffusion."""
        chan = to_int(body.get("chan"))
        ch = self.db.execute("SELECT l.name, l.archive, l.archive_days, o.name AS custom FROM live l "
                             "LEFT JOIN chan_override o ON o.id = l.id WHERE l.id=?", (chan,)).fetchone()
        if not ch:
            raise ApiError(404, "chaîne inconnue")
        start, stop = to_int(body.get("start")), to_int(body.get("stop"))
        if not start or stop <= start:
            raise ApiError(400, "horaires invalides")
        mode = body.get("mode") or "auto"
        past = stop <= now()
        if past:
            if not ch["archive"]:
                raise ApiError(400, "ce programme est terminé et la chaîne n'a pas de replay")
            days = ch["archive_days"] or 0
            if days and start < now() - days * 86400:
                raise ApiError(400, "ce programme n'est plus dans le replay (gardé %d jours)" % days)
            mode = "replay"
        elif mode == "auto":
            mode = "direct"
        if mode == "replay" and not ch["archive"]:
            mode = "direct"
        err = downloads.check_dir(downloads.get_dir(self.db, downloads.REC_KEY))
        if err:
            raise ApiError(400, "dossier des enregistrements : " + err)
        before = max(0, min(1800, to_int(body.get("before"), 120)))
        after = max(0, min(3600, to_int(body.get("after"), 300)))
        dup = self.db.execute("SELECT id, mode FROM recording WHERE chan=? AND start=? AND state IN ('prevu','encours','attente','range','tete')",
                              (chan, start)).fetchone()
        source = to_int(body.get("source"))     # la source que la TV lit en ce moment (remix 101)
        if dup:
            if source:
                with self.db:
                    self.db.execute("UPDATE recording SET source=? WHERE id=?", (source, dup["id"]))
            live = self.dl.start_now(self.db, dup["id"]) if body.get("now") else False
            return {"ok": True, "id": dup["id"], "mode": dup["mode"], "already": True, "live": dup["id"] if live else 0}
        with self.db:
            cur = self.db.execute("INSERT INTO recording(chan, chan_name, title, start, stop, before, after, mode, state, created, source) "
                                  "VALUES (?,?,?,?,?,?,?,?, 'prevu', ?, ?)",
                                  (chan, downloads.strip_prefix(ch["custom"] or ch["name"]), body.get("title") or "Programme",
                                   start, stop, before, after, mode, now(), source))
        rid = cur.lastrowid
        live = False
        if body.get("now") and mode == "direct":
            # lancé depuis le lecteur : la TV vient de lâcher sa connexion ; on enregistre tout de suite, puis la TV
            # regarde depuis l'enregistrement (une seule connexion chez le fournisseur)
            live = self.dl.start_now(self.db, rid)
        return {"ok": True, "id": rid, "mode": mode, "past": past, "live": rid if live else 0}

    def recording_live(self, q):
        """Les chaînes qui s'enregistrent en direct en ce moment : {chans: {id_chaîne: id_enregistrement}}."""
        return {"chans": {str(k): v for k, v in self.dl.live_list().items() if k}}

    def recording_action(self, q, body):
        """cancel (arrêter en gardant ce qui est enregistré, ou déprogrammer), remove (de la liste), delete (effacer le
        fichier sur le NAS), seen / unseen."""
        rid = to_int(body.get("id"))
        act = body.get("action") or ""
        if act == "cancel":
            self.dl.cancel_rec(self.db, rid)
        elif act == "remove":
            with self.db:
                self.db.execute("DELETE FROM recording WHERE id=? AND state NOT IN ('encours', 'range')", (rid,))
        elif act == "delete":
            r = self.db.execute("SELECT * FROM recording WHERE id=?", (rid,)).fetchone()
            if not r or r["state"] in ("encours", "range"):
                raise ApiError(400, "cet enregistrement est en cours")
            if r["path"]:
                try:
                    os.remove(r["path"])
                except FileNotFoundError:
                    pass
                except OSError as e:
                    raise ApiError(400, "suppression impossible : %s" % (e.strerror or e))
            with self.db:
                self.db.execute("DELETE FROM recording WHERE id=?", (rid,))
        elif act in ("seen", "unseen"):
            with self.db:
                self.db.execute("UPDATE recording SET seen=?, pos=0 WHERE id=?", (1 if act == "seen" else 0, rid))
        return {"ok": True}

    def recording_marks(self, q):
        """Programmes déjà programmés, pour les marquer dans les guides : {"chan:start": état}."""
        rows = self.db.execute("SELECT chan, start, state FROM recording WHERE state IN ('prevu','encours','attente','fini','range') "
                               "AND stop > ?", (now() - 7 * 86400,)).fetchall()
        return {"marks": {"%d:%d" % (r["chan"], r["start"]): r["state"] for r in rows}}

    def after_download(self, path):
        """Un fichier vient d'arriver : si son dossier fait partie de la médiathèque, on la rafraîchit."""
        roots = [r["path"] for r in self.db.execute("SELECT path FROM media_root WHERE enabled=1")]
        if any(os.path.abspath(path).startswith(os.path.abspath(r).rstrip("/\\") + os.sep) for r in roots):
            try:
                self.medias_scan({}, {})
            except Exception:
                log.exception("médiathèque après téléchargement")

    # ---------- stockage : partages réseau et dossiers de Luciole (onglet Stockage) ----------
    def storage_read(self, q, body):
        self._admin(body)
        dd = self.cfg["server"]["data_dir"]
        out = shares.load(dd)
        dl, rec = downloads.get_dir(self.db, downloads.DL_KEY), downloads.get_dir(self.db, downloads.REC_KEY, raw=True)
        km, ks = (downloads.get_dir(self.db, k, raw=True) for k in (downloads.KEEP_MOVIES, downloads.KEEP_SERIES))
        # le dossier Enregistrements ajouté à « Ma bibliothèque » par une version précédente : la page propose de le retirer
        recs = os.path.join(rec or dl or "", "Enregistrements") if (rec or dl) else ""
        rroot = self.db.execute("SELECT id FROM media_root WHERE path=?", (recs,)).fetchone() if recs else None
        out.update({"dl_dir": dl, "rec_dir": rec, "dl_problem": downloads.check_dir(dl) if dl else "",
                    "rec_problem": downloads.check_dir(rec) if rec else "", "base": shares.MOUNT_BASE,
                    "keep_movies": km, "keep_series": ks,
                    "keep_movies_default": downloads.get_dir(self.db, downloads.KEEP_MOVIES),
                    "keep_series_default": downloads.get_dir(self.db, downloads.KEEP_SERIES),
                    "keep_problem": downloads.check_dir(km) if km else "",
                    "window": downloads.get_meta(self.db, downloads.WINDOW_KEY),
                    "rec_format": downloads.get_meta(self.db, downloads.REC_FMT_KEY, "mkv"),
                    "rec_root": rroot["id"] if rroot else 0,
                    "tools": {"smb": os.path.exists("/sbin/mount.cifs") or os.path.exists("/usr/sbin/mount.cifs"),
                              "nfs": os.path.exists("/sbin/mount.nfs") or os.path.exists("/usr/sbin/mount.nfs")}})
        return out

    def storage_shares(self, q, body):
        self._admin(body)
        try:
            seq = shares.save(self.cfg["server"]["data_dir"], body.get("shares") or [])
        except shares.ShareError as e:
            raise ApiError(400, str(e))
        return {"ok": True, "seq": seq}

    def storage_probe(self, q, body):
        self._admin(body)
        ok, msg = shares.probe(str(body.get("host") or ""), body.get("type") or "smb")
        return {"ok": ok, "message": msg}

    def storage_browse(self, q, body):
        self._admin(body)
        roots = tuple(r["path"] for r in self.db.execute("SELECT path FROM media_root"))
        try:
            return shares.browse(body.get("path") or shares.MOUNT_BASE, extra=roots + (self.cfg["server"]["data_dir"],))
        except shares.ShareError as e:
            raise ApiError(400, str(e))

    def storage_mkdir(self, q, body):
        self._admin(body)
        parent, name = str(body.get("path") or ""), downloads.safe(body.get("name") or "")
        shares.browse(parent, extra=tuple(r["path"] for r in self.db.execute("SELECT path FROM media_root")))
        try:
            os.makedirs(os.path.join(parent, name), exist_ok=True)
        except OSError as e:
            raise ApiError(400, "création impossible : %s" % (e.strerror or e))
        return {"ok": True, "path": os.path.join(parent, name)}

    def storage_dirs(self, q, body):
        """{dl_dir, rec_dir, keep_movies, keep_series, library: bool, window: "01:00-07:00"|"", rec_format: mkv|ts}
        Vérifie l'écriture ; library : Films et Séries rejoignent la médiathèque (créés s'il le faut). Les
        enregistrements ont leur propre écran : leur dossier n'y est pas ajouté."""
        self._admin(body)
        out = {}
        for key, field in ((downloads.DL_KEY, "dl_dir"), (downloads.REC_KEY, "rec_dir"),
                           (downloads.KEEP_MOVIES, "keep_movies"), (downloads.KEEP_SERIES, "keep_series")):
            if field not in body:
                continue
            path = str(body.get(field) or "").rstrip("/")
            if path and field.startswith("keep_") and os.path.isdir(os.path.dirname(path)):
                os.makedirs(path, exist_ok=True)         # « …/Films » peut ne pas encore exister
            err = downloads.check_dir(path) if path else ""
            if err:
                raise ApiError(400, ("Films gardés : " if field == "keep_movies" else "Séries gardées : "
                                     if field == "keep_series" else "") + err)
            downloads.set_dir(self.db, key, path)
            out[field] = path
        if "window" in body:
            w = str(body.get("window") or "").strip()
            if w and not downloads.parse_window(w):
                raise ApiError(400, "plage horaire invalide (exemple : 01:00-07:00)")
            downloads.set_meta(self.db, downloads.WINDOW_KEY, w)
            out["window"] = w
            self.dl.wake.set()
        if body.get("rec_format") in ("mkv", "ts"):
            downloads.set_meta(self.db, downloads.REC_FMT_KEY, body["rec_format"])
            out["rec_format"] = body["rec_format"]
        recs = out.get("rec_dir") or out.get("dl_dir")
        if recs:
            os.makedirs(os.path.join(recs, "Enregistrements"), exist_ok=True)
        if body.get("library"):
            for path, kind in ((downloads.get_dir(self.db, downloads.KEEP_MOVIES), "movie"),
                               (downloads.get_dir(self.db, downloads.KEEP_SERIES), "series")):
                if not path:
                    continue
                os.makedirs(path, exist_ok=True)
                if not self.db.execute("SELECT 1 FROM media_root WHERE path=?", (path,)).fetchone():
                    try:
                        medias.add_root(self.db, path, kind, os.path.basename(path))
                    except ValueError:
                        pass
        return {"ok": True, **out}

    # ---------- lecture dans la page web ----------
    WEB_EXT = {".mp4", ".m4v", ".webm", ".mov"}
    WEB_V = {"h264", "avc", "avc1", "vp8", "vp9", "av1"}
    WEB_A = {"aac", "mp3", "opus", "vorbis", "mp4a"}

    def _relay_src(self, kind, item_id):
        """L'abonnement qui porte ce flux : une seule lecture web à la fois sur chacun."""
        if kind in ("live", "replay") and manual.is_manual(item_id):
            return "manual"
        return self._resolve(item_id)[2]

    _tracks_cache = {}

    def _web_tracks(self, q, kind, item_id, version):
        """Pistes son et sous-titres pour la page web, lues une fois par titre (gardées 12 h en mémoire).
        Pour un abonnement, la lecture précédente est d'abord coupée : ffprobe ouvre sa propre connexion."""
        key = (kind, item_id, version or 0, q.get("series") or "")
        hit = self._tracks_cache.get(key)
        if hit and time.time() - hit[0] < 12 * 3600:
            return hit[1]
        try:
            t = self.relay_target(dict(q, kind=kind, id=str(item_id)))
        except ApiError:
            return None
        if t["src"] not in (None, "local"):
            relay.stop_src(t["src"])
        tracks = relay.probe(t["input"], ua_for(t["input"]))
        if tracks is not None:
            self._tracks_cache[key] = (time.time(), tracks)
        return tracks

    def relay_target(self, q):
        """Le flux à relayer : adresse du fournisseur (ou chemin du fichier local) et abonnement concerné."""
        kind, item_id = q.get("kind") or "live", to_int(q.get("id"))
        if kind == "rec":                                # enregistrement terminé
            r = self.db.execute("SELECT path FROM recording WHERE id=? AND state='fini'", (item_id,)).fetchone()
            if not r or not r["path"] or not os.path.exists(r["path"]):
                raise ApiError(404, "enregistrement introuvable")
            return {"src": None, "input": r["path"], "play": {"start": 0}}
        if kind == "keep":                               # Regarder et garder : le fichier qui se remplit
            row = self.db.execute("SELECT * FROM download WHERE id=? AND watch=1", (item_id,)).fetchone()
            if not row:
                raise ApiError(404, "téléchargement inconnu")
            return {"src": None, "input": self.local_url("/keep/%d.%s" % (item_id, row["ext"] or "mkv")), "play": {"start": 0}}
        if kind not in ("live", "movie", "episode", "replay"):
            raise ApiError(400, "kind doit valoir live, movie, episode ou replay")
        d = self.play(dict(q, kind=kind))
        if d.get("recording"):
            return {"src": None, "input": self.local_url(d["url"] + "?from=live"), "play": d}
        if d.get("local"):
            m = re.search(r"/media/(\d+)", d["url"])
            f = m and self.db.execute("SELECT path FROM media_file WHERE id=?", (int(m.group(1)),)).fetchone()
            if not f:
                raise ApiError(404, "fichier inconnu")
            return {"src": None, "input": f["path"], "play": d}
        # l'abonnement réellement lu (une source de secours, ou le même titre chez l'autre abonnement)
        return {"src": to_int(d["beat"]) if d.get("beat") not in (None, "", "manual") else self._relay_src(kind, item_id),
                "input": d["url"], "play": d}

    def webplay(self, q):
        """Ce que la page web doit lire : le flux direct si le navigateur sait le lire, sinon la copie MP4 par ffmpeg.
        La page tente « direct » d'abord et repasse d'elle-même par ffmpeg en cas d'échec."""
        kind, item_id = q.get("kind") or "live", to_int(q.get("id"))
        if kind in ("rec", "keep"):
            # enregistrement, ou film qui se télécharge en même temps : toujours la copie MP4 (son en AAC)
            t = self.relay_target(q)
            start = 0
            if kind == "rec":
                r = self.db.execute("SELECT pos, seen FROM recording WHERE id=?", (item_id,)).fetchone()
                start = (r["pos"] or 0) if r and not r["seen"] else 0
            else:
                row = self.db.execute("SELECT kind, ref FROM download WHERE id=?", (item_id,)).fetchone()
                p = self._prog(self._progress_map(row["kind"], [row["ref"]]).get(row["ref"])) if row else None
                start = p["position"] if p and not p["done"] else 0
            base = "kind=%s&id=%d" % (kind, item_id)
            return {"start": start, "mp4": "relay?" + base + "&mode=mp4", "ffmpeg": relay.have_ffmpeg(), "type": "mp4",
                    "direct": "relay?" + base + "&mode=mp4", "tracks": None}
        d = self.play(dict(q, kind=kind, preview="1"))
        if d.get("recording"):
            base = "kind=live&id=%d" % item_id
            return {"start": 0, "mp4": "relay?" + base + "&mode=mp4", "ffmpeg": relay.have_ffmpeg(), "type": "mp4",
                    "direct": "relay?" + base + "&mode=mp4", "live": True, "recording": d["recording"]}
        # start/stop : un replay ; skip : sources écartées par la page (remix 120, secours dans la page web)
        keep = {k: q[k] for k in ("series", "ext", "version", "start", "stop", "skip") if q.get(k)}
        if d.get("version"):
            keep["version"] = d["version"]
        if q.get("_unlock"):
            keep["unlock"] = q["_unlock"]      # le relais doit pouvoir rouvrir un bouquet verrouillé
        base = "kind=%s&id=%d%s" % (kind, item_id, "".join("&%s=%s" % (k, urllib.parse.quote(str(v))) for k, v in keep.items()))
        out = {"start": d.get("start") or 0, "mp4": "relay?" + base + "&mode=mp4", "ffmpeg": relay.have_ffmpeg()}
        if kind in ("movie", "episode") and relay.have_ffmpeg():
            out["tracks"] = self._web_tracks(q, kind, item_id, d.get("version"))
        if d.get("local"):
            m = re.search(r"/media/(\d+)", d["url"])
            f = m and self.db.execute("SELECT vcodec, acodec FROM media_file WHERE id=?", (int(m.group(1)),)).fetchone()
            ext = os.path.splitext(d["url"])[1].lower()
            ok = ext in self.WEB_EXT and (not f or (
                (f["vcodec"] or "h264").lower() in self.WEB_V and (f["acodec"] or "aac").lower() in self.WEB_A))
            out.update({"type": "file" if ok else "mp4", "direct": d["url"].lstrip("/")})
            return out
        if kind == "live":
            fmt = os.path.splitext(urllib.parse.urlsplit(d["url"]).path)[1].lower()
            # M3U8 : la liste relayée telle quelle renverrait le navigateur vers des morceaux qu'il ne peut pas
            # atteindre (adresses relatives au fournisseur) : on passe directement par la copie MP4 de ffmpeg
            out.update({"type": "ts" if fmt == ".ts" else "mp4",
                        "direct": "relay?" + base + ("&mode=direct" if fmt == ".ts" else "&mode=mp4"), "live": True,
                        "source": d.get("source")})
            return out
        ext = os.path.splitext(urllib.parse.urlsplit(d["url"]).path)[1].lower()
        if kind == "replay":
            # replay du fournisseur : le plus souvent du MPEG-TS, lu par mpegts.js (sinon la copie MP4 par ffmpeg)
            out.update({"type": "ts" if ext in (".ts", "") else ("file" if ext in self.WEB_EXT else "mp4"),
                        "direct": "relay?" + base + "&mode=direct", "start": 0})
            return out
        out.update({"type": "file" if ext in self.WEB_EXT else "mp4", "direct": "relay?" + base + "&mode=direct"})
        return out

    def save_progress(self, q, body):
        kind, item_id = body.get("kind"), to_int(body.get("id"))
        pos, dur = to_float(body.get("position"), 0), to_float(body.get("duration"), 0)
        if kind == "rec":                                # enregistrement : position et « vu »
            done = 1 if dur and pos / dur >= DONE_RATIO else 0
            with self.db:
                self.db.execute("UPDATE recording SET pos=?, seen=MAX(seen, ?) WHERE id=?", (int(pos), done, item_id))
            return {"done": bool(done)}
        if kind == "keep":                               # Regarder et garder : la reprise est celle du film ou de l'épisode
            row = self.db.execute("SELECT kind, ref, series FROM download WHERE id=?", (item_id,)).fetchone()
            if not row:
                raise ApiError(404, "téléchargement inconnu")
            kind, item_id = row["kind"], row["ref"]
            if kind == "episode":
                body = dict(body, series_id=row["series"])
        if kind not in ("movie", "episode") or not item_id:
            raise ApiError(400, "kind (movie|episode) et id sont requis")
        done = 1 if dur and pos / dur >= DONE_RATIO else 0
        series_id = season = episode = None
        title = ""
        if kind == "episode":
            series_id = to_int(body.get("series_id"))
            if not series_id:
                raise ApiError(400, "series_id est requis pour un épisode")
            try:
                data = self._info("series", series_id)
                for n, eps in self._seasons(data):
                    for ep in eps:
                        if to_int(ep.get("id")) == item_id:
                            season, episode, title = n, to_int(ep.get("episode_num")), ep.get("title") or ""
            except ApiError:
                pass
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO progress VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (kind, item_id, series_id, season, episode, title, pos, dur, done, now()))
        return {"done": bool(done)}

    def history(self, q):
        flt = q.get("filter", "all")
        items = []
        if flt in ("all", "progress", "done", "movies"):
            for r in self.db.execute("SELECT p.*, v.name, v.poster FROM progress p JOIN vod v ON v.id = p.id "
                                     f"WHERE p.kind='movie' AND {lock.sql('vod', 'v.cat')} ORDER BY p.updated DESC LIMIT 300"):
                items.append({"kind": "movie", "id": r["id"], "name": r["name"], "poster": self.img(r["poster"], 240),
                              "progress": self._prog(r), "updated": r["updated"]})
        if flt in ("all", "progress", "done", "series"):
            for r in self.db.execute(
                    "SELECT p.*, s.name, s.poster FROM progress p JOIN series s ON s.id = p.series_id "
                    f"WHERE p.kind='episode' AND {lock.sql('series', 's.cat')} AND p.updated = (SELECT MAX(updated) FROM progress p2 "
                    "WHERE p2.kind='episode' AND p2.series_id = p.series_id) ORDER BY p.updated DESC LIMIT 300"):
                items.append({"kind": "series", "id": r["series_id"], "name": r["name"],
                              "poster": self.img(r["poster"], 240), "episode_id": r["id"], "season": r["season"],
                              "episode": r["episode"], "episode_title": r["title"], "progress": self._prog(r),
                              "updated": r["updated"]})
        if flt == "progress":
            items = [i for i in items if not i["progress"]["done"]]
        elif flt == "done":
            items = [i for i in items if i["progress"]["done"]]
        items.sort(key=lambda i: -i["updated"])
        return {"now": now(), "items": items}

    def delete_history(self, q, body):
        kind, item_id = q.get("kind"), to_int(q.get("id"))
        with self.db:
            if not kind:
                self.db.execute("DELETE FROM progress")
            elif kind == "movie":
                self.db.execute("DELETE FROM progress WHERE kind='movie' AND id=?", (item_id,))
            elif kind == "series":
                self.db.execute("DELETE FROM progress WHERE kind='episode' AND series_id=?", (item_id,))
            else:
                raise ApiError(400, "kind doit valoir movie ou series")
        return {"ok": True}

    def watchlist(self, q):
        flt, sort = q.get("filter", "all"), q.get("sort", "added")
        items = []
        if flt in ("all", "fav", "movies"):
            for r in self.db.execute("SELECT w.*, v.name, v.norm, v.poster FROM watchlist w JOIN vod v ON v.id = w.id "
                                     f"WHERE w.kind='movie' AND {lock.sql('vod', 'v.cat')}"):
                items.append({"kind": "movie", "id": r["id"], "name": r["name"], "norm": r["norm"],
                              "poster": self.img(r["poster"], 240), "fav": bool(r["fav"]), "added": r["added"]})
        if flt in ("all", "fav", "series"):
            for r in self.db.execute("SELECT w.*, s.name, s.norm, s.poster FROM watchlist w JOIN series s "
                                     f"ON s.id = w.id WHERE w.kind='series' AND {lock.sql('series', 's.cat')}"):
                items.append({"kind": "series", "id": r["id"], "name": r["name"], "norm": r["norm"],
                              "poster": self.img(r["poster"], 240), "fav": bool(r["fav"]), "added": r["added"]})
        if flt == "fav":
            items = [i for i in items if i["fav"]]
        if sort == "name":
            items.sort(key=lambda i: i["norm"])
        else:
            items.sort(key=lambda i: -i["added"])
        for i in items:
            del i["norm"]
        return {"now": now(), "items": items}

    def add_watchlist(self, q, body):
        kind, item_id = body.get("kind"), to_int(body.get("id"))
        if kind not in ("movie", "series") or not item_id:
            raise ApiError(400, "kind (movie|series) et id sont requis")
        with self.db:
            self.db.execute("INSERT INTO watchlist VALUES (?,?,?,?) ON CONFLICT(kind, id) DO UPDATE SET fav=excluded.fav",
                            (kind, item_id, 1 if body.get("fav") else 0, now()))
        return {"ok": True}

    def delete_watchlist(self, q, body):
        with self.db:
            self.db.execute("DELETE FROM watchlist WHERE kind=? AND id=?", (q.get("kind"), to_int(q.get("id"))))
        return {"ok": True}

    # ---------- bibliothèque ----------
    def _guess_genres(self, kind, item_id):
        """Genres TMDB d'un titre : par TMDB si une clé est configurée, sinon d'après le fournisseur."""
        table = "vod" if kind == "movie" else "series"
        row = self.db.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise ApiError(404, "titre inconnu")
        if item_id >= medias.BASE:              # médiathèque : la fiche déjà enregistrée suffit
            text = row["genre"] if kind == "series" else ""
            if not text:
                c = self.db.execute("SELECT json FROM info_cache WHERE kind='vod' AND id=?", (item_id,)).fetchone()
                try:
                    text = ((json.loads(c["json"]) if c else {}).get("info") or {}).get("genre") or ""
                except ValueError:
                    text = ""
            found = library.genres_from_text(text)
            if found:
                return found
        tm = medias.Tmdb(self.cfg)
        if tm.ready():
            title, year = library.clean_title(row["orig_name"] or row["name"])
            try:
                res = tm.search_movie(title, year) if kind == "movie" else tm.search_tv(title, year)
                found = medias.best_match(res, title, year)
                if found and found.get("genre_ids"):
                    return [int(g) for g in found["genre_ids"]]
            except medias.TmdbError as e:
                log.info("bibliothèque : TMDB ne répond pas (%s), genre du fournisseur", e)
        text = row["genre"] if kind == "series" else ""
        if not text:
            try:
                text = (self._info("vod" if kind == "movie" else "series", item_id).get("info") or {}).get("genre") or ""
            except ApiError:
                text = ""
        return library.genres_from_text(text)

    def _lib_items(self, rows):
        """Titres de la Bibliothèque, au format des cartes de l'appli (dans l'ordre reçu)."""
        movies = self._vod_items([r for k, r in rows if k == "movie"])
        series = self._series_items([r for k, r in rows if k == "series"])
        by = {("movie", m["id"]): m for m in movies}
        by.update({("series", x["id"]): x for x in series})
        out = []
        for k, r in rows:
            it = by.get((k, r["id"]))
            if it:
                it["lib_cat"] = r["lib_cat"]
                out.append(it)
        return out

    def library_list(self, q):
        kind = q.get("kind") if q.get("kind") in library.KINDS else None
        cat = to_int(q.get("cat")) or None
        rows = library.items(self.db, cat, kind, q.get("sort", "added"))
        return {"now": now(), "cats": library.categories(self.db, kind),
                "total": self.db.execute("SELECT COUNT(*) FROM lib_item" + (" WHERE kind=?" if kind else ""),
                                         (kind,) if kind else ()).fetchone()[0],
                "missing": library.orphans(self.db), "items": self._lib_items(rows)}

    def library_add(self, q, body):
        kind, item_id = body.get("kind"), to_int(body.get("id"))
        try:
            library.check_kind(kind)
            genres = [] if body.get("cat") else self._guess_genres(kind, item_id)
            res = library.add(self.db, kind, item_id, genres, body.get("lang", "fr"), to_int(body.get("cat")) or None)
        except ValueError as e:
            raise ApiError(400, str(e))
        res["cats"] = library.categories(self.db)
        return res

    def library_add_many(self, q, body):
        """Plusieurs titres d'un coup : dans une catégorie choisie, ou chacun selon son genre."""
        kind, cat = body.get("kind"), to_int(body.get("cat")) or None
        ids = [to_int(i) for i in (body.get("ids") or [])][:200]
        try:
            library.check_kind(kind)
            done, created = [], []
            for item_id in ids:
                try:
                    genres = [] if cat else self._guess_genres(kind, item_id)
                except ApiError:
                    continue                       # titre disparu entre-temps
                res = library.add(self.db, kind, item_id, genres, body.get("lang", "fr"), cat)
                done.append(item_id)
                if res.get("created"):
                    created.append(res["name"])
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"added": len(done), "created": created, "cats": library.categories(self.db)}

    def library_remove_many(self, q, body):
        kind = body.get("kind")
        for item_id in (body.get("ids") or [])[:2000]:
            library.remove(self.db, kind, to_int(item_id))
        return {"ok": True}

    def library_remove(self, q, body):
        library.remove(self.db, body.get("kind"), to_int(body.get("id")))
        return {"ok": True}

    def library_move(self, q, body):
        try:
            library.move(self.db, body.get("kind"), to_int(body.get("id")), to_int(body.get("cat")))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"ok": True, "library": library.entry(self.db, body.get("kind"), to_int(body.get("id")))}

    def library_cat_create(self, q, body):
        try:
            cid = library.create_category(self.db, body.get("name"))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"id": cid, "cats": library.categories(self.db)}

    def library_cat_rename(self, q, body):
        try:
            library.rename_category(self.db, to_int(body.get("id")), body.get("name"))
        except ValueError as e:
            raise ApiError(400, str(e))
        return {"cats": library.categories(self.db)}

    def library_cat_move(self, q, body):
        library.move_category(self.db, to_int(body.get("id")), to_int(body.get("delta"), 1))
        return {"cats": library.categories(self.db)}

    def library_cat_delete(self, q, body):
        library.delete_category(self.db, to_int(q.get("id")), to_int(q.get("into")) or None)
        return {"cats": library.categories(self.db)}

    def fav_channel(self, q, body):
        item_id = to_int(body.get("id"))
        with self.db:
            if body.get("on", True):
                pos = self.db.execute("SELECT COALESCE(MAX(pos), 0) + 1 FROM fav_channels").fetchone()[0]
                self.db.execute("INSERT OR IGNORE INTO fav_channels VALUES (?, ?)", (item_id, pos))
            else:
                self.db.execute("DELETE FROM fav_channels WHERE id=?", (item_id,))
        return {"ok": True}


ROUTES = {
    ("GET", "/api/status"): "status",
    ("GET", "/api/providers"): "providers_list",
    ("POST", "/api/providers/set"): "provider_set",
    ("POST", "/api/sync"): "start_sync",
    ("GET", "/api/categories"): "categories",
    ("POST", "/api/categories/visibility"): "set_visibility",
    ("GET", "/api/items"): "items_admin",
    ("GET", "/api/tv"): "tv_status",
    ("POST", "/api/tv/set"): "tv_set",
    ("POST", "/api/tv/pair"): "tv_pair",
    ("POST", "/api/tv/test"): "tv_test",
    ("GET", "/api/medias"): "medias_roots",
    ("GET", "/api/beat"): "beat",
    ("GET", "/api/remote/poll"): "remote_poll",
    ("GET", "/api/remote/devices"): "remote_devices",
    ("POST", "/api/remote/state"): "remote_state",
    ("POST", "/api/remote/send"): "remote_send",
    ("POST", "/api/remote/forget"): "remote_forget",
    ("GET", "/api/downloads"): "download_list",
    ("GET", "/api/downloads/estimate"): "download_estimate",
    ("POST", "/api/downloads/add"): "download_add",
    ("POST", "/api/downloads/action"): "download_action",
    ("GET", "/api/recordings"): "recording_list",
    ("GET", "/api/recordings/marks"): "recording_marks",
    ("POST", "/api/recordings/add"): "recording_add",
    ("POST", "/api/recordings/action"): "recording_action",
    ("POST", "/api/storage"): "storage_read",
    ("POST", "/api/storage/shares"): "storage_shares",
    ("POST", "/api/storage/probe"): "storage_probe",
    ("POST", "/api/storage/browse"): "storage_browse",
    ("POST", "/api/storage/mkdir"): "storage_mkdir",
    ("POST", "/api/storage/dirs"): "storage_dirs",
    ("POST", "/api/medias/add"): "medias_add",
    ("POST", "/api/medias/remove"): "medias_remove",
    ("POST", "/api/medias/scan"): "medias_scan",
    ("GET", "/api/medias/items"): "medias_items",
    ("GET", "/api/medias/search"): "medias_search",
    ("GET", "/api/medias/titles"): "medias_titles",
    ("GET", "/api/medias/convert"): "medias_convert_state",
    ("POST", "/api/medias/convert"): "medias_convert",
    ("POST", "/api/medias/convert/cancel"): "medias_convert_cancel",
    ("POST", "/api/medias/convert/forget"): "medias_convert_forget",
    ("POST", "/api/medias/convert/keep"): "medias_convert_keep",
    ("POST", "/api/medias/match"): "medias_match",
    ("POST", "/api/items/rename"): "rename_item",
    ("GET", "/api/items/detail"): "item_detail",
    ("POST", "/api/items/edit"): "edit_item",
    ("GET", "/api/art/search"): "art_search",
    ("GET", "/api/art/images"): "art_images",
    ("GET", "/api/lock"): "lock_status",
    ("POST", "/api/lock/unlock"): "lock_unlock",
    ("POST", "/api/lock/close"): "lock_close",
    ("POST", "/api/lock/pin"): "lock_pin",
    ("POST", "/api/lock/set"): "lock_set",
    ("POST", "/api/art/fetch"): "art_fetch",
    ("POST", "/api/art/reset"): "art_reset",
    ("GET", "/api/home"): "home",
    ("GET", "/api/live"): "live",
    ("GET", "/api/guide"): "guide",
    ("GET", "/api/channel"): "channel",
    ("GET", "/api/epg"): "epg",
    ("GET", "/api/vod"): "vod",
    ("GET", "/api/movie"): "movie",
    ("POST", "/api/movie/version"): "movie_version",
    ("POST", "/api/movie/version/label"): "movie_version_label",
    ("GET", "/api/series"): "series_list",
    ("GET", "/api/series/detail"): "series",
    ("GET", "/api/search"): "search",
    ("GET", "/api/play"): "play",
    ("GET", "/api/files/state"): "files_state",
    ("POST", "/api/files/code"): "files_setcode",
    ("POST", "/api/files/login"): "files_login",
    ("GET", "/api/files/roots"): "files_roots",
    ("GET", "/api/files/list"): "files_list",
    ("POST", "/api/files/op"): "files_op",
    ("POST", "/api/files/bulk"): "files_bulk",
    ("GET", "/api/files/info"): "files_info",
    ("GET", "/api/files/scrape/search"): "files_scrape_search",
    ("POST", "/api/files/scrape"): "files_scrape",
    ("POST", "/api/files/scrape/group"): "files_scrape_group",
    ("GET", "/api/files/scrape/status"): "files_scrape_status",
    ("GET", "/api/files/scrape/images"): "files_scrape_images",
    ("GET", "/api/live/sources"): "live_sources",
    ("POST", "/api/live/sources"): "live_sources_set",
    ("POST", "/api/live/fail"): "live_fail",
    ("GET", "/api/webplay"): "webplay",
    ("POST", "/api/progress"): "save_progress",
    ("POST", "/api/keep"): "keep_start",
    ("GET", "/api/keep/series"): "keep_series",
    ("GET", "/api/recordings/library"): "recording_library",
    ("GET", "/api/recordings/live"): "recording_live",
    ("GET", "/api/history"): "history",
    ("DELETE", "/api/history"): "delete_history",
    ("GET", "/api/watchlist"): "watchlist",
    ("POST", "/api/watchlist"): "add_watchlist",
    ("DELETE", "/api/watchlist"): "delete_watchlist",
    ("POST", "/api/favchannels"): "fav_channel",
    ("GET", "/api/library"): "library_list",
    ("POST", "/api/library/add"): "library_add",
    ("POST", "/api/library/remove"): "library_remove",
    ("POST", "/api/library/add_many"): "library_add_many",
    ("POST", "/api/library/remove_many"): "library_remove_many",
    ("POST", "/api/library/move"): "library_move",
    ("POST", "/api/library/cats"): "library_cat_create",
    ("POST", "/api/library/cats/rename"): "library_cat_rename",
    ("POST", "/api/library/cats/move"): "library_cat_move",
    ("DELETE", "/api/library/cats"): "library_cat_delete",
    ("GET", "/api/replay"): "replay",
    ("POST", "/api/categories/rename"): "rename_category",
    ("GET", "/api/channels/admin"): "channels_admin",
    ("GET", "/api/standalone/export"): "standalone_export",
    ("GET", "/api/editor/channels"): "editor_channels",
    ("POST", "/api/editor/channel"): "editor_channel",
    ("GET", "/api/editor/catalog"): "editor_catalog",
    ("GET", "/api/editor/bouquet"): "editor_bouquet",
    ("GET", "/api/editor/item"): "editor_item",
    ("POST", "/api/editor/item"): "editor_item_set",
    ("POST", "/api/editor/tmdb"): "editor_tmdb",
    ("POST", "/api/editor/episode"): "editor_episode",
    ("POST", "/api/channels/edit"): "edit_channel",
    ("POST", "/api/channels/logo"): "set_channel_logo",
    ("POST", "/api/config/check"): "config_check",
    ("POST", "/api/config/read"): "config_read",
    ("POST", "/api/config/test"): "config_test",
    ("POST", "/api/config/save"): "config_save",
    ("POST", "/api/config/admin"): "config_admin",
    ("POST", "/api/backup/export"): "backup_export",
    ("POST", "/api/pair/start"): "pair_start",
    ("GET", "/api/pair/status"): "pair_status",
    ("POST", "/api/pair/hello"): "pair_hello",
    ("POST", "/api/pair/test"): "pair_test",
    ("POST", "/api/pair/add"): "pair_add",
    ("POST", "/api/backup/restore"): "backup_restore",
    ("GET", "/api/manual"): "manual_list",
    ("POST", "/api/manual/add"): "manual_add",
    ("POST", "/api/manual/import"): "manual_import",
    ("POST", "/api/manual/edit"): "manual_edit",
    ("POST", "/api/manual/remove"): "manual_remove",
    ("GET", "/api/bouquets"): "bouquets_list",
    ("POST", "/api/bouquets/create"): "bouquet_create",
    ("POST", "/api/bouquets/rename"): "bouquet_rename",
    ("DELETE", "/api/bouquets"): "bouquet_delete",
    ("POST", "/api/bouquets/move"): "bouquet_move",
    ("POST", "/api/bouquets/order"): "bouquet_order",
    ("POST", "/api/bouquets/items"): "bouquet_items",
    ("POST", "/api/bouquets/add"): "bouquet_add",
    ("POST", "/api/bouquets/remove"): "bouquet_remove",
    ("POST", "/api/bouquets/renumber"): "bouquet_renumber",
    ("POST", "/api/bouquets/number"): "bouquet_number",
    ("GET", "/api/bouquets/rule"): "bouquet_rule",
    ("GET", "/api/posters"): "posters_state",
    ("GET", "/api/home/prefs"): "home_prefs",
    ("GET", "/api/epg/info"): "epg_info",
    ("POST", "/api/home/prefs"): "home_prefs_set",
    ("POST", "/api/posters"): "posters_set",
    ("POST", "/api/bouquets/rule"): "bouquet_rule_set",
    ("POST", "/api/bouquets/preview"): "bouquet_preview",
    ("POST", "/api/bouquets/restore"): "bouquet_restore",
    ("POST", "/api/numbers/reset"): "numbers_reset",
    ("GET", "/api/rules"): "rules_list",
    ("POST", "/api/rules"): "rules_set",
    ("DELETE", "/api/rules"): "rules_delete",
    ("POST", "/api/names/reset"): "names_reset",
    ("GET", "/api/epg/sources"): "epg_sources",
    ("GET", "/api/grabber"): "grabber_status",
    ("POST", "/api/grabber/settings"): "grabber_settings",
    ("POST", "/api/grabber/start"): "grabber_start",
    ("POST", "/api/grabber/map"): "grabber_map",
    ("POST", "/api/epg/sources"): "epg_source_add",
    ("POST", "/api/epg/sources/set"): "epg_source_set",
    ("DELETE", "/api/epg/sources"): "epg_source_delete",
    ("POST", "/api/epg/refresh"): "epg_refresh",
    ("POST", "/api/epg/automap"): "epg_automap",
    ("GET", "/api/epg/search"): "epg_search",
    ("POST", "/api/epg/map"): "epg_map_set",
}


PAGE = (Path(__file__).with_name("reglages.html")).read_text(encoding="utf-8")
HOME_PAGE = (Path(__file__).with_name("accueil.html")).read_text(encoding="utf-8")
PAGE_JS = (Path(__file__).with_name("reglages.js")).read_text(encoding="utf-8")
STATIC = {"/reglages.js": PAGE_JS, "/i18n.js": (Path(__file__).with_name("i18n.js")).read_text(encoding="utf-8"),
          # remix : l'habillage commun aux pages web (barre d'icônes, barre du haut, couleurs)
          "/remix.css": (Path(__file__).with_name("remix.css")).read_text(encoding="utf-8"),
          "/remix.js": (Path(__file__).with_name("remix.js")).read_text(encoding="utf-8"),
          "/webplayer.js": (Path(__file__).with_name("webplayer.js")).read_text(encoding="utf-8")}
TRAILER_PAGE = (Path(__file__).with_name("trailer.html")).read_text(encoding="utf-8")
SETUP_PAGE = (Path(__file__).with_name("assistant.html")).read_text(encoding="utf-8")
FILES_PAGE = (Path(__file__).with_name("fichiers.html")).read_text(encoding="utf-8")
EDITOR_PAGE = (Path(__file__).with_name("editeur.html")).read_text(encoding="utf-8")
PAIR_PAGE = (Path(__file__).with_name("ajout.html")).read_text(encoding="utf-8")


MEDIA_MIME = {".mkv": "video/x-matroska", ".mp4": "video/mp4", ".m4v": "video/mp4", ".avi": "video/x-msvideo",
              ".ts": "video/mp2t", ".mov": "video/quicktime", ".m2ts": "video/mp2t", ".mpg": "video/mpeg",
              ".mpeg": "video/mpeg", ".wmv": "video/x-ms-asf", ".webm": "video/webm"}


def make_handler(app):
    token = app.cfg["server"]["token"]

    class Handler(BaseHTTPRequestHandler):
        server_version = UA
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            log.debug("%s %s", self.address_string(), fmt % args)

        def _headers(self, status, ctype, length, extra=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Access-Control-Allow-Origin", "*")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()

        def _json(self, status, payload):
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
            extra = {"Cache-Control": "no-store"}
            if len(data) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
                data = gzip.compress(data, 5)
                extra["Content-Encoding"] = "gzip"
            self._headers(status, "application/json; charset=utf-8", len(data), extra)
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Luciole-Token, X-Luciole-Unlock, X-Luciole-Admin, X-Files-Token")
            self.send_header("Access-Control-Max-Age", "86400")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _handle(self):
            url = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(url.query))
            q["_ip"] = self.client_address[0]
            q["_host"] = self.headers.get("Host") or ""
            # remix 108 : l'appareil qui demande (TV, PC, téléphone), pour répartir les abonnements entre eux
            q["_ip"] = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or self.client_address[0]
            # Le corps d'un POST est toujours lu ici, même quand la réponse n'en a pas besoin (/relay/stop, 401, 404) :
            # laissé dans la connexion (keep-alive), il se collait devant la requête suivante (« Unsupported method ('{}GET') »).
            self._raw = b""
            q["_ftok"] = self.headers.get("X-Files-Token") or q.pop("ft", None)
            if self.command in ("POST", "DELETE", "PUT") and url.path not in ("/api/art/upload", "/files/put"):
                length = to_int(self.headers.get("Content-Length"))
                self._raw = self.rfile.read(length) if length and length > 0 else b""
            if token and token not in (self.headers.get("X-Luciole-Token"), q.get("token")):
                if url.path in ("/api/art/upload", "/files/put"):
                    self.close_connection = True   # l'image n'a pas été lue : on ferme plutôt que de la laisser traîner
                return self._json(401, {"error": "jeton manquant ou incorrect"})
            # code parental : la page des réglages voit tout ; le téléviseur, seulement s'il a ouvert les verrous
            # le jeton d'ouverture vient de l'en-tête, ou de l'adresse pour les flux lus par la balise <video> de la page web
            unlock = self.headers.get("X-Luciole-Unlock") or q.pop("unlock", None)
            if lock.token_ok(unlock):
                q["_unlock"] = unlock
            lock.begin(self.headers.get("X-Luciole-Admin") == "1" or lock.token_ok(unlock),
                       admin=self.headers.get("X-Luciole-Admin") == "1")
            if url.path == "/img" and self.command == "GET":
                return self._image(q)
            if url.path in ("/", "/accueil") and self.command == "GET":
                return self._page(HOME_PAGE)
            if url.path in ("/reglages", "/reglages/") and self.command == "GET":
                return self._page(PAGE)
            if url.path in ("/assistant", "/assistant/") and self.command == "GET":
                return self._page(SETUP_PAGE)
            if url.path in ("/fichiers", "/fichiers/", "/files", "/files/") and self.command == "GET":   # /files : 1.1.0
                return self._page(FILES_PAGE)
            if url.path in ("/editeur", "/editeur/", "/editeur/bouquets", "/editeur/chaines", "/editeur/bibliotheque") \
                    and self.command == "GET":
                return self._page(EDITOR_PAGE)
            if url.path in ("/ajout", "/ajout/") and self.command == "GET":
                return self._page(PAIR_PAGE)
            if url.path == "/files/get" and self.command in ("GET", "HEAD"):
                return self._files_get(q)
            if url.path == "/files/put" and self.command == "PUT":
                return self._files_put(q)
            if url.path == "/favicon.ico":
                self._headers(204, "image/x-icon", 0)
                return
            if url.path in STATIC and self.command == "GET":
                data = STATIC[url.path].encode()
                mime = "text/css" if url.path.endswith(".css") else "application/javascript"
                self._headers(200, mime + "; charset=utf-8", len(data), {"Cache-Control": "no-store"})
                return self.wfile.write(data)
            if url.path == "/trailer" and self.command == "GET":
                return self._trailer(q)
            if url.path == "/relay/subs" and self.command == "GET":
                # sous-titres WebVTT d'une lecture en cours (le fichier grandit au fil de la lecture)
                path = relay.subs_path(q.get("sk"))
                data = b""
                if path and os.path.exists(path):
                    with open(path, "rb") as f:
                        data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/vtt; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            if url.path == "/relay" and self.command == "GET":
                return self._relay(q)
            if url.path == "/relay/stop" and self.command == "POST":
                return self._json(200, {"ok": True, "stopped": relay.stop_all()})
            if url.path.startswith("/media/") and self.command in ("GET", "HEAD"):
                return self._media(url.path[7:])
            if url.path.startswith("/rec/") and self.command in ("GET", "HEAD"):
                return self._rec(url.path[5:])
            if url.path.startswith("/keep/") and self.command in ("GET", "HEAD"):
                return self._keep(url.path[6:])
            if url.path == "/api/art/upload" and self.command == "POST":
                return self._upload(q)
            name = ROUTES.get((self.command, url.path))
            if not name:
                return self._json(404, {"error": "inconnu"})
            try:
                if self.command in ("POST", "DELETE"):
                    raw = self._raw
                    body = json.loads(raw) if raw.strip() else {}
                    if not isinstance(body, dict):
                        raise ApiError(400, "corps JSON attendu")
                    result = getattr(app, name)(q, body)
                else:
                    result = getattr(app, name)(q)
                self._json(200, result)
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except XtreamError as e:                # fournisseur (ou liste M3U) injoignable
                self._json(502, {"error": str(e)})
            except ValueError:
                self._json(400, {"error": "JSON invalide"})
            except sqlite3.OperationalError as e:
                # la base est occupée par une longue écriture (synchronisation, guide) : la page réessaie
                if "locked" in str(e) or "busy" in str(e):
                    log.warning("base occupée sur %s %s : réponse « réessayez »", self.command, url.path)
                    self._json(503, {"error": "serveur occupé, nouvel essai…", "retry": True})
                else:
                    log.exception("erreur sur %s %s", self.command, url.path)
                    self._json(500, {"error": "erreur interne"})
            except Exception:
                log.exception("erreur sur %s %s", self.command, url.path)
                self._json(500, {"error": "erreur interne"})

        def _upload(self, q):
            """Le corps de la requête est l'image elle-même, telle que le navigateur l'envoie."""
            length = to_int(self.headers.get("Content-Length"))
            if not length:
                return self._json(400, {"error": "aucun fichier reçu"})
            if length > artwork.MAX:
                self.close_connection = True   # image refusée sans la lire : la connexion ne resservira pas
                return self._json(413, {"error": "image trop lourde (maximum %d Mo)"
                                                 % (artwork.MAX // (1024 * 1024))})
            raw = self.rfile.read(length)
            try:
                self._json(200, app.art_upload(q, raw))
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except Exception:
                log.exception("envoi d'image")
                self._json(500, {"error": "erreur interne"})

        def _trailer(self, q):
            vid = _youtube_id(q.get("v"))
            if not vid:
                return self._json(404, {"error": "bande-annonce inconnue"})
            data = TRAILER_PAGE.replace("__VIDEO__", vid).encode()
            self._headers(200, "text/html; charset=utf-8", len(data), {"Cache-Control": "no-store"})
            self.wfile.write(data)

        def _page(self, page):
            data = page.encode()
            self._headers(200, "text/html; charset=utf-8", len(data), {"Cache-Control": "no-store"})
            self.wfile.write(data)

        def _relay(self, q):
            """Lecture dans la page web. mode=direct : le flux tel quel (le lecteur du navigateur le décode) ;
            mode=mp4 : ffmpeg le recopie en MP4 (vidéo telle quelle, son en AAC). Une connexion par abonnement."""
            mode = q.get("mode") or "mp4"
            what = "%s %s" % (q.get("kind") or "live", q.get("id") or "")
            try:
                t = app.relay_target(q)
            except ApiError as e:
                log.warning("lecture web %s refusée : %s", what, e)
                return self._json(e.status, {"error": str(e)})
            src, url = t["src"], t["input"]
            # le fournisseur met parfois quelques secondes à fermer la connexion précédente (lecture ou
            # téléchargement qui vient de s'arrêter) : on réessaie pendant 20 s avant d'abandonner
            deadline = time.time() + 20
            if mode == "direct":
                while True:
                    try:
                        resp, handle = relay.open_direct(src, url, ua_for(url), self.headers.get("Range"))
                        break
                    except urllib.error.HTTPError as e:
                        if time.time() < deadline and e.code in downloads.REFUSED:
                            time.sleep(2)
                            continue
                        log.warning("lecture web %s : le fournisseur refuse (code %d)", what, e.code)
                        return self._json(502, {"error": "le fournisseur refuse la lecture (code %d)" % e.code})
                    except OSError as e:
                        if time.time() < deadline:
                            time.sleep(2)
                            continue
                        log.warning("lecture web %s : fournisseur injoignable (%s)", what, e)
                        return self._json(502, {"error": "fournisseur injoignable : %s" % e})
                self.send_response(resp.status)
                for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                    if resp.headers.get(h):
                        self.send_header(h, resp.headers.get(h))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                reader = resp
            else:
                if not relay.have_ffmpeg():
                    return self._json(503, {"error": "ffmpeg n'est pas installé sur le serveur"})
                sub = q.get("sub")
                first = b""
                while True:
                    handle = relay.start(src, url, ua_for(url), ss=to_int(q.get("ss")), audio=to_int(q.get("audio")),
                                         sub=to_int(sub) if sub not in (None, "") else None, subkey=q.get("sk"))
                    first = handle.stdout.read(65536)      # ffmpeg n'a rien sorti : flux refusé ou pas encore libre
                    if first:
                        break
                    err = relay.last_error(handle)
                    relay.release(src, handle)
                    if time.time() < deadline:
                        time.sleep(2)
                        continue
                    log.warning("lecture web %s : ffmpeg n'a rien reçu (%s)", what, err or "flux vide")
                    return self._json(502, {"error": "flux indisponible" + (" : " + err if err else "")})
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                reader = handle.stdout
                try:
                    self.wfile.write(first)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    relay.release(src, handle)
                    return
            ip, held = q.get("_ip"), 0
            try:
                while True:
                    chunk = reader.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    if app._multi() and time.time() - held > 20:     # remix 108 : cet appareil lit toujours ici
                        held = time.time()
                        app._viewer_set(ip, src, 45, app._what(q.get("kind") or "live", q))
            except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
                pass                                    # le navigateur a changé de titre, avancé, ou fermé la page
            finally:
                if held:
                    app._viewer_drop(ip, src)
                relay.release(src, handle)
                if src is not None:
                    app.dl.busy.freed[src] = time.time()   # le téléchargement qui reprend laissera le temps de fermer
                    app.dl.wake.set()

        def _range(self, size):
            """(début, fin) demandés, None si la demande est invalide (réponse 416 déjà envoyée)."""
            start, end = 0, size - 1
            rng = self.headers.get("Range")
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
                if not m or (not m.group(1) and not m.group(2)) or (m.group(1) and int(m.group(1)) >= size):
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                else:
                    start = max(0, size - int(m.group(2)))
            return start, end

        def _rec(self, raw):
            """Un enregistrement terminé (/rec/12.mkv), ou celui qui s'écrit en ce moment (/rec/live/12.ts)."""
            if raw.startswith("live/"):
                return self._rec_live(to_int(raw[5:].split(".")[0]))
            r = app.db.execute("SELECT path FROM recording WHERE id=? AND state='fini'", (to_int(raw.split(".")[0]),)).fetchone()
            if not r or not r["path"] or not os.path.isfile(r["path"]):
                return self._json(404, {"error": "enregistrement introuvable"})
            return self._file(r["path"])

        def _rec_live(self, rid):
            """L'enregistrement en cours, servi au fur et à mesure qu'il s'écrit (from=live : près du direct ;
            from=start : depuis le début). Une seule connexion chez le fournisseur : celle de l'enregistrement."""
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            p = app.dl.rec_procs.get(rid)
            if not p:
                return self._json(404, {"error": "cet enregistrement n'est plus en cours"})
            proc, part = p[0], p[1]
            self.send_response(200)
            self.send_header("Content-Type", "video/mp2t")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            if self.command == "HEAD":
                return
            for _ in range(50):                         # ffmpeg crée le fichier une fois le flux reconnu
                if os.path.exists(part) or proc.poll() is not None:
                    break
                time.sleep(0.2)
            try:
                with open(part, "rb") as f:
                    if q.get("from") != "start":
                        size = os.path.getsize(part)
                        f.seek(max(0, (size - 3 * 1024 * 1024) // 188 * 188))   # ~3 Mo avant le direct, aligné sur un paquet TS
                    idle = 0
                    while True:
                        chunk = f.read(262144)
                        if chunk:
                            idle = 0
                            self.wfile.write(chunk)
                            continue
                        if proc.poll() is not None:
                            break                       # enregistrement terminé
                        idle += 1
                        if idle > 150:                  # 30 s sans rien : le flux est coupé
                            break
                        time.sleep(0.2)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

        def _keep(self, raw):
            """« Regarder et garder » : le fichier qui se télécharge, lisible pendant le téléchargement.
            Un passage pas encore reçu est demandé en priorité au fil de téléchargement, puis attendu."""
            jid = to_int(raw.split(".")[0])
            row = app.db.execute("SELECT * FROM download WHERE id=? AND watch=1", (jid,)).fetchone()
            if not row or row["state"] == "annule":
                return self._json(404, {"error": "téléchargement inconnu"})
            path = app.dl.watch_path(app.db, row)
            size = row["size"] or 0
            if row["state"] == "fini" or not size:
                if row["state"] == "fini" and os.path.isfile(path):
                    return self._file(path)
                if not size:                            # taille pas encore connue : on attend qu'elle arrive
                    for _ in range(100):
                        time.sleep(0.2)
                        row = app.db.execute("SELECT * FROM download WHERE id=?", (jid,)).fetchone()
                        if row["size"]:
                            break
                    size = row["size"] or 0
                    if not size:
                        return self._json(503, {"error": "le téléchargement ne démarre pas"})
            rg = self._range(size)
            if rg is None:
                return
            start, end = rg
            mime = MEDIA_MIME.get("." + (row["ext"] or "mkv").lower(), "application/octet-stream")
            extra = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
            if getattr(self, "_dl_name", None):
                extra["Content-Disposition"] = self._dl_name; self._dl_name = None
            if self.headers.get("Range"):
                extra["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)
            self._headers(206 if self.headers.get("Range") else 200, mime, end - start + 1, extra)
            if self.command == "HEAD":
                return
            pos, waited = start, 0.0
            try:
                fh = None
                while pos <= end:
                    covered = downloads.covered_until(app.dl.got(jid), pos)
                    if covered <= pos:
                        st = app.db.execute("SELECT state FROM download WHERE id=?", (jid,)).fetchone()
                        if not st or st["state"] == "annule":
                            break
                        if st["state"] == "fini":
                            covered = size
                        else:
                            app.dl.want[jid] = pos          # la lecture est ici : le téléchargement y va d'abord
                            app.dl.wake.set()
                            time.sleep(0.25)
                            waited += 0.25
                            if waited > 120:
                                break
                            continue
                    waited = 0.0
                    if fh is None:
                        fh = open(app.dl.watch_path(app.db, app.db.execute("SELECT * FROM download WHERE id=?",
                                                                            (jid,)).fetchone()), "rb")
                    fh.seek(pos)
                    n = min(262144, covered - pos, end + 1 - pos)
                    data = fh.read(n)
                    if not data:
                        time.sleep(0.25)
                        continue
                    self.wfile.write(data)
                    pos += len(data)
                if fh:
                    fh.close()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

        def _file(self, path):
            """Sert un fichier du serveur, en gérant les sauts dans le flux."""
            size = os.path.getsize(path)
            rg = self._range(size)
            if rg is None:
                return
            start, end = rg
            mime = (MEDIA_MIME.get(os.path.splitext(path)[1].lower()) or mimetypes.guess_type(path)[0]
                    or "application/octet-stream")
            extra = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
            if getattr(self, "_dl_name", None):
                extra["Content-Disposition"] = self._dl_name; self._dl_name = None
            if self.headers.get("Range"):
                extra["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)
            self._headers(206 if self.headers.get("Range") else 200, mime, end - start + 1, extra)
            if self.command == "HEAD":
                return
            try:
                with open(path, "rb") as fh:
                    fh.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = fh.read(min(262144, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _files_get(self, q):
            try:
                app.files.check(q.get("_ftok"))
                path = app.files.file_path(q.get("root"), q.get("path"))
            except ApiError as e:
                return self._json(e.status, {"error": str(e)})
            if q.get("dl"):
                name = os.path.basename(path)
                self._dl_name = "attachment; filename*=UTF-8''" + urllib.parse.quote(name)
            return self._file(path)

        def _files_put(self, q):
            """Envoi d'un fichier : le corps est le fichier lui-même, écrit au fur et à mesure (jamais tout en mémoire)."""
            length = to_int(self.headers.get("Content-Length"))
            try:
                app.files.check(q.get("_ftok"))
                target = app.files.upload_target(q.get("root"), q.get("path"), q.get("name"))
            except ApiError as e:
                self.close_connection = True
                return self._json(e.status, {"error": str(e)})
            part = target + ".envoi-luciole"
            try:
                with open(part, "wb") as f:
                    left = length or 0
                    while left > 0:
                        chunk = self.rfile.read(min(1048576, left))
                        if not chunk:
                            raise OSError("envoi interrompu")
                        f.write(chunk)
                        left -= len(chunk)
                os.rename(part, target)
            except OSError as e:
                self.close_connection = True
                try:
                    os.remove(part)
                except OSError:
                    pass
                log.info("fichiers : envoi de %s interrompu (%s)", q.get("name"), e)
                return self._json(500, {"error": "envoi interrompu : %s" % (getattr(e, "strerror", None) or e)})
            log.info("fichiers : envoi %s/%s/%s (%d octets)", q.get("root"), q.get("path") or "", q.get("name"), length or 0)
            return self._json(200, {"ok": True})

        def _media(self, raw):
            """Sert un fichier de la médiathèque, en gérant les sauts dans le flux."""
            f = medias.file_for(app.db, "file", to_int(raw.split(".")[0]) + medias.BASE)
            if not f or not os.path.isfile(f["path"]):
                return self._json(404, {"error": "fichier introuvable"})
            path, size = f["path"], os.path.getsize(f["path"])
            mime = MEDIA_MIME.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
            start, end = 0, size - 1
            rng = self.headers.get("Range")
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
                if not m or (not m.group(1) and not m.group(2)):
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if m.group(1):
                    start = min(int(m.group(1)), size - 1)
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                else:                                   # bytes=-500 : les derniers octets
                    start = max(0, size - int(m.group(2)))
            length = end - start + 1
            extra = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
            if rng:
                extra["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)
            self._headers(206 if rng else 200, mime, length, extra)
            if self.command == "HEAD":
                return
            try:
                with open(path, "rb") as fh:
                    fh.seek(start)
                    left = length
                    while left > 0:
                        chunk = fh.read(min(262144, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass                                    # le téléviseur a coupé : c'est normal

        def _image(self, q):
            res = app.images.get(q.get("u", ""), to_int(q.get("w"), 240), q.get("m", ""), q.get("t", ""),
                                 q.get("f", ""))
            if not res:
                return self._json(404, {"error": "image indisponible"})
            path, mime = res
            with open(path, "rb") as f:
                data = f.read()
            self._headers(200, mime, len(data), {"Cache-Control": "public, max-age=2592000, immutable"})
            self.wfile.write(data)

        do_GET = do_POST = do_DELETE = do_HEAD = do_PUT = _handle

    return Handler


NAMES_REV = "1.0"   # change quand la façon de calculer ce qui s'affiche évolue


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = load_config()
    app = Luciole(cfg)
    srv = ThreadingHTTPServer((cfg["server"]["listen"], int(cfg["server"]["port"])), make_handler(app))
    srv.daemon_threads = True
    # après une mise à jour, on recalcule une fois ce qui s'affiche
    rev = app.db.execute("SELECT v FROM meta WHERE k='names_rev'").fetchone()
    if not rev or rev[0] != NAMES_REV:
        custom.apply(app.db)
        with app.db:
            app.db.execute("INSERT OR REPLACE INTO meta VALUES ('names_rev', ?)", (NAMES_REV,))
        log.info("noms et images recalculés")
    try:                      # images d'anciennes fiches qui ne servent plus
        gone = artwork.sweep(app.db, cfg)
        if gone:
            log.info("%d image(s) personnelle(s) devenue(s) inutile(s) effacée(s)", gone)
    except OSError:
        pass
    log.info("Luciole écoute sur %s:%s", cfg["server"]["listen"], cfg["server"]["port"])
    tv = tvwake.reglages(cfg, app.db)
    if tv["auto"] and tv["host"]:
        app.start_watcher()
        log.info("démarrage automatique : %s sera réveillé sur %s", tv["app"], tv["host"])
    else:
        log.info("démarrage automatique : inactif (page de réglages, onglet Téléviseur)")
    pending = app.db.execute("SELECT v FROM meta WHERE k='sync_on_start'").fetchone()
    if pending:                                # abonnement ajouté depuis un téléphone : son catalogue tout de suite
        with app.db:
            app.db.execute("DELETE FROM meta WHERE k='sync_on_start'")
    if not app.status({})["catalog_sync"]:
        log.info("première mise en route : synchronisation du catalogue")
        app.start_sync({}, {})
    else:
        if pending:
            log.info("nouvel abonnement : synchronisation du catalogue")
            app.start_sync({}, {})
        try:                                   # règles de noms livrées depuis la dernière version
            if custom.add_new_rules(app.db):
                custom.apply(app.db)
                log.info("nouvelles règles de nettoyage des noms appliquées")
        except Exception as e:
            log.info("règles de noms : %s", e)
        app._fusion_tmdb(delay=20)             # bouquets fusionnés : refaits, puis numéros TMDB manquants
        app._poster_worker(delay=45)           # affiches TMDB des titres qui n'en ont pas encore
    grabber.scheduler(cfg, connect)            # guide récupéré chaque nuit, s'il est activé
    srv.serve_forever()


if __name__ == "__main__":
    main()
