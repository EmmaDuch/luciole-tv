"""Grabber du guide intégré : Luciole va chercher lui-même les programmes sur les sites TV.

S'appuie sur le grabber libre iptv-org/epg (Node.js, domaine public) : ses « recettes » par site sont
entretenues par une communauté. Luciole :
  1. le télécharge (archive GitHub, sans git) et installe ses dépendances (npm) dans data_dir/grabber ;
  2. choisit pour chaque chaîne de VOS bouquets le site qui la couvre (telenet.tv d'abord : résumés et
     grandes images ; puis mon-programme-tv.be…) — modifiable chaîne par chaîne dans l'éditeur ;
  3. le lance chaque nuit pour ces chaînes seulement, puis importe le fichier produit comme une source
     de guide prioritaire : les chaînes sans programme retombent sur la source suivante, puis sur le
     guide du fournisseur.

Rien n'est envoyé ailleurs que vers les sites de programmes eux-mêmes.
"""
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from .common import now

log = logging.getLogger("luciole.grabber")

URL = "grabber:local"                  # adresse de la source de guide « grabber » dans epg_src
ZIP = "https://codeload.github.com/iptv-org/epg/zip/refs/heads/master"
# Préférences connues (essais des 16-17/12/2026), utilisées tant qu'aucun test n'a été fait :
#   Telenet : résumés ~98 %, affiches + photos 16:9 ; SFR : photos 16:9 1920x1080, résumés 47 à 96 % ;
#   Canal+ : résumés 100 %, sans images ; mon-programme-tv.be : résumés sans images.
#   Orange, france.tv, Pickx : rien (refusés ou cassés).
PREFER = ("telenet.tv", "tv.sfr.fr", "canalplus.com", "mon-programme-tv.be", "tv-programme.telecablesat.fr",
          "programme-tv.net")
BROKEN = ("chaines-tv.orange.fr", "france.tv", "pickx.be")
SITES = PREFER                          # (compatibilité)
COMPLEMENT = ("canalplus.com", "telenet.tv", "mon-programme-tv.be", "tv.sfr.fr")
SITE_NAMES = {"telenet.tv": "Telenet", "mon-programme-tv.be": "mon-programme-tv.be", "programme-tv.net": "programme-tv.net",
              "tv.sfr.fr": "SFR", "canalplus.com": "Canal+", "tv-programme.telecablesat.fr": "Télécâble Sat"}
UPDATE_DAYS = 7                        # le grabber (ses recettes) est retéléchargé chaque semaine
MAX_CANDIDATES = 8                     # sites proposés (et testés) par chaîne
# pays des chaînes proposés d'office, d'après le fuseau horaire du serveur
TZ_COUNTRIES = {"Europe/Brussels": ["be", "fr"], "Europe/Paris": ["fr"], "Europe/London": ["uk"],
                "Europe/Berlin": ["de"], "Europe/Vienna": ["at", "de"], "Europe/Zurich": ["ch", "fr", "de"],
                "Europe/Amsterdam": ["nl"], "Europe/Luxembourg": ["lu", "fr", "be"], "Europe/Madrid": ["es"],
                "Europe/Rome": ["it"], "Europe/Lisbon": ["pt"], "Europe/Dublin": ["ie", "uk"],
                "America/Montreal": ["ca"], "America/Toronto": ["ca"], "America/New_York": ["us"]}
_CLEAN = re.compile(r"(?:\b(?:hd|fhd|uhd|sd|4k|hevc|h265|tv|tnt|be|fr|ch)\b|[^a-z0-9 ]+)")

_lock = threading.Lock()
_state = {"busy": "", "log": [], "started": 0}


# ---------------------------------------------------------------- réglages
def base(cfg):
    return os.path.join(cfg["server"]["data_dir"], "grabber")


def repo(cfg):
    return os.path.join(base(cfg), "epg")


def settings(db):
    r = db.execute("SELECT v FROM meta WHERE k='grabber'").fetchone()
    s = {"enabled": False, "days": 3, "hour": 4, "last": 0, "last_ok": 0, "result": "", "installed": 0,
         "countries": None}
    if r:
        try:
            s.update(json.loads(r["v"]))
        except ValueError:
            pass
    return s


