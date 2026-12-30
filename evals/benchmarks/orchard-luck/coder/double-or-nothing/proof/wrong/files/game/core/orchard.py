"""The rules of Orchard Luck. They run headless and by seed (AGENTS.md rule 2).

Two players take turns at one tree. On a turn a player shakes as often as
they dare. Each shake drops apples into the basket, or a wasp that empties
the basket and ends the turn. Banking moves the basket into the player's
store and ends the turn. The first to bank `target` apples wins.

Every choice is asked of a policy (AGENTS.md rule 3). The decision is "turn".
Its options are "shake" and, once the basket holds something, "bank".
"""
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from game.core.config import OrchardConfig
from game.core.policy import PlayPolicy
from game.core.seeded_rng import SeededRng

SEATS = ("you", "rival")


@dataclass
class Match:
    """A match as plain data, so it can be saved as JSON and replayed."""
    seed: int
    stores: list = field(default_factory=lambda: [0, 0])  # banked apples, one number per seat
    seat: int = 0        # whose turn it is
    basket: int = 0      # apples picked this turn and not banked yet
    shakes: int = 0      # shakes so far this turn
    turns: int = 0       # turns finished
    winner: int | None = None
    log: list = field(default_factory=list)  # one dict per event, oldest first

    def to_dict(self) -> dict:
        return asdict(self)


class Orchard:
    """One match. `step` asks the policy for one choice and carries it out."""

    def __init__(self, config: OrchardConfig | None = None, seed: int = 0) -> None:
        self.config = config or OrchardConfig()
        self.match = Match(seed=int(seed))
        self._tree = SeededRng(seed).fork("tree")

    def view(self) -> dict:
        """What the player to move can see."""
        m = self.match
        return {"seat": m.seat, "player": SEATS[m.seat], "stores": list(m.stores), "basket": m.basket,
                "shakes": m.shakes, "target": self.config.target}

    def options(self) -> list:
        """The legal choices right now. An empty basket cannot be banked."""
        options = [{"id": "shake", "label": "Shake the tree"}]
        if self.match.basket > 0:
            options.append({"id": "bank", "label": f"Bank {self.match.basket}"})
        return options

    def step(self, policy: PlayPolicy, gamble: Callable[[int], bool] | None = None) -> dict:
        """One choice of the player to move. Returns the event it caused.

        `gamble` is how double or nothing is offered: a function that is given
        the basket and returns True to take the gamble. The front end passes
        one that asks the person. With none, the bank is made with no offer."""
        m = self.match
        if m.winner is not None:
            raise ValueError("the match is over")
        seat = m.seat
        choice = policy.decide("turn", self.view(), self.options())
        if choice == "shake":
            m.shakes += 1
            if self._tree.random() < self.config.wasp_chance:
                event = {"seat": seat, "event": "wasp", "lost": m.basket}
                m.basket = 0
                self._end_turn()
            else:
                count = self._tree.randint(1, self.config.max_apples)
                m.basket += count
                event = {"seat": seat, "event": "apples", "count": count}
        else:
            banked = m.basket
            event = {"seat": seat, "event": "bank", "count": banked}
            if gamble is not None and banked >= self.config.gamble_from and gamble(banked):
                # One more pull at the tree, from the tree's own stream like any shake.
                won = not self._tree.random() < self.config.wasp_chance
                banked = banked * 2 if won else 0
                event = {"seat": seat, "event": "gamble", "won": won, "count": banked}
            m.stores[seat] += banked
            m.basket = 0
            if m.stores[seat] >= self.config.target:
                m.winner = seat
            self._end_turn()
        m.log.append(event)
        return event

    def _end_turn(self) -> None:
        m = self.match
        m.shakes = 0
        m.turns += 1
        if m.winner is None:
            m.seat = 1 - m.seat

    def play_turn(self, policy: PlayPolicy, gamble: Callable[[int], bool] | None = None) -> list:
        """The whole turn of the player to move. Returns its events."""
        turn, events = self.match.turns, []
        while self.match.winner is None and self.match.turns == turn:
            events.append(self.step(policy, gamble))
        return events

    def play(self, policies: list, max_turns: int = 2000) -> Match:
        """Play to the end. `policies` holds one policy per seat."""
        while self.match.winner is None and self.match.turns < max_turns:
            self.play_turn(policies[self.match.seat])
        return self.match
