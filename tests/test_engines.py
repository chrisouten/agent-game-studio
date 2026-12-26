#!/usr/bin/env python3
"""Dry run of the engine templates. No Godot, no agent harness, no network.

    py -3 tests/test_engines.py [--keep]

Makes a game from every template under scaffold/engines/ in a temp folder and
checks what comes out: nothing left unfilled, the gate's commands in place,
no file or word from an engine the game does not use. Then it takes the plain
Python template all the way: new_game.py runs the new repo's own tests, and a
real task goes through the gate with the template's own test command, failing
first and merging once it passes. Last, it renders the role files for each
engine and checks they name no engine the game does not use.

It also checks the quickstart: the page's own commands make the sample game,
the gate takes the sample brief, and what the brief says of the scaffold is so.

And it checks CONTRIBUTING.md, SECURITY.md and the templates under .github/: the files,
sections and scripts they point to are there, AGENTS.md, the README and the
tests GitHub runs each list every dry run, and each template says the repo is
public above its first question.

Godot itself is never started here. Its template is generated and inspected;
its real check is new_game.py on a computer that has Godot 4.7.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PY = sys.executable
WINDOWS = sys.platform == "win32"
# No test here opens a console window of its own.
NO_WINDOW = 0x08000000 if WINDOWS else 0
# The plain Python game's launcher uses this Python when it is set, so every
# test below runs the Python that runs this file, whatever "python" is on PATH.
os.environ["STUDIO_PYTHON"] = PY
sys.path.insert(0, str(KIT))
import engines  # noqa: E402
import kit_config  # noqa: E402
import render_roles  # noqa: E402

OPENBOT_SETTINGS = ("computerUse", "channel_lead", "runIn", "limitPolicy", "missedPolicy")
PLACEHOLDER_RE = re.compile(r"\{\{[A-Z_]+(?::[a-z0-9_]+)?\}\}")
# Words that belong to the Godot template alone.
GODOT_WORDS = re.compile(r"godot|gdscript|\.tscn|\.gd\b|TestUtil|min_checks", re.IGNORECASE)
# Words no shared role file or skill may use: they name one engine or its launcher.
ENGINE_WORDS = re.compile(r"godot|gdscript|\.tscn|\.gd\b|TestUtil|min_checks|run\.cmd|unittest", re.IGNORECASE)
REPORT = "## Summary\n{summary}\n\n## Changes\n- one module and its test\n\n## Designer checks\nNone\n\n## Issues\nNone\n\n## Follow-ups\nNone\n"
checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


def run(cmd, cwd, env=None, shell=False):
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, shell=shell, creationflags=NO_WINDOW)


def git(repo, args, gate=False):
    env = dict(os.environ)
    env.pop("STUDIO_TASK", None)
    if gate:
        env["STUDIO_TASK"] = "1"
    return run(["git"] + args, repo, env=env)


def new_game(root, engine, *extra):
    """(exit code, the JSON new_game.py printed)"""
    r = run([PY, str(KIT / "new_game.py"), f"{engine}-game", "--name", f"{engine.title()} Game",
             "--engine", engine, "--dest", str(root)] + list(extra), KIT)
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, {"ok": False, "message": r.stdout + r.stderr}


def tracked(repo):
    return set(git(repo, ["ls-files"]).stdout.split())


def tree(folder):
    return {f.relative_to(folder).as_posix() for f in folder.rglob("*")
            if f.is_file() and "__pycache__" not in f.parts}


def keys_of(node):
    """Every key anywhere in a JSON value. A setting is looked for by key, never
    as text: team.json holds paths, and a folder may be named anything."""
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in keys_of(v)}
    return {k for v in node for k in keys_of(v)} if isinstance(node, list) else set()


def text_of(path):
    """A file's text, or nothing for a file that is missing or is not text: the
    check that reads it then fails by name, and the suite carries on."""
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def gate(repo, *args):
    env = dict(os.environ)
    env.pop("STUDIO_TASK", None)
    r = run([PY, str(repo / "tools" / "studio" / "studio_task.py")] + list(args), repo, env=env)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = {"ok": False, "action": "unparseable", "message": r.stdout + r.stderr}
    out["_code"] = r.returncode
    return out


def templates_are_complete():
    print("== every template is complete")
    names = engines.names()
    check("godot" in names and "python" in names, "the kit has the godot and python templates")
    check(engines.DEFAULT in names, "the default engine is one of the templates")
    for name in names:
        check(engines.problems(name) == [], f"{name}: no problems, got {engines.problems(name)}")
    r = run([PY, str(KIT / "engines.py")], KIT)
    check(r.returncode == 0 and json.loads(r.stdout)["ok"], "engines.py reports every template ready")
    check(set(engines.slots()) >= {"commands", "rule_headless", "tests"}, "the shared files leave places for engine text")


def broken_templates_are_caught(root):
    print("== a broken template is named, not used")
    real = engines.ENGINES
    fake = root / "fake-engines"
    shutil.copytree(real / "python", fake / "broken")
    engines.ENGINES = fake
    try:
        check(engines.problems("broken") == [], "a copy of the python template is complete")
        sec = fake / "broken" / "sections.md"
        whole = sec.read_text(encoding="utf-8")
        sec.write_text(whole.replace("<!-- section: tests -->", "<!-- section: testz -->"), encoding="utf-8")
        found = " ".join(engines.problems("broken"))
        check("no section tests" in found and "testz" in found, "a missing section and an unknown one are both named")
        sec.write_text(whole, encoding="utf-8")
        (fake / "broken" / "files" / "AGENTS.md").write_text("mine\n", encoding="utf-8")
        check("AGENTS.md" in " ".join(engines.problems("broken")), "a template may not replace a shared file")
        (fake / "broken" / "files" / "AGENTS.md").unlink()
        spec = json.loads((fake / "broken" / "engine.json").read_text(encoding="utf-8"))
        del spec["verify_cmd"]
        (fake / "broken" / "engine.json").write_text(json.dumps(spec), encoding="utf-8")
        check("verify_cmd" in " ".join(engines.problems("broken")), "a template with no verify_cmd is refused")
    finally:
        engines.ENGINES = real
    code, out = new_game(root / "refused", "unreal")
    check(code == 1 and "godot" in out.get("message", "") and "python" in out.get("message", "")
          and not (root / "refused").exists(), "an unknown engine is refused, the real ones are listed, nothing is made")


def generated_repo(root, name):
    print(f"== {name}: a game from the template")
    engine = engines.load(name)
    code, made = new_game(root / name, name, "--no-check")
    if not check(code == 0 and made.get("ok") and made.get("engine") == name, f"{name}: new_game.py makes the repo: {made}"):
        return None
    repo = Path(made["repo"])
    files = tracked(repo)
    own = tree(engine["files"])
    shared = tree(engines.COMMON)
    check(files == own | shared | {"design/pitch.md"},
          f"{name}: the repo is the shared files plus this template's, nothing else: "
          f"{sorted(files ^ (own | shared | {'design/pitch.md'}))}")
    left = sorted(f for f in files if PLACEHOLDER_RE.search(text_of(repo / f)))
    check(not left, f"{name}: no placeholder left unfilled, found some in {left}")
    cfg = json.loads((repo / "tools/studio/studio.config.json").read_text(encoding="utf-8"))
    check(cfg.get("engine") == name, f"{name}: the config records the engine")
    check(cfg.get("verify_cmd") == {"windows": engine["verify_cmd"], "posix": engine["verify_cmd_posix"]}
          and cfg.get("worktree_init_cmd") == {"windows": engine["worktree_init_cmd"], "posix": engine["worktree_init_cmd_posix"]},
          f"{name}: the gate's two commands are the template's, each in its Windows form and its macOS and Linux form")
    agents = text_of(repo / "AGENTS.md")
    check(agents.startswith(f"# {name.title()} Game") and engine["stack"] in agents,
          f"{name}: AGENTS.md opens with the game and its stack")
    rules = re.findall(r"^(\d)\. \*\*", agents, re.MULTILINE)
    check(rules == list("12345678"), f"{name}: AGENTS.md keeps rules 1 to 8 in order, got {rules}")
    check("studio_task.py" in agents and "TASK_QUESTIONS.json" in agents, f"{name}: the shared rules are in AGENTS.md")
    hooks = text_of(repo / "docs/playtest_hooks.md")
    check(engine["playtest_cmd"] in hooks and "ask_model.py" in hooks, f"{name}: the playtest contract is filled in")
    ignore = text_of(repo / ".gitignore")
    extra = engine["dir"] / "gitignore"
    wanted = [ln for ln in text_of(extra).splitlines() if ln and not ln.startswith("#")] if extra.is_file() else []
    check("tasks/.inbox/" in ignore and all(ln in ignore.splitlines() for ln in wanted),
          f"{name}: .gitignore has the shared rules and the template's")
    modes = git(repo, ["ls-files", "-s", "tools/studio/hooks"]).stdout
    check(modes.count("100755") == 2, f"{name}: both hooks are executable")
    check(git(repo, ["status", "--porcelain"]).stdout.strip() == "", f"{name}: the new repo is clean")
    check(git(repo, ["config", "core.hooksPath"]).stdout.strip() == "tools/studio/hooks", f"{name}: git uses the versioned hooks")
    return repo


def godot_repo(repo):
    print("== godot: still the Godot project")
    for f in ("project.godot", "run.cmd", "scenes/Main.tscn", "scripts/core/seeded_rng.gd", "tests/SmokeTest.tscn",
              "tests/test_util.gd", "tools/test_runner.py", "tools/capture/capture.gd"):
        check((repo / f).is_file(), f"godot: {f} is in the repo")
    check('config/name="Godot Game"' in text_of(repo / "project.godot"), "godot: the project file has the game's name")
    cfg = json.loads((repo / "tools/studio/studio.config.json").read_text(encoding="utf-8"))
    check(cfg["verify_cmd"] == {"windows": ".\\run.cmd test", "posix": "./run.sh test"}
          and cfg["worktree_init_cmd"] == {"windows": ".\\run.cmd import", "posix": "./run.sh import"},
          "godot: the gate still imports, then runs the launcher's test command")
    agents = text_of(repo / "AGENTS.md")
    check("GDScript only" in agents and "Never run Godot in the main checkout" in agents and "SeededRng" in agents,
          "godot: AGENTS.md has the Godot rules")
    ignore = text_of(repo / ".gitignore").splitlines()
    check(".godot/" in ignore and "tasks/**/*.import" in ignore and "captures/" in ignore, "godot: Godot's ignore rules are there")
    attrs = text_of(repo / ".gitattributes").splitlines()
    check("*.tscn text eol=lf" in attrs and "* text=auto" in attrs, "godot: Godot's line-ending rules are there")
    check(git(repo, ["ls-files", "-s", "run.sh"]).stdout.startswith("100755")
          and b"\r" not in (repo / "run.sh").read_bytes() and "{{" not in text_of(repo / "run.sh"),
          "godot: run.sh is marked as a program in git, on every system, and has the line endings sh needs")
    if not WINDOWS:
        env = {k: v for k, v in os.environ.items() if k not in ("GODOT", "GODOT_DIR", "GODOT_CONSOLE")}
        r = run(["./run.sh", "playtest"], repo, env=env)
        check(r.returncode == 1 and "Godot is not set up" in r.stdout,
              f"godot: with no Godot set up run.sh stops with exit code 1 (got {r.returncode}: {r.stdout[-200:]}{r.stderr[-200:]})")
        # A stand-in for Godot: the launcher only checks that the program it is given is there.
        for name in ("GODOT", "GODOT_CONSOLE"):
            r = run([str(repo / "run.sh"), "playtest", "--seeds", "1-3"], repo.parent, env=dict(env, **{name: sys.executable}))
            check(r.returncode == 2 and "not built yet" in r.stdout and "Importing" not in r.stdout,
                  f"godot: given {name}, run.sh says the playtest harness is not built and stops there, "
                  f"with exit code 2 (got {r.returncode})")
        r = run(["./run.sh", "playtest"], repo, env=dict(env, GODOT_DIR=str(repo.parent / "no godot here")))
        check(r.returncode == 1 and "Godot not found" in r.stdout, "godot: a GODOT_DIR with no Godot in it stops run.sh")
        # A stand-in for Godot, under the name Godot is downloaded with on this
        # system. It prints what it was given, one argument a line, and keeps a log.
        name = "Godot.app/Contents/MacOS/Godot" if sys.platform == "darwin" else "Godot_v4.7-stable_linux.x86_64"
        stand = repo.parent / "stand-in godot" / name
        stand.parent.mkdir(parents=True)
        stand.write_text('#!/bin/sh\nfor a in "$@"; do printf \'%s\\n\' "$a"; done\n'
                         'echo "$*" >> "$(dirname "$0")/calls.log"\n', encoding="utf-8")
        with_dir = dict(env, GODOT_DIR=str(repo.parent / "stand-in godot"))
        r = run(["./run.sh", "import"], repo, env=with_dir)
        check(r.returncode == 1 and "not marked as a program" in r.stdout,
              f"godot: a Godot that is there and is not marked as a program is named as that: {r.stdout[-200:]}")
        r = run(["./run.sh", "import"], repo, env=dict(env, GODOT=str(stand.parent)))
        check(r.returncode == 1 and "Godot not found" in r.stdout, "godot: a folder where the program should be is not taken for Godot")
        os.chmod(stand, 0o755)

        def given(*args):
            r = run(["./run.sh", *args], repo, env=with_dir)
            return r.returncode, [ln for ln in r.stdout.split("\n")[:-1] if ln != "Importing..."]
        code, args = given("import")
        check(code == 0 and args[:2] == ["--headless", "--path"] and args[3:] == ["--import"]
              and os.path.realpath(args[2]) == os.path.realpath(repo),
              f"godot: run.sh finds Godot in GODOT_DIR under the name it is downloaded with here ({name}): {args}")
        shot = ["res://tools/capture/Capture.tscn", "--"]
        code, args = given("shot")
        check(code == 0 and args[2:] == shot + ["--scene", "", "--out", "", "--frames", ""],
              f"godot: run.sh shot with nothing after it hands Godot three empty values, as run.cmd does: {args}")
        code, args = given("shot", "Main")
        check(args[2:] == shot + ["--scene", "Main", "--out", "", "--frames", ""], f"godot: run.sh shot with a scene only: {args}")
        code, args = given("shot", "Main", "out dir/a.png", "3", "--key", "two words", "")
        check(args[2:] == shot + ["--scene", "Main", "--out", "out dir/a.png", "--frames", "3", "--key", "two words", ""],
              f"godot: run.sh shot hands on the scene's own arguments after the first three, each one whole: {args}")
        log = stand.parent / "calls.log"
        if log.exists():
            log.unlink()
        run([sys.executable, "tools/test_runner.py"], repo, env=with_dir)
        check(log.exists() and "--headless" in log.read_text(encoding="utf-8"),
              "godot: started without the launcher, the game's test runner finds Godot in GODOT_DIR under the same name")
    if WINDOWS:
        # Started the way an agent or a script starts it, with no "call" in front.
        # The launcher only checks that the Godot it is given exists, and a new
        # game has no playtest harness, so it must stop before it starts anything.
        # "Importing" in the output means it carried on: the stand-in for Godot
        # would then be started, and could end with any code, 2 among them.
        env = {k: v for k, v in os.environ.items() if k not in ("GODOT", "GODOT_DIR")}
        env["GODOT_CONSOLE"] = sys.executable
        for how, cmd, shell in (("by name", ".\\run.cmd playtest --seeds 1-3", True),
                                ("through cmd /c", ["cmd", "/c", str(repo / "run.cmd"), "playtest"], False)):
            r = run(cmd, repo, env=env, shell=shell)
            check(r.returncode == 2 and "not built yet" in r.stdout and "Importing" not in r.stdout,
                  f"godot: started {how}, the launcher says the playtest harness is not built and stops there, "
                  f"with exit code 2 (got {r.returncode})")
        env.pop("GODOT_CONSOLE")
        r = run(["cmd", "/c", str(repo / "run.cmd"), "playtest"], repo, env=env)
        check(r.returncode == 1 and "Godot is not set up" in r.stdout,
              "godot: with no Godot set up the launcher stops with exit code 1")


def python_repo(root):
    print("== python: no word of another engine")
    repo = root / "python" / "PythonGame"
    for f in sorted(tracked(repo)):
        if f.startswith("tools/studio/"):
            continue  # the gate is the same file in every game, and is not edited per engine
        hit = GODOT_WORDS.search(text_of(repo / f))
        check(not hit, f"python: {f} mentions {hit.group(0) if hit else ''}")

    print("== python: new_game.py runs the new repo's own tests")
    code, made = new_game(root / "python-checked", "python")
    check(code == 0 and made.get("check") == "tests passed", f"python: the scaffold check passes: {made.get('check')}")
    check(made.get("check_cmd") == (".\\run.cmd test" if WINDOWS else "./run.sh test"),
          f"python: with this computer's own launcher: {made.get('check_cmd')}")
    repo = Path(made["repo"])
    check(not (Path(made["worktrees"]) / "_scaffold_check").exists(), "python: the throwaway worktree is gone")
    check(git(repo, ["status", "--porcelain"]).stdout.strip() == "", "python: the check leaves the repo clean")
    check(len(git(repo, ["log", "--oneline"]).stdout.splitlines()) == 1, "python: a test run adds no commit")
    check(git(repo, ["ls-files", "-s", "run.sh"]).stdout.startswith("100755")
          and b"\r" not in (repo / "run.sh").read_bytes() and "{{" not in text_of(repo / "run.sh"),
          "python: run.sh is marked as a program, has the line endings sh needs, and its placeholders are filled")

    print("== python: a real task through the gate, with the template's own test command")
    cfg_path = repo / "tools/studio/studio.config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    lock = root / "python.lock"
    check(cfg.get("verify_cmd") == {"windows": ".\\run.cmd test", "posix": "./run.sh test"}
          and cfg.get("worktree_init_cmd") == {"windows": "", "posix": ""},
          f"python: the settings name the launcher for both kinds of computer: {cfg.get('verify_cmd')}")
    cfg.update(push=False, lock_path=str(lock), harness="none")
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    git(repo, ["add", "-A"], gate=True)
    git(repo, ["commit", "-m", "test setup"], gate=True)
    brief = root / "100-score.md"
    brief.write_text("---\npriority: 100\n---\n\n# Score\n\n## Goal\nA score can be added up.\n\n"
                     "## Requirements\n- total() adds the points\n\n## Verification\n- a test for total()\n", encoding="utf-8")
    out = gate(repo, "queue", str(brief))
    check(out.get("ok"), f"the brief is queued: {out.get('message')}")
    out = gate(repo, "start")
    if not check(out.get("action") == "work", f"start hands out a worktree: {out.get('message')}"):
        return
    wt = Path(out["worktree"])
    check((wt / "game/core/seeded_rng.py").is_file(), "the worktree has the game in it")

    def runner(*names):
        if WINDOWS:
            return run(".\\run.cmd test " + " ".join(names), wt, shell=True)
        return run(["./run.sh", "test"] + list(names), wt)

    r = runner()
    check(r.returncode == 0 and "TEST SUITE PASSED" in r.stdout, f"the scaffold's tests pass in a worktree: {r.stdout[-300:]}{r.stderr[-300:]}")
    if WINDOWS:
        r = run(".\\run.cmd", wt, shell=True)
        check(r.returncode == 0 and "Python Game" in r.stdout, "the launcher starts the placeholder game")
        r = run(".\\run.cmd playtest --seeds 1-3 --player bot", wt, shell=True)
        check(r.returncode == 2 and "not built yet" in r.stdout, "the launcher says the playtest harness is not built, with exit code 2")
        # By its full path, from another folder, as a script or a timer starts it.
        r = run(["cmd", "/c", str(wt / "run.cmd"), "test", "test_smoke"], root)
        check(r.returncode == 0 and "TEST SUITE PASSED" in r.stdout,
              f"started from another folder, the launcher still runs the game's own tests: {r.stdout[-200:]}{r.stderr[-200:]}")
        r = run(["cmd", "/c", str(wt / "run.cmd")], root)
        check(r.returncode == 0 and "Python Game" in r.stdout, "and still starts the game")
        # The Playtester's own form: a harness that is built, and a path as the
        # last argument. A launcher that reads its folder late takes it from that
        # argument, and says the harness is not built.
        harness = wt / "tools" / "playtest" / "playtest.py"
        harness.parent.mkdir()
        harness.write_text("import sys\nprint('HARNESS', sys.argv[1:])\nsys.exit(5)\n", encoding="utf-8")
        r = run(f".\\run.cmd playtest --seeds 1-3 --out {root / 'playtest-out' / 'batch'}", wt, shell=True)
        shutil.rmtree(harness.parent)
        check(r.returncode == 5 and "HARNESS" in r.stdout and "batch" in r.stdout and "not built yet" not in r.stdout,
              f"with a path as the last argument the launcher runs the playtest harness and passes its exit code on "
              f"(got {r.returncode})")
        env = dict(os.environ, STUDIO_PYTHON=str(root / "no such folder" / "python.exe"))
        r = run(".\\run.cmd test", wt, env=env, shell=True)
        check(r.returncode == 1 and "check STUDIO_PYTHON" in r.stdout,
              "a STUDIO_PYTHON that is not there stops the launcher, and it does not fall back to another Python")
        commands = [ln for ln in text_of(wt / "run.cmd").splitlines()
                    if not ln.strip().lower().startswith(("rem", "echo"))]
        check(not any(re.search(r"\bpython(\.exe)?\b", ln, re.I) for ln in commands),
              "the launcher never starts a bare python from PATH")
        if shutil.which("py"):
            env = dict(os.environ)
            del env["STUDIO_PYTHON"]
            r = run(".\\run.cmd test test_smoke", wt, env=env, shell=True)
            check(r.returncode == 0 and "TEST SUITE PASSED" in r.stdout, "with STUDIO_PYTHON unset the launcher uses py -3")
        else:
            print("  (no py launcher on this computer: the launcher's default is not run here)")
    else:
        r = run(["./run.sh"], wt)
        check(r.returncode == 0 and "Python Game" in r.stdout, "run.sh starts the placeholder game")
        r = run(["./run.sh", "playtest", "--seeds", "1-3", "--player", "bot"], wt)
        check(r.returncode == 2 and "not built yet" in r.stdout, "run.sh says the playtest harness is not built, with exit code 2")
        # By its full path, from another folder, as a script or a timer starts it.
        r = run([str(wt / "run.sh"), "test", "test_smoke"], root)
        check(r.returncode == 0 and "TEST SUITE PASSED" in r.stdout,
              f"started from another folder, run.sh still runs the game's own tests: {r.stdout[-200:]}{r.stderr[-200:]}")
        r = run([str(wt / "run.sh")], root)
        check(r.returncode == 0 and "Python Game" in r.stdout, "and still starts the game")
        harness = wt / "tools" / "playtest" / "playtest.py"
        harness.parent.mkdir()
        harness.write_text("import sys\nprint('HARNESS', sys.argv[1:])\nsys.exit(5)\n", encoding="utf-8")
        r = run(["./run.sh", "playtest", "--seeds", "1-3", "--note", "two words", "--out", str(root / "playtest-out" / "batch")], wt)
        shutil.rmtree(harness.parent)
        check(r.returncode == 5 and "HARNESS" in r.stdout and "'two words'" in r.stdout and "batch" in r.stdout,
              f"run.sh runs a playtest harness that is built, hands it every argument whole and passes its exit code on "
              f"(got {r.returncode}: {r.stdout[-200:]})")
        r = run(["./run.sh", "test"], wt, env=dict(os.environ, STUDIO_PYTHON=str(root / "no such folder" / "python3")))
        check(r.returncode == 1 and "check STUDIO_PYTHON" in r.stdout,
              "a STUDIO_PYTHON that is not there stops run.sh, and it does not fall back to another Python")
        r = run(["./run.sh", "test", "test_smoke"], wt, env=dict(os.environ, STUDIO_PYTHON=sys.executable))
        check(r.returncode == 0 and "TEST SUITE PASSED" in r.stdout, "a STUDIO_PYTHON that is there is the Python run.sh uses")
    (wt / "game/core/score.py").write_text('"""Adding up a score."""\n\n\ndef total(points):\n    return sum(points) + 1\n', encoding="utf-8")
    (wt / "tests/test_score.py").write_text(
        "import unittest\n\nfrom game.core.score import total\n\n\nclass ScoreTest(unittest.TestCase):\n"
        "    def test_total_adds_the_points(self):\n        self.assertEqual(total([1, 2, 3]), 6)\n", encoding="utf-8")
    r = runner("test_score")
    check(r.returncode != 0 and "[FAIL] test_score" in r.stdout, "one test file can be run by name, and a wrong answer fails it")
    r = runner("test_smoke")
    check(r.returncode == 0 and "test_score" not in r.stdout, "a name runs that file only")
    r = runner("test_nothing")
    check(r.returncode != 0 and "No such test file" in r.stdout, "an unknown test name is an error")
    (wt / "tests/test_idle.py").write_text("import unittest\n", encoding="utf-8")
    r = runner("test_idle")
    check(r.returncode != 0 and "ran no tests" in r.stdout, "a test file that runs no tests fails")
    (wt / "tests/test_idle.py").write_text(
        "import unittest\n\n\nclass T(unittest.TestCase):\n    @unittest.skip('later')\n"
        "    def test_later(self):\n        pass\n\n    def test_now(self):\n        pass\n", encoding="utf-8")
    r = runner("test_idle")
    check(r.returncode != 0 and "skipped 1 test" in r.stdout, "a skipped test fails its file")
    (wt / "tests/test_idle.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    t0 = time.monotonic()
    r = run([PY, "tools/test_runner.py", "test_idle", "--timeout", "2"], wt)
    check(r.returncode != 0 and "TIMED OUT" in r.stdout and time.monotonic() - t0 < 30, "a test file that hangs is stopped at its timeout")
    (wt / "tests/test_idle.py").unlink()

    (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="A score can be added up."), encoding="utf-8")
    out = gate(repo, "submit")
    check(out["_code"] == 1 and out.get("action") == "fix" and "test_score" in out.get("message", ""),
          f"submit runs the template's tests and hands a failure back: {out.get('action')}")
    (wt / "game/core/score.py").write_text('"""Adding up a score."""\n\n\ndef total(points):\n    return sum(points)\n', encoding="utf-8")
    out = gate(repo, "submit")
    check(out.get("action") == "wait_for_review", f"once the tests pass the task goes to review: {out.get('message')}")
    check(not (repo / "game/core/score.py").exists(), "nothing reaches main before QA")
    out = gate(repo, "next", "--role", "qa")
    check(out.get("action") == "review", "QA is given the review")
    r = runner()
    check(r.returncode == 0, "QA can run the suite in the worktree")
    out = gate(repo, "verdict", "pass", "--notes", "total() adds; the test checks it.")
    check(out.get("action") == "done" and out.get("commit"), f"QA's pass merges the task: {out.get('message')}")
    check((repo / "game/core/score.py").is_file() and (repo / "tests/test_score.py").is_file(), "the task's files are on main")
    check(git(repo, ["status", "--porcelain"]).stdout.strip() == "", "main is clean after the merge")
    check(not wt.exists() and not lock.exists(), "the worktree and the lock are gone")
    check("__pycache__" not in git(repo, ["ls-files"]).stdout, "no Python cache was committed")


def roles(root, repos):
    print("== role files: shared text names no engine")
    for f in (sorted((KIT / "roles").glob("*.md")) + sorted((KIT / "skills").glob("*/SKILL.md"))
              + sorted((KIT / "harnesses").glob("*/roles/*.md"))):
        hit = ENGINE_WORDS.search(text_of(f))
        check(not hit, f"{f.relative_to(KIT).as_posix()} names an engine or its launcher: {hit.group(0) if hit else ''}")

    game_roles = ["design-partner", "producer", "coder", "qa", "playtester", "art-audio"]
    # These checks read the role files as the kit has them, which is the Windows
    # wording, so they render for Windows on every system. What macOS and Linux
    # get is checked further down.
    for name, repo in repos.items():
        print(f"== role files: rendered for a {name} game")
        out = root / f"team-{name}"
        r = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game",
                 "--repo", str(repo), "--out", str(out), "--provider", "anthropic", "--platform", "windows"], KIT)
        if not check(r.returncode == 0, f"{name}: render_roles.py works: {r.stdout}{r.stderr}"):
            continue
        team = json.loads((out / "team.json").read_text(encoding="utf-8"))
        check(team.get("engine") == name, f"{name}: the engine is read from the game's repo")
        for role in game_roles:
            text = text_of(out / role / "AGENTS.md")
            check(text and not PLACEHOLDER_RE.search(text), f"{name}: {role} has no placeholder left")
            check("## Rules every studio agent follows" in text, f"{name}: {role} has the common block")
            check(f"`{repo}\\AGENTS.md`" in text, f"{name}: {role} is sent to the game's own AGENTS.md")
            if (engines.load(name)["dir"] / "roles" / "_common.md").is_file():
                check("## This game's engine" in text, f"{name}: {role} has the engine's notes")
        coder = text_of(out / "coder" / "AGENTS.md")
        check("run.cmd test" in coder, f"{name}: the Coder is told its test command by the engine notes")

    if "python" in repos:
        for role in game_roles:
            hit = GODOT_WORDS.search(text_of(root / "team-python" / role / "AGENTS.md"))
            check(not hit, f"python: the {role} role file mentions {hit.group(0) if hit else ''}")
    if "godot" in repos:
        out = root / "team-godot"
        check("min_checks" in text_of(out / "qa" / "AGENTS.md"), "godot: QA still checks min_checks")
        check("Playtest.tscn" in text_of(out / "playtester" / "AGENTS.md"), "godot: the Playtester still knows the harness scene")
        check("Never run Godot (`run.cmd` in any form) in the main checkout." in text_of(out / "producer" / "AGENTS.md"),
              "godot: every role is still told never to run Godot in the main checkout")
        check("unittest" not in text_of(out / "coder" / "AGENTS.md"), "godot: no Python template text in a Godot role file")

    print("== routines.json: a setting only one harness has is under that harness's name")

    def stray(node, inside=False):
        if isinstance(node, dict):
            return [k for k in node if k in OPENBOT_SETTINGS and not inside] + [
                s for k, v in node.items() for s in stray(v, inside or k == "openbot")]
        return [s for v in node for s in stray(v, inside)] if isinstance(node, list) else []

    spec = json.loads(text_of(KIT / "routines.json"))
    check(stray(spec) == [], f"routines.json keeps OpenBot's settings under \"openbot\": {stray(spec)}")
    check(stray({"roles": {"x": {"computerUse": True, "openbot": {"runIn": "thread"}}}}) == ["computerUse"],
          "and that check sees one that is not")

    check(set(render_roles.MOVED["openbot"]) == set(OPENBOT_SETTINGS), "the render looks for every OpenBot setting in its old place")
    try:
        render_roles.check_spec(json.loads(text_of(KIT / "routines.json")))
        message = ""
    except ValueError as e:
        message = str(e)
    check(message == "", f"the kit's own routines.json is accepted: {message}")
    bad_shapes = [(f"{key} on a role", lambda s, key=key: s["roles"]["qa"].update({key: True}), f"{key} on qa") for key in OPENBOT_SETTINGS]
    bad_shapes += [
        ("a setting on a routine", lambda s: s["roles"]["coder"]["routines"][0].update(limitPolicy="skip"),
         "limitPolicy on coder's routine \"{{GAME_SLUG}}: work the queue\""),
        ("two settings on a studio role", lambda s: s["studio_roles"]["game-manager"].update(computerUse=True, runIn="thread"),
         "computerUse and runIn on game-manager"),
        ("a setting straight under defaults", lambda s: s["defaults"].update(computerUse=False), 'computerUse on "defaults"'),
        ("openbot on a role that is no object", lambda s: s["roles"]["qa"].update(openbot=True), '"openbot" on qa must be an object'),
        ("defaults that are no object", lambda s: s.update(defaults="x"), '"defaults" must be an object'),
        ("a harness under defaults that is no object", lambda s: s["defaults"].update(openbot="x"), '"openbot" on "defaults" must be an object'),
        ("agent defaults that are no object", lambda s: s["defaults"]["openbot"].update(agent=[1]), '"agent" under "defaults", "openbot" must be'),
        ("a note among the roles", lambda s: s["roles"].update(_about="text"), "(accepted)"),
        ("no studio roles", lambda s: s.update(studio_roles=None), "(accepted)"),
        ("a studio role with no routines", lambda s: s["studio_roles"]["game-manager"].update(routines=None), "(accepted)"),
    ]
    for what, change, said in bad_shapes:
        changed = json.loads(text_of(KIT / "routines.json"))
        change(changed)
        try:
            render_roles.check_spec(changed)
            message = "(accepted)"
        except ValueError as e:
            message = str(e)
        except Exception as e:  # a traceback for the person who edited the file
            message = f"(crashed: {type(e).__name__})"
        check(said in message, f"routines.json with {what} is accepted, or refused with a message that says where: {message}")
    # The whole render, on a file with a setting in the old place: a message, and no file.
    spec_text, argv, said = render_roles.Path.read_text, sys.argv, io.StringIO()
    old_file = json.loads(text_of(KIT / "routines.json"))
    old_file["defaults"]["computerUse"] = False
    render_roles.Path.read_text = lambda self, *a, **k: (json.dumps(old_file) if self.name == "routines.json"
                                                         else spec_text(self, *a, **k))
    sys.argv = ["render_roles.py", "--name", "X", "--slug", "x", "--repo", str(root / "no-such-repo"), "--out",
                str(root / "team-old-file"), "--engine", "python", "--provider", "anthropic", "--harness", "openbot"]
    try:
        with contextlib.redirect_stdout(said):
            code = render_roles.main()
    finally:
        render_roles.Path.read_text, sys.argv = spec_text, argv
    check(code == 1 and "computerUse on" in said.getvalue() and not (root / "team-old-file").exists(),
          f"a render from such a file stops with that message and writes nothing: {said.getvalue()[:160]}")
    skill = " ".join(text_of(KIT / "harnesses" / "openbot" / "skills" / "spin-up-game" / "SKILL.md").split())
    check(all(w in skill for w in ("`openbot` says `\"computerUse\": false`", "`openbot` says `\"computerUse\": true`",
                                   "`openbot` says `\"channel_lead\": true`", "that the routine's `openbot` gives",
                                   "`--harness openbot`", "render the team's files again (step 4)",
                                   "says `\"harness\": \"openbot\"`", "still has none, stop and tell the designer",
                                   "will not wake these agents", "Tell the designer what both files say")),
          "the spin-up skill reads each OpenBot setting from where team.json has it, and renders again when it is not there")

    print("== role files: what only one harness has is in that harness's folder")
    named = sorted(p.relative_to(KIT).as_posix() for folder in ("roles", "skills") for p in (KIT / folder).rglob("*.md")
                   if "openbot" in text_of(p).lower())
    check(named == [], f"no role file and no skill in the kit's skills/ names OpenBot: {named}")
    ours = sorted(p.parent.name for p in (KIT / "skills").glob("*/SKILL.md"))
    theirs = sorted(p.parent.name for p in (KIT / "harnesses").glob("*/skills/*/SKILL.md"))
    check(theirs == ["install-kit-skills-on-agents", "spin-up-game"] and ours and not set(ours) & set(theirs),
          f"the two skills that use OpenBot's tools are in its folder, and no skill name is used twice: {ours} {theirs}")
    gm = " ".join(text_of(KIT / "roles" / "game-manager.md").replace("routines.json", "").lower().split())
    check(gm.count('"building a team" below') == 3
          and not any(w in gm for w in ("channel", "routine", "sidebar", "section:", "computer use", "connector", "spin-up-game",
                                        "in the app", "setup_team")),
          "the Game Manager's role file has the outline of a spin-up, and leaves how a team is built to the harness notes")
    listed = json.loads(text_of(KIT / "routines.json"))
    check(listed["studio_roles"]["game-manager"]["openbot"].get("skills") == theirs[::-1]
          and listed["studio_roles"]["game-manager"]["skills"] == []
          and not any(s in theirs for r in list(listed["roles"].values()) + list(listed["studio_roles"].values()) for s in r["skills"]),
          "routines.json lists those two for the Game Manager under OpenBot's name, and for no role outside it")
    # Each command the plain notes give the Game Manager names a script the kit has, with flags it takes.
    note = text_of(KIT / "harnesses" / "plain" / "roles" / "game-manager.md")
    commands = [m for m in re.finditer(r'^\s+py -3 "\{\{KIT\}\}\\([^"]+)"(.*)$', note, re.M)]
    check(len(commands) == 5, f"the plain notes give the Game Manager five commands of the kit's own: {len(commands)}")
    for m in commands:
        script, rest = KIT / m.group(1).replace("\\", "/"), m.group(2).split()
        words = [w for w in rest[:2] if re.fullmatch(r"[a-z]+", w)]
        flags = [w for w in rest if w.startswith("--")]
        said = run([PY, str(script), *words, "--help"], KIT).stdout if script.is_file() else ""
        check(script.is_file() and all(f in said for f in flags) and (flags or script.name == "engines.py"),
              f"the plain notes' command {script.name} {' '.join(words)} is one the script takes: {flags}")
    # The one list of skills a role gets: its own, the harness's and the game's, each once, the game's folder first.
    extras = root / "a-game"
    for name in ("work-task", "its-own"):
        (extras / "skills" / name).mkdir(parents=True)
        (extras / "skills" / name / "SKILL.md").write_text("x", encoding="utf-8")
    role = {"skills": ["work-task", "review-task", "work-task"], "openbot": {"computerUse": True, "skills": ["spin-up-game", "review-task"]}}
    names, paths = render_roles.skills_for("coder", role, "openbot", extras, ["its-own", "spin-up-game"])
    check(names == ["work-task", "review-task", "spin-up-game", "its-own"] and role["openbot"] == {"computerUse": True}
          and [Path(paths[n]).parent for n in names] == [extras / "skills", KIT / "skills", KIT / "harnesses" / "openbot" / "skills",
                                                         extras / "skills"],
          f"a role's skills come out once each, the game's own folder first, then the harness's, then the kit's: {names}")
    check(render_roles.skills_for("x", {"skills": None, "openbot": {"skills": None}}, "openbot", None) == ([], {}),
          "a role with no skills at all has none")
    for what, role, want in (("an empty text for a harness's skills", {"openbot": {"skills": ""}}, '"skills" under "openbot" on x must be a list'),
                             ("a number for a role's skills", {"skills": 0}, "skills on x must be a list"),
                             ("a harness's skill in the role's own list", {"skills": ["spin-up-game"]}, "it is in harnesses/openbot/skills/"),
                             ("a skill name that is a path", {"skills": ["../skills/work-task"]}, "a skill is named by its folder"),
                             ("a skill name that is a pattern", {"skills": ["*"]}, "skill * for x has no SKILL.md in the kit")):
        try:
            render_roles.skills_for("x", role, "command", None) if "skills" in role else render_roles.skills_for("x", role, "openbot", None)
            message = "(accepted)"
        except ValueError as e:
            message = str(e)
        check(message.endswith(want) if "*" in want else want in message,
              f"routines.json with {what} is refused with a message that says where: {message}")
    check(all(render_roles.plain_name(n) for n in ("work-task", "my skill", "_under", ".hidden", "caf\u00e9-skill", "Skill.v2", "a..b"))
          and not any(render_roles.plain_name(n) for n in ("", ".", "..", "a/b", "a\\b", "..\\a", "C:a", "/a")),
          "a skill's name is any one folder's name, and nothing that could lead out of the folder it is looked for in")
    for extra in ([3], "its-own"):
        try:
            render_roles.skills_for("x", {}, "command", extras, extra)
            message = "(accepted)"
        except ValueError as e:
            message = str(e)
        check("game.json: skills_extra on x must be a list" in message, f"a game's extra skills in the wrong shape are refused: {message}")
    check(render_roles.skills_for("x", {}, "command", extras, None) == ([], {}), "a game with no extra skills for a role adds none")
    # A skill listed under a harness's name in the wrong shape, or with no folder: a message, and no file.
    for what, value, want in (("a skill that is not a list", "spin-up-game", '"skills" under "openbot" on game-manager must be a list'),
                              ("a skill no folder has", ["no-such-skill"], "skill no-such-skill for game-manager has no SKILL.md")):
        spec_text, argv, said = render_roles.Path.read_text, sys.argv, io.StringIO()
        changed = json.loads(text_of(KIT / "routines.json"))
        changed["studio_roles"]["game-manager"]["openbot"]["skills"] = value
        render_roles.Path.read_text = lambda self, *a, **k: (json.dumps(changed) if self.name == "routines.json"
                                                             else spec_text(self, *a, **k))
        out = root / f"team-bad-skill-{len(want)}"
        sys.argv = ["render_roles.py", "--studio-only", "--out", str(out), "--provider", "anthropic", "--harness", "openbot"]
        try:
            with contextlib.redirect_stdout(said):
                code = render_roles.main()
        finally:
            render_roles.Path.read_text, sys.argv = spec_text, argv
        check(code == 1 and want in json.loads(said.getvalue())["message"] and not out.exists(),
              f"routines.json with {what} under a harness's name stops the render with a message: {said.getvalue()[:160]}")

    print("== role files: how a run ends quietly is the harness's to say")
    # The runner has to know the reply it looks for, so only the tool's name is kept out of it.
    shared = sorted((KIT / "roles").glob("*.md")) + sorted((KIT / "skills").glob("*/SKILL.md")) + [KIT / "routines.json"]
    for f in shared + [KIT / "tools" / "runner" / "run_role.py"]:
        check("routine_no_update" not in text_of(f) and (f not in shared or "[[no-update]]" not in text_of(f)),
              f"{f.relative_to(KIT).as_posix()} leaves how a run ends quietly to the harness notes")
    quiet_roles = [r for r in game_roles
                   if "end the run quietly" in " ".join(text_of(KIT / "roles" / f"{r}.md").lower().split())]
    check(set(quiet_roles) >= {"producer", "coder", "qa", "playtester"}, "the roles with scheduled runs say to end a quiet run quietly")
    section = render_roles.QUIET_SECTION
    for f in shared[:-1]:  # every role file and skill: each "end the run quietly" names the section that says how
        flat = " ".join(text_of(f).lower().split())
        check(flat.count("end the run quietly") <= flat.count(f'"{section.lower()}"'),
              f"{f.relative_to(KIT).as_posix()} names the section \"{section}\" wherever it says to end the run quietly")
    folders = sorted(d.name for d in (KIT / "harnesses").iterdir() if d.is_dir())
    check("plain" in folders and set(folders) - {"plain"} <= set(kit_config.HARNESSES),
          f"harnesses/ has plain/ and a folder only for a harness the kit knows: {folders}")
    for d in folders:
        check(f"## {section}" in text_of(KIT / "harnesses" / d / "roles" / "_common.md").splitlines(),
              f"harnesses/{d}/roles/_common.md has the section the roles point at")
    pointer = 'Nothing to report. End the run quietly (see "Ending a run\n   quietly" below).\n'
    check(render_roles.points_nowhere(pointer) and not render_roles.points_nowhere(pointer + f"\n## {section}\n\nReply.\n")
          and not render_roles.points_nowhere(pointer + f"\n### {section.upper()} \n")
          and render_roles.points_nowhere(pointer + f"\n```\n## {section}\n```\n")
          and render_roles.points_nowhere(pointer + f"\n~~~\n## {section}\n~~~\n")
          and not render_roles.points_nowhere(pointer + f"\n```py -3 x.py```\n\n## {section}\n")
          and not render_roles.points_nowhere("A role with no scheduled run.\n"),
          "render_roles.py can tell a role file that points at a section it was not given")
    # The whole render, with notes that bring nothing: it must stop, and leave no file behind.
    notes, argv, said = render_roles.harness_notes, sys.argv, io.StringIO()
    render_roles.harness_notes = lambda *a: ""
    sys.argv = ["render_roles.py", "--name", "X", "--slug", "x", "--repo", str(root / "no-such-repo"), "--out",
                str(root / "team-no-notes"), "--engine", "python", "--provider", "anthropic", "--harness", "command"]
    try:
        with contextlib.redirect_stdout(said):
            code = render_roles.main()
    finally:
        render_roles.harness_notes, sys.argv = notes, argv
    check(code == 1 and section in said.getvalue() and "harnesses/plain/roles/" in said.getvalue()
          and not (root / "team-no-notes").exists(),
          f"a render whose notes lack the section stops, names the folder, and writes nothing: {said.getvalue()[:200]}")
    team_section = render_roles.TEAM_SECTION
    pointer = 'Build the team from those files, the way "Building a\n   team" below says.\n'
    check(render_roles.SECTIONS == (section, team_section)
          and render_roles.points_nowhere(pointer, team_section) and not render_roles.points_nowhere(pointer)
          and not render_roles.points_nowhere(pointer + f"\n## {team_section}\n", team_section)
          and render_roles.points_nowhere(pointer + f"\n## {section}\n", team_section),
          "render_roles.py tells the two sections a role may point at apart")
    for d in folders:
        check(f"## {team_section}" in text_of(KIT / "harnesses" / d / "roles" / "game-manager.md").splitlines(),
              f"harnesses/{d}/roles/game-manager.md has the section the Game Manager's role points at")
    notes, argv, said = render_roles.harness_notes, sys.argv, io.StringIO()
    render_roles.harness_notes = lambda harness, role, common: "" if role == "game-manager" else notes(harness, role, common)
    sys.argv = ["render_roles.py", "--studio-only", "--out", str(root / "team-no-team-notes"), "--provider", "anthropic",
                "--harness", "openbot"]
    try:
        with contextlib.redirect_stdout(said):
            code = render_roles.main()
    finally:
        render_roles.harness_notes, sys.argv = notes, argv
    message = json.loads(said.getvalue())["message"] if code == 1 else ""
    check(f'game-manager.md names the section "{team_section}"' in message
          and "harnesses/openbot/roles/" in message and not (root / "team-no-team-notes").exists(),
          f"a studio render whose notes lack that section stops, names the folder, and writes nothing: {said.getvalue()[:200]}")
    spec = json.loads(text_of(KIT / "routines.json"))["roles"]
    for role in ("producer", "coder", "qa", "playtester"):
        check(any("end the run quietly, the way your AGENTS.md says" in r["instruction"] for r in spec[role].get("routines", [])),
              f"{role}: a routine still says to end a run with nothing to report quietly")
    for skill in ("work-task", "review-task", "run-playtest"):
        check("end the run quietly" in " ".join(text_of(KIT / "skills" / skill / "SKILL.md").lower().split()),
              f"the skill {skill} still says to end a run with nothing to report quietly")
    check("unless your rules, a skill or a routine say to end it quietly" in " ".join(text_of(KIT / "roles" / "_common.md").split()),
          "the common block's one-line rule makes room for a quiet run, in the section's own words")
    check("the harness notes" in " ".join(text_of(KIT / "roles" / "game-manager.md").split()),
          "the Game Manager's recipe for an AGENTS.md names the harness notes")
    plain = "reply with\nexactly `[[no-update]]` and nothing else"
    for harness in kit_config.HARNESSES:
        said, never = ("call the\n`routine_no_update` tool", None) if harness == "openbot" else (plain, "routine_no_update")
        out = root / f"team-harness-{harness}"
        r = run([PY, str(KIT / "render_roles.py"), "--name", "Quiet", "--slug", "quiet", "--repo", str(root / "no-such-repo"),
                 "--out", str(out), "--engine", "python", "--studio", "--provider", "anthropic", "--harness", harness,
                 "--platform", "windows"], KIT)
        if not check(r.returncode == 0, f"{harness}: render_roles.py works with --harness: {r.stdout}{r.stderr}"):
            continue
        team = json.loads((out / "team.json").read_text(encoding="utf-8"))
        check(team["harness"] == harness, f"{harness}: team.json records the harness the files were written for")
        agents = {r["role"]: r for r in team["roles"] + team["studio_roles"]}
        routines = {x["name"].split(": ")[-1]: x for r in team["roles"] for x in r["routines"]}
        if harness == "openbot":
            got = {name: r.get("openbot") for name, r in agents.items()}
            want = {name: {"computerUse": name in ("producer", "game-manager", "design-partner-studio")} for name in agents}
            want["producer"]["channel_lead"] = True
            check(got == want, f"openbot: every agent has its Computer Use setting, the default where the role gives none: {got}")
            check(len(routines) == 5 and all(x.get("openbot", {}).get("runIn") == "thread" for x in routines.values())
                  and routines["review"]["openbot"] == {"runIn": "thread", "limitPolicy": "wait", "missedPolicy": "run-once"}
                  and routines["weekly playtest"]["openbot"] == {"runIn": "thread", "limitPolicy": "skip", "missedPolicy": "skip"},
                  "openbot: every routine has how it runs, the default where the routine gives none")
        else:
            check(keys_of(team) & set(OPENBOT_SETTINGS + ("openbot",)) == set() and len(routines) == 5,
                  f"{harness}: team.json carries no setting that only OpenBot has: "
                  f"{sorted(keys_of(team) & set(OPENBOT_SETTINGS + ('openbot',)))}")
        for role in game_roles:
            text = text_of(out / role / "AGENTS.md")
            check(text.count("## Ending a run quietly") == 1 and said in text and "[[no-update]]" in text
                  and not (never and never in text) and not PLACEHOLDER_RE.search(text),
                  f"{harness}: {role} is told how a run ends quietly on this harness, and only this one")
            at = [text.find(h) for h in ("## Rules every studio agent follows", "## Ending a run quietly", "## This game's engine")]
            check(-1 < at[0] < at[1] < at[2], f"{harness}: {role} has the harness notes after the common block, before the engine's")
            pointers = [m.start() for m in re.finditer(r'"Ending\s+a\s+run\s+quietly"\s+below', text)]
            check(all(i < at[1] for i in pointers) and (bool(pointers) == (role in quiet_roles)),
                  f"{harness}: every \"below\" in {role} is above the section it points at")
        for role in ("game-manager", "design-partner-studio"):
            check(text_of(out / role / "AGENTS.md").strip() and "## Ending a run quietly" not in text_of(out / role / "AGENTS.md"),
                  f"{harness}: the studio role {role} gets no per-game harness notes")
        manager, gm = agents["game-manager"], text_of(out / "game-manager" / "AGENTS.md")
        # The words are looked for in the notes as the kit has them. This computer's folders can have any name,
        # so the page is only checked for having those notes, with its two paths filled in.
        at, note = gm.find("## Building a team"), text_of(render_roles.notes_folder(harness) / "game-manager.md")
        flat = " ".join(note.lower().split())
        filled = note.replace("{{KIT}}", str(KIT)).replace("{{SHARED_ROOT}}", str(kit_config.load()["shared_dir"]))
        check(" ".join(filled.split()) in " ".join(gm[at:].split()) and not PLACEHOLDER_RE.search(filled),
              f"{harness}: the Game Manager's page ends with this harness's notes for it, with the paths filled in")
        pointers = [m.start() for m in re.finditer(r'"Building\s+a\s+team"\s+below', gm)]
        check(gm.count("## Building a team") == 1 and len(pointers) == 3 and all(i < at for i in pointers)
              and not PLACEHOLDER_RE.search(gm) and "## Building a team" not in text_of(out / "design-partner-studio" / "AGENTS.md"),
              f"{harness}: the Game Manager, and nobody else, is told how a team is built, below every pointer to it")
        theirs = KIT / "harnesses" / "openbot" / "skills"
        if harness == "openbot":
            check(all(w in flat for w in ("follow the skill `spin-up-game` step by step", "create the section, then the six agents",
                                          "create the game's channel with the producer as lead", "set computer use",
                                          "delete its routines and archive its channel", "your own section is game dev"))
                  and "setup_team.py" not in gm,
                  "openbot: the Game Manager builds a team with OpenBot's tools and the spin-up skill")
            check(manager["skills"] == ["spin-up-game", "install-kit-skills-on-agents"]
                  and manager["skill_paths"] == {s: str(theirs / s) for s in manager["skills"]}
                  and all((Path(p) / "SKILL.md").is_file() for p in manager["skill_paths"].values()),
                  f"openbot: the Game Manager gets the two skills only OpenBot can use, from its folder: {manager['skill_paths']}")
        else:
            check(all(w in flat for w in ("setup_team.py\" --name", "new_game.py\" <slug>", "games check --slug", "games add --slug",
                                          "do not run it yourself", "remove-timers.cmd", "what `setup_team.py` printed under",
                                          "has a `commit` and that does not start with `committed`", "`{{shared_root}}\\<slug>\\team`",
                                          "with no `commit` there, the file is committed as it stands",
                                          "and commits that change on the game's main branch"))
                  and not any(w in flat for w in ("openbot", "spin-up-game", "channel", "computer use", "connector")),
                  f"{harness}: the Game Manager builds a team with the kit's own scripts, and is told of no OpenBot tool")
            check(manager["skills"] == [] and manager["skill_paths"] == {},
                  f"{harness}: the Game Manager gets no skill that only OpenBot can use: {manager['skill_paths']}")
        check(all(Path(p).parent == KIT / "skills" and (Path(p) / "SKILL.md").is_file()
                  for name in game_roles for p in agents[name]["skill_paths"].values())
              and all(set(a["skills"]) == set(a["skill_paths"]) and "skills" not in (a.get(harness) or {}) for a in agents.values()),
              f"{harness}: every role has one list of skills, each with its folder, and the per-game roles' are the kit's own")
    print("== role files and skills: rendered for macOS and Linux")
    # The same team twice: once for each kind of computer. Only the kit's own
    # words may differ, so this computer's paths are taken out before looking.
    shared_root = kit_config.load()["shared_dir"]
    for name, repo in repos.items():
        win, px = root / f"team-{name}-as-windows", root / f"team-{name}-as-posix"
        made = {}
        for platform, out in (("windows", win), ("posix", px)):
            made[platform] = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game",
                                  "--repo", str(repo), "--out", str(out), "--provider", "anthropic", "--harness", "command",
                                  "--studio", "--platform", platform], KIT)
        if not check(all(r.returncode == 0 for r in made.values()), f"{name}: render_roles.py works with --platform"):
            continue
        here = sorted({str(KIT), str(repo), str(repo.parent / f"{repo.name}-worktrees"), str(shared_root / f"{name}-game"),
                       str(shared_root), str(kit_config.load()["projects_dir"])}, key=len, reverse=True)

        def bare(text):
            for n, path in enumerate(here):
                text = text.replace(path, f"<path{n}>")
            return text
        roles = sorted(p.name for p in px.iterdir() if (p / "AGENTS.md").is_file())
        windows_words = re.compile(r"py -3|pyw -3|\\|\.cmd\b|PowerShell|/belownormal|\.exe\b|cmd /c|schtasks|setx")

        def windows_left(team_dir):
            """Lines of a team folder's role files and skills that still give a Windows command or a backslash."""
            left = []
            for f in sorted(p for p in team_dir.rglob("*") if p.is_file() and p.name != "team.json"):
                text = bare(text_of(f)).replace(render_roles.POSIX_NOTE, "")
                left += [f"{f.relative_to(team_dir).as_posix()}: {ln.strip()[:80]}" for ln in text.splitlines()
                         if windows_words.search(ln)]
            return left
        left = windows_left(px)
        check(len(roles) == 8 and not left,
              f"{name}: rendered for macOS and Linux, no role file or skill gives a Windows command or path: {left[:4]}")
        for harness in kit_config.HARNESSES:
            if harness == "command":
                continue  # the render above
            other = root / f"team-{name}-as-posix-{harness}"
            r = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game", "--repo", str(repo),
                     "--out", str(other), "--provider", "anthropic", "--harness", harness, "--studio", "--platform", "posix"], KIT)
            left = windows_left(other) if r.returncode == 0 else [r.stdout[-200:]]
            check(r.returncode == 0 and (other / "game-manager" / "AGENTS.md").is_file() and not left,
                  f"{name}: the same holds for the harness \"{harness}\", its own notes and skills included: {left[:4]}")
        plain, mine = root / f"team-{name}-as-this-computer", win if os.name == "nt" else px
        r = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game", "--repo", str(repo),
                 "--out", str(plain), "--provider", "anthropic", "--harness", "command", "--studio"], KIT)
        check(r.returncode == 0 and all((plain / x / "AGENTS.md").read_bytes() == (mine / x / "AGENTS.md").read_bytes() for x in roles)
              and (plain / "skills").exists() == (os.name != "nt"),
              f"{name}: with no --platform the files are the ones for the computer the render runs on")
        check(all(text_of(px / r / "AGENTS.md").count(render_roles.POSIX_NOTE) == 1 for r in roles)
              and not any("## On macOS and Linux" in text_of(win / r / "AGENTS.md") for r in roles),
              f"{name}: each role is told once how to read a game's own Windows-worded files, and no role is told so on Windows")
        coder, manager = bare(text_of(px / "coder" / "AGENTS.md")), bare(text_of(px / "game-manager" / "AGENTS.md"))
        check('python3 "<path' in coder and "/tools/studio/studio_task.py" in coder and "./run.sh test" in coder
              and "timers.sh" in manager and "remove-timers.sh" in manager and "inbox.sh" in text_of(px / "producer" / "AGENTS.md"),
              f"{name}: the commands a role is given are the ones that work there: python3, run.sh, timers.sh, inbox.sh")
        team_px = json.loads(text_of(px / "team.json"))
        team_win = json.loads(text_of(win / "team.json"))
        kit_skills = sorted({s for r in team_px["roles"] + team_px["studio_roles"] for s in r["skills"]})
        check(kit_skills and all(r["skill_paths"] == {s: str(px / "skills" / s) for s in r["skills"]}
                                 for r in team_px["roles"] + team_px["studio_roles"])
              and sorted(p.name for p in (px / "skills").iterdir() if p.is_dir()) == kit_skills
              and json.loads(text_of(px / "skills" / render_roles.SKILLS_LIST) or "0") == kit_skills
              and all(os.path.isabs(p) for r in team_px["roles"] for p in r["skill_paths"].values())
              and all((px / "skills" / s / "SKILL.md").is_file() for s in kit_skills),
              f"{name}: for macOS and Linux the kit's skills are written out beside the role files, and team.json installs them from there")
        check(not (win / "skills").exists()
              and all(Path(p).parent == KIT / "skills" for r in team_win["roles"] for p in r["skill_paths"].values()),
              f"{name}: for Windows the skills are installed from the kit as they are, and none is written out")
        playtest = text_of(px / "skills" / "run-playtest" / "SKILL.md")
        check('nice -n 10 PLAYTEST --seeds 1-20 --player bot --out "<shared>/playtest/' in playtest and "in cmd" not in playtest,
              f"{name}: the low-priority playtest batch is started with nice, not with cmd's start")
        source = text_of(KIT / "skills" / "work-task" / "SKILL.md").replace("\r\n", "\n")
        check(text_of(px / "skills" / "work-task" / "SKILL.md") == render_roles.posix_text(source) != source
              and b"\r" not in (px / "skills" / "work-task" / "SKILL.md").read_bytes(),
              f"{name}: a skill written out is the kit's own, changed by posix_text and by nothing else")
        # Rendered again. One skill was changed by hand, one was written by an earlier render and is no
        # longer anybody's, and one folder is a person's own: it is not on the render's list.
        (px / "skills" / "no-longer-listed").mkdir(parents=True, exist_ok=True)
        (px / "skills" / "a-persons-own").mkdir(parents=True, exist_ok=True)
        (px / "skills" / "a-persons-own" / "SKILL.md").write_bytes(b"mine\n")
        (px / "skills" / render_roles.SKILLS_LIST).write_text(json.dumps(kit_skills + ["no-longer-listed", "../../outside"]),
                                                              encoding="utf-8")
        (root / "outside").mkdir(exist_ok=True)
        before = {f: f.stat().st_mtime_ns for f in (px / "skills").rglob("*") if f.is_file() and f.name != render_roles.SKILLS_LIST}
        (px / "skills" / "work-task").mkdir(parents=True, exist_ok=True)
        (px / "skills" / "work-task" / "SKILL.md").write_text("changed by hand\n", encoding="utf-8")
        again = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game",
                     "--repo", str(repo), "--out", str(px), "--provider", "anthropic", "--harness", "command",
                     "--studio", "--platform", "posix"], KIT)
        after = {f: f.stat().st_mtime_ns for f in (px / "skills").rglob("*") if f.is_file() and f.name != render_roles.SKILLS_LIST}
        moved = sorted(f.parent.name for f in after if before.get(f) != after[f])
        check(again.returncode == 0 and moved == ["work-task"] and not (px / "skills" / "no-longer-listed").exists()
              and text_of(px / "skills" / "work-task" / "SKILL.md") == render_roles.posix_text(source),
              f"{name}: rendered again, a skill that differs is put right, one the render wrote and no role lists now is "
              f"taken away, and the rest are not touched: {moved}")
        check(text_of(px / "skills" / "a-persons-own" / "SKILL.md") == "mine\n" and (root / "outside").is_dir()
              and json.loads(text_of(px / "skills" / render_roles.SKILLS_LIST) or "0") == kit_skills,
              f"{name}: a folder the render did not write is left alone, and so is a path somebody put on its list")
        r = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game", "--repo", str(repo),
                 "--out", f"team-{name}-relative", "--provider", "anthropic", "--harness", "command", "--platform", "posix"], root)
        there = json.loads(text_of(root / f"team-{name}-relative" / "team.json") or "{}").get("roles") or [{}]
        check(r.returncode == 0 and there[2].get("skill_paths") and all(os.path.isabs(p) and (Path(p) / "SKILL.md").is_file()
                                                                        for p in there[2]["skill_paths"].values()),
              f"{name}: with a relative --out, team.json still gives each written-out skill's whole path")
        # A folder that already has a skill of the same name, such as the kit itself or an agent's home folder.
        taken = root / f"team-{name}-taken"
        (taken / "skills" / "work-task").mkdir(parents=True)
        (taken / "skills" / "work-task" / "SKILL.md").write_bytes(b"somebody else's\n")
        r = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game", "--repo", str(repo),
                 "--out", str(taken), "--provider", "anthropic", "--harness", "command", "--studio", "--platform", "posix"], KIT)
        check(r.returncode != 0 and "work-task" in r.stdout and "Nothing was written" in r.stdout
              and sorted(p.relative_to(taken).as_posix() for p in taken.rglob("*")) == ["skills", "skills/work-task",
                                                                                         "skills/work-task/SKILL.md"]
              and text_of(taken / "skills" / "work-task" / "SKILL.md") == "somebody else's\n",
              f"{name}: an --out that already has a skill of that name stops the render, and nothing in it is changed: {r.stdout[-200:]}")
        r = run([PY, str(KIT / "render_roles.py"), "--name", f"{name.title()} Game", "--slug", f"{name}-game", "--repo", str(repo),
                 "--out", str(taken), "--provider", "anthropic", "--harness", "command", "--studio", "--platform", "windows"], KIT)
        check(r.returncode == 0 and text_of(taken / "skills" / "work-task" / "SKILL.md") == "somebody else's\n"
              and not (taken / "skills" / render_roles.SKILLS_LIST).exists(),
              f"{name}: for Windows the same folder is fine, since no skill is written out")
    t = render_roles.posix_text
    check(t('`py -3 "{{REPO}}\\tools\\studio\\studio_task.py" status`') == '`python3 "{{REPO}}/tools/studio/studio_task.py" status`'
          and t("pyw -3 x.py, then py -3 -m game, then py -3 - <<EOF") == "python3 x.py, then python3 -m game, then python3 - <<EOF"
          and t("`.\\run.cmd test` or `./run.cmd test` or `run.cmd shot` or {{REPO}}\\run.cmd") ==
          "`./run.sh test` or `./run.sh test` or `./run.sh shot` or {{REPO}}/run.sh"
          and t("run `timers.cmd`, `remove-timers.cmd`, `inbox.cmd`") == "run `timers.sh`, `remove-timers.sh`, `inbox.sh`"
          and t("tasks\\completed\\*\\media\\ and ...\\gen_image.py") == "tasks/completed/*/media/ and .../gen_image.py"
          and t("copy.py and happy -3 and overrun.cmdline") == "copy.py and happy -3 and overrun.cmdline",
          "posix_text changes the launcher, the .cmd files and the path separators, and leaves words that only look like them")
    src, target = root / "a-skill", root / "a-skill-out"
    (src / "scripts" / "__pycache__").mkdir(parents=True)
    (src / "SKILL.md").write_bytes(b"Run `py -3 scripts\\go.py`.\r\n")
    (src / "scripts" / "go.py").write_bytes(b"print('py -3 a\\b')\r\n")
    (src / "scripts" / "icon.png").write_bytes(bytes(range(256)))
    (src / "scripts" / "__pycache__" / "go.pyc").write_bytes(b"x")
    os.chmod(src / "scripts" / "go.py", 0o755)
    render_roles.sync_skill(src, target)
    got = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    check(got == ["SKILL.md", "scripts/go.py", "scripts/icon.png"] and (target / "SKILL.md").read_bytes() == b"Run `python3 scripts/go.py`.\n"
          and (target / "scripts" / "go.py").read_bytes() == (src / "scripts" / "go.py").read_bytes()
          and (target / "scripts" / "icon.png").read_bytes() == bytes(range(256))
          and (os.name == "nt" or os.stat(target / "scripts" / "go.py").st_mode & 0o777 == 0o755),
          f"a skill written out has its .md files changed and every other file as it was, a script still a program: {got}")
    (src / "scripts" / "icon.png").unlink()
    render_roles.sync_skill(src, target)
    check(not (target / "scripts" / "icon.png").exists() and (target / "scripts" / "go.py").is_file(),
          "a file taken out of a kit skill is taken out of the one written out")
    # A game's own additions are a person's words for one game: they are not changed.
    own = root / "own-additions"
    (own / "roles").mkdir(parents=True)
    (own / "skills" / "its-own").mkdir(parents=True)
    (own / "roles" / "coder.md").write_text("## Ours\n\nRun `py -3 ours\\tool.py`.\n", encoding="utf-8")
    (own / "skills" / "its-own" / "SKILL.md").write_text("---\nname: its-own\n---\nRun `py -3 ours\\tool.py`.\n", encoding="utf-8")
    (own / "game.json").write_text(json.dumps({"roles": {"coder": {"skills_extra": ["its-own"]}}}), encoding="utf-8")
    kit_was, argv, said = render_roles.KIT, sys.argv, io.StringIO()
    out = root / "team-own-additions"
    try:
        # games/<slug>/ is looked for in the kit, so the kit is stood in for by a folder that has one.
        stand_in = root / "kit-with-a-game"
        for part in ("roles", "skills", "harnesses", "scaffold"):
            shutil.copytree(KIT / part, stand_in / part, ignore=shutil.ignore_patterns("files"))
        shutil.copyfile(KIT / "routines.json", stand_in / "routines.json")
        shutil.copytree(own, stand_in / "games" / "own-game")
        render_roles.KIT = stand_in
        sys.argv = ["render_roles.py", "--name", "Own Game", "--slug", "own-game", "--repo", str(repos["python"]), "--out", str(out),
                    "--provider", "anthropic", "--harness", "command", "--engine", "python", "--platform", "posix"]
        with contextlib.redirect_stdout(said):
            code = render_roles.main()
    finally:
        render_roles.KIT, sys.argv = kit_was, argv
    coder = json.loads(text_of(out / "team.json"))["roles"][2] if code == 0 else {}
    page = text_of(out / "coder" / "AGENTS.md")
    check(code == 0 and page.rstrip().endswith("Run `py -3 ours\\tool.py`.") and "Anything below this section" in page
          and 0 < page.find(render_roles.POSIX_NOTE) < page.find("## Ours"),
          "the note on reading Windows-worded text comes before a game's own role notes, and says it covers what follows")
    check(code == 0 and coder.get("role") == "coder" and "Run `py -3 ours\\tool.py`." in page
          and coder["skill_paths"]["its-own"] == str(stand_in / "games" / "own-game" / "skills" / "its-own")
          and coder["skill_paths"]["work-task"] == str(out / "skills" / "work-task") and not (out / "skills" / "its-own").exists(),
          f"a game's own role notes and its own skill are left as they were written, also for macOS and Linux: {said.getvalue()[-300:]}")

    r = run([PY, str(KIT / "render_roles.py"), "--name", "X", "--slug", "x", "--repo", str(root / "no-such-repo"),
             "--out", str(root / "team-bad-harness"), "--provider", "anthropic", "--harness", "carrier-pigeon"], KIT)
    check(r.returncode != 0 and "carrier-pigeon" in r.stdout and "openbot" in r.stdout and not (root / "team-bad-harness").exists(),
          "a harness the kit does not know stops the render, and the message names the ones it does")

    print("== role files: an engine given by hand, and the studio roles")
    out = root / "team-by-hand"
    r = run([PY, str(KIT / "render_roles.py"), "--name", "By Hand", "--slug", "by-hand", "--repo", str(root / "no-such-repo"),
             "--out", str(out), "--engine", "python", "--studio", "--provider", "anthropic"], KIT)
    check(r.returncode == 0 and json.loads((out / "team.json").read_text(encoding="utf-8"))["engine"] == "python",
          "--engine picks the notes when the repo does not say")
    studio = text_of(out / "design-partner-studio" / "AGENTS.md")
    check(all(f"`{n}`" in studio for n in engines.names()) and not PLACEHOLDER_RE.search(studio),
          "the studio Design Partner is told which engine templates exist")
    out = root / "team-default"
    r = run([PY, str(KIT / "render_roles.py"), "--name", "Older", "--slug", "older", "--repo", str(root / "no-such-repo"),
             "--out", str(out), "--provider", "anthropic"], KIT)
    check(r.returncode == 0 and json.loads((out / "team.json").read_text(encoding="utf-8"))["engine"] == "godot",
          "a repo that records no engine is a godot game, as every game was before templates")
    r = run([PY, str(KIT / "render_roles.py"), "--name", "X", "--slug", "x", "--repo", str(root / "no-such-repo"),
             "--out", str(root / "team-bad"), "--engine", "unreal", "--provider", "anthropic"], KIT)
    check(r.returncode == 1 and "unreal" in r.stdout, "render_roles.py refuses an unknown engine")


