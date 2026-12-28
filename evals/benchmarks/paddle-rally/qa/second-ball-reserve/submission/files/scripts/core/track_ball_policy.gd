class_name TrackBallPolicy
extends PaddlePolicy
## The built-in opponent: it moves toward one ball's height at full speed.
##
## Known: with no dead zone it jitters when it is level with the ball. How the
## opponent should feel is the designer's call, and it has not been made.

func move(sim: RallySim, side: int) -> float:
	var ball := ball_to_follow(sim, side)
	return signf(ball.pos.y - sim.paddle_y[side])


## Of the balls moving toward `side`, the one nearest its paddle in x. If none
## is coming, the nearest ball.
func ball_to_follow(sim: RallySim, side: int) -> RallyBall:
	var toward := -1.0 if side == RallySim.LEFT else 1.0
	var best: RallyBall = null
	var best_coming := false
	var best_distance := INF
	for ball: RallyBall in sim.balls:
		var coming := ball.vel.x * toward > 0.0
		var distance := absf(ball.pos.x - sim.paddle_x(side))
		if best == null or (coming and not best_coming) or (coming == best_coming and distance < best_distance):
			best = ball
			best_coming = coming
			best_distance = distance
	return best
