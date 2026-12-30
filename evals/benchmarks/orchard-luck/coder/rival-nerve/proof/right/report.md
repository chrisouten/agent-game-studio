## Summary
The rival now keeps shaking past 8 while its store is behind yours. Level or
ahead it banks at 8 as before.

How far past 8 it goes was not on the card. I built 12 as a setting,
`rival_behind_bank_at`, and filed the question in `TASK_QUESTIONS.json`.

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
One question is filed: how big a basket the rival holds out for when behind
(12 as built, 10, or the size of the gap).
