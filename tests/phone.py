#!/usr/bin/env python3
"""Tries the Android app out on a virtual phone, the way a person would: update from the published build, allow alerts, get a
pop-up, open it, go back, use the widget, restart, sleep. Screenshots and report.txt go to shots/.

  python tests/phone.py Gist.apk          needs adb and one running phone that allows "adb root" (an emulator image without Play Store)
"""
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET

from PIL import Image

PKG = "app.dispatch.news"
SITE = os.environ.get("APP_URL") or "https://aumkar7-afk.github.io/dispatch-news/"
OLD = "https://github.com/%s/releases/download/apk-latest/Gist.apk" % os.environ.get("GITHUB_REPOSITORY", "aumkar7-afk/dispatch-news")
os.makedirs("shots", exist_ok=True)
REPORT = open("shots/report.txt", "w")
bad = []


def say(*a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    REPORT.write(line + "\n")
    REPORT.flush()


def check(good, what, must=True):
    say(("ok    " if good else "FAIL  " if must else "note  ") + what)
    if not good and must:
        bad.append(what)
    return good


def adb(*a, timeout=90, raw=False):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=timeout)
    return r.stdout if raw else (r.stdout + r.stderr).decode("utf-8", "replace")


def sh(cmd, timeout=90):
    return adb("shell", cmd, timeout=timeout)


