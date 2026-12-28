#!/usr/bin/env python3
"""How many runs each role of a game's team has made, and what the game's AI
playtests used.

Every run tools/runner/run_role.py makes adds one line to
<workspace>/.runner/runs.log. This reads those lines.

    py -3 tools/runner/usage.py --game <slug> [--days 7]
    py -3 tools/runner/usage.py --team <team.json> [--workspaces <folder>]
    py -3 tools/runner/usage.py --repo <the game's repo>

For each role that has run it prints the runs of the last 24 hours, which is
what "max_runs_per_day" in kit.local.json counts, and the runs on each of the
last days, today first. A day is this computer's own calendar day.

    runs        every run, of any kind
    quiet       runs that found nothing to do. They are still runs: the agent
                started and read its rules.
    timed_out   runs stopped at the time limit
    by_hand     runs started with --message
    minutes     how long the runs took together

It counts runs and minutes. It cannot say what a run cost: the runner never
sees what an agent's run was billed, in tokens or in money.

An AI playtest is different. Each of its model calls goes through the game's
tools/ai_player/ask_model.py, which adds one line per call to
<the repo's .git folder>/studio/playtest-calls.jsonl: the seconds, the cost
where the model reported one, and the tokens where it reported those. Under
"playtests" this prints those lines added up for the last 24 hours and the
last seven days, and each playtest of those days by the name
`studio_task.py lock-run` gave it. It works on any harness: --repo names the
game's repo for a game with no team on the kit's runner.

    cost_usd              the costs that were reported, added up. null when no
                          call reported one. It is never a guess.
    calls_without_cost    calls that reported no cost: every call to an
                          OpenAI-compatible server, and a call that died
    tokens_in, tokens_out the same for tokens, with calls_without_tokens

The inbox page shows the same numbers on its Queue tab, and run_role.py reads
the runs to hold a role to its cap.
"""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT))
import kit_config  # noqa: E402

DAY = 24 * 3600
# runs.log is never trimmed, and it is read at every capped run and every look at the inbox page. Only its end
# is read: at about 150 bytes a run this is some 13,000 runs, far more than the days anything here counts.
TAIL_BYTES = 2_000_000
MAX_DAYS = 90
# One line of runs.log, as run_role.py writes it:
#   2026-12-25T10:00:00Z 'game: review' exit=0 42s quiet reason='...' log=20261225-100000-review.log
LINE = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (.*?) exit=(\S+) (\d+)s( TIMED OUT| quiet)?(?: reason=.*)? log=\S+\s*\Z")


def tail_lines(path, tail_bytes):
    """The whole lines in the last `tail_bytes` of a file. None at all when it cannot be read."""
    try:
        with open(path, "rb") as f:
            size = f.seek(0, 2)
            f.seek(max(0, size - tail_bytes))
            raw = f.read()
    except OSError:
        return []
    lines = raw.decode("utf-8", errors="replace").splitlines()
    return lines[1:] if size > tail_bytes else lines  # the first line of a tail is likely cut in two


def read_runs(ws, tail_bytes=TAIL_BYTES):
    """The latest runs on record for one role's workspace, oldest first: the
    ones in the last `tail_bytes` of its runs.log. A line that is not a
    run's line is skipped: a half-written one, or a note by hand."""
    runs = []
    for line in tail_lines(Path(ws) / ".runner" / "runs.log", tail_bytes):
        m = LINE.match(line)
        if not m:
            continue
        try:
            at = datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
        runs.append({"at": at, "run": m.group(2), "seconds": int(m.group(4)), "quiet": m.group(5) == " quiet",
                     "timed_out": m.group(5) == " TIMED OUT", "by_hand": m.group(2) == "'message'"})
    return runs


def recent(ws, seconds=DAY, now=None):
    """How many runs the role made in the last `seconds`, of any kind."""
    since = (time.time() if now is None else now) - seconds
    return sum(1 for r in read_runs(ws) if r["at"] >= since)


def count(runs):
    return {"runs": len(runs), "quiet": sum(r["quiet"] for r in runs), "timed_out": sum(r["timed_out"] for r in runs),
            "by_hand": sum(r["by_hand"] for r in runs), "minutes": round(sum(r["seconds"] for r in runs) / 60)}


def summary(workspaces, cfg=None, days=7, now=None):
    """{role: {"last_24h": counts, "cap": n or None, "days": [{"day": "2026-12-25", counts...}, today first]}}
    for every role with a workspace under `workspaces` that has run at least once. `days` is held to 1..90."""
    now = time.time() if now is None else now
    days = max(1, min(int(days), MAX_DAYS))
    today = datetime.fromtimestamp(now).date()
    out = {}
    root = Path(workspaces)
    for ws in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        runs = read_runs(ws)
        if not runs:
            continue
        by_day = {}
        for r in runs:
            by_day.setdefault(datetime.fromtimestamp(r["at"]).date(), []).append(r)
        cap = kit_config.run_cap(cfg, ws.name) if cfg else 0
        out[ws.name] = {"last_24h": count([r for r in runs if r["at"] >= now - DAY]), "cap": cap or None,
                        "days": [dict(day=str(d), **count(by_day.get(d, [])))
                                 for d in (today - timedelta(days=n) for n in range(days))]}
    return out


