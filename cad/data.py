"""Describes the training data (D107) and says if it is varied enough (D112), from the lists written by training/data/prepare.py."""
import hashlib, json, re, subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
import numpy as np
from . import store
from .lab import HESITATIONS, scored, words

FOLDER = store.HOME / "training/data"               # one folder per work, copied from the server: lists/ and voices/
# Texts of FLEURS, dev part, and the file where the statistics are saved
LANGUAGES = {"fr": (store.HOME / "training/validation.txt", "dataset_stats.json"), "en": (store.HOME / "training/validation-en.txt", "dataset_stats-en.json")}
HELD_OUT = store.HOME / "training/heldout-videos.txt"     # the videos of the test set youtube-dev, never in training (D134)
SENTENCES = store.HOME / "training/sentences/sentences.jsonl"
APPS = store.REPO / "training/data/apps.txt"
PER_VIDEO = 120                                      # seconds, over all servers together
SAME_VOICE = 0.55                                    # two clips closer than this: same person. Rough
GROUPS = {   # name: (value of a clip, [(group, below)]). Starting limits, to adjust after the first hour
    "Background": (lambda c: c["background"], [("noisy", 3.0), ("medium", 3.5), ("quiet", 9)]),
    "Length": (lambda c: c["seconds"], [("under 3 s", 3), ("3 to 10 s", 10), ("over 10 s", 1e9)]),
    "Speed": (lambda c: len(c["text"].split()) / c["speech"] if c["speech"] >= 1 and c["text"] else None,
              [("slow", 2.5), ("normal", 5), ("fast", 1e9)])}


def by_language(folders):
    """The works of each language, which are never described together. The names of the lists begin with it: fr000-00000000.jsonl"""
    found = {}
    for f in folders:
        langs = {path.name[:2] for path in (f / "lists").glob("*.jsonl")}
        if len(langs) != 1 or not langs <= set(LANGUAGES):
            raise store.Problem(f"{f}: one language expected, found {', '.join(sorted(langs)) or 'no finished list'}")
        found.setdefault(langs.pop(), []).append(f)
    return dict(sorted(found.items(), reverse=True))


def held_out():
    return {l for l in HELD_OUT.read_text().splitlines() if not l.startswith("#")} if HELD_OUT.exists() else set()


def read(folders):
    """The clips of all the folders together: none twice, none of the videos kept for a test, and the limit per video on the total (D116)."""
    clips, seen, twice, video, over = [], set(), 0, Counter(), 0
    lists = [json.loads(line) for f in folders for path in sorted((f / "lists").glob("*.jsonl")) for line in path.read_text().splitlines()]
    if not lists:
        raise store.Problem(f"No finished list in {', '.join(map(str, folders))}")
    aside, everything = held_out(), len(lists)
    lists = [c for c in lists if c["video"] not in aside]
    for c in sorted(lists, key=lambda c: hashlib.sha256(c["id"].encode()).digest()):
        if c["id"] in seen:
            twice += 1
        elif video[c["video"]] + c["seconds"] > PER_VIDEO + 1:
            over += 1
        else:
            seen.add(c["id"])
            video[c["video"]] += c["seconds"]
            clips.append(c)
    prints = {}
    for f in folders:
        for path in sorted((f / "voices").glob("*.npz")):
            with np.load(path) as z:
                prints.update(zip(z["ids"].tolist(), z["prints"].astype(np.float32)))
    return clips, prints, {"twice": twice, "kept for a test": everything - len(lists), "over the limit per video": over}


def vocabulary(lang):
    """Every word of the clips kept in this language, written as cad run compares them (D132). Empty without training data."""
    aside = held_out()
    texts = {c["text"] for path in FOLDER.glob(f"*/lists/{lang}*.jsonl") for line in path.read_text().splitlines() if (c := json.loads(line))["kept"] and c["video"] not in aside}
    if lang == "fr" and SENTENCES.exists():         # said by the generated voices
        texts |= {json.loads(line)["text"] for line in SENTENCES.read_text().splitlines()}
    return {w for t in texts for w in scored(t, lang)}


