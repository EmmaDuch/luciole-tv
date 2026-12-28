/* Luciole — page de réglages du serveur */
(function () {
  'use strict';
  var token = new URLSearchParams(location.search).get('token') || '';
  var $ = function (id) { return document.getElementById(id); };
  var tab = 'subs', catKind = 'live', filter = '';
  var bqs = [], curBq = null, bqChans = [], chans = [], cats = [], srcs = [], maps = [];

  /* ---------- outils ---------- */
  function api(method, path, body) {
    // la page des réglages voit tout, même ce que le code parental ferme sur la TV
    var o = { method: method, headers: { 'X-Luciole-Admin': '1' } };
    if (token) o.headers['X-Luciole-Token'] = token;
    if (body) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); }
    return fetch(path, o).then(function (r) {
      return r.json().then(function (d) { if (!r.ok) throw new Error(d.error ? tr(d.error) : tr('erreur {n}', { n: r.status })); return d; });
    });
  }
  function mk(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function norm(s) { return String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
  function img(u) { return u ? u + (token ? '&token=' + encodeURIComponent(token) : '') : ''; }
  function say(id, text, bad) { var n = $(id); n.textContent = ''; n.append(mk('span', bad ? 'msg' : '', text)); }
  function fail(id) { return function (e) { say(id, tr('Erreur : {m}', { m: e.message }), true); }; }
  function logoNode(c) {
    var i = mk('img', 'chlogo'); i.alt = ''; i.loading = 'lazy';
    if (c.logo) { i.src = img(c.logo); i.onerror = function () { i.style.visibility = 'hidden'; }; }
    else i.style.visibility = 'hidden';
    return i;
  }
  /* logo cliquable : ouvre le choix du logo (remplace l'ancien bouton « Logo ») */
  function logoEdit(c) {
    var b = mk('button', 'chlogo-btn' + (c.logo ? '' : ' none'));
    b.type = 'button'; b.title = tr('Changer le logo'); b.setAttribute('aria-label', tr('Changer le logo de {n}', { n: c.name }));
    var i = logoNode(c); i.style.visibility = '';
    if (!c.logo) i.removeAttribute('src');
    b.append(i, mk('span', 'pen', '✎'));
    b.onclick = function (e) { e.stopPropagation(); editLogo(c); };
    return b;
  }
  function posterNode(c) {
    var i = mk('img', 'poster-mini'); i.alt = ''; i.loading = 'lazy';
    if (c.poster) { i.src = img(c.poster); i.onerror = function () { i.style.visibility = 'hidden'; }; }
    else i.style.visibility = 'hidden';
    return i;
  }
  /* ---------- abonnements : pastille de provenance ---------- */
  var provs = [], provBy = {};
  function setProviders(list) {
    provs = list || []; provBy = {};
    provs.forEach(function (p) { provBy[p.src] = p; });
  }
  function srcNode(c) {
    var p = provs.length > 1 && provBy[c.src];
    if (!p) return document.createTextNode('');
    var b = mk('span', 'srcb', p.letter); b.style.background = p.color; b.title = p.name;
    return b;
  }
  function provName(src) { return (provBy[src] && provBy[src].name) || ''; }
  function srcPrefix(c) {
    var p = provs.length > 1 && c.src && provBy[c.src];
    return p ? '[' + p.letter + '] ' : '';
  }
  function when(ts) {
    return new Date(ts * 1000).toLocaleString(LANG === 'en' ? 'en-GB' : 'fr-BE', { dateStyle: 'medium', timeStyle: 'short' });
  }
  function day(ts) {
    return new Date(ts * 1000).toLocaleDateString(LANG === 'en' ? 'en-GB' : 'fr-BE', { day: 'numeric', month: 'long', year: 'numeric' });
  }

  function tags(c) {
    var out = [];
    if (c.quality) out.push(mk('span', 'tag q', c.quality));
    if (c.archive) out.push(mk('span', 'tag replay', tr('Replay')));
    return out;
  }

  /* ---------- boîte de dialogue ---------- */
  /* « dlg » est la fenêtre courante ; « dlg2 » sert quand une fenêtre doit en ouvrir une autre
     (choisir une jaquette depuis l'éditeur de fiche, par exemple). */
  function dialog(title, buildBody, onOk, okLabel, which) {
    var p = which || 'dlg', d = $(p);
    d.classList.remove('wide');
    $(p + '-title').textContent = title;
    $(p + '-body').textContent = '';
    $(p + '-ok').textContent = okLabel || tr('Valider');
    $(p + '-ok').style.display = '';
    var ctx = buildBody($(p + '-body'));
    d.showModal();
    var first = $(p + '-body').querySelector('input, select, button');
    if (first) setTimeout(function () { first.focus(); if (first.select) first.select(); }, 30);
    function close() { d.close(); $(p + '-ok').onclick = null; $(p + '-cancel').onclick = null; }
    // sans rien à valider (une fenêtre où l'on choisit), un seul bouton suffit
    $(p + '-cancel').style.display = onOk ? '' : 'none';
    $(p + '-cancel').onclick = close;
    $(p + '-ok').onclick = function () {
      var r = onOk && onOk(ctx);
      if (r && r.then) r.then(close, function (e) { alert(e.message); }); else close();
    };
    return close;
  }
  function askText(title, label, value, onOk, okLabel, which) {
    dialog(title, function (box) {
      box.append(mk('label', 'lbl', label));
      var i = mk('input', 'edit w100'); i.type = 'text'; i.value = value || '';
      i.addEventListener('keydown', function (e) { if (e.key === 'Enter') $((which || 'dlg') + '-ok').click(); });
      box.append(i);
      return i;
    }, function (i) { return onOk(i.value.trim()); }, okLabel, which);
  }
  function confirmBox(title, text, onOk, okLabel) {
    dialog(title, function (box) { box.append(mk('p', '', text)); return null; }, function () { return onOk(); }, okLabel || tr('Confirmer'));
  }

  /* ---------- code parental ---------- */
  var lockState = { pin: false, locked: { live: [], vod: [], series: [] } }, pinCache = '';
  function loadLock() {
    return api('GET', '/api/lock').then(function (d) { lockState = d; renderLockBox(); return d; }).catch(function () {});
  }
  function isLocked(kind, ref) { return (lockState.locked[kind] || []).indexOf(String(ref)) > -1; }
  function askPin(title, label, onOk) {
    dialog(title, function (box) {
      box.append(mk('label', 'lbl', label));
      var i = mk('input', 'edit w100'); i.type = 'password'; i.inputMode = 'numeric'; i.autocomplete = 'off';
      i.maxLength = 8; i.placeholder = '••••';
      i.addEventListener('keydown', function (e) { if (e.key === 'Enter') $('dlg-ok').click(); });
      box.append(i);
      return i;
    }, function (i) { return onOk(i.value.trim()); });
  }
  /* le code actuel, demandé une fois par visite de la page */
  function withPin(fn) {
    if (!lockState.pin) {
      return askPin(tr('Choisir un code parental'), tr('Nouveau code (4 à 8 chiffres)'), function (v) {
        return api('POST', '/api/lock/pin', { pin: v }).then(function () { pinCache = v; return loadLock(); }).then(function () { return fn(pinCache); });
      });
    }
    if (pinCache) return fn(pinCache).catch(function (e) { pinCache = ''; alert(e.message); });
    askPin(tr('Code parental'), tr('Code actuel'), function (v) {
      return fn(v).then(function (r) { pinCache = v; return r; });
    });
  }
  function toggleLock(kind, ref, on, then) {
    withPin(function (pin) {
      return api('POST', '/api/lock/set', { kind: kind, id: String(ref), on: on, current: pin }).then(function () { return loadLock(); }).then(then);
    });
  }
  function lockButton(kind, ref, then) {
    var on = isLocked(kind, ref);
    var b = mk('button', 'link lockbtn' + (on ? ' on' : ''), on ? '🔒 ' + tr('Verrouillé') : tr('Verrouiller'));
    b.title = tr(on ? 'Retirer le code parental de ce bouquet' : 'Demander le code parental sur la TV');
    b.onclick = function () { toggleLock(kind, ref, !on, then); };
    return b;
  }
  function renderLockBox() {
    var box = $('lockbox'); if (!box) return;
    box.textContent = '';
    var n = lockState.locked.live.length + lockState.locked.vod.length + lockState.locked.series.length;
    var txt = mk('div', '');
    txt.append(mk('strong', '', tr('Code parental')),
      mk('small', '', lockState.pin ? tr('Actif · {n} bouquet(s) verrouillé(s). Sur la TV, ils gardent un cadenas et demandent le code.', { n: n })
                                     : tr('Aucun code. Choisissez-en un pour verrouiller des bouquets (chaînes, films ou séries pour adultes).')));
    var acts = mk('div', 'acts');
    var set = mk('button', 'btn small', lockState.pin ? tr('Changer le code') : tr('Choisir un code'));
    set.onclick = function () {
      if (!lockState.pin) return withPin(function () { return Promise.resolve(); });
      withPin(function (cur) {
        return new Promise(function (ok) {
          askPin(tr('Nouveau code'), tr('Nouveau code (4 à 8 chiffres)'), function (v) {
            return api('POST', '/api/lock/pin', { pin: v, current: cur }).then(function () { pinCache = v; ok(); return loadLock(); });
          });
        });
      });
    };
    acts.append(set);
    if (lockState.pin) {
      var off = mk('button', 'link', tr('Retirer le code')); off.style.color = '#FF9DA1';
      off.onclick = function () {
        withPin(function (cur) {
          return api('POST', '/api/lock/pin', { pin: '', current: cur }).then(function () {
            pinCache = ''; return loadLock();
          }).then(function () { if (tab === 'cats') loadCats(); else loadBouquets(true); });
        });
      };
      acts.append(off);
    }
    box.append(txt, acts);
  }

  /* ---------- glisser-déposer ---------- */
  function makeSortable(list, onDrop) {
    var dragged = null;
    list.addEventListener('dragstart', function (e) {
      var li = e.target.closest('li'); if (!li) return;
      dragged = li; li.classList.add('drag'); e.dataTransfer.effectAllowed = 'move';
      try { e.dataTransfer.setData('text/plain', ''); } catch (err) { /* Firefox */ }
    });
    list.addEventListener('dragend', function () {
      if (dragged) dragged.classList.remove('drag');
      Array.prototype.forEach.call(list.children, function (n) { n.classList.remove('over'); });
      dragged = null;
    });
    list.addEventListener('dragover', function (e) {
      e.preventDefault();
      var li = e.target.closest('li');
      if (!li || li === dragged) return;
      Array.prototype.forEach.call(list.children, function (n) { n.classList.remove('over'); });
      li.classList.add('over');
    });
    list.addEventListener('drop', function (e) {
      e.preventDefault();
      var li = e.target.closest('li');
      if (!li || !dragged || li === dragged) return;
      var items = Array.prototype.slice.call(list.children);
      var from = items.indexOf(dragged), to = items.indexOf(li);
      list.insertBefore(dragged, from < to ? li.nextSibling : li);
      onDrop(from, to);
    });
  }

  /* ================= ABONNEMENTS ================= */
  function loadSubs() {
    return api('GET', '/api/providers').then(function (d) {
      setProviders(d.providers);
      var box = $('subs'); box.textContent = '';
      d.providers.forEach(function (p) { box.append(subCard(p, d.now)); });
    }).catch(function (e) { $('subs').textContent = tr('Erreur : {m}', { m: e.message }); });
  }
  function subCard(p, nowTs) {
    var card = mk('div', 'panel');
    var head = mk('div', 'head');
    var b = mk('span', 'srcb big', p.letter); b.style.background = p.color;
    head.append(b, mk('h2', '', p.name));
    var syncBtn = mk('button', 'btn small', tr('Synchroniser'));
    syncBtn.onclick = function () {
      api('POST', '/api/sync', { src: p.src }).then(function () { syncBtn.textContent = tr('En cours…'); status(); });
    };
    head.append(syncBtn);
    card.append(head);
    var kv = mk('div', 'kv'), a = p.account;
    function row(k, v, cls) { kv.append(mk('span', '', k)); var x = mk('span', cls || '', v); kv.append(x); return x; }
    if (a) {
      var st = (a.status || '').toLowerCase();
      row(tr('État'), st === 'active' ? tr('actif') : (a.status || '?'), st === 'active' ? 'state-ok' : 'state-bad');
      if (a.expires) {
        var cls = a.days_left <= 7 ? 'sub-bad' : (a.days_left <= 30 ? 'sub-warn' : 'sub-ok');   // couleur du thème, puis orange, puis rouge
        row(tr('Expire le'), day(a.expires));
        row(tr('Jours restants'), tr(a.days_left > 1 ? '{n} jours' : '{n} jour', { n: a.days_left }), cls);
      } else row(tr('Expire le'), tr('sans date d’expiration'));
      if (a.max_connections) {
        row(tr('Connexions'), tr('{a} utilisée(s) sur {m} autorisée(s)', { a: a.active_cons || 0, m: a.max_connections }));
      }
      if (a.trial) row(tr('Type'), tr('essai'), 'state-warn');
      if (a.fetched) row(tr('Relevé le'), when(a.fetched));
    } else row(tr('État'), tr('pas encore de réponse du fournisseur'), 'state-warn');
    row(tr('Catalogue'), tr('{l} chaînes, {v} films, {s} séries', { l: p.live, v: p.vod, s: p.series }));
    row(tr('Synchronisation'), p.last_sync ? when(p.last_sync) : tr('jamais'));
    if (p.status && p.status !== 'ok') row(tr('Dernière erreur'), p.status, 'state-bad');
    row(tr('Identifiant'), p.id);
    card.append(kv);
    if (a && a.expires && a.days_left !== null) {
      // jauge sur 30 jours : elle se vide à l'approche de l'échéance
      var m = mk('div', 'meter' + (a.days_left <= 7 ? ' bad' : (a.days_left <= 30 ? ' warn' : '')));
      var i = mk('i'); i.style.width = Math.max(3, Math.min(100, a.days_left / 30 * 100)) + '%'; m.append(i);
      card.append(m);
    }
    // pastille : lettre et couleur, réglables ici
    var tools = mk('div', 'tools');
    var l = mk('input', 'edit'); l.type = 'text'; l.maxLength = 2; l.value = p.letter; l.style.width = '64px';
    l.setAttribute('aria-label', tr('Lettre de la pastille'));
    var c = mk('input'); c.type = 'color'; c.value = p.color; c.setAttribute('aria-label', tr('Couleur de la pastille'));
    var save = mk('button', 'btn small', tr('Enregistrer la pastille'));
    save.onclick = function () {
      api('POST', '/api/providers/set', { src: p.src, letter: l.value, color: c.value }).then(loadSubs);
    };
    var auto = mk('button', 'link', tr('Automatique'));
    auto.onclick = function () { api('POST', '/api/providers/set', { src: p.src, letter: '', color: '' }).then(loadSubs); };
    tools.append(mk('span', 'help', tr('Pastille')), l, c, save);
    if (p.letter_set || p.color_set) tools.append(auto);
    tools.style.marginTop = '6px';
    card.append(tools);
    return card;
  }

  /* ================= BIBLIOTHÈQUE ================= */
  // films et séries séparés : les nombres et les titres ne concernent que le type choisi
  var libCats = [], libItems = [], libCat = 0, libKind = 'movie';
  Array.prototype.forEach.call(document.querySelectorAll('[data-lk]'), function (b) {
    b.onclick = function () {
      libKind = b.getAttribute('data-lk'); libCat = 0;
      Array.prototype.forEach.call(document.querySelectorAll('[data-lk]'), function (x) {
        x.setAttribute('aria-selected', String(x === b));
      });
      loadLib();
    };
  });
  function loadLib() {
    return api('GET', '/api/library?kind=' + libKind + '&sort=' + $('libsort').value + (libCat ? '&cat=' + libCat : '')).then(function (d) {
      libCats = d.cats; libItems = d.items;
      renderLibCats(d.total); renderLibItems(d.missing);
    }).catch(fail('libsum'));
  }
  function renderLibCats(total) {
    var ul = $('libcats'); ul.textContent = '';
    var all = mk('li', 'stack' + (!libCat ? ' sel' : ''));
    var top0 = mk('div', 'top'), b0 = mk('button', 'name link', tr(libKind === 'series' ? 'Toutes les séries' : 'Tous les films'));
    b0.style.cssText = 'text-align:left;color:inherit;padding:0;font-size:16px';
    b0.onclick = function () { libCat = 0; loadLib(); };
    top0.append(b0, mk('span', 'count', String(total))); all.append(top0); ul.append(all);
    libCats.forEach(function (c, i) {
      var li = mk('li', 'stack' + (c.id === libCat ? ' sel' : ''));
      var top = mk('div', 'top');
      var n = mk('button', 'name link', c.name); n.style.cssText = 'text-align:left;color:inherit;padding:0;font-size:16px';
      n.onclick = function () { libCat = c.id; loadLib(); };
      top.append(n, mk('span', 'count', String(c.count)));
      li.append(top);
      var acts = mk('div', 'acts');
      var up = mk('button', 'link', '▲'); up.title = tr('Monter'); up.disabled = i === 0;
      up.onclick = function () { api('POST', '/api/library/cats/move', { id: c.id, delta: -1 }).then(loadLib); };
      var dn = mk('button', 'link', '▼'); dn.title = tr('Descendre'); dn.disabled = i === libCats.length - 1;
      dn.onclick = function () { api('POST', '/api/library/cats/move', { id: c.id, delta: 1 }).then(loadLib); };
      var rn = mk('button', 'link', tr('Renommer'));
      rn.onclick = function () {
        askText(tr('Renommer la catégorie'), tr('Nom'), c.name, function (v) {
          return api('POST', '/api/library/cats/rename', { id: c.id, name: v }).then(loadLib);
        });
      };
      var del = mk('button', 'link', tr('Supprimer')); del.style.color = '#FF9DA1';
      del.onclick = function () {
        dialog(tr('Supprimer « {n} » ?', { n: c.name }), function (box) {
          box.append(mk('p', 'help', tr('Que deviennent ses {n} titres ?', { n: c.count })));
          var sel = mk('select', 'w100');
          var o0 = mk('option', '', tr('Ils quittent la Bibliothèque')); o0.value = ''; sel.append(o0);
          libCats.forEach(function (x) {
            if (x.id === c.id) return;
            var o = mk('option', '', tr('Les ranger dans « {n} »', { n: x.name })); o.value = x.id; sel.append(o);
          });
          box.append(sel);
          return sel;
        }, function (sel) {
          return api('DELETE', '/api/library/cats?id=' + c.id + (sel.value ? '&into=' + sel.value : ''))
            .then(function () { if (libCat === c.id) libCat = 0; return loadLib(); });
        }, tr('Supprimer'));
      };
      acts.append(up, dn, rn, del);
      li.append(acts);
      ul.append(li);
    });
  }
  function renderLibItems(missing) {
    var ul = $('libitems'), term = norm($('libq').value.trim()); ul.textContent = '';
    var shown = libItems.filter(function (it) { return !term || norm(it.name).indexOf(term) > -1; });
    if (!shown.length) ul.append(mk('li', 'empty', tr(libItems.length ? 'Rien ne correspond.' : 'Rien ici pour l’instant. Ajoutez des titres depuis le téléviseur (bouton « Bibliothèque » d’une fiche), ou depuis vos dossiers dans la section Médiathèque.')));
    shown.forEach(function (it) {
      var li = mk('li');
      li.append(posterNode(it));
      var n = mk('span', 'name'); n.append(document.createTextNode(it.name));
      n.append(mk('small', '', tr(it.kind === 'movie' ? 'Film' : 'Série')));
      li.append(n);
      var sel = mk('select'); sel.setAttribute('aria-label', tr('Catégorie'));
      libCats.forEach(function (c) { var o = mk('option', '', c.name); o.value = c.id; sel.append(o); });
      sel.value = it.lib_cat;
      sel.onchange = function () {
        api('POST', '/api/library/move', { kind: it.kind, id: it.id, cat: Number(sel.value) }).then(loadLib).catch(fail('libsum'));
      };
      var rm = mk('button', 'link', tr('Retirer')); rm.style.color = '#FF9DA1';
      rm.onclick = function () { api('POST', '/api/library/remove', { kind: it.kind, id: it.id }).then(loadLib); };
      li.append(sel, rm);
      ul.append(li);
    });
    $('libsum').textContent = tr('{n} titres', { n: shown.length }) +
      (missing ? ' · ' + tr('{n} retirés du catalogue par le fournisseur (ils reviendront s’il les remet)', { n: missing }) : '');
  }
  $('lib-new').onclick = function () {
    askText(tr('Nouvelle catégorie'), tr('Nom'), '', function (v) {
      return api('POST', '/api/library/cats', { name: v }).then(loadLib);
    }, tr('Créer'));
  };
  var lq; $('libq').oninput = function () { clearTimeout(lq); lq = setTimeout(function () { renderLibItems(0); }, 200); };
  $('libsort').onchange = loadLib;

  /* ================= MES BOUQUETS ================= */
  var bqKind = 'live';
  var KIND_LABEL = { live: 'chaînes', vod: 'films', series: 'séries' };
  function bqUnit() { return tr(KIND_LABEL[bqKind]); }

  function loadBouquets(keep) {
    loadLock();
    return api('GET', '/api/bouquets?kind=' + bqKind).then(function (d) {
      bqs = d.bouquets;
      if (!keep || !bqs.some(function (b) { return b.bouquet === curBq; })) curBq = bqs.length ? bqs[0].bouquet : null;
      renderBouquets();
      return curBq ? loadBqChannels() : renderBqChannels();
    }).catch(fail('bq-sum'));
  }
  function renderBouquets() {
    var ul = $('bqlist'); ul.textContent = '';
    if (!bqs.length) { ul.append(mk('li', 'empty', tr('Aucun bouquet pour l’instant.'))); return; }
    bqs.forEach(function (b, i) {
      var li = mk('li', 'stack' + (b.bouquet === curBq ? ' sel' : ''));
      var top = mk('div', 'top');
      top.append(mk('span', 'handle', '☰'));
      var n = mk('button', 'name link'); n.style.cssText = 'text-align:left;color:inherit;padding:0;font-size:16px';
      n.append(document.createTextNode(b.name));
      n.onclick = function () { curBq = b.bouquet; renderBouquets(); loadBqChannels(); };
      if (b.follow) {
        var ft = mk('span', 'tag fus', tr('fusion'));
        ft.title = tr('Suit {n} catégorie(s), mis à jour à chaque synchro', { n: b.follow.cats.length });
        top.append(n, ft, mk('span', 'count', b.count + ' ' + (bqKind === 'live' ? tr('ch.') : '')));
      } else top.append(n, mk('span', 'count', b.count + ' ' + (bqKind === 'live' ? tr('ch.') : '')));
      li.append(top);
      var acts = mk('div', 'acts'); li.append(acts);
      var up = mk('button', 'link', '▲'); up.title = tr('Monter'); up.disabled = i === 0;
      up.onclick = function () { api('POST', '/api/bouquets/move', { id: b.bouquet, delta: -1 }).then(function () { loadBouquets(true); }); };
      var dn = mk('button', 'link', '▼'); dn.title = tr('Descendre'); dn.disabled = i === bqs.length - 1;
      dn.onclick = function () { api('POST', '/api/bouquets/move', { id: b.bouquet, delta: 1 }).then(function () { loadBouquets(true); }); };
      var rn = mk('button', 'link', tr('Renommer'));
      rn.onclick = function () {
        askText(tr('Renommer le bouquet'), tr('Nom'), b.name, function (v) {
          return api('POST', '/api/bouquets/rename', { id: b.bouquet, name: v }).then(function () { loadBouquets(true); });
        });
      };
      var del = mk('button', 'link', tr('Supprimer')); del.style.color = '#FF9DA1';
      del.onclick = function () {
        confirmBox(tr('Supprimer « {n} » ?', { n: b.name }), tr('Le bouquet disparaît de la TV. Le contenu lui-même n’est pas touché.'), function () {
          return api('DELETE', '/api/bouquets?id=' + b.bouquet).then(function () { curBq = null; loadBouquets(); });
        }, tr('Supprimer'));
      };
      var rl = mk('button', 'link', b.follow ? tr('Règle') : tr('Fusionner…'));
      rl.title = b.follow ? tr('Catégories suivies, doublons, ordre') : tr('Faire suivre à ce bouquet des catégories des fournisseurs');
      rl.onclick = function () { followDialog(b); };
      acts.append(up, dn, rn, rl, lockButton(bqKind, 'b' + b.bouquet, renderBouquets), del);
      ul.append(li);
    });
  }
  function loadBqChannels() {
    var path = bqKind === 'live' ? '/api/live?cat=b' + curBq
             : (bqKind === 'vod' ? '/api/vod?cat=b' + curBq + '&limit=200' : '/api/series?cat=b' + curBq + '&limit=200');
    return api('GET', path).then(function (d) {
      bqChans = d.channels || d.items || []; renderBqChannels();
    }).catch(fail('bq-sum'));
  }
  function renderBqChannels() {
    var ul = $('bqchans'); ul.textContent = '';
    $('bq-sum').textContent = bqChans.length + ' ' + bqUnit();
    var b = bqs.filter(function (x) { return x.bouquet === curBq; })[0];
    $('bq-title').textContent = b ? b.name : tr('Contenu');
    $('bq-add').disabled = !b;
    $('bq-renum').disabled = !b || bqKind !== 'live';
    $('bq-renum').classList.toggle('hidden', bqKind !== 'live');
    $('bq-add').textContent = tr('Ajouter des {u}', { u: bqUnit() });
    $('bq-hint').textContent = b && b.follow
      ? tr('Bouquet fusionné, refait à chaque synchro. Ce que vous retirez reste retiré, ce que vous ajoutez reste. Glisser une ligne garde votre ordre.')
      : bqKind === 'live'
      ? tr("Glissez les lignes pour changer l'ordre. Cet ordre sert aussi à la renumérotation.")
      : tr("Glissez les lignes pour changer l'ordre d'affichage sur la TV.");
    if (!b) { ul.append(mk('li', 'empty', tr('Créez un bouquet pour commencer.'))); $('bq-sum').textContent = ''; return; }
    if (!bqChans.length) { ul.append(mk('li', 'empty', tr('Bouquet vide. Utilisez « Ajouter des {u} ».', { u: bqUnit() }))); }
    bqChans.forEach(function (c) {
      var li = mk('li'); li.draggable = true;
      li.append(mk('span', 'handle', '☰'));
      if (bqKind === 'live') {
        // le numéro dans ce bouquet : un clic pour le changer (vide = son numéro habituel)
        var num = mk('button', 'count num-edit' + (c.num_own ? ' own' : ''), String(c.num));
        num.title = tr('Numéro dans ce bouquet');
        num.onclick = function (e) {
          e.stopPropagation();
          askText(tr('Numéro de {n} dans « {b} »', { n: c.name, b: $('bq-title').textContent }),
                  tr('Numéro (vide : son numéro habituel)'), c.num_own ? String(c.num) : '', function (v) {
            return api('POST', '/api/bouquets/number', { id: curBq, chan: c.id, num: v.trim() }).then(loadBqChannels);
          });
        };
        li.append(num, srcNode(c), logoEdit(c));
      }
      else li.append(posterNode(c));
      var n = mk('span', 'name'); n.append(document.createTextNode(c.name));
      if (c.orig_name && c.orig_name !== c.name) n.append(mk('small', '', tr('Fournisseur : {n}', { n: c.orig_name })));
      li.append(n);
      if (bqKind === 'live') tags(c).forEach(function (t) { li.append(t); });
      if (bqKind === 'live') {
        // sources de secours : la même chaîne chez l'autre fournisseur ou dans une autre qualité
        var sb = mk('button', 'link bk-btn' + (c.backups ? ' on' : ''), c.backups ? tr('Secours ({n})', { n: c.backups }) : tr('+ Secours'));
        sb.title = tr('Sources de secours : la TV y passe toute seule si la chaîne coupe');
        sb.onclick = function (e) { e.stopPropagation(); editBackups(c); };
        li.append(sb);
      }
      var rm = mk('button', 'link', tr('Retirer')); rm.style.color = '#FF9DA1';
      rm.onclick = function () {
        api('POST', '/api/bouquets/remove', { id: curBq, channels: [c.id] }).then(function () { loadBouquets(true); });
      };
      li.append(rm);
      ul.append(li);
    });

  }
  /* ---------- sources de secours d'une chaîne ---------- */
  function editBackups(c) {
    var st = { list: [], sugg: [], main: null };
    function srcLine(x) {
      return x.name + (x.provider ? ' · ' + x.provider : '') + (x.quality ? ' · ' + x.quality : '');
    }
    dialog(tr('Sources de {n}', { n: c.name }), function (box) {
      box.classList.add('bk-dlg');
      box.append(mk('p', 'help', tr('La TV démarre sur la première source. Si l’image se coupe, se fige ou se répète, elle passe toute seule à la suivante. Une source qui a coupé {n} fois dans la journée passe en dernier.', { n: 3 })));
      var cur = mk('ol', 'bk-list'), sug = mk('ul', 'bk-list sugg');
      box.append(mk('label', 'lbl', tr('Ordre des sources')), cur, mk('label', 'lbl', tr('Même chaîne trouvée ailleurs')), sug);
      var srch = mk('input', 'edit w100'); srch.placeholder = tr('Chercher une autre chaîne…');
      var res = mk('ul', 'bk-list sugg');
      box.append(srch, res);
      function draw() {
        cur.textContent = ''; sug.textContent = '';
        var main = mk('li', 'main'); main.append(mk('span', 'nm', srcLine(st.main)), mk('span', 'tag', tr('principale')));
        if (st.main.fails) main.append(mk('span', 'fails', tr('{n} coupure(s) aujourd’hui', { n: st.main.fails })));
        cur.append(main);
        st.list.forEach(function (x, i) {
          var li = mk('li'); li.append(mk('span', 'nm', srcLine(x)));
          if (x.fails) li.append(mk('span', 'fails', tr('{n} coupure(s) aujourd’hui', { n: x.fails })));
          var up = mk('button', 'link', '↑'), dn = mk('button', 'link', '↓'), rm = mk('button', 'link', '✕');
          up.disabled = !i; dn.disabled = i === st.list.length - 1; rm.style.color = '#FF9DA1';
          up.onclick = function () { st.list.splice(i - 1, 0, st.list.splice(i, 1)[0]); draw(); };
          dn.onclick = function () { st.list.splice(i + 1, 0, st.list.splice(i, 1)[0]); draw(); };
          rm.onclick = function () { st.sugg.unshift(st.list.splice(i, 1)[0]); draw(); };
          li.append(up, dn, rm); cur.append(li);
        });
        if (!st.list.length) cur.append(mk('li', 'empty', tr('Pas encore de source de secours.')));
        st.sugg.forEach(function (x, i) {
          var li = mk('li'), add = mk('button', 'btn small', tr('Ajouter'));
          add.onclick = function () { st.list.push(st.sugg.splice(i, 1)[0]); draw(); };
          li.append(mk('span', 'nm', srcLine(x)), add); sug.append(li);
        });
        if (!st.sugg.length) sug.append(mk('li', 'empty', tr('Aucune autre chaîne du même nom.')));
      }
      var t = null;
      srch.oninput = function () {
        clearTimeout(t);
        t = setTimeout(function () {
          var v = srch.value.trim(); res.textContent = '';
          if (v.length < 2) return;
          api('GET', '/api/channels/admin?q=' + encodeURIComponent(v)).then(function (d) {
            var taken = [c.id].concat(st.list.map(function (x) { return x.id; }));
            (d.channels || d || []).filter(function (x) { return taken.indexOf(x.id) < 0; }).slice(0, 12).forEach(function (x) {
              var li = mk('li'), add = mk('button', 'btn small', tr('Ajouter'));
              var item = { id: x.id, name: x.name, provider: provName(x.src), quality: x.quality || '', fails: 0 };
              add.onclick = function () { st.list.push(item); li.remove(); draw(); };
              li.append(mk('span', 'nm', srcLine(item)), add); res.append(li);
            });
          });
        }, 300);
      };
      cur.append(mk('li', 'empty', tr('Chargement…')));
      api('GET', '/api/live/sources?id=' + c.id).then(function (d) {
        st.main = d.main; st.list = d.sources || []; st.sugg = d.suggest || []; draw();
      }).catch(function (e) { cur.textContent = e.message; });
      return null;
    }, function () {
      return api('POST', '/api/live/sources', { id: c.id, alts: st.list.map(function (x) { return x.id; }) }).then(loadBqChannels);
    }, tr('Enregistrer'));
  }
  makeSortable($('bqchans'), function () {
    var ids = Array.prototype.map.call($('bqchans').children, function (li, i) { return bqChans[i] && bqChans[i].id; });
    // l'ordre du DOM a changé : on relit les identifiants dans leur nouvel ordre
    var order = [], nodes = Array.prototype.slice.call($('bqchans').children);
    var before = bqChans.slice();
    nodes.forEach(function (node) {
      var name = node.querySelector('.name') ? node.querySelector('.name').firstChild.textContent : '';
      var idx = before.findIndex(function (c) { return c && c.name === name; });
      if (idx >= 0) { order.push(before[idx].id); before[idx] = null; }
    });
    if (order.length !== bqChans.length) { loadBqChannels(); return; }
    api('POST', '/api/bouquets/items', { id: curBq, channels: order })
      .then(function () { say('bq-sum', tr('Ordre enregistré')); loadBqChannels(); }).catch(fail('bq-sum'));
    void ids;
  });
  document.querySelectorAll('[data-bqk]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-bqk]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      bqKind = b.dataset.bqk; curBq = null;
      loadBouquets();
    };
  });
  $('bq-new').onclick = function () {
    askText(tr('Nouveau bouquet'), tr('Nom'), '', function (v) {
      return api('POST', '/api/bouquets/create', { name: v || tr('Nouveau bouquet'), kind: bqKind })
        .then(function (r) { curBq = r.id; return loadBouquets(true); });
    }, tr('Créer'));
  };
  /* ---------- bouquets fusionnés : des catégories de un ou plusieurs fournisseurs, suivies à chaque synchro ---------- */
  function followDialog(b) {
    var editing = !!b;
    Promise.all([api('GET', '/api/categories?all=1&kind=' + bqKind),
                 editing ? api('GET', '/api/bouquets/rule?id=' + b.bouquet) : Promise.resolve(null),
                 provs.length ? Promise.resolve(null) : api('GET', '/api/providers')]).then(function (res) {
      if (res[2]) setProviders(res[2].providers);
      var provider = res[0].filter(function (c) { return !c.own; });
      var info = res[1], rule = (info && info.follow) || null;
      var byId = {}; provider.forEach(function (c) { byId[c.id] = c; });
      var st = { cats: rule ? rule.cats.slice() : [] };
      // une catégorie de la règle disparue chez le fournisseur reste affichée (elle peut revenir)
      if (info) info.cats.forEach(function (c) { if (!byId[c.id]) byId[c.id] = { id: c.id, name: c.name || tr('(catégorie disparue)'), src: c.src, count: 0, gone: true }; });
      var title = editing ? tr('Règle de « {n} »', { n: b.name })
                          : (bqKind === 'live' ? tr('Bouquet depuis des catégories') : tr('Bouquet depuis des catégories'));
      dialog(title, function (box) {
        $('dlg').classList.add('wide');
        box.classList.add('fus-dlg');
        var name = null;
        if (!editing) {
          box.append(mk('label', 'lbl', tr('Nom du bouquet')));
          name = mk('input', 'edit w100'); name.type = 'text'; box.append(name);
        }
        var cols = mk('div', 'fus-cols'); box.append(cols);
        var left = mk('div', 'fus-col'), right = mk('div', 'fus-col');
        cols.append(left, right);
        left.append(mk('label', 'lbl', tr('Catégories des fournisseurs')));
        var q = mk('input', 'edit w100'); q.type = 'search'; q.placeholder = tr('Filtrer (ex. nouveau, policier)…');
        var list = mk('ul', 'bk-list fus-list');
        left.append(q, list);
        right.append(mk('label', 'lbl', tr('Réunies dans ce bouquet')));
        var chosen = mk('ol', 'bk-list fus-list'); right.append(chosen);

        var follow = null;
        if (!editing) {
          var fl = mk('label', 'chk'); follow = mk('input'); follow.type = 'checkbox'; follow.checked = true;
          fl.append(follow, mk('span', '', tr('Suivre les mises à jour : à chaque synchro, ce que le fournisseur ajoute arrive et ce qu’il retire disparaît')));
          box.append(fl);
        }
        var opts = mk('div', 'fus-opts'); box.append(opts);
        var dl = mk('label', 'chk'), dedupe = mk('input'); dedupe.type = 'checkbox';
        dedupe.checked = rule ? rule.dedupe : true;
        dl.append(dedupe, mk('span', '', bqKind === 'live' ? tr('Une même chaîne une seule fois (FHD, HD, SD ou chez l’autre fournisseur)')
                                                           : tr('Un même titre une seule fois (chez les deux fournisseurs ou en plusieurs qualités)')));
        opts.append(dl);
        var row = mk('div', 'fus-row'); opts.append(row);
        var g1 = mk('div', ''), g2 = mk('div', '');
        g1.append(mk('label', 'lbl', tr('En cas de doublon, garder')));
        var prefer = mk('select', 'w100');
        [['quality', tr('La meilleure qualité (FHD d’abord)')]].concat(provs.map(function (p) {
          return ['src:' + p.src, tr('Celui de {p} d’abord', { p: p.name })];
        })).forEach(function (o) { var e = mk('option', '', o[1]); e.value = o[0]; prefer.append(e); });
        prefer.value = rule ? rule.prefer : 'quality';
        if (!prefer.value) prefer.value = 'quality';
        g1.append(prefer);
        g2.append(mk('label', 'lbl', tr('Ordre')));
        var ord = mk('select', 'w100');
        var ORD = bqKind === 'live'
          ? [['provider', tr('Ordre des catégories, puis numéros')], ['new', tr('Par numéro')], ['alpha', tr('Alphabétique')]]
          : [['new', tr('Les plus récents d’abord')], ['provider', tr('Ordre du fournisseur')], ['alpha', tr('Alphabétique')]];
        if (rule && rule.ord === 'manual') ORD.push(['manual', tr('Mon ordre (fait à la main, les nouveautés en tête)')]);
        ORD.forEach(function (o) { var e = mk('option', '', o[1]); e.value = o[0]; ord.append(e); });
        ord.value = rule ? rule.ord : ORD[0][0];
        g2.append(ord);
        row.append(g1, g2);
        var lang = null;
        if (bqKind !== 'live') {
          // séparer les versions françaises des VOST (lu dans le nom du titre : « (VOST) », « VOSTFR », « [VO] »…)
          var g3 = mk('div', 'fus-lang');
          g3.append(mk('label', 'lbl', tr('Versions')));
          lang = mk('select', 'w100');
          [['all', tr('Toutes (françaises et VOST)')], ['fr', tr('Françaises seulement (sans les VOST)')],
           ['vost', tr('VOST seulement')]].forEach(function (o) { var e = mk('option', '', o[1]); e.value = o[0]; lang.append(e); });
          lang.value = (rule && rule.lang) || 'all';
          g3.append(lang);
          opts.append(g3);
        }
        var backup = null;
        if (bqKind === 'live') {
          var bl = mk('label', 'chk'); backup = mk('input'); backup.type = 'checkbox';
          backup.checked = rule ? rule.backup : true;
          bl.append(backup, mk('span', '', tr('Les doublons écartés deviennent les sources de secours de la chaîne gardée (sauf si vous avez déjà choisi ses sources)')));
          opts.append(bl);
        }
        var sum = mk('p', 'summary fus-sum'); box.append(sum);

        if (info && info.excluded.length) {
          box.append(mk('label', 'lbl', tr('Retirés à la main ({n}) : ils ne reviennent pas aux mises à jour', { n: info.excluded.length })));
          var ex = mk('ul', 'bk-list');
          info.excluded.forEach(function (x) {
            var li = mk('li'), back = mk('button', 'btn small', tr('Remettre'));
            back.onclick = function () {
              api('POST', '/api/bouquets/restore', { id: b.bouquet, keys: [x.key] }).then(function () { li.remove(); loadBouquets(true); });
            };
            li.append(mk('span', 'nm', x.name), back); ex.append(li);
          });
          box.append(ex);
        }
        if (editing) {
          var stop = mk('button', 'link', tr('Ne plus suivre (garder le contenu actuel tel quel)'));
          stop.style.color = '#FF9DA1';
          stop.onclick = function () {
            api('POST', '/api/bouquets/rule', { id: b.bouquet, follow: null }).then(function () { $('dlg').close(); loadBouquets(true); });
          };
          box.append(stop);
        }

        // la catégorie, son fournisseur (pastille et nom) et son nombre de titres
        function line(c) {
          var w = mk('span', 'nm');
          if (provs.length > 1) w.append(srcNode(c));
          w.append(document.createTextNode(' ' + c.name));
          var ex = [];
          if (provs.length > 1 && provName(c.src)) ex.push(provName(c.src));
          if (!c.gone) ex.push(String(c.count));
          if (ex.length) w.append(mk('small', 'fus-meta', ' · ' + ex.join(' · ')));
          return w;
        }
        function drawList() {
          var v = (q.value || '').trim().toLowerCase();
          list.textContent = '';
          provider.filter(function (c) { return st.cats.indexOf(c.id) < 0 && (!v || (c.name + ' ' + provName(c.src)).toLowerCase().indexOf(v) >= 0); })
            .forEach(function (c) {
              var li = mk('li'), add = mk('button', 'btn small', tr('Ajouter'));
              add.onclick = function () {
                st.cats.push(c.id);
                if (name && !name.value.trim()) name.value = c.name.replace(/^\s*[A-Z]{2,3}\s*[|:-]\s*/, '');
                draw();
              };
              li.append(line(c), add); list.append(li);
            });
          if (!list.children.length) list.append(mk('li', 'empty', tr('Aucune catégorie.')));
        }
        function drawChosen() {
          chosen.textContent = '';
          st.cats.forEach(function (id, i) {
            var c = byId[id] || { id: id, name: id, count: 0 };
            var li = mk('li'); li.append(line(c));
            var up = mk('button', 'link', '↑'), rm = mk('button', 'link', '✕');
            up.disabled = !i; rm.style.color = '#FF9DA1';
            up.title = tr('Monter');
            up.onclick = function () { st.cats.splice(i - 1, 0, st.cats.splice(i, 1)[0]); draw(); };
            rm.onclick = function () { st.cats.splice(i, 1); draw(); };
            li.append(up, rm); chosen.append(li);
          });
          if (!st.cats.length) chosen.append(mk('li', 'empty', tr('Ajoutez une ou plusieurs catégories, de n’importe quel fournisseur.')));
        }
        var pt = null;
        function preview() {
          clearTimeout(pt);
          var on = !follow || follow.checked;
          opts.style.display = on ? '' : 'none';
          if (!st.cats.length) { sum.textContent = ''; return; }
          if (!on) {
            var n = st.cats.reduce(function (a, id) { return a + ((byId[id] && byId[id].count) || 0); }, 0);
            sum.textContent = tr('Copie unique : {n} {u}, qui ne bougeront plus.', { n: n, u: bqUnit() });
            return;
          }
          sum.textContent = tr('Calcul…');
          pt = setTimeout(function () {
            api('POST', '/api/bouquets/preview', { kind: bqKind, follow: ctxRule(), id: editing ? b.bouquet : 0 }).then(function (r) {
              sum.textContent = r.dups
                ? tr('{n} {u} · {d} doublon(s) écarté(s) sur {t}', { n: r.count, u: bqUnit(), d: r.dups, t: r.total })
                : tr('{n} {u}, aucun doublon', { n: r.count, u: bqUnit() });
            }).catch(function (e) { sum.textContent = e.message; });
          }, 250);
        }
        function ctxRule() {
          return { cats: st.cats, dedupe: dedupe.checked, prefer: prefer.value, ord: ord.value, backup: backup ? backup.checked : true,
                   lang: lang ? lang.value : 'all' };
        }
        function draw() { drawList(); drawChosen(); preview(); }
        q.oninput = drawList;
        [dedupe, prefer, ord, backup, follow, lang].forEach(function (e) { if (e) e.onchange = preview; });
        draw();
        return { name: name, follow: follow, rule: ctxRule };
      }, function (c) {
        if (!st.cats.length) return Promise.reject(new Error(tr('Choisissez au moins une catégorie.')));
        if (editing) return api('POST', '/api/bouquets/rule', { id: b.bouquet, follow: c.rule() }).then(function () { return loadBouquets(true); });
        var nm = c.name.value.trim() || (byId[st.cats[0]] && byId[st.cats[0]].name) || tr('Nouveau bouquet');
        var body = c.follow.checked ? { name: nm, kind: bqKind, follow: c.rule() } : { name: nm, kind: bqKind, cats: st.cats };
        return api('POST', '/api/bouquets/create', body).then(function (r) { curBq = r.id; return loadBouquets(true); });
      }, editing ? tr('Enregistrer') : tr('Créer'));
    }).catch(fail('bq-sum'));
  }
  $('bq-from-cat').onclick = function () { followDialog(null); };
  $('bq-renum').onclick = function () {
    dialog(tr('Renuméroter « {n} »', { n: $('bq-title').textContent }), function (box) {
      box.append(mk('p', 'help', tr('Les chaînes du bouquet sont numérotées dans leur ordre actuel, pour ce bouquet.')));
      box.append(mk('label', 'lbl', tr('Premier numéro')));
      var i = mk('input', 'edit'); i.type = 'text'; i.inputMode = 'numeric'; i.value = '1'; box.append(i);
      box.append(mk('label', 'lbl', tr('Pas')));
      var s = mk('input', 'edit'); s.type = 'text'; s.inputMode = 'numeric'; s.value = '1'; box.append(s);
      var lab = mk('label', 'chk'), ev = mk('input'); ev.type = 'checkbox';
      lab.append(ev, mk('span', '', tr('Utiliser aussi ces numéros dans « Toutes les chaînes » et les autres listes')));
      box.append(lab);
      box.append(mk('p', 'help', tr('Sinon, ces numéros ne valent que dans ce bouquet : une chaîne peut avoir un autre numéro ailleurs.')));
      return { i: i, s: s, ev: ev };
    }, function (c) {
      return api('POST', '/api/bouquets/renumber', { id: curBq, start: c.i.value, step: c.s.value, everywhere: c.ev.checked })
        .then(function (r) { say('bq-sum', tr('{n} chaînes renumérotées', { n: r.renumbered })); return loadBqChannels(); });
    }, tr('Renuméroter'));
  };
  $('bq-add').onclick = function () {
    api('GET', '/api/categories?all=1&kind=' + bqKind).then(function (d) {
      var provider = d.filter(function (c) { return !c.own; });
      dialog(tr('Ajouter des {u}', { u: bqUnit() }), function (box) {
        var tools = mk('div', 'tools');
        var q = mk('input'); q.type = 'search'; q.placeholder = tr('Rechercher'); q.className = 'grow';
        var sel = mk('select');
        var optAll = mk('option', '', tr('Toutes les catégories')); optAll.value = 'all'; sel.append(optAll);
        provider.forEach(function (c) { var o = mk('option', '', srcPrefix(c) + c.name); o.value = c.id; sel.append(o); });
        var all = mk('button', 'btn small', tr('Tout cocher'));
        tools.append(q, sel, all); box.append(tools);
        var ul = mk('ul', 'scroll'); ul.style.maxHeight = '320px'; box.append(ul);
        var info = mk('p', 'help', ''); box.append(info);
        var current = [];
        function load() {
          var url = bqKind === 'live'
            ? '/api/channels/admin?cat=' + encodeURIComponent(sel.value || 'all') + '&q=' + encodeURIComponent(q.value)
            : (sel.value && sel.value !== 'all'
                ? '/api/' + (bqKind === 'vod' ? 'vod' : 'series') + '?cat=' + encodeURIComponent(sel.value) + '&limit=200&sort=server&admin=1'
                : '/api/search?q=' + encodeURIComponent(q.value));
          api('GET', url).then(function (res) {
            var list = bqKind === 'live' ? res
                     : (res.items || (bqKind === 'vod' ? res.vod : res.series) || []);
            var have = {};
            bqChans.forEach(function (c) { have[c.id] = 1; });
            var term = q.value.trim().toLowerCase();
            current = list.filter(function (c) {
              if (have[c.id]) return false;
              if (bqKind !== 'live' && term && c.name.toLowerCase().indexOf(term) < 0) return false;
              return true;
            });
            ul.textContent = '';
            if (!current.length) ul.append(mk('li', 'empty', tr(bqKind === 'live' ? 'Aucune chaîne à ajouter ici.'
              : 'Rien à ajouter ici. Choisissez un bouquet, ou tapez au moins deux lettres.')));
            current.forEach(function (c) {
              var li = mk('li');
              var cb = mk('input'); cb.type = 'checkbox'; cb.value = c.id; cb.className = 'pick';
              li.append(cb);
              if (bqKind === 'live') li.append(logoNode(c), mk('span', 'count', String(c.num)), srcNode(c));
              else li.append(posterNode(c));
              li.append(mk('span', 'name', c.name));
              if (bqKind === 'live') tags(c).forEach(function (t) { li.append(t); });
              ul.append(li);
            });
            info.textContent = tr('{n} {u} disponibles', { n: current.length, u: bqUnit() });
          });
        }
        var t; q.oninput = function () { clearTimeout(t); t = setTimeout(load, 300); };
        sel.onchange = load;
        all.onclick = function () {
          var boxes = ul.querySelectorAll('.pick'), on = !boxes[0] || !boxes[0].checked;
          Array.prototype.forEach.call(boxes, function (b) { b.checked = on; });
        };
        load();
        return ul;
      }, function (ul) {
        var ids = Array.prototype.map.call(ul.querySelectorAll('.pick:checked'), function (b) { return Number(b.value); });
        if (!ids.length) return Promise.resolve();
        return api('POST', '/api/bouquets/add', { id: curBq, channels: ids })
          .then(function (r) { say('bq-sum', tr('{n} {u} ajoutés', { n: r.added, u: bqUnit() })); return loadBouquets(true); });
      }, tr('Ajouter'));
    });
  };

  /* ================= CHAÎNES ================= */
  function fillCatSelect(id, kind) {
    return api('GET', '/api/categories?all=1&kind=' + (kind || 'live')).then(function (d) {
      var sel = $(id), cur = sel.value; sel.length = 1;
      d.forEach(function (c) {
        var o = mk('option', '', (c.own ? '★ ' : '') + srcPrefix(c) + c.name + (c.hidden ? tr(' (masqué)') : ''));
        o.value = c.id; sel.append(o);
      });
      sel.value = cur;
    });
  }
  function loadChans() {
    return api('GET', '/api/channels/admin?cat=' + encodeURIComponent($('ccat').value) + '&q=' + encodeURIComponent($('cq').value.trim()))
      .then(function (d) { chans = d; renderChans(); }).catch(fail('csummary'));
  }
  function renderChans() {
    var ul = $('clist'); ul.textContent = '';
    var used = {}; chans.forEach(function (c) { used[c.num] = (used[c.num] || 0) + 1; });
    if (!chans.length) ul.append(mk('li', 'empty', tr('Aucune chaîne.')));
    chans.forEach(function (c) {
      var li = mk('li', c.hidden ? 'off' : '');
      var num = mk('input', 'edit num'); num.inputMode = 'numeric'; num.value = c.num;
      num.setAttribute('aria-label', tr('Numéro de {n}', { n: c.name }));
      if (used[c.num] > 1) { num.style.color = '#FFB37A'; num.title = tr('Ce numéro est utilisé par plusieurs chaînes'); }
      var wrap = mk('div'); wrap.style.cssText = 'flex:1;min-width:0;display:flex;flex-direction:column;gap:3px';
      var name = mk('input', 'edit title'); name.value = c.name; name.setAttribute('aria-label', tr('Nom de la chaîne'));
      wrap.append(name, mk('span', 'orig', c.manual ? tr('Ajoutée à la main · n° {n} · {o}', { n: c.orig_num, o: c.orig_name })
        : tr('Fournisseur : n° {n} · {o}', { n: c.orig_num, o: c.orig_name }) + (c.cat_name ? ' · ' + c.cat_name : '')));
      var state = mk('span', 'ok', '');
      li.append(srcNode(c), logoEdit(c), num, wrap);
      tags(c).forEach(function (t) { li.append(t); });
      if (c.epg) { var e = mk('span', 'tag epg', tr('Guide')); e.title = c.epg; li.append(e); }
      li.append(state);
      if (c.manual) {
        var lk = mk('button', 'link', tr('Lien'));
        lk.onclick = function () { editManualUrl(c); };
        var del = mk('button', 'link danger', tr('Supprimer'));
        del.onclick = function () {
          confirmBox(tr('Supprimer « {n} »', { n: c.name }), tr('Cette chaîne ajoutée à la main sera retirée de Luciole, de vos bouquets et de vos favoris.'), function () {
            return api('POST', '/api/manual/remove', { ids: [c.id] }).then(function () { fillCatSelect('ccat').then(loadChans); });
          }, tr('Supprimer'));
        };
        li.append(lk, del);
      }
      if (c.custom) {
        var r = mk('button', 'link', tr('Rétablir'));
        r.onclick = function () { send(c, null, null, state); };
        li.append(r);
      }
      function commit() {
        var n = num.value.trim(), t = name.value.trim();
        if (String(c.num) === n && c.name === t) return;
        send(c, t === c.orig_name ? null : t, n === String(c.orig_num) ? null : n, state);
      }
      [num, name].forEach(function (inp) {
        inp.addEventListener('keydown', function (e) {
          if (e.key === 'Enter') inp.blur();
          if (e.key === 'Escape') { num.value = c.num; name.value = c.name; inp.blur(); }
        });
        inp.addEventListener('change', commit);
      });
      ul.append(li);
    });
    $('csummary').textContent = tr('{n} chaînes', { n: chans.length }) + (chans.length >= 3000 ? tr(' (affinez la recherche)') : '');
  }
  function editLogo(c) {
    var ctx = { kind: 'live', id: c.id, data: { logo: c.logo, name: c.name } };
    dialog(tr('Logo de {n}', { n: c.name }), function (box) {
      box.append(mk('p', 'help', tr('Collez une adresse web, ou choisissez un fichier sur votre PC. L’image est copiée sur le serveur ; « Rétablir » revient au logo du fournisseur. Le fond noir est retiré automatiquement ; si le résultat n’est pas bon, envoyez une version PNG transparente.')));
      artBox(box, tr('Logo'), 'logo', ctx);
      return null;
    }, null, tr('Fermer'));
  }
  function send(c, name, num, state) {
    api('POST', '/api/channels/edit', { id: c.id, name: name, num: num }).then(function (r) {
      state.textContent = tr('✓ Enregistré');
      if (r.same_number) say('csummary', tr('Attention : ce numéro est aussi celui de « {n} ».', { n: r.same_number }), true);
      setTimeout(loadChans, 600);
    }).catch(function (e) { state.textContent = ''; fail('csummary')(e); });
  }
  /* chaînes ajoutées à la main : un lien, ou une liste M3U (adresse ou texte collé) */
  function editManualUrl(c) {
    api('GET', '/api/manual').then(function (list) {
      var m = list.filter(function (x) { return x.id === c.id; })[0];
      askText(tr('Lien de « {n} »', { n: c.name }), tr('Adresse du flux'), m ? m.url : '', function (v) {
        return api('POST', '/api/manual/edit', { id: c.id, url: v }).then(function () { say('csummary', tr('Lien enregistré.')); });
      }, tr('Enregistrer'));
    }).catch(fail('csummary'));
  }
  $('man-add').onclick = function () {
    api('GET', '/api/bouquets?kind=live').then(function (d) {
      var mode = 'one';
      dialog(tr('Ajouter une chaîne'), function (box) {
        var tabs = mk('div', 'tabs'); tabs.style.margin = '0 0 6px';
        var t1 = mk('button', '', tr('Un lien')), t2 = mk('button', '', tr('Une liste M3U'));
        tabs.append(t1, t2); box.append(tabs);
        var one = mk('div'), many = mk('div');
        function field(parent, label, type, ph) {
          parent.append(mk('label', 'lbl', label));
          var i = mk(type === 'area' ? 'textarea' : 'input', 'edit w100');
          if (type !== 'area') i.type = type; if (ph) i.placeholder = ph;
          parent.append(i); return i;
        }
        var f = {
          name: field(one, tr('Nom'), 'text', tr('Ma chaîne')),
          url: field(one, tr('Adresse du flux'), 'url', 'https://…/index.m3u8'),
          logo: field(one, tr('Logo (adresse d’une image, facultatif)'), 'url', 'https://…/logo.png'),
          num: field(one, tr('Numéro (facultatif)'), 'number', ''),
          list: field(many, tr('Adresse de la liste M3U'), 'url', 'https://…/liste.m3u'),
          text: field(many, tr('… ou collez son contenu ici'), 'area', '#EXTM3U\n#EXTINF:-1 tvg-logo="…",Nom\nhttps://…')
        };
        f.text.style.minHeight = '160px';
        many.append(mk('p', 'help', tr('Chaque entrée #EXTINF devient une chaîne, avec son nom et son logo. Les liens déjà présents sont ignorés.')));
        box.append(one, many);
        box.append(mk('label', 'lbl', tr('Ajouter aussi au bouquet')));
        var sel = mk('select', 'w100'); sel.append(mk('option', '', tr('Aucun (seulement « Mes liens »)')));
        sel.options[0].value = '';
        (d.bouquets || []).forEach(function (b) { var o = mk('option', '', b.name); o.value = b.bouquet; sel.append(o); });
        box.append(sel);
        function show(m) {
          mode = m; one.hidden = m !== 'one'; many.hidden = m !== 'many';
          t1.setAttribute('aria-selected', m === 'one'); t2.setAttribute('aria-selected', m === 'many');
        }
        t1.onclick = function () { show('one'); }; t2.onclick = function () { show('many'); };
        show('one');
        f.sel = sel; return f;
      }, function (f) {
        var bq = f.sel.value ? Number(f.sel.value) : 0;
        var req = mode === 'one'
          ? api('POST', '/api/manual/add', { name: f.name.value.trim(), url: f.url.value.trim(), logo: f.logo.value.trim(),
                                            num: f.num.value.trim(), bouquet: bq })
          : api('POST', '/api/manual/import', { url: f.list.value.trim(), text: f.text.value, bouquet: bq });
        return req.then(function (r) {
          say('csummary', r.added ? tr('{n} chaîne(s) ajoutée(s) dans « Mes liens ».', { n: r.added })
                                  : tr('Rien de nouveau : ces liens sont déjà là.'));
          $('ccat').value = 'manual';
          return fillCatSelect('ccat').then(function () { $('ccat').value = 'manual'; return loadChans(); });
        });
      }, tr('Ajouter'));
    }).catch(fail('csummary'));
  };
  $('num-reset').onclick = function () {
    confirmBox(tr('Numéros d’origine'), tr('Tous les numéros que vous avez choisis seront oubliés. Les noms sont conservés.'), function () {
      return api('POST', '/api/numbers/reset', {}).then(loadChans);
    }, tr('Rétablir'));
  };

  /* ================= MÉDIATHÈQUE ================= */
  var mKind = 'movie', mTimer = null, mItems = [], mRoots = [];
  var mConv = { enabled: false }, cJobs = {}, cTimer = null;
  /* le dossier choisi à gauche : il filtre « Contenu » et « Choisir pour la Bibliothèque » */
  var mRoot = (function () { try { return Number(localStorage.getItem('luciole.web.mroot')) || 0; } catch (e) { return 0; } })();
  function setRoot(id) {
    mRoot = Number(id) || 0;
    try { localStorage.setItem('luciole.web.mroot', mRoot); } catch (e) {}
    renderRoots();
    $('proot').value = mRoot || '';
    pSel = {}; pLast = null;
    // un dossier de séries montre les séries, un dossier de films les films
    var r = mRoots.filter(function (x) { return x.id === mRoot; })[0];
    var want = r && r.kind === 'series' ? 'series' : r && r.kind === 'films' ? 'movie' : null;
    if (want) {
      pKind = want;
      document.querySelectorAll('[data-pk]').forEach(function (x) { x.setAttribute('aria-selected', x.dataset.pk === want); });
      if (mKind !== 'probleme') {
        mKind = want === 'series' ? 'episode' : 'movie';
        document.querySelectorAll('[data-mk]').forEach(function (x) { x.setAttribute('aria-selected', x.dataset.mk === mKind); });
      }
    }
    loadMediaItems(); loadPick();
  }
  function renderRoots() {
    var ul = $('mroots'); ul.textContent = '';
    if (!mRoots.length) { ul.append(mk('li', 'empty', tr('Aucun dossier déclaré.'))); }
    else {
      var total = mRoots.reduce(function (a, r) { return a + (r.count || 0); }, 0);
      var all = mk('li', 'root-pick' + (!mRoot ? ' sel' : ''));
      var w0 = mk('div'); w0.style.cssText = 'flex:1;min-width:0;display:flex;flex-direction:column;gap:3px';
      w0.append(mk('span', 'title', tr('Tous les dossiers')), mk('span', 'orig', tr('{n} fichiers', { n: total })));
      all.append(w0); all.onclick = function () { setRoot(0); };
      ul.append(all);
    }
    mRoots.forEach(function (r) {
      var li = mk('li', 'root-pick' + (r.id === mRoot ? ' sel' : ''));
      li.title = tr('Ne montrer que ce dossier');
      var wrap = mk('div'); wrap.style.cssText = 'flex:1;min-width:0;display:flex;flex-direction:column;gap:3px';
      wrap.append(mk('span', 'title', r.name || r.path),
                  mk('span', 'orig', r.path + ' · ' + tr({ films: 'films', series: 'séries', auto: 'détection auto' }[r.kind] || r.kind) +
                     (r.count ? ' · ' + tr('{n} fichiers', { n: r.count }) : '') + (r.status ? ' · ' + r.status : '')));
      if (r.writable === false) wrap.append(mk('span', 'orig warn', tr('lecture seule pour Luciole : le son ne peut pas y être converti')));
      var del = mk('button', 'link danger', tr('Retirer'));
      del.onclick = function (e) {
        e.stopPropagation();
        confirmBox(tr('Retirer ce dossier'), tr('Ses films et épisodes quittent le catalogue. Les fichiers ne sont pas touchés.'), function () {
          api('POST', '/api/medias/remove', { id: r.id }).then(function () { if (mRoot === r.id) mRoot = 0; return loadMedias(); })
            .then(loadMediaItems).then(loadPick).catch(fail('msummary'));
        });
      };
      li.onclick = function () { setRoot(r.id === mRoot ? 0 : r.id); };
      li.append(wrap, del);
      ul.append(li);
    });
    var cur = mRoots.filter(function (r) { return r.id === mRoot; })[0];
    $('mhead').textContent = cur ? tr('Contenu de « {n} »', { n: cur.name || cur.path }) : tr('Contenu');
    renderConv();
  }

  function loadMedias() {
    return api('GET', '/api/medias').then(function (d) {
      mRoots = d.roots; mConv = d.convert || { enabled: false };
      if (mRoot && !d.roots.some(function (r) { return r.id === mRoot; })) mRoot = 0;
      fillPickRoots(d.roots);
      $('proot').value = mRoot || '';
      renderRoots();
      loadConv();
      var bits = [];
      bits.push(tr(d.tmdb ? 'Fiches TMDB activées' : 'Aucune clé TMDB : pas de jaquettes ni de résumés'));
      bits.push(tr(d.ffprobe ? 'Analyse des pistes disponible' : 'ffprobe absent : compatibilité non vérifiée'));
      $('msummary').textContent = bits.join(' · ');
      var st = $('mstate');
      if (d.running) {
        st.textContent = tr('Analyse en cours…');
        clearTimeout(mTimer); mTimer = setTimeout(function () { loadMedias(); loadMediaItems(); loadPick(); }, 3000);
      } else if (d.last) {
        st.textContent = tr('Dernière analyse : {n} fichiers vus, {f} films et {s} séries mis à jour', { n: d.last.seen, f: d.last.films, s: d.last.series }) +
          (d.last.films_sans_fiche || d.last.series_sans_fiche
            ? ' · ' + tr('{n} sans fiche', { n: d.last.films_sans_fiche + d.last.series_sans_fiche }) : '');
      } else {
        st.textContent = '';
      }
    }).catch(fail('msummary'));
  }

  function loadMediaItems() {
    return api('GET', '/api/medias/items?kind=' + mKind + (mRoot ? '&root=' + mRoot : '') + '&q=' + encodeURIComponent($('mq').value.trim()))
      .then(function (d) { mItems = d.items; renderMediaItems(); }).catch(fail('mcount'));
  }

  function renderMediaItems() {
    var ul = $('mlist'); ul.textContent = '';
    if (!mItems.length) ul.append(mk('li', 'empty', tr('Rien à afficher.')));
    mItems.forEach(function (it) {
      var li = mk('li');
      var wrap = mk('div'); wrap.style.cssText = 'flex:1;min-width:0;display:flex;flex-direction:column;gap:3px';
      var title = it.title + (it.year ? ' (' + it.year + ')' : '') +
        (it.kind === 'episode' ? ' · S' + (it.season || 0) + 'E' + (it.episode || 0) : '');
      var tech = [];
      if (it.height) tech.push(it.height + 'p');
      if (it.video) tech.push(it.video);
      if (it.audio) tech.push(it.audio);
      if (it.size) tech.push(Math.round(it.size / 1048576) + ' Mo');
      wrap.append(mk('span', 'title', it.published || title));
      if (it.published && it.published !== title) wrap.append(mk('span', 'orig', tr('fichier : {n}', { n: title })));
      wrap.append(mk('span', 'orig', it.path));
      if (tech.length) wrap.append(mk('span', 'orig', tech.join(' · ')));
      if (it.kind === 'movie' && it.versions > 1) {
        wrap.append(mk('span', 'orig ver', tr('Version {v} · une des {n} versions de ce film', { v: it.version_label, n: it.versions }) +
          (it.pref ? ' · ' + tr('démarre en priorité') : it.has_pref ? '' : ' · ' + tr('choix automatique'))));
      }
      li.append(wrap);
      if (!it.playable) li.append(mk('span', 'tag danger', tr('illisible')));
      else if (!it.matched) li.append(mk('span', 'tag', tr('sans fiche')));
      var job = cJobs[it.id];
      if (job && (job.state === 'attente' || job.state === 'en cours')) {
        li.append(mk('span', 'tag run', job.state === 'en cours' ? tr('conversion {p} %', { p: job.pct }) : tr('en attente')));
      } else if (it.fixable && mConv.enabled) {
        var cv = mk('button', 'link', tr('Convertir le son'));
        cv.onclick = function () { convertFiles({ ids: [it.id] }); };
        li.append(cv);
      }
      if (it.kind === 'movie' && it.versions > 1) {
        var vb = mk('button', 'link', tr(it.pref ? 'Remettre en automatique' : 'Démarrer celle-ci'));
        vb.onclick = function () {
          api('POST', '/api/movie/version', { id: it.vod, file: it.pref ? 0 : it.id }).then(loadMediaItems).catch(fail('mcount'));
        };
        li.append(vb);
      }
      if (it.kind === 'movie' && it.versions > 1) {
        var nb = mk('button', 'link', tr('Nommer la version'));
        nb.onclick = function () {
          askText(tr('Nom de cette version'), it.edition ? tr('Lu dans le nom du fichier : « {e} ». Laissez vide pour le garder.', { e: it.edition })
                                                        : tr('Par exemple « Version longue » ou « Copie 35 mm ». Laissez vide pour n’en mettre aucun.'),
            it.vlabel, function (v) {
              return api('POST', '/api/movie/version/label', { file: it.id, label: v }).then(loadMediaItems);
            }, tr('Enregistrer'));
        };
        li.append(nb);
      }
      var fix = mk('button', 'link', tr('Corriger la fiche'));
      fix.onclick = function () { pickMatch(it); };
      li.append(fix);
      if (it.note) ul.append(li), ul.append(mk('li', 'empty', it.note));
      else ul.append(li);
    });
    var nfix = mItems.filter(function (it) { return it.fixable; }).length, hlp = $('mfixhelp');
    hlp.hidden = mKind !== 'probleme';
    hlp.textContent = mKind !== 'probleme' ? '' :
      (nfix && !mConv.enabled ? tr('Le son de {n} fichiers peut être converti par Luciole si vous l’autorisez à écrire dans vos dossiers (voir la documentation du serveur, « Conversion du son »). ', { n: nfix }) : '') +
      tr('Luciole ne convertit que le son. Une vidéo que le téléviseur ne lit pas se réencode en dehors de Luciole, par exemple avec HandBrake.');
    $('mcount').textContent = tr('{n} éléments', { n: mItems.length }) + (mItems.length >= 400 ? tr(' (affinez la recherche)') : '');
  }

  /* recherche TMDB pour rattacher le bon film ou la bonne série */
  function pickMatch(it) {
    var kind = it.kind === 'episode' ? 'tv' : 'movie';
    askText(tr('Corriger la fiche'), tr('Titre à chercher sur TMDB'), it.title || '', function (term) {
      if (!term) return;
      return api('GET', '/api/medias/search?kind=' + kind + '&q=' + encodeURIComponent(term))
        .then(function (d) {
          if (!d.results.length) throw new Error(tr('aucun résultat sur TMDB'));
          var chosen = null;
          setTimeout(function () {
            dialog(tr('Choisir la fiche'), function (box) {
              box.append(mk('p', 'help', tr('Cliquez sur le bon titre.')));
              d.results.forEach(function (r) {
                var b = mk('button', 'btn wide', (r.title || '') + (r.year ? ' (' + r.year + ')' : ''));
                b.onclick = function () {
                  if (chosen) return;
                  chosen = r.id;
                  // on montre que le choix est pris en compte pendant que la fiche s'enregistre
                  [].forEach.call(box.querySelectorAll('button'), function (x) { x.disabled = true; });
                  b.textContent = tr('Enregistrement de « {t} »…', { t: (r.title || '') + (r.year ? ' (' + r.year + ')' : '') });
                  b.classList.add('main');
                  $('dlg-ok').click();
                };
                if (r.plot) b.title = r.plot;
                box.append(b);
              });
              return null;
            }, function () {
              if (!chosen) return;
              var body = kind === 'tv' ? { kind: 'tv', show: it.show || 0, tmdb: chosen }
                                       : { kind: 'movie', id: it.id, tmdb: chosen };
              return api('POST', '/api/medias/match', body).then(loadMediaItems);
            }, tr('Choisir'));
            // un clic sur un titre le choisit : le bouton vert ne servait à rien (il s'appelait « Annuler » et fermait)
            $('dlg-ok').style.display = 'none';
          }, 60);
        });
    });
  }

  /* ---------- conversion du son ---------- */
  function loadConv() {
    if (!mConv.enabled) { cJobs = {}; renderConv(); return Promise.resolve(); }
    return api('GET', '/api/medias/convert').then(function (d) {
      var was = Object.keys(cJobs).filter(function (k) { return cJobs[k].state === 'en cours' || cJobs[k].state === 'attente'; }).length;
      cJobs = {}; mConv.jobs = d.jobs; mConv.keep = d.keep; mConv.running = d.running;
      d.jobs.forEach(function (j) { cJobs[j.id] = j; });
      renderConv();
      var now = d.jobs.filter(function (j) { return j.state === 'en cours' || j.state === 'attente'; }).length;
      clearTimeout(cTimer);
      if (now) {
        cTimer = setTimeout(loadConv, 2000);
        if (mKind === 'probleme' || now !== was) renderMediaItems();
      } else if (was) {                         // la file vient de se vider : les listes changent
        loadMedias(); loadMediaItems();
      }
    }).catch(function () {});
  }
  function convertFiles(body) {
    return api('POST', '/api/medias/convert', body).then(function (d) {
      if (!d.added) $('mstate').textContent = tr('Rien à convertir ici.');
      return loadConv().then(renderMediaItems);
    }).catch(fail('mstate'));
  }
  function renderConv() {
    var box = $('mconv'); box.textContent = '';
    box.hidden = !mConv.enabled;
    if (!mConv.enabled) return;
    box.append(mk('h3', '', tr('Conversion du son')));
    box.append(mk('p', 'help', tr('Le son que le téléviseur ne lit pas (DTS, TrueHD…) est converti en AC3 5.1. L’image et les sous-titres sont recopiés tels quels. La vidéo, elle, se réencode en dehors de Luciole.')));
    if (!mConv.ffmpeg) { box.append(mk('p', 'help warn', tr('ffmpeg n’est pas installé sur le serveur : relancez le script d’installation.'))); return; }
    var lab = mk('label', 'chk'), cb = mk('input'); cb.type = 'checkbox'; cb.checked = !!mConv.keep;
    lab.append(cb, mk('span', '', tr('Garder l’original, dans le dossier caché .luciole-originaux du dossier (sinon il est supprimé après vérification)')));
    cb.onchange = function () { api('POST', '/api/medias/convert/keep', { keep: cb.checked }).then(function (d) { mConv.keep = d.keep; }).catch(fail('mstate')); };
    box.append(lab);
    var cur = mRoots.filter(function (r) { return r.id === mRoot; })[0];
    var n = cur ? cur.fixable : mRoots.reduce(function (a, r) { return a + (r.fixable || 0); }, 0);
    var row = mk('div', 'tools');
    var go = mk('button', 'btn main', n ? tr(cur ? 'Convertir le son de ce dossier ({n})' : 'Convertir tout le son illisible ({n})', { n: n }) : tr('Aucun son à convertir'));
    go.disabled = !n || (cur && cur.writable === false);
    go.onclick = function () {
      confirmBox(tr('Convertir le son'), tr('{n} fichiers seront réécrits, l’un après l’autre. Comptez quelques minutes par film ; vous pouvez fermer la page.', { n: n }) +
        (mConv.keep ? ' ' + tr('Les originaux seront gardés dans .luciole-originaux.') : ' ' + tr('Les originaux seront supprimés après vérification.')), function () {
        return convertFiles({ root: mRoot || 0 });
      }, tr('Convertir'));
    };
    row.append(go);
    var jobs = (mConv.jobs || []).slice().reverse();
    var busy = jobs.some(function (j) { return j.state === 'attente' || j.state === 'en cours'; });
    if (busy) { var st = mk('button', 'btn danger', tr('Arrêter')); st.onclick = function () { api('POST', '/api/medias/convert/cancel', {}).then(loadConv); }; row.append(st); }
    else if (jobs.length) { var cl = mk('button', 'btn', tr('Effacer la liste')); cl.onclick = function () { api('POST', '/api/medias/convert/forget', {}).then(loadConv); }; row.append(cl); }
    box.append(row);
    if (!jobs.length) return;
    var ul = mk('ul', 'jobs');
    jobs.slice(0, 12).forEach(function (j) {
      var li = mk('li'), nm = mk('div', 'nm');
      var cls = { 'fait': 'ok', 'erreur': 'bad', 'en cours': 'run' }[j.state] || '';
      nm.append(mk('b', '', j.title), mk('span', 'st ' + cls, j.state === 'en cours' ? j.pct + ' %' : tr(j.state)));
      li.append(nm);
      if (j.state === 'en cours') { var b = mk('div', 'bar'), i = mk('i'); i.style.width = j.pct + '%'; b.append(i); li.append(b); }
      if (j.msg) li.append(mk('div', 'why', tr(j.msg)));
      ul.append(li);
    });
    box.append(ul);
    if (jobs.length > 12) box.append(mk('p', 'help', tr('… et {n} autres', { n: jobs.length - 12 })));
  }

  /* ---------- choisir pour la Bibliothèque, depuis les dossiers ---------- */
  var pKind = 'movie', pItems = [], pCats = [], pSel = {}, pLast = null, pBusy = false;

  function loadPick() {
    var root = $('proot').value;
    return api('GET', '/api/medias/titles?kind=' + pKind + (root ? '&root=' + root : '')).then(function (d) {
      pItems = d.items; pCats = d.cats;
      var keep = {}; pItems.forEach(function (it) { if (pSel[it.id]) keep[it.id] = true; }); pSel = keep;
      fillPickCats(); renderPick();
    }).catch(fail('psum'));
  }
  function fillPickRoots(roots) {
    var sel = $('proot'), v = sel.value;
    sel.textContent = '';
    var o0 = mk('option', '', tr('Tous les dossiers')); o0.value = ''; sel.append(o0);
    roots.forEach(function (r) { var o = mk('option', '', r.name || r.path); o.value = r.id; sel.append(o); });
    sel.value = v;
    if (sel.value !== v) sel.value = '';
  }
  function fillPickCats() {
    var t = $('ptarget'), tv = t.value, f = $('pcatf'), fv = f.value;
    t.textContent = ''; f.textContent = '';
    var a = mk('option', '', tr('Ranger selon le genre')); a.value = ''; t.append(a);
    var f0 = mk('option', '', tr('Toutes les catégories')); f0.value = ''; f.append(f0);
    pCats.forEach(function (c) {
      var o = mk('option', '', tr('Ranger dans « {n} »', { n: c.name })); o.value = c.id; t.append(o);
      var g = mk('option', '', c.name + (c.count ? ' (' + c.count + ')' : '')); g.value = c.id; f.append(g);
    });
    var n = mk('option', '', tr('Ranger dans une nouvelle catégorie…')); n.value = 'new'; t.append(n);
    t.value = tv; if (t.value !== tv) t.value = '';
    f.value = fv; if (f.value !== fv) f.value = '';
  }
  function pickShown() {
    var term = norm($('pq').value.trim()), st = $('pstate').value, cf = Number($('pcatf').value) || 0;
    return pItems.filter(function (it) {
      if (st === 'in' && !it.lib_cat) return false;
      if (st === 'out' && it.lib_cat) return false;
      if (cf && it.lib_cat !== cf) return false;
      return !term || norm(it.name).indexOf(term) > -1;
    });
  }
  function pickCount() {
    var n = Object.keys(pSel).length;
    $('psel').textContent = n ? tr(n > 1 ? '{n} titres cochés' : '{n} titre coché', { n: n }) : tr('Cochez des titres (Maj + clic : plusieurs d’affilée)');
    $('pbar').classList.toggle('has-sel', n > 0);
    $('padd').disabled = $('prm').disabled = !n || pBusy;
  }
  function renderPick() {
    var ul = $('pgrid'), shown = pickShown(); ul.textContent = '';
    if (!shown.length) {
      ul.append(mk('li', 'empty', tr(pItems.length ? 'Rien ne correspond.'
        : $('proot').value ? (pKind === 'series' ? 'Aucune série dans ce dossier.' : 'Aucun film dans ce dossier.')
        : pKind === 'series' ? 'Aucune série dans vos dossiers. Ajoutez un dossier puis lancez « Analyser ».'
                             : 'Aucun film dans vos dossiers. Ajoutez un dossier puis lancez « Analyser ».')));
    }
    shown.forEach(function (it, i) {
      var li = mk('li', 'pick' + (pSel[it.id] ? ' sel' : '')); li.dataset.i = i;
      var art = mk('div', 'art' + (it.poster ? '' : ' none'), it.poster ? '' : tr('Pas d’affiche'));
      if (it.poster) { var im = mk('img'); im.alt = ''; im.loading = 'lazy'; im.src = img(it.poster); im.onerror = function () { im.remove(); art.classList.add('none'); art.textContent = tr('Pas d’affiche'); }; art.append(im); }
      var box = mk('span', 'box', pSel[it.id] ? '✓' : '');
      // le nom publié porte déjà son année « (2014) » : celle du fichier, parfois fausse, ne s'ajoute pas
      var yr = it.year && !/\(\d{4}\)/.test(String(it.name)) ? it.year : '';
      var sub = [yr, it.genre].filter(Boolean).join(' · ');
      if (pKind === 'series' && it.files) sub = tr('{n} épisodes', { n: it.files }) + (sub ? ' · ' + sub : '');
      if (pKind === 'movie' && it.files > 1) sub = tr('{n} versions', { n: it.files }) + (sub ? ' · ' + sub : '');
      li.append(box, art, mk('div', 't', it.name), mk('div', 's', sub || '\u00a0'),
                mk('span', 'lib' + (it.lib_cat ? '' : ' none'), it.lib_cat ? it.lib_name : tr('Pas dans la Bibliothèque')));
      li.title = it.name;
      li.onclick = function (e) {
        var on = !pSel[it.id];
        if (e.shiftKey && pLast !== null) {                  // une série d'affilée
          var a = Math.min(pLast, i), b = Math.max(pLast, i);
          for (var k = a; k <= b; k++) { if (on) pSel[shown[k].id] = true; else delete pSel[shown[k].id]; }
          renderPick();
        } else {
          if (on) pSel[it.id] = true; else delete pSel[it.id];
          li.classList.toggle('sel', on); box.textContent = on ? '✓' : '';
          pickCount();
        }
        pLast = i;
      };
      ul.append(li);
    });
    var inLib = pItems.filter(function (it) { return it.lib_cat; }).length;
    $('psum').textContent = tr('{n} affichés', { n: shown.length }) + ' · ' +
      tr(pKind === 'series' ? '{a} séries sur {b} déjà dans la Bibliothèque' : '{a} films sur {b} déjà dans la Bibliothèque', { a: inLib, b: pItems.length });
    pickCount();
  }
  /* par paquets, pour suivre l'avancement quand il y en a beaucoup */
  function pickRun(path, body, ids, label) {
    pBusy = true; pickCount();
    var done = 0, created = [];
    function next() {
      if (!ids.length) return Promise.resolve();
      var part = ids.splice(0, 20);
      return api('POST', path, Object.assign({ ids: part }, body)).then(function (d) {
        done += part.length; (d.created || []).forEach(function (n) { created.push(n); });
        $('psum').textContent = tr(label, { n: done });
        return next();
      });
    }
    return next().then(function () {
      pSel = {}; pBusy = false;
      return loadPick().then(function () {
        if (created.length) $('psum').textContent += ' · ' + tr('nouvelles catégories : {n}', { n: created.join(', ') });
      });
    }).catch(function (e) { pBusy = false; pickCount(); fail('psum')(e); });
  }
  $('padd').onclick = function () {
    var ids = Object.keys(pSel).map(Number), target = $('ptarget').value;
    if (!ids.length) return;
    var go = function (cat) { return pickRun('/api/library/add_many', { kind: pKind, cat: cat || 0, lang: LANG }, ids, 'Ajout… {n} titres'); };
    if (target === 'new') {
      askText(tr('Nouvelle catégorie'), tr('Nom'), '', function (v) {
        if (!v) return;
        return api('POST', '/api/library/cats', { name: v }).then(function (d) { go(d.id); });
      });
    } else go(Number(target));
  };
  $('prm').onclick = function () {
    var ids = Object.keys(pSel).map(Number).filter(function (id) { return pItems.some(function (it) { return it.id === id && it.lib_cat; }); });
    if (!ids.length) { $('psum').textContent = tr('Aucun des titres cochés n’est dans la Bibliothèque.'); return; }
    confirmBox(tr('Retirer de la Bibliothèque'), tr('{n} titres quittent la Bibliothèque. Les fichiers ne sont pas touchés.', { n: ids.length }), function () {
      pickRun('/api/library/remove_many', { kind: pKind }, ids, 'Retrait… {n} titres');
    }, tr('Retirer'));
  };
  $('pall').onclick = function () { pickShown().forEach(function (it) { pSel[it.id] = true; }); renderPick(); };
  $('pnone').onclick = function () { pSel = {}; renderPick(); };
  document.querySelectorAll('[data-pk]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-pk]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      pKind = b.dataset.pk; pSel = {}; pLast = null; $('pcatf').value = '';
      loadPick();
    };
  });
  $('proot').onchange = function () { setRoot($('proot').value); };
  $('pstate').onchange = $('pcatf').onchange = function () { pLast = null; renderPick(); };
  var pqt; $('pq').oninput = function () { clearTimeout(pqt); pqt = setTimeout(function () { pLast = null; renderPick(); }, 150); };

  document.querySelectorAll('[data-mk]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-mk]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      mKind = b.dataset.mk;
      loadMediaItems();
    };
  });
  var mqt; $('mq').oninput = function () { clearTimeout(mqt); mqt = setTimeout(loadMediaItems, 300); };
  $('madd').onclick = function () {
    var path = $('mpath').value.trim();
    if (!path) return;
    api('POST', '/api/medias/add', { path: path, kind: $('mkind').value })
      .then(function () { $('mpath').value = ''; return loadMedias(); }).catch(fail('msummary'));
  };
  $('mscan').onclick = function () {
    api('POST', '/api/medias/scan', {}).then(function () { $('mstate').textContent = tr('Analyse en cours…'); loadMedias(); })
      .catch(fail('msummary'));
  };
  $('mforce').onclick = function () {
    confirmBox(tr('Tout réanalyser'), tr('Les fiches sont redemandées à TMDB pour l’ensemble de la médiathèque. Vos corrections manuelles sont conservées.'), function () {
      api('POST', '/api/medias/scan', { force: true }).then(function () { $('mstate').textContent = tr('Analyse en cours…'); loadMedias(); })
        .catch(fail('msummary'));
    });
  };

  /* ================= FILMS ET SÉRIES ================= */
  var iKind = 'vod', items = [];
  function loadItems() {
    return api('GET', '/api/items?kind=' + iKind + '&cat=' + encodeURIComponent($('icat').value) +
                      '&q=' + encodeURIComponent($('iq').value.trim()))
      .then(function (d) { items = d.items; renderItems(); }).catch(fail('isummary'));
  }
  function renderItems() {
    var ul = $('ilist'); ul.textContent = '';
    if (!items.length) ul.append(mk('li', 'empty', tr(iKind === 'vod' ? 'Aucun film.' : 'Aucune série.')));
    items.forEach(function (it) {
      var li = mk('li');
      li.append(posterNode(it));
      var wrap = mk('div'); wrap.style.cssText = 'flex:1;min-width:0;display:flex;flex-direction:column;gap:3px';
      var name = mk('input', 'edit title'); name.value = it.name;
      name.setAttribute('aria-label', tr('Titre'));
      wrap.append(name, mk('span', 'orig', tr('Fournisseur : {n}', { n: it.orig_name }) + (it.cat_name ? ' · ' + it.cat_name : '')));
      var state = mk('span', 'ok', '');
      li.append(wrap);
      if (it.manual) li.append(mk('span', 'tag', tr('à la main')));
      if (it.edited) li.append(mk('span', 'tag', tr('fiche corrigée')));
      li.append(state);
      var ed = mk('button', 'btn small', tr('Modifier'));
      ed.onclick = function () { editItem(it); };
      li.append(ed);
      if (it.manual) {
        var r = mk('button', 'link', tr('Rétablir'));
        r.onclick = function () { sendItem(it, null, state); };
        li.append(r);
      }
      name.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') name.blur();
        if (e.key === 'Escape') { name.value = it.name; name.blur(); }
      });
      name.addEventListener('change', function () {
        var t = name.value.trim();
        if (t === it.name) return;
        sendItem(it, t || null, state);
      });
      ul.append(li);
    });
    $('isummary').textContent = tr(iKind === 'vod' ? '{n} films' : '{n} séries', { n: items.length }) +
      (items.length >= 400 ? tr(' (affinez la recherche)') : '');
  }
  /* ---------- éditeur de fiche ---------- */
  function artBox(box, label, slot, ctx) {
    var wrap = mk('div', 'artslot');
    wrap.append(mk('span', 'lbl', label));
    var node = mk('img', slot === 'backdrop' ? 'art wide' : slot === 'logo' ? 'art logo' : 'art');
    node.alt = ''; node.loading = 'lazy';
    bust(node, ctx.data[slot]);
    var acts = mk('div', 'tools');
    var web = mk('button', 'btn small', tr('Adresse web'));
    web.onclick = function () { askArtUrl(ctx, slot, node); };
    var pc = mk('button', 'btn small', tr('Depuis le PC'));
    var file = mk('input'); file.type = 'file'; file.accept = 'image/*'; file.style.display = 'none';
    pc.onclick = function () { file.click(); };
    file.onchange = function () { if (file.files[0]) sendArtFile(ctx, slot, file.files[0], node); file.value = ''; };
    acts.append(web, pc, file);
    if (ctx.kind !== 'live') {
      var tm = mk('button', 'btn small', 'TMDB');
      tm.onclick = function () { pickTmdb(ctx, slot, node); };
      acts.append(tm);
    }
    var off = mk('button', 'link', tr('Rétablir'));
    off.onclick = function () {
      api('POST', '/api/art/reset', { kind: ctx.kind, id: ctx.id, slot: slot })
        .then(function (d) { refreshArt(ctx, slot, node, d); }).catch(function (e) { alert(e.message); });
    };
    acts.append(off);
    wrap.append(node, acts);
    box.append(wrap);
    return node;
  }
  function bust(node, src) {
    if (!src) { node.removeAttribute('src'); node.style.visibility = 'hidden'; return; }
    node.style.visibility = '';
    node.src = img(src) + '&r=' + Date.now();   // l'image a changé : on court-circuite le cache
  }
  function refreshArt(ctx, slot, node, d) {
    ctx.data[slot] = d.img;
    bust(node, d.img);
    // la liste derrière la fenêtre montre la même image : on la remet à jour aussi
    setTimeout(ctx.kind === 'live' ? loadChans : loadItems, 400);
  }
  function sendArtFile(ctx, slot, file, node) {
    var o = { method: 'POST', headers: { 'Content-Type': file.type || 'application/octet-stream', 'X-Luciole-Admin': '1' }, body: file };
    if (token) o.headers['X-Luciole-Token'] = token;
    fetch('/api/art/upload?kind=' + ctx.kind + '&id=' + ctx.id + '&slot=' + slot, o)
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error); return d; }); })
      .then(function (d) { refreshArt(ctx, slot, node, d); })
      .catch(function (e) { alert(tr('Image refusée : {m}', { m: e.message })); });
  }
  function askArtUrl(ctx, slot, node) {
    askText(tr('Adresse de l’image'), tr('Collez l’adresse web de l’image (elle sera copiée sur le serveur).'), '',
      function (url) {
        if (!url) return;
        return api('POST', '/api/art/fetch', { kind: ctx.kind, id: ctx.id, slot: slot, url: url })
          .then(function (d) { refreshArt(ctx, slot, node, d); });
      }, tr('Utiliser cette image'), 'dlg2');
  }
  function pickTmdb(ctx, slot, node) {
    var wide = slot === 'backdrop';
    dialog(tr('Chercher sur TMDB'), function (box) {
      box.parentNode.classList.add('wide');
      var q = mk('input', 'edit w100'); q.type = 'search'; q.value = ctx.data.name || '';
      var res = mk('div', wide ? 'tmdb wide' : 'tmdb'); var state = mk('p', 'help', '');
      if (slot === 'logo') res.classList.add('logos');
      var back = mk('button', 'btn small', tr('← Autres titres')); back.style.display = 'none';
      function use(url) {
        api('POST', '/api/art/fetch', { kind: ctx.kind, id: ctx.id, slot: slot, url: url })
          .then(function (d) { $('dlg2-cancel').click(); refreshArt(ctx, slot, node, d); })
          .catch(function (e) { alert(e.message); });
      }
      /* un titre choisi : toutes ses images, pour prendre un autre fond ou une autre jaquette */
      function images(r) {
        state.textContent = tr('Recherche…'); res.textContent = ''; back.style.display = '';
        api('GET', '/api/art/images?kind=' + ctx.kind + '&tmdb=' + r.id + '&slot=' + slot)
          .then(function (d) {
            var t = r.title + (r.year ? ' (' + r.year + ')' : '');
            state.textContent = d.images.length
              ? tr('{t} : {n} image(s). Cliquez sur celle à utiliser.', { t: t, n: d.images.length })
              : tr('Rien trouvé sous ce titre.');
            d.images.forEach(function (im) {
              var c = mk('button', 'tcard');
              var i = mk('img'); i.alt = ''; i.loading = 'lazy'; i.src = img(im.img);
              var info = (im.w && im.h ? im.w + ' × ' + im.h : '') + (im.lang ? ' · ' + im.lang.toUpperCase() : '');
              c.append(i, mk('span', '', info || ' '));
              c.onclick = function () { use(im.url); };
              res.append(c);
            });
          }).catch(function (e) { state.textContent = tr('Erreur : {m}', { m: e.message }); });
      }
      function run() {
        state.textContent = tr('Recherche…'); res.textContent = ''; back.style.display = 'none';
        api('GET', '/api/art/search?kind=' + ctx.kind + '&q=' + encodeURIComponent(q.value.trim()))
          .then(function (d) {
            var found = d.results.filter(function (r) { return slot === 'backdrop' ? r.backdrop_url : slot === 'logo' ? true : r.poster_url; });
            if (found.length === 1) return images(found[0]);   // un seul titre : on montre tout de suite ses images
            state.textContent = found.length ? tr('Choisissez le titre pour voir toutes ses images.') : tr('Rien trouvé sous ce titre.');
            found.forEach(function (r) {
              var c = mk('button', 'tcard');
              var i = mk('img'); i.alt = ''; i.loading = 'lazy';
              i.src = img(slot === 'backdrop' ? r.backdrop : r.poster);
              c.append(i, mk('span', '', r.title + (r.year ? ' (' + r.year + ')' : '')));
              c.onclick = function () { images(r); };
              res.append(c);
            });
          }).catch(function (e) { state.textContent = tr('Erreur : {m}', { m: e.message }); });
      }
      q.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); run(); } });
      var go = mk('button', 'btn small', tr('Chercher')); go.onclick = run;
      back.onclick = run;
      var tools = mk('div', 'tools'); tools.append(go, back);
      box.append(mk('label', 'lbl', tr('Titre à chercher')), q, tools, state, res);
      run();
      return null;
    }, null, tr('Fermer'), 'dlg2');
  }
  function editItem(it) {
    api('GET', '/api/items/detail?kind=' + iKind + '&id=' + it.id).then(function (d) {
      var ctx = { kind: iKind, id: it.id, data: d };
      dialog(tr('Modifier la fiche'), function (box) {
        box.append(mk('label', 'lbl', tr('Titre')));
        var name = mk('input', 'edit w100'); name.type = 'text'; name.value = d.name || '';
        box.append(name);
        if (d.orig_name && d.orig_name !== d.name) box.append(mk('p', 'help', tr('Fournisseur : {n}', { n: d.orig_name })));
        box.append(mk('label', 'lbl', tr('Résumé')));
        var plot = mk('textarea', 'edit w100'); plot.rows = 6; plot.value = d.plot || '';
        box.append(plot);
        var arts = mk('div', 'arts');
        box.append(arts);
        ctx.poster = artBox(arts, tr('Jaquette'), 'poster', ctx);
        ctx.backdrop = artBox(arts, tr('Fond'), 'backdrop', ctx);
        ctx.logo = artBox(arts, tr('Logo du titre'), 'logo', ctx);
        box.append(mk('p', 'help', tr('Logo du titre : sans choix ici, Luciole prend le fichier clearlogo.png posé à côté, sinon celui de TMDB.')));
        box.append(mk('label', 'lbl', tr('Bande-annonce (lien YouTube)')));
        var trailer = mk('input', 'edit w100'); trailer.type = 'url'; trailer.value = d.trailer || '';
        trailer.placeholder = 'https://www.youtube.com/watch?v=…';
        box.append(trailer, mk('p', 'help', tr('Vide : celle du fournisseur ou de TMDB.')));
        return { name: name, plot: plot, trailer: trailer };
      }, function (c) {
        var body = { kind: iKind, id: it.id, name: c.name.value.trim(), trailer: c.trailer.value.trim() };
        // le résumé affiché peut venir de TMDB : il ne devient « corrigé à la main » que si on l'a changé
        if (c.plot.value.trim() !== (d.plot || '').trim() || d.manual.plot) body.plot = c.plot.value.trim();
        return api('POST', '/api/items/edit', body).then(loadItems);
      }, tr('Enregistrer'));
    }).catch(fail('isummary'));
  }

  function sendItem(it, name, state) {
    api('POST', '/api/items/rename', { kind: iKind, id: it.id, name: name }).then(function () {
      state.textContent = tr('✓ Enregistré');
      setTimeout(loadItems, 600);
    }).catch(function (e) { state.textContent = ''; fail('isummary')(e); });
  }
  document.querySelectorAll('[data-ikind]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-ikind]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      iKind = b.dataset.ikind;
      $('icat').length = 1; $('icat').value = 'all';
      fillCatSelect('icat', iKind).then(loadItems);
    };
  });
  var it_; $('iq').oninput = function () { clearTimeout(it_); it_ = setTimeout(loadItems, 300); };
  $('icat').onchange = loadItems;

  /* ================= NOMS ================= */
  var prevKind = 'live';
  function loadRules() {
    return api('GET', '/api/rules?preview=' + prevKind).then(function (d) {
      var ul = $('rules'); ul.textContent = '';
      d.rules.forEach(function (r) {
        var li = mk('li');
        var cb = mk('input'); cb.type = 'checkbox'; cb.checked = r.enabled;
        cb.setAttribute('aria-label', tr('Activer la règle'));
        cb.onchange = function () { api('POST', '/api/rules', { id: r.id, enabled: cb.checked }).then(loadRules); };
        var n = mk('span', 'name');
        n.append(document.createTextNode(r.label ? tr(r.label) : r.pattern));
        if (r.label) n.append(mk('small', '', r.pattern + (r.repl ? '  →  « ' + r.repl + ' »' : '')));
        li.append(cb, n);
        if (!r.builtin) {
          var ed = mk('button', 'link', tr('Modifier'));
          ed.onclick = function () {
            askText(tr('Modifier la règle'), tr('Motif (expression régulière)'), r.pattern, function (v) {
              return api('POST', '/api/rules', { id: r.id, pattern: v, repl: r.repl }).then(loadRules);
            });
          };
          var del = mk('button', 'link', tr('Supprimer')); del.style.color = '#FF9DA1';
          del.onclick = function () { api('DELETE', '/api/rules?id=' + r.id).then(loadRules); };
          li.append(ed, del);
        } else li.append(mk('span', 'tag', tr('livrée')));
        ul.append(li);
      });
      var box = $('preview'); box.textContent = '';
      d.preview.changed.forEach(function (p) {
        box.append(mk('div', 'b', p.before), mk('div', '', '→'), mk('div', 'a', p.after + (p.manual ? tr('  (nom à la main)') : '')));
      });
      if (!d.preview.changed.length) box.append(mk('div', 'empty', tr('Aucun nom modifié par les règles.')));
      $('prevsum').textContent = tr('{n} noms modifiés · {u} inchangés', { n: d.preview.changed.length, u: d.preview.unchanged });
    }).catch(fail('prevsum'));
  }
  document.querySelectorAll('[data-prev]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-prev]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      prevKind = b.dataset.prev;
      loadRules();
    };
  });
  $('rule-new').onclick = function () {
    dialog(tr('Nouvelle règle'), function (box) {
      box.append(mk('p', 'help', tr('Le motif est une expression régulière, insensible à la casse. Exemple : \\|FR\\| pour enlever |FR|.')));
      box.append(mk('label', 'lbl', tr('Motif')));
      var p = mk('input', 'edit w100'); p.type = 'text'; p.placeholder = '\\|FR\\|'; box.append(p);
      box.append(mk('label', 'lbl', tr('Remplacer par (vide = supprimer)')));
      var r = mk('input', 'edit w100'); r.type = 'text'; box.append(r);
      return { p: p, r: r };
    }, function (c) {
      return api('POST', '/api/rules', { pattern: c.p.value, repl: c.r.value }).then(loadRules);
    }, tr('Ajouter'));
  };
  $('names-reset').onclick = function () {
    confirmBox(tr('Noms d’origine'), tr('Tous les noms tapés à la main seront oubliés : chaînes, films, séries et bouquets. Les règles et les numéros restent.'), function () {
      return api('POST', '/api/names/reset', {}).then(loadRules);
    }, tr('Rétablir'));
  };

  /* ================= GUIDE ================= */
  function loadGuide() {
    return api('GET', '/api/epg/sources').then(function (d) {
      srcs = d.sources;
      var ul = $('srclist'); ul.textContent = '';
      if (!srcs.length) ul.append(mk('li', 'empty', tr('Aucune source. Le guide du fournisseur est utilisé seul.')));
      srcs.forEach(function (s) {
        var li = mk('li', s.enabled ? '' : 'off');
        var cb = mk('input'); cb.type = 'checkbox'; cb.checked = s.enabled; cb.setAttribute('aria-label', tr('Activer'));
        cb.onchange = function () { api('POST', '/api/epg/sources/set', { id: s.id, enabled: cb.checked }).then(loadGuide); };
        var n = mk('span', 'name');
        n.append(document.createTextNode(s.name || s.url));
        var info = s.last ? when(s.last) + ' · ' + tr('{n} programmes', { n: s.count }) : tr('jamais téléchargée');
        n.append(mk('small', '', (s.name ? s.url + ' · ' : '') + info + (s.status && s.status !== 'ok' ? ' · ' + s.status : '')));
        li.append(cb, n);
        var del = mk('button', 'link', tr('Supprimer')); del.style.color = '#FF9DA1';
        del.onclick = function () {
          confirmBox(tr('Supprimer cette source ?'), tr('Ses programmes seront effacés du guide.'), function () {
            return api('DELETE', '/api/epg/sources?id=' + s.id).then(loadGuide);
          }, tr('Supprimer'));
        };
        li.append(del);
        ul.append(li);
      });
      var st = d.status;
      $('epgsum').textContent = tr('{m} chaînes sur {c} associées à un guide externe (dont {h} à la main) · {i} programmes avec vignette',
        { m: st.mapped, c: st.channels, h: st.manual, i: st.programmes_with_image });
    }).then(loadMapping).catch(fail('epgsum'));
  }
  /* les lignes de séparation des fournisseurs (« ▼--- |FR| V O D ---▼ ») n'ont jamais de guide :
     mêmes motifs que la recherche du serveur */
  var SEPARATOR = /---|▼|►|###|===|\*\*\*|═|~~|●★|★●/;
  function loadMapping() {
    return api('GET', '/api/channels/admin?cat=all&q=' + encodeURIComponent($('gmq').value.trim())).then(function (d) {
      d = d.filter(function (c) { return !SEPARATOR.test(c.name || '') && !SEPARATOR.test(c.orig_name || ''); });
      maps = $('only-unmapped').checked ? d.filter(function (c) { return !c.epg; }) : d;
      var ul = $('maplist'); ul.textContent = '';
      if (!maps.length) ul.append(mk('li', 'empty', tr('Toutes les chaînes ont un guide externe.')));
      maps.slice(0, 300).forEach(function (c) {
        var li = mk('li');
        li.append(srcNode(c), logoNode(c), mk('span', 'count', String(c.num)));
        var n = mk('span', 'name');
        n.append(document.createTextNode(c.name));
        n.append(mk('small', '', c.epg ? tr('Guide : {n}', { n: c.epg }) + (c.epg_manual ? tr(' (à la main)') : '') : tr('Guide du fournisseur seulement')));
        li.append(n);
        var b = mk('button', 'link', tr(c.epg ? 'Changer' : 'Associer'));
        b.onclick = function () { mapDialog(c); };
        li.append(b);
        if (c.epg_manual) {
          var a = mk('button', 'link', tr('Auto'));
          a.onclick = function () { api('POST', '/api/epg/map', { chan: c.id, auto: true }).then(loadGuide); };
          li.append(a);
        }
        ul.append(li);
      });
    });
  }
  function mapDialog(c) {
    dialog(tr('Guide pour « {n} »', { n: c.name }), function (box) {
      var q = mk('input', 'edit w100'); q.type = 'search'; q.value = c.name; q.placeholder = tr('Nom dans le guide');
      box.append(q);
      var ul = mk('ul', 'scroll'); ul.style.cssText = 'max-height:300px;margin-top:12px'; box.append(ul);
      var chosen = { src: null, xid: null };
      function search() {
        api('GET', '/api/epg/search?q=' + encodeURIComponent(q.value)).then(function (d) {
          ul.textContent = '';
          if (!d.results.length) ul.append(mk('li', 'empty', tr('Rien trouvé dans les sources.')));
          d.results.forEach(function (r) {
            var li = mk('li');
            var rb = mk('input'); rb.type = 'radio'; rb.name = 'xid';
            rb.onchange = function () { chosen = { src: r.src, xid: r.xid }; };
            var n = mk('span', 'name'); n.append(document.createTextNode(r.name));
            n.append(mk('small', '', r.source + ' · ' + r.xid));
            li.append(rb, n); ul.append(li);
          });
        });
      }
      var t; q.oninput = function () { clearTimeout(t); t = setTimeout(search, 300); };
      search();
      var none = mk('button', 'btn small', tr('Aucun (guide du fournisseur)'));
      none.style.marginTop = '12px';
      none.onclick = function () { chosen = { src: null, xid: null }; $('dlg-ok').click(); };
      box.append(none);
      return function () { return chosen; };
    }, function (get) {
      var c2 = get();
      return api('POST', '/api/epg/map', { chan: c.id, src: c2.src, xid: c2.xid }).then(loadGuide);
    }, tr('Associer'));
  }
  $('src-add').onclick = function () {
    var url = $('srcurl').value.trim();
    if (!url) return;
    api('POST', '/api/epg/sources', { url: url, name: $('srcname').value.trim() }).then(function () {
      $('srcurl').value = ''; $('srcname').value = '';
      say('epgsum', tr('Source ajoutée. Cliquez sur « Télécharger maintenant ».'));
      loadGuide();
    }).catch(fail('epgsum'));
  };
  $('epg-refresh').onclick = function () {
    api('POST', '/api/epg/refresh', {}).then(function () {
      say('epgsum', tr('Téléchargement en cours… cela peut prendre quelques minutes.'));
      setTimeout(loadGuide, 8000);
    }).catch(fail('epgsum'));
  };
  $('epg-automap').onclick = function () {
    api('POST', '/api/epg/automap', {}).then(function (r) {
      say('epgsum', tr('{n} chaînes associées', { n: r.mapped })); loadGuide();
    }).catch(fail('epgsum'));
  };
  var mt; $('gmq').oninput = function () { clearTimeout(mt); mt = setTimeout(loadMapping, 300); };
  $('only-unmapped').onchange = loadMapping;

  /* ================= BOUQUETS DU FOURNISSEUR ================= */
  function shown() { return cats.filter(function (c) { return norm(c.name + ' ' + c.orig_name).indexOf(filter) > -1; }); }
  function loadCats() {
    loadLock();
    return api('GET', '/api/categories?all=1&kind=' + catKind).then(function (d) {
      cats = d.filter(function (c) { return !c.own; }); renderCats();
    }).catch(fail('summary'));
  }
  function renderCats() {
    var ul = $('list'), rows = shown(); ul.textContent = '';
    rows.forEach(function (c) {
      var li = mk('li', c.hidden ? 'off' : '');
      var box = mk('input'); box.type = 'checkbox'; box.checked = !c.hidden;
      box.setAttribute('aria-label', tr('Afficher {n}', { n: c.name }));
      box.onchange = function () { saveVis([c.id], !box.checked); };
      var name = mk('button', 'name link');
      name.style.cssText = 'text-align:left;color:inherit;padding:0;font-size:16px'; name.title = tr('Renommer');
      name.append(document.createTextNode(c.name));
      if (c.name !== c.orig_name) name.append(mk('small', '', tr('Fournisseur : {n}', { n: c.orig_name })));
      name.onclick = function () {
        askText(tr('Renommer le bouquet'), tr('Nom'), c.name, function (v) {
          return api('POST', '/api/categories/rename', { kind: catKind, id: c.id, name: v }).then(loadCats);
        });
      };
      li.append(box, srcNode(c), name, mk('span', 'count', tr('{n} titres', { n: c.count })), lockButton(catKind, c.id, renderCats));
      // éditeur IPTV : afficher ce bouquet dans la colonne du milieu
      var see = mk('button', 'link see', tr('Voir ›'));
      see.onclick = function () { if (window.edShowCat) window.edShowCat(c); };
      li.append(see);
      if (c.name !== c.orig_name) {
        var r = mk('button', 'link', tr('Nom d’origine'));
        r.onclick = function () { api('POST', '/api/categories/rename', { kind: catKind, id: c.id, name: null }).then(loadCats); };
        li.append(r);
      }
      if (c.manual) {
        var reset = mk('button', 'link', tr('Règle auto')); reset.title = tr('Revenir aux règles de config.toml');
        reset.onclick = function () { saveVis([c.id], null); };
        li.append(reset);
      } else if (c.hidden) li.append(mk('span', 'tag', tr('masqué par une règle')));
      ul.append(li);
    });
    var vis = cats.filter(function (c) { return !c.hidden; }).length;
    $('summary').textContent = tr('{v} bouquets visibles sur {n}', { v: vis, n: cats.length }) + (filter ? ' · ' + tr('{n} affichés', { n: rows.length }) : '');
  }
  function saveVis(ids, hidden) { return api('POST', '/api/categories/visibility', { kind: catKind, ids: ids, hidden: hidden }).then(loadCats); }
  $('q').oninput = function (e) { filter = norm(e.target.value.trim()); renderCats(); };
  $('showAll').onclick = function () { saveVis(shown().map(function (c) { return c.id; }), false); };
  $('hideAll').onclick = function () { saveVis(shown().map(function (c) { return c.id; }), true); };
  document.querySelectorAll('[data-kind]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-kind]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      catKind = b.dataset.kind; loadCats();
    };
  });

  /* ================= téléviseur : démarrage automatique ================= */
  var tvPoll = null;

  function tvWords(d) {
    var etat = d.state === 'on' ? tr('allumé') : (d.state === 'standby' ? tr('en veille')
      : (d.state ? d.state : tr('injoignable')));
    var out = [tr('Téléviseur : {e}', { e: etat })];
    if (d.state === 'on' && d.front === true) out.push(tr('Luciole est à l’écran'));
    else if (d.state === 'on' && d.front === false) out.push(tr('Luciole n’est pas à l’écran'));
    out.push(tr(d.paired ? 'autorisé' : 'pas encore autorisé'));
    if (d.enabled) out.push(tr(d.watching ? 'surveillance active' : 'surveillance à redémarrer'));
    if (d.busy) out.push(tr('lancement en cours…'));
    if (d.last) out.push(tr('dernier réveil : {d}', { d: d.last }));
    return out.join(' · ');
  }

  function loadTv() {
    clearTimeout(tvPoll);
    return api('GET', '/api/tv').then(function (d) {
      if (document.activeElement !== $('tvhost')) $('tvhost').value = d.host || '';
      if (document.activeElement !== $('tvapp')) $('tvapp').value = d.app || '';
      if (document.activeElement !== $('tvdelai')) $('tvdelai').value = d.delay;
      if (document.activeElement !== $('tvessais')) $('tvessais').value = d.tries;
      $('tvauto').checked = !!d.enabled;
      $('tvstate').textContent = tvWords(d);
      $('tvpaired').textContent = d.paired ? tr('Le serveur est autorisé sur ce téléviseur.') : '';
      if (tab === 'tv') tvPoll = setTimeout(loadTv, 15000);
    }).catch(fail('tvstate'));
  }

  function tvSave() {
    return api('POST', '/api/tv/set', {
      host: $('tvhost').value.trim(), app: $('tvapp').value.trim(),
      delai: $('tvdelai').value, essais: $('tvessais').value, auto: $('tvauto').checked
    }).then(function (d) { $('tvstate').textContent = tr('Enregistré.') + ' ' + tvWords(d); }).catch(fail('tvstate'));
  }

  $('tvsave').onclick = tvSave;
  $('tvauto').onchange = tvSave;

  $('tvtest').onclick = function () {
    $('tvstate').textContent = tr('Lancement demandé…');
    tvSave().then(function () { return api('POST', '/api/tv/test', {}); }).then(function (r) {
      $('tvstate').textContent = tr('Demandé par {h}', { h: r.how }) +
        tr(r.front === true ? ', Luciole est à l’écran.' : (r.front === false
          ? ', mais Luciole n’est pas à l’écran — augmentez le nombre d’essais.'
          : '. Le téléviseur ne confirme pas ; regardez l’écran.'));
      setTimeout(loadTv, 4000);
    }).catch(fail('tvstate'));
  };

  $('tvpair').onclick = function () {
    $('tvpaired').textContent = tr('Regardez le téléviseur et acceptez la demande…');
    $('tvapps').textContent = '';
    tvSave().then(function () { return api('POST', '/api/tv/pair', {}); }).then(function (d) {
      $('tvpaired').textContent = (d.paired ? tr('Autorisation obtenue.') + ' ' : '') +
        tr(d.apps.length > 1 ? '{n} applications installées :' : '{n} application installée :', { n: d.apps.length });
      d.apps.forEach(function (a) {
        var li = mk('li', 'line');
        li.append(mk('span', 'nm', a.name || tr('(sans nom)')), mk('code', '', a.id));
        var use = mk('button', 'btn small', tr('Choisir'));
        use.onclick = function () { $('tvapp').value = a.id; tvSave(); };
        li.append(use);
        $('tvapps').append(li);
      });
      loadTv();
    }).catch(fail('tvpaired'));
  };

  /* ================= stockage : partages réseau et dossiers ================= */
  var st = { data: null, timer: null };
  function stPost(path, body) { return cfPost(path, body); }
  function adminThen(id, go) {
    return api('POST', '/api/config/check', {}).then(function (c) {
      if (c.admin && !cf.admin) {
        say(id, tr('Cet onglet est protégé par un mot de passe d’administration.'));
        return askPassword(tr('Stockage'), tr('Mot de passe d’administration'), function (v) {
          cf.admin = v; return go().catch(function (e) { cf.admin = ''; throw e; });
        });
      }
      return go();
    }).catch(fail(id));
  }
  function loadStock() { $('stbody').hidden = true; return adminThen('stmsg', function () { return stPost('/api/storage').then(showStock); }); }
  var ST_LABEL = { ok: 'Monté', erreur: 'Erreur', attente: 'En attente', retire: 'Retiré' };
  function showStock(d) {
    st.data = d; $('stmsg').textContent = ''; $('stbody').hidden = false;
    var tools = [];
    if (!d.tools.smb) tools.push(tr('cifs-utils manque (SMB)'));
    if (!d.tools.nfs) tools.push(tr('nfs-common manque (NFS)'));
    // l'explication LXC seulement quand un montage a échoué (ou que le service ne répond pas)
    var failed = (d.shares || []).some(function (x) { return !x.mounted && x.state === 'erreur'; });
    $('sthelper').textContent = (d.helper ? tr('Le service de montage a répondu le {d}.', { d: new Date(d.helper * 1000).toLocaleString(LANG === 'en' ? 'en-GB' : 'fr-BE') }) :
      tr('Le service de montage (luciole-partages) n’a encore jamais répondu : il est installé par install.sh.')) +
      (tools.length ? ' ' + tools.join(' · ') + '.' : '') +
      (failed || !d.helper ? ' ' + tr('Dans un conteneur LXC non privilégié, le montage est refusé par le noyau : montez alors le partage sur l’hôte Proxmox et passez-le au conteneur (point de montage), puis choisissez simplement le dossier ci-dessous.') : '');
    var box = $('stshares'); box.textContent = '';
    (d.shares || []).forEach(function (x) { box.append(stCard(x)); });
    if (!d.shares.length) box.append(mk('p', 'muted', tr('Aucun partage. Si le dossier est déjà accessible sur le serveur (disque local, montage de l’hôte), vous pouvez passer directement aux dossiers.')));
    $('stdl').value = d.dl_dir || ''; $('strec').value = d.rec_dir || '';
    $('stkm').value = d.keep_movies || ''; $('stks').value = d.keep_series || '';
    $('stkm').placeholder = d.keep_movies_default || tr('Films du dossier des téléchargements');
    $('stks').placeholder = d.keep_series_default || tr('Séries du dossier des téléchargements');
    var w = (d.window || '').split('-');
    $('stwin').checked = !!d.window; if (d.window) { $('stwa').value = w[0]; $('stwb').value = w[1]; }
    $('stfmt').value = d.rec_format || 'mkv';
    $('strecroot').hidden = !d.rec_root;
    if (d.rec_root) {
      var rm = mk('button', 'btn', tr('Le retirer de Ma bibliothèque')); rm.style.marginLeft = '8px';
      $('strecroot').textContent = tr('Le dossier Enregistrements fait encore partie de « Ma bibliothèque » (version précédente) : les émissions y apparaissent parmi vos films. Elles ont maintenant leur propre écran.') + ' ';
      $('strecroot').append(rm);
      rm.onclick = function () {
        api('POST', '/api/medias/remove', { id: d.rec_root }).then(function () { return stPost('/api/storage').then(showStock); }).catch(fail('stdirsres'));
      };
    }
    say('stdlres', d.dl_dir ? (d.dl_problem ? tr('Problème : {m}', { m: d.dl_problem }) : tr('Prêt.')) : tr('Pas encore choisi : les téléchargements sont désactivés.'), !!d.dl_problem || !d.dl_dir);
    say('strecres', d.rec_dir ? (d.rec_problem ? tr('Problème : {m}', { m: d.rec_problem }) : tr('Prêt.')) : tr('Vide : le dossier des téléchargements.'), !!d.rec_problem);
    clearTimeout(st.timer);
    if (d.pending && tab === 'stock') st.timer = setTimeout(function () { stPost('/api/storage').then(function (n) { if (tab === 'stock') showStock(n); }); }, 2500);
    $('stsaved').textContent = d.pending ? tr('Montage en cours…') : '';
  }
  function stCard(x) {
    var p = mk('div', 'panel cfsub stsh'); p._x = x;
    var h = mk('h3'), title = mk('span', 'grow', x.name || tr('Nouveau partage'));
    var badge = mk('span', 'stst' + (x.mounted ? ' ok' : x.state === 'erreur' ? ' bad' : ''), x.mounted ? tr('Monté') : tr(ST_LABEL[x.state] || x.state || 'Nouveau'));
    var del = mk('button', 'link danger', tr('Retirer'));
    del.onclick = function () {
      confirmBox(tr('Retirer « {n} »', { n: x.name || tr('Nouveau partage') }), tr('Le partage sera démonté. Les fichiers sur le NAS ne sont pas touchés. Rien ne change tant que vous n’avez pas enregistré.'),
        function () { p.remove(); return Promise.resolve(); }, tr('Retirer'));
    };
    h.append(title, x.name ? badge : mk('span'), del); p.append(h);
    if (x.message && !x.mounted) p.append(mk('p', 'stmsg', x.message));
    if (x.path && x.name) { var where = mk('p', 'muted', tr('Dossier sur le serveur : {p}', { p: x.path })); where.style.fontSize = '13px'; where.style.margin = '6px 0 0'; p.append(where); }
    var f = {};
    function row(label, el) { var l = mk('label', 'row'); l.append(mk('span', '', label), el); p.append(l); return l; }
    function inp(key, type, ph) { var i = mk('input'); i.type = type || 'text'; if (ph) i.placeholder = ph; i.value = x[key] == null ? '' : x[key]; f[key] = i; return i; }
    var ty = mk('select'); [['smb', 'SMB (Windows, Synology, Xpenology)'], ['nfs', 'NFS']].forEach(function (o) { var op = mk('option', '', tr(o[1])); op.value = o[0]; ty.append(op); });
    ty.value = x.type || 'smb'; f.type = ty; row(tr('Type'), ty);
    row(tr('Nom court'), inp('name', 'text', 'nas')).title = tr('Lettres minuscules et chiffres : le dossier sera /mnt/luciole/<nom>');
    f.name.oninput = function () { title.textContent = f.name.value || tr('Nouveau partage'); };
    row(tr('Serveur'), inp('host', 'text', '192.168.1.x'));
    row(tr('Partage'), inp('share', 'text', 'video'));
    var smbRows = [row(tr('Utilisateur'), inp('user', 'text')), row(tr('Mot de passe'), inp('password', 'password', x.has_password ? tr('●●●●●● enregistré : vide pour le garder') : ''))];
    f.password.value = ''; f.password.autocomplete = 'new-password';
    var ver = mk('select'); [['', 'Automatique'], ['3.1.1', '3.1.1'], ['3.0', '3.0'], ['2.1', '2.1'], ['2.0', '2.0'], ['1.0', '1.0 (ancien)']].forEach(function (o) { var op = mk('option', '', tr(o[1])); op.value = o[0]; ver.append(op); });
    ver.value = x.vers || ''; f.version = ver; smbRows.push(row(tr('Version SMB'), ver));
    var ro = mk('label', 'chk'); var roi = mk('input'); roi.type = 'checkbox'; roi.checked = !!x.ro; f.readonly = roi;
    ro.append(roi, document.createTextNode(' ' + tr('Lecture seule (pour une médiathèque, pas pour les téléchargements)'))); p.append(ro);
    function sync() { smbRows.forEach(function (r) { r.hidden = ty.value !== 'smb'; }); f.share.placeholder = ty.value === 'nfs' ? '/volume1/video' : 'video'; }
    ty.onchange = sync; sync();
    var tl = mk('div', 'tools'); tl.style.marginTop = '8px';
    var tb = mk('button', 'btn', tr('Tester le serveur')), res = mk('span', 'res');
    tb.onclick = function () {
      res.textContent = tr('Test…');
      stPost('/api/storage/probe', { host: f.host.value.trim(), type: ty.value }).then(function (r) {
        res.textContent = ''; res.append(mk('span', r.ok ? 'ok' : 'msg', r.message));
      }).catch(function (e) { res.textContent = ''; res.append(mk('span', 'msg', e.message)); });
    };
    tl.append(tb, res); p.append(tl);
    p._get = function () {
      var o = { type: ty.value, name: f.name.value.trim(), host: f.host.value.trim(), share: f.share.value.trim(), ro: roi.checked };
      if (ty.value === 'smb') { o.user = f.user.value.trim(); o.vers = ver.value; if (f.password.value) o.password = f.password.value; }
      return o;
    };
    return p;
  }
  $('stadd').onclick = function () {
    var box = $('stshares'); var empty = box.querySelector('p.muted'); if (empty) empty.remove();
    var c = stCard({ type: 'smb' }); box.append(c); c.querySelector('input').focus();
  };
  $('stsave').onclick = function () {
    var list = [].map.call($('stshares').querySelectorAll('.stsh'), function (c) { return c._get(); });
    $('stsaved').textContent = tr('Enregistrement…');
    stPost('/api/storage/shares', { shares: list }).then(function () {
      $('stsaved').textContent = tr('Montage en cours…');
      return stPost('/api/storage').then(showStock);
    }).catch(function (e) { $('stsaved').textContent = ''; $('stsaved').append(mk('span', 'msg', e.message)); });
  };
  $('stdirs').onclick = function () {
    $('stdirsres').textContent = tr('Vérification…');
    stPost('/api/storage/dirs', { dl_dir: $('stdl').value.trim(), rec_dir: $('strec').value.trim(), library: $('stlib').checked,
      keep_movies: $('stkm').value.trim(), keep_series: $('stks').value.trim(), rec_format: $('stfmt').value,
      window: $('stwin').checked ? $('stwa').value + '-' + $('stwb').value : '' }).then(function () {
      $('stdirsres').textContent = ''; $('stdirsres').append(mk('span', 'ok', tr('Enregistré.')));
      return stPost('/api/storage').then(showStock);
    }).catch(function (e) { $('stdirsres').textContent = ''; $('stdirsres').append(mk('span', 'msg', e.message)); });
  };
  /* choisir un dossier sur le serveur */
  function pickDir(start, onPick) {
    var cur = start || '/mnt/luciole';
    dialog(tr('Choisir un dossier'), function (body) {
      var path = mk('div', 'muted'), list = mk('div', 'pickl'), tl = mk('div', 'tools'), nb = mk('button', 'btn', tr('Nouveau dossier'));
      tl.style.marginTop = '10px'; tl.append(nb);
      body.append(path, list, tl);
      function open(dir) {
        stPost('/api/storage/browse', { path: dir }).then(function (r) {
          cur = r.path; path.textContent = r.path + (r.writable ? '' : '  ·  ' + tr('lecture seule'));
          list.textContent = '';
          if (r.parent) { var up = mk('button', '', '↰  ..'); up.onclick = function () { open(r.parent); }; list.append(up); }
          r.dirs.forEach(function (n) { var b = mk('button', '', '📁  ' + n); b.onclick = function () { open(r.path.replace(/\/$/, '') + '/' + n); }; list.append(b); });
          if (!r.dirs.length) list.append(mk('p', 'muted', tr('Aucun sous-dossier.')));
        }).catch(function (e) {
          if (dir !== '/mnt') return open('/mnt');
          list.textContent = ''; list.append(mk('p', 'msg', e.message));
        });
      }
      nb.onclick = function () {
        var n = prompt(tr('Nom du nouveau dossier'), 'Luciole'); if (!n) return;
        stPost('/api/storage/mkdir', { path: cur, name: n }).then(function (r) { open(r.path); }).catch(function (e) { alert(e.message); });
      };
      open(cur);
    }, function () { onPick(cur); }, tr('Choisir ce dossier'));
    $('dlg').classList.add('wide');
  }
  document.querySelectorAll('[data-pick]').forEach(function (b) {
    b.onclick = function (e) {
      e.preventDefault();
      var id = b.getAttribute('data-pick');
      pickDir($(id).value.trim() || $('stdl').value.trim(), function (p) { $(id).value = p; });
    };
  });

  /* ================= onglets et état ================= */
  /* ---------- configuration : le fichier config.toml, sans terminal ---------- */
  var cf = { admin: '', data: null };
  function cfPost(path, body) { body = body || {}; body.admin = cf.admin; return api('POST', path, body); }
  function askPassword(title, label, onOk) {
    dialog(title, function (box) {
      box.append(mk('label', 'lbl', label));
      var i = mk('input', 'edit w100'); i.type = 'password'; i.autocomplete = 'current-password';
      box.append(i); setTimeout(function () { i.focus(); }, 50); return i;
    }, function (i) { return onOk(i.value); }, tr('Valider'));
  }
  function loadConf() {
    $('cfbody').hidden = true;
    api('POST', '/api/config/check', {}).then(function (c) {
      if (c.admin && !cf.admin) {
        say('cfmsg', tr('Cet onglet est protégé par un mot de passe d’administration.'));
        return askPassword(tr('Configuration'), tr('Mot de passe d’administration'), function (v) {
          cf.admin = v;
          return cfPost('/api/config/read').then(showConf).catch(function (e) { cf.admin = ''; throw e; });
        });
      }
      return cfPost('/api/config/read').then(showConf);
    }).catch(fail('cfmsg'));
  }
  function cfSubCard(x) {
    var m3u = x.type === 'm3u';
    var p = mk('div', 'panel cfsub'); p._x = x;
    var h = mk('h3'); var title = mk('span', '', x.nom || tr('Nouvel abonnement')); h.append(title);
    h.append(mk('span', 'pill cftype', m3u ? 'M3U' : 'Xtream'));
    var del = mk('button', 'link danger', tr('Retirer'));
    del.onclick = function () {
      confirmBox(tr('Retirer « {n} »', { n: x.nom || tr('Nouvel abonnement') }),
        tr('Ses chaînes, films et séries disparaîtront de Luciole à la prochaine synchronisation. Rien n’est retiré tant que vous n’avez pas enregistré.'),
        function () { p.remove(); return Promise.resolve(); }, tr('Retirer'));
    };
    h.append(del); p.append(h);
    function field(label, key, type, ph) {
      var l = mk('label', 'row'); l.append(mk('span', '', label));
      var i = mk('input'); i.type = type || 'text'; if (ph) i.placeholder = ph;
      if (key !== 'password' && key !== 'm3u') i.value = x[key] == null ? '' : x[key];
      if (key === 'password') { i.autocomplete = 'new-password'; i.placeholder = x.password_set ? tr('●●●●●● enregistré : vide pour le garder') : ''; }
      if (key === 'm3u') { i.autocomplete = 'off'; i.spellcheck = false; if (x.m3u_set) i.placeholder = tr('●●●●●● enregistrée : vide pour la garder'); }
      i.dataset.k = key; l.append(i); return { l: l, i: i };
    }
    var f = {};
    var main = m3u ? [['Nom', 'nom', 'text', 'Ma liste'], ['Adresse de la liste M3U', 'm3u', 'url', 'http://fournisseur.example/liste.m3u']]
      : [['Nom', 'nom', 'text', 'Mon abonnement'], ['Adresse du serveur', 'server', 'url', 'http://fournisseur.example:8080'],
         ['Identifiant', 'username', 'text'], ['Mot de passe', 'password', 'password']];
    main.forEach(function (a) { var r = field(tr(a[0]), a[1], a[2], a[3]); f[a[1]] = r.i; p.append(r.l); });
    f.nom.oninput = function () { title.textContent = f.nom.value || tr('Nouvel abonnement'); };
    var hint = mk('p', 'help');
    if (m3u) {
      hint.textContent = tr('Chaînes en direct, films et séries de la liste, rangés par groupe. Pas de replay ni de fiches détaillées : les affiches et résumés viennent de TMDB.');
      p.append(hint);
      // une liste « get.php?username=…&password=… » vient d'un serveur Xtream : mieux vaut l'API complète
      var xt = mk('div', 'cfxt'); xt.hidden = true; p.append(xt);
      f.m3u.oninput = function () {
        var u; try { u = new URL(f.m3u.value.trim()); } catch (e) { xt.hidden = true; return; }
        var user = u.searchParams.get('username'), pass = u.searchParams.get('password');
        if (!/get\.php$/.test(u.pathname) || !user || !pass) { xt.hidden = true; return; }
        xt.hidden = false; xt.textContent = '';
        xt.append(mk('p', '', tr('Cette adresse vient d’un serveur Xtream. Avec les réglages Xtream, vous aurez en plus le replay, les fiches complètes et l’état du compte.')));
        var b = mk('button', 'btn main', tr('Utiliser les réglages Xtream'));
        b.onclick = function () {
          var nx = cfSubCard({ _was: x._was, type: 'xtream', nom: f.nom.value.trim(), server: u.protocol + '//' + u.host,
                               username: user, live_format: 'ts', replay_format: 'path', decalage: 0 });
          nx._f.password.value = pass; nx._f.password.placeholder = '';
          p.replaceWith(nx);
        };
        xt.append(b);
      };
    } else {
      var lf = mk('label', 'row'); lf.append(mk('span', '', tr('Format du direct')));
      var sel = mk('select'); [['ts', 'TS (flux continu)'], ['m3u8', 'M3U8 (HLS, par morceaux)']].forEach(function (o) {
        var op = mk('option', '', tr(o[1])); op.value = o[0]; sel.append(op);
      });
      sel.value = x.live_format || 'ts'; sel.dataset.k = 'live_format'; lf.append(sel); p.append(lf); f.live_format = sel;
    }
    var adv = mk('details'); adv.append(mk('summary', '', tr('Réglages avancés')));
    var advf = [['Guide (adresse XMLTV)', 'epg_url', 'url', m3u ? tr('vide : celui indiqué par la liste') : tr('vide : celui du fournisseur')], ['Identifiant interne', 'id', 'text'],
     ['Lettre', 'lettre', 'text', 'A'], ['Couleur', 'couleur', 'text', '#3B82F6']];
    if (!m3u) advf = advf.concat([['Replay : format', 'replay_format', 'text', 'path'], ['Replay : fuseau', 'replay_timezone', 'text', 'Europe/Paris']]);
    advf.push(['Replay : décalage', 'decalage', 'number', '0']);
    // remix 113 : se présenter comme un lecteur IPTV courant (vide : automatique, si le fournisseur refuse Luciole)
    advf.push(['Se présenter comme', 'user_agent', 'text', tr('vide : automatique (vlc, smarters, tivimate, okhttp)')]);
    advf.forEach(function (a) { var r = field(tr(a[0]), a[1], a[2], a[3]); f[a[1]] = r.i; adv.append(r.l); });
    if (m3u) f.decalage.parentNode.firstChild.textContent = tr('Décalage des numéros');
    if (x._was >= 0) { f.id.readOnly = true; f.id.title = tr('Il relie favoris et historique à cet abonnement : il ne change pas.'); }
    if (!m3u) adv.append(mk('p', 'help', tr('Replay : format « path » ou « php » selon le fournisseur.')));
    p.append(adv);
    var tools = mk('div', 'tools'); var test = mk('button', 'btn', tr(m3u ? 'Lire la liste' : 'Tester la connexion')); var res = mk('span', 'res');
    test.onclick = function () {
      res.textContent = tr(m3u ? 'Lecture de la liste…' : 'Connexion…'); res.className = 'res';
      var e = collectSub(p); if (f.password) e.password = f.password.value;
      cfPost('/api/config/test', { xtream: e }).then(function (r) {
        if (!r.ok) { res.textContent = tr('Refusé : {m}', { m: r.error }); res.className = 'res msg'; return; }
        res.className = 'res';
        if (m3u) {
          res.textContent = tr('Liste lue : {l} chaînes, {v} films, {s} séries', { l: r.m3u.live, v: r.m3u.vod, s: r.m3u.series });
          return;
        }
        res.textContent = tr('Connexion réussie') + (r.status ? ' · ' + r.status : '') +
          (r.exp ? ' · ' + tr('expire le {d}', { d: new Date(r.exp * 1000).toLocaleDateString() }) : '') +
          (r.max ? ' · ' + tr('{a}/{m} connexions', { a: r.active || 0, m: r.max }) : '');
      }).catch(function (e) { res.className = 'res msg'; res.textContent = e.message; });
    };
    tools.append(test, res); p.append(tools);
    p._f = f;
    return p;
  }
  function collectSub(p) {
    var e = { _was: p._x._was == null ? -1 : p._x._was, type: p._x.type === 'm3u' ? 'm3u' : 'xtream' };
    Object.keys(p._f).forEach(function (k) { if (k !== 'password' && k !== 'm3u') e[k] = p._f[k].value.trim(); });
    if (p._f.password && p._f.password.value) e.password = p._f.password.value;
    if (p._f.m3u && p._f.m3u.value.trim()) e.m3u = p._f.m3u.value.trim();
    return e;
  }
  function showConf(d) {
    cf.data = d; $('cfmsg').textContent = '';
    $('cfpath').textContent = d.path;
    if (!d.writable) say('cfmsg', tr('Le serveur n’a pas encore le droit d’écrire ce fichier : relancez install.sh une fois (mise à jour), puis revenez ici.'), true);
    var box = $('cfsubs'); box.textContent = '';
    d.xtream.forEach(function (x) { box.append(cfSubCard(x)); });
    $('cf-listen').value = d.server.listen; $('cf-port').value = d.server.port;
    $('cf-tmdb').value = ''; $('cf-tmdb').placeholder = d.medias.tmdb_key_set ? tr('●●●●●● enregistrée : vide pour la garder') : tr('aucune');
    $('cf-tmdbclear').checked = false; $('cf-tmdbclear').parentNode.hidden = !d.medias.tmdb_key_set;
    $('cf-langue').value = d.medias.langue; $('cf-mtimeout').value = d.medias.timeout;
    $('cf-tvdb').value = ''; $('cf-tvdb').placeholder = d.medias.tvdb_key_set ? tr('●●●●●● enregistrée : vide pour la garder') : tr('aucune');
    $('cf-tvdbpin').value = ''; if (d.medias.tvdb_pin_set) $('cf-tvdbpin').placeholder = tr('●●●●●● enregistré : vide pour le garder');
    $('cf-tvdbclear').checked = false; $('cf-tvdbclear').parentNode.hidden = !d.medias.tvdb_key_set;
    loadPosters();
    api('GET', '/api/home/prefs').then(showHomePrefs).catch(function () {});
    $('cf-epg').value = d.sync.epg_hours; $('cf-stimeout').value = d.sync.timeout;
    $('cfadmin').textContent = d.admin ? tr('Un mot de passe protège cet onglet.') :
      tr('Facultatif : sans lui, tout appareil de votre réseau peut ouvrir cet onglet et modifier les abonnements.');
    $('cfadminset').textContent = d.admin ? tr('Changer') : tr('Choisir un mot de passe');
    $('cfadmindel').hidden = !d.admin;
    $('cfbody').hidden = false;
  }
  // Ajouter un abonnement : d'abord le format, puis l'écran qui lui correspond (remix 88)
  function cfAddSub(type) {
    var c = cfSubCard({ _was: -1, type: type, live_format: 'ts', replay_format: 'path', decalage: 0 });
    $('cfsubs').append(c); c.scrollIntoView({ block: 'start', behavior: 'smooth' });
    setTimeout(function () { c.querySelector('input').focus(); }, 300);
  }
  $('cfadd').onclick = function () {
    var close = dialog(tr('Ajouter un abonnement'), function (box) {
      box.append(mk('p', 'help', tr('Quel format votre fournisseur vous a-t-il donné ?')));
      var g = mk('div', 'cfpick');
      [['xtream', 'Xtream', 'Une adresse de serveur, un identifiant et un mot de passe. Le plus complet : direct, films, séries, replay, état du compte.'],
       ['m3u', 'M3U', 'Une seule adresse de liste (…/liste.m3u ou get.php?…). Direct, films et séries de la liste.']].forEach(function (o) {
        var b = mk('button', 'cfpick-b'); b.type = 'button';
        b.append(mk('b', '', o[1]), mk('span', '', tr(o[2])));
        b.onclick = function () { close(); cfAddSub(o[0]); };
        g.append(b);
      });
      box.append(g);
      var ph = mk('button', 'link', tr('Ou le taper depuis un téléphone (code QR)…'));
      ph.type = 'button'; ph.style.marginTop = '14px';
      ph.onclick = function () { close(); pairBox(); };
      box.append(ph);
      return null;
    }, null, tr('Annuler'));
  };
  // un code QR : l'abonnement se tape sur le téléphone (remix 90) ; la page se recharge quand c'est fait
  function pairBox() {
    var timer = null;
    var close = dialog(tr('Ajouter depuis un téléphone'), function (box) {
      box.append(mk('p', 'help', tr('Scannez ce code avec l’appareil photo du téléphone (même réseau que le serveur), puis choisissez Xtream ou M3U.')));
      var q = mk('div', 'pairqr'); q.textContent = '…'; box.append(q);
      var u = mk('p', 'help'); var st = mk('p', 'summary', tr('En attente du téléphone…')); box.append(u, st);
      cfPost('/api/pair/start').then(function (d) {
        q.innerHTML = d.svg; u.textContent = d.url.replace(/&token=.*/, '');
        (function poll() {
          api('GET', '/api/pair/status?c=' + d.code).then(function (r) {
            if (r.state === 'ouvert') st.textContent = tr('Téléphone connecté : saisie en cours…');
            if (r.state === 'ajoute') {
              st.textContent = tr('« {n} » ajouté. Le serveur redémarre…', { n: r.name });
              setTimeout(function () { location.reload(); }, 6000); return;
            }
            if (r.state === 'expire') { st.textContent = tr('Code expiré.'); return; }
            timer = setTimeout(poll, 2000);
          }).catch(function () { timer = setTimeout(poll, 3000); });
        })();
      }).catch(function (e) { q.textContent = e.message; });
      return null;
    }, null, tr('Fermer'));
    var d = $('dlg'); d.addEventListener('close', function () { clearTimeout(timer); }, { once: true });
  }
  /* ---------- sauvegarde et restauration (remix 87) ---------- */
  function b64ToBytes(t) { var s = atob(t), a = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a; }
  function bytesToB64(buf) {
    var a = new Uint8Array(buf), out = '', step = 0x8000;
    for (var i = 0; i < a.length; i += step) out += String.fromCharCode.apply(null, a.subarray(i, i + step));
    return btoa(out);
  }
  function sizeText(n) { return n > 1048576 ? (n / 1048576).toFixed(1).replace('.', ',') + ' Mo' : Math.max(1, Math.round(n / 1024)) + ' ko'; }
  $('bk-export').onclick = function () {
    var btn = this; btn.disabled = true; say('bk-msg', tr('Préparation de la sauvegarde…'));
    cfPost('/api/backup/export', { caches: $('bk-caches').checked }).then(function (d) {
      var url = URL.createObjectURL(new Blob([b64ToBytes(d.data)], { type: 'application/octet-stream' }));
      var a = document.createElement('a'); a.href = url; a.download = d.name; document.body.append(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 5000);
      say('bk-msg', tr('Sauvegarde téléchargée : {n} ({s}).', { n: d.name, s: sizeText(d.size) }));
    }).catch(fail('bk-msg')).then(function () { btn.disabled = false; });
  };
  $('bk-restore').onclick = function () { $('bk-file').value = ''; $('bk-file').click(); };
  $('bk-file').onchange = function () {
    var f = this.files[0]; if (!f) return;
    say('bk-msg', tr('Lecture du fichier…'));
    var r = new FileReader();
    r.onload = function () {
      var data = bytesToB64(r.result);
      cfPost('/api/backup/restore', { data: data }).then(function (info) {
        say('bk-msg', '');
        dialog(tr('Restaurer cette sauvegarde ?'), function (box) {
          var when = info.created ? new Date(info.created * 1000).toLocaleString() : '?';
          box.append(mk('p', '', tr('Sauvegarde du {d} (Luciole {v}).', { d: when, v: info.version || '?' })));
          var ul = mk('ul', 'help');
          Object.keys(info.summary).forEach(function (k) { if (info.summary[k]) ul.append(mk('li', '', info.summary[k] + ' ' + tr(k))); });
          box.append(ul);
          if (!info.same_providers) box.append(mk('p', 'msg', tr('Attention : les abonnements de ce serveur ne sont pas les mêmes que dans la sauvegarde ({p}). Les bouquets, favoris et reprises risquent de pointer vers d’autres titres. Ajoutez d’abord les mêmes abonnements, dans le même ordre.', { p: info.providers.join(', ') })));
          box.append(mk('p', '', tr('Vos réglages actuels de ce serveur seront remplacés. Le fichier de configuration (abonnements, clés) ne change pas.')));
          return null;
        }, function () {
          return cfPost('/api/backup/restore', { data: data, confirm: true }).then(function () {
            say('bk-msg', tr('Sauvegarde restaurée. Les bouquets fusionnés, la bibliothèque et les affiches se mettent à jour en arrière-plan.'));
          });
        }, tr('Restaurer'));
      }).catch(fail('bk-msg'));
    };
    r.readAsArrayBuffer(f);
  };

  $('cfadminset').onclick = function () {
    dialog(tr('Mot de passe d’administration'), function (box) {
      box.append(mk('label', 'lbl', tr('Nouveau mot de passe (6 caractères au moins)')));
      var a = mk('input', 'edit w100'); a.type = 'password'; a.autocomplete = 'new-password';
      box.append(a, mk('label', 'lbl', tr('Encore une fois')));
      var b = mk('input', 'edit w100'); b.type = 'password'; b.autocomplete = 'new-password'; box.append(b);
      box.append(mk('p', 'help', tr('Oublié ? Il se retire depuis le terminal du serveur (voir LISEZMOI).')));
      return { a: a, b: b };
    }, function (f) {
      if (f.a.value !== f.b.value) return Promise.reject(new Error(tr('les deux saisies diffèrent')));
      return cfPost('/api/config/admin', { 'new': f.a.value }).then(function () { cf.admin = f.a.value; return cfPost('/api/config/read').then(showConf); });
    }, tr('Enregistrer'));
  };
  $('cfadmindel').onclick = function () {
    confirmBox(tr('Retirer le mot de passe'), tr('L’onglet Configuration sera de nouveau ouvert à tout appareil du réseau.'), function () {
      return cfPost('/api/config/admin', { 'new': '' }).then(function () { cf.admin = ''; return cfPost('/api/config/read').then(showConf); });
    }, tr('Retirer'));
  };
  $('cfsave').onclick = function () {
    var subs = Array.prototype.map.call($('cfsubs').children, collectSub);
    var conf = {
      xtream: subs,
      server: { listen: $('cf-listen').value.trim(), port: $('cf-port').value },
      medias: { langue: $('cf-langue').value.trim(), timeout: $('cf-mtimeout').value,
                tmdb_key: $('cf-tmdbclear').checked ? '' : ($('cf-tmdb').value.trim() || null),
                tvdb_key: $('cf-tvdbclear').checked ? '' : ($('cf-tvdb').value.trim() || null),
                tvdb_pin: $('cf-tvdbclear').checked ? '' : ($('cf-tvdbpin').value.trim() || null) },
      sync: { epg_hours: $('cf-epg').value, timeout: $('cf-stimeout').value }
    };
    var oldPort = String(cf.data.server.port), newPort = String(conf.server.port);
    $('cfsave').disabled = true; say('cfsavemsg', tr('Vérification…'));
    cfPost('/api/config/save', { config: conf }).then(function () {
      say('cfsavemsg', tr('Enregistré. Redémarrage du serveur…'));
      var base = location.protocol + '//' + location.hostname + ':' + newPort;
      var tries = 0;
      (function wait() {
        setTimeout(function () {
          fetch(base + '/api/status', { headers: { 'X-Luciole-Admin': '1' } }).then(function (r) {
            if (!r.ok) throw new Error();
            if (newPort !== oldPort) { location.href = base + '/reglages#conf'; return; }
            $('cfsave').disabled = false; say('cfsavemsg', tr('Serveur redémarré avec la nouvelle configuration.'));
            loadConf(); status();
          }).catch(function () {
            if (++tries < 30) return wait();
            $('cfsave').disabled = false;
            say('cfsavemsg', tr('Le serveur ne répond plus. Sur le serveur : journalctl -u luciole -n 30'), true);
          });
        }, 1500);
      })();
    }).catch(function (e) { $('cfsave').disabled = false; say('cfsavemsg', tr('Erreur : {m}', { m: e.message }), true); });
  };

  /* Lecture : réglages de ce navigateur (lecteur et relais), lus par webplayer.js */
  function loadPlay() {
    function get(k, d) { try { var v = JSON.parse(localStorage.getItem('luciole.web.' + k)); return v == null ? d : v; } catch (e) { return d; } }
    [['wplayer', 'player', 'html5'], ['wrelay', 'relay', 'auto']].forEach(function (x) {
      var cur = get(x[1], x[2]);
      Array.prototype.forEach.call(document.querySelectorAll('input[name="' + x[0] + '"]'), function (r) {
        r.checked = r.value === cur;
        r.onchange = function () {
          try { localStorage.setItem('luciole.web.' + x[1], JSON.stringify(r.value)); } catch (e) { /* navigation privée */ }
          say('wpsaved', tr('Enregistré pour ce navigateur.'));
        };
      });
    });
    return Promise.resolve();
  }
  var LOAD = {
    play: loadPlay, stock: loadStock,
    subs: loadSubs, lib: loadLib,
    bq: function () { return loadBouquets(true); },
    chans: function () { return fillCatSelect('ccat').then(loadChans); },
    items: function () { return fillCatSelect('icat', iKind).then(loadItems); },
    medias: function () { return loadMedias().then(loadMediaItems).then(loadPick); },
    tv: loadTv,
    names: loadRules, guide: loadGuide, cats: loadCats, conf: loadConf,
    iptv: function () {
      var k = edKind;
      return Promise.all([loadBouquets(true), loadCats(), loadGuide(), loadRules(),
        k === 'live' ? fillCatSelect('ccat').then(loadChans) : fillCatSelect('icat', iKind).then(loadItems)]);
    },
    biblio: function () { return Promise.all([loadLib(), loadMedias().then(loadMediaItems).then(loadPick)]); }
  };

  /* ================= REMIX : les deux éditeurs =================
     Les blocs des anciennes sections sont déplacés dans une seule fenêtre ; ils gardent leurs identifiants,
     donc toutes les fonctions d'édition restent les mêmes. Seule la présentation change. */
  var edKind = 'live', edCat = null;
  function moveIn(dest, src, skip) {
    Array.prototype.slice.call(src.children).forEach(function (n) {
      if (skip && n.matches(skip)) return;
      $(dest).appendChild(n);
    });
  }
  (function assemble() {
    var bqP = document.querySelectorAll('#t-bq .panel'), libP = document.querySelectorAll('#t-lib .panel');
    var mP = document.querySelectorAll('#t-medias .cols .panel'), gP = document.querySelectorAll('#t-guide .panel');
    moveIn('ed-bq', bqP[0], 'h2, .tabs, .help');
    moveIn('ed-cats', $('t-cats'), '.tabs, .help');
    $('ed-lock').appendChild($('lockbox'));
    moveIn('ed-mid-bq', bqP[1]);
    moveIn('ed-mid-live', $('t-chans'));
    moveIn('ed-mid-items', $('t-items'), '.tabs');
    moveIn('ed-src', gP[0], 'h2');
    moveIn('ed-map', gP[1], 'h2');
    moveIn('ed-names', $('t-names'));
    moveIn('bi-cats', libP[0], 'h2, .help');
    moveIn('bi-lib', libP[1]);
    moveIn('bi-roots', mP[0], 'h2');
    moveIn('bi-files', mP[1]);
    $('bi-pick').appendChild($('mpick'));
  })();
  function click(sel) { var b = document.querySelector(sel); if (b) b.click(); }
  function edMid(view, title) {
    $('ed-mid-bq').hidden = view !== 'bq';
    $('ed-mid-live').hidden = view !== 'cat' || edKind !== 'live';
    $('ed-mid-items').hidden = view !== 'cat' || edKind === 'live';
    if (title) $('ed-mid-h').textContent = title;
    $('ed-all').classList.toggle('on', view === 'cat' && !edCat);
  }
  Array.prototype.forEach.call(document.querySelectorAll('[data-ek]'), function (b) {
    b.onclick = function () {
      edKind = b.getAttribute('data-ek'); edCat = null;
      Array.prototype.forEach.call(document.querySelectorAll('[data-ek]'), function (x) { x.setAttribute('aria-selected', x === b); });
      click('[data-bqk="' + edKind + '"]'); click('[data-kind="' + edKind + '"]'); click('[data-prev="' + edKind + '"]');
      if (edKind !== 'live') click('[data-ikind="' + edKind + '"]');
      else { $('ccat').value = 'all'; loadChans(); }
      $('ed-d-map').hidden = edKind !== 'live'; $('ed-d-src').hidden = edKind !== 'live';
      edMid('cat', tr('Tout le catalogue'));
    };
  });
  $('ed-all').onclick = function () {
    edCat = null;
    if (edKind === 'live') { $('ccat').value = 'all'; loadChans(); } else { $('icat').value = 'all'; loadItems(); }
    edMid('cat', tr('Tout le catalogue'));
  };
  window.edShowCat = function (c) {
    edCat = c.id;
    var sel = edKind === 'live' ? 'ccat' : 'icat';
    fillCatSelect(sel, edKind).then(function () {
      $(sel).value = c.id;
      return edKind === 'live' ? loadChans() : loadItems();
    });
    edMid('cat', c.name);
  };
  // un bouquet à moi choisi à gauche : son contenu au milieu
  $('bqlist').addEventListener('click', function (e) {
    if (e.target.closest('.name')) setTimeout(function () { edMid('bq', tr('Mon bouquet : {n}', { n: $('bq-title').textContent })); }, 0);
  });
  $('bq-new').addEventListener('click', function () { edMid('bq'); });

  /* Bibliothèque : Films / Séries pour tous les blocs, et la vue du milieu */
  function biView(v) {
    ['lib', 'pick', 'files'].forEach(function (x) { $('bi-' + x).hidden = x !== v; });
    Array.prototype.forEach.call(document.querySelectorAll('[data-bv]'), function (x) { x.classList.toggle('on', x.getAttribute('data-bv') === v); });
  }
  Array.prototype.forEach.call(document.querySelectorAll('[data-bv]'), function (b) { b.onclick = function () { biView(b.getAttribute('data-bv')); }; });
  $('libcats').addEventListener('click', function (e) { if (e.target.closest('button')) biView('lib'); });
  $('mroots').addEventListener('click', function () { biView('files'); });
  Array.prototype.forEach.call(document.querySelectorAll('[data-bk]'), function (b) {
    b.onclick = function () {
      var k = b.getAttribute('data-bk');
      Array.prototype.forEach.call(document.querySelectorAll('[data-bk]'), function (x) { x.setAttribute('aria-selected', x === b); });
      click('[data-lk="' + k + '"]'); click('[data-pk="' + k + '"]'); click('[data-mk="' + (k === 'movie' ? 'movie' : 'episode') + '"]');
    };
  });
  document.querySelectorAll('[data-tab]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-tab]').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
      tab = b.dataset.tab;
      // remix : titre de la section et adresse, pour les liens de la barre d'icônes
      $('set-title').textContent = b.querySelector('span') ? b.querySelector('span').textContent : b.textContent;
      $('set-sub').textContent = tr(b.getAttribute('data-sub') || '');
      if (location.hash.replace('#', '') !== tab) history.replaceState(null, '', '#' + tab);
      window.scrollTo(0, 0);
      ['subs', 'lib', 'bq', 'chans', 'items', 'medias', 'tv', 'names', 'guide', 'cats', 'conf', 'play', 'stock', 'iptv', 'biblio'].forEach(function (t) { $('t-' + t).hidden = t !== tab; });
      LOAD[tab]();
    };
  });
  var ct; $('cq').oninput = function () { clearTimeout(ct); ct = setTimeout(loadChans, 300); };
  $('ccat').onchange = loadChans;

  function status() {
    api('GET', '/api/status').then(function (s) {
      var d = s.catalog_sync ? when(s.catalog_sync) : tr('jamais');
      $('status').textContent = (s.syncing ? tr('Synchronisation en cours… ') : tr('Dernière synchronisation : {d}', { d: d })) +
        ' · ' + tr('{l} chaînes, {v} films, {s} séries', { l: s.counts.live, v: s.counts.vod, s: s.counts.series });
      if (s.syncing) setTimeout(function () { status(); if (LOAD[tab]) LOAD[tab](); }, 4000);
    }).catch(function () {});
  }
  $('sync').onclick = function () { api('POST', '/api/sync', {}).then(status); };

  /* ---------- affiches TMDB (s'applique tout de suite, sans redémarrer) ---------- */
  var postT = null;
  function showPosters(d) {
    $('cf-posters').checked = d.enabled;
    var st = !d.tmdb ? tr('Il faut une clé TMDB.')
      : !d.enabled ? tr('Les affiches des fournisseurs sont utilisées.')
      : tr('{f} affiches TMDB sur {t} titres · {p} % du catalogue parcouru{r}', { f: d.found, t: d.total, p: d.total ? Math.floor(d.tried * 100 / d.total) : 0,
                                                         r: d.running ? tr(' · recherche en cours, nouveautés d’abord') : '' });
    if (d.enabled && d.error) st += ' · ' + tr('dernière erreur : {m}', { m: d.error });
    $('cf-posters-st').textContent = st;
    clearTimeout(postT);
    if (d.running && !$('t-conf').hidden) postT = setTimeout(loadPosters, 5000);
  }
  function loadPosters() { return api('GET', '/api/posters').then(showPosters).catch(function () {}); }
  // bouquets surveillés pour l'accueil (remix 88)
  function showHomePrefs(h) {
    $('cf-homelang').value = h.lang;
    fillLiveStart(h.live_start || 'cats');
    ['vod', 'series'].forEach(function (kind) {
      var box = $('hb-' + kind); box.textContent = '';
      var list = (h.choices || {})[kind] || [], chosen = (h.bouquets || {})[kind] || [];
      if (!list.length) { box.append(mk('small', '', tr('Aucun bouquet'))); return; }
      list.forEach(function (b) {
        var l = mk('label'), c = mk('input'); c.type = 'checkbox'; c.value = b.id;
        c.checked = chosen.indexOf(b.id) > -1;
        l.append(c, mk('span', '', b.name), mk('small', '', b.count + (b.vost ? ' · VOST' : '') + (!chosen.length && b.auto ? ' · ' + tr('automatique') : '')));
        c.onchange = function () {
          var ids = [].map.call(box.querySelectorAll('input:checked'), function (x) { return +x.value; });
          var body = { bouquets: {} }; body.bouquets[kind] = ids;
          api('POST', '/api/home/prefs', body).then(function (r) {
            showHomePrefs(r); say('hb-msg', tr('Enregistré : l’accueil se met à jour à son prochain affichage.'));
          }).catch(fail('hb-msg'));
        };
        box.append(l);
      });
    });
  }

  // remix 116 : bouquet par défaut du Direct, choisi sur le serveur
  function fillLiveStart(v) {
    var sel = $('cf-livestart');
    api('GET', '/api/categories?kind=live').then(function (cats) {
      sel.textContent = '';
      var opts = [['cats', tr('La liste des catégories')], ['last', tr('La dernière utilisée')], ['fav', tr('Favoris')],
        ['all', tr('Toutes les chaînes')], ['replay', tr('Avec replay')]];
      var own = (cats || []).filter(function (c) { return c.own; }), prov = (cats || []).filter(function (c) { return !c.own && !c.hidden; });
      opts.forEach(function (o) { var x = mk('option', '', o[1]); x.value = o[0]; sel.append(x); });
      [[tr('Mes bouquets'), own], [tr('Bouquets des fournisseurs'), prov]].forEach(function (g) {
        if (!g[1].length) return;
        var og = document.createElement('optgroup'); og.label = g[0];
        g[1].forEach(function (c) { var x = mk('option', '', c.name); x.value = String(c.id); og.append(x); });
        sel.append(og);
      });
      if (![].some.call(sel.options, function (o) { return o.value === v; })) {
        var x = mk('option', '', tr('(bouquet supprimé)')); x.value = v; sel.append(x);
      }
      sel.value = v;
    }).catch(function () {});
  }
  $('cf-livestart').onchange = function () {
    api('POST', '/api/home/prefs', { live_start: this.value }).then(function () {
      say('hb-msg', tr('Enregistré : les appareils l’utilisent à la prochaine ouverture du Direct.'));
    }).catch(fail('hb-msg'));
  };
  $('cf-homelang').onchange = function () {
    api('POST', '/api/home/prefs', { lang: this.value }).catch(fail('cf-posters-st'));
  };
  $('cf-posters').onchange = function () {
    api('POST', '/api/posters', { enabled: this.checked }).then(showPosters).catch(fail('cf-posters-st'));
  };

  /* ---------- thème et langue de la page (indépendants de ceux du téléviseur) ---------- */
  $('pref-theme').value = (document.documentElement.className.match(/theme-(\w+)/) || [0, 'luciole'])[1];
  if (!$('pref-theme').value) $('pref-theme').value = 'luciole';
  $('pref-theme').onchange = function () {
    var t = this.value;
    document.documentElement.className = 'theme-' + t;
    try { localStorage.setItem('luciole.web.theme', JSON.stringify(t)); } catch (e) { /* navigation privée */ }
  };
  $('pref-lang').value = LANG;
  $('pref-lang').onchange = function () {
    try { localStorage.setItem('luciole.web.lang', JSON.stringify(this.value)); } catch (e) { /* navigation privée */ }
    location.reload();
  };

  translatePage();

  /* remix 107 : l'éditeur IPTV et celui de la bibliothèque ont leur propre page ; la configuration les ouvre */
  function editorUrl(path) { return path + (token ? '?token=' + encodeURIComponent(token) : ''); }
  Array.prototype.forEach.call(document.querySelectorAll('[data-open]'), function (b) {
    b.onclick = function () {
      var path = b.getAttribute('data-open');
      // dans une fenêtre « application » (Luciole sous Windows, Edge ou Chrome en mode application) : l'éditeur
      // s'ouvre lui aussi dans sa propre fenêtre, pas dans un onglet du navigateur ordinaire
      var appMode = window.locationbar && window.locationbar.visible === false;
      var w = window.open(editorUrl(path), 'luciole' + path.replace(/\//g, '-'),
        appMode ? 'popup=yes,width=' + Math.min(screen.availWidth || 1600, 1680) + ',height=' + Math.min(screen.availHeight || 1000, 1050) : undefined);
      if (w) w.focus(); else location.href = editorUrl(path);
    };
  });
  // une partie de la configuration affichée dans un éditeur (cadre intégré) : guide, noms, code parental, dossiers
  var EMBED = new URLSearchParams(location.search).get('embed');
  if (EMBED) {
    var done = function () { try { parent.postMessage({ luciole: 'embed-done', what: EMBED }, location.origin); } catch (e) { /* */ } };
    if (/^(fusion|manual|numreset)$/.test(EMBED)) {
      // une seule boîte de dialogue, puis l'éditeur reprend la main
      var watch = function () {
        Array.prototype.forEach.call(document.querySelectorAll('dialog'), function (d) {
          d.addEventListener('close', function () {
            setTimeout(function () { if (!document.querySelector('dialog[open]')) done(); }, 60);
          });
        });
      };
      watch();
      var prm = new URLSearchParams(location.search);
      if (EMBED === 'fusion') {
        bqKind = prm.get('kind') || 'live';
        var bid = Number(prm.get('bq')) || 0;
        api('GET', '/api/bouquets?kind=' + bqKind).then(function (d) {
          bqs = d.bouquets;
          followDialog(bid ? bqs.filter(function (b) { return b.bouquet === bid; })[0] || null : null);
        }).catch(done);
      } else if (EMBED === 'manual') { $('man-add').click(); }
      else { $('num-reset').click(); }
      return;
    }
    var host = mk('section'); host.id = 't-embed';
    document.querySelector('main').append(host);
    var head = function (t) { host.append(mk('div', 'emb-h', tr(t))); };
    if (EMBED === 'guide') {
      head('Association au guide'); host.append($('ed-map'));
      head('Sources du guide'); host.append($('ed-src'));
      loadGuide(); if (typeof loadMapping === 'function') loadMapping();
    } else if (EMBED === 'names') {
      host.append($('ed-names')); loadRules();
    } else if (EMBED === 'lock') {
      host.append($('lockbox')); loadLock();
    } else if (EMBED === 'dossiers') {
      head('Dossiers de films et de séries'); host.append($('bi-roots'));
      head('Fichiers et vérifications'); host.append($('bi-files')); $('bi-files').hidden = false;
      loadMedias().then(loadMediaItems);
    }
    return;
  }
  // remix 111 : les sources XMLTV du guide aussi dans la configuration (page Abonnements), pas seulement dans
  // l'éditeur IPTV (onglet Guide TV)
  (function () {
    var box = mk('div', 'panel'); box.style.marginTop = '22px';
    box.append(mk('h2', '', tr('Guide des programmes (XMLTV)')), $('ed-src'));
    $('t-subs').append(box);
    var was = LOAD.subs;
    LOAD.subs = function () { loadGuide(); return was.apply(this, arguments); };
  })();
  // les anciennes adresses des deux éditeurs mènent à leur page
  var wantEd = location.hash.replace('#', '');
  if (/^(iptv|bq|chans|items|names|guide|cats)$/.test(wantEd)) { location.replace(editorUrl('/editeur')); return; }
  if (/^(biblio|lib|medias)$/.test(wantEd)) { location.replace(editorUrl('/editeur/bibliotheque')); return; }
  // la page d'accueil envoie directement vers une section : reglages#lib, reglages#tv…
  var OLD = { lib: 'biblio', items: 'iptv', medias: 'biblio', bq: 'iptv', chans: 'iptv', names: 'iptv', guide: 'iptv', cats: 'iptv' };
  var want = location.hash.replace('#', '');
  if (OLD[want]) { want = OLD[want]; history.replaceState(null, '', '#' + want); }
  var btn = want && document.querySelector('[data-tab="' + want + '"]');
  if (btn) btn.click(); else LOAD.subs();
  // la barre d'icônes change seulement l'ancre (#lib, #chans…) : on ouvre la section demandée
  window.addEventListener('hashchange', function () {
    var b = document.querySelector('[data-tab="' + location.hash.replace('#', '') + '"]');
    if (b && b.getAttribute('aria-selected') !== 'true') b.click();
  });
  // recherche dans les paramètres : on ne garde que les sections dont le nom ou la description correspond
  $('gq').oninput = function () {
    var q = this.value.trim().toLowerCase();
    Array.prototype.forEach.call(document.querySelectorAll('.setnav [data-tab]'), function (b) {
      var txt = (b.textContent + ' ' + tr(b.getAttribute('data-sub') || '')).toLowerCase();
      b.hidden = !!q && txt.indexOf(q) < 0;
    });
  };
  $('gq').onkeydown = function (e) {
    if (e.key !== 'Enter') return;
    var b = document.querySelector('.setnav [data-tab]:not([hidden])');
    if (b) { b.click(); this.blur(); }
  };
  status();
})();