# ------------------------------------------------------------ AI playtests
# Written by a game's tools/ai_player/ask_model.py, one line per model call, in the .git folder its checkouts share.
CALLS = Path("studio") / "playtest-calls.jsonl"
WEEK = 7 * DAY
PLAYTEST_NOTE = ("A cost here is the model's own figure. Claude Code reports an estimate. A model reached through an "
                 "OpenAI-style server reports tokens and no price, so look at that provider's usage page for the money.")


def git_folder(repo):
    """The .git folder that every checkout of the repo shares, or None when
    `repo` is not the top of a checkout. In a worktree .git is a file that
    names the worktree's own folder, and "commondir" in there names the one
    they share. A game's ask_model.py finds it the same way."""
    dot = Path(repo) / ".git"
    if dot.is_dir():
        return dot
    try:
        text = dot.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None
    if not text.startswith("gitdir:"):
        return None
    own = Path(repo) / text[len("gitdir:"):].strip()  # an absolute path stands on its own here
    try:
        return (own / (own / "commondir").read_text(encoding="utf-8").strip()).resolve()
    except (OSError, ValueError):
        return own if own.is_dir() else None


def _amount(value, whole=False):
    """A count or a cost as the record gave it, or None for one it left out or got wrong."""
    kinds = (int,) if whole else (int, float)
    return value if isinstance(value, kinds) and not isinstance(value, bool) and 0 <= value < 1e12 else None


