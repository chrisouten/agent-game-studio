#!/usr/bin/env python3
"""Dry run of the command-line runner with a stand-in agent. No model, no network, no OpenBot.

    py -3 tests/test_runner.py [--keep]

Builds a game from the scaffold in a temp folder, with its own settings file
(STUDIO_KIT_CONFIG, so yours is never read), sets its team up with
tools/runner/setup_team.py, and runs roles with tools/runner/run_role.py. The
"agent" is a small script that plays each role through the real gate: the
Coder starts and submits a task, QA passes it, the Producer reads the status.
The last part is the whole chain with nobody driving it: a queued brief wakes
the Coder, its submit wakes QA, and the merge wakes the Producer.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PY = sys.executable
# For the runs the gate starts: the same Python with no console, so the test
# opens no terminal windows on Windows.
PYW = Path(PY).with_name("pythonw.exe")
WAKE_PY = str(PYW) if sys.platform == "win32" and PYW.exists() else PY
# Started from a parent with no console, a program started without this gets a terminal window of its own.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
RUNNER = KIT / "tools" / "runner" / "run_role.py"
SETUP = KIT / "tools" / "runner" / "setup_team.py"
checks = 0
failures = []
sys.path.insert(0, str(RUNNER.parent))
import run_role  # noqa: E402  (for pid_alive; importing it reads no settings)

# The stand-in agent. Its arguments are the folder for its record, then what the
# runner filled in: the role, the repo, the model, and how the prompt arrives.
# Each run writes a file of its own there: on Windows, two programs appending
# to one file at the same moment can lose a record.
STAND_IN = r'''
import json, os, subprocess, sys, time
from pathlib import Path

record, role, repo, model, how = sys.argv[1:6]
if how == "arg":
    prompt = sys.argv[6]
elif how == "file":
    prompt = Path(sys.argv[6]).read_text(encoding="utf-8")
else:
    prompt = sys.stdin.buffer.read().decode("utf-8")
root = Path(record).parent
started = time.time()
while (root / ("HOLD-" + role)).exists():
    time.sleep(0.1)
if (root / "SLEEP").exists():
    (root / "sleeper.pid").write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(120)


def gate(*args):
    r = subprocess.run([sys.executable, str(Path(repo) / "tools" / "studio" / "studio_task.py")] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"action": "unparseable", "message": r.stdout + r.stderr}


did = []
if "Routine:" in prompt and not (root / "NO-GATE").exists():
    if role == "coder":
        out = gate("next"); did.append(out.get("action"))
        if out.get("action") == "start":
            out = gate("start"); wt = Path(out["worktree"])
            (wt / (out["slug"] + ".txt")).write_text("made by the stand-in coder\n", encoding="utf-8")
            (wt / "TASK_REPORT.md").write_text(
                "## Summary\nThe file for " + out["slug"] + " exists.\n\n## Changes\n- one file\n\n"
                "## Designer checks\nNone\n\n## Issues\nNone\n\n## Follow-ups\nNone\n", encoding="utf-8")
            out = gate("submit"); did.append(out.get("action"))
    elif role == "qa":
        out = gate("next", "--role", "qa"); did.append(out.get("action"))
        if out.get("action") == "review":
            out = gate("verdict", "pass", "--notes", "The file is there."); did.append(out.get("action"))
    elif role == "producer":
        out = gate("status"); did.append("completed=%s" % out.get("completed"))
skills = {base: sorted(p.name for p in Path(base).iterdir()) if Path(base).is_dir() else []
          for base in (".agents/skills", ".claude/skills")}
row = json.dumps({"role": role, "model": model, "how": how, "cwd": os.getcwd(), "prompt": prompt,
                  "did": did, "started": started, "ended": time.time(),
                  "studio_task": os.environ.get("STUDIO_TASK"), "wake_role": os.environ.get("STUDIO_WAKE_ROLE"),
                  "agents_md": Path("AGENTS.md").read_text(encoding="utf-8") if Path("AGENTS.md").exists() else None,
                  "claude_md": Path("CLAUDE.md").read_text(encoding="utf-8") if Path("CLAUDE.md").exists() else None,
                  "skills": skills})
# Written whole under another name, then renamed: a reader never sees half a record.
mine = Path(record) / ("%d-%d" % (time.time_ns(), os.getpid()))
mine.with_suffix(".part").write_text(row, encoding="utf-8")
os.replace(mine.with_suffix(".part"), mine.with_suffix(".json"))
quiet = not did or did[-1] in ("idle", "wait")
print("[[no-update]]" if quiet and "Routine:" in prompt else "The stand-in " + role + " did: " + ", ".join(map(str, did)))
'''


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


def run(cmd, cwd=KIT, env=None):
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, creationflags=NO_WINDOW)


def run_json(cmd, cwd=KIT, env=None):
    r = run(cmd, cwd, env)
    try:
        out = json.loads(r.stdout)
    except Exception:
        out = {"ok": False, "action": "unparseable", "message": r.stdout + r.stderr}
    out["_code"] = r.returncode
    return out


def wait_for(cond, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if cond():
            return True
        time.sleep(0.2)
    return bool(cond())


def main():
    keep = "--keep" in sys.argv
    # resolve(): the temp folder can have a Windows short name (RUNNER~1), and the
    # kit prints full names. The paths below are compared with what it prints.
    root = Path(tempfile.mkdtemp(prefix="ags_runner_")).resolve()
    print(f"Throwaway folder: {root}")
    # Never reach the real OpenBot, and never read this computer's own settings.
    os.environ["OPENBOT_AUTOMATION_DIR"] = str(root / "no-openbot-for-the-runner")
    settings = root / "kit.local.json"
    os.environ["STUDIO_KIT_CONFIG"] = str(settings)
    # The plain Python template's launcher starts this Python, as tests/test_engines.py has it.
    os.environ["STUDIO_PYTHON"] = PY
    for name in [k for k in os.environ if k.startswith("STUDIO_WAKE_")] + ["STUDIO_REPO", "STUDIO_TASK"]:
        os.environ.pop(name, None)
    shared = root / "shared"
    record = root / "runs"
    record.mkdir()
    stand_in = root / "stand_in_agent.py"
    stand_in.write_text(STAND_IN, encoding="utf-8")
    front = [PY, str(stand_in), str(record), "{role}", "{repo}", "{model}"]
    base = {"projects_dir": str(root), "shared_dir": str(shared), "provider": "anthropic", "harness": "command",
            "agent": "by-argument",
            "agents": {"_about": "a note, not an agent",
                       "by-argument": front + ["arg", "{prompt}"],
                       "by-stdin": {"command": front + ["stdin"], "models": {"strong": "stand-in-strong"}},
                       "by-file": front + ["file", "{prompt_file}"]},
            "role_agents": {"qa": "by-stdin", "producer": "by-file"}}

    def write_settings(**changes):
        settings.write_text(json.dumps(dict(base, **changes), indent=2), encoding="utf-8")

    def records(role=None):
        """What each stand-in run wrote down, in the order the runs ended."""
        rows = [json.loads(p.read_text(encoding="utf-8")) for p in record.glob("*.json")]
        return sorted((r for r in rows if role in (None, r["role"])), key=lambda r: r["ended"])

    def forget_records():
        for p in record.glob("*.json"):
            p.unlink()

    def runner(*args, env=None):
        return run_json([PY, RUNNER, *args], env=env)

    def no_runs_going():
        return not list(shared.glob("*/workspaces/*/.runner/run.lock"))

    try:
        print("== what a role is told")
        # The text is written out here on purpose. evals/ starts a role with the
        # same text, so a change to it changes what an eval measures. If this
        # check fails, the prompt changed: decide whether you meant it. If you
        # did, change the text here, then run the eval against the baseline you
        # already have. Do not make a new baseline first: it would get the new
        # prompt too, and the change would never be compared with the old one.
        told = ("You are Demo Coder. This is one unattended run: nobody is watching, and nobody can answer a question "
                "while it runs.\n"
                "\n"
                "Your rules are in AGENTS.md in this folder (WS). Read that file now if it has not been loaded "
                "for you.\n"
                "Your skills are folders under .agents/skills in this folder. When an instruction names a "
                "skill, read its SKILL.md there, unless your tool has already loaded it.\n"
                "\n")
        role = {"role": "coder", "agent_name": "Demo Coder"}
        routine = {"name": "coder: work the queue", "instruction": "Do the next task."}
        check(run_role.build_prompt({}, role, "WS", {"routine": routine})
              == told + "Routine: coder: work the queue\nDo the next task.\n",
              "a timed run is told who it is, where its rules and skills are, and its routine, word for word")
        check(run_role.build_prompt({}, role, "WS", {"routine": routine, "reason": "QA sent 12 back"})
              == told + "Routine: coder: work the queue\nDo the next task.\n\nWhy this run was started: QA sent 12 back\n",
              "a woken run is told why as well")
        check(run_role.build_prompt({}, role, "WS", {"message": "Write the first briefs."})
              == told + "A message from the designer:\nWrite the first briefs.\n",
              "a run with a message gets the message in place of a routine")
        check(run_role.build_prompt({}, {"role": "qa"}, "WS", {"routine": routine}).startswith("You are qa. "),
              "a role with no agent name is called by its role")

        print("== this computer's agents setting")
        write_settings()
        out = run_json([PY, KIT / "kit_config.py"])
        check(out.get("ok") and out.get("local_file") == str(settings) and out.get("agent") == "by-argument"
              and sorted(out.get("agents", {})) == ["by-argument", "by-file", "by-stdin"]
              and out.get("role_agents") == {"qa": "by-stdin", "producer": "by-file"},
              "kit_config reads the agents from the file STUDIO_KIT_CONFIG names")
        old_name = {k: v for k, v in os.environ.items() if k != "STUDIO_KIT_CONFIG"}
        old_name["STUDIOKIT_CONFIG"] = str(settings)
        out = run_json([PY, KIT / "kit_config.py"], env=old_name)
        check(out.get("ok") and out.get("local_file") == str(settings) and out.get("agent") == "by-argument",
              "and from the file the variable's older name, STUDIOKIT_CONFIG, names")
        write_settings(agents={"one-string": "claude -p {prompt}"}, agent="", role_agents={})
        out = run_json([PY, KIT / "kit_config.py"])
        check(out["_code"] == 1 and "list of arguments" in out.get("message", ""),
              "an agent command given as one string is refused: nothing passes through a shell")
        write_settings(role_agents={"qa": "nobody"})
        out = run_json([PY, KIT / "kit_config.py"])
        check(out["_code"] == 1 and "nobody" in out.get("message", ""), "a role given an agent that does not exist is refused")
        write_settings(agents={"only": front + ["stdin"]}, agent="", role_agents={})
        out = run_json([PY, KIT / "kit_config.py"])
        check(out.get("ok") and out.get("agent") == "only", "with one agent set up, it is the one every role runs on")
        write_settings(projects_dir="games", shared_dir="../beside")
        want = (str((settings.parent / "games").resolve()), str((settings.parent.parent / "beside").resolve()))
        seen = [run_json([PY, KIT / "kit_config.py"], cwd=where) for where in (KIT, Path.home(), root)]
        check(all((o.get("projects_dir"), o.get("shared_dir")) == want for o in seen),
              "a relative folder in the settings is read from the settings file's folder, wherever the command "
              f"is started: {[(o.get('projects_dir'), o.get('shared_dir')) for o in seen]}")

        print("== the example settings, and the model columns")
        example = json.loads((KIT / "kit.local.example.json").read_text(encoding="utf-8"))
        settings.write_text(json.dumps(dict(example, harness="command", projects_dir=str(root), shared_dir=str(shared))),
                            encoding="utf-8")
        out = run_json([PY, KIT / "kit_config.py"])
        check(out.get("ok") and sorted(out.get("agents", {})) == ["claude", "codex", "gemini"],
              f"kit.local.example.json is accepted, with its three agents: {out.get('message') or sorted(out.get('agents', {}))}")
        readme_lines = (KIT / "README.md").read_text(encoding="utf-8").splitlines()
        readme = " ".join(" ".join(readme_lines).split())
        for name, command in sorted(out.get("agents", {}).items()):
            check(", ".join(json.dumps(a) for a in command) in readme,
                  f"the README shows the {name} command as kit.local.example.json has it")
        check(not any("{prompt" in a for a in out.get("agents", {}).get("gemini", ["{prompt}"])),
              "the Gemini example sends the prompt by standard input: on Windows gemini is a batch file, "
              "and the runner passes no prompt to one as an argument")
        columns = json.loads((KIT / "models.json").read_text(encoding="utf-8"))
        providers = columns["providers"]
        # The example names another provider in "provider", so the Gemini entry
        # must bring its own ids: the runner reads an agent's own before the team's.
        gemini = example["agents"]["gemini"]
        check(gemini.get("models") == providers["google"],
              "the Gemini example carries the Google column's ids, so it works whichever provider the team was made for")
        check(all(run_role.command_values({}, {"role": "coder", "tier": tier, "model": "another-providers-id"}, root,
                                          gemini, "p")["model"] == providers["google"][tier]
                  for tier in providers["google"]),
              "and the runner gives a role on it that id, not the id written into the team's files")
        check(all(sorted(c) == ["frontier", "standard", "strong"] for c in providers.values()),
              "every provider's column in models.json has the three tiers, filled in or empty")
        check(all(providers[columns["default_provider"]].values()), "the default provider's column is filled in")
        for provider, column in sorted(providers.items()):
            write_settings(provider=provider)
            out = run_json([PY, KIT / "kit_config.py"])
            check(out.get("ok") and out.get("models") == column, f"provider {provider}: the tiers come from its column")
            # A game's roles and the studio's, so every tier is needed.
            made = run_json([PY, KIT / "render_roles.py", "--name", "Column Check", "--slug", "column-check",
                             "--repo", root / "no-repo-needed", "--out", root / f"team-{provider}", "--studio",
                             "--engine", "python", "--harness", "command"])
            row = any(line.startswith(f"| `{provider}` |") for line in readme_lines)
            if all(column.values()):
                check(made.get("ok"), f"provider {provider}: its column is filled in, and a whole team's roles are "
                                      f"written from it: {made.get('message')}")
                check(row, f"provider {provider}: the README's table of filled columns has its row")
            else:
                empty = sorted(t for t, v in column.items() if not v)
                check(made["_code"] != 0 and f'no model for the provider "{provider}"' in made.get("message", "")
                      and any(f'the tier "{t}"' in made.get("message", "") for t in empty),
                      f"provider {provider}: a tier is empty, and the roles are refused with a message that names "
                      f"an empty tier: {made.get('message')}")
                check(not row, f"provider {provider}: its column is not filled in, and the README's table has no "
                               "row for it")
        # gemini is a batch file on Windows. cmd.exe starts those, and it can read
        # part of a command line as a command of its own. The rule works on the
        # text of the command line, so it is checked on made-up paths.
        shim = "C:\\Tools\\npm\\agent.cmd"

        def refused(*args, program=shim):
            return run_role.batch_refusal([program, *args])
        unsafe = [["--dir", "C:\\Games\\R&D\\x"], ["C:\\Games\\a|b"], ["C:\\Games\\a<b"], ["C:\\Games\\a>b"], ["C:\\Games\\a^b"],
                  ["C:\\Games\\%TEMP%\\x"], ["C:\\My Games\\%TEMP%\\x"], ['sp a"b&c d'], ["two\nlines"], ["--flag=a&b"],
                  # an odd quote in one argument unquotes the next, which is quoted whole
                  ['a"b', "C:\\Smith & Sons\\x"], ['7" Heroes Coder', "--dir", "C:\\Smith & Sons\\Games\\x"], ['a"b&c'],
                  # one % in each of two arguments can pair up
                  ["%PATH:a=", "b%"]]
        safe = [["C:\\Games\\x"], ["--dir", "C:\\My Games\\R&D\\x"], ["C:\\Smith & Sons\\x", "C:\\Smith & Sons\\x-worktrees"],
                ["C:\\My Games\\a^b"], ["C:\\My Games\\a|b"], ["C:\\Games\\100%\\x"], ["C:\\Games\\Game(2)\\x"],
                ['effort="high"', "C:\\Smith & Sons\\x"], ["C:\\Games\\wow!"], [""], ["a b\\"], ["a\tb&c"]]
        wrong = [a for a in unsafe if "Nothing was started" not in refused(*a)]
        check(not wrong, "a batch-file agent is not started with a command line cmd.exe would act on: "
                         f"{wrong or refused(*unsafe[0])[:110]}")
        wrong = [a for a in safe if refused(*a)]
        check(not wrong, f"a command line cmd.exe leaves alone is still started, such as an argument quoted whole: {wrong}")
        paths = {"C:\\Tools\\R&D\\agent.cmd": True, "C:\\My Tools\\R&D\\agent.cmd": True, "C:\\My Tools\\a^b\\agent.cmd": True,
                 "C:\\Tools\\50%\\agent.cmd": True, "C:\\Tools\\ok(1)\\agent.cmd": True, "C:\\Tools\\p,q\\agent.cmd": True,
                 "C:\\Tools\\p;q\\agent.cmd": True, "C:\\Tools\\p=q\\agent.cmd": True,
                 "C:\\Program Files (x86)\\nodejs\\agent.cmd": False, shim: False}
        wrong = [path for path, bad in paths.items() if ("its own path" in refused("x", program=path)) != bad]
        check(not wrong, f"a batch file is refused for what cmd.exe would act on in its own path, and only for that: {wrong}")
        if sys.platform == "win32":
            batch = root / "stand_in.cmd"
            batch.write_text("@echo off\r\n", encoding="utf-8")
            values = dict.fromkeys(run_role.FILLS, "x")
            try:
                run_role.fill_command("batch", {"command": [str(batch), "--dir", "{repo}"]}, dict(values, repo="C:\\Games\\R&D\\x"))
                said = ""
            except run_role.Stop as stop:
                said = str(stop)
            check("batch file" in said and "Nothing was started" in said,
                  f"and the runner stops with that reason before it starts a batch-file agent: {said[:110]}")
        write_settings()
        tiers = run_json([PY, KIT / "kit_config.py"])["models"]

        print("== a game, and its team set up for the runner")
        made = run_json([PY, KIT / "new_game.py", "dry-run", "--name", "Dry Run", "--dest", root, "--no-check"])
        repo = Path(made.get("repo", root / "missing"))
        check(made.get("ok") and made.get("harness") == "command", "new_game.py makes the game with the command harness")
        cfg_path = repo / "tools" / "studio" / "studio.config.json"
        gate_env = dict(os.environ, STUDIO_TASK="1")

        def set_config(**changes):
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.update(changes)
            cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            run(["git", "add", "-A"], repo, gate_env)
            run(["git", "commit", "-m", "test: config"], repo, gate_env)
            (repo / "tools" / "studio" / "wake.json").unlink(missing_ok=True)

        def gate(*args):
            return run_json([PY, repo / "tools" / "studio" / "studio_task.py", *args], cwd=repo)

        def brief(name):
            p = root / name
            p.write_text(f"---\npriority: 100\n---\n\n# {name}\n\n## Goal\nA file exists.\n\n"
                         "## Requirements\n- it exists\n\n## Verification\n- the check passes\n", encoding="utf-8")
            return str(p)

        (repo / "verify.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
        set_config(verify_cmd=f'"{PY}" verify.py', worktree_init_cmd="", push=False, lock_path=str(root / "coding.lock"))
        setup_args = [PY, SETUP, "--name", "Dry Run", "--slug", "dry-run", "--repo", repo]

        write_settings(harness="openbot")
        out = run_json(setup_args)
        check(out["_code"] == 1 and "openbot" in out.get("message", ""), "setup_team.py leaves an OpenBot studio alone")
        write_settings(agents={"absent": ["no-such-agent-program-xyz", "{prompt}"]}, agent="absent", role_agents={})
        out = run_json(setup_args)
        check(out["_code"] == 1 and len(out.get("problems", [])) == 3 and "PATH" in out["problems"][0]
              and json.loads(cfg_path.read_text(encoding="utf-8"))["wake_command"] == "",
              "setup_team.py stops when an agent's program is not installed, before it touches the game")
        write_settings()
        out = run_json(setup_args)
        team_path = shared / "dry-run" / "team" / "team.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        check(out.get("ok") and Path(out.get("team", "")) == team_path and team_path.exists(), "setup_team.py renders the team")
        check(out.get("roles", {}).get("coder") == {"agent": "by-argument", "model": tiers["strong"]}
              and out["roles"]["qa"] == {"agent": "by-stdin", "model": "stand-in-strong"}
              and out["roles"]["producer"] == {"agent": "by-file", "model": tiers["standard"]},
              "each role gets its agent, and that agent's own model for its tier when it has one")
        check(sys.platform != "win32" or cfg["wake_command"].startswith("pyw -3 "),
              "on Windows the wake command uses pyw, so waking a role opens no terminal window")
        check(cfg["harness"] == "command" and "run_role.py" in cfg["wake_command"] and "--game dry-run" in cfg["wake_command"]
              and out["gate"]["changed"] == ["wake_command"] and out["gate"]["commit"].startswith("committed "),
              "the game's wake command becomes the runner")
        check(run(["git", "status", "--porcelain"], repo).stdout.strip() == ""
              and cfg["protected_paths"] == ["tasks/", "tools/studio/"] and cfg["lock_path"] == str(root / "coding.lock"),
              "that change is committed, and nothing else in the gate's settings moved")
        if sys.platform == "win32":
            timers = (team_path.parent / "timers.cmd").read_text(encoding="utf-8")
            check(timers.count("schtasks /Create") == 4 and out["timers"]["count"] == 4
                  and '"Agent Game Studio\\dry-run coder work the queue" /SC MINUTE /MO 60' in timers
                  and '"Agent Game Studio\\dry-run producer daily digest" /SC DAILY /ST 08:30' in timers
                  and '"Agent Game Studio\\dry-run qa review" /SC MINUTE /MO 60' in timers
                  and '--role producer --routine \\"after a task\\"' in timers and "playtester" not in timers,
                  "timers.cmd has one Task Scheduler line per routine of the active roles, and is not run")
            old_timer = ('schtasks /Query /TN "StudioKit\\dry-run coder work the queue" >nul 2>&1 '
                         '&& schtasks /Delete /F /TN "StudioKit\\dry-run coder work the queue"')
            check(timers.count('schtasks /Delete /F /TN "StudioKit\\') == 4 and old_timer in timers
                  and timers.rindex("schtasks /Delete") < timers.index("schtasks /Create"),
                  "timers.cmd first takes away the timers an older kit made under its old name")
            removal = (team_path.parent / "remove-timers.cmd").read_text(encoding="utf-8")
            check(removal.count('schtasks /Delete /F /TN "Agent Game Studio\\') == 4
                  and 'schtasks /Delete /F /TN "Agent Game Studio\\dry-run qa review"\n' in removal,
                  "remove-timers.cmd takes the same timers away")
            check(removal.count('schtasks /Delete /F /TN "StudioKit\\') == 4 and old_timer in removal
                  and removal.count("schtasks /Delete") == 8,
                  "and the ones under the old name, asked for first so a missing one says nothing")
            check(removal.rindex('"StudioKit\\') < removal.index('"Agent Game Studio\\')
                  and removal.rstrip().splitlines()[-1].startswith('schtasks /Delete /F /TN "Agent Game Studio\\'),
                  "the old ones go first, so the file ends on the result of the game's own timers")
        else:
            import setup_team
            timers_sh = team_path.parent / "timers.sh"
            wrapper = team_path.parent / "timed-run.sh"
            timers = timers_sh.read_text(encoding="utf-8")
            lines = [ln for ln in timers.splitlines() if " --routine " in ln]

            def line_for(role, routine, when):
                return any(ln == f"{when} /bin/sh {shlex.quote(str(wrapper))} --role {role} "
                                 f"--routine {shlex.quote(routine)} >/dev/null 2>&1" for ln in lines)
            check(len(lines) == 4 and out["timers"]["count"] == 4 and out["timers"]["file"] == str(timers_sh)
                  and line_for("coder", "work the queue", "0 * * * *") and line_for("producer", "daily digest", "30 8 * * *")
                  and line_for("qa", "review", "0 * * * *") and line_for("producer", "after a task", "0 * * * *")
                  and "playtester" not in timers and "schtasks" not in timers
                  and not (team_path.parent / "timers.cmd").exists(),
                  f"timers.sh has one crontab line per routine of the active roles, and is not run: {lines[:1]}")
            check(all(os.access(team_path.parent / n, os.X_OK) for n in ("timers.sh", "remove-timers.sh", "timed-run.sh")),
                  "timers.sh, remove-timers.sh and timed-run.sh are programs")
            wrapped = wrapper.read_text(encoding="utf-8")
            check("PATH=" not in timers and f"PATH={shlex.quote(os.environ.get('PATH', ''))}\nexport PATH\n" in wrapped
                  and wrapped.rstrip().endswith(f"exec {setup_team.runner_command('dry-run')} \"$@\"") and max(len(ln) for ln in lines) < 900,
                  "the PATH is in timed-run.sh, not on each crontab line, so a long PATH cannot make a line cron refuses")
            # A stand-in for crontab, so the test never touches the real one.
            fake, tab = root / "fake-bin", root / "crontab.txt"
            fake.mkdir()
            (fake / "crontab").write_text(
                f'#!/bin/sh\nTAB="{tab}"\ncase "$1" in\n  -l) [ -f "$TAB" ] || exit 1; cat "$TAB" ;;\n'
                '  -r) rm -f "$TAB" ;;\n  -) cat > "$TAB" ;;\n  *) exit 2 ;;\nesac\n', encoding="utf-8")
            os.chmod(fake / "crontab", 0o755)
            cron_env = dict(os.environ, PATH=str(fake) + os.pathsep + os.environ.get("PATH", ""))
            remove_sh_path = team_path.parent / "remove-timers.sh"
            mine = "15 3 * * * echo 100% mine\n\n# a note of my own\n"
            after = "0 0 * * * echo after the block\n"
            tab.write_text(mine, encoding="utf-8")
            first = run(["sh", timers_sh], root, env=cron_env)
            once = tab.read_text(encoding="utf-8")
            second = run(["sh", timers_sh], root, env=cron_env)
            twice = tab.read_text(encoding="utf-8")
            check(first.returncode == 0 and "4 timers" in first.stdout and once.startswith(mine)
                  and all(ln in once for ln in lines) and once.count("# >>> Agent Game Studio: dry-run") == 1,
                  f"timers.sh adds its lines to the crontab and keeps what was there: {first.stdout}{first.stderr}")
            check(second.returncode == 0 and twice == once, "run again, it replaces its own lines and adds nothing twice")
            tab.write_text(once + after, encoding="utf-8")
            third = run(["sh", timers_sh], root, env=cron_env)
            moved = tab.read_text(encoding="utf-8")
            check(third.returncode == 0 and moved.startswith(mine + after) and moved.count("# >>> Agent Game Studio: dry-run") == 1
                  and moved.rstrip().endswith("# <<< Agent Game Studio: dry-run"),
                  "a line the user added after the block is kept when timers.sh runs again")
            r = run(["sh", remove_sh_path], root, env=cron_env)
            check(r.returncode == 0 and tab.read_text(encoding="utf-8") == mine + after,
                  f"remove-timers.sh takes its lines out and leaves the rest as it was: {r.stdout}{r.stderr}")
            r = run(["sh", remove_sh_path], root, env=cron_env)
            check(r.returncode == 0 and "No timers" in r.stdout and tab.read_text(encoding="utf-8") == mine + after,
                  "run again with no timers there, remove-timers.sh says so and changes nothing")
            # Another game's block, and one whose slug only starts the same, are somebody else's lines.
            theirs = ("# >>> Agent Game Studio: dry-run-two (made by setup_team.py, changed by timers.sh)\n"
                      "0 5 * * * echo theirs\n# <<< Agent Game Studio: dry-run-two\n")
            tab.write_text(theirs + mine, encoding="utf-8")
            run(["sh", timers_sh], root, env=cron_env)
            r = run(["sh", remove_sh_path], root, env=cron_env)
            check(r.returncode == 0 and tab.read_text(encoding="utf-8") == theirs + mine,
                  "another game's timers in the same crontab are left alone")
            # One marker was deleted by hand: there is no telling which lines were the game's.
            no_last = mine + "# >>> Agent Game Studio: dry-run (made by setup_team.py, changed by timers.sh)\n" + lines[0] + "\n" + after
            no_first = mine + lines[0] + "\n# <<< Agent Game Studio: dry-run\n" + after
            # A first marker, the user's own line, then a whole block.
            twice_begun = no_last + once[len(mine):]
            for which, half in (("last", no_last), ("first", no_first), ("last, with a whole block after it,", twice_begun)):
                for script in (timers_sh, remove_sh_path):
                    tab.write_text(half, encoding="utf-8")
                    r = run(["sh", script], root, env=cron_env)
                    check(r.returncode == 1 and "Nothing was changed" in r.stdout and tab.read_text(encoding="utf-8") == half,
                          f"{script.name} changes nothing in a crontab whose {which} marker line is missing: "
                          f"{r.returncode} {r.stdout}{r.stderr}")
            # A crontab saved by a Windows editor: the block is still found, and not added a second time.
            tab.write_bytes(once.replace("\n", "\r\n").encode("utf-8"))
            r = run(["sh", timers_sh], root, env=cron_env)
            crlf = tab.read_text(encoding="utf-8")
            check(r.returncode == 0 and crlf.count("# >>> Agent Game Studio: dry-run") == 1
                  and crlf.count("--role coder --routine") == 1, "a block with Windows line endings is replaced, not doubled")
            tab.unlink()
            run(["sh", timers_sh], root, env=cron_env)
            only = tab.read_text(encoding="utf-8")
            r = run(["sh", remove_sh_path], root, env=cron_env)
            check(only.startswith("# >>> Agent Game Studio: dry-run") and r.returncode == 0 and not tab.exists(),
                  "with no crontab before, timers.sh makes one, and remove-timers.sh leaves none behind")
            r = run(["sh", remove_sh_path], root, env=cron_env)
            check(r.returncode == 0 and "no crontab" in r.stdout and not tab.exists(),
                  "with no crontab at all, remove-timers.sh says so and makes none")
        import setup_team
        if sys.platform != "win32":
            kit_was = setup_team.KIT
            try:
                setup_team.KIT = Path("/somewhere/a kit's \"own\" $HOME")
                woke = shlex.split(setup_team.runner_command("g"))
            finally:
                setup_team.KIT = kit_was
            check(woke == ["python3", str(Path("/somewhere/a kit's \"own\" $HOME") / "tools" / "runner" / "run_role.py"), "--game", "g"],
                  f"the runner's command line keeps a kit path whole, whatever characters it has: {woke}")
            r = run(["sh", KIT / "inbox.sh"], root, env=dict(os.environ, STUDIO_PYTHON=str(root / "no such python3")))
            check(r.returncode == 1 and "check STUDIO_PYTHON" in r.stdout,
                  f"inbox.sh says so when the Python it is given is not there, and starts nothing: {r.returncode} {r.stdout}")
            # One crontab line, run the way cron runs it: with no environment, through sh,
            # after cron has turned \% back into %. python3 is a stand-in that writes down
            # what it was given. The folders have every character a shell could trip on.
            odd = root / "odd it's \"here\" $HOME 100%"
            bin_dir = odd / "bin"
            bin_dir.mkdir(parents=True)
            seen = odd / "seen.txt"
            (bin_dir / "python3").write_text(
                '#!/bin/sh\n{ for a in "$@"; do printf \'arg=%s\\n\' "$a"; done\n'
                'printf \'godot=%s\\nmine=%s\\nkey=%s\\nconfig=%s\\n\' "$GODOT_DIR" "$MINE" "$A_KEY" "$STUDIO_KIT_CONFIG"; } > "$SEEN"\n',
                encoding="utf-8")
            os.chmod(bin_dir / "python3", 0o755)
            godot_dir = str(odd / "godot's \"dir\" $(id)")
            was = {"PATH": f"{bin_dir}:/usr/bin:/bin", "GODOT_DIR": godot_dir, "A_KEY": "never written", "STUDIO_KIT_CONFIG": "kit.local.json"}
            odd_wrapper = odd / "timed-run.sh"
            text = setup_team.cron_wrapper("Odd\nGame", "dry-run", was)
            odd_wrapper.write_text(text, encoding="utf-8")
            (odd / "timed-env.sh").write_text(f"export MINE='from timed-env.sh'\nexport SEEN={shlex.quote(str(seen))}\n", encoding="utf-8")
            odd_team = {"roles": [{"role": "coder", "active": True, "routines": [
                {"name": "dry-run: work the 100% 'queue'", "schedule": {"kind": "interval", "amount": 60, "unit": "minutes"}}]}]}
            odd_lines, odd_warnings = setup_team.cron_timers(odd_team, "dry-run", odd_wrapper)
            command = odd_lines[0].split(" ", 5)[5]
            check(len(odd_lines) == 1 and "%" not in command.replace("\\%", "") and any("%" in w for w in odd_warnings),
                  f"a % in a crontab line is written \\%, with a warning, since a bare one ends the command: {odd_lines}")
            r = subprocess.run(["env", "-i", "/bin/sh", "-c", command.replace("\\%", "%")], cwd=str(root), capture_output=True, text=True)
            got = seen.read_text(encoding="utf-8").splitlines() if seen.exists() else []
            check(r.returncode == 0 and got[:7] == [f"arg={KIT / 'tools' / 'runner' / 'run_role.py'}", "arg=--game", "arg=dry-run",
                                                    "arg=--role", "arg=coder", "arg=--routine", "arg=work the 100% 'queue'"]
                  and len([g for g in got if g.startswith("arg=")]) == 7,
                  f"a crontab line run with no environment starts the runner with each argument whole: {r.returncode} {got[:8]} {r.stderr[-200:]}")
            check(f"godot={godot_dir}" in got and "mine=from timed-env.sh" in got and "key=" in got
                  and f"config={Path('kit.local.json').resolve()}" in got and "never written" not in text and "A_KEY" not in text,
                  f"the run gets Godot's folder and the settings file from timed-run.sh, and anything else from timed-env.sh. "
                  f"A key in the environment is not written to the file: {got[7:]}")
            check("\n# Starts one timed run for Odd Game." in text and text.startswith("#!/bin/sh\n") and "\r" not in text,
                  "timed-run.sh is sh, and a game's name cannot add a line to it")
        long_wrapper = "/home/someone/" + "a-long-folder-name/" * 60 + "timed-run.sh"
        long_lines, long_warnings = setup_team.cron_timers(
            {"roles": [{"role": "qa", "active": True, "routines": [{"name": "g: review", "schedule": {"kind": "daily"}}]}]}, "g", long_wrapper)
        check(len(long_lines) == 1 and any("about 1,000" in w for w in long_warnings)
              and setup_team.cron_timers({"roles": [{"role": "qa", "active": True, "routines": [
                  {"name": "g: review", "schedule": {"kind": "daily"}}]}]}, "g", "/t/timed-run.sh")[1] == [],
              "a crontab line too long for cron is warned about, and a usual one is not")
        bad = run_json([PY, SETUP, "--name", "Dry Run", "--slug", "dry run$(id)", "--repo", repo])
        check(bad.get("ok") is False and "lowercase words joined by hyphens" in bad.get("message", "")
              and not (shared / "dry run$(id)").exists(),
              "setup_team.py refuses a slug that is not lowercase words and hyphens, and makes no folder for it")
        whens = {(60, "minutes"): ("0 * * * *", False), (15, "minutes"): ("*/15 * * * *", False),
                 (45, "minutes"): ("*/30 * * * *", True), (90, "minutes"): ("0 * * * *", True),
                 (4, "hours"): ("0 */4 * * *", False), (24, "hours"): ("0 0 * * *", False), (1, "minutes"): ("* * * * *", False)}
        got = {k: setup_team.cron_when({"schedule": {"kind": "interval", "amount": k[0], "unit": k[1]}}) for k in whens}
        check(all(got[k][0] == want and bool(got[k][1]) == warned for k, (want, warned) in whens.items()),
              f"an interval becomes a cron schedule, with a warning where cron has none that fits: {got}")
        check(setup_team.cron_when({"schedule": {"kind": "weekly", "weekday": "saturday", "time": "07:00"}}) == ("0 7 * * 6", None)
              and setup_team.cron_when({"schedule": {"kind": "daily", "time": "08:30"}}) == ("30 8 * * *", None)
              and setup_team.cron_when({"schedule": {"kind": "linked"}, "fallback_schedule": {"kind": "daily", "time": "9:05"}})
              == ("5 9 * * *", None) and setup_team.cron_when({"schedule": {"kind": "manual"}}) is None,
              "daily and weekly schedules become cron ones, a linked routine uses its safety net, and no schedule means no timer")
        make_sh, remove_sh = setup_team.cron_scripts("Dry\nRun", "dry-run", ["0 * * * * PATH='/a b:/c' run \\% x"])
        check("\n# cron timers for Dry Run." in make_sh and "STUDIO_CRON" in make_sh and "\r" not in make_sh + remove_sh
              and make_sh.startswith("#!/bin/sh\n") and remove_sh.startswith("#!/bin/sh\n") and "crontab -r" in remove_sh,
              "the two scripts are sh, with sh's line endings, and a game's name cannot add a line to them")
        ws = shared / "dry-run" / "workspaces"
        rendered = (team_path.parent / "coder" / "AGENTS.md").read_text(encoding="utf-8")
        check((ws / "coder" / "AGENTS.md").read_text(encoding="utf-8") == rendered
              and (ws / "coder" / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md",
              "the Coder's workspace holds its AGENTS.md and a CLAUDE.md that points to it")
        if sys.platform != "win32":
            skill = (ws / "coder" / ".agents/skills" / "work-task" / "SKILL.md").read_text(encoding="utf-8")
            # The one "py -3" left is in the note that says what to run where a game's own file says it.
            check("py -3" not in skill and rendered.count("py -3") == 1 and "where one says `py -3`, run `python3`" in rendered
                  and "\\" not in skill and "python3 " in rendered and "python3 " in skill,
                  "off Windows the Coder's rules and its skills give the commands of the computer it runs on")
        check(all((ws / "coder" / base / s / "SKILL.md").exists() for base in (".agents/skills", ".claude/skills")
                  for s in ("work-task", "write-questions"))
              and (ws / "qa" / ".agents/skills/review-task/SKILL.md").exists()
              and (ws / "art-audio" / "AGENTS.md").exists(),
              "every role has a workspace, with its skills under .agents/skills and .claude/skills")
        out = run_json(setup_args)
        check(out.get("ok") and out["gate"]["changed"] == [], "setting the team up twice changes nothing the second time")
        # From here the gate must start this test's Python, whatever `py -3` is on this computer.
        set_config(wake_command=f'"{WAKE_PY}" "{RUNNER}" --game dry-run')

        print("== one run of one role")
        out = runner("--game", "dry-run", "--role", "coder", "--dry-run")
        check(out.get("action") == "dry_run" and out["command"][-1] == "<the prompt>" and out["prompt_goes_by"] == "argument"
              and "Work the task queue for Dry Run" in out["prompt"] and not records()
              and not list((ws / "coder" / ".runner" / "logs").glob("*")),
              "--dry-run shows the command and the prompt, and starts nothing")
        out = runner("--game", "dry-run", "--role", "coder", env=dict(os.environ, STUDIO_TASK="1"))
        got = records("coder")
        check(out["_code"] == 0 and out.get("action") == "ran" and out.get("quiet") is True and len(got) == 1
              and got[0]["did"] == ["idle"], "a timed run with an empty queue runs the Coder, which ends quietly")
        g = got[0] if got else {}
        check(Path(g.get("cwd", ".")) == ws / "coder" and g.get("agents_md") == rendered and g.get("claude_md", "").strip() == "@AGENTS.md"
              and g.get("skills") == {".agents/skills": ["work-task", "write-questions"], ".claude/skills": ["work-task", "write-questions"]},
              "the agent starts in the role's workspace, with its rules and skills there")
        check("Routine: dry-run: work the queue" in g.get("prompt", "") and "Follow the skill `work-task`" in g["prompt"]
              and "Why this run was started" not in g["prompt"]
              and g.get("model") == tiers["strong"] and g.get("how") == "arg",
              "the prompt is the routine's instruction, and the model is the role's tier")
        check("## Ending a run quietly" in rendered and f"reply with\nexactly `{run_role.QUIET}` and nothing else" in rendered
              and "routine_no_update" not in rendered and "routine_no_update" not in g["prompt"],
              "the role's own rules say how a run ends quietly here, in the words the runner looks for, "
              "and name no tool of another harness")
        check(g.get("studio_task") is None, "the agent never gets the gate's own permission, even if the runner had it")
        check(Path(out.get("log", "")).exists() and "[[no-update]]" in out.get("reply", "")
              and "'dry-run: work the queue' exit=0" in (ws / "coder" / ".runner" / "runs.log").read_text(encoding="utf-8")
              and "dry-run coder" in (shared / "runner.log").read_text(encoding="utf-8"),
              "the run is logged in the workspace and in the shared runner.log")
        out = runner("--game", "dry-run", "--role", "producer")
        check(out["_code"] == 1 and "daily digest" in out.get("message", "") and "after a task" in out["message"],
              "a role with two routines says which ones, and runs neither on a guess")
        out = runner("--game", "dry-run", "--role", "producer", "--routine", "daily digest")
        got = records("producer")
        check(out["_code"] == 0 and len(got) == 1 and got[0]["how"] == "file" and got[0]["did"] == ["completed=0"]
              and "daily digest" in got[0]["prompt"] and got[0]["model"] == tiers["standard"],
              "a named routine runs, with the prompt in a file for an agent that takes one")
        out = runner("--game", "dry-run", "--role", "art-audio")
        check(out["_code"] == 1 and "--message" in out.get("message", ""), "a role with no routine asks for a message")
        out = runner("--game", "dry-run", "--role", "art-audio", "--message", "Say hello & \"quote\" 100% <ok>.")
        got = records("art-audio")
        check(out["_code"] == 0 and len(got) == 1 and "A message from the designer:\nSay hello & \"quote\" 100% <ok>." in got[0]["prompt"]
              and "Routine:" not in got[0]["prompt"], "--message runs a role with the designer's words, kept exactly")
        out = runner("--game", "dry-run", "--role", "art-audio", "--last")
        check(out.get("action") == "last" and "The stand-in art-audio did" in out.get("reply", "") and len(records("art-audio")) == 1,
              "--last prints the role's latest reply and starts nothing")
        out = runner("--game", "dry-run", "--role", "director")
        check(out["_code"] == 1 and "coder" in out.get("message", ""), "an unknown role is refused, with the roles there are")
        out = runner("--game", "no-such-game", "--role", "coder")
        check(out["_code"] == 1 and "team" in out.get("message", ""), "an unknown game is refused")
        out = runner("--game", "dry-run", "--role", "coder", "--agent", "by-stdin", "--dry-run")
        check(out.get("prompt_goes_by") == "stdin" and "stand-in-strong" in out["command"], "--agent picks another agent for one run")
        if sys.platform == "win32":
            (root / "agent.cmd").write_text("@echo off\r\n", encoding="utf-8")
            write_settings(agents={"batch": [str(root / "agent.cmd"), "{prompt}"]}, agent="batch", role_agents={})
            out = runner("--game", "dry-run", "--role", "coder", "--dry-run")
            check(out["_code"] == 1 and "batch file" in out.get("message", ""),
                  "a prompt is never passed to a Windows batch file as an argument")
            write_settings()
        else:
            check(True, "(the batch file check is for Windows)")

        print("== the workspace follows the kit")
        team = json.loads(team_path.read_text(encoding="utf-8"))
        agents_md = team_path.parent / "coder" / "AGENTS.md"
        agents_md.write_text(rendered + "\nA new rule.\n", encoding="utf-8")
        (ws / "coder" / ".agents/skills/my-own/SKILL.md").parent.mkdir(parents=True)
        (ws / "coder" / ".agents/skills/my-own/SKILL.md").write_text("mine", encoding="utf-8")
        (ws / "coder" / ".agents/skills/work-task/SKILL.md").write_text("edited in place", encoding="utf-8")
        coder = next(r for r in team["roles"] if r["role"] == "coder")
        coder["skills"].remove("write-questions"); coder["skill_paths"].pop("write-questions")
        coder["workspace_files"] = [{"from": str(stand_in), "to": "tools/helper.py"}]
        team_path.write_text(json.dumps(team, indent=2), encoding="utf-8")
        out = runner("--game", "dry-run", "--role", "coder")
        g = records("coder")[-1]
        check(g["agents_md"].endswith("A new rule.\n") and g["skills"][".agents/skills"] == ["my-own", "work-task"]
              and g["skills"][".claude/skills"] == ["work-task"]
              and (ws / "coder" / ".agents/skills/work-task/SKILL.md").read_text(encoding="utf-8") != "edited in place"
              and (ws / "coder" / "tools" / "helper.py").exists(),
              "the next run brings in changed rules and skills, drops a skill the role lost, and keeps what is not the kit's")
        check("AGENTS.md" in out.get("workspace_changed", []) and "removed .agents/skills/write-questions" in out["workspace_changed"],
              "and says what it changed")
        run_json(setup_args)  # back to the kit's own team

        print("== two runs of one role never overlap")
        (root / "NO-GATE").touch()
        (root / "HOLD-coder").touch()
        before = len(records("coder"))
        first = subprocess.Popen([PY, str(RUNNER), "--game", "dry-run", "--role", "coder"], cwd=str(KIT),
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        lock = ws / "coder" / ".runner" / "run.lock"
        check(wait_for(lock.exists, 20), "a run takes the role's lock")
        out = runner("--game", "dry-run", "--role", "coder")
        check(out["_code"] == 2 and out.get("action") == "busy" and not list((ws / "coder" / ".runner" / "pending").glob("*.json")),
              "a timed run that finds the role running starts nothing and leaves nothing")
        out = runner("--game", "dry-run", "--role", "coder", "--reason", "QA asked for changes on task 100-x.")
        out2 = runner("--game", "dry-run", "--role", "coder", "--reason", "The next task in the queue is ready to start.")
        check(out["_code"] == 2 and out.get("action") == "noted" and out2.get("action") == "noted"
              and len(list((ws / "coder" / ".runner" / "pending").glob("*.json"))) == 1,
              "a woken run that finds the role running leaves one note for it")
        out = runner("--game", "dry-run", "--role", "qa")
        check(out["_code"] == 0 and out.get("action") == "ran", "another role is not held up by it")
        (root / "HOLD-coder").unlink()
        first_out, _ = first.communicate(timeout=60)
        first_json = json.loads(first_out.decode("utf-8", errors="replace"))
        got = records("coder")[before:]
        check(first.returncode == 0 and len(got) == 2 and len(first_json.get("then", [])) == 1
              and "Why this run was started" not in got[0]["prompt"]
              and "Why this run was started: The next task in the queue is ready to start." in got[1]["prompt"],
              "the run that was going does the noted run when it finishes, once, with the latest reason")
        check(len(got) == 2 and got[1]["started"] >= got[0]["ended"] and not lock.exists()
              and not list((ws / "coder" / ".runner" / "pending").glob("*.json")),
              "one after the other, and the lock and the note are gone afterwards")
        lock.write_text(json.dumps({"pid": 999999, "time": time.time(), "started": "long ago"}), encoding="utf-8")
        (ws / "coder" / ".runner" / "pending" / "dry-run-work-the-queue.json").write_text(
            json.dumps({"routine": "dry-run: work the queue", "reason": "Left for the run that died."}), encoding="utf-8")
        before = len(records("coder"))
        out = runner("--game", "dry-run", "--role", "coder")
        got = records("coder")[before:]
        check(out["_code"] == 0 and out.get("action") == "ran" and not lock.exists(), "a lock left by a run that died is taken over")
        check(len(got) == 1 and "Why this run was started: Left for the run that died." in got[0]["prompt"]
              and "then" not in out and not list((ws / "coder" / ".runner" / "pending").glob("*.json")),
              "and the note left for that run is covered by this one, not run a second time")

        print("== a run that never ends is stopped")
        (root / "SLEEP").touch()
        before = len(records())
        t0 = time.time()
        out = runner("--game", "dry-run", "--role", "coder", "--timeout-minutes", "0.05")
        check(out["_code"] == 1 and out.get("action") == "timed_out" and time.time() - t0 < 60 and not lock.exists(),
              "an agent past the time limit is stopped, the run fails, and the lock is freed")
        (root / "SLEEP").unlink()
        sleeper = int((root / "sleeper.pid").read_text(encoding="utf-8"))
        check(wait_for(lambda: not run_role.pid_alive(sleeper), 10) and len(records()) == before
              and "TIMED OUT" in (ws / "coder" / ".runner" / "runs.log").read_text(encoding="utf-8"),
              "the stopped agent's process is gone, and the log says what happened")

        print("== cost controls: a cap on a role's runs, and the counts")
        import usage
        runs_log = ws / "coder" / ".runner" / "runs.log"

        def stamp(seconds_ago):
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds_ago))
        runs_log.write_text(f"{stamp(25 * 3600)} 'dry-run: work the queue' exit=0 30s quiet log=a.log\n"
                            f"{stamp(300)} 'dry-run: work the queue' exit=1 90s TIMED OUT reason='The queue has a task.' log=b.log\n"
                            f"{stamp(200)} 'message' exit=0 31s log=c.log\n"
                            "a line that is not a run\n"
                            # Three that look like runs and are not: cut off before log=, with words in front, with no seconds.
                            f"{stamp(100)} 'dry-run: work the queue' exit=0 12s\n"
                            f"note: {stamp(100)} 'dry-run: work the queue' exit=0 12s log=d.log\n"
                            f"{stamp(100)} 'dry-run: work the queue' exit=0 twelve log=e.log\n", encoding="utf-8")
        got = usage.read_runs(ws / "coder")
        check([(r["quiet"], r["timed_out"], r["by_hand"], r["seconds"]) for r in got]
              == [(True, False, False, 30), (False, True, False, 90), (False, False, True, 31)]
              and usage.recent(ws / "coder") == 2 and usage.recent(ws / "no-such-role") == 0,
              "usage.py reads a role's runs from its runs.log, and counts the ones of the last 24 hours")
        (root / "long-log" / ".runner").mkdir(parents=True)
        (root / "long-log" / ".runner" / "runs.log").write_bytes(
            "".join(f"{stamp(60 * n)} 'dry-run: review' exit=0 5s log=r{n}.log\n" for n in range(50, 0, -1)).encode())
        end = usage.read_runs(root / "long-log", tail_bytes=1000)
        check(len(usage.read_runs(root / "long-log")) == 50 and 5 < len(end) < 20 and all(r["seconds"] == 5 for r in end)
              and end[-1]["at"] == max(r["at"] for r in usage.read_runs(root / "long-log")),
              f"of a long runs.log only the end is read, and the line the cut falls in is left out: {len(end)} of 50")
        write_settings(max_runs_per_day={"default": 0, "coder": 3})
        pending = ws / "coder" / ".runner" / "pending"
        before, before_qa = len(records("coder")), len(records("qa"))
        out = runner("--game", "dry-run", "--role", "coder")
        check(out["_code"] == 0 and out.get("action") == "ran" and len(records("coder")) == before + 1,
              "under its cap a role's timed run starts as before")
        out = runner("--game", "dry-run", "--role", "coder")
        check(out["_code"] == 2 and out.get("action") == "capped" and out.get("runs_last_24h") == 3 and out.get("max_runs_per_day") == 3
              and len(records("coder")) == before + 1 and not list(pending.glob("*.json")),
              f"at its cap a timed run starts no agent and leaves nothing: {out.get('message')}")
        out = runner("--game", "dry-run", "--role", "coder", "--dry-run")
        check(out["_code"] == 0 and out.get("ok") and out.get("action") != "capped" and len(records("coder")) == before + 1,
              "--dry-run is not held back by the cap")
        out = run_json([PY, RUNNER], cwd=Path.home(),  # the way the gate wakes a role: by the environment alone
                       env=dict(os.environ, STUDIO_WAKE_ROLE="coder", STUDIO_WAKE_ROUTINE="work the queue",
                                STUDIO_WAKE_EVENT="changes_requested", STUDIO_WAKE_AGENT="Dry Run Coder",
                                STUDIO_WAKE_REASON="QA asked for changes on task 100-x.", STUDIO_GAME="Dry Run",
                                STUDIO_REPO=str(repo)))
        check(out["_code"] == 2 and out.get("action") == "capped" and len(list(pending.glob("*.json"))) == 1
              and "kept" in out.get("message", "") and len(records("coder")) == before + 1,
              "at its cap a woken run starts no agent, and its reason is kept for the role's next run")
        out = runner("--game", "dry-run", "--role", "qa")
        check(out["_code"] == 0 and out.get("action") == "ran" and len(records("qa")) == before_qa + 1,
              "a role with no cap of its own is not held back")
        out = runner("--game", "dry-run", "--role", "coder", "--message", "Do one thing by hand.")
        got = records("coder")[before + 1:]
        check(out["_code"] == 0 and out.get("action") == "ran" and len(got) == 2 and len(out.get("then", [])) == 1
              and "Do one thing by hand." in got[0]["prompt"]
              and "Why this run was started: QA asked for changes on task 100-x." in got[1]["prompt"]
              and not list(pending.glob("*.json")),
              "a run by hand with --message starts at the cap, and does the kept run after it")
        check("capped, 3 runs in 24 hours and the cap is 3" in (shared / "runner.log").read_text(encoding="utf-8"),
              "runner.log says when a run was held back by the cap")
        write_settings(max_runs_per_day={"default": 1, "qa": 0})
        out, out_qa = runner("--game", "dry-run", "--role", "coder"), runner("--game", "dry-run", "--role", "qa")
        check(out.get("action") == "capped" and out.get("max_runs_per_day") == 1 and out_qa.get("action") == "ran",
              "one cap for every role holds the Coder, and 0 for QA under it leaves QA with no cap")
        write_settings(max_runs_per_day={"default": 0, "coder": 3})
        out = run_json([PY, RUNNER.parent / "usage.py", "--game", "dry-run", "--days", "10000000"])
        check(out.get("ok") and len(out["roles"]["coder"]["days"]) == 90, "usage.py lists 90 days at most")
        out = run_json([PY, RUNNER.parent / "usage.py", "--game", "dry-run"])
        coder, qa = out.get("roles", {}).get("coder", {}), out.get("roles", {}).get("qa", {})
        check(out.get("ok") and coder.get("cap") == 3 and qa.get("cap") is None
              and coder["last_24h"] == {"runs": 5, "quiet": coder["last_24h"]["quiet"], "timed_out": 1, "by_hand": 2,
                                        "minutes": coder["last_24h"]["minutes"]}
              and len(coder["days"]) == 7 and coder["days"][0]["day"] == time.strftime("%Y-%m-%d")
              and sum(d["runs"] for d in coder["days"]) == 6,
              f"usage.py prints each role's runs of the last 24 hours, its cap, and the runs per day: {coder.get('last_24h')}")
        # The page's own list of games: a game is known there by its repo folder, DryRun, and its shared folder is dry-run.
        page_code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import inbox_server; "
                     "games = {g['id']: g for g in inbox_server.state()['games']}; "
                     "print(json.dumps({'ids': sorted(games), 'runs': games.get('DryRun', {}).get('runs'), "
                     "'never ran': inbox_server.runs_view({'id': 'x', 'repo': sys.argv[2]}), "
                     # How often the runner's folder is on the path. By its last two parts: on GitHub's own
                     # machines the word "runner" is in every path there is.
                     "'path': sum(p.replace(chr(92), '/').rstrip('/').endswith('tools/runner') for p in sys.path)}))")
        # Two folders that sort before dry-run: a team file that is no team, and an older slug for the same repo that never ran.
        for name, text in (("aaa-no-team", "[1, 2]"), ("aab-older-slug", json.dumps({"repo": str(repo), "schedule": "quiet"}))):
            (shared / name / "team").mkdir(parents=True)
            (shared / name / "team" / "team.json").write_text(text, encoding="utf-8")
        page = run_json([PY, "-c", page_code, KIT / "inbox", root / "no-such-game"])
        for name in ("aaa-no-team", "aab-older-slug"):
            shutil.rmtree(shared / name)
        check("DryRun" in page.get("ids", []) and (page.get("runs") or {}).get("schedule") == "active"
              and page["runs"]["roles"]["coder"]["last_24h"]["runs"] == 5 and page["runs"]["roles"]["coder"]["cap"] == 3
              and page.get("never ran") is None and page.get("path") == 1
              and "game.runs.roles" in (KIT / "inbox" / "index.html").read_text(encoding="utf-8")
              and "g.runs = n.runs" in (KIT / "inbox" / "index.html").read_text(encoding="utf-8"),
              f"the inbox page is given the same counts for a game that has run on the runner, found by its repo: {page.get('ids')}")
        print("== what a game's AI playtests used")
        DAY = 24 * 3600
        calls_log = repo / ".git" / "studio" / "playtest-calls.jsonl"
        check(usage.playtest_summary(repo) is None and usage.playtest_view(repo) is None and usage.read_calls(root / "no-such-game") == [],
              "a game with no playtest call on record has no playtest numbers")
        # One real line first, from the game's own copy of the bridge: a call that reaches no server.
        (root / "ask.json").write_text(json.dumps({"backend": "openai-compatible", "base_url": "", "model": "m-local",
                                                   "system": "", "prompt": "p", "schema": {}}), encoding="utf-8")
        ask_env = {k: v for k, v in os.environ.items() if k not in ("STUDIO_AI_BASE_URL", "STUDIO_LOCK_RUN")}
        subprocess.run([PY, str(repo / "tools" / "ai_player" / "ask_model.py"), str(root / "ask.json"), str(root / "answer.json")],
                       env=ask_env, creationflags=NO_WINDOW)
        real = usage.read_calls(repo)
        check(len(real) == 1 and real[0]["ok"] is False and real[0]["cost_usd"] is None and real[0]["model"] == "m-local"
              and abs(real[0]["at"] - time.time()) < 120 and not run(["git", "status", "--porcelain"], repo).stdout.strip(),
              f"the game's own ask_model.py writes where usage.py reads, and git never sees it: {real}")

        def call(seconds_ago, run="", cost=None, tin=None, tout=None, ok=True, secs=30.0, model="sonnet"):
            return json.dumps({"at": stamp(seconds_ago), "run": run, "backend": "claude-cli", "model": model, "ok": ok,
                               "attempts": 1, "seconds": secs, "cost_usd": cost, "tokens_in": tin, "tokens_out": tout}) + "\n"
        claude = (call(9 * DAY, "playtest-old", 5.0, 9, 9)                                        # older than seven days
                  + call(3 * DAY, "playtest-a", 0.5, 400_000, 20_000) + call(3 * DAY - 60, "playtest-a", 0.25, 300_000, 15_000)
                  + call(7200, "playtest-b", 1.0, 500_000, 3_000, secs=600) + call(7100, "playtest-b", 0.92, 12_345, 2_000, secs=1260)
                  + "not json at all\n" + '{"at": "yesterday", "cost_usd": 3}\n' + '["a", "list"]\n'
                  + '{"at": "%s", "cost_usd": -4, "tokens_in": 5.5, "tokens_out": true, "seconds": "long", "ok": "yes"}\n' % stamp(50))
        calls_log.write_text(claude, encoding="utf-8")
        got = usage.read_calls(repo)
        odd = got[-1] if got else {}
        check(len(got) == 6 and odd["cost_usd"] is None and odd["tokens_in"] is None and odd["tokens_out"] is None
              and odd["seconds"] == 0 and odd["ok"] is False and odd["run"] == "",
              f"lines that are no call are skipped, and a number a line got wrong counts as not reported: {odd}")
        # The record is a file anything in the game's repo can write. None of these may stop the page or bend its numbers.
        ahead = lambda seconds: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))  # noqa: E731
        calls_log.write_text(
            "[" * 100_000 + "\n"                                                      # nested past what json will read
            + '{"at": "3001-06-01T00:00:00Z", "run": "far", "cost_usd": 9}\n'          # a date no clock can show
            + '{"at": "%s", "run": "soon", "cost_usd": 5}\n' % ahead(3600)             # an hour from now
            + '{"at": "%s", "run": "p\\ud800lay\\u0007", "model": "m\\ud800x", "cost_usd": 0, "tokens_in": 5, "tokens_out": null}\n' % stamp(90)
            + '{"at": "%s", "run": 7, "model": ["a"], "cost_usd": 0.5, "tokens_in": 5, "tokens_out": 2}\n' % ahead(60), encoding="utf-8")
        try:
            got = usage.read_calls(repo)
            view = usage.playtest_view(repo)
            sent = json.dumps(view, ensure_ascii=False).encode("utf-8")
        except Exception as e:
            got, view, sent = [], {}, repr(e)
        check(len(got) == 2 and (got[0]["run"], got[0]["model"]) == ("play", "mx") and got[0]["cost_usd"] is None
              and (got[0]["tokens_in"], got[0]["tokens_out"]) == (None, None)
              and (got[1]["run"], got[1]["model"], got[1]["cost_usd"]) == ("", "", 0.5)
              and isinstance(sent, bytes) and view["last_24h"]["calls"] == 2 and view["last_24h"]["cost_usd"] == 0.5
              and view["rows"][0]["value"] == "$0.50 or more"
              and view["rows"][0]["detail"] == "1 playtest · 2 model calls · 2 failed · under 1 min · 5 tokens in, 2 out · "
                                               "1 call reported no cost · 1 call reported no tokens · mx",
              "a line too deep to read or dated after now is skipped, a name is cleaned of what cannot be printed, a cost "
              f"of 0 and one-sided tokens count as not reported, and the page can still be sent: {got}, {sent if isinstance(sent, str) else view.get('rows')}")
        calls_log.write_text(claude.rsplit("\n", 2)[0] + "\n", encoding="utf-8")  # without that odd line
        s = usage.playtest_view(repo)
        day, week = (s or {}).get("last_24h", {}), (s or {}).get("last_7_days", {})
        check(day == {"cut_short": False, "calls": 2, "failed": 0, "playtests": 1, "calls_outside_lock_run": 0, "seconds": 1860, "cost_usd": 1.92,
                      "calls_without_cost": 0, "tokens_in": 512_345, "tokens_out": 5_000, "calls_without_tokens": 0,
                      "models": ["sonnet"]}
              and week.get("calls") == 4 and week.get("playtests") == 2 and week.get("cost_usd") == 2.67
              and [p["run"] for p in s["playtests"]] == ["playtest-b", "playtest-a"] and s["playtests"][0]["cost_usd"] == 1.92
              and s["playtests"][0]["first_call"] == stamp(7200) and s["playtests"][0]["last_call"] == stamp(7100),
              f"the calls of the last 24 hours and the last seven days are added up, and each playtest by its name: {day}")
        check(s["rows"] == [{"label": "Last 24 hours", "value": "$1.92",
                             "detail": "1 playtest · 2 model calls · 31 min · 512k tokens in, 5,000 out · sonnet"},
                            {"label": "Last 7 days", "value": "$2.67",
                             "detail": "2 playtests · 4 model calls · 32 min · 1.2M tokens in, 40k out · sonnet"}]
              and s["note"] == usage.PLAYTEST_NOTE, f"the page's rows give the cost first, then what it was for: {s['rows']}")

        # A server that reports tokens and no price. The page must say the cost is not known, and never $0.
        calls_log.write_text(call(600, "playtest-c", None, 80_000, 900, model="gemini-x") + call(500, "playtest-c", None, 70_000, 800, model="gemini-x")
                             + call(400, "", None, None, None, ok=False, secs=2, model="gemini-x"), encoding="utf-8")
        s = usage.playtest_view(repo)
        check(s["last_24h"]["cost_usd"] is None and s["last_24h"]["calls_without_cost"] == 3
              and s["rows"][0]["value"] == "cost not known" and "$" not in json.dumps(s["rows"])
              and s["rows"][0]["detail"] == "1 playtest · 3 model calls · 1 failed · 1 min · 150k tokens in, 1,700 out · "
                                            "1 call reported no tokens · gemini-x"
              and s["last_24h"]["calls_outside_lock_run"] == 1,
              f"with no cost reported the row says so and shows the tokens, never $0: {s['rows'][0]}")
        # Some calls priced and some not: the cost is a floor, and the row says how many calls it leaves out.
        calls_log.write_text(call(600, "playtest-d", 0.004, 100, 10, secs=5) + call(500, "playtest-d", None, None, None, ok=False, secs=5)
                             + call(8 * 3600 * 3, "", 0.002, 50, 5, secs=4, model="haiku"), encoding="utf-8")
        s = usage.playtest_view(repo)
        check(s["rows"][0]["value"] == "under $0.01 or more"
              and s["rows"][0]["detail"] == "1 playtest · 2 model calls · 1 failed · under 1 min · 100 tokens in, 10 out · "
                                            "1 call reported no cost · 1 call reported no tokens · sonnet"
              and s["rows"][1]["value"] == "$0.01 or more" and s["rows"][1]["detail"].endswith("haiku, sonnet")
              and usage.playtest_row(usage.tally([])) == ("none", "") and usage.money(1234.5) == "$1,234.50",
              f"a cost that leaves calls out is given as a floor, and so are tokens: {s['rows']}")
        # Every call priced, one with no tokens: the cost is whole, and the tokens say they are not.
        calls_log.write_text(call(600, "playtest-f", 0.5, 100, 10) + call(500, "playtest-f", 0.25, None, None), encoding="utf-8")
        s = usage.playtest_view(repo)
        check(s["rows"][0]["value"] == "$0.75"
              and s["rows"][0]["detail"] == "1 playtest · 2 model calls · 1 min · 100 tokens in, 10 out · 1 call reported no tokens · sonnet",
              f"tokens that leave a call out say so, also when every call has a cost: {s['rows'][0]}")
        calls_log.write_text(call(2 * DAY, "playtest-e", 0.3, 1000, 100), encoding="utf-8")
        s = usage.playtest_view(repo)
        check(s["rows"][0] == {"label": "Last 24 hours", "value": "none", "detail": ""} and s["rows"][1]["value"] == "$0.30",
              "a day with no playtest says none, beside the week's numbers")
        # The second checkout a playtest runs from names the same record, through its .git file.
        side = root / "side-checkout"
        made_side = run(["git", "worktree", "add", "--detach", str(side)], repo)
        for name, text in (("dot-git-none", "not a git file"), ("dot-git-sep", "gitdir: ../sep-store\n")):
            (root / name).mkdir()
            (root / "sep-store").mkdir(exist_ok=True)
            (root / name / ".git").write_text(text, encoding="utf-8")
        check(made_side.returncode == 0 and (side / ".git").is_file() and usage.git_folder(side) == (repo / ".git").resolve()
              and len(usage.read_calls(side)) == 1 and usage.git_folder(root) is None
              and usage.git_folder(root / "dot-git-none") is None
              and (usage.git_folder(root / "dot-git-sep") or root).resolve() == (root / "sep-store").resolve()
              and usage.git_folder(repo / "tools") is None,
              f"a second checkout of the game leads to the same record, and a folder that is no checkout to none: {made_side.stderr}")
        run(["git", "worktree", "remove", "--force", str(side)], repo)
        long_game = root / "long-record"
        (long_game / ".git" / "studio").mkdir(parents=True)
        (long_game / ".git" / "studio" / "playtest-calls.jsonl").write_text("".join(call(60 * n, "p", 0.01, 1, 1) for n in range(50, 0, -1)), encoding="utf-8")
        end = usage.read_calls(long_game, tail_bytes=1500)
        check(len(usage.read_calls(long_game)) == 50 and 3 < len(end) < 12 and end[-1]["at"] == max(c["at"] for c in usage.read_calls(long_game)),
              f"of a long record only the end is read: {len(end)} of 50")
        # A week busier than one read holds. The numbers must be the whole week's, or say they are not.
        s = usage.playtest_summary(long_game, tail_bytes=1500)
        check(s["last_7_days"]["calls"] == 50 and s["last_7_days"]["cost_usd"] == 0.5 and not s["last_7_days"]["cut_short"]
              and not s["playtests"][0]["cut_short"] and usage.playtest_row(s["last_7_days"])[0] == "$0.50",
              f"a week with more calls than one read holds is read further back until it is whole: {s['last_7_days']}")
        s = usage.playtest_summary(long_game, tail_bytes=1500, max_bytes=3000)
        cost, rest = usage.playtest_row(s["last_7_days"])
        check(s["last_7_days"]["cut_short"] and s["last_24h"]["cut_short"] and s["playtests"][0]["cut_short"]
              and 5 < s["last_7_days"]["calls"] < 30 and cost.endswith(" or more") and cost.startswith("$0.")
              and "older calls were not read, the record is too long" in rest,
              f"a record too long to read back that far gives its numbers as a floor and says why: {cost}, {rest}")
        old_and_new = root / "old-record"
        (old_and_new / ".git" / "studio").mkdir(parents=True)
        (old_and_new / ".git" / "studio" / "playtest-calls.jsonl").write_text(
            "".join(call(9 * DAY + 60 * n, "old", 0.01, 1, 1) for n in range(50, 0, -1)) + "".join(call(60 * n, "new", 0.02, 1, 1) for n in range(5, 0, -1)),
            encoding="utf-8")
        s = usage.playtest_summary(old_and_new, tail_bytes=1500, max_bytes=1500)
        check(s["last_7_days"]["calls"] == 5 and s["last_7_days"]["cost_usd"] == 0.1 and not s["last_7_days"]["cut_short"],
              f"a read that reaches past the start of the week is whole, however long the record before it: {s['last_7_days']}")

        calls_log.write_text(call(7200, "playtest-b", 1.0, 500_000, 3_000, secs=600), encoding="utf-8")
        out = run_json([PY, RUNNER.parent / "usage.py", "--game", "dry-run"])
        alone = run_json([PY, RUNNER.parent / "usage.py", "--repo", repo])
        nowhere = run_json([PY, RUNNER.parent / "usage.py", "--repo", root])
        check(out.get("ok") and out["playtests"]["last_24h"]["cost_usd"] == 1.0 and "rows" not in out["playtests"]
              and Path(out["repo"]) == repo and "roles" in out
              and alone.get("ok") and alone["playtests"] == out["playtests"] and "roles" not in alone
              and nowhere.get("ok") is False and "not the top folder" in nowhere.get("message", ""),
              "usage.py prints the playtests of a team's game beside its runs, and of any game's repo alone with --repo")
        page = run_json([PY, "-c", "import json, sys; sys.path.insert(0, sys.argv[1]); import inbox_server; "
                                   "games = {g['id']: g for g in inbox_server.state()['games']}; "
                                   "print(json.dumps({'playtests': games.get('DryRun', {}).get('playtests'), "
                                   "'none': inbox_server.playtests_view({'id': 'x', 'repo': sys.argv[2]})}))",
                         KIT / "inbox", root / "no-such-game"])
        check((page.get("playtests") or {}).get("rows", [{}])[0].get("value") == "$1.00" and page["playtests"]["note"] == usage.PLAYTEST_NOTE
              and page.get("none") is None,
              f"the inbox page is given a game's playtest rows, on any harness: {page.get('playtests')}")
        # The page's own script, run by Node with no browser (tests/inbox_page.js): what the Queue tab shows for
        # those rows, and after the page checks again. GitHub's machines have Node. A computer without it skips this.
        node = shutil.which("node")
        if not node and os.environ.get("GITHUB_ACTIONS"):
            check(False, "this GitHub machine has no Node, so the inbox page's own script was not run: add a step that installs it")
        elif node:
            quiet = {"ok": True, "task": None, "queue": [], "failed": [], "done": 0, "recent": [], "lock": None,
                     "stop_file": False, "backlog": []}
            later = {"rows": [{"label": "Last 24 hours", "value": "cost not known", "detail": "<b>3 model calls</b>"}], "note": "A note."}
            for name, first in (("first.json", page["playtests"]), ("later.json", later)):
                (root / name).write_text(json.dumps({"games": [
                    {"id": "A", "name": "Game A", "repo": "a", "sets": [], "work": quiet, "runs": None, "playtests": first},
                    {"id": "B", "name": "Game B", "repo": "b", "sets": [], "work": quiet, "playtests": None, "runs": {
                        "schedule": "quiet", "roles": {"coder": {"cap": 3, "days": [{"runs": 2}, {"runs": 4}], "last_24h": {
                            "runs": 2, "quiet": 1, "timed_out": 0, "by_hand": 0, "minutes": 7}}}}}]}), encoding="utf-8")
            shown = run([node, KIT / "tests" / "inbox_page.js", KIT / "inbox" / "index.html", root / "first.json", root / "later.json"], KIT)
            try:
                seen = [{g["game"]: {s["title"]: s for s in g["sets"]} for g in tab} for tab in json.loads(shown.stdout)]
            except Exception:
                seen = [{}, {}]
            box, box_later = seen[0].get("Game A", {}).get("AI playtests", {}), seen[1].get("Game A", {}).get("AI playtests", {})
            check(box.get("rows") == [[r["label"], r["value"], r["detail"]] for r in page["playtests"]["rows"]]
                  and box.get("lines") == [usage.PLAYTEST_NOTE] and "AI playtests" not in seen[0].get("Game B", {"AI playtests": 1})
                  and "Queued (0)" in seen[0].get("Game B", {}),
                  f"the page's script draws a game's playtest rows and note on the Queue tab, and no box for a game with none: {box or shown.stderr[-300:]}")
            ran = seen[0].get("Game B", {}).get("Runs in the last 24 hours", {})
            check(ran.get("rows") == [["coder", "2 of 3 runs", "1 found nothing to do · 7 min · 6 in 7 days"]]
                  and (ran.get("lines") or [""])[0].startswith("Schedule: quiet.") and "Runs in the last 24 hours" not in seen[0].get("Game A", {}),
                  f"it draws a game's runs per role too, with the cap and the schedule: {ran}")
            check(box_later.get("rows") == [["Last 24 hours", "cost not known", "<b>3 model calls</b>"]] and box_later.get("lines") == ["A note."],
                  f"when the page checks again it shows the new numbers, as plain text: {box_later or shown.stderr[-300:]}")
        else:
            print("   (Node is not on this computer, so the inbox page's own script was not run. GitHub runs it.)")
        calls_log.unlink()

        for what, bad in (("a cap below 0", {"max_runs_per_day": -1}), ("a cap that is text", {"max_runs_per_day": {"coder": "ten"}}),
                          ("a cap that is true", {"max_runs_per_day": True}), ("a schedule that is a number", {"schedule": 4}),
                          ("a cap for a role the kit does not have", {"max_runs_per_day": {"Coder": 3}}),
                          ("an image limit below 0", {"paid_image_limit": -1}), ("an image limit that is text", {"paid_image_limit": "25"})):
            write_settings(**bad)
            out = run_json([PY, KIT / "kit_config.py"])
            check(out["_code"] != 0 and next(iter(bad)) in out.get("message", ""), f"{what} in the settings file is refused by name")
        write_settings(max_runs_per_day=12, schedule={"default": "active", "dry-run": "quiet"}, paid_image_limit=7)
        out = run_json([PY, KIT / "kit_config.py"])
        check(out.get("max_runs_per_day") == {"default": 12} and out.get("schedule") == {"default": "active", "dry-run": "quiet"}
              and out.get("paid_image_limit") == 7, "one cap for every role, a schedule per game and an image limit are read")

        print("== cost controls: schedules, and the paid image limit")
        def render(out_name, slug="dry-run", *more):
            r = run_json([PY, KIT / "render_roles.py", "--name", "Dry Run", "--slug", slug, "--repo", repo, "--out", root / out_name,
                          "--provider", "anthropic", *more])
            team = json.loads((root / out_name / "team.json").read_text(encoding="utf-8")) if r.get("ok") else {}
            return r, team, {x["name"].split(": ")[-1]: x for role in team.get("roles", []) for x in role["routines"]}
        r, team, quiet = render("team-quiet")
        check(r.get("schedule") == "quiet" and team.get("schedule") == "quiet"
              and quiet["work the queue"]["schedule"] == {"kind": "interval", "amount": 240, "unit": "minutes"}
              and quiet["review"]["fallback_schedule"] == {"kind": "interval", "amount": 240, "unit": "minutes"}
              and quiet["after a task"]["fallback_schedule"]["amount"] == 240
              and quiet["review"]["schedule"]["kind"] == "linked",
              "the schedule kit.local.json gives a game sets every interval, a routine's own and its fallback")
        check(quiet["daily digest"]["schedule"] == {"kind": "daily", "time": "08:30"}
              and quiet["weekly playtest"]["schedule"]["kind"] == "weekly"
              and "More than 7 paid\nimages" in (root / "team-quiet" / "art-audio" / "AGENTS.md").read_text(encoding="utf-8"),
              "daily and weekly routines keep their times, and the Art and Audio role is told the paid image limit in force")
        r, team, other = render("team-other-game", "another-game")
        r2, team2, forced = render("team-forced", "dry-run", "--schedule", "active")
        spec = json.loads((KIT / "routines.json").read_text(encoding="utf-8"))
        written = {x["name"].split(": ")[-1]: x for role in spec["roles"].values() for x in role.get("routines", [])}
        check(team.get("schedule") == "active" and team2.get("schedule") == "active"
              and all(other[n].get(k) == written[n].get(k) == forced[n].get(k) for n in written for k in ("schedule", "fallback_schedule")),
              "another game gets the default, --schedule overrules the settings, and \"active\" is routines.json as written")
        r, team, _ = render("team-no-such-schedule", "dry-run", "--schedule", "hourly-ish")
        check(r["_code"] != 0 and "hourly-ish" in r.get("message", "") and "active, quiet" in r["message"]
              and not (root / "team-no-such-schedule").exists(),
              "a schedule routines.json does not have stops the render, and the message names the ones it has")
        sys.path.insert(0, str(KIT))
        import render_roles
        import setup_team

        def refused(schedules, name="quiet"):
            try:
                render_roles.schedule_named({"schedules": schedules}, name)
            except ValueError as e:
                return "active" in str(e) or "schedules" in str(e)
            return False
        check(all(refused(s) for s in ({"quiet": {"interval_minute": 240}}, {"quiet": {"interval_minutes": None}},
                                       {"quiet": {"interval_minutes": 0}}, {"quiet": {"interval_minutes": 1440}},
                                       {"quiet": {"interval_minutes": True}}, {"quiet": {"interval_minutes": "240"}},
                                       {"quiet": 240}, {"other": {}}, ["quiet"], "quiet"))
              and render_roles.schedule_named({"schedules": {"quiet": {"interval_minutes": 240, "_why": "x"}}}, "quiet")
              == {"interval_minutes": 240, "_why": "x"} and render_roles.schedule_named({}, "active") == {},
              "a schedule is {} or one interval_minutes from 1 to 1439: a misspelt key or another shape is refused")
        ninety = {"roles": [{"role": "coder", "active": True, "routines": [
            {"name": "x: work the queue", "schedule": {"kind": "interval", "amount": 90, "unit": "minutes"}}]}]}
        check(setup_team.timed_runs_a_day(ninety) == 16 and setup_team.timed_runs_a_day(ninety, cron=True) == 24
              and setup_team.cron_interval(45) == ("*/30 * * * *", 30) and setup_team.cron_interval(240) == ("0 */4 * * *", 240),
              "the timed runs a day are counted as cron will run them, where cron cannot do the interval asked for")
        out = run_json(setup_args)
        script = (team_path.parent / ("timers.cmd" if sys.platform == "win32" else "timers.sh")).read_text(encoding="utf-8")
        every_four, daily = ("/SC MINUTE /MO 240", "/SC DAILY /ST 08:30") if sys.platform == "win32" else ("0 */4 * * * ", "30 8 * * * ")
        check(out.get("ok") and out["timers"]["schedule"] == "quiet" and out["timers"]["timed_runs_a_day"] == 19
              and script.count(every_four) == 3 and script.count(daily) == 1,
              f"setup_team.py writes the quiet timers, and says about how many timed runs a day they are: {out.get('timers')}")
        prompt_file = root / "image-prompt.txt"
        prompt_file.write_text("A red square.", encoding="utf-8")
        write_settings(paid_image_limit=0)
        # Nothing is sent: the limit is asked first. The proxy that is not there is for a test that goes wrong.
        image = [PY, KIT / "tools" / "art" / "gen_image.py", "--prompt-file", prompt_file, "--out", root / "never.png", "--api"]
        image_env = dict(os.environ, GEMINI_API_KEY="stand-in-not-a-key", HTTPS_PROXY="http://127.0.0.1:9",
                         HTTP_PROXY="http://127.0.0.1:9", HOME=str(root), USERPROFILE=str(root))  # its record of paid images
        r = run_json(image, env=image_env)
        check(r.get("ok") is False and "More than 0 needs" in r.get("message", "") and not (root / "never.png").exists(),
              f"gen_image.py holds paid images to the limit in the settings file: {r.get('message')}")
        write_settings(paid_image_limit=50, schedule=4)
        r = run_json(image, env=image_env)
        check(r.get("ok") is False and "cannot be used" in r.get("message", "") and '"schedule"' in r["message"]
              and not (root / "never.png").exists() and not (root / ".studio-paid-images.jsonl").exists(),
              "with a mistake anywhere in the settings file no paid image is made: a broken file never raises the limit")
        write_settings()
        page = run_json([PY, "-c", page_code, KIT / "inbox", root / "no-such-game"])
        check((page.get("runs") or {}).get("schedule") == "quiet",
              "the page names the schedule the team was made for, which is team.json's, until setup_team.py is run again")
        out = run_json(setup_args)
        script = (team_path.parent / ("timers.cmd" if sys.platform == "win32" else "timers.sh")).read_text(encoding="utf-8")
        check(out.get("ok") and out["timers"]["schedule"] == "active" and out["timers"]["timed_runs_a_day"] == 73
              and every_four not in script,
              "with the settings as they were, the team is back on the active schedule: an hourly net for three roles and a daily digest")

        print("== as the gate's wake command")
        woken = dict(os.environ, STUDIO_WAKE_ROLE="qa", STUDIO_WAKE_ROUTINE="review", STUDIO_WAKE_EVENT="wait_for_review",
                     STUDIO_WAKE_REASON="Task 120-x is waiting for review.", STUDIO_WAKE_AGENT="Dry Run QA",
                     STUDIO_GAME="Dry Run", STUDIO_REPO=str(repo))
        out = run_json([PY, RUNNER], cwd=Path.home(), env=woken)
        g = records("qa")[-1]
        check(out["_code"] == 0 and out.get("role") == "qa" and g["how"] == "stdin" and g["model"] == "stand-in-strong"
              and "Routine: dry-run: review" in g["prompt"]
              and "Why this run was started: Task 120-x is waiting for review." in g["prompt"],
              "with no arguments it takes the game, role, routine and reason from the gate's variables")
        check(g["wake_role"] is None, "the agent does not inherit the wake variables")
        out = run_json([PY, RUNNER], cwd=Path.home(), env=dict(woken, STUDIO_REPO=str(root / "Elsewhere")))
        check(out["_code"] == 1 and "REFUSED" in (shared / "runner.log").read_text(encoding="utf-8").splitlines()[-1],
              "a wake for a game with no team is refused, and the reason is in runner.log where it can be found")
        (root / "NO-GATE").unlink()

        print("== the whole chain: a queued brief wakes the Coder, its submit wakes QA, the merge wakes the Producer")
        forget_records()
        out = gate("queue", brief("100-first.md"))
        check(out.get("woke") == [{"role": "coder", "ok": True}], "queueing a brief wakes the Coder through the runner")
        gate("queue", brief("105-second.md"))

        def completed():
            return gate("status").get("completed")
        check(wait_for(lambda: completed() == 2, 180), "both tasks are built, reviewed and merged with nobody driving")
        check(wait_for(lambda: any(r["did"] == ["completed=2"] for r in records("producer")) and no_runs_going(), 60),
              "the Producer is woken after the last merge, and every run ends")
        rows = records()
        coder_runs = [r for r in rows if r["role"] == "coder" and r["did"] == ["start", "wait_for_review"]]
        qa_runs = [r for r in rows if r["role"] == "qa" and r["did"] == ["review", "done"]]
        every_run = len(coder_runs) == 2 and len(qa_runs) == 2
        check(every_run and len(records("producer")) >= 1,
              "the stand-in Coder built each task and the stand-in QA passed each one: "
              f"{[(r['role'], r['did']) for r in rows]}")
        if every_run:  # with a run missing, the check above has said so
            check("was queued and nothing is in progress" in coder_runs[0]["prompt"]
                  and all("is waiting for review" in r["prompt"] for r in qa_runs)
                  and any("was merged" in r["prompt"] for r in records("producer")),
                  "each was started with the gate's reason for waking it")
            check(coder_runs[0]["ended"] <= qa_runs[0]["ended"] <= coder_runs[1]["ended"] <= qa_runs[1]["ended"],
                  "in order: Coder, QA, then the next task")
        for role in ("coder", "qa", "producer"):
            mine = sorted(records(role), key=lambda r: r["started"])
            check(all(b["started"] >= a["ended"] for a, b in zip(mine, mine[1:])), f"no two {role} runs overlapped")
        check(all(r["studio_task"] is None for r in rows), "no agent in the chain had the gate's own permission")
        check((repo / "100-first.txt").exists() and (repo / "105-second.txt").exists()
              and run(["git", "status", "--porcelain"], repo).stdout.strip() == "",
              "both tasks are on main, and main is clean")

        if sys.platform == "win32":  # the template's check is run.cmd
            print("== a game from another engine template: plain Python")
            forget_records()
            made2 = run_json([PY, KIT / "new_game.py", "plain-game", "--name", "Plain Game", "--engine", "python",
                              "--dest", root, "--no-check"])
            repo2 = Path(made2.get("repo", root / "missing"))
            cfg2_path = repo2 / "tools" / "studio" / "studio.config.json"

            def set_config2(**changes):
                cfg2 = json.loads(cfg2_path.read_text(encoding="utf-8"))
                cfg2.update(changes)
                cfg2_path.write_text(json.dumps(cfg2, indent=2), encoding="utf-8")
                run(["git", "add", "-A"], repo2, gate_env)
                run(["git", "commit", "-m", "test: config"], repo2, gate_env)

            def gate2(*args):
                return run_json([PY, repo2 / "tools" / "studio" / "studio_task.py", *args], cwd=repo2)

            set_config2(push=False, lock_path=str(root / "plain.lock"))  # the check stays the template's own
            out = run_json([PY, SETUP, "--name", "Plain Game", "--slug", "plain-game", "--repo", repo2])
            team2 = shared / "plain-game" / "team" / "team.json"
            cfg2 = json.loads(cfg2_path.read_text(encoding="utf-8"))
            check(made2.get("ok") and made2.get("engine") == "python" and out.get("ok")
                  and json.loads(team2.read_text(encoding="utf-8")).get("engine") == "python"
                  and cfg2["engine"] == "python" and "--game plain-game" in cfg2["wake_command"]
                  and cfg2["verify_cmd"] == {"windows": ".\\run.cmd test", "posix": "./run.sh test"},
                  "setup_team.py sets up a game made with --engine python, and leaves its engine and its check alone")
            notes = (KIT / "scaffold" / "engines" / "python" / "roles" / "coder.md").read_text(encoding="utf-8")
            rules = (shared / "plain-game" / "workspaces" / "coder" / "AGENTS.md").read_text(encoding="utf-8")
            check(notes.strip().splitlines()[1] in rules, "the Coder's workspace has that engine's notes for the Coder")
            set_config2(wake_command=f'"{WAKE_PY}" "{RUNNER}" --game plain-game')
            out = gate2("queue", brief("100-plain.md"))
            check(out.get("woke") == [{"role": "coder", "ok": True}], "queueing a brief in it wakes the Coder")
            check(wait_for(lambda: gate2("status").get("completed") == 1, 180) and (repo2 / "100-plain.txt").exists(),
                  "the task is built, passes the template's own tests at the gate, is reviewed and merged")
            check(wait_for(lambda: bool(records("producer")) and no_runs_going(), 60)
                  and all(str(shared / "plain-game") in r["cwd"] for r in records()),
                  "every run was in that game's own workspaces, and every run ends")

        print("== no harness: timers only")
        write_settings(harness="none")
        out = run_json(setup_args)
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        check(out.get("ok") and cfg["harness"] == "none" and out["gate"]["changed"] == ["harness"]
              and "no role ever runs" in out["timers"]["note"], "setup_team.py sets a game to timers only, and says what that means")
        forget_records()
        out = gate("queue", brief("110-third.md"))
        time.sleep(2)
        check(out["_code"] == 0 and "woke" not in out and not records(), "then a queued brief wakes nobody")
        out = runner("--game", "dry-run", "--role", "coder", "--routine", "work the queue")
        out2 = runner("--game", "dry-run", "--role", "qa", "--routine", "review")
        check(out["_code"] == 0 and out2["_code"] == 0 and completed() == 3 and not records("producer"),
              "and each role's timed run finds the work: Coder, then QA, and the task merges")
        check(no_runs_going(), "nothing is left running")

        print("== the game's settings file: a commit that an earlier run could not make")

        def owed():
            return run(["git", "status", "--porcelain", "--", "tools/studio/studio.config.json"], repo).stdout.strip()

        def commits():
            return int(run(["git", "rev-list", "--count", "HEAD"], repo).stdout.strip() or 0)
        run(["git", "add", "-A"], repo, gate_env)
        run(["git", "commit", "-m", "test: tidy"], repo, gate_env)
        before, out = commits(), run_json(setup_args)
        check(out.get("ok") and out["gate"]["changed"] == [] and "commit" not in out["gate"] and owed() == "" and commits() == before,
              "a run that finds the file committed as it stands changes nothing and says nothing of a commit")
        run(["git", "checkout", "-q", "-b", "side"], repo, gate_env)
        write_settings()  # the command harness again
        out = run_json(setup_args)
        check(out.get("ok") and "harness" in out["gate"]["changed"] and owed() != "" and commits() == before
              and out["gate"].get("commit", "").startswith("not committed: the game's checkout is on side"),
              f"a run on another branch changes the file, cannot commit it, and says so: {out.get('gate')}")
        run(["git", "checkout", "-q", "main"], repo, gate_env)
        check(owed() != "", "(the uncommitted change comes along to main)")
        out = run_json(setup_args)
        check(out.get("ok") and out["gate"]["changed"] == [] and out["gate"].get("commit", "").startswith("committed ")
              and owed() == "" and commits() == before + 1,
              f"the next run on main has nothing to change, and makes the commit that was owed: {out.get('gate')}")
        out = run_json(setup_args)
        check("commit" not in out["gate"] and commits() == before + 1, "and the run after that has nothing to commit")
        # A person's own edit to the file is theirs to commit, alone or beside a change of this script's.
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg_path.write_text(json.dumps(dict(cfg, wake=False), indent=2), encoding="utf-8")
        out = run_json(setup_args)
        check(out["gate"]["changed"] == [] and out["gate"].get("commit", "").startswith("not committed:")
              and "a change to wake that this script did not make" in out["gate"]["commit"]
              and owed() != "" and commits() == before + 1,
              f"a person's own uncommitted setting is reported and left for them: {out['gate'].get('commit')}")
        write_settings(harness="none")
        out = run_json(setup_args)
        now = json.loads(cfg_path.read_text(encoding="utf-8"))
        check(out["gate"]["changed"] == ["harness"] and now["harness"] == "none" and now["wake"] is False
              and "a change to wake that" in out["gate"].get("commit", "") and commits() == before + 1,
              "a change of this script's beside a person's is made and not committed, and theirs is not swept into a commit")
        out = run_json(setup_args + ["--no-commit"])
        check(out["gate"].get("commit", "").startswith("left to you (--no-commit)") and commits() == before + 1,
              "--no-commit says the commit is left to you for as long as it is owed")
        run(["git", "commit", "-m", "test: by hand", "--", "tools/studio/studio.config.json"], repo, gate_env)
        cfg_path.write_text(json.dumps(now, indent=4), encoding="utf-8")
        out = run_json(setup_args)
        check(owed() != "" and "a change to its layout that this script did not make" in out["gate"].get("commit", ""),
              f"a file that differs only in its layout is reported too: {out['gate'].get('commit')}")
        run(["git", "checkout", "--", "tools/studio/studio.config.json"], repo, gate_env)
        out = run_json(setup_args)
        check("commit" not in out["gate"] and owed() == "", "once the file is committed as it stands, nothing is owed")
        # With no harness the script writes no wake command, so a person's change to it is theirs.
        settled = cfg_path.read_bytes()
        cfg_path.write_text(settled.decode("utf-8").replace(json.dumps(now["wake_command"]), '"my own command --x"'), encoding="utf-8")
        tally, out = commits(), run_json(setup_args)
        check(owed() != "" and out["gate"]["changed"] == [] and commits() == tally
              and "a change to wake_command that this script did not make" in out["gate"].get("commit", ""),
              f"with no harness, a person's own wake command is reported and not committed: {out['gate'].get('commit')}")
        # A change a person staged, with the file put back on disk: the index holds it, so it is still owed.
        run(["git", "add", "--", "tools/studio/studio.config.json"], repo, gate_env)
        cfg_path.write_bytes(settled)
        out = run_json(setup_args)
        check(commits() == tally and "a staged change" in out["gate"].get("commit", "")
              and "my own command" in run(["git", "show", ":tools/studio/studio.config.json"], repo).stdout,
              f"a change a person staged is reported, and stays staged: {out['gate'].get('commit')}")
        run(["git", "reset", "-q", "--", "tools/studio/studio.config.json"], repo, gate_env)
        check(owed() == "", "(the file is as committed again)")
        # git cannot be asked: the script must say so, not read silence as a committed file.
        out = run_json(setup_args, env=dict(os.environ, GIT_DIR=str(root / "no-such-git-folder")))
        check(out.get("ok") and out["gate"].get("commit", "").startswith("not committed: git could not say whether"),
              f"when git cannot be asked about the file, the script says so: {out.get('gate')}")
        out = run_json(setup_args + ["--no-commit"])
        check("commit" not in out["gate"] and commits() == tally, "and with nothing owed, --no-commit has nothing to leave to you")
    finally:
        wait_for(lambda: not list(shared.glob("*/workspaces/*/.runner/run.lock")), 30)
        if keep:
            print(f"Kept: {root}")
        else:
            for _ in range(5):
                try:
                    shutil.rmtree(root, onerror=_force)
                    break
                except Exception:
                    time.sleep(1)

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
