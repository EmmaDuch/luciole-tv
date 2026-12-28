/* Luciole — écrans du lecteur simple sans serveur (remix 109) : abonnements, mode, sources de secours */
'use strict';

/* =====================================================================
   SANS SERVEUR : les abonnements gardés sur la TV, et le passage d'un mode à l'autre
   ===================================================================== */
function LocalScreen(first) {
  var s = baseScreen('local', (first ? '' : headerHTML('settings')) +
    pageHead(tr('Sans serveur'), tr('Lecteur simple : la TV lit vos abonnements elle-même')) +
    '<div class="settings scroll-y" data-group="set" data-pad="80"></div>');
  var box = $('.settings', s.el), busy = false;
  function render() {
    var subs = Local.subs, on = Local.on;
    box.innerHTML =
      '<div class="set-row focusable" data-default data-act="mode" data-key="mode"><div>' +
      tr(on ? 'Revenir au serveur Luciole' : 'Utiliser sans serveur') + '<small>' +
      tr(on ? 'Enregistrements, téléchargements, bibliothèque et guide complet reviennent' :
        'Chaînes, guide du fournisseur, films et séries, favoris et reprise. Sans enregistrement, téléchargement ni bibliothèque.') +
      '</small></div><span class="val">' + tr(on ? 'actif' : (subs.length ? '›' : tr('ajoutez d’abord un abonnement'))) + '</span></div>' +
      subs.map(function (p) {
        return '<div class="set-row focusable" data-act="sub" data-src="' + p.src + '" data-key="sub:' + p.src + '">' +
          '<div style="display:flex;align-items:center;gap:16px"><span class="srcb big" style="background:' + esc(p.color) + '">' + esc(p.letter) + '</span>' +
          '<div>' + esc(p.name || tr('Abonnement')) + '<small>' + esc(p.type === 'm3u' ? tr('Liste M3U') : tr('Xtream · {s}', { s: p.server.replace(/^https?:\/\//, '') })) +
          '</small></div></div><span class="val">' + tr('Modifier') + ' ›</span></div>';
      }).join('') +
      '<div class="set-row focusable" data-act="add-x" data-key="add-x"><div>' + tr('Ajouter un abonnement Xtream') +
      '<small>' + tr('Adresse, identifiant et mot de passe donnés par votre fournisseur') + '</small></div><span class="val">+</span></div>' +
      '<div class="set-row focusable" data-act="add-m" data-key="add-m"><div>' + tr('Ajouter une liste M3U') +
      '<small>' + tr('L’adresse de la liste (http://…/get.php?… ou un fichier .m3u)') + '</small></div><span class="val">+</span></div>' +
      (API.base ? '<div class="set-row focusable" data-act="copy" data-key="copy"><div>' + tr('Copier depuis le serveur Luciole') +
        '<small>' + tr('Reprend les abonnements, les sources de secours et les chaînes favorites de {b}', { b: esc(API.base.replace(/^http:\/\//, '')) }) +
        '</small></div><span class="val">' + (busy ? tr('copie…') : '›') + '</span></div>' : '') +
      (on ? '<div class="set-row focusable" data-act="backups" data-key="backups"><div>' + tr('Sources de secours') +
        '<small>' + tr('Une autre chaîne (autre abonnement ou autre qualité) prend le relais si la chaîne coupe') + '</small></div><span class="val">›</span></div>' +
        '<div class="set-row focusable" data-act="reload" data-key="reload"><div>' + tr('Relire les abonnements') +
        '<small>' + tr('Les listes de chaînes et de catégories sont relues à chaque démarrage, ou maintenant') + '</small></div><span class="val">' +
        tr('{n} chaînes', { n: Local.live.length }) + '</span></div>' : '') +
      (first ? '<div class="set-row focusable" data-act="server" data-key="server"><div>' + tr('J’ai un serveur Luciole') +
        '<small>' + tr('Indiquer son adresse sur le réseau') + '</small></div><span class="val">›</span></div>' : '');
  }
  s.onEnter = function (n) {
    var act = n.getAttribute('data-act');
    if (act === 'mode') {
      if (Local.on) {
        if (!API.base) { Router.push(SetupScreen(false)); return; }
        Local.setMode(false); Providers.refresh().catch(function () {});
        Toast.show(tr('Retour au serveur Luciole')); App.go('home'); return;
      }
      if (!Local.subs.length) { Toast.show(tr('Ajoutez d’abord un abonnement')); return; }
      Local.setMode(true);
      Toast.show(tr('Lecture sans serveur : chargement des abonnements…'), 4000);
      Local.reload().then(function () { Providers.set(Local.subs.map(function (p) { return { src: p.src, name: p.name, letter: p.letter, color: p.color }; })); });
      App.go('home'); return;
    }
    if (act === 'add-x') Router.push(SubFormScreen('xtream', null, function () { keepFocus(s.el, render); }));
    if (act === 'add-m') Router.push(SubFormScreen('m3u', null, function () { keepFocus(s.el, render); }));
    if (act === 'sub') {
      var src = Number(n.getAttribute('data-src')), p = Local.subs.filter(function (x) { return x.src === src; })[0];
      if (!p) return;
      return sortMenu('', function (v) {
        if (v === 'edit') Router.push(SubFormScreen(p.type, p, function () { keepFocus(s.el, render); }));
        if (v === 'del') confirmDialog(tr('Retirer « {n} » ?', { n: p.name }), tr('Il n’est plus lu sans serveur. Rien ne change sur le serveur Luciole.'), tr('Retirer'), function () {
          Local.removeSub(src); if (Local.on) Local.reload(); keepFocus(s.el, render);
        });
      }, [['edit', 'Modifier'], ['del', 'Retirer']], p.name, 'sub');
    }
    if (act === 'copy' && !busy) {
      busy = true; keepFocus(s.el, render);
      Local.copyFromServer().then(function (nb) {
        busy = false; Toast.show(tr('{n} abonnement(s) copié(s), avec les secours et les favoris', { n: nb }), 4000);
        if (Local.on) Local.reload();
        keepFocus(s.el, render);
      }).catch(function (e) { busy = false; Toast.show(e.message, 5000); keepFocus(s.el, render); });
    }
    if (act === 'backups') Router.push(BackupsScreen());
    if (act === 'reload') { Toast.show(tr('Lecture des abonnements…')); Local.reload().then(function () { keepFocus(s.el, render); Toast.show(tr('Abonnements relus')); }); }
    if (act === 'server') Router.push(SetupScreen(false));
  };
  s.show = function () { render(); };
  return s;
}

/* un abonnement tapé à la télécommande ; « Essayer » vérifie qu'il répond */
function SubFormScreen(type, p, after) {
  var x = type === 'xtream';
  var s = baseScreen('subform',
    '<div class="form" style="width:1000px">' + brandHTML('position:static') +
    '<h1>' + tr(p ? 'Modifier l’abonnement' : (x ? 'Abonnement Xtream' : 'Liste M3U')) + '</h1>' +
    '<div class="field"><label for="f-name">' + tr('Nom (pour vous)') + '</label><input id="f-name" class="input focusable" data-default autocomplete="off" spellcheck="false"></div>' +
    (x ? '<div class="field"><label for="f-srv">' + tr('Adresse du fournisseur (http://exemple.com:8080)') + '</label><input id="f-srv" class="input focusable" autocomplete="off" spellcheck="false"></div>' +
         '<div class="field"><label for="f-user">' + tr('Identifiant') + '</label><input id="f-user" class="input focusable" autocomplete="off" spellcheck="false"></div>' +
         '<div class="field"><label for="f-pass">' + tr('Mot de passe') + '</label><input id="f-pass" class="input focusable" autocomplete="off" spellcheck="false"></div>'
       : '<div class="field"><label for="f-m3u">' + tr('Adresse de la liste M3U') + '</label><input id="f-m3u" class="input focusable" autocomplete="off" spellcheck="false"></div>') +
    '<div class="error" id="f-err"></div>' +
    '<div class="actions"><button class="btn focusable" data-act="test">' + tr('Essayer') + '</button>' +
    '<button class="btn primary focusable" data-act="save">' + tr('Enregistrer') + '</button>' +
    '<button class="btn focusable" data-act="cancel">' + tr('Annuler') + '</button></div></div>');
  function v(id) { var n = $('#' + id, s.el); return n ? n.value : ''; }
  function setv(id, val) { var n = $('#' + id, s.el); if (n) n.value = val || ''; }
  if (p) { setv('f-name', p.name); setv('f-srv', p.server); setv('f-user', p.user); setv('f-pass', p.password); setv('f-m3u', p.m3u); }
  var errBox = $('#f-err', s.el);
  function data() {
    return x ? { type: 'xtream', name: v('f-name') || tr('Abonnement'), server: v('f-srv'), user: v('f-user'), password: v('f-pass') }
             : { type: 'm3u', name: v('f-name') || tr('Liste M3U'), m3u: v('f-m3u') };
  }
  s.onEnter = function (n) {
    if (n.tagName === 'INPUT') { n.focus(); return; }
    var act = n.getAttribute('data-act');
    if (act === 'cancel') { Router.back(); return; }
    if (act === 'test') {
      errBox.textContent = tr('Essai…');
      Local.test(data()).then(function (r) { errBox.textContent = '✓ ' + tr('Il répond : {r}', { r: r }); })
        .catch(function (e) { errBox.textContent = e.message; });
    }
    if (act === 'save') {
      var d = data();
      if (x ? !d.server || !d.user : !d.m3u) { errBox.textContent = tr(x ? 'Adresse et identifiant attendus.' : 'Adresse de la liste attendue.'); return; }
      if (p) {
        Local.saveSubs(Local.subs.map(function (o) { return o.src === p.src ? Object.assign({}, d, { src: p.src, letter: p.letter, color: p.color }) : o; }));
      } else Local.addSub(d);
      if (Local.on) Local.reload();
      Toast.show(tr('Abonnement enregistré sur la TV'));
      Router.back(); if (after) after();
    }
  };
  return s;
}

/* =====================================================================
   SOURCES DE SECOURS, réglées sur la TV : une chaîne, puis celles qui prennent le relais
   ===================================================================== */
function BackupsScreen() {
  var s = baseScreen('backups', headerHTML('settings') +
    pageHead(tr('Sources de secours'), tr('Choisissez une chaîne : ses secours prennent le relais si elle coupe')) +
    '<div class="settings scroll-y" data-group="set" data-pad="80">' +
    '<div class="field"><input id="bk-q" class="input focusable" data-default data-key="q" autocomplete="off" spellcheck="false" placeholder="' +
    esc(tr('Chercher une chaîne (nom)')) + '"></div><div id="bk-list"></div></div>');
  var q = $('#bk-q', s.el), list = $('#bk-list', s.el);
  function row(c, extra) {
    return '<div class="set-row focusable" data-id="' + c.id + '" data-key="c:' + c.id + '"><div style="display:flex;align-items:center;gap:18px">' +
      logoHTML(c, 'sm') + '<div>' + esc(c.name) + '<small>' + esc(Local.provName(c.src)) + (c.quality ? ' · ' + c.quality : '') + '</small></div></div>' +
      '<span class="val">' + (extra || '') + '</span></div>';
  }
  function render() {
    var t = q.value.trim();
    var shown = t.length >= 2 ? Local.find(t) : Local.live.filter(function (c) { return Local.backupsOf(c.id).length; }).map(function (c) { return Local.chan(c.id); });
    list.innerHTML = (t.length < 2 ? '<p class="muted" style="margin:18px 6px">' + tr(shown.length ? 'Chaînes qui ont déjà des secours :' : 'Aucune chaîne n’a encore de secours. Tapez le nom d’une chaîne.') + '</p>' : '') +
      shown.map(function (c) { var n = c.backups; return row(c, n ? tr('{n} secours', { n: n }) + ' ›' : '›'); }).join('');
  }
  q.addEventListener('input', debounce(function () { keepFocus(s.el, render); }, 250));
  s.onEnter = function (n) {
    if (n.tagName === 'INPUT') { n.focus(); return; }
    var id = Number(n.getAttribute('data-id'));
    if (id) Router.push(BackupEditScreen(id, function () { keepFocus(s.el, render); }));
  };
  s.show = function () { Local.withChannels().then(function () { keepFocus(s.el, render); }); };
  return s;
}
function BackupEditScreen(id, after) {
  var ch = Local.chan(id) || { id: id, name: '?' };
  var s = baseScreen('backupedit', headerHTML('settings') +
    pageHead(ch.name, tr('Ses sources de secours, dans l’ordre où elles sont essayées')) +
    '<div class="settings scroll-y" data-group="set" data-pad="80"><div id="be-cur"></div>' +
    '<div class="field" style="margin-top:20px"><input id="be-q" class="input focusable" data-key="q" autocomplete="off" spellcheck="false" placeholder="' +
    esc(tr('Chercher une autre chaîne')) + '"></div><div id="be-more"></div></div>');
  var cur = $('#be-cur', s.el), more = $('#be-more', s.el), q = $('#be-q', s.el);
  function line(c, act, label) {
    return '<div class="set-row focusable" data-act="' + act + '" data-id="' + c.id + '" data-key="' + act + ':' + c.id + '"><div style="display:flex;align-items:center;gap:18px">' +
      logoHTML(c, 'sm') + '<div>' + esc(c.name) + '<small>' + esc(Local.provName(c.src)) + (c.quality ? ' · ' + c.quality : '') + '</small></div></div>' +
      '<span class="val">' + label + '</span></div>';
  }
  function render() {
    var have = Local.backupsOf(id);
    cur.innerHTML = have.length ? have.map(function (c, i) { return line(c, 'rm', (i + 1) + ' · ' + tr('OK pour retirer')); }).join('')
      : '<p class="muted" style="margin:10px 6px">' + tr('Aucun secours pour l’instant.') + '</p>';
    var t = q.value.trim(), ids = have.map(function (c) { return c.id; });
    var cand = t.length >= 2 ? Local.find(t).filter(function (c) { return c.id !== id && ids.indexOf(c.id) < 0; }) : Local.suggest(id);
    more.innerHTML = (cand.length ? '<p class="muted" style="margin:18px 6px">' + tr(t.length >= 2 ? 'Résultats :' : 'Même chaîne trouvée ailleurs :') + '</p>' : '') +
      cand.map(function (c) { return line(c, 'add', '+ ' + tr('ajouter')); }).join('');
  }
  q.addEventListener('input', debounce(function () { keepFocus(s.el, render); }, 250));
  s.onEnter = function (n) {
    if (n.tagName === 'INPUT') { n.focus(); return; }
    var act = n.getAttribute('data-act'), other = Number(n.getAttribute('data-id'));
    var ids = Local.backupsOf(id).map(function (c) { return c.id; });
    if (act === 'add') { ids.push(other); Local.setBackups(id, ids); Toast.show(tr('Secours ajouté')); }
    if (act === 'rm') { Local.setBackups(id, ids.filter(function (x) { return x !== other; })); Toast.show(tr('Secours retiré')); }
    if (act) { keepFocus(s.el, render); if (after) after(); }
  };
  s.show = function () { render(); };
  return s;
}
