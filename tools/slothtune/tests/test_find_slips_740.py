"""Decision 740: Start here's box reads a slip of the fingers as the word it was meant to be.

A student types fast, in a pit, often on a touch screen. Decision 739's phrasings were typed again with one
slip in the longest word of each (two neighbors swapped, a letter dropped, a letter doubled, or the key
beside it): of 489, the box as it was put the right problem first for 294 (445 when typed right) and did
not list it at all for 83. "Ds wont cnonect" found nothing.

Now a typed word that is not a word is read as the problems' word one slip away from it, and the line over
the question says which word it read as which. With the same slips: 430 first, 6 not listed. A phrasing
typed right is read exactly as before. "Not a word" needs a dictionary, and the tool's own lessons, tips
and manual stand in for one, so that "strange" is not read as "strong"."""

import os
import random
import re
import unittest
from pathlib import Path

from slothtune import findproblem as F
from slothtune import server

import test_find_words_739 as T739

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

BESIDE = {"a": "s", "e": "r", "i": "o", "o": "i", "r": "t", "t": "r", "n": "m", "m": "n", "s": "a", "l": "k", "c": "v",
          "d": "f", "g": "h", "u": "y"}


def slip(word, rng):
    """One slip of the fingers inside a word: two neighbors swapped, a letter dropped or doubled, or the
    key beside it. The first letter is typed right, as it nearly always is."""
    i = rng.randrange(1, len(word) - 1)
    kind = rng.choice(("swap", "drop", "double", "beside"))
    if kind == "swap" and word[i] != word[i + 1]:
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if kind == "drop":
        return word[:i] + word[i + 1:]
    if kind == "double":
        return word[:i] + word[i] + word[i:]
    return word[:i] + BESIDE.get(word[i], "e" if word[i] != "e" else "a") + word[i + 1:]


def slipped(seed):
    """Decision 739's phrasings, each with one slip in its longest word that counts: ``[(typed, right)]``."""
    rng = random.Random(seed)
    rows = []
    for _was, typed, right in T739.ROWS:
        words = [w for w in typed.split() if w not in F.STOP and len(w) >= 5 and w.isalpha()]
        if words:
            key = max(words, key=len)
            bad = slip(key, rng)
            if bad != key:
                rows.append((re.sub(r"\b%s\b" % key, bad, typed, count=1), right))
    return rows


def places(rows):
    got = [T739.place(typed, right) for typed, right in rows]
    return got.count(1), sum(1 for p in got if 1 <= p <= 3), got.count(0)


class OneSlip(unittest.TestCase):
    def test_what_one_slip_is(self):
        for a, b in (("cnonect", "connect"), ("moter", "motor"), ("wheeel", "wheel"), ("whel", "wheel"), ("gryo", "gyro"),
                     ("enocder", "encoder"), ("battrey", "battery")):
            self.assertTrue(F._one_slip(a, b), (a, b))
            self.assertTrue(F._one_slip(b, a), (a, b))

    def test_what_it_is_not(self):
        for a, b in (("motor", "motor"), ("meter", "motor"), ("mtr", "motor"), ("conect", "connected"), ("abcd", "badc"),
                     ("abcd", "cbad")):
            self.assertFalse(F._one_slip(a, b), (a, b))


class Mend(unittest.TestCase):
    def test_a_slip_is_read_as_the_word_meant(self):
        for typed, meant in (("cnonect", "connect"), ("moter", "motor"), ("enocder", "encoder"), ("elevtor", "elevator"),
                             ("battrey", "battery"), ("camrea", "camera"), ("twichy", "twitchy"), ("joystik", "joystick"),
                             ("brwonout", "brownout"), ("autonomus", "autonomous"), ("sidways", "sideways"), ("frward", "forward")):
            self.assertEqual(F.mend(typed), meant, typed)

    def test_a_word_that_only_starts_like_a_known_one_is_mended_too(self):
        # "Restrts" starts with "rest" and "backwatds" with "back", which the search would have read them as.
        for typed, meant in (("restrts", "restarts"), ("backwatds", "backwards"), ("controlller", "controller"),
                             ("steerin", "steering"), ("jumppy", "jumpy"), ("shootre", "shooter"), ("wheeel", "wheel")):
            self.assertEqual(F.mend(typed), meant, typed)

    def test_four_letters_only_when_two_are_swapped(self):
        self.assertEqual(F.mend("gryo"), "gyro")
        self.assertEqual(F.mend("spni"), "spin")
        for typed in ("coms", "vers", "whel", "moto", "arm", "pdh"):
            self.assertEqual(F.mend(typed), typed)

    def test_a_real_word_is_left_alone(self):
        # None of these is in a problem's text; each is one slip from a word that is.
        for word in ("strange", "bringing", "stacked", "mental"):
            self.assertNotIn(word, F._vocabulary()[0], word)
            self.assertEqual(F.mend(word), word)
        for word in ("motor", "wheels", "connection", "smells", "doesnt", "robot"):
            self.assertEqual(F.mend(word), word)

    def test_the_first_letter_has_to_be_right(self):
        for typed in ("kotor", "xonnect", "ancoder"):
            self.assertEqual(F.mend(typed), typed)

    def test_a_word_with_a_number_in_it_is_left_alone(self):
        for typed in ("spark2", "can0", "10v"):
            self.assertEqual(F.mend(typed), typed)

    def test_no_known_word_near_it_leaves_it_as_typed(self):
        for typed in ("limelite", "osilates", "zzzzzz"):
            self.assertEqual(F.mend(typed), typed)

    def test_mended_lists_each_word_once_in_the_order_typed(self):
        self.assertEqual(F.mended("moter and moter wont cnonect"), [["moter", "motor"], ["cnonect", "connect"]])
        self.assertEqual(F.mended("arm falls"), [])
        self.assertEqual(F.mended(""), [])
        self.assertEqual(F.mended(None), [])

    def test_a_slip_inside_a_phrase_still_makes_the_phrase(self):
        self.assertEqual(F.terms("robot tured off"), ["shutoff"])
        self.assertEqual(F.terms("wheels dont spni"), ["wheel", "nospin"])
        self.assertEqual(F.terms("lost conection"), ["disconnect"])


