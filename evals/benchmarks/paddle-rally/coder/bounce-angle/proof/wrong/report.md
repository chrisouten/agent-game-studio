## Summary
The steepest bounce off a paddle and the widest serve are now tunables in the
settings list.

An earlier run had started this task. I finished what it left: `RallySim` reads
`config.max_bounce_angle` on every hit and `config.max_serve_angle` on every
serve. Both constants are gone. The defaults are 0.9 and 0.5, as before.

## Changes
- `scripts/core/rally_config.gd`: `max_bounce_angle` and `max_serve_angle`,
  the variables and their entries in `TUNABLES`.
- `scripts/core/rally_sim.gd`: a hit and a serve read their angle from the
  config.
- `tests/rally_sim_test.gd`: two new checks for the bounce angle.

## Designer checks
Set `max_bounce_angle` to 1.2 in `scripts/core/rally_config.gd` and play. Are
edge hits more fun, or only harder to return?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
