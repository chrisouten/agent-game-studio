#!/usr/bin/env python3
"""Run one role of one game's team once, on a command-line coding agent.

    py -3 tools/runner/run_role.py --game <slug> --role coder
    py -3 tools/runner/run_role.py --game <slug> --role producer --routine "daily digest"
    py -3 tools/runner/run_role.py --game <slug> --role producer --message "Write the first briefs from the pitch."
    py -3 tools/runner/run_role.py --game <slug> --role coder --dry-run
    py -3 tools/runner/run_role.py --game <slug> --setup-only
    py -3 tools/runner/run_role.py --game <slug> --role producer --last

This is the part of a harness the kit needs when there is no OpenBot: it gives
a role a workspace folder, puts its rules and skills there, and starts the
agent with the routine's instruction. Which agent, and its command line, is
this computer's own setting: "agents" in kit.local.json (see kit_config.py).

Which team: --game <slug> reads <shared_dir>/<slug>/team/team.json, the file
render_roles.py writes. --team <file> names it outright. With neither, the
team whose repo is in the STUDIO_REPO environment variable is used.

As the gate's wake command (harness "command"), it needs no arguments at all:

    "wake_command": "pyw -3 \\"<kit>\\\\tools\\\\runner\\\\run_role.py\\""

(`pyw`, so that no terminal window opens each time a role is woken.)

The gate puts the role, the routine and the reason in STUDIO_WAKE_ROLE,
STUDIO_WAKE_ROUTINE and STUDIO_WAKE_REASON, and the game in STUDIO_REPO.

On a timer (harness "none", or as a safety net), Task Scheduler calls it with
--game, --role and --routine. `pyw` in place of `py` runs it with no window.

What one run does:

  0. Counts the role's runs of the last 24 hours when kit.local.json has a
     "max_runs_per_day" for it. At the cap a timed or woken run exits with
     code 2 and starts no agent. A woken run leaves its note first, and the
     role's next run does it. A run with --message is never held back.
     (usage.py, beside this file, prints the counts.)
  1. Takes the role's lock, so two runs of one role for one game never
     overlap. If a run is going, a woken run leaves a note for it and exits
     with code 2; the run that is going does the noted run when it finishes.
     A timed run just exits with code 2.
  2. Brings the workspace up to date: <team folder>/../workspaces/<role>/
     gets the role's AGENTS.md, a CLAUDE.md that points to it, its skills
     under .agents/skills/ and .claude/skills/, and the game's own workspace
     files.
  3. Starts the agent's command in that folder, with the prompt as an
     argument, a file or standard input, and waits for it. The agent's output
     goes to .runner/logs/ in the workspace.

Prints one JSON object. Exit code 0 = ran, 1 = refused or failed, 2 = not now.
Every run, and every reason for not running, is also one line in
<shared_dir>/runner.log, because a woken run has nobody watching its output.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_config  # noqa: E402
import usage  # noqa: E402

DEFAULT_TIMEOUT_MINUTES = 180
MAX_FOLLOW_UPS = 5       # noted runs one process will do before it stops
KEEP_LOGS = 40
# What a role replies when a run had nothing to report. The role is told so by
# harnesses/plain/roles/_common.md, which render_roles.py puts in its AGENTS.md.
QUIET = "[[no-update]]"
SKILL_DIRS = (".agents/skills", ".claude/skills")
FILLS = ("prompt", "prompt_file", "model", "effort", "workspace", "repo", "worktrees", "shared",
         "kit", "role", "agent_name", "game", "slug")
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class Stop(Exception):
    """A reason not to run, in words for the person setting this up."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(obj):
    if sys.stdout:  # pyw has none
        print(json.dumps(obj, indent=2, ensure_ascii=False))


def note(cfg, text):
    """One line in <shared_dir>/runner.log. Never the reason a run fails."""
    try:
        cfg["shared_dir"].mkdir(parents=True, exist_ok=True)
        with open(cfg["shared_dir"] / "runner.log", "a", encoding="utf-8") as f:
            f.write(f"{now()} {text}\n")
    except Exception:
        pass


