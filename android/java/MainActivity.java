package app.dispatch.news;

import android.os.Bundle;

import androidx.activity.OnBackPressedCallback;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    private final OnBackPressedCallback back = new OnBackPressedCallback(false) {
        @Override
        public void handleOnBackPressed() {
            getBridge().triggerWindowJSEvent("gistback");
        }
    };

    @Override
    public void onCreate(Bundle saved) {
        registerPlugin(GistThemePlugin.class);
        registerPlugin(GistNativePlugin.class);
        super.onCreate(saved);
        // the colour of the page, so nothing flashes white before it is drawn
        int paper = GistTheme.load(this).paper;
        getWindow().getDecorView().setBackgroundColor(paper);
        if (getBridge() != null && getBridge().getWebView() != null) getBridge().getWebView().setBackgroundColor(paper);
        getOnBackPressedDispatcher().addCallback(this, back);
        Blocker.warm(this);
    }

    /** While this is on, the back gesture closes something in the page (Settings, search, another tab) instead of leaving the app */
    void pageHandlesBack(boolean on) {
        runOnUiThread(() -> back.setEnabled(on));
    }

    @Override
    public void onResume() {
        super.onResume();
        UpdateManager.onResume(getApplicationContext());
    }

    @Override
    public void onPause() {
        UpdateManager.visible = false;
        super.onPause();
    }
}
