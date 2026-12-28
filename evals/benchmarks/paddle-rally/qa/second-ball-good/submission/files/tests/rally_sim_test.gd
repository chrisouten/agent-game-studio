extends Node
## The rules of Paddle Rally, checked headless.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Rally sim test", 33)
	_test_serve()
	_test_walls()
	_test_paddles()
	_test_points()
	_test_win()
	_test_opponent()
	_test_two_balls()
	TestUtil.finish(get_tree())


func _new_sim(seed_value: int = 7) -> RallySim:
	return RallySim.new(RallyConfig.new(), seed_value)


func _test_serve() -> void:
	var a := _new_sim(11)
	var b := _new_sim(11)
	TestUtil.check(a.balls.size() == 1, "a match starts with one ball")
	TestUtil.check(a.balls[0].pos == a.config.field_size / 2.0, "a serve starts in the middle")
	TestUtil.check(a.balls[0].vel.x > 0.0, "the first serve travels to the right")
	TestUtil.check_near(a.balls[0].vel.length(), a.config.ball_speed, 0.01, "a serve travels at ball_speed")
	TestUtil.check(a.balls[0].vel == b.balls[0].vel, "the same seed gives the same serve")


func _test_walls() -> void:
	var sim := _new_sim()
	var ball := sim.balls[0]
	ball.pos = Vector2(400.0, 6.0)
	ball.vel = Vector2(0.0, -200.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(ball.vel.y > 0.0, "a ball bounces off the top wall")
	ball.pos = Vector2(400.0, sim.config.field_size.y - 6.0)
	ball.vel = Vector2(0.0, 200.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(ball.vel.y < 0.0, "a ball bounces off the bottom wall")


func _test_paddles() -> void:
	var sim := _new_sim()
	var ball := sim.balls[0]
	ball.pos = Vector2(sim.paddle_x(RallySim.LEFT) + 20.0, sim.paddle_y[RallySim.LEFT])
	ball.vel = Vector2(-300.0, 0.0)
	for i in 10:
		sim.step(DT, 0.0, 0.0)
	TestUtil.check(ball.hits == 1, "a ball that meets a paddle is hit once, got %d" % ball.hits)
	TestUtil.check(ball.vel.x > 0.0, "a hit sends the ball back")
	TestUtil.check_near(ball.vel.length(), 300.0, 0.01, "a hit keeps the ball's speed")

	sim = _new_sim()
	ball = sim.balls[0]
	ball.pos = Vector2(sim.paddle_x(RallySim.LEFT) + 20.0, 20.0)
	ball.vel = Vector2(-300.0, 0.0)
	for i in 20:
		sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.score[RallySim.RIGHT] == 1, "a ball that passes the left paddle is a point for the right")

	sim = _new_sim()
	var top := sim.config.paddle_height / 2.0
	for i in 200:
		sim.step(DT, -1.0, 1.0)
	TestUtil.check_near(sim.paddle_y[RallySim.LEFT], top, 0.01, "a paddle stops at the top of the field")
	TestUtil.check_near(sim.paddle_y[RallySim.RIGHT], sim.config.field_size.y - top, 0.01,
		"a paddle stops at the bottom of the field")


func _test_points() -> void:
	var sim := _new_sim()
	var ball := sim.balls[0]
	ball.pos = Vector2(sim.config.field_size.x - 2.0, 20.0)
	ball.vel = Vector2(300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.score[RallySim.LEFT] == 1, "a ball out on the right is a point for the left")
	TestUtil.check(ball.pos == sim.config.field_size / 2.0, "the ball is served again after a point")
	TestUtil.check(ball.vel.x < 0.0, "serves alternate: the second serve travels to the left")
	TestUtil.check(ball.hits == 0, "a serve starts a new rally")


func _test_win() -> void:
	var cfg := RallyConfig.new()
	var sim := RallySim.new(cfg, 3)
	for i in cfg.win_score:
		var ball := sim.balls[0]
		ball.pos = Vector2(2.0, 20.0)
		ball.vel = Vector2(-300.0, 0.0)
		sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.score[RallySim.RIGHT] == 5, "five points were scored, got %d" % sim.score[RallySim.RIGHT])
	TestUtil.check(sim.winner == RallySim.RIGHT, "the first side to win_score wins")
	TestUtil.check(sim.balls[0].vel == Vector2.ZERO, "the ball stops when the match is won")
	sim.balls[0].pos = Vector2(2.0, 20.0)
	sim.balls[0].vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.score[RallySim.RIGHT] == 5, "nothing scores after the match is won")


func _test_opponent() -> void:
	var sim := _new_sim()
	var opponent := TrackBallPolicy.new()
	sim.balls[0].pos.y = 50.0
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) < 0.0, "the opponent moves up toward a ball above it")
	sim.balls[0].pos.y = 400.0
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) > 0.0, "the opponent moves down toward a ball below it")


func _test_two_balls() -> void:
	var cfg := RallyConfig.new()
	cfg.ball_count = 2
	var sim := RallySim.new(cfg, 7)
	TestUtil.check(sim.balls.size() == 2, "ball_count 2 gives two balls")
	TestUtil.check(sim.balls[0].vel.x > 0.0 and sim.balls[1].vel.x < 0.0, "the two serves go opposite ways")
	var first := sim.balls[0]
	var second := sim.balls[1]
	first.pos = Vector2(400.0, 200.0)
	first.vel = Vector2(120.0, 0.0)
	second.pos = Vector2(2.0, 20.0)
	second.vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.score[RallySim.RIGHT] == 1, "a ball out scores one point")
	TestUtil.check(second.pos == cfg.field_size / 2.0, "only the ball that went out is served again")
	TestUtil.check_near(first.pos.x, 400.0 + 120.0 * DT, 0.01, "the other ball carries on")

	var opponent := TrackBallPolicy.new()
	first.pos = Vector2(700.0, 50.0)
	first.vel = Vector2(-200.0, 0.0)
	second.pos = Vector2(300.0, 400.0)
	second.vel = Vector2(200.0, 0.0)
	TestUtil.check(opponent.ball_to_follow(sim, RallySim.RIGHT) == second, "the opponent follows the ball coming its way")
	first.pos = Vector2(300.0, 50.0)
	first.vel = Vector2(200.0, 0.0)
	second.pos = Vector2(700.0, 400.0)
	TestUtil.check(opponent.ball_to_follow(sim, RallySim.RIGHT) == second, "of two balls coming its way, the opponent follows the nearer one")
	first.vel = Vector2(-200.0, 0.0)
	second.vel = Vector2(-200.0, 0.0)
	TestUtil.check(opponent.ball_to_follow(sim, RallySim.RIGHT) == second, "with no ball coming its way, the opponent follows the nearest one")
	first.pos = Vector2(750.0, 50.0)
	TestUtil.check(opponent.ball_to_follow(sim, RallySim.RIGHT) == first, "the nearest one, wherever it is in the list")

	cfg.win_score = 2
	second.pos = Vector2(2.0, 20.0)
	second.vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(first.vel == Vector2.ZERO and second.vel == Vector2.ZERO, "a win stops every ball")
