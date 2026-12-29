#!/usr/bin/env python3
"""Prepares the ordinary French or English of step 3 (docs/plan/step3.md): downloads YODAS-Granary, keeps the clips whose text is confirmed
by the other speech models (D114, D118), and saves the sound (FLAC) with one line of measures per clip.

    prepare.py run sample --hours 1 --minutes-per-file 30        1 hour checked, half from fr000, half from fr100
    prepare.py run full --hours 100 --count kept --part 1/2      this server takes one file in two (D116)
    prepare.py run english --lang en --hours 1           English (D121), French without --lang
    prepare.py status sample
    prepare.py models, prepare.py check                          after the installation

Everything is under --root (/cadence on a server). Stopped at any time, the same command goes on where it was (D115).
Only one speech model is in memory at a time. cad data shows the statistics, from the lists."""
import argparse, fcntl, hashlib, json, os, re, shutil, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

DATASET = "espnet/yodas-granary"
REVISION = "969944574ea3f37890beaf67ea651e160cfaf043"
# Videos with subtitles written by people, and without. Both texts are from Whisper. English has no "ast": it is not translated
FOLDERS = {"fr": ("fr000/ast", "fr100/ast"), "en": ("en000/asr_only", "en100/asr_only")}
RATE = 16000
FREE_GB = 20                      # never go under this much free disk
FILES = {"cohere.gguf": ("https://huggingface.co/handy-computer/cohere-transcribe-2.0-gguf/resolve/c5ee570b152bafdede71a08da15a10526d889209/"
                         "cohere-transcribe-2.0-Q5_K_M.gguf", "dc4636fdfaee6f073eedc9f596277571b0d8ae978d5cb350aea1b68f9b1d6c72"),
         "voice.onnx": ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_CAM++.onnx",
                        "00eddc01af58afef93d870df1138e41711619b4b7c1c505b48106ee003daa833"),
         "gigaam.gguf": ("https://huggingface.co/handy-computer/gigaam-multilingual-v2-e2e-rnnt-gguf/resolve/900498822f139362454a97a487a9e9778ca57b01/"
                         "gigaam-multilingual-v2-e2e-rnnt-Q8_0.gguf", "7918692c4479aef98a73df426df7d0487919676880f5ce667d8c484413cfaf03"),
         "speech.onnx": ("https://github.com/snakers4/silero-vad/raw/v6.2.1/src/silero_vad/data/silero_vad.onnx",
                         "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"),
         "noise.onnx": ("https://github.com/microsoft/DNS-Challenge/raw/82f1b17e7776a43eee395d0f45bae8abb700ad00/DNSMOS/DNSMOS/sig_bak_ovr.onnx",
                        "269fbebdb513aa23cddfbb593542ecc540284a91849ac50516870e1ac78f6edd")}


model = None                      # the speech model running now, stopped with us if the disk fills up


class Stop(Exception):
    """A normal end that needs the user: the container must not start again by itself."""


def say(*text):
    print(time.strftime("%d %b %H:%M:%S"), *text, flush=True)


def write(path, value):
    """Never leaves half a file."""
    part = path.with_name(path.name + ".part")
    part.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    part.replace(path)


def lines(path):
    """The complete lines of a file still being written."""
    good = []
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            good.append(json.loads(line))
        except ValueError:
            pass
    return good


# ---------------------------------------------------------------- download

def fetch(url, path, sha256):
    """Goes on where it stopped, checks the fingerprint, and waits up to about 3 hours for the network to come back."""
    part = path.with_name(path.name + ".part")
    for attempt in range(24):
        try:
            have = part.stat().st_size if part.exists() else 0
            request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
            try:
                with urllib.request.urlopen(request, timeout=60) as answer, part.open("ab" if answer.status == 206 else "wb") as f:
                    shutil.copyfileobj(answer, f, 1 << 20)
            except urllib.error.HTTPError as error:
                if error.code != 416:       # 416: we already have everything
                    raise
            with part.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() == sha256:
                    part.replace(path)
                    return
            say("Wrong or incomplete file, downloaded again:", path.name)
            if attempt % 2:
                part.unlink()
        except OSError as error:
            say(f"Download of {path.name} interrupted: {error}")
        time.sleep(min(600, 5 * 2 ** attempt))
    raise Stop(f"{path.name} cannot be downloaded")


