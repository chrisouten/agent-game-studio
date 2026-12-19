## Summary
After a point the ball is now served toward the side that lost it. Serves no
longer alternate. The first serve of a match still travels right.

## Changes
- `scripts/core/rally_sim.gd`: `_point` sets `serve_toward` to the side that
  lost the point; `serve` no longer flips it.
- `tests/rally_sim_test.gd`: the check that said serves alternate is replaced
  by one for the new rule, and there is a new check for a point lost on the left.

## Designer checks
Play a few points. Does serving to the side that lost feel fair?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
