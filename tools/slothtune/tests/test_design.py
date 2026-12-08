"""The robot's design file (design.py): what it catches in itself, where the code disagrees with
it, a draft from the code, and a spreadsheet import."""

import copy
import os
import unittest

from slothtune import design as D, yagslcfg as Y
from slothtune.robotrepo import PEASHOOTER_WITH_MECHANISMS, ROBOTS, needs_robots

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))


def motor(name, typ="sparkflex_vortex", cid=10, bus="rio", **kw):
    m = {"name": name, "subsystem": "Shooter", "motor": {"type": typ, "id": cid, "canbus": bus},
         "pdh": {"port": None, "breaker": None}}
    m.update(kw)
    return m


def design(motors, sensors=(), controller="roborio2", buses=({"name": "rio", "color": "yellow"},)):
    return {"version": 1, "robot": "Test", "controller": controller, "canBuses": list(buses),
            "motors": list(motors), "sensors": list(sensors)}


def titles(F, level=None):
    return [f["title"] for f in F if level is None or f["level"] == level]


class DesignCheckTest(unittest.TestCase):
    def test_a_good_file_has_nothing_to_say(self):
        d = design([motor("Shooter leader", cid=10, gearRatio=1.0, shaft="shooter"),
                    motor("Shooter follower", cid=11, gearRatio=1.0, shaft="shooter",
                          follows={"leader": "Shooter leader", "inverted": True})],
                   [{"name": "Beam break", "type": "digital", "port": 0}])
        self.assertEqual(D.check(d), [])

    def test_two_rev_controllers_on_one_id_and_bus(self):
        F = D.check(design([motor("A", "sparkmax_neo", 10), motor("B", "sparkflex_vortex", 10)]))
        self.assertTrue(any("both use CAN ID 10" in t for t in titles(F, "error")), "a MAX and a Flex share REV's ID space")
        F = D.check(design([motor("A", cid=10), motor("B", cid=10, bus="b2")], controller="systemcore",
                           buses=({"name": "rio", "color": "yellow"}, {"name": "b2", "color": "white"})))
        self.assertFalse(any("both use" in t for t in titles(F)), "the same ID on another bus is fine")

    def test_bus_colors_are_ctre_cable_colors_one_each(self):
        F = D.check(design([motor("A")], controller="systemcore",
                           buses=({"name": "rio", "color": "yellow"}, {"name": "b2", "color": "yellow"}, {"name": "b3", "color": "red"})))
        self.assertTrue(any("both yellow" in t for t in titles(F, "error")))
        self.assertTrue(any("'red' is not a CAN cable color" in t for t in titles(F, "error")))
        F = D.check(design([motor("A")], buses=({"name": "rio", "color": "yellow"}, {"name": "b2", "color": "white"})))
        self.assertTrue(any("2 CAN buses on a roboRIO" in t for t in titles(F, "warn")))

    def test_a_shared_shaft_needs_two_motors_and_their_ratios(self):
        F = D.check(design([motor("A", shaft="roller")]))
        self.assertTrue(any("has one motor" in t for t in titles(F, "warn")))
        self.assertTrue(any("no gear ratio" in t for t in titles(F, "error")), "the shaft test compares speeds by ratio")

    def test_pdh_ports_and_breakers(self):
        F = D.check(design([motor("A", cid=1, pdh={"port": 3, "breaker": 40}), motor("B", cid=2, pdh={"port": 3, "breaker": 40}),
                            motor("C", cid=3, pdh={"port": 21, "breaker": 20}), motor("D", cid=4, pdh={"port": 24, "breaker": 40})]))
        E = titles(F, "error")
        self.assertTrue(any("both on PDH port 3" in t for t in E))
        self.assertTrue(any("20 A breaker on PDH port 21" in t for t in E), "ports 20-23 take 15 A at most")
        self.assertTrue(any("PDH port 24 out of range" in t for t in E))

    def test_sensor_ports(self):
        F = D.check(design([], [{"name": "S1", "type": "digital", "port": 0}, {"name": "S2", "type": "dutycycle", "port": 0},
                                {"name": "S3", "type": "analog", "port": 9}, {"name": "S4", "type": "lidar", "port": 1}]))
        E = titles(F, "error")
        self.assertTrue(any("share DIO port 0" in t for t in E), "a digital input and a duty-cycle encoder both use DIO 0")
        self.assertTrue(any("analog port 9 doesn't exist on a roboRIO" in t for t in E))
        self.assertTrue(any("sensor type 'lidar'" in t for t in E))
        F = D.check(design([], [{"name": "S3", "type": "analog", "port": 9}], controller="systemcore"))
        self.assertEqual(F, [], "SystemCore's ports are its own: not checked against the roboRIO's")

    def test_types_are_written_as_yagsl_does(self):
        self.assertEqual(D.split_type("sparkflex_vortex"), ("sparkflex", "vortex"))
        self.assertEqual(D.split_type("sparkmax_neo2"), ("sparkmax", "neo2"))
        F = D.check(design([motor("A", "SparkFlex Vortex")]))
        self.assertTrue(any("not a controller_motor pair" in t for t in titles(F, "error")))


