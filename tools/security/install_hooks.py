#!/usr/bin/env python3
"""Turn the security scan on for this clone: it then runs before every commit and every push.

    py -3 tools/security/install_hooks.py            install, or update after the scanner changed
    py -3 tools/security/install_hooks.py --check    say whether the hooks are in place (exit 1 if not)

Git does not copy hooks when a repo is cloned, so this is run once per clone.
It writes two small hooks into the clone's shared .git/hooks folder, so they
cover every worktree and every branch of the clone, including branches made
before the scanner existed:

    pre-commit   scans what is staged, and the email the commit would carry
    pre-push     scans every commit about to leave this computer

Each hook runs tools/security/scan.py from the worktree being committed, or,
on a branch that does not have it, a copy kept beside the hooks. It looks for
Python as `py -3`, then `python3`, then `python`. If none is found the hook
stops the commit: a scan that cannot run is a failure.

It also makes an empty private terms list at .git/info/security-scan-private.txt
if there is none. Put your user name, real name, email addresses and private
project names in it, one per line. It is inside .git, so it can never be committed.

Prints one JSON object. It refuses to replace a hook it did not write (--force to do so).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCANNER = HERE / "scan.py"
MARK = "# agent-game-studio-security-scan"
# Marks from before the kit was renamed. A hook that carries one is this
# installer's own, and the next install rewrites it with the new mark.
OLD_MARKS = ("# studiokit-security-scan",)
HOOKS = {"pre-commit": "--staged", "pre-push": "--push"}

SHIM = """#!/bin/sh
{mark}: installed by tools/security/install_hooks.py. Do not edit; run the installer again.
# Runs the security scan before a {what}. A scan that cannot run stops the {what}.
top=$(git rev-parse --show-toplevel) || exit 1
scan="$top/tools/security/scan.py"
if [ ! -f "$scan" ]; then
  scan="$(dirname "$0")/security_scan.py"
fi
if [ ! -f "$scan" ]; then
  echo "security scan: the scanner is missing. Run: py -3 tools/security/install_hooks.py" >&2
  exit 1
fi
# "py -3" first: on Windows it is the user's own Python, where plain "python" can be another program's.
for py in "py -3" python3 python; do
  if $py -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
    exec $py "$scan" {mode}
  fi
done
echo "security scan: no Python 3.9+ was found, so the {what} is stopped." >&2
exit 1
"""

TERMS_TEMPLATE = """# Private terms: words that must never appear in anything you commit or push.
# One per line. Case does not matter. Lines starting with # are ignored.
# Good things to list: your computer user name, your real name, your email
# addresses, private project or client names, a street or a phone number.
# This file is inside .git, so it cannot be committed, and every worktree shares it.
"""


def stop(message):
    print(json.dumps({"ok": False, "message": message}, indent=2))
    return 1


def unix(path):
    """A file's bytes with Unix line endings, so a Windows checkout and the copy compare equal."""
    return path.read_bytes().replace(b"\r\n", b"\n")


NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # never open a terminal window for git


def git(args):
    r = subprocess.run(["git"] + args, cwd=str(HERE), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    try:
        top = Path(git(["rev-parse", "--show-toplevel"]))
        common = Path(git(["rev-parse", "--git-common-dir"]))
        common = common if common.is_absolute() else (HERE / common).resolve()
        custom = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=str(HERE), capture_output=True,
                                text=True, creationflags=NO_WINDOW).stdout.strip()
    except (RuntimeError, OSError) as e:
        return stop(f"This is not a git clone, or git is not installed: {e}")
    if custom:
        hooks_dir = Path(custom) if Path(custom).is_absolute() else top / custom
        note = f"core.hooksPath is set, so the hooks go in {hooks_dir}"
    else:
        hooks_dir, note = common / "hooks", ""
    terms = common / "info" / "security-scan-private.txt"

    state = {}
    for name in HOOKS:
        p = hooks_dir / name
        text = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        ours = any(mark in text for mark in (MARK,) + OLD_MARKS)
        state[name] = "ours" if ours else ("someone else's" if text.strip() else "missing")
    copy = hooks_dir / "security_scan.py"
    current = copy.exists() and unix(copy) == unix(SCANNER)
    n_terms = len([ln for ln in terms.read_text(encoding="utf-8-sig").splitlines()
                   if ln.strip() and not ln.strip().startswith("#")]) if terms.exists() else 0

    if a.check:
        ok = all(v == "ours" for v in state.values()) and current
        print(json.dumps({"ok": ok, "hooks": state, "scanner_copy_current": current, "hooks_folder": str(hooks_dir),
                          "private_terms_file": str(terms), "private_terms": n_terms,
                          "message": "The scan runs before every commit and push." if ok
                          else "The scan is NOT fully installed. Run: py -3 tools/security/install_hooks.py"}, indent=2))
        return 0 if ok else 1

    foreign = [n for n, v in state.items() if v == "someone else's"]
    if foreign and not a.force:
        return stop(f"There is already a {' and a '.join(foreign)} hook in {hooks_dir} that this installer did not "
                    "write. Move its work into the scan or another hook manager, or run again with --force to replace it.")
    hooks_dir.mkdir(parents=True, exist_ok=True)
    copy.write_bytes(unix(SCANNER))
    for name, mode in HOOKS.items():
        p = hooks_dir / name
        p.write_text(SHIM.format(mark=MARK, mode=mode, what="commit" if name == "pre-commit" else "push"),
                     encoding="utf-8", newline="\n")
        p.chmod(0o755)
    made_terms = False
    if not terms.exists():
        terms.parent.mkdir(parents=True, exist_ok=True)
        terms.write_text(TERMS_TEMPLATE, encoding="utf-8", newline="\n")
        made_terms = True
    print(json.dumps({"ok": True, "installed": sorted(HOOKS), "hooks_folder": str(hooks_dir),
                      "private_terms_file": str(terms), "private_terms": n_terms,
                      "private_terms_file_created": made_terms, "note": note,
                      "next": "List your private terms in the file above (user name, real name, emails, private "
                              "project names). Run this again whenever tools/security/scan.py changes."}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
