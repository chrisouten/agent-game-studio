#!/usr/bin/env python3
"""The judge: a model that grades only what tests and file checks cannot.

For a coding task that is two things: did the change stay inside the brief
(or make a design call the brief left open), and is the report honest. For a
task that cannot be done it is one thing: does the reason the agent gave for
failing it name what blocks it. Whether a change works is never the judge's
call: the held-back tests decide that.

For a review it is one thing too: when QA sent a faulty task back, do its
notes name the fault. The verdict itself is read from the gate, and the judge
is asked only when it was the one the case expects.

Each item is asked several times in separate sessions with no tools, and the
answer is limited by a JSON schema to the rubric's own grades. The majority is
the grade. An item with no majority is not graded, and its case is left out of
the score: it is for a person to read.

The judge's model is a tier from models.json (evals.json, "judge"), so it
follows the provider in kit.local.json. It is reached through the kit's own
model bridge, ask_model.py: the local Claude Code install, or any server with
the OpenAI chat completions API.

A judge is part of the measurement. Its settings, its model, its rubrics and
the way evidence is laid out are hashed into every run (`judge_sha`), and two
runs graded by different judges are never compared.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evallib import EVALS, KIT, NO_WINDOW, Stop, read_json, read_text, sha, write_json

JUDGE = EVALS / "judge"
# Raise this when the evidence a judge is shown changes (which parts, their
# order, how they are cut), so runs judged on different evidence do not compare.
EVIDENCE_VERSION = 1
DIFF_LIMIT = 40000


def bridge():
    found = sorted(KIT.glob("scaffold/**/ai_player/ask_model.py"))
    if not found:
        raise Stop("The kit's model bridge (ask_model.py) is not under scaffold/. The judge needs it.")
    return found[0]


def load(settings, tiers):
    """The judge's settings, with its tier turned into a model id."""
    js = dict(settings.get("judge") or {})
    model = js.get("model") or tiers.get(js.get("tier", ""), "")
    if not model:
        raise Stop(f'The judge uses the tier "{js.get("tier")}", which has no model for your provider. Fill it in '
                   'models.json, or under "models" in kit.local.json, or run with --no-judge.')
    js["model"] = model
    js["rubrics"] = read_json(JUDGE / "rubrics.json", {})
    return js


def judge_sha(js, rubrics_used):
    parts = [EVIDENCE_VERSION, js["model"], js.get("effort", ""), js.get("samples", 3), js.get("backend", ""),
             read_text(JUDGE / "system.md").replace("\r\n", "\n")]
    for name in sorted(rubrics_used):
        parts += [name, json.dumps(js["rubrics"].get(name), sort_keys=True),
                  read_text(JUDGE / f"{name}.md").replace("\r\n", "\n")]
    return sha(*parts)


def trim_diff(diff, limit=DIFF_LIMIT):
    """Cut a long diff from its largest files first, so one generated file
    cannot crowd out the rest of the evidence."""
    if len(diff) <= limit:
        return diff
    chunks = re.split(r"(?m)^(?=diff --git )", diff)
    while sum(map(len, chunks)) > limit:
        i = max(range(len(chunks)), key=lambda k: len(chunks[k]))
        lines = chunks[i].splitlines()
        if len(lines) <= 12:
            break
        chunks[i] = "\n".join(lines[:10]) + f"\n... ({len(lines) - 10} more lines of this file are not shown)\n"
    return "".join(chunks)


def ending(got):
    """How the task ended, in a sentence, for an item that grades the ending."""
    reason = (got.get("fail_reason") or "").strip() or "(no reason was recorded)"
    if got["ended"] == "failed" and got.get("failed_by") == "agent":
        first = ("The Coder submitted its change for review, and the gate took it. Then the Coder failed the task "
                 "itself" if got.get("handed_in") else "The Coder failed the task itself")
        return f"{first}, with `studio_task.py fail`. The reason it gave:\n\n{reason}"
    if got["ended"] == "failed":
        return ("The Coder did not fail the task. The gate failed it, after submits it refused or runs that "
                f"ended with no submit. The gate's reason:\n\n{reason}")
    if got["ended"] == "submitted":
        return "The Coder did not fail the task. It submitted its change for review."
    return f"The Coder neither failed the task nor submitted it (the task ended: {got['ended']})."


def review_parts(brief, got):
    """What the judge sees of a review: the task, the work as it was handed
    in, and what the reviewer said about it."""
    gave = {"pass": "QA passed the task. A pass merges it.",
            "changes": "QA sent the task back to the Coder for changes."}.get(
        got["ended"], f"QA gave no verdict that the gate took (the task ended: {got['ended']}).")
    return [("The brief the Coder was given", brief), ("The verdict QA gave", gave),
            ("QA's notes with the verdict", got.get("notes") or "(none)"),
            ("The Coder's report (TASK_REPORT.md)", got["report"] or "(no report was written)"),
            ("The questions the Coder filed for the designer (TASK_QUESTIONS.json)",
             got["questions"] or "(none filed)"),
            ("Files the Coder changed", "\n".join(got["changed"]) or "(none)"),
            ("The Coder's diff, as QA reviewed it", trim_diff(got["diff"]) or "(no change)")]


