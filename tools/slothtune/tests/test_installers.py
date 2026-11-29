"""The season's offline installers zip: each publisher's newest for the year, the vendor libraries
(a rewrite stays at the robots' version), resumed downloads, and a zip laid out to install offline.
No test touches the internet: a fake web answers."""

import hashlib
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

from slothtune import installers as I
from slothtune.robotrepo import ROBOTS, needs_robots

GH = I.GH


class FakeWeb:
    def __init__(self, js=None, files=None):
        self.js = js or {}
        self.files = files or {}
        self.fetched = []

    def json(self, url):
        if url not in self.js:
            raise IOError("no such address: " + url)
        return self.js[url]

    def size(self, url):
        return len(self.files[url]) if url in self.files else None

    def text(self, url):
        return self.files.get(url)

    def page(self, url):
        return self.files.get(url)

    def fetch(self, url, dest, start, on_bytes, stop):
        self.fetched.append(url)
        data = self.files[url][start:]
        with open(dest, "ab" if start else "wb") as fh:
            for i in range(0, len(data), 4):
                if stop.is_set():
                    raise I.Stopped()
                fh.write(data[i:i + 4])
                on_bytes(len(data[i:i + 4]))


def rel(tag, assets=(), pre=False, body=""):
    return {"tag_name": tag, "prerelease": pre, "draft": False, "body": body, "html_url": "https://x/" + tag,
            "assets": [{"name": n, "browser_download_url": "https://dl/" + n, "size": s} for n, s in assets]}


def page(repo):
    return f"{GH}{repo}/releases?per_page=100&page=1"


