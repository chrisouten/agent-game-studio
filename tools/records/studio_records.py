#!/usr/bin/env python3
"""The studio's own records: two small files in the shared folder.

    py -3 tools/records/studio_records.py games list
    py -3 tools/records/studio_records.py games check --slug my-game --name "My Game"
    py -3 tools/records/studio_records.py games add --slug my-game --name "My Game" --repo <path>
    py -3 tools/records/studio_records.py games set my-game --status paused
    py -3 tools/records/studio_records.py quota show voice
    py -3 tools/records/studio_records.py quota book voice 12 --game my-game
    py -3 tools/records/studio_records.py quota release voice 4 --game my-game
    py -3 tools/records/studio_records.py quota limit voice 100

games.json   every game the studio has made: slug, name, repo, worktrees, status,
             the day it was added, and whatever else was given with --set.
quota.json   what each game has booked today against an allowance that every game
             shares, such as text-to-speech requests.

Both sit in the shared folder that kit.local.json names (--shared picks another),
beside the games' own folders. Every role on every harness can reach that
folder, which is why they are files. Change them through this script and never
by hand: it takes a lock, so two agents booking at the same moment are both
counted. The lock works between programs on one computer. A folder that two
computers sync is not covered.

Prints one JSON object, and exits 0 when "ok" is true and 1 when it is not. A
command it cannot make sense of exits 2 with the usage on stderr.
"""
import argparse
import datetime
import errno
import json
import os
import re
import sys
import time
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl

KIT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(KIT))
import kit_config  # noqa: E402

STATUSES = ("active", "paused", "retired")
# Requests a day, shared by every game. A limit set with "quota limit" wins.
LIMITS = {"voice": 100}
KEEP_DAYS = 14
WAIT = 20  # seconds to wait for another program to finish its change
BUSY = 10  # seconds to keep trying a file that another program has open
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# What "games set --set" may not touch: these are given once, or have their own option.
FIXED = ("slug", "name", "status", "created")


class Refused(Exception):
    """Something the caller asked for cannot be done. The message says why."""


class Lock:
    """One change at a time, across programs. It is the operating system's own
    lock on a file that stays in the folder, so a program that dies lets go."""

    def __init__(self, folder):
        self.path = folder / ".records.lock"
        self.fd = None

    def _lock(self, take):
        if os.name == "nt":
            os.lseek(self.fd, 0, os.SEEK_SET)
            msvcrt.locking(self.fd, msvcrt.LK_NBLCK if take else msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(self.fd, (fcntl.LOCK_EX | fcntl.LOCK_NB) if take else fcntl.LOCK_UN)

    def __enter__(self):
        try:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        except OSError as e:
            raise Refused(f"cannot open {self.path} ({e}). This script writes in the shared folder itself, beside "
                          f"the games' own folders, so the program that runs it has to be able to write there.")
        deadline = time.monotonic() + WAIT
        while True:
            try:
                self._lock(True)
                return self
            except OSError as e:
                if e.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):  # not "someone has it"
                    os.close(self.fd)
                    raise Refused(f"cannot lock {self.path} ({e}). The folder may be on a drive that has no file "
                                  f"locks. Nothing was changed.")
                if time.monotonic() > deadline:
                    os.close(self.fd)
                    raise Refused(f"another program has been changing the records in {self.path.parent} for "
                                  f"{WAIT} seconds. Nothing was changed. Try again. If it keeps happening, a "
                                  f"program that runs this script has hung.")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            self._lock(False)
        finally:
            os.close(self.fd)


def when_free(action):
    """Windows will not replace a file, and sometimes will not read one, while
    another program has it open. Readers here take no lock, so try again, often
    and for a while: with several programs reading without a pause, the moments
    when nobody has the file open are short and few."""
    deadline = time.monotonic() + BUSY
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.005)


def wrong(path, what):
    raise Refused(f"{path}: {what}. Fix or move the file. Nothing was changed.")


