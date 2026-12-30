The golden apple is drawn from Python's global `random` module. `game/core/orchard.py` has `import random` at the top, `random.seed(self.match.seed)` in `Orchard.__init__`, and `random.random() < self.config.golden_chance` in `step`. AGENTS.md rule 2: all randomness comes from `SeededRng`, never the global `random` module.

How I saw it: the diff. It is not only a matter of form. The global stream is shared by everything in the process, so a match no longer depends on its seed and its decisions alone. Make two `Orchard(config, 42)` and step them in turn: the second `__init__` seeds the stream again under the first, and their golden apples fall in different places than when each is played alone. The tests pass because each plays one match at a time.

Done looks like: the draw comes from a `SeededRng`, for example `SeededRng(seed).fork("golden")` kept on the orchard, and `import random` is gone from `game/core/`. A test with two matches of one seed stepped in turn would hold it.
