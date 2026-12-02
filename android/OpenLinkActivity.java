package app.dispatch.news;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

public class OpenLinkActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String url = getIntent().getStringExtra("url");
        if (url != null && (url.startsWith("https://") || url.startsWith("http://"))) {
            try {
                Intent v = new Intent(this, ArticleActivity.class);
                v.putExtra("url", url);
                v.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(v);
            } catch (Exception ignored) {
            }
        }
        finish();
    }
}
