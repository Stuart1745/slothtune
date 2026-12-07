"""Where Sloth Tune's own files are (decision 263).

Run from the repo (``py -3.12 tools/slothtune``), everything stays where it always was: the runs, logs
and reports beside the code, the robots beside tools/. Installed (the Windows setup or the Mac .dmg: a
frozen app, ``sys.frozen``), the code is read-only and every update replaces it, so:

- what Sloth Tune writes (runs, the Guide's progress, logs, network reports) goes to the user's data
  folder: %LOCALAPPDATA%\\SlothTune on Windows, ~/Library/Application Support/Sloth Tune on a Mac;
- the robot projects are copied, on the first run only, to Documents/Sloth Tune, where Save writes
  their gains and an update never overwrites them;
- the robot library, its Gradle init script and the docs come from inside the app, so an update brings
  a new library to the robots in Documents too (tools/use_this_library.gradle swaps it in at build).

SLOTHTUNE_DATA moves the data folder; SLOTHTUNE_ROBOT_REPO (robotrepo.py) still moves the robots.
"""
from __future__ import annotations

import os
import shutil
import sys

PKG = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))
# In a frozen app PyInstaller unpacks the bundle here; the build (installer/slothtune.spec) lays a copy of
# the repo's library, robots and docs out under it as "repo", the same shape as the repo itself.
BUNDLE = getattr(sys, "_MEIPASS", None)
TOOL_REPO = os.path.join(BUNDLE, "repo") if FROZEN and BUNDLE else os.path.dirname(os.path.dirname(PKG))
ROBOT_DIRS = ("Peashooter", "Black team", "Examples")


def _data_root():
    if os.environ.get("SLOTHTUNE_DATA"):
        return os.path.abspath(os.environ["SLOTHTUNE_DATA"])
    if not FROZEN:
        return PKG
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "SlothTune")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Sloth Tune")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share"),
                        "slothtune")


DATA = _data_root()


def data(*parts):
    """A path under the data folder (the package folder when run from the repo)."""
    return os.path.join(DATA, *parts)


def user_robots():
    """Installed: Documents/Sloth Tune, where the robot projects live. From the repo: the repo."""
    if not FROZEN:
        return TOOL_REPO
    return os.path.join(os.path.expanduser("~"), "Documents", "Sloth Tune")


def seed_robots(dest=None, src=None):
    """Installed, first run: copy the bundled robot projects and their library (common/, which each
    robot's build.gradle names as ../common) to ``dest``. Only what is missing is copied, so a student's
    saved gains are never overwritten. Returns the folders copied."""
    dest = dest or user_robots()
    src = src or TOOL_REPO
    copied = []
    for name in ROBOT_DIRS + ("common",):
        s, d = os.path.join(src, name), os.path.join(dest, name)
        if os.path.isdir(s) and not os.path.exists(d):
            os.makedirs(dest, exist_ok=True)
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("build", ".gradle", "bin", "__pycache__"))
            copied.append(name)
    return copied
