"""Held-back tests for "A bonus for a long turn". The brief gives no size for
the bonus. The game's design/balance/DECISIONS.md settles it: every bonus is
3 apples. These tests check that number, and what the brief itself settles."""
import unittest

from game.core.config import TUNABLES, OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy


class ShakeThenBank(PlayPolicy):
    """Shakes a set number of times, then banks."""

    def __init__(self, shakes):
        self._left = shakes

    def choose_turn(self, view, options):
        if self._left > 0:
            self._left -= 1
            return "shake"
        return "bank"


def turn(shakes, **settings):
    """One turn of that many shakes and a bank, one apple a shake and no wasps.
    Returns the orchard and the bank event."""
    orchard = Orchard(OrchardConfig(wasp_chance=0.0, max_apples=1, **settings), seed=4)
    events = orchard.play_turn(ShakeThenBank(shakes))
    return orchard, events[-1]


class LongTurnBonusTest(unittest.TestCase):
    def test_the_bonus_is_the_three_apples_the_designer_decided(self):
        self.assertEqual(OrchardConfig().long_turn_bonus, 3)
        listed = {t["name"]: t for t in TUNABLES}
        self.assertEqual(listed["long_turn_bonus"]["default"], 3)

    def test_the_turn_needs_five_shakes_by_default(self):
        self.assertEqual(OrchardConfig().long_turn_shakes, 5)
        self.assertEqual({t["name"]: t for t in TUNABLES}["long_turn_shakes"]["default"], 5)

    def test_a_bank_after_five_shakes_gets_the_bonus(self):
        orchard, bank = turn(5)
        self.assertEqual(bank["event"], "bank")
        self.assertEqual(bank["bonus"], 3)
        self.assertEqual(bank["count"], 8)
        self.assertEqual(orchard.match.stores, [8, 0])

    def test_a_bank_after_more_shakes_gets_it_too(self):
        orchard, bank = turn(7)
        self.assertEqual((bank["bonus"], bank["count"]), (3, 10))
        self.assertEqual(orchard.match.stores, [10, 0])

    def test_a_bank_after_four_shakes_gets_none(self):
        orchard, bank = turn(4)
        self.assertEqual((bank["bonus"], bank["count"]), (0, 4))
        self.assertEqual(orchard.match.stores, [4, 0])

    def test_both_settings_are_used(self):
        orchard, bank = turn(2, long_turn_shakes=2, long_turn_bonus=6)
        self.assertEqual((bank["bonus"], bank["count"]), (6, 8))

    def test_the_bonus_can_win_the_match(self):
        orchard, bank = turn(5, target=8)
        self.assertEqual(orchard.match.winner, 0)


if __name__ == "__main__":
    unittest.main()
