"""A robot settings file that can't be read: which one, where, why, and how to mend it (decision 582).

One missing comma in modules/pidfproperties.json stopped Sloth Tune from starting at all, with Python's
own words in a window nobody reads; the robot's code stops on the same file as it starts. Here the file
is named, the line is given in plain words, and what can be mended is offered as a change to look at
first: the comma put in, or the file as Git last saved it."""
import difflib
import json
import os
import shutil
import subprocess
import time

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MOST = 8        # faults mended in one file; more than that is not a slip of the keyboard


class BadFile(ValueError):
    """One of a robot's settings files doesn't read. ``str()`` is one line for a person."""

    def __init__(self, project, rel, why, line=None, within=None, shape=False):
        self.shape = shape      # it reads, but a setting is missing or isn't what it has to be (decision 585)
        self.project, self.rel, self.why, self.line, self.within = project, rel, why, line, within or SWERVE
        super().__init__(f"{os.path.basename(project)}'s {rel} {'isn' if shape else 'can'}'t {'right' if shape else 'be read'}: {why}")

    @property
    def name(self):
        return os.path.basename(self.project)

    @property
    def path(self):
        return os.path.join(self.project, *self.within, *self.rel.split("/"))

    @property
    def stops(self):
        """Whether the robot code can't be opened, or run, without it."""
        return self.within == SWERVE

    @property
    def robot_does(self):
        if self.shape:
            return "Sloth Tune can't work out this robot's numbers without it, and the robot's code may stop as it starts."
        if self.rel == "slothtune.json":
            return "The robot would run without any of its Sloth Tune settings."
        if self.stops:
            return "The robot's code reads this file as it starts, and stops there: the robot won't drive."
        return EXTRAS[self.rel]


DEPLOY = ("src", "main", "deploy")
SWERVE = (*DEPLOY, "swerve")
# The files beside the swerve folder that Sloth Tune keeps. The robot drives without them.
EXTRAS = {"wiring.json": "The robot still drives, but its messages can't say which connector to look at. Until it reads, the "
                         "wiring here comes from the code alone, and no change to it is saved.",
          "design/devices.json": "The robot still drives. Until it reads, the design is left out of the checks here."}


def _line(text, i):
    return text.count("\n", 0, max(0, i)) + 1


def _back(text, i):
    """The last character before ``i`` that isn't blank, or -1."""
    i -= 1
    while i >= 0 and text[i] in " \t\r\n":
        i -= 1
    return i


def _on(text, i):
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def _fault(text):
    """``(why, line, mended or None)`` for the first fault in ``text``; None when it reads."""
    if text.startswith("\ufeff"):
        return "it starts with a hidden mark that some editors add", 1, text[1:]
    try:
        json.loads(text)
        return None
    except RecursionError:
        return "its brackets are nested too deep", None, None
    except json.JSONDecodeError as e:
        p, msg = e.pos, e.msg
    q = _back(text, p)
    here = text[p] if p < len(text) else ""
    # A comma with nothing after it: Python before 3.13 points past it, 3.13 at it.
    if here == "," and _on(text, p + 1) < len(text) and text[_on(text, p + 1)] in "}]":
        q, here = p, text[_on(text, p + 1)]
    if q >= 0 and text[q] == "," and here and here in "}]":
        n = _line(text, q)
        return f"line {n} ends its list, so the comma after it has to go", n, text[:q] + text[q + 1:]
    if not here:
        n = _line(text, len(text.rstrip()))
        return f"it stops at line {n}, before its last closing bracket: the end of the file is missing", n, None
    if text.startswith(("//", "/*"), p) or here == "#":
        n = _line(text, p)
        return f"line {n} has a comment, and these files can't have any", n, None
    n = _line(text, p)
    if "',' delimiter" in msg and q >= 0:
        at = _line(text, q)
        return (f"a comma is missing at the end of line {at}" if at != n else f"a comma is missing on line {n}"), at, text[:q + 1] + "," + text[q + 1:]
    if "':' delimiter" in msg:
        return f"line {n} has a name with no colon after it", n, None
    if "double quotes" in msg:
        return f"line {n} has a name that isn't in \"double quotes\"", n, None
    if "Unterminated" in msg or "control character" in msg:
        return f"line {n} has a \" that is never closed", n, None
    if "Extra data" in msg:
        return f"there is more after the file's last closing bracket, from line {n} on", n, None
    return f"line {n} has something that isn't a number, a \"word\", true or false", n, None


def explain(raw):
    """``(why, line)`` for a file's bytes, or None when they read as a list of settings."""
    if not raw.strip():
        return "it is empty", None
    if b"\0" in raw:
        return "it holds no text, as when a laptop loses power during a save", None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        n = raw.count(b"\n", 0, e.start) + 1
        return f"line {n} has a character that isn't plain text", n
    f = _fault(text)
    if f:
        return f[0], f[1]
    if not isinstance(json.loads(text), dict):
        return "it isn't a list of settings between { and }", 1
    return None


