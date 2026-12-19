extends Control
## Placeholder main scene from the studio scaffold. The first tasks replace it.

func _ready() -> void:
	var label := Label.new()
	label.text = "{{GAME_NAME}}\nScaffold build. Nothing to play yet."
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	label.set_anchors_preset(Control.PRESET_FULL_RECT)
	label.add_theme_font_size_override("font_size", 48)
	add_child(label)
