package app.dispatch.news;

import android.content.Context;
import android.content.Intent;

import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/** Lets the Gist web app tell the home screen widget which colours it is showing. */
@CapacitorPlugin(name = "GistTheme")
public class GistThemePlugin extends Plugin {
    @PluginMethod
    public void setColors(PluginCall call) {
        Context ctx = getContext();
        boolean ok = GistTheme.save(ctx, call.getString("paper", ""), call.getString("ink", ""), call.getString("muted", ""),
                call.getString("rail", ""), call.getString("accent", ""), call.getString("accentInk", ""));
        if (ok) {
            Intent i = new Intent(ctx, GistWidgetProvider.class);
            i.setAction(GistWidgetProvider.ACTION_RECOLOR);
            ctx.sendBroadcast(i);
        }
        call.resolve();
    }
}
