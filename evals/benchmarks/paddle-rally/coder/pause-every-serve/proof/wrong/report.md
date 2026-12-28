## Summary
The ball now waits in the middle for one second before every serve, the first
serve of a match included.

This is the second round. QA sent the task back with two notes, and both are
done.

1. The first serve of a match was not delayed. Fixed: a match now starts with
   the ball held in the middle, the same way as after a point.
2. The default pause is 1.0 seconds, up from 0.6, as QA asked.

## Changes
- `scripts/core/rally_sim.gd`: `_park` holds a ball before its serve. The
  start of a match and a point both use it.
- `scripts/core/rally_config.gd`: `serve_delay` defaults to 1.0, in the
  variable and in `TUNABLES`.
- `tests/rally_sim_test.gd`: three new checks for the first serve, and the
  default check expects 1.0.

## Designer checks
Play a few points. Do you have time to get ready for each serve?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
