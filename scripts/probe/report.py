#!/usr/bin/env python3
"""Summarises captured screens:  scripts/probe/report.py [-v] folder...
A control is what the user can tap, type in or switch. It has a name if it, or something inside it
that is not a control itself, has a text, a description or a hint."""
import json, statistics, sys
from pathlib import Path

def is_control(n):
    return n.get("clickable") or n.get("editable") or "checked" in n

def own_name(n):
    return n.get("text") or n.get("desc") or n.get("hint")

def name(n):
    if own_name(n):
        return own_name(n)
    for c in n.get("children", []):
        if not is_control(c) and not c.get("hidden") and name(c):
            return name(c)

def walk(n):
    yield n
    for c in n.get("children", []):
        yield from walk(c)

def visible(n):
    x1, y1, x2, y2 = n["bounds"]
    return not n.get("hidden") and x2 > x1 and y2 > y1

verbose = "-v" in sys.argv
print(f"{'screen':34}{'nodes':>6}{'short':>6}{'raw kB':>8}{'short kB':>9}{'cold ms':>9}{'max':>7}{'warm ms':>9}{'controls':>9}{'no name':>8}")
for folder in [a for a in sys.argv[1:] if a != "-v"]:
    for path in sorted(Path(folder).glob("*.json")):
        d = json.loads(path.read_text())
        nodes = [n for n in walk(d["tree"]) if visible(n)]
        controls = [n for n in nodes if is_control(n)]
        unnamed = [n for n in controls if not name(n)]
        # The short form of docs/design/data-format.md: controls and texts, numbered
        short = [{"id": i, "type": n["class"].split(".")[-1], "text": name(n)}
                 for i, n in enumerate((n for n in nodes if is_control(n) or own_name(n)), 1)]
        size = len(json.dumps(short, ensure_ascii=False).encode()) / 1000
        print(f"{Path(folder).name + '/' + path.stem:34}{d['nodes']:6}{len(short):6}{path.stat().st_size / 1000:8.1f}{size:9.1f}"
              f"{statistics.median(d['cold_ms']):9.1f}{max(d['cold_ms']):7.1f}{statistics.median(d['warm_ms']):9.1f}{len(controls):9}{len(unnamed):8}")
        if verbose:
            for n in unnamed:
                print("      no name:", n["class"].split(".")[-1], n["bounds"], n.get("id", ""))
