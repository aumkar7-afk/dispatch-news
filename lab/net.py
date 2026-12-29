import sys, time, re, threading
sys.argv = ["phone.py", "Gist.apk"]
sys.path.insert(0, "tests")
import phone as P
from phone import sh, adb, say, debug, b64feed, find, tap, step, applog
PKG = P.PKG
def last(n=2): return " || ".join(applog().split("--- updates")[0].strip().splitlines()[-n:])
def uid(): return re.search(r"uid:(\d+)", sh("cmd package list packages -U " + PKG)).group(1)
def net(label):
    u = uid()
    say(label, "| deep", sh("dumpsys deviceidle get deep").strip(), "| light", sh("dumpsys deviceidle get light").strip(), "| ping ip", re.findall(r"\d+% packet loss", sh("ping -c 1 -W 2 8.8.8.8")), "| ping name", (sh("ping -c 1 -W 2 aumkar7-afk.github.io").strip().splitlines() or [""])[0][:90])
    say("   wifi", sh("dumpsys wifi | grep -m3 -iE 'Wi-Fi is|mNetworkInfo|Supplicant state'").strip().replace("\n", " ; ")[:300])
    say("   policy", " ; ".join([l.strip() for l in sh("dumpsys netpolicy").splitlines() if u in l][:12])[:900])
    say("   conn", " ; ".join([l.strip() for l in sh("dumpsys connectivity").splitlines() if re.search(r"(?i)active default network|blocked|bg.*restrict", l)][:8])[:900])
def look(label):
    t = time.time(); r = sh("am broadcast -n %s/.DebugReceiver -a look" % PKG, timeout=60)
    say(label, "took %.1f s ->" % (time.time() - t), last(1))
def start():
    P.prepare()
    say(adb("install", "-r", "Gist.apk", timeout=180).strip()[-60:])
    sh("am start -W -n %s/.MainActivity" % PKG)
    n = find("permission_allow_button", wait=40); tap(n) if n else say("no question")
    time.sleep(5); sh("input keyevent HOME"); time.sleep(2)
    say(last(3))
def awake(): net("awake"); look("look awake")
def dark():
    sh("am set-standby-bucket %s active; dumpsys battery unplug; svc power stayon false; input keyevent SLEEP" % PKG); time.sleep(8)
    net("screen off"); look("look with the screen off")
def idle():
    say(sh("dumpsys deviceidle force-idle deep").strip()); time.sleep(3)
    net("deep idle"); look("look in deep idle, no permission")
    time.sleep(3)
    say(sh("cmd deviceidle tempwhitelist -d 15000 " + PKG).strip()); time.sleep(0.3)
    look("look in deep idle, on the short list"); say("   list", sh("cmd deviceidle tempwhitelist").strip()[:200])
    time.sleep(3)
    say(sh("cmd deviceidle whitelist +" + PKG).strip()); time.sleep(1); look("look in deep idle, exempt"); say(sh("cmd deviceidle whitelist -" + PKG).strip())
def alarm():
    time.sleep(12)
    sh("cmd deviceidle tempwhitelist -d 20000 " + PKG); debug("feed", b64feed([], every=5)); say(last(1)); time.sleep(21)
    say("short list empty again:", sh("cmd deviceidle tempwhitelist").strip()[:200], "|", sh("dumpsys deviceidle get deep").strip())
    adb("logcat", "-c")
    before = applog().count(" alarm: "); t0 = time.time(); seen = []
    while time.time() - t0 < 420:
        l = sh("cmd deviceidle tempwhitelist").strip().replace("\n", " ")
        if "dispatch" in l or uid() in l:
            u = uid(); seen.append("%s %s | %s" % (sh("date +%H:%M:%S.%N").strip()[:12], l[:160], " ; ".join([x.strip() for x in sh("dumpsys netpolicy").splitlines() if u in x][:8])[:400]))
        if applog().count(" alarm: ") > before: break
        time.sleep(0.4)
    say("alarm after %.0f s" % (time.time() - t0)); say("\n".join(seen[:25])); say(last(2))
    say("\n".join([x[:260] for x in adb("logcat", "-d", "-v", "time").splitlines() if re.search(r"(?i) Gist |DnsResolver|resolv|netd|TempAllow|tempwhitelist|dispatch.news|NetworkPolicy", x)][-60:]))
    net("after the alarm")
for f in (start, awake, dark, idle, alarm): step(f)
