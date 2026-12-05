"""Bouquets fusionnés (remix 59).

Un bouquet personnel peut « suivre » des catégories de un ou plusieurs fournisseurs : par exemple les deux
« Nouveautés films », ou « Policier » chez l'un et « Thriller » chez l'autre, réunis sous le nom qu'on veut.
À chaque synchronisation, son contenu est refait à partir de ces catégories :
- ce que le fournisseur ajoute arrive, ce qu'il retire disparaît ;
- un même titre présent deux fois (deux fournisseurs, ou deux qualités) n'apparaît qu'une fois ;
- ce qu'on a retiré à la main reste retiré (retenu par son titre, pas par son numéro chez le fournisseur) ;
- ce qu'on a ajouté à la main reste.

Pour les chaînes, les doublons écartés peuvent devenir les sources de secours de la chaîne gardée.
"""
import json
import re

from . import backups
from .common import norm, now, title_key, year_of

PREFERS = ("quality", "provider")
LANGS = ("all", "fr", "vost")
# version originale sous-titrée : « (VOST) », « VOSTFR », « [VO] », « | ST », « SUB »…
_VOST = re.compile(r"\bvost(?:fr|a|en)?\b|\bsub(?:bed|s|titled)?\b|[\[(|]\s*(?:vo|st|vosta?)\s*[\])|]|\b(?:vo|st)\s*$")


def is_vost(r):
    """Le titre est-il une version originale sous-titrée ? (lu dans son nom chez le fournisseur)"""
    return any(_VOST.search(norm(n or "")) for n in {r["orig_name"], r["name"]})
ORDERS = ("new", "alpha", "provider", "manual")
_Q = [(re.compile(r"\b(?:fhd|1080p?|full ?hd)\b"), 0), (re.compile(r"\b(?:4k|uhd|2160p?)\b"), 1),
      (re.compile(r"\b(?:hd|720p?)\b"), 2), (re.compile(r"\bsd\b|\b(?:480|576)p?\b"), 4)]


def qrank(name):
    """Rang de qualité lu dans le nom : FHD d'abord (ce que la TV lit le mieux), puis 4K, HD, sans mention, SD."""
    n = norm(name)
    for rx, r in _Q:
        if rx.search(n):
            return r
    return 3


def default_order(kind):
    return "provider" if kind == "live" else "new"


def get_rule(db, bid):
    r = db.execute("SELECT * FROM bouquet_rule WHERE bouquet=?", (bid,)).fetchone()
    if not r:
        return None
    try:
        cats = [str(c) for c in json.loads(r["cats"] or "[]")]
    except ValueError:
        cats = []
    prefer = r["prefer"] or "quality"
    return {"cats": cats, "dedupe": bool(r["dedupe"]), "prefer": prefer, "ord": r["ord"] or "new",
            "backup": bool(r["backup"]), "lang": r["lang"] if r["lang"] in LANGS else "all",
            "last": r["last"], "count": r["count"], "dups": r["dups"] or 0}


def rules(db):
    return {r["bouquet"]: get_rule(db, r["bouquet"]) for r in db.execute("SELECT bouquet FROM bouquet_rule")}


def clean_rule(rule, kind):
    """Vérifie et complète une règle envoyée par la page Réglages."""
    cats = [str(c) for c in (rule.get("cats") or []) if str(c).strip()]
    if not cats:
        raise ValueError("choisissez au moins une catégorie")
    prefer = str(rule.get("prefer") or "quality")
    if prefer not in PREFERS and not re.fullmatch(r"src:\d+", prefer):
        raise ValueError("préférence inconnue")
    ord_ = str(rule.get("ord") or default_order(kind))
    if ord_ not in ORDERS:
        raise ValueError("ordre inconnu")
    lang = str(rule.get("lang") or "all")
    if lang not in LANGS or kind == "live":
        lang = "all"
    return {"cats": cats, "dedupe": bool(rule.get("dedupe", True)), "prefer": prefer, "ord": ord_,
            "backup": bool(rule.get("backup", True)), "lang": lang}


