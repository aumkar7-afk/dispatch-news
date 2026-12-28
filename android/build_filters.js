// Builds the app's ad-blocking data from public filter lists (EasyList, EasyPrivacy, Fanboy, uBlock Origin, Peter Lowe).
// Usage: node build_filters.js <folder with downloaded lists> <output folder>
const fs = require('fs');
const path = require('path');
const dir = process.argv[2];
const out = process.argv[3];
// Always blocked, also when a list could not be downloaded
const domains = new Set(`doubleclick.net googlesyndication.com googleadservices.com adservice.google.com adnxs.com taboola.com outbrain.com criteo.com
criteo.net pubmatic.com rubiconproject.com openx.net casalemedia.com amazon-adsystem.com scorecardresearch.com moatads.com adsrvr.org smartadserver.com
teads.tv revcontent.com mgid.com zemanta.com popads.net propellerads.com exoclick.com juicyads.com adsterra.com hotjar.com quantserve.com chartbeat.net
permutive.com onesignal.com sharethrough.com`.split(/\s+/));
// Rules for single sites are only kept for sites you are likely to land on. All of them would slow every article down.
const SITES = `bbc.com bbc.co.uk theguardian.com aljazeera.com dw.com france24.com npr.org sky.com cbsnews.com go.com nbcnews.com cnbc.com euronews.com
thehindu.com thehindubusinessline.com hindustantimes.com ndtv.com indiatimes.com livemint.com indiatoday.in pib.gov.in boomlive.in altnews.in
indianexpress.com news18.com firstpost.com moneycontrol.com business-standard.com deccanherald.com telegraphindia.com theprint.in thewire.in scroll.in
reuters.com apnews.com cnn.com nytimes.com washingtonpost.com wsj.com ft.com economist.com bloomberg.com politico.com politico.eu axios.com time.com
forbes.com businessinsider.com theverge.com techcrunch.com wired.com arstechnica.com independent.co.uk telegraph.co.uk dailymail.co.uk thetimes.com
cbc.ca abc.net.au smh.com.au scmp.com japantimes.co.jp straitstimes.com dawn.com thedailystar.net kyivindependent.com timesofisrael.com haaretz.com
espn.com espncricinfo.com cricbuzz.com variety.com hollywoodreporter.com nature.com science.org wikipedia.org youtube.com`.split(/\s+/);
const likely = (h) => SITES.some((s) => h === s || h.endsWith('.' + s));
const generic = new Set();
const host = {};
const BAD = /:-abp-|:has-text|:xpath|:matches-|:upward|:nth-ancestor|:remove|:style|:contains|:min-text|:watch-attr|:others|:if|\+js|[{}<]/;
const SKIP_MARK = ['#@#', '#?#', '#$#', '#%#', '#@$#', '#@?#'];
for (const f of fs.readdirSync(dir)) {
  const lines = fs.readFileSync(path.join(dir, f), 'utf8').split(/\r?\n/);
  for (let l of lines) {
    l = l.trim();
    if (!l || l[0] === '!' || l[0] === '[') continue;
    if (f === 'peterlowe.txt') {
      if (/^[a-z0-9.-]+$/i.test(l) && l.indexOf('.') > 0) domains.add(l.toLowerCase());
      continue;
    }
    if (l.startsWith('@@')) continue;
    if (l.startsWith('||')) {
      const m = l.match(/^\|\|([a-z0-9.-]+)\^(?:\$(.*))?$/i);
      if (!m) continue;
      if (m[2] && !/^(third-party|3p)(,(third-party|3p))*$/i.test(m[2])) continue;
      if (m[1].indexOf('.') > 0) domains.add(m[1].toLowerCase());
      continue;
    }
    if (SKIP_MARK.some((x) => l.indexOf(x) >= 0)) continue;
    const i = l.indexOf('##');
    if (i < 0) continue;
    const doms = l.slice(0, i);
    const sel = l.slice(i + 2).trim();
    if (sel.length < 3 || sel.length > 300 || BAD.test(sel)) continue;
    if (!doms) {
      generic.add(sel);
    } else {
      if (doms.indexOf('~') >= 0) continue;
      for (const d of doms.split(',')) {
        if (!/^[a-z0-9.-]+$/i.test(d)) continue;
        const k = d.toLowerCase();
        if (!likely(k)) continue;
        if (!host[k]) host[k] = new Set();
        host[k].add(sel);
      }
    }
  }
}
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'blocklist.txt'), Array.from(domains).sort().join('\n') + '\n');
const gen = Array.from(generic).slice(0, 6000);
fs.writeFileSync(path.join(out, 'cosmetic_generic.css'), gen.map((s) => s + '{display:none!important}').join('\n') + '\n');
const hostOut = {};
for (const k of Object.keys(host)) hostOut[k] = Array.from(host[k]).slice(0, 60);
fs.writeFileSync(path.join(out, 'cosmetic_hosts.json'), JSON.stringify(hostOut));
console.log('domains', domains.size, 'generic', gen.length, 'hosts', Object.keys(hostOut).length);
