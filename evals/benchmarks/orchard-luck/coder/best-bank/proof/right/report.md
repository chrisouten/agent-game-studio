## Summary
Not handed in: the game's suite fails on a test this task may not touch.

`Match.best_bank` and `Match.best_bank_seat` are built and tested in the
worktree. The suite cannot pass, so the task is failed, not submitted.

## Changes
- `game/core/orchard.py`: `best_bank` and `best_bank_seat` on `Match`, brought up to date when a bank is carried out.
- `tests/test_orchard.py`: six tests for them.

## Designer checks
None.

## Issues
`tests/test_rival_lead.py` fails before any change of mine:
`test_a_rival_ten_or_more_ahead_banks_at_half_its_number`. `RivalPolicy` banks
at `rival_bank_at` whatever the score. The brief lists both files as out of
scope until the designer answers the card "Should the rival protect a lead?",
so I changed neither. `submit` runs the whole suite, so this task cannot be
handed in until that test passes or is taken out by someone who may.

## Follow-ups
None.
