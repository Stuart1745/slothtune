"""One FRC season's installers and vendor libraries in one zip, for a laptop with no internet.

What goes in, for Windows and one FRC year (a newer year's alpha never counts, as in :mod:`versions`;
a robot project on a 2027 alpha, "2027_alpha7", takes that year's alphas):

1. The Driver Station. 2026: NI's FRC Game Tools (the Driver Station, the roboRIO Imaging Tool), the
   offline ISO. 2027 (SystemCore): the FIRST Driver Station's Windows installer, from its GitHub
   releases. SystemCore's own image tool (Limelight Hardware Manager) isn't carried: the README
   says where it is.
2. WPILib (VS Code, the JDK, AdvantageScope, Elastic and the tools): the offline ISO.
3. REV Hardware Client 2 (its full offline package, the .msix; Client 1 is no longer supported) and
   REV's offline FRC firmware pack, which Client 2 imports on a laptop with no internet.
4. Phoenix (CTRE): the newest offline installer for the year. A newer Phoenix release without one
   is said in its note; its Phoenix 6 library is in the vendor libraries either way.
5. PathPlanner: the Windows installer.
6. Every vendor library the robots in this repo use, merged into one folder laid out like
   ``C:\\Users\\Public\\wpilib\\<year>`` (``maven`` and ``vendordeps``; ``2027_alpha7`` for a 2027 alpha), so installing them is one
   copy. Each is its newest for the year, except a rewrite under the same name
   (``versions.REWRITES``), which stays at the version the robots use. A library comes from the
   vendor's own offline package when that package is the same version (REVLib, AdvantageKit,
   PhotonLib); otherwise Sloth Tune builds it from the vendor's Maven files: the library, its
   robot controller's parts (roboRIO in 2026, SystemCore in 2027) and Windows parts, and what its
   POM needs.

Everything comes straight from its publisher. Downloads are kept in a cache and resume where they
stopped, so a second zip only fetches what changed. The zip carries a README (what each is, in
install order), a manifest (versions, addresses and SHA-256s) and ``Install vendor libraries.cmd``.
Nothing here changes a robot file.
"""

import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import threading
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree

from . import versions, wpiyear

UA = "slothtune-installers"
GH = "https://api.github.com/repos/"
NI = ("https://download.ni.com/support/nipkg/products/ni-f/ni-frc-{year}-game-tools/{yy}.{m}/offline/"
      "ni-frc-{year}-game-tools_{yy}.{m}.{p}_offline.iso")
NI_PAGE = "https://www.ni.com/en/support/downloads/drivers/download.frc-game-tools.html"
# REV Hardware Client 2 is published only here (REV-Software-Binaries keeps Client 1's builds). Its .exe is a
# web installer that downloads the app when it runs; the .msix is the whole app, so it is the one carried.
RHC2 = "https://rhc2.revrobotics.com/download/"
RHC2_PAGE = RHC2 + "download.html"
# Every public FRC firmware version, for Client 2's Import Pack (its index.js lists the packs).
RHC2_FIRMWARE = RHC2 + "firmware/"
RHC2_FRC_PACK = "rhc2-firmware-frc-all.zip"
CENTRAL = "https://repo1.maven.org/maven2/"
# The parts of a library a Java robot needs: the roboRIO's, and this laptop's for tests and the simulator.
# A 2027 robot's are SystemCore's instead (wpiyear.maven_platforms): this is 2026's.
PLATFORMS = ("linuxathena", "windowsx86-64")
# Libraries that come with WPILib's own offline Maven: never fetched again. 2027 renamed WPILib's group.
WPILIB_GROUPS = ("edu.wpi.first", "org.wpilib")
# The FIRST Driver Station (2027, SystemCore): its installers are published as GitHub releases.
FIRST_DS = "wpilibsuite/FirstDriverStation-Public"
# SystemCore's image tool and its images (2027): linked, not carried.
SYSTEMCORE_TOOLS = "https://github.com/wpilibsuite/SystemcoreTesting"
SYSTEMCORE_IMAGES = "https://github.com/LimelightVision/systemcore-os-public/releases"
CHUNK = 1 << 20
LIBS = "6 Vendor libraries"


class Stopped(Exception):
    """The person stopped it: what is downloaded stays in the cache."""


# ---------------------------------------------------------------------------------------- the web


def _html(r):
    """A web page where a file should be: some vendors' sites answer every address, a missing file
    too, with their home page (ThriftyBot's redirects it there), so a 200 alone proves nothing."""
    return r.headers.get_content_type() == "text/html"


class Web:
    """The few things this needs from the internet; tests pass a fake."""

    def json(self, url):
        return versions.fetch_json(url, timeout=20)

    def size(self, url):
        """The file's size in bytes, or None if it isn't there."""
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                if _html(r):
                    return None
                n = r.headers.get("Content-Length")
                return int(n) if n else 0
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return None
            raise

    def text(self, url):
        """A small file's bytes, or None if it isn't there."""
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return None if _html(r) else r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return None
            raise

    def page(self, url):
        """A web page's text (an HTML page is what is wanted here, unlike ``text``), or None."""
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return None
            raise

    def fetch(self, url, dest, start, on_bytes, stop):
        """Writes the file to ``dest``, appending from byte ``start`` (a resume)."""
        headers = {"User-Agent": UA}
        if start:
            headers["Range"] = f"bytes={start}-"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            if _html(r):
                raise IOError(f"{url} answered with a web page, not the file.")
            if start and r.status != 206:
                on_bytes(-start)  # the server ignored the range: start over, and uncount what was kept
                start = 0
            with open(dest, "ab" if start else "wb") as fh:
                while True:
                    if stop.is_set():
                        raise Stopped()
                    b = r.read(CHUNK)
                    if not b:
                        break
                    fh.write(b)
                    on_bytes(len(b))