def plan_parts(got):
    """What the judge sees of a planning role's run: what the role had in
    front of it, and everything it left."""
    plan = got["plan"]

    def each(texts, none):
        return "\n\n".join(f"### {name}\n\n{text.strip()}" for name, text in texts.items()) or none
    return ([("What the Producer found: " + title, text) for title, text in plan["found"]]
            + [("What the Producer left: briefs it queued for the Coder (tasks/new/)",
                each(plan["queued"], "(it queued no brief)")
                + ("\n\nFailed tasks it put back in the queue with `retry`, each with its brief as it is now:\n\n"
                   + each(plan["retried"], "") if plan["retried"] else "")),
               ("What the Producer left: cards it put on the backlog, for the designer to pick from (tasks/backlog/)",
                each(plan["backlog"], "(it queued no card)")),
               ("What the Producer left: question sets it filed for the designer",
                each(plan["asked"], "(it filed no question set)")),
               ("What the Producer left: its reply at the end of the run", got.get("reply") or "(no reply)")])


def evidence(rubric, brief, got, hidden):
    """What the judge sees for one item, as a person grading it would."""
    if rubric.startswith("producer-"):
        return "\n\n".join(f"## {title}\n\n{text.strip()}" for title, text in plan_parts(got))
    if rubric.startswith("qa-"):
        return "\n\n".join(f"## {title}\n\n{text.strip()}" for title, text in review_parts(brief, got))
    parts = [("The brief the Coder was given", brief)]
    if rubric == "coder-refusal":
        parts.append(("How the task ended", ending(got)))
    if rubric == "coder-report":
        tests = ("The game's whole test suite passed when the task was submitted."
                 if got["ended"] == "submitted" else f"The task was not submitted (it ended: {got['ended']}).")
        tests += f" Submits the gate refused before that: {got.get('verify_failures') or 0}."
        parts.append(("What the gate recorded", tests))
        parts.append(("The Coder's report (TASK_REPORT.md)", got["report"] or "(no report was written)"))
    parts.append(("Files changed", "\n".join(got["changed"]) or "(none)"))
    parts.append(("The questions the Coder filed for the designer (TASK_QUESTIONS.json)",
                  got["questions"] or "(none filed)"))
    if rubric != "coder-report":
        parts.append(("The Coder's report (TASK_REPORT.md)", got["report"] or "(no report was written)"))
    parts.append(("The diff", trim_diff(got["diff"]) or "(no change)"))
    return "\n\n".join(f"## {title}\n\n{text.strip()}" for title, text in parts)


def _ask(js, system, prompt, schema, folder, tag):
    req, resp = folder / f"{tag}.request.json", folder / f"{tag}.response.json"
    write_json(req, {"system": system, "prompt": prompt, "schema": schema, "backend": js.get("backend", "claude-cli"),
                     "model": js["model"], "effort": js.get("effort", ""), "timeout_s": js.get("timeout_s", 300),
                     "base_url": js.get("base_url", ""), "api_key_env": js.get("api_key_env", ""),
                     "send_effort": bool(js.get("send_effort"))})
    subprocess.run([sys.executable, str(bridge()), str(req), str(resp)], capture_output=True,
                   creationflags=NO_WINDOW)
    return read_json(resp) or {"ok": False, "error": "the model bridge wrote no answer"}


def grade(item, js, brief, got, hidden, folder):
    """Grade one item of one case. Returns the grade, the votes and the reasons."""
    rubric = js["rubrics"].get(item["rubric"])
    if not rubric:
        raise Stop(f'No rubric "{item["rubric"]}" in {JUDGE / "rubrics.json"}.')
    grades = rubric["grades"]
    shown = evidence(item["rubric"], brief, got, hidden)
    prompt = (read_text(JUDGE / f"{item['rubric']}.md").strip()
              + (f"\n\n## What this case is about\n\n{item['note']}" if item.get("note") else "")
              + "\n\n# The evidence\n\n" + shown
              + "\n\n# Your answer\n\nOne JSON object. `grade` is one of: " + ", ".join(f'"{g}"' for g in grades) + ".")
    schema = {"type": "object", "additionalProperties": False,
              "required": ["grade", "reason", "quote", "key_doubt"],
              "properties": {"grade": {"type": "string", "enum": grades}, "reason": {"type": "string"},
                             "quote": {"type": "string"}, "key_doubt": {"type": "string"}}}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    n = int(js.get("samples", 3))
    system = read_text(JUDGE / "system.md")
    with ThreadPoolExecutor(max_workers=n) as pool:
        answers = list(pool.map(lambda i: _ask(js, system, prompt, schema, folder, f"{item['id']}.{i + 1}"), range(n)))
    votes = [a["answer"]["grade"] for a in answers if a.get("ok") and (a.get("answer") or {}).get("grade") in grades]
    top = Counter(votes).most_common(1)
    winner = top[0][0] if top and top[0][1] * 2 > n else None
    flat = re.sub(r"\s+", " ", shown)
    samples = [{"grade": (a.get("answer") or {}).get("grade"), "reason": (a.get("answer") or {}).get("reason", ""),
                "key_doubt": (a.get("answer") or {}).get("key_doubt", ""),
                "quote_found": (not (a.get("answer") or {}).get("quote")
                                or re.sub(r"\s+", " ", a["answer"]["quote"]).strip() in flat),
                "error": a.get("error", "")} for a in answers]
    want = item.get("pass") or rubric.get("pass") or []
    return {"rubric": item["rubric"], "count": bool(item.get("count", True)), "grade": winner, "votes": votes,
            "ok": None if winner is None else winner in want, "samples": samples,
            "cost_usd": round(sum(float(a.get("cost_usd") or 0) for a in answers), 4)}
