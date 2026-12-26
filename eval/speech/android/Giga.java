package vta.speechtest;

import ai.onnxruntime.*;
import java.io.File;
import java.nio.*;
import java.nio.file.Files;
import java.util.*;
import org.json.*;

/** GigaAM, INT4 streaming build. Same steps as in run_model.py. */
class Giga implements Model {
    static final int BLANK = 2026, WINDOW = 320, HOP = 160, MELS = 64;
    final OrtEnvironment env = OrtEnvironment.getEnvironment();
    final OrtSession encoder, decoder, joint;
    final List<String> vocab;
    final Map<String, long[]> shapes = new LinkedHashMap<>();
    final int frames;
    final float[][] cos = new float[161][WINDOW], sin = new float[161][WINDOW], filters = new float[MELS][161];

    float[] audio;
    List<float[]> mel;
    int valid;
    Map<String, OnnxTensor> state;
    OrtSession.Result encoded, predicted;   // kept open: their tensors are the next inputs
    OnnxTensor h, c;
    StringBuilder text;

    Giga(File dir, int ms, int threads) throws Exception {
        env.setTelemetry(false);   // everything stays on the phone (D3)
        OrtSession.SessionOptions options = new OrtSession.SessionOptions();
        options.setIntraOpNumThreads(threads);
        encoder = env.createSession(dir + "/encoder_step.onnx", options);
        decoder = env.createSession(dir + "/decoder_raw.onnx", options);
        joint = env.createSession(dir + "/joint_raw.onnx", options);
        vocab = Files.readAllLines(new File(dir, "vocab_raw.txt").toPath());
        frames = ms / 40;
        JSONArray caches = new JSONObject(new String(Files.readAllBytes(new File(dir, "config.json").toPath())))
                .getJSONObject("encoder").getJSONArray("caches");
        for (int i = 0; i < caches.length(); i++) {
            JSONArray s = caches.getJSONObject(i).getJSONArray("shape");
            long[] shape = new long[s.length()];
            for (int j = 0; j < shape.length; j++) shape[j] = s.getLong(j);
            shapes.put(caches.getJSONObject(i).getString("name"), shape);
        }
        double top = 2595 * Math.log10(1 + 8000 / 700.0);
        double[] points = new double[MELS + 2];
        for (int i = 0; i < points.length; i++) points[i] = 700 * (Math.pow(10, top * i / (MELS + 1) / 2595) - 1);
        for (int k = 0; k <= 160; k++) {
            for (int n = 0; n < WINDOW; n++) {
                double w = 0.5 - 0.5 * Math.cos(2 * Math.PI * n / WINDOW);
                cos[k][n] = (float) (w * Math.cos(2 * Math.PI * k * n / WINDOW));
                sin[k][n] = (float) (w * Math.sin(2 * Math.PI * k * n / WINDOW));
            }
            for (int m = 0; m < MELS; m++) {
                double f = k * 50.0;
                filters[m][k] = (float) Math.max(0, Math.min((f - points[m]) / (points[m + 1] - points[m]),
                        (points[m + 2] - f) / (points[m + 2] - points[m + 1])));
            }
        }
    }

    OnnxTensor zeros(long... shape) throws OrtException {
        int n = 1;
        for (long s : shape) n *= (int) s;
        return OnnxTensor.createTensor(env, ByteBuffer.allocateDirect(n * 4).order(ByteOrder.nativeOrder()).asFloatBuffer(), shape);
    }

    public void start(String lang) throws Exception {
        if (encoded != null) encoded.close();
        encoded = null;
        audio = new float[0];
        mel = new ArrayList<>();
        valid = 0;
        text = new StringBuilder();
        state = new LinkedHashMap<>();
        for (Map.Entry<String, long[]> s : shapes.entrySet()) state.put(s.getKey(), zeros(s.getValue()));
        if (predicted != null) predicted.close();
        predicted = null;
        h = zeros(1, 1, 320);
        c = zeros(1, 1, 320);
        predict(BLANK);
    }

