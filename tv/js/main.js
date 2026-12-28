/* Luciole — démarrage et gestion des touches */
'use strict';

(function () {
  /* sur un PC, l'écran 1920×1080 est mis à l'échelle de la fenêtre (sur la TV : 1) */
  function fit() {
    SCALE = Math.min(window.innerWidth / 1920, window.innerHeight / 1080) || 1;
    if (IS_TV) SCALE = 1;
    $('#app').style.transform = SCALE === 1 ? '' : 'scale(' + SCALE + ')';
  }
  window.addEventListener('resize', fit);
  fit();

  function enter(node) {
    var nav = node.getAttribute('data-nav');
    var top = Router.top();
    if (nav && !Router.overlays.length) {
      if (nav === 'resume') App.resumeNow(); else App.go(nav);
      return;
    }
    if (top && top.onEnter) top.onEnter(node);
  }

  /* appui long sur OK : seulement là où l'écran le prévoit (top.onLongEnter).
     La télécommande Samsung envoie un keydown à l'appui et un keyup au relâchement, sans répétition : un OK encore
     tenu au bout de 0,6 s est un appui long. Si la télécommande n'a encore jamais envoyé de keyup (certaines ne le
     font pas), on ne se fie qu'aux répétitions de la touche, pour ne jamais prendre un appui court pour un long. */
  var held = null, sawKeyup = false;                 // held : { node, top, repeats, timer }
  function heldEnd(longPress) {
    var h = held; held = null;
    if (!h) return;
    clearTimeout(h.timer);
    if (Router.top() !== h.top) return;
    if (longPress && h.top.onLongEnter && h.top.onLongEnter(h.node)) return;
    enter(h.node);
  }
  document.addEventListener('keyup', function (e) {
    if (normalizeKey(e) !== KEY.ENTER) return;
    sawKeyup = true;
    if (held) { e.preventDefault(); heldEnd(false); }   // relâché avant 0,6 s : appui court
  });

  document.addEventListener('keydown', function (e) {
    var k = normalizeKey(e), top = Router.top();
    if (held) {
      if (k === KEY.ENTER) { held.repeats++; e.preventDefault(); return; }   // la touche OK est toujours tenue
      heldEnd(false);
    }
    if (Saver.key(k)) { e.preventDefault(); return; }       // l'économiseur s'en va, la touche ne fait rien d'autre
    var input = document.activeElement && document.activeElement.tagName === 'INPUT' ? document.activeElement : null;

    // saisie au clavier de la TV : on laisse taper, on reprend la main à la fin
    if (input) {
      if (k === KEY.DONE || k === KEY.CANCEL || k === KEY.ENTER || k === KEY.BACK) {
        e.preventDefault(); input.blur(); return;
      }
      if (k === KEY.UP || k === KEY.DOWN) { e.preventDefault(); input.blur(); Focus.move(k === KEY.UP ? 'up' : 'down'); }
      return;
    }
    if (!top) return;
    if (top.onKey && top.onKey(k, e)) { e.preventDefault(); return; }
    var moved = null;
    switch (k) {
      case KEY.LEFT: Focus.move('left'); moved = 'left'; break;
      case KEY.RIGHT: Focus.move('right'); moved = 'right'; break;
      case KEY.UP: Focus.move('up'); moved = 'up'; break;
      case KEY.DOWN: Focus.move('down'); moved = 'down'; break;
      case KEY.ENTER:
        if (!Focus.valid()) Focus.first();
        else if (top.onLongEnter && (!top.longFor || top.longFor(Focus.current))) {
          held = { node: Focus.current, top: top, repeats: 0, timer: setTimeout(function () {
            // toujours tenu au bout de 0,6 s : appui long (keyup pas encore reçu, ou la touche se répète)
            heldEnd(!!held && (sawKeyup || held.repeats > 0));
          }, 600) };
        } else enter(Focus.current);
        break;
      case KEY.BACK:
        if (!Router.back()) App.rootBack();
        break;
      default: return;
    }
    if (moved && top.onMove) top.onMove(moved);
    e.preventDefault();
  });

  /* souris (tests sur PC, ou télécommande à pointeur) */
  var app = $('#app');
  app.addEventListener('mousemove', function (e) {
    Saver.key(null);
    document.body.classList.add('mouse');
    var n = e.target.closest && e.target.closest('.focusable');
    if (n && n !== Focus.current && (!Focus.scope || Focus.scope.contains(n))) Focus.set(n, true);
  });
  app.addEventListener('click', function (e) {
    var n = e.target.closest && e.target.closest('.focusable');
    if (!n || (Focus.scope && !Focus.scope.contains(n))) return;
    Focus.set(n, true);
    if (n.tagName === 'INPUT') { n.focus(); return; }
    enter(n);
  });
  app.addEventListener('contextmenu', function (e) {
    var n = e.target.closest && e.target.closest('.focusable'), top = Router.top();
    if (!n || !top || !top.onLongEnter) return;
    e.preventDefault(); Focus.set(n, true); top.onLongEnter(n);
  });
  app.addEventListener('wheel', function (e) {
    Focus.move(e.deltaY > 0 ? 'down' : 'up');
  }, { passive: true });

  /* l'appli passe en arrière-plan (touche Home, changement de source) */
  document.addEventListener('visibilitychange', function () {
    var s = Router.screen();
    if (document.hidden) { if (s && s.suspend) s.suspend(); else Player.stop(); }
    else {
      refreshNow();
      if (s && s.resume) s.resume();
      else if (s && (s.name === 'live' || s.name === 'home') && s.show) s.show(true);   // après une nuit en veille
    }
  });
  /* la pastille « En cours » : le programme suit l'heure (il restait celui de la veille) */
  function refreshNow() {
    var ch = Now.channel;
    if (!ch || (Now.prog && Now.prog.stop > nowSec())) return;
    API.get('/api/channel?id=' + ch.id).then(function (d) {
      if (Now.channel && Now.channel.id === ch.id) { Now.prog = d.now || null; refreshNowPill(); }
    }).catch(function () {});
  }
  setInterval(refreshNow, 60000);

  /* horloge */
  setInterval(function () {
    var t = clockNow();
    $$('.clock').forEach(function (n) { n.textContent = t; });
  }, 10000);

  /* démarrage */
  document.documentElement.lang = LANG;
  serverPrefsInit();
  applyTheme(Store.get('theme', 'luciole'));
  applyGlass(Store.get('glass', 'low'));
  applySubSize(Store.get('subSize', 'm'));
  registerKeys();
  Player.init();
  API.load();
  Local.init();
  Providers.load();                     // dernière liste connue, puis mise à jour silencieuse
  if (Local.on) {
    // lecteur simple, sans serveur : les abonnements sont lus par la TV
    Providers.set(Local.subs.map(function (p) { return { src: p.src, name: p.name, letter: p.letter, color: p.color }; }));
    Local.reload();
    App.go('home');
  } else if (API.base) {
    App.go('home');
    Providers.refresh().catch(function () {});
    Remote.start();                     // télécommande par le serveur : un autre outil peut voir et commander la TV
  } else Router.replaceAll(SetupScreen(true));
})();
