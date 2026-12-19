extends Node
## Screenshot tool for agents, who can't see the game window.
##
##   run.cmd shot [scene] [out.png] [frames]
##   e.g. run.cmd shot res://scenes/Main.tscn captures/main.png 60
##
## Opens a real window (rendering does not happen under --headless), runs the
## scene for `frames` frames, saves the viewport as PNG and quits. A relative
## `out` is resolved against the project folder. Prints "CAPTURED: <path>".
##
## A scene can customise what is captured by implementing
## `func capture_setup(args: Dictionary) -> void` (e.g. to position a camera or
## open a menu); extra `--key value` user args are passed through in `args`.
##
## `--size 1920x1080` renders at that window size; the default is the
## project's window.

func _ready() -> void:
	var args := _parse(OS.get_cmdline_user_args())
	var scene_path: String = args.get("scene", "")
	if scene_path.is_empty():
		scene_path = "res://scenes/Main.tscn"
	var out: String = args.get("out", "")
	if out.is_empty():
		out = "captures/%s.png" % scene_path.get_file().get_basename()
	var frames := int(args.get("frames", "0"))
	if frames <= 0:
		frames = 30
	if DisplayServer.get_name() == "headless":
		printerr("capture needs a real window; do not pass --headless")
		get_tree().quit(2)
		return
	var size_arg := str(args.get("size", ""))
	if size_arg.contains("x"):
		var wh := size_arg.split("x")
		get_window().size = Vector2i(int(wh[0]), int(wh[1]))
	var packed: PackedScene = load(scene_path)
	if packed == null:
		printerr("capture: could not load %s" % scene_path)
		get_tree().quit(1)
		return
	var inst := packed.instantiate()
	add_child(inst)
	if inst.has_method("capture_setup"):
		inst.capture_setup(args)
	for i in frames:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw

	var path := out
	if not (path.begins_with("res://") or path.begins_with("user://") or path.is_absolute_path()):
		path = ProjectSettings.globalize_path("res://").path_join(path)
	path = ProjectSettings.globalize_path(path)
	DirAccess.make_dir_recursive_absolute(path.get_base_dir())
	var img := get_viewport().get_texture().get_image()
	var err := img.save_png(path)
	if err != OK:
		printerr("capture: save_png failed (%d) for %s" % [err, path])
		get_tree().quit(1)
		return
	print("CAPTURED: %s" % path)
	get_tree().quit(0)

func _parse(raw: PackedStringArray) -> Dictionary:
	var d := {}
	var i := 0
	while i < raw.size():
		var a := raw[i]
		if a.begins_with("--"):
			var key := a.substr(2)
			var val := ""
			if i + 1 < raw.size() and not raw[i + 1].begins_with("--"):
				val = raw[i + 1]
				i += 1
			d[key] = val
		i += 1
	return d
