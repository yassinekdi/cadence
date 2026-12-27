"""What each speech model writes for one saved session, for cad label. Run by cad with ~/cadence-models/env/bin/python, which has the
models:  listen.py session.wav  prints {model: [[start, end, text]]}. GigaAM and Nemotron come from eval/speech/run_model.py."""
import json, sys, wave
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "eval/speech"))
import run_model

MODELS = {"TinyASR": ("tinyasr", "fr"), "TinyASR English": ("tinyasr", "en"), "GigaAM": ("gigaam-320", "fr"), "Nemotron": ("nemotron-160", "fr")}


def work(job):
    title, path = job
    name, language = MODELS[title]
    with redirect_stdout(sys.stderr):
        run_model.THREADS = 1
        model = run_model.load(name)
        with wave.open(path) as f:
            audio = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
        audio = np.concatenate([audio, np.zeros(24000, np.float32)])
        model.start(language)
        text, pieces = "", []
        for i in range(0, len(audio) - run_model.PIECE + 1, run_model.PIECE):
            now = model.feed(audio[i:i + run_model.PIECE])
            if name != "tinyasr" and now != text:   # these two never take a word back
                pieces.append([round(i / 16000 - 0.8, 2), round(i / 16000, 2), now[len(text):] if now.startswith(text) else now])
            text = now
        if name == "tinyasr":
            words = model.done[language] + model.open[language]
            pieces = [[w["start"], w["end"], " " + w["text"].strip()] for w in words]
    return title, pieces


if __name__ == "__main__":
    with ProcessPoolExecutor(len(MODELS)) as pool:
        print(json.dumps(dict(pool.map(work, [(m, sys.argv[1]) for m in MODELS])), ensure_ascii=False))
