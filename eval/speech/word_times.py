"""When each word ends, found by TinyASR hearing the whole sentence (file mode, better than live):
    eval/speech/word_times.py     compares them with the known times of the generated voices
    eval/speech/word_times.py user-noisy     writes clips.json for the user's recordings in audio-user-noisy
The last word ends where the sound does, which is more exact.
Run it with ~/cadence-models/env/bin/python."""
import ctypes, json, statistics, sys, wave
from pathlib import Path
import numpy as np
from run_model import HOME, TinyASR
from score import align, words

class Times(TinyASR):
    def __init__(self):
        super().__init__()
        lib = self.lib
        lib.tinyasr_file_new.restype = ctypes.c_void_p
        lib.tinyasr_file_new.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        lib.tinyasr_file_push.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        lib.tinyasr_file_finish.argtypes = lib.tinyasr_file_free.argtypes = lib.tinyasr_file_next.argtypes = [ctypes.c_void_p]
        lib.tinyasr_file_next.restype = ctypes.c_char_p

    def ends(self, path, lang, text):
        """One time per word of text, None for a word that was not understood. And what was heard."""
        with wave.open(str(path)) as f:
            audio = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
        s = self.lib.tinyasr_file_new(self.models[lang], lang.encode(), 0, self.err, 500)
        assert s, self.err.value
        self.lib.tinyasr_file_push(s, audio.ctypes.data, len(audio))
        self.lib.tinyasr_file_finish(s)
        heard = []
        while (piece := self.lib.tinyasr_file_next(s)) is not None:
            heard += json.loads(piece)
        self.lib.tinyasr_file_free(s)
        hyp, hyp_ends = split([(w["text"], w["end"]) for w in heard], lang)
        ref, owner = split([(w, i) for i, w in enumerate(text.split())], lang)
        result = [None] * len(text.split())
        for i, p in zip(owner, align(ref, hyp)[0]):
            result[i] = None if p is None else hyp_ends[p]
        if heard:
            result[-1] = sound_end(audio, heard[-1]["end"])
        return result, " ".join(w["text"].strip() for w in heard)

def sound_end(audio, near):
    """Where the voice stops, close to the given time: a tap on the screen comes after a silence, so it doesn't count."""
    loud = np.sqrt((audio[:len(audio) // 160 * 160].reshape(-1, 160) ** 2).mean(1))   # 10 ms each
    loud = loud > max(np.percentile(loud, 95) * .05, np.percentile(loud, 10) * 3)
    last = start = max(0, int(near * 100) - 30)
    for i in range(start, len(loud)):
        if loud[i]:
            last = i + 1
        elif i - last > 15 and i > near * 100:
            break
    return last / 100

def split(pairs, lang):
    """The words as score.py compares them, each with the value of the word it comes from."""
    parts = [(w, value) for text, value in pairs for w in words(text, lang)]
    return [w for w, _ in parts], [v for _, v in parts]

if __name__ == "__main__":
    model, gaps, last, missing = Times(), {"fr": [], "en": []}, [], 0
    if sys.argv[1:]:
        folder = HOME / f"audio-{sys.argv[1]}"
        lines = [l.split(" | ") for l in (Path(__file__).parent / "my_sentences.txt").read_text().splitlines() if l and l[0] != "#"]
        clips = []
        for i, (lang, text) in enumerate(lines):
            text = " ".join(w for w in text.split() if words(w, lang))   # without "…" and "euh"
            clip = f"{i:02}-{lang}-user"
            ends, heard = model.ends(folder / f"{clip}.wav", lang, text)
            print(clip, "|", text, "|", heard, "|", ends)
            clips.append({"id": clip, "lang": lang, "text": text, "ends": ends})
        (folder / "clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=1))
        sys.exit()
    for c in json.loads((HOME / "audio/clips.json").read_text()):
        found, _ = model.ends(HOME / "audio" / f"{c['id']}.wav", c["lang"], c["text"])
        gaps[c["lang"]] += [(f - e) * 1000 for f, e in zip(found[:-1], c["ends"]) if f is not None]
        last.append((found[-1] - c["ends"][-1]) * 1000)
        missing += found.count(None)
    for lang, g in gaps.items():
        size = sorted(map(abs, g))
        print(f"{lang}: {len(g)} words, {statistics.median(g):+.0f} ms from the real end in the middle, "
              f"error half {statistics.median(size):.0f} ms, 9 in 10 {size[int(.9 * len(size))]:.0f} ms, longest {size[-1]:.0f} ms")
    size = sorted(map(abs, last))
    print(f"last word: {statistics.median(last):+.0f} ms in the middle, error half {statistics.median(size):.0f} ms, 9 in 10 {size[int(.9 * len(size))]:.0f} ms")
    print(missing, "words not understood")
