// Runs inside a publisher's page after Readability.js. Returns the article as JSON, or "none" when there is no real text.
(function () {
  try {
    var doc = document.cloneNode(true);
    var all = function (root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); };
    var drop = function (e) { if (e.parentNode) e.parentNode.removeChild(e); };
    var text = function (e) { return e ? (e.textContent || '').replace(/\s+/g, ' ').trim() : ''; };
    var meta = function (sel) { var m = doc.querySelector(sel); return m ? (m.getAttribute('content') || '') : ''; };
    var MEDIA = 'img,picture,video,iframe,svg image';
    var EMPTY = /(^|[\/_-])(1x1|spacer|blank|pixel|transparent|placeholder|default|fallback|logo)[\w-]*(\.\w+)?($|\?)/i;     // file names of pictures that show nothing
    var img = meta('meta[property="og:image"]');
    if (EMPTY.test(img) || /_default_/.test(img)) img = '';
    var h1 = text(doc.querySelector('h1'));
    var by = text(doc.querySelector('[rel="author"],[itemprop="author"] [itemprop="name"],[class*="author-name" i]'));

    // words meant for screen readers only ("Image source", "external"), buttons for captions, badges
    all(doc, '[class*="visually-hidden" i],[class*="visuallyhidden" i],.sr-only,.screen-reader-text,[class*="toggle-caption" i],[class*="hide-caption" i],'
      + '[data-component*="byline" i],[data-testid*="byline" i],a[href*="google.com/preferences"],[class*="preferred" i],img[alt*="preferred" i],img[src*="preferred" i]')
      .forEach(function (e) { if (text(e).length < 200) drop(e); });
    // pictures that wait for a script to load them: take the real address from where the script would find it
    all(doc, 'img').forEach(function (e) {
      var src = e.getAttribute('src') || '';
      if (/^https?:|^\//.test(src) && !EMPTY.test(src)) return;
      var from = [e].concat(e.parentNode && e.parentNode.tagName === 'PICTURE' ? all(e.parentNode, 'source') : []), real = '';
      from.forEach(function (n) {
        Array.prototype.slice.call(n.attributes).forEach(function (a) {
          var u = (/^\s*(https?:\/\/[^\s,]+|\/[^\s,]+)/.exec(a.value) || [])[1];
          if (!real && u && !/^(href|src|alt|title)$/i.test(a.name) && !EMPTY.test(u)) real = u.replace(/\{width\}/g, '1200').replace(/[{}]/g, '');
        });
      });
      if (!real) { if (!e.getAttribute('srcset')) drop(e); return; }
      e.setAttribute('src', real);
      if (e.parentNode.tagName === 'PICTURE') all(e.parentNode, 'source').forEach(drop);
    });
    // many sites write captions as ordinary paragraphs
    all(doc, '[class*="caption" i]').forEach(function (e) {
      if (!e.parentNode || !/^(DIV|P|SPAN|SECTION|ASIDE)$/.test(e.tagName) || (e.closest && e.closest('figcaption'))) return;
      if (e.querySelector('img,picture,video,iframe,figure,figcaption,h1,h2,h3') || text(e).length > 600) return;
      var credits = all(e, '[class*="credit" i]');
      if (credits.length > 1) drop(credits[credits.length - 1]);
      var f = doc.createElement('figcaption');
      f.innerHTML = e.innerHTML;
      e.parentNode.replaceChild(f, e);
    });

    var art = new Readability(doc, { charThreshold: 250, keepClasses: false }).parse();
    if (!art || !art.content) return 'none';
    var box = document.implementation.createHTMLDocument('').createElement('div');
    box.innerHTML = art.content;
    // the words under a video that did not come along
    all(box, 'figure').forEach(function (f) { if (!f.querySelector(MEDIA)) drop(f); });
    all(box, 'figcaption').forEach(function (f) {
      if (f.closest('figure')) return;
      var before = f.previousElementSibling || f.parentNode.previousElementSibling;
      if (!(before && (before.matches(MEDIA) || before.querySelector(MEDIA)))) drop(f);
    });
    // a date line on top. The reader shows the date itself.
    all(box, 'p').slice(0, 8).forEach(function (p) {
      if (/^((first )?published|updated)?( on)?[:\s]*((mon|tues|wednes|thurs|fri|satur|sun)day,? )?(\d{1,2} )?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2}, )?20\d\d\b/i.test(text(p)) && text(p).length < 90) drop(p);
    });
    var ALONE = /^(by|share|save|watch|listen|play|advertisement|published|updated|copy link|follow us|comments?|read more|related|image source,?|image caption,?)$/i;
    var STARTS = /^(also read|read also|read more|also watch|read full story|story continues below|sign up (for|to)|subscribe to|follow us on|recommended stories|more on this story|click here to)\b/i;
    all(box, 'p,h2,h3,h4,h5,li,div,span,strong').forEach(function (e) {
      var t = text(e);
      if (e.querySelector('img,picture,video,iframe,table')) return;
      if (ALONE.test(t) || (t.length < 180 && STARTS.test(t))) drop(e);
    });
    // the headline on the page, unless the first h1 is the name of the site
    var title = h1.length > 12 && (document.title + ' ' + art.title).indexOf(h1.slice(0, 25)) !== -1 ? h1 : art.title || document.title;
    var head = box.querySelector('h1,h2');
    if (head && h1 && text(head) === h1) drop(head);     // the reader shows the headline itself
    var n = text(box).length;
    if (n < 350) return 'none';
    return JSON.stringify({ title: title, by: art.byline || by, site: art.siteName || '', at: art.publishedTime || meta('meta[property="article:published_time"]'),
      lang: document.documentElement.lang || '', dir: art.dir || '', html: box.innerHTML, img: box.querySelector('img,picture,video,figure') ? '' : img, chars: n });
  } catch (e) { return 'none'; }
})();
