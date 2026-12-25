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
  same      nothing to do
  missing   the game does not have it
  behind    the game's copy is one the kit had at an earlier commit
  changed   the game's copy is not one this kit has had: someone edited it in
            the game, or it comes from a kit older than this one's history, or
            the kit here is not a git checkout and has no history to look in
--apply copies in the files that are missing or behind. A changed file stops
it, and nothing is copied, until you pass --replace-all.

studio.config.json. The game's values are kept. A key the kit's template has
and the game's file does not is added with the template's value. A key only
the game has is left alone. The harness is the exception among the defaults:
a game with no "harness" gets "openbot", which is what its gate does today
with the key missing.

--apply refuses, and changes nothing, while a task is in progress, while the
game holds its lock or a gate command is running, when the checkout is not on
the base branch, and when tools/studio/ or the index has uncommitted changes.
It commits on the base branch the way a person does (README, "By hand"), and
turns the hooks on for that checkout if they are off. If the commit fails,
the files are put back.

Role files. With the game's slug (--slug, or the list of games in the shared
folder knows the repo), the script renders the role files as the kit has them
now and compares them with the copies it can find: the team folder
(<shared>/<slug>/team), the runner's workspaces, and every AGENTS.md under a
folder given with --agents that starts with a role's own first line. It only
reports. It never copies a role file.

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
WALK_DEPTH = 4


class Stop(Exception):
    """A refusal. The message is for the person at the keyboard."""


def git(folder, *args, env=None):
    return subprocess.run(["git", *args], cwd=str(folder), capture_output=True, env=env, creationflags=NO_WINDOW)


def said(result):
    return (result.stdout or b"").decode("utf-8", "replace").strip()


def complaint(result):
    return ((result.stderr or b"") + (result.stdout or b"")).decode("utf-8", "replace").strip()[:400]


def norm(data):
    """A file's bytes with one kind of line ending, so a checkout's setting is not a difference."""
    return data.replace(b"\r\n", b"\n")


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
def kit_files():
    """The files a game gets under tools/studio/, as (path in the game, file in the kit)."""
    listed = git(KIT, "ls-files", "--", KIT_GATE.relative_to(KIT).as_posix())
    if listed.returncode == 0 and said(listed):
        found = [KIT / line for line in said(listed).splitlines()]
    else:  # the kit is not a git checkout
        found = [f for f in sorted(KIT_GATE.rglob("*")) if f.is_file()
                 and "__pycache__" not in f.parts and f.suffix != ".pyc"]
    return [(GATE + "/" + f.relative_to(KIT_GATE).as_posix(), f) for f in sorted(found)
            if f.is_file() and f.name not in NOT_COPIED]


def kit_versions(kit_file):
    """What the kit's history has for one file, newest first: (commit, date,
    bytes). None when there is no history to read."""
    rel = kit_file.relative_to(KIT).as_posix()
    log = git(KIT, "log", "--follow", "--format=%h%x09%cs", "--name-only", "--", rel)
    if log.returncode != 0:
        return None
    versions, commit = [], None
    for line in said(log).splitlines():
        line = line.strip()
        if not line:
            continue
        m = COMMIT_RE.match(line)
        if m:
            commit = m.groups()
        elif commit:  # the file's path at that commit: --follow goes through a rename
            blob = git(KIT, "cat-file", "blob", f"{commit[0]}:{line}")
            if blob.returncode == 0:
                versions.append((commit[0], commit[1], norm(blob.stdout)))
            commit = None
    return versions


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


def file_report(repo, rel, kit_file):
    want = norm(kit_file.read_bytes())
    path = repo / rel
    if not path.is_file():
        return {"path": rel, "state": "missing"}
    have = norm(path.read_bytes())
    if have == want:
        return {"path": rel, "state": "same"}
    out = {"path": rel, "state": "changed", "lines": line_counts(have, want)}
    versions = kit_versions(kit_file)
    if versions is None:
        out["why"] = "the kit here is not a git checkout, so it has no history to look for this copy in"
        return out
    for n, (commit, date, data) in enumerate(versions):
        if data == have:
            out.update(state="behind", kit_commit=commit, kit_date=date,
                       changes_since=n + (0 if versions[0][2] == want else 1))
            return out
    out["why"] = "this copy is not one the kit's history has"
    return out


