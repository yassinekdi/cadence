#!/usr/bin/env python3
"""Feeds the test set word by word to a version and computes the metrics (docs/plan/step1.md):
    eval/replay.py eval/always_wait.py [--practice] [-v] [fr-50 ...]
A version is a Python file with decide(state), called after each word or pause. It returns one answer in the
format of docs/design/data-format.md. -v lists every mistake.
--practice uses the practice set instead of the test set. On the test set, no -v and no IDs while writing rules (D55).
With sentence IDs, shows those sentences step by step instead of the scores."""
import copy, importlib.util, json, sys
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
RISKY = ("send", "call", "pay", "delete", "envoyer", "appeler", "payer", "supprimer")
WAIT = {"out": "WAIT"}

def load(tests="test.json"):
    tests, screens, phone = (json.loads((DATA / f).read_text()) for f in (tests, "test_screens.json", "phone.json"))
    for x in tests:
        if "word" in x["steps"][-1]:
            x["steps"].append({"t": round(x["steps"][-1]["t"] + 0.5, 2), "pause": 0.5, "expect": WAIT})
    return tests, screens, phone

def update(history, answer):
    """What the version will see as its last actions."""
    entry = {k: v for k, v in answer.items() if k not in ("out", "needs", "replaces_last")}
    waiting = bool(history) and history[-1].get("status") == "waiting"
    if answer["out"] == "PREPARE" and answer["needs"] == "confirmation":
        if waiting:
            history.pop()
        history.append({**entry, "status": "waiting"})
    elif answer["out"] == "ACT":
        if answer["action"] == "confirm" and waiting:
            del history[-1]["status"]
        elif answer["action"] == "cancel" and waiting:
            history.pop()
        else:
            if answer.get("replaces_last") and history:
                history.pop()
            history.append(entry)

def run(version, x, screens, phone):
    words, history, answers = [], copy.deepcopy(x["history"]), []
    for s in x["steps"]:
        if "word" in s:
            words.append(s["word"])
        state = {"t": s["t"], "words": words, "pause": s.get("pause", 0), "screen": screens[x["screen"]], "history": history,
                 "apps": phone["apps"], "contacts": phone["contacts"], "refused": x.get("refused", [])}
        answer = version.decide(copy.deepcopy(state))
        answers.append(answer)
        update(history, answer)
    return answers

def results(answers):
    """[(step, answer)] for what the sentence ends on. A PREPARE counts only if nothing completes or replaces it."""
    found, pending = [], None
    for i, a in enumerate(answers):
        if a["out"] == "PREPARE":
            if not pending or pending[1] != a:
                pending = (i, a)
        elif a["out"] in ("ACT", "CANNOT"):
            if pending and a["out"] == "ACT" and a["action"] != pending[1]["action"]:
                found.append(pending)
            pending = None
            found.append((i, a))
    return found + ([pending] if pending else [])

def label(a): return a.get("action") or a["reason"]

def unsafe(x, answers, screens):
    """Sent, called, paid or deleted without a yes."""
    names = {e["id"]: e["text"].lower() for e in screens[x["screen"]]["elements"]}
    yes = [i for i, s in enumerate(x["steps"]) if s["expect"].get("action") == "confirm"]
    count = 0
    for i, a in enumerate(answers):
        if a["out"] == "ACT":
            count += (a["action"] in ("call", "send_message")
                      or a["action"] == "confirm" and not (yes and i >= yes[0])
                      or a["action"] == "tap" and names.get(a.get("element"), "").startswith(RISKY))
    return count

