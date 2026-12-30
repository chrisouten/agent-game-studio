#!/usr/bin/env python3
"""Bring an existing game's task gate up to the kit's, and say which role files differ.

    py -3 upgrade_game.py <repo>                      what differs. Changes nothing.
    py -3 upgrade_game.py <repo> --apply              copy the kit's gate in and commit it
    py -3 upgrade_game.py <repo> --apply --replace-all
    py -3 upgrade_game.py <repo> --slug <slug> [--agents <folder>]

new_game.py gives a game its own copy of the gate: tools/studio/studio_task.py,
the git hooks beside it and studio.config.json. A later change to the kit's
copy (scaffold/common/tools/studio/) does not reach that game. This script
compares the two and, with --apply, copies the kit's files in.

The gate's files. Each is one of:
  same       nothing to do
  untracked  the game has the kit's copy, and git does not track it
  missing    the game does not have it
  behind     the game's copy is one the kit had at an earlier commit
  changed    the game's copy is not one this kit has had: someone edited it in
             the game, or it comes from a kit older than this one's history,
             or the kit here has no history to look in (a zip, a shallow clone)
--apply copies in the files that are missing or behind. A changed file stops
it, and nothing is copied, until you pass --replace-all.

studio.config.json. The game's values are kept. A key the kit's template has
and the game's file does not is added with the template's value, where the
script can work that value out: "lock_path" needs the game's slug. A key
only the game has is left alone. Two defaults keep a game doing what it does
today: a game with no "engine" is a Godot one, and a game with no "harness"
gets "openbot", which is what its gate does with the key missing. Any other
added key takes effect as the template has it, so read the report first.

Run it on the checkout the game's gate runs in: that is where a task in
progress shows. --apply refuses, and changes nothing, while a task is in
progress or the game holds its lock, when the checkout is not on the base
branch, when tools/studio/ or the index has uncommitted changes, and when
the kit's own copy of the gate has uncommitted changes. While it works it
holds the gate's turn marker, which start, submit, verdict, finish and fail
wait for. The gate's other commands (queue, ask, answers, commit, retry,
processed) do not wait: one that runs at the same moment makes its own
commit, and if git is busy for more than a few seconds the upgrade gives up.
It commits on the
base branch the way a person does (README, "By hand"), and turns the hooks
on for that checkout if they are off. If anything fails, the files are put
back, and the message says so or says what could not be.

Role files. With the game's slug (--slug, or the list of games in the shared
folder knows the repo), the script renders the role files as the kit has them
now and compares them with the copies it can find: the team folder
(<shared>/<slug>/team), the runner's workspaces, and every AGENTS.md under a
folder given with --agents that starts with a role's own first line. That
line holds the game's name and the role, so another game of the same name
matches too. It only reports. It never copies a role file.

Prints one JSON object. Exit code 1 on any refusal.
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(KIT))
import engines     # noqa: E402
import kit_config  # noqa: E402

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
KIT_GATE = engines.COMMON / "tools" / "studio"
GATE = "tools/studio"
CONFIG = GATE + "/studio.config.json"
HOOKS = GATE + "/hooks"
NOT_COPIED = ("studio.config.json", "studio.log", "studio.log.1")
FILL_RE = re.compile(r"\{\{[A-Z_]+\}\}")
COMMIT_RE = re.compile(r"^([0-9a-f]{7,40})\t(\d{4}-\d\d-\d\d)$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
WALK_DEPTH = 4
PATIENCE = 6  # seconds to wait for another git command in the game to finish


class Stop(Exception):
    """A refusal. The message is for the person at the keyboard."""


def git(folder, *args, env=None, data=None):
    return subprocess.run(["git", *args], cwd=str(folder), capture_output=True, env=env, input=data,
                          creationflags=NO_WINDOW)


def git_patient(folder, *args, env=None):
    """A git command that changes the index. Another command in the game (the
    gate's queue, ask, answers, commit or processed) may hold the index for a moment, so
    try again for a few seconds before giving up."""
    deadline = time.monotonic() + PATIENCE
    while True:
        r = git(folder, *args, env=env)
        if r.returncode == 0 or b"index.lock" not in (r.stderr or b"") or time.monotonic() > deadline:
            return r
        time.sleep(0.25)


def said(result):
    return (result.stdout or b"").decode("utf-8", "replace").strip()


def complaint(result):
    return ((result.stderr or b"") + (result.stdout or b"")).decode("utf-8", "replace").strip()[:400]


def norm(data):
    """A text file's bytes with one kind of line ending, so a checkout's
    setting is not a difference. Anything else is left as it is."""
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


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


# ------------------------------------------------------------- the gate's files
def kit_state():
    """What kind of copy of the kit this is: its commit, how much history it
    has, and any change to its own gate that is not committed."""
    top = git(KIT, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(said(top)).resolve() != KIT:
        return {"folder": str(KIT), "commit": None, "history": "none"}  # a zip, or a folder inside another repo
    status = git(KIT, "status", "--porcelain", "--", KIT_GATE.relative_to(KIT).as_posix())
    return {"folder": str(KIT), "commit": said(git(KIT, "rev-parse", "--short", "HEAD")) or None,
            "history": "shallow" if said(git(KIT, "rev-parse", "--is-shallow-repository")) == "true" else "full",
            "uncommitted_gate_changes": [line[3:].strip() for line in
                                         (status.stdout or b"").decode("utf-8", "replace").splitlines() if line.strip()]}


def kit_files(kit):
    """The files a game gets under tools/studio/, as (path in the game, file in the kit)."""
    found = []
    if kit["history"] != "none":
        listed = git(KIT, "ls-files", "--", KIT_GATE.relative_to(KIT).as_posix())
        found = [KIT / line for line in said(listed).splitlines()]
    if not found:
        found = [f for f in sorted(KIT_GATE.rglob("*")) if "__pycache__" not in f.parts and f.suffix != ".pyc"]
    return [(GATE + "/" + f.relative_to(KIT_GATE).as_posix(), f) for f in sorted(found)
            if f.is_file() and f.name not in NOT_COPIED]


def kit_had(data, rel):
    """The commit that brought one version of a gate file into the kit, as
    (commit, date), or None. Looked up by content, so a version that arrived
    through a merge or sat in an older folder is found too. It counts only
    where the kit had that content as this same gate file: the kit has other
    files, an empty one among them, that a game's copy must not match."""
    oid = said(git(KIT, "hash-object", "-t", "blob", "--stdin", data=data))
    if not oid or not data.strip():
        return None
    log = git(KIT, "log", f"--find-object={oid}", "--format=%h%x09%cs", "--name-only", "--", "scaffold")
    if log.returncode != 0:  # git has no such object: the kit never held this version
        return None
    tail = "/" + rel  # scaffold/tools/studio/... before the engines, scaffold/common/tools/studio/... since
    found, commit = [], None
    for line in said(log).splitlines():
        m = COMMIT_RE.match(line)
        if m:
            commit = m.groups()
        elif commit and ("/" + line.strip()).endswith(tail):
            found.append(commit)
    return found[-1] if found else None


def line_counts(have, want):
    """How many lines the kit's copy adds and takes away."""
    a = have.decode("utf-8", "replace").splitlines()
    b = want.decode("utf-8", "replace").splitlines()
    added = removed = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("replace", "delete"):
            removed += i2 - i1
        if op in ("replace", "insert"):
            added += j2 - j1
    return {"added": added, "removed": removed}


def file_report(repo, rel, kit_file, kit, tracked):
    want = norm(kit_file.read_bytes())
    path = repo / rel
    if not path.is_file():
        return {"path": rel, "state": "missing"}
    have = norm(path.read_bytes())
    if have == want:
        return {"path": rel, "state": "same" if rel in tracked else "untracked"}
    out = {"path": rel, "state": "changed", "lines": line_counts(have, want)}
    if rel not in tracked:
        out["untracked"] = True
    if kit["history"] == "none":
        out["why"] = "the kit here is not a git checkout, so it has no history to look for this copy in"
        return out
    was = kit_had(have, rel)
    if was:
        out.update(state="behind", kit_commit=was[0], kit_date=was[1])
    elif kit["history"] == "shallow":
        out["why"] = "the kit here is a shallow clone, and this copy is not in the history it has"
    else:
        out["why"] = "this copy is not one the kit's history has"
    return out


def hook_modes(repo, hooks):
    """The kit's hooks that the game's git does not have marked as programs. Git runs a hook only when it is."""
    listed = git(repo, "ls-files", "-s", "--", *hooks) if hooks else None
    plain = []
    for line in said(listed).splitlines() if listed else []:
        meta, _, path = line.partition("\t")
        if meta.split()[:1] != ["100755"]:
            plain.append(path)
    return plain


def hooks_on(repo):
    value = said(git(repo, "config", "--get", "core.hooksPath"))
    try:
        return bool(value) and (repo / value).resolve() == (repo / HOOKS).resolve()
    except OSError:
        return False


# ------------------------------------------------------------------- the config
def template_fills(repo, cfg, slug):
    engine = str(cfg.get("engine") or engines.DEFAULT)  # no engine recorded: made before there were templates
    fills = {"{{GAME_NAME}}": str(cfg.get("project_name") or repo.name), "{{REPO_DIR}}": repo.name,
             "{{ENGINE}}": engine, "{{HARNESS}}": "openbot"}  # what the gate does with no "harness"
    missing = {}
    if slug:
        fills["{{GAME_SLUG}}"] = slug
    else:
        missing["{{GAME_SLUG}}"] = "it needs the game's slug: pass --slug"
    try:
        spec = engines.load(engine)
        fills["{{WORKTREE_INIT_CMD}}"] = spec["worktree_init_cmd"]
        fills["{{VERIFY_CMD}}"] = spec["verify_cmd"]
        fills["{{WORKTREE_INIT_CMD_POSIX}}"] = spec["worktree_init_cmd_posix"]
        fills["{{VERIFY_CMD_POSIX}}"] = spec["verify_cmd_posix"]
    except ValueError:
        for key in ("{{WORKTREE_INIT_CMD}}", "{{VERIFY_CMD}}", "{{WORKTREE_INIT_CMD_POSIX}}", "{{VERIFY_CMD_POSIX}}"):
            missing[key] = f'the kit has no engine template "{engine}" to take it from'
    return fills, missing


def filled(value, fills, missing):
    """A template value with its placeholders filled in, or (None, why not)."""
    if isinstance(value, str):
        for mark in FILL_RE.findall(value):
            if mark not in fills:
                return None, missing.get(mark, f"the kit's template has {mark} there, which this script cannot fill in")
            value = value.replace(mark, fills[mark])
        return value, ""
    if isinstance(value, list):
        out = []
        for item in value:
            item, why = filled(item, fills, missing)
            if why:
                return None, why
            out.append(item)
        return out, ""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            item, why = filled(item, fills, missing)
            if why:
                return None, why
            out[key] = item
        return out, ""
    return value, ""


def config_report(repo, cfg, slug):
    template = json.loads((KIT_GATE / "studio.config.json").read_text(encoding="utf-8-sig"))
    fills, missing = template_fills(repo, cfg, slug)
    add, cannot = {}, {}
    for key, value in template.items():
        if key in cfg:
            continue
        value, why = filled(value, fills, missing)
        if why:
            cannot[key] = why
        else:
            add[key] = value
    return {"add": add, "cannot_add": cannot, "only_in_game": [k for k in cfg if k not in template]}, list(template)


def with_keys(text, cfg, order, add):
    """The config file's text with the keys in `add` put in, each after the key
    the kit's template has before it. The rest of the file stays as it is. A
    file that is not laid out one key to a line is written out again whole."""
    want = dict(cfg, **add)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    here = set(cfg)

    def entry_at(key):
        for n, line in enumerate(lines):
            m = re.match(r'^(\s*)"%s"\s*:\s*(.+?)(,?)\s*$' % re.escape(key), line)
            if m:
                try:
                    json.loads(m.group(2))
                except ValueError:
                    return None  # the value runs over several lines
                return n, m.group(1), bool(m.group(3))
        return None

    try:
        for key in [k for k in order if k in add]:
            before = [k for k in order[:order.index(key)] if k in here]
            item = f'"{key}": {json.dumps(add[key], ensure_ascii=False)}'
            if before:
                at = entry_at(before[-1])
                if at is None:
                    raise ValueError(before[-1])
                n, indent, comma = at
                if not comma:  # it was the last key: it gets the comma, the new one does not
                    lines[n] = lines[n].rstrip() + ","
                lines.insert(n + 1, indent + item + ("," if comma else ""))
            else:
                n = next(i for i, line in enumerate(lines) if line.strip() == "{")
                lines.insert(n + 1, "  " + item + ("," if here else ""))
            here.add(key)
        new = newline.join(lines)
        if json.loads(new) != want:
            raise ValueError("layout")
        return new
    except (ValueError, StopIteration):
        whole = {k: want[k] for k in order if k in want}
        whole.update({k: v for k, v in want.items() if k not in whole})
        return (json.dumps(whole, indent=2, ensure_ascii=False) + "\n").replace("\n", newline)


# ----------------------------------------------------------- is the game at rest
def lock_file(repo, cfg):
    p = cfg.get("lock_path", "")
    return Path(os.path.expandvars(os.path.expanduser(p))) if p else repo / "tasks" / ".lock"


def at_work(repo, cfg):
    """Why the gate must not be replaced right now. Empty when the game is at rest."""
    reasons = []
    tasks = repo / "tasks"
    state = tasks / ".studio_state.json"
    if state.exists():
        try:
            s = json.loads(state.read_text(encoding="utf-8"))
            reasons.append(f"the task {s.get('slug')} is in progress (phase: {s.get('phase')})")
        except (OSError, ValueError, AttributeError):
            reasons.append("tasks/.studio_state.json is there and cannot be read, so a task may be in progress")
    else:
        briefs = sorted(p.name for p in (tasks / "inprogress").glob("*.md")) if (tasks / "inprogress").is_dir() else []
        if briefs:
            reasons.append("tasks/inprogress/ holds " + ", ".join(briefs))
    try:
        info = json.loads(lock_file(repo, cfg).read_text(encoding="utf-8"))
        if pid_alive(info.get("pid")) and Path(info.get("repo", "")).resolve() == repo:
            reasons.append(f"the game holds its lock ({info.get('task') or 'no task named'})")
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return reasons


def take_turn(repo):
    """Hold the gate's own turn marker, so no start, submit, verdict, finish or
    fail runs while the files change. Those commands wait for it."""
    busy = repo / "tasks" / ".gate_busy"
    for _ in range(2):
        try:
            fd = os.open(str(busy), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "cmd": "upgrade", "started": datetime.now(timezone.utc).isoformat()}, f)
            return busy
        except FileExistsError:
            try:
                info = json.loads(busy.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                info = None
            if isinstance(info, dict) and not pid_alive(info.get("pid")):
                busy.unlink(missing_ok=True)  # left by a command that died, as the gate itself treats it
                continue
            cmd = info.get("cmd", "?") if isinstance(info, dict) else "?"
            raise Stop(f"A gate command (`{cmd}`) is running in this game right now. Nothing was changed. "
                       "Run this again when it has ended.")
        except OSError as e:
            raise Stop(f"The game's tasks/ folder could not be written to ({e}). Nothing was changed.")
    raise Stop("Another gate command keeps starting in this game. Nothing was changed. Run this again.")


def release(busy):
    """Give the turn marker back. A gate command that is waiting may have it open for a moment."""
    for _ in range(40):
        try:
            busy.unlink(missing_ok=True)
            return
        except OSError:
            time.sleep(0.05)


def checkout_problems(repo, cfg):
    top = git(repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(said(top)).resolve() != repo:
        return [f"{repo} is not the top folder of a git checkout"]
    problems = []
    base = said(git(repo, "config", "--get", "studio.base")) or str(cfg.get("base_branch") or "main")
    branch = said(git(repo, "symbolic-ref", "--quiet", "--short", "HEAD"))
    if branch != base:
        problems.append(f"the checkout is on {branch or 'no branch'}, not {base}")
    status = git(repo, "status", "--porcelain", "--untracked-files=no", "--", GATE)
    dirty = [line[3:].strip() for line in (status.stdout or b"").decode("utf-8", "replace").splitlines() if line.strip()]
    if dirty:
        problems.append("tools/studio/ has uncommitted changes: " + ", ".join(dirty))
    if git(repo, "diff", "--cached", "--quiet").returncode != 0:
        problems.append("the checkout has staged changes that are not committed")
    return problems


# ------------------------------------------------------------------------ apply
def write_whole(path, data):
    """Write a file so that no program ever reads half of it."""
    tmp = path.with_name(path.name + ".upgrading")
    try:
        tmp.write_bytes(data)
        if os.name != "nt" and path.exists():
            shutil.copymode(path, tmp)  # where a file's own mode makes it a program, a hook stays one
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def apply(repo, cfg, kit, files, config, order, config_text):
    """Copy the kit's files in and commit them. Returns what it did. On any
    failure it puts the game's files back and raises Stop, which says whether
    that worked."""
    env = dict(os.environ, STUDIO_TASK="1")  # a person's commit to the base branch, as README "By hand" describes
    source = dict(kit_files(kit))
    hooks = [rel for rel in source if rel.startswith(HOOKS + "/")]
    originals, wrote, created = {}, [], []

    def put_back(why):
        left = []
        for rel in wrote:
            try:
                if rel in created:
                    (repo / rel).unlink(missing_ok=True)
                elif (repo / rel).read_bytes() != originals[rel]:  # the write that failed changed nothing
                    write_whole(repo / rel, originals[rel])
            except OSError as e:
                left.append(f"{rel} ({e})")
        if said(git(repo, "diff", "--cached", "--name-only", "--", GATE)):
            back = git_patient(repo, "reset", "-q", "--", GATE, env=env)
            if back.returncode != 0:
                left.append(f"what git has staged under {GATE}/ ({complaint(back)[:160]})")
        if left:
            raise Stop(f"{why} Not everything could be put back: {', and '.join(left)}. Run `git status` in the "
                       f"game and restore {GATE}/ from its last commit before any task runs.")
        raise Stop(f"{why} The game's files were put back as they were.")

    try:
        add = [f["path"] for f in files if f["state"] == "untracked"]
        try:
            for f in files:
                rel, path = f["path"], repo / f["path"]
                if f["state"] in ("same", "untracked"):
                    continue
                raw = source[rel].read_bytes()
                data, text, hook = norm(raw), b"\0" not in raw, rel.startswith(HOOKS + "/")
                if path.is_file():
                    originals[rel] = path.read_bytes()
                    # A hook is read by sh and needs \n. Any other text keeps the line endings the game has it in.
                    if text and not hook and b"\r\n" in originals[rel]:
                        data = data.replace(b"\n", b"\r\n")
                else:
                    created.append(rel)
                    if text and rel.lower().endswith((".cmd", ".bat")):
                        data = data.replace(b"\n", b"\r\n")
                path.parent.mkdir(parents=True, exist_ok=True)
                wrote.append(rel)
                write_whole(path, data)
            if config["add"]:
                originals[CONFIG] = (repo / CONFIG).read_bytes()
                wrote.append(CONFIG)
                write_whole(repo / CONFIG, with_keys(config_text, cfg, order, config["add"]).encode("utf-8"))
            if os.name != "nt":
                for rel in hooks:
                    os.chmod(repo / rel, 0o755)
        except OSError as e:
            put_back(f"A file under {GATE}/ could not be written ({e}).")

        add += wrote
        if add:
            added = git_patient(repo, "add", "--", *add, env=env)
            if added.returncode != 0:
                put_back(f"git could not take the new files ({complaint(added)}).")
        marked = git_patient(repo, "update-index", "--chmod=+x", "--", *hooks, env=env)
        if marked.returncode != 0:
            put_back(f"git could not mark the hooks as programs ({complaint(marked)}).")

        def staged():
            return [p for p in said(git(repo, "diff", "--cached", "--name-only")).splitlines() if p.strip()]
        # The commit takes all that is staged. Another command's files must not ride along in it.
        deadline = time.monotonic() + PATIENCE
        others = [p for p in staged() if not p.startswith(GATE + "/")]
        while others and time.monotonic() < deadline:
            time.sleep(0.25)
            others = [p for p in staged() if not p.startswith(GATE + "/")]
        if others:
            put_back("Something else was staged in the game while this ran (" + ", ".join(others[:5]) + ").")

        out = {"files": add, "commit": None}
        if staged():
            message = ("Studio: upgrade the gate from the kit\n\n"
                       + (f"Kit commit {kit['commit']}.\n" if kit["commit"] else "")
                       + "".join(f"- {p}\n" for p in add)
                       + ("" if add else "- hooks marked as programs\n")
                       + ("- config keys added: " + ", ".join(config["add"]) + "\n" if config["add"] else ""))
            done = git_patient(repo, "commit", "-q", "-m", message, env=env)
            if done.returncode != 0:
                put_back(f"The commit failed ({complaint(done)}).")
            out["commit"] = said(git(repo, "rev-parse", "--short", "HEAD"))
    except Stop:
        raise
    except Exception as e:  # never leave a game half upgraded behind a traceback
        put_back(f"The upgrade hit an unexpected error ({e!r}).")

    settings = {}
    if not hooks_on(repo):
        git(repo, "config", "core.hooksPath", HOOKS)
        settings["core.hooksPath"] = HOOKS
    if not said(git(repo, "config", "--get", "studio.base")):
        base = str(cfg.get("base_branch") or "main")
        git(repo, "config", "studio.base", base)
        settings["studio.base"] = base
    if settings:
        out["git_settings"] = settings
    return out


# ------------------------------------------------------------------- role files
def first_line(text):
    return text.lstrip("\ufeff").replace("\r\n", "\n").split("\n", 1)[0].strip()


def agent_files(folder):
    """Every AGENTS.md a few folders deep under one folder."""
    found = []
    root = Path(folder)
    for here, dirs, names in os.walk(root):
        depth = len(Path(here).relative_to(root).parts)
        dirs[:] = [] if depth >= WALK_DEPTH else [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
        if "AGENTS.md" in names:
            found.append(Path(here) / "AGENTS.md")
    return sorted(found)


def find_game(shared, repo):
    """(slug, name) from the studio's list of games, by the repo's folder."""
    try:
        rows = json.loads((shared / "games.json").read_text(encoding="utf-8-sig")).get("games", [])
        for g in rows:
            if g.get("repo") and Path(g["repo"]).resolve() == repo:
                return g.get("slug"), g.get("name")
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return None, None


def roles_report(repo, cfg, kit, slug, name, agent_folders):
    shared = kit["shared_dir"] / slug
    try:
        team = json.loads((shared / "team" / "team.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        team = {}
    name = name or team.get("game") or str(cfg.get("project_name") or repo.name)
    harness = str(team.get("harness") or kit["harness"])
    tmp = Path(tempfile.mkdtemp(prefix="ags_upgrade_"))
    try:
        cmd = [sys.executable, str(KIT / "render_roles.py"), "--name", name, "--slug", slug, "--repo", str(repo),
               "--out", str(tmp), "--harness", harness]
        if team.get("provider"):
            cmd += ["--provider", str(team["provider"])]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=NO_WINDOW)
        try:
            rendered = json.loads(r.stdout)
        except ValueError:
            rendered = {"ok": False, "message": (r.stdout + r.stderr).strip()[:400]}
        if not rendered.get("ok"):
            return {"checked": False, "message": "render_roles.py stopped: " + str(rendered.get("message", ""))}
        fresh = {p.parent.name: norm(p.read_bytes()) for p in tmp.glob("*/AGENTS.md")}
        new_team = json.loads((tmp / "team.json").read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    game_roles = [r["role"] for r in new_team.get("roles", [])]
    copies = {role: [] for role in fresh}
    for role in fresh:
        for p in (shared / "team" / role / "AGENTS.md", shared / "workspaces" / role / "AGENTS.md"):
            if p.is_file():
                copies[role].append(p)
    heads = {first_line(data.decode("utf-8", "replace")): role for role, data in fresh.items()}
    unread = []
    for folder in agent_folders:
        if not Path(folder).is_dir():
            unread.append(str(folder))
            continue
        for p in agent_files(folder):
            try:
                role = heads.get(first_line(p.read_text(encoding="utf-8", errors="replace")))
            except OSError:
                continue
            if role and p.resolve() not in [c.resolve() for c in copies[role]]:
                copies[role].append(p)

    roles, differ, none = [], [], []
    for role in sorted(fresh, key=lambda r: (r not in game_roles, r)):
        rows = []
        for p in copies[role]:
            have = norm(p.read_bytes())
            row = {"where": str(p), "state": "current" if have == fresh[role] else "differs"}
            if row["state"] == "differs":
                row["lines"] = line_counts(have, fresh[role])
                differ.append(role)
            rows.append(row)
        if rows or role in game_roles:
            roles.append({"role": role, "copies": rows})
        if not rows and role in game_roles:
            none.append(role)
    out = {"checked": True, "game": name, "slug": slug, "harness": harness, "roles": roles}
    if unread:
        out["not_a_folder"] = unread
    if harness != kit["harness"]:
        out["note"] = (f'The team was made for the harness "{harness}", and the role files were compared for that '
                       f'one. kit.local.json now says "{kit["harness"]}".')
    behind = sorted(set(differ))
    if behind:
        py = "py -3" if os.name == "nt" else "python3"
        again = (f'{py} "{KIT / "tools" / "runner" / "setup_team.py"}" --name "{name}" --slug {slug} --repo "{repo}"'
                 if harness in ("command", "none") else
                 f'{py} "{KIT / "render_roles.py"}" --name "{name}" --slug {slug} --repo "{repo}" '
                 f'--out "{shared / "team"}" --harness {harness}')
        out["message"] = ("These roles have a copy that differs from what the kit renders now: "
                          + ", ".join(behind) + ".")
        out["next"] = (f"Run {again}. On the runner each workspace follows at the role's next run."
                       if harness in ("command", "none") else
                       f"Run {again}, then copy each role's AGENTS.md into its agent's workspace, "
                       "or ask the Game Manager to.")
    elif set(none) == set(game_roles):
        out["message"] = ("No copy of a role file was found to compare. Pass --agents with the folder the agents' "
                          "workspaces are under.")
    else:
        out["message"] = "Every copy found is what the kit renders now." + (
            " No copy was found for: " + ", ".join(none) + "." if none else "")
    return out


# ------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description="Bring a game's task gate up to the kit's, and compare its role files.")
    ap.add_argument("repo")
    ap.add_argument("--apply", action="store_true", help="copy the kit's files in and commit them")
    ap.add_argument("--replace-all", action="store_true",
                    help="with --apply: also replace a file that is not a version the kit has had")
    ap.add_argument("--slug", default="", help="the game's slug, for the role files and a missing lock_path")
    ap.add_argument("--name", default="", help="the game's name, if the team folder does not record it")
    ap.add_argument("--agents", action="append", default=[],
                    help="a folder to look under for the agents' own AGENTS.md copies (may be given twice)")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    def stop(message, **extra):
        print(json.dumps(dict(extra, ok=False, message=message), indent=2, ensure_ascii=False))
        return 1

    try:
        kit = kit_config.load()
    except ValueError as e:
        return stop(str(e))
    repo = Path(a.repo).resolve()
    config_path = repo / CONFIG
    if not config_path.is_file():
        return stop(f"{repo} is not a game made by new_game.py: it has no {CONFIG}.")
    try:
        config_text = config_path.read_bytes().decode("utf-8-sig")
        cfg = json.loads(config_text)
        if not isinstance(cfg, dict):
            raise ValueError("it must hold one JSON object")
    except (OSError, ValueError) as e:
        return stop(f"{config_path} cannot be read as the gate's settings: {e}. Nothing was changed.")

    slug, name = a.slug.strip(), a.name.strip()
    if slug and not SLUG_RE.match(slug):
        return stop(f'"{slug}" is not a slug: lowercase letters and digits, in words joined by hyphens.')
    if not slug:
        slug, listed = find_game(kit["shared_dir"], repo)
        slug, name = slug or "", name or listed or ""

    kit_is = kit_state()
    tracked = said(git(repo, "ls-files", "--", GATE)).splitlines()
    source = kit_files(kit_is)
    files = [file_report(repo, rel, f, kit_is, tracked) for rel, f in source]
    plain_hooks = hook_modes(repo, [rel for rel, _ in source if rel.startswith(HOOKS + "/")])
    config, order = config_report(repo, cfg, slug)
    ours = {f["path"] for f in files} | {CONFIG}
    resting = at_work(repo, cfg)
    todo = [f for f in files if f["state"] != "same"]
    changed = [f["path"] for f in files if f["state"] == "changed"]
    on = hooks_on(repo)
    out = {
        "ok": True, "repo": str(repo), "kit": kit_is,
        "gate": {"files": files, "only_in_game": sorted(p for p in tracked if p not in ours),
                 "hooks_not_marked_as_programs": plain_hooks, "hooks_on": on},
        "config": config,
        "at_work": resting,
    }
    work = bool(todo or config["add"] or plain_hooks or not on)

    if a.apply:
        if resting:
            return stop("The game is at work: " + ", and ".join(resting) + ". Nothing was changed. Run this again "
                        "when the task has ended, or pause the queue first (tasks/STOP) and wait for it.", **out)
        if kit_is.get("uncommitted_gate_changes"):
            return stop("The kit's own copy of the gate has changes that are not committed: "
                        + ", ".join(kit_is["uncommitted_gate_changes"]) + ". Nothing was changed. Commit or undo "
                        "them in the kit first, so the game gets a version the kit's history has.", **out)
        problems = checkout_problems(repo, cfg)
        if problems:
            return stop("The game's checkout is not ready: " + ", and ".join(problems) + ". Nothing was changed.",
                        **out)
        if changed and not a.replace_all:
            return stop("These files are not a version this kit has had, so they may hold changes made in the "
                        "game: " + ", ".join(changed) + ". Nothing was changed. Compare them with the kit's copies "
                        f"in {KIT_GATE}, then run this again with --replace-all to take the kit's.", **out)
        try:
            busy = take_turn(repo)
        except Stop as e:
            return stop(str(e), **out)
        try:
            resting = at_work(repo, cfg)  # again, now that no gate command can start one
            if resting:
                return stop("The game is at work: " + ", and ".join(resting) + ". Nothing was changed.", **out)
            out["applied"] = apply(repo, cfg, kit_is, files, config, order, config_text)
        except Stop as e:
            return stop(str(e), **out)
        finally:
            release(busy)
        did = out["applied"]
        if did["commit"]:
            out["message"] = (f"The gate was upgraded in commit {did['commit']} on the game's base branch. It goes "
                              "to the remote with the gate's next merge, or push it yourself.")
        elif did.get("git_settings"):
            out["message"] = "The gate's files were already the kit's. The hooks are now on for this checkout."
        else:
            out["message"] = "The gate is already the kit's. Nothing was changed."
        if config["cannot_add"]:
            out["message"] += " Some settings could not be added: see config, cannot_add."
    elif work:
        parts = []
        if todo:
            parts.append(f"{len(todo)} of the gate's {len(files)} files differ from the kit's or are not tracked.")
        if config["add"]:
            parts.append("The settings file lacks " + ", ".join(config["add"]) + ".")
        if plain_hooks:
            parts.append("Git does not have every hook marked as a program.")
        if not on:
            parts.append("The hooks are not on for this checkout.")
        out["message"] = " ".join(parts) + " Nothing was changed."
        out["next"] = ("Run this again with --apply" + (" --replace-all" if changed else "") + " to bring the game "
                       "up to the kit." + (" Read the changed files first: --replace-all overwrites them."
                                           if changed else ""))
        if kit_is.get("uncommitted_gate_changes"):
            out["next"] = ("Commit or undo the changes to the kit's own copy of the gate first ("
                           + ", ".join(kit_is["uncommitted_gate_changes"]) + "). " + out["next"])
    else:
        out["message"] = "The game's gate is the kit's. Nothing to do."
    if config["cannot_add"] and not a.apply:
        out["message"] += " Some settings the kit has could not be worked out: see config, cannot_add."

    if slug:
        out["roles"] = roles_report(repo, cfg, kit, slug, name, a.agents)
    else:
        out["roles"] = {"checked": False, "message": "Pass --slug to compare the role files too. The list of games "
                                                     "in the shared folder does not have this repo."}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
