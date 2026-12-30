package app.dispatch.news;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.appwidget.AppWidgetProviderInfo;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/**
 * The home screen widget. The headlines are kept in a file, so a new tab or a new palette shows at once, also without a connection.
 * The update job already put them in order, the most important first.
 */
public class GistWidgetProvider extends AppWidgetProvider {
    static final String ACTION_REFRESH = "app.dispatch.news.WIDGET_REFRESH";
    static final String ACTION_RECOLOR = "app.dispatch.news.WIDGET_RECOLOR";
    static final String ACTION_TAB = "app.dispatch.news.WIDGET_TAB";
    private static final long OLD = 10 * AlertRules.MIN;

    @Override
    public void onReceive(Context ctx, Intent intent) {
        String a = String.valueOf(intent.getAction());
        if (ACTION_TAB.equals(a)) GistTheme.setTab(ctx, intent.getStringExtra("tab"));
        if (ACTION_TAB.equals(a) || ACTION_RECOLOR.equals(a)) {
            draw(ctx, false, ACTION_TAB.equals(a));
        } else if (ACTION_REFRESH.equals(a) || AppWidgetManager.ACTION_APPWIDGET_UPDATE.equals(a)) {
            boolean asked = ACTION_REFRESH.equals(a);
            draw(ctx, asked, false);
            Alerts.work(ctx, "widget", c -> {
                try {
                    if (asked || System.currentTimeMillis() - file(c).lastModified() > OLD) load(c);
                } finally {
                    draw(c, false, false);
                }
            }, goAsync()::finish);
        } else {
            super.onReceive(ctx, intent);
        }
    }

    /** You made it wider or narrower */
    @Override
    public void onAppWidgetOptionsChanged(Context ctx, AppWidgetManager mgr, int id, Bundle options) {
        draw(ctx, false, false);
    }

    // ---------- the headlines ----------
    private static File file(Context c) {
        return new File(c.getFilesDir(), "widget.json");
    }

    /** Fetches new headlines. Takes a moment, so never on the main thread. */
    static void load(Context c) throws IOException, JSONException {
        String fresh = Net.data("widget");
        if (new JSONObject(fresh).getJSONArray("world").length() > 0) Net.write(file(c), fresh);
    }

    private static List<JSONObject> headlines(Context c, String tab) {
        List<JSONObject> out = new ArrayList<>();
        JSONArray items = Alerts.json(Net.read(file(c))).optJSONArray(tab);
        for (int i = 0; items != null && i < items.length(); i++) {
            JSONObject o = items.optJSONObject(i);
            if (o != null && o.optString("link").startsWith("https://")) out.add(o);
        }
        return out;
    }

    static List<RemoteViews> rows(Context c) {
        return rows(c, headlines(c, GistTheme.tab(c)));
    }

    private static List<RemoteViews> rows(Context c, List<JSONObject> headlines) {
        List<RemoteViews> out = new ArrayList<>();
        GistTheme t = GistTheme.load(c);
        for (JSONObject o : headlines) {
            String title = o.optString("title"), source = o.optString("source");
            int more = o.optInt("o", 1) - 1;
            RemoteViews rv = new RemoteViews(c.getPackageName(), R.layout.widget_item);
            rv.setTextViewText(R.id.age, ago(AlertRules.iso(o.optString("published"))));
            rv.setTextViewText(R.id.headline, title);
            rv.setTextViewText(R.id.meta, more > 0 ? source + " and " + more + " more" : source);
            rv.setTextColor(R.id.headline, t.ink);
            rv.setTextColor(R.id.meta, t.muted);
            rv.setTextColor(R.id.age, t.accentInk);
            rv.setInt(R.id.age_bg, "setColorFilter", t.accent);
            rv.setInt(R.id.sep, "setBackgroundColor", t.rail);
            rv.setOnClickFillInIntent(R.id.item_root, new Intent().putExtra("url", o.optString("link")).putExtra("title", title)
                    .putExtra("source", source).putExtra("seen", o.optString("id")));
            out.add(rv);
        }
        return out;
    }

    private static String ago(long t) {
        long m = Math.max(0, System.currentTimeMillis() - t) / AlertRules.MIN;
        return t == 0 ? "" : m < 1 ? "now" : m < 60 ? m + "m" : m < 1440 ? m / 60 + "h" : m / 1440 + "d";
    }