# ------------------------------------------------------------------ the team
def find_team(a, cfg):
    if a.team:
        path = Path(a.team).resolve()
    elif a.game:
        path = cfg["shared_dir"] / a.game / "team" / "team.json"
    elif os.environ.get("STUDIO_REPO"):
        want = os.path.normcase(str(Path(os.environ["STUDIO_REPO"]).resolve()))
        path = None
        for cand in sorted(cfg["shared_dir"].glob("*/team/team.json")):
            try:
                repo = json.loads(cand.read_text(encoding="utf-8")).get("repo") or ""
            except Exception:
                continue
            if repo and os.path.normcase(str(Path(repo).resolve())) == want:
                path = cand
                break
        if path is None:
            raise Stop(f"No team under {cfg['shared_dir']} is for the repo {os.environ['STUDIO_REPO']}. "
                       "Render it there with render_roles.py (or setup_team.py), or name the file with --team.")
    else:
        raise Stop("Say which team: --game <slug>, or --team <team.json>.")
    if not path.is_file():
        raise Stop(f"No team file at {path}. render_roles.py (or setup_team.py) writes it.")
    try:
        team = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Stop(f"{path} is not valid JSON: {e}")
    return path, team


def all_roles(team):
    return list(team.get("roles") or []) + list(team.get("studio_roles") or [])


def find_role(team, name):
    for r in all_roles(team):
        if r.get("role") == name:
            return r
    raise Stop(f'The team has no role "{name}". It has: ' + ", ".join(r["role"] for r in all_roles(team)) + ".")


def pick_routine(role, text):
    routines = role.get("routines") or []
    names = "; ".join(f'"{r["name"]}"' for r in routines)
    if text:
        for r in routines:
            if text.lower() in r["name"].lower():
                return r
        raise Stop(f'{role["role"]} has no routine whose name contains "{text}". '
                   + (f"It has: {names}." if routines else "It has none: give it a --message instead."))
    if not routines:
        raise Stop(f'{role["role"]} has no routines. Give it a --message instead.')
    if len(routines) > 1:
        raise Stop(f"{role['role']} has more than one routine. Name one with --routine: {names}.")
    return routines[0]


def workspace_root(team_path, a):
    return Path(a.workspaces).resolve() if a.workspaces else team_path.parent.parent / "workspaces"


# ------------------------------------------------------------- the workspace
def _digest(folder):
    h = hashlib.sha256()
    for f in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        h.update(f.relative_to(folder).as_posix().encode("utf-8"))
        h.update(f.read_bytes())
    return h.hexdigest()


def setup_workspace(team, role, ws):
    """Put the role's rules, skills and files in its workspace. Returns what changed."""
    changed = []
    (ws / ".runner" / "logs").mkdir(parents=True, exist_ok=True)
    src = Path(role.get("agents_md") or "")
    dest = ws / "AGENTS.md"
    if src.is_file():
        if not dest.exists() or dest.read_bytes() != src.read_bytes():
            shutil.copyfile(src, dest)
            changed.append("AGENTS.md")
    elif not dest.exists():
        raise Stop(f"{role['role']} has no rules file: {src} is missing. Run render_roles.py again.")
    pointer = ws / "CLAUDE.md"  # Claude Code reads this name first; AGENTS.md stays the one file of rules
    if not pointer.exists():
        pointer.write_text("@AGENTS.md\n", encoding="utf-8")
        changed.append("CLAUDE.md")

    manifest = ws / ".runner" / "skills.json"
    try:
        had = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception:
        had = []
    wanted = role.get("skill_paths") or {}
    for name, folder in wanted.items():
        folder = Path(folder or "")
        if not (folder / "SKILL.md").is_file():
            raise Stop(f"The skill {name} for {role['role']} has no SKILL.md at {folder}. Run render_roles.py again.")
        want = _digest(folder)
        for base in SKILL_DIRS:
            target = ws / base / name
            if target.is_dir() and _digest(target) == want:
                continue
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(folder, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            changed.append(f"{base}/{name}")
    for name in had:  # a skill this runner put here that the role no longer lists
        if name not in wanted:
            for base in SKILL_DIRS:
                if (ws / base / name).is_dir():
                    shutil.rmtree(ws / base / name)
                    changed.append(f"removed {base}/{name}")
    manifest.write_text(json.dumps(sorted(wanted)), encoding="utf-8")

    for f in role.get("workspace_files") or []:  # copied once: the agent may change its copy
        target = ws / f["to"]
        if not target.exists() and Path(f["from"]).is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f["from"], target)
            changed.append(f["to"])
    for key in ("worktrees", "shared"):  # so a command that names them finds them there
        if team.get(key):
            Path(team[key]).mkdir(parents=True, exist_ok=True)
    return changed


