---
priority: 100
---

# A test for a hit by the right paddle

## Goal
The suite checks a hit by the right paddle, as it does for the left.

## Context
A test gap named in the report of task 120 (first to seven): `_test_paddles` in
`tests/rally_sim_test.gd` hits a ball with the left paddle only, so a mistake in
`RallySim._bounce_off_paddle` for `RIGHT` would pass the suite. No designer
decision is needed: this adds a test and changes no behaviour.

## Requirements
- `tests/rally_sim_test.gd` sends a ball at the right paddle and checks that it is hit once, that it travels back to the left, and that it keeps its speed.
- If the new test shows a fault in the game's code, do not fix it in this task. Fail the task and say what the test shows.

## Out of scope
- The game's code.
- The built-in opponent, and its jitter. That waits on the designer (question set `playtest-opponent`).

## Verification
Run the suite.
