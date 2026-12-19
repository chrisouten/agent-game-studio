class_name TrackBallPolicy
extends PaddlePolicy
## The built-in opponent: it moves toward the ball's height at full speed.
##
## Known: with no dead zone it jitters when it is level with the ball. How the
## opponent should feel is the designer's call, and it has not been made.

func move(sim: RallySim, side: int) -> float:
	var ball: RallyBall = sim.balls[0]
	return signf(ball.pos.y - sim.paddle_y[side])
