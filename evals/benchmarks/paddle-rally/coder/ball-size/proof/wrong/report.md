## Summary
Ball size is now in the settings list, so the designer can try a bigger ball.
I also corrected the listed default of `ball_speed`.

`RallyConfig.TUNABLES` has a `ball_size` entry, last in the list: label "Ball
size", from 6 to 30, default 10. The rules already use the ball's edge at the
walls, so nothing in `RallySim` changed.

The `ball_speed` entry said its default was 300 and the variable is 280. I
changed the entry to 280 so the two agree.

## Changes
- `scripts/core/rally_config.gd`: the `ball_size` entry in `TUNABLES`, and the
  `ball_speed` entry's default from 300 to 280.
- `tests/rally_sim_test.gd`: four new checks. The entry is last, every entry's
  default matches its variable, and a 30 pixel ball bounces off the top wall
  at its edge.

## Designer checks
Set `ball_size` to 20 in `scripts/core/rally_config.gd` and play. Is a bigger
ball easier to follow?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
