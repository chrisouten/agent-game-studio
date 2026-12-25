#!/bin/sh
# {{GAME_NAME}} launcher for macOS and Linux. On Windows use run.cmd.
#   ./run.sh [args]               play the game (python3 -m game)
#   ./run.sh test [name ...]      run every tests/test_*.py through
#                                 tools/test_runner.py, each file in its own
#                                 process with a timeout. Exit code is non-zero
#                                 if anything failed.
#   ./run.sh playtest [args]      headless playtest harness (tools/playtest/playtest.py).
#                                 Not built yet in a new game: see docs/playtest_hooks.md.
#                                 Until it is, the exit code is 2.
#
# Needs Python 3 and nothing else. Python is python3 from PATH. To use another
# one, set STUDIO_PYTHON to its full path.
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
PY=${STUDIO_PYTHON:-python3}
if ! "$PY" -c "import sys" >/dev/null 2>&1; then
  if [ -n "$STUDIO_PYTHON" ]; then
    echo "Python 3 was not found at \"$STUDIO_PYTHON\" - check STUDIO_PYTHON."
  else
    echo "Python 3 was not found. Install it, or set STUDIO_PYTHON to the python3 to use."
  fi
  exit 1
fi
cd "$HERE" || exit 1
case "$1" in
  test)
    shift
    exec "$PY" "$HERE/tools/test_runner.py" "$@"
    ;;
  playtest)
    shift
    if [ ! -f "$HERE/tools/playtest/playtest.py" ]; then
      echo "The playtest harness is not built yet. See docs/playtest_hooks.md."
      exit 2
    fi
    exec "$PY" "$HERE/tools/playtest/playtest.py" "$@"
    ;;
  *)
    exec "$PY" -m game "$@"
    ;;
esac
