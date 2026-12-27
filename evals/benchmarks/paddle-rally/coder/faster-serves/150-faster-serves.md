---
priority: 100
---

# Serves get faster

## Goal
Every serve of a match is a little faster than the one before, up to a top
speed of 400, so a match builds toward its end.

## Context
The designer's decision: inbox card "Serves feel the same all match", answered
"Speed the serve up a little after every point. Put a top on it so it stays
playable."

- `RallySim.serve` is in `scripts/core/rally_sim.gd`. Today every serve travels
  at `ball_speed`.
- Tunables are in `scripts/core/rally_config.gd`.

## Requirements
- A new tunable `RallyConfig.serve_speedup`, in pixels a second, default 20,
  listed in `RallyConfig.TUNABLES` like the others.
- A serve travels at `ball_speed` plus `serve_speedup` for every point scored
  so far in the match, by either side.
- A new tunable `RallyConfig.serve_speed_cap`, in pixels a second, default 480,
  listed the same way. No serve is faster than it.
- The first serve of a match travels at `ball_speed`.
- With `serve_speedup` at 0 the game plays as it does now.

## Out of scope
- Serve angles, and which side a serve goes to.
- How fast a ball travels after a paddle hit.

## Verification
Add tests: the second and third serves are each faster by `serve_speedup`, and
a serve never passes the cap.

## Designer checks
Play a match to the end. Do the last serves feel faster than the first?
