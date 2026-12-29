"""Versions, recordings and results: where they are and how they are read."""
import hashlib, json, subprocess, tomllib
from pathlib import Path

REPO = Path(__file__).parent.parent
HOME = Path.home() / "cadence-models"
LAB = HOME / "lab"                          # what was heard: never in git
HISTORY = REPO / "results" / "lab.jsonl"    # scores only: in git
VERSIONS = REPO / "versions"
SETS = {"noisy": "audio-user-noisy", "quiet": "audio-user-quiet",
        # Open French sets, from eval/speech/open_sets.py, and fast_noisy.py for youtube-dev. dev: to choose between versions. final: for the last score only (D125)
        **{name: f"audio-{name}" for name in ("massive-dev", "massive-final", "fleurs-dev", "fleurs-final", "youtube-dev")},
        "names": "audio-names",         # real voices saying app names, from eval/speech/real_names.py
        "names-voices": "audio-names-voices"}   # generated voices saying the names kept out of training, from training/run/measure.py

SESSIONS = HOME / "collected/labels.json"
RULES = f"{REPO}/app/replay/build/install/replay/lib/*"    # the Kotlin rules, for java -cp


class Problem(Exception):
    """Something the user can fix: shown without a traceback."""


def names():
    return sorted(p.stem for p in VERSIONS.glob("*.toml"))


def version(name):
    path = VERSIONS / f"{name}.toml"
    if not path.exists():
        raise Problem(f"No version called {name}. There is: {', '.join(names())}")
    return {"name": name, **tomllib.loads(path.read_text())}


def recordings(name):
    """The clips of a set, each with the expected actions. "sessions": the training sessions of the phone that are written down (D93)."""
    ready = [s for s, f in SETS.items() if (HOME / f / "clips.json").exists()] + (["sessions"] if SESSIONS.exists() else [])
    if name not in ready:
        raise Problem(f"No recordings called {name}. There is: {', '.join(ready)}")
    if name == "sessions":
        return [{"id": n, "lang": "fr", "sound": str(SESSIONS.parent / f"{n}.wav"), "text": " ".join(c["said"] for c in x["commands"]),
                 "expect": [{**c["expect"], "at": c["at"]} for c in x["commands"]]}
                for n, x in json.loads(SESSIONS.read_text()).items() if x.get("done", True)]
    folder = HOME / SETS[name]
    if not (folder / "expected.json").exists():
        raise Problem(f"The expected actions are missing: {folder / 'expected.json'}")
    expected = json.loads((folder / "expected.json").read_text())
    clips = json.loads((folder / "clips.json").read_text())
    missing = [c["id"] for c in clips if c["id"] not in expected]
    if missing:
        raise Problem(f"No expected action for {', '.join(missing)}")
    return [{**c, "sound": str(folder / f"{c['id']}.wav"), **expected[c["id"]]} for c in clips]


def build_rules():
    built = subprocess.run([REPO / "app/gradlew", "-q", "-p", REPO / "app", ":replay:installDist"], capture_output=True, text=True)
    if built.returncode:
        raise Problem(f"The Kotlin rules did not build:\n{built.stderr[-1500:]}")


def save(path, value):
    """Never leaves half a file if it is interrupted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, ensure_ascii=False))
    part.replace(path)


def digest(*paths):
    """Short fingerprint of files, to see later whether two results used the same ones."""
    total = hashlib.sha256()
    for path in sorted(map(Path, paths)):
        total.update(path.name.encode())
        with path.open("rb") as f:
            total.update(hashlib.file_digest(f, "sha256").digest())
    return total.hexdigest()[:10]


def code():
    git = lambda *a: subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, check=True).stdout.strip()
    return {"commit": git("rev-parse", "--short", "HEAD"), "changed": bool(git("status", "--porcelain", "--", "app", "cad", "versions")),
            "rules": digest(*(REPO / "app/rules/src/main").rglob("*.kt"))}


def history():
    return [json.loads(line) for line in HISTORY.read_text().splitlines()] if HISTORY.exists() else []


def remember(results):
    HISTORY.parent.mkdir(exist_ok=True)
    with HISTORY.open("a") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
