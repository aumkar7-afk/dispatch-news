package app.dispatch.news;

import android.content.Context;
import android.content.Intent;
import android.os.Build;

import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/** The web app reports the colours it is showing. The widget, the article reader and the start screen follow them. */
@CapacitorPlugin(name = "GistTheme")
public class GistThemePlugin extends Plugin {
    @PluginMethod
    public void setColors(PluginCall call) {
        Context c = getContext();
        boolean changed = GistTheme.save(c, call.getData());
        if (changed) {
            c.sendBroadcast(new Intent(c, GistWidgetProvider.class).setAction(GistWidgetProvider.ACTION_RECOLOR));
            startScreen(GistTheme.load(c).paper);
        }
        GistWidgetProvider.preview(c, changed);
        call.resolve();
    }

    /** The screen Android shows while the app starts gets the same background. apply.sh made one style for each background in style.css. */
    private void startScreen(int paper) {
        if (Build.VERSION.SDK_INT < 31) return;
        int style = getContext().getResources().getIdentifier("Start_" + GistTheme.css(paper).substring(1), "style", getContext().getPackageName());
        getActivity().runOnUiThread(() -> {
            if (style != 0) getActivity().getSplashScreen().setSplashScreenTheme(style);
            getBridge().getWebView().setBackgroundColor(paper);
            getActivity().getWindow().getDecorView().setBackgroundColor(paper);
        });
    }
}
