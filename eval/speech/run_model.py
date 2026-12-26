"""Plays the generated voices to one speech model and notes when each text appears:
    eval/speech/run_model.py nemotron-80|nemotron-160|gigaam-160|gigaam-320|tinyasr [clip ids]
Audio arrives in 20 ms pieces, as from a microphone. We don't wait for real: the time of a text is the time at which the
model had heard enough to write it, without computing time, which depends on the machine.
Without clip ids: all clips, results in ~/cadence-models/results/<model>.json. With clip ids: computing time and memory.
Run it with ~/cadence-models/env/bin/python."""
import ctypes, json, resource, sys, time, wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np

HOME = Path.home() / "cadence-models"
THREADS = 2   # about what the Pixel 6a has: 2 big cores
PIECE = 320   # samples: 20 ms
TOLD = False  # "-told" after the model name: it is given the language, for comparison only (D33)

class Nemotron:
    def __init__(self, ms):
        import sherpa_onnx
        d = HOME / f"nemotron-{ms}"
        self.model = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"), encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"), num_threads=THREADS, feature_dim=128)
    def start(self, lang):
        self.stream = self.model.create_stream()
        self.stream.set_option("language", lang if TOLD else "auto")
    def feed(self, audio):
        self.stream.accept_waveform(16000, audio)
        while self.model.is_ready(self.stream):
            self.model.decode_stream(self.stream)
        return self.model.get_result(self.stream)

class GigaAM:
    """The INT4 streaming build. Same steps as modeling_gigaam.py, without PyTorch."""
    def __init__(self, ms):
        import onnxruntime as ort
        d = HOME / "gigaam" / "int4"
        options = ort.SessionOptions()
        options.intra_op_num_threads = THREADS
        self.encoder, self.decoder, self.joint = (ort.InferenceSession(str(d / f"{f}.onnx"), options, providers=["CPUExecutionProvider"])
                                                  for f in ("encoder_step", "decoder_raw", "joint_raw"))
        self.vocab = (d / "vocab_raw.txt").read_text().split("\n")
        self.blank, self.frames = 2026, ms // 40
        self.caches = json.loads((d / "config.json").read_text())["encoder"]["caches"]
        self.outputs = [o.name for o in self.encoder.get_outputs()]
        mel = lambda f: 2595 * np.log10(1 + f / 700)
        points = 700 * (10 ** (np.linspace(mel(0), mel(8000), 66) / 2595) - 1)
        f = np.linspace(0, 8000, 161)[:, None]
        up, down = (f - points[:-2]) / np.diff(points)[:-1], (points[2:] - f) / np.diff(points)[1:]
        self.filters = np.maximum(0, np.minimum(up, down)).astype(np.float32)
        self.window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(320) / 320)).astype(np.float32)
    def start(self, lang):
        self.audio, self.mel, self.valid = np.zeros(0, np.float32), np.zeros((0, 64), np.float32), 0
        self.state = {c["name"]: np.zeros(c["shape"], np.float32) for c in self.caches}
        self.language = np.zeros((1, 32), np.float32)
        self.language[0, {"fr": 7, "en": 2}[lang] if TOLD else 0] = 1   # 0: automatic
        self.h = self.c = np.zeros((1, 1, 320), np.float32)
        self.ids = []
        self.predict(self.blank)
    def predict(self, token):
        self.pred, self.next_h, self.next_c = self.decoder.run(None, {"token": np.array([[token]]), "h": self.h, "c": self.c})
    def feed(self, audio):
        self.audio = np.concatenate([self.audio, audio])
        n = (len(self.audio) - 320) // 160 + 1
        if n > 0:
            frames = np.stack([self.audio[i * 160:i * 160 + 320] for i in range(n)]) * self.window
            power = np.abs(np.fft.rfft(frames)) ** 2
            self.mel = np.concatenate([self.mel, np.log(np.clip(power @ self.filters, 1e-9, 1e9)).astype(np.float32)])
            self.audio = self.audio[n * 160:]
        size = self.frames * 4
        while len(self.mel) >= size:
            step, self.mel = self.mel[:size], self.mel[size:]
            out = dict(zip(self.outputs, self.encoder.run(None, {
                "mel": step[None], "mel_len": np.array([size]), "cache_valid": np.array([self.valid]),
                "language_vector": self.language, **self.state})))
            self.state = {name: out[f"next_{name}"] for name in self.state}
            self.valid = min(32, self.valid + self.frames)
            for frame in range(out["encoded_len"][0]):
                for _ in range(3):
                    logits = self.joint.run(None, {"enc": out["enc_raw"][:, frame:frame + 1], "pred": self.pred})[0]
                    token = int(logits.argmax())
                    if token == self.blank:
                        break
                    self.ids.append(token)
                    self.h, self.c = self.next_h, self.next_c
                    self.predict(token)
        return "".join(self.vocab[i] for i in self.ids).replace("▁", " ").strip()

