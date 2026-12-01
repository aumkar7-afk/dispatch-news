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
import java.util.HashSet;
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
        private static final String DATA_URL = "__APP_URL__data/news.json";
        private static final int MAX_ITEMS = 40;
        private final Context ctx;
        private List<Item> items = new ArrayList<>();

        Factory(Context ctx) {
            this.ctx = ctx;
        }

        @Override public void onCreate() { }
        @Override public void onDestroy() { }

        @Override
        public void onDataSetChanged() {
            try {
                List<Item> fresh = load();
                if (!fresh.isEmpty()) items = fresh;
            } catch (Exception ignored) {
                // keep the old list when offline
            }
        }

        private List<Item> load() throws Exception {
            HttpURLConnection c = (HttpURLConnection) new URL(DATA_URL + "?t=" + System.currentTimeMillis()).openConnection();
            c.setConnectTimeout(15000);
            c.setReadTimeout(30000);
            InputStream in = c.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            JSONArray arr = new JSONObject(out.toString("UTF-8")).getJSONArray("items");
            List<Item> all = new ArrayList<>();
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                Item it = new Item();
                String te = o.optString("title_en", "");
                boolean hindi = "hi".equals(o.optString("lang", ""));
                it.title = (hindi && !te.isEmpty() && !"null".equals(te)) ? te : o.optString("title", "");
                it.source = o.optString("source", "");
                it.published = o.optString("published", "");
                it.link = o.optString("link", "");
                String cl = o.optString("cl", "");
                it.cl = (cl.isEmpty() || "null".equals(cl)) ? o.optString("id", it.link) : cl;
                if (!it.title.isEmpty() && !it.link.isEmpty()) all.add(it);
            }
            Collections.sort(all, (a, b) -> b.published.compareTo(a.published));
            List<Item> res = new ArrayList<>();
            HashSet<String> seen = new HashSet<>();
            for (Item it : all) {
                if (seen.add(it.cl)) res.add(it);
                if (res.size() >= MAX_ITEMS) break;
            }
            return res;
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

        @Override public int getCount() { return items.size(); }

        @Override
        public RemoteViews getViewAt(int pos) {
            if (pos < 0 || pos >= items.size()) return null;
            Item it = items.get(pos);
            RemoteViews rv = new RemoteViews(ctx.getPackageName(), R.layout.widget_item);
            String a = ago(it.published);
            rv.setTextViewText(R.id.meta, a.isEmpty() ? it.source : it.source + "  " + a);
            rv.setTextViewText(R.id.headline, it.title);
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
