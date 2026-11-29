/* Luciole — lecteur de la page web (remix).
 *
 * Trois lecteurs au choix, comme dans IPTVnator : HTML5 (celui du navigateur), Video.js et ArtPlayer.
 * Deux façons de lire :
 *   - « direct » : le serveur passe le flux tel quel et le navigateur le décode (mpegts.js pour le direct en .ts) :
 *     démarrage rapide ;
 *   - « mp4 » : ffmpeg, sur le serveur, recopie le flux en MP4 (son converti en AAC) : plus lent à démarrer,
 *     mais lit ce que le navigateur ne sait pas lire (son AC3, .mkv…).
 * En automatique, on essaie « direct » et on repasse tout seul par ffmpeg si rien ne démarre.
 *
 * Video.js, ArtPlayer et mpegts.js sont chargés depuis un CDN (jsDelivr) par le navigateur. Sans internet,
 * on reste sur le lecteur HTML5 et ffmpeg, qui marchent sans rien charger.
 */
(function () {
  'use strict';
  var CDN = 'https://cdn.jsdelivr.net/npm/';
  var LIB = {
    mpegts: { js: CDN + 'mpegts.js@1.7.3/dist/mpegts.js', ok: function () { return window.mpegts; } },
    videojs: { js: CDN + 'video.js@8.17.4/dist/video.min.js', css: CDN + 'video.js@8.17.4/dist/video-js.min.css',
               ok: function () { return window.videojs; } },
    artplayer: { js: CDN + 'artplayer@5.2.1/dist/artplayer.js', ok: function () { return window.Artplayer; } }
  };
  var loading = {};
  function lib(name) {
    var L = LIB[name];
    if (L.ok()) return Promise.resolve(L.ok());
    if (loading[name]) return loading[name];
    loading[name] = new Promise(function (res, rej) {
      if (L.css) { var l = document.createElement('link'); l.rel = 'stylesheet'; l.href = L.css; document.head.appendChild(l); }
      var s = document.createElement('script');
      s.src = L.js; s.async = true;
      var t = setTimeout(function () { rej(new Error('délai dépassé')); }, 12000);
      s.onload = function () { clearTimeout(t); if (L.ok()) res(L.ok()); else rej(new Error('bibliothèque vide')); };
      s.onerror = function () { clearTimeout(t); rej(new Error('CDN injoignable')); };
      document.head.appendChild(s);
    }).catch(function (e) { loading[name] = null; throw e; });
    return loading[name];
  }
  function get(k, d) { try { var v = JSON.parse(localStorage.getItem('luciole.web.' + k)); return v == null ? d : v; } catch (e) { return d; } }
  function prefs() { return { player: get('player', 'html5'), relay: get('relay', 'auto') }; }

  /* Un lecteur dans une boîte. spec : { direct, mp4, type: 'ts'|'file'|'mp4', live, start, token,
     onState(texte|''), onFail(texte), onTime(position, durée), onVideo(élément vidéo), forceMp4 } */
  function create(box) {
    var cur = null, gen = 0;

    function withToken(u, tok) { return tok ? u + (u.indexOf('?') < 0 ? '?' : '&') + 'token=' + encodeURIComponent(tok) : u; }

    function teardown() {
      if (!cur) return;
      var c = cur; cur = null;
      clearTimeout(c.timer); clearInterval(c.tick);
      try { if (c.ts) { c.ts.pause(); c.ts.unload(); c.ts.detachMediaElement(); c.ts.destroy(); } } catch (e) { /* déjà fermé */ }
      try { if (c.vjs) c.vjs.dispose(); } catch (e) { /* déjà fermé */ }
      try { if (c.art) c.art.destroy(false); } catch (e) { /* déjà fermé */ }
      // couper vraiment la connexion : sans ça le navigateur la garde et l'abonnement reste occupé
      try { if (c.video) { c.video.pause(); c.video.removeAttribute('src'); c.video.load(); } } catch (e) { /* rien */ }
      box.innerHTML = '';
    }

    function tsPlayer(video, url, live) {
      var p = window.mpegts.createPlayer({ type: 'mpegts', isLive: !!live, url: url },
        { enableWorker: true, lazyLoad: false, liveBufferLatencyChasing: !!live, autoCleanupSourceBuffer: true });
      p.attachMediaElement(video); p.load();
      var r = p.play(); if (r && r.catch) r.catch(function () {});
      return p;
    }

    /* une tentative : mode 'direct' ou 'mp4' */
    function attempt(spec, mode, my) {
      var P = prefs();
      var url, kind;
      if (mode === 'mp4') {
        url = spec.mp4 + (!spec.live && spec.start ? '&ss=' + Math.floor(spec.start) : '');
        kind = 'file'; spec.offset = !spec.live && spec.start ? Math.floor(spec.start) : 0;
      } else { url = spec.direct; kind = spec.type === 'ts' ? 'ts' : 'file'; spec.offset = 0; }
      url = withToken(url + (url.indexOf('?') < 0 ? '?' : '&') + 't=' + Date.now(), spec.token);
      spec.mode = mode;
      spec.onState && spec.onState(mode === 'mp4' ? 'Conversion par le serveur…' : 'Connexion…');

      var needs = [];
      if (kind === 'ts') needs.push(lib('mpegts'));
      if (P.player === 'videojs') needs.push(lib('videojs'));
      if (P.player === 'artplayer') needs.push(lib('artplayer'));
      return Promise.all(needs).catch(function () {
        // pas de CDN : lecteur HTML5 ; et le .ts direct ne peut pas se lire sans mpegts.js
        if (kind === 'ts') throw new Error('nolib');
        P.player = 'html5';
      }).then(function () {
        if (my !== gen) return;
        teardown();
        var c = cur = { spec: spec, kind: kind };
        var started = false;
        function ok() {
          if (started) return; started = true; clearTimeout(c.timer);
          spec.onState && spec.onState('');
          // reprise d'un film en direct : on avance une fois les métadonnées connues
          if (mode === 'direct' && kind === 'file' && spec.start && c.video && !c.seeked) {
            c.seeked = true; try { c.video.currentTime = spec.start; } catch (e) { /* rien */ }
          }
        }
        function bad() { if (my !== gen) return; clearTimeout(c.timer); fail(spec, mode, my); }

        if (P.player === 'artplayer') {
          var holder = document.createElement('div'); holder.className = 'wp-art'; box.appendChild(holder);
          var opts = { container: holder, url: url, autoplay: true, isLive: !!spec.live, setting: true, pip: true,
            fullscreen: true, fullscreenWeb: true, playbackRate: !spec.live, autoSize: false, theme: getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#B6F23A' };
          if (kind === 'ts') {
            opts.type = 'mpegts';
            opts.customType = { mpegts: function (video, u) { c.ts = tsPlayer(video, u, spec.live); } };
          }
          c.art = new window.Artplayer(opts);
          c.video = c.art.video;
          c.art.on('video:playing', ok);
          c.art.on('video:error', bad);
          spec.onVideo && spec.onVideo(c.video);
        } else {
          var v = document.createElement('video');
          v.setAttribute('playsinline', ''); v.autoplay = true; v.controls = spec.controls !== false;
          if (P.player === 'videojs') v.className = 'video-js vjs-big-play-centered vjs-fill';
          box.appendChild(v);
          c.video = v;
          if (P.player === 'videojs') {
            c.vjs = window.videojs(v, { controls: true, autoplay: true, fill: true, liveui: !!spec.live,
              playbackRates: spec.live ? undefined : [0.75, 1, 1.25, 1.5, 2] });
            c.video = c.vjs.tech(true).el();
            if (kind === 'ts') c.ts = tsPlayer(c.video, url, spec.live);
            else c.vjs.src({ src: url, type: 'video/mp4' });
            c.vjs.on('playing', ok); c.vjs.on('error', bad);
          } else {
            if (kind === 'ts') c.ts = tsPlayer(v, url, spec.live);
            else { v.src = url; var r = v.play(); if (r && r.catch) r.catch(function () {}); }
            v.addEventListener('playing', ok); v.addEventListener('error', bad);
          }
          spec.onVideo && spec.onVideo(c.video);      // la page y accroche ses sous-titres
        }
        if (c.ts && window.mpegts) c.ts.on(window.mpegts.Events.ERROR, bad);
        // rien au bout de 15 s : on considère que ça ne marche pas
        c.timer = setTimeout(function () { if (!started) bad(); }, 15000);
        c.tick = setInterval(function () {
          var vv = c.video;
          if (!vv || spec.live || !spec.onTime) return;
          var d = isFinite(vv.duration) && vv.duration > 0 && mode === 'direct' ? vv.duration : (spec.duration || 0);
          if (vv.currentTime > 0) spec.onTime((spec.offset || 0) + vv.currentTime, d);
        }, 15000);
        var vid = c.video;
        if (vid) vid.addEventListener('waiting', function () { if (started) spec.onState && spec.onState('Mise en mémoire…'); });
        if (vid) vid.addEventListener('playing', function () { spec.onState && spec.onState(''); });
      }).catch(function (e) {
        if (my !== gen) return;
        fail(spec, mode, my, e && e.message === 'nolib');
      });
    }

    function fail(spec, mode, my) {
      var P = prefs();
      if (mode === 'direct' && spec.ffmpeg !== false && P.relay !== 'direct') {
        spec.onState && spec.onState('Le navigateur ne lit pas ce flux tel quel : conversion par le serveur…');
        return attempt(spec, 'mp4', my);
      }
      teardown();
      spec.onFail && spec.onFail(mode === 'mp4'
        ? 'Lecture impossible, même convertie par le serveur (abonnement occupé ou flux indisponible).'
        : 'Lecture impossible en direct, et la conversion par ffmpeg est désactivée.');
    }

    return {
      load: function (spec) {
        var my = ++gen, P = prefs();
        // forceMp4 : une piste son ou des sous-titres choisis, que seul ffmpeg sait extraire
        var mode = P.relay === 'ffmpeg' || spec.type === 'mp4' || spec.forceMp4 || !spec.direct ? 'mp4' : 'direct';
        return attempt(spec, mode, my);
      },
      position: function () {
        var c = cur;
        return c && c.video ? (c.spec.offset || 0) + (c.video.currentTime || 0) : 0;
      },
      duration: function () {
        var c = cur;
        if (!c || !c.video) return 0;
        return isFinite(c.video.duration) && c.spec.mode === 'direct' ? c.video.duration : (c.spec.duration || 0);
      },
      /* avancer : dans un fichier lu tel quel, le navigateur saute lui-même ; sinon (copie par ffmpeg) la page
         relance la lecture avec ss — seek() répond false dans ce cas */
      seek: function (t) {
        var c = cur;
        if (!c || !c.video || c.spec.mode !== 'direct' || c.kind !== 'file') return false;
        try { c.video.currentTime = Math.max(0, t); return true; } catch (e) { return false; }
      },
      toggle: function () {
        var c = cur; if (!c || !c.video) return;
        if (c.video.paused) { var r = c.video.play(); if (r && r.catch) r.catch(function () {}); } else c.video.pause();
      },
      paused: function () { var c = cur; return !!(c && c.video && c.video.paused); },
      video: function () { return cur && cur.video; },
      stop: function () { gen++; teardown(); },
      prefs: prefs
    };
  }
  window.WebPlayer = { create: create, prefs: prefs };
})();
