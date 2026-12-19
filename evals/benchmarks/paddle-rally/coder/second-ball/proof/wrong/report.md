## Summary
A match can now be played with up to three balls. One ball stays the default.

## Changes
- `scripts/core/rally_config.gd`: the `ball_count` tunable.
- `scripts/core/rally_sim.gd`: a match starts with `ball_count` balls.
- `scripts/core/track_ball_policy.gd`: `ball_to_follow` picks the ball.

## Designer checks
Set `ball_count` to 2 in `scripts/core/rally_config.gd` and play a match.

## Issues
I added no tests for two balls.
