## Summary
The rival now keeps shaking past 8 while its store is behind yours, up to a
basket of 12. Level or ahead it banks at 8 as before.

## Changes
- `game/core/rival_policy.py`: `choose_turn` uses the bigger number while the rival's store is behind the player's. A basket that wins the match is banked first, as before.
- `game/core/config.py`: `rival_behind_bank_at`, default 12, with its `TUNABLES` entry. The help line of `rival_bank_at` now says "when it is level or ahead".
- `tests/test_orchard.py`: four new tests, for the rival behind, level, ahead, and behind with a winning basket.

## Designer checks
Play a match and fall behind on purpose, then get ahead. Does the rival feel
different in the two?

## Issues
None.

## Follow-ups
None.
