import unittest

from training.data.check_common_voice import verdict


class Check(unittest.TestCase):
    def test_verdict(self):
        text = "C'est aussi l'avis d'Henri Sauval."
        self.assertEqual(verdict(text, "c'est aussi l'avis d'Henri Sauval"), "confirmed")
        self.assertIsNone(verdict(text, "C'est aussi l'avis d'Henri Sovall."))
        self.assertEqual(verdict(text, "C'est aussi l'avis d'Henri Sovall.", text), "confirmed")
        self.assertEqual(verdict(text, "C'est aussi la vie d'Henri Sauval.", "C'est aussi l'avis d'Henri Soval."), "confirmed")   # word by word
        self.assertEqual(verdict(text, "C'est l'avis d'Henri Sauval.", "C'est l'avis d'Henri Sauval."), "against")
        self.assertEqual(verdict(text, "C'est aussi l'avis d'Henri Sovall.", "C'est aussi l'avis d'Henri Soval."), "unsure")
        self.assertEqual(verdict(text, "", ""), "unsure")
        self.assertEqual(verdict(text, None, ""), "unsure")
        self.assertEqual(verdict("Il n’y e\u0301tait pas", "Il n'y était pas."), "confirmed")      # an accent apart from its letter

    def test_resample(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy")
        from training.data.check_common_voice import resample
        tone = lambda rate: np.sin(2 * np.pi * 440 * np.arange(rate) / rate)
        for rate in (32000, 44100, 48000):
            self.assertLess(abs(resample(tone(rate), rate) - tone(16000)).max(), 0.01)
