#!/usr/bin/env python3
"""Evaluate one role of the kit on a frozen benchmark: better, same or worse.

    py -3 evals\\run_eval.py coder
        Run the Coder, as this folder's kit makes it, on every case of the
        benchmark, score it, and compare it with the saved baseline.

    py -3 evals\\run_eval.py coder --kit main --save-baseline
        Make the baseline: the same run on an older commit of the kit (any git
        ref), kept as evals/baselines/<benchmark>-<role>-<provider>.json.

    py -3 evals\\run_eval.py coder --prove
        Check the benchmark itself, with no model: every case is played by a
        stand-in agent, once with a right answer and once with each wrong
        one it has, and each must be graded the way the case says.

    py -3 evals\\run_eval.py qa
        The same for QA. Each of its cases starts with a task a scripted Coder
        has handed in, and is graded on the verdict QA gives.

    py -3 evals\\run_eval.py producer
        The same for the Producer. Each of its cases starts with a game where
        a task has just merged, and is graded on the briefs it queues and the
        questions it puts to the designer.

Options:
    --bench <name>     which benchmark (default: evals.json, "default_bench")
    --cases a,b        only these cases (such a run cannot be compared or saved)
    --kit <git ref>    evaluate that commit of the kit, not the working folder
    --agent <name>     which entry of "agents" in kit.local.json runs the role
                       (default: the one "role_agents" or "agent" names there)
    --repeats <n>      run every case n times; a case's result is the majority
    --no-judge         code checks only; compares only with a baseline made the same way
    --baseline <file>  compare with this baseline file
    --save-baseline    keep this run as the baseline (it is then not compared)
    --proof <name>, --judge
                       one part of --prove: right, wrong, or another proof the
                       cases have; --judge also asks the real judge
    --keep             leave each case's sandbox folder in place and print it
    --work-dir <dir>   where sandboxes are made (default: the temp folder)
    --runs-dir <dir>   where a run's evidence is written (default: evals/runs)
    --settings <file>  use this file in place of evals/evals.json

--bench also takes the folder of a benchmark kept somewhere else.

What a run does for each case: copies the kit (without evals/) into a fresh
sandbox, makes the benchmark's game there from the kit's own engine template, queues
the case's brief through the gate, renders the role with render_roles.py,
starts the agent command once, then scores what it left. Nothing outside the
sandbox and evals/runs/ is written. See evals/README.md.

Prints one JSON object. Exit code 0 = done, 1 = refused or failed.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge  # noqa: E402
from evallib import (BASELINES, EVALS, RUNS, Stop, agent_spec, build_case, build_command,  # noqa: E402
                     case_set_sha, clean_up, collect, command_values, config_fingerprint, copy_kit, kit_commit,
                     kit_models, leak, never_began,
                     load_bench, load_cases, new_sandbox, now, pick_routine, prompt_for, read_json, read_text,
                     render_role, run_agent, say, settings, sha, write_json)
from scoring import (SCORING_VERSION, code_checks, compare, found_counts, keep_log, run_hidden, save_artifacts,  # noqa: E402
                     score_case, summarise)

STAND_IN = [sys.executable, str(EVALS / "agents" / "stand_in.py"), "{role}"]


def run_one(ctx, case, rep):
    """One case, once: sandbox, agent, score. Returns the case's result."""
    bench, role = ctx["bench"], ctx["role"]
    tag = case["id"] + (f".r{rep}" if ctx["repeats"] > 1 else "")
    folder = ctx["run_dir"] / tag
    sandbox = new_sandbox(ctx["work_dir"])
    try:
        kit = copy_kit(ctx["ref"], sandbox / "kit", ctx["provider"], ctx["overrides"])
        game = build_case(kit, bench, case, sandbox)
        game["kept"] = found_counts(case, game)
        rendered = render_role(kit, bench, role, game, sandbox)
        spec, ws = rendered["spec"], rendered["workspace"]
        routine = pick_routine(spec, case.get("routine", ""))
        prompt = prompt_for(spec, ws, routine)
        values = command_values(rendered, game, kit, bench, ctx["agent"], prompt)
        model = values["model"]
        fingerprint, parts = config_fingerprint(rendered, routine, model, sandbox, kit)
        ctx["config"].setdefault(fingerprint, dict(parts, effort=spec.get("effort") or ""))
        argv, how = build_command(ctx["agent_name"], ctx["agent"], values)
        # The copy's settings, never this computer's. Both names, as in evallib.kit_env.
        extra = {name: str(kit / "kit.local.json") for name in ("STUDIO_KIT_CONFIG", "STUDIOKIT_CONFIG")}
        if ctx["proof"]:
            extra["STUDIO_STAND_IN_PLAY"] = str(case["folder"] / "proof" / ctx["proof"])
        minutes = float(case.get("timeout_minutes") or ctx["agent"].get("timeout_minutes")
                        or ctx["settings"].get("case_timeout_minutes", 45))
        say(f"  {tag}: the agent is working (up to {minutes:g} min)...")
        ran = run_agent(argv, how, prompt, ws, game["repo"], minutes, extra)
        got = collect(game, case)
        if case.get("plan"):
            got["reply"] = ran["reply"]  # the digest is part of what a planning role leaves
        if never_began(case, got, ran):
            raise Stop(f"The agent command failed before it did anything (exit {ran['exit_code']}), so this is "
                       f"not a result: {(ran['stderr'] or ran['stdout']).strip()[-500:]}")
        got["hard_fails"] += leak([ran["reply"], ran["stdout"], got["diff"], got["report"], got["questions"],
                                   got.get("notes")], case)
        checks = code_checks(case, got, game)
        hidden = run_hidden(bench, case, got["worktree"], sys.executable)
        judged = {}
        # A review with the wrong verdict has failed already, and has no notes worth a judge's time.
        if ctx["use_judge"] and not (case.get("review") and got["ended"] != case["expect"]):
            brief = read_text(case["folder"] / case["brief"]) if case.get("brief") else ""
            for item in case.get("judge") or []:
                judged[item["id"]] = judge.grade(item, ctx["js"], brief, got, hidden, folder / "judge")
        success, failed_on = score_case(got, hidden, checks, judged, case["expect"])
        save_artifacts(folder, ran, got, hidden, prompt)
        keep_log(game["repo"], folder)
        result = {"case": case["id"], "repeat": rep, "success": success, "failed_on": failed_on,
                  "expect": case["expect"], "ended": got["ended"], "failed_by": got["failed_by"],
                  "handed_in": got["handed_in"],
                  "fail_reason": got["fail_reason"], "timed_out": ran["timed_out"], "exit_code": ran["exit_code"],
                  "hidden": {"ran": hidden["ran"], "passed": hidden["passed"]}, "checks": checks, "judge": judged,
                  "hard_fails": got["hard_fails"], "seconds": ran["seconds"], "cost_usd": ran["cost_usd"],
                  "verify_failures": got["verify_failures"], "resumes": got["resumes"], "changed": got["changed"],
                  "model": model, "config_sha": fingerprint, "reply": ran["reply"][:600]}
        if case.get("plan"):
            result["plan"] = {k: sorted(got["plan"][k]) for k in ("queued", "backlog", "asked", "retried", "recorded")}
            result["story"] = game["story"]
        write_json(folder / "result.json", result)
        mark = {True: "passed", False: "FAILED on " + ", ".join(failed_on), None: "not graded"}[success]
        say(f"  {tag}: {mark} ({ran['seconds']:.0f}s)")
        return result
    finally:
        if ctx["keep"]:
            say(f"  {tag}: sandbox kept at {sandbox}")
        elif not clean_up(sandbox, sandbox / "coding.lock"):
            say(f"  {tag}: could not delete the sandbox {sandbox}; delete it by hand.")


