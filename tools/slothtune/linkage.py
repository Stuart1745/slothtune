"""Side-view geometry, gravity load and inertia of arms (decision 409).

An arm's feedforward and its safe limits both come from where its links and masses are at each reading.
The effort that holds it still changes with the pose: a two-jointed arm's shoulder carries the forearm
at every elbow angle, and a four-bar's motor sees its load through a ratio that changes along the
travel. A keep-out is a shape the drawn links must stay clear of. This module answers both from a
description of the mechanism, with no robot attached, so a tuning screen can draw the arm, predict the
holding effort across the travel before the first run, and compare it with what the robot measured.

Two mechanisms:

* :class:`Chain`: one to three joints in a row, each turning or sliding: a simple arm, a two-jointed
  arm, an arm on an elevator, a telescoping arm.
* :class:`FourBar`: a crank the motor turns, a coupler and a rocker, on a fixed ground link.

Conventions: the robot seen from its side, x forward and z up; a direction is an angle from +x toward
+z (counterclockwise); SI units (m, kg, rad, N, N m). A joint's reading ``q`` is what the robot's code
reports: radians for a turning joint, meters for a sliding one. Plain tuples, lists and dicts of
floats in and out, so a result goes straight to JSON. Standard library only.
"""

from __future__ import annotations

import math

G = 9.80665
TWO_PI = 2.0 * math.pi


def _wrap(a):
    """An angle brought into (-pi, pi]."""
    return a - TWO_PI * math.ceil((a - math.pi) / TWO_PI)


def _place(origin, angle, along, off=0.0):
    """The point `along` a direction from `origin` and `off` to the left of it."""
    c, s = math.cos(angle), math.sin(angle)
    return (origin[0] + along * c - off * s, origin[1] + along * s + off * c)


