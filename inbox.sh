#!/bin/sh
# Opens the designer's inbox on macOS and Linux: one page with the questions
# from every game made from this kit. Starts the small local server if it is
# not already running, and leaves it running after this terminal closes.
# On Windows use inbox.cmd.
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
PY=${STUDIO_PYTHON:-python3}
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3 was not found. Install it, or set STUDIO_PYTHON to the python3 to use."
  exit 1
fi
nohup "$PY" "$HERE/inbox/inbox_server.py" --open >/dev/null 2>&1 &
