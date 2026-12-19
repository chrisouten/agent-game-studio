"""Run every tests/test_*.py. Exit 1 if any fails."""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
failed = [t.name for t in sorted(here.glob("test_*.py"))
          if subprocess.run([sys.executable, str(t)], cwd=str(here.parent)).returncode != 0]
print("FAILED: " + ", ".join(failed) if failed else "TEST SUITE PASSED")
sys.exit(1 if failed else 0)
