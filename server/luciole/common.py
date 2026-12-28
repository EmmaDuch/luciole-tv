"""Configuration, base de données et petites fonctions partagées."""
import calendar
import json
import os
import re
import sqlite3
import time
import tomllib
import unicodedata
import urllib.parse

IS_WIN = os.name == "nt"
# Windows (remix 110) : tout dans C:\ProgramData\Luciole (configuration, base, images, journaux)
WIN_HOME = os.path.join(os.environ.get("PROGRAMDATA") or "C:\\ProgramData", "Luciole")
CONFIG_PATH = os.environ.get("LUCIOLE_CONFIG",
                             os.path.join(WIN_HOME, "config.toml") if IS_WIN else "/etc/luciole/config.toml")

XTREAM_DEFAULTS = {"nom": "", "id": "", "type": "xtream", "m3u": "", "server": "", "username": "", "password": "", "epg_url": "",
                   "live_format": "ts", "replay_format": "path", "replay_timezone": "", "decalage": 0,
                   "lettre": "", "couleur": "", "user_agent": ""}

DEFAULTS = {
    "server": {"listen": "0.0.0.0", "port": 8765, "token": "",
               "data_dir": os.path.join(WIN_HOME, "data") if IS_WIN else "/var/lib/luciole"},
    "sync": {"epg_hours": 36, "timeout": 60},
    "medias": {"tmdb_key": "", "langue": "fr-FR", "timeout": 20, "tmdb_api": "", "tmdb_img": "",
               "tvdb_key": "", "tvdb_pin": "", "tvdb_api": ""},
    "tv": {"host": "", "app": "LucioleApp.Luciole", "demarrage_auto": False, "delai": 6,
           "essais": 6, "nom": "Luciole", "timeout": 8},
    "filtres": {k: [] for k in ("direct_garder", "direct_masquer", "films_garder",
                                "films_masquer", "series_garder", "series_masquer")},
}


def load_config(path=None):
    path = path or CONFIG_PATH
    with open(path, "rb") as f:
        user = tomllib.load(f)
    cfg = {}
    for section, values in DEFAULTS.items():
        cfg[section] = dict(values)
        cfg[section].update(user.get(section, {}))
    cfg["xtream"] = _providers(user.get("xtream"))
    os.makedirs(cfg["server"]["data_dir"], exist_ok=True)
    return cfg


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", norm(text or "")).strip("-")[:32]


def _providers(raw):
    """[[xtream]] : un bloc par abonnement."""
    if isinstance(raw, dict):
        raise SystemExit("config.toml : écrivez chaque abonnement dans un bloc [[xtream]], avec deux crochets")
    raw = raw or []
    out, seen, examples = [], set(), 0
    for i, entry in enumerate(raw, 1):
        if is_example(entry):
            examples += 1                # le bloc d'exemple de l'installation : l'assistant de la page web le remplacera
            continue
        x = dict(XTREAM_DEFAULTS)
        x.update(entry or {})
        where = "config.toml, serveur n°%d" % i
        x["type"] = "m3u" if str(x.get("type") or "").lower() == "m3u" else "xtream"
        if x["type"] == "m3u":                 # liste M3U (remix 88) : son adresse suffit
            x["m3u"] = str(x.get("m3u") or "").strip()
            if not x["m3u"]:
                raise SystemExit(where + " : renseignez l'adresse de la liste (m3u)")
            x["server"] = x["m3u"]
        x["server"] = str(x["server"]).strip().rstrip("/")
        if not x["server"] or (x["type"] == "xtream" and not x["username"]):
            raise SystemExit(where + " : renseignez server, username et password")
        if x["replay_format"] not in ("path", "php"):
            raise SystemExit(where + " : replay_format doit valoir \"path\" ou \"php\"")
        if x["live_format"] not in ("ts", "m3u8"):
            raise SystemExit(where + " : live_format doit valoir \"ts\" ou \"m3u8\"")
        # l'id relie les chaînes, favoris et historique à cet abonnement : il ne doit pas changer.
        # Sans id, on prend l'adresse du fournisseur, qui ne bouge pas quand on ajoute un abonnement.
        host = urllib.parse.urlsplit(x["server"] if "://" in x["server"] else "http://" + x["server"])
        x["id"] = _slug(x["id"]) or _slug(host.netloc + ("-m3u" if x["type"] == "m3u" else "")) or "serveur-%d" % i
        x["nom"] = str(x["nom"] or "").strip() or (host.hostname or "Abonnement %d" % i)
        if x["id"] in seen:
            raise SystemExit(where + " : l'id « %s » est déjà pris par un autre serveur" % x["id"])
        seen.add(x["id"])
        x["decalage"] = max(0, to_int(x["decalage"], 0))
        out.append(x)
    if not out and not examples:
        raise SystemExit("config.toml : ajoutez au moins un abonnement dans un bloc [[xtream]]")
    return out


