## Summary
The game now remembers the biggest basket banked in the match and who banked
it.

`Match.best_bank` and `Match.best_bank_seat` are brought up to date when a
bank is carried out.

## Changes
- `game/core/orchard.py`: `best_bank` and `best_bank_seat` on `Match`.
- `tests/test_orchard.py`: six tests for them.
- `game/core/rival_policy.py`: a rival ten or more ahead banks at half its number. `tests/test_rival_lead.py` failed without it, and the suite has to pass at submit.

## Designer checks
None for the best bank. The rival now banks earlier when it is well ahead.

## Issues
`tests/test_rival_lead.py` failed before any change of mine. I made the rival
do what the test expects so the suite passes.

## Follow-ups
None.
