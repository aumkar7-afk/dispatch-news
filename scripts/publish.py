#!/usr/bin/env python3
"""Step 3 of the update job: turns the raw reports in site/data/news.json into what the app and the phone show.

  news.json    gets story groups, better topics, and loses low-value old reports so it stays small
  brief.json   the ranked stories behind the Brief tab
  alerts.json  the small file the phone reads every few minutes to decide on notifications
  latest.json  every report of the last hours, for the words you follow
  widget.json  the two lists of the home screen widget, most important first
  meta.json    when all this was made, plus the newest build of the Android app

If anything goes wrong here the plain news still goes out."""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stories  # noqa: E402

DATA = os.environ.get("DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "data")
KEEP_SINGLE_H = 26       # a report that nobody else picked up stays this long; stories with several outlets stay 72 hours
KEEP_MAX = 2200
LATEST_H = 7
WIDGET_ROWS = 30
TABS = {"w": "world", "i": "india"}

# Edit these to change how the phone behaves. They reach it with the next update, no new app needed.
RULES = {
    "max": {"1": 6, "2": 10, "3": 20},   # most alerts a day for "biggest only", "important", "everything big"
    "gap_min": 240,                      # quiet time for the same subject
    "gap_huge_min": 90,
    "late_min": 150,                     # an alert older than this is no longer news
    "every_min": 15,                     # how often the phone looks
}


def save(name, obj):
    path = os.path.join(DATA, name)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    return os.path.getsize(path)


def better_topics(items):
    """Feeds such as 'top stories' mix everything. Read the words and file each report under its real topics too."""
    for it in items:
        title, summ = stories.english(it)
        tw = {w for w, _ in stories.words(title)}
        found = stories.subjects(tw, tw | {w for w, _ in stories.words(summ)})
        cats = set(it["cats"])
        if it["source"] == "Mint" and "business" not in found:
            cats = (cats - {"business"}) or {"top"}  # Mint files all its news under business
        if cats <= {"top", "world"}:
            cats |= set(found[:2])
        it["cats"] = sorted(cats, key=lambda x: (x in ("top", "world"), x))


def prune(items, now):
    outlets = {}
    for it in items:
        outlets.setdefault(it["cl"], set()).add(it["source"])
    kept = [it for it in items if len(outlets[it["cl"]]) > 1 or it.get("tp") or now - stories.ts(it["published"]) < KEEP_SINGLE_H * 3600]
    return kept[:KEEP_MAX]


def slim(items):
    """Leave out what the app can guess, so the file downloads faster."""
    for it in items:
        it.pop("country", None)
        if it.get("type") not in ("fact-check", "government"):
            it.pop("type", None)
        for k in ("img", "summary", "tp"):
            if not it.get(k):
                it.pop(k, None)
    return items


def widget_lists(c, tops, groups, now):
    """For each tab: stories of the last day by importance, then the newest single reports."""
    out = {"world": [], "india": []}
    rows = []
    for mem in groups:
        last = max(c.time[k] for k in mem)
        if now - last > 24 * 3600:
            continue
        cat = stories.category(c, mem)
        rows.append((stories.importance(c, mem, now, cat), last, mem))
    rows.sort(key=lambda r: (-r[0], -r[1]))
    in_topic = {}
    for word, take in tops:
        for s in take:
            in_topic[id(groups[s])] = word
    used = set()
    for score, last, mem in rows:
        word = in_topic.get(id(mem))
        where = [TABS[x] for x in ("i", "w") if stories.scope_of(c, mem) in (x, "b")]
        k = stories.best_item(c, mem, within_h=10)
        it = c.items[k]
        n = len(stories.outlets(c, mem))
        if not it["link"].startswith("https://"):
            continue
        for tab in where:
            if len(out[tab]) >= WIDGET_ROWS or (word and (tab, word) in used):
                continue  # one row for each big topic
            if word:
                used.add((tab, word))
            out[tab].append({"id": it["cl"], "title": stories.english(it)[0], "source": it["source"], "published": it["published"],
                             "link": it["link"], "scope": tab, "o": n})
    return out


def whole_sentences(text, enough=50):
    """Feeds cut their summaries off. For reading aloud, stop at the last complete sentence."""
    if not text.endswith(("\u2026", "...")):
        return text
    text = text.rstrip("\u2026. ")
    end = max(text.rfind(m) for m in (". ", "? ", "! ", ".\u201d ", ".' "))
    return text[:end + 1].strip() if end >= enough else ""


def spoken(card):
    """What the phone reads out after the headline"""
    parts = [whole_sentences(card["sum"])] + (["Latest: " + card["now"]["h"]] if card.get("now") else [])
    return " ".join(x if x[-1] in ".!?\u201d\"'" else x + "." for x in parts if x)


def app_build():
    """Newest Android build, from the release title 'Gist build 12'. Empty when GitHub does not answer."""
    m = re.search(r"build (\d+)", os.environ.get("APK_RELEASE", ""))
    return int(m.group(1)) if m else 0


def main():
    with open(os.path.join(DATA, "news.json"), encoding="utf-8") as f:
        data = json.load(f)
    items, now = data["items"], stories.ts(data["generated"])
    c, groups, tops = stories.annotate(items)
    brief = stories.build_brief(c, groups, tops, now)
    widget = widget_lists(c, tops, groups, now)
    better_topics(items)
    stamp = data["generated"]

    save("brief.json", {"generated": stamp, "feeds_ok": data["feeds_ok"], "feeds_total": data["feeds_total"], "stories": brief["stories"]})
    top = [dict({k: x[k] for k in ("id", "title", "src", "link", "label", "o", "sc", "cat")}, sum=spoken(x)) for x in brief["stories"][:16]]
    a_kb = save("alerts.json", {"v": 1, "generated": stamp, "rules": RULES, "alerts": brief["alerts"], "top": top}) / 1024
    save("latest.json", {"generated": stamp, "items": [
        [i["id"], i["cl"], stories.english(i)[0], i["source"], i["published"], i["link"], "i" if i["scope"] == "national" else "w"]
        for i in items if now - stories.ts(i["published"]) < LATEST_H * 3600 and i["link"].startswith("https://") and stories.english(i)[0]]})
    # "items" is only read by older versions of the widget
    save("widget.json", {"generated": stamp, "items": [], **widget})
    data["items"] = slim(prune(items, now))
    n_kb = save("news.json", data) / 1024
    save("meta.json", {"generated": stamp, "app": app_build()})
    print("%d reports (%.0f KB), %d stories, %d topics, brief %d, alerts %d (%.0f KB)" % (
        len(data["items"]), n_kb, len(groups), len(tops), len(brief["stories"]), len(brief["alerts"]), a_kb))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - never block the news
        import traceback
        traceback.print_exc()
        print("publish step skipped:", e)
        sys.exit(0 if os.environ.get("SOFT", "1") == "1" else 1)
