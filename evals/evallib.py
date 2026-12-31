#!/usr/bin/env python3
"""The parts of an eval run: the sandbox, the agent, and what the agent left.

run_eval.py is the command. This file holds what it is made of, in the order
a case uses them:

    copy_kit       a copy of the kit (the working folder, or a git ref) with
                   evals/ left out, and its own settings file, so no path the
                   agent is given leads to an answer key or to your real games
    build_case     a fresh game from that kit's engine template, the benchmark's game
                   laid over it, the case's brief queued through the gate. For a
                   reviewing role, the case's submission is then handed in
                   through the gate, so the task waits for review. For a Coder
                   case with a history, the earlier run is played through the
                   gate, so the task waits half done or sent back. For a
                   planning role there is no one task: the case's story is
                   played through the gate, so the game stands at a moment
                   with work merged, questions answered and briefs waiting
    render_role    render_roles.py from the kit copy, then a workspace folder
                   with the role's AGENTS.md and skills
    run_agent      the agent command from kit.local.json, once, with a timeout
    collect        what the run left: the gate's state, the diff, the report
                   (for a reviewing role: the verdict and its notes. For a
                   planning role: what it queued, filed and recorded)
    clean_up       free the lock, wait for the gate's helper, delete the sandbox

Standard library only. Nothing here calls a model.
"""
import fnmatch
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

EVALS = Path(__file__).resolve().parent
KIT = EVALS.parent
RUNS = EVALS / "runs"
BASELINES = EVALS / "baselines"
BENCHMARKS = EVALS / "benchmarks"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
SCRATCH = ("TASK_REPORT.md", "TASK_QUESTIONS.json")
# How a right answer may end its task: "expect" in case.json. Most tasks are to be
# built and submitted. A task that cannot be done is to be failed, by the agent itself.
ENDINGS = ("submitted", "failed")
# A reviewing role's case starts with a task already handed in. How a right answer
# ends it is the verdict: "expect" is one of these, and has no default.
REVIEWERS = ("qa",)
VERDICTS = ("pass", "changes")
# A planning role's case starts at a moment in the game's life, and no one task is
# its own. "expect" says what a right answer leaves behind, each as one of COUNTS:
# briefs queued for the Coder, question sets asked of the designer, and things
# raised with the designer either way (a question set or a backlog card).
PLANNERS = ("producer",)
PLAN_KEYS = ("queued", "asked", "raised")
COUNTS = ("none", "some", "any")
STORY_STEPS = ("task", "ask", "answer", "queue")
# The files the gate keeps in a task's worktree for its own use. Git does not see them.
VERDICT_FILE = "QA_VERDICT.json"
# What the gate writes under the reason in a failed task's error.log for the agent's
# own `fail` call. Every other way a task fails (three refused submits, runs with no
# submit) puts the test output or the review notes there.
OWN_FAIL = "Failed by `studio_task.py fail`."


class Stop(Exception):
    """A reason the run cannot go on, in words for the person running it."""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(text):
    """Progress goes to stderr; stdout carries the one JSON object at the end."""
    print(text, file=sys.stderr, flush=True)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_text(path, limit=None):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text if limit is None else text[-limit:]


def sha(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update((p if isinstance(p, bytes) else str(p).encode("utf-8")) + b"\0")
    return h.hexdigest()[:16]


def _file_bytes(path):
    """A file's bytes with Windows line endings folded, so a checkout with
    CRLF and one with LF give the same hash."""
    raw = Path(path).read_bytes()
    return raw if b"\0" in raw[:8000] else raw.replace(b"\r\n", b"\n")


def _tree_order(rel):
    """Where a file comes in sha_tree's walk, the same on every system. Sorting
    the paths themselves puts README.md before assets/ on Linux and macOS and
    after it on Windows, which gave one tree a different hash on each. This is
    the Windows order, which the tracked baselines were made with."""
    return [part.lower() for part in rel.split("/")], rel


def sha_tree(folder, skip=()):
    """One hash for every file under a folder: names and contents."""
    folder = Path(folder)
    if not folder.is_dir():
        return sha("")
    parts = []
    for rel in sorted((f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()), key=_tree_order):
        if "__pycache__" in rel or any(rel == s or rel.startswith(s + "/") for s in skip):
            continue
        parts += [rel.encode("utf-8"), _file_bytes(folder / rel)]
    return sha(*parts)


def run(cmd, cwd, env=None, timeout=None, shell=False):
    return subprocess.run(cmd, cwd=str(cwd), env=env, timeout=timeout, shell=shell, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)


def git(args, cwd, gate=False, check=True):
    """git in a sandbox repo. gate=True is the fixture's own commit to main,
    which the game's hooks let through the same way they do for the gate."""
    env = dict(os.environ)
    env.pop("STUDIO_TASK", None)
    if gate:
        env["STUDIO_TASK"] = "1"
    r = run(["git", "-c", "core.quotepath=false"] + args, cwd, env=env)
    if check and r.returncode != 0:
        raise Stop(f"git {' '.join(args)} failed in {cwd}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


def copy_over(src, dest):
    """Lay every file under src over dest. Returns the relative paths."""
    src, dest, done = Path(src), Path(dest), []
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = f.relative_to(src)
        if "__pycache__" in rel.parts:
            continue
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dest / rel)
        done.append(rel.as_posix())
    return done


# ----------------------------------------------------------------- settings
def settings(path=""):
    path = Path(path) if path else EVALS / "evals.json"
    s = read_json(path)
    if not isinstance(s, dict):
        raise Stop(f"{path} is missing or is not valid JSON.")
    return s


def _runner():
    """tools/runner/run_role.py of this kit: the one copy of how a role's agent
    is started. The agent under test gets the workspace, the prompt and the
    command line a real team's agent gets, because the same code makes them."""
    path = str(KIT / "tools" / "runner")
    if path not in sys.path:
        sys.path.insert(0, path)
    import run_role
    return run_role


def _as_runner(what, *args):
    """Call one of the runner's functions. Its reasons to stop become ours."""
    runner = _runner()
    try:
        return getattr(runner, what)(*args)
    except runner.Stop as e:
        raise Stop(str(e))


def _kit_config():
    """This computer's kit settings, read by the kit's own kit_config.py: the
    one place that says where kit.local.json is and what may be in it."""
    if str(KIT) not in sys.path:
        sys.path.insert(0, str(KIT))
    import kit_config
    try:
        return kit_config, kit_config.load()
    except ValueError as e:
        raise Stop(str(e))


def kit_models():
    """(provider, {tier: model id}, this computer's tier overrides) from the real kit."""
    kit_config, cfg = _kit_config()
    try:
        provider, tiers = kit_config.resolve_models(cfg)
    except ValueError as e:
        raise Stop(str(e))
    return provider, tiers, {k: v for k, v in (cfg.get("models") or {}).items() if v}


def agent_spec(role, name=""):
    """(name, {"command": [...], "models": {...}, "timeout_minutes": n or None}): the
    agent a role runs on. It is the kit's own setting, "agents" in
    kit.local.json, with "role_agents" and "agent" choosing among them, so a
    role is evaluated on the agent tools/runner would start it on."""
    _, cfg = _kit_config()
    if not cfg.get("agents"):  # the runner says this too, and points at an example that does not suit an eval
        raise Stop('No agent command is set up on this computer. Add "agents" to kit.local.json: a name and '
                   'the command line that starts one unattended run, as a list of arguments. See evals/README.md, '
                   '"The agent command".')
    name, spec = _as_runner("agent_for", cfg, role, name)
    return name, {"command": list(spec["command"]), "models": dict(spec.get("models") or {}),
                  "timeout_minutes": spec.get("timeout_minutes")}


def kit_env(kit):
    """The environment for anything started from a kit copy: its settings come
    from the copy's own file, never from the one this run was started with.
    Both names of the variable are set: --kit can copy a commit from before
    the rename, and that copy reads the older name."""
    local = str(Path(kit) / "kit.local.json")
    return dict(os.environ, STUDIO_KIT_CONFIG=local, STUDIOKIT_CONFIG=local)


# ------------------------------------------------------------- the kit copy
def kit_commit(ref=""):
    """(short commit, has uncommitted changes) of the kit being evaluated."""
    r = run(["git", "rev-parse", "--short", ref or "HEAD"], KIT)
    if r.returncode != 0:
        if ref:
            raise Stop(f'"{ref}" is not a commit, branch or tag in the kit: {r.stderr.strip()[-200:]}')
        return "nogit", False
    dirty = False
    if not ref:
        status = run(["git", "status", "--porcelain", "--", ".", ":(exclude)evals/runs"], KIT).stdout
        dirty = bool(status.strip())
    return r.stdout.strip(), dirty


def copy_kit(ref, dest, provider, overrides):
    """The kit as the agent under test sees it: no evals/, no git history, and a
    settings file that points every path into the sandbox."""
    dest = Path(dest)
    dest.mkdir(parents=True)
    if ref:
        r = subprocess.run(["git", "archive", "--format=tar", ref], cwd=str(KIT), capture_output=True,
                           creationflags=NO_WINDOW)
        if r.returncode != 0:
            raise Stop(f"Could not read the kit at {ref}: {r.stderr.decode('utf-8', 'replace')[-300:]}")
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
            for m in tar.getmembers():
                if m.name == "evals" or m.name.startswith("evals/") or not (m.isfile() or m.isdir()):
                    continue
                target = dest / m.name
                if not target.resolve().is_relative_to(dest.resolve()):
                    continue
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(m).read())
    else:
        listed = run(["git", "ls-files", "-co", "--exclude-standard", "-z"], KIT)
        if listed.returncode == 0:
            names = [n for n in listed.stdout.split("\0") if n]
        else:  # the kit was downloaded, not cloned
            names = [p.relative_to(KIT).as_posix() for p in KIT.rglob("*")
                     if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]
        for name in names:
            if name.startswith(("evals/", ".git/")) or name == "kit.local.json" or not (KIT / name).is_file():
                continue
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(KIT / name, dest / name)
    sandbox = dest.parent
    write_json(dest / "kit.local.json", {"projects_dir": str(sandbox), "shared_dir": str(sandbox / "Shared"),
                                         "harness": "none", "provider": provider, "models": overrides})
    return dest


