import sys
sys.argv = ["phone.py", "Gist.apk"]; sys.path.insert(0, "tests")
import phone as P
def media():
    P.say(P.sh("dumpsys media_session | grep -v '^$' | head -60")); P.say(P.sh("dumpsys audio | grep -i -E 'piid|uid:' | tail -15")); P.say(P.applog()[-900:])
old = P.listen_from_the_alert
def listen_from_the_alert():
    old(); media()
for f in (P.prepare, P.install, P.first_open, P.pop_up, P.settings_and_back, P.morning_brief, listen_from_the_alert, P.no_crashes): P.step(f)
P.say(P.bad or "ALL GOOD")
