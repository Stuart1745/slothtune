"""The Utilities tab: team numbers, the robot controller, the radio, and the WPILib tools.

* **Do the team numbers match?** (:func:`team_numbers`) The robot code (VS Code's WPILib: Set Team
  Number writes ``.wpilib/wpilib_preferences.json``), the Driver Station, the robot controller's
  name, the radio, and the network this laptop is on. They must all be the one number: the team
  number IS the address (team 1745 is 10.17.45.x), so one wrong number and the Driver Station,
  the code deploy or the dashboards look in the wrong place.
* **The roboRIO**, as WPILib's roboRIO Team Number Setter does it (allwpilib v2026.1.1,
  roborioteamnumbersetter/src/main/native/cpp/DeploySession.cpp): SSH as ``admin`` with a blank
  password, then ``nirtcfg`` writes the host name ``roboRIO-<team>-FRC``, which takes effect at the
  next reboot. The same file's blink, reboot, web-server and status commands are here word for word.
  The tool finds roboRIOs by their mDNS service ``_ni._tcp``; this asks USB (172.22.11.2) and each
  known team's names and addresses instead, which is where an unnamed roboRIO is reached anyway
  (WPILib: "Connect to the roboRIO over USB ... when the team number hasn't been set").
* **SystemCore** (2027): WPILib hasn't published how its team number is set, so this only says so.
* **The radio** (Vivid-Hosting VH-109), as its own page does: the radio runs Team 254's
  frc-radio-api (github.com/patfair/frc-radio-api). ``GET /status``; ``POST /configuration`` with
  ``{"mode", "teamNumber", "ssidSuffix", "wpaKey6", "wpaKey24"}``; ``POST /firmware`` with the
  file and its SHA-256 as multipart form fields ``file`` and ``checksum``. It answers at
  192.168.69.1 from its DS port, at radio.local, and at 10.TE.AM.1 on the robot's network.
  Wi-Fi keys and the radio's password are only ever passed through: never written down or logged.
* **The WPILib tools** (and the roboRIO Imaging Tool, VS Code, the Driver Station): launched from
  where their installers put them.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import uuid
import urllib.error
import urllib.request

from . import wpiyear

# ---------------------------------------------------------------------------- the WPILib tools

# Each tool by its installed program; "folder" is the WPILib year's folder.
_TOOLS = [
    ("AdvantageScope", "tools/AdvantageScope.exe", "Logs and live data: graphs, the field, the 3D robot."),
    ("Elastic", "tools/Elastic.exe", "The drive team's dashboard."),
    ("Glass", "tools/glass.exe", "NetworkTables, plots, the field and mechanisms, live."),
    ("OutlineViewer", "tools/outlineviewer.exe", "Every NetworkTables topic, as a tree."),
    ("Data Log Tool", "tools/datalogtool.exe", "Download .wpilog files from the robot, or turn them into CSV."),
    ("SysId", "tools/sysid.exe", "WPILib's system identification: feedforward from a test log."),
    ("WPIcal", "tools/wpical.exe", "Field calibration: measures where the AprilTags really are."),
    ("roboRIO Team Number Setter", "tools/roborioteamnumbersetter.exe", "WPILib's own: the roboRIO's team number."),
    ("PathWeaver", "tools/PathWeaver.exe", "WPILib's older path planner."),
    ("Shuffleboard", "tools/Shuffleboard.exe", "The older dashboard (gone from WPILib in 2027)."),
    ("SmartDashboard", "tools/SmartDashboard.exe", "The oldest dashboard."),
    ("RobotBuilder", "tools/RobotBuilder.exe", "Writes a robot program's skeleton."),
    ("WPILib VS Code", "vscode/Code.exe", "The robot code editor: WPILib: Set Team Number lives in its command list."),
]

# Not WPILib's, but where a team fixes what WPILib's tools find.
_OTHER = [
    ("roboRIO Imaging Tool", ["C:/Program Files (x86)/National Instruments/LabVIEW */project/roboRIO Tool/roboRIO_ImagingTool.exe"],
     "NI's: puts a fresh image on a roboRIO 1, and sets its team number."),
    ("FRC Driver Station", ["C:/Program Files (x86)/FRC Driver Station/DriverStation.exe"],
     "NI's Driver Station: the team number is on its Setup tab (the gear)."),
    ("Driver Station Log Viewer", ["C:/Program Files (x86)/FRC Driver Station/DS_LogFileViewer.exe"],
     "The Driver Station's own logs: brownouts, lost packets, CPU."),
    ("REV Hardware Client", [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "*REV Hardware Client*", "*.exe"),
                             "C:/Program Files/REV Robotics/*/*.exe"],
     "SPARK and PDH firmware, IDs and settings."),
]


def installed_years(public=None):
    """The WPILib years installed on this laptop, newest first ("2026", "2027_alpha7")."""
    root = os.path.dirname(wpiyear.install_dir("2026", public=public))
    try:
        names = [n for n in os.listdir(root) if re.match(r"^20\d\d", n)]
    except OSError:
        return []
    return sorted(names, reverse=True)


def tools(year=None, public=None):
    """Every tool found: ``[{"name", "what", "path"}]``, WPILib's for ``year`` (else the newest) first."""
    years = installed_years(public)
    year = str(year) if year and str(year) in years else (years[0] if years else None)
    out = []
    if year:
        base = wpiyear.install_dir(year, public=public)
        for name, rel, what in _TOOLS:
            p = os.path.join(base, *rel.split("/"))
            if os.path.isfile(p):
                out.append({"name": name, "what": what, "path": p, "year": year})
    for name, pats, what in _OTHER:
        found = sorted(f for pat in pats if pat for f in glob.glob(pat))
        if found:
            out.append({"name": name, "what": what, "path": found[-1], "year": None})
    return out