def countries_of(s):
    """Pays choisis, ou ceux du fuseau horaire du serveur la première fois."""
    if s.get("countries"):
        return list(s["countries"])
    tz = os.environ.get("TZ") or ""
    if not tz:
        try:
            tz = os.path.realpath("/etc/localtime").split("zoneinfo/", 1)[1]
        except (OSError, IndexError):
            tz = ""
    return TZ_COUNTRIES.get(tz, ["be", "fr"])


def save_settings(db, **kw):
    s = settings(db)
    s.update(kw)
    with db:
        db.execute("INSERT OR REPLACE INTO meta VALUES ('grabber', ?)", (json.dumps(s),))
    return s


# ---------------------------------------------------------------- outils
def _which(name):
    """node / npm : dans le PATH, ou (Windows) dans Program Files\\nodejs, même si le PATH du service n'est pas
    encore à jour juste après l'installation de Node.js."""
    win = sys.platform.startswith("win")
    exe = name + (".cmd" if win and name == "npm" else ".exe" if win else "")
    found = shutil.which(exe) or shutil.which(name)
    if not found and win:
        p = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "nodejs", exe)
        found = p if os.path.exists(p) else None
        if found and os.path.dirname(p) not in os.environ.get("PATH", ""):
            os.environ["PATH"] = os.path.dirname(p) + os.pathsep + os.environ.get("PATH", "")   # npm appelle node
    return found


def node_info():
    """(utilisable, version) : il faut Node.js 18.18 ou plus récent, et npm."""
    node = _which("node")
    if not node or not _which("npm"):
        return False, ""
    try:
        v = subprocess.run([node, "--version"], capture_output=True, timeout=15).stdout.decode().strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    m = re.match(r"v(\d+)\.(\d+)", v)
    ok = bool(m) and (int(m.group(1)), int(m.group(2))) >= (18, 18)
    return ok, v


def installed(cfg):
    return os.path.isdir(os.path.join(repo(cfg), "node_modules")) and \
        os.path.isdir(os.path.join(repo(cfg), "sites"))


def _say(msg):
    log.info("grabber : %s", msg)
    _state["log"].append(time.strftime("%H:%M:%S ") + msg)
    del _state["log"][:-60]


