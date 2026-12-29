"""Prepares the clips of a training (step3.md, section 3): cleans them, keeps some aside to check, and writes the mix for the trainer.

  python mix.py clean JOB OUT --names heldout.txt --videos heldout-videos.txt      on the data server, needs only Python
  python mix.py write DATA OUT --generated 0.30 [--noise MUSAN]                     on the GPU, needs lhotse

clean: takes out the names and the videos kept for tests, and lists the files to send.
DATA has ordinary.jsonl and generated.jsonl: one clip per line, {"id", "file", "seconds", "text", "part": "train" or "new"}.
Four small sets are made to see overfitting: "seen" clips are in training, "new" ones never are."""
import argparse, hashlib, json, random, re, unicodedata
from pathlib import Path

NEW = 2                 # % of the videos kept out of training, to check
CHECK_SECONDS = 1500    # of each small set: enough to compare, quick to run
BADLY_SAID = ("SeLoger",)          # app names that the generated voices say badly: their clips are left out (D148)
SHORTEST, LONGEST = 1.0, 40.0     # start.py gives the trainer the same limit


def part(key, percent=NEW):
    """Always the same answer for the same video or voice: nobody picks."""
    return "new" if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 100 < percent else "train"


def plain(text):
    text = unicodedata.normalize("NFD", text.lower().replace("œ", "oe"))
    return re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))


def well_said(clips):
    return [c for c in clips if not says(c["text"], BADLY_SAID)]


def says(text, names):
    """The names said in the text, in any spelling: "Cap Cut" is CapCut."""
    words, found = plain(text), []
    for name in names:
        goal = "".join(plain(name))
        for i in range(len(words)):
            joined = ""
            for w in words[i:]:
                joined += w
                if joined == goal or joined == goal + "s":
                    found.append(name)
                    break
                if len(joined) > len(goal):
                    break
            else:
                continue
            if name in found:
                break
    return found


def listed(path):
    return [l.strip() for l in Path(path).read_text().splitlines() if l.strip() and not l.startswith("#")]


