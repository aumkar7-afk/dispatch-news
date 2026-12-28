(function () {
  try {
    if (window.__gistSweep) return;
    window.__gistSweep = 1;
    var WALL = /ad[- ]?block|subscribe|cookie|consent|newsletter|sign up|accept all|allow all|turn off your/i;
    function unlock() {
      var d = document.documentElement, b = document.body;
      if (d) { d.style.setProperty('overflow', 'auto', 'important'); }
      if (b) { b.style.setProperty('overflow', 'auto', 'important'); b.style.setProperty('position', 'static', 'important'); }
    }
    function sweep() {
      var w = window.innerWidth, hgt = window.innerHeight, removed = false;
      var all = document.body ? document.body.querySelectorAll('div,section,aside,iframe,dialog') : [];
      for (var i = 0; i < all.length; i++) {
        var e = all[i], cs = getComputedStyle(e);
        if (cs.position !== 'fixed' && cs.position !== 'sticky') continue;
        var r = e.getBoundingClientRect();
        var big = r.width >= w * 0.85 && r.height >= hgt * 0.5;
        var banner = r.width >= w * 0.9 && r.height >= 40 && (r.top <= 5 || r.bottom >= hgt - 5);
        if (!big && !banner) continue;
        if (e.querySelector('article,main,video')) continue;
        var t = (e.innerText || '').slice(0, 600);
        if (e.tagName === 'IFRAME' || WALL.test(t)) { e.remove(); removed = true; }
      }
      if (removed) unlock();
    }
    var n = 0;
    var timer = setInterval(function () { sweep(); if (++n > 14) clearInterval(timer); }, 900);
  } catch (e) { }
})();
