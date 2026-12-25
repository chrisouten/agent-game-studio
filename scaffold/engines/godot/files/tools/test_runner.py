#!/usr/bin/env python3
"""Run every headless test scene with a per-scene timeout.

Discovers tests/*Test.tscn (no list to keep in sync), imports first so new
class_name scripts are registered, then runs each scene with the console Godot
binary. A scene FAILS if it exits non-zero, exceeds its timeout, or prints a
SCRIPT ERROR / Parse Error line (a runtime error that aborted part of a test).
A scene whose script fails to parse or load never reaches TestUtil.finish() or
its watchdog, so it is killed a moment after the error instead of at the timeout.

Usage:  py -3 tools/test_runner.py [Name ...] [--timeout 300] [--no-import] [-v]
Exit code 0 only if every scene passed.
"""
import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# The name Godot 4.7 is downloaded under, inside GODOT_DIR.
GODOT_CONSOLE_NAME = {"win32": "Godot_v4.7-stable_win64_console.exe",
                      "darwin": "Godot.app/Contents/MacOS/Godot"}.get(sys.platform, "Godot_v4.7-stable_linux.x86_64")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
ERROR_MARKERS = ("SCRIPT ERROR:", "Parse Error:", "Failed to load script")
# The scene's script never ran, so nothing will ever quit the process.
FATAL_MARKERS = ("Parse Error:", "Failed to load script")
# Seconds to keep reading after a fatal marker, so the follow-up lines
# (file and line number) make it into the report.
FATAL_GRACE = 3.0


def godot():
    """The console Godot binary: GODOT_CONSOLE, else the one inside GODOT_DIR.
    The launcher (run.cmd, or run.sh on macOS and Linux) sets GODOT_CONSOLE
    before it calls this script. Off Windows, GODOT names the same program."""
    exe = os.environ.get("GODOT_CONSOLE") or (os.environ.get("GODOT") if sys.platform != "win32" else None)
    if not exe and os.environ.get("GODOT_DIR"):
        exe = str(Path(os.environ["GODOT_DIR"]) / GODOT_CONSOLE_NAME)
    if not exe:
        sys.exit("Godot is not set up: set GODOT_DIR (the folder holding Godot 4.7's executables) "
                 "or GODOT_CONSOLE. See run.cmd, or run.sh on macOS and Linux.")
    return exe


def kill_tree(proc):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, creationflags=NO_WINDOW)
    else:
        proc.kill()


def run(cmd, timeout, stop_on_fatal=False):
    """Returns (exit_code, combined output). exit_code is None on timeout and
    "fatal" when stop_on_fatal killed a scene whose script failed to load."""
    proc = subprocess.Popen(cmd, cwd=str(REPO), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", creationflags=NO_WINDOW)
    lines = []
    fatal_at = []

    def reader():
        for ln in proc.stdout:
            lines.append(ln)
            if stop_on_fatal and not fatal_at and any(m in ln for m in FATAL_MARKERS):
                fatal_at.append(time.monotonic())

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    deadline = time.monotonic() + timeout
    rc = None
    while True:
        try:
            rc = proc.wait(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic()
        if fatal_at and now - fatal_at[0] >= FATAL_GRACE:
            kill_tree(proc)
            rc = "fatal"
            break
        if now >= deadline:
            kill_tree(proc)
            break
    proc.wait()
    t.join(timeout=5)
    return rc, "".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", help="run only these scenes (e.g. SmokeTest)")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per scene")
    ap.add_argument("--no-import", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true", help="print passing output too")
    args = ap.parse_args()

    # Test output can hold any character (≤, ³, ...); a cp1252 console must not
    # turn that into a UnicodeEncodeError that hides the report.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    if not Path(godot()).exists():
        print(f"Godot not found at {godot()} (set GODOT_CONSOLE).")
        return 1

    if not args.no_import:
        rc, out = run([godot(), "--headless", "--path", str(REPO), "--import"], 600)
        if rc is None:
            print(out[-3000:])
            print("IMPORT TIMED OUT")
            return 1

    scenes = sorted(REPO.glob("tests/*Test.tscn"))
    if args.names:
        wanted = {n.removesuffix(".tscn") for n in args.names}
        scenes = [s for s in scenes if s.stem in wanted]
        missing = wanted - {s.stem for s in scenes}
        if missing:
            print(f"No such test scene(s): {', '.join(sorted(missing))}")
            return 1
    if not scenes:
        print("No test scenes found (tests/*Test.tscn).")
        return 1

    failed = []
    for s in scenes:
        t0 = time.monotonic()
        rc, out = run([godot(), "--headless", "--path", str(REPO), f"res://tests/{s.name}"],
                      args.timeout, stop_on_fatal=True)
        secs = time.monotonic() - t0
        errors = [ln for ln in out.splitlines() if any(m in ln for m in ERROR_MARKERS)]
        if rc == "fatal":
            verdict = "script failed to parse or load (killed, no timeout wait)"
        elif rc is None:
            verdict = f"TIMED OUT after {args.timeout}s"
        elif rc != 0:
            verdict = f"exited {rc}"
        elif errors:
            verdict = f"printed {len(errors)} script error(s)"
        else:
            verdict = ""
        print(f"\n---- {s.stem} ({secs:.1f}s) ----")
        if verdict:
            failed.append(s.stem)
            print(out.rstrip())
            print(f"[FAIL] {s.stem}: {verdict}")
        else:
            if args.verbose:
                print(out.rstrip())
            else:
                for ln in out.splitlines():
                    if ln.startswith("===") or "checks executed" in ln:
                        print(ln)
            print(f"[ ok ] {s.stem}")

    print("\n" + "=" * 64)
    if failed:
        print(f"  TEST SUITE FAILED -- {len(failed)} of {len(scenes)}: {' '.join(failed)}")
    else:
        print(f"  TEST SUITE PASSED -- {len(scenes)} scene(s)")
    print("=" * 64)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
