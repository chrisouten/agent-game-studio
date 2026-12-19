class_name PaddlePolicy
extends RefCounted
## Who decides how a paddle moves (AGENTS.md rule 3). The player, the built-in
## opponent and a playtest bot are all policies, so the rules never read input.

## The move for `side` this step: -1.0 (up) to 1.0 (down).
func move(_sim: RallySim, _side: int) -> float:
	return 0.0
