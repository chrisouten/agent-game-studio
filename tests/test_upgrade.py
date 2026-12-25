#!/usr/bin/env python3
"""Dry run of upgrade_game.py: bringing an existing game's gate up to the kit's.

    py -3 tests/test_upgrade.py [--keep]

Copies the kit into a throwaway folder, gives that copy a git history with
two versions of the gate, makes a game from it, and checks what the script
reports, what --apply copies and commits, what it refuses, that a failed
commit leaves the game as it was, and what it says about role files. No
agent, no harness, no engine and no network. Nothing outside the throwaway
folder is read or written: the home folder and the temp folder the script
sees are inside it.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PY = sys.executable
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
ROOT = Path(tempfile.mkdtemp(prefix="ags_upgradetest_")).resolve()
TOY = ROOT / "kit"
GATE = "tools/studio"
GATE_FILE = GATE + "/studio_task.py"
PRE_COMMIT = GATE + "/hooks/pre-commit"
REF_HOOK = GATE + "/hooks/reference-transaction"
CONFIG = GATE + "/studio.config.json"
KIT_GATE_FILE = "scaffold/common/" + GATE_FILE

# What every program started here sees: no settings, home folder or temp folder of this computer.
ENV = dict(os.environ)
ENV.pop("STUDIO_TASK", None)
for name in ("HOME", "USERPROFILE"):
    ENV[name] = str(ROOT / "home")
for name in ("TEMP", "TMP", "TMPDIR"):
    ENV[name] = str(ROOT / "tmp")
ENV.update(STUDIO_KIT_CONFIG=str(ROOT / "kit.local.json"),
           GIT_AUTHOR_NAME="Agent Game Studio tests", GIT_AUTHOR_EMAIL="tests@example.invalid",
           GIT_COMMITTER_NAME="Agent Game Studio tests", GIT_COMMITTER_EMAIL="tests@example.invalid",
           GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(ROOT / "home" / "gitconfig"),
           XDG_CONFIG_HOME=str(ROOT / "home"))

checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


def run(cmd, cwd, gate=False):
    env = dict(ENV, STUDIO_TASK="1") if gate else ENV
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, creationflags=NO_WINDOW)


def git(repo, *args, gate=False):
    return run(["git", *args], repo, gate=gate)


def head(repo):
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def by_hand(repo, message, broken_pre_commit=False):
    """A commit to the game's base branch the way a person makes one.
    broken_pre_commit: the commit is of a pre-commit hook that cannot run, so
    git is told not to start it. Away from Windows, sh cannot read a hook saved
    with Windows line endings."""
    git(repo, "add", "-A", gate=True)
    r = git(repo, "commit", "-q", *(["--no-verify"] if broken_pre_commit else []), "-m", message, gate=True)
    if r.returncode != 0:  # a result like any other: the checks after it say what went wrong
        check(False, f"the test's own commit ({message}) was not made: {(r.stdout + r.stderr).strip()[:200]}")


def upgrade(repo, *args, kit=TOY):
    """(exit code, the JSON upgrade_game.py printed)"""
    r = run([PY, kit / "upgrade_game.py", repo, *args], ROOT)
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, {"ok": False, "message": "NOT JSON: " + (r.stdout + r.stderr)[:600]}


def applied(out):
    """What --apply said it did. Empty when it refused, so a check fails and the test goes on."""
    return out.get("applied") or {}


def norm(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def state_of(out, rel):
    return next((f for f in out.get("gate", {}).get("files", []) if f["path"] == rel), {})


def mode(repo, rel):
    return git(repo, "ls-files", "-s", "--", rel).stdout.split()[:1]


def unmark(repo, rel):
    """Take a hook's program mark away in git, and on disk where the disk has one."""
    if os.name != "nt":
        os.chmod(repo / rel, 0o644)
    git(repo, "update-index", "--chmod=-x", rel, gate=True)


def clean(repo):
    return git(repo, "status", "--porcelain").stdout.strip() == ""


def config(repo):
    return json.loads((repo / CONFIG).read_text(encoding="utf-8"))


