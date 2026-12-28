"""La configuration modifiée depuis la page web (onglet Configuration) plutôt qu'au terminal.

Principes :
- les secrets (mots de passe des abonnements, clé TMDB) ne quittent jamais
  le serveur : la page sait seulement s'ils sont renseignés, et peut les remplacer ;
- tout est vérifié avant d'écrire, avec la même lecture que celle du démarrage (common.load_config) ;
- l'ancienne version est gardée dans le dossier des données (config.toml.bak) ;
- ce que la page ne connaît pas (filtres, réglages avancés) est recopié tel quel.

Un mot de passe d'administration facultatif protège cet onglet : haché comme le code parental,
il est demandé à chaque enregistrement.
"""
import copy
import json
import os
import shutil
import tempfile
import tomllib

from .common import DEFAULTS, XTREAM_DEFAULTS, is_example, load_config, to_int

# ce que la page modifie, section par section (le reste du fichier est conservé)
# (le téléviseur a déjà son onglet ; le jeton d'accès et le dossier des données restent au terminal)
FIELDS = {
    "server": ("listen", "port"),
    "sync": ("epg_hours", "timeout"),
    "medias": ("tmdb_key", "langue", "timeout", "tvdb_key", "tvdb_pin"),
}
SECRETS = {("medias", "tmdb_key"), ("medias", "tvdb_key"), ("medias", "tvdb_pin")}
XT_FIELDS = ("nom", "id", "type", "m3u", "server", "username", "password", "live_format", "epg_url", "replay_format",
             "replay_timezone", "decalage", "lettre", "couleur", "user_agent")
ADMIN_KEY = "admin_pw"


class ConfigError(ValueError):
    pass


def read_raw(path):
    with open(path, "rb") as f:
        return tomllib.load(f)


def _default(section, key):
    return DEFAULTS.get(section, {}).get(key)


def public(path):
    """La configuration telle que la page l'affiche : sans aucun secret."""
    raw = read_raw(path)
    out = {}
    for sec, keys in FIELDS.items():
        cur = dict(DEFAULTS.get(sec, {}))
        cur.update(raw.get(sec) or {})
        out[sec] = {}
        for k in keys:
            if (sec, k) in SECRETS:
                out[sec][k + "_set"] = bool(cur.get(k))
            else:
                out[sec][k] = cur.get(k)
    subs = raw.get("xtream") or []
    if isinstance(subs, dict):
        subs = [subs]
    out["xtream"] = []
    for x in subs:
        e = dict(XTREAM_DEFAULTS)
        e.update(x or {})
        view = {k: e.get(k) for k in XT_FIELDS if k not in ("password", "m3u")}
        view["password_set"] = bool(e.get("password"))
        view["m3u_set"] = bool(e.get("m3u"))          # l'adresse d'une liste porte souvent identifiant et mot de passe
        view["type"] = "m3u" if str(e.get("type") or "") == "m3u" else "xtream"
        if view["type"] == "m3u":
            view["server"] = ""
        view["exemple"] = is_example(x)
        view["_was"] = len(out["xtream"])
        out["xtream"].append(view)
    out["data_dir"] = (raw.get("server") or {}).get("data_dir") or DEFAULTS["server"]["data_dir"]
    out["ecriture"] = bool((raw.get("medias") or {}).get("ecriture"))
    return out


def _coerce(value, like):
    """Ramène une valeur saisie au type de la valeur par défaut."""
    if isinstance(like, bool):
        return value in (True, 1, "1", "true", "on", "oui")
    if isinstance(like, int):
        v = to_int(value, None)
        if v is None:
            raise ConfigError("nombre attendu : %r" % (value,))
        return v
    return "" if value is None else str(value).strip()


