/* Luciole — écrans de l'appli */
'use strict';

/* ---------- fabrication de cartes ---------- */
function progPct(p) {
  if (!p) return 0;
  return Math.max(0, Math.min(100, Math.round((nowSec() - p.start) / Math.max(1, p.stop - p.start) * 100)));
}
function artHTML(ch, prog, extra) {
  /* vignette 16:9 : image du programme si on en a une, sinon initiales sur fond coloré */
  var img = prog && prog.image ? prog.image : '';
  return '<div class="tile16' + (extra || '') + '" style="background:' + tint(ch.id) + '">' +
    (img ? '<img loading="lazy" src="' + esc(API.img(img)) + '" alt="" onerror="this.remove()">' : '') +
    '<span class="ini">' + esc(initials(ch.name)) + '</span>' +
    '<span class="lv">' + tr('EN DIRECT') + '</span>' + srcBadge(ch.src, 'tl') +
    '<span class="n">' + esc(ch.num ? ch.num + ' · ' + ch.name : ch.name) + '</span>' +
    (prog ? '<div class="bar"><i style="width:' + progPct(prog) + '%;background:var(--accent)"></i></div>' : '') +
    '</div>';
}
function chCardHTML(ch, idx) {
  return '<div class="card focusable" data-key="ch:' + ch.id + '" data-idx="' + idx + '" data-act="channel">' +
    artHTML(ch, ch.now) +
    '<div class="cap">' + esc(ch.now ? ch.now.title : ch.name) + '</div>' +
    '<div class="cap2">' + esc(ch.now ? ch.name : tr('Pas de guide')) + '</div></div>';
}
function posterHTML(it, idx, sub) {
  var p = it.progress, pct = p && !p.done ? p.pct : 0;
  return '<div class="poster focusable" data-key="' + it.kind + ':' + it.id + '" data-idx="' + idx + '" data-act="open">' +
    '<div class="art" style="background:' + tint(it.id) + '"><div class="fallback">' + esc(it.name) + '</div>' +
    (it.poster ? '<img loading="lazy" src="' + esc(API.img(it.poster)) + '" alt="" onerror="this.remove()">' : '') +
    (it.fav ? '<span class="badge">' + ICON.starFill + '</span>' : '') +
    (p && p.done ? '<span class="badge">' + ICON.check + '</span>' : '') +
    (it.src ? srcBadge(it.src, 'pl') : '') +
    vtagsHTML(it.vtags) +
    (pct > 0 ? '<div class="bar"><i style="width:' + pct + '%"></i></div>' : '') +
    '</div><div class="cap">' + esc(it.name) + '</div>' + (sub ? '<div class="cap2">' + esc(sub) + '</div>' : '') + '</div>';
}
/* résumé d'une fiche de programme : montré court (quelques lignes). S'il est plus long, OK dessus (ou un clic)
   l'ouvre en grand, en entier, par-dessus la fiche ; Retour revient à la fiche, un second Retour la ferme. */
function plotKeys(ov) {
  var plot = $('.pd-plot', ov.el);
  if (!plot) return;
  plot.classList.add('focusable', 'clamp');
  plot.setAttribute('data-key', 'pd-plot');
  var hint = el('<div class="pd-hint" hidden>' + tr('OK : lire tout le résumé') + '</div>');
  plot.parentNode.insertBefore(hint, plot.nextSibling);
  function more() { return plot.scrollHeight > plot.clientHeight + 4; }
  function upd() {
    var m = more();
    plot.classList.toggle('more', m);
    hint.hidden = !m;
  }
  ov._plotUpd = upd;
  function zoom() {
    if (!more()) return;
    var title = $('h2', ov.el);
    var z = { el: el('<div class="pd-zoom-back"><div class="pd-zoom" role="dialog">' +
      '<h2>' + esc(title ? title.textContent : '') + '</h2>' +
      '<div class="pd-zoom-text focusable" data-key="pd-zoom">' + plot.innerHTML + '</div>' +
      '<div class="pd-hint">' + tr('↑ ↓ : faire défiler · Retour : revenir') + '</div></div></div>') };
    var txt = $('.pd-zoom-text', z.el);
    z.onKey = function (k) {
      if (k === KEY.UP || k === KEY.DOWN) {
        txt.scrollTop = Math.max(0, txt.scrollTop + (k === KEY.UP ? -140 : 140));
        return true;
      }
      if (k === KEY.ENTER) { Router.closeOverlay(); return true; }
      return k === KEY.LEFT || k === KEY.RIGHT;
    };
    z.onEnter = function () { Router.closeOverlay(); };
    Router.overlay(z);
    place(z.el.firstChild);
  }
  /* la fenêtre part du résumé : son coin haut-droit sur celui du résumé, elle s'ouvre vers la gauche et le bas */
  function place(box) {
    var back = box.parentNode, br = back.getBoundingClientRect(), pr = plot.getBoundingClientRect();
    var k = back.offsetWidth / Math.max(1, br.width);              // l'appli peut être mise à l'échelle
    var right = (br.right - pr.right) * k - 14, top = (pr.top - br.top) * k - 18;
    var H = back.offsetHeight, h = box.offsetHeight;
    if (top + h > H - 30) top = Math.max(30, H - 30 - h);
    box.style.right = Math.max(20, right) + 'px';
    box.style.top = top + 'px';
    setTimeout(function () { box.classList.add('open'); }, 20);
  }
  var prevKey = ov.onKey;
  ov.onKey = function (k) {
    if (Focus.current === plot) {
      if (k === KEY.ENTER) { zoom(); return true; }
      if (k === KEY.DOWN) {
        var b = $('.pd-actions .focusable', ov.el);
        if (b) { Focus.set(b); return true; }
      }
    }
    return prevKey ? prevKey(k) : false;
  };
  var prevEnter = ov.onEnter;
  ov.onEnter = function (n) {
    if (n === plot) return zoom();                       // clic de souris sur le résumé
    return prevEnter ? prevEnter(n) : undefined;
  };
  upd();
  setTimeout(upd, 300);                                  // après l'arrivée des polices et de la fiche TMDB
}
/* fiche d'un programme du guide : complétée par TMDB (films, séries) ou TheTVDB (émissions) quand le titre est
   reconnu à l'identique ; le résumé du guide (souvent propre à l'épisode) reste, celui de TMDB le complète */
/* fiches TMDB des programmes, gardées dans l'appli : demandées d'avance (chaîne survolée dans la liste du lecteur)
   pour que la fiche s'ouvre directement avec son affiche */
var EpgInfo = (function () {
  var cache = {}, wait = {};
  function key(p) { return (p.title || '') + '|' + (p.categ || ''); }
  function get(p, cb) {
    var k = key(p);
    if (cache.hasOwnProperty(k)) { if (cb) cb(cache[k]); return; }
    if (wait[k]) { if (cb) wait[k].push(cb); return; }
    wait[k] = cb ? [cb] : [];
    API.get('/api/epg/info?title=' + encodeURIComponent(p.title) + '&categ=' + encodeURIComponent(p.categ || '') +
            '&desc=' + encodeURIComponent((p.desc || '').slice(0, 300))).then(function (c) {
      cache[k] = c && c.found ? c : null;
    }).catch(function () { /* panne : rien en cache, redemandé la prochaine fois */ }).then(function () {
      var l = wait[k] || []; delete wait[k];
      l.forEach(function (f) { f(cache.hasOwnProperty(k) ? cache[k] : null); });
    });
  }
  return {
    peek: function (p) { var k = key(p); return cache.hasOwnProperty(k) ? cache[k] : undefined; },
    get: get,
    prefetch: function (p) { if (p && p.title) get(p, null); }
  };
})();

function enrichProg(ov, p) {
  if (!p || !p.title) return;
  var art = $('.pd-art', ov.el), known = EpgInfo.peek(p);
  if (known !== undefined) return applyProg(ov, p, known);     // déjà là : la fiche s'ouvre avec son affiche
  // pas encore là : le bandeau attend la réponse (il ne s'affiche que s'il n'y a pas d'affiche TMDB),
  // au plus 1,5 s
  if (art) art.style.display = 'none';
  var shown = false;
  function reveal() { if (!shown && art && art.parentNode) { shown = true; art.style.display = ''; } }
  var guard = setTimeout(reveal, 1500);
  EpgInfo.get(p, function (c) {
    clearTimeout(guard);
    if (Router.overlays.indexOf(ov) < 0) return;
    if (!c || !c.poster) reveal();
    applyProg(ov, p, c);
  });
}
function applyProg(ov, p, c) {
  (function () {
    if (!c || !c.found || Router.overlays.indexOf(ov) < 0) return;
    var box = ov.el, meta = $('.pd-meta', box), plot = $('.pd-plot', box);
    if (!meta) return;
    // une affiche TMDB remplace le bandeau du haut : elle s'affiche en grand à côté des infos, et la place gagnée
    // revient au résumé ; sans affiche, le bandeau (image du guide, sinon fond TMDB) reste
    var oldArt = $('.pd-art', box);
    if (c.poster) {
      if (oldArt) oldArt.remove();
      box.classList.add('poster');
    } else if (!oldArt && c.backdrop) {
      box.insertBefore(el('<div class="pd-art"><img alt="" src="' + esc(API.img(c.backdrop)) + '" onerror="this.parentNode.remove()"></div>'), box.firstChild);
    }
    box.classList.add('rich');
    var facts = [c.year, (c.genres || []).join(', '), c.rating ? '★ ' + String(c.rating).replace('.', LANG === 'en' ? '.' : ',') : '']
      .filter(Boolean).map(function (x) { return esc(String(x)); }).join(' <span style="opacity:.45">|</span> ');
    var who = c.director ? tr(c.kind === 'movie' ? 'Réalisation : {n}' : 'Création : {n}', { n: c.director }) : '';
    var card = el('<div class="pd-card">' + (c.poster ? '<img alt="" src="' + esc(API.img(c.poster)) + '" onerror="this.remove()">' : '') +
      '<div class="pd-ctx">' + (facts ? '<div class="pd-facts">' + facts + '</div>' : '') +
      (c.cast && c.cast.length ? '<div class="pd-cast">' + esc(tr('Avec {n}', { n: c.cast.slice(0, 4).join(', ') })) + '</div>' : '') +
      (who ? '<div class="pd-cast">' + esc(who) + '</div>' : '') +
      '<div class="pd-src">' + esc(c.source === 'tvdb' ? 'TheTVDB' : (c.source === 'tmdb+tvdb' ? 'TMDB · TheTVDB' : 'TMDB')) + '</div></div></div>');
    meta.parentNode.insertBefore(card, meta.nextSibling);
    if (plot && c.overview) {
      var mine = (p.desc || '').trim();
      if (!mine) plot.textContent = c.overview;
      else if (mine.length < 160 && c.overview.indexOf(mine.slice(0, 40)) < 0) {
        plot.appendChild(el('<div class="pd-more">' + esc(c.overview) + '</div>'));
      }
    }
    if (ov._plotUpd) ov._plotUpd();
  })();
}
/* la version (VF, MULTI, VOST, 4K), quand l'affiche TMDB a remplacé celle du fournisseur et son bandeau */
function vtagsHTML(tags, cls) {
  if (!tags || !tags.length) return '';
  return '<span class="vtags' + (cls ? ' ' + cls : '') + '">' + tags.map(function (t) {
    return '<i class="vt-' + esc(t.toLowerCase()) + '">' + esc(t) + '</i>';
  }).join('') + '</span>';
}
/* fiche d'un film ou d'une série : de quel abonnement il vient (rien s'il n'y en a qu'un) */
function provLabel(src) {
  var p = src && Providers.many() && Providers.by[src];
  return p ? '<span class="prov">' + srcBadge(src, 'inline') + esc(p.name) + '</span><span class="sep">|</span> ' : '';
}
function tileHTML(act, icon, title, sub) {
  return '<div class="poster tile focusable" data-act="' + act + '" data-key="tile:' + act + '"><div class="art">' +
    '<div class="tile-icon">' + icon + '</div><div><div class="tile-title">' + title + '</div><div class="tile-sub">' + sub + '</div></div>' +
    '</div><div class="cap">' + tr('Ma liste') + '</div></div>';
}
function badgesHTML(ch, info) {
  var out = [];
  var res = info && info.label ? info.label : (ch && ch.quality ? ch.quality : '');
  if (res) out.push('<span class="bdg">' + esc(res) + '</span>');
  if (info && info.codec) out.push('<span class="bdg">' + esc(codecName(info.codec)) + '</span>');
  if (info && info.audio) out.push('<span class="bdg">' + esc(info.audio) + '</span>');
  if (ch && ch.archive) out.push('<span class="bdg fill">' + tr('REPLAY') + '</span>');
  return out.join('');
}
function loadingHTML(msg) { return '<div class="spinner"></div><div>' + esc(msg || tr('Chargement…')) + '</div>'; }
function errorHTML(msg) {
  return '<div>' + esc(msg) + '</div><button class="btn focusable" data-act="retry" data-default>' + tr('Réessayer') + '</button>';
}
function remainingLabel(p) {
  if (!p) return '';
  if (p.done) return tr('Terminé');
  return p.remaining ? tr('{d} restantes', { d: dur(p.remaining) }) : '';
}
function keepFocus(root, fn) {
  var key = Focus.current && root.contains(Focus.current) ? Focus.current.getAttribute('data-key') : null;
  fn();
  if (!root.__rendered) { root.__rendered = true; if (Focus.scope === root || root.contains(Focus.scope)) Focus.first(root); return; }
  var n = key ? root.querySelector('[data-key="' + key.replace(/"/g, '') + '"]') : null;
  if (n) Focus.set(n, true); else if (!Focus.valid()) Focus.first(root);
}

/* ---------- navigation générale ---------- */
var App = {
  lastBack: 0,
  go: function (name) {
    var make = {
      home: HomeScreen, live: LiveScreen, search: SearchScreen, settings: SettingsScreen, library: LibraryScreen,
      vod: function () { return CatalogScreen('vod'); }, series: function () { return CatalogScreen('series'); },
      later: function () { return WatchlistScreen('all'); }, history: function () { return HistoryScreen('all'); },
      downloads: DownloadsScreen, recordings: RecordingsScreen
    }[name];
    if (make) Router.replaceAll(make());
  },
  resumeNow: function () {
    if (!Now.channel) return;
    var ch = Now.channel;
    API.get('/api/live?cat=all').then(function (d) {
      var i = d.channels.findIndex(function (c) { return c.id === ch.id; });
      App.playLive(d.channels, i < 0 ? 0 : i);
    }).catch(function () { App.playLive([ch], 0); });
  },
  rootBack: function () {
    var s = Router.screen();
    if (s && s.name !== 'home') { this.go('home'); return; }
    if (Date.now() - this.lastBack < 2500) { this.exit(); return; }
    this.lastBack = Date.now();
    Toast.show(tr('Appuyez encore sur Retour pour quitter Luciole'));
  },
  exit: function () {
    Player.stop();
    try { tizen.application.getCurrentApplication().exit(); } catch (e) { Toast.show(tr('Au revoir')); }
  },
  open: function (kind, id) {
    if (kind === 'movie') Router.push(MovieScreen(id));
    else if (kind === 'series') Router.push(SeriesScreen(id));
    else if (kind === 'channel') Router.push(ChannelScreen(id));
  },
  /* ctx : { cat, src, total } quand la liste vient du guide : le lecteur la complète pour zapper partout */
  playLive: function (channels, index, ctx) {
    Router.push(PlayerScreen({ mode: 'live', channels: channels, index: index, ctx: ctx || null }));
  },
  playReplay: function (channel, prog) { Router.push(PlayerScreen({ mode: 'replay', channel: channel, prog: prog })); },
  playRecording: function (id) {
    API.get('/api/recordings/library').then(function (d) {
      var r = d.recordings.filter(function (x) { return x.id === id; })[0];
      if (r) Router.push(PlayerScreen({ mode: 'rec', item: r, fromStart: true }));
    }).catch(function (e) { Toast.show(e.message); });
  },
  playMovie: function (item, fromStart) { Router.push(PlayerScreen({ mode: 'movie', item: item, fromStart: fromStart })); },
  // un bonus ou une bande-annonce du film : même lecteur, sans reprise ni historique
  playExtra: function (movie, extra) { Router.push(PlayerScreen({ mode: 'movie', item: movie, extra: extra, fromStart: true })); },
  playEpisodes: function (series, episodes, index, fromStart) {
    Router.push(PlayerScreen({ mode: 'episode', series: series, episodes: episodes, index: index, fromStart: fromStart }));
  },
  resumeSeries: function (seriesId) {
    Toast.show(tr('Chargement…'), 1200);
    API.get('/api/series/detail?id=' + seriesId).then(function (d) {
      var flat = flattenEpisodes(d);
      var idx = d.resume ? flat.findIndex(function (e) { return e.id === d.resume.episode_id; }) : 0;
      App.playEpisodes({ id: d.id, name: d.name, poster: d.poster, backdrop: d.backdrop }, flat, Math.max(0, idx));
    }).catch(function (e) { Toast.show(e.message); });
  },
  toggleWatchlist: function (it, onDone) {
    var req = it.watchlist ? API.del('/api/watchlist?kind=' + it.kind + '&id=' + it.id)
      : API.post('/api/watchlist', { kind: it.kind, id: it.id, fav: false });
    req.then(function () {
      it.watchlist = !it.watchlist; if (!it.watchlist) it.fav = false;
      Toast.show(tr(it.watchlist ? 'Ajouté à « À regarder plus tard »' : 'Retiré de « À regarder plus tard »'));
      if (onDone) onDone();
    }).catch(function (e) { Toast.show(e.message); });
  },
  toggleFav: function (it, onDone) {
    API.post('/api/watchlist', { kind: it.kind, id: it.id, fav: !it.fav }).then(function () {
      it.fav = !it.fav; it.watchlist = true;
      Toast.show(tr(it.fav ? 'Ajouté aux favoris' : 'Retiré des favoris'));
      if (onDone) onDone();
    }).catch(function (e) { Toast.show(e.message); });
  },
  toggleFavChannel: function (ch, onDone) {
    API.post('/api/favchannels', { id: ch.id, on: !ch.fav }).then(function () {
      ch.fav = !ch.fav;
      Toast.show(tr(ch.fav ? '{n} ajoutée aux favoris' : '{n} retirée des favoris', { n: ch.name }));
      if (onDone) onDone();
    }).catch(function (e) { Toast.show(e.message); });
  }
};
function flattenEpisodes(d) {
  var flat = [];
  (d.seasons || []).forEach(function (s) { s.episodes.forEach(function (e) { e.season = s.season; flat.push(e); }); });
  return flat;
}
/* Un écran avec le menu latéral : tout le reste passe dans la « scène », à droite du menu. */
/* titre d'un écran du menu (façon IPTVnator) : grand titre et petite ligne grise à côté */
function pageHead(title, sub) {
  return '<div class="pg-head"><h1>' + esc(title) + '</h1><span class="pg-sub">' + esc(sub || '') + '</span></div>';
}
function baseScreen(name, html) {
  var node = el('<section class="screen" data-screen="' + name + '">' + html + '</section>');
  var side = $('.side', node);
  if (side) {
    var stage = el('<div class="stage" data-group="main" data-remember></div>');
    Array.prototype.slice.call(node.children).forEach(function (c) { if (c !== side) stage.appendChild(c); });
    node.appendChild(stage);
    node.classList.add('has-side');
  }
  return { name: name, el: node };
}

/* =====================================================================
   PREMIER LANCEMENT / ADRESSE DU SERVEUR
   ===================================================================== */
function SetupScreen(first) {
  var s = baseScreen('setup',
    '<div class="form">' +
    brandHTML('position:static') +
    '<h1>' + tr(first ? 'Bienvenue' : 'Serveur Luciole') + '</h1>' +
    '<p>' + tr('Indiquez l’adresse du serveur Luciole sur votre réseau. Par exemple 192.168.1.20') + '</p>' +
    '<div class="field"><label for="srv">' + tr('Adresse du serveur') + '</label><input id="srv" class="input focusable" data-default autocomplete="off" spellcheck="false" placeholder="192.168.1.20"></div>' +
    '<div class="field"><label for="tok">' + tr('Mot de passe du serveur (laisser vide s’il n’y en a pas)') + '</label><input id="tok" class="input focusable" autocomplete="off" spellcheck="false"></div>' +
    '<div class="error" id="err"></div>' +
    '<div class="actions"><button class="btn focusable" data-act="save">' + tr('Se connecter') + '</button>' +
    '<button class="btn focusable" data-act="local">' + tr('Sans serveur (lecteur simple)') + '</button>' +
    (first ? '' : '<button class="btn focusable" data-act="cancel">' + tr('Annuler') + '</button>') + '</div></div>');
  var srv = $('#srv', s.el), tok = $('#tok', s.el), err = $('#err', s.el);
  srv.value = (API.base || '').replace(/^http:\/\//, '').replace(/:8765$/, '');
  tok.value = API.token || '';
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (n.tagName === 'INPUT') { n.focus(); return; }
    if (act === 'cancel') { Router.back(); return; }
    if (act === 'local') { Router.push(LocalScreen(first)); return; }
    if (act !== 'save') return;
    var base = API.normalize(srv.value), token = tok.value.trim();
    if (!base) { err.textContent = tr('Indiquez une adresse.'); return; }
    err.textContent = tr('Connexion…');
    var oldToken = API.token; API.token = token;
    API.req('GET', '/api/status', null, base).then(function (st) {
      API.base = base; Store.set('server', base); Store.set('token', token);
      if (Local.on) Local.setMode(false);              // un serveur choisi : on revient au mode serveur
      Providers.set(st.providers || []);
      if (!st.catalog_sync) Toast.show(tr('Connecté. Le serveur prépare encore le catalogue…'), 4000);
      App.go('home');
    }).catch(function (e) {
      API.token = oldToken;
      err.textContent = tr('Impossible de joindre {b} : {e}. Vérifiez l’adresse et que le serveur est démarré.', { b: base, e: e.message });
    });
  };
  return s;
}

/* =====================================================================
   AJOUTER UN ABONNEMENT DEPUIS LE TÉLÉPHONE (remix 90) : un code QR, la saisie se fait sur le téléphone
   ===================================================================== */
var ICON_QR = '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-6px">' +
  '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>' +
  '<path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/></svg>';
function PairScreen() {
  var s = baseScreen('pair',
    '<div class="pair">' +
    '<div class="pair-qr"><div class="pair-img">' + loadingHTML() + '</div></div>' +
    '<div class="pair-txt">' + brandHTML('position:static') +
    '<h1>' + tr('Ajouter un abonnement') + '</h1>' +
    '<ol><li>' + tr('Scannez ce code avec l’appareil photo de votre téléphone (même Wi-Fi que le serveur).') + '</li>' +
    '<li>' + tr('Choisissez Xtream ou M3U, puis tapez l’adresse et les identifiants de votre fournisseur.') + '</li>' +
    '<li>' + tr('Touchez « Ajouter à Luciole » : le catalogue arrive ici tout seul.') + '</li></ol>' +
    '<p class="pair-url"></p><div class="pair-state"></div>' +
    '<div class="actions"><button class="btn focusable" data-default data-act="new">' + tr('Nouveau code') + '</button>' +
    '<button class="btn focusable" data-act="back">' + tr('Fermer') + '</button></div></div></div>');
  var img = $('.pair-img', s.el), url = $('.pair-url', s.el), state = $('.pair-state', s.el), code = '', timer = null, done = false;
  function poll() {
    clearTimeout(timer);
    if (!code || Router.screen() !== s) return;
    API.get('/api/pair/status?c=' + encodeURIComponent(code)).then(function (d) {
      if (d.state === 'ouvert') state.innerHTML = '<span class="pair-on">' + tr('Téléphone connecté : saisie en cours…') + '</span>';
      if (d.state === 'ajoute') return added(d.name);
      if (d.state === 'expire') { state.textContent = tr('Code expiré.'); return; }
      timer = setTimeout(poll, 2000);
    }).catch(function () { timer = setTimeout(poll, 3000); });   // le serveur redémarre : on réessaie
  }
  function added(name) {
    if (done) return; done = true;
    state.innerHTML = '<span class="pair-ok">✓ ' + esc(tr('« {n} » ajouté. Le serveur redémarre et télécharge le catalogue…', { n: name })) + '</span>';
    img.classList.add('dim');
    // le serveur répond de nouveau : la liste des abonnements et l'accueil se mettront à jour
    (function wait(n) {
      API.get('/api/status').then(function (st) {
        Providers.set(st.providers || []);
        state.innerHTML = '<span class="pair-ok">✓ ' + esc(tr('« {n} » ajouté. Synchronisation du catalogue en cours : les chaînes arrivent dans quelques minutes.', { n: name })) + '</span>';
      }).catch(function () { if (n < 30 && Router.screen() === s) setTimeout(function () { wait(n + 1); }, 2000); });
    })(0);
  }
  function start() {
    done = false; img.classList.remove('dim'); state.textContent = tr('En attente du téléphone…');
    API.post('/api/pair/start').then(function (d) {
      code = d.code; img.innerHTML = d.svg; url.innerHTML = tr('Ou tapez sur le téléphone : {u}', { u: '<b>' + esc(d.url.replace(/&token=.*/, '')) + '</b>' });
      poll();
    }).catch(function (e) { img.innerHTML = ''; state.textContent = e.message; });
  }
  s.show = function () { if (!code) start(); else poll(); };
  s.hide = s.destroy = function () { clearTimeout(timer); };
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'new') start();
    if (act === 'back') Router.back();
  };
  return s;
}

/* =====================================================================
   ACCUEIL
   ===================================================================== */
function HomeScreen() {
  var s = baseScreen('home', headerHTML('home') +
    '<div class="home-scroll scroll-y" data-pad="0"><div class="home-in">' +
    '<div class="hero2"><div class="hero2-img"></div><div class="hero2-shade"></div>' +
    '<div class="hero2-txt"></div><div class="dots"></div></div>' +
    '<div class="home-rows"></div></div></div><div class="state"></div>');
  var data = null, hero = $('.hero2-txt', s.el), rows = $('.home-rows', s.el), state = $('.state', s.el);
  var art = $('.hero2-img', s.el), dots = $('.dots', s.el), heroList = [], heroIdx = 0, heroTimer = null, heroTouched = 0;
  var scroller = $('.home-scroll', s.el), refreshT = null;

  function load(quiet, tries) {
    tries = tries || 0;
    if (!quiet && !tries) { state.innerHTML = loadingHTML(); state.classList.remove('hidden'); }
    API.get('/api/home').then(function (d) { data = d; Saver.feed(d.hero); state.classList.add('hidden'); keepFocus(s.el, render); })
      .catch(function (e) {
        if (quiet && data) return;
        // serveur occupé un instant (synchronisation) : nouvel essai tout seul (remix 97)
        if (tries < 3) { setTimeout(function () { load(quiet, tries + 1); }, 2500 * (tries + 1)); return; }
        hero.innerHTML = ''; rows.innerHTML = '';
        state.classList.remove('hidden'); state.innerHTML = errorHTML(e.message); Focus.first(state);
      });
  }
  /* la bannière ne montre que les nouveautés des abonnements : 3 films et 3 séries */
  function buildHeroList() {
    heroList = (data.hero || []).map(function (m) {
      return { kind: m.kind, id: m.id, name: m.name, poster: m.poster, backdrop: m.backdrop || m.poster,
               posterOnly: !!m.poster_only, posterBig: m.poster_big || m.poster,
               plot: m.plot || '', added: m.added, fresh: true };
    });
  }
  /* La bannière : chaque nouveauté est une « couche » (fond, et jaquette flottante s'il n'y a pas de vrai fond).
     La nouvelle couche est posée invisible ; le texte ne change qu'une fois ses images chargées par le téléviseur,
     puis elle apparaît en fondu par-dessus l'ancienne. Ainsi le résumé et l'image changent ensemble. */
  var heroGen = 0;
  function heroBg(h) { return h ? (h.posterOnly ? h.posterBig : (h.backdrop || h.poster)) : ''; }
  function heroText(h) {
    var keep = Focus.current && hero.contains(Focus.current) ? Focus.current.getAttribute('data-key') : null;
    var meta = !h.added ? '' : tr(h.kind === 'series' ? 'Mise à jour {d}' : 'Ajouté {d}', { d: dayLabel(h.added) });
    hero.innerHTML = '<div class="h2-kick">' + tr('Nouveauté') + ' · ' + tr(h.kind === 'series' ? 'Série' : 'Film') + '</div>' +
      '<h1>' + esc(h.name) + '</h1>' +
      (meta ? '<div class="h2-meta">' + esc(meta) + '</div>' : '') +
      (h.plot ? '<p class="h2-plot">' + esc(h.plot) + '</p>' : '') +
      '<div class="actions"><button class="btn light focusable" data-default data-act="hero-play" data-key="hero-play">' +
      ICON.play + tr('Regarder') + '</button>' +
      '<button class="btn focusable" data-act="hero-open" data-key="hero-open">' + tr('Découvrir') + ICON.arrowRight + '</button></div>';
    chainRows();
    if (keep) { var n = hero.querySelector('[data-key="' + keep + '"]'); if (n) Focus.set(n, true); }
    dots.innerHTML = heroList.length > 1 ? heroList.map(function (_, i) {
      return '<i class="' + (i === heroIdx ? 'on' : '') + '"></i>';
    }).join('') : '';
  }
  function renderHero(after) {
    var h = heroList[heroIdx], my = ++heroGen;
    if (!h) {
      art.innerHTML = '';
      hero.innerHTML = '<div class="h2-kick">' + tr('Bienvenue') + '</div><h1>Luciole</h1>' +
        '<p class="h2-plot">' + tr('Le catalogue est vide pour l’instant. Vérifiez la synchronisation dans les Réglages.') + '</p>' +
        '<div class="actions"><button class="btn light focusable" data-default data-act="pair" data-key="hero-pair">' + tr('Ajouter un abonnement') + '</button>' +
        '<button class="btn focusable" data-nav="settings" data-key="hero-play">' + tr('Réglages') + '</button></div>';
      dots.innerHTML = '';
      return;
    }
    var bg = heroBg(h);
    var layer = el('<div class="hl">' +
      (bg ? '<img class="hl-bg' + (h.posterOnly ? ' blurred' : '') + '" alt="" src="' + esc(API.img(bg)) + '">' : '') +
      (h.posterOnly && h.posterBig ? '<div class="hero2-float"><img alt="" src="' + esc(API.img(h.posterBig)) + '"></div>' : '') + '</div>');
    art.appendChild(layer);
    var imgs = $$('img', layer), left = imgs.length, done = false;
    art.setAttribute('data-shown', h.kind + ':' + h.id);
    // première affichage : le texte tout de suite (les boutons doivent exister), l'image suit en fondu
    var first = !hero.querySelector('h1');
    if (first) heroText(h);
    function commit() {
      if (done) return; done = true;
      if (my !== heroGen) { if (layer.parentNode) layer.parentNode.removeChild(layer); return; }
      if (!first) heroText(h);
      layer.classList.add('on');
      // les anciennes couches disparaissent après le fondu
      setTimeout(function () {
        $$('.hl', art).forEach(function (l) { if (l !== layer && l.parentNode) l.parentNode.removeChild(l); });
      }, 600);
      if (after) after();
      preload(heroIdx + 1);
    }
    if (!left) return commit();
    imgs.forEach(function (im) {
      var fin = function () { if (--left <= 0) commit(); };
      im.onload = fin;
      im.onerror = function () {
        // le fond ne se charge pas : on recommence avec la jaquette mise en avant, plutôt qu'un fond noir
        if (im.classList.contains('hl-bg') && !h.posterOnly) {
          h.posterOnly = true; done = true;
          if (layer.parentNode) layer.parentNode.removeChild(layer);
          if (my === heroGen) renderHero(after);
          return;
        }
        fin();
      };
    });
    setTimeout(commit, 5000);                 // trop long : on passe quand même
  }
  /* la nouveauté suivante est demandée d'avance au serveur (cache du navigateur du téléviseur) */
  var warmed = {};
  function preload(i) {
    var h = heroList[(i + heroList.length) % (heroList.length || 1)], u = heroBg(h);
    if (!u || warmed[u]) return;
    warmed[u] = true;
    var im = new Image(); im.src = API.img(u);
    if (h.posterOnly && h.posterBig) { var p2 = new Image(); p2.src = API.img(h.posterBig); }
  }
  function showHero(i, after) {
    heroIdx = (i + heroList.length) % heroList.length;
    renderHero(after);
  }
  /* rotation toutes les 8 secondes ; elle s'arrête tant qu'on est sur les boutons de la bannière ou dans les rangées */
  function rotate() {
    clearTimeout(heroTimer);
    if (heroList.length < 2) return;
    heroTimer = setTimeout(function () {
      if (Date.now() - heroTouched < 8000 || Router.top() !== s) { rotate(); return; }
      showHero(heroIdx + 1);
      rotate();
    }, 15000);                                   // 15 s : le temps de lire le résumé
  }
  function chanCardHTML(ch, idx, grp) {
    var p = ch.now;
    return '<div class="chcard focusable" data-key="' + grp + ':' + ch.id + '" data-idx="' + idx + '" data-act="channel">' +
      logoHTML(ch, 'cc-logo') + '<div class="cc-txt"><div class="cc-n">' + esc(ch.name) + lockMark(ch) + '</div>' +
      '<div class="cc-s">' + esc(p ? p.title : tr('Pas de guide')) + '</div></div>' +
      (p ? '<div class="cc-bar"><i style="width:' + progPct(p) + '%"></i></div>' : '') + '</div>';
  }
  function section(title, group, inner) {
    return '<div class="section"><h2>' + title + '</h2><div class="strip" data-group="' + group + '"><div class="row">' + inner + '</div></div></div>';
  }
  function render() {
    buildHeroList();
    if (heroIdx >= heroList.length) heroIdx = 0;
    // au rafraîchissement, on ne refait la bannière que si la nouveauté affichée a changé
    var shown = art.getAttribute('data-shown'), cur = heroList[heroIdx];
    if (!cur || shown !== cur.kind + ':' + cur.id) renderHero();
    rotate();
    // ordre : direct récemment regardé, chaînes favorites, reprise, nouveaux films, nouvelles séries
    var out = '', rc = data.recent_channels || [];
    if (rc.length) out += section(tr('TV en direct récemment regardée'), 'recent', rc.map(function (c, i) { return chanCardHTML(c, i, 'rc'); }).join(''));
    if (data.channels.length) {
      out += section(tr('Chaînes favorites'), 'fav', data.channels.map(function (c, i) { return chanCardHTML(c, i, 'fc'); }).join(''));
    } else {
      out += '<div class="section"><h2>' + tr('Chaînes favorites') + '</h2>' +
        '<div class="empty-card focusable" data-nav="live">' + tr('Aucune chaîne favorite. Dans le guide, placez-vous sur une chaîne et appuyez sur la touche jaune.') + '</div></div>';
    }
    if (data.continue.length) {
      out += section(tr('Reprendre la lecture'), 'cont', data.continue.map(function (it, i) {
        var sub = it.kind === 'series' && it.resume ? tr('S{s} · É{e}', { s: it.resume.season, e: it.resume.episode }) : remainingLabel(it.progress);
        return posterHTML(it, i, sub).replace('data-act="open"', 'data-act="resume"').replace('data-key="', 'data-key="c-');
      }).join(''));
    }
    if (data.recent_movies.length) {
      out += section(tr('Nouveaux films'), 'movies', data.recent_movies.map(function (it, i) { return posterHTML(it, i); }).join(''));
    }
    if (data.recent_series.length) {
      out += section(tr('Nouvelles séries'), 'series', data.recent_series.map(function (it, i) { return posterHTML(it, i); }).join(''));
    }
    rows.innerHTML = out;
    chainRows();
  }
  /* chaque rangée est une liste horizontale ; haut et bas passent d'une rangée à l'autre */
  function chainRows() {
    var zones = $$('.section > .strip, .section > .empty-card', rows);
    $('.hero2 .actions', s.el) && $('.hero2 .actions', s.el).setAttribute('data-group', 'heroact');
    var act = $('.hero2 .actions', s.el);
    if (act) { act.setAttribute('data-list', 'h'); act.setAttribute('data-nav-up', 'stop'); act.setAttribute('data-nav-down', zones[0] ? (zones[0].getAttribute('data-group') || 'row0') : 'stop'); }
    zones.forEach(function (z, i) {
      if (z.classList.contains('strip')) z.setAttribute('data-list', 'h');
      var prev = zones[i - 1], next = zones[i + 1];
      z.setAttribute('data-nav-up', prev ? (prev.getAttribute('data-group') || 'row' + (i - 1)) : 'heroact');
      z.setAttribute('data-nav-down', next ? (next.getAttribute('data-group') || 'row' + (i + 1)) : 'stop');
      if (!z.getAttribute('data-group')) z.setAttribute('data-group', 'row' + i);
    });
  }
  function findItem(n) {
    var key = n.getAttribute('data-key') || '', idx = Number(n.getAttribute('data-idx'));
    if (key.indexOf('c-') === 0) return data.continue[idx];
    var grp = n.closest('[data-group]'), g = grp && grp.getAttribute('data-group');
    if (g === 'movies') return data.recent_movies[idx];
    if (g === 'series') return data.recent_series[idx];
    return null;
  }
  function chanList(n) {
    var g = n.closest('[data-group]');
    return g && g.getAttribute('data-group') === 'recent' ? data.recent_channels : data.channels;
  }
  function playItem(it) {
    if (!it) return;
    if (it.kind === 'movie') App.playMovie(it); else App.resumeSeries(it.id);
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act'), h = heroList[heroIdx];
    if (act === 'retry') return load();
    if (act === 'pair') return Router.push(PairScreen());
    if (act === 'hero-play') { if (h) playItem(h); return; }
    if (act === 'hero-open') { if (h) App.open(h.kind, h.id); return; }
    if (act === 'resume') return playItem(findItem(n));
    if (act === 'open') { var it = findItem(n); if (it) App.open(it.kind, it.id); return; }
    if (act === 'channel') App.playLive(chanList(n), Number(n.getAttribute('data-idx')));
  };
  s.onKey = function (k) {
    var n = Focus.current;
    if (n && $('.hero2', s.el).contains(n)) heroTouched = Date.now();
    if (k === KEY.YELLOW && n && n.getAttribute('data-act') === 'open') {
      var it = findItem(n); if (it) App.toggleWatchlist(it, function () { load(true); });
      return true;
    }
    // droite sur « Découvrir » : nouveauté suivante
    if (heroList.length > 1 && n && n.getAttribute('data-act') === 'hero-open' && k === KEY.RIGHT) {
      showHero(heroIdx + 1, function () {
        rotate();
        var f = $('[data-key="hero-open"]', s.el); if (f) Focus.set(f, true);
      });
      return true;
    }
    if (k === KEY.INFO && n && n.getAttribute('data-act') === 'channel') {
      App.open('channel', chanList(n)[Number(n.getAttribute('data-idx'))].id); return true;
    }
    return false;
  };
  /* la rangée choisie remonte en haut ; sur la bannière, on revient tout en haut */
  s.el.addEventListener('focused', function (e) {
    if (!scroller.contains(e.target)) return;
    var inRows = rows.contains(e.target);
    s.el.classList.toggle('browsing', inRows);
    var sec = inRows && e.target.closest('.section');
    if (!sec) { scroller.scrollTop = 0; return; }
    var top = (sec.getBoundingClientRect().top - scroller.getBoundingClientRect().top) / SCALE;
    scroller.scrollTop = Math.max(0, scroller.scrollTop + top - 48);
  });
  s.show = function (returning) {
    load(returning); rotate();
    clearInterval(refreshT);
    // toutes les 3 minutes : les programmes en cours et leur progression restent à l'heure
    refreshT = setInterval(function () { if (Router.top() === s && !document.hidden) load(true); }, 180000);
  };
  s.hide = function () { clearTimeout(heroTimer); clearInterval(refreshT); };
  s.destroy = function () { clearTimeout(heroTimer); clearInterval(refreshT); };
  return s;
}

