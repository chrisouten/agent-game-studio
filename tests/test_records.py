#!/usr/bin/env python3
"""Dry run of the studio's records: the list of games and the shared daily quota.

    py -3 tests/test_records.py

Checks tools/records/studio_records.py in a throwaway folder: what it adds,
what it refuses, that changes made at the same moment are all counted, that a
reader never trips a writer, and that the roles and skills use it. No harness,
no network.
"""
import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
TOOL = KIT / "tools" / "records" / "studio_records.py"
PY = sys.executable
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
ROOT = Path(tempfile.mkdtemp(prefix="ags_records_")).resolve()
# Never read this computer's own settings. Set before the kit's settings are imported.
os.environ["STUDIO_KIT_CONFIG"] = str(ROOT / "kit.local.json")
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


def tool(*args, today=None, folder=None):
    """The script, run in this program so the day can be set. Gives (what it
    printed, its exit code). A crash is a result too, and never ends the test."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = studio_records.main(["--shared", str(folder or ROOT / "shared"), *map(str, args)], today=today)
        except SystemExit as e:  # argparse, on a command it cannot make sense of
            return {"ok": False, "message": "usage"}, e.code
        except Exception as e:
            return {"ok": False, "message": f"CRASHED: {e!r}"}, 99
    try:
        return json.loads(said.getvalue()), code
    except ValueError:
        return {"ok": False, "message": f"NOT JSON: {said.getvalue()[:200]}"}, 98


def start(*args, folder):
    return subprocess.Popen([PY, str(TOOL), "--shared", str(folder), *map(str, args)], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, creationflags=NO_WINDOW)


def main():
    root, shared = ROOT, ROOT / "shared"
    helpers = []

    def helper(*args, **more):
        p = subprocess.Popen([PY, *map(str, args)], creationflags=NO_WINDOW, **more)
        helpers.append(p)
        return p
    try:
        print("== the list of games")
        out, code = tool("games", "list")
        check(code == 0 and out["games"] == [] and not (shared / "games.json").exists(),
              "with no file yet the list is empty, and reading it makes no file")
        out, code = tool("games", "check", "--slug", "paddle-rally", "--name", "Paddle Rally")
        check(code == 0 and out["free"] is True and out["clashes"] == [], "a new name and slug are free")
        out, code = tool("games", "add", "--slug", "paddle-rally", "--name", "Paddle Rally", "--repo", r"C:\games\PaddleRally",
                         "--worktrees", r"C:\games\PaddleRally-worktrees", "--set", "section=2048",
                         "--set", "agents.producer=agent-1", "--set", " agents . art-audio =42", "--set", "note=a=b",
                         today="2026-03-01")
        game = out.get("game", {})
        check(code == 0 and game == {"slug": "paddle-rally", "name": "Paddle Rally", "repo": r"C:\games\PaddleRally",
                                     "worktrees": r"C:\games\PaddleRally-worktrees", "status": "active", "created": "2026-03-01",
                                     "section": "2048", "agents": {"producer": "agent-1", "art-audio": "42"}, "note": "a=b"},
              f"a game is added as active with the day; --set keeps every value as text, and a.b=value fills in an object: {game}")
        on_disk = json.loads(text_of(shared / "games.json") or "{}")
        check(on_disk == {"games": [game]} and not list(shared.glob("*.part")),
              "the file holds exactly that, and no half-written file is left")
        for args, same in ((("--slug", "paddle-rally", "--name", "Something Else"), "slug"),
                           (("--slug", "another", "--name", "paddle   RALLY"), "name")):
            out, code = tool("games", "check", *args)
            check(code == 0 and out["free"] is False and out["clashes"][0]["same"] == same, f"check finds a clash on the {same}")
            out, code = tool("games", "add", *args)
            check(code == 1 and f"that {same}" in out["message"] and json.loads(text_of(shared / "games.json")) == on_disk,
                  f"add refuses a clash on the {same}, and changes nothing")
        for bad in ("Paddle Rally", "paddle_rally", "paddle-", "paddle--rally", ""):
            out, code = tool("games", "add", "--slug", bad, "--name", f"Game {bad!r}")
            check(code == 1 and "not a slug" in out.get("message", ""), f"add refuses a slug like {bad!r}")
        out, code = tool("games", "check", "--slug", "Not A Slug")
        check(code == 1 and "not a slug" in out.get("message", ""), "check says so too, and does not call it free")
        out, code = tool("games", "add", "--slug", "nameless", "--name", "  ")
        check(code == 1 and "needs a name" in out.get("message", ""), "a game with no name is refused")
        out, code = tool("games", "add", "--slug", "second-game", "--name", "Second Game", "--status", "paused", today="2026-03-02")
        check(code == 0 and out["game"]["status"] == "paused"
              and [g["slug"] for g in tool("games", "list")[0]["games"]] == ["paddle-rally", "second-game"],
              "a second game goes after the first, with the status it was given")
        out, code = tool("games", "set", "paddle-rally", "--status", "paused", "--set", "channel=paddle-rally",
                         "--set", "agents.qa=agent-9")
        game = out.get("game", {})
        check(code == 0 and game.get("status") == "paused" and game.get("channel") == "paddle-rally"
              and game.get("agents") == {"producer": "agent-1", "art-audio": "42", "qa": "agent-9"}
              and game.get("created") == "2026-03-01",
              f"set changes the status and adds to what was there: {game}")
        tool("games", "set", "second-game", "--status", "active")
        check([g["slug"] for g in tool("games", "list", "--status", "active")[0]["games"]] == ["second-game"]
              and [g["slug"] for g in tool("games", "list", "--status", "paused")[0]["games"]] == ["paddle-rally"],
              "the list can be narrowed to one status")
        before = text_of(shared / "games.json")
        refused = [(("set", "no-such-game", "--status", "retired"), "no game has the slug"),
                   (("set", "paddle-rally"), "needs --status, --set or both"),
                   (("set", "paddle-rally", "--set", "novalue"), "takes key=value"),
                   (("set", "paddle-rally", "--set", "a..b=1"), "takes key=value"),
                   (("set", "paddle-rally", "--set", ".=2"), "takes key=value"),
                   (("set", "paddle-rally", "--set", "agents=5"), "holds several values"),
                   (("set", "paddle-rally", "--set", "channel.x=1"), "already holds a value"),
                   (("set", "paddle-rally", "--status", "asleep"), "usage"),
                   (("check",), "needs --slug, --name or both")]
        for fixed in studio_records.FIXED:
            refused += [(("set", "paddle-rally", "--set", f"{fixed}=other"), f'cannot change "{fixed}"'),
                        (("set", "paddle-rally", "--set", f" {fixed} =other"), f'cannot change "{fixed}"'),
                        (("set", "paddle-rally", "--set", f"{fixed}.x=other"), f'cannot change "{fixed}"')]
        for args, said in refused:
            out, code = tool("games", *args)
            check(code != 0 and said in out.get("message", "") and text_of(shared / "games.json") == before,
                  f"games {' '.join(args)!r} is refused and changes nothing: {out.get('message')}")
        check(set(studio_records.FIXED) == {"slug", "name", "status", "created"}, "the slug, name, status and day are what --set may not touch")

        print("== the shared daily quota")
        out, code = tool("quota", "show", "voice", today="2026-03-01")
        check(code == 0 and (out["limit"], out["used"], out["left"]) == (100, 0, 100) and not (shared / "quota.json").exists(),
              "voice starts with the kit's limit and nothing used, and looking makes no file")
        out, code = tool("quota", "book", "voice", 60, "--game", "paddle-rally", "--note", "act one", today="2026-03-01")
        check(code == 0 and (out["used"], out["left"]) == (60, 40) and out["by_game"] == {"paddle-rally": 60}
              and "act one" not in json.dumps(out),
              "a booking is counted under its game, and what it prints carries nobody's notes")
        out, code = tool("quota", "book", "voice", 41, "--game", "second-game", today="2026-03-01")
        check(code == 1 and out["left"] == 40 and "Nothing was booked" in out["message"]
              and tool("quota", "show", "voice", today="2026-03-01")[0]["used"] == 60,
              "a booking past what is left is refused whole, whichever game asks, and says how many are left")
        out, code = tool("quota", "book", "voice", 40, "--game", "second-game", today="2026-03-01")
        check(code == 0 and (out["used"], out["left"]) == (100, 0), "a booking of exactly what is left is taken")
        out, code = tool("quota", "book", "voice", 1, today="2026-03-01")
        check(code == 1 and out["left"] == 0, "and then nothing more that day")
        out, code = tool("quota", "release", "voice", 41, "--game", "second-game", today="2026-03-01")
        check(code == 1 and "has 40 booked today" in out["message"], "a game cannot give back more than it booked")
        out, code = tool("quota", "release", "voice", 15, "--game", "second-game", today="2026-03-01")
        check(code == 0 and (out["used"], out["left"]) == (85, 15) and out["by_game"] == {"paddle-rally": 60, "second-game": 25},
              f"a game gives back what it did not use, and others can book it: {out}")
        out, code = tool("quota", "book", "voice", 5, today="2026-03-02")
        check(code == 0 and (out["used"], out["left"]) == (5, 95), "the next day starts from nothing")
        for action in ("book", "release"):
            for amount in (0, -3):
                out, code = tool("quota", action, "voice", amount, today="2026-03-02")
                check(code == 1 and "1 or more" in out["message"], f"{action} of {amount} is refused")
        out, code = tool("quota", "book", "music", 1, today="2026-03-02")
        check(code == 1 and "no daily limit is set" in out["message"] and "designer" in out["message"],
              "a quota nobody has set a limit for is refused, and the message says whose it is to set")
        out, code = tool("quota", "limit", "music", 3, today="2026-03-02")
        out2, code2 = tool("quota", "book", "music", 3, today="2026-03-02")
        check(code == 0 and out["limit"] == 3 and code2 == 0 and out2["left"] == 0, "a limit can be set, and is used")
        out, code = tool("quota", "limit", "voice", 10, today="2026-03-02")
        check(code == 0 and (out["limit"], out["used"], out["left"]) == (10, 5, 5), "a set limit wins over the kit's own")
        out, code = tool("quota", "limit", "music", 0, today="2026-03-02")
        out2, code2 = tool("quota", "book", "music", 1, today="2026-03-03")
        check(code == 0 and out["limit"] == 0 and code2 == 1 and out2["left"] == 0, "a limit of 0 closes a quota")
        check(tool("quota", "limit", "music", -1)[1] == 1, "a limit below 0 is refused")
        for day in range(3, 20):
            tool("quota", "book", "voice", 1, today=f"2026-03-{day:02d}")
        days = sorted(json.loads(text_of(shared / "quota.json"))["days"])
        check(len(days) == studio_records.KEEP_DAYS and days[0] == "2026-03-06" and days[-1] == "2026-03-19",
              f"only the last {studio_records.KEEP_DAYS} days are kept: {days[0]} to {days[-1]}")
        out, code = tool("quota", "book", "voice", 2, today="2026-03-04")
        check(code == 0 and out["used"] == 2 and "2026-03-19" in json.loads(text_of(shared / "quota.json"))["days"]
              and tool("quota", "show", "voice", today="2026-03-04")[0]["used"] == 2,
              "a booking on a day with later days in the file is still recorded (a clock that ran ahead)")

        print("== several programs at once")
        busy = root / "busy"
        busy.mkdir()
        (busy / "quota.json").write_text(json.dumps({"limits": {"voice": 50}}), encoding="utf-8")
        (busy / ".records.lock").write_text("", encoding="utf-8")  # left from an earlier run: it must not block
        old = time.time() - 600
        os.utime(busy / ".records.lock", (old, old))
        going = [start("quota", "book", "voice", 1, "--game", f"g{i}", folder=busy) for i in range(60)]
        results = [(p.communicate()[0], p.returncode) for p in going]
        taken = sum(1 for _, code in results if code == 0)
        out, _ = tool("quota", "show", "voice", folder=busy)
        check(taken == 50 and out["used"] == 50 and len(out["by_game"]) == 50 and sum(1 for _, c in results if c == 1) == 10,
              f"60 bookings at once against a limit of 50: 50 are taken and counted, 10 refused (taken {taken}, counted {out.get('used')})")
        check(all(json.loads(text)["ok"] == (code == 0) for text, code in results), "each one printed JSON that matches its exit code")
        going = [start("games", "add", "--slug", f"game-{i}", "--name", f"Game {i}", folder=busy) for i in range(20)]
        results = [(p.communicate()[0], p.returncode) for p in going]
        listed = sorted(g["slug"] for g in tool("games", "list", folder=busy)[0]["games"])
        check([c for _, c in results] == [0] * 20 and listed == sorted(f"game-{i}" for i in range(20)),
              f"20 games added at once are all in the list ({len(listed)} there)")
        check(not list(busy.glob("*.part")), "no half-written file is left")

        print("== readers beside writers")
        # On Windows a file cannot be replaced while another program has it open, and
        # the commands that only read take no lock. A writer has to wait, not fail.
        (busy / "quota.json").write_text(json.dumps({"limits": {"voice": 1000}}), encoding="utf-8")
        looker = root / "looker.py"
        # Every helper below ends by itself after two minutes, and is killed when this test ends.
        looker.write_text("import sys, time\nfrom pathlib import Path\n"
                          "p, stop, end = Path(sys.argv[1]), Path(sys.argv[2]), time.time() + 120\n"
                          "while not stop.exists() and time.time() < end:\n    try:\n        p.read_text(encoding='utf-8')\n"
                          "    except Exception:\n        pass\n    time.sleep(0.001)\n", encoding="utf-8")
        lookers = [helper(looker, busy / "quota.json", root / "STOP") for _ in range(2)]
        # And two that read the way the script itself reads, counting what goes wrong.
        careful = root / "careful.py"
        careful.write_text("import sys, time\nsys.path.insert(0, sys.argv[1])\nimport studio_records\nfrom pathlib import Path\n"
                           "p, stop, n, bad, end = Path(sys.argv[2]), Path(sys.argv[3]), 0, [], time.time() + 120\n"
                           "while not stop.exists() and time.time() < end:\n    n += 1\n    try:\n        studio_records.read_quota(p)\n"
                           "    except Exception as e:\n        bad.append(repr(e))\n    time.sleep(0.001)\n"
                           "print(n, len(bad), bad[:1])\n", encoding="utf-8")
        readers = [helper(careful, TOOL.parent, busy / "quota.json", root / "STOP", stdout=subprocess.PIPE, text=True)
                   for _ in range(2)]
        time.sleep(1)
        wrote = [tool("quota", "book", "voice", 1, "--game", "g", folder=busy) for _ in range(120)]
        shown = [start("quota", "show", "voice", folder=busy) for _ in range(12)]
        shown = [(p.communicate()[0], p.returncode) for p in shown]
        (root / "STOP").write_text("", encoding="utf-8")
        [p.wait(timeout=30) for p in lookers]
        read = [p.communicate(timeout=30)[0].split(None, 2) for p in readers]
        check(all(len(r) == 3 and int(r[0]) > 100 and r[1] == "0" for r in read),
              f"two programs reading as the script reads, without a pause, never fail (reads, failures, first): {read}")
        bad = [o.get("message") for o, c in wrote if c != 0]
        check(not bad and tool("quota", "show", "voice", folder=busy)[0]["used"] == 120,
              f"120 bookings all go through while four programs read the file without a pause: {bad[:2]}")
        check(all(c == 0 for _, c in shown) and not list(busy.glob("*.part")),
              "and a program that only looks gets its answer, with no half-written file left")

        print("== a held lock, a damaged file, a folder it cannot write in")
        holder = root / "holder.py"
        holder.write_text("import sys, time\nsys.path.insert(0, sys.argv[1])\nimport studio_records\nfrom pathlib import Path\n"
                          "with studio_records.Lock(Path(sys.argv[2])):\n    Path(sys.argv[3]).write_text('')\n"
                          "    end = time.time() + 60\n"
                          "    while not Path(sys.argv[4]).exists() and time.time() < end:\n        time.sleep(0.02)\n", encoding="utf-8")

        def hold(n):
            """A program that takes the lock and keeps it until LET-GO-<n> appears."""
            p = helper(holder, TOOL.parent, busy, root / f"HELD-{n}", root / f"LET-GO-{n}")
            until = time.time() + 30
            while not (root / f"HELD-{n}").exists() and time.time() < until:
                time.sleep(0.02)
            return p
        p = hold(1)
        waiting = start("quota", "book", "voice", 1, "--game", "g", folder=busy)
        time.sleep(1.5)
        still_waiting = waiting.poll() is None
        (root / "LET-GO-1").write_text("", encoding="utf-8")
        text, code = waiting.communicate(timeout=60)[0], waiting.returncode
        p.wait(timeout=30)
        out = json.loads(text) if text.strip().startswith("{") else {}
        check(still_waiting and code == 0 and out.get("used") == 121,
              f"a change waits for a program that holds the lock, and goes through when it lets go: {text[:120]}")
        patience, studio_records.WAIT = studio_records.WAIT, 1
        p = hold(2)
        out, code = tool("quota", "book", "voice", 1, "--game", "g", folder=busy)
        studio_records.WAIT = patience
        check(code == 1 and "another program has been changing the records" in out["message"] and "Nothing was changed" in out["message"]
              and tool("quota", "show", "voice", folder=busy)[0]["used"] == 121,
              f"when the lock stays held it gives up, says so, and changes nothing: {out.get('message')}")
        p.kill()
        p.wait(timeout=30)
        out, code = tool("quota", "book", "voice", 1, "--game", "g", folder=busy)
        check(code == 0 and out["used"] == 122, "a holder that is killed lets go of the lock")

        wrong = root / "wrong"
        wrong.mkdir()
        shapes = {"games.json": ["{ not json", "[]", '{"games": null}', '{"games": [1]}', '{"games": {"a": 1}}', '{"games": "x"}',
                                 '{"games": [{"slug": "a"}]}', '{"games": [{"slug": 1, "name": "A"}]}'],
                  "quota.json": ["{ not json", '{"limits": []}', '{"limits": {"voice": "100"}}', '{"days": []}', '{"days": null}',
                                 '{"days": {"2026-03-01": []}}', '{"days": {"2026-03-01": null}}',
                                 '{"days": {"2026-03-01": {"voice": [1]}}}', '{"days": {"2026-03-01": {"voice": [{"amount": "3"}]}}}',
                                 '{"days": {"2026-03-01": {"voice": [{"amount": null}]}}}']}
        commands = {"games.json": [("games", "list"), ("games", "check", "--slug", "a"), ("games", "add", "--slug", "b", "--name", "B"),
                                   ("games", "set", "a", "--status", "paused")],
                    "quota.json": [("quota", "show", "voice"), ("quota", "book", "voice", 1), ("quota", "release", "voice", 1),
                                   ("quota", "limit", "voice", 7)]}
        for name, texts in shapes.items():
            for text in texts:
                (wrong / name).write_text(text, encoding="utf-8")
                got = [tool(*c, today="2026-03-01", folder=wrong) for c in commands[name]]
                check(all(code == 1 and str(wrong / name) in out.get("message", "") and "Fix or move the file" in out["message"]
                          for out, code in got) and text_of(wrong / name) == text,
                      f"{name} holding {text} is reported by every command, with no crash, and left as it is: "
                      f"{[o.get('message', '')[:60] for o, c in got if c != 1 or 'Fix or move' not in o.get('message', '')]}")
        (wrong / "games.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"games": [{"slug": "a", "name": "A"}]}).encode())
        check(tool("games", "list", folder=wrong)[0].get("games") == [{"slug": "a", "name": "A"}], "a file saved with a byte-order mark is read")
        (root / "a-file").write_text("", encoding="utf-8")
        started = time.time()
        out, code = tool("games", "add", "--slug", "x", "--name", "X", folder=root / "a-file" / "under")
        check(code == 1 and time.time() - started < 5 and out.get("message", "").strip(),
              f"a shared folder it cannot make is reported at once, with no long wait: {out.get('message', '')[:80]}")

        print("== the folder from the kit's settings")
        (root / "kit.local.json").write_text(json.dumps({"projects_dir": str(root), "shared_dir": str(root / "from-settings")}),
                                             encoding="utf-8")
        r = subprocess.run([PY, str(TOOL), "games", "add", "--slug", "from-settings", "--name", "From Settings"],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
        check(r.returncode == 0 and (root / "from-settings" / "games.json").exists(),
              f"with no --shared, the folder is the one kit.local.json names: {r.stdout[:120]} {r.stderr[:120]}")
        r = subprocess.run([PY, str(TOOL), "games", "set", "from-settings", "--status", "asleep"],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
        check(r.returncode == 2 and r.stdout == "" and "usage" in r.stderr, "a command it cannot make sense of exits 2, with the usage on stderr")

        print("== the roles and skills use it")
        told = {p: " ".join(text_of(p).split()) for folder in ("roles", "skills") for p in (KIT / folder).rglob("*.md")}
        told.update({p: " ".join(text_of(p).split()) for kind in ("roles", "skills")
                     for p in (KIT / "harnesses").glob(f"*/{kind}/**/*.md")})
        told[KIT / "routines.json"] = text_of(KIT / "routines.json")
        named = sorted(str(p.relative_to(KIT)) for p, t in told.items()
                       if any(w in t for w in ("studio_games", "studio_quota", "data tools", "data table", "shared table")))
        check(len(told) > 20 and named == [], f"no role, skill, harness note or routine speaks of OpenBot's tables: {named}")
        gm = told[KIT / "roles" / "game-manager.md"]
        skill = told[KIT / "harnesses" / "openbot" / "skills" / "spin-up-game" / "SKILL.md"]
        art = told[KIT / "roles" / "art-audio.md"]
        check(r"tools\records\studio_records.py" in gm and "games.json" in gm and "games set <slug> --status" in gm
              and not any(" row" in t for t in (gm, skill, told[KIT / "roles" / "art-audio.md"])),
              "the Game Manager's role says where the list is, what changes it, and how a game is marked paused")
        check(all(w in skill for w in ("studio_records.py\" games check --slug", "studio_records.py\" games add --slug",
                                       "studio_records.py\" games set <slug> --status")),
              "the spin-up skill checks for a clash, adds the game, and sets its status, with the script")
        roles = json.loads(text_of(KIT / "routines.json"))["roles"]
        check(len(roles) == 6 and all(f"--set agents.{role}=" in skill for role in roles),
              "the skill's add command names each of the six roles' agents")
        check(r'tools\records\studio_records.py" quota book voice' in art and '"ok": true' in art
              and r'tools\records\studio_records.py" quota release voice' in art
              and art.index("needs the designer's approval") < art.index("quota book voice") and "Only the designer changes" in art,
              "the Art and Audio role asks for approval first, books before a batch, gives back what it did not use, and leaves the limit alone")
        # Each command the role files give has to be one the script takes, flags and
        # all. They are run in the order an agent meets them: check, add, set, then
        # book and give back, then the Game Manager's list and set.
        fill = {"<slug>": "a-game", "<Name>": "A Game", "<repo>": "r", "<worktrees>": "w", "<section>": "s", "<channel>": "c",
                "<agent id>": "id", "<requests>": "3", "<unused>": "1", "{{GAME_SLUG}}": "a-game"}
        given, ran = root / "as-given", []
        for name, text in (("spin-up skill", skill), ("Art and Audio role", art), ("Game Manager role", gm)):
            for line in text.split('studio_records.py"')[1:]:
                words = line.split("`")[0].split(" If it ")[0].split(" It records")[0]
                for mark, value in fill.items():
                    words = words.replace(mark, value)
                args = shlex.split(words.rstrip("."))
                out, code = tool(*args, folder=given)
                ran.append(args[:2])
                check(code == 0 and "<" not in " ".join(args),
                      f"the {name} gives a command the script takes: {' '.join(args)} -> {out.get('message')}")
        check(ran == [["games", "check"], ["games", "add"], ["games", "set"], ["quota", "book"], ["quota", "release"],
                      ["games", "list"], ["games", "set"]], f"and those are the seven commands they give: {ran}")
        check(len(tool("games", "list", folder=given)[0]["games"][0].get("agents", {})) == 6, "the skill's add command records six agents")
    finally:
        for p in helpers:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=30)
        shutil.rmtree(root, ignore_errors=True)

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
