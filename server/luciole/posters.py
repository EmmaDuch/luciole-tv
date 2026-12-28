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
# remix 131 : une nouveauté (arrivée il y a moins de 2 mois) est réessayée tous les 2 jours : sa fiche TMDB, et
# surtout son affiche française, apparaissent souvent quelques jours après sa sortie
RECENT = 60 * 86400
RETRY_RECENT = 2 * 86400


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


def queue(db, base=None):
    """Tous les titres dont l'affiche TMDB reste à chercher, dans l'ordre : ceux des bouquets personnels, puis du
    plus récent au plus ancien. Calculée une fois par passage (le catalogue peut compter 150 000 titres)."""
    base = base or 9 * 10 ** 15
    t = now()
    cut, cut_recent, young = t - RETRY, t - RETRY_RECENT, t - RECENT
    out = []
    mine = set()
    for r in db.execute("SELECT DISTINCT b.kind, i.chan FROM bouquet_items i JOIN bouquets b ON b.id=i.bouquet "
                        "WHERE b.kind IN ('vod', 'series')"):
        mine.add((r["kind"], r["chan"]))
    done, missed = set(), {}
    for r in db.execute("SELECT kind, id, url, ts FROM tmdb_poster WHERE url != '' OR ts > ?", (cut,)):
        if r["url"]:
            done.add((r["kind"], r["id"]))
        else:
            missed[(r["kind"], r["id"])] = r["ts"] or 0
    rest = []
    for kind, col in (("vod", "added"), ("series", "updated")):
        # seulement ce qu'on voit : les catégories non masquées (Réglages › Éditeur IPTV) ; les titres de vos
        # bouquets passent en plus, même pris dans une catégorie masquée
        for r in db.execute(f"SELECT t.id, t.{col} AS d, COALESCE(c.hidden, 0) AS hidden FROM {kind} t "
                            f"LEFT JOIN categories c ON c.id = t.cat AND c.kind = ? WHERE t.id < ?", (kind, base)):
            k = (kind, r["id"])
            if k in done:
                continue
            if k in missed and (missed[k] > cut_recent or (r["d"] or 0) < young):
                continue                         # raté récemment : réessayé plus tard (2 jours ou 2 semaines)
            if k in mine:
                out.append((kind, r["id"], True))
            elif r["hidden"]:
                continue
            else:
                rest.append((r["d"] or 0, kind, r["id"]))
    rest.sort(reverse=True)
    return out + [(k, i, False) for _d, k, i in rest]


def counts(db, base=None):
    """Les titres concernés (catégories non masquées et bouquets personnels), et parmi eux ceux déjà parcourus et
    ceux qui ont une affiche TMDB."""
    base = base or 9 * 10 ** 15
    total = found = tried = 0
    for t in ("vod", "series"):
        r = db.execute(
            f"SELECT COUNT(*) AS n, COUNT(p.id) AS tried, SUM(CASE WHEN p.url != '' THEN 1 ELSE 0 END) AS found "
            f"FROM {t} x LEFT JOIN categories c ON c.id = x.cat AND c.kind = ? "
            f"LEFT JOIN tmdb_poster p ON p.kind = ? AND p.id = x.id "
            f"WHERE x.id < ? AND (COALESCE(c.hidden, 0) = 0 OR x.id IN (SELECT i.chan FROM bouquet_items i "
            f"JOIN bouquets b ON b.id = i.bouquet WHERE b.kind = ?))", (t, t, base, t)).fetchone()
        total += r["n"] or 0
        tried += r["tried"] or 0
        found += r["found"] or 0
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