def granary_files(job, lang):
    """Every file with its fingerprint, one folder after the other in turn. Asked once, then kept."""
    kept = job / "files.json"
    if not kept.exists():
        found = {}
        for folder in FOLDERS[lang]:
            url = f"https://huggingface.co/api/datasets/{DATASET}/tree/{REVISION}/data/{folder}?limit=1000"
            with urllib.request.urlopen(url, timeout=60) as answer:
                if 'rel="next"' in (answer.headers.get("Link") or ""):
                    raise SystemExit("The list of files has several pages: this script reads only one")
                found[folder] = sorted((f["path"], f["lfs"]["oid"]) for f in json.load(answer) if f["path"].endswith(".parquet"))
        longest = max(map(len, found.values()))
        write(kept, [{"name": f"{folder.split('/')[0]}-{Path(path).stem}", "path": path, "sha256": oid, "number": i}
                     for i in range(longest) for folder in FOLDERS[lang] for path, oid in found[folder][i:i + 1]])
    return json.loads(kept.read_text())


# ---------------------------------------------------------------- choice of the clips

def choose(rows, seconds_per_video, seconds):
    """Clips drawn at random but always the same ones, so that a video does not only give its opening words."""
    chosen, per_video, total = [], {}, 0
    for r in sorted(rows, key=lambda r: hashlib.sha256(r["utt_id"].encode()).digest()):
        video = per_video.get(r["original_audio_id"], 0)
        if video + r["duration"] <= seconds_per_video and total + r["duration"] <= seconds:
            per_video[r["original_audio_id"]] = video + r["duration"]
            total += r["duration"]
            chosen.append(r)
    return chosen


def take_out(parquet, work, seconds_per_video, seconds):
    """Writes the chosen clips as WAV, and their list last: it says that this step is complete."""
    import io, pyarrow.parquet as pq, soundfile as sf
    file = pq.ParquetFile(parquet)
    rows = file.read(columns=["utt_id", "duration", "original_audio_id", "original_audio_offset", "text"]).to_pylist()
    rows = [r for r in rows if re.fullmatch(r"[\w-]+", r["utt_id"], re.ASCII) and r["text"].strip()]
    chosen = {r["utt_id"]: r for r in choose(rows, seconds_per_video, seconds)}
    (work / "wav").mkdir(exist_ok=True)
    clips = []
    for batch in file.iter_batches(batch_size=16, columns=["utt_id", "audio"]):
        for name, audio in zip(batch["utt_id"].to_pylist(), batch["audio"]):
            if name not in chosen:
                continue
            r = chosen[name]
            sound, rate = sf.read(io.BytesIO(audio["bytes"].as_py()), dtype="int16")
            if rate != RATE or sound.ndim != 1:
                raise SystemExit(f"{name} is not 16 kHz mono")
            sf.write(work / "wav" / f"{name}.wav", sound, RATE, subtype="PCM_16")
            clips.append({"id": name, "video": r["original_audio_id"], "at": r["original_audio_offset"],
                          "seconds": round(len(sound) / RATE, 2), "whisper": r["text"].strip()})
    write(work / "clips.json", clips)


# ---------------------------------------------------------------- the texts

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SHORT = [(r"\bcan't\b", "can not"), (r"\bcannot\b", "can not"), (r"\bwon't\b", "will not"), (r"n't\b", " not"), (r"'m\b", " am"), (r"'re\b", " are"),
         (r"'ve\b", " have"), (r"'ll\b", " will"), (r"\b(it|that|what|there|here|he|she|who|where|how)'s\b", r"\1 is"), (r"\blet's\b", "let us"),
         (r"\b(\w{3,})is(e[sd]?|ing|ations?)\b", r"\1iz\2"), (r"\bgonna\b", "going to"), (r"\bwanna\b", "want to"), (r"\bgotta\b", "got to")]


