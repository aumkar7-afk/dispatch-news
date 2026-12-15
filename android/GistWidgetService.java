package app.dispatch.news;

import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import android.widget.RemoteViewsService;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

public class GistWidgetService extends RemoteViewsService {
    @Override
    public RemoteViewsFactory onGetViewFactory(Intent intent) {
        return new Factory(getApplicationContext());
    }

    static class Item {
        String title = "";
        String source = "";
        String published = "";
        String link = "";
        String cl = "";
    }

    static class Factory implements RemoteViewsFactory {
        private static final String DATA_URL = "__APP_URL__data/widget.json";
        private final Context ctx;
        static volatile boolean force = false;
        private List<Item> world = new ArrayList<>();
        private List<Item> india = new ArrayList<>();
        private long loadedAt = 0;

        Factory(Context ctx) {
            this.ctx = ctx;
        }

        @Override public void onCreate() { }
        @Override public void onDestroy() { }

        @Override
        public void onDataSetChanged() {
            boolean stale = force || System.currentTimeMillis() - loadedAt > 60000 || (world.isEmpty() && india.isEmpty());
            if (!stale) return;
            force = false;
            try {
                JSONObject root = fetch();
                List<Item> w = parse(root.optJSONArray("world"));
                List<Item> i = parse(root.optJSONArray("india"));
                if (!w.isEmpty() || !i.isEmpty()) {
                    world = w;
                    india = i;
                    loadedAt = System.currentTimeMillis();
                }
            } catch (Exception ignored) {
                // keep the old lists when offline
            }
        }

        private JSONObject fetch() throws Exception {
            HttpURLConnection c = (HttpURLConnection) new URL(DATA_URL + "?t=" + System.currentTimeMillis()).openConnection();
            c.setConnectTimeout(15000);
            c.setReadTimeout(30000);
            InputStream in = c.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            return new JSONObject(out.toString("UTF-8"));
        }

        private List<Item> parse(JSONArray arr) {
            List<Item> all = new ArrayList<>();
            if (arr == null) return all;
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                Item it = new Item();
                it.title = o.optString("title", "");
                it.source = o.optString("source", "");
                it.published = o.optString("published", "");
                it.link = o.optString("link", "");
                if (!it.title.isEmpty() && it.link.startsWith("https://")) all.add(it);
            }
            Collections.sort(all, (a, b) -> b.published.compareTo(a.published));
            return all;
        }

        private String ago(String iso) {
            try {
                SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US);
                f.setTimeZone(TimeZone.getTimeZone("UTC"));
                long mins = (System.currentTimeMillis() - f.parse(iso.substring(0, 19)).getTime()) / 60000;
                if (mins < 1) return "now";
                if (mins < 60) return mins + "m";
                if (mins < 1440) return (mins / 60) + "h";
                return (mins / 1440) + "d";
            } catch (Exception e) {
                return "";
            }
        }

        @Override public int getCount() { return current().size(); }

        private List<Item> current() {
            return "india".equals(GistTheme.tab(ctx)) ? india : world;
        }

        @Override
        public RemoteViews getViewAt(int pos) {
            List<Item> items = current();
            if (pos < 0 || pos >= items.size()) return null;
            Item it = items.get(pos);
            GistTheme t = GistTheme.load(ctx);
            RemoteViews rv = new RemoteViews(ctx.getPackageName(), R.layout.widget_item);
            rv.setTextViewText(R.id.age, ago(it.published));
            rv.setTextViewText(R.id.headline, it.title);
            rv.setTextViewText(R.id.meta, it.source);
            rv.setTextColor(R.id.headline, t.ink);
            rv.setTextColor(R.id.meta, t.muted);
            rv.setTextColor(R.id.age, t.accentInk);
            rv.setInt(R.id.age_bg, "setColorFilter", t.accent);
            rv.setInt(R.id.sep, "setBackgroundColor", t.rail);
            Intent fill = new Intent();
            fill.putExtra("url", it.link);
            rv.setOnClickFillInIntent(R.id.item_root, fill);
            return rv;
        }

        @Override public RemoteViews getLoadingView() { return null; }
        @Override public int getViewTypeCount() { return 1; }
        @Override public long getItemId(int pos) { return pos; }
        @Override public boolean hasStableIds() { return false; }
    }
}