def voices(prints):
    """Roughly how many people: each clip joins the closest voice already found, or starts a new one."""
    centres, lengths, n = np.zeros((0, 1), np.float32), np.zeros(0, np.float32), 0
    for p in prints:
        best = int((near := centres[:n] @ p / lengths[:n]).argmax()) if n else None
        if n and near[best] >= SAME_VOICE:
            centres[best] += p
        else:
            if n == len(centres):       # room for twice as many: copying at each new voice takes minutes on 100 h
                centres = np.concatenate([centres.reshape(-1, len(p)), np.zeros((max(n, 64), len(p)), np.float32)])
                lengths = np.concatenate([lengths, np.zeros(max(n, 64), np.float32)])
            best, n = n, n + 1
            centres[best] = p
        lengths[best] = np.linalg.norm(centres[best])
    return n


def group(name, clip):
    value, limits = GROUPS[name]
    v = value(clip)
    return None if v is None else next(g for g, below in limits if v < below)


def actions(texts, apps):
    """What the Kotlin rules would do with each text."""
    done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.SaidKt"], capture_output=True, text=True, encoding="utf-8",
                          input="".join(json.dumps({"apps": {a: [] for a in apps}, "said": t}) + "\n" for t in texts))
    if done.returncode:
        raise store.Problem(f"The Kotlin rules stopped:\n{done.stderr[-1500:]}")
    return [json.loads(line).get("action") for line in done.stdout.splitlines()]


def describe(clips, prints, validation, apps, act=actions, lang="fr"):
    seconds = lambda some: sum(c["seconds"] for c in some)
    share = lambda part, whole: seconds(part) / seconds(whole) if whole else None
    size = lambda some: {"hours": seconds(some) / 3600, "clips": len(some)}
    kept = [c for c in clips if c["kept"]]
    if not kept:
        raise store.Problem("No clip was kept")
    s = {"clips": len(kept), "hours_checked": seconds(clips) / 3600, "hours_kept": seconds(kept) / 3600,
         "kept": share(kept, clips),
         "why": {why: share([c for c in clips if c["why"] == why], clips) for why, _ in Counter(c["why"] for c in clips).most_common()},
         "source": {f: share([c for c in kept if c["file"].startswith(f)], kept) for f in sorted({c["file"].split("-")[0] for c in kept})}}
    video = Counter()
    for c in kept:
        video[c["video"]] += c["seconds"]
    s |= {"videos": len(video), "biggest_videos": sum(v for _, v in video.most_common(10)) / seconds(kept),
          "voices": voices([prints[c["id"]] for c in kept if c["speech"] >= 1.5 and c["id"] in prints])}
    biggest = {v for v, _ in video.most_common(10)}
    s["groups"], s["rejected"] = {}, {}
    s["sizes"] = {"10 biggest videos": size([c for c in kept if c["video"] in biggest])}       # the totals behind the shares
    s["checked"] = {g: size([c for c in clips if group("Length", c) == g])["hours"] for g, _ in GROUPS["Length"][1]}
    dropped = [c for c in clips if not c["kept"]]
    s["lost"] = {g: share([c for c in dropped if group("Length", c) == g], dropped) for g, _ in GROUPS["Length"][1]}
    for name, (_, limits) in GROUPS.items():
        known = [c for c in kept if group(name, c)]
        s["sizes"][name] = {g: size([c for c in known if group(name, c) == g]) for g, _ in limits}
        s["groups"][name] = {g: share([c for c in known if group(name, c) == g], known) for g, _ in limits} if known else {}
        if name != "Speed":     # a rejected clip has no text
            s["rejected"][name] = {g: 1 - share([c for c in some if c["kept"]], some) for g, _ in limits
                                   if (some := [c for c in clips if group(name, c) == g])}
    texts = [words(c["text"], lang) for c in kept]
    known = {w for t in texts for w in t}
    asked = [w for line in validation for w in words(line, lang)]
    hesitates = [bool(HESITATIONS & set(re.findall(r"\w+", c["text"].lower()))) or any(a == b for a, b in zip(t, t[1:])) for c, t in zip(kept, texts)]
    s |= {"different_words": len(known), "validation_words_seen": sum(w in known for w in asked) / len(asked) if asked else None,
          "hesitations": sum(hesitates) / len(kept), "validation_words": [sum(w in known for w in asked), len(asked)]}
    s["sizes"]["Hesitations"] = size([c for c, h in zip(kept, hesitates) if h])
    s["actions"] = dict(Counter(a for a in act([c["text"] for c in kept], apps) if a).most_common())
    s["apps"] = dict(Counter(a for a in apps for c in kept if re.search(rf"\b{re.escape(a)}\b", c["text"], re.I)).most_common())
    s["alerts"] = alerts(s)
    return s


