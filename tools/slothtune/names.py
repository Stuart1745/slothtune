"""Decision 265 (Stuart 12-07): no student's name goes into this public repo.

There is no list of the students to check against (that list would itself publish them), so the check
works the other way round: every capitalized word in the repo that never appears in lowercase (a name,
a product, a place, a term) must already be in tests/words_reviewed.txt, where a person read it once. A
new one fails the tests and CI: if it is a person's name, take it out (call an auto "Left Auto", never by
whoever drove it); if it is anything else, add it to words_reviewed.txt in the same commit.

Read from every file git tracks (and the file names too: PathPlanner names its autos after the file),
so the robot copies and anything synced from the team's code are checked like the rest. A camelCase or
PascalCase identifier counts word by word ("KishoreAuto" is "Kishore" and "Auto").

    py -3.12 -m slothtune.names            # the words not yet reviewed, with where each first appears
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REVIEWED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "words_reviewed.txt")
BINARY = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".icns", ".jar", ".zip", ".wpilog", ".wpilogxz", ".dslog", ".dsevents",
          ".class", ".pdf", ".woff", ".woff2", ".ttf", ".bin", ".exe", ".dll", ".so", ".dylib")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
EMAIL_OK = ("noreply@anthropic.com",)
_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def tracked(repo=REPO):
    # New files not yet added count too, so the gate catches a word before the commit, not CI after
    # (DriveLevelTest.java, 12-07). Ignored files stay out.
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=repo, capture_output=True, check=True).stdout
    return [f for f in out.decode("utf-8").split("\0") if f]


def texts(repo=REPO):
    """(path, text) for every tracked text file, the file's own path first (a name can be a file name)."""
    skip = os.path.relpath(REVIEWED, repo).replace(os.sep, "/")
    for f in tracked(repo):
        yield f, f
        if f == skip or f.lower().endswith(BINARY):
            continue
        try:
            with open(os.path.join(repo, f), "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        if b"\0" in raw[:4096]:
            continue
        yield f, raw.decode("utf-8", "replace")


def words(text):
    """Each run of letters, split at camelCase: 'KishoreAuto' -> 'Kishore', 'Auto'."""
    for run in re.findall(r"[A-Za-z]+", text):
        yield from _WORD.findall(run)


def candidates(repo=REPO):
    """{word: first file} for capitalized words (3+ letters) never seen in lowercase anywhere."""
    first, lower = {}, set()
    for f, text in texts(repo):
        for w in words(text):
            if len(w) < 3:
                continue
            if w[0].isupper() and w[1:].islower():
                first.setdefault(w, f)
            elif w.islower():
                lower.add(w)
    return {w: f for w, f in first.items() if w.lower() not in lower}


def reviewed(path=REVIEWED):
    with open(path, encoding="utf-8") as fh:
        return {ln.split("#")[0].strip() for ln in fh if ln.split("#")[0].strip()}


def unreviewed(repo=REPO):
    ok = reviewed()
    return {w: f for w, f in candidates(repo).items() if w not in ok}


def emails(repo=REPO):
    """Email addresses in tracked files, other than the commit trailer's no-reply one: [(file, address)]."""
    found = []
    for f, text in texts(repo):
        for m in EMAIL.findall(text):
            if m.lower() not in EMAIL_OK and not m.lower().endswith((".png", ".svg", ".jpg")):
                found.append((f, m))
    return found


def main():
    new = unreviewed()
    for w, f in sorted(new.items()):
        print(f"{w}\t{f}")
    for f, m in emails():
        print(f"[email] {m}\t{f}")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