class TinyASR:
    """One session per language, both fed. Only the right language's text is kept: choosing it is tested apart."""
    def __init__(self):
        lib = self.lib = ctypes.CDLL(str(HOME / "tinyasr-src/target/release/libtinyasr.so"))
        lib.tinyasr_load_file.restype = lib.tinyasr_session_new.restype = ctypes.c_void_p
        lib.tinyasr_session_push.restype = ctypes.c_char_p
        lib.tinyasr_session_push.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        lib.tinyasr_session_new.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                            ctypes.c_char_p, ctypes.c_size_t]
        lib.tinyasr_set_threads.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.tinyasr_session_free.argtypes = lib.tinyasr_chunk_ms.argtypes = [ctypes.c_void_p]
        d, self.err, self.models, self.sessions = HOME / "tinyasr-models/models", ctypes.create_string_buffer(500), {}, {}
        for lang, name in (("fr", "fr-de"), ("en", "en-ru-uk")):
            m = lib.tinyasr_load_file(str(d / f"{name}.tzf").encode(), str(d / "silero_vad.onnx").encode(), self.err, 500)
            assert m, self.err.value
            lib.tinyasr_set_threads(m, THREADS)
            self.models[lang] = m
            print(name, "chunk:", lib.tinyasr_chunk_ms(m), "ms")
    def start(self, lang):
        for s in self.sessions.values():
            self.lib.tinyasr_session_free(s)
        self.lang, self.done, self.open = lang, {"fr": [], "en": []}, {"fr": [], "en": []}
        self.sessions = {l: self.lib.tinyasr_session_new(m, l.encode(), None, 0, 0, self.err, 500) for l, m in self.models.items()}
        assert all(self.sessions.values()), self.err.value
    def feed(self, audio):
        audio = np.ascontiguousarray(audio, np.float32)
        for lang, s in self.sessions.items():
            for e in json.loads(self.lib.tinyasr_session_push(s, audio.ctypes.data, len(audio)) or b"[]"):
                if e["type"] == "commit":
                    self.done[lang] += e["words"]
                    self.open[lang] = []
                elif e["type"] == "partial":
                    self.open[lang] = e["open"] + e["tail"]
        return " ".join(w["text"].strip() for w in self.done[self.lang] + self.open[self.lang])

def play(model, clip):
    with wave.open(str(HOME / "audio" / f"{clip['id']}.wav")) as f:
        audio = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
    model.start(clip["lang"])
    texts, costs = [], []
    for i in range(0, len(audio) - PIECE + 1, PIECE):
        t = time.perf_counter()
        text = model.feed(audio[i:i + PIECE])
        costs.append(time.perf_counter() - t)
        if text != (texts[-1][1] if texts else ""):
            texts.append((round((i + PIECE) / 16000, 3), text))
    return {"id": clip["id"], "texts": texts, "seconds": len(audio) / 16000, "costs": costs}

def load(name):
    global TOLD
    TOLD = name.endswith("-told")
    kind, _, ms = name.removesuffix("-told").partition("-")
    return {"nemotron": Nemotron, "gigaam": GigaAM, "tinyasr": TinyASR}[kind](*([int(ms)] if ms else []))

def start_worker(name):
    global model, THREADS
    THREADS = 1
    model = load(name)

def work(clip):
    return play(model, clip)

if __name__ == "__main__":
    name, *ids = sys.argv[1:]
    clips = [c for c in json.loads((HOME / "audio/clips.json").read_text()) if not ids or c["id"] in ids]
    (HOME / "results").mkdir(exist_ok=True)
    if ids:   # alone, so that computing time and memory mean something
        model = load(name)
        model.start("fr")
        model.feed(np.zeros(16000, np.float32))
        results = [play(model, c) for c in clips]
        for r in results:
            print(r["id"], r["texts"][-1:])
        costs = [c for r in results for c in r["costs"]]
        steps = sorted(c for c in costs if c > max(costs) / 4)
        speed = {"threads": THREADS, "memory_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
                 "computing_share": round(sum(costs) / sum(r["seconds"] for r in results), 3), "step_ms": round(steps[len(steps) // 2] * 1000)}
        print(name, speed)
        (HOME / "results" / f"{name}-speed.json").write_text(json.dumps(speed))
    else:     # all clips at once, for the texts only
        with ProcessPoolExecutor(4 if name.endswith("-told") else 6, initializer=start_worker, initargs=(name,)) as pool:
            results = [{k: v for k, v in r.items() if k != "costs"} for r in pool.map(work, clips)]
        (HOME / "results" / f"{name}.json").write_text(json.dumps(results, ensure_ascii=False))
        print(name, len(results), "clips")