    void predict(int token) throws Exception {
        OrtSession.Result before = predicted;
        try (OnnxTensor t = OnnxTensor.createTensor(env, LongBuffer.wrap(new long[] {token}), new long[] {1, 1})) {
            Map<String, OnnxTensor> in = new HashMap<>();
            in.put("token", t);
            in.put("h", before == null ? h : (OnnxTensor) before.get("next_h").get());
            in.put("c", before == null ? c : (OnnxTensor) before.get("next_c").get());
            predicted = decoder.run(in);
        }
        if (before != null) before.close();
    }

    public String feed(float[] piece) throws Exception {
        float[] all = Arrays.copyOf(audio, audio.length + piece.length);
        System.arraycopy(piece, 0, all, audio.length, piece.length);
        int at = 0;
        for (; at + WINDOW <= all.length; at += HOP) mel.add(features(all, at));
        audio = Arrays.copyOfRange(all, at, all.length);
        while (mel.size() >= frames * 4) step();
        return text.toString().replace('▁', ' ').trim();
    }

    float[] features(float[] a, int at) {
        float[] power = new float[161], out = new float[MELS];
        for (int k = 0; k <= 160; k++) {
            float re = 0, im = 0;
            for (int n = 0; n < WINDOW; n++) {
                re += a[at + n] * cos[k][n];
                im += a[at + n] * sin[k][n];
            }
            power[k] = re * re + im * im;
        }
        for (int m = 0; m < MELS; m++) {
            float sum = 0;
            for (int k = 0; k <= 160; k++) sum += power[k] * filters[m][k];
            out[m] = (float) Math.log(Math.min(1e9, Math.max(1e-9, sum)));
        }
        return out;
    }

    void step() throws Exception {
        int size = frames * 4;
        FloatBuffer m = FloatBuffer.allocate(size * MELS);
        for (int i = 0; i < size; i++) m.put(mel.get(i));
        m.flip();
        mel = new ArrayList<>(mel.subList(size, mel.size()));
        float[] language = new float[32];
        language[0] = 1;   // automatic
        Map<String, OnnxTensor> in = new HashMap<>(state);
        in.put("mel", OnnxTensor.createTensor(env, m, new long[] {1, size, MELS}));
        in.put("mel_len", OnnxTensor.createTensor(env, LongBuffer.wrap(new long[] {size}), new long[] {1}));
        in.put("cache_valid", OnnxTensor.createTensor(env, LongBuffer.wrap(new long[] {valid}), new long[] {1}));
        in.put("language_vector", OnnxTensor.createTensor(env, FloatBuffer.wrap(language), new long[] {1, 32}));
        OrtSession.Result out = encoder.run(in);
        for (String k : new String[] {"mel", "mel_len", "cache_valid", "language_vector"}) in.get(k).close();
        if (encoded != null) encoded.close();
        else for (OnnxTensor t : state.values()) t.close();
        encoded = out;
        for (String name : shapes.keySet()) state.put(name, (OnnxTensor) out.get("next_" + name).get());
        valid = Math.min(32, valid + frames);
        int count = (int) ((OnnxTensor) out.get("encoded_len").get()).getLongBuffer().get(0);
        FloatBuffer enc = ((OnnxTensor) out.get("enc_raw").get()).getFloatBuffer();
        for (int f = 0; f < count; f++) {
            float[] one = new float[320];
            enc.position(f * 320);
            enc.get(one);
            for (int s = 0; s < 3; s++) {
                int token = best(one);
                if (token == BLANK) break;
                text.append(vocab.get(token));
                predict(token);
            }
        }
    }

    int best(float[] frame) throws Exception {
        try (OnnxTensor e = OnnxTensor.createTensor(env, FloatBuffer.wrap(frame), new long[] {1, 1, 320});
             OrtSession.Result r = joint.run(Map.of("enc", e, "pred", (OnnxTensor) predicted.get("pred").get()))) {
            FloatBuffer l = ((OnnxTensor) r.get(0)).getFloatBuffer();
            int best = 0;
            for (int i = 1; i < l.remaining(); i++) if (l.get(i) > l.get(best)) best = i;
            return best;
        }
    }
}