def launch(name, year=None, public=None, start=None):
    """Starts the named tool. Only a tool :func:`tools` found can be started: never a path from the page."""
    hit = next((t for t in tools(year, public) if t["name"] == name), None)
    if not hit:
        return {"ok": False, "error": f"{name} isn't installed on this laptop."}
    try:
        if start:
            start(hit["path"])
        elif sys.platform == "win32":
            os.startfile(hit["path"])  # noqa: S606 - a program the WPILib or NI installer put there
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", hit["path"]])
    except OSError as e:
        return {"ok": False, "error": f"{name} didn't start: {e}"}
    return {"ok": True, "message": f"Started {name}."}


# ---------------------------------------------------------------------------- team numbers

TEAM_MAX = 25599   # the highest an address can hold: 10.255.99.x


def valid_team(team):
    try:
        t = int(str(team).strip())
    except (TypeError, ValueError):
        return None
    return t if 0 < t <= TEAM_MAX else None


def address(team, last):
    """10.TE.AM.<last>: 1745 is 10.17.45.x, 254 is 10.2.54.x, 25599 is 10.255.99.x."""
    return f"10.{team // 100}.{team % 100}.{last}"


def team_of_host(name):
    """A roboRIO's host name to its team: roboRIO-1745-FRC is 1745; None when it holds none."""
    m = re.match(r"(?i)^roborio-(\d+)-frc", str(name or "").strip())
    return int(m.group(1)) if m else None


def team_numbers(project_team=None, ds=None, network=None, controller=None, radio=None, typed=None):
    """Each place the team number is set, what it says, and whether they all agree.

    ``[{"where", "team", "how"}]`` plus the number most of them say and the rows that differ."""
    rows = [
        {"id": "code", "where": "Robot code (VS Code)", "team": project_team,
         "how": "VS Code: Ctrl+Shift+P, WPILib: Set Team Number. It is saved in .wpilib/wpilib_preferences.json, "
                "and deploys go to that team's robot."},
        {"id": "ds", "where": "Driver Station", "team": ds,
         "how": "NI Driver Station: the Setup tab (the gear), Team Number. 2027's FIRST Driver Station: Settings."},
        {"id": "controller", "where": "Robot controller", "team": controller,
         "how": "Its name, roboRIO-TEAM-FRC: set it below (or with the roboRIO Imaging Tool), then reboot it."},
        {"id": "radio", "where": "Radio", "team": radio,
         "how": "Program it below (or at http://192.168.69.1 from its DS port). At events the kiosk programs it."},
        {"id": "network", "where": "This laptop's network", "team": network,
         "how": "Set by the radio it is plugged into: 10.TE.AM.x. A different number means a different robot's radio."},
    ]
    if typed:
        rows.insert(0, {"id": "typed", "where": "Sloth Tune's Team box", "team": typed,
                        "how": "The number typed at the top: Connect looks there first."})
    seen = [r["team"] for r in rows if r["team"]]
    want = max(set(seen), key=seen.count) if seen else None
    for r in rows:
        r["ok"] = None if not r["team"] or not want else r["team"] == want
    return {"rows": rows, "team": want, "match": bool(seen) and all(r["ok"] in (None, True) for r in rows),
            "differ": [r["where"] for r in rows if r["ok"] is False]}