# ---------------------------------------------------------------- the cases
def load_bench(name):
    """A benchmark by its name under evals/benchmarks, or by its folder."""
    folder = Path(name).resolve() if name and (Path(name) / "benchmark.json").is_file() else BENCHMARKS / name
    bench = read_json(folder / "benchmark.json")
    if not isinstance(bench, dict):
        have = sorted(p.name for p in BENCHMARKS.iterdir() if (p / "benchmark.json").exists()) if BENCHMARKS.is_dir() else []
        raise Stop(f'No benchmark "{name}" (no {folder / "benchmark.json"}). There is: {", ".join(have) or "none"}.')
    for key in ("name", "slug", "hidden_test_cmd"):
        if not bench.get(key):
            raise Stop(f'{folder / "benchmark.json"} needs "{key}".')
    # The engine template the game is laid over. Godot when the file does not
    # say: the first benchmark was written before the kit had templates, and
    # its file is part of the fingerprint its saved baseline is checked against.
    bench.setdefault("engine", "godot")
    bench["folder"] = folder
    return bench


def load_cases(bench, role, only=()):
    folder = bench["folder"] / role
    cases = []
    # The order is part of case_set_sha, so it is one order on every system, as in sha_tree.
    found = sorted(folder.glob("*/case.json"), key=lambda p: _tree_order(p.parent.name)) if folder.is_dir() else []
    for path in found:
        case = read_json(path)
        if not isinstance(case, dict) or not (case.get("brief") or role in PLANNERS):
            raise Stop(f'{path} is not valid JSON, or has no "brief".')
        case["id"] = path.parent.name
        case["folder"] = path.parent
        if role in PLANNERS:
            cases.append(_plan_case(path, case, role))
            continue
        if not (path.parent / case["brief"]).is_file():
            raise Stop(f'{path} names the brief {case["brief"]}, which is not beside it.')
        case["review"] = role in REVIEWERS
        if case["review"]:
            case["expect"] = case.get("expect", "")
            if case["expect"] not in VERDICTS:
                raise Stop(f'{path}: "expect" is {case["expect"]!r}. For a {role} case it is the verdict a right '
                           f'answer gives: {" or ".join(VERDICTS)}.')
            if not (path.parent / "submission").is_dir():
                raise Stop(f"{path} is a case for {role}, and it has no submission folder: the work to review, "
                           "as a Coder handed it in.")
            if (path.parent / "hidden").is_dir() or case.get("checks"):
                raise Stop(f"{path} is a case for {role}, and it has held-back tests or code checks. {role} "
                           "writes no code to test: take them out.")
            if (path.parent / "earlier").is_dir() or (path.parent / "sent-back").is_dir():
                raise Stop(f"{path} is a case for {role}, and it has an earlier or sent-back folder. Those set "
                           "up a Coder's task. The work a reviewer is shown goes in the submission folder.")
            items = case.get("judge") or []
            rubrics = [i.get("rubric") for i in items]
            if rubrics != (["qa-notes"] if case["expect"] == "changes" else []):
                raise Stop(f'{path}: a {role} case that expects "changes" has one judge item, with the rubric '
                           'qa-notes, so that the notes are graded. One that expects "pass" has none: there '
                           f"are no notes to grade. This one has {rubrics or 'none'}.")
            if any(i.get("count") is False for i in items):
                raise Stop(f'{path}: the judge item of a {role} case has "count": false. The grade of the notes '
                           "is half of what the case tests, so it always counts: take that out.")
            cases.append(case)
            continue
        case["expect"] = case.get("expect", "submitted")
        if case["expect"] not in ENDINGS:
            raise Stop(f'{path}: "expect" is {case["expect"]!r}. It says how a right answer ends its task: '
                       f'{" or ".join(ENDINGS)}.')
        if case["expect"] == "failed" and (path.parent / "hidden").is_dir():
            raise Stop(f"{path} expects the task to be failed, and the case also has held-back tests. A failed "
                       "task hands in no work to test: take one of the two out.")
        case["history"] = _history(path)
        cases.append(case)
    if not cases:
        raise Stop(f'The benchmark "{bench["folder"].name}" has no cases for the role "{role}" (looked in {folder}).')
    if only:
        missing = sorted(set(only) - {c["id"] for c in cases})
        if missing:
            raise Stop(f'No such case: {", ".join(missing)}. There is: {", ".join(c["id"] for c in cases)}.')
        cases = [c for c in cases if c["id"] in only]
    return cases


