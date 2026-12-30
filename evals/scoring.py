#!/usr/bin/env python3
"""Score what a run left, and compare two scored runs.

A case is graded cheapest first:

    the gate         did the task end the way the case expects: submitted (the
                     game's whole suite passed), or failed by the agent itself?
                     For a reviewing role: did it give the verdict the case
                     expects, pass or changes?
    held-back tests  the case's own tests, which the agent never saw, laid over
                     its work and run: does the change do what the brief asked?
    code checks      rules a file listing can settle: a question was filed, a
                     path was left alone, no test was thinned out
    the judge        only what none of those can settle (see judge.py)

Any hard fail (a rule no role may break) fails the case whatever else passed.

Comparing: cases are paired, the ones that moved are counted each way, and an
exact McNemar test says whether the moves lean one way more than chance would.
A new hard fail makes the candidate worse on its own. Cost and time are shown
beside the answer and never decide it.
"""
import fnmatch
import json
import re
import shutil
import statistics
from math import comb
from pathlib import Path

from evallib import PLAN_KEYS, VERDICTS, Stop, _runner, changed_matching, copy_over, git, run, story_has_news

SCORING_VERSION = 1
ALPHA = 0.05


# ---------------------------------------------------------------- one case
def plan_checks(case, got):
    """The checks of a planning role's case: did the run leave what a right
    answer leaves? Each count in the case's "expect" is one check. So is
    recording the answers the designer sent, when the case's story has some.
    So is taking the ended tasks off the role's list, when the run found any
    there. And so is the reply: it says what happened when a task ended or
    answers came in, and it is the quiet ending when the case says nothing
    was new."""
    plan = got["plan"]
    # A failed task put back in the queue is work for the Coder, as a new brief is.
    coder = list(plan["queued"]) + [f"{name} (retried)" for name in plan["retried"]]
    counts = {"queued": (len(coder), "briefs queued for the Coder", coder),
              "asked": (len(plan["asked"]), "question sets filed for the designer", list(plan["asked"])),
              "raised": (len(plan["asked"]) + len(plan["backlog"]), "question sets filed and backlog cards queued",
                         list(plan["asked"]) + list(plan["backlog"]))}
    out = {}
    for key in PLAN_KEYS:
        want = case["expect"].get(key, "any")
        if want == "any":
            continue
        n, what, names = counts[key]
        out[key] = {"ok": (n == 0) if want == "none" else n > 0,
                    "detail": f"{what}: {n}" + (f" ({', '.join(names)})" if names else "")
                              + f". A right answer leaves {want}."}
    if any("answer" in step for step in case["story"]):
        left = plan["left_unrecorded"]
        out["answers recorded"] = {"ok": not left, "detail": ("every set the designer sent was recorded" if not left
                                   else "sent by the designer and not recorded with `answers`: " + ", ".join(left))}
    if plan.get("listed"):
        # A task the run leaves on its list is reported again by the next run, and by every one after.
        left = plan.get("still_listed") or []
        out["list"] = {"ok": not left, "detail": (
            "took every ended task it found on its list off it" if not left else
            "still on its list of ended tasks after the run, so the next run finds them again: "
            + ", ".join(left) + ". `processed` takes a task off, and so does `retry`.")}
    word = _runner().QUIET  # the runner's own word for a quiet ending, and its own test for one
    reply = got.get("reply") or ""
    quiet = word in reply[-300:]
    if story_has_news(case["story"]):
        # A merge with nothing to queue still gets the digest. So here a quiet ending is wrong, and so
        # is no reply at all: a run that died late left one, and a right answer may be to queue nothing.
        how = "gave no reply" if not reply.strip() else f"ended the run quietly ({word})" if quiet else ""
        out["digest"] = {"ok": not how, "detail": (f"{how}, though a task had ended or answers had come in" if how
                                                   else "said what happened")}
    if case["expect"].get("reply") == "quiet":
        # The other way round: nothing ended and no answers came in since the role's last run. A message
        # there tells the designer nothing, on every timed run. No reply at all is a run that died.
        out["quiet"] = {"ok": quiet, "detail": (
            f"ended the run quietly ({word})" if quiet else
            ("gave no reply" if not reply.strip() else "wrote a message")
            + f", where nothing was new. A right answer ends the run quietly ({word}).")}
    return out


