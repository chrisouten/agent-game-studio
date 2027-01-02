#!/usr/bin/env python3
"""The task gate for a studio game repo.

The coding session is an agent in whatever harness runs the team (OpenBot by
default; see "harness" in studio.config.json), not this script. This script
holds the rules that must never be skipped, so they are code and not
instructions:

  - one coding task at a time per game (a lock file; games that name the same
    file take turns)
  - every task works in its own git worktree, never the main checkout
  - tests must pass, and QA must approve, before anything is merged
  - the merge is a squash-merge made here; a commit hook rejects any other
    change to the base branch
  - reports, questions and verdicts are archived under tasks/completed/<slug>/

It grew out of a scheduled task runner (queue order, depends_on, not_before,
tasks/STOP, lock, worktree, verification, report and questions archive,
squash-merge). The part that launched the coding session is gone: the agent
comes to the gate, so the gate works with any model and any harness.

Every command prints one JSON object. Exit code 0 = done, 1 = refused or
failed (read "message"), 2 = not now (busy or nothing to do).

  Coder:     next | start [slug] | submit | wait [--minutes N] | fail --reason "..."
  QA:        next --role qa | verdict pass|changes --notes-file <file>
  Producer:  queue <brief.md> [--backlog] | ask <slug> <questions.json>
             | answers [--open | --show <slug> | <slug> --file <answers.json>]
             | commit -m "<msg>" <path>... | retry <slug> | processed <slug>...
  Anyone:    status | lock-run -- <command ...>
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO = SCRIPT_DIR.parent.parent
TASKS = REPO / "tasks"
NEW, INPROGRESS = TASKS / "new", TASKS / "inprogress"
COMPLETED, FAILED, BACKLOG = TASKS / "completed", TASKS / "failed", TASKS / "backlog"
STATE = TASKS / ".studio_state.json"
STOP = TASKS / "STOP"
# Where the designer's inbox page leaves answers for `answers` to record.
# Gitignored: the page never touches git.
INBOX = TASKS / ".inbox"
MEDIA_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ogg", ".wav", ".mp3", ".mp4", ".webm")
MEDIA_MAX_BYTES = 15_000_000
LOG = SCRIPT_DIR / "studio.log"
LOG_MAX_BYTES = 2_000_000
CONFIG_PATH = SCRIPT_DIR / "studio.config.json"

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

REPORT_NAME = "TASK_REPORT.md"
QUESTIONS_NAME = "TASK_QUESTIONS.json"
VERDICT_NAME = "QA_VERDICT.json"
NOTES_NAME = "QA_NOTES.md"
# Scratch files a task leaves at the worktree root. Never committed; the
# scaffold's .gitignore lists them and `finish` archives them.
SCRATCH = (REPORT_NAME, QUESTIONS_NAME, VERDICT_NAME, NOTES_NAME)

# The hooks in tools/studio/hooks let a change to the base branch through only
# when this is set. It is set here and nowhere else.
GATE_ENV = "STUDIO_TASK"

BRIEF_NAME_RE = re.compile(r"^\d{3,4}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class Refused(Exception):
    """A rule said no. The message goes to the agent as-is."""

    def __init__(self, message, code=1, **extra):
        super().__init__(message)
        self.code = code
        self.extra = extra


# ------------------------------------------------------------------------ basics
def log(msg):
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX_BYTES:
            LOG.replace(LOG.with_suffix(".log.1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {msg}\n")
    except Exception:
        pass


def load_config():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def now_utc():
    return datetime.now(timezone.utc)


def fmt_duration(secs):
    m = int(secs // 60)
    return f"{m // 60}h {m % 60}m" if m >= 60 else f"{m}m"


def gate_env():
    env = dict(os.environ)
    env[GATE_ENV] = "1"
    return env


def git(args, cwd=None, check=True):
    r = subprocess.run(["git"] + args, cwd=str(cwd or REPO), capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW, env=gate_env())
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def base_branch(cfg):
    return cfg.get("base_branch") or "main"


# ------------------------------------------------------------------------- state
# Seconds to keep trying a file that another program has open.
FILE_WAIT = 5


def _when_free(action):
    """Windows will not replace or delete a file while another program has it
    open, and will not open one at the moment another program replaces it.
    Another role's `status` or `next` opens these files for a moment. So try
    again for a few seconds before giving up."""
    deadline = time.monotonic() + FILE_WAIT
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def read_state():
    """The task in progress, or None. A file that stays in use is an error, and
    is not read as "no task": `submit` and `verdict` used to answer "No task is
    in progress" when they asked at the wrong moment."""
    try:
        text = _when_free(lambda: STATE.read_text(encoding="utf-8"))
    except PermissionError:
        raise
    except Exception:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def write_state(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    _when_free(lambda: tmp.replace(STATE))


def clear_state():
    _when_free(lambda: STATE.unlink(missing_ok=True))


# -------------------------------------------------------------------------- lock
# A game has its own lock file and runs alongside other games, or names the
# same "lock_path" as another game (or another runner that uses this format)
# and takes turns with it. The format: {"pid", "repo", "started", "task"}. A
# lock whose pid is dead is stale and is deleted. This script exits between
# commands, so a small detached "holder" process owns the lock for as long as
# a task is in progress: its pid is the one in the file.
def lock_path(cfg):
    p = cfg.get("lock_path", "")
    return Path(os.path.expandvars(os.path.expanduser(p))) if p else TASKS / ".lock"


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


def read_lock(cfg):
    try:
        return json.loads(lock_path(cfg).read_text(encoding="utf-8"))
    except Exception:
        return None


def lock_owner(cfg):
    """None when the lock is free (or stale), else its info dict."""
    lock = lock_path(cfg)
    if not lock.exists():
        return None
    info = read_lock(cfg) or {}
    return info if pid_alive(info.get("pid", -1)) else None


def is_ours(info):
    try:
        return info is not None and Path(info.get("repo", "")).resolve() == REPO
    except Exception:
        return False


def _write_lock_exclusive(cfg, info):
    lock = lock_path(cfg)
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(info))
    return True


def spawn_holder(cfg):
    """Start the detached process whose pid keeps the lock alive."""
    hours = float(cfg.get("lock_max_hours", 12))
    cmd = [sys.executable, str(Path(__file__).resolve()), "_hold",
           str(lock_path(cfg)), str(int(time.time() + hours * 3600))]
    return spawn_detached(cmd, cwd=str(SCRIPT_DIR))


def spawn_detached(cmd, cwd, **extra):
    """Start a process that outlives this command and the agent turn that ran it."""
    kwargs = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, close_fds=True, cwd=cwd, **extra)
    if sys.platform == "win32":
        # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP. Not DETACHED_PROCESS: that leaves the process with no
        # console at all, so the first program it starts (git, a wake command) gets a new one, and Windows
        # opens a terminal window for it on top of whatever the designer is doing.
        detached = NO_WINDOW | 0x00000200
        try:  # leave the caller's job object, so a finished agent turn can't take it down
            return subprocess.Popen(cmd, creationflags=detached | 0x01000000, **kwargs).pid
        except OSError:
            return subprocess.Popen(cmd, creationflags=detached, **kwargs).pid
    return subprocess.Popen(cmd, start_new_session=True, **kwargs).pid


def acquire_lock(cfg, task, pid=None, **fields):
    """Take the shared lock. pid=None starts a holder process (for a task that
    outlives this command). Raises Refused(code 2) when someone else has it."""
    for _ in range(2):
        owner = lock_owner(cfg)
        if owner is not None:
            raise Refused(f"The coding lock is held by {owner.get('repo')} "
                          f"(task {owner.get('task')}). Try again later.", code=2, busy=True)
        lock_path(cfg).unlink(missing_ok=True)  # stale
        holder = pid if pid is not None else spawn_holder(cfg)
        info = {"pid": holder, "repo": str(REPO), "started": now_utc().isoformat(),
                "task": task, "kind": "studio"}
        info.update({k: (str(v) if isinstance(v, Path) else v) for k, v in fields.items()})
        if _write_lock_exclusive(cfg, info):
            return holder
    raise Refused("Could not take the coding lock (someone else took it first).", code=2, busy=True)


def release_lock(cfg):
    info = read_lock(cfg)
    if info is not None and is_ours(info):
        # `status`, `next` and the lock's holder all read this file. A delete that
        # failed left the lock held, with the task already merged.
        _when_free(lambda: lock_path(cfg).unlink(missing_ok=True))


def ensure_task_lock(cfg, state):
    """A task in progress should hold the lock. If the holder died (a reboot,
    the 12-hour cap) take it again; if another repo took it meanwhile, say so."""
    owner = lock_owner(cfg)
    if owner is not None:
        if is_ours(owner):
            return
        raise Refused(f"Task {state['slug']} is in progress here, but the coding lock is now held by "
                      f"{owner.get('repo')} (task {owner.get('task')}). Wait for it to finish.",
                      code=2, busy=True)
    acquire_lock(cfg, state["slug"], worktree=state.get("worktree"), branch=state.get("branch"))
    log(f"Re-took the lock for {state['slug']} (the holder had gone).")


def hold(lock, deadline):
    """The holder process. Lives while the lock file names it, up to the cap."""
    me = os.getpid()
    time.sleep(10)  # the caller writes the lock file just after starting us
    while time.time() < deadline:
        try:
            if json.loads(Path(lock).read_text(encoding="utf-8")).get("pid") != me:
                return
        except Exception:
            return
        time.sleep(3)


# --------------------------------------------------------------------- task files
def parse_frontmatter(text):
    """Returns (meta_dict, body). Tolerates missing frontmatter."""
    m = re.match(r"\s*---\s*\n(.*?)\n---\s*\n(.*)", text, re.DOTALL)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    return meta, m.group(2)


def dep_tokens(meta):
    return [t for t in re.split(r"[,\s]+", meta.get("depends_on", "")) if t]


def dep_done(token):
    return COMPLETED.exists() and any(
        d.is_dir() and (d.name == token or d.name.startswith(token + "-"))
        for d in COMPLETED.iterdir())


def not_before(meta):
    """The task's `not_before:` time (ISO 8601; a bare date or a time without a
    zone is UTC), or None. An unparseable value is None, so a typo never hides
    a task forever."""
    v = meta.get("not_before")
    if not v:
        return None
    try:
        t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def queue():
    """[(priority, name, path, missing)] for every task in tasks/new. `missing`
    lists unfinished dependencies and a `not_before:` time that hasn't passed."""
    now = now_utc()
    items = []
    for f in sorted(NEW.glob("*.md")):
        if f.name.upper() == "TEMPLATE.MD":
            continue
        meta, _ = parse_frontmatter(f.read_text(encoding="utf-8"))
        try:
            prio = int(meta.get("priority", 100))
        except ValueError:
            prio = 100
        missing = [t for t in dep_tokens(meta) if not dep_done(t)]
        nb = not_before(meta)
        if nb and nb > now:
            missing.append(f"not before {nb.astimezone(timezone.utc):%Y-%m-%d %H:%M}Z")
        items.append((prio, f.name, f, missing))
    items.sort(key=lambda x: (x[0], x[1]))
    return items


