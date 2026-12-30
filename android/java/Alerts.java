package app.dispatch.news;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Looks for news every quarter of an hour while you are awake, and rings for what AlertRules picks.
 * An alarm starts each look. A job every hour is the safety net if Android ever drops the alarm.
 */
final class Alerts {
    static final String LOOK = "app.dispatch.news.LOOK", SAVE = "app.dispatch.news.SAVE";
    static final int JOB_WATCH = 9101, JOB_RETRY = 9102;
    private static final long MIN = AlertRules.MIN;
    /** One thread for everything that touches the notes below, so two things never change them at once */
    private static final ExecutorService WORK = Executors.newSingleThreadExecutor();

    private Alerts() { }

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("gist_alerts", Context.MODE_PRIVATE);
    }

    static void work(Context ctx, String what, Job job, Runnable done) {
        Context c = ctx.getApplicationContext();
        WORK.execute(() -> {
            try {
                job.run(c);
            } catch (Throwable t) {
                log(c, what + " failed: " + t);
            } finally {
                if (done != null) done.run();
            }
        });
    }

    interface Job {
        void run(Context c) throws Exception;
    }

    // ---------- looking for news ----------
    /** why: a word for the log. done runs at the end, whatever happens. */
    static void look(Context ctx, String why, Runnable done) {
        work(ctx, why, c -> look(c, why, null, false), done);
    }

    /** given: a feed to use instead of the real one, for tests. force: also at night, and when it looked a moment ago. */
    static void look(Context c, String why, JSONObject given, boolean force) throws JSONException {
        SharedPreferences p = prefs(c);
        long now = System.currentTimeMillis();
        TimeZone tz = TimeZone.getDefault();
        AlertRules.Cfg cfg = AlertRules.cfg(p.getString("cfg", ""));
        watch(c);
        noteDelay(c, p, why, now);
        if (!Notes.allowed(c)) {
            log(c, why + ": Android blocks alerts from Gist");
            arm(c, now, 0);
            return;
        }
        JSONObject mem = json(p.getString("mem", "")), seen = json(p.getString("seen", ""));
        try {
            String slot = AlertRules.briefDue(cfg, mem, now, tz);
            boolean awake = force || (!AlertRules.quiet(cfg, now, tz) && (cfg.on || !cfg.follow.isEmpty()));
            long since = now - p.getLong("ok", 0);
            if (slot != null || (awake && (force || since < 0 || since > 4 * MIN))) {
                JSONObject feed = given != null ? given : new JSONObject(Net.data("alerts"));
                List<JSONObject> brief = slot != null ? AlertRules.brief(feed, cfg, seen, now) : new ArrayList<>();
                if (slot != null) AlertRules.briefSent(mem, slot, now, tz);
                AlertRules.told(feed, mem, brief, now);
                // a brief comes alone, everything else has its turn at the next look
                boolean ring = awake && brief.isEmpty();
                List<JSONObject> big = ring ? AlertRules.stories(feed, cfg, mem, seen, now, tz) : new ArrayList<>();
                List<AlertRules.Hit> words = ring && !cfg.follow.isEmpty() ? words(c, given, cfg, mem, seen, now, tz) : new ArrayList<>();
                AlertRules.tidy(mem, seen, now);
                // saved before anything rings: better to miss one alert after a crash than to get it twice
                p.edit().putString("mem", mem.toString()).putString("seen", seen.toString()).putLong("ok", now).putInt("fails", 0)
                        .putInt("every", AlertRules.obj(feed, "rules").optInt("every_min", 15)).commit();
                for (JSONObject a : big) Notes.story(c, a, AlertRules.time(a, 1) > 0, "");
                for (AlertRules.Hit h : words) Notes.word(c, h);
                if (!brief.isEmpty()) Notes.brief(c, slot, brief);
                int rang = big.size() + words.size() + (brief.isEmpty() ? 0 : 1);
                log(c, why + ": " + rang + " alerts" + (slot != null ? ", " + slot + " brief with " + brief.size() : ""));
                if (rang > 0 || Math.abs(now - p.getLong("widget", 0)) > 24 * MIN) widget(c, p, now);
            } else {
                log(c, why + ": " + (awake ? "looked " + since / MIN + " min ago" : "quiet"));
            }
        } catch (IOException | JSONException e) {
            log(c, why + ": no answer, " + e);
            retry(c, p);
            mem = json(p.getString("mem", ""));
        } finally {
            arm(c, now, AlertRules.next(cfg, mem, now, p.getInt("every", 15), tz));
        }
    }

    /** New headlines for the widget while the phone is awake anyway. If they do not arrive, the next look tries again. */
    private static void widget(Context c, SharedPreferences p, long now) throws JSONException {
        try {
            GistWidgetProvider.load(c);
            p.edit().putLong("widget", now).apply();
            GistWidgetProvider.draw(c, false, false);
        } catch (IOException e) {
            log(c, "widget: no answer, " + e);
        }
    }

    private static List<AlertRules.Hit> words(Context c, JSONObject given, AlertRules.Cfg cfg, JSONObject mem, JSONObject seen, long now, TimeZone tz)
            throws JSONException {
        try {
            JSONObject latest = given != null ? AlertRules.obj(given, "latest") : new JSONObject(Net.data("latest"));
            return AlertRules.follow(latest, cfg, mem, seen, now, tz);
        } catch (IOException e) {
            log(c, "followed words: no answer, " + e);      // the big stories still go out
            return new ArrayList<>();
        }
    }

    /** Writes down when Android let Gist look much later than planned while the phone was on. The app then offers a remedy. */
    private static void noteDelay(Context c, SharedPreferences p, String why, long now) throws JSONException {
        long due = p.getLong("next", 0), over = now - due;
        if (due == 0 || over < 25 * MIN || SystemClock.elapsedRealtime() < over + 5 * MIN) return;
        JSONArray late = delays(p, now);
        late.put(now);
        p.edit().putString("late", late.toString()).apply();
        log(c, why + ": Android held this look back for " + over / MIN + " min");
    }

    /** The delayed looks of the last three days */
    static JSONArray delays(SharedPreferences p, long now) throws JSONException {
        JSONArray all = new JSONArray(p.getString("late", "[]")), out = new JSONArray();
        for (int i = 0; i < all.length(); i++) if (now - all.getLong(i) < 72 * AlertRules.HOUR) out.put(all.getLong(i));
        return out;
    }

    /** Sets the next alarm. at = 0 switches it off. */
    private static void arm(Context c, long now, long at) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = PendingIntent.getBroadcast(c, 1, new Intent(c, AlertReceiver.class).setAction(LOOK),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        prefs(c).edit().putLong("next", at).apply();
        if (at <= 0) {
            am.cancel(pi);
            return;
        }
        if (Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()) {
            // Only an exact alarm comes with ten seconds of network while the phone sleeps deeply (seen on Android 17).
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, Math.max(at, now + MIN), pi);
            return;
        }
        // Android may ring other alarms later than asked, by up to three quarters of the wait and at most an hour.
        // So ask early enough that the latest moment is the one we want.
        long wait = at - now;
        long ask = wait > 140 * MIN ? at - 60 * MIN : now + (long) (wait / 1.75);
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, Math.max(ask, now + MIN), pi);
    }

    private static void watch(Context c) {
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (js.getPendingJob(JOB_WATCH) != null) return;
        js.schedule(new JobInfo.Builder(JOB_WATCH, new ComponentName(c, AlertJob.class)).setPeriodic(60 * MIN)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
    }

    /** No connection: look again as soon as there is one */
    private static void retry(Context c, SharedPreferences p) {
        int fails = p.getInt("fails", 0) + 1;
        p.edit().putInt("fails", fails).apply();
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        js.schedule(new JobInfo.Builder(JOB_RETRY, new ComponentName(c, AlertJob.class)).setMinimumLatency(Math.min(fails, 10) * 2 * MIN)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
    }

    /** Shows the biggest story right now as an alert, so you can see and hear what one is like */
    static void test(Context c) throws IOException, JSONException {
        Notes.story(c, new JSONObject(Net.data("alerts")).getJSONArray("top").getJSONObject(0), false, "Test alert");
    }

    // ---------- what the app tells us ----------
    /** New settings from the app. Nothing happens when they are the same as before. */
    static void settings(Context ctx, String cfg) {
        work(ctx, "settings", c -> {
            boolean same = cfg.equals(prefs(c).getString("cfg", ""));
            if (!same) prefs(c).edit().putString("cfg", cfg).commit();
            if (!same || prefs(c).getLong("next", 0) < System.currentTimeMillis()) look(c, same ? "opened" : "settings", null, false);
        }, null);
    }

    /** These stories were on your screen, so they need no alert. Their notifications go away too. */
    static void seen(Context ctx, List<String> ids) {
        if (ids.isEmpty()) return;
        work(ctx, "seen", c -> {
            JSONObject seen = json(prefs(c).getString("seen", ""));
            for (String id : ids) if (!id.isEmpty()) seen.put(id, System.currentTimeMillis());
            prefs(c).edit().putString("seen", seen.toString()).commit();
            for (String id : ids) Notes.clear(c, id);
        }, null);
    }

    /** Keeps a story for the Saved tab. The app picks it up the next time it is open. */
    static void save(Context ctx, String story, Runnable done) {
        work(ctx, "save", c -> {
            JSONArray list = new JSONArray(prefs(c).getString("saves", "[]"));
            list.put(new JSONObject(story));
            prefs(c).edit().putString("saves", list.toString()).commit();
        }, done);
    }

    static String takeSaves(Context c) {
        String s = prefs(c).getString("saves", "[]");
        prefs(c).edit().remove("saves").commit();
        return s;
    }

    // ---------- small things ----------
    static JSONObject json(String s) {
        try {
            return s == null || s.isEmpty() ? new JSONObject() : new JSONObject(s);
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    static synchronized void log(Context c, String msg) {
        String s = prefs(c).getString("log", "") + new SimpleDateFormat("dd MMM HH:mm:ss", Locale.US).format(new Date()) + " " + msg + "\n";
        prefs(c).edit().putString("log", s.length() > 6000 ? s.substring(s.indexOf('\n', s.length() - 5000) + 1) : s).apply();
        android.util.Log.i("Gist", msg);
    }
}
