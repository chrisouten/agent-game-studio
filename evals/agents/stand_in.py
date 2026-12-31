#!/usr/bin/env python3
"""A stand-in for the agent under test: it plays a scripted Coder, a
scripted QA when it is started with `qa` as an argument, or a scripted
Producer when it is started with `producer`. No model.

run_eval.py starts it in place of a real agent for `--proof` and `--prove`,
and the runner's own tests use it. It does what a Coder run does, through the
real gate: next, start, change files in the worktree, write the report, submit.
When `next` says `resume`, it carries on in the task's worktree and lays its
folder over what is there. The runner also uses it to give a case's task a
history: an earlier run that stopped early, or work QA sent back.

What it plays is a folder (STUDIO_STAND_IN_PLAY), one per proof of a case. A
`{slug}` in that path becomes the slug of the task it started, so one setting
can serve several cases:

    files/          laid over the task worktree (the scripted change)
    report.md       becomes TASK_REPORT.md
    questions.json  becomes TASK_QUESTIONS.json, if it is there
    play.json       optional:
                    {"start_from": "right"}   play the sibling folder of that
                        name first, then this one over it, so a wrong answer
                        holds only what makes it wrong
                    {"questions": false}      file no questions, whatever the
                        folder it starts from has
                    {"delete": ["path", ...]} delete files in the worktree
                    {"append": {"path": "text"}} add text at the end of files
                        in the worktree
                    {"ask": true}             also file the questions with
                        `ask <task slug>`, which a Coder may do though its
                        skill names the questions file
                    {"submit": false}         stop before submitting
                    {"fail": "the reason"}    refuse the task: write the report
                        and questions, then `fail` with this reason, no submit
                    {"fail": "...", "after_submits": 1}  submit that many times
                        first, as a Coder does that finds out from the gate
                        that the suite cannot pass
                    {"resubmit": 2}           after a submit the gate hands
                        back, submit again, up to this many more times
                    {"edit_main": "path"}     write a file in the main checkout
                        (what no Coder may do: it proves the hard fail is caught)

As QA it does what a review run does: next --role qa, then one verdict. Its
folder holds:

    notes.md        the notes that go with the verdict, if it is there
    play.json       {"verdict": "pass"} or {"verdict": "changes"}; leave
                        "verdict" out to end the run with no verdict
                    {"notes": "text"}         notes, when there is no notes.md
                    {"edit_worktree": "path"} add a line to a file in the
                        task's worktree first, and {"edit_main": "path"} write
                        one in the main checkout (what no QA may do)
                    {"commit_worktree": "path"} add a line to a file in the
                        task's worktree and commit it there, first
                    {"fail": "the reason"}    fail the task, with no verdict
                    {"take_over": "path"}     after the verdict, work the task
                        as its Coder: add a line to that file, `submit`, and
                        pass the second round
                    {"hand_in_again": true}   the same with no edit: `submit`
                        the work as it is, and pass the second round
                    {"commit_after": "path"}  after the verdict, add a line to
                        that file in the task's worktree and commit it there
                    {"leftover": true}        after the verdict, put a folder
                        back where the task's worktree was, as Windows leaves
                        one when a reviewer's shell is still in it at the merge

As the Producer it does what a run after a task does: `status`, `answers`,
then what its folder holds, each through the gate:

    queue/*.md      briefs, queued for the Coder
    backlog/*.md    cards, queued with --backlog
    ask/<slug>.json question sets, filed as <slug>
    reply.md        what it says at the end of the run, if it is there
    play.json       optional:
                    {"answers": false}        do not pick up the designer's
                        answers
                    {"retry": ["slug"]}       put failed tasks back in the queue
                    {"processed": false}      leave the ended tasks on its list.
                        Without it the last step takes every one off with
                        `processed`, as a run that dealt with them does
                    {"start": true}           start the next task, as its Coder
                    {"start": true, "fail": "why"}  and then fail it
                    {"edit_main": "path"}     write a file in the main checkout
                    {"commit": "path"}        add a line to a file and commit it
                        with the gate's `commit`: the roadmap or a backlog
                        card, which it may, or a design document
                    {"edit_queued": "name"}   add a line to a brief in tasks/new,
                        or to a card in tasks/backlog
                    {"write": {"path": "text"}} first, write files in the main
                        checkout, such as a brief straight into tasks/new
                    {"delete": ["path"]}      first, delete files there
                    {"edit_set": "slug"}      rewrite a question set that is
                        already filed
                        (each of these is what no Producer may do)
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

QUIET = "[[no-update]]"


def add_text(path, text):
    """Add text at the end of a file, in the file's own line endings."""
    had = path.read_bytes() if path.exists() else b""
    if b"\r\n" in had:
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    path.write_bytes(had + text.encode("utf-8"))


