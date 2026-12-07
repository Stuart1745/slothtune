"""Decision 220 (Stuart 12-05: "can I see the version we are running somewhere on the screen so I know
it's the latest"): which commit this Sloth Tune is running, and whether it is the newest.

Three commits are compared, all read with git on this laptop:
- RUNNING: the checkout's commit when this Sloth Tune started (what the page and the server are running).
- on disk: the checkout's commit now. When it moved on (main was fast-forwarded while it ran), the files
  are newer than what is running: restart to update.
- origin/main as last fetched: when it has commits the checkout lacks, the checkout is behind main.
  ``fetch_later`` fetches it once, in the background, when the server starts (never in tests).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time

from . import paths

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TTL_S = 30.0


def _git(*args, timeout=5.0):
    """git's output, stripped, or None (no git, not a checkout, too slow). The installed app (decision
    263) is no checkout: its version comes from updater.py instead."""
    if paths.FROZEN:
        return None
    try:
        r = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, timeout=timeout,
                           creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _commit(ref="HEAD"):
    """``{"sha", "when", "subject"}`` of a commit, or None."""
    out = _git("log", "-1", "--format=%H%x1f%ct%x1f%s", ref)
    if not out:
        return None
    sha, ct, subject = (out.split("\x1f") + ["", ""])[:3]
    try:
        when = int(ct)
    except ValueError:
        when = None
    return {"sha": sha, "when": when, "subject": subject}


RUNNING = _commit()
_cache = {"at": -1e9, "info": None}
_fetch = {"at": None, "ok": None}
_lock = threading.Lock()


_refreshing = {"on": False}


def info(now=None):
    """What the header shows: ``{"sha", "when", "subject", "branch", "stale", "disk", "behind",
    "fetched_at", "fetch_ok"}``; ``sha`` is None when this isn't a git checkout.

    Decision 247 (12-05: /api/state took 0.5-3 s every 30 s, and the deadman's heartbeats queued behind
    it until the robot let go): never git inside a request once there is an answer. A stale answer is
    returned at once and ONE background thread refreshes it."""
    now = time.monotonic() if now is None else now
    with _lock:
        cached = _cache["info"]
        if cached is not None and now - _cache["at"] < TTL_S:
            return cached
        if cached is not None:
            if not _refreshing["on"]:
                _refreshing["on"] = True
                threading.Thread(target=_refresh, name="buildinfo-refresh", daemon=True).start()
            return cached
    return _refresh(now)


def _refresh(now=None):
    """Asks git, caches the answer, and returns it (the first time in the caller; then in the background)."""
    try:
        return _compute(time.monotonic() if now is None else now)
    finally:
        with _lock:
            _refreshing["on"] = False


def _compute(now):
    run = RUNNING or {}
    disk = _commit()
    behind = None
    if disk and _git("rev-parse", "--verify", "--quiet", "origin/main"):
        n = _git("rev-list", "--count", "HEAD..origin/main")
        behind = int(n) if n and n.isdigit() else None
    out = {"sha": run.get("sha"), "when": run.get("when"), "subject": run.get("subject"),
           "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
           "disk": disk and disk["sha"], "stale": bool(disk and run.get("sha") and disk["sha"] != run["sha"]),
           "behind": behind, "fetched_at": _fetch["at"], "fetch_ok": _fetch["ok"]}
    with _lock:
        _cache.update(at=now, info=out)
    return out


def fetch_later():
    """Fetches origin/main once in the background (read-only: it moves no branch), so "behind main" is
    measured against GitHub's main and not the last fetch. A failure (no internet) only says so."""
    def run():
        ok = _git("fetch", "--quiet", "origin", "main", timeout=30.0) is not None
        _fetch.update(at=time.time(), ok=ok)
        with _lock:
            _cache.update(at=-1e9, info=None)
    threading.Thread(target=run, name="buildinfo-fetch", daemon=True).start()
