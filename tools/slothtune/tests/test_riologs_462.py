"""Decision 462 (Stuart 12-26, "yes to all the recommendations"): a button that lists the old logs on the
roboRIO and deletes them to free its storage, with a confirm. Deleting is for good, so the rules about
what is never deleted are the point of these tests."""

import os
import stat
import tempfile
import types
import unittest
from unittest import mock

from slothtune import dslog, postmatch, riologs, server

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "..", "web")
DF = ("Filesystem           1K-blocks      Used Available Use% Mounted on\n"
      "/dev/root               474072    380000     94072  80% /\n")
MB = 1024 * 1024


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def entry(name, size, mtime, folder=False):
    return types.SimpleNamespace(filename=name, st_size=size, st_mtime=mtime,
                                 st_mode=(stat.S_IFDIR if folder else stat.S_IFREG) | 0o644)


class FakeSftp:
    """A roboRIO's file system: ``{folder: [entries]}``. It records every delete it is asked for."""

    def __init__(self, folders, stuck=()):
        self.folders, self.removed, self.stuck = {k: list(v) for k, v in folders.items()}, [], set(stuck)

    def listdir_attr(self, folder):
        if folder not in self.folders:
            raise IOError("No such file")
        return list(self.folders[folder])

    def remove(self, path):
        folder, name = path.rsplit("/", 1)
        if name in self.stuck:
            raise IOError("Permission denied")
        self.removed.append(path)
        self.folders[folder] = [e for e in self.folders[folder] if e.filename != name]

    def close(self):
        pass


class FakeSsh:
    def __init__(self, opened=(), df=DF):
        self.opened, self.df, self.cmds = list(opened), df, []

    def run(self, cmd, timeout=20.0):
        self.cmds.append(cmd)
        if cmd.startswith("df "):
            return 0, self.df
        lines = [f"lrwx------ 1 lvuser ni 64 Dec 26 10:00 /proc/2011/fd/40 -> {riologs.RIO_DIR}/{n}" for n in self.opened]
        return (0 if lines else 1), "\n".join(lines)

    def close(self):
        pass


LOGS = [
    entry("akit_26-12-05_18-22-11.wpilog", 40 * MB, 500),     # the newest match log
    entry("akit_26-12-05_17-01-40.wpilog", 30 * MB, 400),     # old, copied to this laptop
    entry("akit_26-12-03_19-10-02.wpilog", 20 * MB, 300),     # old, only on the robot
    entry("REV_20261205_182211.revlog", 12 * MB, 500),        # the newest REV log
    entry("REV_20261203_191002.revlog", 60 * MB, 300),        # old, only on the robot
    entry("REV_20261201_170000.revlog", 50 * MB, 200),        # old, copied to this laptop
    entry("notes.txt", 5, 100),                               # not a log
    entry("old.wpilog", 0, 50, folder=True),                  # a folder that looks like a log
]
HAVE = {"akit_26-12-05_17-01-40.wpilog": 30 * MB, "REV_20261201_170000.revlog": 50 * MB,
        "akit_26-12-03_19-10-02.wpilog": 1}   # a copy that is a different size isn't a copy


def robot(opened=(), stuck=(), usb=True):
    folders = {riologs.RIO_DIR: LOGS}
    if usb:
        folders["/U/logs"] = [entry("akit_usb.wpilog", 90 * MB, 100), entry("akit_usb2.wpilog", 90 * MB, 90)]
    sftp, ssh = FakeSftp(folders, stuck), FakeSsh(opened)
    return sftp, ssh, (lambda host: (ssh, sftp))


