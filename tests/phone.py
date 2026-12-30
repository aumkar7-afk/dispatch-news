#!/usr/bin/env python3
"""Tries the Android app out on a virtual phone, the way a person would: update from the published build, allow alerts, get a
pop-up, open it, go back, use the widget, restart, sleep. Screenshots and report.txt go to shots/.

  python tests/phone.py Gist.apk [alerts | widget | names of steps]          needs adb and one running phone that allows "adb root" (an emulator image without Play Store)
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

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG = "ffmpeg"

PKG = "app.dispatch.news"
SITE = os.environ.get("APP_URL") or "https://aumkar7-afk.github.io/dispatch-news/"
OLD = "https://github.com/%s/releases/download/apk-latest/Gist.apk" % os.environ.get("GITHUB_REPOSITORY", "aumkar7-afk/dispatch-news")
os.makedirs("shots", exist_ok=True)
REPORT = open("shots/report.txt", "w")
bad = []
asked = []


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


def nodes(everything=False):
    """What is on the screen. A pop-up is a window of its own, so it only shows up when everything is asked for."""
    sh("rm -f /sdcard/u.xml; uiautomator dump %s/sdcard/u.xml" % ("--windows " if everything else ""))
    raw = adb("exec-out", "cat", "/sdcard/u.xml", raw=True).decode("utf-8", "replace")
    out = []
    try:
        for n in ET.fromstring(raw[raw.index("<?xml"):]).iter("node"):
            b = [int(x) for x in re.findall(r"-?\d+", n.get("bounds", "[0,0][0,0]"))]
            out.append({"text": n.get("text", ""), "desc": n.get("content-desc", ""), "id": n.get("resource-id", ""), "pkg": n.get("package", ""), "b": b})
    except Exception:  # noqa: BLE001 - the screen was moving
        pass
    return out


def find(pattern, wait=12, pkg=None, last=False, everything=False):
    """First thing on the screen whose text, description or id matches"""
    end = time.time() + wait
    rx = re.compile(pattern)
    while True:
        hit = [n for n in nodes(everything) if (rx.search(n["text"]) or rx.search(n["desc"]) or rx.search(n["id"])) and (not pkg or n["pkg"] == pkg) and n["b"][2] > n["b"][0]]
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


def film(name, seconds, act):
    """Films the screen while something happens. Gives back every picture that differs from the one before, at half size."""
    p = subprocess.Popen(["adb", "shell", "screenrecord", "--time-limit", str(seconds), "--bit-rate", "12000000", "--size", "540x1212", "/sdcard/f.mp4"])
    time.sleep(1.5)
    act()
    p.wait(timeout=seconds + 60)
    adb("pull", "/sdcard/f.mp4", "shots/%s.mp4" % name)
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", "shots/%s.mp4" % name, "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    size = 540 * 1212 * 3
    return [Image.frombytes("RGB", (540, 1212), raw[i:i + size]) for i in range(0, len(raw) - size + 1, size)]


def record(name, seconds, act):
    """Films the screen while something happens and keeps a strip of pictures"""
    p = subprocess.Popen(["adb", "shell", "screenrecord", "--time-limit", str(seconds), "--size", "540x1212", "/sdcard/r.mp4"])
    time.sleep(1.2)
    act()
    p.wait(timeout=seconds + 20)
    adb("pull", "/sdcard/r.mp4", "shots/%s.mp4" % name)
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", "shots/%s.mp4" % name, "-vf", "fps=3,scale=270:-1,tile=8x3", "-frames:v", "1", "shots/%s.jpg" % name])


def debug(what, feed=None):
    return sh("am broadcast -n %s/.DebugReceiver -a %s%s" % (PKG, what, " --es json " + feed if feed else ""))


def zone(hour):
    """Sets a time zone in which it is this hour of the day now"""
    off = hour - dt.datetime.now(dt.timezone.utc).hour
    off = off if off > -12 else off + 24
    off = off if off < 15 else off - 24
    name = "Etc/GMT" + ("" if off == 0 else "%+d" % -off)
    sh("cmd alarm set-timezone " + name)
    say("zone", name, "clock", sh("date").strip())


def color(img, n, dx=8):
    """The color just inside the left edge of a node"""
    return img.getpixel((n["b"][0] + dx, (n["b"][1] + n["b"][3]) // 2))


def screen():
    import io
    return Image.open(io.BytesIO(adb("exec-out", "screencap", "-p", raw=True))).convert("RGB")


def alert(k, huge=True):
    """A made-up alert about a real story, as the only notification of Gist. Returns the headline."""
    sh("cmd statusbar collapse; input keyevent HOME")
    time.sleep(1.2)
    debug("forget")
    time.sleep(0.5)
    debug("feed", b64feed([made_up(STORIES[k], huge, k)]))
    return STORIES[k]["title"]


def on_screen(title, **k):
    """The headline in a notification. The first words are enough, a long headline may be cut."""
    return find(re.escape(title[:18]), pkg="com.android.systemui", everything=True, **k)


def app():
    """Starts Gist afresh, so the brief shows from its top"""
    sh("cmd statusbar collapse; am force-stop %s; am start -W -n %s/.MainActivity" % (PKG, PKG))
    return find("Your brief|You.re caught up", wait=30)


def step(f):
    say("\n== " + f.__name__.replace("_", " "))
    try:
        f()
    except Exception:  # noqa: BLE001
        check(False, f.__name__ + " stopped: " + traceback.format_exc(limit=3).replace("\n", " | "))
        shot("error_" + f.__name__)


def b64feed(alerts, every=15, latest=()):
    f = {"latest": {"items": list(latest)}, "rules": {"max": {"1": 9, "2": 9, "3": 20}, "gap_min": 1, "gap_huge_min": 1, "late_min": 150, "every_min": every}, "alerts": alerts, "top": []}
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
    zone(11)          # not quiet, and no brief is due
    sh("cmd uimode night yes; settings put global stay_on_while_plugged_in 7; wm dismiss-keyguard; input keyevent WAKEUP; svc power stayon true")
    # "Pixel Launcher isn't responding" is about this slow virtual phone, not about Gist
    sh("settings put secure immersive_mode_confirmations confirmed; settings put global hide_error_dialogs 1")
    # pop-ups stay a while, so that there is time to look at them
    sh("settings put secure accessibility_interactive_ui_timeout_ms 20000; settings put secure accessibility_non_interactive_ui_timeout_ms 20000")


def question(wait):
    """Android asks once, at the first start, whether Gist may send notifications."""
    n = find("permission_allow_button", wait=wait)
    if n:
        shot("03_question")
        asked.append(n)
        tap(n)
        time.sleep(1)


def update_from_the_published_build():
    try:
        urllib.request.urlretrieve(OLD, "old.apk")
    except Exception as e:  # noqa: BLE001
        say("no published build to update from:", e)
        return
    say(adb("install", "old.apk", timeout=180).strip()[-200:])
    sh("am start -W -n %s/.MainActivity" % PKG)
    question(25)
    find("Your brief|You.re caught up", wait=40)
    press("^Settings$")
    time.sleep(1)
    for _ in range(3):              # the palettes are further down
        if find("^Ember$", wait=2):
            break
        sh("input swipe 540 1500 540 700 300")
        time.sleep(1)
    if press("^Ember$", wait=5):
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
    if not asked:
        question(25)
    check(bool(asked), "Android asks whether Gist may send notifications")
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
    STORIES[:] = [s for s in web("brief")["stories"] if s["img"] and s["link"].startswith("https")]
    # for some time after a start Android holds all pop-ups back
    time.sleep(max(0, 240 - float(sh("cat /proc/uptime").split()[0])))
    record("05_popup", 8, lambda: alert(0))
    title = STORIES[0]["title"]
    n = on_screen(title, wait=6)
    shot("06_popup")
    if not check(bool(n), "an alert pops up on the screen"):
        say(sh("dumpsys notification --noredact | grep -A60 'pkg=%s' | grep -iE 'importance|channel|intercept|flags=' | head -12" % PKG))
        return
    say("the headline shows as:", n["text"])
    shown = [x["text"] for x in nodes(True) if x["pkg"] == "com.android.systemui" and x["text"]]
    say("everything in it:", shown)
    since = clock()
    tap(n)
    line = reader_line(since)
    say("reader:", line, "|", STORIES[0]["src"])
    check(bool(line), "a tap opens the article")
    time.sleep(1.2)
    shot("08_article")
    check("ArticleActivity" in top(), "in Gist's own reader: " + top())
    sh("input keyevent BACK")
    time.sleep(1.2)
    check("ArticleActivity" not in top(), "back leaves the article: " + top())


def in_the_list():
    title = alert(1, False)
    time.sleep(4)
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    check(bool(on_screen(title, wait=5)), "the alert stays in the list")
    shot("09_list")
    n = find("^All coverage$", wait=4)
    if not check(bool(n), "it has the button All coverage"):
        return
    tap(n)
    check(bool(find("The story so far|Newest from each outlet|Read it at", wait=25)), "which opens the brief with that story unfolded")
    time.sleep(1)
    shot("10_coverage")


def light_and_locked():
    """How an alert looks in light mode and on the lock screen. Pictures only."""
    sh("cmd uimode night no")
    title = alert(5)
    check(bool(on_screen(title, wait=8)), "pop-up in light mode")
    shot("10b_light")
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    shot("10c_light_list")
    sh("cmd uimode night yes; cmd statusbar collapse")
    time.sleep(1)
    debug("forget")
    feed = b64feed([made_up(STORIES[k], True, k) for k in (3, 4)])
    debug("feed", feed)
    time.sleep(3)
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    shot("10d_two")
    n = on_screen(STORIES[4]["title"], wait=3) or on_screen(STORIES[3]["title"], wait=3)
    arrow = [x for x in nodes(True) if x["id"].endswith("expand_button")]
    if n and arrow:
        tap(min(arrow, key=lambda x: abs(x["b"][1] - n["b"][1])))
        time.sleep(1.5)
        shot("10e_opened")
    # locked with a PIN, as a real phone is
    sh("cmd statusbar collapse; locksettings set-pin 1379; svc power stayon false; input keyevent SLEEP")
    time.sleep(2)
    debug("forget")
    debug("feed", b64feed([made_up(STORIES[1], True, 6)]))
    time.sleep(3)
    sh("input keyevent WAKEUP")
    time.sleep(2.5)
    shot("10f_locked")
    check(bool(on_screen(STORIES[1]["title"], wait=4)), "the lock screen shows the alert")
    sh("locksettings clear --old 1379; svc power stayon true; input keyevent WAKEUP; wm dismiss-keyguard")
    time.sleep(2)


def settings_and_back():
    app()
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
    press("^India$", pkg=PKG, last=True)      # the first one is the topic, the last one the tab at the bottom
    time.sleep(1)
    sh("input keyevent BACK")
    time.sleep(1)
    check(bool(find("Your brief", wait=4)), "back goes from India to the brief")


def save_from_an_alert():
    alert(2)
    time.sleep(4)
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    shot("12b_opened")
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
    sh("input keyevent HOME")
    debug("forget")
    zone(8)           # the clock changes, so Gist looks again by itself and finds that the morning brief is due
    n = on_screen("Your morning brief", wait=25)
    shot("14_brief_popup")
    if not check(bool(n), "the morning brief arrives by itself"):
        say(applog()[-600:])
        return
    rang = re.findall(r": (\d+) alerts, am brief", applog())
    check(rang[-1:] == ["1"], "and it comes alone: %s" % rang)
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    shot("15_brief_list")
    n = on_screen("Your morning brief", wait=5)
    if n:
        tap(n)
        check(bool(find("Your brief", wait=15)), "a tap opens the brief")
    sh("cmd statusbar collapse")


def listen_from_the_alert():
    sh("cmd statusbar collapse; input keyevent HOME")
    debug("forget")
    sh("am force-stop " + PKG)
    zone(8)
    debug("look")
    if not check(bool(on_screen("Your morning brief", wait=20)), "the brief is back"):
        return
    n = find("^Listen$", wait=5, pkg="com.android.systemui", everything=True)
    if not check(bool(n), "it has the button Listen"):
        return
    tap(n)
    time.sleep(9)
    check("listen: story 1 of" in applog(), "a tap reads the brief aloud")
    sh("cmd statusbar expand-notifications")
    time.sleep(1.5)
    shot("15d_player")
    silent = lambda: "content=CONTENT_TYPE_SPEECH" not in sh("dumpsys audio | grep 'state:started'")
    said = lambda: [int(x) for x in re.findall(r"listen: (?:story (\d+) of)", applog())]
    n = find("^Pause$", wait=4, pkg="com.android.systemui", everything=True)
    if check(bool(n), "Android shows a player"):
        tap(n)
        time.sleep(2)
        check(applog().count("listen: paused") == 1 and silent(), "its pause button works")
    # what the buttons of headphones do
    say("buttons go to:", sh("dumpsys media_session | grep -i 'media button session'").strip())
    before = said()
    sh("cmd media_session dispatch play")
    time.sleep(4)
    now = said()
    check(now == before + before[-1:] and not silent(), "play on headphones goes on with the same story: %s, %s" % (before, now))
    sh("cmd media_session dispatch next")
    time.sleep(3)
    check(said() == now + [now[-1] + 1], "next goes to the next story: %s" % said())
    sh("cmd media_session dispatch pause")
    time.sleep(2)
    check(applog().count("listen: paused") == 2 and silent(), "pause pauses")
    sh("cmd media_session dispatch play")
    time.sleep(3)
    sh("cmd statusbar collapse; input keyevent SLEEP")
    time.sleep(2)
    sh("input keyevent WAKEUP")
    time.sleep(2)
    shot("15e_player_locked")
    sh("wm dismiss-keyguard; cmd statusbar expand-notifications")
    time.sleep(1.5)
    n = find("^Stop$", wait=4, pkg="com.android.systemui", everything=True)
    if check(bool(n), "the player has the button Stop"):
        tap(n)
        time.sleep(2)
        check(".Voice" not in sh("dumpsys activity services " + PKG), "which ends it")
    sh("cmd statusbar collapse")


def followed_word():
    zone(11)
    app()
    press("^Settings$")
    time.sleep(1)
    sh("input swipe 540 1500 540 700 300")
    time.sleep(1)
    n = find("^Follow$", wait=5)
    if not check(bool(n), "a word can be followed"):
        return
    sh("input tap 300 %d" % ((n["b"][1] + n["b"][3]) // 2))
    time.sleep(1)
    sh("input text India")              # a word that is in the real news too, so the app has something to show for it
    time.sleep(1)
    press("^Follow$")
    time.sleep(1.5)
    shot("15f_follow")
    check('"India"' in applog(), "the phone knows it")
    heads = [("India opens its longest railway tunnel to the public after ten years of work", "BBC News"), ("Ferry service between India and Sri Lanka resumes", "Al Jazeera"),
             ("Storm warning for the east coast of India", "NPR")]
    for count, want in ((1, "India opens its lo"), (3, "3 new stories about")):
        t = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        sh("cmd statusbar collapse; input keyevent HOME")
        debug("forget")
        debug("feed", b64feed([]))          # what is there when you start to follow is not news
        time.sleep(1)
        debug("feed", b64feed([], latest=[["r%d%d" % (count, k), "s%d%d" % (count, k), h, s, t, "https://www.bbc.co.uk/news", "w"] for k, (h, s) in enumerate(heads[:count])]))
        n = on_screen(want, wait=8)
        shot("15g_word_%d" % count)
        check(bool(n), "alert for %d reports about it" % count)
    if n:
        tap(n)
        check(bool(find(r"^\d+ (new|in two days)$", wait=15, pkg=PKG)), "a tap shows the word in the app")
        time.sleep(1)
        shot("15h_word_in_app")
    app()                           # alerts about it would get in the way of the next steps
    press("^Settings$")
    time.sleep(1)
    sh("input swipe 540 1500 540 700 300")
    time.sleep(1)
    press("^Stop following India$")
    time.sleep(1.5)
    check('"India"' not in applog().split("settings ")[1].split("\n")[0], "and you can stop following it")


def listen():
    app()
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
    say(sh("dumpsys audio | grep 'state:started' | head -3"))
    say(log[-400:])
    sh("input keyevent WAKEUP; wm dismiss-keyguard")
    time.sleep(1.5)
    shot("15c_listen_later")
    press("^Stop reading$", wait=6)
    time.sleep(1.5)
    check(not find("^Stop reading$", wait=1) and ".Voice" not in sh("dumpsys activity services " + PKG), "Stop reading stops it")


def widget():
    app()
    adb("logcat", "-c")
    press("^Settings$")
    press("^Add the widget$", wait=8)
    n = find("(?i)^add( to home screen| automatically)?$", wait=12, last=True)
    shot("16_widget_question")
    say("preview:", [x for x in applog().splitlines() if "preview" in x][-3:], sh("dumpsys appwidget | grep -i preview | head -5"))
    if not check(bool(n), "Android offers to add the widget"):
        return
    tap(n)
    time.sleep(2)
    sh("input keyevent BACK; input keyevent HOME")
    time.sleep(6)
    shot("17_widget")
    india, world = find("id/tab_india$", wait=8), find("id/tab_world$", wait=2)
    if check(bool(india and world), "the widget is on the home screen"):
        img = screen()
        lit, plain = color(img, world), color(img, india)
        tap(india)
        time.sleep(3)
        shot("18_widget_india")
        img = screen()
        check(lit != plain and color(img, india) == lit and color(img, world) == plain, "the tapped tab lights up: %s %s, then %s %s" % (lit, plain, color(img, world), color(img, india)))
        rows = [x["text"] for x in nodes() if "headline" in x["id"]]
        meta = [x["text"] for x in nodes() if x["id"].endswith("meta")]
        say("rows:", rows[:4], meta[:4])
        check(len(rows) >= 2, "with headlines")
        switching(world, india, lit, plain)
        since = clock()
        h = find("id/headline", wait=5)
        if h:
            tap(h)
            check(bool(reader_line(since)), "a headline opens its article")
            time.sleep(1)
            shot("19_from_widget")
            sh("input keyevent BACK")
    errors = [x for x in adb("logcat", "-d").splitlines() if re.search(r"RemoteViews|not allowed to be inflated|updateAppWidget", x)
              and re.search(r" [EW] ", x) and "updateAppWidgetDeferred" not in x]
    check(not errors, "no widget errors " + " / ".join(errors[:2])[:300])


def switching(world, india, lit, plain):
    """World and India pressed slowly, quickly and from the middle of the list. India is lit at the start."""
    box = find(r"id/list$", wait=5)["b"]
    x, down = (box[0] + box[2]) // 2, "input swipe %d %d %d %d 70"
    w, i = ((n["b"][0] + n["b"][2]) // 2 for n in (world, india))
    y = (world["b"][1] + world["b"][3]) // 2
    w, i = down % (w, y, w, y), down % (i, y, i, y)
    pictures = film("18b_switching", 20, lambda: sh("%s; sleep 2; (%s &); sleep 0.5; (%s &); sleep 0.5; (%s &); sleep 3; input swipe %d %d %d %d 250; sleep 2; %s; sleep 3" % (
        w, i, w, i, x, box[3] - 60, x, box[1] + 40, w)))
    near = lambda a, b: sum(abs(p - q) for p, q in zip(a, b))
    is_lit = lambda img, n: near(img.getpixel((n["b"][0] // 2 + 5, y // 2)), lit) < near(img.getpixel((n["b"][0] // 2 + 5, y // 2)), plain)
    shown = lambda img: list(img.crop([v // 2 for v in box]).convert("L").resize((40, 48), Image.BOX).tobytes())
    runs = []                       # [buttons, list when they lit up, list before the next change]
    for img in pictures:
        b, s = ("W" if is_lit(img, world) else "") + ("I" if is_lit(img, india) else ""), shown(img)
        if runs and runs[-1][0] == b:
            runs[-1][2] = s
        else:
            runs.append([b, s, s])
    check([r[0] for r in runs] == ["I", "W", "I", "W", "I", "W"], "every press lights its button, once: " + " ".join(r[0] or "none" for r in runs))
    late = [sum(abs(p - q) for p, q in zip(r[1], r[2])) / len(r[1]) for r in runs]
    # the fifth list was scrolled on purpose
    check(all(d < 5 for k, d in enumerate(late) if k not in (0, 4)), "and brings its list at once, from the top: " + " ".join("%.1f" % d for d in late))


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


def no_connection():
    """Without a connection the reader says so and waits. Once there is one again, a tap opens the article."""
    i = next(x for x in web("news")["items"] if x["source"] in ("Al Jazeera", "BBC News") and "/video" not in x["link"] and "/live" not in x["link"])
    sh("cmd connectivity airplane-mode enable")
    time.sleep(4)
    since = clock()
    sh("am start -n %s/.ArticleActivity --es url '%s' --es source '%s'" % (PKG, i["link"], i["source"]))
    n = find("Could not open this page", wait=20, pkg=PKG)
    shot("21_no_connection")
    tries = lambda: adb("logcat", "-d", "-s", "Gist:I", "-T", since).count("reader: error")
    before = tries()
    time.sleep(6)
    check(bool(n) and tries() == before == 3, "without a connection the reader tries three times, says so and waits: %s, then %s" % (before, tries()))
    sh("cmd connectivity airplane-mode disable")
    time.sleep(12)
    since = clock()
    if n:
        tap(n)
        end = time.time() + 40
        while time.time() < end and "reader: ok" not in adb("logcat", "-d", "-s", "Gist:I", "-T", since):
            time.sleep(1)
        check("reader: ok" in adb("logcat", "-d", "-s", "Gist:I", "-T", since), "with a connection a tap opens the article: " + i["link"][:80])
        time.sleep(1)
        shot("22_connection_again")
    sh("input keyevent BACK")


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
    zone(11)
    time.sleep(45)
    say("standby bucket after the restart:", sh("am get-standby-bucket " + PKG).strip())
    log = applog()
    say(log[-700:])
    check("BOOT_COMPLETED" in log, "after a restart Gist looks again by itself")
    check(len(re.findall(r"RTC_WAKEUP.*" + PKG, sh("dumpsys alarm"))) > 0, "and its alarm is set")


def deep_sleep():
    sh("am set-standby-bucket %s active" % PKG)       # as on a phone where the widget is in use
    debug("feed", b64feed([], every=5))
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
    last = [x for x in log.splitlines() if " alarm: " in x][-1:]
    check(bool(last) and re.search(r"alarm: \d+ alerts", last[0]), "and gets an answer: " + "".join(last)[:160])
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
START = [prepare, update_from_the_published_build, install, first_open]
# two halves, so that two virtual phones can share the work
PARTS = {"alerts": START + [pop_up, in_the_list, light_and_locked, settings_and_back, save_from_an_alert, morning_brief, listen_from_the_alert, listen, followed_word, no_crashes],
         "widget": START + [widget, articles, no_connection, restart, deep_sleep, no_crashes]}

if __name__ == "__main__":
    chosen = sys.argv[2:] or list(PARTS)
    done = set()
    for f in [f for name in chosen if name in PARTS for f in PARTS[name]] or [globals()[name] for name in chosen]:
        if f is no_crashes or f not in done:
            done.add(f)
            step(f)
    say("\n%s" % ("ALL GOOD" if not bad else "%d PROBLEMS:\n- %s" % (len(bad), "\n- ".join(bad))))
    sys.exit(1 if bad else 0)
