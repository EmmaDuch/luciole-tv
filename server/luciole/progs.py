"""Fiches des programmes du guide (remix 70).

Le guide (EPG) donne un titre, un horaire, parfois un résumé et une catégorie (« Film », « Série »…). Pour un film
ou une série, Luciole cherche la fiche TMDB du titre : affiche, fond, résumé, genres, note, distribution. Pour une
émission (magazine, jeu, divertissement, documentaire…), TMDB est souvent pauvre : si une clé TheTVDB est
renseignée, Luciole la cherche aussi là-bas.

Prudence avant tout : seul un titre identique (titre français ou original) est retenu, sinon rien n'est affiché.
Les réponses sont gardées en base (30 jours ; un titre introuvable est redemandé au bout de 3 jours).
"""
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from . import UA
from .common import norm, now, to_int

TVDB_API = "https://api4.thetvdb.com/v4"
KEEP, MISS = 30 * 86400, 3 * 86400

_MOVIE = re.compile(r"film|movie|cin[ée]ma|t[ée]l[ée]film")
_TV = re.compile(r"s[ée]rie|series|feuilleton|sitcom|saga|soap|dessins? anim|animation|anime|telenovela")
_SHOW = re.compile(r"magazine|divertissement|jeu|game|[ée]mission|documentaire|documentary|talk|vari[ée]t|r[ée]alit|"
                   r"reality|cuisine|d[ée]couverte|entertainment|show|culture|histoire|nature|voyage")
_SKIP = re.compile(r"journal|info|news|m[ée]t[ée]o|weather|sport|match|direct|live|messe|loterie|tirage|f[ée]rmeture|fin des programmes")


def classify(categ, title=""):
    """movie, tv (série), show (émission) ou None (journal, sport… : pas de fiche à chercher)."""
    c = norm(categ or "")
    if _MOVIE.search(c):
        return "movie"
    if _TV.search(c):
        return "tv"
    if _SKIP.search(c) or _SKIP.search(norm(title or "")):
        return None
    if _SHOW.search(c):
        return "show"
    return "tv" if not c else None       # sans catégorie : on tente une série (exact seulement)


def clean(title):
    """Le titre du programme sans saison, épisode, « (rediffusion) », « Ciné : »…"""
    t = re.sub(r"^\s*(?:cin[ée]ma|cin[ée]|film|t[ée]l[ée]film|s[ée]rie)\s*:\s*", "", title or "", flags=re.I)
    t = re.sub(r"\s*[\(\[](?:rediff(?:usion)?|in[ée]dit|vost?(?:fr)?|vm|multi|hd|direct|live)[\)\]]\s*", " ", t, flags=re.I)
    t = re.sub(r"\s*[-:,]?\s*\b(?:S\d{1,2}\s*E\d{1,3}|saison\s*\d+.*|[ée]pisode\s*\d+.*|ep\.?\s*\d+.*)$", "", t, flags=re.I)
    t = re.sub(r"\s*\(\d+/\d+\)\s*$", "", t)
    return re.sub(r"\s{2,}", " ", t).strip(" -:")


def year_in(desc):
    m = re.search(r"\b(19[2-9]\d|20[0-4]\d)\b", desc or "")
    return int(m.group(1)) if m else None


def _same(a, b):
    k = lambda x: " ".join(re.sub(r"[^a-z0-9]+", " ", norm(x or "")).split())
    return bool(k(a)) and k(a) == k(b)


def _exact(results, title, year=None, fields=("title", "name", "original_title", "original_name")):
    """Le résultat dont le titre est exactement celui cherché ; l'année (± 1) départage s'il y en a plusieurs."""
    hits = [r for r in results or [] if any(_same(r.get(f), title) for f in fields)]
    if year and len(hits) > 1:
        def ry(r):
            return to_int((r.get("release_date") or r.get("first_air_date") or str(r.get("year") or ""))[:4])
        near = [r for r in hits if ry(r) and abs(ry(r) - year) <= 1]
        hits = near or hits
    return hits[0] if hits else None


class TvdbError(Exception):
    pass


