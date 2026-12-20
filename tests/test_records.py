#!/usr/bin/env python3
"""Dry run of the studio's records: the list of games and the shared daily quota.

    py -3 tests/test_records.py

Checks tools/records/studio_records.py in a throwaway folder: what it adds,
what it refuses, that bookings made at the same moment are all counted, and
that the roles and skills use it. No harness, no network.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
TOOL = KIT / "tools" / "records" / "studio_records.py"
PY = sys.executable
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
sys.path.insert(0, str(TOOL.parent))
import studio_records  # noqa: E402

checks = 0
failures = []


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


def text_of(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


def main():
    root = Path(tempfile.mkdtemp(prefix="ags_records_")).resolve()
    shared = root / "shared"
    # Never read this computer's own settings.
    os.environ["STUDIO_KIT_CONFIG"] = str(root / "kit.local.json")

    def tool(*args, today=None, folder=shared):
        """The tool, run in this program so the day can be set. (out, exit code)"""
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = studio_records.main(["--shared", str(folder), *map(str, args)], today=today)
            except SystemExit as e:  # argparse, on a command it does not know
                return {"ok": False, "message": "usage"}, e.code
        return json.loads(said.getvalue()), code

    try:
        print("== the list of games")
        out, code = tool("games", "list")
        check(code == 0 and out["games"] == [] and not (shared / "games.json").exists(),
              "with no file yet the list is empty, and reading it makes no file")
        out, code = tool("games", "check", "--slug", "paddle-rally", "--name", "Paddle Rally")
        check(code == 0 and out["free"] is True and out["clashes"] == [], "a new name and slug are free")
        out, code = tool("games", "add", "--slug", "paddle-rally", "--name", "Paddle Rally", "--repo", r"C:\games\PaddleRally",
                         "--worktrees", r"C:\games\PaddleRally-worktrees", "--set", "section=Paddle Rally",
                         "--set", "agents.producer=agent-1", "--set", "agents.coder=42", today="2026-03-01")
        game = out.get("game", {})
        check(code == 0 and game == {"slug": "paddle-rally", "name": "Paddle Rally", "repo": r"C:\games\PaddleRally",
                                     "worktrees": r"C:\games\PaddleRally-worktrees", "status": "active", "created": "2026-03-01",
                                     "section": "Paddle Rally", "agents": {"producer": "agent-1", "coder": 42}},
              f"a game is added as active with the day, and a.b=value fills in an object: {game}")
        on_disk = json.loads(text_of(shared / "games.json") or "{}")
        check(on_disk == {"games": [game]} and not list(shared.glob("*.part")) and not (shared / ".records.lock").exists(),
              "the file holds exactly that, and no lock or half-written file is left")
        for args, same in ((("--slug", "paddle-rally", "--name", "Something Else"), "slug"),
                           (("--slug", "another", "--name", "paddle   RALLY"), "name")):
            out, code = tool("games", "check", *args)
            check(code == 0 and out["free"] is False and out["clashes"][0]["same"] == same, f"check finds a clash on the {same}")
            out, code = tool("games", "add", *args)
            check(code == 1 and f"that {same}" in out["message"] and json.loads(text_of(shared / "games.json")) == on_disk,
                  f"add refuses a clash on the {same}, and changes nothing")
        for bad in ("Paddle Rally", "paddle_rally", "paddle-", "paddle--rally", ""):
            out, code = tool("games", "add", "--slug", bad, "--name", f"Game {bad!r}")
            check(code == 1 and "not a slug" in out.get("message", ""), f"a slug like {bad!r} is refused")
        out, code = tool("games", "add", "--slug", "second-game", "--name", "Second Game", today="2026-03-02")
        check(code == 0 and [g["slug"] for g in tool("games", "list")[0]["games"]] == ["paddle-rally", "second-game"],
              "a second game goes after the first")
        out, code = tool("games", "set", "paddle-rally", "--status", "paused", "--set", "channel=paddle-rally",
                         "--set", "agents.qa=agent-9")
        game = out.get("game", {})
        check(code == 0 and game.get("status") == "paused" and game.get("channel") == "paddle-rally"
              and game.get("agents") == {"producer": "agent-1", "coder": 42, "qa": "agent-9"} and game.get("created") == "2026-03-01",
              f"set changes the status and adds to what was there: {game}")
        check([g["slug"] for g in tool("games", "list", "--status", "active")[0]["games"]] == ["second-game"]
              and [g["slug"] for g in tool("games", "list", "--status", "paused")[0]["games"]] == ["paddle-rally"],
              "the list can be narrowed to one status")
        before = text_of(shared / "games.json")
        for args, said in ((("set", "no-such-game", "--status", "retired"), "no game has the slug"),
                           (("set", "paddle-rally"), "needs --status, --set or both"),
                           (("set", "paddle-rally", "--set", "slug=other"), 'cannot change "slug"'),
                           (("set", "paddle-rally", "--set", "status=active"), 'cannot change "status"'),
                           (("set", "paddle-rally", "--set", "novalue"), "takes key=value"),
                           (("set", "paddle-rally", "--status", "asleep"), "usage"),
                           (("check",), "needs --slug, --name or both")):
            out, code = tool("games", *args)
            check(code != 0 and said in out.get("message", "") and text_of(shared / "games.json") == before,
                  f"games {' '.join(args)} is refused and changes nothing: {out.get('message')}")

        print("== the shared daily quota")
        out, code = tool("quota", "show", "voice", today="2026-03-01")
        check(code == 0 and (out["limit"], out["used"], out["left"]) == (100, 0, 100) and not (shared / "quota.json").exists(),
              "voice starts with the kit's limit and nothing used, and looking makes no file")
        out, code = tool("quota", "book", "voice", 60, "--game", "paddle-rally", "--note", "act one", today="2026-03-01")
        check(code == 0 and (out["used"], out["left"]) == (60, 40) and out["booked"][0]["game"] == "paddle-rally",
              "a booking is counted and says which game made it")
        out, code = tool("quota", "book", "voice", 41, "--game", "second-game", today="2026-03-01")
        check(code == 1 and out["left"] == 40 and "Nothing was booked" in out["message"]
              and tool("quota", "show", "voice", today="2026-03-01")[0]["used"] == 60,
              "a booking past what is left is refused whole, whichever game asks")
        out, code = tool("quota", "book", "voice", 40, "--game", "second-game", today="2026-03-01")
        check(code == 0 and (out["used"], out["left"]) == (100, 0), "a booking of exactly what is left is taken")
        out, code = tool("quota", "book", "voice", 1, today="2026-03-01")
        check(code == 1 and out["left"] == 0, "and then nothing more that day")
        out, code = tool("quota", "book", "voice", 5, today="2026-03-02")
        check(code == 0 and (out["used"], out["left"]) == (5, 95), "the next day starts from nothing")
        for amount in (0, -3):
            out, code = tool("quota", "book", "voice", amount, today="2026-03-02")
            check(code == 1 and "1 or more" in out["message"], f"a booking of {amount} is refused")
        out, code = tool("quota", "book", "music", 1, today="2026-03-02")
        check(code == 1 and "no daily limit is set" in out["message"], "a quota nobody has set a limit for is refused, with how to set one")
        out, code = tool("quota", "limit", "music", 3, today="2026-03-02")
        out2, code2 = tool("quota", "book", "music", 3, today="2026-03-02")
        check(code == 0 and out["limit"] == 3 and code2 == 0 and out2["left"] == 0, "a limit can be set, and is used")
        out, code = tool("quota", "limit", "voice", 10, today="2026-03-02")
        check(code == 0 and (out["limit"], out["used"], out["left"]) == (10, 5, 5), "a set limit wins over the kit's own")
        for day in range(3, 20):
            tool("quota", "book", "voice", 1, today=f"2026-03-{day:02d}")
        days = sorted(json.loads(text_of(shared / "quota.json"))["days"])
        check(len(days) == studio_records.KEEP_DAYS and days[-1] == "2026-03-19" and "2026-03-01" not in days,
              f"only the last {studio_records.KEEP_DAYS} days are kept")

        print("== several programs at once")
        busy = root / "busy"
        busy.mkdir()
        (busy / "quota.json").write_text(json.dumps({"limits": {"voice": 50}}), encoding="utf-8")
        going = [subprocess.Popen([PY, str(TOOL), "--shared", str(busy), "quota", "book", "voice", "1", "--game", f"g{i}"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=NO_WINDOW)
                 for i in range(60)]
        results = [(p.communicate()[0], p.returncode) for p in going]
        taken = sum(1 for _, code in results if code == 0)
        out, _ = tool("quota", "show", "voice", folder=busy)
        check(taken == 50 and out["used"] == 50 and len(out["booked"]) == 50 and sum(1 for _, c in results if c == 1) == 10,
              f"60 bookings at once against a limit of 50: 50 are taken and counted, 10 refused (taken {taken}, counted {out['used']})")
        check(all(json.loads(text)["ok"] == (code == 0) for text, code in results), "each one printed JSON that matches its exit code")
        going = [subprocess.Popen([PY, str(TOOL), "--shared", str(busy), "games", "add", "--slug", f"game-{i}", "--name", f"Game {i}"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=NO_WINDOW)
                 for i in range(20)]
        codes = [p.wait() for p in going]
        [p.stdout.close() or p.stderr.close() for p in going]
        listed = sorted(g["slug"] for g in tool("games", "list", folder=busy)[0]["games"])
        check(codes == [0] * 20 and listed == sorted(f"game-{i}" for i in range(20)),
              f"20 games added at once are all in the list ({len(listed)} there)")
        check(not (busy / ".records.lock").exists() and not list(busy.glob("*.part")), "no lock or half-written file is left")

        print("== a damaged file, and the folder from the kit's settings")
        (busy / "games.json").write_text("{ not json", encoding="utf-8")
        out, code = tool("games", "add", "--slug", "one-more", "--name", "One More", folder=busy)
        check(code == 1 and "not valid JSON" in out["message"] and text_of(busy / "games.json") == "{ not json",
              "a file that is not JSON is reported and left as it is")
        (busy / ".records.lock").write_text("", encoding="utf-8")
        old = os.path.getmtime(busy / ".records.lock") - 120
        os.utime(busy / ".records.lock", (old, old))
        out, code = tool("quota", "limit", "voice", 51, folder=busy)
        check(code == 0 and out["limit"] == 51, "a lock left by a program that died is taken over")
        (root / "kit.local.json").write_text(json.dumps({"projects_dir": str(root), "shared_dir": str(root / "from-settings")}),
                                             encoding="utf-8")
        r = subprocess.run([PY, str(TOOL), "games", "add", "--slug", "from-settings", "--name", "From Settings"],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
        check(r.returncode == 0 and (root / "from-settings" / "games.json").exists(),
              f"with no --shared, the folder is the one kit.local.json names: {r.stdout[:120]} {r.stderr[:120]}")

        print("== the roles and skills use it")
        shared_text = {p: text_of(p) for folder in ("roles", "skills", "harnesses") for p in (KIT / folder).rglob("*.md")}
        shared_text[KIT / "routines.json"] = text_of(KIT / "routines.json")
        named = sorted(str(p.relative_to(KIT)) for p, t in shared_text.items()
                       if any(w in t for w in ("studio_games", "studio_quota", "data tools", "data table")))
        check(named == [], f"no role, skill, harness note or routine names OpenBot's tables: {named}")
        gm = " ".join(text_of(KIT / "roles" / "game-manager.md").split())
        skill = " ".join(text_of(KIT / "skills" / "spin-up-game" / "SKILL.md").split())
        art = " ".join(text_of(KIT / "roles" / "art-audio.md").split())
        check(r"tools\records\studio_records.py" in gm and "games.json" in gm, "the Game Manager's role says where the list is and what changes it")
        check(all(w in skill for w in ("studio_records.py\" games check --slug", "studio_records.py\" games add --slug",
                                       "studio_records.py\" games set <slug> --status")),
              "the spin-up skill checks for a clash, adds the game, and sets its status, with the tool")
        check(r'tools\records\studio_records.py" quota book voice' in art and '"ok": true' in art,
              "the Art and Audio role books voice requests with the tool before a batch")
        # Each command the role files give has to be one the tool takes.
        for name, text in (("spin-up skill", skill), ("Art and Audio role", art), ("Game Manager role", gm)):
            for line in text.split('studio_records.py"')[1:]:
                words = line.split("`")[0].split()[:2]
                out, code = tool(*words, "--help")
                check(code == 0, f"the {name} gives a command the tool has: {' '.join(words)}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
