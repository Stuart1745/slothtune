"""Decision 264 (Stuart 12-07): the installed app updates itself from GitHub's releases.

CI publishes a numbered release each time main passes (.github/workflows/release.yml): the Windows
setup (SlothTune-<v>-setup.exe), the Mac disk image (SlothTune-<v>-mac.dmg) and SHA256SUMS.txt. The
installed app asks GitHub once at startup, in the background, for the latest release. When it is newer
than this build, the header offers "Update to v<n>"; one click downloads the file for this computer,
checks it against SHA256SUMS.txt, runs it and restarts Sloth Tune on the new version. Never during a
test (the server refuses), never on its own.

Run from the repo (not frozen) there is nothing to install: buildinfo.py's git check says when main is
newer, as before. No credentials: the repo's releases are public (decision 262).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

from . import paths

REPO_SLUG = "Stuart1745/slothtune"
LATEST = f"https://api.github.com/repos/{REPO_SLUG}/releases/latest"
UA = "SlothTune-updater"
ALLOWED_HOSTS = ("https://github.com/", "https://objects.githubusercontent.com/",
                 "https://release-assets.githubusercontent.com/", "https://api.github.com/")

try:
    from . import _version  # written by the release build; absent in the repo
    VERSION, BUILD_SHA = _version.VERSION, _version.SHA
except ImportError:
    VERSION, BUILD_SHA = None, None

_state = {"checked_at": None, "ok": None, "error": None, "latest": None, "phase": "idle", "got": 0, "size": 0}
_lock = threading.Lock()


def parse(v):
    """'v1.42' -> (1, 42): compared number by number."""
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def newer(latest, current):
    return bool(latest and current and parse(latest) > parse(current))


def platform_asset(assets, platform=None):
    """The release file for this computer: the setup .exe on Windows, the .dmg on a Mac. The numbered one
    first: a release also carries SlothTune-setup.exe, the same setup under the name the README's
    always-latest link uses."""
    platform = platform or sys.platform
    end = "-setup.exe" if platform == "win32" else "-mac.dmg" if platform == "darwin" else None
    if not end:
        return None
    mine = [a for a in assets if a.get("name", "").endswith(end)]
    return next((a for a in mine if a["name"][:-len(end)].rsplit("-", 1)[-1][:1].isdigit()), mine[0] if mine else None)


def _get(url, timeout=15.0):
    if not url.startswith(ALLOWED_HOSTS):
        raise ValueError(f"refusing to download from {url.split('/')[2] if '//' in url else url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)   # noqa: S310 - https to GitHub only (above)


def read_release(doc, platform=None):
    """The parts of a release the app needs: its version, this computer's file, and where its sums are."""
    assets = doc.get("assets") or []
    mine = platform_asset(assets, platform)
    sums = next((a for a in assets if a.get("name") == "SHA256SUMS.txt"), None)
    return {"version": (doc.get("tag_name") or "").lstrip("v"), "name": doc.get("name") or doc.get("tag_name"),
            "notes": (doc.get("body") or "")[:2000], "published": doc.get("published_at"),
            "asset": mine and {"name": mine["name"], "url": mine["browser_download_url"], "size": mine.get("size", 0)},
            "sums_url": sums and sums["browser_download_url"]}


def check_later():
    """Asks GitHub for the latest release once, in the background (installed app only)."""
    if not paths.FROZEN or VERSION is None:
        return

    def run():
        try:
            with _get(LATEST, timeout=10.0) as r:
                rel = read_release(json.loads(r.read().decode("utf-8")))
            with _lock:
                _state.update(checked_at=time.time(), ok=True, error=None, latest=rel)
        except Exception as e:  # noqa: BLE001 - no internet, private repo (404), rate limit: only say so
            with _lock:
                _state.update(checked_at=time.time(), ok=False, error=str(e)[:200])
    threading.Thread(target=run, name="update-check", daemon=True).start()


