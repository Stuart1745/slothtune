// Live's Steering sensors ratio and Gyro check (decision 115), as pure functions of live frames so
// they can be tested without a page (tests/test_livecheck.py runs them in Node).
//
// Steering sensors: once a module has turned 20° (the hand check's min_travel), motor degrees per
// module degree: 1.00 within 0.03 (session.py), near -1 the steering motor is inverted, anything
// else the steering gear ratio.
//
// Gyro check, from the heading (counter-clockwise positive, as YAGSL and the hand check read it):
//  * Spinning on its wheels: the gyro's turn rate against the rate the wheels imply, from each
//    module's speed, angle and location; 0.90-1.05 is right, negative is an inverted gyro (advisor's
//    spin check), below 0.05 rad/s it isn't judged.
//  * Turned by hand 20° or more: heading UP is right for a counter-clockwise turn. DOWN is "check
//    it", not "wrong": the tool can't know which way the person turned it. A turn made in two
//    pushes still counts; the count starts over after 5 s still.
//  * Sitting still: drift over a minute, 0.5° at most (diagnose.py, field-relative).
// Frames more than half a second apart (the tab was hidden, the link dropped) start over: what
// happened in between was never seen.
"use strict";

const LiveCheck = (() => {
  const GAP_S = 0.5, TURN_DEG = 20, RATIO_TOL = 0.03;
  const SPIN_MIN = 0.05 * 180 / Math.PI, SPIN_LO = 0.90, SPIN_HI = 1.05;
  const DRIFT_S = 60, DRIFT_MAX = 0.5, SETTLE_S = 2, FORGET_S = 5;
  const verdict = (state, text) => ({ state, text });

  // One module's steering sensors: update(abs°, motor°, t) gives motor°/module° once it has turned
  // TURN_DEG, or the last one, or null.
  function sensors() {
    const s = { pa: NaN, pm: NaN, t: null, sa: 0, sm: 0, ratio: null };
    return {
      update(abs, motor, t) {
        const fresh = s.t == null || t - s.t > GAP_S;
        if (!fresh && [abs, motor, s.pa, s.pm].every(Number.isFinite)) {
          s.sa += wrap180(abs - s.pa);
          s.sm += motor - s.pm;
          if (Math.abs(s.sa) >= TURN_DEG) { s.ratio = s.sm / s.sa; s.sa = 0; s.sm = 0; }
        } else if (fresh) {
          s.sa = 0; s.sm = 0;
        }
        s.pa = abs; s.pm = motor; s.t = t;
        return s.ratio;
      },
    };
  }
  function ratioState(r) {
    if (r == null || !Number.isFinite(r)) return null;
    return r < 0 ? "bad" : Math.abs(r - 1) <= RATIO_TOL ? "ok" : "warn";
  }

  // The rate the wheels turn the robot, °/s, from each module's speed (m/s), angle (° CCW from
  // forward) and location ([x forward, y left] m): least squares over the four; NaN when not moving.
  function wheelsTurnRate(v, steer, locs) {
    let num = 0, den = 0, moving = false;
    for (let i = 0; i < (locs || []).length; i++) {
      const a = steer[i] * Math.PI / 180, [x, y] = locs[i];
      if (!Number.isFinite(v[i]) || !Number.isFinite(a)) return NaN;
      if (Math.abs(v[i]) > 0.1) moving = true;
      num += x * v[i] * Math.sin(a) - y * v[i] * Math.cos(a);
      den += x * x + y * y;
    }
    return moving && den > 0 ? (num / den) * 180 / Math.PI : NaN;
  }

  // The gyro check: update(heading°, t, wheelsRate°/s or NaN) gives {state, text}.
  function gyro() {
    const g = {};
    const reset = () => Object.assign(g, { h: null, t: null, net: 0, quiet: 0, drift0: null, driftT: null, last: null, sg: 0, sw: 0 });
    reset();
    return {
      reset,
      update(h, t, w) {
        if (!Number.isFinite(h)) return verdict("idle", "no heading");
        if (g.t == null || t - g.t > GAP_S) {
          const last = g.last;
          reset();
          g.h = h; g.t = t; g.last = last;
          return g.last || verdict("idle", "watching");
        }
        const dt = t - g.t, dh = wrap180(h - g.h);
        g.h = h; g.t = t;
        const rate = dt > 0 ? dh / dt : 0, k = Math.min(1, dt / 0.5);
        if (Number.isFinite(w) && Math.abs(w) > SPIN_MIN) {
          g.sg += (rate - g.sg) * k; g.sw += (w - g.sw) * k;
          g.net = 0; g.quiet = 0; g.drift0 = null;
          const r = g.sg / g.sw;
          g.last = verdict(r < 0 ? "bad" : r >= SPIN_LO && r <= SPIN_HI ? "ok" : "warn", `${fmt(r * 100, 0)}% of wheels`);
          return g.last;
        }
        g.sg = g.sw = 0;
        const still = Math.abs(rate) < 1;
        g.quiet = still ? g.quiet + dt : 0;
        g.net += dh;
        if (Math.abs(g.net) >= TURN_DEG) {
          g.last = g.net > 0 ? verdict("ok", `UP ${fmt(g.net, 0)}°`) : verdict("warn", `DOWN ${fmt(-g.net, 0)}°`);
          if (g.quiet > FORGET_S) { g.net = 0; g.drift0 = null; }   // still again: ready for the next turn
          return g.last;
        }
        if (!still) { g.drift0 = null; return g.last || verdict("idle", "turning"); }
        if (g.quiet < SETTLE_S) return g.last || verdict("idle", `still ${fmt(g.quiet, 0)} s`);
        if (g.drift0 == null) { g.drift0 = g.net; g.driftT = t; }
        const drift = g.net - g.drift0, s = t - g.driftT;
        if (s >= DRIFT_S) {
          g.last = verdict(Math.abs(drift) <= DRIFT_MAX ? "ok" : "bad", `drift ${signed(drift, 1)}°/min`);
          g.drift0 = g.net; g.driftT = t;
          return g.last;
        }
        return g.last || verdict("idle", `still ${fmt(g.quiet, 0)} s, ${signed(drift, 1)}°`);
      },
    };
  }

  return { sensors, ratioState, wheelsTurnRate, gyro, TURN_DEG, RATIO_TOL, SPIN_LO, SPIN_HI, DRIFT_MAX };
})();
