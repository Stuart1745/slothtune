"""Shared pieces of the developer scripts in tools/dev (decision 169).

Every script prints one line per step, ``[ OK ]``, ``[WARN]`` or ``[FAIL]`` first, so its output costs few
tokens to read, and exits non-zero when a step failed. Nothing here prints a secret: the page token is
read into memory and only ever sent back to the page's own server.
"""
import os
import re
import subprocess
import sys

DEV = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(DEV)
REPO = os.path.dirname(TOOLS)
FRC = os.path.dirname(REPO)
GH_REPO = "Stuart1745/slothtune"
TAGS = {"ok": "[ OK ]", "warn": "[WARN]", "fail": "[FAIL]", "info": "[INFO]"}


class Steps:
    """Prints a line per step and remembers whether any failed."""

    def __init__(self):
        self.failed = 0
        self.warned = 0

    def line(self, level, text):
        if level == "fail":
            self.failed += 1
        elif level == "warn":
            self.warned += 1
        print(f"{TAGS[level]} {text}", flush=True)

    def done(self, ok_text="Done."):
        if self.failed:
            print(f"{self.failed} step(s) failed.")
            return 1
        if ok_text:
            print(ok_text)
        return 0


def run(argv, cwd=None, env=None, timeout=None, check=False, text=True):
    """Runs a command and returns the CompletedProcess (output captured as UTF-8)."""
    r = subprocess.run(argv, cwd=cwd or REPO, env=env, timeout=timeout, capture_output=True, text=text,
                       encoding="utf-8" if text else None, errors="replace" if text else None)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(argv[:3])}... exited {r.returncode}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r


def git(*args, cwd=None, check=True):
    return run(["git", *args], cwd=cwd, check=check).stdout.strip()


def worktree_root(path=None):
    """The top of the git worktree holding ``path`` (default: the current folder), or None."""
    r = run(["git", "rev-parse", "--show-toplevel"], cwd=path or os.getcwd())
    return os.path.normpath(r.stdout.strip()) if r.returncode == 0 else None


def tail(text, n=12):
    return "\n".join("       " + x for x in (text or "").rstrip().splitlines()[-n:])


DECISION = re.compile(r"[Dd]ecisions?\s+(\d{2,4})(?:\s*(?:-|to|and|,)\s*(\d{2,4}))?")


def highest_decision(texts):
    """The highest decision number named in ``texts`` ("decision 165", "Decisions 170-172"), or 0."""
    best = 0
    for t in texts:
        for a, b in DECISION.findall(t or ""):
            best = max(best, int(a), int(b or 0))
    return best


def py():
    """The Python running this script, for child scripts."""
    return sys.executable
