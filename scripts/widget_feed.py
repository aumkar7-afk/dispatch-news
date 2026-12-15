"""Writes site/data/widget.json: a small copy of the newest stories for the Gist home screen widget.
news.json is over 1 MB, and the Android widget host refuses replies over 512 KB, so the widget reads this file instead.
"items" is the newest mix (kept for older widget versions); "world" and "india" are the two tabs of the widget,
split the same way the app splits them (scope international / national). Any failure here leaves the news untouched."""
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC = os.path.join(ROOT, "site", "data", "news.json")
DST = os.path.join(ROOT, "site", "data", "widget.json")
LIMIT = 40
PER_TAB = 25
TABS = {"international": "world", "national": "india"}


def clean(v):
    return "" if v in (None, "null") else str(v).strip()


def main():
    data = json.load(open(SRC, encoding="utf-8"))
    items = sorted(data.get("items", []), key=lambda o: clean(o.get("published")), reverse=True)
    seen, out = set(), []
    tabs = {"world": [], "india": []}
    for o in items:
        key = clean(o.get("cl")) or clean(o.get("id")) or clean(o.get("link"))
        link = clean(o.get("link"))
        title = clean(o.get("title_en")) if o.get("lang") == "hi" and clean(o.get("title_en")) else clean(o.get("title"))
        tab = TABS.get(clean(o.get("scope")))
        if not key or key in seen or not title or not clean(o.get("published")) or not tab:
            continue
        seen.add(key)
        row = {"id": key, "title": title, "source": clean(o.get("source")), "published": clean(o.get("published")),
               "link": link if link.startswith("https://") else "", "scope": tab}
        if len(out) < LIMIT:
            out.append(row)
        if len(tabs[tab]) < PER_TAB:
            tabs[tab].append(row)
        if len(out) >= LIMIT and all(len(v) >= PER_TAB for v in tabs.values()):
            break
    with open(DST, "w", encoding="utf-8") as f:
        json.dump({"generated": data.get("generated"), "items": out, "world": tabs["world"], "india": tabs["india"]},
                  f, ensure_ascii=False, separators=(",", ":"))
    print("widget.json:", len(out), "stories;", len(tabs["world"]), "world,", len(tabs["india"]), "india")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never break the update
        print("widget feed skipped:", e, file=sys.stderr)
        sys.exit(0)