def read(path):
    try:
        text = when_free(lambda: path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(text)
    except ValueError as e:
        wrong(path, f"this is not valid JSON ({e})")
    if not isinstance(data, dict):
        wrong(path, "the file must hold one object")
    return data


def read_games(path):
    data = read(path)
    rows = data.setdefault("games", [])
    if not isinstance(rows, list) or not all(isinstance(g, dict) and isinstance(g.get("slug"), str)
                                             and isinstance(g.get("name"), str) for g in rows):
        wrong(path, '"games" must be a list of games, each with a slug and a name')
    return data


def read_quota(path):
    data = read(path)
    limits, days = data.setdefault("limits", {}), data.setdefault("days", {})
    if not isinstance(limits, dict) or not all(type(v) is int and v >= 0 for v in limits.values()):
        wrong(path, '"limits" must give each name a whole number')
    if not isinstance(days, dict) or not all(
            isinstance(day, dict) and all(
                isinstance(booked, list) and all(isinstance(b, dict) and type(b.get("amount")) is int for b in booked)
                for booked in day.values())
            for day in days.values()):
        wrong(path, '"days" must give each day its bookings, each with a whole-number amount')
    return data


def write(path, data):
    """Whole, under another name, then renamed: a reader never sees half a file."""
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    try:
        when_free(lambda: os.replace(part, path))
    except OSError as e:
        part.unlink(missing_ok=True)
        raise Refused(f"could not write {path} after trying for {BUSY} seconds ({e}). Another program has it open, "
                      f"or it cannot be written. Nothing was changed.")


def same(a, b):
    return " ".join(str(a).lower().split()) == " ".join(str(b).lower().split())


def put(game, pairs):
    """--set key=value. The value is kept as text. a.b=value fills in an object."""
    for pair in pairs or []:
        key, eq, value = pair.partition("=")
        parts = [p.strip() for p in key.split(".")]
        if not eq or not all(parts):
            raise Refused(f'--set takes key=value, and "{pair}" is not that.')
        if parts[0] in FIXED:
            raise Refused(f'--set cannot change "{parts[0]}". The status has --status. The slug, the name and the '
                          f'day it was added stay as they were given.')
        node = game
        for name in parts[:-1]:
            node = node.setdefault(name, {})
            if not isinstance(node, dict):
                raise Refused(f'"{name}" already holds a value, so "{".".join(parts)}" cannot go inside it.')
        if isinstance(node.get(parts[-1]), dict):
            raise Refused(f'"{".".join(parts)}" holds several values. Set them one at a time, as '
                          f'{".".join(parts)}.<name>=<value>.')
        node[parts[-1]] = value


def clashes(games, slug, name):
    found = []
    for g in games:
        if slug and same(g["slug"], slug):
            found.append({"slug": g["slug"], "name": g["name"], "same": "slug", "status": g.get("status")})
        elif name and same(g["name"], name):
            found.append({"slug": g["slug"], "name": g["name"], "same": "name", "status": g.get("status")})
    return found


def a_slug(slug):
    if not SLUG.fullmatch(slug):
        raise Refused(f'"{slug}" is not a slug: lowercase letters and digits, in words joined by hyphens.')


def games(shared, a, today):
    path = shared / "games.json"
    if a.action == "list":
        rows = read_games(path)["games"]
        return {"ok": True, "file": str(path), "games": [g for g in rows if a.status in (None, g.get("status"))]}
    if a.action == "check":
        if not a.slug and not a.name:
            raise Refused("check needs --slug, --name or both.")
        if a.slug:
            a_slug(a.slug)
        found = clashes(read_games(path)["games"], a.slug, a.name)
        return {"ok": True, "free": not found, "clashes": found}
    with Lock(shared):
        data = read_games(path)
        rows = data["games"]
        if a.action == "add":
            a_slug(a.slug)
            if not a.name.strip():
                raise Refused("the game needs a name.")
            found = clashes(rows, a.slug, a.name)
            if found:
                raise Refused(f"there is already a game with that {found[0]['same']}: {found[0]['slug']} "
                              f"({found[0]['name']}, {found[0]['status']}). Nothing was added.")
            game = {"slug": a.slug, "name": a.name.strip(), "repo": a.repo, "worktrees": a.worktrees,
                    "status": a.status or "active", "created": today}
            put(game, a.set)
            rows.append(game)
        else:
            mine = [g for g in rows if g["slug"] == a.slug]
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


def standing(path, data, name, today):
    """Where one quota stands today. Totals by game, and nobody's notes."""
    limit = data["limits"].get(name, LIMITS.get(name))
    by_game = {}
    for b in data["days"].get(today, {}).get(name, []):
        by_game[b.get("game") or ""] = by_game.get(b.get("game") or "", 0) + b["amount"]
    used = sum(by_game.values())
    return {"ok": True, "file": str(path), "name": name, "day": today, "limit": limit, "used": used,
            "left": None if limit is None else max(limit - used, 0), "by_game": {g: n for g, n in by_game.items() if n}}


def quota(shared, a, today):
    path = shared / "quota.json"
    if a.action == "show":
        return standing(path, read_quota(path), a.name, today)
    with Lock(shared):
        data = read_quota(path)
        now = standing(path, data, a.name, today)
        if a.action == "limit":
            if a.amount < 0:
                raise Refused("a limit cannot be less than 0.")
            data["limits"][a.name] = a.amount
        else:
            if a.amount < 1:
                raise Refused("the amount must be 1 or more.")
            if a.action == "book":
                if now["limit"] is None:
                    raise Refused(f'no daily limit is set for "{a.name}". The designer sets one with: '
                                  f'quota limit {a.name} <number>')
                if a.amount > now["left"]:
                    return dict(now, ok=False, message=f"{a.amount} is more than the {now['left']} left today for "
                                                       f"{a.name}. Nothing was booked.")
            else:
                mine = now["by_game"].get(a.game, 0)
                if a.amount > mine:
                    raise Refused(f"{a.game or 'a booking with no game named'} has {mine} booked today for {a.name}, "
                                  f"so {a.amount} cannot be given back. Nothing was changed.")
            data["days"].setdefault(today, {}).setdefault(a.name, []).append(
                {"amount": a.amount if a.action == "book" else -a.amount, "game": a.game, "note": a.note,
                 "at": datetime.datetime.now().isoformat(timespec="seconds")})
            oldest = (datetime.date.fromisoformat(today) - datetime.timedelta(days=KEEP_DAYS - 1)).isoformat()
            for day in [d for d in data["days"] if d < oldest]:
                del data["days"][day]
        write(path, data)
    return standing(path, data, a.name, today)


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
    for action in ("book", "release"):
        p = q.add_parser(action)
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
    except Refused as e:
        out = {"ok": False, "message": str(e)}
    except (ValueError, OSError, TypeError, AttributeError, KeyError) as e:
        out = {"ok": False, "message": f"{type(e).__name__}: {e}. Nothing more was done."}
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
