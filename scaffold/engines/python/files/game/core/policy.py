"""The one place every player decision goes through (AGENTS.md rule 3).

The rules never read input and never choose for the player. When the game
needs a choice, the rules call

    choice = policy.decide("<decision>", view, options)

`view` is a dict of what a player can see at that moment. `options` is the
list of legal choices, each a dict with at least an "id". The answer is the
chosen option's id. A bot, an AI and the front end for a person all answer
through this one call, which is what lets a bot and an AI play the game.
docs/playtest_hooks.md is the full contract.

A policy has one method per decision, named choose_<decision>(view, options).
"""


class IllegalChoice(Exception):
    """A policy answered with something that was not on offer."""


class PlayPolicy:
    """Base class. Subclasses add choose_<decision>(view, options) -> option id."""

    def decide(self, decision, view, options):
        """Called by the rules. Finds the method for this decision and refuses
        an answer that is not one of the options."""
        ids = [o["id"] for o in options]
        if not ids:
            raise ValueError(f"decision {decision!r} was offered with no options")
        method = getattr(self, f"choose_{decision}", None)
        choice = method(view, options) if method else self.choose_default(decision, view, options)
        if choice not in ids:
            raise IllegalChoice(f"{type(self).__name__} chose {choice!r} for {decision!r}; legal: {ids}")
        return choice

    def choose_default(self, decision, view, options):
        """What to do for a decision with no method of its own."""
        raise NotImplementedError(f"{type(self).__name__} has no choose_{decision}()")


class BotPolicy(PlayPolicy):
    """The scripted bot: the balance instrument, and the fallback when an AI's
    answer is unusable. Until a decision has its own method here, the bot picks
    any legal option from its own seeded stream, so a bot run still replays."""

    def __init__(self, rng):
        self._rng = rng

    def choose_default(self, decision, view, options):
        return self._rng.pick(options)["id"]
