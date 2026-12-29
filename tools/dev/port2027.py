"""Decision 552: the robot library for WPILib 2027, made from the one source this repo keeps.

    py -3.12 tools/dev/port2027.py              # make it and compile it (build/port2027)
    py -3.12 tools/dev/port2027.py --test       # and run the library's own tests on 2027
    py -3.12 tools/dev/port2027.py --out DIR    # where to put it

The robots stay on 2026, and common/slothtune is what they build. This writes a second copy that builds on 2027:

1. WPILib's own renames (edu.wpi.first to org.wpilib and the rest), read from the VS Code extension its 2027
   installer puts on this laptop: each beta's list is used as it is, and none is kept here.
2. RULES below: each vendor and WPILib change the importer doesn't know. Each says how many times it applies
   and the port stops when that isn't so: a line added on the 2026 side can't slip through unported.
3. BLOCKS: a few classes too different to patch, whole, from common/slothtune-2027. Each remembers the 2026
   class it stands for, and the port stops when that one has changed since.

Some of these compile either way and only mean something else. NOT_NULL is the one that bit: a REVLib 2026 status
frame is null when the SPARK is silent; a 2027 one never is, so "!= null" would call every dead SPARK alive.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMMON = os.path.join(REPO, "common")
OWN = os.path.join(COMMON, "slothtune-2027")
WPILIB = os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "wpilib", "2027")
VENDORS = "https://raw.githubusercontent.com/wpilibsuite/vendor-json-repo/main/2027.1-1/"
# The versions this was written against. A newer one is a line here, then a run.
DEPS = ("AdvantageKit-27.0.0-beta-1.json", "REVLib-2027.0.0-beta-1.json", "ReduxLib-2027.0.0-beta-1.json",
        "StudicaLib-2027.1.1-beta-1.json")
# YAGSL and YAMS: their vendor files still say 2027_alpha7 (12-28), which GradleRIO's beta refuses outright, so no
# robot project can use YAGSL yet. Their jars alone are enough to compile against. Once a vendor file says
# "wpilibVersion", its URL goes in VENDORS' place and this can go.
YASS = "https://cdn.yassrobotics.com/"
YAGSL = ("swervelib:YAGSL-core:2026.12.18", "swervelib:YAGSL-commands2:2026.12.18", "yams:YAMS-core:2026.12.18",
         "yams:YAMS-commands2:2026.12.18")

READS = "OutputCurrent|MotorTemperature|BusVoltage|AppliedOutput|Faults|StickyFaults|Warnings|StickyWarnings"
FLAGS = r"\.((?:get(?:%s)|has(?:Active|Sticky)(?:Fault|Warning)|isFollower)\(\))(?!\.get\(\))" % READS
NOT_NULL = (r"(getPeriodicStatus\d\(\)) != null", r"\1.isValid()")
KREV = (r"ModuleType\.kRev\b", "ModuleType.REV")
CLOCK = (r"Timer::getFPGATimestamp", "Timer::getMonotonicTimestamp")

# file: [(pattern, replacement, how many)] - regular expressions, on the source after WPILib's renames.
RULES = {
    "SparkChannel": [
        (r"import com\.revrobotics\.spark\.config\.SparkBaseConfigAccessor;", "import com.revrobotics.spark.config.SparkExtendedConfig;\nimport com.revrobotics.spark.config.SparkExtendedConfigAccessor;", 1),
        (r"import com\.revrobotics\.spark\.SparkFlex;", "import com.revrobotics.spark.SparkExtended;\nimport com.revrobotics.spark.SparkFlex;", 1),
        (r"\bSparkBaseConfigAccessor\b", "SparkExtendedConfigAccessor", 6),
        (*NOT_NULL, 3),
        (FLAGS, r".\1.get()", 23),
        # No conversion factors on 2027: a SPARK counts in its motor's own turns.
        (r"      factor = a\.encoder\.getPositionConversionFactor\(\);\n", "", 1),
        (r"    putNum\(out, \"absFactor\".*\n", "", 1),
        # A SPARK MAX's hall sensor filter is the firmware's own now, with nothing to read or set.
        (r"    putNum\(out, \"uvw(?:Ms|Depth)\".*\n", "", 2),
        (r"spark\.set\(", "spark.setThrottle(", 1),
        (r"spark\.getEncoder\(\)\.getPosition\(\)", "spark.getEncoder().getPosition().get()", 1),
        (r"spark\.getAbsoluteEncoder\(\)", "((SparkExtended) spark).getAbsoluteEncoder()", 1),
        (r"\{e::getPosition, e::getVelocity\}", "{() -> e.getPosition().get(), () -> e.getVelocity().get()}", 3),
        (r"SparkBaseConfig cfg = spark instanceof", "SparkExtendedConfig cfg = spark instanceof", 1),
    ],
    "TunableSystem": [
        (r"SparkBase\.ControlType;", "SparkLowLevel.ControlType;", 1),
        (r"loop\.getMAXMotionSetpointPosition\(\) : loop\.getSetpoint\(\)", "loop.getMAXMotionSetpointPosition().get() : loop.getSetpoint().get()", 1),
        (r"    \} else \{\n      sparkGain\(spark, \"velMs\", \(\) -> all\.encoder\.getUvw(?:.*\n){4}    \}\n", "    }\n", 1),
    ],
    "SlothTune": [
        (r"import swervelib\.SwerveDrive;", "import yams.core.mechanisms.swerve.SwerveDrive;", 1),
        (*CLOCK, 2),
        (r"org\.wpilib\.util\.WPILibVersion", "org.wpilib.system.WPILibVersion", 1),
        (r"cl\.getSetpoint\(\)", "cl.getSetpoint().get()", 2),
        (r"c\.remote_id \+ \"@\" \+ c\.remote_ip \+ \":\" \+ c\.remote_port", 'c.remoteId + "@" + c.remoteIp + ":" + c.remotePort', 1),
        (r"c\.remote_id\.startsWith", "c.remoteId.startsWith", 2),
        (r'c\.remote_id \+ " " \+ c\.remote_ip', 'c.remoteId + " " + c.remoteIp', 1),
        (r"DriverStationSim\.setAutonomous\(false\);\n +DriverStationSim\.setTest\(false\);", "DriverStationSim.setRobotMode(org.wpilib.hardware.hal.RobotMode.TELEOPERATED);", 1),
    ],
    "AkLogging": [
        (r"SwerveModuleState\b", "SwerveModuleVelocity", 7),
        (*KREV, 4),
        (r"new CAN\(c\.getPDPModuleId\(\), REV_MANUFACTURER, POWER_DISTRIBUTION\)",
         "new CAN(org.wpilib.hardware.bus.CANPort.CAN_S0, c.getPDPModuleId(), REV_MANUFACTURER, POWER_DISTRIBUTION)", 1),
        (r"writePacket\(new byte\[0\], PDH_CLEAR_FAULTS_API\)", "writePacket(PDH_CLEAR_FAULTS_API, new byte[0], 0, 0)", 1),
        (r'"FieldFrame", "corner"', '"FieldFrame", "center"', 1),
        # DataLogManager's folders: a USB stick, else its own storage, which is big enough to share.
        (r'"/U/logs"', '"/u/logs"', 1),
        (r'new File\("/U"\)', 'new File("/u")', 1),
        (r'"/home/lvuser/logs"', '"/home/systemcore/logs"', 1),
        (r"RuntimeType\.kRoboRIO2\b", "RuntimeType.SYSTEMCORE", 1),
        (r"return folder == null && type == RuntimeType\.kRoboRIO;", "return false;", 1),
        (r"the roboRIO 2's SD card \(", "the SystemCore's own storage (", 1),
        (r"set AdvantageScope's roboRIO log\"", "set AdvantageScope's robot log\"", 1),
        (r"the SD card has only", "the SystemCore has only", 1),
    ],
    "DashboardAlerts": [
        (r"import org\.wpilib\.util\.Alert\.Level;\n", "", 1),
        (r"(final class DashboardAlerts \{\n)", r"""\1  /** 2026's names for the three levels: the log and the tests use them. */
  enum AlertType {
    kError(Alert.Level.HIGH),
    kWarning(Alert.Level.MEDIUM),
    kInfo(Alert.Level.LOW);

    final Alert.Level level;

    AlertType(Alert.Level level) {
      this.level = level;
    }
  }