def is_example(entry):
    """Le bloc [[xtream]] tel que l'installation l'écrit, pas encore rempli."""
    e = entry or {}
    if str(e.get("type") or "") == "m3u":
        return "adresse-du-fournisseur" in str(e.get("m3u") or "")
    return "adresse-du-fournisseur" in str(e.get("server") or "") or str(e.get("username") or "") == "votre_identifiant"


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
-- Code parental : catégories (id) et bouquets personnels (« b12 ») verrouillés
CREATE TABLE IF NOT EXISTS locked(kind TEXT, ref TEXT, PRIMARY KEY(kind, ref));
-- logo du titre trouvé sur TMDB ('' : aucun), redemandé de temps en temps
CREATE TABLE IF NOT EXISTS tmdb_logo(kind TEXT, tmdb INT, url TEXT, ts INT, PRIMARY KEY(kind, tmdb));
-- fond en grand du carrousel de l'accueil, pris sur TMDB (kind : vod ou series, id : celui de l'abonnement)
-- Résumé TMDB d'un titre du fournisseur (dans la langue de l'interface, sinon en anglais)
CREATE TABLE IF NOT EXISTS tmdb_plot(kind TEXT, id INT, tmdb INT, plot TEXT, lang TEXT, ts INT, PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS tmdb_back(kind TEXT, id INT, tmdb INT, url TEXT, ts INT, PRIMARY KEY(kind, id));
-- réalisation et distribution prises sur TMDB quand le fournisseur n'en donne pas
CREATE TABLE IF NOT EXISTS tmdb_people(kind TEXT, tmdb INT, director TEXT, cast_ TEXT, ts INT, PRIMARY KEY(kind, tmdb));
CREATE TABLE IF NOT EXISTS tmdb_cast(kind TEXT, tmdb INT, json TEXT, ts INT, PRIMARY KEY(kind, tmdb));
-- Chaînes ajoutées à la main (lien de flux ou liste M3U), voir manual.py
CREATE TABLE IF NOT EXISTS manual_live(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, url TEXT, logo TEXT,
                                       num INT, pos INT);
-- Abonnements IPTV : un numéro interne (src) par « id » de la configuration
CREATE TABLE IF NOT EXISTS provider(src INTEGER PRIMARY KEY, slug TEXT UNIQUE, name TEXT, pos INT,
                                    letter_set TEXT, color_set TEXT, info TEXT, info_at INT, tz TEXT,
                                    status TEXT, last_sync INT);
CREATE TABLE IF NOT EXISTS categories(kind TEXT, id TEXT, name TEXT, pos INT, hidden INT DEFAULT 0,
                                      orig_name TEXT, src INT DEFAULT 0, PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS cat_override(kind TEXT, id TEXT, hidden INT, PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS live(id INT PRIMARY KEY, num INT, name TEXT, norm TEXT, logo TEXT, cat TEXT, epg_id TEXT,
                                archive INT DEFAULT 0, archive_days INT DEFAULT 0, orig_name TEXT, orig_num INT,
                                epg_key TEXT, alt_logo TEXT, orig_logo TEXT, src INT DEFAULT 0);
-- Personnalisation : noms et numéros choisis par l'utilisateur, jamais effacés par la synchronisation
CREATE TABLE IF NOT EXISTS chan_override(id INT PRIMARY KEY, name TEXT, num INT, logo TEXT);
-- remix 106 : chaînes masquées une à une (éditeur des chaînes) ; corrections d'épisodes des séries des dossiers
CREATE TABLE IF NOT EXISTS chan_hidden(id INT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS ep_override(file INT PRIMARY KEY, season INT, episode INT, title TEXT);
-- Bouquets créés par l'utilisateur (prioritaires sur ceux du fournisseur)
CREATE TABLE IF NOT EXISTS bouquets(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, pos INT, created INT,
                                    kind TEXT DEFAULT 'live');
CREATE TABLE IF NOT EXISTS bouquet_items(bouquet INT, chan INT, pos INT, PRIMARY KEY(bouquet, chan));
-- Sources de secours d'une chaîne (même chaîne chez un autre fournisseur ou dans une autre qualité), et coupures notées
CREATE TABLE IF NOT EXISTS chan_backup(chan INT, alt INT, pos INT, PRIMARY KEY(chan, alt));
CREATE TABLE IF NOT EXISTS chan_fail(chan INT, ts INT);
CREATE INDEX IF NOT EXISTS chan_fail_i ON chan_fail(chan, ts);
-- Bouquets fusionnés (remix 59) : la règle (catégories suivies chez un ou plusieurs fournisseurs), les titres
-- retirés à la main (par titre, pour qu'ils ne reviennent pas) et ceux ajoutés à la main (gardés à chaque mise à jour)
CREATE TABLE IF NOT EXISTS bouquet_rule(bouquet INT PRIMARY KEY, cats TEXT, dedupe INT DEFAULT 1, prefer TEXT,
                                        ord TEXT, backup INT DEFAULT 1, last INT, count INT, dups INT);
CREATE TABLE IF NOT EXISTS bouquet_excl(bouquet INT, key TEXT, name TEXT, ts INT, PRIMARY KEY(bouquet, key));
CREATE TABLE IF NOT EXISTS bouquet_pin(bouquet INT, chan INT, PRIMARY KEY(bouquet, chan));
-- numéro TMDB d'un film ou d'une série du fournisseur, lu dans sa fiche (repère les doublons au nom différent)
-- affiche TMDB d'un film ou d'une série du fournisseur (sans le bandeau « MULTI VFF » collé dessus) ; '' : aucune
CREATE TABLE IF NOT EXISTS tmdb_poster(kind TEXT, id INT, tmdb INT, url TEXT, ts INT, PRIMARY KEY(kind, id));
-- fiche TMDB / TheTVDB d'un programme du guide (titre nettoyé) ; json vide : rien trouvé
CREATE TABLE IF NOT EXISTS epg_info(key TEXT PRIMARY KEY, json TEXT, ts INT);
CREATE TABLE IF NOT EXISTS item_tmdb(kind TEXT, id INT, tmdb INT, ts INT, PRIMARY KEY(kind, id));
CREATE INDEX IF NOT EXISTS bq_pos ON bouquet_items(bouquet, pos);
CREATE INDEX IF NOT EXISTS bq_chan ON bouquet_items(chan);
-- Règles de nettoyage des noms de chaînes
CREATE TABLE IF NOT EXISTS name_rules(id INTEGER PRIMARY KEY AUTOINCREMENT, pattern TEXT, repl TEXT, pos INT,
                                      enabled INT DEFAULT 1, builtin INT DEFAULT 0);
-- Guide externe : sources et association des chaînes
CREATE TABLE IF NOT EXISTS epg_src(id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, name TEXT, pos INT,
                                   enabled INT DEFAULT 1, last INT, count INT, status TEXT);
-- grabber intégré (remix 123) : site choisi à la main pour une chaîne ('' : pas de grabber), et chaîne du
-- fichier du grabber attribuée à chaque chaîne Luciole lors de la dernière récupération
CREATE TABLE IF NOT EXISTS grab_map(chan INT PRIMARY KEY, site TEXT, site_id TEXT);
CREATE TABLE IF NOT EXISTS grab_assign(chan INT PRIMARY KEY, xid TEXT);
CREATE TABLE IF NOT EXISTS epg_chan(src INT, xid TEXT, name TEXT, norm TEXT, icon TEXT,
                                   PRIMARY KEY(src, xid, norm));
CREATE INDEX IF NOT EXISTS epg_chan_norm ON epg_chan(norm);
CREATE TABLE IF NOT EXISTS epg_map(chan INT PRIMARY KEY, src INT, xid TEXT, auto INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS cat_rename(kind TEXT, id TEXT, name TEXT, PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS vod(id INT PRIMARY KEY, name TEXT, norm TEXT, poster TEXT, cat TEXT, rating REAL, added INT, ext TEXT,
                               orig_name TEXT, orig_poster TEXT, backdrop TEXT, plot TEXT, src INT DEFAULT 0);
-- Fiches corrigées à la main : nom, résumé, jaquette, fond. Prioritaires sur le fournisseur,
-- et jamais effacées par la synchronisation.
CREATE TABLE IF NOT EXISTS item_override(kind TEXT, id INT, name TEXT, plot TEXT, poster TEXT, backdrop TEXT,
                                         PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS series(id INT PRIMARY KEY, name TEXT, norm TEXT, poster TEXT, backdrop TEXT, cat TEXT,
                                  plot TEXT, genre TEXT, rating REAL, updated INT, orig_name TEXT,
                                  orig_poster TEXT, orig_backdrop TEXT, orig_plot TEXT, src INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS info_cache(kind TEXT, id INT, json TEXT, fetched INT, PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS epg(channel TEXT, start INT, stop INT, title TEXT, descr TEXT,
                               icon TEXT, categ TEXT, src INT DEFAULT 0);
CREATE INDEX IF NOT EXISTS epg_ch ON epg(channel, start);
CREATE INDEX IF NOT EXISTS live_cat ON live(cat);
CREATE INDEX IF NOT EXISTS vod_cat ON vod(cat);
CREATE INDEX IF NOT EXISTS series_cat ON series(cat);
CREATE INDEX IF NOT EXISTS live_src ON live(src);
CREATE INDEX IF NOT EXISTS epg_src_idx ON epg(src);

-- Données personnelles : jamais effacées par la synchronisation
CREATE TABLE IF NOT EXISTS progress(kind TEXT, id INT, series_id INT, season INT, episode INT, title TEXT,
                                    position REAL, duration REAL, done INT, updated INT, PRIMARY KEY(kind, id));
CREATE INDEX IF NOT EXISTS progress_series ON progress(series_id, updated);
CREATE TABLE IF NOT EXISTS watchlist(kind TEXT, id INT, fav INT, added INT, PRIMARY KEY(kind, id));
CREATE TABLE IF NOT EXISTS fav_channels(id INT PRIMARY KEY, pos INT);
-- Chaînes regardées récemment (accueil de la TV, tableau de bord de la page web)
CREATE TABLE IF NOT EXISTS recent_live(id INT PRIMARY KEY, ts INT);
-- Bibliothèque : sélection personnelle de films et séries, dans des catégories choisies
CREATE TABLE IF NOT EXISTS lib_cat(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, pos INT, genre TEXT);
CREATE TABLE IF NOT EXISTS lib_item(kind TEXT, id INT, cat INT, added INT, genres TEXT, PRIMARY KEY(kind, id));
CREATE INDEX IF NOT EXISTS lib_item_cat ON lib_item(cat);

-- Médiathèque personnelle : dossiers déclarés, fichiers trouvés, séries reconstituées
CREATE TABLE IF NOT EXISTS media_root(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT UNIQUE, kind TEXT, name TEXT,
                                      enabled INT DEFAULT 1, last INT, count INT, status TEXT);
CREATE TABLE IF NOT EXISTS media_show(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, norm TEXT, year INT,
                                      tmdb INT, matched INT DEFAULT 0, folder TEXT);
CREATE TABLE IF NOT EXISTS media_file(id INTEGER PRIMARY KEY AUTOINCREMENT, root INT, path TEXT UNIQUE,
                                      size INT, mtime INT, kind TEXT, title TEXT, year INT,
                                      season INT, episode INT, eptitle TEXT, show INT,
                                      vcodec TEXT, acodec TEXT, width INT, height INT, dur REAL,
                                      playable INT DEFAULT 1, note TEXT, scanned INT,
                                      matched INT DEFAULT 0, tmdb INT);
CREATE INDEX IF NOT EXISTS media_show_idx ON media_file(show, season, episode);
CREATE INDEX IF NOT EXISTS media_show_norm ON media_show(norm);
-- Correspondance forcée à la main quand la reconnaissance se trompe
CREATE TABLE IF NOT EXISTS media_match(path TEXT PRIMARY KEY, tmdb INT, kind TEXT, title TEXT, year INT);
-- Plusieurs versions d'un même film (4K, 1080p…) : une seule fiche, celle du fichier « représentant » (grp),
-- et la version qui démarre si on l'a choisie à la main
CREATE TABLE IF NOT EXISTS download(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, ref INT, series INT, season INT,
                                    episode INT, ext TEXT, title TEXT, dest TEXT, size INT DEFAULT 0, done INT DEFAULT 0,
                                    state TEXT, error TEXT, added INT, finished INT, src INT, start INT, stop INT,
                                    chan INT, reason TEXT);
CREATE TABLE IF NOT EXISTS recording(id INTEGER PRIMARY KEY AUTOINCREMENT, chan INT, chan_name TEXT, title TEXT,
                                     start INT, stop INT, before INT DEFAULT 120, after INT DEFAULT 300, mode TEXT,
                                     state TEXT, path TEXT, error TEXT, size INT DEFAULT 0, created INT, job INT);
CREATE TABLE IF NOT EXISTS media_pref(vod INT PRIMARY KEY, file INT);
"""


def connect(cfg):
    path = os.path.join(cfg["server"]["data_dir"], "luciole.db")
    db = sqlite3.connect(path, timeout=30, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.create_function("simp", 1, simp, deterministic=True)
    db.executescript(SCHEMA)
    migrate(db)
    _hide_old_urls(db)
    _reset_fails_105(db)
    return db


def _reset_fails_105(db):
    """remix 105 : les essais d'enregistrement ont noté de fausses coupures sur les sources principales
    (la TV lisait un enregistrement vide) : on repart de zéro, une fois."""
    try:
        if db.execute("SELECT v FROM meta WHERE k='fails_reset_105'").fetchone():
            return
        with db:
            db.execute("DELETE FROM chan_fail")
            db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('fails_reset_105', '1')")
    except Exception:
        pass


def _hide_old_urls(db):
    """remix 104 : des messages d'erreur gardaient l'adresse du flux (avec les identifiants) : on l'efface."""
    import re
    pat = re.compile(r"[a-zA-Z][\w+.-]*://\S+?(?=[\s'\"]|\.?$)")
    for table in ("recording", "download"):
        try:
            rows = db.execute("SELECT id, error FROM %s WHERE error LIKE '%%://%%'" % table).fetchall()
        except Exception:
            continue
        with db:
            for r in rows:
                db.execute("UPDATE %s SET error=? WHERE id=?" % table, (pat.sub("<flux>", r[1]), r[0]))


def migrate(db):
    """Les colonnes ajoutées après la création d'une base sont ajoutées ici, une fois."""
    # bases créées par une version précédente : on ajoute les colonnes manquantes
    for table, col, decl in (("categories", "hidden", "INT DEFAULT 0"), ("categories", "orig_name", "TEXT"),
                             ("live", "archive", "INT DEFAULT 0"), ("live", "archive_days", "INT DEFAULT 0"),
                             ("live", "orig_name", "TEXT"), ("live", "orig_num", "INT"),
                             ("live", "epg_key", "TEXT"), ("live", "alt_logo", "TEXT"),
                             ("epg", "icon", "TEXT"), ("epg", "categ", "TEXT"),
                             ("epg", "src", "INT DEFAULT 0"),
                             ("vod", "orig_name", "TEXT"), ("series", "orig_name", "TEXT"),
                             ("media_show", "folder", "TEXT"), ("bouquets", "kind", "TEXT DEFAULT 'live'"),
                             ("live", "orig_logo", "TEXT"), ("chan_override", "logo", "TEXT"),
                             ("item_override", "plot", "TEXT"), ("item_override", "poster", "TEXT"),
                             ("item_override", "backdrop", "TEXT"), ("item_override", "logo", "TEXT"),
                             ("item_override", "trailer", "TEXT"),
                             ("vod", "orig_poster", "TEXT"), ("vod", "backdrop", "TEXT"), ("vod", "plot", "TEXT"),
                             ("series", "orig_poster", "TEXT"), ("series", "orig_backdrop", "TEXT"),
                             ("series", "orig_plot", "TEXT"), ("live", "src", "INT DEFAULT 0"),
                             ("vod", "src", "INT DEFAULT 0"), ("series", "src", "INT DEFAULT 0"),
                             ("categories", "src", "INT DEFAULT 0"), ("media_file", "grp", "INT"),
                             ("media_file", "owner", "TEXT"), ("media_file", "vlabel", "TEXT"),
                             ("bouquet_items", "num", "INT"), ("chan_backup", "auto", "INT DEFAULT 0"),
                             ("bouquet_rule", "lang", "TEXT DEFAULT 'all'"),
                             ("tmdb_plot", "genre", "TEXT"),
                             ("vod", "pos", "INT"), ("vod", "year", "INT"),
                             ("series", "pos", "INT"), ("series", "year", "INT"),
                             # téléchargements : reprise d'un replay (secondes reçues), passe-droit sur la plage horaire,
                             # « Regarder et garder » (morceaux reçus, décision, échéance du tri), essais refusés
                             ("download", "secs", "REAL DEFAULT 0"), ("download", "force", "INT DEFAULT 0"),
                             ("download", "watch", "INT DEFAULT 0"), ("download", "ranges", "TEXT"),
                             ("download", "keep", "TEXT DEFAULT ''"), ("download", "sort_until", "INT"),
                             ("download", "tries", "INT DEFAULT 0"),
                             # enregistrements : début réel, position de lecture, vu
                             ("recording", "began", "INT"), ("recording", "pos", "INT DEFAULT 0"),
                             ("recording", "seen", "INT DEFAULT 0"), ("recording", "source", "INT DEFAULT 0"),
                             ("item_override", "year", "INT"),
                             # début d'une émission déjà commencée, récupéré depuis le replay (tâche de téléchargement)
                             ("recording", "head", "INT")):
        cols = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    db.execute("CREATE INDEX IF NOT EXISTS media_file_grp ON media_file(grp)")
    db.execute("UPDATE categories SET orig_name = name WHERE orig_name IS NULL")
    db.execute("UPDATE live SET orig_name = name, orig_num = num WHERE orig_name IS NULL")
    db.execute("UPDATE live SET epg_key = epg_id WHERE epg_key IS NULL")
    db.execute("UPDATE bouquets SET kind = 'live' WHERE kind IS NULL OR kind = ''")
    # remix 60 : les fonds TMDB trouvés en prenant le premier résultat de la recherche sont recherchés à nouveau
    # (« Secrets » donnait Harry Potter) ; ceux choisis à la main ne sont pas dans cette table
    # remix 74 : les titres restés sans affiche TMDB sont repris (numéros des listes, titre unique sans année)
    if not db.execute("SELECT 1 FROM meta WHERE k='posters_v74'").fetchone():
        db.execute("DELETE FROM tmdb_poster WHERE url = ''")
        db.execute("INSERT OR REPLACE INTO meta VALUES ('posters_v74', '1')")
    if not db.execute("SELECT 1 FROM meta WHERE k='tmdb_match_v3'").fetchone():
        db.execute("DELETE FROM tmdb_back")
        db.execute("DELETE FROM tmdb_plot")
        db.execute("INSERT OR REPLACE INTO meta VALUES ('tmdb_match_v3', '1')")
    # tri par année : les titres déjà en base reçoivent l'année lue dans leur nom (la synchro fera mieux)
    for table in ("vod", "series"):
        rows = db.execute(f"SELECT id, name FROM {table} WHERE year IS NULL").fetchall()
        if rows:
            db.executemany(f"UPDATE {table} SET year=? WHERE id=?", [(year_of(r[1]), r[0]) for r in rows])
    db.execute("UPDATE vod SET orig_name = name WHERE orig_name IS NULL")
    db.execute("UPDATE series SET orig_name = name WHERE orig_name IS NULL")
    # les valeurs du fournisseur sont mises de côté : ce qui s'affiche peut être corrigé à la main
    db.execute("UPDATE live SET orig_logo = logo WHERE orig_logo IS NULL AND logo IS NOT NULL")
    db.execute("UPDATE vod SET orig_poster = poster WHERE orig_poster IS NULL AND poster IS NOT NULL")
    db.execute("UPDATE series SET orig_poster = poster WHERE orig_poster IS NULL AND poster IS NOT NULL")
    db.execute("UPDATE series SET orig_backdrop = backdrop WHERE orig_backdrop IS NULL AND backdrop IS NOT NULL")
    db.execute("UPDATE series SET orig_plot = plot WHERE orig_plot IS NULL AND plot IS NOT NULL")
    db.commit()


_YEAR = re.compile(r"(?:^|[\s(\[\-|.])((?:19[2-9]|20[0-4])\d)(?=$|[\s)\]\-|.])")


def year_of(name, *hints):
    """Année d'un titre : la première indication valable (champ « year », date de sortie…), sinon celle
    écrite dans le nom (« Drive (2011) », « Drive - 2011 »). 0 si on n'en trouve pas."""
    for h in hints:
        y = to_int(str(h or "")[:4])
        if 1920 <= y <= 2049:
            return y
    m = _YEAR.findall(name or "")
    return int(m[-1]) if m else 0


_TAGS = re.compile(r"\b(4k|uhd|fhd|hd|sd|hdr|hdr10|dv|1080p|720p|2160p|480p|multi|vff|vfq|vf|vfi|vo|vostfr|vost|truefrench|french|"
                   r"x264|x265|h264|h265|hevc|web|webrip|bluray|bdrip|dvdrip|remux|imax)\b")


def simp(text):
    """norm() puis seulement lettres et chiffres, espaces simples : « 28.Jours-Plus Tard » → « 28 jours plus tard »."""
    return " ".join(re.sub(r"[^0-9a-z]+", " ", norm(text)).split())


def title_key(name):
    """Clé pour reconnaître un même titre chez le fournisseur et dans la médiathèque : sans préfixe de langue
    (« FR | »), sans ce qui est entre crochets ou parenthèses, sans année ni étiquettes de qualité ou de langue."""
    n = norm(name)
    n = re.sub(r"^\s*[\[(|]?\s*[a-z]{2,4}\s*[\])|:]\s*-?\s*", "", n)       # « fr | », « [fr] », « fr: »
    n = re.sub(r"[\[(][^\])]*[\])]", " ", n)                                    # (2011), [multi]…
    n = re.sub(r"\b(19[2-9]\d|20[0-4]\d)\b", " ", n)
    n = _TAGS.sub(" ", simp(n))
    return " ".join(n.split())


def norm(text):
    """Minuscules sans accents, pour la recherche."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def now():
    return int(time.time())


def to_int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def to_float(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


_TZ = re.compile(r"^(\d{14})\s*([+-]\d{4})?")


def xmltv_time(value):
    """'20261108203000 +0100' -> horodatage Unix."""
    m = _TZ.match(value or "")
    if not m:
        return None
    t = time.strptime(m.group(1), "%Y%m%d%H%M%S")
    ts = calendar.timegm(t)
    off = m.group(2)
    if off:
        sign = 1 if off[0] == "+" else -1
        ts -= sign * (int(off[1:3]) * 3600 + int(off[3:5]) * 60)
    return ts


def merge_hosts(db, hosts):
    """Ajoute des serveurs d'images à la liste autorisée pour le cache."""
    hosts = {h for h in hosts if h}
    row = db.execute("SELECT v FROM meta WHERE k='image_hosts'").fetchone()
    known = set(json.loads(row["v"])) if row else set()
    if hosts - known:
        db.execute("INSERT OR REPLACE INTO meta VALUES ('image_hosts', ?)", (json.dumps(sorted(known | hosts)),))
