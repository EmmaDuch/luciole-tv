/* Luciole — barre d'icônes et barre du haut des pages web (remix).
 * La page indique où elle est par <body data-page="dash"> ou <body data-page="set">. */
(function () {
  'use strict';
  var ICON = {
    dash: '<path d="M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z"/>',
    live: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M8 3l4 3 4-3"/>',
    fav: '<path d="M12 20s-7-4.4-9-9a4.8 4.8 0 0 1 9-3 4.8 4.8 0 0 1 9 3c-2 4.6-9 9-9 9z"/>',
    replay: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 8v4l3 2"/>',
    lib: '<path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M15.5 5.1l3.8-1 3 15.4-3.8 1z"/>',
    dl: '<path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M4 20h16"/>',
    rec: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5" fill="currentColor"/>',
    guide: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M8 9v11M8 14h13"/>',
    films: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 3v18M17 3v18M3 8h4M3 16h4M17 8h4M17 16h4"/>',
    series: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/><rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/>',
    chans: '<path d="M4 6h16M4 12h16M4 18h10"/>',
    guide: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M8 4v16"/>',
    medias: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    set: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    back: '<path d="M19 12H5M11 18l-6-6 6-6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    play: '<path d="M7 4l13 8-13 8z" fill="currentColor"/>',
    pause: '<path d="M7 4h3v16H7zM14 4h3v16h-3z" fill="currentColor"/>',
    volume: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/>',
    mute: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 9l5 6M22 9l-5 6"/>',
    fullscreen: '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'
  };
  function svg(name) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      ICON[name] + '</svg>';
  }
  var token = new URLSearchParams(location.search).get('token') || '';
  function link(href) {
    if (!token) return href;
    var i = href.indexOf('#'), base = i < 0 ? href : href.slice(0, i), hash = i < 0 ? '' : href.slice(i);
    return base + (base.indexOf('?') < 0 ? '?' : '&') + 'token=' + encodeURIComponent(token) + hash;
  }
  // regarder : tableau de bord, direct, favoris, films, séries, bibliothèque ; tout le réglage est dans Configuration
  var RAIL = [['dash', './', 'Tableau de bord'], ['live', './#live', 'TV en direct'], ['fav', './#fav', 'Chaînes favorites'], ['guide', './#guide', 'Guide TV'], ['replay', './#replay', 'Replay'], ['rec', './#rec', 'Enregistrements'], null,
    ['films', './#films', 'Films'], ['series', './#series', 'Séries'], ['lib', './#lib', 'Bibliothèque'], null, ['dl', './#dl', 'Téléchargements']];
  var tt = window.tr || function (s) { return s; };
  var rail = document.createElement('aside');
  rail.className = 'rail';
  rail.innerHTML = '<a class="logo" href="' + link('./') + '" aria-label="Luciole"><i></i></a>' +
    RAIL.map(function (r) {
      if (!r) return '<span class="sep"></span>';
      return '<a href="' + link(r[1]) + '" data-rail="' + r[0] + '" data-tip="' + tt(r[2]) + '" aria-label="' + tt(r[2]) + '">' + svg(r[0]) + '</a>';
    }).join('') +
    '<a class="bottom" href="' + link('reglages') + '" data-rail="set" data-tip="' + tt('Configuration') + '" aria-label="' + tt('Configuration') + '">' + svg('set') + '</a>';
  document.body.insertBefore(rail, document.body.firstChild);

  var page = document.body.getAttribute('data-page');
  function mark() {
    var h = location.hash.replace('#', ''), on;
    if (page === 'dash') on = ['live', 'fav', 'guide', 'replay', 'rec', 'films', 'series', 'lib', 'dl'].indexOf(h) >= 0 ? h : 'dash';
    else on = 'set';
    Array.prototype.forEach.call(rail.querySelectorAll('[data-rail]'), function (a) {
      a.classList.toggle('on', a.getAttribute('data-rail') === on);
    });
  }
  mark();
  window.addEventListener('hashchange', mark);

  // la barre du haut est écrite dans la page ; ici, juste le retour et Ctrl+K
  var back = document.getElementById('gback');
  if (back) {
    back.innerHTML = svg('back');
    back.onclick = function () { if (history.length > 1) history.back(); else location.href = link('./'); };
  }
  var si = document.querySelector('.gsearch .si');
  if (si) si.innerHTML = svg('search');
  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) {
      var q = document.getElementById('gq');
      if (q) { e.preventDefault(); q.focus(); q.select(); }
    }
  });
  window.LucioleShell = { link: link, token: token, svg: svg };
})();