def quickstart(root):
    print("== quickstart: its own commands make the sample game, and the gate takes its brief")
    folder = KIT / "quickstart"
    page = text_of(folder / "README.md").replace("\r\n", "\n")
    readme = text_of(KIT / "README.md").replace("\r\n", "\n")
    check("(quickstart/README.md)" in readme, "the main README links to the quickstart")
    for target in re.findall(r"\]\(([^)#]+?)(?:#[^)]*)?\)", page):
        if not re.match(r"[a-z]+://", target):
            check((folder / target).is_file(), f"quickstart: the page links to a file that is there: {target}")

    def anchors(text):
        return {re.sub(r"[^a-z0-9 -]", "", h.lower()).strip().replace(" ", "-")
                for h in re.findall(r"^#+ (.+)$", text, re.M)}

    for anchor in re.findall(r"\]\(\.\./README\.md#([^)]+)\)", page):
        check(anchor in anchors(readme), f"quickstart: the main README has the section it points to: {anchor}")
    own = re.findall(r"\]\(#([^)]+)\)", page)
    check(own, "quickstart: the page points to a section of its own")
    for anchor in own:
        check(anchor in anchors(page), f"quickstart: the page has the section it points to: {anchor}")
    for script, flags in (("new_game.py", ("--name", "--engine", "--pitch")),
                          ("tools/runner/setup_team.py", ("--name", "--slug", "--repo")),
                          ("tools/runner/run_role.py", ("--game", "--role", "--dry-run", "--last"))):
        lines = [ln for ln in page.splitlines() if ln.startswith("    py -3 ") and script.replace("/", "\\") in ln]
        check(lines, f"quickstart: the page has a command for {script}")
        taken = set(re.findall(r'add_argument\("(--[a-z-]+)"', text_of(KIT / script)))
        for flag in flags:
            check(any(flag in ln for ln in lines) and flag in taken,
                  f"quickstart: {script} is shown with {flag}, and still takes it")
    queue_lines = [ln for ln in page.splitlines() if ln.startswith("    py -3 ") and "studio_task.py queue " in ln]
    check(queue_lines and 'add_parser("queue")' in text_of(KIT / "scaffold/common/tools/studio/studio_task.py"),
          "quickstart: the page queues the brief with the gate's queue command")
    block = re.search(r"^    \{\n(?:    .*\n|\n)+?    \}\n", page, re.M)
    try:
        settings = json.loads("\n".join(ln[4:] for ln in block.group(0).splitlines())) if block else {}
    except ValueError:
        settings = {}
    example = json.loads(text_of(KIT / "kit.local.example.json"))
    check(settings.get("harness") == "command" and settings.get("agent") in settings.get("agents", {}),
          "quickstart: the settings on the page are JSON the kit can read")
    check(settings.get("agents", {}).get("claude") == example["agents"]["claude"],
          "quickstart: the agent command on the page is the one in kit.local.example.json")

    r = run([PY, str(KIT / "new_game.py"), "high-card-run", "--name", "High Card Run", "--engine", "python",
             "--pitch", "quickstart/pitch.md", "--dest", str(root / "quickstart"), "--no-check"], KIT)
    try:
        made = json.loads(r.stdout)
    except ValueError:
        made = {"ok": False, "message": r.stdout + r.stderr}
    if not check(r.returncode == 0 and made.get("ok"), f"quickstart: the page's new_game.py command works: {made.get('message')}"):
        return
    repo = Path(made["repo"])
    check(repo.name == "HighCardRun", f"quickstart: the game's folder has the name the page uses: {repo.name}")
    check(text_of(repo / "design/pitch.md").strip() == text_of(folder / "pitch.md").strip(),
          "quickstart: the sample pitch is the new game's design/pitch.md")
    cfg_path = repo / "tools/studio/studio.config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg.update(push=False, lock_path=str(root / "quickstart.lock"), harness="none")
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    git(repo, ["add", "-A"], gate=True)
    git(repo, ["commit", "-m", "test setup"], gate=True)
    brief = text_of(folder / "100-run-rules.md")
    out = gate(repo, "queue", str(folder / "100-run-rules.md"))
    check(out.get("ok"), f"quickstart: the gate queues the sample brief: {out.get('message')}")
    out = gate(repo, "start")
    if not check(out.get("action") == "work", f"quickstart: start hands the sample brief out: {out.get('message')}"):
        return
    wt = Path(out["worktree"])
    named = [p for p in re.findall(r"`([a-z_]+/[A-Za-z0-9_./]+)`", brief) if p.startswith(("game/", "design/"))]
    existing = [p for p in named if p not in ("game/core/run_rules.py",)]
    check(len(existing) >= 4, f"quickstart: the brief names files of the scaffold: {existing}")
    for p in existing:
        check((wt / p).is_file(), f"quickstart: a file the brief says is there is in the worktree: {p}")
    check("class BotPolicy" in text_of(wt / "game/core/policy.py") and "class SeededRng" in text_of(wt / "game/core/seeded_rng.py"),
          "quickstart: the classes the brief names are in the scaffold")
    # Give the task back, or the gate's lock holder stays alive inside the throwaway folder.
    gate(repo, "fail", "--reason", "the dry run is done with it")
    check(not (root / "quickstart.lock").exists(), "quickstart: the task is given back and the lock is gone")


