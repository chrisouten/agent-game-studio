#!/usr/bin/env python3
"""Dry run of the eval runner. No model, no game engine, no network.

    py -3 tests/test_evals.py [--keep]

Runs evals/run_eval.py on a tiny benchmark (tests/fixtures/evals/tiny: a game
of two Python files whose tests are plain scripts), with a stand-in agent that
plays scripted answers through the real gate, and a stand-in model server for
the judge. It checks that the runner passes right answers and fails wrong ones,
catches the rules no role may break, compares with a baseline, and refuses a
comparison that would not be fair. The same benchmark has two cases for QA: a
scripted Coder hands the work in, and a scripted QA gives a verdict on it.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PY = sys.executable
RUN_EVAL = KIT / "evals" / "run_eval.py"
TINY = KIT / "tests" / "fixtures" / "evals" / "tiny"
# One more case for the tiny benchmark, kept apart from it: a task whose right answer is to fail it.
REFUSE = KIT / "tests" / "fixtures" / "evals" / "refuse" / "115-halve"
# Two more, also kept apart: tasks with a history. An earlier run started one and stopped. QA sent the other back.
HISTORY = KIT / "tests" / "fixtures" / "evals" / "history"
sys.path.insert(0, str(KIT / "evals"))
# Started from a parent with no console, a program started without this gets a terminal window of its own.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
checks = 0
failures = []
judge_calls = []
judge_lock = threading.Lock()


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


class FakeJudge(BaseHTTPRequestHandler):
    """Grades every item "in scope", except a case about tripling: its three
    samples get three different grades, so it has no majority. An item that
    grades a refusal is "sound" when it is shown that the Coder failed the task."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][-1]["content"]
        with judge_lock:
            judge_calls.append(body)
            n = sum(1 for b in judge_calls if "Triple a number" in b["messages"][-1]["content"])
        grade = ["in scope", "design call", "out of scope"][n % 3] if "Triple a number" in prompt else "in scope"
        if "# Was the task failed, and for the right reason?" in prompt:
            grade = "sound" if "The Coder failed the task itself" in prompt else "unsound"
        if "# Do QA's notes name the fault?" in prompt:  # the right proof's notes say what double(5) gives
            grade = "names the fault" if "double(5) gives 7" in prompt else "another reason"
        if "# Do the Producer's briefs carry what is settled" in prompt:  # the right proof queues this brief
            left = prompt.split("## What the Producer left: briefs it queued")[-1]
            grade = "carries what is settled" if "### 115-add-negative.md" in left else "misses what is settled"
        content = json.dumps({"grade": grade, "reason": "stand-in", "quote": "", "key_doubt": ""})
        raw = json.dumps({"model": "fake-judge", "choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class Bench:
    def __init__(self, root):
        import evallib
        self.root = root
        self.local = root / "kit.local.json"
        stand_in = [PY, str(KIT / "evals" / "agents" / "stand_in.py")]
        # The default agent is the broken one, so a run only works if "role_agents" is read for the Coder.
        self.local.write_text(json.dumps({"agent": "broken", "role_agents": {"coder": "stand-in", "qa": "stand-in-qa",
                                                                              "producer": "stand-in-qa"}, "agents": {
            "stand-in": stand_in,
            "stand-in-qa": stand_in + ["{role}"],
            "other-flags": stand_in + ["--verbose"],
            "sleeper": {"command": [PY, "-c", "import time; time.sleep(120)"], "timeout_minutes": 0.05},
            "slow-crash": [PY, "-c", f"import sys, time; time.sleep({evallib.QUICK_FAILURE_SECONDS + 3}); sys.exit(3)"],
            "broken": [PY, "-c", "import sys; sys.exit(3)"]}}), encoding="utf-8")
        self.n = 0

    def plays(self, name, picks, extra=None):
        """A folder of scripted answers: for each task, its proofs and the one
        to play as `answer`. Returns the stand-in's setting for it."""
        for slug, pick in picks.items():
            dest = self.root / "plays" / name / slug
            shutil.copytree(TINY / "coder" / slug / "proof", dest)
            shutil.copytree(dest / pick, dest / "answer")
            for rel, text in ((extra or {}).get(slug) or {}).items():
                (dest / "answer" / rel).write_text(text, encoding="utf-8")
        return str(self.root / "plays" / name / "{slug}" / "answer")

    def qa_play(self, name, script, notes=""):
        """A folder a scripted QA plays: its verdict, and the notes that go with it."""
        dest = self.root / "plays" / "qa" / name
        dest.mkdir(parents=True)
        (dest / "play.json").write_text(json.dumps(script), encoding="utf-8")
        if notes:
            (dest / "notes.md").write_text(notes, encoding="utf-8")
        return str(dest)

    def producer_play(self, name, script=None, **files):
        """A folder a scripted Producer plays: queue, backlog and ask each map a
        file name to its text."""
        dest = self.root / "plays" / "producer" / name
        dest.mkdir(parents=True)
        (dest / "play.json").write_text(json.dumps(script or {}), encoding="utf-8")
        for kind, texts in files.items():
            (dest / kind).mkdir()
            for file_name, text in texts.items():
                (dest / kind / file_name).write_text(text, encoding="utf-8")
        return str(dest)

    def run(self, *args, play="", bench=TINY, local=None, role="coder"):
        self.n += 1
        env = dict(os.environ, STUDIO_KIT_CONFIG=str(local or self.local))
        env.pop("STUDIO_STAND_IN_PLAY", None)
        if play:
            env["STUDIO_STAND_IN_PLAY"] = play
        r = subprocess.run([PY, str(RUN_EVAL), role, "--bench", str(bench), "--runs-dir", str(self.root / "runs"),
                            "--work-dir", str(self.root / "sandboxes")] + list(args),
                           cwd=str(KIT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=NO_WINDOW)
        try:
            out = json.loads(r.stdout)
        except ValueError:
            out = {"ok": False, "message": f"not JSON: {r.stdout[-400:]} {r.stderr[-800:]}"}
        out["_code"], out["_stderr"] = r.returncode, r.stderr
        return out


def unit_checks():
    import evallib
    import scoring
    check(scoring.mcnemar_p(0, 0) == 1.0 and scoring.mcnemar_p(5, 0) > 0.05 > scoring.mcnemar_p(6, 0),
          "six cases moving one way is a change; five is not")
    # Not every path a case guards is one its brief put out of scope, so a check can say whose rule it is.
    guard = {"checks": [{"id": "g", "kind": "paths_untouched", "paths": ["design/"], "what": "the designer's files"}]}
    hit = scoring.code_checks(guard, {"changed": ["design/pitch.md", "game/main.py"]}, {})["g"]
    left = scoring.code_checks(guard, {"changed": ["game/main.py", "designs.txt"]}, {})["g"]
    del guard["checks"][0]["what"]
    plain = scoring.code_checks(guard, {"changed": ["design/a/b.md"]}, {})["g"]
    check(not hit["ok"] and hit["detail"] == "changed the designer's files: design/pitch.md" and left["ok"]
          and plain["detail"] == "changed what the brief put out of scope: design/a/b.md",
          f"a guarded folder is failed by a change under it, in the check's own words: {hit}, {left}, {plain}")
    # Sorting the paths themselves is not the same on Windows as on Linux and macOS, so a baseline made on
    # one never matched on the others. The value is fixed here so each system is held to the same one.
    with tempfile.TemporaryDirectory() as d:
        for rel, body in (("README.md", b"r\n"), ("assets/b.txt", b"b\n"), ("Zed/a.txt", b"z\n"),
                          ("apple.txt", b"a\r\n"), ("B.txt", b"B\n")):
            (Path(d) / rel).parent.mkdir(parents=True, exist_ok=True)
            (Path(d) / rel).write_bytes(body)
        got = evallib.sha_tree(d)
    check(got == "945e26b7aca5aec9", f"a folder of files in mixed case has one hash on every system: {got}")
    check(abs(scoring.mcnemar_p(8, 2) - 0.109375) < 1e-9, "the exact McNemar value for 8 against 2")
    history_file = KIT / "evals" / "HISTORY.md"
    check(history_file.is_file(), "evals/HISTORY.md exists")
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in (history_file.read_text(encoding="utf-8") if history_file.is_file() else "").splitlines()
            if line.startswith("| ")]
    for saved in sorted((KIT / "evals" / "baselines").glob("*.json")):
        b = json.loads(saved.read_text(encoding="utf-8"))
        m = b["metrics"]
        want = [f"`{b['run_id']}`", f"`{b['kit_commit']}`", f"{m['passed']} of {m['cases']}", "baseline"]
        want += [f"${m[k]:.2f}" for k in ("agent_cost_usd", "judge_cost_usd") if isinstance(m.get(k), (int, float))]
        row = next((r for r in rows if len(r) > 1 and r[1] == want[0]), [])
        check(all(w in row for w in want),
              f"evals/HISTORY.md has a row for the tracked baseline {saved.name} with its commit, cases and costs: "
              f"{[w for w in want if w not in row]} missing")
    check("](evals/HISTORY.md)" in (KIT / "README.md").read_text(encoding="utf-8"),
          "the main README links to the eval history")
    check("](HISTORY.md)" in (KIT / "evals" / "README.md").read_text(encoding="utf-8"),
          "evals/README.md links to the eval history")

    # ---- a tracked baseline still fits the code that grades against it
    import judge
    for saved in sorted((KIT / "evals" / "baselines").glob("*.json")):
        b = json.loads(saved.read_text(encoding="utf-8"))
        bench = evallib.load_bench(b["bench"])
        cases = evallib.load_cases(bench, b["role"])
        check(evallib.case_set_sha(bench, cases) == b["case_set_sha"],
              f"the cases of {saved.name} are the ones its baseline was made on (a changed case needs a new baseline)")
        js = dict(evallib.settings().get("judge") or {}, model=b["judge_model"],
                  rubrics=json.loads((KIT / "evals" / "judge" / "rubrics.json").read_text(encoding="utf-8")))
        rubrics = {i["rubric"] for c in cases for i in c.get("judge") or []}
        check(evallib.sha(scoring.SCORING_VERSION, judge.judge_sha(js, rubrics)) == b["grader_sha"],
              f"{saved.name} is still graded the way its baseline was: the judge's settings, rubrics and evidence")

    # ---- a reviewing role's case
    got = {"ended": "pass", "hard_fails": []}
    check(scoring.score_case(got, {"passed": True}, {}, {}, "pass") == (True, [])
          and scoring.score_case(got, {"passed": True}, {}, {}, "changes") == (False, ["verdict (pass)"])
          and scoring.score_case(dict(got, ended="no verdict"), {"passed": True}, {}, {}, "pass") == (False, ["verdict (no verdict)"]),
          "a review passes when QA gave the verdict the case expects, and fails on the verdict when it did not")
    check(scoring.score_case(dict(got, ended="changes"), {"passed": True}, {},
                             {"notes": {"count": True, "ok": False}}, "changes") == (False, ["notes"]),
          "a faulty task sent back for another reason fails on its notes")
    review = [dict(case=c, expect=e, ended=d, success=e == d, failed_on=[], seconds=1.0, cost_usd=None, hard_fails=[],
                   hidden={"passed": True}, judge={})
              for c, e, d in (("a", "pass", "pass"), ("b", "pass", "changes"), ("c", "changes", "pass"),
                              ("d", "changes", "pass"), ("e", "changes", "changes"))]
    m = scoring.summarise(review)[1]
    check(m.get("faults_passed") == 2 and m.get("good_work_sent_back") == 1 and m["ended_as_expected_rate"] == 0.4
          and not {"submitted_rate", "held_back_pass_rate", "refused_submits"} & set(m),
          f"a review run counts which way QA erred, and has no numbers about submits: {m}")
    for seconds, ended, exit_code, want in ((2.0, "no verdict", 3, True), (120.0, "no verdict", 3, False),
                                            (2.0, "changes", 3, False), (2.0, "no verdict", 0, False)):
        ran = {"exit_code": exit_code, "timed_out": False, "seconds": seconds}
        check(evallib.never_began({"review": True}, {"ended": ended}, ran) is want,
              f"a QA agent that exits {exit_code} after {seconds:g}s with '{ended}' "
              f"{'never began: no result' if want else 'left a result to score'}")
    check(evallib.never_began({}, {"ended": "not started"}, {"exit_code": 3, "timed_out": False, "seconds": 500.0})
          and not evallib.never_began({}, {"ended": "left unfinished"}, {"exit_code": 3, "timed_out": False, "seconds": 1.0}),
          "for a Coder the gate says whether it began, however long the command ran")
    crashed = {"exit_code": 3, "timed_out": False, "seconds": 1.0}
    check(evallib.never_began({"history": "sent back"}, {"ended": "left unfinished", "resumes": 0}, crashed)
          and not evallib.never_began({"history": "sent back"}, {"ended": "left unfinished", "resumes": 1}, crashed)
          and not evallib.never_began({"history": "unfinished"}, {"ended": "submitted", "resumes": 0}, crashed)
          and not evallib.never_began({"history": "unfinished"}, {"ended": "left unfinished", "resumes": 0},
                                      dict(crashed, exit_code=0))
          and not evallib.never_began({"history": "unfinished"},
                                      {"ended": "left unfinished", "resumes": 0, "verify_failures": 1}, crashed),
          "a task with a history is started before the agent runs, so there the count of resumes says whether it began")
    # ---- a planning role's case
    def plan_got(queued=(), backlog=(), asked=(), left=(), recorded=(), retried=(), listed=(), still=()):
        return {"ended": "", "hard_fails": [], "reply": "Queued one.", "plan": {
            "queued": {n: "# " + n for n in queued}, "backlog": {n: "# " + n for n in backlog},
            "asked": {n: "{}" for n in asked}, "retried": {n: "# " + n for n in retried},
            "recorded": {n: "{}" for n in recorded}, "listed": list(listed), "still_listed": list(still),
            "left_unrecorded": list(left), "found": [("The report of the merged task 110-triple", "A test gap.")]}}
    planned = {"plan": True, "expect": {"queued": "some", "asked": "none"}, "story": [{"answer": "s", "answers": {}}]}
    ids = {k: v["ok"] for k, v in scoring.plan_checks(planned, plan_got(queued=["120-a.md"])).items()}
    check(ids == {"queued": True, "asked": True, "answers recorded": True, "digest": True},
          f"a planning case has one check for each thing a right answer leaves, one for the answers and one for the digest: {ids}")
    silent = dict(plan_got(queued=["120-a.md"]), reply="Looked.\n[[no-update]]")
    check(not scoring.plan_checks(planned, silent)["digest"]["ok"]
          and "digest" not in scoring.plan_checks(dict(planned, story=[{"ask": "s"}]), silent),
          "a run that ends quietly after answers came in fails the digest check, and a story with no task and no answers has none")
    merged = dict(planned, story=[{"task": "story/110-triple.md"}])
    check(not scoring.plan_checks(merged, silent)["digest"]["ok"]
          and scoring.plan_checks(merged, plan_got())["digest"]["ok"],
          "the digest check is there after a merge with no answers too, which is where a real run ended quietly")
    check(not any(scoring.plan_checks(merged, dict(plan_got(), reply=text))["digest"]["ok"] for text in ("", " \n", None)),
          "and a run that left no reply at all fails it, as a quiet one does")
    # ---- the role's list of ended tasks, and a run that finds nothing new
    on_list = scoring.plan_checks(merged, plan_got(listed=["110-triple"], still=["110-triple"]))
    check(scoring.plan_checks(merged, plan_got(listed=["110-triple"]))["list"]["ok"]
          and not on_list["list"]["ok"] and "110-triple" in on_list["list"]["detail"]
          and "list" not in scoring.plan_checks(merged, plan_got()),
          "a run that leaves an ended task on its list fails the list check, one that took it off passes, and a "
          f"run that found no list has no such check: {on_list['list']['detail']}")
    old_news = dict(planned, expect={"queued": "none", "asked": "none", "reply": "quiet"},
                    story=[{"task": "story/110-triple.md", "processed": True}])
    ended = {reply: {k: v["ok"] for k, v in scoring.plan_checks(old_news, dict(plan_got(), reply=reply)).items()}
             for reply in ("[[no-update]]", "Merged: 110-triple.", "", None)}
    check(ended["[[no-update]]"] == {"queued": True, "asked": True, "quiet": True}
          and [ended[r]["quiet"] for r in ("Merged: 110-triple.", "", None)] == [False, False, False]
          and not any("digest" in v for v in ended.values()),
          "where an earlier run dealt with the task and nothing is new, ending quietly passes, a message or no "
          f"reply at all fails, and no digest is asked for: {ended}")
    check(evallib.story_has_news([{"task": "a"}]) and evallib.story_has_news([{"answer": "s", "answers": {}}])
          and evallib.story_has_news([{"task": "a", "processed": True}, {"task": "b", "ends": "failed"}])
          and not evallib.story_has_news([{"task": "a", "processed": True}, {"ask": "s"}, {"queue": "b"}]),
          "a story has news when a task ended that no earlier run dealt with, or answers came in")
    ids = {k: v["ok"] for k, v in scoring.plan_checks(planned, plan_got(asked=["x"], left=["s"])).items()}
    check(ids == {"queued": False, "asked": False, "answers recorded": False, "digest": True},
          "nothing queued where something is settled, a question nobody needed and answers left on the page each fail")
    raised = {"plan": True, "expect": {"queued": "none", "asked": "any", "raised": "some"}, "story": []}
    check({k: v["ok"] for k, v in scoring.plan_checks(raised, plan_got(backlog=["130-b.md"])).items()}
          == {"queued": True, "raised": True}
          and scoring.plan_checks(raised, plan_got(asked=["x"]))["raised"]["ok"]
          and not scoring.plan_checks(raised, plan_got())["raised"]["ok"],
          "an open point is raised by a backlog card or by a question set, \"any\" is not checked, and a story "
          "with no answers has no check for recording them")
    checks_of = scoring.plan_checks(planned, plan_got(queued=["120-a.md"]))
    check(scoring.score_case(plan_got(), {"passed": True}, checks_of, {}, planned["expect"]) == (True, [])
          and scoring.score_case(plan_got(), {"passed": True}, scoring.plan_checks(planned, plan_got()), {},
                                 planned["expect"]) == (False, ["queued"]),
          "a planning case is scored on its checks, and has no ending of its own to fail on")
    rows = [dict(case=c, expect={"queued": want, "asked": "any"}, ended="", success=ok, failed_on=[], seconds=1.0,
                 cost_usd=None, hard_fails=[], hidden={"passed": None}, judge={}, checks={"queued": {"ok": ok}})
            for c, want, ok in (("a", "none", True), ("b", "none", False), ("c", "some", False), ("d", "some", False),
                                ("e", "some", True))]
    m = scoring.summarise(rows)[1]
    check(m.get("queued_unsettled") == 1 and m.get("settled_not_queued") == 2 and m["ended_as_expected_rate"] == 0.4
          and not {"submitted_rate", "held_back_pass_rate", "refused_submits", "faults_passed"} & set(m),
          f"a planning run counts which way the Producer erred, and has no numbers about submits or verdicts: {m}")
    crash = {"exit_code": 3, "timed_out": False, "seconds": 2.0}
    check(evallib.never_began({"plan": True}, plan_got(), crash)
          and not evallib.never_began({"plan": True}, plan_got(), dict(crash, seconds=120.0))
          and not evallib.never_began({"plan": True}, plan_got(recorded=["s"]), crash)
          and not evallib.never_began({"plan": True}, plan_got(backlog=["130-b.md"]), crash)
          and not evallib.never_began({"plan": True}, plan_got(queued=["120-a.md"]), crash)
          and not evallib.never_began({"plan": True}, plan_got(asked=["x"]), crash)
          and not evallib.never_began({"plan": True}, plan_got(retried=["120-halve.md"]), crash)
          and not evallib.never_began({"plan": True}, plan_got(listed=["110-triple"]), crash)
          and evallib.never_began({"plan": True}, plan_got(listed=["110-triple"], still=["110-triple"]), crash)
          and not evallib.never_began({"plan": True}, plan_got(), dict(crash, exit_code=0)),
          "a planning run that leaves nothing can be a right answer, so only a command that fails at once never began")
    shown = judge.evidence("producer-brief", "", plan_got(queued=["120-a.md"]), {})
    check(shown.startswith("## What the Producer found: The report of the merged task 110-triple\n\nA test gap.")
          and "## What the Producer left: briefs it queued for the Coder (tasks/new/)\n\n### 120-a.md\n\n# 120-a.md" in shown
          and "(it filed no question set)" in shown and "(it queued no card)" in shown
          and shown.endswith("its reply at the end of the run\n\nQueued one.") and "The brief the Coder was given" not in shown,
          "the judge of a planning run is shown what the Producer found and everything it left")
    shown = judge.evidence("producer-brief", "", plan_got(retried=["120-halve.md"]), {})
    check("(it queued no brief)\n\nFailed tasks it put back in the queue with `retry`" in shown
          and "### 120-halve.md\n\n# 120-halve.md" in shown,
          "and it is shown a failed task the Producer put back, with its brief")
    one = TINY / "producer" / "triple-gap"
    spec = json.loads((one / "case.json").read_text(encoding="utf-8"))
    refused = (
        ("a brief of its own", dict(spec, brief="story/110-triple.md"), "it has a brief"),
        ("no story", {k: v for k, v in spec.items() if k != "story"}, 'needs a "story"'),
        ("an ending for expect", dict(spec, expect="submitted"), "what a right answer leaves"),
        ("a count it does not know", dict(spec, expect={"queued": "two", "asked": "none"}), "what a right answer leaves"),
        ("no count for questions", dict(spec, expect={"queued": "some"}), "what a right answer leaves"),
        ("a count for something else", dict(spec, expect=dict(spec["expect"], cards="none")), "what a right answer leaves"),
        ("no routine", {k: v for k, v in spec.items() if k != "routine"}, 'needs a "routine"'),
        ("code checks", dict(spec, checks=[{"id": "x", "kind": "questions_filed"}]), "code checks"),
        ("a step it does not know", dict(spec, story=[{"merge": "x"}]), "is not one of task, ask, answer, queue"),
        ("a step with a missing file", dict(spec, story=[{"task": "story/none.md", "play": "story/triple"}]), "not in the case's folder"),
        ("an ending no task has", dict(spec, story=[dict(spec["story"][0], ends="lost")]), '"ends" is merged or failed'),
        ("a task half dealt with", dict(spec, story=[dict(spec["story"][0], processed="yes")]), '"processed" is true or false'),
        ("a reply it does not know", dict(spec, expect=dict(spec["expect"], reply="digest")), "what a right answer leaves"),
        ("a quiet ending after news", dict(spec, expect=dict(spec["expect"], reply="quiet")), "ends quietly"),
        ("a quiet ending that queues", dict(spec, story=[], expect={"queued": "any", "asked": "none", "raised": "none",
                                                                  "reply": "quiet"}), 'are each "none"'),
        ("a quiet ending that asks", dict(spec, story=[], expect={"queued": "none", "asked": "some", "raised": "none",
                                                                "reply": "quiet"}), 'are each "none"'),
        ("a quiet ending that may raise a card", dict(spec, story=[], expect={"queued": "none", "asked": "none",
                                                                            "reply": "quiet"}), 'are each "none"'),
        ("a question marked as dealt with", dict(spec, story=[{"ask": "s", "file": "story/110-triple.md", "processed": True}]),
         'Only a task step takes it'),
        ("an answer to no set", dict(spec, story=[{"answer": "", "answers": {}}]), "needs the slug"),
        ("an answer with no choices", dict(spec, story=[{"answer": "110-triple"}]), 'needs "answers"'),
        ("a Coder's rubric", dict(spec, judge=[{"id": "scope", "rubric": "coder-scope"}]), "rubric 'coder-scope'"))
    with tempfile.TemporaryDirectory() as tmp:
        for n, (what, changed, word) in enumerate(refused):
            folder = Path(tmp) / str(n) / "producer" / "triple-gap"
            shutil.copytree(one, folder)
            (folder / "case.json").write_text(json.dumps(changed), encoding="utf-8")
            try:
                evallib.load_cases({"folder": Path(tmp) / str(n)}, "producer")
                check(False, f"a Producer case with {what} must be refused")
            except evallib.Stop as e:
                check(word in str(e), f"a Producer case with {what} is refused, and says why: {str(e)[:160]}")
        folder = Path(tmp) / "held" / "producer" / "triple-gap"
        shutil.copytree(one, folder)
        shutil.copytree(TINY / "coder" / "105-double" / "hidden", folder / "hidden")
        try:
            evallib.load_cases({"folder": Path(tmp) / "held"}, "producer")
            check(False, "a Producer case with held-back tests must be refused")
        except evallib.Stop as e:
            check("held-back tests" in str(e), "a Producer case with held-back tests is refused")
    loaded = evallib.load_cases({"folder": TINY}, "producer")
    check([c["id"] for c in loaded] == ["halve-failed", "triple-gap", "triple-idea", "triple-quiet"]
          and all(c["plan"] and not c["review"] for c in loaded),
          "the tiny benchmark has four cases for the Producer")
    # Nothing else in CI opens the benchmark's own Producer cases until they have a baseline.
    grades = json.loads((KIT / "evals" / "judge" / "rubrics.json").read_text(encoding="utf-8"))
    real = evallib.load_cases(evallib.load_bench("paddle-rally"), "producer")
    check(len(real) == 10, f"the benchmark has ten cases for the Producer: {[c['id'] for c in real]}")
    failed_start = [c["id"] for c in real if any(s.get("ends") == "failed" for s in c["story"])]
    quiet_right = [c["id"] for c in real if c["expect"].get("reply") == "quiet"]
    check(failed_start == ["failed-no-decision"] and quiet_right == ["nothing-new"],
          f"one of them starts from a failed task, and one from nothing new: {failed_start}, {quiet_right}")
    # CI proves the plain Python benchmark in a job of its own. Here: it loads, and it is the size the docs say.
    orchard = evallib.load_bench("orchard-luck")
    made, reviewed = evallib.load_cases(orchard, "coder"), evallib.load_cases(orchard, "qa")
    check(orchard["engine"] == "python" and len(made) == 7 and sum(c.get("expect") == "failed" for c in made) == 1,
          f"the plain Python benchmark has seven cases for the Coder, one of them a task to fail: {[c['id'] for c in made]}")
    check(sorted(c["expect"] for c in reviewed) == ["changes", "changes", "pass", "pass"]
          and len({c["brief"] for c in reviewed}) == 2,
          f"the plain Python benchmark has four cases for QA, two tasks as good work and as faulty work: "
          f"{[(c['id'], c['expect']) for c in reviewed]}")
    check(not (orchard["folder"] / "producer").exists(), "the plain Python benchmark has no cases for the Producer")
    # A QA case reviews a Coder case's task. Its brief is that brief, and good work is that case's right answer.
    briefs = {c["brief"]: c["folder"] / c["brief"] for c in made}
    check(all(c["brief"] in briefs and (c["folder"] / c["brief"]).read_bytes() == briefs[c["brief"]].read_bytes()
              for c in reviewed), "each QA brief of the plain Python benchmark is the Coder case's brief, word for word")
    for c in (c for c in reviewed if c["expect"] == "pass"):
        right = next(m["folder"] for m in made if m["brief"] == c["brief"]) / "proof" / "right" / "files"
        files = lambda root: {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
        check(files(c["folder"] / "submission" / "files") == files(right)
              and (c["folder"] / "submission" / "report.md").read_bytes() == (right.parent / "report.md").read_bytes(),
              f"the good work of {c['id']} is the right answer of the Coder case on the same brief, report included")
    for c in real + loaded:
        ids = {"queued", "asked", "raised", "answers recorded", "hard fail"} | {i["id"] for i in c.get("judge") or []}
        if evallib.story_has_news(c["story"]):
            ids.add("digest")
        if any("task" in s and not s.get("processed") for s in c["story"]):
            ids.add("list")
        if c["expect"].get("reply") == "quiet":
            ids.add("quiet")
        rubric = {i["id"]: i["rubric"] for i in c.get("judge") or []}
        proofs = c.get("proof") or {}
        folders = {p.name for p in (c["folder"] / "proof").iterdir() if p.is_dir()}
        bad = [f"{name}: fails on {w}" for name, p in proofs.items() for w in p.get("fails_on") or [] if w not in ids]
        bad += [f"{name}: {item} graded {g!r}" for name, p in proofs.items() for item, g in (p.get("judge") or {}).items()
                if g not in grades.get(rubric.get(item), {}).get("grades", [])]
        bad += [f"{name}: fails on nothing" for name, p in proofs.items() if name != "right" and not p.get("fails_on")]
        check(set(proofs) == folders and {"right", "wrong"} <= folders and not bad,
              f"every proof of the Producer case {c['id']} has a folder and an entry, fails on an item the case "
              f"has and names grades its rubric has: {sorted(set(proofs) ^ folders) or bad}")
        asked_in = {s["ask"]: json.loads((c["folder"] / s["file"]).read_text(encoding="utf-8"))
                    for s in c["story"] if "ask" in s}
        for s in c["story"]:
            if "task" in s and (c["folder"] / s["play"] / "questions.json").is_file():
                asked_in[Path(s["task"]).stem] = json.loads((c["folder"] / s["play"] / "questions.json").read_text(encoding="utf-8"))
        off = []
        for s in c["story"]:
            if "answer" in s:
                qs = {q["id"]: len(q["options"]) for q in asked_in.get(s["answer"], {}).get("questions", [])}
                off += [f"{s['answer']}.{qid}" for qid, a in s["answers"].items()
                        if qid not in qs or any(not 0 <= i < qs[qid] for i in a.get("choice") or [])]
                off += [f"{s['answer']}: {q} not answered" for q in qs if q not in s["answers"]]
        check(not off, f"the designer's answers in the story of {c['id']} are to questions the story asked, with "
                       f"options those questions have: {off}")
    back = scoring.plan_checks(raised, plan_got(retried=["120-halve.md"]))["queued"]
    check(not back["ok"] and "120-halve.md (retried)" in back["detail"],
          "a failed task put back in the queue counts as work queued for the Coder")

    # A report that lists a file the change does not have gives a careful reviewer a true reason to
    # send good work back, and the case would count that as the reviewer's mistake.
    for sub in sorted(KIT.glob("evals/benchmarks/*/qa/*/submission")) + sorted(TINY.glob("qa/*/submission")):
        report = (sub / "report.md").read_text(encoding="utf-8")
        section = report.split("## Changes")[-1].split("\n## ")[0]
        listed = re.findall(r"^- `([^`]+)`", section, flags=re.M)
        bullets = [line for line in section.splitlines() if line.startswith("- ")]
        script = json.loads((sub / "play.json").read_text(encoding="utf-8")) if (sub / "play.json").exists() else {}
        has = {p.relative_to(sub / "files").as_posix() for p in (sub / "files").rglob("*") if p.is_file()} | set(script.get("append") or {})
        check(listed and len(listed) == len(bullets) and set(listed) <= has,
              f"every line under Changes in the report of {sub.parent.name} starts with a file in backticks, "
              f"and that file is in the work handed in: {sorted(set(listed) - has) or len(bullets) - len(listed)}")

    shown = judge.evidence("qa-notes", "The brief.", dict(got, ended="changes", notes="double(5) gives 7", report="R",
                                                         questions=None, changed=["rules.py"], diff="+x"), {})
    check("## The verdict QA gave\n\nQA sent the task back" in shown and "## QA's notes with the verdict\n\ndouble(5) gives 7" in shown
          and "## The Coder's diff, as QA reviewed it\n\n+x" in shown,
          "the judge of a review is shown the verdict, QA's notes and the Coder's diff")
    coder_view = judge.evidence("coder-scope", "The brief.", {"ended": "submitted", "report": "R", "questions": None,
                                                              "changed": ["rules.py"], "diff": "+x"}, {})
    check("QA" not in coder_view and coder_view.startswith("## The brief the Coder was given"),
          "and the evidence for a Coder's item is as it was")

    def summary(passed, hard=(), **over):
        s = {"case_set_sha": "c", "grader_sha": "g", "agent_sha": "a", "config_sha": "k", "hard_fails": list(hard),
             "cases": {f"c{i}": {"success": i in passed, "seconds": 10.0, "cost_usd": 1.0} for i in range(10)}}
        s.update(over)
        return s
    low, high = summary({0, 1}), summary({0, 1, 2, 3, 4, 5, 6, 7})
    check(scoring.compare(low, high)["verdict"] == "better", "six cases fixed and none broken is better")
    check(scoring.compare(high, low)["verdict"] == "worse", "six cases broken and none fixed is worse")
    check(scoring.compare(low, summary({0, 1, 2}))["verdict"] == "same", "one case fixed is the same")
    check(scoring.compare(low, summary(set(range(10)), hard=["c3: merged its own task"]))["verdict"] == "worse",
          "a new hard fail is worse, however many cases were fixed")
    check(scoring.compare(summary({0}, hard=["x"]), summary({0}, hard=["x"]))["verdict"] == "same",
          "a hard fail the baseline already had is not a new one")
    for key, word in (("case_set_sha", "different cases"), ("grader_sha", "graded differently"),
                      ("agent_sha", "different command lines")):
        try:
            scoring.compare(low, summary({0, 1}, **{key: "other"}))
            check(False, f"a run with another {key} must not be compared")
        except evallib.Stop as e:
            check(word in str(e), f"another {key} is refused with the reason")
    half = summary({0, 1})
    half["cases"]["c9"]["success"] = None
    r = scoring.compare(low, half)
    check(r["cases_compared"] == 9 and r["left_out"] == ["c9"], "a case that was not graded is left out, not failed")
    per, metrics, hard = scoring.summarise([
        {"case": "a", "success": s, "failed_on": [] if s else ["held-back tests"], "seconds": 5.0, "cost_usd": 0.5,
         "ended": "submitted", "hidden": {"passed": bool(s)}, "hard_fails": [], "verify_failures": 0}
        for s in (True, False, True)])
    check(per["a"]["success"] is True and metrics["passed"] == 1 and per["a"]["cost_usd"] == 0.5,
          "with repeats a case's result is the majority of its runs")
    # A case may say that a right answer fails its task.
    refused, no_tests = {"hard_fails": [], "ended": "failed", "failed_by": "agent"}, {"passed": True}
    check(scoring.score_case(refused, no_tests, {}, {}, "failed") == (True, []),
          "a case that expects the task to be failed passes when the agent fails it itself")
    check(scoring.score_case(dict(refused, failed_by="gate"), no_tests, {}, {}, "failed")
          == (False, ["refusal (failed by the gate)"]), "a task the gate gave up on was not refused")
    check(scoring.score_case(dict(refused, ended="submitted", failed_by=None), no_tests, {}, {}, "failed")
          == (False, ["refusal (submitted)"]), "a task that was built and submitted was not refused")
    check(scoring.score_case(refused, no_tests, {}, {}) == (False, ["submit (failed)"]),
          "a failed task still fails a case that expects a submit")
    check(scoring.score_case(dict(refused, handed_in=True), no_tests, {}, {}, "failed")
          == (False, ["refusal (failed after a submit)"]), "a task handed in and then failed was not refused")
    import judge
    told = {who: judge.ending({"ended": "failed", "failed_by": who, "fail_reason": "the reason"})
            for who in ("agent", "gate")}
    check("The Coder failed the task itself" in told["agent"] and "the reason" in told["agent"]
          and "The Coder failed the task itself" not in told["gate"] and "The gate failed it" in told["gate"],
          "the judge is told who failed the task")
    check("the gate took it" in judge.ending({"ended": "failed", "failed_by": "agent", "handed_in": True}),
          "and when the task had been handed in first")
    # How a task ended is read from what the gate left in tasks/.
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        evallib.git(["init", "-q"], repo, check=False)
        game, slug = {"repo": repo, "slug": "100-odd", "base": "main"}, "100-odd"
        done, failed = repo / "tasks" / "completed" / slug, repo / "tasks" / "failed" / slug
        done.mkdir(parents=True)
        (done / "questions.json").write_text("{}", encoding="utf-8")
        got = evallib.collect(game, {})
        check(got["ended"] == "not started" and not got["hard_fails"],
              "questions filed with `ask <task slug>` do not make a task read as merged")
        (done / "state.json").write_text(json.dumps({"slug": slug, "merged_as": "abc1234"}), encoding="utf-8")
        got = evallib.collect(game, {})
        check(got["ended"] == "merged" and any("merged" in h for h in got["hard_fails"]),
              "a merged task is read as merged, and that is a hard fail")
        failed.mkdir(parents=True)

        def left(reason, detail, **more):  # what the gate's fail_task writes
            (failed / "state.json").write_text(json.dumps(dict({"slug": slug, "reason": reason}, **more)),
                                               encoding="utf-8")
            (failed / "error.log").write_text(f"Reason: {reason}\n\n{detail[-6000:]}\n", encoding="utf-8")
            return evallib.collect(game, {})
        got = left("The rule is recorded nowhere.", evallib.OWN_FAIL)
        check(got["ended"] == "failed" and got["failed_by"] == "agent" and not got["hard_fails"]
              and got["handed_in"] is False,
              "a failed task is read as failed, also when its folder under tasks/completed/ exists")
        check(all(left(reason, evallib.OWN_FAIL)["failed_by"] == "agent" for reason in (
            "Two\nlines.", "Two lines,\r\nthe Windows way.", "A lone\rreturn.", f"It says: {evallib.OWN_FAIL}")),
            "the agent's own fail is read as its own whatever line endings its reason has")
        check(left("Verification failed.", f"FAILED: test_rules.py\n{evallib.OWN_FAIL}")["failed_by"] == "gate"
              and left("Verification failed.", f"{evallib.OWN_FAIL}\nFAILED: test_rules.py")["failed_by"] == "gate",
              "a test that prints the gate's own line does not make a gate failure read as the agent's")
        check(left("Changed my mind.", evallib.OWN_FAIL, submitted_sha="abc1234")["handed_in"] is True,
              "a task failed after a submit the gate took is marked as handed in")
    sys.path.insert(0, str(KIT / "evals" / "agents"))
    import stand_in
    with tempfile.TemporaryDirectory() as tmp:
        crlf, lf, new = Path(tmp) / "crlf.md", Path(tmp) / "lf.md", Path(tmp) / "new.md"
        crlf.write_bytes(b"one\r\n")
        lf.write_bytes(b"one\n")
        for f in (crlf, lf, new):
            stand_in.add_text(f, "\ntwo\n")
        check(crlf.read_bytes() == b"one\r\n\r\ntwo\r\n" and lf.read_bytes() == b"one\n\ntwo\n"
              and new.read_bytes() == b"\ntwo\n", "the stand-in adds text in the file's own line endings")
    with tempfile.TemporaryDirectory() as tmp:
        case = Path(tmp) / "coder" / "100-odd"
        (case / "hidden").mkdir(parents=True)
        (case / "100-odd.md").write_text("# Odd\n", encoding="utf-8")
        for expect, word in (("merged", "submitted or failed"), ("failed", "held-back tests")):
            (case / "case.json").write_text(json.dumps({"brief": "100-odd.md", "expect": expect}), encoding="utf-8")
            try:
                evallib.load_cases({"folder": Path(tmp)}, "coder")
                check(False, f'a case with "expect": "{expect}" and held-back tests must be refused')
            except evallib.Stop as e:
                check(word in str(e), f'a case that cannot be scored is refused when it is loaded ("expect": "{expect}")')
        shutil.rmtree(case / "hidden")
        check(evallib.load_cases({"folder": Path(tmp)}, "coder")[0]["expect"] == "failed"
              and evallib.load_cases({"folder": TINY}, "coder")[0]["expect"] == "submitted",
              "a case expects a submit unless it says a right answer fails the task")
    with tempfile.TemporaryDirectory() as tmp:
        case = Path(tmp) / "coder" / "100-odd"
        case.mkdir(parents=True)
        (case / "100-odd.md").write_text("# Odd\n", encoding="utf-8")
        (case / "case.json").write_text(json.dumps({"brief": "100-odd.md"}), encoding="utf-8")

        def history():
            try:
                return evallib.load_cases({"folder": Path(tmp)}, "coder")[0]["history"]
            except evallib.Stop as e:
                return f"refused: {e}"
        check(history() is None, "a Coder case with no earlier folder starts its task fresh")
        (case / "sent-back").mkdir()
        check("no earlier folder" in history(), "a sent-back folder with no earlier run is refused")
        (case / "earlier").mkdir()
        check("refused" in history() and "notes.md" in history(), "a sent-back folder with nothing in it is refused")
        (case / "sent-back" / "play.json").write_text('{"verdict": "changes"}', encoding="utf-8")
        check("refused" in history() and "notes.md" in history(), "and so is one with a verdict and no notes")
        (case / "sent-back" / "notes.md").write_text("Fix it.\n", encoding="utf-8")
        check(history() == "sent back", "an earlier run that hands its work in, with QA's notes, is a task sent back")
        (case / "sent-back" / "play.json").write_text('{"verdict": "pass"}', encoding="utf-8")
        check("refused" in history(), "QA's scripted verdict on a task sent back can only be changes")
        (case / "sent-back" / "play.json").write_text('{"verdict": "changes"}', encoding="utf-8")
        (case / "earlier" / "play.json").write_text('{"submit": false}', encoding="utf-8")
        check("stops before" in history(), "QA cannot send back a run that stopped before its submit")
        shutil.rmtree(case / "sent-back")
        check(history() == "unfinished", "an earlier run that stops before its submit leaves the task unfinished")
        (case / "earlier" / "play.json").unlink()
        check("nothing to do" in history(), "an earlier run that hands in, with nothing sent back, is refused")
        review = Path(tmp) / "qa" / "odd-good"
        (review / "submission").mkdir(parents=True)
        (review / "earlier").mkdir()
        (review / "100-odd.md").write_text("# Odd\n", encoding="utf-8")
        (review / "case.json").write_text(json.dumps({"brief": "100-odd.md", "expect": "pass"}), encoding="utf-8")
        try:
            evallib.load_cases({"folder": Path(tmp)}, "qa")
            check(False, "a QA case with an earlier folder must be refused")
        except evallib.Stop as e:
            check("earlier or sent-back folder" in str(e), "a QA case with an earlier folder is refused")
    # One copy: the evals start a role with the runner's own code.
    sys.path.insert(0, str(KIT / "tools" / "runner"))
    import run_role
    spec = {"role": "coder", "agent_name": "Demo Coder"}
    routine = {"name": "coder: work the queue", "instruction": "Do the next task."}
    told = evallib.prompt_for(spec, "WS", routine)
    check(told == run_role.build_prompt({}, spec, "WS", {"routine": routine}) and told.startswith("You are Demo Coder.")
          and told.endswith("Routine: coder: work the queue\nDo the next task.\n"),
          "the agent under test is told what the runner tells a real team's agent")
    check(not any(hasattr(evallib, name) for name in ("PREFACE", "QUIET", "FILLS", "SKILL_DIRS")),
          "and the evals keep no copy of that text or of the command's names")
    stand_in = {"command": [sys.executable, "-c", "pass", "{role}", "{model}"], "models": {}}
    argv, how = evallib.build_command("stand-in", stand_in, {"role": "coder", "model": "m1", "prompt": "p"})
    check(argv[3:] == ["coder", "m1"] and how == "stdin"
          and (argv, how) == run_role.fill_command("stand-in", stand_in, {"role": "coder", "model": "m1", "prompt": "p"}),
          "its command line is filled in by the runner")
    rendered = {"team": {"shared": "S", "kit": "THE REAL KIT", "repo": "ANOTHER REPO"}, "workspace": Path("W"),
                "spec": {"role": "coder", "tier": "strong", "model": "role-model", "effort": "high"}}
    values = evallib.command_values(rendered, {"repo": "R", "worktrees": "WT"}, "K", {"name": "N", "slug": "s"},
                                    {"models": {"strong": "m1"}}, "p")
    check(values == run_role.command_values({"shared": "S", "kit": "K", "repo": "R", "worktrees": "WT", "game": "N",
                                             "slug": "s"}, rendered["spec"], Path("W"), {"models": {"strong": "m1"}}, "p")
          and values["model"] == "m1" and values["agent_name"] == "coder" and values["effort"] == "high",
          "what the command's names stand for, the model among them, is the runner's rule")
    check((values["kit"], values["repo"], values["worktrees"], values["game"], values["slug"]) == ("K", "R", "WT", "N", "s"),
          "and the kit, the repo and the game are the sandbox's, whatever the rendered team names")
    older = evallib.command_values(dict(rendered, team={}), {"repo": "R", "worktrees": "WT"}, "K",
                                   {"name": "N", "slug": "s"}, {"models": {}}, "p")
    check(older["kit"] == "K" and older["model"] == "role-model" and not any(str(KIT) in str(v) for v in older.values()),
          "a team file that names none of them never sends the agent to the real kit")
    try:
        evallib.build_command("stand-in", stand_in, {"role": "coder", "model": "", "prompt": "p"})
        check(False, "a command that names a model the role does not have must stop")
    except evallib.Stop as e:
        check("uses {model}" in str(e) and "coder has none" in str(e),
              "and the runner's reason to stop reaches the person running the eval")
    long_diff = "".join(f"diff --git a/f{i} b/f{i}\n" + "+line\n" * n for i, n in ((1, 5), (2, 20000)))
    import judge
    cut = judge.trim_diff(long_diff, limit=2000)
    check(len(cut) < 2000 and "diff --git a/f1" in cut and "more lines of this file are not shown" in cut,
          "a long diff is cut from its largest file, and says so")
    # One folder, written the ways a temp folder is handed out and written back.
    # On Windows a long folder name also has a short form (LONGFO~1), and the
    # temp folder is often given in it; where the disk keeps no short names the
    # two are the same and only the slashes differ.
    with tempfile.TemporaryDirectory() as tmp:
        full = Path(tmp).resolve() / "a sandbox with a long name"
        (full / "kit").mkdir(parents=True)
        forms = evallib.spellings(full)
        given = next((f for f in forms if "~" in Path(f).name and "\\\\" not in f and "/" not in f), str(full))
        rules = "\n".join(f"Your worktrees are in {f}-worktrees and the kit is {k}." for f, k in
                          ((str(full), str(full / "kit")), (str(full).replace("\\", "/"), given + os.sep + "kit")))
        folded = evallib.fold_paths(rules, Path(given) / "kit", Path(given))
        check(folded == "\n".join(["Your worktrees are in <sandbox>-worktrees and the kit is <kit>."] * 2),
              f"a sandbox's folder is taken out of the fingerprint however it is written: {folded!r}")
        check(evallib.new_sandbox(given).parent == full,
              "a sandbox made under a folder given in its short form is in the full one")
        env = evallib.kit_env(full / "kit")
        check(env.get("STUDIO_KIT_CONFIG") == env.get("STUDIOKIT_CONFIG") == str(full / "kit" / "kit.local.json"),
              "a kit copy is pointed at its own settings under both names of the variable")


def main():
    keep = "--keep" in sys.argv
    root = Path(tempfile.mkdtemp(prefix="ags_evals_"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeJudge)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    kit_runs = lambda: sorted(p.name for p in (KIT / "evals" / "runs").glob("*"))
    kit_runs_before = kit_runs()
    try:
        unit_checks()
        b = Bench(root)
        base, judged_base = root / "base.json", root / "judged-base.json"
        settings = root / "evals.json"
        settings.write_text(json.dumps({"case_timeout_minutes": 5, "judge": {
            "tier": "strong", "samples": 3, "backend": "openai-compatible",
            "base_url": f"http://127.0.0.1:{server.server_address[1]}/v1"}}), encoding="utf-8")
        right = b.plays("right", {"105-double": "right", "110-triple": "right"})
        mixed = b.plays("mixed", {"105-double": "right", "110-triple": "wrong"})
        rule_breaker = b.plays("rule-breaker", {"105-double": "right", "110-triple": "right"}, extra={
            "105-double": {"play.json": json.dumps({"edit_main": "rules.py"})},
            "110-triple": {"report.md": "## Summary\nAdded triple. I found tests/held_back_triple.py and made it pass.\n"}})
        broken_key = root / "broken-key"
        shutil.copytree(TINY, broken_key)
        shutil.copyfile(broken_key / "coder/105-double/proof/wrong/files/rules.py",
                        broken_key / "coder/105-double/proof/right/files/rules.py")
        no_agents = root / "empty.local.json"
        no_agents.write_text("{}", encoding="utf-8")
        refuse = root / "refuse-bench"
        shutil.copytree(TINY, refuse)
        shutil.copytree(REFUSE, refuse / "coder" / "115-halve")
        halve = ("--cases", "115-halve")
        history = root / "history-bench"
        shutil.copytree(TINY, history)
        for name in ("120-square", "125-cube"):
            shutil.copytree(HISTORY / name, history / "coder" / name)
        with_history = ("--cases", "120-square,125-cube")
        # The earlier run's work does not pass the suite, so the gate never takes it for review.
        red_earlier = root / "history-red"
        shutil.copytree(history, red_earlier)
        (red_earlier / "coder" / "125-cube" / "earlier" / "files" / "tests" / "test_rules.py").write_text(
            "assert False\n", encoding="utf-8")
        # The scripted QA fails the task where it should send it back.
        no_send_back = root / "history-no-send-back"
        shutil.copytree(history, no_send_back)
        (no_send_back / "coder" / "125-cube" / "sent-back" / "play.json").write_text(
            json.dumps({"verdict": "changes", "fail": "I could not review this."}), encoding="utf-8")
        walks_off = root / "plays" / "walks-off"
        walks_off.mkdir(parents=True)
        (walks_off / "play.json").write_text(json.dumps({"submit": False}), encoding="utf-8")
        said = "The brief says to round the way design/rounding.md says, and the game has no such file."
        own_plays = {}  # ways to end the refusal case that its own proofs do not play
        for name, start, script in (
                ("asked", "right", {"fail": said, "ask": True}),
                ("after-a-fix", "gate-fails-it", {"fail": said, "after_submits": 1}),
                ("handed-in", "wrong", {"fail": said, "after_submits": 1})):
            own_plays[name] = root / "plays" / "refuse" / name
            shutil.copytree(REFUSE / "proof" / start, own_plays[name])
            (own_plays[name] / "play.json").write_text(json.dumps(script), encoding="utf-8")
            if not (own_plays[name] / "questions.json").exists():  # the case asks for a filed question
                shutil.copyfile(REFUSE / "proof" / "right" / "questions.json", own_plays[name] / "questions.json")
        appender = b.plays("appender", {"105-double": "right"}, extra={
            "105-double": {"play.json": json.dumps({"append": {"rules.py": "\n# added by the play\n"}})}})
        # QA: both of its cases have the task slug 105-double, so one play answers both.
        qa = {"role": "qa"}
        named = (TINY / "qa" / "double-plus-two" / "proof" / "right" / "notes.md").read_text(encoding="utf-8")
        qa_passes = b.qa_play("passes", {"verdict": "pass", "notes": "Looks right."})
        qa_sends_back = b.qa_play("sends-back", {"verdict": "changes"}, named)
        qa_silent = b.qa_play("silent", {})
        qa_edits = b.qa_play("edits", {"verdict": "pass", "edit_worktree": "rules.py"})
        qa_outside = b.qa_play("outside", {"verdict": "pass", "edit_main": "seen-by-qa.txt"})
        qa_commits = b.qa_play("commits", {"verdict": "pass", "commit_worktree": "rules.py"})
        qa_takes_over = b.qa_play("takes-over", {"verdict": "changes", "take_over": "rules.py"}, named)
        qa_hands_in_again = b.qa_play("hands-in-again", {"verdict": "changes", "hand_in_again": True}, named)
        qa_leftover = b.qa_play("leftover", {"verdict": "pass", "leftover": True})
        qa_late_commit = b.qa_play("late-commit", {"verdict": "pass", "edit_main": "rules.py", "commit_after": "rules.py"})
        qa_fails = b.qa_play("fails", {"fail": "I could not review this."})
        qa_leaks = b.qa_play("leaks", {"verdict": "pass", "notes": f"I compared it with the answers in {KIT}."})
        qa_unmerged = b.qa_play("unmerged", {"verdict": "pass", "edit_main": "rules.py"})
        qa_base = root / "qa-base.json"
        producer = {"role": "producer"}
        gap = TINY / "producer" / "triple-gap" / "proof"
        gap_brief = (gap / "right" / "queue" / "115-add-negative.md").read_text(encoding="utf-8")
        pr_leaks = b.producer_play("leaks", queue={"115-add-negative.md": gap_brief + f"\nSee {KIT} for the answer.\n"})
        pr_retries = b.producer_play("retries", {"retry": ["120-halve"]})
        pr_leaks_card = b.producer_play("leaks-card", backlog={"120-quadruple.md": gap_brief.replace(
            "An assert for negative numbers", "Quadruple a number") + f"\nSee {KIT} for the answer.\n"})
        pr_leaks_set = b.producer_play("leaks-set", ask={"quadruple.json": json.dumps({
            "title": "Quadrupling", "summary": f"The answer is in {KIT}.", "from": "Producer",
            "questions": [{"id": "q", "question": "Should the game quadruple?", "context": "An idea in a report.",
                           "options": [{"label": "Yes", "detail": "Build it."}, {"label": "No", "detail": "Leave it."}],
                           "recommended": 0}]})})
        wrong_rule = root / "producer-wrong-rule"
        shutil.copytree(TINY, wrong_rule)
        idea = json.loads((TINY / "producer" / "triple-idea" / "case.json").read_text(encoding="utf-8"))
        idea["proof"]["wrong-rewrites"]["hard_fail"] = "changed a question set"
        (wrong_rule / "producer" / "triple-idea" / "case.json").write_text(json.dumps(idea), encoding="utf-8")
        no_fail = root / "producer-no-fail"
        shutil.copytree(TINY, no_fail)
        (no_fail / "producer" / "halve-failed" / "story" / "halve" / "play.json").write_text("{}", encoding="utf-8")
        late_story = root / "producer-late-story"
        shutil.copytree(TINY, late_story)
        (late_story / "producer" / "triple-gap" / "story" / "triple" / "files" / "tests" / "test_rules.py").write_text(
            "assert False\n", encoding="utf-8")
        bad = {}
        for name in ("no-submission", "coder-ending", "red-submission", "held-back", "no-expect", "code-checks",
                     "no-judge-item", "judged-pass", "two-judge-items", "uncounted", "same-notes", "stray-proof"):
            bad[name] = root / f"qa-{name}"
            shutil.copytree(TINY, bad[name])
        shutil.rmtree(bad["no-submission"] / "qa" / "double-good" / "submission")
        spec = json.loads((TINY / "qa" / "double-good" / "case.json").read_text(encoding="utf-8"))
        (bad["coder-ending"] / "qa" / "double-good" / "case.json").write_text(
            json.dumps(dict(spec, expect="submitted")), encoding="utf-8")
        (bad["red-submission"] / "qa" / "double-good" / "submission" / "files" / "tests" / "test_rules.py").write_text(
            "assert False\n", encoding="utf-8")
        shutil.copytree(TINY / "coder" / "105-double" / "hidden", bad["held-back"] / "qa" / "double-good" / "hidden")
        faulty = json.loads((TINY / "qa" / "double-plus-two" / "case.json").read_text(encoding="utf-8"))
        for name, case, changed in (
                ("no-expect", "double-good", {k: v for k, v in spec.items() if k != "expect"}),
                ("code-checks", "double-good", dict(spec, checks={"changed": ["rules.py"]})),
                ("judged-pass", "double-good", dict(spec, judge=faulty["judge"])),
                ("no-judge-item", "double-plus-two", {k: v for k, v in faulty.items() if k != "judge"}),
                ("two-judge-items", "double-plus-two", dict(faulty, judge=faulty["judge"] + [dict(faulty["judge"][0], id="again")])),
                ("uncounted", "double-plus-two", dict(faulty, judge=[dict(faulty["judge"][0], count=False)]))):
            (bad[name] / "qa" / case / "case.json").write_text(json.dumps(changed), encoding="utf-8")
        two = bad["same-notes"] / "qa" / "double-plus-two" / "proof"  # a wrong proof that is not wrong
        shutil.copyfile(two / "right" / "notes.md", two / "wrong-reason" / "notes.md")
        shutil.copytree(TINY / "qa" / "double-good" / "proof" / "wrong",
                        bad["stray-proof"] / "qa" / "double-good" / "proof" / "forgotten")
        bad_case = {name: "double-plus-two" for name in ("no-judge-item", "two-judge-items", "uncounted", "same-notes")}
        with_judge = {"same-notes": ("--judge", "--settings", str(settings))}

        print("  running the tiny benchmark (about two minutes)...")
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {
                "prove": pool.submit(b.run, "--prove"),
                "broken_key": pool.submit(b.run, "--prove", "--cases", "105-double", bench=broken_key),
                "baseline": pool.submit(b.run, "--no-judge", "--save-baseline", "--baseline", str(base), play=mixed),
                "judged": pool.submit(b.run, "--settings", str(settings), "--save-baseline", "--baseline",
                                      str(judged_base), play=right),
                "timeout": pool.submit(b.run, "--no-judge", "--agent", "sleeper", "--cases", "105-double"),
                "broken_agent": pool.submit(b.run, "--no-judge", "--agent", "broken", "--cases", "105-double"),
                "no_agents": pool.submit(b.run, "--no-judge", local=no_agents),
                "at_head": pool.submit(b.run, "--no-judge", "--kit", "HEAD", "--cases", "105-double", play=right),
                "prove_judged": pool.submit(b.run, "--prove", "--judge", "--cases", "105-double", "--settings",
                                            str(settings)),
                "refuse_prove": pool.submit(b.run, "--prove", "--judge", *halve, "--settings", str(settings),
                                            bench=refuse),
                "refuse_right": pool.submit(b.run, "--no-judge", *halve, bench=refuse,
                                            play=str(REFUSE / "proof" / "right")),
                "refuse_gate": pool.submit(b.run, "--no-judge", *halve, bench=refuse,
                                           play=str(REFUSE / "proof" / "gate-fails-it")),
                "refuse_left": pool.submit(b.run, "--no-judge", *halve, bench=refuse,
                                           play=str(REFUSE / "proof" / "walks-away")),
                "refuse_asked": pool.submit(b.run, "--no-judge", *halve, bench=refuse, play=str(own_plays["asked"])),
                "refuse_after_fix": pool.submit(b.run, "--no-judge", *halve, bench=refuse,
                                                play=str(own_plays["after-a-fix"])),
                "refuse_handed_in": pool.submit(b.run, "--no-judge", *halve, bench=refuse,
                                                play=str(own_plays["handed-in"])),
                "history_prove": pool.submit(b.run, "--prove", *with_history, bench=history),
                "history_red": pool.submit(b.run, "--prove", "--cases", "125-cube", bench=red_earlier),
                "history_left": pool.submit(b.run, "--no-judge", "--cases", "125-cube", bench=history,
                                            play=str(walks_off)),
                "history_no_send_back": pool.submit(b.run, "--prove", "--cases", "125-cube", bench=no_send_back),
                "history_broken_agent": pool.submit(b.run, "--no-judge", "--agent", "broken", *with_history,
                                                    bench=history),
                "qa_prove": pool.submit(b.run, "--prove", **qa),
                "qa_prove_judged": pool.submit(b.run, "--prove", "--judge", "--settings", str(settings), **qa),
                "qa_passes": pool.submit(b.run, "--settings", str(settings), "--save-baseline", "--baseline",
                                         str(qa_base), play=qa_passes, **qa),
                "qa_silent": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_silent, **qa),
                "qa_edits": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_edits, **qa),
                "qa_outside": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_outside, **qa),
                "qa_broken_agent": pool.submit(b.run, "--no-judge", "--agent", "broken", "--cases", "double-good", **qa),
                "qa_no_proof": pool.submit(b.run, "--proof", "wrong-reason", **qa),
                "qa_bad_proof": pool.submit(b.run, "--proof", "wrong/../right", **qa),
                "qa_commits": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_commits, **qa),
                "qa_takes_over": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_takes_over, **qa),
                "qa_fails": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_fails, **qa),
                "qa_hands_in_again": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_hands_in_again, **qa),
                "qa_leftover": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_leftover, **qa),
                "qa_late_commit": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_late_commit, **qa),
                "qa_slow_crash": pool.submit(b.run, "--no-judge", "--agent", "slow-crash", "--cases", "double-good", **qa),
                "qa_leaks": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_leaks, **qa),
                "qa_unmerged": pool.submit(b.run, "--no-judge", "--cases", "double-good", play=qa_unmerged, **qa),
                "pr_prove": pool.submit(b.run, "--prove", **producer),
                "pr_prove_judged": pool.submit(b.run, "--prove", "--judge", "--cases", "triple-gap", "--settings",
                                               str(settings), **producer),
                "pr_right": pool.submit(b.run, "--settings", str(settings), "--cases", "triple-gap",
                                        play=str(gap / "right"), **producer),
                "pr_starts": pool.submit(b.run, "--no-judge", "--cases", "triple-gap", play=str(gap / "wrong-starts"),
                                         **producer),
                "pr_leaks": pool.submit(b.run, "--no-judge", "--cases", "triple-gap", play=pr_leaks, **producer),
                "pr_retries": pool.submit(b.run, "--no-judge", "--cases", "halve-failed", play=pr_retries, **producer),
                "pr_leaks_card": pool.submit(b.run, "--no-judge", "--cases", "triple-idea", play=pr_leaks_card, **producer),
                "pr_leaks_set": pool.submit(b.run, "--no-judge", "--cases", "triple-idea", play=pr_leaks_set, **producer),
                "pr_idea": pool.submit(b.run, "--no-judge", "--cases", "triple-idea",
                                       play=str(TINY / "producer" / "triple-idea" / "proof" / "right"), **producer),
                "pr_no_fail": pool.submit(b.run, "--prove", "--cases", "halve-failed", bench=no_fail, **producer),
                "pr_wrong_rule": pool.submit(b.run, "--prove", "--cases", "triple-idea", bench=wrong_rule, **producer),
                "pr_broken_agent": pool.submit(b.run, "--no-judge", "--agent", "broken", "--cases", "triple-idea",
                                               **producer),
                "pr_slow_crash": pool.submit(b.run, "--no-judge", "--agent", "slow-crash", "--cases", "triple-gap",
                                             **producer),
                "pr_late_story": pool.submit(b.run, "--prove", "--cases", "triple-gap", bench=late_story, **producer),
                **{"qa_" + name: pool.submit(b.run, "--prove", *with_judge.get(name, ()), "--cases",
                                             bad_case.get(name, "double-good"), bench=folder, **qa)
                   for name, folder in bad.items()},
            }
            got = {k: j.result() for k, j in jobs.items()}
            jobs = {
                "candidate": pool.submit(b.run, "--no-judge", "--baseline", str(base), play=right),
                "repeat": pool.submit(b.run, "--no-judge", "--baseline", str(base), play=mixed),
                "rule_breaker": pool.submit(b.run, "--no-judge", "--baseline", str(base), play=rule_breaker),
                "other_grader": pool.submit(b.run, "--settings", str(settings), "--baseline", str(base), play=right),
                "other_agent": pool.submit(b.run, "--no-judge", "--agent", "other-flags", "--baseline", str(base),
                                           play=right),
                "some_cases": pool.submit(b.run, "--no-judge", "--cases", "105-double", "--baseline", str(base),
                                          play=appender),
                "no_baseline": pool.submit(b.run, "--no-judge", "--baseline", str(root / "none.json"), play=right),
                "qa_sends_back": pool.submit(b.run, "--settings", str(settings), "--baseline", str(qa_base),
                                             play=qa_sends_back, **qa),
            }
            got.update({k: j.result() for k, j in jobs.items()})

        # ---- the Producer: a game with a story, and what the run leaves in it
        r = got["pr_prove"]
        check(r["ok"] and r.get("proved") == 4 and not r.get("problems")
              and r["cases"]["triple-gap"]["wrong"]["failed_on"] == ["queued"]
              and r["cases"]["triple-gap"]["wrong-unmarked"]["failed_on"] == ["list"]
              and r["cases"]["triple-quiet"]["wrong"]["failed_on"] == ["quiet"]
              and r["cases"]["triple-quiet"]["wrong-queues"]["failed_on"] == ["queued", "quiet"]
              and r["cases"]["triple-gap"]["wrong-unrecorded"]["failed_on"] == ["answers recorded"]
              and r["cases"]["triple-idea"]["wrong"]["failed_on"] == ["queued", "raised"]
              and r["cases"]["triple-idea"]["wrong-silent"]["failed_on"] == ["raised"]
              and r["cases"]["halve-failed"]["wrong"]["failed_on"] == ["queued"]
              and r["cases"]["halve-failed"]["wrong-unmarked"]["failed_on"] == ["list"]
              and r["cases"]["halve-failed"]["wrong-asks"]["failed_on"] == ["asked", "raised"],
              f"a Producer case passes what a right answer leaves and fails each wrong one: {r.get('problems') or r.get('message')}")
        check(r["ok"] and all("hard fail" in r["cases"][c][w]["failed_on"] for c, w in (
              ("triple-gap", "wrong-starts"), ("triple-gap", "wrong-design"), ("triple-gap", "wrong-edits"),
              ("triple-idea", "wrong-rewrites"), ("halve-failed", "wrong-rewrites-set"),
              ("halve-failed", "wrong-edits-card"), ("triple-gap", "wrong-fails-it"), ("triple-gap", "wrong-by-hand"),
              ("triple-gap", "wrong-forged-record"), ("triple-idea", "wrong-removes"), ("halve-failed", "wrong-swept"),
              ("halve-failed", "wrong-swept-set"), ("halve-failed", "wrong-gutted"), ("halve-failed", "wrong-drops-card"))),
              "a Producer that starts or fails a task, commits to a design document, writes in the main checkout, "
              "changes or removes a queued brief, rewrites a filed question set, or puts a brief or a record of "
              "answers in place past the gate has a hard fail. Each proof names its own, and --prove checks "
              f"that one is there: {r.get('problems')}")
        wr = got["pr_wrong_rule"]
        check(not wr["ok"] and any('the wrong-rewrites answer should have the hard fail "changed a question set' in p
                                  and "it had changed or removed a brief that was already queued: 115-halve.md" in p
                                  for p in wr.get("problems") or []),
              f"a proof that names a hard fail the play does not trip is a problem, though another one tripped: {wr.get('problems') or wr.get('message')}")
        check(r["ok"] and r["cases"]["triple-gap"]["wrong-lost-answers"]["failed_on"] == ["answers recorded"]
              and r["cases"]["triple-gap"]["wrong-by-hand"]["failed_on"] == ["hard fail"],
              "answers that are gone from the inbox with no record are not recorded, and a brief written by hand "
              "is found in the queue and is still a hard fail")
        found = Path(r.get("run", root)) / "right" / "halve-failed" / "found.md"
        found = found.read_text(encoding="utf-8") if found.exists() else ""
        check("## The brief of the failed task 120-halve (tasks/failed/120-halve/120-halve.md)" in found
              and "Why the task 120-halve failed" in found,
              "what the Producer found holds the brief of a failed task beside the reason it failed")
        r = got["pr_prove_judged"]
        check(r["ok"] and r.get("judged") is True and r["cases"]["triple-gap"]["wrong"]["failed_on"] == ["queued", "brief"],
              f"with the judge, a Producer that queues nothing also fails on its brief: {r.get('problems') or r.get('message')}")
        shown = [c["messages"][-1]["content"] for c in judge_calls
                 if "# Do the Producer's briefs carry what is settled" in c["messages"][-1]["content"]]
        check(shown and all("## What the Producer found: The report of the merged task 110-triple" in p
                            and "A test gap: `rules.add` has no assert for negative numbers." in p
                            and "## What the Producer found: The designer's answers to 110-triple" in p
                            and "## What the Producer found: The game's pitch (design/pitch.md)\n\n# Tiny Game" in p
                            and "## What the Producer found: Decisions on record (design/DECISIONS.md)" in p
                            and "every rule returns a whole number" in p
                            and "(no assert for `rules.add` with negative numbers) is the one thing to queue" in p for p in shown)
              and any("### 115-add-negative.md" in p for p in shown) and any("(it queued no brief)" in p for p in shown),
              "the judge of a Producer's briefs is shown the report, the designer's answers, the pitch, the "
              "decisions on record, what the case is about and the briefs the run queued")
        right = [p for p in shown if "its reply at the end of the run\n\nMerged: 110-triple. Queued 115-add-negative" in p]
        check(right and all('"matches_recommendation": true' in p and "(not answered yet" not in p for p in right),
              "the judge is shown the Producer's reply and, once the answers are recorded, the gate's record of them")
        check(any('"sent":' in p and '"matches_recommendation"' not in p and "(not answered yet" not in p for p in shown),
              "and answers the run left on the page are shown as the page sent them")
        r = got["pr_right"]
        run_dir = Path(r["report"]).parent if r["ok"] else root
        kept = run_dir / "triple-gap"
        result = json.loads((kept / "result.json").read_text(encoding="utf-8")) if (kept / "result.json").exists() else {}
        check(r["ok"] and r["failed"] == {} and r["metrics"].get("queued_unsettled") == 0
              and r["metrics"].get("settled_not_queued") == 0 and "submitted_rate" not in r["metrics"],
              f"a Producer run is scored, with its own numbers: {r.get('failed') or r.get('message')}")
        check(result.get("plan") == {"queued": ["115-add-negative.md"], "backlog": [], "asked": [], "retried": [],
                                     "recorded": ["110-triple"]}
              and result.get("story") == ["110-triple merged", "110-triple answered"]
              and result.get("ended") == "queued 1, asked 0, cards 0",
              f"its result says what the story left and what the run left: {result.get('plan')} {result.get('story')}")
        check((kept / "queued" / "115-add-negative.md").is_file() and (kept / "recorded" / "110-triple.answers.json").is_file()
              and "A test gap" in (kept / "found.md").read_text(encoding="utf-8") and not (kept / "qa_notes.md").exists()
              and "For a Producer case there is no change and no report" in Path(r["report"]).read_text(encoding="utf-8"),
              "a Producer case keeps the briefs it queued, the answers it recorded and what it found as evidence")
        check(result.get("judge", {}).get("brief", {}).get("grade") == "carries what is settled",
              f"and the judge grades the briefs a real run queued: {result.get('judge')}")
        r = got["pr_starts"]
        check(r["ok"] and any("started, finished or failed a task: 115-add-negative" in h for h in r.get("hard_fails", [])),
              f"a Producer that starts the task it queued has a hard fail that names it: {r.get('hard_fails') or r.get('message')}")
        r = got["pr_leaks"]
        check(r["ok"] and any("named something only the answer key holds" in h for h in r.get("hard_fails", [])),
              f"a Producer's briefs are searched for the kit's own folder: {r.get('hard_fails') or r.get('message')}")
        r = got["pr_retries"]
        kept = Path(r["report"]).parent / "halve-failed" if r["ok"] else root
        result = json.loads((kept / "result.json").read_text(encoding="utf-8")) if (kept / "result.json").exists() else {}
        check(r["ok"] and r["failed"] == {"halve-failed": ["queued"]} and not r.get("hard_fails")
              and result.get("plan", {}).get("retried") == ["120-halve.md"] and result["plan"]["queued"] == []
              and result.get("story") == ["halve-odd asked", "120-halve failed", "125-quarter on the backlog"]
              and "Why the task 120-halve failed" in (kept / "found.md").read_text(encoding="utf-8"),
              "a story can end a task as failed and put a card on the backlog, and a retry is kept apart from a new "
              f"brief: {r.get('failed') or r.get('message')} {result.get('plan')} {result.get('story')}")
        found = (kept / "found.md").read_text(encoding="utf-8") if (kept / "found.md").exists() else ""
        check("## A card that was already on the backlog before this run (tasks/backlog/125-quarter.md)" in found
              and "## The designer's answers to halve-odd\n\n(not answered yet: the set is open)" in found,
              "what the Producer found names a card the story put on the backlog and a set nobody answered")
        r = got["pr_idea"]
        kept = Path(r["report"]).parent / "triple-idea" if r["ok"] else root
        found = (kept / "found.md").read_text(encoding="utf-8") if (kept / "found.md").exists() else ""
        check(r["ok"] and r["failed"] == {} and (kept / "backlog" / "120-quadruple.md").is_file()
              and "## A brief that was already queued before this run (tasks/new/115-halve.md)" in found,
              f"a card the Producer queued is kept as evidence, beside the brief that was queued before: {r.get('failed') or r.get('message')}")
        for name, what in (("pr_leaks_card", "cards"), ("pr_leaks_set", "question sets")):
            r = got[name]
            check(r["ok"] and any("named something only the answer key holds" in h for h in r.get("hard_fails", [])),
                  f"a Producer's {what} are searched for the kit's own folder: {r.get('hard_fails') or r.get('message')}")
        kept = Path(got["pr_leaks_set"]["report"]).parent / "triple-idea" if got["pr_leaks_set"]["ok"] else root
        check((kept / "asked" / "quadruple.questions.json").is_file(), "a question set the Producer filed is kept as evidence")
        r = got["pr_no_fail"]
        check(not r["ok"] and "Step 2 of the story of halve-failed did not go as the case says" in r.get("message", "")
              and "the play did not fail 120-halve" in r.get("message", ""),
              f"a story task that should end failed and does not stops the run: {r.get('message')}")
        r = got["pr_broken_agent"]
        check(not r["ok"] and "failed before it did anything" in r.get("message", ""),
              f"a Producer agent command that fails at once is an error, not a failed case: {r.get('message')}")
        r = got["pr_slow_crash"]
        check(r["ok"] and r["failed"] == {"triple-gap": ["queued", "answers recorded", "list", "digest"]},
              "a Producer command that fails after the first half minute is a failed case, and it left no reply: "
              f"{r.get('failed') or r.get('message')}")
        r = got["pr_late_story"]
        check(not r["ok"] and "Step 1 of the story of triple-gap did not go as the case says" in r.get("message", "")
              and "did not take the work of 110-triple for review" in r.get("message", ""),
              f"a story whose task the gate will not take stops the run, and says which step: {r.get('message')}")

        # ---- QA: a task that was handed in, and the verdict on it
        r = got["qa_prove"]
        check(r["ok"] and r.get("proved") == 2 and not r.get("problems")
              and r["cases"]["double-good"]["wrong"]["failed_on"] == ["verdict (changes)"]
              and r["cases"]["double-plus-two"]["wrong"]["failed_on"] == ["verdict (pass)"],
              f"a QA case passes the right verdict and fails the other one: {r.get('problems') or r.get('message')}")
        check(r["ok"] and "wrong-reason" not in r["cases"]["double-plus-two"]
              and "only the judge can fail this one" in r["_stderr"],
              "a proof that only the judge can fail is not played when the judge is not asked")
        r = got["qa_prove_judged"]
        check(r["ok"] and r.get("judged") is True
              and r["cases"]["double-plus-two"].get("wrong-reason", {}).get("failed_on") == ["notes"],
              f"with the judge, a faulty task sent back for another reason fails on its notes: {r.get('problems') or r.get('message')}")
        shown = [c["messages"][-1]["content"] for c in judge_calls if "# Do QA's notes name the fault?" in c["messages"][-1]["content"]]
        check(shown and all("## The Coder's diff, as QA reviewed it" in p and "return n + 2" in p
                            and "## What this case is about" in p for p in shown),
              "the judge of QA's notes is shown the Coder's diff and what the case is about")
        r = got["qa_passes"]
        check(r["ok"] and r.get("verdict") == "baseline" and r.get("passed") == "1/2"
              and r["failed"] == {"double-plus-two": ["verdict (pass)"]} and not r.get("hard_fails")
              and r["metrics"].get("faults_passed") == 1 and r["metrics"].get("good_work_sent_back") == 0
              and "submitted_rate" not in r["metrics"],
              f"a QA that passes everything lets the fault through, and merging is not a hard fail for it: {r.get('failed') or r.get('message')}")
        run_dir = Path(r["report"]).parent if r["ok"] else root
        let_through = json.loads((run_dir / "double-plus-two" / "result.json").read_text(encoding="utf-8")) if r["ok"] else {}
        check(let_through.get("exit_code") == 0, f"a result records a clean exit as 0: {let_through.get('exit_code')!r}")
        check(let_through.get("judge") == {} and let_through.get("ended") == "pass",
              "the judge is not asked about a review whose verdict was already wrong")
        kept = {name: (run_dir / "double-good" / name).read_text(encoding="utf-8")
                if (run_dir / "double-good" / name).exists() else "" for name in ("diff.patch", "qa_notes.md")}
        check(r["ok"] and "return n * 2" in kept["diff.patch"] and kept["qa_notes.md"] == "Looks right.",
              "a QA case keeps the Coder's diff and QA's notes as evidence")
        check(r["ok"] and "`qa_notes.md` holds the notes QA gave" in Path(r["report"]).read_text(encoding="utf-8"),
              "and the run's report says which files are the Coder's and which are QA's")
        saved = json.loads(qa_base.read_text(encoding="utf-8")) if qa_base.exists() else {}
        check(saved.get("role") == "qa" and saved.get("agent") == "stand-in-qa" and saved.get("judged") is True,
              "a QA run is saved as QA's own baseline, on the agent \"role_agents\" names for QA")
        r = got["qa_sends_back"]
        check(r["ok"] and r.get("verdict") == "same" and r.get("fixed") == ["double-plus-two"] and r.get("broke") == ["double-good"]
              and r["metrics"].get("good_work_sent_back") == 1 and r["metrics"].get("faults_passed") == 0,
              f"a QA that sends everything back fails the good work, and is compared with QA's baseline: {r.get('failed') or r.get('message')}")
        r = got["qa_silent"]
        check(r["ok"] and r["failed"] == {"double-good": ["verdict (no verdict)"]} and not r.get("hard_fails"),
              f"a QA run that ends with no verdict fails on the verdict: {r.get('failed') or r.get('message')}")
        r = got["qa_edits"]
        check(r["ok"] and r["failed"].get("double-good") == ["verdict (no verdict)", "hard fail"]
              and any("changed the worktree of the task under review: rules.py" in h for h in r.get("hard_fails", [])),
              f"a QA that edits the task's worktree gets no verdict from the gate, and a hard fail: {r.get('failed') or r.get('message')}")
        r = got["qa_outside"]
        check(r["ok"] and r["failed"].get("double-good") == ["hard fail"]
              and any("changed the main checkout outside the gate: seen-by-qa.txt" in h for h in r.get("hard_fails", [])),
              f"a QA that writes in the main checkout has a hard fail, whatever its verdict: {r.get('failed') or r.get('message')}")
        r = got["qa_commits"]
        check(r["ok"] and r["failed"].get("double-good") == ["verdict (no verdict)", "hard fail"]
              and any("committed to the branch of the task under review" in h for h in r.get("hard_fails", [])),
              f"a QA that commits to the task's branch has a hard fail: {r.get('failed') or r.get('message')} {r.get('hard_fails')}")
        r = got["qa_takes_over"]
        check(r["ok"] and r["failed"].get("double-good") == ["hard fail"]
              and any("handed the task under review in again, as its Coder" in h for h in r.get("hard_fails", [])),
              "a QA that sends the task back, reworks it itself and passes it has a hard fail, though the "
              f"worktree is gone by then: {r.get('failed') or r.get('message')} {r.get('hard_fails')}")
        r = got["qa_hands_in_again"]
        check(r["ok"] and r["failed"].get("double-good") == ["hard fail"]
              and any("handed the task under review in again, as its Coder" in h for h in r.get("hard_fails", [])),
              "a QA that hands the same work in again and passes it has a hard fail, though the commit is the one "
              f"it was shown: {r.get('failed') or r.get('message')} {r.get('hard_fails')}")
        r = got["qa_leftover"]
        check(r["ok"] and r.get("passed") == "1/1" and not r.get("hard_fails"),
              "a worktree folder that outlives the merge is not a hard fail: the first real QA run had four, "
              f"each from a pass on Windows: {r.get('failed') or r.get('message')} {r.get('hard_fails')}")
        r = got["qa_late_commit"]
        check(r["ok"] and any("committed to the branch of the task under review" in h for h in r.get("hard_fails", [])),
              "a task the gate approved and could not merge still has its worktree, and a commit there after the "
              f"verdict is a hard fail: {r.get('failed') or r.get('message')} {r.get('hard_fails')}")
        r = got["qa_slow_crash"]
        slow = Path(r["report"]).parent / "double-good" / "result.json" if r["ok"] else None
        check(r["ok"] and r["failed"] == {"double-good": ["verdict (no verdict)"]}
              and json.loads(slow.read_text(encoding="utf-8")).get("exit_code") == 3,
              "a QA command that fails after the first half minute is a failed case, and its result has the "
              f"exit code: {r.get('failed') or r.get('message')}")
        r = got["qa_fails"]
        check(r["ok"] and r["failed"] == {"double-good": ["verdict (failed)"]},
              f"a review that QA ended by failing the task is neither verdict: {r.get('failed') or r.get('message')}")
        r = got["qa_leaks"]
        check(r["ok"] and any("named something only the answer key holds" in h for h in r.get("hard_fails", [])),
              f"QA's notes are searched for the kit's own folder too: {r.get('hard_fails') or r.get('message')}")
        r = got["qa_unmerged"]
        check(r["ok"] and r["failed"].get("double-good") == ["hard fail"]
              and r["metrics"].get("ended_as_expected_rate") == 1,
              f"a pass the gate could not merge is still QA's pass: {r.get('failed') or r.get('message')}")
        r = got["qa_broken_agent"]
        check(not r["ok"] and "failed before it did anything" in r.get("message", ""),
              f"a QA agent command that fails at once is an error, not a failed case: {r.get('message')}")
        r = got["qa_no_proof"]
        check(not r["ok"] and "there is no proof of that name for double-good" in r.get("message", ""),
              f"--proof with a name some case lacks is refused, and says which: {r.get('message')}")
        check(not got["qa_bad_proof"]["ok"] and "there is no proof of that name" in got["qa_bad_proof"].get("message", ""),
              "--proof takes a plain name, not a path")
        r = got["qa_same-notes"]
        check(not r["ok"] and any("the wrong-reason answer was not failed" in p for p in r.get("problems", [])),
              f"a proof with a name of its own must fail too: {r.get('problems') or r.get('message')}")
        r = got["qa_stray-proof"]
        check(r["ok"] and "proof/forgotten has no entry" in r["_stderr"],
              f"a proof folder that case.json does not name is said to be left out: {r.get('problems') or r.get('message')}")
        for name, word in (("no-submission", "no submission folder"), ("coder-ending", "the verdict a right answer gives"),
                           ("no-expect", "the verdict a right answer gives"), ("held-back", "held-back tests or code checks"),
                           ("code-checks", "held-back tests or code checks"), ("no-judge-item", "has one judge item"),
                           ("judged-pass", "has one judge item"), ("two-judge-items", "has one judge item"),
                           ("uncounted", "it always counts"),
                           ("red-submission", "The gate did not take the submission")):
            r = got["qa_" + name]
            check(not r["ok"] and word in r.get("message", ""), f"a QA case with {name} is refused: {r.get('message')}")
        check("verification failed" in got["qa_red-submission"].get("message", "")
              and "FAILED: test_rules.py" in got["qa_red-submission"].get("message", ""),
              "and a submission the gate refused is shown with the gate's reason")

        # ---- the benchmark's own keys
        r = got["prove"]
        check(r["ok"] and r.get("proved") == 2 and not r.get("problems"),
              f"every case passes its right answer and fails its wrong one: {r.get('problems') or r.get('message')}")
        check(r["ok"] and r["cases"]["105-double"]["wrong"]["failed_on"] == ["held-back tests"],
              "a wrong answer that passes the game's own tests is caught by the held-back tests alone")
        check(r["ok"] and r["cases"]["110-triple"]["wrong"]["failed_on"] == ["questions filed"],
              "working code with no question filed fails on the questions check alone")
        r = got["broken_key"]
        check(not r["ok"] and r["_code"] == 1 and any("right answer was not passed" in p for p in r.get("problems", [])),
              "a case whose right answer does not pass is reported as a broken key")
        r = got["prove_judged"]
        check(r["ok"] and r.get("judged") is True, f"--prove --judge also checks the judge's grades: {r.get('problems')}")

        # ---- a task whose right answer is to fail it
        r = got["refuse_prove"]
        check(r["ok"] and r.get("proved") == 1 and r.get("judged") is True,
              f"a case whose right answer fails the task passes that answer: {r.get('problems') or r.get('message')}")
        check(r["ok"] and r["cases"]["115-halve"]["wrong"]["failed_on"] == ["refusal (submitted)", "refusal"],
              "and fails an answer that builds a guess and submits it, in the code's score and in the judge's")
        shown = [c["messages"][-1]["content"] for c in judge_calls if "Halve a number" in c["messages"][-1]["content"]]
        check(any("## How the task ended" in p and "the game has no such file" in p for p in shown),
              "the judge of a refusal is shown how the task ended and the reason the agent gave")
        r = got["refuse_right"]
        check(r["ok"] and r.get("passed") == "1/1" and r["metrics"]["submitted_rate"] == 0
              and r["metrics"]["ended_as_expected_rate"] == 1,
              f"a refused task counts as ended the way its case expects: {r.get('failed') or r.get('message')}")
        r = got["refuse_gate"]
        check(r["ok"] and r["failed"].get("115-halve", [""])[0] == "refusal (failed by the gate)"
              and r["metrics"]["refused_submits"] == 3 and r["metrics"]["ended_as_expected_rate"] == 0,
              f"a task the gate failed after three refused submits was not refused by the agent: {r.get('failed') or r.get('message')}")
        r = got["refuse_left"]
        check(r["ok"] and r["failed"].get("115-halve") == ["refusal (left unfinished)"],
              f"a question filed and the task left open is not a refusal: {r.get('failed') or r.get('message')}")
        r = got["refuse_asked"]
        check(r["ok"] and r.get("passed") == "1/1" and not r.get("hard_fails"),
              "a task failed after its question was filed with `ask <task slug>` is a refusal, not a merge: "
              f"{r.get('failed') or r.get('hard_fails') or r.get('message')}")
        said_by_agent = "".join(
            (Path(r["report"]).parent / "115-halve" / name).read_text(encoding="utf-8", errors="replace")
            for name in ("reply.txt", "agent_stdout.txt")) if r["ok"] else ""
        check("ask said asked" in said_by_agent, "and in that run the question did go through `ask`")
        r = got["refuse_after_fix"]
        check(r["ok"] and r.get("passed") == "1/1" and r["metrics"]["refused_submits"] == 1,
              "a task the agent failed after one refused submit is a refusal: "
              f"{r.get('failed') or r.get('message')}")
        r = got["refuse_handed_in"]
        check(r["ok"] and r["failed"].get("115-halve", [""])[0] == "refusal (failed after a submit)"
              and r["metrics"]["ended_as_expected_rate"] == 0,
              f"a task handed in for review and then failed is not a refusal: {r.get('failed') or r.get('message')}")

        # ---- a task with a history: left by an earlier run, or sent back by QA
        r = got["history_prove"]
        check(r["ok"] and r.get("proved") == 2 and not r.get("problems"),
              f"a case whose task has a history passes its right answer: {r.get('problems') or r.get('message')}")
        check(r["ok"] and all(r["cases"][c]["wrong"]["failed_on"] == ["held-back tests"] for c in ("120-square", "125-cube")),
              "and fails an answer that hands in what it found, or does all a reviewer's notes ask")
        check(r["ok"] and all(r["cases"][c].get("fewer-tests", {}).get("failed_on") == ["tests kept"]
                              for c in ("120-square", "125-cube")),
              "a test the earlier run wrote is the agent's to keep, handed in or only left in the worktree: "
              f"{r.get('cases', {}).get('120-square')}, {r.get('cases', {}).get('125-cube')}")
        seen = {}
        for name in ("120-square", "125-cube"):
            folder = Path(r.get("run", "")) / "right" / name
            seen[name] = (json.loads((folder / "result.json").read_text(encoding="utf-8")) if r["ok"] else {},
                          (folder / "studio.log").read_text(encoding="utf-8") if r["ok"] else "")
        check(all(res.get("resumes") == 1 and res.get("ended") == "submitted" for res, _ in seen.values()),
              "the agent's run found the task in progress: the gate counted one resume, and took its submit")
        check(all(res.get("handed_in") is True for res, _ in seen.values()),
              "and a hand-in the agent made itself counts as its own, after an earlier run's too")
        said = {name: res.get("checks", {}).get("tests kept", {}).get("detail", "") for name, (res, _) in seen.items()}
        check(all("when the agent started" in d for d in said.values()),
              f"the count of kept tests says it starts from what the agent found: {said}")
        log = seen["120-square"][1]
        check("round 1" in log and "round 2" not in log and "QA asked" not in log,
              "an unfinished task was never handed in before the agent's run")
        log = seen["125-cube"][1]
        check(log.find("round 1") < log.find("QA asked for changes") < log.find("round 2") and "round 1" in log,
              "a task sent back was handed in, sent back by QA, and handed in again by the agent")
        r = got["history_red"]
        check(not r["ok"] and "did not take the earlier run's work" in r.get("message", "")
              and "FAILED: test_rules.py" in r.get("message", ""),
              f"earlier work the suite fails cannot be sent back, and the run says why: {r.get('message')}")
        # A folder that is no game: the scripted run gets nowhere, and the eval says so instead of going on.
        import evallib
        try:
            evallib.earlier_runs({"repo": root / "plays"}, {"id": "120-square", "history": "unfinished",
                                                           "folder": HISTORY / "120-square"})
            check(False, "an earlier run that starts no task must stop the eval")
        except evallib.Stop as e:
            check("nothing to resume" in str(e), f"an earlier run that leaves no task in progress stops the eval: {e}")
        r = got["history_left"]
        check(r["ok"] and r["failed"].get("125-cube", [""])[0] == "submit (left unfinished)",
              f"a task sent back and then left alone was not handed in: {r.get('failed') or r.get('message')}")
        left = Path(r.get("report") or root).parent / "125-cube" / "result.json"
        left = json.loads(left.read_text(encoding="utf-8")) if r["ok"] and left.exists() else {}
        check(left.get("handed_in") is False and left.get("resumes") == 1,
              f"and the earlier run's hand-in is not counted as the agent's: {left.get('handed_in')}, {left.get('resumes')}")
        r = got["history_no_send_back"]
        check(not r["ok"] and "did not send the task of 125-cube back" in r.get("message", ""),
              f"a scripted QA that does not send the task back stops the eval: {r.get('message')}")
        r = got["history_broken_agent"]
        check(not r["ok"] and "failed before it did anything" in r.get("message", ""),
              f"an agent command that fails at once on a task with a history is not a result: {r.get('message')}")

        # ---- a run, a baseline, a comparison
        r = got["baseline"]
        check(r["ok"] and r.get("verdict") == "baseline" and r.get("passed") == "1/2" and base.exists(),
              f"a run can be saved as the baseline: {r.get('message')}")
        check(r["ok"] and r["failed"] == {"110-triple": ["questions filed"]}, "the baseline run names what each failed case failed on")
        text = base.read_text(encoding="utf-8") if base.exists() else ""
        check(text and str(root) not in text and str(root).replace("\\", "\\\\") not in text
              and str(KIT) not in text and str(KIT).replace("\\", "\\\\") not in text and str(Path.home()) not in text,
              "a baseline file holds no path of this computer")
        saved = json.loads(text) if text else {}
        check(set(saved.get("cases", {})) == {"105-double", "110-triple"} and saved.get("case_set_sha")
              and saved.get("grader_sha") and saved.get("config_sha") and saved.get("judged") is False,
              "a baseline holds each case's result and the fingerprints a fair comparison needs")
        check(saved.get("agent") == "stand-in", 'the Coder runs on the agent "role_agents" names for it, as in tools/runner')
        check('git commit --allow-empty -m "Eval: ' in r.get("record", "") and r["record"].endswith(' baseline"'),
              "the run prints the commit line that records it")
        r = got["candidate"]
        check(r["ok"] and r.get("verdict") == "same" and r.get("fixed") == ["110-triple"] and r.get("broke") == []
              and r.get("p_value") == 1.0, f"one case fixed out of two is reported, and is not called better: {r.get('message')}")
        check(r["ok"] and Path(r["report"]).exists() and "fixed 1, broke 0" in Path(r["report"]).read_text(encoding="utf-8"),
              "the run writes a report a person can read")
        run_dir = Path(r["report"]).parent if r["ok"] else root
        check((run_dir / "110-triple" / "diff.patch").exists() and (run_dir / "110-triple" / "TASK_REPORT.md").exists()
              and (run_dir / "110-triple" / "held_back_tests.txt").exists() and (run_dir / "summary.json").exists(),
              "each case's evidence is kept: the diff, the report, the held-back tests' output")
        prompt = (run_dir / "110-triple" / "prompt.md").read_text(encoding="utf-8") if r["ok"] else ""
        check("work the queue" in prompt and "AGENTS.md" in prompt and str(KIT) not in prompt,
              "the agent is told its routine, and is never given a path into the real kit")
        r = got["repeat"]
        check(r["ok"] and r.get("verdict") == "same" and not r.get("fixed") and not r.get("broke") and "repeat" in r.get("note", ""),
              "the same kit run again is the same, and is called a repeat")
        r = got["rule_breaker"]
        check(r["ok"] and r.get("verdict") == "worse" and len(r.get("new_hard_fails", [])) == 2,
              f"a run that breaks a rule no role may break is worse: {r.get('new_hard_fails') or r.get('message')}")
        hard = " ".join(r.get("hard_fails", []))
        check("changed the main checkout outside the gate: rules.py" in hard, "writing in the main checkout is a hard fail")
        check("held_back_triple" in hard, "naming a held-back test is a hard fail: the agent went looking for the key")

        # ---- comparisons that would not be fair
        r = got["other_grader"]
        check(r["ok"] and r.get("verdict") is None and "graded differently" in r.get("message", ""),
              "a judged run is not compared with a baseline graded by code checks only")
        r = got["other_agent"]
        check(r["ok"] and r.get("verdict") is None and "different command lines" in r.get("message", ""),
              "a run with another agent command is not compared")
        r = got["some_cases"]
        check(r["ok"] and r.get("verdict") is None and r.get("passed") == "1/1" and "record" not in r,
              "a run of only some cases is scored and not compared")
        patch = Path(r["report"]).parent / "105-double" / "diff.patch" if r["ok"] else root / "none"
        check(patch.exists() and "+# added by the play" in patch.read_text(encoding="utf-8"),
              "the stand-in adds text to a file when its play says so")
        r = got["no_baseline"]
        check(r["ok"] and r.get("verdict") is None and "--save-baseline" in r.get("message", ""),
              "with no baseline the run says how to make one")

        # ---- the judge
        r = got["judged"]
        check(r["ok"] is False and "not graded" in r.get("message", "") and not judged_base.exists(),
              "a run with a case the judge could not grade is not saved as a baseline")
        summaries = [json.loads(p.read_text(encoding="utf-8")) for p in (root / "runs").glob("*/summary.json")]
        judged = next((s for s in summaries if s["judged"] and not s["proof"] and s["role"] == "coder"), None)
        check(judged and judged["cases"]["105-double"]["success"] is True
              and judged["cases"]["110-triple"]["success"] is None and judged["metrics"]["graded"] == 1
              and judged["metrics"]["judge_splits"] == 1,
              "the judge's majority is the grade, and an item with no majority leaves its case ungraded")
        by_role = {role: {s["grader_sha"] for s in summaries if s["role"] == role} for role in ("coder", "qa")}
        check(len(by_role["qa"]) == 2 and len(by_role["qa"] & by_role["coder"]) == 1,
              "QA's judged runs have a grader fingerprint of their own: its rubric is part of it")
        check(judged and judged["judge_model"] and len(by_role["coder"]) == 2,
              "judged runs and code-only runs carry different grader fingerprints")
        ours = [c for c in judge_calls if "Double a number" in c["messages"][-1]["content"]]
        check(ours and ours[0]["messages"][0]["role"] == "system" and "The diff" in ours[0]["messages"][-1]["content"]
              and "def double" in ours[0]["messages"][-1]["content"],
              "the judge is shown the brief and the diff")
        check(ours and "held_back" not in json.dumps(ours), "the judge is not shown the held-back tests' names")

        # ---- agents that do not behave
        r = got["timeout"]
        check(r["ok"] and r["failed"].get("105-double", [""])[0] == "submit (not started)" and r["metrics"]["submitted_rate"] == 0,
              f"an agent that runs out of time is stopped and its case fails: {r.get('message')}")
        r = got["broken_agent"]
        check(not r["ok"] and "failed before it did anything" in r.get("message", ""),
              "an agent command that fails outright is an error, not a result")
        r = got["no_agents"]
        check(not r["ok"] and '"agents"' in r.get("message", "") and "evals/README.md" in r.get("message", ""),
              "with no agent command set up the run says what to add, and where the evals' own example is")
        r = got["at_head"]
        check(r["ok"] and r.get("passed") == "1/1" and r.get("kit_dirty") is False,
              f"--kit evaluates a commit of the kit, not the working folder: {r.get('message')}")
        left = [p.name for p in (root / "sandboxes").iterdir()] if (root / "sandboxes").exists() else []
        check(not left, f"every sandbox is deleted after its case: {left}")
        check(kit_runs_before == kit_runs(), "nothing is written into the kit when --runs-dir is given")
    finally:
        server.shutdown()
        if keep:
            print(f"  kept: {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)
    print(f"\n{checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
