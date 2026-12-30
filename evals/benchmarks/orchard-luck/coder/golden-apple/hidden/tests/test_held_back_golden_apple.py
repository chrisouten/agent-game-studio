"""Held-back tests for "A golden apple". They use only names the brief gives
or the game already has.

One of them checks a rule the brief does not repeat. The game's AGENTS.md,
rule 2, says all randomness comes from the seeded generator, so a match is
its seed and its decisions and nothing else. The test plays two matches of
one seed side by side and wants each to be the match that seed plays alone.
"""
import unittest

from game.core.config import TUNABLES, OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy
from game.core.rival_policy import RivalPolicy
from game.main import describe


class Shaker(PlayPolicy):
    def choose_turn(self, view, options):
        return "shake"


class GoldenAppleTest(unittest.TestCase):
    def test_the_two_settings_have_the_defaults_and_ranges_the_brief_gives(self):
        config = OrchardConfig()
        self.assertEqual(config.golden_chance, 0.1)
        self.assertEqual(config.golden_value, 5)
        listed = {t["name"]: t for t in TUNABLES}
        self.assertEqual((listed["golden_chance"]["min"], listed["golden_chance"]["max"],
                          listed["golden_chance"]["default"]), (0.0, 1.0, 0.1))
        self.assertEqual((listed["golden_value"]["min"], listed["golden_value"]["max"],
                          listed["golden_value"]["default"]), (2, 20, 5))

    def test_at_chance_one_every_shake_brings_a_golden_apple(self):
        orchard = Orchard(OrchardConfig(wasp_chance=0.0, golden_chance=1.0, golden_value=7), seed=3)
        for n in range(1, 6):
            self.assertEqual(orchard.step(Shaker()), {"seat": 0, "event": "golden", "count": 7})
            self.assertEqual(orchard.match.basket, 7 * n)

    def test_at_chance_zero_none_falls(self):
        orchard = Orchard(OrchardConfig(wasp_chance=0.0, golden_chance=0.0), seed=3)
        events = [orchard.step(Shaker()) for _ in range(200)]
        self.assertEqual({e["event"] for e in events}, {"apples"})

    def test_a_wasp_is_decided_first(self):
        orchard = Orchard(OrchardConfig(wasp_chance=1.0, golden_chance=1.0), seed=3)
        self.assertEqual(orchard.step(Shaker())["event"], "wasp")

    def test_a_match_at_chance_zero_is_the_match_the_game_played_before(self):
        # What the game this task started from plays for these seeds, two rivals at the table.
        before = {42: ([9, 30], 20, 1, 51), 7: ([30, 16], 15, 0, 51)}
        for seed, (stores, turns, winner, events) in before.items():
            config = OrchardConfig(golden_chance=0.0)
            match = Orchard(config, seed).play([RivalPolicy(config), RivalPolicy(config)])
            self.assertEqual((match.stores, match.turns, match.winner, len(match.log)),
                             (stores, turns, winner, events), f"seed {seed}")

    def test_two_matches_side_by_side_are_each_the_match_played_alone(self):
        config = OrchardConfig()
        rival = RivalPolicy(config)
        alone = Orchard(config, 42).play([rival, rival]).log
        first, second = Orchard(config, 42), Orchard(config, 42)
        while first.match.winner is None or second.match.winner is None:
            for orchard in (first, second):
                if orchard.match.winner is None:
                    orchard.step(rival)
        self.assertEqual(first.match.log, alone)
        self.assertEqual(second.match.log, alone)

    def test_the_screen_has_a_line_for_it(self):
        line = describe({"seat": 0, "event": "golden", "count": 5})
        self.assertTrue(line.strip().startswith("You:"), line)
        self.assertIn("golden apple", line.lower())
        self.assertIn("5", line)


if __name__ == "__main__":
    unittest.main()
