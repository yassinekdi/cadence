"""Speech models, fed 20 ms at a time as by the microphone. Each gives events: commit (final words) or partial (can change)."""
import ctypes, json
import numpy as np
from .store import HOME, Problem

PIECE = 320   # samples: 20 ms


class TinyASR:
    FILES = {"fr": "fr-de.tzf", "en": "en-ru-uk.tzf"}
    FOLDER = HOME / "tinyasr-models/models"

    def __init__(self, languages, low_cpu=False, beam=0):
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
        for language in languages:
            m = lib.tinyasr_load_file(str(self.FOLDER / self.FILES[language]).encode(), str(self.FOLDER / "silero_vad.onnx").encode(), self.err, 500)
            if not m:
                raise Problem(f"TinyASR did not load: {self.err.value.decode()}")
            lib.tinyasr_set_threads(m, 1)
            self.models.append(m)

    @classmethod
    def files(cls, languages):
        return [cls.FOLDER / f for f in ("silero_vad.onnx", *(cls.FILES[l] for l in languages))]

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


MODELS = {"tinyasr": TinyASR}


def kind(speech):
    if speech["model"] not in MODELS:
        raise Problem(f"Speech model not supported yet: {speech['model']}. There is: {', '.join(MODELS)}")
    return MODELS[speech["model"]]


def load(speech):
    return kind(speech)(**{k: v for k, v in speech.items() if k != "model"})
