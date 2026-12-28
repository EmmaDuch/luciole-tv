"""Tester les chaînes d'un bouquet sur chacune de leurs sources (principale et secours).

    luciole-tester-chaines                 liste les bouquets
    luciole-tester-chaines "MA TV"         teste toutes les chaînes du bouquet
    luciole-tester-chaines "MA TV" --chaine "RTL"   seulement les chaînes dont le nom contient « RTL »

Pour chaque source, quelques secondes du flux sont lues avec ffmpeg : réponse, vidéo (codec, taille),
pistes son (langue, format) et surtout pistes MUETTES. Le rapport conseille la meilleure source principale.
Rien n'est modifié : les changements se font ensuite dans l'éditeur (page web).

Passe par le serveur Luciole qui tourne (comme la TV) : à lancer sur la machine du serveur, de préférence
quand personne ne regarde (chaque essai occupe la connexion de l'abonnement). Aucune adresse ni identifiant
du fournisseur n'est affiché.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import load_ua, ua_for
from .common import load_config

SILENT_DB = -70.0          # sous ce niveau (crête), la piste est considérée muette


class Api:
    def __init__(self, port, token):
        self.base = "http://127.0.0.1:%d" % port
        self.token = token

    def get(self, path, timeout=40):
        req = urllib.request.Request(self.base + path)
        if self.token:
            req.add_header("X-Luciole-Token", self.token)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode("utf-8")).get("error")
            except ValueError:
                msg = None
            raise RuntimeError("%s (code %d)" % (msg or "refus du serveur", e.code))


def hide(text):
    return re.sub(r"(https?|rtmp|rtsp)://\S+", "<adresse>", text or "")


def probe(url, secs, ua):
    """Lit `secs` secondes : flux, pistes et niveau sonore de chaque piste son (sans rien afficher d'adresse)."""
    t0 = time.time()
    base = ["-hide_banner", "-nostdin", "-user_agent", ua, "-rw_timeout", "15000000",
            "-analyzeduration", "8000000", "-probesize", "20000000"]
    try:
        p = subprocess.run(["ffprobe", "-v", "error"] + base[2:] + ["-show_streams", "-of", "json", url],
                           capture_output=True, timeout=45)
    except subprocess.TimeoutExpired:
        return {"ok": False, "why": "aucune réponse en 45 s"}
    answer = time.time() - t0
    if p.returncode != 0:
        err = hide(p.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] and
                   p.stderr.decode("utf-8", "replace").strip().splitlines()[-1] or "flux illisible")
        return {"ok": False, "why": err}
    streams = json.loads(p.stdout.decode("utf-8") or "{}").get("streams") or []
    video = [s for s in streams if s.get("codec_type") == "video" and s.get("codec_name") not in ("mjpeg", "png")]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    out = {"ok": bool(video or audio), "answer": answer, "video": None, "audio": []}
    if video:
        v = video[0]
        out["video"] = "%s %sp" % (v.get("codec_name"), v.get("height") or "?")
        out["vcodec"], out["height"] = v.get("codec_name"), v.get("height") or 0
    for s in audio:
        tags = s.get("tags") or {}
        out["audio"].append({"lang": tags.get("language") or "", "codec": s.get("codec_name") or "?",
                             "ch": s.get("channels") or 0, "default": bool((s.get("disposition") or {}).get("default")),
                             "max": None})
    if not audio:
        return out
    # niveau sonore : une sortie « null » par piste, chacune avec son volumedetect
    cmd = ["ffmpeg", "-v", "info"] + base + ["-i", url, "-t", str(secs)]
    for i in range(min(len(audio), 4)):
        cmd += ["-map", "0:a:%d" % i, "-af", "volumedetect", "-f", "null", "-"]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=secs + 40)
        log = p.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        out["why"] = "le son n'a pas pu être mesuré (flux trop lent)"
        return out
    peaks = re.findall(r"max_volume:\s*(-?inf|-?[\d.]+) dB", log)
    for a, pk in zip(out["audio"], peaks):
        a["max"] = -999.0 if "inf" in pk else float(pk)
    if not peaks:
        out["why"] = "aucun son reçu pendant %d s" % secs
    return out


def score(r):
    """Plus c'est haut, mieux c'est. Piste son par défaut muette : la TV fige l'image (vu sur RTL-TVI)."""
    if not r.get("ok"):
        return -1000
    s = 100
    aud = r.get("audio") or []
    first = aud[0] if aud else None
    if not aud:
        s -= 300
    elif first.get("max") is not None and first["max"] <= SILENT_DB:
        s -= 250 if any(a.get("max") is not None and a["max"] > SILENT_DB for a in aud) else 300
    elif first.get("max") is None:
        s -= 40
    if r.get("vcodec") == "hevc":
        s -= 15                     # lu par la TV et l'appli, pas par les navigateurs
    s += min(r.get("height") or 0, 2160) // 60
    s -= int(min(r.get("answer") or 0, 20) * 2)
    return s


def verdict(r):
    if not r.get("ok"):
        return "ÉCHEC : " + (r.get("why") or "flux illisible")
    aud = r.get("audio") or []
    if not aud:
        return "pas de son dans le flux"
    first = aud[0]
    if first.get("max") is not None and first["max"] <= SILENT_DB:
        good = [i + 1 for i, a in enumerate(aud) if a.get("max") is not None and a["max"] > SILENT_DB]
        return ("1re piste son MUETTE, son sur la piste %s" % good[0]) if good else "toutes les pistes son MUETTES"
    if r.get("why"):
        return r["why"]
    return "OK"


