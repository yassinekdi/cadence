"""Shows the results of android/run.sh: eval/speech/phone.py
Checks that the phone writes the same text as the computer, and gives the real delay, computing time included."""
import json, statistics
from score import AUDIO, RESULTS, align, words

clips = {c["id"]: c for c in json.loads((AUDIO / "clips.json").read_text())}
for path in sorted((RESULTS / "phone").glob("*.json")):
    r = json.loads(path.read_text())
    computer = {c["id"]: c["texts"][-1][1] if c["texts"] else "" for c in json.loads((RESULTS / f"{r['model']}.json").read_text())}
    same, delays, costs = 0, [], []
    for c in r["clips"]:
        clip, texts = clips[c["id"]], c["texts"]
        final = texts[-1][1] if texts else ""
        same += final == computer[c["id"]]
        if final != computer[c["id"]]:
            print("   differs:", c["id"], "|", final, "|", computer[c["id"]])
        costs += [x / 1000 for x in c["costs_us"]]
        lang = clip["lang"]
        ref, ends = [], []
        for w, end in zip(clip["text"].lower().split(), clip["ends"]):
            part = words(w, lang)
            ref += part
            ends += [end] * len(part)
        last = words(final, lang)
        for i, p in enumerate(align(ref, last)[0]):
            if p is not None and ends[i] is not None:
                at = None
                for time, text in reversed(texts):
                    if words(text, lang)[:p + 1] != last[:p + 1]:
                        break
                    at = time
                delays.append((at - ends[i]) * 1000)
    delays.sort()
    steps = sorted(x for x in costs if x > max(costs) / 4)
    seconds = sum(c["seconds"] for c in r["clips"])
    print(f"{path.stem} ({r['device']}, {r['big_cores']} big cores): same text as the computer {same}/{len(r['clips'])}, "
          f"delay half {statistics.median(delays):.0f} ms, 9 in 10 {delays[int(.9 * len(delays))]:.0f} ms, computing {sum(costs) / seconds / 10:.0f}% of the time, "
          f"one step {statistics.median(steps):.0f} ms (longest {max(costs):.0f}), latest {max(c['late_ms'] for c in r['clips'])} ms, "
          f"memory {r['memory_mb']} MB, loading {r['loading_s']:.1f} s")
