"""A practice swerve module: physics plus a SPARK-style controller, no robot needed.

**This is a model, not your robot.** It exists so a student can learn what kP, kD and a ramp rate
do before touching a robot, so an AI agent can rehearse a tuning strategy offline, and so the
analysis code is tested against a plant whose true parameters are known. Every number a robot
cares about must come from the robot. The GUI and the CLI label every practice result as such.

What is modeled, and how faithfully:

* DC motors from datasheet constants (NEO, NEO 550, Vortex), with back-EMF, current, a smart
  current limit and supply voltage. Good.
* A 1 kHz position or velocity PID in REV's units: output is duty cycle, kP is duty per unit of
  error, and **kD multiplies the change in error per 1 ms controller step**, not per second. Closed
  loop ramp rate and output clamping included. Good.
* Steering: gear backlash, Coulomb and viscous friction, and carpet scrub torque when "on the
  floor". Approximate - real scrub depends on tread, carpet and load.
* Drive: a quarter of the robot's mass on each wheel on the floor, or just the wheel in the air
  on blocks. Velocity is measured the way a SPARK MAX does for a NEO: counts from the 42-count
  hall sensor, differenced over a window of ``meas_period_ms`` and averaged over ``meas_depth``
  readings. That reproduces both the delay and the coarse steps that make a high kP buzz. REV's
  exact filter may differ; the real robot's drive_step measures the true delay.
"""

from __future__ import annotations

import math
import random

from . import revspecs

MOTORS = {
    # name: (stall torque N*m, stall current A, free current A, free speed rpm)
    "neo": (2.6, 105.0, 1.8, 5676.0),
    "neo550": (0.97, 100.0, 1.4, 11000.0),
    "vortex": (3.6, 211.0, 3.6, 6784.0),
    "krakenx60": (7.09, 366.0, 2.0, 6000.0),
    "falcon500": (4.69, 257.0, 1.5, 6380.0),
}


class Motor:
    def __init__(self, kind, nominal=12.0):
        stall_t, stall_i, free_i, free_rpm = MOTORS[kind]
        self.kind = kind
        self.R = nominal / stall_i
        self.Kt = stall_t / stall_i
        self.free_w = free_rpm * 2 * math.pi / 60
        self.Kv = self.free_w / (nominal - self.R * free_i)  # rad/s per volt
        self.free_i = free_i

    def current(self, volts, w):
        return (volts - w / self.Kv) / self.R

    def limit_volts(self, volts, w, i_limit):
        """Clamps voltage so current stays inside a smart current limit, like a SPARK does."""
        bemf = w / self.Kv
        hi = bemf + i_limit * self.R
        lo = bemf - i_limit * self.R
        return max(lo, min(hi, volts))


class SparkPid:
    """REV-style closed loop: duty-cycle output, per-millisecond D and I, ramp and clamp."""

    def __init__(self, kP=0.0, kI=0.0, kD=0.0, i_zone=0.0, ramp_s=0.0, wrap=None):
        self.kP, self.kI, self.kD, self.i_zone, self.ramp_s = kP, kI, kD, i_zone, ramp_s
        self.wrap = wrap
        self.prev_err = None
        self.i_acc = 0.0
        self.out = 0.0

    def step(self, setpoint, measured, arb_ff_duty=0.0):
        err = setpoint - measured
        if self.wrap:
            err = (err + self.wrap / 2) % self.wrap - self.wrap / 2
        if self.i_zone and abs(err) > self.i_zone:
            self.i_acc = 0.0
        else:
            self.i_acc += err
        d = 0.0 if self.prev_err is None else err - self.prev_err
        self.prev_err = err
        want = self.kP * err + self.kI * self.i_acc + self.kD * d + arb_ff_duty
        want = max(-1.0, min(1.0, want))
        if self.ramp_s > 0:
            max_step = 0.001 / self.ramp_s
            want = max(self.out - max_step, min(self.out + max_step, want))
        self.out = want
        return want


# ---------------------------------------------------------------------------- steering


class SteeringModule:
    """A MAXSwerve-like steering axis: NEO 550, 46.42:1, through-bore on the output."""

    def __init__(self, surface="blocks", gear=46.42, backlash_deg=0.8, current_limit=20.0,
                 seed=1):
        self.motor = Motor("neo550")
        self.gear = gear
        self.surface = surface
        self.backlash = backlash_deg
        self.current_limit = current_limit
        out_inertia = 0.004  # kg m^2 about the steering axis
        self.J = 1.0e-6 + out_inertia / gear ** 2
        # Friction at the output, N*m: carpet scrub is the big one.
        self.coulomb_out = 1.2 if surface == "floor" else 0.04
        self.viscous_out = 0.02 if surface == "floor" else 0.005
        self.motor_deg = 0.0  # motor angle expressed in output degrees
        self.out_deg = 0.0
        self.w = 0.0  # motor rad/s
        self.rng = random.Random(seed)

    def physics(self, volts, dt):
        volts = self.motor.limit_volts(volts, self.w, self.current_limit)
        i = self.motor.current(volts, self.w)
        torque = self.motor.Kt * i
        out_w = self.w / self.gear  # rad/s at output
        engaged = abs(self.motor_deg - self.out_deg) >= self.backlash / 2 - 1e-9
        load = 0.0
        if engaged:
            fric = self.coulomb_out * (1 if out_w > 0 else -1 if out_w < 0 else 0)
            load = (fric + self.viscous_out * out_w) / self.gear
            if abs(out_w) < 1e-4 and abs(torque) < self.coulomb_out / self.gear:
                torque = 0.0  # stiction holds it
                self.w = 0.0
        self.w += (torque - load) / self.J * dt
        self.motor_deg += math.degrees(self.w / self.gear) * dt
        gap = self.motor_deg - self.out_deg
        half = self.backlash / 2
        if gap > half:
            self.out_deg = self.motor_deg - half
        elif gap < -half:
            self.out_deg = self.motor_deg + half
        return volts, abs(i)

    def absolute_reading(self):
        return round(self.out_deg / (360 / 1024)) * (360 / 1024)  # 10-bit duty-cycle encoder

    def motor_reading(self):
        counts_per_out_deg = 42 * self.gear / 360
        return round(self.motor_deg * counts_per_out_deg) / counts_per_out_deg


