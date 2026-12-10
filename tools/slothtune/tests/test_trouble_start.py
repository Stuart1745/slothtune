"""Troubleshoot's first page (decision 281): the method as a flow chart, every problem as a bulleted
list (never "N more"), where each answer comes from, and the Chief Delphi and Discord buttons."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


class StartHere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")
        cls.tips = (WEB / "tips.js").read_text(encoding="utf-8")

    def _fn(self, name, until):
        return self.js[self.js.index(f"function {name}"):self.js.index(f"function {until}")]

    def test_flow_has_five_steps_common_to_rare(self):
        flow = self.js[self.js.index("const FLOW = ["):self.js.index("const FREQ")]
        self.assertEqual(len(re.findall(r"\{ t: ", flow)), 5)
        for word in ("What do you see?", "Most likely", "Less common", "Rare", "Fix one thing, test again"):
            self.assertIn(word, flow)

    def test_how_to_think_teaches_the_method(self):
        how = self._fn("howHtml", "boardHtml")
        self.assertEqual(how.count("<li><b>"), 6)
        for idea in ("rules in and out", "cheapest first", "Change one thing", "Chief Delphi"):
            self.assertIn(idea, how)

    def test_board_lists_every_problem_as_bullets(self):
        board = self._fn("boardHtml", "helpHtml")
        self.assertIn('<ul class="ts-group-list">${b.symptoms.map(id =>', board)
        self.assertNotIn("slice(", board)
        self.assertNotIn("more…", board)
        self.assertNotIn("more...", board)
        self.assertIn("doing wrong?", board)

    def test_every_branch_has_an_icon(self):
        icons = self.js[self.js.index("const BRANCH_ICON"):self.js.index("const iconOf")]
        for key in ("connect", "code", "enable", "still", "one", "drive", "badly", "sensors", "cuts"):
            self.assertRegex(icons, rf"\b{key}: ")

    def test_help_buttons_open_chief_delphi_and_discord_in_a_new_tab(self):
        self.assertIn('"https://www.chiefdelphi.com/search?q=" + encodeURIComponent(q)', self.js)
        self.assertIn('const DISCORD_URL = "https://discord.gg/frc"', self.js)
        self.assertIn('const YAGSL_DISCORD_URL = "https://discord.gg/yass"', self.js)   # Stuart 12-09
        self.assertEqual(self.js.count('"_blank", "noopener"'), 4)
        self.assertIn('data-cd-q="${esc(c.title)}"', self.js)   # on a problem's page too
        # YAGSL's Discord on the help lane, and on a problem's page only when it is about swerve.
        self.assertIn('${isSwerve(c.id) ? `<button class="btn" data-yagsl-discord', self.js)
        self.assertIn('data-yagsl-discord data-tip="trouble.yagsl-discord">YAGSL Discord', self.js)

    def test_each_check_says_where_its_answer_comes_from(self):
        self.assertIn('Answer from:', self.js)
        for k in ("you", "files", "robot", "network", "log"):
            self.assertRegex(self.js, rf"\b{k}: \[\"")

    def test_new_tips_exist(self):
        for k in ("trouble.flow", "trouble.how", "trouble.cd", "trouble.cd-problem", "trouble.discord", "trouble.src"):
            self.assertIn(f'"{k}": [', self.tips)
        self.assertNotIn('"trouble.more"', self.tips)

    def test_old_branch_cards_are_gone(self):
        self.assertNotIn("ts-branch", self.js + self.css)
        self.assertNotIn("openBranch", self.js)

    def test_only_board_and_lane_scroll_and_how_floats(self):
        self.assertIn(".ts-board, .ts-lane { min-height: 0; overflow-y: auto; }", self.css)
        self.assertRegex(self.css, r"\.ts-how-body \{ position: absolute;")


if __name__ == "__main__":
    unittest.main()
