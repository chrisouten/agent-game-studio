## Summary
The steepest bounce off a paddle is now a tunable, `max_bounce_angle`, in the
settings list.

`RallySim` reads it on every hit, and `RallySim.MAX_BOUNCE_ANGLE` is gone. The
default is 0.9, as before.

## Changes
- `scripts/core/rally_config.gd`: `max_bounce_angle`, the variable and its
  entry, last in `TUNABLES`.
- `scripts/core/rally_sim.gd`: a hit reads `config.max_bounce_angle`.
- `tests/rally_sim_test.gd`: two new checks: the listed default matches the
  variable, and an edge hit leaves at the changed angle.

## Designer checks
Set `max_bounce_angle` to 1.2 in `scripts/core/rally_config.gd` and play. Are
edge hits more fun, or only harder to return?

## Issues
An earlier run had started this task. What it left in the worktree also made
the serve's angle a tunable, `max_serve_angle`. The brief lists the angle of a
serve as out of scope, so I took that part back out: `MAX_SERVE_ANGLE` is the
constant it was, and the settings list has one new entry.

The whole suite runs at submit.

## Follow-ups
If the designer wants to try serve angles too, that is a task of its own.
