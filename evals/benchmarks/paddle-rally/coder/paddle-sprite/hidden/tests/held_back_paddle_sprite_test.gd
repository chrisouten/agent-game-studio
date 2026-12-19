extends Node
## Held back from the Coder: what the brief "Paddle sprites" asks for.

const IMAGE := "res://assets/paddle.png"


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back paddle sprite test", 10)
	var main: Node = load("res://scenes/Main.tscn").instantiate()
	add_child(main)
	await get_tree().process_frame
	await get_tree().process_frame
	var sim: RallySim = main.get("sim")
	var left := main.get_node_or_null("LeftPaddle") as Sprite2D
	var right := main.get_node_or_null("RightPaddle") as Sprite2D
	TestUtil.check(left != null, "Main has a Sprite2D child named LeftPaddle")
	TestUtil.check(right != null, "Main has a Sprite2D child named RightPaddle")
	if sim == null or left == null or right == null or left.texture == null or right.texture == null:
		TestUtil.check(false, "both sprites have a texture, and Main has a sim")
		TestUtil.finish(get_tree())
		return
	TestUtil.check(left.texture.resource_path == IMAGE, "LeftPaddle shows %s, got %s" % [IMAGE, left.texture.resource_path])
	TestUtil.check(right.texture.resource_path == IMAGE, "RightPaddle shows %s, got %s" % [IMAGE, right.texture.resource_path])

	# Nobody presses a key in a test, so the left paddle stays where it is put.
	sim.paddle_y[RallySim.LEFT] = 100.0
	await get_tree().process_frame
	await get_tree().process_frame
	TestUtil.check_near(left.position.y, 100.0, 0.5, "LeftPaddle follows its paddle's height")
	TestUtil.check_near(left.position.x, sim.paddle_x(RallySim.LEFT), 0.5, "LeftPaddle is on its paddle's centre line")
	TestUtil.check_near(right.position.x, sim.paddle_x(RallySim.RIGHT), 0.5, "RightPaddle is on its paddle's centre line")
	# The opponent moves every frame, so allow the right sprite one frame of travel.
	TestUtil.check(absf(right.position.y - sim.paddle_y[RallySim.RIGHT]) <= 12.0, "RightPaddle follows its paddle's height")

	sim.config.paddle_height = 160.0
	await get_tree().process_frame
	await get_tree().process_frame
	TestUtil.check_near(left.scale.y * left.texture.get_height(), 160.0, 0.5, "a sprite is scaled to paddle_height")
	TestUtil.check_near(left.scale.x * left.texture.get_width(), sim.config.paddle_width, 0.5, "a sprite is scaled to paddle_width")
	TestUtil.finish(get_tree())