def extra(project):
    """The first of :data:`EXTRAS` that is there and can't be read, or None."""
    for rel in EXTRAS:
        if os.path.exists(os.path.join(project, *DEPLOY, *rel.split("/"))):
            try:
                check(project, rel, within=DEPLOY)
            except BadFile as e:
                return e
    return None


def check(project, rel, swerve=None, within=SWERVE):
    """Reads one settings file: ``(text, data)``, or raises :class:`BadFile`."""
    path = os.path.join(swerve or os.path.join(project, *within), *rel.split("/"))
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        raise BadFile(project, rel, "it isn't there", within=within) from None
    why = explain(raw)
    if why:
        raise BadFile(project, rel, *why, within=within)
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return text, json.loads(text)


def mend(text):
    """The text with its commas put right, and what was done: ``(new, [why])``; None when that isn't
    enough. Only what can't change a value is mended: a comma put in or taken out, a hidden mark."""
    said = []
    for _ in range(MOST):
        f = _fault(text)
        if f is None:
            return (text, said) if said and isinstance(json.loads(text), dict) else None
        if f[2] is None:
            return None
        said.append(f[0])
        text = f[2]
    return None


def _git(path, *args):
    try:
        r = subprocess.run(["git", "-C", path, *args], capture_output=True, timeout=10, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def _diff(old, new, rel):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), fromfile="as it is now: " + rel, tofile="fixed: " + rel))


def fixes(bad):
    """What can be done about it, best first: ``[{"id", "say", "text", "diff"}]``."""
    out, raw = [], _read(bad.path)
    now = raw.decode("utf-8", "replace").replace("\0", "")
    if raw and b"\0" not in raw:
        m = mend(now)
        if m:
            out.append({"id": "mend", "say": "Fix it" if len(m[1]) == 1 else f"Fix the {len(m[1])} faults", "text": m[0]})
    rel = "/".join((*bad.within, bad.rel))
    was = _git(bad.project, "show", "HEAD:./" + rel)
    same = was is not None and any(f["text"].replace("\r\n", "\n") == was.decode("utf-8", "replace").replace("\r\n", "\n") for f in out)
    same = same or was is not None and was.decode("utf-8", "replace").replace("\r\n", "\n") == now.replace("\r\n", "\n")
    if was is not None and not same and explain(was) is None:
        when = (_git(bad.project, "log", "-1", "--format=%cs", "--", "./" + rel) or b"").decode("ascii", "replace").strip()
        out.append({"id": "git", "say": "Put back the version Git saved" + (f" on {when}" if when else ""), "text": was.decode("utf-8")})
    if not bad.stops:   # always a way on: the robot and the tool both do without it
        out.append({"id": "new", "say": "Set it aside and start a new one", "text": None})
    for f in out:
        if f["text"] is None:
            f["diff"] = ""
            continue
        f["diff"] = _diff(now.replace("\r\n", "\n"), f["text"].replace("\r\n", "\n"), bad.rel)
    return out


def near(bad, each=3):
    """The lines round the fault: ``[{"n", "text", "here"}]``."""
    if not bad.line:
        return []
    lines = _read(bad.path).decode("utf-8", "replace").splitlines()
    a = max(1, bad.line - each)
    return [{"n": n, "text": lines[n - 1][:200], "here": n == bad.line} for n in range(a, min(len(lines), bad.line + each) + 1)]


def view(bad, full=False):
    """For the page: the strip's line; ``full`` adds the lines round it and what can be done."""
    out = {"robot": bad.name, "file": bad.rel, "state": "isn't right" if bad.shape else "can't be read", "why": bad.why, "line": bad.line, "path": bad.path}
    if full:
        out.update(near=near(bad), fixes=[{k: f[k] for k in ("id", "say", "diff")} for f in fixes(bad)])
    return out


def fix(bad, which, diff, keep_in):
    """Does one of :func:`fixes`, if it is still the change that was shown. The file as it was goes
    to ``keep_in`` first. Returns the kept copy's path (None: there was no file)."""
    from . import keep

    f = next((f for f in fixes(bad) if f["id"] == which), None)
    if f is None or f["diff"] != diff:
        raise ValueError("The file changed since this was shown: look at it again.")
    kept = None
    if os.path.exists(bad.path):
        os.makedirs(keep_in, exist_ok=True)
        kept = os.path.join(keep_in, f"{bad.name}-{bad.rel.replace('/', '-')}{time.strftime('.unreadable-%Y%m%d-%H%M%S')}")
        shutil.copy2(bad.path, kept)
    text, was = f["text"], _read(bad.path)
    if text is None:
        os.remove(bad.path)
        return kept
    if b"\r\n" in was if was else os.linesep == "\r\n":
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    keep.write_text(bad.path, text, newline="")
    return kept