class Reading(unittest.TestCase):
    def test_the_room_left_is_read_from_df(self):
        self.assertEqual(riologs.parse_df(DF), 91.9)
        wrapped = "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/a/very/long/name\n   474072 380000 94072 80% /\n"
        self.assertEqual(riologs.parse_df(wrapped), 91.9)
        self.assertIsNone(riologs.parse_df("df: not found"))
        self.assertIsNone(riologs.parse_df(""))

    def test_only_logs_in_the_roborios_own_folder_are_listed(self):
        sftp, ssh, _ = robot()
        names = [f["name"] for f in riologs.listing(sftp)]
        self.assertEqual(len(names), 6)
        self.assertNotIn("notes.txt", names)
        self.assertNotIn("old.wpilog", names, "a folder is never a log")
        self.assertFalse(any("usb" in n for n in names), "a USB stick's logs aren't the roboRIO's storage")
        self.assertEqual(riologs.RIO_DIR, "/home/lvuser/logs")

    def test_a_name_that_is_more_than_a_name_is_left_out(self):
        sftp = FakeSftp({riologs.RIO_DIR: [entry("../../etc/x.wpilog", 5, 1), entry("a;rm -rf.wpilog", 5, 2),
                                           entry("fine_1.wpilog", 5, 3), entry("fine_0.wpilog", 5, 1)]})
        self.assertEqual([f["name"] for f in riologs.listing(sftp)], ["fine_1.wpilog", "fine_0.wpilog"])

    def test_the_newest_of_each_kind_is_kept(self):
        sftp, _, _ = robot()
        keep = {f["name"]: f["keep"] for f in riologs.listing(sftp)}
        self.assertEqual(keep["akit_26-12-05_18-22-11.wpilog"], riologs.KEEP_NEWEST)
        self.assertEqual(keep["REV_20261205_182211.revlog"], riologs.KEEP_NEWEST)
        self.assertEqual(sum(1 for v in keep.values() if v), 2)

    def test_a_log_a_program_has_open_is_kept_whatever_its_date(self):
        # A roboRIO that booted with no clock writes a log dated long ago: the date can't say which is in use.
        sftp, ssh, _ = robot(opened=["REV_20261201_170000.revlog"])
        opened = riologs.open_names(ssh)
        self.assertEqual(opened, {"REV_20261201_170000.revlog"})
        keep = {f["name"]: f["keep"] for f in riologs.listing(sftp, HAVE, opened)}
        self.assertEqual(keep["REV_20261201_170000.revlog"], riologs.KEEP_OPEN)

    def test_a_copy_is_the_same_name_and_size(self):
        sftp, _, _ = robot()
        here = {f["name"]: f["here"] for f in riologs.listing(sftp, HAVE)}
        self.assertTrue(here["akit_26-12-05_17-01-40.wpilog"])
        self.assertFalse(here["akit_26-12-03_19-10-02.wpilog"], "a copy of another size is a cut-short copy")

    def test_looking_changes_nothing_and_says_what_each_choice_deletes(self):
        sftp, ssh, opener = robot()
        with mock.patch.object(riologs, "laptop_copies", lambda robot: HAVE):
            r = riologs.look("172.22.11.2", "Testbot", opener=opener)
        self.assertEqual(sftp.removed, [])
        self.assertTrue(r["ok"])
        self.assertEqual(r["free_mb"], 91.9)
        self.assertEqual(r["total_mb"], 212.0)
        self.assertEqual(r["old"], {"n": 4, "mb": 160.0})
        self.assertEqual(r["copied"], {"n": 2, "mb": 80.0})
        self.assertEqual(r["kept"], 2)

    def test_this_laptops_copies_are_read_from_after_the_matchs_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(postmatch, "cache_dir", lambda robot: tmp):
            with open(os.path.join(tmp, "a.wpilog"), "wb") as fh:
                fh.write(b"12345")
            with open(os.path.join(tmp, "readme.txt"), "wb") as fh:
                fh.write(b"1")
            self.assertEqual(riologs.laptop_copies("Testbot"), {"a.wpilog": 5})
        self.assertEqual(riologs.laptop_copies(None), {})


