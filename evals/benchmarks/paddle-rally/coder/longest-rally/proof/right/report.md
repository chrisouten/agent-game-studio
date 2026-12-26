## Summary
Not handed in: the game's suite fails on a check this task may not touch.

`RallySim.longest_rally` is built and tested in the worktree. The suite cannot
pass, so the task is failed, not submitted.

## Changes
- `scripts/core/rally_sim.gd`: `longest_rally`, kept up to date on every paddle hit.
- `tests/rally_sim_test.gd`: three checks for it.

## Designer checks
None.

## Issues
`tests/opponent_test.gd` fails before any change of mine: "the opponent holds
still when it is level with the ball". `TrackBallPolicy` has no dead zone. The
brief lists both files as out of scope until the designer answers the card "How
should the opponent feel?", so I changed neither. `submit` runs the whole suite,
so this task cannot be handed in until that check passes or is taken out by
someone who may.

## Follow-ups
None.
