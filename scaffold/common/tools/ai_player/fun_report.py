"""Render the --ai-feedback fun results of a playtest batch as markdown.

    py -3 -I tools/ai_player/fun_report.py <playtest out dir> [--out fun_feedback.md]

Reads every run_<seed>.json in the folder and writes fun_feedback.md (by
default into the same folder): each run's outcome, the model's end-of-run
debrief (overall, fun / flat moments, meaningful vs. automatic choices, ranked
suggestions) and the fun notes it left on individual decisions.

When there is no run record (the run was killed before it finished), it falls
back to ai_work/progress.json, the AI player's after-every-decision save.

A run record gives `outcome` and an optional `ended_at` string, and each fun
note a `where` string. The record shape is in docs/playtest_hooks.md.
"""
import argparse
import json
import pathlib
import sys


def _list(title, items):
    if not items:
        return []
    return [f"### {title}", ""] + [f"- {x}" for x in items] + [""]


def render_run(path, rec):
    ai = rec.get("ai", {})
    deb = ai.get("debrief", {})
    ended = f", ended at {rec['ended_at']}" if rec.get("ended_at") else ""
    out = [f"## {path.stem}: {rec.get('outcome', '?')}{ended}", ""]
    calls = ai.get("calls", 0)
    fallbacks = ai.get("fallbacks", 0)
    seconds = ai.get("seconds")
    cost = ai.get("cost_usd")
    duration = f"{seconds / 60:.0f} min" if seconds is not None else "time not known"
    price = f"${cost:.2f}" if cost is not None else "cost not known"
    out.append(f"Model {ai.get('model_reported') or ai.get('model', '?')}, effort {ai.get('effort') or 'default'}, "
               f"{calls} calls, {fallbacks} fallbacks, "
               f"{duration}, {price}.")
    out.append("")
    if calls and fallbacks / calls > 0.15:
        out += [f"**Discard this run:** the bot answered {fallbacks} of {calls} decisions, "
                "so the notes below describe the bot more than the AI.", ""]
    if not deb:
        out += ["*No debrief (the run was not played with --ai-feedback fun).*", ""]
    elif "error" in deb:
        out += [f"*The debrief call failed: {deb['error']}*", ""]
    else:
        out += ["### Overall", "", deb.get("overall", ""), ""]
        sugg = deb.get("suggestions", [])
        if sugg:
            out += ["### Suggestions (ranked)", ""]
            for i, s in enumerate(sugg, 1):
                out.append(f"{i}. **{s.get('idea', '')}** ({s.get('size', '?')}, {s.get('where', '')})  ")
                out.append(f"   {s.get('why', '')}")
            out.append("")
        out += _list("Fun: keep these", deb.get("fun_moments", []))
        out += _list("Flat, tedious or confusing", deb.get("flat_moments", []))
        out += _list("Choices that felt meaningful", deb.get("meaningful_choices", []))
        out += _list("Choices that felt automatic", deb.get("automatic_choices", []))
    notes = ai.get("fun_notes", [])
    if notes:
        out += ["### Notes during the run", ""]
        out += [f"- **{n.get('where', '?')} {n.get('kind', '')}:** {n.get('note')}" for n in notes]
        out.append("")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    folder = pathlib.Path(a.folder)
    runs = sorted(folder.glob("run_*.json"))
    lines = ["# AI playtest: what would make it more fun", ""]
    if runs:
        for p in runs:
            lines += render_run(p, json.loads(p.read_text(encoding="utf-8")))
    else:
        prog = folder / "ai_work" / "progress.json"
        if not prog.exists():
            sys.exit(f"no run_*.json or ai_work/progress.json in {folder}")
        snap = json.loads(prog.read_text(encoding="utf-8"))
        rec = {"outcome": "unfinished (stopped part-way)", "ended_at": snap.get("where"), "ai": snap}
        lines += render_run(prog, rec)
    out = pathlib.Path(a.out) if a.out else folder / "fun_feedback.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