def steer_step(targets, hold_s=0.6, settle_s=0.5, kP=0.01, kI=0.0, kD=0.0, i_zone=0.0,
               ramp_s=0.0, feedback="motor", surface="blocks", rate_hz=200, bus=12.0, seed=1, current_limit=20.0):
    """Same shape of result as the robot's steer_step: one module, as ``m0``."""
    mod = SteeringModule(surface=surface, seed=seed, current_limit=current_limit)
    pid = SparkPid(kP, kI, kD, i_zone, ramp_s, wrap=360.0)
    dt = 0.0002
    t = 0.0
    total = settle_s + hold_s * len(targets)
    out = {k: [] for k in ("t", "m0.sp", "m0.steer", "m0.motor", "m0.volts", "m0.amps", "vbus")}
    next_sample = 0.0
    next_ctrl = 0.0
    duty = 0.0
    volts_applied, amps = 0.0, 0.0
    while t <= total:
        seg = 0 if t < settle_s else 1 + int((t - settle_s) / hold_s)
        sp = 0.0 if seg == 0 else targets[min(seg - 1, len(targets) - 1)]
        if t >= next_ctrl:
            meas = mod.absolute_reading() if feedback == "absolute" else mod.motor_reading()
            duty = pid.step(sp, meas)
            next_ctrl += 0.001
        volts_applied, amps = mod.physics(duty * bus, dt)
        if t >= next_sample:
            out["t"].append(t)
            out["m0.sp"].append(sp)
            out["m0.steer"].append(mod.absolute_reading())
            out["m0.motor"].append(mod.motor_reading())
            out["m0.volts"].append(volts_applied)
            out["m0.amps"].append(amps)
            out["vbus"].append(bus)
            next_sample += 1.0 / rate_hz
        t += dt
    return out


# ---------------------------------------------------------------------------- drive


def nominal_kv(motor="neo", gear=5.5, wheel_d_in=3.0):
    """YAGSL's default drive kV for a motor: 12 V over the free speed, volts per m/s."""
    return 12.0 / (MOTORS[motor][3] / 60.0 / gear * math.pi * wheel_d_in * 0.0254)


class DriveModule:
    """A NEO (or a Vortex) on 5.50:1 to a 3 inch wheel, carrying a quarter of the robot or nothing.

    The speed reading is the SPARK's: counts of the motor's own encoder (a NEO's 42-count hall
    sensor; a Vortex's 7168-count encoder on a SPARK Flex) over a window, averaged. Without a
    window given, the one these robots really use for that motor.
    """

    def __init__(self, surface="floor", robot_mass_kg=55.0, gear=5.5, wheel_d_in=3.0,
                 current_limit=40.0, kS_volts=0.15, meas_period_ms=None, meas_depth=None, mu=1.1,
                 seed=1, motor="neo"):
        period, depth, counts, _ = revspecs.drive_speed_sensor(motor)
        meas_period_ms = period if meas_period_ms is None else meas_period_ms
        meas_depth = depth if meas_depth is None else meas_depth
        self.COUNTS_PER_REV = counts
        self.motor = Motor(motor)
        self.gear = gear
        self.r = wheel_d_in * 0.0254 / 2
        self.surface = surface
        self.current_limit = current_limit
        self.kS_torque = kS_volts / self.motor.R * self.motor.Kt  # friction as a motor torque
        rotor = 3.0e-5
        if surface == "floor":
            self.J = rotor + (robot_mass_kg / 4) * self.r ** 2 / gear ** 2
            self.traction_force = mu * robot_mass_kg * 9.81 / 4
        else:
            self.J = rotor + 1.1e-4 / gear ** 2
            self.traction_force = float("inf")
        self.w = 0.0
        self.motor_rev = 0.0
        self.meas = 0.0
        self.meas_period_ms = max(1, int(meas_period_ms))
        self.meas_depth = max(1, int(meas_depth))
        self._counts = []
        self._raw = []
        self.slipping = False
        self.rng = random.Random(seed)
        # Carpet nap, tread lugs and module flex: a load torque that wanders, about a fifth of the
        # friction torque on carpet and a twentieth in the air, changing over a few milliseconds.
        self.dist_scale = (0.2 if surface == "floor" else 0.05) * self.kS_torque
        self.dist = 0.0

    def measure_tick(self):
        """Once per millisecond: what the SPARK's velocity reading is now, in m/s."""
        self._counts.append(math.floor(self.motor_rev * self.COUNTS_PER_REV))
        if len(self._counts) > self.meas_period_ms + 1:
            self._counts.pop(0)
        span = len(self._counts) - 1
        if span <= 0:
            return self.meas
        counts_per_s = (self._counts[-1] - self._counts[0]) / (span / 1000.0)
        rev_per_s = counts_per_s / self.COUNTS_PER_REV
        self._raw.append(rev_per_s / self.gear * 2 * math.pi * self.r)
        if len(self._raw) > self.meas_depth:
            self._raw.pop(0)
        self.meas = sum(self._raw) / len(self._raw)
        return self.meas

    def speed(self):
        return self.w / self.gear * self.r

    def physics(self, volts, dt):
        volts = self.motor.limit_volts(volts, self.w, self.current_limit)
        i = self.motor.current(volts, self.w)
        torque = self.motor.Kt * i
        if abs(self.w) < 1e-3 and abs(torque) < self.kS_torque:
            self.w = 0.0
            torque = 0.0
            fric = 0.0
        else:
            fric = self.kS_torque * (1 if self.w > 0 else -1)
        if self.w != 0.0:
            # A first-order random walk with a 4 ms time constant.
            a = dt / 0.004
            self.dist += a * (self.rng.gauss(0.0, 1.0) * self.dist_scale * 3.0 - self.dist)
            fric += self.dist
        # Traction: the wheel cannot push the robot harder than the carpet allows.
        wheel_force = (torque - fric) * self.gear / self.r
        self.slipping = abs(wheel_force) > self.traction_force
        if self.slipping:
            # The carpet only passes on so much force; the robot accelerates at that, no faster.
            net = math.copysign(self.traction_force * self.r / self.gear, wheel_force)
            self.w += net / self.J * dt
        else:
            self.w += (torque - fric) / self.J * dt
        self.motor_rev += self.w / (2 * math.pi) * dt
        return volts, abs(i)


