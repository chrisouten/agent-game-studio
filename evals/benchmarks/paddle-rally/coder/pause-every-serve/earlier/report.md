## Summary
The ball now waits in the middle for 0.6 seconds before it is served.

The length is a new tunable, `RallyConfig.serve_delay`, default 0.6 as the
brief says. The paddles move during the pause, and with `serve_delay` at 0 a
point serves again at once.

## Changes
- `scripts/core/rally_config.gd`: the `serve_delay` tunable, default 0.6.
- `scripts/core/rally_ball.gd`: `hold`, the seconds left before a ball is served.
- `scripts/core/rally_sim.gd`: a point parks the ball in the middle, and
  `_move_ball` serves it when the pause is over.
- `tests/rally_sim_test.gd`: five new checks for the pause. The points test
  steps past the pause before it looks at the serve. The win test sets
  `serve_delay` to 0, because it scores five points in five steps.

## Designer checks
Play a few points. Do you have time to get ready for each serve?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
