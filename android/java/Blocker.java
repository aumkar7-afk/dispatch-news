package app.dispatch.news;

import android.content.Context;
import android.net.Uri;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** The ad and tracker lists. Read once in the background, then shared by every article. */
final class Blocker {
    /** Sites that some lists block as a whole, but that carry real content */
    private static final String[] ALLOW = {
        "ampproject.org", "cloudfront.net", "akamaihd.net", "googleapis.com", "gstatic.com", "cloudflare.com",
        "jsdelivr.net", "bootstrapcdn.com", "wp.com", "imgur.com", "youtube.com", "ytimg.com", "twimg.com",
        "fbcdn.net", "bbci.co.uk", "bbc.co.uk", "guim.co.uk"
    };
    private static final AtomicBoolean STARTED = new AtomicBoolean();
    private static final CountDownLatch READY = new CountDownLatch(1);
    private static byte[] hosts = new byte[0];          // sorted names, one on each line
    private static JSONObject rules = new JSONObject();  // site: [things to hide on it]
    private static String generic = "", sweep = "", readability = "", extract = "";

    private Blocker() { }

    static void warm(Context ctx) {
        if (!STARTED.compareAndSet(false, true)) return;
        Context c = ctx.getApplicationContext();
        new Thread(() -> {
            extract = text(c, "extract.js");
            readability = text(c, "Readability.js");
            hosts = asset(c, "blocklist.txt");
            sweep = text(c, "ad_cosmetic.js");
            generic = text(c, "cosmetic_generic.css");
            try {
                rules = new JSONObject(text(c, "cosmetic_hosts.json"));
            } catch (Exception e) {
                // only the general rules then
            }
            READY.countDown();
        }, "gist-lists").start();
    }

    private static byte[] asset(Context c, String name) {
        try (InputStream in = c.getAssets().open(name)) {
            return Net.all(in, 20_000_000);
        } catch (Exception e) {
            return new byte[0];
        }
    }

    private static String text(Context c, String name) {
        try {
            return new String(asset(c, name), "UTF-8");
        } catch (Exception e) {
            return "";
        }
    }

    private static void ready() {
        try {
            READY.await(3, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    static boolean blocks(Uri u) {
        String host = u.getHost();
        if (host == null) return false;
        ready();
        host = host.toLowerCase(java.util.Locale.ROOT);
        for (String a : ALLOW) if (host.equals(a) || host.endsWith("." + a)) return false;
        for (; host.indexOf('.') > 0; host = host.substring(host.indexOf('.') + 1)) if (has(hosts, host)) return true;
        return false;
    }

    /** Looks a name up in the sorted list without unpacking it */
    static boolean has(byte[] list, String name) {
        int lo = 0, hi = list.length;                     // both always at the start of a line
        while (lo < hi) {
            int start = (lo + hi) >>> 1;
            while (start > lo && list[start - 1] != '\n') start--;
            int i = start, j = 0;
            while (i < list.length && list[i] != '\n' && j < name.length() && list[i] == name.charAt(j)) {
                i++;
                j++;
            }
            boolean lineOver = i >= list.length || list[i] == '\n', nameOver = j == name.length();
            if (lineOver && nameOver) return true;
            if (lineOver || (!nameOver && list[i] < name.charAt(j))) {
                while (i < list.length && list[i] != '\n') i++;
                lo = Math.min(i + 1, hi);
            } else {
                hi = start;
            }
        }
        return false;
    }

    /** Script that hides ads, cookie walls and the like on this site */
    static String cleaner(String host) {
        ready();
        StringBuilder css = new StringBuilder(generic);
        for (String h = host == null ? "" : host.toLowerCase(java.util.Locale.ROOT); h.indexOf('.') > 0; h = h.substring(h.indexOf('.') + 1)) {
            JSONArray a = rules.optJSONArray(h);
            for (int i = 0; a != null && i < a.length(); i++) css.append(a.optString(i)).append("{display:none!important}\n");
        }
        return "(function(){try{if(document.querySelector('style[data-gist]'))return;var s=document.createElement('style');"
                + "s.setAttribute('data-gist','1');s.textContent=" + JSONObject.quote(css.toString())
                + ";(document.head||document.documentElement).appendChild(s);}catch(e){}})();\n" + sweep;
    }

    /** Script that returns the article on the page as JSON, or "none" */
    static String extractor() {
        ready();
        return readability + "\n" + extract;
    }
}
