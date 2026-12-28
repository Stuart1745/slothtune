"""Plays Driver Station to a robot SIMULATOR on this laptop (decision 171).

The simulator listens for Driver Station packets on UDP 1110 when it was started with its Driver Station
socket on (``slothtune robot sim --ds``, which passes ``-PsimDS``). This sends what a Driver Station sends:
enabled or not, the alliance station and one Xbox controller's sticks. It only ever sends to 127.0.0.1:
a real robot is never driven from here.

``check()`` is the drive-direction check: on each alliance, stick forward must drive away from the driver,
left stick right must strafe to the driver's right, and right stick right must turn clockwise.
"""
import socket
import struct
import time

HOST, PORT = "127.0.0.1", 1110
STATIONS = {"red": 0, "red1": 0, "red2": 1, "red3": 2, "blue": 3, "blue1": 3, "blue2": 4, "blue3": 5}
# Xbox controller axes as the Driver Station numbers them. Pushing a stick up reads NEGATIVE on its Y axis.
AXES = {"lx": 0, "ly": 1, "lt": 2, "rt": 3, "rx": 4, "ry": 5}
MODES = {"teleop": 0, "test": 1, "auto": 2}


def packet(seq, enabled, station, axes=None, mode="teleop"):
    """One Driver Station to robot packet (FRC 2015+ protocol, the part halsim_ds_socket reads)."""
    a = [0.0] * 6
    for k, v in (axes or {}).items():
        a[AXES[k] if isinstance(k, str) else k] = max(-1.0, min(1.0, float(v)))
    raw = [int(round(v * (128 if v < 0 else 127))) for v in a]
    joy = bytes([0x0C, len(raw)]) + struct.pack(f"{len(raw)}b", *raw)
    joy += bytes([10]) + struct.pack(">H", 0) + bytes([1]) + struct.pack(">h", -1)  # 10 buttons, none; 1 POV, idle
    control = (0x04 if enabled else 0x00) | MODES[mode]
    return struct.pack(">H", seq & 0xFFFF) + bytes([0x01, control, 0x00, STATIONS[station]]) + bytes([len(joy)]) + joy


class FakeDS:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.seq = 0

    def send_for(self, seconds, enabled=False, station="blue", axes=None, mode="teleop"):
        """Sends every 20 ms, as a Driver Station does, for ``seconds``."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.seq += 1
            self.sock.sendto(packet(self.seq, enabled, station, axes, mode), (HOST, PORT))
            time.sleep(0.02)

    def close(self):
        self.sock.close()


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def judge(alliance, forward, strafe, omega):
    """Verdicts for one alliance from what the robot did.

    ``forward`` and ``strafe``: the field-frame (dx, dy) in meters while the left stick was pushed up, then
    right. ``omega``: the desired turn rate (deg/s, + = counter-clockwise) while the right stick was right.
    Blue's driver looks down +x, red's down -x; the driver's right is -y on blue, +y on red.
    """
    away = 1 if alliance.startswith("blue") else -1
    rows = []
    dx = forward[0]
    rows.append({"check": "forward", "ok": dx * away > 0.05,
                 "text": f"left stick up: {'away from' if dx * away > 0.05 else 'TOWARD' if dx * away < -0.05 else 'not'} "
                         f"the driver (x {dx:+.2f} m, y {forward[1]:+.2f} m)"})
    dy = strafe[1]
    rows.append({"check": "strafe", "ok": -dy * away > 0.05,
                 "text": f"left stick right: to the driver's {'right' if -dy * away > 0.05 else 'LEFT' if -dy * away < -0.05 else '(no move)'} "
                         f"(x {strafe[0]:+.2f} m, y {dy:+.2f} m)"})
    rows.append({"check": "turn", "ok": omega is not None and omega < -1.0,
                 "text": "right stick right: " + ("no turn rate read" if omega is None else
                                                  f"{'clockwise (turns right)' if omega < -1 else 'COUNTER-clockwise (turns LEFT)' if omega > 1 else 'no turn'}"
                                                  f" ({omega:+.0f} deg/s asked)")})
    return rows


def check(alliances=("blue", "red"), connect_timeout=6.0):
    """Drives the simulator on each alliance and judges it. Needs pyntcore and a simulator started with ``--ds``."""
    from . import link as L

    if L.ntcore is None:
        raise RuntimeError(L.INSTALL_HINT)
    nt = L.ntcore.NetworkTableInstance.create()
    nt.startClient4("slothtune-fakeds")
    nt.setServer(HOST)
    pose = nt.getDoubleArrayTopic("/SlothTune/Live/Pose").subscribe([])
    desired = nt.getDoubleArrayTopic("/SmartDashboard/swerve/desiredChassisSpeeds").subscribe([])
    # WPILib publishes its control word here; bit 0 is enabled.
    control = nt.getIntegerTopic("/FMSInfo/FMSControlData").subscribe(0)
    ds = FakeDS()
    try:
        end = time.monotonic() + connect_timeout
        while not nt.isConnected() and time.monotonic() < end:
            time.sleep(0.1)
        if not nt.isConnected():
            raise RuntimeError("No simulator on this laptop. Start one: slothtune robot sim --headless --ds --project P")
        time.sleep(1.0)

        def where():
            v = list(pose.get())
            return (v[0], v[1], v[2]) if len(v) >= 3 else None

        results = []
        for side in alliances:
            ds.send_for(1.0, enabled=False, station=side)
            ds.send_for(1.0, enabled=True, station=side)
            a = where()
            if a is None:
                raise RuntimeError("The simulator publishes no /SlothTune/Live/Pose: is it running Sloth Tune's library?")
            if not control.get() & 0x01:
                raise RuntimeError("The simulator never enabled: was it started with --ds (-PsimDS)?")
            ds.send_for(1.0, enabled=True, station=side, axes={"ly": -1.0})
            ds.send_for(0.6, enabled=True, station=side)
            b = where()
            ds.send_for(1.0, enabled=True, station=side, axes={"lx": 1.0})
            ds.send_for(0.6, enabled=True, station=side)
            c = where()
            ds.send_for(0.4, enabled=True, station=side, axes={"rx": 1.0})
            d = list(desired.get())
            ds.send_for(0.4, enabled=True, station=side, axes={"rx": 1.0})
            ds.send_for(0.5, enabled=False, station=side)
            omega = d[2] if len(d) >= 3 else None
            rows = judge(side, (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1]), omega)
            results.append({"alliance": side, "ok": all(r["ok"] for r in rows), "checks": rows})
        return results
    finally:
        ds.send_for(0.2, enabled=False)
        ds.close()
        for sub in (pose, desired, control):      # decision 531: before their numbers are the next connection's
            sub.close()
        L.ntcore.NetworkTableInstance.destroy(nt)

