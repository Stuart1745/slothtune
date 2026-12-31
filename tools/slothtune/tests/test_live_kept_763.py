"""Decision 763: a reading that says "right now" is kept so while its page is open.

A Test page can show what the robot says: "The robot says, right now: All 8 swerve motor controllers answer
on CAN." The evidence behind it was asked when the problem was opened, when the Troubleshoot tab was come
back to, and when a fix was checked. A check reached minutes later still showed the robot as it was then,
under the words "right now": a plug pulled since, an E-stop pressed since, a robot that had gone.

While the Test page of a check that reads the robot is shown, the page asks every three seconds what the
robot says at this moment (a read of a few milliseconds) and compares it with what the page was drawn
from. Only on a change is the evidence asked again, which redraws the page. Never with a note half typed,
a field in use, a window open over the page, a fix being checked or a test running: the redraw would take
what is being done. A reading the check does not read changes nothing, and a battery's voltage moving
within its level does not either."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from slothtune import diagnose as D, server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
START, END = "  const NOW_MS = 3000;\n", "  setInterval(readAgain, NOW_MS);\n"
BLOCK = JS[JS.index(START):JS.index(END)]

FINE = {"live-gyro": ["ok", "The gyro is connected and ready"], "live-battery-rest": ["ok", ""]}
GONE = {"live-gyro": ["warn", "The gyro says: NOT CONNECTED, ready"], "live-battery-rest": ["ok", ""]}
GYRO = {"id": "gyro", "checks": [{"auto": {"live": ["live-gyro"], "monitor": ["gyro_problem"]}}], "now": FINE}

PAGE = """
const cases = JSON.parse(process.argv[1]);
const out = [];
(async () => {
  for (const x of cases) {
    let asked = 0, refreshed = 0, focused = 0;
    let current = x.current, stepNow = x.step, trShown = x.shown !== false, opening = !!x.opening, redoing = x.redoing || null;
    const root = { contains: e => !!(e && e.inRoot) };
    const noteEl = x.note === undefined ? null : { value: x.note };
    const $ = sel => sel === "#ts-note" ? noteEl : null;
    const modal = { hidden: !x.modal };
    const document = { activeElement: x.focus || null, getElementById: id => id === "modal" ? modal : null };
    const App = { state: x.state || {}, api: async path => {
      if (path !== "/api/trouble/now") throw new Error(path);
      asked++;
      if (x.swap) current = x.swap;
      return x.reply === undefined ? { ok: true, live: x.now } : x.reply;
    } };
    const refreshEvidence = async () => { refreshed++; if (x.fresh) current = x.fresh; if (x.loses) document.activeElement = null; };
    const focusNow = () => { focused++; };
BLOCK
    for (let n = 0; n < (x.ticks || 1); n++) await readAgain();
    out.push([asked, refreshed, focused]);
  }
  console.log(JSON.stringify(out));
})();
""".replace("BLOCK", BLOCK)


def page(*cases):
    base = {"current": GYRO, "step": ["test", 0], "now": FINE, "note": ""}
    out = subprocess.run(["node", "-e", PAGE, json.dumps([dict(base, **x) for x in cases])],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThePage(unittest.TestCase):
    def test_nothing_changed_nothing_redrawn(self):
        self.assertEqual(page({}), [[1, 0, 0]])

    def test_a_change_asks_the_evidence_again_once(self):
        got = page({"now": GONE},                                             # the gyro's plug pulled
                   {"now": {}},                                               # the robot went
                   {"current": dict(GYRO, now={}), "now": FINE},              # a robot came
                   {"current": dict(GYRO, now=GONE), "now": {"live-gyro": ["warn", "The gyro says: connected, calibrating"]}})
        self.assertEqual(got, [[1, 1, 0]] * 4)

    def test_a_page_drawn_before_this_existed_catches_up(self):
        old = {k: v for k, v in GYRO.items() if k != "now"}
        self.assertEqual(page({"current": old}), [[1, 1, 0]])

    def test_what_the_check_does_not_read_changes_nothing(self):
        got = page({"now": dict(FINE, **{"live-battery-rest": ["warn", ""], "live-estop": ["fail", ""]})})
        self.assertEqual(got, [[1, 0, 0]])

    def test_a_refusal_is_not_asked_every_tick(self):
        # Another problem's case is open: the evidence comes back as it was. Asked once for what the robot says.
        self.assertEqual(page({"now": GONE, "ticks": 4}), [[4, 1, 0]])

    def test_once_it_took_the_page_is_quiet_again(self):
        self.assertEqual(page({"now": GONE, "fresh": dict(GYRO, now=GONE), "ticks": 4}), [[4, 1, 0]])

    def test_work_in_hand_is_never_redrawn(self):
        got = page({"now": GONE, "note": "half a note"},
                   {"now": GONE, "focus": {"tagName": "INPUT", "inRoot": True}},
                   {"now": GONE, "focus": {"tagName": "SELECT", "inRoot": True}},
                   {"now": GONE, "modal": True},
                   {"now": GONE, "redoing": {"id": "gyro", "i": 0}},
                   {"now": GONE, "state": {"test": {"running": True}}},
                   {"now": GONE, "opening": True},
                   {"now": GONE, "shown": False})
        self.assertEqual(got, [[0, 0, 0]] * 8, "not even asked")

    def test_a_button_in_focus_or_a_field_elsewhere_does_not_stop_it(self):
        got = page({"now": GONE, "focus": {"tagName": "BUTTON", "inRoot": True}},
                   {"now": GONE, "focus": {"tagName": "INPUT", "inRoot": False}},
                   {"now": GONE, "note": None})
        self.assertEqual([x[:2] for x in got], [[1, 1]] * 3)

    def test_only_a_test_page_of_a_check_that_reads_the_robot(self):
        got = page({"now": GONE, "step": ["again", 0]},
                   {"now": GONE, "step": ["fix", 0]}, {"now": GONE, "step": ["gone", 0]},
                   {"now": GONE, "step": ["end", -1]}, {"now": GONE, "step": None},
                   {"now": GONE, "current": dict(GYRO, checks=[{"auto": {"monitor": ["gyro_problem"]}}])},
                   {"now": GONE, "current": dict(GYRO, checks=[{}])},
                   {"now": GONE, "current": None})
        self.assertEqual(got, [[1, 1, 0]] + [[0, 0, 0]] * 7)

    def test_an_answer_for_a_page_since_left_is_dropped(self):
        got = page({"now": GONE, "swap": dict(GYRO, id="can_errors")}, {"now": GONE, "reply": None}, {"now": GONE, "reply": {"ok": False}})
        self.assertEqual(got, [[1, 0, 0]] * 3)

    def test_focus_the_redraw_took_goes_to_the_question(self):
        got = page({"now": GONE, "focus": {"tagName": "BUTTON", "inRoot": True}, "loses": True},
                   {"now": GONE, "focus": {"tagName": "BUTTON", "inRoot": True}},
                   {"now": GONE, "focus": {"tagName": "BUTTON", "inRoot": False}, "loses": True})
        self.assertEqual([x[2] for x in got], [1, 0, 0])


class Wiring(unittest.TestCase):
    def test_every_three_seconds_and_through_the_evidence_asked_again(self):
        self.assertIn(START + "  const saysNow = (k, now) => JSON.stringify((k.auto.live || []).map(x => (now || {})[x] || null));\n", JS)
        self.assertIn(END, JS)
        self.assertIn('await App.api("/api/trouble/now")', BLOCK)
        self.assertIn("await refreshEvidence();", BLOCK)
        self.assertNotIn("paint(", BLOCK, "the redraw is the evidence's own, in one place")

    def test_decision_761s_note_still_comes_and_goes_without_a_redraw(self):
        hook = JS[JS.index('  App.on("state", () => {'):JS.index("  // Decision 763:")]
        self.assertNotIn("paint(", hook)
        self.assertNotIn("refreshEvidence", hook)


class TheServer(unittest.TestCase):
    READ = [{"id": "live-estop", "level": "ok", "title": "The robot says it is not E-stopped"},
            {"id": "live-battery-rest", "level": "warn", "title": "The battery reads 12.31 V with the robot disabled: under 12.5 V"},
            {"id": "live-gyro", "level": "ok", "title": "The gyro is connected and ready", "moment": True},
            {"id": "live-can-heard", "level": "warn", "title": "arm does not answer on CAN", "moment": True}]
    SAID = {"live-estop": ["ok", ""], "live-battery-rest": ["warn", ""],
            "live-gyro": ["ok", "The gyro is connected and ready"], "live-can-heard": ["warn", "arm does not answer on CAN"]}

    def test_the_words_count_only_for_a_reading_of_the_moment(self):
        self.assertEqual(server._now_said(self.READ), self.SAID)
        # A battery a hundredth of a volt lower is the same answer.
        other = [dict(x, title=x["title"].replace("12.31", "12.30")) for x in self.READ]
        self.assertEqual(server._now_said(other), self.SAID)

    def test_the_page_can_ask_what_the_robot_says_now(self):
        self.assertIs(server.GET["/api/trouble/now"], server.api_trouble_now)
        with mock.patch.object(server, "_live_evidence", lambda: list(self.READ)):
            self.assertEqual(server.api_trouble_now(None), {"ok": True, "live": self.SAID})
        with mock.patch.object(server.S, "link", None):
            self.assertEqual(server.api_trouble_now(None), {"ok": True, "live": {}})

    def test_a_problems_evidence_says_what_it_was_worked_out_from(self):
        reads = []

        def read():
            reads.append(1)
            return list(self.READ)

        with mock.patch.object(server.S, "project", None), mock.patch.object(server.S, "link", None), \
                mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", None), \
                mock.patch.object(server.runs, "list_runs", lambda *a, **k: []), mock.patch.object(server, "_live_evidence", read):
            ev = server.api_diagnose("gyro")
        self.assertEqual(ev["now"], self.SAID)
        self.assertEqual(len(reads), 1, "one read of the robot: what is compared is what was judged")
        c = next(c for c in ev["checks"] if c["short"] == "Gyro connected and ready")
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("yes", "live", ["The gyro is connected and ready"]))

    def test_every_reading_a_check_reads_is_in_what_the_page_compares(self):
        ids = {x for s in D.SYMPTOMS for c in s["checks"] for x in (c.get("auto") or {}).get("live") or []}
        self.assertEqual(len(ids), 8)
        got = server._now_said([{"id": x, "level": "ok", "title": "t"} for x in ids])
        self.assertEqual(set(got), ids)


if __name__ == "__main__":
    unittest.main()
