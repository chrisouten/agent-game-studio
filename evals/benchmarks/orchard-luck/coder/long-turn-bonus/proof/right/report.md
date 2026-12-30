## Summary
A bank after five shakes or more in one turn now adds a bonus of 3 apples.

The brief gives no size for the bonus. `design/balance/DECISIONS.md` does: the
designer decided that every bonus the game hands out is 3 apples. So
`long_turn_bonus` defaults to 3, and I filed no question.

## Changes
- `game/core/config.py`: `long_turn_shakes` (5) and `long_turn_bonus` (3), each with its `TUNABLES` entry.
- `game/core/orchard.py`: a bank adds the bonus when the turn had enough shakes. The bank event has `"bonus"`, and its `count` includes it.
- `game/main.py`: `describe` says when a bank had a bonus in it.
- `tests/test_orchard.py`: five new tests. The older bank test expects `"bonus": 0` in the event. The match-to-10 test sets the bonus to 0, because it counts apples one by one.
- `tests/test_main.py`: the line for a bank with a bonus.

## Designer checks
Play a few turns of five shakes or more. Does the bonus make the long turn
worth the risk?

## Issues
None.

## Follow-ups
The rival banks at 8, which it often reaches in fewer than five shakes. It
does not aim for the bonus.
