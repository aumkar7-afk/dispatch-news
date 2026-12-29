import datetime as dt, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fetch

def rfc(h_ago):
    t = fetch.now_utc() - dt.timedelta(hours=h_ago)
    return t.strftime("%a, %d %b %Y %H:%M:%S GMT")

def rss(*items):
    body = "".join("<item><title>%s</title><link>%s</link><description>%s</description><pubDate>%s</pubDate></item>" % i for i in items)
    return ("<?xml version='1.0'?><rss version='2.0'><channel><title>t</title>%s</channel></rss>" % body).encode()

ATOM = b"""<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom'><title>x</title>
<entry><title>Atom story about the budget &amp; taxes</title><link href='https://ex.com/atom1'/><updated>2099-01-01T00:00:00Z</updated><summary>&lt;p&gt;Hello&lt;/p&gt;</summary></entry></feed>"""

FEEDS = {
 "https://a/world": rss(("Israel and Hamas agree to ceasefire deal after talks in Cairo", "https://a/1", "<b>Body</b> text", rfc(2)),
                       ("Local council approves new cycle lanes", "https://a/2", "", rfc(3))),
 "https://a/top":   rss(("Israel and Hamas agree to ceasefire deal after talks in Cairo", "https://a/1", "Longer body text here", rfc(2))),
 "https://b/world": rss(("Ceasefire deal agreed between Israel and Hamas, Cairo talks end", "https://b/9", "", rfc(1)),
                       ("Apple unveils new chip for laptops", "https://b/10", "", rfc(1))),
 "https://c/atom":  ATOM,
}

def feed(i, url, cat, name="N", scope="international"):
    return {"id": i, "name": name, "scope": scope, "category": cat, "lang": "en", "url": url, "enabled": True}

