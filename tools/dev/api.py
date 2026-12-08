"""Calls the running Sloth Tune app's API with its page token, compactly (decision 169).

    py -3.12 tools/dev/api.py GET /api/state                     the whole reply, on one line
    py -3.12 tools/dev/api.py GET /api/state --pick test.state   only that field (dots for nesting)
    py -3.12 tools/dev/api.py POST /api/sim '{"on": true}'       a POST with a JSON body
    py -3.12 tools/dev/api.py POST /api/connect '{"target": "sim"}' --port 8790

The token is read from the page's <meta name="slothtune-token"> into memory and sent back only to the
same app on 127.0.0.1. It is never printed or written anywhere. Replies longer than --max characters are
cut (say so with --max 0 for all of it).
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request

TOKEN = re.compile(r'name="slothtune-token" content="([^"]+)"')


def page_token(base):
    html = urllib.request.urlopen(base + "/", timeout=20).read().decode("utf-8", "replace")
    m = TOKEN.search(html)
    if not m:
        raise RuntimeError("The page has no slothtune-token: is this Sloth Tune?")
    return m.group(1)


def call(base, method, path, body=None, token=None):
    """The reply as JSON (or text), and the HTTP status."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if method != "GET":
        headers["X-SlothTune-Token"] = token or page_token(base)
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    text = raw.decode("utf-8", "replace")
    try:
        return json.loads(text), status
    except ValueError:
        return text, status


def pick(obj, dotted):
    for k in dotted.split("."):
        if isinstance(obj, list):
            obj = obj[int(k)]
        elif isinstance(obj, dict):
            obj = obj.get(k)
        else:
            return None
    return obj


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("method", choices=["GET", "POST", "get", "post"])
    ap.add_argument("path", help="e.g. /api/state")
    ap.add_argument("body", nargs="?", help="JSON body for a POST")
    ap.add_argument("--port", type=int, default=1745)
    ap.add_argument("--pick", action="append", help="only this field, e.g. test.state; repeatable")
    ap.add_argument("--max", type=int, default=2000, help="cut the reply at this many characters (0: no cut)")
    a = ap.parse_args(argv)
    base = f"http://127.0.0.1:{a.port}"
    body = json.loads(a.body) if a.body else ({} if a.method.upper() == "POST" else None)
    try:
        reply, status = call(base, a.method.upper(), a.path if a.path.startswith("/") else "/" + a.path, body)
    except (urllib.error.URLError, OSError, RuntimeError) as e:
        print(f"[FAIL] {base}: {e}")
        return 2
    if a.pick:
        reply = {k: pick(reply, k) for k in a.pick} if len(a.pick) > 1 else pick(reply, a.pick[0])
    text = json.dumps(reply, separators=(",", ":"), default=str) if not isinstance(reply, str) else reply
    if a.max and len(text) > a.max:
        text = text[:a.max] + f"... ({len(text)} chars; --max 0 for all)"
    print(("" if status < 400 else f"[HTTP {status}] ") + text)
    return 0 if status < 400 else 1


if __name__ == "__main__":
    sys.exit(main())
