"""Decision 152, the re-score's truth findings: one count for the Connect stage everywhere (Day's six
steps, in the robot's one record), a person's ABORT read as a stop and not a fault, and plain words
in Config and Systems."""

import os
import re
import shutil
import subprocess
import unittest

from slothtune import advisor, plant, progress, rehearse, session, setup as SP, stages

from test_setup import ctx, jobs

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


CONNECT = [s.id for s in session.STEPS if s.phase == "connect"]


class ConnectIsDaysSixSteps(unittest.TestCase):
    """Reproduced 11-25: Day "Connect 0 of 6", the Connect tool's rail five other jobs (its Next was
    PathPlanner, a Field step), every later tool "Connect comes first: 1 job to do" for that same
    PathPlanner item, and the Guide "Connect ✓ Done" from a live connection."""

    def prog(self):
        return {"steps": {"network": {"verdict": "pass", "t": 10.0, "by": "day"},
                          "battery": {"verdict": "fail", "t": 11.0, "by": "check", "note": "11.9 V at rest."}}}

    def test_the_rail_is_days_steps_with_days_count(self):
        prog = self.prog()
        p = SP.with_order("config", ctx(prog=prog))
        mine = [j for j in p["jobs"] if j.get("session")]
        self.assertEqual([j["id"] for j in mine], CONNECT, "Day's steps, in Day's order")
        self.assertEqual([j["title"] for j in mine], [session.BY_ID[s].title for s in CONNECT], "with Day's names")
        day = {s["id"]: s for s in stages.day(None, progress.step_states(prog))["stages"]}["connect"]
        self.assertEqual((p["done"], p["of"]), (day["done"], day["of"]), "one count: Day's")
        st = jobs(p)
        self.assertEqual((st["network"], st["battery"], st["link"]), ("done", "attention", "todo"))
        self.assertIn("11.9 V", [j for j in p["jobs"] if j["id"] == "battery"][0]["detail"])

    def test_field_work_on_this_screen_is_not_connect_work(self):
        c = ctx(pp={"used": True, "rows": [{"key": "maxDriveSpeed", "status": "differs"}], "findings": []})
        p = SP.with_order("config", c)
        pp = [j for j in p["jobs"] if j["id"] == "pathplanner"][0]
        self.assertEqual((pp["status"], pp["stage"], pp["stage_short"]), ("attention", "field", "Field calibration"))
        self.assertEqual([j for j in p["jobs"] if j["id"] == "batteries"][0]["stage"], "field")
        self.assertEqual(p["next"]["id"], "network", "never PathPlanner: it is Field work")
        self.assertEqual(p["of"], len(CONNECT))
        e = SP.with_order("calibrate", c)["order"]["earlier"]
        self.assertFalse(e and e["tab"] == "config", "PathPlanner never makes Connect 'come first'")

    def test_connect_comes_first_only_for_a_fix_never_for_a_step_not_yet_checked(self):
        e = SP.with_order("calibrate", ctx())["order"]["earlier"]
        self.assertFalse(e and e["tab"] == "config", "six steps not yet checked on Day: no nag on every tool")
        e = SP.with_order("calibrate", ctx(lint=[{"id": "x", "level": "error"}]))["order"]["earlier"]
        self.assertEqual(e, {"tab": "config", "count": 1, "fix": True, "unit": "step"})
        prog = {"steps": {"deadman": {"verdict": "fail", "t": 5.0, "by": "check"}}}
        e = SP.with_order("motors", ctx(prog=prog))["order"]["earlier"]
        self.assertEqual((e["tab"], e["count"], e["fix"]), ("config", 1, True), "a failed check is a fix")

    def test_the_rail_words_it_and_lists_field_work_apart(self):
        h = read("howto.js")
        self.assertIn('owes = E.fix ? (E.count === 1 ? "needs a fix" : "need a fix") : "to do"', h)
        self.assertIn("comes first: ${E.count} ${unit} ${owes}.", h)
        self.assertIn('const jobs = p.jobs.filter(j => !j.stage).map(railJob).join("");', h)
        self.assertIn("For the ${esc(s)} stage", h)

    def test_the_guide_never_says_connect_is_done_from_a_live_link(self):
        g = read("guide.js")
        # Decision 158: done only from Day's record; a live link is said as live state in the body, and
        # the Guide opens where Day's Next is (it used to skip "connected" and open on Sensor health).
        self.assertIn('return c && c.of > 0 && c.done >= c.of ? "done" : "todo";', g)
        self.assertNotIn('connected: "Connected now"', g)
        self.assertIn("<b>Live now:</b> connected to", g)
        # Decision 154: the stage's name is the record's (Get connected), not written into the page.
        self.assertIn("This stage: <b>${esc(c.short)}, ${c.done} of ${c.of} steps done</b>", g)
        self.assertIn('const todo = s => !["done", "locked", "optional"].includes(s.status());', g)