def read_calls(repo, tail_bytes=TAIL_BYTES):
    """The latest model calls on record for one game's AI playtests, oldest
    first: the ones in the last `tail_bytes` of the record. A line that is
    not a call's line is skipped. A call counts its tokens only when it has
    both sides of them."""
    calls = []
    folder = git_folder(repo)
    for line in tail_lines(folder / CALLS, tail_bytes) if folder else []:
        try:
            rec = json.loads(line)
            at = datetime.strptime(rec["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except (ValueError, TypeError, KeyError):
            continue
        tokens = (_amount(rec.get("tokens_in"), whole=True), _amount(rec.get("tokens_out"), whole=True))
        calls.append({"at": at, "run": str(rec.get("run") or "")[:100], "model": str(rec.get("model") or "")[:100],
                      "ok": rec.get("ok") is True, "seconds": _amount(rec.get("seconds")) or 0,
                      "cost_usd": _amount(rec.get("cost_usd")),
                      "tokens_in": tokens[0] if None not in tokens else None,
                      "tokens_out": tokens[1] if None not in tokens else None})
    return calls


def tally(calls):
    """Some calls added up. A cost or a token count is the sum of the ones
    that were reported, and None when none was: it is never filled in."""
    priced = [c["cost_usd"] for c in calls if c["cost_usd"] is not None]
    counted = [c for c in calls if c["tokens_in"] is not None]
    return {"calls": len(calls), "failed": sum(not c["ok"] for c in calls),
            "playtests": len({c["run"] for c in calls if c["run"]}),
            "calls_outside_lock_run": sum(not c["run"] for c in calls),
            "seconds": round(sum(c["seconds"] for c in calls)),
            "cost_usd": round(sum(priced), 4) if priced else None, "calls_without_cost": len(calls) - len(priced),
            "tokens_in": sum(c["tokens_in"] for c in counted) if counted else None,
            "tokens_out": sum(c["tokens_out"] for c in counted) if counted else None,
            "calls_without_tokens": len(calls) - len(counted),
            "models": sorted({c["model"] for c in calls if c["model"]})}


def playtest_summary(repo, now=None):
    """What a game's AI playtests used: {"last_24h": tally, "last_7_days":
    tally, "playtests": [each named playtest of those seven days, newest
    first]}. None when no call is on record in the last seven days."""
    now = time.time() if now is None else now
    week = [c for c in read_calls(repo) if now - WEEK <= c["at"]]
    if not week:
        return None
    by_run = {}
    for c in week:
        if c["run"]:
            by_run.setdefault(c["run"], []).append(c)
    stamp = lambda at: datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    return {"last_24h": tally([c for c in week if c["at"] >= now - DAY]), "last_7_days": tally(week),
            "playtests": [dict(run=run, first_call=stamp(cs[0]["at"]), last_call=stamp(cs[-1]["at"]), **tally(cs))
                          for run, cs in sorted(by_run.items(), key=lambda kv: kv[1][0]["at"], reverse=True)]}


def _count(n, word):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def _short(n):
    """412345 as 412k, 1234567 as 1.2M."""
    return f"{n:,}" if n < 10_000 else f"{round(n / 1000):,}k" if n < 999_500 else f"{n / 1e6:.1f}M"


def money(cost):
    return "under $0.01" if 0 < cost < 0.005 else f"${cost:,.2f}"


def playtest_row(t):
    """How one tally reads on the inbox page, as (the cost, everything else).
    Where no call reported a cost it says so. It never shows $0 for that."""
    if not t["calls"]:
        return "none", ""
    if not t["calls_without_cost"]:
        cost = money(t["cost_usd"])
    elif t["cost_usd"] is None:
        cost = "cost not known"
    else:
        cost = money(t["cost_usd"]) + " or more"
    bits = [_count(t["playtests"], "playtest") if t["playtests"] else "", _count(t["calls"], "model call"),
            f"{t['failed']:,} failed" if t["failed"] else "",
            "under 1 min" if t["seconds"] < 30 else f"{round(t['seconds'] / 60):,} min"]
    if t["tokens_in"] is not None:
        bits.append(f"{_short(t['tokens_in'])} tokens in, {_short(t['tokens_out'])} out")
    if t["cost_usd"] is not None and t["calls_without_cost"]:
        bits.append(_count(t["calls_without_cost"], "call") + " reported no cost")
    if t["cost_usd"] is None and t["calls_without_tokens"]:  # with no cost at all, the tokens are what there is to go on
        bits.append(_count(t["calls_without_tokens"], "call") + " reported no tokens")
    bits.append(", ".join(t["models"]) if len(t["models"]) < 3 else f"{len(t['models'])} models")
    return cost, " · ".join(b for b in bits if b)


def playtest_view(repo, now=None):
    """The summary with the rows the inbox page prints. None as for the summary."""
    s = playtest_summary(repo, now)
    if s:
        s["rows"] = [dict(zip(("label", "value", "detail"), (label,) + playtest_row(s[key])))
                     for label, key in (("Last 24 hours", "last_24h"), ("Last 7 days", "last_7_days"))]
        s["note"] = PLAYTEST_NOTE
    return s


def main():
    ap = argparse.ArgumentParser(description="Runs per role per day for one game's team, and what its AI playtests used.")
    ap.add_argument("--game", default="", help="the game's slug: reads <shared_dir>/<slug>/workspaces")
    ap.add_argument("--team", default="", help="the team.json file itself")
    ap.add_argument("--workspaces", default="", help="the folder that holds the roles' workspaces")
    ap.add_argument("--repo", default="", help="the game's repo: prints its AI playtests, and alone it prints only those")
    ap.add_argument("--days", type=int, default=7, help=f"how many days of runs to list, 1 to {MAX_DAYS} (default 7)")
    a = ap.parse_args()
    try:
        cfg = kit_config.load()
    except ValueError as e:
        print(json.dumps({"ok": False, "message": str(e)}, indent=2))
        return 1
    team = Path(a.team).resolve() if a.team else cfg["shared_dir"] / a.game / "team" / "team.json" if a.game else None
    repo = Path(a.repo).resolve() if a.repo else None
    if repo is None and team:  # the team's file names the repo its roles work in
        try:
            named = json.loads(team.read_text(encoding="utf-8-sig")).get("repo")
            repo = Path(named).resolve() if isinstance(named, str) and named else None
        except (OSError, ValueError, AttributeError):
            pass
    if a.repo and not (a.game or a.team or a.workspaces):
        if git_folder(repo) is None:
            print(json.dumps({"ok": False, "message": f"{repo} is not the top folder of a git checkout."}, indent=2))
            return 1
        print(json.dumps({"ok": True, "repo": str(repo), "playtests": playtest_summary(repo)}, indent=2))
        return 0
    if a.workspaces:
        root = Path(a.workspaces).resolve()
    elif team:
        root = team.parent.parent / "workspaces"
    else:
        print(json.dumps({"ok": False, "message": "Say which game: --game <slug>, --team <team.json>, or "
                                                  "--repo <the game's repo> for its AI playtests alone."}, indent=2))
        return 1
    if not root.is_dir():
        print(json.dumps({"ok": False, "message": f"{root} is not there. No role of this game has run on the "
                                                  "kit's runner on this computer. For its AI playtests alone, "
                                                  "pass --repo <the game's repo>."}, indent=2))
        return 1
    print(json.dumps({"ok": True, "workspaces": str(root), "today": str(date.today()),
                      "roles": summary(root, cfg, a.days), "repo": str(repo) if repo else None,
                      "playtests": playtest_summary(repo) if repo else None}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