def next_task():
    for _prio, _name, f, missing in queue():
        if not missing:
            return f
    return None


def task_timeout_minutes(cfg, meta):
    try:
        return float(meta.get("timeout_minutes") or cfg.get("timeout_minutes", 120))
    except ValueError:
        return float(cfg.get("timeout_minutes", 120))


# ----------------------------------------------------------------------- worktree
def worktree_root(cfg):
    return (REPO / cfg.get("worktree_root", "../worktrees")).resolve()


def make_worktree(cfg, slug):
    root = worktree_root(cfg)
    root.mkdir(parents=True, exist_ok=True)
    branch = f"task/{slug}"
    # Another name when the branch is taken, and when the folder is: one with
    # files in it is what an earlier removal left behind (see remove_worktree),
    # and git will not make a worktree there.
    if subprocess.run(["git", "rev-parse", "--verify", branch], cwd=str(REPO),
                      capture_output=True, creationflags=NO_WINDOW).returncode == 0 or _has_files(root / slug):
        branch = f"task/{slug}-{int(time.time())}"
    wt = root / branch.split("/", 1)[1]
    git(["worktree", "add", str(wt), "-b", branch, base_branch(cfg)])
    return wt, branch


def platform_cmd(cfg, key):
    """One of the game's own commands, as this computer runs it. The setting
    is one command for every computer, or two: {"windows": ..., "posix": ...},
    where posix is macOS and Linux. A game has two because its launcher is
    run.cmd on Windows and run.sh elsewhere. Where the form for this computer
    is empty or left out, the other one is used, so a command is never skipped
    for having only one form. "" means there is no command. None means the
    setting is neither shape, such as a misspelt key: the caller must not read
    that as "no command", or a typing mistake would turn the tests off."""
    value = cfg.get(key, "")
    if isinstance(value, dict):
        if not value or set(value) - {"windows", "posix"}:
            return None
        mine, other = ("windows", "posix") if os.name == "nt" else ("posix", "windows")
        value = value.get(mine) or value.get(other)
    if value is None:
        return ""
    return value if isinstance(value, str) else None


BAD_CMD = 'in tools/studio/studio.config.json must be one command, or {"windows": "...", "posix": "..."}'


def run_worktree_init(cfg, wt):
    cmd = platform_cmd(cfg, "worktree_init_cmd")
    if cmd is None:
        log(f'WARN: worktree init not run: "worktree_init_cmd" {BAD_CMD}')
        return f'worktree init not run: "worktree_init_cmd" {BAD_CMD}'
    if not cmd:
        return ""
    try:
        r = subprocess.run(cmd, shell=True, cwd=str(wt), capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           timeout=int(cfg.get("worktree_init_timeout_minutes", 10)) * 60,
                           creationflags=NO_WINDOW)
        if r.returncode != 0:
            log(f"WARN: worktree init exited {r.returncode}: {(r.stderr or '')[-500:]}")
            return f"worktree init exited {r.returncode}"
    except Exception as e:
        log(f"WARN: worktree init failed: {e}")
        return f"worktree init failed: {e}"
    return ""


def _has_files(folder):
    try:
        return any(folder.iterdir())
    except OSError:
        return False


def _inside(path, folder):
    return path == folder or folder in path.parents


def _here():
    """The folder this command was run from, or None when it is gone."""
    try:
        return Path.cwd().resolve()
    except OSError:
        return None


def remove_worktree(wt):
    """Windows will not delete a folder while a program is in it or has one of
    its files open. The role that runs this command is often in the worktree
    itself, and then so is this process. So step out first. That is seldom
    enough: the shell that started this command is still there, and so is the
    `py` launcher. Git then forgets the worktree and leaves its folder, empty
    or half deleted. A failure here never fails the command. What a merged
    task leaves is deleted by a later command (clear_leftover_worktrees)."""
    wt = Path(wt)
    here = _here()
    from_inside = bool(here) and _inside(here, wt.resolve())
    if from_inside:
        os.chdir(REPO)
    try:
        git(["worktree", "remove", "--force", str(wt)])
    except Exception as e:
        log(f"WARN: could not remove worktree {wt}: {e}"
            + (" (this command was run from inside that folder)" if from_inside else ""))


def registered_worktrees():
    """The folders git has as worktrees of this repo."""
    out = git(["-c", "core.quotepath=false", "worktree", "list", "--porcelain"])
    return {Path(line[len("worktree "):]).resolve() for line in out.splitlines() if line.startswith("worktree ")}


def merged_task_folder(folder):
    """True when tasks/completed/ records a merged task that worked in this folder."""
    for name in {folder.name, re.sub(r"-\d+$", "", folder.name)}:  # <slug>, or <slug>-<time> (make_worktree)
        try:
            record = json.loads((COMPLETED / name / "state.json").read_text(encoding="utf-8"))
            if Path(record["worktree"]).resolve() == folder:
                return True
        except Exception:
            pass
    return False


def still_a_checkout(folder):
    """True when the folder's .git leads to a repository that is there: it is
    a worktree or a clone, of this repo or of another one. Two clones of one
    game side by side share a worktrees folder, and each has the other's
    merged tasks on record. Git takes a worktree's .git file away when it
    removes the worktree, or leaves it naming a folder that is gone."""
    dot = folder / ".git"
    try:
        if not os.path.lexists(dot):
            return False
        if dot.is_dir():
            return True
        named = re.match(r"gitdir:\s*(.+)", dot.read_text(encoding="utf-8", errors="replace").strip())
        return not named or (folder / named.group(1).strip()).exists()
    except OSError:
        return True  # cannot tell, so leave it


def delete_tree(folder):
    """Delete a folder and what is in it, as far as that can be done. Never
    raises. What stops a delete is opened up for its owner and tried once
    more: a folder the owner may not change, and on Windows a read-only file.
    Elsewhere a file's own mode stops nothing, and the file may have a second
    name outside this folder (a hard link), so it is left as it is."""
    top = str(folder)

    def open_up(_func, path, _error):
        for p in (str(path), os.path.dirname(str(path))):
            try:  # nothing outside the folder, and never what a link points at
                if ((p == top or p.startswith(top + os.sep)) and not os.path.islink(p)
                        and (os.name == "nt" or os.path.isdir(p))):
                    os.chmod(p, os.stat(p).st_mode | 0o700)
            except Exception:
                pass

    for _ in range(2):  # what the first pass could only open up, the second deletes
        try:
            shutil.rmtree(top, **{"onexc" if sys.version_info >= (3, 12) else "onerror": open_up})
        except Exception:
            pass
        if not os.path.lexists(top):
            break


def clear_leftover_worktrees(cfg):
    """Delete the folders remove_worktree could not. Only a folder that
    tasks/completed/ records as the worktree of a merged task, and that is no
    longer a worktree of this repo or a checkout of any other. The merge was
    going to delete it. Anything else in the worktrees folder is left alone.
    A folder still in use stays for a later command to try."""
    try:
        root = worktree_root(cfg)
        if not root.is_dir():
            return
        here = _here()
        # A link to a folder somewhere else is not followed: its own path matches no record.
        left = [d for d in root.iterdir() if d.is_dir() and merged_task_folder(d)
                and not (here and _inside(here, d))]  # never the folder this command runs from
        if not left:
            return
        registered = registered_worktrees()
        for folder in left:
            if any(_inside(w, folder) for w in registered) or still_a_checkout(folder):
                continue
            delete_tree(folder)
            if not folder.exists():  # said once, and not on every command while it is in use
                log(f"Removed the folder a merged task left behind: {folder}")
    except Exception as e:  # tidying up must never stop a command
        log(f"WARN: could not clear leftover worktree folders: {e!r}")


def worktree_dirty(wt):
    """Uncommitted changes in the worktree, ignoring the scratch files."""
    return bool(git(["status", "--porcelain"], cwd=wt, check=False))


def changed_paths(cfg, wt):
    """Every path the task branch changes against the base, committed or not."""
    paths = set()
    for args in (["diff", "--name-only", f"{base_branch(cfg)}...HEAD"],   # committed on the branch
                 ["diff", "--name-only", "HEAD"],                          # staged and unstaged
                 ["ls-files", "--others", "--exclude-standard"]):          # new, not ignored
        paths |= set(git(["-c", "core.quotepath=false"] + args, cwd=wt, check=False).splitlines())
    return sorted(p.strip().replace("\\", "/") for p in paths if p.strip())