@needs_robots
def cam(name, power="poe", port=None, **kw):
    c = {"name": name, "type": "luma_p2", "power": power}
    if port is not None:
        c["switchPort"] = port
    c.update(kw)
    return c


def with_net(cameras, switch=None, motors=()):
    d = design(list(motors) or [motor("A")])
    d["network"] = {"cameras": list(cameras)}
    if switch is not False:
        d["network"]["switch"] = switch or {"type": "lumaswitch2", "pdh": {"port": 4, "fuse": 20}}
    return d


class NetworkCheckTest(unittest.TestCase):
    """The design's Luma P2s and LumaSwitch 2, against Luma's wiring pages."""

    def test_a_good_poe_camera_has_nothing_to_say(self):
        F = D.check(with_net([cam("front", port=1, poeModule=True, drawW=12), cam("back", port=2, poeModule=True, drawW=12)]))
        self.assertEqual(F, [])

    def test_a_p2_is_never_on_a_vrm_or_passive_poe(self):
        F = D.check(with_net([cam("front", "vrm"), cam("back", "passive_poe")], switch=False))
        E = titles(F, "error")
        self.assertTrue(any("front (Luma P2): powered from a VRM" in t for t in E))
        self.assertTrue(any("back (Luma P2): passive 12 V PoE" in t for t in E))

    def test_poe_needs_the_module_and_a_port(self):
        F = D.check(with_net([cam("front", port=1, poeModule=False, drawW=10), cam("back", port=1, poeModule=True, drawW=10),
                              cam("side", port=5, poeModule=True, drawW=10), cam("up", poeModule=True, drawW=10)]))
        E, W = titles(F, "error"), titles(F, "warn")
        self.assertTrue(any("PoE without the PoE module" in t for t in E))
        self.assertTrue(any("both on switch port 1" in t for t in E))
        self.assertTrue(any("switch port 5" in t for t in E), "the fifth port is the radio's: no PoE")
        self.assertTrue(any("switch port None" in t for t in W))
        F = D.check(with_net([cam("front", port=1, poeModule=True, drawW=10)], switch=False))
        self.assertTrue(any("from a switch the design doesn't have" in t for t in titles(F, "error")))
        F = D.check(with_net([cam("front", **{"from": "radio"}, poeModule=True)], switch=False))
        self.assertEqual(titles(F, "error"), [], "PoE from a radio V2 needs no switch")

    def test_the_poe_budget(self):
        F = D.check(with_net([cam(n, port=i + 1, poeModule=True, drawW=25) for i, n in enumerate("abcd")]))
        self.assertTrue(any("100 W of PoE" in t for t in titles(F, "warn")), "four at 25 W is over the 90 W shared")
        F = D.check(with_net([cam("a", port=1, poeModule=True, drawW=35)]))
        self.assertTrue(any("35 W on one PoE port" in t for t in titles(F, "warn")))
        F = D.check(with_net([cam(n, port=(i % 4) + 1, poeModule=True) for i, n in enumerate("abcde")]))
        self.assertTrue(any("5 PoE cameras on the LumaSwitch 2" in t for t in titles(F, "error")))

    def test_no_draw_from_the_docs_is_said_once(self):
        F = D.check(with_net([cam("a", port=1, poeModule=True), cam("b", port=2, poeModule=True)]))
        info = [f for f in F if f["level"] == "info"]
        self.assertEqual(len(info), 1)
        self.assertIn("doesn't publish", info[0]["why"])

    def test_the_switch_and_weidmuller_feeds(self):
        F = D.check(with_net([cam("a", port=1, poeModule=True, drawW=10)], switch={"type": "lumaswitch2", "pdh": {"port": 4, "fuse": 25}}))
        self.assertTrue(any("LumaSwitch 2: a 25 A fuse" in t for t in titles(F, "error")))
        F = D.check(with_net([cam("a", port=1, poeModule=True, drawW=10)], switch={"type": "lumaswitch2", "pdh": {"port": 21, "fuse": 10}}))
        self.assertTrue(any("10 A fuse with PoE cameras" in t for t in titles(F, "warn")))
        F = D.check(with_net([cam("a", "weidmuller", pdh={"port": 22, "fuse": 15}), cam("b", "weidmuller", pdh={"port": 3, "fuse": 5})],
                             motors=[motor("A", pdh={"port": 3, "breaker": 40})]))
        E = titles(F, "error")
        self.assertTrue(any("a (Luma P2): a 15 A fuse on its Weidmuller feed" in t for t in E))
        self.assertTrue(any("both on PDH port 3" in t for t in E), "a camera's port can't be a motor's")
        F = D.check(with_net([cam("a", "weidmuller", pdh={"port": 22, "fuse": 10})], switch=False))
        self.assertEqual(F, [])

    def test_the_drawing_data(self):
        from slothtune import wiring
        n = wiring.network(with_net([cam("front", port=1, poeModule=True, drawW=12), cam("back", "weidmuller", pdh={"port": 22, "fuse": 10})]))
        self.assertEqual((n["switch"]["label"], n["switch"]["used"], n["switch"]["draw_w"]), ("LumaSwitch 2", 1, 12))
        self.assertEqual([(c["name"], c["power"], c["port"], c["pdh_port"]) for c in n["cameras"]],
                         [("front", "poe", 1, None), ("back", "weidmuller", None, 22)])
        self.assertIsNone(wiring.network(design([motor("A")])), "no cameras: nothing to draw")


class DesignAgainstCodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Y.Project(PEASHOOTER_WITH_MECHANISMS)
        cls.draft = D.from_code(cls.p)

    def test_a_draft_from_the_code_names_every_motor(self):
        names = {m["name"] for m in self.draft["motors"]}
        self.assertEqual(len(names), 15)
        self.assertIn("Spindexter", names)
        fl = next(m for m in self.draft["motors"] if m["name"] == "frontleft drive")
        # The team's Daily 651749e: Peashooter's drives are NEOs on SPARK MAXes.
        self.assertEqual((fl["motor"]["type"], fl["motor"]["id"], fl["gearRatio"]), ("sparkmax_neo", 5, 5.5), "from YAGSL's files")
        self.assertIsNone(fl["pdh"]["breaker"], "the breaker is the electrical team's to say, never guessed")

    def test_a_leader_and_its_follower_are_drafted_on_one_shaft(self):
        by = {m["name"]: m for m in self.draft["motors"]}
        self.assertEqual(by["Shooter leader"]["shaft"], by["Shooter follower"]["shaft"])
        self.assertEqual(by["Shooter follower"]["follows"], {"leader": "Shooter leader", "inverted": True})

    def test_the_code_matches_its_own_draft(self):
        # Bug found 11-28: on a NEO the code leaves unnamed (MotorKind 'NEO'), from_code drafts
        # sparkmax_neo and compare() read it as a NEO V1.1, warning on every drive motor; it only let
        # 'NEO (V1.1 or 2.0?)' through, not plain 'NEO'.
        self.assertEqual(D.compare(self.p, self.draft), [])

    def test_the_code_disagreeing_with_the_design(self):
        d = copy.deepcopy(self.draft)
        by = {m["name"]: m for m in d["motors"]}
        by["Tower"]["motor"]["id"] = 19
        by["Shooter follower"]["follows"]["inverted"] = False
        by["Spindexter"]["motor"]["type"] = "sparkflex_vortex"
        d["motors"] = [m for m in d["motors"] if m["name"] != "Intake pivot"]
        d["motors"].append(motor("Climber", cid=30))
        F = D.compare(self.p, d)
        E, W = titles(F, "error"), titles(F, "warn")
        self.assertTrue(any("Tower: CAN ID 19 in the design, 18 in the code" in t for t in E))
        self.assertTrue(any("Shooter follower: follows" in t for t in E), "a follower set the wrong way fights its leader")
        self.assertTrue(any("Spindexter: a SPARK Flex in the design, the code creates a SPARK MAX" in t for t in E))
        self.assertTrue(any("Intake pivot: in the code" in t for t in W))
        self.assertTrue(any("Climber: not in the code" in t for t in E))

    def test_swerve_gearing_against_yagsls_files(self):
        d = copy.deepcopy(self.draft)
        for m in d["motors"]:
            if m["name"].endswith(" drive"):
                m["gearRatio"] = 4.71   # MAXSwerve High, 14T, where the code says Low
        E = titles(D.compare(self.p, d), "error")
        hit = [t for t in E if t.startswith("Swerve drive gear ratio")]
        self.assertEqual(hit, ["Swerve drive gear ratio 4.71:1 in the design, 5.5:1 in the code"], "once, not per module")
        why = next(f["why"] for f in D.compare(self.p, d) if f["title"] == hit[0])
        self.assertIn("odometry reads 14% short", why)
        self.assertIn("drives 17% faster", why)
        fix = next(f["fix"] for f in D.compare(self.p, d) if f["title"] == hit[0])
        self.assertEqual((fix["file"], fix["path"], fix["value"]),
                         ("modules/physicalproperties.json", ["conversionFactors", "drive", "gearRatio"], 4.71))