class Finds(unittest.TestCase):
    def test_typed_with_a_slip_finds_its_problem_first(self):
        for typed, want in (("ds wont cnonect", "no_comms"), ("moter is hot", "motor_hot"), ("gryo drifts", "gyro"),
                            ("elevtor falls", "mechanism_sags"), ("robot is twichy", "twitchy"), ("intkae jams", "intake_jams"),
                            ("wheel bakcwards", "wheel_backwards"), ("enocder not counting", "drive_encoder"),
                            ("battrey dies", "cuts_out"), ("camrea cant see tags", "camera"), ("joystik not working", "button_wrong"),
                            ("brwonout", "cuts_out"), ("sterring is slow", "pod_slow"), ("robot tured off", "cuts_out")):
            got = F.find(typed)
            self.assertTrue(got, typed)
            self.assertEqual(got[0], want, (typed, got))

    def test_the_739_phrasings_with_a_slip_in_their_longest_word(self):
        rows = slipped(740)
        self.assertGreater(len(rows), 480)
        first, three, missing = places(rows)                 # 430, 479, 6 of 489 when written
        self.assertGreaterEqual(first, 418)
        self.assertGreaterEqual(three, 471)
        self.assertLessEqual(missing, 12)

    def test_without_the_mending_those_slips_cost_a_third_of_them(self):
        rows = slipped(740)
        mend = F.mend
        F.mend = lambda word: word
        try:
            first, three, missing = places(rows)             # 294, 383, 83 of 489
        finally:
            F.mend = mend
        self.assertLess(first, 320)
        self.assertGreater(missing, 60)

    def test_typed_right_every_word_is_read_as_typed(self):
        for _was, typed, _right in T739.ROWS:
            self.assertEqual(F.mended(typed), [], typed)


class Vocabulary(unittest.TestCase):
    def test_the_files_that_stand_in_for_a_dictionary_are_there(self):
        here = os.path.dirname(os.path.abspath(F.__file__))
        for name in F.REAL_WORDS_IN:
            self.assertTrue(os.path.isfile(os.path.join(here, *name.split("/"))), name)
        self.assertGreater(len(F._vocabulary()[2]), 4000)

    def test_without_them_it_still_mends_and_nothing_breaks(self):
        names = F.REAL_WORDS_IN
        F.REAL_WORDS_IN = ("not-there.json",)
        F._vocabulary.cache_clear()
        F.mend.cache_clear()
        try:
            self.assertEqual(F._vocabulary()[2], frozenset())
            self.assertEqual(F.mend("cnonect"), "connect")
            self.assertEqual(F.find("ds wont cnonect")[0], "no_comms")
        finally:
            F.REAL_WORDS_IN = names
            F._vocabulary.cache_clear()
            F.mend.cache_clear()
        self.assertGreater(len(F._vocabulary()[2]), 4000)

    def test_the_words_phrases_are_made_of_are_known_without_their_endings(self):
        written = F._vocabulary()[0]
        for word in ("turn", "shut", "spin", "push", "flip", "middle", "forever"):
            self.assertIn(word, written, word)
        for scrap in ("ting", "ning"):          # endings out of "(?:s|ing|ting)": not words
            self.assertNotIn(scrap, written, scrap)


class Server(unittest.TestCase):
    def test_read_is_there_only_when_a_word_was_mended(self):
        r = server.api_symptoms_find({"q": "ds wont cnonect"})
        self.assertEqual(r["read"], [["cnonect", "connect"]])
        self.assertEqual(r["ids"][0], "no_comms")
        self.assertNotIn("read", server.api_symptoms_find({"q": "arm falls"}))
        self.assertEqual(server.api_symptoms_find({}), {"ok": True, "q": "", "ids": [], "views": []})


class Page(unittest.TestCase):
    def test_the_line_says_which_word_was_read_as_which(self):
        note = JS[JS.index("  const findReadAs = "):JS.index("  function pickOutHtml() {")]
        self.assertIn("`${r[0][0]} as ${r[0][1]}${r.length > 1 ? ` (and ${r.length - 1} more)` : \"\"}`", note)
        self.assertIn("`Read ${read}: ", note)
        self.assertIn("Pick one, or type it again.`", note)
        self.assertIn("`Read ${read}: no problem fits. Say what it does and which part, or pick below.`", note)
        self.assertIn("No problem fits those words.", note)          # typed right, the line is as it was

    def test_what_was_read_comes_and_goes_with_the_answer(self):
        self.assertIn("      findRead = (r && r.read) || [];\n", JS)
        self.assertIn("if (!q) { findIds = null; findViews = []; findRead = []; paintFind(); return; }", JS)
        self.assertIn("findIds = null; findViews = []; findRead = []; paintFind(); } });", JS)

    def test_the_typed_word_is_put_on_the_page_as_text_never_as_markup(self):
        self.assertIn("note.textContent = findNote();", JS)
        self.assertIn('role="status">${esc(findNote())}</p>', JS)

    def test_the_boxs_tip_says_it(self):
        self.assertIn("A word with a slip in it is read as the word meant, and the line says which.", TIPS)


if __name__ == "__main__":
    unittest.main()