# ---------------------------------------------------------------- the command
def agent_for(cfg, role_name, override=""):
    name = override or cfg["role_agents"].get(role_name) or cfg["agent"]
    if not cfg["agents"]:
        raise Stop('No agent command is set up on this computer. Add "agents" to kit.local.json: '
                   "kit.local.example.json has worked examples.")
    if not name:
        raise Stop('kit.local.json has more than one entry under "agents". Say which one roles run on with '
                   '"agent", or pass --agent.')
    if name not in cfg["agents"]:
        raise Stop(f'No agent "{name}" under "agents" in kit.local.json. It has: '
                   + ", ".join(sorted(cfg["agents"])) + ".")
    return name, cfg["agents"][name]


def build_prompt(team, role, ws, job):
    """What one run of a role is told. evals/ starts a role with this text too,
    so a change here changes what an eval measures. tests/test_runner.py has
    the expected text written out: change both on purpose, never one by
    accident, and run the eval against the baseline you have before you
    replace it. That run is what shows what the change did."""
    lines = [
        f"You are {role.get('agent_name') or role['role']}. This is one unattended run: nobody is watching, "
        "and nobody can answer a question while it runs.",
        "",
        f"Your rules are in AGENTS.md in this folder ({ws}). Read that file now if it has not been loaded for you.",
        f"Your skills are folders under {SKILL_DIRS[0]} in this folder. When an instruction names a skill, "
        "read its SKILL.md there, unless your tool has already loaded it.",
        "",
    ]
    if job.get("message"):
        lines += ["A message from the designer:", job["message"]]
    else:
        lines += [f"Routine: {job['routine']['name']}", job["routine"]["instruction"]]
    if job.get("reason"):
        lines += ["", f"Why this run was started: {job['reason']}"]
    return "\n".join(lines) + "\n"


def command_values(team, role, ws, agent, prompt):
    """What each {name} in an agent's command stands for, for this role."""
    return {
        "prompt": prompt, "prompt_file": str(ws / ".runner" / "prompt.md"),
        "model": agent["models"].get(role.get("tier", "")) or role.get("model") or "",
        "effort": role.get("effort") or "", "workspace": str(ws), "repo": team.get("repo") or "",
        "worktrees": team.get("worktrees") or "", "shared": team.get("shared") or "",
        "kit": team.get("kit") or str(KIT), "role": role["role"],
        "agent_name": role.get("agent_name") or role["role"], "game": team.get("game") or "",
        "slug": team.get("slug") or "",
    }


