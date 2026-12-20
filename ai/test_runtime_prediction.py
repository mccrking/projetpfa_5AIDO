import os
import unittest

from ai.inference import make_analyzer


@unittest.skipUnless(
    os.environ.get("PFA_RUN_REAL_MODEL") == "1",
    "Set PFA_RUN_REAL_MODEL=1 with the trained model artifacts installed.",
)
class RuntimePredictionTests(unittest.TestCase):
    def test_french_model_distinguishes_emotions_and_can_abstain(self):
        analyzer = make_analyzer(device="cpu")
        joy = analyzer.analyze(
            "Je suis tellement heureuse ! Quelle joie de retrouver ma famille. "
            "J'ai ri de bonheur toute la journée.",
            "fr",
        )
        sadness = analyzer.analyze(
            "Je suis profondément triste. Cette perte me fait pleurer et "
            "je ressens un immense chagrin depuis ce matin.",
            "fr",
        )
        no_text = analyzer.analyze("123 ...", "fr")

        self.assertEqual(joy["model"], "transformer_v2")
        self.assertEqual(sadness["model"], joy["model"])
        self.assertIn("joy", joy["emotions"])
        self.assertIn("sadness", sadness["emotions"])
        self.assertGreater(joy["scores"]["joy"], sadness["scores"]["joy"])
        self.assertGreater(sadness["scores"]["sadness"], joy["scores"]["sadness"])
        self.assertEqual(no_text["status"], "abstained")
        self.assertEqual(no_text["emotions"], [])
