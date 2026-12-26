## Summary
Both paddles are now shown with `assets/paddle.png`.

`Main` has two `Sprite2D` children, `LeftPaddle` and `RightPaddle`. Each frame
they are centred on their paddle and scaled to `paddle_width` by
`paddle_height`. The rectangles are gone from `_draw`.

## Changes
- `scripts/main.gd`: the two sprites, placed every frame; no paddle rectangles.
- `tests/main_scene_test.gd`: three checks: both sprites exist, one follows its paddle.

## Designer checks
Run `.\run.cmd` and play. Do the paddles look right at their real size?

## Issues
- Both paddles use the image as supplied, so the right paddle is not mirrored.
- The sprites are children of `Main`, so they draw over the ball when the two
  overlap.

The whole suite runs at submit.

## Follow-ups
None.
