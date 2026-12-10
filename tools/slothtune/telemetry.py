"""Sharing logs with the people who build Sloth Tune (decisions 291 and 292, Stuart 12-09).

Off until someone on the team turns it on (Help > Share logs); a student may turn it on. While it is
on, a background thread sends, newest first and a capped amount at a time:

- the UX log (uxlog/<date>.jsonl: clicks and screens, never typed text, decision 210) and the server's
  log (uxlog/server-<date>.log);
- every saved run (runs/*.json);
- the Driver Station's logs (.dslog and .dsevents, in Public Documents\\FRC\\Log Files);
- the robot's configuration files (src/main/deploy/**/*.json of the robot open).

Only the robot's data and how the tool was used: no session record (it names who ran it), no file's
full path (a path holds the Windows user name; a file goes by its own name), no key. The upload
service (tools/telemetry/main.py, Cloud Run in rawr-team-manager) only writes, to a private bucket.

The laptop's ID is a random one made here, not its name. What was sent is remembered by each file's
SHA-256, so nothing goes twice; a file still being written waits until it has been quiet a while.
"""
import glob
import gzip
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import paths

# Cloud Run service slothtune-telemetry, project rawr-team-manager (168691998038), us-central1. Its bucket:
# gs://rawr-team-manager-slothtune-logs (private, public access prevented, objects deleted after 730 days).
# SLOTHTUNE_LOGS_URL: a test's own address, so a check run never sends a real laptop's logs.
ENDPOINT = os.environ.get("SLOTHTUNE_LOGS_URL") or "https://slothtune-telemetry-168691998038.us-central1.run.app/v1/upload"
SETTINGS = paths.data("telemetry.json")
UXLOG = paths.data("uxlog")
RUNS = paths.data("runs")
PUBLIC = os.environ.get("PUBLIC", r"C:\Users\Public")
DS_DIRS = [os.path.join(PUBLIC, "Documents", "FRC", "Log Files"), os.path.join(PUBLIC, "Documents", "FRC", "Log Files", "DSLogs")]
FIRST_WAIT_S = 90          # after the app starts
EVERY_S = 600              # between rounds
QUIET_S = 20 * 60          # a file changed this recently is still being written
AGAIN_S = 2 * 3600         # a file that grew is sent again at most this often
ROUND_BYTES = 60 * 1024 ** 2   # read from disk in one round; the rest waits for the next
FILE_BYTES = 200 * 1024 ** 2   # bigger than this is never sent (its gzip would pass the service's cap)

_lock = threading.Lock()
_settings_lock = threading.Lock()   # the switch and the sent list share one file
_thread = None
_kick = threading.Event()
_status = {"running": False, "last_round": None, "last_sent": None, "sent_round": 0, "waiting": 0, "error": None}


def load(path=None):
    try:
        with open(path or SETTINGS, encoding="utf-8") as fh:
            s = json.load(fh)
    except (OSError, ValueError):
        s = {}
    s.setdefault("enabled", False)          # decision 292: off until a person turns it on
    if not isinstance(s.get("install"), str) or len(s["install"]) != 32:
        s["install"] = uuid.uuid4().hex
    s.setdefault("sent", {})                # key -> {"sha", "t", "size", "mtime"}
    return s


def save(s, path=None):
    path = path or SETTINGS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1)
    os.replace(tmp, path)


def sources(project=None, uxlog=None, runs=None, ds_dirs=None):
    """(kind, key, name, path) for everything that may be sent. ``name`` never holds a folder above
    the file's own (a full path names the Windows user); ``key`` is what was-sent is kept under."""
    out = []
    ux = uxlog or UXLOG
    for p in glob.glob(os.path.join(ux, "*.jsonl")):
        out.append(("uxlog", "uxlog/" + os.path.basename(p), os.path.basename(p), p))
    for p in glob.glob(os.path.join(ux, "server-*.log")):
        out.append(("serverlog", "uxlog/" + os.path.basename(p), os.path.basename(p), p))
    for p in glob.glob(os.path.join(runs or RUNS, "*.json")):
        out.append(("run", "runs/" + os.path.basename(p), os.path.basename(p), p))
    seen = set()
    for d in (DS_DIRS if ds_dirs is None else ds_dirs):
        for ext, kind in (("*.dslog", "dslog"), ("*.dsevents", "dsevents")):
            for p in glob.glob(os.path.join(d, ext)):
                b = os.path.basename(p)
                if b not in seen:
                    seen.add(b)
                    out.append((kind, "ds/" + b, b, p))
    if project is not None:
        deploy = os.path.join(project.path, "src", "main", "deploy")
        robot = safe(project.name)
        for p in glob.glob(os.path.join(deploy, "**", "*.json"), recursive=True):
            rel = os.path.relpath(p, deploy).replace("\\", "/")
            name = safe(f"{robot}__{rel.replace('/', '__')}")
            out.append(("config", f"config/{robot}/{rel}", name, p))
    return out