# ---------------------------------------------------------------------------- the roboRIO (WPILib's setter)

USB = "172.22.11.2"
_NIRTCFG = "/usr/local/natinst/bin/nirtcfg"
# DeploySession.cpp, word for word.
CMD_SET_TEAM = _NIRTCFG + " --file=/etc/natinst/share/ni-rt.ini --set section=systemsettings,token=host_name,value=roboRIO-{team}-FRC ; sync"
CMD_REBOOT = "sync ; shutdown -r now"
CMD_BLINK = ("for i in 1 2 3 4 5  ;  do ` echo 255 > /sys/class/leds/nilrt:wifi:primary/brightness; sleep 0.5; "
             "echo 0 > /sys/class/leds/nilrt:wifi:primary/brightness; sleep 0.5 ` ; done")
CMD_WEB_OFF = ['/bin/bash -c "/etc/init.d/systemWebServer stop"', '/bin/bash -c "update-rc.d -f systemWebServer remove"',
               '/bin/bash -c "sync"']
CMD_WEB_ON = ['/bin/bash -c "update-rc.d -f systemWebServer defaults"', '/bin/bash -c "/etc/init.d/systemWebServer start"',
              '/bin/bash -c "sync"']
CMD_WEB_STATUS = "start-stop-daemon --status -x /usr/local/natinst/share/NIWebServer/SystemWebServer"
CMD_SERIAL = "/sbin/fw_printenv -n serial#"
CMD_IMAGE = (_NIRTCFG + " --file /etc/natinst/share/scs_imagemetadata.ini --get "
             "section=ImageMetadata,token=IMAGEVERSION,value=UNKNOWN")
# Reading the name back: the same file and key the setter writes.
CMD_GET_NAME = _NIRTCFG + " --file=/etc/natinst/share/ni-rt.ini --get section=systemsettings,token=host_name,value="


class Ssh:
    """One SSH session to a roboRIO as ``admin`` with its blank password (paramiko), as the setter does.
    ``user="lvuser"`` (also a blank password) is how AdvantageScope downloads logs (decision 310).
    A SystemCore has its own account, and a password (robotcontroller.sign_in)."""

    def __init__(self, host, timeout=4.0, user="admin", password=""):
        import paramiko

        self.client = paramiko.SSHClient()
        # A roboRIO's host key changes with every image: there is nothing to pin it to.
        self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())  # noqa: S507
        try:
            self.client.connect(host, port=22, username=user, password=password, timeout=timeout, banner_timeout=timeout,
                                auth_timeout=timeout, allow_agent=False, look_for_keys=False)
        except paramiko.ssh_exception.SSHException:
            # Some images take "none" for a blank password rather than an empty one.
            t = self.client.get_transport()
            if password or t is None or not t.is_active():
                self.close()
                raise
            try:
                t.auth_none(user)
            except paramiko.ssh_exception.SSHException:
                self.close()
                raise

    def run(self, cmd, timeout=20.0):
        """``(exit status, output)``."""
        _, out, err = self.client.exec_command(cmd, timeout=timeout)
        text = out.read().decode("utf-8", "replace")
        code = out.channel.recv_exit_status()
        return code, (text or err.read().decode("utf-8", "replace")).strip()

    def close(self):
        try:
            self.client.close()
        except Exception:  # noqa: BLE001 - closing never raises
            pass


def _port_open(host, port, timeout):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def controller_hosts(teams):
    """Where a roboRIO may answer: USB first, then each team's name and address."""
    out = [USB]
    for t in teams or ():
        if valid_team(t):
            out += [f"roboRIO-{int(t)}-FRC.local", address(int(t), 2)]
    return list(dict.fromkeys(out))


def find_controller(teams, timeout=0.8, probe=_port_open):
    """The first of a roboRIO's addresses answering SSH, or None."""
    return first_answering(controller_hosts(teams), timeout, probe)


