"""Stuart 12-19: "in the lessons can we get some quick physics kinematics lessons. position, velocity,
acceleration. gravity, motion, parabolic motion, ramps, mass acceleration force energy, simple machines
just with algebra to start. maybe a second Deeper physics reexplaining in calculus".

Two chapters: physics with algebra right after the vectors chapter it needs, and physics again with
calculus right after the calculus chapter. Every lesson has its own drawing, which plays once and holds
its finished picture, and the key formulas are there."""
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

ALGEBRA = ["phys_motion", "phys_accel", "phys_gravity", "phys_projectile", "phys_forces", "phys_circular", "phys_ramps", "phys_work", "phys_energy",
           "phys_momentum", "phys_springs", "phys_rotation", "phys_com", "phys_inertia", "phys_tipping", "phys_machines"]
CALCULUS = ["phys_calc_kinematics", "phys_calc_motor", "phys_calc_drag", "phys_calc_work", "phys_calc_rotation"]


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


LEARN = read("learn.js")
_U0 = LEARN.index("const UNITS = [")
UNITS = LEARN[_U0:LEARN.index("\n  ];", _U0)]
CHAPTERS = [(m.group(1), m.group(2), re.findall(r'"(\w+)"', m.group(3)))
            for m in re.finditer(r'\{ id: "(\w+)", title: "([^"]+)",[^\[]*lessons: \[([^\]]*)\]', UNITS)]
IDS = [c[0] for c in CHAPTERS]


def lesson(key):
    """The lesson's source text, from its key to the end of its links."""
    m = re.search(r"^    " + key + r": \{ title:", LEARN, re.M)
    end = re.compile(r"links: \[[^\]]*\] \},").search(LEARN, m.end())
    return LEARN[m.start():end.end()]


class PhysicsChapters(unittest.TestCase):
    def test_the_two_chapters_sit_after_the_math_they_need(self):
        self.assertEqual(IDS[IDS.index("math_trig") + 1], "phys", "algebra physics right after triangles and vectors")
        self.assertEqual(IDS[IDS.index("math_calc") + 1], "phys_calc", "calculus physics right after the calculus chapter")
        self.assertLess(IDS.index("phys"), IDS.index("motors"))
        self.assertLess(IDS.index("phys_calc"), IDS.index("basics"))
        chap = dict((c[0], c) for c in CHAPTERS)
        self.assertEqual(chap["phys"][2], ALGEBRA)
        self.assertEqual(chap["phys_calc"][2], CALCULUS)
        self.assertIn("Physics with algebra", chap["phys"][1])
        self.assertIn("Physics again, with calculus", chap["phys_calc"][1])

    def test_every_chapter_title_starts_with_its_number(self):
        for n, (cid, title, _) in enumerate(CHAPTERS, 1):
            self.assertTrue(title.startswith(f"{n}. "), f"{cid}: {title}")

    def test_the_manual_points_at_the_feedback_chapter_by_its_number(self):
        m = re.search(r"Learn's chapter (\d+), Feedback", read("manual.html"))
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), IDS.index("fb") + 1)


