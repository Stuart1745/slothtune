"""Decision 705: Start here takes typed words.

Start here asks what kind of trouble it is, then which problem. A student who already has words for what
they see can type them: the problems that fit take the place of the nine choices, the closest first, each
with what it looks like, and the student picks one. Nothing opens by itself.

The phrases below are ones a student might type. They are pinned so a new problem, or a reworded one,
can't quietly send "arm falls" somewhere else."""

import unittest
from pathlib import Path

from slothtune import diagnose, findproblem, server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

# What is typed -> the problem that must come first.
FIRST = [
    ("arm falls", "mechanism_sags"), ("elevator drops when disabled", "mechanism_sags"), ("arm won't stay up", "mechanism_sags"),
    ("elevator falls down", "mechanism_sags"), ("climber slips down", "mechanism_sags"),
    ("arm shakes", "mechanism_shaky"), ("shooter overshoots", "mechanism_shaky"), ("shooter wheel vibrates", "mechanism_shaky"),
    ("elevator stops short", "mechanism_off"),
    ("wheel backwards", "wheel_backwards"), ("robot goes backwards", "robot_wrong_direction"),
    ("wheel points wrong way", "pod_wrong_direction"), ("wheel pointing sideways", "pod_wrong_direction"),
    ("drifts sideways", "drives_sideways"), ("robot spins in circles", "wont_drive_straight"),
    ("field relative wrong", "field_relative_wrong"), ("always robot centric", "always_robot_centric"),
    ("wrong after battery change", "wrong_after_restart"), ("works in sim not on robot", "sim_ok_robot_wrong"),
    ("creeps with no sticks", "creeps_when_idle"), ("spins while driving bends", "skew_when_rotating"),
    ("gets worse during a match", "pod_drifts"), ("geared differently", "gear_ratio"),
    ("brownout", "cuts_out"), ("robot reboots", "cuts_out"), ("battery dies fast", "cuts_out"),
    ("hit a wall and died", "hit_wall"), ("keeps disconnecting", "comms_drops"), ("radio keeps dropping", "comms_drops"),
    ("can bus errors", "can_errors"),
    ("no communication", "no_comms"), ("can't connect to robot", "no_comms"), ("red lights on driver station", "no_comms"),
    ("back from competition won't connect", "after_event"),
    ("won't deploy", "wont_deploy"), ("gradle build failed", "wont_deploy"), ("code crashed", "no_robot_code"),
    ("driver station says no robot code", "no_robot_code"), ("can't enable", "wont_enable"),
    ("nothing moves", "nothing_moves"), ("robot won't move", "nothing_moves"), ("robot not moving", "nothing_moves"),
    ("motor is hot", "motor_hot"), ("motors get warm", "motor_hot"), ("motor not spinning", "motor_dead"),
    ("module won't steer", "pod_not_moving"), ("controller not working", "button_wrong"),
    ("joystick does nothing", "button_wrong"), ("the lights are off", "leds_dark"), ("led strip wrong color", "leds_dark"),
    ("module shakes", "pod_oscillates"), ("swerve module buzzing", "pod_oscillates"), ("jerky driving", "jerky"),
    ("twitchy", "twitchy"), ("robot too fast to control", "twitchy"), ("steering slow", "pod_slow"),
    ("robot is slow", "robot_slow"), ("wheels slipping", "wheel_slip"),
    ("auto ends in the wrong spot", "auto_inaccurate"), ("path planner auto misses", "auto_inaccurate"),
    ("auto skips", "auto_skips_step"), ("first auto doesn't run", "auto_first_run"),
    ("gyro wrong", "gyro"), ("navx drifting", "gyro"), ("camera not seeing tags", "camera"),
    ("apriltags not detected", "camera"), ("limit switch", "switch_wrong"), ("beam break stuck", "switch_wrong"),
    ("encoder reads zero", "drive_encoder"),
    ("intake jams", "intake_jams"), ("intake won't pick up", "intake_jams"), ("conveyor jammed", "intake_jams"),
    ("robot tips over", "robot_tips"), ("robot fell over", "robot_tips"),
    ("shots are inconsistent", "shots_vary"), ("shooter misses", "shots_vary"),
]
# What is typed -> a problem that must be among the first three: the words fit more than one.
AMONG = [("drives in a curve", "wont_drive_straight"), ("note stuck in shooter", "intake_jams"),
         ("loses connection after a hit", "hit_wall"), ("loses connection after a hit", "comms_drops")]
