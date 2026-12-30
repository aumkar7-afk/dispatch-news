package app.dispatch.news;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.Arrays;

/**
 * Opens a story. With the reader on, only the text of the page is loaded first (no ads, scripts or pictures of the site),
 * the article is taken out of it, and shown in the colours and fonts of the app. When a page has no real text, the page
 * itself opens, with ads and cookie walls blocked.
 */
public class ArticleActivity extends Activity {
    private static final int TEXT = 0, PAGE = 1, READER = 2, FAILED = 3;
    private static final String OWN = "gist.invalid";      // a made-up address for what the reader page asks of this screen

    private final Handler h = new Handler(Looper.getMainLooper());
    private final ArrayDeque<String> trail = new ArrayDeque<>();     // articles to go back to
    private volatile int mode = TEXT;
    private volatile String pageHost = "";
    private int visit;             // number of the page on screen. Answers meant for an earlier page are ignored.
    private int failures;          // how often this page did not open
    private boolean article, readerOn, asking, pageDone, stay;     // stay: you asked for the page itself
    private long started;
    private String url = "", title = "", source = "";
    private GistTheme t;
    private SharedPreferences prefs;
    private WebView web;
    private View cover;
    private TextView coverSource, coverTitle, coverNote;
    private ProgressBar bar;
    private ImageButton readerBtn, saveBtn;
    private Object backCallback;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Blocker.warm(this);
        prefs = getSharedPreferences("gist", MODE_PRIVATE);
        readerOn = prefs.getBoolean("reader", true);
        t = GistTheme.load(this);
        build();
        arrive(getIntent());
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        trail.clear();
        backGesture();
        arrive(i);
    }

    private void arrive(Intent i) {
        String u = i.getStringExtra("url");
        if (u == null || !(u.startsWith("https://") || u.startsWith("http://"))) {
            finish();
            return;
        }
        String ids = i.getStringExtra("seen");
        if (ids != null) Alerts.seen(this, Arrays.asList(ids.split(",")));
        open(u, text(i, "title"), text(i, "source"), true);
    }

    private static String text(Intent i, String name) {
        String s = i.getStringExtra(name);
        return s == null ? "" : s;
    }

    // ---------- opening a page ----------
    private void open(String u, String title, String source, boolean article) {
        url = u;
        this.title = title;
        this.source = source;
        this.article = article;
        failures = 0;
        load();
    }

    private void load() {
        visit++;
        started = SystemClock.uptimeMillis();
        asking = pageDone = stay = false;
        pageHost = host(url);
        saveBtn.setImageResource(R.drawable.ic_save);
        if (readerOn && article) {
            mode = TEXT;
            web.setBackgroundColor(t.paper);
            showCover("Opening");
            int v = visit;
            h.postDelayed(() -> { if (v == visit && mode == TEXT) wholePage("slow", false); }, 12000);
        } else {
            mode = PAGE;
            web.setBackgroundColor(Color.WHITE);
            hideCover();
        }
        readerLook();
        web.stopLoading();
        web.loadUrl(url);
    }

    /** No connection, or a name that was not found: often just the change from Wi-Fi to mobile data. So it tries twice more before it asks you. */
    private void failed() {
        int now = ++visit;
        boolean page = stay;
        mode = FAILED;              // Android opens an error page of its own now. It stays behind the cover, and nothing listens to it.
        asking = false;
        if (++failures < 3) {
            showCover("Opening");
            h.postDelayed(() -> {
                if (now != visit) return;
                if (page) wholePage("again", true);
                else load();
            }, 1500L * failures);
        } else {
            showCover("Could not open this page. Check your connection, then tap here to try again.");
        }
    }

    /** The page has no article text (a video, a live page, a paywall): show the page itself */
    private void wholePage(String why, boolean asked) {
        Log.i("Gist", "reader: page instead (" + why + ") after " + (SystemClock.uptimeMillis() - started) + " ms " + pageHost);
        visit++;
        mode = PAGE;
        stay = asked;
        asking = pageDone = false;
        web.setBackgroundColor(Color.WHITE);
        hideCover();
        readerLook();
        web.stopLoading();
        web.loadUrl(url);
    }

    private void follow(Uri u) {
        trail.push(url);
        backGesture();
        String path = String.valueOf(u.getPath());
        // a section page has no article to take out
        boolean article = path.length() > 12 && (path.split("-").length > 3 || path.matches(".*(\\d{4,}|[a-z0-9]{10,}).*"));
        open(u.toString(), "", "", article);
    }

    private void back() {
        if (trail.isEmpty()) {
            finish();
            return;
        }
        open(trail.pop(), "", "", true);
        backGesture();
    }

    private static String host(String u) {
        String x = Uri.parse(u).getHost();
        return x == null ? "" : x.toLowerCase(java.util.Locale.ROOT);
    }

    // ---------- the reader ----------
    /** Waits until the text of the page is there, then takes the article out */
    private void whenReady(int v) {
        if (v != visit || mode != TEXT) return;
        web.evaluateJavascript("document.readyState", s -> {
            if (v != visit || mode != TEXT) return;
            if (s != null && s.contains("loading")) h.postDelayed(() -> whenReady(v), 80);
            else takeArticle(v);
        });
    }

    private void takeArticle(int v) {
        if (v != visit || mode == READER || mode == FAILED || asking || stay || !readerOn) return;
        asking = true;
        web.evaluateJavascript(Blocker.extractor(), s -> {
            if (v != visit) return;
            asking = false;
            JSONObject a = article(s);
            if (a != null && mode == PAGE && a.optInt("chars") < 1200) a = null;     // a video with a few words: the page shows more
            if (a != null && mode != READER && readerOn && (mode == TEXT || web.getScrollY() < 200)) showArticle(a);
            else if (a == null && mode == TEXT) wholePage("no text", false);
        });
    }

    private static JSONObject article(String answer) {
        try {
            String s = new JSONArray("[" + answer + "]").optString(0);
            return s.startsWith("{") ? new JSONObject(s) : null;
        } catch (JSONException e) {
            return null;
        }
    }

    private void showArticle(JSONObject a) {
        Log.i("Gist", "reader: ok after " + (SystemClock.uptimeMillis() - started) + " ms, " + a.optInt("chars") + " characters " + pageHost);
        mode = READER;
        if (title.isEmpty()) title = a.optString("title");
        if (source.isEmpty()) source = a.optString("site");
        web.setBackgroundColor(t.paper);
        web.stopLoading();
        // A page of our own: none of the site's scripts, ads or cookie walls come along
        web.loadDataWithBaseURL(url, ReaderPage.html(a, title, source.isEmpty() ? pageHost : source, t, OWN), "text/html", "utf-8", url);
        readerLook();
    }

    private void toggleReader() {
        readerOn = !readerOn;
        prefs.edit().putBoolean("reader", readerOn).apply();
        Toast.makeText(this, readerOn ? "Reader on" : "Reader off: showing the publisher\u2019s page", Toast.LENGTH_SHORT).show();
        open(url, title, source, true);
    }

    // ---------- the browser part ----------
    private void setUpWeb() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setUserAgentString(s.getUserAgentString().replace("; wv", ""));
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, false);
        web.setDownloadListener((u, agent, disposition, type, size) -> browser(u));

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView v, int p) {
                bar.setProgress(p);
                bar.setVisibility(p >= 100 || mode == READER ? View.INVISIBLE : View.VISIBLE);
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                if (OWN.equals(r.getUrl().getHost())) return font(r.getUrl().getLastPathSegment());
                if (r.isForMainFrame()) return null;
                return mode == TEXT || Blocker.blocks(r.getUrl()) ? nothing() : null;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (OWN.equals(u.getHost())) {
                    wholePage("asked", true);
                    return true;
                }
                boolean site = "http".equals(u.getScheme()) || "https".equals(u.getScheme());
                if (!site || Blocker.blocks(u)) return true;
                if (!r.isForMainFrame()) return false;
                if (r.hasGesture()) {
                    follow(u);
                    return true;
                }
                // a page that sends you elsewhere on its own: fine while it opens, or within the same site
                return mode == READER || (pageDone && !sameSite(host(u.toString()), pageHost));
            }

            @Override
            public void onPageStarted(WebView v, String u, Bitmap icon) {
                if (mode == READER || mode == FAILED) return;
                pageDone = false;
                if (!host(u).isEmpty()) pageHost = host(u);
                if (mode == PAGE) web.evaluateJavascript(Blocker.cleaner(pageHost), null);
            }

            @Override
            public void onPageCommitVisible(WebView v, String u) {
                if (mode == READER) hideCover();
                else if (mode == TEXT) whenReady(visit);
            }

            @Override
            public void onPageFinished(WebView v, String u) {
                if (mode == READER) {
                    hideCover();
                    web.clearHistory();
                    return;
                }
                if (mode == FAILED) return;
                pageDone = true;
                int now = visit;
                if (mode == TEXT) {
                    whenReady(now);
                } else {
                    web.evaluateJavascript(Blocker.cleaner(pageHost), null);
                    if (readerOn) for (int wait : new int[]{700, 3000}) h.postDelayed(() -> takeArticle(now), wait);
                }
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (!r.isForMainFrame() || mode == READER || mode == FAILED) return;
                Log.i("Gist", "reader: error " + e.getErrorCode() + " " + e.getDescription());
                failed();
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                finish();       // Android took the browser's memory away. Close the article, not the whole app.
                return true;
            }
        });
    }

    private static WebResourceResponse nothing() {
        return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
    }

    private WebResourceResponse font(String name) {
        try {
            WebResourceResponse r = new WebResourceResponse("font/woff2", null, getAssets().open("fonts/" + name));
            r.setResponseHeaders(java.util.Collections.singletonMap("Access-Control-Allow-Origin", "*"));
            return r;
        } catch (IOException e) {
            return nothing();
        }
    }

    private static boolean sameSite(String a, String b) {
        return a.isEmpty() || b.isEmpty() || root(a).equals(root(b));
    }

    private static String root(String host) {
        String[] p = host.split("[.]");
        return p.length <= 2 ? host : p[p.length - 2] + "." + p[p.length - 1];
    }

    // ---------- buttons ----------
    private void save() {
        try {
            Alerts.save(this, new JSONObject().put("id", url).put("title", title.isEmpty() ? web.getTitle() : title).put("link", url)
                    .put("source", source.isEmpty() ? pageHost : source).put("summary", "").put("img", "").put("published", now()).toString(), null);
            saveBtn.setImageResource(R.drawable.ic_saved);
            Toast.makeText(this, "Saved in Gist", Toast.LENGTH_SHORT).show();
        } catch (JSONException e) {
            Log.w("Gist", e);
        }
    }

    private static String now() {
        java.text.SimpleDateFormat f = new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US);
        f.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
        return f.format(new java.util.Date());
    }

    private void browser(String u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u)));
        } catch (Exception e) {
            Toast.makeText(this, "No browser found", Toast.LENGTH_SHORT).show();
        }
    }

    /** Android asks for a callback only while there is something to go back to, so that its own back animation keeps working */
    private void backGesture() {
        if (Build.VERSION.SDK_INT < 33) return;
        OnBackInvokedDispatcher d = getOnBackInvokedDispatcher();
        if (!trail.isEmpty() && backCallback == null) {
            backCallback = (OnBackInvokedCallback) this::back;
            d.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, (OnBackInvokedCallback) backCallback);
        } else if (trail.isEmpty() && backCallback != null) {
            d.unregisterOnBackInvokedCallback((OnBackInvokedCallback) backCallback);
            backCallback = null;
        }
    }

    @Override
    public void onBackPressed() {
        back();     // Android 12 and older
    }

    // ---------- the screen ----------
    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private ImageButton button(int icon, String label, View.OnClickListener l) {
        ImageButton b = new ImageButton(this);
        b.setImageResource(icon);
        b.setImageTintList(ColorStateList.valueOf(t.ink));
        b.setContentDescription(label);
        if (Build.VERSION.SDK_INT >= 26) b.setTooltipText(label);
        TypedValue ripple = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, ripple, true);
        b.setBackgroundResource(ripple.resourceId);
        b.setOnClickListener(l);
        b.setLayoutParams(new LinearLayout.LayoutParams(dp(48), dp(48)));
        return b;
    }

    private TextView label(float size, int color, Typeface face) {
        TextView v = new TextView(this);
        v.setTextSize(size);
        v.setTextColor(color);
        v.setTypeface(face);
        return v;
    }

    private void build() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(t.paper);
        getWindow().setBackgroundDrawable(new ColorDrawable(t.paper));

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(dp(4), dp(2), dp(4), dp(2));
        top.addView(button(R.drawable.ic_close, "Close", v -> finish()));
        top.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        readerBtn = button(R.drawable.ic_reader, "Reader", v -> toggleReader());
        saveBtn = button(R.drawable.ic_save, "Save", v -> save());
        top.addView(readerBtn);
        top.addView(saveBtn);
        top.addView(button(R.drawable.ic_share, "Share", v -> GistNativePlugin.share(this, title, url)));
        top.addView(button(R.drawable.ic_browser, "Open in browser", v -> browser(url)));

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setProgressTintList(ColorStateList.valueOf(t.accent));
        bar.setProgressBackgroundTintList(ColorStateList.valueOf(t.paper));

        web = new WebView(this);
        setUpWeb();

        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackgroundColor(t.paper);
        c.setPadding(dp(20), dp(18), dp(20), dp(20));
        coverSource = label(14, t.link, Typeface.DEFAULT_BOLD);
        coverTitle = label(27, t.ink, Typeface.create(Typeface.SERIF, Typeface.BOLD));
        coverNote = label(15, t.muted, Typeface.DEFAULT);
        coverTitle.setPadding(0, dp(10), 0, dp(16));
        c.addView(coverSource);
        c.addView(coverTitle);
        c.addView(coverNote);
        c.setOnClickListener(v -> { if (!"Opening".contentEquals(coverNote.getText())) open(url, title, source, article); });
        cover = c;

        FrameLayout stage = new FrameLayout(this);
        stage.addView(web, new FrameLayout.LayoutParams(-1, -1));
        stage.addView(cover, new FrameLayout.LayoutParams(-1, -1));
        root.addView(top, new LinearLayout.LayoutParams(-1, -2));
        root.addView(bar, new LinearLayout.LayoutParams(-1, dp(3)));
        root.addView(stage, new LinearLayout.LayoutParams(-1, 0, 1f));
        setContentView(root);

        root.setOnApplyWindowInsetsListener((v, in) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets x = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(x.left, x.top, x.right, x.bottom);
                return WindowInsets.CONSUMED;
            }
            v.setPadding(0, in.getSystemWindowInsetTop(), 0, in.getSystemWindowInsetBottom());
            return in;
        });
        if (Build.VERSION.SDK_INT >= 30) {
            int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(t.dark() ? 0 : light, light);
        }
    }

    private void showCover(String note) {
        coverSource.setText(source.isEmpty() ? pageHost : source);
        coverTitle.setText(title);
        coverTitle.setVisibility(title.isEmpty() ? View.GONE : View.VISIBLE);
        coverNote.setText(note);
        cover.animate().cancel();
        cover.setAlpha(1);
        cover.setVisibility(View.VISIBLE);
    }

    private void hideCover() {
        if (cover.getVisibility() != View.VISIBLE) return;
        cover.animate().alpha(0).setDuration(140).withEndAction(() -> cover.setVisibility(View.GONE)).start();
    }

    private void readerLook() {
        readerBtn.setImageTintList(ColorStateList.valueOf(readerOn && mode != PAGE ? t.accent : t.muted));
        readerBtn.setContentDescription(readerOn ? "Reader is on" : "Reader is off");
    }

    @Override
    protected void onDestroy() {
        visit++;
        h.removeCallbacksAndMessages(null);
        if (web != null) {
            web.stopLoading();
            web.destroy();
        }
        super.onDestroy();
    }
}
