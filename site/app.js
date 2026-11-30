(function () {
  'use strict';

  var CATS = { all: 'All', top: 'Top', world: 'World', politics: 'Politics', business: 'Business', tech: 'Tech',
    science: 'Science', health: 'Health', sports: 'Sports', entertainment: 'Entertainment', factcheck: 'Fact-check' };
  var PAGE = 40;
  var STALE_HOURS = 3;

  // ---------- pure helpers (also exported for tests) ----------
  function timeAgo(iso, now) {
    var s = Math.max(0, (now - Date.parse(iso)) / 1000);
    if (s < 60) return 'just now';
    var m = Math.floor(s / 60);
    if (m < 60) return m + 'm ago';
    var h = Math.floor(m / 60);
    if (h < 24) return h + 'h ago';
    return Math.floor(h / 24) + 'd ago';
  }

  function filterItems(items, o) {
    var needle = (o.q || '').trim().toLowerCase();
    var muted = o.muted || [];
    return items.filter(function (it) {
      if (o.scope && it.scope !== o.scope) return false;
      if (o.lang && o.lang !== 'all' && it.lang !== o.lang) return false;
      if (muted.indexOf(it.source) !== -1) return false;
      var factOnly = it.cats.length === 1 && it.cats[0] === 'factcheck';
      if (o.cat === 'all') { if (factOnly) return false; }
      else if (o.cat === 'top') { if (it.cats.indexOf('top') === -1) return false; }
      else if (o.cat && it.cats.indexOf(o.cat) === -1) return false;
      if (needle && (it.title + ' ' + it.summary + ' ' + it.source).toLowerCase().indexOf(needle) === -1) return false;
      return true;
    });
  }

  // items are newest first; returns groups newest first. lead = newest item of the cluster.
  function groupClusters(items) {
    var map = {}, order = [];
    items.forEach(function (it) {
      var k = it.cl || it.id;
      if (!map[k]) { map[k] = { items: [] }; order.push(k); }
      map[k].items.push(it);
    });
    return order.map(function (k) {
      var g = map[k], seen = {}, srcs = [];
      g.items.forEach(function (i) { if (!seen[i.source]) { seen[i.source] = 1; srcs.push(i.source); } });
      g.lead = g.items[0];
      g.sources = srcs;
      return g;
    }).sort(function (a, b) { return a.lead.published < b.lead.published ? 1 : -1; });
  }

  function developing(groups, now) {
    var best = null;
    groups.forEach(function (g) {
      if (g.sources.length >= 3 && now - Date.parse(g.lead.published) < 120 * 60000) {
        if (!best || g.sources.length > best.sources.length) best = g;
      }
    });
    return best;
  }

  function safeUrl(u) { return /^https?:\/\//i.test(u || '') ? u : '#'; }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { timeAgo: timeAgo, filterItems: filterItems, groupClusters: groupClusters, developing: developing, safeUrl: safeUrl };
  }
  if (typeof document === 'undefined') return;

  // ---------- storage ----------
  var store = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode etc. */ } }
  };

  var state = {
    data: null, scope: 'international', cat: 'all', q: '', shown: PAGE,
    saved: store.get('saved', []),
    muted: store.get('muted', []),
    prefs: Object.assign({ lang: 'all', images: true, theme: 'auto' }, store.get('prefs', {})),
    lastVisit: store.get('lastVisit', 0), offline: false
  };

  var $ = function (id) { return document.getElementById(id); };
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  // ---------- data ----------
  function load(manual) {
    var url = 'data/news.json?t=' + Math.floor(Date.now() / 60000);
    return fetch(url, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (d) {
      state.data = d; state.offline = false; render();
    }).catch(function () {
      state.offline = true;
      if (!state.data) { showEmpty('Could not load news and nothing is saved on this device yet. Check your connection.'); }
      else { render(); }
    }).then(function () { if (manual) $('btn-refresh').blur(); });
  }

  // ---------- render ----------
  function scopeLabel(s) {
    if (s === 'saved') return 'Saved';
    if (s === 'international') return 'International';
    var c = state.data && state.data.items.filter(function (i) { return i.scope === 'national' && i.country; })[0];
    return c ? ({ IN: 'India' }[c.country] || c.country) : 'National';
  }

  function renderScopes() {
    var nav = $('scopes'); nav.textContent = '';
    ['international', 'national', 'saved'].forEach(function (s) {
      var b = el('button', '', scopeLabel(s) + (s === 'saved' && state.saved.length ? ' (' + state.saved.length + ')' : ''));
      b.setAttribute('role', 'tab');
      b.setAttribute('aria-selected', String(state.scope === s));
      b.addEventListener('click', function () { state.scope = s; state.cat = 'all'; state.shown = PAGE; render(); window.scrollTo(0, 0); });
      nav.appendChild(b);
    });
  }

  function renderChips(scopeItems) {
    var nav = $('chips'); nav.textContent = '';
    if (state.scope === 'saved') return;
    var present = {};
    scopeItems.forEach(function (i) { i.cats.forEach(function (c) { present[c] = 1; }); });
    Object.keys(CATS).forEach(function (c) {
      if (c !== 'all' && !present[c]) return;
      var b = el('button', '', CATS[c]);
      b.setAttribute('aria-pressed', String(state.cat === c));
      b.addEventListener('click', function () { state.cat = c; state.shown = PAGE; render(); });
      nav.appendChild(b);
    });
  }

  function renderStatus(now) {
    var s = $('status'), d = state.data;
    s.className = 'status'; s.textContent = '';
    if (!d) return;
    var ageH = (now - Date.parse(d.generated)) / 3600000;
    var cls = ageH > STALE_HOURS ? 'bad' : (d.feeds_ok < d.feeds_total ? 'warn' : '');
    if (cls) s.classList.add(cls);
    s.appendChild(el('span', 'dot'));
    s.appendChild(document.createTextNode('Updated ' + timeAgo(d.generated, now) + ' · ' + d.feeds_ok + '/' + d.feeds_total + ' sources' + (state.offline ? ' · offline' : '')));
    var a = $('alert');
    if (ageH > STALE_HOURS) {
      a.hidden = false;
      a.textContent = 'The news file is ' + Math.round(ageH) + ' hours old. Either you are offline or the updater stopped. Open the repository on GitHub, go to Actions, and re-enable the workflow if it is paused.';
    } else { a.hidden = true; }
  }

  function card(g, now, isSaved) {
    var it = g.lead;
    var withImg = state.prefs.images && it.img;
    var c = el('article', 'card' + (withImg ? ' hasimg' : ''));

    var meta = el('div', 'meta');
    var src = el('button', 'src', it.source);
    src.title = 'Mute ' + it.source;
    src.addEventListener('click', function () {
      if (confirm('Mute ' + it.source + '? You can unmute in Settings.')) {
        state.muted.push(it.source); store.set('muted', state.muted); render();
      }
    });
    meta.appendChild(src);
    if (it.type) meta.appendChild(el('span', 'badge ' + it.type.replace(/\s+/g, '-'), it.type));
    meta.appendChild(el('span', '', timeAgo(it.published, now)));
    if (state.lastVisit && Date.parse(it.published) > state.lastVisit) { var nd = el('span', 'newdot'); nd.title = 'New since your last visit'; meta.appendChild(nd); }
    c.appendChild(meta);

    var body = el('div', 'body');
    var a = el('a', 'title', it.title);
    a.href = safeUrl(it.link); a.target = '_blank'; a.rel = 'noopener noreferrer';
    body.appendChild(a);
    if (it.summary) body.appendChild(el('p', 'sum', it.summary));
    c.appendChild(body);

    if (withImg) {
      var img = el('img', 'thumb');
      img.loading = 'lazy'; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.src = it.img;
      img.addEventListener('error', function () { img.remove(); c.classList.remove('hasimg'); });
      c.appendChild(img);
    }

    var row = el('div', 'row');
    var also = null, list = null;
    if (g.sources.length > 1) {
      also = el('button', 'also', 'Also reported by ' + (g.sources.length - 1) + ' more ▾');
      also.setAttribute('aria-expanded', 'false');
      list = el('ul', 'alsolist'); list.hidden = true;
      g.items.forEach(function (i) {
        var li = el('li');
        li.appendChild(el('b', '', i.source + ' '));
        var la = el('a', '', i.title); la.href = safeUrl(i.link); la.target = '_blank'; la.rel = 'noopener noreferrer';
        li.appendChild(la);
        li.appendChild(document.createTextNode(' · ' + timeAgo(i.published, now)));
        list.appendChild(li);
      });
      also.addEventListener('click', function () {
        list.hidden = !list.hidden; also.setAttribute('aria-expanded', String(!list.hidden));
      });
      row.appendChild(also);
    } else { row.appendChild(el('span')); }

    var isOn = state.saved.some(function (s) { return s.id === it.id; });
    var save = el('button', 'save', isOn ? '★' : '☆');
    save.setAttribute('aria-label', isOn ? 'Remove from saved' : 'Save');
    save.setAttribute('aria-pressed', String(isOn));
    save.addEventListener('click', function () {
      if (isOn) state.saved = state.saved.filter(function (s) { return s.id !== it.id; });
      else state.saved.unshift(it);
      state.saved = state.saved.slice(0, 200);
      store.set('saved', state.saved); render();
    });
    row.appendChild(save);
    c.appendChild(row);
    if (list) c.appendChild(list);
    return c;
  }

  function showEmpty(msg) {
    var e = $('empty'); e.hidden = false; e.textContent = msg;
  }

  function render() {
    var now = Date.now();
    applyTheme();
    renderScopes();
    renderStatus(now);
    var list = $('list'); list.textContent = '';
    $('empty').hidden = true; $('more').hidden = true;
    $('developing').hidden = true; $('newpill').hidden = true;
    if (!state.data && state.scope !== 'saved') { return; }

    var scopeItems = state.data ? filterItems(state.data.items, { scope: state.scope, lang: state.prefs.lang, muted: state.muted }) : [];
    renderChips(scopeItems);

    var groups;
    if (state.scope === 'saved') {
      var q = state.q.trim().toLowerCase();
      groups = state.saved.filter(function (i) { return !q || (i.title + ' ' + i.summary + ' ' + i.source).toLowerCase().indexOf(q) !== -1; })
        .map(function (i) { return { lead: i, items: [i], sources: [i.source] }; });
    } else {
      var items = filterItems(state.data.items, { scope: state.scope, cat: state.cat, q: state.q, lang: state.prefs.lang, muted: state.muted });
      groups = groupClusters(items);
      if (state.cat === 'all' && !state.q) {
        var dv = developing(groups, now);
        if (dv) {
          var d = $('developing'); d.hidden = false; d.textContent = '';
          d.appendChild(el('small', '', 'Developing · ' + dv.sources.length + ' sources'));
          d.appendChild(el('span', '', dv.lead.title));
          d.href = safeUrl(dv.lead.link);
        }
      }
      if (state.lastVisit) {
        var fresh = groups.filter(function (g) { return Date.parse(g.lead.published) > state.lastVisit; }).length;
        if (fresh) { var p = $('newpill'); p.hidden = false; p.textContent = fresh + ' new since your last visit'; }
      }
    }

    if (!groups.length) {
      showEmpty(state.scope === 'saved' ? 'Nothing saved yet. Tap the star on a story.' : 'No stories match.');
      return;
    }
    groups.slice(0, state.shown).forEach(function (g) { list.appendChild(card(g, now)); });
    if (groups.length > state.shown) { $('more').hidden = false; }
  }

  function applyTheme() {
    var r = document.documentElement;
    if (state.prefs.theme === 'auto') r.removeAttribute('data-theme'); else r.setAttribute('data-theme', state.prefs.theme);
  }

  // ---------- dialogs ----------
  function openDialog(d) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); }

  function openSettings() {
    $('set-lang').value = state.prefs.lang;
    $('set-theme').value = state.prefs.theme;
    $('set-images').checked = !!state.prefs.images;
    $('set-muted-clear').checked = false;
    $('muted-list').textContent = state.muted.length ? 'Muted: ' + state.muted.join(', ') : 'No sources muted.';
    openDialog($('dlg-settings'));
  }

  function openStatus() {
    var d = state.data; if (!d) return;
    var now = Date.now();
    $('status-summary').textContent = 'Generated ' + timeAgo(d.generated, now) + '. Stories are kept for ' + d.retain_hours + ' hours. A failing source keeps its older stories until they expire.';
    var ul = $('status-list'); ul.textContent = '';
    d.sources.slice().sort(function (a, b) { return a.ok - b.ok; }).forEach(function (s) {
      var li = el('li');
      var left = el('div'); left.appendChild(el('span', '', s.name + ' · ' + (CATS[s.category] || s.category)));
      if (!s.ok) left.appendChild(el('small', '', (s.error || 'failed') + (s.last_ok ? ' · last worked ' + timeAgo(s.last_ok, now) : ' · never worked')));
      li.appendChild(left);
      li.appendChild(el('span', s.ok ? 'ok' : 'fail', s.ok ? s.count + ' items' : 'failing'));
      ul.appendChild(li);
    });
    openDialog($('dlg-status'));
  }

  // ---------- events ----------
  function wire() {
    $('btn-refresh').addEventListener('click', function () { load(true); });
    $('btn-settings').addEventListener('click', openSettings);
    $('status').addEventListener('click', openStatus);
    $('more').addEventListener('click', function () { state.shown += PAGE; render(); });
    $('btn-search').addEventListener('click', function () {
      var row = $('searchrow'); row.hidden = !row.hidden;
      $('btn-search').setAttribute('aria-expanded', String(!row.hidden));
      if (!row.hidden) $('q').focus(); else { $('q').value = ''; state.q = ''; render(); }
    });
    var t = null;
    $('q').addEventListener('input', function (e) {
      clearTimeout(t); t = setTimeout(function () { state.q = e.target.value; state.shown = PAGE; render(); }, 150);
    });
    $('dlg-settings').addEventListener('close', function () {
      state.prefs.lang = $('set-lang').value;
      state.prefs.theme = $('set-theme').value;
      state.prefs.images = $('set-images').checked;
      if ($('set-muted-clear').checked) { state.muted = []; store.set('muted', []); }
      store.set('prefs', state.prefs); render();
    });
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') { store.set('lastVisit', Date.now()); }
      else { load(); }
    });
    window.addEventListener('pagehide', function () { store.set('lastVisit', Date.now()); });
    window.addEventListener('online', function () { load(); });
    setInterval(function () { if (document.visibilityState === 'visible') load(); }, 5 * 60000);
  }

  wire();
  render();
  load();
  if ('serviceWorker' in navigator) { navigator.serviceWorker.register('sw.js').catch(function () { /* app still works online */ }); }
})();