def checks(s):
    """The limits of step3.md: (name, value, limit, whether the limit is a minimum). Those on commands are for the generated voices, not for ordinary speech."""
    g = s["groups"]
    speed = max(g["Speed"], key=g["Speed"].get, default=None)
    found = [("Under 3 s", g["Length"].get("under 3 s", 0), 0.2, True),
             ("Noisy", g["Background"].get("noisy", 0), 0.2, True),
             (f"{speed} speed".capitalize(), g["Speed"].get(speed), 0.8, False),
             ("Words covered", s["validation_words_seen"], 0.95, True),
             ("Hesitations", s["hesitations"], 0.05, True),
             ("10 biggest videos", s["biggest_videos"], 0.05, False)]
    return [c for c in found if c[1] is not None]


def right(value, limit, least):
    return value >= limit if least else value <= limit


def percent(value, limit=None):
    """With decimals when the value would look equal to its limit without being so."""
    decimals = 0
    while limit is not None and value != limit and decimals < 3 and f"{value:.{decimals}%}" == f"{limit:.{decimals}%}":
        decimals += 1
    return f"{value:.{decimals}%}"


MEANING = {"Under 3 s": "Too few short clips", "Noisy": "Too few noisy clips", "Words covered": "Too few of the validation words are in the data",
           "Hesitations": "Too few clips with hesitations or repeated words", "10 biggest videos": "The 10 biggest videos take too many hours"}


def alerts(s):
    found = [f"{MEANING.get(name, f'Too much {name.lower()}')}: {percent(value, limit)}, {limit:.0%} at {'least' if least else 'most'}"
             for name, value, limit, least in checks(s) if not right(value, limit, least)]
    r = s["rejected"]["Background"]
    if r.get("noisy", 0) > 2 * r.get("quiet", 1):
        found.append("Noisy clips are rejected twice as often as quiet ones")
    return found


def sources(lang, folders):
    """A fingerprint of everything the statistics depend on. By content: a copy from a server changes the dates."""
    validation, code = LANGUAGES[lang][0], store.REPO / "app"
    return {"clips": store.digest(*(p for f in folders for kind in ("lists/*.jsonl", "voices/*.npz") for p in f.glob(kind))),
            "validation words": store.digest(validation) if validation.exists() else None,
            "app names": store.digest(APPS),
            "videos kept for a test": store.digest(HELD_OUT) if HELD_OUT.exists() else None,
            "rules": store.digest(*(p for part in ("rules", "replay") for p in (code / part / "src/main").rglob("*.kt"))),
            "calculation": store.digest(Path(__file__), Path(__file__).with_name("lab.py"))}


def saved(lang, folders, everything=True):
    """Where the statistics are kept, the ones there, and what changed since: nothing when they are up to date."""
    name = Path(LANGUAGES[lang][1])
    path = folders[0].parent / (name if everything else f"{name.stem}-only-{'+'.join(sorted(f.name for f in folders))}.json")
    try:
        old = json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        old = {}
    now, before = sources(lang, folders), old.get("sources")
    return path, old, now, [k for k in now if now[k] != before.get(k)] if before else ["first time"]


def report(lang, folders, path, now):
    """Calculates the statistics and keeps them, with the fingerprint taken before the lists were read."""
    validation = LANGUAGES[lang][0]
    clips, prints, removed = read(folders)
    apps = [a for a in APPS.read_text().splitlines() if a and not a.startswith("#")]
    s = describe(clips, prints, validation.read_text().splitlines() if validation.exists() else [], apps, lang=lang)
    s |= {"removed": removed, "sources": now, "calculated": datetime.now().isoformat(timespec="minutes")}
    store.save(path, s)
    return s
