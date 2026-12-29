package app.dispatch.news;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Base64;

import org.json.JSONObject;

/**
 * For checking the app over a cable. Only Android itself and adb may call it (the DUMP permission in the manifest).
 *   adb shell am broadcast -n app.dispatch.news/.DebugReceiver -a log
 *   ... -a test            shows the biggest story as an alert, like the button in Settings
 *   ... -a look            looks for alerts right now, also at night
 *   ... -a feed --es json (base64)   the same with a made-up feed
 *   ... -a forget          forgets what was alerted before and takes the alerts away
 */
public class DebugReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent i) {
        PendingResult r = goAsync();
        String what = String.valueOf(i.getAction());
        Alerts.work(ctx, "debug " + what, c -> {
            if ("forget".equals(what)) {
                Alerts.prefs(c).edit().remove("mem").remove("seen").remove("ok").commit();
                ((NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE)).cancelAll();
            }
            if ("test".equals(what)) Alerts.test(c);
            if ("look".equals(what)) Alerts.look(c, "debug", null, true);
            if ("feed".equals(what)) Alerts.look(c, "feed", new JSONObject(new String(Base64.decode(i.getStringExtra("json"), Base64.DEFAULT), "UTF-8")), true);
            long next = Alerts.prefs(c).getLong("next", 0);
            r.setResultData("build " + c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionCode + ", alerts " + (Notes.allowed(c) ? "allowed" : "blocked")
                    + ", next look " + (next == 0 ? "never" : "in " + (next - System.currentTimeMillis()) / 60000 + " min") + ", settings " + Alerts.prefs(c).getString("cfg", "default")
                    + "\n" + Alerts.prefs(c).getString("log", "") + "--- updates\n" + UpdateManager.readLog(c));
        }, r::finish);
    }
}
