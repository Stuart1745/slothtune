"""Decision 574: decision numbers are for the code and the review notes. What a student reads says what it means."""

import ast
import glob
import os
import re
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAYS = re.compile(r"\bdecisions? \d{2,3}\b", re.I)
COMMENTS = re.compile(r"/\*.*?\*/|<!--.*?-->|(?:^|(?<=[\s;,{}()]))//[^\n]*", re.S | re.M)


def strings(path):
    """Every string in a Python file that isn't a docstring."""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    alone = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
    return [(n.lineno, n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in alone]


class NoDecisionNumbers(unittest.TestCase):
    def test_python(self):
        found = [f"{os.path.basename(f)}:{line}" for f in glob.glob(os.path.join(HERE, "*.py")) for line, s in strings(f) if SAYS.search(s)]
        self.assertEqual(found, [])

    def test_the_page(self):
        found = []
        for f in glob.glob(os.path.join(HERE, "web", "*.js")) + glob.glob(os.path.join(HERE, "web", "*.html")):
            with open(f, encoding="utf-8") as fh:
                text = COMMENTS.sub("", fh.read())
            found += [f"{os.path.basename(f)}: {text[max(0, m.start() - 60):m.end()]}" for m in SAYS.finditer(text)]
        self.assertEqual(found, [])

    def test_the_search_finds_one(self):
        self.assertTrue(SAYS.search(COMMENTS.sub("", 'x = 1; // decision 12\n"older than decision 305"')))
        self.assertFalse(SAYS.search(COMMENTS.sub("", "x = 1; // decision 12\n/* decision\n 13 and decision 14 */")))


class ACommandToPaste(unittest.TestCase):
    def test_a_robots_name_with_a_space_is_quoted(self):
        # Decision 576: `--project Black team` is two words to a shell, and the command fails.
        for f in glob.glob(os.path.join(HERE, "web", "*.js")):
            with open(f, encoding="utf-8") as fh:
                self.assertNotRegex(fh.read(), r"--project \$\{", os.path.basename(f))


if __name__ == "__main__":
    unittest.main()
