"""Decision 581: every `slothtune` command written down for a person, in the docs or on the page, is one the tool takes."""

import contextlib
import glob
import html
import io
import os
import re
import shlex
import unittest

from slothtune import cli, stages

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WRITTEN = re.compile(r"py -3\.12 tools[/\\]slothtune ([^`\n]+?)(?=`|</code>|</span>|\\n|\n|$)")
# A sentence's own words after a command, or a list of choices: not a command to paste.
PROSE = re.compile(r"\.\.\.|\||[;,] |\)|\. ")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def commands(text):
    for m in WRITTEN.finditer(text):
        c = html.unescape(m.group(1))
        c = re.sub(r"\$\{[^}]*\}|<[^>]+>", "X", c)            # a value the page or the reader fills in
        c = PROSE.split(re.sub(r"\s+#.*$", "", c.replace("…", "")))[0].strip()
        if c.count('"') % 2 == 0 and "'" not in c and c:
            yield c


def refused(command):
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
            cli.build_parser().parse_args(shlex.split(command))
    except SystemExit as e:
        return said.getvalue().strip().splitlines()[-1] if e.code else None
    return None


class WrittenDown(unittest.TestCase):
    def check(self, files, least):
        found = [(os.path.basename(f), c) for f in files for c in commands(read(f))]
        self.assertGreaterEqual(len(found), least, "the search still finds them")
        self.assertEqual([(f, c, why) for f, c in found for why in [refused(c)] if why], [])

    def test_in_the_docs(self):
        self.check(glob.glob(os.path.join(ROOT, "docs", "*.md")) + [os.path.join(ROOT, "README.md")], 20)

    def test_on_the_page(self):
        self.check(glob.glob(os.path.join(ROOT, "tools", "slothtune", "web", "*.js")), 5)

    def test_one_the_tool_does_not_take_is_caught(self):
        self.assertIn("invalid choice", refused("robot deplooy --project X"))
        self.assertIsNone(refused('robot deploy --project "Black team"'))


class RobotDay(unittest.TestCase):
    def test_its_step_numbers_are_the_tools_own(self):
        steps = read(os.path.join(ROOT, "docs", "ROBOT_DAY.md")).split("## The steps")[1].split("When something")[0]
        self.assertEqual({name: n for n, name in re.findall(r"(\d\.\d+) ([a-z-]+)", steps)}, dict(stages.IDS))


if __name__ == "__main__":
    unittest.main()
