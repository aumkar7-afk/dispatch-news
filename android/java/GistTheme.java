package app.dispatch.news;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;

import org.json.JSONObject;

/** The colours of the Gist app, as the app last reported them, plus the tab the widget shows. */
final class GistTheme {
    static final String PREFS = "gist_widget";
    private static final String[] NAMES = {"paper", "ink", "muted", "rail", "accent", "accentInk", "panel", "link"};
    int paper, ink, muted, rail, accent, accentInk, panel, link;
    String text;     // the text size chosen in the app: s, m, l or xl

    static GistTheme load(Context c) {
        SharedPreferences p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        boolean night = (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        GistTheme t = new GistTheme();
        // Until the app has reported its palette: the app's own default, Tide
        t.paper = p.getInt("paper", Color.parseColor(night ? "#061819" : "#EAF3F1"));
        t.ink = p.getInt("ink", Color.parseColor(night ? "#E2F4F0" : "#0C2A2B"));
        t.muted = p.getInt("muted", Color.parseColor(night ? "#84A8A4" : "#53706E"));
        t.rail = p.getInt("rail", Color.parseColor(night ? "#1A3B3C" : "#CDDCD9"));
        t.accent = p.getInt("accent", Color.parseColor("#2DE2B8"));
        t.accentInk = p.getInt("accentInk", Color.parseColor("#05302A"));
        t.panel = p.getInt("panel", Color.parseColor(night ? "#0D2A2B" : "#FFFFFF"));
        t.link = p.getInt("link", t.ink);
        t.text = p.getString("text", "m");
        return t;
    }

    /** Keeps what the app sent. Returns true when a colour is different from before. */
    static boolean save(Context c, JSONObject o) {
        SharedPreferences p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        SharedPreferences.Editor e = p.edit();
        boolean changed = false;
        for (String n : NAMES) {
            int v;
            try {
                v = Color.parseColor(o.optString(n));
            } catch (Exception x) {
                continue;
            }
            changed |= !p.contains(n) || p.getInt(n, 0) != v;
            e.putInt(n, v);
        }
        e.putString("text", o.optString("text", "m")).apply();
        return changed;
    }

    boolean dark() {
        return Color.red(paper) * 0.3 + Color.green(paper) * 0.59 + Color.blue(paper) * 0.11 < 128;
    }

    static String css(int color) {
        return String.format(java.util.Locale.US, "#%06x", color & 0xFFFFFF);
    }

    static String tab(Context c) {
        return "india".equals(c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("tab", "world")) ? "india" : "world";
    }

    static void setTab(Context c, String tab) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("tab", "india".equals(tab) ? "india" : "world").apply();
    }
}