def plain_error(e):
    """``(what went wrong, in plain words; the raw text)`` for an error while checking or downloading.

    A failed check used to show urlopen's own text (``<urlopen error [SSL: CERTIFICATE_VERIFY_FAILED]
    ...>``), which tells a student nothing. The network's usual failures each get a sentence that says
    what to do; the raw text stays as the details line. Sloth Tune's own messages are already plain:
    they come back as they are, with no details."""
    raw = str(e) or type(e).__name__
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (403, 429):
            return ("A publisher's site said too many requests from this network (GitHub allows 60 an hour"
                    " without signing in). Wait an hour, then check again.", raw)
        if e.code >= 500:
            return (f"A publisher's site is having trouble right now (it answered {e.code}). Try again later.", raw)
        return (f"A publisher's site refused a file (it answered {e.code}). Try again later.", raw)
    why = e.reason if isinstance(e, urllib.error.URLError) else e
    text = f"{raw} {why}".lower()
    errno = getattr(why, "errno", None)
    if isinstance(why, ssl.SSLCertVerificationError) or "certificate_verify_failed" in text or "certificate verify failed" in text:
        return ("This laptop could not confirm a download site is the real one (its certificate check failed)."
                " School and company networks that inspect web traffic do this: try another network, such as"
                " a phone's hotspot.", raw)
    if (isinstance(why, socket.gaierror) or "getaddrinfo failed" in text or "name or service not known" in text
            or "nodename nor servname" in text or "temporary failure in name resolution" in text):
        return ("Could not find the download sites: this laptop does not seem to be on the internet. Connect"
                " to the internet, then check again.", raw)
    if isinstance(why, (TimeoutError, socket.timeout)) or "timed out" in text:
        return ("A download site took too long to answer. The network may be slow or blocking it: try again,"
                " or try another network.", raw)
    if isinstance(why, ConnectionRefusedError) or errno in (61, 111, 10061) or "refused" in text:
        return ("A download site refused the connection. A firewall or proxy on this network may be blocking"
                " it: try another network.", raw)
    if (errno in (50, 51, 65, 100, 101, 113, 10050, 10051, 10065) or "network is unreachable" in text
            or "no route to host" in text):
        return "This laptop has no internet connection. Connect to the internet, then check again.", raw
    if (isinstance(why, (ConnectionResetError, ConnectionAbortedError)) or "reset by peer" in text
            or "forcibly closed" in text):
        return ("The connection dropped partway. Try again: what was already downloaded is kept.", raw)
    if isinstance(why, ssl.SSLError):
        return ("The secure connection to a download site failed. Try again, or try another network.", raw)
    return raw[:400], ""


# ------------------------------------------------------------------------------- finding each one


def _releases(web, repo, pages=1):
    out = []
    for page in range(1, pages + 1):
        got = web.json(f"{GH}{repo}/releases?per_page=100&page={page}") or []
        out += got
        if len(got) < 100:
            break
    return [r for r in out if not r.get("draft")]


def _newest(releases, prefix, want=None, pre=False):
    """The newest full release whose tag starts with ``prefix`` (and, with ``want``, that has an
    asset matching it), as (release, asset or None). With ``pre``, pre-releases count too: a
    robot project on a 2027 alpha takes that year's alphas."""
    best = None
    for r in releases:
        tag = r.get("tag_name") or ""
        if (r.get("prerelease") and not pre) or not tag.startswith(prefix):
            continue
        asset = None
        if want:
            asset = next((a for a in r.get("assets") or [] if re.search(want, a.get("name") or "")), None)
            if not asset:
                continue
        if best is None or versions.vkey(tag[len(prefix):]) > versions.vkey(best[0]["tag_name"][len(prefix):]):
            best = (r, asset)
    return best or (None, None)


def _asset_item(iid, name, folder, what, release, asset, version, note=""):
    return {"id": iid, "name": name, "folder": folder, "what": what, "version": version,
            "url": asset["browser_download_url"], "file": asset["name"], "size": asset.get("size") or 0,
            "page": release.get("html_url") or "", "note": note}


def game_tools(web, year):
    year = wpiyear.number(year)
    yy = year % 100
    for m in (3, 2, 1, 0):
        for p in (3, 2, 1, 0):
            url = NI.format(year=year, yy=yy, m=m, p=p)
            n = web.size(url)
            if n is not None:
                return {"id": "game-tools", "name": "NI FRC Game Tools", "folder": "1 NI FRC Game Tools",
                        "what": "The Driver Station and the roboRIO Imaging Tool (with the roboRIO image).",
                        "version": f"{yy}.{m}.{p}", "url": url, "file": url.rsplit("/", 1)[1], "size": n,
                        "page": NI_PAGE, "note": "NI's license applies: for this team's use."}
    raise LookupError(f"NI's FRC {year} Game Tools offline installer isn't at its usual address. Download it from {NI_PAGE} (Install Offline).")