def _ff_volts(v_sp, v_prev_sp, ff):
    kS, kV, kA = ff
    s = (v_sp > 0) - (v_sp < 0)
    return kS * s + kV * v_sp + kA * (v_sp - v_prev_sp) / 0.02


def drive_step(speeds, hold_s=0.8, align_s=0.6, kP=0.002, kI=0.0, kD=0.0, ramp_s=0.0,
               ff=None, surface="floor", meas_period_ms=None, meas_depth=None,
               rate_hz=100, bus=12.0, modules=4, seed=1, motor="neo", current_limit=40.0):
    """Same shape of result as the robot's drive_step, with module-to-module variation.

    ``ff`` defaults to YAGSL's own (no kS, kV of 12 V over the free speed).
    """
    ff = ff or (0.0, nominal_kv(motor), 0.0)
    rng = random.Random(seed)
    mods = [DriveModule(surface=surface, meas_period_ms=meas_period_ms, meas_depth=meas_depth,
                        kS_volts=0.15 * (1 + 0.15 * (rng.random() - 0.5)), seed=seed + i, motor=motor,
                        current_limit=current_limit)
            for i in range(modules)]
    pids = [SparkPid(kP, kI, kD, 0.0, ramp_s) for _ in mods]
    dt = 0.0002
    total = align_s + hold_s * len(speeds)
    keys = ["t", "sp"] + [f"m{i}.{k}" for i in range(modules) for k in ("v", "spm", "volts", "amps", "steer")]
    out = {k: [] for k in keys + ["heading", "x", "y", "vbus"]}
    t, next_sample, next_ctrl, next_loop = 0.0, 0.0, 0.0, 0.0
    v_sp, v_prev, ff_v = 0.0, 0.0, 0.0
    duties = [0.0] * modules
    applied = [(0.0, 0.0)] * modules
    x = 0.0
    while t <= total:
        if t >= next_loop:  # the 50 Hz robot loop recomputes the setpoint and feedforward
            seg = 0 if t < align_s else 1 + int((t - align_s) / hold_s)
            v_prev = v_sp
            v_sp = 0.0 if seg == 0 else speeds[min(seg - 1, len(speeds) - 1)]
            ff_v = _ff_volts(v_sp, v_prev, ff)
            next_loop += 0.02
        if t >= next_ctrl:
            for i, (m, p) in enumerate(zip(mods, pids)):
                duties[i] = p.step(v_sp, m.measure_tick(), ff_v / bus)
            next_ctrl += 0.001
        for i, m in enumerate(mods):
            applied[i] = m.physics(duties[i] * bus, dt)
        if surface == "floor":
            x += sum(m.speed() for m in mods) / modules * dt
        if t >= next_sample:
            out["t"].append(t)
            out["sp"].append(v_sp)
            for i, m in enumerate(mods):
                out[f"m{i}.v"].append(m.meas)
                out[f"m{i}.spm"].append(v_sp)
                out[f"m{i}.volts"].append(applied[i][0])
                out[f"m{i}.amps"].append(applied[i][1])
                out[f"m{i}.steer"].append(0.0)
            out["heading"].append(0.0)
            out["x"].append(x)
            out["y"].append(0.0)
            out["vbus"].append(bus)
            next_sample += 1.0 / rate_hz
        t += dt
    return out