def rows(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def write(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def clean(clips, names, videos):
    """The clips to train on, and why the others go. A name written by any of the three models is enough: a doubt is not worth a clip."""
    kept, gone, seen = [], {"video kept for a test": 0, "name kept for a test": 0, "twice": 0, "too short or too long": 0}, set()
    for c in clips:
        if not c["kept"]:
            continue
        if c["video"] in videos:
            why = "video kept for a test"
        elif any(says(c.get(k) or "", names) for k in ("text", "whisper", "cohere", "gigaam")):
            why = "name kept for a test"
        elif c["id"] in seen:
            why = "twice"
        elif not SHORTEST <= c["seconds"] <= LONGEST:
            why = "too short or too long"
        else:
            seen.add(c["id"])
            kept.append({"id": c["id"], "file": f"{c['file']}/{c['id']}.flac", "seconds": c["seconds"], "text": c["text"], "part": part(c["video"])})
            continue
        gone[why] += 1
    return kept, gone


def weights(ordinary, generated, share):
    """The trainer draws clips, not hours: generated clips are shorter, so they need more draws to reach their share of the hours."""
    average = lambda clips: sum(c["seconds"] for c in clips) / len(clips)
    o, g = (1 - share) / average(ordinary), share / average(generated)
    return o / (o + g), g / (o + g)


def small(clips, seed):
    """About CHECK_SECONDS of clips, drawn at random."""
    out, total = [], 0
    for c in random.Random(seed).sample(clips, len(clips)):
        if total >= CHECK_SECONDS:
            break
        out.append(c)
        total += c["seconds"]
    return out


def cuts(clips, folder, lang, path):
    from lhotse import CutSet, MonoCut, Recording, SupervisionSegment
    from lhotse.audio import AudioSource
    import soundfile as sf
    out = []
    for c in clips:
        file = Path(folder, c["file"]).resolve()
        if not file.exists():
            raise SystemExit(f"Missing: {file}")
        n = c.get("samples") or sf.info(file).frames       # exact: the seconds of the lists are rounded
        rec = Recording(id=c["id"], sources=[AudioSource("file", [0], str(file))], sampling_rate=16000, num_samples=n, duration=n / 16000)
        out.append(MonoCut(id=c["id"], start=0, duration=rec.duration, channel=0, recording=rec,
                           supervisions=[SupervisionSegment(id=c["id"], recording_id=c["id"], start=0, duration=rec.duration, channel=0, text=c["text"], language=lang)]))
    path.parent.mkdir(parents=True, exist_ok=True)
    CutSet.from_cuts(out).to_file(path)


def noises(musan, ordinary, folder, lang, path):
    """What is put behind the speaker: other French clips, then the music and the sounds of MUSAN. Not its speech, mostly English."""
    from lhotse import CutSet, Recording
    out = [Recording.from_file(f).resample(16000).to_cut() for kind in ("noise", "music") for f in sorted(Path(musan, kind).rglob("*.wav"))]
    pieces = [p for c in out for p in (c.cut_into_windows(10) if c.duration > 10 else [c])]
    people = [c for c in ordinary if c["seconds"] >= 5]
    random.Random(3).shuffle(people)
    voices = path.with_name("people.jsonl.gz")
    cuts(people[:len(pieces)], folder, lang, voices)            # half of the draws are people talking
    behind = [c.drop_supervisions() for c in CutSet.from_file(voices)] + pieces
    random.Random(4).shuffle(behind)
    CutSet.from_cuts(c.with_id(f"behind-{i}") for i, c in enumerate(behind)).to_file(path)
    return len(people[:len(pieces)]), len(pieces)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="what", required=True)
    c = sub.add_parser("clean")
    c.add_argument("job", type=Path); c.add_argument("out", type=Path)
    c.add_argument("--names", required=True); c.add_argument("--videos", required=True)
    w = sub.add_parser("write")
    w.add_argument("data", type=Path); w.add_argument("out", type=Path)
    w.add_argument("--generated", type=float, required=True); w.add_argument("--lang", default="fr"); w.add_argument("--noise", type=Path)
    a = p.parse_args()
    if a.what == "clean":
        names, videos = listed(a.names), set(listed(a.videos))
        kept, gone = clean([r for f in sorted((a.job / "lists").glob("*.jsonl")) for r in rows(f)], names, videos)
        lost = [k for k in kept if not (a.job / "clips" / k["file"]).exists()]
        if lost:
            raise SystemExit(f"{len(lost)} sounds are missing, the first is {lost[0]['file']}")
        write(a.out / "ordinary.jsonl", kept)
        (a.out / "files.txt").write_text("".join(k["file"] + "\n" for k in kept))
        print(json.dumps({"clips": len(kept), "hours": round(sum(k["seconds"] for k in kept) / 3600, 1), "new_hours": round(sum(k["seconds"] for k in kept if k["part"] == "new") / 3600, 2), "taken out": gone}))
        return
    sources, checks = {}, {}
    for n, name in enumerate(("ordinary", "generated")):
        clips = rows(a.data / f"{name}.jsonl")
        if name == "generated":
            clips = well_said(clips)
        sources[name] = [c for c in clips if c["part"] == "train"]
        random.Random(n).shuffle(sources[name])                 # the trainer only shuffles inside a buffer
        cuts(sources[name], a.data / name, a.lang, a.out / f"{name}.jsonl.gz")
        for kind, some in (("seen", sources[name]), ("new", [c for c in clips if c["part"] == "new"])):
            path = a.out / f"{name}-{kind}.jsonl.gz"
            cuts(small(some, 7), a.data / name, a.lang, path)
            checks[f"{name} {kind}"] = str(path.resolve())
    shares = weights(sources["ordinary"], sources["generated"], a.generated)
    (a.out / "mix.json").write_text(json.dumps({str((a.out / f"{n}.jsonl.gz").resolve()): s for n, s in zip(("ordinary", "generated"), shares)}))
    (a.out / "checks.json").write_text(json.dumps(checks))
    report = {n: {"clips": len(c), "hours": round(sum(x["seconds"] for x in c) / 3600, 1), "share of the clips drawn": round(s, 3)} for (n, c), s in zip(sources.items(), shares)}
    if a.noise:
        report["behind the speaker"] = dict(zip(("people", "music and sounds"), noises(a.noise, sources["ordinary"], a.data / "ordinary", a.lang, a.out / "musan_cuts.jsonl.gz")))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
