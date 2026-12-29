"""Plays the same recordings to several versions and scores them.

Every recording is played several times, each time starting a little later: the model then cuts the sound at other places,
as it happens on the phone. All times are those of the recording: when enough had been heard, without computing time."""
import hashlib, json, os, re, statistics, subprocess, tempfile, time, unicodedata, wave
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
import numpy as np
from . import speech, store

RATE = 16000
SILENCE = 3       # seconds after the recording, as in the app
WORKERS = max(1, (os.cpu_count() or 2) // 2)   # one per real core
PARTS = 3         # the clips are split, so that no core waits long for the last ones
SOON = 6          # seconds
SHIFT = 0.07      # seconds added before each new run
NUMBERS = {"fr": {"1": "une", "10": "dix", "12": "douze", "20": "vingt", "40": "quarante"}, "en": {"10": "ten", "12": "twelve", "20": "twenty"}}
SAME = [("whats app", "whatsapp"), ("what's app", "whatsapp"), ("you tube", "youtube"), ("vas y", "vasy"), ("i'll", "i will")]
HESITATIONS = {"euh", "heu", "um", "uh", "hum", "hmm"}


def words(text, language):
    text = re.sub(r"[^\w' ]", " ", text.lower().replace("’", "'").replace("-", " "))
    text = " ".join(NUMBERS[language].get(w, w) for w in text.split())
    for a, b in SAME:
        text = re.sub(rf"\b{a}\b", b, text)
    return [w for w in text.split() if w not in HESITATIONS]


FRENCH = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt".split()
FRENCH_TENS = {20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante", 60: "soixante", 80: "quatre-vingt"}


def in_letters(n):
    """French, without the "s" of "cents" and "quatre-vingts": scored() removes it from the texts too."""
    if n <= 20:
        return FRENCH[n]
    if n < 100:
        ten = n // 10 * 10 if n < 70 else 60 if n < 80 else 80
        rest = n - ten
        return FRENCH_TENS[ten] + ("" if not rest else " et " if rest in (1, 11) and ten < 80 else " ") + (FRENCH[rest] if rest else "")
    for size, name in ((10**9, "milliard"), (10**6, "million"), (1000, "mille"), (100, "cent")):
        if n >= size:
            many, rest = divmod(n, size)
            many = "" if many == 1 and size <= 1000 else in_letters(many) + " "
            return f"{many}{name}" + (f" {in_letters(rest)}" if rest else "")


def scored(text, language):
    """The words compared to score a version. In French, numbers are in letters on both sides (D126): "10" and "dix" were heard the same.
    Apart from words(), which also chooses the training clips."""
    if language != "fr":
        return words(text, language)
    text = re.sub(r"(?<=\d)[ .\u202f\xa0](?=\d{3}(?!\d))", "", text.lower())
    for sign, name in ((r"(?<=\d):(?=\d\d\b)", " heures "), (r"(?<=\d)\s*h(?=\d|\b)", " heures "), (r"%", " pour cent "), (r"€", " euros "), (r"(?<=\d),(?=\d)", " virgule "),
                       (r"\b1er\b", " premier "), (r"\b1[eè]re\b", " première ")):
        text = re.sub(sign, name, text)
    text = re.sub(r"\b(\d{1,12})(?:e|[eè]me|i[eè]me)\b", lambda m: re.sub("q$", "qu", re.sub("f$", "v", in_letters(int(m[1])).removesuffix("e"))) + "ième", text)
    text = re.sub(r"\d{1,12}", lambda m: f" {in_letters(int(m[0]))} ", text)
    same = {"une": "un", "cents": "cent", "vingts": "vingt", "millions": "million", "milliards": "milliard"}
    return [same.get(w, w) for w in words(text, language)]


def named(text, spellings):
    """One of these spellings of a name is in the text, as whole words: "tik tok", "Décathlon" and "Canal+" count, "youtubeur" does not."""
    plain = lambda t: "".join(c for c in unicodedata.normalize("NFD", t.lower().replace("+", " plus ")) if not unicodedata.combining(c))
    parts = re.findall(r"[^\W_]+", plain(text))
    wanted = {"".join(re.findall(r"[^\W_]+", plain(s))) for s in spellings}
    return any("".join(parts[i:j]) in wanted for i in range(len(parts)) for j in range(i + 1, min(len(parts), i + 6) + 1))


def found(said, heard):
    """The places in said of the words that were heard, in the right order."""
    best = [[0] * (len(heard) + 1) for _ in range(len(said) + 1)]
    for i in range(len(said) - 1, -1, -1):
        for j in range(len(heard) - 1, -1, -1):
            best[i][j] = 1 + best[i + 1][j + 1] if said[i] == heard[j] else max(best[i + 1][j], best[i][j + 1])
    places, i, j = set(), 0, 0
    while i < len(said) and j < len(heard):
        if said[i] == heard[j]:
            places.add(i); i += 1; j += 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return places


def sound(path, shift):
    """16 bit samples, with silence before and after."""
    with wave.open(path) as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (RATE, 1, 2):
            raise store.Problem(f"Not a 16 kHz mono 16 bit recording: {path}")
        samples = np.frombuffer(f.readframes(f.getnframes()), "<i2")
    zeros = lambda seconds: np.zeros(round(seconds * RATE), "<i2")
    return np.concatenate([zeros(shift), samples, zeros(SILENCE)])


def listen(version, clips, run):
    """What one version hears in each clip. Runs in its own process."""
    model, shift, out = speech.load(version["speech"]), run * SHIFT, []
    for clip in clips:
        audio = sound(clip["sound"], shift).astype(np.float32) / 32768
        model.start()
        events, start = [], time.process_time()
        for piece in range(len(audio) // speech.PIECE):
            for e in model.feed(audio[piece * speech.PIECE:(piece + 1) * speech.PIECE]):
                events.append({"piece": piece, **e})
        out.append({"id": clip["id"], "run": run, "shift": shift, "events": events,
                    "computing": time.process_time() - start, "seconds": len(audio) / RATE})
    return version["name"], out


def computing(version, clips):
    """CPU time, share of the sound. Measured alone: the same work costs a third more when the other cores are busy."""
    out = listen(version, clips[::5], 0)[1]
    return round(sum(h["computing"] for h in out) / sum(h["seconds"] for h in out), 3)


def cache(version, clips):
    """Where what this speech model heard is kept: it gives the same texts each time, so a change of rules needs no new listening."""
    library = store.HOME / "tinyasr-src/target/release/libtinyasr.so"
    files = store.digest(Path(speech.__file__), library, *speech.kind(version["speech"]).files(version["speech"]["languages"]), *(c["sound"] for c in clips))
    settings = json.dumps([version["speech"], [c["id"] for c in clips], SHIFT, SILENCE], sort_keys=True)
    return store.LAB / "heard" / hashlib.sha256((files + settings).encode()).hexdigest()[:16]


def act(version, heard, clips):
    """Gives what was heard to the Kotlin rules, and adds the steps they ran."""
    paths = {c["id"]: c["sound"] for c in clips}
    with tempfile.TemporaryDirectory() as folder:
        lines = []
        for i, h in enumerate(heard):
            raw = Path(folder) / f"{i}.raw"
            raw.write_bytes(sound(paths[h["id"]], h["shift"]).tobytes())
            lines.append(json.dumps({"id": i, "sound": str(raw), "events": h["events"], "languages": len(version["speech"]["languages"])}))
        done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.LiveKt",
                               str(store.LAB / "apps.json"), ",".join(version["rules"]["actions"])],
                              input="\n".join(lines) + "\n", capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise store.Problem(f"The Kotlin rules stopped:\n{done.stderr[-1500:]}")
    for line in done.stdout.splitlines():
        answer = json.loads(line)
        heard[answer["id"]]["steps"] = [{**s, "at": round(s["at"] - heard[answer["id"]]["shift"], 2)} for s in answer["steps"]]


def judge(version, clip, h, seen=None):
    """Adds to h when each word and each expected action came, and the wrong actions. seen: the words of the training data in this language."""
    languages = version["speech"]["languages"]
    language = 0 if languages == ["auto"] else languages.index(clip["lang"]) if clip["lang"] in languages else None
    said, final, texts = scored(clip["text"], clip["lang"]), [], []
    names = clip.get("spellings")       # set "names": the only thing to hear is the app name, however it is written
    if names:
        said = [clip["text"]]
    since = {}
    for e in h.pop("events"):
        if e["language"] != language:
            continue
        now = [w["text"].strip() for w in e["words"]]
        if e["type"] == "commit":
            final += now
        text = " ".join(final if e["type"] == "commit" else final + now)
        if texts and texts[-1][1] == text:
            continue
        at = round((e["piece"] + 1) * speech.PIECE / RATE - h["shift"], 2)
        texts.append((at, text))
        right = ({0} if named(text, names) else set()) if names else found(said, scored(text, clip["lang"]))
        since = {i: since.get(i, at) for i in right}    # a word that disappears starts again
    h["texts"], h["words"], h["said"] = texts, since, len(said)
    h["new"] = [i for i, w in enumerate(said) if w not in seen] if seen and not names else None     # words never seen in training (D132)

    known = lambda a: a["action"] in version["rules"]["actions"]
    plain = lambda a: (a["action"], (a.get("name") or "").replace("\xa0", " "))
    # In a long session, an action also has to come soon after its command
    same = lambda a, s: plain(a) == plain(s) and ("at" not in a or -1 <= s["at"] - a["at"] <= SOON)
    left = [a for a in clip["expect"] if known(a)]
    h["expected"], h["right"], h["wrong"] = len(left), {}, []
    for s in h["steps"]:
        if s["out"] != "ACT":
            continue
        match = next((a for a in left if same(a, s)), None)
        if match:
            left.remove(match)
            h["right"][f"{clip['expect'].index(match)} {s['action']}"] = s["at"]
        elif not any(same(a, s) for a in clip.get("also_fine", [])):
            h["wrong"].append(s)


def score(heard):
    runs = sorted({h["run"] for h in heard})
    total = lambda f, run=None: sum(f(h) for h in heard if run in (None, h["run"]))
    each = lambda f: [total(f, r) for r in runs]
    times = lambda key: [t for h in heard for t in h[key].values()]
    middle = lambda values: round(statistics.median(values), 2) if values else None
    n = len(runs)
    known = [h for h in heard if h.get("new") is not None]
    new = {} if not known else {"words_new": sum(len(h["new"]) for h in known) // n, "words_seen": sum(h["said"] - len(h["new"]) for h in known) // n,
                                "words_new_right": [sum(i in h["new"] for h in known if h["run"] == r for i in h["words"]) for r in runs],
                                "words_seen_right": [sum(i not in h["new"] for h in known if h["run"] == r for i in h["words"]) for r in runs]}
    groups = {}
    for name, g in sorted({(name, g) for h in heard for name, g in h.get("groups", {}).items() if g}):
        those = [h for h in heard if h["groups"].get(name) == g]
        groups.setdefault(name, {})[g] = {"words": sum(h["said"] for h in those) // n, "right": [sum(len(h["words"]) for h in those if h["run"] == r) for r in runs]}
    if groups:
        new["groups"] = groups
    return {**new, "words": total(lambda h: h["said"]) // n, "words_right": each(lambda h: len(h["words"])),
            "commands": total(lambda h: h["expected"]) // n, "commands_right": each(lambda h: len(h["right"])),
            "wrong_actions": each(lambda h: len(h["wrong"])), "word_at": middle(times("words")), "action_at": middle(times("right"))}


def gaps(first, other, key):
    """How much later the other version is, for what both got right in the same run of the same recording. One list per run."""
    a, b = ({(h["id"], h["run"], k): t for h in heard for k, t in h[key].items()} for heard in (first, other))
    return [[b[k] - a[k] for k in a.keys() & b.keys() if k[1] == run] for run in sorted({h["run"] for h in first})]


def understood(clips, versions):
    """The recordings in a language that every version listens to (D95), so that all are compared on the same ones."""
    left = [c for c in clips if all({c["lang"], "auto"} & {*v["speech"]["languages"]} for v in versions)]
    if not left:
        raise store.Problem("These versions have no language in common: compare them separately")
    return left


def run(versions, set_name, runs, progress=lambda done, total: None, vocabulary=lambda lang: set(), groups=lambda clips: {}):
    """{version name: heard}, and the lines for the history. vocabulary: gives the words of the training data in a language.
    groups: gives the groups of each clip, by speed, noise and length."""
    clips = understood(store.recordings(set_name), versions)
    if not (store.LAB / "apps.json").exists():
        raise store.Problem(f"The list of apps is missing: {store.LAB / 'apps.json'}")
    for v in versions:
        speech.kind(v["speech"])
    store.build_rules()
    heard, folders = {v["name"]: [] for v in versions}, {v["name"]: cache(v, clips) for v in versions}
    todo = [(v, r) for v in versions for r in range(runs) if not (folders[v["name"]] / f"{r}.json").exists()]
    alone = [v for v in versions if not (folders[v["name"]] / "computing.json").exists()]
    total, done, new = len(todo) * PARTS + len(alone), 0, {}
    if todo:
        with ProcessPoolExecutor(WORKERS) as pool:
            jobs = {pool.submit(listen, v, clips[part::PARTS], r): (v["name"], r) for v, r in todo for part in range(PARTS)}
            for done, job in enumerate(as_completed(jobs), 1):
                name, r = jobs[job]
                parts = new.setdefault((name, r), [])
                parts.append(job.result()[1])
                if len(parts) == PARTS:   # kept at once: some models are slow, and nothing is lost if it is stopped
                    store.save(folders[name] / f"{r}.json", [h for part in parts for h in part])
                progress(done, total)
    for v in alone:
        with ProcessPoolExecutor(1) as pool:   # its own process, to free the model after
            store.save(folders[v["name"]] / "computing.json", pool.submit(computing, v, clips).result())
        done += 1
        progress(done, total)
    for name, folder in folders.items():
        heard[name] = [h for r in range(runs) for h in json.loads((folder / f"{r}.json").read_text())]
    by_id = {c["id"]: c for c in clips}
    in_groups = groups(clips)
    seen = {lang: vocabulary(lang) for lang in sorted({c["lang"] for c in clips})}
    for v in versions:
        heard[v["name"]].sort(key=lambda h: (h["run"], h["id"]))
        act(v, heard[v["name"]], clips)
        for h in heard[v["name"]]:
            judge(v, by_id[h["id"]], h, seen[by_id[h["id"]]["lang"]])
            h["groups"] = in_groups.get(h["id"], {})

    now = datetime.now()
    run_id = now.strftime("%Y%m%d-%H%M%S")
    (store.LAB / f"{run_id}.json").write_text(json.dumps(heard, ensure_ascii=False))
    said = json.dumps([{k: v for k, v in c.items() if k != "sound"} for c in clips], sort_keys=True)
    data = hashlib.sha256((said + store.digest(store.LAB / "apps.json", *(c["sound"] for c in clips))).encode()).hexdigest()[:10]
    code = store.code()
    lines = [{"run": run_id, "date": now.isoformat(timespec="minutes"), "version": v["name"],
              "settings": {k: v[k] for k in ("speech", "rules")}, "code": code,
              "model": store.digest(*speech.kind(v["speech"]).files(v["speech"]["languages"])),
              "recordings": {"set": set_name, "count": len(clips), "id": data}, "device": "computer", "runs": runs,
              # Which training data the words were compared with: the scores by seen and new words only compare with the same one
              "vocabulary": {lang: {"words": len(w), "id": hashlib.sha256(" ".join(sorted(w)).encode()).hexdigest()[:10]} for lang, w in seen.items() if w},
              "scores": {**score(heard[v["name"]]), "computing": json.loads((folders[v["name"]] / "computing.json").read_text())}} for v in versions]
    for l in lines[1:]:   # how much later than the first version, for the history
        late = [g for r in gaps(heard[versions[0]["name"]], heard[l["version"]], "right") for g in r]
        l["compared"] = {"with": versions[0]["name"], "action_ms": round(sum(late) / len(late) * 1000) if late else None}
    store.remember(lines)
    return heard, lines