class T(unittest.TestCase):
    def setUp(self):
        self.now = fetch.now_utc()
        self._orig = fetch.fetch_bytes
        def fake(url, timeout=20):
            if url in FEEDS: return FEEDS[url]
            raise OSError("boom")
        fetch.fetch_bytes = fake
    def tearDown(self):
        fetch.fetch_bytes = self._orig

    def test_rss_and_atom_parse(self):
        a = fetch.parse_feed(FEEDS["https://a/world"], feed("a","u","world"), self.now)
        self.assertEqual(len(a), 2); self.assertEqual(a[0]["summary"], "Body text")
        b = fetch.parse_feed(ATOM, feed("c","u","top"), self.now)
        self.assertEqual(b[0]["title"], "Atom story about the budget & taxes")
        self.assertEqual(b[0]["summary"], "Hello")
        self.assertLessEqual(fetch.parse_iso(b[0]["published"]), self.now + dt.timedelta(seconds=1))  # future date clamped

    def test_merge_unions_categories_and_keeps_best_summary(self):
        x = fetch.parse_feed(FEEDS["https://a/world"], feed("a","u","world"), self.now)
        y = fetch.parse_feed(FEEDS["https://a/top"], feed("a2","u","top"), self.now)
        m = fetch.merge([], x + y, self.now)
        one = [i for i in m if i["link"] == "https://a/1"]
        self.assertEqual(len(one), 1); self.assertEqual(one[0]["cats"], ["top", "world"])
        self.assertEqual(one[0]["summary"], "Longer body text here")

    def test_same_outlet_same_headline_two_links_is_one_report(self):
        a = fetch.parse_feed(rss(("Singapore charges Megaspeed over chips", "https://a/x", "", rfc(2))), feed("a", "u", "business"), self.now)
        b = fetch.parse_feed(rss(("Singapore charges Megaspeed over chips!", "https://a/y", "More text", rfc(1))), feed("a2", "u", "tech"), self.now)
        m = fetch.merge([], a + b, self.now)
        self.assertEqual(len(m), 1); self.assertEqual(m[0]["cats"], ["business", "tech"]); self.assertEqual(m[0]["summary"], "More text")

    def test_rewritten_headline_replaces_the_old_one(self):
        a = fetch.parse_feed(rss(("Explosion reported in Lagos", "https://a/x", "First words", rfc(5))), feed("a", "u", "world"), self.now)
        a[0].update(title_en="old", summary_en="old")
        b = fetch.parse_feed(rss(("Explosion in Lagos kills 12", "https://a/x", "", rfc(1))), feed("a", "u", "world"), self.now)
        m = fetch.merge(a, b, self.now)
        self.assertEqual([(i["title"], i["summary"], i["published"]) for i in m], [("Explosion in Lagos kills 12", "First words", a[0]["published"])])
        self.assertNotIn("title_en", m[0])

    def test_summary_without_link_lists(self):
        self.assertEqual(fetch.clean_summary('<p>Foreign secretary says he has seen no evidence to \u2018justify this\u2019</p><ul><li><a href="x">US attacks Cuba \u2013 live updates</a></li></ul>'
                                             '<p>The UK cannot support it. More words here</p> <a href="x">Continue reading...</a>'),
                         "Foreign secretary says he has seen no evidence to \u2018justify this\u2019. The UK cannot support it. More words here")
        self.assertEqual(fetch.clean_summary("Plain words &amp; more"), "Plain words & more")
        self.assertEqual(fetch.clean_summary(None), "")

    def test_newest_words_of_an_outlet_count(self):
        a = fetch.parse_feed(rss(("Storm hits Lagos", "https://a/x", "A long old summary with links in it", rfc(5))), feed("a", "u", "world"), self.now)
        b = fetch.parse_feed(rss(("Storm hits Lagos", "https://a/x", "New summary", rfc(5))), feed("a", "u", "world"), self.now)
        self.assertEqual(fetch.merge(a, b, self.now)[0]["summary"], "New summary")

    def test_stock_pictures_are_no_pictures(self):
        pics = ["https://p/logo/US_News_1767090888271_1767090921295.png", "https://p/abc_news_default_2000x2000.jpg", "https://p/same.jpg", "https://p/same.jpg", "https://p/same.jpg",
                "https://p/1600x900/logo/UKRAINE-CRISIS-18__1798467.jpg", "https://p/twice.jpg", "https://p/twice.jpg"]
        items = [{"img": u} for u in pics]
        fetch.drop_stock_pictures(items)
        self.assertEqual([i["img"] for i in items], [""] * 5 + pics[5:])

    def test_invisible_characters_removed_but_hindi_joiners_kept(self):
        self.assertEqual(fetch.clean_text("Sheikh \u2060Hasina\u200b arrives"), "Sheikh Hasina arrives")
        self.assertIn("\u200d", fetch.clean_text("\u0915\u094d\u200d\u0937"))

    def test_hindi_text_is_marked_hindi_even_if_feed_says_english(self):
        items = fetch.fix_lang([{"title": "प्रधानमंत्री ने बैठक की", "lang": "en"}, {"title": "Prime Minister meets", "lang": "en"}])
        self.assertEqual([i["lang"] for i in items], ["hi", "en"])

    def test_old_items_dropped(self):
        old = fetch.parse_feed(rss(("Ancient news story about something","https://a/old","",rfc(200))), feed("a","u","top"), self.now)
        self.assertEqual(fetch.merge([], old, self.now), [])

    def run_main(self, feeds, prev=None):
        d = tempfile.mkdtemp(); out = os.path.join(d, "news.json")
        cfgfile = os.path.join(fetch.ROOT, "sources.json"); backup = open(cfgfile).read()
        try:
            json.dump({"feeds": feeds}, open(cfgfile, "w"))
            os.environ["OUT_FILE"] = out
            if prev: 
                pf = os.path.join(d, "prev.json"); json.dump(prev, open(pf, "w")); os.environ["PREV_FILE"] = pf
            else: os.environ.pop("PREV_FILE", None)
            fetch.main()
        finally:
            open(cfgfile, "w").write(backup)
        return json.load(open(out))

    def test_one_dead_feed_keeps_old_items_and_marks_stale(self):
        first = self.run_main([feed("a","https://a/world","world"), feed("dead","https://dead/x","top",name="Dead")])
        self.assertEqual(first["feeds_ok"], 1)
        dead = [s for s in first["sources"] if s["id"] == "dead"][0]
        self.assertFalse(dead["ok"]); self.assertTrue(dead["error"])
        # next run: feed a now dies too, but b works; a's earlier items survive
        second = self.run_main([feed("a","https://dead/a","world"), feed("b","https://b/world","world",name="B")], prev=first)
        links = {i["link"] for i in second["items"]}
        self.assertIn("https://a/1", links); self.assertIn("https://b/9", links)
        a = [s for s in second["sources"] if s["id"] == "a"][0]
        self.assertFalse(a["ok"]); self.assertEqual(a["last_ok"], first["sources"][0]["last_ok"])

    def test_old_thumbnails_dropped_and_meta_written(self):
        first = self.run_main([feed("a","https://a/world","world")])
        for it in first["items"]:
            it["img"] = "https://img/x.jpg"
        first["items"][0]["published"] = fetch.iso(self.now - dt.timedelta(hours=40))
        second = self.run_main([feed("a","https://a/world","world")], prev=first)
        by = {i["link"]: i for i in second["items"]}
        old = [i for i in second["items"] if i["id"] == first["items"][0]["id"]][0]
        self.assertEqual(old["img"], "")
        meta = json.load(open(os.path.join(os.path.dirname(os.environ["OUT_FILE"]), "meta.json")))
        self.assertEqual(meta["generated"], second["generated"])

    def test_all_dead_exits_nonzero(self):
        with self.assertRaises(SystemExit) as cm:
            self.run_main([feed("d1","https://dead/1","top")])
        self.assertEqual(cm.exception.code, 1)

if __name__ == "__main__":
    unittest.main(verbosity=2)