def safe(s):
    """A name the upload service takes: letters, digits, space . _ ( ) -; anything else becomes _."""
    s = "".join(c if c.isalnum() and c.isascii() or c in " ._()-" else "_" for c in s)
    while ".." in s:            # the service refuses ".." anywhere in a name
        s = s.replace("..", ".")
    s = s.strip(" .") or "file"
    return s[:150] if s[0].isalnum() else ("f" + s)[:150]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def due(items, sent, now):
    """What to send this round, newest first: new, or changed and not sent within AGAIN_S, and quiet
    for QUIET_S (still being written otherwise). Each with its size and mtime."""
    out = []
    for kind, key, name, path in items:
        try:
            st = os.stat(path)
        except OSError:
            continue
        if st.st_size == 0 or st.st_size > FILE_BYTES or now - st.st_mtime < QUIET_S:
            continue
        had = sent.get(key)
        if had and had.get("size") == st.st_size and had.get("mtime") == int(st.st_mtime):
            continue                       # unchanged since it was sent
        if had and now - had.get("t", 0) < AGAIN_S:
            continue
        out.append((st.st_mtime, kind, key, name, path, st.st_size))
    out.sort(reverse=True)
    return [x[1:] for x in out]


GZ_BYTES = 24 * 1024 ** 2      # the service's cap on one upload (tools/telemetry/main.py MAX_BYTES)


class Refused(RuntimeError):
    """The service won't take this one file (400, 413): it is skipped for good, not tried every round."""


def post(kind, name, sha, body, install, version, timeout=60):
    """One file to the upload service. Raises Refused for that file, RuntimeError for anything else."""
    req = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
        "Content-Type": "application/gzip", "User-Agent": "SlothTune-logs", "X-Install": install,
        "X-Kind": kind, "X-Name": name, "X-Sha256": sha, "X-Version": version})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - our own https service
            doc = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            doc = json.loads(e.read() or b"{}")
        except ValueError:
            doc = {}
        msg = f"the log service answered {e.code}: {doc.get('error') or e.reason}"
        raise (Refused if e.code in (400, 413) else RuntimeError)(msg) from None
    if not doc.get("ok"):
        raise RuntimeError(doc.get("error") or "the log service said no")


def one_round(project=None, send=post, settings=None, version=None, now=None):
    """Sends what is due, up to ROUND_BYTES. Returns (sent, waiting). Saves what was sent as it goes."""
    s = settings or load()
    if not s.get("enabled"):
        return 0, 0
    now = time.time() if now is None else now
    if version is None:
        from . import updater
        version = updater.VERSION or "repo"
    todo = due(sources(project), s["sent"], now)
    sent, used = 0, 0
    for i, (kind, key, name, path, size) in enumerate(todo):
        if used and used + size > ROUND_BYTES:
            return sent, len(todo) - i
        # Turned off mid-round (12-10: an off pressed while a round ran was saved over by the round's
        # own copy, still "on"): the switch on disk is read before every file, and wins.
        if settings is None and not load().get("enabled"):
            return sent, 0
        with open(path, "rb") as fh:
            raw = fh.read()
        sha = hashlib.sha256(raw).hexdigest()
        st = os.stat(path)
        rec = {"sha": sha, "t": now, "size": st.st_size, "mtime": int(st.st_mtime)}
        if (s["sent"].get(key) or {}).get("sha") != sha:
            body = gzip.compress(raw, 6)
            try:
                if len(body) > GZ_BYTES:
                    raise Refused("too big to send")
                send(kind, name, sha, body, s["install"], version)
                sent += 1
            except Refused as e:
                rec["skipped"] = str(e)[:120]
        s["sent"][key] = rec
        used += size
        if settings is None:
            remember(key, rec)
    return sent, 0


def remember(key, rec, path=None):
    """Adds one file to what was sent, keeping the switch as it is on disk now (a person may have just
    turned it off)."""
    with _settings_lock:
        fresh = load(path)
        fresh["sent"][key] = rec
        save(fresh, path)


def status():
    s = load()
    with _lock:
        out = dict(_status)
    out.update(enabled=s["enabled"], install=s["install"], files=len(s["sent"]))
    return out


def set_enabled(on, path=None):
    with _settings_lock:
        s = load(path)
        s["enabled"] = bool(on)
        save(s, path)
    if on:
        _kick.set()
    return status()


def start(project_of):
    """The background sender: a round FIRST_WAIT_S after start, then every EVERY_S, and at once when
    sharing is turned on. ``project_of()`` is the robot open now."""
    global _thread
    if _thread is not None:
        return

    def run():
        _kick.wait(FIRST_WAIT_S)
        while True:
            _kick.clear()
            if load().get("enabled"):
                with _lock:
                    _status.update(running=True)
                try:
                    n, waiting = one_round(project_of())
                    with _lock:
                        _status.update(last_round=time.time(), sent_round=n, waiting=waiting, error=None,
                                       **({"last_sent": time.time()} if n else {}))
                except Exception as e:  # noqa: BLE001 - no internet, the service down: say so, try later
                    with _lock:
                        _status.update(last_round=time.time(), error=str(e)[:200])
                finally:
                    with _lock:
                        _status.update(running=False)
            _kick.wait(EVERY_S)
    _thread = threading.Thread(target=run, name="share-logs", daemon=True)
    _thread.start()
