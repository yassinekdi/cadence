#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2"]
# ///
"""The set youtube-dev: real fast or noisy French speech, from the YouTube clips prepared for training (docs/plan/step3.md, section 2, D134).
    uv run --script eval/speech/fast_noisy.py choose            the clips, and their videos, which leave training for good
    uv run --script eval/speech/fast_noisy.py fetch <login@server>     their sound, only read on the server, then the set for cad
    uv run --script eval/speech/fast_noisy.py ask               at most 25 clips for cad hear: the most doubtful, and a few at random
    uv run --script eval/speech/fast_noisy.py finish [clip ...]    leaves out the clips that the user refused, except these: only a hesitation or a
                                                                repeated word was missing, which cad does not count
Everything is in ~/cadence-models, outside git. The texts are those that two models of three confirm, as in training. Clips where all differ are left out, so the real score is lower: compare versions."""
import collections, hashlib, json, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))
sys.path.insert(0, str(Path(__file__).parent))
from cad import data, hear, lab, store

OUT = store.HOME / "audio-youtube-dev"
VIDEOS = 60
PER_VIDEO = {"fast": 5, "noisy": 3, "control": 2}     # clips of each kind, at most
OTHER_VOICE = 0.65                                    # the voice is less close than this to any other video of the training data
DOUBTFUL, RANDOM = 15, 10                             # for the user: never 30 or more (D133)
draw = lambda name: hashlib.sha256(f"youtube-dev {name}".encode()).hexdigest()


def kind(c):
    if not c["kept"] or c["seconds"] > 15 or len(c["text"].split()) < 4 or not c["id"].replace("-", "").replace("_", "").isalnum():
        return None
    speed, noise = data.group("Speed", c), data.group("Background", c)
    return "fast" if speed == "fast" else "noisy" if noise == "noisy" and speed else "control" if noise == "quiet" and speed == "normal" else None


def choose():
    import numpy as np
    """The videos are drawn once: when they are known, only the clips are chosen again."""
    folder = data.FOLDER / "french"
    clips = [c for p in sorted((folder / "lists").glob("*.jsonl")) for c in map(json.loads, p.read_text().splitlines())]
    prints = {}
    for path in (folder / "voices").glob("*.npz"):
        with np.load(path) as z:
            prints.update(zip(z["ids"].tolist(), z["prints"].astype(np.float32)))
    voiced = [c for c in clips if c["id"] in prints and c["speech"] >= 1.5]
    matrix, videos = np.stack([prints[c["id"]] for c in voiced]), np.array([c["video"] for c in voiced])
    by_video = collections.defaultdict(lambda: collections.defaultdict(list))
    for c in clips:
        if k := kind(c):
            by_video[c["video"]][k].append(c)
    chosen = sorted(data.held_out())
    for video in [] if chosen else sorted((v for v, kinds in by_video.items() if kinds["fast"]), key=draw):
        mine = videos == video
        if mine.any() and (matrix[~mine] @ matrix[mine].mean(axis=0)).max() < OTHER_VOICE:
            chosen.append(video)
        if len(chosen) == VIDEOS:
            break
    picked = [{**c, "kind": k} for v in chosen for k, n in PER_VIDEO.items() for c in sorted(by_video[v][k], key=lambda c: draw(c["id"]))[:n]]
    OUT.mkdir(parents=True, exist_ok=True)
    store.save(OUT / "chosen.json", picked)
    data.HELD_OUT.write_text("# Videos of the set youtube-dev: never in training (D134)\n" + "\n".join(sorted(chosen)) + "\n")
    lost = sum(c["seconds"] for c in clips if c["kept"] and c["video"] in chosen) / 3600
    words = collections.Counter()
    for c in picked:
        for name in data.GROUPS:
            words[f"{name}: {data.group(name, c)}"] += len(c["text"].split())
    print(f"{len(picked)} clips of {len(chosen)} videos, {lost:.2f} h leave training.", dict(collections.Counter(c["kind"] for c in picked)), dict(sorted(words.items())))


def fetch(server):
    picked = json.loads((OUT / "chosen.json").read_text())
    names = "\n".join(f"{c['file']}/{c['id']}.flac" for c in picked)
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run(["ssh", "-o", "BatchMode=yes", server, "tar c -C /root/cadence/data/french/clips -T -"], input=names.encode(), capture_output=True)
        if done.returncode:
            raise SystemExit(done.stderr.decode()[-1000:])
        subprocess.run(["tar", "x", "-C", folder], input=done.stdout, check=True)
        convert = lambda c: subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", Path(folder) / c["file"] / f"{c['id']}.flac", "-ar", "16000", "-ac", "1",
                                            "-c:a", "pcm_s16le", OUT / f"{c['id']}.wav"], check=True)
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(convert, picked))
    save([{"id": c["id"], "lang": "fr", "text": c["text"], "seconds": c["seconds"]} for c in picked])


def save(clips):
    from open_sets import expected
    store.build_rules()
    store.save(OUT / "clips.json", clips)
    store.save(OUT / "expected.json", expected(clips))
    print(len(clips), "clips in", OUT)


def doubt(c):
    """How far the texts of the models are from the one that was kept: 0 when they all wrote the same words."""
    kept = lab.scored(c["text"], "fr")
    others = [lab.scored(c[m], "fr") for m in ("whisper", "cohere", "gigaam") if c[m]]
    return max(1 - len(lab.found(kept, o)) / max(len(kept), len(o)) for o in others)


def ask():
    picked = {c["id"]: c for c in json.loads((OUT / "chosen.json").read_text())}
    order = sorted(picked, key=lambda i: (-doubt(picked[i]), draw(i)))
    asked = {"doubtful": order[:DOUBTFUL], "random": sorted(order[DOUBTFUL:], key=draw)[:RANDOM]}
    store.save(hear.FOLDER / "youtube-dev.json", [{"id": i, "sound": str(OUT / f"{i}.wav"), "question": f"Is this what is said, word for word?\n{picked[i]['text']}"}
                                                  for i in sorted(sum(asked.values(), []), key=draw)])
    store.save(OUT / "asked.json", asked)
    print(f"{DOUBTFUL + RANDOM} clips for cad hear youtube-dev. The {DOUBTFUL} most doubtful differ by {doubt(picked[order[DOUBTFUL - 1]]):.0%} of the words or more,",
          f"{sum(doubt(c) == 0 for c in picked.values()) / len(picked):.0%} of the {len(picked)} clips do not differ at all")


def finish(*fine):
    """A refused clip leaves the set. The clips taken at random tell how many of the others are wrong too."""
    asked, answers = json.loads((OUT / "asked.json").read_text()), hear.answers("youtube-dev")
    if waiting := [i for i in asked["doubtful"] + asked["random"] if i not in answers]:
        raise SystemExit(f"{len(waiting)} clips still wait in cad hear youtube-dev")
    refused = {i for i, a in answers.items() if a is not True and i not in fine}       # a remark too: the text is not exactly right
    store.save(OUT / "asked.json", {**asked, "fine": list(fine)})
    print(f"Refused: {sum(i in refused for i in asked['doubtful']) / DOUBTFUL:.0%} of the doubtful, {sum(i in refused for i in asked['random']) / RANDOM:.0%} of those at random")
    save([c for c in json.loads((OUT / "clips.json").read_text()) if c["id"] not in refused])


if __name__ == "__main__":
    {"choose": choose, "fetch": fetch, "ask": ask, "finish": finish}[sys.argv[1]](*sys.argv[2:])
