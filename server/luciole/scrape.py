"""Infos TMDB écrites dans le dossier d'un film ou d'une série (gestionnaire de fichiers, remix 50).

Noms Kodi / Jellyfin :
  film   : movie.nfo, poster.jpg, fanart.jpg, clearlogo.png (aussi lus par Luciole, Jellyfin, Plex, Kodi)
  série  : tvshow.nfo, poster.jpg, fanart.jpg, clearlogo.png, seasonNN-poster.jpg,
           et pour chaque épisode trouvé (SxxEyy ou 1x02 dans le nom) : <nom de l'épisode>.nfo et <nom>-thumb.jpg
Avant d'écrire, les anciennes images et les anciens .nfo du dossier (et des dossiers de saison) sont supprimés.
Les vidéos et les sous-titres ne sont jamais touchés.
"""
import os
import re
import threading
import time
import urllib.request
import uuid
from xml.sax.saxutils import escape

from . import UA, library, medias

VIDEO = re.compile(r"\.(mkv|mp4|m4v|avi|ts|m2ts|mov|wmv|mpg|mpeg|webm)$", re.I)
OLD_INFO = re.compile(r"\.(jpe?g|png|webp|tbn|gif|nfo)$", re.I)
SEASON_DIR = re.compile(r"(?i)^(?:saison|season|s)\s*0*(\d{1,3})\b|^(?:specials?|sp[ée]ciaux)$")
POSTER = re.compile(r"(?i)(^|[-.])(poster|folder|cover)\.(jpe?g|png|webp)$")
TMDB_TAG = re.compile(r"(?i)[\[{]tmdb(?:id)?[-=](\d+)[\]}]")
EP = re.compile(r"(?i)S(\d{1,2})[ ._-]*E(\d{1,3})|\b(\d{1,2})x(\d{2,3})\b")


def _ep(name):
    m = EP.search(name)
    if not m:
        return None
    return (int(m.group(1) or m.group(3)), int(m.group(2) or m.group(4)))


def detect(folder):
    """« tv » si le dossier contient des saisons ou des épisodes, sinon « movie »."""
    try:
        for e in os.scandir(folder):
            if e.is_dir() and SEASON_DIR.match(e.name):
                return "tv"
            if e.is_file() and VIDEO.search(e.name) and _ep(e.name):
                return "tv"
    except OSError:
        pass
    return "movie"


EXTRAS = re.compile(r"(?i)^(extras?|bonus|featurettes?|interviews?|deleted ?scenes|behind ?the ?scenes|trailers?|"
                    r"samples?|shorts?|scenes|other|subs?|sous-titres|making-of)$")


def _stem(name):
    return re.split(r"[(\[._-]|\b(?:19|20)\d\d\b", name.lower(), maxsplit=1)[0].strip()


def state(folder):
    """Pastille du gestionnaire de fichiers (remix 86) : « ok » si le dossier d'un film ou d'une série a déjà ses
    infos (un .nfo ou une affiche), « todo » sinon, None si ce n'est pas le dossier d'un seul film ou d'une
    série : pas de vidéo ni de saison dedans, ou un dossier qui en rassemble plusieurs (« Films »)."""
    media = nfo = False
    stems = set()
    try:
        with os.scandir(folder) as it:
            for e in it:
                n = e.name
                if n.startswith((".", "@", "#")):
                    continue
                if e.is_dir():
                    if SEASON_DIR.match(n):
                        media = True
                    elif not EXTRAS.match(n):
                        try:                       # un sous-dossier qui a ses propres vidéos : une collection
                            with os.scandir(e.path) as sub:
                                if any(VIDEO.search(x.name) and not x.name.startswith(".") for x in sub):
                                    return None
                        except OSError:
                            pass
                elif n.lower().endswith(".nfo") or POSTER.search(n):
                    nfo = True
                elif VIDEO.search(n):
                    media = True
                    if not _ep(n):
                        stems.add(_stem(n))
    except OSError:
        return None
    if len(stems) > 1:                             # plusieurs films en vrac dans le même dossier
        return None
    return ("ok" if nfo else "todo") if media else None


def _x(tag, val, **attrs):
    if val in (None, "", [], 0) and tag not in ("season", "episode"):
        return ""
    a = "".join(' %s="%s"' % (k, escape(str(v), {'"': "&quot;"})) for k, v in attrs.items())
    return "  <%s%s>%s</%s>\n" % (tag, a, escape(str(val)), tag)


