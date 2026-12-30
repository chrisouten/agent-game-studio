"""The front end: Orchard Luck as text in a terminal.

It asks a person the same questions the rules ask a policy, and it holds no
rules of its own (AGENTS.md rules 3 and 5).

    run.cmd                 play seed 1 against the rival
    run.cmd --seed 7        play another seed
    run.cmd --bot           watch the rival's script play both seats
"""
import argparse
from collections.abc import Callable

from game.core.config import OrchardConfig
from game.core.orchard import SEATS, Match, Orchard
from game.core.policy import PlayPolicy
from game.core.rival_policy import RivalPolicy


class HumanPolicy(PlayPolicy):
    """Answers every decision by asking the person at the keyboard. The
    options are listed with their first letter, and a letter or a whole id is
    taken as the answer. Options that share a first letter are listed by
    number."""

    def __init__(self, ask: Callable[[str], str] = input, say: Callable[[str], None] = print) -> None:
        self._ask, self._say = ask, say

    def choose_default(self, decision: str, view: dict, options: list) -> str:
        ids = [o["id"] for o in options]
        keys = [i[0] for i in ids]
        if len(set(keys)) < len(keys):
            keys = [str(n) for n in range(1, len(ids) + 1)]
        picked = dict(zip(keys, ids))
        prompt = "  " + "  ".join(f"[{key}] {o['label']}" for key, o in zip(keys, options)) + " > "
        while True:
            answer = self._ask(prompt).strip().lower()
            if answer in picked:
                return picked[answer]
            if answer in ids:
                return answer
            self._say("  Type one of: " + ", ".join(sorted(keys)))


def score_line(match: Match, config: OrchardConfig) -> str:
    return f"You {match.stores[0]} : {match.stores[1]} Rival   (first to {config.target})"


def describe(event: dict) -> str:
    who = SEATS[event["seat"]].capitalize()
    if event["event"] == "apples":
        return f"  {who}: {event['count']} down."
    if event["event"] == "wasp":
        return f"  {who}: a wasp! {event['lost']} lost."
    if event["event"] == "gamble":
        if event["won"]:
            return f"  {who}: double or nothing, and doubled! Banked {event['count']}."
        return f"  {who}: double or nothing, and a wasp! All lost."
    return f"  {who}: banked {event['count']}."


def main(argv: list | None = None, ask: Callable[[str], str] = input, say: Callable[[str], None] = print) -> int:
    ap = argparse.ArgumentParser(prog="run.cmd", description="Orchard Luck")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--bot", action="store_true", help="the rival's script plays your seat too")
    args = ap.parse_args(argv)

    config = OrchardConfig()
    orchard = Orchard(config, args.seed)
    you = RivalPolicy(config) if args.bot else HumanPolicy(ask, say)
    policies = [you, RivalPolicy(config)]
    match = orchard.match

    def ask_gamble(basket: int) -> bool:
        """Double or nothing, asked of the person at the keyboard."""
        answer = ask(f"  [g] Gamble: double or nothing on {basket}  [k] Keep the {basket} > ")
        return answer.strip().lower().startswith("g")

    say("Orchard Luck")
    while match.winner is None:
        say(score_line(match, config))
        turn, seat = match.turns, match.seat
        while match.winner is None and match.turns == turn:
            if seat == 0 and not args.bot:
                say(f"  Your basket: {match.basket}")
            offer = ask_gamble if seat == 0 and not args.bot else None
            say(describe(orchard.step(policies[seat], offer)))
    say(f"You {match.stores[0]} : {match.stores[1]} Rival")
    say("You win!" if match.winner == 0 else "The rival wins.")
    return 0
