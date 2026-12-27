"""The real sessions saved by the app (D74): delays, missed commands, and where the samples are.
Nothing said is read from the sessions set aside for the test set (D75): only their times and the number of actions."""
import hashlib, json, re, subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from . import store

COLLECTED = store.HOME / "collected"
SEEN = store.LAB / "phone.json"    # what the phone looked like the last time it was plugged in
LAST_USED = "1798326146840"          # the 13th session
TARGET_MS = 300                      # D45
ADB = Path.home() / "android-sdk/platform-tools/adb"
FILES = "/sdcard/Android/data/cadence.phone/files/collected"


def set_aside():
    path = COLLECTED / "set-aside.txt"
    if not path.exists():
        raise store.Problem(f"The list of sessions set aside is missing: {path}")
    return set(re.findall(r"\d{13}", path.read_text()))


def state(name, aside):
    """The draw of the test set (D92): from the name, so that nobody picks. The first sessions were used to fix the app."""
    drawn = name > LAST_USED and int(hashlib.sha256(name.encode()).hexdigest(), 16) % 10 < 3
    return "set aside" if drawn or name in aside else "usable"


def labels_file(name, aside):
    """What was really said. The test set has its own file, that only cad reads: nobody who writes the rules opens it."""
    return COLLECTED / ("labels-test.json" if state(name, aside) == "set aside" else "labels.json")


def labels(aside):
    """{session: commands}, for the sessions that are written down."""
    found = {}
    for path in {COLLECTED / "labels.json", COLLECTED / "labels-test.json"}:
        if path.exists():
            found.update({n: x["commands"] for n, x in json.loads(path.read_text()).items() if x.get("done", True)})
    return found


def compare(commands, did):
    """How many commands the app knows, how many ran in the right order, and how many actions ran. Commands may have been corrected
    while talking, so the order counts and not the time."""
    key = lambda a: (a["action"], (a.get("name") or "").replace("\xa0", " "))
    known = store.version("v0")["rules"]["actions"]
    want, got = [key(c["expect"]) for c in commands if c["expect"].get("action") in known], [key(a) for a in did]
    best = [[0] * (len(got) + 1) for _ in range(len(want) + 1)]
    for i, w in enumerate(want):
        for j, g in enumerate(got):
            best[i + 1][j + 1] = best[i][j] + 1 if w == g else max(best[i][j + 1], best[i + 1][j])
    return {"commands": len(want), "right": best[-1][-1], "ran": len(got)}


def read(path, aside, commands=None):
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
    did = [{"action": e["answer"], "name": e.get("name")} for e in events if e["type"] == "step" and e["answer"] != "app_not_found"]
    wav = path.with_suffix(".wav")
    return {"name": path.stem, "date": datetime.fromtimestamp(int(path.stem) / 1000), "state": state(path.stem, aside),
            "seconds": max(0, wav.stat().st_size - 44) / 32000 if wav.exists() else None,
            "ran": sentences + [ran], "then": None if commands is None else compare(commands, did), "today": None, "behind": max(late, default=None), "late": sum(x > TARGET_MS for x in late), "texts": len(late),
            "steps": [{"paused": e["at_pause"], "speech": e["word_to_text_ms"], "waited": e.get("waited_ms"), "rules": e["text_to_decision_ms"],
                       "action": e["decision_to_action_ms"], "total": e["total_ms"]} for e in events if e["type"] == "step" and e["answer"] != "app_not_found"]}


def missed(tries, runs):
    """An estimate: commands that were started in a sentence, minus the actions that ran in it."""
    return sum(max(0, t - r) for t, r in zip(tries, runs))


def sessions():
    if not COLLECTED.exists():
        return []
    aside = set_aside()
    written = labels(aside)
    all_ = [read(p, aside, written.get(p.stem)) for p in sorted(COLLECTED.glob("*.jsonl")) if p.stem.isdigit()]
    replayed = [s for s in all_ if s["state"] == "usable" or s["name"] in written]
    if replayed:
        store.build_rules()
        done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.TriesKt", *(str(COLLECTED / f"{s['name']}.jsonl") for s in replayed)],
                              capture_output=True, text=True, encoding="utf-8")
        if done.returncode:
            raise store.Problem(f"The Kotlin rules stopped:\n{done.stderr[-1500:]}")
        for s, line in zip(replayed, done.stdout.splitlines(), strict=True):
            answer = json.loads(line)
            found = answer["sentences"]
            if s["name"] in written:
                s["today"] = compare(written[s["name"]], answer["did"])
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