def install(cfg, force=False):
    """Télécharge (ou met à jour) le grabber et ses dépendances. Lève une exception en cas d'échec."""
    ok, v = node_info()
    if not ok:
        raise RuntimeError("Node.js 18.18 ou plus récent est nécessaire (trouvé : %s)" % (v or "rien"))
    root, dst = base(cfg), repo(cfg)
    os.makedirs(root, exist_ok=True)
    stamp = os.path.join(root, "version.json")
    old = {}
    try:
        with open(stamp) as f:
            old = json.load(f)
    except (OSError, ValueError):
        pass
    fresh = old.get("when", 0) > time.time() - UPDATE_DAYS * 86400 and installed(cfg) and old.get("all")
    if fresh and not force:
        return False
    _say("téléchargement du grabber (iptv-org/epg)…")
    req = urllib.request.Request(ZIP, headers={"User-Agent": "Luciole"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    tmp = dst + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        prefix = z.namelist()[0].split("/")[0] + "/"
        for n in z.namelist():
            rel = n[len(prefix):]
            # tous les sites (recettes et listes de chaînes), sans leurs tests ni fichiers d'exemple (100 Mo de moins)
            parts = rel.split("/")
            if not rel or "__data__" in parts or rel.endswith((".test.js", ".md")) and parts[0] == "sites":
                continue
            out = os.path.join(tmp, *rel.split("/"))
            if n.endswith("/"):
                os.makedirs(out, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(n) as src, open(out, "wb") as f:
                    shutil.copyfileobj(src, f)
    lock_new = _read(os.path.join(tmp, "package-lock.json"))
    lock_old = _read(os.path.join(dst, "package-lock.json"))
    if lock_new == lock_old and os.path.isdir(os.path.join(dst, "node_modules")):
        shutil.move(os.path.join(dst, "node_modules"), os.path.join(tmp, "node_modules"))
    else:
        _say("installation des dépendances (npm, quelques minutes la première fois)…")
        p = subprocess.run([_which("npm"), "ci", "--no-audit", "--no-fund", "--loglevel=error", "--omit=dev"],
                           cwd=tmp, capture_output=True, timeout=1800, env=_env(cfg))
        if p.returncode != 0:
            # certains paquets du projet sont rangés en dépendances de développement : sans --omit
            p = subprocess.run([_which("npm"), "ci", "--no-audit", "--no-fund", "--loglevel=error"],
                               cwd=tmp, capture_output=True, timeout=1800, env=_env(cfg))
        if p.returncode != 0:
            raise RuntimeError("npm : " + (p.stderr.decode("utf-8", "replace").strip().splitlines() or ["échec"])[-1][:200])
    shutil.rmtree(dst + ".old", ignore_errors=True)
    if os.path.isdir(dst):
        os.rename(dst, dst + ".old")
    os.rename(tmp, dst)
    shutil.rmtree(dst + ".old", ignore_errors=True)
    with open(stamp, "w") as f:
        json.dump({"when": time.time(), "all": 1}, f)
    _catalog_cache.clear()
    _say("grabber prêt")
    return True


def _env(cfg):
    """npm écrit son cache et ses réglages dans le dossier de Luciole (le compte du service n'a pas de maison)."""
    e = dict(os.environ)
    cache = os.path.join(base(cfg), "npm-cache")
    os.makedirs(cache, exist_ok=True)
    e.update(npm_config_cache=cache, npm_config_update_notifier="false", npm_config_fund="false",
             HOME=e.get("HOME") if e.get("HOME") and os.access(e["HOME"], os.W_OK) else base(cfg))
    return e


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


# ---------------------------------------------------------------- chaînes des sites
_catalog_cache = {}


def _keys(name):
    """Clés de rapprochement d'un nom : compact (« rtltvi ») et mots triés (« plug rtl » = « rtl plug »)."""
    from .common import norm
    s = _CLEAN.sub(" ", norm(name or "").lower())
    words = [w for w in s.split() if w]
    if not words:
        return set()
    return {"".join(words), " ".join(sorted(words))}


_CC_FILE = re.compile(r"_([a-z]{2})(?:_[a-z]{2})?\.channels\.xml$")
_CC_XID = re.compile(r"^[^.@]+\.([a-z]{2})(?:@|$)")


def catalog(cfg):
    """Toutes les chaînes de tous les sites du grabber, avec leur pays.
    Renvoie {"by_key": {clé: [entrée…]}, "countries": {cc: {"channels": n, "sites": set}}}.
    Le pays d'une chaîne : celui du fichier (canalplus.com_fr…), sinon de son identifiant (TF1.fr@SD),
    sinon du domaine du site (.be, .fr…)."""
    root = os.path.join(repo(cfg), "sites")
    try:
        stamp = os.path.getmtime(os.path.join(base(cfg), "version.json"))
    except OSError:
        stamp = 0
    hit = _catalog_cache.get("all")
    if hit and hit[0] == stamp:
        return hit[1]
    by_key, ccs = {}, {}
    for site in (sorted(os.listdir(root)) if os.path.isdir(root) else []):
        folder = os.path.join(root, site)
        if site in BROKEN or not os.path.isfile(os.path.join(folder, site + ".config.js")):
            continue
        tld = site.rsplit(".", 1)[-1]
        for fn in sorted(f for f in os.listdir(folder) if f.endswith(".channels.xml")):
            m = _CC_FILE.search(fn)
            fcc = m.group(1) if m else None
            try:
                tree = ET.parse(os.path.join(folder, fn))
            except ET.ParseError:
                continue
            for el in tree.getroot().iter("channel"):
                name = (el.text or "").strip()
                xid = el.get("xmltv_id") or ""
                mx = _CC_XID.match(xid)
                cc = fcc or (mx.group(1) if mx else None) or (tld if len(tld) == 2 else None)
                if not cc:
                    continue
                e = {"site": site, "site_id": el.get("site_id") or "", "lang": el.get("lang") or "",
                     "name": name, "cc": cc}
                keys = _keys(name) | (_keys(xid.split(".")[0]) if xid else set())
                for k in keys:
                    by_key.setdefault(k, []).append(e)
                c = ccs.setdefault(cc, {"channels": 0, "sites": set()})
                c["channels"] += 1
                c["sites"].add(site)
    data = {"by_key": by_key, "countries": ccs}
    _catalog_cache["all"] = (stamp, data)
    return data


def countries(cfg):
    """[{cc, channels, sites}] de tous les pays connus du grabber, les plus fournis d'abord."""
    if not installed(cfg):
        return []
    ccs = catalog(cfg)["countries"]
    # codes de langue pris pour des pays dans certains identifiants (TF1.en…) : écartés
    ccs = {cc: v for cc, v in ccs.items() if cc not in ("en", "su", "eu", "tv")}
    return sorted(({"cc": cc, "channels": v["channels"], "sites": len(v["sites"])} for cc, v in ccs.items()),
                  key=lambda x: -x["channels"])


def bouquet_channels(db):
    """Les chaînes de vos bouquets (une fois chacune), dans l'ordre des bouquets."""
    return list(db.execute(
        "SELECT l.id, l.name, l.orig_name, MIN(b.pos * 100000 + bi.pos) AS o FROM bouquet_items bi "
        "JOIN bouquets b ON b.id = bi.bouquet JOIN live l ON l.id = bi.chan "
        "WHERE COALESCE(b.kind, 'live') = 'live' GROUP BY l.id ORDER BY o"))


def test_results(db):
    r = db.execute("SELECT v FROM meta WHERE k='grabber_test'").fetchone()
    try:
        return json.loads(r["v"]) if r else {}
    except ValueError:
        return {}


def score(m, site_info=None):
    """Note d'un site pour une chaîne (0 à 100), d'après le test : images (de préférence en largeur et grandes)
    et résumés ; -1 si le site n'a rien donné."""
    if not m or not m.get("n"):
        return -1
    q = 1.0
    si = site_info or {}
    if si.get("w"):
        q = 1.0 if si.get("landscape") and si["w"] >= 1200 else 0.85 if si.get("landscape") else 0.7
    days = min(1.0, (m.get("days") or 1) / 1.0)
    return round((0.55 * m.get("img", 0) * q + 0.45 * m.get("desc", 0)) * (0.6 + 0.4 * days), 1)


def plan(db, cfg):
    """Pour chaque chaîne des bouquets : sites possibles (pays choisis), le choisi, son complément."""
    st = settings(db)
    ccs = countries_of(st)
    cat = catalog(cfg) if installed(cfg) else {"by_key": {}}
    test = test_results(db)
    tchan, tsite = test.get("chans", {}), test.get("sites", {})
    manual = {r["chan"]: (r["site"], r["site_id"]) for r in db.execute("SELECT * FROM grab_map")}
    got = {r["chan"]: r["n"] for r in db.execute(
        "SELECT a.chan, (SELECT COUNT(*) FROM epg e WHERE e.channel = 's' || s.id || ':' || a.xid) AS n "
        "FROM grab_assign a JOIN epg_src s ON s.url = ?", (URL,))}
    rows = []
    for ch in bouquet_channels(db):
        keys = _keys(ch["name"]) | _keys(ch["orig_name"])
        seen, cands = set(), []
        for k in keys:
            for e in cat["by_key"].get(k, []):
                if e["cc"] in ccs and (e["site"], e["site_id"]) not in seen:
                    seen.add((e["site"], e["site_id"]))
                    cands.append(e)
        res = tchan.get(str(ch["id"]), {})

        def order(e):
            m = res.get(e["site"] + "|" + e["site_id"])
            known = PREFER.index(e["site"]) if e["site"] in PREFER else len(PREFER)
            tld = e["site"].rsplit(".", 1)[-1]
            return (-(score(m, tsite.get(e["site"])) if m else -50), known, ccs.index(e["cc"]),
                    tld not in ccs, e["site"])
        cands.sort(key=order)
        uniq, sites = [], set()
        for e in cands:                       # une proposition par site
            if e["site"] in sites:
                continue
            sites.add(e["site"])
            m = res.get(e["site"] + "|" + e["site_id"])
            uniq.append({"site": e["site"], "site_id": e["site_id"], "name": e["name"], "lang": e["lang"] or "fr",
                         "cc": e["cc"], "test": m, "score": score(m, tsite.get(e["site"])) if m else None})
        uniq = uniq[:MAX_CANDIDATES]
        if ch["id"] in manual:
            site, sid = manual[ch["id"]]
            pick = next((c for c in uniq if c["site"] == site and c["site_id"] == sid), None) if site else None
            if site and not pick:
                pick = {"site": site, "site_id": sid, "name": sid, "lang": "fr"}
            auto = False
        else:
            # le meilleur au test ; sans test, l'ordre connu (un site qui a échoué au test est écarté)
            ok = [c for c in uniq if c["score"] is None or c["score"] >= 0]
            pick = ok[0] if ok else None
            auto = True
        extra = None
        if pick:
            others = [c for c in uniq if c["site"] != pick["site"] and (c["score"] is None or c["score"] >= 0)]
            pt = pick.get("test") or {}
            if pt and others and any(c.get("test") for c in others):
                # complément : celui qui comble le mieux ce qui manque au premier (résumés ou images)
                need = "desc" if pt.get("desc", 0) <= pt.get("img", 0) else "img"
                best = max((c for c in others if c.get("test")), key=lambda c: c["test"].get(need, 0))
                if best["test"].get(need, 0) > pt.get(need, 0) + 5:
                    extra = best
            elif not pt:
                extra = next((c for site in COMPLEMENT for c in others if c["site"] == site), None)
        rows.append({"chan": ch["id"], "name": ch["name"], "pick": pick, "extra": extra, "auto": auto,
                     "choices": uniq, "programmes": got.get(ch["id"])})
    return rows


def set_choice(db, chan, site=None, site_id=None, auto=False):
    """auto : choix automatique ; site vide : pas de grabber pour cette chaîne."""
    with db:
        if auto:
            db.execute("DELETE FROM grab_map WHERE chan=?", (chan,))
        else:
            db.execute("INSERT OR REPLACE INTO grab_map(chan, site, site_id) VALUES (?,?,?)",
                       (chan, site or "", site_id or ""))


# ---------------------------------------------------------------- lancement
def status(db, cfg):
    ok, v = node_info()
    s = settings(db)
    t = test_results(db)
    return {"node": v, "node_ok": ok, "installed": installed(cfg), "busy": _state["busy"],
            "log": _state["log"][-25:], "settings": dict(s, countries=countries_of(s)),
            "countries": countries(cfg), "test": {"when": t.get("when"), "countries": t.get("countries"),
                                                  "sites": t.get("sites", {})}}


def start(cfg, connect, what="run", force_install=False):
    """Lance l'installation ou la récupération en arrière-plan. Faux si une tâche tourne déjà."""
    if not _lock.acquire(blocking=False):
        return False
    _state["busy"] = what if what in ("install", "test") else "run"
    _state["started"] = now()
    _state["log"] = []

    def go():
        db = connect(cfg)
        try:
            install(cfg, force=force_install)
            if what == "run":
                run(db, cfg)
            elif what == "test":
                test(db, cfg)
        except Exception as e:
            _say("échec : %s" % str(e)[:300])
            save_settings(db, last=now(), result="erreur : %s" % str(e)[:200])
        finally:
            _state["busy"] = ""
            db.close()
            _lock.release()
    threading.Thread(target=go, name="grabber", daemon=True).start()
    return True


def run(db, cfg):
    """Récupère le guide des chaînes des bouquets et l'importe."""
    from . import epg_ext
    s = settings(db)
    rows = [r for r in plan(db, cfg) if r["pick"]]
    if not rows:
        save_settings(db, last=now(), result="aucune chaîne à récupérer : faites d'abord vos bouquets")
        _say("aucune chaîne à récupérer")
        return 0
    # une entrée par chaîne de site (deux chaînes Luciole identiques partagent la même récupération)
    ids, assign, pairs = {}, [], {}
    lines = []

    def entry(p, name):
        k = (p["site"], p["site_id"])
        if k not in ids:
            ids[k] = "g%d" % (len(ids) + 1)
            lines.append('  <channel site="%s" site_id="%s" lang="%s" xmltv_id="%s">%s</channel>'
                         % (_x(p["site"]), _x(p["site_id"]), _x(p.get("lang") or "fr"), ids[k], _x(name)))
        return ids[k]
    for r in rows:
        gid = entry(r["pick"], r["name"])
        if r.get("extra"):
            pairs[gid] = entry(r["extra"], r["name"])     # complément de cette chaîne
        assign.append((r["chan"], gid))
    root = base(cfg)
    chx = os.path.join(root, "luciole.channels.xml")
    out = os.path.join(root, "guide.xml")
    with open(chx, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<channels>\n' + "\n".join(lines) + "\n</channels>\n")
    days = max(1, min(7, int(s.get("days") or 3)))
    _say("récupération : %d chaînes, %d jours…" % (len(ids), days))
    t0 = time.time()
    p = _grab(cfg, chx, out + ".new", days)
    tail = p.stdout.decode("utf-8", "replace").strip().splitlines()[-6:]
    for line in tail:
        _say(line[:200])
    if p.returncode != 0 or not os.path.exists(out + ".new"):
        err = (p.stderr.decode("utf-8", "replace").strip().splitlines() or ["échec"])[-1][:200]
        raise RuntimeError("récupération : " + err)
    merged = complete(out + ".new", pairs, {g for _c, g in assign})
    if merged:
        _say("complétés par un 2e site : %d résumés, %d images" % merged)
    os.replace(out + ".new", out)
    # la source de guide « grabber » : toujours en tête de liste (priorité)
    src = db.execute("SELECT id FROM epg_src WHERE url=?", (URL,)).fetchone()
    with db:
        top = db.execute("SELECT COALESCE(MIN(pos), 1) - 1 FROM epg_src").fetchone()[0]
        if src:
            src_id = src["id"]
            db.execute("UPDATE epg_src SET pos=?, enabled=1 WHERE id=?", (top, src_id))
        else:
            src_id = db.execute("INSERT INTO epg_src(url, name, pos, enabled) VALUES (?,?,?,1)",
                                (URL, "Grabber Luciole", top)).lastrowid
        db.execute("DELETE FROM grab_assign")
        db.executemany("INSERT OR REPLACE INTO grab_assign(chan, xid) VALUES (?,?)", assign)
    epg_ext.set_grabber_file(out)
    n = epg_ext.fetch(db, src_id, days * 24 + 12)
    epg_ext.automap(db)                      # les chaînes récupérées passent devant les autres sources
    filled = db.execute("SELECT COUNT(DISTINCT channel) FROM epg WHERE src=?", (src_id,)).fetchone()[0]
    msg = "%d programmes pour %d chaînes sur %d (%d min)" % (n, filled, len(ids), (time.time() - t0) // 60)
    save_settings(db, last=now(), last_ok=now(), result=msg)
    _say("terminé : " + msg)
    return n


def _grab(cfg, chx, out, days, conns=2, timeout=4 * 3600):
    p = subprocess.run([_which("npm"), "run", "grab", "---", "--channels=" + chx, "--output=" + out,
                        "--days=%d" % days, "--maxConnections=%d" % conns, "--timeout=30000"],
                       cwd=repo(cfg), capture_output=True, timeout=timeout, env=_env(cfg))
    return p


def _img_size(url):
    """(largeur, hauteur) d'une image du guide, lue en ligne ; None si elle ne se charge pas."""
    try:
        from PIL import Image
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return Image.open(io.BytesIO(r.read(4 * 1024 * 1024))).size
    except Exception:
        return None


def test(db, cfg):
    """Essaie, sur une journée, chaque site possible de chaque chaîne des bouquets (pays choisis) :
    programmes, résumés, images (taille et sens). Le résultat classe les sites ; le choix automatique suit."""
    rows = plan(db, cfg)
    pairs, lines = {}, []
    for r in rows:
        for c in r["choices"]:
            k = (c["site"], c["site_id"])
            if k not in pairs:
                tid = "t%d" % (len(pairs) + 1)
                pairs[k] = tid
                lines.append('  <channel site="%s" site_id="%s" lang="%s" xmltv_id="%s">%s</channel>'
                             % (_x(c["site"]), _x(c["site_id"]), _x(c.get("lang") or "fr"), tid, _x(c["name"])))
    if not pairs:
        _say("rien à tester : aucune chaîne des bouquets n'est connue des sites des pays choisis")
        return
    sites = sorted({k[0] for k in pairs})
    _say("test de %d sites sur %d chaînes (%d essais, une journée chacun)…" % (len(sites), len(rows), len(pairs)))
    root = base(cfg)
    chx, out = os.path.join(root, "test.channels.xml"), os.path.join(root, "test.xml")
    with open(chx, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<channels>\n' + "\n".join(lines) + "\n</channels>\n")
    if os.path.exists(out):
        os.remove(out)
    p = _grab(cfg, chx, out, 1, conns=4, timeout=3 * 3600)
    if not os.path.exists(out):
        raise RuntimeError("test : " + ((p.stderr.decode("utf-8", "replace").strip().splitlines() or ["échec"])[-1][:200]))
    # mesures par essai
    stat = {tid: {"n": 0, "desc": 0, "img": 0, "t0": None, "t1": None, "pics": []} for tid in pairs.values()}
    for el in ET.parse(out).getroot().iter("programme"):
        m = stat.get(el.get("channel"))
        if m is None:
            continue
        m["n"] += 1
        m["desc"] += bool((el.findtext("desc") or "").strip())
        pics = [x.text.strip() for x in el.findall("image") if (x.text or "").strip()] + \
            [x.get("src") for x in el.findall("icon") if x.get("src")]
        if pics:
            m["img"] += 1
            if len(m["pics"]) < 2:
                land = [x.text.strip() for x in el.findall("image") if (x.text or "").strip() and x.get("orient") == "L"]
                m["pics"].append((land or pics)[0])
        try:
            a = time.mktime(time.strptime(el.get("start")[:14], "%Y%m%d%H%M%S"))
            b = time.mktime(time.strptime(el.get("stop")[:14], "%Y%m%d%H%M%S"))
            m["t0"] = a if m["t0"] is None else min(m["t0"], a)
            m["t1"] = b if m["t1"] is None else max(m["t1"], b)
        except (TypeError, ValueError):
            pass
    # images : taille et sens, sur quelques exemples par site
    site_info = {}
    for site in sites:
        urls = [u for (st_, _sid), tid in pairs.items() if st_ == site for u in stat[tid]["pics"]][:3]
        sizes = [x for x in (_img_size(u) for u in urls) if x]
        info = {"tested": sum(1 for k in pairs if k[0] == site),
                "ok": sum(1 for k, tid in pairs.items() if k[0] == site and stat[tid]["n"])}
        if sizes:
            w, h = max(sizes, key=lambda x: x[0] * x[1])
            info.update(w=w, h=h, landscape=w >= h)
        tot = [stat[tid] for k, tid in pairs.items() if k[0] == site and stat[tid]["n"]]
        if tot:
            n = sum(m["n"] for m in tot)
            info.update(desc=round(100 * sum(m["desc"] for m in tot) / n), img=round(100 * sum(m["img"] for m in tot) / n),
                        progs=n)
        site_info[site] = info
    chans = {}
    for r in rows:
        res = {}
        for c in r["choices"]:
            m = stat[pairs[(c["site"], c["site_id"])]]
            d = {"n": m["n"]}
            if m["n"]:
                d.update(desc=round(100 * m["desc"] / m["n"]), img=round(100 * m["img"] / m["n"]),
                         days=round(((m["t1"] or 0) - (m["t0"] or 0)) / 86400, 2))
            res[c["site"] + "|" + c["site_id"]] = d
        chans[str(r["chan"])] = res
    data = {"when": now(), "countries": countries_of(settings(db)), "sites": site_info, "chans": chans}
    with db:
        db.execute("INSERT OR REPLACE INTO meta VALUES ('grabber_test', ?)", (json.dumps(data),))
    good = sorted(site_info.items(), key=lambda kv: -(kv[1].get("ok", 0)))
    _say("test terminé : " + ", ".join("%s %d/%d" % (k, v.get("ok", 0), v["tested"]) for k, v in good[:8]))
    return data


def complete(path, pairs, primaries=()):
    """Comble les trous d'un site avec son complément, programme par programme (même début, à 10 min près) :
    résumé manquant, image manquante ; si le premier site n'a rien donné, les programmes du complément.
    Les chaînes de complément sont ensuite retirées du fichier. Renvoie (résumés, images) ajoutés."""
    if not pairs:
        return (0, 0)
    import bisect
    tree = ET.parse(path)
    tv = tree.getroot()
    progs = {}
    for el in tv.findall("programme"):
        progs.setdefault(el.get("channel"), []).append(el)

    def start(el):
        try:
            return time.mktime(time.strptime((el.get("start") or "")[:14], "%Y%m%d%H%M%S"))
        except ValueError:
            return 0
    import copy
    used = set(pairs.values()) - set(primaries) - set(pairs.keys())   # chaînes qui ne servent qu'en complément
    n_desc = n_img = 0
    for gid, cid in pairs.items():
        mine, other = progs.get(gid, []), progs.get(cid, [])
        if not other:
            continue
        if not mine:
            # rien sur le premier site : les programmes du complément (copiés : ils peuvent servir ailleurs)
            for el in other:
                c = copy.deepcopy(el)
                c.set("channel", gid)
                tv.append(c)
            continue
        other = sorted(other, key=start)
        keys = [start(e) for e in other]
        for el in mine:
            t = start(el)
            i = bisect.bisect_left(keys, t)
            best = min((j for j in (i - 1, i) if 0 <= j < len(other)), key=lambda j: abs(keys[j] - t), default=None)
            if best is None or abs(keys[best] - t) > 600:
                continue
            o = other[best]
            if not (el.findtext("desc") or "").strip() and (o.findtext("desc") or "").strip():
                d = ET.SubElement(el, "desc", o.find("desc").attrib)
                d.text = o.findtext("desc")
                n_desc += 1
            if el.find("icon") is None and not el.findall("image"):
                got = False
                for tag in ("icon", "image"):
                    for x in o.findall(tag):
                        el.append(x)
                        got = True
                n_img += got
    # retire les chaînes et programmes qui ne servaient que de complément
    for el in list(tv):
        if (el.tag == "channel" and el.get("id") in used) or (el.tag == "programme" and el.get("channel") in used):
            tv.remove(el)
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return (n_desc, n_img)


def guide_file(cfg):
    return os.path.join(base(cfg), "guide.xml")


def _x(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ---------------------------------------------------------------- chaque nuit
def scheduler(cfg, connect):
    """Fil de fond : chaque nuit à l'heure réglée (4 h par défaut), si le grabber est activé."""
    def loop():
        time.sleep(120)
        while True:
            try:
                db = connect(cfg)
                try:
                    s = settings(db)
                    lt = time.localtime()
                    due = s.get("enabled") and lt.tm_hour == int(s.get("hour", 4)) and \
                        now() - int(s.get("last") or 0) > 20 * 3600
                finally:
                    db.close()
                if due:
                    start(cfg, connect, "run")
            except Exception as e:
                log.info("grabber (planification) : %s", e)
            time.sleep(600)
    threading.Thread(target=loop, name="grabber-nuit", daemon=True).start()
