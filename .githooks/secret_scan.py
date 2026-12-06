"""Block commits that add secrets. Run by .githooks/pre-commit; scans staged changes only.

It checks two things in what is about to be committed:
  1. File names that hold secrets (.env files, Google OAuth client JSON, private keys).
  2. Added lines that look like real credentials (known key formats, or a long random value
     assigned to a *_KEY / *_SECRET / *_TOKEN / *_PASSWORD name).

Matches are reported as file:line and kind only; the value itself is never printed.
A false positive (for example a fake key in a test) can be allowed by putting
`secret-scan: allow` on the same line.

Usage: python secret_scan.py            scan the staged changes (the pre-commit hook)
       python secret_scan.py --all      scan every tracked and new, non-ignored file
"""
from __future__ import annotations

import math
import re
import subprocess
import sys
from pathlib import PurePosixPath

ALLOW_MARKER = "secret-scan: allow"

SECRET_FILE_NAMES = [
    (re.compile(r"^\.env(\..+)?$"), "environment file"),
    (re.compile(r"client_secret.*\.json$", re.I), "Google OAuth client file"),
    (re.compile(r"\.(pem|p12|pfx|jks|keystore)$", re.I), "key or certificate file"),
    (re.compile(r"^id_(rsa|dsa|ecdsa|ed25519)$"), "SSH private key"),
    (re.compile(r"^(credentials|service[-_]account).*\.json$", re.I), "cloud credentials file"),
]
ALLOWED_FILE_NAMES = {".env.example", ".env.sample", ".env.template"}

KNOWN_FORMATS = [
    (re.compile(r"GOCSPX-[A-Za-z0-9_\-]{20,}"), "Google OAuth client secret"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "Google API key"),
    (re.compile(r"\bya29\.[0-9A-Za-z_\-]{20,}"), "Google access token"),
    (re.compile(r"\b1//0[0-9A-Za-z_\-]{30,}"), "Google refresh token"),
    (re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{32,}"), "sk- style API key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"), "GitHub token"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"), "GitHub token"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key"),
    (re.compile(r"\br8_[A-Za-z0-9]{30,}\b"), "Replicate token"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{20,}"), "Slack token"),
    (re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"), "private key"),
]

# NAME=value, NAME: value or "NAME": "value" where NAME ends in a secret-like word.
ASSIGNMENT = re.compile(
    r"""(?ix)
    (?P<name>[A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD))
    ["']?\s*[:=]\s*["']?
    (?P<value>[A-Za-z0-9_\-+/=.]{20,})
    """)
PLACEHOLDER_WORDS = ("example", "test", "fake", "dummy", "sample", "placeholder", "changeme",
                     "your", "xxxx", "secret-value", "never-log", "redacted", "not-a-")


def entropy(value: str) -> float:
    counts = {char: value.count(char) for char in set(value)}
    return -sum(count / len(value) * math.log2(count / len(value)) for count in counts.values())


def looks_random(value: str) -> bool:
    lowered = value.lower()
    if any(word in lowered for word in PLACEHOLDER_WORDS):
        return False
    if value.startswith(("http", "$", "{", "<")) or "{" in value:
        return False
    # Code such as `SecretFilter._redact`, not a value.
    if re.search(r"[A-Za-z_]\.[A-Za-z_]", value):
        return False
    # Readable test values such as `unsplash-access-secret-123`: two or more real words.
    # Random keys and UUID-style keys don't split into words like this.
    segments = re.split(r"[-_]", value)
    if value == value.lower() and sum(part.isalpha() and len(part) >= 3 for part in segments) >= 2:
        return False
    classes = sum(bool(re.search(pattern, value)) for pattern in (r"[a-z]", r"[A-Z]", r"[0-9]"))
    return len(value) >= 20 and classes >= 2 and entropy(value) >= 3.5


def line_findings(line: str) -> list[str]:
    if ALLOW_MARKER in line:
        return []
    found = [kind for pattern, kind in KNOWN_FORMATS if pattern.search(line)]
    if not found:
        for match in ASSIGNMENT.finditer(line):
            if looks_random(match.group("value")):
                found.append(f"random value assigned to {match.group('name').upper()}")
                break
    return found


def file_finding(path: str) -> str | None:
    name = PurePosixPath(path).name
    if name in ALLOWED_FILE_NAMES:
        return None
    for pattern, kind in SECRET_FILE_NAMES:
        if pattern.search(name):
            return kind
    return None


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True,
                          encoding="utf-8", errors="replace").stdout


def staged_additions():
    """Yield (path, line number, added line) for every line added in the staged diff."""
    diff = git("diff", "--cached", "--no-color", "--no-ext-diff", "-U0", "--diff-filter=ACMR")
    path, number = None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            target = line[4:]
            path = target[2:] if target.startswith("b/") else None
        elif line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            number = int(match.group(1)) if match else 0
        elif line.startswith("+") and path is not None:
            yield path, number, line[1:]
            number += 1


def staged_files() -> list[str]:
    return [item for item in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0") if item]


def all_files() -> list[str]:
    tracked = git("ls-files", "-z").split("\0")
    untracked = git("ls-files", "-z", "--others", "--exclude-standard").split("\0")
    return sorted({item for item in tracked + untracked if item})


def scan_all():
    for path in all_files():
        try:
            with open(path, encoding="utf-8") as handle:
                for number, line in enumerate(handle, 1):
                    yield path, number, line.rstrip("\n")
        except (OSError, UnicodeDecodeError):
            continue


def main(argv: list[str]) -> int:
    whole_tree = "--all" in argv
    files = all_files() if whole_tree else staged_files()
    problems = []
    for path in files:
        kind = file_finding(path)
        if kind:
            problems.append(f"{path}  [{kind}: this file must never be committed]")
    for path, number, line in (scan_all() if whole_tree else staged_additions()):
        for kind in line_findings(line):
            problems.append(f"{path}:{number}  [{kind}]")
    if not problems:
        return 0
    print("\nSecret scan: this commit looks like it contains secrets.\n", file=sys.stderr)
    for problem in problems:
        print("  " + problem, file=sys.stderr)
    print("""
How to fix:
  - Keep real values in the root .env (git-ignored). Put only empty names in .env.example.
  - Unstage a secret file:   git restore --staged <file>
  - If a real key was ever pushed or shared, rotate it at the provider.
  - Fake value in a test? Add "secret-scan: allow" on that line.
""", file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except subprocess.CalledProcessError as error:
        print(f"Secret scan could not run git: {error}", file=sys.stderr)
        sys.exit(1)