class Chain:
    """Joints in a row from a fixed base: each link starts where the one before it ended."""

    def __init__(self, base=(0.0, 0.0), joints=(), masses=()):
        joints = list(joints)
        if not 1 <= len(joints) <= 3:
            raise ValueError("a chain has 1 to 3 joints")
        self.base = (float(base[0]), float(base[1]))
        self.joints = []
        for i, j in enumerate(joints):
            kind, sign = j.get("kind"), j.get("sign", 1)
            if kind not in ("rotary", "linear"):
                raise ValueError(f"joint {i}: kind is 'rotary' or 'linear', not {kind!r}")
            if sign not in (1, -1):
                raise ValueError(f"joint {i}: sign is 1 or -1, not {sign!r}")
            # Either kind adds one fixed angle to the direction it inherits: a turning joint's zero,
            # a sliding joint's angle. Kept under one key so the geometry reads the same for both.
            self.joints.append({"name": str(j.get("name", f"joint{i + 1}")), "kind": kind, "sign": int(sign),
                                "length": float(j.get("length", 0.0)),
                                "turn": float(j.get("zero" if kind == "rotary" else "angle", 0.0))})
        self.masses = []
        for m in masses:
            link = m.get("joint", 0)
            if link not in range(len(self.joints)):
                raise ValueError(f"a mass rides on joint 0 to {len(self.joints) - 1}, not {link!r}")
            self.masses.append({"joint": int(link), "kg": float(m["kg"]), "along": float(m.get("along", 0.0)),
                                "off": float(m.get("off", 0.0)), "rides": bool(m.get("rides", False)),
                                "moi": float(m.get("moi", 0.0))})

    def _frames(self, q):
        """The readings as a list, each link as (start, direction, length), and the tip."""
        q = [float(q)] if isinstance(q, (int, float)) else [float(v) for v in q]
        if len(q) != len(self.joints):
            raise ValueError(f"{len(self.joints)} joints need {len(self.joints)} readings, not {len(q)}")
        start, angle, frames = self.base, 0.0, []
        for j, reading in zip(self.joints, q):
            turning = j["kind"] == "rotary"
            angle += j["turn"] + (j["sign"] * reading if turning else 0.0)
            length = j["length"] + (0.0 if turning else reading)
            frames.append((start, angle, length))
            start = _place(start, angle, length)
        return q, frames, start

    def pose(self, q):
        """Where the joints are: {"points": base then each link's end, "angles": each link's direction}.

        `q` is one reading per joint (a bare number will do for a single joint).
        """
        _, frames, tip = self._frames(q)
        return {"points": [f[0] for f in frames] + [tip], "angles": [f[1] for f in frames]}

    def segments(self, q):
        """Each link as a line to draw or to test against a keep-out: [{"name", "a", "b"}]."""
        p = self.pose(q)["points"]
        return [{"name": j["name"], "a": p[i], "b": p[i + 1]} for i, j in enumerate(self.joints)]

    def tip(self, q):
        """The end of the last link and its direction: (x, z, angle)."""
        _, frames, tip = self._frames(q)
        return (tip[0], tip[1], frames[-1][1])

    def _carried(self, q):
        """The links' frames, and each mass as (link, point, kg, moi, moved by its own slide)."""
        q, frames, _ = self._frames(q)
        out = []
        for m in self.masses:
            link = m["joint"]
            slides = m["rides"] and self.joints[link]["kind"] == "linear"
            point = _place(frames[link][0], frames[link][1], m["along"] + (q[link] if slides else 0.0), m["off"])
            out.append((link, point, m["kg"], m["moi"], slides))
        return frames, out

    def mass_points(self, q):
        """Where each mass is: [(x, z, kg)]."""
        return [(p[0], p[1], kg) for _, p, kg, _, _ in self._carried(q)[1]]

    def center_of_mass(self, q):
        """(x, z, total kg) of everything the chain carries; the base when it carries nothing."""
        pts = self.mass_points(q)
        total = sum(kg for _, _, kg in pts)
        if total <= 0:
            return (self.base[0], self.base[1], 0.0)
        return (sum(x * kg for x, _, kg in pts) / total, sum(z * kg for _, z, kg in pts) / total, total)

    def _motion(self, q):
        """How each mass moves per unit of each joint: [(kg, moi, [(dx, dz, dphi) for each joint])]."""
        frames, carried = self._carried(q)
        out = []
        for link, p, kg, moi, slides in carried:
            rates = []
            for i, j in enumerate(self.joints):
                start, angle, _ = frames[i]
                if i > link or (j["kind"] == "linear" and i == link and not slides):
                    # A joint further out, or a slide whose fixed part carries this mass, leaves it where it is.
                    rates.append((0.0, 0.0, 0.0))
                elif j["kind"] == "rotary":
                    # Everything past a turning joint swings about it as one rigid piece.
                    rates.append((-j["sign"] * (p[1] - start[1]), j["sign"] * (p[0] - start[0]), float(j["sign"])))
                else:
                    rates.append((math.cos(angle), math.sin(angle), 0.0))
            out.append((kg, moi, rates))
        return out

    def hold(self, q):
        """What each joint's actuator supplies to hold everything still against gravity.

        N m for a turning joint, N for a sliding one; positive pushes toward a larger reading.
        """
        motion = self._motion(q)
        return [G * sum(kg * rates[i][1] for kg, _, rates in motion) for i in range(len(self.joints))]

    def inertia(self, q):
        """The mass matrix at q (kg m^2, kg m and kg entries by joint kind), as a list of rows."""
        motion, n = self._motion(q), len(self.joints)
        return [[sum(kg * (r[i][0] * r[j][0] + r[i][1] * r[j][1]) + moi * r[i][2] * r[j][2] for kg, moi, r in motion)
                 for j in range(n)] for i in range(n)]

    def _two_turning(self):
        if [j["kind"] for j in self.joints] != ["rotary", "rotary"] or min(j["length"] for j in self.joints) <= 0:
            raise ValueError("only for two turning joints, each with a length")
        return self.joints[0]["length"], self.joints[1]["length"]

    def reach(self):
        """(shortest, longest) distance from the base the tip of a two-jointed arm can be."""
        l1, l2 = self._two_turning()
        return (abs(l1 - l2), l1 + l2)

    def inverse(self, x, z, elbow=1):
        """The readings (q1, q2) of a two-jointed arm that put its tip at (x, z), or None out of reach.

        `elbow` picks between the two answers: +1 bends the second link counterclockwise from the
        first, -1 clockwise. Readings come back within (-pi, pi].
        """
        l1, l2 = self._two_turning()
        first, second = self.joints
        dx, dz = x - self.base[0], z - self.base[1]
        cos_bend = (dx * dx + dz * dz - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)
        if abs(cos_bend) > 1.0 + 1e-9:
            return None
        bend = (1 if elbow >= 0 else -1) * math.acos(max(-1.0, min(1.0, cos_bend)))
        lead = math.atan2(dz, dx) - math.atan2(l2 * math.sin(bend), l1 + l2 * math.cos(bend))
        return (_wrap(first["sign"] * (lead - first["turn"])), _wrap(second["sign"] * (bend - second["turn"])))


