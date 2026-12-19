extends Node2D
## Paddle Rally's one screen. It only presents: every rule is in RallySim.
##
## The node is scaled so the field fills the window, which means children and
## drawing both work in field pixels.

const FIELD_COLOR := Color("16324f")
const LINE_COLOR := Color("2a628f")
const BALL_COLOR := Color("ffb703")
const PADDLE_TEXTURE := preload("res://assets/paddle.png")

var config := RallyConfig.new()
var sim: RallySim
var left_policy: PaddlePolicy
var right_policy: PaddlePolicy

var _score_label: Label
var _paddles: Array[Sprite2D] = []


func _ready() -> void:
	_add_key_action(&"left_up", KEY_W)
	_add_key_action(&"left_down", KEY_S)
	sim = RallySim.new(config, int(Time.get_unix_time_from_system()))
	left_policy = InputPolicy.new(&"left_up", &"left_down")
	right_policy = TrackBallPolicy.new()
	_score_label = Label.new()
	_score_label.name = "Score"
	_score_label.position = Vector2(0.0, 8.0)
	_score_label.size = Vector2(config.field_size.x, 40.0)
	_score_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_score_label.add_theme_font_size_override("font_size", 28)
	add_child(_score_label)
	_paddles = [_add_paddle("LeftPaddle"), _add_paddle("RightPaddle")]
	_place_paddles()
	_fit_to_window()
	get_viewport().size_changed.connect(_fit_to_window)


func _process(delta: float) -> void:
	sim.step(delta, left_policy.move(sim, RallySim.LEFT), right_policy.move(sim, RallySim.RIGHT))
	_score_label.text = _score_text()
	_place_paddles()
	queue_redraw()


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, config.field_size), FIELD_COLOR)
	var mid := config.field_size.x / 2.0
	draw_line(Vector2(mid, 0.0), Vector2(mid, config.field_size.y), LINE_COLOR, 2.0)
	for ball: RallyBall in sim.balls:
		draw_circle(ball.pos, config.ball_size / 2.0, BALL_COLOR)


func _add_paddle(node_name: String) -> Sprite2D:
	var sprite := Sprite2D.new()
	sprite.name = node_name
	sprite.texture = PADDLE_TEXTURE
	add_child(sprite)
	return sprite


## Centre each sprite on its paddle and scale it to the paddle's size, which
## a tunable can change during a match.
func _place_paddles() -> void:
	var image_size := PADDLE_TEXTURE.get_size()
	for side: int in [RallySim.LEFT, RallySim.RIGHT]:
		var sprite := _paddles[side]
		sprite.position = Vector2(sim.paddle_x(side), sim.paddle_y[side])
		sprite.scale = Vector2(config.paddle_width / image_size.x, config.paddle_height / image_size.y)


func _score_text() -> String:
	var points := "%d : %d" % [sim.score[RallySim.LEFT], sim.score[RallySim.RIGHT]]
	if sim.winner == RallySim.LEFT:
		return "You win   " + points
	if sim.winner == RallySim.RIGHT:
		return "The opponent wins   " + points
	return points


func _fit_to_window() -> void:
	var view := get_viewport_rect().size
	var fit := minf(view.x / config.field_size.x, view.y / config.field_size.y)
	scale = Vector2(fit, fit)
	position = (view - config.field_size * fit) / 2.0


## Actions are added here, not in project.godot, so the keys are in one
## readable place. Gameplay code only ever names the action.
func _add_key_action(action: StringName, key: Key) -> void:
	if InputMap.has_action(action):
		return
	InputMap.add_action(action)
	var event := InputEventKey.new()
	event.physical_keycode = key
	InputMap.action_add_event(action, event)
