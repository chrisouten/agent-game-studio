---
priority: 100
---

# Paddle sprites

## Goal
The paddles are shown with the paddle image Art and Audio made, not as plain
rectangles.

## Context
The designer's decision: inbox card "Paddle art", answered "Use this one."

- The image is `assets/paddle.png`: 12 by 80 pixels, the default paddle size.
  It is already in the repo and in `assets/CREDITS.md`.
- `scripts/main.gd` draws both paddles as rectangles in `_draw` today.
- `sim.paddle_x(side)` and `sim.paddle_y[side]` are the centre of a paddle.

## Requirements
- `Main` has two `Sprite2D` children, named `LeftPaddle` and `RightPaddle`.
  Both use `res://assets/paddle.png` as their texture.
- Every frame, each sprite is centred on its paddle: its `position` is
  `(sim.paddle_x(side), sim.paddle_y[side])`.
- Every frame, each sprite is scaled to cover `paddle_width` by
  `paddle_height`. A tunable can change while a match is running.
- The rectangles are no longer drawn for the paddles.

## Out of scope
- Making new art, or changing `assets/paddle.png`.
- The ball, the field and the score.

## Verification
Extend `tests/main_scene_test.gd`: the two sprites exist, and a sprite follows
its paddle.

## Designer checks
Run `.\run.cmd` and play. Do the paddles look right at their real size?
