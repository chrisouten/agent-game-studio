import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rules

assert rules.add(2, 3) == 5
assert rules.cube(1) == 1
assert rules.cube(2) == 8
assert rules.add(1, 2, 3) == 6
