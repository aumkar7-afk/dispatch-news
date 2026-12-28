// Runs inside a publisher's page after Readability.js. Returns the article as JSON, or "none" when there is no real text.
(function () {
  try {
    var meta = function (sel) { var m = document.querySelector(sel); return m ? (m.getAttribute('content') || '') : ''; };
    var img = meta('meta[property="og:image"]');
    var art = new Readability(document.cloneNode(true), { charThreshold: 250, keepClasses: false }).parse();
    var n = art && art.content ? (art.textContent || '').replace(/\s+/g, ' ').trim().length : 0;
    if (n < 350) return 'none';
    return JSON.stringify({ title: art.title || document.title, by: art.byline || '', site: art.siteName || '', at: art.publishedTime || meta('meta[property="article:published_time"]'),
      lang: document.documentElement.lang || '', dir: art.dir || '', html: art.content, img: /<img|<picture|<video|<figure/i.test(art.content) ? '' : img, chars: n });
  } catch (e) { return 'none'; }
})();