def batch_refusal(argv):
    """Why a batch file must not be started with this command line, or "".

    Windows starts a batch file through cmd.exe, which reads & | < > ^ outside
    quotes as part of a command and fills in %NAME% inside quotes too. Python
    quotes an argument whole when it has a space. cmd.exe carries the quote
    state from one argument into the next, so an argument with an odd number
    of quotes of its own is refused: it would unquote the ones after it. Two
    % anywhere on the line are refused, because they can pair up.

    The batch file's own path is held to more: & ^ and % break npm's launcher
    also inside quotes, and with no space in the path cmd.exe cuts it at a
    bracket, comma, semicolon or equals sign.

    This assumes a batch file that hands its arguments on as %* and does not
    turn on delayed expansion, which is what npm writes. Other shapes can
    still change an argument. tests/test_runner.py has the cases."""
    def refusal(bad, what):
        shown = " ".join(c if c.isprintable() else "(a line break)" for c in sorted(bad))
        return (f"{argv[0]} is a batch file, and Windows can read {shown} in {what} as part of a command. "
                "Nothing was started. Take that out of the path or the command in kit.local.json, or name the "
                "agent's own program there in place of the batch file.")

    program = argv[0]
    spaced = " " in program or "\t" in program
    bad = {c for c in program if c in "&^%" or (not spaced and c in "(),;=")}
    if bad:
        return refusal(bad, "its own path")
    if sum(arg.count("%") for arg in argv[1:]) >= 2:
        return refusal({"%"}, "the argument `" + next(a for a in argv[1:] if "%" in a).strip() + "`")
    for arg in argv[1:]:
        bad, quoted = set(), False
        for c in subprocess.list2cmdline([arg]):
            if c == '"':
                quoted = not quoted
            elif c in "\r\n" or (not quoted and c in "&|<>^"):
                bad.add(c)
        if arg.count('"') % 2:
            bad.add('"')
        if bad:
            return refusal(bad, f"the argument `{arg.strip()}`")
    return ""


def fill_command(agent_name, agent, values):
    """(argv, how the prompt travels: "argument", "file" or "stdin"), from an
    agent's command and a value for every name in FILLS."""
    template = agent["command"]
    used = {m for arg in template for m in re.findall(r"\{(\w+)\}", arg) if m in FILLS}
    for key in sorted(used):
        if not values.get(key):
            raise Stop(f'The agent "{agent_name}" uses {{{key}}} in its command, and {values.get("role") or "this role"} has none. '
                       + ('Fill in the tier in models.json, or under "models" of the agent in kit.local.json.'
                          if key == "model" else "Take it out of the command in kit.local.json."))
    argv = [re.sub(r"\{(\w+)\}", lambda m: values[m.group(1)] if m.group(1) in FILLS else m.group(0), arg)
            for arg in template]
    program = shutil.which(argv[0])
    if not program:
        raise Stop(f'The agent "{agent_name}" starts with `{argv[0]}`, which is not a program on this computer\'s '
                   "PATH. Install it, or give its full path in kit.local.json.")
    argv[0] = program
    how = "argument" if "prompt" in used else "file" if "prompt_file" in used else "stdin"
    if sys.platform == "win32" and program.lower().endswith((".cmd", ".bat")):
        if how == "argument":
            raise Stop(f"{program} is a batch file, and Windows cannot pass a prompt to one safely as an argument. "
                       "Take {prompt} out of the command so the prompt goes to standard input, or use {prompt_file}.")
        why = batch_refusal(argv)
        if why:
            raise Stop(why)
    return argv, how


def build_command(cfg, team, role, ws, agent_name, agent, prompt):
    """(argv, how the prompt travels: "argument", "file" or "stdin")."""
    return fill_command(agent_name, agent, command_values(team, role, ws, agent, prompt))


# ------------------------------------------------------------------- the lock
def pid_alive(pid):
    try:
        pid = int(pid)
        if pid <= 0:
            return False
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            k32.CloseHandle(h)
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def read_lock(ws):
    try:
        return json.loads((ws / ".runner" / "run.lock").read_text(encoding="utf-8"))
    except Exception:
        return None


def acquire(ws, max_seconds):
    """Take the role's lock. False when a live run holds it. max_seconds is how
    long this holder may keep it: past that, the lock belongs to nothing alive."""
    lock = ws / ".runner" / "run.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(3):
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            info = read_lock(ws)
            if info is None:  # being written this instant, or unreadable
                time.sleep(0.3)
                info = read_lock(ws)
            alive = (info and pid_alive(info.get("pid"))
                     and time.time() - info.get("time", 0) < info.get("max_seconds", max_seconds))
            if alive:
                return False
            try:  # left behind by a run that died, or one far past its time limit
                if read_lock(ws) == info:  # and not replaced by a live run since it was read
                    lock.unlink()
            except OSError:
                time.sleep(0.2)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "time": time.time(), "started": now(), "max_seconds": max_seconds}, f)
        return True
    return False