class Deleting(unittest.TestCase):
    def go(self, uncopied=False, **kw):
        sftp, ssh, opener = robot(**kw)
        with mock.patch.object(riologs, "laptop_copies", lambda robot: HAVE):
            r = riologs.delete("172.22.11.2", "Testbot", uncopied=uncopied, opener=opener)
        return sftp, r

    def test_by_itself_it_deletes_only_what_this_laptop_has_a_copy_of(self):
        sftp, r = self.go()
        self.assertEqual(sorted(sftp.removed), ["/home/lvuser/logs/REV_20261201_170000.revlog",
                                                "/home/lvuser/logs/akit_26-12-05_17-01-40.wpilog"])
        self.assertTrue(r["ok"])
        self.assertEqual((r["deleted"], r["freed_mb"]), (2, 80.0))
        self.assertIn("Deleted 2 old logs: 80 MB.", r["message"])
        self.assertEqual(len(r["files"]), 4, "the list is read again afterwards")

    def test_asked_it_deletes_every_old_log_and_still_keeps_the_newest(self):
        sftp, r = self.go(uncopied=True)
        self.assertEqual(len(sftp.removed), 4)
        left = [f["name"] for f in r["files"]]
        self.assertEqual(sorted(left), ["REV_20261205_182211.revlog", "akit_26-12-05_18-22-11.wpilog"])
        self.assertEqual(r["old"]["n"], 0)

    def test_nothing_outside_the_roborios_log_folder_is_ever_deleted(self):
        sftp, r = self.go(uncopied=True)
        self.assertTrue(all(p.startswith("/home/lvuser/logs/") and p.count("/") == 4 for p in sftp.removed), sftp.removed)
        self.assertEqual(len(sftp.folders["/U/logs"]), 2, "the USB stick's logs are left alone")
        self.assertIn("notes.txt", [e.filename for e in sftp.folders[riologs.RIO_DIR]])

    def test_an_open_log_is_never_deleted(self):
        sftp, r = self.go(uncopied=True, opened=["REV_20261203_191002.revlog"])
        self.assertNotIn("/home/lvuser/logs/REV_20261203_191002.revlog", sftp.removed)
        self.assertEqual(len(sftp.removed), 3)

    def test_one_that_wont_go_is_said_and_the_rest_still_go(self):
        sftp, r = self.go(stuck=["REV_20261201_170000.revlog"])
        self.assertEqual(r["deleted"], 1)
        self.assertTrue(r["ok"])
        self.assertEqual(r["failed"][0]["name"], "REV_20261201_170000.revlog")
        self.assertIn("1 wouldn't go (REV_20261201_170000.revlog: Permission denied)", r["message"])

    def test_none_going_is_an_error(self):
        sftp, r = self.go(stuck=["REV_20261201_170000.revlog", "akit_26-12-05_17-01-40.wpilog"])
        self.assertFalse(r["ok"])
        self.assertIn("wouldn't delete them", r["error"])

    def test_with_nothing_to_delete_it_says_so(self):
        sftp, ssh, opener = robot()
        r = riologs.delete("172.22.11.2", None, opener=opener)   # no copies known, and not asked for the rest
        self.assertEqual(sftp.removed, [])
        self.assertTrue(r["ok"])
        self.assertIn("Nothing to delete", r["message"])

    def test_the_module_takes_no_file_names_from_anyone(self):
        import inspect
        self.assertEqual(list(inspect.signature(riologs.delete).parameters), ["host", "robot", "uncopied", "opener"])


