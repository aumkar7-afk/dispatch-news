package app.dispatch.news;

import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import android.widget.RemoteViewsService;

import java.util.ArrayList;
import java.util.List;

/** Hands the rows to the widget on Android 11 and older. Newer versions get them inside the widget update. */
public class GistWidgetService extends RemoteViewsService {
    @Override
    public RemoteViewsFactory onGetViewFactory(Intent intent) {
        return new Rows(getApplicationContext());
    }

    private static class Rows implements RemoteViewsFactory {
        private final Context ctx;
        private List<RemoteViews> rows = new ArrayList<>();

        Rows(Context ctx) {
            this.ctx = ctx;
        }

        @Override public void onCreate() { }
        @Override public void onDestroy() { }
        @Override public void onDataSetChanged() { rows = GistWidgetProvider.rows(ctx); }
        @Override public int getCount() { return rows.size(); }
        @Override public RemoteViews getViewAt(int i) { return i < rows.size() ? rows.get(i) : null; }
        @Override public RemoteViews getLoadingView() { return null; }
        @Override public int getViewTypeCount() { return 1; }
        @Override public long getItemId(int i) { return i; }
        @Override public boolean hasStableIds() { return false; }
    }
}
