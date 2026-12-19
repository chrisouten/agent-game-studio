#!/usr/bin/env python3
"""Run every test file with a per-file timeout.

Discovers tests/test_*.py (no list to keep in sync) and runs each one in its
own Python process with unittest, so one file that hangs or crashes cannot
take the others with it. A file FAILS if it exits non-zero, exceeds its
timeout, runs no tests at all, or skips a test (a skipped test checks nothing,
so it is treated like a weakened one).

Usage:  py -3 tools/test_runner.py [name ...] [--timeout 300] [-v]
        name is a file's name without .py, e.g. test_smoke
Exit code 0 only if every file passed. Standard library only.
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
RAN_RE = re.compile(r"^Ran (\d+) tests? in", re.MULTILINE)
SKIPPED_RE = re.compile(r"skipped=(\d+)")


def kill_tree(proc):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, creationflags=NO_WINDOW)
    else:
        proc.kill()


def run(name, timeout, verbose):
    """Returns (exit_code, combined output). exit_code is None on timeout."""
    cmd = [sys.executable, "-m", "unittest"] + (["-v"] if verbose else []) + [f"tests.{name}"]
    proc = subprocess.Popen(cmd, cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        out, _ = proc.communicate()
        return None, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", help="run only these files (e.g. test_smoke)")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per file")
    ap.add_argument("-v", "--verbose", action="store_true", help="print passing output too")
    args = ap.parse_args()

    # Test output can hold any character; a cp1252 console must not turn that
    # into a UnicodeEncodeError that hides the report.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    files = sorted(REPO.glob("tests/test_*.py"))
    if args.names:
        wanted = {n[:-3] if n.endswith(".py") else n for n in args.names}
        files = [f for f in files if f.stem in wanted]
        missing = wanted - {f.stem for f in files}
        if missing:
            print(f"No such test file(s): {', '.join(sorted(missing))}")
            return 1
    if not files:
        print("No test files found (tests/test_*.py).")
        return 1

    failed = []
    total = 0
    for f in files:
        t0 = time.monotonic()
        rc, out = run(f.stem, args.timeout, args.verbose)
        secs = time.monotonic() - t0
        ran = RAN_RE.search(out)
        count = int(ran.group(1)) if ran else 0
        skipped = SKIPPED_RE.search(out.strip().splitlines()[-1]) if out.strip() else None
        if rc is None:
            verdict = f"TIMED OUT after {args.timeout}s"
        elif ran and count == 0:
            verdict = "ran no tests"  # newer Pythons also exit 5 for this
        elif rc != 0:
            verdict = f"exited {rc}"
        elif count == 0:
            verdict = "ran no tests"
        elif skipped:
            verdict = f"skipped {skipped.group(1)} test(s)"
        else:
            verdict = ""
        print(f"\n---- {f.stem} ({secs:.1f}s) ----")
        if verdict:
            failed.append(f.stem)
            print(out.rstrip())
            print(f"[FAIL] {f.stem}: {verdict}")
        else:
            total += count
            if args.verbose:
                print(out.rstrip())
            print(f"[ ok ] {f.stem}: {count} test(s)")

    print("\n" + "=" * 64)
    if failed:
        print(f"  TEST SUITE FAILED -- {len(failed)} of {len(files)}: {' '.join(failed)}")
    else:
        print(f"  TEST SUITE PASSED -- {len(files)} file(s), {total} test(s)")
    print("=" * 64)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
