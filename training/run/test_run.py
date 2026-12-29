"""uv run python -m unittest training.run.test_run"""
import argparse, json, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from cad import train
from . import mix, pick, pod, start, trainer, voices, watch

PUBLISHED = Path.home() / "cadence-models/training/tinyasr-train/train"


def clip(id="a", video="v", text="Bonjour à tous", seconds=5, **more):
    return {"id": id, "video": video, "file": "fr000-00000000", "seconds": seconds, "kept": True, "text": text, "whisper": text, "cohere": text, "gigaam": None, **more}


class Mix(unittest.TestCase):
    names = ["CapCut", "Société Générale", "eBay", "Yuka", "DuckDuckGo"]

    def test_names_in_any_spelling(self):
        for text, name in (("sur Cap Cut hier", "CapCut"), ("à la societe generale.", "Société Générale"), ("d'eBay", "eBay"), ("Duck Duck Go", "DuckDuckGo"), ("les Yukas", "Yuka")):
            self.assertEqual(mix.says(text, self.names), [name], text)
        for text in ("la société est générale", "cap sur le cut", "", "un ukulélé", "Le Bay"):
            self.assertEqual(mix.says(text, self.names), [], text)

    def test_clean(self):
        kept, gone = mix.clean([clip("a"), clip("a"), clip("b", video="test"), clip("c", whisper="sur eBay"), clip("d", kept=False), clip("e", seconds=41)], self.names, {"test"})
        self.assertEqual([k["id"] for k in kept], ["a"])
        self.assertEqual(kept[0]["file"], "fr000-00000000/a.flac")
        self.assertEqual(gone, {"video kept for a test": 1, "name kept for a test": 1, "twice": 1, "too short or too long": 1})

    def test_badly_said_names_are_left_out(self):
        self.assertEqual([c["text"] for c in mix.well_said([{"text": "Ouvre SeLoger."}, {"text": "Ouvre Deezer."}])], ["Ouvre Deezer."])

    def test_the_share_is_in_hours(self):
        o, g = mix.weights([{"seconds": 6}] * 10, [{"seconds": 3}] * 10, 0.3)
        self.assertAlmostEqual(o + g, 1)
        self.assertAlmostEqual(g * 3 / (g * 3 + o * 6), 0.3)
        self.assertGreater(g, 0.45)

    def test_a_video_is_never_on_both_sides(self):
        parts = [mix.part(f"video {i}") for i in range(5000)]
        self.assertEqual(parts, [mix.part(f"video {i}") for i in range(5000)])
        self.assertTrue(0.01 < parts.count("new") / 5000 < 0.03)


class Trainer(unittest.TestCase):
    @unittest.skipUnless(PUBLISHED.exists(), "the published scripts are not on this computer")
    def test_every_correction_finds_its_place(self):
        with tempfile.TemporaryDirectory() as folder:
            trainer.main(PUBLISHED, Path(folder) / "copy")
            train = (Path(folder) / "copy" / trainer.RECIPE / "train.py").read_text()
            self.assertIn("CADENCE_CHECKS", train)
            self.assertEqual(train.count("cadence_note("), 3)
            self.assertNotIn("CADENCE", (PUBLISHED / trainer.RECIPE / "train.py").read_text())

    def test_the_command(self):
        s = train.settings("fr-trial")
        a = argparse.Namespace(work=Path("/data"), out=Path("/workspace"), mix=Path("/data/mix"), start=Path("/data/x"), steps=None, seconds=None, lr_scale=None, int4=False)
        line = " ".join(map(str, start.command(s, "fr-trial-plain", a)))
        for part in ("--start-step 1000 --end-step 4000 --cooldown 1000 --lr-scale 0.3", "--partial-init", "--langs fr,de", "--save-every 250"):
            self.assertIn(part, line)
        a.int4 = True
        line = " ".join(map(str, start.command(s, "fr-trial-plain-int4", a)))
        self.assertIn("--end-step 2500 --cooldown 1500 --lr-scale 0.105", line)
        self.assertTrue(line.endswith("--qat"))

    def test_the_shape_of_the_model(self):
        config = {"runtime_config": {"n_stacks": 2, "pos_dim": 48, "decoder_dim": 512, "joiner_dim": 512, "context": 2, "blank": 0, **{f"{k}.{i}": i + 1 for k in pick.PARTS for i in range(2)}}}
        self.assertEqual((pick.shape(config)["num_heads"], pick.shape(config)["context_size"]), ("1,2", 2))


