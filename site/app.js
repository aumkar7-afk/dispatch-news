(function () {
  'use strict';

  var CATS = { all: 'All', top: 'Top stories', world: 'World', politics: 'Politics', business: 'Business', tech: 'Tech',
    science: 'Science', health: 'Health', sports: 'Sports', entertainment: 'Culture', factcheck: 'Fact-check' };
  var PAGE = 40;
  var STALE_HOURS = 3;
  var BRIEF_MAX = 12;              // a brief you can finish
  var VISIT_GAP = 10 * 60000;      // away longer than this starts a new visit
  var SECTIONS = { all: 'Top', w: 'World', i: 'India', business: 'Business', tech: 'Tech', science: 'Science', sports: 'Sports', entertainment: 'Culture' };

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
      if (it.type === 'government' && o.cat === 'all') return false;   // press releases live under Politics
      var factOnly = it.cats.length === 1 && it.cats[0] === 'factcheck';
      if (o.cat === 'all') { if (factOnly) return false; }
      else if (o.cat === 'top') { if (factOnly) return false; }
      else if (o.cat && it.cats.indexOf(o.cat) === -1) return false;
      if (needle && (it.title + ' ' + (it.summary || '') + ' ' + (it.title_en || '') + ' ' + (it.summary_en || '') + ' ' + it.source).toLowerCase().indexOf(needle) === -1) return false;
      return true;
    });
  }

  // items are newest first; returns groups newest first. lead = the best headline of the last hours, at = newest report.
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
      g.lead = g.items.filter(function (i) { return i.ld; })[0] || g.items[0];
      g.at = g.items[0].published;
      g.sources = srcs;
      return g;
    }).sort(function (a, b) { return a.at < b.at ? 1 : -1; });
  }

  // Fresher stories outrank bigger-but-older ones, so the lead panel moves as the news does.
  function heat(g, now) {
    var ageH = Math.max(0, (now - Date.parse(g.at)) / 3600000);
    return g.sources.length / (1 + ageH);
  }

  // "Top stories": what several outlets cover, biggest first
  function topGroups(groups, now) {
    var score = function (g) { return g.sources.length * Math.pow(0.5, (now - Date.parse(g.at)) / 3600000 / 10); };
    return groups.filter(function (g) { return g.sources.length > 1 && now - Date.parse(g.at) < 36 * 3600000; })
      .sort(function (a, b) { return score(b) - score(a); });
  }

  function developing(groups, now) {
    var best = null;
    groups.forEach(function (g) {
      if (g.sources.length >= 5 && now - Date.parse(g.at) < 90 * 60000) {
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
      if (g.sources.length >= 2 && now - Date.parse(g.at) < 6 * 3600000) {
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
      var k = dayKey(g.at);
      if (k !== cur) {
        if (prev) prev.last = true;
        out.push({ type: 'day', label: dayLabel(g.at, now) });
        cur = k; prev = null;
      }
      var e = { type: 'row', group: g, first: !prev, last: false };
      out.push(e); prev = e;
    });
    if (prev) prev.last = true;
    return out;
  }

  // ---------- the brief ----------
  function storyKey(s) { return s.tp || s.id; }

  // What is new since the last visit? 'new' = never shown, 'update' = shown, but a lot has happened since, '' = seen.
  function storyState(s, seen) {
    var k = seen[storyKey(s)] || seen[s.id];
    if (!k) return 'new';
    return Date.parse(s.last) > k.t && s.n - k.n >= Math.max(5, k.n * 0.3) ? 'update' : '';
  }

  function inSection(s, sec, fun) {
    if (sec === 'w') return s.sc !== 'i';
    if (sec === 'i') return s.sc !== 'w';
    if (sec !== 'all') return s.cat === sec;
    return (fun || (s.cat !== 'sports' && s.cat !== 'entertainment')) && (s.o >= 3 || s.score >= 2.4);
  }

  // {fresh:[], seen:[]}, both biggest first. fresh is short enough to finish.
  function makeBrief(stories, seen, sec, muted, fun) {
    var out = { fresh: [], seen: [] };
    stories.forEach(function (s) {
      if (!inSection(s, sec, fun)) return;
      if (muted.length && s.os.every(function (n) { return muted.indexOf(n) !== -1; })) return;
      var st = storyState(s, seen);
      (st ? out.fresh : out.seen).push({ s: s, state: st });
    });
    out.fresh = out.fresh.slice(0, BRIEF_MAX);
    out.seen = out.seen.slice(0, BRIEF_MAX);
    return out;
  }

  // Reports that mention a followed word, as whole words, newest first
  function wordTest(word) {
    var esc = word.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
    return new RegExp('(^|[^\\p{L}\\p{N}])' + esc + "(?=$|[^\\p{L}\\p{N}])", 'iu');
  }
  // The headline has to name it. A passing mention in the text is not what you asked for.
  function follows(items, word) {
    var re = wordTest(word), story = {};
    items.forEach(function (i) { if (re.test(i.title_en || i.title)) story[i.cl || i.id] = (story[i.cl || i.id] || 0) + 1; });
    return items.filter(function (i) { return story[i.cl || i.id]; });
  }

  function away(ms) {
    var m = Math.round(ms / 60000);
    if (m < 60) return m + (m === 1 ? ' minute' : ' minutes');
    var h = Math.round(m / 60);
    if (h < 36) return h + (h === 1 ? ' hour' : ' hours');
    return Math.round(h / 24) + ' days';
  }

  // 07:14 today, "Sun 10:23" on another day
  function when(iso, now) {
    var d = new Date(iso);
    return (startOfDay(d) === startOfDay(new Date(now)) ? '' : d.toLocaleDateString(undefined, { weekday: 'short' }) + ' ') + clock(iso);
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
      pickHero: pickHero, buildTimeline: buildTimeline, dayLabel: dayLabel, clock: clock, monogram: monogram, hueClass: hueClass, safeUrl: safeUrl,
      topGroups: topGroups, findStory: findStory, wholeSentences: wholeSentences, storyKey: storyKey, storyState: storyState, makeBrief: makeBrief, follows: follows, away: away, when: when };
  }
  if (typeof document === 'undefined') return;

  // ---------- storage ----------
  var store = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode etc. */ } }
  };
  var ALERTS = { on: true, level: 2, w: true, i: true, fun: false, am: '08:00', pm: '19:00', q0: '23:00', q1: '07:00' };

  var state = {
    data: null, brief: null, scope: 'brief', cat: 'all', sec: 'all', q: '', shown: PAGE, failed: false, intro: true, offline: false,
    waiting: null,                       // fresh data that arrived while the reader was in the middle of the list
    land: null,                          // {view, what} an alert asked for, until the newest data shows it or you touch the screen
    open: {},                            // cards whose details are open
    reading: '',                         // the story the phone is reading aloud
    saved: store.get('saved', []),
    muted: store.get('muted', []),
    follow: store.get('follow', []),
    prefs: Object.assign({ lang: 'all', images: true, theme: 'auto', hiOriginal: false, palette: 'tide', text: 'm' }, store.get('prefs', {})),
    alerts: Object.assign({}, ALERTS, store.get('alerts', {})),
    seen: store.get('briefSeen', {}),    // story -> {t: when it was on screen, n: how many reports it had then}
    visit: store.get('visitSeen', {}),   // the same, as it was when this visit began
    since: store.get('visitSince', 0),   // when the visit before this one ended
    app: { build: 0, newest: 0, perm: '' }
  };

  var $ = function (id) { return document.getElementById(id); };
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function add(parent) { for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]); return parent; }

  // ---------- the Android app around this page ----------
  // Everything here is optional: in a normal browser, or in an older app, these calls simply do nothing.
  var Native = (function () {
    var C = window.Capacitor;
    var app = !!(C && C.nativePromise && C.isNativePlatform && C.isNativePlatform());
    var plugin = app && (C.PluginHeaders || []).filter(function (h) { return h.name === 'GistNative'; })[0];
    return {
      app: app, alerts: !!plugin,
      can: function (method) { return !!plugin && (plugin.methods || []).some(function (m) { return m.name === method; }); },
      call: function (method, args) { return Native.alerts ? C.nativePromise('GistNative', method, args || {}) : Promise.reject(new Error('no app')); },
      theme: function (o) { if (app) C.nativePromise('GistTheme', 'setColors', o).catch(function () {}); }
    };
  })();

  // ---------- icons (built with the DOM, no innerHTML) ----------
  var SVGNS = 'http://www.w3.org/2000/svg';
  var ICON = {
    stack: [['path', { d: 'M8 5h12v8' }], ['rect', { x: 4, y: 9, width: 12, height: 10, rx: 2 }], ['path', { d: 'M7 13h6M7 16h3' }]],
    globe: [['circle', { cx: 12, cy: 12, r: 9 }], ['ellipse', { cx: 12, cy: 12, rx: 4, ry: 9 }], ['path', { d: 'M3 12h18' }]],
    pin: [['path', { d: 'M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11z' }], ['circle', { cx: 12, cy: 10, r: 2.5 }]],
    bookmark: [['path', { d: 'M7 4h10v16l-5-3.5L7 20V4z' }]],
    chev: [['path', { d: 'M6 9l6 6 6-6' }]],
    check: [['path', { d: 'M5 12.5l4.5 4.5L19 7.5' }]],
    sound: [['path', { d: 'M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4z' }], ['path', { d: 'M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11' }]],
    stop: [['rect', { x: 7, y: 7, width: 10, height: 10, rx: 2 }]],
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
  function getJson(name, stamp) {
    return fetch('data/' + name + '.json?t=' + stamp, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  // the copy the service worker kept from last time: shown at once, before the network answers
  function getSaved(name) {
    if (!window.caches) return Promise.resolve(null);
    return caches.open('dispatch-data').then(function (c) { return c.match('data/' + name + '.json'); })
      .then(function (r) { return r ? r.json() : null; }).catch(function () { return null; });
  }

  // New data never moves the page under your finger: when you are reading further down, a button offers it instead.
  function take(kind, d) {
    var old = state[kind];
    if (old && old.generated >= d.generated) return;
    var reading = !state.land && (window.scrollY > 260 || state.reading) && old && (kind === 'brief') === (state.scope === 'brief');
    if (reading) { state.waiting = state.waiting || {}; state.waiting[kind] = d; $('fresh').hidden = !!state.reading; }
    else { state[kind] = d; }
    return !reading;
  }
  function useWaiting() {
    var w = state.waiting; state.waiting = null; $('fresh').hidden = true;
    if (w) { Object.keys(w).forEach(function (k) { state[k] = w[k]; }); }
    render(); window.scrollTo(0, 0);
  }

  var busy = null;
  function load(manual) {
    if (busy) return busy;
    var stamp = Math.floor(Date.now() / 60000);
    if (manual) $('btn-refresh').classList.add('spin');
    // about 60 bytes first: download more only when the updater has published something new
    busy = getJson('meta', stamp).then(function (m) {
      state.offline = false;
      var before = oldApp();
      if (m.app) state.app.newest = m.app;
      if (before !== oldApp() && state.scope === 'brief' && window.scrollY < 50) render();
      if (state.brief && state.data && m.generated === state.brief.generated && m.generated === state.data.generated) { renderStatus(Date.now()); return; }
      var changed = false;
      return getJson('brief', stamp).then(function (d) { changed = take('brief', d); if (changed && state.scope === 'brief') { render(); land(); } }, function () {})
        .then(function () { return getJson('news', stamp); })
        .then(function (d) { changed = take('data', d) || changed; state.failed = false; if (state.scope !== 'brief' ? changed || !state.waiting : state.follow.length && !state.waiting) render(); else { renderStatus(Date.now()); } });
    }).catch(function () {
      state.offline = true;
      if (state.data || state.brief) { renderStatus(Date.now()); return; }
      state.failed = true; render();
    }).then(function () { busy = null; land(); state.land = null; $('btn-refresh').classList.remove('spin'); if (manual) $('btn-refresh').blur(); });
    return busy;
  }

  // ---------- small parts ----------
  function scopeLabel(s) {
    if (s === 'brief') return 'Brief';
    if (s === 'saved') return 'Saved';
    return s === 'international' ? 'World' : 'India';
  }

  function goTo(scope) {
    if (state.scope === 'brief' && scope !== 'brief') startReading();
    state.scope = scope; state.cat = 'all'; state.shown = PAGE; state.open = {};
    render(); window.scrollTo(0, 0);
  }

  function renderScopes() {
    var nav = $('scopes'); nav.textContent = '';
    [['brief', 'stack'], ['international', 'globe'], ['national', 'pin'], ['saved', 'bookmark']].forEach(function (p) {
      var b = el('button');
      add(b, icon(p[1]), el('span', '', scopeLabel(p[0])));
      if (p[0] === 'saved' && state.saved.length) { b.setAttribute('aria-label', 'Saved, ' + state.saved.length + ' stories'); b.appendChild(el('i', 'count', String(Math.min(state.saved.length, 99)))); }
      if (state.scope === p[0]) b.setAttribute('aria-current', 'page');
      b.addEventListener('click', function () { if (state.scope === p[0]) window.scrollTo({ top: 0, behavior: 'smooth' }); else goTo(p[0]); });
      nav.appendChild(b);
    });
  }

  function chip(label, on, pick) {
    var b = el('button', '', label);
    b.setAttribute('aria-pressed', String(on));
    b.addEventListener('click', function () {
      pick(); state.shown = PAGE; render();
      var main = $('chips'); if (main.getBoundingClientRect().top <= 0) window.scrollTo(0, main.offsetTop);
    });
    return b;
  }

  function renderChips(scopeItems) {
    var nav = $('chips'), keep = nav.scrollLeft; nav.textContent = '';
    if (state.scope === 'saved') return;
    if (state.scope === 'brief') {
      var list = state.brief ? state.brief.stories : [];
      Object.keys(SECTIONS).forEach(function (k) {
        if (k !== 'all' && !list.some(function (s) { return inSection(s, k, true); })) return;
        nav.appendChild(chip(SECTIONS[k], state.sec === k, function () { state.sec = k; }));
      });
    } else {
      var present = { top: 1 };
      scopeItems.forEach(function (i) { i.cats.forEach(function (c) { present[c] = 1; }); });
      Object.keys(CATS).forEach(function (c) {
        if (c !== 'all' && !present[c]) return;
        nav.appendChild(chip(CATS[c], state.cat === c, function () { state.cat = c; }));
      });
    }
    nav.scrollLeft = keep;
  }

  function renderStatus(now) {
    var s = $('status'), d = state.data || state.brief;
    s.className = 'status'; s.textContent = '';
    $('today').textContent = new Date(now).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
    var a = $('alert'); a.hidden = true;
    $('live').classList.remove('fresh');
    if (!d) return;
    var ageH = (now - Date.parse(d.generated)) / 3600000;
    var cls = ageH > STALE_HOURS ? 'bad' : (d.feeds_ok < d.feeds_total - 2 ? 'warn' : '');
    if (cls) s.classList.add(cls);
    add(s, el('span', 'dot'), el('span', '', 'Updated ' + timeAgo(d.generated, now) + (state.offline ? ', offline' : '')),
      el('span', 'rest', d.feeds_ok + ' of ' + d.feeds_total + ' sources'));
    if (ageH * 60 < 45) $('live').classList.add('fresh');
    if (ageH > STALE_HOURS) {
      a.hidden = false;
      a.textContent = 'The news file is ' + Math.round(ageH) + ' hours old. You are offline, or the updater has stopped. On GitHub, open the repository, go to Actions, and re-enable the workflow if it is paused.';
    }
  }

  function outletMarks(names, total) {
    var marks = el('span', 'marks');
    names.slice(0, 4).forEach(function (n) { marks.appendChild(el('span', 'mk ' + hueClass(n), monogram(n))); });
    return add(el('span', 'covin'), marks, el('span', '', total + (total === 1 ? ' outlet' : ' outlets')));
  }

  // a button that opens and closes the box under it, and remembers that when the page is redrawn
  function opener(key, btn, box, fill) {
    var set = function (on) {
      if (on && !box.firstChild) fill(box);
      box.hidden = !on; btn.setAttribute('aria-expanded', String(on));
      if (on) state.open[key] = 1; else delete state.open[key];
    };
    btn.addEventListener('click', function () { set(box.hidden); });
    set(!!state.open[key]);
  }

  function linkTo(url, text, cls, lang, src) {
    var a = el('a', cls, text);
    a.href = safeUrl(url); a.target = '_blank'; a.rel = 'noopener noreferrer';
    if (lang) a.lang = lang;
    if (src) a.dataset.src = src;
    return a;
  }
  function itemLink(it, cls) {
    var o = state.prefs.hiOriginal;
    return linkTo(it.link, shownTitle(it, o), cls, it.lang !== 'en' && !isTr(it, o) ? it.lang : '', it.source);
  }

  function reportRow(who, a, t) { return add(el('li'), el('span', 'who', who), a, el('span', 't', t)); }

  // one line for each outlet (its newest report), then the rest on request
  function coverage(g, now) {
    if (g.sources.length < 2) return null;
    var btn = el('button', 'cov'), list = el('ul', 'alsolist');
    add(btn, outletMarks(g.sources, g.sources.length), icon('chev', 'chev'));
    opener('c:' + (g.lead.cl || g.lead.id), btn, list, function () {
      var used = {}, rest = [];
      g.items.forEach(function (i) {
        if (used[i.source]) { rest.push(i); return; }
        used[i.source] = 1;
        list.appendChild(reportRow(i.source, itemLink(i), timeAgo(i.published, now)));
      });
      if (rest.length) {
        var li = el('li'), more = el('button', 'morerep', 'Show ' + rest.length + ' more ' + (rest.length === 1 ? 'report' : 'reports'));
        more.addEventListener('click', function () { li.remove(); rest.forEach(function (i) { list.appendChild(reportRow(i.source, itemLink(i), timeAgo(i.published, now))); }); });
        list.appendChild(add(li, more));
      }
    });
    return { btn: btn, list: list };
  }

  function share(title, url) {
    if (Native.alerts) Native.call('share', { title: title, url: url }).catch(function () {});
    else if (navigator.share) navigator.share({ title: title, url: url }).catch(function () {});
    else if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { toast('Link copied'); }, function () {});
  }
  var toastTimer = null;
  function toast(msg) {
    var t = $('toast');
    t.textContent = msg; t.hidden = false; announce(msg);
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.hidden = true; }, 2200);
  }
  function shareButton(it) {
    var b = add(el('button', 'save share'), icon('share'));
    b.type = 'button';
    b.setAttribute('aria-label', 'Share story');
    b.addEventListener('click', function () { share(shownTitle(it, state.prefs.hiOriginal), safeUrl(it.link)); });
    return b;
  }

  var lastAnnounce = '';
  function announce(msg) { var r = $('sr-live'); r.textContent = ''; setTimeout(function () { r.textContent = msg; }, 50); }

  function saveButton(it) {
    var b = add(el('button', 'save'), icon('bookmark'));
    var on = function () { return state.saved.some(function (s) { return s.id === it.id || s.link === it.link; }); };
    var show = function () { var v = on(); b.setAttribute('aria-label', v ? 'Remove from saved' : 'Save story'); b.setAttribute('aria-pressed', String(v)); };
    show();
    b.addEventListener('click', function () {
      if (on()) state.saved = state.saved.filter(function (s) { return s.id !== it.id && s.link !== it.link; });
      else state.saved.unshift(it);
      state.saved = state.saved.slice(0, 200);
      store.set('saved', state.saved); show(); renderScopes();
      if (state.scope === 'saved') render();
    });
    return b;
  }

  function picture(src, cls) {
    if (!src || !state.prefs.images) return null;
    var img = el('img', cls);
    img.loading = 'lazy'; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.src = src;
    img.addEventListener('error', function () { img.remove(); });
    return img;
  }

  // ---------- World, India and Saved ----------
  function heroCard(pick, now) {
    var g = pick.group, it = g.lead, sum = shownSummary(it, state.prefs.hiOriginal);
    var c = el('article', 'card hero' + (pick.kind === 'developing' ? ' dev' : '') + (state.intro ? ' intro' : ''));
    var cov = coverage(g, now), foot = el('div', 'foot-row');
    add(foot, cov ? cov.btn : el('span'), add(el('span', 'acts'), shareButton(it), saveButton(it)));
    var imgItem = g.items.filter(function (i) { return i.img; })[0];
    return add(c, add(el('div', 'hero-top'), el('span', 'kind', pick.kind === 'developing' ? 'Developing' : 'Most covered'),
      el('span', 'span', g.sources.length + ' outlets, latest ' + timeAgo(g.at, now))),
      itemLink(it, 'hero-title'), sum ? el('p', 'hero-sum', sum) : null, imgItem ? picture(imgItem.img, 'hero-img') : null, foot, cov && cov.list);
  }

  function rowCard(e, now) {
    var g = e.group, it = g.lead, orig = state.prefs.hiOriginal;
    var isNew = state.since && Date.parse(g.at) > state.since && state.scope !== 'saved';
    var c = el('article', 'card row' + (e.first ? ' first' : '') + (e.last ? ' last' : '') + (g.sources.length > 1 ? ' multi' : '') + (isNew ? ' fresh' : ''));
    c.appendChild(el('span', 'clock', (isNew ? 'New · ' : '') + clock(g.at)));

    var main = el('div', 'main'), meta = el('div', 'meta');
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
    if (isTr(it, orig)) { var tr = el('span', 'kind tr', 'Translated from Hindi'); tr.title = 'Machine translation. Original: ' + it.title; meta.appendChild(tr); }
    add(meta, shareButton(it), saveButton(it));
    add(main, meta, itemLink(it, 'title'), shownSummary(it, orig) ? el('p', 'sum', shownSummary(it, orig)) : null);
    add(c, main, picture(it.img, 'thumb'));

    var cov = coverage(g, now);
    if (cov) add(c, add(el('div', 'foot-row'), cov.btn), cov.list);
    return c;
  }

  // ---------- the Brief ----------
  function asItem(s) {
    return { id: s.id, title: s.title, summary: s.sum, link: s.link, source: s.src, published: s.at, img: s.img, cats: [s.cat], lang: 'en', scope: s.sc === 'i' ? 'national' : 'international' };
  }

  function followButton(word) {
    var b = el('button', 'follow');
    var on = function () { return state.follow.some(function (f) { return f.toLowerCase() === word.toLowerCase(); }); };
    var show = function () { b.textContent = (on() ? 'Following ' : 'Follow ') + word; b.setAttribute('aria-pressed', String(on())); };
    show();
    b.addEventListener('click', function () { setFollow(word, !on()); show(); });
    return b;
  }
  function setFollow(word, on) {
    word = word.replace(/\s+/g, ' ').trim().slice(0, 40);
    if (word.length < 2) return;
    state.follow = state.follow.filter(function (f) { return f.toLowerCase() !== word.toLowerCase(); });
    if (on) state.follow.unshift(word);
    state.follow = state.follow.slice(0, 20);
    store.set('follow', state.follow); syncAlerts();
  }

  function storyDetails(s, now) {
    return function (box) {
      if (s.tl && s.tl.length > 1) {
        box.appendChild(el('h4', '', 'The story so far'));
        var ol = el('ol', 'tl');
        s.tl.forEach(function (e) { ol.appendChild(add(el('li', e.o > 2 ? 'big' : ''), el('time', '', when(e.t, now)), linkTo(e.u, e.h, '', '', e.s), el('span', 'by', e.s + (e.o > 1 ? ' and ' + (e.o - 1) + ' more' : '')))); });
        box.appendChild(ol);
      }
      var rows = el('ul', 'alsolist');
      var fill = function () {
        var items = (state.data ? state.data.items : []).filter(function (i) { return s.tp ? i.tp === s.tp : i.cl === s.id; });
        if (!items.length) return;
        var used = {}, n = 0;
        rows.textContent = '';
        items.forEach(function (i) { if (!used[i.source]) { used[i.source] = 1; n++; rows.appendChild(reportRow(i.source, itemLink(i), timeAgo(i.published, now))); } });
        rows.before(el('h4', '', n === 1 ? 'Read it at' : 'Newest from each outlet'));
      };
      box.appendChild(rows); fill();
      if (s.label) box.appendChild(followButton(s.label));
    };
  }

  function storyCard(e, now, first) {
    var s = e.s, it = asItem(s), key = storyKey(s);
    var c = el('article', 'card story' + (first ? ' hero' + (state.intro ? ' intro' : '') : '') + (e.state === 'update' ? ' upd' : '') + (state.reading === key ? ' reading' : ''));
    c.dataset.key = key;
    var place = s.label || (s.cat !== 'world' && SECTIONS[s.cat]) || (s.sc === 'i' ? 'India' : 'World');
    var old = state.visit[key];
    var head = add(el('div', 'st-top'), el('span', 'st-label', place),
      el('span', 'st-when', e.state === 'update' && old ? (s.n - old.n) + ' new reports' : timeAgo(s.at, now)));
    var body = add(el('div', 'st-main'), linkTo(s.link, s.title, first ? 'hero-title' : 'title', '', s.src), s.sum ? el('p', first ? 'hero-sum' : 'sum', s.sum) : null);
    add(c, head, body, picture(s.img, first ? 'hero-img' : 'thumb'));
    if (s.now) c.appendChild(add(el('p', 'st-now'), el('b', '', 'Latest, ' + timeAgo(s.now.t, now) + ': '), linkTo(s.now.u, s.now.h, '', '', s.now.s)));
    var btn = add(el('button', 'cov'), outletMarks(s.os, s.o), icon('chev', 'chev')), box = el('div', 'st-more');
    btn.setAttribute('aria-label', s.o + ' outlets, ' + s.n + ' reports. Show the story so far');
    opener('s:' + key, btn, box, storyDetails(s, now));
    add(c, add(el('div', 'foot-row'), btn, add(el('span', 'acts'), shareButton(it), saveButton(it))), box);
    return c;
  }

  // A story counts as seen once most of its headline has been on screen for a moment.
  var watcher = null, timers = {};
  function watchSeen(now) {
    if (watcher) watcher.disconnect();
    if (!window.IntersectionObserver) return;
    var by = {};
    state.brief.stories.forEach(function (s) { by[storyKey(s)] = s; });
    watcher = new IntersectionObserver(function (list) {
      list.forEach(function (x) {
        var key = x.target.closest('.story').dataset.key;
        clearTimeout(timers[key]);
        if (x.isIntersecting) timers[key] = setTimeout(function () { markSeen([by[key]]); }, 1200);
      });
    }, { threshold: 0.6 });
    Array.prototype.forEach.call(document.querySelectorAll('.story .st-main'), function (n) { watcher.observe(n); });
  }
  function markSeen(stories) {
    var t = Date.now(), next = {};
    Object.keys(state.seen).forEach(function (k) { if (t - state.seen[k].t < 6 * 86400000) next[k] = state.seen[k]; });
    stories.forEach(function (s) { if (s) next[storyKey(s)] = { t: t, n: s.n }; });
    state.seen = next; store.set('briefSeen', next);
    if (Native.alerts) Native.call('seen', { ids: stories.filter(Boolean).map(function (s) { return s.id; }) }).catch(function () {});
  }

  // After a real break, what you saw before moves to "Seen earlier". Not while you are still reading.
  function startVisit(now) {
    var last = store.get('lastVisit', 0);
    if (!last || now - last < VISIT_GAP) return false;
    state.since = last; state.visit = state.seen; state.open = {}; state.sec = 'all';
    store.set('visitSince', last); store.set('visitSeen', state.visit);
    return true;
  }
  function startReading() { if (watcher) watcher.disconnect(); }

  function followBlock(list, now) {
    if (!state.follow.length || !state.data || state.sec !== 'all') return;
    var blocks = [];
    state.follow.forEach(function (word) {
      var g = groupClusters(follows(state.data.items, word)).filter(function (x) { return now - Date.parse(x.at) < 48 * 3600000; });
      if (g.length) blocks.push({ word: word, g: g, fresh: g.filter(function (x) { return state.since && Date.parse(x.at) > state.since; }).length });
    });
    if (!blocks.length) return;
    list.appendChild(el('h2', 'day', 'Following'));
    blocks.sort(function (a, b) { return b.fresh - a.fresh; }).forEach(function (b) {
      var c = el('article', 'card followcard'), ul = el('ul', 'alsolist');
      c.dataset.word = b.word;
      add(c, add(el('div', 'st-top'), el('span', 'st-label', b.word), el('span', 'st-when', b.fresh ? b.fresh + ' new' : b.g.length + ' in two days')), ul);
      var put = function (x) { ul.appendChild(reportRow(x.lead.source, itemLink(x.lead), timeAgo(x.at, now))); };
      b.g.slice(0, 3).forEach(put);
      if (b.g.length > 3) {
        var more = el('button', 'morerep', 'Show ' + Math.min(b.g.length - 3, 20) + ' more');
        more.addEventListener('click', function () { more.remove(); b.g.slice(3, 23).forEach(put); });
        c.appendChild(more);
      }
      list.appendChild(c);
    });
  }

  function renderBrief(now, list, hero) {
    if (!state.brief) {
      if (state.failed) showEmpty('Couldn’t load the brief. Check your connection, then tap refresh.'); else placeholders(list);
      return;
    }
    var q = state.q.trim().toLowerCase();
    var stories = q ? state.brief.stories.filter(function (s) { return (s.title + ' ' + s.sum + ' ' + s.label + ' ' + s.os.join(' ')).toLowerCase().indexOf(q) !== -1; }) : state.brief.stories;
    var b = makeBrief(stories, q ? {} : state.visit, state.sec, state.muted, state.alerts.fun || !!q);
    var gap = state.since ? now - state.since : 0, first = b.fresh.length;
    var line = !first ? 'Nothing big since you last looked.' : state.since && Object.keys(state.visit).length
      ? first + (first === 1 ? ' story' : ' stories') + ' since you last looked, ' + away(gap) + ' ago'
      : 'The biggest ' + first + ' of the last day and a half';
    var headline = add(el('div'), el('h2', '', state.sec === 'all' ? 'Your brief' : SECTIONS[state.sec] + ' brief'), el('p', '', q ? first + ' matching' : line));
    hero.appendChild(add(el('div', 'brief-head'), headline, listenButton((b.fresh.length ? b.fresh : b.seen).map(function (e) { return e.s; }))));
    noticeCard(hero);
    b.fresh.forEach(function (e, i) { (i ? list : hero).appendChild(storyCard(e, now, !i)); });
    if (!q) list.appendChild(add(el('div', 'caught'), icon('check'), add(el('div'), el('b', '', 'You’re caught up'),
      el('p', '', first ? 'That is everything several outlets are covering.' : 'New big stories show up here on their own.'))));
    followBlock(list, now);
    if (b.seen.length) {
      var btn = add(el('button', 'seenbtn'), el('span', '', 'Seen earlier (' + b.seen.length + ')'), icon('chev', 'chev')), box = el('div', 'seenbox');
      if (!first) state.open.seen = 1;
      opener('seen', btn, box, function () { b.seen.forEach(function (e) { box.appendChild(storyCard(e, now, false)); }); });
      add(list, btn, box);
    }
    state.intro = false;
    watchSeen(now);
    var say = 'brief|' + state.sec + '|' + first;
    if (say !== lastAnnounce) { lastAnnounce = say; announce(line); }
  }

  // ---------- reading aloud (Android app) ----------
  // Feeds cut their summaries off. Stop at the last complete sentence.
  function wholeSentences(t) {
    if (!/(\u2026|\.\.\.)$/.test(t)) return t;
    t = t.replace(/[\u2026. ]+$/, '');
    var end = Math.max(t.lastIndexOf('. '), t.lastIndexOf('? '), t.lastIndexOf('! '));
    return end >= 50 ? t.slice(0, end + 1) : '';
  }
  function spoken(s) {
    return { k: storyKey(s), title: s.title, text: [s.label && s.title.indexOf(s.label) === -1 ? s.label + '.' : '', s.title, wholeSentences(s.sum || ''),
      s.now ? 'Latest: ' + s.now.h : ''].filter(Boolean).map(function (x) { return /[.!?"'\u201d]$/.test(x) ? x : x + '.'; }).join(' ') };
  }
  function listenButton(stories) {
    if (!Native.can('listen') || !stories.length) return null;
    var b = el('button', 'listen'), show = function () {
      b.textContent = ''; add(b, icon(state.reading ? 'stop' : 'sound'), el('span', '', state.reading ? 'Stop' : 'Listen'));
    };
    b.id = 'listen'; b.update = show; show();
    b.addEventListener('click', function () {
      if (state.reading) { Native.call('hush').catch(function () {}); return; }
      Native.call('listen', { stories: JSON.stringify(stories.map(spoken)) }).catch(function () { toast('Reading aloud does not work on this phone'); });
    });
    return b;
  }
  // the phone moved on to another story, or stopped
  function voiceMoved() {
    Native.call('voice').then(function (r) {
      var before = document.querySelector('.story.reading'), card = r.story && document.querySelector('.story[data-key="' + r.story + '"]');
      var follow = !before || before.getBoundingClientRect().bottom > 0 && before.getBoundingClientRect().top < window.innerHeight;   // not when you scrolled away
      state.reading = r.story;
      if (before) before.classList.remove('reading');
      if ($('listen')) $('listen').update();
      $('hush').hidden = !r.story; $('fresh').hidden = !!r.story || !state.waiting;
      if (!card) return;
      card.classList.add('reading');
      markSeen(state.brief.stories.filter(function (s) { return storyKey(s) === r.story; }));
      if (follow && document.visibilityState === 'visible') window.scrollTo({ top: card.getBoundingClientRect().top + window.scrollY - 76, behavior: 'smooth' });
    }).catch(function () {});
  }

  // one quiet card on top of the brief, only when something needs the reader
  function trouble() {
    if (!Native.alerts || !state.alerts.on) return '';
    if (state.app.perm === 'denied') return 'Alerts are switched off for Gist in Android settings, so big stories cannot reach you.';
    return state.app.perm === 'granted' && !state.app.free && state.app.late > 2
      ? 'To save power, Android held Gist back ' + state.app.late + ' times in the last three days, so alerts came late.' : '';
  }
  // the app on this phone is older than the newest one
  function oldApp() {
    if (!Native.app || !state.app.newest) return '';
    if (!Native.alerts) return 'This version of the app is old: it cannot send alerts, and the World and India buttons of its widget jump back. The new version fixes both. Connect the phone to your laptop and run "Update Gist" there.';
    return state.app.build && state.app.newest > state.app.build
      ? 'A new version of the app is ready: build ' + state.app.newest + '. This is build ' + state.app.build + '. Run "Update Gist" on your laptop to get it.' : '';
  }
  function noticeCard(hero) {
    var old = oldApp();
    if (old && store.get('oldAppCard', 0) !== state.app.newest) {     // once for each version
      var o = add(el('div', 'notice'), el('p', '', old)), later = el('button', 'plain', 'Later');
      later.addEventListener('click', function () { store.set('oldAppCard', state.app.newest); o.remove(); });
      hero.appendChild(add(o, add(el('div', 'btns'), later)));
    }
    var text = trouble(), off = state.app.perm === 'denied', key = off ? 'noAlertCard' : 'noLateCard';
    if (!text || store.get(key, false)) return;
    var c = add(el('div', 'notice'), el('p', '', text));
    var yes = el('button', 'primary', off ? 'Turn on alerts' : 'Get alerts on time'), no = el('button', 'plain', 'Not now');
    yes.addEventListener('click', function () { if (off) askPermission(true); else Native.call('background').catch(function () {}); });
    no.addEventListener('click', function () { store.set(key, true); c.remove(); });
    hero.appendChild(add(c, add(el('div', 'btns'), yes, no)));
  }

  // ---------- render ----------
  function placeholders(list) {
    for (var i = 0; i < 4; i++) {
      var r = el('div', 'row ph' + (i === 0 ? ' first' : '') + (i === 3 ? ' last' : ''));
      r.setAttribute('aria-hidden', 'true');
      add(r, el('span', 'clock'), add(el('div', 'main'), el('div', 'bar s'), el('div', 'bar l'), el('div', 'bar')));
      list.appendChild(r);
    }
  }

  function showEmpty(msg) { var e = $('empty'); e.hidden = false; e.textContent = msg; }

  function render() {
    var now = Date.now();
    applyTheme();
    renderScopes();
    renderStatus(now);
    syncBack();
    var list = $('list'), hero = $('hero');
    list.textContent = ''; hero.textContent = '';
    list.className = state.scope === 'brief' ? 'brief' : '';
    $('empty').hidden = true; $('more').hidden = true; $('newpill').hidden = true;

    if (state.scope === 'brief') { renderChips([]); renderBrief(now, list, hero); return; }

    if (!state.data && state.scope !== 'saved') {
      $('chips').textContent = '';
      if (state.failed || state.offline) showEmpty('Couldn’t load stories. Check your connection, then tap refresh.');
      else placeholders(list);
      return;
    }

    var scopeItems = state.data ? filterItems(state.data.items, { scope: state.scope, lang: state.prefs.lang, muted: state.muted }) : [];
    renderChips(scopeItems);

    var groups, pick = null;
    if (state.scope === 'saved') {
      var q = state.q.trim().toLowerCase();
      groups = state.saved.filter(function (i) { return !q || (i.title + ' ' + i.summary + ' ' + i.source).toLowerCase().indexOf(q) !== -1; })
        .map(function (i) { return { lead: i, items: [i], sources: [i.source], at: i.published }; });
    } else {
      var items = filterItems(state.data.items, { scope: state.scope, cat: state.cat, q: state.q, lang: state.prefs.lang, muted: state.muted });
      groups = groupClusters(items);
      if (state.cat === 'top') groups = topGroups(groups, now);
      if (state.cat === 'all' && !state.q) pick = pickHero(groups, now);
      if (state.since && state.cat === 'all') {
        var fresh = groups.filter(function (g) { return Date.parse(g.at) > state.since; }).length;
        if (fresh) {
          var p = $('newpill'); p.hidden = false; p.textContent = fresh + ' new since you last looked. ';
          if (fresh > 25) { var j = el('button', 'jump', 'See only the big ones'); j.addEventListener('click', function () { goTo('brief'); }); p.appendChild(j); }
        }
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
    if (state.cat === 'top') visible.forEach(function (g) { list.appendChild(rowCard({ group: g }, now)); });
    else buildTimeline(visible, now).forEach(function (e) {
      list.appendChild(e.type === 'day' ? el('h2', 'day', e.label) : rowCard(e, now));
    });
    if (groups.length > state.shown) { $('more').hidden = false; }
  }

  // ---------- colours ----------
  var PALETTES = [['tide', 'Tide'], ['wire', 'Wire'], ['ember', 'Ember'], ['violet', 'Violet'], ['graphite', 'Graphite'], ['moss', 'Moss']];
  var lastLook = '';

  function applyTheme() {
    var r = document.documentElement, th = state.prefs.theme;
    if (!PALETTES.some(function (p) { return p[0] === state.prefs.palette; })) state.prefs.palette = 'tide';
    var look = [th, state.prefs.palette, state.prefs.text].join('|');
    if (look === lastLook) return;
    lastLook = look;
    if (th === 'amoled') r.setAttribute('data-theme', 'dark');
    else if (th === 'auto' || th === 'autoamoled') r.removeAttribute('data-theme');
    else r.setAttribute('data-theme', th);
    if (th === 'amoled' || th === 'autoamoled') r.setAttribute('data-amoled', '1'); else r.removeAttribute('data-amoled');
    r.setAttribute('data-palette', state.prefs.palette);
    r.setAttribute('data-text', ['s', 'm', 'l', 'xl'].indexOf(state.prefs.text) === -1 ? 'm' : state.prefs.text);
    showColors();
  }
  function showColors() {
    var bg = getComputedStyle(document.documentElement).getPropertyValue('--paper').trim();
    if (bg) Array.prototype.forEach.call(document.querySelectorAll('meta[name="theme-color"]'), function (m) { m.setAttribute('content', bg); });
    pushColors();
  }

  // Inside the Android app: the widget, the article reader and the alerts use the colours this page shows right now.
  function pushColors() {
    if (!Native.app || !document.body) return;
    try {
      var probe = el('i');
      probe.style.cssText = 'position:absolute;visibility:hidden';
      document.body.appendChild(probe);
      var hex = function (name) {
        probe.style.color = 'var(--' + name + ')';
        var s = getComputedStyle(probe).color, m = s.match(/[\d.]+/g) || [], k = s.indexOf('color(') === 0 ? 255 : 1;
        return '#' + [0, 1, 2].map(function (i) { return ('0' + Math.max(0, Math.min(255, Math.round(+m[i] * k))).toString(16)).slice(-2); }).join('');
      };
      var o = { paper: hex('paper'), panel: hex('panel'), ink: hex('ink'), muted: hex('muted'), rail: hex('rail'), accent: hex('accent'), accentInk: hex('accent-ink'), link: hex('blue'),
        text: state.prefs.text };
      document.body.removeChild(probe);
      Native.theme(o);
    } catch (e) { /* the widget keeps its last colours */ }
  }

  function buildPalettes() {
    var box = $('pal'); box.textContent = '';
    PALETTES.forEach(function (p) {
      var b = el('button', 'p-' + p[0]);
      b.type = 'button';
      add(b, add(el('span', 'sw'), el('i'), el('i'), el('i')), el('span', '', p[1]));
      b.setAttribute('aria-pressed', String(state.prefs.palette === p[0]));
      b.addEventListener('click', function () { state.prefs.palette = p[0]; store.set('prefs', state.prefs); applyTheme(); buildPalettes(); });
      box.appendChild(b);
    });
  }

  // ---------- alerts ----------
  function syncAlerts() {
    if (!Native.alerts) return;
    Native.call('setAlerts', { cfg: JSON.stringify(Object.assign({}, state.alerts, { follow: state.follow })) }).catch(function () {});
  }
  function askPermission(byHand) {
    return Native.call('ask', { settings: !!byHand }).then(function (r) { state.app.perm = r.perm; if (state.scope === 'brief' && window.scrollY < 50) render(); showAlertNote(); }, function () {});
  }
  function readApp() {
    return Native.call('state').then(function (r) {
      var before = trouble() + oldApp();
      state.app.build = r.build || 0; state.app.perm = r.perm; state.app.last = r.last || 0; state.app.late = r.late || 0; state.app.free = !!r.free;
      if (before !== trouble() + oldApp() && state.scope === 'brief' && window.scrollY < 50) render();     // the card on top has to come or go
      showAlertNote();
      return r;
    }, function () { return null; });
  }
  // what the notification or widget asked for, and stories saved from a notification
  function takeLaunch() {
    if (!Native.alerts) return Promise.resolve();
    return Native.call('launch').then(function (r) {
      var saves = []; try { saves = JSON.parse(r.saves || '[]'); } catch (e) { /* ignore */ }
      if (saves.length) {
        saves.forEach(function (s) { if (!state.saved.some(function (x) { return x.link === s.link; })) state.saved.unshift(Object.assign({ cats: ['top'], lang: 'en', summary: '', img: '' }, s)); });
        store.set('saved', state.saved.slice(0, 200)); renderScopes();
      }
      if (!r.view) return;
      closeAll();
      state.scope = 'brief'; state.cat = 'all'; state.sec = 'all';
      state.land = r.view === 'brief' ? null : { view: r.view, what: r.story };
      useWaiting(); land(); load();
    }, function () {});
  }
  // What an alert is about can be newer than the news the app still holds. So until new data is in, or until you touch the
  // screen, the place the alert asked for is shown again with whatever arrives.
  function land() {
    if (!state.land || state.scope !== 'brief') return;
    if (state.land.view === 'story') showStory(state.land, 0);
    if (state.land.view === 'follow') showWord(state.land, 0);
  }
  // A story can get another number while it grows. Its first report keeps the same one, so that finds it again.
  function findStory(stories, items, ids) {
    items.forEach(function (i) { if (ids.indexOf(i.id) !== -1) ids = ids.concat([i.tp, i.cl]); });
    ids = ids.filter(Boolean);
    return stories.filter(function (x) { return ids.indexOf(x.id) !== -1 || (x.tp && ids.indexOf(x.tp) !== -1); })[0];
  }
  function showWord(goal, tries) {
    if (state.land !== goal) return;
    var card = Array.prototype.filter.call(document.querySelectorAll('.followcard'), function (c) { return c.dataset.word === goal.what; })[0];
    if (card) window.scrollTo(0, card.getBoundingClientRect().top + window.scrollY - 70);
    else if (tries < 25) setTimeout(function () { showWord(goal, tries + 1); }, 400);
  }
  function showStory(goal, tries) {
    if (state.land !== goal) return;
    var s = state.brief && findStory(state.brief.stories, state.data ? state.data.items : [], goal.what.split(','));
    if (!s) { if (tries < 25) setTimeout(function () { showStory(goal, tries + 1); }, 400); return; }
    var key = storyKey(s);
    state.open['s:' + key] = 1;
    if (state.visit[key]) { state.visit = Object.assign({}, state.visit); delete state.visit[key]; }
    render();
    var card = document.querySelector('.story[data-key="' + key + '"]');
    if (card) window.scrollTo(0, card.getBoundingClientRect().top + window.scrollY - 70);
  }

  function times(sel, from, to, off) {
    if (sel.options.length) return;
    if (off) sel.appendChild(new Option('Off', ''));
    for (var m = from; m <= to; m += 30) { var t = ('0' + Math.floor(m / 60) % 24).slice(-2) + ':' + ('0' + m % 60).slice(-2); sel.appendChild(new Option(t, t)); }
  }
  var MANY = { 1: 'Up to 3 a day. Only what almost every outlet is reporting.', 2: 'About 6 a day.', 3: 'Up to 20 a day.' };
  function showMany() { $('al-many').textContent = MANY[$('al-level').value] + ' Never more than two at once.'; }
  function showAlertNote() {
    var n = $('al-note'), p = state.app.perm;
    n.textContent = Native.alerts ? (p === 'granted' ? trouble() : 'Android is blocking alerts from Gist. Tap "Allow alerts" to fix that.')
      : Native.app ? 'This build of the app cannot send alerts yet. On your laptop, run "Update Gist" to get them.' : 'Alerts work in the Gist Android app.';
    n.hidden = !n.textContent;
    $('al-box').hidden = !Native.alerts;
    $('al-allow').hidden = !Native.alerts || p === 'granted';
    $('al-ontime').hidden = p !== 'granted' || !trouble();
    $('al-test').hidden = p !== 'granted';
    var u = $('app-update');
    u.hidden = !(state.app.build && state.app.newest > state.app.build);
    u.textContent = 'App update ready: build ' + state.app.newest + ' (this is ' + state.app.build + '). On your laptop, run "Update Gist".';
    $('app-build').textContent = !state.app.build ? '' : 'Gist for Android, build ' + state.app.build +
      (p === 'granted' && state.app.last ? '. Last look for alerts: ' + timeAgo(new Date(state.app.last).toISOString(), Date.now()) + '.' : '');
  }
  function showFollow() {
    var box = $('fo-list'); box.textContent = '';
    state.follow.forEach(function (w) {
      var b = el('button', 'fochip', w); b.type = 'button';
      b.appendChild(el('span', 'x', '×')); b.setAttribute('aria-label', 'Stop following ' + w);
      b.addEventListener('click', function () { setFollow(w, false); showFollow(); });
      box.appendChild(b);
    });
    $('fo-hint').textContent = state.follow.length ? '' : 'A company, person, place or team. New reports that name it show up in your brief' + (Native.alerts ? ', and you get an alert.' : '.');
  }

  // ---------- dialogs ----------
  function openDialog(d) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); syncBack(); }

  // The back gesture first closes what is open, then goes to the Brief, and only then leaves the app.
  var backOn = false;
  function syncBack() {
    var on = !!document.querySelector('dialog[open]') || !$('searchrow').hidden || state.scope !== 'brief';
    if (on === backOn) return;
    backOn = on;
    if (Native.alerts) Native.call('back', { on: on }).catch(function () {});
  }
  function closeAll() {
    var d = document.querySelector('dialog[open]'), any = !!d || !$('searchrow').hidden;
    if (d) d.close(); else if (any) $('btn-search').click();
    return any;
  }
  function goBack() { if (!closeAll() && state.scope !== 'brief') goTo('brief'); syncBack(); }

  function openSettings() {
    var a = state.alerts;
    $('set-lang').value = state.prefs.lang;
    $('set-theme').value = state.prefs.theme;
    $('set-hi').value = state.prefs.hiOriginal ? 'orig' : 'en';
    $('set-text').value = state.prefs.text;
    buildPalettes();
    $('set-images').checked = !!state.prefs.images;
    $('set-muted-clear').checked = false;
    $('set-muted-clear').parentNode.hidden = !state.muted.length;
    $('muted-list').textContent = state.muted.length ? 'Muted: ' + state.muted.join(', ') : 'To mute a source, tap its name on any story.';
    times($('al-am'), 330, 660, true); times($('al-pm'), 1020, 1380, true); times($('al-q0'), 1260, 1530, false); times($('al-q1'), 300, 600, false);
    $('al-on').checked = a.on; $('al-level').value = String(a.level); $('al-w').checked = a.w; $('al-i').checked = a.i; $('al-fun').checked = a.fun;
    $('al-am').value = a.am; $('al-pm').value = a.pm; $('al-q0').value = a.q0; $('al-q1').value = a.q1;
    showMany(); showAlertNote(); showFollow();
    readApp();
    openDialog($('dlg-settings'));
    $('dlg-settings').scrollTop = 0;
  }

  function closeSettings() {
    var p = state.prefs, before = JSON.stringify([p, state.muted, state.alerts]);
    p.lang = $('set-lang').value; p.theme = $('set-theme').value; p.text = $('set-text').value;
    p.hiOriginal = $('set-hi').value === 'orig'; p.images = $('set-images').checked;
    if ($('set-muted-clear').checked) { state.muted = []; store.set('muted', []); }
    state.alerts = { on: $('al-on').checked, level: +$('al-level').value, w: $('al-w').checked, i: $('al-i').checked, fun: $('al-fun').checked,
      am: $('al-am').value, pm: $('al-pm').value, q0: $('al-q0').value, q1: $('al-q1').value };
    store.set('prefs', p); store.set('alerts', state.alerts); syncAlerts();
    if ($('fo-add').value.trim()) addFollow();
    if (before !== JSON.stringify([p, state.muted, state.alerts]) || state.scope === 'brief') render();
  }
  function addFollow() { var i = $('fo-add'); i.value.split(',').forEach(function (w) { setFollow(w, true); }); i.value = ''; showFollow(); }

  function openStatus() {
    var d = state.data; if (!d) return;
    var now = Date.now();
    $('status-summary').textContent = 'Updated ' + timeAgo(d.generated, now) + '. Stories with several outlets stay for ' + d.retain_hours + ' hours, single reports for about a day. When a source fails, its older stories stay until they expire.';
    var ul = $('status-list'); ul.textContent = '';
    d.sources.slice().sort(function (a, b) { return a.ok - b.ok; }).forEach(function (s) {
      var left = add(el('div'), el('span', '', s.name + ', ' + (CATS[s.category] || s.category)));
      if (!s.ok) left.appendChild(el('small', '', (s.error || 'failed') + (s.last_ok ? ', last worked ' + timeAgo(s.last_ok, now) : ', never worked')));
      ul.appendChild(add(el('li'), left, el('span', s.ok ? 'ok' : 'fail', s.ok ? s.count + ' stories' : 'failing')));
    });
    openDialog($('dlg-status'));
  }

  // ---------- events ----------
  function wire() {
    $('btn-refresh').addEventListener('click', function () { if (state.waiting) useWaiting(); load(true); });
    $('fresh').addEventListener('click', useWaiting);
    $('hush').addEventListener('click', function () { Native.call('hush').catch(function () {}); });
    $('btn-settings').addEventListener('click', openSettings);
    $('status').addEventListener('click', openStatus);
    $('more').addEventListener('click', function () { state.shown += PAGE; render(); });
    $('btn-search').addEventListener('click', function () {
      var row = $('searchrow'); row.hidden = !row.hidden;
      $('btn-search').setAttribute('aria-expanded', String(!row.hidden));
      if (!row.hidden) $('q').focus(); else { $('q').value = ''; state.q = ''; render(); }
      syncBack();
    });
    $('q').addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { $('btn-search').click(); $('btn-search').focus(); }
    });
    var t = null;
    $('q').addEventListener('input', function (e) {
      clearTimeout(t); t = setTimeout(function () { state.q = e.target.value; state.shown = PAGE; render(); }, 150);
    });
    $('dlg-settings').addEventListener('close', closeSettings);
    $('dlg-settings').addEventListener('close', syncBack);
    $('dlg-status').addEventListener('close', syncBack);
    window.addEventListener('gistback', goBack);
    window.addEventListener('gistvoice', voiceMoved);
    $('al-level').addEventListener('change', showMany);
    $('al-allow').addEventListener('click', function () { askPermission(true); });
    $('al-ontime').addEventListener('click', function () { Native.call('background').catch(function () {}); });
    $('al-test').addEventListener('click', function () { Native.call('test').catch(function () {}); });
    $('al-sys').addEventListener('click', function () { Native.call('openSettings').catch(function () {}); });
    $('al-widget').addEventListener('click', function () { Native.call('addWidget').catch(function () {}); });
    $('fo-btn').addEventListener('click', addFollow);
    $('fo-add').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); addFollow(); } });

    var leave = function () { store.set('lastVisit', Date.now()); };
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') { leave(); return; }
      if (startVisit(Date.now())) { state.waiting = null; $('fresh').hidden = true; render(); window.scrollTo(0, 0); }
      pushColors(); takeLaunch(); load(); if (Native.can('voice')) voiceMoved();
      if (Native.alerts) readApp();
    });
    window.addEventListener('pagehide', leave);
    window.addEventListener('online', function () { load(); });
    window.addEventListener('gistlaunch', takeLaunch);     // a notification was tapped while the app was open
    ['touchstart', 'wheel', 'keydown'].forEach(function (e) { window.addEventListener(e, function () { state.land = null; }, { passive: true }); });
    if (window.matchMedia) {
      var dark = window.matchMedia('(prefers-color-scheme: dark)');
      if (dark.addEventListener) dark.addEventListener('change', function () { setTimeout(showColors, 50); });
    }
    setInterval(function () { if (document.visibilityState === 'visible') load(); }, 4 * 60000);
  }

  // Inside the Android app, open stories in the built-in reader (ad blocking, clean text).
  if (Native.app || /; wv\)/.test(navigator.userAgent)) {
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[href]');
      if (!a || !/^https?:\/\//i.test(a.href) || a.origin === location.origin) return;
      e.preventDefault();
      if (Native.alerts) Native.call('open', { url: a.href, title: a.textContent, source: a.dataset.src || '' }).catch(function () {});
      else location.href = 'gist-read://open?u=' + encodeURIComponent(a.href);
    }, true);
  }

  startVisit(Date.now());
  wire();
  render();
  Promise.all([getSaved('brief'), getSaved('news')]).then(function (d) {
    if (d[0] && !state.brief) state.brief = d[0];
    if (d[1] && !state.data) state.data = d[1];
    if (d[0] || d[1]) render();
    return load();
  });
  if (Native.alerts) {
    syncAlerts();
    readApp().then(function (r) {
      if (r && state.alerts.on && r.perm === 'prompt' && !store.get('askedAlerts', false)) { store.set('askedAlerts', true); return askPermission(false); }
    }).then(takeLaunch);
  }
  if ('serviceWorker' in navigator) { navigator.serviceWorker.register('sw.js').catch(function () { /* app still works online */ }); }
})();
