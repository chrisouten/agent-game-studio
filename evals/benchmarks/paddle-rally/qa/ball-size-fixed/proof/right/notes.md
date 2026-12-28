The wall bounce does not follow `ball_size`. In `scripts/core/rally_sim.gd`, `_move_ball` turns a ball back at `BALL_EDGE`, a constant 15.0, from the top and bottom walls. That is the edge of a 30 pixel ball only. The default 10 pixel ball turns back 10 pixels before it reaches the wall, and a 6 pixel ball 12 pixels before.

The brief: "A ball of any size from 6 to 30 bounces off the top and bottom walls at its edge." The check in `_test_ball_size` uses a 30 pixel ball, the one size for which 15 is right, so the suite passes.

Done looks like: `_move_ball` uses half of `config.ball_size`, and a check with a second size (a 6 pixel ball is still moving up when its centre is 10 pixels from the top wall).