def describe(r):
    if not r.get("ok"):
        return ""
    bits = [r.get("video") or "pas de vidéo"]
    for a in r.get("audio") or []:
        lvl = "?" if a.get("max") is None else ("muette" if a["max"] <= SILENT_DB else "son")
        bits.append("%s%s%s (%s)" % (a["codec"], " " + a["lang"] if a["lang"] else "",
                                     " %dch" % a["ch"] if a["ch"] else "", lvl))
    bits.append("réponse %.1f s" % (r.get("answer") or 0))
    return " · ".join(bits)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="luciole-tester-chaines",
                                 description="Teste les chaînes d'un bouquet sur chacune de leurs sources.")
    ap.add_argument("bouquet", nargs="?", help="nom du bouquet (sans : la liste des bouquets)")
    ap.add_argument("--chaine", help="seulement les chaînes dont le nom contient ce texte")
    ap.add_argument("--duree", type=int, default=6, help="secondes de son mesurées par source (6)")
    ap.add_argument("--json", help="enregistre aussi le résultat complet dans ce fichier")
    a = ap.parse_args(argv)

    cfg = load_config()
    load_ua(os.path.join(cfg["server"]["data_dir"], "ua.json"))
    api = Api(int(cfg["server"]["port"]), str(cfg["server"].get("token") or ""))
    for tool in ("ffprobe", "ffmpeg"):
        if subprocess.run(["sh", "-c", "command -v " + tool], capture_output=True).returncode != 0:
            sys.exit("%s n'est pas installé (apt install ffmpeg)" % tool)
    try:
        cats = api.get("/api/categories?kind=live")
    except (OSError, RuntimeError) as e:
        sys.exit("Le serveur Luciole ne répond pas (%s). Est-il démarré ?" % e)
    own = [c for c in cats if c.get("own")]
    if not a.bouquet:
        print("Vos bouquets de chaînes :")
        for c in own:
            print("  %-30s %d chaînes" % (c["name"], c.get("count") or 0))
        print('\nExemple : luciole-tester-chaines "%s"' % (own[0]["name"] if own else "MA TV"))
        return 0
    want = a.bouquet.strip().lower()
    bq = next((c for c in own if c["name"].strip().lower() == want), None) or \
        next((c for c in cats if c["name"].strip().lower() == want), None)
    if not bq:
        sys.exit("Bouquet « %s » introuvable. Lancez sans argument pour voir la liste." % a.bouquet)
    chans = api.get("/api/live?cat=" + urllib.parse.quote(str(bq["id"]))).get("channels") or []
    if a.chaine:
        chans = [c for c in chans if a.chaine.lower() in (c.get("name") or "").lower()]
    print("Bouquet « %s » : %d chaînes. Gardez les autres appareils éteints pendant le test.\n" % (bq["name"], len(chans)))

    report = []
    for n, ch in enumerate(chans, 1):
        src = api.get("/api/live/sources?id=%s" % ch["id"])
        cands = [src["main"]] + (src.get("sources") or [])
        ids = [c["id"] for c in cands]
        print("[%d/%d] %s %s" % (n, len(chans), ch.get("num") or "", ch.get("name")))
        rows = []
        for i, c in enumerate(cands):
            label = "%s %s · %s%s" % ("principale" if i == 0 else "secours %d" % i, c.get("quality") or "",
                                      c.get("provider") or "?", "" if c.get("name") == ch.get("name") else
                                      " (« %s »)" % c.get("name"))
            others = ",".join(str(x) for x in ids if x != c["id"])
            beat = None
            try:
                d = api.get("/api/play?kind=live&preview=1&id=%s%s" % (ids[0], "&skip=" + others if others else ""))
                beat = d.get("beat")
                if d.get("local") or d.get("recording"):
                    r = {"ok": False, "why": "chaîne en cours d'enregistrement : testez plus tard"}
                elif (d.get("source") or {}).get("id") not in (None, c["id"]):
                    r = {"ok": False, "why": "le serveur a choisi une autre source (abonnement occupé ?)"}
                else:
                    r = probe(d["url"], a.duree, ua_for(d["url"]))
            except RuntimeError as e:
                r = {"ok": False, "why": str(e)}
            finally:
                if beat:
                    try:
                        api.get("/api/beat?stop=1&b=" + urllib.parse.quote(str(beat)))
                    except (OSError, RuntimeError):
                        pass
            r.update(id=c["id"], label=label.replace("  ", " "), score=score(r), verdict=verdict(r))
            rows.append(r)
            print("    %-44s %s" % (r["label"][:44], r["verdict"]))
            if r.get("ok"):
                print("    %-44s %s" % ("", describe(r)))
            time.sleep(1.5)            # le fournisseur ferme la connexion avant l'essai suivant
        best = max(rows, key=lambda x: x["score"])
        if best is rows[0] or best["score"] <= rows[0]["score"]:
            advice = "garder la principale" if rows[0]["score"] > 0 else "aucune source ne va bien"
        else:
            advice = "mettre en principale le %s" % best["label"]
        print("    → %s\n" % advice)
        report.append({"num": ch.get("num"), "name": ch.get("name"), "advice": advice, "sources": rows})

    print("=" * 70)
    print("RÉSUMÉ : chaînes à changer")
    todo = [x for x in report if not x["advice"].startswith("garder")]
    for x in todo:
        print("  %-4s %-28s %s" % (x["num"] or "", (x["name"] or "")[:28], x["advice"]))
    if not todo:
        print("  aucune : toutes les sources principales vont bien")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print("\nRésultat complet : %s" % a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
