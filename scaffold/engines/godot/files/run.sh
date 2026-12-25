#!/bin/sh
# The game's launcher for macOS and Linux. On Windows use run.cmd.
#   ./run.sh                      play the game
#   ./run.sh editor               open the Godot editor
#   ./run.sh import               headless asset import (after adding assets
#                                 or new class_name scripts)
#   ./run.sh test [Name ...]      run every tests/*Test.tscn headless through
#                                 tools/test_runner.py (imports first, per-scene
#                                 timeout, fails on SCRIPT ERROR). Exit code is
#                                 non-zero if anything failed.
#   ./run.sh shot [scene] [out.png] [frames]
#                                 render a scene in a real window and save a PNG
#                                 (default scene Main, default out captures/<scene>.png).
#                                 Extra --key value args go to the scene's capture_setup.
#   ./run.sh playtest [args]      headless playtest harness (tools/playtest/Playtest.tscn).
#                                 Not built yet in a new game: see docs/playtest_hooks.md.
#                                 Until it is, the exit code is 2.
#   ./run.sh res://path.tscn      run a specific scene
#
# Godot 4.7 is found through environment variables, so no path to one computer
# is kept in the repo. Set GODOT to the Godot 4.7 program itself, or set
# GODOT_DIR to the folder that holds it under the name it is downloaded with:
#   Linux   Godot_v4.7-stable_linux.x86_64
#   macOS   Godot.app
# Off Windows one program does both jobs, so GODOT_CONSOLE is the same file
# unless you set it.
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
if [ -z "$GODOT" ] && [ -n "$GODOT_CONSOLE" ]; then GODOT=$GODOT_CONSOLE; fi
if [ -z "$GODOT" ] && [ -n "$GODOT_DIR" ]; then
  case "$(uname -s)" in
    Darwin) GODOT="$GODOT_DIR/Godot.app/Contents/MacOS/Godot" ;;
    *)      GODOT="$GODOT_DIR/Godot_v4.7-stable_linux.x86_64" ;;
  esac
fi
if [ -z "$GODOT" ]; then
  echo "Godot is not set up. Set GODOT_DIR to the folder holding Godot 4.7, or GODOT to the program. See run.sh."
  exit 1
fi
GODOT_CONSOLE=${GODOT_CONSOLE:-$GODOT}
if [ ! -f "$GODOT_CONSOLE" ]; then
  echo "Godot not found at \"$GODOT_CONSOLE\" - check GODOT_DIR, or GODOT and GODOT_CONSOLE."
  exit 1
fi
if [ ! -x "$GODOT_CONSOLE" ]; then
  echo "\"$GODOT_CONSOLE\" is there but is not marked as a program. Run: chmod +x \"$GODOT_CONSOLE\""
  exit 1
fi
export GODOT GODOT_CONSOLE
PY=${STUDIO_PYTHON:-python3}
cd "$HERE" || exit 1

# Refresh Godot's import and class_name cache before playing. Merged task
# branches add new class_name scripts that a stale cache cannot see, which
# shows up as "Could not find type ..." parse errors. Takes a few seconds.
import_quiet() {
  echo "Importing..."
  "$GODOT_CONSOLE" --headless --path "$HERE" --import >/dev/null 2>&1
}

case "$1" in
  editor)
    exec "$GODOT" --path "$HERE" -e
    ;;
  import)
    exec "$GODOT_CONSOLE" --headless --path "$HERE" --import
    ;;
  test)
    shift
    exec "$PY" "$HERE/tools/test_runner.py" "$@"
    ;;
  playtest)
    shift
    if [ ! -f "$HERE/tools/playtest/Playtest.tscn" ]; then
      echo "The playtest harness is not built yet. See docs/playtest_hooks.md."
      exit 2
    fi
    import_quiet
    exec "$GODOT_CONSOLE" --headless --path "$HERE" res://tools/playtest/Playtest.tscn -- "$@"
    ;;
  shot)
    import_quiet
    scene=$2; out=$3; frames=$4
    if [ "$#" -gt 4 ]; then shift 4; else shift "$#"; fi
    exec "$GODOT_CONSOLE" --path "$HERE" res://tools/capture/Capture.tscn -- --scene "$scene" --out "$out" --frames "$frames" "$@"
    ;;
  "")
    import_quiet
    exec "$GODOT" --path "$HERE"
    ;;
  *)
    import_quiet
    exec "$GODOT" --path "$HERE" "$1"
    ;;
esac