    // ---------- the picture ----------
    /**
     * busy: new headlines are on their way, so the refresh sign is dimmed. top: a tab was pressed, so its list starts at the top.
     * One at a time: a tab pressed while new headlines are being drawn must not be overtaken by the picture of the tab before.
     */
    static synchronized void draw(Context ctx, boolean busy, boolean top) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
        int[] ids = mgr.getAppWidgetIds(new ComponentName(ctx, GistWidgetProvider.class));
        if (ids.length == 0) return;
        String tab = GistTheme.tab(ctx);
        List<JSONObject> headlines = headlines(ctx, tab);
        int layout = layout(ctx, headlines, top);
        for (int id : ids) mgr.updateAppWidget(id, build(ctx, id, layout, tab, headlines, busy));
        // Newer Android gets the rows inside the update. Telling it on top that the list changed would bring the old tab colours back.
        if (Build.VERSION.SDK_INT < 31) mgr.notifyAppWidgetViewDataChanged(ids, R.id.list);
    }

    /**
     * The layout has two names. Under the same name Android changes the widget in place, and the list stays where you scrolled
     * to. Under the other name it builds the widget anew, so the list is at the top at once: right for a pressed tab and for
     * newer headlines. (Asking a list to go to the top makes it run there, which looks like a fault.)
     */
    private static int layout(Context ctx, List<JSONObject> headlines, boolean top) {
        SharedPreferences p = ctx.getSharedPreferences(GistTheme.PREFS, Context.MODE_PRIVATE);
        int number = 0;
        for (JSONObject o : headlines) number = 31 * number + o.optString("title").hashCode();
        boolean second = p.getBoolean("second", false);
        if (top || number != p.getInt("number", 0)) {
            second = !second;
            p.edit().putInt("number", number).putBoolean("second", second).apply();
        }
        return second ? R.layout.widget_gist_second : R.layout.widget_gist;
    }

    /** The picture of the widget in Android's list of widgets: the real thing, with the headlines and colours of now. */
    static void preview(Context ctx, boolean newColors) {
        SharedPreferences p = ctx.getSharedPreferences(GistTheme.PREFS, Context.MODE_PRIVATE);
        if (Build.VERSION.SDK_INT < 35 || (!newColors && System.currentTimeMillis() - p.getLong("preview", 0) < 12 * AlertRules.HOUR)) return;
        Alerts.work(ctx, "preview", c -> {
            if (!file(c).exists()) load(c);
            String tab = GistTheme.tab(c);
            // Android takes about two of these an hour and refuses the rest
            if (AppWidgetManager.getInstance(c).setWidgetPreview(new ComponentName(c, GistWidgetProvider.class), AppWidgetProviderInfo.WIDGET_CATEGORY_HOME_SCREEN,
                    build(c, 0, R.layout.widget_gist, tab, headlines(c, tab), false)))
                p.edit().putLong("preview", System.currentTimeMillis()).apply();
        }, null);
    }

    /** A tab is pressed: Android should not let that wait behind the messages of other apps */
    private static PendingIntent press(Context ctx, String tab, int code) {
        return PendingIntent.getBroadcast(ctx, code, new Intent(ctx, GistWidgetProvider.class).setAction(ACTION_TAB).putExtra("tab", tab)
                .addFlags(Intent.FLAG_RECEIVER_FOREGROUND), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static RemoteViews build(Context ctx, int id, int layout, String tab, List<JSONObject> headlines, boolean busy) {
        RemoteViews rv = new RemoteViews(ctx.getPackageName(), layout);
        GistTheme t = GistTheme.load(ctx);
        boolean india = "india".equals(tab);

        // a narrow widget has no room for the name next to the tabs, and the small picture in Android's list (id 0) only for the tabs
        boolean picture = id == 0;
        int width = picture ? 0 : AppWidgetManager.getInstance(ctx).getAppWidgetOptions(id).getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 0);
        rv.setViewVisibility(R.id.title, picture || (width > 0 && width < 240) ? View.GONE : View.VISIBLE);
        rv.setViewVisibility(R.id.refresh, picture ? View.GONE : View.VISIBLE);

        rv.setInt(R.id.bg, "setColorFilter", t.paper);
        rv.setTextColor(R.id.title, t.ink);
        rv.setTextColor(R.id.empty, t.muted);
        rv.setInt(R.id.refresh, "setColorFilter", busy ? t.rail : t.muted);
        rv.setInt(R.id.tab_world_bg, "setColorFilter", india ? t.rail : t.accent);
        rv.setInt(R.id.tab_india_bg, "setColorFilter", india ? t.accent : t.rail);
        rv.setTextColor(R.id.tab_world_t, india ? t.ink : t.accentInk);
        rv.setTextColor(R.id.tab_india_t, india ? t.accentInk : t.ink);
        rv.setOnClickPendingIntent(R.id.tab_world, press(ctx, "world", 20));
        rv.setOnClickPendingIntent(R.id.tab_india, press(ctx, "india", 21));
        rv.setOnClickPendingIntent(R.id.refresh, PendingIntent.getBroadcast(ctx, 2, new Intent(ctx, GistWidgetProvider.class).setAction(ACTION_REFRESH),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        rv.setOnClickPendingIntent(R.id.title, PendingIntent.getActivity(ctx, 1, new Intent(ctx, MainActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

        if (Build.VERSION.SDK_INT >= 31) {
            RemoteViews.RemoteCollectionItems.Builder list = new RemoteViews.RemoteCollectionItems.Builder().setViewTypeCount(1);
            List<RemoteViews> rows = rows(ctx, headlines);
            for (int i = 0; i < rows.size(); i++) list.addItem(i, rows.get(i));
            rv.setRemoteAdapter(R.id.list, list.build());
        } else {
            Intent svc = new Intent(ctx, GistWidgetService.class).putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
            rv.setRemoteAdapter(R.id.list, svc.setData(Uri.parse(svc.toUri(Intent.URI_INTENT_SCHEME))));
        }
        rv.setEmptyView(R.id.list, R.id.empty);
        // each headline adds its own link to this one, so it has to stay changeable
        rv.setPendingIntentTemplate(R.id.list, PendingIntent.getActivity(ctx, 0, new Intent(ctx, ArticleActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE));
        return rv;
    }
}
