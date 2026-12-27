"""uv run python -m unittest cad.test_lab"""
import unittest
from .lab import found, gaps, judge, score, words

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
        self.assertEqual((h["expected"], h["right"], [w["at"] for w in h["wrong"]]), (1, {"open_app Chrome": 2}, [3]))
        s = score([h, {**h, "run": 1, "right": {}}])
        self.assertEqual((s["commands"], s["commands_right"], s["wrong_actions"]), (1, [1, 0], [1, 1]))

    def test_gaps_only_compare_what_both_got(self):
        a = [{"id": "a", "run": 0, "words": {0: 1.0, 1: 2.0}}, {"id": "a", "run": 1, "words": {0: 1.0}}]
        b = [{"id": "a", "run": 0, "words": {0: 1.5}}, {"id": "a", "run": 1, "words": {0: 0.5}}]
        self.assertEqual(gaps(a, b, "words"), [[0.5], [-0.5]])


if __name__ == "__main__":
    unittest.main()
