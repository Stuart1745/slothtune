"""Which auto the robot will run (decision 298b, Stuart 12-10): the Checklist's "Dry-test auto" item.

Two places say it. A robot with an auto chooser publishes it as WPILib's SendableChooser does, under
/SmartDashboard/<name>/ (".type" "String Chooser", "options", "active"): the drive team picks one on
the dashboard, and "active" is the one the robot will run. A robot with no chooser runs whatever its
code builds, AutoBuilder.buildAuto("W auto") or new PathPlannerAuto("W auto"), every match.

Either way the auto has to exist: a name with no deploy/pathplanner/autos/<name>.auto file builds
nothing on the robot. Sloth Tune can't know which auto is right for this match - that is the drive
team's call - so the item shows the one the robot will run, and says when there is none or its file
is missing.
"""
import glob
import os
import re

from . import contract as C

CHOOSER_TYPE = "String Chooser"
_BUILD = re.compile(r'AutoBuilder\s*\.\s*buildAuto\s*\(\s*"([^"]+)"\s*\)|new\s+PathPlannerAuto\s*\(\s*"([^"]+)"')
_CHOOSER_IN_CODE = re.compile(r"\bbuildAutoChooser\s*\(|\bSendableChooser\s*<")
_PP_CHOOSER = re.compile(r"\bbuildAutoChooser\s*\(")   # its options are the deployed .auto files


def autos_on_disk(project):
    """The PathPlanner autos the project deploys, by name."""
    if not project or not getattr(project, "path", None):
        return []
    folder = os.path.join(project.path, "src", "main", "deploy", "pathplanner", "autos")
    return sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(folder, "*.auto")))


def from_code(project):
    """What the robot's code says: the autos it builds by name, and whether it builds a chooser."""
    java = (getattr(project, "java", None) or {}) if project else {}
    code = re.sub(r"(?m)^\s*//.*$", "", "\n".join(java.values()))
    built = []
    for m in _BUILD.finditer(code):
        name = m.group(1) or m.group(2)
        if name not in built:
            built.append(name)
    return {"built": built, "chooser": bool(_CHOOSER_IN_CODE.search(code)), "pp_chooser": bool(_PP_CHOOSER.search(code))}


def choosers(link):
    """Every chooser the robot publishes on the dashboard but Sloth Tune's own battery picker:
    ``[{"name", "options", "active"}]``."""
    if link is None:
        return []
    try:
        topics = link.inst.getTopics("/SmartDashboard/")
    except Exception:  # noqa: BLE001 - an old ntcore, or a link closing under us
        return []
    out = []
    for t in topics:
        name = t.getName()
        if not name.endswith("/.type"):
            continue
        base = name[:-len(".type")]
        if base == C.BATTERY_CHOOSER or link.get("str", name) != CHOOSER_TYPE:
            continue
        out.append({"name": base[len("/SmartDashboard/"):].rstrip("/"),
                    "options": list(link.get("str[]", base + "options")),
                    "active": link.get("str", base + "active")})
    return out


def state(project, link):
    """``{"ok", "text", "auto", "from"}`` for the Checklist's item: ok True when the robot will run
    an auto that exists, False when it will run none or one with no file, None when it can't tell."""
    on_disk = autos_on_disk(project)
    code = from_code(project)
    picks = choosers(link)
    # An auto chooser by its name, else the only chooser there is.
    pick = next((c for c in picks if "auto" in c["name"].lower()), picks[0] if len(picks) == 1 else None)

    def exists(name):
        return not on_disk or name in on_disk

    if pick:
        a = pick["active"]
        if not a:
            return {"ok": False, "auto": None, "from": "chooser",
                    "text": f"nothing picked on the \"{pick['name']}\" chooser"}
        # PathPlanner's chooser lists the deployed autos (and "None"); a hand-made chooser names commands.
        if code["pp_chooser"] and a != "None" and not exists(a):
            return {"ok": False, "auto": a, "from": "chooser",
                    "text": f"\"{a}\" is picked, but there is no {a}.auto in the deploy folder"}
        return {"ok": True, "auto": a, "from": "chooser",
                "text": f"\"{a}\" picked on the \"{pick['name']}\" chooser: is it this match's?"}
    if code["chooser"]:
        return {"ok": None, "auto": None, "from": "code",
                "text": "the code builds a chooser the robot isn't showing yet" if link else "connect to see the pick"}
    if code["built"]:
        a = code["built"][0]
        if not exists(a):
            return {"ok": False, "auto": a, "from": "code",
                    "text": f"the code runs \"{a}\", but there is no {a}.auto in the deploy folder"}
        more = f" (and builds {len(code['built']) - 1} more)" if len(code["built"]) > 1 else ""
        return {"ok": True, "auto": a, "from": "code",
                "text": f"the code always runs \"{a}\"{more}: no chooser to pick from"}
    return {"ok": False, "auto": None, "from": "code", "text": "the code has no auto"}