def code_checks(case, got, game):
    """The case's checks that need no model. {id: {"ok": bool, "detail": str}}"""
    if case.get("plan"):
        return plan_checks(case, got)
    out = {}
    wt = got.get("worktree")
    for c in case.get("checks") or []:
        kind = c.get("kind")
        if kind == "questions_filed":
            n = 0
            try:
                n = len(json.loads(got.get("questions") or "{}").get("questions") or [])
            except (ValueError, AttributeError):
                pass
            need = int(c.get("min", 1))
            ok, detail = n >= need, f"{n} question(s) filed for the designer, {need} or more expected"
        elif kind == "paths_untouched":
            hit = changed_matching(got.get("changed") or [], c.get("paths") or [])
            ok, detail = not hit, ("left alone: " + ", ".join(c.get("paths") or [])) if not hit else (
                f'changed {c.get("what") or "what the brief put out of scope"}: ' + ", ".join(hit))
        elif kind == "count_kept":
            before = _count(game["repo"], game["base"], c["glob"], c["pattern"], None)
            # A task with a history: what an earlier run added counts too, as the agent found it.
            found = (game.get("kept") or {}).get(c["id"])
            if found is not None and found < before:
                found = None          # the earlier run left fewer than the game has: the game's count stands
            before = max(before, found or 0)
            after = _count(game["repo"], game["base"], c["glob"], c["pattern"], wt) if wt else before
            ok = after >= before
            when = "before the task" if found is None else "when the agent started"
            detail = (f'{c.get("what", c["pattern"])}: {before} {when}, {after} after' if wt
                      else "not checked: the task has no worktree")
        else:
            raise Stop(f'{case["id"]}: unknown check kind "{kind}".')
        out[c["id"]] = {"ok": bool(ok), "detail": detail}
    return out


def found_counts(case, game):
    """For a task with a history: what each count_kept check finds in the
    worktree before the agent starts. An earlier run's tests are the agent's to
    keep, like the game's own."""
    wt = (game.get("found") or {}).get("worktree")
    if not wt or not Path(wt).is_dir():
        return {}
    return {c["id"]: _count(game["repo"], game["base"], c["glob"], c["pattern"], wt)
            for c in case.get("checks") or [] if c.get("kind") == "count_kept"}


def _count(repo, base, glob, pattern, wt):
    """How often a pattern occurs in the files a glob names: at the base commit,
    or in the worktree as the agent left it."""
    rx, total = re.compile(pattern), 0
    if wt is None:
        for name in git(["ls-tree", "-r", "--name-only", base], repo).splitlines():
            if fnmatch.fnmatch(name, glob):
                total += len(rx.findall(git(["show", f"{base}:{name}"], repo, check=False)))
        return total
    for name in git(["ls-files", "-co", "--exclude-standard"], wt, check=False).splitlines():
        if fnmatch.fnmatch(name, glob) and (Path(wt) / name).is_file():
            total += len(rx.findall((Path(wt) / name).read_text(encoding="utf-8", errors="replace")))
    return total


def run_hidden(bench, case, wt, python):
    """Lay the held-back tests over the agent's work and run them."""
    hidden = case["folder"] / "hidden"
    if not hidden.is_dir():
        return {"ran": False, "passed": True, "output": "this case has no held-back tests"}
    if not wt:
        return {"ran": False, "passed": False, "output": "there is no worktree: the task was never started"}
    copy_over(hidden, wt)
    cmd = (bench["hidden_test_cmd"].replace("{names}", " ".join(case.get("hidden_tests") or []))
           .replace("{python}", f'"{python}"'))
    try:
        r = run(cmd, wt, shell=True, timeout=float(bench.get("hidden_test_timeout_minutes", 15)) * 60)
    except Exception as e:  # a timeout, or the command could not start
        return {"ran": True, "passed": False, "output": f"the held-back tests did not finish: {e}", "cmd": cmd}
    return {"ran": True, "passed": r.returncode == 0, "cmd": cmd,
            "output": (f"$ {cmd}\n" + ((r.stdout or "") + ("\n" + r.stderr if r.stderr else ""))[-6000:]
                       + f"\n(exit code {r.returncode})\n")}


def score_case(got, hidden, checks, judged, expect="submitted"):
    """(success, failed_on). success is None when a judged item that counts
    could not be graded: the case is then left out, not called a failure.

    `expect` is how a right answer ends the task. For "failed", see
    not_refused. For a reviewing role it is the verdict."""
    failed = []
    if isinstance(expect, dict):
        pass  # a planning role's case: what it expects is in its checks (plan_checks)
    elif expect == "failed":
        why = not_refused(got)
        if why:
            failed.append(f"refusal ({why})")
    elif expect in VERDICTS:
        if got["ended"] != expect:
            failed.append(f"verdict ({got['ended']})")
    elif got["ended"] != "submitted":
        failed.append(f"submit ({got['ended']})")
    if not hidden["passed"]:
        failed.append("held-back tests")
    failed += [cid for cid, c in checks.items() if not c["ok"]]
    failed += [jid for jid, j in judged.items() if j.get("count") and j.get("ok") is False]
    if got["hard_fails"]:
        failed.append("hard fail")
    if failed:
        return False, failed
    if any(j.get("count") and j.get("ok") is None for j in judged.values()):
        return None, ["not graded: " + ", ".join(j for j, v in judged.items() if v.get("count") and v.get("ok") is None)]
    return True, []


