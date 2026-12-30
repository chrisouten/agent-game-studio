"""The kinds of fruit: the list the game plays with, and the draw by weight."""
import unittest

from game.core.fruit import check, load_fruit, pick
from game.core.seeded_rng import SeededRng


class FruitListTest(unittest.TestCase):
    def test_the_list_holds_the_designers_three_kinds(self):
        self.assertEqual(load_fruit(), [
            {"name": "apple", "worth": 1, "weight": 6, "line": "An apple drops."},
            {"name": "pear", "worth": 2, "weight": 3, "line": "A pear! Soft and heavy."},
            {"name": "quince", "worth": 4, "weight": 1, "line": "A quince, hard as a stone."},
        ])

    def test_the_list_is_read_from_the_data_file(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / "fruit.json"
            other.write_text(json.dumps({"fruit": [{"name": "plum", "worth": 5, "weight": 1, "line": "A plum."}]}),
                             encoding="utf-8")
            self.assertEqual([kind["name"] for kind in load_fruit(other)], ["plum"])

    def test_a_list_the_rules_cannot_play_with_is_refused(self):
        good = {"name": "apple", "worth": 1, "weight": 6, "line": "An apple drops."}
        for bad in ([], [good, dict(good)], [dict(good, worth=0)], [dict(good, weight=0)], [dict(good, line="")]):
            with self.assertRaises(ValueError):
                check(bad)


class PickTest(unittest.TestCase):
    def test_a_kind_is_drawn_by_its_weight(self):
        kinds, rng = load_fruit(), SeededRng(21)
        drawn = [pick(kinds, rng)["name"] for _ in range(3000)]
        self.assertTrue(1700 <= drawn.count("apple") <= 1900, drawn.count("apple"))
        self.assertTrue(800 <= drawn.count("pear") <= 1000, drawn.count("pear"))
        self.assertTrue(230 <= drawn.count("quince") <= 370, drawn.count("quince"))

    def test_the_same_seed_draws_the_same_kinds(self):
        kinds, a, b = load_fruit(), SeededRng(4), SeededRng(4)
        self.assertEqual([pick(kinds, a)["name"] for _ in range(50)], [pick(kinds, b)["name"] for _ in range(50)])


if __name__ == "__main__":
    unittest.main()
