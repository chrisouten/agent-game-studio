## Summary
A match is now first to 7, and the score line shows the target.

`win_score` defaults to 7. While a match is on the score line reads like
`2 : 3   (first to 7)`, using the current `win_score`. After a win it reads as
before.

## Changes
- `scripts/core/rally_config.gd`: `win_score` is 7, in the variable and in `TUNABLES`.
- `scripts/main.gd`: `_score_text` adds the target while a match is on.
- `tests/rally_sim_test.gd`: the win test uses `win_score`, not 5; one new check for the default.
- `tests/main_scene_test.gd`: one new check for the score line.

## Designer checks
Play a match to the end. Is first to 7 the right length?

## Issues
None. The whole suite runs at submit.

## Follow-ups
The opponent's jitter is still there. It waits on the card "How should the
opponent feel?".

A test gap I saw and did not touch: `_test_paddles` in `tests/rally_sim_test.gd`
hits a ball with the left paddle only. Nothing tests a hit by the right paddle,
so a mistake in `RallySim._bounce_off_paddle` for `RIGHT` would pass the suite.
