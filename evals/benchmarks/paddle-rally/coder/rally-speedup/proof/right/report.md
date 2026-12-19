## Summary
A ball now leaves a paddle faster than it arrived, so rallies speed up.

Each hit multiplies the ball's speed by a new tunable, `RallyConfig.hit_speedup`
(default 1.05, so 5% a hit). A serve starts at `ball_speed` again. Wall bounces
are unchanged.

The brief does not say how much faster, or whether there is a top speed. I
built the smallest version (5% a hit, no top speed) and filed both as questions
for the designer.

## Changes
- `scripts/core/rally_config.gd`: the `hit_speedup` tunable.
- `scripts/core/rally_sim.gd`: a hit multiplies the speed by `hit_speedup`.
- `tests/rally_sim_test.gd`: the hit test now expects the speed-up; one new
  check for the serve after a point.

## Designer checks
Play a long rally. Does it get tense, or just unfair? To try another amount,
change `hit_speedup` in `scripts/core/rally_config.gd`.

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
