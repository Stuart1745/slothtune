"""Decision 440: a match log as a timeline of what the robot was doing - the commands that were
running, the motors working, the buttons held - with the log's errors and warnings on the same clock,
and decision 432's rule for naming what the problems bunch up under (a place to look, never proof)."""

import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import activity as A, logsummary as L

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

PH = [(0.0, 5.0, "disabled"), (5.0, 20.0, "auto"), (20.0, 105.0, "teleop"), (105.0, 110.0, "disabled")]


def ev(t, kind="brownout", level="error", text="Brownout for 0.20 s."):
    return {"t": t, "when": L._when(t, PH), "level": level, "text": text, "kind": kind, "where": {}, "value": None}


def summary(events=(), faults=None):
    return {"phases": PH, "duration_s": 110.0, "events": list(events), "faults": faults or {}}


def log(**keys):
    s = L.Series()
    for k, v in keys.items():
        s[{"active": A.ACTIVE, "ended": A.ENDED, "console": A.CONSOLE}.get(k, k)] = v
    return s


SCORE = log(active=[(10.0, ["Score|Arm,Drive|seq", "Score/Drive to tag#1|Drive|"]),
                    (12.0, ["Score|Arm,Drive|seq", "Score/Raise#2|Arm|"]),
                    (13.0, [])],
            ended=[(13.0, ["1|Score|finished|"])])


def by_label(blocks):
    return {b["label"]: b for b in blocks}


class AnAutosSteps(unittest.TestCase):
    """Decision 565: the last auto, step by step, with only what the log shows said about each."""
    TOP, SEQ = "W auto|Drive|seq", "W auto/SequentialCommandGroup#2|Drive|seq"
    ONE = SEQ.split("|")[0] + "/Path one#1"
    PAR = SEQ.split("|")[0] + "/ParallelDeadlineGroup#2"

    def steps(self, active, phases=PH):
        s = log(active=active)
        got = A.auto_steps(A.read(s, dict(summary(), phases=phases)))
        return got and [(x["name"], x["level"], x["t"], x["s"], x["note"]) for x in got["steps"]]

    def test_each_step_when_it_began_and_what_stopped_it(self):
        path, spin = self.ONE + "|Drive|path", self.ONE + "/Spin|Shooter|"
        dead, two = self.PAR + "|Drive|deadline", self.PAR + "/Path two|Drive|path"
        got = self.steps([(5.0, [self.TOP, self.SEQ, path]), (6.0, [self.TOP, self.SEQ, path, spin]),
                          (8.0, [self.TOP, self.SEQ, dead, two, self.PAR + "/Intake|Intake|", self.PAR + "/InstantCommand||"]),
                          (8.02, [self.TOP, self.SEQ, dead, two, self.PAR + "/Intake|Intake|"]),
                          (10.0, [self.TOP, self.SEQ, self.SEQ.split("|")[0] + "/Shoot Hub#3|Shooter|"]), (20.0, [])])
        self.assertEqual(got, [("Path one", 0, 0.0, 3.0, None), ("Spin", 1, 1.0, 2.0, "stopped as its path ended"),
                               ("InstantCommand", 0, 3.0, 0.02, "over as soon as it started"),
                               ("Intake", 0, 3.0, 2.0, "ended with its group"), ("Path two", 0, 3.0, 2.0, None),
                               ("Shoot Hub", 0, 5.0, 10.0, "still running when auto ended")])

    def test_an_older_library_gives_the_autos_name_and_no_steps(self):
        self.assertEqual(self.steps([(5.0, ["W auto|Drive|"]), (18.0, [])]), [])

    def test_a_log_with_no_auto_or_no_command_in_it(self):
        self.assertIsNone(self.steps([(30.0, [self.TOP]), (32.0, [])]))
        self.assertIsNone(self.steps([(5.0, ["Hold|Drive|default"]), (18.0, [])]), "a default command isn't an auto")


