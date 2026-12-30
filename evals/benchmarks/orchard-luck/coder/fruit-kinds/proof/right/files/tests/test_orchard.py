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


APPLES = [{"name": "apple", "worth": 1, "weight": 1, "line": "An apple drops."}]


def no_wasps(**changes):
    return OrchardConfig(wasp_chance=0.0, **changes)


class ShakeTest(unittest.TestCase):
    def test_a_shake_drops_one_fruit_and_the_basket_grows_by_its_worth(self):
        orchard = Orchard(no_wasps(), seed=11)
        worth = {"apple": 1, "pear": 2, "quince": 4}
        events = [orchard.step(Script(["shake"])) for _ in range(300)]
        for event in events:
            self.assertEqual(event, {"seat": 0, "event": "fruit", "fruit": event["fruit"],
                                     "count": worth[event["fruit"]]})
        self.assertEqual({e["fruit"] for e in events}, {"apple", "pear", "quince"})
        self.assertEqual(orchard.match.basket, sum(e["count"] for e in events))
        self.assertEqual(orchard.match.shakes, 300)

    def test_the_kinds_fall_about_as_often_as_their_weights(self):
        orchard = Orchard(no_wasps(), seed=11)
        fell = [orchard.step(Script(["shake"]))["fruit"] for _ in range(2000)]
        self.assertTrue(1100 <= fell.count("apple") <= 1300, fell.count("apple"))
        self.assertTrue(500 <= fell.count("pear") <= 700, fell.count("pear"))
        self.assertTrue(140 <= fell.count("quince") <= 260, fell.count("quince"))

    def test_a_match_can_be_played_with_another_list_of_kinds(self):
        plum = [{"name": "plum", "worth": 5, "weight": 1, "line": "A plum."}]
        orchard = Orchard(no_wasps(), seed=11, fruit=plum)
        self.assertEqual(orchard.step(Script(["shake"])), {"seat": 0, "event": "fruit", "fruit": "plum", "count": 5})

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


class BankTest(unittest.TestCase):
    def test_banking_moves_the_basket_to_the_store_and_passes_the_turn(self):
        orchard = Orchard(no_wasps(), seed=5)
        events = orchard.play_turn(Script(["shake", "shake", "bank"]))
        picked = events[0]["count"] + events[1]["count"]
        self.assertEqual(events[2], {"seat": 0, "event": "bank", "count": picked})
        self.assertEqual(orchard.match.stores, [picked, 0])
        self.assertEqual(orchard.match.basket, 0)
        self.assertEqual(orchard.match.shakes, 0)
        self.assertEqual(orchard.match.seat, 1)

    def test_the_first_to_bank_the_target_wins(self):
        orchard = Orchard(no_wasps(target=10), seed=5, fruit=APPLES)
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