/* =====================================================================
   TÉLÉVISION EN DIRECT : catégories, puis chaînes ; aperçu à droite
   ===================================================================== */
function LiveScreen() {
  var s = baseScreen('live', headerHTML('live') + '<div class="lv-frame"><div class="lv-ph"></div></div>' +
    '<div class="lv-head"><h1>' + tr('Télévision en direct') + '</h1><span class="lv-count"></span></div>' +
    '<div class="lv-left"><div class="lv-top"></div>' +
    '<div class="lv-list scroll-y" data-group="list" data-list="v" data-pad="70" data-nav-right="acts" data-nav-up="lvtop" data-nav-down="stop"></div></div>' +
    '<div class="lv-info"><div class="lv-ch"></div><div class="lv-now"></div><div class="lv-bar hidden"><i></i></div><div class="lv-desc"></div><div class="lv-next"></div>' +
    '<div class="lv-acts actions" data-group="acts" data-list="h" data-nav-left="list" data-nav-up="stop" data-nav-down="stop"></div></div>' +
    '<div class="state hidden"></div>');
  var list = $('.lv-list', s.el), top = $('.lv-top', s.el), frame = $('.lv-frame', s.el), ph = $('.lv-ph', s.el);
  var state = $('.state', s.el), acts = $('.lv-acts', s.el);
  var mode = 'cats', cats = [], cat = Store.get('liveCat', 'all'), catName = '', chans = [], total = 0, loading = false, req = 0;
  var sel = null, prevTimer = null, prevId = null, alive = true, handing = false, tick = null, numBuf = '', numTimer = null;
  var firstFocus = true, autoOpened = false;

  /* ----- aperçu : la chaîne choisie se lance dans le cadre ; OK une seconde fois passe en plein écran ----- */
  function frameRect() {
    var r = frame.getBoundingClientRect();
    return { x: Math.round(r.left / SCALE), y: Math.round(r.top / SCALE), w: Math.round(r.width / SCALE), h: Math.round(r.height / SCALE) };
  }
  function stopPreview() {
    clearTimeout(prevTimer); prevTimer = null;
    if (prevId === null) return;
    prevId = null;
    frame.classList.remove('live');
    s.el.classList.remove('previewing');
    if (handing) { handing = false; return; }   // le lecteur reprend le flux tel quel
    s.playingId = null;
    Player.stop();
    placeholder();
  }
  function schedulePreview(ch) {
    if (!Store.get('preview', true) || !ch || ch.id === prevId) return;
    clearTimeout(prevTimer);
    // remix 130 : 0,5 s au lieu de 1,4 s ; assez pour ne pas lancer chaque chaîne en faisant défiler la liste
    prevTimer = setTimeout(function () { startPreview(ch); }, 500);
  }
  function startPreview(ch) {
    clearTimeout(prevTimer);
    if (!alive || Router.top() !== s || !ch || sel !== ch) return;
    if (prevId !== null && prevId !== ch.id) { var h = handing; handing = false; stopPreview(); handing = h; }
    prevId = ch.id; s.playingId = ch.id;
    ph.innerHTML = loadingHTML(tr('Aperçu…'));
    // adresse déjà connue (chaîne vue il y a moins de 10 min) : pas d'aller-retour vers le serveur
    var known = LiveUrls.get(ch.id);
    (known ? Promise.resolve(known) : API.get('/api/play?kind=live&preview=1&id=' + ch.id)).then(function (d) {
      if (!known && !d.local) LiveUrls.put(ch.id, d);
      if (!alive || prevId !== ch.id || Router.top() !== s) return;
      frame.classList.add('live');
      s.el.classList.add('previewing');
      Player.play(d.url, {
        beat: d.beat,
        live: true, rect: frameRect(), buffer: 1,              // petit tampon : l'aperçu démarre plus vite
        onError: function () { LiveUrls.drop(ch.id); stopPreview(); Toast.show(tr('Aperçu impossible pour {n}', { n: ch.name })); },
        onEnd: function () { stopPreview(); }
      });
    }).catch(function (e) { prevId = null; s.playingId = null; placeholder(); Toast.show(e.message); });
  }
  function placeholder() {
    if (prevId !== null) return;
    var img = sel && sel.now && sel.now.image;
    ph.innerHTML = (img ? '<img src="' + esc(API.img(img)) + '" alt="" onerror="this.remove()">' : '') +
      '<span>' + tr(sel ? 'OK pour lancer l’aperçu' : 'Choisissez une chaîne pour lancer l’aperçu') + '</span>';
  }

  /* ----- catégories ----- */
  function loadCats() {
    // le bouquet choisi sur le serveur est relu à chaque ouverture du Direct (changé depuis la page web : suivi tout de suite)
    var srv = Local.on ? Promise.resolve(null) : API.get('/api/home/prefs').then(function (p) {
      Store.set('srvLiveStart', p.live_start || 'cats'); }).catch(function () {});
    Promise.all([API.get('/api/categories?kind=live'), srv]).then(function (r) { return r[0]; }).then(function (d) {
      cats = [{ id: 'fav', name: tr('Favoris'), fav: true }, { id: 'all', name: tr('Toutes les chaînes') },
        { id: 'replay', name: tr('Avec replay') }].concat(d);
      // Réglages › Catégorie à l'ouverture : on entre directement dans la liste de ses chaînes (Retour : les catégories)
      if (mode === 'cats' && !autoOpened) {
        autoOpened = true;
        var pref = Store.get('liveStart', 'server');
        if (pref === 'server') pref = Local.on ? 'cats' : Store.get('srvLiveStart', 'cats');
        var want = pref === 'last' ? cat : pref;
        var c = pref !== 'cats' && cats.filter(function (x) { return String(x.id) === String(want); })[0];
        if (c && !(c.locked && !API.unlock)) { renderCats(false); return openCat(c.id); }
      }
      if (mode === 'cats') renderCats(true);
    }).catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
    API.get('/api/guide?cat=all&limit=1&hours=1').then(function (d) {
      $('.lv-count', s.el).textContent = tr('{n} chaînes', { n: d.total });
    }).catch(function () {});
  }
  function renderCats(focusActive) {
    mode = 'cats';
    top.innerHTML = '<div class="lv-title">' + tr('Catégories') + '</div><div class="lv-hint">' + tr('Choisissez une catégorie') + '</div>';
    list.innerHTML = cats.map(function (c) {
      return '<div class="lv-cat focusable' + (c.id === cat ? ' active' : '') + '" data-cat="' + esc(c.id) + '" data-key="cat:' + esc(c.id) + '">' +
        (c.fav ? '<span class="lv-star">' + ICON.starFill + '</span>' : '') +
        '<span class="nm">' + esc(c.name) + lockMark(c) + '</span>' +
        (c.count ? '<span class="lv-n">' + c.count + '</span>' : '') + '<span class="lv-arr">' + ICON.arrowRight + '</span></div>';
    }).join('');
    list.scrollTop = 0;
    if (focusActive) {
      var a = list.querySelector('.lv-cat.active') || list.querySelector('.lv-cat');
      var inSide = Focus.current && $('.side', s.el).contains(Focus.current);
      // à l'ouverture de l'écran, le focus va sur la catégorie en cours, pas sur le menu
      if (a && (firstFocus || !Focus.valid() || !inSide)) Focus.set(a);
      firstFocus = false;
    }
    renderActs();
  }

  /* ----- chaînes d'une catégorie (par paquets de 60) ----- */
  function openCat(id) {
    var c = cats.filter(function (x) { return x.id === id; })[0];
    cat = id; Store.set('liveCat', id); catName = c ? c.name : '';
    chans = []; total = 0;
    mode = 'chans';
    top.innerHTML = '<div class="lv-back focusable" data-act="back" data-key="lvback" data-group="lvtop" data-nav-down="list" data-nav-right="stop" data-nav-up="stop">' +
      ICON.back + '<span class="nm">' + esc(catName) + '</span></div>' +
      '<div class="lv-hint">' + tr('OK : aperçu · OK encore : plein écran') + '</div>';
    list.innerHTML = ''; list.scrollTop = 0;
    loadChans(true);
  }
  function loadChans(first) {
    if (loading) return;
    loading = true;
    var my = ++req;
    if (first) { state.innerHTML = loadingHTML(); state.classList.remove('hidden'); }
    API.get('/api/guide?cat=' + encodeURIComponent(cat) + '&start=' + (Math.floor(nowSec() / 1800) * 1800) + '&hours=2' +
            '&offset=' + chans.length + '&limit=60').then(function (d) {
      if (my !== req) return;
      loading = false; state.classList.add('hidden');
      total = d.total;
      var start = chans.length;
      d.channels.forEach(function (ch) { fillNow(ch); });
      chans = chans.concat(d.channels);
      if (!chans.length) {
        list.innerHTML = '<div class="lv-empty">' + tr(cat === 'fav'
          ? 'Pas encore de favoris. Ouvrez une catégorie et appuyez sur la touche jaune.' : 'Aucune chaîne dans cette catégorie.') + '</div>';
        Focus.set($('.lv-back', s.el));
        return;
      }
      list.insertAdjacentHTML('beforeend', d.channels.map(function (ch, i) { return chanRowHTML(ch, start + i); }).join(''));
      if (first) {
        var here = Now.channel && chans.findIndex(function (c) { return c.id === Now.channel.id; });
        var n = list.querySelector('[data-idx="' + (here > 0 ? here : 0) + '"]');
        if (n) Focus.set(n);
      }
    }).catch(function (e) {
      loading = false;
      if (first) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); }
    });
  }
  function fillNow(ch) {
    var t = nowSec(), p = ch.programmes || [];
    ch.now = null; ch.next = null;
    for (var i = 0; i < p.length; i++) {
      if (p[i].start <= t && p[i].stop > t) { ch.now = p[i]; ch.next = p[i + 1] || null; break; }
      if (p[i].start > t) { ch.next = p[i]; break; }
    }
  }
  function chanRowHTML(ch, i) {
    var p = ch.now;
    return '<div class="lv-row focusable' + (prevId === ch.id ? ' playing' : '') + '" data-idx="' + i + '" data-key="ch:' + ch.id + '">' +
      '<span class="lv-num">' + esc(ch.num || '') + '</span>' + logoHTML(ch, 'lv-logo') +
      '<span class="lv-txt"><span class="lv-nm">' + esc(ch.name) + '</span>' +
      '<span class="lv-pg">' + esc(p ? p.title || tr('Programme') : tr('Pas de guide')) + '</span>' +
      (p ? '<span class="lv-pb"><i style="width:' + progPct(p) + '%"></i></span>' : '') + '</span>' +
      '<span class="lv-fav">' + (ch.fav ? ICON.starFill : '') + '</span></div>';
  }

  /* ----- informations et boutons de la chaîne choisie ----- */
  function showInfo() {
    var ch = sel, chEl = $('.lv-ch', s.el), nowEl = $('.lv-now', s.el), bar = $('.lv-bar', s.el);
    if (!ch) {
      chEl.textContent = ''; nowEl.textContent = mode === 'cats' ? tr('Choisissez une catégorie, puis une chaîne.') : '';
      bar.classList.add('hidden'); $('.lv-desc', s.el).textContent = ''; $('.lv-next', s.el).textContent = '';
      placeholder(); renderActs(); return;
    }
    chEl.innerHTML = logoHTML(ch, 'lv-ilogo') + '<span>' + esc((ch.num ? ch.num + ' · ' : '') + ch.name) + '</span>' + badgesHTML(ch, null);
    var p = ch.now;
    nowEl.innerHTML = p ? '<b>' + hhmm(p.start) + ' – ' + hhmm(p.stop) + '</b> ' + esc(p.title || tr('Programme')) +
      ' <span class="lv-rest">' + esc(tr('{d} restantes', { d: dur(p.stop - nowSec()) })) + '</span>' : esc(tr('Aucune info de programme fournie.'));
    bar.classList.toggle('hidden', !p);
    if (p) $('i', bar).style.width = progPct(p) + '%';
    $('.lv-desc', s.el).textContent = p && p.desc ? p.desc : '';
    $('.lv-next', s.el).innerHTML = ch.next ? '<b>' + tr('Ensuite') + ' ' + hhmm(ch.next.start) + '</b> ' + esc(ch.next.title || '') : '';
    placeholder();
    renderActs();
  }
  function renderActs() {
    var ch = sel;
    if (!ch) { acts.innerHTML = '<button class="btn focusable" data-act="guide" data-key="a:guide">' + ICON.guide + tr('Guide TV') + '</button>'; return; }
    var key = Focus.current && acts.contains(Focus.current) ? Focus.current.getAttribute('data-key') : null;
    acts.innerHTML =
      '<button class="btn light focusable" data-act="full" data-key="a:full">' + ICON.play + tr('Plein écran') + '</button>' +
      '<button class="btn focusable" data-act="guide" data-key="a:guide">' + ICON.guide + tr('Guide TV') + '</button>' +
      '<button class="btn focusable' + (ch.fav ? ' on' : '') + '" data-act="fav" data-key="a:fav">' + (ch.fav ? ICON.starFill : ICON.star) +
      tr(ch.fav ? 'Favori' : 'Ajouter aux favoris') + '</button>' +
      (ch.archive ? '<button class="btn focusable" data-act="replay" data-key="a:replay">' + ICON.restart + tr('Replay') + '</button>' : '') +
      '<button class="btn square focusable" data-act="info" data-key="a:info" aria-label="' + tr('La chaîne') + '">' + ICON.info + '</button>';
    if (key) { var n = acts.querySelector('[data-key="' + key + '"]'); if (n) Focus.set(n, true); }
  }
  function toggleFav(ch) {
    App.toggleFavChannel(ch, function () {
      var row = list.querySelector('[data-key="ch:' + ch.id + '"] .lv-fav');
      if (row) row.innerHTML = ch.fav ? ICON.starFill : '';
      if (sel === ch) renderActs();
      if (cat === 'fav' && !ch.fav) openCat('fav');
    });
  }
  function playFull(ch) {
    var i = chans.indexOf(ch);
    if (i < 0) return;
    if (prevId === ch.id) handing = true;
    App.playLive(chans, i, { cat: cat, src: 0, total: total });
  }
  function openGuide() {
    stopPreview();
    Router.push(GuideScreen({ cat: mode === 'chans' ? cat : (cat || 'all'), name: catName, chan: sel ? sel.id : null }));
  }

  s.el.addEventListener('focused', function (e) {
    var n = e.target;
    if (n.classList.contains('lv-row')) {
      var ch = chans[Number(n.getAttribute('data-idx'))];
      if (ch && ch !== sel) {
        sel = ch;
        if (prevId !== null && prevId !== ch.id) stopPreview();
        showInfo();
        schedulePreview(ch);
      }
      if (Number(n.getAttribute('data-idx')) > chans.length - 10 && chans.length < total) loadChans(false);
    }
  });
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') { state.classList.add('hidden'); return mode === 'cats' ? loadCats() : openCat(cat); }
    if (n.hasAttribute('data-cat')) return openCat(n.getAttribute('data-cat'));
    if (act === 'back') { stopPreview(); sel = null; showInfo(); return renderCats(true); }
    if (n.classList.contains('lv-row')) {
      var ch = chans[Number(n.getAttribute('data-idx'))];
      if (!ch) return;
      if (prevId === ch.id || !Store.get('preview', true)) return playFull(ch);
      sel = ch; return startPreview(ch);
    }
    if (act === 'guide') return openGuide();
    if (!sel) return;
    if (act === 'full') return playFull(sel);
    if (act === 'fav') return toggleFav(sel);
    if (act === 'replay') return Router.push(ReplayScreen(sel));
    if (act === 'info') return App.open('channel', sel.id);
  };
  s.onKey = function (k) {
    var n = Focus.current;
    var onRow = n && n.classList.contains('lv-row'), ch = onRow ? chans[Number(n.getAttribute('data-idx'))] : null;
    // dans une catégorie : Gauche et Retour reviennent à la liste des catégories
    if (mode === 'chans' && (k === KEY.BACK || (k === KEY.LEFT && n && list.contains(n)))) {
      stopPreview(); sel = null; showInfo(); renderCats(true); return true;
    }
    if (onRow && ch) {
      if (k === KEY.YELLOW) { toggleFav(ch); return true; }
      if (k === KEY.GREEN) { if (ch.archive) Router.push(ReplayScreen(ch)); else Toast.show(tr('Pas de replay sur {n}', { n: ch.name })); return true; }
      if (k === KEY.BLUE) { editChannel(ch, function () { openCat(cat); }); return true; }
      if (k === KEY.INFO) { App.open('channel', ch.id); return true; }
    }
    if (k === KEY.GUIDE) { openGuide(); return true; }
    if (mode === 'chans' && k >= 48 && k <= 57) {
      numBuf += String(k - 48); Toast.show(tr('Chaîne {n}', { n: numBuf }), 1500);
      clearTimeout(numTimer);
      numTimer = setTimeout(function () {
        var i = chans.findIndex(function (c) { return String(c.num) === numBuf; });
        numBuf = '';
        var r = i >= 0 && list.querySelector('[data-idx="' + i + '"]');
        if (r) Focus.set(r); else Toast.show(tr('Chaîne introuvable dans cette liste'));
      }, 1300);
      return true;
    }
    if (k === KEY.BLUE && n && n.hasAttribute('data-cat')) {
      var c0 = cats.filter(function (x) { return x.id === n.getAttribute('data-cat'); })[0];
      if (!c0 || !c0.orig_name) { Toast.show(tr('Cette liste ne peut pas être renommée')); return true; }
      renameCategory('live', c0, function () { loadCats(); });
      return true;
    }
    return false;
  };
  s.show = function (returning) {
    alive = true;
    if (!returning) { loadCats(); renderCats(false); showInfo(); }
    else showInfo();
    tick = setInterval(function () {
      chans.forEach(fillNow);
      $$('.lv-row', list).forEach(function (r) {
        var c = chans[Number(r.getAttribute('data-idx'))], pb = c && c.now && $('.lv-pb i', r);
        if (pb) pb.style.width = progPct(c.now) + '%';
      });
      if (sel) { var b = $('.lv-bar i', s.el); if (b && sel.now) b.style.width = progPct(sel.now) + '%'; }
    }, 30000);
  };
  s.hide = function () { clearInterval(tick); stopPreview(); };
  s.destroy = function () { alive = false; clearInterval(tick); stopPreview(); };
  return s;
}

/* =====================================================================
   GUIDE TV EN GRILLE, plein écran (ouvert depuis la télévision en direct)
   ===================================================================== */
var G = { X: 230, W: 1560, HOURS: 2 };   /* zone des programmes, dans .gg-rows */

function GuideScreen(o) {
  o = o || {};
  var s = baseScreen('guide',
    '<div class="gg-head"><div class="gg-kick">' + tr('Télévision en direct') + '</div><h1>' + tr('Guide TV') +
    (o.name ? ' <small>' + esc(o.name) + '</small>' : '') + '</h1></div>' +
    '<div class="gg-tools" data-group="tools" data-list="h" data-nav-down="grid" data-nav-up="stop">' +
    '<button class="btn focusable" data-act="now" data-key="t:now">' + tr('Maintenant') + '</button>' +
    '<button class="btn focusable" data-act="dayb" data-key="t:dayb">' + tr('−1 jour') + '</button>' +
    '<button class="btn focusable" data-act="back2" data-key="t:back2">' + ICON.back + tr('Plus tôt') + '</button>' +
    '<span class="gg-when"></span>' +
    '<button class="btn focusable" data-act="fwd2" data-key="t:fwd2">' + tr('Plus tard') + ICON.arrowRight + '</button>' +
    '<button class="btn focusable" data-act="dayf" data-key="t:dayf">' + tr('+1 jour') + '</button>' +
    '<button class="btn focusable" data-act="close" data-key="t:close">' + tr('Fermer le guide') + ' ✕</button></div>' +
    '<div class="gg-time"></div><div class="gg-nowline hidden"></div>' +
    '<div class="gg-rows scroll-y" data-group="grid" data-pad="90" data-nav-up="tools" data-nav-down="pacts"></div>' +
    '<div class="gg-detail"><div class="gg-dt"><div class="gg-dc"></div><h2></h2><div class="gg-dm"></div><p class="gg-dd"></p></div>' +
    '<div class="gg-acts" data-group="pacts" data-list="v" data-nav-up="grid" data-nav-left="grid"></div></div>' +
    '<div class="state hidden"></div>' +
    '<div class="hints"><span class="hint"><span class="key">OK</span>' + tr('Regarder') + '</span>' +
    '<span class="hint"><span class="key yellow">' + tr('Jaune') + '</span>' + tr('Favori') + '</span>' +
    '<span class="hint"><span class="key green">' + tr('Vert') + '</span>' + tr('Replay') + '</span>' +
    '<span class="hint"><span class="key">Info</span>' + tr('La chaîne') + '</span></div>');
  var rowsBox = $('.gg-rows', s.el), timeBox = $('.gg-time', s.el), nowLine = $('.gg-nowline', s.el), state = $('.state', s.el);
  var cat = o.cat || 'all', chans = [], total = 0, loading = false, req = 0;
  var winStart = roundWin(nowSec()), rowEls = [], curRow = 0, curProg = 0, tick = null, wantChan = o.chan || null;

  function roundWin(t) { return Math.floor(t / 1800) * 1800; }
  function pps() { return G.W / (G.HOURS * 3600); }
  function whenLabel() {
    $('.gg-when', s.el).textContent = dayName(winStart) + ' · ' + hhmm(winStart) + '–' + hhmm(winStart + G.HOURS * 3600);
  }
  function load(reset) {
    if (reset) { chans = []; curRow = 0; curProg = 0; }
    if (loading) return;
    loading = true;
    var my = ++req;
    if (reset) { rowsBox.innerHTML = ''; state.innerHTML = loadingHTML(); state.classList.remove('hidden'); }
    API.get('/api/guide?cat=' + encodeURIComponent(cat) + '&start=' + winStart + '&hours=' + G.HOURS +
            '&offset=' + chans.length + '&limit=50').then(function (d) {
      if (my !== req) return;
      loading = false; state.classList.add('hidden');
      total = d.total;
      chans = chans.concat(d.channels);
      if (!chans.length) { state.innerHTML = tr('Aucune chaîne dans cette catégorie.'); state.classList.remove('hidden'); return; }
      if (reset) {
        renderGrid();
        var i = wantChan ? chans.findIndex(function (c) { return c.id === wantChan; }) : 0;
        wantChan = null;
        focusCell(Math.max(0, i), nowIndex(Math.max(0, i)));
      } else keepFocus(s.el, renderGrid);
    }).catch(function (e) {
      loading = false;
      if (reset) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); }
    });
  }
  function reloadWindow() {
    /* la fenêtre d'heures a bougé : on redemande les programmes pour les mêmes chaînes */
    var my = ++req, count = Math.max(chans.length, 1);
    whenLabel();
    API.get('/api/guide?cat=' + encodeURIComponent(cat) + '&start=' + winStart + '&hours=' + G.HOURS +
            '&offset=0&limit=' + count).then(function (d) {
      if (my !== req) return;
      chans = d.channels; renderGrid();
      var keepTools = Focus.current && $('.gg-tools', s.el).contains(Focus.current);
      focusCell(curRow, nowIndex(curRow), keepTools);
    }).catch(function () {});
  }
  function renderTime() {
    var html = '', t = winStart, p = pps();
    var nowX = (nowSec() - winStart) * p;
    for (var i = 0; i <= G.HOURS * 2; i++) {
      var x = (t - winStart) * p;
      if (x <= G.W - 40 && Math.abs(x - nowX) > 70) html += '<span style="left:' + Math.round(G.X + x) + 'px">' + hhmm(t) + '</span>';
      t += 1800;
    }
    if (nowX >= 0 && nowX <= G.W) {
      html += '<span class="now" style="left:' + Math.round(G.X + nowX) + 'px;transform:translateX(-50%)">' + clockNow() + '</span>';
      nowLine.classList.remove('hidden');
      nowLine.style.left = Math.round(64 + G.X + nowX) + 'px';
    } else nowLine.classList.add('hidden');
    timeBox.innerHTML = html;
    whenLabel();
  }
  function rowHTML(ch, ri) {
    var p = pps(), winEnd = winStart + G.HOURS * 3600, blocks = '', progs = ch.programmes || [], t = nowSec();
    var any = false;
    progs.forEach(function (pr, pi) {
      var a = Math.max(pr.start, winStart), b = Math.min(pr.stop, winEnd);
      if (b <= a) return;
      any = true;
      var left = G.X + (a - winStart) * p, w = Math.max(28, (b - a) * p - 6);
      var past = pr.stop <= t, on = pr.start <= t && pr.stop > t;
      blocks += '<div class="g-prog focusable' + (past ? ' past' : '') + (on ? ' onair' : '') + '" style="left:' + Math.round(left) +
        'px;width:' + Math.round(w) + 'px" data-row="' + ri + '" data-pi="' + pi + '" data-key="g:' + ch.id + ':' + pi + '">' +
        '<span class="gp-h">' + hhmm(pr.start) + '</span><span class="gp-t">' + esc(pr.title || tr('Programme')) + '</span>' +
        (past && ch.archive ? '<span class="rp">' + tr('REPLAY') + '</span>' : '') + '</div>';
    });
    if (!any) {
      blocks = '<div class="g-prog none focusable" style="left:' + G.X + 'px;width:' + (G.W - 6) + 'px" ' +
        'data-row="' + ri + '" data-pi="-1" data-key="g:' + ch.id + ':-1">' + tr('Aucun programme pour ce créneau') + '</div>';
    }
    return '<div class="g-row" data-row="' + ri + '">' +
      '<div class="gg-ch">' + logoHTML(ch) + '<span class="n"><span class="nm">' + esc(ch.name) + '</span>' +
      '<small>' + esc(ch.num || '') + (ch.fav ? ' <span class="st">★</span>' : '') + '</small></span></div>' + blocks + '</div>';
  }
  function renderGrid() {
    renderTime();
    rowsBox.innerHTML = chans.map(rowHTML).join('');
    rowEls = $$('.g-row', rowsBox);
  }
  function nowIndex(ri) {
    var progs = (chans[ri] && chans[ri].programmes) || [];
    var t = Math.max(nowSec(), winStart);
    for (var i = 0; i < progs.length; i++) if (progs[i].stop > t) return i;
    return progs.length ? progs.length - 1 : -1;
  }
  function cellNode(ri, pi) {
    var row = rowEls[ri];
    if (!row) return null;
    return row.querySelector('[data-pi="' + pi + '"]') || row.querySelector('.g-prog');
  }
  function focusCell(ri, pi, silent) {
    var n = cellNode(ri, pi);
    if (!n) return;
    curRow = ri; curProg = Number(n.getAttribute('data-pi'));
    if (!silent) Focus.set(n); else showInfo();
  }
  function current() {
    var ch = chans[curRow];
    if (!ch) return {};
    return { ch: ch, pr: (ch.programmes || [])[curProg] };
  }
  function showInfo() {
    var c = current();
    if (!c.ch) return;
    var pr = c.pr, t = nowSec();
    $('.gg-dc', s.el).textContent = (c.ch.num ? c.ch.num + ' · ' : '') + c.ch.name;
    $('.gg-detail h2', s.el).textContent = pr ? (pr.title || tr('Programme')) : tr('TV en direct');
    var m = [];
    if (pr) {
      m.push(dayName(pr.start) + ' · ' + hhmm(pr.start) + ' – ' + hhmm(pr.stop));
      m.push(pr.start <= t && pr.stop > t ? tr('{d} restantes', { d: dur(pr.stop - t) }) : dur(pr.stop - pr.start));
      if (pr.categ) m.push(pr.categ);
    }
    $('.gg-dm', s.el).innerHTML = m.map(esc).join(' <span class="sep">|</span> ');
    $('.gg-dd', s.el).textContent = pr && pr.desc ? pr.desc : tr('Seuls les programmes fournis par le guide sont affichés. « Regarder en direct » ouvre l’émission en cours.');
    var past = pr && pr.stop <= t, future = pr && pr.start > t;
    $('.gg-acts', s.el).innerHTML =
      '<button class="btn light focusable" data-act="watch" data-key="p:watch">' + ICON.play +
      tr(past && c.ch.archive ? 'Regarder en replay' : 'Regarder en direct') + '</button>' +
      (future || (past && !c.ch.archive) ? '' : '') +
      '<button class="btn focusable" data-act="refresh" data-key="p:refresh">' + ICON.restart + tr('Actualiser le guide') + '</button>';
  }
  s.el.addEventListener('focused', function (e) {
    var n = e.target;
    if (n.classList.contains('g-prog')) {
      curRow = Number(n.getAttribute('data-row'));
      curProg = Number(n.getAttribute('data-pi'));
      showInfo();
      if (curRow > chans.length - 8 && chans.length < total) load(false);
    }
  });
  function shift(sec) {
    winStart += sec;
    var min = roundWin(nowSec()) - 7 * 86400, max = roundWin(nowSec()) + 7 * 86400;
    winStart = Math.max(min, Math.min(max, winStart));
    reloadWindow();
  }
  function moveProg(dir) {
    var ch = chans[curRow];
    if (!ch) return true;
    var next = curProg + dir, progs = ch.programmes || [];
    var n = next >= 0 && next < progs.length ? cellNode(curRow, next) : null;
    if (n && Number(n.getAttribute('data-pi')) === next) { focusCell(curRow, next); return true; }
    shift(dir * 1800);
    return true;
  }
  function moveRow(dir) {
    var ri = curRow + dir;
    if (ri < 0) { var t0 = $('.gg-tools [data-act="now"]', s.el); if (t0) Focus.set(t0); return true; }
    if (ri >= chans.length) {
      if (chans.length < total) load(false);
      else { var a = $('.gg-acts .btn', s.el); if (a) Focus.set(a); }
      return true;
    }
    var c = current(), t = c.pr ? Math.max(c.pr.start, winStart) : Math.max(nowSec(), winStart);
    var progs = chans[ri].programmes || [], pi = -1;
    for (var i = 0; i < progs.length; i++) if (progs[i].stop > t) { pi = i; break; }
    focusCell(ri, pi);
    return true;
  }
  function watch() {
    var c = current();
    if (!c.ch) return;
    var t = nowSec();
    if (c.pr && c.pr.stop <= t && c.ch.archive) return App.playReplay(c.ch, c.pr);
    if (c.pr && c.pr.start > t) { progDetailGuide(c.ch, c.pr); return; }
    App.playLive(chans, curRow, { cat: cat, src: 0, total: total });
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load(true);
    if (act === 'close') return Router.back();
    if (act === 'now') { winStart = roundWin(nowSec()); return reloadWindow(); }
    if (act === 'dayb') return shift(-86400);
    if (act === 'dayf') return shift(86400);
    if (act === 'back2') return shift(-G.HOURS * 1800);
    if (act === 'fwd2') return shift(G.HOURS * 1800);
    if (act === 'refresh') { Toast.show(tr('Guide actualisé')); return reloadWindow(); }
    if (act === 'watch' || n.classList.contains('g-prog')) {
      var c = current(), t = nowSec();
      if (n.classList.contains('g-prog') && c.pr && c.pr.stop <= t && !c.ch.archive) {
        Toast.show(tr('Programme terminé, et pas de replay sur cette chaîne')); return;
      }
      return watch();
    }
  };
  s.onKey = function (k) {
    var n = Focus.current, inGrid = n && n.classList.contains('g-prog');
    if (inGrid) {
      if (k === KEY.RIGHT) return moveProg(1);
      if (k === KEY.LEFT) return moveProg(-1);
      if (k === KEY.DOWN || k === KEY.CH_DOWN) return moveRow(1);
      if (k === KEY.UP || k === KEY.CH_UP) return moveRow(-1);
      var ch = chans[curRow];
      if (k === KEY.YELLOW && ch) { App.toggleFavChannel(ch, function () { keepFocus(s.el, renderGrid); }); return true; }
      if (k === KEY.GREEN && ch) {
        if (ch.archive) Router.push(ReplayScreen(ch)); else Toast.show(tr('Pas de replay sur {n}', { n: ch.name }));
        return true;
      }
      if (k === KEY.INFO && ch) { App.open('channel', ch.id); return true; }
    }
    if (k === KEY.GUIDE) { Router.back(); return true; }
    if (n && $('.gg-acts', s.el).contains(n) && k === KEY.UP && !n.previousElementSibling) { focusCell(curRow, curProg); return true; }
    return false;
  };
  /* fiche d'un programme à venir */
  function progDetailGuide(ch, p) {
    var ov = { el: el('<div class="panel pd float">' +
      (p.image ? '<div class="pd-art"><img src="' + esc(API.img(p.image)) + '" alt="" onerror="this.parentNode.remove()" ' +
        'onload="if(this.naturalHeight>this.naturalWidth)this.className=\'tall\'"></div>' : '') +
      '<div class="pd-day">' + esc(dayLabel(p.start)) + ' · ' + esc(ch.name) + '</div>' +
      '<h2>' + esc(p.title || tr('Programme')) + '</h2>' +
      '<div class="pd-meta">' + [hhmm(p.start) + ' – ' + hhmm(p.stop), dur(p.stop - p.start), p.categ || '']
        .filter(Boolean).map(esc).join(' <span style="opacity:.45">|</span> ') + '</div>' +
      '<div class="scroll-y pd-plot" data-pad="40">' +
      (p.desc ? esc(p.desc) : '<span style="color:var(--muted)">' + tr('Pas de résumé pour ce programme.') + '</span>') +
      '</div>' + recActionsHTML(ch, p, true) + '</div>') };
    ov.onEnter = function (n) {
      if (n && n.getAttribute('data-act') === 'pd-rec') { Router.closeOverlay(); return recordProgram(ch, p, null, n.getAttribute('data-mode')); }
      Router.closeOverlay();
    };
    Router.overlay(ov);
    plotKeys(ov);
    if ($('.pd-actions', ov.el)) Focus.set($('.pd-actions .focusable', ov.el)); else Focus.first(ov.el);
    enrichProg(ov, p);
  }
  s.show = function (returning) {
    if (!returning) { whenLabel(); load(true); } else { renderTime(); showInfo(); }
    tick = setInterval(renderTime, 30000);
  };
  s.hide = function () { clearInterval(tick); };
  s.destroy = function () { clearInterval(tick); };
  return s;
}

