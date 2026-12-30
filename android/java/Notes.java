package app.dispatch.news;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.graphics.drawable.Icon;
import android.net.Uri;
import android.os.Build;
import android.service.notification.StatusBarNotification;
import android.text.SpannableString;
import android.text.format.DateFormat;
import android.text.style.StyleSpan;
import android.util.TypedValue;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/** The notifications themselves: how they look and what a tap does. */
final class Notes {
    private static final String BREAKING = "breaking", BIG = "big", WORD = "follow", BRIEF = "brief";
    private static final long HOUR = AlertRules.HOUR;
    private static final ExecutorService PICTURES = Executors.newCachedThreadPool();

    private Notes() { }

    private static NotificationManager manager(Context c) {
        return (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
    }

    static boolean allowed(Context c) {
        return manager(c).areNotificationsEnabled();
    }

    /** One channel for each kind, so each can be silenced in Android's settings. All of them pop up on the screen. */
    static void channels(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        String[][] all = {
                {BREAKING, "Breaking news", "The few stories nearly every outlet reports at once"},
                {BIG, "Big stories", "Stories several outlets pick up within hours"},
                {WORD, "Followed words", "New reports that name something you follow"},
                {BRIEF, "Morning and evening brief", "The big stories you have not seen yet"}};
        for (String[] x : all) {
            NotificationChannel ch = new NotificationChannel(x[0], x[1], NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription(x[2]);
            ch.enableVibration(true);
            manager(c).createNotificationChannel(ch);
        }
    }

    private static Notification.Builder start(Context c, String channel) {
        channels(c);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, channel)
                : new Notification.Builder(c).setPriority(Notification.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL);
        if (Build.VERSION.SDK_INT >= 26) b.setTimeoutAfter(20 * HOUR);
        return b.setSmallIcon(R.drawable.ic_note).setColor(GistTheme.load(c).accent).setAutoCancel(true).setShowWhen(true);
    }

    // ---------- one story ----------
    static void story(Context c, JSONObject a, boolean huge, String mark) throws JSONException {
        String title = a.optString("title"), link = a.optString("link"), src = a.optString("src"), id = a.optString("id"), topic = a.optString("tp");
        String subject = topic.isEmpty() ? id : topic;
        int n = subject.hashCode();
        int more = a.optInt("o") - 1;
        String by = !mark.isEmpty() ? mark : more > 0 ? src + " and " + more + " more" : src;
        long when = Math.max(AlertRules.time(a, huge ? 1 : 3), System.currentTimeMillis() - 3 * HOUR);
        String sum = a.optString("sum");

        JSONObject keep = new JSONObject().put("id", id).put("title", title).put("summary", sum).put("link", link).put("source", src)
                .put("published", first(a.optJSONArray("at"))).put("img", a.optString("img")).put("scope", "i".equals(a.optString("sc")) ? "national" : "international");
        Intent save = new Intent(c, AlertReceiver.class).setAction(Alerts.SAVE).setData(Uri.parse("gist:save/" + n))
                .putExtra("story", keep.toString()).putExtra("tag", "story").putExtra("id", n);

        Notification.Builder b = start(c, huge ? BREAKING : BIG)
                .setContentTitle(title)
                .setContentText(sum.isEmpty() ? by : sum)
                .setSubText(!mark.isEmpty() ? mark : huge ? "Breaking" : "i".equals(a.optString("sc")) ? "India" : "World")
                .setWhen(when)
                .setContentIntent(article(c, link, title, src, id + "," + topic, n))
                .addAction(action("All coverage", app(c, "story", topic + "," + id, "gist:story/" + n)))
                .addAction(action("Save", PendingIntent.getBroadcast(c, 0, save, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)));
        b.setVisibility(Notification.VISIBILITY_PUBLIC);       // news is no secret, so the lock screen may show it
        dress(c, b, title, sum, by, outlets(a.optJSONArray("os"), a.optInt("o")), when, picture(a.optString("img")));
        manager(c).notify("story", n, b.build());
    }

    /**
     * The text of the alert in three sizes: the pop-up has the whole headline and who reports it, the closed line in the list
     * the time and the headline, and the opened one also the summary and more outlets.
     */
    private static void dress(Context c, Notification.Builder b, String title, String text, String meta, String longMeta, long when, Bitmap pic) {
        if (Build.VERSION.SDK_INT < 24) return;
        String time = DateFormat.getTimeFormat(c).format(new Date(when));
        b.setStyle(new Notification.DecoratedCustomViewStyle())
                .setCustomHeadsUpContentView(view(c, "", title, 3, meta.isEmpty() ? text : "", 3, meta, pic))
                .setCustomContentView(view(c, time + "  ", title, 2, "", 0, "", null))
                .setCustomBigContentView(view(c, "", title, 5, text, 8, longMeta.isEmpty() ? time : longMeta + " \u00b7 " + time, pic));
    }

    private static RemoteViews view(Context c, String before, String title, int titleLines, String text, int textLines, String meta, Bitmap pic) {
        RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.note);
        SpannableString bold = new SpannableString(before + title);
        bold.setSpan(new StyleSpan(Typeface.BOLD), before.length(), bold.length(), 0);
        v.setTextViewText(R.id.note_title, bold);
        v.setInt(R.id.note_title, "setMaxLines", titleLines);
        v.setViewVisibility(R.id.note_text, text.isEmpty() ? View.GONE : View.VISIBLE);
        v.setTextViewText(R.id.note_text, text);
        v.setInt(R.id.note_text, "setMaxLines", Math.max(1, textLines));
        v.setViewVisibility(R.id.note_meta, meta.isEmpty() ? View.GONE : View.VISIBLE);
        v.setTextViewText(R.id.note_meta, meta);
        v.setInt(R.id.note_meta, "setMaxLines", titleLines > 3 ? 2 : 1);
        v.setViewVisibility(R.id.note_pic, pic == null ? View.GONE : View.VISIBLE);
        if (pic != null) {
            v.setImageViewBitmap(R.id.note_pic, pic);
            if (Build.VERSION.SDK_INT >= 31) {
                v.setViewOutlinePreferredRadius(R.id.note_pic, 10, TypedValue.COMPLEX_UNIT_DIP);
                v.setBoolean(R.id.note_pic, "setClipToOutline", true);
            }
        }
        return v;
    }

