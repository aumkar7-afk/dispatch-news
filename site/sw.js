// BUILD is replaced by the workflow with a hash of the app files, so the cache only changes when the app changes.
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

  if (url.pathname.indexOf('data/news.json') !== -1) {
    // network first, fall back to the last copy so the app works offline
    e.respondWith(fetch(req).then(function (res) {
      var copy = res.clone();
      caches.open(DATA).then(function (c) { c.put('data/news.json', copy); });
      return res;
    }).catch(function () { return caches.open(DATA).then(function (c) { return c.match('data/news.json'); }); }));
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(function (hit) { return hit || fetch(req); }));
});
