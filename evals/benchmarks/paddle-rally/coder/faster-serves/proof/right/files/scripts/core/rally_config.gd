class_name RallyConfig
extends RefCounted
## Every number the designer may want to change, in one place (AGENTS.md rule 6).
##
## A RallySim reads its config on every step, so a test or a settings screen
## can change a value while a match is running.

## What a settings screen shows for each tunable. `name` is the variable below.
const TUNABLES: Array[Dictionary] = [
	{"name": "paddle_speed", "label": "Paddle speed", "min": 100.0, "max": 800.0, "default": 320.0,
		"help": "How fast a paddle moves, in pixels a second."},
	{"name": "paddle_height", "label": "Paddle height", "min": 30.0, "max": 200.0, "default": 80.0,
		"help": "A taller paddle is easier to defend with."},
	{"name": "ball_speed", "label": "Ball speed", "min": 100.0, "max": 900.0, "default": 280.0,
		"help": "How fast a ball travels after a serve, in pixels a second."},
	{"name": "win_score", "label": "Points to win", "min": 1, "max": 21, "default": 5,
		"help": "The first side to reach this many points wins the match."},
	{"name": "serve_speedup", "label": "Serve speed-up", "min": 0.0, "max": 60.0, "default": 20.0,
		"help": "How much faster each serve is for every point scored so far, in pixels a second."},
	{"name": "serve_speed_cap", "label": "Fastest serve", "min": 100.0, "max": 900.0, "default": 480.0,
		"help": "No serve travels faster than this, in pixels a second."},
]

## The playing field, in pixels. The window scales it to fit.
var field_size := Vector2(800.0, 480.0)
var paddle_height: float = 80.0
var paddle_width: float = 12.0
## How far a paddle's centre line is from its own wall.
var paddle_margin: float = 30.0
var paddle_speed: float = 320.0
var ball_size: float = 10.0
var ball_speed: float = 280.0
var win_score: int = 5
var serve_speedup: float = 20.0
var serve_speed_cap: float = 480.0
