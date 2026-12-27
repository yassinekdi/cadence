"""The real sessions saved by the app (D74): delays, missed commands, and where the samples are.
Nothing said is read from the sessions set aside for the test set (D75): only their times and the number of actions."""
import json, re, subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from . import store

COLLECTED = store.HOME / "collected"
SEEN = store.LAB / "phone.json"    # what the phone looked like the last time it was plugged in
TARGET_MS = 300                      # D45
ADB = Path.home() / "android-sdk/platform-tools/adb"
FILES = "/sdcard/Android/data/cadence.phone/files/collected"


def set_aside():
    path = COLLECTED / "set-aside.txt"
    if not path.exists():
        raise store.Problem(f"The list of sessions set aside is missing: {path}")
    return set(re.findall(r"\d{13}", path.read_text()))


def state(name, aside):
    """Sessions copied after the last sorting are not in a set yet: they could belong to the test set."""
    return "set aside" if name in aside else "not sorted" if aside and name > max(aside) else "usable"


def read(path, aside):
    """The numbers of one session. Its texts are never kept."""
    events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    ran, sentences = 0, []
    for e in events:
        if e["type"] == "step" and e["answer"] != "app_not_found":
            ran += 1
        elif e["type"] == "over":
            sentences.append(ran)
            ran = 0
    late = [e["late_ms"] for e in events if "late_ms" in e]
    wav = path.with_suffix(".wav")
    return {"name": path.stem, "date": datetime.fromtimestamp(int(path.stem) / 1000), "state": state(path.stem, aside),
            "seconds": max(0, wav.stat().st_size - 44) / 32000 if wav.exists() else None,
            "ran": sentences + [ran], "behind": max(late, default=None), "late": sum(x > TARGET_MS for x in late), "texts": len(late),
            "steps": [{"paused": e["at_pause"], "speech": e["word_to_text_ms"], "waited": e.get("waited_ms"), "rules": e["text_to_decision_ms"],
                       "action": e["decision_to_action_ms"], "total": e["total_ms"]} for e in events if e["type"] == "step" and e["answer"] != "app_not_found"]}


def missed(tries, runs):
    """An estimate: commands that were started in a sentence, minus the actions that ran in it."""
    return sum(max(0, t - r) for t, r in zip(tries, runs))


def sessions():
    if not COLLECTED.exists():
        return []
    aside = set_aside()
    all_ = [read(p, aside) for p in sorted(COLLECTED.glob("*.jsonl")) if p.stem.isdigit()]
    usable = [s for s in all_ if s["state"] == "usable"]
    if usable:
        store.build_rules()
        done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.TriesKt", *(str(COLLECTED / f"{s['name']}.jsonl") for s in usable)],
                              capture_output=True, text=True, encoding="utf-8")
        if done.returncode:
            raise store.Problem(f"The Kotlin rules stopped:\n{done.stderr[-1500:]}")
        for s, line in zip(usable, done.stdout.splitlines(), strict=True):
            found = json.loads(line)["sentences"]
            tries = [x["tries"] for x in found]
            s["tries"], s["missed"], s["missed_today"] = sum(tries), missed(tries, s["ran"]), missed(tries, [x["runs"] for x in found])
    return all_


def delays(all_):
    """The times of a word can be wrong: a negative one is left out."""
    steps = [t for s in all_ for t in s["steps"]]
    good = [t for t in steps if t["total"] is not None and t["speech"] is not None and t["speech"] >= 0 and t["total"] >= 0]
    return good, len(steps) - len(good)


def adb(serial, *command):
    return subprocess.run([ADB, *(["-s", serial] if serial else []), *command], capture_output=True, text=True, timeout=15)


def look(device=None):
    """What is on the phone now, or the last time it was plugged in. None if it was never seen."""
    try:
        found = [l.split()[0] for l in adb(None, "devices").stdout.splitlines()[1:] if l.split()[1:2] == ["device"]]
        serial = device if device in found else None if device else next((d for d in found if not d.startswith("emulator-")), None)
        if serial:
            listed = adb(serial, "shell", f"ls {FILES} 2>/dev/null")
            settings = adb(serial, "shell", "run-as cadence.phone cat shared_prefs/settings.xml")
            if "unknown package" not in settings.stdout + settings.stderr:
                switch = re.search(r'name="collect" value="(\w+)"', settings.stdout)
                state = {"at": datetime.now().isoformat(timespec="minutes"), "waiting": len(re.findall(r"^\d+\.jsonl\s*$", listed.stdout, re.M)),
                         "saving": bool(switch and switch[1] == "true")}
                if not serial.startswith("emulator-"):
                    store.LAB.mkdir(exist_ok=True)
                    SEEN.write_text(json.dumps(state))
                return {**state, "now": True}
    except (OSError, subprocess.TimeoutExpired):
        pass
    return {**json.loads(SEEN.read_text()), "now": False} if SEEN.exists() and not device else None


def samples(all_):
    return Counter(s["state"] for s in all_)
