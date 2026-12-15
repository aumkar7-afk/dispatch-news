package app.dispatch.news;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Checks the GitHub release for a newer build of Gist, downloads it and hands it to Android's installer. */
final class UpdateManager {
    private static final String RELEASE_API = "https://api.github.com/repos/__REPO__/releases/tags/apk-latest";
    private static final String PREFS = "gist_update";
    private static final long EVERY_MS = 3L * 60 * 60 * 1000;
    private static volatile boolean running = false;

    static void checkAsync(final Context app, final boolean force) {
        if (running) return;
        SharedPreferences p = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (!force && System.currentTimeMillis() - p.getLong("checked", 0) < EVERY_MS) return;
        running = true;
        new Thread(() -> {
            try {
                check(app);
            } catch (Exception e) {
                log(app, "check failed: " + e);
            } finally {
                running = false;
            }
        }, "gist-update").start();
    }

    private static void check(Context ctx) throws Exception {
        SharedPreferences p = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        long mine = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).getLongVersionCode();
        JSONObject rel = new JSONObject(get(RELEASE_API));
        Matcher m = Pattern.compile("build (\\d+)").matcher(rel.optString("name", ""));
        if (!m.find()) {
            log(ctx, "release has no build number");
            return;
        }
        long latest = Long.parseLong(m.group(1));
        p.edit().putLong("checked", System.currentTimeMillis()).apply();
        log(ctx, "installed " + mine + ", latest " + latest);
        if (latest <= mine) return;
        String url = null;
        JSONArray assets = rel.optJSONArray("assets");
        for (int i = 0; assets != null && i < assets.length(); i++) {
            JSONObject a = assets.getJSONObject(i);
            if ("Gist.apk".equals(a.optString("name"))) url = a.optString("browser_download_url");
        }
        if (url == null) {
            log(ctx, "release has no Gist.apk");
            return;
        }
        File apk = new File(ctx.getCacheDir(), "Gist-update.apk");
        download(url, apk);
        log(ctx, "downloaded " + apk.length() + " bytes, installing build " + latest);
        install(ctx, apk);
    }

    private static String get(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(30000);
        c.setRequestProperty("Accept", "application/vnd.github+json");
        InputStream in = c.getInputStream();
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toString("UTF-8");
    }

    private static void download(String url, File to) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setInstanceFollowRedirects(true);
        c.setConnectTimeout(15000);
        c.setReadTimeout(60000);
        InputStream in = c.getInputStream();
        FileOutputStream out = new FileOutputStream(to);
        byte[] buf = new byte[65536];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        out.close();
        in.close();
    }

    private static void install(Context ctx, File apk) throws Exception {
        PackageInstaller pi = ctx.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        sp.setAppPackageName(ctx.getPackageName());
        if (Build.VERSION.SDK_INT >= 31) sp.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = pi.createSession(sp);
        PackageInstaller.Session s = pi.openSession(id);
        try (InputStream in = new FileInputStream(apk); OutputStream out = s.openWrite("gist", 0, apk.length())) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            s.fsync(out);
        }
        Intent i = new Intent(ctx, InstallReceiver.class);
        i.setAction("app.dispatch.news.INSTALL_RESULT");
        PendingIntent pend = PendingIntent.getBroadcast(ctx, id, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
        s.commit(pend.getIntentSender());
        s.close();
    }

    static void log(Context ctx, String msg) {
        try {
            File f = new File(ctx.getFilesDir(), "update.log");
            FileOutputStream o = new FileOutputStream(f, true);
            o.write((new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date()) + " " + msg + "\n").getBytes("UTF-8"));
            o.close();
        } catch (Exception ignored) { }
    }
}
