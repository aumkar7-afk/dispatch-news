// Runs inside a publisher's page after Readability.js. Returns the article as JSON, or "none" when there is no real text.
// Tried on about 80 saved pages from all outlets: every rule takes away something that one of them leaves in its articles.
(function () {
  try {
    var doc = document.cloneNode(true), box;
    var all = function (root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); };
    var drop = function (e) { if (e.parentNode) e.parentNode.removeChild(e); };
    var text = function (e) { return e ? (e.textContent || '').replace(/\s+/g, ' ').trim() : ''; };
    var meta = function (sel) { var m = doc.querySelector(sel); return m ? (m.getAttribute('content') || '') : ''; };
    // how much of the text is links, 0 to 1
    var linked = function (e) { return all(e, 'a').reduce(function (n, a) { return n + text(a).length; }, 0) / (text(e).length || 1); };
    var MEDIA = 'img,picture,video,iframe,svg image';
    // file names of pictures that show nothing
    var EMPTY = /(^|[\/_-])(1x1|spacer|blank|pixel|transparent|placeholder|default|fallback|logo)[\w-]*(\.\w+)?($|\?)/i;
    var DATE = /(\d{1,2}(st|nd|rd|th)? )?\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2}(st|nd|rd|th)?,? )?20\d\d/i;

    var img = meta('meta[property="og:image"]');
    if (EMPTY.test(img)) img = '';
    var h1 = text(doc.querySelector('h1'));
    var by = text(doc.querySelector('[rel="author"],[itemprop="author"] [itemprop="name"],[class*="author-name" i]'));

    // ---------- before Readability looks at the page ----------
    // words for screen readers only ("Image source"), buttons, badges, boxes with links to other articles. Never something big:
    // some sites use such a name for the whole article.
    all(doc, ['visually-hidden', 'visuallyhidden', 'toggle-caption', 'hide-caption', 'also-read', 'alsoread', 'read-more', 'readmore', 'more-on',
      'related', 'recommend', 'newsletter', 'prefer'].map(function (n) { return '[class*="' + n + '" i]'; }).join(',')
      + ',.sr-only,.screen-reader-text,[data-component*="byline" i],[data-testid*="byline" i],a[href*="google.com/preferences"],img[src*="prefer" i]')
      .forEach(function (e) { if (text(e).length < 400 && all(e, 'p').length < 3 && !e.querySelector('h1')) drop(e); });

    // pictures that wait for a script to load them: take the address from where the script would find it
    all(doc, 'img').forEach(function (e) {
      var src = e.getAttribute('src') || '', real = '';
      if (/^https?:|^\//.test(src) && !EMPTY.test(src)) return;
      [e].concat(e.parentNode && e.parentNode.tagName === 'PICTURE' ? all(e.parentNode, 'source') : []).forEach(function (n) {
        Array.prototype.slice.call(n.attributes).forEach(function (a) {
          if (real || /^(href|src|alt|title)$/i.test(a.name)) return;
          var u = a.value.split(/,\s+/).map(function (x) { return x.trim().split(/\s+/); }).filter(function (x) { return /^https?:\/\/|^\/\w/.test(x[0]) && !EMPTY.test(x[0]); });
          var fit = u.filter(function (x) { return parseInt(x[1], 10) <= 1300; });     // of several sizes the largest that suits a phone
          if (u.length) real = (fit.length ? fit[fit.length - 1] : u[0])[0].replace(/\$\{formatId\}/, '605').replace(/\{width\}/, '1200');
        });
      });
      if (!real) { if (!e.getAttribute('srcset')) drop(e); return; }
      e.setAttribute('src', real);
      e.removeAttribute('srcset');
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
    box = document.implementation.createHTMLDocument('').createElement('div');
    box.innerHTML = art.content;

    // ---------- afterwards ----------
    // icons, cards that lead to other articles, lists of nothing but links (tags, "recommended stories")
    all(box, 'img').forEach(function (e) {
      var w = parseInt(e.getAttribute('width'), 10), h = parseInt(e.getAttribute('height'), 10);
      if (/\/icons?\/|icon-|\/svg\//i.test(e.getAttribute('src')) || /^(ai briefing|logo|icon)/i.test(e.alt) || (w < 60 && h < 60)) drop(e);
    });
    all(box, 'a').forEach(function (a) { if (a.querySelector('h2,h3,h4') || (a.querySelector('img') && text(a).length > 20)) drop(a); });
    all(box, 'ul,ol').forEach(function (l) {
      var rows = all(l, 'li').length;
      if (text(l) && (linked(l) > 0.8 || (rows > 2 && all(l, 'img').length > rows * 0.6))) drop(l);     // or a list of videos
    });

    // everything from here on is no longer the article
    var END = /^(about the authors?|must watch|featured video of the day|fund independent fact-checking|support our work|in:|tags:?|topics:?|most read|you may also like|related (stories|articles|topics|coverage))$/i;
    all(box, 'p,h2,h3,h4,h5,div,span,strong').forEach(function (e) {
      if (!e.parentNode || !END.test(text(e))) return;
      var r = box.ownerDocument.createRange();
      r.setStart(box, 0);
      r.setEndBefore(e);
      if (r.toString().length < text(box).length * 0.5) return;
      for (var x = e; x && x !== box; x = x.parentNode) while (x.nextSibling) x.parentNode.removeChild(x.nextSibling);
      drop(e);
    });

    var ALONE = /^[-\s_.|:()\u2013\u2014\u2022]*(by|share|save|watch|watch now|listen|play|live|ends?|verts|embed|download|advertisement|published|updated|copy link|follow us|comments?|read more|related|see (less|more|all)|next story|related keywords|reading time .*|popular (reads|in .{2,20})|image source|image caption|your browser does not support .*|to view this video please enable javascript.*|listen to this article.*|\d\d:\d\d|)[-\s_.|:()\u2013\u2014\u2022]*$/i;
    var STARTS = /^(also read|read also|read more|also watch|also see|see also|read ?\||watch ?\||more from|read full story|story continues below|sign up (for|to)|subscribe to|follow us on|recommended stories|more on this story|click here to)\b/i;
    all(box, 'p,h2,h3,h4,h5,li,div,span,strong').forEach(function (e) {
      var t = text(e);
      if (!t || e.querySelector('img,picture,video,iframe,table')) return;
      if (t.length < 180 && (ALONE.test(t) || STARTS.test(t))) drop(e);
    });

    // "Published - December 29, 2026 02:47 pm IST": the reader shows the date itself
    all(box, 'p').forEach(function (p) {
      var t = text(p);
      if (p.querySelector(MEDIA)) return;
      if (t.length < 100 && DATE.test(t) && t.replace(DATE, '').replace(/\b(first|last|published|updated|posted|on|at|am|pm|ist|gmt|utc|bst|cet|est|edt|et|pst|(mon|tues|wednes|thurs|fri|satur|sun)day)\b/gi, '').replace(/[^a-z]/gi, '').length < 22) drop(p);
      // a line with nothing but the photographer belongs to the picture
      else if (t.length < 90 && /(getty images|reuters|afp|associated press|ap photo|bloomberg|shutterstock)\W*$/i.test(t) && (/[|\/]| via /.test(t) || t.length < 30)) {
        var f = p.ownerDocument.createElement('figcaption');
        f.textContent = t;
        p.parentNode.replaceChild(f, p);
      }
    });

    // the picture first, then its words. No words without a picture (a video that did not come along).
    all(box, 'figure').forEach(function (f) {
      var m = f.querySelector(MEDIA);
      if (!m) { drop(f); return; }
      while (m.parentNode !== f) m = m.parentNode;
      if (m !== f.firstElementChild) f.insertBefore(m, f.firstChild);
    });
    all(box, 'figcaption').forEach(function (f) {
      if (f.closest('figure')) return;
      var before = f.previousElementSibling || f.parentNode.previousElementSibling;
      if (!(before && (before.matches(MEDIA) || before.querySelector(MEDIA)))) drop(f);
    });

    // the headline on the page, unless the first h1 is the name of the site
    var title = h1.length > 12 && (document.title + ' ' + art.title).indexOf(h1.slice(0, 25)) !== -1 ? h1 : art.title || document.title;
    var head = box.querySelector('h1,h2');
    if (head && h1 && text(head) === h1) drop(head);     // the reader shows the headline itself
    var n = text(box).length;
    if (n < 350) return 'none';
    return JSON.stringify({ title: title, by: (art.byline || by).replace(/\s+/g, ' ').replace(DATE, '').trim(), site: art.siteName || '',
      at: art.publishedTime || meta('meta[property="article:published_time"]'), lang: document.documentElement.lang || '', dir: art.dir || '', html: box.innerHTML,
      img: box.querySelector('img,picture,video,figure') ? '' : img, chars: n });
  } catch (e) { return 'none'; }
})();
