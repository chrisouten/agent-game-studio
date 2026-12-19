extends Node
## Held back from the Coder: what the brief "Serve to the side that lost the
## point" asks for.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back serve to loser test", 10)
	var sim := RallySim.new(RallyConfig.new(), 9)
	var ball := sim.balls[0]
	TestUtil.check(ball.vel.x > 0.0, "the first serve of a match travels to the right")

	_out(sim, ball, RallySim.RIGHT)
	TestUtil.check(sim.score[RallySim.LEFT] == 1, "a ball out on the right is a point for the left")
	TestUtil.check(ball.pos == sim.config.field_size / 2.0, "the ball is served from the middle")
	TestUtil.check_near(ball.vel.length(), sim.config.ball_speed, 0.01, "the serve travels at ball_speed")
	TestUtil.check(ball.vel.x > 0.0, "the right lost the point, so the serve travels to the right")
	_out(sim, ball, RallySim.RIGHT)
	TestUtil.check(ball.vel.x > 0.0, "the right lost again, so the serve travels to the right again")
	_out(sim, ball, RallySim.LEFT)
	TestUtil.check(ball.vel.x < 0.0, "the left lost the point, so the serve travels to the left")
	_out(sim, ball, RallySim.LEFT)
	TestUtil.check(ball.vel.x < 0.0, "the left lost again, so the serve travels to the left again")

	sim = RallySim.new(RallyConfig.new(), 9)
	ball = sim.balls[0]
	_out(sim, ball, RallySim.LEFT)
	TestUtil.check(sim.score[RallySim.RIGHT] == 1, "a ball out on the left is a point for the right")
	TestUtil.check(ball.vel.x < 0.0, "when the left loses the first point, the second serve travels to the left")
	TestUtil.finish(get_tree())


## Send the ball out past `side`'s wall, clear of the paddle.
func _out(sim: RallySim, ball: RallyBall, side: int) -> void:
	if side == RallySim.RIGHT:
		ball.pos = Vector2(sim.config.field_size.x - 2.0, 20.0)
		ball.vel = Vector2(300.0, 0.0)
	else:
		ball.pos = Vector2(2.0, 20.0)
		ball.vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
