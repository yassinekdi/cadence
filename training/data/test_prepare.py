"""uv run python -m unittest training/data/test_prepare.py"""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import prepare
from cad import data


def clip(i, **more):
    return {"id": f"c{i}", "video": f"v{i}", "at": 0, "seconds": 5, "file": "fr000-0", "speech": 4, "background": 3.6, "kept": True, "why": "x",
            "text": "Il pleut, euh, sur la ville.", **more}


class Prepare(unittest.TestCase):
    def test_compared_without_hesitations_or_repeats(self):
        self.assertEqual(prepare.plain("Euh, je je veux 12 pommes !"), prepare.plain("je veux douze pommes"))
        self.assertEqual(prepare.plain("On fait le on fait le plein, c'est c'est l'artiste"), prepare.plain("on fait le plein c est l artiste"))
        self.assertNotEqual(prepare.plain("il va à Lyon et il va à Paris"), prepare.plain("il va à Paris"))

    def test_decide(self):
        self.assertEqual(prepare.decide("Il pleut.", "Euh, il pleut", None), (True, "Euh, il pleut", "cohere = whisper"))
        self.assertIsNone(prepare.decide("Il pleut", "Il pleure", None)[0])
        self.assertEqual(prepare.decide("Il pleut", "Il pleure", "il pleure")[1], "Il pleure")
        self.assertEqual(prepare.decide("Il pleut", "Il pleure", "il pleut")[1], "Il pleut")
        self.assertEqual(prepare.decide("Il pleut", "Il pleure", "ils pleurent")[0], False)
        self.assertEqual(prepare.decide("Il pleut", "", None)[2], "nothing heard")

    def test_word_by_word(self):
        kept = lambda *texts: prepare.decide(*texts)[0]
        self.assertEqual(prepare.decide("puisque Mogu est grand", "Parce que Mogu est grand", "parce que Mogou est grand"),
                         (True, "Parce que Mogu est grand", "word by word"))
        self.assertFalse(kept("il va à Lyon", "il va à Lion", "il va à Lyonne"))
        self.assertFalse(kept("il va bien à Lyon", "il va à Lyon", "il va bien à Lyonne"))   # a word is missing
        self.assertFalse(kept("il pleut", "", "il pleut"))
        self.assertFalse(kept("il pleut", "il neige", ""))

    def test_choose_is_stable_and_limited(self):
        rows = [{"utt_id": f"{v}-{i}", "original_audio_id": v, "duration": 30} for v in "abc" for i in range(20)]
        chosen = prepare.choose(rows, 120, 330)
        self.assertEqual(chosen, prepare.choose(rows[::-1], 120, 330))
        self.assertEqual(sum(r["duration"] for r in chosen), 330)
        self.assertLessEqual(max(sum(r["duration"] for r in chosen if r["original_audio_id"] == v) for v in "abc"), 120)

    def test_half_a_line_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.jsonl"
            path.write_text('{"file": "a"}\n{"file": "b", "te')
            self.assertEqual(prepare.lines(path), [{"file": "a"}])


class Data(unittest.TestCase):
    def test_merge(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, clips in (("one", [clip(1), clip(2, video="v", seconds=100)]), ("two", [clip(1), clip(3, video="v", seconds=100)])):
                (Path(folder) / name / "lists").mkdir(parents=True)
                (Path(folder) / name / "lists/a.jsonl").write_text("".join(json.dumps(c) + "\n" for c in clips))
            clips, _, removed = data.read([Path(folder) / "one", Path(folder) / "two"])
            self.assertEqual(len(clips), 2)
            self.assertEqual(removed, {"twice": 1, "over the limit per video": 1})

    def test_describe(self):
        clips = [clip(i) for i in range(300)] + [clip(i, background=2.0, kept=False, text=None, why="all different") for i in range(300, 400)]
        s = data.describe(clips, {}, ["il neige"], ["WhatsApp"], act=lambda texts, apps: [None] * len(texts))
        self.assertAlmostEqual(s["kept"], 0.75)
        self.assertEqual(s["validation_words_seen"], 0.5)
        self.assertEqual(s["hesitations"], 1)
        self.assertTrue(any("Noisy clips are rejected" in a for a in s["alerts"]))
        self.assertFalse(any("biggest" in a for a in s["alerts"]))

    def test_voices(self):
        import numpy as np
        a, b = np.array([1, 0], np.float32), np.array([0, 1], np.float32)
        self.assertEqual(data.voices([a, b, a, b, a]), 2)


if __name__ == "__main__":
    unittest.main()
