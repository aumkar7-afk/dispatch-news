package app.dispatch.news;

import org.json.JSONObject;

import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Builds the clean page the reader shows, in the colours, fonts and text size of the app. */
final class ReaderPage {
    private ReaderPage() { }

    static String html(JSONObject a, String title, String source, GistTheme t, String own) {
        String size = "s".equals(t.text) ? "17px" : "l".equals(t.text) ? "21px" : "xl".equals(t.text) ? "24px" : "19px";
        String css = "@font-face{font-family:N;src:url(https://" + own + "/newsreader-latin-opsz-normal.woff2) format('woff2');font-weight:200 800}"
                + "@font-face{font-family:G;src:url(https://" + own + "/schibsted-grotesk-latin-wght-normal.woff2) format('woff2');font-weight:400 900}"
                + ":root{color-scheme:" + (t.dark() ? "dark" : "light") + ";--ink:" + GistTheme.css(t.ink) + ";--muted:" + GistTheme.css(t.muted)
                + ";--rail:" + GistTheme.css(t.rail) + ";--link:" + GistTheme.css(t.link) + ";--accent:" + GistTheme.css(t.accent) + ";--panel:" + GistTheme.css(t.panel) + "}"
                + "*{box-sizing:border-box}html{background:" + GistTheme.css(t.paper) + ";color:var(--ink);-webkit-text-size-adjust:100%}"
                + "body{margin:0;padding:14px 20px 72px;font:400 " + size + "/1.56 N,Georgia,serif;overflow-wrap:break-word}"
                + "article{max-width:680px;margin:0 auto}"
                + ".src{margin:0 0 10px;font:650 14px/1.3 G,sans-serif;color:var(--link)}"
                + "h1{margin:0 0 12px;font:600 1.6em/1.14 N,Georgia,serif;letter-spacing:-.012em;text-wrap:pretty}"
                + ".by{margin:0 0 24px;font:400 14px/1.45 G,sans-serif;color:var(--muted)}"
                + ".c h1,.c h2,.c h3,.c h4{margin:1.7em 0 .5em;font:650 1.06em/1.28 G,sans-serif;letter-spacing:0}"
                + "p{margin:0 0 1.05em}a{color:var(--link);text-decoration-thickness:1px;text-underline-offset:3px}"
                + "img,video{display:block;max-width:100%;height:auto;border-radius:12px;background:var(--panel)}"
                + "iframe{width:100%;height:auto;aspect-ratio:16/9;border:0;border-radius:12px}.c svg,.c button,.c input{display:none}"
                + "figure{margin:1.4em 0;font:400 14px/1.42 G,sans-serif;color:var(--muted)}figure img{margin-bottom:8px}"
                + "figcaption{margin:8px 0 1.5em;font:400 14px/1.42 G,sans-serif;color:var(--muted)}figure figcaption{margin:0}figcaption p,figure p{margin:0 0 .3em}figcaption b,figcaption strong{font-weight:400}"
                + "blockquote{margin:1.3em 0;padding:2px 0 2px 16px;border-left:3px solid var(--accent)}blockquote>:last-child{margin-bottom:0}"
                + "ul,ol{padding-left:1.25em}li{margin:.35em 0}hr{border:0;border-top:1px solid var(--rail);margin:1.8em 0}"
                + "table{display:block;margin:1.3em 0;overflow-x:auto;border-collapse:collapse;font-size:.82em}td,th{padding:6px 10px;border:1px solid var(--rail)}pre{overflow:auto;font-size:.8em}"
                + ".end{margin-top:36px;padding-top:18px;border-top:1px solid var(--rail);font:600 15px/1.4 G,sans-serif}";
        StringBuilder by = new StringBuilder();
        String who = a.optString("by").replaceAll("\\s+", " ").trim();
        if (!who.isEmpty() && who.length() < 90 && !who.startsWith("http") && !who.equalsIgnoreCase(source)) by.append(who).append(" \u00b7 ");
        String when = date(a.optString("at"));
        if (!when.isEmpty()) by.append(when).append(" \u00b7 ");
        by.append(Math.max(1, Math.round(a.optInt("chars") / 1150f))).append(" min read");
        String img = a.optString("img");
        return "<!doctype html><html lang=\"" + esc(a.optString("lang")) + "\"" + (a.optString("dir").equals("rtl") ? " dir=\"rtl\"" : "") + "><head><meta charset=\"utf-8\">"
                + "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                + "<meta http-equiv=\"Content-Security-Policy\" content=\"script-src 'none';object-src 'none';form-action 'none'\">"
                + "<title>" + esc(title) + "</title><style>" + css + "</style></head><body><article><p class=\"src\">" + esc(source) + "</p><h1>" + esc(title) + "</h1>"
                + "<p class=\"by\">" + esc(by.toString()) + "</p>" + (img.startsWith("https://") ? "<figure><img alt=\"\" src=\"" + esc(img) + "\"></figure>" : "")
                + "<div class=\"c\">" + a.optString("html") + "</div><p class=\"end\"><a href=\"https://" + own + "/page\">Open the original page</a></p></article></body></html>";
    }

    private static String date(String iso) {
        for (String f : new String[]{"yyyy-MM-dd'T'HH:mm:ss.SSSX", "yyyy-MM-dd'T'HH:mm:ssX", "yyyy-MM-dd'T'HH:mmX"}) {
            try {
                Date d = new SimpleDateFormat(f, Locale.US).parse(iso);
                return new SimpleDateFormat("d MMM yyyy, HH:mm", Locale.getDefault()).format(d);
            } catch (ParseException e) {
                // the next form
            }
        }
        return "";
    }

    static String esc(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;");
    }
}
