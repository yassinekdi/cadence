#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2", "pyarrow"]
# ///
"""Real voices saying app names, from YouTube videos of YODAS v3 (docs/plan/step3.md, section 2). Only to measure, never to train.
    uv run --script eval/speech/real_names.py choose <folder of the text files>   sentences to fetch, in candidates.json
    uv run --script eval/speech/real_names.py fetch [text file ...]               their sound: each video is cut, then deleted
    uv run --script eval/speech/real_names.py compare <transcribe-cli> <cohere.gguf> <gigaam.gguf>      what two models hear (files: training/data/prepare.py)
    uv run --script eval/speech/real_names.py finish                              the set for cad, once sorted.json and cad hear app-names are done
Everything is in ~/cadence-models/audio-names, outside git."""
import collections, http.client, json, random, re, shutil, subprocess, sys, tempfile, time, urllib.parse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))
from cad import store
from cad.lab import named

REVISION = "0f84863482334602de47c4bfe2ff8f0b1dd25a46"
SOUND = f"https://huggingface.co/datasets/espnet/yodas3.1/resolve/{REVISION}/data/fr/audio/"
OUT = store.HOME / "audio-names"
COUNT, PER_APP = 200, 5
SHORTEST, LONGEST = 60, 1500    # seconds of a video: a long one is a big download for one sentence
WORKERS, FILES = 8, 16     # videos fetched, and files searched, at the same time

# Also ordinary words, first names or other things: only taken next to a word such as "application"
UNSURE = set("""Signal Threads Notion Claude Brave Libération Flo Lime Bolt Picard Calm Booking Mistral Plex Opera Slack Indeed Kayak Lydia Audible Leclerc Livi Windy
    Zoom Steam Carrefour Fortuneo Gemini Clue PAP ADN Arte Mappy Yuka Molotov Mastodon Outlook OCS Hinge Bumble Copilot Canva Binance Discord Twitch Kindle Orange""".split()) \
    | {"Le Monde", "L'Équipe", "La Poste", "Orange et moi", "France Info", "Veepee"}
# Nearly always the ordinary word, even then
NEVER = {"Le Monde", "L'Équipe", "Notion", "Signal", "Brave", "PAP", "Libération", "Claude", "Calm", "Clue"}
NEAR = re.compile(r"\b(applis?|applications?|apps?|télécharge\w*|installe\w*|site|logiciel|smartphone|téléphone)\b", re.I)
COMMAND = re.compile(r"\b(ouvr\w+|lance\w*|(va|vas|allez|aller|vais|retourne\w*) (sur|dans)|ferme\w*|affiche\w*)\W+(\S+\W+){0,3}$", re.I)
# How the subtitles write names that they hear badly
WRITTEN = {"WhatsApp": ["what's app", "whats app", "whatsap", "watsapp", "wathsapp", "watsap"], "TikTok": ["tik tok", "tic toc", "tiktoc"],
           "YouTube": ["you tube"], "Snapchat": ["snap chat"], "LinkedIn": ["linked in", "linkedine"], "Airbnb": ["air bnb", "airbnb", "air b&b"],
           "Doctolib": ["docto lib", "docteur lib"], "Leboncoin": ["le bon coin"], "ChatGPT": ["chat gpt", "tchat gpt", "chatgpt"], "PayPal": ["pay pal"],
           "Duolingo": ["duo lingo"], "BlaBlaCar": ["bla bla car", "blabla car"], "Google Maps": ["google map"], "CapCut": ["cap cut"], "Decathlon": ["décathlon"],
           "Disney Plus": ["disney +", "disney+"], "Canal Plus": ["canal +", "canal+"], "Flashscore": ["flash score"], "DuckDuckGo": ["duck duck go"],
           "Uber Eats": ["uber eat", "ubereats"], "Kahoot": ["kahout", "kahoute"], "Wikipédia": ["wikipedia"], "Pokémon Go": ["pokemon go"], "Bluesky": ["blue sky"],
           "SoundCloud": ["sound cloud"], "BeReal": ["be real"], "Too Good To Go": ["to good to go"], "Trustpilot": [], "Impots.gouv": ["impôts.gouv", "impots.gouv.fr"]}


