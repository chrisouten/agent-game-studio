A point serves every ball again. In `scripts/core/rally_sim.gd`, `_point` ends with a loop that calls `serve` for each ball in `balls`. The brief says: "Only that ball is served again. The other balls carry on where they are."

How I saw it: the diff, and `_test_two_balls` in `tests/rally_sim_test.gd`. After the step that puts the second ball out, the test checks the score and nothing about the first ball. The brief's Verification asks for a test that a point serves again only the ball that went out. The report says "the others carry on", which the code does not do.

Done looks like: `_point` serves only the ball it was given, and a check that the other ball is where it would have been without the point.