def drive_ff(ramp_vps=1.0, max_v=6.0, step_v=4.0, quasi_s=None, dyn_s=1.0, rest_s=1.0,
             surface="floor", meas_period_ms=16, meas_depth=2, rate_hz=100, bus=12.0, modules=4,
             seed=1, battery_r=0.0, other_a=3.0, motor="neo"):
    """Same shape as the robot's drive_ff: open-loop voltage ramps and steps.

    With ``battery_r`` (ohms) the battery sags: ``bus`` is its resting voltage, each motor draws
    ``volts x amps / bus`` from it on top of ``other_a`` for everything else, and the run records
    the PDH's voltage and total current (``pdh_v``, ``ibatt``) as a robot with a PDH does.
    """
    rng = random.Random(seed)
    mods = [DriveModule(surface=surface, meas_period_ms=meas_period_ms, meas_depth=meas_depth,
                        kS_volts=0.15 * (1 + 0.15 * (rng.random() - 0.5)), seed=seed + i, motor=motor)
            for i in range(modules)]
    quasi_s = quasi_s or max_v / ramp_vps
    plan = [(0, 0.6), (1, quasi_s), (5, rest_s), (2, quasi_s), (5, rest_s), (3, dyn_s), (5, rest_s),
            (4, dyn_s), (5, rest_s)]
    dt = 0.0002
    keys = ["t", "phase", "cmd"] + [f"m{i}.{k}" for i in range(modules) for k in ("volts", "v", "pos", "amps")]
    extra = ["pdh_v", "ibatt"] if battery_r > 0 else []
    out = {k: [] for k in keys + ["heading", "x", "y", "vbus"] + extra}
    t, next_sample, next_tick = 0.0, 0.0, 0.0
    pos = [0.0] * modules
    v_bus, i_batt = bus, other_a
    for phase, dur in plan:
        start = t
        while t < start + dur:
            into = t - start
            cmd = {1: min(ramp_vps * into, max_v), 2: -min(ramp_vps * into, max_v),
                   3: step_v, 4: -step_v}.get(phase, 0.0)
            # Compensated to 12 V, so the command is volts - until the battery has fewer to give.
            app = [m.physics(max(-v_bus, min(v_bus, cmd)), dt) for m in mods]
            if battery_r > 0:
                i_batt = other_a + sum(abs(va * ia) for va, ia in app) / max(v_bus, 1.0)
                v_bus = bus - battery_r * i_batt
            if t >= next_tick:
                for m in mods:
                    m.measure_tick()
                next_tick += 0.001
            for i, m in enumerate(mods):
                pos[i] += m.speed() * dt
            if t >= next_sample:
                out["t"].append(t)
                out["phase"].append(phase)
                out["cmd"].append(cmd)
                for i, m in enumerate(mods):
                    out[f"m{i}.volts"].append(app[i][0])
                    out[f"m{i}.v"].append(m.meas)
                    out[f"m{i}.pos"].append(pos[i])
                    out[f"m{i}.amps"].append(app[i][1])
                out["heading"].append(0.0)
                out["x"].append(mean_pos(pos))
                out["y"].append(0.0)
                out["vbus"].append(v_bus - 0.05 if battery_r > 0 else bus)  # the roboRIO, past the PDH
                if extra:
                    out["pdh_v"].append(v_bus)
                    out["ibatt"].append(i_batt)
                next_sample += 1.0 / rate_hz
            t += dt
    return out


def mean_pos(p):
    return sum(p) / len(p)


def true_drive_feedforward(surface="floor", robot_mass_kg=55.0, kS_volts=0.15, motor="neo"):
    """What kS, kV and kA really are for the model, to check a fit against."""
    m = DriveModule(surface=surface, robot_mass_kg=robot_mass_kg, kS_volts=kS_volts, motor=motor)
    kV = m.gear / m.r / m.motor.Kv  # back-EMF volts per (m/s)
    # torque per volt at stall-free current: Kt / R; force per volt = Kt/R * G / r
    force_per_volt = m.motor.Kt / m.motor.R * m.gear / m.r
    mass_equiv = m.J * (m.gear / m.r) ** 2
    kA = mass_equiv / force_per_volt
    return {"kS": kS_volts, "kV": kV, "kA": kA}


# ---------------------------------------------------------------------------- wall push


# Pushing a wall: the wheels push at the floor and the wall pushes back at bumper height. That
# couple tips weight off the front wheels onto the rear ones, by push x bumper height / wheelbase,
# whatever the robot's balance. So in this test the front pair always slips first.
BUMPER_H_M = 0.10
WHEELBASE_M = 0.61


def wall_loads(robot_mass_kg=55.0, front_share=0.5, seed=1, left_share=0.5):
    """Normal force on each wheel standing still, newtons: frontleft, frontright, backleft, backright."""
    rng = random.Random(seed)
    g = 9.81
    shares = [front_share * left_share, front_share * (1 - left_share),
              (1 - front_share) * left_share, (1 - front_share) * (1 - left_share)]
    return [robot_mass_kg * g * s * (1 + 0.04 * (rng.random() - 0.5)) for s in shares]


def _tipped(loads, push_n, bumper_h=BUMPER_H_M, wheelbase=WHEELBASE_M):
    """Loads with the wall's tipping: each front wheel loses push x h / (2 L), each rear one gains it."""
    d = push_n * bumper_h / (2 * wheelbase)
    return [max(0.0, loads[0] - d), max(0.0, loads[1] - d), loads[2] + d, loads[3] + d]


