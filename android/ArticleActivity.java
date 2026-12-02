package app.dispatch.news;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.HashSet;

/** Opens a story in a clean in-app browser: ad and tracker blocking, cosmetic filtering, reader mode. */
public class ArticleActivity extends Activity {
    private static final String[] ALLOW = {
        "ampproject.org", "cloudfront.net", "akamaihd.net", "googleapis.com", "gstatic.com", "cloudflare.com",
        "jsdelivr.net", "bootstrapcdn.com", "wp.com", "imgur.com", "youtube.com", "ytimg.com", "twimg.com",
        "fbcdn.net", "bbci.co.uk", "bbc.co.uk", "guim.co.uk", "ichef.bbci.co.uk"
    };
    private static final String[] BUILTIN = {
        "doubleclick.net", "googlesyndication.com", "googleadservices.com", "adservice.google.com", "adnxs.com",
        "taboola.com", "outbrain.com", "criteo.com", "criteo.net", "pubmatic.com", "rubiconproject.com",
        "openx.net", "casalemedia.com", "amazon-adsystem.com", "scorecardresearch.com", "moatads.com",
        "adsrvr.org", "smartadserver.com", "teads.tv", "revcontent.com", "mgid.com", "zemanta.com",
        "popads.net", "propellerads.com", "exoclick.com", "juicyads.com", "adsterra.com", "hotjar.com",
        "quantserve.com", "chartbeat.net", "permutive.com", "onesignal.com", "sharethrough.com"
    };