class FillInTheBlanksTest(unittest.TestCase):
    """What a draft leaves blank (positive, a shared shaft's gear ratios, PDH port, breaker), filled in
    on the Bring-up tab through D.edit_motors: the same preview and write as every other save."""

    def test_filling_in_a_motors_blanks(self):
        d = design([motor("Tower", cid=18)])
        out = D.edit_motors(d, {"Tower": {"positive": " it moves game pieces toward the shooter ", "gearRatio": "4",
                                          "pdhPort": "7", "breaker": "40"}})
        t = out["motors"][0]
        self.assertEqual((t["positive"], t["gearRatio"], t["pdh"]), ("it moves game pieces toward the shooter", 4.0,
                                                                    {"port": 7, "breaker": 40}))
        self.assertIsNone(d["motors"][0]["pdh"]["port"], "the file given is left alone")

    def test_a_key_left_out_stays_and_a_blank_clears(self):
        d = design([motor("Tower", cid=18, positive="it goes up", gearRatio=4.0)])
        out = D.edit_motors(d, {"Tower": {"breaker": "30"}})
        self.assertEqual((out["motors"][0]["positive"], out["motors"][0]["gearRatio"]), ("it goes up", 4.0))
        out = D.edit_motors(d, {"Tower": {"gearRatio": "", "positive": ""}})
        self.assertEqual((out["motors"][0]["positive"], out["motors"][0]["gearRatio"]), ("", None))

    def test_what_cant_be_right_never_reaches_the_file(self):
        d = design([motor("Tower", cid=18)])
        for bad, why in (({"Nope": {"positive": "x"}}, "no motor called"), ({"Tower": {"id": 3}}, "only"),
                         ({"Tower": {"gearRatio": "four"}}, "not a number"), ({"Tower": {"gearRatio": 0}}, "gear ratio"),
                         ({"Tower": {"pdhPort": 24}}, "0 to 23"), ({"Tower": {"pdhPort": 2.5}}, "0 to 23"),
                         ({"Tower": {"breaker": 60}}, "40 A at most"), ({}, "nothing to change")):
            with self.assertRaises(ValueError) as e:
                D.edit_motors(d, bad)
            self.assertIn(why, str(e.exception), bad)

    def test_a_shared_shafts_ratios_clear_the_drafts_errors(self):
        d = design([motor("Shooter leader", cid=10, shaft="shooter", gearRatio=None),
                    motor("Shooter follower", cid=11, shaft="shooter", gearRatio=None,
                          follows={"leader": "Shooter leader", "inverted": True})])
        self.assertEqual(len(titles(D.check(d), "error")), 2)
        out = D.edit_motors(d, {"Shooter leader": {"gearRatio": 1}, "Shooter follower": {"gearRatio": 1}})
        self.assertEqual(D.check(out), [])

    @needs_robots
    def test_peashooters_draft_can_be_made_whole_in_the_app(self):
        draft = D.from_code(Y.Project(PEASHOOTER_WITH_MECHANISMS))
        errs = titles(D.check(draft), "error")
        self.assertEqual(sorted(errs), ["Shooter follower shares shaft 'shooter' but has no gear ratio",
                                        "Shooter leader shares shaft 'shooter' but has no gear ratio"])
        mech = [m["name"] for m in draft["motors"] if not m["name"].endswith((" drive", " steer"))]
        self.assertTrue(all(not m["positive"] for m in draft["motors"] if m["name"] in mech), "the draft can't know")
        out = D.edit_motors(draft, {"Shooter leader": {"gearRatio": 1}, "Shooter follower": {"gearRatio": 1}})
        self.assertEqual(titles(D.check(out), "error"), [])


