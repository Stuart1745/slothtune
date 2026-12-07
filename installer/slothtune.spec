# PyInstaller spec for the installed Sloth Tune (decision 263). Run through installer/build.py.
#
# The app is a folder (onedir: starts fast, and the setup and the updater replace it whole). Inside it,
# "slothtune" is the package with its page (web/), fields and layouts, and "repo" is a copy of what the
# tool reads from the repo: the robot library (common/), its Gradle init script, the robots and the docs.
# paths.py finds "repo" there, and the first run copies the robots to Documents/Sloth Tune.
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

REPO = os.environ["SLOTHTUNE_REPO"]
ICON = os.environ.get("SLOTHTUNE_ICON")
PKG = os.path.join(REPO, "tools", "slothtune")
NAME = "Sloth Tune"

SKIP_DIRS = {"__pycache__", "build", ".gradle", "bin", "runs", "uxlog", "reports", "tests", ".pytest_cache", "updates"}


def tree(src, dest):
    """(file, folder-in-the-app) pairs for every file under src, skipping build output and local data."""
    out = []
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        rel = os.path.relpath(root, src)
        for f in files:
            if f.endswith((".pyc", ".pyo")):
                continue
            out.append((os.path.join(root, f), os.path.normpath(os.path.join(dest, rel))))
    return out


datas = []
for sub in ("web", "fields", "elastic", "advantagescope"):
    datas += tree(os.path.join(PKG, sub), os.path.join("slothtune", sub))
for sub in ("common", "Black team", "Peashooter", "Examples", "docs"):
    datas += tree(os.path.join(REPO, sub), os.path.join("repo", sub))
for f in ("use_this_library.gradle", "errorprone.gradle", "robot_preflight.ps1"):
    datas.append((os.path.join(REPO, "tools", f), os.path.join("repo", "tools")))

binaries, hiddenimports = [], collect_submodules("slothtune", filter=lambda m: ".tests" not in m and ".preview" not in m)
for pkg in ("ntcore", "wpiutil", "wpinet", "native"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:  # noqa: BLE001 - a package this platform's wheels don't have
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis([os.path.join(REPO, "installer", "slothtune_main.py")], pathex=[os.path.join(REPO, "tools")],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=["tkinter", "playwright", "pytest", "slothtune.tests"])
pyz = PYZ(a.pure)
# Windows: a console window, as Sloth Tune.cmd has: it says where the app is running, and closing it
# stops Sloth Tune. A Mac app has no console: it runs in the background and the page's Quit ends it.
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=sys.platform == "win32",
          icon=ICON, disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME)
if sys.platform == "darwin":
    app = BUNDLE(coll, name=f"{NAME}.app", icon=ICON, bundle_identifier="org.slothtune.app",
                 info_plist={"CFBundleShortVersionString": open(os.path.join(PKG, "_version.py")).read().split("'")[1],
                             "NSHighResolutionCapable": True})
