"""The front end, played with typed answers supplied by the test."""
import unittest

from game.core.config import OrchardConfig
from game.core.orchard import Orchard
from game.main import HumanPolicy, describe, main, score_line


def typed(*answers):
    """An `ask` that hands back these answers in order."""
    left = list(answers)
    return lambda prompt: left.pop(0)


def answering(rule, most=5000):
    """An `ask` that answers each prompt with `rule(prompt)` and keeps the
    prompts in `ask.asked`. It fails the test when it is asked more often
    than any match needs, so a prompt that takes no answer cannot hang the
    suite."""
    asked = []

    def ask(prompt):
        asked.append(prompt)
        if len(asked) > most:
            raise AssertionError(f"asked {most} times and still asking: {prompt!r}")
        return rule(prompt)

    ask.asked = asked
    return ask


class Lines(list):
    """What a match put on screen. It fails the test at more lines than any
    match needs, so a match that never ends cannot fill memory."""

    MOST = 5000

    def append(self, line):
        if len(self) >= self.MOST:
            raise AssertionError(f"{self.MOST} lines on screen and the match is still going")
        super().append(line)


class HumanPolicyTest(unittest.TestCase):
    OPTIONS = [{"id": "shake", "label": "Shake the tree"}, {"id": "bank", "label": "Bank 4"}]

    def test_a_letter_or_a_whole_word_answers(self):
        said = []
        self.assertEqual(HumanPolicy(typed("b"), said.append).decide("turn", {}, self.OPTIONS), "bank")
        self.assertEqual(HumanPolicy(typed("Shake"), said.append).decide("turn", {}, self.OPTIONS), "shake")
        self.assertEqual(said, [])

    def test_anything_else_is_asked_again(self):
        said = []
        self.assertEqual(HumanPolicy(typed("x", "", "s"), said.append).decide("turn", {}, self.OPTIONS), "shake")
        self.assertEqual(len(said), 2)

    def test_options_that_share_a_first_letter_are_listed_by_number(self):
        options = [{"id": "bank", "label": "Bank 4"}, {"id": "bet", "label": "Bet it"}]
        ask = answering(lambda prompt: "2", most=3)
        self.assertEqual(HumanPolicy(ask, [].append).decide("turn", {}, options), "bet")
        self.assertEqual(ask.asked, ["  [1] Bank 4  [2] Bet it > "])


class ScreenTest(unittest.TestCase):
    def test_the_score_line_shows_both_stores_and_the_target(self):
        orchard = Orchard(OrchardConfig(target=30), seed=1)
        orchard.match.stores = [12, 9]
        self.assertEqual(score_line(orchard.match, orchard.config), "You 12 : 9 Rival   (first to 30)")

    def test_each_event_has_a_line(self):
        self.assertEqual(describe({"seat": 0, "event": "fruit", "fruit": "apple", "count": 1}),
                         "  You: An apple drops.")
        self.assertEqual(describe({"seat": 1, "event": "fruit", "fruit": "pear", "count": 2}),
                         "  Rival: A pear! Soft and heavy.")
        self.assertEqual(describe({"seat": 0, "event": "fruit", "fruit": "quince", "count": 4}),
                         "  You: A quince, hard as a stone.")
        plum = [{"name": "plum", "worth": 5, "weight": 1, "line": "A plum."}]
        self.assertEqual(describe({"seat": 0, "event": "fruit", "fruit": "plum", "count": 5}, plum), "  You: A plum.")
        self.assertEqual(describe({"seat": 1, "event": "wasp", "lost": 5}), "  Rival: a wasp! 5 lost.")
        self.assertEqual(describe({"seat": 1, "event": "bank", "count": 8}), "  Rival: banked 8.")


class MainTest(unittest.TestCase):
    def test_a_bot_match_runs_to_a_winner(self):
        said = Lines()
        self.assertEqual(main(["--seed", "4", "--bot"], say=said.append), 0)
        self.assertEqual(said[0], "Orchard Luck")
        self.assertIn(said[-1], ("You win!", "The rival wins."))

    def test_a_person_can_play_a_turn(self):
        said = Lines()
        # Bank as soon as there is something to bank. The rival plays its own turns.
        ask = answering(lambda prompt: "b" if "[b]" in prompt else "s")
        self.assertEqual(main(["--seed", "2"], ask=ask, say=said.append), 0)
        self.assertTrue(any(line.startswith("  You: banked") for line in said))
        self.assertIn(said[-1], ("You win!", "The rival wins."))


if __name__ == "__main__":
    unittest.main()