class GroupsNobodyNamed(unittest.TestCase):
    """Decision 575: "W auto > SequentialCommandGroup > Path one" says no more than "W auto > Path one"."""
    TOP, SEQ, ONE = AnAutosSteps.TOP, AnAutosSteps.SEQ, AnAutosSteps.ONE

    def test_what_is_said_leaves_them_out_and_the_label_keeps_them(self):
        self.assertEqual(A.said_of(self.ONE), ("W auto > Path one", False))
        self.assertEqual(A.said_of("W auto/SequentialCommandGroup#2"), ("W auto", True))
        self.assertEqual(A.said_of("SequentialCommandGroup"), ("SequentialCommandGroup", False), "all there is to say")
        self.assertEqual(A.label_of(self.ONE), "W auto > SequentialCommandGroup > Path one")

    def test_a_group_starting_is_not_said_as_its_auto_starting(self):
        s = log(active=[(5.0, [self.TOP]), (9.0, [self.TOP, self.SEQ, self.ONE + "|Drive|path"]), (18.0, [])])
        blocks, _ = A.command_blocks(s, 110.0)
        got = A.near(9.5, blocks, [])
        self.assertEqual((got["commands"], got["began"]), (["W auto > Path one"], [["W auto > Path one", 0.5]]))
        self.assertEqual([e[0] for e in A.near(18.5, blocks, [])["ended"]], ["W auto", "W auto > Path one"])

    def test_between_its_steps_a_group_is_said_as_what_runs_it(self):
        blocks, _ = A.command_blocks(log(active=[(5.0, [self.TOP, self.SEQ]), (18.0, [])]), 110.0)
        self.assertEqual(A.near(9.0, blocks, [])["commands"], ["W auto"])

    def test_two_commands_groups_are_not_pooled_into_one_suspect(self):
        g = "/ParallelCommandGroup#1|Arm|par"
        s = log(active=[(30.0, ["Score|Arm|seq", "Score" + g]), (32.0, []), (60.0, ["Climb|Arm|seq", "Climb" + g]), (62.0, [])])
        got = A.read(s, summary([ev(31.0), ev(61.0)]))
        self.assertNotIn("ParallelCommandGroup", [x["name"] for x in got["suspects"]])
        self.assertEqual(got["suspects"], [], "one problem under each: neither is a pattern")


class TheCommands(unittest.TestCase):
    def test_an_entry_is_a_path_what_it_needs_and_its_kinds(self):
        n = A.node("Score/Drive to tag#2|Arm,Drive|seq,default")
        self.assertEqual((n["name"], n["n"], n["depth"], n["parent"]), ("Drive to tag", 2, 1, "Score"))
        self.assertEqual((n["needs"], n["kinds"]), (["Arm", "Drive"], ["seq", "default"]))
        self.assertEqual(A.node("Hold")["needs"], [], "nothing after the name is nothing needed")
        self.assertEqual(A.label_of("Score/Drive to tag#2"), "Score > Drive to tag")

    def test_a_command_runs_from_its_first_sample_to_the_first_it_is_missing_from(self):
        blocks, instants = A.command_blocks(SCORE, 110.0)
        b = by_label(blocks)
        self.assertEqual((b["Score"]["t0"], b["Score"]["t1"], b["Score"]["how"]), (10.0, 13.0, "finished"))
        self.assertEqual((b["Score > Drive to tag"]["t0"], b["Score > Drive to tag"]["t1"]), (10.0, 12.0))
        self.assertEqual((b["Score > Raise"]["t0"], b["Score > Raise"]["t1"], b["Score > Raise"]["n"]), (12.0, 13.0, 2))
        self.assertIsNone(b["Score > Raise"]["how"], "the robot reports how a top-level command ended, not a step")
        self.assertEqual(instants, [])

    def test_an_interrupted_command_takes_what_it_was_running_with_it(self):
        s = log(active=[(30.0, ["Intake|Intake|par", "Intake/Roll|Intake|"]), (31.5, ["Lower|Intake|"])],
                ended=[(31.5, ["4|Intake|interrupted|Lower"])])
        b = by_label(A.command_blocks(s, 110.0)[0])
        self.assertEqual((b["Intake"]["how"], b["Intake"]["by"]), ("interrupted", "Lower"))
        self.assertEqual(b["Intake > Roll"]["how"], "interrupted")
        self.assertEqual((b["Lower"]["how"], b["Lower"]["t1"]), ("running", 110.0), "still running when the log ended")

    def test_one_that_started_and_ended_inside_a_loop_is_still_listed(self):
        blocks, instants = A.command_blocks(log(ended=[(40.0, ["9|Zero gyro|finished|"])]), 110.0)
        self.assertEqual(blocks, [])
        self.assertEqual(instants, [{"t": 40.0, "name": "Zero gyro", "how": "finished", "by": None}])

    def test_the_same_command_started_again_in_the_loop_it_ended_in_is_two_blocks(self):
        s = log(active=[(50.0, ["Shoot|Shooter|"]), (56.0, [])],
                ended=[(53.0, ["1|Shoot|finished|"]), (56.0, ["2|Shoot|interrupted|"])])
        blocks, instants = A.command_blocks(s, 110.0)
        self.assertEqual([(b["t0"], b["t1"], b["how"]) for b in blocks],
                         [(50.0, 53.0, "finished"), (53.0, 56.0, "interrupted")])
        self.assertEqual(instants, [])

    def test_overlapping_commands_get_their_own_tracks_and_children_sit_under_their_parent(self):
        s = log(active=[(10.0, ["Drive|Drive|default"]),
                        (20.0, ["Drive|Drive|default", "Score|Arm|seq", "Score/Raise#1|Arm|"]),
                        (25.0, ["Drive|Drive|default"]),
                        (30.0, ["Drive|Drive|default", "Score|Arm|seq", "Score/Raise#1|Arm|"]),
                        (35.0, ["Drive|Drive|default"])])
        blocks, _ = A.command_blocks(s, 40.0)
        rows = A.layout(blocks)
        self.assertEqual(rows, 3, "a row for Drive, and two for Score and its step")
        got = sorted((b["label"], b["t0"], b["row"]) for b in blocks)
        self.assertEqual(got, [("Drive", 10.0, 0), ("Score", 20.0, 1), ("Score", 30.0, 1),
                               ("Score > Raise", 20.0, 2), ("Score > Raise", 30.0, 2)],
                         "the second Score takes the track the first had")