NOTHING = ["", "   ", "the it is", "asdf qwerty", "robot", "?!", "driver station says"]


class Find(unittest.TestCase):
    def test_typed_words_put_the_problem_first(self):
        wrong = [(q, want, findproblem.find(q)[:3]) for q, want in FIRST if findproblem.find(q)[:1] != [want]]
        self.assertEqual(wrong, [])

    def test_words_that_fit_two_problems_list_both(self):
        for q, want in AMONG:
            self.assertIn(want, findproblem.find(q)[:3], q)

    def test_the_phrases_reach_every_start_here_group(self):
        group = {sid: key for key, _label, _looks, ids in diagnose.ENTRY for sid in ids}
        self.assertEqual({group[want] for _q, want in FIRST}, {e[0] for e in diagnose.ENTRY})

    def test_words_that_say_nothing_find_nothing(self):
        for q in NOTHING + [None]:
            self.assertEqual(findproblem.find(q), [], q)

    def test_it_lists_real_problems_once_each_and_never_more_than_six(self):
        for q, _want in FIRST + AMONG + [("wheel motor module robot drive wrong slow", None)]:
            got = findproblem.find(q)
            self.assertLessEqual(len(got), 6, q)
            self.assertEqual(len(got), len(set(got)), q)
            for sid in got:
                self.assertIn(sid, diagnose.BY_ID, q)

    def test_every_problem_is_found_by_its_own_title(self):
        for s in diagnose.SYMPTOMS:
            self.assertEqual(findproblem.find(s["title"])[:1], [s["id"]], s["title"])

    def test_capitals_marks_and_endings_do_not_matter(self):
        self.assertEqual(findproblem.find("ARM FALLS!!"), findproblem.find("arm falls"))
        self.assertEqual(findproblem.find("the arm is falling"), findproblem.find("arm falls"))
        self.assertEqual(findproblem.find("Won\u2019t deploy"), findproblem.find("won't deploy"))

    def test_word_endings(self):
        for a, b in (("shakes", "shake"), ("shaking", "shake"), ("moves", "move"), ("moving", "move"), ("twitches", "twitch"),
                     ("buzzes", "buzz"), ("batteries", "battery"), ("drives", "drive"), ("driving", "drive")):
            self.assertEqual(findproblem.stem(a), findproblem.stem(b), a)
        self.assertEqual(findproblem.stem("can"), "can")       # short words are left whole
        self.assertEqual(findproblem.stem("is"), "is")

    def test_a_very_long_search_is_cut_not_refused(self):
        self.assertEqual(findproblem.find("arm falls " + "x" * 5000), findproblem.find("arm falls"))
        self.assertLessEqual(len(findproblem.terms("word " * 400)), 1)

    def test_the_word_lists_name_real_problems(self):
        for sid in findproblem.WORDS:
            self.assertIn(sid, diagnose.BY_ID)

    def test_a_typed_word_counts_once_however_often_it_is_typed(self):
        self.assertEqual(findproblem.rank("arm arm arm falls"), findproblem.rank("arm falls"))

    def test_the_very_word_beats_one_that_only_starts_the_same(self):
        # "twitchy" is the twitchy-driving problem's own word; a module "twitches".
        got = findproblem.find("twitchy")
        self.assertLess(got.index("twitchy"), got.index("pod_oscillates"))


class Api(unittest.TestCase):
    def test_it_answers_with_ids_only(self):
        r = server.api_symptoms_find({"q": "arm falls"})
        self.assertEqual(r, {"ok": True, "q": "arm falls", "ids": findproblem.find("arm falls"), "views": []})   # views: decision 721
        self.assertEqual(r["ids"][0], "mechanism_sags")

    def test_nothing_typed_is_an_empty_list_not_an_error(self):
        self.assertEqual(server.api_symptoms_find({}), {"ok": True, "q": "", "ids": [], "views": []})
        self.assertEqual(server.api_symptoms_find({"q": ""})["ids"], [])

    def test_it_is_a_read(self):
        self.assertIs(server.GET["/api/symptoms/find"], server.api_symptoms_find)
        self.assertNotIn("/api/symptoms/find", server.POST)


