## Summary
A shake can now bring down a golden apple: one shake in ten, worth 5.

Both numbers are settings, `golden_chance` and `golden_value`. A wasp is still
decided first. The golden apple is drawn apart from the tree, seeded from the
match's seed, so the tree's draws are unchanged: with `golden_chance` at 0.0 a
match is the same match as before for its seed.

## Changes
- `game/core/config.py`: `golden_chance` (0.1) and `golden_value` (5), each with its `TUNABLES` entry.
- `game/core/orchard.py`: the golden apple in `step`, with a seeded draw of its own.
- `game/main.py`: `describe` has a line for a golden apple.
- `tests/test_orchard.py`: six new tests. Two older tests now set `golden_chance` to 0.0, because they count plain apples.
- `tests/test_main.py`: the golden apple's line.

## Designer checks
Play a few matches. Is one shake in ten often enough to hope for?

A short run, `run.cmd --seed 7 --bot`, first lines:

    Orchard Luck
    You 0 : 0 Rival   (first to 30)
      You: 2 down.
      You: 1 down.
      You: 1 down.
      You: a golden apple! 5 down.
      You: banked 9.

## Issues
None.

## Follow-ups
The rival does not know a golden apple from plain ones. It banks at 8 as before.
