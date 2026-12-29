"""Makes the generated voices on the GPU with Qwen3-TTS (D109). The voices are invented from a description: no real person is cloned.

  python voices.py design WORK                     60 voices, one reference clip each
  python voices.py sample WORK SENTENCES           24 clips for the user: 12 app names, as written and as spelled in spoken.txt
  python voices.py both WORK                       every name of spoken.txt, as written and as spelled, by 4 voices: WORK/both/ and both.jsonl
  python voices.py choose RESULT CHOSEN            on the user's computer: from what the models heard (check_common_voice.py), the names to spell
  python voices.py say WORK SENTENCES --per-sentence 2 --names heldout.txt [--spelled CHOSEN] [--minutes 90]
  python voices.py say WORK SENTENCES --same           only the sentences that --spelled does not change: useful work while the user listens

say writes WORK/generated/*.flac and generated.jsonl for mix.py, and WORK/names/ for cad: names kept out of training, by voices kept out too.
It can be stopped and started again: what is done stays. One program does not keep the GPU busy: start several, with --part 1/3, 2/3 and 3/3, and --batch."""
import argparse, fcntl, hashlib, json, random, re, time, unicodedata
from pathlib import Path

HERE = Path(__file__).parent
DESIGN, SAY = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
RATE, BATCH, VOICES, NEW_VOICES = 16000, 32, 60, 6         # the last 6 voices are never in training
REFERENCE = "Bonjour, je regarde mon téléphone pendant que le café coule, et je te rappelle dans cinq minutes."
WHO = [f"{who} {age}" for who in ("Un homme", "Une femme") for age in ("d'une vingtaine d'années", "d'une trentaine d'années", "d'une cinquantaine d'années", "de plus de soixante-dix ans", "très jeune, tout juste adulte")]
HOW = ("voix grave et posée", "voix claire et rapide", "voix fatiguée, peu articulée", "voix enjouée", "voix douce, presque basse", "voix un peu rauque", "débit rapide, impatient", "débit lent, hésitant", "ton neutre du quotidien")
WHERE = ("français de Paris", "léger accent du Midi", "léger accent belge", "léger accent québécois", "léger accent d'Afrique de l'Ouest", "léger accent du Maghreb", "français sans accent marqué")
ASK = ("Ouvre {}.", "Lance {} s'il te plaît.", "Va sur {}.", "Tu peux ouvrir {} ?", "Euh, mets {}.")


