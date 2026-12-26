package vta.speechtest;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;

/** TinyASR: one session per language, both fed. Same steps as in run_model.py. */
class Tiny implements Model {
    static { System.loadLibrary("tiny"); }
    static native int pin();
    static native long load(String model, String vad, int threads);
    static native long open(long models, String lang);
    static native byte[] push(long session, float[] audio);
    static native void close(long session);

    static final String[] LANGS = {"fr", "en"};
    final long[] models = new long[2], sessions = new long[2];
    final StringBuilder[] done = new StringBuilder[2];
    final String[] open = new String[2];
    int kept;

    Tiny(File dir, int threads) {
        models[0] = load(dir + "/fr-de.tzf", dir + "/silero_vad.onnx", threads);
        models[1] = load(dir + "/en-ru-uk.tzf", dir + "/silero_vad.onnx", threads);
    }

    public void start(String lang) {
        for (int i = 0; i < 2; i++) {
            if (sessions[i] != 0) close(sessions[i]);
            sessions[i] = open(models[i], LANGS[i]);
            done[i] = new StringBuilder();
            open[i] = "";
        }
        kept = lang.equals("fr") ? 0 : 1;
    }

    public String feed(float[] audio) throws Exception {
        for (int i = 0; i < 2; i++) {
            JSONArray events = new JSONArray(new String(push(sessions[i], audio), StandardCharsets.UTF_8));
            for (int e = 0; e < events.length(); e++) {
                JSONObject event = events.getJSONObject(e);
                if (event.getString("type").equals("commit")) {
                    done[i].append(text(event.getJSONArray("words")));
                    open[i] = "";
                } else if (event.getString("type").equals("partial")) {
                    open[i] = text(event.getJSONArray("open")) + text(event.getJSONArray("tail"));
                }
            }
        }
        return (done[kept] + open[kept]).trim();
    }

    static String text(JSONArray words) throws JSONException {
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < words.length(); i++) s.append(words.getJSONObject(i).getString("text").trim()).append(' ');
        return s.toString();
    }
}
