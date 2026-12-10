"""Decisions 262-264 (Stuart 12-07): "I would also like to make a sloth tune installer that can be auto
updated from github" - a public repo (MIT), a setup wizard (.exe / .dmg), and a numbered release each time
main passes CI that the installed app offers as "Update to v<n>".

Pinned here: where an installed app keeps its files (paths.py), the updater's version, file and checksum
choices (updater.py), the first-run copy of the robots, and the build files the release workflow uses."""

import hashlib
import os
import re
import shutil
import tempfile
import unittest

from slothtune import paths
from slothtune import updater as U

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


RELEASE = {
    "tag_name": "v1.42", "name": "Sloth Tune v1.42", "body": "Since v1.41:\n- a fix", "published_at": "2026-12-07T18:00:00Z",
    "assets": [
        {"name": "SlothTune-1.42-setup.exe", "browser_download_url": "https://github.com/x/y/releases/download/v1.42/SlothTune-1.42-setup.exe", "size": 50},
        {"name": "SlothTune-1.42-mac.dmg", "browser_download_url": "https://github.com/x/y/releases/download/v1.42/SlothTune-1.42-mac.dmg", "size": 60},
        {"name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/x/y/releases/download/v1.42/SHA256SUMS.txt", "size": 1},
    ],
}


class VersionTest(unittest.TestCase):
    def test_versions_compare_number_by_number(self):
        self.assertEqual(U.parse("v1.42"), (1, 42))
        self.assertTrue(U.newer("1.100", "1.99"))       # not a string compare
        self.assertFalse(U.newer("1.42", "1.42"))
        self.assertFalse(U.newer("1.41", "1.42"))
        self.assertFalse(U.newer(None, "1.42"))
        self.assertFalse(U.newer("1.42", None))          # run from the repo: never offered an install

    def test_each_computer_gets_its_own_file(self):
        self.assertEqual(U.platform_asset(RELEASE["assets"], "win32")["name"], "SlothTune-1.42-setup.exe")
        self.assertEqual(U.platform_asset(RELEASE["assets"], "darwin")["name"], "SlothTune-1.42-mac.dmg")
        self.assertIsNone(U.platform_asset(RELEASE["assets"], "linux"))

    def test_the_numbered_setup_wins_over_the_always_latest_copy(self):
        latest = {"name": "SlothTune-setup.exe", "browser_download_url": "https://github.com/x/y/releases/download/v1.42/SlothTune-setup.exe"}
        self.assertEqual(U.platform_asset([latest] + RELEASE["assets"], "win32")["name"], "SlothTune-1.42-setup.exe")
        self.assertEqual(U.platform_asset([latest], "win32")["name"], "SlothTune-setup.exe")

    def test_a_release_reads_to_what_the_app_needs(self):
        rel = U.read_release(RELEASE, "win32")
        self.assertEqual(rel["version"], "1.42")
        self.assertEqual(rel["asset"]["name"], "SlothTune-1.42-setup.exe")
        self.assertTrue(rel["sums_url"].endswith("SHA256SUMS.txt"))
        self.assertIsNone(U.read_release({"tag_name": "v1.43", "assets": []}, "win32")["asset"])


