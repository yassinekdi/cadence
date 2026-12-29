"""Speech models, fed 20 ms at a time as by the microphone. Each gives events: commit (final words) or partial (can change)."""
import ctypes, json
import numpy as np
from .store import HOME, Problem

PIECE = 320   # samples: 20 ms


class TinyASR:
    FILES = {"fr": "fr-de.tzf", "en": "en-ru-uk.tzf"}
    FOLDER = HOME / "tinyasr-models/models"

    def __init__(self, languages, low_cpu=False, beam=0, file=None):
        """file: a model that we trained, in FOLDER, for a version with one language."""
        lib = self.lib = ctypes.CDLL(str(HOME / "tinyasr-src/target/release/libtinyasr.so"))
        lib.tinyasr_load_file.restype = lib.tinyasr_session_new.restype = ctypes.c_void_p
        lib.tinyasr_load_file.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
        lib.tinyasr_session_push.restype = ctypes.c_char_p
        lib.tinyasr_session_push.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        lib.tinyasr_session_new.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                            ctypes.c_char_p, ctypes.c_size_t]
        lib.tinyasr_set_threads.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.tinyasr_session_free.argtypes = [ctypes.c_void_p]
        self.languages, self.low_cpu, self.beam = languages, low_cpu, beam
        self.err, self.models, self.sessions = ctypes.create_string_buffer(500), [], []
        for path in self.files(languages, file)[1:]:
            m = lib.tinyasr_load_file(str(path).encode(), str(self.FOLDER / "silero_vad.onnx").encode(), self.err, 500)
            if not m:
                raise Problem(f"TinyASR did not load: {self.err.value.decode()}")
            lib.tinyasr_set_threads(m, 1)
            self.models.append(m)

    @classmethod
    def files(cls, languages, file=None):
        if file and len(languages) != 1:
            raise Problem("file = ... is one model: it needs one language")
        return [cls.FOLDER / f for f in ("silero_vad.onnx", *([file] if file else (cls.FILES[l] for l in languages)))]

    def start(self):
        for s in self.sessions:
            self.lib.tinyasr_session_free(s)
        self.sessions = [self.lib.tinyasr_session_new(m, l.encode(), None, self.beam, int(self.low_cpu), self.err, 500)
                         for m, l in zip(self.models, self.languages)]
        if not all(self.sessions):
            raise Problem(f"TinyASR did not start: {self.err.value.decode()}")

    def feed(self, audio):
        audio = np.ascontiguousarray(audio, np.float32)
        for i, s in enumerate(self.sessions):
            for e in json.loads(self.lib.tinyasr_session_push(s, audio.ctypes.data, len(audio)) or b"[]"):
                if e["type"] in ("commit", "partial"):
                    words = e["words"] if e["type"] == "commit" else e["open"] + e["tail"]
                    yield {"language": i, "type": e["type"], "words": [{k: w[k] for k in ("text", "start", "end")} for w in words]}


class Growing:
    """Words for a model that only adds to its text: the last word can still grow, until a new one starts or nothing comes for a while."""
    WAIT = 32   # pieces: 0.64 s

    def __init__(self):
        self.text, self.sent, self.word, self.piece, self.changed = "", 0, None, 0, 0

    def update(self, text):
        self.piece += 1
        now = round(self.piece * PIECE / 16000, 2)
        event = lambda kind, words: {"language": 0, "type": kind, "words": words}
        if text != self.text:
            self.text, self.changed = text, self.piece
            *full, last = text.split()[self.sent:] or [""]
            times = lambda w, i: {"text": w, "start": self.word if i == 0 and self.word is not None else now, "end": now}
            if full:
                yield event("commit", [times(w, i) for i, w in enumerate(full)])
                self.sent += len(full)
                self.word = None
            if last:
                self.word = now if self.word is None else self.word
                yield event("partial", [{"text": last, "start": self.word, "end": now}])
        elif self.word is not None and self.piece - self.changed == self.WAIT:
            yield event("commit", [{"text": self.text.split()[-1], "start": self.word, "end": now}])
            self.sent += 1
            self.word = None


class GigaAM:
    """One model for every language. The INT4 streaming build, same steps as its modeling_gigaam.py, without PyTorch.
    punctuation: its other way of writing, with capitals, full stops and digits."""
    FOLDER = HOME / "gigaam/int4"

    def __init__(self, languages, delay_ms=320, punctuation=False):
        import onnxruntime as ort
        if languages != ["auto"]:
            raise Problem('GigaAM recognizes the language itself: languages = ["auto"]')
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.head = "e2e" if punctuation else "raw"
        self.encoder, self.decoder, self.joint = (ort.InferenceSession(str(self.FOLDER / f"{f}.onnx"), options, providers=["CPUExecutionProvider"])
                                                  for f in ("encoder_step", f"decoder_{self.head}", f"joint_{self.head}"))
        self.vocab = (self.FOLDER / f"vocab_{self.head}.txt").read_text().split("\n")
        self.blank, self.frames = len(self.vocab) - 1, delay_ms // 40
        self.caches = json.loads((self.FOLDER / "config.json").read_text())["encoder"]["caches"]
        self.outputs = [o.name for o in self.encoder.get_outputs()]
        mel = lambda f: 2595 * np.log10(1 + f / 700)
        points = 700 * (10 ** (np.linspace(mel(0), mel(8000), 66) / 2595) - 1)
        f = np.linspace(0, 8000, 161)[:, None]
        up, down = (f - points[:-2]) / np.diff(points)[:-1], (points[2:] - f) / np.diff(points)[1:]
        self.filters = np.maximum(0, np.minimum(up, down)).astype(np.float32)
        self.window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(320) / 320)).astype(np.float32)

    @classmethod
    def files(cls, languages):
        return [p for p in cls.FOLDER.iterdir() if p.name.startswith(("encoder", "decoder", "joint", "vocab", "config"))]

    def start(self):
        self.audio, self.mel, self.valid = np.zeros(0, np.float32), np.zeros((0, 64), np.float32), 0
        self.state = {c["name"]: np.zeros(c["shape"], np.float32) for c in self.caches}
        self.language = np.zeros((1, 32), np.float32)
        self.language[0, 0] = 1   # automatic (D33)
        self.h = self.c = np.zeros((1, 1, 320), np.float32)
        self.ids, self.words = [], Growing()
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
                    logits = self.joint.run(None, {"enc": out[f"enc_{self.head}"][:, frame:frame + 1], "pred": self.pred})[0]
                    token = int(logits.argmax())
                    if token == self.blank:
                        break
                    self.ids.append(token)
                    self.h, self.c = self.next_h, self.next_c
                    self.predict(token)
        yield from self.words.update("".join(self.vocab[i] for i in self.ids).replace("▁", " ").strip())


MODELS = {"tinyasr": TinyASR, "gigaam": GigaAM}


def kind(speech):
    if speech["model"] not in MODELS:
        raise Problem(f"Speech model not supported yet: {speech['model']}. There is: {', '.join(MODELS)}")
    return MODELS[speech["model"]]


def files(speech):
    """The files that decide what this version hears."""
    return kind(speech).files(speech["languages"], *([speech["file"]] if speech.get("file") else []))


def load(speech):
    return kind(speech)(**{k: v for k, v in speech.items() if k != "model"})
