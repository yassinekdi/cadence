package vta.speechtest;

import android.app.Activity;
import android.os.*;
import android.view.WindowManager;
import android.widget.TextView;
import java.io.*;
import java.nio.*;
import java.nio.file.Files;
import org.json.*;

interface Model {
    void start(String lang) throws Exception;
    /** 20 ms of sound in, the text so far out. */
    String feed(float[] audio) throws Exception;
}

/** Plays the recordings to one speech model at normal speed, and notes when each text appears (see run.sh). */
public class Main extends Activity {
    static final int PIECE = 320;
    TextView view;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        view = new TextView(this);
        view.setTextSize(20);
        view.setPadding(40, 200, 40, 40);
        setContentView(view);
        // Created here and not by adb: the app can't open folders that adb owns.
        for (String d : new String[] {"audio", "tinyasr", "gigaam"}) new File(getExternalFilesDir(null), d).mkdirs();
        String name = getIntent().getStringExtra("model");
        int threads = getIntent().getIntExtra("threads", 2);
        if (name == null) { view.setText("Started from the computer: run.sh"); return; }
        new Thread(() -> {
            File dir = getExternalFilesDir(null), out = new File(dir, "result.json");
            String result;
            try { result = test(dir, name, threads).toString(); }
            catch (Throwable e) {
                StringWriter s = new StringWriter();
                e.printStackTrace(new PrintWriter(s));
                result = "ERROR " + s;
            }
            try {
                File part = new File(dir, "result.part");
                Files.write(part.toPath(), result.getBytes());
                part.renameTo(out);
            } catch (IOException e) { throw new RuntimeException(e); }
            show("Finished: " + name);
        }).start();
    }

    void show(String s) { runOnUiThread(() -> view.setText(s)); }

    JSONObject test(File dir, String name, int threads) throws Exception {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
        int big = Tiny.pin();
        long before = Debug.getPss(), t = System.nanoTime();
        Model model = name.equals("tinyasr") ? new Tiny(new File(dir, "tinyasr"), threads)
                : new Giga(new File(dir, "gigaam"), Integer.parseInt(name.substring(7)), threads);
        double loading = (System.nanoTime() - t) / 1e9;
        model.start("fr");
        for (int i = 0; i < 50; i++) model.feed(new float[PIECE]);   // warm up
        JSONArray clips = new JSONArray(new String(Files.readAllBytes(new File(dir, "clips.json").toPath()))), results = new JSONArray();
        long memory = 0;
        for (int i = 0; i < clips.length(); i++) {
            JSONObject clip = clips.getJSONObject(i);
            show(name + "\n" + (i + 1) + " / " + clips.length() + "\n" + clip.getString("text"));
            results.put(play(model, clip, new File(dir, "audio")));
            memory = Math.max(memory, Debug.getPss());
        }
        return new JSONObject().put("model", name).put("threads", threads).put("big_cores", big).put("device", Build.MODEL)
                .put("loading_s", loading).put("memory_mb", memory / 1024).put("memory_before_mb", before / 1024).put("clips", results);
    }

    JSONObject play(Model model, JSONObject clip, File dir) throws Exception {
        byte[] wav = Files.readAllBytes(new File(dir, clip.getString("id") + ".wav").toPath());
        ShortBuffer sound = ByteBuffer.wrap(wav, 44, wav.length - 44).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
        int pieces = sound.remaining() / PIECE;
        model.start(clip.getString("lang"));
        JSONArray texts = new JSONArray(), costs = new JSONArray();
        String last = "";
        long start = System.nanoTime(), late = 0;
        for (int i = 0; i < pieces; i++) {
            float[] audio = new float[PIECE];
            for (int j = 0; j < PIECE; j++) audio[j] = sound.get() / 32768f;
            long due = start + (i + 1) * 20_000_000L, wait = due - System.nanoTime();
            if (wait > 0) Thread.sleep(wait / 1_000_000, (int) (wait % 1_000_000));
            long t = System.nanoTime();
            String text = model.feed(audio);
            long now = System.nanoTime();
            costs.put((now - t) / 1000);
            late = Math.max(late, now - due);
            if (!text.equals(last)) texts.put(new JSONArray().put((now - start) / 1e9).put(text));
            last = text;
        }
        return new JSONObject().put("id", clip.getString("id")).put("texts", texts).put("costs_us", costs)
                .put("seconds", pieces * 0.02).put("late_ms", late / 1_000_000);
    }
}