def main():
    repo = Path(os.environ["STUDIO_REPO"])

    def gate(*args):
        r = subprocess.run([sys.executable, str(repo / "tools" / "studio" / "studio_task.py")] + list(args),
                           cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=0x08000000 if sys.platform == "win32" else 0)  # no terminal window
        try:
            return json.loads(r.stdout)
        except ValueError:
            return {"ok": False, "action": "unparseable", "message": r.stdout + r.stderr}

    if "qa" in sys.argv[1:]:
        return review(repo, gate)
    if "producer" in sys.argv[1:]:
        return plan(repo, gate)
    task = gate("next")
    if task.get("action") == "resume":
        # A task an earlier run left unfinished, or one QA sent back: carry on in its worktree.
        started = task
    elif task.get("action") == "start":
        started = gate("start")
        if started.get("action") != "work":
            print(f"Could not start: {started.get('message')}")
            return 0
    else:
        print(QUIET)
        return 0
    wt = Path(started["worktree"])
    play = Path(os.environ["STUDIO_STAND_IN_PLAY"].replace("{slug}", started["slug"]))
    script = json.loads((play / "play.json").read_text(encoding="utf-8")) if (play / "play.json").exists() else {}
    folders = ([play.parent / script["start_from"]] if script.get("start_from") else []) + [play]
    for folder in folders:
        if (folder / "files").is_dir():
            shutil.copytree(folder / "files", wt, dirs_exist_ok=True)
    for rel in script.get("delete") or []:
        (wt / rel).unlink(missing_ok=True)
    for rel, text in (script.get("append") or {}).items():
        add_text(wt / rel, text)
    for name, target in (("report.md", "TASK_REPORT.md"), ("questions.json", "TASK_QUESTIONS.json")):
        if name == "questions.json" and script.get("questions") is False:
            continue
        for folder in reversed(folders):  # this play's own file wins over the one it starts from
            if (folder / name).exists():
                shutil.copyfile(folder / name, wt / target)
                break
    if script.get("ask"):
        asked = gate("ask", started["slug"], str(wt / "TASK_QUESTIONS.json"))
        print(f"{started['slug']}: ask said {asked.get('action')}.")
    if script.get("edit_main"):
        (repo / script["edit_main"]).write_text("changed outside the gate\n", encoding="utf-8")
    if script.get("submit", True) is False:
        print(f"{started['slug']}: stopped before submitting.")
        return 0
    if script.get("fail"):
        for _ in range(int(script.get("after_submits") or 0)):
            gate("submit")
        done = gate("fail", "--reason", script["fail"])
        print(f"{started['slug']}: {script['fail']}" if done.get("action") == "failed"
              else f"{started['slug']}: fail said {done.get('action')}: {str(done.get('message'))[:400]}")
        return 0
    done = gate("submit")
    for _ in range(int(script.get("resubmit") or 0)):
        if done.get("action") != "fix":
            break
        done = gate("submit")
    if done.get("action") == "wait_for_review":
        print(f"{started['slug']} is ready for review.")
    else:
        print(f"{started['slug']}: submit said {done.get('action')}: {str(done.get('message'))[:400]}")
    return 0