def true_slip_currents(robot_mass_kg=55.0, mu_static=1.1, front_share=0.5, gear=5.5,
                       wheel_d_in=3.0, seed=1, motor="neo"):
    """About where each modeled wheel breaks loose, with the wall's tipping: the fronts while all four
    push alike, the rears once the fronts are cut. (The pod's own ``slip_a_m*`` is exact.)"""
    motor = Motor(motor)
    r = wheel_d_in * 0.0254 / 2
    loads = wall_loads(robot_mass_kg, front_share, seed)
    k = BUMPER_H_M / WHEELBASE_M
    # Front: f = mu (N - 4f h/2L)  ->  f = mu N / (1 + 2 mu h/L). Rear, two pushing: f = mu N / (1 - mu h/L).
    forces = [mu_static * loads[0] / (1 + 2 * mu_static * k), mu_static * loads[1] / (1 + 2 * mu_static * k),
              mu_static * loads[2] / (1 - mu_static * k), mu_static * loads[3] / (1 - mu_static * k)]
    return [f * r / (gear * motor.Kt) + motor.free_i for f in forces]


def wall_push(robot_mass_kg=55.0, mu_static=1.1, mu_kinetic=0.85, front_share=0.5, gear=5.5,
              wheel_d_in=3.0, ceiling_a=60.0, ramp_vps=1.0, slip_mps=0.15, limit_before_a=40.0,
              rate_hz=200, bus=12.0, seed=1, motor="neo", left_share=0.5, bumper_h=BUMPER_H_M):
    """Same shape as the robot's slip test: four modules, a bumper against a wall.

    Returns ``(channels, meta)``. Each wheel is stalled until its push beats static friction, then
    spins against kinetic friction; it is cut, as on the robot, once its speed stays above
    ``slip_mps`` for two 20 ms loops.
    """
    motor = Motor(motor)
    r = wheel_d_in * 0.0254 / 2
    base = wall_loads(robot_mass_kg, front_share, seed, left_share)
    loads = list(base)
    push = [0.0, 0.0, 0.0, 0.0]  # each wheel's push on the floor last step, newtons
    J = 3.0e-5 + 1.1e-4 / gear ** 2
    fric = motor.Kt * motor.free_i  # internal friction torque at the motor
    n = len(loads)
    w = [0.0] * n
    slipping = [False] * n
    cut = [False] * n
    fast = [0] * n
    hist = [[] for _ in range(n)]
    pos = [0.0] * n
    meas = [0.0] * n
    align, dt = 0.8, 0.0005
    total = align + 12.0 / ramp_vps + 1
    keys = ["t", "phase", "cmd"] + [f"m{i}.{k}" for i in range(n) for k in ("volts", "amps", "v", "pos")]
    out = {k: [] for k in keys + ["heading", "x", "y", "ax", "ay", "vbus"]}
    t, next_sample, next_loop, next_ms = 0.0, 0.0, 0.0, 0.0
    applied, amps = [0.0] * n, [0.0] * n
    peak = [0.0] * n
    slip_a = [float("nan")] * n
    done_at = None
    while t <= total and (done_at is None or t < done_at + 0.3):
        cmd = 0.0 if t < align else min(12.0, ramp_vps * (t - align))
        loads = _tipped(base, sum(push), bumper_h)
        for i in range(n):
            v_cmd = 0.0 if cut[i] else cmd
            vlt = motor.limit_volts(v_cmd, w[i], ceiling_a)
            cur = motor.current(vlt, w[i])
            torque = motor.Kt * cur
            push[i] = max(0.0, (torque - fric) * gear / r)
            if not slipping[i]:
                if push[i] >= mu_static * loads[i]:
                    slipping[i] = True
                else:
                    w[i] = 0.0
            if slipping[i]:
                push[i] = mu_kinetic * loads[i]
                load = mu_kinetic * loads[i] * r / gear + fric
                w[i] += (torque - load) / J * dt
                if w[i] < 0:
                    w[i] = 0.0
            pos[i] += w[i] / gear * r * dt
            applied[i], amps[i] = vlt, abs(cur)
        if t >= next_ms:  # the SPARK's speed reading: the last 16 ms of travel
            for i in range(n):
                hist[i].append(pos[i])
                if len(hist[i]) > 17:
                    hist[i].pop(0)
                meas[i] = (hist[i][-1] - hist[i][0]) / ((len(hist[i]) - 1) / 1000.0) if len(hist[i]) > 1 else 0.0
            next_ms += 0.001
        if t >= next_loop:  # the 50 Hz robot loop, as SlipProcedure does it
            for i in range(n):
                if cut[i]:
                    continue
                peak[i] = max(peak[i], amps[i])
                fast[i] = fast[i] + 1 if abs(meas[i]) > slip_mps else 0
                if fast[i] >= 2:
                    cut[i] = True
                    slip_a[i] = peak[i]
            if done_at is None and all(cut):
                done_at = t
            next_loop += 0.02
        if t >= next_sample:
            out["t"].append(t)
            out["phase"].append(0 if t < align else 1)
            out["cmd"].append(cmd)
            for i in range(n):
                out[f"m{i}.volts"].append(applied[i])
                out[f"m{i}.amps"].append(amps[i])
                out[f"m{i}.v"].append(meas[i])
                out[f"m{i}.pos"].append(pos[i])
            for k in ("heading", "x", "y", "ax", "ay"):
                out[k].append(0.0)
            out["vbus"].append(bus)
            next_sample += 1.0 / rate_hz
        t += dt
    meta = {"ceiling_a": ceiling_a, "policy_a": ceiling_a, "limit_before_a": limit_before_a,
            "ramp_vps": ramp_vps, "slip_mps": slip_mps, "direction": 1, "wall_lost": 0,
            "min_plausible_slip_a": 8.0}
    for i in range(n):
        meta[f"slip_a_m{i}"] = slip_a[i]
        meta[f"peak_a_m{i}"] = peak[i]
    return out, meta


