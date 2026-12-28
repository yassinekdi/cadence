#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2", "pyarrow", "soundfile", "soxr"]
# ///
"""Prepares the open French test sets of step 3 for cad (docs/plan/step3.md, section 2):  uv run --script eval/speech/open_sets.py
Reads the original files in ~/cadence-models/downloads-test, writes ~/cadence-models/audio-<set>. Outside git, never used in training.

Speech-MASSIVE is split once and for all by the name of the clip (half()): never change this rule."""
import hashlib, io, json, subprocess, sys, tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))
from cad import store

SOURCE = store.HOME / "downloads-test"


def half(name):
    """The half used to choose checkpoints (dev), or the one kept for the final score."""
    return "massive-dev" if int(hashlib.sha256(name.encode()).hexdigest(), 16) % 2 == 0 else "massive-final"


def massive():
    """(set, name, text, sound). The clips that the authors could not validate are left out."""
    import pyarrow.parquet as parquet
    for path in sorted((SOURCE / "massive").glob("*.parquet")):
        for batch in parquet.ParquetFile(path).iter_batches(64, columns=["id", "utt", "is_validated", "audio"]):
            for row in batch.to_pylist():
                if row["is_validated"]:
                    yield half(row["id"]), f"massive-{row['id']}", row["utt"], row["audio"]["bytes"]


def fleurs():
    for part, name in (("dev", "fleurs-dev"), ("test", "fleurs-final")):
        texts = {f[1]: f[2] for f in (line.split("\t") for line in (SOURCE / f"fleurs/{part}.tsv").read_text().splitlines())}
        with tarfile.open(SOURCE / f"fleurs/{part}.tar.gz") as tar:
            for member in tar:
                file = Path(member.name).name
                if member.isfile() and file in texts:
                    yield name, f"fleurs-{Path(file).stem}", texts.pop(file), tar.extractfile(member).read()
        if texts:
            raise SystemExit(f"FLEURS {part}: {len(texts)} sounds are missing")


def convert(clip):
    """16 kHz, one channel, 16 bits, as cad reads them."""
    import numpy as np, soundfile, soxr
    name, clip_id, text, sound = clip
    if not clip_id.replace("-", "").isalnum():
        raise SystemExit(f"Strange name: {clip_id!r}")
    audio, rate = soundfile.read(io.BytesIO(sound), dtype="float32", always_2d=True)
    audio = soxr.resample(audio.mean(axis=1), rate, 16000)
    soundfile.write(store.HOME / f"audio-{name}" / f"{clip_id}.wav", (np.clip(audio, -1, 1) * 32767).astype("<i2"), 16000, subtype="PCM_16")
    return name, {"id": clip_id, "lang": "fr", "text": text, "seconds": round(len(audio) / 16000, 2)}


def expected(clips):
    """What the Kotlin rules do on the true text: the scores then measure speech alone."""
    apps = json.loads((store.LAB / "apps.json").read_text())
    done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.SaidKt"], capture_output=True, text=True, encoding="utf-8", check=True,
                          input="".join(json.dumps({"apps": apps, "said": c["text"]}) + "\n" for c in clips))
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert len(answers) == len(clips)
    return {c["id"]: {"expect": [a] if a.get("action") else []} for c, a in zip(clips, answers)}


def main():
    sets = {name: [] for name in ("massive-dev", "massive-final", "fleurs-dev", "fleurs-final")}
    for name in sets:
        (store.HOME / f"audio-{name}").mkdir(exist_ok=True)
    store.build_rules()
    with ThreadPoolExecutor(8) as pool:
        for source in (massive, fleurs):
            for name, clip in pool.map(convert, source()):
                sets[name].append(clip)
    for name, clips in sets.items():
        clips.sort(key=lambda c: c["id"])
        folder, expect = store.HOME / f"audio-{name}", expected(clips)
        store.save(folder / "clips.json", clips)
        store.save(folder / "expected.json", expect)
        print(f"{name}: {len(clips)} clips, {sum(c['seconds'] for c in clips) / 3600:.2f} h, {sum(bool(e['expect']) for e in expect.values())} commands")


if __name__ == "__main__":
    main()
