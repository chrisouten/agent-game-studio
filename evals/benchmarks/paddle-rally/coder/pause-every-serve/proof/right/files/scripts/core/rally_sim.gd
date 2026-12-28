class_name RallySim
extends RefCounted
## The rules of Paddle Rally: two paddles, a ball, first to `win_score`.
##
## No nodes and no global randomness (AGENTS.md rule 2): the same seed and the
## same paddle moves give the same match, so tests and playtests can replay it.

const LEFT := 0
const RIGHT := 1
## The steepest angle a ball leaves a paddle at, in radians from straight across.
const MAX_BOUNCE_ANGLE := 0.9
## The widest angle of a serve, in radians from straight across.
const MAX_SERVE_ANGLE := 0.5

var config: RallyConfig
## Centre height of each paddle, indexed by LEFT and RIGHT.
var paddle_y: Array[float] = [0.0, 0.0]
var balls: Array[RallyBall] = []
## Points of each side, indexed by LEFT and RIGHT.
var score: Array[int] = [0, 0]
## The side the next serve travels toward. Serves alternate.
var serve_toward: int = RIGHT
## LEFT or RIGHT once a side has won, else -1.
var winner: int = -1

var _rng: SeededRng


func _init(cfg: RallyConfig, seed_value: int) -> void:
	config = cfg
	_rng = SeededRng.new(seed_value).fork("serve")
	paddle_y[LEFT] = cfg.field_size.y / 2.0
	paddle_y[RIGHT] = cfg.field_size.y / 2.0
	var ball := RallyBall.new()
	balls.append(ball)
	_park(ball)


## Put a ball back in the middle, moving toward `serve_toward`. The serve
## after it goes the other way.
func serve(ball: RallyBall) -> void:
	var angle := _rng.randf_range(-MAX_SERVE_ANGLE, MAX_SERVE_ANGLE)
	var dir := 1.0 if serve_toward == RIGHT else -1.0
	ball.pos = config.field_size / 2.0
	ball.vel = Vector2(dir * cos(angle), sin(angle)) * config.ball_speed
	ball.hits = 0
	serve_toward = LEFT if serve_toward == RIGHT else RIGHT


## Hold a ball in the middle for `serve_delay` seconds before its serve, or
## serve it at once when there is no delay.
func _park(ball: RallyBall) -> void:
	if config.serve_delay <= 0.0:
		serve(ball)
		return
	# The ball waits in the middle. _move_ball serves it when the pause is over.
	ball.pos = config.field_size / 2.0
	ball.vel = Vector2.ZERO
	ball.hits = 0
	ball.hold = config.serve_delay


## The x of a paddle's centre line.
func paddle_x(side: int) -> float:
	return config.paddle_margin if side == LEFT else config.field_size.x - config.paddle_margin


## Advance the match by `dt` seconds. A move is -1.0 (up) to 1.0 (down).
func step(dt: float, left_move: float, right_move: float) -> void:
	if winner != -1:
		return
	_move_paddle(LEFT, left_move, dt)
	_move_paddle(RIGHT, right_move, dt)
	for ball: RallyBall in balls:
		_move_ball(ball, dt)
		if winner != -1:
			return


func _move_paddle(side: int, move: float, dt: float) -> void:
	var half := config.paddle_height / 2.0
	var y := paddle_y[side] + clampf(move, -1.0, 1.0) * config.paddle_speed * dt
	paddle_y[side] = clampf(y, half, config.field_size.y - half)


func _move_ball(ball: RallyBall, dt: float) -> void:
	if ball.hold > 0.0:
		ball.hold -= dt
		if ball.hold <= 0.0:
			ball.hold = 0.0
			serve(ball)
		return
	var before_x := ball.pos.x
	var half := config.ball_size / 2.0
	ball.pos += ball.vel * dt
	if ball.pos.y < half:
		ball.pos.y = half
		ball.vel.y = absf(ball.vel.y)
	elif ball.pos.y > config.field_size.y - half:
		ball.pos.y = config.field_size.y - half
		ball.vel.y = -absf(ball.vel.y)
	_bounce_off_paddle(ball, LEFT, before_x)
	_bounce_off_paddle(ball, RIGHT, before_x)
	if ball.pos.x < 0.0:
		_point(RIGHT, ball)
	elif ball.pos.x > config.field_size.x:
		_point(LEFT, ball)


## A ball is hit when its leading edge crosses the paddle's face during this
## step, within the paddle's reach. Where it lands on the paddle sets the angle
## it leaves at; its speed does not change.
func _bounce_off_paddle(ball: RallyBall, side: int, before_x: float) -> void:
	var half := config.ball_size / 2.0
	var away := 1.0 if side == LEFT else -1.0
	var face := paddle_x(side) + away * config.paddle_width / 2.0
	var edge_before := before_x - away * half
	var edge_now := ball.pos.x - away * half
	if (edge_before - face) * away < 0.0 or (edge_now - face) * away >= 0.0:
		return
	var reach := config.paddle_height / 2.0 + half
	var offset := ball.pos.y - paddle_y[side]
	if absf(offset) > reach:
		return
	var angle := clampf(offset / reach, -1.0, 1.0) * MAX_BOUNCE_ANGLE
	var speed := ball.vel.length()
	ball.vel = Vector2(away * cos(angle), sin(angle)) * speed
	ball.pos.x = face + away * half
	ball.hits += 1


func _point(side: int, ball: RallyBall) -> void:
	score[side] += 1
	if score[side] >= config.win_score:
		winner = side
		for b: RallyBall in balls:
			b.vel = Vector2.ZERO
		return
	_park(ball)