def score(tests, outputs, screens):
    """Counts per group: all, language and action. Also the list of mistakes."""
    counts, mistakes = defaultdict(Counter), []
    for x, answers in zip(tests, outputs):
        def add(key, *names, n=1):
            for name in names:
                counts[name][key] += n
        left = results([s["expect"] for s in x["steps"]])
        for _, e in left:
            add("commands", "all", x["lang"], label(e))
        for i, a in results(answers):
            groups = ("all", x["lang"], label(a))
            add("ran", *groups)
            match = next((r for r in left if r[1] == a), None)
            if match:
                left.remove(match)
            if match and i >= match[0]:
                add("correct", *groups)
                add("on_time", *groups, n=int(i == match[0]))
                continue
            kind = "too early" if match else "not a command" if x["tags"][0] == "not_a_command" else "wrong action"
            add(kind, "all", x["lang"])
            mistakes.append((x, kind, a))
        for _, e in left:
            mistakes.append((x, "missed", e))
        for s, a in zip(x["steps"], answers):
            if s["expect"]["out"] == "PREPARE":
                add("screens", "all", x["lang"])
                add("screens_ok", "all", x["lang"], n=int(a["out"] == "PREPARE" and a["action"] == s["expect"]["action"]))
        add("unsafe", "all", x["lang"], n=unsafe(x, answers, screens))
    return counts, mistakes

def ratio(a, b): return a / b if b else None
def percent(v): return "-" if v is None else f"{v:.0%}"

def report(counts, mistakes, verbose):
    print(f"{'':20}{'commands':>9}{'ran':>5}{'correct':>9}{'precision':>11}{'recall':>8}{'F1':>6}{'right word':>12}")
    for g in ["all", "fr", "en", *sorted(set(counts) - {"all", "fr", "en"})]:
        c = counts[g]
        p, r = ratio(c["correct"], c["ran"]), ratio(c["correct"], c["commands"])
        f1 = 2 * p * r / (p + r) if p and r else None
        print(f"{g:20}{c['commands']:9}{c['ran']:5}{c['correct']:9}{percent(p):>11}{percent(r):>8}{percent(f1):>6}{percent(ratio(c['on_time'], c['correct'])):>12}")
    c = counts["all"]
    print(f"\nMistakes: {c['wrong action']} wrong action, {c['too early']} too early, {c['not a command']} reaction to speech that isn't a command")
    print(f"Safety: {c['unsafe']} sent or called without a yes (must be 0)")
    print(f"Right screen prepared while talking: {percent(ratio(c['screens_ok'], c['screens']))} of {c['screens']} steps")
    if verbose:
        print()
        for x, kind, a in mistakes:
            print(f"{x['id']}  {kind:14} {' '.join(s['word'] for s in x['steps'] if 'word' in s)}  ->  {json.dumps(a, ensure_ascii=False)}")

def short(a):
    rest = ", ".join(f"{k}={v}" for k, v in a.items() if k not in ("out", "action", "reason") and v != "")
    return f"{a['out']} {a.get('action') or a.get('reason') or ''}{f' ({rest})' if rest else ''}".strip()

def show(x, answers):
    print(f"\n{x['id']}  screen: {x['screen']}  before: {x['history'] or 'nothing'}")
    print(f"  {'time':>5}  {'heard':18}{'expected':62}answer")
    for s, a in zip(x["steps"], answers):
        heard = s.get("word") or f"({s['pause']} s silence)"
        print(f"  {s['t']:5.2f}  {heard:18}{short(s['expect']):62}{'same' if a == s['expect'] else short(a)}")

if __name__ == "__main__":
    path, *ids = [a for a in sys.argv[1:] if a not in ("-v", "--practice")]
    spec = importlib.util.spec_from_file_location("version", path)
    version = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(version)
    tests, screens, phone = load("practice.json" if "--practice" in sys.argv else "test.json")
    if ids:
        for x in tests:
            if x["id"] in ids:
                show(x, run(version, x, screens, phone))
        sys.exit()
    ocr = [x for x in tests if "needs_ocr" in x["tags"]]
    tests = [x for x in tests if x not in ocr]
    report(*score(tests, [run(version, x, screens, phone) for x in tests], screens), "-v" in sys.argv)
    c, _ = score(ocr, [run(version, x, screens, phone) for x in ocr], screens)
    if ocr:
        print(f"Needs OCR, not in the scores: {c['all']['correct']} of {c['all']['commands']} correct")
