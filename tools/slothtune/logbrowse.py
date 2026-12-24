"""Browsing this laptop's folders for match logs (Stuart 12-10: "when pulling up logs I would like the
ability to browse for the logs on the computer not just be forced to type in a log on a string").

The page can't open Windows' own file dialog (a browser never hands a page a real path, and the
installed app leaves tkinter out), so the server lists one folder at a time: its sub-folders, the
.wpilog and .revlog files in it, and the places logs usually are. It reads names only, never a file's
contents, and lists nothing the laptop's own user couldn't open.
"""

from __future__ import annotations

import os
import sys

LOG_EXT = (".wpilog", ".wpilogxz", ".revlog")
MAX_DIRS = 400
MAX_LOGS = 200


def _drives():
    """Windows drive letters that exist, each with whether it is removable (a USB stick), without
    touching an empty card reader or DVD drive."""
    if sys.platform != "win32":
        return []
    try:
        import ctypes

        k32 = ctypes.windll.kernel32
        mask = k32.GetLogicalDrives()
    except (AttributeError, OSError):
        return []
    out = []
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            kind = k32.GetDriveTypeW(root)   # 2 removable, 3 fixed, 4 network, 5 CD
            if kind in (2, 3, 4):
                out.append((root, kind == 2))
    return out


def places(home=None, public=None):
    """Where logs usually are, the ones that exist: the Driver Station's logs, Downloads (where
    AdvantageScope saves the logs it downloads from the robot), Desktop, Documents, then every drive,
    USB sticks named as such (a roboRIO's USB stick holds its logs in ``logs``)."""
    home = home or os.path.expanduser("~")
    public = public or os.environ.get("PUBLIC") or r"C:\Users\Public"
    cands = [("Driver Station logs", os.path.join(public, "Documents", "FRC", "Log Files")),
             ("Downloads", os.path.join(home, "Downloads")),
             ("Desktop", os.path.join(home, "Desktop")),
             ("Desktop (OneDrive)", os.path.join(home, "OneDrive", "Desktop")),
             ("Documents", os.path.join(home, "Documents"))]
    out = [{"label": label, "path": p} for label, p in cands if os.path.isdir(p)]
    for root, usb in _drives():
        out.append({"label": ("USB stick " if usb else "Drive ") + root.rstrip("\\"), "path": root})
    return out


def listing(folder, home=None):
    """One folder: ``{"ok", "folder", "parent", "dirs", "logs", "more"}``; an empty ``folder`` is the
    home folder. ``parent`` is None at a drive's top."""
    folder = os.path.abspath(os.path.expanduser(folder or home or "~"))
    if not os.path.isdir(folder):
        return {"ok": False, "error": "Not a folder: " + folder}
    try:
        names = os.listdir(folder)
    except OSError as e:
        return {"ok": False, "error": f"Can't open {folder}: {e.strerror or e}"}
    dirs, logs = [], []
    for name in sorted(names, key=str.lower):
        if name.startswith((".", "$")):
            continue
        full = os.path.join(folder, name)
        try:
            if os.path.isdir(full):
                dirs.append(name)
            elif name.lower().endswith(LOG_EXT):
                logs.append({"name": name, "size": os.path.getsize(full), "mtime": os.path.getmtime(full)})
        except OSError:
            continue
    logs.sort(key=lambda f: -f["mtime"])
    parent = os.path.dirname(folder.rstrip("\\/")) if folder.rstrip("\\/") != os.path.splitdrive(folder)[0] else None
    if parent is not None and (parent == folder or not parent):
        parent = None
    if parent and parent.endswith(":"):
        parent += "\\"
    return {"ok": True, "folder": folder, "parent": parent, "dirs": dirs[:MAX_DIRS], "logs": logs[:MAX_LOGS],
            "more": max(0, len(dirs) - MAX_DIRS) + max(0, len(logs) - MAX_LOGS)}