def app_list():
    lines = (store.REPO / "training/sentences/apps.txt").read_text().splitlines()
    return [l.removeprefix("* ") for l in lines if l and not l.startswith("#")]


def pattern():
    written = {n.lower(): n for n in app_list()} | {w: n for n, ws in WRITTEN.items() if n in app_list() for w in ws}
    return written, re.compile(r"(?<![\w-])(" + "|".join(re.escape(w) for w in sorted(written, key=len, reverse=True)) + r")(?![\w-])", re.I)


def read(path):
    """Every app name said in one text file, with the words around it and their times."""
    import pyarrow.parquet as parquet
    written, names = pattern()
    found = []
    for row in parquet.read_table(path, columns=["id", "transcript", "length"]).to_pylist():
        if not row["transcript"] or not SHORTEST <= (row["length"] or 0) <= LONGEST:
            continue
        said = [((s["start"] + w["t"]) / 1000, w["w"].strip()) for s in json.loads(row["transcript"]) for w in s.get("words") or []]
        said = [(t, w) for t, w in said if w and not w.startswith("[")]
        text, at = "", []
        for _, w in said:
            at.append(len(text))
            text += w + " "
        for m in names.finditer(text):
            name = written[m[1].lower()]
            first = max(i for i, a in enumerate(at) if a <= m.start())
            last = max(i for i, a in enumerate(at) if a < m.end())
            if name in NEVER:
                continue
            around = " ".join(w for _, w in said[max(0, first - 6):last + 5])
            if name in UNSURE and not NEAR.search(around) or last + 1 >= len(said):
                continue
            # From the longest silence in the 4 seconds before, to the longest in the 3 seconds after
            before = [i for i in range(max(1, first - 14), first) if 1 <= said[first][0] - said[i][0] <= 4]
            after = [i for i in range(last + 2, min(len(said), last + 14)) if 1 <= said[i][0] - said[last][0] <= 3.5]
            if not before or not after:
                continue
            start = max(before, key=lambda i: said[i][0] - said[i - 1][0])
            end = max(after, key=lambda i: said[i][0] - said[i - 1][0])
            if said[end][0] - said[start][0] > 8:
                continue
            found.append({"video": row["id"], "shard": path.stem, "app": name, "written": m[1], "start": round(said[start][0], 2), "end": round(said[end][0], 2),
                          "subtitles": " ".join(w for _, w in said[start:end]), "command": bool(COMMAND.search(text[max(0, m.start() - 60):m.start()]))})
    return found


def choose(folder):
    with ProcessPoolExecutor(WORKERS) as pool:
        found = [x for part in pool.map(read, sorted(Path(folder).glob("*.parquet"))) for x in part]
    held = set((store.HOME / "training/sentences/heldout.txt").read_text().split("\n"))
    r = random.Random(0)
    r.shuffle(found)
    # Said like a command first, then misspelled by the subtitles: names that a machine hears badly
    found.sort(key=lambda x: (not x["command"], x["written"].lower() == x["app"].lower()))
    by_app, videos, chosen = collections.defaultdict(list), set(), []
    for x in found:
        by_app[x["app"]].append(x)
    order = sorted(by_app, key=lambda a: -len(by_app[a]))
    turns = [a for a in order if a in held] * PER_APP + [a for a in order if a not in held] * PER_APP      # the names kept out of training are rare: all of them first
    for app in turns:
        x = next((x for x in by_app[app] if x["video"] not in videos), None)
        if x and len(chosen) < COUNT:
            videos.add(x["video"])
            chosen.append(x | {"held_out": app in held, "id": f"names-{len(chosen):03}"})
    OUT.mkdir(exist_ok=True)
    store.save(OUT / "candidates.json", chosen)
    print(len(found), "times an app name,", len(chosen), "chosen,", len({x["app"] for x in chosen}), "apps,", len({x["shard"] for x in chosen}), "files.",
          f"Like a command {sum(x['command'] for x in chosen) / len(chosen):.0%}, kept out of training {sum(x['held_out'] for x in chosen) / len(chosen):.0%}")


