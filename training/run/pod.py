"""Rents and deletes the GPU machines on RunPod (D135). Only machines called cadence-...: the others are never touched.

  python pod.py balance | list | prices
  python pod.py volume NAME DATACENTER --gb 20          paid storage, about $0.09 per GB per month, until it is deleted
  python pod.py create NAME DATACENTER VOLUME --hours 12   costs money at once. It stops by itself after --hours
  python pod.py ssh NAME                                the address, once it runs
  python pod.py delete NAME | delete-volume NAME        for good: first check that the checkpoints are copied

The key is in ~/.config/cadence/runpod.key, never in the repository, a message or a machine."""
import argparse, json, subprocess, sys, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API, KEYS = "https://api.runpod.io/v2", Path.home() / ".config/cadence"
GPU, IMAGE = "NVIDIA GeForce RTX 4090", "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
OURS = "cadence-"


def call(method, path, body=None):
    key = KEYS / "runpod.key"
    if not key.exists():
        raise SystemExit(f"No key in {key}")
    request = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"Bearer {key.read_text().strip()}", "Content-Type": "application/json", "User-Agent": "curl/8"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            text = answer.read()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as e:
        raise SystemExit(f"RunPod refused {method} {path}: {e.code} {e.read().decode(errors='replace')[:500]}")


def balance():
    return call("GET", "/billing/balance")["balanceAmount"]


def pods():
    return [p for p in call("GET", "/pods")["pods"] if p["name"].startswith(OURS)]


def volumes():
    answer = call("GET", "/network-volumes")
    return [v for v in answer.get("networkVolumes", answer.get("volumes", [])) if v["name"].startswith(OURS)]


def one(items, name):
    found = [i for i in items if i["name"] == name]
    if len(found) != 1:
        raise SystemExit(f"{len(found)} called {name}. There is: {', '.join(i['name'] for i in items) or 'none'}")
    return found[0]


def per_hour():
    """What runs now, in dollars per hour. A stopped machine costs no GPU."""
    return sum(p["cost"] for p in pods() if p["status"] in ("PROVISIONING", "STARTING", "RUNNING"))


def ssh_key():
    """A key for these machines only."""
    path = KEYS / "pod_ed25519"
    if not path.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "cadence", "-f", path], check=True)
    return path


def request(name, datacenter, volume, hours, public_key, now=None):
    end = (now or datetime.now(timezone.utc)) + timedelta(hours=hours)
    return {"name": name, "image": IMAGE, "cloud": "SECURE", "gpu": {"id": GPU, "count": 1, "minCudaVersion": "12.8"}, "disk": 80, "dataCenterIds": [datacenter],
            "mounts": {"network": [{"volumeId": volume, "path": "/workspace"}]}, "ports": ["22/tcp"], "env": {"PUBLIC_KEY": public_key},
            "stopAt": end.strftime("%Y-%m-%dT%H:%M:%SZ")}


def address(name):
    pod = call("GET", f"/pods/{one(pods(), name)['id']}")
    direct = (pod.get("ssh") or {}).get("direct")
    return pod["status"], direct and (direct["host"], direct["port"])


def ssh(name):
    status, where = address(name)
    if not where:
        raise SystemExit(f"{name} is {status}: no address yet")
    return ["ssh", "-i", str(ssh_key()), "-p", str(where[1]), "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=20", f"root@{where[0]}"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("balance", "list", "prices", "volume", "create", "ssh", "delete", "delete-volume"))
    p.add_argument("args", nargs="*"); p.add_argument("--gb", type=int, default=20); p.add_argument("--hours", type=float, default=12)
    a = p.parse_args()
    if a.args and not a.args[0].startswith(OURS):
        raise SystemExit(f"The name must start with {OURS}")
    if a.what == "balance":
        print(f"${balance():.2f} left, ${per_hour():.2f} per hour now")
    elif a.what == "list":
        for x in pods():
            print(f"machine  {x['name']}  {x['status']}  ${x['cost']:.2f}/h  {x['dataCenterId']}  stops {x['stopAt']}")
        for x in volumes():
            print(f"storage  {x['name']}  {x['size']} GB  {x['dataCenter']}")
    elif a.what == "prices":
        print(json.dumps(call("GET", f"/catalog/gpus/{urllib.request.quote(GPU)}"), indent=1)[:4000])
    elif a.what == "volume":
        print(call("POST", "/network-volumes", {"name": a.args[0], "size": a.gb, "dataCenter": a.args[1]})["id"])
    elif a.what == "create":
        name, datacenter, volume = a.args
        if any(x["name"] == name for x in pods()):
            raise SystemExit(f"{name} exists already")
        made = call("POST", "/pods", request(name, datacenter, one(volumes(), volume)["id"], a.hours, ssh_key().with_suffix(".pub").read_text().strip()))
        print(f"{made['name']} {made['status']}, ${made['cost']:.2f} per hour, stops {made['stopAt']}")
    elif a.what == "ssh":
        print(" ".join(ssh(a.args[0])))
    elif a.what == "delete":
        call("DELETE", f"/pods/{one(pods(), a.args[0])['id']}")
        print("Deleted")
    else:
        call("DELETE", f"/network-volumes/{one(volumes(), a.args[0])['id']}")
        print("Deleted")


if __name__ == "__main__":
    main()
