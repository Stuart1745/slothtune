"""Decision 768: the hand test beside a check says what it found on the check, and in the case.

Five checks have the hand test on the drawing beside them: the tool names a corner, a person rolls or turns
it, and the corner that moved is the one that file drives. The verdict showed only beside the drawing: the
check's own page suggested nothing, and What we tried had no line for it.

A test that ended now speaks to those checks for fifteen minutes, as the Wiggle test does (decision 766). Each
check hears only what it asks: "does only that corner move?" is answered No by a swap, not by a wheel that
counts backwards. Nothing is kept from the simulator, which has no wheel to roll."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog, server
from slothtune import diagnose as D
from slothtune.tests import test_handtest as H

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
VIEW = (WEB / "robotview.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")
NOW = 1_800_000_000.0
SWAP = "Rolled FL, BL moved +2.4 in: the drive IDs in frontleft.json and backleft.json are swapped."
BACK = "FR counts backwards: flip inverted.drive in frontright.json."
NOTHING = "BR: nothing moved in 20 s. Is its drive encoder read?"


def r(what, text="", kind="wheel"):
    return {"kind": kind, "name": "frontleft", "what": what, "text": text}


def hand(*results, kinds=("wheel",), done=True, age=60):
    return {"robot": "Robot", "kinds": list(kinds), "done": done, "results": list(results), "t": NOW - age}


def asked(sid, short, h, fixed=None):
    ev = {"id": sid, "checks": [{"short": c["short"]} for c in D.BY_ID[sid]["checks"]]}
    at = next(i for i, c in enumerate(ev["checks"]) if c["short"] == short)
    out = D.add_hand(ev, h, {at: fixed} if fixed else {}, NOW)["checks"]
    return out[at], [c["short"] for c in out if "suggest" in c]


DIRECTION = ("robot_wrong_direction", "Wheels count up rolled forward")
ALONE = ("drives_sideways", "One wheel rolled, one moves")
TURNED = ("drives_sideways", "One module turned, one moves")
BOTH = ("sim_ok_robot_wrong", "Each corner moves alone")
ENCODER = ("drive_encoder", "Each wheel counts up, alone")


class TheChecks(unittest.TestCase):
    def test_every_check_with_a_hand_test_that_ends_and_what_it_moves(self):
        kinds = {"wheel": ("wheel",), "steer": ("steer",), "both": ("wheel", "steer")}
        want = {(s["id"], c["short"]): kinds[c["handtest"]] for s in D.SYMPTOMS for c in s["checks"] if c.get("handtest") in kinds}
        self.assertEqual({k: v[0] for k, v in D.HAND_CHECKS.items()}, want)
        self.assertEqual(len(want), 5)

    def test_a_clean_whole_test_suggests_yes(self):
        ok = [r("ok")] * 4
        for key in (DIRECTION, ALONE, ENCODER):
            c, others = asked(*key, hand(*ok))
            self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("yes", "hand", ["Every corner moved alone, and the right way"]))
            self.assertEqual(others, [key[1]], "only the check it runs beside")

    def test_a_swap_answers_every_check_that_rolls_wheels(self):
        for key in (DIRECTION, ALONE, ENCODER):
            c, _ = asked(*key, hand(r("swap", SWAP), r("ok"), r("swap", SWAP), r("ok")))
            self.assertEqual((c["suggest"], c["evidence"]), ("no", [SWAP.rstrip(".") + ", and 1 more finding"]))

    def test_a_wheel_that_counts_backwards_is_not_a_swap(self):
        h = hand(r("ok"), r("back", BACK), r("ok"), r("ok"))
        self.assertEqual(asked(*DIRECTION, h)[0]["evidence"], [BACK.rstrip(".")])
        self.assertEqual(asked(*ENCODER, h)[0]["suggest"], "no")
        self.assertNotIn("suggest", asked(*ALONE, h)[0], "the question is whether only that corner moves: the person answers")

    def test_nothing_moving_is_about_the_encoder_only(self):
        h = hand(r("ok"), r("ok"), r("ok"), r("nothing", NOTHING))
        self.assertEqual(asked(*ENCODER, h)[0]["evidence"], ["BR: nothing moved in 20 s"])
        for key in (DIRECTION, ALONE):
            self.assertNotIn("suggest", asked(*key, h)[0], "nobody may have rolled it")

    def test_only_the_parts_that_were_moved_speak(self):
        self.assertNotIn("suggest", asked(*TURNED, hand(*[r("ok")] * 4))[0])
        self.assertNotIn("suggest", asked(*BOTH, hand(*[r("ok")] * 4))[0])
        both = hand(*[r("ok")] * 4, *[r("swap", "Turned FL, FR moved +30\u00b0: swapped.", "steer")] * 2, kinds=("wheel", "steer"))
        self.assertEqual(asked(*ALONE, both)[0]["suggest"], "yes", "Live's test moves both: its wheels were fine")
        self.assertEqual(asked(*TURNED, both)[0]["suggest"], "no")
        self.assertEqual(asked(*BOTH, both)[0]["suggest"], "no")

    def test_a_test_stopped_early_never_says_fine(self):
        self.assertNotIn("suggest", asked(*ALONE, hand(r("ok"), done=False))[0])
        self.assertEqual(asked(*ALONE, hand(r("swap", SWAP), done=False))[0]["suggest"], "no")

    def test_age_and_the_fix(self):
        h = [r("swap", SWAP)]
        self.assertNotIn("suggest", asked(*ALONE, hand(*h, age=901))[0])
        c, _ = asked(*ALONE, hand(*h), fixed=NOW - 30)
        self.assertEqual(("suggest" in c, c["hand_before"]), (False, SWAP.rstrip(".")))
        self.assertEqual(asked(*ALONE, hand(*h), fixed=NOW - 300)[0]["suggest"], "no")
        self.assertNotIn("suggest", asked(*ALONE, None)[0])

    def test_a_swap_is_not_sent_down_the_path_that_flips_an_inversion(self):
        c = next(c for c in D.BY_ID[DIRECTION[0]]["checks"] if c["short"] == DIRECTION[1])
        steps = D.sentences(c["fix"])
        self.assertEqual(steps[0], "If another corner counts, see 'Drives sideways when pushed forward'.")
        self.assertEqual(steps[-1], "Deploy the code.")
        self.assertIn("Another corner moves: CAN IDs are swapped", c["if_no"])


class _Project:
    name = "Robot"


class _Link:
    def is_connected(self):
        return True


class TheServer(unittest.TestCase):
    BODY = {"kinds": ["wheel"], "done": True, "results": [r("swap", SWAP), r("ok"), r("ok"), r("ok")]}

    def post(self, body, sim=False, other=None, link=_Link(), target="robot"):
        seen = []
        with mock.patch.multiple(server.S, project=_Project(), link=link, hand=None), mock.patch.object(server.S, "target", target), \
                mock.patch.multiple(server, _in_sim=lambda: sim, _other_robot=lambda: other,
                                    _case_add=lambda kind, **f: seen.append((kind, f)) or True):
            out = server.api_trouble_hand(body)
            return out["kept"], server._hand_found(), seen

    def test_it_is_kept_and_the_case_gets_a_line(self):
        kept, h, seen = self.post(self.BODY)
        self.assertTrue(kept)
        self.assertEqual((h["kinds"], h["done"], [x["what"] for x in h["results"]]), (["wheel"], True, ["swap", "ok", "ok", "ok"]))
        self.assertEqual(seen, [("hand", {"ok": False, "done": True, "parts": ["wheel"], "said": SWAP.rstrip(".")})])
        self.assertEqual(self.post(dict(self.BODY, results=[r("ok")] * 4))[2][0][1]["ok"], True)
        self.assertIn("hand", caselog.KINDS)

    def test_not_from_the_simulator_another_robot_or_no_robot(self):
        for how in ({"sim": True}, {"target": "sim"}, {"other": "Other"}, {"link": None}):
            self.assertEqual(self.post(self.BODY, **how), (False, None, []), how)

    def test_what_is_no_hand_test_is_not_kept(self):
        for body in (None, [], {}, {"kinds": ["wheel"]}, {"kinds": ["arm"], "results": [r("swap")]},
                     {"kinds": ["wheel"], "results": ["x", {"kind": "steer", "what": "ok"}, {"kind": "wheel", "what": "bad"}]}):
            self.assertEqual(self.post(body), (False, None, []), body)

    def test_another_robots_test_says_nothing_here(self):
        with mock.patch.multiple(server.S, project=_Project(), hand=dict(hand(r("ok")), robot="Other")):
            self.assertIsNone(server._hand_found())

    def test_it_is_routed_and_laid_on_the_checks(self):
        self.assertIs(server.POST["/api/trouble/hand"], server.api_trouble_hand)
        src = Path(server.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
        body = src[src.index("def api_diagnose(sid):"):src.index("def _last_runs_seen(ev):")]
        self.assertIn("diagnose.add_hand(ev, _hand_found(), _open_fixes(sid), time.time(), _last_fix())", body)


RUN = """
const posts = [], heard = [], on = {};
const App = { live: { names: %s }, connected: () => true, modules: () => [], on: (e, f) => { on[e] = f; },
  emit: (e, d) => heard.push(e), runTest: () => new Promise(() => {}),
  api: (p, b) => { posts.push([p, b]); return Promise.resolve({ ok: true, kept: true }); } };
