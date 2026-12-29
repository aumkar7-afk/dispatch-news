import sys, time, re, subprocess
sys.argv = ["phone.py", "Gist.apk"]
sys.path.insert(0, "tests")
import phone as P
from phone import sh, adb, say, shot, find, tap, press, step
t0 = time.time()
step(P.prepare)
say(adb("install", "-r", "Gist.apk", timeout=180).strip()[-60:])
sh("am start -W -n %s/.MainActivity" % P.PKG)
n = find("permission_allow_button", wait=30); tap(n) if n else say("no question")
time.sleep(4)
say("hun setting", sh("settings get global heads_up_notifications_enabled").strip(), "| cooldown", sh("settings get system notification_cooldown_enabled").strip(), "| zen", sh("settings get global zen_mode").strip())
P.STORIES = [s for s in P.web("brief")["stories"] if s["img"]]
S = P.STORIES
def post(k, huge, label):
    sh("input keyevent HOME"); time.sleep(1.5)
    sh("am broadcast -n %s/.DebugReceiver -a forget" % P.PKG)
    adb("logcat", "-c")
    P.record(label, 9, lambda: sh("am broadcast -n %s/.DebugReceiver -a feed --es json %s" % (P.PKG, P.b64feed([P.made_up(S[k], huge, k)]))))
    shot(label + "_end")
    d = sh("dumpsys notification --noredact")
    for x in [x for x in re.split(r"NotificationRecord\(", d) if "pkg=" + P.PKG in x[:400]]:
        say("  RECORD", re.findall(r"(?:mImportance|importance|mAssistantImportance|channel|isIntercepted|mIntercept|mHidden|mCriticality|mAttentionEffectSuppressed|interruptive|flags|category|mSuppressedVisualEffects)=[^ \n]+", x[:6000])[:26])
    say("  LOGCAT", "\n    ".join([l for l in adb("logcat", "-d").splitlines() if re.search(r"(?i)heads.?up|peek|interrupt|avalanche", l)][:25]))
    ui = sh("dumpsys activity service com.android.systemui/.SystemUIService", timeout=120)
    open("shots/systemui_%s.txt" % label, "w").write(ui)
    say("  SYSTEMUI", "\n    ".join([l[:260] for l in ui.splitlines() if re.search(r"(?i)(heads.?up|peek|hun|interrupt|avalanche|suppress)", l) and "dispatch" in l][:25]))
def early(): post(0, True, "h1_after_%ds" % (time.time() - t0))
def late():
    time.sleep(max(0, 200 - (time.time() - t0))); post(1, True, "h2_after_200s")
def nocool():
    sh("settings put system notification_cooldown_enabled 0"); sh("settings put global heads_up_notifications_enabled 1"); post(2, True, "h3_no_cooldown")
def tab():
    sh("cmd statusbar collapse"); sh("am start -n %s/.MainActivity" % P.PKG); time.sleep(3)
    press("^Settings$"); press("^Add the widget$", wait=8); n = find("(?i)^add( to home screen| automatically)?$", wait=12, last=True); tap(n); time.sleep(2)
    sh("input keyevent BACK; input keyevent HOME"); time.sleep(6); adb("logcat", "-c")
    for i, w in enumerate(("tab_india", "tab_world", "tab_india")):
        tap(find("id/%s$" % w, wait=6)); time.sleep(0.8); shot("w%d_%s_a" % (i, w)); time.sleep(4); shot("w%d_%s_b" % (i, w))
    say("\n".join([l for l in adb("logcat", "-d", "-v", "time").splitlines() if re.search(r"AppWidget|RemoteViews", l)][:40]))
for f in (early, late, nocool, tab): step(f)