class Remote:
    """Reads parts of one big file over one connection."""

    def __init__(self, url):
        self.url, self.open = url, None

    def connect(self):
        first = urllib.parse.urlsplit(self.url)
        ask = http.client.HTTPSConnection(first.netloc, timeout=60)
        ask.request("HEAD", first.path)
        self.at = urllib.parse.urlsplit(urllib.parse.urljoin(self.url, ask.getresponse().headers["Location"]))
        ask.close()
        self.open = http.client.HTTPSConnection(self.at.netloc, timeout=60)

    def read(self, start, size):
        for attempt in range(5):
            try:
                if not self.open:
                    self.connect()
                self.open.request("GET", f"{self.at.path}?{self.at.query}", headers={"Range": f"bytes={start}-{start + size - 1}"})
                answer = self.open.getresponse()
                data = answer.read()
                if answer.status == 416:
                    return b""
                if answer.status == 206:
                    return data
                problem = f"status {answer.status}"
            except (OSError, http.client.HTTPException) as e:
                problem = repr(e)
            self.open = None            # the address of the file expires: ask for a new one
            time.sleep(2 ** attempt)
        raise SystemExit(f"{self.url}: {problem}")


def label(block):
    """(name, size) of a file inside a tar."""
    assert block[257:262] == b"ustar", "not the start of a file"
    size = block[124:136]
    return block[:100].rstrip(b"\0").decode(), int.from_bytes(size[1:], "big") if size[0] & 0x80 else int(size.strip(b"\0 ") or b"0", 8)


def places(job):
    """{video: (start, size)} in one sound file. Its videos are in the order of their names: stop after the last one wanted."""
    shard, wanted = job
    remote, at, found = Remote(f"{SOUND}{shard}.tar"), 0, {}
    ahead, start = b"", 0
    while len(found) < len(wanted):
        if not start <= at <= start + len(ahead) - 512:
            ahead, start = remote.read(at, 65536), at       # often holds the text, then the label of the sound
        block = ahead[at - start:at - start + 512]
        if len(block) < 512 or not block.strip(b"\0"):
            break
        name, size = label(block)
        if name.endswith(".webm"):
            video = Path(name).stem
            if video in wanted:
                found[video] = (at + 512, size)
            if video > max(wanted):
                break
        at += 512 + (size + 511) // 512 * 512
    return shard, found


def cut(job):
    """Fetches one video, keeps its sentence as cad reads sounds (16 kHz, one channel), and deletes the video."""
    x, (start, size) = job
    file = OUT / "clips" / f"{x['id']}.wav"
    with tempfile.NamedTemporaryFile(suffix=".webm") as video:
        remote = Remote(f"{SOUND}{x['shard']}.tar")
        for i in range(0, size, 8 << 20):
            video.write(remote.read(start + i, min(8 << 20, size - i)))
        video.flush()
        part = file.with_suffix(".part")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(max(0, x["start"] - 0.15)), "-i", video.name, "-t", str(round(x["end"] - x["start"] + 0.15, 2)),
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", str(part)], check=True)
        part.replace(file)
    return size


def fetch(shards=None):
    chosen = json.loads((OUT / "candidates.json").read_text())
    (OUT / "clips").mkdir(exist_ok=True)
    left = [x for x in chosen if not (OUT / "clips" / f"{x['id']}.wav").exists() and (not shards or x["shard"] in shards)]
    known = json.loads((OUT / "places.json").read_text()) if (OUT / "places.json").exists() else {}
    wanted = collections.defaultdict(set)
    for x in left:
        if x["video"] not in known:
            wanted[x["shard"]].add(x["video"])
    began, cuts = time.time(), []
    with ThreadPoolExecutor(FILES) as finding, ThreadPoolExecutor(WORKERS) as cutting:
        ready = lambda videos: cuts.extend(cutting.submit(cut, (x, known[x["video"]])) for x in left if x["video"] in videos)
        ready(set(known))
        for done in as_completed([finding.submit(places, job) for job in wanted.items()]):      # small reads, one after the other in each file
            shard, found = done.result()
            known |= found
            store.save(OUT / "places.json", known)
            ready(set(found))
            print(f"{shard}: {len(found)} videos located, {time.time() - began:.0f} s", flush=True)
        sizes = [c.result() for c in cuts]
    missing = [x["id"] for x in left if x["video"] not in known]
    print(f"{len(sizes)} clips, {sum(sizes) / 1e9:.1f} GB read, {time.time() - began:.0f} s. Not found: {missing}")