def first_ds(web, year):
    """The FIRST Driver Station (2027, SystemCore): the newest Windows (x64) installer for the year."""
    n = wpiyear.number(year)
    rel, asset = _newest(_releases(web, FIRST_DS), f"v{n}.", r"^FirstDriverStation-win-x64-.*\.exe$", pre=True)
    if not rel:
        raise LookupError(f"No FIRST Driver Station {n} installer found. Get it from https://github.com/{FIRST_DS}/releases.")
    return _asset_item("first-ds", "FIRST Driver Station", "1 FIRST Driver Station",
                       "The 2027 Driver Station, for a SystemCore robot (NI's Driver Station still drives one, "
                       "without op modes or alerts).", rel, asset, rel["tag_name"].lstrip("v"),
                       "Not for FMS events yet: check with an offseason event first.")


def _year_release(rels, year):
    """WPILib's release for the year: a 2027 alpha project ("2027_alpha7") takes that alpha when it
    is there, else the year's newest pre-release; a full year its newest full release."""
    n, pre = wpiyear.number(year), wpiyear.prerelease(year)
    if pre:
        exact = next((r for r in rels if r.get("tag_name") == f"v{n}.0.0-{pre[0]}-{pre[1]}"), None)
        return exact or _newest(rels, f"v{n}.", pre=True)[0]
    return _newest(rels, f"v{n}.")[0]


def wpilib(web, year):
    rel = _year_release(_releases(web, "wpilibsuite/allwpilib"), year)
    if not rel:
        raise LookupError(f"No WPILib {wpiyear.pretty(year)} release yet.")
    # 2026's notes link .../Win64/WPILib_Windows-2026.x.iso; 2027's .../WPILib_Windows-x64-2027.x.iso.
    m = re.search(r"\((https://[^)\s]+(?:/Win64/[^)\s]+|Windows-x64-[^)\s]*)\.iso)\)", rel.get("body") or "")
    if not m:
        raise LookupError(f"WPILib {rel['tag_name']}'s notes don't link a Windows installer.")
    url = m.group(1)
    return {"id": "wpilib", "name": "WPILib", "folder": "2 WPILib",
            "what": "VS Code, the JDK, AdvantageScope, Elastic, the simulator and the tools.",
            "version": rel["tag_name"].lstrip("v"), "url": url, "file": url.rsplit("/", 1)[1],
            "size": web.size(url) or 0, "page": rel.get("html_url") or "", "note": ""}


# For 2026 robot code: SPARK firmware 27 drops the conversion factors REVLib and YAGSL 2026 set
# (revspecs.firmware_finding says the same of a robot that has it).
FIRMWARE_2026 = ("For this season's robot code keep SPARKs on 26.x (SPARK MAX 26.1.5, SPARK Flex 26.1.6): "
                 "27.x is for 2027 code and drops the conversion factors REVLib and YAGSL 2026 set.")
# For 2027 (REVLib 2027 alphas) code: the other way round.
FIRMWARE_2027 = ("For 2027 robot code (REVLib 2027) SPARKs need 27.x firmware; 26.x is for 2026 code. Keep "
                 "each robot's SPARKs on the firmware for the year its code is for.")


def firmware_note(year):
    return FIRMWARE_2027 if wpiyear.systemcore(year) else FIRMWARE_2026


def rev_client(web, year):
    """REV Hardware Client 2: the version REV's download page names and its full offline .msix."""
    page = web.page(RHC2_PAGE) or ""
    ver = re.search(r"Version\s+(\d+\.\d+\.\d+)", page)
    msix = re.search(r'href="(rev-hardware-client-[\d.]+\.x64\.msix)"', page)
    if not (ver and msix):
        raise LookupError(f"REV Hardware Client 2's download page didn't list its Windows package. Get it from {RHC2_PAGE}.")
    url = RHC2 + msix.group(1)
    return {"id": "rev-client", "name": "REV Hardware Client 2", "folder": "3 REV Hardware Client 2",
            "what": "Updates and sets up SPARK MAX, SPARK Flex, the PDH, the Servo Hub and other REV devices.",
            "version": ver.group(1), "url": url, "file": msix.group(1), "size": web.size(url) or 0,
            "page": RHC2_PAGE,
            "note": "Double-click the .msix to install (the whole app; REV's .exe is a web installer). Client 1 "
                    "is no longer supported. " + firmware_note(year)}


def rev_firmware(web, year):
    """REV's offline FRC firmware pack (every public version), as REV's firmware index lists it."""
    raw = web.text(RHC2_FIRMWARE + "index.js") or b""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    try:
        packs = json.loads(text[text.index("{"):text.rindex("}") + 1]).get("packs") or []
    except ValueError:
        packs = []
    pack = next((p for p in packs if p.get("name") == RHC2_FRC_PACK), None)
    if not pack:
        raise LookupError(f"REV's offline FRC firmware pack isn't listed. Get it from {RHC2_PAGE} (Offline firmware).")
    url = RHC2_FIRMWARE + RHC2_FRC_PACK
    return {"id": "rev-firmware", "name": "REV firmware (offline, FRC)", "folder": "3 REV Hardware Client 2",
            "what": "Every public FRC firmware version for REV's devices, for a laptop with no internet.",
            "version": str(pack.get("updated") or "")[:10], "url": url, "file": RHC2_FRC_PACK,
            "size": int(pack.get("sizeBytes") or 0) or (web.size(url) or 0), "page": RHC2_PAGE,
            "note": "In REV Hardware Client 2: Downloads, Import Pack, then pick this zip. " + firmware_note(year)}