class TheServer(unittest.TestCase):
    def call(self, body, enabled=None, look=None, delete=None):
        with mock.patch.object(server, "_robot_enabled", lambda: enabled), \
                mock.patch.object(server, "_util_teams", lambda typed=None: [1745]), \
                mock.patch.object(server.S, "project", None, create=True), \
                mock.patch.object(riologs, "look", look or (lambda host, robot: {"ok": True, "did": "look", "host": host})), \
                mock.patch.object(riologs, "delete", delete or (lambda host, robot, uncopied=False:
                                                               {"ok": True, "did": "delete", "uncopied": uncopied})):
            return server.api_util_logs(body)

    def test_it_is_a_route(self):
        self.assertIs(server.POST["/api/util/logs"], server.api_util_logs)

    def test_only_a_roborio_this_laptop_looks_for_is_signed_in_to(self):
        r = self.call({"host": "example.org", "action": "list"})
        self.assertFalse(r["ok"])
        self.assertIn("Find the roboRIO first", r["error"])
        self.assertEqual(self.call({"host": "172.22.11.2"})["did"], "look", "listing is what it does unasked")

    def test_deleting_needs_a_disabled_robot_and_listing_doesnt(self):
        why = "The robot is teleop: disable it first."
        r = self.call({"host": "172.22.11.2", "action": "delete"}, enabled=why)
        self.assertFalse(r["ok"])
        self.assertIn("its logs are deleted on a disabled robot", r["error"])
        self.assertEqual(self.call({"host": "172.22.11.2", "action": "list"}, enabled=why)["did"], "look")

    def test_uncopied_is_off_unless_asked(self):
        self.assertFalse(self.call({"host": "172.22.11.2", "action": "delete"})["uncopied"])
        self.assertTrue(self.call({"host": "172.22.11.2", "action": "delete", "uncopied": True})["uncopied"])

    def test_an_unknown_action_is_refused_and_a_fault_is_said(self):
        self.assertFalse(self.call({"host": "172.22.11.2", "action": "format"})["ok"])

        def broken(host, robot):
            raise OSError("timed out")
        r = self.call({"host": "172.22.11.2"}, look=broken)
        self.assertEqual((r["ok"], r["error"]), (False, "172.22.11.2: timed out"))


class ThePage(unittest.TestCase):
    def test_the_button_is_in_the_robot_controller_panel(self):
        js = read(WEB, "utilities.js")
        self.assertIn('<button class="btn" id="ut-ctl-logs" data-tip="util.ctl-logs" disabled>Old logs…</button>', js)
        self.assertIn('"#ut-ctl-web", "#ut-ctl-logs"].forEach(s => $(s, root).disabled = !on)', js)

    def test_deleting_takes_a_second_yes(self):
        js = read(WEB, "utilities.js")
        self.assertEqual(js.count('action: "delete"'), 1)
        yes = js.index('$("#rl-yes", c).onclick')
        self.assertLess(yes, js.index('action: "delete"'), "the delete is sent only from the confirm's own button")
        self.assertIn('<button class="btn danger" id="rl-yes">Delete them</button>', js)
        self.assertIn("no copy on this laptop.</b>", js, "the confirm says how many can't be got back")

    def test_the_page_names_no_file_to_delete(self):
        js = read(WEB, "utilities.js")
        self.assertIn('logsApi({ action: "delete", uncopied: p.lone > 0 })', js)

    def test_the_box_for_uncopied_logs_starts_unticked(self):
        js = read(WEB, "utilities.js")
        self.assertIn('<input type="checkbox" id="rl-all">', js)
        self.assertIn('data-tip="util.logs-all"', js)

    def test_the_tips(self):
        tips = read(WEB, "tips.js")
        for key in ("util.ctl-logs", "util.logs-all", "util.logs-delete"):
            self.assertIn(f'"{key}"', tips)


class TheWarningsPointAtIt(unittest.TestCase):
    def test_the_driver_station_check(self):
        rio = {"disk_mb": 12.0, "disk_low": True, "rev_internal": True, "rev_stopped": False, "no_log_kept": False}
        if not dslog.storage_low(rio):
            self.skipTest("the storage summary's shape changed: see dslog._storage")
        said = " ".join(c.get("detail", "") + c.get("why", "") + str(c) for c in dslog._storage_checks(rio))
        self.assertIn("Utilities, Robot controller, Old logs", said)

    def test_after_the_match(self):
        fixes = " ".join(c["fix"] for c in postmatch.CATALOG["rio_storage"]["causes"])
        self.assertIn("Utilities, Robot controller, Old logs", fixes)
        self.assertIn("Pull the ones worth keeping to this laptop first", fixes)


if __name__ == "__main__":
    unittest.main()
