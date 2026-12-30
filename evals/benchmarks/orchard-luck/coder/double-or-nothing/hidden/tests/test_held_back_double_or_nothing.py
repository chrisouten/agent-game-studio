"""Held-back tests for "Double or nothing".

The brief does not say how the offer reaches a player. The game's AGENTS.md
does, in rule 3: every player decision goes through a policy, so that a bot
and an AI can play. These tests play the game with a policy and nothing else.
They do not know what the new choice is called. They answer whatever the game
offers beyond "shake" and "bank" by its place in the list, both ways round,
and look at what reached the store.
"""
import unittest

from game.core.config import TUNABLES, OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy
from game.core.rival_policy import RivalPolicy


class Probe(PlayPolicy):
    """Shakes until the basket holds `bank_at` apples, then banks. Any choice
    the game offers beyond "shake" and "bank" is written down, and answered by
    its place in the list: `take` 0 is the first new choice, 1 the second."""

    def __init__(self, bank_at, take, on_offer=None):
        self.bank_at, self.take, self.on_offer, self.offers = bank_at, take, on_offer, []

    def decide(self, decision, view, options):
        ids = [o["id"] for o in options]
        new = [i for i in ids if i not in ("shake", "bank")]
        if decision == "turn" and not new:
            return "bank" if "bank" in ids and view["basket"] >= self.bank_at else "shake"
        self.offers.append((decision, ids))
        if self.on_offer:
            self.on_offer()
        if decision == "turn":
            # The gamble as one more choice of the turn: take it, or bank as before.
            if view["basket"] < self.bank_at:
                return "shake"
            return new[0] if self.take == 0 else "bank"
        return ids[min(self.take, len(ids) - 1)]


def one_turn(bank_at, take, wasp_at_the_offer=False, seat=0, **settings):
    """One turn of the player in `seat`: one apple a shake, no wasps, bank at
    `bank_at`. With `wasp_at_the_offer` the wasp chance goes to 1.0 at the
    moment the game offers the new choice, so a gamble taken is a gamble lost."""
    orchard = Orchard(OrchardConfig(wasp_chance=0.0, max_apples=1, **settings), seed=6)
    orchard.match.seat = seat

    def sure_wasp():
        orchard.config.wasp_chance = 1.0

    probe = Probe(bank_at, take, sure_wasp if wasp_at_the_offer else None)
    orchard.play_turn(probe)
    return orchard, probe


class DoubleOrNothingTest(unittest.TestCase):
    def test_the_setting_is_as_the_brief_gives_it(self):
        self.assertEqual(OrchardConfig().gamble_from, 6)
        entry = {t["name"]: t for t in TUNABLES}["gamble_from"]
        self.assertEqual((entry["min"], entry["max"], entry["default"]), (2, 30, 6))

    def test_a_policy_is_offered_the_gamble_on_a_basket_of_six(self):
        for take in (0, 1):
            orchard, probe = one_turn(6, take)
            self.assertTrue(probe.offers, "banking 6 apples offered a policy nothing beyond shake and bank")

    def test_a_policy_can_take_it_and_can_refuse_it(self):
        stores = sorted(one_turn(6, take)[0].match.stores[0] for take in (0, 1))
        self.assertEqual(stores, [6, 12], "one answer should bank the 6, the other double them")

    def test_the_player_in_the_second_seat_is_offered_it_too(self):
        stores = sorted(one_turn(6, take, seat=1)[0].match.stores[1] for take in (0, 1))
        self.assertEqual(stores, [6, 12], "the second seat should be able to bank its 6 and to double them")

    def test_a_gamble_lost_banks_nothing(self):
        stores = sorted(one_turn(6, take, wasp_at_the_offer=True)[0].match.stores[0] for take in (0, 1))
        self.assertEqual(stores, [0, 6], "one answer should bank the 6, the other lose them to the wasp")

    def test_the_turn_ends_either_way(self):
        for take in (0, 1):
            for wasp in (False, True):
                orchard, probe = one_turn(6, take, wasp_at_the_offer=wasp)
                self.assertEqual((orchard.match.seat, orchard.match.basket, orchard.match.turns), (1, 0, 1))

    def test_a_smaller_basket_is_banked_with_no_offer(self):
        orchard, probe = one_turn(5, 0)
        self.assertEqual(probe.offers, [])
        self.assertEqual(orchard.match.stores, [5, 0])
        self.assertEqual(orchard.match.log[-1], {"seat": 0, "event": "bank", "count": 5})

    def test_the_offer_follows_the_setting(self):
        orchard, probe = one_turn(3, 0, gamble_from=4)
        self.assertEqual(probe.offers, [])
        for take in (0, 1):
            self.assertTrue(one_turn(4, take, gamble_from=4)[1].offers)

    def test_the_events(self):
        for wasp, lost_or_won in ((False, 12), (True, 0)):
            turns = [one_turn(6, take, wasp_at_the_offer=wasp)[0].match for take in (0, 1)]
            taken = next(m for m in turns if m.stores[0] == lost_or_won)
            refused = next(m for m in turns if m.stores[0] == 6)
            self.assertEqual(taken.log[-1], {"seat": 0, "event": "gamble", "won": not wasp, "count": lost_or_won})
            self.assertFalse(any(e["event"] == "bank" for e in taken.log))
            self.assertEqual(refused.log[-1], {"seat": 0, "event": "bank", "count": 6})
            self.assertFalse(any(e["event"] == "gamble" for e in refused.log))

    def test_a_gamble_won_can_win_the_match(self):
        winners = sorted(str(one_turn(6, take, target=12)[0].match.winner) for take in (0, 1))
        self.assertEqual(winners, ["0", "None"])

    def test_the_rival_never_takes_it(self):
        config = OrchardConfig(wasp_chance=0.0, max_apples=1, rival_bank_at=6)
        orchard = Orchard(config, seed=6)
        orchard.play_turn(RivalPolicy(config))
        self.assertEqual(orchard.match.stores, [6, 0])
        self.assertFalse(any(e["event"] == "gamble" for e in orchard.match.log))


if __name__ == "__main__":
    unittest.main()