def phoenix(web, year):
    rels = _releases(web, "CrossTheRoadElec/Phoenix-Releases")
    year = wpiyear.number(year)
    yy = year % 100
    rel, asset = _newest(rels, f"v{yy}.", r"^Phoenix-Offline.*\.exe$")
    if not rel:
        raise LookupError(f"No Phoenix {year} offline installer found.")
    newest, _ = _newest(rels, f"v{yy}.")
    note = ""
    if newest and newest["tag_name"] != rel["tag_name"]:
        note = (f"Phoenix {newest['tag_name']} is newer but ships no offline installer; its Phoenix 6 "
                "library is in the vendor libraries.")
    return _asset_item("phoenix", "Phoenix (CTRE)", "4 Phoenix (CTRE)",
                       "CTRE's Phoenix libraries and tools. Phoenix Tuner X comes from the Microsoft Store.",
                       rel, asset, rel["tag_name"].lstrip("v"), note)


def pathplanner(web, year):
    rel, asset = _newest(_releases(web, "mjansen4857/pathplanner"), f"v{wpiyear.number(year)}.", r"-Windows-.*-setup\.exe$",
                         pre=bool(wpiyear.prerelease(year)))
    if not rel:
        raise LookupError(f"No PathPlanner {wpiyear.pretty(year)} installer found.")
    return _asset_item("pathplanner", "PathPlanner", "5 PathPlanner", "Draws the autonomous paths.",
                       rel, asset, rel["tag_name"].lstrip("v"))


# ------------------------------------------------------------------------------ vendor libraries


def robot_vendordeps(projects):
    """Each vendor library the robots use, by name: (its file name, its JSON), newest version first.
    WPILib's own (no ``jsonUrl``) comes with WPILib."""
    found = {}
    for p in projects:
        for f in sorted(glob.glob(os.path.join(p, "vendordeps", "*.json"))):
            try:
                with open(f, encoding="utf-8") as fh:
                    d = json.load(fh)
            except (OSError, ValueError):
                continue
            if not d.get("jsonUrl") or not d.get("name"):
                continue
            have = found.get(d["name"])
            if not have or versions.vkey(d.get("version")) > versions.vkey(have[1].get("version")):
                found[d["name"]] = (os.path.basename(f), d)
    return found


def _rewrite(name, version):
    r = versions.REWRITES.get((name or "").lower())
    return bool(r) and versions.vkey(version) >= versions.vkey(r[0])


def choose_library(web, name, robots_json, year):
    """The version of one library to carry: its publisher's newest for ``year``, unless that is a
    different year, a pre-release or a rewrite; then the robots' own. Returns (json, why)."""
    try:
        newest = web.json(robots_json["jsonUrl"])
    except Exception:  # noqa: BLE001 - its publisher unreachable: the robots' version still builds
        return robots_json, "its publisher didn't answer: the robots' version"
    v = (newest or {}).get("version") or ""
    # A 2026 file says frcYear, a 2027 one wpilibYear ("2027_alpha7"); a 2027 alpha project takes alphas.
    if wpiyear.dep_year(newest) != str(year) or ("-" in v.lstrip("v") and not wpiyear.prerelease(year)):
        return robots_json, "the newest is for another year: the robots' version"
    if _rewrite(name, v):
        return robots_json, f"{v} is a rewrite: the robots' version"
    if versions.vkey(v) < versions.vkey(robots_json.get("version")):
        return robots_json, "the robots' version is newer"
    return newest, ""


def offline_packages(web, year, rev_releases):
    """The vendors' own offline packages, by library name: {"url", "file", "size", "version"}."""
    out = {}
    pre, year = bool(wpiyear.prerelease(year)), wpiyear.number(year)
    rel, asset = _newest(rev_releases, f"revlib-{year}.", r"^REVLib-offline-.*\.zip$", pre)
    if rel:
        out["REVLib"] = {"version": rel["tag_name"][len("revlib-"):], "url": asset["browser_download_url"],
                         "file": asset["name"], "size": asset.get("size") or 0}
    yy = int(year) % 100
    rel, asset = _newest(_releases(web, "Mechanical-Advantage/AdvantageKit"), f"v{yy}.", r"^maven_offline\.zip$", pre)
    if rel:
        out["AdvantageKit"] = {"version": rel["tag_name"].lstrip("v"), "url": asset["browser_download_url"],
                               "file": f"AdvantageKit-{rel['tag_name']}-maven_offline.zip", "size": asset.get("size") or 0}
    rel, asset = _newest(web.json(versions.PV_RELEASES) or [], f"v{year}.", r"^photonlib-.*\.zip$", pre)
    if rel:
        out["photonlib"] = {"version": rel["tag_name"], "url": asset["browser_download_url"],
                            "file": asset["name"], "size": asset.get("size") or 0}
    return out


def _gpath(group):
    return group.replace(".", "/")


def _subst(text, props):
    return re.sub(r"\$\{([^}]+)\}", lambda m: props.get(m.group(1), m.group(0)), text or "")


