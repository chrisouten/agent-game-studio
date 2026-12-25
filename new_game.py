#!/usr/bin/env python3
"""Create a new game repo from the Agent Game Studio scaffold.

    py -3 new_game.py <slug> --name "Game Name" [--engine <name>] [--description "..."]
                      [--dest <folder>] [--pitch <pitch.md>] [--no-check]

  slug      lowercase words joined by hyphens, e.g. lantern-shift. Used for the
            team's channel, routine names and the shared folder.
  --name    the game's display name. The repo folder is the name in PascalCase
            (Lantern Shift -> LanternShift), created under --dest (default:
            projects_dir from kit.local.json, else the folder that holds the kit).
  --engine  which engine template the game is built on: a folder under
            scaffold/engines/ (default: godot). `py -3 engines.py` lists them.

A game repo is scaffold/common/ (the task gate, tasks/, design/, the shared
rules) plus scaffold/engines/<engine>/files/ (the project, its launcher and
its test runner). The template's engine.json names the commands the gate
runs, and its sections.md fills the {{ENGINE:<name>}} places in the shared
files. scaffold/engines/README.md has the details.

Godot: that template's run.cmd finds Godot 4.7 through the GODOT_DIR
environment variable (or GODOT and GODOT_CONSOLE). Set it before the first
Godot game; see README.

Copies the two folders, fills in the {{PLACEHOLDERS}}, runs `git init -b main`,
points git at the versioned hooks, and makes the first commit. Then it runs the
template's own check in a throwaway worktree, to prove the new repo runs its
tests (--no-check skips this). It does not create a GitHub remote: that is the
designer's approval, in the spin-up conversation.

Prints one JSON object describing what was made. Exit code 1 on any refusal.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import engines
import kit_config

KIT = Path(__file__).resolve().parent
TEXT_SUFFIXES = {".md", ".json", ".cmd", ".sh", ".py", ".txt", ""}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def fail(message):
    print(json.dumps({"ok": False, "message": message}, indent=2))
    sys.exit(1)


def git(args, cwd, env=None):
    r = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW, env=env)
    if r.returncode != 0:
        fail(f"git {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def append_rules(target, extra):
    """Add a template's ignore or attribute rules under the shared ones, in the
    shared file's own line endings."""
    if not extra.is_file():
        return
    raw = target.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    body = extra.read_text(encoding="utf-8").replace("\r\n", "\n").strip("\n")
    text = raw.replace("\r\n", "\n").rstrip("\n") + "\n\n" + body + "\n"
    target.write_bytes(text.replace("\n", newline).encode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("--name", required=True)
    ap.add_argument("--engine", default=engines.DEFAULT)
    ap.add_argument("--description", default="")
    ap.add_argument("--dest", default="")
    ap.add_argument("--pitch", default="")
    # --no-godot-check is the older name, kept so existing commands still work.
    ap.add_argument("--no-check", "--no-godot-check", dest="no_check", action="store_true")
    a = ap.parse_args()
    try:
        kit = kit_config.load()
        engine = engines.load(a.engine)
        parts = engines.sections(engine)
    except ValueError as e:
        fail(str(e))
    wrong = engines.problems(a.engine)
    if wrong:
        fail(f'The engine template "{a.engine}" is not ready: ' + " ".join(wrong))

    if not SLUG_RE.match(a.slug):
        fail("The slug is lowercase words joined by hyphens, e.g. lantern-shift.")
    name = a.name.strip()
    if not name or any(c in name for c in '"{}\\'):
        fail("The name must not be empty or contain quotes, braces or backslashes.")
    repo_dir = "".join(w[:1].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", name))
    if not repo_dir:
        fail("The name has no letters or digits to make a folder name from.")
    dest_root = Path(a.dest).resolve() if a.dest else kit["projects_dir"]
    repo = dest_root / repo_dir
    worktrees = dest_root / f"{repo_dir}-worktrees"
    if repo.exists():
        fail(f"{repo} already exists. Nothing was changed.")
    if worktrees.exists() and any(worktrees.iterdir()):
        fail(f"{worktrees} already exists and is not empty. Nothing was changed.")
    pitch = Path(a.pitch).resolve() if a.pitch else None
    if pitch and not pitch.is_file():
        fail(f"No pitch file at {pitch}.")

    description = a.description.strip().replace('"', "'") or f"{name}: a new game. See design/pitch.md."
    fills = {"{{GAME_NAME}}": name, "{{GAME_SLUG}}": a.slug, "{{REPO_DIR}}": repo_dir,
             "{{GAME_DESCRIPTION}}": description, "{{HARNESS}}": kit["harness"],
             "{{ENGINE}}": engine["name"], "{{ENGINE_STACK}}": engine["stack"],
             "{{PLAYTEST_CMD}}": engine["playtest_cmd"],
             # These two land inside JSON strings (studio.config.json), so they are escaped for one.
             "{{WORKTREE_INIT_CMD}}": json.dumps(engine["worktree_init_cmd"])[1:-1],
             "{{VERIFY_CMD}}": json.dumps(engine["verify_cmd"])[1:-1],
             "{{WORKTREE_INIT_CMD_POSIX}}": json.dumps(engine["worktree_init_cmd_posix"])[1:-1],
             "{{VERIFY_CMD_POSIX}}": json.dumps(engine["verify_cmd_posix"])[1:-1]}

    skip = shutil.ignore_patterns("__pycache__", "*.pyc", *engine["copy_ignore"])
    shutil.copytree(engines.COMMON, repo, ignore=skip)
    shutil.copytree(engine["files"], repo, ignore=skip, dirs_exist_ok=True)
    append_rules(repo / ".gitignore", engine["dir"] / "gitignore")
    append_rules(repo / ".gitattributes", engine["dir"] / "gitattributes")
    suffixes = TEXT_SUFFIXES | set(engine["text_suffixes"])
    for f in repo.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in suffixes:
            continue
        try:
            raw = f.read_bytes()
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        new = text
        if "{{ENGINE:" in new:
            # The template's own text for this place, in this file's line endings.
            newline = "\r\n" if "\r\n" in new else "\n"
            new = engines.SLOT_RE.sub(
                lambda m: parts.get(m.group(1), m.group(0)).replace("\n", newline), new)
        for k, v in fills.items():
            new = new.replace(k, v)
        if new != text:
            f.write_bytes(new.encode("utf-8"))  # bytes, so line endings stay as they were
    for d in ("new", "inprogress", "failed", "backlog"):
        (repo / "tasks" / d).mkdir(parents=True, exist_ok=True)
        (repo / "tasks" / d / ".gitkeep").touch()
    if pitch:
        shutil.copy(str(pitch), repo / "design" / "pitch.md")
    else:
        (repo / "design" / "pitch.md").write_text(
            f"# {name}\n\n(The pitch goes here. The studio Design Partner writes it with the designer.)\n",
            encoding="utf-8")

    env = dict(os.environ, STUDIO_TASK="1")
    git(["init", "-b", "main"], repo)
    git(["config", "core.hooksPath", "tools/studio/hooks"], repo)
    git(["config", "studio.base", "main"], repo)
    git(["config", "core.autocrlf", "false"], repo)
    git(["add", "-A"], repo)
    # Hooks must be executable for Git to run them on any platform. So must a
    # shell launcher, and a copy made on Windows carries no such mark.
    programs = ["tools/studio/hooks/pre-commit", "tools/studio/hooks/reference-transaction"]
    programs += sorted(f.name for f in repo.glob("*.sh"))
    git(["update-index", "--chmod=+x"] + programs, repo)
    if os.name != "nt":
        for rel in programs:
            os.chmod(repo / rel, 0o755)
    git(["commit", "-m", f"Scaffold {name} from Agent Game Studio"], repo, env=env)
    sha = git(["rev-parse", "--short", "HEAD"], repo)

    checked = "skipped"
    check_cmd = engine["check_cmd"] if os.name == "nt" else engine["check_cmd_posix"] or engine["check_cmd"]
    if not a.no_check:
        # Prove the scaffold runs its tests, in a throwaway worktree: nothing
        # but the gate works in the main checkout.
        check = worktrees / "_scaffold_check"
        worktrees.mkdir(parents=True, exist_ok=True)
        git(["worktree", "add", "--detach", str(check), "main"], repo)
        try:
            r = subprocess.run(check_cmd, shell=True, cwd=str(check), capture_output=True,
                               text=True, encoding="utf-8", errors="replace",
                               timeout=engine["check_timeout_minutes"] * 60, creationflags=NO_WINDOW)
            checked = "tests passed" if r.returncode == 0 else (
                "TESTS FAILED: " + ((r.stdout or "") + (r.stderr or ""))[-600:])
            if r.returncode == 0 and engine["check_commit_new_files"]:
                # Some engines write files beside the sources on their first run
                # (Godot's .uid and .import files). Commit them now, so no later
                # worktree starts with untracked files.
                made = git(["ls-files", "--others", "--exclude-standard"], check).splitlines()
                for rel in made:
                    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(str(check / rel), repo / rel)
                if made:
                    git(["add", "--"] + made, repo)
                    git(["commit", "-m", engine["check_commit_new_files"]], repo, env=env)
                    sha = git(["rev-parse", "--short", "HEAD"], repo)
        except Exception as e:
            checked = f"could not run the tests: {e}"
        finally:
            git(["worktree", "remove", "--force", str(check)], repo)

    made = {
        "ok": checked in ("skipped", "tests passed"),
        "game": name, "slug": a.slug, "engine": engine["name"],
        "repo": str(repo), "worktrees": str(worktrees),
        "head_commit": sha, "check": checked, "check_cmd": check_cmd,
        "gate": str(repo / "tools" / "studio" / "studio_task.py"),
        "shared_folder": str(kit["shared_dir"] / a.slug), "harness": kit["harness"],
        "next": "Ask the designer to approve a private GitHub remote "
                f"(gh repo create {repo_dir} --private --source \"{repo}\" --remote origin), "
                f"then `git -C \"{repo}\" push -u origin main`. After that, create the team.",
    }
    if engine["name"] == "godot":
        made["godot_check"] = checked  # the name this result had before there were templates
    print(json.dumps(made, indent=2))


if __name__ == "__main__":
    main()
