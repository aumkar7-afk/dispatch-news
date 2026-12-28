package app.dispatch.news;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.widget.Toast;

/** Woken by the alarm, after a restart or an update of the app, when the clock changes, and by "Save" on an alert. */
public class AlertReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        String a = String.valueOf(intent.getAction());
        PendingResult r = goAsync();
        if (Alerts.SAVE.equals(a)) {
            Alerts.save(ctx, intent.getStringExtra("story"), r::finish);
            ((NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE)).cancel(intent.getStringExtra("tag"), intent.getIntExtra("id", 0));
            Toast.makeText(ctx, "Saved in Gist", Toast.LENGTH_SHORT).show();
        } else {
            Alerts.look(ctx, Alerts.LOOK.equals(a) ? "alarm" : a.substring(a.lastIndexOf('.') + 1), r::finish);
        }
    }
}
