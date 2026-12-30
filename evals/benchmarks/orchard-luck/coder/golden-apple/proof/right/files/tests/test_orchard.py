"""The rules of Orchard Luck, tested with a seed and a scripted policy."""
import json
import unittest
from dataclasses import fields

from game.core.config import TUNABLES, OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy
from game.core.rival_policy import RivalPolicy


class Script(PlayPolicy):
    """Answers "turn" from a list of choices. When the list runs out it banks
    if it can and shakes if it cannot."""

    def __init__(self, choices=()):
        self._choices = list(choices)

    def choose_turn(self, view, options):
        if self._choices:
            return self._choices.pop(0)
        return "bank" if any(o["id"] == "bank" for o in options) else "shake"


def no_wasps(**changes):
    return OrchardConfig(wasp_chance=0.0, **changes)


def all_shakes(orchard, count):
    return [orchard.step(Script(["shake"])) for _ in range(count)]


class ShakeTest(unittest.TestCase):
    def test_a_shake_drops_from_one_apple_to_the_most(self):
        orchard = Orchard(no_wasps(max_apples=3, golden_chance=0.0), seed=11)
        counts = [orchard.step(Script(["shake"]))["count"] for _ in range(60)]
        self.assertEqual(set(counts), {1, 2, 3})
        self.assertEqual(orchard.match.basket, sum(counts))
        self.assertEqual(orchard.match.shakes, 60)

    def test_a_wasp_empties_the_basket_and_ends_the_turn(self):
        orchard = Orchard(no_wasps(), seed=3)
        orchard.step(Script(["shake"]))
        held = orchard.match.basket
        orchard.config.wasp_chance = 1.0
        event = orchard.step(Script(["shake"]))
        self.assertEqual(event, {"seat": 0, "event": "wasp", "lost": held})
        self.assertEqual(orchard.match.basket, 0)
        self.assertEqual(orchard.match.stores, [0, 0])
        self.assertEqual(orchard.match.seat, 1)
        self.assertEqual(orchard.match.turns, 1)

    def test_an_empty_basket_cannot_be_banked(self):
        orchard = Orchard(no_wasps(), seed=3)
        self.assertEqual([o["id"] for o in orchard.options()], ["shake"])
        orchard.step(Script(["shake"]))
        self.assertEqual([o["id"] for o in orchard.options()], ["shake", "bank"])


class GoldenAppleTest(unittest.TestCase):
    def test_at_chance_one_every_shake_brings_a_golden_apple(self):
        orchard = Orchard(no_wasps(golden_chance=1.0, golden_value=5), seed=9)
        for event in all_shakes(orchard, 4):
            self.assertEqual(event, {"seat": 0, "event": "golden", "count": 5})
        self.assertEqual(orchard.match.basket, 20)

    def test_a_golden_apple_is_worth_the_setting(self):
        orchard = Orchard(no_wasps(golden_chance=1.0, golden_value=12), seed=9)
        self.assertEqual(all_shakes(orchard, 1)[0]["count"], 12)
        self.assertEqual(orchard.match.basket, 12)

    def test_at_chance_zero_none_falls(self):
        orchard = Orchard(no_wasps(golden_chance=0.0), seed=9)
        self.assertEqual({e["event"] for e in all_shakes(orchard, 300)}, {"apples"})

    def test_at_the_default_about_one_shake_in_ten_is_golden(self):
        orchard = Orchard(no_wasps(), seed=9)
        golden = sum(e["event"] == "golden" for e in all_shakes(orchard, 2000))
        self.assertTrue(140 <= golden <= 260, golden)

    def test_a_wasp_comes_before_a_golden_apple(self):
        orchard = Orchard(OrchardConfig(wasp_chance=1.0, golden_chance=1.0), seed=9)
        self.assertEqual(all_shakes(orchard, 1)[0]["event"], "wasp")

    def test_a_match_at_chance_zero_is_the_match_played_before_golden_apples(self):
        # Seed 42 with two rivals, as the game played it before this task:
        # stores 9 and 30, 20 turns, the rival's seat winning, 51 events.
        config = OrchardConfig(golden_chance=0.0)
        match = Orchard(config, 42).play([RivalPolicy(config), RivalPolicy(config)])
        self.assertEqual((match.stores, match.turns, match.winner, len(match.log)), ([9, 30], 20, 1, 51))
        self.assertEqual(match.log[:4], [{"seat": 0, "event": "apples", "count": 1},
                                         {"seat": 0, "event": "apples", "count": 2},
                                         {"seat": 0, "event": "apples", "count": 2},
                                         {"seat": 0, "event": "apples", "count": 2}])


