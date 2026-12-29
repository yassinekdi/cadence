"""Measures a checkpoint with cad, on this computer, and gives the score to cad train.

  uv run python training/run/measure.py fr-trial today                                          today's model, once, to compare
  uv run python training/run/measure.py names FOLDER     names/ and names.jsonl of voices.py become the set names-voices
  uv run python training/run/measure.py fr-trial fr-trial-plain 500 FILE.tzf.gz [--check]     --check: during a run, one play of fleurs-dev and massive-dev

The scores also go to results/lab.jsonl, like every cad run. The final sets are refused: they are for the last score (D125)."""
import argparse, gzip, json, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from cad import categories, lab, store, train
from cad.speech import TinyASR

SETS, PLAYS = ("fleurs-dev", "massive-dev", "youtube-dev", "names", "names-voices"), 2


def names(folder):
    """As the set names: only the app name counts, in any spelling."""
    out, clips = store.HOME / store.SETS["names-voices"], [json.loads(l) for l in (folder / "names.jsonl").read_text().splitlines()]
    out.mkdir(exist_ok=True)
    for c in clips:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", folder / "names" / f"{c['id']}.flac", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", out / f"{c['id']}.wav"], check=True)
    store.save(out / "clips.json", [{"id": c["id"], "lang": "fr", "text": c["name"], "spellings": [c["name"]], "held_out": True} for c in clips])
    store.save(out / "expected.json", {c["id"]: {"expect": []} for c in clips})
    print(f"{len(clips)} clips in {out}")


def main():
    if sys.argv[1:2] == ["names"]:
        return names(Path(sys.argv[2]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("training"); p.add_argument("run"); p.add_argument("step", type=int, nargs="?", default=0); p.add_argument("file", type=Path, nargs="?")
    p.add_argument("--on", action="append", choices=SETS)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    s = train.settings(a.training)
    version = store.version(s["today"])
    if a.run != "today":
        name = f"{a.run}-{a.step}.tzf"
        place = TinyASR.FOLDER / "trained" / name
        place.parent.mkdir(exist_ok=True)
        place.write_bytes(gzip.decompress(a.file.read_bytes()))
        version |= {"name": f"{a.run}-{a.step}", "speech": {**version["speech"], "file": f"trained/{name}"}}
    for on in a.on or (SETS[:2] if a.check else SETS[:3]):
        _, lines = lab.run([version], on, 1 if a.check else PLAYS, vocabulary=categories.vocabulary(on), groups=lambda clips: categories.groups(on, clips))
        score = lines[0]["scores"]
        right = sum(score["words_right"]) / len(score["words_right"]) / score["words"]
        train.add(train.RUNS / s["name"] / ("all" if a.run == "today" else a.run) / "scores.jsonl", {"step": a.step, "set": on, "right": right, "run": lines[0]["run"]})
        print(f"{on}: {right:.1%}", flush=True)


if __name__ == "__main__":
    main()
