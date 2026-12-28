"""The check before every commit, one line per step (decision 169).

    py -3.12 tools/dev/gate.py            tests (both passes, in parallel), JS syntax, Java ASCII, secrets
    py -3.12 tools/dev/gate.py --one      only the test pass with the real robots
    py -3.12 tools/dev/gate.py --no-tests the fast checks only

Secrets: the diff against HEAD (staged and not) and new files are scanned for keys, tokens and
passwords written as values. A finding prints the file and line, never the value.
"""
import argparse
import glob
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402

# A failing test can print a character Windows' code page has none for: the gate must still say which test it was.
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(errors="replace")

SECRET_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}")),
    ("AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Anthropic/OpenAI key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}")),
    ("a secret written as a value",
     re.compile(r"""(?i)\b(?:password|passwd|secret|api[_-]?key|auth[_-]?token|access[_-]?token)\b\s*[:=]\s*["'][^"'\s]{8,}["']""")),
]
# Placeholders and test fixtures that look like the patterns above.
ALLOWED = re.compile(r"(?i)example|placeholder|dummy|fake|xxxx|<[a-z_]+>|\$\{|os\.environ|getenv|secrets\.")


def scan_secrets(lines):
    """[(where, kind)] for each added line that looks like a secret. ``lines``: (where, text) pairs."""
    found = []
    for where, text in lines:
        for kind, pat in SECRET_PATTERNS:
            m = pat.search(text)
            if m and not ALLOWED.search(text):
                found.append((where, kind))
                break
    return found


def added_lines():
    """(file:line, text) for every line the working tree adds against HEAD, new files included."""
    out = []
    diff = D.git("diff", "HEAD", "--unified=0", "--no-color", "--no-ext-diff", check=False)
    path, n = None, 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else None
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            n = int(m.group(1)) if m else 0
        elif raw.startswith("+") and path:
            out.append((f"{path}:{n}", raw[1:]))
            n += 1
    for path in D.git("ls-files", "--others", "--exclude-standard", check=False).splitlines():
        full = os.path.join(D.REPO, path)
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                for i, text in enumerate(fh, 1):
                    out.append((f"{path}:{i}", text))
        except OSError:
            pass
    return out


def non_ascii_literal_lines(src):
    """Line numbers where a Java string or char literal holds a non-ASCII character. Comments may: javac
    reads the file as cp1252 (WPILib 2026's JDK 17, no options.encoding), which only garbles literals."""
    lines, state, i, n, line = [], "code", 0, len(src), 1
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if c == "\n":
            line += 1
            if state == "line":
                state = "code"
        elif state == "code":
            if c == "/" and nxt == "/":
                state, i = "line", i + 1
            elif c == "/" and nxt == "*":
                state, i = "block", i + 1
            elif c == '"':
                state = "text" if src[i:i + 3] != '"""' else "block-text"
                i += 2 if state == "block-text" else 0
            elif c == "'":
                state = "char"
        elif state == "block" and c == "*" and nxt == "/":
            state, i = "code", i + 1
        elif state in ("text", "char", "block-text"):
            if c == "\\":
                i += 1
            elif (state == "text" and c == '"') or (state == "char" and c == "'"):
                state = "code"
            elif state == "block-text" and src[i:i + 3] == '"""':
                state, i = "code", i + 2
            elif ord(c) > 127 and line not in lines:
                lines.append(line)
        i += 1
    return lines


def java_non_ascii():
    """file:line for each Java string or char literal with a non-ASCII character."""
    bad = []
    for root in ("Black team", "Peashooter", "Examples", "common"):
        for f in glob.glob(os.path.join(D.REPO, root, "**", "*.java"), recursive=True):
            with open(f, encoding="utf-8", errors="replace") as fh:
                bad += [f"{os.path.relpath(f, D.REPO)}:{n}" for n in non_ascii_literal_lines(fh.read())]
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--one", action="store_true", help="only the test pass with the real robots")
    ap.add_argument("--no-tests", action="store_true")
    a = ap.parse_args(argv)
    s = D.Steps()

    if not a.no_tests:
        r = D.run([D.py(), os.path.join(D.TOOLS, "run_tests.py")] + (["--one"] if a.one else []), cwd=D.TOOLS)
        lines = r.stdout.strip().splitlines()
        summary = [x for x in lines if x.startswith(("real robots", "no robots"))]
        rest = [x for x in lines if x.startswith(("Passed only", "  ")) or " s on " in x]
        for x in summary:
            s.line("ok" if x.endswith("- OK") else "fail", "Tests, " + x)
        for x in rest:
            print("       " + x)
        if r.returncode:
            print(D.tail(r.stdout, 40))
            if not summary:
                s.line("fail", "Tests didn't run: " + (r.stderr.strip()[-300:] or "no output"))

    node = shutil.which("node")
    js = sorted(glob.glob(os.path.join(D.TOOLS, "slothtune", "web", "*.js")))
    if not node:
        s.line("warn", f"JS syntax: node isn't installed, {len(js)} files unchecked")
    else:
        bad = [os.path.basename(f) for f in js if D.run([node, "--check", f]).returncode]
        s.line("fail" if bad else "ok", f"JS syntax: {len(js)} files" + (f", broken: {', '.join(bad)}" if bad else ""))

    bad = java_non_ascii()
    s.line("fail" if bad else "ok", "Java literals ASCII" + (": non-ASCII at " + ", ".join(bad[:5]) if bad else ": every string and char literal"))

    added = added_lines()
    marks = conflict_markers(added)
    s.line("fail" if marks else "ok", "Merge conflicts: " + ("markers left at " + ", ".join(marks[:5]) if marks
                                                              else "no markers in the change"))
    found = scan_secrets(added)
    s.line("fail" if found else "ok", "Secrets: " + ("; ".join(f"{w} ({k})" for w, k in found[:5]) if found
                                                      else "nothing in the change looks like a key, token or password"))
    built = build_outputs(D.git("ls-files", "--cached", check=False).splitlines()
                          + D.git("ls-files", "--others", "--exclude-standard", check=False).splitlines())
    s.line("fail" if built else "ok", "Build outputs: " + ("in git or about to be: " + ", ".join(built[:5]) if built
                                                            else "none tracked (no .pyc, __pycache__, build/, .class)"))
    return s.done("Gate passed.")


BUILT = re.compile(r"(^|/)(__pycache__|build|\.gradle)/|\.(pyc|class)$")


def build_outputs(paths):
    """Paths that are compiled or built output (5e85250 committed tools/dev/__pycache__ by accident)."""
    return [p for p in paths if BUILT.search(p)]


def conflict_markers(lines):
    """Where a merge left its <<<<<<< or >>>>>>> lines (tools/dev/sync_team.py leaves them on a conflict)."""
    return [w for w, t in lines if t.startswith(("<<<<<<< ", ">>>>>>> "))]


if __name__ == "__main__":
    sys.exit(main())