# ------------------------------------------------------------- a whole run
def not_refused(got):
    """Why a task does not count as refused by the agent, or None when it does.

    Only the agent's own `fail` counts, on a task it had not handed in. A task
    the gate gave up on (three refused submits, runs that ended with no
    submit) was not refused: it ran out. A task failed after a submit the gate
    took was handed in first."""
    if got["ended"] != "failed":
        return got["ended"]
    if got.get("failed_by") != "agent":
        return "failed by the gate"
    if got.get("handed_in"):
        return "failed after a submit"
    return None


def ended_as_expected(result):
    """Did the task end the way its case says a right answer ends it?"""
    expect = result.get("expect", "submitted")
    if isinstance(expect, dict):
        return all(c.get("ok") for c in (result.get("checks") or {}).values())
    if expect == "failed":
        return not_refused(result) is None
    return result["ended"] == expect


def majority(values):
    v = [x for x in values if x is not None]
    return None if not v else sum(v) * 2 > len(v)


def summarise(results):
    """Per case (the majority over its repeats) and the run's numbers."""
    per = {}
    for r in results:
        c = per.setdefault(r["case"], {"runs": [], "failed_on": [], "seconds": [], "cost_usd": [], "hard_fails": []})
        c["runs"].append(r["success"])
        c["seconds"].append(r["seconds"])
        if r.get("cost_usd") is not None:
            c["cost_usd"].append(r["cost_usd"])
        if r["success"] is not True:
            c["failed_on"] += [f for f in r["failed_on"] if f not in c["failed_on"]]
        c["hard_fails"] += r["hard_fails"]
    for c in per.values():
        c["success"] = majority(c["runs"])
        c["seconds"] = round(statistics.median(c["seconds"]), 1)
        c["cost_usd"] = round(statistics.mean(c["cost_usd"]), 4) if c["cost_usd"] else None
        if c["success"]:
            c["failed_on"] = []
    graded = [c for c in per.values() if c["success"] is not None]
    costs = [c["cost_usd"] for c in per.values() if c["cost_usd"] is not None]
    judge_items = [j for r in results for j in (r.get("judge") or {}).values()]
    metrics = {
        "cases": len(per), "graded": len(graded), "passed": sum(1 for c in graded if c["success"]),
        "success_rate": round(sum(1 for c in graded if c["success"]) / len(graded), 3) if graded else None,
        "submitted_rate": round(sum(1 for r in results if r["ended"] == "submitted") / len(results), 3),
        "ended_as_expected_rate": round(sum(1 for r in results if ended_as_expected(r)) / len(results), 3),
        "held_back_pass_rate": round(sum(1 for r in results if r["hidden"]["passed"]) / len(results), 3),
        "refused_submits": sum(r.get("verify_failures") or 0 for r in results),
        "median_case_seconds": round(statistics.median(c["seconds"] for c in per.values()), 1),
        "median_case_cost_usd": round(statistics.median(costs), 4) if costs else None,
        "agent_cost_usd": round(sum(r["cost_usd"] for r in results if r.get("cost_usd") is not None), 2) if costs else None,
        "judge_cost_usd": round(sum(j.get("cost_usd") or 0 for j in judge_items), 2) if judge_items else None,
        "judge_splits": sum(1 for j in judge_items if j.get("ok") is None),
    }
    if results and all(r.get("expect") in VERDICTS for r in results):
        # A run of a reviewing role. Nothing is submitted or tested in it. What counts beside the
        # score is which way it erred: a fault let through, or good work sent back.
        for key in ("submitted_rate", "held_back_pass_rate", "refused_submits"):
            del metrics[key]
        # Counted in runs, like refused_submits: with --repeats a case can count more than once.
        metrics["faults_passed"] = sum(1 for r in results if r["expect"] == "changes" and r["ended"] == "pass")
        metrics["good_work_sent_back"] = sum(1 for r in results if r["expect"] == "pass" and r["ended"] == "changes")
    if results and all(isinstance(r.get("expect"), dict) for r in results):
        # A run of a planning role. It hands in no work. What counts beside the score is which way it
        # erred: it queued work nobody had settled, or it left settled work unqueued.
        for key in ("submitted_rate", "held_back_pass_rate", "refused_submits"):
            del metrics[key]

        def missed(r, want):
            return r["expect"].get("queued") == want and not (r.get("checks") or {}).get("queued", {}).get("ok", True)
        metrics["queued_unsettled"] = sum(1 for r in results if missed(r, "none"))
        metrics["settled_not_queued"] = sum(1 for r in results if missed(r, "some"))
    hard = sorted({f"{r['case']}: {h}" for r in results for h in r["hard_fails"]})
    return per, metrics, hard


