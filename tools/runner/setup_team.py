#!/usr/bin/env python3
"""Set up one game's team to run on command-line coding agents, with no OpenBot.

    py -3 tools/runner/setup_team.py --name "Game Name" --slug game-slug --repo <repo path>
                                     [--provider <name>] [--no-commit]

Run it after new_game.py, and again after any change to the kit's roles,
skills or routines. It is safe to run twice. It does what the Game Manager
does in OpenBot, as far as a script can:

  1. Renders the team's files into <shared_dir>/<slug>/team (render_roles.py).
  2. Checks that every role's agent command is set up in kit.local.json and
     that its program is installed.
  3. Gives each role a workspace under <shared_dir>/<slug>/workspaces, with
     its AGENTS.md, skills and workspace files (run_role.py does the same
     again at the start of every run).
  4. Points the game's gate at the runner: sets "harness" in the game's
     tools/studio/studio.config.json to this computer's harness ("command" or
     "none"), and for "command" sets "wake_command" to the runner. The change
     is committed on the game's main branch, the way a person commits there.
     The gate merges nothing while that file has an uncommitted change, so
     every run looks: a change that is only this script's, which an earlier
     run could not commit, is committed now. Any other change there is left
     to you and reported under "gate", "commit".
  5. Writes timers.cmd and remove-timers.cmd into the team folder: the
     Task Scheduler commands for each role's schedule from routines.json.
     On macOS and Linux it writes timers.sh and remove-timers.sh, which put
     the same schedules in your crontab and take them out again.
     It does not run them. Run the timers file yourself when you want the timers.

Prints one JSON object: what it made, what it changed, and what is left for
you. Exit code 1 on any refusal.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent.parent
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(HERE))
import kit_config  # noqa: E402
import run_role    # noqa: E402

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
WEEKDAYS = {"monday": "MON", "tuesday": "TUE", "wednesday": "WED", "thursday": "THU", "friday": "FRI",
            "saturday": "SAT", "sunday": "SUN"}
TASK_RUN_LIMIT = 261  # the longest command Task Scheduler's /TR takes


def stop(message, **extra):
    print(json.dumps(dict({"ok": False, "message": message}, **extra), indent=2, ensure_ascii=False))
    return 1


def runner_command(slug, windowless=False):
    """The command line that runs the runner for this game. `windowless` is for
    a run nobody starts by hand (the gate's wake, a timer): on Windows `pyw`
    has no console, so no terminal window opens on the designer's screen."""
    script = KIT / "tools" / "runner" / "run_role.py"
    if sys.platform == "win32":
        return f'{"pyw" if windowless else "py"} -3 "{script}" --game {slug}'
    return f"python3 {shlex.quote(str(script))} --game {slug}"  # off Windows there is no `py` launcher


def set_gate_config(repo, harness, wake_command):
    """Change "harness" and "wake_command" in the game's config, and nothing
    else in the file. Returns the keys that changed."""
    path = repo / "tools" / "studio" / "studio.config.json"
    text = path.read_text(encoding="utf-8")
    cfg = json.loads(text)
    want = {"harness": harness}
    if wake_command is not None:
        want["wake_command"] = wake_command
    changed = [k for k, v in want.items() if cfg.get(k) != v]
    if not changed:
        return []
    new = text
    for key in changed:
        pattern = r'("%s"\s*:\s*)"(?:[^"\\]|\\.)*"' % key
        new, n = re.subn(pattern, lambda m: m.group(1) + json.dumps(want[key]), new, count=1)
        if n != 1:
            new = None
            break
    if new is None or any(json.loads(new).get(k) != v for k, v in want.items()):
        cfg.update(want)  # the file is not laid out as the scaffold's is: rewrite it whole
        new = json.dumps(cfg, indent=2) + "\n"
    path.write_bytes(new.encode("utf-8"))  # bytes, so line endings stay as they were
    return changed


GATE_CONFIG = "tools/studio/studio.config.json"


def gate_config_owed(repo, want):
    """How the game's config stands against its last commit. None when it is
    committed as it stands. Else a pair: "ours" when the whole difference is
    the settings in `want` at the values this script writes (from this run
    or an earlier one that could not commit), "theirs" when a person changed
    something, "git" when git could not be asked. With it, what to say."""
    def git(*args):
        return subprocess.run(["git", "--no-optional-locks", *args], cwd=str(repo), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    # As the gate asks before a merge: a file git does not track holds nothing up.
    status = git("status", "--porcelain", "--untracked-files=no", "--", GATE_CONFIG)
    if status.returncode != 0:
        return "git", (status.stderr or status.stdout).strip()[:300]
    if not status.stdout.strip():
        return None
    staged = git("diff", "--cached", "--quiet", "--", GATE_CONFIG).returncode != 0
    if staged and git("diff", "--quiet", "--", GATE_CONFIG).returncode != 0:
        return "theirs", "a staged change, and another on top of it,"  # one copy in the index, another on disk
    try:
        old = json.loads(git("show", f"HEAD:{GATE_CONFIG}").stdout)
        new = json.loads((repo / GATE_CONFIG).read_text(encoding="utf-8"))
        differ = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    except (ValueError, OSError, AttributeError, TypeError):
        return "theirs", "a change"  # no committed copy to compare with, or one that is not JSON
    others = [k for k in differ if k not in want or new.get(k) != want[k]]
    if others:
        return "theirs", "a change to " + ", ".join(others)
    return ("ours", "") if differ else ("theirs", "a change to its layout")


def commit_gate_config(repo):
    rel = GATE_CONFIG
    env = dict(os.environ, STUDIO_TASK="1")  # a person's commit to main, as README "By hand" describes

    def git(*args):
        return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env, creationflags=NO_WINDOW)
    base = git("config", "studio.base").stdout.strip() or "main"
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch != base:
        return (f"not committed: the game's checkout is on {branch}, not {base}. Switch it to {base} and run this "
                f"again, or commit {rel} there yourself, with STUDIO_TASK=1 (README, \"By hand\").")
    r = git("commit", "-m", "Studio: wake roles through the kit's runner", "--", rel)
    if r.returncode != 0:
        return f"not committed: {(r.stderr or r.stdout).strip()[:300]}"
    return "committed " + git("rev-parse", "--short", "HEAD").stdout.strip()


def schedule_args(routine):
    """The schtasks schedule for a routine, or None when it has none of its own."""
    s = routine.get("schedule") or {}
    if s.get("kind") == "linked":  # "runs when that other routine ends": the gate's wake does that; this is the net
        s = routine.get("fallback_schedule") or {}
    kind = s.get("kind")
    if kind == "interval":
        minutes = int(s.get("amount", 60)) * {"minutes": 1, "hours": 60}.get(s.get("unit", "minutes"), 1)
        return f"/SC MINUTE /MO {max(1, min(minutes, 1439))}"
    if kind == "daily":
        return f"/SC DAILY /ST {s.get('time', '08:00')}"
    if kind == "weekly":
        return f"/SC WEEKLY /D {WEEKDAYS.get(str(s.get('weekday', '')).lower(), 'SAT')} /ST {s.get('time', '08:00')}"
    return None


def timed_runs_a_day(team, cron=False):
    """About how many timed runs the active roles' timers start in a day: the
    number to look at before the timers go in. Runs on a handoff are on top
    of it, and so is a weekly routine on its day. With cron it counts what
    cron will run, which is more often than asked for an interval cron
    cannot express."""
    runs = 0.0
    for role in team.get("roles") or []:
        for routine in (role.get("routines") or []) if role.get("active") else []:
            s = routine.get("schedule") or {}
            if s.get("kind") == "linked":
                s = routine.get("fallback_schedule") or {}
            if s.get("kind") == "interval":
                minutes = int(s.get("amount", 60)) * {"minutes": 1, "hours": 60}.get(s.get("unit", "minutes"), 1)
                runs += 1440 / (cron_interval(minutes)[1] if cron else max(1, min(minutes, 1439)))
            elif s.get("kind") == "daily":
                runs += 1
    return round(runs)


CRON_DAYS = {"sunday": 0, "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6}


def cron_interval(minutes):
    """(the five cron fields for "every `minutes` minutes", the minutes cron
    really leaves between runs). Cron has no "every N minutes" for an N that
    does not divide the hour or the day, so such an interval becomes the
    next shorter one that does."""
    minutes = max(1, minutes)
    if minutes < 60:
        step = max(d for d in (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30) if d <= minutes)
        return (f"*/{step} * * * *" if step > 1 else "* * * * *"), step
    step = max(d for d in (1, 2, 3, 4, 6, 8, 12, 24) if d * 60 <= minutes)
    return ("0 * * * *" if step == 1 else "0 0 * * *" if step == 24 else f"0 */{step} * * *"), step * 60


def cron_when(routine):
    """(the five cron fields for a routine's schedule, a warning or None), or
    None when it has no schedule of its own. Cron has no "every N minutes" for
    an N that does not divide the hour or the day, so such an interval becomes
    the next shorter one that does, and the warning says so."""
    s = routine.get("schedule") or {}
    if s.get("kind") == "linked":
        s = routine.get("fallback_schedule") or {}
    kind = s.get("kind")

    def clock():
        m = re.match(r"^(\d{1,2}):(\d{2})$", str(s.get("time", "08:00")))
        hour, minute = (int(m.group(1)), int(m.group(2))) if m else (8, 0)
        return min(hour, 23), min(minute, 59)
    if kind == "interval":
        minutes = max(1, int(s.get("amount", 60)) * {"minutes": 1, "hours": 60}.get(s.get("unit", "minutes"), 1))
        fields, real = cron_interval(minutes)
        return fields, (None if real == minutes else f"every {minutes} minutes becomes every {real}: cron cannot "
                                                     "divide the hour or the day that way")
    if kind == "daily":
        hour, minute = clock()
        return f"{minute} {hour} * * *", None
    if kind == "weekly":
        hour, minute = clock()
        return f"{minute} {hour} * * {CRON_DAYS.get(str(s.get('weekday', '')).lower(), 6)}", None
    return None


# What a timed run needs from the environment besides PATH: where Godot and
# Python are, and which settings file the kit reads. Keys are not on the list:
# this script never writes one to a file.
CRON_CARRIED = ("GODOT_DIR", "GODOT", "GODOT_CONSOLE", "STUDIO_PYTHON", "STUDIO_KIT_CONFIG")
CRON_COMMAND_LIMIT = 900  # cron refuses or cuts a command of about 1,000 characters


def cron_wrapper(name, slug, env=None):
    """timed-run.sh: what each crontab line starts. Cron starts a program with
    almost no environment, and reads no shell startup file, so this sets PATH
    and the kit's own settings as they are now, then starts the runner. It
    keeps the crontab lines short too: cron takes only so long a command."""
    env = os.environ if env is None else env
    title = re.sub(r"\s+", " ", name).strip()
    lines = ["#!/bin/sh",
             f"# Starts one timed run for {title}. Made by setup_team.py, which writes it again on every run.",
             "# cron starts a program with almost no environment and reads no shell startup",
             "# file. These are PATH and the kit's settings as they were when setup_team.py ran.",
             f"PATH={shlex.quote(env.get('PATH', ''))}", "export PATH"]
    for key in CRON_CARRIED:
        value = env.get(key, "")
        if not value:
            continue
        if key == "STUDIO_KIT_CONFIG":
            value = str(Path(value).resolve())  # a timed run starts in another folder
        lines += [f"{key}={shlex.quote(value)}", f"export {key}"]
    lines += ["# Anything else a run needs, such as a key your agent reads from the environment,",
              "# goes in timed-env.sh beside this file, one line each:  export NAME=value",
              "# setup_team.py never writes or changes that file. This script runs it, so a",
              "# mistake in it stops every timed run. Try one with:  sh timed-run.sh --role coder --dry-run",
              'here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1',
              'if [ -f "$here/timed-env.sh" ]; then . "$here/timed-env.sh"; fi',
              f'exec {runner_command(slug)} "$@"']
    return "\n".join(lines) + "\n"


def cron_timers(team, slug, wrapper):
    """(crontab lines, warnings) for the active roles' schedules. Each line
    starts `wrapper`, the team's timed-run.sh."""
    lines, warnings = [], []
    for role in team.get("roles") or []:
        if not role.get("active"):
            continue
        for routine in role.get("routines") or []:
            when = cron_when(routine)
            if not when:
                continue
            short = routine["name"].split(":", 1)[-1].strip()
            if when[1]:
                warnings.append(f"{role['role']}, {short}: {when[1]}.")
            run = (f"/bin/sh {shlex.quote(str(wrapper))} --role {role['role']} --routine {shlex.quote(short)} "
                   ">/dev/null 2>&1")
            if len(run) > CRON_COMMAND_LIMIT:
                warnings.append(f"{role['role']}, {short}: the command is {len(run)} characters, and cron takes "
                                "about 1,000. Move the team's folder to a shorter path.")
            if "%" in run:
                # In a crontab a bare % ends the command. Not every cron takes the backslash out again.
                warnings.append(f"{role['role']}, {short}: the command has a % in it, written \\% for cron. Some "
                                "crons pass the backslash on. Try that timer once by hand.")
            lines.append(f"{when[0]} {run}".replace("%", "\\%"))
    return lines, warnings


def cron_scripts(name, slug, lines):
    """(timers.sh, remove-timers.sh). The timers sit in the user's crontab
    between two marker lines, so a second run replaces them and every other
    line stays as it is. A crontab with one of the two markers and not the
    other is left alone: there is no telling which lines between were the
    game's and which the user's own."""
    begin = f"# >>> {TASK_FOLDER}: {slug} (made by setup_team.py, changed by timers.sh)"
    end = f"# <<< {TASK_FOLDER}: {slug}"
    title = re.sub(r"\s+", " ", name).strip()
    # Prints the crontab without this game's block. A line may end with a
    # carriage return, if the crontab was saved by a Windows editor.
    without = ("awk -v b=\"$BEGIN\" -v e=\"$END\" '{ l = $0; sub(/\\r$/, \"\", l) } "
               "l == b { if (skip) stray = 1; skip = 1; next } "
               "l == e { if (skip) skip = 0; else stray = 1; next } !skip { print } "
               "END { if (skip || stray) exit 3 }'")
    half = ['if [ $? -eq 3 ]; then',
            f'  echo "Your crontab has one of the two marker lines for {slug} and not the other. Nothing was changed."',
            f'  echo "Take the lines for {slug} out by hand with crontab -e, then run this again."',
            "  exit 1", "fi"]
    head = ["#!/bin/sh", f"BEGIN={shlex.quote(begin)}", f"END={shlex.quote(end)}",
            "if ! command -v crontab >/dev/null 2>&1; then",
            '  echo "crontab was not found. cron has to be installed and running for timed runs."',
            "  exit 1", "fi"]
    make = ([head[0], f"# cron timers for {title}. Made by setup_team.py. Run remove-timers.sh to take them away."]
            + head[1:]
            + [f"others=$(crontab -l 2>/dev/null | {without})"] + half
            + ["{", '  if [ -n "$others" ]; then printf \'%s\\n\' "$others"; fi', "  cat <<'STUDIO_CRON'", begin]
            + lines + [end, "STUDIO_CRON", "} | crontab - || exit 1",
                       f'echo "{len(lines)} timers for {slug} are in your crontab. crontab -l shows them."'])
    remove = ([head[0], f"# Takes the cron timers for {title} out of your crontab. Made by setup_team.py."]
              + head[1:]
              + ["if ! current=$(crontab -l 2>/dev/null); then",
                 f'  echo "You have no crontab, so there are no timers for {slug} to take out."', "  exit 0", "fi",
                 f"others=$(printf '%s\\n' \"$current\" | {without})"] + half
              + ['if [ "$others" = "$current" ]; then',
                 f'  echo "No timers for {slug} were in your crontab."', "  exit 0", "fi",
                 'if [ -n "$others" ]; then', '  printf \'%s\\n\' "$others" | crontab - || exit 1', "else",
                 "  crontab -r || exit 1", "fi", f'echo "The timers for {slug} are out of your crontab."'])
    return "\n".join(make) + "\n", "\n".join(remove) + "\n"


# The Task Scheduler folder the timers go in, and the one they went in before
# the kit was renamed. Timers left in an old folder would run each role twice.
TASK_FOLDER = "Agent Game Studio"
OLD_TASK_FOLDERS = ("StudioKit",)


def timers(team, slug):
    """(lines for timers.cmd, lines for remove-timers.cmd, lines that take away
    timers made under an older name, warnings)."""
    make, remove, old, warnings = [], [], [], []
    for role in team.get("roles") or []:
        if not role.get("active"):
            continue
        for routine in role.get("routines") or []:
            when = schedule_args(routine)
            if not when:
                continue
            short = routine["name"].split(":", 1)[-1].strip()
            task = f"{slug} {role['role']} {short}"
            name = f"{TASK_FOLDER}\\{task}"
            run = f'{runner_command(slug, windowless=True)} --role {role["role"]} --routine "{short}"'
            if len(run) > TASK_RUN_LIMIT:
                warnings.append(f"The command for '{name}' is {len(run)} characters, and Task Scheduler takes "
                                f"{TASK_RUN_LIMIT}. Move the kit to a shorter path, or make this timer by hand.")
            quoted = run.replace('"', '\\"')
            make.append(f'schtasks /Create /F /TN "{name}" {when} /TR "{quoted}"')
            remove.append(f'schtasks /Delete /F /TN "{name}"')
            # Asked for first, so the usual case of no such timer says nothing, and a
            # timer that is there is deleted out loud like any other.
            old += [f'schtasks /Query /TN "{folder}\\{task}" >nul 2>&1 && schtasks /Delete /F /TN "{folder}\\{task}"'
                    for folder in OLD_TASK_FOLDERS]
    return make, remove, old, warnings


def main():
    ap = argparse.ArgumentParser(description="Set up a game's team to run on command-line coding agents.")
    ap.add_argument("--name", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--provider", default="")
    ap.add_argument("--no-commit", action="store_true",
                    help="change the game's studio.config.json and leave the commit to you")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    try:
        cfg = kit_config.load()
    except ValueError as e:
        return stop(str(e))
    if cfg["harness"] == "openbot":
        return stop('This computer\'s harness is "openbot" (kit.local.json), and OpenBot builds its own teams: '
                    'hand the pitch to the Game Manager. To run the team on command-line agents instead, set '
                    '"harness" to "command" (the gate wakes each role) or "none" (timers only), then run this again.')
    if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", a.slug):  # new_game.py's rule: the slug goes into commands
        return stop("The slug is lowercase words joined by hyphens, e.g. lantern-shift.")
    repo = Path(a.repo).resolve()
    if not (repo / "tools" / "studio" / "studio.config.json").is_file():
        return stop(f"{repo} is not a game made by new_game.py: it has no tools/studio/studio.config.json.")

    out = cfg["shared_dir"] / a.slug / "team"
    cmd = [sys.executable, str(KIT / "render_roles.py"), "--name", a.name, "--slug", a.slug,
           "--repo", str(repo), "--out", str(out)] + (["--provider", a.provider] if a.provider else [])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    try:
        rendered = json.loads(r.stdout)
    except Exception:
        rendered = {"ok": False, "message": (r.stdout + r.stderr).strip()[:600]}
    if not rendered.get("ok"):
        return stop("render_roles.py stopped: " + str(rendered.get("message", "")))
    team_path = out / "team.json"
    team = json.loads(team_path.read_text(encoding="utf-8"))

    # Every role that runs unattended must have a command that can start.
    agents, problems = {}, []
    for role in team["roles"]:
        try:
            name, agent = run_role.agent_for(cfg, role["role"])
            ws = out.parent / "workspaces" / role["role"]
            run_role.build_command(cfg, team, role, ws, name, agent, "check")
            agents[role["role"]] = {"agent": name, "model": agent["models"].get(role.get("tier", "")) or role["model"]}
        except run_role.Stop as e:
            if role.get("active") and role.get("routines"):
                problems.append(f"{role['role']}: {e}")
            else:
                agents[role["role"]] = {"agent": None, "note": str(e)}
    if problems:
        return stop("The team was rendered, but it cannot run yet. Nothing in the game's repo was changed.",
                    team=str(team_path), problems=problems)

    workspaces = {}
    for role in team["roles"]:
        ws = out.parent / "workspaces" / role["role"]
        if not run_role.acquire(ws, run_role.DEFAULT_TIMEOUT_MINUTES * 60):
            workspaces[role["role"]] = "a run is going: its workspace is brought up to date at its next run"
            continue
        try:
            run_role.setup_workspace(team, role, ws)
            workspaces[role["role"]] = str(ws)
        except run_role.Stop as e:
            return stop(str(e))
        finally:
            run_role.release(ws)

    wake_command = runner_command(a.slug, windowless=True) if cfg["harness"] == "command" else None
    changed = set_gate_config(repo, cfg["harness"], wake_command)
    gate = {"harness": cfg["harness"], "wake_command": wake_command, "changed": changed}
    want = {"harness": cfg["harness"], **({} if wake_command is None else {"wake_command": wake_command})}
    owed = gate_config_owed(repo, want)
    if owed is not None:
        whose, what = owed
        if whose == "git":
            gate["commit"] = (f"not committed: git could not say whether {GATE_CONFIG} is committed ({what}). Look "
                              "at the game's main checkout yourself. The gate merges nothing while that file has "
                              "an uncommitted change.")
        elif a.no_commit:
            gate["commit"] = ("left to you (--no-commit): commit tools/studio/studio.config.json on main with "
                              "STUDIO_TASK=1 (README, \"By hand\")")
        elif whose == "theirs":
            gate["commit"] = (f"not committed: {GATE_CONFIG} has {what} that this script did not make. Commit the "
                              "file on the game's main branch yourself, with STUDIO_TASK=1 (README, \"By hand\"). "
                              "The gate merges nothing until it is committed.")
        else:
            gate["commit"] = commit_gate_config(repo)

    if os.name != "nt":
        wrapper = out / "timed-run.sh"
        make, warnings = cron_timers(team, a.slug, wrapper)
        timers_file, how = out / "timers.sh", ("Run timers.sh yourself to put them in your crontab. A timed run "
                                               "gets its PATH and the kit's settings from timed-run.sh, written "
                                               "now. Run this script again after you change one of them.")
        if make:
            texts = (cron_wrapper(a.name, a.slug),) + cron_scripts(a.name, a.slug, make)
            for path, text in zip((wrapper, timers_file, out / "remove-timers.sh"), texts):
                path.write_text(text, encoding="utf-8", newline="\n")
                os.chmod(path, 0o755)
    else:
        make, remove, old, warnings = timers(team, a.slug)
        timers_file, how = out / "timers.cmd", "Run timers.cmd yourself to create them."
    if make and os.name == "nt":
        (out / "timers.cmd").write_text("@echo off\r\nrem Task Scheduler timers for " + a.name
                                        + ". Made by setup_team.py. Run remove-timers.cmd to take them away.\r\n"
                                        + "\r\n".join(old + make) + "\r\n", encoding="utf-8", newline="")
        (out / "remove-timers.cmd").write_text("@echo off\r\n" + "\r\n".join(old + remove) + "\r\n",
                                               encoding="utf-8", newline="")
    net = ("The gate wakes each role at every handoff. The timers are the safety net: without them, a run that "
           "dies leaves its task waiting until you start the role yourself."
           if cfg["harness"] == "command" else
           "Nothing wakes a role but its timer: without the timers, no role ever runs.")
    print(json.dumps({
        "ok": True, "game": a.name, "slug": a.slug, "repo": str(repo), "team": str(team_path),
        "roles": agents, "workspaces": workspaces, "gate": gate,
        "timers": {"file": str(timers_file) if make else None, "count": len(make),
                   "schedule": team.get("schedule"), "timed_runs_a_day": timed_runs_a_day(team, cron=os.name != "nt") if make else 0,
                   "warnings": warnings, "note": net + " " + how},
        "next": [
            f'Try one role without starting an agent: {runner_command(a.slug)} --role coder --dry-run',
            f'Ask the Producer for the first briefs: {runner_command(a.slug)} --role producer --message '
            '"Write the first briefs from design/pitch.md and queue them."',
            f'Read a role\'s latest run: {runner_command(a.slug)} --role producer --last',
        ],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
