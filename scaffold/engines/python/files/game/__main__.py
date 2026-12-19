"""`python -m game` (what run.cmd starts)."""
import sys

from game.main import main

sys.exit(main(sys.argv[1:]))
