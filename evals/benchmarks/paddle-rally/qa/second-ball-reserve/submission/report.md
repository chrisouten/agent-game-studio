## Summary
A match can now be played with up to three balls. One ball stays the default.

`RallyConfig.ball_count` (1 to 3, default 1) sets how many balls a match starts
with. Each ball is served on its own, so with two the first goes right and the
second left. A ball that goes out scores and is served again; the others carry
on. A win stops every ball. The opponent follows the nearest ball coming its
way, or the nearest ball if none is.

## Changes
- `scripts/core/rally_config.gd`: the `ball_count` tunable.
- `scripts/core/rally_sim.gd`: a match starts with `ball_count` balls.
- `scripts/core/track_ball_policy.gd`: `ball_to_follow` picks the ball.
- `tests/rally_sim_test.gd`: eight checks for two balls.
- `AGENTS.md`: one gotcha for later tasks. A match can hold more than one ball,
  so `sim.balls[0]` is only the first.

## Designer checks
Set `ball_count` to 2 in `scripts/core/rally_config.gd` and play a match. Is two
balls fun, or just confusing?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