def first_answering(hosts, timeout=0.8, probe=_port_open):
    from concurrent.futures import ThreadPoolExecutor

    if not hosts:
        return None
    with ThreadPoolExecutor(max_workers=len(hosts)) as pool:
        answers = list(pool.map(lambda h: probe(h, 22, timeout), hosts))
    return next((h for h, ok in zip(hosts, answers) if ok), None)


def controller_status(host, ssh=Ssh):
    """What the setter shows: the name (and the team in it), serial number, image, and web server."""
    s = ssh(host)
    try:
        _, name = s.run(CMD_GET_NAME)
        web, _ = s.run(CMD_WEB_STATUS)
        _, serial = s.run(CMD_SERIAL)
        code, image = s.run(CMD_IMAGE)
    finally:
        s.close()
    return {"ok": True, "host": host, "name": name, "team": team_of_host(name), "serial": serial,
            "image": image if code == 0 else "", "web_server": web == 0}


def controller_action(host, action, team=None, ssh=Ssh):
    """``team`` (set it; it takes effect at the next reboot), ``reboot``, ``blink``, ``web_on``, ``web_off``."""
    if action == "team":
        t = valid_team(team)
        if not t:
            return {"ok": False, "error": f"A team number is 1 to {TEAM_MAX}."}
        cmds, said = [CMD_SET_TEAM.format(team=t)], (f"Set to team {t} (roboRIO-{t}-FRC). Reboot it for the new "
                                                    f"number to take effect: then it answers at {address(t, 2)}.")
    elif action == "reboot":
        cmds, said = [CMD_REBOOT], "Rebooting: about a minute until the robot code runs again."
    elif action == "blink":
        cmds, said = [CMD_BLINK], "Its Radio light blinks five times: that's the one."
    elif action == "web_off":
        cmds, said = CMD_WEB_OFF, "Web server off: more memory for the robot code. The Imaging Tool can't reach it until it is on again."
    elif action == "web_on":
        cmds, said = CMD_WEB_ON, "Web server on: the Imaging Tool can reach it again."
    else:
        return {"ok": False, "error": f"Unknown action {action!r}."}
    s = ssh(host)
    try:
        for c in cmds:
            code, out = s.run(c, timeout=30.0)
            if code not in (0, -1) and action != "reboot":
                return {"ok": False, "error": f"The roboRIO said: {out or 'exit ' + str(code)}"}
    finally:
        s.close()
    return {"ok": True, "message": said}


# ---------------------------------------------------------------------------- the radio (frc-radio-api)

RADIO_DS_PORT = "192.168.69.1"
MODES = ("TEAM_ROBOT_RADIO", "TEAM_ACCESS_POINT")
_ALNUM = re.compile(r"^[A-Za-z0-9]*$")


def radio_hosts(teams):
    """Where the radio may answer: its DS port's fixed address, its mDNS name, then each team's .1 (and .4
    for one set up as an access point)."""
    out = [RADIO_DS_PORT, "radio.local"]
    for t in teams or ():
        if valid_team(t):
            out += [address(int(t), 1), address(int(t), 4)]
    return list(dict.fromkeys(out))