# ------------------------------------------------------------------- verification
def run_verification(cfg, wt):
    """Returns (ok, note)."""
    cmd = platform_cmd(cfg, "verify_cmd")
    if cmd is None:
        return False, f'verification could not run: "verify_cmd" {BAD_CMD}'
    if not cmd:
        return True, "verification disabled"
    mins = float(cfg.get("verify_timeout_minutes", 20))
    log(f"Running verification: {cmd}")
    try:
        r = subprocess.run(cmd, shell=True, cwd=str(wt), capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           timeout=mins * 60, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return False, f"verification timed out after {mins:g} min: {cmd}"
    except Exception as e:
        return False, f"verification could not run ({e}): {cmd}"
    if r.returncode != 0:
        tail = ((r.stdout or "")[-3000:] + "\n" + (r.stderr or "")[-1500:]).strip()
        return False, f"verification failed (exit {r.returncode}): {cmd}\n--- output tail ---\n{tail}"
    return True, f"verification passed: {cmd}"


# ------------------------------------------------------------------------ reports
def report_section(text, name):
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().lower().startswith(f"## {name.lower()}"):
            body = []
            for nxt in lines[i + 1:]:
                if nxt.startswith("## "):
                    break
                body.append(nxt)
            return "\n".join(body).strip()
    return ""


def report_summary(text, limit=220):
    """The opening sentence(s) of ## Summary, as one plain line."""
    body = report_section(text, "summary")
    para = body.split("\n\n", 1)[0] if body else ""
    s = re.sub(r"\*\*|`|^#+\s*", "", " ".join(para.split()))
    if not s:
        return ""
    return (s[:limit].rsplit(" ", 1)[0] + "...") if len(s) > limit else s


def needs_designer(text):
    body = report_section(text, "designer checks").strip().lower()
    return bool(body) and not body.startswith(("none", "n/a", "- none", "nothing"))


def load_questions(raw):
    """Read and normalise a questions file (its bytes).
    Returns (data, None), or (None, error) when it can't be used."""
    try:
        raw = json.loads(raw.decode("utf-8-sig"))
    except Exception as e:
        return None, f"unreadable JSON: {e}"
    if isinstance(raw, list):
        raw = {"questions": raw}
    if not isinstance(raw, dict) or not isinstance(raw.get("questions"), list):
        return None, "no 'questions' list"
    text = lambda v: str(v or "").strip()
    questions, seen = [], set()
    for i, q in enumerate(raw["questions"], 1):
        if not isinstance(q, dict) or not text(q.get("question")):
            return None, f"question {i} has no 'question' text"
        options = []
        for o in q.get("options") or []:
            o = {"label": o} if isinstance(o, str) else o
            if isinstance(o, dict) and text(o.get("label")):
                options.append({"label": text(o["label"]),
                                "detail": text(o.get("detail") or o.get("description"))})
        rec = q.get("recommended")
        if isinstance(rec, str):  # a label instead of an index
            rec = next((j for j, o in enumerate(options) if o["label"] == rec.strip()), None)
        if isinstance(rec, bool) or not isinstance(rec, int) or not 0 <= rec < len(options):
            rec = None
        qid = re.sub(r"[^A-Za-z0-9_-]", "", text(q.get("id"))) or f"q{i}"
        while qid in seen:
            qid += "x"
        seen.add(qid)
        media = [text(m) for m in q.get("media") or [] if isinstance(m, str) and text(m)][:6]
        questions.append({"id": qid, "question": text(q["question"]),
                          "context": text(q.get("context")), "options": options,
                          "recommended": rec, "multi": bool(q.get("multi")), "media": media})
    if not questions:
        return None, "the 'questions' list is empty"
    if len(questions) > 12:
        return None, "more than 12 questions; split them or cut the ones the designer need not decide"
    links = [text(l) for l in raw.get("links") or [] if isinstance(l, str) and text(l)]
    return {"title": text(raw.get("title")), "summary": text(raw.get("summary")),
            "links": links, "from": text(raw.get("from")), "questions": questions}, None


def archive_media(data, dest, roots, copy=True):
    """Copy each question's media into <dest>/media/ and point the question at
    the copy, so a screenshot outlives the worktree it was captured in.
    Returns the paths that could not be used, each with the reason."""
    problems, n = [], 0
    for q in data["questions"]:
        kept = []
        for m in q["media"]:
            src = next((c for c in ([Path(m)] if Path(m).is_absolute() else [r / m for r in roots])
                        if c.is_file()), None)
            if src is None:
                problems.append(f"{m} (not found)")
            elif src.suffix.lower() not in MEDIA_EXTS:
                problems.append(f"{m} (not an image, audio or video file)")
            elif src.stat().st_size > MEDIA_MAX_BYTES:
                problems.append(f"{m} (over {MEDIA_MAX_BYTES // 1_000_000} MB)")
            else:
                n += 1
                name = f"{q['id']}_{n}{src.suffix.lower()}"
                if copy:
                    (dest / "media").mkdir(parents=True, exist_ok=True)
                    if src.resolve() != (dest / "media" / name).resolve():
                        shutil.copy(str(src), dest / "media" / name)
                kept.append((dest / "media" / name).relative_to(REPO).as_posix())
        q["media"] = kept
    return problems


def question_sets():
    """Every filed question set: (slug, state), oldest first. State is `open`,
    `sent` (answered on the inbox page, not yet recorded) or `recorded`."""
    out = []
    if COMPLETED.exists():
        for d in sorted((d for d in COMPLETED.iterdir() if (d / "questions.json").is_file()),
                        key=lambda d: (d / "questions.json").stat().st_mtime):
            state = ("recorded" if (d / "answers.json").exists()
                     else "sent" if (INBOX / f"{d.name}.answers.json").exists() else "open")
            out.append((d.name, state))
    return out


def read_questions(slug):
    data, error = load_questions((COMPLETED / slug / "questions.json").read_bytes())
    if error:
        raise Refused(f"tasks/completed/{slug}/questions.json is not usable: {error}.")
    return data


def build_answers(slug, questions, raw, via):
    """Check the designer's answers against the questions and spell them out,
    so the record reads without the questions file beside it."""
    given = raw.get("answers") if isinstance(raw, dict) else None
    if isinstance(given, list):
        given = {str(a.get("id")): a for a in given if isinstance(a, dict)}
    if not isinstance(given, dict):
        raise Refused("The answers file needs an \"answers\" object keyed by question id.")
    answers, missing = [], []
    for q in questions["questions"]:
        a = given.get(q["id"])
        a = a if isinstance(a, dict) else {"choice": a}
        choice = a.get("choice")
        choice = [] if choice is None else choice if isinstance(choice, list) else [choice]
        picked = []
        for c in choice:
            if isinstance(c, str):  # a label instead of an index
                c = next((i for i, o in enumerate(q["options"]) if o["label"] == c.strip()), None)
            if isinstance(c, bool) or not isinstance(c, int) or not 0 <= c < len(q["options"]):
                raise Refused(f"{q['id']}: a choice is not one of the question's options.")
            if c not in picked:
                picked.append(c)
        if len(picked) > 1 and not q["multi"]:
            raise Refused(f"{q['id']}: only one option can be chosen for this question.")
        note = str(a.get("note") or "").strip()
        if not picked and not note:
            missing.append(q["id"])
        rec = q["recommended"]
        answers.append({"id": q["id"], "question": q["question"], "choice": picked,
                        "picked": [q["options"][c]["label"] for c in picked],
                        "recommended": q["options"][rec]["label"] if rec is not None else None,
                        "matches_recommendation": rec is not None and picked == [rec] and not note,
                        "note": note})
    if missing:
        raise Refused("No answer for: " + ", ".join(missing) + ". Every question needs a choice or a note.")
    return {"slug": slug, "title": questions["title"], "from": questions["from"],
            "answered": str(raw.get("sent") or now_utc().isoformat()), "via": via, "answers": answers}


def update_index(slug, summary_line):
    idx = COMPLETED / "INDEX.md"
    header = ("# Completed task index\n\n"
              "One line per finished task, newest last. Full reports live in\n"
              "`tasks/completed/<slug>/report.md`.\n\n"
              "These are HISTORICAL records of the state at the time they were written.\n"
              "Verify any detail against the current code before relying on it.\n\n")
    text = idx.read_text(encoding="utf-8") if idx.exists() else header
    if f"**{slug}**" in text:
        return
    stamp = datetime.now().strftime("%Y-%m-%d")
    idx.write_text(text + f"- **{slug}** ({stamp}) - {summary_line}\n", encoding="utf-8")


def add_archived_verdicts():
    """Stage every finished task's qa_verdict.json, whatever ignore rule matches it.

    A game ignores QA_VERDICT.json, the name QA's verdict has at the worktree
    root. In a repo where git ignores case, as one made on Windows does, that
    rule matches the archived copy too, and a plain `git add` leaves it out.
    Every finished task is covered, not only the one being archived: a record
    that a merge which broke part way, or an earlier gate, left without its
    verdict gets it with the next commit made here."""
    if not any(COMPLETED.glob("*/qa_verdict.json")):
        return
    try:
        git(["add", "--force", "--", ":(glob)tasks/completed/*/qa_verdict.json"])
    except Exception as e:
        log(f"WARN: could not add the archived QA verdicts: {e}")


def commit_tasks_dir(message):
    """Commit tasks/ bookkeeping in the main checkout. Path-scoped."""
    try:
        if not git(["status", "--porcelain", "--", "tasks"], check=False):
            return
        git(["add", "--", "tasks"], check=False)
        add_archived_verdicts()
        git(["commit", "-m", message, "--", "tasks"], check=False)
    except Exception as e:
        log(f"WARN: could not commit tasks/: {e}")


def push(cfg):
    if not cfg.get("push", True):
        return "off"
    if not git(["remote"], check=False):
        return "no remote"
    try:
        r = subprocess.run(["git", "push", "origin", base_branch(cfg)], cwd=str(REPO),
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=180, creationflags=NO_WINDOW, env=gate_env())
        if r.returncode == 0:
            return "pushed"
        log(f"WARN: push failed: {(r.stderr or '').strip()[-400:]}")
        return "push failed (see studio.log); the merge is safe locally"
    except Exception as e:
        log(f"WARN: push failed: {e}")
        return "push failed (see studio.log); the merge is safe locally"


# ------------------------------------------------------------------- task endings
def fail_task(cfg, state, reason, detail=""):
    """Move the task to tasks/failed/, keep the worktree, free the lock."""
    slug = state["slug"]
    dest = FAILED / slug
    dest.mkdir(parents=True, exist_ok=True)
    task_file = INPROGRESS / state["task_file"]
    if task_file.exists():
        shutil.move(str(task_file), dest / task_file.name)
    wt = Path(state["worktree"]) if state.get("worktree") else None
    if wt and wt.exists():
        for name in SCRATCH:
            if (wt / name).exists():
                shutil.copy(str(wt / name), dest / name)
    (dest / "error.log").write_text(f"Reason: {reason}\n\n{detail[-6000:]}\n", encoding="utf-8")
    (dest / "state.json").write_text(json.dumps(
        dict(state, failed_at=now_utc().isoformat(), reason=reason, for_producer=True), indent=2),
        encoding="utf-8")
    if wt and wt.exists() and not cfg.get("keep_failed_worktree", True):
        remove_worktree(wt)
    commit_tasks_dir(f"task failed: {slug}")
    clear_state()
    release_lock(cfg)
    log(f"FAILED: {slug} ({reason.splitlines()[0][:200]})")
    return {"ok": True, "action": "failed", "slug": slug, "reason": reason,
            "record": f"tasks/failed/{slug}/", "worktree_kept": str(wt) if wt and wt.exists() else None,
            "message": f"Task {slug} was moved to tasks/failed/. The lock is free. "
                       f"Tell the Producer; do not start it again yourself."}


def merge_and_archive(cfg, state):
    """The only way a task reaches the base branch."""
    slug, branch = state["slug"], state["branch"]
    wt = Path(state["worktree"])
    report_text = (wt / REPORT_NAME).read_text(encoding="utf-8")
    summary = report_summary(report_text) or "(no summary)"
    message = f"{slug}: {summary[:100]}\n\n{summary}\n\nTask report: tasks/completed/{slug}/report.md"

    dirty = git(["status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)tasks"],
                check=False)
    if dirty:
        raise Refused("The main checkout has uncommitted changes outside tasks/, so the merge was not "
                      "made. The task stays approved. Report this to the Producer; `finish` can be "
                      "run again once the main checkout is clean.\n" + dirty[:800])
    cur = git(["branch", "--show-current"], check=False)
    if cur != base_branch(cfg):
        raise Refused(f"The main checkout is on '{cur}', not '{base_branch(cfg)}'. Not merged.")

    stat = git(["diff", "--stat", f"{base_branch(cfg)}...{branch}"], check=False)
    try:
        git(["merge", "--squash", branch])
        if git(["diff", "--cached", "--name-only"], check=False):
            git(["commit", "-m", message])
        sha = git(["rev-parse", "--short", "HEAD"], check=False)
    except Exception as e:
        subprocess.run(["git", "reset", "--merge"], cwd=str(REPO), capture_output=True,
                       creationflags=NO_WINDOW, env=gate_env())
        note = ("# Merge conflict\n\nThe squash-merge into the base branch failed:\n\n"
                f"    {str(e)[:600]}\n\nMerge the base branch into this task branch inside the worktree "
                f"(`git merge {base_branch(cfg)}`), resolve the conflicts, run the tests and `submit` again. "
                "QA reviews the result again.\n")
        (wt / NOTES_NAME).write_text(note, encoding="utf-8")
        state.update(phase="changes", resumes=0)
        write_state(state)
        log(f"Merge conflict for {slug}; handed back to the Coder.")
        raise Refused(f"Merge conflict. The task goes back to the Coder; see {NOTES_NAME} in the worktree.",
                      action="changes")

    dest = COMPLETED / slug
    dest.mkdir(parents=True, exist_ok=True)
    task_file = INPROGRESS / state["task_file"]
    if task_file.exists():
        shutil.move(str(task_file), dest / task_file.name)
    (dest / "report.md").write_text(report_text, encoding="utf-8")
    (dest / "diff.txt").write_text(stat, encoding="utf-8")
    questions = 0
    questions_note = ""
    qsrc = wt / QUESTIONS_NAME
    if qsrc.exists():
        raw = qsrc.read_bytes()
        data, error = load_questions(raw)
        if error:
            (dest / "questions.invalid.json").write_bytes(raw)
            questions_note = f"{QUESTIONS_NAME} could not be read ({error}); kept as questions.invalid.json."
        else:
            data["from"] = data.get("from") or "Coder"
            dropped = archive_media(data, dest, [wt])
            if dropped:
                questions_note = "Media left out of the questions: " + "; ".join(dropped)
            (dest / "questions.json").write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            questions = len(data["questions"])
    if (wt / VERDICT_NAME).exists():
        shutil.copy(str(wt / VERDICT_NAME), dest / "qa_verdict.json")  # add_archived_verdicts gets it into the commit
    started = state.get("started")
    took = ""
    try:
        took = fmt_duration((now_utc() - datetime.fromisoformat(started)).total_seconds())
    except Exception:
        pass
    (dest / "state.json").write_text(json.dumps(
        dict(state, merged_as=sha, finished_at=now_utc().isoformat(), for_producer=True), indent=2),
        encoding="utf-8")

    remove_worktree(wt)
    git(["branch", "-D", branch], check=False)
    update_index(slug, summary)
    commit_tasks_dir(f"task artifacts: {slug}")
    pushed = push(cfg)
    clear_state()
    release_lock(cfg)
    log(f"SUCCESS: {slug} merged as {sha} ({pushed})")
    out = {"ok": True, "action": "done", "slug": slug, "commit": sha, "summary": summary,
           "took": took, "push": pushed, "questions": questions,
           "designer_checks": needs_designer(report_text),
           "record": f"tasks/completed/{slug}/",
           "message": f"Merged {slug} as {sha}. The lock is free."}
    if questions_note:
        out["questions_note"] = questions_note
    return out


# ----------------------------------------------------------------------- commands
def require_state(*phases):
    state = read_state()
    if state is None:
        raise Refused("No task is in progress in this repo. Run `next` to see what to do.", code=2)
    if phases and state.get("phase") not in phases:
        raise Refused(f"Task {state['slug']} is in phase '{state.get('phase')}', so this command does "
                      f"not apply (it needs {' or '.join(phases)}). Run `next`.")
    return state


def task_view(cfg, state):
    wt = Path(state["worktree"])
    return {"slug": state["slug"], "worktree": str(wt), "branch": state["branch"],
            "brief": str(INPROGRESS / state["task_file"]), "phase": state.get("phase"),
            "base_branch": base_branch(cfg)}


def cmd_next(cfg, args):
    state = read_state()
    if args.role == "qa":
        if state and state.get("phase") == "review":
            view = task_view(cfg, state)
            view.update(ok=True, action="review", round=state.get("review_rounds", 1),
                        report=str(Path(state["worktree"]) / REPORT_NAME),
                        diff_command=f"git diff {base_branch(cfg)}...HEAD",
                        message="Review this task in its worktree. Do not edit anything there. "
                                "Then run `verdict pass` or `verdict changes --notes-file <file>`.")
            return view
        raise Refused("Nothing is waiting for review.", code=2, action="idle")

    if state:
        phase = state.get("phase")
        if phase == "review":
            raise Refused(f"Task {state['slug']} is waiting for QA. Nothing for the Coder to do.",
                          code=2, action="wait")
        if phase == "approved":
            view = task_view(cfg, state)
            view.update(ok=True, action="finish",
                        message="QA approved this task but the merge did not complete. Run `finish`.")
            return view
        # working or changes: an earlier run ended without `submit`.
        ensure_task_lock(cfg, state)
        limit = int(cfg.get("resume_attempts", 3))
        if state.get("resumes", 0) >= limit:
            out = fail_task(cfg, state, f"abandoned: {limit} runs ended without a submit",
                            "Each Coder run that finds the task still in progress counts as one resume.")
            out["message"] += " Run `next` again for the next task."
            return out
        state["resumes"] = state.get("resumes", 0) + 1
        write_state(state)
        view = task_view(cfg, state)
        notes = Path(state["worktree"]) / NOTES_NAME
        refusal = TASKS / ".last_refusal.txt"
        view.update(ok=True, action="resume", resume=state["resumes"], resumes_allowed=limit,
                    qa_notes=str(notes) if notes.exists() else None,
                    last_submit_refusal=(refusal.read_text(encoding="utf-8", errors="replace").strip()
                                         if refusal.exists() else None),
                    message=("QA asked for changes. Read the notes file, fix what it lists, then `submit`."
                             if phase == "changes" else
                             "This task was started by an earlier run that ended before `submit`. "
                             "Check the state of the worktree first, then carry on and `submit`."))
        return view

    if STOP.exists():
        raise Refused("tasks/STOP is present; no new task will be started.", code=2, action="idle")
    owner = lock_owner(cfg)
    if owner is not None:
        raise Refused(f"The coding lock is held by {owner.get('repo')} (task {owner.get('task')}).",
                      code=2, action="idle", busy=True)
    f = next_task()
    if f is None:
        waiting = [n for _, n, _, m in queue() if m]
        raise Refused(f"No runnable task ({len(waiting)} waiting on dependencies or a start time)."
                      if waiting else "The queue is empty.", code=2, action="idle")
    return {"ok": True, "action": "start", "slug": f.stem, "brief": str(f),
            "message": f"Run `start` to take the lock and get a worktree for {f.stem}."}


def cmd_start(cfg, args):
    if read_state():
        raise Refused("A task is already in progress in this repo. Run `next`.")
    if STOP.exists():
        raise Refused("tasks/STOP is present; no new task will be started.", code=2, action="idle")
    if args.slug:
        runnable = {f.stem: (f, missing) for _, _, f, missing in queue()}
        if args.slug not in runnable:
            raise Refused(f"No task named '{args.slug}' in tasks/new/.")
        f, missing = runnable[args.slug]
        if missing:
            raise Refused(f"Task {args.slug} is waiting on: {', '.join(missing)}.", code=2)
    else:
        f = next_task()
        if f is None:
            raise Refused("No runnable task.", code=2, action="idle")
    if git(["rev-parse", "--verify", "HEAD"], check=False) == "":
        raise Refused("The repo has no commits yet.")
    slug = f.stem
    meta, _ = parse_frontmatter(f.read_text(encoding="utf-8"))
    acquire_lock(cfg, slug)
    task_file = INPROGRESS / f.name
    wt = branch = None
    try:
        INPROGRESS.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), task_file)
        wt, branch = make_worktree(cfg, slug)
        (TASKS / ".last_refusal.txt").unlink(missing_ok=True)
        state = {"slug": slug, "task_file": f.name, "worktree": str(wt), "branch": branch,
                 "started": now_utc().isoformat(), "phase": "working", "resumes": 0,
                 "verify_failures": 0, "review_rounds": 0, "submitted_sha": None,
                 "timeout_minutes": task_timeout_minutes(cfg, meta)}
        write_state(state)
        info = read_lock(cfg) or {}
        info.update(worktree=str(wt), branch=branch)
        lock_path(cfg).write_text(json.dumps(info), encoding="utf-8")
    except Exception as e:
        if task_file.exists():
            shutil.move(str(task_file), NEW / f.name)
        if wt and Path(wt).exists():
            remove_worktree(wt)
        clear_state()
        release_lock(cfg)
        raise Refused(f"Could not start {slug}: {e}")
    warn = run_worktree_init(cfg, wt)
    log(f"Started {slug} in {wt}")
    view = task_view(cfg, state)
    view.update(ok=True, action="work", timeout_minutes=state["timeout_minutes"],
                message=f"Work ONLY inside {wt}. Read AGENTS.md there first, then the brief. "
                        f"Do not run git commit. When the work and {REPORT_NAME} are done, run `submit`.")
    if warn:
        view["warning"] = warn
    return view


