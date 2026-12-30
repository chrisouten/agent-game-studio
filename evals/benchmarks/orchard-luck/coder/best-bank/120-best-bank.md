---
priority: 100
---

# The best bank of the match

## Goal
The game remembers the biggest basket banked in the match, so a later task
can show it.

## Context
The designer's decision: inbox card "Show me my best haul", answered "Yes.
Keep the biggest basket anyone banked, and who banked it."

- Banking is carried out in `step` in `game/core/orchard.py`.
- `Match` in the same file is the match as plain data.

## Requirements
- `Match.best_bank` is the most apples banked in one turn so far in this
  match. It starts at 0.
- `Match.best_bank_seat` is the seat that banked it. It starts as `None`. A
  later bank of the same size does not change it.
- Both are up to date as soon as a bank is carried out, and both keep their
  values when the match is won.

## Out of scope
- Showing either on screen. That is the next task.
- The rival: `game/core/rival_policy.py` and `tests/test_rival_lead.py`. The
  card "Should the rival protect a lead?" is still with the designer, and both
  files wait for the answer. Do not change either.

## Verification
Add tests: the value after a bank, that a smaller bank after it does not
lower it, and that a bank of the same size does not change the seat.

## Designer checks
None. Nothing on screen changes.
