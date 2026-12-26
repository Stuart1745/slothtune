"""Decision 462 (Stuart 12-26): the old logs on the roboRIO, listed and deleted to free its storage.

A roboRIO 1 has about half a gigabyte to itself. With no USB stick in it, REVLib's status logger writes a
log of every SPARK to the roboRIO's own storage (``/home/lvuser/logs``), and the robot code's match logs
go there too. Nearly full, logs stop being kept and a deploy can fail (:func:`dslog.storage_low`,
After the match's "The roboRIO's storage is nearly full"). Until now the fix was a person with an SSH
window. This lists that folder and deletes its old logs, after a confirm.

What is never deleted:

* anything but a log (``.wpilog``, ``.revlog``), anything in another folder, and a USB stick's logs
  (``/U/logs`` isn't the roboRIO's storage);
* a log a running program has open (the robot code is writing it), as the roboRIO itself says;
* the newest log of each kind, in case the roboRIO wouldn't say which are open;
* unless asked, a log this laptop has no copy of (After the match copies the newest ones here).

The page never names a file to delete: the server reads the folder again and applies these rules, so
nothing outside them can be asked for.
"""

from __future__ import annotations

import os
import re
import stat

from . import postmatch

RIO_DIR = "/home/lvuser/logs"
KINDS = {".wpilog": "match log", ".revlog": "REV log"}
MB = 1024.0 * 1024.0
# A plain file name: no folder, nothing a shell or a path could read as more than a name.
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.+()\-]{0,200}$")
OPEN_CMD = "ls -l /proc/[0-9]*/fd 2>/dev/null | grep -F -- '-> " + RIO_DIR + "/'"
KEEP_OPEN = "the robot code has it open"
KEEP_NEWEST = "the newest of its kind: the robot code may still be writing it"


def kind_of(name):
    """"match log" or "REV log", or None for anything that isn't a log."""
    return KINDS.get(os.path.splitext(str(name))[1].lower())


def parse_df(text):
    """The megabytes free in ``df -k``'s answer, or None. busybox puts a long device name on a line of
    its own, so the numbers are found by what they are: blocks, used, available."""
    for line in reversed(str(text or "").splitlines()):
        nums = [c for c in line.split() if c.isdigit()]
        if len(nums) >= 3:
            return round(int(nums[2]) / 1024.0, 1)
    return None


def free_mb(ssh):
    """The megabytes free where the logs are, or None when the roboRIO wouldn't say."""
    try:
        _, out = ssh.run("df -k /home/lvuser", timeout=10.0)
    except Exception:  # noqa: BLE001 - the list is still worth showing without it
        return None
    return parse_df(out)


def open_names(ssh):
    """The logs a running program has open, by name, or None when the roboRIO wouldn't say."""
    try:
        _, out = ssh.run(OPEN_CMD, timeout=10.0)
    except Exception:  # noqa: BLE001 - the newest of each kind is kept anyway
        return None
    names = set()
    for line in str(out or "").splitlines():
        if "-> " + RIO_DIR + "/" in line:
            names.add(line.split("-> " + RIO_DIR + "/", 1)[1].replace(" (deleted)", "").strip())
    return names


def laptop_copies(robot):
    """``{name: size}`` of the logs After the match has copied to this laptop for this robot."""
    if not robot:
        return {}
    folder, out = postmatch.cache_dir(robot), {}
    try:
        for name in os.listdir(folder):
            if kind_of(name):
                out[name] = os.path.getsize(os.path.join(folder, name))
    except OSError:
        return {}
    return out


def listing(sftp, have=None, opened=None):
    """The roboRIO's own logs, newest first: ``{"name", "size", "mtime", "kind", "here", "keep"}``.
    ``here``: this laptop has a copy (same name and size). ``keep``: why it is never deleted, or None."""
    try:
        entries = sftp.listdir_attr(RIO_DIR)
    except (OSError, IOError):
        return []
    files = []
    for e in entries:
        kind = kind_of(e.filename)
        if not kind or not NAME.match(e.filename) or stat.S_ISDIR(e.st_mode or 0):
            continue
        files.append({"name": e.filename, "size": int(e.st_size or 0), "mtime": int(e.st_mtime or 0), "kind": kind})
    files.sort(key=lambda f: (-f["mtime"], f["name"]))
    newest = {}
    for f in files:
        newest.setdefault(f["kind"], f["name"])
    for f in files:
        f["here"] = (have or {}).get(f["name"]) == f["size"]
        f["keep"] = (KEEP_OPEN if opened and f["name"] in opened
                     else KEEP_NEWEST if newest[f["kind"]] == f["name"] else None)
    return files


def _mb(files):
    return round(sum(f["size"] for f in files) / MB, 1)


def summary(files, free):
    """What the page shows: the list, the room left, and what each choice would delete."""
    old = [f for f in files if not f["keep"]]
    copied = [f for f in old if f["here"]]
    return {"ok": True, "dir": RIO_DIR, "free_mb": free, "files": files, "total_mb": _mb(files),
            "old": {"n": len(old), "mb": _mb(old)}, "copied": {"n": len(copied), "mb": _mb(copied)},
            "kept": len(files) - len(old)}


def _close(ssh, sftp):
    try:
        sftp.close()
    except Exception:  # noqa: BLE001 - closing never raises
        pass
    ssh.close()


def look(host, robot=None, opener=None):
    """Reads the roboRIO's log folder: nothing on the robot changes."""
    ssh, sftp = (opener or postmatch.open_sftp)(host)
    try:
        return summary(listing(sftp, laptop_copies(robot), open_names(ssh)), free_mb(ssh))
    finally:
        _close(ssh, sftp)


def delete(host, robot=None, uncopied=False, opener=None):
    """Deletes the old logs the rules allow (the module's words): those this laptop has a copy of, and
    with ``uncopied`` the rest of the old ones too. Says what went, what wouldn't, and the room now."""
    ssh, sftp = (opener or postmatch.open_sftp)(host)
    try:
        before = free_mb(ssh)
        gone, failed = [], []
        for f in listing(sftp, laptop_copies(robot), open_names(ssh)):
            if f["keep"] or not (f["here"] or uncopied):
                continue
            try:
                sftp.remove(RIO_DIR + "/" + f["name"])
                gone.append(f)
            except (OSError, IOError) as e:
                failed.append({"name": f["name"], "error": str(e)[:120] or type(e).__name__})
        after = free_mb(ssh)
        out = summary(listing(sftp, laptop_copies(robot), open_names(ssh)), after)
    finally:
        _close(ssh, sftp)
    room = "" if after is None else (f" The roboRIO has {after:g} MB free" + ("." if before is None else f" (it had {before:g} MB)."))
    if gone:
        said = f"Deleted {len(gone)} old log{'s' if len(gone) != 1 else ''}: {_mb(gone):g} MB.{room}"
    elif failed:
        said = "The roboRIO wouldn't delete them."
    else:
        said = "Nothing to delete: no old log fits what was asked for." + room
    if failed:
        said += f" {len(failed)} wouldn't go ({failed[0]['name']}: {failed[0]['error']})."
    out.update(ok=bool(gone) or not failed, deleted=len(gone), freed_mb=_mb(gone), failed=failed,
               free_before_mb=before, message=said)
    if not out["ok"]:
        out["error"] = said
    return out