class FourBar:
    """A crank the motor turns about A, a coupler from B to C, and a rocker that turns about D.

    A fixed `branch` is one of the two ways the links close. Where the coupler and the rocker fall into
    line (`transmission` at 0 or 180) the two ways meet, and a real linkage can leave by either one: a
    parallelogram does this where its crank lines up with the ground, and carries on crossed over.
    """

    LINKS = ("crank", "coupler", "rocker")

    def __init__(self, crank, coupler, rocker, ground, base=(0.0, 0.0), zero=0.0, sign=1, branch=1, masses=()):
        self.crank, self.coupler, self.rocker = float(crank), float(coupler), float(rocker)
        self.ground = (float(ground[0]), float(ground[1]))
        if min(self.crank, self.coupler, self.rocker, math.hypot(*self.ground)) <= 0:
            raise ValueError("every link of a four-bar, the ground too, needs a length above zero")
        if sign not in (1, -1) or branch not in (1, -1):
            raise ValueError("sign and branch are each 1 or -1")
        self.base, self.zero = (float(base[0]), float(base[1])), float(zero)
        self.sign, self.branch = int(sign), int(branch)
        self.masses = []
        for m in masses:
            self._known(m.get("link"))
            self.masses.append({"link": m["link"], "kg": float(m["kg"]), "along": float(m.get("along", 0.0)),
                                "off": float(m.get("off", 0.0)), "moi": float(m.get("moi", 0.0))})
        self._travels = {}

    def _known(self, link):
        if link not in self.LINKS:
            raise ValueError(f"link is one of {', '.join(self.LINKS)}, not {link!r}")

    def _gap(self, q):
        """The crank's direction, its end B, and the vector and distance from B to the rocker's pivot D."""
        angle = self.zero + self.sign * q
        b = _place(self.base, angle, self.crank)
        ex, ez = self.base[0] + self.ground[0] - b[0], self.base[1] + self.ground[1] - b[1]
        return angle, b, ex, ez, math.hypot(ex, ez)

    def _fits(self, dist):
        # The coupler and the rocker span B to D only between their difference and their sum. The
        # slack keeps a parallelogram, which touches both ends of that range exactly, from flickering.
        slack = 1e-12 * (self.coupler + self.rocker)
        return slack < dist and abs(self.coupler - self.rocker) - slack <= dist <= self.coupler + self.rocker + slack

    def solve(self, q):
        """The four pivots and the three moving links' directions at q, or None when it cannot close."""
        angle, b, ex, ez, dist = self._gap(q)
        if not self._fits(dist):
            return None
        # C is where a circle of the coupler's length about B meets one of the rocker's length about D.
        along = (dist * dist + self.coupler ** 2 - self.rocker ** 2) / (2.0 * dist)
        side = self.branch * math.sqrt(max(0.0, self.coupler ** 2 - along * along))
        c = (b[0] + (along * ex - side * ez) / dist, b[1] + (along * ez + side * ex) / dist)
        d = (b[0] + ex, b[1] + ez)
        return {"A": self.base, "B": b, "C": c, "D": d, "crank": angle,
                "coupler": math.atan2(c[1] - b[1], c[0] - b[0]), "rocker": math.atan2(c[1] - d[1], c[0] - d[0])}

    def _edge(self, inside, outside):
        """The last reading that still closes, between one that does and one that does not."""
        while abs(inside - outside) > 1e-9:
            mid = 0.5 * (inside + outside)
            if self._fits(self._gap(mid)[4]):
                inside = mid
            else:
                outside = mid
        return inside

    def travel(self, lo=-math.pi, hi=math.pi, n=3601):
        """The stretches of q inside [lo, hi] where the linkage closes: [(q_lo, q_hi)]."""
        key = (lo, hi, n)
        if key not in self._travels:
            n = max(2, int(n))
            qs = [lo + (hi - lo) * i / (n - 1) for i in range(n - 1)] + [hi]
            ok = [self._fits(self._gap(q)[4]) for q in qs]
            out, start = [], None
            for i in range(n):
                if not ok[i]:
                    continue
                if start is None:
                    start = qs[i] if i == 0 else self._edge(qs[i], qs[i - 1])
                if i == n - 1 or not ok[i + 1]:
                    out.append((start, qs[i] if i == n - 1 else self._edge(qs[i], qs[i + 1])))
                    start = None
            self._travels[key] = out
        return list(self._travels[key])

    def _stretches(self):
        """The travel over one turn, with a stretch cut in two at q = +-pi joined back into one."""
        t = self.travel()
        if len(t) > 1 and t[0][0] <= -math.pi + 1e-9 and t[-1][1] >= math.pi - 1e-9:
            t = t[1:-1] + [(t[-1][0], t[0][1] + TWO_PI)]
        return t

    def output(self, q, link="rocker"):
        """A link's direction at q, followed along the travel so it never jumps by a full turn.

        It starts from the direction's value within (-pi, pi] at the middle of the stretch of travel
        that holds q, so two readings in one stretch can be subtracted. None outside the travel.
        """
        self._known(link)
        if self.solve(q) is None:
            return None
        if link == "crank":
            return self.zero + self.sign * q
        start = q
        for lo, hi in self._stretches():
            if hi - lo >= TWO_PI - 1e-9:
                # It turns all the way round: follow it from the middle however many turns q is away.
                start = 0.5 * (lo + hi)
                break
            shifted = q + TWO_PI * math.ceil((lo - q - 1e-6) / TWO_PI)
            if shifted <= hi + 1e-6:
                q, start = shifted, 0.5 * (lo + hi)
                break
        # Steps short enough that the link turns well under half a turn in each, even near a toggle.
        steps = max(1, math.ceil(abs(q - start) / 0.05))
        angle = self.solve(start)[link]
        for i in range(1, steps + 1):
            s = self.solve(start + (q - start) * i / steps)
            if s is not None:
                angle += _wrap(s[link] - angle)
        return angle

    def _rates(self, s):
        """d(direction)/dq of the crank, coupler and rocker, or None at a toggle, where they have no limit."""
        t2, t3, t4 = s["crank"], s["coupler"], s["rocker"]
        lock = math.sin(t4 - t3)
        # Not an exact zero: the square root that places C turns rounding into an angle of about 1e-8.
        if abs(lock) < 1e-7:
            return None
        # From the loop A-B-C-D staying closed as the crank turns: B's motion, taken along the rocker and
        # along the coupler in turn, leaves one unknown each.
        w2 = float(self.sign)
        return (w2, -self.crank * w2 * math.sin(t4 - t2) / (self.coupler * lock),
                -self.crank * w2 * math.sin(t3 - t2) / (self.rocker * lock))

    def ratio(self, q, link="rocker"):
        """d(output)/dq: how fast a link turns per unit of crank reading. None outside the travel or at a toggle."""
        self._known(link)
        s = self.solve(q)
        rates = self._rates(s) if s else None
        return rates[self.LINKS.index(link)] if rates else None

    def transmission(self, q):
        """The angle between the coupler and the rocker at C, 0 to 180 degrees; None outside the travel.

        90 passes the motor's push on best; near 0 or 180 is a toggle, where the linkage locks or flips.
        """
        dist = self._gap(q)[4]
        if not self._fits(dist):
            return None
        cos_c = (self.coupler ** 2 + self.rocker ** 2 - dist * dist) / (2.0 * self.coupler * self.rocker)
        return math.degrees(math.acos(max(-1.0, min(1.0, cos_c))))

    def segments(self, q):
        """The crank, coupler, rocker and ground as lines: [{"name", "a", "b"}]; None outside the travel."""
        s = self.solve(q)
        if s is None:
            return None
        return [{"name": "crank", "a": s["A"], "b": s["B"]}, {"name": "coupler", "a": s["B"], "b": s["C"]},
                {"name": "rocker", "a": s["D"], "b": s["C"]}, {"name": "ground", "a": s["A"], "b": s["D"]}]

    def _carried(self, s):
        """Each mass as (link, point, kg, moi): the crank's from A, the coupler's from B, the rocker's from D."""
        starts = {"crank": s["A"], "coupler": s["B"], "rocker": s["D"]}
        return [(m["link"], _place(starts[m["link"]], s[m["link"]], m["along"], m["off"]), m["kg"], m["moi"])
                for m in self.masses]

    def mass_points(self, q):
        """Where each mass is: [(x, z, kg)]; None outside the travel."""
        s = self.solve(q)
        return None if s is None else [(p[0], p[1], kg) for _, p, kg, _ in self._carried(s)]

    def _motion(self, q):
        """How each mass moves per unit of crank reading: [(kg, moi, dx, dz, dphi)], or None."""
        s = self.solve(q)
        rates = self._rates(s) if s else None
        if rates is None:
            return None
        w2, w3, w4 = rates
        a, b, d = s["A"], s["B"], s["D"]
        out = []
        for link, p, kg, moi in self._carried(s):
            if link == "crank":
                out.append((kg, moi, -w2 * (p[1] - a[1]), w2 * (p[0] - a[0]), w2))
            elif link == "rocker":
                out.append((kg, moi, -w4 * (p[1] - d[1]), w4 * (p[0] - d[0]), w4))
            else:
                # The coupler is carried along by B and turns about it at its own rate.
                out.append((kg, moi, -w2 * (b[1] - a[1]) - w3 * (p[1] - b[1]),
                            w2 * (b[0] - a[0]) + w3 * (p[0] - b[0]), w3))
        return out

    def hold(self, q):
        """The torque at the crank (N m) that holds the linkage still against gravity.

        Positive turns toward a larger reading. None outside the travel or at a toggle.
        """
        motion = self._motion(q)
        return None if motion is None else G * sum(kg * dz for kg, _, _, dz, _ in motion)

    def inertia(self, q):
        """Everything's inertia as the crank feels it (kg m^2); None outside the travel or at a toggle."""
        motion = self._motion(q)
        if motion is None:
            return None
        return sum(kg * (dx * dx + dz * dz) + moi * w * w for kg, moi, dx, dz, w in motion)

    def is_parallelogram(self, tol=1e-6):
        """True when the crank matches the rocker and the coupler matches the ground, so the coupler never tilts."""
        return abs(self.crank - self.rocker) <= tol and abs(self.coupler - math.hypot(*self.ground)) <= tol


def gravity_table(mech, lo, hi, n=33, joint=0, others=None):
    """The holding effort across a sweep of one reading: [(q, hold)].

    For a :class:`FourBar`, the crank's torque, skipping readings where there is none (outside its
    travel, or on a toggle); close to a toggle the torque is real but very large. For a
    :class:`Chain`, joint `joint`'s effort with the rest held at `others`: either a reading for every
    joint (the swept one's is ignored) or just the other joints' readings in order.
    """
    n = max(1, int(n))
    qs = [lo + (hi - lo) * i / (n - 1) for i in range(n - 1)] + [hi if n > 1 else lo]
    if isinstance(mech, FourBar):
        return [(q, effort) for q, effort in ((q, mech.hold(q)) for q in qs) if effort is not None]
    count = len(mech.joints)
    if joint not in range(count):
        raise ValueError(f"joint is 0 to {count - 1}, not {joint!r}")
    fixed = [float(v) for v in others] if others is not None else []
    if len(fixed) == count - 1:
        fixed.insert(joint, 0.0)
    if len(fixed) != count:
        raise ValueError("others: a reading for each of the other joints")
    out = []
    for q in qs:
        fixed[joint] = q
        out.append((q, mech.hold(fixed)[joint]))
    return out