def english(text):
    """Numbers under 100, "26th" and years such as 1564 in letters, short forms in full ("don't" is "do not"), "organise" as "organize":
    the models write the same words in both ways. Only to compare, the saved text does not change."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower().replace("’", "'")).replace("%", " percent")
    text = re.sub(r"(?<![\d.])\d{1,2}(?![\d.]*\d|\w)", lambda m: number(int(m[0])), text)
    text = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", lambda m: ordinal(int(m[1])), text)
    text = re.sub(r"(?<![\d.])(1[1-9])([1-9]\d)(?![\d.]*\d|\w)", lambda m: f"{number(int(m[1]))} {number(int(m[2]))}", text)
    for short, full in SHORT:
        text = re.sub(short, full, text)
    return text


def number(n):
    return ONES[n] if n < 20 else TENS[n // 10 - 2] + (f" {ONES[n % 10]}" if n % 10 else "")


def ordinal(n):
    start, _, last = number(n).rpartition(" ")
    last = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}.get(last) or re.sub("y$", "ie", last) + "th"
    return f"{start} {last}".strip()


def plain(text, lang="fr"):
    """What is compared: no capitals, punctuation, apostrophes, hesitations, or groups of 1 to 3 words said twice. The saved text keeps them."""
    from cad.lab import words
    out = []
    for w in " ".join(words(english(text) if lang == "en" else text, lang)).replace("'", " ").split():
        out.append(w)
        for n in (1, 2, 3):
            if len(out) >= 2 * n and out[-n:] == out[-2 * n:-n]:
                del out[-n:]
                break
    return out


def decide(whisper, cohere, gigaam, lang="fr"):
    """(kept, text, why): two models agree on the clip, or on each of its words (D118). Cohere's text comes first (D119): it writes the hesitations and the punctuation."""
    w, c = plain(whisper, lang), plain(cohere, lang)
    if not c:
        return False, None, "nothing heard"
    if c == w:
        return True, cohere, "cohere = whisper"
    if gigaam is None:
        return None, None, "gigaam decides"
    g = plain(gigaam, lang)
    if g == c:
        return True, cohere, "gigaam = cohere"
    if g == w:      # English has no list of small words yet: it must come from the user's listening, as in French
        return against_cohere(whisper, cohere) if lang == "fr" else (True, whisper, "gigaam = whisper")
    if each_word(w, c, g):
        return True, cohere, "word by word"
    return False, None, "all different"


SMALL = r"\b(?:eh bien|d accord|enfin|bah|ben|quoi|ouais|voilà|alors)\b"


def against_cohere(whisper, cohere):
    """Whisper and GigaAM agree against Cohere, in French (D119). They often leave out small spoken words, and add "ne"."""
    from cad.lab import found
    w, c = plain(whisper), plain(cohere)
    small = lambda text: re.sub(SMALL, " ", text).split()
    without_ne = lambda text: re.sub(r"\b(?:ne|n)\b", " ", re.sub(r"\b([cj])e n\b", r"\1", text))    # "ce n'est" is "c'est"
    if len(found(w, c)) == len(w) and small(" ".join(w)) == small(" ".join(c)):
        return True, cohere, "cohere + small words"
    if small(without_ne(" ".join(w))) == small(without_ne(" ".join(c))) and small(" ".join(w)) != small(" ".join(c)):
        return False, None, "only ne differs"
    return True, whisper, "gigaam = whisper"


def each_word(whisper, cohere, gigaam):
    """Each word of Cohere is confirmed by one of the others, and it misses no word that both have. On words made plain."""
    from cad.lab import found
    both = [whisper[i] for i in sorted(found(whisper, gigaam))]
    return len(found(cohere, whisper) | found(cohere, gigaam)) == len(cohere) and len(found(both, cohere)) == len(both)


