package app.dispatch.news;

import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import android.widget.RemoteViewsService;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

/** Fills the list in the home screen widget. The update job already put the headlines in order, the most important first. */
public class GistWidgetService extends RemoteViewsService {
    @Override
    public RemoteViewsFactory onGetViewFactory(Intent intent) {
        return new Factory(getApplicationContext());
    }

    static class Item {
        String title = "", source = "", link = "", story = "";
        long at;
        int outlets;
    }

    static class Factory implements RemoteViewsFactory {
        private static final long FRESH = 60_000L;
        static volatile boolean force = false;
        private final Context ctx;
        private final File copy;                     // the last headlines, for when there is no connection
        private List<Item> world = new ArrayList<>(), india = new ArrayList<>();
        private long loadedAt = 0;

        Factory(Context ctx) {
            this.ctx = ctx;
            this.copy = new File(ctx.getFilesDir(), "widget.json");
        }

        @Override public void onCreate() { }
        @Override public void onDestroy() { }

        @Override
        public void onDataSetChanged() {
            if (world.isEmpty() && india.isEmpty()) show(Net.read(copy));
            if (!force && System.currentTimeMillis() - loadedAt < FRESH) return;
            force = false;
            try {
                String fresh = Net.data("widget");
                if (show(fresh)) {
                    loadedAt = System.currentTimeMillis();
                    Net.write(copy, fresh);
                }
            } catch (Exception e) {
                // offline: the list stays as it is
            }
        }

        private boolean show(String json) {
            try {
                JSONObject root = new JSONObject(json);
                List<Item> w = parse(root.optJSONArray("world")), i = parse(root.optJSONArray("india"));
                if (w.isEmpty() && i.isEmpty()) return false;
                world = w;
                india = i;
                return true;
            } catch (Exception e) {
                return false;
            }
        }

        private static List<Item> parse(JSONArray arr) {
            List<Item> out = new ArrayList<>();
            for (int i = 0; arr != null && i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                Item it = new Item();
                it.title = o.optString("title");
                it.source = o.optString("source");
                it.at = AlertRules.iso(o.optString("published"));
                it.link = o.optString("link");
                it.story = o.optString("id");
                it.outlets = o.optInt("o", 1);
                if (!it.title.isEmpty() && it.link.startsWith("https://")) out.add(it);
            }
            return out;
        }

        private static String ago(long t) {
            long m = (System.currentTimeMillis() - t) / 60000;
            return t == 0 ? "" : m < 1 ? "now" : m < 60 ? m + "m" : m < 1440 ? m / 60 + "h" : m / 1440 + "d";
        }

        private List<Item> current() {
            return "india".equals(GistTheme.tab(ctx)) ? india : world;
        }

        @Override public int getCount() { return current().size(); }

        @Override
        public RemoteViews getViewAt(int pos) {
            List<Item> items = current();
            if (pos < 0 || pos >= items.size()) return null;
            Item it = items.get(pos);
            GistTheme t = GistTheme.load(ctx);
            RemoteViews rv = new RemoteViews(ctx.getPackageName(), R.layout.widget_item);
            rv.setTextViewText(R.id.age, ago(it.at));
            rv.setTextViewText(R.id.headline, it.title);
            rv.setTextViewText(R.id.meta, it.outlets > 1 ? it.source + " and " + (it.outlets - 1) + " more" : it.source);
            rv.setTextColor(R.id.headline, t.ink);
            rv.setTextColor(R.id.meta, t.muted);
            rv.setTextColor(R.id.age, t.accentInk);
            rv.setInt(R.id.age_bg, "setColorFilter", t.accent);
            rv.setInt(R.id.sep, "setBackgroundColor", t.rail);
            rv.setOnClickFillInIntent(R.id.item_root, new Intent().putExtra("url", it.link).putExtra("title", it.title)
                    .putExtra("source", it.source).putExtra("seen", it.story));
            return rv;
        }

        @Override public RemoteViews getLoadingView() { return null; }
        @Override public int getViewTypeCount() { return 1; }
        @Override public long getItemId(int pos) { return pos; }
        @Override public boolean hasStableIds() { return false; }
    }
}
