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
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Build;
import android.os.Bundle;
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

/**
 * Reads the brief aloud with the phone's own voice, also when the screen is off. Android shows it as a player, so the
 * buttons on the lock screen and on headphones work: pause, next, previous.
 */
public class Voice extends Service {
    static final String PLAY = "app.dispatch.news.LISTEN", PAUSE = "app.dispatch.news.PAUSE", NEXT = "app.dispatch.news.NEXT", STOP = "app.dispatch.news.STOP";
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

    private static final AudioAttributes SPEECH = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final List<Part> parts = new ArrayList<>();
    private int at = 0;
    private TextToSpeech tts;
    private MediaSession session;
    private boolean ready, paused, gone;
    private boolean goOn;      // something else needs the sound for a moment only
    private AudioManager audio;
    private AudioFocusRequest focus;
    private AudioTrack silence;
    private final Runnable endSilence = () -> silence.stop();
    private final Runnable giveUp = () -> finish("paused for a quarter of an hour");
    private final AudioManager.OnAudioFocusChangeListener focusChanged = f -> {
        if (f == AudioManager.AUDIOFOCUS_GAIN) {
            if (goOn) resume();
        } else if (f == AudioManager.AUDIOFOCUS_LOSS || f == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) {
            boolean wasReading = !paused;
            pause("another app needs the sound");
            goOn = wasReading && f == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT;
        }
    };
    private final BroadcastReceiver unplugged = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
            pause("headphones unplugged");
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
        session = new MediaSession(this, "Gist");
        session.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { resume(); }
            @Override public void onPause() { pause("pause button"); }
            @Override public void onSkipToNext() { skip(1); }
            @Override public void onSkipToPrevious() { skip(-1); }
            @Override public void onStop() { finish("stopped"); }
            @Override public void onCustomAction(String action, Bundle extras) { finish("stopped"); }
        }, main);
    }

    @Override
    public int onStartCommand(Intent i, int flags, int id) {
        String a = i == null ? STOP : String.valueOf(i.getAction());
        if (PLAY.equals(a)) {
            if (tts != null) tts.stop();
            parts.clear();
            at = 0;
            paused = goOn = false;
            show("Getting the news");
            String given = i.getStringExtra("stories");
            if (given != null && !given.isEmpty()) {
                load(given);
            } else {
                ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).cancel("brief", 1);     // the alert whose button you tapped
                Alerts.work(this, "listen", c -> {
                    String s = "";
                    try {
                        s = unseen(c);
                    } finally {
                        String got = s;       // empty when there was no answer: then it says so and stops
                        main.post(() -> load(got));
                    }
                }, null);
            }
        } else if (PAUSE.equals(a)) {
            if (paused) resume();
            else pause("pause button");
        } else if (NEXT.equals(a)) {
            skip(1);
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
        if (gone) return;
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
        if (tts != null && ready) {
            speakFrom(0, true);
            return;
        }
        tts = new TextToSpeech(this, status -> main.post(() -> {
            if (status != TextToSpeech.SUCCESS) {
                tell("This phone has no voice for reading aloud");
                return;
            }
            ready = true;
            tts.setAudioAttributes(SPEECH);
            // the headlines are English, whatever the language of the phone
            if (!"en".equals(Locale.getDefault().getLanguage()) || tts.isLanguageAvailable(Locale.getDefault()) < 0) tts.setLanguage(Locale.UK);
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override
                public void onStart(String id) {
                    main.post(() -> reading(Integer.parseInt(id)));
                }

                @Override
                public void onDone(String id) {
                    main.post(() -> { if (Integer.parseInt(id) == parts.size() - 1 && at == parts.size() - 1 && !paused) finish("read to the end"); });
                }

                @Override
                public void onError(String id) {
                    main.post(() -> finish("voice error"));
                }
            });
            if (!paused) speakFrom(0, true);
        }));
    }

    /** "gov't" and web leftovers sound odd when read out */
    private static String clean(String s) {
        return s.replaceAll("https?://\\S+", "").replace("gov't", "government").replace("Gov't", "Government").replace("\u2026", ".").replaceAll("\\s+", " ").trim();
    }

    private void speakFrom(int from, boolean hello) {
        at = from;
        paused = goOn = false;
        main.removeCallbacks(giveUp);
        askForSound();
        session.setActive(true);
        claimButtons();
        int mode = TextToSpeech.QUEUE_FLUSH;
        for (int i = from; i < parts.size(); i++) {
            String text = (hello && i == from && parts.size() > 1 ? "Your brief. " + parts.size() + " stories. " : "") + parts.get(i).text;
            tts.speak(text, mode, null, String.valueOf(i));
            tts.playSilentUtterance(650, TextToSpeech.QUEUE_ADD, null);
            mode = TextToSpeech.QUEUE_ADD;
        }
    }

    private void askForSound() {
        if (Build.VERSION.SDK_INT < 26) return;
        if (focus == null) focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(SPEECH).setOnAudioFocusChangeListener(focusChanged, main).build();
        audio.requestAudioFocus(focus);
    }

    /**
     * Android gives the buttons of headphones to the app that made a sound last. The voice is an app of its own, so Gist
     * itself has to play something to get them: a quarter of a second of silence.
     */
    private void claimButtons() {
        try {
            if (silence == null) {
                short[] nothing = new short[4000];
                AudioFormat f = new AudioFormat.Builder().setSampleRate(16000).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build();
                silence = new AudioTrack(SPEECH, f, nothing.length * 2, AudioTrack.MODE_STATIC, AudioManager.AUDIO_SESSION_ID_GENERATE);
                silence.write(nothing, 0, nothing.length);
            } else {
                silence.stop();
                silence.reloadStaticData();
            }
            silence.play();
            main.removeCallbacks(endSilence);
            main.postDelayed(endSilence, 600);
        } catch (RuntimeException e) {
            Alerts.log(this, "listen: no buttons on headphones, " + e);
        }
    }

    private void reading(int i) {
        if (i >= parts.size() || paused) return;
        at = i;
        now = parts.get(i).story;
        Alerts.log(this, "listen: story " + (i + 1) + " of " + parts.size());
        show(parts.get(i).title);
        changed.run();
    }

    // ---------- the buttons ----------
    private void pause(String why) {
        if (paused || !ready || parts.isEmpty()) return;
        paused = true;
        goOn = false;
        tts.stop();
        Alerts.log(this, "listen: paused, " + why);
        show(parts.get(at).title);
        main.postDelayed(giveUp, 15 * AlertRules.MIN);
    }

    /** Starts again at the beginning of the story, a phone voice cannot go on in the middle */
    private void resume() {
        if (paused && ready && !parts.isEmpty()) speakFrom(at, false);
    }

    private void skip(int by) {
        if (!ready || parts.isEmpty()) return;
        if (at + by >= parts.size()) finish("read to the end");
        else speakFrom(Math.max(0, at + by), false);
    }

    /** The player in the notifications and on the lock screen */
    private void show(String title) {
        boolean player = !parts.isEmpty() && ready;
        String count = parts.isEmpty() ? "Your brief" : "Your brief, " + (at + 1) + " of " + parts.size();
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel("voice", "Reading aloud", NotificationManager.IMPORTANCE_LOW);
            ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(ch);
        }
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, "voice") : new Notification.Builder(this);
        b.setSmallIcon(R.drawable.ic_note).setColor(GistTheme.load(this).accent).setOngoing(true).setShowWhen(false).setVisibility(Notification.VISIBILITY_PUBLIC)
                .setContentTitle(player ? title : count).setContentText(player ? count : title)
                .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE));
        if (player) {
            session.setMetadata(new MediaMetadata.Builder().putString(MediaMetadata.METADATA_KEY_TITLE, title).putString(MediaMetadata.METADATA_KEY_ARTIST, count).build());
            session.setPlaybackState(new PlaybackState.Builder()
                    .setActions(PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_SKIP_TO_NEXT
                            | PlaybackState.ACTION_SKIP_TO_PREVIOUS | PlaybackState.ACTION_STOP)
                    .addCustomAction("stop", "Stop", R.drawable.ic_close)
                    .setState(paused ? PlaybackState.STATE_PAUSED : PlaybackState.STATE_PLAYING, PlaybackState.PLAYBACK_POSITION_UNKNOWN, paused ? 0 : 1).build());
            // Android 12 and older take the buttons from here
            b.addAction(button(paused ? android.R.drawable.ic_media_play : android.R.drawable.ic_media_pause, paused ? "Go on" : "Pause", PAUSE))
                    .addAction(button(android.R.drawable.ic_media_next, "Next", NEXT)).addAction(button(R.drawable.ic_close, "Stop", STOP))
                    .setStyle(new Notification.MediaStyle().setMediaSession(session.getSessionToken()).setShowActionsInCompactView(0, 1, 2));
        } else {
            b.addAction(button(R.drawable.ic_close, "Stop", STOP));
        }
        if (Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        if (Build.VERSION.SDK_INT >= 29) startForeground(NOTE, b.build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        else startForeground(NOTE, b.build());
    }

    private Notification.Action button(int icon, String label, String action) {
        PendingIntent pi = PendingIntent.getService(this, 0, new Intent(this, Voice.class).setAction(action), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Action.Builder(Icon.createWithResource(this, icon), label, pi).build();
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
        gone = true;
        unregisterReceiver(unplugged);
        main.removeCallbacksAndMessages(null);
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        if (Build.VERSION.SDK_INT >= 26 && focus != null) audio.abandonAudioFocusRequest(focus);
        if (silence != null) silence.release();
        session.release();
        now = "";
        changed.run();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }
}
