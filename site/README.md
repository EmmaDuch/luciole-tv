# The Luciole website

A static site in English (`index.html`) and French (`fr/index.html`), made from `build.py`.

```sh
python3 site/build.py                          # relative addresses (preview)
python3 site/build.py https://your-domain.tld  # with the site's address, for link previews on social networks
cd site && python3 -m http.server 8080         # preview at http://localhost:8080
```

The whole `site/` folder is copied as it is to any web server. Pictures come from `images/` (resized to
`assets/img/`); fonts are Lora and Inter (SIL Open Font License), served from `assets/fonts/`.
