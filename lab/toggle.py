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
    n = None
    for _ in range(3):
        app(); press("^Settings$"); time.sleep(1); press("^Add the widget$", wait=8); n = find("(?i)^add( to home screen| automatically)?$", wait=20, last=True)
        if n: break
        sh("input keyevent BACK"); time.sleep(4)
    tap(n); time.sleep(3)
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
    say(sh("dumpsys package %s | grep -E 'POST_NOTIF'" % P.PKG).strip()[:300])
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
RECOLOR = "am broadcast -n %s/.GistWidgetProvider -a %s.WIDGET_RECOLOR" % (P.PKG, P.PKG)
def down():
    b = META["bounds"]["list"]; x = (b[0] + b[2]) // 2; return "input swipe %d %d %d %d 250" % (x, b[3] - 60, x, b[1] + 40)
def same(): film("same", 10, "%s; sleep 2; %s; sleep 3" % (down(), RECOLOR))          # drawn again with the same headlines: the list stays where it is
def newer():                                                                         # newer headlines: from the top
    f = "/data/data/%s/files/widget.json" % P.PKG; j = json.loads(adb("exec-out", "cat", f, raw=True).decode())
    for k in ("world", "india"): j[k].append(j[k].pop(0))
    open("w.json", "w").write(json.dumps(j, ensure_ascii=False)); adb("push", "w.json", "/data/local/tmp/w.json"); say(sh("cat /data/local/tmp/w.json > %s; ls -l %s" % (f, f)).strip())
    film("newer", 8, "sleep 1; %s; sleep 3" % RECOLOR)
def launcher():
    x, y = at("india"); sh("input tap %d %d" % (x, y)); time.sleep(3); rows("india"); say(sh("am force-stop com.google.android.apps.nexuslauncher; sleep 2; input keyevent HOME; sleep 9; pidof com.google.android.apps.nexuslauncher").strip()); sh("input swipe 950 1700 130 1700 180"); time.sleep(3); shot("launcher_again"); rows("launcher started again")
    x, y = at("world"); sh("input tap %d %d" % (x, y)); time.sleep(3); shot("launcher_world"); rows("world")
def light():
    sh("cmd uimode night no"); time.sleep(4); shot("light"); rows("light"); sh("cmd uimode night yes"); time.sleep(4); shot("dark"); rows("dark")
def lit_again():                                                                     # the lit tab pressed again: back to the top
    film("lit_again", 9, "%s; sleep 2; %s; sleep 3" % (down(), press_on("world")))
def headline():
    h = find("id/headline", wait=5); since = P.clock(); tap(h); say("reader:", P.reader_line(since)); time.sleep(1); shot("article"); sh("input keyevent HOME")
for f in (place, slow, quick, minute, cold, scrolled, refresh) + (() if OLD else (same, newer, lit_again, launcher, light, headline)) + (P.no_crashes,): step(f)
json.dump(META, open("shots/meta.json", "w")); say(P.bad or "ALL GOOD")
