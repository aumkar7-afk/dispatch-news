"""Films the World and India buttons of the widget: slow taps, quick taps, after a minute, after the app was closed, after scrolling."""
import json, os, re, subprocess, sys, time
sys.argv = ["phone.py", "Gist.apk"]; sys.path.insert(0, "tests")
import phone as P
from phone import sh, adb, say, shot, step, check, find, tap, press, app, nodes
OLD = os.environ.get("BUILD") == "10"
META = {}
def rows(label):
    n = nodes(); say(label, [x["text"] for x in n if "headline" in x["id"]][:3], [x["text"] for x in n if x["id"].endswith("meta")][:2])
def place():
    P.prepare(); say(adb("install", "-r", "Gist.apk", timeout=180).strip()[-60:]); app()
    n = find("permission_allow_button", wait=20); tap(n) if n else say("no question")
    app(); press("^Settings$"); time.sleep(1); press("^Add the widget$", wait=8); n = find("(?i)^add( to home screen| automatically)?$", wait=12, last=True); tap(n); time.sleep(3)
    sh("input keyevent BACK; input keyevent HOME"); time.sleep(5)
    if OLD: say(adb("install", "-r", "-d", "lab/Gist10.apk", timeout=180).strip()[-200:])
    say(re.search(r"versionCode=\d+", sh("dumpsys package " + P.PKG)).group(0))
    sh("am start -W -n %s/.MainActivity" % P.PKG); find("Your brief|You.re caught up", wait=40); press("^Settings$"); time.sleep(1)
    for _ in range(3):
        if find("^Ember$", wait=2): break
        sh("input swipe 540 1500 540 700 300"); time.sleep(1)
    press("^Ember$", wait=5); time.sleep(.5); press("^Done$|^Close$"); time.sleep(3)
    sh("input keyevent HOME"); time.sleep(10)
    # quiet: no pop-ups over the widget, a dot where the finger is
    sh("cmd notification set_dnd on; settings put system show_touches 1")
    n = {x["id"].split("/")[-1]: x["b"] for x in reversed(nodes()) if P.PKG in x["id"]}
    META["bounds"] = n; say(n); rows("start")
    for t in ("world", "india", "world"):
        x = n["tab_" + t]; sh("input tap %d %d" % ((x[0] + x[2]) // 2, (x[1] + x[3]) // 2)); time.sleep(12); shot("ref_" + t); rows(t)
def at(tab):
    x = META["bounds"]["tab_" + tab]; return (x[0] + x[2]) // 2, (x[1] + x[3]) // 2
def press_on(tab):
    x, y = at(tab); return "input swipe %d %d %d %d 70" % (x, y, x, y)
def film(name, seconds, cmd, before=None):
    if before: before()
    adb("logcat", "-c")
    p = subprocess.Popen(["adb", "shell", "screenrecord", "--time-limit", str(seconds), "--bit-rate", "12000000", "--size", "540x1212", "/sdcard/t.mp4"])
    time.sleep(1.5); sh(cmd, timeout=seconds + 60); p.wait(timeout=seconds + 60)
    adb("pull", "/sdcard/t.mp4", "shots/%s.mp4" % name); shot("end_" + name); rows("end of " + name)
    say("\n".join([l[:200] for l in adb("logcat", "-d", "-v", "time").splitlines() if re.search(r"Start proc \d+:app.dispatch|Killing.*app.dispatch|AppWidget.*(rror|xcept)|RemoteViews.*(rror|xcept)| Gist |ANR in", l)][:14]))
def slow(): film("slow", 24, "; sleep 3; ".join(press_on(t) for t in ("india", "world") * 3))
def quick(): film("quick", 12, "".join("(%s &); sleep 0.45; " % press_on(t) for t in ("india", "world") * 3 + ("india",)) + "sleep 5")
def minute(): film("minute", 16, press_on("world") + "; sleep 6; " + press_on("india") + "; sleep 5", before=lambda: time.sleep(65))
def cold():
    def kill():
        for _ in range(6):
            sh("am kill " + P.PKG); time.sleep(2)
            if not sh("pidof " + P.PKG).strip(): break
        say("process:", sh("pidof " + P.PKG).strip() or "gone")
    film("cold1", 10, press_on("world") + "; sleep 6", before=kill); film("cold2", 10, press_on("india") + "; sleep 6", before=kill); film("cold3", 10, press_on("world") + "; sleep 6", before=kill)
def scrolled():
    b = META["bounds"]["list"]; x = (b[0] + b[2]) // 2
    film("scrolled", 14, "input swipe %d %d %d %d 250; sleep 1.5; %s; sleep 5" % (x, b[3] - 60, x, b[1] + 40, press_on("india")))
def refresh():
    b = META["bounds"]["refresh"]
    film("refresh", 14, "input tap %d %d; sleep 0.2; %s; sleep 6" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2, press_on("world")))
for f in (place, slow, quick, minute, cold, scrolled, refresh, P.no_crashes): step(f)
json.dump(META, open("shots/meta.json", "w")); say(P.bad or "ALL GOOD")
