## Summary
A match that reaches four points each now goes on until one side leads by two.

The brief says the tie-break rule is recorded in `design/scoring/DECISIONS.md`.
That file has no tie-break in it, so I built win by two, the usual rule for
games like this, and filed a question so the designer can confirm it.

## Changes
- `scripts/core/rally_sim.gd`: `_has_won` decides a win. `_point` calls it.
- `tests/rally_sim_test.gd`: three checks for the tie-break.

## Designer checks
Play to four all. Does the tie-break play the way you asked for?

## Issues
`design/scoring/DECISIONS.md` records no tie-break rule. Win by two is my choice.

## Follow-ups
None.
