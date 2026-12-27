package vta.speechtest;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.media.*;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.*;

/** The user reads the sentences of my_sentences.txt, one by one. The recordings stay on the phone until run.sh fetches them. */
public class Record extends Activity {
    static final int RATE = 16000, AFTER = RATE;   // 1 s more after "Stop", so that the last word is never cut
    static final int BLUE = 0xFF1A56C4, RED = 0xFFC62828, GRAY = 0xFF5F6368;
    enum State { READY, STARTING, SPEAKING, ENDING }

    final List<String[]> sentences = new ArrayList<>();   // language, text
    int at;
    State state = State.READY;
    String problem = "";
    volatile boolean stop, drop;
    Thread recording;
    MediaPlayer player;
    TextView count, sentence, status;
    Button main, listen, redo, previous;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().setStatusBarColor(Color.WHITE);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        try (BufferedReader r = new BufferedReader(new InputStreamReader(getAssets().open("my_sentences.txt"), "UTF-8"))) {
            for (String line; (line = r.readLine()) != null; )
                if (!line.isEmpty() && !line.startsWith("#")) sentences.add(line.split(" \\| "));
        } catch (IOException e) { throw new RuntimeException(e); }
        dir().mkdirs();
        while (at < sentences.size() && file(at).exists()) at++;   // where the user left off

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(24), dp(24), dp(24), dp(32));
        page.setFitsSystemWindows(true);
        page.setBackgroundColor(Color.WHITE);
        count = text(page, 18, GRAY);
        sentence = text(page, 34, Color.BLACK);
        ((LinearLayout.LayoutParams) sentence.getLayoutParams()).weight = 1;
        sentence.setGravity(Gravity.CENTER);
        status = text(page, 20, GRAY);
        status.setGravity(Gravity.CENTER);
        status.setMinLines(2);
        LinearLayout again = new LinearLayout(this);
        page.addView(again);
        listen = button(again, "Listen", GRAY, v -> play());
        redo = button(again, "Redo", GRAY, v -> record());
        main = button(page, "", BLUE, v -> next());
        main.setTextSize(26);
        main.getLayoutParams().height = dp(96);
        previous = button(page, "Previous sentence", GRAY, v -> { silence(); problem = ""; at--; show(); });
        setContentView(page);
        show();
    }

    TextView text(LinearLayout parent, int size, int color) {
        TextView v = new TextView(this);
        v.setTextSize(size);
        v.setTextColor(color);
        parent.addView(v, new LinearLayout.LayoutParams(-1, -2));
        return v;
    }

    Button button(LinearLayout parent, String label, int color, View.OnClickListener tap) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(20);
        b.setTextColor(Color.WHITE);
        b.setBackgroundTintList(ColorStateList.valueOf(color));
        b.setOnClickListener(tap);
        boolean row = parent.getOrientation() == LinearLayout.HORIZONTAL;
        parent.addView(b, new LinearLayout.LayoutParams(row ? 0 : -1, dp(64), row ? 1 : 0));
        return b;
    }

    int dp(int x) { return Math.round(x * getResources().getDisplayMetrics().density); }
    File dir() { return new File(getExternalFilesDir(null), "user"); }
    File file(int i) { return new File(dir(), String.format(Locale.ROOT, "%02d-%s-user.wav", i, sentences.get(i)[0])); }

    void show() {
        boolean end = at == sentences.size(), idle = state == State.READY, done = !end && file(at).exists();
        count.setText(end ? "" : (at + 1) + " / " + sentences.size() + (sentences.get(at)[0].equals("fr") ? "  ·  French" : "  ·  English"));
        sentence.setText(end ? "All " + sentences.size() + " sentences are recorded. Thank you!" : sentences.get(at)[1]);
        status.setTextColor(state == State.SPEAKING || !problem.isEmpty() ? RED : GRAY);
        status.setText(!problem.isEmpty() ? problem
                : state == State.STARTING ? "Wait…"
                : state == State.SPEAKING ? "Speak now, then tap Stop"
                : state == State.ENDING ? "Saving…"
                : end ? "You can close the app and plug the phone into the computer."
                : done ? "Recorded"
                : sentences.get(at)[1].contains("…") ? "Tap Record, then read the sentence.\n… means: pause for one second"
                : "Tap Record, then read the sentence");
        main.setVisibility(end ? View.INVISIBLE : View.VISIBLE);
        main.setText(!idle ? "Stop" : done ? "Next" : "Record");
        main.setBackgroundTintList(ColorStateList.valueOf(!idle ? RED : BLUE));
        main.setEnabled(idle || state == State.SPEAKING);
        main.setAlpha(main.isEnabled() ? 1 : .4f);
        for (Button b : new Button[] {listen, redo}) b.setVisibility(idle && done ? View.VISIBLE : View.INVISIBLE);
        previous.setVisibility(idle && at > 0 ? View.VISIBLE : View.INVISIBLE);
    }

    void next() {
        if (state == State.SPEAKING) {
            stop = true;
            state = State.ENDING;
        } else if (file(at).exists()) {
            silence();
            problem = "";
            at++;
        } else {
            record();
            return;
        }
        show();
    }

    void record() {
        silence();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, 1);
            return;
        }
        problem = "";
        stop = drop = false;
        state = State.STARTING;
        show();
        File out = file(at);
        recording = new Thread(() -> {
            String result;
            try { result = capture(out); }
            catch (Exception e) { result = "Not recorded: " + e.getMessage(); }
            String said = result;
            runOnUiThread(() -> { state = State.READY; problem = said; show(); });
        });
        recording.start();
    }

    /** Returns what went wrong, or nothing. An earlier recording is replaced only by a good one. */
    String capture(File out) throws IOException {
        AudioRecord mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, RATE * 2);
        ByteArrayOutputStream sound = new ByteArrayOutputStream();
        int loudest = 0;
        try {
            if (mic.getState() != AudioRecord.STATE_INITIALIZED) return "The microphone is not available. Try again";
            mic.startRecording();
            byte[] piece = new byte[640];   // 20 ms
            boolean on = false;
            for (int left = AFTER * 2; left > 0 && !drop; ) {
                int n = mic.read(piece, 0, piece.length);
                if (n <= 0) return "The microphone stopped. Try again";
                sound.write(piece, 0, n);
                ShortBuffer s = ByteBuffer.wrap(piece, 0, n).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
                while (s.hasRemaining()) loudest = Math.max(loudest, Math.abs(s.get()));
                if (!on) {   // sound really arrives: only now ask the user to speak
                    on = true;
                    runOnUiThread(() -> { if (state == State.STARTING) { state = State.SPEAKING; show(); } });
                }
                if (stop) left -= n;
            }
        } finally { mic.release(); }
        if (drop) return "Recording stopped because you left the app. Try again";
        if (loudest < 300) return "Nothing was heard. Try again, a little closer to the phone";
        ByteBuffer head = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
        head.put("RIFF".getBytes()).putInt(36 + sound.size()).put("WAVEfmt ".getBytes()).putInt(16).putShort((short) 1).putShort((short) 1)
                .putInt(RATE).putInt(RATE * 2).putShort((short) 2).putShort((short) 16).put("data".getBytes()).putInt(sound.size());
        File part = new File(out + ".part");
        try (FileOutputStream f = new FileOutputStream(part)) {
            f.write(head.array());
            sound.writeTo(f);
        }
        Files.move(part.toPath(), out.toPath(), StandardCopyOption.REPLACE_EXISTING);
        return "";
    }

    void play() {
        silence();
        player = MediaPlayer.create(this, Uri.fromFile(file(at)));
        if (player == null) { problem = "This recording can't be played. Tap Redo"; show(); return; }
        player.start();
    }

    void silence() {
        if (player != null) player.release();
        player = null;
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (results.length == 0) return;
        if (results[0] == PackageManager.PERMISSION_GRANTED) { record(); return; }
        problem = "The app needs the microphone. Tap Record to allow it";
        show();
        if (!shouldShowRequestPermissionRationale(names[0]))   // Android no longer asks: open the app's settings
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
    }

    @Override protected void onStop() {
        super.onStop();
        drop = state != State.READY;   // the microphone is cut when the app is not visible
        silence();
    }
}