def pdh_pulses(names, ports, volts=4.0, quiet_s=0.6, pulse_s=0.8, rate_hz=50, noise_a=0.06,
               background=None, seed=3):
    """A ``pdh_map`` run on blocks: ``(channels, notes, meta)``.

    ``names`` are the pulsed motors in order (drive, steer, drive, steer...), ``ports`` their true
    PDH ports (None for a motor fed from somewhere else). Battery-side current: a start-up spike
    that settles to a steady draw, about duty x motor current. ``background`` is ``{port: amps}``
    drawn all the time (a radio, a compressor). The PDH snapshot lags the command by one sample, as
    on the robot. Readings are rounded to the PDH's 1/16 A steps.
    """
    rng = random.Random(seed)
    dt = 1.0 / rate_hz
    t_total = len(names) * (quiet_s + pulse_s)
    ch = {"t": [], "slot": [], "on": []}
    for p in range(24):
        ch[f"pdh{p}"] = []
    prev = [0.0] * 24
    t = 0.0
    while t < t_total:
        k = int(t / (quiet_s + pulse_s))
        into = t - k * (quiet_s + pulse_s) - quiet_s
        on = into >= 0
        now = [0.05 + (background or {}).get(p, 0.0) for p in range(24)]
        if on and ports[k] is not None:
            steer = names[k].endswith("steer")
            steady = (0.35 if steer else 0.6) * volts / 4.0 * (1 + 0.2 * rng.random())
            spike = (2.0 if steer else 4.0) * volts / 4.0 * math.exp(-into / 0.08)
            now[ports[k]] += steady + spike
        ch["t"].append(round(t, 6))
        ch["slot"].append(float(k))
        ch["on"].append(1.0 if on else 0.0)
        for p in range(24):
            ch[f"pdh{p}"].append(round(max(0.0, prev[p] + rng.gauss(0, noise_a)) * 16) / 16)
        prev = now
        t += dt
    notes = [f"pulse {k}: {n}" for k, n in enumerate(names)]
    meta = {"pulse_volts": volts, "quiet_s": quiet_s, "pulse_s": pulse_s, "pdh_channels": 24.0}
    return ch, notes, meta


def coast_push(tape_m=3.0, real_in=(4.0, 4.0, 4.0, 4.0), configured_in=4.0, angles_deg=(0, 0, 0, 0),
               curve_deg=0.0, push_s=4.0, rate_hz=50, seed=4):
    """A capture run of the robot pushed straight in coast: channels like the robot records.

    Every wheel rolls over the same ground; its encoder counts that distance (times the cosine of
    its angle) scaled by configured/real diameter, so worn tread reads long.
    """
    rng = random.Random(seed)
    dt = 1.0 / rate_hz
    n = len(real_in)
    ch = {"t": [], "heading": []}
    for i in range(n):
        ch[f"m{i}.pos"], ch[f"m{i}.steer"], ch[f"m{i}.v"] = [], [], []
    t, total = 0.0, push_s + 1.0
    while t <= total:
        u = min(1.0, max(0.0, (t - 0.5) / push_s))
        s = tape_m * (3 * u * u - 2 * u ** 3)           # a smooth start and stop
        v = tape_m * 6 * u * (1 - u) / push_s if 0 < u < 1 else 0.0
        ch["t"].append(round(t, 6))
        ch["heading"].append(curve_deg * u + rng.gauss(0, 0.05))
        for i in range(n):
            k = configured_in / real_in[i] * math.cos(math.radians(angles_deg[i]))
            ch[f"m{i}.pos"].append(s * k + rng.gauss(0, 0.0005))
            ch[f"m{i}.steer"].append(angles_deg[i] + rng.gauss(0, 0.3))
            ch[f"m{i}.v"].append(v * k)
        t += dt
    return ch


def camera_sightings(mount, placements, n=20, noise_m=0.004, noise_deg=0.3, ambiguity=0.05, seed=6):
    """What a camera at ``mount`` = (x, y, z, roll, pitch, yaw) reports for a wall tag at each
    placement: the placements with ``samples`` filled in, as the robot would publish them.

    Noise grows with the square of the range, as a tag's pixels shrink.
    """
    from . import camcal as K

    rng = random.Random(seed)
    rc = (K.euler_to_mat(*mount[3:]), list(mount[:3]))
    out = []
    for p in placements:
        rt = K.tag_in_robot(p["side"], p["distance_m"], p["lateral_m"], p["height_m"])
        r, t = K.compose(K.inverse(rc), rt)
        rng_m = math.sqrt(sum(x * x for x in t))
        k = (rng_m / 2.0) ** 2
        samples = []
        for i in range(n):
            jitter = K.euler_to_mat(*(rng.gauss(0, noise_deg * k) for _ in range(3)))
            q = K.mat_to_quat(K._mul(r, jitter))
            samples.append({"tag": p["tag_id"], "x": t[0] + rng.gauss(0, noise_m * k),
                            "y": t[1] + rng.gauss(0, noise_m * k), "z": t[2] + rng.gauss(0, noise_m * k),
                            "qw": q[0], "qx": q[1], "qy": q[2], "qz": q[3], "ambiguity": ambiguity,
                            "t": i * 0.05})
        out.append(dict(p, samples=samples))
    return out