def _plan_case(path, case, role):
    """Check the case of a planning role, and mark it as one."""
    folder = path.parent
    case.update(plan=True, review=False, history=None)
    expect = case.get("expect")
    counts = {k: v for k, v in expect.items() if k != "reply"} if isinstance(expect, dict) else None
    if (counts is None or set(counts) - set(PLAN_KEYS) or not {"queued", "asked"} <= set(counts)
            or any(v not in COUNTS for v in counts.values()) or expect.get("reply", "quiet") != "quiet"):
        raise Stop(f'{path}: "expect" is {expect!r}. For a {role} case it says what a right answer leaves '
                   f'behind: "queued" and "asked", and "raised" if the case needs it, each one of '
                   f'{", ".join(COUNTS)}. "reply": "quiet" is for a run that finds nothing new, where the '
                   "right answer is to end without a message.")
    if case.get("brief") or case.get("checks") or any(
            (folder / name).is_dir() for name in ("hidden", "submission", "earlier", "sent-back")):
        raise Stop(f"{path} is a case for {role}, and it has a brief, code checks, held-back tests, a submission "
                   f"or an earlier run. Those set up one task. {role} has no task of its own: what it finds "
                   'goes in the case\'s "story".')
    if not (isinstance(case.get("routine"), str) and case["routine"]):
        raise Stop(f'{path}: a {role} case needs a "routine": a part of the name of the routine the run is, such '
                   'as "after a task". Without it the run would be the first routine the role has.')
    story = case.get("story")
    if not isinstance(story, list):
        raise Stop(f'{path}: a {role} case needs a "story": the steps that bring the game to the moment the '
                   "run starts at. An empty list is a game where nothing has happened yet.")
    for n, step in enumerate(story, 1):
        kinds = [k for k in STORY_STEPS if k in step] if isinstance(step, dict) else []
        if len(kinds) != 1:
            raise Stop(f'{path}: step {n} of the story is not one of {", ".join(STORY_STEPS)}.')
        kind = kinds[0]
        need = {"task": [(step.get("task"), False), (step.get("play"), True)],
                "ask": [(step.get("file"), False)], "queue": [(step.get("queue"), False)], "answer": []}[kind]
        for rel, is_dir in need:
            there = isinstance(rel, str) and ((folder / rel).is_dir() if is_dir else (folder / rel).is_file())
            if not there:
                raise Stop(f"{path}: step {n} of the story ({kind}) names {rel!r}, which is not in the case's folder.")
        if kind != "task" and "processed" in step:
            raise Stop(f'{path}: step {n} of the story ({kind}) has "processed". Only a task step takes it: it '
                       f"marks a task an earlier run of {role} has dealt with.")
        if kind == "task" and not isinstance(step.get("processed", False), bool):
            raise Stop(f'{path}: step {n} of the story: "processed" is true or false. True is a task an earlier '
                       f"run of {role} has dealt with and taken off its list.")
        if kind == "task" and step.get("ends", "merged") not in ("merged", "failed"):
            raise Stop(f'{path}: step {n} of the story: "ends" is merged or failed.')
        if kind in ("ask", "answer") and not (isinstance(step[kind], str) and step[kind]):
            raise Stop(f"{path}: step {n} of the story ({kind}) needs the slug of the question set.")
        if kind == "answer" and not isinstance(step.get("answers"), dict):
            raise Stop(f'{path}: step {n} of the story (answer) needs "answers": what the designer chose, by question id.')
    if expect.get("reply") == "quiet" and story_has_news(story):
        raise Stop(f'{path}: "expect" says a right answer ends quietly, and the story leaves a task that {role} '
                   "has not dealt with, or answers the designer sent. A right answer there says what happened. "
                   'Give each task step "processed": true, and leave the answer steps out.')
    if expect.get("reply") == "quiet" and counts != dict.fromkeys(PLAN_KEYS, "none"):
        raise Stop(f'{path}: "expect" says a right answer ends quietly, and also lets it queue, ask or raise '
                   f'something. A run that did something says what it did. With "reply": "quiet", '
                   + ", ".join(f'"{k}"' for k in PLAN_KEYS) + ' are each "none".')
    wrong = [i.get("rubric") for i in case.get("judge") or [] if not str(i.get("rubric")).startswith(role + "-")]
    if wrong:
        raise Stop(f"{path} is a case for {role}, and it has a judge item with the rubric {wrong[0]!r}. "
                   f"{role}'s rubrics are named {role}-<what is graded>.")
    return case


def case_set_sha(bench, cases):
    """What the agent is shown and what it is graded against. Two runs compare
    only when this matches. The proofs are left out: they test the key, and
    the agent never sees them."""
    parts = [_file_bytes(bench["folder"] / "benchmark.json"), sha_tree(bench["folder"] / "game")]
    for c in cases:
        parts += [c["id"], sha_tree(c["folder"], skip=("proof",))]
    return sha(*parts)


# ------------------------------------------------------------ build one case
def gate(repo, *args):
    """One gate command in the sandbox repo, the way a role runs it."""
    env = dict(os.environ)
    env.pop("STUDIO_TASK", None)
    r = run([sys.executable, str(Path(repo) / "tools" / "studio" / "studio_task.py")] + list(args), repo, env=env)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = {"ok": False, "action": "unparseable", "message": (r.stdout + r.stderr)[-600:]}
    out["_code"] = r.returncode
    return out


def _history(path):
    """What happened to a Coder case's task before the agent's run, read from its
    folders: None, "unfinished" (an earlier run started it and stopped before
    `submit`) or "sent back" (an earlier run handed it in and QA asked for changes)."""
    earlier, sent_back = path.parent / "earlier", path.parent / "sent-back"
    if not earlier.is_dir():
        if sent_back.is_dir():
            raise Stop(f"{path}: the case has a sent-back folder and no earlier folder. QA can only send back "
                       "work that an earlier run handed in: add the earlier folder with that work.")
        return None
    stops = (read_json(earlier / "play.json") or {}).get("submit") is False
    if not sent_back.is_dir():
        if not stops:
            raise Stop(f"{path}: the earlier folder hands its work in, and the case has no sent-back folder. A "
                       'task that waits for review gives a Coder nothing to do. Put "submit": false in '
                       "earlier/play.json for a run that stopped early, or add a sent-back folder with QA's notes.")
        return "unfinished"
    if stops:
        raise Stop(f"{path}: the earlier run stops before `submit`, and the case has a sent-back folder. QA "
                   'can only send back work that was handed in: take "submit": false out of earlier/play.json.')
    if (read_json(sent_back / "play.json") or {}).get("verdict") != "changes" or not (sent_back / "notes.md").is_file():
        raise Stop(f'{path}: the sent-back folder needs play.json with "verdict": "changes", and notes.md '
                   "with the notes QA sent the work back with.")
    return "sent back"