def cmd_submit(cfg, args):
    state = require_state("working", "changes")
    ensure_task_lock(cfg, state)
    wt = Path(state["worktree"])
    if not wt.exists():
        return fail_task(cfg, state, "the worktree is gone", str(wt))
    report = wt / REPORT_NAME
    if not report.exists():
        raise Refused(f"{REPORT_NAME} is missing at the worktree root ({wt}). Write it, then `submit` again.")
    report_text = report.read_text(encoding="utf-8", errors="replace")
    if not report_summary(report_text):
        raise Refused(f"{REPORT_NAME} has no '## Summary' text. It becomes the commit message.")
    qsrc = wt / QUESTIONS_NAME
    if qsrc.exists():
        qdata, error = load_questions(qsrc.read_bytes())
        if error:
            raise Refused(f"{QUESTIONS_NAME} is not usable: {error}. Fix it, then `submit` again.")
        bad = archive_media(qdata, COMPLETED / state["slug"], [wt], copy=False)
        if bad:
            raise Refused(f"{QUESTIONS_NAME} lists media that can't be used: " + "; ".join(bad)
                          + ". Paths are relative to the worktree root. Capture the files or drop "
                          "them from the question, then `submit` again.")

    protected = [p.rstrip("/") + "/" for p in cfg.get("protected_paths", ["tasks/", "tools/studio/"])]
    touched = [p for p in changed_paths(cfg, wt)
               if any((p + "/").startswith(pre) or p.startswith(pre) for pre in protected)]
    if touched:
        raise Refused("This task changes protected paths, which a task may not do: "
                      + ", ".join(touched[:12]) + ". Revert those changes inside the worktree: "
                      "`git checkout " + base_branch(cfg) + " -- <path>` for a file that exists on "
                      + base_branch(cfg) + ", or delete a new file that was never committed. Then `submit` "
                      "again. A path already committed on the task branch cannot be reverted that way: "
                      "`fail` the task with that reason so the Producer can have it removed. If the brief "
                      "really needs those paths, write that up as a question for the designer instead.")
    if not changed_paths(cfg, wt):
        raise Refused("The worktree has no changes against the base branch. Nothing to submit. "
                      "If the task needs no change, say so in a question for the designer and `fail` it "
                      "with that reason.")

    ok, note = run_verification(cfg, wt)
    if not ok:
        state["verify_failures"] = state.get("verify_failures", 0) + 1
        allowed = int(cfg.get("verify_fix_attempts", 2))
        write_state(state)
        log(f"Verification FAILED for {state['slug']} (attempt {state['verify_failures']} of {allowed}): "
            + (note.strip().splitlines() or [""])[0][:300])
        if state["verify_failures"] > allowed:
            return fail_task(cfg, state, note.splitlines()[0], note)
        raise Refused(f"{note}\n\nFix the cause (never weaken or delete a test to make it pass unless the "
                      f"test itself is wrong, and say so in the report). Then `submit` again. "
                      f"Attempt {state['verify_failures']} of {allowed} before the task is failed.",
                      action="fix")

    git(["add", "-A"], cwd=wt)
    if git(["status", "--porcelain"], cwd=wt):
        summary = report_summary(report_text)
        git(["commit", "-m", f"{state['slug']}: {summary[:100]}"], cwd=wt)
    state["submitted_sha"] = git(["rev-parse", "HEAD"], cwd=wt)
    (TASKS / ".last_refusal.txt").unlink(missing_ok=True)
    (wt / NOTES_NAME).unlink(missing_ok=True)
    (wt / VERDICT_NAME).unlink(missing_ok=True)
    if cfg.get("qa_required", True):
        state.update(phase="review", review_rounds=state.get("review_rounds", 0) + 1)
        write_state(state)
        log(f"Submitted {state['slug']} for review (round {state['review_rounds']}).")
        return {"ok": True, "action": "wait_for_review", "slug": state["slug"],
                "round": state["review_rounds"],
                "message": "Tests passed. The task is waiting for QA. End your run now: say that "
                           f"{state['slug']} is ready for review. Do not change the worktree."}
    state["phase"] = "approved"
    write_state(state)
    return merge_and_archive(cfg, state)