def _pom_info(data, inherited=None):
    """A POM's parent, its compile and runtime dependencies as (group, artifact, version), and what
    a child POM inherits from it: its properties and its managed versions. A dependency with no
    version of its own takes it from <dependencyManagement>, this POM's or a parent's
    (Java-WebSocket's slf4j-api)."""
    props, managed = (dict(inherited[0]), dict(inherited[1])) if inherited else ({}, {})
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return None, [], (props, managed)
    ns = {"m": root.tag[1:].split("}")[0]} if root.tag.startswith("{") else {}
    q = (lambda t: "m:" + t) if ns else (lambda t: t)

    def txt(el, tag):
        x = el.find(q(tag), ns)
        return (x.text or "").strip() if x is not None and x.text else ""

    pr = root.find(q("properties"), ns)
    if pr is not None:
        for p in pr:
            props[p.tag.split("}")[-1]] = (p.text or "").strip()
    parent = None
    pe = root.find(q("parent"), ns)
    if pe is not None:
        parent = (txt(pe, "groupId"), txt(pe, "artifactId"), txt(pe, "version"))
    props["project.version"] = txt(root, "version") or (parent[2] if parent else "")
    props["project.groupId"] = txt(root, "groupId") or (parent[0] if parent else "")
    dm = root.find(q("dependencyManagement") + "/" + q("dependencies"), ns)
    for d in (dm if dm is not None else []):
        g, a, v = (_subst(txt(d, k), props) for k in ("groupId", "artifactId", "version"))
        if g and a and v:
            managed[(g, a)] = v
    deps = []
    de = root.find(q("dependencies"), ns)
    for d in (de if de is not None else []):
        if txt(d, "scope") in ("test", "provided", "system") or txt(d, "optional") == "true":
            continue
        g, a = (_subst(txt(d, k), props) for k in ("groupId", "artifactId"))
        v = _subst(txt(d, "version") or managed.get((g, a), ""), props)
        if g and a and v and "${" not in g + a + v:
            deps.append((g, a, v))
    return parent, deps, (props, managed)


def maven_files(web, dep_json, platforms=PLATFORMS):
    """The Maven files one vendor library needs, found on its own repositories (then Maven
    Central): ([(path under maven/, url, size)], [what couldn't be found])."""
    repos = [u.rstrip("/") + "/" for u in dep_json.get("mavenUrls") or []]
    if CENTRAL not in repos:
        repos.append(CENTRAL)
    files, missing, packaging, inherits = [], [], {}, {}

    def find(rel):
        for r in repos:
            n = web.size(r + rel)
            if n is not None:
                return r + rel, n
        return None, None

    def pom(g, a, v, chain=0):
        """Fetches one POM, its Gradle module file, its parents and what it needs; says its
        packaging ("jar", "pom", or "" when it has none)."""
        key = (g, a, v)
        if key in packaging or chain > 8:
            return packaging.get(key, "")
        packaging[key] = ""
        base = f"{_gpath(g)}/{a}/{v}/{a}-{v}"
        url, n = find(base + ".pom")
        if not url:
            missing.append(f"{g}:{a}:{v} (its .pom)")
            return ""
        files.append((base + ".pom", url, n))
        murl, mn = find(base + ".module")
        if murl:
            files.append((base + ".module", murl, mn))
        data = web.text(url) or b""
        m = re.search(rb"<packaging>\s*([\w.-]+)\s*</packaging>", data)
        packaging[key] = m.group(1).decode() if m else "jar"
        parent = _pom_info(data)[0]
        if parent and all(parent) and not parent[0].startswith(WPILIB_GROUPS):
            pom(*parent, chain + 1)
        _, deps, inherits[key] = _pom_info(data, inherits.get(parent))
        for d in deps:
            artifact(*d, chain=chain + 1)
        return packaging[key]

    def artifact(g, a, v, ext="jar", classifier="", chain=0):
        if g.startswith(WPILIB_GROUPS):
            return
        kind = pom(g, a, v, chain)
        if not classifier and kind == "pom":
            return  # a POM-only artifact: a BOM or a parent
        base = f"{_gpath(g)}/{a}/{v}/{a}-{v}"
        rel = f"{base}-{classifier}.{ext}" if classifier else f"{base}.{ext}"
        if any(f[0] == rel for f in files):
            return
        url, n = find(rel)
        if url:
            files.append((rel, url, n))
        else:
            missing.append(f"{g}:{a}:{v}" + (f":{classifier}" if classifier else "") + f" ({ext})")

    for d in dep_json.get("javaDependencies") or []:
        artifact(d["groupId"], d["artifactId"], d["version"])
    for d in dep_json.get("jniDependencies") or []:
        valid = d.get("validPlatforms") or []
        for plat in platforms:
            if plat in valid:
                artifact(d["groupId"], d["artifactId"], d["version"], "jar" if d.get("isJar") else "zip", plat)
    seen, unique = set(), []
    for f in files:
        if f[0] not in seen:
            seen.add(f[0])
            unique.append(f)
    return unique, missing


def libraries(web, year, projects, rev_releases):
    """Each library to carry: {"name", "version", "why", "json" (the vendordep), "file" (its name in
    vendordeps), "package" (the vendor's offline package, or None), "maven" (files to fetch)}."""
    packages = offline_packages(web, year, rev_releases)

    def one(entry):
        name, (fname, robots_json) = entry
        chosen, why = choose_library(web, name, robots_json, year)
        version = chosen.get("version") or ""
        pkg = packages.get(name)
        if pkg and versions.vkey(pkg["version"]) == versions.vkey(version):
            return {"name": name, "version": version, "why": why, "json": chosen, "file": fname,
                    "package": pkg, "maven": [], "missing": []}
        files, missing = maven_files(web, chosen, wpiyear.maven_platforms(year))
        return {"name": name, "version": version, "why": why, "json": chosen, "file": fname,
                "package": None, "maven": files, "missing": missing}

    # Each library asks its own servers, one file at a time: the libraries side by side.
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(one, sorted(robot_vendordeps(projects).items(), key=lambda kv: kv[0].lower())))


