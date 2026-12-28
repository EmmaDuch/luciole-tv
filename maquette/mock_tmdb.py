"""Faux TMDB pour la maquette : recherche de films et de séries, avec genres et images.

    python3 mock_tmdb.py --port 9201
Dans config.toml : [medias] tmdb_key = "demo", tmdb_api = "http://127.0.0.1:9201/3",
                   tmdb_img = "http://127.0.0.1:9201/img"
"""
import argparse
import io
import json
import random
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw

GENRES = [28, 12, 16, 35, 80, 99, 18, 14, 27, 878, 53, 10749]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, ctype, data):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path.startswith("/img/"):
            rnd = random.Random(u.path)
            w, h = (500, 750) if "p" in u.path.rsplit("/", 1)[-1][:2] else (1280, 720)
            img = Image.new("RGB", (w, h), tuple(rnd.randrange(40, 200) for _ in range(3)))
            ImageDraw.Draw(img).ellipse((w * .2, h * .2, w * .8, h * .8), fill=tuple(rnd.randrange(0, 255) for _ in range(3)))
            buf = io.BytesIO(); img.save(buf, "JPEG")
            return self.send("image/jpeg", buf.getvalue())
        if u.path in ("/3/search/movie", "/3/search/tv"):
            term = q.get("query", "")
            rnd = random.Random(term.lower())
            res = []
            for i in range(3):
                g = rnd.sample(GENRES, 2)
                res.append({"id": rnd.randrange(1000, 99999), "title": term, "name": term,
                            "release_date": "20%02d-05-01" % rnd.randrange(0, 25), "genre_ids": g,
                            "overview": "Résumé TMDB de « %s »." % term,
                            "poster_path": "/p%d.jpg" % rnd.randrange(1, 999), "backdrop_path": "/b%d.jpg" % rnd.randrange(1, 999)})
            return self.send("application/json", json.dumps({"results": res}).encode())
        if u.path.endswith("/images"):
            rnd = random.Random(u.path)
            langs = [None, "fr", "en"]
            return self.send("application/json", json.dumps({
                "backdrops": [{"file_path": "/b%d.jpg" % rnd.randrange(1, 999), "width": 1920, "height": 1080,
                               "iso_639_1": langs[i % 3], "vote_average": rnd.random() * 10} for i in range(9)],
                "posters": [{"file_path": "/p%d.jpg" % rnd.randrange(1, 999), "width": 1000, "height": 1500,
                             "iso_639_1": langs[i % 3], "vote_average": rnd.random() * 10} for i in range(12)]}).encode())
        if u.path.startswith(("/3/movie/", "/3/tv/")) and u.path.count("/") == 3:
            rnd = random.Random(u.path)
            names = ["Camille Laurent", "Hugo Mercier", "Léa Fontaine", "Nathan Roche", "Inès Moreau", "Paul Garnier",
                     "Sarah Lambert", "Lucas Dubois", "Emma Girard", "Jules Bonnet", "Chloé Martin", "Adam Faure"]
            roles = ["Elle-même", "Le commissaire", "Marie", "Thomas", "La voisine", "Le père", "Julie", "Le chef", "Alex"]
            cast = [{"name": n, "character": rnd.choice(roles),
                     "profile_path": ("/p%d.jpg" % rnd.randrange(1, 999)) if i % 5 != 4 else None}
                    for i, n in enumerate(rnd.sample(names, 10))]
            # résumé : en français pour les numéros impairs, en anglais seulement pour les pairs (comme sur TMDB)
            tid = int(u.path.rsplit("/", 1)[-1])
            lang = (q.get("language") or "fr-FR")[:2]
            ov = ("Résumé en français de la fiche TMDB n° %d : une histoire pleine de rebondissements." % tid if tid % 2
                  else ("" if lang == "fr" else "English overview of TMDB entry %d: a story full of twists." % tid))
            return self.send("application/json", json.dumps({"overview": ov, "poster_path": "/p%d.jpg" % tid,
                "backdrop_path": "/b%d.jpg" % tid, "vote_average": 7.3,
                "genres": [{"id": 18, "name": "Drame"}, {"id": 80, "name": "Policier"}],
                "credits": {"cast": cast, "crew": [{"name": "Claire Vidal", "job": "Director"}]}}).encode())
        # faux TheTVDB (v4) : tvdb_api = "http://127.0.0.1:9201/tvdb"
        if u.path == "/tvdb/search":
            if self.headers.get("Authorization") != "Bearer jeton-demo":
                self.send_response(401); self.end_headers(); return
            term = (q.get("query") or "").strip()
            return self.send("application/json", json.dumps({"data": [
                {"tvdb_id": "4242", "name": term + " (UK)", "year": "2001", "overview": "Wrong one."},
                {"tvdb_id": "4243", "name": term, "year": "2010", "overview": "An English overview.",
                 "overviews": {"fra": "Le magazine « %s » en français, d'après TheTVDB." % term},
                 "translations": {"fra": term}, "image_url": "http://127.0.0.1:9201/img/tv%d.jpg" % len(term),
                 "genres": ["Documentaire", "Voyage"]}]}).encode())
        self.send("application/json", b"{}")

    def do_POST(self):
        if self.path == "/tvdb/login":
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            if body.get("apikey") != "tvdb-demo":
                self.send_response(401); self.end_headers(); return
            return self.send("application/json", json.dumps({"data": {"token": "jeton-demo"}}).encode())
        self.send_response(404); self.end_headers()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9201)
    a = ap.parse_args()
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
