"""Starts a built app and checks it serves its page and knows its version (the release workflow runs it on
each build before publishing). Usage: python installer/smoke.py <path to the built executable>"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def main(exe):
    exe = os.path.abspath(exe)
    port = free_port()
    home = tempfile.mkdtemp(prefix="slothtune-smoke-")
    env = dict(os.environ, SLOTHTUNE_DATA=os.path.join(home, "data"), SLOTHTUNE_UXLOG="0",
               HOME=home, USERPROFILE=home)
    proc = subprocess.Popen([exe, "gui", "--no-browser", "--port", str(port)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        end = time.time() + 90
        while time.time() < end:
            if proc.poll() is not None:
                print(proc.stdout.read())
                raise SystemExit(f"[FAIL] the app ended with exit {proc.returncode}")
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise SystemExit("[FAIL] the app didn't start in 90 s")
        page = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10).read().decode("utf-8", "replace")
        assert "Sloth Tune" in page, "the page"
        st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=10).read())
        up = st.get("update") or {}
        assert up.get("installed") and up.get("version"), f"the version: {up}"
        robots = os.path.join(home, "Documents", "Sloth Tune")
        for d in ("Black team", "Peashooter", "Examples", "common"):
            assert os.path.isdir(os.path.join(robots, d)), f"the first run copies {d} to Documents/Sloth Tune"
        print(f"[ OK ] v{up['version']} serves its page; the robots are in {robots}")
    finally:
        proc.kill()
    # The robot link's native libraries (ntcore) load: with no simulator running, status must reach
    # "couldn't connect", not an import error.
    out = subprocess.run([exe, "status", "--json", "--sim", "--connect-timeout", "2"], env=env,
                         capture_output=True, text=True, timeout=90).stdout
    res = json.loads(out[out.index("{"):])
    assert res.get("code") in ("NOT_CONNECTED", None) and "import" not in str(res.get("error", "")).lower(), \
        f"the robot link: {res}"
    print("[ OK ] the robot link loads (ntcore)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
