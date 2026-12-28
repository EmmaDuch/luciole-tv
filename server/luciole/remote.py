"""Télécommande des appareils Luciole (remix 134) : la TV, la page web et l'appli pour ordinateur se signalent au
serveur, disent ce qu'elles lisent et attendent des ordres (longue attente HTTP, sans connexion permanente).
Une domotique (ou tout autre outil) voit la liste des appareils et leur envoie des ordres par l'API :

  GET  /api/remote/devices                 appareils vus depuis 10 minutes, avec ce qu'ils lisent
  POST /api/remote/send   {dev, cmd, ...}   ordre pour un appareil (play, next, prev, pause, resume, stop) ;
                                            play accepte debut: true (film, épisode depuis le début)
  GET  /api/remote/poll   ?dev=&name=&kind= un appareil attend ses ordres (au plus 25 s)
  POST /api/remote/state  {dev, name, kind, state, media}  un appareil dit ce qu'il lit
"""
import json
import os
import threading
import time

ONLINE = 75            # un appareil qui n'a rien demandé depuis 75 s est « hors ligne »
FORGET = 7 * 86400     # une page web ou un ordinateur disparaît de la liste au bout d'une semaine (la TV jamais)
WAIT = 25              # durée d'une attente d'ordres
KINDS = ("tv", "web", "desktop", "android")
CMDS = ("play", "next", "prev", "pause", "resume", "stop")


class Remote:
    def __init__(self, path=None):
        self.devs = {}
        self.cond = threading.Condition()
        self.path = path                      # appareils connus, gardés d'un redémarrage à l'autre
        try:
            with open(path, encoding="utf-8") as f:
                for d in json.load(f):
                    self.devs[d["id"]] = {"id": d["id"], "name": d.get("name") or "", "kind": d.get("kind") or "web",
                                          "ip": d.get("ip") or "", "seen": d.get("seen") or 0, "state": "idle",
                                          "media": None, "since": 0, "queue": []}
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump([{k: d[k] for k in ("id", "name", "kind", "ip", "seen")} for d in self.devs.values()], f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def forget(self, dev):
        with self.cond:
            gone = self.devs.pop(dev, None) is not None
            self._save()
            return gone

    def _dev(self, dev, name=None, kind=None, ip=None):
        d = self.devs.get(dev)
        new = d is None
        if new:
            d = self.devs[dev] = {"id": dev, "name": "", "kind": "web", "ip": "", "seen": 0, "state": "idle",
                                  "media": None, "since": 0, "queue": []}
        old = (d["name"], d["kind"], d["ip"])
        if name:
            d["name"] = str(name)[:60]
        if kind in KINDS:
            d["kind"] = kind
        if ip:
            d["ip"] = ip
        save = new or old != (d["name"], d["kind"], d["ip"]) or time.time() - d["seen"] > 3600
        d["seen"] = time.time()
        if save:
            self._save()
        return d

    def _clean(self):
        t = time.time()
        old = [k for k, d in self.devs.items() if d["kind"] != "tv" and t - d["seen"] > FORGET]
        for k in old:
            del self.devs[k]
        if old:
            self._save()

    def poll(self, dev, name=None, kind=None, ip=None, wait=WAIT):
        """L'appareil attend ses ordres : rend la liste dès qu'il y en a, sinon une liste vide au bout de `wait`."""
        if not dev:
            return []
        end = time.time() + max(0, min(wait, WAIT))
        with self.cond:
            d = self._dev(dev, name, kind, ip)
            while not d["queue"]:
                left = end - time.time()
                if left <= 0:
                    break
                self.cond.wait(left)
                d = self._dev(dev)
            out, d["queue"] = d["queue"], []
            return out

    def state(self, dev, name=None, kind=None, ip=None, state="idle", media=None):
        if not dev:
            return
        with self.cond:
            d = self._dev(dev, name, kind, ip)
            st = state if state in ("playing", "paused", "idle", "buffering") else "idle"
            if st != d["state"] or (media or {}).get("key") != (d["media"] or {}).get("key"):
                d["since"] = time.time()
            d["state"], d["media"] = st, (media if st != "idle" else None)

    def online(self, dev):
        d = self.devs.get(dev)
        return bool(d) and time.time() - d["seen"] < ONLINE

    def kind_of(self, dev):
        d = self.devs.get(dev)
        return d["kind"] if d else None

    def send(self, dev, cmd):
        with self.cond:
            d = self.devs.get(dev)
            if d is None:
                return False
            if time.time() - d["seen"] > ONLINE:
                # appareil éteint : seul le dernier ordre de lecture attend son retour (au plus 2 minutes)
                d["queue"] = [c for c in d["queue"] if time.time() - c["ts"] < 120 and c.get("cmd") == "play"]
            # deux ordres « chaîne suivante » d'affilée se cumulent ; un nouvel ordre de lecture remplace l'ancien
            if cmd.get("cmd") == "play":
                d["queue"] = [c for c in d["queue"] if c.get("cmd") not in ("play", "next", "prev")]
            d["queue"].append(dict(cmd, ts=time.time()))
            d["queue"] = d["queue"][-10:]
            self.cond.notify_all()
            return True

    def listing(self):
        t = time.time()
        with self.cond:
            self._clean()
            out = []
            for d in sorted(self.devs.values(), key=lambda x: (x["kind"] != "tv", x["name"].lower())):
                out.append({"id": d["id"], "name": d["name"] or d["id"], "kind": d["kind"], "ip": d["ip"],
                            "online": t - d["seen"] < ONLINE, "state": d["state"] if t - d["seen"] < ONLINE else "off",
                            "media": dict(d["media"]) if d["media"] else None, "since": int(d["since"])})
            return out