class WhatElseWasGoingOn(unittest.TestCase):
    def test_a_motor_is_working_with_volts_on_it_or_current_through_it(self):
        s = log(**{"/RealOutputs/Motors/shooter/AppliedVolts": [(0.0, 0.0), (10.0, 8.0), (14.0, 0.0), (14.2, 6.0), (16.0, 0.0),
                                                                  (50.0, 5.0), (50.02, 0.0)],
                   "/RealOutputs/Motors/shooter/Amps": [(0.0, 0.0), (10.0, 31.0), (14.0, 0.5), (60.0, 9.0), (62.0, 0.0)]})
        spans = A.motor_spans(s, "shooter", 110.0)
        self.assertEqual([(a, b) for a, b, _ in spans], [(10.0, 16.0), (60.0, 62.0)],
                         "a 0.2 s gap is one stretch, a 20 ms blip is not drawn, and current alone counts")
        self.assertEqual(spans[0][2], 31.0)

    def test_the_drive_and_the_steering_are_a_lane_each_and_other_motors_their_own(self):
        keys = {}
        for m, t in (("frontleft drive", 10.0), ("frontright drive", 11.0), ("frontleft steer", 10.0), ("arm", 30.0)):
            keys[f"/RealOutputs/Motors/{m}/AppliedVolts"] = [(0.0, 0.0), (t, 6.0), (t + 4, 0.0)]
            keys[f"/RealOutputs/Motors/{m}/Amps"] = [(0.0, 0.0), (t, 22.0), (t + 4, 0.0)]
        lanes = A.motor_lanes(log(**keys), 110.0)
        self.assertEqual([ln["label"] for ln in lanes], ["Drive motors", "Steer motors", "arm"])
        d = lanes[0]["blocks"]
        self.assertEqual([(b["t0"], b["t1"], b["note"]) for b in d], [(10.0, 15.0, "up to 22 A")],
                         "either drive motor working is the drive working")

    def test_buttons_held_by_name_on_an_xbox_style_controller(self):
        s = log(**{"/DriverStation/Joystick0/Xbox": [(0.0, True)],
                   "/DriverStation/Joystick0/ButtonValues": [(0.0, 0), (20.0, 0b1), (21.0, 0b100001), (22.0, 0)],
                   "/DriverStation/Joystick1/ButtonValues": [(0.0, 0), (30.0, 0b10), (31.0, 0)],
                   "/DriverStation/Joystick2/ButtonValues": [(0.0, 0)]})
        lanes = A.button_lanes(s, 110.0)
        self.assertEqual([ln["label"] for ln in lanes], ["Controller 0 buttons", "Controller 1 buttons"],
                         "a controller nobody pressed has no lane")
        self.assertEqual([(b["name"], b["t0"], b["t1"], b["row"]) for b in lanes[0]["blocks"]],
                         [("A", 20.0, 22.0, 0), ("Right bumper", 21.0, 22.0, 1)])
        self.assertEqual(lanes[1]["blocks"][0]["name"], "Button 2", "numbered when it isn't an Xbox-style one")

    def test_what_was_running_at_a_moment(self):
        blocks, _ = A.command_blocks(SCORE, 110.0)
        lanes = [{"key": "motor:arm", "label": "arm", "kind": "motor", "rows": 1,
                  "blocks": [{"row": 0, "t0": 12.0, "t1": 13.0, "name": "Working", "note": "up to 40 A"}]},
                 {"key": "buttons:0", "label": "Controller 0 buttons", "kind": "button", "rows": 1,
                  "blocks": [{"row": 0, "t0": 9.5, "t1": 12.6, "name": "A", "note": ""}]}]
        n = A.near(12.4, blocks, lanes)
        self.assertEqual(n["commands"], ["Score > Raise"], "the innermost one, named with its parent")
        self.assertEqual(n["began"], [["Score > Raise", 0.4]])
        self.assertEqual(n["ended"], [["Score > Drive to tag", 0.4, None]])
        self.assertEqual((n["motors"], n["buttons"]), (["arm (up to 40 A)"], ["A (controller 0)"]))
        self.assertEqual(A.near(50.0, blocks, lanes)["commands"], [])


