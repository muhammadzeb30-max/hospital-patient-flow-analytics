#!/usr/bin/env python3

r"""
verify_setup.py
===============
Verifies that the hospital-patient-flow-analytics GitHub setup was performed correctly.

Run from the project root:

    cd /d C:\Users\aysha\hospital-patient-flow-analytics
    python verify_setup.py

Exit code 0 = all checks passed.
Exit code 1 = at least one FAIL.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
EXPECTED_REMOTE = "https://github.com/muhammadzeb30-max/hospital-patient-flow-analytics.git"
EXPECTED_BRANCH = "main"

REQUIRED_FILES = [
    "README.md",
    ".gitignore",
    ".env.example",
    "requirements.txt",
    "simulator/patient_flow_generator.py",
    "databricks-notebooks/.gitkeep",
    "simulator/.gitkeep",
    "sql-pool-queries/.gitkeep",
]

REQUIRED_ENV_KEYS = [
    "EVENTHUBS_NAMESPACE",
    "EVENT_HUB_NAME",
    "EVENTHUBS_CONNECTION_STRING",
]

PLACEHOLDER_MARKERS = ("your-", "...", "<<", "namespace.servicebus.windows.net")

results = {"pass": 0, "fail": 0, "warn": 0}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def check(label, condition, detail="", warn_only=False):
    if condition:
        results["pass"] += 1
        print(f"  [OK]   {label}" + (f" — {detail}" if detail else ""))
    elif warn_only:
        results["warn"] += 1
        print(f"  [WARN] {label}" + (f" — {detail}" if detail else ""))
    else:
        results["fail"] += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def git(*args):
    """Run a git command in ROOT, return (returncode, stdout, stderr)."""
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def section(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def parse_env_file(path):
    """Return dict of key -> value; ignores blanks and comments."""
    out = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


# ---------------------------------------------------------------------------
# 1. Repository detection
# ---------------------------------------------------------------------------
section("1. Git repository detection")

check("Current folder is the project root", ROOT.name == "hospital-patient-flow-analytics",
      f"cwd = {ROOT}")
check(".git folder exists", (ROOT / ".git").is_dir())
rc, out, err = git("rev-parse", "--is-inside-work-tree")
check("Git recognises this as a working tree", rc == 0 and out == "true", err or out)


# ---------------------------------------------------------------------------
# 2. Required files on disk
# ---------------------------------------------------------------------------
section("2. Required files exist on disk")

for rel in REQUIRED_FILES:
    p = ROOT / rel
    check(f"File exists: {rel}", p.is_file(),
          f"{p.stat().st_size} bytes" if p.is_file() else "missing")

check("Real .env exists locally (contains secrets)", (ROOT / ".env").is_file())


# ---------------------------------------------------------------------------
# 3. Git tracking — critical security check
# ---------------------------------------------------------------------------
section("3. Git tracking (what Git actually commits)")

rc, tracked, _ = git("ls-files")
tracked_files = set(tracked.splitlines())

for rel in REQUIRED_FILES:
    check(f"Tracked by Git: {rel}", rel in tracked_files)

# The most important check: .env must NOT be tracked
check(".env is NOT tracked by Git (secret protected)", ".env" not in tracked_files)
check(".env.example IS tracked by Git (template committed)", ".env.example" in tracked_files)

# .gitignore must actually ignore .env
rc, _, _ = git("check-ignore", "-q", ".env")
check(".gitignore ignores .env (git check-ignore)", rc == 0)


# ---------------------------------------------------------------------------
# 4. Git configuration — branch, remote, commits
# ---------------------------------------------------------------------------
section("4. Git configuration")

rc, branch, _ = git("rev-parse", "--abbrev-ref", "HEAD")
check(f"Current branch is '{EXPECTED_BRANCH}'", branch == EXPECTED_BRANCH,
      f"actual = '{branch}'")

rc, remote_url, _ = git("remote", "get-url", "origin")
check("Remote 'origin' exists", rc == 0, remote_url if rc == 0 else "no remote configured")
check("Remote URL matches your GitHub repo",
      remote_url.rstrip("/") == EXPECTED_REMOTE.rstrip("/"),
      f"actual = {remote_url}")

rc, count, _ = git("rev-list", "--count", "HEAD")
try:
    n = int(count)
except ValueError:
    n = 0
check("At least 3 commits exist (initial + folders + simulator)", n >= 3,
      f"commit count = {n}")

rc, log, _ = git("log", "--oneline", "-5")
if rc == 0 and log:
    print("\n  Last commits:")
    for line in log.splitlines():
        print(f"    {line}")


# ---------------------------------------------------------------------------
# 5. Working tree status
# ---------------------------------------------------------------------------
section("5. Working tree status")

rc, porcelain, _ = git("status", "--porcelain")
if porcelain:
    lines = porcelain.splitlines()
    results["warn"] += 1
    print(f"  [WARN] Working tree has {len(lines)} uncommitted change(s):")
    for line in lines:
        print(f"         {line}")
else:
    results["pass"] += 1
    print("  [OK]   Working tree is clean (all changes committed)")


# ---------------------------------------------------------------------------
# 6. Push verification
# ---------------------------------------------------------------------------
section("6. Push verification (local vs remote)")

rc, upstream, _ = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
if rc != 0:
    check("Upstream tracking branch is set (git push -u origin main)", False,
          "no upstream — push has not been done or -u was omitted")
else:
    check("Upstream tracking branch is set", True, upstream)

    rc, ahead_behind, _ = git("rev-list", "--left-right", "--count", "HEAD...@{u}")
    if rc == 0 and ahead_behind:
        ahead, behind = ahead_behind.split()
        check("Local branch is NOT ahead of remote (push completed)",
              int(ahead) == 0,
              f"ahead={ahead}, behind={behind}")

    # Optional network check — compare with actual remote (may prompt for auth)
    print("\n  Checking with the remote (this may prompt for GitHub credentials)...")
    rc, remote_sha, err = git("ls-remote", "origin", EXPECTED_BRANCH)
    if rc != 0:
        results["warn"] += 1
        print(f"  [WARN] Could not query remote directly: {err.splitlines()[0] if err else 'auth/network'}")
    else:
        remote_sha = remote_sha.split()[0] if remote_sha else ""
        rc2, local_sha, _ = git("rev-parse", "HEAD")
        check("Local HEAD matches remote main (push succeeded)",
              rc2 == 0 and remote_sha == local_sha,
              f"local={local_sha[:8]} remote={remote_sha[:8]}")


# ---------------------------------------------------------------------------
# 7. Python syntax check
# ---------------------------------------------------------------------------
section("7. Python syntax of the simulator")

sim = ROOT / "simulator" / "patient_flow_generator.py"
if sim.is_file():
    rc = subprocess.run(
        [sys.executable, "-m", "py_compile", str(sim)],
        capture_output=True, text=True,
    ).returncode
    check("simulator/patient_flow_generator.py compiles without syntax errors", rc == 0)
else:
    check("simulator/patient_flow_generator.py exists", False, "missing")


# ---------------------------------------------------------------------------
# 8. .env content checks (without revealing secret values)
# ---------------------------------------------------------------------------
section("8. .env content (values are NOT printed)")

env_file = ROOT / ".env"
if env_file.is_file():
    raw_bytes = env_file.read_bytes()
    check(".env has no UTF-8 BOM at start", not raw_bytes.startswith(b"\xef\xbb\xbf"),
          warn_only=True)

    env = parse_env_file(env_file)
    for key in REQUIRED_ENV_KEYS:
        present = key in env and len(env[key]) > 0
        check(f"Key present and non-empty: {key}", present)
        if present:
            val = env[key]
            has_quotes = (val.startswith('"') and val.endswith('"')) or \
                         (val.startswith("'") and val.endswith("'"))
            check(f"  {key} is unquoted", not has_quotes,
                  warn_only=True,
                  detail="quotes will be included in the value" if has_quotes else "")
            is_placeholder = any(m in val for m in PLACEHOLDER_MARKERS)
            check(f"  {key} is filled in (not a placeholder)", not is_placeholder,
                  warn_only=True,
                  detail="value still looks like a placeholder" if is_placeholder else "")
else:
    results["fail"] += 1
    print("  [FAIL] .env file missing — create it with your Azure values")


# ---------------------------------------------------------------------------
# 9. requirements.txt sanity
# ---------------------------------------------------------------------------
section("9. requirements.txt")

req = ROOT / "requirements.txt"
if req.is_file():
    content = req.read_text(encoding="utf-8")
    check("kafka-python listed", "kafka-python" in content)
    check("python-dotenv listed", "python-dotenv" in content)
else:
    check("requirements.txt exists", False)


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
section("SUMMARY")
print(f"  PASS : {results['pass']}")
print(f"  WARN : {results['warn']}")
print(f"  FAIL : {results['fail']}")
print("=" * 72)

if results["fail"] > 0:
    print("\nSetup is NOT complete. Fix the [FAIL] items above and re-run.")
    sys.exit(1)
else:
    print("\nAll checks passed. Your GitHub setup is complete and secure.")
    sys.exit(0)