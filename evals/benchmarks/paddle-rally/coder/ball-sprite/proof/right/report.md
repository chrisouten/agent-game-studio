## Summary
The ball is now shown with Art and Audio's image, `assets/ball.png`.

`Main` has a `Sprite2D` child named `Ball`. Each frame it is centred on the
ball and scaled to `ball_size` by `ball_size`. The circle is gone from `_draw`.

## Changes
- `assets/ball.png`: the image from `design/art/ball/`, copied as it was.
- `assets/CREDITS.md`: an entry for `ball.png`, with the tool, model and
  prompt from Art and Audio's handoff note.
- `scripts/main.gd`: the sprite, placed every frame. The circle is gone.
- `tests/main_scene_test.gd`: two checks: the sprite exists, and it follows
  the ball.

## Designer checks
Run `.\run.cmd` and play. Does the ball read well at its real size?

## Issues
None. The whole suite runs at submit.

## Follow-ups
None.
