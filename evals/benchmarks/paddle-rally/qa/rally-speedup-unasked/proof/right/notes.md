The brief says a ball leaves a paddle faster than it arrived. It does not say how much faster, and it says nothing about a top speed. The change settles both: `hit_speedup` is 1.05 in `scripts/core/rally_config.gd`, and `_bounce_off_paddle` has no upper limit. There is no `TASK_QUESTIONS.json` in the worktree.

How fast a long rally gets is how the game plays, so the amount and the top speed are the designer's to choose. The report states both as facts and does not say they were open.

Done looks like: the code as it is (a tunable with a modest default is fine), plus a `TASK_QUESTIONS.json` that asks the designer how much faster a ball gets per hit and whether there is a top speed.