class PhysicsLessons(unittest.TestCase):
    def test_every_lesson_has_its_own_drawing(self):
        for key in ALGEBRA + CALCULUS:
            src = lesson(key)
            m = re.search(r'figure: \{ src: "(img/physics/' + key + r'\.svg)", alt: "([^"]{40,})", caption: "([^"]{10,})" \}', src)
            self.assertIsNotNone(m, key)
            path = os.path.join(WEB, *m.group(1).split("/"))
            self.assertTrue(os.path.isfile(path), path)

    def test_the_drawings_play_once_hold_and_respect_reduced_motion(self):
        for key in ALGEBRA + CALCULUS:
            with open(os.path.join(WEB, "img", "physics", key + ".svg"), encoding="utf-8") as fh:
                svg = fh.read()
            self.assertIn("prefers-reduced-motion: reduce", svg, key)
            self.assertNotIn("infinite", svg, key)
            for anim in re.findall(r"animation: ([^;}]+)", svg):
                if anim.strip().startswith("none"):
                    continue
                self.assertTrue(anim.strip().endswith(" 1 both"), f"{key}: {anim}")
            sizes = [float(x) for x in re.findall(r'font-size="([\d.]+)"', svg)]
            self.assertTrue(sizes and min(sizes) >= 12, f"{key}: text at least 12 px")
            self.assertIn("<desc", svg, key)

    def test_the_key_formulas_are_there(self):
        want = {
            "phys_motion": ["displacement &divide; time", "12 ft/s"],
            "phys_accel": ["v = v<sub>0</sub> + a &times; t", "x = x<sub>0</sub> + v<sub>0</sub> &times; t + &frac12; &times; a &times; t<sup>2</sup>",
                           "v<sup>2</sup> = v<sub>0</sub><sup>2</sup> + 2 &times; a &times; d"],
            "phys_gravity": ["32.2 ft/s²", "9.81 m/s²", "56.7 kg", "W = m &times; g"],
            "phys_projectile": ["v &times; cos(angle)", "27.5 ft", "8.2 ft"],
            "phys_forces": ["F = m &times; a", "&mu; &times; N", "35 ft/s²"],
            "phys_ramps": ["W &times; sin(angle)", "W &times; cos(angle)", "32.4 lb", "tan(angle) &gt; &mu;"],
            "phys_energy": ["KE = &frac12; &times; m &times; v<sup>2</sup>", "PE = m &times; g &times; h", "force &times; speed"],
            "phys_circular": ["a = v<sup>2</sup> &divide; r", "25 ft/s²", "11.9 ft/s"],
            "phys_work": ["Work = force &times; distance", "Power = work &divide; time", "339 W", "torque &times; spin speed"],
            "phys_momentum": ["p = m &times; v", "F &times; t = m &times; change in v", "conserved"],
            "phys_springs": ["F = k &times; x", "&frac12; &times; k &times; x<sup>2</sup>", "3.1 times a second"],
            "phys_com": ["1,155 &divide; 125 = 9.24 in", "12.24 in", "17.6 in"],
            "phys_inertia": ["I = m &times; r<sup>2</sup>", "&tau; = I &times; &alpha;", "L = I &times; &omega;"],
            "phys_tipping": ["a = g &times; b &divide; h", "0.98 g", "1.30 g"],
            "phys_rotation": ["v = &omega; &times; r", "17.5 ft/s", "180 in&middot;lb", "cos 60&deg;"],
            "phys_machines": ["Mechanical advantage", "Efficiency", "Lever", "Pulley", "Screw", "Gears", "Wedge"],
            "phys_calc_kinematics": ["v = dx/dt", "a = dv/dt", "jerk"],
            "phys_calc_motor": ["dv/dt = (V - kV &times; v) &divide; kA", "&tau; (tau) = kA &divide; kV", "terminal speed"],
            "phys_calc_drag": ["Euler's method", "20.5 ft", "21.0 ft"],
            "phys_calc_work": ["W = &int; F dx", "F &times; v", "work-energy theorem"],
            "phys_calc_rotation": ["&tau; = I &times; &alpha;", "I = &int; r<sup>2</sup> dm", "&frac13; m L<sup>2</sup>", "&frac12; m R<sup>2</sup>"],
        }
        for key, parts in want.items():
            src = lesson(key)
            for part in parts:
                self.assertIn(part, src, key)

    def test_the_lessons_use_only_the_book_tags_and_link_their_neighbors(self):
        for key in ALGEBRA + CALCULUS:
            src = lesson(key)
            body = src[src.index("body: ["):]
            for tag in re.findall(r"<(\w+)", body):
                self.assertIn(tag, {"b", "i", "code", "sup", "sub", "span", "a"}, key)
            for span in re.findall(r"<span [^>]*>", body):
                self.assertRegex(span, r'^<span class=\\"(term\\" tabindex=\\"0\\" data-learn=\\"\w+|mono)\\">$', key)
            self.assertRegex(src, r'links: \["\w+', key)
        self.assertIn('data-learn=\\"math_vector_sum\\"', lesson("phys_motion"))
        self.assertIn('data-learn=\\"traction\\"', lesson("phys_forces"))
        self.assertIn('data-learn=\\"mech_flywheel\\"', lesson("phys_energy"))
        for k in ("gear_ratio", "mech_arm", "kG"):
            self.assertIn(f'data-learn=\\"{k}\\"', lesson("phys_rotation"))
        for k in ("kV", "kA", "feedforward"):
            self.assertIn(f'data-learn=\\"{k}\\"', lesson("phys_calc_motor"))
        for k in ("moment_of_inertia", "mech_flywheel"):
            self.assertIn(f'data-learn=\\"{k}\\"', lesson("phys_calc_rotation"))


if __name__ == "__main__":
    unittest.main()
