"""Decision 687: a fix is not blamed for what the logs said before it.

After "I did the fix" the tool read the same Driver Station session again: the robot was not back on yet, or
had never been switched off, so there was no newer one. The drop from before the fix was still in it, and the
page said "Checked again, and the tool still finds it" before anything had been tested. Now the fix goes on
the record first, and a line of the network check counts against it only when something was added after it."""

import json
import os
import shutil
import struct
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog, diagnose, dslog as D, server
from slothtune.tests.test_dslog import record
from slothtune.tests.test_old_session_682 import KNOWN

JS = (Path(__file__).resolve().parent.parent / "web" / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
START = 1_800_000_000.0         # the session's first record, unix seconds
NAME = "2027_01_15 08_00_00 Fri"
ONE = "The link to the robot dropped 1 time (longest 0.2 s), 1 while enabled"
TWO = "The link to the robot dropped 2 times (longest 0.2 s), 2 while enabled"
RADIO = "Radio power, Ethernet tight"


def drive(n):
    return [record("teleop", volts=12.4 + 0.01 * (i % 3)) for i in range(n)]


def drop():
    return [record(None) for _ in range(10)]        # 0.2 s with nothing from the robot, while enabled


def session(d, recs):
    with open(os.path.join(d, NAME + ".dslog"), "wb") as fh:
        fh.write(struct.pack(">iqQ", 4, int(START - D.LV_EPOCH), 0) + b"".join(recs))


def drops_of(checks):
    return next(((c["level"], c["title"]) for c in checks if c["id"] == "dslog-drops"), None)


class AsOf(unittest.TestCase):
    """What a session had to say by a time: its records up to then, and nothing after."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(D._AS_OF.clear)
        D._AS_OF.clear()
        session(self.d, drive(1500) + drop() + drive(3100))          # a drop 30 s in, then a minute of driving

    def then(self, seconds):
        return drops_of(D.checks_as_of(NAME, START + seconds, [self.d]))

    def test_the_whole_session_has_the_drop(self):
        s = D.latest_summary([self.d])
        self.assertEqual((s["name"], drops_of(D.checks(s))), (NAME, ("fail", ONE)))

    def test_before_the_drop_it_was_not_there(self):
        self.assertEqual(self.then(20.0)[0], "info", "20 s in: a link too short to judge, and no drop")

    def test_after_the_drop_it_reads_as_the_whole_session_does(self):
        self.assertEqual(self.then(60.0), ("fail", ONE))
        self.assertEqual(self.then(500.0), ("fail", ONE), "a time after the session ended: all of it")

    def test_a_drop_after_that_time_is_not_in_it(self):
        session(self.d, drive(1500) + drop() + drive(3100) + drop() + drive(200))
        self.assertEqual(drops_of(D.checks(D.latest_summary([self.d]))), ("fail", TWO))
        self.assertEqual(self.then(60.0), ("fail", ONE), "what it said when the fix was marked")

    def test_a_session_that_began_later_or_is_not_there_says_nothing(self):
        self.assertEqual(D.checks_as_of(NAME, START - 5.0, [self.d]), [])
        self.assertEqual(D.checks_as_of("2027_01_08 08_00_00 Fri", START + 60.0, [self.d]), [])

    def test_a_log_that_ran_on_past_the_time_is_read_once(self):
        first = D.checks_as_of(NAME, START + 60.0, [self.d])
        with mock.patch("slothtune.dsjoin.read", side_effect=AssertionError("read again")), \
                mock.patch("slothtune.dsjoin.stamp", side_effect=AssertionError("looked at again")):
            self.assertIs(D.checks_as_of(NAME, START + 60.0, [self.d]), first)

    def test_one_that_ended_before_the_time_is_read_again_when_it_grows(self):
        self.assertEqual(self.then(92.5), ("fail", ONE))               # the log ends at 92.2 s: it may still be growing
        session(self.d, drive(1500) + drop() + drive(3200) + drop() + drive(200))      # it grew: a drop at 94.2 s
        os.utime(os.path.join(self.d, NAME + ".dslog"), (START + 200, START + 200))
        self.assertEqual(self.then(92.5), ("fail", ONE), "the second drop came after that time")
        self.assertEqual(self.then(120.0), ("fail", TWO))


def net(*lines):
    return {"checks": [dict({"group": D.GROUP, "why": ""}, **x) for x in lines]}


DROPPED = {"id": "dslog-drops", "level": "fail", "title": ONE}
RADIO_FINE = {"id": "robotlog-radio", "level": "ok", "title": "The radio answered the roboRIO all through the robot's last log", "group": "The robot's last match"}
RADIO_LOST = {"id": "robotlog-radio", "level": "fail", "title": "The radio stopped answering the roboRIO 1 time in the robot's last log",
              "group": "The robot's last match"}


class Evaluate(unittest.TestCase):
    def radio(self, said, before=None):
        ev = diagnose.evaluate("comms_drops", net=said, net_before=before)
        i = next(n for n, k in enumerate(ev["checks"]) if k["short"] == RADIO)
        return i, ev["checks"][i], ev

    def test_the_check_asks_the_driver_stations_log(self):
        i, k, ev = self.radio(net(DROPPED))
        self.assertEqual((k["auto_answer"], k["evidence"], k["net"], ev["first_failing"]), ("no", [ONE], "said", i))

    def test_a_line_from_before_its_fix_is_not_a_finding(self):
        i, _, _ = self.radio(net(DROPPED))
        _, k, ev = self.radio(net(DROPPED), {i: {"ids": ["dslog-drops"], "ran": True}})
        self.assertNotIn("auto_answer", k)
        self.assertNotIn("suggest", k)
        self.assertEqual((k["net_before"], k["net_before_ran"], k["net"]), ([ONE], True, "said"), "the network check still runs after the next fix")
        self.assertIsNone(ev["first_failing"])

    def test_a_network_check_older_than_the_fix_says_so(self):
        i, _, _ = self.radio(net(DROPPED))
        _, k, _ = self.radio(net(DROPPED), {i: {"ids": ["dslog-drops"], "ran": False}})
        self.assertEqual(k["net_before"], [ONE])
        self.assertNotIn("net_before_ran", k)

    def test_another_checks_fix_changes_nothing_here(self):
        i, _, _ = self.radio(net(DROPPED))
        _, k, _ = self.radio(net(DROPPED), {i - 1: {"ids": ["dslog-drops"], "ran": True}})
        self.assertEqual(k["auto_answer"], "no")
        self.assertNotIn("net_before", k)

    def test_a_line_of_its_own_that_was_fine_is_no_answer_for_what_was_fixed(self):
        i, _, _ = self.radio(net(DROPPED))
        _, k, _ = self.radio(net(DROPPED, RADIO_FINE), {i: {"ids": ["dslog-drops"], "ran": True}})
        self.assertNotIn("suggest", k, "it read 'The network check found this fine' over a fix nobody had tested")
        self.assertEqual(k["net_before"], [ONE])

    def test_something_new_on_another_line_is_still_found(self):
        i, _, _ = self.radio(net(DROPPED))
        _, k, _ = self.radio(net(DROPPED, RADIO_LOST), {i: {"ids": ["dslog-drops"], "ran": True}})
        self.assertEqual((k["auto_answer"], k["evidence"]), ("no", [RADIO_LOST["title"]]), "only what is not from before the fix")
        self.assertNotIn("net_before", k)


T = 1_800_000_500.0             # when the fix was marked done


class Server(unittest.TestCase):
    """Which lines are from before a fix: server._net_before_fix."""

    def setUp(self):
        self.entries = [{"t": T - 300, "kind": "open"}, {"t": T, "kind": "answer", "check": 3, "after": True, "why": "fixed"}]
        self.as_of = [dict(DROPPED, group=D.GROUP)]
        self.asked = []
        for target, name, value in (
                (server.S, "project", types.SimpleNamespace(name="R")), (server.S, "netcheck_at", T + 20), (server.S, "netcheck_match", None),
                (server, "_keeps_cases", lambda: True),
                (caselog, "open_case", lambda robot, sid, title, create=True: ({"entries": self.entries}, True)),
                (D, "checks_as_of", lambda name, t: self.asked.append((name, t)) or self.as_of)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def before(self, *lines):
        said = net(*lines)
        said["ds_log"] = {"name": NAME}
        return server._net_before_fix("comms_drops", said)

    def test_a_session_line_that_reads_as_it_did_at_the_fix(self):
        self.assertEqual(self.before(DROPPED), {3: {"ids": ["dslog-drops"], "ran": True}})
        self.assertEqual(self.asked, [(NAME, T)], "the session the network check read, as of the fix")

    def test_a_new_drop_since_the_fix_counts(self):
        self.assertEqual(self.before(dict(DROPPED, title=TWO)), {3: {"ids": [], "ran": True}})

    def test_a_line_from_an_earlier_day_is_matched_without_its_age(self):
        old = dict(DROPPED, level="warn", then="fail", old="22 days ago", title=ONE + " (22 days ago)")
        self.assertEqual(self.before(old), {3: {"ids": ["dslog-drops"], "ran": True}})

    def test_what_the_laptop_shows_right_now_is_never_from_before(self):
        live = {"id": "robot-ping", "level": "fail", "title": "No answer from the robot", "group": "Robot network"}
        self.assertEqual(self.before(live, DROPPED), {3: {"ids": ["dslog-drops"], "ran": True}})

    def test_passes_and_notes_are_left_alone(self):
        self.assertEqual(self.before(dict(DROPPED, level="ok"), dict(DROPPED, id="dslog-trip", level="info")), {3: {"ids": [], "ran": True}})

    def test_a_network_check_that_has_not_run_since_the_fix_is_all_from_before(self):
        live = {"id": "robot-ping", "level": "fail", "title": "No answer from the robot", "group": "Robot network"}
        with mock.patch.object(server.S, "netcheck_at", T - 30):
            self.assertEqual(self.before(live, DROPPED), {3: {"ids": ["dslog-drops", "robot-ping"], "ran": False}})
        self.assertEqual(self.asked, [], "no log is read for that")

    def test_a_match_log_made_before_the_fix(self):
        with mock.patch.object(server.S, "netcheck_match", ({"robotlog-radio"}, T - 3600)):
            self.assertEqual(self.before(RADIO_LOST), {3: {"ids": ["robotlog-radio"], "ran": True}})
        with mock.patch.object(server.S, "netcheck_match", ({"robotlog-radio"}, T + 60)):
            self.assertEqual(self.before(RADIO_LOST), {3: {"ids": [], "ran": True}}, "a match played after the fix")

    def test_the_newest_fix_of_a_check_is_the_one_that_counts(self):
        self.entries.append({"t": T + 100, "kind": "answer", "check": 3, "after": True, "why": "fixed"})
        with mock.patch.object(server.S, "netcheck_at", T + 120):
            self.before(DROPPED)
        self.assertEqual(self.asked, [(NAME, T + 100)])

    def test_no_fix_on_the_record_or_no_record(self):
        self.entries[:] = [{"t": T, "kind": "answer", "check": 3, "after": True}, {"t": T, "kind": "answer", "check": 3, "a": "no"}]
        self.assertEqual(self.before(DROPPED), {}, "asked again for another reason, and a plain No")
        self.entries.append({"t": T, "kind": "answer", "check": 3, "after": True, "why": "fixed"})
        with mock.patch.object(server, "_keeps_cases", lambda: False):
            self.assertEqual(self.before(DROPPED), {})
        with mock.patch.object(caselog, "open_case", lambda *a, **k: (None, False)):
            self.assertEqual(self.before(DROPPED), {})

    def test_a_log_it_cant_read_leaves_the_lines_as_they_were(self):
        with mock.patch.object(D, "checks_as_of", side_effect=RuntimeError("unreadable")), mock.patch.object(server, "_trace", lambda: None):
            self.assertEqual(self.before(DROPPED), {})

    def test_the_page_is_given_it(self):
        src = Path(server.__file__).read_text(encoding="utf-8")
        self.assertIn("yagslcfg.not_judged(S.project), _net_before_fix(sid, net))", src)
        self.assertIn("    S.netcheck_match = match\n", src.replace("\r\n", "\n"))


def cut(a, b):
    return JS[JS.index(a):JS.index(b)]


REDO = ("const did = [];\nlet current = { id: 'p', checks: JSON.parse(process.argv[1]) };\n"
        "const caseSend = async b => { did.push(`on the record: ${b.why}, check ${b.check}`); if (process.argv[2] === 'left') current = { id: 'other', checks: [] }; };\n"
        "const App = { checkNetworks: async () => { did.push('network check'); return {}; }, toast: () => {} };\n"
        "const recheck = (i, stamped) => did.push('check again ' + i + (stamped ? ', stamped already' : ''));\n"
        + cut("  async function redoFix(i) {", '  // "I fixed it, check again": ask the robot and the files again')
        + "redoFix(1).then(() => console.log(JSON.stringify(did)));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def redo(self, checks, how=""):
        out = subprocess.run(["node", "-e", REDO, json.dumps(checks), how], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def known(self, *cases):
        out = subprocess.run(["node", "-e", KNOWN, json.dumps(list(cases))], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_fix_is_on_the_record_before_anything_is_read_again(self):
        self.assertEqual(self.redo([{}, {"net": "said", "auto_answer": "no"}]),
                         ["on the record: fixed, check 1", "network check", "check again 1, stamped already"])
        self.assertEqual(self.redo([{}, {"auto_answer": "no"}]), ["on the record: fixed, check 1", "check again 1, stamped already"])

    def test_a_person_who_left_meanwhile_is_not_pulled_back(self):
        self.assertEqual(self.redo([{}, {"net": "said"}], "left"), ["on the record: fixed, check 1"])

    def test_a_fix_made_from_the_page_still_stamps_itself(self):
        self.assertIn('    if (!stamped) await caseSend({ action: "answer", check: i, after: true, why: "fixed" }, true);\n', JS)
        self.assertEqual(JS.count(")) recheck(i);"), 2, "Preview the fix, and a flip")

    def test_the_walk_says_the_logs_have_nothing_new(self):
        k = {"net": "said", "net_before": [ONE], "net_before_ran": True, "auto": {"net": ["dslog-drops"]}}
        said, fixing = self.known([k, None], [k, "no"])
        self.assertEqual(said, '<div class="ts-note" data-tip="trouble.net-before" data-quiet><b>The logs show nothing new since the fix.</b>'
                               f"<span>Before the fix: {ONE}.</span></div>")
        self.assertEqual(fixing, "", "the fix step shows only what was found")

    def test_one_that_has_not_run_since_offers_it(self):
        k = {"net": "said", "net_before": [ONE], "auto": {"net": ["dslog-drops"]}}
        own, none = self.known([dict(k, action={"type": "netcheck"}), None], [k, None])
        self.assertIn("<b>The network check has not run since the fix.</b>", own)
        self.assertIn("<span>Press Check the networks.</span>", own)
        self.assertNotIn("<button", own, "the check has its own button for it")
        self.assertIn('data-act=\'{"type":"netcheck"}\'', none)

    def test_what_is_found_now_comes_first(self):
        k = {"net": "said", "net_before": [ONE], "net_before_ran": True, "auto_answer": "no", "evidence": ["No answer from the robot"]}
        (found,) = self.known([k, None])
        self.assertIn("The tool found: not fine.", found)
        self.assertNotIn("nothing new", found)


LINE = ("const esc = s => String(s), clock = () => '9:35 PM', dayOf = () => 'Dec 29', App = { netHeld: () => false };\nlet caseNow = null;\n"
        + cut("  const stamp = t =>", "  function logHtml(c, live) {")
        + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(e => logLine(e, 0, true))));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Record(unittest.TestCase):
    """What we tried: the network check that ran after a fix is not written down as the fix failing."""

    def lines(self, *entries):
        out = subprocess.run(["node", "-e", LINE, json.dumps([dict(e, kind="netcheck", t=T) for e in entries])],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_a_failure_from_before_the_fix_is_said_and_not_marked(self):
        new, old, some = self.lines({"fails": 1, "found": [ONE]}, {"fails": 1, "found": [ONE], "before_fix": 1},
                                    {"fails": 3, "found": [ONE], "before_fix": 1, "warns": 2})
        self.assertIn(f"Checked the networks: 1 check failed ({ONE}).", new)
        self.assertIn('class="ts-log-row bad"', new)
        self.assertIn(f"Checked the networks: 1 check failed ({ONE}), from before the fix.", old)
        self.assertIn('<li class="ts-log-row">', old, "no mark against the fix")
        self.assertIn(f"3 checks failed ({ONE}), 1 of them from before the fix, 2 warnings.", some)
        self.assertIn('class="ts-log-row bad"', some)

    def test_the_server_counts_them_for_the_case_being_worked(self):
        src = Path(server.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertIn('        old = {x for v in _net_before_fix(S.case.get("symptom"), r).values() for x in v["ids"]} if S.case else set()\n', src)
        self.assertIn('                  before_fix=sum(1 for c in bad if c.get("id") in old) or None)\n', src)


if __name__ == "__main__":
    unittest.main()