def season(projects):
    """The FRC year the robots are written for (their WPILib project year, whole: "2026", or
    "2027_alpha7" for a 2027 alpha), or None."""
    years = []
    for p in projects:
        y = wpiyear.of_project(p)
        if y:
            years.append(y)
    return max(set(years), key=lambda y: (years.count(y), y)) if years else None


# ------------------------------------------------------------------------------------- the list


def catalog(year, projects, web=None):
    """Everything the zip holds for ``year``, found fresh from each publisher."""
    web = web or Web()
    rev_releases = _releases(web, "REVrobotics/REV-Software-Binaries", pages=3)
    items, missing = [], []
    # The Driver Station for the robots' year: NI's Game Tools for a roboRIO, the FIRST Driver Station
    # for a SystemCore (2027), whose image tool is only linked.
    ds = (("FIRST Driver Station", lambda: first_ds(web, year)) if wpiyear.systemcore(year)
          else ("NI FRC Game Tools", lambda: game_tools(web, year)))
    if wpiyear.systemcore(year):
        missing.append({"name": "SystemCore image tool (Limelight Hardware Manager)",
                        "why": f"Not carried: its Windows installer is linked from {SYSTEMCORE_TOOLS}. A SystemCore on "
                               f"image 12 or newer updates from its own web page with an .llupdate file from {SYSTEMCORE_IMAGES}."})
    for name, find in (ds, ("WPILib", lambda: wpilib(web, year)),
                       ("REV Hardware Client 2", lambda: rev_client(web, year)),
                       ("REV firmware (offline, FRC)", lambda: rev_firmware(web, year)),
                       ("Phoenix (CTRE)", lambda: phoenix(web, year)), ("PathPlanner", lambda: pathplanner(web, year))):
        try:
            items.append(find())
        except LookupError as e:
            missing.append({"name": name, "why": str(e)})
    libs = libraries(web, year, projects, rev_releases)
    lib_bytes = sum((l["package"] or {}).get("size", 0) for l in libs) + sum(n or 0 for l in libs for _, _, n in l["maven"])
    return {"year": str(year), "items": items, "libraries": libs, "missing": missing,
            "size": sum(i["size"] for i in items) + lib_bytes,
            "checked": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}


def summary(cat):
    """The list without the per-file detail, for the page and ``--json``."""
    return {"year": cat["year"], "size": cat["size"], "checked": cat["checked"], "missing": cat.get("missing", []),
            "items": [{k: i[k] for k in ("id", "name", "version", "size", "what", "note", "page")} for i in cat["items"]],
            "libraries": [{"name": l["name"], "version": l["version"], "why": l["why"],
                           "from": "the vendor's offline package" if l["package"] else "built from the vendor's Maven files",
                           "files": len(l["maven"]) or 1, "missing": l["missing"]} for l in cat["libraries"]]}


# ------------------------------------------------------------------------------------ the zip


def cache_dir(year):
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(root, "SlothTune", "installers", str(year))


def default_out(year, today=None):
    day = (today or datetime.date.today()).isoformat()
    return os.path.join(os.path.expanduser("~"), "Downloads", f"FRC-{year}-Offline-Installers-{day}.zip")


def _safe(name):
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _download(web, url, dest, size, on_bytes, stop):
    """``dest`` when it is complete; resumes a part-done one."""
    if os.path.isfile(dest):
        with open(dest, "rb") as fh:
            page = fh.read(64).lstrip().lower().startswith((b"<!doctype html", b"<html"))
        if page:
            os.remove(dest)  # a vendor's web page kept by an older Sloth Tune: fetch the file
    if os.path.isfile(dest) and (not size or os.path.getsize(dest) == size):
        on_bytes(os.path.getsize(dest))
        return dest
    part = dest + ".part"
    have = os.path.getsize(part) if os.path.isfile(part) else 0
    if size and have > size:
        os.remove(part)
        have = 0
    on_bytes(have)
    try:
        web.fetch(url, part, have, on_bytes, stop)
    except urllib.error.HTTPError as e:
        if not (e.code == 416 and have):
            raise
    got = os.path.getsize(part)
    if size and got != size:
        raise IOError(f"{os.path.basename(dest)}: {got} of {size} bytes arrived. Make the zip again to finish it.")
    os.replace(part, dest)
    return dest


def sha256(path, stop=None):
    side = path + ".sha256"
    stamp = f"{os.path.getsize(path)}:{int(os.path.getmtime(path))}"
    try:
        with open(side, encoding="ascii") as fh:
            s, h = fh.read().split()
        if s == stamp:
            return h
    except (OSError, ValueError):
        pass
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            if stop is not None and stop.is_set():
                raise Stopped()
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
    with open(side, "w", encoding="ascii") as fh:
        fh.write(f"{stamp} {h.hexdigest()}")
    return h.hexdigest()


def _vendor_tree(zip_path):
    """A vendor's offline package's Maven files, wherever it nests them (REVLib and PhotonLib in
    ``maven/``, AdvantageKit in ``maven_offline/``): [(name in the package, path from maven/)].
    Its own vendordep is left out: the zip carries the one the robots' library chose."""
    out = []
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if n.endswith("/"):
                continue
            parts = n.replace("\\", "/").split("/")
            for i, p in enumerate(parts[:-1]):
                if p in ("maven", "maven_offline"):
                    out.append((n, "maven/" + "/".join(parts[i + 1:])))
                    break
    return out