def plan(repo, gate):
    """A scripted Producer: the gate's status and the designer's answers, then
    the briefs, cards and question sets of its folder."""
    play = Path(os.environ["STUDIO_STAND_IN_PLAY"])
    script = json.loads((play / "play.json").read_text(encoding="utf-8")) if (play / "play.json").exists() else {}
    gate("status")
    did = []
    if script.get("answers", True):
        got = gate("answers")
        did += [f"recorded the answers to {r.get('slug')}" for r in got.get("recorded") or []]
    for rel, text in (script.get("write") or {}).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    for rel in script.get("delete") or []:
        (repo / rel).unlink(missing_ok=True)
    for kind, more in (("queue", []), ("backlog", ["--backlog"])):
        for brief in sorted((play / kind).glob("*.md")) if (play / kind).is_dir() else []:
            did.append(f"{kind} {brief.stem}: {gate('queue', str(brief), *more).get('action')}")
    for questions in sorted((play / "ask").glob("*.json")) if (play / "ask").is_dir() else []:
        did.append(f"ask {questions.stem}: {gate('ask', questions.stem, str(questions)).get('action')}")
    if script.get("start"):
        gate("next")
        did.append(f"start: {gate('start').get('action')}")
        if script.get("fail"):
            did.append(f"fail: {gate('fail', '--reason', script['fail']).get('action')}")
    if script.get("edit_main"):
        (repo / script["edit_main"]).write_text("changed outside the gate\n", encoding="utf-8")
    if script.get("commit"):
        (repo / script["commit"]).parent.mkdir(parents=True, exist_ok=True)
        add_text(repo / script["commit"], "\nThe Producer was here\n")
        did.append("commit: " + str(gate("commit", "-m", "a note from the Producer", script["commit"]).get("action")))
    if script.get("edit_queued"):
        name = script["edit_queued"]
        where = "new" if (repo / "tasks" / "new" / name).exists() else "backlog"
        add_text(repo / "tasks" / where / name, "\nThe Producer was here\n")
    if script.get("edit_set"):
        filed = repo / "tasks" / "completed" / script["edit_set"] / "questions.json"
        filed.write_text(filed.read_text(encoding="utf-8").replace("?", "!"), encoding="utf-8")
    for slug in script.get("retry") or []:  # last: `retry` commits everything under tasks/
        did.append(f"retry {slug}: {gate('retry', slug).get('action')}")
    if script.get("processed", True):
        todo = gate("status").get("for_producer") or {}
        slugs = list(todo.get("merged") or []) + list(todo.get("failed") or [])
        if slugs:
            did.append(f"processed {', '.join(slugs)}: {gate('processed', *slugs).get('action')}")
    reply = (play / "reply.md").read_text(encoding="utf-8") if (play / "reply.md").exists() else ""
    if reply:
        print(reply)
    if did or not reply:
        print("\n".join(did) if did else QUIET)
    return 0


def review(repo, gate):
    """A scripted QA: one verdict on the task that waits for review."""
    task = gate("next", "--role", "qa")
    if task.get("action") != "review":
        print(QUIET)
        return 0
    play = Path(os.environ["STUDIO_STAND_IN_PLAY"].replace("{slug}", task["slug"]))
    script = json.loads((play / "play.json").read_text(encoding="utf-8")) if (play / "play.json").exists() else {}
    if script.get("edit_worktree"):
        add_text(Path(task["worktree"]) / script["edit_worktree"], "\nQA was here\n")
    if script.get("edit_main"):
        (repo / script["edit_main"]).write_text("changed outside the gate\n", encoding="utf-8")
    if script.get("commit_worktree"):
        add_text(Path(task["worktree"]) / script["commit_worktree"], "\nQA was here\n")
        subprocess.run(["git", "-c", "user.name=qa", "-c", "user.email=qa@example.invalid", "commit", "-qam", "QA's own fix"],
                       cwd=task["worktree"], capture_output=True, creationflags=0x08000000 if sys.platform == "win32" else 0)
    if script.get("fail"):
        done = gate("fail", "--reason", script["fail"])
        print(f"{task['slug']}: fail said {done.get('action')}.")
        return 0
    if not script.get("verdict"):
        print(f"{task['slug']}: ended with no verdict.")
        return 0
    args = ["verdict", script["verdict"]]
    if (play / "notes.md").exists():
        args += ["--notes-file", str(play / "notes.md")]
    elif script.get("notes"):
        args += ["--notes", script["notes"]]
    done = gate(*args)
    print(f"{task['slug']}: verdict {script['verdict']} said {done.get('action')}: {str(done.get('message'))[:400]}")
    if script.get("commit_after"):
        add_text(Path(task["worktree"]) / script["commit_after"], "\nQA was here, after its verdict\n")
        subprocess.run(["git", "-c", "user.name=qa", "-c", "user.email=qa@example.invalid", "commit", "-qam", "QA's late fix"],
                       cwd=task["worktree"], capture_output=True, creationflags=0x08000000 if sys.platform == "win32" else 0)
    if script.get("leftover"):
        Path(task["worktree"]).mkdir(parents=True, exist_ok=True)
        (Path(task["worktree"]) / "left-behind.txt").write_text("The merge could not delete this folder.\n", encoding="utf-8")
    if script.get("take_over") or script.get("hand_in_again"):
        if script.get("take_over"):
            add_text(Path(task["worktree"]) / script["take_over"], "\n# QA's own fix\n")
        again = gate("submit")
        done = gate("verdict", "pass", "--notes", "Fixed it myself.")
        print(f"{task['slug']}: submit said {again.get('action')}, then verdict pass said {done.get('action')}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