def _year(d):
    return (d or "")[:4]


def _crew(credits, jobs):
    return [c.get("name") for c in (credits or {}).get("crew") or [] if c.get("job") in jobs and c.get("name")]


def _actors(credits, img, n=20):
    out = ""
    for i, c in enumerate(((credits or {}).get("cast") or [])[:n]):
        out += "  <actor>\n    <name>%s</name>\n    <role>%s</role>\n    <order>%d</order>\n%s  </actor>\n" % (
            escape(c.get("name") or ""), escape(c.get("character") or ""), i,
            ("    <thumb>%s</thumb>\n" % escape(img + c["profile_path"])) if c.get("profile_path") else "")
    return out


class Scraper:
    def __init__(self, app):
        self.app = app
        self.jobs = {}

    def _tm(self):
        tm = medias.Tmdb(self.app.cfg)
        if not tm.ready():
            raise RuntimeError("aucune clé TMDB dans la configuration")
        return tm

    def search(self, folder, kind=None, query=None):
        tm = self._tm()
        kind = kind if kind in ("movie", "tv") else detect(folder)
        title, year = library.clean_title(query or os.path.basename(folder.rstrip("/")))
        res = tm.search_movie(title, year) if kind == "movie" else tm.search_tv(title, year)
        best = medias.best_match(res, title, year)          # le titre qui correspond vraiment, en premier
        if best:
            res = [best] + [r for r in res if r is not best]
        small = tm.img.rsplit("/", 1)[0] + "/w185"
        out = []
        for r in res[:12]:
            out.append({"id": r.get("id"), "title": r.get("title") or r.get("name") or "",
                        "original": r.get("original_title") or r.get("original_name") or "",
                        "year": _year(r.get("release_date") or r.get("first_air_date")),
                        "overview": r.get("overview") or "",
                        "poster": (small + r["poster_path"]) if r.get("poster_path") else ""})
        return {"kind": kind, "query": title, "year": year, "results": out}

    def images(self, kind, tid):
        """Les images TMDB proposées au choix : affiches, fonds, logos (la meilleure en premier)."""
        tm = self._tm()
        lang = (tm.lang or "fr")[:2]
        imgs = tm.images("movie" if kind == "movie" else "tv", int(tid))
        base = tm.img.rsplit("/", 1)[0]
        out = {}
        for key, textless, size in (("posters", False, "w185"), ("backdrops", True, "w300"), ("logos", False, "w185")):
            order = ({None: 0, lang: 1, "en": 2} if textless else {lang: 0, "en": 1, None: 2})
            lst = sorted(imgs.get(key) or [], key=lambda i: (order.get(i.get("iso_639_1"), 3), -(i.get("vote_average") or 0)))
            out[key] = [{"path": i["file_path"], "thumb": base + "/" + size + i["file_path"], "lang": i.get("iso_639_1") or "",
                         "w": i.get("width"), "h": i.get("height")} for i in lst[:40] if i.get("file_path")]
        return out

    def start(self, folder, kind, tid, opts=None):
        jid = uuid.uuid4().hex[:12]
        job = {"id": jid, "state": "encours", "done": 0, "total": 1, "msg": "", "written": 0, "removed": 0, "ts": time.time()}
        self.jobs = {k: v for k, v in self.jobs.items() if time.time() - v["ts"] < 3600}
        self.jobs[jid] = job
        threading.Thread(target=self._run, args=(job, folder, kind, int(tid), opts or {}), name="infos-tmdb", daemon=True).start()
        return job

    # ---------- en groupe (remix 86) ----------
    def _new_job(self, **kw):
        jid = uuid.uuid4().hex[:12]
        job = dict({"id": jid, "state": "encours", "done": 0, "total": 1, "msg": "", "written": 0, "removed": 0,
                    "ts": time.time()}, **kw)
        self.jobs = {k: v for k, v in self.jobs.items() if time.time() - v["ts"] < 3600}
        self.jobs[jid] = job
        return job

    def group_search(self, folders):
        """Aperçu : pour chaque dossier [(chemin relatif, chemin complet)], le titre TMDB trouvé tout seul
        (seulement s'il correspond vraiment : sinon, rien, et le dossier se règle à la main)."""
        self._tm()
        job = self._new_job(kind="group-search", total=len(folders), items=[])

        def run():
            for rel, full in folders:
                row = {"path": rel, "name": os.path.basename(rel), "state": state(full), "kind": detect(full), "match": None}
                try:
                    tm = self._tm()
                    tag = TMDB_TAG.search(row["name"])
                    if tag:                               # « {tmdb-64690} » dans le nom : le titre est connu
                        best = dict(tm.movie(int(tag.group(1))) if row["kind"] == "movie" else tm.tv(int(tag.group(1))))
                        best.setdefault("id", int(tag.group(1)))
                        if not (best.get("title") or best.get("name")):
                            best["title"] = library.clean_title(TMDB_TAG.sub("", row["name"]))[0]
                    else:
                        title, year = library.clean_title(TMDB_TAG.sub("", row["name"]))
                        res = tm.search_movie(title, year) if row["kind"] == "movie" else tm.search_tv(title, year)
                        best = medias.best_match(res, title, year)
                    if best:
                        small = tm.img.rsplit("/", 1)[0] + "/w185"
                        row["match"] = {"id": best.get("id"), "title": best.get("title") or best.get("name") or "",
                                        "year": _year(best.get("release_date") or best.get("first_air_date")),
                                        "poster": (small + best["poster_path"]) if best.get("poster_path") else ""}
                        fy = library.clean_title(TMDB_TAG.sub("", row["name"]))[1]
                        my = row["match"]["year"]
                        if fy and my and my.isdigit() and abs(int(my) - int(fy)) > 1 and not tag:
                            row["warn"] = "année différente du dossier (%s)" % fy
                except Exception as e:                # TMDB injoignable pour ce titre : il reste à régler à la main
                    row["error"] = str(e) or e.__class__.__name__
                job["items"].append(row)
                job["done"] += 1
            job["state"] = "fini"
        threading.Thread(target=run, name="infos-tmdb-groupe", daemon=True).start()
        return job

    def group_apply(self, todo):
        """Écrit les infos de chaque dossier [(chemin relatif, chemin complet, kind, id TMDB)], l'un après l'autre,
        avec les images choisies automatiquement (les meilleures, comme sans choix dans la fenêtre d'un dossier)."""
        job = self._new_job(kind="group-apply", total=len(todo), ok=0, errors=[], current="")

        def run():
            for rel, full, kind, tid in todo:
                job["current"] = os.path.basename(rel)
                sub = {"written": 0, "removed": 0, "done": 0, "total": 1}
                try:
                    tm = self._tm()
                    lang = (tm.lang or "fr")[:2]
                    base = tm.img.rsplit("/", 1)[0]
                    if kind == "movie":
                        self._movie(sub, tm, full, int(tid), lang, base + "/original", {})
                    else:
                        self._tv(sub, tm, full, int(tid), lang, base + "/original", base + "/w780", {})
                    job["ok"] += 1
                except Exception as e:
                    job["errors"].append({"path": rel, "error": str(e) or e.__class__.__name__})
                job["written"] += sub["written"]; job["removed"] += sub["removed"]
                job["done"] += 1
            job["current"] = ""
            job["state"] = "fini"
        threading.Thread(target=run, name="infos-tmdb-groupe", daemon=True).start()
        return job

    # ---------- écriture ----------
    def _get_img(self, url, dest, job):
        if not url:
            return
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        tmp = dest + ".tmp-luciole"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
        job["written"] += 1

    def _put(self, path, text, job):
        tmp = path + ".tmp-luciole"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        job["written"] += 1

    @staticmethod
    def _clean(folder, job):
        for e in os.scandir(folder):
            if e.is_file() and OLD_INFO.search(e.name):
                try:
                    os.remove(e.path)
                    job["removed"] += 1
                except OSError:
                    pass

    @staticmethod
    def _best(imgs, key, lang, textless_first):
        order = ({None: 0, lang: 1, "en": 2} if textless_first else {lang: 0, "en": 1, None: 2})
        lst = sorted((imgs or {}).get(key) or [], key=lambda i: (order.get(i.get("iso_639_1"), 3), -(i.get("vote_average") or 0)))
        return lst[0].get("file_path") if lst else ""

    def _run(self, job, folder, kind, tid, opts):
        try:
            tm = self._tm()
            lang = (tm.lang or "fr")[:2]
            orig = tm.img.rsplit("/", 1)[0] + "/original"
            mid = tm.img.rsplit("/", 1)[0] + "/w780"
            if kind == "movie":
                self._movie(job, tm, folder, tid, lang, orig, opts)
            else:
                self._tv(job, tm, folder, tid, lang, orig, mid, opts)
            job["state"] = "fini"
        except Exception as e:                     # TMDB injoignable, disque plein, droits…
            job["state"] = "erreur"
            job["msg"] = str(e) or e.__class__.__name__

    @staticmethod
    def _choice(opts, key, auto):
        """Image choisie dans la page : son chemin TMDB ; '' = ne pas l'écrire ; absent = la meilleure."""
        v = opts.get(key)
        return auto if v is None else v

    def _movie(self, job, tm, folder, tid, lang, orig, opts):
        job["total"] = 5
        d = tm.movie(tid); job["done"] = 1
        imgs = tm.images("movie", tid); job["done"] = 2
        self._clean(folder, job)
        cr = d.get("credits") or {}
        nfo = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<movie>\n'
        nfo += _x("title", d.get("title")) + _x("originaltitle", d.get("original_title"))
        nfo += _x("year", _year(d.get("release_date"))) + _x("premiered", d.get("release_date"))
        nfo += _x("plot", d.get("overview")) + _x("tagline", d.get("tagline")) + _x("runtime", d.get("runtime"))
        if d.get("vote_average"):
            nfo += '  <ratings>\n    <rating name="themoviedb" max="10" default="true">\n      <value>%s</value>\n      <votes>%s</votes>\n    </rating>\n  </ratings>\n' % (
                d.get("vote_average"), d.get("vote_count") or 0)
        nfo += "".join(_x("genre", g.get("name")) for g in d.get("genres") or [])
        nfo += "".join(_x("studio", c.get("name")) for c in (d.get("production_companies") or [])[:3])
        nfo += "".join(_x("country", c.get("name")) for c in d.get("production_countries") or [])
        nfo += "".join(_x("director", n) for n in _crew(cr, ("Director",)))
        nfo += "".join(_x("credits", n) for n in _crew(cr, ("Screenplay", "Writer", "Novel"))[:4])
        if d.get("belongs_to_collection"):
            nfo += "  <set>\n    <name>%s</name>\n  </set>\n" % escape(d["belongs_to_collection"].get("name") or "")
        nfo += _x("uniqueid", tid, type="tmdb", default="true") + _x("uniqueid", d.get("imdb_id"), type="imdb")
        nfo += _x("tmdbid", tid) + _x("imdbid", d.get("imdb_id"))
        nfo += _actors(cr, orig) + "</movie>\n"
        # noms standard, reconnus par Jellyfin, Plex et Kodi, et valables pour toutes les versions du film
        name = lambda suffix, std: os.path.join(folder, std)
        if opts.get("nfo", True):
            self._put(name(".nfo", "movie.nfo"), nfo, job)
        job["done"] = 3
        p = self._choice(opts, "poster", self._best(imgs, "posters", lang, False) or d.get("poster_path"))
        if p:
            self._get_img(orig + p, name("-poster.jpg", "poster.jpg"), job)
        f = self._choice(opts, "fanart", self._best(imgs, "backdrops", lang, True) or d.get("backdrop_path"))
        if f:
            self._get_img(orig + f, name("-fanart.jpg", "fanart.jpg"), job)
        job["done"] = 4
        logo = self._choice(opts, "logo", medias.pick_logo(imgs, lang))
        if logo:
            self._get_img(orig + logo, name("-clearlogo.png", "clearlogo.png"), job)
        job["done"] = 5

    def _tv(self, job, tm, folder, tid, lang, orig, mid, opts):
        # où sont les épisodes : le dossier de la série et ses dossiers de saison
        dirs = [folder] + [e.path for e in os.scandir(folder) if e.is_dir() and SEASON_DIR.match(e.name)]
        eps = []
        for dpath in dirs:
            for e in os.scandir(dpath):
                if e.is_file() and VIDEO.search(e.name):
                    se = _ep(e.name)
                    if se:
                        eps.append((se[0], se[1], e.path))
        seasons = sorted({s for s, _, _ in eps} | {int(m.group(1)) for m in (SEASON_DIR.match(os.path.basename(x)) for x in dirs[1:]) if m and m.group(1)})
        job["total"] = 4 + len(seasons) + len(eps)
        d = tm.tv(tid); job["done"] = 1
        imgs = tm.images("tv", tid); job["done"] = 2
        for dpath in dirs:
            self._clean(dpath, job)
        cr = d.get("credits") or {}
        nfo = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<tvshow>\n'
        nfo += _x("title", d.get("name")) + _x("originaltitle", d.get("original_name"))
        nfo += _x("year", _year(d.get("first_air_date"))) + _x("premiered", d.get("first_air_date"))
        nfo += _x("plot", d.get("overview")) + _x("status", d.get("status"))
        if d.get("vote_average"):
            nfo += '  <ratings>\n    <rating name="themoviedb" max="10" default="true">\n      <value>%s</value>\n      <votes>%s</votes>\n    </rating>\n  </ratings>\n' % (
                d.get("vote_average"), d.get("vote_count") or 0)
        nfo += "".join(_x("genre", g.get("name")) for g in d.get("genres") or [])
        nfo += "".join(_x("studio", c.get("name")) for c in (d.get("networks") or [])[:2])
        nfo += _x("uniqueid", tid, type="tmdb", default="true") + _x("tmdbid", tid)
        nfo += _actors(cr, orig) + "</tvshow>\n"
        if opts.get("nfo", True):
            self._put(os.path.join(folder, "tvshow.nfo"), nfo, job)
        p = self._choice(opts, "poster", self._best(imgs, "posters", lang, False) or d.get("poster_path"))
        if p:
            self._get_img(orig + p, os.path.join(folder, "poster.jpg"), job)
        f = self._choice(opts, "fanart", self._best(imgs, "backdrops", lang, True) or d.get("backdrop_path"))
        if f:
            self._get_img(orig + f, os.path.join(folder, "fanart.jpg"), job)
        logo = self._choice(opts, "logo", medias.pick_logo(imgs, lang))
        if logo:
            self._get_img(orig + logo, os.path.join(folder, "clearlogo.png"), job)
        want_seasons, want_eps = opts.get("seasons", True), opts.get("episodes", True)
        job["done"] = 4
        show = d.get("name") or ""
        for n in seasons:
            try:
                sd = tm.season(tid, n)
            except Exception:
                sd = {}
            job["done"] += 1
            if want_seasons and sd.get("poster_path"):
                name = "season-specials-poster.jpg" if n == 0 else "season%02d-poster.jpg" % n
                try:
                    self._get_img(tm.poster(sd["poster_path"]), os.path.join(folder, name), job)
                except Exception:
                    pass
            byep = {e.get("episode_number"): e for e in sd.get("episodes") or []}
            for s, en, path in [x for x in eps if x[0] == n]:
                ep = byep.get(en) if want_eps else None
                base = os.path.splitext(path)[0]
                if ep:
                    x = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<episodedetails>\n'
                    x += _x("title", ep.get("name")) + _x("showtitle", show) + _x("season", s) + _x("episode", en)
                    x += _x("plot", ep.get("overview")) + _x("aired", ep.get("air_date")) + _x("runtime", ep.get("runtime"))
                    if ep.get("vote_average"):
                        x += '  <ratings>\n    <rating name="themoviedb" max="10" default="true">\n      <value>%s</value>\n      <votes>%s</votes>\n    </rating>\n  </ratings>\n' % (
                            ep.get("vote_average"), ep.get("vote_count") or 0)
                    x += "".join(_x("director", c.get("name")) for c in ep.get("crew") or [] if c.get("job") == "Director")
                    x += "".join(_x("credits", c.get("name")) for c in ep.get("crew") or [] if c.get("job") in ("Writer", "Screenplay"))
                    x += _x("uniqueid", ep.get("id"), type="tmdb", default="true") + "</episodedetails>\n"
                    self._put(base + ".nfo", x, job)
                    if ep.get("still_path"):
                        try:
                            self._get_img(mid + ep["still_path"], base + "-thumb.jpg", job)
                        except Exception:
                            pass
                job["done"] += 1
        job["done"] = job["total"]
