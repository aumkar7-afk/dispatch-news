#!/usr/bin/env python3
"""Fetch all feeds in sources.json and write site/data/news.json.

Runs in GitHub Actions. Needs only `feedparser`.
Environment (all optional):
  PREV_URL   URL of the previously published news.json (to keep old items and feed status)
  PREV_FILE  local path of a previous news.json (used instead of PREV_URL, handy for tests)
  OUT_FILE   output path (default site/data/news.json)
"""
import calendar
import concurrent.futures as cf
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import urllib.request

import feedparser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RETAIN_HOURS = 72          # how long an article stays in the app
CLUSTER_HOURS = 36     # max time gap for two headlines to count as the same story
IMG_HOURS = 36         # thumbnails are dropped from stories older than this
MAX_ITEMS = 1800
SUMMARY_CHARS = 260
UA = "Mozilla/5.0 (compatible; PersonalNewsReader/1.0; +personal use)"

STOP = set("""a about after again all also an and any are as at be been before but by can could did do does for from
had has have he her his how i if in into is it its just more most new news not now of on one or our out over per
said say says she so some than that the their them then there these they this to up us was we were what when where
which who why will with would you your amid after over live latest update updates watch video photos""".split())


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def clean_text(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_bytes(url, timeout=20):
    last = None
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(6_000_000)
        except Exception as e:  # noqa: BLE001 - we report any failure per feed
            last = e
    raise last


def entry_time(e, fallback):
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:
            try:
                return dt.datetime.fromtimestamp(calendar.timegm(t), dt.timezone.utc)
            except Exception:  # noqa: BLE001
                pass
    return fallback


def entry_image(e):
    for key in ("media_thumbnail", "media_content"):
        for m in e.get(key, []) or []:
            u = m.get("url", "")
            if u.startswith("https://"):
                return u
    for enc in e.get("enclosures", []) or []:
        if str(enc.get("type", "")).startswith("image") and str(enc.get("href", "")).startswith("https://"):
            return enc["href"]
    return ""


def parse_feed(raw, feed, now):
    parsed = feedparser.parse(raw)
    if parsed.bozo and not parsed.entries:
        raise ValueError("not a readable feed: %s" % type(parsed.bozo_exception).__name__)
    out = []
    for e in parsed.entries:
        link = (e.get("link") or "").strip()
        title = clean_text(e.get("title"))
        if not title or not link.startswith(("http://", "https://")):
            continue
        t = entry_time(e, now)
        if t > now + dt.timedelta(hours=1):
            t = now
        summary = clean_text(e.get("summary") or e.get("description"))
        if summary.lower().startswith(title.lower()[:40]):
            summary = ""
        if len(summary) > SUMMARY_CHARS:
            summary = summary[:SUMMARY_CHARS].rsplit(" ", 1)[0] + "…"
        out.append({
            "id": hashlib.sha1(link.encode()).hexdigest()[:12],
            "title": title,
            "summary": summary,
            "link": link,
            "published": iso(t),
            "source": feed["name"],
            "type": feed.get("type", ""),
            "scope": feed["scope"],
            "country": feed.get("country", ""),
            "lang": feed.get("lang", "en"),
            "cats": [feed["category"]],
            "img": entry_image(e),
        })
    return out


def load_previous():
    path = os.environ.get("PREV_FILE")
    url = os.environ.get("PREV_URL")
    try:
        if path and os.path.exists(path):
            return json.load(open(path, encoding="utf-8"))
        if url:
            return json.loads(fetch_bytes(url, timeout=20).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print("note: no previous data (%s)" % e)
    return {}


DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def fix_lang(items):
    """Some feeds (e.g. PIB) carry Hindi under an English label. Decide by script, not by the feed's setting."""
    for it in items:
        if DEVANAGARI.search(it.get("title", "")):
            it["lang"] = "hi"
    return items


def merge(prev_items, new_items, now):
    """One entry per link. Categories are unioned. Old items are kept for RETAIN_HOURS."""
    cutoff = now - dt.timedelta(hours=RETAIN_HOURS)
    by_id = {}
    for it in list(prev_items) + list(new_items):
        try:
            if parse_iso(it["published"]) < cutoff:
                continue
        except Exception:  # noqa: BLE001
            continue
        cur = by_id.get(it["id"])
        if cur is None:
            by_id[it["id"]] = it
        else:
            cur["cats"] = sorted(set(cur["cats"]) | set(it["cats"]))
            if len(it.get("summary", "")) > len(cur.get("summary", "")):
                cur["summary"] = it["summary"]
            if not cur.get("img") and it.get("img"):
                cur["img"] = it["img"]
    items = sorted(by_id.values(), key=lambda x: x["published"], reverse=True)
    return items[:MAX_ITEMS]


def tokens(title):
    words = re.findall(r"[a-z0-9]+", title.lower())
    out = set()
    for w in words:
        if w in STOP or (len(w) < 3 and not w.isdigit()):
            continue
        if len(w) > 4 and w.endswith("s"):
            w = w[:-1]
        out.add(w)
    return out


def cluster(items):
    """Group headlines about the same story. Only English with English, Hindi with Hindi.
    Adds `cl` (cluster id) to every item. Conservative on purpose: a missed match is better than a wrong one."""
    n = len(items)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    toks = [tokens(i["title"]) if i["lang"] == "en" else set() for i in items]
    times = [parse_iso(i["published"]) for i in items]
    for a in range(n):
        if len(toks[a]) < 3:
            continue
        for b in range(a + 1, n):
            if len(toks[b]) < 3:
                continue
            if abs((times[a] - times[b]).total_seconds()) > CLUSTER_HOURS * 3600:
                continue
            shared = toks[a] & toks[b]
            if len(shared) < 3:
                continue
            jac = len(shared) / len(toks[a] | toks[b])
            small = len(shared) / min(len(toks[a]), len(toks[b]))
            if jac >= 0.45 or (len(shared) >= 4 and small >= 0.7):
                parent[find(a)] = find(b)
    for idx, it in enumerate(items):
        root = find(idx)
        it["cl"] = items[root]["id"]
    return items


def main():
    now = now_utc()
    cfg = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))
    feeds = [f for f in cfg["feeds"] if f.get("enabled", True)]
    prev = load_previous()
    prev_status = {s["id"]: s for s in prev.get("sources", [])}

    def work(feed):
        try:
            items = parse_feed(fetch_bytes(feed["url"]), feed, now)
            if not items:
                raise ValueError("feed had no usable items")
            return feed, items, None
        except Exception as e:  # noqa: BLE001
            return feed, [], "%s: %s" % (type(e).__name__, str(e)[:120])

    new_items, status = [], []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for feed, items, err in ex.map(work, feeds):
            old = prev_status.get(feed["id"], {})
            if err:
                status.append({"id": feed["id"], "name": feed["name"], "category": feed["category"], "ok": False,
                               "error": err, "last_ok": old.get("last_ok"), "count": 0})
                print("FAIL %-18s %s" % (feed["id"], err))
            else:
                new_items.extend(items)
                status.append({"id": feed["id"], "name": feed["name"], "category": feed["category"], "ok": True,
                               "error": "", "last_ok": iso(now), "count": len(items)})
                print("ok   %-18s %d items" % (feed["id"], len(items)))

    ok_count = sum(1 for s in status if s["ok"])
    if ok_count == 0:
        print("every feed failed; not publishing")
        sys.exit(1)

    items = cluster(fix_lang(merge(prev.get("items", []), new_items, now)))
    img_cut = now - dt.timedelta(hours=IMG_HOURS)
    for it in items:  # thumbnails only matter for recent stories; dropping old ones keeps the file small
        if it.get("img") and parse_iso(it["published"]) < img_cut:
            it["img"] = ""
    out = {
        "generated": iso(now),
        "retain_hours": RETAIN_HOURS,
        "feeds_ok": ok_count,
        "feeds_total": len(status),
        "items": items,
        "sources": status,
    }
    out_path = os.environ.get("OUT_FILE") or os.path.join(ROOT, "site", "data", "news.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(os.path.dirname(out_path), "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": out["generated"]}, f)  # tiny file the app checks before downloading the big one
    print("wrote %d items, %d/%d feeds ok, %.0f KB" % (len(items), ok_count, len(status), os.path.getsize(out_path) / 1024))


if __name__ == "__main__":
    main()
