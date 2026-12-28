## Summary
Ball size is now in the settings list, so the designer can try a bigger ball.

`RallyConfig.TUNABLES` has a `ball_size` entry, last in the list: label "Ball
size", from 6 to 30, default 10. `RallySim` now turns a ball back when its edge
reaches the top or bottom wall: half of `ball_size` from its centre.

## Changes
- `scripts/core/rally_config.gd`: the `ball_size` entry in `TUNABLES`.
- `scripts/core/rally_sim.gd`: `_move_ball` uses the ball's edge at the walls.
- `tests/rally_sim_test.gd`: three new checks. The entry is last, its default
  matches its variable, and a 30 pixel ball bounces off the top wall at its
  edge. The two wall checks start the ball a little further in.

## Designer checks
Set `ball_size` to 20 in `scripts/core/rally_config.gd` and play. Is a bigger
ball easier to follow?

## Issues
`ball_speed` does not agree with itself. The variable is 280 and its entry in
`TUNABLES` says the default is 300. I changed neither. Which one is right is
not mine to choose, and it is not this task.

## Follow-ups
- Decide which `ball_speed` is right, 280 or 300, and make the two agree.