class APersonsAbortIsAStop(unittest.TestCase):
    def report(self, message, samples=True):
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=0.01) if samples else {"t": []}
        return advisor.analyze({"test": "steer_step", "channels": ch, "env": "BLOCKS", "outcome": "ABORTED",
                                "message": message, "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})

    def test_one_calm_line_no_red(self):
        for samples in (True, False):
            rep = self.report("Aborted from the laptop.", samples)
            self.assertEqual(rep["summary"], "Stopped by you (ABORT). Nothing changed.")
            self.assertEqual(rep["findings"][0]["title"], "Stopped by you (ABORT)")
            self.assertEqual(rep["findings"][0]["level"], "info")
            self.assertEqual(rep["next"]["action"], {"type": "stop", "reason": "Aborted from the laptop.", "by": "person"})
            self.assertNotIn("error", [f["level"] for f in rep["findings"]], f"samples={samples}")
            self.assertNotIn(advisor.NO_DATA, [f["title"] for f in rep["findings"]], "not 'Nothing was measured' too")
            self.assertIsNone(rep["score"])

    def test_no_gain_advice_from_a_run_you_stopped(self):
        # A small kP on a short steer pattern draws "Raise kP" advice on a full run; after ABORT it must not.
        full = advisor.analyze({"test": "steer_step", "channels": plant.steer_step(rehearse.STEER_PATTERN, kP=0.01),
                                "env": "BLOCKS", "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})
        self.assertTrue(any((f.get("action") or {}).get("type") == "gains" for f in full["findings"]), "fixture gives advice")
        rep = self.report("Aborted from the laptop.")
        self.assertFalse([f for f in rep["findings"] if "kP" in f["why"] or "kP" in f["title"]])

    def test_stopped_inside_the_settle_phase_blames_no_hardware(self):
        # Sim, 11-26: ABORT 0.8 s in left 0.27 s of samples, all before the first setpoint change, and
        # the report said all four pods' steering "barely moved" (a CAN ID, an encoder, a breaker).
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=0.01)
        n = next(i for i, s in enumerate(ch["m0.sp"]) if s != ch["m0.sp"][0])
        cut = {k: v[:n - 1] for k, v in ch.items()}
        for outcome, message in (("ABORTED", "Aborted from the laptop."), ("DONE", "Finished.")):
            rep = advisor.analyze({"test": "steer_step", "channels": cut, "env": "BLOCKS", "outcome": outcome,
                                   "message": message, "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})
            self.assertFalse([f for f in rep["findings"] if "barely moved" in f["title"]], outcome)

    def test_a_feedforward_you_stopped_has_no_fit_verdicts(self):
        # Sim, 11-26: a drive_ff stopped 1 s in said 'no usable fit' in red on all four wheels.
        ch = plant.drive_ff()
        cut = {k: v[:len(v) // 20] for k, v in ch.items()}  # about 1 s
        mods = {"modules": ["frontleft", "frontright", "backleft", "backright"]}
        full = advisor.analyze({"test": "drive_ff", "channels": cut, "env": "BLOCKS", "outcome": "DONE", "robot": mods}, {})
        self.assertTrue([f for f in full["findings"] if f["level"] == "error"], "fixture: the short data does fail the fit")
        rep = advisor.analyze({"test": "drive_ff", "channels": cut, "env": "BLOCKS", "outcome": "ABORTED",
                               "message": "Aborted from the laptop.", "robot": mods}, {})
        titles = [f["title"] for f in rep["findings"]]
        self.assertEqual(titles[0], "Stopped by you (ABORT)")
        self.assertFalse([t for t in titles if "no usable fit" in t or t.startswith("kV was measured")], titles)
        self.assertNotIn("error", [f["level"] for f in rep["findings"]])

    def test_a_fault_seen_before_you_stopped_stays(self):
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=0.01)
        ch["m0.steer"] = [ch["m0.steer"][0] + 0.01 * (k % 3) for k in range(len(ch["m0.steer"]))]   # jammed, still reporting
        rep = advisor.analyze({"test": "steer_step", "channels": ch, "env": "BLOCKS", "outcome": "ABORTED",
                               "message": "Aborted from the laptop.", "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})
        self.assertEqual([f["title"] for f in rep["findings"]], ["Stopped by you (ABORT)", "frontleft: steering barely moved"])

    def test_a_pod_that_ignores_its_setpoint_is_still_flagged(self):
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=0.01)
        ch["m0.steer"] = [ch["m0.steer"][0] + 0.01 * (k % 3) for k in range(len(ch["m0.steer"]))]   # jammed, still reporting
        rep = advisor.analyze({"test": "steer_step", "channels": ch, "env": "BLOCKS", "outcome": "DONE",
                               "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})
        self.assertIn("frontleft: steering barely moved", [f["title"] for f in rep["findings"]])

    def test_a_real_fault_stays_red(self):
        rep = self.report("Impact: 14.2 m/s^2")
        self.assertEqual(rep["findings"][0]["level"], "error")
        self.assertTrue(rep["findings"][0]["title"].startswith("Stopped before it finished"))
        self.assertNotIn("by", rep["next"]["action"])
        self.assertFalse(advisor.stopped_by_person("Stopped during the lift check: Deadman released."))
        self.assertTrue(advisor.stopped_by_person("Stopped by ABORT."))

    def test_tune_offers_the_run_again_and_drops_the_dangling_pointer(self):
        t = read("tune.js")
        self.assertIn('i === nextIdx && next.action.type !== "stop" ? `<span class="small muted">· the next step, above</span>`', t)
        # Decision 160: one Run. The card's own "Run again" button is gone (two motion buttons after a
        # stop); it points at Run, which itself reads "Run again" with this test's result showing.
        self.assertNotIn('id="run-again"', t)
        self.assertIn("${byYou ? `<p class=\"small\">Nothing was scored or changed. <b>Run again</b>, under the gains, starts it over.</p>` : \"\"}", t)
        self.assertIn('.replace(/^Run/, again ? "Run again" : "Run");', t)
        self.assertIn('const levelWord = f => f.action && f.action.type === "stop" && f.action.by === "person" ? "stopped" : f.level;', t)
        self.assertNotIn('"tune.again"', read("tips.js"))


class PlainWords(unittest.TestCase):
    def test_config_leads_with_ft_s(self):
        row = next(x for x in read("config.js").splitlines() if 'data-tip="config.kv"' in x)
        self.assertLess(row.index("V per ft/s"), row.index("V per m/s"), "team units first, the code's second")

    def test_systems_names_spark_settings_in_words(self):
        s = read("systems.js")
        for k, words in (("mmCruise", "Cruise speed"), ("mmAccel", "Max accel"), ("vComp", "Fixed volts"),
                         ("velMs", "Speed window"), ("velDepth", "Speed average")):
            self.assertIn(f'{k}: "{words}"', s)
        self.assertIn("${gainLabel(k)}<input", s)
        self.assertIn(".gain .gk {", read("style.css"))

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_never_one_meters(self):
        line = next(x for x in read("systems.js").splitlines() if "const unitsOf" in x).strip()
        js = line + '\nconsole.log(JSON.stringify([unitsOf("1", "meters"), unitsOf("2", "meters"), unitsOf("1", "rotations"), unitsOf("1", "deg")]));'
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout.strip()
        self.assertEqual(out, '["meter","meters","rotation","deg"]')
        self.assertTrue(re.search(r"In the code's units: one \$\{", read("systems.js")))


if __name__ == "__main__":
    unittest.main()