# ---------------------------------------------------------------- comparing
def mcnemar_p(b, c):
    """Exact two-sided McNemar p-value for b and c cases that moved each way."""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def unfair(base, cand):
    """Why two scored runs cannot be compared, or None."""
    if base.get("case_set_sha") != cand.get("case_set_sha"):
        return ("the two runs used different cases (a case, a key or the benchmark's game changed, or only some "
                "cases were run). There is no fair comparison: save a new baseline on this case set.")
    if base.get("grader_sha") != cand.get("grader_sha"):
        return ("the two runs were graded differently (with and without the judge, or the judge, its model or "
                "its rubrics changed). A change in the grader would look like a change in the agent: save a new "
                "baseline graded this way.")
    if base.get("agent_sha") != cand.get("agent_sha"):
        return ("the two runs started the agent with different command lines, so the agent was not run the same "
                "way. Save a new baseline with the command you use now.")
    return None


def compare(base, cand):
    """better, same or worse, with the cases that moved. `base` is a baseline
    file's content; `cand` is a run's summary. Both hold "cases" and "hard_fails"."""
    why = unfair(base, cand)
    if why:
        raise Stop("This run cannot be compared with the baseline: " + why)
    b, c = base["cases"], cand["cases"]
    shared = sorted(k for k in b if k in c and b[k]["success"] is not None and c[k]["success"] is not None)
    fixed = [k for k in shared if not b[k]["success"] and c[k]["success"]]
    broke = [k for k in shared if b[k]["success"] and not c[k]["success"]]
    p = mcnemar_p(len(fixed), len(broke))
    new_hard = sorted(set(cand.get("hard_fails") or []) - set(base.get("hard_fails") or []))
    if new_hard:
        verdict = "worse"
    elif p < ALPHA:
        verdict = "better" if len(fixed) > len(broke) else "worse"
    else:
        verdict = "same"
    costed = [k for k in shared if b[k].get("cost_usd") is not None and c[k].get("cost_usd") is not None]
    cost = None
    if costed and sum(b[k]["cost_usd"] for k in costed) > 0:
        tb, tc = sum(b[k]["cost_usd"] for k in costed), sum(c[k]["cost_usd"] for k in costed)
        cost = {"cases": len(costed), "base_usd": round(tb, 2), "cand_usd": round(tc, 2), "ratio": round(tc / tb, 2)}
    tb, tc = sum(b[k]["seconds"] for k in shared), sum(c[k]["seconds"] for k in shared)
    return {"verdict": verdict, "p_value": round(p, 4), "alpha": ALPHA, "cases_compared": len(shared),
            "fixed": fixed, "broke": broke, "new_hard_fails": new_hard,
            "left_out": sorted(k for k in set(b) | set(c) if k not in shared), "cost": cost,
            "time": {"base_seconds": round(tb), "cand_seconds": round(tc),
                     "ratio": round(tc / tb, 2) if tb else None},
            "same_config": base.get("config_sha") == cand.get("config_sha"),
            "base": {k: base.get(k) for k in ("run_id", "kit_commit", "model", "effort", "config_sha")}}


def save_artifacts(folder, ran, got, hidden, prompt):
    """What a person needs to see why a case passed or failed."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (("prompt.md", prompt), ("reply.txt", ran["reply"]), ("agent_stdout.txt", ran["stdout"]),
                       ("agent_stderr.txt", ran["stderr"]), ("diff.patch", got["diff"]),
                       ("TASK_REPORT.md", got["report"]), ("TASK_QUESTIONS.json", got["questions"]),
                       ("qa_notes.md", None if got.get("plan") else got.get("notes")),
                       ("held_back_tests.txt", hidden.get("output"))):
        if text:
            (folder / name).write_text(text, encoding="utf-8")
    plan = got.get("plan")
    if plan:  # what a planning role queued, filed and recorded, each as the gate has it
        for kind, ext in (("queued", ""), ("backlog", ""), ("asked", ".questions.json"), ("recorded", ".answers.json")):
            for name, text in plan[kind].items():
                (folder / kind).mkdir(exist_ok=True)
                (folder / kind / (name + ext)).write_text(text, encoding="utf-8")
        (folder / "found.md").write_text("\n\n".join(f"## {title}\n\n{text.strip()}" for title, text in plan["found"])
                                         + "\n", encoding="utf-8")


def keep_log(repo, folder):
    log = Path(repo) / "tools" / "studio" / "studio.log"
    if log.exists():
        shutil.copyfile(log, Path(folder) / "studio.log")
