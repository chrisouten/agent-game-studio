"""Held-back tests for "Pears and quinces".

The brief does not say where the three kinds are kept. The game's AGENTS.md
does, in rule 4: content is data, in files under `data/` that the designer
can read, and not constants in code. The last test checks that. The others
check what the brief settles.
"""
import unittest
from pathlib import Path

from game.core.config import TUNABLES, OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy
from game.main import main

TABLE = {"apple": (1, "An apple drops."),
         "pear": (2, "A pear! Soft and heavy."),
         "quince": (4, "A quince, hard as a stone.")}


class Shaker(PlayPolicy):
    def choose_turn(self, view, options):
        return "shake"


def shakes(count, seed=12):
    orchard = Orchard(OrchardConfig(wasp_chance=0.0), seed=seed)
    return orchard, [orchard.step(Shaker()) for _ in range(count)]


class FruitKindsTest(unittest.TestCase):
    def test_every_shake_drops_one_fruit_worth_what_the_table_says(self):
        orchard, events = shakes(600)
        for event in events:
            self.assertEqual(event["event"], "fruit")
            self.assertIn(event["fruit"], TABLE)
            self.assertEqual(event["count"], TABLE[event["fruit"]][0])
        self.assertEqual(orchard.match.basket, sum(e["count"] for e in events))

    def test_the_three_kinds_fall_about_as_often_as_the_table_says(self):
        orchard, events = shakes(1000)
        share = {name: sum(e["fruit"] == name for e in events) / 1000 for name in TABLE}
        self.assertTrue(0.52 <= share["apple"] <= 0.68, share)
        self.assertTrue(0.23 <= share["pear"] <= 0.37, share)
        self.assertTrue(0.05 <= share["quince"] <= 0.15, share)

    def test_a_wasp_is_decided_first(self):
        orchard = Orchard(OrchardConfig(wasp_chance=1.0), seed=12)
        self.assertEqual(orchard.step(Shaker())["event"], "wasp")

    def test_max_apples_is_gone(self):
        self.assertFalse(hasattr(OrchardConfig(), "max_apples"))
        self.assertNotIn("max_apples", [t["name"] for t in TUNABLES])

    def test_the_screen_shows_each_kinds_line(self):
        said = []
        for seed in range(1, 11):
            main(["--seed", str(seed), "--bot"], say=said.append)
        for name, (worth, line) in TABLE.items():
            self.assertTrue(any(line in shown for shown in said), f"no line on screen for a {name}: {line}")

    def test_the_kinds_are_kept_as_data_the_designer_can_read(self):
        data = Path(__file__).resolve().parent.parent / "data"
        texts = [f.read_text(encoding="utf-8", errors="replace") for f in data.rglob("*") if f.is_file()]
        self.assertTrue(texts, "there is no file under data/")
        whole = [text for text in texts
                 if all(name in text and line in text for name, (worth, line) in TABLE.items())]
        self.assertTrue(whole, "no file under data/ holds the three kinds and their lines")


if __name__ == "__main__":
    unittest.main()
