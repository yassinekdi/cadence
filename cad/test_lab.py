"""uv run python -m unittest cad.test_lab"""
import json, tempfile, unittest
from pathlib import Path
from . import data, hear, speech, store, train
from .categories import split
from .label import parts, within
from .phone import compare, delays, missed, read, state
from .speech import Growing
from .lab import found, gaps, in_letters, judge, named, score, scored, understood, words
from .store import Problem

VERSION = {"speech": {"languages": ["fr", "en"]}, "rules": {"actions": ["open_app", "go_back"]}}
PIECE = 0.02


def heard(events, steps=(), shift=0.0):
    return {"id": "a", "run": 0, "shift": shift, "computing": 1, "seconds": 10, "steps": list(steps),
            "events": [{"piece": round((at + shift) / PIECE) - 1, "language": 0, "type": kind, "words": [{"text": w} for w in text.split()]} for at, kind, text in events]}


def step(name, at, action="open_app", out="ACT"):
    return {"at": at, "out": out, "action": action, "name": name}


class Lab(unittest.TestCase):
    clip = {"id": "a", "lang": "fr", "text": "ouvre Chrome", "expect": [{"action": "open_app", "name": "Chrome"}]}

    def test_words(self):
        self.assertEqual(words("Euh, mets 12 minutes", "fr"), ["mets", "douze", "minutes"])
        self.assertEqual(words("Open What's App", "en"), ["open", "whatsapp"])

    def test_numbers_are_scored_in_letters(self):
        for n, text in ((0, "zéro"), (17, "dix-sept"), (21, "vingt et un"), (71, "soixante et onze"), (80, "quatre-vingt"), (81, "quatre-vingt un"),
                        (99, "quatre-vingt dix-neuf"), (100, "cent"), (1000, "mille"), (1990, "mille neuf cent quatre-vingt dix"), (2_000_000, "deux million")):
            self.assertEqual(in_letters(n), text)
        for one, other in (("à 8h30", "à huit heures trente"), ("8 h", "huit heures"), ("25%", "vingt-cinq pour cent"), ("2 millions", "deux millions"),
                           ("10 000 habitants", "dix mille habitants"), ("1 minute", "une minute"), ("1 jour", "un jour"), ("200 euros", "deux cents euros"),
                           ("le 1er mai", "le premier mai"), ("3,5 km", "trois virgule cinq km"), ("80 ans", "quatre-vingts ans"), ("5:30", "cinq heures trente"),
                           ("le 15e", "le quinzième"), ("5ème", "cinquième"), ("9e", "neuvième"), ("21e", "vingt et unième"), ("4e", "quatrième")):
            self.assertEqual(scored(one, "fr"), scored(other, "fr"))
        self.assertNotEqual(scored("6 heures", "fr"), scored("dix heures", "fr"))
        self.assertEqual(scored("Set 10 timers", "en"), words("Set 10 timers", "en"))

    def test_a_name_in_any_spelling(self):
        for text, names in (("sur Tik Tok hier", ["TikTok"]), ("de chez décathlon", ["Decathlon"]), ("sur Canal+", ["Canal Plus"]), ("d'Airbnb, oui", ["Airbnb"]), ("sur TF 1 plus", ["TF1 Plus"])):
            self.assertTrue(named(text, names), text)
        for text, names in (("un youtubeur", ["YouTube"]), ("sur canal", ["Canal Plus"]), ("", ["Uber"])):
            self.assertFalse(named(text, names), text)

    def test_only_the_name_is_scored(self):
        clip = {"id": "a", "lang": "fr", "text": "TikTok", "spellings": ["TikTok"], "expect": []}
        for text, right in (("va sur tik tok", 1), ("va sur le toit", 0)):
            h = heard([(1, "partial", text)])
            judge(VERSION, clip, h)
            self.assertEqual((h["said"], len(h["words"])), (1, right))

    def test_found_ignores_other_talk(self):
        self.assertEqual(found(["ouvre", "chrome"], ["il", "pleut", "ouvre", "la", "chrome"]), {0, 1})
        self.assertEqual(found(["ouvre", "chrome"], ["chrome", "ouvre"]).__len__(), 1)

    def test_a_word_that_disappears_starts_again(self):
        h = heard([(1.0, "partial", "Ouvre Chrome"), (1.2, "partial", "Ouvre Crème"), (1.6, "commit", "Ouvre Chrome")], shift=0.14)
        judge(VERSION, self.clip, h)
        self.assertEqual(h["words"], {0: 1.0, 1: 1.6})

    def test_final_words_stay(self):
        h = heard([(1.0, "commit", "Ouvre"), (1.4, "partial", "Chrome")])
        judge(VERSION, self.clip, h)
        self.assertEqual(h["words"], {0: 1.0, 1: 1.4})

    def test_actions(self):
        clip = {**self.clip, "expect": self.clip["expect"] + [{"action": "call", "contact": "Paul"}], "also_fine": [{"action": "open_app", "name": "Drive"}]}
        h = heard([], [step("Drive", 1), step("Chrome", 2), step("Chrome", 3), step("x", 3, "app_not_found", "CANNOT")])
        judge(VERSION, clip, h)
        self.assertEqual((h["expected"], h["right"], [w["at"] for w in h["wrong"]]), (1, {"0 open_app": 2}, [3]))
        s = score([h, {**h, "run": 1, "right": {}}])
        self.assertEqual((s["commands"], s["commands_right"], s["wrong_actions"]), (1, [1, 0], [1, 1]))

    def test_words_never_seen_in_training(self):
        h = heard([(1.0, "commit", "Ouvre Chrome")])
        judge(VERSION, self.clip, h, {"ouvre"})
        s = score([h, {**h, "run": 1, "words": {0: 1.0}}])
        self.assertEqual((s["words_seen"], s["words_seen_right"], s["words_new"], s["words_new_right"]), (1, [1, 1], 1, [1, 0]))
        h = heard([])
        judge(VERSION, self.clip, h)
        self.assertNotIn("words_new", score([h]))       # no training data: nothing to compare with

    def test_right_words_by_group(self):
        h = {"id": "a", "run": 0, "said": 4, "words": {0: 1.0}, "expected": 0, "right": {}, "wrong": [], "groups": {"Speed": "fast", "Length": None}}
        s = score([h, {**h, "id": "b", "words": {}}, {**h, "id": "c", "groups": {"Speed": "slow"}}])
        self.assertEqual(s["groups"], {"Speed": {"fast": {"words": 8, "right": [1]}, "slow": {"words": 4, "right": [1]}}})

    def test_the_final_sets_give_one_score(self):
        self.assertEqual([split(s) for s in ("fleurs-dev", "noisy", "fleurs-final", "names", "sessions")], [True, True, False, False, False])

    def test_the_same_command_twice(self):
        back = lambda at: {"action": "go_back", "at": at}
        h = heard([], [step(None, 1.5, "go_back"), step(None, 4, "go_back"), step(None, 30, "go_back")])
        judge(VERSION, {**self.clip, "expect": [back(1), back(3), back(5)]}, h)
        self.assertEqual((h["right"], len(h["wrong"])), ({"0 go_back": 1.5, "1 go_back": 4}, 1))   # the last one came too late

    def test_growing_text(self):
        g = Growing()
        texts = ["", "ou", "ouvre g", "ouvre gmail"] + ["ouvre gmail"] * 40 + ["ouvre gmail retour"]
        events = [(e["type"], " ".join(w["text"] for w in e["words"])) for t in texts for e in g.update(t)]
        self.assertEqual(events, [("partial", "ou"), ("commit", "ouvre"), ("partial", "g"), ("partial", "gmail"), ("commit", "gmail"), ("partial", "retour")])

    def test_gaps_only_compare_what_both_got(self):
        a = [{"id": "a", "run": 0, "words": {0: 1.0, 1: 2.0}}, {"id": "a", "run": 1, "words": {0: 1.0}}]
        b = [{"id": "a", "run": 0, "words": {0: 1.5}}, {"id": "a", "run": 1, "words": {0: 0.5}}]
        self.assertEqual(gaps(a, b, "words"), [[0.5], [-0.5]])


    def test_only_recordings_that_every_version_understands(self):
        clips, one = [{"id": "a", "lang": "fr"}, {"id": "b", "lang": "en"}], lambda *l: {"speech": {"languages": list(l)}}
        self.assertEqual([c["id"] for c in understood(clips, [one("fr", "en"), one("en")])], ["b"])
        self.assertEqual(len(understood(clips, [one("fr", "en"), one("auto")])), 2)
        with self.assertRaises(Problem):
            understood(clips, [one("fr"), one("en")])


