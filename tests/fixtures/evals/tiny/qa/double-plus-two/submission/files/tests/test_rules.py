import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rules

assert rules.add(2, 3) == 5
assert rules.double(2) == 4
