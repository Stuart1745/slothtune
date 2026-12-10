"""Decisions 291 and 292 (Stuart 12-09): sharing logs with the people who build Sloth Tune. Off until a
person turns it on; only the robot's data and how the tool was used; no names, no folder paths, no key;
nothing sent twice; one bad file never blocks the rest. And the upload service checks what it takes."""
import gzip
import hashlib
import importlib.util
import os
import tempfile
import time
import unittest

from slothtune import telemetry as T

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.join(HERE, "..", "..", "telemetry", "main.py")
spec = importlib.util.spec_from_file_location("slothtune_logs_service", SERVICE)
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


class Proj:
    def __init__(self, path, name="Black team"):
        self.path, self.name = path, name


def write(path, text, age_s=3600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    t = time.time() - age_s
    os.utime(path, (t, t))


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.tmp.name
        self.ux, self.runs, self.ds = os.path.join(r, "uxlog"), os.path.join(r, "runs"), os.path.join(r, "Log Files")
        self.robot = os.path.join(r, "Users", "Some Person", "Documents", "Sloth Tune", "Black team")
        write(os.path.join(self.ux, "2026-12-08.jsonl"), '{"ev":"click"}\n', 3 * 86400)
        write(os.path.join(self.ux, "server-2026-12-08.log"), "GET /api/state 200\n", 3 * 86400)
        write(os.path.join(self.runs, "20261208-120000_black-team_steer_step_all.json"), "{}", 2 * 86400)
        write(os.path.join(self.ds, "2026_12_08 17_02_11 Mon.dslog"), "x" * 100, 86400)
        write(os.path.join(self.ds, "2026_12_08 17_02_11 Mon.dsevents"), "y" * 50, 86400)
        write(os.path.join(self.robot, "src", "main", "deploy", "swerve", "modules", "frontleft.json"), "{}", 4 * 86400)
        write(os.path.join(r, "sessions", "2026-12-08.json"), '{"who": "A Person"}', 3600)
        self.patch = [(T, "UXLOG", self.ux), (T, "RUNS", self.runs), (T, "DS_DIRS", [self.ds])]
        self.old = [(m, k, getattr(m, k)) for m, k, _ in self.patch]
        for m, k, v in self.patch:
            setattr(m, k, v)
        self.proj = Proj(self.robot)

    def tearDown(self):
        for m, k, v in self.old:
            setattr(m, k, v)
        self.tmp.cleanup()

    def settings(self, on=True):
        s = T.load(os.path.join(self.tmp.name, "telemetry.json"))
        s["enabled"] = on
        return s


class WhatGoes(Folders):
    def test_off_until_a_person_turns_it_on(self):
        s = T.load(os.path.join(self.tmp.name, "none.json"))
        self.assertFalse(s["enabled"])
        self.assertRegex(s["install"], r"^[0-9a-f]{32}$")
        sent = []
        self.assertEqual(T.one_round(self.proj, send=lambda *a: sent.append(a), settings=self.settings(False), version="t"), (0, 0))
        self.assertEqual(sent, [])

    def test_every_kind_and_never_a_folder_or_a_session(self):
        items = T.sources(self.proj)
        self.assertEqual(sorted({k for k, *_ in items}), ["config", "dsevents", "dslog", "run", "serverlog", "uxlog"])
        for kind, key, name, path in items:
            self.assertNotIn("/", name)
            self.assertNotIn("\\", name)
            self.assertNotIn("Some Person", name + key, "a folder path names the Windows user")
            self.assertRegex(name, M.NAME.pattern)
        self.assertFalse(any("sessions" in p for *_, p in items), "a session record names who ran it")
        cfg = [n for k, _, n, _ in items if k == "config"]
        self.assertEqual(cfg, ["Black team__swerve__modules__frontleft.json"])

    def test_newest_first_once_and_the_service_takes_it(self):
        sent = []
        s = self.settings()

        def send(kind, name, sha, body, install, version):
            self.assertIsNone(M.check({"X-Install": install, "X-Kind": kind, "X-Name": name, "X-Sha256": sha,
                                       "X-Version": version}, body))
            self.assertEqual(hashlib.sha256(gzip.decompress(body)).hexdigest(), sha)
            sent.append(name)
        n, waiting = T.one_round(self.proj, send=send, settings=s, version="1.11")
        self.assertEqual((n, waiting), (6, 0))
        self.assertTrue(sent[0].endswith((".dslog", ".dsevents")), "the newest file goes first")
        self.assertEqual(sent[-1], "Black team__swerve__modules__frontleft.json")
        again = []
        self.assertEqual(T.one_round(self.proj, send=lambda *a: again.append(a), settings=s, version="1.11"), (0, 0))
        self.assertEqual(again, [], "nothing twice")

    def test_a_file_still_being_written_waits(self):
        write(os.path.join(self.ux, "2026-12-09.jsonl"), "{}\n", 60)
        keys = [k for _, k, *_ in T.due(T.sources(self.proj), {}, time.time())]
        self.assertNotIn("uxlog/2026-12-09.jsonl", keys)
        self.assertIn("uxlog/2026-12-08.jsonl", keys)

    def test_a_file_that_grew_goes_again_but_not_every_round(self):
        s = self.settings()
        T.one_round(self.proj, send=lambda *a: None, settings=s, version="t")
        p = os.path.join(self.ux, "2026-12-08.jsonl")
        write(p, '{"ev":"click"}\n{"ev":"more"}\n', 3 * 86400)
        now = time.time()
        self.assertEqual(T.due(T.sources(self.proj), s["sent"], now), [], "sent within the hour: waits")
        later = [k for _, k, *_ in T.due(T.sources(self.proj), s["sent"], now + T.AGAIN_S + 1)]
        self.assertEqual(later, ["uxlog/2026-12-08.jsonl"])

    def test_a_refused_file_is_skipped_for_good_not_blocking_the_rest(self):
        s, sent = self.settings(), []

        def send(kind, name, *a):
            if kind == "dslog":
                raise T.Refused("the log service answered 400: X-Name: a plain file name")
            sent.append(kind)
        n, _ = T.one_round(self.proj, send=send, settings=s, version="t")
        self.assertEqual(n, 5)
        skipped = [k for k, v in s["sent"].items() if v.get("skipped")]
        self.assertEqual(skipped, ["ds/2026_12_08 17_02_11 Mon.dslog"])

    def test_no_internet_stops_the_round_and_tries_later(self):
        s = self.settings()

        def send(*a):
            raise RuntimeError("no route")
        with self.assertRaises(RuntimeError):
            T.one_round(self.proj, send=send, settings=s, version="t")
        self.assertEqual(s["sent"], {}, "nothing counted as sent")

    def test_turned_off_mid_round_stays_off_and_stops(self):
        # 12-10: an off pressed while a round ran was saved over by the round's own copy, still "on".
        path = os.path.join(self.tmp.name, "live.json")
        old = T.SETTINGS
        T.SETTINGS = path
        try:
            T.set_enabled(True, path)
            sent = []

            def send(*a):
                sent.append(a)
                T.set_enabled(False, path)      # a person presses Turn sharing off
            T.one_round(self.proj, send=send, version="t")
            self.assertEqual(len(sent), 1, "it stops at the next file")
            s = T.load(path)
            self.assertFalse(s["enabled"], "the person's off wins")
            self.assertEqual(len(s["sent"]), 1, "and what went is remembered")
        finally:
            T.SETTINGS = old

    def test_a_round_is_capped(self):
        old = T.ROUND_BYTES
        T.ROUND_BYTES = 120
        try:
            n, waiting = T.one_round(self.proj, send=lambda *a: None, settings=self.settings(), version="t")
        finally:
            T.ROUND_BYTES = old
        self.assertEqual(n, 1)
        self.assertEqual(waiting, 5)

    def test_names_the_service_takes(self):
        for raw in ("Black team__swerve__x.json", "über/../x", "..hidden", "2026_12_08 17_02_11 Mon.dslog", "a" * 300):
            self.assertRegex(T.safe(raw), M.NAME.pattern, raw)
            self.assertNotIn("..", T.safe(raw).lstrip("f"))


class TheServiceChecksWhatItTakes(unittest.TestCase):
    def head(self, **kw):
        h = {"X-Install": "a" * 32, "X-Kind": "run", "X-Name": "r.json", "X-Sha256": "b" * 64, "X-Version": "1.11"}
        h.update(kw)
        return h

    def test_a_good_upload(self):
        self.assertIsNone(M.check(self.head(), gzip.compress(b"{}")))
        self.assertEqual(M.object_name(self.head(), "2026-12-10"), f"{'a' * 32}/run/2026-12-10/r.json.{'b' * 16}.gz")

    def test_what_it_refuses(self):
        gz = gzip.compress(b"{}")
        for kw, body in (({"X-Install": "me"}, gz), ({"X-Kind": "sessions"}, gz), ({"X-Name": "../../etc"}, gz),
                         ({"X-Name": "a/b.json"}, gz), ({"X-Sha256": "x"}, gz), ({}, b"{}"), ({}, b""),
                         ({"X-Version": "1 ; rm"}, gz)):
            self.assertIsNotNone(M.check(self.head(**kw), body), kw)
        self.assertIsNotNone(M.check(self.head(), b"\x1f\x8b" + b"0" * M.MAX_BYTES))

    def test_a_day_per_install_is_capped(self):
        used = {}
        self.assertTrue(M.allow("a" * 32, M.DAY_BYTES, "2026-12-10", used))
        self.assertFalse(M.allow("a" * 32, 1, "2026-12-10", used))
        self.assertTrue(M.allow("c" * 32, 1, "2026-12-10", used), "another install has its own")
        self.assertTrue(M.allow("a" * 32, 1, "2026-12-11", used), "a new day")

    def test_it_holds_no_key(self):
        with open(SERVICE, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("metadata.google.internal", src)
        self.assertNotRegex(src, r"(?i)private_key|BEGIN [A-Z ]*KEY|api[_-]?key\s*=")
        self.assertIn('"ifGenerationMatch": "0"', src, "never overwrites")


if __name__ == "__main__":
    unittest.main()
