## Summary
A player who banks 6 apples or more is now offered double or nothing: one more
pull at the tree, a wasp loses the basket, anything else doubles it.

After such a bank the screen asks "Double or nothing?". A yes calls
`Orchard.gamble()`, which makes the pull and puts a `gamble` event in place of
the bank event. The rival is never asked, so it never takes it.

## Changes
- `game/core/config.py`: `gamble_from`, default 6, with its `TUNABLES` entry.
- `game/core/orchard.py`: `gamble()` doubles or loses the bank just made. The pull comes from the tree's stream, like a shake.
- `game/main.py`: after the person banks `gamble_from` or more, the screen asks and calls `gamble()` on a yes. `describe` has a line for a gamble won and one for a gamble lost.
- `tests/test_orchard.py`: seven new tests.
- `tests/test_main.py`: the two new lines, and a person taking and refusing the gamble.

## Designer checks
Play until you can bank 6 or more, and take the gamble a few times. Is it a
thrill, or does it only feel like losing?

## Issues
None.

## Follow-ups
None.