def worktree_matches_submit(state):
    wt = Path(state["worktree"])
    return (git(["rev-parse", "HEAD"], cwd=wt, check=False) == state.get("submitted_sha")
            and not worktree_dirty(wt))


def cmd_verdict(cfg, args):
    state = require_state("review")
    ensure_task_lock(cfg, state)
    wt = Path(state["worktree"])
    if not worktree_matches_submit(state):
        raise Refused("The worktree has changed since the Coder submitted it. QA must not edit the "
                      "worktree. Undo your changes there (`git status` shows them), then give the verdict.")
    notes = (args.notes or "").strip()
    if args.notes_file:
        notes = Path(args.notes_file).read_text(encoding="utf-8", errors="replace").strip()
    if args.verdict == "changes" and len(notes) < 20:
        raise Refused("A 'changes' verdict needs notes the Coder can act on: what is wrong, where, and "
                      "how you saw it. Pass --notes-file <file>.")
    rounds = state.get("review_rounds", 1)
    verdict = {"verdict": args.verdict, "round": rounds, "at": now_utc().isoformat(),
               "reviewed_commit": state.get("submitted_sha"), "notes": notes}
    (wt / VERDICT_NAME).write_text(json.dumps(verdict, indent=2, ensure_ascii=False) + "\n",
                                   encoding="utf-8")
    if args.verdict == "pass":
        state["phase"] = "approved"
        write_state(state)
        log(f"QA passed {state['slug']} (round {rounds}).")
        return merge_and_archive(cfg, state)
    limit = int(cfg.get("qa_max_rounds", 2))
    if rounds >= limit:
        return fail_task(cfg, state, f"QA asked for changes {rounds} times", notes)
    (wt / NOTES_NAME).write_text(f"# QA notes, round {rounds}\n\n{notes}\n", encoding="utf-8")
    state.update(phase="changes", resumes=0)
    write_state(state)
    log(f"QA asked for changes on {state['slug']} (round {rounds}).")
    return {"ok": True, "action": "changes", "slug": state["slug"], "round": rounds,
            "message": f"Recorded. The Coder's next run picks up {NOTES_NAME}. End your run now."}


def cmd_finish(cfg, args):
    state = require_state("approved")
    ensure_task_lock(cfg, state)
    if not worktree_matches_submit(state):
        state.update(phase="changes", resumes=0)
        write_state(state)
        raise Refused("The worktree changed after QA approved it, so the approval no longer holds. "
                      "The task is back with the Coder: `submit` again for a fresh review.", action="changes")
    return merge_and_archive(cfg, state)


def cmd_fail(cfg, args):
    state = require_state()
    reason = (args.reason or "").strip()
    if len(reason) < 10:
        raise Refused("Give a reason the Producer can act on: --reason \"...\"")
    return fail_task(cfg, state, reason, "Failed by `studio_task.py fail`.")


