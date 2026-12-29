package app.dispatch.news;

import android.Manifest;
import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** What the web app can ask of the phone: alerts, the article reader, sharing, the back gesture. */
@CapacitorPlugin(name = "GistNative", permissions = @Permission(alias = "notes", strings = {Manifest.permission.POST_NOTIFICATIONS}))
public class GistNativePlugin extends Plugin {
    static final String VIEW = "gist_view", WHAT = "gist_what";
    private String view = "", what = "";

    @Override
    public void load() {
        Notes.channels(getContext());
        Voice.changed = () -> getBridge().triggerWindowJSEvent("gistvoice");
    }

    @Override
    protected void handleOnDestroy() {
        Voice.changed = () -> { };
    }

    // ---------- opened from an alert or the widget ----------
    @Override
    protected void handleOnNewIntent(Intent i) {
        super.handleOnNewIntent(i);
        String v = i.getStringExtra(VIEW);
        if (v == null || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
        view = v;
        what = String.valueOf(i.getStringExtra(WHAT));
        i.removeExtra(VIEW);
        getBridge().triggerWindowJSEvent("gistlaunch");
    }

    /** What the alert asked for, and the stories saved from alerts. Each is handed over once. */
    @PluginMethod
    public void launch(PluginCall call) {
        JSObject out = new JSObject().put("view", view).put("story", what);
        view = what = "";
        Alerts.work(getContext(), "launch", c -> call.resolve(out.put("saves", Alerts.takeSaves(c))), null);
    }

    // ---------- permission ----------
    private String permission() {
        if (Notes.allowed(getContext())) return "granted";
        return Build.VERSION.SDK_INT >= 33 && getPermissionState("notes") != PermissionState.DENIED
                && getPermissionState("notes") != PermissionState.GRANTED ? "prompt" : "denied";
    }

    @PluginMethod
    public void state(PluginCall call) throws Exception {
        Context c = getContext();
        PowerManager power = (PowerManager) c.getSystemService(Context.POWER_SERVICE);
        call.resolve(new JSObject().put("build", c.getPackageManager().getPackageInfo(c.getPackageName(), 0).getLongVersionCode())
                .put("perm", permission()).put("last", Alerts.prefs(c).getLong("ok", 0)).put("log", Alerts.prefs(c).getString("log", ""))
                .put("late", Alerts.delays(Alerts.prefs(c), System.currentTimeMillis()).length())
                .put("free", power.isIgnoringBatteryOptimizations(c.getPackageName())));
    }

    /** Android asks whether Gist may also work while the phone saves power. Then no look for alerts is held back. */
    @PluginMethod
    public void background(PluginCall call) {
        getActivity().startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.fromParts("package", getContext().getPackageName(), null)));
        call.resolve();
    }

    /** settings: the reader tapped the button, so when Android will not show its question again, open Android's settings instead */
    @PluginMethod
    public void ask(PluginCall call) {
        if ("prompt".equals(permission())) requestPermissionForAlias("notes", call, "answered");
        else answer(call);
    }

    @PermissionCallback
    private void answered(PluginCall call) {
        answer(call);
    }

    private void answer(PluginCall call) {
        String p = permission();
        if ("granted".equals(p)) Alerts.look(getContext(), "allowed", null);
        else if ("denied".equals(p) && Boolean.TRUE.equals(call.getBoolean("settings", false))) openSettings();
        call.resolve(new JSObject().put("perm", p));
    }

    private void openSettings() {
        Context c = getContext();
        Intent i = Build.VERSION.SDK_INT >= 26 ? new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, c.getPackageName())
                : new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", c.getPackageName(), null));
        getActivity().startActivity(i);
    }

    @PluginMethod
    public void openSettings(PluginCall call) {
        openSettings();
        call.resolve();
    }

    // ---------- alerts ----------
    @PluginMethod
    public void setAlerts(PluginCall call) {
        Alerts.settings(getContext(), call.getString("cfg", "{}"));
        call.resolve();
    }

    @PluginMethod
    public void seen(PluginCall call) throws JSONException {
        List<String> ids = new ArrayList<>();
        JSArray a = call.getArray("ids", new JSArray());
        for (int i = 0; i < a.length(); i++) ids.add(a.getString(i));
        Alerts.seen(getContext(), ids);
        call.resolve();
    }

    /** Shows the biggest story right now as an alert, so you can see and hear what one is like */
    @PluginMethod
    public void test(PluginCall call) {
        Alerts.work(getContext(), "test", c -> {
            JSONObject top = new JSONObject(Net.data("alerts")).getJSONArray("top").getJSONObject(0);
            Notes.story(c, top, false, "Test alert");
        }, call::resolve);
    }

    // ---------- reading aloud ----------
    /** stories: JSON [{k, title, text}] in the order to read them */
    @PluginMethod
    public void listen(PluginCall call) {
        Intent i = Voice.play(getContext(), call.getString("stories", ""));
        if (Build.VERSION.SDK_INT >= 26) getContext().startForegroundService(i);
        else getContext().startService(i);
        call.resolve();
    }

    @PluginMethod
    public void hush(PluginCall call) {
        getContext().stopService(new Intent(getContext(), Voice.class));
        call.resolve();
    }

    /** story: the one being read right now, or "" */
    @PluginMethod
    public void voice(PluginCall call) {
        call.resolve(new JSObject().put("story", Voice.now));
    }

    // ---------- the phone around the app ----------
    /** Opens an article in the reader */
    @PluginMethod
    public void open(PluginCall call) {
        getActivity().startActivity(new Intent(getContext(), ArticleActivity.class).putExtra("url", call.getString("url", ""))
                .putExtra("title", call.getString("title", "")).putExtra("source", call.getString("source", "")));
        call.resolve();
    }

    @PluginMethod
    public void share(PluginCall call) {
        share(getActivity(), call.getString("title", ""), call.getString("url", ""));
        call.resolve();
    }

    static void share(android.app.Activity a, String title, String url) {
        Intent i = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, title)
                .putExtra(Intent.EXTRA_TEXT, title.isEmpty() ? url : title + "\n" + url);
        a.startActivity(Intent.createChooser(i, null));
    }

    /** on: the page has something to close or go back to, so the back gesture should ask it first */
    @PluginMethod
    public void back(PluginCall call) {
        if (getActivity() instanceof MainActivity) ((MainActivity) getActivity()).pageHandlesBack(Boolean.TRUE.equals(call.getBoolean("on", false)));
        call.resolve();
    }

    @PluginMethod
    public void addWidget(PluginCall call) {
        AppWidgetManager m = AppWidgetManager.getInstance(getContext());
        if (Build.VERSION.SDK_INT >= 26 && m.isRequestPinAppWidgetSupported()) m.requestPinAppWidget(new ComponentName(getContext(), GistWidgetProvider.class), null, null);
        call.resolve();
    }
}
