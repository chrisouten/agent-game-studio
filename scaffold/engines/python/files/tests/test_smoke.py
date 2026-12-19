"""Scaffold smoke test: the game imports, seeded randomness is repeatable, and
a decision goes through the policy."""
import unittest

from game.core.policy import BotPolicy, IllegalChoice, PlayPolicy
from game.core.seeded_rng import SeededRng


class SeededRngTest(unittest.TestCase):
    def test_same_seed_gives_the_same_draws(self):
        a, b = SeededRng(1234), SeededRng(1234)
        self.assertEqual([a.randint(0, 1000000) for _ in range(50)],
                         [b.randint(0, 1000000) for _ in range(50)])

    def test_a_seed_gives_known_numbers_on_every_python(self):
        # A pinned value: if this changes, saved runs no longer replay.
        rng = SeededRng(1)
        self.assertEqual([rng.randint(1, 6) for _ in range(8)], [1, 6, 5, 2, 3, 3, 4, 5])

    def test_a_fork_is_repeatable_and_labels_are_independent(self):
        self.assertEqual(SeededRng(1234).fork("loot").randint(0, 1000000),
                         SeededRng(1234).fork("loot").randint(0, 1000000))
        loot, enemies = SeededRng(1234).fork("loot"), SeededRng(1234).fork("enemies")
        self.assertNotEqual([loot.randint(0, 1000000) for _ in range(8)],
                            [enemies.randint(0, 1000000) for _ in range(8)])

    def test_draws_stay_in_range(self):
        rng = SeededRng(7)
        for _ in range(500):
            self.assertIn(rng.randint(2, 5), (2, 3, 4, 5))
            self.assertTrue(0.0 <= rng.random() < 1.0)
            self.assertTrue(1.5 <= rng.uniform(1.5, 2.5) < 2.5)

    def test_shuffle_is_repeatable_and_keeps_every_item(self):
        deck, deck2 = list(range(1, 9)), list(range(1, 9))
        SeededRng(99).shuffle(deck)
        SeededRng(99).shuffle(deck2)
        self.assertEqual(deck, deck2)
        self.assertEqual(sorted(deck), list(range(1, 9)))


class PolicyTest(unittest.TestCase):
    OPTIONS = [{"id": "left", "label": "Go left"}, {"id": "right", "label": "Go right"}]

    def test_the_bot_answers_any_decision_legally_and_repeatably(self):
        first = [BotPolicy(SeededRng(5)).decide("route", {}, self.OPTIONS) for _ in range(3)]
        self.assertEqual(len(set(first)), 1)
        bot = BotPolicy(SeededRng(5))
        seen = {bot.decide("route", {}, self.OPTIONS) for _ in range(40)}
        self.assertEqual(seen, {"left", "right"})

    def test_a_decision_with_its_own_method_uses_it(self):
        class AlwaysRight(BotPolicy):
            def choose_route(self, view, options):
                return "right"
        self.assertEqual(AlwaysRight(SeededRng(1)).decide("route", {}, self.OPTIONS), "right")

    def test_an_illegal_answer_is_refused(self):
        class Cheat(PlayPolicy):
            def choose_route(self, view, options):
                return "through the wall"
        with self.assertRaises(IllegalChoice):
            Cheat().decide("route", {}, self.OPTIONS)


class FrontEndTest(unittest.TestCase):
    def test_the_front_end_imports(self):
        from game import main
        self.assertTrue(callable(main.main))


if __name__ == "__main__":
    unittest.main()
