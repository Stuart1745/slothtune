"""Decision 265 (Stuart 12-07): the repo is public, so no student's name goes into it. "Kishore's Auto"
(a first name in the team's own public Peashooter auto) is kept; the next one is refused here, in the
gate and in CI. How the check works, and what to do when it fails: slothtune/names.py."""

import os
import shutil
import subprocess
import tempfile
import unittest

from slothtune import names


class NamesTest(unittest.TestCase):
    def test_no_new_capitalized_word_is_unreviewed(self):
        new = names.unreviewed()
        self.assertFalse(new, "Capitalized words never seen in lowercase, not yet reviewed (decision 265):\n"
                         + "\n".join(f"  {w}  (first in {f})" for w, f in sorted(new.items()))
                         + "\nA student's name: take it out. Anything else: add it to "
                         "tools/slothtune/tests/words_reviewed.txt.")

    def test_no_email_address_but_the_commit_trailer(self):
        self.assertEqual(names.emails(), [])

    def test_words_split_at_camel_case(self):
        self.assertEqual(list(names.words("KishoreAuto kishore's PIDController")),
                         ["Kishore", "Auto", "kishore", "s", "PID", "Controller"])

    def test_a_new_name_in_a_file_or_a_file_name_is_caught(self):
        # Made up here so this file doesn't trip its own check.
        zeb, xan, mail = "Zeb" + "ulon", "Xan" + "the", "someone" + "@" + "example.org"
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        subprocess.run(["git", "init", "-q", d], check=True)
        os.makedirs(os.path.join(d, "autos"))
        with open(os.path.join(d, "autos", f"{zeb}'s Auto.auto"), "w") as fh:
            fh.write('{"pathName": "left auto", "command": "auto"}')
        with open(os.path.join(d, "notes.md"), "w") as fh:
            fh.write(f"Driven by {xan} in the left auto.\nContact: {mail}\n")
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        found = names.candidates(d)
        self.assertIn(zeb, found)                    # from the file name
        self.assertIn(xan, found)
        self.assertNotIn("Auto", found)                     # seen lowercase too
        self.assertEqual([m for _, m in names.emails(d)], [mail])


if __name__ == "__main__":
    unittest.main()