def info():
    """What the header shows: this build's version and whether a newer one is out."""
    with _lock:
        s = dict(_state)
    latest = s.get("latest") or {}
    return {"installed": paths.FROZEN and VERSION is not None, "version": VERSION, "sha": BUILD_SHA,
            "latest": latest.get("version"), "available": newer(latest.get("version"), VERSION) and bool(latest.get("asset")),
            "notes": latest.get("notes"), "checked_at": s["checked_at"], "check_ok": s["ok"], "error": s["error"],
            "phase": s["phase"], "got": s["got"], "size": s["size"]}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_sum(sums_text, name):
    for line in sums_text.splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    return None


def start(quit_app):
    """Downloads, checks and runs the update in the background; ``quit_app`` ends this Sloth Tune once
    the installer is running (it replaces this app's files and starts the new one). Returns an error or None."""
    s = info()
    if not s["installed"]:
        return "Run from the repo: update it with git (main), not here."
    if not s["available"]:
        return "No newer version to install."
    if s["phase"] in ("downloading", "installing"):
        return None
    rel = _state["latest"]

    def run():
        try:
            asset = rel["asset"]
            folder = paths.data("updates")
            os.makedirs(folder, exist_ok=True)
            dest = os.path.join(folder, asset["name"])
            with _lock:
                _state.update(phase="downloading", got=0, size=asset.get("size") or 0, error=None)
            with _get(asset["url"], timeout=60.0) as r, open(dest + ".part", "wb") as fh:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    fh.write(chunk)
                    with _lock:
                        _state["got"] += len(chunk)
            if not rel.get("sums_url"):
                raise ValueError("the release has no SHA256SUMS.txt to check the download against")
            with _get(rel["sums_url"]) as r:
                want = expected_sum(r.read().decode("utf-8", "replace"), asset["name"])
            got = sha256_of(dest + ".part")
            if not want or got != want:
                raise ValueError("the download doesn't match the release's checksum; nothing was installed")
            os.replace(dest + ".part", dest)
            with _lock:
                _state["phase"] = "installing"
            launch(dest)
            time.sleep(1.5)   # the page hears "installing" before this Sloth Tune ends
            quit_app()
        except Exception as e:  # noqa: BLE001 - said on the page; the old version keeps running
            with _lock:
                _state.update(phase="failed", error=str(e)[:300])
    threading.Thread(target=run, name="update-install", daemon=True).start()
    return None


def launch(installer):
    """Starts the installer detached, so it outlives this app."""
    if sys.platform == "win32":
        # Inno Setup, silent: it waits for this app to close, replaces it and starts the new one ([Run],
        # Check: WizardSilent in installer/slothtune.iss).
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen([installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                         creationflags=flags, close_fds=True)
    elif sys.platform == "darwin":
        app = os.path.abspath(os.path.join(os.path.dirname(sys.executable), "..", ".."))   # .../Sloth Tune.app
        script = mac_script(installer, app, os.getpid())
        fd, path = tempfile.mkstemp(suffix=".sh", prefix="slothtune-update-")
        with os.fdopen(fd, "w") as fh:
            fh.write(script)
        os.chmod(path, 0o700)
        subprocess.Popen(["/bin/sh", path], start_new_session=True, close_fds=True)
    else:
        raise OSError("updates are for the Windows and Mac apps")


def _q(s):
    return "'" + s.replace("'", "'\"'\"'") + "'"


def mac_script(dmg, app, pid):
    """Waits for this app to end, copies the new .app over it from the disk image, and opens it."""
    return f"""#!/bin/sh
while kill -0 {int(pid)} 2>/dev/null; do sleep 0.5; done
MNT=$(mktemp -d /tmp/slothtune-dmg.XXXXXX)
hdiutil attach -nobrowse -quiet -mountpoint "$MNT" {_q(dmg)} || exit 1
NEW=$(ls -d "$MNT"/*.app | head -n 1)
rm -rf {_q(app + ".new")} {_q(app + ".old")}
if ditto "$NEW" {_q(app + ".new")}; then
  mv {_q(app)} {_q(app + ".old")} && mv {_q(app + ".new")} {_q(app)} && rm -rf {_q(app + ".old")}
fi
hdiutil detach -quiet "$MNT"
open {_q(app)}
"""