class ChecksumTest(unittest.TestCase):
    def test_the_download_is_checked_against_the_sums_file(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        f = os.path.join(d, "SlothTune-1.42-setup.exe")
        with open(f, "wb") as fh:
            fh.write(b"installer bytes")
        want = hashlib.sha256(b"installer bytes").hexdigest()
        self.assertEqual(U.sha256_of(f), want)
        sums = f"{'0' * 64}  SlothTune-1.42-mac.dmg\n{want.upper()} *SlothTune-1.42-setup.exe\n"
        self.assertEqual(U.expected_sum(sums, "SlothTune-1.42-setup.exe"), want)
        self.assertIsNone(U.expected_sum(sums, "SlothTune-1.43-setup.exe"))

    def test_downloads_come_only_from_github(self):
        with self.assertRaises(ValueError):
            U._get("https://example.com/SlothTune-1.42-setup.exe")
        with self.assertRaises(ValueError):
            U._get("http://github.com/x/y")               # not https

    def test_run_from_the_repo_nothing_installs(self):
        self.assertFalse(U.info()["installed"])
        self.assertIn("git", U.start(lambda: None))


class MacScriptTest(unittest.TestCase):
    def test_the_mac_update_waits_swaps_and_reopens(self):
        s = U.mac_script("/Users/a b/dl/SlothTune-1.42-mac.dmg", "/Applications/Sloth Tune.app", 4242)
        self.assertIn("kill -0 4242", s)
        self.assertIn("'/Users/a b/dl/SlothTune-1.42-mac.dmg'", s)   # quoted: names with spaces
        self.assertIn("ditto", s)
        self.assertIn("open '/Applications/Sloth Tune.app'", s)
        self.assertLess(s.index("ditto"), s.index("mv '/Applications/Sloth Tune.app'"))   # copy before swap
        self.assertEqual(U._q("it's"), "'it'\"'\"'s'")


class PathsTest(unittest.TestCase):
    def test_from_the_repo_everything_stays_where_it_was(self):
        self.assertFalse(paths.FROZEN)
        self.assertEqual(os.path.normcase(paths.TOOL_REPO), os.path.normcase(REPO))
        self.assertEqual(os.path.normcase(paths.user_robots()), os.path.normcase(REPO))
        if not os.environ.get("SLOTHTUNE_DATA"):
            self.assertEqual(paths.data("runs"), os.path.join(paths.PKG, "runs"))

    def test_first_run_copies_only_what_is_missing(self):
        src, dest = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, src, True)
        self.addCleanup(shutil.rmtree, dest, True)
        for name in ("Peashooter", "Black team", "Examples", "common"):
            os.makedirs(os.path.join(src, name, "src"))
            os.makedirs(os.path.join(src, name, "build"))       # never copied
            with open(os.path.join(src, name, "src", "Gains.java"), "w") as fh:
                fh.write("bundled")
        os.makedirs(os.path.join(dest, "Peashooter", "src"))
        with open(os.path.join(dest, "Peashooter", "src", "Gains.java"), "w") as fh:
            fh.write("saved by a student")
        copied = paths.seed_robots(dest, src)
        self.assertEqual(sorted(copied), ["Black team", "Examples", "common"])
        with open(os.path.join(dest, "Peashooter", "src", "Gains.java")) as fh:
            self.assertEqual(fh.read(), "saved by a student")
        self.assertFalse(os.path.exists(os.path.join(dest, "Black team", "build")))
        self.assertEqual(paths.seed_robots(dest, src), [])


class BuildFilesTest(unittest.TestCase):
    def test_the_release_runs_after_ci_on_main_and_checks_each_build(self):
        wf = read(".github", "workflows", "release.yml")
        self.assertIn("workflows: [CI]", wf)
        self.assertIn("branches: [main]", wf)
        self.assertIn("conclusion == 'success'", wf)
        self.assertIn("installer/smoke.py", wf)
        self.assertIn("SHA256SUMS.txt", wf)
        self.assertNotIn("secrets.", wf)                   # GITHUB_TOKEN only

    def test_every_release_carries_the_always_latest_setup(self):
        wf = read(".github", "workflows", "release.yml")
        self.assertIn("cp SlothTune-*-setup.exe SlothTune-setup.exe", wf)
        self.assertLess(wf.index("SlothTune-setup.exe &&"), wf.index("sha256sum *"))   # checked like the rest
        self.assertIn("releases/latest/download/SlothTune-setup.exe", read("README.md"))

    def test_names_agree_between_the_build_the_wizard_and_the_updater(self):
        iss = read("installer", "slothtune.iss")
        self.assertIn("OutputBaseFilename=SlothTune-{#AppVersion}-setup", iss)
        self.assertIn("PrivilegesRequired=lowest", iss)
        self.assertIn("Check: WizardSilent", iss)           # an update starts the new version
        self.assertIn('f"SlothTune-{version}-mac.dmg"', read("installer", "build.py"))
        self.assertIn(U.REPO_SLUG, iss)
        spec = read("installer", "slothtune.spec")
        for part in ("common", "Black team", "Peashooter", "Examples", "use_this_library.gradle"):
            self.assertIn(part, spec)

    def test_the_build_version_file_is_never_committed(self):
        self.assertIn("_version.py", read("tools", "slothtune", ".gitignore"))
        self.assertFalse(os.path.exists(os.path.join(paths.PKG, "_version.py")))
        self.assertTrue(re.search(r"^MIT License", read("LICENSE")))


if __name__ == "__main__":
    unittest.main()