def _http(method, url, body=None, headers=None, timeout=4.0, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with opener(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def _auth(password):
    return {"Authorization": f"Bearer {password}"} if password else {}


def radio_status(host, password="", http=_http):
    """The radio's own status: mode, team, SSID suffix, channel, both bands, its firmware version."""
    try:
        code, text = http("GET", f"http://{host}/status", headers=_auth(password), timeout=2.5)
    except (OSError, ValueError) as e:
        return {"ok": False, "host": host, "error": f"No radio at {host} ({e})."}
    if code == 401:
        return {"ok": False, "host": host, "locked": True,
                "error": "This radio has a password: type it in (it is never saved)."}
    if code != 200:
        return {"ok": False, "host": host, "error": f"{host} answered {code}: {text[:160]}"}
    try:
        d = json.loads(text)
    except ValueError:
        return {"ok": False, "host": host, "error": f"{host} answered, but not as a VH-109 radio."}
    return {"ok": True, "host": host, "mode": d.get("mode"), "team": d.get("teamNumber"),
            "ssid_suffix": d.get("ssidSuffix") or "", "channel": d.get("channel"), "status": d.get("status"),
            "version": d.get("version"), "net6": d.get("networkStatus6"), "net24": d.get("networkStatus24")}


def find_radio(teams, password="", http=_http):
    for h in radio_hosts(teams):
        s = radio_status(h, password, http)
        if s["ok"] or s.get("locked"):
            return s
    return {"ok": False, "error": "No radio answered. Plug this laptop into the radio's DS port (192.168.69.1; "
                                  "give the laptop 192.168.69.2 if it doesn't get an address), or join its Wi-Fi."}


def ssids(team, suffix=""):
    """What the radio broadcasts: the 6 GHz name and the 2.4 GHz name (frc-radio-api's own rules)."""
    s = f"-{suffix}" if suffix else ""
    return f"{team}{s}", f"FRC-{team}{s}"


def check_radio_config(team, mode, suffix, key6, key24):
    """Why the radio would refuse these (its own rules, configuration_request_robot.go), or None."""
    t = valid_team(team)
    if not t or t > 25499:
        return "The radio takes team numbers 1 to 25499."
    if mode not in MODES:
        return "Pick robot radio (on the robot) or access point."
    if len(suffix or "") > 8 or not _ALNUM.match(suffix or ""):
        return "The name's ending is up to 8 letters and digits, no spaces or dashes."
    for label, k in (("6 GHz", key6), ("2.4 GHz", key24)):
        if not (8 <= len(k or "") <= 16) or not _ALNUM.match(k or ""):
            return f"The {label} Wi-Fi password is 8 to 16 letters and digits (no spaces, dashes or symbols)."
    return None


def radio_configure(host, team, mode, suffix, key6, key24, password="", http=_http):
    """Programs the radio. The keys go to the radio and nowhere else."""
    why = check_radio_config(team, mode, suffix, key6, key24)
    if why:
        return {"ok": False, "error": why}
    body = json.dumps({"mode": mode, "channel": 0, "teamNumber": int(team), "ssidSuffix": suffix or "",
                       "wpaKey6": key6, "wpaKey24": key24}).encode()
    try:
        code, text = http("POST", f"http://{host}/configuration", body,
                          dict(_auth(password), **{"Content-Type": "application/json"}), timeout=8.0)
    except (OSError, ValueError) as e:
        return {"ok": False, "error": f"The radio at {host} didn't answer ({e})."}
    if code != 202:
        return {"ok": False, "error": f"The radio refused it: {text.strip()[:240]}"}
    six, two = ssids(int(team), suffix)
    return {"ok": True, "message": f"The radio took it and is applying it (about a minute). It will broadcast {six} "
                                   f"(6 GHz) and {two} (2.4 GHz, if its DIP switch 3 allows), and answer at "
                                   f"{address(int(team), 1)}. Programmed at home: at an event the kiosk programs it again."}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def multipart(fields, file_field, filename, data):
    """A multipart/form-data body: ``(content type, bytes)``."""
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
                 f"Content-Type: application/octet-stream\r\n\r\n".encode() + data + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    return f"multipart/form-data; boundary={b}", b"".join(parts)


def radio_firmware(host, filename, data, checksum="", password="", http=_http):
    """Uploads a firmware file. The radio checks its SHA-256 before it flashes anything: Vivid-Hosting
    publishes the checksum beside each release (of the file once decrypted), and a plain file's own
    SHA-256 is used when none is typed. A wrong checksum is refused with the old firmware untouched."""
    checksum = (checksum or "").strip().lower() or sha256(data)
    if not re.match(r"^[0-9a-f]{64}$", checksum):
        return {"ok": False, "error": "The checksum is 64 letters and digits (0-9, a-f), as Vivid-Hosting's release page shows it."}
    if not data or len(data) > 64 * 1024 * 1024:
        return {"ok": False, "error": "That isn't a radio firmware file (empty, or over 64 MB)."}
    ctype, body = multipart({"checksum": checksum}, "file", os.path.basename(filename or "firmware"), data)
    try:
        code, text = http("POST", f"http://{host}/firmware", body, dict(_auth(password), **{"Content-Type": ctype}),
                          timeout=120.0)
    except (OSError, ValueError) as e:
        return {"ok": False, "error": f"The upload to {host} failed ({e}): the radio still has its old firmware."}
    if code != 202:
        return {"ok": False, "error": f"The radio refused it, and kept its old firmware: {text.strip()[:240]}"}
    return {"ok": True, "message": "The radio took the file and is flashing it: 2 to 3 minutes, and it reboots more than "
                                   "once. Do NOT unplug it. Done when PWR is solid and SYS blinks slowly."}