def shot(name):
    p = "shots/%s.png" % name
    with open(p, "wb") as f:
        f.write(adb("exec-out", "screencap", "-p", raw=True))
    try:
        im = Image.open(p).convert("RGB")
        im.resize((im.width // 2, im.height // 2), Image.LANCZOS).save(p.replace(".png", ".jpg"), quality=82)
        os.remove(p)
    except Exception as e:  # noqa: BLE001
        say("no picture", name, e)


def nodes():
    sh("uiautomator dump /sdcard/u.xml")
    raw = adb("exec-out", "cat", "/sdcard/u.xml", raw=True).decode("utf-8", "replace")
    out = []
    try:
        for n in ET.fromstring(raw[raw.index("<?xml"):]).iter("node"):
            b = [int(x) for x in re.findall(r"-?\d+", n.get("bounds", "[0,0][0,0]"))]
            out.append({"text": n.get("text", ""), "desc": n.get("content-desc", ""), "id": n.get("resource-id", ""), "pkg": n.get("package", ""), "b": b})
    except Exception:  # noqa: BLE001 - the screen was moving
        pass
    return out


def find(pattern, wait=12, pkg=None, last=False):
    """First thing on the screen whose text, description or id matches"""
    end = time.time() + wait
    rx = re.compile(pattern)
    while True:
        hit = [n for n in nodes() if (rx.search(n["text"]) or rx.search(n["desc"]) or rx.search(n["id"])) and (not pkg or n["pkg"] == pkg) and n["b"][2] > n["b"][0]]
        if hit:
            return hit[-1 if last else 0]
        if time.time() > end:
            return None
        time.sleep(0.6)


def tap(n):
    x, y = (n["b"][0] + n["b"][2]) // 2, (n["b"][1] + n["b"][3]) // 2
    sh("input tap %d %d" % (x, y))


def press(pattern, what=None, **k):
    n = find(pattern, **k)
    if n:
        tap(n)
    else:
        check(False, "could not find on the screen: " + (what or pattern))
    return n


def top():
    m = re.search(r"topResumedActivity=.*? (\S+)/(\S+?)[ }]", sh("dumpsys activity activities"))
    return (m.group(1) + m.group(2)) if m else "?"


def applog():
    return sh("am broadcast -n %s/.DebugReceiver -a log" % PKG)


def web(name):
    return json.loads(urllib.request.urlopen(SITE + "data/%s.json?t=%d" % (name, time.time()), timeout=60).read())


def reader_line(since, wait=30):
    end = time.time() + wait
    while time.time() < end:
        for line in adb("logcat", "-d", "-s", "Gist:I", "-T", since).splitlines():
            if "reader: ok" in line or "reader: page" in line or "reader: error" in line:
                return line.split("reader: ", 1)[1]
        time.sleep(0.4)
    return ""


def clock():
    return sh("date '+%m-%d %H:%M:%S.000'").strip()


def record(name, seconds, act):
    """Films the screen while something happens and keeps a strip of pictures"""
    p = subprocess.Popen(["adb", "shell", "screenrecord", "--time-limit", str(seconds), "--size", "540x1212", "/sdcard/r.mp4"])
    time.sleep(1.2)
    act()
    p.wait(timeout=seconds + 20)
    adb("pull", "/sdcard/r.mp4", "shots/%s.mp4" % name)
    subprocess.run("ffmpeg -loglevel error -y -i shots/%s.mp4 -vf fps=3,scale=270:-1,tile=8x3 -frames:v 1 shots/%s.jpg" % (name, name), shell=True)


def step(f):
    say("\n== " + f.__name__.replace("_", " "))
    try:
        f()
    except Exception:  # noqa: BLE001
        check(False, f.__name__ + " stopped: " + traceback.format_exc(limit=3).replace("\n", " | "))
        shot("error_" + f.__name__)


def b64feed(alerts, every=15):
    f = {"rules": {"max": {"1": 9, "2": 9, "3": 20}, "gap_min": 1, "gap_huge_min": 1, "late_min": 150, "every_min": every}, "alerts": alerts, "top": []}
    return base64.b64encode(json.dumps(f).encode()).decode()


def made_up(s, huge, n):
    t = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"k": "test-%s-%d" % (s["id"], n), "tp": s["tp"], "id": s["id"], "at": [t if huge else None, t, t], "title": s["title"], "sum": s["sum"], "link": s["link"], "src": s["src"],
            "img": s["img"], "sc": s["sc"], "cat": "world", "o": s["o"], "os": s["os"][:6], "ids": ["t%d" % n], "w": s["title"].lower().split()}


# ---------- the steps ----------
def prepare():
    say(sh("getprop ro.build.fingerprint").strip())
    say(adb("root").strip())
    adb("wait-for-device")
    time.sleep(3)
    # a time zone in which it is between eight and nine in the morning: not quiet, and the morning brief is due
    off = 8 - dt.datetime.now(dt.timezone.utc).hour
    off = off if off > -12 else off + 24
    zone = "Etc/GMT" + ("" if off == 0 else "%+d" % -off)
    sh("cmd alarm set-timezone " + zone)
    sh("cmd uimode night yes; settings put global stay_on_while_plugged_in 7; wm dismiss-keyguard; input keyevent WAKEUP; svc power stayon true")
    sh("settings put secure immersive_mode_confirmations confirmed")
    say("zone", zone, "clock", sh("date").strip())


def update_from_the_published_build():
    try:
        urllib.request.urlretrieve(OLD, "old.apk")
    except Exception as e:  # noqa: BLE001
        say("no published build to update from:", e)
        return
    say(adb("install", "old.apk", timeout=180).strip()[-200:])
    sh("am start -W -n %s/.MainActivity" % PKG)
    find("Your brief|You.re caught up", wait=40)
    press("^Settings$")
    if press("^Ember$", wait=10):
        time.sleep(0.5)
        press("^Done$|^Close$")
    time.sleep(2)
    shot("01_old_build")


def install():
    out = adb("install", "-r", sys.argv[1], timeout=180).strip()
    check("Success" in out, "installs over the published build: " + out[-120:])
    info = sh("dumpsys package " + PKG)
    say(re.search(r"versionCode=\d+", info).group(0), "| debuggable" if "DEBUGGABLE" in info else "| not debuggable")
    check("DEBUGGABLE" not in info, "it is a release build", must=False)


def first_open():
    adb("logcat", "-c")
    record("02_start", 9, lambda: sh("am start -W -n %s/.MainActivity" % PKG))
    n = find("permission_allow_button", wait=25)
    shot("03_question")
    check(bool(n), "Android asks whether Gist may send notifications")
    if n:
        tap(n)
    check(bool(find("Your brief|You.re caught up", wait=30)), "the brief loads")
    time.sleep(3)
    shot("04_brief")
    log = applog()
    say(log[-900:])
    check("alerts allowed" in log, "alerts are allowed")
    check(re.search(r"next look in \d+ min", log), "the next look is planned")
    say("start:", re.findall(r"TotalTime: \d+", sh("am force-stop %s; am start -W -n %s/.MainActivity" % (PKG, PKG))))
    find("Your brief|You.re caught up", wait=30)


def pop_up():
    global STORIES
    STORIES = [s for s in web("brief")["stories"] if s["img"] and s["link"].startswith("https")]
    sh("input keyevent HOME")
    time.sleep(1.5)
    sh("am broadcast -n %s/.DebugReceiver -a forget" % PKG)
    feed = b64feed([made_up(STORIES[0], True, 1), made_up(STORIES[1], False, 2)])
    record("05_popup", 8, lambda: sh("am broadcast -n %s/.DebugReceiver -a feed --es json %s" % (PKG, feed)))
    d = sh("dumpsys notification --noredact")
    mine = [x for x in re.split(r"NotificationRecord\(", d) if "pkg=" + PKG in x[:400]]
    say(len(mine), "notifications:", [re.findall(r"channel=(\w+)", x[:1500])[:1] for x in mine])
    check(len(mine) >= 2, "two alerts are there")
    check(all("importance=4" in x[:3000] or "mImportance=4" in x[:3000] or "HIGH" in x[:3000] for x in mine), "they are allowed to pop up")
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    shot("06_shade")
    n = find(re.escape(STORIES[0]["title"][:18]), wait=5)
    if n:
        sh("input swipe %d %d %d %d 300" % (540, n["b"][1], 540, n["b"][1] + 500))
        time.sleep(1)
        shot("07_shade_open")


def tap_opens_the_article():
    since = clock()
    n = find(re.escape(STORIES[0]["title"][:18]), wait=5)
    if not n:
        sh("cmd statusbar expand-notifications")
        time.sleep(1)
        n = find(re.escape(STORIES[0]["title"][:18]), wait=5)
    if not check(bool(n), "the alert is in the list"):
        return
    tap(n)
    line = reader_line(since)
    say("reader:", line, "|", STORIES[0]["src"])
    check(bool(line), "the article opens")
    time.sleep(1.2)
    shot("08_article")
    check("ArticleActivity" in top(), "in Gist's own reader: " + top())
    sh("input keyevent BACK")
    time.sleep(1.2)
    check("ArticleActivity" not in top(), "back leaves the article: " + top())


def all_coverage():
    sh("cmd statusbar expand-notifications")
    time.sleep(1.2)
    n = find("^All coverage$", wait=4)
    if not n:
        m = find(re.escape(STORIES[1]["title"][:18]), wait=4)
        if m:
            sh("input swipe 540 %d 540 %d 300" % (m["b"][1], m["b"][1] + 500))
            time.sleep(1)
        n = find("^All coverage$", wait=4)
    shot("09_actions")
    if not check(bool(n), "an alert has the button All coverage"):
        return
    tap(n)
    check(bool(find("The story so far|Newest from each outlet|Read it at", wait=25)), "it opens the brief with that story unfolded")
    time.sleep(1)
    shot("10_coverage")


def settings_and_back():
    sh("cmd statusbar collapse")
    press("^Settings$")
    time.sleep(1)
    shot("11_settings")
    since = time.time()
    if press("^Send a test alert$"):
        time.sleep(3.5)
        shot("12_test_alert")
        say("test alert after %.1f s" % (time.time() - since))
    time.sleep(6)
    sh("input keyevent BACK")
    time.sleep(1)
    check(not find("^Send a test alert$", wait=1) and "MainActivity" in top(), "back closes the settings and stays in the app: " + top())
    press("^India$", pkg=PKG)
    time.sleep(1)
    sh("input keyevent BACK")
    time.sleep(1)
    check(bool(find("Your brief", wait=4)), "back goes from India to the brief")


def save_from_an_alert():
    sh("cmd statusbar expand-notifications")
    time.sleep(1.2)
    n = find("^Save$", wait=5)
    if not check(bool(n), "an alert has the button Save"):
        shot("error_save")
        return
    tap(n)
    time.sleep(1)
    shot("13_saved_note")
    sh("cmd statusbar collapse; input keyevent HOME")
    time.sleep(1)
    sh("am start -n %s/.MainActivity" % PKG)
    check(bool(find("Saved, 1", wait=15)), "the story is in the Saved tab")


def morning_brief():
    sh("input keyevent HOME; am broadcast -n %s/.DebugReceiver -a forget" % PKG)
    sh("service call notification 1", timeout=20)
    say(sh("am broadcast -n %s/.DebugReceiver -a look" % PKG)[-300:])
    time.sleep(1)
    shot("14_brief_popup")
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    check(bool(find("Your morning brief", wait=6)), "the morning brief arrives")
    shot("15_brief_shade")
    n = find("Your morning brief", wait=3)
    if n:
        tap(n)
        check(bool(find("Your brief", wait=15)), "a tap opens the brief")
    sh("cmd statusbar collapse")


def listen():
    sh("cmd statusbar collapse; am start -n %s/.MainActivity" % PKG)
    if not press("^Listen$", wait=10):
        return
    time.sleep(6)
    shot("15b_listen")
    check("listen: story 1 of" in applog(), "the brief is read aloud")
    check(bool(find("^Stop$", wait=3)), "the button turns into Stop")
    sh("input keyevent SLEEP")
    for _ in range(12):
        time.sleep(5)
        if re.search(r"listen: story [3-9] of", applog()):
            break
    log = applog()
    check(bool(re.search(r"listen: story [3-9] of", log)), "it goes on with the screen off")
    say(log[-400:])
    sh("input keyevent WAKEUP; wm dismiss-keyguard")
    time.sleep(1.5)
    shot("15c_listen_later")
    press("^Stop$", wait=6)
    time.sleep(1.5)
    check(bool(find("^Listen$", wait=5)), "Stop stops it")


def widget():
    adb("logcat", "-c")
    press("^Settings$")
    press("^Add the widget$", wait=8)
    n = find("(?i)^add( to home screen| automatically)?$", wait=12, last=True)
    shot("16_widget_question")
    if not check(bool(n), "Android offers to add the widget"):
        return
    tap(n)
    time.sleep(2)
    sh("input keyevent BACK; input keyevent HOME")
    time.sleep(6)
    shot("17_widget")
    n = find("tab_india|India news", wait=8)
    if check(bool(n), "the widget is on the home screen"):
        tap(n)
        time.sleep(3)
        shot("18_widget_india")
        rows = [x["text"] for x in nodes() if "headline" in x["id"]]
        meta = [x["text"] for x in nodes() if x["id"].endswith("meta")]
        say("rows:", rows[:4], meta[:4])
        check(len(rows) >= 2, "with headlines")
        since = clock()
        h = find("id/headline", wait=5)
        if h:
            tap(h)
            check(bool(reader_line(since)), "a headline opens its article")
            time.sleep(1)
            shot("19_from_widget")
            sh("input keyevent BACK")
    errors = [x for x in adb("logcat", "-d").splitlines() if re.search(r"RemoteViews|not allowed to be inflated|updateAppWidget", x) and re.search(r" [EW] ", x)]
    check(not errors, "no widget errors " + " / ".join(errors[:2])[:300])


def articles():
    """One recent article of every outlet, straight in the reader"""
    seen, todo = set(), []
    for i in web("news")["items"]:
        if i["source"] in seen or i["lang"] != "en" or i.get("type") == "government" or not i["link"].startswith("https"):
            continue
        seen.add(i["source"])
        todo.append(i)
    good = 0
    for k, i in enumerate(todo):
        since = clock()
        q = lambda s: "'" + s.replace("'", "’") + "'"
        sh("am start -n %s/.ArticleActivity --es url %s --es title %s --es source %s" % (PKG, q(i["link"]), q(i["title"]), q(i["source"])))
        line = reader_line(since, 25)
        good += line.startswith("ok")
        say("  %-20s %s  %s" % (i["source"], line or "no answer", i["link"][:90]))
        if k < 9 or not line.startswith("ok"):
            time.sleep(1.5)
            shot("20_article_%02d_%s" % (k, re.sub(r"\W+", "", i["source"])))
        sh("input keyevent BACK")
        time.sleep(0.5)
    check(good >= len(todo) * 0.6, "the reader works for %d of %d outlets" % (good, len(todo)))


def restart():
    adb("reboot", timeout=60)
    time.sleep(15)
    subprocess.run(["adb", "wait-for-device"], timeout=300)
    for _ in range(100):
        if sh("getprop sys.boot_completed").strip() == "1":
            break
        time.sleep(3)
    adb("root")
    adb("wait-for-device")
    time.sleep(45)
    log = applog()
    say(log[-700:])
    check("BOOT_COMPLETED" in log, "after a restart Gist looks again by itself")
    check(len(re.findall(r"RTC_WAKEUP.*" + PKG, sh("dumpsys alarm"))) > 0, "and its alarm is set")


def deep_sleep():
    sh("am broadcast -n %s/.DebugReceiver -a feed --es json %s" % (PKG, b64feed([], every=5)))
    sh("dumpsys battery unplug; svc power stayon false; input keyevent SLEEP")
    time.sleep(3)
    say(sh("dumpsys deviceidle force-idle").strip())
    before = applog().count(" alarm: ")
    say("alarms so far", before, sh("dumpsys alarm | grep -A3 'app.dispatch.news' | head -8"))
    for _ in range(15):
        time.sleep(30)
        log = applog()
        if log.count(" alarm: ") > before:
            break
    say(sh("dumpsys deviceidle get deep").strip(), "\n", log[-500:])
    check(log.count(" alarm: ") > before, "it looks for news while the phone is in deep sleep")
    check("no answer" not in log[-300:], "and gets an answer")
    sh("dumpsys deviceidle unforce; dumpsys battery reset; input keyevent WAKEUP")


def no_crashes():
    crash = adb("logcat", "-b", "crash", "-d")
    mine = [x for x in crash.splitlines() if PKG in x or "AndroidRuntime" in x]
    check(PKG not in crash, "no crashes " + " / ".join(mine[:12])[:900])
    say(re.findall(r"TOTAL PSS:\s+\d+", sh("dumpsys meminfo " + PKG)), sh("cmd package list packages -U " + PKG).strip())
    with open("shots/logcat.txt", "w") as f:
        f.write(adb("logcat", "-d", "-s", "Gist:I", "AndroidRuntime:E", "chromium:E", "AppWidgetServiceImpl:W"))
    say("standby bucket", sh("am get-standby-bucket " + PKG).strip())


STORIES = []
STEPS = [prepare, update_from_the_published_build, install, first_open, pop_up, tap_opens_the_article, all_coverage, settings_and_back, save_from_an_alert,
         morning_brief, listen, widget, articles, restart, deep_sleep, no_crashes]

if __name__ == "__main__":
    chosen = sys.argv[2:]
    for f in STEPS:
        if not chosen or f.__name__ in chosen:
            step(f)
    say("\n%s" % ("ALL GOOD" if not bad else "%d PROBLEMS:\n- %s" % (len(bad), "\n- ".join(bad))))
    sys.exit(1 if bad else 0)
