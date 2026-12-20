#!/usr/bin/env python3
"""Dry run of the security scan and its git hooks, in throwaway repos. No network.

    py -3 tests/test_security_scan.py

Checks tools/security/scan.py (what it catches, what it lets through, that it
never prints a value it found) and tools/security/install_hooks.py (that a real
`git commit` and a real `git push` are stopped).

Every key, address and name below is made up, and is put together at run time
so this file holds none of them and passes the scan itself.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
SCAN = KIT / "tools" / "security" / "scan.py"
INSTALL = KIT / "tools" / "security" / "install_hooks.py"
checks = 0
failures = []

# Made up, and split so that no pattern matches this file.
AT = "@"
FAKE = {
    "anthropic-key": "sk-" + "ant-" + "api03-" + "Ab3dEf6hIj9kLmN0pQrS" * 2,
    "openai-key": "sk-" + "proj-" + "Zx9Yw8Vu7Ts6Rq5Po4Nm3Lk2Ji1Hg0Fe",
    "google-key": "AI" + "za" + "Sy" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q",
    "github-token": "gh" + "p_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "aws-key": "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "slack-token": "xo" + "xb-" + "123456789012-abcdefghijkl",
    "private-key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "url-password": "postgres://" + "admin:" + "hunter2pass" + AT + "db.internal:5432/app",
    "bearer-token": "Authorization: " + "Bearer " + "abcdefghijklmnopqrstuvwxyz012345",
}
PERSON_EMAIL = "jane.q.public" + AT + "realmail.org"
HOME_WIN = "C:" + "\\Users\\" + "janepublic" + "\\Projects\\thing"
HOME_JSON = "C:" + "\\\\Users\\\\" + "janepublic" + "\\\\x"
HOME_MAC = "/" + "Users/" + "janepublic" + "/code"
HOME_LINUX = "/" + "home/" + "janepublic" + "/code"
ASSIGNED = "api_key" + ' = "' + "q7Rt2Lm9Xc4Vb6Nn1Kp8" + '"'
SAFE_LINES = [
    "Co-Authored-By: Someone <noreply" + AT + "anthropic.com>",
    "12345+name" + AT + "users.noreply.github.com",
    "write to someone" + AT + "example.com or tests" + AT + "example.invalid",
    "git clone git" + AT + "github.com:owner/repo.git",
    "C:" + "\\Users\\" + "you" + "\\Projects",
    "/" + "home/" + "runner" + "/work",
    "%USERPROFILE%\\Projects and ~/Projects and $HOME/x",
    'api_key = "<your key here>"',
    'api_key_env = "STUDIO_AI_API_KEY"',
    'token = "{{TOKEN_PLACEHOLDER_VALUE}}"',
    "the key is read from the environment, never from a file",
    "sk-" + "short",
    "https://example.com/path?x=1",
    "a decorator " + AT + "staticmethod and an import " + AT + "scope/pkg",
]


def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  !! FAIL: {msg}")
    return cond


# Started from a parent with no console, a program started without this gets a terminal window of its own.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def run(cmd, cwd, stdin=None, env=None):
    e = dict(os.environ)
    e.pop("STUDIO_SCAN_PRIVATE_TERMS", None)
    e.update(env or {})
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       input=stdin, env=e, creationflags=NO_WINDOW)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def git(repo, *args, **kw):
    return run(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"] + list(args), repo, **kw)


def write(repo, rel, text):
    p = Path(repo) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def make_repo(root, name):
    repo = Path(root) / name
    (repo / "tools" / "security").mkdir(parents=True)
    shutil.copy(SCAN, repo / "tools" / "security" / "scan.py")
    shutil.copy(INSTALL, repo / "tools" / "security" / "install_hooks.py")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Scan Test")
    git(repo, "config", "user.email", "1+scantest" + AT + "users.noreply.github.com")
    write(repo, "README.md", "A throwaway repo.\n")
    return repo


def load_scanner():
    spec = importlib.util.spec_from_file_location("security_scan", SCAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    root = tempfile.mkdtemp(prefix="scan-test-")
    try:
        return body(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def body(root):
    scan = load_scanner()

    # ------------------------------------------------------------ the rules
    print("== what a line of text trips")
    repo = make_repo(root, "unit")

    def rules_for(text):
        s = scan.Scan(repo)
        s.line(text, "here")
        return {f[0] for f in s.findings}, s.findings

    for rule, value in FAKE.items():
        got, found = rules_for("x = " + value)
        check(rule in got, f"{rule} is caught")
        check(all(value not in f[3] for f in found), f"{rule}: the finding does not print the value")
    check("email" in rules_for("contact " + PERSON_EMAIL)[0], "a personal email address is caught")
    check("home-path" in rules_for("open " + HOME_WIN)[0], "a Windows home path is caught")
    check("home-path" in rules_for('{"p": "' + HOME_JSON + '"}')[0], "a home path written as JSON is caught")
    check("home-path" in rules_for("cd " + HOME_MAC)[0], "a macOS home path is caught")
    check("home-path" in rules_for("cd " + HOME_LINUX)[0], "a Linux home path is caught")
    check("assigned-secret" in rules_for(ASSIGNED)[0], "a value assigned to a secret-looking name is caught")
    for text in SAFE_LINES:
        got, _ = rules_for(text)
        check(not got, f"nothing is reported for a harmless line ({sorted(got)}): {text[:40]}")

    print("== files that must never be tracked")
    for name, bad in ((".env", True), ("config/.env.production", True), (".env.example", False),
                      ("kit.local.json", True), ("kit.local.example.json", False), ("deploy/server.pem", True),
                      ("id_ed25519", True), (".claude/settings.local.json", True), ("docs/keys.md", False),
                      ("credentials.json", True), ("src/token_counter.py", False)):
        s = scan.Scan(repo)
        s.path(name)
        check(bool(s.findings) == bad, f"{name} is {'refused' if bad else 'allowed'}")
    s = scan.Scan(repo)
    s.path("notes/" + "janepublic" + AT + "realmail.org" + ".txt")
    check(any(f[0] == "email" for f in s.findings), "an email address in a file's name is caught")

    # ----------------------------------------------------- hooks, end to end
    print("== the installer")
    repo = make_repo(root, "hooked")
    code, out = run([sys.executable, "tools/security/install_hooks.py", "--check"], repo)
    check(code == 1 and '"ok": false' in out, "before installing, --check says the scan is not on")
    code, out = run([sys.executable, "tools/security/install_hooks.py"], repo)
    check(code == 0 and json.loads(out)["ok"], f"the installer runs: {out[:200]}")
    code, out = run([sys.executable, "tools/security/install_hooks.py", "--check"], repo)
    check(code == 0, "after installing, --check passes")
    # A Windows checkout and a Unix one differ only in line endings. That is not a stale install.
    scanner = repo / "tools" / "security" / "scan.py"
    as_unix = scanner.read_bytes().replace(b"\r\n", b"\n")
    scanner.write_bytes(as_unix.replace(b"\n", b"\r\n"))
    code, out = run([sys.executable, "tools/security/install_hooks.py", "--check"], repo)
    check(code == 0, "--check still passes when the scanner has Windows line endings")
    scanner.write_bytes(as_unix + b"# changed\n")
    code, out = run([sys.executable, "tools/security/install_hooks.py", "--check"], repo)
    check(code == 1, "--check fails when the scanner really differs from the installed copy")
    scanner.write_bytes(as_unix)
    terms_file = repo / ".git" / "info" / "security-scan-private.txt"
    check(terms_file.exists(), "an empty private terms list is created inside .git")
    code, out = run([sys.executable, "tools/security/install_hooks.py"], repo)
    check(code == 0, "installing twice is fine")

    print("== a commit")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "First commit")
    check(code == 0, f"a clean commit goes through: {out[-300:]}")
    check("nothing found" in out, "and says it was scanned")

    key = FAKE["anthropic-key"]
    write(repo, "settings.py", f'KEY = "{key}"\n')
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Add settings")
    check(code != 0, "a commit with a key in it is stopped")
    check("anthropic-key" in out and "settings.py:1" in out, "and names the rule and the place")
    check(key not in out, "and does not print the key")
    code, log = git(repo, "log", "--oneline")
    check(log.count("\n") == 1, "nothing was committed")
    git(repo, "rm", "-q", "--cached", "settings.py")
    (repo / "settings.py").unlink()

    write(repo, ".env", "ANYTHING=1\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Add env")
    check(code != 0 and "forbidden-file" in out, "a commit of a .env file is stopped, whatever is in it")
    git(repo, "rm", "-q", "--cached", ".env")
    (repo / ".env").unlink()

    write(repo, "notes.md", "Ask " + PERSON_EMAIL + " about it.\nIt lives in " + HOME_WIN + "\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Add notes")
    check(code != 0 and "[email]" in out and "[home-path]" in out, "a commit with an email and a home path is stopped")
    check(PERSON_EMAIL not in out and "janepublic" not in out, "and prints neither")
    git(repo, "rm", "-q", "--cached", "notes.md")
    (repo / "notes.md").unlink()

    print("== private terms")
    write(repo, "story.md", "The hero of Project Moonbeam Otter saves the day.\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Add story")
    check(code == 0, "with no private terms listed, an ordinary sentence is fine")
    terms_file.write_text("# mine\nMoonbeam Otter\n", encoding="utf-8")
    write(repo, "story2.md", "More about moonbeam otter.\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Add more story")
    check(code != 0 and "private-term" in out, "once listed, a private term stops the commit (any letter case)")
    check("oonbeam otter" not in out.lower(), "and the term is not printed")
    code, out = run([sys.executable, "tools/security/scan.py", "--all"], repo)
    check(code == 1 and "story.md" in out, "--all finds the term in a file committed before it was listed")
    code, out = run([sys.executable, "tools/security/scan.py", "--history"], repo)
    check(code == 1 and "private-term" in out, "--history finds it too")

    print("== the allow list")
    write(repo, ".security-scan-allow", "# The story is public on purpose.\nprivate-term story*.md\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Allow the story")
    check(code == 0, f"an allow line for that rule and path lets it through: {out[-300:]}")
    write(repo, "other.md", "moonbeam otter again\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Other")
    check(code != 0, "the allow line does not cover other files")
    git(repo, "rm", "-q", "--cached", "other.md")
    (repo / "other.md").unlink()
    terms_file.write_text("", encoding="utf-8")

    print("== the email a commit carries")
    write(repo, "a.txt", "a\n")
    git(repo, "add", "-A")
    code, out = git(repo, "-c", "user.email=" + PERSON_EMAIL, "commit", "-q", "-m", "As a person")
    check(code != 0 and "commit-email" in out, "a commit that would carry a personal email is stopped")
    check(PERSON_EMAIL not in out, "and the address is not printed")
    code, out = git(repo, "commit", "-q", "-m", "As no-reply")
    check(code == 0, "the same commit with a no-reply address goes through")

    print("== a push")
    remote = Path(root) / "remote.git"
    run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], root)
    git(repo, "remote", "add", "origin", str(remote))
    code, out = git(repo, "push", "-q", "-u", "origin", "main")
    check(code == 0, f"a clean push goes through: {out[-300:]}")
    check("nothing found" in out, "and says it was scanned")

    # Someone skips the commit hook. The push hook is the second lock.
    gh = FAKE["github-token"]
    write(repo, "ci.yml", f"token: {gh}\n")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "--no-verify", "-m", "Skip the hook")
    check(code == 0, "(a commit made with --no-verify, to stand for a skipped hook)")
    code, out = git(repo, "push", "-q", "origin", "main")
    check(code != 0 and "github-token" in out, "the push of that commit is stopped")
    check(gh not in out, "and the token is not printed")
    # Deleting the file in a later commit does not help: the old commit still carries it.
    git(repo, "rm", "-q", "ci.yml")
    git(repo, "commit", "-q", "-m", "Remove it again")
    code, out = git(repo, "push", "-q", "origin", "main")
    check(code != 0 and "github-token" in out, "removing the key in a later commit does not unblock the push")
    git(repo, "reset", "-q", "--hard", "origin/main")

    write(repo, "b.txt", "b\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "Thanks to " + PERSON_EMAIL)
    code, out = git(repo, "push", "-q", "origin", "main")
    check(code != 0 and "[email]" in out and "message" in out, "an email address in a commit message stops the push")
    git(repo, "reset", "-q", "--hard", "origin/main")

    write(repo, "c.txt", "c\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=" + PERSON_EMAIL, "commit", "-q", "--no-verify", "-m", "Personal author")
    code, out = git(repo, "push", "-q", "origin", "main")
    check(code != 0 and "commit-email" in out, "a commit authored with a personal email stops the push")
    git(repo, "reset", "-q", "--hard", "origin/main")

    git(repo, "checkout", "-q", "-b", "feature")
    write(repo, "d.txt", "key " + FAKE["aws-key"] + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "On a new branch")
    code, out = git(repo, "push", "-q", "origin", "feature")
    check(code != 0 and "aws-key" in out, "a new branch is scanned on its first push")
    code, out = git(repo, "push", "-q", "origin", "--delete", "main")
    check("SECURITY SCAN: STOPPED" not in out, "deleting a remote branch is not treated as a leak")
    git(repo, "checkout", "-q", "main")
    git(repo, "branch", "-q", "-D", "feature")

    print("== binary files")
    (repo / "art.bin").write_bytes(b"\x89PNG\x00\x01\x02tEXtAuthor\x00" + FAKE["anthropic-key"].encode() + b"\x00\xff")
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "Add art")
    check(code != 0 and "anthropic-key" in out and "binary" in out, "a key inside a binary file stops the commit")
    git(repo, "commit", "-q", "--no-verify", "-m", "Add art, hook skipped")
    code, out = git(repo, "push", "-q", "origin", "main")
    check(code != 0 and "anthropic-key" in out, "and stops the push when the commit hook was skipped")
    git(repo, "reset", "-q", "--hard", "origin/main")
    (repo / "store.p12").write_bytes(b"\x00\x01\x02\x03" * 8)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "Add a key store")
    code, out = git(repo, "push", "-q", "origin", "main")
    check(code != 0 and "forbidden-file" in out, "a binary key store is refused on push by its name")
    git(repo, "reset", "-q", "--hard", "origin/main")
    (repo / "plain.bin").write_bytes(bytes(range(256)) * 40)
    git(repo, "add", "-A")
    code, out = git(repo, "commit", "-q", "-m", "A harmless binary file")
    check(code == 0, f"a harmless binary file goes through: {out[-300:]}")

    print("== worktrees and old branches")
    wt = Path(root) / "wt"
    git(repo, "worktree", "add", "-q", str(wt), "-b", "side")
    write(wt, "e.txt", "x " + FAKE["google-key"] + "\n")
    git(wt, "add", "-A")
    code, out = git(wt, "commit", "-q", "-m", "In a worktree")
    check(code != 0 and "google-key" in out, "the hooks cover a worktree of the same clone")
    git(wt, "rm", "-q", "--cached", "e.txt")
    (wt / "e.txt").unlink()
    # A branch that does not have the scanner in it is still scanned, by the copy beside the hooks.
    git(wt, "rm", "-q", "-r", "tools")
    git(wt, "commit", "-q", "-m", "A branch without the scanner")
    check(not (wt / "tools" / "security" / "scan.py").exists(), "(this branch has no scanner file)")
    write(wt, "f.txt", "x " + FAKE["openai-key"] + "\n")
    git(wt, "add", "-A")
    code, out = git(wt, "commit", "-q", "-m", "Key on a branch without the scanner")
    check(code != 0 and "openai-key" in out, "a branch without the scanner is still scanned")

    print("== when the scan cannot run")
    outside = Path(root) / "not-a-repo"
    outside.mkdir()
    code, out = run([sys.executable, str(SCAN), "--all"], outside, env={"GIT_CEILING_DIRECTORIES": str(Path(root).parent)})
    check(code == 2 and "could not run" in out, "outside a git repo the scan fails with exit 2, it does not pass")
    hook = repo / ".git" / "hooks" / "pre-commit"
    (repo / ".git" / "hooks" / "security_scan.py").unlink()
    git(wt, "reset", "-q")
    write(wt, "g.txt", "g\n")
    git(wt, "add", "g.txt")
    code, out = git(wt, "commit", "-q", "-m", "No scanner anywhere")
    check(code != 0 and "scanner is missing" in out, "a commit is stopped when no scanner can be found")
    check(hook.exists(), "(the hook itself is still there)")
    code, out = run([sys.executable, "tools/security/install_hooks.py", "--check"], repo)
    check(code == 1, "and --check reports the install as incomplete")

    print("== a hook someone else wrote")
    repo2 = make_repo(root, "foreign")
    (repo2 / ".git" / "hooks").mkdir(exist_ok=True)
    write(repo2, ".git/hooks/pre-commit", "#!/bin/sh\necho mine\n")
    code, out = run([sys.executable, "tools/security/install_hooks.py"], repo2)
    check(code == 1 and "did not write" in out, "the installer refuses to replace someone else's hook")
    check("echo mine" in (repo2 / ".git" / "hooks" / "pre-commit").read_text(), "and leaves it as it was")
    code, out = run([sys.executable, "tools/security/install_hooks.py", "--force"], repo2)
    check(code == 0, "--force replaces it")

    print("== a hook from before the kit was renamed")
    repo3 = make_repo(root, "renamed")
    (repo3 / ".git" / "hooks").mkdir(exist_ok=True)
    old = repo3 / ".git" / "hooks" / "pre-commit"
    write(repo3, ".git/hooks/pre-commit", "#!/bin/sh\n# studiokit-security-scan: installed by an older kit.\nexit 0\n")
    code, out = run([sys.executable, "tools/security/install_hooks.py"], repo3)
    check(code == 0, f"the installer replaces its own older hook without --force: {out[-300:]}")
    text = old.read_text(encoding="utf-8")
    check("# agent-game-studio-security-scan" in text and "studiokit" not in text,
          "and the new hook carries the new mark only")

    print("== this repo")
    code, out = run([sys.executable, str(SCAN), "--all"], KIT)
    check(code == 0, f"the kit's own tracked files pass the scan: {out[-600:]}")

    print("\n" + "=" * 60)
    print(f"  {checks} checks, {len(failures)} failed")
    for f in failures:
        print(f"  - {f}")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
