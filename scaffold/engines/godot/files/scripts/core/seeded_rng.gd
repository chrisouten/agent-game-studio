class_name SeededRng
extends RefCounted
## The one way game rules get randomness (AGENTS.md rule 2).
##
## Every random draw in the rules comes from a SeededRng made from the run's
## seed, never from the global randf()/randi(). Same seed and same decisions
## give the same run, which is what makes playtests reproducible and lets an
## AI player's run be replayed.
##
## `fork(label)` gives an independent stream for one subsystem, so adding a
## draw in one place does not shift the numbers everywhere else.

var _rng := RandomNumberGenerator.new()
var _seed: int

func _init(seed_value: int) -> void:
	_seed = seed_value
	_rng.seed = seed_value

func fork(label: String) -> SeededRng:
	return SeededRng.new(hash("%d/%s" % [_seed, label]))

func randi_range(from: int, to: int) -> int:
	return _rng.randi_range(from, to)

func randf() -> float:
	return _rng.randf()

func randf_range(from: float, to: float) -> float:
	return _rng.randf_range(from, to)

## A random element. The array must not be empty.
func pick(items: Array) -> Variant:
	return items[_rng.randi_range(0, items.size() - 1)]

## Fisher-Yates shuffle in place, from this stream (Array.shuffle() uses the
## global generator, so never call it in rules code).
func shuffle(items: Array) -> void:
	for i in range(items.size() - 1, 0, -1):
		var j := _rng.randi_range(0, i)
		var tmp: Variant = items[i]
		items[i] = items[j]
		items[j] = tmp
