package app.dispatch.news;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TimeZone;
import java.util.regex.Pattern;

/**
 * Decides what is worth a notification and when to look again. Nothing in here touches Android, so tests/AlertRulesTest.java
 * runs it on a computer.
 *
 * mem is what the phone remembers between looks:
 *   known  {alert key: when it was dealt with}      ids    {report id: when a notification covered it}
 *   sent   [{t, k, w: words of the headline}]       cool   {subject: when it last rang}
 *   day, count                                      brief  {am: day, pm: day}
 *   fol    {word: {t: last notification, day, n, cl: {story: when}}}
 * seen is {story id: when you had it on screen in the app or opened it}.
 */
final class AlertRules {
    static final long MIN = 60_000L, HOUR = 60 * MIN;
    static final int BRIEF_LINES = 5;                 // as many stories the notification of a brief names
    private static final int PER_LOOK = 2;            // never more than two stories at once
    private static final long SAME_WORDS = 16 * HOUR;
    private static final long WORD_GAP = 2 * HOUR;    // one followed word rings at most every two hours
    private static final int WORD_MAX = 6;            // and at most this often a day
    private static final long EARLY = 3 * MIN;        // a brief may come this much early, so the phone need not wake twice
    private static final long BRIEF_LATE = 90 * MIN;

    private AlertRules() { }

    // ---------- your settings ----------
    static final class Cfg {
        boolean on = true, world = true, india = true, fun = false;
        int level = 2;                                    // 1 biggest only, 2 important, 3 everything big
        int am = 480, pm = 1140, q0 = 1380, q1 = 420;     // minutes of the day, -1 = off
        final List<String> follow = new ArrayList<>();
    }

    static Cfg cfg(String json) {
        Cfg c = new Cfg();
        try {
            JSONObject o = new JSONObject(json == null || json.isEmpty() ? "{}" : json);
            c.on = o.optBoolean("on", c.on);
            c.world = o.optBoolean("w", c.world);
            c.india = o.optBoolean("i", c.india);
            c.fun = o.optBoolean("fun", c.fun);
            c.level = Math.max(1, Math.min(3, o.optInt("level", c.level)));
            if (o.has("am")) c.am = minutes(o.optString("am"));
            if (o.has("pm")) c.pm = minutes(o.optString("pm"));
            if (o.has("q0")) c.q0 = minutes(o.optString("q0"));
            if (o.has("q1")) c.q1 = minutes(o.optString("q1"));
            JSONArray f = o.optJSONArray("follow");
            for (int i = 0; f != null && i < f.length() && c.follow.size() < 20; i++) {
                String w = f.optString(i, "").trim();
                if (w.length() > 1) c.follow.add(w);
            }
        } catch (JSONException e) {
            return new Cfg();
        }
        return c;
    }

    /** "07:30" to 450, "24:30" to 30, anything else to -1 */
    static int minutes(String s) {
        if (s == null || !s.matches("\\d{1,2}:\\d{2}")) return -1;
        String[] p = s.split(":");
        return (Integer.parseInt(p[0]) * 60 + Integer.parseInt(p[1])) % 1440;
    }

    // ---------- time ----------
    static String day(long t, TimeZone tz) {
        Calendar c = Calendar.getInstance(tz, Locale.US);
        c.setTimeInMillis(t);
        return c.get(Calendar.YEAR) + "-" + (c.get(Calendar.MONTH) + 1) + "-" + c.get(Calendar.DAY_OF_MONTH);
    }

    /** The moment with this minute of the day, on the day of t plus some days */
    static long at(int minute, long t, int plusDays, TimeZone tz) {
        Calendar c = Calendar.getInstance(tz, Locale.US);
        c.setTimeInMillis(t);
        c.add(Calendar.DAY_OF_MONTH, plusDays);
        c.set(Calendar.HOUR_OF_DAY, minute / 60);
        c.set(Calendar.MINUTE, minute % 60);
        c.set(Calendar.SECOND, 0);
        c.set(Calendar.MILLISECOND, 0);
        return c.getTimeInMillis();
    }

    static boolean quiet(Cfg cfg, long t, TimeZone tz) {
        if (cfg.q0 < 0 || cfg.q1 < 0 || cfg.q0 == cfg.q1) return false;
        Calendar c = Calendar.getInstance(tz, Locale.US);
        c.setTimeInMillis(t);
        int m = c.get(Calendar.HOUR_OF_DAY) * 60 + c.get(Calendar.MINUTE);
        return cfg.q0 < cfg.q1 ? m >= cfg.q0 && m < cfg.q1 : m >= cfg.q0 || m < cfg.q1;
    }

