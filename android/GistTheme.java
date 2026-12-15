package app.dispatch.news;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;

/** The colours of the Gist app, as the app last reported them, plus the tab the widget shows. */
final class GistTheme {
    static final String PREFS = "gist_widget";
    int paper, ink, muted, rail, accent, accentInk;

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
        return t;
    }

    static boolean save(Context c, String paper, String ink, String muted, String rail, String accent, String accentInk) {
        try {
            c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                    .putInt("paper", Color.parseColor(paper)).putInt("ink", Color.parseColor(ink))
                    .putInt("muted", Color.parseColor(muted)).putInt("rail", Color.parseColor(rail))
                    .putInt("accent", Color.parseColor(accent)).putInt("accentInk", Color.parseColor(accentInk)).apply();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    static String tab(Context c) {
        return "india".equals(c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("tab", "world")) ? "india" : "world";
    }

    static void setTab(Context c, String tab) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("tab", "india".equals(tab) ? "india" : "world").apply();
    }
}
