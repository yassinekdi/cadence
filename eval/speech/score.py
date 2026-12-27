"""Compares the results of run_model.py: eval/speech/score.py [-v]
-v lists every sentence that was not understood word for word.
With VOICE=user-noisy (people talking behind) or VOICE=user-quiet before the command, this script, run_model.py and phone.py
use the user's recordings instead of the generated voices."""
import json, os, re, statistics, sys
from collections import defaultdict
from pathlib import Path

HOME = Path.home() / "cadence-models"
AUDIO, RESULTS = (HOME / (d + ("-" + os.environ["VOICE"] if os.environ.get("VOICE") else "")) for d in ("audio", "results"))
HESITATIONS = {"euh", "heu", "um", "uh", "hum", "hmm"}   # not mistakes, whether they are written or not
NUMBERS = {"fr": {"10": "dix", "12": "douze", "1": "une", "40": "quarante"}, "en": {"10": "ten", "12": "twelve"}}
# Same sound, other spelling: the rules can accept both, so it is not a speech mistake.
SAME = [("whats app", "whatsapp"), ("what's app", "whatsapp"), ("you tube", "youtube"), ("blue tooth", "bluetooth"),
        ("flash light", "flashlight"), ("i'll", "i will"), ("vas y", "vasy")]

def words(text, lang):
    text = re.sub(r"<[^>]*>", " ", text.lower()).replace("’", "'").replace("-", " ")
    text = re.sub(r"(\d+)\s*(?:h|:)\s*(\d+)", r"\1 heure \2", text)
    text = re.sub(r"[^\w' ]", " ", text)
    text = " ".join(NUMBERS[lang].get(w, w) for w in text.split())
    for a, b in SAME:
        text = re.sub(rf"\b{a}\b", b, text)
    return [w for w in text.split() if w not in HESITATIONS]

def sound(text, lang, cache={}):
    """How the text is pronounced, so that "mets" and "mais" are the same."""
    from piper_tts.phonemize_espeak import EspeakPhonemizer
    engine = cache.setdefault("engine", EspeakPhonemizer())
    letters = "".join(sum(engine.phonemize({"fr": "fr", "en": "en-us"}[lang], text), []))
    return re.sub(r"[\W_ˈˌː]", "", letters)

def align(ref, hyp):
    """For each word of ref, its place in hyp if it is there. And the number of mistakes."""
    d = [[i + j if not i * j else 0 for j in range(len(hyp) + 1)] for i in range(len(ref) + 1)]
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]))
    places, i, j = [None] * len(ref), len(ref), len(hyp)
    while i and j:
        if d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            i, j = i - 1, j - 1
            if ref[i] == hyp[j]:
                places[i] = j
        elif d[i][j] == d[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return places, d[-1][-1]

if __name__ == "__main__":
    clips = {c["id"]: c for c in json.loads((AUDIO / "clips.json").read_text())}
    print(f"{'':20}{'words wrong':>12}{'sentences right':>17}{'by sound':>10}{'delay: half':>13}{'9 in 10':>9}{'last word':>11}{'wrong guess':>13}")
    for path in sorted(RESULTS.glob("*.json")):
        if path.stem.endswith("-speed"):
            continue
        total, bad = defaultdict(lambda: defaultdict(list)), []
        for r in json.loads(path.read_text()):
            c = clips[r["id"]]
            lang, t = c["lang"], total[c["lang"]]
            raw = c["text"].lower().split()
            ref, ends = [], []
            for w, end in zip(raw, c["ends"]):   # "vas-y" is one word here too
                part = words(w, lang)
                part = ["vasy"] if part == ["vas", "y"] else part
                ref += part
                ends += [end] * len(part)
            history = [(at, words(text, lang)) for at, text in r["texts"]]
            final = history[-1][1] if history else []
            places, wrong = align(ref, final)
            t["words"].append(len(ref)); t["wrong"].append(wrong); t["right"].append(wrong == 0)
            t["sound"].append(sound(" ".join(ref), lang) == sound(" ".join(final), lang))
            if wrong:
                bad.append((r["id"], " ".join(ref), " ".join(final)))
            for i, p in enumerate(places):
                if p is None:
                    continue
                at = None   # since when the text is right up to this word, for good
                for time, h in reversed(history):
                    if h[:p + 1] != final[:p + 1]:
                        break
                    at = time
                if ends[i] is None:
                    continue
                t["delay"].append(at - ends[i])
                if i == len(ref) - 1:
                    t["last"].append(at - ends[i])
            # a word was shown, then replaced by a different one (not just completed: "what" then "whatsapp")
            t["guess"].append(any(not f.startswith(w) for _, h in history for w, f in zip(h, final)))
        for lang in ("fr", "en"):
            t = total[lang]
            delay = sorted(t["delay"])
            ms = lambda s: f"{s * 1000:.0f} ms"
            print(f"{path.stem:18}{lang}{sum(t['wrong']) / sum(t['words']):12.0%}{sum(t['right']):>11} of {len(t['right'])}{sum(t['sound']):>10}"
                  f"{ms(statistics.median(delay)):>13}{ms(delay[int(len(delay) * .9)]):>9}{ms(statistics.median(t['last'])):>11}{sum(t['guess']) / len(t['guess']):13.0%}")
        if "-v" in sys.argv:
            for b in bad:
                print("   ", *b, sep="  |  ")
    print()
    for path in sorted(RESULTS.glob("*-speed.json")):
        print(path.stem[:-6], path.read_text())
