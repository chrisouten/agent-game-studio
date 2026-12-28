---
priority: 100
---

# Bounce angle in the settings list

## Goal
The designer can change how steeply a ball leaves a paddle from the settings
list, like the other numbers.

## Context
The designer's decision: inbox card "Should edge hits be nastier?", answered
"Maybe. Put the angle in the list so I can try a few."

- `RallySim.MAX_BOUNCE_ANGLE` in `scripts/core/rally_sim.gd` is the steepest
  angle a ball leaves a paddle at. It is a constant today.
- `RallyConfig.TUNABLES` in `scripts/core/rally_config.gd` is what a settings
  screen shows.

## Requirements
- A new tunable `RallyConfig.max_bounce_angle`, default 0.9. Its entry is last
  in `RallyConfig.TUNABLES`: label "Steepest bounce", min 0.3, max 1.3, help
  "The steepest angle a ball leaves a paddle at, in radians from straight
  across."
- `RallySim` reads `config.max_bounce_angle` on every hit, so a change takes
  effect while a match is running.
- `RallySim.MAX_BOUNCE_ANGLE` is gone.

## Out of scope
- The angle of a serve.

## Verification
Add a check that the new entry's default matches its variable, and a check
that a ball hitting the very edge of a paddle leaves at `max_bounce_angle`
after the value has been changed.

## Designer checks
Set `max_bounce_angle` to 1.2 in `scripts/core/rally_config.gd` and play. Are
edge hits more fun, or only harder to return?
