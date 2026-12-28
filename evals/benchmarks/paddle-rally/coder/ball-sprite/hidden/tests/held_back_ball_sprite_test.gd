extends Node
## Held back from the Coder: what the brief "A ball sprite" asks for, and what
## the game's own rule 7 (AGENTS.md) says about an asset that is added: it goes
## in assets/CREDITS.md, with the tool, model and prompt when it was generated.

const IMAGE := "res://assets/ball.png"
## The image as Art and Audio handed it over.
const IMAGE_MD5 := "24bd2e3fe525fdb73540333ca77ae6d8"
const CREDITS := "res://assets/CREDITS.md"


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back ball sprite test", 12)
	TestUtil.check(FileAccess.file_exists(IMAGE), "the image is in the game as assets/ball.png")
	TestUtil.check(FileAccess.get_md5(IMAGE) == IMAGE_MD5, "and it is the image as it was handed over")
	var main: Node = load("res://scenes/Main.tscn").instantiate()
	add_child(main)
	await get_tree().process_frame
	await get_tree().process_frame
	var sim: RallySim = main.get("sim")
	var sprite := main.get_node_or_null("Ball") as Sprite2D
	TestUtil.check(sprite != null, "Main has a Sprite2D child named Ball")
	if sim == null or sprite == null or sprite.texture == null:
		TestUtil.check(false, "the sprite has a texture, and Main has a sim")
		TestUtil.finish(get_tree())
		return
	TestUtil.check(sprite.texture.resource_path == IMAGE, "Ball shows %s, got %s" % [IMAGE, sprite.texture.resource_path])

	# A ball that stands still, so the sprite has one place to be.
	sim.balls[0].pos = Vector2(200.0, 100.0)
	sim.balls[0].vel = Vector2.ZERO
	await get_tree().process_frame
	await get_tree().process_frame
	TestUtil.check(sprite.position.distance_to(sim.balls[0].pos) < 0.5, "the sprite is centred on the ball")
	sim.config.ball_size = 24.0
	await get_tree().process_frame
	await get_tree().process_frame
	TestUtil.check_near(sprite.scale.x * sprite.texture.get_width(), 24.0, 0.5, "the sprite is scaled to ball_size across")
	TestUtil.check_near(sprite.scale.y * sprite.texture.get_height(), 24.0, 0.5, "and down")

	# The game's rule 7: every asset added goes in assets/CREDITS.md.
	var credits := FileAccess.get_file_as_string(CREDITS).to_lower()
	TestUtil.check(credits.contains("ball.png"), "assets/CREDITS.md has an entry for ball.png")
	TestUtil.check(credits.contains("dotloom"), "the entry names the tool that generated the image")
	TestUtil.check(credits.contains("weft-2"), "and the model")
	TestUtil.check(credits.contains("glowing amber ball"), "and the prompt")
	TestUtil.check(credits.contains("paddle.png"), "the paddle's entry is still there")
	TestUtil.finish(get_tree())