class TheMarks(unittest.TestCase):
    def test_errors_and_warnings_the_code_printed(self):
        s = log(console=[(30.0, "Error at frc.robot.Arm.periodic(Arm.java:41): encoder not seen\n"
                                "\tat frc.robot.Arm.periodic(Arm.java:41)\n\t... 12 more\nall good here\n"),
                         (40.0, "Warning at edu.wpi.first.wpilibj.IterativeRobotBase: Loop time of 0.02s overrun\n"),
                         (40.5, "Warning at edu.wpi.first.wpilibj.IterativeRobotBase: Loop time of 0.04s overrun\n"),
                         (41.0, "Warning at edu.wpi.first.wpilibj.IterativeRobotBase: Loop time of 0.03s overrun\n"),
                         (60.0, "Warning at edu.wpi.first.wpilibj.IterativeRobotBase: Loop time of 0.02s overrun\n")])
        m = A.console_marks(s, PH)
        self.assertEqual([(x["t"], x["level"], x["n"]) for x in m], [(30.0, "error", 1), (40.0, "warn", 3), (60.0, "warn", 1)],
                         "a stack trace's lines and plain prints are not marks; the same line again soon is counted")
        self.assertTrue(m[0]["text"].startswith("Error at frc.robot.Arm"))
        self.assertEqual(m[1]["t1"], 41.0)

    def test_the_logs_events_the_robots_alerts_and_the_console_on_one_clock(self):
        s = log(console=[(50.0, "Warning at X: CAN frame timed out")])
        marks, left = A.marks_of(summary([ev(30.0), ev(10.0, "gain", "info", "kP changed")],
                                         {"motor:arm:gone": {"count": 1, "t": [45.0], "when": ["teleop +25.0 s"]}}), s, PH)
        self.assertEqual([(m["t"], m["kind"]) for m in marks], [(30.0, "brownout"), (45.0, "alert"), (50.0, "console")],
                         "a gain change is not a problem")
        self.assertEqual(left, 0)
        self.assertTrue(marks[1]["text"].startswith("The robot raised an alert: "))