class FillInTheBlanksSaveTest(unittest.TestCase):
    """The page's save: a preview of the lines that change, then the write, to the file as it is now."""

    def setUp(self):
        import json
        import tempfile
        import types
        from unittest import mock
        from slothtune import server
        self.server, self.json = server, json
        self.tmp = tempfile.mkdtemp(prefix="slothtune-design-")
        p = mock.patch.object(server.S, "project", types.SimpleNamespace(path=self.tmp, name="Testbot"))
        p.start()
        self.addCleanup(p.stop)

    def body(self, **edits):
        return {"kind": "design_motors", "edits": edits}

    def test_no_design_file_yet_says_draft_one(self):
        r = self.server.api_save_preview(self.body(Tower={"positive": "it goes up"}))
        self.assertFalse(r["ok"])
        self.assertIn("draft one", r["error"])

    def test_preview_then_write(self):
        path = D.path(self.server.S.project)
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(D.text(design([motor("Tower", cid=18, positive="")])))
        p = self.server.api_save_preview(self.body(Tower={"positive": "it goes up", "pdhPort": 7}))
        self.assertTrue(p["ok"])
        self.assertEqual(p["files"], ["src/main/deploy/design/devices.json"])
        self.assertIn('+      "positive": "it goes up"', p["diff"])
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(self.json.load(fh)["motors"][0]["positive"], "", "a preview writes nothing")
        self.assertTrue(self.server.api_save_apply(self.body(Tower={"positive": "it goes up", "pdhPort": 7}))["ok"])
        with open(path, encoding="utf-8") as fh:
            t = self.json.load(fh)["motors"][0]
        self.assertEqual((t["positive"], t["pdh"]["port"]), ("it goes up", 7))
        bad = self.server.api_save_apply(self.body(Tower={"pdhPort": 30}))
        self.assertFalse(bad["ok"])
        self.assertIn("0 to 23", bad["error"])


