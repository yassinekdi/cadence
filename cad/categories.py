"""The scores of cad run by category (D132): each test clip is measured exactly like the training clips, and put in the same groups as cad data."""
import hashlib, inspect, json, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from . import data, lab, store

NOT_SPLIT = {"names", "names-voices", "sessions"}      # names: only the app name is written down. sessions: many commands in each recording


def split(set_name):
    """The final sets give one score only: they must not help to choose the data (D125, D132)."""
    return set_name not in NOT_SPLIT and not set_name.endswith("-final")


def vocabulary(set_name):
    return data.vocabulary if split(set_name) else lambda lang: set()


def prepare():
    sys.path.insert(0, str(store.REPO))
    from training.data import prepare
    return prepare


def measure(clips):
    """{clip: its measures}, as finish() of prepare.py does. In its own process."""
    tool, out = prepare().Measures(store.LAB, 1, voices=False), {}
    for start in range(0, len(clips), 32):
        some = clips[start:start + 32]
        sounds = [lab.sound(c["sound"], 0)[:-lab.SILENCE * lab.RATE].astype(np.float32) / 32768 for c in some]
        for c, sound, chance in zip(some, sounds, tool.speech(sounds)):
            out[c["id"]] = {"seconds": len(sound) / lab.RATE, "speech": round(float((chance >= 0.5).sum()) * 512 / lab.RATE, 2), "background": tool.noise(sound)}
    return out


def measures(set_name, clips):
    """Kept until the sounds, the models or the way to measure change."""
    script = prepare()
    models = {name: script.FILES[name] for name in ("speech.onnx", "noise.onnx")}
    made_from = hashlib.sha256((store.digest(*(c["sound"] for c in clips)) + inspect.getsource(script.Measures) + str(models)
                                + json.dumps([c["id"] for c in clips])).encode()).hexdigest()[:16]
    path = store.LAB / "measures" / f"{set_name}.json"
    if path.exists() and (kept := json.loads(path.read_text()))["from"] == made_from:
        return kept["clips"]
    (store.LAB / "models").mkdir(parents=True, exist_ok=True)
    for name, (url, sha256) in models.items():
        if not (store.LAB / "models" / name).exists():
            script.fetch(url, store.LAB / "models" / name, sha256)
    clips = sorted(clips, key=lambda c: c["id"])
    with ProcessPoolExecutor(lab.WORKERS) as pool:
        found = {k: v for part in pool.map(measure, (clips[i::lab.WORKERS] for i in range(lab.WORKERS))) for k, v in part.items()}
    store.save(path, {"from": made_from, "clips": found})
    return found


def groups(set_name, clips):
    """{clip: {"Speed": "fast", ...}}. Nothing for the sets that are not split."""
    if not split(set_name):
        return {}
    measured = measures(set_name, clips)
    return {c["id"]: {name: data.group(name, {**measured[c["id"]], "text": c["text"]}) for name in data.GROUPS} for c in clips}