def descriptions():
    """Every kind of person, tone and accent comes back about as often."""
    r = random.Random(5)
    turn = lambda things: [x for _ in range(VOICES // len(things) + 1) for x in r.sample(things, len(things))][:VOICES]
    return [f"{a}, {b}, {c}. Parle naturellement, comme à son téléphone, sans jouer la comédie." for a, b, c in zip(turn(WHO), turn(HOW), turn(WHERE))]


def spelling():
    rows = [l.split(" = ") for l in (HERE.parent / "sentences/spoken.txt").read_text().splitlines() if l and not l.startswith("#")]
    return {name.removeprefix("? "): text for name, text in rows}


def spelled(text, how):
    """What the voice reads. The text to learn keeps the real name. The longest names first: "Uber Eats" before "Uber"."""
    names = sorted(how, key=len, reverse=True)
    return re.sub("|".join(rf"(?<!\w){re.escape(n)}(?!\w)" for n in names), lambda m: how[m.group()], text) if names else text


def chosen(how, names):
    """Only these names are spelled. The others stay as written, also inside a longer name: "Google" does not change "Google Maps"."""
    return {n: text if n in names else n for n, text in how.items()}


def understood(rows):
    """{name: {"written": share, "spelled": share}}: how often one of the two models writes the name."""
    flat = lambda text: re.sub(r"[\W_]", "", unicodedata.normalize("NFKD", text or "").lower().replace("+", "plus"))
    heard = {}
    for r in rows:
        heard.setdefault(r["name"], {}).setdefault(r["kind"], []).append(flat(r["name"]) in flat(r["cohere"]) or flat(r["name"]) in flat(r["gigaam"]))
    return {n: {k: sum(v) / len(v) for k, v in kinds.items()} for n, kinds in heard.items()}


def share(todo, part):
    """The clips of one program out of several: "2/3" is the second of three."""
    k, n = map(int, part.split("/"))
    return todo[k - 1::n]


def add(path, text):
    """Several programs write in the same file: one at a time."""
    with path.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(text)
        f.flush()


def same(todo, how):
    """Those read the same way with or without --spelled."""
    return [t for t in todo if spelled(t[1], how) == t[1]]


def plan(texts, per_sentence, heldout):
    """[(id, text, voice, part)]. Sentences of the "new" part are said by voices that training never hears. Shuffled, so that stopping early stays varied."""
    old, new, out = range(VOICES - NEW_VOICES), range(VOICES - NEW_VOICES, VOICES), []
    for text in dict.fromkeys(texts):
        key = hashlib.sha256(text.encode()).hexdigest()
        r = random.Random(key)
        if int(key, 16) % 100 < 3:
            out.append((f"{key[:12]}-new", text, r.choice(new), "new"))
        else:
            out += [(f"{key[:12]}-{v}", text, v, "train") for v in r.sample(old, per_sentence)]
    random.Random(6).shuffle(out)
    names = [(f"name-{i:03}", ask.format(n), new[(i + j) % NEW_VOICES], "names", n) for i, (n, j, ask) in enumerate((n, j, ask) for n in heldout for j, ask in enumerate(ASK))]
    return out, names


def fine(seconds, text):
    """A voice that repeats itself, stops or stays silent gives an impossible speed. The words are not checked."""
    return 0.4 <= seconds <= 30 and 4 <= len(text) / seconds <= 30


def pieces(decode, codes, size):
    """Turns the codes into sound a few clips at a time: 48 at once filled the memory of the GPU."""
    import torch
    out = []
    for i in range(0, len(codes), size):
        wavs, rate = decode(codes[i:i + size])
        out += wavs
    torch.cuda.empty_cache()                # other programs share this GPU
    return out, rate


def load(name, size=4):
    import torch
    from qwen_tts import Qwen3TTSModel
    model = Qwen3TTSModel.from_pretrained(name, device_map="cuda:0", dtype=torch.bfloat16, attn_implementation="sdpa")
    whole = model.model.speech_tokenizer.decode
    model.model.speech_tokenizer.decode = lambda codes: pieces(whole, codes, size)
    return model


def trimmed(sound, rate):
    """16 kHz, without the long silences at both ends."""
    import numpy as np, soxr
    sound = soxr.resample(np.asarray(sound, "float32"), rate, RATE)
    loud = np.flatnonzero(np.abs(sound) > 0.02 * max(1e-6, np.abs(sound).max()))
    return sound[max(0, loud[0] - RATE // 5):loud[-1] + RATE // 3] if len(loud) else sound[:0]


def french(model):
    """The name of the language, as this model writes it."""
    return next((l for l in model.get_supported_languages() or [] if l.lower() == "french"), "French")


def prompts(work, model, voices):
    return {v: model.create_voice_clone_prompt(ref_audio=str(work / f"voices/{v:02}.wav"), ref_text=REFERENCE) for v in voices}


def speak(model, todo, prompt, how, folder, tokens=400):
    """Says a list of (id, text, voice, ...). Gives {id: samples} for those that are fine."""
    import soundfile as sf
    out, folder = {}, Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    read = [spelled(t[1], how) for t in todo]
    wavs, rate = model.generate_voice_clone(text=read, language=[french(model)] * len(todo), voice_clone_prompt=[p for t in todo for p in prompt[t[2]]],
                                            max_new_tokens=tokens)
    for t, wav in zip(todo, wavs):
        sound = trimmed(wav, rate)
        if len(sound) and fine(len(sound) / RATE, t[1]):
            sf.write(folder / f"{t[0]}.flac", sound, RATE, subtype="PCM_16")
            out[t[0]] = len(sound)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("design", "sample", "both", "choose", "say")); p.add_argument("work", type=Path); p.add_argument("sentences", type=Path, nargs="?")
    p.add_argument("--per-sentence", type=int, default=2); p.add_argument("--names", type=Path); p.add_argument("--spelled", type=Path, help="the names to spell, one per line"); p.add_argument("--same", action="store_true")
    p.add_argument("--part", default="1/1"); p.add_argument("--batch", type=int, default=BATCH)
    p.add_argument("--minutes", type=float, default=90, help="stops after this time: money")
    a = p.parse_args()
    import soundfile as sf
    if a.what == "design":
        (a.work / "voices").mkdir(parents=True, exist_ok=True)
        model, who = load(DESIGN), descriptions()
        for i in range(0, VOICES, 10):
            some = who[i:i + 10]
            wavs, rate = model.generate_voice_design(text=[REFERENCE] * len(some), language=[french(model)] * len(some), instruct=some)
            for j, wav in enumerate(wavs):
                sf.write(a.work / f"voices/{i + j:02}.wav", wav, rate)
        (a.work / "voices/who.json").write_text(json.dumps(who, ensure_ascii=False, indent=1))
        return print(f"{VOICES} voices")
    if a.what == "choose":
        heard = understood([json.loads(l) for l in a.work.read_text().splitlines()])
        names = sorted(n for n, x in heard.items() if x.get("spelled", 0) > x.get("written", 0))
        a.sentences.write_text("".join(n + "\n" for n in names))
        return print(f"{len(names)} of {len(heard)} names are better understood as spelled")
    if a.what == "both":
        import torch
        torch.cuda.set_per_process_memory_fraction(0.21)      # it runs next to the others: it stops itself before it takes their memory
        how, model = spelling(), load(SAY, 1)
        prompt, r, small = prompts(a.work, model, range(VOICES)), random.Random(9), min(a.batch, 12)
        said = [(n, v) for n in sorted(how) for v in r.sample(range(VOICES), 4)]
        for kind, read in (("written", {}), ("spelled", how)):
            todo = [(f"{i:04}-{kind}", f"Ouvre {n}, s'il te plaît.", v, n) for i, (n, v) in enumerate(said)]
            for group in (todo[i:i + small] for i in range(0, len(todo), small)):
                found = speak(model, group, prompt, read, a.work / "both", 125)      # 10 s at most
                add(a.work / "both.jsonl", "".join(json.dumps({"id": t[0], "file": f"{t[0]}.flac", "seconds": round(found[t[0]] / RATE, 3), "text": t[1], "voice": t[2], "name": t[3], "kind": kind}, ensure_ascii=False) + "\n"
                                                   for t in group if t[0] in found))
            print(kind, "done", flush=True)
        return
    sentences = [json.loads(l) for l in a.sentences.read_text().splitlines()]
    how, model = spelling(), load(SAY)
    if a.what == "sample":
        r = random.Random(8)
        names, prompt = r.sample(sorted(how), 12), prompts(a.work, model, range(24))
        for kind, read in (("written", {}), ("spelled", how)):
            todo = [(f"{i:02}-{kind}", f"Ouvre {n}, s'il te plaît.", i + 12 * (kind == "spelled")) for i, n in enumerate(names)]
            done = speak(model, todo, prompt, read, a.work / "sample")
            print(kind, f"{len(done)} of 12")
        asked = [{"id": f"{i:02}-{k}", "sound": f"{i:02}-{k}.flac", "question": f'Does it say "{n}" as a French person would, in a natural voice?'} for i, n in enumerate(names) for k in ("written", "spelled")]
        return (a.work / "sample/questions.json").write_text(json.dumps(asked, ensure_ascii=False))
    todo, names = plan([s["text"] for s in sentences], a.per_sentence, [l for l in a.names.read_text().splitlines() if l] if a.names else [])
    if a.same:
        todo = same(todo, how)
    elif not a.names:
        p.error("--names is needed, except with --same")
    done_file, end = a.work / "generated.jsonl", time.time() + 60 * a.minutes
    tried_file = a.work / "tried.txt"
    tried = set(tried_file.read_text().split()) if tried_file.exists() else set()
    prompt, read = prompts(a.work, model, range(VOICES)), chosen(how, a.spelled.read_text().splitlines()) if a.spelled else {}
    todo, first = share(todo, a.part), a.part.startswith("1/")
    if first and not a.same and not (a.work / "names.jsonl").exists():
        found = {k: v for i in range(0, len(names), BATCH) for k, v in speak(model, names[i:i + BATCH], prompt, read, a.work / "names").items()}
        (a.work / "names.jsonl").write_text("".join(json.dumps({"id": t[0], "text": t[1], "name": t[4]}, ensure_ascii=False) + "\n" for t in names if t[0] in found))
    left, begun, made = [t for t in todo if t[0] not in tried], time.time(), 0
    for i in range(0, len(left), a.batch * 8):
        near = sorted(left[i:i + a.batch * 8], key=lambda t: len(t[1]))       # same length together: faster
        for group in (near[k:k + a.batch] for k in range(0, len(near), a.batch)):
            found = speak(model, group, prompt, read, a.work / "generated")
            add(done_file, "".join(json.dumps({"id": t[0], "file": f"{t[0]}.flac", "seconds": round(found[t[0]] / RATE, 3), "samples": found[t[0]], "text": t[1], "voice": t[2], "part": t[3]}, ensure_ascii=False) + "\n"
                                   for t in group if t[0] in found))
            add(tried_file, "".join(t[0] + "\n" for t in group))
            made += sum(found.values()) / RATE
        print(f"{min(len(todo), len(todo) - len(left) + i + a.batch * 8)} of {len(todo)}, {made / 3600:.1f} h of voices in {(time.time() - begun) / 60:.0f} min", flush=True)
        if time.time() > end:
            print("Time is up: what is made is enough to go on, or start again")
            break


if __name__ == "__main__":
    main()