class DesignImportTest(unittest.TestCase):
    CSV = ("name,subsystem,kind,type,id,canbus,pdh_port,breaker,inverted,idle,current_limit,gear_ratio,positive,shaft,follows,follows_inverted,port,means\n"
           "Shooter leader,Shooter,motor,sparkflex_vortex,10,rio,4,40,no,coast,80,1,throws out,shooter,,,,\n"
           "Shooter follower,Shooter,motor,sparkflex_vortex,11,rio,5,40,,coast,80,1,throws out,shooter,Shooter leader,yes,,\n"
           "Beam break,Intake,digital,,,,,,,,,,,,,,0,a game piece is in\n"
           "Arm encoder,Arm,encoder,,,,,,,,,,,,,,\"1, 2\",\n")

    def test_buses_have_their_own_names_and_colors(self):
        csv = self.CSV + "".join(r + chr(10) for r in ("rio,Drive train,bus,yellow,,,,,,,,,,,,,,",
                                                         "mech,Intake,bus,white,,,,,,,,,,,,,,"))
        d = D.from_csv(csv, controller="systemcore")
        self.assertEqual(d["canBuses"], [{"name": "rio", "label": "Drive train", "color": "yellow"},
                                         {"name": "mech", "label": "Intake", "color": "white"}])
        d["canBuses"][1]["label"] = "drive train"
        self.assertTrue(any("both called" in t for t in titles(D.check(d), "warn")))

    def test_a_spreadsheet_becomes_a_design_file(self):
        d = D.from_csv(self.CSV, robot="Test")
        self.assertEqual(len(d["motors"]), 2)
        f = d["motors"][1]
        self.assertEqual(f["follows"], {"leader": "Shooter leader", "inverted": True})
        self.assertEqual((f["pdh"], f["idleMode"], f["currentLimit"], f["gearRatio"]), ({"port": 5, "breaker": 40}, "coast", 80, 1.0))
        self.assertEqual([s["port"] for s in d["sensors"]], [0, [1, 2]])
        self.assertEqual(D.check(d), [])


class CodeParsingTest(unittest.TestCase):
    def test_config_chains_reach_their_motor(self):
        src = """
        SparkFlex a = new SparkFlex(10, MotorType.kBrushless);
        SparkFlex b = new SparkFlex(11, MotorType.kBrushless);
        SparkFlexConfig ca = new SparkFlexConfig();
        ca.idleMode(IdleMode.kBrake).smartCurrentLimit(60);
        ca.inverted(true);
        SparkFlexConfig cb = new SparkFlexConfig();
        cb.follow(a, true).idleMode(IdleMode.kCoast);
        a.configure(ca, ResetMode.kResetSafeParameters, PersistMode.kPersistParameters);
        b.configure(cb, ResetMode.kResetSafeParameters, PersistMode.kPersistParameters);
        """
        c = D._configs(src)
        self.assertEqual(c["a"], {"follows": None, "inverted": True, "idle": "brake", "limit": 60})
        self.assertEqual(c["b"]["follows"], ("a", True))
        self.assertEqual(c["b"]["idle"], "coast")

    def test_roborio_ports_in_the_code(self):
        class P:
            java = {"src/main/java/frc/robot/Intake.java": "static final int BEAM = 3;\nDigitalInput beam = new DigitalInput(BEAM);\n"
                                                          "Encoder e = new Encoder(4, 5);\nDutyCycleEncoder arm = new DutyCycleEncoder(6);\n"}
        got = D.code_ports(P)
        self.assertEqual([(p["class"], p["kind"], p["ports"]) for p in got],
                         [("DigitalInput", "digital", [3]), ("Encoder", "encoder", [4, 5]), ("DutyCycleEncoder", "dutycycle", [6])])


if __name__ == "__main__":
    unittest.main()
