"""The troubleshooting drawings (decision 120): every check's drawing exists and says what it shows,
and each drawing keeps the spec the page relies on when it inlines several: no ids, no inline style,
no endless motion, and a still frame when the computer asks for reduced motion."""

import os
import re
import unittest
from xml.dom import minidom

from slothtune import diagnose as D

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
TS = os.path.join(WEB, "img", "ts")


class FiguresTest(unittest.TestCase):
    def figures(self):
        return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"] if c.get("figure")]

    def test_every_checks_drawing_exists_and_has_alt(self):
        found = self.figures()
        self.assertGreaterEqual(len(found), 26)
        for sid, c in found:
            f = c["figure"]
            self.assertTrue(os.path.isfile(os.path.join(WEB, *f["src"].split("/"))), (sid, f["src"]))
            self.assertGreater(len(f.get("alt", "")), 20, (sid, c["short"]))
            for twin in [f["y2027"]] if f.get("y2027") else []:
                self.assertTrue(os.path.isfile(os.path.join(WEB, *twin["src"].split("/"))), (sid, twin["src"]))
                self.assertGreater(len(twin.get("alt", "")), 20, (sid, c["short"]))

    def test_every_drawing_is_used(self):
        used = {c["figure"]["src"].rsplit("/", 1)[1] for _, c in self.figures()}
        # A drawing's 2027 twin (the FIRST Driver Station's), shown for a 2027 project, is used too.
        used |= {c["figure"]["y2027"]["src"].rsplit("/", 1)[1] for _, c in self.figures() if c["figure"].get("y2027")}
        self.assertEqual(used, {f for f in os.listdir(TS) if f.endswith(".svg")})

    def test_the_drawings_follow_the_spec(self):
        for name in sorted(os.listdir(TS)):
            if not name.endswith(".svg"):
                continue
            with open(os.path.join(TS, name), encoding="utf-8") as fh:
                src = fh.read()
            minidom.parseString(src.encode("utf-8"))
            root = f"ts-{name[:-4]}"
            self.assertIn(f'class="ts-art {root}"', src, name)
            self.assertIsNone(re.search(r'\sid="', src), f"{name}: an id clashes when the page inlines two")
            self.assertIsNone(re.search(r'\sstyle="', src), f"{name}: inline style beats the page's tokens")
            self.assertNotIn("infinite", src, f"{name}: motion must stop")
            if "animation" in src:
                self.assertIn("prefers-reduced-motion", src, f"{name}: no still frame for reduced motion")
            self.assertIn("<title>", src, name)

    def test_lesson_drawings_loop_with_pause_and_troubleshooting_ones_hold(self):
        # Stuart 12-10: "make all animated graphics loop please if it makes sense". A lesson's drawing
        # loops, with Pause (its still frame: WCAG 2.2.2) and Replay. A troubleshooting drawing draws
        # itself in and holds the finished picture to study (decision 121), so it does not loop.
        loops = holds = 0
        for dirpath, _dirs, files in os.walk(os.path.join(WEB, "img")):
            for f in files:
                if not f.endswith(".svg"):
                    continue
                with open(os.path.join(dirpath, f), encoding="utf-8") as fh:
                    src = fh.read()
                if "@keyframes" not in src:
                    continue
                where = os.path.join(dirpath, f)
                self.assertIn("prefers-reduced-motion: reduce", src, where + ": Pause shows this still frame")
                if os.path.basename(dirpath) == "ts":
                    holds += 1
                    self.assertNotIn("infinite", src, where)
                else:
                    loops += 1
                    bare = re.sub(r"\([^)]*\)", "()", src)   # timing functions hold numbers too
                    self.assertIsNone(re.search(r"animation:[^;}]*\s\d+\s*[;},]", bare), where + ": a count, not infinite")
        self.assertGreater(loops, 150)
        self.assertGreater(holds, 10)
        with open(os.path.join(WEB, "learn.js"), encoding="utf-8") as fh:
            learn = fh.read()
        self.assertIn("data-replay", learn)
        self.assertIn("data-pause", learn)
        self.assertIn('"?r=" + Date.now()', learn)
        self.assertIn('"@media all"', learn)

    def test_the_connector_checks_stay_rev(self):
        cuts = D.BY_ID["cuts_out"]["checks"]
        shorts = [c["short"] for c in cuts]
        for s in ("Powerpoles clicked and flush", "PDH terminals clamped", "Push-button terminals held",
                  "Ferrules full, crimped square", "CAN plugs latched", "Wire gauge fits each breaker"):
            self.assertIn(s, shorts)
        tiers = [c["tier"] for c in cuts]
        self.assertEqual(tiers, sorted(tiers))


if __name__ == "__main__":
    unittest.main()