class Hear(unittest.TestCase):
    def test_answers_are_kept_and_not_asked_again(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            clips = [{"id": i, "sound": "", "question": "?"} for i in "abc"]
            (folder / "names.json").write_text(json.dumps(clips))
            hear.save("names", clips[0], "Oui", folder)
            hear.save("names", clips[1], "djaou", folder)
            self.assertEqual(hear.answers("names", folder), {"a": True, "b": "djaou"})
            self.assertEqual(hear.waiting(folder), {"names": clips[2:]})
            hear.save("names", clips[2], "n", folder)
            self.assertEqual(hear.waiting(folder), {})


class Phone(unittest.TestCase):
    def test_missed_is_counted_sentence_by_sentence(self):
        self.assertEqual(missed([2, 0, 1], [1, 1, 1]), 1)   # an extra action elsewhere does not hide it

    def test_compare(self):
        said = [{"expect": e} for e in ({"action": "open_app", "name": "Yahoo\xa0Mail"}, {"action": "search", "text": "x"}, {"action": "go_back"}, {"action": "go_back"})]
        did = [{"action": "go_back", "name": None}, {"action": "open_app", "name": "Yahoo Mail"}, {"action": "go_back", "name": None}]
        self.assertEqual(compare(said, did), {"commands": 3, "right": 2, "ran": 3})   # search is not known by the app

    def test_parts_keep_every_word(self):
        texts = {"a": [[1, 1.4, " one"], [1.5, 2, " two"], [5, 5.5, " three"]], "b": [[1.2, 2.1, " uno"]]}
        cut = parts(texts, 6)
        self.assertEqual(cut, [(0.5, 2.6), (4.5, 6)])
        self.assertEqual([within(texts, *c)["a"] for c in cut], ["one two", "three"])

    def test_draw(self):
        names = ["1798325910310", "1798326852171", "1798327079483", "1798328049072", "1798366767906"]   # the first is one of the 13
        self.assertEqual([state(n, set()) for n in names], ["usable", "set aside", "usable", "set aside", "set aside"])
        self.assertEqual(state("1798327079483", {"1798327079483"}), "set aside")

    def test_read_keeps_no_text(self):
        step = {"type": "step", "at_pause": True, "word_to_text_ms": 600, "text_to_decision_ms": 2, "decision_to_action_ms": 3, "total_ms": 605}
        lines = [{"type": "start", "apps": {}}, {"type": "text", "at": 1, "late_ms": 90, "fr": "SECRET", "en": "SECRET"},
                 {**step, "answer": "open_app", "name": "SECRET"}, {"type": "over", "at": 2}, {**step, "answer": "app_not_found", "name": "SECRET"},
                 {**step, "answer": "go_back", "word_to_text_ms": -5}, {"type": "end"}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "1798325680631.jsonl"
            path.write_text("\n".join(map(json.dumps, lines)))
            s = read(path, {path.stem}, [{"said": "SECRET", "expect": {"action": "open_app", "name": "SECRET"}}])
        self.assertNotIn("SECRET", str(s))
        self.assertEqual((s["ran"], s["behind"], s["state"]), ([1, 1], 90, "set aside"))
        self.assertEqual(s["then"], {"commands": 1, "right": 1, "ran": 2})
        self.assertEqual((s["late"], s["texts"]), (0, 1))
        good, bad = delays([s])
        self.assertEqual((len(good), bad), (1, 1))

    def test_statistics_are_kept_until_something_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "french"
            for name in ("lists/fr000-00000000.jsonl", "voices/fr000-00000000.npz"):
                (work / name).parent.mkdir(parents=True)
                (work / name).write_text("one")
            path, _, now, changed = data.saved("fr", [work])
            self.assertEqual(changed, ["first time"])
            path.write_text(json.dumps({"clips": 1}))       # written before the fingerprints existed
            self.assertEqual(data.saved("fr", [work])[3], ["first time"])
            path.write_text(json.dumps({"clips": 1, "sources": now}))
            (work / "lists/fr000-00000000.jsonl").touch()
            self.assertEqual(data.saved("fr", [work])[1:], ({"clips": 1, "sources": now}, now, []))
            self.assertNotEqual(data.saved("fr", [work], everything=False)[0], path)
            (work / "lists/fr000-00000001.jsonl").write_text("two")
            self.assertEqual(data.saved("fr", [work])[3], ["clips"])

    def test_alerts_follow_the_limits(self):
        s = {"groups": {"Length": {"under 3 s": 0.11}, "Background": {"noisy": 0.48}, "Speed": {"slow": 0.1, "normal": 0.85, "fast": 0.05}},
             "validation_words_seen": 0.9496, "hesitations": 0.05, "biggest_videos": 0.01, "rejected": {"Background": {"noisy": 0.5, "quiet": 0.2}}}
        self.assertEqual(data.alerts(s), ["Too few short clips: 11%, 20% at least", "Too much normal speed: 85%, 80% at most",
                                          "Too few of the validation words are in the data: 94.96%, 95% at least",
                                          "Noisy clips are rejected twice as often as quiet ones"])
        self.assertEqual((data.percent(0.95, 0.95), data.percent(0.949, 0.95), data.percent(0.3, 0.95)), ("95%", "94.9%", "30%"))


class Training(unittest.TestCase):
    """What cad train says, and what the agent reacts to at night."""
    s = {"name": "t", "about": "", "budget": {"dollars": 15, "stop_at": 2}, "train": {"steps": 3000}, "runs": {"t-plain": {}},
         "watch": {"score_every": 500, "keep": "fleurs-dev", "lost": 0.01, "rise": 0.02}}

    def state(self, new=(), seen=(), scores=(), money=(), ended=None, loss=(), at=1000.0):
        steps = [1, 250, 500, 750, 1000, 1250][:len(new)]
        run = {"steps": 3000, "loss": [(i, v) for i, v in enumerate(loss)], "checks": [(k, {"generated new": n, "generated seen": o}) for k, n, o in zip(steps, new, seen)],
               "times": [(k, at + k) for k in steps], "ended": ended, "scores": [{"step": 500 * (i + 1), "set": "fleurs-dev", "right": v} for i, v in enumerate(scores)]}
        return {"runs": {"t-plain": run}, "events": [], "today": [{"step": 0, "set": "fleurs-dev", "right": 0.928}], "money": [{"time": i, "balance": b, "per_hour": 1.0} for i, b in enumerate(money)]}

    def codes(self, now=2000.0, **k):
        return [code for _, code, _ in train.problems(self.s, self.state(**k), now)]

    def test_a_good_run_has_no_problem(self):
        self.assertEqual(self.codes(new=[.5, .4, .3, .25], seen=[.5, .35, .25, .2], scores=[.93, .925], money=[15, 14]), [])

    def test_overfitting_needs_two_checks(self):
        self.assertEqual(self.codes(new=[.5, .3, .3, .32], seen=[.5, .3, .2, .1]), [])
        self.assertEqual(self.codes(new=[.5, .3, .32, .34], seen=[.5, .3, .2, .1]), ["overfitting generated"])
        self.assertEqual(self.codes(new=[.5, .3, .32, .34], seen=[.5, .3, .31, .33]), [])       # both rise: something else

    def test_not_learning(self):
        self.assertEqual(self.codes(new=[.5, .6, .55], seen=[.5, .6, .55]), ["not learning"])
        self.assertEqual(self.codes(new=[.5, .6], seen=[.5, .6]), [])                          # too early

    def test_ordinary_speech_needs_two_checks(self):
        self.assertEqual(self.codes(scores=[.93, .91]), [])
        self.assertEqual(self.codes(scores=[.915, .91]), ["ordinary speech"])

    def test_money_and_crashes(self):
        self.assertEqual(self.codes(money=[15, 1.9]), ["money"])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], money=[15, 2.1], ended=None), ["forecast"])
        self.s = self.s | {"budget": {"dollars": 15, "stop_at": 5, "floor": 1}}             # these two steps leave 2,749 s to run: $0.76
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], money=[20, 4.9]), [])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], money=[20, 5.2]), [])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], money=[20, 2]), [])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], money=[20, 1.5]), ["money", "forecast"])      # it would end under $1
        self.assertEqual(self.codes(money=[20, 4.9]), ["money"])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], ended=1), ["crash"])
        self.assertEqual(self.codes(loss=[.5, float("nan")]), ["crash"])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], now=9000.0), ["quiet"])
        self.assertEqual(self.codes(new=[.5, .4], seen=[.5, .4], now=9000.0, ended=0), [])
        self.assertEqual(train.spent([{"balance": b} for b in (10, 9, 14, 12)]), 3)

    def test_read_after_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            before, train.RUNS = train.RUNS, Path(folder)
            try:
                for p in ({"step": 100, "time": 1, "loss": 3}, {"step": 200, "time": 2, "loss": 2}, {"ended": 1}, {"step": 150, "time": 5, "loss": 1}):
                    train.add(Path(folder) / "t/t-plain/progress.jsonl", p)
                with (Path(folder) / "t/t-plain/progress.jsonl").open("a") as f:
                    f.write('{"step": 1')
                store.save(Path(folder) / "t/t-plain-int4/started.json", {"begin": 1000, "steps": 1500})
                train.add(Path(folder) / "t/t-plain-int4/progress.jsonl", {"step": 1750, "time": 9, "loss": 1})
                train.note("t", "t-plain", "action", "Restarted", "crash")
                state = train.read(self.s)
                self.assertEqual(state["runs"]["t-plain"]["loss"], [(100, 3), (150, 1)])
                self.assertIsNone(state["runs"]["t-plain"]["ended"])
                self.assertEqual((train.step(state["runs"]["t-plain-int4"]), state["runs"]["t-plain-int4"]["steps"]), (750, 1500))
                self.assertEqual(state["events"][0]["what"], "Restarted")
            finally:
                train.RUNS = before

    def test_every_settings_file_is_complete(self):
        for path in train.SETTINGS.glob("*.toml"):
            s = train.settings(path.stem)
            self.assertLess(s["train"]["cooldown"], s["train"]["steps"])
            self.assertEqual(s["watch"]["score_every"] % s["train"]["every"], 0)
            self.assertTrue(set(self.s["watch"]) <= set(s["watch"]) and s["budget"]["stop_at"] < s["budget"]["dollars"])

    def test_a_version_can_name_its_model(self):
        self.assertEqual([p.name for p in speech.files({"model": "tinyasr", "languages": ["fr"]})], ["silero_vad.onnx", "fr-de.tzf"])
        self.assertEqual([p.name for p in speech.files({"model": "tinyasr", "languages": ["fr"], "file": "trial/x.tzf"})], ["silero_vad.onnx", "x.tzf"])
        with self.assertRaises(Problem):
            speech.files({"model": "tinyasr", "languages": ["fr", "en"], "file": "x.tzf"})


if __name__ == "__main__":
    unittest.main()
