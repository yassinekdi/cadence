"""cad label: the user says what was really said in a saved session. For the test set, only the user sees the texts (D92)."""
import json, shutil, subprocess, wave
from pathlib import Path
from . import phone, store

HEARD = store.LAB / "sessions"   # what the models wrote, kept so that a session starts at once the second time


def heard(name):
    kept = HEARD / f"{name}.json"
    if not kept.exists():
        done = subprocess.run([store.HOME / "env/bin/python", Path(__file__).parent / "listen.py", phone.COLLECTED / f"{name}.wav"],
                              capture_output=True, text=True)
        if done.returncode:
            raise store.Problem(f"The speech models stopped:\n{done.stderr[-1000:]}")
        store.save(kept, json.loads(done.stdout))
    return json.loads(kept.read_text())


def parts(texts, length, gap=1.2, longest=12):
    """Cuts a session where every model is silent for a while. Longer talk is cut at its longest silence."""
    spans = sorted((a, b) for pieces in texts.values() for a, b, _ in pieces)
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])

    def cut(group):
        gaps = [(group[i + 1][0] - group[i][1], i + 1) for i in range(len(group) - 1)]
        if not gaps or max(gaps)[0] < gap and group[-1][1] - group[0][0] <= longest:
            return [group]
        at = max(gaps)[1]
        return cut(group[:at]) + cut(group[at:])
    return [(max(0, g[0][0] - 0.5), min(length, g[-1][1] + 0.5)) for g in (cut(merged) if merged else [])]


def within(texts, start, end):
    """What each model wrote in a part. Every piece is in one part only."""
    return {m: "".join(t for a, b, t in pieces if start <= (a + b) / 2 < end).strip() for m, pieces in texts.items()}


def seconds(name):
    with wave.open(str(phone.COLLECTED / f"{name}.wav")) as f:
        return f.getnframes() / f.getframerate()


def play(name, start, end):
    player = shutil.which("aplay") or shutil.which("paplay")
    if not player:
        raise store.Problem("No aplay or paplay to play the sound")
    clip = store.LAB / "part.wav"
    with wave.open(str(phone.COLLECTED / f"{name}.wav")) as f, wave.open(str(clip), "wb") as out:
        out.setparams(f.getparams())
        f.setpos(int(start * f.getframerate()))
        out.writeframes(f.readframes(int((end - start) * f.getframerate())))
    subprocess.run([player, *(["-q"] if player.endswith("aplay") and not player.endswith("paplay") else []), str(clip)], capture_output=True)
    clip.unlink()


def action(name, said):
    """What the app would do with a typed command: {"action", "name"}, empty if it does not know it."""
    with (phone.COLLECTED / f"{name}.jsonl").open() as f:
        apps = json.loads(f.readline())["apps"]
    done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.SaidKt"], input=json.dumps({"apps": apps, "said": said}) + "\n",
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise store.Problem(f"The Kotlin rules stopped:\n{done.stderr[-1000:]}")
    return json.loads(done.stdout), list(apps)
