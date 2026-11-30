"""Sends a phone notification (through ntfy.sh, free, no account) when a story is covered by several outlets.
Runs in the update job after the feeds are fetched. Does nothing unless the NTFY_TOPIC secret is set.
  NTFY_TOPIC            your private topic name (the secret)
  NOTIFY_MIN_OUTLETS    outlets needed before a story counts as news worth a buzz (default 3)
  NOTIFY_MAX_PER_RUN    at most this many buzzes per run (default 2)
Remembers what it already sent in site/data/notified.json (read back from the published site via PREV_URL)."""
import datetime as dt
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(__file__)
NEWS = os.path.join(HERE, "..", "site", "data", "news.json")
STATE = os.path.join(HERE, "..", "site", "data", "notified.json")
FRESH_HOURS = 3


def load_prev_state():
    base = os.environ.get("PREV_URL", "")
    if not base:
        return None
    try:
        with urllib.request.urlopen(base.replace("news.json", "notified.json"), timeout=20) as r:
            return json.load(r)
    except Exception:  # noqa: BLE001
        return None


def pick(items, notified, now, min_outlets, limit):
    """Stories (clusters) seen by min_outlets+ different outlets, newest first, none of whose items were already announced."""
    groups = {}
    for it in items:
        groups.setdefault(it.get("cl"), []).append(it)
    out = []
    for g in groups.values():
        if any(i["id"] in notified for i in g):
            continue
        if len({i["source"] for i in g}) < min_outlets:
            continue
        lead = max(g, key=lambda i: i["published"])
        age = now - dt.datetime.strptime(lead["published"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
        if age > dt.timedelta(hours=FRESH_HOURS):
            continue
        out.append((lead["published"], g, lead))
    out.sort(key=lambda x: x[0], reverse=True)
    return out[:limit]


def send(topic, title, message, click):
    body = json.dumps({"topic": topic, "title": title, "message": message, "click": click, "tags": ["newspaper"]}).encode()
    req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def main():
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        print("NTFY_TOPIC not set; notifications off")
        return 0
    with open(NEWS, encoding="utf-8") as f:
        data = json.load(f)
    items = data["items"]
    prev = load_prev_state()
    now = dt.datetime.now(dt.timezone.utc)
    ids_now = {i["id"] for i in items}
    if prev is None:  # first run: remember everything, say hello, do not flood
        state = {"ids": sorted(ids_now)}
        send(topic, "Gist alerts are on", "You will get a buzz when several outlets report the same story.", "")
        print("seeded")
    else:
        notified = set(prev.get("ids", []))
        chosen = pick(items, notified, now,
                      int(os.environ.get("NOTIFY_MIN_OUTLETS", "3")), int(os.environ.get("NOTIFY_MAX_PER_RUN", "2")))
        for _, g, lead in chosen:
            title = lead.get("title_en") or lead["title"]
            names = sorted({i["source"] for i in g})
            send(topic, title[:120], "%d outlets: %s" % (len(names), ", ".join(names[:4])), lead["link"])
            notified.update(i["id"] for i in g)
        print("sent", len(chosen))
        state = {"ids": sorted(notified & ids_now)}
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print("notify skipped:", e)
        sys.exit(0)
