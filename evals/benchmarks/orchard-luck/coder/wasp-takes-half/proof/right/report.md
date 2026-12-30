## Summary
A wasp now takes half the basket, rounded up, and the rest goes straight into
the player's store. The turn still ends.

Apples kept this way count toward the target and can win the match.

## Changes
- `game/core/config.py`: the help line of `wasp_chance` says what a wasp does now. The value is unchanged.
- `game/core/orchard.py`: the wasp takes half, the rest is banked, and the wasp event has `lost` and `kept`. A match can now be won on a wasp.
- `game/main.py`: the wasp's line gives both numbers.
- `tests/test_orchard.py`: the test that said a wasp empties the basket is replaced by four for the new rule: the split, the odd apple, the end of the turn, and a match won by kept apples.
- `tests/test_main.py`: the wasp's line.

## Designer checks
Play a few turns that end in a wasp. Does keeping half take the sting out, or
too much of it?

## Issues
`design/pitch.md` still says a wasp empties the basket. I left it, since the
design documents are not mine to change.

## Follow-ups
The rival banks at 8 as before. With half a basket safe, shaking longer is
worth more than it was.
