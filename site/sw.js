// BUILD is replaced by the workflow with a hash of the app files, so old caches are cleared when the app changes.
var BUILD = '__BUILD__';
var SHELL = 'dispatch-shell-' + BUILD;
var DATA = 'dispatch-data';
var FILES = ['./', 'index.html', 'style.css', 'app.js', 'manifest.webmanifest', 'icons/icon-192.png', 'icons/icon-512.png',
  'fonts/newsreader-latin-opsz-normal.woff2', 'fonts/schibsted-grotesk-latin-wght-normal.woff2'];

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(SHELL).then(function (c) { return c.addAll(FILES); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== SHELL && k !== DATA; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== location.origin) return; // publisher images etc. go straight to the network

  // the tiny freshness check must never be cached
  if (url.pathname.indexOf('data/meta.json') !== -1) return;

  // news data: network first, last copy when offline
  if (url.pathname.indexOf('data/news.json') !== -1) {
    e.respondWith(fetch(req).then(function (res) {
      var copy = res.clone();
      caches.open(DATA).then(function (c) { c.put('data/news.json', copy); });
      return res;
    }).catch(function () { return caches.open(DATA).then(function (c) { return c.match('data/news.json'); }); }));
    return;
  }

  // fonts and icons never change under the same name: cache first
  if (/\.(woff2|png)$/.test(url.pathname)) {
    e.respondWith(caches.match(req).then(function (hit) {
      return hit || fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(SHELL).then(function (c) { c.put(req, copy); });
        return res;
      });
    }));
    return;
  }

  // the app itself (page, css, js): always ask the server first so a new version shows on the next open,
  // 'no-cache' makes the browser revalidate instead of reusing its own 10 minute copy. Offline: use the saved copy.
  e.respondWith(fetch(req.url, { cache: 'no-cache' }).then(function (res) {
    if (res.ok) { var copy = res.clone(); caches.open(SHELL).then(function (c) { c.put(req, copy); }); }
    return res;
  }).catch(function () {
    return caches.match(req, { ignoreSearch: true }).then(function (hit) { return hit || caches.match('index.html'); });
  }));
});
