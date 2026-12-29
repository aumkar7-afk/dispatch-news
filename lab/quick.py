import sys
sys.argv = ["phone.py", "Gist.apk"]; sys.path.insert(0, "tests")
import phone as P
for f in (P.prepare, P.install, P.first_open, P.listen_from_the_alert, P.listen, P.followed_word, P.widget, P.no_crashes): P.step(f)
P.say(P.bad or "ALL GOOD")
