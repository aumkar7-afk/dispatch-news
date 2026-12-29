import sys, time, re
sys.argv = ["phone.py", "Gist.apk"]; sys.path.insert(0, "tests")
import phone as P
from phone import sh, adb, say, shot, step, check, find, tap, press, app, nodes
def rows(label):
    n = nodes(); r = [x["text"] for x in n if "headline" in x["id"]]; say(label, "rows", r[:3], [x["text"] for x in n if x["id"].endswith("meta")][:3], "| tabs", [x["desc"] for x in n if "tab_" in x["id"] and x["desc"]], "| problem", [x["text"] for x in n if re.search("(?i)problem|can't|couldn", x["text"])]); return r
def place():
    P.prepare(); say(adb("install", "-r", "Gist.apk", timeout=180).strip()[-60:]); app()
    n = find("permission_allow_button", wait=20); tap(n) if n else say("no question")
    app(); press("^Settings$"); press("^Add the widget$", wait=8); n = find("(?i)^add( to home screen| automatically)?$", wait=12, last=True); tap(n); time.sleep(3)
    sh("input keyevent BACK; input keyevent HOME"); time.sleep(5); shot("d0_new"); check(len(rows("new build")) > 1, "widget is there")
def back_to_10():
    say(adb("install", "-r", "-d", "lab/Gist10.apk", timeout=180).strip()[-200:]); say(re.search(r"versionCode=\d+", sh("dumpsys package " + P.PKG)).group(0), "clear:", sh("pm clear " + P.PKG))
    sh("am start -W -n %s/.MainActivity" % P.PKG); find("Your brief|You.re caught up", wait=40); press("^Settings$"); press("^Ember$", wait=8); time.sleep(.5); press("^Done$|^Close$"); time.sleep(3)
    sh("input keyevent HOME"); time.sleep(12); shot("d1_build10"); check(len(rows("build 10")) > 1, "build 10 draws the same widget")
def update():
    adb("logcat", "-c"); say(adb("install", "-r", "-i", P.PKG, "Gist.apk", timeout=180).strip()[-60:])
    for t in (2, 6, 15):
        time.sleep(t if t == 2 else 5 if t == 6 else 9); shot("d2_after_%02ds" % t); r = rows("after %d s" % t)
    check(len(r) > 1, "the widget works after the update without a tap"); say(re.search(r"versionCode=\d+", sh("dumpsys package " + P.PKG)).group(0))
    india = find("id/tab_india$", wait=5); tap(india); time.sleep(2.5); shot("d3_india"); rows("india")
    h = find("id/headline", wait=5); since = P.clock(); tap(h); say("reader:", P.reader_line(since)); sh("input keyevent HOME")
    say("\n".join([x[:230] for x in adb("logcat", "-d", "-v", "time").splitlines() if re.search(r"AppWidget|RemoteViews|InflateException| Gist ", x) and not re.search("getAppWidgetViews|isFirstConfig|getInstalledProviders", x)][:40]))
def allow():
    sh("am start -W -n %s/.MainActivity" % P.PKG); n = find("permission_allow_button", wait=25); shot("e1_question")
    if check(bool(n), "the update asks for alerts"): tap(n)
    time.sleep(2); shot("e2_brief"); say(P.applog()[-700:]); check("alerts allowed" in P.applog(), "alerts are allowed")
def preview():
    say("preview log:", [x for x in P.applog().splitlines() if "preview" in x][-4:]); say(sh("dumpsys appwidget | grep -i -B1 -A3 preview | head -30")[:1500])
    say("\n".join([x[:260] for x in adb("logcat", "-d", "-v", "time").splitlines() if re.search(r"(?i)preview", x) and re.search(r"(?i)widget|gist|launcher", x)][-25:]))
for f in (place, back_to_10, update, allow, P.settings_and_back, preview, P.no_crashes): step(f)
say(P.bad)