    /** When to look next. 0 = never, because nothing is switched on. */
    static long next(Cfg cfg, JSONObject mem, long now, int everyMin, TimeZone tz) {
        long best = Long.MAX_VALUE;
        if (cfg.on || !cfg.follow.isEmpty()) {
            best = now + Math.max(5, everyMin) * MIN;
            if (quiet(cfg, best, tz)) {
                long end = at(cfg.q1, best, 0, tz);
                best = end >= best ? end : at(cfg.q1, best, 1, tz);
            }
        }
        for (String s : new String[]{"am", "pm"}) {
            int m = "am".equals(s) ? cfg.am : cfg.pm;
            if (m < 0) continue;
            long t = at(m, now, 0, tz);
            if (briefDone(mem, s, t, tz) || now > t + BRIEF_LATE) t = at(m, now, 1, tz);
            else if (now >= t - EARLY) t = now + 5 * MIN;      // it was due but could not be loaded: try again soon
            best = Math.min(best, t);
        }
        return best == Long.MAX_VALUE ? 0 : best;
    }

    // ---------- big stories ----------
    /** Does this subject interest you at all? */
    static boolean wanted(JSONObject a, Cfg cfg) {
        String sc = a.optString("sc"), cat = a.optString("cat");
        if (!cfg.fun && ("sports".equals(cat) || "entertainment".equals(cat))) return false;
        return "i".equals(sc) ? cfg.india : "w".equals(sc) ? cfg.world : cfg.world || cfg.india;
    }

    /** Stories to ring for now, biggest first. Everything that was considered is written into mem, so nothing rings twice. */
    static List<JSONObject> stories(JSONObject feed, Cfg cfg, JSONObject mem, JSONObject seen, long now, TimeZone tz) throws JSONException {
        List<JSONObject> out = new ArrayList<>();
        if (!cfg.on) return out;
        JSONObject rules = obj(feed, "rules"), known = obj(mem, "known"), ids = obj(mem, "ids"), cool = obj(mem, "cool");
        JSONArray sent = mem.optJSONArray("sent");
        if (sent == null) mem.put("sent", sent = new JSONArray());
        long gap = rules.optInt("gap_min", 240) * MIN, gapHuge = rules.optInt("gap_huge_min", 90) * MIN, late = rules.optInt("late_min", 150) * MIN;
        int cap = obj(rules, "max").optInt(String.valueOf(cfg.level), 10);
        String today = day(now, tz);
        if (!today.equals(mem.optString("day"))) mem.put("day", today).put("count", 0);

        List<JSONObject> list = new ArrayList<>();
        JSONArray all = feed.optJSONArray("alerts");
        for (int i = 0; all != null && i < all.length(); i++) if (all.optJSONObject(i) != null) list.add(all.getJSONObject(i));
        Collections.sort(list, (x, y) -> {
            int hx = time(x, 1) > 0 ? 0 : 1, hy = time(y, 1) > 0 ? 0 : 1;
            return hx != hy ? hx - hy : y.optInt("o") - x.optInt("o");
        });

        for (JSONObject a : list) {
            String k = a.optString("k"), id = a.optString("id"), topic = a.optString("tp"), subject = topic.isEmpty() ? id : topic;
            long at = time(a, cfg.level), huge = time(a, 1);
            if (k.isEmpty() || at == 0 || !wanted(a, cfg)) continue;
            if (known.has(k)) {
                // Passed over earlier (it was night, or too late). It counts again if it turned huge after that.
                if (huge <= known.optLong(k) || rang(sent, k)) continue;
                at = huge;
            }
            JSONArray words = a.optJSONArray("w"), reports = a.optJSONArray("ids");
            boolean skip = now - at > late
                    || seen.optLong(id) >= at || (!topic.isEmpty() && seen.optLong(topic) >= at)
                    || sameWords(sent, words, now)
                    || covered(ids, reports)
                    || now - cool.optLong(subject) < (huge > 0 ? gapHuge : gap)
                    || (mem.optInt("count") >= cap && huge == 0);
            if (skip) {
                known.put(k, now);
                continue;
            }
            if (out.size() >= PER_LOOK) break;     // the rest gets its turn at the next look
            known.put(k, now);
            cool.put(subject, now);
            for (int i = 0; reports != null && i < reports.length(); i++) ids.put(reports.optString(i), now);
            sent.put(new JSONObject().put("t", now).put("k", k).put("w", words == null ? new JSONArray() : words));
            mem.put("count", mem.optInt("count") + 1);
            out.add(a);
        }
        return out;
    }