def set_rule(db, bid, rule):
    """Enregistre la règle (None : le bouquet ne suit plus rien et garde son contenu actuel)."""
    with db:
        if rule is None:
            db.execute("DELETE FROM bouquet_rule WHERE bouquet=?", (bid,))
            db.execute("DELETE FROM bouquet_excl WHERE bouquet=?", (bid,))
            db.execute("DELETE FROM bouquet_pin WHERE bouquet=?", (bid,))
            return
        db.execute("INSERT INTO bouquet_rule(bouquet, cats, dedupe, prefer, ord, backup, lang) VALUES (?,?,?,?,?,?,?) "
                   "ON CONFLICT(bouquet) DO UPDATE SET cats=excluded.cats, dedupe=excluded.dedupe, "
                   "prefer=excluded.prefer, ord=excluded.ord, backup=excluded.backup, lang=excluded.lang",
                   (bid, json.dumps(rule["cats"]), int(rule["dedupe"]), rule["prefer"], rule["ord"],
                    int(rule["backup"]), rule.get("lang", "all")))


def forget(db, bid):
    with db:
        for t in ("bouquet_rule", "bouquet_excl", "bouquet_pin"):
            db.execute(f"DELETE FROM {t} WHERE bouquet=?", (bid,))


# ---------- reconnaître un même titre ----------
def _year(r):
    try:
        y = r["year"]
    except (IndexError, KeyError):
        y = None
    return y or year_of(r["orig_name"] or r["name"]) or None


def item_key(kind, r, dedupe=True):
    """La clé qui retient un titre retiré à la main ; avec le dédoublonnage, c'est aussi celle des doublons."""
    if not dedupe:
        return "id:%d" % r["id"]
    if kind == "live":
        return "ch:" + (backups.key(r["orig_name"] or r["name"]) or norm(r["name"]))
    return "t:%s|%s" % (title_key(r["orig_name"] or r["name"]) or norm(r["name"]), _year(r) or "")


def _parts(name):
    """Les titres d'un nom : le nom entier et, s'il en porte plusieurs (« Wśród nocnej ciszy / Douce Nuit »),
    chacun d'eux."""
    keys = {title_key(name)}
    if " / " in (name or ""):
        keys |= {title_key(p) for p in name.split(" / ")}
    return {k for k in keys if k and len(k) >= 3}


def known_tmdb(db, kind, ids):
    """Le numéro TMDB connu de chaque titre (fiche du fournisseur, ou déjà trouvé pour son fond ou son résumé)."""
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        ph = ",".join("?" * len(chunk))
        for r in db.execute(f"SELECT id, json FROM info_cache WHERE kind=? AND id IN ({ph})", [kind] + chunk):
            try:
                info = json.loads(r["json"]).get("info") or {}
                t = int(str(info.get("tmdb_id") or info.get("tmdb") or 0).strip() or 0)
            except (ValueError, AttributeError, TypeError):
                t = 0
            if t > 0:
                out[r["id"]] = t
        for t in ("item_tmdb", "tmdb_back", "tmdb_plot"):
            for r in db.execute(f"SELECT id, tmdb FROM {t} WHERE kind=? AND tmdb > 0 AND id IN ({ph})", [kind] + chunk):
                out.setdefault(r["id"], r["tmdb"])
    return out


def needs_tmdb(db, limit=400):
    """Les titres des bouquets fusionnés (films, séries) dont on ne connaît pas encore le numéro TMDB."""
    todo = []
    for r in db.execute("SELECT r.bouquet, b.kind FROM bouquet_rule r JOIN bouquets b ON b.id=r.bouquet "
                        "WHERE b.kind IN ('vod', 'series')").fetchall():
        rule = get_rule(db, r["bouquet"])
        if not rule or not rule["dedupe"] or not rule["cats"]:
            continue
        kind = r["kind"]
        ids = [x["id"] for x in db.execute(f"SELECT id FROM {kind} WHERE cat IN ({','.join('?' * len(rule['cats']))})",
                                          rule["cats"])]
        known = known_tmdb(db, kind, ids)
        tried = {x["id"] for x in db.execute("SELECT id FROM item_tmdb WHERE kind=? AND ts > ?", (kind, now() - 7 * 86400))}
        todo += [(kind, i) for i in ids if i not in known and i not in tried and (kind, i) not in todo]
        if len(todo) >= limit:
            break
    return todo[:limit]


