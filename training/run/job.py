"""Runs one long command on a GPU machine and watches it all the time: an error or an idle machine is never paid for more than 2 minutes.

  python training/run/job.py cadence-1 tools 'bash /data/code/training/run/on_pod.sh tools'     starts it, then watches
  python training/run/job.py cadence-1 tools --after 120                                        watches it again, from line 120 of its log

Start it in the background: it ends as soon as there is something to know, and its first line says what:
  DONE      finished without an error
  FAILED    finished with an error, or killed
  ERROR     still running, but its log shows an error. Harmless: watch again with --after
  IDLE      still running, but for 2 minutes: no processor, no GPU, no network, no disk, nothing new in the log
  SILENT    the machine does not answer
It never stops the command. The command goes on if this computer sleeps. Logs are in /data/jobs/ on the machine."""
import argparse, json, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

FOLDER, EVERY, IDLE, SILENT = "/data/jobs", 20, 120, 5
WRONG = re.compile(r"Traceback \(most recent|\b\w*(?:Error|Exception)\b:|\b(?:error|ERROR|fatal|FATAL):|out of memory|No space left|command not found|\bKilled\b|Segmentation fault")
CPU, NET, DISK = 0.10, 50_000, 1_000_000     # per second. Under all of them nothing really works: our own looks take 3% of a core and 0.12 MB

# One line of JSON: what the whole machine has used since its start, and the new part of the log
LOOK = r"""
import json, os, subprocess, sys
folder, name, after = sys.argv[1], sys.argv[2], int(sys.argv[3])
cpu = disk = 0
for p in filter(str.isdigit, os.listdir("/proc")):
    try:
        cpu += sum(map(int, open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[11:15]))
        disk += sum(int(l.split()[1]) for l in open(f"/proc/{p}/io") if l.startswith(("rchar", "wchar")))
    except (OSError, IndexError, ValueError):
        pass
net = sum(int(l.split(":")[1].split()[0]) for l in open("/proc/net/dev") if ":" in l and not l.strip().startswith("lo:"))
try:
    gpu = [l.split(", ") for l in subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15).stdout.split("\n") if l]
    gpu, memory = max(int(g[0]) for g in gpu), max(int(g[1]) for g in gpu)
except (OSError, ValueError, subprocess.TimeoutExpired):
    gpu = memory = None
path = f"{folder}/{name}"
log = open(path + ".log", errors="replace").read().replace("\r", "\n").split("\n") if os.path.exists(path + ".log") else []
code = open(path + ".code").read().strip() if os.path.exists(path + ".code") else None
try:
    os.kill(int(open(path + ".pid").read()), 0); alive = True
except (OSError, ValueError):
    alive = False
print(json.dumps({"cpu": cpu / os.sysconf("SC_CLK_TCK"), "disk": disk, "net": net, "gpu": gpu, "memory": memory, "code": code, "alive": alive, "lines": len(log), "size": sum(map(len, log)), "new": log[after:][-400:], "last": log[-15:]}))
"""


def ask(machine, command, text=""):
    """machine None: this computer, for the tests."""
    if machine:
        from training.run import pod
    return subprocess.run([*(pod.ssh(machine) if machine else ["bash", "-c"]), command], input=text, capture_output=True, text=True, timeout=60)


def start(machine, name, command, folder=FOLDER):
    path = f"{folder}/{name}"
    got = ask(machine, f"mkdir -p {folder} && if [ -e {path}.pid ] && [ ! -e {path}.code ] && kill -0 $(cat {path}.pid) 2> /dev/null; then echo running; exit 3; fi; "
                       f"rm -f {path}.code {path}.log; cat > {path}.sh; "
                       f"setsid nohup bash -c 'bash {path}.sh > {path}.log 2>&1; echo $? > {path}.code' > /dev/null 2>&1 < /dev/null & echo $! > {path}.pid", command + "\n")
    if got.returncode:
        raise SystemExit(f"Not started: {got.stdout}{got.stderr}")


def works(old, new, seconds):
    """Does anything happen on the machine between two looks?"""
    return (new["cpu"] - old["cpu"] > CPU * seconds or (new["gpu"] or 0) > 0 or new["net"] - old["net"] > NET * seconds
            or abs(new["disk"] - old["disk"]) > DISK * seconds or new["size"] != old["size"])


def watch(machine, name, after=0, folder=FOLDER, every=EVERY, idle=IDLE):
    """(what, why, last look)"""
    old, last, silent, state = None, time.time(), 0, None
    while True:
        try:
            state = json.loads(ask(machine, f"python3 -c \"$(cat)\" {folder} {name} {after}", LOOK).stdout)
            silent = 0
        except (ValueError, OSError, subprocess.TimeoutExpired, SystemExit):
            silent += 1
            if silent >= SILENT:
                return "SILENT", f"No answer {SILENT} times in a row", state
            time.sleep(every)
            continue
        now = time.time()
        if state["code"] is not None:
            return ("DONE", "", state) if state["code"] == "0" else ("FAILED", f"code {state['code']}", state)
        if not state["alive"]:
            return "FAILED", "its process is gone", state
        wrong = next((l for l in state["new"] if WRONG.search(l)), None)
        if wrong:
            return "ERROR", wrong[:300], state
        if old is None or works(old[1], state, now - old[0]):
            last = now
        elif now - last >= idle:
            return "IDLE", f"nothing has moved for {now - last:.0f} seconds", state
        old = now, state
        time.sleep(every)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("machine"); p.add_argument("name"); p.add_argument("command", nargs="?"); p.add_argument("--after", type=int, default=0)
    a = p.parse_args()
    if a.command:
        start(a.machine, a.name, a.command)
    begun = time.time()
    what, why, state = watch(a.machine, a.name, a.after)
    print(f"{what} {a.name} {why} (watched for {(time.time() - begun) / 60:.1f} min)")
    if state:
        print(f"GPU {state['gpu']}%, {state['memory']} MB of its memory. To watch again: --after {state['lines']}. End of the log:")
        print("\n".join(state["last"]))


if __name__ == "__main__":
    main()
