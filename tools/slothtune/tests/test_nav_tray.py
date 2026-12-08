"""Decision 282: the open stage's tools sit in a tray named for the stage ("Bring-up:"), as flat tabs,
so they read as that stage's parts and not as more stages."""
import unittest
from pathlib import Path

from slothtune import stages

HERE = Path(__file__).resolve().parents[1]

CSS = (HERE / "web" / "style.css").read_text(encoding="utf-8")


class NavTray(unittest.TestCase):
    def test_each_tray_carries_its_stage_name(self):
        nav = stages.nav_html()
        for s in stages.stages():
            if f'id="tools-{s["id"]}"' in nav:
                self.assertIn(f'data-for="{s["id"]}" data-short="{s["short"]}"', nav)

    def test_tray_is_named_and_its_tools_are_flat(self):
        self.assertIn('.tabs .stage-tools.open::before { content: attr(data-short) ":";', CSS)
        self.assertIn("border: 1px solid transparent; border-radius: 9px; background: none; }", CSS)


if __name__ == "__main__":
    unittest.main()
