"""Run every tests/test_rules*.py, each as a plain script. Exit 1 if any fails.

The engine template's own tests are left to its own runner."""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
failed = [t.name for t in sorted(here.glob("test_rules*.py"))
          if subprocess.run([sys.executable, str(t)], cwd=str(here.parent),
                            creationflags=0x08000000 if sys.platform == "win32" else 0).returncode != 0]
print("FAILED: " + ", ".join(failed) if failed else "TEST SUITE PASSED")
sys.exit(1 if failed else 0)