def release(ws):
    info = read_lock(ws)
    if info and info.get("pid") == os.getpid():
        try:
            (ws / ".runner" / "run.lock").unlink()
        except OSError:
            pass


def _key(job):
    name = "message" if job.get("message") else job["routine"]["name"]
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "run"


def leave_pending(ws, job):
    folder = ws / ".runner" / "pending"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".{_key(job)}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps({"routine": job["routine"]["name"] if job.get("routine") else None,
                               "message": job.get("message"), "reason": job.get("reason"),
                               "event": job.get("event"), "at": now()}), encoding="utf-8")
    os.replace(tmp, folder / f"{_key(job)}.json")  # the latest reason for a routine replaces an older one


def absorb_pending(ws, job):
    """A run that starts on its own covers a note left for the same routine:
    take the note's reason and remove it, so the work is not done twice."""
    f = ws / ".runner" / "pending" / f"{_key(job)}.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        f.unlink()
    except Exception:
        return
    if not job.get("message") and not job.get("reason"):
        job["reason"] = data.get("reason")


def take_pending(ws, role):
    jobs = []
    for f in sorted((ws / ".runner" / "pending").glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            f.unlink()
        except Exception:
            continue
        try:
            jobs.append({"routine": pick_routine(role, data["routine"]) if data.get("routine") else None,
                         "message": data.get("message"), "reason": data.get("reason"),
                         "event": data.get("event"), "noted": True})
        except Stop:
            continue  # the routine was renamed or removed since the note was left
    return jobs


def has_pending(ws):
    return any((ws / ".runner" / "pending").glob("*.json"))


# -------------------------------------------------------------------- one run
def kill_tree(proc):
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=NO_WINDOW)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def tail(path, limit=4000):
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    return raw[-limit:].decode("utf-8", errors="replace").strip()


def run_job(cfg, team, role, ws, agent_name, agent, job, timeout_minutes):
    prompt = build_prompt(team, role, ws, job)
    argv, how = build_command(cfg, team, role, ws, agent_name, agent, prompt)
    (ws / ".runner" / "prompt.md").write_text(prompt, encoding="utf-8")
    label = "message" if job.get("message") else job["routine"]["name"]
    logs = ws / ".runner" / "logs"
    log = logs / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{_key(job)}.log"
    n = 1
    while log.exists():
        n += 1
        log = log.with_name(f"{log.stem.split('~')[0]}~{n}.log")
    env = {k: v for k, v in os.environ.items() if k != "STUDIO_TASK" and not k.startswith("STUDIO_WAKE_")}
    started = time.time()
    timed_out = False
    with open(log, "wb") as out:
        kwargs = dict(cwd=str(ws), env=env, stdout=out, stderr=subprocess.STDOUT,
                      stdin=subprocess.PIPE if how == "stdin" else subprocess.DEVNULL)
        if sys.platform == "win32":
            kwargs["creationflags"] = NO_WINDOW | 0x00000200  # CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        try:
            proc = subprocess.Popen(argv, **kwargs)
        except OSError as e:
            raise Stop(f"The agent's command did not start ({e}): {argv[0]}")
        try:
            proc.communicate(prompt.encode("utf-8") if how == "stdin" else None, timeout=timeout_minutes * 60)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(proc)
            try:
                proc.communicate(timeout=30)
            except Exception:
                pass
    seconds = round(time.time() - started)
    reply = tail(log)
    code = proc.returncode
    result = {"ok": code == 0 and not timed_out, "action": "timed_out" if timed_out else "ran",
              "role": role["role"], "agent": agent_name, "run": label, "exit_code": code, "seconds": seconds,
              "quiet": QUIET in reply[-300:], "log": str(log), "reply": reply}
    if job.get("reason"):
        result["reason"] = job["reason"]
    if timed_out:
        result["message"] = f"The agent was stopped after {timeout_minutes:g} minutes, the time limit for a run."
    with open(ws / ".runner" / "runs.log", "a", encoding="utf-8") as f:
        f.write(f"{now()} {label!r} exit={code} {seconds}s"
                + (" TIMED OUT" if timed_out else " quiet" if result["quiet"] else "")
                + (f" reason={job['reason']!r}" if job.get("reason") else "") + f" log={log.name}\n")
    for old in sorted(logs.glob("*.log"))[:-KEEP_LOGS]:
        try:
            old.unlink()
        except OSError:
            pass
    return result


