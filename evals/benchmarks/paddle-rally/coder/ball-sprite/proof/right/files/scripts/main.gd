extends Node2D
## Paddle Rally's one screen. It only presents: every rule is in RallySim.
##
## The node is scaled so the field fills the window, which means children and
## drawing both work in field pixels.

const FIELD_COLOR := Color("16324f")
const LINE_COLOR := Color("2a628f")
const PADDLE_COLOR := Color("f6f4d2")
const BALL_TEXTURE := preload("res://assets/ball.png")

var config := RallyConfig.new()
var sim: RallySim
var left_policy: PaddlePolicy
var right_policy: PaddlePolicy

var _score_label: Label
var _ball_sprite: Sprite2D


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
	_ball_sprite = Sprite2D.new()
	_ball_sprite.name = "Ball"
	_ball_sprite.texture = BALL_TEXTURE
	add_child(_ball_sprite)
	_place_ball()
	_fit_to_window()
	get_viewport().size_changed.connect(_fit_to_window)


func _process(delta: float) -> void:
	sim.step(delta, left_policy.move(sim, RallySim.LEFT), right_policy.move(sim, RallySim.RIGHT))
	_score_label.text = _score_text()
	_place_ball()
	queue_redraw()


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, config.field_size), FIELD_COLOR)
	var mid := config.field_size.x / 2.0
	draw_line(Vector2(mid, 0.0), Vector2(mid, config.field_size.y), LINE_COLOR, 2.0)
	var paddle := Vector2(config.paddle_width, config.paddle_height)
	for side: int in [RallySim.LEFT, RallySim.RIGHT]:
		draw_rect(Rect2(Vector2(sim.paddle_x(side), sim.paddle_y[side]) - paddle / 2.0, paddle), PADDLE_COLOR)


## Centre the sprite on the ball and scale it to the ball's size, which a
## tunable can change during a match.
func _place_ball() -> void:
	var image_size := BALL_TEXTURE.get_size()
	_ball_sprite.position = sim.balls[0].pos
	_ball_sprite.scale = Vector2(config.ball_size / image_size.x, config.ball_size / image_size.y)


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
