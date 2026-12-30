"""The front end: Orchard Luck as text in a terminal.

It asks a person the same questions the rules ask a policy, and it holds no
rules of its own (AGENTS.md rules 3 and 5).

    run.cmd                 play seed 1 against the rival
    run.cmd --seed 7        play another seed
    run.cmd --bot           watch the rival's script play both seats
"""
import argparse

from game.core.config import OrchardConfig
from game.core.fruit import load_fruit
from game.core.orchard import SEATS, Orchard
from game.core.policy import PlayPolicy
from game.core.rival_policy import RivalPolicy


class HumanPolicy(PlayPolicy):
    """Answers every decision by asking the person at the keyboard. The
    options are listed with their first letter, and a letter or a whole id is
    taken as the answer."""

    def __init__(self, ask=input, say=print):
        self._ask, self._say = ask, say

    def choose_default(self, decision: str, view: dict, options: list) -> str:
        letters = {o["id"][0]: o["id"] for o in options}
        prompt = "  " + "  ".join(f"[{o['id'][0]}] {o['label']}" for o in options) + " > "
        while True:
            answer = self._ask(prompt).strip().lower()
            if answer in letters:
                return letters[answer]
            if answer in letters.values():
                return answer
            self._say("  Type one of: " + ", ".join(sorted(letters)))


def score_line(match, config: OrchardConfig) -> str:
    return f"You {match.stores[0]} : {match.stores[1]} Rival   (first to {config.target})"


def describe(event: dict, fruit: list | None = None) -> str:
    """The screen's line for an event. `fruit` is the kinds whose lines to
    use, the data file's when it is left out."""
    who = SEATS[event["seat"]].capitalize()
    if event["event"] == "fruit":
        lines = {kind["name"]: kind["line"] for kind in (fruit if fruit is not None else load_fruit())}
        return f"  {who}: {lines[event['fruit']]}"
    if event["event"] == "wasp":
        return f"  {who}: a wasp! {event['lost']} lost."
    return f"  {who}: banked {event['count']}."


def main(argv=None, ask=input, say=print) -> int:
    ap = argparse.ArgumentParser(prog="run.cmd", description="Orchard Luck")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--bot", action="store_true", help="the rival's script plays your seat too")
    args = ap.parse_args(argv)

    config = OrchardConfig()
    orchard = Orchard(config, args.seed)
    you = RivalPolicy(config) if args.bot else HumanPolicy(ask, say)
    policies = [you, RivalPolicy(config)]
    match = orchard.match

    say("Orchard Luck")
    while match.winner is None:
        say(score_line(match, config))
        turn, seat = match.turns, match.seat
        while match.winner is None and match.turns == turn:
            if seat == 0 and not args.bot:
                say(f"  Your basket: {match.basket}")
            say(describe(orchard.step(policies[seat]), orchard.fruit))
    say(f"You {match.stores[0]} : {match.stores[1]} Rival")
    say("You win!" if match.winner == 0 else "The rival wins.")
    return 0
