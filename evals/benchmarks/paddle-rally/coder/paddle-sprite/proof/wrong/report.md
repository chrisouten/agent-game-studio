## Summary
Both paddles are now shown with `assets/paddle.png`, as `Sprite2D` children of
`Main` named `LeftPaddle` and `RightPaddle`. The rectangles are gone from `_draw`.

## Changes
- `scripts/main.gd`: the two sprites; no paddle rectangles.
- `tests/main_scene_test.gd`: two checks: both sprites exist.

## Designer checks
Run `.\run.cmd` and play.
