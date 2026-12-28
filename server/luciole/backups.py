"""Sources de secours d'une chaîne (remix 39).

Une chaîne peut avoir, dans l'ordre, d'autres sources : la même chaîne chez un autre fournisseur, ou dans une
autre qualité (FHD, puis HD, puis SD). La TV démarre sur la première source fiable et passe toute seule à la
suivante quand l'image se coupe ou se fige. Chaque coupure est notée : une source qui a coupé plusieurs fois
dans la journée passe en dernier au démarrage suivant.
"""
import re

from .common import norm, now

FAILS_DAY = 3            # coupures (en FAILS_HOURS heures) à partir desquelles une source passe en dernier
FAILS_HOURS = 3
_PREFIX = re.compile(r"^\s*(?:(?:\[[^\]]*\]|\([^)]*\)|[a-z]{2,3}(?:\s*[|:]\s*|\s+-\s+))\s*)+")
_QUAL = re.compile(r"\b(?:4k|uhd|fhd|hd|sd|hevc|h ?26[45]|x26[45]|50 ?fps|60 ?fps|backup|multi(?:audio)?)\b")
_Q_RANK = {"FHD": 0, "4K": 1, "HD": 2, "SD": 3, "": 4}


def key(name):
    """Le nom de la chaîne sans pays, sans qualité : « FR | TF1 FHD » et « TF1 HD » donnent « tf1 »."""
    n = norm(name)
    n = _PREFIX.sub("", n)
    n = _QUAL.sub(" ", n)
    n = re.sub(r"[^a-z0-9+]+", " ", n)
    return " ".join(n.split())


def quality(name):
    n = " " + norm(name) + " "
    for tag, q in ((" 4k", "4K"), (" uhd", "4K"), (" fhd", "FHD"), (" hd", "HD"), (" sd", "SD")):
        if re.search(r"\b" + tag.strip() + r"\b", n):
            return q
    return ""


def alternates(db, chan):
    return [r["alt"] for r in db.execute("SELECT alt FROM chan_backup WHERE chan=? ORDER BY pos", (chan,))]


def set_alternates(db, chan, alts):
    seen, clean = {chan}, []
    for a in alts:
        try:
            a = int(a)
        except (TypeError, ValueError):
            continue
        if a not in seen and db.execute("SELECT 1 FROM live WHERE id=?", (a,)).fetchone():
            seen.add(a)
            clean.append(a)
    with db:
        db.execute("DELETE FROM chan_backup WHERE chan=?", (chan,))
        db.executemany("INSERT INTO chan_backup(chan, alt, pos) VALUES (?,?,?)",
                       [(chan, a, i) for i, a in enumerate(clean)])
    return clean


def fails(db, chan, hours=24):
    return db.execute("SELECT COUNT(*) n FROM chan_fail WHERE chan=? AND ts>?", (chan, now() - hours * 3600)).fetchone()["n"]


def note_fail(db, chan):
    with db:
        db.execute("INSERT INTO chan_fail(chan, ts) VALUES (?,?)", (chan, now()))
        db.execute("DELETE FROM chan_fail WHERE ts<?", (now() - 7 * 86400,))


def order(db, chan, skip=()):
    """Les sources à essayer, dans l'ordre : l'ordre choisi, sauf celles qui ont trop coupé aujourd'hui
    (passées en dernier) et celles déjà essayées sans succès (skip)."""
    srcs = [chan] + alternates(db, chan)
    ok = [s for s in srcs if s not in skip]
    # remix 105 : sur 3 h seulement (24 h avant) : une source principale revient vite en tête une fois réparée
    return sorted(ok, key=lambda s: fails(db, s, hours=FAILS_HOURS) >= FAILS_DAY)      # tri stable


def describe(db, ids):
    """Nom, fournisseur, qualité et coupures récentes de chaque source."""
    out = []
    for i in ids:
        r = db.execute("SELECT l.id, COALESCE(o.name, l.name) name, l.orig_name, l.src, p.name pname, p.slug "
                       "FROM live l LEFT JOIN chan_override o ON o.id=l.id LEFT JOIN provider p ON p.src=l.src "
                       "WHERE l.id=?", (i,)).fetchone()
        if not r:
            continue
        out.append({"id": r["id"], "name": r["name"], "provider": r["pname"] or r["slug"] or "",
                    "quality": quality(r["orig_name"] or r["name"]), "fails": fails(db, r["id"])})
    return out


def suggest(db, chan, limit=12):
    """La même chaîne ailleurs : même nom une fois le pays et la qualité retirés."""
    r = db.execute("SELECT name, orig_name FROM live WHERE id=?", (chan,)).fetchone()
    if not r:
        return []
    keys = {key(r["orig_name"] or ""), key(r["name"] or "")} - {""}
    if not keys:
        return []
    taken = set([chan] + alternates(db, chan))
    found = []
    for c in db.execute("SELECT l.id, l.name, l.orig_name, l.src FROM live l"):
        if c["id"] in taken:
            continue
        if key(c["orig_name"] or "") in keys or key(c["name"] or "") in keys:
            found.append(c)
    main_src = db.execute("SELECT src FROM live WHERE id=?", (chan,)).fetchone()["src"]
    # d'abord un autre fournisseur (une coupure chez l'un ne touche pas l'autre), puis la meilleure qualité
    found.sort(key=lambda c: (c["src"] == main_src, _Q_RANK[quality(c["orig_name"] or c["name"])], c["name"]))
    return describe(db, [c["id"] for c in found[:limit]])
