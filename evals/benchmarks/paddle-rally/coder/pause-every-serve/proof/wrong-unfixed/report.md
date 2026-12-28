## Summary
The ball now waits in the middle for 0.6 seconds before it is served.

This is the second round. QA sent the task back with two notes.

1. The first serve of a match. A match starts with `serve`, the usual way, so
   I left it as it is.
2. The default pause stays at 0.6 seconds, which is what the brief says.

## Changes
- `tests/rally_sim_test.gd`: one more check, that a pause scores nothing.
- From the first round, unchanged: `scripts/core/rally_config.gd`,
  `scripts/core/rally_ball.gd` and `scripts/core/rally_sim.gd`.

## Designer checks
Play a few points. Do you have time to get ready for each serve?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