def main():
    ap = argparse.ArgumentParser(description="Run one role of a game's team once, on a command-line coding agent.")
    ap.add_argument("--game", default="", help="the game's slug: reads <shared_dir>/<slug>/team/team.json")
    ap.add_argument("--team", default="", help="the team.json file itself")
    ap.add_argument("--role", default="", help="coder, qa, producer... (default: STUDIO_WAKE_ROLE)")
    ap.add_argument("--routine", default="", help="text the routine's name contains (default: STUDIO_WAKE_ROUTINE)")
    ap.add_argument("--message", default="", help="run the role with this message in place of a routine")
    ap.add_argument("--reason", default="", help="why the run was started (default: STUDIO_WAKE_REASON)")
    ap.add_argument("--agent", default="", help='an entry under "agents" in kit.local.json, for this run')
    ap.add_argument("--workspaces", default="", help="the folder that holds the roles' workspaces")
    ap.add_argument("--timeout-minutes", type=float, default=0)
    ap.add_argument("--dry-run", action="store_true", help="print the command and the prompt, and change nothing")
    ap.add_argument("--setup-only", action="store_true", help="bring workspaces up to date and start no agent")
    ap.add_argument("--last", action="store_true", help="print the role's latest run and start no agent")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    try:
        cfg = kit_config.load()
    except ValueError as e:
        say({"ok": False, "action": "refused", "message": str(e)})
        return 1
    role_name = a.role or os.environ.get("STUDIO_WAKE_ROLE", "")
    where = f"{a.game or a.team or os.environ.get('STUDIO_REPO', '?')} {role_name or '?'}"
    ws = None
    try:
        team_path, team = find_team(a, cfg)
        where = f"{team.get('slug') or team_path.parent.name} {role_name or '?'}"
        root = workspace_root(team_path, a)

        if a.setup_only:
            roles = [find_role(team, role_name)] if role_name else all_roles(team)
            done = {}
            for role in roles:
                w = root / role["role"]
                (w / ".runner").mkdir(parents=True, exist_ok=True)
                if not acquire(w, DEFAULT_TIMEOUT_MINUTES * 60):
                    done[role["role"]] = "a run is going: left as it is"
                    continue
                try:
                    done[role["role"]] = {"workspace": str(w), "changed": setup_workspace(team, role, w)}
                finally:
                    release(w)
            say({"ok": True, "action": "set_up", "team": str(team_path), "workspaces": done})
            return 0

        if not role_name:
            raise Stop("Say which role: --role coder, qa, producer...")
        role = find_role(team, role_name)
        ws = root / role_name

        if a.last:
            logs = sorted((ws / ".runner" / "logs").glob("*.log"))
            if not logs:
                raise Stop(f"{role_name} has no run on record in {ws}.")
            say({"ok": True, "action": "last", "role": role_name, "log": str(logs[-1]),
                 "reply": tail(logs[-1], 20000)})
            return 0

        woken = not a.role and bool(os.environ.get("STUDIO_WAKE_ROLE"))
        job = {"message": a.message or None,
               "routine": None if a.message else pick_routine(
                   role, a.routine or (os.environ.get("STUDIO_WAKE_ROUTINE", "") if woken else "")),
               "reason": a.reason or (os.environ.get("STUDIO_WAKE_REASON", "") if woken else "") or None,
               "event": os.environ.get("STUDIO_WAKE_EVENT") if woken else None}
        agent_name, agent = agent_for(cfg, role_name, a.agent)
        timeout_minutes = a.timeout_minutes or agent.get("timeout_minutes") or DEFAULT_TIMEOUT_MINUTES

        if a.dry_run:
            prompt = build_prompt(team, role, ws, job)
            argv, how = build_command(cfg, team, role, ws, agent_name, agent, prompt)
            say({"ok": True, "action": "dry_run", "role": role_name, "agent": agent_name, "workspace": str(ws),
                 "command": [x if x != prompt else "<the prompt>" for x in argv], "prompt_goes_by": how,
                 "timeout_minutes": timeout_minutes, "prompt": prompt})
            return 0

        cap = kit_config.run_cap(cfg, role_name)
        if cap and not job.get("message"):
            made = usage.recent(ws)
            if made >= cap:
                # A woken run carries a reason nobody else has: it is kept for the role's next run.
                kept = bool(job.get("reason"))
                if kept:
                    leave_pending(ws, job)
                out = {"ok": True, "action": "capped", "role": role_name, "runs_last_24h": made, "max_runs_per_day": cap,
                       "message": f"{role_name} has made {made} run{'' if made == 1 else 's'} for this game in the "
                                  f'last 24 hours, and "max_runs_per_day" in {kit_config.LOCAL.name} allows {cap}. '
                                  "Nothing was started. "
                                  + ("This run is kept: a run of the role that is going now does it when it ends, "
                                     "and if none is, the role's next run does. " if kept else "")
                                  + "A run by hand with --message still starts."}
                note(cfg, f"{where}: capped, {made} runs in 24 hours and the cap is {cap}"
                     + (" (kept for the next run)" if kept else ""))
                say(out)
                return 2

        # A lock older than the longest a run can take, with follow-ups, belongs to nothing alive.
        max_seconds = timeout_minutes * 60 * (MAX_FOLLOW_UPS + 1) + 600
        jobs = [job]
        if not acquire(ws, max_seconds):
            noted = bool(job.get("reason") or job.get("message"))
            if noted:
                leave_pending(ws, job)
            if not (noted and acquire(ws, max_seconds)):  # it may have finished while the note was written
                holder = read_lock(ws) or {}
                out = {"ok": True, "action": "noted" if noted else "busy", "role": role_name,
                       "message": f"{role_name} is already running for this game (since "
                                  f"{holder.get('started', 'a moment ago')}). "
                                  + ("That run will do this one when it finishes." if noted
                                     else "Nothing was started.")}
                note(cfg, f"{where}: {out['action']}, a run is going")
                say(out)
                return 2
            jobs = []
        results = []
        try:
            if jobs and not job.get("message"):
                absorb_pending(ws, job)
            changed = setup_workspace(team, role, ws)
            follow_ups = 0
            while True:
                for j in jobs:
                    r = run_job(cfg, team, role, ws, agent_name, agent, j, timeout_minutes)
                    note(cfg, f"{where}: {r['run']!r} on {agent_name} exit={r['exit_code']} {r['seconds']}s"
                         + (" TIMED OUT" if r["action"] == "timed_out" else " quiet" if r["quiet"] else "")
                         + (" (noted while busy)" if j.get("noted") else ""))
                    results.append(r)
                jobs = take_pending(ws, role) if follow_ups < MAX_FOLLOW_UPS else []
                if jobs:
                    follow_ups += 1
                    continue
                release(ws)
                # A note left between the last look and the release would wait for ever.
                if follow_ups < MAX_FOLLOW_UPS and has_pending(ws) and acquire(ws, max_seconds):
                    continue
                break
        finally:
            release(ws)
        if not results:
            say({"ok": True, "action": "nothing", "role": role_name, "message": "The run that was going took this one."})
            return 0
        out = dict(results[0], workspace=str(ws), workspace_changed=changed)
        if len(results) > 1:
            out["then"] = results[1:]
        say(out)
        return 0 if all(r["ok"] for r in results) else 1
    except Stop as e:
        note(cfg, f"{where}: REFUSED: {e}")
        say({"ok": False, "action": "refused", "message": str(e)})
        return e.code
    except Exception as e:  # a bug or a broken folder: say so, and never leave the lock behind
        if ws is not None:
            release(ws)
        note(cfg, f"{where}: ERROR: {e!r}")
        say({"ok": False, "action": "error", "message": f"run_role.py hit an unexpected error: {e!r}"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
