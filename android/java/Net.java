package app.dispatch.news;

import android.os.SystemClock;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.SocketException;
import java.net.URL;
import java.net.UnknownHostException;

/** Small downloads and files. */
final class Net {
    private static final String DATA = "__APP_URL__data/";

    private Net() { }

    /** One of the files the update job publishes, for example "alerts" */
    static String data(String name) throws IOException {
        for (int wait = 500; ; wait += 500) {
            try {
                // the number changes every minute, so no server on the way can answer with an old copy
                return new String(bytes(DATA + name + ".json?t=" + System.currentTimeMillis() / 60000, 4_000_000, 8000), "UTF-8");
            } catch (UnknownHostException | SocketException e) {
                // An alarm that rings in deep sleep gets ten seconds of network, but the network needs a moment to notice
                if (wait > 2000) throw e;
                SystemClock.sleep(wait);
            }
        }
    }

    static byte[] bytes(String url, int max, int timeoutMs) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(timeoutMs);
        c.setReadTimeout(timeoutMs);
        c.setUseCaches(false);
        try (InputStream in = c.getInputStream()) {
            return all(in, max);
        }
    }

    static byte[] all(InputStream in, int max) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
            if (out.size() > max) throw new IOException("too big");
        }
        return out.toByteArray();
    }

    static String read(File f) {
        try (InputStream in = new FileInputStream(f)) {
            return new String(all(in, 8_000_000), "UTF-8");
        } catch (IOException e) {
            return "";
        }
    }

    /** Writes the file in one step, so nobody can read half of it */
    static void write(File f, String text) throws IOException {
        File tmp = new File(f.getPath() + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(text.getBytes("UTF-8"));
        }
        if (!tmp.renameTo(f)) throw new IOException("could not replace " + f.getName());
    }
}
