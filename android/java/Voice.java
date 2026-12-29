package app.dispatch.news;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Reads the brief aloud with the phone's own voice, also when the screen is off. */
public class Voice extends Service {
    static final String PLAY = "app.dispatch.news.LISTEN", NEXT = "app.dispatch.news.NEXT", STOP = "app.dispatch.news.STOP";
    private static final int NOTE = 7;
    /** Number of the story being read, "" when silent. The app marks that story on the screen. */
    static volatile String now = "";
    static volatile Runnable changed = () -> { };

    private static final class Part {
        final String story, title, text;
        Part(String story, String title, String text) {
            this.story = story;
            this.title = title;
            this.text = text;
        }
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final List<Part> parts = new ArrayList<>();
    private int at = 0;
    private TextToSpeech tts;
    private boolean ready;
    private AudioManager audio;
    private AudioFocusRequest focus;
    private final AudioManager.OnAudioFocusChangeListener focusLost = f -> { if (f == AudioManager.AUDIOFOCUS_LOSS || f == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) finish("another app needs the sound"); };
    private final BroadcastReceiver unplugged = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
            finish("headphones unplugged");
        }
    };

    /** stories: [{k, title, text}] to read, or empty for the big stories you have not seen */
    static Intent play(Context c, String stories) {
        return new Intent(c, Voice.class).setAction(PLAY).putExtra("stories", stories);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        audio = (AudioManager) getSystemService(AUDIO_SERVICE);
        registerReceiver(unplugged, new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY));
    }

    @Override
    public int onStartCommand(Intent i, int flags, int id) {
        String a = i == null ? STOP : String.valueOf(i.getAction());
        if (PLAY.equals(a)) {
            foreground("Getting the news");
            if (tts != null) tts.stop();
            parts.clear();
            at = 0;
            String given = i.getStringExtra("stories");
            if (given != null && !given.isEmpty()) load(given);
            else Alerts.work(this, "listen", c -> {
                String s = "";
                try {
                    s = unseen(c);
                } finally {
                    String got = s;       // empty when there was no answer: then it says so and stops
                    main.post(() -> load(got));
                }
            }, null);
        } else if (NEXT.equals(a) && tts != null && at + 1 < parts.size()) {
            speakFrom(at + 1);
        } else {
            finish("stopped");
        }
        return START_NOT_STICKY;
    }

    private static String unseen(Context c) throws Exception {
        JSONObject feed = new JSONObject(Net.data("alerts"));
        JSONObject seen = Alerts.json(Alerts.prefs(c).getString("seen", ""));
        JSONArray out = new JSONArray();
        for (JSONObject s : AlertRules.brief(feed, AlertRules.cfg(Alerts.prefs(c).getString("cfg", "")), seen, System.currentTimeMillis())) {
            if (out.length() >= 10) break;
            String label = s.optString("label");
            out.put(new JSONObject().put("k", s.optString("id")).put("title", s.optString("title"))
                    .put("text", (label.isEmpty() ? "" : label + ". ") + s.optString("title") + ". " + s.optString("sum")));
        }
        return out.toString();
    }

    private void load(String json) {
        try {
            JSONArray a = new JSONArray(json.isEmpty() ? "[]" : json);
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.getJSONObject(i);
                parts.add(new Part(o.optString("k"), o.optString("title"), clean(o.optString("text"))));
            }
        } catch (JSONException e) {
            Alerts.log(this, "listen: " + e);
        }
        if (parts.isEmpty()) {
            tell("No new stories to read out");
            return;
        }
        AudioAttributes voice = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
        if (Build.VERSION.SDK_INT >= 26) {
            focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(voice).setOnAudioFocusChangeListener(focusLost).build();
            audio.requestAudioFocus(focus);
        }
        if (tts != null && ready) {
            speakFrom(0);
            return;
        }
        tts = new TextToSpeech(this, status -> main.post(() -> {
            if (status != TextToSpeech.SUCCESS) {
                tell("This phone has no voice for reading aloud");
                return;
            }
            ready = true;
            tts.setAudioAttributes(voice);
            // the headlines are English, whatever the language of the phone
            if (!"en".equals(Locale.getDefault().getLanguage()) || tts.isLanguageAvailable(Locale.getDefault()) < 0) tts.setLanguage(Locale.UK);
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override
                public void onStart(String id) {
                    main.post(() -> reading(Integer.parseInt(id)));
                }

                @Override
                public void onDone(String id) {
                    main.post(() -> { if (Integer.parseInt(id) == parts.size() - 1 && at == parts.size() - 1) finish("read to the end"); });
                }

                @Override
                public void onError(String id) {
                    main.post(() -> finish("voice error"));
                }
            });
            speakFrom(0);
        }));
    }

    /** "gov't" and web leftovers sound odd when read out */
    private static String clean(String s) {
        return s.replaceAll("https?://\\S+", "").replace("gov't", "government").replace("Gov't", "Government").replace("\u2026", ".").replaceAll("\\s+", " ").trim();
    }

    private void speakFrom(int from) {
        at = from;
        int mode = TextToSpeech.QUEUE_FLUSH;
        for (int i = from; i < parts.size(); i++) {
            String text = (i == 0 && parts.size() > 1 ? "Your brief. " + parts.size() + " stories. " : "") + parts.get(i).text;
            tts.speak(text, mode, null, String.valueOf(i));
            tts.playSilentUtterance(650, TextToSpeech.QUEUE_ADD, null);
            mode = TextToSpeech.QUEUE_ADD;
        }
    }

    private void reading(int i) {
        if (i >= parts.size()) return;
        at = i;
        now = parts.get(i).story;
        Alerts.log(this, "listen: story " + (i + 1) + " of " + parts.size());
        foreground(parts.get(i).title);
        changed.run();
    }

    private void foreground(String text) {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel("voice", "Reading aloud", NotificationManager.IMPORTANCE_LOW);
            ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(ch);
        }
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, "voice") : new Notification.Builder(this);
        b.setSmallIcon(R.drawable.ic_note).setColor(GistTheme.load(this).accent).setOngoing(true).setShowWhen(false)
                .setContentTitle(parts.isEmpty() ? "Your brief" : "Your brief, " + (at + 1) + " of " + parts.size()).setContentText(text)
                .setCategory(Notification.CATEGORY_TRANSPORT)
                .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE))
                .addAction(button("Next", NEXT)).addAction(button("Stop", STOP));
        if (Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        if (Build.VERSION.SDK_INT >= 29) startForeground(NOTE, b.build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        else startForeground(NOTE, b.build());
    }

    private Notification.Action button(String label, String action) {
        PendingIntent pi = PendingIntent.getService(this, 0, new Intent(this, Voice.class).setAction(action), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Action.Builder((Icon) null, label, pi).build();
    }

    private void tell(String why) {
        Toast.makeText(this, why, Toast.LENGTH_LONG).show();
        finish(why);
    }

    private void finish(String why) {
        Alerts.log(this, "listen: " + why);
        stopForeground(true);
        stopSelf();
    }

    @Override
    public void onDestroy() {
        unregisterReceiver(unplugged);
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        if (Build.VERSION.SDK_INT >= 26 && focus != null) audio.abandonAudioFocusRequest(focus);
        now = "";
        changed.run();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }
}