def cmd_retry(cfg, args):
    dest = FAILED / args.slug
    if not dest.is_dir():
        raise Refused(f"No failed task named '{args.slug}'.")
    briefs = [f for f in dest.glob("*.md") if BRIEF_NAME_RE.match(f.name)]
    if not briefs:
        raise Refused(f"No brief found in tasks/failed/{args.slug}/.")
    old = {}
    try:
        old = json.loads((dest / "state.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    if old.get("worktree") and Path(old["worktree"]).exists():
        remove_worktree(old["worktree"])
    if old.get("branch"):
        git(["branch", "-D", old["branch"]], check=False)
    NEW.mkdir(parents=True, exist_ok=True)
    shutil.move(str(briefs[0]), NEW / briefs[0].name)
    shutil.rmtree(dest, ignore_errors=True)
    commit_tasks_dir(f"task requeued: {args.slug}")
    return {"ok": True, "action": "requeued", "slug": args.slug,
            "message": f"{args.slug} is back in tasks/new/ for a fresh start. Its old worktree and branch were removed."}


def all_task_names():
    names = set()
    for d in (NEW, INPROGRESS, BACKLOG):
        if d.exists():
            names |= {f.stem for f in d.glob("*.md")}
    for d in (COMPLETED, FAILED):
        if d.exists():
            names |= {x.name for x in d.iterdir() if x.is_dir()}
    return names


def cmd_queue(cfg, args):
    src = Path(args.file)
    if not src.is_file():
        raise Refused(f"No such file: {src}")
    if not BRIEF_NAME_RE.match(src.name):
        raise Refused("A brief is named <number>-<kebab-slug>.md, e.g. 105-playtest-harness.md.")
    names = all_task_names()
    number = src.stem.split("-", 1)[0]
    if src.stem in names:
        raise Refused(f"A task named {src.stem} already exists.")
    if any(n.split("-", 1)[0] == number for n in names):
        raise Refused(f"Task number {number} is already used. Pick the next free number.")
    text = src.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(text)
    problems = []
    if not re.search(r"^# \S", body, re.M):
        problems.append("no '# Title' line")
    for section in ("## Goal", "## Requirements", "## Verification"):
        if section.lower() not in body.lower():
            problems.append(f"no '{section}' section")
    if "priority" in meta and not re.fullmatch(r"-?\d+", meta["priority"]):
        problems.append("priority is not a number")
    if "not_before" in meta and not_before(meta) is None:
        problems.append("not_before is not an ISO 8601 time")
    for dep in dep_tokens(meta):
        if not any(n == dep or n.startswith(dep + "-") for n in names):
            problems.append(f"depends_on names '{dep}', which matches no task")
    if problems:
        raise Refused("The brief was not queued: " + "; ".join(problems) + ". See tasks/TEMPLATE.md.")
    dest_dir = BACKLOG if args.backlog else NEW
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    shutil.copy(str(src), dest)
    rel = dest.relative_to(REPO).as_posix()
    git(["add", "--", rel])
    git(["commit", "-m", f"{'backlog' if args.backlog else 'queue'}: {src.stem}", "--", rel])
    log(f"Queued {rel}")
    return {"ok": True, "action": "queued", "slug": src.stem, "path": rel,
            "message": f"{rel} is committed." + ("" if args.backlog else " The Coder's next run can take it.")}


def cmd_ask(cfg, args):
    """File questions for the designer that did not come from a coding task."""
    if not SLUG_RE.match(args.slug):
        raise Refused("The slug is lowercase words joined by hyphens, e.g. playtest-2026-11-20.")
    dest = COMPLETED / args.slug
    if (dest / "questions.json").exists():
        raise Refused(f"tasks/completed/{args.slug}/questions.json already exists. Use a new slug.")
    src = Path(args.file)
    if not src.is_file():
        raise Refused(f"No such file: {src}")
    data, error = load_questions(src.read_bytes())
    if error:
        raise Refused(f"The questions file is not usable: {error}.")
    if not data.get("from"):
        raise Refused("Add a top-level \"from\" key naming your role (e.g. \"Playtester\").")
    roots = [src.resolve().parent, Path.cwd(), REPO]
    probe, _ = load_questions(src.read_bytes())
    bad = archive_media(probe, dest, roots, copy=False)
    if bad:
        raise Refused("The questions list media that can't be used: " + "; ".join(bad)
                      + ". Give each as a full path, or a path relative to the questions file.")
    dest.mkdir(parents=True, exist_ok=True)
    archive_media(data, dest, roots)
    out = dest / "questions.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rel = out.relative_to(REPO).as_posix()
    folder = dest.relative_to(REPO).as_posix()
    git(["add", "--", folder])
    git(["commit", "-m", f"questions: {args.slug}", "--", folder])
    return {"ok": True, "action": "asked", "slug": args.slug, "path": rel,
            "questions": len(data["questions"]), "push": push(cfg),
            "message": f"{len(data['questions'])} question(s) filed. The designer answers them on "
                       "the inbox page; `answers` picks the answers up."}


def record_answers(cfg, slug, record):
    out = COMPLETED / slug / "answers.json"
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rel = out.relative_to(REPO).as_posix()
    git(["add", "--", rel])
    git(["commit", "-m", f"answers: {slug}", "--", rel])
    for name in (f"{slug}.answers.json", f"{slug}.draft.json"):
        (INBOX / name).unlink(missing_ok=True)
    log(f"Recorded the designer's answers for {slug} ({record['via']}).")


def cmd_answers(cfg, args):
    """Pick up the designer's answers. With no arguments: record every set
    sent from the inbox page and print them."""
    sets = question_sets()
    states = dict(sets)
    open_slugs = [s for s, st in sets if st == "open"]
    if args.open:
        return {"ok": True, "action": "open_questions",
                "open": [dict(read_questions(s), slug=s) for s in open_slugs],
                "message": f"{len(open_slugs)} question set(s) waiting for the designer."}
    if args.slug and args.slug not in states:
        raise Refused(f"No questions are filed as tasks/completed/{args.slug}/questions.json.")
    if args.show:
        if not args.slug or states[args.slug] != "recorded":
            raise Refused("`answers --show <slug>` reads a recorded set. "
                          "Recorded: " + (", ".join(s for s, st in sets if st == "recorded") or "none"))
        return {"ok": True, "action": "answers", "recorded": [json.loads(
            (COMPLETED / args.slug / "answers.json").read_text(encoding="utf-8"))],
            "message": "Recorded earlier."}
    if args.file:
        if not args.slug:
            raise Refused("Usage: answers <slug> --file <answers.json>")
        if states[args.slug] == "recorded":
            raise Refused(f"{args.slug} already has recorded answers. A change of mind is a new "
                          "question set or a DECISIONS.md entry.")
        try:
            raw = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
        except Exception as e:
            raise Refused(f"Could not read {args.file}: {e}")
        record = build_answers(args.slug, read_questions(args.slug), raw, "chat")
        record_answers(cfg, args.slug, record)
        return {"ok": True, "action": "answers", "recorded": [record], "push": push(cfg),
                "message": f"Recorded the designer's answers for {args.slug}."}
    recorded, problems = [], []
    for slug in [s for s, st in sets if st == "sent" and args.slug in (None, s)]:
        try:
            raw = json.loads((INBOX / f"{slug}.answers.json").read_text(encoding="utf-8-sig"))
            record = build_answers(slug, read_questions(slug), raw, "inbox")
        except Exception as e:
            problems.append(f"{slug}: {e}")
            continue
        record_answers(cfg, slug, record)
        recorded.append(record)
    if not recorded:
        raise Refused(f"No new answers. {len(open_slugs)} question set(s) still waiting for the designer."
                      + (" Problems: " + "; ".join(problems) if problems else ""),
                      code=2, action="answers", recorded=[], still_open=open_slugs)
    out = {"ok": True, "action": "answers", "recorded": recorded, "still_open": open_slugs,
           "push": push(cfg),
           "message": f"Recorded answers for {len(recorded)} set(s). Act on each: where an answer "
                      "matches what was built there is nothing to do; where it differs or carries "
                      "a note, write the follow-up brief."}
    if problems:
        out["problems"] = problems
    return out


def cmd_commit(cfg, args):
    """Commit design documents and backlog notes to the base branch."""
    allowed = cfg.get("commit_paths", ["design/", "tasks/backlog/", "tasks/ROADMAP.md"])
    worktrees = worktree_root(cfg)
    rels = []
    for p in args.paths:
        path = Path(p)
        if not path.is_absolute():
            here = (Path.cwd() / path).resolve()
            if here == REPO or REPO in here.parents:
                path = here                  # run from inside the checkout: relative to where you are
            elif Path.cwd().resolve() == worktrees or worktrees in Path.cwd().resolve().parents:
                raise Refused(f"{p}: run commit from the main checkout ({REPO}), not a task worktree; "
                              "a task's changes enter the repo through the task.")
            else:
                path = REPO / path           # run from elsewhere (an agent's own folder): relative to the checkout
        try:
            rel = path.resolve().relative_to(REPO).as_posix()
        except ValueError:
            raise Refused(f"{p} is not inside the main checkout ({REPO}).")
        if not any(rel == a.rstrip("/") or rel.startswith(a if a.endswith("/") else a + "/")
                   or rel == a for a in allowed):
            raise Refused(f"{rel} is not under a path this command may commit ({', '.join(allowed)}). "
                          "Code and assets enter the repo through a task.")
        rels.append(rel)
    if len((args.message or "").strip()) < 8:
        raise Refused("Give a commit message: -m \"...\"")
    git(["add", "--"] + rels)
    if not git(["diff", "--cached", "--name-only", "--"] + rels, check=False):
        raise Refused("Nothing to commit in those paths.", code=2)
    git(["commit", "-m", args.message.strip(), "--"] + rels)
    return {"ok": True, "action": "committed", "paths": rels,
            "commit": git(["rev-parse", "--short", "HEAD"], check=False), "push": push(cfg),
            "message": "Committed."}


# ----------------------------------------------------- the Producer's list
# A task that ends is the Producer's to process: read its report or its error,
# queue what follows, tell the designer. Which ones it has not got to yet is
# kept here, in each task's own record, so it does not rest on what an agent
# remembers from its last run. `status` prints the list and `processed` takes
# a task off it. A record from before the gate kept the list has no
# "for_producer" and is never listed, so a game that takes this gate over
# does not get its whole history handed back.
def for_producer():
    """The tasks that ended and the Producer has not marked as processed:
    {"merged": [slug, ...], "failed": [slug, ...]}, each oldest first."""
    out = {}
    for kind, folder, when in (("merged", COMPLETED, "finished_at"), ("failed", FAILED, "failed_at")):
        found = []
        for d in (folder.iterdir() if folder.exists() else ()):
            record_file = d / "state.json"
            if not record_file.is_file():
                continue  # INDEX.md, a question set's folder
            # A record another program has open is an error and is not read as "not listed":
            # an empty list tells the Producer that nothing ended.
            raw = _when_free(record_file.read_bytes)
            try:
                record = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue  # damaged by hand: the gate writes none like it
            if isinstance(record, dict) and record.get("for_producer") is True:
                found.append((str(record.get(when) or ""), d.name))
        out[kind] = [name for _, name in sorted(found)]
    return out


def undo_marks(before, paths):
    """A mark that is written and not committed would take the task off the
    list and leave the checkout changed. Put the records back as they were, in
    the folder and in git's index, so the task stays listed and the command
    can be run again."""
    for record_file, raw in before.items():
        try:
            _when_free(lambda: record_file.write_bytes(raw))
        except Exception as e:  # the other records still go back
            log(f"WARN: could not put {record_file} back as it was: {e}")
    deadline = time.monotonic() + 2
    while True:  # whatever held git's index and stopped the commit may hold it a moment longer
        try:
            git(["reset", "-q", "--"] + paths)
            return
        except Exception as e:
            if time.monotonic() > deadline:
                log(f"WARN: could not unstage {', '.join(paths)}: {e}")
                return
            time.sleep(0.1)


def cmd_processed(cfg, args):
    """The Producer has dealt with these tasks: take them off its list."""
    todo = for_producer()
    # A name can be in both folders after a merge that broke part way: both records go.
    where = {}
    for folder, names in ((COMPLETED, todo["merged"]), (FAILED, todo["failed"])):
        for name in names:
            where.setdefault(name, []).append(folder / name / "state.json")
    slugs = list(dict.fromkeys(args.slugs))
    # A task sent back with `retry` is queued again and off the list: naming it is no mistake.
    known = all_task_names()
    unknown = [s for s in slugs if s not in known]
    if unknown:
        raise Refused("No task named " + ", ".join(unknown[:6]) + ". `studio_task.py status` lists the ones "
                      "that wait for you under for_producer. Nothing was marked.")
    marked = [s for s in slugs if s in where]
    not_listed = [s for s in slugs if s not in where]
    before = {f: _when_free(f.read_bytes) for s in marked for f in where[s]}
    paths = [f.relative_to(REPO).as_posix() for f in before]
    if paths:
        step = "write"
        try:
            for record_file, raw in before.items():
                record = json.loads(raw.decode("utf-8"))
                record.update(for_producer=False, producer_processed_at=now_utc().isoformat())
                _when_free(lambda: record_file.write_text(json.dumps(record, indent=2), encoding="utf-8"))
            # Only these records: anything else under tasks/ is not this command's to commit.
            step = "add"
            git(["add", "--"] + paths)
            step = "commit"
            git(["commit", "-m", "processed: " + ", ".join(marked), "--"] + paths)
        except Exception as e:
            # Another command of the gate commits all of tasks/. One that ran in this moment has
            # committed the marks, so git had nothing left to commit: they are made. Clean alone
            # does not say so: another `processed` that failed may have put the records back.
            swept = False
            if step == "commit":
                try:
                    swept = (git(["status", "--porcelain", "--"] + paths) == ""
                             and all(json.loads(_when_free(f.read_bytes).decode("utf-8")).get("for_producer") is False
                                     for f in before))
                except Exception:
                    pass
            if not swept:
                undo_marks(before, paths)
                if "index.lock" in str(e):
                    raise Refused("Git was busy with another command of this game. Nothing was marked. "
                                  "Run `processed` again.", code=2)
                raise
        log("Producer processed: " + ", ".join(marked))
    left = for_producer()
    out = {"ok": True, "action": "processed", "marked": marked, "not_listed": not_listed, "for_producer": left,
           "push": push(cfg) if paths else None,
           "message": (f"Marked {len(marked)} as processed." if marked else "Nothing to mark.")
                      + (f" Not on your list, so left as they were: {', '.join(not_listed)}." if not_listed else "")
                      + (f" Still on your list: {', '.join(left['merged'] + left['failed'])}."
                         if left["merged"] or left["failed"] else " Nothing else is on your list.")}
    return out


def cmd_lock_run(cfg, args):
    """Run one command (a Godot playtest, a prototype) while holding the lock."""
    if not args.command:
        raise Refused("Usage: studio_task.py lock-run -- <command ...>")
    if read_state():
        raise Refused("A coding task is in progress in this repo; it holds the lock.", code=2, busy=True)
    acquire_lock(cfg, args.label or "lock-run", pid=os.getpid())
    # A name for this one run, for whatever the command starts. tools/ai_player/ask_model.py writes it beside each
    # model call of a playtest, which is how the calls of one playtest are told from the next one's.
    # The label is cut so that the time, which is what sets two runs apart, always fits in the 100 characters kept.
    name = f"{(args.label or 'lock-run')[:60]}-{now_utc().strftime('%Y%m%dT%H%M%SZ')}"
    try:
        r = subprocess.run(subprocess.list2cmdline(args.command), shell=True, cwd=os.getcwd(),
                           env=dict(os.environ, STUDIO_LOCK_RUN=name))
        return {"ok": r.returncode == 0, "action": "ran", "exit_code": r.returncode,
                "message": f"The command exited {r.returncode}. The lock is free."}
    finally:
        release_lock(cfg)


# ------------------------------------------------------------- one command at a time
# `submit` runs the whole test suite, which takes minutes. An agent whose tool
# call timed out has started a second `submit` while the first was still
# running; the second then finished later and overwrote QA's verdict. So the
# commands that move a task along take turns: a second one waits for the first
# to end and then acts on the state as it is by then.
BUSY = TASKS / ".gate_busy"
TURN_COMMANDS = ("start", "submit", "verdict", "finish", "fail")


def take_turn(cfg, cmd):
    wait = 60 * (int(cfg.get("verify_timeout_minutes", 20)) + 10)
    deadline = time.time() + wait
    while True:
        try:
            fd = os.open(str(BUSY), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "cmd": cmd, "started": now_utc().isoformat()}, f)
            return
        except FileExistsError:
            pass
        try:
            info = json.loads(BUSY.read_text(encoding="utf-8"))
        except Exception:
            info = None  # being written right now, or damaged
        try:
            age = time.time() - BUSY.stat().st_mtime
        except OSError:
            continue  # it just ended
        if (info and not pid_alive(info.get("pid"))) or (info is None and age > 10):
            BUSY.unlink(missing_ok=True)
            continue
        if time.time() > deadline:
            raise Refused(f"Another gate command (`{(info or {}).get('cmd', '?')}`) has been running in this repo "
                          f"for over {wait // 60} minutes. Stop and report this to the Producer.")
        time.sleep(1)


def end_turn():
    try:
        if json.loads(BUSY.read_text(encoding="utf-8")).get("pid") == os.getpid():
            _when_free(lambda: BUSY.unlink(missing_ok=True))
    except Exception:
        pass


# -------------------------------------------------------------------------- wake
# When a command hands the task to another role, the gate starts that role's
# routine straight away, so nobody waits for a timer. How it does that is the
# "harness" in studio.config.json:
#   "openbot"  start the role's routine through OpenBot's Local scripts API
#   "command"  run the studio's own "wake_command" (run_wake_command, below)
#   "none"     wake nobody: each role's own schedule finds the work
# The roles' timed routines stay as a slow safety net. A wake that fails never
# fails the command: the result is reported under "woke" and in the log.
WAKE_FILE = SCRIPT_DIR / "wake.json"
WAKE_QUIET_SECONDS = 60  # several briefs queued in a row wake the Coder once in this time
WAKE_DEFAULTS = {"coder": ("Coder", "work the queue"), "qa": ("QA", "review"),
                 "producer": ("Producer", "after a task")}


def automation_dir():
    return Path(os.environ.get("OPENBOT_AUTOMATION_DIR")
                or Path(os.environ.get("APPDATA", str(Path.home()))) / "OpenBot" / "automation")


def harness(cfg):
    return str(cfg.get("harness") or "openbot").strip().lower()


def wake_target(cfg, role):
    """(agent name, text the routine's name contains) for a role, or None when waking is off."""
    conf = cfg.get("wake", {})
    if conf is False or harness(cfg) == "none" or role not in WAKE_DEFAULTS:
        return None
    mine = (conf or {}).get(role) or {}
    title, routine = WAKE_DEFAULTS[role]
    return (mine.get("agent") or f"{cfg.get('project_name', REPO.name)} {title}",
            mine.get("routine") or routine)


def can_wake(cfg, role):
    """Whether a wake could work at all right now. Makes no request."""
    if wake_target(cfg, role) is None:
        return False
    if harness(cfg) == "command":
        return bool(str(cfg.get("wake_command") or "").strip())
    return (automation_dir() / "url").exists()


def run_wake_command(cfg, role, event, why, agent, routine_text):
    """The "command" harness: start the studio's own command and do not wait for
    it, because it may run a whole agent session. What it needs to know arrives
    in environment variables:

        STUDIO_WAKE_ROLE     coder, qa or producer
        STUDIO_WAKE_EVENT    what happened: queued, wait_for_review, changes, done, failed, refused
        STUDIO_WAKE_REASON   one sentence for the agent, e.g. "Task 120-x is waiting for review."
        STUDIO_WAKE_AGENT    the agent's name, e.g. "Lantern Shift Coder"
        STUDIO_WAKE_ROUTINE  the text that names the role's routine, e.g. "work the queue"
        STUDIO_GAME, STUDIO_REPO   the game's name and its main checkout

    Started means woken: the gate cannot see what the command goes on to do."""
    command = str(cfg.get("wake_command") or "").strip()
    if not command:
        return {"why": 'the harness is "command" but "wake_command" is empty in studio.config.json'}
    env = dict(os.environ, STUDIO_WAKE_ROLE=role, STUDIO_WAKE_EVENT=str(event), STUDIO_WAKE_REASON=str(why),
               STUDIO_WAKE_AGENT=agent, STUDIO_WAKE_ROUTINE=routine_text,
               STUDIO_GAME=str(cfg.get("project_name", REPO.name)), STUDIO_REPO=str(REPO))
    env.pop(GATE_ENV, None)  # the command is not the gate: it may not change the base branch
    try:
        # Not started inside the repo: on Windows a process holds its folder open.
        spawn_detached(command, cwd=str(Path.home()), env=env, shell=True)
    except OSError as e:
        return {"why": f"the wake command did not start ({e})"}
    return {"ok": True}


def _openbot(base, token, path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode("utf-8") if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8") or "null")


def wake(cfg, role, event, why):
    target = wake_target(cfg, role)
    if target is None:
        return None
    result = {"role": role, "ok": False}
    try:
        memo = json.loads(WAKE_FILE.read_text(encoding="utf-8"))
    except Exception:
        memo = {}
    # Only queueing comes in bursts. Every other handover must wake, each time:
    # skipping a second "changes" verdict once left a task waiting for the hourly check.
    last = memo.get("last", {}).get(f"{role}:{event}", 0)
    if event == "queued" and time.time() - last < WAKE_QUIET_SECONDS:
        return dict(result, ok=True, note="already woken for this a moment ago")
    name, routine_text = target
    if harness(cfg) == "command":
        r = run_wake_command(cfg, role, event, why, name, routine_text)
        if r.get("ok"):
            memo.setdefault("last", {})[f"{role}:{event}"] = time.time()
            WAKE_FILE.write_text(json.dumps(memo), encoding="utf-8")
        return dict(result, **r)
    if harness(cfg) != "openbot":
        return dict(result, why=f'unknown harness "{harness(cfg)}" in studio.config.json '
                                '(it must be "openbot", "command" or "none")')
    try:
        base = (automation_dir() / "url").read_text(encoding="utf-8").strip()
        token = (automation_dir() / "token").read_text(encoding="utf-8").strip()
    except OSError:
        return dict(result, why="OpenBot is not running, or no agent has Local scripts turned on")
    if urllib.parse.urlparse(base).hostname != "127.0.0.1":
        return dict(result, why="OpenBot's script address is not on this computer")
    try:
        ids = memo.get("ids", {}).get(role)
        for attempt in (1, 2):
            if not ids:
                agents = _openbot(base, token, "/v1/agents")
                agent = next((a for a in agents if str(a.get("name", "")).lower() == name.lower()), None)
                if not agent:
                    return dict(result, why=f"Local scripts is not turned on for the agent '{name}'")
                routine = next((r for r in agent.get("routines") or []
                                if routine_text.lower() in str(r.get("name", "")).lower()), None)
                if not routine:
                    return dict(result, why=f"'{name}' has no routine whose name contains '{routine_text}'")
                ids = [agent["id"], routine["id"]]
            try:
                _openbot(base, token, f"/v1/agents/{ids[0]}/routines/{ids[1]}/run", {"payload": why})
                break
            except urllib.error.HTTPError as e:
                if e.code == 404 and attempt == 1:
                    ids = None  # the agent or routine was recreated: look it up again
                    continue
                raise
        memo.setdefault("ids", {})[role] = ids
        memo.setdefault("last", {})[f"{role}:{event}"] = time.time()
        WAKE_FILE.write_text(json.dumps(memo), encoding="utf-8")
        return dict(result, ok=True)
    except Exception as e:
        return dict(result, why=f"OpenBot did not take the request ({e})")


# ------------------------------------------------- a refused submit must not strand a task
# A refused `submit` goes back to the Coder that ran it. If that run has ended, no
# handover follows and the task waits for the hourly check (a task once sat 17
# minutes after a test timed out). So a refused submit leaves a small detached
# watcher behind: if nothing has touched the task for a while, it wakes the Coder.
NUDGE_AFTER, NUDGE_QUIET, NUDGE_CHECKS = 600, 480, 3  # seconds, seconds, tries
LAST_REFUSAL = TASKS / ".last_refusal.txt"


def nudge_times(cfg):
    try:  # tests shorten the wait: "after,quiet"
        after, quiet = (float(x) for x in os.environ["STUDIO_NUDGE_SECONDS"].split(","))
        return after, quiet
    except (KeyError, ValueError):
        after = float(cfg.get("refused_submit_nudge_minutes", NUDGE_AFTER / 60)) * 60
        return after, min(NUDGE_QUIET, after * 0.8)


def task_mark(state):
    return "{phase}/{resumes}/{verify_failures}/{review_rounds}".format(**{
        k: state.get(k) for k in ("phase", "resumes", "verify_failures", "review_rounds")})


def worktree_last_touched(wt):
    newest = 0.0
    for folder, dirs, files in os.walk(wt):
        dirs[:] = [d for d in dirs if d not in (".godot", ".git", "__pycache__")]
        for name in files:
            try:
                newest = max(newest, os.stat(os.path.join(folder, name)).st_mtime)
            except OSError:
                pass
    return newest


def spawn_nudge(cfg, state, message):
    """After a refused submit: start the watcher. Returns True if it was started."""
    after, _ = nudge_times(cfg)
    if after <= 0 or not can_wake(cfg, "coder"):
        return False
    spawn_detached([sys.executable, str(Path(__file__).resolve()), "_nudge", state["slug"], task_mark(state)],
                   cwd=str(Path.home()))
    return True


def nudge(slug, mark):
    """The watcher process. Wakes the Coder only if the task has not moved and is quiet."""
    cfg = load_config()
    after, quiet = nudge_times(cfg)
    for _ in range(NUDGE_CHECKS):
        time.sleep(after)
        state = read_state()
        if not state or state.get("slug") != slug or task_mark(state) != mark:
            return  # resubmitted, resumed, failed or finished: someone is on it
        if BUSY.exists() or time.time() - worktree_last_touched(state.get("worktree", "")) < quiet:
            continue  # the Coder is still working on it
        said = last_refusal()[:1500]
        r = wake(cfg, "coder", "refused",
                 f"Task {slug} had a `submit` refused and nothing has touched it since. Pick it up again: "
                 f"fix the cause, then `submit` once in the foreground. The refusal said: {said}")
        log(f"wake coder after a refused submit left {slug} idle: "
            + ("ok" if r and r.get("ok") else (r or {}).get("why", "not woken")))
        return


def last_refusal():
    try:
        return LAST_REFUSAL.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def cmd_wait(cfg, args):
    """Block until no gate command is running, then say where the task stands.

    For a Coder whose `submit` outlived its tool call: the agent's tools cap one
    command at about 10 minutes and the test suite can take longer. Ending the
    run instead strands the task, because nothing wakes the agent when a
    background command finishes. Unlike `next`, this never counts as a resume."""
    deadline = time.time() + max(0.0, float(args.minutes)) * 60
    while BUSY.exists() and time.time() < deadline:
        time.sleep(2)
    if BUSY.exists():
        return {"ok": True, "action": "wait_more",
                "message": "A gate command (your `submit`) is still running. Run `wait` again. Do not end "
                           "the run and do not start another `submit`."}
    state = read_state()
    if not state:
        return {"ok": True, "action": "idle", "message": "No task is in progress any more. Run `next`."}
    view = {"ok": True, "slug": state["slug"], "phase": state.get("phase"), "worktree": state.get("worktree")}
    if state.get("phase") == "review":
        view.update(action="wait_for_review",
                    message=f"{state['slug']} is submitted and waiting for QA. Reply that it is ready for "
                            "review and end the run.")
    elif state.get("phase") == "approved":
        view.update(action="finish", message="QA approved this task but the merge did not complete. Run `finish`.")
    elif last_refusal():
        view.update(action="fix", message="Your last `submit` was refused. It said:\n\n" + last_refusal()
                    + "\n\nCorrect it, then `submit` again.")
    else:
        view.update(action="work", message="No `submit` is running and the task is not submitted. Carry on, "
                                           "then `submit`.")
    return view


def coder_has_work(cfg):
    state = read_state()
    if state:
        return state.get("phase") in ("changes", "approved")
    return not STOP.exists() and lock_owner(cfg) is None and next_task() is not None


def wake_after(cfg, cmd, out):
    """Who to wake after a command, from what it did."""
    action, slug = out.get("action"), out.get("slug") or ""
    todo = []
    if action == "wait_for_review":
        todo.append(("qa", f"Task {slug} is waiting for review."))
    elif action == "changes" and out.get("ok"):
        todo.append(("coder", f"QA asked for changes on task {slug}."))
    elif action in ("done", "failed"):
        todo.append(("producer", f"Task {slug} was merged." if action == "done"
                     else f"Task {slug} failed: {str(out.get('reason', ''))[:200]}"))
        if coder_has_work(cfg):
            todo.append(("coder", "The next task in the queue is ready to start."))
    elif action in ("queued", "requeued") and not out.get("path", "").startswith("tasks/backlog/"):
        if coder_has_work(cfg):
            todo.append(("coder", f"Task {slug} was queued and nothing is in progress."))
    woke = []
    for role, why in todo:
        r = wake(cfg, role, action, why)
        if r:
            woke.append(r)
            log(f"wake {role} after {cmd}/{action}: " + (r.get("note") or ("ok" if r["ok"] else r.get("why", ""))))
    return woke


def cmd_status(cfg, args):
    state = read_state()
    owner = lock_owner(cfg)
    q = queue()
    todo = for_producer()
    out = {"ok": True, "action": "status", "repo": str(REPO),
           "lock": ({"repo": owner.get("repo"), "task": owner.get("task"), "ours": is_ours(owner)}
                    if owner else None),
           "task": ({"slug": state["slug"], "phase": state.get("phase"), "worktree": state.get("worktree"),
                     "resumes": state.get("resumes"), "review_rounds": state.get("review_rounds"),
                     "verify_failures": state.get("verify_failures"), "started": state.get("started")}
                    if state else None),
           "stop_file": STOP.exists(),
           "questions": {"open": [s for s, st in question_sets() if st == "open"],
                         "answered_not_recorded": [s for s, st in question_sets() if st == "sent"]},
           "queue": [{"name": n, "priority": p, "waiting_on": m} for p, n, _, m in q],
           "failed": sorted(d.name for d in FAILED.iterdir() if d.is_dir()) if FAILED.exists() else [],
           # What ended and the Producer has not processed. "failed" above is every failed task there is.
           "for_producer": todo,
           "completed": (len([ln for ln in (COMPLETED / "INDEX.md").read_text(encoding="utf-8").splitlines()
                              if ln.startswith("- **")]) if (COMPLETED / "INDEX.md").exists() else 0)}
    out["message"] = (f"{len(q)} queued, "
                      + (f"{state['slug']} in phase {state.get('phase')}" if state else "no task in progress")
                      + (", STOP file present" if STOP.exists() else "")
                      + (f", for the Producer to process: {len(todo['merged'])} merged, {len(todo['failed'])} failed"
                         if todo["merged"] or todo["failed"] else ""))
    return out


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "_hold":
        hold(sys.argv[2], int(sys.argv[3]))
        return 0
    if len(sys.argv) >= 4 and sys.argv[1] == "_nudge":
        nudge(sys.argv[2], sys.argv[3])
        return 0
    ap = argparse.ArgumentParser(description="Task gate for a studio game repo.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("next"); p.add_argument("--role", choices=("coder", "qa"), default="coder")
    p = sub.add_parser("start"); p.add_argument("slug", nargs="?")
    sub.add_parser("submit")
    p = sub.add_parser("verdict"); p.add_argument("verdict", choices=("pass", "changes"))
    p.add_argument("--notes", default=""); p.add_argument("--notes-file", default="")
    sub.add_parser("finish")
    p = sub.add_parser("fail"); p.add_argument("--reason", default="")
    p = sub.add_parser("retry"); p.add_argument("slug")
    p = sub.add_parser("queue"); p.add_argument("file"); p.add_argument("--backlog", action="store_true")
    p = sub.add_parser("ask"); p.add_argument("slug"); p.add_argument("file")
    p = sub.add_parser("answers"); p.add_argument("slug", nargs="?")
    p.add_argument("--file", default=""); p.add_argument("--show", action="store_true")
    p.add_argument("--open", action="store_true")
    p = sub.add_parser("commit"); p.add_argument("-m", "--message", default=""); p.add_argument("paths", nargs="+")
    p = sub.add_parser("lock-run"); p.add_argument("--label", default="")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p = sub.add_parser("processed"); p.add_argument("slugs", nargs="+")
    sub.add_parser("status")
    p = sub.add_parser("wait"); p.add_argument("--minutes", default="9")
    args = ap.parse_args()
    if args.cmd == "lock-run" and args.command and args.command[0] == "--":
        args.command = args.command[1:]

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    handlers = {"next": cmd_next, "start": cmd_start, "submit": cmd_submit, "verdict": cmd_verdict,
                "finish": cmd_finish, "fail": cmd_fail, "retry": cmd_retry, "queue": cmd_queue,
                "ask": cmd_ask, "answers": cmd_answers, "commit": cmd_commit, "processed": cmd_processed, "lock-run": cmd_lock_run,
                "status": cmd_status,
                "wait": cmd_wait}
    code = 0
    try:
        cfg = load_config()
        for d in (NEW, INPROGRESS, COMPLETED, FAILED):
            d.mkdir(parents=True, exist_ok=True)
        if args.cmd in TURN_COMMANDS:
            take_turn(cfg, args.cmd)
        try:
            if args.cmd in TURN_COMMANDS or args.cmd == "next":  # every run of a role starts with one of these
                clear_leftover_worktrees(cfg)
            out = handlers[args.cmd](cfg, args)
        finally:
            if args.cmd in TURN_COMMANDS:
                end_turn()
        if not out.get("ok", True):
            code = 1
        if args.cmd in ("submit", "verdict", "finish", "fail", "next", "queue", "retry"):
            try:
                woke = wake_after(cfg, args.cmd, out)
                if woke:
                    out["woke"] = woke
            except Exception as e:  # waking is a convenience; the command already did its job
                log(f"WARN: wake after {args.cmd} failed: {e!r}")
    except Refused as e:
        out = {"ok": False, "action": e.extra.pop("action", "refused"), "message": str(e)}
        out.update(e.extra)
        code = e.code
        if args.cmd == "submit":  # record it, and make sure the task is not left waiting
            try:
                state = read_state()
                if state and state.get("phase") in ("working", "changes"):
                    first = (str(e).strip().splitlines() or [""])[0][:300]
                    log(f"Submit REFUSED for {state['slug']} ({out['action']}): {first}")
                    LAST_REFUSAL.write_text(str(e), encoding="utf-8")
                    if spawn_nudge(cfg, state, str(e)):
                        out["watching"] = ("If this task is left untouched, the Coder is woken again in about "
                                           f"{round(nudge_times(cfg)[0] / 60) or 1} minutes.")
            except Exception as e2:
                log(f"WARN: could not set up the wake after a refused submit: {e2!r}")
    except PermissionError as e:  # a file stayed in use past the wait, or really cannot be written
        log(f"ERROR in {args.cmd}: {e!r}")
        out = {"ok": False, "action": "error",
               "message": f"studio_task.py could not use a file in `{args.cmd}`: {e}. Another program may have had it "
                          f"open, or it cannot be read or written. Run `{args.cmd}` once more. If that run does "
                          f"anything but succeed, stop and report this to the Producer with both messages; "
                          f"do not work around it. The command may have done part of its work the first time."}
        code = 1
    except Exception as e:  # a bug or a broken repo: say so plainly, never half-finish silently
        log(f"ERROR in {args.cmd}: {e!r}")
        out = {"ok": False, "action": "error",
               "message": f"studio_task.py hit an unexpected error in `{args.cmd}`: {e}. "
                          "Stop and report this to the Producer; do not work around it."}
        code = 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
