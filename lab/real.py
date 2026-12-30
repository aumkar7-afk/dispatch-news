"""The widget check of "Update Gist.bat", step by step as on the laptop, on the virtual phone and without root"""
import sys; sys.path.insert(0, "lab")
import os; os.environ["BUILD"] = "new"
src = open("lab/toggle.py").read().split("for f in (place, slow")[0]; exec(src)
def as_on_the_laptop():
    say(adb("unroot").strip()); time.sleep(4); adb("wait-for-device"); say(sh("id").strip()[:80])
    sh("settings put system show_touches 0")
    say(adb("push", "kit/widget-check.sh", "/data/local/tmp/widget-check.sh").strip()[-80:])
    say(sh("sh /data/local/tmp/widget-check.sh", timeout=120).strip()); say(adb("pull", "/data/local/tmp/gist.mp4", "shots/real.mp4").strip()[-100:]); shot("real_end")
    say(sh("dumpsys package %s | grep -q 'POST_NOTIFICATIONS: granted=true' && echo granted || echo not granted" % P.PKG).strip())
def other_page():
    sh("input keyevent HOME"); time.sleep(1); sh("input keyevent HOME"); time.sleep(2); shot("first_page"); say(sh("sh /data/local/tmp/widget-check.sh", timeout=120).strip()); shot("other_page_end"); say(sh("ls -l /data/local/tmp").strip())
for f in (place, as_on_the_laptop, other_page, launcher, light, headline): step(f)
say(P.bad or "ALL GOOD")
