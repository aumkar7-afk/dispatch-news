#!/usr/bin/env python3
"""Fetch all feeds in sources.json and write site/data/news.json. Step 1 of 3: translate.py and publish.py follow.

Runs in GitHub Actions. Needs only `feedparser`.
Environment (all optional):
  PREV_URL   URL of the previously published news.json (to keep old items and feed status)
  PREV_FILE  local path of a previous news.json (used instead of PREV_URL, handy for tests)
  OUT_FILE   output path (default site/data/news.json)
"""
import calendar
import collections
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
RETAIN_HOURS = 72      # how long an article stays in the app
IMG_HOURS = 36         # thumbnails are dropped from stories older than this
MAX_ITEMS = 5000       # safety stop only; publish.py decides what is worth keeping
SUMMARY_CHARS = 260
UA = "Mozilla/5.0 (compatible; PersonalNewsReader/1.0; +personal use)"


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


INVISIBLE = re.compile("[\u00ad\u200b\u200e\u200f\u2060\ufeff]")  # not \u200c and \u200d: Hindi needs them


def clean_text(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = INVISIBLE.sub("", html.unescape(s))
    return re.sub(r"\s+", " ", s).strip()


def clean_summary(s):
    """The text of a summary without its lists of links ("live updates", "get our newsletter"), with a full stop between paragraphs"""
    s = re.sub(r"<ul\b.*?</ul>|<a\b[^>]*>\s*(continue reading|read more)[^<]*</a>", " ", s or "", flags=re.I | re.S)
    parts = [p for p in map(clean_text, re.split(r"</p>|<br\s*/?>\s*<br\s*/?>", s, flags=re.I)) if p]
    return " ".join([p if re.search(r"[.!?:;\u2026\u0964]['\"\u2019\u201d)]*$", p) else p + "." for p in parts[:-1]] + parts[-1:])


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
        summary = clean_summary(e.get("summary") or e.get("description"))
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


def same_headline(it):
    return it["source"], re.sub(r"\W+", " ", it["title"].lower()).strip()


def merge(prev_items, new_items, now):
    """One entry per link, and one per outlet and headline (some outlets publish the same story in two feeds with two links).
    Categories are joined. When an outlet rewrites a report, its new words replace the old ones. Old items are kept for RETAIN_HOURS."""
    cutoff = now - dt.timedelta(hours=RETAIN_HOURS)
    by_id, by_head, old = {}, {}, {id(i) for i in prev_items}
    for it in list(prev_items) + list(new_items):
        try:
            if parse_iso(it["published"]) < cutoff:
                continue
        except Exception:  # noqa: BLE001
            continue
        cur = by_id.get(it["id"]) or by_head.get(same_headline(it))
        if cur is None:
            by_id[it["id"]] = by_head[same_headline(it)] = it
        elif cur is not it:
            by_id[it["id"]] = cur
            cur["cats"] = sorted(set(cur["cats"]) | set(it["cats"]))
            if it["id"] == cur["id"] and id(cur) in old:
                old.discard(id(cur))
                if same_headline(it) != same_headline(cur):
                    cur["title"] = it["title"]
                    cur.pop("title_en", None)
                    cur.pop("summary_en", None)
                    by_head.setdefault(same_headline(cur), cur)
                cur["summary"] = it.get("summary") or cur.get("summary", "")
            elif len(it.get("summary", "")) > len(cur.get("summary", "")):
                cur["summary"] = it["summary"]
            if not cur.get("img") and it.get("img"):
                cur["img"] = it["img"]
    unique = {id(i): i for i in by_id.values()}.values()
    return sorted(unique, key=lambda x: (x["published"], x["id"]), reverse=True)[:MAX_ITEMS]


STOCK = re.compile(r"(^|[_-])(default|placeholder|fallback|logo)([_.-]|$)|_news_(\w+_)?(generic_)?\d{6,}", re.I)


def drop_stock_pictures(items):
    """Some outlets send their logo, or one stock picture for everything, when a story has no picture of its own."""
    used = collections.Counter(i["img"] for i in items if i.get("img"))
    for i in items:
        if i.get("img") and (used[i["img"]] > 2 or STOCK.search(i["img"].split("?")[0].rsplit("/", 1)[-1])):
            i["img"] = ""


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

    items = fix_lang(merge(prev.get("items", []), new_items, now))
    for it in items:
        it.setdefault("cl", it["id"])  # publish.py does the real grouping; without it every report stands alone
    drop_stock_pictures(items)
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