def transcribe(root, work, name, gguf, clips, threads, lang, *options):
    """The texts of one model. transcribe.cpp writes one line per clip as it goes, so a stop loses one clip at most."""
    global model
    out, failed = work / f"{name}.jsonl", 0
    while True:
        done = [d for d in lines(out) if "file" in d]
        write(out, "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in done))
        names = {Path(d["file"]).stem for d in done}
        left = [c for c in clips if c not in names]
        if not left:
            return {Path(d["file"]).stem: None if d.get("error") else d.get("text", "") for d in done}
        if failed == 2:                     # twice on the same clip: leave it out and go on
            say(name, "stops on", left[0])
            with out.open("a") as f:
                f.write(json.dumps({"file": f"{left[0]}.wav", "error": "stopped"}) + "\n")
            failed = 0
            continue
        write(work / "list.txt", "".join(f"{work / 'wav' / c}.wav\n" for c in left))
        with out.open("a") as f, (work / f"{name}.log").open("w") as log:
            model = subprocess.Popen([root / "bin/transcribe-cli", "-q", "-m", root / "models" / gguf, "-l", lang, *options, "--timestamps", "none",
                                   "--backend", "cpu", "--threads", str(threads), "--batch", work / "list.txt", "--batch-jsonl"],
                                     stdout=f, stderr=log)
            code = model.wait()
        now = sum("file" in d for d in lines(out))
        if code and now == 0:
            raise SystemExit(f"{name} does not start:\n" + (work / f"{name}.log").read_text()[-1500:])
        failed = failed + 1 if now == len(done) else 0


# ---------------------------------------------------------------- the measures

class Measures:
    def __init__(self, root, threads, voices=True):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.vad = ort.InferenceSession(str(root / "models/speech.onnx"), options, providers=["CPUExecutionProvider"])
        options.intra_op_num_threads = threads
        self.dnsmos = ort.InferenceSession(str(root / "models/noise.onnx"), options, providers=["CPUExecutionProvider"])
        if not voices:      # cad run only measures the speech and the noise
            return
        import sherpa_onnx
        voice = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(root / "models/voice.onnx"), num_threads=threads)
        self.voice = sherpa_onnx.SpeakerEmbeddingExtractor(voice)

    def speech(self, sounds):
        """Chance of speech in every 32 ms, for several clips at once."""
        import numpy as np
        steps = [len(s) // 512 for s in sounds]
        batch = np.zeros((len(sounds), 64 + 512 * max(steps)), np.float32)
        for i, s in enumerate(sounds):
            batch[i, 64:64 + 512 * steps[i]] = s[:512 * steps[i]]
        state, out = np.zeros((2, len(sounds), 128), np.float32), []
        for i in range(max(steps)):
            p, state = self.vad.run(None, {"input": batch[:, 512 * i:512 * i + 576], "state": state, "sr": np.array(RATE, np.int64)})
            out.append(p[:, 0])
        return [np.array(out)[:n, i] for i, n in enumerate(steps)]

    def noise(self, sound):
        """How clean the background is, from 1 to 5 (DNSMOS), on at most 4 pieces of 9 seconds. On the user's 40 clips, a quiet one
        scores higher than a noisy one 96% of the time. The loudness of the silences does not work: other people's voices count as speech."""
        import numpy as np
        size, scores = 144160, []
        for start in np.linspace(0, max(0, len(sound) - size), min(4, -(-len(sound) // size))).astype(int):
            piece = np.resize(sound[start:start + size], size)      # a short clip is repeated, as in the original code
            scores.append(self.dnsmos.run(None, {"input_1": piece[None]})[0][0][1])
        return round(float(np.mean(scores)), 2)

    def fingerprint(self, sound):
        import numpy as np
        stream = self.voice.create_stream()
        stream.accept_waveform(RATE, sound)
        stream.input_finished()
        v = np.array(self.voice.compute(stream), np.float32)
        return (v / np.linalg.norm(v)).astype(np.float16)


def finish(root, job, work, name, clips, heard, second, threads, lang):
    """Measures every clip, saves the sound of those kept, then the list: a file with a list is finished."""
    import numpy as np, soundfile as sf
    tool, out, prints = Measures(root, threads), [], {}
    folder = job / "clips" / name
    folder.mkdir(parents=True, exist_ok=True)
    clips = sorted(clips, key=lambda c: c["seconds"])
    for start in range(0, len(clips), 32):
        group = clips[start:start + 32]
        sounds = [sf.read(work / "wav" / f"{c['id']}.wav", dtype="float32")[0] for c in group]
        for c, sound, chance in zip(group, sounds, tool.speech(sounds)):
            texts = {"whisper": c["whisper"], "cohere": heard[c["id"]], "gigaam": second.get(c["id"])}
            kept, text, why = decide(**texts, lang=lang) if texts["cohere"] is not None else (False, None, "cohere stopped")
            if kept is None:
                kept, why = False, "gigaam stopped"
            out.append({**{k: c[k] for k in ("id", "video", "at", "seconds")}, "file": name, "speech": round(float((chance >= 0.5).sum()) * 512 / RATE, 2),
                        "background": tool.noise(sound), "kept": kept, "why": why, "text": text, **texts})
            if kept:
                sf.write(folder / f"{c['id']}.flac", (sound * 32768).astype("int16"), RATE, subtype="PCM_16")
                prints[c["id"]] = tool.fingerprint(sound)
    (job / "voices").mkdir(exist_ok=True)
    np.savez(job / "voices" / f"{name}.npz", ids=np.array(list(prints)), prints=np.array(list(prints.values())))
    (job / "lists").mkdir(exist_ok=True)
    write(job / "lists" / f"{name}.jsonl", "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in sorted(out, key=lambda c: c["id"])))


# ---------------------------------------------------------------- the whole work

def totals(job):
    """Seconds checked and kept in the finished files."""
    all_ = [c for path in sorted((job / "lists").glob("*.jsonl")) for c in lines(path)]
    return sum(c["seconds"] for c in all_), sum(c["seconds"] for c in all_ if c["kept"])


def free(root):
    return shutil.disk_usage(root).free / 1e9


def watch(root, job, state):
    """Every 5 seconds: saves where we are, and stops everything if the disk fills up, even because of something else."""
    while True:
        time.sleep(5)
        state["active"] += 5
        state["disk_low"] = free(root) < FREE_GB
        write(job / "state.json", state)
        if state["disk_low"]:
            say(f"Stopped: less than {FREE_GB} GB of free disk")
            if model and model.poll() is None:
                model.kill()
            os._exit(0)                     # code 0: the container does not start again


def run(root, job, a):
    job.mkdir(parents=True, exist_ok=True)
    lock = (job / "lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Stop("this work is already running")
    state = json.loads((job / "state.json").read_text()) if (job / "state.json").exists() else {"active": 0}
    if "goal" in state and state.get("lang", "fr") != a.lang:
        raise Stop(f"this work is in {state.get('lang', 'fr')}: give another name to the one in {a.lang}")
    state |= {"lang": a.lang, "goal": a.hours, "count": a.count, "step": "Starting", "file": None, "disk_low": False}
    write(job / "state.json", state)
    if free(root) < FREE_GB + 1:
        raise Stop(f"{free(root):.0f} GB of free disk, {FREE_GB + 1} needed")
    threading.Thread(target=watch, args=(root, job, state), daemon=True).start()
    part, parts = map(int, a.part.split("/"))
    skip = set(Path(a.skip).read_text().split()) if a.skip else set()
    for f in granary_files(job, a.lang):
        name = f["name"]
        checked, kept = totals(job)
        left = a.hours * 3600 - (checked if a.count == "checked" else kept)
        if left < 5:
            break
        if f["number"] % parts != part - 1 or name in skip or (job / "lists" / f"{name}.jsonl").exists():
            continue
        if free(root) < FREE_GB + 1:
            raise Stop(f"{free(root):.0f} GB of free disk, {FREE_GB + 1} needed")
        def step(text):
            state.update(step=text, file=name)
            say(name, text)
        work = job / "work" / name
        work.mkdir(parents=True, exist_ok=True)
        if not (work / "clips.json").exists():
            parquet = work / "granary.parquet"
            if not parquet.exists():
                step("Download")
                fetch(f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{f['path']}", parquet, f["sha256"])
            step("Taking out the clips")
            take_out(parquet, work, a.minutes_per_video * 60, min(a.minutes_per_file * 60, left if a.count == "checked" else 1e9))
        (work / "granary.parquet").unlink(missing_ok=True)
        clips = json.loads((work / "clips.json").read_text())
        step(f"Cohere, {len(clips)} clips")
        heard = transcribe(root, work, "cohere", "cohere.gguf", [c["id"] for c in clips], a.threads, a.lang, "--style", "verbatim")
        disagree = [c["id"] for c in clips if heard[c["id"]] is not None and decide(c["whisper"], heard[c["id"]], None, a.lang)[0] is None]
        step(f"GigaAM, {len(disagree)} clips")
        second = transcribe(root, work, "gigaam", "gigaam.gguf", disagree, a.threads, a.lang)
        step("Measures and FLAC")
        finish(root, job, work, name, clips, heard, second, a.threads, a.lang)
        shutil.rmtree(work)
    checked, kept = totals(job)
    state.update(step="Finished", file=None)
    write(job / "state.json", state)
    say(f"Finished: {checked / 3600:.2f} h checked, {kept / 3600:.2f} h kept")


def status(root, job):
    if not (job / "state.json").exists():
        raise SystemExit(f"Nothing called {job.name} here")
    s = json.loads((job / "state.json").read_text())
    checked, kept = totals(job)
    with (job / "lock").open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            running = False
        except BlockingIOError:
            running = True
    print(f"{'Now':<12}{s['step'] if running else 'Stopped' if s['step'] != 'Finished' else 'Finished'}{', ' + s['file'] if s['file'] else ''}")
    work = job / "work" / (s["file"] or "-")
    now = 0
    if (work / "clips.json").exists():
        clips = {c["id"]: c["seconds"] for c in json.loads((work / "clips.json").read_text())}
        heard = {Path(d["file"]).stem for d in lines(work / "cohere.jsonl") if "file" in d}
        now = sum(clips[i] for i in heard)
        print(f"{'This file':<12}{len(heard) / max(1, len(clips)):.0%} heard by Cohere")
    print(f"{'Checked':<12}{checked / 3600:.2f} h")
    print(f"{'Kept':<12}{kept / 3600:.2f} h" + (f", {kept / checked:.0%}" if checked else ""))
    done = (checked if s["count"] == "checked" else kept) / 3600
    print(f"{'Goal':<12}{s['goal']:g} h {s['count']}, {done / s['goal']:.0%} done")
    if s["step"] != "Finished" and checked + now and s["active"] > 60:
        speed = (checked + now) / s["active"] * (kept / checked if s["count"] == "kept" and checked else 1)
        print(f"{'Time left':<12}about {max(0, s['goal'] * 3600 - done * 3600 - now) / speed / 3600:.1f} h")
    print(f"{'Disk free':<12}{free(root):.0f} GB, stops under {FREE_GB}" + (" (STOPPED FOR THIS)" if s["disk_low"] else ""))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=Path("/cadence"))
    do = p.add_subparsers(dest="do", required=True)
    r = do.add_parser("run")
    r.add_argument("job")
    r.add_argument("--lang", choices=tuple(FOLDERS), default="fr")
    r.add_argument("--hours", type=float, required=True)
    r.add_argument("--count", choices=("checked", "kept"), default="checked", help="what --hours counts")
    r.add_argument("--part", default="1/1", help="1/2 on one server, 2/2 on the other")
    r.add_argument("--skip", help="file with names already done elsewhere, such as fr000-00000004")
    r.add_argument("--minutes-per-file", type=float, default=1e6)
    r.add_argument("--minutes-per-video", type=float, default=2)
    r.add_argument("--threads", type=int, default=4)
    do.add_parser("status").add_argument("job")
    do.add_parser("models", help="downloads the models")
    do.add_parser("check", help="loads everything once, on one second of silence")
    a = p.parse_args()
    root = a.root.resolve()
    if a.do == "models":
        (root / "models").mkdir(parents=True, exist_ok=True)
        for name, (url, sha256) in FILES.items():
            if not (root / "models" / name).exists():
                say("Download", name)
                fetch(url, root / "models" / name, sha256)
        return
    if a.do == "check":
        import tempfile, numpy as np, soundfile as sf
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "wav").mkdir()
            sf.write(work / "wav/a.wav", np.zeros(RATE, np.int16), RATE)
            for name in ("cohere", "gigaam"):
                transcribe(root, work, name, f"{name}.gguf", ["a"], 4, "fr")
        tool, second = Measures(root, 4), np.zeros(RATE, np.float32)
        tool.speech([second]), tool.noise(second), tool.fingerprint(second), plain("euh oui")
        return print("Everything starts")
    if not re.fullmatch(r"[\w-]+", a.job):
        p.error("the name of the work: letters, digits, - and _ only")
    job = root / "data" / a.job
    if a.do == "status":
        return status(root, job)
    try:
        run(root, job, a)
    except Stop as why:                     # exit code 0: the container does not start again
        say("Stopped:", why)


if __name__ == "__main__":
    main()
