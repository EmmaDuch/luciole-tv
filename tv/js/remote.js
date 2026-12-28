/* Luciole — télécommande par le serveur : un autre outil (domotique…) voit ce que la TV lit et
   lui envoie des ordres (lire une chaîne, un film, un épisode ; chaîne + / − ; pause ; arrêt).
   La TV attend ses ordres par une longue requête au serveur, et lui dit ce qu'elle lit quand ça change. */
'use strict';

var Remote = {
  player: null,          // l'écran de lecture en cours (il s'inscrit lui-même) : { kind, id, series, zap, pick, toggle, close }
  running: false, fails: 0, lastSent: '', beatTimer: null,

  id: function () {
    var id = Store.get('remoteId', '');
    if (!id) { id = 'tv-' + Math.random().toString(36).slice(2, 10); Store.set('remoteId', id); }
    return id;
  },
  name: function () {
    var n = Store.get('remoteName', '');
    if (n) return n;
    try { if (window.webapis && webapis.productinfo) return 'Téléviseur ' + webapis.productinfo.getRealModel(); } catch (e) { /* PC */ }
    return IS_TV ? 'Téléviseur' : 'Navigateur (appli TV)';
  },

  start: function () {
    if (this.running || (window.Local && Local.on) || !API.base) return;
    this.running = true;
    this.loop();
    this.report(true);
    var self = this;
    this.beatTimer = setInterval(function () { self.report(true); }, 30000);   // position et « toujours là »
  },

  loop: function () {
    var self = this;
    if (!this.running || !API.base || (window.Local && Local.on)) { this.running = false; return; }
    var ctrl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, 40000);
    var headers = {};
    if (API.token) headers['X-Luciole-Token'] = API.token;
    fetch(API.base + '/api/remote/poll?wait=25&kind=tv&dev=' + encodeURIComponent(this.id()) +
          '&name=' + encodeURIComponent(this.name()), { headers: headers, signal: ctrl ? ctrl.signal : undefined })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)); })
      .then(function (d) {
        clearTimeout(timer); self.fails = 0;
        (d.cmds || []).forEach(function (c) { try { self.run(c); } catch (e) { /* ordre suivant */ } });
        setTimeout(function () { self.loop(); }, 50);
      }, function () {
        clearTimeout(timer);
        // serveur arrêté ou injoignable : on réessaie de plus en plus tard (au plus toutes les minutes)
        self.fails++;
        setTimeout(function () { self.loop(); }, Math.min(60000, 2000 * self.fails));
      });
  },

  /* ce que la TV lit, envoyé au serveur quand ça change (force : même sans changement, toutes les 30 s) */
  report: function (force) {
    if (!this.running) return;
    var p = this.player, st = 'idle', media = null;
    if (p && p.id) {
      st = Player.state === 'idle' ? 'buffering' : (Player.isPlaying() ? 'playing' : 'paused');
      media = { kind: p.kind, id: p.id };
      if (p.series) media.series = p.series;
      if (p.title) media.title = p.title;
      if (p.kind !== 'live') { media.position = Math.round(Player.position() || 0); media.duration = Math.round(Player.duration() || 0); }
    }
    var key = st + '|' + (media ? media.kind + ':' + media.id : '');
    if (!force && key === this.lastSent) return;
    this.lastSent = key;
    API.post('/api/remote/state', { dev: this.id(), name: this.name(), kind: 'tv', state: st, media: media }).catch(function () {});
  },
  set: function (player) { this.player = player; this.report(); },
  leave: function (player) { if (this.player === player) { this.player = null; this.report(); } },

  /* remix 135 : avant d'ouvrir un autre lecteur, on ferme tous ceux de la pile (et les écrans au-dessus) :
     un lecteur resté caché dessous reprenait la main et relançait sa chaîne par-dessus le film */
  closePlayers: function () {
    var i = Router.stack.findIndex(function (x) { return x.name === 'player'; });
    if (i < 1) return;
    while (Router.overlays.length) Router.closeOverlay();
    while (Router.stack.length > i) { if (!Router.back()) break; }
  },

  /* un ordre reçu */
  run: function (c) {
    var p = this.player;
    if (window.Saver && Saver.key) Saver.key(-1);                 // l'économiseur d'écran s'en va
    if (c.cmd === 'pause' || c.cmd === 'resume') { if (p && p.toggle) p.toggle(c.cmd === 'resume'); return; }
    if (c.cmd === 'stop') { if (p && p.close) p.close(); return; }
    if (c.cmd === 'next' || c.cmd === 'prev') {
      if (p && p.zap) p.zap(c.cmd === 'next' ? 1 : -1);
      else if (Now.channel) App.resumeNow();
      return;
    }
    if (c.cmd !== 'play') return;
    while (Router.overlays.length) Router.closeOverlay();
    if (c.kind === 'live') {
      if (p && p.pick && Router.screen() === p.screen && p.pick(c.id)) return;   // déjà dans le lecteur : on zappe
      API.get('/api/live?cat=all').then(function (d) {
        Remote.closePlayers();
        var i = d.channels.findIndex(function (x) { return x.id === c.id; });
        if (i >= 0) return App.playLive(d.channels, i);
        return API.get('/api/channel?id=' + c.id).then(function (ch) { App.playLive([ch], 0); });
      }).catch(function (e) { Toast.show(e.message); });
    } else if (c.kind === 'movie') {
      API.get('/api/movie?id=' + c.id).then(function (m) {
        Remote.closePlayers();
        App.playMovie(m, !!c.start);
      }).catch(function (e) { Toast.show(e.message); });
    } else if (c.kind === 'episode') {
      API.get('/api/series/detail?id=' + c.series).then(function (d) {
        var flat = flattenEpisodes(d);
        var i = flat.findIndex(function (e) { return e.id === c.id; });
        Remote.closePlayers();
        App.playEpisodes({ id: d.id, name: d.name, poster: d.poster, backdrop: d.backdrop }, flat, Math.max(0, i), !!c.start);
      }).catch(function (e) { Toast.show(e.message); });
    }
  }
};
