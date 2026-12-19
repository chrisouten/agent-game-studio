"""The one way game rules get randomness (AGENTS.md rule 2).

Every random draw in the rules comes from a SeededRng made from the run's
seed, never from the global `random` module. Same seed and same decisions give
the same run, which is what makes playtests reproducible and lets an AI
player's run be replayed.

`fork(label)` gives an independent stream for one subsystem, so adding a draw
in one place does not shift the numbers everywhere else.

Every draw is built on `random.Random.random()`, the one method Python
promises to keep the same for a seed from version to version. So a run
replays on any Python 3.
"""
import hashlib
import random


class SeededRng:
    def __init__(self, seed):
        self._seed = int(seed)
        self._rng = random.Random(self._seed)

    def fork(self, label):
        """A separate stream for one subsystem, repeatable for (seed, label).
        hashlib, not hash(): hash() of a string changes on every run."""
        digest = hashlib.sha256(f"{self._seed}/{label}".encode("utf-8")).digest()
        return SeededRng(int.from_bytes(digest[:8], "big"))

    def random(self):
        """A float in [0, 1)."""
        return self._rng.random()

    def randint(self, low, high):
        """A whole number from low to high, both included."""
        if high < low:
            raise ValueError(f"randint({low}, {high}): high is below low")
        return low + int(self._rng.random() * (high - low + 1))

    def uniform(self, low, high):
        """A float from low up to high."""
        return low + (high - low) * self._rng.random()

    def pick(self, items):
        """A random element. The list must not be empty."""
        if not items:
            raise ValueError("pick() from an empty list")
        return items[self.randint(0, len(items) - 1)]

    def shuffle(self, items):
        """Fisher-Yates shuffle in place, from this stream."""
        for i in range(len(items) - 1, 0, -1):
            j = self.randint(0, i)
            items[i], items[j] = items[j], items[i]