def hook_modes(repo):
    """Hooks the game's git does not have marked as programs. Git runs a hook only when it is."""
    listed = git(repo, "ls-files", "-s", "--", HOOKS)
    plain = []
    for line in said(listed).splitlines():
        meta, _, path = line.partition("\t")
        if meta.split()[:1] != ["100755"]:
            plain.append(path)
    return plain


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
    except ValueError:
        for key in ("{{WORKTREE_INIT_CMD}}", "{{VERIFY_CMD}}"):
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
def apply(repo, cfg, files, config, order, config_text):
    """Copy the kit's files in and commit them. Returns what it did. Raises
    Stop with everything put back when the commit fails."""
    env = dict(os.environ, STUDIO_TASK="1")  # a person's commit to the base branch, as README "By hand" describes
    kit = dict(kit_files())
    wrote, created = [], []
    for f in files:
        if f["state"] == "same":
            continue
        path = repo / f["path"]
        data = norm(kit[f["path"]].read_bytes())
        if path.is_file():
            # A hook is read by sh and needs \n. Anything else keeps the line endings the game has it in.
            if not f["path"].startswith(HOOKS + "/") and b"\r\n" in path.read_bytes():
                data = data.replace(b"\n", b"\r\n")
        else:
            created.append(f["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        wrote.append(f["path"])
    if config["add"]:
        (repo / CONFIG).write_bytes(with_keys(config_text, cfg, order, config["add"]).encode("utf-8"))
        wrote.append(CONFIG)
    hooks = [rel for rel in kit if rel.startswith(HOOKS + "/")]
    if os.name != "nt":
        for rel in hooks:
            os.chmod(repo / rel, 0o755)

    def put_back(why):
        git(repo, "reset", "-q", "--", GATE, env=env)
        kept = [p for p in wrote if p not in created]
        if kept:
            git(repo, "checkout", "-q", "--", *kept, env=env)
        for rel in created:
            (repo / rel).unlink(missing_ok=True)
        raise Stop(f"{why} The game's files were put back as they were.")

    if wrote:
        added = git(repo, "add", "--", *wrote, env=env)
        if added.returncode != 0:
            put_back(f"git could not take the new files ({complaint(added)}).")
    marked = git(repo, "update-index", "--chmod=+x", "--", *hooks, env=env)
    if marked.returncode != 0:
        put_back(f"git could not mark the hooks as programs ({complaint(marked)}).")
    out = {"files": wrote, "commit": None}
    if git(repo, "diff", "--cached", "--quiet").returncode != 0:
        head = said(git(KIT, "rev-parse", "--short", "HEAD"))
        message = ("Studio: upgrade the gate from the kit\n\n"
                   + (f"Kit commit {head}.\n" if head else "")
                   + "".join(f"- {p}\n" for p in wrote)
                   + ("" if wrote else "- hooks marked as programs\n")
                   + ("- config keys added: " + ", ".join(config["add"]) + "\n" if config["add"] else ""))
        done = git(repo, "commit", "-q", "-m", message, env=env)
        if done.returncode != 0:
            put_back(f"The commit failed ({complaint(done)}).")
        out["commit"] = said(git(repo, "rev-parse", "--short", "HEAD"))
    settings = {}
    if said(git(repo, "config", "--get", "core.hooksPath")) != HOOKS:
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
               "--out", str(tmp), "--studio", "--harness", harness]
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
        again = (f'py -3 "{KIT / "tools" / "runner" / "setup_team.py"}" --name "{name}" --slug {slug} --repo "{repo}"'
                 if harness in ("command", "none") else
                 f'py -3 "{KIT / "render_roles.py"}" --name "{name}" --slug {slug} --repo "{repo}" '
                 f'--out "{shared / "team"}"')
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
    if not slug:
        slug, listed = find_game(kit["shared_dir"], repo)
        slug, name = slug or "", name or listed or ""

    files = [file_report(repo, rel, f) for rel, f in kit_files()]
    plain_hooks = hook_modes(repo)
    config, order = config_report(repo, cfg, slug)
    tracked = said(git(repo, "ls-files", "--", GATE)).splitlines()
    ours = {f["path"] for f in files} | {CONFIG}
    resting = at_work(repo, cfg)
    todo = [f for f in files if f["state"] != "same"]
    changed = [f["path"] for f in files if f["state"] == "changed"]
    head = said(git(KIT, "rev-parse", "--short", "HEAD"))
    hooks_on = said(git(repo, "config", "--get", "core.hooksPath")) == HOOKS
    out = {
        "ok": True, "repo": str(repo), "kit": {"folder": str(KIT), "commit": head or None},
        "gate": {"files": files, "only_in_game": sorted(p for p in tracked if p not in ours),
                 "hooks_not_marked_as_programs": plain_hooks, "hooks_on": hooks_on},
        "config": config,
        "at_work": resting,
    }
    work = bool(todo or config["add"] or plain_hooks or not hooks_on)

    if a.apply:
        if resting:
            return stop("The game is at work: " + ", and ".join(resting) + ". Nothing was changed. Run this again "
                        "when the task has ended, or pause the queue first (tasks/STOP) and wait for it.", **out)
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
            out["applied"] = apply(repo, cfg, files, config, order, config_text)
        except Stop as e:
            return stop(str(e), **out)
        finally:
            busy.unlink(missing_ok=True)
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
            parts.append(f"{len(todo)} of the gate's {len(files)} files differ from the kit's.")
        if config["add"]:
            parts.append("The settings file lacks " + ", ".join(config["add"]) + ".")
        if plain_hooks:
            parts.append("Git does not have every hook marked as a program.")
        if not hooks_on:
            parts.append("The hooks are not on for this checkout.")
        out["message"] = " ".join(parts) + " Nothing was changed."
        out["next"] = ("Run this again with --apply" + (" --replace-all" if changed else "") + " to bring the game "
                       "up to the kit." + (" Read the changed files first: --replace-all overwrites them."
                                           if changed else ""))
    else:
        out["message"] = "The game's gate is the kit's. Nothing to do."

    if slug:
        out["roles"] = roles_report(repo, cfg, kit, slug, name, a.agents)
    else:
        out["roles"] = {"checked": False, "message": "Pass --slug to compare the role files too. The list of games "
                                                     "in the shared folder does not have this repo."}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
