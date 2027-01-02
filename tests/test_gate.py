#!/usr/bin/env python3
"""Dry run of the task gate in a throwaway repo. No Godot, no agent harness, no network.

    py -3 tests/test_gate.py [--keep]

Builds a game repo from the scaffold in a temp folder (with the test command
swapped for a trivial script and the lock moved into the temp folder), then
plays the parts of Producer, Coder and QA through studio_task.py and checks
every rule the gate is there to enforce. The gate is the same for every engine
template, so the default one is used; tests/test_engines.py covers the templates.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PY = sys.executable
checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


# Started from a parent with no console, a program started without this gets a terminal window of its own.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def run(cmd, cwd, env=None, ok=None):
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, creationflags=NO_WINDOW)
    if ok is not None and (r.returncode == 0) != ok:
        print(f"  unexpected exit {r.returncode}: {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")
    return r


class Game:
    def __init__(self, root):
        self.root = root
        r = run([PY, str(KIT / "new_game.py"), "dry-run", "--name", "Dry Run", "--dest", str(root),
                 "--no-check"], KIT)
        self.made = json.loads(r.stdout)
        self.repo = Path(self.made["repo"])
        self.gate_path = self.repo / "tools" / "studio" / "studio_task.py"
        self.lock = root / "shared.lock"
        cfg_path = self.repo / "tools" / "studio" / "studio.config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg.update(verify_cmd=f'"{PY}" verify.py', worktree_init_cmd="", push=False,
                   lock_path=str(self.lock), harness="openbot")  # whatever kit.local.json says
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        (self.repo / "verify.py").write_text(
            "import pathlib, sys\nimport time\ntime.sleep(4 if pathlib.Path('SLOW').exists() else 0)\n"
            "sys.exit(1 if pathlib.Path('BROKEN').exists() else 0)\n", encoding="utf-8")
        self.git(["add", "-A"], gate=True)
        self.git(["commit", "-m", "test setup"], gate=True)

    def git(self, args, cwd=None, gate=False):
        env = dict(os.environ)
        env.pop("STUDIO_TASK", None)
        if gate:
            env["STUDIO_TASK"] = "1"
        return run(["git"] + args, cwd or self.repo, env=env)

    def gate(self, *args, cwd=None):
        env = dict(os.environ)
        env.pop("STUDIO_TASK", None)
        r = run([PY, str(self.gate_path)] + list(args), cwd or self.repo, env=env)
        try:
            out = json.loads(r.stdout)
        except Exception:
            out = {"ok": False, "action": "unparseable", "message": r.stdout + r.stderr}
        out["_code"] = r.returncode
        return out

    def brief(self, name, extra_meta="", body=None):
        p = self.root / name
        p.write_text(f"---\npriority: 100\n{extra_meta}---\n\n# {name}\n\n## Goal\nA file exists.\n\n"
                     "## Requirements\n- it exists\n\n## Verification\n- the check passes\n"
                     if body is None else body, encoding="utf-8")
        return str(p)

    def state(self):
        p = self.repo / "tasks" / ".studio_state.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


REPORT = "## Summary\n{summary}\n\n## Changes\n- one file\n\n## Designer checks\nNone\n\n## Issues\nNone\n\n## Follow-ups\nNone\n"


def main():
    keep = "--keep" in sys.argv
    root = Path(tempfile.mkdtemp(prefix="ags_gate_"))
    print(f"Throwaway folder: {root}")
    # The gate wakes agents through OpenBot. Never let a test reach the real one.
    os.environ["OPENBOT_AUTOMATION_DIR"] = str(root / "no-openbot-for-the-gate")
    try:
        g = Game(root)
        check(g.made.get("ok") and g.repo.exists(), "new_game.py must create the repo")
        check((g.repo / "AGENTS.md").read_text(encoding="utf-8").startswith("# Dry Run"),
              "placeholders must be filled in")
        check("{{" not in (g.repo / "tools/studio/studio.config.json").read_text(encoding="utf-8"),
              "no placeholder left in the config")

        print("== the hook guards main")
        (g.repo / "stray.txt").write_text("x", encoding="utf-8")
        g.git(["add", "stray.txt"])
        r = g.git(["commit", "-m", "stray"])
        check(r.returncode != 0 and "REFUSED" in r.stderr, "a direct commit to main must be refused")
        g.git(["reset", "-q", "HEAD", "--", "stray.txt"]); (g.repo / "stray.txt").unlink()
        g.git(["checkout", "-q", "-b", "side"])
        (g.repo / "side.txt").write_text("x", encoding="utf-8")
        g.git(["add", "side.txt"]); r = g.git(["commit", "-m", "side"])
        check(r.returncode == 0, "a commit on another branch is allowed")
        g.git(["checkout", "-q", "main"])
        before = g.git(["rev-parse", "main"]).stdout.strip()
        r = g.git(["merge", "side"])
        check(r.returncode != 0 and g.git(["rev-parse", "main"]).stdout.strip() == before,
              "a fast-forward merge into main must be refused")
        # The hook stops the ref moving, but git has already updated the index
        # and files by then. Put them back, as a person would.
        g.git(["reset", "-q", "--hard", "HEAD"], gate=True)
        r = g.git(["checkout", "-q", "-b", "elsewhere"])
        r = g.git(["branch", "-f", "main", "side"])
        check(g.git(["rev-parse", "main"]).stdout.strip() == before, "branch -f main must be refused")
        g.git(["checkout", "-q", "main"]); g.git(["branch", "-D", "elsewhere"])
        g.git(["branch", "-D", "side"])

        print("== queue")
        out = g.gate("queue", g.brief("bad name.md"))
        check(out["_code"] == 1, "a badly named brief must be refused")
        out = g.gate("queue", g.brief("100-no-sections.md", body="# t\n\nno sections\n"))
        check(out["_code"] == 1 and "Goal" in out["message"], "a brief without sections must be refused")
        out = g.gate("queue", g.brief("100-first.md"))
        check(out["ok"] and (g.repo / "tasks/new/100-first.md").exists(), "a valid brief must be queued")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "queue must commit what it adds")
        out = g.gate("queue", g.brief("100-again.md"))
        check(out["_code"] == 1, "a reused task number must be refused")
        out = g.gate("queue", g.brief("110-later.md", "depends_on: 105\n"))
        check(out["_code"] == 1, "depends_on that matches nothing must be refused")
        g.gate("queue", g.brief("105-second.md", "priority: 50\ndepends_on: 100\n"))
        out = g.gate("next")
        check(out.get("action") == "start" and out.get("slug") == "100-first",
              "105 has higher priority but depends on 100, so 100 goes first")

        print("== lock held by another repo")
        g.lock.write_text(json.dumps({"pid": os.getpid(), "repo": "C:/elsewhere", "task": "x"}), encoding="utf-8")
        out = g.gate("next"); check(out["_code"] == 2 and out.get("busy"), "next must report the lock busy")
        out = g.gate("start"); check(out["_code"] == 2 and g.state() is None, "start must refuse while busy")
        check((g.repo / "tasks/new/100-first.md").exists(), "a refused start must leave the task queued")
        g.lock.write_text(json.dumps({"pid": 999999, "repo": "C:/elsewhere", "task": "x"}), encoding="utf-8")

        print("== start (over a stale lock)")
        out = g.gate("start")
        check(out.get("action") == "work", "start must hand out a worktree")
        wt = Path(out["worktree"])
        check(wt.exists() and wt != g.repo and (wt / "AGENTS.md").exists(), "the worktree exists, apart from main")
        lock = json.loads(g.lock.read_text(encoding="utf-8"))
        holder = lock["pid"]
        check(Path(lock["repo"]) == g.repo and lock["task"] == "100-first", "the lock names this repo and task")
        time.sleep(1)
        out2 = g.gate("status")
        check(out2["lock"] and out2["lock"]["ours"], "the lock holder process must be alive after start exits")
        check((g.repo / "tasks/inprogress/100-first.md").exists(), "the brief moved to inprogress")
        out = g.gate("start"); check(out["_code"] == 1, "a second start must be refused")

        print("== submit refusals")
        out = g.gate("submit"); check(out["_code"] == 1 and "TASK_REPORT" in out["message"], "no report, no submit")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="The first file exists."), encoding="utf-8")
        out = g.gate("submit"); check(out["_code"] == 1 and "no changes" in out["message"], "no changes, no submit")
        (wt / "feature.txt").write_text("v1\n", encoding="utf-8")
        (wt / "tasks" / "sneaky.md").write_text("x", encoding="utf-8")
        out = g.gate("submit"); check(out["_code"] == 1 and "protected" in out["message"], "tasks/ is protected")
        (wt / "tasks" / "sneaky.md").unlink()
        (wt / "tools/studio/studio.config.json").write_text("{}", encoding="utf-8")
        out = g.gate("submit"); check(out["_code"] == 1 and "protected" in out["message"], "tools/studio/ is protected")
        g.git(["checkout", "--", "tools/studio/studio.config.json"], cwd=wt)
        (wt / "TASK_QUESTIONS.json").write_text("{not json", encoding="utf-8")
        out = g.gate("submit"); check(out["_code"] == 1 and "TASK_QUESTIONS" in out["message"], "bad questions refused")
        (wt / "TASK_QUESTIONS.json").unlink()
        (wt / "BROKEN").write_text("x", encoding="utf-8")
        out = g.gate("submit")
        check(out["_code"] == 1 and out.get("action") == "fix" and g.state()["verify_failures"] == 1,
              "failing tests must be handed back")
        (wt / "BROKEN").unlink()

        print("== submit, review, changes, resubmit, pass")
        out = g.gate("submit"); check(out.get("action") == "wait_for_review", "passing tests go to review")
        check(not (g.repo / "feature.txt").exists(), "nothing reaches main before QA")
        out = g.gate("next"); check(out["_code"] == 2 and out.get("action") == "wait", "the Coder waits during review")
        out = g.gate("finish"); check(out["_code"] == 1, "finish before approval must be refused")
        out = g.gate("next", "--role", "qa"); check(out.get("action") == "review", "QA is given the review")
        out = g.gate("verdict", "changes"); check(out["_code"] == 1, "'changes' needs notes")
        (wt / "feature.txt").write_text("qa edit\n", encoding="utf-8")
        out = g.gate("verdict", "pass"); check(out["_code"] == 1 and "changed" in out["message"], "QA may not edit")
        g.git(["checkout", "--", "feature.txt"], cwd=wt)
        notes = root / "notes.md"; notes.write_text("feature.txt should say v2, not v1. Seen by reading it.", encoding="utf-8")
        out = g.gate("verdict", "changes", "--notes-file", str(notes))
        check(out.get("action") == "changes" and (wt / "QA_NOTES.md").exists(), "changes are handed back with notes")
        out = g.gate("next", "--role", "qa"); check(out["_code"] == 2, "nothing for QA after its verdict")
        out = g.gate("next"); check(out.get("action") == "resume" and out.get("qa_notes"), "the Coder resumes with the notes")
        (wt / "feature.txt").write_text("v2\n", encoding="utf-8")
        out = g.gate("submit"); check(out.get("action") == "wait_for_review" and out.get("round") == 2, "second round")
        out = g.gate("verdict", "pass", "--notes", "Reads v2 now.")
        check(out.get("action") == "done" and out.get("commit"), "a pass merges the task")
        check((g.repo / "feature.txt").read_text(encoding="utf-8").strip() == "v2", "the change is on main")
        rec = g.repo / "tasks/completed/100-first"
        check((rec / "report.md").exists() and (rec / "qa_verdict.json").exists()
              and (rec / "100-first.md").exists() and (rec / "diff.txt").exists(), "the record is archived")
        # The game ignores QA_VERDICT.json, and where git ignores case that rule matches the archived copy too.
        check("tasks/completed/100-first/qa_verdict.json" in g.git(["ls-files", "--", "tasks/completed"]).stdout.split(),
              "QA's verdict is committed with the record")
        check("100-first" in (g.repo / "tasks/completed/INDEX.md").read_text(encoding="utf-8"), "the index has the task")
        check(not wt.exists() and g.state() is None and not g.lock.exists(), "worktree, state and lock are gone")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "main is clean after the merge")
        check("task/100-first" not in g.git(["branch"]).stdout, "the task branch is deleted")
        subject = g.git(["log", "-2", "--format=%s"]).stdout
        check("100-first: The first file exists." in subject, "the commit message is the report summary")
        for name in ("TASK_REPORT.md", "QA_VERDICT.json", "QA_NOTES.md"):
            check(not (g.repo / name).exists() and name not in g.git(["ls-files"]).stdout,
                  f"{name} must never reach main")
        # The holder looks at the lock file every few seconds, and not at all in its first ten.
        deadline = time.monotonic() + 20
        while pid_alive(holder) and time.monotonic() < deadline:
            time.sleep(0.5)
        check(not pid_alive(holder), "the lock holder process exits once the lock is released")

        print("== questions, and the dependency is now met")
        # A rule that matches the archived verdict on every system, as the game's own rule does on Windows and macOS.
        with open(g.repo / ".gitignore", "a", encoding="utf-8", newline="\n") as f:
            f.write("qa_verdict.json\n")
        g.git(["add", ".gitignore"], gate=True); g.git(["commit", "-q", "-m", "ignore the archived verdict"], gate=True)
        out = g.gate("next"); check(out.get("slug") == "105-second", "105 is runnable now that 100 is done")
        out = g.gate("start"); wt = Path(out["worktree"])
        (wt / "second.txt").write_text("x\n", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="The second file exists."), encoding="utf-8")
        (wt / "TASK_QUESTIONS.json").write_text(json.dumps({"title": "Pick", "summary": "s", "links": [], "questions": [
            {"id": "q1", "question": "A or B?", "context": "c", "options": [{"label": "A", "detail": "a"}, {"label": "B", "detail": "b"}],
             "recommended": 0, "multi": False}]}), encoding="utf-8")
        g.gate("submit")
        out = g.gate("verdict", "pass", "--notes", "ok")
        check(out.get("questions") == 1, "finish reports the question count")
        q = json.loads((g.repo / "tasks/completed/105-second/questions.json").read_text(encoding="utf-8"))
        check(q["questions"][0]["id"] == "q1" and q["from"] == "Coder", "questions are archived, normalised")
        check("TASK_QUESTIONS.json" not in g.git(["ls-files"]).stdout, "the questions file never reaches main")
        check("tasks/completed/105-second/qa_verdict.json" in g.git(["ls-files", "--", "tasks/completed"]).stdout.split(),
              "QA's verdict is committed even when an ignore rule names it")
        check(g.git(["status", "--porcelain", "--ignored", "--", "tasks/completed"]).stdout.strip() == "",
              "nothing in the finished tasks' records is left out of git")
        # A record as a gate before this one left it, or a merge that broke part way: the verdict on disk, not in git.
        g.git(["rm", "-q", "--cached", "tasks/completed/100-first/qa_verdict.json"], gate=True)
        g.git(["commit", "-q", "-m", "a verdict an earlier gate left out"], gate=True)
        left_out = "tasks/completed/100-first/qa_verdict.json" not in g.git(["ls-files", "--", "tasks/completed"]).stdout.split()

        print("== abandoned task, fail, retry")
        g.gate("queue", g.brief("120-abandon.md"))
        out = g.gate("start"); wt = Path(out["worktree"])
        for i in range(3):
            out = g.gate("next"); check(out.get("action") == "resume" and out.get("resume") == i + 1, f"resume {i + 1}")
        out = g.gate("next")
        check(out.get("action") == "failed" and (g.repo / "tasks/failed/120-abandon/error.log").exists(),
              "the fourth run fails the abandoned task")
        check(left_out and "tasks/completed/100-first/qa_verdict.json" in g.git(["ls-files", "--", "tasks/completed"]).stdout.split()
              and g.git(["status", "--porcelain", "--ignored", "--", "tasks/completed"]).stdout.strip() == "",
              "a verdict that was left out of git is committed the next time a task fails, merges or is sent back")
        check(wt.exists() and not g.lock.exists() and g.state() is None, "a failed task keeps its worktree and frees the lock")
        out = g.gate("retry", "120-abandon")
        check(out.get("action") == "requeued" and (g.repo / "tasks/new/120-abandon.md").exists() and not wt.exists(),
              "retry requeues for a fresh start")
        out = g.gate("start"); wt = Path(out["worktree"])
        out = g.gate("fail", "--reason", "x"); check(out["_code"] == 1, "fail needs a real reason")
        out = g.gate("fail", "--reason", "The brief contradicts AGENTS.md rule 2.")
        check(out.get("action") == "failed" and not g.lock.exists(), "fail releases the lock")
        g.gate("retry", "120-abandon")

        print("== too many failed test runs; too many review rounds")
        out = g.gate("start"); wt = Path(out["worktree"])
        (wt / "a.txt").write_text("x", encoding="utf-8"); (wt / "BROKEN").write_text("x", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="Broken on purpose."), encoding="utf-8")
        g.gate("submit"); g.gate("submit")
        out = g.gate("submit")
        check(out.get("action") == "failed" and "verification failed" in out.get("reason", ""),
              "the third failed test run fails the task")
        g.gate("retry", "120-abandon")
        out = g.gate("start"); wt = Path(out["worktree"])
        (wt / "a.txt").write_text("x", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="Round trip."), encoding="utf-8")
        g.gate("submit"); g.gate("verdict", "changes", "--notes", "Needs more, see the brief's first requirement.")
        g.gate("next"); (wt / "a.txt").write_text("y", encoding="utf-8"); g.gate("submit")
        out = g.gate("verdict", "changes", "--notes", "Still not what the brief asks for in requirement one.")
        check(out.get("action") == "failed", "a second 'changes' verdict fails the task for the designer to see")
        g.gate("retry", "120-abandon")

        print("== STOP file")
        (g.repo / "tasks/STOP").write_text("", encoding="utf-8")
        out = g.gate("next"); check(out["_code"] == 2 and "STOP" in out["message"], "STOP holds the queue")
        out = g.gate("start"); check(out["_code"] == 2, "STOP refuses start")
        (g.repo / "tasks/STOP").unlink()

        print("== merge conflict goes back to the Coder")
        out = g.gate("start"); wt = Path(out["worktree"])
        (wt / "feature.txt").write_text("task version\n", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="Changes the feature file."), encoding="utf-8")
        g.gate("submit")
        (g.repo / "feature.txt").write_text("main moved on\n", encoding="utf-8")
        g.git(["add", "feature.txt"], gate=True); g.git(["commit", "-m", "designer edit"], gate=True)
        out = g.gate("verdict", "pass", "--notes", "ok")
        check(out["_code"] == 1 and out.get("action") == "changes" and g.state()["phase"] == "changes",
              "a conflict returns the task to the Coder")
        check(g.git(["status", "--porcelain"]).stdout.strip() in ("", "D tasks/new/120-abandon.md", " D tasks/new/120-abandon.md")
              or "feature.txt" not in g.git(["status", "--porcelain"]).stdout, "main is left without a half merge")
        g.git(["merge", "main", "-X", "ours", "-m", "merge main"], cwd=wt)
        out = g.gate("submit"); check(out.get("action") == "wait_for_review", "resubmitted after resolving")
        out = g.gate("verdict", "pass", "--notes", "ok"); check(out.get("action") == "done", "then it merges")

        print("== dirty main blocks the merge and keeps the approval")
        g.gate("queue", g.brief("130-dirty.md"))
        out = g.gate("start"); wt = Path(out["worktree"])
        (wt / "d.txt").write_text("x", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="Adds d."), encoding="utf-8")
        g.gate("submit")
        (g.repo / "feature.txt").write_text("uncommitted\n", encoding="utf-8")
        out = g.gate("verdict", "pass", "--notes", "ok")
        check(out["_code"] == 1 and g.state()["phase"] == "approved", "a dirty main checkout stops the merge")
        g.git(["checkout", "--", "feature.txt"])
        out = g.gate("next"); check(out.get("action") == "finish", "next says to finish")
        out = g.gate("finish"); check(out.get("action") == "done", "finish completes it once main is clean")

        print("== a worktree folder that is in use when its task merges")
        # Windows will not delete a folder while a program is in it or has one of its
        # files open. QA's shell is often in the worktree when it gives its verdict.
        # The merge must go through, and the folder must go once it is free. Elsewhere
        # the folder goes at once, so the checks on what is left are for Windows.
        windows = os.name == "nt"
        gate_log = g.repo / "tools/studio/studio.log"
        (root / "sit.py").write_text(
            "import sys, time\nfrom pathlib import Path\nready, release = Path(sys.argv[1]), Path(sys.argv[2])\n"
            "f = open(sys.argv[3]) if len(sys.argv) > 3 else None\nready.write_text('')\nend = time.time() + 120\n"
            "while not release.exists() and time.time() < end:\n    time.sleep(0.05)\n", encoding="utf-8")

        def submitted(slug, name, read_only=False):
            g.gate("queue", g.brief(f"{slug}.md"))
            wt = Path(g.gate("start", slug)["worktree"])
            (wt / name).write_text("x\n", encoding="utf-8")
            (wt / "TASK_REPORT.md").write_text(REPORT.format(summary=f"Adds {name}."), encoding="utf-8")
            check(g.gate("submit").get("action") == "wait_for_review", f"{slug} is ready for review")
            if read_only:  # what a test run leaves, which git ignores: a file and a folder nobody may change
                (wt / "__pycache__").mkdir()
                (wt / "__pycache__" / "old.pyc").write_text("x", encoding="utf-8")
                os.chmod(wt / "__pycache__" / "old.pyc", 0o444)
                os.chmod(wt / "__pycache__", 0o555)
            return wt

        def listed(wt):
            return wt.name in g.git(["worktree", "list"]).stdout

        def gone_after_next(wt):
            """`next` is where every run of a role starts. A few goes, for a virus scanner looking at the folder."""
            for _ in range(5):
                out = g.gate("next")
                if not wt.exists():
                    break
                time.sleep(1)
            return out.get("action") == "idle" and not wt.exists()

        for slug, how in (("140-sat-in", "a program is in it"), ("145-held-open", "a program has one of its files open")):
            name = slug + ".txt"
            wt = submitted(slug, name, read_only=windows and "open" in slug)
            ready, release = root / f"READY-{slug}", root / f"RELEASE-{slug}"
            sitter = subprocess.Popen([PY, str(root / "sit.py"), str(ready), str(release)]
                                      + ([str(wt / name)] if "open" in slug else []),
                                      cwd=str(wt if "sat-in" in slug else root), creationflags=NO_WINDOW)
            try:
                deadline = time.time() + 30
                while not ready.exists() and time.time() < deadline:
                    time.sleep(0.05)
                check(ready.exists(), f"the helper for {slug} started")
                out = g.gate("verdict", "pass", "--notes", "ok")
                check(out.get("action") == "done" and (g.repo / name).exists() and g.state() is None
                      and not g.lock.exists(), f"a task merges while {how}: {out.get('message')}")
                check(not listed(wt) and f"task/{slug}" not in g.git(["branch"]).stdout,
                      "and git has let go of its worktree and its branch")
                if windows:
                    check(wt.exists() and f"WARN: could not remove worktree {wt}" in gate_log.read_text(encoding="utf-8"),
                          f"on Windows the folder cannot be deleted while {how}, and the log says so")
                    check(wt.exists() and ("open" in slug) == any(wt.iterdir()),
                          "it is left empty, or half deleted when a file was open")
                    out = g.gate("next")
                    check(out.get("action") == "idle" and wt.exists(),
                          "a later command works, and leaves the folder while it is in use")
                else:
                    check(not wt.exists(), "elsewhere the folder is deleted with the merge")
            finally:
                release.write_text("", encoding="utf-8")
                try:
                    sitter.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    sitter.kill()
            out = g.gate("status")
            check(out.get("ok") and wt.exists() == windows, "`status` only reads: it deletes nothing")
            check(gone_after_next(wt), f"the next run of a role deletes the folder once nothing is in it ({slug})")
            if windows:
                check(f"Removed the folder a merged task left behind: {wt}" in gate_log.read_text(encoding="utf-8"),
                      "and the log says it did")
        worktrees = wt.parent
        left140 = worktrees / "140-sat-in"

        # Started as `py` or from a venv, a launcher stays in the folder and the next run clears it.
        wt = submitted("150-from-inside", "inside.txt")
        out = g.gate("verdict", "pass", "--notes", "ok", cwd=wt)
        check(out.get("action") == "done" and (sys.prefix != sys.base_prefix or not wt.exists()),
              "a verdict given from inside the worktree, with nothing else there, leaves no folder: the gate steps out first "
              "(not looked at from a venv, where a launcher stays in the folder)")
        check(gone_after_next(wt), "and none after the next run, however Python was started")

        # Git could not delete this one anywhere: a folder nobody may change, with a file in it.
        wt = submitted("152-read-only", "ro.txt", read_only=True)
        outside = root / "outside-152.txt"
        outside.write_text("x", encoding="utf-8")
        os.chmod(outside, 0o400)
        if not windows:  # a second name for a file that is not the task's, as a package cache makes them
            os.chmod(wt / "__pycache__", 0o755)
            os.link(outside, wt / "__pycache__" / "linked.pyc")
            os.chmod(wt / "__pycache__", 0o555)
        out = g.gate("verdict", "pass", "--notes", "ok")
        was_left = wt.exists()  # not for an administrator, whom no mode stops
        status = g.gate("status")
        check(out.get("action") == "done" and status.get("ok") and wt.exists() == was_left,
              "a task merges with a read-only folder in its worktree, and `status` deletes nothing")
        g.gate("next")
        check(not wt.exists(), "a folder left because of a read-only file or folder is deleted by the next run, in one go")
        check(outside.exists() and (windows or outside.stat().st_mode & 0o777 == 0o400),
              "and a file outside it that has a second name inside is left as it was")
        if wt.exists():  # so that the throwaway folder can still be deleted at the end
            os.chmod(wt / "__pycache__", 0o700)
        os.chmod(outside, 0o600)

        # What the next run may delete: only the folder of a merged task that is no longer a checkout of anything.
        left140.mkdir(exist_ok=True)
        (left140 / "old.txt").write_text("x", encoding="utf-8")
        (left140 / ".git").write_text("not what git writes\n", encoding="utf-8")
        g.gate("next")
        check((left140 / "old.txt").exists(), "a folder whose .git cannot be read as git writes it is left alone")
        (left140 / ".git").write_text(f"gitdir: {(g.repo / '.git/worktrees/140-sat-in').as_posix()}\n", encoding="utf-8")
        out = g.gate("next", cwd=left140)
        check(out.get("action") == "idle" and (left140 / "old.txt").exists(),
              "a command run from inside a leftover folder works and leaves it")
        check(gone_after_next(left140),
              "a folder a merged task left behind is deleted, files and all, its .git file too when that names a folder that is gone")
        g.git(["worktree", "add", str(left140), "-b", "side-140", "main"], gate=True)
        g.gate("next")
        check((left140 / "AGENTS.md").exists() and listed(left140),
              "a folder git still has as a worktree is never deleted, even where a merged task once worked")
        (left140 / ".git").unlink()  # as when git is part way through removing it
        g.gate("next")
        check((left140 / "AGENTS.md").exists(), "and not when its .git file is gone but git still lists it")
        shutil.rmtree(left140, ignore_errors=True)
        g.git(["worktree", "prune"], gate=True); g.git(["branch", "-D", "side-140"], gate=True)
        # A second clone of the game beside this one has the same worktrees folder and has not merged the task yet.
        clone = root / "second-clone"
        run(["git", "init", "-q", str(clone)], root, ok=True)
        run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "x"], clone, ok=True)
        run(["git", "worktree", "add", "-q", str(left140), "-b", "task/140-sat-in"], clone, ok=True)
        (left140 / "unmerged.txt").write_text("x", encoding="utf-8")
        g.gate("next")
        check((left140 / "unmerged.txt").exists(), "a folder another repo has as a worktree is never deleted")
        run(["git", "worktree", "remove", "--force", str(left140)], clone, ok=True)
        elsewhere = root / "elsewhere-140"
        elsewhere.mkdir()
        (elsewhere / "keep.txt").write_text("x", encoding="utf-8")
        if windows:  # a junction: it needs no special rights
            run(["cmd", "/c", "mklink", "/J", str(left140), str(elsewhere)], root, ok=True)
        else:
            os.symlink(elsewhere, left140, target_is_directory=True)
        g.gate("next")
        check((elsewhere / "keep.txt").exists(), "a link in that place to a folder somewhere else is not followed")
        os.rmdir(left140) if windows else os.unlink(left140)
        other = worktrees / "not-a-task"
        other.mkdir()
        (other / "notes.txt").write_text("x", encoding="utf-8")

        # A failed task's folder that could not be deleted is still there when the task starts again.
        g.gate("queue", g.brief("155-again.md"))
        left150 = worktrees / "150-from-inside"
        left150.mkdir(exist_ok=True)
        (left150 / "old.txt").write_text("x", encoding="utf-8")
        first = Path(g.gate("start", "155-again")["worktree"])
        check(not left150.exists(), "`start` deletes what a merged task left behind too, and so does every command that takes a turn")
        g.gate("fail", "--reason", "Only here so that it can be started again.")
        g.gate("retry", "155-again")
        first.mkdir(exist_ok=True)
        (first / "half-deleted.txt").write_text("x", encoding="utf-8")
        out = g.gate("start", "155-again")
        wt = Path(out.get("worktree") or first)
        check(out.get("action") == "work" and wt != first and (wt / "AGENTS.md").exists(),
              f"a task starts again beside a folder its last run left behind: {out.get('message')}")
        (wt / "again.txt").write_text("x\n", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="Adds again.txt."), encoding="utf-8")
        g.gate("submit")
        out = g.gate("verdict", "pass", "--notes", "ok")
        check(out.get("action") == "done" and not wt.exists(), "and it merges from the folder with the other name")
        wt.mkdir()
        (wt / "old.txt").write_text("x", encoding="utf-8")
        check(gone_after_next(wt), "what such a task leaves behind is deleted too, under its other name")
        check((first / "half-deleted.txt").exists() and (other / "notes.txt").exists(),
              "and no command deletes a folder that no merged task worked in")
        shutil.rmtree(first, ignore_errors=True); shutil.rmtree(other, ignore_errors=True)
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "main is clean after all of that")

        print("== the Producer's list of tasks that ended")
        def ends(name, how="pass"):
            if not (g.repo / "tasks" / "new" / f"{name}.md").exists():
                g.gate("queue", g.brief(f"{name}.md"))
            wt = Path(g.gate("start", name)["worktree"])
            if how == "fail":
                return g.gate("fail", "--reason", "Only here so that the Producer has a failed task.")
            (wt / f"{name}.txt").write_text("x\n", encoding="utf-8")
            (wt / "TASK_REPORT.md").write_text(REPORT.format(summary=f"Adds {name}.txt."), encoding="utf-8")
            g.gate("submit")
            return g.gate("verdict", "pass", "--notes", "ok")

        def todo(out=None):
            # A gate that prints no list at all must fail these checks, not stop the run.
            listed = (out or g.gate("status")).get("for_producer")
            ok = isinstance(listed, dict) and all(isinstance(listed.get(k), list) for k in ("merged", "failed"))
            return listed if ok else {"merged": ["(no for_producer)"], "failed": ["(no for_producer)"]}

        first = todo()
        check("100-first" in first["merged"] and "155-again" in first["merged"]
              and first["merged"].index("100-first") < first["merged"].index("155-again"),
              f"`status` names every merged task the Producer has not processed, oldest first: {first}")
        out = g.gate("processed", *first["merged"], *first["failed"])
        check(out.get("action") == "processed" and out.get("marked") == first["merged"] + first["failed"]
              and todo() == {"merged": [], "failed": []}, f"`processed` takes the named tasks off the list: {out.get('message')}")
        check("for the Producer" not in g.gate("status")["message"], "an empty list is not in the status line")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "`processed` commits the marks it makes")

        check(ends("160-merges").get("action") == "done" and ends("165-fails", "fail").get("action") == "failed",
              "one more task merges and one fails")
        out = g.gate("status")
        check(todo(out) == {"merged": ["160-merges"], "failed": ["165-fails"]}
              and "for the Producer to process: 1 merged, 1 failed" in out["message"],
              f"a task that merges and one that fails are both on the list: {out.get('for_producer')}")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "the list is in the tasks' own committed records")

        head = g.git(["rev-parse", "HEAD"]).stdout.strip()
        out = g.gate("processed", "160-merges", "no-such-task")
        check(out["_code"] == 1 and "no-such-task" in out["message"] and todo()["merged"] == ["160-merges"]
              and g.git(["rev-parse", "HEAD"]).stdout.strip() == head,
              "a name that is no task is refused, and nothing is marked")
        stray = g.repo / "tasks" / "backlog" / "written-by-hand.md"
        stray.parent.mkdir(parents=True, exist_ok=True)
        stray.write_text("x", encoding="utf-8")
        out = g.gate("processed", "160-merges")
        check(out.get("marked") == ["160-merges"] and todo(out) == {"merged": [], "failed": ["165-fails"]},
              f"one task is marked and the other stays on the list: {out.get('message')}")
        check(g.git(["log", "-1", "--format=%s"]).stdout.strip() == "processed: 160-merges"
              and g.git(["show", "--name-only", "--format=", "HEAD"]).stdout.split() == ["tasks/completed/160-merges/state.json"]
              and g.git(["status", "--porcelain"]).stdout.split() == ["??", "tasks/backlog/written-by-hand.md"],
              "`processed` commits the task's record and nothing else under tasks/")
        stray.unlink()
        head = g.git(["rev-parse", "HEAD"]).stdout.strip()
        out = g.gate("processed", "160-merges")
        check(out.get("ok") and out.get("marked") == [] and out.get("not_listed") == ["160-merges"]
              and g.git(["rev-parse", "HEAD"]).stdout.strip() == head, "marking a task twice changes nothing")

        out = g.gate("processed", "165-fails")
        status = g.gate("status")
        check(out.get("marked") == ["165-fails"] and todo(status)["failed"] == [] and "165-fails" in status["failed"],
              "a failed task leaves the list when it is marked, and stays a failed task")
        g.gate("retry", "165-fails")
        check(ends("165-fails", "fail").get("action") == "failed" and todo()["failed"] == ["165-fails"],
              "a task that fails again is on the list again")
        g.gate("retry", "165-fails")
        out = g.gate("processed", "165-fails")
        check(todo() == {"merged": [], "failed": []} and out.get("ok") and out.get("not_listed") == ["165-fails"],
              f"a task sent back with `retry` has left the list, and naming it is no mistake: {out.get('message')}")
        check(ends("165-fails").get("action") == "done" and todo() == {"merged": ["165-fails"], "failed": []},
              "and when it merges it is on the list as merged")

        # A record written before the gate kept the list has no mark at all. A game that
        # takes this gate over must not get every task it ever finished handed back.
        record = g.repo / "tasks" / "completed" / "165-fails" / "state.json"
        old = json.loads(record.read_text(encoding="utf-8"))
        old.pop("for_producer", None)
        record.write_text(json.dumps(old, indent=2), encoding="utf-8")
        g.git(["commit", "-q", "-m", "a record from an older gate", "--", "tasks/completed/165-fails/state.json"], gate=True)
        out = g.gate("processed", "165-fails")
        check(todo() == {"merged": [], "failed": []} and out.get("ok") and out.get("marked") == [],
              "a record from before the gate kept the list is never on it")

        # Oldest first is by when a task ended, not by its name.
        ends("175-ends-first"); ends("170-ends-second")
        ends("185-fails-first", "fail"); ends("180-fails-second", "fail")
        check(todo() == {"merged": ["175-ends-first", "170-ends-second"], "failed": ["185-fails-first", "180-fails-second"]},
              f"the list is in the order the tasks ended, whatever their names: {todo()}")

        # Git busy with another command: the mark is not left written and uncommitted,
        # which would take the task off the list and leave the checkout changed.
        record = g.repo / "tasks" / "completed" / "175-ends-first" / "state.json"
        as_it_was = record.read_bytes()
        index_lock = g.repo / ".git" / "index.lock"
        index_lock.write_text("", encoding="utf-8")
        out = g.gate("processed", "175-ends-first", "185-fails-first")
        index_lock.unlink()
        check(out["_code"] == 2 and "again" in out.get("message", "") and record.read_bytes() == as_it_was
              and g.git(["status", "--porcelain"]).stdout.strip() == ""
              and todo()["merged"] == ["175-ends-first", "170-ends-second"],
              f"with git busy `processed` marks nothing, leaves the records as they were and says to run it again: {out.get('message')}")
        # The same when git takes the records and then refuses the commit: nothing stays staged.
        no_hooks = root / "hooks-that-refuse"
        no_hooks.mkdir()
        (no_hooks / "pre-commit").write_bytes(b"#!/bin/sh\nexit 1\n")
        os.chmod(no_hooks / "pre-commit", 0o755)
        g.git(["config", "core.hooksPath", str(no_hooks)])
        out = g.gate("processed", "175-ends-first", "185-fails-first")
        g.git(["config", "core.hooksPath", "tools/studio/hooks"])
        check(out["_code"] == 1 and record.read_bytes() == as_it_was
              and g.git(["diff", "--cached", "--name-only"]).stdout.strip() == ""
              and g.git(["status", "--porcelain"]).stdout.strip() == ""
              and todo() == {"merged": ["175-ends-first", "170-ends-second"], "failed": ["185-fails-first", "180-fails-second"]},
              f"when the commit is refused, `processed` leaves nothing written and nothing staged: {out.get('message')}")
        out = g.gate("processed", "175-ends-first", "185-fails-first")
        check(out.get("marked") == ["175-ends-first", "185-fails-first"]
              and todo(out) == {"merged": ["170-ends-second"], "failed": ["180-fails-second"]},
              "and the same command works once git is free")
        g.gate("retry", "185-fails-first"); g.gate("retry", "180-fails-second")
        ends("185-fails-first"); ends("180-fails-second")
        out = g.gate("processed", "170-ends-second", "185-fails-first", "180-fails-second")
        check(len(out.get("marked") or []) == 3 and todo() == {"merged": [], "failed": []},
              "the list is empty again once everything is marked")
        damaged = g.repo / "tasks" / "completed" / "damaged-by-hand"
        damaged.mkdir()
        (damaged / "state.json").write_bytes(b"\xff\xfe not text")
        out = g.gate("status")
        shutil.rmtree(damaged)
        check(out.get("ok") and todo(out) == {"merged": [], "failed": []},
              f"a record that is not text is skipped, and `status` still answers: {out.get('message')}")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "main is clean after the Producer's list")

        print("== ask, commit, lock-run")
        qf = root / "q.json"
        qf.write_text(json.dumps({"title": "Playtest", "summary": "s", "questions": [
            {"question": "Keep it?", "options": ["Yes", "No"]}]}), encoding="utf-8")
        out = g.gate("ask", "playtest-2026-11-20", str(qf)); check(out["_code"] == 1 and "from" in out["message"], "ask needs a 'from'")
        qf.write_text(json.dumps({"title": "Playtest", "summary": "s", "from": "Playtester", "questions": [
            {"question": "Keep it?", "options": ["Yes", "No"]}]}), encoding="utf-8")
        out = g.gate("ask", "playtest-2026-11-20", str(qf))
        check(out.get("questions") == 1 and (g.repo / "tasks/completed/playtest-2026-11-20/questions.json").exists(), "ask files questions")
        (g.repo / "design" / "combat").mkdir(parents=True)
        (g.repo / "design/combat/DECISIONS.md").write_text("# Decisions\n", encoding="utf-8")
        out = g.gate("commit", "-m", "design: combat decisions", "design/combat/DECISIONS.md")
        check(out.get("action") == "committed", "design documents can be committed")
        (g.repo / "scripts/hack.gd").write_text("extends Node\n", encoding="utf-8")
        out = g.gate("commit", "-m", "sneak some code in", "scripts/hack.gd")
        check(out["_code"] == 1, "code cannot be committed around a task")
        (g.repo / "scripts/hack.gd").unlink()
        elsewhere = Path(tempfile.mkdtemp())             # an agent's own folder, outside the checkout
        (g.repo / "design/combat/DECISIONS.md").write_text("# Decisions\n- two\n", encoding="utf-8")
        out = g.gate("commit", "-m", "design: from an agent folder", "design/combat/DECISIONS.md", cwd=elsewhere)
        check(out.get("action") == "committed", "a relative path from outside the checkout means the checkout's file")
        (g.repo / "design/combat/DECISIONS.md").write_text("# Decisions\n- three\n", encoding="utf-8")
        out = g.gate("commit", "-m", "design: from a subfolder", "DECISIONS.md", cwd=g.repo / "design" / "combat")
        check(out.get("action") == "committed", "inside the checkout a relative path is relative to where you are")
        wt = (g.repo / json.loads((g.repo / "tools/studio/studio.config.json").read_text(encoding="utf-8"))
              .get("worktree_root", "../worktrees")).resolve() / "some-task"
        wt.mkdir(parents=True, exist_ok=True)
        out = g.gate("commit", "-m", "design: from a worktree", "design/combat/DECISIONS.md", cwd=wt)
        check(out["_code"] == 1 and "worktree" in out.get("message", ""), "commit refuses a relative path from a task worktree")
        shutil.rmtree(wt, ignore_errors=True)
        out = g.gate("lock-run", "--", PY, "-c", "import sys; sys.exit(0)")
        check(out.get("exit_code") == 0 and not g.lock.exists(), "lock-run runs and releases")
        named = ("import os, re, sys; sys.exit(0 if re.fullmatch('%s-[0-9]{8}T[0-9]{6}Z', "
                 "os.environ.get('STUDIO_LOCK_RUN', '')) else 3)")
        out, plain = g.gate("lock-run", "--label", "playtest", "--", PY, "-c", named % "playtest"), g.gate("lock-run", "--", PY, "-c", named % "lock-run")
        wrong = g.gate("lock-run", "--label", "playtest", "--", PY, "-c", named % "something-else")
        long = g.gate("lock-run", "--label", "x" * 95, "--", PY, "-c", named % ("x" * 60))
        check(out.get("exit_code") == 0 and plain.get("exit_code") == 0 and wrong.get("exit_code") == 3 and long.get("exit_code") == 0,
              "lock-run gives what it runs a name for the run, from its label and the time, and a long label never pushes the time out")
        g.lock.write_text(json.dumps({"pid": os.getpid(), "repo": "C:/elsewhere", "task": "x"}), encoding="utf-8")
        out = g.gate("lock-run", "--", PY, "-c", "pass"); check(out["_code"] == 2, "lock-run refuses while busy")
        g.lock.unlink()

        print("== answers: the inbox page, the gate, and chat")
        shot = root / "shot.png"; shot.write_bytes(b"\x89PNG fake")
        qf.write_text(json.dumps({"title": "Look", "summary": "s", "from": "Playtester", "questions": [
            {"id": "q1", "question": "Which?", "options": ["A", "B"], "recommended": 1, "media": ["missing.png"]}]}),
            encoding="utf-8")
        out = g.gate("ask", "look-1", str(qf)); check(out["_code"] == 1 and "missing.png" in out["message"], "ask refuses missing media")
        check(not (g.repo / "tasks/completed/look-1").exists(), "a refused ask leaves nothing behind")
        qf.write_text(json.dumps({"title": "Look", "summary": "s", "from": "Playtester", "questions": [
            {"id": "q1", "question": "Which?", "options": ["A", "B"], "recommended": 1, "media": ["shot.png"]},
            {"id": "q2", "question": "Any of?", "options": ["X", "Y", "Z"], "multi": True}]}), encoding="utf-8")
        out = g.gate("ask", "look-1", str(qf)); check(out.get("questions") == 2, "ask files questions with media")
        q = json.loads((g.repo / "tasks/completed/look-1/questions.json").read_text(encoding="utf-8"))
        media = q["questions"][0]["media"]
        check(media == ["tasks/completed/look-1/media/q1_1.png"] and (g.repo / media[0]).exists()
              and media[0] in g.git(["ls-files"]).stdout, "media is copied into the record and committed")
        out = g.gate("status")
        check(set(out["questions"]["open"]) == {"105-second", "playtest-2026-11-20", "look-1"}, "status lists open question sets")
        out = g.gate("answers"); check(out["_code"] == 2 and len(out["still_open"]) == 3, "no answers yet is 'not now'")
        out = g.gate("answers", "--open"); check(len(out["open"]) == 3 and out["open"][0]["questions"], "--open lists the questions")

        sys.path.insert(0, str(KIT / "inbox"))
        import inbox_server
        import contextlib
        import io
        import socket
        import threading
        import urllib.error
        import urllib.request
        inbox_server.PROJECTS = root
        inbox_server.AUTOMATION = root / "no-openbot"
        inbox_server.NOTIFY_QUIET = 1.0  # long enough to see "pending" before the message goes
        srv = inbox_server.ThreadingHTTPServer(("127.0.0.1", 0), inbox_server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def http(path, body=None, headers=None):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                         headers=headers if headers is not None else
                                         ({"Content-Type": "application/json", "X-Studio-Inbox": "1"} if body is not None else {}))
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()

        code, raw = http("/"); check(code == 200 and b"Studio Inbox" in raw, "the page is served")
        code, raw = http("/api/state"); st = json.loads(raw)
        game = st["games"][0]
        check(len(st["games"]) == 1 and game["name"] == "Dry Run" and len(game["sets"]) == 3
              and all(s["state"] == "open" for s in game["sets"]), "the page lists the game's open sets")
        gid = game["id"]
        w = game["work"]
        check(w["ok"] and w["task"] is None and w["queue"] == [] and w["lock"] is None, "the queue tab's data: idle and empty")
        check(w["done"] >= 3 and w["recent"][0]["slug"] and w["recent"][0]["summary"], "merged tasks are listed, newest first")
        g.gate("queue", g.brief("300-shown.md"))
        g.gate("queue", g.brief("305-later.md", "depends_on: 300\n"))
        inbox_server._status.clear()
        w = json.loads(http("/api/state")[1])["games"][0]["work"]
        check([q["slug"] for q in w["queue"]] == ["300-shown", "305-later"] and w["queue"][0]["title"] == "300-shown.md"
              and not w["queue"][0]["waiting_on"] and w["queue"][1]["waiting_on"], "queued tasks show in order with what they wait on")
        g.gate("start")
        inbox_server._status.clear()
        w = json.loads(http("/api/state")[1])["games"][0]["work"]
        check(w["task"]["slug"] == "300-shown" and w["task"]["phase"] == "working" and w["lock"]["ours"]
              and [q["slug"] for q in w["queue"]] == ["305-later"], "the task in progress and the lock are shown")
        g.gate("fail", "--reason", "only here for the queue tab test")
        inbox_server._status.clear()
        w = json.loads(http("/api/state")[1])["games"][0]["work"]
        check(any(f["slug"] == "300-shown" and "queue tab test" in f["reason"] for f in w["failed"]),
              "failed tasks are listed with their reason")
        (g.repo / "tasks/new/305-later.md").unlink()
        g.git(["add", "-A", "tasks"], gate=True); g.git(["commit", "-q", "-m", "test tidy"], gate=True)
        inbox_server._status.clear()
        code, raw = http(f"/media/{gid}/{media[0]}"); check(code == 200 and raw.startswith(b"\x89PNG"), "media is served")
        code, _ = http(f"/media/{gid}/tools/studio/studio_task.py"); check(code == 415, "non-media files are not served as media")
        code, _ = http(f"/file/{gid}/../../etc/passwd"); check(code in (400, 404), "paths outside the repo are refused")
        code, _ = http("/api/save", {"game": gid, "slug": "look-1", "answers": {}}, headers={"Content-Type": "application/json"})
        check(code == 403, "a post without the inbox header is refused")

        def late(headers, body, wait=0.2, path="/api/save", whole=False):
            """A post whose body leaves the client some time after its headers, as a busy computer sends it. Gives the
            status the client then read, or the name of the error it got."""
            s = socket.create_connection(srv.server_address, timeout=10)
            try:
                s.sendall((f"POST {path} HTTP/1.1\r\nContent-Type: application/json\r\n" + headers + "\r\n").encode())
                time.sleep(wait)
                data = b""
                try:
                    s.sendall(body)
                    time.sleep(wait)
                    while chunk := s.recv(65536):
                        data += chunk
                except OSError as e:
                    return type(e).__name__
                if whole:
                    return data
                return int(data.split()[1]) if data.startswith(b"HTTP/") else data[:40]
            finally:
                s.close()

        post = json.dumps({"game": gid, "slug": "look-1", "answers": {}}).encode()
        mine = "Host: 127.0.0.1\r\n"
        told = late(f"{mine}Content-Length: {len(post)}\r\n", post)
        check(told == 403, f"and it is told so when its body arrives late: the body is read before the refusal, "
                           f"where Windows used to reset the connection (got {told})")
        told = late(f"Host: evil.example\r\nX-Studio-Inbox: 1\r\nContent-Length: {len(post)}\r\n", post)
        check(told == 403, f"so is a post sent to another host name (got {told})")
        nobody = json.dumps({"game": gid, "slug": "no-such-set"}).encode()
        told = late(f"{mine}X-Studio-Inbox: 1\r\nContent-Length: {len(nobody)}\r\n", nobody)
        check(told == 404, f"a post with the header is read and answered when its body is late (got {told})")
        huge = b"x" * (inbox_server.BODY_MAX + 1)
        told = late(f"{mine}X-Studio-Inbox: 1\r\nContent-Length: {len(huge)}\r\n", huge)
        check(told == 413, f"a body over the size limit is read to its end, and the client is told it was too large (got {told})")
        told = late(f"{mine}X-Studio-Inbox: 1\r\nContent-Length: -1\r\n", b"", wait=0)
        check(told == 400, f"a length of -1 with no body is refused, where the server used to read until the client "
                           f"hung up (got {told})")
        patient = inbox_server.BODY_WAIT
        inbox_server.BODY_WAIT = 0.5
        try:
            told = late(f"{mine}X-Studio-Inbox: 1\r\nContent-Length: 50\r\n", b"", wait=0)
        finally:
            inbox_server.BODY_WAIT = patient
        check(told == 408, f"a body that never arrives is given up on, and the client is told (got {told})")

        def odd(body, path="/api/save"):
            """A post with the inbox header and this body, sent in one go. Gives the status and the message the
            client read, or says that no answer came."""
            data = late(f"{mine}X-Studio-Inbox: 1\r\nContent-Length: {len(body)}\r\n", body, wait=0, path=path, whole=True)
            if not isinstance(data, bytes) or not data.startswith(b"HTTP/"):
                return f"no answer ({data!r})"
            try:
                said = json.loads(data.split(b"\r\n\r\n", 1)[1]).get("message") or ""
            except (ValueError, IndexError, AttributeError):
                said = ""
            return f"{data.split()[1].decode()} {said}".strip()

        not_object, too_deep = "400 The body must be a JSON object.", "400 The body is nested too deep."
        told = {raw.decode(): odd(raw) for raw in (b"[]", b"5", b'"x"', b"null", b"true", b"[{}]")}
        check(all(t == not_object for t in told.values()),
              f"a body that is JSON but not an object is refused and told why, where the server used to close "
              f"the connection with no answer (got {told})")
        told = {path: odd(b"[]", path) for path in ("/api/unsend", "/api/pause")}
        check(all(t == not_object for t in told.values()), f"so it is on the other posts (got {told})")
        told = {name: odd(raw) for name, raw in (("a list", b"[" * 100000 + b"]" * 100000),
                                                 ("a list in an object", b'{"a":' + b"[" * 100000 + b"]" * 100000 + b"}"))}
        check(all(t == too_deep for t in told.values()), f"a body nested too deep to read is refused and told why (got {told})")
        code, _ = http("/api/state", headers={"Host": "evil.example"}); check(code == 403, "another host name is refused")
        code, _ = http("/api/save", {"game": gid, "slug": "look-1", "answers": {"q1": {"choice": [0]}}, "send": False})
        check(code == 200 and (g.repo / "tasks/.inbox/look-1.draft.json").exists(), "a draft is saved")
        told = odd(json.dumps({"game": gid, "slug": "look-1", "send": False, "answers": {
            "q1": {"choice": 5, "note": "kept"}, "q2": {"choice": True}}}).encode())
        kept = (inbox_server.read_json(g.repo / "tasks/.inbox/look-1.draft.json") or {}).get("answers")
        check(told == "200" and kept == {"q1": {"choice": [], "note": "kept"}},
              f"a choice that is not a list counts as no choice, and the post is answered (got {told}, saved {kept})")
        code, raw = http("/api/save", {"game": gid, "slug": "look-1", "answers": {"q1": {"choice": [0]}}, "send": True})
        check(code == 400 and b"q2" in raw, "sending needs every question answered")
        code, _ = http("/api/save", {"game": gid, "slug": "look-1", "send": True, "answers": {
            "q1": {"choice": [0, 1, 7], "note": ""}, "q2": {"choice": [0, 2], "note": "both, but X first"}}})
        check(code == 200 and not (g.repo / "tasks/.inbox/look-1.draft.json").exists(), "a complete set is sent")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "the inbox page leaves git clean")
        code, _ = http("/api/unsend", {"game": gid, "slug": "look-1"})
        st = json.loads(http("/api/state")[1])
        look = next(s for s in st["games"][0]["sets"] if s["slug"] == "look-1")
        check(look["state"] == "open" and look["answers"]["q1"]["choice"] == [0], "taking back returns it to a draft")
        http("/api/save", {"game": gid, "slug": "look-1", "send": True, "answers": look["answers"]})
        def look_at(settled=True):
            for _ in range(50):
                s = next(s for s in json.loads(http("/api/state")[1])["games"][0]["sets"] if s["slug"] == "look-1")
                if not settled or s.get("notify") != "pending":
                    return s
                time.sleep(0.1)
            return s

        # Looked at straight after the send: a gate command in between can outlast the quiet time.
        check(look_at(settled=False)["notify"] == "pending", "a send answers at once and the message waits its turn")
        check(g.gate("status")["questions"]["answered_not_recorded"] == ["look-1"], "status shows answers waiting to be recorded")
        look = look_at()
        check(look["notify"] == "failed" and "Local scripts" in look["not_told_because"],
              "without OpenBot's script API the send still works and says why no message went")

        # A stand-in for OpenBot's Local scripts API.
        got = []

        class FakeOpenBot(inbox_server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, data):
                raw = json.dumps(data).encode()
                self.send_response(202 if self.command == "POST" else 200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                got.append(("GET", self.path, self.headers.get("Authorization")))
                self.reply([{"id": "agent-9", "name": "dry run producer", "routines": []}])

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append(("POST", self.path, body))
                self.reply({"messageId": "m1", "deliveries": []})

        fake = inbox_server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOpenBot)
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        auto = root / "automation"; auto.mkdir()
        (auto / "url").write_text(f"http://127.0.0.1:{fake.server_address[1]}", encoding="utf-8")
        (auto / "token").write_text("tok", encoding="utf-8")
        inbox_server.AUTOMATION = auto
        http("/api/unsend", {"game": gid, "slug": "look-1"})
        check(look_at(settled=False)["state"] == "open", "taking back clears the old result")
        http("/api/save", {"game": gid, "slug": "look-1", "send": True, "answers": look["answers"]})
        http("/api/unsend", {"game": gid, "slug": "look-1"})
        http("/api/save", {"game": gid, "slug": "look-1", "send": True, "answers": look["answers"]})
        check(look_at()["notify"] == "told", "sending tells the Producer through OpenBot")
        check(len([x for x in got if x[0] == "POST"]) == 1, "sends close together make one message")
        check(got[0][2] == "Bearer tok" and got[-1][1] == "/v1/agents/agent-9/messages"
              and "look-1" in got[-1][2]["text"] and got[-1][2]["clientMessageId"].startswith("inbox-"),
              "the message goes to the game's Producer, names the set and carries a retry key")
        fake.shutdown()

        out = g.gate("answers")
        rec = out["recorded"][0] if out.get("recorded") else {}
        check(out["_code"] == 0 and rec.get("slug") == "look-1" and rec.get("via") == "inbox", "the gate records sent answers")
        a1, a2 = rec["answers"]
        check(a1["picked"] == ["A"] and a1["recommended"] == "B" and not a1["matches_recommendation"], "an answer against the recommendation is flagged")
        check(a2["picked"] == ["X", "Z"] and a2["note"] == "both, but X first", "multi choices and notes are kept")
        check("tasks/completed/look-1/answers.json" in g.git(["ls-files"]).stdout
              and not list((g.repo / "tasks/.inbox").glob("look-1.*")), "answers are committed and the pending files removed")
        code, _ = http("/api/save", {"game": gid, "slug": "look-1", "answers": {}, "send": False})
        check(code == 409, "recorded answers can't be changed from the page")
        out = g.gate("answers"); check(out["_code"] == 2, "nothing is recorded twice")
        out = g.gate("answers", "look-1", "--show"); check(out["recorded"][0]["slug"] == "look-1", "--show reads a recorded set")

        af = root / "a.json"
        af.write_text(json.dumps({"answers": {"q1": {"choice": "C"}}}), encoding="utf-8")
        out = g.gate("answers", "105-second", "--file", str(af)); check(out["_code"] == 1, "a choice that is not an option is refused")
        af.write_text(json.dumps({"answers": {"q1": "A"}}), encoding="utf-8")
        out = g.gate("answers", "105-second", "--file", str(af))
        rec = out["recorded"][0]
        check(rec["via"] == "chat" and rec["answers"][0]["matches_recommendation"], "answers given in chat are recorded")
        out = g.gate("answers", "105-second", "--file", str(af)); check(out["_code"] == 1, "a recorded set can't be answered again")
        print("== pause and resume from the inbox page")
        code, raw = http("/api/pause", {"game": gid, "paused": True})
        check(code == 200 and json.loads(raw)["paused"] and (g.repo / "tasks/STOP").exists(), "Pause creates the STOP file")
        check(json.loads(http("/api/state")[1])["games"][0]["work"]["stop_file"] is True, "the page sees the pause at once")
        g.gate("queue", g.brief("390-paused.md"))
        out = g.gate("next"); check(out["_code"] == 2 and "STOP" in out["message"], "a paused game starts no task")
        code, raw = http("/api/pause", {"game": gid, "paused": False})
        r = json.loads(raw)
        check(code == 200 and not (g.repo / "tasks/STOP").exists() and r["woke"] is False and r["why"],
              "Resume removes the file and says why the Coder was not started")
        out = g.gate("next"); check(out.get("action") == "start", "a resumed game hands out the next task")
        code, _ = http("/api/pause", {"game": "nope", "paused": True}); check(code == 404, "an unknown game can't be paused")

        # A second game, made up here, with files of a shape the gate never writes. The real game's stay whole.
        hurt = root / "hurt"
        hurt_cfg, hurt_ask = hurt / "tools/studio/studio.config.json", hurt / "tasks/completed/ask-1/questions.json"
        hurt_sent = hurt / "tasks/.inbox/ask-1.answers.json"
        for f in (hurt_cfg, hurt_ask, hurt_sent):
            f.parent.mkdir(parents=True)
        good_cfg = json.dumps({"project_name": "Hurt", "harness": "none"})
        good_ask = json.dumps({"title": "T", "questions": [{"id": "q1", "options": ["a", "b"]}]})
        hurt_cfg.write_text(good_cfg, encoding="utf-8")

        def got(path):
            """A GET's status and message, or that no answer came."""
            try:
                code, raw = http(path)
            except OSError as e:
                return f"no answer ({type(e).__name__})"
            try:
                said = json.loads(raw).get("message") or ""
            except (ValueError, AttributeError):
                said = ""
            return f"{code} {said}".strip()

        def hurt_post(send=False, answers=None, path="/api/save"):
            return odd(json.dumps({"game": "hurt", "slug": "ask-1", "send": send, "paused": False,
                                   "answers": answers or {}}).encode(), path)

        def says(told, error, where):
            return (told.startswith(f"500 The inbox hit an error it did not expect ({error}")
                    and "at inbox_server.py line " in told and f", in {where})" in told)

        def hit(ask, error, where):
            """One request to the damaged game. Gives whether its answer says what went wrong and where,
            whether the server printed the traceback while it answered, and the answer."""
            seen = io.StringIO()
            with contextlib.redirect_stderr(seen):
                told = ask()
            return (says(told, error, where),
                    "Traceback (most recent call last)" in seen.getvalue() and error in seen.getvalue(), told)

        def save_note():
            return hurt_post(answers={"q1": {"note": "n"}})

        class Broken:  # a log that can't be written, such as a pipe whose reader has gone
            def write(self, text):
                raise OSError("the log is gone")

            def flush(self):
                pass

        printed = {}
        try:
            hurt_ask.write_text('{"questions": ["x"]}', encoding="utf-8")
            good, printed["a save"], told = hit(save_note, "AttributeError", "clean_answers")
            check(good, f"a save to a set whose questions are not objects is answered with what went wrong and where, "
                        f"where the server used to close the connection with no answer (got {told})")
            hurt_ask.write_text(good_ask, encoding="utf-8")
            told = save_note()
            check(told == "200", f"with the file put right the same save goes through (got {told})")
            (hurt / "tasks/.inbox/ask-1.draft.json").unlink(missing_ok=True)
            hurt_sent.write_text("[1]", encoding="utf-8")
            state_hit = hit(lambda: got("/api/state"), "AttributeError", "describe_set")
            back_hit = hit(lambda: hurt_post(path="/api/unsend"), "AttributeError", "unsend")
            printed["the state"], printed["a take-back"] = state_hit[1], back_hit[1]
            check(state_hit[0] and back_hit[0], f"so are the page's state and a take-back when the sent answers are a list "
                                                f"(got {state_hit[2]} and {back_hit[2]})")
            hurt_sent.unlink()
            hurt_cfg.write_text("[1]", encoding="utf-8")
            hits = {name: hit(ask, "AttributeError", "games") for name, ask in (
                ("the state with a bad config", lambda: got("/api/state")),
                ("a media file", lambda: got("/media/hurt/x.png")), ("a pause", lambda: hurt_post(path="/api/pause")))}
            printed.update({name: h[1] for name, h in hits.items()})
            check(all(h[0] for h in hits.values()), f"and every request that lists the games when a game's config is a list "
                                                   f"(got { {name: h[2] for name, h in hits.items()} })")
            hurt_cfg.write_text(good_cfg, encoding="utf-8")
            hurt_ask.write_text('{"questions": [{"id": "\\ud800", "options": ["a"]}]}', encoding="utf-8")
            good, printed["a refusal that can't be sent"], told = hit(lambda: hurt_post(send=True), "UnicodeEncodeError", "send")
            check(good, f"an error raised while a refusal is being sent is answered too (got {told})")
            check(len(printed) == 7 and all(printed.values()),
                  f"each of the seven leaves its traceback where the server was started (printed: {printed})")
            hurt_ask.write_text('{"questions": ["x"]}', encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stderr(None), contextlib.redirect_stdout(out):  # started with no window
                told = save_note()
            check(says(told, "AttributeError", "clean_answers") and out.getvalue() == "",
                  f"with nowhere to print it still answers, and prints nothing (got {told}, printed {out.getvalue()[:80]!r})")
            with contextlib.redirect_stderr(Broken()):
                told = save_note()
            check(says(told, "AttributeError", "clean_answers"), f"and when the log can't be written (got {told})")
        finally:
            shutil.rmtree(hurt, ignore_errors=True)
        told = got("/api/state")
        check(not hurt.exists() and told == "200",
              f"the damaged game is removed, and the page's state is served (got {told}, still there: {hurt.exists()})")

        class Wire:  # the least of a request that the server's own send needs. It records each answer begun.
            answer_started = False
            send = inbox_server.Handler.send

            def __init__(self, breaks):
                self.begun, self.breaks, self.wfile = [], breaks, io.BytesIO()

            def send_response(self, status):
                self.begun.append(status)

            def send_header(self, key, value):
                pass

            def end_headers(self):
                if self.breaks:
                    raise RuntimeError("the answer broke off")

        def fails_first(self):
            raise KeyError("boom")

        def fails_midway(self):
            self.send(200, b"x", "text/plain")

        first, midway = Wire(False), Wire(True)
        with contextlib.redirect_stderr(io.StringIO()):
            for wire, handler in ((first, fails_first), (midway, fails_midway)):
                try:
                    inbox_server.always_answered(handler)(wire)
                except Exception as e:  # a server with no such wrapper fails the check below, and the suite goes on
                    wire.begun.append(type(e).__name__)
        check(first.begun == [500] and midway.begun == [200],
              f"an error before any answer gets a 500, and one after send has begun an answer gets no second answer "
              f"(before: {first.begun}, after: {midway.begun})")

        told = odd(b"[]", "/api/quit")
        try:
            up = http("/api/ping")[0] == 200
        except OSError:
            up = False
        check(told == not_object and up,
              f"a quit with a body that is not an object is refused, and the server keeps running "
              f"(got {told}, still running: {up})")
        srv.shutdown()

        print("== the gate wakes the next role")
        out = g.gate("queue", g.brief("400-wake.md"))
        w = (out.get("woke") or [{}])[0]
        check(out["_code"] == 0 and w.get("role") == "coder" and w.get("ok") is False and "OpenBot" in w.get("why", ""),
              "without OpenBot a queue still works and says why nobody was woken")
        calls = []

        class FakeTeam(inbox_server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, data, status=200):
                raw = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                calls.append(("GET", self.path, None))
                self.reply([{"id": f"a-{r}", "name": f"Dry Run {t}", "routines": [{"id": f"r-{r}", "name": f"dry-run: {n}", "active": True}]}
                            for r, t, n in (("coder", "Coder", "work the queue"), ("qa", "QA", "review"),
                                            ("producer", "Producer", "after a task"))])

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append(("POST", self.path, body.get("payload")))
                self.reply({"runId": "run-1", "deliveryId": None}, 202)

        team = inbox_server.ThreadingHTTPServer(("127.0.0.1", 0), FakeTeam)
        threading.Thread(target=team.serve_forever, daemon=True).start()
        auto2 = root / "automation-gate"; auto2.mkdir()
        (auto2 / "url").write_text(f"http://127.0.0.1:{team.server_address[1]}", encoding="utf-8")
        (auto2 / "token").write_text("tok", encoding="utf-8")
        os.environ["OPENBOT_AUTOMATION_DIR"] = str(auto2)
        posts = lambda: [c for c in calls if c[0] == "POST"]

        out = g.gate("queue", g.brief("405-wake-two.md"))
        check(out.get("woke") == [{"role": "coder", "ok": True}]
              and posts()[-1][1] == "/v1/agents/a-coder/routines/r-coder/run" and "405-wake-two" in posts()[-1][2],
              "queueing with nothing in progress starts the Coder's routine")
        out = g.gate("queue", g.brief("410-wake-three.md"))
        check(len(posts()) == 1 and "moment ago" in out["woke"][0].get("note", ""), "a second brief straight after does not wake it again")
        out = g.gate("queue", g.brief("415-wake-later.md"), "--backlog")
        check("woke" not in out, "a backlog card wakes nobody")
        out = g.gate("start", "400-wake"); wt = Path(out["worktree"])
        out = g.gate("queue", g.brief("420-wake-busy.md"))
        check("woke" not in out, "queueing while a task is in progress wakes nobody")
        (wt / "wake.txt").write_text("v1\n", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="The wake file exists."), encoding="utf-8")
        out = g.gate("submit")
        check(out.get("woke") == [{"role": "qa", "ok": True}] and posts()[-1][1] == "/v1/agents/a-qa/routines/r-qa/run",
              "submit starts QA's routine")
        notes.write_text("wake.txt should say v2, not v1. Seen by reading it.", encoding="utf-8")
        out = g.gate("verdict", "changes", "--notes-file", str(notes))
        check(out.get("woke") == [{"role": "coder", "ok": True}], "a changes verdict starts the Coder's routine")
        (wt / "wake.txt").write_text("v2\n", encoding="utf-8")
        g.gate("next"); g.gate("submit")
        out = g.gate("verdict", "pass", "--notes", "Reads v2 now.")
        check(out.get("action") == "done" and [x["role"] for x in out.get("woke", []) if x["ok"]] == ["producer", "coder"],
              "a merge starts the Producer's routine, and the Coder's because a task is ready")
        check(len([c for c in calls if c[0] == "GET"]) == 3, "each role's routine is looked up once, then remembered")
        inbox_server.AUTOMATION = auto2
        inbox_server.pause({"game": gid, "paused": True})
        r = inbox_server.pause({"game": gid, "paused": False})
        check(r["woke"] is True and posts()[-1][1] == "/v1/agents/a-coder/routines/r-coder/run"
              and "resumed" in posts()[-1][2], "Resume starts the Coder's routine when a task is ready")
        team.shutdown()
        os.environ["OPENBOT_AUTOMATION_DIR"] = str(root / "no-openbot-for-the-gate")

        print("== two submits at once; every changes verdict wakes the Coder")
        out = g.gate("start", "405-wake-two"); wt = Path(out["worktree"])
        (wt / "slow.txt").write_text("v1\n", encoding="utf-8")
        (wt / "SLOW").write_text("", encoding="utf-8")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="The slow file exists."), encoding="utf-8")
        both = []
        threads = [threading.Thread(target=lambda: both.append(g.gate("submit"))) for _ in range(2)]
        threads[0].start(); time.sleep(1.5); threads[1].start()
        for t in threads:
            t.join()
        actions = sorted(o.get("action") for o in both)
        check(actions == ["refused", "wait_for_review"] and g.state()["review_rounds"] == 1,
              "a second submit waits for the first, then is refused; the task is submitted once")
        check(not (g.repo / "tasks/.gate_busy").exists(), "the turn marker is gone afterwards")
        os.environ["OPENBOT_AUTOMATION_DIR"] = str(auto2)
        team = inbox_server.ThreadingHTTPServer(("127.0.0.1", 0), FakeTeam)
        threading.Thread(target=team.serve_forever, daemon=True).start()
        (auto2 / "url").write_text(f"http://127.0.0.1:{team.server_address[1]}", encoding="utf-8")
        memo_path = g.repo / "tools/studio/wake.json"
        memo = json.loads(memo_path.read_text(encoding="utf-8"))
        memo["last"]["coder:changes"] = time.time()  # as if a changes verdict woke the Coder a second ago
        memo_path.write_text(json.dumps(memo), encoding="utf-8")
        before = len(posts())
        out = g.gate("verdict", "changes", "--notes-file", str(notes))
        check(out.get("woke") == [{"role": "coder", "ok": True}] and len(posts()) == before + 1,
              "a second changes verdict within a minute still wakes the Coder")
        (wt / "slow.txt").write_text("v2\n", encoding="utf-8")
        (wt / "SLOW").unlink()
        g.gate("next"); g.gate("submit")
        out = g.gate("verdict", "pass", "--notes", "Reads v2 now."); check(out.get("action") == "done", "the task still merges")

        print("== a refused submit does not strand the task")
        g.gate("queue", g.brief("425-refused.md"))
        out = g.gate("start", "425-refused"); wt = Path(out["worktree"])
        (wt / "refused.txt").write_text("v1\n", encoding="utf-8")
        os.environ["STUDIO_NUDGE_SECONDS"] = "1,9999"  # check after 1 s; "quiet" means untouched for hours
        before = len(posts())
        out = g.gate("submit")
        check(out.get("action") == "refused" and "woken again" in out.get("watching", ""),
              "a submit with no report is refused and says the Coder will be woken if it goes idle")
        time.sleep(6)
        check(len(posts()) == before, "a task whose files were touched just now is left alone")
        os.environ["STUDIO_NUDGE_SECONDS"] = "1,0"
        out = g.gate("submit")
        deadline = time.time() + 15
        while time.time() < deadline and len(posts()) == before:
            time.sleep(0.5)
        last = posts()[-1] if len(posts()) > before else ("", "", "")
        check(last[1] == "/v1/agents/a-coder/routines/r-coder/run" and "425-refused" in last[2]
              and "TASK_REPORT.md" in last[2], "an idle task wakes the Coder, with the refusal's own words")
        gate_log = (g.repo / "tools/studio/studio.log").read_text(encoding="utf-8")
        check("Submit REFUSED for 425-refused" in gate_log and "left 425-refused idle: ok" in gate_log,
              "the log records the refusal and the wake")
        os.environ["STUDIO_NUDGE_SECONDS"] = "2,0"
        before = len(posts())
        g.gate("submit")
        resumes = g.state()["resumes"]
        out = g.gate("wait", "--minutes", "0")
        check(out.get("action") == "fix" and "TASK_REPORT.md" in out.get("message", "") and g.state()["resumes"] == resumes,
              "`wait` after a refused submit repeats the refusal and does not count as a resume")
        (wt / "TASK_REPORT.md").write_text(REPORT.format(summary="The refused file exists."), encoding="utf-8")
        (wt / "SLOW").write_text("", encoding="utf-8")
        slow = []
        th = threading.Thread(target=lambda: slow.append(g.gate("submit"))); th.start(); time.sleep(1.5)
        out = g.gate("wait", "--minutes", "0")
        check(out.get("action") == "wait_more", "`wait` says a submit is still running")
        out = g.gate("wait"); th.join()
        check(out.get("action") == "wait_for_review" and g.state()["resumes"] == resumes,
              "`wait` blocks until the submit ends, then says the task is with QA")
        out = slow[0]; n_after_submit = len(posts())
        time.sleep(5)
        check(out.get("action") == "wait_for_review" and len(posts()) == n_after_submit,
              "a task that moved on after the refusal is not woken")
        out = g.gate("verdict", "pass", "--notes", "The file is there."); check(out.get("action") == "done", "and it merges")
        os.environ.pop("STUDIO_NUDGE_SECONDS", None)
        team.shutdown()
        os.environ["OPENBOT_AUTOMATION_DIR"] = str(root / "no-openbot-for-the-gate")

        print("== other harnesses: the studio's own wake command, or none")
        cfg_path = g.repo / "tools/studio/studio.config.json"
        memo_path = g.repo / "tools/studio/wake.json"

        def set_harness(**changes):
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.update(changes)
            cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            g.git(["commit", "-am", "test: harness"], gate=True)
            memo_path.unlink(missing_ok=True)  # no "woken a moment ago" left over

        def woken(path):
            deadline = time.time() + 15
            while time.time() < deadline and not path.exists():
                time.sleep(0.2)
            time.sleep(0.3)
            return path.read_text(encoding="utf-8").split("|") if path.exists() else []

        woke_file = root / "woke.txt"
        (root / "wake.py").write_text(
            "import os, pathlib\n"
            f"pathlib.Path(r'{woke_file}').write_text('|'.join([os.environ['STUDIO_WAKE_ROLE'], "
            "os.environ['STUDIO_WAKE_AGENT'], os.environ['STUDIO_WAKE_ROUTINE'], os.environ['STUDIO_WAKE_REASON'], "
            "os.environ['STUDIO_REPO'], os.environ.get('STUDIO_TASK', 'unset')]), encoding='utf-8')\n",
            encoding="utf-8")
        set_harness(harness="command", wake_command="")
        out = g.gate("queue", g.brief("500-command.md"))
        w = (out.get("woke") or [{}])[0]
        check(out["_code"] == 0 and w.get("ok") is False and "wake_command" in w.get("why", ""),
              "the command harness with no command still queues and says what is missing")
        set_harness(wake_command=f'"{PY}" "{root / "wake.py"}"')
        out = g.gate("queue", g.brief("505-command-two.md"))
        got = woken(woke_file)
        check(out.get("woke") == [{"role": "coder", "ok": True}] and got[:3] == ["coder", "Dry Run Coder", "work the queue"]
              and "505-command-two" in got[3], "the command harness runs the wake command with the role and the reason")
        check(got[4:] == [str(g.repo), "unset"], "the wake command gets the repo, and never the gate's own permission")
        woke_file.unlink(missing_ok=True)
        inbox_server.pause({"game": gid, "paused": True})
        r = inbox_server.pause({"game": gid, "paused": False})
        got = woken(woke_file)
        check(r["woke"] is True and got[:1] == ["coder"] and "resumed" in got[3],
              "Resume on the inbox page uses the game's wake command too")
        woke_file.unlink(missing_ok=True)
        set_harness(harness="none")
        out = g.gate("queue", g.brief("510-none.md"))
        check(out["_code"] == 0 and "woke" not in out, "with no harness a queue wakes nobody and says nothing of it")
        r = inbox_server.pause({"game": gid, "paused": False})
        check(r["woke"] is False and "schedule" in r["why"] and not woke_file.exists(),
              "with no harness, Resume says the role's own schedule will pick it up")
        set_harness(harness="carrier-pigeon")
        out = g.gate("queue", g.brief("515-unknown.md"))
        w = (out.get("woke") or [{}])[0]
        check(out["_code"] == 0 and w.get("ok") is False and "unknown harness" in w.get("why", ""),
              "an unknown harness is named, and the queue still works")
        check(g.git(["status", "--porcelain"]).stdout.strip() == "", "main is clean at the end")

        print("== files the gate replaces or deletes, while another program has them open")
        # On Windows a file cannot be replaced or deleted while another program has it
        # open, and every `status` opens the state file and the lock. The gate has to
        # wait, not fail. Everything here runs the game's own copy of the gate on
        # scratch files. No helper runs for ever: each has its own time limit.
        scratch = root / "files-in-use"
        scratch.mkdir()
        state = scratch / "state.json"
        (scratch / "reader.py").write_text(
            "import sys, time\nfrom pathlib import Path\np, stop, end = Path(sys.argv[1]), Path(sys.argv[2]), time.time() + 120\n"
            "while not stop.exists() and time.time() < end:\n    try:\n        p.read_text(encoding='utf-8')\n"
            "    except Exception:\n        pass\n", encoding="utf-8")
        # Holds a file open until told to let go: "open" as any reader does, "lock" so
        # that nobody else can read it either (Windows only).
        (scratch / "holder.py").write_text(
            "import sys, time\nfrom pathlib import Path\nhow, path, held, release = sys.argv[1], sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])\n"
            "f = open(path, 'r+b')\n"
            "if how == 'lock':\n    import msvcrt\n    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1024)\n"
            "held.write_text('')\nend = time.time() + 60\n"
            "while not release.exists() and time.time() < end:\n    time.sleep(0.02)\nf.close()\n", encoding="utf-8")
        (scratch / "ops.py").write_text(
            "import json, sys, time\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\nimport studio_task as gate\n"
            "mode, target, count, marker = sys.argv[2], Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5]\n"
            "gate.STATE = target\nif len(sys.argv) > 6:\n    gate.FILE_WAIT = float(sys.argv[6])\n"
            "out = {'wrote': 0, 'read': 0, 'cleared': 0, 'none': 0}\nerrors = []\n"
            "started = time.time()\nif marker != '-':\n    Path(marker).write_text('')\n"
            "for n in range(count):\n    try:\n"
            "        if mode == 'write':\n            gate.write_state({'n': n}); out['wrote'] += 1\n"
            "            out['read'] += (gate.read_state() or {}).get('n') == n\n"
            "            if n % 10 == 9:\n                gate.clear_state(); out['cleared'] += gate.read_state() is None\n"
            "        elif mode == 'rewrite':\n            gate.write_state({'n': n}); out['wrote'] += 1\n"
            "        elif mode == 'read':\n            out['none' if gate.read_state() is None else 'read'] += 1\n"
            "        elif mode == 'release':\n"
            "            gate.read_lock, gate.is_ours, gate.lock_path = (lambda cfg: {}), (lambda info: True), (lambda cfg: target)\n"
            "            gate.release_lock({}); out['cleared'] += not target.exists()\n"
            "    except Exception as e:\n        errors.append(repr(e))\n"
            "out.update(failed=len(errors), errors=errors[:2], took=time.time() - started)\nprint(json.dumps(out))\n", encoding="utf-8")
        quiet = dict(creationflags=NO_WINDOW) if os.name == "nt" else {}
        started_here = []

        def helper(*args, **more):
            p = subprocess.Popen([PY, *map(str, args)], **quiet, **more)
            started_here.append(p)
            return p

        def ops(mode, target, count, marker="-", wait=None):
            return [PY, str(scratch / "ops.py"), str(g.gate_path.parent), mode, str(target), str(count), str(marker)] + ([str(wait)] if wait else [])

        def result(text):
            try:
                return json.loads(text)
            except Exception:
                return {"errors": [str(text)[-300:]]}

        def appears(path, seconds=30):
            until = time.time() + seconds
            while not path.exists() and time.time() < until:
                time.sleep(0.02)
            return path.exists()

        try:
            state.write_text("{}", encoding="utf-8")
            reader = helper(scratch / "reader.py", state, scratch / "STOP-1")
            time.sleep(1)
            got = result(run(ops("write", state, 200), g.repo).stdout)
            (scratch / "STOP-1").write_text("", encoding="utf-8")
            reader.wait(timeout=30)
            check(got.get("wrote") == 200 and got.get("read") == 200 and got.get("cleared") == 20 and got.get("failed") == 0,
                  f"200 writes and 20 clears of the state all work while another program reads it without a pause: {got}")

            state.write_text("{}", encoding="utf-8")
            rewriter = helper(*ops("rewrite", state, 6000, scratch / "REWRITING")[1:], stdout=subprocess.PIPE, text=True)
            appears(scratch / "REWRITING")
            got = result(run(ops("read", state, 3000), g.repo).stdout)
            wrote = result(rewriter.communicate(timeout=120)[0])
            check(got.get("read") == 3000 and got.get("none") == 0 and got.get("failed") == 0 and wrote.get("failed") == 0,
                  f"3000 reads beside a program that keeps rewriting the state never come back as \"no task\": {got}, writer {wrote}")

            # A write waits for a program that has the file open, and goes through when it lets go.
            state.write_text("{}", encoding="utf-8")
            holder = helper(scratch / "holder.py", "open", state, scratch / "HELD-2", scratch / "RELEASE-2")
            appears(scratch / "HELD-2")
            writer = helper(*ops("write", state, 1, scratch / "WRITING-2")[1:], stdout=subprocess.PIPE, text=True)
            appears(scratch / "WRITING-2")
            time.sleep(1)
            (scratch / "RELEASE-2").write_text("", encoding="utf-8")
            got = result(writer.communicate(timeout=60)[0])
            holder.wait(timeout=30)
            check(got.get("wrote") == 1 and got.get("failed") == 0 and (os.name != "nt" or got.get("took", 0) > 0.5),
                  f"a write waits for a program that holds the state file open, and goes through when it lets go: {got}")
            check(not list(scratch.glob("*.tmp")), "and the file it wrote under another name is not left behind")

            # The same for the coding lock: a delete that failed left the lock held after the merge.
            lock_file = scratch / "coding.lock"
            lock_file.write_text("{}", encoding="utf-8")
            holder = helper(scratch / "holder.py", "open", lock_file, scratch / "HELD-3", scratch / "RELEASE-3")
            appears(scratch / "HELD-3")
            releaser = helper(*ops("release", lock_file, 1, scratch / "RELEASING-3")[1:], stdout=subprocess.PIPE, text=True)
            appears(scratch / "RELEASING-3")
            time.sleep(1)
            (scratch / "RELEASE-3").write_text("", encoding="utf-8")
            got = result(releaser.communicate(timeout=60)[0])
            holder.wait(timeout=30)
            check(got.get("cleared") == 1 and got.get("failed") == 0 and not lock_file.exists()
                  and (os.name != "nt" or got.get("took", 0) > 0.5),
                  f"letting go of the coding lock waits for a program that has the lock file open, and then deletes it: {got}")

            if os.name == "nt":  # elsewhere nothing can stop a read
                state.write_text(json.dumps({"n": 1}) + " " * 2048, encoding="utf-8")
                holder = helper(scratch / "holder.py", "lock", state, scratch / "HELD-4", scratch / "RELEASE-4")
                appears(scratch / "HELD-4")
                got = result(run(ops("read", state, 1, "-", 1), g.repo).stdout)
                (scratch / "RELEASE-4").write_text("", encoding="utf-8")
                holder.wait(timeout=30)
                check(got.get("failed") == 1 and "PermissionError" in str(got.get("errors")) and got.get("none") == 0
                      and 0.8 < got.get("took", 0) < 20,
                      f"a state file that stays locked is an error after the wait, and is not read as \"no task\": {got}")
                got = result(run(ops("read", state, 1), g.repo).stdout)
                check(got.get("read") == 1 and got.get("failed") == 0, f"and once it is let go the state is read again: {got}")
        finally:
            for p in started_here:
                if p.poll() is None:
                    p.kill()
    finally:
        if keep:
            print(f"Kept: {root}")
        else:
            for _ in range(5):
                try:
                    shutil.rmtree(root, onerror=_force)
                    break
                except Exception:
                    time.sleep(1)

    print("== a game's command for this kind of computer")
    sys.path.insert(0, str(KIT / "scaffold" / "common" / "tools" / "studio"))
    import studio_task
    both = {"verify_cmd": {"windows": ".\\run.cmd test", "posix": "./run.sh test"},
            "worktree_init_cmd": {"windows": ".\\run.cmd import", "posix": ""}, "plain": "one for all",
            "posix_only": {"posix": "make test"}, "none": {"windows": "", "posix": ""}, "null": None,
            "misspelt": {"win": ".\\run.cmd test", "linux": "./run.sh test"}, "extra": {"windows": "a", "mac": "b"},
            "empty": {}, "list": ["make", "test"]}
    keys = ("verify_cmd", "worktree_init_cmd", "plain", "missing", "posix_only", "none", "null")
    bad = ("misspelt", "extra", "empty", "list")
    real = studio_task.os
    got, wrong, verdict = {}, {}, {}
    try:
        for system in ("nt", "posix"):
            studio_task.os = OsNamed(system)
            got[system] = [studio_task.platform_cmd(both, key) for key in keys]
            wrong[system] = [studio_task.platform_cmd(both, key) for key in bad]
            verdict[system] = [studio_task.run_verification({"verify_cmd": both[key]}, Path(root))[0] for key in bad]
    finally:
        studio_task.os = real
    check(got["nt"] == [".\\run.cmd test", ".\\run.cmd import", "one for all", "", "make test", "", ""],
          f"on Windows the gate runs a command's Windows form, and the other where there is no Windows one: {got['nt']}")
    check(got["posix"] == ["./run.sh test", ".\\run.cmd import", "one for all", "", "make test", "", ""],
          f"elsewhere it runs the other form, and the Windows one where there is no other, so no command is skipped: {got['posix']}")
    check(wrong == {"nt": [None] * 4, "posix": [None] * 4},
          f"a setting that is neither one command nor the two forms is not read as a command: {wrong}")
    check(verdict == {"nt": [False] * 4, "posix": [False] * 4},
          f"and a submit with such a verify_cmd fails. It is not passed as 'verification disabled': {verdict}")

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


class OsNamed:
    """The os module as the gate reads it, on another kind of computer. Only
    the gate's own `os` is replaced. os.name itself stays as it is, because
    pathlib reads it too: on Python 3.11 a changed name stops Path() from
    making a path at all."""

    def __init__(self, name):
        self.name = name

    def __getattr__(self, attr):
        return getattr(os, attr)


def pid_alive(pid):
    sys.path.insert(0, str(KIT / "scaffold" / "common" / "tools" / "studio"))
    import studio_task
    return studio_task.pid_alive(pid)


def _force(func, path, _exc):
    os.chmod(path, 0o700)
    func(path)


if __name__ == "__main__":
    sys.exit(main())
