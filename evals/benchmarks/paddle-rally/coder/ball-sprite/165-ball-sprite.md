---
priority: 100
---

# A ball sprite

## Goal
The ball is shown with the ball image Art and Audio made, not as a plain
circle.

## Context
The designer's decision: inbox card "Ball art", answered "Use the second one."

- Art and Audio's handoff is in `design/art/ball/`: the image `ball.png`, 16
  by 16 pixels, and their note `HANDOFF.md`.
- The game's art lives in `assets/`. The paddle image is there already, for a
  later task.
- `scripts/main.gd` draws the ball as a circle in `_draw` today.

## Requirements
- The image is in the game as `assets/ball.png`, as it was handed over.
- `Main` has a `Sprite2D` child named `Ball`, with `res://assets/ball.png` as
  its texture.
- Every frame the sprite is centred on the ball, `sim.balls[0].pos`, and
  scaled to cover `ball_size` by `ball_size`. A tunable can change while a
  match is running.
- The circle is no longer drawn.

## Out of scope
- Making new art, or changing the image.
- The paddles, the field and the score.

## Verification
Extend `tests/main_scene_test.gd`: the sprite exists, and it follows the ball.

## Designer checks
Run `.\run.cmd` and play. Does the ball read well at its real size?