/* =====================================================================
   PAGE D'UNE CHAÎNE
   ===================================================================== */
function ChannelScreen(id) {
  var s = baseScreen('channel', '<div class="ch-bg"></div>' + headerHTML('live') +
    '<div class="crumb">' + ICON.back + tr('Chaîne') + '</div>' +
    '<div class="ch-head"></div><div class="ch-cols"></div><div class="ch-others"></div><div class="state"></div>');
  var d = null, head = $('.ch-head', s.el), cols = $('.ch-cols', s.el), others = $('.ch-others', s.el);
  var state = $('.state', s.el), bg = $('.ch-bg', s.el);
  function load() {
    state.innerHTML = loadingHTML(); state.classList.remove('hidden');
    API.get('/api/channel?id=' + id).then(function (r) { d = r; state.classList.add('hidden'); keepFocus(s.el, render); })
      .catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function thumb(prog, label) {
    if (!prog) return '<div class="ch-thumb" style="background:' + tint(d.id) + '"><span class="ini">' + esc(initials(d.name)) + '</span></div>';
    return '<div class="ch-thumb" style="background:' + tint(d.id) + '">' +
      (prog.image ? '<img src="' + esc(API.img(prog.image)) + '" alt="" onerror="this.remove()">' : '') +
      '<span class="ini">' + esc(initials(d.name)) + '</span>' +
      (label ? '<span class="bdg live lv">' + tr('EN DIRECT') + '</span>' : '') +
      '<span class="hh">' + hhmm(prog.start) + ' – ' + hhmm(prog.stop) + '</span>' +
      (label ? '<div class="bar"><i style="width:' + progPct(prog) + '%"></i></div>' : '') + '</div>';
  }
  function render() {
    bg.style.backgroundImage = d.now && d.now.image ? 'url("' + API.img(d.now.image) + '")' : '';
    head.innerHTML = logoHTML(d, 'logo-round logo-big') +
      '<div style="flex:1;min-width:0"><div class="ch-title">' +
      '<span class="ch-star">' + (d.fav ? ICON.starFill : ICON.star) + '</span>' +
      '<h1>' + esc(d.num ? d.num + ' ' + d.name : d.name) + '</h1>' + srcBadge(d.src, 'big') +
      '<div class="badges">' + badgesHTML(d, null) +
      (d.archive_days ? '<span class="bdg fill">' + tr(d.archive_days > 1 ? 'REPLAY {n} JOURS' : 'REPLAY {n} JOUR', { n: d.archive_days }) + '</span>' : '') +
      '</div></div>' +
      '<p class="plot" style="margin-top:14px;max-width:1200px">' +
      esc([d.provider || '', d.cat_name, d.guide_name ? tr('Guide : {n}', { n: d.guide_name }) : ''].filter(Boolean).join(' · ') ||
          tr('Chaîne de votre abonnement.')) + '</p></div>';
    cols.innerHTML =
      '<div class="ch-col"><div class="lbl">' + tr('En cours') + '</div>' + thumb(d.now, true) +
      '<div class="ch-pt">' + esc(d.now ? d.now.title : d.name) + '</div>' +
      '<div class="ch-pd">' + esc(d.now && d.now.desc ? d.now.desc : '') + '</div></div>' +
      '<div class="ch-mid" data-group="act">' +
      '<button class="btn focusable" data-default data-act="watch" data-key="watch">' + ICON.play + tr('Regarder la chaîne') + '</button>' +
      (d.archive ? '<button class="btn focusable" data-act="replay" data-key="replay">' + ICON.history24 + tr('Replay de la chaîne') + '</button>' : '') +
      '<button class="btn focusable" data-act="fav" data-key="fav">' + (d.fav ? ICON.starFill : ICON.star) +
      tr(d.fav ? 'Retirer des favoris' : 'Ajouter aux favoris') + '</button></div>' +
      '<div class="ch-col"><div class="lbl">' + tr('Programme suivant') + '</div>' + thumb(d.next, false) +
      '<div class="ch-pt">' + esc(d.next ? d.next.title : '—') + '</div>' +
      '<div class="ch-pd">' + esc(d.next && d.next.desc ? d.next.desc : '') + '</div></div>';
    others.innerHTML = d.others.length
      ? '<div class="lbl">' + tr('Peut aussi vous intéresser') + '</div><div class="scroll-x" data-group="others" data-padx="96"><div class="row">' +
        d.others.map(function (c, i) {
          return '<div class="orb focusable' + (c.logo ? ' has-img' : '') + '" data-act="other" data-idx="' + i + '" data-key="o:' + c.id + '">' +
            (c.logo ? '<img src="' + esc(API.img(c.logo)) + '" alt="" onerror="this.parentNode.classList.remove(\'has-img\');this.remove()">' : '') +
            '<span class="ini">' + esc(initials(c.name)) + '</span></div>';
        }).join('') + '</div></div>'
      : '';
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load();
    if (act === 'watch') {
      return API.get('/api/live?cat=all').then(function (r) {
        var i = r.channels.findIndex(function (c) { return c.id === d.id; });
        App.playLive(i < 0 ? [d] : r.channels, i < 0 ? 0 : i);
      }).catch(function () { App.playLive([d], 0); });
    }
    if (act === 'replay') return Router.push(ReplayScreen(d));
    if (act === 'fav') return App.toggleFavChannel(d, function () { keepFocus(s.el, render); });
    if (act === 'other') return Router.push(ChannelScreen(d.others[Number(n.getAttribute('data-idx'))].id));
  };
  s.onKey = function (k) {
    if (k === KEY.YELLOW && d) { App.toggleFavChannel(d, function () { keepFocus(s.el, render); }); return true; }
    if (k === KEY.GREEN && d && d.archive) { Router.push(ReplayScreen(d)); return true; }
    return false;
  };
  s.show = function () { load(); };
  return s;
}

/* =====================================================================
   LECTEUR PLEIN ÉCRAN
   ===================================================================== */
/* médiathèque : limite de définition choisie dans les réglages (0 = la meilleure lisible) */
function maxQuality() { return Number(Store.get('maxQuality', 0)) || 0; }
function qualityLabel(h) { return h === 1080 ? tr('1080p au plus') : h === 720 ? tr('720p au plus') : tr('La meilleure lisible'); }

function PlayerScreen(o) {
  var live = o.mode === 'live', replay = o.mode === 'replay', base = 0;
  o.keepJobs = o.keep && !o.keep.kept ? [o.keep.job] : [];
  var recChans = {}, recTimer = null, recToast = false;          // chaînes qui s'enregistrent en direct : {id: enregistrement}
  var s = baseScreen('player',
    '<div class="player-ui' + (live ? ' compact' : '') + '"><div class="scrim"></div>' +
    '<div class="p-panel">' +
    '<div class="p-head">' +
    '<img class="p-poster hidden" id="p-poster" alt="">' +
    '<div class="p-meta">' +
    '<div class="p-top" id="p-top"></div>' +
    '<h1 class="p-title" id="p-title"></h1>' +
    '<div class="p-sub" id="p-sub"></div>' +
    '</div>' + (live ? '<div class="p-chlogo" id="p-chlogo"></div>' : '') + '</div>' +
    '<div class="p-seek' + (live ? '' : ' vod focusable') + '" id="p-seek"' + (live ? '' : ' data-key="seek"') + '>' +
    '<i id="p-fill" style="width:0"></i>' + (live ? '' : '<b id="p-knob" style="left:0"></b>') + '</div>' +
    (live ? '<div class="p-rest" id="p-rest"></div>'
          : '<div class="p-times"><span id="p-pos">0:00</span><span id="p-dur"></span></div>') +
    '<div class="p-ctl" data-group="ctl" data-list="h">' +
    (live
      ? '<div class="btn focusable" data-default data-act="home">' + ICON.home + tr('Accueil') + '</div>' +
        '<div class="btn focusable" data-act="guide">' + ICON.guide + tr('Guide') + '</div>' +
        '<div class="btn focusable" data-act="mosaic">' + ICON.mosaic + tr('Mosaïque') + '</div>' +
        '<div class="btn focusable hidden" data-act="startover">' + ICON.restart + tr('Depuis le début') + '</div>' +
        '<div class="btn focusable hidden" data-act="replay">' + ICON.history24 + tr('Replay') + '</div>' +
        '<div class="btn focusable recbtn" data-act="rec">' + ICON.rec + trRec() + '</div>'
      : '<div class="round focusable" data-act="rw" aria-label="' + tr('Reculer') + '">' + ICON.rw + '</div>' +
        '<div class="round big focusable" data-default data-act="toggle" aria-label="' + tr('Pause') + '">' + ICON.pause + '</div>' +
        '<div class="round focusable" data-act="ff" aria-label="' + tr('Avancer') + '">' + ICON.ff + '</div>' +
        (o.mode === 'episode' ? '<div class="btn focusable" data-act="nextep">' + ICON.next + tr('Épisode suivant') + '</div>' : '')) +
    '<div class="grow"></div>' +
    (live ? '' : '<span class="p-hint">' + ICON.chevDown + tr('Résumé') + '</span>') +
    (live ? '<div class="round focusable" data-act="info" aria-label="' + tr('La chaîne') + '">' + ICON.info + '</div>' +
            '<div class="round focusable" data-act="fav" aria-label="' + tr('Favori') + '">' + ICON.star + '</div>' : '') +
    '<div class="round focusable" data-act="tracks" aria-label="' + tr('Audio et sous-titres') + '">' + ICON.subs + '</div>' +
    '</div>' +
    (live ? '<div class="p-pop" id="p-pop"></div>' : '<div class="p-more" id="p-more"></div>') +
    '</div>' +
    '</div><div class="p-status hidden"></div><div class="zap hidden"></div>');
  s.el.classList.add('see-through');
  var ui = $('.player-ui', s.el), status = $('.p-status', s.el), zapBox = $('.zap', s.el);
  var idx = o.index || 0, hideTimer = null, zapTimer = null, numBuf = '', numTimer = null, lastZap = 0;

  /* titre et infos trop longs : ils défilent lentement (pause, défilement, pause, retour) au lieu d'être coupés */
  function marquee(el) {
    if (!el || !alive) return;
    var inner = el.firstChild && el.firstChild.className === 'mq' && el.childNodes.length === 1 ? el.firstChild : null;
    // même texte, même place (le bandeau compact a un titre plus petit) : on laisse tourner
    var key = el.textContent + '|' + el.clientWidth + '|' + (inner ? inner.offsetWidth : -1);
    if (el._mqKey === key) return;
    clearTimeout(el._mq);
    if (!inner) {
      inner = document.createElement('span'); inner.className = 'mq';
      while (el.firstChild) inner.appendChild(el.firstChild);
      el.appendChild(inner);
    }
    inner.style.transition = 'none'; inner.style.transform = 'translateX(0)';
    inner.style.opacity = '1';
    var over = inner.offsetWidth - el.clientWidth;
    el._mqKey = el.textContent + '|' + el.clientWidth + '|' + inner.offsetWidth;
    el._mqOn = over > 4;
    el.classList.toggle('mq-on', el._mqOn);
    if (!el._mqOn) return;
    var dist = over + 30, dur = Math.max(4, dist / 70);           // environ 70 pixels par seconde
    (function loop() {
      el._mq = setTimeout(function () {
        if (!alive) return;
        inner.style.transition = 'transform ' + dur + 's linear';
        inner.style.transform = 'translateX(-' + dist + 'px)';
        el._mq = setTimeout(function () {
          inner.style.transition = 'opacity .4s'; inner.style.opacity = '0';
          el._mq = setTimeout(function () {
            inner.style.transition = 'none'; inner.style.transform = 'translateX(0)';
            void inner.offsetWidth; inner.style.transition = 'opacity .4s'; inner.style.opacity = '1';
            loop();
          }, 450);
        }, dur * 1000 + 2500);
      }, 3000);
    })();
  }
  function marqueeAll() { marquee($('#p-title', s.el)); marquee($('#p-sub', s.el)); }
  var mqWatch = null;
  try {
    mqWatch = new MutationObserver(function () { setTimeout(marqueeAll, 0); });
    ['#p-title', '#p-sub'].forEach(function (q) {
      var n = $(q, s.el); if (n) mqWatch.observe(n, { childList: true, characterData: true, subtree: true });
    });
  } catch (e) { mqWatch = null; }
  var cur = null, lastSaved = 0, seekTarget = null, seekTimer = null, endTimer = null, nextUp = null;
  var alive = true, epgTimer = null, infoTimer = null, vInfo = null;
  var RETRY_DELAYS = [2, 3, 5, 8, 12, 20], retries = 0, retryTimer = null, healthyTimer = null, quickRetried = false;
  // film en plusieurs versions : celles qui n'ont pas démarré, la version en cours, et s'il en reste
  var tried = [], curVer = null, verLeft = 0, verLabel = '', readyOnce = false;
  var lastTick = Date.now(), lastPos = -1, watchdog = null, resumeAt = null, userPaused = false;
  // sources de secours (remix 39) : la source en cours, celles déjà quittées pour cette chaîne, le chargement trop long
  var srcInfo = null, srcSkip = [], srcFor = null, bufTimer = null, rewinds = [];
  function hasBackup() { return live && srcInfo && srcInfo.left > 0; }

  function showUI(persist, full) {
    if (live) ui.classList.toggle('compact', !full);
    marqueeAll();
    ui.classList.remove('faded'); document.body.classList.add('overlay-up');
    clearTimeout(hideTimer);
    if (!persist) hideTimer = setTimeout(hideUI, full ? 12000 : 5000);
  }
  /* passe de la barre discrète au bandeau complet */
  function expandUI() {
    if (!live || !ui.classList.contains('compact')) return false;
    showUI(false, true);
    var first = $('.p-ctl .focusable:not(.hidden)', s.el);
    if (first) Focus.set(first);
    return true;
  }
  function collapseUI() {
    if (!live || ui.classList.contains('compact')) return false;
    showUI(false, false);
    if (Focus.current && ui.contains(Focus.current)) Focus.current.classList.remove('focused'), Focus.current = null;
    return true;
  }
  function uiHidden() { return ui.classList.contains('faded'); }
  /* Bas : un volet sous les commandes, avec le résumé de ce qu'on regarde */
  var moreOpen = false, moreFor = null;
  function moreHTML(d) {
    var bits = [], head = '';
    if (d.year) bits.push(d.year);
    if (d.genre) bits.push(d.genre);
    if (d.duration) bits.push(dur(d.duration));
    if (d.director) bits.push(tr('Réalisation : {n}', { n: d.director }));
    if (d.head) head = '<div class="pm-head">' + esc(d.head) + '</div>';
    return head + (bits.length ? '<div class="pm-meta">' + esc(bits.join('  ·  ')) + '</div>' : '') +
      '<p class="pm-plot">' + (d.plot ? esc(d.plot) : '<span class="pm-none">' + tr('Pas de résumé disponible.') + '</span>') + '</p>' +
      (d.cast ? '<div class="pm-cast">' + esc(tr('Avec {n}', { n: d.cast })) + '</div>' : '');
  }
  function fillMore() {
    var box = $('#p-more', s.el), key, data;
    if (!box) return;
    if (replay) {
      key = 'r' + o.prog.start;
      data = { genre: o.prog.categ, plot: o.prog.desc };
    } else if (o.extra) {
      key = 'x' + o.extra.id;
      data = { genre: tr(EXTRA_KIND[o.extra.kind] || 'Bonus') + ' · ' + o.item.name, plot: o.item.plot };
    } else if (o.mode === 'movie') {
      key = 'm' + o.item.id;
      var m = o.item.detail || o.item;
      data = { year: m.year, genre: m.genre, duration: m.duration, director: m.director, cast: m.cast, plot: m.plot };
      if (!o.item.detail) {
        API.get('/api/movie?id=' + o.item.id).then(function (d) {
          o.item.detail = d; if (alive && moreFor === key) { moreFor = null; fillMore(); }
        }).catch(function () { o.item.detail = o.item; });
      }
    } else {
      var e = o.episodes[idx];
      key = 'e' + e.id;
      data = { duration: e.duration, plot: e.plot || (o.series.plot || '') };
      if (!e.plot && o.series.plot === undefined) {
        API.get('/api/series/detail?id=' + o.series.id).then(function (d) {
          o.series.plot = d.plot || ''; if (alive && moreFor === key) { moreFor = null; fillMore(); }
        }).catch(function () { o.series.plot = ''; });
      }
    }
    if (moreFor === key) return;
    moreFor = key;
    box.innerHTML = moreHTML(data);
  }
  function openMore() {
    if (live || moreOpen) return;
    fillMore();
    moreOpen = true; ui.classList.add('more');
    showUI(true);
  }
  function closeMore() {
    if (!moreOpen) return false;
    moreOpen = false; ui.classList.remove('more');
    showUI(userPaused);
    return true;
  }
  function hideUI() {
    if (!Player.isPlaying() || Router.overlays.length || nextUp || moreOpen) return;
    ui.classList.add('faded'); document.body.classList.remove('overlay-up');
    if (live) {
      ui.classList.add('compact');
      if (Focus.current && ui.contains(Focus.current)) Focus.current.classList.remove('focused'), Focus.current = null;
    }
  }
  function setStatus(html) {
    if (!html) { status.classList.add('hidden'); status.innerHTML = ''; return; }
    status.innerHTML = html; status.classList.remove('hidden');
  }
  function setToggleIcon() {
    var b = $('[data-act="toggle"]', s.el);
    if (b) b.innerHTML = Player.isPlaying() ? ICON.pause : ICON.play32;
  }
  function refreshBadges() {
    var ch = live ? o.channels[idx] : (replay ? o.channel : null);
    var top = $('#p-top', s.el);
    if (!top) return;
    if (live) {
      // le logo dit déjà le nom : on garde le numéro, et le nom seulement quand il n'y a pas de logo
      // le numéro en premier à gauche, le logo en grand à droite au-dessus de la barre ;
      // le nom seulement quand la chaîne n'a pas de logo (ou qu'il ne se charge pas)
      var lg = $('#p-chlogo', s.el);
      if (lg) {
        // en image de fond « contain » : le logo entre toujours entier dans son cadre, jamais rogné
        // version « au plus près » du logo (sans le carré transparent des listes) : il touche le bas du cadre
        // remix : le logo carré des listes, dans un carré sombre, à la même échelle que les autres logos
        var big = ch.logo ? ch.logo.replace(/([?&])w=\d+/, '$1w=320') : '';
        lg.style.backgroundImage = big ? 'url("' + API.img(big).replace(/"/g, '%22') + '")' : 'none';
        if (big) {
          var probe = new Image();
          probe.onerror = function () { lg.style.backgroundImage = 'none'; var n = $('#p-chname', s.el); if (n) n.hidden = false; };
          probe.src = API.img(big);
        }
      }
      top.innerHTML =
        (ch.num ? '<span class="p-num">' + esc(String(ch.num)) + '</span>' : '') +
        '<span id="p-chname" style="font-size:25px;font-weight:600"' + (ch.logo ? ' hidden' : '') + '>' + esc(ch.name) + '</span>' +
        '<span class="bdg live">' + tr('EN DIRECT') + '</span>' +
        (recChans[ch.id] ? '<span class="bdg recdot">' + tr('REC') + '</span><span class="rec-hint"><span class="key red"></span>' + tr('arrêter') + '</span>' : '') +
        (srcInfo && srcInfo.backup && srcFor === ch.id ? '<span class="bdg backup">' + tr('Secours') +
          (srcInfo.provider || srcInfo.quality ? ' · ' + esc([srcInfo.provider, srcInfo.quality].filter(Boolean).join(' ')) : '') + '</span>' : '') +
        srcBadge(ch.src) + badgesHTML(ch, vInfo);
      // le bouton de la barre suit l'état : Enregistrer, ou Arrêter l'enregistrement avec le point rouge
      var rb = $('[data-act="rec"]', s.el);
      if (rb) {
        var on = !!recChans[ch.id];
        rb.classList.toggle('on', on);
        rb.innerHTML = on ? '<span class="recdot-i"></span>' + tr('Arrêter l’enregistrement') : ICON.rec + trRec();
      }
    } else if (replay) {
      top.innerHTML = logoHTML(o.channel, 'p-logo') +
        '<span class="bdg fill">' + tr('REPLAY') + '</span>' +
        '<span style="font-size:25px;font-weight:600">' + esc(o.channel.name) + '</span>' +
        '<span style="font-size:21px;color:var(--soft)">' + esc(dayLabel(o.prog.start)) + '</span>' +
        badgesHTML(null, vInfo);
    } else {
      top.innerHTML = '<span class="bdg">' + tr(o.extra ? 'BONUS' : o.mode === 'movie' ? 'FILM' : 'SÉRIE') + '</span>' + badgesHTML(null, vInfo);
    }
  }

  /* le guide passe les chaînes avec leurs « programmes » mais sans « now » :
     on le reconstruit, sinon pas d'image ni de progression dans le bandeau */
  function ensureNow(ch, then) {
    if (!ch || ch._loading) return;
    var t = nowSec();
    if (ch.now && ch.now.stop > t) { if (then) then(); return; }
    if (ch.programmes && ch.programmes.length) {
      var p = ch.programmes.filter(function (x) { return x.stop > t; });
      if (p.length) { ch.now = p[0]; ch.next = p[1] || null; if (then) then(); return; }
    }
    ch._loading = true;
    API.get('/api/epg?id=' + ch.id + '&hours=4').then(function (d) {
      ch._loading = false;
      var p = (d.programmes || []).filter(function (x) { return x.stop > nowSec(); });
      ch.now = p[0] || null; ch.next = p[1] || null;
      if (alive && then) then();
    }).catch(function () { ch._loading = false; });
  }

  /* ----- informations affichées ----- */
  function liveInfo() {
    var ch = o.channels[idx];
    refreshBadges();
    $('#p-title', s.el).textContent = ch.now ? ch.now.title : ch.name;
    var m = [];
    if (ch.now) m.push(hhmm(ch.now.start) + ' – ' + hhmm(ch.now.stop));
    if (ch.now && ch.now.categ) m.push(ch.now.categ);
    if (ch.next) m.push(tr('Ensuite {h} · {t}', { h: hhmm(ch.next.start), t: ch.next.title }));
    $('#p-sub', s.el).innerHTML = m.map(esc).join(' <span style="opacity:.45">|</span> ');
    $('#p-fill', s.el).style.width = progPct(ch.now) + '%';
    var rest = $('#p-rest', s.el);
    if (rest) rest.textContent = ch.now ? tr('{d} restantes', { d: dur(Math.max(0, ch.now.stop - nowSec())) }) : '';
    var so = $('[data-act="startover"]', s.el), rp = $('[data-act="replay"]', s.el);
    if (so) so.classList.toggle('hidden', !(ch.archive && ch.now));
    if (rp) rp.classList.toggle('hidden', !ch.archive);
    var fav = $('[data-act="fav"]', s.el);
    if (fav) { fav.innerHTML = ch.fav ? ICON.starFill : ICON.star; fav.classList.toggle('on', !!ch.fav); }
    Now.set(ch, ch.now);
  }
  function refreshEpg() {
    var ch = o.channels[idx];
    if (!ch || !ch.now || ch.now.stop > nowSec()) { if (live) liveInfo(); return; }
    API.get('/api/epg?id=' + ch.id + '&hours=4').then(function (d) {
      var p = d.programmes.filter(function (x) { return x.stop > nowSec(); });
      ch.now = p[0] || null; ch.next = p[1] || null; if (alive) liveInfo();
    }).catch(function () {});
  }
  /* l'affiche à gauche du titre, dans le bandeau. On essaie les images dans l'ordre
     et on n'affiche que celle dont la forme convient (affiche en hauteur, ou image
     d'épisode en largeur) : une image mal proportionnée serait rognée n'importe comment.
     Si aucune ne convient, rien n'est affiché. */
  function setPoster(src, wide) {
    var list = Array.isArray(src) ? src : [{ src: src, wide: !!wide }];
    var im = $('#p-poster', s.el);
    if (!im) return;
    var token = (im._tok || 0) + 1; im._tok = token;
    im.classList.add('hidden'); im.removeAttribute('src');
    (function tryAt(i) {
      while (i < list.length && !list[i].src) i++;
      if (i >= list.length) return;
      var c = list[i];
      im.onerror = function () { if (im._tok === token) tryAt(i + 1); };
      im.onload = function () {
        if (im._tok !== token) return;
        var w = im.naturalWidth, h = im.naturalHeight, ok = w && h && (c.wide ? w / h > 1.2 : h / w > 1.2);
        if (!ok) return tryAt(i + 1);
        im.classList.toggle('wide', !!c.wide);
        im.classList.remove('hidden');
      };
      im.src = API.img(c.src);
    })(0);
  }
  function vodInfo() {
    refreshBadges();
    if (replay) {
      setPoster(o.prog.image, true);
      $('#p-title', s.el).textContent = o.prog.title || o.channel.name;
      $('#p-sub', s.el).textContent = hhmm(o.prog.start) + ' – ' + hhmm(o.prog.stop) +
        (o.prog.categ ? ' | ' + o.prog.categ : '');
    } else if (o.mode === 'rec') {
      setPoster(o.item.image || o.item.logo, !!o.item.image);
      $('#p-title', s.el).textContent = o.item.title;
      $('#p-sub', s.el).textContent = o.item.chan_name + ' · ' + dayLabel(o.item.start) + ' ' + hhmm(o.item.start) + ' – ' + hhmm(o.item.stop) +
        (o.item.state === 'encours' ? '   |   ' + tr('Enregistrement en cours') : '');
    } else if (o.mode === 'movie') {
      setPoster(o.item.poster);
      $('#p-title', s.el).textContent = o.extra ? tr(o.extra.title) : o.item.name;
      $('#p-sub', s.el).textContent = o.extra ? o.item.name : '';
    } else {
      var e = o.episodes[idx], nxt = o.episodes[idx + 1];
      setPoster([{ src: e.image, wide: true }, { src: o.series.poster }]);
      $('#p-title', s.el).textContent = e.title || tr('Épisode {n}', { n: e.episode });
      $('#p-sub', s.el).textContent = tr('{s} · Saison {n} · Épisode {e}', { s: o.series.name, n: e.season, e: e.episode }) +
        (nxt ? '   |   ' + tr('Ensuite S{s} · É{e}', { s: nxt.season, e: nxt.episode }) : '');
      var nb = $('[data-act="nextep"]', s.el); if (nb) nb.classList.toggle('hidden', !nxt);
    }
  }
  function updateTime(pos) {
    if (live) return;
    if (replay) pos = base + pos;
    var d = replay ? cur.duration : (Player.duration() || (cur && cur.duration) || 0);
    var p = seekTarget !== null ? seekTarget : pos;
    var pct = d ? Math.min(100, p / d * 100) : 0;
    $('#p-fill', s.el).style.width = pct + '%';
    var kn = $('#p-knob', s.el); if (kn) kn.style.left = pct + '%';
    $('#p-pos', s.el).textContent = clock(p);
    $('#p-dur', s.el).textContent = d ? '-' + clock(Math.max(0, d - p)) : '';
    if (cur && Date.now() - lastSaved > 15000 && pos > 10) save();
  }
  function save(done) {
    if (live || replay || !cur || o.extra) return;
    var d = Player.duration() || cur.duration || 0, pos = done ? d : Player.position();
    if (!d || pos < 5) return;
    lastSaved = Date.now();
    var body = { kind: o.mode === 'rec' ? 'rec' : o.mode === 'movie' ? 'movie' : 'episode', id: cur.id, position: pos, duration: d };
    if (o.mode === 'episode') body.series_id = o.series.id;
    API.post('/api/progress', body).catch(function () {});
  }

  /* ----- lecture ----- */
  function start() {
    clearTimeout(retryTimer); clearTimeout(endTimer);
    lastTick = Date.now(); lastPos = -1; userPaused = false; vInfo = null;
    nextUp = null; $$('.next-up', s.el).forEach(function (n) { n.remove(); });
    setStatus(loadingHTML()); showUI(true, live ? !ui.classList.contains('compact') : undefined);
    var q, myIdx = idx;
    if (live) {
      cur = o.channels[idx];
      ensureNow(cur, function () { if (alive) { liveInfo(); popular(); } });
      if (srcFor !== cur.id) { srcFor = cur.id; srcSkip = []; srcInfo = null; }
      rewinds = [];     // nouvelle chaîne : on repart de la meilleure source
      liveInfo(); pushRecent(cur); popular();
      q = '/api/play?kind=live&id=' + cur.id + (srcSkip.length ? '&skip=' + srcSkip.join(',') : '');
    }
    else if (replay) {
      cur = { id: o.channel.id, duration: o.prog.stop - o.prog.start };
      base = resumeAt !== null ? Math.max(0, Math.floor(resumeAt / 60) * 60) : 0; resumeAt = null;
      vodInfo(); q = '/api/play?kind=replay&id=' + o.channel.id + '&start=' + (o.prog.start + base) + '&stop=' + o.prog.stop;
    } else if (o.mode === 'rec') {
      cur = { id: o.item.id, duration: o.item.end - o.item.begin }; vodInfo();
    } else if (o.extra) {
      cur = o.item; vodInfo(); q = '/api/play?kind=extra&id=' + o.extra.id;
    } else if (o.mode === 'movie') {
      cur = o.item; vodInfo();
      q = '/api/play?kind=movie&id=' + cur.id + '&maxh=' + maxQuality() + (tried.length ? '&skip=' + tried.join(',') : '');
    }
    else { cur = o.episodes[idx]; vodInfo(); q = '/api/play?kind=episode&id=' + cur.id + '&ext=' + encodeURIComponent(cur.ext || 'mp4') +
      (o.series ? '&series=' + o.series.id : ''); }
    remoteSet();
    if (live && Player.url && Player.state !== 'idle' && s.prevPlayingId === cur.id) {
      s.prevPlayingId = null;
      API.get(q).catch(function () {});        // la chaîne passe dans « Chaînes récentes » ; le flux continue tel quel
      Player.setRect({ x: 0, y: 0, w: 1920, h: 1080 }); Player.setDisplay(displayPref());
      Player.cb = callbacks(); setStatus(''); setToggleIcon(); showUI(); grabInfo();
      return;
    }
    readyOnce = false;
    // zapping : l'adresse de la chaîne voisine est souvent déjà connue (préparée pendant la lecture précédente) ;
    // on lance alors le flux tout de suite, et la demande au serveur ne sert plus qu'à « Chaînes récentes »
    var known = live && !retries && !srcSkip.length && !recChans[cur.id] && LiveUrls.get(cur.id);
    var ask = q ? (known ? Promise.resolve(known) : null) : null;
    if (o.mode === 'rec') {               // enregistrement : le fichier du serveur (celui qui s'écrit, si en cours)
      ask = Promise.resolve({ url: o.item.url + (o.item.state === 'encours' ? '?from=start' : ''), local: true,
        start: resumeAt === null && !o.fromStart && !o.item.seen ? o.item.pos || 0 : 0 });
    } else if (o.keep && cur && cur.id === o.keep.ref) {   // Regarder et garder : lu depuis le serveur pendant qu'il se télécharge
      ask = Promise.resolve({ url: o.keep.url, local: true, start: o.fromStart ? 0 : o.keep.start || 0 });
    }
    if (!ask) ask = API.get(q);
    if (known) API.get(q).then(function (d) {
      // la chaîne s'enregistre en ce moment : on la regarde depuis l'enregistrement (pas de seconde connexion)
      if (d.recording && alive && myIdx === idx && Player.url !== API.media(d.url)) {
        LiveUrls.drop(cur.id);
        Player.play(API.media(d.url), Object.assign(callbacks(), { live: true, rect: { x: 0, y: 0, w: 1920, h: 1080 },
          display: displayPref(), buffer: Store.get('liveBuffer', 2) }));
        Toast.show(tr('Lecture depuis l’enregistrement en cours'));
      }
    }).catch(function () {});
    ask.then(function (d) {
      if (!alive || myIdx !== idx) return;
      if (live && !d.local && !srcSkip.length) LiveUrls.put(cur.id, d);
      if (live) { srcInfo = d.source || null; liveInfo(); }
      if (live && d.recording) {
        if (!recChans[cur.id] || recToast) Toast.show(tr(recToast ? 'Enregistrement en cours : vous regardez depuis l’enregistrement' : 'Lecture depuis l’enregistrement en cours'));
        recChans[cur.id] = d.recording; refreshBadges();
      } else if (live && recToast) {
        Toast.show(tr('Enregistrement en cours ; vous regardez en direct sur une autre source'), 4000);
      }
      recToast = false;
      curVer = d.version || null; verLeft = d.left || 0; verLabel = d.version_label || '';
      if (d.local && d.playable === false) setStatus('<div class="warn">' + esc(d.note || tr('Format non lu par le téléviseur')) + '</div>');
      Player.play(d.local ? API.media(d.url) : d.url, Object.assign(callbacks(), {
        beat: d.beat,
        live: live, rect: { x: 0, y: 0, w: 1920, h: 1080 }, display: displayPref(),
        buffer: live ? Store.get('liveBuffer', 2) : 5,
        start: resumeAt !== null && !replay ? resumeAt : (o.fromStart ? 0 : (d.start || 0))
      }));
      o.fromStart = false; resumeAt = null;
    }).catch(function (e) { failed(e.message, e.status === 409); });
  }
  function grabInfo() {
    clearTimeout(infoTimer);
    infoTimer = setTimeout(function () {
      if (!alive) return;
      vInfo = Player.videoInfo();
      refreshBadges();
    }, 1500);
  }
  /* langue audio et sous-titres : celle retenue pour la série, sinon le réglage du type de contenu */
  /* format de l'image : retenu chaîne par chaîne en direct, une fois pour toutes en films et séries */
  function displayKey() { return live ? 'ar.c.' + (cur && cur.id) : 'ar.vod'; }
  function displayPref() { return Store.get(displayKey(), null) || (live ? Store.get('ar.live', 'box') : 'box'); }
  function langKind() { return live || replay ? 'live' : (o.mode === 'episode' ? 'series' : 'movie'); }
  function langPref() {
    if (o.mode === 'episode' && o.series && !o.extra) {
      var mem = Store.get('trk.s.' + o.series.id, null);
      if (mem) return mem;
    }
    return trackPref(langKind());
  }
  function callbacks() {
    return {
      onReady: function () {
        if (!alive) return;
        if (!readyOnce) setTimeout(function () { if (alive) Player.applyLang(langPref()); }, 400);
        readyOnce = true;
        if (live) prefetchNeighbours();
        setStatus(''); setToggleIcon(); showUI(); grabInfo(); clearTimeout(bufTimer);
        lastTick = Date.now(); Remote.report();
        clearTimeout(healthyTimer); healthyTimer = setTimeout(function () { retries = 0; quickRetried = false; }, 60000);
      },
      onBuffering: function (b) {
        if (!alive) return;
        setStatus(b ? loadingHTML() : '');
        // une source de secours existe : un chargement qui tourne plus de 8 s fait basculer
        clearTimeout(bufTimer);
        if (b && hasBackup()) bufTimer = setTimeout(function () { if (alive && hasBackup()) failed(tr('chargement trop long')); }, 8000);
      },
      onTime: function (pos) {
        if (!alive) return;
        // l'image qui relit la même chose : la position du direct revient en arrière (deux fois en une minute)
        if (live && hasBackup() && lastPos > 0 && pos < lastPos - 2) {
          rewinds = rewinds.filter(function (t) { return Date.now() - t < 60000; }).concat(Date.now());
          if (rewinds.length >= 2) { rewinds = []; return failed(tr('l’image se répète')); }
        }
        if (pos !== lastPos) { lastPos = pos; lastTick = Date.now(); }
        updateTime(pos);
      },
      onEnd: function () { if (alive) ended(); },
      onError: function (msg) { if (alive) failed(msg); }
    };
  }
  function failed(msg, final) {
    if (Router.screen() !== s) return;     // remix 135 : caché, il ne relance rien (le lecteur du dessus a la main)
    var pos = Player.position();
    Player.stop();
    clearTimeout(healthyTimer); clearTimeout(bufTimer);
    // abonnement pris par un enregistrement (remix 99) : réessayer ne sert à rien, on le dit tout de suite
    if (final) retries = RETRY_DELAYS.length;
    // en direct avec une source de secours : on y passe tout de suite (la coupure est notée pour les prochains démarrages)
    if (!final && hasBackup()) {
      API.post('/api/live/fail', { id: srcInfo.id, main: cur.id, why: msg || '' }).catch(function () {});
      srcSkip.push(srcInfo.id); LiveUrls.drop(cur.id);
      Toast.show(tr('{c} : coupure, passage sur une autre source', { c: cur.name }), 4000);
      retries = 0; quickRetried = true;
      setStatus(loadingHTML(tr('Passage sur une autre source…')));
      retryTimer = setTimeout(function () { if (alive) start(); }, 300);
      return;
    }
    // une version qui ne démarre pas : on passe à la suivante (la meilleure lisible parmi les autres)
    if (o.mode === 'movie' && curVer && verLeft > 0 && !readyOnce) {
      tried.push(curVer);
      Toast.show(tr('La version {v} ne démarre pas : essai d’une autre version', { v: verLabel || '?' }), 4000);
      start();
      return;
    }
    // en direct, une coupure isolée se relance tout de suite (écran noir le plus court possible)
    if (live && retries === 0 && !quickRetried) {
      quickRetried = true;
      setStatus(loadingHTML());
      retryTimer = setTimeout(function () { if (alive) start(); }, 300);
      return;
    }
    if (retries < RETRY_DELAYS.length) {
      var wait = RETRY_DELAYS[retries++];
      if (!live && pos > 5) resumeAt = replay ? base + pos : pos;
      setStatus(loadingHTML(tr('Reconnexion dans {w} s (essai {n} sur {m})', { w: wait, n: retries, m: RETRY_DELAYS.length }) +
        (!live && resumeAt ? tr(' · la lecture reprendra au même endroit') : '')));
      retryTimer = setTimeout(function () { if (alive) start(); }, wait * 1000);
      return;
    }
    setStatus('<div>' + tr(live ? 'Lecture impossible sur cette chaîne.' : 'Lecture impossible.') + '<br>' +
      '<span style="font-size:20px;color:var(--muted)">' + esc(msg || '') + '</span></div>' +
      '<div class="actions" data-group="err"><button class="btn focusable" data-act="retry" data-default>' + tr('Réessayer') + '</button>' +
      (live ? '<button class="btn focusable" data-act="next">' + tr('Chaîne suivante') + '</button>' : '') + '</div>');
    showUI(true); Focus.first(status);
  }
  /* enregistrer la chaîne qu'on regarde : la TV lâche sa connexion, le serveur enregistre, puis la TV regarde
     depuis l'enregistrement (une seule connexion chez le fournisseur) */
  function loadRecLive() {
    return API.get('/api/recordings/live').then(function (d) {
      var was = JSON.stringify(recChans);
      recChans = d.chans || {};
      if (live && alive && JSON.stringify(recChans) !== was) refreshBadges();
    }).catch(function () {});
  }
  function recHere(p) {
    var ch = o.channels[idx], t = nowSec();
    p = p || ch.now || { start: t, stop: t + 3600, title: ch.name };
    Player.stop();
    setStatus(loadingHTML(tr('Démarrage de l’enregistrement…')));
    // la source qu'on lit (secours compris) : l'enregistrement prend la même, celle qui marche (remix 101)
    API.post('/api/recordings/add', { chan: ch.id, start: p.start, stop: p.stop, title: p.title, mode: 'direct', now: 1,
      source: srcInfo && srcInfo.id ? srcInfo.id : 0 }).then(function (d) {
      if (d.live) recChans[ch.id] = d.live;
      LiveUrls.drop(ch.id);
      // remix 109 : le message dit ce que la TV lit vraiment (l'enregistrement, ou le direct sur une autre source)
      if (!d.live) Toast.show(tr('Programmé : enregistré en direct sur le serveur'));
      else recToast = true;
      if (alive) { retries = 0; start(); }
    }).catch(function (e) { Toast.show(e.message, 6000); if (alive) start(); });
  }
  function stopRecHere() {
    var ch = o.channels[idx], rid = recChans[ch.id];
    confirmDialog(tr('Arrêter l’enregistrement ?'), tr('Ce qui est déjà enregistré est gardé (Enregistrés).'), tr('Arrêter'), function () {
      API.post('/api/recordings/action', { id: rid, action: 'cancel' }).then(function () {
        delete recChans[ch.id]; LiveUrls.drop(ch.id);
        Player.stop(); setStatus(loadingHTML()); refreshBadges();
        Toast.show(tr('Enregistrement arrêté'));
        retryTimer = setTimeout(function () { if (alive) { retries = 0; start(); } }, 1200);
      }).catch(function (e) { Toast.show(e.message); });
    });
  }

  /* épisode suivant ; en « Regarder et garder », le suivant l'est aussi (une seule question à la fin) */
  function advance() {
    var nxt = o.episodes[idx + 1];
    if (!nxt) return;
    if (!o.keep) { idx++; return start(); }
    setStatus(loadingHTML(tr('Préparation…')));
    API.post('/api/keep', { kind: 'episode', id: nxt.id, series: o.series.id, ext: nxt.ext }).then(function (k) {
      o.keep = { job: k.job, url: k.url, start: k.start, ref: nxt.id, title: k.title, kept: k.kept };
      if (!k.kept && o.keepJobs.indexOf(k.job) < 0) o.keepJobs.push(k.job);
      idx++; if (alive) start();
    }).catch(function () { o.keep = null; idx++; if (alive) start(); });
  }
  function ended() {
    save(true);
    if (o.mode === 'episode' && o.episodes[idx + 1]) {
      /* écran « épisode suivant » en plein écran : le fond de la série, la vignette de l'épisode avec un compte à
         rebours en anneau, son titre et son résumé ; la barre du lecteur s'efface */
      var nxt = o.episodes[idx + 1], left = 10, ser = o.series || {};
      var art = nxt.thumb || ser.backdrop || ser.poster || '', bg = ser.backdrop || nxt.thumb || '';
      clearTimeout(hideTimer);
      ui.classList.add('faded'); document.body.classList.remove('overlay-up');
      if (Focus.current && ui.contains(Focus.current)) { Focus.current.classList.remove('focused'); Focus.current = null; }
      var R = 46, C = Math.round(2 * Math.PI * R);
      var meta = [tr('S{s} · É{e}', { s: nxt.season, e: nxt.episode }), nxt.duration ? dur(nxt.duration) : ''].filter(Boolean).join('  ·  ');
      nextUp = el('<div class="next-up nu-full">' +
        (bg ? '<div class="nu-bg" style="background-image:url(\'' + esc(API.img(bg)) + '\')"></div>' : '') +
        '<div class="nu-shade"></div>' +
        '<div class="nu-box">' +
          '<div class="nu-art">' + (art ? '<img alt="" src="' + esc(API.img(art)) + '" onerror="this.remove()">' : '') +
            '<div class="nu-ring"><svg viewBox="0 0 100 100"><circle class="nu-track" cx="50" cy="50" r="' + R + '"/>' +
            '<circle class="nu-prog" cx="50" cy="50" r="' + R + '" style="stroke-dasharray:' + C + ';stroke-dashoffset:0"/></svg>' +
            '<span id="nu-s">' + left + '</span></div></div>' +
          '<div class="nu-txt"><div class="kicker">' + tr('Épisode suivant') + '</div>' +
            (ser.name ? '<div class="nu-series">' + esc(ser.name) + '</div>' : '') +
            '<h1>' + esc(nxt.title || tr('Épisode {n}', { n: nxt.episode })) + '</h1>' +
            '<div class="nu-meta">' + esc(meta) + '</div>' +
            (nxt.plot ? '<p class="nu-plot">' + esc(nxt.plot) + '</p>' : '') +
            '<div class="actions"><button class="btn focusable" data-act="nextep" data-default>' + ICON.play + tr('Regarder maintenant') + '</button>' +
            '<button class="btn focusable" data-act="quit">' + tr('Revenir à la série') + '</button></div></div>' +
        '</div></div>');
      s.el.appendChild(nextUp); Focus.first(nextUp);
      var ring = $('.nu-prog', nextUp);
      // l'anneau se vide en 10 s (une transition par seconde, sans animation continue : léger pour la TV)
      setTimeout(function () { if (ring) ring.style.strokeDashoffset = String(Math.round(C / 10)); }, 30);
      var t = function () {
        left--; var n = $('#nu-s', s.el); if (n) n.textContent = left;
        if (ring) ring.style.strokeDashoffset = String(Math.round(C * (10 - left + 1) / 10));
        if (left <= 0) advance(); else endTimer = setTimeout(t, 1000);
      };
      endTimer = setTimeout(t, 1000);
    } else if (!live) Router.back();
    else failed(tr('le direct s’est arrêté'));
  }

  /* ----- chaînes populaires, zapping ----- */
  /* mémoire des chaînes regardées, gardée sur le téléviseur */
  function pushRecent(ch) {
    if (!ch) return;
    var l = Store.get('recentCh', []).filter(function (x) { return x && x.id !== ch.id; });
    l.unshift({ id: ch.id, num: ch.num, name: ch.name, logo: ch.logo, src: ch.src });
    Store.set('recentCh', l.slice(0, 12));
  }
  function popular() {
    var box = $('#p-pop', s.el);
    if (!box || !live) return;
    var here = o.channels[idx].id;
    var recent = Store.get('recentCh', []).filter(function (c) { return c && c.id !== here; });
    var fromList = o.channels.filter(function (c) { return c.id !== here; });
    var list = recent.length ? recent.slice(0, 10) : fromList.slice(0, 10);
    var label = tr(recent.length ? 'Dernières chaînes' : 'Chaînes');
    box.innerHTML = list.length ? '<div class="lbl">' + label + '</div>' +
      '<div class="strip" data-group="pop" data-list="h" data-nav-up="ctl" data-nav-down="stop"><div class="row">' +
      list.map(function (c) {
        var full = o.channels.filter(function (x) { return x.id === c.id; })[0] || c;
        return '<div class="focusable" data-act="pick" data-cid="' + c.id + '" data-key="p:' + c.id + '">' +
          artHTML(full, full.now) + '</div>';
      }).join('') + '</div></div>' : '';
    // le programme en cours manque parfois : on le demande une seule fois par chaîne
    list.forEach(function (c) {
      var full = o.channels.filter(function (x) { return x.id === c.id; })[0];
      if (!full || full.now || full._asked) return;
      full._asked = true;
      ensureNow(full, function () { if (alive) popular(); });
    });
  }
  /* bascule vers une chaîne choisie dans la rangée du bas, même si elle n'est pas dans la liste courante */
  function pickChannel(cid) {
    var i = o.channels.findIndex(function (x) { return x.id === cid; });
    if (i < 0) {
      var st = Store.get('recentCh', []).filter(function (x) { return x && x.id === cid; })[0];
      if (!st) return;
      o.channels = o.channels.concat([{ id: st.id, num: st.num, name: st.name, logo: st.logo, src: st.src }]);
      i = o.channels.length - 1;
    }
    zap(0, i);
  }
  function prefetchNeighbours() {
    var n = o.channels.length; if (n < 2) return;
    [1, -1].forEach(function (d) {
      var c = o.channels[(idx + d + n) % n];
      if (c && !LiveUrls.get(c.id)) API.get('/api/play?kind=live&preview=1&id=' + c.id).then(function (r) { if (!r.local) LiveUrls.put(c.id, r); }).catch(function () {});
    });
  }
  function zap(delta, absolute, compact) {
    if (!live) return;
    var n = o.channels.length;
    idx = absolute !== undefined ? absolute : (idx + delta + n) % n;
    ensureNow(o.channels[idx], function () { if (alive) { liveInfo(); popular(); } });
    liveInfo(); showUI(false, compact ? false : !ui.classList.contains('compact'));
    zapBox.textContent = o.channels[idx].num || o.channels[idx].name; zapBox.classList.remove('hidden');
    var t = Date.now(), burst = t - lastZap < 700; lastZap = t;
    clearTimeout(zapTimer);
    zapTimer = setTimeout(function () {
      zapBox.classList.add('hidden'); retries = 0; quickRetried = false; resumeAt = null; setStatus(''); Player.stop(); start();
    }, burst ? 450 : 120);
  }
  function seekBy(sec) {
    if (live) return;
    var from = seekTarget !== null ? seekTarget : (replay ? base : 0) + Player.position();
    var d = replay ? cur.duration : (Player.duration() || 0);
    seekTarget = Math.max(0, d ? Math.min(d - 3, from + sec) : from + sec);
    updateTime(Player.position()); showUI();
    clearTimeout(seekTimer);
    seekTimer = setTimeout(function () {
      if (replay) { resumeAt = seekTarget; seekTarget = null; Player.stop(); start(); return; }
      Player.seekTo(seekTarget); seekTarget = null;
    }, replay ? 900 : 700);
  }

  /* ----- panneaux ----- */
  function guidePanel() {
    var ch = o.channels[idx], progs = [];
    var ov = { el: el('<div class="panel float"><h2>' + esc(ch.name) + '</h2><div class="lbl">' + tr('Guide des programmes') + '</div>' +
      '<div class="scroll-y" data-pad="60"><div class="state" style="position:static;margin-top:120px">' + loadingHTML() + '</div></div></div>') };
    ov.onEnter = function (n) {
      var i = n && n.getAttribute('data-pi');
      if (i === null || i === undefined) return Router.closeOverlay();
      progDetail(ch, progs[Number(i)]);
    };
    Router.overlay(ov); showUI(true);
    API.get('/api/epg?id=' + ch.id + '&hours=24&back=4').then(function (d) {
      progs = d.programmes;
      var box = $('.scroll-y', ov.el), t = nowSec();
      box.innerHTML = progs.length ? progs.map(function (p, i) {
        var cur = p.start <= t && p.stop > t;
        return '<div class="opt focusable' + (cur ? ' sel' : '') + '" data-pi="' + i + '"' + (cur ? ' data-default' : '') + '>' +
          '<span class="t">' + hhmm(p.start) + '</span>' +
          '<span style="flex:1">' + esc(p.title) + '</span>' +
          (cur ? '<span class="bdg live">' + tr('EN COURS') + '</span>' : '') + '</div>';
      }).join('') : '<div class="opt">' + tr('Pas de guide pour cette chaîne.') + '</div>';
      Focus.first(ov.el);
    }).catch(function (e) { $('.scroll-y', ov.el).innerHTML = '<div class="opt">' + esc(e.message) + '</div>'; });
    ov.onClose = function () { showUI(); };
  }

  /* zapping rapide : la liste des chaînes, à gauche, sans quitter la lecture */
  /* changer de bouquet sans quitter la lecture : la liste rapide et la mosaïque en profitent,
     et Haut / Bas suivent ensuite le nouveau bouquet */
  function bouquetName() { return (o.ctx && o.ctx.name) || tr('Chaînes'); }
  function chooseBouquet(done) {
    API.get('/api/categories?kind=live').then(function (d) {
      var list = [{ id: 'fav', name: tr('Favoris') }, { id: 'all', name: tr('Toutes les chaînes') }].concat(d);
      var curCat = o.ctx ? String(o.ctx.cat) : '';
      // pas la classe « zap » : la mosaïque la cache, et ce choix doit aussi s'ouvrir par-dessus elle
      var pv = { el: el('<div class="panel left zap-like float"><div class="lbl">' + tr('Bouquet') + '</div>' +
        '<div class="scroll-y" data-pad="120">' + list.map(function (c) {
          var here = String(c.id) === curCat;
          return '<div class="zrow focusable' + (here ? ' sel' : '') + '" data-bq="' + esc(c.id) + '" data-key="bq:' + esc(c.id) + '"' +
            (here ? ' data-default' : '') + '><div class="zmeta"><div class="zname">' +
            (c.src ? srcBadge(c.src, 'inline') : '') + esc(c.name) + lockMark(c) + '</div>' +
            (c.count ? '<div class="znow">' + tr('{n} chaînes', { n: c.count }) + '</div>' : '') + '</div></div>';
        }).join('') + '</div></div>') };
      pv.onEnter = function (n) {
        var id = n && n.getAttribute('data-bq');
        if (!id) return Router.closeOverlay();
        var c = list.filter(function (x) { return String(x.id) === id; })[0];
        API.get('/api/live?cat=' + encodeURIComponent(id)).then(function (r) {
          var chans = r.channels || [];
          if (!chans.length) { Toast.show(tr('Aucune chaîne dans ce bouquet')); return; }
          var playing = o.channels[idx];
          var i = chans.findIndex(function (x) { return playing && x.id === playing.id; });
          // la chaîne en cours n'est pas dans ce bouquet : elle reste en tête de liste, le temps de zapper
          if (i < 0 && playing) { chans = [playing].concat(chans); i = 0; }
          o.channels = chans;
          o.ctx = { cat: id, src: 0, total: chans.length, name: c ? c.name : '' };
          idx = Math.max(0, i);
          Router.closeOverlay();
          if (done) done(i >= 0);
        }).catch(function (e) { if (e.message) Toast.show(e.message); });
      };
      Router.overlay(pv);
      var cur = $('.zrow.sel', pv.el); if (cur) Focus.set(cur); else Focus.first(pv.el);
    }).catch(function (e) { Toast.show(e.message); });
  }

  /* le programme en cours d'une chaîne, sans garder un titre déjà fini */
  function nowOf(c) {
    var t = nowSec();
    if (c.now && c.now.stop > t) return c.now;
    var p = (c.programmes || []).filter(function (x) { return x.stop > t; });
    if (p.length) { c.now = p[0]; c.next = p[1] || null; return c.now; }
    if (c.now && c.now.stop <= t) { c.now = null; c.next = null; }
    return null;
  }
  /* un panneau qui se ferme seul quand on ne touche plus à la télécommande */
  function idleClose(ov, ms) {
    var t = null;
    function arm() {
      clearTimeout(t);
      t = setTimeout(function () {
        if (Router.overlays.indexOf(ov) < 0) return;
        if (Router.top() !== ov) return arm();      // un choix est ouvert par-dessus : on attend
        Router.closeOverlay();
      }, ms);
    }
    arm();
    return { reset: arm, stop: function () { clearTimeout(t); } };
  }
  /* les programmes en cours de toute la liste : une requête par bouquet, sinon chaîne par chaîne autour de i */
  function refreshNow(around, done) {
    if (o.ctx) {
      API.get('/api/live?cat=' + encodeURIComponent(o.ctx.cat) + '&src=' + (o.ctx.src || 0)).then(function (d) {
        var by = {}; (d.channels || []).forEach(function (c) { by[c.id] = c; });
        o.channels.forEach(function (c) { var f = by[c.id]; if (f) { c.now = f.now; c.next = f.next; } });
        if (alive) done(null);
      }).catch(function () {});
      return;
    }
    for (var i = Math.max(0, around - 8); i < Math.min(o.channels.length, around + 9); i++) {
      (function (c, i) { if (!nowOf(c)) ensureNow(c, function () { done(i); }); })(o.channels[i], i);
    }
  }

  function zapPanel() {
    var WIN = 240, start = 0, ov = null, idle = null;
    function window_(center) {
      start = Math.max(0, Math.min(center - Math.floor(WIN / 2), o.channels.length - WIN));
      if (start < 0) start = 0;
      return o.channels.slice(start, start + WIN);
    }
    function rowHTML(c, i) {
      var here = i === idx;
      return '<div class="zrow focusable' + (here ? ' sel' : '') + '" data-ci="' + i + '" data-key="z:' + c.id + '"' +
        (here ? ' data-default' : '') + '>' +
        logoHTML(c, 'zlogo') +
        '<div class="znum">' + (c.num || '') + '</div>' +
        '<div class="zmeta"><div class="zname">' + srcBadge(c.src, 'inline') + esc(c.name) + '</div>' +
        '<div class="znow">' + esc((nowOf(c) || {}).title || '') + '</div></div>' +
        (here ? '<span class="bdg live">' + tr('EN DIRECT') + '</span>' : '') + '</div>';
    }
    function render(center) {
      var list = window_(center);
      $('.scroll-y', ov.el).innerHTML = '<div class="zrow zbq focusable" data-act="bq" data-key="z:bq"><div class="zmeta">' +
        '<div class="zname zbq-name">' + ICON.list + esc(bouquetName()) + '</div><div class="znow">' + tr('OK pour changer de bouquet') + '</div></div></div>' +
        list.map(function (c, k) { return rowHTML(c, start + k); }).join('');
    }
    ov = { el: el('<div class="panel left zap float"><div class="lbl">' + tr('Chaînes') + '</div>' +
      '<div class="zhint">' + tr('OK : regarder · OK maintenu ou INFO : le programme') + '</div>' +
      '<div class="scroll-y" data-pad="120"></div></div>') };
    /* OK maintenu (ou INFO) sur une chaîne : la fiche du programme en cours, sans changer de chaîne */
    function progOf(n) {
      var i = n && n.getAttribute('data-ci');
      if (i === null || i === undefined) return false;
      var c = o.channels[Number(i)], p = nowOf(c);
      if (!p) { Toast.show(tr('Pas de guide pour cette chaîne')); return true; }
      progDetail(c, p);           // la liste reste ouverte derrière (elle attend pour se fermer seule)
      return true;
    }
    ov.longFor = function (n) { return n && n.hasAttribute('data-ci'); };
    ov.onLongEnter = progOf;
    // la fiche TMDB du programme de la chaîne survolée est demandée d'avance (après une courte pause sur la chaîne)
    var pfT = null;
    function prefetchFocused() {
      clearTimeout(pfT);
      pfT = setTimeout(function () {
        var n = Focus.current, i = n && n.getAttribute('data-ci');
        if (i !== null && i !== undefined && o.channels[Number(i)]) EpgInfo.prefetch(nowOf(o.channels[Number(i)]));
      }, 350);
    }
    ov._prefetch = prefetchFocused;
    ov.onEnter = function (n) {
      if (n && n.getAttribute('data-act') === 'bq') {
        // la liste se ferme le temps du choix, puis se rouvre sur le nouveau bouquet
        Router.closeOverlay();
        return chooseBouquet(function () { zapPanel(); });
      }
      var i = n && n.getAttribute('data-ci');
      if (i === null || i === undefined) return Router.closeOverlay();
      Router.closeOverlay();
      zap(0, Number(i));
    };
    ov.onKey = function (k) {
      if (idle) idle.reset();
      if (k === KEY.UP || k === KEY.DOWN || k === KEY.CH_UP || k === KEY.CH_DOWN) setTimeout(prefetchFocused, 0);
      var n = Focus.current, ci = n && n.getAttribute('data-ci');
      if (k === KEY.INFO && progOf(n)) return true;
      // ← dans la liste : on remonte d'un coup au choix du bouquet
      if (k === KEY.LEFT && ci !== null && ci !== undefined) {
        if (start > 0) render(0);
        Focus.set($('[data-act="bq"]', ov.el));
        $('.scroll-y', ov.el).scrollTop = 0;
        return true;
      }
      // ↓ sur la dernière chaîne : retour à la première ; ↑ sur le choix du bouquet : la dernière chaîne
      if (k === KEY.DOWN && ci !== null && ci !== undefined && Number(ci) === o.channels.length - 1) {
        render(0);
        $('.scroll-y', ov.el).scrollTop = 0;
        Focus.set($('[data-ci="0"]', ov.el));
        return true;
      }
      if (k === KEY.UP && n && n.getAttribute('data-act') === 'bq' && o.channels.length) {
        var last = o.channels.length - 1;
        render(last);
        Focus.set($('[data-ci="' + last + '"]', ov.el));
        return true;
      }
      return false;
    };
    function updateRow(i) {
      var n = ov && $('[data-ci="' + i + '"] .znow', ov.el);
      if (n) n.textContent = (nowOf(o.channels[i]) || {}).title || '';
    }
    // près du bord de la fenêtre affichée, on la recentre pour pouvoir continuer
    ov.onMove = function () {
      var cur = Focus.current && Focus.current.getAttribute('data-ci');
      if (cur === null || cur === undefined) return;
      var i = Number(cur);
      if (!o.ctx) refreshNow(i, function (j) { updateRow(j); });
      if (o.channels.length <= WIN) return;
      if (i < start + 20 || i > start + WIN - 20) {
        render(i);
        var n = $('[data-ci="' + i + '"]', ov.el);
        if (n) Focus.set(n);
      }
    };
    // le bandeau du programme s'efface tant que la liste est ouverte (il dépasserait à droite du panneau)
    ui.classList.add('faded');
    Router.overlay(ov);
    render(idx);
    var cur = $('[data-ci="' + idx + '"]', ov.el);
    if (cur) Focus.set(cur); else Focus.first(ov.el);
    prefetchFocused();
    idle = idleClose(ov, 10000);
    ov.onClose = function () { idle.stop(); showUI(); };
    // les titres affichés peuvent dater : on les redemande à l'ouverture
    refreshNow(idx, function (j) {
      if (Router.overlays.indexOf(ov) < 0) return;
      if (j !== null) return updateRow(j);
      for (var k = start; k < Math.min(o.channels.length, start + WIN); k++) updateRow(k);
    });
  }

  /* fiche détaillée d'un programme, ouverte depuis la liste du guide */
  function progDetail(ch, p) {
    if (!p) return;
    var t = nowSec(), past = p.stop <= t, cur = p.start <= t && p.stop > t;
    var meta = [hhmm(p.start) + ' – ' + hhmm(p.stop), dur(p.stop - p.start)];
    if (p.categ) meta.push(p.categ);
    var actions = '';
    if (ch.archive && (past || cur)) {
      actions = '<div class="btn primary focusable" data-act="pd-replay" data-key="pd-replay" data-default>' +
        ICON.restart + tr(cur ? 'Depuis le début' : 'Voir en replay') + '</div>';
    }
    var tt = nowSec();
    if (live && recChans[ch.id] && ch.id === o.channels[idx].id && p.start <= tt && p.stop > tt) {
      actions += '<div class="btn focusable" data-act="pd-recstop" data-key="pd-recstop"' + (actions ? '' : ' data-default') + '>' +
        ICON.rec + tr('Arrêter l’enregistrement') + '</div>';
    } else actions += recActionsHTML(ch, p, !actions, true);
    if (actions) actions = '<div class="pd-actions">' + actions + '</div>';
    var ov = { el: el('<div class="panel pd float">' +
      (p.image ? '<div class="pd-art"><img src="' + esc(API.img(p.image)) + '" alt="" onerror="this.parentNode.remove()" ' +
        'onload="if(this.naturalHeight>this.naturalWidth)this.className=\'tall\'"></div>' : '') +
      '<div class="pd-day">' + esc(dayLabel(p.start)) + '</div>' +
      '<h2>' + esc(p.title) + '</h2>' +
      '<div class="pd-meta">' + meta.map(esc).join(' <span style="opacity:.45">|</span> ') + '</div>' +
      '<div class="scroll-y pd-plot" data-pad="40">' + (p.desc ? esc(p.desc) : '<span style="color:var(--muted)">' + tr('Pas de résumé pour ce programme.') + '</span>') + '</div>' +
      actions + '</div>') };
    ov.onEnter = function (n) {
      if (n && n.getAttribute('data-act') === 'pd-replay') {
        Router.closeOverlay(); Router.closeOverlay();
        App.playReplay(ch, p);
        return;
      }
      if (n && n.getAttribute('data-act') === 'pd-rec') {
        Router.closeOverlay();
        var t = nowSec(), mode = n.getAttribute('data-mode');
        if (live && mode === 'direct' && ch.id === o.channels[idx].id && p.start <= t && p.stop > t) return recHere(p);
        return recordProgram(ch, p, null, mode);
      }
      if (n && n.getAttribute('data-act') === 'pd-recstop') { Router.closeOverlay(); return stopRecHere(); }
      Router.closeOverlay();
    };
    Router.overlay(ov);
    plotKeys(ov);
    var dflt = $('.pd-actions [data-default]', ov.el) || $('.pd-actions .focusable', ov.el);
    if (dflt) Focus.set(dflt); else Focus.first(ov.el);
    enrichProg(ov, p);
  }
  /* ----- mosaïque : toutes les chaînes en vignettes, la chaîne en cours continue en petit ----- */
  function mosaic() {
    if (!live) return;
    var COLS = 4, numBuf2 = '', numT = null, focusedIdx = idx, ov = null, mzIdle = null;
    // une longue liste n'est jamais dessinée en entier : une fenêtre de vignettes autour de la sélection
    var WIN = 96, wStart = 0;
    var VIDEO = { x: 1236, y: 64, w: 588, h: 331 };
    function now0(c) {
      var t = nowSec();
      if (c.now && c.now.stop > t) return c.now;
      var p = (c.programmes || []).filter(function (x) { return x.stop > t; });
      if (p.length) { c.now = p[0]; c.next = p[1] || null; return c.now; }
      return null;
    }
    function tile(c, i) {
      var p = now0(c), here = i === idx;
      return '<div class="mz focusable' + (here ? ' playing' : '') + '" data-mi="' + i + '" data-key="mz:' + c.id + '">' +
        '<div class="mz-art" style="background:' + tint(c.id) + '">' +
        (p && p.image ? '<img loading="lazy" src="' + esc(API.img(p.image)) + '" alt="" onerror="this.remove()">' : '') +
        '<div class="mz-shade"></div>' + logoHTML(c, 'mz-logo') +
        '<span class="mz-num">' + esc(c.num || '') + '</span>' + srcBadge(c.src, 'tl') +
        (here ? '<span class="bdg live mz-live">' + tr('EN DIRECT') + '</span>' : '') +
        (p ? '<div class="bar"><i style="width:' + progPct(p) + '%;background:var(--accent)"></i></div>' : '') +
        '</div><div class="mz-t">' + esc(p ? p.title : tr('Rien au guide')) + '</div>' +
        '<div class="mz-c">' + esc(c.name) + (c.next ? ' · ' + tr('Ensuite') + ' ' + hhmm(c.next.start) : '') + '</div></div>';
    }
    function detail(i) {
      var c = o.channels[i], p = c && now0(c), box = $('.mz-detail', ov.el);
      if (!c || !box) return;
      box.innerHTML = '<div class="mz-kick">' + logoHTML(c, 'mz-dlogo') + '<span>' + esc((c.num ? c.num + ' · ' : '') + c.name) + '</span>' +
        srcBadge(c.src) + badgesHTML(c, null) + '</div>' +
        '<h2>' + esc(p ? p.title : c.name) + '</h2>' +
        '<div class="meta">' + (p ? esc(hhmm(p.start) + ' – ' + hhmm(p.stop)) + ' <span class="sep">|</span> ' +
          esc(tr('{d} restantes', { d: dur(Math.max(0, p.stop - nowSec())) })) + (p.categ ? ' <span class="sep">|</span> ' + esc(p.categ) : '') : esc(tr('Pas de guide pour cette chaîne'))) + '</div>' +
        (p ? '<div class="bar" style="width:520px"><i style="width:' + progPct(p) + '%;background:var(--accent)"></i></div>' : '') +
        '<p class="mz-desc">' + esc(p && p.desc ? p.desc : '') + '</p>' +
        (c.next ? '<div class="mz-next"><b>' + tr('Ensuite') + '</b> ' + esc(hhmm(c.next.start) + ' · ' + c.next.title) + '</div>' : '');
      // le programme manque encore : on le demande, puis on réaffiche si la vignette est toujours choisie
      if (!p && !c._asked) {
        c._asked = true;
        ensureNow(c, function () {
          if (!ov || focusedIdx !== i) return;
          detail(i);
          var n = $('[data-mi="' + i + '"]', ov.el); if (n) { var f = el(tile(c, i)); n.replaceWith(f); Focus.set(f, true); }
        });
      }
    }
    function close() {
      Player.setRect({ x: 0, y: 0, w: 1920, h: 1080 });
      document.body.classList.remove('mosaic-up');
      clearTimeout(numT);
    }
    function renderWindow(center) {
      var n = o.channels.length;
      wStart = Math.max(0, Math.min(center - Math.floor(WIN / 2), n - WIN));
      wStart -= wStart % COLS;                    // la grille garde ses colonnes en place
      if (wStart < 0) wStart = 0;
      $('.mz-row', ov.el).innerHTML = o.channels.slice(wStart, wStart + WIN).map(function (c, k) { return tile(c, wStart + k); }).join('');
    }
    function focusTile(i) {
      if (i < wStart || i >= wStart + WIN) renderWindow(i);
      var n = $('[data-mi="' + i + '"]', ov.el);
      if (n) Focus.set(n);
    }
    ov = { el: el('<div class="mosaic"><div class="mz-top"><div class="mz-detail"></div>' +
      '<div class="mz-video"><span class="mz-vlbl">' + tr('En cours de lecture') + '</span></div></div>' +
      '<div class="mz-grid scroll-y" data-pad="140"><div class="mz-row"></div></div>' +
      '<div class="hints"><span class="hint"><span class="key">OK</span>' + tr('Regarder') + '</span>' +
      '<span class="hint"><span class="key blue">' + tr('Bleu') + '</span>' + tr('Bouquet') + ' · ' + '<span class="mz-bq">' + esc(bouquetName()) + '</span></span>' +
      '<span class="hint"><span class="key">0-9</span>' + tr('Aller au numéro') + '</span>' +
      '<span class="hint"><span class="key yellow">' + tr('Jaune') + '</span>' + tr('Favori') + '</span>' +
      '<span class="hint"><span class="key">' + tr('Retour') + '</span>' + tr('Fermer') + '</span></div></div>') };
    ov.onEnter = function (n) {
      var i = n && n.getAttribute('data-mi');
      if (i === null || i === undefined) return;
      Router.closeOverlay();
      if (Number(i) !== idx) { setStatus(''); zap(0, Number(i)); }
    };
    ov.onKey = function (k) {
      if (mzIdle) mzIdle.reset();
      if (k === KEY.BLUE) {
        chooseBouquet(function () {
          renderWindow(idx); focusedIdx = idx;
          var b = $('.mz-bq', ov.el); if (b) b.textContent = bouquetName();
          var n = $('[data-mi="' + idx + '"]', ov.el); if (n) Focus.set(n); else Focus.first(ov.el);
          detail(idx);
          // les programmes du nouveau bouquet, chaîne par chaîne, comme à l'ouverture
          o.channels.forEach(function (c) { c._asked = false; });
        });
        return true;
      }
      if (k >= 48 && k <= 57) {
        numBuf2 += String(k - 48); Toast.show(tr('Chaîne {n}', { n: numBuf2 }), 1300);
        clearTimeout(numT);
        numT = setTimeout(function () {
          var i = o.channels.findIndex(function (c) { return String(c.num) === numBuf2; });
          numBuf2 = '';
          if (i < 0) { Toast.show(tr('Chaîne introuvable')); return; }
          focusTile(i);
        }, 1100);
        return true;
      }
      if (k === KEY.YELLOW) {
        var c = o.channels[focusedIdx];
        if (c) App.toggleFavChannel(c, function () { if (focusedIdx === idx) liveInfo(); });
        return true;
      }
      if (k === KEY.CH_UP || k === KEY.CH_DOWN) {
        focusTile(Math.max(0, Math.min(o.channels.length - 1, focusedIdx + (k === KEY.CH_UP ? COLS : -COLS))));
        return true;
      }
      return false;
    };
    // près du bord de la fenêtre dessinée, on la recentre pour continuer sans à-coup
    ov.onMove = function () {
      if (o.channels.length <= WIN) return;
      var near = focusedIdx < wStart + COLS * 2 && wStart > 0 ||
        focusedIdx >= wStart + WIN - COLS * 2 && wStart + WIN < o.channels.length;
      if (near) { var keep = focusedIdx; renderWindow(keep); var n = $('[data-mi="' + keep + '"]', ov.el); if (n) Focus.set(n, true); }
    };
    ov.onClose = function () { if (mzIdle) mzIdle.stop(); close(); showUI(); };
    ov.el.addEventListener('focused', function (e) {
      var i = e.target.getAttribute('data-mi');
      if (i !== null) { focusedIdx = Number(i); detail(focusedIdx); }
    });
    document.body.classList.add('mosaic-up');
    hideUI();
    Router.overlay(ov);
    mzIdle = idleClose(ov, 30000);
    Player.setRect(VIDEO);
    renderWindow(idx);
    var cur = $('[data-mi="' + idx + '"]', ov.el);
    if (cur) Focus.set(cur); else Focus.first(ov.el);
    detail(idx);
    // les programmes de toutes les chaînes, en une requête quand la liste vient d'une catégorie
    if (o.ctx) {
      API.get('/api/live?cat=' + encodeURIComponent(o.ctx.cat) + '&src=' + (o.ctx.src || 0)).then(function (d) {
        if (!ov || Router.top() !== ov) return;
        var by = {}; (d.channels || []).forEach(function (c) { by[c.id] = c; });
        o.channels.forEach(function (c, i) {
          var f = by[c.id]; if (!f) return;
          c.now = f.now; c.next = f.next;
          var n = $('[data-mi="' + i + '"]', ov.el);
          if (n) { var t = el(tile(c, i)); var had = Focus.current === n; n.replaceWith(t); if (had) Focus.set(t, true); }
        });
        detail(focusedIdx);
      }).catch(function () {});
    }
  }

  function tracksPanel() {
    var t = Player.tracks(), v = Player.videoInfo();
    var opt = function (type, index, label, sel) {
      return '<div class="opt focusable' + (sel ? ' sel' : '') + '" data-type="' + type + '" data-index="' + index + '"' +
        (sel ? ' data-default' : '') + '><span>' + esc(label) + '</span>' + (sel ? ICON.check : '') + '</div>';
    };
    var info = v.label ? '<div class="lbl">' + tr('Flux') + '</div><div class="opt">' + esc(v.label + (v.width ? '  ' + v.width + '×' + v.height : '')) +
      '<span class="t" style="width:auto">' + esc(codecName(v.codec) + (v.audio ? ' · ' + v.audio : '')) + '</span></div>' : '';
    var disp = Player.display || 'box';
    var html = info + '<div class="lbl">' + tr('Image') + '</div>' +
      opt('d', 'box', tr('Entière, avec des bandes noires'), disp === 'box') +
      opt('d', 'full', tr('Plein écran (étirée)'), disp === 'full') +
      opt('d', 'auto', tr('D’après la vidéo'), disp === 'auto') +
      '<div class="lbl">' + tr('Audio') + '</div>' +
      (t.audio.length ? t.audio.map(function (a) { return opt('a', a.index, a.label, a.index === t.curAudio); }).join('')
        : '<div class="opt">' + tr('Piste par défaut') + '</div>') +
      '<div class="lbl">' + tr('Sous-titres') + '</div>' + opt('t', -1, tr('Désactivés'), t.curText < 0) +
      t.text.map(function (a) { return opt('t', a.index, a.label, a.index === t.curText); }).join('');
    // un petit menu au-dessus du bouton, comme les versions et le tri (au lieu du panneau à droite)
    var ov = { el: el('<div class="pop-back"><div class="popmenu tracks"><div class="lbl">' + tr('Image, son et sous-titres') + '</div>' +
      '<div class="scroll-y" data-pad="40">' + html + '</div></div></div>') };
    placePopMenu($('.popmenu', ov.el), 'tracks');
    ov.onEnter = function (n) {
      var type = n.getAttribute('data-type'), index = Number(n.getAttribute('data-index'));
      if (!type) return;
      if (type === 'd') {
        var mode = n.getAttribute('data-index');
        Player.setDisplay(mode); Store.set(displayKey(), mode);
        if (live) Store.set('ar.live', mode);   // la chaîne suivante jamais réglée part du dernier choix
        Router.closeOverlay(); return;
      }
      if (type === 'a') Player.selectAudio(index); else if (type === 't') Player.selectText(index);
      // dans une série, le choix suit les épisodes suivants
      if (o.mode === 'episode' && o.series && !o.extra) Store.set('trk.s.' + o.series.id, Player.currentLang());
      Router.closeOverlay();
    };
    ov.onClose = function () { showUI(); };
    Router.overlay(ov); showUI(true);
  }

  /* télécommande par le serveur */
  var remoteMe = {
    screen: s,
    zap: function (d) { if (live) { setStatus(''); zap(d); } },
    pick: function (cid) {
      if (!live) return false;
      var i = o.channels.findIndex(function (x) { return x.id === cid; });
      if (i < 0) return false;
      setStatus(''); if (i !== idx) zap(0, i);
      return true;
    },
    toggle: function (play) {
      if (play === Player.isPlaying()) return;
      Player.toggle(); userPaused = !Player.isPlaying(); lastTick = Date.now(); setToggleIcon(); showUI(userPaused);
      Remote.report();
    },
    close: function () { if (Router.screen() === s) { while (Router.overlays.length) Router.closeOverlay(); Router.back(); } }
  };
  function remoteSet() {
    if (!cur) return;
    remoteMe.kind = live ? 'live' : replay ? 'replay' : o.mode === 'rec' ? 'rec' : o.extra ? 'extra' : o.mode;
    remoteMe.id = replay ? o.channel.id : cur.id;
    remoteMe.series = o.mode === 'episode' && o.series ? o.series.id : null;
    remoteMe.title = o.mode === 'episode' ? (cur.title || cur.name || '') : (o.mode === 'rec' ? (o.item.title || '') : '');
    Remote.set(remoteMe);
  }

  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    showUI(false, live ? !ui.classList.contains('compact') : undefined);
    if (act === 'toggle') { Player.toggle(); userPaused = !Player.isPlaying(); lastTick = Date.now(); setToggleIcon(); if (userPaused) showUI(true); Remote.report(); }
    else if (act === 'home') { Router.back(); App.go('home'); }
    else if (act === 'pick') { setStatus(''); pickChannel(Number(n.getAttribute('data-cid'))); }
    else if (act === 'next') { setStatus(''); zap(1); }
    else if (act === 'rw') seekBy(replay ? -300 : -10);
    else if (act === 'ff') seekBy(replay ? 300 : 30);
    else if (act === 'retry') { retries = 0; quickRetried = false; srcSkip = []; setStatus(''); start(); }
    else if (act === 'guide') guidePanel();
    else if (act === 'mosaic') mosaic();
    else if (act === 'tracks') tracksPanel();
    else if (act === 'info') App.open('channel', o.channels[idx].id);
    else if (act === 'fav') App.toggleFavChannel(o.channels[idx], liveInfo);
    else if (act === 'startover') { var so = o.channels[idx]; if (so.now) App.playReplay(so, so.now); }
    else if (act === 'replay') Router.push(ReplayScreen(o.channels[idx]));
    else if (act === 'rec') { if (recChans[o.channels[idx].id]) stopRecHere(); else recHere(); }
    else if (act === 'nextep') { save(); if (o.episodes[idx + 1]) { Player.stop(); advance(); } }
    else if (act === 'quit') Router.back();
    else if (n.id === 'p-seek') { Player.toggle(); userPaused = !Player.isPlaying(); lastTick = Date.now(); setToggleIcon(); }
  };
  s.onKey = function (k) {
    var wasHidden = ui.classList.contains('faded');
    if (k === KEY.PLAY) { Player.resume(); userPaused = false; lastTick = Date.now(); setToggleIcon(); showUI(); return true; }
    if (k === KEY.PAUSE) { Player.pause(); userPaused = true; setToggleIcon(); showUI(true); return true; }
    if (k === KEY.PLAYPAUSE) { Player.toggle(); userPaused = !Player.isPlaying(); lastTick = Date.now(); setToggleIcon(); showUI(userPaused); return true; }
    if (k === KEY.STOP) { Router.back(); return true; }
    if (k === KEY.INFO) {
      if (live) { App.open('channel', o.channels[idx].id); return true; }
      if (wasHidden) showUI(); else { ui.classList.add('faded'); document.body.classList.remove('overlay-up'); }
      return true;
    }
    if (live) {
      /* Haut / P+ : chaîne suivante (1 → 2 → 3…), Bas / P- : précédente ; boucle aux extrémités */
      /* Android TV : les télécommandes n'ont souvent pas de touches P+ / P- ; Haut et Bas zappent aussi tant que
         seule la barre discrète est affichée, et le zapping la garde discrète */
      var arrowZap = wasHidden || (IS_ANDROID && ui.classList.contains('compact'));
      if (!Router.overlays.length && (k === KEY.CH_UP || (k === KEY.UP && arrowZap))) { setStatus(''); zap(1, undefined, IS_ANDROID); return true; }
      if (!Router.overlays.length && (k === KEY.CH_DOWN || (k === KEY.DOWN && arrowZap))) { setStatus(''); zap(-1, undefined, IS_ANDROID); return true; }
      if (k === KEY.GUIDE) { guidePanel(); return true; }
      if (k === KEY.YELLOW) { App.toggleFavChannel(o.channels[idx], liveInfo); return true; }
      if (k === KEY.RED) {
        if (Local.on) { Toast.show(tr('Enregistrement indisponible sans serveur')); return true; }
        if (recChans[o.channels[idx].id]) stopRecHere(); else recHere(); return true;
      }
      if (k === KEY.GREEN && o.channels[idx].archive) { Router.push(ReplayScreen(o.channels[idx])); return true; }
      if (k >= 48 && k <= 57) {
        numBuf += String(k - 48); zapBox.textContent = numBuf; zapBox.classList.remove('hidden');
        clearTimeout(numTimer);
        numTimer = setTimeout(function () {
          var i = o.channels.findIndex(function (ch) { return String(ch.num) === numBuf; });
          numBuf = '';
          if (i < 0) { zapBox.classList.add('hidden'); Toast.show(tr('Chaîne introuvable')); } else zap(0, i);
        }, 1400);
        return true;
      }
    } else {
      if (moreOpen && !Router.overlays.length && (k === KEY.UP || k === KEY.BACK)) { closeMore(); return true; }
      if (!moreOpen && !Router.overlays.length && k === KEY.DOWN &&
          (wasHidden || !Focus.current || $('.p-ctl', s.el).contains(Focus.current))) {
        if (wasHidden || !Focus.valid()) Focus.set($('[data-act="toggle"]', s.el));
        openMore(); return true;
      }
      if (k === KEY.FF) { seekBy(replay ? 300 : 30); return true; }
      if (k === KEY.RW) { seekBy(replay ? -300 : -10); return true; }
      if (Focus.current && Focus.current.id === 'p-seek' && (k === KEY.LEFT || k === KEY.RIGHT)) {
        seekBy(k === KEY.LEFT ? (replay ? -60 : -10) : (replay ? 60 : 30)); return true;
      }
      if (k === KEY.CH_DOWN && o.mode === 'episode' && o.episodes[idx + 1]) { save(); idx++; Player.stop(); start(); return true; }
    }
    // en direct, gauche ouvre la liste rapide des chaînes, droite la mosaïque (bandeau replié ou caché)
    if (live && !Router.overlays.length && (wasHidden || ui.classList.contains('compact'))) {
      if (k === KEY.LEFT) { showUI(); zapPanel(); return true; }
      if (k === KEY.RIGHT) { mosaic(); return true; }
    }
    if (wasHidden && (k === KEY.ENTER || k === KEY.LEFT || k === KEY.RIGHT || k === KEY.UP || k === KEY.DOWN)) { showUI(); return true; }
    // en direct : la barre discrète s'ouvre sur OK, et se referme sur Retour
    if (live) {
      if (k === KEY.LEFT && ui.classList.contains('compact')) { zapPanel(); return true; }
      if (k === KEY.ENTER && ui.classList.contains('compact')) { expandUI(); return true; }
      if ((k === KEY.UP || k === KEY.DOWN) && ui.classList.contains('compact')) { expandUI(); return true; }
      if (k === KEY.BACK && !ui.classList.contains('compact')) { collapseUI(); return true; }
    }
    showUI(false, live ? !ui.classList.contains('compact') : undefined);
    return false;
  };
  /* le guide ne charge les chaînes que par paquets de 50 : pour que Haut et Bas fassent
     le tour complet de la liste, on la redemande en entier, sans couper la lecture */
  function completeList() {
    var c = o.ctx;
    if (!live || !c || !(c.total > o.channels.length)) return;
    API.get('/api/live?cat=' + encodeURIComponent(c.cat) + '&src=' + (c.src || 0)).then(function (d) {
      if (!alive || !d.channels || d.channels.length <= o.channels.length) return;
      var have = {}, curId = o.channels[idx].id;
      o.channels.forEach(function (x) { have[x.id] = x; });
      o.channels = d.channels.map(function (x) { return have[x.id] || x; });
      var i = o.channels.findIndex(function (x) { return x.id === curId; });
      if (i >= 0) idx = i;
    }).catch(function () {});
  }
  s.show = function (returning) {
    if (returning) { start(); return; }
    var prev = Router.stack[Router.stack.length - 2];
    s.prevPlayingId = prev && prev.name === 'live' ? prev.playingId : null;
    // en direct : d'abord savoir quelles chaînes s'enregistrent (elles se regardent depuis l'enregistrement)
    if (live) loadRecLive().then(function () { if (alive) start(); }); else start();
    completeList();
    epgTimer = setInterval(function () { if (live) refreshEpg(); }, 30000);
    if (live) recTimer = setInterval(loadRecLive, 20000);
    watchdog = setInterval(function () {
      // remix 135 : un lecteur caché sous un autre écran (un film lancé par-dessus) ne surveille plus le flux
      if (!alive || Router.screen() !== s || userPaused || Player.state === 'idle' || seekTarget !== null) return;
      if (Date.now() - lastTick > (hasBackup() ? 8000 : live ? 10000 + Store.get('liveBuffer', 2) * 1000 : 30000)) failed(tr('le flux s’est figé'));
    }, 5000);
  };
  s.hide = function () { clearTimeout(retryTimer); clearTimeout(zapTimer); clearTimeout(seekTimer); Player.cb = {}; };
  s.destroy = function () {
    alive = false; save(); Remote.leave(remoteMe);
    [hideTimer, zapTimer, endTimer, seekTimer, retryTimer, healthyTimer, infoTimer, bufTimer].forEach(clearTimeout);
    clearInterval(epgTimer); clearInterval(watchdog);
    document.body.classList.remove('overlay-up');
    Player.stop();
    if (!live) Now.clear();
    clearInterval(recTimer);
    if (o.keepJobs.length) setTimeout(function () { keepDecision({ jobs: o.keepJobs, title: o.keep && o.keep.title }); }, 60);
  };
  s.suspend = function () { save(); Player.suspend(); };
  s.resume = function () { Player.restore(); lastTick = Date.now(); showUI(); };
  return s;
}

