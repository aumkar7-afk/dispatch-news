package app.dispatch.news;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/** Run with: bash tests/java.sh */
public class AlertRulesTest {
    static final TimeZone ROME = TimeZone.getTimeZone("Europe/Rome");
    static final long MIN = AlertRules.MIN, HOUR = AlertRules.HOUR;
    static int failed = 0, passed = 0;

    static void ok(boolean good, String what) {
        if (good) passed++;
        else {
            failed++;
            System.out.println("FAILED: " + what);
        }
    }

    static long t(String utc) {
        return AlertRules.iso("2026-12-" + utc + ":00Z");
    }

    static String iso(long t) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return f.format(new Date(t));
    }

    /** level 1 = huge at once, 2 = important, 3 = notable */
    static JSONObject alert(String id, long at, int level, int outlets, String... words) {
        JSONArray times = new JSONArray();
        for (int l = 1; l <= 3; l++) times.put(l >= level ? iso(at) : JSONObject.NULL);
        return new JSONObject().put("k", id + "-1").put("id", id).put("tp", "").put("at", times).put("title", String.join(" ", words)).put("sc", "w").put("cat", "world")
                .put("o", outlets).put("w", new JSONArray(java.util.Arrays.asList(words))).put("ids", new JSONArray().put(id).put(id + "b"));
    }

    static JSONObject feed(JSONObject... alerts) {
        return new JSONObject().put("rules", new JSONObject().put("max", new JSONObject().put("1", 6).put("2", 3).put("3", 20)).put("gap_min", 240).put("gap_huge_min", 90)
                .put("late_min", 150).put("every_min", 15)).put("alerts", new JSONArray(java.util.Arrays.asList(alerts))).put("top", new JSONArray());
    }

    static List<JSONObject> ring(JSONObject feed, AlertRules.Cfg c, JSONObject mem, JSONObject seen, long now) {
        return AlertRules.stories(feed, c, mem, seen, now, ROME);
    }

    public static void main(String[] a) {
        AlertRules.Cfg c = AlertRules.cfg("");
        long now = t("29T10:00");

        // ---------- once, and only once ----------
        JSONObject mem = new JSONObject(), seen = new JSONObject();
        JSONObject f = feed(alert("quake", now - 10 * MIN, 1, 9, "quake", "chile", "strong"));
        ok(ring(f, c, mem, seen, now).size() == 1, "a big story rings");
        ok(ring(f, c, mem, seen, now + 15 * MIN).isEmpty(), "and not again");
        mem = new JSONObject(mem.toString());
        ok(ring(f, c, mem, seen, now + 30 * MIN).isEmpty(), "also not after the app was restarted");

        // ---------- levels and interests ----------
        JSONObject small = feed(alert("small", now, 3, 3, "mayor", "resigns", "lyon"));
        ok(ring(small, c, new JSONObject(), seen, now).isEmpty(), "a notable story stays quiet on Important");
        ok(ring(small, AlertRules.cfg("{\"level\":3}"), new JSONObject(), seen, now).size() == 1, "but rings on Everything big");
        ok(ring(f, AlertRules.cfg("{\"on\":false}"), new JSONObject(), seen, now).isEmpty(), "switched off means off");
        ok(ring(f, AlertRules.cfg("{\"w\":false}"), new JSONObject(), seen, now).isEmpty(), "world switched off");
        JSONObject cup = alert("cup", now, 1, 9, "wins", "cup");
        cup.put("cat", "sports");
        ok(ring(feed(cup), c, new JSONObject(), seen, now).isEmpty(), "no sports unless asked");
        ok(ring(feed(cup), AlertRules.cfg("{\"fun\":true}"), new JSONObject(), seen, now).size() == 1, "sports when asked");

        // ---------- old, seen, same words, same subject ----------
        ok(ring(feed(alert("old", now - 3 * HOUR, 1, 9, "a1")), c, new JSONObject(), seen, now).isEmpty(), "nothing rings hours late");
        ok(ring(f, c, new JSONObject(), new JSONObject().put("quake", now - 2 * MIN), now).isEmpty(), "you saw it in the app already");
        ok(ring(f, c, new JSONObject(), new JSONObject().put("quake", now - 60 * MIN), now).size() == 1, "you saw it before it became big");
        mem = new JSONObject();
        ring(f, c, mem, seen, now);
        ok(ring(feed(alert("quake2", now, 1, 9, "quake", "chile", "strong", "tsunami")), c, mem, seen, now + 5 * MIN).isEmpty(), "the same news in other words");
        JSONObject one = alert("one", now, 2, 5, "talks", "begin"), two = alert("two", now + HOUR, 2, 5, "deal", "signed"), three = alert("three", now + 2 * HOUR, 1, 9, "leader", "quits");
        for (JSONObject x : new JSONObject[]{one, two, three}) x.put("tp", "summit");
        mem = new JSONObject();
        ok(ring(feed(one), c, mem, seen, now).size() == 1, "first news about a subject");
        ok(ring(feed(one, two), c, mem, seen, now + HOUR).isEmpty(), "one hour later that subject is quiet");
        ok(ring(feed(one, two, three), c, mem, seen, now + 2 * HOUR).size() == 1, "unless something huge happens");

        // ---------- night ----------
        ok(AlertRules.quiet(c, t("29T22:30"), ROME) && AlertRules.quiet(c, t("29T05:59"), ROME) && !AlertRules.quiet(c, t("29T06:00"), ROME) && !AlertRules.quiet(c, t("29T21:59"), ROME), "quiet from 23:00 to 07:00 in Rome");
        ok(!AlertRules.quiet(AlertRules.cfg("{\"q0\":\"00:00\",\"q1\":\"00:00\"}"), t("29T02:00"), ROME), "no quiet hours when both are the same");
        mem = new JSONObject();
        JSONObject night = alert("night", t("29T01:00"), 2, 5, "storm", "coast");
        ok(ring(feed(night), c, mem, seen, t("29T06:05")).isEmpty(), "news of the night does not ring in the morning");
        night.put("at", new JSONArray().put("2026-12-29T07:00:00Z").put("2026-12-29T01:00:00Z").put("2026-12-29T01:00:00Z"));
        ok(ring(feed(night), c, mem, seen, t("29T07:10")).size() == 1, "but it does when it turns huge later");
        ok(ring(feed(night), c, mem, seen, t("29T07:25")).isEmpty(), "once");

        // ---------- not too many ----------
        mem = new JSONObject();
        JSONObject many = feed(alert("m1", now, 2, 5, "a"), alert("m2", now, 2, 6, "b"), alert("m3", now, 2, 7, "c"), alert("m4", now, 2, 8, "d"), alert("m5", now, 1, 9, "e"));
        List<JSONObject> got = ring(many, c, mem, seen, now);
        ok(got.size() == 2 && got.get(0).getString("id").equals("m5") && got.get(1).getString("id").equals("m4"), "two at once, the biggest first");
        ok(ring(many, c, mem, seen, now + 15 * MIN).size() == 1, "three a day is the limit in this feed");
        ok(ring(feed(alert("m6", now + HOUR, 1, 9, "f")), c, mem, seen, now + HOUR).size() == 1, "huge news ignores the limit");
        ok(ring(feed(alert("m7", now + 24 * HOUR, 2, 5, "g")), c, mem, seen, now + 24 * HOUR).size() == 1, "a new day, a new count");

        // ---------- briefs ----------
        mem = new JSONObject();
        ok(AlertRules.briefDue(c, mem, t("29T06:50"), ROME) == null, "07:50 is too early for the 08:00 brief");
        ok("am".equals(AlertRules.briefDue(c, mem, t("29T06:58"), ROME)) && "am".equals(AlertRules.briefDue(c, mem, t("29T08:20"), ROME)), "due from 07:57 to 09:30");
        ok(AlertRules.briefDue(c, mem, t("29T08:40"), ROME) == null, "later than that it is skipped");
        AlertRules.briefSent(mem, "am", t("29T06:58"), ROME);
        ok(AlertRules.briefDue(c, mem, t("29T07:10"), ROME) == null && "am".equals(AlertRules.briefDue(c, mem, t("30T07:00"), ROME)), "one each morning");
        ok("pm".equals(AlertRules.briefDue(c, mem, t("29T18:00"), ROME)), "evening brief at 19:00");
        ok(AlertRules.briefDue(AlertRules.cfg("{\"am\":\"\",\"pm\":\"\"}"), new JSONObject(), t("29T07:00"), ROME) == null, "briefs can be off");
        JSONObject top = feed();
        for (int i = 0; i < 4; i++) top.getJSONArray("top").put(new JSONObject().put("id", "s" + i).put("title", "S" + i).put("o", i == 3 ? 2 : 6).put("sc", i == 2 ? "i" : "w").put("cat", "world"));
        ok(AlertRules.brief(top, c, new JSONObject().put("s0", now - HOUR), now).size() == 2, "the brief leaves out what you saw and what only two outlets have");

        // the brief tells its first five stories, and those do not ring on their own afterwards
        mem = new JSONObject();
        JSONObject morning = feed(alert("s1", now - 5 * MIN, 2, 6, "one"), alert("s6", now - 5 * MIN, 2, 6, "six"), alert("part", now - 5 * MIN, 2, 6, "part").put("tp", "s2"));
        for (int i = 0; i < 8; i++) morning.getJSONArray("top").put(new JSONObject().put("id", "s" + i).put("title", "S" + i).put("o", 6).put("sc", "w").put("cat", "world"));
        AlertRules.told(morning, mem, AlertRules.brief(morning, c, new JSONObject(), now), now);
        List<JSONObject> after = ring(morning, c, mem, new JSONObject(), now + 15 * MIN);
        ok(after.size() == 1 && after.get(0).getString("id").equals("s6"), "after a brief only a story that was not in its lines rings");
        morning = feed(alert("s1", now + 20 * MIN, 1, 14, "one"));
        ok(ring(morning, c, mem, new JSONObject(), now + 30 * MIN).size() == 1, "unless one of them turns huge later");
        AlertRules.told(morning, mem = new JSONObject(), new java.util.ArrayList<>(), now);
        ok(ring(morning, c, mem, new JSONObject(), now + 30 * MIN).size() == 1, "an empty brief tells nothing");

        // ---------- followed words ----------
        AlertRules.Cfg w = AlertRules.cfg("{\"follow\":[\"Tata\",\" x \",\"AT&T\"]}");
        ok(w.follow.size() == 2, "single letters are not followed");
        mem = new JSONObject();
        JSONObject latest = new JSONObject().put("items", new JSONArray().put(row("r1", "c1", "Tata Steel cuts jobs", now - HOUR)));
        ok(AlertRules.follow(latest, w, mem, seen, now, ROME).isEmpty(), "what was there when you started following is not news");
        latest.getJSONArray("items").put(row("r2", "c2", "Batatas are cheap", now)).put(row("r3", "c3", "Union wants more from TATA", now)).put(row("r4", "c1", "Tata Steel jobs: what now", now));
        List<AlertRules.Hit> hits = AlertRules.follow(latest, w, mem, seen, now + 15 * MIN, ROME);
        ok(hits.size() == 1 && hits.get(0).reports.size() == 1 && hits.get(0).reports.get(0).getString(0).equals("r3"), "one new story, whole words only");
        latest.getJSONArray("items").put(row("r5", "c5", "Tata buys airline", now + 20 * MIN)).put(row("r6", "c6", "Tata sells tea", now + 40 * MIN));
        ok(AlertRules.follow(latest, w, mem, seen, now + HOUR, ROME).isEmpty(), "not again within two hours");
        hits = AlertRules.follow(latest, w, mem, seen, now + 3 * HOUR, ROME);
        ok(hits.size() == 1 && hits.get(0).reports.size() == 2, "then the two that came in meanwhile, together");
        ok(AlertRules.word("AT&T").matcher("What AT&T said").find() && !AlertRules.word("AT&T").matcher("AT&TX").find() && AlertRules.word("New York").matcher("in new  york.").find(), "special characters and spaces");

        // ---------- when to look next ----------
        mem = new JSONObject();
        AlertRules.briefSent(mem, "am", t("29T07:00"), ROME);
        ok(AlertRules.next(c, mem, t("29T10:00"), 15, ROME) == t("29T10:15"), "every quarter of an hour in the day");
        ok(AlertRules.next(c, mem, t("29T17:50"), 15, ROME) == t("29T18:00"), "on time for the evening brief");
        AlertRules.briefSent(mem, "pm", t("29T18:00"), ROME);
        ok(AlertRules.next(c, mem, t("29T21:50"), 15, ROME) == t("30T06:00"), "sleeps until 07:00");
        ok(AlertRules.next(c, mem, t("30T02:00"), 15, ROME) == t("30T06:00"), "also when woken at night");
        ok(AlertRules.next(AlertRules.cfg("{\"on\":false,\"am\":\"\",\"pm\":\"\"}"), mem, now, 15, ROME) == 0, "never, when everything is off");
        ok(AlertRules.next(AlertRules.cfg("{\"on\":false,\"pm\":\"\"}"), mem, now, 15, ROME) == t("30T07:00"), "only the morning brief: once a day");
        ok(AlertRules.next(c, new JSONObject(), t("29T07:05"), 15, ROME) == t("29T07:10"), "a brief that could not load is tried again soon");

        // ---------- settings ----------
        AlertRules.Cfg s = AlertRules.cfg("{\"on\":true,\"level\":9,\"am\":\"06:30\",\"pm\":\"\",\"q0\":\"24:30\",\"q1\":\"08:00\"}");
        ok(s.level == 3 && s.am == 390 && s.pm == -1 && s.q0 == 30 && s.q1 == 480, "settings are read as the app writes them");
        ok(AlertRules.cfg("not json").level == 2, "broken settings: defaults");

        // ---------- memory ----------
        mem = new JSONObject();
        for (int i = 0; i < 200; i++) {
            long day = now + i * 6 * HOUR;
            ring(feed(alert("d" + i, day, 1, 9, "w" + i)), c, mem, seen, day);
            AlertRules.tidy(mem, seen, day);
        }
        ok(mem.toString().length() < 6000, "the memory stays small: " + mem.toString().length());

        System.out.println(passed + " passed, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }

    static JSONArray row(String id, String story, String title, long at) {
        return new JSONArray().put(id).put(story).put(title).put("Mint").put(iso(at)).put("https://x.test/" + id).put("i");
    }
}