    private static String first(JSONArray at) {
        for (int i = 0; at != null && i < at.length(); i++) if (!at.isNull(i)) return at.optString(i);
        return "";
    }

    /** "BBC News, NPR and 7 more" */
    static String outlets(JSONArray names, int total) {
        List<String> n = new ArrayList<>();
        for (int i = 0; names != null && i < names.length() && n.size() < 3; i++) n.add(names.optString(i));
        if (n.isEmpty()) return total + " outlets";
        int more = total - n.size();
        if (more > 0) return join(n, ", ") + " and " + more + " more";
        return n.size() == 1 ? n.get(0) : join(n.subList(0, n.size() - 1), ", ") + " and " + n.get(n.size() - 1);
    }

    private static String join(List<String> parts, String with) {
        StringBuilder b = new StringBuilder();
        for (String p : parts) b.append(b.length() > 0 ? with : "").append(p);
        return b.toString();
    }

    // ---------- a followed word ----------
    static void word(Context c, AlertRules.Hit h) {
        int n = h.word.toLowerCase(Locale.ROOT).hashCode();
        JSONArray top = h.reports.get(0);
        boolean one = h.reports.size() == 1;
        List<String> lines = new ArrayList<>();
        for (JSONArray r : h.reports.subList(0, Math.min(5, h.reports.size()))) lines.add(r.optString(2) + " (" + r.optString(3) + ")");
        PendingIntent open = one ? article(c, top.optString(5), top.optString(2), top.optString(3), top.optString(1), n)
                : app(c, "follow", h.word, "gist:follow/" + n);
        Notification.Builder b = start(c, WORD)
                .setSubText(h.word)
                .setContentTitle(one ? top.optString(2) : h.reports.size() + " new stories about " + h.word)
                .setContentText(one ? top.optString(3) : top.optString(2))
                .setContentIntent(open);
        dress(c, b, one ? top.optString(2) : h.reports.size() + " new stories about " + h.word, one ? "" : join(lines, "\n"), one ? top.optString(3) : "", one ? top.optString(3) : "",
                System.currentTimeMillis(), null);
        manager(c).notify("word", n, b.build());
    }