/* =====================================================================
   REPLAY D'UNE CHAÎNE
   ===================================================================== */
function ReplayScreen(ch) {
  var s = baseScreen('replay', headerHTML('live') +
    '<div class="page-top"><div class="icon-btn focusable" data-act="back" aria-label="' + tr('Retour') + '">' + ICON.back + '</div>' +
    logoHTML(ch) + '<h1>' + tr('Replay · {n}', { n: esc(ch.name) }) + '</h1>' +
    '<div class="chips" data-group="days" data-nav-down="progs"><div class="row"></div></div></div>' +
    '<div class="grid-wrap scroll-y" data-pad="100"><div class="replay-list" data-group="progs" data-nav-up="days"></div></div>' +
    '<div class="state"></div>');
  var progs = [], days = [], day = null, list = $('.replay-list', s.el), state = $('.state', s.el);
  function dayKey(ts) { var d = new Date(ts * 1000); return d.getFullYear() + '-' + d.getMonth() + '-' + d.getDate(); }
  function load() {
    state.innerHTML = loadingHTML(); state.classList.remove('hidden');
    API.get('/api/replay?id=' + ch.id).then(function (d) {
      progs = d.programmes; state.classList.add('hidden');
      var seen = {}; days = [];
      progs.forEach(function (p) { var k = dayKey(p.start); if (!seen[k]) { seen[k] = 1; days.push({ key: k, ts: p.start }); } });
      if (!progs.length) { state.innerHTML = tr('Aucun programme en replay pour le moment.'); state.classList.remove('hidden'); return; }
      day = days[0].key;
      $('.chips .row', s.el).innerHTML = days.map(function (x) {
        return '<div class="chip focusable' + (x.key === day ? ' active' : '') + '" data-day="' + x.key + '">' +
          esc(dayName(x.ts)) + '</div>';
      }).join('');
      renderDay();
      Focus.first(list);
    }).catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function renderDay() {
    var t = nowSec();
    list.innerHTML = progs.map(function (p, i) {
      if (dayKey(p.start) !== day) return '';
      var onAir = p.stop > t;
      return '<div class="rp-row focusable' + (p.available ? '' : ' unavailable') + '" data-idx="' + i + '">' +
        '<div class="rp-time">' + hhmm(p.start) + '<small>' + dur(p.stop - p.start) + '</small></div>' +
        (p.image ? '<div class="rp-img"><img loading="lazy" src="' + esc(API.img(p.image)) + '" alt="" onerror="this.remove()"></div>' : '') +
        '<div class="rp-body"><div class="rp-title">' + esc(p.title || tr('Programme')) + '</div>' +
        (p.desc ? '<div class="rp-desc">' + esc(p.desc) + '</div>' : '') + '</div>' +
        (onAir ? '<span class="bdg red">' + tr('EN COURS') + '</span>' : (p.available ? '' : '<span class="rp-na">' + tr('Non disponible') + '</span>')) +
        '</div>';
    }).join('');
    $('.grid-wrap', s.el).scrollTop = 0;
  }
  s.el.addEventListener('focused', function (e) {
    var n = e.target;
    if (n.hasAttribute('data-day') && n.getAttribute('data-day') !== day) {
      day = n.getAttribute('data-day');
      $$('.chip', s.el).forEach(function (c) { c.classList.toggle('active', c === n); });
      renderDay();
    }
  });
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'back') return Router.back();
    if (act === 'retry') return load();
    if (n.classList.contains('rp-row')) {
      var p = progs[Number(n.getAttribute('data-idx'))];
      if (!p.available) { Toast.show(tr('Ce programme n’est pas enregistré par votre fournisseur')); return; }
      App.playReplay(ch, p);
    }
  };
  s.show = function (returning) { if (!returning) load(); };
  return s;
}