def compare(program, cohere, gigaam):
    """What two other models hear. TinyASR is left out: it is the one that this set measures."""
    chosen = [x for x in json.loads((OUT / "candidates.json").read_text()) if (OUT / "clips" / f"{x['id']}.wav").exists()]
    with tempfile.TemporaryDirectory() as folder:
        def listen(job):
            name, model, part, options = job
            files = Path(folder) / f"{name}-{part}.txt"
            files.write_text("".join(f"{OUT / 'clips' / x['id']}.wav\n" for x in chosen[part::2]))
            done = subprocess.run([program, "-q", "-m", model, "-l", "fr", *options, "--timestamps", "none", "--backend", "cpu", "--threads", "3", "--batch", files, "--batch-jsonl"],
                                  capture_output=True, text=True, check=True)
            return name, {Path(d["file"]).stem: d.get("text", "") for d in map(json.loads, done.stdout.splitlines()) if "file" in d}
        heard = collections.defaultdict(dict)
        for name, model, options in (("cohere", cohere, ["--style", "verbatim"]), ("gigaam", gigaam, [])):      # one model at a time in memory, in two halves
            with ThreadPoolExecutor(2) as pool:
                for _, texts in pool.map(listen, [(name, model, part, options) for part in (0, 1)]):
                    heard[name] |= texts
    count = collections.Counter()
    for x in chosen:
        x |= {name: heard[name][x["id"]] for name in ("cohere", "gigaam")}
        x["heard_by"] = sum(named(x[model], [x["app"], *WRITTEN.get(x["app"], [])]) for model in ("cohere", "gigaam"))
        count[x["heard_by"]] += 1
    store.save(OUT / "compared.json", chosen)
    print(f"{len(chosen)} clips. The name is heard by both models {count[2] / len(chosen):.0%}, by one {count[1] / len(chosen):.0%}, by none {count[0] / len(chosen):.0%}")


def finish():
    """The set for cad: the clips of sorted.json that are kept, and those where the user hears the name (cad hear)."""
    import open_sets
    from cad import hear
    sorted_, heard = json.loads((OUT / "sorted.json").read_text()), hear.answers("app-names")
    kept, clips = [x for x in json.loads((OUT / "compared.json").read_text()) if heard.get(x["id"], sorted_[x["id"]] == "kept") is True], []
    for old in OUT.glob("names-*.wav"):
        old.unlink()
    for x in kept:
        shutil.copy(OUT / "clips" / f"{x['id']}.wav", OUT)
        clips.append({"id": x["id"], "lang": "fr", "text": x["app"], "spellings": [x["app"], *WRITTEN.get(x["app"], [])], "held_out": x["held_out"]})
    store.build_rules()
    # What the rules do on the sentence: Cohere's text, or the subtitles when Cohere missed the name
    said = [{"id": x["id"], "text": x["cohere"] if named(x["cohere"], [x["app"], *WRITTEN.get(x["app"], [])]) else x["subtitles"]} for x in kept]
    store.save(OUT / "expected.json", open_sets.expected(said))
    store.save(OUT / "clips.json", clips)
    print(f"{len(clips)} clips, {len({c['text'] for c in clips})} apps, {sum(c['held_out'] for c in clips)} clips with {len({c['text'] for c in clips if c['held_out']})} names kept out of training")


if __name__ == "__main__":
    if sys.argv[1:2] == ["choose"] and len(sys.argv) == 3:
        choose(sys.argv[2])
    elif sys.argv[1:2] == ["fetch"]:
        fetch(sys.argv[2:])
    elif sys.argv[1:2] == ["compare"] and len(sys.argv) == 5:
        compare(*sys.argv[2:])
    elif sys.argv[1:] == ["finish"]:
        finish()
    else:
        sys.exit(__doc__)
