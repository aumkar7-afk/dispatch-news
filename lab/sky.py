import sys, time, re, json, urllib.request, subprocess
sys.argv = ["phone.py", "Gist.apk"]; sys.path.insert(0, "tests")
import phone as P
from phone import sh, adb, say, shot, step
import websocket
def cdp(expr):
    pid = sh("pidof " + P.PKG).strip().split()[0]
    adb("forward", "tcp:9333", "localabstract:webview_devtools_remote_" + pid)
    out = []
    for t in json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=20).read()):
        if t.get("type") != "page": continue
        ws = websocket.create_connection(t["webSocketDebuggerUrl"], timeout=20, suppress_origin=True)
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": expr, "returnByValue": True}}))
        while True:
            m = json.loads(ws.recv())
            if m.get("id") == 1: out.append((t["url"][:90], m["result"].get("result", {}).get("value"))); break
        ws.close()
    return out
def go():
    P.prepare(); say(adb("install", "-r", "Gist.apk", timeout=180).strip()[-60:]); sh("am start -W -n %s/.MainActivity" % P.PKG); time.sleep(8)
    todo = [i for i in P.web("news")["items"] if i["source"] in ("Sky News", "France 24", "Euronews")]
    seen = {}
    for i in todo:
        if seen.setdefault(i["source"], 0) >= 2: continue
        seen[i["source"]] += 1
        for reader in (True,):
            since = P.clock(); sh("am start -n %s/.ArticleActivity --es url '%s' --es title x --es source '%s'" % (P.PKG, i["link"], i["source"]))
            line = P.reader_line(since, 25); time.sleep(5)
            say(i["source"], i["link"]); say("   ", line)
            try:
                for u, v in cdp("JSON.stringify({t:document.title,len:document.documentElement.outerHTML.length,p:document.querySelectorAll('p').length,body:(document.body?document.body.innerText:'').slice(0,300),bg:getComputedStyle(document.body||document.documentElement).display+' '+getComputedStyle(document.body||document.documentElement).visibility+' '+getComputedStyle(document.body||document.documentElement).opacity,st:(performance.getEntriesByType('navigation')[0]||{}).responseStatus,html:document.documentElement.outerHTML.slice(0,900)})"): say("   ", u, v)
            except Exception as e: say("   cdp", e)
            shot("sky_%s_%d" % (i["source"].replace(" ", ""), seen[i["source"]])); sh("input keyevent BACK"); time.sleep(1)
step(go)