def merge(raw, body):
    """Applique les changements de la page sur la configuration lue (sans perdre le reste)."""
    new = copy.deepcopy(raw)
    for sec, keys in FIELDS.items():
        got = body.get(sec)
        if not isinstance(got, dict):
            continue
        dst = new.setdefault(sec, {})
        for k in keys:
            if k not in got or got[k] is None:
                continue                                   # absent ou null : on garde
            dst[k] = _coerce(got[k], _default(sec, k))
    if "xtream" in body:
        before = raw.get("xtream") or []
        if isinstance(before, dict):
            before = [before]
        subs = []
        for i, e in enumerate(body.get("xtream") or [], 1):
            j = to_int(e.get("_was"), -1)                  # sa place dans le fichier lu (-1 : nouveau)
            prev = before[j] if 0 <= j < len(before) else {}
            x = copy.deepcopy(prev)                        # garde les clés inconnues de la page
            m3u = str(e.get("type") or "") == "m3u"
            for k in XT_FIELDS:
                if k in ("password", "m3u"):
                    continue
                if k in e and e[k] is not None:
                    x[k] = _coerce(e[k], XTREAM_DEFAULTS[k])
            if m3u:                                        # liste M3U : seulement son adresse (secrète)
                x["type"] = "m3u"
                if e.get("m3u"):
                    x["m3u"] = str(e["m3u"]).strip()
                elif not prev.get("m3u"):
                    raise ConfigError("abonnement n°%d : adresse de la liste M3U manquante" % i)
                for k in ("server", "username", "password", "live_format", "replay_format", "replay_timezone"):
                    x.pop(k, None)
                subs.append({k: v for k, v in x.items() if v not in ("", None) or k == "m3u"})
                continue
            x.pop("type", None)
            x.pop("m3u", None)
            if e.get("password"):
                x["password"] = str(e["password"])
            elif not prev.get("password"):
                raise ConfigError("abonnement n°%d : mot de passe manquant" % i)
            subs.append({k: v for k, v in x.items() if v not in ("", None) or k in ("server", "username", "password")})
        new["xtream"] = subs
    port = to_int((new.get("server") or {}).get("port"), 8765)
    if not 1 <= port <= 65535:
        raise ConfigError("port : entre 1 et 65535")
    return new


# ---------- écriture TOML (ce qu'il faut pour ce fichier : tables, listes de tables, valeurs simples) ----------
def _val(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_val(i) for i in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


def _key(k):
    return k if k.replace("_", "").replace("-", "").isalnum() and k.isascii() else json.dumps(k, ensure_ascii=False)


def _table(lines, head, d):
    simple = {k: v for k, v in d.items() if not isinstance(v, dict)}
    subs = {k: v for k, v in d.items() if isinstance(v, dict)}
    lines.append(head)
    for k, v in simple.items():
        lines.append("%s = %s" % (_key(k), _val(v)))
    lines.append("")
    name = head.strip("[]")
    for k, v in subs.items():
        _table(lines, "[%s.%s]" % (name, _key(k)), v)


def dumps(conf):
    lines = ["# Configuration de Luciole.",
             "# Modifiable depuis la page web (Réglages > Configuration) ou ici, à la main.",
             "# La version précédente est gardée dans le dossier des données : config.toml.bak", ""]
    for x in conf.get("xtream") or []:
        _table(lines, "[[xtream]]", x)
    for sec, d in conf.items():
        if sec == "xtream":
            continue
        if isinstance(d, dict):
            _table(lines, "[%s]" % _key(sec), d)
        else:
            lines.insert(4, "%s = %s" % (_key(sec), _val(d)))
    return "\n".join(lines).rstrip() + "\n"


def check(text, data_dir):
    """Relit le texte comme au démarrage : ConfigError avec le message en cas de problème."""
    fd, tmp = tempfile.mkstemp(suffix=".toml", dir=data_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        try:
            return load_config(tmp)
        except SystemExit as e:
            raise ConfigError(str(e).replace("config.toml : ", "").replace("config.toml, ", ""))
        except tomllib.TOMLDecodeError as e:
            raise ConfigError("fichier illisible : %s" % e)
    finally:
        os.unlink(tmp)


def write(path, text, data_dir):
    """Garde l'ancienne version puis réécrit le fichier sur place (le dossier /etc/luciole reste fermé)."""
    if not os.access(path, os.W_OK):
        raise ConfigError("le serveur n'a pas le droit d'écrire %s : relancez install.sh "
                          "(il donne ce droit au service)" % path)
    shutil.copyfile(path, os.path.join(data_dir, "config.toml.bak"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


# ---------- mot de passe d'administration (facultatif) ----------
def has_admin(db):
    r = db.execute("SELECT v FROM meta WHERE k=?", (ADMIN_KEY,)).fetchone()
    return bool(r and r["v"])


def admin_ok(db, password):
    """Vrai s'il n'y a pas de mot de passe, ou si c'est le bon (un mauvais coûte une seconde)."""
    import hmac
    import time
    from .lock import _hash
    r = db.execute("SELECT v FROM meta WHERE k=?", (ADMIN_KEY,)).fetchone()
    if not r or not r["v"]:
        return True
    if not isinstance(password, str) or not password:
        return False
    salt, digest = r["v"].split("$", 1)
    ok = hmac.compare_digest(_hash(password, bytes.fromhex(salt)), digest)
    if not ok:
        time.sleep(1)
    return ok


def set_admin(db, password):
    """Nouveau mot de passe (au moins 6 caractères), ou "" pour le retirer."""
    from .lock import _hash
    with db:
        if not password:
            db.execute("DELETE FROM meta WHERE k=?", (ADMIN_KEY,))
            return
        if len(password) < 6:
            raise ConfigError("mot de passe trop court : 6 caractères au moins")
        salt = os.urandom(16)
        db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)", (ADMIN_KEY, salt.hex() + "$" + _hash(password, salt)))
