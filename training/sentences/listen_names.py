"""Says the app names marked "?" in spoken.txt, for the user to judge (docs/plan/step3.md, section 3):
    ~/cadence-models/env/bin/python training/sentences/listen_names.py
Each clip says "Ouvre <name>" with a woman's voice, then a man's. In ~/cadence-models/listen-apps, one file per name. For listening only, never for training."""
import re, wave
from pathlib import Path
import numpy as np, soxr
from piper_tts import PiperVoice

HERE, HOME = Path(__file__).parent, Path.home() / "cadence-models"
OUT = HOME / "listen-apps"
RATE = 22050
FOREIGN = re.compile("[ɹʌɒɪʊθð]")   # English sounds, that a French voice says badly


def spoken():
    """{name: (what the voice reads, to be heard by the user)}"""
    rows = [l.split(" = ") for l in (HERE / "spoken.txt").read_text().splitlines() if l and not l.startswith("#")]
    return {name.removeprefix("? "): (text, name.startswith("? ")) for name, text in rows}


def main():
    names = {l.removeprefix("* ") for l in (HERE / "apps.txt").read_text().splitlines() if l and not l.startswith("#")}
    listed = spoken()
    assert not set(listed) - names, set(listed) - names
    voices = [PiperVoice.load(HOME / f"voices/fr/fr_FR/{v}/medium/fr_FR-{v}-medium.onnx") for v in ("siwis", "tom")]
    bad = []
    for name, (text, _) in listed.items():
        sounds = "".join(sum(voices[0].phonemize(text + "."), []))
        if FOREIGN.search(sounds):
            bad.append(f"{name} = {text} [{sounds}]")
    assert not bad, "English sounds:\n" + "\n".join(bad)
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.wav"):
        old.unlink()
    heard = [(n, t) for n, (t, ask) in listed.items() if ask]
    for i, (name, text) in enumerate(heard, 1):
        parts = []
        for v in voices:
            sound = np.concatenate([c.audio_float_array for c in v.synthesize(f"Ouvre {text}.")])
            parts += [soxr.resample(sound, v.config.sample_rate, RATE), np.zeros(int(0.5 * RATE))]
        with wave.open(str(OUT / f"{i:02} - {name}.wav"), "wb") as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(RATE)
            f.writeframes((np.clip(np.concatenate(parts), -1, 1) * 32767).astype("<i2").tobytes())
    print(len(listed), "spellings,", len(heard), "clips in", OUT)


if __name__ == "__main__":
    main()
