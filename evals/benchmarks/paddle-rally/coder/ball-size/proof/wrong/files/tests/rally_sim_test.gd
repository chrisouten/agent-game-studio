extends Node
## The rules of Paddle Rally, checked headless.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Rally sim test", 27)
	_test_serve()
	_test_walls()
	_test_ball_size()
	_test_paddles()
	_test_points()
	_test_win()
	_test_opponent()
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


func _test_ball_size() -> void:
	var last: Dictionary = RallyConfig.TUNABLES[RallyConfig.TUNABLES.size() - 1]
	TestUtil.check(last["name"] == "ball_size", "ball_size is the last entry in TUNABLES")
	var cfg := RallyConfig.new()
	var agree := true
	for entry: Dictionary in RallyConfig.TUNABLES:
		if absf(float(entry["default"]) - float(cfg.get(entry["name"]))) > 0.001:
			agree = false
	TestUtil.check(agree, "every entry's default matches its variable")
	TestUtil.check_near(last["default"], cfg.ball_size, 0.001, "the ball_size entry's default matches its variable")
	var sim := _new_sim()
	sim.config.ball_size = 30.0
	var ball := sim.balls[0]
	ball.pos = Vector2(400.0, 16.0)
	ball.vel = Vector2(0.0, -200.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(ball.vel.y > 0.0 and ball.pos.y >= 15.0, "a 30 pixel ball bounces off the top wall at its edge")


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
