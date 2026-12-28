package app.dispatch.news;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.widget.RemoteViews;

public class GistWidgetProvider extends AppWidgetProvider {
    static final String ACTION_REFRESH = "app.dispatch.news.WIDGET_REFRESH";
    static final String ACTION_RECOLOR = "app.dispatch.news.WIDGET_RECOLOR";
    static final String ACTION_TAB = "app.dispatch.news.WIDGET_TAB";

    @Override
    public void onUpdate(Context ctx, AppWidgetManager mgr, int[] ids) {
        for (int id : ids) {
            mgr.updateAppWidget(id, build(ctx, id));
        }
        mgr.notifyAppWidgetViewDataChanged(ids, R.id.list);
    }

    @Override
    public void onReceive(Context ctx, Intent intent) {
        super.onReceive(ctx, intent);
        String a = intent.getAction();
        if (a == null) return;
        boolean mine = ACTION_REFRESH.equals(a) || ACTION_RECOLOR.equals(a) || ACTION_TAB.equals(a);
        if (!mine) return;
        if (ACTION_TAB.equals(a)) GistTheme.setTab(ctx, intent.getStringExtra("tab"));
        if (ACTION_REFRESH.equals(a)) GistWidgetService.Factory.force = true;
        AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
        int[] ids = mgr.getAppWidgetIds(new ComponentName(ctx, GistWidgetProvider.class));
        if (ids.length > 0) onUpdate(ctx, mgr, ids);
    }

    /** New headlines in every widget. Called after the phone looked for alerts. */
    static void refresh(Context ctx) {
        ctx.sendBroadcast(new Intent(ctx, GistWidgetProvider.class).setAction(ACTION_REFRESH));
    }

    private PendingIntent tabIntent(Context ctx, String tab, int code) {
        Intent i = new Intent(ctx, GistWidgetProvider.class);
        i.setAction(ACTION_TAB);
        i.putExtra("tab", tab);
        return PendingIntent.getBroadcast(ctx, code, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private RemoteViews build(Context ctx, int id) {
        RemoteViews rv = new RemoteViews(ctx.getPackageName(), R.layout.widget_gist);
        GistTheme t = GistTheme.load(ctx);
        boolean india = "india".equals(GistTheme.tab(ctx));

        rv.setInt(R.id.bg, "setColorFilter", t.paper);
        rv.setTextColor(R.id.title, t.ink);
        rv.setTextColor(R.id.empty, t.muted);
        rv.setInt(R.id.refresh, "setColorFilter", t.muted);
        rv.setInt(R.id.tab_world_bg, "setColorFilter", india ? t.rail : t.accent);
        rv.setInt(R.id.tab_india_bg, "setColorFilter", india ? t.accent : t.rail);
        rv.setTextColor(R.id.tab_world_t, india ? t.ink : t.accentInk);
        rv.setTextColor(R.id.tab_india_t, india ? t.accentInk : t.ink);
        rv.setOnClickPendingIntent(R.id.tab_world, tabIntent(ctx, "world", 10));
        rv.setOnClickPendingIntent(R.id.tab_india, tabIntent(ctx, "india", 11));

        Intent svc = new Intent(ctx, GistWidgetService.class);
        svc.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        svc.setData(Uri.parse(svc.toUri(Intent.URI_INTENT_SCHEME)));
        rv.setRemoteAdapter(R.id.list, svc);
        rv.setEmptyView(R.id.list, R.id.empty);

        // each headline adds its own link to this one (see getViewAt in the service), so it has to stay changeable
        Intent open = new Intent(ctx, ArticleActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        rv.setPendingIntentTemplate(R.id.list, PendingIntent.getActivity(ctx, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE));

        Intent main = new Intent(ctx, MainActivity.class);
        rv.setOnClickPendingIntent(R.id.title, PendingIntent.getActivity(ctx, 1, main,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

        Intent refresh = new Intent(ctx, GistWidgetProvider.class);
        refresh.setAction(ACTION_REFRESH);
        rv.setOnClickPendingIntent(R.id.refresh, PendingIntent.getBroadcast(ctx, 2, refresh,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        return rv;
    }
}
