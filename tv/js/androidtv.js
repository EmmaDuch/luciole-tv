/* Luciole — Android TV.
 * Chargé seulement dans l'appli Android TV (android/tv), qui affiche cette même appli web dans un WebView et
 * lit les flux avec le lecteur d'Android (Media3 / ExoPlayer), sous la page.
 * On imite ici les quelques API Samsung dont l'appli se sert (webapis.avplay, tizen.application,
 * tizen.tvinputdevice, webapis.productinfo) : player.js, core.js et screens.js restent les mêmes que sur la TV Samsung.
 * Le pont natif s'appelle window.LucioleNative ; il répond par window.__lucioleAV.ev(nom, a, b). */
'use strict';

(function () {
  var N = window.LucioleNative;
  if (!N) return;

  /* la vidéo est dessinée sous la page : le fond de la page doit laisser voir à travers */
  var css = document.createElement('style');
  css.textContent = 'html { background: transparent !important; }';
  document.head.appendChild(css);

  var listener = {}, prepareOk = null, prepareErr = null, seekCb = [];

  function call(name, a, b) {
    var f = listener[name];
    if (typeof f === 'function') { try { f(a, b); } catch (e) { /* écouteur en panne */ } }
  }
  function parse(s, dflt) { try { return JSON.parse(s); } catch (e) { return dflt; } }

  /* événements du lecteur natif */
  window.__lucioleAV = {
    ev: function (name, a, b) {
      switch (name) {
        case 'prepared': { var ok = prepareOk; prepareOk = prepareErr = null; if (ok) ok(); break; }
        case 'error':
          if (prepareErr) { var ko = prepareErr; prepareOk = prepareErr = null; ko({ name: a }); }
          else call('onerror', a);
          break;
        case 'seeked': { var cbs = seekCb; seekCb = []; cbs.forEach(function (c) { try { c(); } catch (e) { /* rien */ } }); break; }
        case 'time': call('oncurrentplaytime', a); break;
        case 'bufstart': call('onbufferingstart'); break;
        case 'bufend': call('onbufferingcomplete'); break;
        case 'ended': call('onstreamcompleted'); break;
        case 'subtitle': call('onsubtitlechange', b || 0, a || ''); break;
      }
    },
    /* touches de la télécommande qu'Android ne donne pas à la page (Retour, couleurs, chaînes, lecture…) */
    key: function (code, type) {
      var e = document.createEvent('Event');
      e.initEvent(type || 'keydown', true, true);
      try {
        Object.defineProperty(e, 'keyCode', { get: function () { return code; } });
        Object.defineProperty(e, 'which', { get: function () { return code; } });
        Object.defineProperty(e, 'key', { get: function () { return ''; } });
      } catch (err) { e.keyCode = code; }
      (document.activeElement || document).dispatchEvent(e);
    }
  };

  /* ---- version d'essai : journal des touches à l'écran (en bas à droite), pour comprendre la télécommande ----
     À retirer avant la publication. */
  var DEBUG_KEYS = true, dbgBox = null, dbgLines = [];
  window.__lucioleDbg = function (msg) {
    if (!DEBUG_KEYS) return;
    if (!dbgBox) {
      dbgBox = document.createElement('pre');
      dbgBox.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:2147483647;margin:0;padding:10px 14px;' +
        'background:rgba(0,0,0,.78);color:#B6F23A;font:20px/1.35 monospace;pointer-events:none;white-space:pre;border-radius:8px';
      (document.body || document.documentElement).appendChild(dbgBox);
    }
    var d = new Date();
    dbgLines.push(('0' + d.getSeconds()).slice(-2) + '.' + ('00' + d.getMilliseconds()).slice(-3).slice(0, 1) + ' ' + msg);
    if (dbgLines.length > 12) dbgLines.shift();
    dbgBox.textContent = dbgLines.join('\n');
  };
  if (DEBUG_KEYS) {
    var where = function () {
      var t = window.Router && Router.top && Router.top();
      var ui = document.querySelector('.player-ui');
      return (t ? (t.name || '?') : '-') + (window.Router && Router.overlays ? ' ov' + Router.overlays.length : '') +
        (ui ? ' ui:' + (ui.classList.contains('faded') ? 'cache' : ui.classList.contains('compact') ? 'barre' : 'plein') : '');
    };
    ['keydown', 'keyup'].forEach(function (type) {
      document.addEventListener(type, function (e) {
        window.__lucioleDbg('JS ' + (type === 'keydown' ? 'v ' : '^ ') + e.keyCode + '  ' + where());
      }, true);
    });
  }

  /* le même lecteur que webapis.avplay de Samsung, du moins ce dont player.js se sert */
  var avplay = {
    open: function (url) { prepareOk = prepareErr = null; seekCb = []; N.open(String(url)); },
    setListener: function (l) { listener = l || {}; },
    setBufferingParam: function (kind, unit, sec) { N.setBuffer(String(kind), Number(sec) || 0); },
    prepareAsync: function (ok, err) { prepareOk = ok; prepareErr = err; N.prepare(); },
    play: function () { N.play(); },
    pause: function () { N.pause(); },
    stop: function () { N.stop(); },
    close: function () { listener = {}; prepareOk = prepareErr = null; N.close(); },
    seekTo: function (ms, ok, err) { if (ok) seekCb.push(ok); N.seek(Math.max(0, Math.floor(ms))); },
    getState: function () { return N.state(); },
    getDuration: function () { return N.duration(); },
    getCurrentTime: function () { return N.position(); },
    setDisplayRect: function (x, y, w, h) { N.rect(x, y, w, h); },
    setDisplayMethod: function (m) { N.display(String(m)); },
    getTotalTrackInfo: function () { return parse(N.tracks(), []); },
    getCurrentStreamInfo: function () { return parse(N.current(), []); },
    setSelectTrack: function (type, index) { N.selectTrack(String(type), Number(index)); },
    setSilentSubtitle: function (off) { N.silentSubtitle(!!off); },
    suspend: function () { N.pause(); },
    restore: function () { /* la page reprend elle-même la lecture */ }
  };

  window.webapis = {
    avplay: avplay,
    productinfo: { getRealModel: function () { return N.model(); } }
  };

  window.tizen = {
    tvinputdevice: { registerKey: function () { /* Android donne déjà toutes les touches */ } },
    application: {
      getCurrentApplication: function () {
        return { exit: function () { N.exit(); }, appInfo: { id: 'androidtv' } };
      }
    }
  };

  /* saisie : le clavier d'Android ne tient pas sur un champ de la page (il s'ouvre et se referme aussitôt).
     Quand la page donne le focus à un champ, l'appli ouvre une petite fenêtre de saisie Android ; ce qu'on y tape
     arrive dans le champ au fur et à mesure (événement input), puis OK fait comme la touche « Terminé » de Samsung. */
  var editing = null, original = '';
  function labelOf(inp) {
    var l = inp.id && document.querySelector('label[for="' + inp.id + '"]');
    return (l && l.textContent) || inp.getAttribute('aria-label') || inp.placeholder || '';
  }
  function setValue(v) {
    if (!editing) return;
    editing.value = v;
    editing.dispatchEvent(new Event('input', { bubbles: true }));
  }
  window.__lucioleAV.edit = function (text) { setValue(String(text)); };
  window.__lucioleAV.editDone = function (ok, text) {
    if (!editing) return;
    setValue(ok ? String(text) : original);
    if (ok) editing.dispatchEvent(new Event('change', { bubbles: true }));
    editing = null;
    window.__lucioleAV.key(ok ? 65376 : 65385);   // DONE / CANCEL de la télécommande Samsung
  };
  var focus = HTMLInputElement.prototype.focus;
  HTMLInputElement.prototype.focus = function () {
    focus.apply(this, arguments);
    if (editing === this) return;
    editing = this; original = this.value || '';
    N.edit(original, labelOf(this), this.placeholder || '', this.getAttribute('inputmode') || '');
  };
})();