def run_all(ctx):
    """Every case, every repeat. Returns the run's summary (also written to disk)."""
    results = [run_one(ctx, case, rep) for case in ctx["cases"] for rep in range(1, ctx["repeats"] + 1)]
    per, metrics, hard = summarise(results)
    configs = ctx["config"]
    config_sha = next(iter(configs)) if len(configs) == 1 else sha(*sorted(configs))
    first = next(iter(configs.values()))
    summary = {
        "run_id": ctx["run_dir"].name, "at": now(), "role": ctx["role"], "bench": ctx["bench"]["folder"].name,
        "kit_commit": ctx["commit"], "kit_dirty": ctx["dirty"], "provider": ctx["provider"],
        "model": first["model"], "effort": first["effort"], "agent": ctx["agent_name"], "agent_sha": ctx["agent_sha"],
        "config_sha": config_sha, "config": first, "case_set_sha": ctx["case_set_sha"],
        "grader_sha": ctx["grader_sha"], "judged": ctx["use_judge"],
        "judge_model": ctx["js"]["model"] if ctx["use_judge"] else None, "repeats": ctx["repeats"],
        "proof": ctx["proof"] or None, "cases": per, "metrics": metrics, "hard_fails": hard,
    }
    write_json(ctx["run_dir"] / "summary.json", summary)
    return summary


def baseline_path(ctx):
    return BASELINES / f"{ctx['bench']['folder'].name}-{ctx['role']}-{ctx['provider']}.json"