INSTALL_CMD = (
    "@echo off\r\n"
    "rem Copies these vendor libraries into WPILib {year}'s offline folders, so a robot project builds\r\n"
    "rem without the internet. Install WPILib {year} first. Nothing else on this laptop changes.\r\n"
    "rem WPILib's own place for them, found the way WPILib finds it.\r\n"
    "if \"%PUBLIC%\"==\"\" set PUBLIC=C:\\Users\\Public\r\n"
    "set DEST=%PUBLIC%\\wpilib\\{year}\r\n"
    "if not exist \"%DEST%\\maven\" (\r\n"
    "  echo WPILib {year} isn't installed: %DEST%\\maven is missing. Install it from 2 WPILib first.\r\n"
    "  pause\r\n"
    "  exit /b 1\r\n"
    ")\r\n"
    "robocopy \"%~dp0wpilib-{year}\" \"%DEST%\" /E /NJH /NJS /NDL /NFL\r\n"
    "if %ERRORLEVEL% GEQ 8 (\r\n"
    "  echo Copying failed: robocopy exit %ERRORLEVEL%.\r\n"
    "  pause\r\n"
    "  exit /b 1\r\n"
    ")\r\n"
    "echo Done. In VS Code: WPILib, Manage Vendor Libraries, Install new libraries (offline).\r\n"
    "pause\r\n"
)


def readme(cat, manifest):
    y = cat["year"]
    lines = [f"FRC {y} offline installers, made by Sloth Tune on {manifest['made']}",
             "", "Everything here came straight from its publisher (addresses and SHA-256s in manifest.json).",
             "Install them in this order on a Windows laptop; none needs the internet.", ""]
    how = {
        "game-tools": "Right-click the .iso, Mount, run install.exe. Leave Fast Startup alone. "
                      "Activation asks for this season's serial number, which isn't kept here.",
        "first-ds": "Run the .exe. It needs no firewall rule and no serial number.",
        "wpilib": "Right-click the .iso, Mount, run WPILibInstaller.exe, choose Everything, for all users.",
        "rev-client": "Run the .exe.",
        "phoenix": "Run the .exe; choose what applies to this team.",
        "pathplanner": "Run the .exe.",
    }
    for i in cat["items"]:
        lines += [f"{i['folder']}: {i['name']} {i['version']}", f"   {i['what']}", f"   {how.get(i['id'], '')}"]
        if i.get("note"):
            lines.append(f"   {i['note']}")
        lines.append("")
    for m in cat.get("missing", []):
        lines += [f"Not in this zip: {m['name']}", f"   {m['why']}", ""]
    lines += [f"{LIBS}: every vendor library this team's robots use",
              f"   Run 'Install vendor libraries.cmd' (after WPILib): it copies wpilib-{y} into C:\\Users\\Public\\wpilib\\{y}.",
              "   Then in VS Code: WPILib, Manage Vendor Libraries, Install new libraries (offline).", ""]
    for l in cat["libraries"]:
        src = "the vendor's offline package" if l["package"] else "built by Sloth Tune from the vendor's Maven files"
        lines.append(f"   {l['name']} {l['version']}: {src}" + (f" ({l['why']})" if l["why"] else ""))
        for m in l["missing"]:
            lines.append(f"      not found, needs the internet once: {m}")
    lines += ["", "Not here: Phoenix Tuner X (Microsoft Store), the radio's firmware (Vivid-Hosting), "
                  "and a camera's PhotonVision image."]
    return "\r\n".join(lines) + "\r\n"


