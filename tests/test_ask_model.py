#!/usr/bin/env python3
"""Dry run of the playtest AI bridge against a stand-in model server. No network, no model.

    py -3 tests/test_ask_model.py

Checks the openai-compatible backend of scaffold/common/tools/ai_player/ask_model.py:
what it sends, what it accepts, and that a bad reply is retried once and then
reported, never passed on as an answer.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
BRIDGE = KIT / "scaffold" / "common" / "tools" / "ai_player" / "ask_model.py"
checks = 0
failures = []
seen = []
replies = []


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
        raw = json.dumps({"model": "fake-1", "usage": {"total_tokens": 7},
                          "choices": [{"message": {"content": content}}]}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def ask(folder, request, env_extra=None):
    req, resp = folder / "req.json", folder / "resp.json"
    req.write_text(json.dumps(request), encoding="utf-8")
    resp.unlink(missing_ok=True)
    env = dict(os.environ)
    env.pop("STUDIO_AI_API_KEY", None)
    env.pop("STUDIO_AI_BASE_URL", None)
    env.update(env_extra or {})
    subprocess.run([sys.executable, str(BRIDGE), str(req), str(resp)], env=env, check=True,
                   creationflags=0x08000000 if sys.platform == "win32" else 0)  # no terminal window
    return json.loads(resp.read_text(encoding="utf-8"))


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/v1"
    schema = {"type": "object", "properties": {"option": {"type": "string"}, "reason": {"type": "string"}},
              "required": ["option", "reason"], "additionalProperties": False}
    request = {"backend": "openai-compatible", "base_url": base, "model": "fake-1",
               "system": "You are playing.", "prompt": "Pick a or b.", "schema": schema, "timeout_s": 10}
    with tempfile.TemporaryDirectory(prefix="studiokit_ai_") as tmp:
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
    server.shutdown()

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