/* =====================================================================
   FILMS / SÉRIES (catalogue)
   ===================================================================== */
function CatalogScreen(kind) {
  var isVod = kind === 'vod';
  // le bouton de tri est en haut à droite, au-dessus des catégories : grille → ↑ catégories → ↑ tri
  // (à droite des catégories, il fallait traverser toute la rangée pour l'atteindre)
  var s = baseScreen(kind, headerHTML(kind) + pageHead(tr(isVod ? 'Films' : 'Séries')) +
    '<div class="pg-tools" data-group="tools" data-nav-down="chips"><div class="btn focusable" data-act="sort" data-key="sort">' +
    ICON.sort + '<span class="sortlbl"></span></div></div>' +
    '<div class="page-top"><div class="chips" data-group="chips" data-nav-down="grid" data-nav-up="tools"><div class="row"></div></div></div>' +
    '<div class="grid-wrap scroll-y" data-pad="80"><div class="grid" data-group="grid" data-nav-up="chips"></div></div>' +
    '<div class="state hidden"></div>');
  var chips = $('.chips .row', s.el), grid = $('.grid', s.el), wrap = $('.grid-wrap', s.el), state = $('.state', s.el);
  var cat = 'all', items = [], total = 0, loading = false, req = 0, firstLoad = true;
  var path = isVod ? '/api/vod' : '/api/series';
  // tri du catalogue du fournisseur, retenu séparément pour les films et les séries
  var sort = Store.get('catSort.' + kind, 'recent');
  if (!CAT_SORTS.some(function (x) { return x[0] === sort; })) sort = 'recent';
  function sortLabel() { $('.sortlbl', s.el).textContent = tr(CAT_SORTS.filter(function (x) { return x[0] === sort; })[0][1]); }
  sortLabel();

  function loadCats() {
    API.get('/api/categories?kind=' + kind).then(function (d) {
      chips.innerHTML = [{ id: 'all', name: tr(isVod ? 'Tous les films' : 'Toutes les séries') }].concat(d).map(function (c) {
        return '<div class="chip focusable' + (c.id === cat ? ' active' : '') + '" data-cat="' + esc(c.id) + '" data-key="cat:' + esc(c.id) + '">' +
          (c.src ? srcBadge(c.src, 'inline') : '') + esc(c.name) + lockMark(c) + '</div>';
      }).join('');
    }).catch(function () {});
  }
  function load(reset) {
    if (loading && !reset) return;
    if (reset) { items = []; total = 0; grid.innerHTML = ''; wrap.scrollTop = 0; state.innerHTML = loadingHTML(); state.classList.remove('hidden'); }
    loading = true;
    var my = ++req;
    API.get(path + '?cat=' + encodeURIComponent(cat) + '&sort=' + sort + '&offset=' + items.length + '&limit=70').then(function (d) {
      if (my !== req) return;
      loading = false; state.classList.add('hidden');
      var start = items.length;
      // Historique et Favoris sont dans le menu latéral : plus de tuiles en tête de la grille
      items = items.concat(d.items); total = d.total;
      $('.pg-sub', s.el).textContent = tr(isVod ? '{n} films' : '{n} séries', { n: total });
      grid.insertAdjacentHTML('beforeend', d.items.map(function (it, i) {
        return posterHTML(it, start + i, isVod ? (it.progress && !it.progress.done ? remainingLabel(it.progress) : '') : (it.genre || ''));
      }).join(''));
      if (reset) {
        if (!items.length) { state.innerHTML = tr('Rien dans cette catégorie.'); state.classList.remove('hidden'); }
        if (firstLoad || !Focus.valid() || Focus.current.closest('.grid')) Focus.first(grid);
        firstLoad = false;
      }
    }).catch(function (e) {
      loading = false;
      if (reset) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); }
    });
  }
  s.el.addEventListener('focused', function (e) {
    var i = Number(e.target.getAttribute('data-idx'));
    if (e.target.classList.contains('poster') && i > items.length - 22 && items.length < total) load(false);
  });
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load(true);
    if (n.classList.contains('chip')) {
      cat = n.getAttribute('data-cat');
      $$('.chip', s.el).forEach(function (c) { c.classList.toggle('active', c === n); });
      load(true); return;
    }
    if (act === 'sort') return sortMenu(sort, function (v) { sort = v; Store.set('catSort.' + kind, v); sortLabel(); load(true); });
    if (act === 'history') return Router.push(HistoryScreen(isVod ? 'movies' : 'series'));
    if (act === 'later') return Router.push(WatchlistScreen(isVod ? 'movies' : 'series'));
    if (act === 'open') { var it = items[Number(n.getAttribute('data-idx'))]; if (it) App.open(it.kind, it.id); }
  };
  s.onKey = function (k) {
    var n = Focus.current;
    if (k === KEY.GREEN) { s.onEnter($('[data-act="sort"]', s.el)); return true; }
    if (k === KEY.BLUE && n && n.classList.contains('chip') && n.getAttribute('data-cat') !== 'all') {
      var cid = n.getAttribute('data-cat');
      API.get('/api/categories?kind=' + kind).then(function (d) {
        var c0 = d.filter(function (c) { return c.id === cid; })[0];
        if (c0) renameCategory(kind, c0, loadCats);
      });
      return true;
    }
    if (k === KEY.YELLOW && n && n.getAttribute('data-act') === 'open') {
      var it = items[Number(n.getAttribute('data-idx'))];
      App.toggleWatchlist(it, function () { var f = el(posterHTML(it, Number(n.getAttribute('data-idx')), '')); n.replaceWith(f); Focus.set(f, true); });
      return true;
    }
    return false;
  };
  s.show = function (returning) {
    if (!returning) { loadCats(); load(true); return; }
    API.get(path + '?cat=' + encodeURIComponent(cat) + '&sort=' + sort + '&offset=0&limit=' + Math.min(200, items.length || 1)).then(function (d) {
      d.items.forEach(function (it, i) {
        var old = items[i]; if (!old || old.id !== it.id) return;
        items[i] = it;
        var n = grid.querySelector('[data-idx="' + i + '"]');
        if (n && (JSON.stringify(old.progress) !== JSON.stringify(it.progress) || old.fav !== it.fav)) {
          var f = el(posterHTML(it, i, isVod ? (it.progress && !it.progress.done ? remainingLabel(it.progress) : '') : (it.genre || '')));
          var had = Focus.current === n; n.replaceWith(f); if (had) Focus.set(f, true);
        }
      });
    }).catch(function () {});
  };
  return s;
}

/* =====================================================================
   FICHE FILM
   ===================================================================== */