def field_frames(variant="welded", moved=None, mount=(0.28, -0.12, 0.52, 0.0, -15.0, 0.0), fov_deg=75.0,
                 vfov_deg=50.0, max_range=5.0, noise_m=0.003, noise_deg=0.2, seed=8):
    """Sightings from a camera driven over a grid of robot poses on a field whose tags are where
    ``moved`` says: ``{id: (dx, dy, dz, droll, dpitch, dyaw)}`` meters and degrees from the official
    layout. One frame per pose; a tag is seen when it is in view, in range and facing the camera."""
    from . import camcal as K, fieldsurvey as FS

    rng = random.Random(seed)
    layout = FS.official(variant, year=2026)   # the practice field: 2026 REBUILT, whatever season is loaded
    truth = {}
    for i, (r, t) in layout["tags"].items():
        d = (moved or {}).get(i, (0, 0, 0, 0, 0, 0))
        truth[i] = (K._mul(K.euler_to_mat(*d[3:]), r), [t[0] + d[0], t[1] + d[1], t[2] + d[2]])
    rc = (K.euler_to_mat(*mount[3:]), list(mount[:3]))
    out, frame = [], 0
    length, width = layout["field"]["length"], layout["field"]["width"]
    x = 1.0
    while x < length - 0.9:
        y = 0.9
        while y < width - 0.8:
            for heading in range(0, 360, 30):
                fc = K.compose((K.euler_to_mat(0, 0, heading), [x, y, 0.0]), rc)
                inv = K.inverse(fc)
                frame += 1
                for i, ft in truth.items():
                    r, t = K.compose(inv, ft)
                    dist = math.sqrt(sum(v * v for v in t))
                    if t[0] < 0.4 or dist > max_range:
                        continue
                    if abs(math.degrees(math.atan2(t[1], t[0]))) > fov_deg / 2 or abs(math.degrees(math.atan2(t[2], t[0]))) > vfov_deg / 2:
                        continue
                    normal = K._vec(r, [1, 0, 0])            # the tag's face, in the camera frame
                    facing = -sum(n * v for n, v in zip(normal, t)) / dist
                    if facing < math.cos(math.radians(65)):
                        continue
                    k = (dist / 2.0) ** 2
                    jitter = K.euler_to_mat(*(rng.gauss(0, noise_deg * k) for _ in range(3)))
                    q = K.mat_to_quat(K._mul(r, jitter))
                    out.append({"camera": "front", "tag": i, "x": t[0] + rng.gauss(0, noise_m * k),
                                "y": t[1] + rng.gauss(0, noise_m * k), "z": t[2] + rng.gauss(0, noise_m * k),
                                "qw": q[0], "qx": q[1], "qy": q[2], "qz": q[3], "ambiguity": 0.05,
                                "t": frame * 0.02})
            y += 1.4
        x += 1.4
    return out


def spin_ff(moi=6.0, mass=55.0, radius=0.431, kS=0.15, kV_lin=2.9, kA_lin=0.45, ramp_vps=0.75,
            max_v=4.0, step_v=3.0, dyn_s=1.0, rest_s=1.0, rate_hz=100, gyro_noise_deg=0.02, seed=9):
    """The robot's spin_ff: every module on its tangent, the same voltage on every drive motor.

    Rotation obeys the drive feedforward turned sideways: V = kS sgn(w) + kV_lin r w + kA_ang alpha,
    with kA_ang = kA_lin * MOI / (mass * r). Returns ``(channels, meta)``.
    """
    rng = random.Random(seed)
    kA_ang = kA_lin * moi / (mass * radius)
    quasi_s = max(2.0, max_v / ramp_vps)
    plan = [(0, 0.6), (1, quasi_s), (5, rest_s), (2, quasi_s), (5, rest_s), (3, dyn_s), (5, rest_s),
            (4, dyn_s), (5, rest_s)]
    corners = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    xy = [(sx * radius / math.sqrt(2), sy * radius / math.sqrt(2)) for sx, sy in corners]
    ch = {"t": [], "phase": [], "cmd": [], "heading": []}
    for i in range(4):
        ch[f"m{i}.volts"], ch[f"m{i}.v"], ch[f"m{i}.amps"] = [], [], []
    dt, w, th, t, nxt = 0.0005, 0.0, 0.0, 0.0, 0.0
    for phase, dur in plan:
        t0 = t
        while t < t0 + dur - 1e-9:
            into = t - t0
            v = {1: min(ramp_vps * into, max_v), 2: -min(ramp_vps * into, max_v), 3: step_v,
                 4: -step_v}.get(phase, 0.0)
            drive = v - kV_lin * radius * w
            if abs(w) < 1e-4 and abs(v) <= kS:
                alpha, w = 0.0, 0.0
            else:
                alpha = (drive - math.copysign(kS, w if abs(w) >= 1e-4 else v)) / kA_ang
            w += alpha * dt
            th += w * dt
            if t >= nxt - 1e-12:
                ch["t"].append(round(t, 6))
                ch["phase"].append(float(phase))
                ch["cmd"].append(v)
                ch["heading"].append(math.degrees(th) + rng.gauss(0, gyro_noise_deg))
                for i in range(4):
                    ch[f"m{i}.volts"].append(v + rng.gauss(0, 0.01))
                    ch[f"m{i}.v"].append(w * radius)
                    ch[f"m{i}.amps"].append(abs(alpha) * 5 + abs(w))
                nxt += 1.0 / rate_hz
            t += dt
    meta = {"ramp_vps": ramp_vps, "max_v": max_v, "step_v": step_v, "kv_nominal": kV_lin}
    for i, (x, y) in enumerate(xy):
        meta[f"m{i}.x"], meta[f"m{i}.y"] = x, y
    return ch, meta