"""


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class TheTest(unittest.TestCase):
    """The real HandRun and HandTest, driven by made-up frames."""

    def run_hand(self, moves, stop_after=None):
        """``moves``: for each corner told, (the corner that moves, meters). Returns what was posted and heard."""
        run = VIEW[VIEW.index("const HandRun = (() => {"):VIEW.index("// The hand test and the straight check on a drawing")]
        body = RUN % json.dumps(H.NAMES) + run + """
let now = 0;
Object.defineProperty(globalThis, "performance", { value: { now: () => now * 1000 } });
const pos = [0, 0, 0, 0], frame = dt => { now += dt; on.live({ live: { pos: pos.slice(), steer: [0, 0, 0, 0] } }); };
HandRun.start(["wheel"]);
const moves = %s, stop = %s;
for (let i = 0; i < moves.length; i++) {
  frame(0.1); frame(0.5); frame(0.1);
  pos[moves[i][0]] += moves[i][1];
  frame(0.1);
  if (stop === i) { HandRun.stop(); break; }
  frame(1.6);
}
setTimeout(() => console.log(JSON.stringify({ posts: posts.filter(p => p[0] !== "/api/abort"), heard, running: HandRun.now().running })), 20);
""" % (json.dumps(moves), json.dumps(stop_after))
        return H.run_js(body)

    def test_a_whole_test_is_posted_once_with_what_each_corner_did(self):
        out = self.run_hand([[2, 0.06], [1, -0.06], [0, 0.06], [3, 0.06]])
        self.assertEqual([p[0] for p in out["posts"]], ["/api/trouble/hand"])
        b = out["posts"][0][1]
        self.assertEqual((b["kinds"], b["done"], [x["what"] for x in b["results"]]), (["wheel"], True, ["swap", "back", "swap", "ok"]))
        self.assertEqual((out["heard"], out["running"]), (["hand"], False))
        c, _ = asked(*ALONE, dict(b, t=NOW - 5))
        self.assertEqual(c["evidence"], ["Rolled FL, BL moved +2.4 in: the drive IDs in frontleft.json and backleft.json are swapped, and 1 more finding"])

    def test_one_stopped_early_is_kept_only_for_what_it_found(self):
        self.assertEqual(self.run_hand([[0, 0.06], [1, 0.06]], stop_after=1)["posts"], [])
        b = self.run_hand([[2, 0.06], [1, 0.06]], stop_after=0)["posts"][0][1]
        self.assertEqual((b["done"], [x["what"] for x in b["results"]]), (False, ["swap"]))


class ThePage(unittest.TestCase):
    def test_it_is_said_as_the_hand_tests_own_finding(self):
        self.assertIn('hand: "The hand test just found:"', JS)

    def test_one_from_before_the_fix_says_to_run_it_again(self):
        line = next(x for x in JS.split("\n") if x.lstrip().startswith("if (k.hand_before) return "))
        for part in ('data-tip="trouble.hand-before"', "<b>The last hand test was made before ${theFix}.</b>",
                     "<span>Before the fix: ${esc(k.hand_before)}.</span>", "<span>Run it again, on the drawing of the robot.</span>"):
            self.assertIn(part, line)
        self.assertLess(JS.index('    if (fixing) return "";\n'), JS.index("if (k.hand_before) return "))
        self.assertIn('"trouble.hand-before": ["The last hand test was run before a fix you marked done since', TIPS)

    def test_the_case_shows_the_line(self):
        at = JS.index('} else if (e.kind === "hand") {')
        line = JS[at:JS.index('} else if (e.kind === "wiggle")', at)]
        self.assertIn("text = `Ran the <b>hand test</b> (${what})", line)
        self.assertIn('if (!e.ok) { mark = "\\u2715"; tone = "bad"; }', line)

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_the_page_takes_it_at_once_but_never_over_a_note_half_typed(self):
        block = JS[JS.index("  let handNew = false;"):JS.index("  setInterval(handAgain, NOW_MS);")]
        js = """
const on = {}, App = { on: (e, f) => { on[e] = f; } }, note = { value: "" }, root = { contains: () => false };
const $ = () => note, document = { activeElement: null, getElementById: () => ({ hidden: true }) };
let trShown = true, current = {}, opening = false, redoing = false, asked = 0;
const refreshEvidence = async () => { asked++; }, focusNow = () => {};
""" + block + """
(async () => {
  const out = [];
  await handAgain(); out.push(asked);
  note.value = "half a no"; on.hand(); out.push(asked);
  note.value = ""; await handAgain(); out.push(asked);
  await handAgain(); out.push(asked);
  on.hand(); out.push(asked);
  console.log(JSON.stringify(out));
})();"""
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual((out.stderr, json.loads(out.stdout or "null")), ("", [0, 0, 1, 1, 2]))


if __name__ == "__main__":
    unittest.main()