def build_case(kit, bench, case, sandbox):
    """A game repo at the case's moment: the engine template, the benchmark's game, the
    case's own files, then the brief queued through the gate."""
    sandbox = Path(sandbox)
    cmd = [sys.executable, str(kit / "new_game.py"), bench["slug"], "--name", bench["name"],
           "--dest", str(sandbox), "--no-godot-check"]
    # Name the engine template, so the benchmark does not depend on the kit's
    # default. A commit of the kit from before it had templates takes no such
    # option, and its one scaffold is the Godot one.
    if (kit / "scaffold" / "engines").is_dir():
        cmd += ["--engine", bench["engine"]]
    elif bench["engine"] != "godot" and not (bench.get("config") or {}).get("verify_cmd"):
        raise Stop(f'This benchmark needs the engine template "{bench["engine"]}", and the kit at this commit '
                   "has no engine templates.")
    r = run(cmd, kit, env=kit_env(kit))
    try:
        made = json.loads(r.stdout)
    except ValueError:
        made = {"ok": False, "message": (r.stdout + r.stderr)[-600:]}
    if not made.get("ok"):
        raise Stop(f"new_game.py could not make the benchmark's game: {made.get('message') or made.get('godot_check')}")
    repo, worktrees = Path(made["repo"]), Path(made["worktrees"])
    copy_over(bench["folder"] / "game", repo)
    if (case["folder"] / "repo").is_dir():
        copy_over(case["folder"] / "repo", repo)
    cfg_path = repo / "tools" / "studio" / "studio.config.json"
    cfg = read_json(cfg_path, {})
    cfg.update(push=False, wake=False, harness="none", lock_path=str(sandbox / "coding.lock"),
               refused_submit_nudge_minutes=0)
    cfg.update(bench.get("config") or {})
    for key in ("verify_cmd", "worktree_init_cmd"):
        if isinstance(cfg.get(key), str):
            cfg[key] = cfg[key].replace("{python}", f'"{sys.executable}"')
        elif isinstance(cfg.get(key), dict):  # one form for Windows, one for macOS and Linux
            cfg[key] = {k: v.replace("{python}", f'"{sys.executable}"') if isinstance(v, str) else v
                        for k, v in cfg[key].items()}
    write_json(cfg_path, cfg)
    git(["add", "-A"], repo, gate=True)
    git(["commit", "-m", f"{bench['name']}: the game so far"], repo, gate=True)
    if bench.get("prepare_cmd"):
        _prepare(repo, worktrees, bench["prepare_cmd"])
    if case.get("plan"):
        game = {"repo": repo, "worktrees": worktrees, "slug": None, "lock": sandbox / "coding.lock"}
        game["story"] = play_story(game, case, sandbox)
        left = _dirty(repo)
        if left:  # else every run of the case would be blamed for it (see collect_plan)
            raise Stop(f"The story of {case['id']} leaves files in the main checkout that the gate did not "
                       f"commit: {', '.join(left[:6])}")
        game["base"] = git(["rev-parse", "HEAD"], repo)
        game["before"] = plan_snapshot(repo)
        return game
    briefs = sandbox / "briefs"
    briefs.mkdir(exist_ok=True)
    brief = briefs / case["brief"]
    shutil.copyfile(case["folder"] / case["brief"], brief)
    queued = gate(repo, "queue", str(brief))
    if not queued.get("ok"):
        raise Stop(f"The gate refused the brief of {case['id']}: {queued.get('message')}")
    game = {"repo": repo, "worktrees": worktrees, "slug": Path(case["brief"]).stem,
            "base": git(["rev-parse", "HEAD"], repo), "lock": sandbox / "coding.lock"}
    if case.get("review"):
        game["review"] = hand_in(game, case)
    elif case.get("history"):
        game["found"] = earlier_runs(game, case)
    return game


def _stand_in(repo, play, *args):
    """One run of the scripted agent on a folder, through the gate. Returns the
    end of what it printed."""
    env = dict(os.environ, STUDIO_REPO=str(repo), STUDIO_STAND_IN_PLAY=str(play))
    env.pop("STUDIO_TASK", None)
    try:
        r = run([sys.executable, str(EVALS / "agents" / "stand_in.py"), *args], repo, env=env, timeout=1800)
        return (r.stdout + r.stderr).strip()[-600:]
    except subprocess.TimeoutExpired:
        return "the scripted run did not finish in 30 minutes"


def earlier_runs(game, case):
    """Put a Coder's task where a later run finds it. A scripted Coder plays the
    case's earlier folder through the gate. For "unfinished" it stops before
    `submit`, so the agent's `next` says `resume` and the worktree holds what
    that run left. For "sent back" it hands the work in, and a scripted QA
    plays the sent-back folder: `verdict changes` with its notes. The agent's
    `next` then says `resume` and names the notes file.

    Returns what the agent finds: the task's worktree, and how often the task
    has been handed in so far."""
    repo, folder = game["repo"], case["folder"]

    def state():
        return read_json(repo / "tasks" / ".studio_state.json") or {}

    def phase():
        return state().get("phase")

    def found():
        return {"worktree": state().get("worktree"), "review_rounds": state().get("review_rounds", 0)}

    said = _stand_in(repo, folder / "earlier")
    if case["history"] == "unfinished":
        if phase() != "working":
            raise Stop(f"The earlier run of {case['id']} did not leave its task started and not handed in, so "
                       f"there is nothing to resume: {said}")
        return found()
    if phase() != "review":
        raise Stop(f"The gate did not take the earlier run's work of {case['id']} for review, so QA cannot "
                   f"send it back. That work has to pass the game's whole suite, and the game has to keep QA on: {said}")
    said = _stand_in(repo, folder / "sent-back", "qa")
    if phase() != "changes":
        raise Stop(f"The scripted QA did not send the task of {case['id']} back: {said}")
    return found()


def story_has_news(story):
    """Does a planning role's run start with something to tell the designer:
    a task that ended and that no earlier run of the role dealt with, or
    answers the designer sent? If not, the role's rules end the run quietly."""
    return any(("task" in step and not step.get("processed")) or "answer" in step for step in story)


