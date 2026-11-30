"""Exact text replacements across files, all or nothing (decision 169).

    py -3.12 tools/dev/edit.py SPEC.json

SPEC.json is a list of edits: {"file": "docs/ROBOT_DAY.md", "old": "...", "new": "...", "count": 1}. "file" is
relative to the repo (or absolute); "count" (default 1) is how many times "old" must appear. Write the spec
with an editor or the Write tool, never through a shell heredoc: a shell can eat backslashes ("tools\\robot"
became "toolsobot" on 11-30) and line endings.

Every edit is checked before any file is written, so a spec that half-matches changes nothing. Each file
keeps its own line endings (CRLF or LF): "old" and "new" are written with plain newlines. One line per edit.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402


def plan(spec, root=D.REPO):
    """{path: (newline, text)} after every edit, or raises ValueError naming the first that doesn't match."""
    files = {}
    for i, e in enumerate(spec, 1):
        path = e["file"] if os.path.isabs(e["file"]) else os.path.join(root, e["file"])
        if path not in files:
            with open(path, "rb") as fh:
                raw = fh.read().decode("utf-8")
            files[path] = ("\r\n" if "\r\n" in raw else "\n", raw.replace("\r\n", "\n"))
        nl, text = files[path]
        old, new = e["old"].replace("\r\n", "\n"), e["new"].replace("\r\n", "\n")
        want, found = int(e.get("count", 1)), text.count(old)
        if not old or found != want:
            raise ValueError(f"edit {i} ({e['file']}): \"{old[:50]}\" appears {found} time(s), expected {want}")
        files[path] = (nl, text.replace(old, new))
    return files


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    with open(argv[0], encoding="utf-8") as fh:
        spec = json.load(fh)
    s = D.Steps()
    try:
        files = plan(spec)
    except (ValueError, OSError, KeyError) as e:
        s.line("fail", f"Nothing written: {e}")
        return s.done()
    for path, (nl, text) in files.items():
        with open(path, "rb") as fh:
            before = fh.read().count(b"\n")
        data = text.replace("\n", nl).encode("utf-8")
        with open(path, "wb") as fh:
            fh.write(data)
        n = sum(1 for e in spec if os.path.join(D.REPO, e["file"]) == path or e["file"] == path)
        s.line("ok", f"{os.path.relpath(path, D.REPO)}: {n} edit(s), lines {before} -> {data.count(b'\n')}"
                     f" ({'CRLF' if nl == chr(13) + chr(10) else 'LF'} kept)")
    return s.done(f"{len(spec)} edit(s) in {len(files)} file(s).")


if __name__ == "__main__":
    sys.exit(main())
