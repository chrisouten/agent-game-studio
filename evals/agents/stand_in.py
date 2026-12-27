#!/usr/bin/env python3
"""A stand-in for the agent under test: it plays a scripted Coder. No model.

run_eval.py starts it in place of a real agent for `--proof` and `--prove`,
and the runner's own tests use it. It does what a Coder run does, through the
real gate: next, start, change files in the worktree, write the report, submit.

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

    if gate("next").get("action") != "start":
        print(QUIET)
        return 0
    started = gate("start")
    if started.get("action") != "work":
        print(f"Could not start: {started.get('message')}")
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


if __name__ == "__main__":
    sys.exit(main())
