"""An Elastic dashboard layout for the drive team: which battery is in, the battery, robot health.

Elastic is the dashboard the Driver Station laptop runs. This layout puts the three things the drive
team needs at the cart on one tab:

* **Battery** - the drop-down the robot asks them to pick after every swap (``BatteryPicker``);
* **Battery check** - one line with the verdict: "Battery 7: 12.84 V at rest, FRESH · next: 3", or
  "Battery 7: NOT FRESH: in a match since charged · swap for 3" (decision 340: fresh is fully charged,
  rested and not used since, which the robot keeps track of), with the grade when it isn't good
  ("practice only", "RETIRE it") from the laptop's last sent grades. (The Driver Station already shows
  the voltage now, so there is no second voltage widget.)
* **Robot Health** - the robot's alerts (``DashboardAlerts``). Red means broken now: fix it before
  queuing. Yellow happened or needs watching, and stays with its count until the code restarts.

Decision 332: the robot serves it. Each of our robots deploys a copy in its deploy folder's root
(``src/main/deploy/drive-team-layout.json``, written by :func:`write` with this file; a test fails
if a copy differs), and the Sloth Tune library starts WPILib's web server on port 5800 over the deploy
folder. On the Driver Station laptop, with the robot connected: Elastic's **File > Download From
Robot** (Ctrl+D), pick ``drive-team-layout``, mode **Overwrite** (replaces the "Drive team" tab, keeps
the others). Without a robot, File > Open Layout reads the same file from this folder.

Elastic versions (checked against the source of v2026.1.2, the last stable, and v2027.0.0-beta1,
2026-12-18): one file serves both.

* "Text Display" (``show_submit_button``) and "Alerts" (an Alert group's ``errors``, ``warnings``,
  ``infos``) are the same in both.
* "ComboBox Chooser" is 2026's name; 2027 renamed the widget "Dropdown Chooser" and keeps
  "ComboBox Chooser" as an alias, with the same ``sort_options``. Its topics differ: 2026 reads a
  String Chooser's ``options``, ``selected``, ``active``, ``default`` (what ``BatteryPicker``
  publishes); 2027 reads ``selected/tune`` and ``selected/value`` instead of ``selected`` and
  ``active``. ``BatteryPicker`` publishes both (decision 337, 12-18), so the Battery drop-down works
  in either (docs/MIGRATION_2027.md, SmartDashboard item).
* Both fetch ``http://<robot>:5800/?format=json``, list its ``.json`` files and fetch the one picked.

Decision 334 (swerve): Elastic 2027's "SwerveDrive" widget (alias "YAGSL Swerve Drive", Elastic PR
#399) reads YAMS's struct telemetry under ``/Mechanisms/<drive name>`` (``states/current``,
``states/desired``, ``rotation``, ``maxModuleVelocity``), which YAGSL publishes from its WPILib 2027
release v2026.11.24 (YAMS v2026.11.24, YAMS PR #274). Our robots run YAGSL 2026.4.1 (WPILib 2026),
which publishes the older ``SmartDashboard/swerve`` doubles instead, so the layout has no swerve
widget yet: add one pointed at ``/Mechanisms/<drive name>`` with the 2027 move.

Decision 333: a new red Robot Health line also pops up on Elastic (``ElasticNotifier`` in the
library, ElasticLib's ``/Elastic/RobotNotifications`` topic); the layout needs nothing for that.
"""

from __future__ import annotations

import json
import os

from . import contract as C

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUT_NAME = "drive-team-layout.json"
LAYOUT_FILE = os.path.join(HERE, "elastic", LAYOUT_NAME)
# Decision 332: the robots that serve it, from their deploy folder's root.
ROBOTS_SERVING = ("Peashooter", "Black team")
PORT = 5800  # SlothTune.LAYOUT_PORT; Elastic asks this port
HEALTH_GROUP = "Robot Health"  # DashboardAlerts.GROUP
PERIOD = 0.06
CHECK_W = 896  # BatteryPicker.CHECK_MAX_CHARS at 7 px each, and Elastic's margins


def _w(title, x, y, w, h, kind, **props):
    return {"title": title, "x": float(x), "y": float(y), "width": float(w), "height": float(h), "type": kind,
            "properties": dict(props, period=PERIOD)}


def layout():
    return {"version": 1.0, "grid_size": 128, "tabs": [{"name": "Drive team", "grid_layout": {"layouts": [], "containers": [
        _w("Battery: pick its number", 0, 0, 256, 128, "ComboBox Chooser", topic=C.BATTERY_CHOOSER.rstrip("/"),
           sort_options=False),
        # Seven cells: Elastic shows one line and clips the rest, and the longest line the robot sends
        # ("Battery 2025-12: 12.71 V at rest, NOT FRESH: not fully charged - RETIRE it: ... - swap for
        # 2025-10", 109 characters, decision 340) is about 730 px in its 16 px font.
        _w("Battery check", 256, 0, CHECK_W, 128, "Text Display", topic=C.BATTERY_CHECK, show_submit_button=False),
        _w("Robot Health: red = fix before queuing", 0, 128, 640, 384, "Alerts",
           topic="/SmartDashboard/" + HEALTH_GROUP),
    ]}}]}


def text():
    return json.dumps(layout(), indent=2) + "\n"


def robot_copy(robot, robots_dir=None):
    """Where a robot keeps its copy: the root of its deploy folder, which the robot serves on 5800."""
    if robots_dir is None:
        from .robotrepo import ROBOTS as robots_dir
    return os.path.join(robots_dir, robot, "src", "main", "deploy", LAYOUT_NAME)


def write(path=LAYOUT_FILE, robots=ROBOTS_SERVING):
    """Writes the layout here and into each robot's deploy folder; returns the paths written."""
    out = []
    for p in [path] + [robot_copy(r) for r in robots]:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text())
        out.append(p)
    return out
