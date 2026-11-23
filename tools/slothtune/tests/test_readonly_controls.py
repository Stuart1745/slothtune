"""Read-only links (decision 124): every control on the page that writes to the robot is shown off up
front, not refused only after it is pressed.

A static scan of web/*.js. Each place that calls an endpoint the server refuses on a read-only link
(standardnt.ROBOT_WRITES, or App.runTest, which posts /api/test) carries a comment, on its line or
one of the two above it:

    // needs-library: #id, [data-x], [data-x="v"]   the controls that reach it; each is marked
    // needs-library: helper name                    reached through name(); each call of it is checked
    // needs-library: none - why                     no control reaches it on a read-only link

A control is marked when every tag in the same file (or index.html) that matches the selector has
``data-needs-library`` in it (``${cond ? "data-needs-library" : ""}`` counts), or when the file calls
``App.needsLibrary(`` on it. A new robot write with no comment, or a comment naming an unmarked
control, fails here."""

import os
import re
import unittest

from slothtune import standardnt

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
TAGS = ("button", "input", "select", "a", "summary", "label", "li", "div", "span")
NOTE = re.compile(r"needs-library:\s*(.+?)\s*(?:\*/)?$")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def tags(text):
    """Every opening tag of a control-like element, as text, ${...} kept whole."""
    out = []
    for m in re.finditer(r"<(%s)\b" % "|".join(TAGS), text):
        i, depth = m.end(), 0
        while i < len(text):
            if text.startswith("${", i):
                depth += 1
                i += 2
                continue
            c = text[i]
            if depth and c == "{":
                depth += 1
            elif depth and c == "}":
                depth -= 1
            elif not depth and c == ">":
                break
            i += 1
        out.append(text[m.start():i + 1])
    return out


def matches(tag, sel):
    m = re.fullmatch(r"#([\w-]+)", sel)
    if m:
        return re.search(r'\bid="%s"' % re.escape(m.group(1)), tag) is not None
    m = re.fullmatch(r'\[([\w-]+)(?:="([^"]*)")?\]', sel)
    if m:
        attr, val = m.groups()
        if val is None:
            return re.search(r"\s%s(?=[\s=>])" % re.escape(attr), tag) is not None
        return ('%s="%s"' % (attr, val)) in tag
    raise AssertionError("selector this test can't read: " + sel)


def write_calls(line):
    """The robot writes on one line of JavaScript."""
    found = ["App.runTest"] if re.search(r"\bApp\.runTest\(", line) else []
    for path in re.findall(r'App\.api\("(/api/[^"]+)"\s*,', line):
        if path in standardnt.ROBOT_WRITES:
            found.append(path)
    return found


class ReadOnlyControls(unittest.TestCase):
    def setUp(self):
        self.files = sorted(f for f in os.listdir(WEB) if f.endswith(".js"))
        self.html = read("index.html")

    def note_for(self, lines, i):
        for j in (i, i - 1, i - 2):
            if j >= 0:
                m = NOTE.search(lines[j])
                if m:
                    return m.group(1)
        return None

    def marked(self, name, text, sel):
        if re.search(r"App\.needsLibrary\(\$\(\"%s\"" % re.escape(sel), text):
            return True, ""
        hits = [t for t in tags(text) + (tags(self.html) if sel.startswith("#") else []) if matches(t, sel)]
        if not hits:
            return False, "no tag matches it"
        bare = [t for t in hits if "data-needs-library" not in t]
        return not bare, ("not marked: " + bare[0][:160]) if bare else ""

    def test_every_robot_write_is_reached_only_through_marked_controls(self):
        problems, sites = [], 0
        for name in self.files:
            text = read(name)
            lines = text.split("\n")
            helpers, checked = set(), set()
            pending = [(i, write_calls(l)) for i, l in enumerate(lines)]
            pending = [(i, w) for i, w in pending if w]
            while pending:
                i, what = pending.pop()
                if i in checked:
                    continue
                checked.add(i)
                sites += 1
                where = f"{name}:{i + 1} ({', '.join(what)})"
                note = self.note_for(lines, i)
                if note is None:
                    problems.append(where + ": a robot write with no needs-library comment")
                    continue
                if note.startswith("none"):
                    if len(note) < 12:
                        problems.append(where + ": 'none' needs a reason")
                    continue
                m = re.fullmatch(r"helper ([A-Za-z_$][\w$]*)", note)
                if m:
                    fn = m.group(1)
                    if fn in helpers:
                        continue
                    helpers.add(fn)
                    call = re.compile(r"(?<![\w.$])%s\(" % re.escape(fn))
                    define = re.compile(r"(function\s+%s\(|^\s*(async\s+)?%s\([^)]*\)\s*\{)" % ((re.escape(fn),) * 2))
                    callers = [j for j, l in enumerate(lines) if call.search(l) and not define.search(l)]
                    if not callers:
                        problems.append(where + f": helper {fn} has no callers in {name}")
                    pending += [(j, [fn + "()"]) for j in callers]
                    continue
                for sel in [s.strip() for s in note.split(",") if s.strip()]:
                    ok, why = self.marked(name, text, sel)
                    if not ok:
                        problems.append(f"{where}: {sel} {why}")
        self.assertGreater(sites, 30)
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_the_page_lists_the_same_writes_as_the_server(self):
        m = re.search(r"const ROBOT_WRITES = \[(.*?)\];", read("app.js"), re.S)
        self.assertIsNotNone(m)
        self.assertEqual(set(re.findall(r'"(/api/[^"]+)"', m.group(1))), set(standardnt.ROBOT_WRITES))

    def test_marks_follow_the_server_reason_and_new_controls(self):
        app = read("app.js")
        # The mark and the blocked tap give the server's own reason when it sent one.
        self.assertIn("App.state.readonly_why || RO_SHORT", app)
        # Controls drawn after the header paints (modals, tab bodies) are marked when they appear.
        self.assertIn("MutationObserver", app)
        # Hold to run is a pointer hold, not a click: it checks for itself.
        self.assertRegex(app, r"function holdDeadman\(e\) \{[^}]*App\.readonly\(\)")


if __name__ == "__main__":
    unittest.main()