""", 1),
        (r"(?<![\w.])Level\.(HIGH|MEDIUM|LOW)\b", lambda m: "AlertType." + {"HIGH": "kError", "MEDIUM": "kWarning", "LOW": "kInfo"}[m[1]], 27),
        (r"new Alert\(GROUP, text, type\)", "new Alert(GROUP, text, type.level)", 1),
    ],
    "LedDevice": [
        (r"new Blinkin\(spark::get, spark::set,", "new Blinkin(spark::getThrottle, spark::setThrottle,", 1),
        (*KREV, 1),
        (*CLOCK, 1),
    ],
    "ElasticNotifier": [(r"PubSubOption\.sendAll\(true\), PubSubOption\.keepDuplicates\(true\)", "PubSubOption.SEND_ALL, PubSubOption.KEEP_DUPLICATES", 1)],
    "DriveOwnership": [(r"InterruptionBehavior\.kCancelIncoming", "InterruptionBehavior.CANCEL_INCOMING", 1)],
    "Sensors": [(r"hardware\.discrete\.DutyCycleEncoder", "hardware.rotation.DutyCycleEncoder", 1)],
    "FieldLayouts": [
        (r"\.getRotation\(\)\.minus\(t\.pose\.getRotation\(\)\)\.getAngle\(\)", ".getRotation().relativeTo(t.pose.getRotation()).getAngle()", 1),
        (r"import org\.wpilib\.vision\.apriltag\.AprilTag;", "import org.wpilib.fields.FieldTag;", 1),
        (r"new AprilTagFieldLayout\(p\)|new Field\(p\)", "Field.loadFromFile(p)", 1),
        (r"\bAprilTag\b(?=>|\(| t )", "FieldTag", 3),
        (r"\b([xt])\.ID\b", r"\1.getID()", 4),
        (r"\b([xt])\.pose\b", r"\1.getPose()", 3),
        (r"new (?:AprilTagFieldLayout|Field)\(tags, official\.getFieldLength\(\), official\.getFieldWidth\(\)\)",
         "new Field(official.name, official.season, official.game, official.fieldImage, official.getFieldLength(),\n"
         "        official.getFieldWidth(), official.program, tags)", 1),
    ],
    "CanHeard": [
        (r"import org\.wpilib\.hardware\.hal\.CANStreamMessage;", "import org.wpilib.hardware.bus.CANPort;\nimport org.wpilib.hardware.hal.can.CANStreamMessage;", 1),
        (r"import java\.util\.Locale;", "import java.util.ArrayList;\nimport java.util.List;\nimport java.util.Locale;", 1),
    ],
    "RobotSignals": [(r"import org\.wpilib\.driverstation\.RobotState;", "import org.wpilib.driverstation.DriverStation;\nimport org.wpilib.driverstation.GenericHID;\nimport org.wpilib.driverstation.RobotState;\nimport org.wpilib.system.RobotController;", 1)],
    # The library's own tests.
    "AkLoggingTest": [
        (r".*RuntimeType\.kRoboRIO\).*\n", "", 4),   # nothing older than a SystemCore runs 2027
        (r"RuntimeType\.kRoboRIO2\b", "RuntimeType.SYSTEMCORE", 4),
        (r"RuntimeType\.kSimulation\b", "RuntimeType.SIMULATION", 1),
    ],
    "CommandLogTest": [(r"HAL\.initialize\(500, 0\)", "HAL.initialize()", 1)],
    "SlothTuneHarnessTest": [(r"HAL\.initialize\(500, 0\)", "HAL.initialize()", 1)],
    "SettingSlipsTest": [(r"HAL\.initialize\(500, 0\)", "HAL.initialize()", 1)],
    "SystemControlTest": [
        (r"SparkBase\.ControlType;", "SparkLowLevel.ControlType;", 1),
        (r"HAL\.initialize\(500, 0\)", "HAL.initialize()", 3),
        (r"new SparkMax\(", "new SparkMax(org.wpilib.hardware.bus.CANPort.CAN_S0, ", 3),
    ],
    "DashboardAlertsTest": [(r'assertFalse\(RobotSignals\.PerBus\.available\(\), "WPILib 2026 has no',
                             'assertTrue(RobotSignals.PerBus.available(), "WPILib 2027 has', 1)],
    "FieldLayoutsTest": [
        (r"import org\.wpilib\.vision\.apriltag\.AprilTag;", "import org.wpilib.fields.FieldTag;", 1),
        (r"\bAprilTag\b", "FieldTag", 3),
        (r"new Field\(List\.of\(tags\), length, 8\.069\)", 'new Field("test", "2026", "", null, length, 8.069, null, List.of(tags))', 1),
    ],
}

# (file, the class's first line in the 2026 source, the 2027 file, the 2026 class it stands for)
BLOCKS = [
    ("RobotSignals", "  final class Wpilib implements RobotSignals {", "RobotSignals.Wpilib.java", "c9971a4d28d3"),
    ("CanHeard", "  static final class Hal implements Source {", "CanHeard.Hal.java", "2b5ff8250043"),
]

# A 2026 file with a 2027 one of its own, whole: YAGSL was written again.
WHOLE = {"YagslDrivetrainIO": "489839af4bc5"}


# Tests of a library with no 2027 build yet: take one out once it has (PathPlannerLib, decision 564).
NOT_YET = {"CommandLogPathPlannerTest"}


class Unported(Exception):
    pass


def block(text, first):
    """Where a nested class (its comment too) starts and ends."""
    i = text.index(first)
    j = text.index("\n  }\n", i) + 5
    return text.rindex("\n\n", 0, i) + 2, j


def sha(text):
    return hashlib.sha256(re.sub(r"\s+", " ", text).encode()).hexdigest()[:12]


def extension():
    vsix = sorted(glob.glob(os.path.join(WPILIB, "vsCodeExtensions", "vscode-wpilib-*.vsix")))
    if not vsix:
        raise Unported(f"WPILib 2027 isn't installed here ({WPILIB}): its installer brings the rename list and the libraries.")
    return vsix[-1]


def renames():
    with zipfile.ZipFile(extension()) as z:
        doc = json.loads(z.read("extension/resources/java_replacements.json"))
    return [(re.compile(r["from"], re.M), re.sub(r"\$(\d)", r"\\\1", r["to"])) for d in doc for r in d["replacements"]]


def port(name, text, pairs):
    """One 2026 source file's text for 2027."""
    for f, first, new, was in BLOCKS:
        if f == name:
            i, j = block(text, first)
            if sha(text[i:j]) != was:
                raise Unported(f"{name}: its 2026 {first.split(' class ')[1].split()[0]} changed. Make the same change in "
                               f"common/slothtune-2027/java/{new}, then put {sha(text[i:j])} in BLOCKS.")
            text = text[:i] + "@@BLOCK@@" + text[j:]
    for a, b in pairs:
        text = a.sub(b, text)
    for a, b, n in RULES.get(name, ()):
        text, k = re.subn(a, b, text)
        if n is not None and k != n:
            raise Unported(f"{name}: a rule fits {k} times, not {n}: {a[:90]}")
    for f, first, new, was in BLOCKS:
        if f == name:
            with open(os.path.join(OWN, "java", new), encoding="utf-8") as fh:
                text = text.replace("@@BLOCK@@", fh.read())
    return text