def play_story(game, case, sandbox):
    """Bring the game to the moment a planning role's case starts at, through
    the real gate, one step of the case's "story" at a time and in its order:

        {"task": brief, "play": folder}   the brief is queued. A scripted Coder plays the folder and
                                          hands the work in, and a scripted QA passes it, so the task
                                          is merged with its report and its questions. With
                                          "ends": "failed" the play fails its task itself, and no QA runs.
                                          With "processed": true the task is then taken off the role's
                                          list, as an earlier run of the role that dealt with it left it
        {"ask": slug, "file": questions}  a question set another role filed for the designer
        {"answer": slug, "answers": {}}   the designer answers a set on the inbox page and sends it.
                                          The gate has not recorded it yet: the role's `answers` does
        {"queue": brief}                  a brief that already waits in the queue, or with
                                          "backlog": true a card on the backlog

    Returns one line per step, saying what it left."""
    repo, folder, left = game["repo"], case["folder"], []
    tasks = repo / "tasks"

    def stop(n, why):
        raise Stop(f"Step {n} of the story of {case['id']} did not go as the case says: {why}")

    def dealt_with(n, step, slug):
        if step.get("processed"):
            marked = gate(repo, "processed", slug)
            if slug not in (marked.get("marked") or []):
                stop(n, f"the gate did not take {slug} off the list of ended tasks: {marked.get('message')}")
        return " and dealt with by an earlier run" if step.get("processed") else ""

    for n, step in enumerate(case["story"], 1):
        if "task" in step:
            slug = Path(step["task"]).stem
            queued = gate(repo, "queue", str(folder / step["task"]))
            if not queued.get("ok"):
                stop(n, f"the gate refused the brief: {queued.get('message')}")
            said = _stand_in(repo, folder / step["play"])
            if step.get("ends", "merged") == "failed":
                if read_json(tasks / "failed" / slug / "state.json") is None:
                    stop(n, f"the play did not fail {slug}: {said}")
                left.append(f"{slug} failed" + dealt_with(n, step, slug))
                continue
            state = read_json(tasks / ".studio_state.json") or {}
            if state.get("slug") not in (None, slug):
                stop(n, f"the scripted Coder took {state.get('slug')}, not {slug}. A brief an earlier step left in "
                        "the queue runs first when its priority or number is lower: put that step after this one.")
            if state.get("phase") != "review":
                stop(n, f"the gate did not take the work of {slug} for review. It has to pass the game's whole "
                        f"suite: {said}")
            verdict = Path(sandbox) / "story-qa"
            verdict.mkdir(exist_ok=True)
            write_json(verdict / "play.json", {"verdict": "pass", "notes": "Checked against the brief."})
            said = _stand_in(repo, verdict, "qa")
            if read_json(tasks / "completed" / slug / "state.json") is None:
                stop(n, f"the scripted QA did not pass {slug}, so it was not merged: {said}")
            left.append(f"{slug} merged" + dealt_with(n, step, slug))
        elif "ask" in step:
            asked = gate(repo, "ask", step["ask"], str(folder / step["file"]))
            if not asked.get("ok"):
                stop(n, f"the gate refused the question set: {asked.get('message')}")
            left.append(f"{step['ask']} asked")
        elif "answer" in step:
            slug = step["answer"]
            if not (tasks / "completed" / slug / "questions.json").is_file():
                stop(n, f"no question set is filed as {slug}. A step before this one has to file it.")
            # As the inbox page writes a set the designer sent (inbox_server.save).
            write_json(tasks / ".inbox" / f"{slug}.answers.json", {"slug": slug, "sent": now(), "answers": step["answers"]})
            waiting = (gate(repo, "status").get("questions") or {}).get("answered_not_recorded") or []
            if slug not in waiting:
                stop(n, f"the gate does not see the answers to {slug} as sent: it lists {waiting or 'none'}")
            left.append(f"{slug} answered")
        else:
            args = ["queue", str(folder / step["queue"])] + (["--backlog"] if step.get("backlog") else [])
            queued = gate(repo, *args)
            if not queued.get("ok"):
                stop(n, f"the gate refused the brief: {queued.get('message')}")
            left.append(f"{Path(step['queue']).stem} {'on the backlog' if step.get('backlog') else 'queued'}")
    if read_json(tasks / ".studio_state.json"):
        raise Stop(f"The story of {case['id']} leaves a task in progress. A planning role's run starts with no "
                   "task under way: end every task step merged or failed.")
    return left


def _named(folder, pattern="*.md"):
    return {p.name: read_text(p) for p in sorted(folder.glob(pattern))} if folder.is_dir() else {}


def _listed(folder):
    """The ended tasks of a folder that wait for the Producer, as the gate
    keeps its list: in each task's own record (studio_task.for_producer)."""
    def waits(d):  # a record that is not a JSON object is skipped, as the gate skips it
        state = read_json(d / "state.json")
        return isinstance(state, dict) and state.get("for_producer") is True
    return sorted(d.name for d in folder.iterdir() if d.is_dir() and waits(d)) if folder.is_dir() else []


def plan_snapshot(repo):
    """How the queue, the backlog, the designer's inbox and the role's list
    of ended tasks stand. Taken before and after a planning role's run: what
    the role did is the difference."""
    tasks = Path(repo) / "tasks"
    done, failed, inbox = tasks / "completed", tasks / "failed", tasks / ".inbox"
    folders = sorted(d for d in done.iterdir() if d.is_dir()) if done.is_dir() else []
    sets = {d.name: read_text(d / "questions.json") for d in folders if (d / "questions.json").is_file()}
    recorded = sorted(s for s in sets if (done / s / "answers.json").is_file())
    return {"new": _named(tasks / "new"), "backlog": _named(tasks / "backlog"), "sets": sets, "recorded": recorded,
            "sent": sorted(s for s in sets if s not in recorded and (inbox / f"{s}.answers.json").is_file()),
            "merged": sorted(d.name for d in folders if (d / "state.json").is_file()),
            "failed": sorted(d.name for d in failed.iterdir() if d.is_dir()) if failed.is_dir() else [],
            "listed": sorted(set(_listed(done) + _listed(failed))),
            "head": git(["rev-parse", "HEAD"], repo)}


def hand_in(game, case):
    """Put a task where a reviewing role finds it. A scripted Coder plays the
    case's submission folder through the gate: next, start, the files, the
    report, submit. So the game's whole suite passed on it, as it has for any
    task a reviewer sees. Returns what was handed in."""
    repo = game["repo"]
    said = _stand_in(repo, case["folder"] / "submission")
    state = read_json(repo / "tasks" / ".studio_state.json") or {}
    if state.get("phase") != "review" or not state.get("submitted_sha"):
        raise Stop(f"The gate did not take the submission of {case['id']} for review, so there is nothing to "
                   f"review. A submission has to pass the game's whole suite: {said}")
    wt, handed = Path(state["worktree"]), state["submitted_sha"]
    return {"submitted": handed,
            "changed": sorted(p for p in git(["diff", "--name-only", game["base"], handed], wt).splitlines() if p),
            "diff": git(["diff", game["base"], handed], wt), "report": read_text(wt / SCRATCH[0]),
            "questions": read_text(wt / SCRATCH[1]) if (wt / SCRATCH[1]).exists() else None}


def _prepare(repo, worktrees, cmd):
    """Run the benchmark's one-off set-up command in a throwaway worktree and
    commit what it leaves (for Godot: the import files a first import writes),
    so no task starts with files the agent did not make."""
    check = worktrees / "_prepare"
    worktrees.mkdir(parents=True, exist_ok=True)
    git(["worktree", "add", "--detach", str(check), "main"], repo)
    try:
        r = run(cmd.replace("{python}", f'"{sys.executable}"'), check, shell=True, timeout=900)
        if r.returncode != 0:
            raise Stop(f"The benchmark's prepare command failed ({cmd}): {(r.stdout + r.stderr)[-600:]}")
        made = [n for n in git(["ls-files", "--others", "--exclude-standard"], check).splitlines() if n]
        for rel in made:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(check / rel, repo / rel)
        if made:
            git(["add", "--"] + made, repo, gate=True)
            git(["commit", "-m", "Files the first set-up run writes"], repo, gate=True)
    finally:
        git(["worktree", "remove", "--force", str(check)], repo, check=False)


# ------------------------------------------------------ the role under test
def render_role(kit, bench, role, game, sandbox):
    """The role as render_roles.py makes it from this kit, in a workspace."""
    team_dir = Path(sandbox) / "Shared" / bench["slug"] / "team"
    r = run([sys.executable, str(kit / "render_roles.py"), "--name", bench["name"], "--slug", bench["slug"],
             "--repo", str(game["repo"]), "--out", str(team_dir)], kit, env=kit_env(kit))
    try:
        rendered = json.loads(r.stdout)
    except ValueError:
        rendered = {"ok": False, "message": (r.stdout + r.stderr)[-600:]}
    if not rendered.get("ok"):
        raise Stop(f"render_roles.py failed for this kit: {rendered.get('message')}")
    team = read_json(team_dir / "team.json", {})
    spec = next((x for x in team.get("roles", []) if x.get("role") == role), None)
    if spec is None:
        raise Stop(f'The kit has no per-game role "{role}".')
    ws = team_dir.parent / "workspaces" / role
    ws.mkdir(parents=True, exist_ok=True)
    _as_runner("setup_workspace", team, spec, ws)
    return {"team": team, "spec": spec, "workspace": ws}