class Tvdb:
    """TheTVDB v4 : une clé de projet (et, pour une clé personnelle, le code PIN de l'abonné)."""
    _lock = threading.Lock()

    def __init__(self, cfg, db=None):
        m = cfg.get("medias", {})
        self.key = (m.get("tvdb_key") or "").strip()
        self.pin = (m.get("tvdb_pin") or "").strip()
        self.base = (m.get("tvdb_api") or TVDB_API).rstrip("/")
        self.timeout = to_int(m.get("timeout"), 20)
        self.lang = {"fr": "fra", "en": "eng", "nl": "nld", "de": "deu", "es": "spa", "it": "ita"}.get(
            (m.get("langue") or "fr")[:2], "fra")
        self.db = db

    def ready(self):
        return bool(self.key)

    def _call(self, method, path, body=None, token=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"User-Agent": UA, "Accept": "application/json",
                                              "Content-Type": "application/json",
                                              **({"Authorization": "Bearer " + token} if token else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise TvdbError("TheTVDB a répondu %s" % e.code)
        except Exception as e:
            raise TvdbError(str(e) or e.__class__.__name__)

    def token(self, fresh=False):
        """Le jeton de connexion, valable un mois : gardé en base, refait au bout de 25 jours."""
        with self._lock:
            if self.db is not None and not fresh:
                r = self.db.execute("SELECT v FROM meta WHERE k='tvdb_token'").fetchone()
                if r:
                    try:
                        t = json.loads(r["v"])
                        if t.get("key") == self.key[-6:] and now() - t.get("ts", 0) < 25 * 86400:
                            return t["token"]
                    except (ValueError, KeyError):
                        pass
            body = {"apikey": self.key}
            if self.pin:
                body["pin"] = self.pin
            tok = ((self._call("POST", "/login", body).get("data") or {}).get("token") or "")
            if not tok:
                raise TvdbError("TheTVDB : connexion refusée")
            if self.db is not None:
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO meta VALUES ('tvdb_token', ?)",
                                    (json.dumps({"token": tok, "ts": now(), "key": self.key[-6:]}),))
            return tok

    def search(self, title, kind="series"):
        q = "/search?" + urllib.parse.urlencode({"query": title, "type": kind, "limit": 10})
        try:
            d = self._call("GET", q, token=self.token())
        except TvdbError as e:
            if "401" not in str(e):
                raise
            d = self._call("GET", q, token=self.token(fresh=True))     # jeton expiré : une seconde chance
        return d.get("data") or []

    def find(self, title):
        """La fiche d'une émission ou d'une série : titre exact (ou sa traduction dans la langue choisie)."""
        res = self.search(title)
        hit = None
        for r in res:
            names = [r.get("name")] + list((r.get("translations") or {}).values()) + list(r.get("aliases") or [])
            if any(_same(n, title) for n in names if isinstance(n, str)):
                hit = r
                break
        if not hit:
            return None
        ov = (hit.get("overviews") or {}).get(self.lang) or hit.get("overview") or ""
        name = (hit.get("translations") or {}).get(self.lang) or hit.get("name") or title
        return {"source": "tvdb", "kind": "tv", "id": str(hit.get("tvdb_id") or hit.get("id") or ""),
                "title": name, "year": to_int(hit.get("year")) or None, "overview": ov.strip(),
                "genres": [g for g in (hit.get("genres") or []) if isinstance(g, str)][:3],
                "poster": hit.get("image_url") or hit.get("thumbnail") or "", "backdrop": "", "rating": None,
                "cast": [], "director": ""}


def _tmdb_card(tm, kind, tid):
    d = tm._get("/%s/%d" % (kind, tid), append_to_response="credits")
    cast = [c.get("name") for c in ((d.get("credits") or {}).get("cast") or [])[:5] if c.get("name")]
    if kind == "movie":
        who = ", ".join(c.get("name") for c in ((d.get("credits") or {}).get("crew") or [])
                        if c.get("job") == "Director" and c.get("name"))[:80]
    else:
        who = ", ".join(c.get("name") for c in (d.get("created_by") or []) if c.get("name"))[:80]
    ov = (d.get("overview") or "").strip()
    if not ov and (tm.lang or "fr")[:2] != "en":
        try:
            ov = tm.overview(kind, tid, "en-US")
        except Exception:
            ov = ""
    return {"source": "tmdb", "kind": kind, "id": str(tid),
            "title": d.get("title") or d.get("name") or "",
            "year": to_int((d.get("release_date") or d.get("first_air_date") or "")[:4]) or None,
            "overview": ov, "genres": [g.get("name") for g in (d.get("genres") or [])[:3] if g.get("name")],
            "rating": round(float(d.get("vote_average") or 0), 1) or None,
            "poster": tm.poster(d.get("poster_path")), "backdrop": tm.poster(d.get("backdrop_path")),
            "cast": cast, "director": who}


def lookup(db, cfg, title, categ="", desc=""):
    """La fiche TMDB (ou TheTVDB) d'un programme du guide, ou None. Gardée en base."""
    from . import medias
    kind = classify(categ, title)
    t = clean(title)
    if not kind or len(t) < 2:
        return None
    year = year_in(desc) if kind == "movie" else None
    key = "%s|%s|%s" % (kind, norm(t), year or "")
    r = db.execute("SELECT json, ts FROM epg_info WHERE key=?", (key,)).fetchone()
    if r:
        card = json.loads(r["json"]) if r["json"] else None
        if now() - r["ts"] < (KEEP if card else MISS):
            return card
    tm, tv = medias.Tmdb(cfg), Tvdb(cfg, db)
    card, failed = None, False
    try:
        if tm.ready():
            if kind == "movie":
                hit = _exact(tm.search_movie(t, year), t, year)
                card = _tmdb_card(tm, "movie", to_int(hit["id"])) if hit else None
            else:
                hit = _exact(tm.search_tv(t), t)
                card = _tmdb_card(tm, "tv", to_int(hit["id"])) if hit else None
    except Exception:
        failed = True
    if (not card or not card.get("overview")) and kind in ("tv", "show") and tv.ready():
        try:
            alt = tv.find(t)
            if alt and (not card or alt.get("overview")):
                card = alt if not card else dict(card, overview=alt["overview"], source="tmdb+tvdb")
        except Exception:
            failed = True
    if card is None and failed:
        return None                       # panne : rien de gardé, on redemandera
    with db:
        db.execute("INSERT OR REPLACE INTO epg_info(key, json, ts) VALUES (?,?,?)",
                   (key, json.dumps(card) if card else "", now()))
    return card
