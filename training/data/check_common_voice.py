"""Do the clips of Common Voice say what their text says? Two models listen to a random sample.
  python check_common_voice.py FOLDER --clips 1000      on the data server, in the container; the same command goes on after a stop
  python check_common_voice.py FOLDER --list generated.jsonl --sounds generated      the generated voices
Cohere listens to each clip. When it does not hear the text, GigaAM listens too. Writes FOLDER/check/result.jsonl; list.jsonl does not change.
  confirmed   one model hears the text, or each of its words is heard by one of them
  against     both models hear the same other words: probably a wrong text, or another spelling
  unsure      the models do not agree with each other either: often a rare name"""
import argparse, collections, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from training.data.common_voice import tidy
from training.data.prepare import RATE, each_word, lines, plain, say, transcribe, write


def verdict(text, cohere, gigaam=None):
    """None: GigaAM must listen."""
    t, c = plain(tidy(text)), plain(cohere or "")
    if "".join(t) == "".join(c):
        return "confirmed"
    if gigaam is None:
        return None
    g = plain(gigaam)
    if "".join(t) == "".join(g) or c and g and each_word(c, t, g):
        return "confirmed"
    return "against" if c and "".join(c) == "".join(g) else "unsure"


def resample(sound, rate):
    """To 16 kHz. By the spectrum: exact for any rate, and fine for clips of a few seconds."""
    import numpy as np
    if rate == RATE:
        return sound
    size = round(len(sound) * RATE / rate)
    spectrum = np.fft.rfft(sound)
    kept = np.zeros(size // 2 + 1, complex)
    n = min(len(kept), len(spectrum))
    kept[:n] = spectrum[:n]
    return np.fft.irfft(kept, size) * size / len(sound)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--root", type=Path, default=Path("/cadence"))
    p.add_argument("--clips", type=int, default=1000)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--list", default="list.jsonl")
    p.add_argument("--sounds", default="clips")
    a = p.parse_args()
    import soundfile
    work = a.folder / "check"
    (work / "wav").mkdir(parents=True, exist_ok=True)
    chosen = random.Random(1).sample(lines(a.folder / a.list), a.clips)
    for c in chosen:
        wav = work / "wav" / f"{c['id']}.wav"
        if not wav.exists():
            sound, rate = soundfile.read(a.folder / a.sounds / c["file"], always_2d=True)
            part = wav.with_suffix(".part")
            soundfile.write(part, resample(sound.mean(1), rate).clip(-1, 1), RATE, "PCM_16", format="WAV")
            part.replace(wav)
    say(f"Cohere, {len(chosen)} clips, {sum(c['seconds'] for c in chosen) / 3600:.2f} h")
    cohere = transcribe(a.root, work, "cohere", "cohere.gguf", [c["id"] for c in chosen], a.threads, "fr", "--style", "verbatim")
    left = [c["id"] for c in chosen if verdict(c["text"], cohere[c["id"]]) is None]
    say(f"GigaAM, {len(left)} clips")
    gigaam = transcribe(a.root, work, "gigaam", "gigaam.gguf", left, a.threads, "fr")
    rows = [c | {"cohere": cohere[c["id"]], "gigaam": gigaam.get(c["id"])} for c in chosen]
    for r in rows:
        r["verdict"] = verdict(r["text"], r["cohere"], r["gigaam"] or "")
    write(work / "result.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    for wav in (work / "wav").glob("*.wav"):
        wav.unlink()
    say("Finished:", ", ".join(f"{k} {n / len(rows):.1%}" for k, n in collections.Counter(r["verdict"] for r in rows).most_common()))


if __name__ == "__main__":
    main()
