import concurrent.futures as cf, json, sys, time, re, urllib.request, os
import feedparser
UA="Mozilla/5.0 (compatible; PersonalNewsReader/1.0; +personal use)"
C={
"sky-world":"https://feeds.skynews.com/feeds/rss/world.xml","sky-home":"https://feeds.skynews.com/feeds/rss/home.xml",
"cbs-world":"https://www.cbsnews.com/latest/rss/world","cbs-main":"https://www.cbsnews.com/latest/rss/main",
"abc-intl":"https://abcnews.go.com/abcnews/internationalheadlines","abc-top":"https://abcnews.go.com/abcnews/topstories",
"cnbc-top":"https://www.cnbc.com/id/100003114/device/rss/rss.html","cnbc-world":"https://www.cnbc.com/id/100727362/device/rss/rss.html",
"euronews":"https://www.euronews.com/rss?level=theme&name=news","cbc-world":"https://www.cbc.ca/webfeed/rss/rss-world",
"abc-au":"https://www.abc.net.au/news/feed/51120/rss.xml","un":"https://news.un.org/feed/subscribe/en/news/all/rss.xml",
"politico-eu":"https://www.politico.eu/feed/","pbs":"https://www.pbs.org/newshour/feeds/rss/headlines","independent":"https://www.independent.co.uk/news/world/rss",
"cnn-world":"http://rss.cnn.com/rss/edition_world.rss","nbc-world":"https://feeds.nbcnews.com/nbcnews/public/world","fox":"https://moxie.foxnews.com/google-publisher/world.xml",
"indiatoday-home":"https://www.indiatoday.in/rss/home","indiatoday-top":"https://www.indiatoday.in/rss/1206578",
"et-top":"https://economictimes.indiatimes.com/rssfeedstopstories.cms","et-default":"https://economictimes.indiatimes.com/rssfeedsdefault.cms","et-markets":"https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
"bs-top":"https://www.business-standard.com/rss/home_page_top_stories.rss","moneycontrol":"https://www.moneycontrol.com/rss/latestnews.xml","mc-biz":"https://www.moneycontrol.com/rss/business.xml",
"theprint":"https://theprint.in/feed/","scroll":"https://scroll.in/feed","thewire":"https://thewire.in/rss","news18-india":"https://www.news18.com/commonfeeds/v1/eng/rss/india.xml",
"firstpost":"https://www.firstpost.com/commonfeeds/v1/mfp/rss/india.xml","deccan":"https://www.deccanherald.com/rss-feed/33","businessline":"https://www.thehindubusinessline.com/feeder/default.rss",
"ie-india":"https://indianexpress.com/section/india/feed/","ie-top":"https://indianexpress.com/feed/","tribune":"https://www.tribuneindia.com/rss/feed?catId=6",
"mint-companies":"https://www.livemint.com/rss/companies","mint-markets":"https://www.livemint.com/rss/markets","mint-politics":"https://www.livemint.com/rss/politics",
"pib-l1r3":"https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3","pib-l2r3":"https://pib.gov.in/RssMain.aspx?ModId=6&Lang=2&Regid=3","pib-l1r1":"https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1","pib-l1r0":"https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=0",
"hbr":"https://feeds.hbr.org/harvardbusiness","mckinsey":"https://www.mckinsey.com/insights/rss","economist-biz":"https://www.economist.com/business/rss.xml","ft-home":"https://www.ft.com/rss/home",
"toi-india":"https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms","toi-world":"https://timesofindia.indiatimes.com/rssfeeds/296589292.cms","toi-biz":"https://timesofindia.indiatimes.com/rssfeeds/1898055.cms",
"ndtv-india":"https://feeds.feedburner.com/ndtvnews-india-news","ndtv-world":"https://feeds.feedburner.com/ndtvnews-world-news","ndtv-profit":"https://feeds.feedburner.com/ndtvprofit-latest",
"ht-world":"https://www.hindustantimes.com/feeds/rss/world-news/rssfeed.xml","ht-biz":"https://www.hindustantimes.com/feeds/rss/business/rssfeed.xml","hindu-intl":"https://www.thehindu.com/news/international/feeder/default.rss",
"ansa-en":"https://www.ansa.it/english/news/english_nr_rss.xml","thelocal-it":"https://feeds.thelocal.com/rss/it",
}
os.makedirs('raw',exist_ok=True)
def one(kv):
    k,u=kv; t=time.time()
    try:
        r=urllib.request.Request(u,headers={"User-Agent":UA,"Accept":"application/rss+xml, application/xml, text/xml, */*"})
        with urllib.request.urlopen(r,timeout=20) as f: b=f.read(6_000_000); st=f.status
        open('raw/'+k+'.xml','wb').write(b)
        p=feedparser.parse(b); e=p.entries
        times=[x.get('published') or x.get('updated') or '' for x in e]
        return dict(k=k,ok=bool(e),st=st,n=len(e),ms=int((time.time()-t)*1000),t0=times[:1],t9=times[-1:],titles=[x.get('title','')[:100] for x in e[:4]],sums=[re.sub('<[^>]+>','',x.get('summary',''))[:80] for x in e[:1]],img=any(x.get('media_thumbnail') or x.get('media_content') or x.get('enclosures') for x in e[:5]))
    except Exception as ex: return dict(k=k,ok=False,err=('%s %s'%(type(ex).__name__,ex))[:120])
with cf.ThreadPoolExecutor(12) as x: R=list(x.map(one,C.items()))
json.dump(R,open('feeds.json','w'),ensure_ascii=False,indent=0)