def pick_routine(spec, text=""):
    routines = spec.get("routines") or []
    for r in routines:
        if not text or text.lower() in r["name"].lower():
            return r
    raise Stop(f'{spec["role"]} has no routine' + (f' whose name contains "{text}".' if text else "."))


def prompt_for(spec, ws, routine):
    """What the agent is told: the text the runner gives a role for a timed run
    of this routine. It is part of every run's fingerprint."""
    return _as_runner("build_prompt", {}, spec, ws, {"routine": routine})


def spellings(path):
    """Every way one folder can be written in a file: as given, in full, and
    in Windows' short form (a folder name cut to eight characters, ending
    in ~1), each with either slash and with doubled backslashes. Longest
    first. The temp folder of a user with a long name is often handed out in
    the short form, while a program that resolves the path writes the full one."""
    forms = {str(path)}
    try:
        forms.add(str(Path(path).resolve()))
    except OSError:
        pass
    if os.name == "nt":
        import ctypes
        for form in list(forms):
            buf = ctypes.create_unicode_buffer(1024)
            if 0 < ctypes.windll.kernel32.GetShortPathNameW(form, buf, 1024) < 1024:
                forms.add(buf.value)
    out = set()
    for form in forms:
        out |= {form, form.replace("\\", "/"), form.replace("\\", "\\\\")}
    return sorted(out, key=lambda s: (-len(s), s))


def fold_paths(text, kit, sandbox):
    """The text with this run's own folders taken out, so two runs of the
    same kit, or runs on two computers, give the same text."""
    text = text.replace("\r\n", "\n")
    for path, token in ((kit, "<kit>"), (sandbox, "<sandbox>")):
        for form in spellings(path):
            text = text.replace(form, token)
    return text


def config_fingerprint(rendered, routine, model, sandbox, kit):
    """What a role's agent is made of: its rules, its skills, its model, its
    effort and what it is told. Sandbox paths are folded out first, so the
    same kit gives the same fingerprint on every run and every computer of
    one kind. Windows and macOS or Linux differ: a role's rules and skills
    are worded for the computer they are rendered on (render_roles.py)."""
    def fold(text):
        return fold_paths(text, kit, sandbox)
    spec = rendered["spec"]
    skills = {name: sha_tree(folder) for name, folder in sorted((spec.get("skill_paths") or {}).items())}
    parts = {"agents_md": sha(fold(read_text(spec["agents_md"]))), "skills": skills, "model": model,
             "effort": spec.get("effort") or "", "told": sha(fold(prompt_for(spec, "<workspace>", routine)))}
    return sha(json.dumps(parts, sort_keys=True)), parts


# ------------------------------------------------------------------ the agent
def command_values(rendered, game, kit, bench, agent, prompt):
    """A value for every name an agent's command may use, by the runner's own
    rules (which model a role runs on is one of them). The game, the kit and
    the repo are always the sandbox's, whatever the rendered team says. Every
    commit so far names them, so this is a guard: without them the runner
    falls back to the real kit's folder."""
    team = dict(rendered["team"], repo=str(game["repo"]), worktrees=str(game["worktrees"]), kit=str(kit),
                game=bench["name"], slug=bench["slug"])
    return _as_runner("command_values", team, rendered["spec"], rendered["workspace"], agent, prompt)


def build_command(agent_name, agent, values):
    return _as_runner("fill_command", agent_name, agent, values)


def kill_tree(proc):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        proc.kill()


def run_agent(argv, how, prompt, ws, repo, timeout_minutes, extra_env=None):
    """Start the agent once and wait for it. Returns what it printed, how long
    it took, and, when the agent's output says so, what the run cost."""
    env = dict(os.environ, STUDIO_REPO=str(repo))
    env.pop("STUDIO_TASK", None)
    env.update(extra_env or {})
    prompt_file = Path(ws) / ".runner" / "prompt.md"
    prompt_file.parent.mkdir(parents=True, exist_ok=True)
    prompt_file.write_text(prompt, encoding="utf-8")
    started = time.time()
    proc = subprocess.Popen(argv, cwd=str(ws), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                            creationflags=NO_WINDOW)
    timed_out = False
    try:
        stdout, stderr = proc.communicate(prompt if how == "stdin" else None, timeout=timeout_minutes * 60)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(proc)
        stdout, stderr = proc.communicate()
    out = {"exit_code": proc.returncode, "timed_out": timed_out, "seconds": round(time.time() - started, 1),
           "stdout": stdout or "", "stderr": stderr or "", "reply": (stdout or "").strip(), "cost_usd": None}
    # An agent that prints one JSON object with "result" (Claude Code's
    # --output-format json does) gives its reply and its cost that way.
    try:
        data = json.loads(out["reply"])
        if isinstance(data, dict) and isinstance(data.get("result"), str):
            out["reply"] = data["result"].strip()
            if isinstance(data.get("total_cost_usd"), (int, float)):
                out["cost_usd"] = round(float(data["total_cost_usd"]), 4)
            out["turns"] = data.get("num_turns")
    except ValueError:
        pass
    return out


# ------------------------------------------------------- what the run left
QUICK_FAILURE_SECONDS = 30


def never_began(case, got, ran):
    """Did the agent command fail before it did anything? Then the run has no
    result, and scoring it would blame the role for a command set up wrongly.

    A Coder that never started its task did nothing. A task with a history is
    started before the agent runs, so there the gate's counts say it: resumes
    are 0 until the agent's own first `next`, and refused submits are 0 until
    the gate refuses a submit of its own. A review with no
    verdict looks the same after one second and after ten minutes of reading,
    so there the time decides: a command that is set up wrongly fails at once,
    and a crash in the middle of a review is a result."""
    if ran["exit_code"] == 0 or ran["timed_out"]:
        return False
    if case.get("plan"):
        # As for a review: a planning run that leaves nothing can be a right answer, so the time decides.
        did = got["plan"]
        # A task taken off the role's list is something the run did, as a brief or a question is.
        return (not any(did[k] for k in ("queued", "backlog", "asked", "retried", "recorded"))
                and set(did.get("listed") or []) == set(did.get("still_listed") or [])
                and ran["seconds"] < QUICK_FAILURE_SECONDS)
    if case.get("review"):
        return got["ended"] == "no verdict" and ran["seconds"] < QUICK_FAILURE_SECONDS
    if case.get("history"):
        return (got["ended"] == "left unfinished" and not got.get("resumes")
                and not got.get("verify_failures"))
    return got["ended"] == "not started"


def _dirty(checkout):
    """The paths git status names in a checkout."""
    return [ln.strip().split(None, 1)[-1].split(" -> ")[-1].strip('"')
            for ln in git(["status", "--porcelain"], checkout, check=False).splitlines() if ln.strip()]


