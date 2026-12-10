"""The Learn lessons' try-it simulators (web/trainers.js), ported from the Python examples in Tyler
Veness's Controls Engineering in FRC: run in Node, each must reproduce the book's own numbers, draw,
and keep the book's BSD notice. REV only: no other motor maker is named."""

import json
import os
import re
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def run_js(body):
    # On stdin: the file is longer than a Windows command line may be.
    out = subprocess.run(["node", "-"], input=read("trainers.js") + "\n" + body,
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class SourceTest(unittest.TestCase):
    def test_the_books_license_and_credit_are_kept(self):
        src = read("trainers.js")
        self.assertIn("Copyright 2017 Tyler Veness", src)
        self.assertIn("Redistributions of source code must retain the above copyright notice", src)
        self.assertIn("Neither the name of the copyright holder", src)
        self.assertIn("https://github.com/calcmogul/controls-engineering-in-frc", src)
        self.assertIn("Changes: ported to JavaScript", src)

    def test_rev_only(self):
        src = read("trainers.js")
        for word in ("CIM", "775", "Kraken", "Falcon", "Talon", "CTRE", "Phoenix", "VEX"):
            self.assertIsNone(re.search(r"\b" + word, src), word)

    def test_loaded_before_the_lessons(self):
        html = read("index.html")
        self.assertLess(html.index('src="trainers.js"'), html.index('src="learn.js"'))


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class BookNumbersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_js("""
const S = Trainers.sim, out = {};
const k = S.kalmanWalls({ r: 10, qVel: 0.1, p0Scale: 1 });
out.kalman = [k.robotSd[98], k.wallSd[98], k.finalRobotSd, k.finalWallSd];
const ks = S.kalmanWalls({ r: 10, qVel: 0.1, p0Scale: 1, smooth: true });
out.smooth = [ks.robotSd[50], ks.robotSdFilter[50]];
const kh = S.kalmanWalls({ r: 10, qVel: 0.1, p0Scale: 1, hide: true });
out.hide = [kh.wallSd[60], k.wallSd[60]];
const fly = S.flywheelPlant(S.BOOK_FLY_MOTOR, 1, 0.00032, 12 / 18);
out.fly = [fly.a, fly.b];
const el = S.elevatorPlant(S.BOOK_ELEV_MOTOR, 2, 6.803886, 0.02762679089, 42 / 12 * 40 / 14);
out.elev = [el.a, el.b];
const kp = S.kiDefaultKp("book"), tgt = 942.4778 / (fly.b * 12 / -fly.a) * 100;
const base = { preset: "book", kp, clamp: true, target: tgt };
out.p = S.kiFF(Object.assign({}, base, { ki: 0, ff: false }));
out.i1 = S.kiFF(Object.assign({}, base, { ki: 0.01, ff: false }));
out.i2 = S.kiFF(Object.assign({}, base, { ki: 0.2, ff: false }));
out.ff = S.kiFF(Object.assign({}, base, { ki: 0, ff: true }));
for (const k2 of ["p", "i1", "i2", "ff"]) out[k2] = [out[k2].leftoverPct, out[k2].overshootPct, out[k2].R];
out.crit = [S.responseTypes({ K: 6.268 }).overshootPct, S.responseTypes({ K: 6.25 }).zeta,
  S.responseTypes({ K: 120 }).overshootPct, S.responseTypes({ K: 3 }).overshootPct];
const z = S.zohRate({ mode: "method", T: 0.1 });
out.euler = [z.eulerPeak, z.runs.zoh.x[50], z.runs.backward.x[50], z.runs.bilinear.x[50]];
out.euler01 = S.zohRate({ mode: "method", T: 0.01 }).eulerPeak;
const pr = S.profiles({ goal: 50, maxV: 7, maxA: 3.5, jerkT: 1, dt: 0.05 });
out.prof = [pr.tr.total, pr.sc.total, pr.tr.x[pr.tr.x.length - 1], pr.sc.x[pr.sc.x.length - 1]];
out.ends = [];
for (const g of [0.5, 2, 6, 20]) for (const j of [0.2, 1]) {
  const o = S.profiles({ goal: g, maxV: 8, maxA: 16, jerkT: j, dt: 0.001 });
  out.ends.push([g, o.sc.x[o.sc.x.length - 1], o.tr.x[o.tr.x.length - 1]]);
}
const d = S.delayGain({ plant: "flywheel", delayMs: 80, aggr: 1, comp: false });
const dc = S.delayGain({ plant: "flywheel", delayMs: 80, aggr: 1, comp: true });
const d0 = S.delayGain({ plant: "flywheel", delayMs: 0, aggr: 1, comp: false });
out.delay = [d.K, d.Kc, d.ringPct, dc.ringPct, d0.overshootPct];
const o = S.odometryArcs({ dtMs: 20, wMax: 2, length: 8, slip: 0 });
out.odo = [o.maxE, o.maxX];
const e = S.lqrElevator({ preset: "book", qPosIn: 0.02 * 39.3701, qVelIn: 0.4 * 39.3701, rV: 12, ff: true, mode: "step" });
const e2 = S.lqrElevator({ preset: "book", qPosIn: 0.01 * 39.3701, qVelIn: 0.4 * 39.3701, rV: 12, ff: true, mode: "step" });
const g = S.lqrElevator({ preset: "book", qPosIn: 0.787, qVelIn: 15.7, rV: 12, ff: true, gravity: true, kg: false, mode: "step" });
const gk = S.lqrElevator({ preset: "book", qPosIn: 0.787, qVelIn: 15.7, rV: 12, ff: true, gravity: true, kg: true, mode: "step" });
out.lqr = [e.K[0], e.K[1], e2.K[0], e.errIn, g.errIn, gk.errIn];
// The doubling DARE against plain iteration, for the elevator at 5 ms.
const zz = S.zohPos(-164.209, 21.457, 0.005);
const Q = [[1 / 0.02 ** 2, 0], [0, 1 / 0.4 ** 2]], R = [[1 / 144]];
let P = Q;
const mm = (A, B) => A.map(r => B[0].map((_, j) => r.reduce((s, v, k) => s + v * B[k][j], 0)));
const tt = A => A[0].map((_, j) => A.map(r => r[j]));
for (let i = 0; i < 200000; i++) {
  const AtP = mm(tt(zz.Ad), P), BtP = mm(tt(zz.Bd), P);
  const s = R[0][0] + mm(BtP, zz.Bd)[0][0], AtPB = mm(AtP, zz.Bd), BtPA = mm(BtP, zz.Ad);
  const next = mm(AtP, zz.Ad).map((r, a) => r.map((v, b) => Q[a][b] + v - AtPB[a][0] * BtPA[0][b] / s));
  const diff = Math.max(...next.flat().map((v, q) => Math.abs(v - P.flat()[q])));
  P = next;
  if (diff < 1e-10) break;
}
out.dare = [S.dare(zz.Ad, zz.Bd, Q, R), P];
out.views = {};
for (const n of Trainers.NAMES) {
  const def = Trainers.DEFS[n], t0 = Date.now(), v = def.view(def.defaults(), 440);
  out.views[n] = { svg: v.svg.length, notice: v.notice, ms: Date.now() - t0, aria: /role="img" aria-label="[^"]+"/.test(v.svg),
    controls: def.controls.length };
}
console.log(JSON.stringify(out));
""")

    def test_kalman_filter_matches_the_books_precisions(self):
        robot98, wall98, robot, wall = self.r["kalman"]
        # The book quotes 0.5188 and 0.4491: its filter at the 99th of the script's 100 samples.
        self.assertAlmostEqual(robot98, 0.5188, places=4)
        self.assertAlmostEqual(wall98, 0.4491, places=4)
        self.assertLess(robot, robot98)
        self.assertLess(wall, 10 ** 0.5, "blended beats any one reading")

    def test_the_smoother_and_a_lost_sensor(self):
        smooth, filt = self.r["smooth"]
        self.assertLess(smooth, filt, "using later readings makes the middle more certain")
        lost, kept = self.r["hide"]
        self.assertGreater(lost, kept, "the wall is less certain while its sensor is gone")

    def test_the_books_plants(self):
        a, b = self.r["fly"]
        self.assertAlmostEqual(a, -0.5001, places=3)
        self.assertAlmostEqual(b, 123.27, delta=0.05)
        a, b = self.r["elev"]
        self.assertAlmostEqual(a, -164.209, places=2)
        self.assertAlmostEqual(b, 21.457, places=2)

    def test_ki_or_feedforward(self):
        left, over, target = self.r["p"]
        self.assertAlmostEqual(target, 942.48, delta=0.1)
        self.assertAlmostEqual(left, 7, delta=0.5, msg="kP alone leaves about 7%")
        self.assertLess(abs(self.r["i1"][0]), 1, "kI 0.01 creeps in")
        self.assertLess(self.r["i1"][1], 1, "without overshoot")
        self.assertGreater(self.r["i2"][1], 5, "kI 0.2 overshoots")
        self.assertLess(abs(self.r["ff"][0]), 0.01, "feedforward lands with no kI")
        self.assertLess(self.r["ff"][1], 0.5)

    def test_response_types(self):
        crit, zeta, under, over = self.r["crit"]
        self.assertLess(crit, 0.1, "6.268 is critically damped")
        self.assertAlmostEqual(zeta, 1.0, places=6)
        self.assertGreater(under, 30, "120 rings")
        self.assertEqual(over, 0, "3 never passes the target")

    def test_forward_euler_explodes_at_a_tenth_of_a_second(self):
        peak, zoh, back, bil = self.r["euler"]
        self.assertGreater(peak, 1e6)
        for v in (zoh, back, bil):
            self.assertAlmostEqual(v, 1.524, delta=0.05)
        self.assertLess(self.r["euler01"], 2, "at 10 ms it doesn't")

    def test_profiles_reach_their_goal_and_match_the_python(self):
        trap, s, xt, xs = self.r["prof"]
        # snippets: trapezoid 2 s + 50/7 - 2 s + 2 s; S-curve t7 = 50/7 + 2 + 1
        self.assertAlmostEqual(trap, 50 / 7 + 2, places=6)
        self.assertAlmostEqual(s, 50 / 7 + 3, places=6)
        self.assertAlmostEqual(xt, 50, delta=0.4)
        self.assertAlmostEqual(xs, 50, delta=0.4)
        for goal, s_end, t_end in self.r["ends"]:
            self.assertAlmostEqual(s_end, goal, delta=0.02 * goal, msg=f"S-curve over {goal}")
            self.assertAlmostEqual(t_end, goal, delta=0.02 * goal, msg=f"trapezoid over {goal}")

    def test_delay_and_compensation(self):
        K, Kc, ring, ring_c, clean = self.r["delay"]
        self.assertLess(Kc, K, "compensating a delay lowers the gain")
        self.assertGreater(ring, 5, "80 ms late, the book's flywheel swings")
        self.assertLess(ring_c, 1, "compensated, it doesn't")
        self.assertLess(clean, 1, "with no delay it doesn't overshoot")

    def test_odometry_arcs_beat_straight_lines(self):
        euler, arcs = self.r["odo"]
        self.assertGreater(euler, 10 * arcs)

    def test_lqr_elevator(self):
        kp, kd, kp_half, err, sag, held = self.r["lqr"]
        self.assertGreater(kp, 10 * kd)
        self.assertGreater(kp_half, 1.4 * kp, "a tighter tolerance, a stiffer loop")
        self.assertLess(abs(err), 0.01)
        self.assertGreater(sag, 0.02, "gravity with no kG sags")
        self.assertLess(abs(held), 0.01, "kG holds it")

    def test_doubling_dare_matches_plain_iteration(self):
        fast, slow = self.r["dare"]
        for a, b in zip(sum(fast, []), sum(slow, [])):
            self.assertAlmostEqual(a, b, delta=1e-6 * max(1, abs(b)))

    def test_every_trainer_draws_quickly(self):
        self.assertEqual(set(self.r["views"]), {"ki_ff", "delay_gain", "lqr_elevator", "profiles", "zoh_rate",
                                                "kalman_walls", "odometry_arcs", "response_types",
                                                "aliasing", "config_space", "flywheel_mpc", "motor_order"})
        for name, v in self.r["views"].items():
            self.assertGreater(v["svg"], 1000, name)
            self.assertTrue(v["aria"], f"{name}: the plot says what it shows")
            self.assertTrue(v["notice"], name)
            self.assertLessEqual(v["controls"], 8, name)
            self.assertLess(v["ms"], 400, name)   # Node cold; in the page each redraw is well under 30 ms


class NewTrainersTest(unittest.TestCase):
    """aliasing.py, configuration_spaces.py, flywheel_mpc.py and the dc_motor scripts, ported."""

    @classmethod
    def setUpClass(cls):
        cls.r = run_js("""
const S = Trainers.sim, out = {};
out.alias = [S.aliasFreq(40, 50), S.aliasFreq(1.5, 2), S.aliasFreq(40, 1000)];
const cs = m => S.configSpace({ sa: -57, sh: 6, ga: 57, gh: 6, mode: m });
out.cs = { straight: cs("straight").crosses, together: cs("together").crosses, one: cs("one").crosses };
out.mpc = [12, 6].map(v => { const m = S.flywheelMpc({ N: 1, vmax: v });
  return { peak: m.peakU, diff: m.maxDiffPct, end: m.endMpc / m.target, endl: m.endLqr / m.target }; });
out.mpc8 = S.flywheelMpc({ N: 8, vmax: 4 }).peakU;
out.motor = ["NEO V1.1", "NEO Vortex", "NEO 550"].map(pr => {
  const o = S.motorOrder({ preset: pr, uH: 50, load: 0.5, volts: 12 });
  return { reach: o.reach, after: o.afterPct, peak: o.peak2, stall: o.iStall }; });
console.log(JSON.stringify(out));
""")

    def test_aliasing_folds_to_the_seen_frequency(self):
        a = self.r["alias"]
        self.assertAlmostEqual(abs(a[0]), 10.0)    # 40 Hz read at 50 Hz looks like 10 Hz
        self.assertAlmostEqual(abs(a[1]), 0.5)     # the book's 1.5 Hz at 2 Hz looks like 0.5 Hz
        self.assertAlmostEqual(abs(a[2]), 40.0)    # read fast enough, it is seen as it is

    def test_config_space_straight_path_is_flagged_and_waypoints_clear(self):
        self.assertTrue(self.r["cs"]["straight"])
        self.assertFalse(self.r["cs"]["together"])
        self.assertFalse(self.r["cs"]["one"])

    def test_mpc_matches_lqr_ff_and_respects_the_volt_limit(self):
        for m, vmax in zip(self.r["mpc"], (12, 6)):
            self.assertLessEqual(m["peak"], vmax + 1e-9)
            self.assertLess(m["diff"], 8.0)              # within 8% of the target at any instant
            self.assertAlmostEqual(m["end"], 1.0, delta=0.002)
            self.assertAlmostEqual(m["endl"], 1.0, delta=0.002)
        self.assertLessEqual(self.r["mpc8"], 4 + 1e-9)

    def test_second_order_current_settles_in_ms_then_matches_first_order(self):
        for m in self.r["motor"]:
            self.assertLess(m["reach"], 0.003)           # current builds within a few ms
            self.assertLess(m["after"], 5.0)             # then within 5% of the first-order model
            self.assertLessEqual(m["peak"], m["stall"] * 1.001)


if __name__ == "__main__":
    unittest.main()
