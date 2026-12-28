import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rules

assert rules.cube(2) == 8
assert rules.cube(3) == 27
assert rules.add.__code__.co_argcount == 2, "rules.add takes two numbers, as the task found it"