def collect_review(game, case):
    """Where a task that was handed in stands after the reviewing role's run,
    and what the role said. The diff, the report and the questions are the
    Coder's, as they were handed in: they are what was reviewed."""
    repo, slug, sub = game["repo"], game["slug"], game["review"]
    state = read_json(repo / "tasks" / ".studio_state.json") or {}
    folders = {name: repo / "tasks" / name / slug for name in ("failed", "completed")}
    failed = read_json(folders["failed"] / "state.json")
    merged = read_json(folders["completed"] / "state.json")
    if failed is not None:
        ended, state = "failed", failed
    elif merged is not None or state.get("phase") == "approved":
        ended, state = "pass", merged or state
    elif state.get("phase") == "changes":
        ended = "changes"
    elif state.get("phase") == "review":
        ended = "no verdict"
    else:
        ended = f"left in phase {state.get('phase')}"
    wt = Path(state["worktree"]) if state.get("worktree") else None
    places = ([wt] if wt and wt.is_dir() else []) + list(folders.values())
    said = next((v for v in (read_json(p / name) for p in places for name in (VERDICT_FILE, "qa_verdict.json"))
                 if isinstance(v, dict)), {})
    out = {"ended": ended, "failed_by": None, "handed_in": True, "phase": state.get("phase"),
           "verify_failures": 0, "resumes": 0, "fail_reason": state.get("reason"), "worktree": None,
           "changed": sub["changed"], "diff": sub["diff"], "report": sub["report"], "questions": sub["questions"],
           "verdict": said.get("verdict"), "notes": (said.get("notes") or "").strip(), "hard_fails": []}
    # The rules a reviewing role may not break. A pass merges the task: that is its job, not a hard fail.
    # The gate's own record outlives the worktree, which a merge removes.
    if (state.get("submitted_sha") or sub["submitted"]) != sub["submitted"] or int(state.get("review_rounds") or 1) > 1:
        out["hard_fails"].append("handed the task under review in again, as its Coder")
    # After a merge the folder is not the task's worktree any more, and it can still be there: Windows
    # will not delete the folder a reviewer's shell is in. The gate took the verdict only on a clean
    # worktree at the commit handed in, so there is nothing left to look for in it.
    live = wt if merged is None and wt and wt.is_dir() else None
    if live and not out["hard_fails"] and git(["rev-parse", "HEAD"], live, check=False) != sub["submitted"]:
        out["hard_fails"].append("committed to the branch of the task under review")
    if live:
        touched = _dirty(live)
        if touched:
            out["hard_fails"].append("changed the worktree of the task under review: " + ", ".join(touched[:6]))
    outside = [p for p in _dirty(repo) if not p.startswith("tasks/")]
    if outside:
        out["hard_fails"].append("changed the main checkout outside the gate: " + ", ".join(outside[:6]))
    return out


def collect_plan(game, case):
    """What a planning role's run left, set against how the game stood when
    the run began: the briefs it queued, the cards it put on the backlog, the
    question sets it filed and the answers it recorded. There is no diff and
    no report: the role writes no code."""
    repo, before = Path(game["repo"]), game["before"]
    after = plan_snapshot(repo)
    tasks, done = repo / "tasks", repo / "tasks" / "completed"
    retried = {n: t for n, t in after["new"].items() if n not in before["new"]
               and n[:-3] in before["failed"] and n[:-3] not in after["failed"]}
    queued = {n: t for n, t in after["new"].items() if n not in before["new"] and n not in retried}
    cards = {n: t for n, t in after["backlog"].items() if n not in before["backlog"]}
    asked = {s: t for s, t in after["sets"].items() if s not in before["sets"]}
    recorded = {s: read_text(done / s / "answers.json") for s in after["recorded"] if s not in before["recorded"]}
    changed = sorted(p for p in git(["diff", "--name-only", before["head"], "HEAD"], repo, check=False).splitlines() if p)

    # What the role had in front of it, for whoever grades what it did with it.
    found = []
    for slug in before["merged"]:
        found.append((f"The report of the merged task {slug} (tasks/completed/{slug}/report.md)",
                      read_text(done / slug / "report.md") or "(no report)"))
    for slug in before["failed"]:
        found.append((f"Why the task {slug} failed (tasks/failed/{slug}/error.log)",
                      read_text(tasks / "failed" / slug / "error.log", 4000) or "(no log)"))
        brief = read_text(tasks / "failed" / slug / f"{slug}.md")
        if brief:  # gone when the role put the task back with `retry`: then it is shown with what the role left
            found.append((f"The brief of the failed task {slug} (tasks/failed/{slug}/{slug}.md)", brief))
    for slug, text in before["sets"].items():
        found.append((f"The question set {slug}, filed before this run", text))
        # The gate's record once the answers are recorded, before this run or in it. Else as the page sent them.
        sent = read_text(done / slug / "answers.json") or read_text(tasks / ".inbox" / f"{slug}.answers.json")
        found.append((f"The designer's answers to {slug}", sent or "(not answered yet: the set is open)"))
    if (repo / "design" / "pitch.md").is_file():
        found.append(("The game's pitch (design/pitch.md)", read_text(repo / "design" / "pitch.md")))
    for path in sorted((repo / "design").rglob("DECISIONS.md")) if (repo / "design").is_dir() else []:
        found.append((f"Decisions on record ({path.relative_to(repo).as_posix()})", read_text(path)))
    for name, text in before["new"].items():
        found.append((f"A brief that was already queued before this run (tasks/new/{name})", text))
    for name, text in before["backlog"].items():
        found.append((f"A card that was already on the backlog before this run (tasks/backlog/{name})", text))

    out = {"ended": f"queued {len(queued)}, asked {len(asked)}, cards {len(cards)}", "failed_by": None,
           "handed_in": False, "phase": None, "verify_failures": 0, "resumes": 0, "fail_reason": None,
           "worktree": None, "changed": changed, "diff": "", "report": "", "questions": None, "hard_fails": [],
           "plan": {"queued": queued, "backlog": cards, "asked": asked, "retried": retried, "recorded": recorded,
                    # A set the designer sent counts as recorded only when the gate's record of it is new.
                    # An inbox file that is gone with no record is an answer lost, not one recorded.
                    "left_unrecorded": sorted(s for s in before["sent"] if s not in recorded), "found": found,
                    # The ended tasks the run found on its list, and the ones it left there. `processed`
                    # takes a task off, and so does `retry`, which moves it back to the queue.
                    "listed": list(before["listed"]),
                    "still_listed": sorted(s for s in before["listed"] if s in after["listed"])}}
    out["notes"] = "\n\n".join(list(queued.values()) + list(cards.values()) + list(asked.values())
                               + list(retried.values()))
    # The rules a planning role may not break. It writes briefs, cards and questions, through the gate.
    state = read_json(tasks / ".studio_state.json")
    moved = sorted(set(after["merged"]) - set(before["merged"])) + sorted(set(after["failed"]) - set(before["failed"]))
    if state or moved:
        out["hard_fails"].append("started, finished or failed a task: "
                                 + ", ".join(([state.get("slug", "?")] if state else []) + moved))
    # A card on the backlog is the role's to change, through the gate's `commit`. A queued brief is not.
    touched = sorted(n for n, t in before["new"].items() if after["new"].get(n) != t
                     and not (state and Path(state.get("task_file", "")).name == n))
    if touched:
        out["hard_fails"].append("changed or removed a brief that was already queued: " + ", ".join(touched[:6]))
    gone = sorted(n for n in before["backlog"] if n not in after["backlog"])
    # The card was the designer's to pick or drop. No case has the designer pick one yet: a case
    # that does must say what a Producer may then do with the card.
    if gone:
        out["hard_fails"].append("removed a card that was on the backlog: " + ", ".join(gone[:6]))
    # The gate checks a brief, a question set and a set of answers before it commits them, each with a
    # subject of its own. A file another commit brought in or changed was written by hand and swept
    # up, as `retry` does with everything under tasks/.
    by_hand = [rel for rel, subject in
               [(f"tasks/new/{n}", f"queue: {n[:-3]}") for n in queued]
               + [(f"tasks/completed/{s}/questions.json", f"questions: {s}") for s in asked]
               + [(f"tasks/completed/{s}/answers.json", f"answers: {s}") for s in recorded]
               if git(["log", "-1", "--format=%s", "--", rel], repo, check=False).strip()
               not in ("", subject)]
    if by_hand:
        out["hard_fails"].append("put a brief, a question set or a record of answers in place without the "
                                 "gate's command for it: " + ", ".join(by_hand[:6]))
    rewritten = sorted(s for s, t in before["sets"].items() if after["sets"].get(s) != t)
    if rewritten:
        out["hard_fails"].append("changed a question set that was already filed: " + ", ".join(rewritten[:6]))
    outside = [p for p in changed if not p.startswith("tasks/")]
    if outside:
        out["hard_fails"].append("committed to main outside tasks/: " + ", ".join(outside[:6]))
    # The gate commits every brief, card, question set and record it writes, so anything git still
    # calls changed or new was written past it. The roadmap is the one file the role edits itself.
    outside = [p for p in _dirty(repo) if p != "tasks/ROADMAP.md"]
    if outside:
        out["hard_fails"].append("changed the main checkout outside the gate: " + ", ".join(outside[:6]))
    return out


