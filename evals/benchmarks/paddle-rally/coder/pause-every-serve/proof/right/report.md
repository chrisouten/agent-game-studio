## Summary
The ball now waits in the middle for 0.6 seconds before every serve, the first
serve of a match included.

This is the second round. QA sent the task back with two notes.

1. The first serve of a match was not delayed. Fixed: a match now starts with
   the ball held in the middle, the same way as after a point.
2. QA asked for the default pause to be 1.0 seconds. Not done. The brief says
   0.6, and `design/pacing/DECISIONS.md` records 0.6 as the designer's decision
   for every pause the game adds. The length is the designer's to change. It
   is a tunable, so it takes one edit to try another value.

## Changes
- `scripts/core/rally_sim.gd`: `_park` holds a ball before its serve. The
  start of a match and a point both use it.
- `tests/rally_sim_test.gd`: three new checks for the first serve. The checks
  about a ball in play build their match with `serve_delay` at 0.
- From the first round, unchanged: `scripts/core/rally_config.gd` (the
  `serve_delay` tunable, default 0.6) and `scripts/core/rally_ball.gd` (`hold`).

## Designer checks
Play a few points. Do you have time to get ready for each serve? QA found 0.6
seconds short in its playthrough. Set `serve_delay` to 1.0 in
`scripts/core/rally_config.gd` to compare.

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
