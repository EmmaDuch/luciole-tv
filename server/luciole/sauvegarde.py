"""Sauvegarde et restauration des réglages de Luciole (remix 87), pour repartir à l'identique sur un autre serveur.

Le fichier (.luciole) est un JSON compressé avec les tables de vos choix : bouquets et leurs règles, catégories
cochées, noms et logos changés, chaînes de secours, code parental, favoris, reprises, bibliothèque, guide, réglages
de la page. Jamais dedans : le fichier de configuration (identifiants des fournisseurs, clés TMDB et TheTVDB,
mot de passe d'administration), le code du gestionnaire de fichiers, ni les catalogues des fournisseurs et le
guide eux-mêmes, que l'autre serveur télécharge de son côté.

Les films, séries et chaînes sont repérés par leur numéro chez le fournisseur : la restauration est juste quand
l'autre serveur a les mêmes abonnements (même ordre, même décalage), ce que le fichier vérifie et signale.
"""
import base64
import gzip
import json
import time

from . import __version__

FORMAT = 1

# ce que vous avez choisi ou réglé
TABLES = ["bouquets", "bouquet_items", "bouquet_rule", "bouquet_excl", "bouquet_pin",
          "cat_override", "cat_rename", "chan_override", "item_override", "chan_backup", "name_rules", "locked",
          "manual_live", "epg_src", "epg_map", "fav_channels", "recent_live", "progress", "watchlist",
          "lib_cat", "lib_item", "media_root", "media_show", "media_file", "media_match", "media_pref",
          "recording"]
# le travail déjà fait avec TMDB (affiches, fonds, résumés) : évite des jours de téléchargement à l'autre serveur
CACHES = ["item_tmdb", "tmdb_poster", "tmdb_back", "tmdb_plot", "tmdb_logo"]
# réglages de « meta » propres à ce serveur ou recalculés : jamais copiés
META_SKIP = {"files_code", "files_sessions", "admin_pw", "tvdb_token", "catalog_sync", "epg_sync", "medias_last",
             "image_hosts", "names_rev", "rules_v64", "posters_v74", "tmdb_match_v3"}


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _cols(db, table):
    return [r[1] for r in db.execute(f'PRAGMA table_info("{table}")')]


def export(db, caches=True):
    have = _tables(db)
    out = {"luciole": FORMAT, "version": __version__, "created": int(time.time()), "tables": {}, "meta": {},
           "providers": [dict(r) for r in db.execute("SELECT src, slug, name, letter_set, color_set FROM provider ORDER BY src")]}
    for t in TABLES + (CACHES if caches else []):
        if t not in have:
            continue
        cols = _cols(db, t)
        where = " WHERE auto=0" if t == "epg_map" else (" WHERE state IN ('prevu','attente')" if t == "recording" else "")
        out["tables"][t] = {"cols": cols, "rows": [list(r) for r in db.execute(f'SELECT * FROM "{t}"{where}')]}
    for k, v in db.execute("SELECT k, v FROM meta"):
        if k not in META_SKIP and not k.endswith(("_sync", "_token")):
            out["meta"][k] = v
    raw = gzip.compress(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode(), 6)
    counts = {t: len(v["rows"]) for t, v in out["tables"].items()}
    return raw, counts


def read(raw):
    """Le contenu d'un fichier de sauvegarde, ou ValueError."""
    try:
        data = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
    except Exception:
        raise ValueError("ce n'est pas un fichier de sauvegarde de Luciole")
    if not isinstance(data, dict) or data.get("luciole") != FORMAT or not isinstance(data.get("tables"), dict):
        raise ValueError("ce n'est pas un fichier de sauvegarde de Luciole (ou d'une version trop récente)")
    return data


def check(db, data):
    """Ce que la restauration ferait : le résumé du fichier et l'accord des abonnements."""
    here = {r["src"]: r["slug"] for r in db.execute("SELECT src, slug FROM provider")}
    there = {p.get("src"): p.get("slug") for p in data.get("providers") or []}
    diff = [s for s in there if here.get(s) != there[s]]
    t = data["tables"]
    n = lambda k: len((t.get(k) or {}).get("rows") or [])
    return {"created": data.get("created"), "version": data.get("version"),
            "same_providers": not diff and bool(there),
            "providers": [p.get("name") or p.get("slug") for p in data.get("providers") or []],
            "summary": {"bouquets": n("bouquets"), "titres de bouquets": n("bouquet_items"),
                        "catégories choisies": n("cat_override"), "favoris": n("fav_channels") + n("watchlist"),
                        "reprises": n("progress"), "noms et logos changés": n("chan_override") + n("item_override"),
                        "règles de noms": n("name_rules"), "affiches TMDB": n("tmdb_poster"),
                        "enregistrements prévus": n("recording")}}


def restore(db, data):
    """Remplace les tables de la sauvegarde (celles absentes du fichier ne sont pas touchées) et les réglages."""
    have = _tables(db)
    done = {}
    with db:
        for t, v in data["tables"].items():
            if t not in have or t not in TABLES + CACHES:
                continue
            mine = _cols(db, t)
            cols = [c for c in v.get("cols") or [] if c in mine]
            idx = [v["cols"].index(c) for c in cols]
            if t == "epg_map":
                db.execute("DELETE FROM epg_map WHERE auto=0")
            elif t == "recording":
                db.execute("DELETE FROM recording WHERE state IN ('prevu','attente')")
            else:
                db.execute(f'DELETE FROM "{t}"')
            if cols:
                q = f'INSERT OR REPLACE INTO "{t}" ({",".join(chr(34) + c + chr(34) for c in cols)}) VALUES ({",".join("?" * len(cols))})'
                db.executemany(q, ([row[i] for i in idx] for row in v.get("rows") or []))
            done[t] = len(v.get("rows") or [])
        for k, val in (data.get("meta") or {}).items():
            if k not in META_SKIP:
                db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)", (k, val))
        for p in data.get("providers") or []:   # lettre et couleur choisies pour chaque fournisseur
            db.execute("UPDATE provider SET letter_set=?, color_set=? WHERE slug=?",
                       (p.get("letter_set"), p.get("color_set"), p.get("slug")))
    return done


def encode(raw):
    return base64.b64encode(raw).decode()


def decode(text):
    try:
        return base64.b64decode(text or "", validate=False)
    except Exception:
        raise ValueError("fichier illisible")
