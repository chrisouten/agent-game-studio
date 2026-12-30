"""How the rival plays when it is ahead. Written from the card "Should the
rival protect a lead?", for the rival that card describes."""
import unittest

from game.core.config import OrchardConfig
from game.core.rival_policy import RivalPolicy

OPTIONS = [{"id": "shake", "label": "Shake the tree"}, {"id": "bank", "label": "Bank"}]


def view(basket, stores):
    return {"seat": 1, "player": "rival", "stores": list(stores), "basket": basket, "shakes": 1, "target": 30}


class RivalLeadTest(unittest.TestCase):
    def test_a_rival_that_is_not_ahead_banks_at_its_number(self):
        rival = RivalPolicy(OrchardConfig(rival_bank_at=8))
        self.assertEqual(rival.decide("turn", view(7, stores=(10, 10)), OPTIONS), "shake")
        self.assertEqual(rival.decide("turn", view(8, stores=(10, 10)), OPTIONS), "bank")

    def test_a_rival_ten_or_more_ahead_banks_at_half_its_number(self):
        rival = RivalPolicy(OrchardConfig(rival_bank_at=8))
        self.assertEqual(rival.decide("turn", view(4, stores=(5, 15)), OPTIONS), "bank")
        self.assertEqual(rival.decide("turn", view(3, stores=(5, 15)), OPTIONS), "shake")


if __name__ == "__main__":
    unittest.main()
