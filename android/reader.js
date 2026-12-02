(function () {
  try {
    if (document.documentElement.getAttribute('data-gist-reader') === '1') return 'already';
    if (typeof Readability === 'undefined') return 'noengine';
    var art = new Readability(document.cloneNode(true), { charThreshold: 300 }).parse();
    if (!art || !art.content || (art.textContent || '').length < 600) return 'none';
    var css = 'html,body{margin:0;background:#0f1626;color:#e8edf5}' +
      'body{font:18px/1.65 Georgia,"Times New Roman",serif;padding:16px 18px 64px}' +
      'article{max-width:42rem;margin:0 auto}' +
      'h1{font-size:1.7rem;line-height:1.25;margin:.4em 0 .3em;color:#fff}' +
      '.by{color:#9fb0c8;font:14px/1.4 sans-serif;margin:0 0 1.2em}' +
      'img,video,svg{max-width:100%;height:auto;border-radius:8px}' +
      'figure{margin:1.2em 0}figcaption{color:#9fb0c8;font:13px/1.4 sans-serif}' +
      'a{color:#ffc83a}blockquote{border-left:3px solid #ffc83a;margin:1em 0;padding:.1em 1em;color:#c9d4e5}' +
      'pre,code{background:#1a2338;padding:.1em .3em;border-radius:4px;overflow:auto}' +
      'table{max-width:100%;display:block;overflow:auto}';
    document.head.innerHTML = '<meta name="viewport" content="width=device-width,initial-scale=1"><style>' + css + '</style>';
    var a = document.createElement('article');
    var h1 = document.createElement('h1');
    h1.textContent = art.title || document.title;
    var by = document.createElement('p');
    by.className = 'by';
    by.textContent = [art.byline, art.siteName].filter(Boolean).join(' - ');
    var c = document.createElement('div');
    c.innerHTML = art.content;
    a.appendChild(h1);
    if (by.textContent) a.appendChild(by);
    a.appendChild(c);
    document.body.removeAttribute('class');
    document.body.removeAttribute('style');
    document.body.innerHTML = '';
    document.body.appendChild(a);
    document.documentElement.setAttribute('data-gist-reader', '1');
    window.scrollTo(0, 0);
    return 'ok';
  } catch (e) { return 'error'; }
})();
