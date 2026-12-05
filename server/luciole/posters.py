"""Affiches TMDB (remix 65).

Les affiches des fournisseurs portent souvent un bandeau collé dessus (« MULTI VFF », « VOSTFR »…) et des styles
très différents. Quand le réglage est actif, Luciole les remplace par l'affiche TMDB du titre, en français quand
elle existe, et affiche lui-même la version (VF, MULTI, VOST, 4K) en petite étiquette, lue dans le nom d'origine.

- Une affiche choisie à la main l'emporte toujours ; sans affiche TMDB, celle du fournisseur reste.
- Le titre est reconnu par son numéro TMDB (fiche du fournisseur), sinon par une recherche stricte : même titre
  et même année. Sans année ni numéro, on ne devine pas (une mauvaise affiche serait pire que le bandeau).
- Le travail se fait en arrière-plan, nouveautés et bouquets d'abord, et une seule fois par titre.
"""
import re

from .common import norm, now, title_key, year_of

META = "tmdb_posters"
RETRY = 14 * 86400                       # un titre sans affiche trouvée est réessayé au bout de deux semaines


def enabled(db):
    r = db.execute("SELECT v FROM meta WHERE k=?", (META,)).fetchone()
    return not r or r["v"] != "0"


def set_enabled(db, on):
    with db:
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (META, "1" if on else "0"))


def poster_map(db, kind):
    return {r["id"]: r["url"] for r in db.execute("SELECT id, url FROM tmdb_poster WHERE kind=? AND url != ''", (kind,))}


def size_url(img_base, path):
    """Une affiche de 500 px de large (l'« original » TMDB fait souvent 2000 × 3000)."""
    base = img_base[:-len("/original")] + "/w500" if img_base.endswith("/original") else img_base
    return base + path


def todo(db, limit=200, base=None):
    """Les titres sans affiche TMDB encore cherchée : ceux des bouquets personnels, puis les plus récents."""
    out, seen = [], set()
    cut = now() - RETRY
    for kind, col in (("vod", "added"), ("series", "updated")):
        done = {r["id"] for r in db.execute("SELECT id FROM tmdb_poster WHERE kind=? AND (url != '' OR ts > ?)", (kind, cut))}
        q = (f"SELECT t.id, t.name, t.orig_name, t.year, t.{col} AS d, "
             f"EXISTS(SELECT 1 FROM bouquet_items i JOIN bouquets b ON b.id=i.bouquet WHERE i.chan=t.id AND b.kind=?) AS mine "
             f"FROM {kind} t WHERE t.id < ? ORDER BY mine DESC, t.{col} DESC")
        for r in db.execute(q, (kind, base or 9 * 10 ** 15)):
            if r["id"] in done or (kind, r["id"]) in seen:
                continue
            seen.add((kind, r["id"]))
            out.append((kind, r))
            if len(out) >= limit * 2:
                break
    # entrelace films et séries, les bouquets d'abord
    out.sort(key=lambda x: (-x[1]["mine"], -(x[1]["d"] or 0)))
    return out[:limit]


def counts(db, base=None):
    total = sum(db.execute(f"SELECT COUNT(*) FROM {t} WHERE id < ?", (base or 9 * 10 ** 15,)).fetchone()[0]
                for t in ("vod", "series"))
    found = db.execute("SELECT COUNT(*) FROM tmdb_poster WHERE url != ''").fetchone()[0]
    tried = db.execute("SELECT COUNT(*) FROM tmdb_poster").fetchone()[0]
    return {"total": total, "found": found, "tried": tried}


def store(db, kind, item_id, tid, url):
    """Garde l'affiche trouvée et la montre tout de suite (sauf si une affiche a été choisie à la main)."""
    with db:
        db.execute("INSERT OR REPLACE INTO tmdb_poster(kind, id, tmdb, url, ts) VALUES (?,?,?,?,?)",
                   (kind, item_id, tid, url, now()))
        if url:
            db.execute(f"UPDATE {kind} SET poster=? WHERE id=? AND id NOT IN "
                       "(SELECT id FROM item_override WHERE kind=? AND COALESCE(poster, '') != '')", (url, item_id, kind))


# ---------- la version, en petite étiquette ----------
_TAGS = [("VOST", None), ("MULTI", re.compile(r"\bmulti\b")), ("VFQ", re.compile(r"\bvfq\b")),
         ("VF", re.compile(r"\b(?:vff|vfi|vf|truefrench|french)\b"))]
_4K = re.compile(r"\b(?:4k|uhd|2160p?)\b")


def vtags(orig_name, name=""):
    """Ce que disait le bandeau de l'affiche du fournisseur : la version et la 4K."""
    from .fusion import is_vost
    n = norm(orig_name or name or "")
    out = []
    if is_vost({"orig_name": orig_name, "name": name}):
        out.append("VOST")
    else:
        for label, rx in _TAGS[1:]:
            if rx.search(n):
                out.append(label)
                break
    if _4K.search(n):
        out.append("4K")
    return out