    /** When the story reached this level, in ms. 0 = it did not. */
    static long time(JSONObject alert, int level) {
        JSONArray at = alert.optJSONArray("at");
        return at == null || at.isNull(level - 1) ? 0 : iso(at.optString(level - 1));
    }

    static long iso(String s) {
        if (s == null || !s.matches("\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\dZ")) return 0;
        Calendar c = Calendar.getInstance(TimeZone.getTimeZone("UTC"), Locale.US);
        c.clear();
        c.set(num(s, 0, 4), num(s, 5, 7) - 1, num(s, 8, 10), num(s, 11, 13), num(s, 14, 16), num(s, 17, 19));
        return c.getTimeInMillis();
    }

    private static int num(String s, int a, int b) {
        return Integer.parseInt(s.substring(a, b));
    }

    private static boolean rang(JSONArray sent, String k) {
        for (int i = 0; i < sent.length(); i++) if (k.equals(sent.optJSONObject(i).optString("k"))) return true;
        return false;
    }

    /** Another outlet's wording of something that rang already */
    private static boolean sameWords(JSONArray sent, JSONArray words, long now) {
        if (words == null || words.length() == 0) return false;
        Set<String> w = new HashSet<>();
        for (int i = 0; i < words.length(); i++) w.add(words.optString(i));
        for (int i = 0; i < sent.length(); i++) {
            JSONObject s = sent.optJSONObject(i);
            JSONArray o = s.optJSONArray("w");
            if (o == null || o.length() == 0 || now - s.optLong("t") > SAME_WORDS) continue;
            int both = 0;
            for (int j = 0; j < o.length(); j++) if (w.contains(o.optString(j))) both++;
            if (both >= 0.6 * Math.min(w.size(), o.length())) return true;
        }
        return false;
    }

    private static boolean covered(JSONObject ids, JSONArray reports) {
        if (reports == null) return false;
        int n = 0;
        for (int i = 0; i < reports.length(); i++) if (ids.has(reports.optString(i))) n++;
        return n >= Math.max(1, Math.min(4, reports.length() / 2));
    }

    // ---------- morning and evening brief ----------
    /** "am" or "pm" when that brief is due now, otherwise null */
    static String briefDue(Cfg cfg, JSONObject mem, long now, TimeZone tz) {
        for (String s : new String[]{"am", "pm"}) {
            int m = "am".equals(s) ? cfg.am : cfg.pm;
            if (m < 0) continue;
            long t = at(m, now, 0, tz);
            if (now >= t - EARLY && now <= t + BRIEF_LATE && !briefDone(mem, s, t, tz)) return s;
        }
        return null;
    }

    private static boolean briefDone(JSONObject mem, String slot, long t, TimeZone tz) {
        JSONObject b = mem.optJSONObject("brief");
        return b != null && b.optString(slot).equals(day(t, tz));
    }

    static void briefSent(JSONObject mem, String slot, long now, TimeZone tz) throws JSONException {
        obj(mem, "brief").put(slot, day(now, tz));
    }

    /** The big stories you have not looked at yet, biggest first */
    static List<JSONObject> brief(JSONObject feed, Cfg cfg, JSONObject seen, long now) {
        List<JSONObject> out = new ArrayList<>();
        JSONArray top = feed.optJSONArray("top");
        for (int i = 0; top != null && i < top.length(); i++) {
            JSONObject s = top.optJSONObject(i);
            if (s == null || s.optInt("o") < 3 || !wanted(s, cfg)) continue;
            if (now - seen.optLong(s.optString("id")) < 16 * HOUR) continue;
            out.add(s);
        }
        return out;
    }

    /** The brief has told its first stories, so they do not ring on their own as well. Unless they turn huge later. */
    static void told(JSONObject feed, JSONObject mem, List<JSONObject> brief, long now) throws JSONException {
        Set<String> said = new HashSet<>();
        for (JSONObject s : brief.subList(0, Math.min(BRIEF_LINES, brief.size()))) said.add(s.optString("id"));
        JSONObject known = obj(mem, "known");
        JSONArray all = feed.optJSONArray("alerts");
        for (int i = 0; all != null && i < all.length(); i++) {
            JSONObject a = all.optJSONObject(i);
            if (a != null && !a.optString("k").isEmpty() && (said.contains(a.optString("id")) || said.contains(a.optString("tp")))) known.put(a.optString("k"), now);
        }
    }