class Voices(unittest.TestCase):
    def test_spelling_takes_the_longest_name(self):
        how = {"Uber": "ubère", "Uber Eats": "ubère its", "Plus": "plusse"}
        self.assertEqual(voices.spelled("Ouvre Uber Eats, pas Uber.", how), "Ouvre ubère its, pas ubère.")
        self.assertEqual(voices.spelled("Surplus", how), "Surplus")

    def test_what_can_be_said_before_the_user_answers(self):
        todo = [("1", "Ouvre Uber.", 0, "train"), ("2", "Surplus", 0, "train")]
        self.assertEqual([t[0] for t in voices.same(todo, {"Uber": "ubère", "Plus": "plusse"})], ["2"])

    def test_each_name_has_its_own_way(self):
        how = voices.chosen({"Google": "gougueule", "Google Maps": "gougueule mapse", "BeReal": "bi rile"}, ["Google", "BeReal"])
        self.assertEqual(voices.spelled("Google, Google Maps, BeReal", how), "gougueule, Google Maps, bi rile")
        row = lambda kind, cohere, gigaam=None: {"name": "Disney Plus", "kind": kind, "cohere": cohere, "gigaam": gigaam}
        self.assertEqual(voices.understood([row("written", "Ouvre Disney+."), row("written", "Ouvre dix nez", "ouvre dix"), row("spelled", "Ouvre", "ouvre disney plus")]),
                         {"Disney Plus": {"written": 0.5, "spelled": 1.0}})

    def test_programs_share_the_work(self):
        parts = [voices.share(list(range(10)), f"{k}/3") for k in (1, 2, 3)]
        self.assertEqual(sorted(sum(parts, [])), list(range(10)))

    def test_new_voices_and_sentences_stay_apart(self):
        todo, names = voices.plan([f"phrase {i}" for i in range(3000)], 2, ["eBay", "Yuka"])
        parts = {p: [t for t in todo if t[3] == p] for p in ("train", "new")}
        self.assertFalse({t[2] for t in parts["train"]} & {t[2] for t in parts["new"]})
        self.assertFalse({t[1] for t in parts["train"]} & {t[1] for t in parts["new"]})
        self.assertFalse({t[2] for t in parts["train"]} & {t[2] for t in names})
        self.assertEqual(len({t[0] for t in todo}), len(todo))
        self.assertEqual(len(names), 10)
        self.assertEqual(len(voices.descriptions()), voices.VOICES)

    def test_impossible_speeds(self):
        self.assertTrue(voices.fine(1.5, "Ouvre WhatsApp."))
        self.assertFalse(voices.fine(12, "Ouvre WhatsApp."))
        self.assertFalse(voices.fine(0.2, "Stop."))


class Machines(unittest.TestCase):
    def test_a_machine_always_has_an_end(self):
        body = pod.request("cadence-1", "EU-RO-1", "v", 12, "key", datetime(2026, 12, 29, 20, tzinfo=timezone.utc))
        self.assertEqual(body["stopAt"], "2026-12-30T08:00:00Z")
        self.assertEqual(body["cloud"], "SECURE")

    def test_what_wakes_the_agent(self):
        s = train.settings("fr-trial")
        run = lambda at, ended=None: {"steps": 3000, "loss": [], "checks": [], "times": [(at, 1e12)] if at else [], "ended": ended, "scores": []}
        state = lambda plain, noise: {"runs": {"fr-trial-plain": plain, "fr-trial-noise": noise}, "events": [], "today": [], "money": []}
        codes = lambda *a, scored={}, known=(): [c for c, _ in watch.news(s, state(*a), set(known), scored)]
        self.assertEqual(codes(run(450), run(0)), [])
        self.assertEqual(codes(run(500), run(0)), ["fr-trial-plain:score 500", "fr-trial-noise:start"])
        self.assertEqual(codes(run(700), run(10), scored={"fr-trial-plain": {500}}), [])
        self.assertEqual(codes(run(3000, 0), run(10), scored={"fr-trial-plain": {3000}}), ["fr-trial-plain:done"])


if __name__ == "__main__":
    unittest.main()
