/* Luciole — lecteur simple, sans serveur (remix 109)
   La TV parle directement aux abonnements (Xtream ou liste M3U) et répond elle-même aux demandes que les écrans
   font d'habitude au serveur : chaînes, guide du fournisseur, films, séries, favoris, reprise de lecture.
   Pas d'enregistrement, de téléchargement, de bibliothèque ni de fiches enrichies.
   Les abonnements (adresse et identifiants) restent dans la mémoire de la TV. */
'use strict';

var Local = (function () {
  var STRIDE = 10000000000;                       // même numérotation que le serveur : favoris et secours copiés valent
  var PALETTE = ['#2F6FD6', '#C2410C', '#15803D', '#7C3AED', '#BE185D', '#0E7490'];
  var L = {
    on: false, subs: [], ready: null, error: '',
    live: [], byId: {}, cats: { live: [], vod: [], series: [] }, info: {},
    vod: {}, series: {},                          // listes par catégorie (« src:cat »), lues à la demande
    m3u: {},                                       // src -> catalogue entier d'une liste M3U
    epg: {}, eps: {}, loadedAt: 0
  };

  /* ---------- petites aides ---------- */
  function gid(src, raw) { return Number(src) * STRIDE + Number(raw); }
  function split(id) { id = Number(id); return [Math.floor(id / STRIDE), id % STRIDE]; }
  function sub(src) { for (var i = 0; i < L.subs.length; i++) if (L.subs[i].src === Number(src)) return L.subs[i]; return null; }
  function err(status, msg) { var e = new Error(tr(msg)); e.status = status; return e; }
  function quality(name) {
    var m = String(name || '').toUpperCase().match(/\b(4K|UHD|FHD|HD|SD)\b/g) || [];
    if (m.indexOf('4K') > -1 || m.indexOf('UHD') > -1) return '4K';
    if (m.indexOf('FHD') > -1) return 'FHD';
    if (m.indexOf('HD') > -1) return 'HD';
    if (m.indexOf('SD') > -1) return 'SD';
    return '';
  }
  function norm(s) {
    return String(s || '').toLowerCase().replace(/^[a-z]{2,3}\s*[|:\-]\s*/, '').replace(/\b(4k|uhd|fhd|hd|sd|hevc|h265|backup|\+1)\b/g, '')
      .normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  }
  function b64(s) { try { return decodeURIComponent(escape(atob(s || ''))); } catch (e) { return s || ''; } }
  function qs(path) {
    var o = {}, i = path.indexOf('?');
    if (i < 0) return o;
    path.slice(i + 1).split('&').forEach(function (kv) {
      if (!kv) return;
      var p = kv.split('='); o[decodeURIComponent(p[0])] = decodeURIComponent((p[1] || '').replace(/\+/g, ' '));
    });
    return o;
  }
  // crc32 : les numéros des flux d'une liste M3U, calculés comme sur le serveur (favoris et secours copiés valent)
  var CRC = (function () {
    var t = [], c;
    for (var n = 0; n < 256; n++) { c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    return t;
  })();
  function crc32(str) {
    var bytes = unescape(encodeURIComponent(str)), c = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) c = CRC[(c ^ bytes.charCodeAt(i)) & 0xFF] ^ (c >>> 8);
    return ((c ^ 0xFFFFFFFF) >>> 0) & 0x7FFFFFFF;
  }
  function get(url, timeout, text) {
    var ctrl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, timeout || 30000);
    return fetch(url, { signal: ctrl ? ctrl.signal : undefined }).then(function (r) {
      if (!r.ok) throw err(502, 'le fournisseur refuse (code ' + r.status + ')');
      return text ? r.text() : r.json();
    }).then(function (d) { clearTimeout(timer); return d; }, function (e) {
      clearTimeout(timer);
      if (e && e.status) throw e;
      throw err(502, e && e.name === 'AbortError' ? 'le fournisseur ne répond pas' : 'fournisseur injoignable');
    });
  }
  function xt(p, action, params) {
    var u = p.server + '/player_api.php?username=' + encodeURIComponent(p.user) + '&password=' + encodeURIComponent(p.password);
    if (action) u += '&action=' + action;
    Object.keys(params || {}).forEach(function (k) { u += '&' + k + '=' + encodeURIComponent(params[k]); });
    return get(u);
  }
  function path(p) { return encodeURIComponent(p.user) + '/' + encodeURIComponent(p.password); }
  function pool(items, n, fn) {           // n demandes à la fois
    var i = 0, out = [];
    function next() {
      if (i >= items.length) return Promise.resolve();
      var k = i++;
      return Promise.resolve(fn(items[k])).then(function (r) { out[k] = r; }, function () { out[k] = null; }).then(next);
    }
    var w = []; for (var j = 0; j < Math.min(n, items.length); j++) w.push(next());
    return Promise.all(w).then(function () { return out; });
  }

  /* ---------- ce qui est gardé sur la TV ---------- */
  function S(k, d) { return Store.get('local.' + k, d); }
  function W(k, v) { Store.set('local.' + k, v); }
  function favs() { return S('favs', []); }
  function backups() { return S('backups', {}); }
  function progress() { return S('progress', {}); }

  /* ---------- un abonnement saisi à la télécommande ---------- */
  function cleanSub(x) {
    var p = { name: String(x.name || '').trim(), type: x.type === 'm3u' ? 'm3u' : 'xtream' };
    if (p.type === 'm3u') {
      p.m3u = String(x.m3u || '').trim();
      if (p.m3u && !/^https?:\/\//i.test(p.m3u)) p.m3u = 'http://' + p.m3u;
      // un lien « get.php?username=…&password=… » est un abonnement Xtream : mieux lu comme tel
      var m = p.m3u.match(/^(https?:\/\/[^/]+)\/get\.php\?(.*)$/i);
      if (m) {
        var q = qs('?' + m[2]);
        if (q.username && q.password) p = { name: p.name, type: 'xtream', server: m[1], user: q.username, password: q.password };
      }
    }
    if (p.type === 'xtream') {
      p.server = String(p.server || x.server || '').trim().replace(/\/+$/, '').replace(/\/player_api\.php.*$/, '');
      if (p.server && !/^https?:\/\//i.test(p.server)) p.server = 'http://' + p.server;
      p.user = String(p.user || x.user || '').trim(); p.password = String(p.password || x.password || '');
      p.live_format = x.live_format === 'm3u8' ? 'm3u8' : 'ts';
    }
    p.letter = x.letter || ''; p.color = x.color || '';
    return p;
  }

  /* ---------- lecture des catalogues ---------- */
  function loadXtream(p) {
    return Promise.all([
      xt(p, '').catch(function () { return {}; }),
      xt(p, 'get_live_categories'), xt(p, 'get_live_streams'),
      xt(p, 'get_vod_categories').catch(function () { return []; }),
      xt(p, 'get_series_categories').catch(function () { return []; })
    ]).then(function (r) {
      L.info[p.src] = r[0] || {};
      var names = {};
      (r[1] || []).forEach(function (c) { names[c.category_id] = c.category_name; });
      var count = {};
      (r[2] || []).forEach(function (s) {
        var ch = { id: gid(p.src, s.stream_id), raw: s.stream_id, num: Number(s.num) || 0, name: s.name || '', orig_name: s.name || '',
          src: p.src, logo: s.stream_icon || '', cat: p.src + ':' + s.category_id, epg: s.epg_channel_id || '',
          archive: Number(s.tv_archive) === 1, archive_days: Number(s.tv_archive_duration) || 0 };
        L.live.push(ch); count[s.category_id] = (count[s.category_id] || 0) + 1;
      });
      (r[1] || []).forEach(function (c) {
        L.cats.live.push({ id: p.src + ':' + c.category_id, name: c.category_name, orig_name: c.category_name, count: count[c.category_id] || 0, src: p.src });
      });
      (r[3] || []).forEach(function (c) { L.cats.vod.push({ id: p.src + ':' + c.category_id, name: c.category_name, orig_name: c.category_name, count: null, src: p.src }); });
      (r[4] || []).forEach(function (c) { L.cats.series.push({ id: p.src + ':' + c.category_id, name: c.category_name, orig_name: c.category_name, count: null, src: p.src }); });
    });
  }
  var EP = /^(.*?)[\s._-]*S(\d{1,2})[\s._-]*E(\d{1,3})\b/i, VIDEO = /\.(mp4|mkv|avi|mov|m4v|wmv|mpg|mpeg|webm)(?:$|\?)/i;
  function loadM3u(p) {
    return get(p.m3u, 60000, true).then(function (text) {
      var cur = null, lists = { live: [], vod: [], series: {} }, cats = { live: {}, vod: {}, series: {} }, urls = {}, num = 0;
      function cat(kind, g) {
        g = g || 'Sans catégorie';
        if (!cats[kind][g]) cats[kind][g] = { id: p.src + ':' + crc32(kind + ':' + g), name: g, orig_name: g, count: 0, src: p.src };
        cats[kind][g].count++;
        return cats[kind][g].id;
      }
      text.split(/\r?\n/).forEach(function (line) {
        line = line.trim();
        if (!line) return;
        if (line.indexOf('#EXTINF') === 0) {
          var c = line.indexOf(','), head = c < 0 ? line : line.slice(0, c), a = {}, m, re = /([\w-]+)="([^"]*)"/g;
          while ((m = re.exec(head))) a[m[1]] = m[2];
          cur = { name: (c < 0 ? '' : line.slice(c + 1)).trim() || a['tvg-name'] || '', logo: a['tvg-logo'] || '', group: a['group-title'] || '', tvg: a['tvg-id'] || '' };
          return;
        }
        if (line.indexOf('#EXTGRP:') === 0 && cur) { cur.group = cur.group || line.slice(8).trim(); return; }
        if (line.charAt(0) === '#') return;
        var e = cur || { name: line.split('/').pop(), logo: '', group: '', tvg: '' };
        cur = null;
        var kind = (line.match(/\/(movie|series|live)\//i) || [])[1];
        kind = kind ? { movie: 'vod', series: 'episode', live: 'live' }[kind.toLowerCase()] : (VIDEO.test(line) ? (EP.test(e.name) ? 'episode' : 'vod') : 'live');
        if (kind === 'episode' && !EP.test(e.name)) kind = 'vod';
        var sid = crc32(line);
        urls[sid] = line;
        if (kind === 'live') {
          num++;
          L.live.push({ id: gid(p.src, sid), raw: sid, num: num, name: e.name, orig_name: e.name, src: p.src, logo: e.logo,
            cat: cat('live', e.group), epg: e.tvg, archive: false, archive_days: 0 });
        } else if (kind === 'vod') {
          var ext = ((line.match(VIDEO) || [])[1] || 'mp4').toLowerCase();
          lists.vod.push({ kind: 'movie', id: gid(p.src, sid), name: e.name, poster: e.logo, src: p.src, cat: cat('vod', e.group), ext: ext, added: 0, rating: 0 });
        } else {
          var mm = e.name.match(EP), title = mm[1].replace(/[\s._-]+$/, '').trim() || e.name, key = title.toLowerCase();
          var sh = lists.series[key];
          if (!sh) {
            var shid = crc32('series:' + key);
            sh = lists.series[key] = { kind: 'series', id: gid(p.src, shid), name: title, poster: e.logo, src: p.src, cat: cat('series', e.group), seasons: {} };
          }
          var sn = Number(mm[2]);
          L.eps[gid(p.src, sid)] = { season: sn, episode: Number(mm[3]), title: e.name };
          (sh.seasons[sn] = sh.seasons[sn] || []).push({ id: gid(p.src, sid), episode: Number(mm[3]), title: e.name, plot: '', duration: 0, thumb: e.logo,
            ext: ((line.match(VIDEO) || [])[1] || 'mp4').toLowerCase(), progress: null });
        }
      });
      L.m3u[p.src] = { urls: urls, vod: lists.vod, series: Object.keys(lists.series).map(function (k) { return lists.series[k]; }) };
      ['live', 'vod', 'series'].forEach(function (k) {
        Object.keys(cats[k]).forEach(function (g) { L.cats[k].push(cats[k][g]); });
      });
    });
  }
  function load() {
    L.live = []; L.byId = {}; L.cats = { live: [], vod: [], series: [] }; L.vod = {}; L.series = {}; L.m3u = {}; L.epg = {};
    L.error = '';
    var errs = [];
    L.ready = Promise.all(L.subs.map(function (p) {
      return (p.type === 'm3u' ? loadM3u(p) : loadXtream(p)).catch(function (e) { errs.push(p.name + ' : ' + e.message); });
    })).then(function () {
      L.live.forEach(function (c) { L.byId[c.id] = c; });
      L.loadedAt = Math.floor(Date.now() / 1000);
      L.error = errs.join(' ; ');
      if (errs.length) Toast.show(tr('Abonnement injoignable : {e}', { e: L.error }), 6000);
    });
    return L.ready;
  }

  /* ---------- guide du fournisseur (Xtream : quelques heures autour de maintenant, par chaîne) ---------- */
  function epgOf(ch, n) {
    var p = sub(ch.src);
    if (!p || p.type !== 'xtream') return Promise.resolve([]);
    var c = L.epg[ch.id];
    if (c && Date.now() - c.t < 600000 && c.n >= n) return Promise.resolve(c.list);
    return xt(p, 'get_short_epg', { stream_id: ch.raw, limit: n }).then(function (d) {
      var list = ((d && d.epg_listings) || []).map(function (e) {
        return { start: Number(e.start_timestamp), stop: Number(e.stop_timestamp), title: b64(e.title), desc: b64(e.description), image: '', categ: '' };
      }).filter(function (x) { return x.start && x.stop; }).sort(function (a, b) { return a.start - b.start; });
      L.epg[ch.id] = { t: Date.now(), n: n, list: list };
      return list;
    }).catch(function () { return []; });
  }
  function nowNext(list) {
    var t = Math.floor(Date.now() / 1000), now = null, next = null;
    for (var i = 0; i < list.length; i++) {
      if (list[i].start <= t && list[i].stop > t) { now = list[i]; next = list[i + 1] || null; break; }
      if (list[i].start > t) { next = list[i]; break; }
    }
    return { now: now, next: next };
  }
  // le programme en cours sur une liste courte de chaînes (une petite catégorie, les favoris)
  function withNow(chs) {
    if (chs.length > 60) return Promise.resolve(chs);
    var done = false;
    var all = pool(chs, 6, function (c) { return epgOf(c, 4).then(function (l) { var nn = nowNext(l); c.now = nn.now; c.next = nn.next; }); });
    return Promise.race([all, new Promise(function (ok) { setTimeout(ok, 5000); })]).then(function () { done = true; return chs; });
  }

  /* ---------- ce que les écrans reçoivent ---------- */
  function chan(c) {
    var f = favs(), b = backups()[c.id] || [];
    return { id: c.id, num: c.num, name: c.name, src: c.src, num_own: false, logo: c.logo, cat: c.cat, fav: f.indexOf(c.id) > -1,
      archive: false, archive_days: 0, orig_name: c.orig_name, orig_num: c.num, quality: quality(c.orig_name), backups: b.length,
      now: c.now || null, next: c.next || null };
  }
  function liveList(cat, src) {
    var list;
    if (cat === 'fav') {
      var f = favs();
      list = f.map(function (id) { return L.byId[id]; }).filter(Boolean);
    } else if (cat === 'all' || !cat) list = L.live;
    else if (cat === 'replay') list = [];
    else list = L.live.filter(function (c) { return c.cat === cat; });
    if (src && Number(src)) list = list.filter(function (c) { return c.src === Number(src); });
    return list;
  }
  function progOf(kind, id) {
    var p = progress()[kind + ':' + id];
    if (!p) return null;
    var pct = p.duration ? Math.round(p.position / p.duration * 100) : 0;
    return { position: p.position, duration: p.duration, pct: pct, remaining: Math.max(0, Math.round((p.duration - p.position) / 60)), done: pct >= 95 };
  }
  function wl() { return S('watchlist', []); }
  function marks(it) {
    var w = wl().filter(function (x) { return x.kind === it.kind && x.id === it.id; })[0];
    it.watchlist = !!w; it.fav = !!(w && w.fav);
    return it;
  }
  function catItems(kind, cat) {
    // films ou séries d'une catégorie : demandés une fois au fournisseur, gardés le temps de la session
    var store = kind === 'vod' ? L.vod : L.series;
    if (store[cat]) return Promise.resolve(store[cat]);
    var s = split(0), parts = String(cat).split(':'), src = Number(parts[0]), p = sub(src);
    if (!p) return Promise.resolve([]);
    if (p.type === 'm3u') {
      var all = (L.m3u[src] || {})[kind === 'vod' ? 'vod' : 'series'] || [];
      store[cat] = all.filter(function (x) { return x.cat === cat; });
      return Promise.resolve(store[cat]);
    }
    var act = kind === 'vod' ? 'get_vod_streams' : 'get_series';
    return xt(p, act, { category_id: parts[1] }).then(function (list) {
      store[cat] = (list || []).map(function (v) {
        return kind === 'vod'
          ? { kind: 'movie', id: gid(src, v.stream_id), name: v.name || '', poster: v.stream_icon || '', src: src, cat: cat,
              ext: v.container_extension || 'mp4', added: Number(v.added) || 0, rating: Number(v.rating) || 0 }
          : { kind: 'series', id: gid(src, v.series_id), name: v.name || '', poster: v.cover || '', src: src, cat: cat,
              added: Number(v.last_modified) || 0, rating: Number(v.rating) || 0, genre: v.genre || '', plot: v.plot || '' };
      });
      return store[cat];
    });
  }
  function catalog(kind, q) {
    var cat = q.cat || 'all', sort = q.sort || 'added', off = Number(q.offset) || 0, lim = Number(q.limit) || 70;
    var cats = L.cats[kind].map(function (c) { return c.id; });
    // « tout » : sans serveur, on ne lit pas tout le catalogue (trop lourd pour la TV) : la première catégorie
    // de chaque abonnement, plus celles déjà ouvertes
    var want = cat === 'all' ? cats.filter(function (c, i) {
      var store = kind === 'vod' ? L.vod : L.series;
      return store[c] || L.cats[kind].filter(function (x, j) { return j < i && x.src === L.cats[kind][i].src; }).length === 0;
    }) : [cat];
    return Promise.all(want.map(function (c) { return catItems(kind, c).catch(function () { return []; }); })).then(function (lists) {
      var items = [].concat.apply([], lists);
      if (sort === 'name') items = items.slice().sort(function (a, b) { return a.name.localeCompare(b.name); });
      else if (sort === 'rating') items = items.slice().sort(function (a, b) { return b.rating - a.rating; });
      else items = items.slice().sort(function (a, b) { return b.added - a.added; });
      return { total: items.length, items: items.slice(off, off + lim).map(function (it) {
        var o = { kind: it.kind, id: it.id, name: it.name, poster: it.poster, src: it.src, vtags: [], rating: it.rating, added: it.added,
          progress: it.kind === 'movie' ? progOf('movie', it.id) : null };
        if (it.kind === 'series') o.genre = it.genre || '';
        return marks(o);
      }) };
    });
  }
  function findItem(kind, id) {
    var store = kind === 'vod' ? L.vod : L.series, hit = null;
    Object.keys(store).forEach(function (k) { store[k].forEach(function (x) { if (x.id === Number(id)) hit = x; }); });
    if (!hit) {
      var sp = split(id), m = L.m3u[sp[0]];
      if (m) (kind === 'vod' ? m.vod : m.series).forEach(function (x) { if (x.id === Number(id)) hit = x; });
    }
    return hit;
  }
  function movie(id) {
    var sp = split(id), p = sub(sp[0]), base = findItem('vod', id) || { name: '', poster: '', ext: 'mp4', rating: 0, added: 0 };
    var out = marks({ kind: 'movie', id: Number(id), name: base.name, poster: base.poster, src: sp[0], vtags: [], rating: base.rating,
      added: base.added, progress: progOf('movie', id), plot: '', genre: '', year: '', duration: 0, director: '', cast: '',
      backdrop: '', trailer: '', library: null, logo: '', people: [], downloadable: false, others: [], ext: base.ext });
    if (!p || p.type !== 'xtream') return Promise.resolve(out);
    return xt(p, 'get_vod_info', { vod_id: sp[1] }).then(function (d) {
      var i = (d && d.info) || {}, md = (d && d.movie_data) || {};
      out.name = out.name || md.name || i.name || '';
      out.poster = out.poster || i.movie_image || i.cover_big || '';
      out.plot = i.plot || i.description || ''; out.genre = i.genre || ''; out.director = i.director || '';
      out.cast = i.cast || i.actors || ''; out.year = String(i.releasedate || i.release_date || '').slice(0, 4);
      out.duration = Math.round((Number(i.duration_secs) || 0) / 60) || null; out.rating = Number(i.rating) || out.rating;
      out.backdrop = (i.backdrop_path && i.backdrop_path[0]) || out.poster;
      out.ext = md.container_extension || out.ext;
      out.people = String(out.cast).split(',').filter(function (x) { return x.trim(); }).slice(0, 15)
        .map(function (n) { return { name: n.trim(), role: '', photo: '' }; });
      return out;
    }).catch(function () { return out; });
  }
  function series(id) {
    var sp = split(id), p = sub(sp[0]), base = findItem('series', id) || { name: '', poster: '', rating: 0 };
    var out = marks({ kind: 'series', id: Number(id), name: base.name, poster: base.poster, src: sp[0], vtags: [], genre: base.genre || '',
      rating: base.rating, plot: base.plot || '', backdrop: '', seasons: [], resume: null, trailer: '', director: '', cast: '',
      library: null, logo: '', people: [], downloadable: false, others: [] });
    function resume() {
      var pr = progress(), best = null;
      Object.keys(pr).forEach(function (k) { var x = pr[k]; if (x.kind === 'episode' && x.series_id === Number(id) && (!best || x.updated > best.updated)) best = x; });
      if (best) out.resume = { episode_id: best.id, position: best.position };
      out.seasons.forEach(function (s) { s.episodes.forEach(function (e) { e.progress = progOf('episode', e.id); }); });
      return out;
    }
    if (p && p.type === 'm3u') {
      var seasons = base.seasons || {};
      out.seasons = Object.keys(seasons).map(Number).sort(function (a, b) { return a - b; }).map(function (n) {
        return { season: n, episodes: seasons[n].slice().sort(function (a, b) { return a.episode - b.episode; }) };
      });
      return Promise.resolve(resume());
    }
    if (!p) return Promise.resolve(out);
    return xt(p, 'get_series_info', { series_id: sp[1] }).then(function (d) {
      var i = (d && d.info) || {}, eps = (d && d.episodes) || {};
      out.name = out.name || i.name || ''; out.poster = out.poster || i.cover || '';
      out.plot = i.plot || out.plot; out.genre = i.genre || out.genre; out.director = i.director || ''; out.cast = i.cast || '';
      out.backdrop = (i.backdrop_path && i.backdrop_path[0]) || out.poster; out.rating = Number(i.rating) || out.rating;
      out.people = String(out.cast).split(',').filter(function (x) { return x.trim(); }).slice(0, 15)
        .map(function (n) { return { name: n.trim(), role: '', photo: '' }; });
      var list = Array.isArray(eps) ? { 1: eps } : eps;
      out.seasons = Object.keys(list).map(Number).sort(function (a, b) { return a - b; }).map(function (n) {
        return { season: n, episodes: (list[n] || list[String(n)] || []).map(function (e) {
          var ei = e.info || {};
          L.eps[gid(sp[0], e.id)] = { season: n, episode: Number(e.episode_num) || 0, title: e.title || '' };
          return { id: gid(sp[0], e.id), episode: Number(e.episode_num) || 0, title: e.title || '', plot: ei.plot || '',
            duration: Math.round((Number(ei.duration_secs) || 0) / 60) || null, thumb: ei.movie_image || '', ext: e.container_extension || 'mp4', progress: null };
        }) };
      });
      return resume();
    }).catch(function () { return out; });
  }
  function streamUrl(kind, id, ext) {
    var sp = split(id), p = sub(sp[0]);
    if (!p) throw err(404, 'abonnement inconnu');
    if (p.type === 'm3u') {
      var u = (L.m3u[sp[0]] || { urls: {} }).urls[sp[1]];
      if (!u) throw err(404, 'flux introuvable');
      return u;
    }
    if (kind === 'live') return p.server + '/live/' + path(p) + '/' + sp[1] + '.' + (p.live_format || 'ts');
    if (kind === 'movie') return p.server + '/movie/' + path(p) + '/' + sp[1] + '.' + (ext || 'mp4');
    return p.server + '/series/' + path(p) + '/' + sp[1] + '.' + (ext || 'mp4');
  }
  // la chaîne, puis ses sources de secours (choisies dans les réglages de la TV), sans celles qui viennent de couper
  function play(q) {
    var kind = q.kind || 'live', id = Number(q.id);
    if (kind === 'live') {
      var alts = (backups()[id] || []).filter(function (a) { return L.byId[a]; });
      var skip = (q.skip || '').split(',').filter(Boolean).map(Number);
      var all = [id].concat(alts), todo = all.filter(function (x) { return skip.indexOf(x) < 0; });
      if (!todo.length) throw err(503, 'toutes les sources de cette chaîne ont échoué');
      var pick = todo[0], d = { url: streamUrl('live', pick) };
      if (!q.preview) {
        var rc = S('recent', []).filter(function (x) { return x !== id; }); rc.unshift(id); W('recent', rc.slice(0, 12));
      }
      if (alts.length || skip.length) {
        var c = L.byId[pick] || {}, p = sub(c.src) || {};
        d.source = { id: pick, name: c.name, provider: p.name || '', quality: quality(c.orig_name), fails: 0,
          index: all.indexOf(pick), total: all.length, backup: pick !== id, left: todo.length - 1 };
        d.sources = all.length;
      }
      return d;
    }
    if (kind === 'movie') {
      var it = findItem('vod', id), ext = q.ext || (it && it.ext) || 'mp4';
      var pm = progOf('movie', id);
      return { url: streamUrl('movie', id, ext), start: pm && !pm.done ? pm.position : 0 };
    }
    if (kind === 'episode') {
      var pe = progOf('episode', id);
      return { url: streamUrl('episode', id, q.ext), start: pe && !pe.done ? pe.position : 0 };
    }
    throw err(501, 'Indisponible sans serveur');
  }

  function saveProgress(b) {
    var pr = progress(), key = b.kind + ':' + b.id, it = null;
    if (b.kind === 'movie') it = findItem('vod', b.id);
    var o = pr[key] || {};
    o.kind = b.kind; o.id = Number(b.id); o.position = b.position; o.duration = b.duration; o.updated = Math.floor(Date.now() / 1000);
    if (b.kind === 'episode') {
      o.series_id = Number(b.series_id);
      var ep = L.eps[Number(b.id)];
      if (ep) { o.season = ep.season; o.episode = ep.episode; o.ep_title = ep.title; }
    }
    if (it) { o.name = it.name; o.poster = it.poster; }
    if (b.kind === 'episode') {
      var sh = findItem('series', b.series_id);
      if (sh) { o.name = sh.name; o.poster = sh.poster; }
      if (b.name) o.name = b.name;
    }
    pr[key] = o;
    // garder les 200 dernières reprises
    var keys = Object.keys(pr).sort(function (a, c) { return pr[c].updated - pr[a].updated; });
    keys.slice(200).forEach(function (k) { delete pr[k]; });
    W('progress', pr);
    return { ok: true };
  }
  function history(filter) {
    var pr = progress(), bySeries = {}, out = [];
    Object.keys(pr).forEach(function (k) {
      var x = pr[k];
      if (x.kind === 'movie' && (filter === 'all' || filter === 'movie' || !filter)) {
        out.push({ kind: 'movie', id: x.id, name: x.name || '', poster: x.poster || '', progress: progOf('movie', x.id), updated: x.updated });
      } else if (x.kind === 'episode' && (filter === 'all' || filter === 'series' || !filter)) {
        var b = bySeries[x.series_id];
        if (!b || x.updated > b.updated) bySeries[x.series_id] = x;
      }
    });
    Object.keys(bySeries).forEach(function (sid) {
      var x = bySeries[sid];
      out.push({ kind: 'series', id: Number(sid), name: x.name || '', poster: x.poster || '', episode_id: x.id, season: x.season || 0,
        episode: x.episode || 0, episode_title: x.ep_title || '', progress: progOf('episode', x.id), updated: x.updated });
    });
    out.sort(function (a, b) { return b.updated - a.updated; });
    return out;
  }

  /* ---------- l'aiguillage des demandes ---------- */
  function handle(method, p, body) {
    var q = qs(p), route = p.split('?')[0];
    var go = function () { return Promise.resolve().then(function () { return answer(method, route, q, body || {}); }); };
    if (route === '/api/status' || route === '/api/home/prefs' || route === '/api/lock' || route === '/api/beat') return go();
    return (L.ready || load()).then(go);
  }
  function providersOut() {
    return L.subs.map(function (p, i) {
      var ui = (L.info[p.src] || {}).user_info || {}, exp = Number(ui.exp_date) || 0;
      return { src: p.src, id: 'p' + p.src, name: p.name, letter: p.letter, color: p.color,
        live: L.live.filter(function (c) { return c.src === p.src; }).length, vod: null, series: null, last_sync: L.loadedAt, status: 'ok',
        account: ui.status ? { status: ui.status, expires: exp, days_left: exp ? Math.max(0, Math.floor((exp - Date.now() / 1000) / 86400)) : 0,
          active_cons: Number(ui.active_cons) || 0, max_connections: Number(ui.max_connections) || 0 } : null };
    });
  }
  function answer(method, r, q, b) {
    var now = Math.floor(Date.now() / 1000);
    switch (r) {
      case '/api/status':
        return { now: now, local: true, catalog_sync: L.loadedAt, syncing: !L.loadedAt, version: VERSION, setup: false,
          counts: { live: L.live.length, vod: 0, series: 0, epg: 0 },
          providers: L.subs.map(function (p) { return { src: p.src, name: p.name, letter: p.letter, color: p.color }; }) };
      case '/api/home/prefs': return { lang: LANG, deco: S('deco', true), bouquets: { vod: [], series: [] }, choices: { vod: [], series: [] } };
      case '/api/lock': return { pin: false, open: false, locked: { live: [], vod: [], series: [] } };
      case '/api/beat': case '/api/live/fail': return { ok: true };
      case '/api/providers': return { providers: providersOut(), now: now };
      case '/api/home': {
        var f = liveList('fav').map(chan), rc = S('recent', []).map(function (id) { return L.byId[id]; }).filter(Boolean).slice(0, 10).map(chan);
        var cont = history('all').filter(function (x) { return x.progress && !x.progress.done; }).slice(0, 12);
        // nouveautés : les plus récents des catégories déjà lues (la première de chaque abonnement au démarrage)
        return Promise.all([withNow(liveList('fav')),
          catalog('vod', { cat: 'all', limit: 10 }).catch(function () { return { items: [] }; }),
          catalog('series', { cat: 'all', limit: 10 }).catch(function () { return { items: [] }; })]).then(function (r) {
          var hero = r[1].items.slice(0, 6).concat(r[2].items.slice(0, 4)).filter(function (x) { return x.poster; }).map(function (x) {
            return { kind: x.kind, id: x.id, name: x.name, poster: x.poster, backdrop: x.poster, poster_only: true, poster_big: x.poster,
              plot: '', rating: x.rating, year: '', genre: x.genre || '', added: x.added, local: false };
          });
          return { now: now, continue: cont, channels: liveList('fav').map(chan), recent_channels: rc, hero: hero,
            recent_movies: r[1].items, recent_series: r[2].items };
        });
      }
      case '/api/categories': {
        var k = q.kind || 'live';
        return (L.cats[k] || []).map(function (c) {
          return { id: c.id, name: c.name, orig_name: c.orig_name, count: c.count, src: c.src, own: false, hidden: false, manual: false, locked: false };
        });
      }
      case '/api/live': {
        var list = liveList(q.cat, q.src);
        return withNow(list).then(function () { return { now: now, channels: list.map(chan) }; });
      }
      case '/api/guide': {
        var all = liveList(q.cat, q.src), off = Number(q.offset) || 0, lim = Number(q.limit) || 40;
        var page = all.slice(off, off + lim), start = Number(q.start) || now, hours = Number(q.hours) || 2;
        return pool(page, 6, function (c) { return epgOf(c, 12); }).then(function (lists) {
          return { now: now, start: start, hours: hours, total: all.length, channels: page.map(function (c, i) {
            var o = chan(c);
            o.programmes = (lists[i] || []).filter(function (x) { return x.stop > start && x.start < start + hours * 3600; });
            return o;
          }) };
        });
      }
      case '/api/channel': {
        var c = L.byId[Number(q.id)];
        if (!c) throw err(404, 'chaîne inconnue');
        return epgOf(c, 4).then(function (l) {
          var o = chan(c), nn = nowNext(l), cc = L.cats.live.filter(function (x) { return x.id === c.cat; })[0];
          o.now = nn.now; o.next = nn.next; o.guide_name = c.name; o.cat_name = cc ? cc.name : ''; o.provider = (sub(c.src) || {}).name || '';
          o.others = [];
          return o;
        });
      }
      case '/api/epg': {
        var ch = L.byId[Number(q.id)];
        if (!ch) return { now: now, programmes: [] };
        return epgOf(ch, 12).then(function (l) {
          var from = now - (Number(q.back) || 0) * 3600;
          return { now: now, programmes: l.filter(function (x) { return x.stop > from; }) };
        });
      }
      case '/api/play': return play(q);
      case '/api/favchannels': {
        var fl = favs().filter(function (x) { return x !== Number(b.id); });
        if (b.on) fl.push(Number(b.id));
        W('favs', fl); return { ok: true };
      }
      case '/api/vod': return catalog('vod', q);
      case '/api/series': return catalog('series', q);
      case '/api/movie': return movie(q.id);
      case '/api/series/detail': return series(q.id);
      case '/api/progress': return saveProgress(b);
      case '/api/history':
        if (method === 'DELETE') {
          if (q.kind) {
            var pr = progress();
            Object.keys(pr).forEach(function (key) {
              var x = pr[key];
              if ((q.kind === 'movie' && x.kind === 'movie' && x.id === Number(q.id)) ||
                  (q.kind === 'series' && x.kind === 'episode' && x.series_id === Number(q.id))) delete pr[key];
            });
            W('progress', pr);
          } else W('progress', {});
          return { ok: true };
        }
        return { now: now, items: history(q.filter) };
      case '/api/watchlist': {
        var w = wl();
        if (method === 'DELETE') { W('watchlist', w.filter(function (x) { return !(x.kind === q.kind && x.id === Number(q.id)); })); return { ok: true }; }
        if (method === 'POST') {
          var it = w.filter(function (x) { return x.kind === b.kind && x.id === Number(b.id); })[0];
          if (!it) {
            var src = b.kind === 'movie' ? findItem('vod', b.id) : findItem('series', b.id);
            it = { kind: b.kind, id: Number(b.id), name: src ? src.name : '', poster: src ? src.poster : '', added: now }; w.unshift(it);
          }
          it.fav = !!b.fav; W('watchlist', w); return { ok: true };
        }
        var items = w.filter(function (x) { return !q.filter || q.filter === 'all' || (q.filter === 'fav' ? x.fav : x.kind === q.filter); });
        return { now: now, items: items };
      }
      case '/api/search': {
        var t = norm(q.q);
        if (t.length < 2) return { live: [], progs: [], vod: [], series: [] };
        var lv = L.live.filter(function (c) { return norm(c.name).indexOf(t) > -1; }).slice(0, 60);
        function inStore(store, kind) {
          var out = [], seen = {};
          Object.keys(store).forEach(function (k) { store[k].forEach(function (x) { if (!seen[x.id] && norm(x.name).indexOf(t) > -1) { seen[x.id] = 1; out.push(x); } }); });
          Object.keys(L.m3u).forEach(function (s) { (L.m3u[s][kind] || []).forEach(function (x) { if (!seen[x.id] && norm(x.name).indexOf(t) > -1) { seen[x.id] = 1; out.push(x); } }); });
          return out.slice(0, 60).map(function (x) { return marks({ kind: x.kind, id: x.id, name: x.name, poster: x.poster, src: x.src, vtags: [], rating: x.rating || 0 }); });
        }
        return withNow(lv.slice(0, 30)).then(function () {
          return { live: lv.map(chan), progs: [], vod: inStore(L.vod, 'vod'), series: inStore(L.series, 'series') };
        });
      }
      case '/api/replay': return { now: now, days: 0, programmes: [] };
      case '/api/recordings/live': return { chans: {} };
      case '/api/keep/series': return { refs: {} };
    }
    throw err(501, 'Indisponible sans serveur');
  }

  /* ---------- mise en route ---------- */
  L.init = function () {
    L.on = Store.get('mode', 'server') === 'local';
    L.subs = S('subs', []).map(function (p, i) { p.src = p.src || i + 1; return p; });
    L.colors();
    if (L.on) document.body.classList.add('no-server');
  };
  L.colors = function () {
    var taken = {};
    L.subs.forEach(function (p, i) {
      if (!p.letter) {
        var l = (p.name || '?').replace(/[^A-Za-z0-9]/g, '').charAt(0).toUpperCase() || String(i + 1);
        if (taken[l]) l = l + (i + 1);
        p.letter = l;
      }
      taken[p.letter] = 1;
      if (!p.color) p.color = PALETTE[i % PALETTE.length];
    });
  };
  L.setMode = function (local) {
    Store.set('mode', local ? 'local' : 'server');
    L.on = local; L.ready = null;
    document.body.classList.toggle('no-server', local);
    LiveUrls.clear();
  };
  L.saveSubs = function (list) {
    L.subs = list.map(cleanSub);
    L.subs.forEach(function (p, i) { p.src = list[i].src || 0; });
    var used = {};
    L.subs.forEach(function (p) { if (p.src) used[p.src] = 1; });
    var nx = 1;
    L.subs.forEach(function (p) { if (!p.src) { while (used[nx]) nx++; p.src = nx; used[nx] = 1; } });
    L.colors();
    W('subs', L.subs); L.ready = null;
  };
  L.addSub = function (x) { L.saveSubs(L.subs.concat([x])); };
  L.removeSub = function (src) { L.saveSubs(L.subs.filter(function (p) { return p.src !== src; })); };
  // abonnements, secours et favoris du serveur Luciole, avant de s'en passer
  L.copyFromServer = function () {
    return API.req('GET', '/api/standalone/export', null, API.base).then(function (d) {
      var list = (d.subs || []).map(function (x) { var p = cleanSub(x); p.src = x.src; return p; });
      L.subs = list; L.colors(); W('subs', L.subs);
      W('backups', d.backups || {});
      if (d.favs && d.favs.length) W('favs', d.favs);
      L.ready = null;
      return list.length;
    });
  };
  // essai d'un abonnement saisi : il répond, et combien de chaînes
  L.test = function (x) {
    var p = cleanSub(x); p.src = 99;
    if (p.type === 'm3u') return get(p.m3u, 60000, true).then(function (t) {
      if (t.indexOf('#EXT') < 0) throw err(400, 'ce n’est pas une liste M3U');
      return tr('{n} entrées', { n: (t.match(/#EXTINF/g) || []).length });
    });
    if (!p.server || !p.user) return Promise.reject(err(400, 'adresse et identifiant attendus'));
    return xt(p, '').then(function (d) {
      var ui = (d && d.user_info) || {};
      if (!ui.auth && ui.auth !== undefined && Number(ui.auth) !== 1) throw err(401, 'identifiants refusés');
      return tr('compte {s}', { s: ui.status || '?' });
    });
  };
  L.reload = function () { L.ready = null; return load(); };
  // sources de secours, réglées sur la TV
  L.backupsOf = function (id) { return (backups()[id] || []).map(function (a) { return L.byId[a]; }).filter(Boolean).map(chan); };
  L.setBackups = function (id, list) { var b = backups(); if (list.length) b[id] = list; else delete b[id]; W('backups', b); LiveUrls.drop(id); };
  L.suggest = function (id) {
    var c = L.byId[id], n = c ? norm(c.name) : '';
    if (!n) return [];
    var have = backups()[id] || [];
    return L.live.filter(function (x) { return x.id !== id && have.indexOf(x.id) < 0 && norm(x.name) === n; }).slice(0, 12).map(chan);
  };
  L.find = function (text) {
    var t = norm(text);
    if (t.length < 2) return [];
    return L.live.filter(function (c) { return norm(c.name).indexOf(t) > -1; }).slice(0, 40).map(chan);
  };
  L.chan = function (id) { return L.byId[id] ? chan(L.byId[id]) : null; };
  L.withChannels = function () { return L.ready || load(); };
  L.handle = handle;
  L.provName = function (src) { return (sub(src) || {}).name || ''; };
  return L;
})();
