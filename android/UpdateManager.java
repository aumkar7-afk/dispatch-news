package app.dispatch.news;

import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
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
    private static final int JOB = 9001;
    private static final long EVERY_MS = 6L * 60 * 60 * 1000;
    private static volatile boolean running = false;
    static volatile boolean visible = false;

    /** Called each time the app comes to the front. Updates themselves wait until the phone is idle. */
    static void onResume(final Context app) {
        visible = true;
        try {
            JobScheduler js = (JobScheduler) app.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js.getPendingJob(JOB) == null) {
                int r = js.schedule(new JobInfo.Builder(JOB, new ComponentName(app, UpdateJob.class))
                        .setPeriodic(EVERY_MS)
                        .setRequiresDeviceIdle(true)
                        .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                        .build());
                log(app, "update job scheduled: " + r);
            }
        } catch (Exception e) {
            log(app, "could not schedule: " + e);
        }
        // Android wanted a tap during an idle install: ask once, now that the app is open
        SharedPreferences p = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (p.getBoolean("ask", false)) {
            p.edit().putBoolean("ask", false).apply();
            new Thread(() -> run(app), "gist-update").start();
        }
    }

    static void askLater(Context ctx) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("ask", true).apply();
    }

    static void run(Context app) {
        if (running) return;
        running = true;
        try {
            check(app);
        } catch (Exception e) {
            log(app, "check failed: " + e);
        } finally {
            running = false;
        }
    }

    private static void check(Context ctx) throws Exception {
        long mine = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).getLongVersionCode();
        JSONObject rel = new JSONObject(get(RELEASE_API));
        Matcher m = Pattern.compile("build (\\d+)").matcher(rel.optString("name", ""));
        if (!m.find()) {
            log(ctx, "release has no build number");
            return;
        }
        long latest = Long.parseLong(m.group(1));
        log(ctx, "installed " + mine + ", latest " + latest);
        if (latest <= mine) return;
        if (!ctx.getPackageManager().canRequestPackageInstalls()) {
            log(ctx, "blocked: Android does not let Gist install apps (toggle is off, or Advanced Protection)");
            return;
        }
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
            FileOutputStream o = new FileOutputStream(f, f.length() < 65536);
            o.write((new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date()) + " " + msg + "\n").getBytes("UTF-8"));
            o.close();
        } catch (Exception ignored) { }
    }
}
