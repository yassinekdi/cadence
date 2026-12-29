"""Follows a training (D138): how far it is, whether it learns, what it costs, and everything that was done.

Each run has a folder in RUNS, filled by training/run/watch.py and measure.py. Files only grow, one JSON per line:
  progress.jsonl  written by the trainer: {"step", "time", "loss"} or {"step", "time", "checks": {"ordinary seen": 0.1, ...}}
  scores.jsonl    right words measured by cad on this computer: {"step", "set", "right"}
  started.json    written when the run starts: {"time", "begin", "steps", "command"}
  events.jsonl    the timeline: {"time", "kind", "what", "why"}
money.jsonl, next to them, is for the whole training: {"time", "balance", "per_hour"}"""
import json, time, tomllib
from datetime import datetime
from . import store

SETTINGS = store.REPO / "training/runs"
RUNS = store.HOME / "training/runs"
KINDS = {"start": "cyan", "check": "bright_black", "problem": "red", "action": "yellow", "decision": "magenta", "done": "green"}
QUIET = 20 * 60            # seconds without news before saying so


def settings(name=None):
    """The settings of a training. Without a name: the one with the latest news, or the only one."""
    there = {p.stem: p for p in SETTINGS.glob("*.toml")}
    if not there:
        raise store.Problem(f"No training in {SETTINGS} yet")
    if name is None:
        news = lambda n: max((p.stat().st_mtime for p in (RUNS / n).rglob("*.jsonl")), default=0)
        name = max(sorted(there), key=news)
    if name not in there:
        raise store.Problem(f"No training called {name}. There is: {', '.join(sorted(there))}")
    return {"name": name, **tomllib.loads(there[name].read_text())}


def lines(path):
    """The last line can be half written: it is left for the next time."""
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text().splitlines(keepends=True) if l.endswith("\n") and l.strip()]


def add(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(value, ensure_ascii=False) + "\n")


def note(training, run, kind, what, why=""):
    """One line of the timeline. run: None for the whole training."""
    if kind not in KINDS:
        raise store.Problem(f"No kind {kind}. There is: {', '.join(KINDS)}")
    add(RUNS / training / (run or "all") / "events.jsonl", {"time": time.time(), "kind": kind, "what": what, "why": why})


def read(s):
    folder = RUNS / s["name"]
    runs = {}
    # A second try or the INT4 training has its own folder, with the name of the run at the beginning: fr-trial-plain-2
    others = sorted(p.parent.name for p in folder.glob("*/started.json") if p.parent.name not in s["runs"] and p.parent.name.startswith(tuple(s["runs"])))
    for name in [*s["runs"], *others]:
        started = json.loads(p.read_text()) if (p := folder / name / "started.json").exists() else {"begin": 0, "steps": s["train"]["steps"]}
        progress = [{**p, "step": p["step"] - started["begin"]} if "step" in p else p for p in lines(folder / name / "progress.jsonl")]
        # After a restart from a checkpoint, the steps done again replace the old ones
        clean = []
        for p in progress:
            if "step" in p:
                while clean and clean[-1]["step"] > p["step"]:
                    clean.pop()
                clean.append(p)
        runs[name] = {"steps": started["steps"], "loss": [(p["step"], p["loss"]) for p in clean if "loss" in p],
                      "checks": [(p["step"], p["checks"]) for p in clean if "checks" in p],
                      "times": [(p["step"], p["time"]) for p in clean if "time" in p],
                      "ended": next((p["ended"] for p in reversed(progress) if "ended" in p), None) if progress and "ended" in progress[-1] else None,
                      "scores": lines(folder / name / "scores.jsonl")}
    events = [{**e, "run": n} for n in ("all", *runs) for e in lines(folder / n / "events.jsonl")]
    return {"runs": runs, "events": sorted(events, key=lambda e: e["time"]), "today": lines(folder / "all" / "scores.jsonl"), "money": lines(folder / "money.jsonl")}