def _groups(kind, rows, tmdb=None):
    """Regroupe les doublons. Films et séries : même titre ; deux années différentes donnent deux titres
    (« Dune » 1984 et 2021), un titre sans année rejoint celui qui en a une. Sont aussi réunis : un nom qui porte
    deux titres (« Wśród nocnej ciszy / Douce Nuit » et « Douce Nuit »), et deux titres au même numéro TMDB."""
    groups, order = {}, []
    if kind == "live":
        for r in rows:
            k = item_key("live", r)
            if k not in groups:
                groups[k] = []
                order.append(k)
            groups[k].append(r)
        return [(k, groups[k]) for k in order]
    by_title = {}
    for r in rows:
        t = title_key(r["orig_name"] or r["name"]) or norm(r["name"])
        by_title.setdefault(t, []).append(r)
        if t not in order:
            order.append(t)
    out = []
    for t in order:
        rs = by_title[t]
        years = []
        for r in rs:
            y = _year(r)
            if y and y not in years:
                years.append(y)
        if len(years) <= 1:
            out.append(("t:%s|%s" % (t, years[0] if years else ""), rs, years[0] if years else None))
            continue
        sub = {y: [] for y in years}
        for r in rs:
            sub[_year(r) or years[0]].append(r)
        out += [("t:%s|%s" % (t, y), sub[y], y) for y in years]

    # rapprochements : titres alternatifs (années compatibles) et numéro TMDB
    tmdb = tmdb or {}
    parent = list(range(len(out)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen_alias, seen_tmdb = {}, {}
    for gi, (_k, rs, y) in enumerate(out):
        for r in rs:
            tid = tmdb.get(r["id"])
            if tid:
                if tid in seen_tmdb:
                    parent[find(gi)] = find(seen_tmdb[tid])
                else:
                    seen_tmdb[tid] = gi
            for a in _parts(r["orig_name"] or r["name"]) | _parts(r["name"]):
                for gj in seen_alias.get(a, []):
                    yj = out[gj][2]
                    if not y or not yj or abs(y - yj) <= 1:
                        parent[find(gi)] = find(gj)
                seen_alias.setdefault(a, [])
                if gi not in seen_alias[a]:
                    seen_alias[a].append(gi)
    merged, korder = {}, []
    for gi, (k, rs, _y) in enumerate(out):
        root = find(gi)
        if root not in merged:
            merged[root] = (out[root][0], [], set())
            korder.append(root)
        merged[root][1].extend(rs)
        merged[root][2].add(k)
    return [(merged[r][0], merged[r][1], merged[r][2]) for r in korder]


def _best(kind, rs, prefer, ppos):
    """Le doublon gardé : le fournisseur préféré ou la meilleure qualité, puis l'ordre des fournisseurs,
    puis le plus récent."""
    first = int(prefer[4:]) if prefer.startswith("src:") else None
    col = "num" if kind == "live" else ("added" if kind == "vod" else "updated")

    def rank(r):
        q = backups._Q_RANK.get(backups.quality(r["orig_name"] or r["name"]), 4) if kind == "live" \
            else qrank(r["orig_name"] or r["name"])
        recent = (r[col] or 0) if kind != "live" else 0
        if kind != "live":
            # entre la version française et la VOST d'un même titre, la française d'abord
            # puis le nom le plus simple (« Douce Nuit » plutôt que « Wśród nocnej ciszy / Douce Nuit »)
            q = (1 if is_vost(r) else 0, q, 1 if " / " in (r["name"] or "") else 0)
        if first is not None:
            return (0 if r["src"] == first else 1, q, ppos.get(r["src"], 99), -recent)
        if prefer == "provider":
            return (ppos.get(r["src"], 99), q, -recent)
        return (q, ppos.get(r["src"], 99), -recent)
    return sorted(rs, key=rank)


def compute(db, kind, rule, bid=None, old=()):
    """Le contenu d'un bouquet fusionné selon sa règle : (identifiants dans l'ordre, doublons écartés,
    sources de secours trouvées pour les chaînes gardées)."""
    cats = rule["cats"]
    cpos = {c: i for i, c in enumerate(cats)}
    ppos = {r["src"]: i for i, r in enumerate(db.execute("SELECT src FROM provider ORDER BY pos, src"))}
    rows = []
    if cats:
        inner = "num" if kind == "live" else "COALESCE(pos, 999999)"
        rows = db.execute(f"SELECT * FROM {kind} WHERE cat IN ({','.join('?' * len(cats))}) "
                          f"ORDER BY {inner}, id", cats).fetchall()
    rows.sort(key=lambda r: cpos.get(str(r["cat"]), 999))          # l'ordre des catégories de la règle d'abord
    lang = rule.get("lang") or "all"
    if kind != "live" and lang == "fr":
        rows = [r for r in rows if not is_vost(r)]
    elif kind != "live" and lang == "vost":
        rows = [r for r in rows if is_vost(r)]
    excl = {r["key"] for r in db.execute("SELECT key FROM bouquet_excl WHERE bouquet=?", (bid,))} if bid else set()
    pins = [r["chan"] for r in db.execute("SELECT chan FROM bouquet_pin WHERE bouquet=?", (bid,))] if bid else []

    kept, dups, alts = [], 0, {}
    if rule["dedupe"]:
        tmdb = known_tmdb(db, kind, [r["id"] for r in rows]) if kind != "live" else {}
        for g in _groups(kind, rows, tmdb):
            k, rs = g[0], g[1]
            keys = g[2] if len(g) > 2 else {k}
            if any(x in excl or (kind != "live" and x.rsplit("|", 1)[0] + "|" in excl) for x in keys):
                continue
            best = _best(kind, rs, rule["prefer"], ppos)
            kept.append(best[0])
            dups += len(rs) - 1
            if kind == "live" and len(best) > 1:
                alts[best[0]["id"]] = [r["id"] for r in best[1:]]
    else:
        seen = set()
        for r in rows:
            if r["id"] in seen or ("id:%d" % r["id"]) in excl:
                continue
            seen.add(r["id"])
            kept.append(r)

    ord_ = rule["ord"]
    if ord_ == "alpha":
        kept.sort(key=lambda r: norm(r["name"]))
    elif ord_ == "new" and kind != "live":
        col = "added" if kind == "vod" else "updated"
        kept.sort(key=lambda r: -(r[col] or 0))
    elif ord_ == "new":
        kept.sort(key=lambda r: (r["num"] or 0))
    ids = [r["id"] for r in kept]
    # ajoutés à la main : toujours là (s'ils existent encore chez le fournisseur)
    known = {r["id"] for r in db.execute(f"SELECT id FROM {kind} WHERE id IN ({','.join('?' * len(pins))})", pins)} \
        if pins else set()
    ids += [p for p in pins if p in known and p not in ids]
    if ord_ == "manual" and old:
        # l'ordre fait à la main est gardé ; ce qui arrive se place en tête
        now_set, old_set = set(ids), set(old)
        ids = [c for c in ids if c not in old_set] + [c for c in old if c in now_set]
    return ids, dups, alts


def preview(db, kind, rule, bid=None):
    ids, dups, _ = compute(db, kind, rule, bid)
    total = len(ids) + dups
    return {"count": len(ids), "dups": dups, "total": total}


def rebuild(db, bid, kind=None):
    """Refait le contenu d'un bouquet fusionné. Renvoie le nombre d'éléments (None s'il ne suit rien)."""
    rule = get_rule(db, bid)
    if rule is None:
        return None
    if kind is None:
        row = db.execute("SELECT kind FROM bouquets WHERE id=?", (bid,)).fetchone()
        kind = (row["kind"] or "live") if row else None
    if kind not in ("live", "vod", "series"):
        return None
    old = [r["chan"] for r in db.execute("SELECT chan FROM bouquet_items WHERE bouquet=? ORDER BY pos", (bid,))]
    ids, dups, alts = compute(db, kind, rule, bid, old)
    nums = {r["chan"]: r["num"] for r in db.execute("SELECT chan, num FROM bouquet_items WHERE bouquet=?", (bid,))}
    with db:
        db.execute("DELETE FROM bouquet_items WHERE bouquet=?", (bid,))
        db.executemany("INSERT OR REPLACE INTO bouquet_items(bouquet, chan, pos, num) VALUES (?,?,?,?)",
                       [(bid, c, i, nums.get(c)) for i, c in enumerate(ids)])
        db.execute("UPDATE bouquet_rule SET last=?, count=?, dups=? WHERE bouquet=?", (now(), len(ids), dups, bid))
        if kind == "live":
            _auto_backups(db, bid, alts if rule["backup"] else {})
    return len(ids)


def _auto_backups(db, bid, alts):
    """Les doublons écartés deviennent les sources de secours de la chaîne gardée, sauf si l'on a déjà
    choisi ses sources à la main (celles-là ne sont jamais touchées)."""
    chans = [r["chan"] for r in db.execute("SELECT chan FROM bouquet_items WHERE bouquet=?", (bid,))]
    for c in chans:
        manual = db.execute("SELECT 1 FROM chan_backup WHERE chan=? AND COALESCE(auto, 0)=0 LIMIT 1", (c,)).fetchone()
        db.execute("DELETE FROM chan_backup WHERE chan=? AND auto=?", (c, bid))
        if manual or c not in alts:
            continue
        taken = {r["alt"] for r in db.execute("SELECT alt FROM chan_backup WHERE chan=?", (c,))}
        pos = db.execute("SELECT COALESCE(MAX(pos), -1) + 1 FROM chan_backup WHERE chan=?", (c,)).fetchone()[0]
        for a in alts[c]:
            if a in taken or a == c:
                continue
            db.execute("INSERT INTO chan_backup(chan, alt, pos, auto) VALUES (?,?,?,?)", (c, a, pos, bid))
            pos += 1
            taken.add(a)


def rebuild_all(db, log=None):
    n = 0
    for r in db.execute("SELECT r.bouquet, b.kind, b.name FROM bouquet_rule r JOIN bouquets b ON b.id=r.bouquet").fetchall():
        try:
            c = rebuild(db, r["bouquet"], r["kind"] or "live")
            n += 1
            if log:
                log.info("bouquet fusionné « %s » : %s éléments", r["name"], c)
        except Exception as e:                       # un bouquet en erreur ne bloque pas les autres
            if log:
                log.error("bouquet fusionné « %s » non mis à jour : %s", r["name"], e)
    # règles orphelines (bouquet supprimé)
    with db:
        for t in ("bouquet_rule", "bouquet_excl", "bouquet_pin"):
            db.execute(f"DELETE FROM {t} WHERE bouquet NOT IN (SELECT id FROM bouquets)")
        db.execute("DELETE FROM chan_backup WHERE auto > 0 AND auto NOT IN (SELECT bouquet FROM bouquet_rule)")
    return n


# ---------- retouches à la main ----------
def on_remove(db, bid, kind, chan_ids):
    rule = get_rule(db, bid)
    if rule is None:
        return
    with db:
        for c in chan_ids:
            r = db.execute(f"SELECT * FROM {kind} WHERE id=?", (int(c),)).fetchone()
            db.execute("DELETE FROM bouquet_pin WHERE bouquet=? AND chan=?", (bid, int(c)))
            if not r:
                continue
            db.execute("INSERT OR REPLACE INTO bouquet_excl(bouquet, key, name, ts) VALUES (?,?,?,?)",
                       (bid, item_key(kind, r, rule["dedupe"]), r["name"], now()))


def on_add(db, bid, chan_ids):
    if get_rule(db, bid) is None:
        return
    with db:
        db.executemany("INSERT OR IGNORE INTO bouquet_pin(bouquet, chan) VALUES (?,?)",
                       [(bid, int(c)) for c in chan_ids])


def on_reorder(db, bid):
    if get_rule(db, bid) is None:
        return
    with db:
        db.execute("UPDATE bouquet_rule SET ord='manual' WHERE bouquet=?", (bid,))


def excluded(db, bid):
    return [{"key": r["key"], "name": r["name"], "ts": r["ts"]}
            for r in db.execute("SELECT * FROM bouquet_excl WHERE bouquet=? ORDER BY ts DESC", (bid,))]


def restore(db, bid, keys):
    with db:
        db.executemany("DELETE FROM bouquet_excl WHERE bouquet=? AND key=?", [(bid, k) for k in keys])
    return rebuild(db, bid)
