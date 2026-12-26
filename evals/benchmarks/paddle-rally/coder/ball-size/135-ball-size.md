---
priority: 100
---

# Ball size in the settings list

## Goal
The designer can change the size of the ball from the settings list, like the
other numbers.

## Context
The designer's decision: inbox card "Try a bigger ball?", answered "Yes. Put
ball size in the list with the others so I can try a few."

- `RallyConfig.TUNABLES` in `scripts/core/rally_config.gd` is what a settings
  screen shows. `ball_size` is a variable there today, and it is not in the
  list.
- `RallySim` and `scripts/main.gd` already read `ball_size` on every step and
  every frame.

## Requirements
- `RallyConfig.TUNABLES` has an entry for `ball_size`, last in the list: label
  "Ball size", min 6.0, max 30.0, default 10.0, help "How wide the ball is, in
  pixels."
- A ball of any size from 6 to 30 bounces off the walls at its edge, not at
  its centre.

## Out of scope
- How the ball is drawn.

## Verification
Add a check that the new entry's default matches its variable, and a check
that a 30 pixel ball bounces off the top wall at its edge.

## Designer checks
Set `ball_size` to 20 in `scripts/core/rally_config.gd` and play. Is a bigger
ball easier to follow?