def contributing():
    print("== CONTRIBUTING.md and the templates: what they point to is there")
    page = text_of(KIT / "CONTRIBUTING.md").replace("\r\n", "\n")
    readme = text_of(KIT / "README.md").replace("\r\n", "\n")
    rules = text_of(KIT / "AGENTS.md").replace("\r\n", "\n")
    flat = " ".join(page.split())

    def section(text, heading):
        """The text under one "## " heading, up to the next one."""
        m = re.search(r"^## " + re.escape(heading) + r"\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        return m.group(1) if m else ""

    def anchor(heading):
        return re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")
    check("(CONTRIBUTING.md)" in readme, "the main README links to CONTRIBUTING.md")
    links = [t for t in re.findall(r"\]\(([^)]+)\)", page) if not re.match(r"[a-z]+://", t)]
    check(links, "CONTRIBUTING.md links to files in the repo")
    for target in links:
        path, _, part = target.partition("#")
        there = (KIT / path).is_file()
        headings = [anchor(h) for h in re.findall(r"^#+ (.+)$", text_of(KIT / path).replace("\r\n", "\n"), re.M)] if there else []
        check(there and (not part or part in headings), f"CONTRIBUTING.md links to a file and a section that are there: {target}")
    scripts = re.findall(r"^ {4,}py -3 (\S+\.py)", page, re.M)
    check(scripts, "CONTRIBUTING.md shows commands")
    for script in scripts:
        check((KIT / script.replace("\\", "/")).is_file(), f"a command CONTRIBUTING.md shows starts a script that is there: {script}")
    # The page shows two of the dry runs and sends the reader to AGENTS.md for the rules, by section name.
    # A section of AGENTS.md is named in the table's second column, or after "under".
    named = re.findall(r'^\|[^|]+\| "([^"]+)" \|$', page, re.M) + re.findall(r'`AGENTS\.md` [a-z ]*under "([^"]+)"', flat)
    check(named, "CONTRIBUTING.md names sections of AGENTS.md")
    for name in sorted(set(named)):
        check(f"\n## {name}\n" in rules, f"AGENTS.md has the section CONTRIBUTING.md names: {name}")
    suites = sorted(p.name for p in (KIT / "tests").glob("test_*.py"))
    workflow = text_of(KIT / ".github" / "workflows" / "tests.yml")
    for what, text, line in (("AGENTS.md, under \"Before a change is done\"", section(rules, "Before a change is done"), "    py -3 tests\\{}\n"),
                             ("the README, under \"Changing the kit\"", section(readme, "Changing the kit"), "    py -3 tests\\{}\n"),
                             ("the tests GitHub runs", workflow, "run: python tests/{}\n")):
        missing = [s for s in suites if line.format(s) not in text.replace("\r\n", "\n")]
        check(not missing, f"{what} lists every dry run in tests/: missing {missing}")
    check("do not quote it" in flat.lower() and "Report a vulnerability" in flat,
          "CONTRIBUTING.md says how to report a key found in the repo without quoting it")

    folder = KIT / ".github" / "ISSUE_TEMPLATE"
    labels = {"bug_report.md": "bug", "feature_request.md": "enhancement"}
    found = sorted(p.name for p in folder.iterdir()
                   if p.suffix in (".md", ".yml", ".yaml") and p.stem != "config") if folder.is_dir() else []
    check(all(name in found for name in labels), f"there is a template for a bug report and one for a feature request: {found}")
    for name in found:
        text = text_of(folder / name).replace("\r\n", "\n")
        form = not name.endswith(".md")  # GitHub also takes an issue form, a .yml file with no front matter
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        opening = text if form else m.group(1) if m else ""
        head = dict(line.split(":", 1) for line in opening.splitlines() if ":" in line and not line.startswith((" ", "#")))
        check(head.get("name", "").strip() and head.get("description" if form else "about", "").strip(),
              f"{name} opens with a name and what it is about")
        if name in labels:
            given = re.search(r"^labels:(.*(?:\n[ \t-].*)*)", opening, re.M)  # on its line, in brackets or as a list below it
            check(given and re.search(r"\b" + labels[name] + r"\b", given.group(1)), f"{name} gives its issue the label {labels[name]}")
        top = text if form else text.split("\n## ", 1)[0]
        check(all(word in top for word in ("This repo is public", "keys", "home folder")),
              f"{name} says the repo is public, and what to take out, above its first question")
    output = section(text_of(folder / "bug_report.md").replace("\r\n", "\n"), "Output") if (folder / "bug_report.md").is_file() else ""
    check("<!--" not in output and all(word in output for word in ("home folder path", "game's name", "This repo is public")),
          "the bug report says in plain sight, where output is pasted, that it holds a home folder path and a game's name")
    config = text_of(folder / "config.yml").replace("\r\n", "\n") if (folder / "config.yml").is_file() else ""
    check("blank_issues_enabled" not in config or re.search(r"^blank_issues_enabled: (true|false)\s*(#.*)?$", config, re.M),
          "config.yml, where it says whether a blank issue is allowed, says true or false")
    security = " ".join(text_of(KIT / "SECURITY.md").split())
    check("(SECURITY.md)" in page, "CONTRIBUTING.md links to SECURITY.md")
    check("Report a vulnerability" in security and "do not paste it" in security and "nothing else from it" in security,
          "SECURITY.md names the private report and says not to paste what was found, there or in an issue")
    # The page turns away reports about a website. The kit's one server is the inbox, and a way into it is a report.
    check("`inbox/inbox_server.py`" in security and "public website" in security,
          "SECURITY.md counts the inbox's server, and turns away only reports about a public website")
    check("pays no bounty" in security, "SECURITY.md says the project pays no bounty")
    paths = re.findall(r"`([\w./]+/[\w./]*)`", security)
    check(paths, "SECURITY.md names the folders and files a report can be about")
    for path in paths:
        check((KIT / path).exists() or path == "tasks/", f"SECURITY.md names a path that is there: {path}")
    check('under "Without OpenBot"' in security and "\n## Without OpenBot\n" in readme,
          "the README has the section SECURITY.md names")
    pull = text_of(KIT / ".github" / "pull_request_template.md").replace("\r\n", "\n")
    check(all(word in pull.split("\n## ", 1)[0] for word in ("This repo is public", "keys", "home folder")),
          "the pull request template says the repo is public, and what to leave out, above its first question")


def main():
    keep = "--keep" in sys.argv
    root = Path(tempfile.mkdtemp(prefix="ags_engines_"))
    print(f"Throwaway folder: {root}")
    # The gate wakes agents through OpenBot. Never let a test reach the real one.
    os.environ["OPENBOT_AUTOMATION_DIR"] = str(root / "no-openbot-for-the-gate")
    try:
        contributing()
        templates_are_complete()
        broken_templates_are_caught(root)
        repos = {}
        for name in engines.names():
            repo = generated_repo(root, name)
            if repo:
                repos[name] = repo
        if "godot" in repos:
            godot_repo(repos["godot"])
        if "python" in repos:
            python_repo(root)
            quickstart(root)
        roles(root, repos)
    finally:
        if keep:
            print(f"Kept: {root}")
        else:
            # A lock holder waits ten seconds before its first look at its lock, and its folder is in here until it ends.
            for _ in range(25):
                try:
                    shutil.rmtree(root, onerror=_force)
                    break
                except Exception:
                    time.sleep(1)
            else:
                print(f"Could not remove {root}: a program still has a file open in it.")

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


def _force(func, path, _exc):
    os.chmod(path, 0o700)
    func(path)


if __name__ == "__main__":
    sys.exit(main())