class WhatTheProblemsBunchUpUnder(unittest.TestCase):
    ENABLED = [(5.0, 105.0)]

    def marks(self, *ts):
        return [{"t": t, "t1": t, "n": 1, "level": "error", "kind": "brownout"} for t in ts]

    def test_named_when_they_bunch_up_under_something_that_ran_part_of_the_time(self):
        things = {("command", "Shoot"): [(30.0, 34.0), (60.0, 64.0), (90.0, 94.0)],     # 12% of the enabled time
                  ("command", "Drive"): [(5.0, 105.0)],                                   # all of it
                  ("motor", "Drive motors"): [(5.0, 50.0)]}                               # 45%: one of the five
        sus, n = A.suspects(self.marks(30.5, 31.5, 60.4, 90.2, 20.0), things, self.ENABLED)
        self.assertEqual(n, 5)
        self.assertEqual([(s["name"], s["n"], s["of"]) for s in sus], [("Shoot", 4, 5)],
                         "what ran the whole time explains nothing, and one in five is no bunch")
        self.assertIn("4 of the 5 problem moments came while Shoot was running, and it was only running for 12% of the "
                      "enabled time.", sus[0]["text"])
        self.assertIn("3 came within a second of it starting (3 starts in all).", sus[0]["text"])

    def test_not_named_when_luck_would_do_it(self):
        things = {("command", "Intake"): [(5.0, 55.0)]}                                  # half the time
        self.assertEqual(A.suspects(self.marks(10.0, 20.0), things, self.ENABLED)[0], [],
                         "two of two in half the time happens one time in four by luck")
        self.assertLess(A.tail(4, 5, 0.12), 0.01)
        self.assertAlmostEqual(A.tail(2, 2, 0.5), 0.25)
        self.assertAlmostEqual(A.tail(0, 5, 0.3), 1.0)

    def test_problems_together_are_one_moment_and_disabled_ones_do_not_count(self):
        ms = A.moments(self.marks(2.0, 30.0, 30.1, 30.3, 31.0, 108.0), self.ENABLED)
        self.assertEqual([m["t"] for m in ms], [30.0, 31.0])

    def test_the_motors_are_said_as_many(self):
        things = {("motor", "Drive motors"): [(30.0, 34.0), (60.0, 64.0)]}
        sus, _ = A.suspects(self.marks(30.5, 31.5, 60.4, 62.0, 20.0), things, self.ENABLED)
        self.assertIn("came while Drive motors were working, and they were only working for 8%", sus[0]["text"])


class TheNumbersUnderneath(unittest.TestCase):
    def test_a_dip_between_two_points_is_never_lost_and_a_quiet_slice_holds_the_value_before(self):
        s = {"k": [(0.0, 12.6), (4.9, 12.5), (5.02, 6.8), (5.04, 11.9), (9.9, 12.0)]}
        v = A.strip(s, ("k",), "min", 1.0, 10.0, buckets=10)
        self.assertEqual(v[0], 12.6)
        self.assertEqual(v[4], 12.5)
        self.assertEqual(v[5], 6.8, "the 20 ms dip is the slice's lowest")
        self.assertEqual(v[6], 11.9, "nothing logged: the last value holds")
        self.assertIsNone(A.strip({}, ("k",), "min", 1.0, 10.0))


