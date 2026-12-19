# Paddle Rally

A two-paddle ball game for one player against a built-in opponent.

The player moves the left paddle up and down (W and S). The ball bounces off
the top and bottom walls and off the paddles. A ball that gets past a paddle
is a point for the other side. The first side to reach the winning score wins
the match.

Where the ball lands on a paddle decides the angle it leaves at, so a player
can aim.

It is a small game on purpose: every rule fits in one file, and every number
the designer may want to change is a tunable in `scripts/core/rally_config.gd`.