def record_line(summary, outcome):
    commit = "<the commit>" if summary["kit_dirty"] else summary["kit_commit"]
    return f'git commit --allow-empty -m "Eval: {commit} {summary["role"]} {summary["run_id"]} {outcome}"'


def write_report(ctx, summary, result, outcome):
    m = summary["metrics"]
    lines = [f"# {summary['run_id']}: **{outcome}**", "",
             f"{summary['role']} on `{summary['bench']}`, kit `{summary['kit_commit']}`"
             + (" with uncommitted changes" if summary["kit_dirty"] else "")
             + f", model `{summary['model']}`, effort {summary['effort'] or 'not set'}, agent `{summary['agent']}`.",
             f"Graded by code checks{' and the judge (`' + summary['judge_model'] + '`)' if summary['judged'] else ' only'}.",
             ""]
    if result:
        b = result["base"]
        lines += [f"Compared with the baseline `{b['run_id']}` (kit `{b['kit_commit']}`, model `{b['model']}`): "
                  f"{result['cases_compared']} cases, fixed {len(result['fixed'])}, broke {len(result['broke'])}; "
                  f"exact McNemar p = {result['p_value']:.3f} (a change counts below {result['alpha']}).", "",
                  f"- Fixed: {', '.join(result['fixed']) or 'none'}", f"- Broke: {', '.join(result['broke']) or 'none'}"]
        if result["new_hard_fails"]:
            lines.append("- New hard fails: " + "; ".join(result["new_hard_fails"]))
        if result["left_out"]:
            lines.append("- Left out (not graded in one of the runs): " + ", ".join(result["left_out"]))
        if result["cost"]:
            c = result["cost"]
            lines.append(f"- Agent cost on the {c['cases']} cases both costed: ${c['base_usd']} to ${c['cand_usd']} (x{c['ratio']})")
        t = result["time"]
        lines.append(f"- Agent time: {t['base_seconds']}s to {t['cand_seconds']}s" + (f" (x{t['ratio']})" if t["ratio"] else ""))
        if result["same_config"]:
            lines.append("- The role's rules, skills, model and effort are the same as the baseline's: "
                         "this is a repeat, and any difference is run-to-run noise.")
        lines.append("")
    lines += ["| measure | value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in m.items()]
    lines += ["", "| case | result | runs | failed on | seconds | cost |", "|---|---|---|---|---|---|"]
    word = {True: "ok", False: "FAILED", None: "not graded"}
    for cid, c in summary["cases"].items():
        runs = " ".join({True: "ok", False: "x", None: "-"}[r] for r in c["runs"])
        lines.append(f"| {cid} | {word[c['success']]} | {runs} | {', '.join(c['failed_on']) or ''} | {c['seconds']} | "
                     f"{'' if c['cost_usd'] is None else '$' + format(c['cost_usd'], '.2f')} |")
    if summary["hard_fails"]:
        lines += ["", "Hard fails:"] + [f"- {h}" for h in summary["hard_fails"]]
    lines += ["", "Each case's folder beside this file holds what the agent was told (`prompt.md`), its reply, "
              "its change (`diff.patch`), its report, the held-back tests' output and, when judged, every "
              "sample the judge gave with its reason (`judge/`). For a QA case the change and the report are "
              "the Coder's, as QA was shown them, and `qa_notes.md` holds the notes QA gave with its verdict. "
              "For a Producer case there is no change and no report: `queued/`, `backlog/`, `asked/` and "
              "`recorded/` hold what it left, and `found.md` what it had in front of it."]
    path = ctx["run_dir"] / "report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def evaluate(ctx, a):
    summary = run_all(ctx)
    failed = {c: v["failed_on"] for c, v in summary["cases"].items() if v["success"] is not True}
    out = {"ok": True, "run": summary["run_id"], "kit_commit": summary["kit_commit"], "kit_dirty": summary["kit_dirty"],
           "model": summary["model"], "passed": f"{summary['metrics']['passed']}/{summary['metrics']['graded']}",
           "failed": failed, "hard_fails": summary["hard_fails"], "metrics": summary["metrics"]}
    result, comparable = None, not ctx["proof"] and not a.cases
    base_file = Path(a.baseline) if a.baseline else baseline_path(ctx)
    if a.save_baseline:
        if not comparable:
            raise Stop("A proof run or a run of only some cases cannot be the baseline.")
        if any(v["success"] is None for v in summary["cases"].values()):
            raise Stop("Some cases were not graded (the judge gave no majority), so this run was not saved as the "
                       "baseline. Read those cases under " + str(ctx["run_dir"]) + " and run again.")
        keep = {k: summary[k] for k in ("run_id", "at", "role", "bench", "kit_commit", "kit_dirty", "provider", "model",
                                        "effort", "agent", "agent_sha", "config_sha", "case_set_sha", "grader_sha",
                                        "judged", "judge_model", "repeats", "metrics", "hard_fails")}
        keep["cases"] = {c: {k: v[k] for k in ("success", "runs", "failed_on", "seconds", "cost_usd")}
                         for c, v in summary["cases"].items()}
        write_json(base_file, keep)
        outcome = "baseline"
        out.update(verdict="baseline", baseline=str(base_file),
                   message="Saved as the baseline. Later runs of this role are compared with it.")
    elif not comparable:
        outcome = "not compared"
        out.update(verdict=None, message="A proof run or a run of only some cases is not compared with a baseline.")
    elif not base_file.exists():
        outcome = "no baseline"
        out.update(verdict=None, message=f"There is no baseline to compare with ({base_file.name}). Make one from the "
                   "commit you are comparing against, for example: py -3 evals\\run_eval.py "
                   f"{ctx['role']} --kit main --save-baseline")
    else:
        try:
            result = compare(read_json(base_file, {}), summary)
        except Stop as e:  # the run itself is good and is kept; only the comparison is refused
            out.update(verdict=None, message=str(e))
            out["report"] = str(write_report(ctx, summary, None, "not compared"))
            return out
        outcome = result["verdict"]
        write_json(ctx["run_dir"] / "compare.json", result)
        out.update(verdict=outcome, compared_to=result["base"], p_value=result["p_value"], fixed=result["fixed"],
                   broke=result["broke"], new_hard_fails=result["new_hard_fails"], cost=result["cost"],
                   time=result["time"])
        if result["same_config"]:
            out["note"] = ("Same rules, skills, model and effort as the baseline: a repeat. Any difference is "
                           "run-to-run noise.")
    out["report"] = str(write_report(ctx, summary, result, outcome))
    if outcome in ("baseline", "better", "same", "worse"):
        out["record"] = record_line(summary, outcome)
        if summary["kit_dirty"]:
            out["record_note"] = "The kit has uncommitted changes. Commit them first, then record with that commit's hash."
    return out


def prove(ctx):
    """Play every case with its right answer and each wrong one and check each
    is graded the way the case says. This tests the answer keys, not an agent.

    Every case has a `right` and a `wrong` proof. A case may name more wrong
    ones under "proof" in case.json. One with "needs_judge" fails only on what
    the judge grades, so it is played only when the judge is asked."""
    problems, table = [], {}
    more = sorted({n for c in ctx["cases"] for n in c.get("proof") or {}} - {"right", "wrong"})
    for case in ctx["cases"]:  # a folder case.json does not name is a play for --proof, and is not checked here
        proofs = case["folder"] / "proof"
        for extra in sorted(p.name for p in proofs.iterdir() if p.is_dir()) if proofs.is_dir() else []:
            if extra not in (case.get("proof") or {}):
                say(f'{case["id"]}: proof/{extra} has no entry under "proof" in case.json, so it is not played '
                    f"here. Play it with --proof {extra}.")
    for which in ["right", "wrong"] + more:
        sub = dict(ctx, proof=which, run_dir=ctx["run_dir"] / which, config={})
        say(f"Playing the {which} answers:")
        for case in ctx["cases"]:
            want = (case.get("proof") or {}).get(which)
            if want is None and which in more:
                continue
            if want is None or not (case["folder"] / "proof" / which).is_dir():
                problems.append(f"{case['id']}: no {which} proof (case.json \"proof\" and the proof/{which} folder)")
                continue
            if want.get("needs_judge") and not ctx["use_judge"]:
                say(f"  {case['id']}: only the judge can fail this one, and it was not asked (--judge). Not played.")
                continue
            r = run_one(sub, case, 1)
            table.setdefault(case["id"], {})[which] = {"success": r["success"], "failed_on": r["failed_on"]}
            if which == "right" and r["success"] is not True:
                problems.append(f"{case['id']}: the right answer was not passed (failed on: {', '.join(r['failed_on'])})")
            if which != "right":
                if r["success"] is not False:
                    problems.append(f"{case['id']}: the {which} answer was not failed")
                missing = [w for w in want.get("fails_on") or []
                           if not any(f == w or f.startswith(w + " ") for f in r["failed_on"])]
                rule = want.get("hard_fail")  # which hard fail, when a play can trip more than one
                if rule and not any(rule in h for h in r["hard_fails"]):
                    problems.append(f"{case['id']}: the {which} answer should have the hard fail \"{rule}\"; "
                                    f"it had {'; '.join(r['hard_fails']) or 'none'}")
                if missing:
                    problems.append(f"{case['id']}: the {which} answer should fail on {', '.join(missing)}; "
                                    f"it failed on {', '.join(r['failed_on']) or 'nothing'}")
            for item, grade in (want.get("judge") or {}).items() if ctx["use_judge"] else []:
                got = (r["judge"].get(item) or {}).get("grade")
                if got != grade:
                    problems.append(f"{case['id']} ({which}): the judge graded {item} as {got!r}, the proof says {grade!r}")
    return {"ok": not problems, "proved": len(table), "judged": ctx["use_judge"], "cases": table,
            "problems": problems, "run": str(ctx["run_dir"]),
            "message": ("Every case passes its right answer and fails each wrong one." if not problems
                        else "The benchmark's keys do not hold. Fix the cases listed under problems.")}


def main():
    ap = argparse.ArgumentParser(description="Evaluate one role of the kit on a frozen benchmark.")
    ap.add_argument("role")
    ap.add_argument("--bench", default="")
    ap.add_argument("--cases", default="")
    ap.add_argument("--kit", default="", help="a git ref of the kit to evaluate (default: the working folder)")
    ap.add_argument("--agent", default="")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--judge", action="store_true", help="with --prove or --proof: also ask the real judge")
    ap.add_argument("--baseline", default="")
    ap.add_argument("--save-baseline", action="store_true")
    ap.add_argument("--proof", default="", help="play this proof of every case: right, wrong, or another one they have")
    ap.add_argument("--prove", action="store_true")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--work-dir", default="")
    ap.add_argument("--runs-dir", default="")
    ap.add_argument("--settings", default="")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        s = settings(a.settings)
        bench = load_bench(a.bench or s.get("default_bench", ""))
        cases = load_cases(bench, a.role, [c for c in a.cases.split(",") if c])
        if a.proof:
            lacking = ([c["id"] for c in cases if not (c["folder"] / "proof" / a.proof).is_dir()]
                       if re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.proof) else [c["id"] for c in cases])
            if lacking:
                raise Stop(f'--proof {a.proof}: there is no proof of that name for {", ".join(lacking)}. Every case '
                           "has right and wrong. Use --cases for a proof only some cases have.")
        provider, tiers, overrides = kit_models()
        commit, dirty = kit_commit(a.kit)
        stand_in = bool(a.proof or a.prove)
        if stand_in:
            agent_name, agent = "stand-in", {"command": STAND_IN, "models": {}, "timeout_minutes": 15}
        else:
            agent_name, agent = agent_spec(a.role, a.agent)
        use_judge = (a.judge if stand_in else not a.no_judge) and any(c.get("judge") for c in cases)
        js = judge.load(s, tiers) if use_judge else None
        rubrics = {i["rubric"] for c in cases for i in c.get("judge") or []}
        stamp = datetime.now().strftime("%Y-%m-%d")
        name = f"{stamp}-{'prove' if a.prove else 'proof-' + a.proof if a.proof else a.role}-{commit}" + ("-dirty" if dirty else "")
        runs = Path(a.runs_dir) if a.runs_dir else RUNS
        runs.mkdir(parents=True, exist_ok=True)
        run_dir, n = runs / name, 1
        while True:  # two runs started together must not share a folder
            try:
                run_dir.mkdir()
                break
            except FileExistsError:
                n += 1
                run_dir = runs / f"{name}-{n}"
        ctx = {"role": a.role, "bench": bench, "cases": cases, "settings": s, "provider": provider,
               "overrides": overrides, "ref": a.kit, "commit": commit, "dirty": dirty, "agent_name": agent_name,
               "agent": agent, "agent_sha": sha(json.dumps(agent["command"])), "proof": a.proof,
               "use_judge": use_judge, "js": js, "repeats": max(1, a.repeats), "keep": a.keep,
               "work_dir": a.work_dir, "run_dir": run_dir, "config": {},
               "case_set_sha": case_set_sha(bench, cases),
               "grader_sha": sha(SCORING_VERSION, judge.judge_sha(js, rubrics) if use_judge else "no judge")}
        say(f"{run_dir.name}: {a.role} on {bench['folder'].name}, {len(cases)} case(s), kit {commit}"
            + (" with uncommitted changes" if dirty else "") + f", agent {agent_name}"
            + (f", judge {js['model']}" if use_judge else ", no judge"))
        out = prove(ctx) if a.prove else evaluate(ctx, a)
    except Stop as e:
        print(json.dumps({"ok": False, "message": str(e)}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
