(function () {
  'use strict';

  var CATS = { all: 'All', top: 'Top stories', world: 'World', politics: 'Politics', business: 'Business', tech: 'Tech',
    science: 'Science', health: 'Health', sports: 'Sports', entertainment: 'Culture', factcheck: 'Fact-check' };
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

  // Hindi stories carry title_en / summary_en (made in the update job). Show them unless the reader asked for the original.
  function isTr(it, orig) { return it.lang === 'hi' && !!it.title_en && !orig; }
  function shownTitle(it, orig) { return isTr(it, orig) ? it.title_en : it.title; }
  function shownSummary(it, orig) { return isTr(it, orig) && it.summary_en ? it.summary_en : it.summary; }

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
      if (needle && (it.title + ' ' + it.summary + ' ' + (it.title_en || '') + ' ' + (it.summary_en || '') + ' ' + it.source).toLowerCase().indexOf(needle) === -1) return false;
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

  // Fresher stories outrank bigger-but-older ones, so the lead panel moves as the news does.
  function heat(g, now) {
    var ageH = Math.max(0, (now - Date.parse(g.lead.published)) / 3600000);
    return g.sources.length / (1 + ageH);
  }

  function developing(groups, now) {
    var best = null;
    groups.forEach(function (g) {
      if (g.sources.length >= 3 && now - Date.parse(g.lead.published) < 90 * 60000) {
        if (!best || heat(g, now) > heat(best, now)) best = g;
      }
    });
    return best;
  }

  // The lead panel: a developing story if there is one, otherwise the hottest story from the last 6 hours.
  function pickHero(groups, now) {
    var dev = developing(groups, now);
    if (dev) return { group: dev, kind: 'developing' };
    var best = null;
    groups.forEach(function (g) {
      if (g.sources.length >= 2 && now - Date.parse(g.lead.published) < 6 * 3600000) {
        if (!best || heat(g, now) > heat(best, now)) best = g;
      }
    });
    return best ? { group: best, kind: 'covered' } : null;
  }

  function startOfDay(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); }
  function dayKey(iso) { var d = new Date(iso); return d.getFullYear() + '-' + d.getMonth() + '-' + d.getDate(); }
  function dayLabel(iso, now) {
    var d = new Date(iso), diff = Math.round((startOfDay(new Date(now)) - startOfDay(d)) / 86400000);
    if (diff <= 0) return 'Today';
    if (diff === 1) return 'Yesterday';
    return d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
  }
  function clock(iso) { return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }); }

  // flat list of {type:'day',label} and {type:'row',group,first,last}
  function buildTimeline(groups, now) {
    var out = [], cur = null, prev = null;
    groups.forEach(function (g) {
      var k = dayKey(g.lead.published);
      if (k !== cur) {
        if (prev) prev.last = true;
        out.push({ type: 'day', label: dayLabel(g.lead.published, now) });
        cur = k; prev = null;
      }
      var e = { type: 'row', group: g, first: !prev, last: false };
      out.push(e); prev = e;
    });
    if (prev) prev.last = true;
    return out;
  }

  function monogram(name) {
    var base = String(name).replace(/\(.*?\)/g, '').trim();
    var words = base.split(/\s+/).filter(function (w) { return w && !/^(the|of|and)$/i.test(w); });
    if (!words.length) return '?';
    if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  // outlets that share a first word (BBC News, BBC Sport) share a colour
  function hueClass(name) {
    var w = String(name).replace(/\(.*?\)/g, '').trim().split(/\s+/)[0].toLowerCase(), h = 0;
    for (var i = 0; i < w.length; i++) h = (h * 31 + w.charCodeAt(i)) >>> 0;
    return 'h' + (h % 12);
  }

  function safeUrl(u) { return /^https?:\/\//i.test(u || '') ? u : '#'; }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { timeAgo: timeAgo, filterItems: filterItems, groupClusters: groupClusters, developing: developing,
      pickHero: pickHero, buildTimeline: buildTimeline, dayLabel: dayLabel, clock: clock, monogram: monogram, hueClass: hueClass, safeUrl: safeUrl };
  }
  if (typeof document === 'undefined') return;

  // ---------- storage ----------
  var store = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode etc. */ } }
  };

  var state = {
    data: null, scope: 'international', cat: 'all', q: '', shown: PAGE, failed: false, intro: true,
    saved: store.get('saved', []),
    muted: store.get('muted', []),
    prefs: Object.assign({ lang: 'all', images: true, theme: 'auto', hiOriginal: false, palette: 'tide', text: 'm' }, store.get('prefs', {})),
    lastVisit: store.get('lastVisit', 0), offline: false
  };

  var $ = function (id) { return document.getElementById(id); };
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  // ---------- icons (built with the DOM, no innerHTML) ----------
  var SVGNS = 'http://www.w3.org/2000/svg';
  var ICON = {
    globe: [['circle', { cx: 12, cy: 12, r: 9 }], ['ellipse', { cx: 12, cy: 12, rx: 4, ry: 9 }], ['path', { d: 'M3 12h18' }]],
    pin: [['path', { d: 'M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11z' }], ['circle', { cx: 12, cy: 10, r: 2.5 }]],
    bookmark: [['path', { d: 'M7 4h10v16l-5-3.5L7 20V4z' }]],
    chev: [['path', { d: 'M6 9l6 6 6-6' }]],
    share: [['path', { d: 'M12 15V4' }], ['path', { d: 'M8 8l4-4 4 4' }], ['path', { d: 'M5 12v7a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-7' }]]
  };
  function icon(name, cls) {
    var s = document.createElementNS(SVGNS, 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    if (cls) s.setAttribute('class', cls);
    ICON[name].forEach(function (sh) {
      var n = document.createElementNS(SVGNS, sh[0]);
      Object.keys(sh[1]).forEach(function (k) { n.setAttribute(k, sh[1][k]); });
      s.appendChild(n);
    });
    return s;
  }

  // ---------- data ----------
  function load(manual) {
    var stamp = Math.floor(Date.now() / 60000);
    // a ~40 byte check first: download the big file only when the updater has published something new
    var quick = !manual && state.data && !state.offline;
    var check = quick
      ? fetch('data/meta.json?t=' + stamp, { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
      : Promise.resolve(null);
    return check.then(function (m) {
      if (m && state.data && m.generated === state.data.generated) { render(); return; }
      return fetch('data/news.json?t=' + stamp, { cache: 'no-store' }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function (d) {
        state.data = d; state.offline = false; state.failed = false; render();
      });
    }).catch(function () {
      state.offline = true;
      if (!state.data) state.failed = true;
      render();
    }).then(function () { if (manual) $('btn-refresh').blur(); });
  }

  // ---------- render ----------
  function scopeLabel(s) {
    if (s === 'saved') return 'Saved';
    if (s === 'international') return 'World';
    var c = state.data && state.data.items.filter(function (i) { return i.scope === 'national' && i.country; })[0];
    return c ? ({ IN: 'India' }[c.country] || c.country) : 'National';
  }

  function renderScopes() {
    var nav = $('scopes'); nav.textContent = '';
    [['international', 'globe'], ['national', 'pin'], ['saved', 'bookmark']].forEach(function (p) {
      var s = p[0];
      var b = el('button');
      b.appendChild(icon(p[1]));
      b.appendChild(el('span', '', scopeLabel(s) + (s === 'saved' && state.saved.length ? ' (' + state.saved.length + ')' : '')));
      if (state.scope === s) b.setAttribute('aria-current', 'page');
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
    $('today').textContent = new Date(now).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
    var a = $('alert'); a.hidden = true;
    $('live').classList.remove('fresh');
    if (!d) return;
    var ageH = (now - Date.parse(d.generated)) / 3600000;
    var cls = ageH > STALE_HOURS ? 'bad' : (d.feeds_ok < d.feeds_total ? 'warn' : '');
    if (cls) s.classList.add(cls);
    s.appendChild(el('span', 'dot'));
    s.appendChild(el('span', '', 'Updated ' + timeAgo(d.generated, now) + (state.offline ? ', offline' : '')));
    s.appendChild(el('span', 'rest', d.feeds_ok + ' of ' + d.feeds_total + ' sources'));
    if (ageH * 60 < 45) $('live').classList.add('fresh');
    if (ageH > STALE_HOURS) {
      a.hidden = false;
      a.textContent = 'The news file is ' + Math.round(ageH) + ' hours old. You are offline, or the updater has stopped. On GitHub, open the repository, go to Actions, and re-enable the workflow if it is paused.';
    }
  }

  // coverage button, marks and the expandable list of outlets
  function coverage(g, now) {
    var res = { btn: null, list: null };
    if (g.sources.length < 2) return res;
    var btn = el('button', 'cov');
    var marks = el('span', 'marks');
    g.sources.slice(0, 4).forEach(function (n) { marks.appendChild(el('span', 'mk ' + hueClass(n), monogram(n))); });
    btn.appendChild(marks);
    btn.appendChild(el('span', '', g.sources.length + ' outlets'));
    btn.appendChild(icon('chev', 'chev'));
    btn.setAttribute('aria-expanded', 'false');
    var list = el('ul', 'alsolist'); list.hidden = true;
    g.items.forEach(function (i) {
      var li = el('li');
      li.appendChild(el('span', 'who', i.source));
      var la = el('a', '', shownTitle(i, state.prefs.hiOriginal)); la.href = safeUrl(i.link); la.target = '_blank'; la.rel = 'noopener noreferrer';
      if (i.lang !== 'en' && !isTr(i, state.prefs.hiOriginal)) la.lang = i.lang;
      li.appendChild(la);
      li.appendChild(el('span', 't', timeAgo(i.published, now)));
      list.appendChild(li);
    });
    btn.addEventListener('click', function () { list.hidden = !list.hidden; btn.setAttribute('aria-expanded', String(!list.hidden)); });
    res.btn = btn; res.list = list;
    return res;
  }

  function shareButton(it) {
    var b = el('button', 'save share');
    b.type = 'button';
    b.appendChild(icon('share'));
    b.setAttribute('aria-label', 'Share story');
    b.addEventListener('click', function () {
      var data = { title: shownTitle(it, state.prefs.hiOriginal), url: safeUrl(it.link) };
      if (navigator.share) navigator.share(data).catch(function () {});
      else if (navigator.clipboard) navigator.clipboard.writeText(data.url).then(function () { announce('Link copied'); }, function () {});
    });
    return b;
  }

  var lastAnnounce = '';
  function announce(msg) { var r = $('sr-live'); r.textContent = ''; setTimeout(function () { r.textContent = msg; }, 50); }

  function saveButton(it) {
    var isOn = state.saved.some(function (s) { return s.id === it.id; });
    var b = el('button', 'save');
    b.appendChild(icon('bookmark'));
    b.setAttribute('aria-label', isOn ? 'Remove from saved' : 'Save story');
    b.setAttribute('aria-pressed', String(isOn));
    b.addEventListener('click', function () {
      if (isOn) state.saved = state.saved.filter(function (s) { return s.id !== it.id; });
      else state.saved.unshift(it);
      state.saved = state.saved.slice(0, 200);
      store.set('saved', state.saved); render();
    });
    return b;
  }

  function titleLink(it, cls) {
    var a = el('a', cls, shownTitle(it, state.prefs.hiOriginal));
    a.href = safeUrl(it.link); a.target = '_blank'; a.rel = 'noopener noreferrer';
    if (it.lang !== 'en' && !isTr(it, state.prefs.hiOriginal)) a.lang = it.lang;
    return a;
  }

  function heroCard(pick, now) {
    var g = pick.group, it = g.lead;
    var c = el('article', 'card hero' + (pick.kind === 'developing' ? ' dev' : '') + (state.intro ? ' intro' : ''));
    var top = el('div', 'hero-top');
    top.appendChild(el('span', 'kind', pick.kind === 'developing' ? 'Developing' : 'Most covered'));
    top.appendChild(el('span', 'span', g.sources.length + ' outlets, latest ' + timeAgo(it.published, now)));
    c.appendChild(top);
    c.appendChild(titleLink(it, 'hero-title'));
    if (shownSummary(it, state.prefs.hiOriginal)) c.appendChild(el('p', 'hero-sum', shownSummary(it, state.prefs.hiOriginal)));
    var imgItem = state.prefs.images ? g.items.filter(function (i) { return i.img; })[0] : null;
    if (imgItem) {
      var img = el('img', 'hero-img');
      img.loading = 'lazy'; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.src = imgItem.img;
      img.addEventListener('error', function () { img.remove(); });
      c.appendChild(img);
    }
    var cov = coverage(g, now);
    var foot = el('div', 'foot-row');
    foot.appendChild(cov.btn || el('span'));
    var acts = el('span', 'acts'); acts.appendChild(shareButton(it)); acts.appendChild(saveButton(it));
    foot.appendChild(acts);
    c.appendChild(foot);
    if (cov.list) c.appendChild(cov.list);
    return c;
  }

  function rowCard(e, now) {
    var g = e.group, it = g.lead;
    var withImg = state.prefs.images && it.img;
    var isNew = state.lastVisit && Date.parse(it.published) > state.lastVisit;
    var c = el('article', 'card row' + (e.first ? ' first' : '') + (e.last ? ' last' : '') + (g.sources.length > 1 ? ' multi' : '') + (isNew ? ' fresh' : ''));
    c.appendChild(el('span', 'clock', (isNew ? 'New · ' : '') + clock(it.published)));

    var main = el('div', 'main');
    var meta = el('div', 'meta');
    var src = el('button', 'src', it.source);
    src.title = 'Mute ' + it.source; src.setAttribute('aria-label', it.source + '. Tap to mute this source');
    src.addEventListener('click', function () {
      if (confirm('Mute ' + it.source + '? You can unmute it in Settings.')) {
        state.muted.push(it.source); store.set('muted', state.muted); render();
      }
    });
    meta.appendChild(src);
    if (it.type === 'fact-check' || it.type === 'government') meta.appendChild(el('span', 'kind ' + it.type, it.type === 'fact-check' ? 'Fact-check' : 'Government'));
    if (state.cat === 'all' && it.cats[0] && CATS[it.cats[0]] && it.cats[0] !== 'top') meta.appendChild(el('span', 'cat', CATS[it.cats[0]]));
    if (isTr(it, state.prefs.hiOriginal)) { var tr = el('span', 'kind tr', 'Translated from Hindi'); tr.title = 'Machine translation. Original: ' + it.title; meta.appendChild(tr); }
    meta.appendChild(shareButton(it));
    meta.appendChild(saveButton(it));
    main.appendChild(meta);
    main.appendChild(titleLink(it, 'title'));
    if (shownSummary(it, state.prefs.hiOriginal)) main.appendChild(el('p', 'sum', shownSummary(it, state.prefs.hiOriginal)));
    c.appendChild(main);

    if (withImg) {
      var img = el('img', 'thumb');
      img.loading = 'lazy'; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.src = it.img;
      img.addEventListener('error', function () { img.remove(); });
      c.appendChild(img);
    }

    var cov = coverage(g, now);
    if (cov.btn) {
      var foot = el('div', 'foot-row');
      foot.appendChild(cov.btn);
      c.appendChild(foot);
      c.appendChild(cov.list);
    }
    return c;
  }

  function placeholders(list) {
    for (var i = 0; i < 4; i++) {
      var r = el('div', 'row ph' + (i === 0 ? ' first' : '') + (i === 3 ? ' last' : ''));
      r.setAttribute('aria-hidden', 'true');
      var m = el('div', 'main');
      m.appendChild(el('div', 'bar s')); m.appendChild(el('div', 'bar l')); m.appendChild(el('div', 'bar'));
      r.appendChild(el('span', 'clock')); r.appendChild(m);
      list.appendChild(r);
    }
  }

  function showEmpty(msg) { var e = $('empty'); e.hidden = false; e.textContent = msg; }

  function render() {
    var now = Date.now();
    applyTheme();
    renderScopes();
    renderStatus(now);
    var list = $('list'), hero = $('hero');
    list.textContent = ''; hero.textContent = '';
    $('empty').hidden = true; $('more').hidden = true; $('newpill').hidden = true;

    if (!state.data && state.scope !== 'saved') {
      $('chips').textContent = '';
      if (state.failed) showEmpty('Couldn’t load stories. Check your connection, then tap refresh.');
      else placeholders(list);
      return;
    }

    var scopeItems = state.data ? filterItems(state.data.items, { scope: state.scope, lang: state.prefs.lang, muted: state.muted }) : [];
    renderChips(scopeItems);

    var groups, pick = null;
    if (state.scope === 'saved') {
      var q = state.q.trim().toLowerCase();
      groups = state.saved.filter(function (i) { return !q || (i.title + ' ' + i.summary + ' ' + i.source).toLowerCase().indexOf(q) !== -1; })
        .map(function (i) { return { lead: i, items: [i], sources: [i.source] }; });
    } else {
      var items = filterItems(state.data.items, { scope: state.scope, cat: state.cat, q: state.q, lang: state.prefs.lang, muted: state.muted });
      groups = groupClusters(items);
      if ((state.cat === 'all' || state.cat === 'top') && !state.q) pick = pickHero(groups, now);
      if (state.lastVisit) {
        var fresh = groups.filter(function (g) { return Date.parse(g.lead.published) > state.lastVisit; }).length;
        if (fresh) { var p = $('newpill'); p.hidden = false; p.textContent = fresh + ' new since your last visit'; }
      }
    }

    if (!groups.length) {
      if (state.scope === 'saved') showEmpty('No saved stories yet. Tap the bookmark on a story to keep it here.');
      else if (state.q.trim()) showEmpty('No stories match “' + state.q.trim() + '”.');
      else showEmpty('No stories in this topic right now.');
      return;
    }

    var key = state.scope + '|' + state.cat + '|' + state.q;
    if (key !== lastAnnounce) { lastAnnounce = key; announce(groups.length + (groups.length === 1 ? ' story' : ' stories') + (state.q.trim() ? ' match your search' : '')); }
    if (pick) { hero.appendChild(heroCard(pick, now)); groups = groups.filter(function (g) { return g !== pick.group; }); }
    state.intro = false;

    var visible = groups.slice(0, state.shown);
    buildTimeline(visible, now).forEach(function (e) {
      if (e.type === 'day') list.appendChild(el('h2', 'day', e.label));
      else list.appendChild(rowCard(e, now));
    });
    if (groups.length > state.shown) { $('more').hidden = false; }
  }

  function applyTheme() {
    var r = document.documentElement;
    var th = state.prefs.theme;
    if (th === 'amoled') r.setAttribute('data-theme', 'dark');
    else if (th === 'auto' || th === 'autoamoled') r.removeAttribute('data-theme');
    else r.setAttribute('data-theme', th);
    if (th === 'amoled' || th === 'autoamoled') r.setAttribute('data-amoled', '1'); else r.removeAttribute('data-amoled');
    if (!PALETTES.some(function (p) { return p[0] === state.prefs.palette; })) state.prefs.palette = 'tide';
    r.setAttribute('data-palette', state.prefs.palette);
    r.setAttribute('data-text', ['s', 'm', 'l', 'xl'].indexOf(state.prefs.text) === -1 ? 'm' : state.prefs.text);
    var bg = getComputedStyle(r).getPropertyValue('--paper').trim();
    if (bg) Array.prototype.forEach.call(document.querySelectorAll('meta[name="theme-color"]'), function (m) { m.setAttribute('content', bg); });
    pushWidgetColors();
  }

  // Inside the Android app, tell the home screen widget which colours the app shows right now.
  function pushWidgetColors() {
    try {
      var C = window.Capacitor;
      if (!C || !C.nativePromise || !(C.isNativePlatform && C.isNativePlatform()) || !document.body) return;
      var probe = document.createElement('i');
      probe.style.cssText = 'position:absolute;visibility:hidden';
      document.body.appendChild(probe);
      var hex = function (name) {
        probe.style.color = 'var(--' + name + ')';
        var s = getComputedStyle(probe).color, m = s.match(/[\d.]+/g) || [], k = s.indexOf('color(') === 0 ? 255 : 1;
        return '#' + [0, 1, 2].map(function (i) { return ('0' + Math.max(0, Math.min(255, Math.round(+m[i] * k))).toString(16)).slice(-2); }).join('');
      };
      var o = { paper: hex('paper'), ink: hex('ink'), muted: hex('muted'), rail: hex('rail'), accent: hex('accent'), accentInk: hex('accent-ink') };
      document.body.removeChild(probe);
      C.nativePromise('GistTheme', 'setColors', o).catch(function () {});
    } catch (e) { /* the widget keeps its last colours */ }
  }
  if (window.matchMedia) {
    var darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
    if (darkQuery.addEventListener) darkQuery.addEventListener('change', function () { setTimeout(pushWidgetColors, 50); });
  }
  document.addEventListener('visibilitychange', function () { if (!document.hidden) pushWidgetColors(); });

  var PALETTES = [['tide', 'Tide'], ['wire', 'Wire'], ['ember', 'Ember'], ['violet', 'Violet'], ['graphite', 'Graphite'], ['moss', 'Moss']];

  function buildPalettes() {
    var box = $('pal'); box.textContent = '';
    PALETTES.forEach(function (p) {
      var b = el('button', 'p-' + p[0]);
      b.type = 'button';
      var sw = el('span', 'sw'); sw.appendChild(el('i')); sw.appendChild(el('i')); sw.appendChild(el('i'));
      b.appendChild(sw); b.appendChild(el('span', '', p[1]));
      b.setAttribute('aria-pressed', String(state.prefs.palette === p[0]));
      b.addEventListener('click', function () {
        state.prefs.palette = p[0]; store.set('prefs', state.prefs); applyTheme(); buildPalettes();
      });
      box.appendChild(b);
    });
  }

  // ---------- dialogs ----------
  function openDialog(d) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); }

  function openSettings() {
    $('set-lang').value = state.prefs.lang;
    $('set-theme').value = state.prefs.theme;
    $('set-hi').value = state.prefs.hiOriginal ? 'orig' : 'en';
    $('set-text').value = state.prefs.text;
    buildPalettes();
    $('set-images').checked = !!state.prefs.images;
    $('set-muted-clear').checked = false;
    $('muted-list').textContent = state.muted.length ? 'Muted: ' + state.muted.join(', ') : 'No sources muted.';
    openDialog($('dlg-settings'));
  }

  function openStatus() {
    var d = state.data; if (!d) return;
    var now = Date.now();
    $('status-summary').textContent = 'Updated ' + timeAgo(d.generated, now) + '. Stories stay for ' + d.retain_hours + ' hours. When a source fails, its older stories stay until they expire.';
    var ul = $('status-list'); ul.textContent = '';
    d.sources.slice().sort(function (a, b) { return a.ok - b.ok; }).forEach(function (s) {
      var li = el('li');
      var left = el('div'); left.appendChild(el('span', '', s.name + ', ' + (CATS[s.category] || s.category)));
      if (!s.ok) left.appendChild(el('small', '', (s.error || 'failed') + (s.last_ok ? ', last worked ' + timeAgo(s.last_ok, now) : ', never worked')));
      li.appendChild(left);
      li.appendChild(el('span', s.ok ? 'ok' : 'fail', s.ok ? s.count + ' stories' : 'failing'));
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
    $('q').addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { $('btn-search').click(); $('btn-search').focus(); }
    });
    var t = null;
    $('q').addEventListener('input', function (e) {
      clearTimeout(t); t = setTimeout(function () { state.q = e.target.value; state.shown = PAGE; render(); }, 150);
    });
    $('dlg-settings').addEventListener('close', function () {
      state.prefs.lang = $('set-lang').value;
      state.prefs.theme = $('set-theme').value;
      state.prefs.text = $('set-text').value;
      state.prefs.hiOriginal = $('set-hi').value === 'orig';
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

  // Inside the Android app, open stories in the built-in reader (ad blocking, clean text).
  var inApp = (window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform()) || /; wv\)/.test(navigator.userAgent);
  if (inApp) {
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[href]');
      if (!a || !/^https?:\/\//i.test(a.href) || a.origin === location.origin) return;
      e.preventDefault();
      location.href = 'gist-read://open?u=' + encodeURIComponent(a.href);
    }, true);
  }

  wire();
  render();
  load();
  if ('serviceWorker' in navigator) { navigator.serviceWorker.register('sw.js').catch(function () { /* app still works online */ }); }
})();
