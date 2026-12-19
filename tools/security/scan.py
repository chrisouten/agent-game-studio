#!/usr/bin/env python3
"""The security scan: no key and no personal information leaves this computer.

It runs before every commit and before every push (tools/security/install_hooks.py
puts it in git's hooks) and again on GitHub for every push and pull request.

    py -3 tools/security/scan.py --staged           what is about to be committed
    py -3 tools/security/scan.py --push             commits about to be pushed (reads git's pre-push lines on stdin)
    py -3 tools/security/scan.py --all              every tracked file, as it is now
    py -3 tools/security/scan.py --history [range]  every commit reachable from HEAD, or in a range such as
                                                    origin/main..HEAD: added lines, messages and author emails

What it looks for:

  keys          the formats of well-known API keys and tokens, private key blocks,
                passwords inside URLs, and "secret = 'long value'" assignments
  personal      email addresses, and paths that name a user's home folder
                (C:\\Users\\<name>, /Users/<name>, /home/<name>)
  private terms your own list of words that must never be published: your user
                name, real name, private project names. One per line in
                <repo>/.git/info/security-scan-private.txt. That file lives inside
                .git, so it cannot be committed and it is shared by every worktree.
  files         files that should never be tracked: .env, kit.local.json, key
                files, anything under .claude/
  identity      the author and committer email of every commit. Only a no-reply
                address is allowed, because a commit's email is public for ever.

A finding prints the rule, the place and a masked excerpt, never the value itself:
the output of this script ends up in terminals and in public CI logs.

A false alarm is silenced in .security-scan-allow at the top of the repo, one
"<rule> <path glob>" per line, so every exception is visible in review. There is
no flag to skip the scan, on purpose.

Exit code 0 = clean, 1 = findings, 2 = the scan could not run. A scan that could
not run counts as a failure: the hooks stop the commit or push.

Standard library only. Python 3.9 or newer.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

ZERO = "0" * 40
MAX_BYTES = 5_000_000  # larger files are not text anyone reads; they are named, not scanned
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

# ------------------------------------------------------------------------ rules
# (id, what it is, pattern). The patterns are written so that none matches its own
# source text, which lets this file pass its own scan.
KEY_RULES = [
    ("anthropic-key", "an Anthropic API key", r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    ("openai-key", "an OpenAI-style API key", r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{32,}"),
    ("google-key", "a Google API key", r"\bAIza[0-9A-Za-z_\-]{35}"),
    ("github-token", "a GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})"),
    ("slack-token", "a Slack token", r"\bxox[abeprs]-[A-Za-z0-9\-]{10,}"),
    ("slack-webhook", "a Slack webhook address", r"hooks\.slack\.com/services/T[A-Za-z0-9_/]{20,}"),
    ("discord-webhook", "a Discord webhook address", r"discord(?:app)?\.com/api/webhooks/\d{6,}/[A-Za-z0-9_\-]{20,}"),
    ("aws-key", "an AWS access key id", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("stripe-key", "a Stripe live key", r"\b[sr]k_live_[A-Za-z0-9]{16,}"),
    ("huggingface-token", "a Hugging Face token", r"\bhf_[A-Za-z0-9]{30,}"),
    ("private-key", "a private key block", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("jwt", "a signed web token", r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    ("bearer-token", "a bearer token", r"\bBearer\s+[A-Za-z0-9_\-.=]{24,}"),
    ("url-password", "a password inside a URL", r"\b[a-z][a-z0-9+.\-]*://[^/\s:@\"'<>{}$]+:[^/\s:@\"'<>{}$]{3,}@[A-Za-z0-9]"),
]
# name = "value" where the name says secret and the value looks like one.
ASSIGNED = re.compile(
    r"""(?ix)
    (?<![A-Za-z0-9_])
    (?:api[_-]?key|apikey|secret|client[_-]?secret|access[_-]?token|auth[_-]?token|token|passwd|password|pwd)
    (?![A-Za-z0-9_])
    ["']?\s*[:=]\s*
    ["']([^"'\s]{16,})["']
    """)
EMAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+\-]*@[A-Za-z0-9][A-Za-z0-9.\-]*\.[A-Za-z]{2,}")
# Addresses that identify nobody.
SAFE_EMAIL = re.compile(
    r"""(?ix)^(?:
        .+@users\.noreply\.github\.com
      | noreply@(?:github|anthropic)\.com
      | git@[a-z0-9.\-]+                      # an SSH remote, not a mailbox
      | .+@(?:[a-z0-9\-]+\.)*example\.(?:com|org|net)
      | .+@[a-z0-9.\-]+\.(?:invalid|example|test|localhost)
    )$""")
# A home folder with a real-looking name in it. JSON writes each backslash twice.
HOME_PATHS = [
    re.compile(r"(?i)\b[a-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)([^\\/\s\"'<>|*?%{}$`,;:)\]]+)"),
    re.compile(r"(?<![A-Za-z0-9_.\-])/(?:Users|home)/([A-Za-z0-9._\-]+)"),
]
PLACEHOLDER_NAMES = {
    "you", "your-name", "yourname", "your_name", "name", "user", "username", "user-name", "me",
    "someone", "somebody", "example", "public", "default", "shared", "all users",
    "runner", "runneradmin", "vsts", "ubuntu", "root", "git",  # CI machines and service accounts
}
# Files that have no business in a repo, whatever is in them.
FORBIDDEN_FILES = [
    (".env", "an environment file, which is where keys live"),
    (".env.*", "an environment file, which is where keys live"),
    ("kit.local.json", "this computer's own settings"),
    ("*.pem", "a key or certificate file"), ("*.key", "a key file"), ("*.pfx", "a key store"),
    ("*.p12", "a key store"), ("*.jks", "a key store"), ("*.keystore", "a key store"),
    ("id_rsa*", "an SSH key"), ("id_dsa*", "an SSH key"), ("id_ecdsa*", "an SSH key"), ("id_ed25519*", "an SSH key"),
    ("credentials.json", "a credentials file"), ("service-account*.json", "a credentials file"),
    (".npmrc", "a package manager login file"), (".pypirc", "a package manager login file"),
    (".netrc", "a login file"), ("security-scan-private.txt", "your private terms list"),
]
ALLOWED_ENV_FILES = (".env.example", ".env.sample", ".env.template")
FORBIDDEN_FOLDERS = [(".claude", "an agent's local folder"), (".ssh", "SSH keys"), (".aws", "cloud logins"),
                     (".gnupg", "signing keys")]

COMPILED = [(rid, what, re.compile(p)) for rid, what, p in KEY_RULES]
READABLE = re.compile(rb"[\x20-\x7e]{8,}")


class CannotRun(Exception):
    pass


# -------------------------------------------------------------------------- git
def git(args, cwd=None, check=True, raw=False, stdin=None):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, input=stdin, creationflags=NO_WINDOW)
    except OSError as e:
        raise CannotRun(f"git could not be started: {e}")
    if check and r.returncode != 0:
        raise CannotRun(f"git {' '.join(args[:3])} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout if raw else r.stdout.decode("utf-8", "replace")


def have_commit(top, sha):
    return subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=str(top), capture_output=True,
                          creationflags=NO_WINDOW).returncode == 0


def repo_top():
    return Path(git(["rev-parse", "--show-toplevel"]).strip())


def common_dir(top):
    p = Path(git(["rev-parse", "--git-common-dir"], cwd=str(top)).strip())
    return p if p.is_absolute() else (top / p)


# ---------------------------------------------------------------- local settings
def private_terms(top):
    """The user's own words that must never be published. Never tracked."""
    paths = [common_dir(top) / "info" / "security-scan-private.txt"]
    if os.environ.get("STUDIO_SCAN_PRIVATE_TERMS"):
        paths.append(Path(os.environ["STUDIO_SCAN_PRIVATE_TERMS"]))
    terms = []
    for p in paths:
        try:
            lines = p.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            continue
        for ln in lines:
            ln = ln.strip()
            if len(ln) >= 3 and not ln.startswith("#"):
                terms.append(ln.lower())
    return sorted(set(terms), key=len, reverse=True)


def allow_list(top):
    """[(rule, path glob)] from .security-scan-allow. Every exception is in the repo, in review."""
    out = []
    try:
        lines = (top / ".security-scan-allow").read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return out
    for ln in lines:
        ln = ln.split("#", 1)[0].strip()
        parts = ln.split(None, 1)
        if len(parts) == 2:
            out.append((parts[0], parts[1].strip().replace("\\", "/")))
    return out


# --------------------------------------------------------------------- findings
def mask(value):
    """Enough to recognise the place, never enough to use or to identify anyone."""
    value = value.strip()
    if len(value) <= 4:
        return "*" * len(value)
    return value[:3] + "*" * min(len(value) - 3, 12) + f" ({len(value)} characters)"


class Scan:
    def __init__(self, top):
        self.top = top
        self.terms = private_terms(top)
        self.allow = allow_list(top)
        self.findings = []
        self.seen = set()

    def allowed(self, rule, path):
        path = (path or "").replace("\\", "/")
        return any(r in (rule, "*") and fnmatch.fnmatch(path, g) for r, g in self.allow)

    def add(self, rule, what, where, path="", excerpt=""):
        if self.allowed(rule, path):
            return
        key = (rule, where, excerpt)
        if key not in self.seen:
            self.seen.add(key)
            self.findings.append((rule, what, where, excerpt))

    # ---- one line of text
    def line(self, text, where, path="", strict=False):
        """strict: the text came out of a binary file, where short or loose patterns match by accident."""
        if len(text) > 20_000:  # minified or generated: scan a sane slice, never hang on it
            text = text[:20_000]
        for rid, what, rx in COMPILED:
            for m in rx.finditer(text):
                self.add(rid, what, where, path, mask(m.group(0)))
        for m in ASSIGNED.finditer("" if strict else text):
            v = m.group(1)
            # A real secret mixes letters and digits; a placeholder or a name does not.
            if re.search(r"[A-Za-z]", v) and re.search(r"\d", v) and not re.search(r"[{}<>$%]|\*{3}|x{6}|\.\.\.", v, re.I):
                self.add("assigned-secret", "a value assigned to a secret-looking name", where, path, mask(v))
        for m in EMAIL.finditer("" if strict else text):
            if not SAFE_EMAIL.match(m.group(0)):
                self.add("email", "an email address", where, path, mask(m.group(0)))
        for rx in HOME_PATHS:
            for m in rx.finditer(text):
                name = m.group(1).strip(".")
                if name and name.lower() not in PLACEHOLDER_NAMES and not name.startswith(("<", "[")):
                    self.add("home-path", "a path that names a user's home folder", where, path, mask(name))
        if self.terms:
            low = text.lower()
            for t in self.terms:
                if t in low and not (strict and len(t) < 5):
                    self.add("private-term", "one of your private terms", where, path, mask(t))

    def text(self, blob, path, label=None):
        if b"\0" in blob[:8000]:
            # Binary: look inside the readable runs, which is where image metadata and embedded strings are.
            for m in READABLE.finditer(blob):
                self.line(m.group(0).decode("ascii"), f"{label or path} (inside a binary file, at byte {m.start()})",
                          path, strict=True)
            return
        for n, ln in enumerate(blob.decode("utf-8", "replace").splitlines(), 1):
            self.line(ln, f"{label or path}:{n}", path)

    # ---- a file's name
    def path(self, path, where=None):
        where = where or path
        norm = path.replace("\\", "/")
        name = norm.rsplit("/", 1)[-1]
        self.line(norm, f"{where} (the file's name)", norm)
        for folder, what in FORBIDDEN_FOLDERS:
            if folder in norm.split("/")[:-1]:
                self.add("forbidden-file", f"a file inside {folder}/ ({what})", where, norm)
        if name.lower() in ALLOWED_ENV_FILES:
            return
        for glob, what in FORBIDDEN_FILES:
            if fnmatch.fnmatch(name.lower(), glob):
                self.add("forbidden-file", f"{what} must not be tracked", where, norm)
                break

    def identity(self, role, name, email, where):
        if not SAFE_EMAIL.match(email or ""):
            self.add("commit-email", f"the commit's {role} email is not a no-reply address", where, "", mask(email or ""))
        self.line(name or "", f"{where} ({role} name)")


# ------------------------------------------------------------------------ modes
def scan_staged(s):
    names = git(["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"], cwd=str(s.top)).split("\0")
    for p in filter(None, names):
        s.path(p)
        blob = git(["show", f":{p}"], cwd=str(s.top), raw=True, check=False)
        if len(blob) <= MAX_BYTES:
            s.text(blob, p)
    for role, var in (("author", "GIT_AUTHOR_IDENT"), ("committer", "GIT_COMMITTER_IDENT")):
        ident = git(["var", var], cwd=str(s.top), check=False).strip()
        m = re.match(r"^(.*) <([^>]*)> \d+ [+-]\d+$", ident)
        if not m:
            s.add("commit-email", f"git has no usable {role} identity set", "your git config")
        else:
            s.identity(role, m.group(1), m.group(2), "your git config (git config user.email)")
    return len([n for n in names if n])


def scan_all(s):
    names = [n for n in git(["ls-files", "-z"], cwd=str(s.top)).split("\0") if n]
    for p in names:
        s.path(p)
        blob = git(["show", f":{p}"], cwd=str(s.top), raw=True, check=False)
        if len(blob) <= MAX_BYTES:
            s.text(blob, p)
    return len(names)


def scan_commits(s, shas):
    for sha in shas:
        short = sha[:8]
        meta = git(["show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", sha], cwd=str(s.top)).split("\0", 4)
        if len(meta) == 5:
            s.identity("author", meta[0], meta[1], f"commit {short}")
            s.identity("committer", meta[2], meta[3], f"commit {short}")
            for n, ln in enumerate(meta[4].splitlines(), 1):
                s.line(ln, f"commit {short} message:{n}")
        # -m with --first-parent: a merge is scanned for what it brought into this branch.
        what = ["--format=", "--no-color", "--no-ext-diff", "--no-renames", "-m", "--first-parent", "--diff-filter=ACMR"]
        stat = git(["-c", "core.quotepath=false", "show", "--numstat", "-z"] + what + [sha], cwd=str(s.top))
        for entry in filter(None, stat.split("\0")):
            parts = entry.lstrip("\n").split("\t", 2)
            if len(parts) != 3:
                continue
            added, _, name = parts
            s.path(name, f"commit {short}: {name}")
            if added == "-":  # binary: the diff has no lines for it, so open the file as it was committed
                blob = git(["show", f"{sha}:{name}"], cwd=str(s.top), raw=True, check=False)
                if len(blob) <= MAX_BYTES:
                    s.text(blob, name, f"commit {short}: {name}")
        diff = git(["-c", "core.quotepath=false", "show", "-U0"] + what + [sha], cwd=str(s.top), raw=True)
        path, line_no = "", 0
        for raw in diff.split(b"\n"):
            if raw.startswith(b"+++ "):
                name = raw[4:].decode("utf-8", "replace").strip()
                path = "" if name == "/dev/null" else (name[2:] if name.startswith("b/") else name).strip('"')
            elif raw.startswith(b"@@"):
                m = re.match(rb"@@ -\S+ \+(\d+)", raw)
                line_no = int(m.group(1)) if m else 0
            elif raw.startswith(b"+") and path:
                if b"\0" not in raw:
                    s.line(raw[1:].decode("utf-8", "replace"), f"commit {short}: {path}:{line_no}", path)
                line_no += 1
    return len(shas)


def scan_history(s, rev_range):
    shas = git(["rev-list"] + (rev_range.split() if rev_range else ["HEAD"]), cwd=str(s.top)).split()
    return scan_commits(s, shas)


def scan_push(s, lines):
    """git's pre-push lines: <local ref> <local sha> <remote ref> <remote sha>."""
    shas, seen = [], set()
    for ln in lines:
        parts = ln.split()
        if len(parts) != 4:
            continue
        _, local_sha, _, remote_sha = parts
        if set(local_sha) == {"0"}:
            continue  # deleting a remote branch sends nothing
        known = set(remote_sha) != {"0"} and have_commit(s.top, remote_sha)
        # A new branch, or a remote commit this clone has never seen: everything no remote has yet.
        args = [f"{remote_sha}..{local_sha}"] if known else [local_sha, "--not", "--remotes"]
        for sha in git(["rev-list"] + args, cwd=str(s.top)).split():
            if sha not in seen:
                seen.add(sha)
                shas.append(sha)
    return scan_commits(s, shas)


# ------------------------------------------------------------------------- main
def report(s, what, count):
    if not s.findings:
        note = "" if s.terms else " (no private terms list on this computer)"
        print(f"security scan: {what}: {count} checked, nothing found{note}.")
        return 0
    out = sys.stderr
    print(f"\nSECURITY SCAN: STOPPED. {len(s.findings)} finding(s) in {what}.\n", file=out)
    for rule, desc, where, excerpt in s.findings:
        print(f"  [{rule}] {desc}", file=out)
        print(f"      {where}" + (f"    {excerpt}" if excerpt else ""), file=out)
    print("\nNothing was committed or pushed. Take the value out, then try again.\n"
          "If a key was ever written to a file, treat it as leaked: revoke it and make a new one.\n"
          "If this is a false alarm, add a line to .security-scan-allow (\"<rule> <path glob>\") and say why\n"
          "in the commit. Do not bypass the scan.", file=out)
    return 1


def main():
    ap = argparse.ArgumentParser(description="Scan for keys and personal information before anything is published.")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--push", action="store_true")
    mode.add_argument("--all", action="store_true")
    mode.add_argument("--history", nargs="?", const="", default=None, metavar="RANGE")
    args, _ = ap.parse_known_args()
    try:
        s = Scan(repo_top())
        if args.staged:
            return report(s, "what is staged for this commit", scan_staged(s))
        if args.push:
            return report(s, "the commits being pushed", scan_push(s, sys.stdin.read().splitlines()))
        if args.all:
            return report(s, "every tracked file", scan_all(s))
        return report(s, "the commit history" + (f" ({args.history})" if args.history else ""),
                      scan_history(s, args.history))
    except CannotRun as e:
        print(f"SECURITY SCAN: could not run, so nothing goes out. {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
