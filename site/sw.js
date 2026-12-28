// BUILD is replaced by the workflow with a hash of the app files, so old caches are cleared when the app changes.
var BUILD = '__BUILD__';
var SHELL = 'dispatch-shell-' + BUILD;
var DATA = 'dispatch-data';
var FILES = ['./', 'index.html', 'style.css?v=' + BUILD, 'app.js?v=' + BUILD, 'manifest.webmanifest', 'icons/icon-192.png', 'icons/icon-512.png',
  'fonts/newsreader-latin-opsz-normal.woff2', 'fonts/schibsted-grotesk-latin-wght-normal.woff2'];
var PATIENCE = 1500;   // on a slow connection, show the saved page after this long instead of a blank screen

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(SHELL).then(function (c) {
    return c.addAll(FILES.map(function (f) { return new Request(f, { cache: 'reload' }); }));
  }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== SHELL && k !== DATA; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function keep(name, key, res) {
  if (res && res.ok) { var copy = res.clone(); caches.open(name).then(function (c) { c.put(key, copy); }); }
  return res;
}

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== location.origin) return; // publisher images etc. go straight to the network

  // news data: network first, last copy when offline. meta.json is the freshness check and is never kept.
  var data = url.pathname.match(/data\/(news|brief)\.json$/);
  if (data) {
    var key = 'data/' + data[1] + '.json';
    e.respondWith(fetch(req).then(function (res) { return keep(DATA, key, res); })
      .catch(function () { return caches.open(DATA).then(function (c) { return c.match(key); }).then(function (hit) { return hit || Response.error(); }); }));
    return;
  }
  if (url.pathname.indexOf('/data/') !== -1) return;

  // files whose name changes with their content, fonts and icons: saved copy first
  if (url.search.indexOf('v=') !== -1 || /\.(woff2|png)$/.test(url.pathname)) {
    e.respondWith(caches.match(req).then(function (hit) { return hit || fetch(req).then(function (res) { return keep(SHELL, req, res); }); }));
    return;
  }

  // the page itself: the server first, so a new version shows on the next open
  var net = fetch(req.url, { cache: 'no-cache' }).then(function (res) { return keep(SHELL, req.mode === 'navigate' ? 'index.html' : req, res); });
  e.respondWith(caches.match(req.mode === 'navigate' ? 'index.html' : req, { ignoreSearch: true }).then(function (hit) {
    if (!hit) return net;
    return Promise.race([net, new Promise(function (ok) { setTimeout(function () { ok(hit); }, PATIENCE); })]).catch(function () { return hit; });
  }));
  e.waitUntil(net.catch(function () {}));
});
