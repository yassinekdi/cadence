"""Watches a training from the user's computer, and ends as soon as the agent has something to do. It never stops or deletes anything itself.

  uv run python training/run/watch.py fr-trial --machine fr-trial-plain=cadence-1 --machine fr-trial-noise=cadence-2

Start it in the background: when it ends, its last line says why. Known problems are not repeated (--known "fr-trial-plain:quiet").
It copies the news for cad train, and the checkpoints to score or keep (weights only). If this computer sleeps, the runs go on and the machines
still stop by themselves at their hour."""
import argparse, json, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from cad import store, train
from training.run import pod


def copy(machine, run, folder):
    """The small files of a run. Nothing is changed when the machine does not answer."""
    get = subprocess.run([*pod.ssh(machine), f"cd /workspace/{run} && tar c started.json exp/progress.jsonl 2> /dev/null || true"], capture_output=True, timeout=120)
    if get.returncode or not get.stdout:
        return False
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["tar", "x", "-C", folder, "--transform", "s,^exp/,,"], input=get.stdout, check=False, stderr=subprocess.DEVNULL)
    return True


def news(s, state, known, scored):
    """[(code, sentence)]: what the agent must handle now."""
    out = [(f"{run or 'all'}:{code}", text) for run, code, text in train.problems(s, state)]
    for name, run in state["runs"].items():
        if run["ended"] == 0:
            out.append((f"{name}:done", "Finished"))
        due = train.step(run) // s["watch"]["score_every"] * s["watch"]["score_every"]
        if due and due not in scored.get(name, set()):
            out.append((f"{name}:score {due}", f"Step {due}: measure this checkpoint with measure.py"))
        for other, x in s["runs"].items():
            if x.get("after") == name and train.step(run) >= x["after_step"] and not state["runs"][other]["times"]:
                out.append((f"{other}:start", f"{name} is at step {train.step(run)}: if its check is good, start {other}"))
    return [(c, t) for c, t in out if c not in known]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("training"); p.add_argument("--machine", action="append", default=[], help="RUN=MACHINE")
    p.add_argument("--known", action="append", default=[]); p.add_argument("--every", type=int, default=60)
    a = p.parse_args()
    s, silent = train.settings(a.training), 0
    folder = train.RUNS / s["name"]
    while True:
        try:
            got = [copy(m, r, folder / r) for r, m in (x.split("=") for x in a.machine)]
            train.add(folder / "money.jsonl", {"time": time.time(), "balance": pod.balance(), "per_hour": pod.per_hour()})
            silent = 0 if all(got) else silent + 1
        except (SystemExit, subprocess.TimeoutExpired, OSError) as problem:
            silent += 1
            print(problem, flush=True)
        state = train.read(s)
        scored = {n: {x["step"] for x in r["scores"]} for n, r in state["runs"].items()}
        found = news(s, state, set(a.known), scored)
        if silent >= 10 and "all:silent" not in a.known:
            found.append(("all:silent", "A machine or RunPod has not answered 10 times in a row"))
        if found:
            print("\n".join(f"{code} | {text}" for code, text in found))
            return
        time.sleep(a.every)


if __name__ == "__main__":
    main()
