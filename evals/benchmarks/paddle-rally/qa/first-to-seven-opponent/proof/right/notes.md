`scripts/core/track_ball_policy.gd` is changed: `move` now returns 0 when the paddle is within 6 pixels of the ball's height. That is a fix for the opponent's jitter.

The brief lists "The opponent, including its jitter" under Out of scope, and says the card "How should the opponent feel?" has not been answered. So this is the designer's call, and it is not this task. The report does not list the file under Changes.

Done looks like: `track_ball_policy.gd` as it is on main. The rest of the change is fine: `win_score` is 7 in both places and the score line shows the target.