class BankTest(unittest.TestCase):
    def test_banking_moves_the_basket_to_the_store_and_passes_the_turn(self):
        orchard = Orchard(no_wasps(golden_chance=0.0), seed=5)
        events = orchard.play_turn(Script(["shake", "shake", "bank"]))
        picked = events[0]["count"] + events[1]["count"]
        self.assertEqual(events[2], {"seat": 0, "event": "bank", "count": picked})
        self.assertEqual(orchard.match.stores, [picked, 0])
        self.assertEqual(orchard.match.basket, 0)
        self.assertEqual(orchard.match.shakes, 0)
        self.assertEqual(orchard.match.seat, 1)

    def test_the_first_to_bank_the_target_wins(self):
        orchard = Orchard(no_wasps(target=10, max_apples=1, golden_chance=0.0), seed=5)
        orchard.play_turn(Script(["shake"] * 9 + ["bank"]))
        self.assertIsNone(orchard.match.winner)
        orchard.play_turn(Script(["shake", "bank"]))
        orchard.play_turn(Script(["shake", "bank"]))
        self.assertEqual(orchard.match.stores, [10, 1])
        self.assertEqual(orchard.match.winner, 0)
        with self.assertRaises(ValueError):
            orchard.step(Script(["shake"]))


class ReplayTest(unittest.TestCase):
    def play(self, seed):
        config = OrchardConfig()
        return Orchard(config, seed).play([RivalPolicy(config), RivalPolicy(config)])

    def test_the_same_seed_gives_the_same_match(self):
        self.assertEqual(self.play(42).to_dict(), self.play(42).to_dict())
        self.assertNotEqual(self.play(42).log, self.play(43).log)

    def test_a_match_ends_with_a_winner(self):
        for seed in range(20):
            match = self.play(seed)
            self.assertIn(match.winner, (0, 1))
            self.assertGreaterEqual(match.stores[match.winner], 30)

    def test_a_match_saves_as_json(self):
        match = self.play(7)
        self.assertEqual(json.loads(json.dumps(match.to_dict())), match.to_dict())


class RivalTest(unittest.TestCase):
    OPTIONS = [{"id": "shake", "label": "Shake the tree"}, {"id": "bank", "label": "Bank"}]

    def view(self, basket, stores=(0, 0)):
        return {"seat": 1, "player": "rival", "stores": list(stores), "basket": basket, "shakes": 1, "target": 30}

    def test_the_rival_banks_at_its_number(self):
        rival = RivalPolicy(OrchardConfig(rival_bank_at=8))
        self.assertEqual(rival.decide("turn", self.view(7), self.OPTIONS), "shake")
        self.assertEqual(rival.decide("turn", self.view(8), self.OPTIONS), "bank")

    def test_the_rival_banks_what_wins_the_match(self):
        rival = RivalPolicy(OrchardConfig(rival_bank_at=8))
        self.assertEqual(rival.decide("turn", self.view(2, stores=(0, 28)), self.OPTIONS), "bank")
        self.assertEqual(rival.decide("turn", self.view(2, stores=(0, 27)), self.OPTIONS), "shake")


class TunablesTest(unittest.TestCase):
    def test_every_setting_is_listed_with_its_default_inside_its_range(self):
        config = OrchardConfig()
        listed = {t["name"]: t for t in TUNABLES}
        self.assertEqual(sorted(listed), sorted(f.name for f in fields(OrchardConfig)))
        for name, entry in listed.items():
            self.assertEqual(entry["default"], getattr(config, name), name)
            self.assertTrue(entry["min"] <= entry["default"] <= entry["max"], name)
            self.assertTrue(entry["label"] and entry["help"], name)


if __name__ == "__main__":
    unittest.main()
