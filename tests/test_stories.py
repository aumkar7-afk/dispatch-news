import datetime as dt, json, os, random, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import stories
from pathlib import Path

NOW = dt.datetime(2026, 12, 29, 12, 0, tzinfo=dt.timezone.utc)
N = [0]


def it(title, source, mins, summary="", scope="international", cats=("world",), **more):
    N[0] += 1
    x = {"id": "id%d" % N[0], "title": title, "summary": summary, "source": source, "scope": scope, "lang": "en", "cats": list(cats),
         "link": "https://x.test/%d" % N[0], "img": "", "published": (NOW - dt.timedelta(minutes=mins)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    x.update(more)
    return x


def filler(n=400):
    """Unrelated reports. Word weights only make sense in a crowd: a real day has about 2000 of these."""
    r = random.Random(7)
    vocab = ["".join(r.choice("bdfgklmnprstvz") + r.choice("aeiou") for _ in range(r.choice((2, 3, 4)))) for _ in range(1500)]
    return [it(" ".join(r.sample(vocab, 8)).capitalize(), "Filler %d" % (k % 9), 7 * k % 2000 + 3) for k in range(n)]


QUAKE = [("Powerful earthquake strikes northern Chile, buildings collapse in Iquique", "BBC News", 100),
         ("Magnitude 8.1 earthquake hits northern Chile", "Al Jazeera", 95),
         ("Chile earthquake: buildings collapse in Iquique after 8.1 quake", "The Guardian", 92),
         ("Tsunami warning after 8.1 earthquake strikes northern Chile", "Sky News", 90),
         ("Earthquake of magnitude 8.1 strikes off northern Chile coast", "France 24", 85),
         ("At least 20 dead as earthquake strikes northern Chile", "NPR", 80),
         ("Northern Chile earthquake kills at least 20, tsunami warning issued", "DW", 75),
         ("Chile earthquake death toll rises as rescuers search Iquique", "ABC News", 60)]


class Stories(unittest.TestCase):
    def build(self, items):
        c, st, tops = stories.annotate(items)
        return stories.build_brief(c, st, tops, NOW.timestamp())

    def test_same_event_in_other_words_is_one_story(self):
        items = filler() + [it(*q) for q in QUAKE]
        self.build(items)
        ids = {i["cl"] for i in items if "hile" in i["title"]}
        self.assertEqual(len(ids), 1)
        self.assertEqual(sum(i["cl"] in ids for i in items), len(QUAKE))

    def test_many_outlets_fast_is_huge_and_rings_once(self):
        b = self.build(filler() + [it(*q) for q in QUAKE])
        self.assertEqual(len(b["alerts"]), 1)
        a = b["alerts"][0]
        self.assertTrue(all(a["at"]), a["at"])
        self.assertLessEqual(a["at"][2], a["at"][1]); self.assertLessEqual(a["at"][1], a["at"][0])
        self.assertEqual(a["o"], 8); self.assertEqual(a["sc"], "w")
        self.assertIn("hile", b["stories"][0]["title"])

    def test_two_outlets_do_not_ring(self):
        self.assertEqual(self.build(filler() + [it(*q) for q in QUAKE[:2]])["alerts"], [])

    def test_two_feeds_of_the_bbc_count_once(self):
        a = [it("Rower Anna Berg wins gold at world final in Lucerne", s, 30 + k) for k, s in enumerate(("BBC News", "BBC Sport", "BBC Hindi"))]
        self.assertEqual(self.build(filler() + a)["alerts"], [])

    def test_picture_fits_the_headline(self):
        items = filler() + [it(*q) for q in QUAKE]
        new = [it("The Hindu editorial: Chile earthquake lessons for northern Chile", "The Hindu", 5, link="https://x.test/opinion/editorial/1", img="https://x.test/editorial.jpg"),
               it("Chile football league postpones matches after earthquake", "BBC Sport", 8, img="https://x.test/football.jpg")]
        next(i for i in items if i["source"] == "DW")["img"] = "https://x.test/quake.jpg"
        c, st, tops = stories.annotate(items + new)
        lead = next(k for k, i in enumerate(c.items) if i["source"] == "NPR")
        self.assertEqual(stories.picture(c, lead, range(len(c.items))), "https://x.test/quake.jpg")

    def test_live_pages_and_questions_never_lead_as_breaking(self):
        qs = [("Chile earthquake live updates: what we know so far", "BBC News", 30), ("What we know about the Chile earthquake", "Al Jazeera", 28),
              ("Chile earthquake: live updates", "The Guardian", 25), ("Chile earthquake explained: why did it happen?", "NPR", 20)]
        for a in self.build(filler() + [it(*q) for q in qs])["alerts"]:
            self.assertIsNone(a["at"][0]); self.assertIsNone(a["at"][1])

    def test_an_interview_never_leads(self):
        talk = it("Former official on whether the Chile earthquake was a surprise", "NPR", 50, "NPR's A Martínez asks Daniel Smith, a former official, about the earthquake in northern Chile.")
        for news in (QUAKE[:3], QUAKE[5:]):
            s = self.build([it(t, o, m, "Rescuers are searching for people in Iquique after the strong earthquake.") for t, o, m in news] + [talk] + filler())["stories"][0]
            self.assertNotIn("whether", s["title"])
            self.assertNotIn("whether", (s.get("now") or {}).get("h", ""))

    def test_a_clip_does_not_speak_for_a_story(self):
        items = [it(t, o, m, "Rescuers are searching for people in Iquique after the strong earthquake.") for t, o, m in QUAKE[:4]]
        first = self.build(items + filler())["stories"][0]
        for i in items:
            if i["title"] == first["title"]:
                i["link"] = "https://www.example.com/news/video/chile-earthquake-123"
        s = self.build(items + filler())["stories"][0]
        self.assertNotEqual(s["title"], first["title"])

    def test_a_side_story_does_not_speak_for_the_topic(self):
        big = [it(t, o, m + 300) for t, o, m in QUAKE[:5]]
        side = [it("Chile wine exports reach a record", "CNBC", 20), it("Chile elects its first poet as mayor of Valparaiso", "Euronews", 15)]
        c, _, _ = stories.annotate(big + side + filler())
        at = {i["id"]: k for k, i in enumerate(c.items)}
        groups = [sorted((at[i["id"]] for i in big), key=lambda k: c.time[k])] + [[at[i["id"]]] for i in side]
        lead = stories.main_story(c, groups, NOW.timestamp())
        self.assertTrue(all("earthquake" in c.items[k]["title"].lower() for k in lead))

    def test_india_story_scope(self):
        t = [("Seven killed as gunmen open fire in Manipur's Kamjong district", "The Hindu", 60), ("Gunmen kill seven in Manipur's Kamjong district", "NDTV", 55),
             ("Manipur: seven shot dead in Kamjong district", "Hindustan Times", 50), ("Seven gunned down in Kamjong, Manipur", "Times of India", 45)]
        b = self.build(filler() + [it(*q, scope="national") for q in t])
        self.assertEqual(b["alerts"][0]["sc"], "i"); self.assertEqual(b["stories"][0]["sc"], "i")

    def test_hindi_without_translation_is_left_alone(self):
        items = filler() + [it("\u092a\u094d\u0930\u0927\u093e\u0928\u092e\u0902\u0924\u094d\u0930\u0940", "BBC Hindi", 10, lang="hi")]
        self.build(items)
        self.assertEqual(items[-1]["cl"], items[-1]["id"])

    def test_stem_and_names(self):
        self.assertEqual(stories.stem("cubans"), "cuba"); self.assertEqual(stories.stem("strikes"), stories.stem("strike"))
        self.assertEqual(stories.stem("killed"), stories.stem("kill"))


class Publish(unittest.TestCase):
    def test_summaries_for_reading_aloud_end_with_a_sentence(self):
        import publish
        self.assertEqual(publish.whole_sentences("All good."), "All good.")
        self.assertEqual(publish.whole_sentences("The president said the strike hit two ports near the capital. More could follow if the\u2026"),
                         "The president said the strike hit two ports near the capital.")
        self.assertEqual(publish.whole_sentences("Zelensky says a new strike is planned this\u2026"), "")

    def test_the_newest_development_is_read_out_too(self):
        import publish
        self.assertEqual(publish.spoken({"sum": "Two ports were hit"}), "Two ports were hit.")
        self.assertEqual(publish.spoken({"sum": "Two ports were hit.", "now": {"h": "Talks begin in Geneva"}}), "Two ports were hit. Latest: Talks begin in Geneva.")
        self.assertEqual(publish.spoken({"sum": "", "now": {"h": "Will talks begin?"}}), "Latest: Will talks begin?")

    def run_it(self, items, env=None):
        d = tempfile.mkdtemp()
        data = {"generated": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "retain_hours": 72, "feeds_ok": 3, "feeds_total": 3, "items": items, "sources": []}
        Path(d, "news.json").write_text(json.dumps(data), encoding="utf-8")
        e = dict(os.environ, DATA_DIR=d, SOFT="0", APK_RELEASE="Gist build 12", **(env or {}))
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "publish.py")], env=e, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return {n: json.loads(Path(d, n + ".json").read_text(encoding="utf-8")) for n in ("news", "brief", "alerts", "latest", "widget", "meta")}

    def test_all_files_agree(self):
        out = self.run_it(filler() + [it(*q) for q in QUAKE])
        stamps = {out[n]["generated"] for n in out}
        self.assertEqual(len(stamps), 1)
        self.assertEqual(out["meta"]["app"], 12)
        self.assertEqual(out["widget"]["world"][0]["o"], 8)
        self.assertEqual(out["alerts"]["v"], 1)
        self.assertEqual(out["alerts"]["top"][0]["id"], out["brief"]["stories"][0]["id"])
        ids = {r[0] for r in out["latest"]["items"]}
        self.assertTrue(set(out["alerts"]["alerts"][0]["ids"]) <= ids)

    def test_lonely_old_reports_leave_first(self):
        out = self.run_it(filler() + [it(*q) for q in QUAKE] + [it("A lonely report about nothing much at all", "X", 27 * 60), it("Another quiet report from the coast", "X", 5 * 60)])
        titles = {i["title"] for i in out["news"]["items"]}
        self.assertNotIn("A lonely report about nothing much at all", titles)
        self.assertIn("Another quiet report from the coast", titles)

    def test_rules_are_ones_the_phone_understands(self):
        r = self.run_it(filler())["alerts"]["rules"]
        self.assertEqual(set(r), {"max", "gap_min", "gap_huge_min", "late_min", "every_min"})
        self.assertGreaterEqual(r["every_min"], 10)


if __name__ == "__main__":
    unittest.main(verbosity=1)