class Page(unittest.TestCase):
    def test_the_box_sits_on_question_one_with_its_hover_text(self):
        q1 = JS[JS.index("  function pickHtml() {"):JS.index("  function entryHtml() {")]
        self.assertIn('<input type="search" id="ts-find-q" data-tip="trouble.find"', q1)
        self.assertIn('<span>Or type what you see</span>', q1)
        self.assertIn('"trouble.find": ["Type what the robot does, in your own words: ', TIPS)

    def test_what_fits_takes_the_nine_choices_place_and_a_card_opens_its_problem(self):
        out = JS[JS.index("  function pickOutHtml() {"):JS.index("  function pickHtml() {")]
        # Decision 721: a lookup the words fit comes before the problems, in the same grid.
        self.assertIn('if (found.length || looks.length) return `<div class="ts-pick-grid two">${looks.map(look).join("")}${found.map(s => '
                      '`<button class="ts-pick-card" data-open="${esc(s.id)}" data-tip="trouble.sym.${esc(s.id)}" data-quiet>', out)
        self.assertIn('<span class="ts-pick-t">${esc(s.title)}</span><span class="ts-pick-s">${esc(s.looks_like)}</span>', out)
        self.assertIn('$$("[data-open]", out).forEach(b => b.onclick = async () => { await open(b.dataset.open); pickGroup = null; });', out)

    def test_back_from_a_problem_picked_here_returns_to_what_the_words_fit(self):
        # Opening a problem sets its group, so Back to the list shows that group's problems. Picked from the
        # typed words, Back shows the words and what they fit instead; the list's own wiring must not undo that.
        paint = JS[JS.index("  function paintList() {"):]
        self.assertLess(paint.index('$$(".symptom, [data-open]", root).forEach('), paint.index("    wireFind();\n"))

    def test_nothing_fits_says_so_and_keeps_the_nine_choices(self):
        out = JS[JS.index("  function pickOutHtml() {"):JS.index("  function pickHtml() {")]
        self.assertIn('data-pick="${esc(x.key)}"', out)
        note = JS[JS.index("  function findNote() {"):JS.index("  function pickOutHtml() {")]
        self.assertIn("No problem fits those words.", note)

    def test_what_was_found_is_said_on_the_line_over_the_question_not_on_a_new_row(self):
        # A line of its own under the box put the nine choices 13 px out of a 1536x740 window.
        q1 = JS[JS.index("  function pickHtml() {"):JS.index("  function entryHtml() {")]
        self.assertIn('<p class="ts-kicker${findMiss() ? " warn-ink" : ""}" id="ts-find-note" role="status">${esc(findNote())}</p>', q1)
        out = JS[JS.index("  function pickOutHtml() {"):JS.index("  function wireFind() {")]
        self.assertNotIn("<p", out)
        self.assertIn('note.textContent = findNote(); note.classList.toggle("warn-ink", findMiss());', JS)
        self.assertIn(".ts-kicker.warn-ink { color: var(--warn); }", CSS)

    def test_an_older_answer_never_replaces_a_newer_one(self):
        out = JS[JS.index("  function pickOutHtml() {"):JS.index("  function pickHtml() {")]
        self.assertIn("if (seq !== findSeq) return;", out)
        self.assertIn('App.api("/api/symptoms/find?q=" + encodeURIComponent(q))', out)

    def test_it_only_reads(self):
        # No needs-library mark: the search never moves the robot or writes to it.
        out = JS[JS.index("  function pickOutHtml() {"):JS.index("  function pickHtml() {")]
        self.assertNotIn("needs-library", out)
        self.assertNotIn('"POST"', out)

    def test_a_repaint_while_typing_keeps_the_caret(self):
        paint = JS[JS.index("  function paintList() {"):]
        self.assertIn('document.activeElement.id === "ts-find-q"', paint)
        self.assertIn("fq.setSelectionRange(typing[0], typing[1]);", paint)

    def test_its_hover_card_gets_out_of_the_way_of_the_answers(self):
        # A text box's card shows on focus, right under the box: where the first answers go.
        self.assertIn('fq.oninput = () => { findQ = fq.value; if (typeof Learn !== "undefined") Learn.hide(); ', JS)

    def test_its_styles(self):
        self.assertIn(".ts-pick-top { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; ", CSS)
        self.assertIn(".ts-find-box input { width: 280px; max-width: 100%; }", CSS)


if __name__ == "__main__":
    unittest.main()
