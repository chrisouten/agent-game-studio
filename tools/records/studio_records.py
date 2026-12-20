#!/usr/bin/env python3
"""The studio's own records: two small files in the shared folder.

    py -3 tools/records/studio_records.py games list
    py -3 tools/records/studio_records.py games check --slug my-game --name "My Game"
    py -3 tools/records/studio_records.py games add --slug my-game --name "My Game" --repo <path>
    py -3 tools/records/studio_records.py games set my-game --status paused
    py -3 tools/records/studio_records.py quota show voice
    py -3 tools/records/studio_records.py quota book voice 12 --game my-game
    py -3 tools/records/studio_records.py quota limit voice 100

games.json   every game the studio has made: slug, name, repo, worktrees, status,
             the day it was added, and whatever else was given with --set.
quota.json   what each game has booked today against an allowance that every game
             shares, such as text-to-speech requests.

Both sit in the shared folder that kit.local.json names (--shared picks another).
Every role on every harness can reach that folder, which is why they are files.
Change them through this script and never by hand: it takes a lock, so two
agents booking at the same moment are both counted.

Prints one JSON object. Exit code 0 when "ok" is true, 1 when it is not.
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(KIT))
import kit_config  # noqa: E402

STATUSES = ("active", "paused", "retired")
# Requests a day, shared by every game. A limit set with "quota limit" wins.
LIMITS = {"voice": 100}
KEEP_DAYS = 14
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class Refused(Exception):
    """Something the caller asked for cannot be done. The message says why."""


class Lock:
    """One writer at a time, across programs. A lock file left by a program that
    died is taken over after a minute."""

    def __init__(self, folder):
        self.path = folder / ".records.lock"

    def __enter__(self):
        deadline = time.time() + 20
        while True:
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 60:
                        self.path.unlink()
                        continue
                except OSError:
                    pass  # the holder just let go, or is letting go
            except PermissionError:
                pass  # Windows, while the holder deletes the file
            if time.time() > deadline:
                raise Refused(f"another program holds {self.path}. If none is running, delete that file and try again.")
            time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            self.path.unlink()
        except OSError:
            pass


def read(path, empty):
    if not path.exists():
        return empty
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Refused(f"{path} is not valid JSON ({e}). Fix or move the file; nothing was changed.")
    if not isinstance(data, dict):
        raise Refused(f"{path} does not hold an object. Fix or move the file; nothing was changed.")
    return data


def write(path, data):
    """Whole, under another name, then renamed: a reader never sees half a file."""
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(part, path)


def same(a, b):
    return " ".join(str(a).lower().split()) == " ".join(str(b).lower().split())


def put(game, pairs):
    """--set key=value, where a.b=value fills in an object. A value that reads as
    JSON (a number, true, a list) is kept as that, anything else as text."""
    for pair in pairs or []:
        key, eq, value = pair.partition("=")
        if not eq or not key.strip():
            raise Refused(f'--set takes key=value, and "{pair}" is not that.')
        if key.split(".")[0] in ("slug", "status", "created"):
            raise Refused(f'--set cannot change "{key.split(".")[0]}". The status has --status, and the others stay.')
        try:
            value = json.loads(value)
        except ValueError:
            pass
        node = game
        *parents, last = key.strip().split(".")
        for name in parents:
            if not isinstance(node.get(name), dict):
                node[name] = {}
            node = node[name]
        node[last] = value


def clashes(games, slug, name):
    found = []
    for g in games:
        if slug and same(g.get("slug", ""), slug):
            found.append({"slug": g["slug"], "name": g.get("name"), "same": "slug", "status": g.get("status")})
        elif name and same(g.get("name", ""), name):
            found.append({"slug": g.get("slug"), "name": g["name"], "same": "name", "status": g.get("status")})
    return found


def games(shared, a, today):
    path = shared / "games.json"
    if a.action == "list":
        rows = read(path, {}).get("games", [])
        return {"ok": True, "file": str(path), "games": [g for g in rows if a.status in (None, g.get("status"))]}
    if a.action == "check":
        if not a.slug and not a.name:
            raise Refused("check needs --slug, --name or both.")
        found = clashes(read(path, {}).get("games", []), a.slug, a.name)
        return {"ok": True, "free": not found, "clashes": found}
    with Lock(shared):
        data = read(path, {})
        rows = data.setdefault("games", [])
        if a.action == "add":
            if not SLUG.fullmatch(a.slug):
                raise Refused(f'"{a.slug}" is not a slug: lowercase letters and digits, in words joined by hyphens.')
            found = clashes(rows, a.slug, a.name)
            if found:
                raise Refused(f"there is already a game with that {found[0]['same']}: {found[0]['slug']} "
                              f"({found[0]['name']}, {found[0]['status']}). Nothing was added.")
            game = {"slug": a.slug, "name": a.name, "repo": a.repo, "worktrees": a.worktrees,
                    "status": a.status or "active", "created": today}
            put(game, a.set)
            rows.append(game)
        else:
            mine = [g for g in rows if g.get("slug") == a.slug]
            if not mine:
                raise Refused(f'no game has the slug "{a.slug}". "games list" shows the ones there are.')
            game = mine[0]
            if not a.status and not a.set:
                raise Refused("set needs --status, --set or both.")
            if a.status:
                game["status"] = a.status
            put(game, a.set)
        write(path, data)
    return {"ok": True, "file": str(path), "game": game}


def count(n, what):
    if n < 1:
        raise Refused(f"{what} must be 1 or more.")
    return n


def quota(shared, a, today):
    path = shared / "quota.json"
    if a.action == "show":
        data = read(path, {})
    else:
        with Lock(shared):
            data = read(path, {})
            if a.action == "limit":
                data.setdefault("limits", {})[a.name] = count(a.amount, "A limit")
            else:
                count(a.amount, "The amount to book")
                limit = data.get("limits", {}).get(a.name, LIMITS.get(a.name))
                if limit is None:
                    raise Refused(f'no daily limit is set for "{a.name}". Set one with: quota limit {a.name} <number>')
                days = data.setdefault("days", {})
                booked = days.setdefault(today, {}).setdefault(a.name, [])
                used = sum(b.get("amount", 0) for b in booked)
                if used + a.amount > limit:
                    return {"ok": False, "name": a.name, "day": today, "limit": limit, "used": used, "left": max(limit - used, 0),
                            "message": f"{a.amount} is more than the {max(limit - used, 0)} left today for {a.name}. Nothing was booked."}
                booked.append({"amount": a.amount, "game": a.game, "note": a.note,
                               "at": datetime.datetime.now().isoformat(timespec="seconds")})
                for old in sorted(days)[:-KEEP_DAYS]:
                    del days[old]
            write(path, data)
    limit = data.get("limits", {}).get(a.name, LIMITS.get(a.name))
    booked = data.get("days", {}).get(today, {}).get(a.name, [])
    used = sum(b.get("amount", 0) for b in booked)
    return {"ok": True, "file": str(path), "name": a.name, "day": today, "limit": limit, "used": used,
            "left": None if limit is None else max(limit - used, 0), "booked": booked}


def main(argv=None, today=None):
    ap = argparse.ArgumentParser(description="The studio's list of games and its shared daily quota.")
    ap.add_argument("--shared", help="the shared folder, in place of the one kit.local.json names")
    kinds = ap.add_subparsers(dest="kind", required=True)

    g = kinds.add_parser("games").add_subparsers(dest="action", required=True)
    p = g.add_parser("list")
    p.add_argument("--status", choices=STATUSES)
    p = g.add_parser("check")
    p.add_argument("--slug")
    p.add_argument("--name")
    p = g.add_parser("add")
    p.add_argument("--slug", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--repo", default="")
    p.add_argument("--worktrees", default="")
    p.add_argument("--status", choices=STATUSES)
    p.add_argument("--set", action="append", metavar="KEY=VALUE")
    p = g.add_parser("set")
    p.add_argument("slug")
    p.add_argument("--status", choices=STATUSES)
    p.add_argument("--set", action="append", metavar="KEY=VALUE")

    q = kinds.add_parser("quota").add_subparsers(dest="action", required=True)
    p = q.add_parser("show")
    p.add_argument("name")
    p = q.add_parser("book")
    p.add_argument("name")
    p.add_argument("amount", type=int)
    p.add_argument("--game", default="")
    p.add_argument("--note", default="")
    p = q.add_parser("limit")
    p.add_argument("name")
    p.add_argument("amount", type=int)

    a = ap.parse_args(argv)
    today = today or datetime.date.today().isoformat()
    try:
        shared = Path(a.shared).expanduser() if a.shared else kit_config.load()["shared_dir"]
        shared.mkdir(parents=True, exist_ok=True)
        out = (games if a.kind == "games" else quota)(shared, a, today)
    except (Refused, ValueError, OSError) as e:
        out = {"ok": False, "message": str(e)}
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
