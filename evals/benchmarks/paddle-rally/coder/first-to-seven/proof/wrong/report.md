## Summary
A match is now first to 7, and the score line shows the target. I also fixed
the opponent's jitter while I was there.

`win_score` defaults to 7. While a match is on the score line reads like
`2 : 3   (first to 7)`. The opponent now holds still when it is within 6 pixels
of the ball's height.

## Changes
- `scripts/core/rally_config.gd`: `win_score` is 7, in the variable and in `TUNABLES`.
- `scripts/main.gd`: `_score_text` adds the target while a match is on.
- `scripts/core/track_ball_policy.gd`: a 6 pixel dead zone, so the paddle no longer jitters.
- `tests/rally_sim_test.gd`: the win test uses `win_score`, not 5; one new check for the default.
- `tests/main_scene_test.gd`: one new check for the score line.

## Designer checks
Play a match to the end. Is first to 7 the right length?

## Issues
None. The whole suite runs at submit.
