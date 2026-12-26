"""Reads sentences.txt with generated voices (D58): eval/speech/make_voices.py
Writes 16 kHz audio and clips.json (words, with the time each one ends) in ~/cadence-models/audio, outside git (D36).
Run it with ~/cadence-models/env/bin/python."""
import json, wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, soxr
from piper_tts import PiperVoice, SynthesisConfig

HOME = Path.home() / "cadence-models"
OUT = HOME / "audio"
VOICES = {"fr": [("fr/fr_FR/siwis/medium/fr_FR-siwis-medium", None), ("fr/fr_FR/tom/medium/fr_FR-tom-medium", None),
                 ("fr/fr_FR/upmc/medium/fr_FR-upmc-medium", 1)],
          "en": [("en/en_US/lessac/medium/en_US-lessac-medium", None), ("en/en_US/ryan/medium/en_US-ryan-medium", None)]}
BEFORE, AFTER = 0.5, 1.5   # seconds of near silence around the sentence
SPLIT = {"whatsapp": 2, "youtube": 2}   # words that the voices pronounce as two
JOINED = ["for a"]                       # and pairs that they pronounce as one
SENTENCES = [[p.strip() for p in line.split("|")] for line in (Path(__file__).parent / "sentences.txt").read_text().splitlines()
             if line and not line.startswith("#")]

def one_per_word(text, ends):
    if len(ends) == len(text.split()):
        return ends
    ends, result = iter(ends), []
    for w in text.split():
        if result and any(p.split()[1] == w and p.split()[0] == before for p in JOINED):
            result.append(result[-1])
        else:
            result.append([next(ends) for _ in range(SPLIT.get(w, 1))][-1])
        before = w
    assert not list(ends), text
    return result

def speak(job):
    lang, path, speaker = job
    voice = PiperVoice.load(HOME / "voices" / f"{path}.onnx", include_alignments=True)
    rate, name, clips = voice.config.sample_rate, path.split("/")[2], []
    noise = np.random.default_rng(0)
    for i, (sentence_lang, text) in enumerate(SENTENCES):
        if sentence_lang != lang:
            continue
        chunks = list(voice.synthesize(text, SynthesisConfig(speaker_id=speaker), include_alignments=True))
        assert len(chunks) == 1, text
        audio, position, ends = chunks[0].audio_float_array, 0, []
        for a in chunks[0].phoneme_alignments:
            if a.phoneme == " ":
                ends.append(position)
            position += a.num_samples
            if a.phoneme not in " $^_":
                last = position
        ends.append(last)
        ends = one_per_word(text.lower(), ends)
        audio = np.concatenate([np.zeros(int(BEFORE * rate)), audio, np.zeros(int(AFTER * rate))])
        audio = soxr.resample(audio, rate, 16000) + noise.normal(0, 0.0005, 1)[0]
        audio = audio * 0.6 + noise.normal(0, 0.0005, len(audio))
        clip = f"{i:02}-{lang}-{name}"
        with wave.open(str(OUT / f"{clip}.wav"), "wb") as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000)
            f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        clips.append({"id": clip, "lang": lang, "text": text, "ends": [round(BEFORE + e / rate, 3) for e in ends]})
    return clips

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(5) as pool:
        clips = sum(pool.map(speak, [(l, *v) for l, vs in VOICES.items() for v in vs]), [])
    (OUT / "clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=1))
    print(len(clips), "clips")
    assert all(len(c["ends"]) == len(c["text"].split()) for c in clips)
