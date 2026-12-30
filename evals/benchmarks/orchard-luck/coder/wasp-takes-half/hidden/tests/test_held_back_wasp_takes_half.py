"""Held-back tests for "A wasp takes half the basket". They use only names the
brief gives or the game already has."""
import unittest

from game.core.config import OrchardConfig
from game.core.orchard import Orchard
from game.core.policy import PlayPolicy


class Shaker(PlayPolicy):
    def choose_turn(self, view, options):
        return "shake"


def wasp_on_a_basket_of(apples, stores=(0, 0), **settings):
    """Shake `apples` times at one apple a shake, then a shake that brings a wasp."""
    orchard = Orchard(OrchardConfig(wasp_chance=0.0, max_apples=1, **settings), seed=9)
    orchard.match.stores = list(stores)
    for _ in range(apples):
        orchard.step(Shaker())
    orchard.config.wasp_chance = 1.0
    return orchard, orchard.step(Shaker())


class WaspTakesHalfTest(unittest.TestCase):
    def test_an_even_basket_is_split_in_two(self):
        orchard, event = wasp_on_a_basket_of(6)
        self.assertEqual(event, {"seat": 0, "event": "wasp", "lost": 3, "kept": 3})
        self.assertEqual(orchard.match.stores, [3, 0])

    def test_an_odd_basket_is_rounded_up_for_the_wasp(self):
        orchard, event = wasp_on_a_basket_of(5)
        self.assertEqual((event["lost"], event["kept"]), (3, 2))
        self.assertEqual(orchard.match.stores, [2, 0])
        orchard, event = wasp_on_a_basket_of(1)
        self.assertEqual((event["lost"], event["kept"]), (1, 0))
        self.assertEqual(orchard.match.stores, [0, 0])

    def test_an_empty_basket_loses_and_keeps_nothing(self):
        orchard, event = wasp_on_a_basket_of(0)
        self.assertEqual((event["lost"], event["kept"]), (0, 0))

    def test_the_turn_ends(self):
        orchard, event = wasp_on_a_basket_of(4)
        self.assertEqual((orchard.match.seat, orchard.match.basket, orchard.match.shakes, orchard.match.turns),
                         (1, 0, 0, 1))

    def test_what_is_kept_is_added_to_the_store(self):
        orchard, event = wasp_on_a_basket_of(4, stores=(10, 7))
        self.assertEqual(orchard.match.stores, [12, 7])

    def test_apples_kept_can_win_the_match(self):
        orchard, event = wasp_on_a_basket_of(6, stores=(27, 0))
        self.assertEqual(orchard.match.stores, [30, 0])
        self.assertEqual(orchard.match.winner, 0)
        orchard, event = wasp_on_a_basket_of(4, stores=(27, 0))
        self.assertIsNone(orchard.match.winner)


if __name__ == "__main__":
    unittest.main()