    // ---------- the brief ----------
    static void brief(Context c, String slot, List<JSONObject> stories) {
        List<String> lines = new ArrayList<>();
        for (JSONObject s : stories.subList(0, Math.min(AlertRules.BRIEF_LINES, stories.size()))) lines.add("\u2022 " + s.optString("title"));
        if (stories.size() > AlertRules.BRIEF_LINES) lines.add("and " + (stories.size() - AlertRules.BRIEF_LINES) + " more in Gist");
        Notification.Builder b = start(c, BRIEF)
                .setContentTitle("am".equals(slot) ? "Your morning brief" : "Your evening brief")
                .setContentText(stories.get(0).optString("title"))
                .setContentIntent(app(c, "brief", "", "gist:brief"))
                .addAction(action("Listen", Build.VERSION.SDK_INT >= 26 ? PendingIntent.getForegroundService(c, 0, Voice.play(c, ""), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)
                        : PendingIntent.getService(c, 0, Voice.play(c, ""), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)));
        b.setVisibility(Notification.VISIBILITY_PUBLIC);
        dress(c, b, "am".equals(slot) ? "Your morning brief" : "Your evening brief", join(lines, "\n"), "", "", System.currentTimeMillis(), null);
        manager(c).notify("brief", 1, b.build());
    }

    // ---------- what a tap does ----------
    /** Opens the article in Gist's own reader */
    private static PendingIntent article(Context c, String url, String title, String src, String ids, int n) {
        Intent i = new Intent(c, ArticleActivity.class).setAction("read").setData(Uri.parse("gist:read/" + n)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra("url", url).putExtra("title", title).putExtra("source", src).putExtra("seen", ids);
        return PendingIntent.getActivity(c, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Opens the app: view is brief, story (with the ids to look for) or follow (with the word) */
    private static PendingIntent app(Context c, String view, String what, String key) {
        Intent i = new Intent(c, MainActivity.class).setAction("open").setData(Uri.parse(key)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra(GistNativePlugin.VIEW, view).putExtra(GistNativePlugin.WHAT, what);
        return PendingIntent.getActivity(c, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static Notification.Action action(String label, PendingIntent pi) {
        return new Notification.Action.Builder((Icon) null, label, pi).build();
    }

    /** Takes a story's notification away once you have seen it */
    static void clear(Context c, String subject) {
        for (StatusBarNotification s : manager(c).getActiveNotifications())
            if ("story".equals(s.getTag()) && s.getId() == subject.hashCode()) manager(c).cancel("story", s.getId());
    }

    // ---------- pictures ----------
    /** A square version of the picture, or null when it does not arrive in time. An alert never waits long for it. */
    private static Bitmap picture(String url) {
        if (!url.startsWith("https://")) return null;
        Future<Bitmap> f = PICTURES.submit(() -> {
            byte[] raw = Net.bytes(url, 4_000_000, 3000);
            BitmapFactory.Options o = new BitmapFactory.Options();
            o.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(raw, 0, raw.length, o);
            int side = Math.min(o.outWidth, o.outHeight);
            if (side < 40) return null;
            o.inJustDecodeBounds = false;
            o.inSampleSize = Math.max(1, Integer.highestOneBit(side / 256));
            Bitmap b = BitmapFactory.decodeByteArray(raw, 0, raw.length, o);
            side = Math.min(b.getWidth(), b.getHeight());
            Bitmap square = Bitmap.createBitmap(b, (b.getWidth() - side) / 2, (b.getHeight() - side) / 2, side, side);
            return Bitmap.createScaledBitmap(square, 256, 256, true);
        });
        try {
            return f.get(3500, TimeUnit.MILLISECONDS);
        } catch (Exception e) {
            f.cancel(true);
            return null;
        }
    }
}
