U=https://news.sky.com/story/putin-admits-russian-missile-crossed-into-finland-following-technical-malfunction-13558423
U=$(curl -sS "${APP_URL}data/news.json" | python3 -c "import json,sys; print([i['link'] for i in json.load(sys.stdin)['items'] if i['source']=='Sky News'][0])")
echo "$U"
W="Mozilla/5.0 (Linux; Android 17; sdk_gphone64_x86_64 Build/CE2A.260420.051.A3) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/145.0.7632.0 Mobile Safari/537.36"
t() { echo "== $1"; shift; curl -sSL --compressed --max-time 25 -o out.html -w "%{http_code} %{size_download} %{url_effective}\n" "$@" "$U"; grep -o "<title>[^<]*" out.html | head -1; grep -c "<p" out.html; }
t "plain" -A "$W"
t "requested with" -A "$W" -H "X-Requested-With: app.dispatch.news"
t "hints" -A "$W" -H 'sec-ch-ua: "Android WebView";v="145", "Chromium";v="145", "Not A(Brand";v="24"' -H "sec-ch-ua-mobile: ?1" -H 'sec-ch-ua-platform: "Android"' -H "Upgrade-Insecure-Requests: 1" -H "Sec-Fetch-Site: none" -H "Sec-Fetch-Mode: navigate" -H "Sec-Fetch-Dest: document"