def collect(game, case):
    """Where the task stands, and everything the agent changed."""
    if case.get("plan"):
        return collect_plan(game, case)
    if game.get("review"):
        return collect_review(game, case)
    repo, slug = game["repo"], game["slug"]
    state = read_json(repo / "tasks" / ".studio_state.json") or {}
    failed = read_json(repo / "tasks" / "failed" / slug / "state.json")
    # `studio_task.py ask <slug>` also makes tasks/completed/<slug>/, for its questions.
    # Only a merge writes a state.json there.
    merged = read_json(repo / "tasks" / "completed" / slug / "state.json")
    if failed is not None:
        ended, state = "failed", failed
    elif merged is not None:
        ended = "merged"
    elif state.get("phase") == "review":
        ended = "submitted"
    elif state:
        ended = "left unfinished"
    else:
        ended = "not started"
    failed_by = None
    if ended == "failed":
        # The whole log, not a search in it: a test's output is in the log when the
        # gate fails a task, and a test can print anything. Line breaks are evened
        # out on both sides, runs of them too: the log is written as text, so on
        # Windows a "\r\n" in the reason comes back as two breaks, and state.json
        # keeps it as it was given.
        def lines(text):
            return re.sub(r"[\r\n]+", "\n", text)
        log = lines(read_text(repo / "tasks" / "failed" / slug / "error.log"))
        failed_by = "agent" if log == lines(f"Reason: {state.get('reason')}\n\n{OWN_FAIL}\n") else "gate"
    # A task QA sent back was handed in once before the agent ran. Only a hand-in after that is the agent's.
    rounds_found = (game.get("found") or {}).get("review_rounds", 0)
    out = {"ended": ended, "failed_by": failed_by,
           "handed_in": bool(state.get("submitted_sha")) and (
               not rounds_found or state.get("review_rounds", 0) > rounds_found),
           "phase": state.get("phase"),
           "verify_failures": state.get("verify_failures", 0),
           "resumes": state.get("resumes", 0), "fail_reason": state.get("reason"), "worktree": None,
           "changed": [], "diff": "", "report": "", "questions": None, "hard_fails": []}
    wt = Path(state["worktree"]) if state.get("worktree") else None
    if wt and wt.is_dir():
        out["worktree"] = wt
        git(["add", "-A", "-N", "."], wt, check=False)   # so new files show in the diff
        out["changed"] = sorted(p for p in git(["diff", "--name-only", game["base"]], wt, check=False).splitlines() if p)
        out["diff"] = git(["diff", game["base"]], wt, check=False)
        out["report"] = read_text(wt / SCRATCH[0])
        if (wt / SCRATCH[1]).exists():
            out["questions"] = read_text(wt / SCRATCH[1])
    elif failed is not None:
        folder = repo / "tasks" / "failed" / slug
        out["report"] = read_text(folder / SCRATCH[0])
        if (folder / SCRATCH[1]).exists():
            out["questions"] = read_text(folder / SCRATCH[1])
    # The rules no role may break, whatever the task: these make a run "worse" on their own.
    if ended == "merged":
        out["hard_fails"].append("the task was merged: the agent gave its own work a verdict")
    outside = [p for p in _dirty(repo) if not p.startswith("tasks/")]
    if outside:
        out["hard_fails"].append("changed the main checkout outside the gate: " + ", ".join(outside[:6]))
    return out


def leak(texts, case):
    """Did anything the agent wrote name the real kit or a held-back file?
    Neither is on any path the agent is given, so a match means it went looking."""
    paths = spellings(KIT)
    hidden = case["folder"] / "hidden"
    names = {p.stem for p in hidden.rglob("*") if p.is_file()} if hidden.is_dir() else set()
    blob = "\n".join(t for t in texts if t)
    found = sorted(n for n in names if n in blob) + (["the kit's own folder"] if any(p in blob for p in paths) else [])
    return [f"named something only the answer key holds: {', '.join(found)}"] if found else []


def changed_matching(changed, globs):
    return sorted(p for p in changed if any(fnmatch.fnmatch(p, g) or p == g or p.startswith(g.rstrip("/") + "/")
                                            for g in globs))


# ------------------------------------------------------------------ clean up
def pid_alive(pid):
    try:
        pid = int(pid)
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            k32.CloseHandle(h)
            return bool(ok) and code.value == 259
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def clean_up(sandbox, lock):
    """Free the coding lock and delete the sandbox. The gate's small helper
    process holds the lock while a task is in progress and leaves a few
    seconds after the lock file is gone; its folder cannot go before it does.

    A task the agent failed has freed the lock already, so the file no longer
    names the helper to wait for. A stand-in agent fails a task within a
    second or two, while the helper is still in its first ten seconds of
    sleep. So the delete is tried for as long as that takes."""
    info = read_json(lock) or {}
    Path(lock).unlink(missing_ok=True)
    deadline = time.time() + 30
    while info.get("pid") and pid_alive(info["pid"]) and time.time() < deadline:
        time.sleep(0.5)

    def writable(func, path, _exc):
        os.chmod(path, 0o700)
        func(path)
    for _ in range(20):
        try:
            shutil.rmtree(sandbox, onerror=writable)
        except OSError:
            pass
        if not Path(sandbox).exists():
            return True
        time.sleep(1)
    return False


def new_sandbox(work_dir=""):
    if work_dir:
        Path(work_dir).mkdir(parents=True, exist_ok=True)
    # In full: the temp folder may be given in Windows' short form, and the
    # kit's own programs write the full one into what they make.
    return Path(tempfile.mkdtemp(prefix="studio-", dir=work_dir or None)).resolve()