    // ---------- followed words ----------
    static final class Hit {
        final String word;
        final List<JSONArray> reports = new ArrayList<>();    // [id, story, title, source, published, link, scope], newest first
        Hit(String word) { this.word = word; }
    }

    /** New stories whose headline has a word you follow. One entry for each word, at most every two hours. */
    static List<Hit> follow(JSONObject latest, Cfg cfg, JSONObject mem, JSONObject seen, long now, TimeZone tz) throws JSONException {
        List<Hit> out = new ArrayList<>();
        JSONObject fol = obj(mem, "fol"), rang = obj(mem, "ids");
        JSONArray items = latest.optJSONArray("items");
        Set<String> keep = new HashSet<>();
        for (String word : cfg.follow) {
            String key = word.toLowerCase(Locale.ROOT);
            keep.add(key);
            boolean first = !fol.has(key);
            JSONObject f = obj(fol, key), done = obj(f, "cl");
            String today = day(now, tz);
            if (!today.equals(f.optString("day"))) f.put("day", today).put("n", 0);
            Pattern p = word(word);
            Hit hit = new Hit(word);
            Set<String> stories = new HashSet<>();
            for (int i = 0; items != null && i < items.length(); i++) {
                JSONArray r = items.optJSONArray(i);
                if (r == null || !p.matcher(r.optString(2)).find()) continue;
                String id = r.optString(0), story = r.optString(1);
                if (done.has(story) || done.has(id)) continue;
                boolean old = now - iso(r.optString(4)) > 3 * HOUR || rang.has(id) || rang.has(story) || seen.has(story);
                if (first || old) done.put(story, now);       // what was there when you started following is not news
                else if (stories.add(story)) hit.reports.add(r);
            }
            if (hit.reports.isEmpty() || now - f.optLong("t") < WORD_GAP || f.optInt("n") >= WORD_MAX) continue;
            for (JSONArray r : hit.reports) done.put(r.optString(1), now);
            f.put("t", now).put("n", f.optInt("n") + 1);
            out.add(hit);
        }
        for (String k : keys(fol)) if (!keep.contains(k)) fol.remove(k);
        return out;
    }

    /** The word as a whole word, any case. The same rule as in the web app. */
    static Pattern word(String word) {
        StringBuilder b = new StringBuilder("(?<![\\p{L}\\p{N}])");
        String[] parts = word.trim().split("\\s+");
        for (int i = 0; i < parts.length; i++) b.append(i > 0 ? "\\s+" : "").append(Pattern.quote(parts[i]));
        return Pattern.compile(b.append("(?![\\p{L}\\p{N}])").toString(), Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    }

    // ---------- housekeeping ----------
    /** Forgets what is too old to matter, so the notes stay small */
    static void tidy(JSONObject mem, JSONObject seen, long now) throws JSONException {
        forget(obj(mem, "known"), now - 72 * HOUR);
        forget(obj(mem, "ids"), now - 48 * HOUR);
        forget(obj(mem, "cool"), now - 24 * HOUR);
        forget(seen, now - 72 * HOUR);
        JSONObject fol = obj(mem, "fol");
        for (String k : keys(fol)) forget(obj(obj(fol, k), "cl"), now - 48 * HOUR);
        JSONArray sent = mem.optJSONArray("sent"), left = new JSONArray();
        for (int i = 0; sent != null && i < sent.length(); i++) if (now - sent.getJSONObject(i).optLong("t") < 72 * HOUR) left.put(sent.get(i));
        mem.put("sent", left);
    }

    private static void forget(JSONObject times, long before) {
        for (String k : keys(times)) if (times.optLong(k) < before) times.remove(k);
    }

    static List<String> keys(JSONObject o) {
        List<String> out = new ArrayList<>();
        for (Iterator<String> i = o.keys(); i.hasNext(); ) out.add(i.next());
        return out;
    }

    /** The object under this name, made on the spot when it is missing */
    static JSONObject obj(JSONObject o, String name) {
        JSONObject x = o.optJSONObject(name);
        if (x == null) {
            x = new JSONObject();
            try {
                o.put(name, x);
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }
        return x;
    }
}
