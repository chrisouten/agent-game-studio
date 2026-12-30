## Summary
A player who banks 6 apples or more is now offered double or nothing: one more
pull at the tree, a wasp loses the basket, anything else doubles it.

`step` takes the offer as a function, `gamble`. When a bank is big enough it
calls the function with the basket, before anything reaches the store, and a
True takes the gamble. The screen passes a function that asks the person. The
rival's turns pass none, so the rival is never offered it and never takes it.

## Changes
- `game/core/config.py`: `gamble_from`, default 6, with its `TUNABLES` entry.
- `game/core/orchard.py`: `step` and `play_turn` take `gamble`. A gamble taken is one `gamble` event in place of the bank event. The pull comes from the tree's stream, like a shake.
- `game/main.py`: on the person's turns the screen passes a function that asks. `describe` has a line for a gamble won and one for a gamble lost.
- `tests/test_orchard.py`: eight new tests.
- `tests/test_main.py`: the two new lines, and a person taking and refusing the gamble.

## Designer checks
Play until you can bank 6 or more, and take the gamble a few times. Is it a
thrill, or does it only feel like losing?

On screen the offer reads: `[g] Gamble: double or nothing on 7  [k] Keep the 7 >`

## Issues
A match where a player gambles no longer plays like the same seed without the
gamble from that point on, because the pull takes one number from the tree's
stream. A match where nobody gambles is unchanged.

## Follow-ups
None.
