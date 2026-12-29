import sys, time, re, json, base64, datetime as dt
sys.argv = ["phone.py", "Gist.apk"]; sys.path.insert(0, "tests")
import phone as P
from phone import sh, adb, say, shot, step, check, find, tap, press, on_screen, debug, applog, app, zone
def start():
    P.prepare(); say(adb("install", "-r", "Gist.apk", timeout=180).strip()[-60:]); sh("am start -W -n %s/.MainActivity" % P.PKG)
    n = find("permission_allow_button", wait=40); tap(n) if n else say("no question")
    time.sleep(3)
def follow_a_word():
    app(); press("^Settings$"); time.sleep(1.5); sh("input swipe 540 1500 540 700 300"); time.sleep(1.2); shot("a0_settings")
    n = find("Nvidia, Milan, Tata|Follow a word or name", wait=5); tap(n); time.sleep(1); sh("input text Zanzibar"); time.sleep(1); shot("a1_typed")
    press("^Follow$"); time.sleep(1.5); shot("a2_followed"); check("Zanzibar" in applog(), "the phone knows the word")
def feed(n):
    t = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    H = ["Zanzibar opens its first railway line to the public after ten years of work", "Ferry service between Zanzibar and the mainland resumes", "Storm warning for Zanzibar and Pemba"]
    S = ["BBC News", "Al Jazeera", "NPR"]
    items = [["x%d%d" % (n, i), "c%d%d" % (n, i), H[i], S[i], t, "https://www.bbc.co.uk/news", "w"] for i in range(n)]
    f = json.loads(base64.b64decode(P.b64feed([]))); f["latest"] = {"items": items}
    return base64.b64encode(json.dumps(f).encode()).decode()
def word_alerts():
    time.sleep(max(0, 240 - float(sh("cat /proc/uptime").split()[0])))
    for n, want in ((1, "Zanzibar opens its first"), (3, "3 new stories about")):
        sh("cmd statusbar collapse; input keyevent HOME"); debug("forget"); debug("feed", feed(0)); time.sleep(1); debug("feed", feed(n))
        x = on_screen(want, wait=8); shot("b%d_popup" % n); check(bool(x), "alert for %d reports" % n)
        sh("cmd statusbar expand-notifications"); time.sleep(1.5); shot("b%d_list" % n)
    x = on_screen("3 new stories about", wait=5)
    if x: tap(x); time.sleep(6); shot("b4_app"); check(bool(find("Zanzibar", wait=10, pkg=P.PKG)), "a tap opens the word in the app")
    say(applog()[-700:])
def listen_from_the_alert():
    sh("cmd statusbar collapse; input keyevent HOME"); debug("forget"); sh("am force-stop " + P.PKG); time.sleep(1)
    debug("look"); zone(8); n = on_screen("Your morning brief", wait=25); shot("c0_brief")
    if not check(bool(n), "the brief pops up"): say(applog()[-500:]); return
    sh("cmd statusbar expand-notifications"); time.sleep(1.5)
    n = find("^Listen$", wait=6, pkg="com.android.systemui", everything=True)
    if not check(bool(n), "it has the button Listen"): return
    tap(n); time.sleep(9); shot("c1_reading"); log = applog(); check("listen: story 1 of" in log, "it reads aloud"); say(log[-500:])
    sh("cmd statusbar collapse; input keyevent SLEEP"); time.sleep(35); log = applog(); check(bool(re.search("listen: story [2-9] of", log)), "it goes on with the screen off"); say(sh("dumpsys audio | grep 'state:started' | head -3")[:300])
    sh("input keyevent WAKEUP; wm dismiss-keyguard; cmd statusbar expand-notifications"); time.sleep(2); shot("c2_note")
    n = find("^Next$", wait=5, pkg="com.android.systemui", everything=True); before = applog().count("listen: story")
    if n: tap(n); time.sleep(4); check(applog().count("listen: story") > before, "Next goes to the next story")
    n = find("^Stop$", wait=5, pkg="com.android.systemui", everything=True)
    if check(bool(n), "it can be stopped from the list"): tap(n); time.sleep(2); check(".Voice" not in sh("dumpsys activity services " + P.PKG), "Stop stops it")
    say(applog()[-600:])
for f in (start, follow_a_word, word_alerts, listen_from_the_alert, P.no_crashes): step(f)
say(P.bad)
