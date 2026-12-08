"""Which WPILib year something is for: 2026 (a roboRIO, NI's Driver Station) or 2027 (a SystemCore,
the FIRST Driver Station). Read from what is there, never assumed.

How each says its year:

* A robot project's ``.wpilib/wpilib_preferences.json``: ``"projectYear": "2026"``, or a 2027
  alpha's ``"2027_alpha7"`` (which is also the name of its WPILib folder,
  ``C:\\Users\\Public\\wpilib\\2027_alpha7``).
* Its ``settings.gradle``: ``String frcYear = '2026'`` (2026), ``wpilibYear`` (2027).
* Its ``build.gradle``: ``id "edu.wpi.first.GradleRIO" version "2026.2.1"`` (2026),
  ``id "org.wpilib.GradleRIO" version "2027.0.0-alpha-7"`` (2027).
* A vendor library (``vendordeps/*.json``): ``"frcYear": "2026"`` or ``"wpilibYear": "2027_alpha7"``.

A year is kept as the text it came in ("2026", "2027_alpha7"): folder names need it whole.
:func:`number` gives the year as a number to compare.
"""

from __future__ import annotations

import json
import os
import re
import sys

SYSTEMCORE = 2027          # the first year on SystemCore and the FIRST Driver Station
GRADLERIO = re.compile(r"""id\s*\(?\s*["'](edu\.wpi\.first|org\.wpilib)\.GradleRIO["']\s*\)?\s*version\s*["']([^"']+)["']""")
_SETTINGS = re.compile(r"""\b(?:wpilibYear|frcYear)\s*=\s*["']([^"']+)["']""")


def number(year):
    """The year as a number: "2027_alpha7" -> 2027, 2026 -> 2026; None when there is none."""
    m = re.match(r"\s*v?(20\d\d)", str(year or ""))
    return int(m.group(1)) if m else None


def systemcore(year):
    """True for a 2027 (SystemCore) year, False for an earlier one, None when the year isn't known."""
    n = number(year)
    return None if n is None else n >= SYSTEMCORE


def prerelease(year):
    """``("alpha", 7)`` for "2027_alpha7" (or "2027.0.0-alpha-7"), else None."""
    m = re.search(r"(alpha|beta)[-_ ]?(\d+)", str(year or ""), re.I)
    return (m.group(1).lower(), int(m.group(2))) if m else None


def pretty(year):
    """For people: "2026", "2027 alpha 7"."""
    n, pre = number(year), prerelease(year)
    if n is None:
        return str(year or "")
    return f"{n} {pre[0]} {pre[1]}" if pre else str(n)


def dep_year(dep):
    """A vendor library's year: 2026 files say ``frcYear``, 2027 files ``wpilibYear``."""
    return str((dep or {}).get("frcYear") or (dep or {}).get("wpilibYear") or "")


def gradlerio(src):
    """``(plugin group, version)`` from a build.gradle's GradleRIO line, either year's id, or None."""
    m = GRADLERIO.search(src or "")
    return (m.group(1), m.group(2)) if m else None


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def of_project(path):
    """A robot project's year: its WPILib preferences, else settings.gradle, else its GradleRIO
    version (only the year then); None when none says."""
    if not path:
        return None
    try:
        y = str(json.loads(_read(os.path.join(path, ".wpilib", "wpilib_preferences.json")) or "{}").get("projectYear") or "")
    except ValueError:
        y = ""
    if number(y):
        return y
    m = _SETTINGS.search(_read(os.path.join(path, "settings.gradle")) or "")
    if m and number(m.group(1)):
        return m.group(1)
    g = gradlerio(_read(os.path.join(path, "build.gradle")))
    return str(number(g[1])) if g and number(g[1]) else None


def install_dir(year, public=None, home=None):
    """WPILib's folder for that year, as its installer makes it: ``C:\\Users\\Public\\wpilib\\<year>``
    on Windows, ``~/wpilib/<year>`` on a Mac or Linux. The year whole: 2027 alphas are "2027_alpha7"."""
    if sys.platform == "win32" or public:
        return os.path.join(public or os.environ.get("PUBLIC", r"C:\Users\Public"), "wpilib", str(year))
    return os.path.join(home or os.path.expanduser("~"), "wpilib", str(year))


def maven_platforms(year):
    """The native parts a Java robot needs: the robot controller's and this laptop's (Windows) for
    tests and the simulator. A roboRIO is ``linuxathena``; a SystemCore ``linuxsystemcore``; with
    the year unknown, both."""
    sc = systemcore(year)
    robot = ("linuxsystemcore",) if sc else ("linuxathena",) if sc is False else ("linuxathena", "linuxsystemcore")
    return robot + ("windowsx86-64",)


def test_mode(year):
    """The Driver Station's mode for testing by hand: "Test" on 2026, "Utility" on 2027, both when unknown."""
    sc = systemcore(year)
    return "Utility" if sc else "Test" if sc is False else "Test (Utility on a 2027 SystemCore)"