def set_config(repo, change, message):
    """Rewrite the game's settings a line at a time, so the file keeps its layout."""
    path = repo / CONFIG
    lines = change(path.read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n"))
    path.write_bytes("\n".join(lines).encode("utf-8"))
    json.loads(path.read_text(encoding="utf-8"))
    by_hand(repo, message)


def copy_kit(dest):
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=str(KIT), capture_output=True, creationflags=NO_WINDOW)
    names = [n for n in listed.stdout.decode("utf-8").split("\0") if n] if listed.returncode == 0 else []
    if names:
        for n in names:
            if (KIT / n).is_file():
                (dest / n).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(KIT / n, dest / n)
        # A file written and not yet added to git is still part of the kit under test.
        for extra in ("upgrade_game.py",):
            shutil.copy2(KIT / extra, dest / extra)
    else:
        shutil.copytree(KIT, dest, ignore=shutil.ignore_patterns(".git", ".claude", "__pycache__", "*.pyc", "runs"))


def main():
    keep = "--keep" in sys.argv
    for d in ("home", "tmp", "games", "shared"):
        (ROOT / d).mkdir()
    (ROOT / "home" / "gitconfig").write_text("", encoding="utf-8")
    (ROOT / "kit.local.json").write_text(json.dumps(
        {"projects_dir": "games", "shared_dir": "shared", "harness": "none"}), encoding="utf-8")
    try:
        print("== a copy of the kit with three versions of the gate, one of them from a merge")
        copy_kit(TOY)
        git(TOY, "init", "-q", "-b", "main")
        git(TOY, "add", "-A")
        check(git(TOY, "commit", "-q", "-m", "the kit, first version").returncode == 0, "the copy of the kit is committed")
        first = git(TOY, "rev-parse", "--short", "HEAD").stdout.strip()
        old_gate = (TOY / KIT_GATE_FILE).read_bytes()
        newline = b"\r\n" if b"\r\n" in old_gate else b"\n"
        git(TOY, "checkout", "-q", "-b", "side")
        side_gate = old_gate + b"# A change made on a branch." + newline
        (TOY / KIT_GATE_FILE).write_bytes(side_gate)
        git(TOY, "commit", "-q", "-am", "the gate, changed on a branch")
        side = git(TOY, "rev-parse", "--short", "HEAD").stdout.strip()
        git(TOY, "checkout", "-q", "main")
        (TOY / "NOTES.txt").write_text("Something else changes on main.\n", encoding="utf-8")
        git(TOY, "add", "NOTES.txt")
        git(TOY, "commit", "-q", "-m", "main moves on")
        check(git(TOY, "merge", "-q", "--no-ff", "-m", "merge the branch", "side").returncode == 0, "the branch is merged")
        (TOY / KIT_GATE_FILE).write_bytes(side_gate + b"# A later change to the gate." + newline)
        git(TOY, "commit", "-q", "-am", "the kit, a later gate")
        r = run([PY, TOY / "new_game.py", "upgrade-me", "--name", "Upgrade Me", "--engine", "python", "--no-check"], TOY)
        repo = ROOT / "games" / "UpgradeMe"
        if not check(r.returncode == 0 and (repo / CONFIG).is_file(), f"a game is made from it: {r.stdout[-300:]}{r.stderr[-300:]}"):
            return 1

        print("== a game that is up to date")
        before = head(repo)
        code, out = upgrade(repo)
        check(code == 0 and out.get("ok") and {f["state"] for f in out["gate"]["files"]} == {"same"}
              and len(out["gate"]["files"]) == 3, f"every file of the gate is the same: {out.get('message')}")
        check(out["config"] == {"add": {}, "cannot_add": {}, "only_in_game": []} and "Nothing to do" in out["message"],
              f"and there is nothing to add to its settings: {out.get('config')}")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and applied(out).get("commit", "?") is None and head(repo) == before and clean(repo),
              f"--apply makes no commit when nothing differs: {out.get('message')}")

        print("== a game whose gate is an earlier version of the kit's")
        (repo / GATE_FILE).write_bytes(old_gate.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        by_hand(repo, "an older gate")
        before = head(repo)
        code, out = upgrade(repo)
        f = state_of(out, GATE_FILE)
        check(code == 0 and f.get("state") == "behind" and f.get("kit_commit") == first
              and f.get("lines") == {"added": 2, "removed": 0}, f"the report says which commit of the kit had it, and how much differs: {f}")
        check("--apply" in out.get("next", "") and "--replace-all" not in out.get("next", ""), f"and what to run: {out.get('next')}")
        check(head(repo) == before and clean(repo) and not (repo / "tasks" / ".gate_busy").exists(),
              "a report changes nothing in the game")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and applied(out).get("commit") and norm(repo / GATE_FILE) == norm(TOY / KIT_GATE_FILE),
              f"--apply copies the kit's gate in: {out.get('message')}")
        log = git(repo, "log", "--format=%s%n%b", "-1").stdout
        check(git(repo, "rev-list", "--count", f"{before}..HEAD").stdout.strip() == "1" and clean(repo)
              and "upgrade the gate" in log and GATE_FILE in log, f"in one commit on the base branch that names the files: {log!r}")
        raw = (repo / GATE_FILE).read_bytes()
        check(b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b""), "the file keeps the line endings the game had it in")
        check(not (repo / "tasks" / ".gate_busy").exists(), "the turn marker it held is gone")
        r = run([PY, repo / GATE_FILE, "status"], repo)
        check(r.returncode == 0 and json.loads(r.stdout).get("ok"), f"the upgraded gate runs: {r.stdout[:200]}{r.stderr[:200]}")
        code, out = upgrade(repo)
        check(state_of(out, GATE_FILE).get("state") == "same", "and the next report finds nothing to do")
        (repo / GATE_FILE).write_bytes(side_gate)
        by_hand(repo, "the gate the kit had from its branch")
        code, out = upgrade(repo)
        f = state_of(out, GATE_FILE)
        check(f.get("state") == "behind" and f.get("kit_commit") == side,
              f"a version that reached the kit through a merge is found too: {f}")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and norm(repo / GATE_FILE) == norm(TOY / KIT_GATE_FILE) and clean(repo), "and is upgraded without --replace-all")

        print("== a file that was changed in the game")
        (repo / PRE_COMMIT).write_bytes(norm(repo / PRE_COMMIT).replace(b"\n", b"\r\n")
                                        + b"# A line somebody added in the game.\r\n")
        by_hand(repo, "a hook edited in the game, and saved with the wrong line endings", broken_pre_commit=True)
        before, edited = head(repo), (repo / PRE_COMMIT).read_bytes()
        code, out = upgrade(repo)
        f = state_of(out, PRE_COMMIT)
        check(f.get("state") == "changed" and "history" in f.get("why", "") and "--replace-all" in out.get("next", ""),
              f"the report calls it changed and names --replace-all: {f}")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and out.get("ok") is False and "--replace-all" in out.get("message", "") and PRE_COMMIT in out["message"],
              f"--apply alone refuses: {out.get('message')}")
        check(head(repo) == before and clean(repo) and (repo / PRE_COMMIT).read_bytes() == edited, "and leaves the file and the branch alone")
        code, out = upgrade(repo, "--apply", "--replace-all")
        check(code == 0 and norm(repo / PRE_COMMIT) == norm(TOY / "scaffold/common" / PRE_COMMIT) and clean(repo),
              f"--replace-all takes the kit's copy: {out.get('message')}")
        check(b"\r" not in (repo / PRE_COMMIT).read_bytes(), "a hook is written with the line endings sh needs")

        print("== a missing hook, and one git would not run")
        git(repo, "rm", "-q", REF_HOOK, gate=True)
        unmark(repo, PRE_COMMIT)
        by_hand(repo, "hooks in a bad way")
        code, out = upgrade(repo)
        check(state_of(out, REF_HOOK).get("state") == "missing" and out["gate"]["hooks_not_marked_as_programs"] == [PRE_COMMIT],
              f"the report names both: {out['gate']}")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and (repo / REF_HOOK).is_file() and mode(repo, REF_HOOK) == ["100755"] and mode(repo, PRE_COMMIT) == ["100755"]
              and clean(repo), f"--apply puts the hook back and marks both as programs: {out.get('message')}")
        (repo / GATE_FILE).write_bytes(b"")
        by_hand(repo, "the gate emptied in the game")
        code, out = upgrade(repo)
        check(state_of(out, GATE_FILE).get("state") == "changed",
              f"an emptied file is changed, though the kit has an empty file of its own: {state_of(out, GATE_FILE)}")
        code, out = upgrade(repo, "--apply", "--replace-all")
        check(code == 0 and norm(repo / GATE_FILE) == norm(TOY / KIT_GATE_FILE) and clean(repo),
              f"and --replace-all brings the kit's back: {out.get('message')}")
        unmark(repo, PRE_COMMIT)
        by_hand(repo, "one hook unmarked")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and applied(out).get("commit") and mode(repo, PRE_COMMIT) == ["100755"] and clean(repo),
              f"a hook that is only unmarked gets a commit of its own: {out.get('message')}")
        git(repo, "rm", "-q", "--cached", REF_HOOK, gate=True)
        r = git(repo, "commit", "-q", "-m", "a hook git no longer tracks", gate=True)
        code, out = upgrade(repo)
        check(r.returncode == 0 and state_of(out, REF_HOOK).get("state") == "untracked" and "--apply" in out.get("next", ""),
              f"a hook that is there and that git does not track is work to do: {state_of(out, REF_HOOK)}")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and mode(repo, REF_HOOK) == ["100755"] and clean(repo), f"and --apply has git track it: {out.get('message')}")

        print("== the settings file")
        gone = ("qa_max_rounds", "wake_command", "lock_path", "worktree_init_cmd")

        def older(lines):
            kept = [ln for ln in lines if not ln.strip().startswith(tuple(f'"{k}"' for k in gone))]
            kept = [ln.replace('"timeout_minutes": 120', '"timeout_minutes": 45') for ln in kept]
            at = next(n for n, ln in enumerate(kept) if ln.strip().startswith('"push"'))
            kept.insert(at, '  "wake": {"coder": {"agent": "Our Own Coder"}},')
            return kept
        set_config(repo, older, "settings from an older kit, with the game's own values")
        was = (repo / CONFIG).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
        code, out = upgrade(repo)
        both_forms = {"windows": "", "posix": ""}  # the python template has no such command, in either form
        check(out["config"]["add"] == {"qa_max_rounds": 2, "wake_command": "", "worktree_init_cmd": both_forms} and "slug" in out["config"]["cannot_add"].get("lock_path", "")
              and out["config"]["only_in_game"] == ["wake"], f"the report lists what would be added and what cannot be: {out['config']}")
        code, bad = upgrade(repo, "--apply", "--slug", "Upgrade Me")
        check(code == 1 and "is not a slug" in bad.get("message", "") and clean(repo), f"a slug that is not one is refused: {bad.get('message')}")
        code, out = upgrade(repo, "--apply", "--slug", "upgrade-me")
        cfg = config(repo)
        check(code == 0 and cfg["qa_max_rounds"] == 2 and cfg["wake_command"] == "" and cfg["lock_path"] == "~/.studio-upgrade-me.lock"
              and cfg["worktree_init_cmd"] == both_forms and "{{" not in (repo / CONFIG).read_text(encoding="utf-8"),
              f"--apply adds the missing keys with the kit's values, a command in both its forms: {out.get('message')}")
        check(cfg["timeout_minutes"] == 45 and cfg["wake"] == {"coder": {"agent": "Our Own Coder"}} and cfg["project_name"] == "Upgrade Me",
              "the game's own values and its own key are kept")
        now = (repo / CONFIG).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
        rest = iter(now)
        check(len(now) == len(was) + 4 and all(any(ln == other for other in rest) for ln in was) and clean(repo),
              "every line the file had is still there, in order, with four new ones")
        template = list(json.loads((TOY / "scaffold/common" / CONFIG).read_text(encoding="utf-8")))
        mine = [k for k in config(repo) if k in template]
        check(mine == [k for k in template if k in mine], "and the new keys sit where the kit's template has them")

        def no_engine(lines):
            return [ln for ln in lines if not ln.strip().startswith(('"engine"', '"harness"'))]
        set_config(repo, no_engine, "settings from before there were engine templates")
        code, out = upgrade(repo)
        check(out["config"]["add"] == {"engine": "godot", "harness": "openbot"},
              f"a game with no engine recorded is a Godot one, and one with no harness does what its gate does today: {out['config']['add']}")
        check('cfg.get("harness") or "openbot"' in (TOY / KIT_GATE_FILE).read_text(encoding="utf-8"),
              "which is still what the gate does with no harness in its settings")
        set_config(repo, lambda lines: [json.dumps({k: v for k, v in config(repo).items() if k != "verify_fix_attempts"})],
                   "settings on one line")
        code, out = upgrade(repo, "--apply")
        cfg = config(repo)
        check(code == 0 and cfg["verify_fix_attempts"] == 2 and cfg["engine"] == "godot" and cfg["timeout_minutes"] == 45
              and cfg["wake"] == {"coder": {"agent": "Our Own Coder"}} and clean(repo),
              f"a file that is not laid out a key to a line is written out again whole, values kept: {out.get('message')}")
        set_config(repo, lambda lines: [ln.replace('"engine": "godot"', '"engine": "python"') for ln in lines], "back to its engine")

        print("== a game at work")
        (repo / GATE_FILE).write_bytes(old_gate)
        by_hand(repo, "an older gate again")
        before = head(repo)
        state = repo / "tasks" / ".studio_state.json"
        state.write_text(json.dumps({"slug": "100-first", "phase": "working"}), encoding="utf-8")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "100-first is in progress" in out.get("message", "") and head(repo) == before
              and norm(repo / GATE_FILE) == old_gate.replace(b"\r\n", b"\n"), f"--apply refuses while a task is in progress: {out.get('message')}")
        code, out = upgrade(repo)
        check(code == 0 and out["at_work"] and state_of(out, GATE_FILE).get("state") == "behind", "a report still works, and says so")
        state.write_text("{half a file", encoding="utf-8")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "cannot be read" in out.get("message", "") and head(repo) == before,
              f"and while the task's record is there and cannot be read: {out.get('message')}")
        state.unlink()
        brief = repo / "tasks" / "inprogress" / "100-first.md"
        brief.write_text("# A brief\n", encoding="utf-8")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "tasks/inprogress/" in out.get("message", "") and head(repo) == before,
              f"and while a brief is in tasks/inprogress/: {out.get('message')}")
        brief.unlink()
        lock = ROOT / "home" / ".studio-upgrade-me.lock"
        lock.write_text(json.dumps({"pid": os.getpid(), "repo": str(repo), "task": "playtest"}), encoding="utf-8")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "holds its lock" in out.get("message", "") and head(repo) == before,
              f"and while the game holds its lock: {out.get('message')}")
        ended = subprocess.Popen([PY, "-c", "pass"], creationflags=NO_WINDOW)
        ended.wait(timeout=60)
        lock.write_text(json.dumps({"pid": os.getpid(), "repo": str(ROOT / "games" / "Another"), "task": "x"}), encoding="utf-8")
        busy = repo / "tasks" / ".gate_busy"
        busy.write_text(json.dumps({"pid": os.getpid(), "cmd": "submit"}), encoding="utf-8")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "`submit`" in out.get("message", "") and head(repo) == before and busy.exists(),
              f"and while a gate command is running, whose marker it leaves alone: {out.get('message')}")
        busy.write_text(json.dumps({"pid": ended.pid, "cmd": "submit"}), encoding="utf-8")
        lock.write_text(json.dumps({"pid": ended.pid, "repo": str(repo), "task": "playtest"}), encoding="utf-8")

        print("== a checkout that is not ready")
        git(repo, "checkout", "-q", "-b", "side")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "is on side, not main" in out.get("message", ""), f"--apply refuses off the base branch: {out.get('message')}")
        git(repo, "checkout", "-q", "main")
        with open(repo / PRE_COMMIT, "ab") as fh:
            fh.write(b"# not committed\n")
        code, out = upgrade(repo, "--apply", "--replace-all")
        check(code == 1 and "uncommitted changes" in out.get("message", "") and PRE_COMMIT in out["message"],
              f"and with an uncommitted change under tools/studio/, even with --replace-all: {out.get('message')}")
        git(repo, "checkout", "-q", "--", PRE_COMMIT, gate=True)
        (repo / "notes.txt").write_text("staged\n", encoding="utf-8")
        git(repo, "add", "notes.txt", gate=True)
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "staged changes" in out.get("message", ""), f"and with something staged: {out.get('message')}")
        git(repo, "rm", "-q", "--cached", "notes.txt", gate=True)
        (repo / "notes.txt").unlink()
        check(head(repo) == before and clean(repo) and busy.exists(), "none of those refusals changed anything")

        print("== when it cannot finish")
        git(repo, "rm", "-q", REF_HOOK, gate=True)
        by_hand(repo, "a hook gone again")
        set_config(repo, lambda lines: [ln for ln in lines if '"resume_attempts"' not in ln], "one setting short")
        before = head(repo)

        def as_it_was():
            return (head(repo) == before and clean(repo) and not (repo / REF_HOOK).exists() and "resume_attempts" not in config(repo)
                    and norm(repo / GATE_FILE) == old_gate.replace(b"\r\n", b"\n") and not busy.exists()
                    and not list((repo / GATE).rglob("*.upgrading")))
        index_lock = repo / ".git" / "index.lock"
        index_lock.write_bytes(b"")
        code, out = upgrade(repo, "--apply")
        index_lock.unlink()
        check(code == 1 and "index.lock" in out.get("message", "") and "put back as they were" in out["message"],
              f"with git's index held by another command, --apply gives up and says so: {out.get('message')}")
        check(as_it_was(), "and the game is as it was once that command is done")
        if os.name == "nt":
            os.chmod(repo / GATE_FILE, stat.S_IREAD)
            code, out = upgrade(repo, "--apply")
            os.chmod(repo / GATE_FILE, stat.S_IWRITE | stat.S_IREAD)
            check(code == 1 and "could not be written" in out.get("message", "") and "put back as they were" in out["message"],
                  f"with a file it cannot replace, --apply stops with a message and no traceback: {out.get('message')}")
            check(as_it_was(), "and the hook it had already put in is taken out again")
        else:
            check(True, "(a read-only file stops a replace on Windows only)")
            check(True, "(so that case is checked there)")
        with open(TOY / KIT_GATE_FILE, "ab") as fh:
            fh.write(b"# An edit to the kit that is not committed." + newline)
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "not committed" in out.get("message", "") and out["kit"]["uncommitted_gate_changes"] and as_it_was(),
              f"--apply refuses while the kit's own gate has uncommitted changes: {out.get('message')}")
        git(TOY, "checkout", "-q", "--", KIT_GATE_FILE)
        hooks = ROOT / "failing-hooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_bytes(b"#!/bin/sh\necho no commits today >&2\nexit 1\n")
        os.chmod(hooks / "pre-commit", 0o755)
        git(repo, "config", "core.hooksPath", str(hooks).replace("\\", "/"))
        code, out = upgrade(repo)
        check(out["gate"]["hooks_on"] is False, "the report says when the game's hooks are not on")
        code, out = upgrade(repo, "--apply")
        check(code == 1 and "put back" in out.get("message", "") and "no commits today" in out["message"],
              f"--apply says the commit failed, with git's reason: {out.get('message')}")
        check(as_it_was(), "and the game is as it was: no new file, no changed file, nothing staged, no marker")
        git(repo, "config", "--unset", "core.hooksPath")
        git(repo, "config", "--unset", "studio.base")
        code, out = upgrade(repo, "--apply")
        check(code == 0 and applied(out).get("commit")
              and applied(out).get("git_settings") == {"core.hooksPath": GATE + "/hooks", "studio.base": "main"}
              and git(repo, "config", "--get", "core.hooksPath").stdout.strip() == GATE + "/hooks"
              and git(repo, "config", "--get", "studio.base").stdout.strip() == "main",
              f"with the hooks off, --apply upgrades, turns them on and names the base branch: {out.get('applied')}")
        git(repo, "config", "core.hooksPath", str(repo / GATE / "hooks").replace("\\", "/"))
        code, out = upgrade(repo)
        check(out["gate"]["hooks_on"] is True, "hooks named by their full path count as on")
        git(repo, "config", "core.hooksPath", GATE + "/hooks")
        check(not busy.exists() and (repo / REF_HOOK).is_file() and config(repo)["resume_attempts"] == 3 and clean(repo),
              "a marker and a lock left by programs that have ended do not stop it")
        r = git(repo, "commit", "-q", "--allow-empty", "-m", "straight to main")
        check(r.returncode != 0 and "REFUSED" in r.stderr, "and the hooks it turned on refuse a commit to the base branch")

        print("== what it will not take as a game")
        code, out = upgrade(ROOT / "games")
        check(code == 1 and "is not a game" in out.get("message", ""), f"a folder with no gate: {out.get('message')}")
        other = ROOT / "games" / "Broken"
        (other / GATE).mkdir(parents=True)
        (other / CONFIG).write_text("{not json", encoding="utf-8")
        code, out = upgrade(other, "--apply")
        check(code == 1 and "cannot be read" in out.get("message", ""), f"a settings file that is not JSON: {out.get('message')}")

        print("== a kit with no history")
        plain = ROOT / "kit-plain"
        shutil.copytree(TOY, plain, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        (repo / GATE_FILE).write_bytes(old_gate)
        by_hand(repo, "an older gate, third time")
        before = head(repo)
        code, out = upgrade(repo, kit=plain)
        f = state_of(out, GATE_FILE)
        check(code == 0 and f.get("state") == "changed" and "not a git checkout" in f.get("why", "") and out["kit"]["commit"] is None
              and out["kit"]["history"] == "none",
              f"the same older gate cannot be placed, and the report says why: {f}")
        code, out = upgrade(repo, "--apply", kit=plain)
        check(code == 1 and head(repo) == before, "so --apply asks for --replace-all")
        shallow = ROOT / "kit-shallow"
        r = run(["git", "clone", "-q", "--depth", "1", TOY.as_uri(), shallow], ROOT)
        code, out = upgrade(repo, kit=shallow)
        f = state_of(out, GATE_FILE)
        check(r.returncode == 0 and f.get("state") == "changed" and "shallow" in f.get("why", "") and out["kit"]["history"] == "shallow",
              f"a kit cloned without its history says that is why: {f} {r.stderr[-200:]}")
        code, out = upgrade(repo, "--apply", "--replace-all", kit=plain)
        check(code == 0 and norm(repo / GATE_FILE) == norm(plain / KIT_GATE_FILE) and clean(repo), f"--replace-all works: {out.get('message')}")

        print("== role files")
        code, out = upgrade(repo)
        check(out["roles"]["checked"] is False and "--slug" in out["roles"]["message"], "with no slug the role files are not compared")
        team = ROOT / "shared" / "upgrade-me" / "team"
        r = run([PY, TOY / "render_roles.py", "--name", "Upgrade Me", "--slug", "upgrade-me", "--repo", repo, "--out", team], TOY)
        check(r.returncode == 0, f"the team's files are rendered: {r.stdout[-200:]}{r.stderr[-200:]}")
        game_roles = sorted(x["role"] for x in json.loads((team / "team.json").read_text(encoding="utf-8"))["roles"])
        code, out = upgrade(repo, "--slug", "upgrade-me")
        rows = {x["role"]: x["copies"] for x in out["roles"].get("roles", [])}
        check(out["roles"]["checked"] and sorted(rows) == game_roles and all(len(c) == 1 and c[0]["state"] == "current" for c in rows.values()),
              f"a team rendered from this kit is current, role by role: {out['roles'].get('message')}")
        agents = ROOT / "agents"
        for folder, role in (("a1", "coder"), ("deep/down/here", "qa"), ("too/deep/down/in/here", "producer")):
            (agents / folder).mkdir(parents=True)
            shutil.copy(team / role / "AGENTS.md", agents / folder / "AGENTS.md")
        (agents / "other").mkdir()
        (agents / "other" / "AGENTS.md").write_text("# Some other agent\n\nNot ours.\n", encoding="utf-8")
        ws = ROOT / "shared" / "upgrade-me" / "workspaces" / "coder"
        ws.mkdir(parents=True)
        shutil.copy(team / "coder" / "AGENTS.md", ws / "AGENTS.md")
        with open(TOY / "roles" / "coder.md", "ab") as fh:
            fh.write(b"\n- A new rule for the Coder.\n")
        kept = {p: p.read_bytes() for p in list(team.rglob("AGENTS.md")) + list(agents.rglob("AGENTS.md"))}
        (ROOT / "shared" / "games.json").write_text(json.dumps(
            {"games": [{"slug": "upgrade-me", "name": "Upgrade Me", "repo": str(repo)}]}), encoding="utf-8")
        code, out = upgrade(repo, "--agents", agents, "--agents", ROOT / "no-such-folder")
        rows = {x["role"]: x["copies"] for x in out["roles"].get("roles", [])}
        check(out["roles"]["checked"] and out["roles"]["slug"] == "upgrade-me", "the slug comes from the list of games when it is not given")
        check(len(rows["coder"]) == 3 and {c["state"] for c in rows["coder"]} == {"differs"}
              and all(c["lines"]["added"] >= 1 for c in rows["coder"]),
              f"after a change to the Coder's role file, every copy of it differs: {rows['coder']}")
        check({str(Path(c["where"]).parent) for c in rows["coder"]} == {str(team / "coder"), str(ws), str(agents / "a1")},
              "the team folder's, the runner workspace's and the one under --agents")
        check(len(rows["qa"]) == 2 and {c["state"] for c in rows["qa"]} == {"current"} and len(rows["producer"]) == 1,
              f"other roles are current, and a copy too many folders down is not looked for: {rows['qa']}")
        said = json.dumps(out["roles"])
        check("other" not in [Path(c["where"]).parent.name for cs in rows.values() for c in cs] and "Some other agent" not in said,
              "an AGENTS.md that is no role of this game is left out")
        check("coder" in out["roles"]["message"] and "qa" not in out["roles"]["message"] and "setup_team.py" in out["roles"].get("next", ""),
              f"the message names the role and the command to run: {out['roles'].get('message')} {out['roles'].get('next')}")
        check(out["roles"].get("not_a_folder") == [str(ROOT / "no-such-folder")], "a folder that is not there is named")
        check(all(p.read_bytes() == data for p, data in kept.items()) and not any((ROOT / "tmp").iterdir()),
              "comparing changes no role file and leaves nothing in the temp folder")

        print("== the docs")
        readme = (KIT / "README.md").read_text(encoding="utf-8")
        script = (KIT / "upgrade_game.py").read_text(encoding="utf-8")
        check("upgrade_game.py" in readme and all(flag in readme and f'"{flag}"' in script for flag in ("--apply", "--replace-all", "--slug", "--agents")),
              "the README names the script and its flags")
        for name in ("README.md", "AGENTS.md", ".github/workflows/tests.yml"):
            check("test_upgrade.py" in (KIT / name).read_text(encoding="utf-8"), f"{name} lists this test")
    finally:
        if keep:
            print(f"\nKept: {ROOT}")
        else:
            def writable(func, path, _):
                os.chmod(path, 0o700)
                func(path)
            shutil.rmtree(ROOT, onerror=writable)

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