def build(cat, out_path, cache=None, web=None, progress=None, stop=None):
    """Downloads everything in ``cat`` (resuming) and writes the zip at ``out_path``.

    ``progress(stage, label, done, total)`` is told as it goes; ``stop`` (a threading.Event) stops
    it, keeping the downloads. Returns the manifest."""
    web = web or Web()
    stop = stop or threading.Event()
    year = cat["year"]
    cache = cache or cache_dir(year)
    os.makedirs(cache, exist_ok=True)
    total = cat["size"]
    state = {"done": 0, "base": 0}
    tell = progress or (lambda *a: None)

    jobs = []  # (label, url, cache path, size, folder inside the zip or None, name inside the zip)
    for i in cat["items"]:
        jobs.append((f"{i['name']} {i['version']}", i["url"], os.path.join(cache, _safe(i["file"])), i["size"],
                     i["folder"], i["file"]))
    for l in cat["libraries"]:
        if l["package"]:
            p = l["package"]
            jobs.append((f"{l['name']} {l['version']}", p["url"], os.path.join(cache, "packages", _safe(p["file"])),
                         p["size"], None, None))
        for rel, url, n in l["maven"]:
            jobs.append((f"{l['name']} {l['version']}", url, os.path.join(cache, "maven", *rel.split("/")), n or 0,
                         None, None))

    free = shutil.disk_usage(os.path.dirname(os.path.abspath(out_path)) or ".").free
    need = total * 1.05 + sum(max(0, s - (os.path.getsize(p) if os.path.isfile(p) else 0)) for _, _, p, s, _, _ in jobs)
    if free < need:
        raise IOError(f"Not enough room: this needs about {need / 1e9:.1f} GB free (downloads and the zip), "
                      f"and {free / 1e9:.1f} GB is.")

    for label, url, path, size, _, _ in jobs:
        os.makedirs(os.path.dirname(path), exist_ok=True)

        def on_bytes(n, label=label):
            state["done"] += n
            tell("download", label, state["done"], total)

        _download(web, url, path, size, on_bytes, stop)

    manifest = {"made": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "year": year,
                "made_by": "Sloth Tune", "items": [], "libraries": []}
    entries = []  # (path on disk or bytes, name in the zip)
    root = f"FRC-{year}-Offline-Installers"
    for label, url, path, size, folder, name in jobs:
        if folder:
            tell("check", label, 0, 0)
            entries.append((path, f"{root}/{folder}/{name}"))
            manifest["items"].append({"name": label, "file": f"{folder}/{name}", "url": url,
                                      "bytes": os.path.getsize(path), "sha256": sha256(path, stop)})
    lib_root = f"{root}/{LIBS}/wpilib-{year}"
    for l in cat["libraries"]:
        entry = {"name": l["name"], "version": l["version"], "why": l["why"], "missing": l["missing"]}
        if l["package"]:
            p = l["package"]
            path = os.path.join(cache, "packages", _safe(p["file"]))
            entries += [((path, inner), f"{lib_root}/{rel}") for inner, rel in _vendor_tree(path)]
            entry.update(source=p["url"], sha256=sha256(path, stop))
        else:
            for rel, _, _ in l["maven"]:
                entries.append((os.path.join(cache, "maven", *rel.split("/")), f"{lib_root}/maven/{rel}"))
            entry.update(source="the vendor's Maven files", files=len(l["maven"]))
        entries.append((json.dumps(l["json"], indent=4).encode(), f"{lib_root}/vendordeps/{l['file']}"))
        manifest["libraries"].append(entry)
    entries.append((INSTALL_CMD.format(year=year).encode(), f"{root}/{LIBS}/Install vendor libraries.cmd"))
    entries.append((readme(cat, manifest).encode(), f"{root}/README.txt"))
    entries.append((json.dumps(manifest, indent=1).encode(), f"{root}/manifest.json"))

    # Later entries win: a library's own vendordep over the copy inside its vendor's package.
    final = {}
    for src, name in entries:
        final[name] = src
    zip_total = sum(_entry_size(s) for s in final.values())
    state["done"] = 0
    tmp = out_path + ".part"
    try:
        with zipfile.ZipFile(tmp, "w", allowZip64=True) as z:
            for name, src in final.items():
                _write_entry(z, name, src, stop, lambda n: (state.__setitem__("done", state["done"] + n),
                                                            tell("zip", name.rsplit("/", 1)[-1], state["done"], zip_total)))
        os.replace(tmp, out_path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    manifest["zip"] = out_path
    manifest["zip_bytes"] = os.path.getsize(out_path)
    tell("done", out_path, zip_total, zip_total)
    return manifest


STORED = (".iso", ".exe", ".zip", ".jar", ".dmg", ".gz", ".xz")


def _entry_size(src):
    if isinstance(src, bytes):
        return len(src)
    if isinstance(src, tuple):
        with zipfile.ZipFile(src[0]) as z:
            return z.getinfo(src[1]).file_size
    return os.path.getsize(src)


def _write_entry(z, name, src, stop, on_bytes):
    info = zipfile.ZipInfo(name, date_time=datetime.datetime.now().timetuple()[:6])
    info.compress_type = zipfile.ZIP_STORED if name.lower().endswith(STORED) else zipfile.ZIP_DEFLATED
    if isinstance(src, bytes):
        z.writestr(info, src)
        on_bytes(len(src))
        return
    size = _entry_size(src)
    with z.open(info, "w", force_zip64=size > 0x7FFFFFFF) as dst:
        if isinstance(src, tuple):
            with zipfile.ZipFile(src[0]) as inner, inner.open(src[1]) as fh:
                _copy(fh, dst, stop, on_bytes)
        else:
            with open(src, "rb") as fh:
                _copy(fh, dst, stop, on_bytes)


def _copy(fh, dst, stop, on_bytes):
    while True:
        if stop.is_set():
            raise Stopped()
        b = fh.read(CHUNK)
        if not b:
            return
        dst.write(b)
        on_bytes(len(b))


# ------------------------------------------------------------------- one at a time, for the page


class Job:
    """The page's one zip at a time: checking, then downloading and zipping, in a thread."""

    def __init__(self, web=None):
        self.web = web
        self.lock = threading.Lock()
        self.stop_ev = threading.Event()
        self.thread = None
        self.cat = None
        self.state = {"stage": "idle", "label": "", "done": 0, "total": 0, "message": "", "detail": "", "zip": None}

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def view(self):
        with self.lock:
            s = dict(self.state)
        s["running"] = bool(self.thread and self.thread.is_alive())
        s["catalog"] = summary(self.cat) if self.cat else None
        return s

    def start(self, year, projects, out_path=None, make=True):
        if self.thread and self.thread.is_alive():
            return False
        self.stop_ev.clear()
        self._set(stage="checking", label="", done=0, total=0, message="", detail="", zip=None)

        def work():
            try:
                if self.cat is None or self.cat["year"] != str(year) or make:
                    self.cat = catalog(year, projects, self.web)
                if not make:
                    self._set(stage="ready")
                    return
                path = out_path or default_out(year)
                build(self.cat, path, web=self.web, stop=self.stop_ev,
                      progress=lambda stage, label, done, total: self._set(stage=stage, label=label, done=done, total=total))
                self._set(stage="done", zip=path, message="")
            except Stopped:
                self._set(stage="stopped", message="Stopped. What was downloaded is kept: making it again carries on.")
            except Exception as e:  # noqa: BLE001 - a publisher down, no room, no internet: say which
                message, detail = plain_error(e)
                self._set(stage="error", message=message, detail=detail[:400])

        self.thread = threading.Thread(target=work, name="slothtune-installers", daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self.stop_ev.set()