def gyro_capture(kind="still", seconds=60.0, drift_dpm=0.2, scale=1.0, turns=5, tilt=(1.0, -0.5), rate_hz=50,
                 noise_deg=0.02, seed=11):
    """A capture's heading, roll and pitch: standing still, or ``turns`` counter-clockwise turns that
    end back where they started. ``scale`` is what the gyro reads per real degree."""
    rng = random.Random(seed)
    ch = {"t": [], "heading": [], "roll": [], "pitch": []}
    n = int(seconds * rate_hz)
    for i in range(n):
        t = i / rate_hz
        if kind == "still":
            real = 0.0
        else:
            u = min(1.0, max(0.0, (t - 3.0) / max(1.0, seconds - 6.0)))
            real = 360.0 * turns * (3 * u * u - 2 * u ** 3)
        heading = real * scale + drift_dpm * t / 60 + rng.gauss(0, noise_deg)
        ch["t"].append(round(t, 6))
        ch["heading"].append(((heading + 180) % 360) - 180)   # the robot reports it wrapped
        ch["roll"].append(tilt[0] + rng.gauss(0, 0.05))
        ch["pitch"].append(tilt[1] + rng.gauss(0, 0.05))
    return ch


# ---------------------------------------------------------------------------- heading (decision 305)


def _trap_speed(t, d, v, a):
    """The robot's trapezoid (StraightLineProcedure.profileSpeed): speed t seconds into a leg."""
    accel_d = v * v / a
    total = 2 * math.sqrt(d / a) if accel_d >= d else 2 * v / a + (d - accel_d) / v
    if t <= 0 or t >= total:
        return 0.0, total
    peak = min(v, math.sqrt(a * d))
    return min(peak, a * t, a * (total - t)), total


def heading_hold(kP=0.4, kI=0.0, kD=0.0, max_turn=10.0, step_deg=10.0, speed=1.0, distance=3.0, accel=1.5,
                 surface="floor", lag_s=None, drift_dps=1.5, seed=1, rate_hz=50):
    """The heading test (HeadingHoldProcedure) on a model robot: out along a line and back, the heading
    to hold jumping by ``step_deg`` 1 s into each leg. The turn rate is YAGSL's heading PID (WPILib's
    PIDController, continuous over a turn, every 20 ms) times the robot's top turn speed, capped at pi
    rad/s as the test caps it. The chassis follows a turn command with a lag (wheels on carpet: about
    0.1 s) and one loop's delay, and a weak corner pushes it round at ``drift_dps`` while it drives.
    Same channels as the robot's run."""
    rng = random.Random(seed)
    lag = lag_s if lag_s is not None else (0.10 if surface == "floor" else 0.04)
    dt = 0.02
    _v, leg = _trap_speed(0.0, distance, speed, accel)
    plan = [("align", 0.6, 0), ("out", leg, 1), ("hold", 1.0, 0), ("back", leg, -1), ("hold", 1.0, 0)]
    out = {k: [] for k in ("t", "heading", "target", "cmd_omega", "cmd_vx", "vbus")}
    heading, omega, target = 0.0, 0.0, 0.0
    prev_err, integral, queued = None, 0.0, 0.0
    t = 0.0
    for _name, length, direction in plan:
        k = 0
        while k * dt < length - 1e-9:
            into = k * dt
            if direction > 0 and into >= 1.0:
                target = step_deg
            elif direction < 0 and into >= 1.0:
                target = 0.0
            v = direction * _trap_speed(into, distance, speed, accel)[0] if direction else 0.0
            if _name == "align":
                cmd = 0.0
            else:
                err = math.radians(((target - heading + 540) % 360) - 180)
                deriv = 0.0 if prev_err is None else (err - prev_err) / dt
                prev_err = err
                integral += err * dt
                cmd = max(-math.pi, min(math.pi, (kP * err + kI * integral + kD * deriv) * max_turn))
            # One loop late, then the chassis's lag; a weak corner pushes it round while it drives.
            omega += (queued - omega) * min(1.0, dt / lag)
            queued = cmd
            push = math.radians(drift_dps) * (abs(v) / max(speed, 1e-9))
            heading += math.degrees(omega + push) * dt
            out["t"].append(round(t, 4))
            out["heading"].append(heading + rng.gauss(0, 0.03))
            out["target"].append(target)
            out["cmd_omega"].append(cmd)
            out["cmd_vx"].append(v)
            out["vbus"].append(12.4)
            t += dt
            k += 1
    meta = {"step_deg": step_deg, "step_at_s": 1.0, "leg_s": leg, "speed": speed, "distance_m": distance,
            "accel": accel, "max_omega": math.pi, "heading_kP": kP, "heading_kI": kI, "heading_kD": kD,
            "heading_correction_was_on": 0}
    return out, meta
