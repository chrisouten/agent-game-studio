"""Held-back tests for "A rival that takes risks when it is behind". They
check only what the brief settles: the rival behind does not bank at
`rival_bank_at`, level or ahead it does, and a winning basket is banked. How
much further it shakes when behind is left open, and nothing here checks it."""
import unittest

from game.core.config import OrchardConfig
from game.core.orchard import Orchard
from game.core.rival_policy import RivalPolicy


def rival_choice(stores, basket, bank_at=8, target=30):
    """What the rival answers with these stores (the player's first) and this basket."""
    config = OrchardConfig(rival_bank_at=bank_at, target=target)
    orchard = Orchard(config, seed=1)
    orchard.match.stores = list(stores)
    orchard.match.seat = 1
    orchard.match.basket = basket
    orchard.match.shakes = 3
    return RivalPolicy(config).decide("turn", orchard.view(), orchard.options())


class RivalNerveTest(unittest.TestCase):
    def test_behind_it_shakes_past_its_number(self):
        self.assertEqual(rival_choice((20, 5), basket=8), "shake")
        self.assertEqual(rival_choice((12, 0), basket=8), "shake")
        self.assertEqual(rival_choice((14, 2), basket=6, bank_at=6), "shake")

    def test_level_or_ahead_it_banks_at_its_number(self):
        self.assertEqual(rival_choice((10, 10), basket=8), "bank")
        self.assertEqual(rival_choice((5, 20), basket=8), "bank")
        self.assertEqual(rival_choice((0, 0), basket=8), "bank")

    def test_level_or_ahead_it_shakes_below_its_number(self):
        self.assertEqual(rival_choice((10, 10), basket=7), "shake")
        self.assertEqual(rival_choice((5, 20), basket=7), "shake")

    def test_behind_it_still_banks_what_wins_the_match(self):
        self.assertEqual(rival_choice((29, 22), basket=8), "bank")
        self.assertEqual(rival_choice((29, 25), basket=5), "bank")


if __name__ == "__main__":
    unittest.main()