def sources(top):
    return sorted(glob.glob(os.path.join(COMMON, top, "**", "*.java"), recursive=True))


def write(out, tests=False):
    """Every source file (and test) for 2027 into a robot project's src folder; how many."""
    pairs, n, bad = renames(), 0, []
    shutil.rmtree(os.path.join(out, "src"), ignore_errors=True)
    for top, to in (("slothtune/java", "main"),) + ((("slothtune/test", "test"),) if tests else ()):
        for p in sources(top):
            name = os.path.basename(p)[:-5]
            if name in NOT_YET:
                continue
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
            try:
                if name in WHOLE:
                    if sha(text) != WHOLE[name]:
                        raise Unported(f"{name}: the 2026 file changed. Make the same change in common/slothtune-2027/java/"
                                       f"{name}.java, then put {sha(text)} in WHOLE.")
                    with open(os.path.join(OWN, "java", name + ".java"), encoding="utf-8") as fh:
                        text = fh.read()
                else:
                    text = port(name, text, pairs)
            except Unported as e:
                bad.append(str(e))
                continue
            q = os.path.join(out, "src", to, "java", os.path.relpath(p, os.path.join(COMMON, top)))
            os.makedirs(os.path.dirname(q), exist_ok=True)
            with open(q, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            n += 1
    if tests:  # what only 2027 has to answer for
        own = glob.glob(os.path.join(OWN, "test", "*.java"))
        n += len(own)
        for p in own:
            shutil.copy(p, os.path.join(out, "src", "test", "java", "frc", "lib", "slothtune"))
    if bad:
        raise Unported("\n".join(bad))
    return n


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()


def project(out):
    """WPILib's own empty 2027 robot project around the sources, with the vendor libraries they use."""
    root = "extension/resources/gradle/"
    with zipfile.ZipFile(extension()) as z:
        version = z.read(root + "version.txt").decode().strip()
        for n in z.namelist():
            for part in ("shared/", "java/"):
                if n.startswith(root + part) and not n.endswith("/"):
                    q = os.path.join(out, *n[len(root + part):].split("/"))
                    os.makedirs(os.path.dirname(q), exist_ok=True)
                    b = z.read(n)
                    if n.endswith("java/build.gradle"):
                        b = b.replace(b"###GRADLERIOREPLACE###", version.encode()).replace(b"###ROBOTCLASSREPLACE###", b"frc.robot.Main")
                        b = b.replace(b"getTeamNumber()", b"getTeamOrDefault(0)")  # a copy to check: no robot is its own
                        b += ("\nrepositories {\n    maven { url = '%s' }\n}\ndependencies {\n%s}\n" % (
                            YASS, "".join(f"    implementation '{d}'\n" for d in YAGSL))).encode()
                    with open(q, "wb") as fh:
                        fh.write(b)
    deps = os.path.join(out, "vendordeps")
    os.makedirs(deps, exist_ok=True)
    shutil.copy(os.path.join(WPILIB, "vendordeps", "CommandsV2.json"), deps)
    for url in [VENDORS + d for d in DEPS]:
        q = os.path.join(deps, url.rsplit("/", 1)[1])
        if not os.path.isfile(q):
            with open(q, "wb") as fh:
                fh.write(fetch(url))
    return version


def gradle(out, *tasks):
    env = dict(os.environ, JAVA_HOME=os.path.join(WPILIB, "jdk", "25"))
    return subprocess.run([os.path.join(out, "gradlew.bat"), *tasks, "--console=plain"], cwd=out, env=env).returncode


def results(out):
    """(tests, skipped) of the last run."""
    n = [0, 0]
    for p in glob.glob(os.path.join(out, "build", "test-results", "test", "*.xml")):
        with open(p, encoding="utf-8") as fh:
            m = re.search(r'tests="(\d+)" skipped="(\d+)"', fh.read())
        n[0] += int(m[1])
        n[1] += int(m[2])
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(REPO, "build", "port2027"))
    ap.add_argument("--test", action="store_true", help="run the library's own tests on 2027 too")
    ap.add_argument("--no-build", action="store_true", help="only write the project")
    a = ap.parse_args(argv)
    try:
        n = write(a.out, tests=True)
        version = project(a.out)
    except (Unported, OSError) as e:
        print(f"[FAIL] {e}")
        return 1
    print(f"[ OK ] {n} files for WPILib {version} in {a.out}")
    if a.no_build:
        return 0
    r = gradle(a.out, "test" if a.test else "compileTestJava")
    print("[ OK ] it builds on 2027" if r == 0 else "[FAIL] see Gradle's lines above")
    if a.test and r == 0:
        tests, skipped = results(a.out)
        print(f"[ OK ] {tests - skipped} of the library's tests pass on 2027")
        if skipped:
            print(f"[WARN] {skipped} skipped: the published YAGSL wasn't built for this WPILib")
    return r


if __name__ == "__main__":
    sys.exit(main())
