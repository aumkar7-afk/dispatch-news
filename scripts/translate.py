"""Adds title_en / summary_en to Hindi items in site/data/news.json, using Argos Translate (free, runs offline on the runner).
  python scripts/translate.py --count   prints how many Hindi items still need translating
  python scripts/translate.py           translates them (at most MAX_PER_RUN per run, newest first)
Machine translation is rough. Items already translated are kept from the previous file, so each run only does new ones.
Any failure here leaves news.json untouched, so the news still updates."""
import json
import os
import sys

PATH = os.path.join(os.path.dirname(__file__), "..", "site", "data", "news.json")
MAX_PER_RUN = 80


def pending(items):
    return [i for i in items if i.get("lang") == "hi" and not i.get("title_en")]


def main():
    with open(PATH, encoding="utf-8") as f:
        data = json.load(f)
    todo = pending(data["items"])
    if "--count" in sys.argv:
        print(len(todo))
        return 0
    if not todo:
        print("nothing to translate")
        return 0
    import argostranslate.package as pkg
    import argostranslate.translate as tr

    have = any(l.code == "hi" for l in tr.get_installed_languages()) and any(
        l.code == "hi" and any(t.to_lang.code == "en" for t in l.translations_from) for l in tr.get_installed_languages())
    if not have:
        pkg.update_package_index()
        cand = [p for p in pkg.get_available_packages() if p.from_code == "hi" and p.to_code == "en"]
        if not cand:
            print("no hi->en model available; skipping")
            return 0
        pkg.install_from_path(cand[0].download())
    done = 0
    for it in sorted(todo, key=lambda x: x["published"], reverse=True)[:MAX_PER_RUN]:
        t = tr.translate(it["title"], "hi", "en").strip()
        if not t:
            continue
        it["title_en"] = t
        if it.get("summary"):
            it["summary_en"] = tr.translate(it["summary"], "hi", "en").strip()
        done += 1
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("translated", done)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print("translation skipped:", e)
        sys.exit(0)
