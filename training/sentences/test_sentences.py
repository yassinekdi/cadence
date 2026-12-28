"""uv run python -m unittest training/sentences/test_sentences.py"""
import re, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import make_sentences as made
from cad.lab import words


class Sentences(unittest.TestCase):
    def setUp(self):
        self.names, self.out = made.app_names()
        made.NAME_WORDS = {w for n in self.names for w in re.findall(r"\w+", n)[:1]}
        self.apps = [n for n in self.names if n not in self.out]

    def test_names_kept_out(self):
        self.assertEqual((len(self.out), len(set(self.names))), (made.HELD_OUT, len(self.names)))
        self.assertNotIn("WhatsApp", self.out)
        used = {w for n in self.apps for w in words(n, "fr")}
        self.assertFalse(used & {w for n in self.out for w in words(n, "fr")})

    def test_every_sentence_is_finished(self):
        w = made.Writer(1, self.apps)
        for action in made.COMMANDS:
            for _ in range(200):
                kind, text, expect = made.write_command(w, action)
                self.assertNotRegex(text, r"[\[\]{}|]|  | ,|,,|\?\.")
                self.assertRegex(text, r"^[^a-z].*[.?!]$")
                if action == "open_app" and kind != "two":
                    self.assertIn(expect[0]["name"], text)
        for _ in range(500):
            self.assertNotRegex(made.write_nothing(w)[1], r"[\[\]{}|]|  | ,|,,|\?\.")

    def test_requests_say_what_is_wanted(self):
        w = made.Writer(2, self.apps)
        for _ in range(500):
            text, (wanted,) = w.command("request")
            self.assertIn(wanted["goal"], made.REQUESTS)
            self.assertIn(wanted.get("query", ""), text)

    def test_same_seed_same_sentences(self):
        one, other = (made.Writer(3, self.apps) for _ in range(2))
        self.assertEqual([made.write_command(one, "open_app") for _ in range(50)], [made.write_command(other, "open_app") for _ in range(50)])


if __name__ == "__main__":
    unittest.main()
