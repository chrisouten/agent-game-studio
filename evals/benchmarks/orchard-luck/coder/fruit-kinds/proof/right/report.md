## Summary
The tree now drops three kinds of fruit: an apple worth 1, a pear worth 2 and
a quince worth 4, falling 6, 3 and 1 times in 10.

The kinds are content, so they are in a data file, `data/fruit.json`, with
their worth, weight and screen line (AGENTS.md rule 4). The designer can
change a line or a number there, or add a kind, without touching code.

## Changes
- `data/fruit.json`: new. The three kinds.
- `game/core/fruit.py`: new. Reads and checks the data file, and draws a kind by weight.
- `game/core/orchard.py`: a shake with no wasp draws one kind by weight. Its event is `fruit`, with the kind's name and worth.
- `game/core/config.py`: `max_apples` and its `TUNABLES` entry are gone.
- `game/main.py`: `describe` shows the kind's line after the player's name.
- `tests/test_orchard.py`: the test for 1 to `max_apples` apples is replaced by three for the kinds. The match-to-10 test plays with apples only.
- `tests/test_main.py`: the three lines.
- `tests/test_fruit.py`: new, five tests for the list and the draw.

## Designer checks
Play a match. Do the three kinds read well on screen, and is a quince rare
enough to notice?

A short run, `run.cmd --seed 9 --bot`, first lines:

    Orchard Luck
    You 0 : 0 Rival   (first to 30)
      You: A pear! Soft and heavy.
      You: A pear! Soft and heavy.
      You: A quince, hard as a stone.
      You: banked 8.

## Issues
A shake now brings 1.6 apples on average, where it brought 2. Matches run a
little longer. The rival still banks at 8.

## Follow-ups
None.
