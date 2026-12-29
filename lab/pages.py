import json, os, re, subprocess, time, urllib.request
SITE = os.environ["APP_URL"]; os.makedirs("pages", exist_ok=True)
news = json.loads(urllib.request.urlopen(SITE + "data/news.json?t=%d" % time.time(), timeout=60).read())
open("pages/news.json", "w").write(json.dumps(news)); open("pages/brief.json", "wb").write(urllib.request.urlopen(SITE + "data/brief.json?t=%d" % time.time(), timeout=60).read())
UA = "Mozilla/5.0 (Linux; Android 17; Pixel 9a) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/145.0.0.0 Mobile Safari/537.36"
n, index = {}, []
import random
random.seed(5); items = news["items"][60:]; random.shuffle(items)
for i in items:
    if i["lang"] != "en" or i.get("type") == "government" or n.get(i["source"], 0) >= 4 or not i["link"].startswith("https"):
        continue
    n[i["source"]] = n.get(i["source"], 0) + 1
    f = "%s_%d.html" % (re.sub(r"\W+", "", i["source"]), n[i["source"]])
    r = subprocess.run(["curl", "-sSL", "--compressed", "--max-time", "25", "-A", UA, "-H", "Accept: text/html,application/xhtml+xml", "-H", "Accept-Language: en-GB,en;q=0.9", "-H", 'sec-ch-ua: "Android WebView";v="145", "Chromium";v="145", "Not A(Brand";v="24"', "-H", "sec-ch-ua-mobile: ?1", "-H", 'sec-ch-ua-platform: "Android"', "-H", "Upgrade-Insecure-Requests: 1", "-H", "Sec-Fetch-Site: none", "-H", "Sec-Fetch-Mode: navigate", "-H", "Sec-Fetch-Dest: document", "-o", "pages/" + f, "-w", "%{http_code} %{url_effective}", i["link"]], capture_output=True, text=True)
    code, _, url = r.stdout.partition(" ")
    index.append({"file": f, "code": code, "url": url, "title": i["title"], "source": i["source"]})
    print(f, code, os.path.getsize("pages/" + f) if os.path.exists("pages/" + f) else 0, url[:120], flush=True)
json.dump(index, open("pages/index.json", "w"))
# is a page blank in a real browser without any blocking?
for i in [x for x in index if x["source"] in ("Sky News", "France 24")][:4]:
    r = subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=411,923", "--user-agent=" + UA, "--virtual-time-budget=9000", "--screenshot=pages/%s.png" % i["file"], i["url"]], capture_output=True, text=True, timeout=90)
    print(i["file"], r.returncode)