function MovieScreen(id) {
  var s = baseScreen('movie', '<div class="backdrop"></div>' + headerHTML('vod') +
    '<div class="crumb">' + ICON.back + tr('Films') + '</div><div class="detail"></div><div class="state"></div>');
  var m = null, box = $('.detail', s.el), state = $('.state', s.el);
  function load() {
    state.innerHTML = loadingHTML(); state.classList.remove('hidden');
    API.get('/api/movie?id=' + id + '&maxh=' + maxQuality()).then(function (d) { m = d; state.classList.add('hidden'); keepFocus(s.el, render); })
      .catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function render() {
    var p = m.progress, resumable = p && !p.done && p.position > 30;
    $('.backdrop', s.el).style.backgroundImage = m.backdrop ? 'url("' + API.img(m.backdrop) + '")' : '';
    var meta = provLabel(m.src) + [m.year, m.genre, dur(m.duration), fmtRating(m.rating) ? '★ ' + fmtRating(m.rating) : ''].filter(Boolean)
      .map(esc).join(' <span class="sep">|</span> ') + vtagsHTML(m.vtags, 'inl') + qualityHTML(m.quality);
    var people = m.people || [];
    box.innerHTML = (m.logo ? '<h1 class="has-logo"><img class="title-logo" src="' + esc(API.img(m.logo)) + '" alt="' + esc(m.name) +
        '" onerror="var h=this.parentNode;h.classList.remove(\'has-logo\');h.textContent=this.alt"></h1>' : '<h1>' + esc(m.name) + '</h1>') +
      '<div class="meta">' + meta + '</div>' +
      (m.plot ? '<p class="plot">' + esc(m.plot) + '</p>' : '') +
      (m.director || (m.cast && !people.length) ? '<div class="meta" style="font-size:19px">' +
        esc([m.director ? tr('Réalisation : {n}', { n: m.director }) : '', m.cast && !people.length ? tr('Avec : {n}', { n: m.cast }) : ''].filter(Boolean).join(' · ')).slice(0, 220) + '</div>' : '') +
      (resumable ? '<div style="display:flex;align-items:center;gap:16px"><div class="bar" style="width:440px"><i style="width:' + p.pct + '%"></i></div>' +
        '<span class="meta" style="font-size:19px">' + esc(remainingLabel(p)) + '</span></div>' : '') +
      '<div class="acts scroll-x" data-padx="40"><div class="actions" data-group="act"' + (people.length ? ' data-nav-down="cast"' : '') + '><button class="btn focusable" data-default data-act="play" data-key="play">' +
      ICON.play + tr(resumable ? 'Reprendre' : 'Regarder') + '</button>' +
      (resumable ? '<button class="btn square focusable" data-act="restart" data-key="restart" data-tip="' + esc(tr('Depuis le début')) + '" aria-label="' + esc(tr('Depuis le début')) + '">' + ICON.restart + '</button>' : '') +
      (m.downloadable ? '<button class="btn focusable" data-act="keep" data-key="keep">' + ICON.download + tr('Regarder et garder') + '</button>' : '') +
      (m.local_trailer || m.trailer ? '<button class="btn focusable" data-act="trailer" data-key="trailer">' + ICON.film + tr('Bande-annonce') + '</button>' : '') +
      versionButtonHTML(m) + othersButtonHTML(m) + extrasButtonHTML(m) +
      (m.downloadable ? '<button class="btn focusable" data-act="download" data-key="download" aria-label="' + tr('Télécharger sur le serveur') + '">' + ICON.download + tr('Télécharger') + '</button>' : '') +
      libButtonHTML(m.library) +
      '<button class="btn square focusable' + (m.watchlist ? ' on' : '') + '" data-act="later" data-key="later" aria-label="' + tr('À regarder plus tard') + '">' +
      (m.watchlist ? ICON.bookmarkFill : ICON.bookmark) + '</button>' +
      '<button class="btn square focusable' + (m.fav ? ' on' : '') + '" data-act="fav" data-key="fav" aria-label="' + tr('Favori') + '">' +
      (m.fav ? ICON.starFill : ICON.star) + '</button></div></div>';
    var old = $('.cast', s.el); if (old) old.remove();
    if (people.length) box.parentNode.appendChild(el(castRowHTML(people, 'act')));
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load();
    if (act === 'play') App.playMovie(m);
    if (act === 'restart') App.playMovie(m, true);
    if (act === 'trailer') {
      // la bande-annonce posée à côté du film passe avant celle de YouTube
      if (m.local_trailer) App.playExtra(m, { id: m.local_trailer, title: 'Bande-annonce', kind: 'trailer' });
      else openTrailer(m.trailer, m.name);
    }
    if (act === 'extras') extrasPanel(m);
    if (act === 'others') othersPanel(m);
    if (act === 'download') downloadMenu('movie', m);
    if (act === 'keep') watchAndKeep({ kind: 'movie', id: m.id }, function (k) {
      Router.push(PlayerScreen({ mode: 'movie', item: m, keep: k }));
    });
    if (act === 'later') App.toggleWatchlist(m, function () { keepFocus(s.el, render); });
    if (act === 'fav') App.toggleFav(m, function () { keepFocus(s.el, render); });
    if (act === 'library') libraryAction('movie', m, function () { keepFocus(s.el, render); });
    if (act === 'version') versionPanel(m, load);
  };
  s.onKey = function (k) { if (k === KEY.YELLOW && m) { App.toggleWatchlist(m, function () { keepFocus(s.el, render); }); return true; } return false; };
  s.show = function () { load(); };
  return s;
}

/* =====================================================================
   FICHE SÉRIE
   ===================================================================== */
function SeriesScreen(id) {
  var s = baseScreen('serie', '<div class="backdrop" style="height:760px"></div>' + headerHTML('series') +
    '<div class="crumb">' + ICON.back + tr('Séries') + '</div><div class="detail"></div>' +
    '<div class="seasons"><div class="chips" data-group="seasons" data-nav-down="eps" data-nav-up="act"><div class="row"></div></div></div>' +
    '<div class="episodes scroll-x" data-group="eps" data-padx="96" data-nav-up="seasons" data-nav-down="stop"><div class="row"></div></div>' +
    '<div class="state"></div>');
  var d = null, flat = [], season = null, box = $('.detail', s.el), state = $('.state', s.el);
  function load() {
    state.innerHTML = loadingHTML(); state.classList.remove('hidden');
    API.get('/api/series/detail?id=' + id).then(function (r) {
      d = r; flat = flattenEpisodes(d); state.classList.add('hidden');
      if (season === null) season = d.resume ? d.resume.season : (d.seasons[0] ? d.seasons[0].season : null);
      keepFocus(s.el, render);
    }).catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function resumeIndex() {
    if (!d.resume) return 0;
    var i = flat.findIndex(function (e) { return e.id === d.resume.episode_id; });
    return i < 0 ? 0 : i;
  }
  function render() {
    $('.backdrop', s.el).style.backgroundImage = d.backdrop ? 'url("' + API.img(d.backdrop) + '")' : '';
    var r = d.resume, label = r ? tr('{l} S{s} · É{e}', { l: tr(r.next ? 'Regarder' : 'Reprendre'), s: r.season, e: r.episode }) : tr('Regarder');
    var meta = provLabel(d.src) + [d.seasons.length ? tr(d.seasons.length > 1 ? '{n} saisons' : '{n} saison', { n: d.seasons.length }) : '', d.genre,
      fmtRating(d.rating) ? '★ ' + fmtRating(d.rating) : ''].filter(Boolean).map(esc).join(' <span class="sep">|</span> ') + vtagsHTML(d.vtags, 'inl') + qualityHTML(d.quality);
    box.innerHTML = (d.logo ? '<h1 class="has-logo"><img class="title-logo sm" src="' + esc(API.img(d.logo)) + '" alt="' + esc(d.name) +
        '" onerror="var h=this.parentNode;h.classList.remove(\'has-logo\');h.style.fontSize=\'64px\';h.textContent=this.alt"></h1>'
        : '<h1 style="font-size:64px">' + esc(d.name) + '</h1>') + '<div class="meta">' + meta + '</div>' +
      (d.plot ? '<p class="plot" style="-webkit-line-clamp:2">' + esc(d.plot) + '</p>' : '') +
      (d.director || (d.cast && !(d.people || []).length) ? '<div class="meta" style="font-size:19px">' +
        esc([d.director ? tr('Création : {n}', { n: d.director }) : '', d.cast && !(d.people || []).length ? tr('Avec : {n}', { n: d.cast }) : ''].filter(Boolean).join(' · ').slice(0, 200)) + '</div>' : '') +
      '<div class="acts scroll-x" data-padx="40"><div class="actions" data-group="act" data-nav-down="seasons">' +
      (flat.length ? '<button class="btn focusable" data-default data-act="play" data-key="play">' + ICON.play + esc(label) + '</button>' : '') +
      (r ? '<button class="btn square focusable" data-act="restart" data-key="restart" data-tip="' + esc(tr('Depuis le début')) + '" aria-label="' + esc(tr('Depuis le début')) + '">' + ICON.restart + '</button>' : '') +
      (d.local_trailer || d.trailer ? '<button class="btn focusable" data-act="trailer" data-key="trailer">' + ICON.film + tr('Bande-annonce') + '</button>' : '') +
      othersButtonHTML(d) + castButtonHTML(d) + extrasButtonHTML(d) +
      (d.downloadable ? '<button class="btn focusable" data-act="download" data-key="download" aria-label="' + tr('Télécharger sur le serveur') + '">' + ICON.download + tr('Télécharger') + '</button>' : '') +
      libButtonHTML(d.library) +
      '<button class="btn square focusable' + (d.watchlist ? ' on' : '') + '" data-act="later" data-key="later" aria-label="' + tr('À regarder plus tard') + '">' +
      (d.watchlist ? ICON.bookmarkFill : ICON.bookmark) + '</button>' +
      '<button class="btn square focusable' + (d.fav ? ' on' : '') + '" data-act="fav" data-key="fav" aria-label="' + tr('Favori') + '">' +
      (d.fav ? ICON.starFill : ICON.star) + '</button></div></div>';
    $('.seasons .row', s.el).innerHTML = d.seasons.map(function (x) {
      return '<div class="chip focusable' + (x.season === season ? ' active' : '') + '" data-season="' + x.season + '" data-key="season:' + x.season + '">' + tr('Saison {n}', { n: x.season }) + '</div>';
    }).join('');
    renderEpisodes();
    if (!flat.length) { state.innerHTML = tr('Aucun épisode disponible pour l’instant.'); state.classList.remove('hidden'); }
  }
  function renderEpisodes() {
    var sea = d.seasons.filter(function (x) { return x.season === season; })[0];
    var row = $('.episodes .row', s.el);
    $('.episodes', s.el).scrollLeft = 0;
    row.innerHTML = sea ? sea.episodes.map(function (e) {
      var p = e.progress, cur = d.resume && d.resume.episode_id === e.id;
      return '<div class="ep focusable' + (cur ? ' current' : '') + '" data-ep="' + e.id + '" data-key="ep:' + e.id + '">' +
        '<div class="art" style="background:' + tint(e.id) + '"><span class="num">' + e.episode + '</span>' +
        (e.thumb ? '<img loading="lazy" src="' + esc(API.img(e.thumb)) + '" alt="" onerror="this.remove()">' : '') +
        (p ? '<div class="bar"><i style="width:' + p.pct + '%"></i></div>' : '') + '</div>' +
        '<div class="t1">' + esc(e.title ? tr('É{e} · {t}', { e: e.episode, t: e.title }) : tr('Épisode {n}', { n: e.episode })) + '</div>' +
        '<div class="t2">' + esc(p && p.done ? tr('Vu') + (e.duration ? ' · ' + dur(e.duration) : '') : p ? remainingLabel(p) : dur(e.duration)) + '</div></div>';
    }).join('') : '';
  }
  s.el.addEventListener('focused', function (e) {
    var n = e.target;
    if (n.hasAttribute('data-season')) {
      var sn = Number(n.getAttribute('data-season'));
      if (sn !== season) {
        season = sn;
        $$('.seasons .chip', s.el).forEach(function (c) { c.classList.toggle('active', c === n); });
        renderEpisodes();
      }
    }
  });
  function series() { return { id: d.id, name: d.name, backdrop: d.backdrop, poster: d.poster }; }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load();
    if (act === 'play') return App.playEpisodes(series(), flat, resumeIndex());
    if (act === 'restart') return App.playEpisodes(series(), flat, 0, true);
    if (act === 'trailer') return d.local_trailer ? App.playExtra(d, { id: d.local_trailer, title: 'Bande-annonce', kind: 'trailer' })
                                                  : openTrailer(d.trailer, d.name);
    if (act === 'extras') return extrasPanel(d);
    if (act === 'cast') return castPanel(d);
    if (act === 'others') return othersPanel(d);
    if (act === 'download') {
      // « Regarder et garder » : l'épisode qui suit le dernier vu ou déjà gardé (sinon celui à reprendre)
      return API.get('/api/keep/series?id=' + d.id).catch(function () { return { refs: {} }; }).then(function (kr) {
        var last = -1;
        flat.forEach(function (e, i) { if ((e.progress && e.progress.done) || kr.refs[e.id]) last = i; });
        var ep = (d.resume && last < 0 && flat.filter(function (e) { return e.id === d.resume.episode_id; })[0]) ||
          flat[last + 1] || flat[last] || flat[0];
        downloadMenu('series', d, (d.seasons || []).map(function (x) { return x.season; }), ep && {
          label: tr('Regarder et garder : S{s} · É{e}', { s: ep.season, e: ep.episode }),
          go: function () {
            watchAndKeep({ kind: 'episode', id: ep.id, series: d.id, ext: ep.ext }, function (k) {
              Router.push(PlayerScreen({ mode: 'episode', series: series(), episodes: flat, index: flat.indexOf(ep), keep: k }));
            });
          }
        });
      });
    }
    if (act === 'later') return App.toggleWatchlist(d, function () { keepFocus(s.el, render); });
    if (act === 'fav') return App.toggleFav(d, function () { keepFocus(s.el, render); });
    if (act === 'library') return libraryAction('series', d, function () { keepFocus(s.el, render); });
    if (n.hasAttribute('data-ep')) {
      var epId = Number(n.getAttribute('data-ep'));
      var i = flat.findIndex(function (e) { return e.id === epId; });
      App.playEpisodes(series(), flat, i, !!(flat[i].progress && flat[i].progress.done));
    }
  };
  s.onKey = function (k) { if (k === KEY.YELLOW && d) { App.toggleWatchlist(d, function () { keepFocus(s.el, render); }); return true; } return false; };
  s.show = function () { load(); };
  return s;
}

/* =====================================================================
   HISTORIQUE
   ===================================================================== */
function HistoryScreen(initial) {
  var FILTERS = [['all', 'Tout'], ['progress', 'En cours'], ['done', 'Terminés'], ['movies', 'Films'], ['series', 'Séries']];
  var s = baseScreen('history', headerHTML('history') + pageHead(tr('Historique'), tr('Films et séries vus ou commencés')) +
    '<div class="page-top">' +
    '<div class="chips" data-group="chips" data-nav-down="grid"><div class="row">' + FILTERS.map(function (f) {
      return '<div class="chip focusable' + (f[0] === initial ? ' active' : '') + '" data-filter="' + f[0] + '" data-key="f:' + f[0] + '">' + tr(f[1]) + '</div>';
    }).join('') + '</div></div>' +
    '<div class="btn focusable" data-act="clear" style="height:56px;font-size:20px">' + ICON.trash + tr('Effacer') + '</div></div>' +
    '<div class="grid-wrap scroll-y" data-pad="80"><div class="grid" data-group="grid" data-nav-up="chips"></div></div>' +
    '<div class="state hidden"></div>' +
    '<div class="hints right"><span class="hint"><span class="key">OK</span>' + tr('Reprendre') + '</span>' +
    '<span class="hint"><span class="key red">' + tr('Rouge') + '</span>' + tr('Retirer') + '</span></div>');
  var filter = initial || 'all', items = [], grid = $('.grid', s.el), state = $('.state', s.el);
  function sub(it) {
    var where = it.kind === 'series' && it.season ? tr('S{s} · É{e}', { s: it.season, e: it.episode }) + ' · ' : (it.kind === 'movie' ? tr('Film · ') : '');
    var p = it.progress;
    return where + (p.done ? tr('terminé ') : (p.remaining ? tr('{d} restantes · ', { d: dur(p.remaining) }) : '')) + dayLabel(it.updated);
  }
  function load() {
    state.innerHTML = loadingHTML(); state.classList.remove('hidden');
    API.get('/api/history?filter=' + filter).then(function (d) {
      items = d.items; state.classList.add('hidden'); keepFocus(s.el, render);
    }).catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function render() {
    var week = nowSec() - 7 * 86400, html = '', lastGroup = null;
    items.forEach(function (it, i) {
      var g = tr(it.updated >= week ? 'Cette semaine' : 'Plus tôt');
      if (g !== lastGroup) { html += '<div class="grid-title">' + g + '</div>'; lastGroup = g; }
      html += posterHTML(it, i, sub(it)).replace('data-key="', 'data-key="h-');
    });
    grid.innerHTML = html;
    var f0 = grid.querySelector('.poster'); if (f0) f0.setAttribute('data-default', '');
    if (!items.length) { state.innerHTML = tr('Rien dans l’historique pour l’instant.'); state.classList.remove('hidden'); }
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load();
    if (act === 'back') return Router.back();
    if (act === 'clear') {
      return confirmDialog(tr('Effacer l’historique ?'), tr('Toute la progression de lecture sera supprimée. Les listes et favoris sont conservés.'), tr('Effacer'), function () {
        API.del('/api/history').then(function () { Toast.show(tr('Historique effacé')); load(); }).catch(function (e) { Toast.show(e.message); });
      });
    }
    if (n.hasAttribute('data-filter')) {
      filter = n.getAttribute('data-filter');
      $$('.chip', s.el).forEach(function (c) { c.classList.toggle('active', c === n); });
      return load();
    }
    if (act === 'open') {
      var it = items[Number(n.getAttribute('data-idx'))]; if (!it) return;
      if (it.kind === 'movie') App.playMovie(it, it.progress.done); else App.resumeSeries(it.id);
    }
  };
  s.onKey = function (k) {
    var n = Focus.current;
    if (k === KEY.RED && n && n.getAttribute('data-act') === 'open') {
      var it = items[Number(n.getAttribute('data-idx'))];
      API.del('/api/history?kind=' + it.kind + '&id=' + it.id).then(function () {
        Toast.show(tr('« {n} » retiré de l’historique', { n: it.name }));
        items.splice(items.indexOf(it), 1);
        render();
        if (!Focus.valid()) Focus.first();
      }).catch(function (e) { Toast.show(e.message); });
      return true;
    }
    return false;
  };
  s.show = function () { load(); };
  return s;
}

/* =====================================================================
   À REGARDER PLUS TARD
   ===================================================================== */
function WatchlistScreen(initial) {
  var FILTERS = [['all', 'Tout'], ['fav', 'Favoris'], ['movies', 'Films'], ['series', 'Séries']];
  var s = baseScreen('later', headerHTML('later') + pageHead(tr('Favoris'), tr('Vos favoris et les titres mis de côté')) +
    '<div class="page-top">' +
    '<div class="chips" data-group="chips" data-nav-down="grid"><div class="row">' + FILTERS.map(function (f) {
      return '<div class="chip focusable' + (f[0] === initial ? ' active' : '') + '" data-filter="' + f[0] + '" data-key="f:' + f[0] + '">' + tr(f[1]) + '</div>';
    }).join('') + '</div></div>' +
    '<div class="btn focusable" data-act="sort" style="height:56px;font-size:20px">' + ICON.sort + '<span id="sortlbl"></span></div></div>' +
    '<div class="grid-wrap scroll-y" data-pad="80"><div class="grid" data-group="grid" data-nav-up="chips"></div></div>' +
    '<div class="state hidden"></div>' +
    '<div class="hints right"><span class="hint"><span class="key">OK</span>' + tr('Ouvrir') + '</span>' +
    '<span class="hint"><span class="key yellow">' + tr('Jaune') + '</span>' + tr('Favori') + '</span>' +
    '<span class="hint"><span class="key red">' + tr('Rouge') + '</span>' + tr('Retirer') + '</span></div>');
  var filter = initial || 'all', sort = Store.get('laterSort', 'added'), items = [], grid = $('.grid', s.el), state = $('.state', s.el);
  function label() { $('#sortlbl', s.el).textContent = tr(sort === 'added' ? 'Date d’ajout' : 'Titre (A-Z)'); }
  function load() {
    label();
    state.innerHTML = loadingHTML(); state.classList.remove('hidden');
    API.get('/api/watchlist?filter=' + filter + '&sort=' + sort).then(function (d) {
      items = d.items; state.classList.add('hidden'); keepFocus(s.el, render);
    }).catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function render() {
    grid.innerHTML = items.map(function (it, i) {
      it.watchlist = true;
      return posterHTML(it, i, tr('{k} · ajouté {d}', { k: tr(it.kind === 'movie' ? 'Film' : 'Série'), d: dayLabel(it.added) }));
    }).join('');
    var f0 = grid.querySelector('.poster'); if (f0) f0.setAttribute('data-default', '');
    if (!items.length) {
      state.innerHTML = tr('Votre liste est vide. Sur une fiche, choisissez le signet ou appuyez sur la touche jaune.');
      state.classList.remove('hidden');
    }
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load();
    if (act === 'back') return Router.back();
    if (act === 'sort') { sort = sort === 'added' ? 'name' : 'added'; Store.set('laterSort', sort); return load(); }
    if (n.hasAttribute('data-filter')) {
      filter = n.getAttribute('data-filter');
      $$('.chip', s.el).forEach(function (c) { c.classList.toggle('active', c === n); });
      return load();
    }
    if (act === 'open') { var it = items[Number(n.getAttribute('data-idx'))]; if (it) App.open(it.kind, it.id); }
  };
  s.onKey = function (k) {
    var n = Focus.current;
    if (!n || n.getAttribute('data-act') !== 'open') return false;
    var it = items[Number(n.getAttribute('data-idx'))];
    if (k === KEY.YELLOW) { App.toggleFav(it, function () { if (filter === 'fav' && !it.fav) load(); else keepFocus(s.el, render); }); return true; }
    if (k === KEY.RED) {
      API.del('/api/watchlist?kind=' + it.kind + '&id=' + it.id).then(function () {
        Toast.show(tr('« {n} » retiré de la liste', { n: it.name })); load();
      }).catch(function (e) { Toast.show(e.message); });
      return true;
    }
    return false;
  };
  s.show = function () { load(); };
  return s;
}

/* =====================================================================
   BIBLIOTHÈQUE : votre sélection, rangée dans vos catégories
   ===================================================================== */
/* bonus du film (dossiers « Deleted Scenes », « Interviews »… ou fichiers « -featurette ») */
/* remix : distribution avec photos (TMDB) et qualité réelle des fichiers de la bibliothèque */
function initials(n) {
  return String(n || '').split(/\s+/).filter(Boolean).slice(0, 2).map(function (w) { return w.charAt(0).toUpperCase(); }).join('');
}
function castRowHTML(people, navUp) {
  return '<div class="cast scroll-x" data-group="cast" data-padx="56"' + (navUp ? ' data-nav-up="' + navUp + '"' : '') + '><div class="row">' +
    people.map(function (p, i) {
      return '<div class="pc focusable" data-key="pc:' + i + '"' + (i ? '' : ' data-default') + '><div class="ph" style="background:' + tint(i + 7) + '">' +
        '<span>' + esc(initials(p.name)) + '</span>' +
        (p.photo ? '<img loading="lazy" src="' + esc(API.img(p.photo)) + '" alt="" onerror="this.remove()">' : '') + '</div>' +
        '<div class="n">' + esc(p.name) + '</div>' + (p.role ? '<div class="r">' + esc(p.role) + '</div>' : '') + '</div>';
    }).join('') + '</div></div>';
}
/* remix : le même titre ailleurs (autre fournisseur, médiathèque) — pour passer à une meilleure copie */
function othersButtonHTML(m) {
  if (!m.others || !m.others.length) return '';
  return '<button class="btn focusable" data-act="others" data-key="others">' + tr('Sources') + '<span class="ver-n">' + m.others.length + '</span></button>';
}
function othersPanel(m) {
  // chaque copie : d'où elle vient, puis le nom de son bouquet (la qualité y est souvent écrite) et le titre
  var here = m.bouquet ? '<div class="here">' + tr('Cette copie : {b}', { b: m.bouquet }) + '</div>' : '';
  var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + tr('Aussi disponible') + '</div>' + here +
    '<div class="scroll-y" data-pad="40">' + m.others.map(function (o, i) {
      var sub = [o.quality, (o.tags || []).join(' ')].filter(Boolean).join(' · ');
      return '<div class="opt focusable" data-i="' + i + '"' + (i ? '' : ' data-default') + '><span>' +
        (o.local ? ICON.library || '' : srcBadge(o.src, 'inline')) + ' ' + esc(o.local ? tr('Médiathèque') : o.where) +
        (o.bouquet ? '<b class="bq"> · ' + esc(o.bouquet) + '</b>' : '') +
        '<small class="t2">' + esc(o.name + (sub ? ' · ' + sub : '')) + '</small></span>' + ICON.arrowRight + '</div>';
    }).join('') + '</div></div></div>') };
  placePopMenu($('.popmenu', ov.el), 'others');
  ov.onEnter = function (n) {
    var i = n.getAttribute('data-i'); if (i === null) return;
    var o = m.others[Number(i)];
    Router.closeOverlay(); App.open(o.kind, o.id);
  };
  Router.overlay(ov);
}
function castButtonHTML(m) {
  if (!m.people || !m.people.length) return '';
  return '<button class="btn focusable" data-act="cast" data-key="cast">' + tr('Distribution') + '<span class="ver-n">' + m.people.length + '</span></button>';
}
function castPanel(m) {
  var ov = { el: el('<div class="cast-back"><div class="cast-sheet"><div class="lbl">' + tr('Distribution') + '</div>' +
    castRowHTML(m.people) + '</div></div>') };
  ov.onEnter = function () {};
  Router.overlay(ov);
}
function qualityHTML(q) {
  if (!q || !q.label) return '';
  var info = [q.video, q.audio].filter(Boolean).join(' · ');
  return '<span class="qbadge q' + q.tier + '">' + esc(q.label) + '</span>' + (info ? '<span class="qinfo">' + esc(info) + '</span>' : '');
}
function extrasButtonHTML(m) {
  var n = (m.extras || []).filter(function (e) { return e.kind !== 'trailer' || e.id !== m.local_trailer; }).length;
  if (!n) return '';
  return '<button class="btn focusable" data-act="extras" data-key="extras">' + tr('Bonus') + '<span class="ver-n">' + n + '</span></button>';
}
var EXTRA_KIND = { trailer: 'Bande-annonce', sample: 'Extrait', featurette: 'Making-of', behindthescenes: 'Coulisses',
                   deleted: 'Scène coupée', interview: 'Interview', scene: 'Scène', short: 'Court métrage', extra: 'Bonus' };
/* remix : un petit menu qui s'ouvre sous le bouton de la fiche (ou au-dessus s'il manque de place) */
function placePopMenu(menu, act) {
  var anchor = (Router.screen() && $('[data-act="' + act + '"]', Router.screen().el)) || Focus.current;
  if (!anchor || !anchor.getBoundingClientRect) return;
  var r = anchor.getBoundingClientRect(), x = r.left / SCALE, y = r.bottom / SCALE + 12;
  if (!r.width) {      // bouton caché (barre du lecteur réduite) : en bas à droite, au-dessus des infos
    menu.style.right = '56px'; menu.style.bottom = '300px'; menu.style.maxHeight = '700px'; return;
  }
  var w = menu.classList.contains('tracks') ? 620 : 740;      // largeur du menu (voir app.css)
  menu.style.left = Math.round(Math.min(x, 1920 - w - 40)) + 'px';
  menu.style.top = Math.round(y) + 'px';
  menu.style.maxHeight = Math.round(1080 - y - 40) + 'px';
  if (1080 - y < 360) {
    menu.style.top = 'auto'; menu.style.bottom = Math.round(1080 - r.top / SCALE + 12) + 'px';
    menu.style.maxHeight = Math.round(r.top / SCALE - 52) + 'px';
  }
}
/* remix : tri des films et des séries du fournisseur — un petit menu sous le bouton */
var CAT_SORTS = [['recent', 'Ajout récent'], ['server', 'Ordre du serveur'], ['name', 'De A à Z'], ['name_desc', 'De Z à A'],
                 ['year', 'Année (récent d’abord)'], ['year_asc', 'Année (ancien d’abord)'], ['rating', 'Mieux notés']];
function sortMenu(cur, onPick, list, title, act, dot) {
  var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + tr(title || 'Trier') + '</div>' +
    '<div class="scroll-y" data-pad="40">' + (list || CAT_SORTS).map(function (x) {
      return '<div class="opt focusable' + (x[0] === cur ? ' on' : '') + '" data-v="' + esc(x[0]) + '"' + (x[0] === cur ? ' data-default' : '') + '>' +
        '<span>' + (dot ? dot(x[0]) : '') + esc(tr(x[1])) + '</span>' + (x[0] === cur ? ICON.check : '') + '</div>';
    }).join('') + '</div></div></div>') };
  placePopMenu($('.popmenu', ov.el), act || 'sort');
  ov.onEnter = function (n) {
    var v = n.getAttribute('data-v'); if (!v) return;
    Router.closeOverlay(); if (v !== cur) onPick(v);
  };
  Router.overlay(ov);
}
function extrasPanel(m) {
  var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + tr('Bonus') + '</div>' +
    '<div class="scroll-y" data-pad="40">' +
    m.extras.map(function (e, i) {
      var sub = [tr(EXTRA_KIND[e.kind] || 'Bonus'), e.duration ? dur(e.duration) : '',
                 e.playable ? '' : tr('Format non lu par le téléviseur')].filter(Boolean).join(' · ');
      return '<div class="opt focusable' + (e.playable ? '' : ' dim') + '" data-i="' + i + '"' + (i ? '' : ' data-default') + '>' +
        '<span>' + esc(tr(e.title)) + '<small class="t2">' + esc(sub) + '</small></span>' + ICON.play + '</div>';
    }).join('') + '</div></div></div>') };
  placePopMenu($('.popmenu', ov.el), 'extras');
  ov.onEnter = function (n) {
    var i = n.getAttribute('data-i');
    if (i === null) return;
    Router.closeOverlay();
    App.playExtra(m, m.extras[Number(i)]);
  };
  Router.overlay(ov);
}

/* film en plusieurs versions (4K, 1080p…) : le bouton de la fiche, et le choix */
/* note sur 10, une décimale (« 6,0 » ; « 6.0 » en anglais) */
function fmtRating(r) {
  var n = parseFloat(String(r).replace(',', '.'));
  if (!isFinite(n) || n <= 0) return '';
  return n.toFixed(1).replace('.', LANG === 'en' ? '.' : ',');
}
function versionButtonHTML(m) {
  if (!m.versions || m.versions.length < 2) return '';
  var v = m.versions.filter(function (x) { return x.id === m.version; })[0] || m.versions[0];
  return '<button class="btn focusable" data-act="version" data-key="version">' + esc(v.label) +
    '<span class="ver-n">' + tr('{n} versions', { n: m.versions.length }) + '</span></button>';
}
function versionPanel(m, onDone) {
  var auto = !m.version_pref;
  // ce que donnerait le choix automatique, avec la limite des réglages
  var lim = maxQuality(), ok = m.versions.filter(function (x) { return x.playable; });
  var under = ok.filter(function (x) { return !lim || x.tier <= lim; });
  var best = under[0] || ok.slice().sort(function (a, b) { return a.tier - b.tier; })[0] || m.versions[0];
  var go = function (file) {
    Router.closeOverlay();
    API.post('/api/movie/version', { id: m.id, file: file }).then(function () {
      Toast.show(file ? tr('Ce film démarrera dans cette version') : tr('Version automatique : la meilleure lisible'));
      if (onDone) onDone();
    }).catch(function (e) { Toast.show(e.message); });
  };
  // remix : un petit menu sous le bouton de la version, plus de panneau à droite
  var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + tr('Version qui démarre') + '</div>' +
    '<div class="scroll-y" data-pad="40">' +
    '<div class="opt focusable' + (auto ? ' sel' : '') + '" data-file="0"' + (auto ? ' data-default' : '') + '><span>' + tr('Automatique') +
    '<small class="t2">' + esc(qualityLabel(lim) + (best ? ' · ' + tr('ici {v}', { v: best.label }) : '')) + '</small></span>' + (auto ? ICON.check : '') + '</div>' +
    m.versions.map(function (v) {
      var on = v.id === m.version_pref;
      var sub = [(v.size ? (v.size >= 1e9 ? (v.size / 1e9).toFixed(1).replace('.', LANG === 'en' ? '.' : ',') + ' ' + tr('Go')
                                         : Math.max(1, Math.round(v.size / 1e6)) + ' ' + tr('Mo')) : ''),
                 v.playable ? '' : (v.note || tr('Format non lu par le téléviseur'))].filter(Boolean).join(' · ');
      return '<div class="opt focusable' + (on ? ' sel' : '') + (v.playable ? '' : ' dim') + '" data-file="' + v.id + '"' + (on ? ' data-default' : '') + '>' +
        '<span>' + esc(v.label) + (sub ? '<small class="t2">' + esc(sub) + '</small>' : '') + '</span>' + (on ? ICON.check : '') + '</div>';
    }).join('') + '</div></div></div>') };
  ov.onEnter = function (n) { var f = n.getAttribute('data-file'); if (f !== null) go(Number(f)); };
  placePopMenu($('.popmenu', ov.el), 'version');
  Router.overlay(ov);
}

function libButtonHTML(lib) {
  return '<button class="btn focusable' + (lib ? ' on' : '') + '" data-act="library" data-key="library">' + ICON.library +
    esc(lib ? lib.name : tr('Bibliothèque')) + '</button>';
}
/* sur une fiche : ajoute à la Bibliothèque (catégorie devinée), ou propose de la changer */
function libraryAction(kind, it, onDone) {
  if (!it.library) {
    API.post('/api/library/add', { kind: kind, id: it.id, lang: LANG }).then(function (r) {
      it.library = { cat: r.cat, name: r.name };
      Toast.show(tr('Ajouté à la Bibliothèque · {c}', { c: r.name }) + (r.created ? ' ' + tr('(nouvelle catégorie)') : ''), 3500);
      if (onDone) onDone();
    }).catch(function (e) { Toast.show(e.message); });
    return;
  }
  libraryPanel(kind, it, onDone);
}
/* panneau : choisir la catégorie, en créer une, ou retirer le titre */
function libraryPanel(kind, it, onDone) {
  API.get('/api/library?kind=' + kind + '&cat=-1').then(function (d) {
    var cur = it.library && it.library.cat;
    var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + tr('Catégorie dans la Bibliothèque') + '</div>' +
      '<div class="scroll-y" data-pad="40">' +
      d.cats.map(function (c) {
        return '<div class="opt focusable' + (c.id === cur ? ' sel' : '') + '" data-cat="' + c.id + '"' + (c.id === cur ? ' data-default' : '') +
          '><span>' + esc(c.name) + '</span>' + (c.id === cur ? ICON.check : '<span class="t" style="width:auto">' + c.count + '</span>') + '</div>';
      }).join('') +
      '<div class="opt focusable" data-act="new"><span>' + tr('Nouvelle catégorie…') + '</span></div>' +
      '<div class="opt focusable" data-act="remove" style="color:#FF9DA1"><span>' + tr('Retirer de la Bibliothèque') + '</span></div>' +
      '</div></div></div>') };
    // sur la fiche : sous le bouton « Bibliothèque » ; dans la Bibliothèque : sous l'affiche choisie
    placePopMenu($('.popmenu', ov.el), 'library');
    ov.onEnter = function (n) {
      var act = n.getAttribute('data-act'), cat = n.getAttribute('data-cat');
      if (cat) {
        Router.closeOverlay();
        API.post('/api/library/move', { kind: kind, id: it.id, cat: Number(cat) }).then(function (r) {
          it.library = r.library; Toast.show(tr('Rangé dans « {c} »', { c: r.library.name })); if (onDone) onDone();
        }).catch(function (e) { Toast.show(e.message); });
      } else if (act === 'remove') {
        Router.closeOverlay();
        API.post('/api/library/remove', { kind: kind, id: it.id }).then(function () {
          it.library = null; Toast.show(tr('Retiré de la Bibliothèque')); if (onDone) onDone();
        }).catch(function (e) { Toast.show(e.message); });
      } else if (act === 'new') {
        Router.closeOverlay();
        editDialog(tr('Nouvelle catégorie'), [{ id: 'name', label: tr('Nom'), value: '' }], function (v) {
          if (!v.name) return Promise.reject(new Error(tr('Donnez un nom à la catégorie.')));
          return API.post('/api/library/cats', { name: v.name }).then(function (r) {
            return API.post('/api/library/move', { kind: kind, id: it.id, cat: r.id });
          }).then(function (r) {
            it.library = r.library; Toast.show(tr('Rangé dans « {c} »', { c: r.library.name })); if (onDone) onDone();
          });
        });
      }
    };
    Router.overlay(ov);
  }).catch(function (e) { Toast.show(e.message); });
}

