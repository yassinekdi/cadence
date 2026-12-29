"""Starts one run on the GPU, from the settings of training/runs/*.toml, and says how it ended in progress.jsonl.

  python start.py fr-trial fr-trial-plain --work /data --out /workspace [--steps 100] [--lr-scale 0.15] [--mix DIR] [--from CKPT] [--int4]

--steps 100: the first try, to measure the speed and the memory. --from: starts again from a saved checkpoint. --int4: the short training at the end."""
import argparse, json, os, subprocess, sys, threading, time, tomllib
from pathlib import Path

CODE = Path(__file__).parent.parent
BEGIN = 1000        # the published launcher wants a number over 0. It only gives a name to the first checkpoint


def command(s, run, a):
    train = s["int4"] if a.int4 else s["train"]
    steps = a.steps or train["steps"]
    cooldown = steps if a.int4 else min(s["train"]["cooldown"], max(1, steps // 3))
    out = [sys.executable, str(a.work / "scripts/run.py"), "--config", str(a.out / run / "recipe.json"), "--exp-dir", str(a.out / run / "exp"), "--init", str(a.start),
           "--tok-dir", str(a.work / "start/tokenizer"), "--mix", str(a.mix / "mix.json"), "--dev", str(a.mix / "ordinary-new.jsonl.gz"), "--langs", s["langs"],
           "--start-step", str(BEGIN), "--end-step", str(BEGIN + steps), "--cooldown", str(cooldown), "--lr-scale", str(a.lr_scale or train["lr_scale"]),
           "--max-duration", str(a.seconds or s["train"]["seconds"]), "--save-every", str(min(s["train"]["every"], steps))]
    return out + (["--qat"] if a.int4 else ["--partial-init"])


def recipe(original, s, noise):
    r = json.loads(original.read_text())
    r["args"] |= {"enable-musan": int(noise), "keep-last-k": 2, "v5-max-dur": 40.5, "num-workers": max(2, min(8, (os.cpu_count() or 4) - 2))}
    return r


def keep_weights(exp, stop):
    """The trainer keeps only its last 2 checkpoints, 1 GB or more each. This keeps the weights of all of them, about 250 MB each, to average them later."""
    import torch
    done = set()
    while True:
        last = stop.is_set()
        for path in sorted(exp.glob("checkpoint-*.pt")):
            if path.name not in done and (last or time.time() - path.stat().st_mtime > 20):     # not one that is being written
                try:
                    model = torch.load(path, map_location="cpu", weights_only=False)["model"]
                except Exception as problem:                                                      # deleted or incomplete: never stops the training
                    print(f"{path.name}: {problem}", flush=True)
                    continue
                (exp / "weights").mkdir(exist_ok=True)
                part = exp / "weights" / f"{path.name}.part"
                torch.save({"model": model}, part)
                part.rename(exp / "weights" / path.name)
                done.add(path.name)
        if last:
            return
        stop.wait(15)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("training"); p.add_argument("run")
    p.add_argument("--work", type=Path, default=Path("/data")); p.add_argument("--out", type=Path, default=Path("/workspace"))
    p.add_argument("--mix", type=Path); p.add_argument("--from", dest="start", type=Path)
    p.add_argument("--steps", type=int); p.add_argument("--seconds", type=int); p.add_argument("--lr-scale", type=float); p.add_argument("--int4", action="store_true")
    a = p.parse_args()
    s = tomllib.loads((CODE / "runs" / f"{a.training}.toml").read_text())
    noise = next(v["noise"] for k, v in s["runs"].items() if a.run.startswith(k))
    a.mix, a.start = a.mix or a.work / "mix", a.start or a.work / "start/model.dequantized.safetensors"
    folder = a.out / a.run
    if (folder / "exp").exists():
        raise SystemExit(f"{folder}/exp exists already: give this try another name, for example {a.run}-2")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "recipe.json").write_text(json.dumps(recipe(a.work / "scripts/recipes/zipformer_tdt.json", s, noise)))
    if noise:
        there = a.work / "scripts/support/data/fbank"
        there.mkdir(parents=True, exist_ok=True)
        if not (there / "musan_cuts.jsonl.gz").exists():
            (there / "musan_cuts.jsonl.gz").symlink_to(a.mix / "musan_cuts.jsonl.gz")
    env = {**os.environ, "CADENCE_EVERY": str(s["train"]["every"]), "CADENCE_CHECKS": (a.mix / "checks.json").read_text(), "CADENCE_SNR": "5,20", "V9_SPEED": s["data"]["speed"],
           "V5_OWN_PIECES": s["langs"]}
    (folder / "started.json").write_text(json.dumps({"time": time.time(), "begin": BEGIN if a.int4 else 0, "steps": a.steps or s["int4" if a.int4 else "train"]["steps"], "command": command(s, a.run, a)}))
    stop = threading.Event()
    keeper = threading.Thread(target=keep_weights, args=(folder / "exp", stop))
    keeper.start()
    with (folder / "log.txt").open("w") as log:
        code = subprocess.run(command(s, a.run, a), env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    stop.set()
    keeper.join()
    (folder / "exp").mkdir(exist_ok=True)
    with (folder / "exp/progress.jsonl").open("a") as f:
        f.write(json.dumps({"ended": code, "time": time.time()}) + "\n")
    sys.exit(code)


if __name__ == "__main__":
    main()