    private final HashSet<String> blocked = new HashSet<>();
    private final Handler h = new Handler(Looper.getMainLooper());
    private volatile JSONObject hostCss = new JSONObject();
    private String genericCss = "";
    private String adJs = "";
    private String readerJs = "";
    private String readability = "";
    private WebView web;
    private ProgressBar bar;
    private TextView readerBtn;
    private SharedPreferences prefs;
    private boolean readerOn;
    private boolean loaded;
    private String startUrl;
    private String pageHost = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("gist", MODE_PRIVATE);
        readerOn = prefs.getBoolean("reader", true);
        startUrl = resolveUrl(getIntent());
        if (startUrl == null) {
            finish();
            return;
        }
        for (String d : BUILTIN) blocked.add(d);
        for (String line : readAsset("blocklist.txt").split("\n")) {
            String d = line.trim().toLowerCase();
            if (!d.isEmpty() && !d.startsWith("#")) blocked.add(d);
        }
        genericCss = readAsset("cosmetic_generic.css");
        adJs = readAsset("ad_cosmetic.js");
        readerJs = readAsset("reader.js");
        readability = readAsset("Readability.js");
        new Thread(() -> {
            try {
                String j = readAsset("cosmetic_hosts.json");
                if (!j.isEmpty()) hostCss = new JSONObject(j);
            } catch (Exception ignored) {
            }
        }).start();
        buildUi();
        web.loadUrl(startUrl);
    }

    private String resolveUrl(Intent i) {
        String u = null;
        Uri d = i.getData();
        if (d != null && "gist-read".equals(d.getScheme())) u = d.getQueryParameter("u");
        if (u == null) u = i.getStringExtra("url");
        if (u != null && (u.startsWith("https://") || u.startsWith("http://"))) return u;
        return null;
    }

    private String readAsset(String name) {
        try (InputStream in = getAssets().open(name)) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) o.write(buf, 0, n);
            return o.toString("UTF-8");
        } catch (Exception e) {
            return "";
        }
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private TextView button(String label, View.OnClickListener l) {
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextColor(0xFFFFC83A);
        t.setTextSize(15);
        t.setPadding(dp(12), dp(10), dp(12), dp(10));
        t.setOnClickListener(l);
        return t;
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFF0F1626);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(0, insets.getSystemWindowInsetTop(), 0, insets.getSystemWindowInsetBottom());
            return insets;
        });

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.addView(button("Close", v -> finish()));
        View spacer = new View(this);
        top.addView(spacer, new LinearLayout.LayoutParams(0, 1, 1f));
        readerBtn = button("", v -> toggleReader());
        top.addView(readerBtn);
        top.addView(button("Browser", v -> openExternal()));
        updateReaderLabel();

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);

        web = new WebView(this);
        setupWeb();

        root.addView(top, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        root.addView(bar, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(3)));
        root.addView(web, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);
    }

    private void setupWeb() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString().replace("; wv", ""));
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, false);

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView v, int p) {
                bar.setProgress(p);
                bar.setVisibility(p >= 100 ? View.GONE : View.VISIBLE);
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                if (r.isForMainFrame()) return null;
                if (isBlocked(r.getUrl())) {
                    return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
                }
                return null;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String sc = u.getScheme();
                if (!"http".equals(sc) && !"https".equals(sc)) return true;
                if (isBlocked(u)) return true;
                if (loaded && !r.hasGesture() && !sameSite(u.getHost(), pageHost)) return true;
                return false;
            }

            @Override
            public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) {
                loaded = false;
                try {
                    pageHost = Uri.parse(url).getHost();
                } catch (Exception ignored) {
                }
                if (pageHost == null) pageHost = "";
                injectCosmetic();
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                loaded = true;
                injectCosmetic();
                if (readerOn) {
                    h.postDelayed(() -> runReader(), 600);
                    h.postDelayed(() -> runReader(), 3500);
                }
            }
        });
    }

    private boolean isBlocked(Uri u) {
        String host = u.getHost();
        if (host == null) return false;
        host = host.toLowerCase();
        for (String a : ALLOW) {
            if (host.equals(a) || host.endsWith("." + a)) return false;
        }
        while (host.indexOf('.') > 0) {
            if (blocked.contains(host)) return true;
            host = host.substring(host.indexOf('.') + 1);
        }
        return false;
    }

    private static boolean sameSite(String a, String b) {
        if (a == null || b == null || b.isEmpty()) return true;
        return root2(a).equals(root2(b));
    }

    private static String root2(String host) {
        String[] p = host.toLowerCase().split("[.]");
        if (p.length <= 2) return host.toLowerCase();
        return p[p.length - 2] + "." + p[p.length - 1];
    }

    private void injectCosmetic() {
        try {
            StringBuilder css = new StringBuilder(genericCss);
            String host = pageHost == null ? "" : pageHost.toLowerCase();
            while (host.indexOf('.') > 0) {
                JSONArray arr = hostCss.optJSONArray(host);
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) css.append(arr.getString(i)).append("{display:none!important}\n");
                }
                host = host.substring(host.indexOf('.') + 1);
            }
            String js = "(function(){try{if(document.querySelector('style[data-gist]'))return;var s=document.createElement('style');"
                    + "s.setAttribute('data-gist','1');s.textContent=" + JSONObject.quote(css.toString())
                    + ";(document.head||document.documentElement).appendChild(s);}catch(e){}})();";
            web.evaluateJavascript(js, null);
            if (!adJs.isEmpty()) web.evaluateJavascript(adJs, null);
        } catch (Exception ignored) {
        }
    }

    private void runReader() {
        if (!readerOn || readability.isEmpty() || readerJs.isEmpty() || web == null) return;
        web.evaluateJavascript(readability + "\n" + readerJs, null);
    }

    private void updateReaderLabel() {
        readerBtn.setText(readerOn ? "Reader: on" : "Reader: off");
    }

    private void toggleReader() {
        readerOn = !readerOn;
        prefs.edit().putBoolean("reader", readerOn).apply();
        updateReaderLabel();
        if (readerOn) runReader();
        else web.reload();
    }

    private void openExternal() {
        String u = web.getUrl();
        if (u == null || u.isEmpty()) u = startUrl;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u)));
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.stopLoading();
            web.destroy();
        }
        super.onDestroy();
    }
}
