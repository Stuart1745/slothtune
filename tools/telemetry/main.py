"""Sloth Tune's log drop (decisions 291 and 292, Stuart 12-09): where a laptop that turned sharing on sends
its logs, so the people who build Sloth Tune can see how it is used and what went wrong.

It only ever writes. Each upload becomes one new object in a private Cloud Storage bucket; this
service can't read, list, change or delete what is there (its service account holds
roles/storage.objectCreator on that bucket, nothing else). A laptop holds no key: the endpoint is open,
so everything it takes is checked and capped here.

    POST /v1/upload   headers X-Install (32 hex), X-Kind, X-Name, X-Sha256 (the file's), body = gzip
    GET  /v1/health      (not /healthz: Google's front end keeps that path for itself)

Runs on Cloud Run (PORT, BUCKET in the environment). The token comes from the metadata server, the
service's own identity: no key file, nothing written to disk.
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BUCKET = os.environ.get("BUCKET", "")
MAX_BYTES = 24 * 1024 * 1024          # Cloud Run takes 32 MiB a request; a gzip log is far under this
DAY_BYTES = 2 * 1024 ** 3             # one install, one day, one instance
DAY_FILES = 5000
KINDS = {"uxlog", "serverlog", "run", "dslog", "dsevents", "config", "meta"}
INSTALL = re.compile(r"^[0-9a-f]{32}$")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,150}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
VERSION = re.compile(r"^[A-Za-z0-9.+-]{1,40}$")
META = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"

_lock = threading.Lock()
_token = {"value": None, "until": 0.0}
_used = {}   # (install, day) -> [files, bytes]


def check(headers, body):
    """What is wrong with an upload, or None. Pure: the tests call it."""
    install, kind, name, sha = (headers.get(k, "") for k in ("X-Install", "X-Kind", "X-Name", "X-Sha256"))
    if not INSTALL.match(install):
        return "X-Install: 32 hex characters"
    if kind not in KINDS:
        return "X-Kind: one of " + ", ".join(sorted(KINDS))
    if not NAME.match(name) or ".." in name:
        return "X-Name: a plain file name"
    if not SHA.match(sha):
        return "X-Sha256: the file's SHA-256, 64 hex characters"
    if headers.get("X-Version") and not VERSION.match(headers["X-Version"]):
        return "X-Version: a version"
    if not body or len(body) > MAX_BYTES:
        return f"body: 1 byte to {MAX_BYTES // 1024 ** 2} MB"
    if body[:2] != b"\x1f\x8b":
        return "body: gzip"
    return None


def object_name(headers, day):
    """<install>/<kind>/<day>/<name>.<sha16>.gz: one object a version of a file, never overwritten."""
    return f"{headers['X-Install']}/{headers['X-Kind']}/{day}/{headers['X-Name']}.{headers['X-Sha256'][:16]}.gz"


def allow(install, size, day, used=None):
    """Counts the upload against the install's day; False when the day is used up."""
    used = _used if used is None else used
    with _lock:
        for k in [k for k in used if k[1] != day]:
            del used[k]
        n = used.setdefault((install, day), [0, 0])
        if n[0] + 1 > DAY_FILES or n[1] + size > DAY_BYTES:
            return False
        n[0] += 1
        n[1] += size
        return True


def token():
    with _lock:
        if _token["value"] and time.time() < _token["until"] - 60:
            return _token["value"]
    req = urllib.request.Request(META, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(req, timeout=5) as r:  # noqa: S310 - the metadata server
        d = json.loads(r.read())
    with _lock:
        _token.update(value=d["access_token"], until=time.time() + int(d.get("expires_in", 300)))
    return d["access_token"]


def store(name, body, meta):
    """One new object; 412 (it is there already) is success: the same version of the same file."""
    q = urllib.parse.urlencode({"uploadType": "multipart", "ifGenerationMatch": "0"})
    url = f"https://storage.googleapis.com/upload/storage/v1/b/{BUCKET}/o?{q}"
    edge = "slothtune" + hashlib.sha256(body[:64]).hexdigest()[:24]
    head = json.dumps({"name": name, "contentType": "application/gzip", "metadata": meta}).encode()
    data = (f"--{edge}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode() + head
            + f"\r\n--{edge}\r\nContent-Type: application/gzip\r\n\r\n".encode() + body + f"\r\n--{edge}--\r\n".encode())
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Bearer {token()}", "Content-Type": f"multipart/related; boundary={edge}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - Cloud Storage
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


class Handler(BaseHTTPRequestHandler):
    server_version = "slothtune-logs"

    def reply(self, code, doc):
        out = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):  # noqa: N802 - http.server's name
        if self.path == "/v1/health":
            return self.reply(200, {"ok": True})
        return self.reply(404, {"ok": False})

    def do_POST(self):  # noqa: N802
        if self.path != "/v1/upload":
            return self.reply(404, {"ok": False})
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if size <= 0 or size > MAX_BYTES:
            return self.reply(413, {"ok": False, "error": f"body: 1 byte to {MAX_BYTES // 1024 ** 2} MB"})
        body = self.rfile.read(size)
        h = {k: self.headers.get(k, "") for k in ("X-Install", "X-Kind", "X-Name", "X-Sha256", "X-Version")}
        bad = check(h, body)
        if bad:
            return self.reply(400, {"ok": False, "error": bad})
        day = time.strftime("%Y-%m-%d", time.gmtime())
        if not allow(h["X-Install"], len(body), day):
            return self.reply(429, {"ok": False, "error": "this install's uploads for today are used up"})
        code = store(object_name(h, day), body, {"version": h["X-Version"] or "", "sha256": h["X-Sha256"]})
        if code in (200, 412):
            return self.reply(200, {"ok": True, "had": code == 412})
        return self.reply(502, {"ok": False, "error": f"storage answered {code}"})

    def log_message(self, fmt, *args):
        # One line a request, no headers or bodies (they are the logs).
        print(f"{self.command} {self.path} {args[1] if len(args) > 1 else ''}", flush=True)


if __name__ == "__main__":
    if not BUCKET:
        raise SystemExit("BUCKET is not set")
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()  # noqa: S104
