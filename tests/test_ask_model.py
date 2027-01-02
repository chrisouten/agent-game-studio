#!/usr/bin/env python3
"""Dry run of the playtest AI bridge against a stand-in model server. No network, no model.

    py -3 tests/test_ask_model.py

Checks the openai-compatible backend of scaffold/common/tools/ai_player/ask_model.py:
what it sends, what it accepts, and that a bad reply is retried once and then
reported, never passed on as an answer. Then the record it keeps of every
call, in a game's .git folder: what a line holds, what it leaves out, and
that a record it cannot write fails nothing. Needs git for that part.
"""
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
BRIDGE = KIT / "scaffold" / "common" / "tools" / "ai_player" / "ask_model.py"
checks = 0
failures = []
seen = []
replies = []
usage_said = [{"total_tokens": 7}]  # what the stand-in server reports as usage
model_said = ["fake-1"]             # and as the model's name
wait = [0.0]                        # seconds it takes over a reply
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


class FakeModel(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append((self.path, self.headers.get("Authorization"), body))
        status, content = replies.pop(0) if replies else (200, '{"option": "a", "reason": "default"}')
        time.sleep(wait[0])
        raw = json.dumps({"model": model_said[0], "usage": usage_said[0],
                          "choices": [{"message": {"content": content}}]}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def ask(folder, request, env_extra=None, bridge=BRIDGE):
    req, resp = folder / "req.json", folder / "resp.json"
    req.write_text(json.dumps(request), encoding="utf-8")
    resp.unlink(missing_ok=True)
    env = dict(os.environ)
    for name in ("STUDIO_AI_API_KEY", "STUDIO_AI_BASE_URL", "STUDIO_LOCK_RUN"):
        env.pop(name, None)
    env.update(env_extra or {})
    subprocess.run([sys.executable, str(bridge), str(req), str(resp)], env=env, check=True,
                   creationflags=NO_WINDOW)  # no terminal window
    return json.loads(resp.read_text(encoding="utf-8"))


def git(folder, *args):
    return subprocess.run(["git", "-c", "user.name=Dry Run", "-c", "user.email=dry-run@example.invalid", *args],
                          cwd=folder, capture_output=True, text=True, creationflags=NO_WINDOW)


def lines_of(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def the_record(folder, request):
    """The record ask_model.py keeps of its calls. `folder` is a temp folder."""
    print("== the record of a game's playtest model calls")
    sys.path.insert(0, str(BRIDGE.parent))
    import ask_model
    check(ask_model.calls_log() is None, "in the kit's own scaffold the bridge keeps no record: it is at no game's tools/ai_player")
    check(ask_model.tokens({"prompt_tokens": 40, "completion_tokens": 2, "total_tokens": 42}) == (40, 2)
          and ask_model.tokens({"input_tokens": 3, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 90,
                                "output_tokens": 5, "server_tool_use": {"x": 1}}) == (103, 5)
          and ask_model.tokens({"total_tokens": 7}) == (None, None) and ask_model.tokens(None) == (None, None)
          and ask_model.tokens({"prompt_tokens": True, "completion_tokens": -4}) == (None, None),
          "tokens are read in either backend's words, cached input counts as input, and nothing is made up")

    # A game: its repo, and the standing checkout a playtest runs from, each with its own copy of the bridge.
    game, play = folder / "game", folder / "game-worktrees" / "_playtest"
    (game / "tools" / "ai_player").mkdir(parents=True)
    shutil.copy(BRIDGE, game / "tools" / "ai_player" / "ask_model.py")
    made = [git(game, "init", "-q"), git(game, "add", "-A"), git(game, "commit", "-q", "-m", "a game"),
            git(game, "worktree", "add", "--detach", str(play))]
    if not check(all(r.returncode == 0 for r in made), f"git makes a repo and a second checkout of it: {[r.stderr for r in made]}"):
        return
    log = game / ".git" / "studio" / "playtest-calls.jsonl"
    in_play = play / "tools" / "ai_player" / "ask_model.py"

    usage_said[0] = {"prompt_tokens": 40, "completion_tokens": 2, "total_tokens": 42}
    replies[:] = [(200, '{"option": "b", "reason": "it is better"}')]
    wait[0] = 0.4
    # TZ puts the script's own clock seven hours behind UTC, on Windows, macOS and Linux alike. So a line
    # written in local time is caught on any computer, one set to UTC included.
    r = ask(folder, dict(request, system="SECRET-RULES"), {"STUDIO_LOCK_RUN": "playtest-20261228T100000Z",
                                                          "STUDIO_AI_API_KEY": "test-key", "TZ": "XST7"}, bridge=in_play)
    wait[0] = 0.0
    got = lines_of(log)
    line = got[0] if got else {}
    check(r["ok"] and len(got) == 1 and not (play / ".git").is_dir() and not list(play.rglob("playtest-calls.jsonl")),
          "a call from the playtest checkout lands in the one record the game's checkouts share")
    check(line.get("run") == "playtest-20261228T100000Z" and line.get("backend") == "openai-compatible"
          and line.get("model") == "fake-1" and line.get("ok") is True and line.get("attempts") == 1,
          f"the line names the run, the backend and the model, and says how it went: {line}")
    try:
        written = time.mktime(time.strptime(line.get("at", ""), "%Y-%m-%dT%H:%M:%SZ")) - time.mktime(time.gmtime())
    except ValueError:
        written = None
    check(written is not None and abs(written) < 120 and isinstance(line.get("seconds"), float) and 0.4 <= line["seconds"] < 60,
          f"its time is the time now in UTC, and its seconds are how long the call took: {line.get('at')}, {line.get('seconds')}")
    check(line.get("cost_usd", 0) is None and (line.get("tokens_in"), line.get("tokens_out")) == (40, 2)
          and r["cost_usd"] == 0.0, "a server that names no price is recorded with its tokens and no cost, never 0")
    text = log.read_text(encoding="utf-8") if log.is_file() else ""
    check(text and not any(word in text for word in ("SECRET-RULES", "Pick a or b", "it is better", "test-key", "127.0.0.1")),
          "the record holds nothing of the prompt, the answer, the key or the server's address")
    check(git(game, "status", "--porcelain").stdout.strip() == "" and git(play, "status", "--porcelain").stdout.strip() == "",
          "the record leaves both checkouts clean: git never sees it")

    replies[:] = [(200, "I think option b."), (200, '{"option": "a", "reason": "second try"}')]
    r = ask(folder, request, bridge=game / "tools" / "ai_player" / "ask_model.py")
    got = lines_of(log)
    check(r["ok"] and len(got) == 2 and got[1]["attempts"] == 2 and (got[1]["tokens_in"], got[1]["tokens_out"]) == (80, 4)
          and got[1]["run"] == "", "a call that took two tries is one line, with the tokens of both, and no run name outside lock-run")

    usage_said[0] = {"total_tokens": 7}
    replies[:] = [(500, "{}"), (200, '["not", "an", "object"]')]
    r = ask(folder, request, bridge=in_play)
    got = lines_of(log)
    check(not r["ok"] and len(got) == 3 and got[2]["ok"] is False and got[2]["cost_usd"] is None
          and (got[2]["tokens_in"], got[2]["tokens_out"]) == (None, None), "a call with no answer is recorded as failed")
    r = ask(folder, dict(request, backend="telepathy"), bridge=in_play)
    check(not r["ok"] and len(lines_of(log)) == 3, "a call that reached no backend adds no line")

    # Text that comes from outside: the server's word for its model, and the run's name.
    model_said[0] = "C:\\Users\\someone\\models\\llama-3\x07.gguf"
    r = ask(folder, request, {"STUDIO_LOCK_RUN": "play\ttest-" + "x" * 200}, bridge=in_play)
    model_said[0] = "models/fake-2"
    ask(folder, request, bridge=in_play)
    model_said[0] = "fake-1"
    got = lines_of(log)
    check(len(got) == 5 and got[3]["model"] == "llama-3.gguf" and got[3]["run"] == "playtest-" + "x" * 91 and got[4]["model"] == "fake-2"
          and "someone" not in log.read_text(encoding="utf-8"),
          f"a model named by a file's path is kept by its last part, and no field is longer than 100 printable characters: {got[3:]}")
    del got, r
    log.write_text("".join(log.read_text(encoding="utf-8").splitlines(True)[:3]), encoding="utf-8")  # back to three lines

    # Six programs writing at the same moment, as a harness that asks in parallel would. Every line must be there.
    many = ("import sys; sys.path.insert(0, sys.argv[1]); import ask_model; from pathlib import Path; "
            "ask_model.HERE = Path(sys.argv[2]); "
            "[ask_model.record({'backend': 'b'}, {'model': 'm', 'ok': True, 'attempts': 1}, {'cost': 0.01, 'in': 1, 'out': 1}, 1.0) "
            "for _ in range(150)]")
    writers = [subprocess.Popen([sys.executable, "-c", many, str(BRIDGE.parent), str(game / "tools" / "ai_player")],
                                creationflags=NO_WINDOW) for _ in range(6)]
    codes = [w.wait(timeout=120) for w in writers]
    raw = log.read_text(encoding="utf-8").splitlines()
    whole = 0
    for text in raw:
        try:
            whole += json.loads(text).get("model") in ("m", "fake-1")
        except ValueError:
            pass
    check(codes == [0] * 6 and len(raw) == 903 and whole == 903,
          f"six programs writing at once lose no line and break none: {whole} whole lines of {len(raw)}, of 903")
    log.write_text("".join(x + "\n" for x in raw[:3]), encoding="utf-8")
    # A drive that has no locks at all: the line is written at once, with no wait for a turn that cannot come.
    real_lock = (ask_model.msvcrt.locking if ask_model.msvcrt else ask_model.fcntl.flock)

    def no_locks(*a):
        raise OSError(ask_model.errno.ENOLCK, "No locks available")
    try:
        if ask_model.msvcrt:
            ask_model.msvcrt.locking = no_locks
        else:
            ask_model.fcntl.flock = no_locks
        started = time.time()
        ask_model._append(log, '{"note": "no locks"}\n')
        took = time.time() - started
    finally:
        if ask_model.msvcrt:
            ask_model.msvcrt.locking = real_lock
        else:
            ask_model.fcntl.flock = real_lock
    check(took < 0.15 and log.read_text(encoding="utf-8").endswith('{"note": "no locks"}\n'),
          f"on a drive with no locks a line is written at once: {took:.2f} s")
    log.write_text("".join(x + "\n" for x in raw[:3]), encoding="utf-8")
    check(git(game, "status", "--porcelain").stdout.strip() == "", "the lock file beside the record is out of git's sight too")
    for name, text, want in ((".git-none", "not a git file", None), (".git-sep", "gitdir: ../sep-store\n", folder / "sep-store")):
        top = folder / name
        top.mkdir()
        (folder / "sep-store").mkdir(exist_ok=True)
        (top / ".git").write_text(text, encoding="utf-8")
        found = ask_model.git_folder(top)
        check((found is None) if want is None else (found is not None and found.resolve() == want.resolve()),
              f"a .git file that names a folder with no shared one leads to that folder, and one that names nothing to none: {name}")

    # The Claude Code route, with Claude Code stood in for: what it prints, and no process.
    said = {"total_cost_usd": 0.0123, "usage": {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 5},
            "modelUsage": {"claude-fake-1": {}}, "structured_output": {"option": "a", "reason": "x"}}

    class Ran:
        returncode, stderr = 0, ""

        def __init__(self, data):
            self.stdout = json.dumps(data)
    real_run, real_here, real_argv = ask_model.subprocess.run, ask_model.HERE, sys.argv
    os.environ.pop("STUDIO_LOCK_RUN", None)
    try:
        ask_model.HERE = game / "tools" / "ai_player"
        (folder / "req.json").write_text(json.dumps(dict(request, backend="claude-cli", claude="claude")), encoding="utf-8")
        sys.argv = ["ask_model.py", str(folder / "req.json"), str(folder / "resp.json")]
        ask_model.subprocess.run = lambda *a, **k: Ran(said)
        ask_model.main()
        r, got = json.loads((folder / "resp.json").read_text(encoding="utf-8")), lines_of(log)
        check(r["ok"] and abs(r["cost_usd"] - 0.0123) < 1e-9 and len(got) == 4 and got[3]["cost_usd"] == 0.0123
              and (got[3]["tokens_in"], got[3]["tokens_out"]) == (100, 5) and got[3]["model"] == "claude-fake-1"
              and got[3]["backend"] == "claude-cli", f"Claude Code's own cost and tokens are recorded: {got[-1]}")
        ask_model.subprocess.run = lambda *a, **k: Ran({k: v for k, v in said.items() if k != "total_cost_usd"})
        ask_model.main()
        r, got = json.loads((folder / "resp.json").read_text(encoding="utf-8")), lines_of(log)
        check(r["ok"] and r["cost_usd"] == 0.0 and len(got) == 5 and got[4]["cost_usd"] is None,
              "a Claude Code reply that names no cost is recorded as cost not known, and the response still carries a number")
        ask_model.subprocess.run = lambda *a, **k: Ran(dict(said, total_cost_usd=0))
        ask_model.main()
        r, got = json.loads((folder / "resp.json").read_text(encoding="utf-8")), lines_of(log)
        check(r["ok"] and r["cost_usd"] == 0.0 and len(got) == 6 and got[5]["cost_usd"] is None and got[5]["tokens_in"] == 100,
              "a cost of 0 from Claude Code is no cost: it is recorded as not known, with the tokens")

        # A record that cannot be written, and a folder that is no checkout: the decision still comes back.
        blocked = folder / "blocked"
        (blocked / "tools" / "ai_player").mkdir(parents=True)
        (blocked / ".git").mkdir()
        (blocked / ".git" / "studio").write_text("a file where the folder would go", encoding="utf-8")
        loose = folder / "loose" / "tools" / "ai_player"
        loose.mkdir(parents=True)
        ask_model.subprocess.run = lambda *a, **k: Ran(said)
        for where, what in ((blocked / "tools" / "ai_player", "a record that cannot be written"), (loose, "a folder that is no checkout")):
            ask_model.HERE = where
            (folder / "resp.json").unlink()
            ask_model.main()
            r = json.loads((folder / "resp.json").read_text(encoding="utf-8"))
            check(r["ok"] and r["answer"] == {"option": "a", "reason": "x"}, f"{what} fails no call")
        check(ask_model.calls_log() is None and not list((folder / "loose").rglob("*.jsonl")) and len(lines_of(log)) == 6,
              "outside a checkout no record is kept anywhere")
    finally:
        ask_model.subprocess.run, ask_model.HERE, sys.argv = real_run, real_here, real_argv
    git(game, "worktree", "remove", "--force", str(play))  # so the temp folder can go


def report_costs():
    render = runpy.run_path(str(BRIDGE.with_name("fun_report.py")))["render_run"]

    def summary(ai):
        return render(Path("sample.json"), {"ai": ai})[2]

    check(summary({"seconds": 120, "cost_usd": 1.25}).endswith("2 min, $1.25."),
          "the report shows measured time and cost")
    check(summary({}).endswith("time not known, cost not known."),
          "a missing duration or cost is not reported as zero")
    check(summary({"seconds": 0, "cost_usd": 0}).endswith("0 min, $0.00."),
          "reported zeros stay visible")
    check(summary({"seconds": 60}).endswith("1 min, cost not known."),
          "a missing price keeps the measured time")


def main():
    report_costs()
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/v1"
    schema = {"type": "object", "properties": {"option": {"type": "string"}, "reason": {"type": "string"}},
              "required": ["option", "reason"], "additionalProperties": False}
    request = {"backend": "openai-compatible", "base_url": base, "model": "fake-1",
               "system": "You are playing.", "prompt": "Pick a or b.", "schema": schema, "timeout_s": 10}
    with tempfile.TemporaryDirectory(prefix="ags_ai_") as tmp:
        folder = Path(tmp)

        replies[:] = [(200, '{"option": "b", "reason": "it is better"}')]
        r = ask(folder, request)
        path, auth, body = seen[-1]
        check(r["ok"] and r["answer"] == {"option": "b", "reason": "it is better"} and r["attempts"] == 1,
              "a well-formed reply comes back as the answer, first time")
        check(path == "/v1/chat/completions" and auth is None, "it posts to chat/completions, with no key when none is set")
        check(body["model"] == "fake-1" and body["messages"][0] == {"role": "system", "content": "You are playing."}
              and body["messages"][1]["content"] == "Pick a or b.", "the system text and the prompt are sent as given")
        check(body["response_format"]["json_schema"]["schema"] == schema and "reasoning_effort" not in body,
              "the schema is sent as structured output, and effort is not sent unless asked for")
        check(r["model"] == "fake-1" and r["usage"] == {"total_tokens": 7} and r["cost_usd"] == 0.0,
              "the model and usage are reported; no price is made up")

        r = ask(folder, dict(request, effort="high", send_effort=True), {"STUDIO_AI_API_KEY": "test-key"})
        _, auth, body = seen[-1]
        check(auth == "Bearer test-key" and body["reasoning_effort"] == "high",
              "the key comes from the environment, and effort is sent when send_effort is on")

        r = ask(folder, dict(request, api_key_env="MY_OWN_KEY"), {"MY_OWN_KEY": "other-key"})
        check(seen[-1][1] == "Bearer other-key", "api_key_env names the environment variable to read")

        replies[:] = [(200, "I think option b."), (200, '{"option": "a", "reason": "second try"}')]
        before = len(seen)
        r = ask(folder, request)
        check(r["ok"] and r["attempts"] == 2 and r["answer"]["option"] == "a" and len(seen) == before + 2,
              "a reply that is not JSON is asked once more")

        replies[:] = [(500, "{}"), (200, '["not", "an", "object"]')]
        r = ask(folder, request)
        check(not r["ok"] and r["answer"] is None and r["attempts"] == 2 and r["error"],
              "two bad replies end as a failure with a reason, never as an answer")

        r = ask(folder, dict(request, base_url=""))
        check(not r["ok"] and "base_url" in r["error"], "a missing server address is said plainly")

        r = ask(folder, dict(request, backend="telepathy"))
        check(not r["ok"] and "unknown backend" in r["error"] and r["attempts"] == 0, "an unknown backend is named")

        r = ask(folder, dict(request, backend="claude-cli", claude=str(folder / "no-such-claude.exe")))
        check(not r["ok"] and r["attempts"] == 2 and r["error"],
              "a Claude Code install that is not there is a failure with a reason")

        the_record(folder, request)
    server.shutdown()

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