def step(run):
    return run["times"][-1][0] if run["times"] else 0


def spent(money):
    """Money added during the training does not hide what was spent."""
    return sum(max(0, a["balance"] - b["balance"]) for a, b in zip(money, money[1:]))


def seconds_per_step(run):
    """Over the last 500 steps: the first ones are slower."""
    times = [t for t in run["times"] if t[0] >= step(run) - 500]
    return (times[-1][1] - times[0][1]) / (times[-1][0] - times[0][0]) if len(times) > 1 and times[-1][0] > times[0][0] else None


def left(run):
    """Seconds until the last step, or None when it is not known."""
    each = seconds_per_step(run)
    return None if each is None or run["ended"] is not None else each * max(0, run["steps"] - step(run))


def series(run, name):
    return [(at, c[name]) for at, c in run["checks"] if name in c]


def by_set(scores, name):
    """{step: right}: the last measure of a step counts."""
    return {x["step"]: x["right"] for x in scores if x["set"] == name}


def today(state, name):
    return next((x["right"] for x in reversed(state["today"]) if x["set"] == name), None)


def twice(values, wrong):
    """The last two are both wrong: one bad check can be chance."""
    return len(values) >= 2 and all(wrong(v) for v in values[-2:])


def problems(s, state, now=None):
    """What the table of docs/design/training.md reacts to: [(run or None, code, sentence)]."""
    now, w, found = now or time.time(), s["watch"], []
    if state["money"]:
        balance, per_hour = state["money"][-1]["balance"], state["money"][-1]["per_hour"]
        waits = [t for r in state["runs"].values() if (t := left(r))]
        limit, extra = s["budget"]["stop_at"], s["budget"].get("to_finish", 0)
        end = balance - per_hour * max(waits) / 3600 if waits else balance
        nearly = bool(waits) and balance - end <= extra and end >= limit - extra      # a run about to end is not cut (D145)
        if balance <= limit and not nearly:
            found.append((None, "money", f"${balance:.2f} left, the limit is ${s['budget']['stop_at']}"))
        if waits and end < limit and not nearly:
            found.append((None, "forecast", f"The runs would end with ${end:.2f}, under the limit of ${s['budget']['stop_at']}"))
    for name, run in state["runs"].items():
        if run["ended"]:
            found.append((name, "crash", f"Stopped with code {run['ended']} at step {step(run)}"))
        elif run["ended"] is None and run["times"] and now - run["times"][-1][1] > QUIET:
            found.append((name, "quiet", f"No news for {(now - run['times'][-1][1]) / 60:.0f} minutes"))
        if any(v != v or v in (float("inf"), float("-inf")) for _, v in run["loss"][-3:]):
            found.append((name, "crash", "The error is no longer a number"))
        for source in ("ordinary", "generated"):
            new = series(run, f"{source} new")
            if len(new) > 1 and new[-1][0] >= s["watch"]["score_every"] and min(v for _, v in new[1:]) >= new[0][1]:
                found.append((name, "not learning", f"{source.capitalize()} clips never trained on: the error is not lower than at the start"))
            elif len(new) > 2:
                best = min(v for _, v in new)
                seen = [v for _, v in series(run, f"{source} seen")]
                if twice([v for _, v in new], lambda v: v > best * (1 + w["rise"])) and len(seen) > 2 and seen[-1] < seen[-3]:
                    found.append((name, f"overfitting {source}", f"{source.capitalize()} clips: the error falls on the clips it trains on, and rises on the others"))
        before, scores = today(state, w["keep"]), by_set(run["scores"], w["keep"])
        if before is not None and twice([scores[k] for k in sorted(scores)], lambda v: v < before - w["lost"]):
            found.append((name, "ordinary speech", f"{w['keep']} lost {100 * (before - scores[max(scores)]):.1f} points at two checks in a row"))
    return found


def when(seconds):
    return f"{datetime.fromtimestamp(seconds):%d %b %H:%M}"
