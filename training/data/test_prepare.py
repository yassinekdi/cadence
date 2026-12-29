"""uv run python -m unittest training/data/test_prepare.py"""
import argparse, json, sys, tempfile, unittest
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

    def test_whisper_and_gigaam_against_cohere(self):
        decide = lambda whisper, cohere: prepare.decide(whisper, cohere, whisper)
        for less, more in (("Donc du coup, le coût est fort", "Donc du coup, le coût eh bien est fort"), ("Et puis je voulais", "Et puis bah je voulais"),
                           ("cet objet-là.", "cet objet-là. D'accord ?"), ("on fait des vidéos, de la forge", "on fait euh voilà des vidéos alors de la forge")):
            self.assertEqual(decide(less, more), (True, more, "cohere + small words"))
            self.assertEqual(decide(more, less), (True, more, "gigaam = whisper"))      # Cohere misses it: no change
        for with_ne, without in (("ils ne connaissaient pas", "ils connaissaient pas"), ("ce n'est pas bon", "c'est pas bon"), ("il n'y a pas", "bah il y a pas")):
            self.assertEqual(decide(with_ne, without), (False, None, "only ne differs"))
            self.assertEqual(decide(without, with_ne)[0], False)
        self.assertEqual(decide("mon bonheur", "ma bonne heure"), (True, "mon bonheur", "gigaam = whisper"))
        self.assertEqual(decide("il pleut", "bah il neige")[1], "il pleut")

    def test_english(self):
        plain = lambda text: prepare.plain(text, "en")
        for one, other in (("Set 12 timers", "set twelve timers"), ("I don't know, it's 25%", "I do not know. It is twenty-five percent"), ("You can't", "you cannot"),
                           ("We're gonna go", "we are going to go"), ("Um, I'll come", "I will come"), ("1,000 people", "1000 people"),
                           ("the 26th, the 20th", "the twenty-sixth, the twentieth"), ("in 1564", "in fifteen sixty-four"), ("They organised it", "they organized it")):
            self.assertEqual(plain(one), plain(other))
        for one, other in (("I can do it", "I can't do it"), ("in 1990", "in 90"), ("John's car", "John is car"), ("5 cars", "15 cars"), ("1.5", "one five")):
            self.assertNotEqual(plain(one), plain(other))
        decide = lambda *texts: prepare.decide(*texts, "en")
        self.assertEqual(decide("I don't have 5", "I do not have five", None), (True, "I do not have five", "cohere = whisper"))
        self.assertEqual(decide("It works", "Well it works", "it works"), (True, "It works", "gigaam = whisper"))      # no list of small words yet

    def test_a_work_keeps_its_language(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder) / "data/x"
            job.mkdir(parents=True)
            for state in ({"active": 9, "goal": 1}, {"active": 0, "goal": 1, "lang": "fr"}):      # the first French works did not save it
                (job / "state.json").write_text(json.dumps(state))
                with self.assertRaisesRegex(prepare.Stop, "in fr"):
                    prepare.run(Path(folder), job, argparse.Namespace(lang="en"))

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
            self.assertEqual(removed, {"twice": 1, "kept for a test": 0, "over the limit per video": 1})

    def test_languages_apart(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, files in (("a", ["fr000-0"]), ("b", ["en000-0", "en100-0"]), ("c", ["fr100-0"]), ("mixed", ["fr000-0", "en000-0"])):
                (root / name / "lists").mkdir(parents=True)
                for f in files:
                    (root / name / f"lists/{f}.jsonl").write_text("")
            self.assertEqual(data.by_language([root / "a", root / "b", root / "c"]), {"fr": [root / "a", root / "c"], "en": [root / "b"]})
            with self.assertRaises(data.store.Problem):
                data.by_language([root / "mixed"])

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