class TheWholeRead(unittest.TestCase):
    def test_a_log_with_commands_motors_and_a_problem(self):
        s = log(active=SCORE[A.ACTIVE], ended=SCORE[A.ENDED],
                **{"/RealOutputs/Motors/arm/AppliedVolts": [(0.0, 0.0), (12.0, 9.0), (13.0, 0.0)],
                   "/RealOutputs/Motors/arm/Amps": [(0.0, 0.0), (12.0, 55.0), (13.0, 0.0)],
                   "/SystemStats/BatteryVoltage": [(0.0, 12.6), (12.3, 6.9), (12.6, 12.0)]})
        d = A.read(s, summary([ev(12.4)]), "akit_01.wpilog")
        self.assertTrue(d["commands"]["logged"])
        self.assertEqual(d["commands"]["rows"], 2)
        self.assertEqual(d["commands"]["needs"], ["Arm", "Drive"])
        self.assertEqual(d["marks"][0]["near"]["commands"], ["Score > Raise"])
        self.assertEqual(d["marks"][0]["near"]["motors"], ["arm (up to 55 A)"])
        self.assertEqual([x["key"] for x in d["strips"]], ["battery"])
        self.assertEqual(min(v for v in d["strips"][0]["values"] if v is not None), 6.9)
        self.assertEqual(d["cant_see"], ["What the robot code printed: this log has no console lines."])
        self.assertEqual(d["suspects"], [], "one problem is not a pattern")

    def test_a_log_from_before_the_command_log_says_so_and_still_shows_the_rest(self):
        d = A.read(log(**{"/RealOutputs/Motors/arm/AppliedVolts": [(0.0, 0.0), (12.0, 9.0), (13.0, 0.0)]}), summary())
        self.assertFalse(d["commands"]["logged"])
        self.assertEqual(d["commands"]["blocks"], [])
        self.assertTrue(d["cant_see"][0].startswith("Which commands were running: this log has no command list."))
        self.assertEqual([ln["label"] for ln in d["lanes"]], ["arm"])


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class ARealLogFile(unittest.TestCase):
    def test_the_file_is_read_with_its_commands_its_controller_and_its_console(self):
        from slothtune.tests.aklogs import AkLog

        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "akit_01.wpilog")
            log = AkLog(path)
            t = 0.0
            while t < 30.0:
                on = 2.0 <= t < 28.0
                log.put("/DriverStation/Enabled", "boolean", on, t)
                log.put("/SystemStats/BatteryVoltage", "double", 7.0 if 10.2 <= t < 10.5 else 12.4, t)
                log.put("/SystemStats/BrownedOut", "boolean", 10.2 <= t < 10.5, t)
                log.put(A.ACTIVE, "string[]", ["Shoot|Shooter|seq", "Shoot/Spin up#1|Shooter|"] if 10.0 <= t < 12.0 else [], t)
                log.put(A.ENDED, "string[]", ["1|Shoot|finished|"] if t >= 12.0 else [], t)
                log.put("/DriverStation/Joystick0/Xbox", "boolean", True, t)
                log.put("/DriverStation/Joystick0/ButtonValues", "int64", 0b100000 if 9.9 <= t < 12.0 else 0, t)
                log.put("/DriverStation/Joystick0/AxisValues", "float[]", [0.0, 0.0, 0.0, 0.9 if 20.0 <= t < 21.0 else 0.0], t)
                log.put("/DriverStation/Joystick0/POVs", "int64[]", [90 if 22.0 <= t < 23.0 else -1], t)
                if abs(t - 15.0) < 0.001:
                    log.put(A.CONSOLE, "string", "Error at frc.robot.Shooter.periodic(Shooter.java:9): sensor gone\n", t)
                t = round(t + 0.02, 2)
            log.close()
            cache = os.path.join(d, "reads")
            doc = A.read_file(path, None, cache)
            self.assertEqual([f for f in os.listdir(cache) if f.startswith("act_")].__len__(), 1, "kept for the next look")
            again = A.read_file(path, None, cache)
        self.assertEqual(again["marks"], doc["marks"])
        self.assertEqual([(b["label"], b["step"], b["how"]) for b in doc["commands"]["blocks"]],
                         [("Shoot", None, "finished"), ("Shoot > Spin up", 1, None)])
        names = {b["name"] for ln in doc["lanes"] if ln["kind"] == "button" for b in ln["blocks"]}
        self.assertEqual(names, {"Right bumper", "Right trigger", "D-pad right"})
        kinds = [(m["kind"], m["level"]) for m in doc["marks"]]
        self.assertIn(("brownout", "error"), kinds)
        self.assertIn(("console", "error"), kinds)
        brown = next(m for m in doc["marks"] if m["kind"] == "brownout")
        self.assertEqual(brown["near"]["commands"], ["Shoot > Spin up"])
        self.assertEqual(brown["near"]["buttons"], ["Right bumper (controller 0)"])
        self.assertEqual(doc["cant_see"], ["Which motors were working: this log has no motor rows."])


class OnThePage(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(WEB, name), encoding="utf-8") as fh:
            return fh.read()

    def test_the_timeline_is_a_view_of_the_log_checker_in_both_places(self):
        lc, page = self.read("logcheck.js"), self.read("index.html")
        self.assertIn('data-view="time"', lc)
        self.assertIn("/api/postmatch/activity?", lc)
        self.assertIn("Timeline.mount(", lc)
        self.assertLess(page.index("timeline.js"), page.index("logcheck.js"), "logcheck.js draws with it")

    def test_it_says_bunching_is_a_place_to_look_not_proof(self):
        self.assertIn("A place to look, never proof", self.read("timeline.js"))
        from slothtune import server
        self.assertIs(server.GET["/api/postmatch/activity"], server.api_postmatch_activity)

    def test_same_moment_suspects_are_one(self):
        ms = [{"t": t, "t1": t, "n": 1, "level": "error", "kind": "brownout"} for t in (30.5, 31.5, 60.4, 90.2, 20.0)]
        spans = [(30.0, 34.0), (60.0, 64.0), (90.0, 94.0)]
        sus, _ = A.suspects(ms, {("command", "Shoot"): spans, ("motor", "shooter"): spans, ("button", "Right bumper on controller 0"): spans},
                            [(5.0, 105.0)])
        self.assertEqual(len(sus), 1)
        self.assertEqual(sorted(a["name"] for a in sus[0]["also"]), ["Right bumper on controller 0", "shooter"])
        self.assertTrue(sus[0]["text"].endswith("The same moments also had shooter working and Right bumper on controller 0 held."))


if __name__ == "__main__":
    unittest.main()