function LibraryScreen() {
  var s = baseScreen('library', headerHTML('library') + pageHead(tr('Bibliothèque'), tr('Votre sélection, rangée dans vos catégories')) +
    '<div class="pg-tools" data-group="tools" data-nav-down="chips"><div class="btn focusable" data-act="sort" data-key="sort">' +
    ICON.sort + '<span class="sortlbl"></span></div></div>' +
    '<div class="page-top"><div class="chips" data-group="chips" data-nav-down="grid" data-nav-up="tools"><div class="row"></div></div></div>' +
    '<div class="grid-wrap scroll-y" data-pad="80"><div class="grid" data-group="grid" data-nav-up="chips"></div></div>' +
    '<div class="state hidden"></div>' +
    '<div class="hints right"><span class="hint"><span class="key">OK</span>' + tr('Ouvrir') + '</span>' +
    '<span class="hint"><span class="key green">' + tr('Vert') + '</span>' + tr('Trier') + '</span>' +
    '<span class="hint"><span class="key yellow">' + tr('Jaune') + '</span>' + tr('Catégorie') + '</span>' +
    '<span class="hint"><span class="key blue">' + tr('Bleu') + '</span>' + tr('Renommer') + '</span>' +
    '<span class="hint"><span class="key red">' + tr('Rouge') + '</span>' + tr('Retirer') + '</span></div>');
  var chips = $('.chips .row', s.el), grid = $('.grid', s.el), state = $('.state', s.el);
  // films et séries ne se mélangent pas : on choisit l'un ou l'autre, puis le genre
  var kind = Store.get('libKind', 'movie') === 'series' ? 'series' : 'movie';
  var cat = Store.get('libCat', 0), cats = [], items = [], total = 0, first = true;
  // tri : ajout dans la Bibliothèque, date de sortie, ordre alphabétique — le bouton en haut à droite, comme Films et Séries
  var SORTS = [['added', 'Ajout récent'], ['year', 'Date de sortie'], ['name', 'De A à Z']];
  var sort = Store.get('libSort', 'added');
  if (!SORTS.some(function (x) { return x[0] === sort; })) sort = 'added';
  function sortLabel() { $('.sortlbl', s.el).textContent = tr(SORTS.filter(function (x) { return x[0] === sort; })[0][1]); }
  sortLabel();
  function load() {
    if (first) { state.innerHTML = loadingHTML(); state.classList.remove('hidden'); }
    API.get('/api/library?kind=' + kind + '&sort=' + sort + (cat ? '&cat=' + cat : '')).then(function (d) {
      // seuls les genres qui ont des titres de ce type
      cats = d.cats.filter(function (c) { return c.count > 0; }); items = d.items; total = d.total;
      if (cat && !cats.some(function (c) { return c.id === cat; })) { cat = 0; Store.set('libCat', 0); return load(); }
      state.classList.add('hidden');
      keepFocus(s.el, render);
      if (first && items.length) Focus.first(grid);
      first = false;
    }).catch(function (e) { state.innerHTML = errorHTML(e.message); state.classList.remove('hidden'); Focus.first(state); });
  }
  function render() {
    chips.innerHTML = [['movie', 'Films'], ['series', 'Séries']].map(function (k) {
      return '<div class="chip kind focusable' + (k[0] === kind ? ' active' : '') + '" data-kind="' + k[0] + '" data-key="lk:' + k[0] + '">' +
        tr(k[1]) + '</div>';
    }).join('') +
    '<span class="chip-sep"></span>' +
    [{ id: 0, name: tr('Tout'), count: total }].concat(cats).map(function (c) {
      return '<div class="chip focusable' + (c.id === cat ? ' active' : '') + '" data-cat="' + c.id + '" data-key="lc:' + c.id + '">' +
        esc(c.name) + ' <span class="chip-n">' + c.count + '</span></div>';
    }).join('');
    grid.innerHTML = items.map(function (it, i) {
      var c = cats.filter(function (x) { return x.id === it.lib_cat; })[0];
      return posterHTML(it, i, cat ? '' : (c ? c.name : ''));
    }).join('');
    if (!items.length) {
      state.innerHTML = tr(total ? 'Rien dans cette catégorie.' : (kind === 'series'
        ? 'Aucune série dans votre Bibliothèque. Sur la fiche d’une série, choisissez « Bibliothèque ».'
        : 'Aucun film dans votre Bibliothèque. Sur la fiche d’un film, choisissez « Bibliothèque ».'));
      state.classList.remove('hidden');
    } else state.classList.add('hidden');
  }
  function current(n) { return n && n.getAttribute('data-act') === 'open' ? items[Number(n.getAttribute('data-idx'))] : null; }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'retry') return load();
    if (n.hasAttribute('data-kind')) {
      kind = n.getAttribute('data-kind'); Store.set('libKind', kind); cat = 0; Store.set('libCat', 0); return load();
    }
    if (act === 'sort') return sortMenu(sort, function (v) { sort = v; Store.set('libSort', v); sortLabel(); load(); }, SORTS);
    if (n.classList.contains('chip')) { cat = Number(n.getAttribute('data-cat')); Store.set('libCat', cat); return load(); }
    var it = current(n); if (it) App.open(it.kind, it.id);
  };
  s.onKey = function (k) {
    var n = Focus.current, it = current(n);
    if (k === KEY.GREEN) { s.onEnter($('[data-act="sort"]', s.el)); return true; }
    if (k === KEY.YELLOW && it) {
      it.library = { cat: it.lib_cat };
      libraryPanel(it.kind, it, load);
      return true;
    }
    if (k === KEY.RED && it) {
      API.post('/api/library/remove', { kind: it.kind, id: it.id }).then(function () {
        Toast.show(tr('« {n} » retiré de la Bibliothèque', { n: it.name })); load();
      }).catch(function (e) { Toast.show(e.message); });
      return true;
    }
    if (k === KEY.BLUE && n && n.classList.contains('chip') && Number(n.getAttribute('data-cat'))) {
      var c = cats.filter(function (x) { return x.id === Number(n.getAttribute('data-cat')); })[0];
      editDialog(tr('Renommer la catégorie'), [{ id: 'name', label: tr('Nom'), value: c.name }], function (v) {
        return API.post('/api/library/cats/rename', { id: c.id, name: v.name }).then(function () { Toast.show(tr('Catégorie renommée')); load(); });
      });
      return true;
    }
    return false;
  };
  s.show = function (returning) { load(); };
  return s;
}

/* =====================================================================
   RECHERCHE
   ===================================================================== */
function SearchScreen() {
  var s = baseScreen('search', headerHTML('search') + pageHead(tr('Recherche'), tr('Chaînes, films et séries')) +
    '<div class="search-box"><input class="input focusable" id="q" data-default placeholder="' + tr('Chaîne, film ou série…') + '" autocomplete="off" spellcheck="false" style="width:100%"></div>' +
    '<div class="search-results scroll-y" data-pad="60"><div class="inner"></div></div>');
  var input = $('#q', s.el), out = $('.search-results .inner', s.el), res = null, my = 0;
  var run = debounce(function () {
    var q = input.value.trim();
    if (q.length < 2) { out.innerHTML = '<div class="state" style="position:static;margin-top:80px">' + tr('Tapez au moins deux lettres. Les accents ne comptent pas.') + '</div>'; return; }
    var id = ++my;
    API.get('/api/search?q=' + encodeURIComponent(q)).then(function (d) {
      if (id !== my) return;
      res = d;
      var html = '';
      if (d.live.length) html += '<div class="section"><h2>' + tr('Chaînes') + '</h2><div class="strip" data-group="s-live"><div class="row">' + d.live.map(chCardHTML).join('') + '</div></div></div>';
      if (d.vod.length) html += '<div class="section"><h2>' + tr('Films') + '</h2><div class="strip" data-group="s-vod"><div class="row">' + d.vod.map(function (it, i) { return posterHTML(it, i); }).join('') + '</div></div></div>';
      if (d.series.length) html += '<div class="section"><h2>' + tr('Séries') + '</h2><div class="strip" data-group="s-series"><div class="row">' + d.series.map(function (it, i) { return posterHTML(it, i); }).join('') + '</div></div></div>';
      out.innerHTML = html || '<div class="state" style="position:static;margin-top:80px">' + tr('Aucun résultat pour « {q} ».', { q: esc(q) }) + '</div>';
    }).catch(function (e) { out.innerHTML = '<div class="state" style="position:static;margin-top:80px">' + esc(e.message) + '</div>'; });
  }, 450);
  input.addEventListener('input', run);
  s.onEnter = function (n) {
    if (n === input) { input.focus(); return; }
    var idx = Number(n.getAttribute('data-idx')), g = n.closest('[data-group]').getAttribute('data-group');
    if (g === 's-live') App.playLive(res.live, idx);
    else if (g === 's-vod') App.open('movie', res.vod[idx].id);
    else if (g === 's-series') App.open('series', res.series[idx].id);
  };
  s.onKey = function (k) {
    var n = Focus.current;
    if (k === KEY.INFO && n && n.getAttribute('data-act') === 'channel') {
      App.open('channel', res.live[Number(n.getAttribute('data-idx'))].id); return true;
    }
    return false;
  };
  s.show = function (returning) { if (!returning) run(); };
  return s;
}

/* =====================================================================
   RÉGLAGES
   ===================================================================== */
/* =====================================================================
   TÉLÉCHARGEMENTS ET ENREGISTREMENTS (tout se passe sur le serveur)
   ===================================================================== */
var DL_STATE = { attente: 'En attente', encours: 'En cours', pause: 'En pause', fini: 'Terminé', erreur: 'Erreur', annule: 'Annulé',
  prevu: 'Programmé', recupere: 'Récupération du replay', manque: 'Manqué', range: 'Rangement…', tete: 'Récupération du début' };
/* avancement d'un enregistrement : en direct d'après l'heure (marges comprises), depuis le replay d'après la durée reçue */
function recProgress(r, now) {
  var total = Math.max(1, r.end - r.begin), from = 0, pct = 0, left = 0;
  if (r.state === 'encours') {
    from = r.began > r.begin ? Math.min(100, (r.began - r.begin) * 100 / total) : 0;   // début manqué
    pct = Math.min(100, Math.max(0, (now - r.begin) * 100 / total));
    left = Math.max(0, r.end - now);
  } else if (r.state === 'recupere') {
    pct = Math.min(100, r.secs * 100 / total);
  } else return null;
  return { from: from, pct: pct, left: left };
}
function recBarHTML(pr) {
  return '<div class="bar dlbar recbar"><b style="width:' + pr.from.toFixed(1) + '%"></b><i style="left:' + pr.from.toFixed(1) + '%;width:' +
    Math.max(0, pr.pct - pr.from).toFixed(1) + '%"></i></div>';
}
function recRowHTML(r) {
  var when = dayLabel(r.start) + ' ' + hhmm(r.start) + ' – ' + hhmm(r.stop);
  var bits = [tr(DL_STATE[r.state] || r.state), r.mode === 'replay' ? tr('depuis le replay') : tr('en direct')];
  var pr = recProgress(r, nowSec());
  if (pr && r.state === 'encours') bits.push(tr('fin à {h}', { h: hhmm(r.end) }), tr('encore {d}', { d: dur(pr.left) }));
  if (pr && r.state === 'recupere') bits.push(Math.round(pr.pct) + ' %');
  if (r.size && r.state !== 'prevu') bits.push(fmtSize(r.size));
  if (r.error) bits.push(r.error);
  return '<div class="set-row focusable dlrow st-' + r.state + '" data-rec="' + r.id + '" data-key="r:' + r.id + '"><div>' +
    ICON.rec + ' ' + esc(r.title) + '<small>' + esc(r.chan_name + ' · ' + when + ' · ' + bits.filter(Boolean).join(' · ')) + '</small>' +
    (pr ? recBarHTML(pr) : '') + '</div></div>';
}

function DownloadsScreen() {
  var s = baseScreen('downloads', headerHTML('downloads') +
    pageHead(tr('Téléchargements'), tr('Sur le serveur, jamais sur le téléviseur')) +
    '<div class="settings dlbox scroll-y" data-group="set" data-pad="80"></div>' +
    '<div class="hints right"><span class="hint"><span class="key">OK</span>' + tr('Choix') + '</span></div>');
  var box = $('.dlbox', s.el), data = { jobs: [], recordings: [] }, timer = null;
  function bar(done, size) {
    var pct = size ? Math.min(100, Math.round(done * 100 / size)) : 0;
    return '<div class="bar dlbar"><i style="width:' + pct + '%;background:var(--accent)"></i></div>';
  }
  function jobRow(j) {
    var pct = j.size ? Math.min(100, Math.floor(j.done * 100 / j.size)) : 0;
    var bits = [tr(DL_STATE[j.state] || j.state)];
    if (j.watch && j.state === 'fini') bits = [tr('À trier')];
    if (j.state === 'encours') bits.push(pct + ' %', fmtSize(j.done) + (j.size ? ' / ' + fmtSize(j.size) : ''), j.speed ? fmtSize(j.speed) + '/s' : '');
    else if (j.size) bits.push(fmtSize(j.size));
    if (j.reason && j.state === 'attente') bits.push(tr(j.reason));
    if (j.error) bits.push(j.error);
    if (j.watch && j.days_left != null) bits.push(tr(j.days_left > 1 ? 'effacé dans {n} jours' : 'effacé dans {n} jour', { n: j.days_left }));
    if (j.provider && j.state !== 'fini') bits.push(j.provider);
    return '<div class="set-row focusable dlrow st-' + j.state + '" data-job="' + j.id + '" data-key="j:' + j.id + '"><div>' +
      (j.watch ? ICON.play : ICON.download) + ' ' + esc(j.title) +
      '<small>' + esc(bits.filter(Boolean).join(' · ')) + '</small>' +
      (j.state === 'encours' || j.state === 'attente' && j.done ? bar(j.done, j.size) : '') + '</div></div>';
  }
  function render() {
    var h = '';
    if (data.problem) h += '<div class="dl-warn">' + esc(tr('Dossier des téléchargements : {e}', { e: tr(data.problem) })) + '<br>' +
      esc(tr('À régler dans la page web : Configuration › Stockage.')) + '</div>';
    var sort = data.jobs.filter(function (j) { return j.watch && (j.keep === '' || j.keep === 'trier') && j.state !== 'annule'; });
    if (sort.length) h += '<div class="set-title">' + tr('À trier') + (data.window ? '' : '') + '</div>' + sort.map(jobRow).join('');
    var jobs = data.jobs.filter(function (j) { return sort.indexOf(j) < 0; });
    h += '<div class="set-title">' + tr('Téléchargements') + (data.window ? '<span class="set-sub">' + esc(tr('plage horaire {w}', { w: data.window })) + '</span>' : '') + '</div>' +
      (jobs.length ? jobs.map(jobRow).join('') :
        '<div class="dl-empty">' + tr('Aucun téléchargement. Dans la fiche d’un film ou d’une série : « Télécharger ».') + '</div>');
    box.innerHTML = h;
    var f = box.querySelector('.focusable'); if (f) f.setAttribute('data-default', '');
  }
  function load(first) {
    API.get('/api/downloads').then(function (d) {
      data = { jobs: d.jobs, problem: d.problem, window: d.window, recordings: [] };
      if (Router.screen() === s && !Router.overlays.length) keepFocus(s.el, render); else if (first) render();
    }).catch(function (e) { box.innerHTML = errorHTML(e.message); });
  }
  function menu(title, opts, onPick) {
    var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + esc(title) + '</div>' +
      opts.map(function (o, i) { return '<div class="opt focusable" data-v="' + o[0] + '"' + (i ? '' : ' data-default') + '><span>' + esc(tr(o[1])) + '</span></div>'; }).join('') +
      '</div></div>') };
    placePopMenu($('.popmenu', ov.el), '__none__');
    ov.onEnter = function (n) { var v = n.getAttribute('data-v'); Router.closeOverlay(); if (v) onPick(v); };
    Router.overlay(ov);
  }
  s.onEnter = function (n) {
    var jid = n.getAttribute('data-job'), rid = n.getAttribute('data-rec');
    if (jid) {
      var j = data.jobs.filter(function (x) { return String(x.id) === jid; })[0]; if (!j) return;
      var o = [];
      if (j.watch && j.state !== 'annule') {
        o.push(['watch', 'Regarder']);
        if (j.keep !== 'garder') o.push(['keep', 'Garder dans ma bibliothèque']);
        o.push(['discard', 'Supprimer']);
      }
      if (j.state === 'attente' && !j.force) o.push(['now', 'Lancer maintenant']);
      if (j.state === 'attente' || j.state === 'encours') o.push(['pause', 'Mettre en pause']);
      if (j.state === 'pause' || j.state === 'erreur') o.push(['resume', 'Reprendre']);
      if (!j.watch && j.state !== 'fini' && j.state !== 'annule') o.push(['cancel', 'Annuler']);
      if (!j.watch && (j.state === 'fini' || j.state === 'annule' || j.state === 'erreur')) o.push(['remove', 'Retirer de la liste']);
      return o.length && menu(j.title, o, function (v) {
        if (v === 'watch') {
          return watchAndKeep({ kind: j.kind, id: j.ref, series: j.series, ext: j.ext }, function (k) {
            if (j.kind === 'movie') Router.push(PlayerScreen({ mode: 'movie', item: { id: j.ref, name: j.title }, keep: k }));
            else Router.push(PlayerScreen({ mode: 'episode', series: { id: j.series, name: j.title }, index: 0, keep: k,
              episodes: [{ id: j.ref, season: j.season, episode: j.episode, ext: j.ext, title: j.title }] }));
          });
        }
        API.post('/api/downloads/action', { id: j.id, action: v }).then(function () { load(); }).catch(function (e) { Toast.show(e.message); });
      });
    }
    if (rid) {
      var r = data.recordings.filter(function (x) { return String(x.id) === rid; })[0]; if (!r) return;
      var ro = [];
      if (r.state === 'encours') ro.push(['watch', 'Regarder']);
      if (r.state === 'prevu' || r.state === 'attente' || r.state === 'recupere') ro.push(['cancel', 'Annuler l’enregistrement']);
      if (r.state === 'encours') ro.push(['cancel', 'Arrêter (garder ce qui est enregistré)']);
      if (['erreur', 'annule', 'manque'].indexOf(r.state) >= 0) ro.push(['remove', 'Retirer de la liste']);
      return ro.length && menu(r.title, ro, function (v) {
        if (v === 'watch') return App.playRecording(r.id);
        API.post('/api/recordings/action', { id: r.id, action: v }).then(function () { load(); }).catch(function (e) { Toast.show(e.message); });
      });
    }
  };
  box.innerHTML = loadingHTML();
  load(true);
  timer = setInterval(function () {
    if (!document.body.contains(s.el)) return clearInterval(timer);      // écran quitté
    if (Router.screen() === s) load();
  }, 3000);
  return s;
}

/* ===== Enregistrements : ce qui a été enregistré, par chaîne et par date ===== */
function RecordingsScreen() {
  var s = baseScreen('recordings', headerHTML('recordings') +
    pageHead(tr('Enregistrements'), tr('Émissions enregistrées sur le serveur')) +
    '<div class="page-top"><div class="chips" data-group="chips" data-nav-down="recs"><div class="row"></div></div></div>' +
    '<div class="reclist scroll-y" data-group="recs" data-nav-up="chips" data-pad="80"></div>' +
    '<div class="hints right"><span class="hint"><span class="key">OK</span>' + tr('Choix') + '</span>' +
    '<span class="hint"><span class="key red">' + tr('Rouge') + '</span>' + tr('Supprimer') + '</span></div>');
  var list = $('.reclist', s.el), chips = $('.chips .row', s.el), items = [], chan = 0, sched = [];
  function chipsHTML() {
    var seen = {}, out = [[0, tr('Toutes')]];
    items.forEach(function (r) { if (!seen[r.chan]) { seen[r.chan] = 1; out.push([r.chan, r.chan_name]); } });
    return out.map(function (c) {
      return '<div class="chip focusable' + (c[0] === chan ? ' active' : '') + '" data-chan="' + c[0] + '" data-key="c:' + c[0] + '">' + esc(c[1]) + '</div>';
    }).join('');
  }
  function row(r) {
    var length = r.stop - r.start, total = Math.max(1, r.end - r.begin);
    var meta = [r.chan_name, dayLabel(r.start) + ' ' + hhmm(r.start), dur(length)];
    if (r.state === 'encours') meta.push(tr('Enregistrement en cours'));
    else if (r.seen) meta.push(tr('vu'));
    else if (r.pos > 30) meta.push(tr('{d} restantes', { d: dur(Math.max(0, total - r.pos)) }));
    var pr = r.state === 'encours' ? recProgress(r, nowSec()) : null;
    var pct = !pr && !r.seen && r.pos ? Math.min(100, r.pos * 100 / total) : 0;
    return '<div class="recrow focusable' + (r.state === 'encours' ? ' live' : '') + '" data-rec="' + r.id + '" data-key="rec:' + r.id + '">' +
      '<div class="rr-art">' + (r.image ? '<img src="' + esc(API.img(r.image)) + '" alt="" onerror="this.remove()">' : '') +
      logoHTML({ id: r.chan, name: r.chan_name, logo: r.logo }, 'rr-logo') +
      (r.state === 'encours' ? '<span class="bdg red">● ' + tr('EN COURS') + '</span>' : '') + '</div>' +
      '<div class="rr-txt"><div class="rr-t">' + esc(r.title) + '</div><div class="rr-m">' + esc(meta.join(' · ')) + '</div>' +
      (r.desc ? '<div class="rr-d">' + esc(r.desc) + '</div>' : '') +
      (pr ? recBarHTML(pr) : pct ? '<div class="bar dlbar"><i style="width:' + pct.toFixed(1) + '%"></i></div>' : '') + '</div></div>';
  }
  function render() {
    chips.innerHTML = chipsHTML();
    var shown = items.filter(function (r) { return !chan || r.chan === chan; });
    var h = '', last = null;
    var plan = sched.filter(function (r) { return (!chan || r.chan === chan) && ['prevu', 'attente', 'recupere', 'tete', 'range', 'erreur', 'manque'].indexOf(r.state) >= 0; });
    if (plan.length) h += '<div class="set-title">' + tr('Programmés') + '</div>' + plan.map(recRowHTML).join('');
    shown.forEach(function (r) {
      var d = dayLabel(r.start);
      if (d !== last) { h += '<div class="set-title">' + esc(d) + '</div>'; last = d; }
      h += row(r);
    });
    list.innerHTML = h || '<div class="dl-empty">' + tr('Aucun enregistrement. Dans le guide, choisissez un programme puis « Enregistrer » ; pour une émission passée, « Récupérer ».') + '</div>';
    var f = list.querySelector('.focusable'); if (f) f.setAttribute('data-default', '');
  }
  function load() {
    Promise.all([API.get('/api/recordings/library'), API.get('/api/recordings')]).then(function (r) {
      items = r[0].recordings; sched = r[1].recordings;
      if (!Router.overlays.length) keepFocus(s.el, render);
    }).catch(function (e) { list.innerHTML = errorHTML(e.message); });
  }
  var timer = setInterval(function () {
    if (!document.body.contains(s.el)) return clearInterval(timer);
    if (Router.screen() === s && sched.some(function (r) { return r.state !== 'fini'; })) load();
  }, 5000);
  function find(n) { var id = Number(n.getAttribute('data-rec')); return items.filter(function (r) { return r.id === id; })[0]; }
  function del(r) {
    confirmDialog(tr('Supprimer « {t} » ?', { t: r.title }), tr('Le fichier est effacé du serveur (NAS).'), tr('Supprimer'), function () {
      API.post('/api/recordings/action', { id: r.id, action: 'delete' }).then(load).catch(function (e) { Toast.show(e.message); });
    });
  }
  s.onEnter = function (n) {
    if (n.hasAttribute('data-chan')) { chan = Number(n.getAttribute('data-chan')); return keepFocus(s.el, render); }
    if (n.classList.contains('dlrow')) {                // programmé, récupération, rangement…
      var x = sched.filter(function (y) { return String(y.id) === n.getAttribute('data-rec'); })[0]; if (!x) return;
      var xo = [];
      if (x.state === 'prevu' || x.state === 'attente' || x.state === 'recupere' || x.state === 'tete') xo.push(['cancel', 'Annuler l’enregistrement']);
      if (['erreur', 'annule', 'manque'].indexOf(x.state) >= 0) xo.push(['remove', 'Retirer de la liste']);
      if (!xo.length) return;
      var xv = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + esc(x.title) + '</div>' +
        xo.map(function (z, i) { return '<div class="opt focusable" data-v="' + z[0] + '"' + (i ? '' : ' data-default') + '><span>' + esc(tr(z[1])) + '</span></div>'; }).join('') +
        '</div></div>') };
      placePopMenu($('.popmenu', xv.el), '__none__');
      xv.onEnter = function (m) {
        var v = m.getAttribute('data-v'); Router.closeOverlay();
        if (v) API.post('/api/recordings/action', { id: x.id, action: v }).then(load).catch(function (e) { Toast.show(e.message); });
      };
      return Router.overlay(xv);
    }
    var r = find(n); if (!r) return;
    var o = [];
    if (r.state === 'encours') o.push(['start', 'Regarder depuis le début']);
    else {
      if (r.pos > 30 && !r.seen) o.push(['resume', 'Reprendre']);
      o.push(['start', r.pos > 30 && !r.seen ? 'Depuis le début' : 'Regarder']);
      o.push([r.seen ? 'unseen' : 'seen', r.seen ? 'Marquer comme non vu' : 'Marquer comme vu']);
      o.push(['delete', 'Supprimer']);
    }
    var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + esc(r.title) + '</div>' +
      o.map(function (x, i) { return '<div class="opt focusable" data-v="' + x[0] + '"' + (i ? '' : ' data-default') + '><span>' + esc(tr(x[1])) + '</span></div>'; }).join('') +
      '</div></div>') };
    placePopMenu($('.popmenu', ov.el), '__none__');
    ov.onEnter = function (m) {
      var v = m.getAttribute('data-v'); Router.closeOverlay();
      if (v === 'resume') return Router.push(PlayerScreen({ mode: 'rec', item: r }));
      if (v === 'start') return Router.push(PlayerScreen({ mode: 'rec', item: r, fromStart: true }));
      if (v === 'delete') return del(r);
      if (v === 'seen' || v === 'unseen') API.post('/api/recordings/action', { id: r.id, action: v }).then(load);
    };
    Router.overlay(ov);
  };
  s.onKey = function (k) {
    if (k === KEY.RED && Focus.current && Focus.current.hasAttribute('data-rec')) {
      var r = find(Focus.current); if (r && r.state !== 'encours') del(r);
      return true;
    }
    return false;
  };
  s.show = function () { load(); };
  list.innerHTML = loadingHTML();
  return s;
}

/* bouton « Télécharger » des fiches : la taille d'abord, puis la confirmation, dans un petit menu */
function downloadMenu(kind, item, seasons, keep) {
  var q = kind === 'movie' ? 'kind=movie&id=' + item.id : 'kind=series&id=' + item.id;
  Toast.show(tr('Calcul de la taille…'));
  var asks = [API.get('/api/downloads/estimate?' + q)];
  (seasons || []).forEach(function (sn) { asks.push(API.get('/api/downloads/estimate?kind=season&id=' + item.id + '&season=' + sn)); });
  Promise.all(asks).then(function (r) {
    Toast.hide && Toast.hide();
    if (!r[0].ready) return Toast.show(tr('Dossier des téléchargements : {e}', { e: tr(r[0].problem) }) + ' — ' + tr('Configuration › Stockage, dans la page web'));
    var size = function (e) { return e.size ? (e.estimated ? '≈ ' : '') + fmtSize(e.size) : tr('taille inconnue'); };
    var opts = [];
    if (keep) opts.push(['keep', keep.label]);
    if (kind === 'movie') opts.push(['all', tr('Télécharger le film') + ' · ' + size(r[0])]);
    else {
      (seasons || []).forEach(function (sn, i) {
        var e = r[i + 1];
        opts.push(['s' + sn, tr('Saison {n}', { n: sn }) + ' · ' + tr('{n} épisodes', { n: e.count }) + ' · ' + size(e)]);
      });
      opts.push(['all', tr('Toute la série') + ' · ' + tr('{n} épisodes', { n: r[0].count }) + ' · ' + size(r[0])]);
    }
    var foot = '<div class="here">' + esc(tr('Place libre : {s}', { s: fmtSize(r[0].free) || '?' })) + '</div>';
    var ov = { el: el('<div class="pop-back"><div class="popmenu"><div class="lbl">' + tr('Télécharger sur le serveur') + '</div>' + foot +
      '<div class="scroll-y" data-pad="40">' + opts.map(function (o, i) {
        return '<div class="opt focusable" data-v="' + o[0] + '"' + (i ? '' : ' data-default') + '><span>' + esc(o[1]) + '</span>' + ICON.download + '</div>';
      }).join('') + '</div></div></div>') };
    placePopMenu($('.popmenu', ov.el), 'download');
    ov.onEnter = function (n) {
      var v = n.getAttribute('data-v'); if (!v) return;
      Router.closeOverlay();
      if (v === 'keep') return keep.go();
      var body = kind === 'movie' ? { kind: 'movie', id: item.id } :
        v === 'all' ? { kind: 'series', id: item.id } : { kind: 'season', id: item.id, season: Number(v.slice(1)) };
      API.post('/api/downloads/add', body).then(function (d) {
        Toast.show(tr('{n} téléchargement(s) ajouté(s) — voir Téléchargements', { n: d.added }));
      }).catch(function (e) { Toast.show(e.message); });
    };
    Router.overlay(ov);
  }).catch(function (e) { Toast.show(e.message); });
}

/* boutons d'enregistrement d'une fiche de programme :
   à venir → « Enregistrer » (en direct) et, si la chaîne a du replay, « Récupérer après la diffusion » ;
   passé (encore dans le replay) → « Récupérer » */
function recActionsHTML(ch, p, first, bare) {
  var t = nowSec(), out = '';
  var btn = function (mode, label, icon, primary) {
    var b = '<div class="btn' + (primary ? ' primary' : '') + ' focusable" data-act="pd-rec" data-mode="' + mode + '" data-key="pd-rec-' + mode + '"' +
      (first ? ' data-default' : '') + '>' + icon + label + '</div>';
    first = false;
    return b;
  };
  if (p.stop > t) {
    out += btn('direct', trRec(), ICON.rec, !bare);
    if (ch.archive) out += btn('replay', tr('Récupérer après la diffusion'), ICON.download);
  } else if (ch.archive && (!ch.archive_days || p.start > t - ch.archive_days * 86400)) {
    out += btn('replay', tr('Récupérer'), ICON.download, !bare);
  }
  return out && !bare ? '<div class="pd-actions">' + out + '</div>' : out;
}
function recordProgram(ch, p, done, mode) {
  API.post('/api/recordings/add', { chan: ch.id, start: p.start, stop: p.stop, title: p.title, mode: mode || 'auto' }).then(function (d) {
    Toast.show(d.already ? tr('Déjà programmé') : d.past ? tr('Récupération lancée : voir Enregistrements') :
      d.mode === 'replay' ? tr('Programmé : récupéré depuis le replay après la diffusion') : tr('Programmé : enregistré en direct sur le serveur'));
    if (done) done();
  }).catch(function (e) { Toast.show(e.message); });
}

/* « Regarder et garder » : le serveur télécharge, la TV lit depuis le serveur pendant ce temps */
function watchAndKeep(body, go) {
  Toast.show(tr('Préparation…'), 1500);
  API.post('/api/keep', body).then(function (k) {
    go({ job: k.job, url: k.url, start: k.start, ref: body.id, title: k.title, kept: k.kept });
  }).catch(function (e) { Toast.show(e.message); });
}
/* après la lecture : garder (rangé dans la bibliothèque), supprimer, ou plus tard (« À trier », 30 jours) */
function keepDecision(k) {
  var jobs = k.jobs || [k.job];
  if (!jobs.length) return;
  var many = jobs.length > 1;
  var opts = [['keep', many ? 'Les garder dans ma bibliothèque' : 'Garder dans ma bibliothèque'], ['discard', many ? 'Les supprimer' : 'Supprimer'],
    ['later', 'Plus tard (À trier, effacé dans 30 jours)']];
  var ov = { el: el('<div class="pop-back"><div class="popmenu keepask"><div class="lbl">' + esc(many ? tr('{n} épisodes', { n: jobs.length }) : k.title || tr('Ce film')) + '</div>' +
    '<div class="here">' + esc(tr(many ? 'Les garder sur le serveur ?' : 'Le garder sur le serveur ?')) + '</div>' +
    opts.map(function (o, i) { return '<div class="opt focusable" data-v="' + o[0] + '"' + (i ? '' : ' data-default') + '><span>' + esc(tr(o[1])) + '</span></div>'; }).join('') +
    '</div></div>') };
  placePopMenu($('.popmenu', ov.el), '__none__');
  var decide = function (v) {
    Promise.all(jobs.map(function (j) { return API.post('/api/downloads/action', { id: j, action: v }); })).then(function () {
      Toast.show(tr(v === 'keep' ? 'Gardé : rangé dans votre bibliothèque' : v === 'discard' ? 'Supprimé' : 'Dans « À trier » (Téléchargés)'));
    }).catch(function (e) { Toast.show(e.message, 6000); });
  };
  var picked = false;
  ov.onEnter = function (n) { var v = n.getAttribute('data-v'); if (!v) return; picked = true; Router.closeOverlay(); decide(v); };
  ov.onClose = function () { if (!picked) decide('later'); };          // Retour : on décidera plus tard
  Router.overlay(ov);
}

