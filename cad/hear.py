"""cad hear: the clips where only the user's ear can decide, whatever the subject.
An agent writes ~/cadence-models/to-hear/<subject>.json, a list of {"id", "sound": path of a WAV, "question"}: a question answered by yes or no.
The answers go in <subject>.answers.json: {id: true, false, or what the user typed}."""
import json, shutil, subprocess
from pathlib import Path
from . import store

FOLDER = store.HOME / "to-hear"
ANSWERS = ".answers.json"


def answers(subject, folder=None):
    path = (folder or FOLDER) / f"{subject}{ANSWERS}"
    return json.loads(path.read_text()) if path.exists() else {}


def waiting(folder=None):
    """{subject: clips without an answer}, the oldest subject first."""
    lists = [p for p in (folder or FOLDER).glob("*.json") if not p.name.endswith(ANSWERS)]
    left = {}
    for path in sorted(lists, key=lambda p: p.stat().st_mtime):
        done = answers(path.stem, folder)
        if clips := [c for c in json.loads(path.read_text()) if c["id"] not in done]:
            left[path.stem] = clips
    return left


def save(subject, clip, typed, folder=None):
    """y or n, in English or French. Anything else is kept as it was typed: "yes, but they say djaou"."""
    answer = {"y": True, "yes": True, "o": True, "oui": True, "n": False, "no": False, "non": False}.get(typed.lower(), typed)
    store.save((folder or FOLDER) / f"{subject}{ANSWERS}", answers(subject, folder) | {clip["id"]: answer})


def play(sound):
    player = shutil.which("paplay") or shutil.which("aplay")
    if not player:
        raise store.Problem("No paplay or aplay to play the sound")
    if not Path(sound).exists():
        raise store.Problem(f"This sound is missing: {sound}")
    if subprocess.run([player, str(sound)], capture_output=True).returncode:
        raise store.Problem(f"This sound cannot be played: {sound}")
