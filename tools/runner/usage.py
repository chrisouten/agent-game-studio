#!/usr/bin/env python3
"""How many runs each role of a game's team has made.

Every run tools/runner/run_role.py makes adds one line to
<workspace>/.runner/runs.log. This reads those lines.

    py -3 tools/runner/usage.py --game <slug> [--days 7]
    py -3 tools/runner/usage.py --team <team.json> [--workspaces <folder>]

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

The inbox page shows the same numbers on its Queue tab, and run_role.py reads
them to hold a role to its cap.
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


def read_runs(ws, tail_bytes=TAIL_BYTES):
    """The latest runs on record for one role's workspace, oldest first: the
    ones in the last `tail_bytes` of its runs.log. A line that is not a
    run's line is skipped: a half-written one, or a note by hand."""
    runs = []
    try:
        with open(Path(ws) / ".runner" / "runs.log", "rb") as f:
            size = f.seek(0, 2)
            f.seek(max(0, size - tail_bytes))
            raw = f.read()
    except OSError:
        return runs
    lines = raw.decode("utf-8", errors="replace").splitlines()
    for line in lines[1:] if size > tail_bytes else lines:  # the first line of a tail is likely cut in two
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


def main():
    ap = argparse.ArgumentParser(description="Runs per role per day for one game's team.")
    ap.add_argument("--game", default="", help="the game's slug: reads <shared_dir>/<slug>/workspaces")
    ap.add_argument("--team", default="", help="the team.json file itself")
    ap.add_argument("--workspaces", default="", help="the folder that holds the roles' workspaces")
    ap.add_argument("--days", type=int, default=7, help=f"how many days to list, 1 to {MAX_DAYS} (default 7)")
    a = ap.parse_args()
    try:
        cfg = kit_config.load()
    except ValueError as e:
        print(json.dumps({"ok": False, "message": str(e)}, indent=2))
        return 1
    if a.workspaces:
        root = Path(a.workspaces).resolve()
    elif a.team:
        root = Path(a.team).resolve().parent.parent / "workspaces"
    elif a.game:
        root = cfg["shared_dir"] / a.game / "workspaces"
    else:
        print(json.dumps({"ok": False, "message": "Say which game: --game <slug>, or --team <team.json>."}, indent=2))
        return 1
    if not root.is_dir():
        print(json.dumps({"ok": False, "message": f"{root} is not there. No role of this game has run on the "
                                                  "kit's runner on this computer."}, indent=2))
        return 1
    print(json.dumps({"ok": True, "workspaces": str(root), "today": str(date.today()),
                      "roles": summary(root, cfg, a.days)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