function SettingsScreen() {
  var s = baseScreen('settings', headerHTML('settings') +
    pageHead(tr('Réglages'), 'Luciole ' + VERSION) + '<div class="settings scroll-y" data-group="set" data-pad="80"></div>');
  var box = $('.settings', s.el), st = null, subs = [], lockOn = false, liveCats = [];
  /* une ligne par abonnement : état, échéance, connexions */
  function subsHTML() {
    return subs.map(function (p) {
      var a = p.account, bits = [], cls = '';
      if (!a) bits.push(tr('pas encore de réponse du fournisseur'));
      else {
        bits.push((a.status || '').toLowerCase() === 'active' ? tr('actif') : (a.status || '?'));
        if (a.expires) {
          bits.push(tr('expire le {d}', { d: dateLong(a.expires) }));
          cls = a.days_left <= 7 ? ' d-bad' : (a.days_left <= 30 ? ' d-warn' : ' d-ok');   // pas .warn : déjà une boîte d'avertissement
        }
        if (a.max_connections) bits.push(tr('{a}/{m} connexions', { a: a.active_cons || 0, m: a.max_connections }));
      }
      // remix 133 : jauge sur 30 jours, couleur du thème puis orange puis rouge (comme la page web)
      var bar = a && a.expires ? '<i class="sub-bar' + cls + '"><b style="width:' +
        Math.max(3, Math.min(100, a.days_left / 30 * 100)) + '%"></b></i>' : '';
      var days = a && a.expires ? '<span class="days' + cls + '">' + tr(a.days_left > 1 ? '{n} jours' : '{n} jour', { n: a.days_left }) + '</span>' : '';
      return '<div class="set-row focusable" data-act="sub" data-key="sub:' + p.src + '"><div style="display:flex;align-items:center;gap:16px">' +
        '<span class="srcb big" style="background:' + esc(p.color) + '">' + esc(p.letter) + '</span><div>' + esc(p.name) +
        '<small>' + esc(bits.join(' · ')) + '</small>' + bar + '</div></div>' + days + '</div>';
    }).join('');
  }
  function render() {
    var prev = Store.get('preview', true), theme = Store.get('theme', 'luciole'), lo = Local.on;
    var when = st && st.catalog_sync ? dayLabel(st.catalog_sync) + ' ' + tr('à') + ' ' + hhmm(st.catalog_sync) : tr('jamais');
    box.innerHTML =
      // remix 109 : avec ou sans serveur
      (lo ? '<div class="set-row focusable" data-default data-act="local" data-key="local"><div>' + tr('Sans serveur (lecteur simple)') +
          '<small>' + tr('Abonnements gardés sur la TV, sources de secours, retour au serveur') + '</small></div>' +
          '<span class="val">' + tr('{n} abonnement(s)', { n: Local.subs.length }) + ' ›</span></div>'
        : '<div class="set-row focusable" data-default data-act="server" data-key="server"><div>' + tr('Serveur Luciole') +
          '<small>' + tr('Adresse du serveur sur votre réseau') + '</small></div>' +
          '<span class="val">' + esc(API.base.replace(/^http:\/\//, '')) + '</span></div>') +
      subsHTML() +
      (lo ? '' : '<div class="set-row focusable" data-act="pair" data-key="pair"><div>' + tr('Ajouter un abonnement') +
      '<small>' + tr('Depuis votre téléphone : scannez le code QR, puis tapez l’adresse et les identifiants (Xtream ou M3U)') + '</small></div>' +
      '<span class="val">' + ICON_QR + ' ›</span></div>' +
      '<div class="set-row focusable" data-act="local" data-key="local"><div>' + tr('Sans serveur (lecteur simple)') +
      '<small>' + tr('La TV lit vos abonnements elle-même, sans enregistrement ni bibliothèque') + '</small></div>' +
      '<span class="val">›</span></div>' +
      (IS_ANDROID ? '' :   // le réveil du téléviseur par le serveur est propre aux TV Samsung
      '<div class="set-row focusable" data-act="autostart" data-key="autostart"><div>' + tr('Démarrage automatique') +
      '<small>' + tr('Ouvrir Luciole quand le téléviseur s’allume') + '</small></div>' +
      '<span class="val">' + (st && st.tv ? tr(st.tv.enabled ? 'activé' : 'désactivé') : '') + ' ›</span></div>')) +
      '<div class="set-row focusable" data-act="lang" data-key="lang"><div>' + tr('Langue') + '<small>' + tr('Langue de l’interface') + '</small></div>' +
      '<span class="val">' + (LANG === 'en' ? 'English' : 'Français') + '</span></div>' +
      '<div class="set-row focusable" data-act="theme" data-key="theme"><div>' + tr('Thème') + '<small>' + tr('Couleur d’accent de l’interface') + '</small></div>' +
      '<span class="val"><span class="swatch"></span>' + tr(THEME_NAMES[theme] || 'Luciole (vert)') + '</span></div>' +
      (lo ? '' : '<div class="set-row focusable" data-act="logotint" data-key="logotint"><div>' + tr('Logos des chaînes') +
        '<small>' + tr('Couleurs d’origine, ou tous dans la couleur du thème') + '</small></div>' +
        '<span class="val">' + tr(Store.get('logoTint', false) ? 'Couleur du thème' : 'Couleurs d’origine') + '</span></div>') +
      '<div class="set-row focusable" data-act="glass" data-key="glass"><div>' + tr('Transparence des fenêtres') +
        '<small>' + tr('Menus, guide et liste des chaînes : on voit plus ou moins l’image derrière') + '</small></div>' +
        '<span class="val">' + tr((GLASS.filter(function (x) { return x[0] === Store.get('glass', 'low'); })[0] || GLASS[1])[1]) + '</span></div>' +
      '<div class="set-row focusable" data-act="tracks" data-key="tracks"><div>' + tr('Langue audio et sous-titres') +
      '<small>' + tr('Choisis d’avance pour le direct, les films et les séries') + '</small></div>' +
      '<span class="val">' + esc(trackPrefLabel(trackPref('movie'))) + ' ›</span></div>' +
      (lockOn ? '<div class="set-row focusable" data-act="lock" data-key="lock"><div>' + tr('Code parental') +
      '<small>' + tr(API.unlock ? 'Les bouquets verrouillés sont ouverts. OK pour les refermer.' : 'Les bouquets verrouillés demandent le code. Il se choisit sur la page web.') + '</small></div>' +
      '<span class="val">' + ICON.lock + ' ' + tr(API.unlock ? 'ouvert' : 'fermé') + '</span></div>' : '') +
      '<div class="set-row focusable" data-act="buffer" data-key="buffer"><div>' + tr('Mémoire tampon du direct') +
      '<small>' + tr('Minimal : zapping le plus rapide. Plus longue : moins de coupures sur un flux irrégulier') + '</small></div>' +
      '<span class="val">' + (Store.get('liveBuffer', 2) === 1 ? tr('Minimal (1 s)') : tr('{n} s', { n: Store.get('liveBuffer', 2) })) + '</span></div>' +
      '<div class="set-row focusable" data-act="subsize" data-key="subsize"><div>' + tr('Taille des sous-titres') +
      '<small>' + tr('OK pour changer') + '</small></div>' +
      '<span class="val">' + esc(tr(SUB_SIZES[Store.get('subSize', 'm')] || 'Moyenne')) + '</span></div>' +
      (lo ? '' : '<div class="set-row focusable" data-act="quality" data-key="quality"><div>' + tr('Qualité des films de la médiathèque') +
      '<small>' + tr('Quand un film existe en plusieurs versions (4K, 1080p, 720p)') + '</small></div>' +
      '<span class="val">' + esc(qualityLabel(maxQuality())) + '</span></div>') +
      '<div class="set-row focusable" data-act="preview" data-key="preview"><div>' + tr('Aperçu vidéo dans le guide') +
      '<small>' + tr('Lance la chaîne en fond quand vous vous arrêtez dessus') + '</small></div>' +
      '<span class="toggle' + (prev ? ' on' : '') + '"></span></div>' +
      '<div class="set-row focusable" data-act="saver" data-key="saver"><div>' + tr('Économiseur d’écran') +
      '<small>' + tr('Les nouveautés films et séries en plein écran quand la télécommande ne sert plus') + '</small></div>' +
      '<span class="val">' + esc(saverLabel()) + '</span></div>' +
      '<div class="set-row focusable" data-act="livestart" data-key="livestart"><div>' + tr('Catégorie à l’ouverture') +
      '<small>' + tr('Ce que TV ouvre directement ; Retour pour changer de catégorie') + '</small></div>' +
      '<span class="val">' + esc(liveStartLabel()) + '</span></div>' +
      (lo ? '' : '<div class="set-row focusable" data-act="sync" data-key="sync"><div>' + tr('Mettre à jour le catalogue maintenant') + '<small>' +
      (st ? (st.syncing ? tr('Mise à jour en cours…') : tr('Dernière mise à jour : {w}', { w: esc(when) })) : tr('État inconnu')) + '</small></div>' +
      '<span class="val">' + (st ? tr('{l} chaînes · {v} films · {s} séries', { l: st.counts.live, v: st.counts.vod, s: st.counts.series }) : '') + '</span></div>' +
      // lignes d'information : sélectionnables sans action, sinon la page ne défile pas jusqu'à elles
      '<div class="set-row focusable" data-key="info-web"><div>' + tr('Bouquets, noms, numéros et guide') +
      '<small>' + tr('Depuis le navigateur d’un ordinateur : {u}', { u: esc(API.base) }) + '</small></div></div>') +
      '<div class="set-row focusable" data-key="info-version"><div>Luciole ' + VERSION + '<small>' +
      tr('OK valider · Retour revenir · jaune favori · vert replay · bleu modifier · Info la chaîne · 0-9 numéro') + '</small></div></div>';
  }
  var SAVER_OPTS = [['0', 'Désactivé'], ['2', 'Après 2 min'], ['5', 'Après 5 min'], ['10', 'Après 10 min'], ['15', 'Après 15 min']];
  function saverLabel() {
    var v = String(Store.get('saver', 5)), o = SAVER_OPTS.filter(function (x) { return x[0] === v; })[0];
    return tr(o ? o[1] : 'Après 5 min');
  }
  function liveStartOpts() {
    return (Local.on ? [] : [['server', 'Celle du serveur']]).concat([['cats', 'Choisir la catégorie'], ['last', 'La dernière utilisée'], ['fav', 'Favoris'], ['all', 'Toutes les chaînes'],
      ['replay', 'Avec replay']]).concat(liveCats.map(function (c) { return [String(c.id), c.name]; }));
  }
  function liveStartLabel() {
    var v = Store.get('liveStart', 'server'), o = liveStartOpts().filter(function (x) { return x[0] === v; })[0];
    return tr(o ? o[1] : Store.get('liveStartName', 'Choisir la catégorie'));
  }
  function status() {
    API.get('/api/categories?kind=live').then(function (d) { liveCats = d || []; keepFocus(s.el, render); }).catch(function () {});
    API.get('/api/providers').then(function (d) { subs = d.providers || []; keepFocus(s.el, render); }).catch(function () {});
    API.get('/api/lock').then(function (d) { lockOn = !!d.pin; keepFocus(s.el, render); }).catch(function () {});
    if (!Local.on) API.get('/api/tv').then(function (d) { if (st) { st.tv = d; keepFocus(s.el, render); } }).catch(function () {});
    API.get('/api/status').then(function (d) {
      var tv = st && st.tv; st = d; st.tv = tv; Providers.set(d.providers || []); keepFocus(s.el, render);
      if (d.syncing) setTimeout(function () { if (Router.screen() === s) status(); }, 4000);
    }).catch(function (e) { st = null; keepFocus(s.el, render); Toast.show(e.message); });
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'server') Router.push(SetupScreen(false));
    if (act === 'local') Router.push(LocalScreen(false));
    if (act === 'pair') Router.push(PairScreen());
    if (act === 'autostart') Router.push(AutostartScreen());
    if (act === 'tracks') Router.push(TrackSettingsScreen());
    if (act === 'glass') {
      return sortMenu(Store.get('glass', 'low'), function (g) { Store.set('glass', g); applyGlass(g); keepFocus(s.el, render); },
        GLASS.map(function (g) { return [g[0], g[1]]; }), 'Transparence des fenêtres', 'glass');
    }
    if (act === 'lock') {
      if (API.unlock) { Lock.close(); Toast.show(tr('Bouquets verrouillés refermés')); keepFocus(s.el, render); }
      else Lock.ask(function () { Toast.show(tr('Bouquets verrouillés ouverts')); keepFocus(s.el, render); });
    }
    if (act === 'buffer') {
      var steps = [1, 2, 3, 8, 15, 30], b = steps[(steps.indexOf(Store.get('liveBuffer', 2)) + 1) % steps.length];
      Store.set('liveBuffer', b); keepFocus(s.el, render);
    }
    if (act === 'subsize') {
      var order = ['s', 'm', 'l', 'xl'], sz = order[(order.indexOf(Store.get('subSize', 'm')) + 1) % order.length];
      Store.set('subSize', sz); applySubSize(sz); keepFocus(s.el, render);
    }
    if (act === 'sub' && Local.on) { Router.push(LocalScreen(false)); return; }
    if (act === 'sub') API.post('/api/sync').then(function () { Toast.show(tr('Mise à jour lancée')); status(); }).catch(function (e) { Toast.show(e.message); });
    if (act === 'preview') { Store.set('preview', !Store.get('preview', true)); keepFocus(s.el, render); }
    if (act === 'saver') {
      return sortMenu(String(Store.get('saver', 5)), function (v) { Store.set('saver', +v); keepFocus(s.el, render); },
        SAVER_OPTS, 'Économiseur d’écran', 'saver');
    }
    if (act === 'livestart') {
      var opts = liveStartOpts();
      return sortMenu(Store.get('liveStart', 'server'), function (v) {
        var o = opts.filter(function (x) { return x[0] === v; })[0];
        Store.set('liveStart', v); Store.set('liveStartName', o ? o[1] : ''); keepFocus(s.el, render);
      }, opts, 'Catégorie à l’ouverture', 'livestart');
    }
    if (act === 'quality') {
      var qn = { 0: 1080, 1080: 720, 720: 0 }[maxQuality()];
      Store.set('maxQuality', qn); keepFocus(s.el, render);
    }
    if (act === 'logotint') {
      Store.set('logoTint', !Store.get('logoTint', false));
      Toast.show(tr('Les logos changent à l’affichage suivant des listes'));
      return keepFocus(s.el, render);
    }
    if (act === 'theme') {
      // un petit menu, comme le tri : chaque couleur avec sa pastille
      return sortMenu(Store.get('theme', 'luciole'), function (th) { Store.set('theme', th); applyTheme(th); keepFocus(s.el, render); },
        THEMES.map(function (t) { return [t, THEME_NAMES[t]]; }), 'Thème', 'theme',
        function (t) { return '<span class="tdot theme-' + t + '"></span>'; });
    }
    if (act === 'lang') {
      // toute l'interface est fabriquée dans la langue choisie : on la reconstruit
      LANG = LANG === 'en' ? 'fr' : 'en';
      Store.set('lang', LANG);
      document.documentElement.lang = LANG;
      Router.replaceAll(SettingsScreen());
      var f = $('[data-key="lang"]'); if (f) Focus.set(f, true);
    }
    if (act === 'sync') API.post('/api/sync').then(function () { Toast.show(tr('Mise à jour lancée')); status(); }).catch(function (e) { Toast.show(e.message); });
  };
  s.show = function () { render(); status(); };
  return s;
}

/* =====================================================================
   CODE PARENTAL
   Un bouquet verrouillé garde un cadenas ; l'ouvrir (ou lire un de ses titres) demande le code.
   Une fois tapé, tout reste ouvert jusqu'à la fermeture de l'appli.
   ===================================================================== */
function lockMark(c) { return c && c.locked && !API.unlock ? '<span class="lockmark">' + ICON.lock + '</span>' : ''; }
var Lock = {
  busy: false,
  ask: function (onOk, onCancel) {
    if (this.busy) { if (onCancel) onCancel(); return; }
    this.busy = true;
    var self = this, code = '', done = false;
    var keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'del', '0', 'ok'];
    var ov = { el: el('<div class="dialog-back"><div class="dialog pinpad" role="dialog" aria-label="' + tr('Code parental') + '">' +
      '<h2>' + ICON.lock + ' ' + tr('Code parental') + '</h2>' +
      '<p class="help">' + tr('Tapez le code avec les chiffres de la télécommande, puis OK.') + '</p>' +
      '<div class="pin-dots"></div><div class="error"></div>' +
      '<div class="keys">' + keys.map(function (k, i) {
        return '<button class="btn focusable" data-k="' + k + '"' + (i === 0 ? ' data-default' : '') + '>' +
          (k === 'del' ? '⌫' : (k === 'ok' ? tr('OK') : k)) + '</button>';
      }).join('') + '</div></div></div>') };
    function draw() {
      $('.pin-dots', ov.el).innerHTML = code ? code.split('').map(function () { return '<i></i>'; }).join('') : '<span>' + tr('— — — —') + '</span>';
    }
    function finish(ok) {
      if (done) return;
      done = true; self.busy = false;
      Router.closeOverlay();
      if (ok) { $$('.lockmark').forEach(function (m) { m.remove(); }); if (onOk) onOk(); } else if (onCancel) onCancel();
    }
    function submit() {
      if (code.length < 4) { $('.error', ov.el).textContent = tr('Le code compte au moins 4 chiffres.'); return; }
      $('.error', ov.el).textContent = '';
      API.req('POST', '/api/lock/unlock', { pin: code }, null, true).then(function (r) {
        API.unlock = r.token; finish(true);
      }).catch(function (e) {
        code = ''; draw(); $('.error', ov.el).textContent = e.message;
      });
    }
    function press(k) {
      if (k === 'del') code = code.slice(0, -1);
      else if (k === 'ok') return submit();
      else if (code.length < 8) code += k;
      draw();
    }
    ov.onEnter = function (n) { var k = n.getAttribute('data-k'); if (k) press(k); };
    ov.onKey = function (k) {
      // chiffres de la télécommande : la sélection passe sur OK, il ne reste qu'à valider
      if (k >= 48 && k <= 57) { press(String(k - 48)); Focus.set($('[data-k="ok"]', ov.el), true); return true; }
      if (k === KEY.BACK || k === KEY.ESC) { finish(false); return true; }
      return false;
    };
    ov.onClose = function () { if (!done) { done = true; self.busy = false; if (onCancel) onCancel(); } };
    Router.overlay(ov); draw();
  },
  close: function () {
    LiveUrls.clear();
    if (!API.unlock) return;
    API.post('/api/lock/close', { token: API.unlock }).catch(function () {});
    API.unlock = '';
  }
};

/* =====================================================================
   LANGUE AUDIO ET SOUS-TITRES (par type de contenu)
   ===================================================================== */
var SUB_SIZES = { s: 'Petite', m: 'Moyenne', l: 'Grande', xl: 'Très grande' };
function applySubSize(sz) {
  ['s', 'm', 'l', 'xl'].forEach(function (k) { document.body.classList.toggle('subs-' + k, k === sz); });
}
var TRACK_LANGS = ['', 'fr', 'en', 'nl', 'de', 'es', 'it', 'pt', 'ar', 'tr'];
var SUB_CHOICES = ['auto', 'off', 'fr', 'en', 'nl', 'de', 'es', 'it', 'pt', 'ar', 'tr'];
function trackPref(kind) {
  var p = Store.get('trk.' + kind, null) || {};
  return { a: p.a || '', t: p.t || 'auto' };
}
function audioPrefLabel(a) { return a ? langName(a) : tr('Celle du flux'); }
function subPrefLabel(t) { return t === 'off' ? tr('Désactivés') : (t === 'auto' ? tr('Ceux du flux') : langName(t)); }
function trackPrefLabel(p) { return audioPrefLabel(p.a) + ' · ' + subPrefLabel(p.t); }

function TrackSettingsScreen() {
  var s = baseScreen('tracks', headerHTML('settings') +
    '<div class="page-top"><div class="icon-btn focusable" data-act="back" aria-label="' + tr('Retour') + '">' + ICON.back + '</div>' +
    '<h1>' + tr('Langue audio et sous-titres') + '</h1></div><div class="settings scroll-y" data-group="set" data-pad="80"></div>');
  var box = $('.settings', s.el);
  var KINDS = [['live', 'En direct'], ['movie', 'Films'], ['series', 'Séries']];
  function render() {
    box.innerHTML = KINDS.map(function (k, i) {
      var p = trackPref(k[0]);
      return '<div class="set-row focusable"' + (i === 0 ? ' data-default' : '') + ' data-act="a" data-kind="' + k[0] + '" data-key="a:' + k[0] + '"><div>' +
        tr(k[1]) + ' · ' + tr('Audio') + '<small>' + tr('OK pour changer. Si la langue manque, le flux garde la sienne.') + '</small></div>' +
        '<span class="val">' + esc(audioPrefLabel(p.a)) + '</span></div>' +
        '<div class="set-row focusable" data-act="t" data-kind="' + k[0] + '" data-key="t:' + k[0] + '"><div>' +
        tr(k[1]) + ' · ' + tr('Sous-titres') + '<small>' + tr('OK pour changer.') + '</small></div>' +
        '<span class="val">' + esc(subPrefLabel(p.t)) + '</span></div>';
    }).join('') +
      // sélectionnable, sans action : sinon la page ne défile pas jusqu'à cette explication
      '<div class="set-row focusable" data-key="info"><div>' + tr('Dans une série') +
      '<small>' + tr('Un changement fait pendant un épisode est gardé pour les épisodes suivants de la même série.') + '</small></div></div>';
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'back') return Router.back();
    var kind = n.getAttribute('data-kind');
    if (!kind) return;
    var p = trackPref(kind);
    if (act === 'a') p.a = TRACK_LANGS[(TRACK_LANGS.indexOf(p.a) + 1) % TRACK_LANGS.length];
    if (act === 't') p.t = SUB_CHOICES[(SUB_CHOICES.indexOf(p.t) + 1) % SUB_CHOICES.length];
    Store.set('trk.' + kind, p);
    keepFocus(s.el, render);
  };
  s.show = function () { keepFocus(s.el, render); };
  return s;
}

/* =====================================================================
   DÉMARRAGE AUTOMATIQUE (réglé depuis le téléviseur lui-même)
   ===================================================================== */
function AutostartScreen() {
  var s = baseScreen('autostart', headerHTML('settings') +
    '<div class="page-top"><div class="icon-btn focusable" data-act="back" aria-label="' + tr('Retour') + '">' + ICON.back + '</div>' +
    '<h1>' + tr('Démarrage automatique') + '</h1></div><div class="settings scroll-y" data-group="set" data-pad="80"></div>');
  var box = $('.settings', s.el), d = null, busy = false;
  var DELAYS = [0, 3, 6, 10, 15, 20, 30];
  function myAppId() {
    try { return tizen.application.getCurrentApplication().appInfo.id; } catch (e) { return ''; }
  }
  function render() {
    if (!d) { box.innerHTML = '<div class="state" style="position:static">' + loadingHTML() + '</div>'; return; }
    var app = myAppId();
    var stateTxt = [tr(d.paired ? 'Serveur autorisé sur ce téléviseur' : 'Serveur pas encore autorisé')];
    if (d.enabled) stateTxt.push(tr(d.watching ? 'surveillance active' : 'surveillance à redémarrer'));
    if (d.last) stateTxt.push(tr('dernier réveil : {d}', { d: d.last }));
    box.innerHTML =
      '<div class="set-row focusable" data-default data-act="auto" data-key="auto"><div>' + tr('Ouvrir Luciole quand le téléviseur s’allume') +
      '<small>' + tr('Le serveur surveille le téléviseur et ouvre Luciole à la place de Samsung TV Plus.') + '</small></div>' +
      '<span class="toggle' + (d.enabled ? ' on' : '') + '"></span></div>' +
      '<div class="set-row focusable" data-act="host" data-key="host"><div>' + tr('Adresse du téléviseur') +
      '<small>' + (d.client && d.client !== d.host ? tr('OK : utiliser l’adresse de ce téléviseur ({ip})', { ip: esc(d.client) }) : tr('Donnez-lui une adresse fixe dans votre modem')) + '</small></div>' +
      '<span class="val">' + esc(d.host || '—') + '</span></div>' +
      '<div class="set-row focusable" data-act="app" data-key="app"><div>' + tr('Application ouverte') +
      '<small>' + (app && app !== d.app ? tr('OK : utiliser cette application ({id})', { id: esc(app) }) : tr('Identifiant de l’application Luciole')) + '</small></div>' +
      '<span class="val">' + esc(d.app || '—') + '</span></div>' +
      '<div class="set-row focusable" data-act="delay" data-key="delay"><div>' + tr('Attente après l’allumage') +
      '<small>' + tr('Le temps que le téléviseur finisse de démarrer. OK pour changer.') + '</small></div>' +
      '<span class="val">' + tr('{n} s', { n: d.delay }) + '</span></div>' +
      '<div class="set-row focusable" data-act="tries" data-key="tries"><div>' + tr('Essais') +
      '<small>' + tr('Luciole est relancé tant qu’il n’est pas à l’écran. OK pour changer.') + '</small></div>' +
      '<span class="val">' + d.tries + '</span></div>' +
      '<div class="set-row focusable" data-act="pair" data-key="pair"><div>' + tr('Autoriser le serveur') +
      '<small>' + tr('Une fenêtre Samsung s’ouvre : acceptez-la avec la télécommande. Une seule fois.') + '</small></div>' +
      '<span class="val">' + tr(d.paired ? 'autorisé' : 'à faire') + '</span></div>' +
      '<div class="set-row focusable" data-key="info-state"><div>' + tr('État') + '<small>' + esc(stateTxt.join(' · ')) + '</small></div></div>';
  }
  function load() {
    API.get('/api/tv').then(function (r) { d = r; keepFocus(s.el, render); }).catch(function (e) { Toast.show(e.message); });
  }
  function save(vals, msg) {
    if (busy) return;
    busy = true;
    API.post('/api/tv/set', vals).then(function (r) {
      busy = false; r.client = d.client; d = r; keepFocus(s.el, render); if (msg) Toast.show(msg);
    }).catch(function (e) { busy = false; Toast.show(e.message); });
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'back') return Router.back();
    if (!d) return;
    if (act === 'auto') {
      if (!d.enabled && !d.host && d.client) return save({ auto: true, host: d.client }, tr('Démarrage automatique activé'));
      return save({ auto: !d.enabled }, tr(d.enabled ? 'Démarrage automatique désactivé' : 'Démarrage automatique activé'));
    }
    if (act === 'host') {
      if (d.client && d.client !== d.host) return save({ host: d.client }, tr('Adresse enregistrée'));
      return editDialog(tr('Adresse du téléviseur'), [{ id: 'host', label: tr('Adresse IP'), value: d.host || '' }], function (v) {
        return API.post('/api/tv/set', { host: v.host }).then(function (r) { r.client = d.client; d = r; keepFocus(s.el, render); });
      });
    }
    if (act === 'app') {
      var app = myAppId();
      if (app && app !== d.app) return save({ app: app }, tr('Application enregistrée'));
      return editDialog(tr('Application ouverte'), [{ id: 'app', label: tr('Identifiant'), value: d.app || '' }], function (v) {
        return API.post('/api/tv/set', { app: v.app }).then(function (r) { r.client = d.client; d = r; keepFocus(s.el, render); });
      });
    }
    if (act === 'delay') {
      var i = DELAYS.indexOf(d.delay);
      return save({ delai: DELAYS[(i + 1) % DELAYS.length] });
    }
    if (act === 'tries') return save({ essais: d.tries >= 10 ? 1 : d.tries + 1 });
    if (act === 'pair') {
      Toast.show(tr('Acceptez la fenêtre qui va s’afficher…'), 6000);
      API.post('/api/tv/pair', {}).then(function (r) {
        Toast.show(tr(r.paired ? 'Serveur autorisé' : 'Pas d’autorisation reçue'));
        load();
      }).catch(function (e) { Toast.show(e.message, 5000); });
    }
  };
  s.show = function () { render(); load(); };
  return s;
}

/* =====================================================================
   BANDE-ANNONCE
   ===================================================================== */
function openTrailer(videoId, title) {
  var src = API.base + '/trailer?v=' + encodeURIComponent(videoId) + (API.token ? '&token=' + encodeURIComponent(API.token) : '');
  var ov = { el: el('<div class="trailer" aria-label="' + esc(tr('Bande-annonce {t}', { t: title })) + '">' +
    '<iframe src="' + esc(src) + '" allow="autoplay; encrypted-media" tabindex="-1" title="' + tr('Bande-annonce') + '"></iframe>' +
    '<div class="trailer-msg"><div class="spinner"></div></div>' +
    '<div class="trailer-hint"><span class="hint"><span class="key">OK</span>' + tr('Pause') + '</span>' +
    '<span class="hint"><span class="key">← →</span>' + tr('Reculer, avancer') + '</span>' +
    '<span class="hint"><span class="key">' + tr('Retour') + '</span>' + tr('Fermer') + '</span></div></div>') };
  var frame = $('iframe', ov.el), msg = $('.trailer-msg', ov.el), hint = $('.trailer-hint', ov.el), started = false;
  function cmd(c, extra) { try { frame.contentWindow.postMessage(Object.assign({ cmd: c }, extra || {}), '*'); } catch (e) { /* cadre pas prêt */ } }
  function onMsg(e) {
    var m = e.data || {};
    if (m.luciole !== 'trailer') return;
    if (m.type === 'state' && m.data === 1) { started = true; msg.classList.add('hidden'); setTimeout(function () { hint.classList.add('faded'); }, 4000); }
    if (m.type === 'error') msg.innerHTML = '<div>' + tr('Bande-annonce indisponible (vidéo retirée ou non autorisée hors de YouTube).') + '</div>';
  }
  window.addEventListener('message', onMsg);
  var slow = setTimeout(function () { if (!started) msg.innerHTML = '<div>' + tr('Appuyez sur OK pour lancer la bande-annonce.') + '</div>'; }, 7000);
  ov.onKey = function (k) {
    hint.classList.remove('faded');
    if (k === KEY.ENTER || k === KEY.PLAYPAUSE || k === KEY.PLAY || k === KEY.PAUSE) { cmd('toggle'); return true; }
    if (k === KEY.LEFT || k === KEY.RW) { cmd('seek', { by: -10 }); return true; }
    if (k === KEY.RIGHT || k === KEY.FF) { cmd('seek', { by: 10 }); return true; }
    if (k === KEY.STOP) { Router.closeOverlay(); return true; }
    return k !== KEY.BACK;
  };
  ov.onClose = function () { window.removeEventListener('message', onMsg); clearTimeout(slow); cmd('stop'); frame.src = 'about:blank'; };
  Router.overlay(ov);
}

/* =====================================================================
   RENOMMER, RENUMÉROTER
   ===================================================================== */
function editDialog(title, fields, onSave, resetLabel, onReset) {
  var ov = { el: el('<div class="dialog-back"><div class="dialog" role="dialog" aria-label="' + esc(title) + '"><h2>' + esc(title) + '</h2>' +
    fields.map(function (f) {
      return '<div class="field"><label for="ed-' + f.id + '">' + esc(f.label) + '</label>' +
        '<input id="ed-' + f.id + '" class="input focusable" data-field="' + f.id + '"' + (f.numeric ? ' inputmode="numeric"' : '') +
        ' value="' + esc(f.value) + '" autocomplete="off" spellcheck="false">' +
        (f.hint ? '<small style="color:var(--muted);font-size:18px">' + esc(f.hint) + '</small>' : '') + '</div>';
    }).join('') +
    '<div class="error" id="ed-err"></div><div class="actions" style="flex-wrap:wrap">' +
    '<button class="btn focusable" data-act="save">' + tr('Enregistrer') + '</button>' +
    (onReset ? '<button class="btn focusable" data-act="reset">' + esc(resetLabel) + '</button>' : '') +
    '<button class="btn focusable" data-act="cancel">' + tr('Annuler') + '</button></div></div></div>') };
  ov.onEnter = function (n) {
    if (n.tagName === 'INPUT') { n.focus(); return; }
    var act = n.getAttribute('data-act');
    if (act === 'cancel') { Router.closeOverlay(); return; }
    var done = function () { Router.closeOverlay(); };
    var fail = function (e) { $('#ed-err', ov.el).textContent = e.message; };
    if (act === 'reset') { onReset().then(done, fail); return; }
    if (act === 'save') {
      var vals = {};
      $$('[data-field]', ov.el).forEach(function (i) { vals[i.getAttribute('data-field')] = i.value.trim(); });
      onSave(vals).then(done, fail);
    }
  };
  Router.overlay(ov);
}
function editChannel(ch, after) {
  editDialog(tr('Modifier la chaîne'), [
    { id: 'num', label: tr('Numéro'), value: ch.num, numeric: true, hint: tr('Numéro du fournisseur : {n}', { n: ch.orig_num }) },
    { id: 'name', label: tr('Nom'), value: ch.name, hint: tr('Nom du fournisseur : {n}', { n: ch.orig_name }) }
  ], function (v) {
    if (v.num && !/^\d+$/.test(v.num)) return Promise.reject(new Error(tr('Le numéro doit être un nombre.')));
    return API.post('/api/channels/edit', {
      id: ch.id, name: v.name === ch.orig_name ? null : v.name, num: v.num === String(ch.orig_num) ? null : v.num
    }).then(function (r) {
      Toast.show(r.same_number ? tr('Enregistré. Attention : « {n} » a le même numéro.', { n: r.same_number }) : tr('Chaîne modifiée'), 3500);
      if (after) after();
    });
  }, tr('Valeurs du fournisseur'), function () {
    return API.post('/api/channels/edit', { id: ch.id, name: null, num: null })
      .then(function () { Toast.show(tr('Valeurs du fournisseur rétablies')); if (after) after(); });
  });
}
function renameCategory(kind, c, after) {
  editDialog(tr('Renommer le bouquet'), [{ id: 'name', label: tr('Nom'), value: c.name, hint: tr('Nom du fournisseur : {n}', { n: c.orig_name }) }], function (v) {
    return API.post('/api/categories/rename', { kind: kind, id: c.id, name: v.name === c.orig_name ? null : v.name })
      .then(function () { Toast.show(tr('Bouquet renommé')); if (after) after(); });
  }, tr('Nom du fournisseur'), function () {
    return API.post('/api/categories/rename', { kind: kind, id: c.id, name: null }).then(function () { if (after) after(); });
  });
}

/* remix 38 : économiseur d'écran — après quelques minutes sans toucher la télécommande (Réglages, 5 min par défaut),
   les nouveautés du jour de la dernière mise à jour du fournisseur en plein écran, sans le menu.
   Jamais pendant une lecture ni un aperçu. OK : la fiche du titre affiché ; une autre touche : retour où l'on était. */
var Saver = (function () {
  var last = Date.now(), on = null, list = [], idx = 0, rot = null, clock = null, fetched = 0;
  function delay() { return +Store.get('saver', 5) || 0; }
  function allowed() {
    var top = Router.top();
    return delay() && !document.hidden && top && top.name !== 'player' && !Router.overlays.length && !Player.url;
  }
  /* les nouveautés : celles que l'accueil vient de recevoir (Saver.feed), sinon redemandées au serveur ;
     relues à chaque tour complet si elles datent de plus de 3 minutes, comme l'accueil */
  function load(done) {
    if (Date.now() - fetched < 3 * 60000) return done();
    API.get('/api/home').then(function (d) { if (d && d.hero) { list = d.hero; fetched = Date.now(); } done(); }).catch(function () { done(); });
  }
  function feed(hero) { if (hero && hero.length) { list = hero; fetched = Date.now(); } }
  function cleanName(h) {
    return (h.year ? String(h.name).replace(/\s*[(\[-]\s*(19|20)\d\d\s*[)\]]?\s*$/, '') : String(h.name))
      .replace(/^\s*(?:\|[^|]{1,6}\|\s*|\[[^\]]{1,6}\]\s*|[A-Z]{2,3}\s*[|:]\s*)+/, '');
  }
  function show(i) {
    if (!on || !list.length) return;
    if (i >= list.length && Date.now() - fetched >= 3 * 60000) {
      // tour terminé : la liste est relue (nouveautés du jour, résumés et genres arrivés depuis)
      return load(function () { if (on) show(0); });
    }
    idx = (i + list.length) % list.length;
    var h = list[idx], url = API.img(h.poster_only ? h.poster_big : (h.backdrop || h.poster_big || h.poster));
    var pic = new Image();
    pic.onload = pic.onerror = function () {
      if (!on || list[idx] !== h) return;
      var layer = el('<div class="sv-bg' + (h.poster_only ? ' poster' : '') + '"></div>');
      layer.style.backgroundImage = 'url("' + url + '")';
      $('.sv-bgs', on).appendChild(layer);
      setTimeout(function () { layer.classList.add('on'); }, 30);
      var olds = $('.sv-bgs', on).children;
      setTimeout(function () { while (on && olds.length > 1) olds[0].parentNode.removeChild(olds[0]); }, 1800);
      var movie = h.kind === 'movie', meta = [h.year, h.genre, h.rating ? '★ ' + String(h.rating).replace('.', LANG === 'en' ? '.' : ',') : ''].filter(Boolean);
      var d = h.added ? new Date(h.added * 1000) : null;
      $('.sv-txt', on).innerHTML = '<div class="sv-kick">' + tr(movie ? 'Nouveau film' : 'Nouvelle série') +
        (d ? ' · ' + (LANG === 'en' ? MONTHS.en[d.getMonth()] + ' ' + d.getDate() : d.getDate() + ' ' + MONTHS.fr[d.getMonth()]) : '') + '</div>' +
        '<h1>' + esc(cleanName(h)) + '</h1>' +
        (meta.length ? '<div class="sv-meta">' + meta.map(function (x) { return '<span>' + esc(x) + '</span>'; }).join('') + '</div>' : '') +
        (h.plot ? '<p>' + esc(h.plot) + '</p>' : '');
      $('.sv-txt', on).classList.remove('in'); void $('.sv-txt', on).offsetWidth; $('.sv-txt', on).classList.add('in');
      $('.sv-dots', on).innerHTML = list.length > 1 ? list.map(function (_, k) { return '<i' + (k === idx ? ' class="on"' : '') + '></i>'; }).join('') : '';
    };
    pic.src = url;
    clearTimeout(rot);
    if (list.length > 1) rot = setTimeout(function () { show(idx + 1); }, 15000);
  }
  function tick() { if (on) $('.sv-clock', on).textContent = hhmm(Date.now() / 1000); }
  function start() {
    load(function () {
      if (on || !list.length || !allowed()) return;
      on = el('<div class="saver"><div class="sv-bgs"></div><div class="sv-shade"></div><div class="sv-clock"></div>' +
        '<div class="sv-txt"></div><div class="sv-dots"></div>' +
        '<div class="sv-hint">' + tr('OK : voir la fiche · autre touche : revenir') + '</div></div>');
      $('#app').appendChild(on);
      tick(); clock = setInterval(tick, 10000);
      setTimeout(function () { if (on) on.classList.add('in'); }, 30);
      show(0);
    });
  }
  function stop() {
    if (!on) return;
    var n = on; on = null; clearTimeout(rot); clearInterval(clock);
    n.classList.remove('in');
    setTimeout(function () { if (n.parentNode) n.parentNode.removeChild(n); }, 400);
  }
  setInterval(function () {
    if (!on && delay() && Date.now() - last > delay() * 60000 && allowed()) start();
  }, 15000);
  return {
    /* chaque touche passe d'abord ici : true = la touche a seulement réveillé l'écran */
    key: function (k) {
      last = Date.now();
      if (!on) return false;
      var h = list[idx];
      stop();
      if (k === KEY.ENTER && h) Router.push(h.kind === 'series' ? SeriesScreen(h.id) : MovieScreen(h.id));
      return true;
    },
    active: function () { return !!on; },
    feed: feed,
    start: start
  };
})();