class FindingEachOne(unittest.TestCase):
    def test_the_newest_full_release_for_the_year_with_the_file(self):
        rels = [rel("v2027.0.0-alpha-8", pre=True), rel("v2026.2.1"), rel("v2026.10.0", pre=True),
                rel("v2026.1.1"), rel("v2025.3.2")]
        r, _ = I._newest(rels, "v2026.")
        self.assertEqual(r["tag_name"], "v2026.2.1")
        rels = [rel("v26.3.0"), rel("v26.1.3", [("Phoenix-Offline_v26.1.3.exe", 9)]), rel("v26.1.2", [("Phoenix-Offline_v26.1.2.exe", 9)])]
        r, a = I._newest(rels, "v26.", r"^Phoenix-Offline")
        self.assertEqual((r["tag_name"], a["name"]), ("v26.1.3", "Phoenix-Offline_v26.1.3.exe"))

    def test_wpilib_from_its_release_notes(self):
        body = ("- [Windows](https://packages.wpilib.workers.dev/installer/v2026.2.1/Win64/WPILib_Windows-2026.2.1.iso) (2.4 GB)\n"
                "- [Mac (Arm)](https://packages.wpilib.workers.dev/installer/v2026.2.1/macOSArm/WPILib_macOS-Arm64-2026.2.1.dmg)")
        iso = "https://packages.wpilib.workers.dev/installer/v2026.2.1/Win64/WPILib_Windows-2026.2.1.iso"
        web = FakeWeb({page("wpilibsuite/allwpilib"): [rel("v2027.0.0-alpha-8", pre=True), rel("v2026.2.1", body=body)]},
                      {iso: b"x" * 10})
        i = I.wpilib(web, 2026)
        self.assertEqual((i["version"], i["url"], i["file"], i["size"]), ("2026.2.1", iso, "WPILib_Windows-2026.2.1.iso", 10))

    def test_the_game_tools_newest_patch_and_where_to_go_without_one(self):
        url = I.NI.format(year=2026, yy=26, m=0, p=0)
        later = I.NI.format(year=2026, yy=26, m=1, p=0)
        self.assertEqual(I.game_tools(FakeWeb(files={url: b"iso"}), 2026)["version"], "26.0.0")
        self.assertEqual(I.game_tools(FakeWeb(files={url: b"iso", later: b"iso2"}), 2026)["version"], "26.1.0")
        with self.assertRaises(LookupError) as e:
            I.game_tools(FakeWeb(), 2026)
        self.assertIn(I.NI_PAGE, str(e.exception))

    def test_phoenix_says_when_its_newest_has_no_offline_installer(self):
        web = FakeWeb({page("CrossTheRoadElec/Phoenix-Releases"): [
            rel("v26.3.0"), rel("v26.1.3", [("Phoenix-Offline_v26.1.3.exe", 400)])]})
        i = I.phoenix(web, 2026)
        self.assertEqual(i["version"], "26.1.3")
        self.assertIn("v26.3.0 is newer", i["note"])

    def test_the_season_is_the_robots_own(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        for name, year in (("a", 2026), ("b", 2026), ("c", 2027)):
            os.makedirs(os.path.join(tmp, name, ".wpilib"))
            with open(os.path.join(tmp, name, ".wpilib", "wpilib_preferences.json"), "w") as fh:
                json.dump({"projectYear": str(year)}, fh)
        self.assertEqual(I.season([os.path.join(tmp, n) for n in "abc"]), "2026")
        self.assertIsNone(I.season([]))


class Libraries(unittest.TestCase):
    def dep(self, name, version, year=2026, url="https://pub/x.json"):
        return {"name": name, "version": version, "frcYear": str(year), "jsonUrl": url, "mavenUrls": ["https://m/"]}

    def test_newest_for_the_year_unless_a_rewrite_or_another_year(self):
        web = FakeWeb({"https://pub/y.json": self.dep("YAGSL", "2026.10.03"),
                       "https://pub/p.json": self.dep("photonlib", "v2027.0.0-alpha-2", year=2027),
                       "https://pub/r.json": self.dep("REVLib", "2026.0.6")})
        chosen, why = I.choose_library(web, "YAGSL", self.dep("YAGSL", "2026.4.1", url="https://pub/y.json"), 2026)
        self.assertEqual(chosen["version"], "2026.4.1")
        self.assertIn("rewrite", why)
        chosen, why = I.choose_library(web, "photonlib", self.dep("photonlib", "v2026.3.4", url="https://pub/p.json"), 2026)
        self.assertEqual(chosen["version"], "v2026.3.4")
        chosen, why = I.choose_library(web, "REVLib", self.dep("REVLib", "2026.0.5", url="https://pub/r.json"), 2026)
        self.assertEqual((chosen["version"], why), ("2026.0.6", ""))
        chosen, why = I.choose_library(web, "REVLib", self.dep("REVLib", "2026.0.5", url="https://gone/r.json"), 2026)
        self.assertEqual(chosen["version"], "2026.0.5", "a publisher that doesn't answer: the robots' version")

    def test_maven_files_the_library_its_robot_and_laptop_parts_and_what_its_pom_needs(self):
        m, c = "https://m/", I.CENTRAL
        pom = (b'<project xmlns="http://maven.apache.org/POM/4.0.0"><groupId>com.v</groupId><artifactId>lib-java</artifactId>'
               b'<version>1.0</version><parent><groupId>com.v</groupId><artifactId>parent</artifactId><version>1</version></parent>'
               b'<properties><dyn.v>5.0.2</dyn.v></properties><dependencies>'
               b'<dependency><groupId>org.dyn4j</groupId><artifactId>dyn4j</artifactId><version>${dyn.v}</version></dependency>'
               b'<dependency><groupId>edu.wpi.first.wpimath</groupId><artifactId>wpimath-java</artifactId><version>2026.2.1</version></dependency>'
               b'<dependency><groupId>junit</groupId><artifactId>junit</artifactId><version>4</version><scope>test</scope></dependency>'
               b'<dependency><groupId>com.v</groupId><artifactId>bom</artifactId><version>1</version></dependency>'
               b'</dependencies></project>')
        files = {
            m + "com/v/lib-java/1.0/lib-java-1.0.jar": b"jar", m + "com/v/lib-java/1.0/lib-java-1.0.pom": pom,
            m + "com/v/lib-java/1.0/lib-java-1.0.module": b"{}",
            m + "com/v/parent/1/parent-1.pom": b"<project><packaging>pom</packaging></project>",
            m + "com/v/bom/1/bom-1.pom": b"<project><packaging>pom</packaging></project>",
            c + "org/dyn4j/dyn4j/5.0.2/dyn4j-5.0.2.jar": b"d", c + "org/dyn4j/dyn4j/5.0.2/dyn4j-5.0.2.pom": b"<project/>",
            m + "com/v/drv/1.0/drv-1.0-linuxathena.zip": b"rio", m + "com/v/drv/1.0/drv-1.0-windowsx86-64.zip": b"win",
            m + "com/v/drv/1.0/drv-1.0-osxuniversal.zip": b"mac", m + "com/v/drv/1.0/drv-1.0.pom": b"<project/>",
        }
        dep = {"mavenUrls": ["https://m"], "javaDependencies": [{"groupId": "com.v", "artifactId": "lib-java", "version": "1.0"}],
               "jniDependencies": [{"groupId": "com.v", "artifactId": "drv", "version": "1.0", "isJar": False,
                                    "validPlatforms": ["linuxathena", "windowsx86-64", "osxuniversal"]},
                                   {"groupId": "com.v", "artifactId": "gone", "version": "1.0", "isJar": False,
                                    "validPlatforms": ["linuxathena"]}]}
        got, missing = I.maven_files(FakeWeb(files=files), dep)
        paths = {p for p, _, _ in got}
        self.assertEqual(paths, {
            "com/v/lib-java/1.0/lib-java-1.0.jar", "com/v/lib-java/1.0/lib-java-1.0.pom", "com/v/lib-java/1.0/lib-java-1.0.module",
            "com/v/parent/1/parent-1.pom", "com/v/bom/1/bom-1.pom",
            "org/dyn4j/dyn4j/5.0.2/dyn4j-5.0.2.jar", "org/dyn4j/dyn4j/5.0.2/dyn4j-5.0.2.pom",
            "com/v/drv/1.0/drv-1.0-linuxathena.zip", "com/v/drv/1.0/drv-1.0-windowsx86-64.zip", "com/v/drv/1.0/drv-1.0.pom"})
        # WPILib's own come with WPILib; a test-only one isn't needed; a POM-only BOM has no jar to miss.
        self.assertEqual(missing, ["com.v:gone:1.0 (its .pom)", "com.v:gone:1.0:linuxathena (zip)"])

    def test_a_version_from_dependency_management_its_own_or_its_parents(self):
        # Java-WebSocket 1.5.4 names slf4j-api with no version: <dependencyManagement> gives it.
        c = I.CENTRAL
        ws = (b'<project><groupId>org.java-websocket</groupId><artifactId>Java-WebSocket</artifactId><version>1.5.4</version>'
              b'<parent><groupId>org.x</groupId><artifactId>parent</artifactId><version>1</version></parent>'
              b'<properties><slf4j.version>2.0.6</slf4j.version></properties>'
              b'<dependencyManagement><dependencies><dependency><groupId>org.slf4j</groupId><artifactId>slf4j-api</artifactId>'
              b'<version>${slf4j.version}</version></dependency></dependencies></dependencyManagement>'
              b'<dependencies><dependency><groupId>org.slf4j</groupId><artifactId>slf4j-api</artifactId></dependency>'
              b'<dependency><groupId>org.y</groupId><artifactId>from-parent</artifactId></dependency></dependencies></project>')
        parent = (b'<project><packaging>pom</packaging><dependencyManagement><dependencies><dependency><groupId>org.y</groupId>'
                  b'<artifactId>from-parent</artifactId><version>3</version></dependency></dependencies></dependencyManagement></project>')
        files = {c + "org/java-websocket/Java-WebSocket/1.5.4/Java-WebSocket-1.5.4.pom": ws,
                 c + "org/java-websocket/Java-WebSocket/1.5.4/Java-WebSocket-1.5.4.jar": b"j",
                 c + "org/x/parent/1/parent-1.pom": parent,
                 c + "org/slf4j/slf4j-api/2.0.6/slf4j-api-2.0.6.pom": b"<project/>",
                 c + "org/slf4j/slf4j-api/2.0.6/slf4j-api-2.0.6.jar": b"s",
                 c + "org/y/from-parent/3/from-parent-3.pom": b"<project/>",
                 c + "org/y/from-parent/3/from-parent-3.jar": b"p"}
        dep = {"mavenUrls": [], "javaDependencies": [{"groupId": "org.java-websocket", "artifactId": "Java-WebSocket", "version": "1.5.4"}]}
        got, missing = I.maven_files(FakeWeb(files=files), dep)
        paths = {p for p, _, _ in got}
        self.assertIn("org/slf4j/slf4j-api/2.0.6/slf4j-api-2.0.6.jar", paths)
        self.assertIn("org/y/from-parent/3/from-parent-3.jar", paths)
        self.assertEqual(missing, [])

    def test_a_vendors_offline_package_wherever_it_nests_its_maven_files(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        p = os.path.join(tmp, "pkg.zip")
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("maven_offline/org/l/akit/1/akit-1.jar", b"a")
            z.writestr("REVLib-offline/maven/com/r/x/1/x-1.jar", b"r")
            z.writestr("vendordeps/photonlib-json-1.0.json", b"{}")
            z.writestr("readme.txt", b"hi")
        self.assertEqual(sorted(r for _, r in I._vendor_tree(p)),
                         ["maven/com/r/x/1/x-1.jar", "maven/org/l/akit/1/akit-1.jar"])

    @needs_robots
    def test_the_robots_libraries(self):
        found = I.robot_vendordeps([os.path.join(ROBOTS, n) for n in ("Black team", "Peashooter", "Examples")])
        for name in ("YAGSL", "REVLib", "PathplannerLib", "photonlib", "AdvantageKit", "CTRE-Phoenix (v6)"):
            self.assertIn(name, found)
        self.assertNotIn("WPILib-New-Commands", found, "WPILib's own comes with WPILib")


def small_catalog():
    iso, exe, pkg = b"ISO" * 20, b"EXE" * 7, io.BytesIO()
    with zipfile.ZipFile(pkg, "w") as z:
        z.writestr("maven/com/r/lib/1/lib-1.jar", b"revjar")
        z.writestr("vendordeps/REVLib-own.json", b'{"from": "the package"}')
    files = {"https://dl/tools.iso": iso, "https://dl/client.exe": exe, "https://dl/revlib.zip": pkg.getvalue(),
             "https://m/com/y/y/1/y-1.jar": b"yagsl", "https://m/com/y/y/1/y-1.pom": b"<project/>"}
    items = [{"id": "wpilib", "name": "WPILib", "folder": "2 WPILib", "what": "w", "version": "2026.2.1",
              "url": "https://dl/tools.iso", "file": "tools.iso", "size": len(iso), "page": "", "note": ""},
             {"id": "rev-client", "name": "REV Hardware Client", "folder": "3 REV Hardware Client", "what": "r",
              "version": "1.7.7", "url": "https://dl/client.exe", "file": "client.exe", "size": len(exe), "page": "", "note": "n"}]
    libs = [{"name": "REVLib", "version": "1", "why": "", "json": {"name": "REVLib", "version": "1"}, "file": "REVLib.json",
             "package": {"url": "https://dl/revlib.zip", "file": "revlib.zip", "size": len(files["https://dl/revlib.zip"]), "version": "1"},
             "maven": [], "missing": []},
            {"name": "YAGSL", "version": "1", "why": "2026.10.03 is a rewrite: the robots' version",
             "json": {"name": "YAGSL", "version": "1"}, "file": "yagsl.json", "package": None,
             "maven": [("com/y/y/1/y-1.jar", "https://m/com/y/y/1/y-1.jar", 5), ("com/y/y/1/y-1.pom", "https://m/com/y/y/1/y-1.pom", 10)],
             "missing": []}]
    size = sum(i["size"] for i in items) + libs[0]["package"]["size"] + 15
    return {"year": "2026", "items": items, "libraries": libs, "size": size, "checked": "2026-11-10T09:00:00-06:00"}, files


class TheZip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.cat, files = small_catalog()
        self.web = FakeWeb(files=files)
        self.out = os.path.join(self.tmp, "out", "FRC.zip")
        os.makedirs(os.path.dirname(self.out))
        self.cache = os.path.join(self.tmp, "cache")

    def build(self, **kw):
        return I.build(self.cat, self.out, cache=self.cache, web=self.web, **kw)

    def test_laid_out_to_install_offline(self):
        seen = []
        m = self.build(progress=lambda *a: seen.append(a[0]))
        root = "FRC-2026-Offline-Installers/"
        with zipfile.ZipFile(self.out) as z:
            names = set(z.namelist())
            libs = root + "6 Vendor libraries/"
            for n in ("README.txt", "manifest.json", "2 WPILib/tools.iso", "3 REV Hardware Client/client.exe",
                      "6 Vendor libraries/Install vendor libraries.cmd",
                      "6 Vendor libraries/wpilib-2026/maven/com/r/lib/1/lib-1.jar",
                      "6 Vendor libraries/wpilib-2026/maven/com/y/y/1/y-1.jar",
                      "6 Vendor libraries/wpilib-2026/vendordeps/REVLib.json",
                      "6 Vendor libraries/wpilib-2026/vendordeps/yagsl.json"):
                self.assertIn(root + n, names)
            self.assertNotIn(libs + "wpilib-2026/vendordeps/REVLib-own.json", names, "only the vendordep the robots' library chose")
            self.assertEqual(z.read(root + "2 WPILib/tools.iso"), b"ISO" * 20)
            self.assertEqual(z.getinfo(root + "2 WPILib/tools.iso").compress_type, zipfile.ZIP_STORED)
            readme = z.read(root + "README.txt").decode()
            cmd = z.read(libs + "Install vendor libraries.cmd").decode()
            manifest = json.loads(z.read(root + "manifest.json"))
        self.assertLess(readme.index("2 WPILib"), readme.index("3 REV Hardware Client"))
        self.assertIn("YAGSL 1: built by Sloth Tune", readme)
        self.assertIn("rewrite", readme)
        self.assertIn("%PUBLIC%\\wpilib\\2026", cmd)
        self.assertIn("robocopy", cmd)
        self.assertEqual(manifest["items"][0]["sha256"], hashlib.sha256(b"ISO" * 20).hexdigest())
        self.assertEqual(m["zip"], self.out)
        self.assertEqual(seen[-1], "done")
        self.assertFalse(os.path.exists(self.out + ".part"))

    def test_a_second_zip_downloads_nothing_again(self):
        self.build()
        n = len(self.web.fetched)
        self.build()
        self.assertEqual(len(self.web.fetched), n)

    def test_a_stopped_download_carries_on_where_it_stopped(self):
        part = os.path.join(self.cache, "tools.iso.part")
        os.makedirs(self.cache)
        with open(part, "wb") as fh:
            fh.write((b"ISO" * 20)[:25])
        self.build()
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(z.read("FRC-2026-Offline-Installers/2 WPILib/tools.iso"), b"ISO" * 20)

    def test_stop_keeps_the_downloads_and_leaves_no_half_zip(self):
        stop = threading.Event()

        def progress(stage, label, done, total):
            if stage == "download" and done > 30:
                stop.set()

        with self.assertRaises(I.Stopped):
            self.build(progress=progress, stop=stop)
        self.assertFalse(os.path.exists(self.out))
        self.assertTrue(os.path.exists(os.path.join(self.cache, "tools.iso.part")) or
                        os.path.exists(os.path.join(self.cache, "tools.iso")))

    def test_not_enough_room_says_how_much(self):
        with mock.patch.object(I.shutil, "disk_usage", return_value=mock.Mock(free=10)):
            with self.assertRaises(IOError) as e:
                self.build()
        self.assertIn("GB free", str(e.exception))
        self.assertEqual(self.web.fetched, [])

    def test_a_short_download_is_not_taken_for_the_file(self):
        self.cat["items"][0]["size"] += 5
        with self.assertRaises(IOError) as e:
            self.build()
        self.assertIn("Make the zip again", str(e.exception))
        self.assertFalse(os.path.exists(self.out))


class AWebPageIsNotAFile(unittest.TestCase):
    """ThriftyBot's Maven site redirects a file it doesn't have to its home page, with a 200: the
    first zip carried that page as Java-WebSocket's jar, and the robot code didn't build offline."""

    def answer(self, ctype, body=b"", length=None):
        import email.message

        r = mock.MagicMock()
        r.headers = email.message.Message()
        r.headers["Content-Type"] = ctype
        if length is not None:
            r.headers["Content-Length"] = str(length)
        r.read.return_value = body
        r.status = 200
        r.__enter__.return_value = r
        return r

    def test_a_web_page_is_not_there(self):
        web = I.Web()
        with mock.patch.object(I.urllib.request, "urlopen", return_value=self.answer("text/html; charset=UTF-8", b"<!doctype html>")):
            self.assertIsNone(web.size("https://docs.home.thethriftybot.com/org/json/json/1/json-1.jar"))
            self.assertIsNone(web.text("https://docs.home.thethriftybot.com/org/json/json/1/json-1.pom"))
        with mock.patch.object(I.urllib.request, "urlopen", return_value=self.answer("application/java-archive", length=78179)):
            self.assertEqual(web.size("https://x/ThriftyLib-java-2026.1.2.jar"), 78179)

    def test_a_kept_web_page_is_fetched_again(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        dest = os.path.join(tmp, "json-1.jar")
        with open(dest, "wb") as fh:
            fh.write(b"<!doctype html><html>Thrifty Bot</html>")
        web = FakeWeb(files={"https://c/json-1.jar": b"PK-real-jar"})
        I._download(web, "https://c/json-1.jar", dest, 0, lambda n: None, threading.Event())
        with open(dest, "rb") as fh:
            self.assertEqual(fh.read(), b"PK-real-jar")


class WhatCanGoWrong(unittest.TestCase):
    """The review: a missing installer leaves the rest; a resume the server ignores is uncounted;
    a whole part file (its size unknown) is the file."""

    def test_a_missing_installer_leaves_the_rest(self):
        web = FakeWeb({page("wpilibsuite/allwpilib"): [], page("REVrobotics/REV-Software-Binaries"): [],
                       page("CrossTheRoadElec/Phoenix-Releases"): [], page("mjansen4857/pathplanner"): [],
                       page("Mechanical-Advantage/AdvantageKit"): [], I.versions.PV_RELEASES: []})
        cat = I.catalog(2026, [], web)
        self.assertEqual(cat["items"], [])
        self.assertEqual({m["name"] for m in cat["missing"]},
                         {"NI FRC Game Tools", "WPILib", "REV Hardware Client 2", "REV firmware (offline, FRC)",
                          "Phoenix (CTRE)", "PathPlanner"})
        self.assertIn(I.NI_PAGE, next(m["why"] for m in cat["missing"] if m["name"] == "NI FRC Game Tools"))
        self.assertEqual(I.summary(cat)["missing"], cat["missing"])

    def test_a_resume_the_server_ignores_is_uncounted(self):
        counted = []
        r = mock.MagicMock()
        r.status = 200
        r.headers = {}
        r.headers = __import__("email.message").message.Message()
        r.headers["Content-Type"] = "application/octet-stream"
        r.read.side_effect = [b"abcdef", b""]
        r.__enter__.return_value = r
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        part = os.path.join(tmp, "f.part")
        with open(part, "wb") as fh:
            fh.write(b"abc")
        with mock.patch.object(I.urllib.request, "urlopen", return_value=r):
            I.Web().fetch("https://x/f", part, 3, counted.append, threading.Event())
        self.assertEqual(sum(counted), 6 - 3, "the 3 kept bytes were uncounted before the 6 came again")
        with open(part, "rb") as fh:
            self.assertEqual(fh.read(), b"abcdef")

    def test_a_whole_part_file_is_the_file(self):
        import urllib.error

        class Done(FakeWeb):
            def fetch(self, url, dest, start, on_bytes, stop):
                raise urllib.error.HTTPError(url, 416, "Range Not Satisfiable", {}, None)

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        dest = os.path.join(tmp, "f.bin")
        with open(dest + ".part", "wb") as fh:
            fh.write(b"whole")
        I._download(Done(), "https://x/f", dest, 0, lambda n: None, threading.Event())
        with open(dest, "rb") as fh:
            self.assertEqual(fh.read(), b"whole")


class ThePage(unittest.TestCase):
    def test_the_button_the_script_and_the_routes(self):
        from slothtune import server

        web = os.path.join(os.path.dirname(I.__file__), "web")
        with open(os.path.join(web, "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn('id="installers"', page)
        self.assertIn('<script src="installers.js" defer></script>', page)
        self.assertIn("/api/installers", server.GET)
        for p in ("check", "make", "stop", "show"):
            self.assertIn("/api/installers/" + p, server.POST)

    def test_show_opens_only_the_zip_it_made(self):
        from slothtune import server

        server.INSTALLERS["job"] = I.Job(web=FakeWeb())
        self.addCleanup(server.INSTALLERS.update, {"job": None})
        with mock.patch("subprocess.Popen") as popen:
            r = server.api_installers_show({"path": "C:\\Windows"})
        self.assertFalse(r["ok"])
        popen.assert_not_called()


# 11-28: REV Hardware Client 1 told Stuart it is no longer supported; Client 2 lives on its own site.
RHC2_PAGE_HTML = """<p>Version 1.5.0 <span>Released November 25, 2026</span></p>
<a href="rev-hardware-client.exe">Windows</a> <a href="rev-hardware-client-1.5.0.x64.msix">MSIX</a>
<a href="rev-hardware-client-1.5.0-windows-amd64.zip">zip</a>"""
RHC2_INDEX_JS = """window.RHC2_FIRMWARE_PACKS = {
  "packs" : [ {"name" : "rhc2-firmware-frc-latest.zip", "files" : 7, "sizeBytes" : 484852,
    "updated" : "2026-11-20T22:08:13.748173143Z"},
  {"name" : "rhc2-firmware-frc-all.zip", "files" : 35, "sizeBytes" : 2682148,
    "updated" : "2026-11-20T22:08:17.941878162Z"} ]
};
"""


class RevHardwareClient2(unittest.TestCase):
    def web(self, page=RHC2_PAGE_HTML, index=RHC2_INDEX_JS):
        return FakeWeb(files={I.RHC2_PAGE: page, I.RHC2_FIRMWARE + "index.js": index,
                              I.RHC2 + "rev-hardware-client-1.5.0.x64.msix": b"x" * 300})

    def test_client_2_is_its_full_offline_msix_not_the_web_installer(self):
        item = I.rev_client(self.web(), 2026)
        self.assertEqual((item["name"], item["version"]), ("REV Hardware Client 2", "1.5.0"))
        self.assertEqual(item["url"], "https://rhc2.revrobotics.com/download/rev-hardware-client-1.5.0.x64.msix")
        self.assertEqual(item["size"], 300)
        self.assertIn("26.1.5", item["note"])
        self.assertIn("27.x", item["note"])

    def test_the_frc_firmware_pack_with_every_public_version(self):
        item = I.rev_firmware(self.web(), 2026)
        self.assertEqual(item["file"], "rhc2-firmware-frc-all.zip")
        self.assertEqual(item["url"], "https://rhc2.revrobotics.com/download/firmware/rhc2-firmware-frc-all.zip")
        self.assertEqual((item["size"], item["version"]), (2682148, "2026-11-20"))
        self.assertIn("Import Pack", item["note"])

    def test_a_page_without_them_says_where_to_get_them(self):
        with self.assertRaises(LookupError) as e:
            I.rev_client(self.web(page="<html>moved</html>"), 2026)
        self.assertIn(I.RHC2_PAGE, str(e.exception))
        with self.assertRaises(LookupError):
            I.rev_firmware(self.web(index="window.RHC2_FIRMWARE_PACKS = {\"packs\": []};"), 2026)

    def test_client_1_is_never_fetched(self):
        src = open(I.__file__, encoding="utf-8").read()
        self.assertNotIn('"rhc-"', src)


if __name__ == "__main__":
    unittest.main()
