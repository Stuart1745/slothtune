// Trainers: small simulators inside the Learn lessons. A student drags a slider (a gain, a delay, a
// loop rate, a noise level) and the response redraws at once, so each idea in the lesson can be tried
// rather than only read. Learn.article() puts <div class="trainer" data-trainer="NAME"> in a lesson
// that names a trainer; the side drawer and the Learn tab call Trainers.mount(root) after each render.
//
// Ported from the Python examples in Tyler Veness, Controls Engineering in FRC
// (https://github.com/calcmogul/controls-engineering-in-frc).
// Changes: ported to JavaScript, REV motor presets, interactive controls, display in the units FRC
// students use (rpm, in, ft/s). The plants, controllers and data are the book's; any error is ours.
// Scripts ported: p_controller_ss_error.py, pi_controller_ss_error*.py, flywheel.py, elevator.py,
// pd_controller.py, *_time_delay.py, motion_profiles.py, snippets/trapezoid_profile.py,
// snippets/s_curve_profile.py, zoh.py, sampling_simulation.py, discretization_methods.py,
// kalman_filter.py, kalman_smoother.py, pose_estimation_comparison.py, pid_responses.py,
// aliasing.py, configuration_spaces.py, flywheel_mpc.py (with bookutil/linear_mpc.py),
// figs/dc_motor_first_order.py and figs/dc_motor_second_order.py.
//
// Copyright 2017 Tyler Veness
//
// Redistribution and use in source and binary forms, with or without modification, are permitted
// provided that the following conditions are met:
//
// 1. Redistributions of source code must retain the above copyright notice, this list of conditions
//    and the following disclaimer.
//
// 2. Redistributions in binary form must reproduce the above copyright notice, this list of
//    conditions and the following disclaimer in the documentation and/or other materials provided
//    with the distribution.
//
// 3. Neither the name of the copyright holder nor the names of its contributors may be used to
//    endorse or promote products derived from this software without specific prior written
//    permission.
//
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR
// IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND
// FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR
// CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
// DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
// DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER
// IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT
// OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

const Trainers = (() => {
  "use strict";

  // ================================================================ math toolkit (the book's C0)
  const RPM = 60 / (2 * Math.PI), IN = 39.3701, FT = 3.28084;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const eye = n => Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)));
  const T = A => A[0].map((_, j) => A.map(r => r[j]));
  const mul = (A, B) => A.map(r => B[0].map((_, j) => r.reduce((s, v, k) => s + v * B[k][j], 0)));
  const add = (A, B) => A.map((r, i) => r.map((v, j) => v + B[i][j]));
  const sub = (A, B) => A.map((r, i) => r.map((v, j) => v - B[i][j]));
  const scale = (A, s) => A.map(r => r.map(v => v * s));
  const col = v => v.map(x => [x]);
  const flat = A => A.map(r => r[0]);
  function inv(A) {                      // row reduction with partial pivoting
    const n = A.length, M = A.map((r, i) => r.concat(eye(n)[i]));
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      [M[c], M[p]] = [M[p], M[c]];
      const d = M[c][c];
      for (let j = 0; j < 2 * n; j++) M[c][j] /= d;
      for (let r = 0; r < n; r++) if (r !== c) {
        const f = M[r][c];
        for (let j = 0; j < 2 * n; j++) M[r][j] -= f * M[c][j];
      }
    }
    return M.map(r => r.slice(n));
  }
  const norm = A => Math.sqrt(A.reduce((s, r) => s + r.reduce((t, v) => t + v * v, 0), 0));

  // A DC motor from its datasheet (12 V): resistance, torque per amp, speed per volt (rad/s per V),
  // with n motors sharing one gearbox (n times the stall and free current).
  function motor(m, n = 1) {
    const R = 12 / (n * m.stallA), Kt = m.stallNm / m.stallA;
    const Kv = (m.freeRpm / RPM) / (12 - R * n * m.freeA);
    return { R, Kt, Kv };
  }
  // REV's published figures (revspecs.py). The book's own examples use motors of other makes; their
  // numbers are kept as "the book's example" so a run matches its figures.
  const REV = {
    "NEO V1.1": { stallNm: 2.6, stallA: 105, freeA: 1.8, freeRpm: 5676 },
    "NEO 2.0": { stallNm: 3.75, stallA: 150, freeA: 1.8, freeRpm: 5676 },
    "NEO Vortex": { stallNm: 3.6, stallA: 211, freeA: 3.6, freeRpm: 6784 },
    "NEO 550": { stallNm: 0.97, stallA: 100, freeA: 1.4, freeRpm: 11000 },
  };
  const BOOK_FLY_MOTOR = { stallNm: 0.71, stallA: 134, freeA: 0.7, freeRpm: 18730 };  // the book's flywheel example
  const BOOK_ELEV_MOTOR = { stallNm: 2.42, stallA: 133, freeA: 2.7, freeRpm: 5310 };  // the book's elevator example

  // Plants: dx/dt = a x + b u (speed), or [[0,1],[0,a]] x + [0,b] u (position, speed).
  function flywheelPlant(m, n, J, G) {
    const { R, Kt, Kv } = motor(m, n);
    return { a: -G * G * Kt / (Kv * R * J), b: G * Kt / (R * J) };
  }
  function elevatorPlant(m, n, mass, r, G) {
    const { R, Kt, Kv } = motor(m, n);
    return { a: -G * G * Kt / (R * r * r * mass * Kv), b: G * Kt / (R * r * mass) };
  }

  // Zero-order-hold discretization, closed form.
  function zoh1(a, b, dt) {
    const Ad = Math.exp(a * dt);
    return { Ad, Bd: Math.abs(a) < 1e-12 ? b * dt : b * (Ad - 1) / a };
  }
  function zohPos(a, b, dt) {
    const e = Math.exp(a * dt);
    const g = Math.abs(a) < 1e-12 ? dt : (e - 1) / a;
    return { Ad: [[1, g], [0, e]], Bd: [[Math.abs(a) < 1e-12 ? b * dt * dt / 2 : b * (g - dt) / a], [b * g]] };
  }
  // The other ways to turn A, B into a step (the book's discretization comparison).
  function discretize(A, B, dt, method) {
    const n = A.length, I = eye(n);
    if (method === "euler") return { Ad: add(I, scale(A, dt)), Bd: scale(B, dt) };
    if (method === "backward") { const W = inv(sub(I, scale(A, dt))); return { Ad: W, Bd: mul(W, scale(B, dt)) }; }
    if (method === "bilinear") {
      const W = inv(sub(I, scale(A, dt / 2)));
      return { Ad: mul(W, add(I, scale(A, dt / 2))), Bd: mul(W, scale(B, dt)) };
    }
    const z = zohPos(A[1][1], B[1][0], dt);      // zoh, for the [[0,1],[0,a]] position plants used here
    return z;
  }

  // The discrete algebraic Riccati equation by the structure-preserving doubling algorithm: it
  // converges in a few dozen steps where plain iteration at a 1 ms period takes many thousands.
  function dare(A, B, Q, R) {
    const n = A.length, I = eye(n);
    let Ak = A, Gk = mul(mul(B, inv(R)), T(B)), Hk = Q;
    for (let i = 0; i < 200; i++) {
      const Wi = inv(add(I, mul(Gk, Hk)));
      const A1 = mul(mul(Ak, Wi), Ak);
      const G1 = add(Gk, mul(mul(mul(Ak, Wi), Gk), T(Ak)));
      const H1 = add(Hk, mul(mul(mul(T(Ak), Hk), Wi), Ak));
      const done = norm(sub(H1, Hk)) <= 1e-12 * Math.max(1, norm(H1));
      Ak = A1; Gk = G1; Hk = H1;
      if (done) break;
    }
    return Hk;
  }
  // LQR with Bryson's rule: Q = diag(1/q^2), R = diag(1/r^2); an infinite q costs nothing. u = K (r - x).
  function lqr(Ad, Bd, qs, rs) {
    const Q = qs.map((q, i) => qs.map((_, j) => (i === j && isFinite(q) ? 1 / (q * q) : 0)));
    const R = rs.map((r, i) => rs.map((_, j) => (i === j ? 1 / (r * r) : 0)));
    const P = dare(Ad, Bd, Q, R);
    const BtP = mul(T(Bd), P);
    return mul(inv(add(R, mul(BtP, Bd))), mul(BtP, Ad));
  }
  // Plant inversion feedforward, one input: u = pinv(B) (r_next - A r).
  function plantInv(Ad, Bd, r, rNext) {
    const d = sub(col(rNext), mul(Ad, col(r)));
    const bb = Bd.reduce((s, x) => s + x[0] * x[0], 0);
    return Bd.reduce((s, x, i) => s + x[0] * d[i][0], 0) / bb;
  }
  function rk4(f, x, dt) {
    const k1 = f(x), k2 = f(x.map((v, i) => v + dt / 2 * k1[i]));
    const k3 = f(x.map((v, i) => v + dt / 2 * k2[i])), k4 = f(x.map((v, i) => v + dt * k3[i]));
    return x.map((v, i) => v + dt / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]));
  }
  // The pose exponential: where a short arc of length dd turning dth ends, in the robot's own frame.
  function twist(dd, dth) {
    let s, c;
    if (Math.abs(dth) < 1e-9) { s = 1 - dth * dth / 6; c = dth / 2; } else { s = Math.sin(dth) / dth; c = (1 - Math.cos(dth)) / dth; }
    return [dd * s, dd * c];
  }

  // The book's profile generators (snippets/trapezoid_profile.py, s_curve_profile.py), line for line.
  function trapezoidProfile(maxV, timeToMaxV, dt, goal) {
    const t = [0], x = [0], v = [0], a = [0];
    const acc = maxV / timeToMaxV;
    const timeAtMaxV = goal / maxV - timeToMaxV;
    let ttm = timeToMaxV, timeFromMaxV, timeTotal, profMaxV;
    if (maxV * timeToMaxV > goal) {
      ttm = Math.sqrt(goal / acc); timeFromMaxV = ttm; timeTotal = 2 * ttm; profMaxV = acc * ttm;
    } else {
      timeFromMaxV = ttm + timeAtMaxV; timeTotal = timeFromMaxV + ttm; profMaxV = maxV;
    }
    while (t[t.length - 1] < timeTotal) {
      const tt = t[t.length - 1] + dt;
      t.push(tt);
      if (tt < ttm) { a.push(acc); v.push(acc * tt); }
      else if (tt < timeFromMaxV) { a.push(0); v.push(profMaxV); }
      else if (tt < timeTotal) { a.push(-acc); v.push(profMaxV - acc * (tt - timeFromMaxV)); }
      else { a.push(0); v.push(0); }
      x.push(x[x.length - 1] + v[v.length - 1] * dt);
    }
    return { t, x, v, a, total: timeTotal };
  }
  function sCurveProfile(maxV, maxA, timeToMaxA, dt, goal) {
    const t = [0], x = [0], v = [0], a = [0];
    const j = maxA / timeToMaxA;
    const short = maxV * (timeToMaxA + maxV / maxA) > goal;
    // A short move peaks at v where v (v / maxA + timeToMaxA) = goal. The book's snippet has
    // -0.75 t^2 under the root, which stops short of the goal; +0.25 t^2 is the root of that equation.
    const profMaxV = short ? maxA * (Math.sqrt(goal / maxA + 0.25 * timeToMaxA ** 2) - 0.5 * timeToMaxA) : maxV;
    const t2 = profMaxV / maxA, t3 = t2 + timeToMaxA;
    const t4 = short ? t3 : goal / profMaxV;
    const t5 = t4 + timeToMaxA, t6 = t4 + t2, t7 = t6 + timeToMaxA;
    while (t[t.length - 1] < t7) {
      const tt = t[t.length - 1] + dt;
      t.push(tt);
      if (tt < timeToMaxA) { a.push(j * tt); v.push(0.5 * j * tt ** 2); }
      else if (tt < t2) { a.push(maxA); v.push(maxA * (tt - 0.5 * timeToMaxA)); }
      else if (tt < t3) { a.push(maxA - j * (tt - t2)); v.push(maxA * (tt - 0.5 * timeToMaxA) - 0.5 * j * (tt - t2) ** 2); }
      else if (tt < t4) { a.push(0); v.push(profMaxV); }
      else if (tt < t5) { a.push(-j * (tt - t4)); v.push(profMaxV - 0.5 * j * (tt - t4) ** 2); }
      else if (tt < t6) { a.push(-maxA); v.push(maxA * (t2 + t5 - tt - 0.5 * timeToMaxA)); }
      else if (tt < t7) { a.push(-maxA + j * (tt - t6)); v.push(maxA * (t2 + t5 - tt - 0.5 * timeToMaxA) + 0.5 * j * (tt - t6) ** 2); }
      else { a.push(0); v.push(0); }
      x.push(x[x.length - 1] + v[v.length - 1] * dt);
    }
    return { t, x, v, a, total: t7 };
  }

  // The book's step test: 0, the step from 0.1 s, back to 0 at 5.1 s.
  const stepRef = (t, size) => (t < 0.1 ? 0 : t < 5.1 ? size : 0);
  const range = (t0, t1, dt) => { const out = []; for (let k = 0; t0 + k * dt < t1 - 1e-12; k++) out.push(t0 + k * dt); return out; };
  function settle(t, y, goal, band, from) {           // last time it left the band, after `from`
    let last = null;
    for (let i = 0; i < t.length; i++) if (t[i] >= from && Math.abs(y[i] - goal) > band) last = t[i];
    return last == null ? 0 : last - from;
  }

  // ================================================================ the simulations (pure: tested under node)

  // 1. kI or feedforward? (p_controller_ss_error.py, pi_controller_ss_error*.py)
  function flyPlant(preset) {
    return preset === "vortex" ? flywheelPlant(REV["NEO Vortex"], 1, 0.002, 1)
      : flywheelPlant(BOOK_FLY_MOTOR, 1, 0.00032, 12 / 18);
  }
  function kiFF(p) {
    const dt = 0.005, pl = flyPlant(p.preset), { Ad, Bd } = zoh1(pl.a, pl.b, dt);
    const top = pl.b * 12 / -pl.a, R = (p.target / 100) * top;
    const t = range(0, 10.2, dt), r = t.map(x => stepRef(x, R));
    const out = { t, r, x: [], u: [], uff: [], up: [], ui: [] };
    let x = 0, u = 0, s = 0;
    for (let k = 0; k < t.length; k++) {
      const rk = r[k], rn = r[Math.min(k + 1, t.length - 1)];
      x = Ad * x + Bd * u;
      const e = rk - x;
      s = s + e * dt;
      if (p.clamp && p.ki > 0) s = clamp(s, -12 / p.ki, 12 / p.ki);
      const uff = p.ff ? (rn - Ad * rk) / Bd : 0;
      u = clamp(uff + p.kp * e + p.ki * s, -12, 12);
      out.x.push(x); out.u.push(u); out.uff.push(uff); out.up.push(p.kp * e); out.ui.push(p.ki * s);
    }
    const at = Math.round(5.0 / dt);
    const on = out.x.slice(Math.round(0.1 / dt), Math.round(5.1 / dt));
    out.R = R;
    out.leftoverPct = (R - out.x[at]) / R * 100;
    out.overshootPct = Math.max(0, (Math.max(...on) - R) / R * 100);
    out.settle = settle(t.slice(0, Math.round(5.1 / dt)), out.x, R, 0.02 * R, 0.1);
    out.lqrK = lqr([[Ad]], [[Bd]], [200], [12])[0][0];
    return out;
  }
  const kiDefaultKp = preset => { const pl = flyPlant(preset), z = zoh1(pl.a, pl.b, 0.005); return lqr([[z.Ad]], [[z.Bd]], [200], [12])[0][0]; };

  // 2. Delay vs gain (flywheel_time_delay.py, drivetrain_time_delay.py)
  const DELAY_PLANTS = {
    flywheel: { kV: 0.011, kA: 0.005515, q: 80, r: 12, step: 510, unit: "rpm", k: RPM, label: "Speed (rpm)" },
    drive: { kV: 3.02, kA: 0.642, q: 0.2, r: 7, step: 2, unit: "ft/s", k: FT, label: "Speed (ft/s)" },
  };
  function delayGain(p) {
    const P = DELAY_PLANTS[p.plant], dt = 0.001;
    const { Ad, Bd } = zoh1(-P.kV / P.kA, 1 / P.kA, dt);
    const K = lqr([[Ad]], [[Bd]], [P.q / p.aggr], [P.r])[0][0];
    const N = Math.round(p.delayMs / 1000 / dt);
    const Kc = K * Math.pow(Ad - Bd * K, N);
    const Ku = p.comp ? Kc : K;
    const t = range(0, 6.2, dt), r = t.map(x => stepRef(x, P.step));
    const buf = Array(N).fill(0);
    const out = { t, r, x: [], ucmd: [], uapp: [], K, Kc, N };
    let x = 0, u = 0;
    for (let k = 0; k < t.length; k++) {
      const bump = p.bump && t[k] >= 3 && t[k] < 3.05 ? -3 : 0;
      x = Ad * x + Bd * (u + bump);
      const rk = r[k], rn = r[Math.min(k + 1, t.length - 1)];
      const cmd = clamp((rn - Ad * rk) / Bd + Ku * (rk - x), -12, 12);
      buf.push(cmd);
      u = buf.shift();
      out.x.push(x); out.ucmd.push(cmd); out.uapp.push(u);
    }
    const on = out.x.slice(Math.round(0.1 / dt), Math.round(2.9 / dt));
    out.overshootPct = Math.max(0, (Math.max(...on) - P.step) / P.step * 100);
    out.settle = settle(t.slice(0, Math.round(2.9 / dt)), out.x, P.step, 0.02 * P.step, 0.1);
    const after = out.x.slice(Math.round(3 / dt), Math.round(5 / dt));
    out.bumpDip = (P.step - Math.min(...after)) / P.step * 100;
    // still swinging at the end of the on phase: peak-to-peak over its last half second, % of the step
    const tail = out.x.slice(Math.round(2.4 / dt), Math.round(2.9 / dt));
    out.ringPct = (Math.max(...tail) - Math.min(...tail)) / P.step * 100;
    return out;
  }

  // 3. LQR elevator: tolerances to gains (elevator.py, pd_controller.py)
  const BOOK_ELEV = { a: -164.209, b: 21.457 };
  const elevPlant = preset => (preset === "neo" ? elevatorPlant(REV["NEO V1.1"], 2, 6.803886, 0.02762679089, 10) : BOOK_ELEV);
  function lqrElevator(p) {
    const dt = 0.005, pl = elevPlant(p.preset), { Ad, Bd } = zohPos(pl.a, pl.b, dt);
    const K = lqr(Ad, Bd, [p.qPosIn / IN, p.qVelIn / IN], [p.rV])[0];
    const kG = 9.81 / pl.b;                    // volts to hold the carriage still
    let ref;
    if (p.mode === "profile") {
      const pr = trapezoidProfile(0.5, 0.5, dt, 1.524);
      const n = Math.round(6.2 / dt);
      ref = Array.from({ length: n }, (_, k) => {
        const i = k - Math.round(0.1 / dt);
        if (i < 0) return [0, 0];
        return i < pr.x.length ? [pr.x[i], pr.v[i]] : [pr.x[pr.x.length - 1], 0];
      });
    } else {
      ref = range(0, 6.2, dt).map(x => [stepRef(x, 1.524), 0]);
    }
    const t = ref.map((_, k) => k * dt);
    const out = { t, r: ref.map(q => q[0]), x: [], v: [], u: [], K, kG };
    let x = [0, 0], u = 0;
    for (let k = 0; k < t.length; k++) {
      const grav = p.gravity ? -kG : 0;
      x = flat(add(mul(Ad, col(x)), scale(Bd, u + grav)));
      if (p.gravity && x[0] < 0) x = [0, Math.max(0, x[1])];   // it rests on its hard stop
      const rk = ref[k], rn = ref[Math.min(k + 1, t.length - 1)];
      const ff = p.ff ? plantInv(Ad, Bd, rk, rn) : 0;
      u = clamp(ff + (p.kg && p.gravity ? kG : 0) + K[0] * (rk[0] - x[0]) + K[1] * (rk[1] - x[1]), -12, 12);
      out.x.push(x[0]); out.v.push(x[1]); out.u.push(u);
    }
    const end = Math.round(5.0 / dt);
    const on = out.x.slice(Math.round(0.1 / dt), Math.round(5.1 / dt));
    out.overshootPct = Math.max(0, (Math.max(...on) - 1.524) / 1.524 * 100);
    out.errIn = (1.524 - out.x[end]) * IN;
    out.peakV = Math.max(...out.u.map(Math.abs));
    return out;
  }

  // 4. Trapezoid vs S-curve (motion_profiles.py)
  function profiles(p) {
    const dt = p.dt || 0.01;
    const tr = trapezoidProfile(p.maxV, p.maxV / p.maxA, dt, p.goal);
    // The S-curve's formulas assume it reaches full acceleration before it must ramp down again: no
    // longer to full acceleration than to full speed, nor than a short move allows (sqrt(goal / 2a)).
    const jerkT = Math.min(p.jerkT, p.maxV / p.maxA, Math.sqrt(p.goal / (2 * p.maxA)));
    const sc = jerkT > 0 ? sCurveProfile(p.maxV, p.maxA, jerkT, dt, p.goal) : tr;
    const jerk = pr => pr.a.map((a, i) => (i ? (a - pr.a[i - 1]) / dt : 0));
    return { tr, sc, jerkT, capped: jerkT < p.jerkT - 1e-9, trJerk: jerk(tr), scJerk: jerk(sc), peakJerkS: jerkT > 0 ? p.maxA / jerkT : Infinity };
  }

  // 5. Loop rate and the zero-order hold (zoh.py, sampling_simulation.py)
  const ELEV_A = [[0, 1], [0, BOOK_ELEV.a]], ELEV_B = [[0], [BOOK_ELEV.b]];
  function elevRun(dtCtl, dtSim, method) {
    // Controller (feedforward + LQR) designed at dtCtl; the plant stepped every dtSim by `method`.
    const c = zohPos(BOOK_ELEV.a, BOOK_ELEV.b, dtCtl), K = lqr(c.Ad, c.Bd, [0.02, 0.4], [12])[0];
    const s = discretize(ELEV_A, ELEV_B, dtSim, method || "zoh");
    const t = range(0, 6.2, dtSim), out = { t, x: [] };
    let x = [0, 0], u = 0;
    for (let k = 0; k < t.length; k++) {
      x = flat(add(mul(s.Ad, col(x)), scale(s.Bd, u)));
      const rk = [stepRef(t[k], 1.524), 0], rn = [stepRef(t[k] + dtSim, 1.524), 0];
      u = clamp(plantInv(c.Ad, c.Bd, rk, rn) + K[0] * (rk[0] - x[0]) + K[1] * (rk[1] - x[1]), -12, 12);
      out.x.push(isFinite(x[0]) ? x[0] : NaN);
    }
    return out;
  }
  function generateZoh(data, dt, period) {      // zoh.py's generate_zoh
    const y = []; let count = 0, val = 0;
    for (const d of data) { count += 1; if (count >= period / dt - 1e-9) { val = d; count = 0; } y.push(val); }
    return y;
  }
  function zohRate(p) {
    if (p.mode === "period") {
      const ref = elevRun(0.001, 0.001), run = elevRun(p.tc / 1000, p.tc / 1000);
      return { mode: p.mode, ref, run };
    }
    if (p.mode === "method") {
      const T = p.T, runs = {};
      for (const m of ["zoh", "euler", "backward", "bilinear"]) runs[m] = elevRun(0.1, T, m);
      const blew = Math.max(...runs.euler.x.map(v => (isFinite(v) ? Math.abs(v) : Infinity)));
      return { mode: p.mode, T, runs, eulerPeak: blew };
    }
    const truth = elevRun(0.005, 0.005);
    return { mode: "hold", truth, held: generateZoh(truth.x, 0.005, p.ts / 1000) };
  }

  // 6. Kalman filter: a robot between two walls (kalman_filter.py, kalman_smoother.py)
  // y1: distance from robot to corner; y2: distance from robot to wall (the script's data, cm).
  const KY = [
    [43.794, 57.633, 52.501, 47.741, 42.675, 61.580, 64.782, 62.067, 64.680,
      61.434, 53.198, 66.292, 48.886, 64.984, 55.556, 44.826, 53.479, 60.092,
      39.295, 58.557, 63.173, 72.700, 51.723, 72.837, 70.389, 63.027, 71.464,
      91.281, 57.632, 58.057, 79.159, 69.740, 51.656, 80.298, 62.199, 73.933,
      68.028, 87.307, 76.717, 81.176, 67.610, 71.928, 93.884, 82.448, 83.704,
      89.545, 84.565, 70.185, 80.299, 90.925, 67.683, 92.527, 102.98, 87.527,
      97.250, 104.54, 92.676, 77.447, 98.222, 99.823, 106.24, 90.743, 100.63,
      92.184, 110.30, 91.163, 118.74, 110.76, 125.61, 109.46, 99.350, 111.59,
      106.71, 107.65, 118.38, 102.45, 131.54, 106.53, 122.69, 112.80, 118.29,
      126.16, 100.79, 115.22, 111.41, 108.93, 110.93, 121.57, 125.68, 104.17,
      120.86, 100.90, 128.10, 137.61, 135.10, 108.85, 103.51, 116.52, 125.40,
      127.54],
    [153.51, 137.85, 152.47, 132.88, 144.13, 136.21, 155.70, 143.57, 141.12,
      119.06, 131.40, 135.97, 151.06, 130.23, 130.15, 137.39, 144.58, 142.68,
      129.01, 122.38, 147.95, 133.05, 126.03, 124.58, 126.55, 124.63, 136.21,
      130.98, 130.12, 123.73, 147.10, 140.62, 124.71, 123.68, 149.11, 126.48,
      123.43, 143.27, 93.710, 120.66, 115.41, 118.81, 125.63, 131.87, 117.63,
      118.09, 104.58, 106.65, 115.46, 116.09, 121.28, 120.02, 116.99, 120.94,
      135.00, 106.72, 96.423, 117.97, 113.74, 95.268, 95.429, 110.81, 84.145,
      88.162, 84.426, 97.524, 102.06, 106.31, 95.149, 82.980, 108.91, 103.69,
      79.461, 109.36, 110.04, 102.23, 99.369, 94.954, 92.398, 72.765, 88.895,
      96.450, 95.906, 87.688, 99.813, 78.470, 71.965, 103.65, 80.510, 82.427,
      75.490, 90.630, 83.955, 65.385, 75.600, 78.440, 71.732, 79.109, 67.313,
      75.403],
  ];
  function kalmanWalls(p) {
    const n = KY[0].length, I = eye(3);
    const smooth = !!p.smooth;
    const A = smooth ? [[1, 1, 0], [0, 1, 0], [0, 0, 1]] : [[1, 1, 0], [0, 0, 0], [0, 0, 1]];
    const push = smooth ? [0, 0, 0] : [0, 0.8, 0];
    const Q = [[0, 0, 0], [0, p.qVel * p.qVel, 0], [0, 0, 0]];
    const s0 = p.p0Scale;
    let P = scale(smooth ? [[10, 0, 10], [0, 1, 0], [10, 0, 20]] : [[10, 10, 10], [10, 20, 10], [10, 10, 20]], s0);
    let x = col(smooth ? [KY[0][0], 0.2, KY[0][0] + KY[1][0]] : [KY[0][0], KY[0][1] - KY[0][0], KY[0][0] + KY[1][0]]);
    const xPost = [x], pPost = [P], xPre = [x], pPre = [P];
    for (let k = 1; k < n; k++) {
      x = add(mul(A, x), col(push));
      P = add(mul(mul(A, P), T(A)), Q);
      xPre.push(x); pPre.push(P);
      const hide = p.hide && k >= 40 && k <= 60;
      const C = hide ? [[1, 0, 0]] : [[1, 0, 0], [-1, 0, 1]];
      const R = hide ? [[p.r]] : [[p.r, 0], [0, p.r]];
      const y = hide ? [[KY[0][k]]] : [[KY[0][k]], [KY[1][k]]];
      const K = mul(mul(P, T(C)), inv(add(mul(mul(C, P), T(C)), R)));
      x = add(x, mul(K, sub(y, mul(C, x))));
      P = mul(sub(I, mul(K, C)), P);
      xPost.push(x); pPost.push(P);
    }
    let xs = xPost, ps = pPost;
    if (smooth) {                       // the smoother's backward pass
      xs = xPost.slice(); ps = pPost.slice();
      for (let k = n - 2; k >= 0; k--) {
        const K = mul(mul(pPost[k], T(A)), inv(pPre[k + 1]));
        xs[k] = add(xPost[k], mul(K, sub(xs[k + 1], xPre[k + 1])));
        ps[k] = add(pPost[k], mul(mul(K, sub(ps[k + 1], pPre[k + 1])), T(K)));
      }
    }
    return {
      t: KY[0].map((_, k) => k), y1: KY[0], wallMeas: KY[0].map((v, k) => v + KY[1][k]),
      robot: xs.map(v => v[0][0]), wall: xs.map(v => v[2][0]),
      robotSd: ps.map(m => Math.sqrt(Math.max(0, m[0][0]))), wallSd: ps.map(m => Math.sqrt(Math.max(0, m[2][2]))),
      robotSdFilter: pPost.map(m => Math.sqrt(Math.max(0, m[0][0]))),
      finalRobotSd: Math.sqrt(pPost[n - 1][0][0]), finalWallSd: Math.sqrt(pPost[n - 1][2][2]),
    };
  }

  // 7. Odometry: straight lines vs arcs (pose_estimation_comparison.py, with our own S-bend path
  // in place of the book's optimized trajectory)
  function odometryArcs(p) {
    const vmax = 3.5, acc = 3.5, L = p.length;
    const tr = trapezoidProfile(vmax, vmax / acc, 0.001, L);
    const tTotal = tr.total, dt = 0.001;
    const truth = { t: [], x: [], y: [], th: [], s: [] };
    let x = 0, y = 0, th = 0, s = 0;
    for (let k = 0; k < tr.t.length; k++) {
      const t = tr.t[k], v = tr.v[k], w = p.wMax * Math.sin(2 * Math.PI * t / tTotal);
      truth.t.push(t); truth.x.push(x); truth.y.push(y); truth.th.push(th); truth.s.push(s);
      const [dx, dy] = twist(v * dt, w * dt);
      x += dx * Math.cos(th) - dy * Math.sin(th); y += dx * Math.sin(th) + dy * Math.cos(th);
      th += w * dt; s += v * dt;
    }
    const step = Math.max(1, Math.round(p.dtMs));
    const est = { euler: { x: [0], y: [0] }, exp: { x: [0], y: [0] }, t: [0], errE: [0], errX: [0] };
    let e = [0, 0, 0], q = [0, 0, 0];
    for (let k = step; k < truth.t.length; k += step) {
      const t = truth.t[k];
      const slip = p.slip && t > tTotal / 3 && t < 2 * tTotal / 3 ? 1 - p.slip / 100 : 1;
      const dd = (truth.s[k] - truth.s[k - step]) * slip, dth = truth.th[k] - truth.th[k - step];
      e = [e[0] + dd * Math.cos(e[2]), e[1] + dd * Math.sin(e[2]), e[2] + dth];
      const [dx, dy] = twist(dd, dth);
      q = [q[0] + dx * Math.cos(q[2]) - dy * Math.sin(q[2]), q[1] + dx * Math.sin(q[2]) + dy * Math.cos(q[2]), q[2] + dth];
      est.t.push(t);
      est.euler.x.push(e[0]); est.euler.y.push(e[1]); est.exp.x.push(q[0]); est.exp.y.push(q[1]);
      est.errE.push(Math.hypot(e[0] - truth.x[k], e[1] - truth.y[k]));
      est.errX.push(Math.hypot(q[0] - truth.x[k], q[1] - truth.y[k]));
    }
    return { truth, est, finalE: est.errE[est.errE.length - 1], finalX: est.errX[est.errX.length - 1],
      maxE: Math.max(...est.errE), maxX: Math.max(...est.errX), total: tTotal };
  }

  // 8. Response types (pid_responses.py): y'' = -5 y' + K (r - y), the plant 1 / (s (s + 5)) under
  // a gain K, scaled to settle at 1.
  function responseTypes(p, dt = 0.0001, tEnd = 6) {
    const K = p.K, f = s => [s[1], -5 * s[1] + K * (1 - s[0])];
    const every = Math.max(1, Math.round(0.005 / dt));
    let s = [0, 0];
    const t = [0], y = [0];
    let t10 = null, t90 = null, tReach = null, peak = 0;
    const n = Math.round(tEnd / dt);
    for (let k = 1; k <= n; k++) {
      s = rk4(f, s, dt);
      const tt = k * dt;
      if (t10 == null && s[0] >= 0.1) t10 = tt;
      if (t90 == null && s[0] >= 0.9) t90 = tt;
      if (tReach == null && s[0] >= 0.999) tReach = tt;
      peak = Math.max(peak, s[0]);
      if (k % every === 0) { t.push(tt); y.push(s[0]); }
    }
    return { t, y, zeta: 5 / (2 * Math.sqrt(K)), overshootPct: Math.max(0, (peak - 1) * 100),
      rise1090: t10 != null && t90 != null ? t90 - t10 : null, reach: tReach, settle: settle(t, y, 1, 0.02, 0) };
  }

  // 9. Aliasing (aliasing.py): a wave sampled too slowly shows up as a slower one.
  // The frequency the samples show, signed: the book's 1.5 Hz at 2 Hz is -0.5 Hz (its sin(-2 pi 0.5 t)).
  function aliasFreq(fSig, fs) { return fSig - Math.round(fSig / fs) * fs; }
  function aliasing(p) {
    const f0 = p.freq, fs = p.rate, fa = aliasFreq(f0, fs), seen = Math.abs(fa);
    // A window that shows a few of the wiggles the samples show, and 8 to 400 samples.
    const span = clamp(4 / Math.max(seen, 1e-6), 8 / fs, 400 / fs);
    const cycles = span * f0, blur = cycles > 56;    // too many wiggles to draw: shown as a band
    const n = Math.round(clamp(cycles * 16, 400, 900)), t = [], y = [], ya = [];
    for (let k = 0; k <= n; k++) {
      const tk = span * k / n;
      t.push(tk); y.push(blur ? NaN : Math.sin(2 * Math.PI * f0 * tk)); ya.push(Math.sin(2 * Math.PI * fa * tk));
    }
    const ts = [], ys = [];
    for (let k = 0; k / fs <= span + 1e-12; k++) { ts.push(k / fs); ys.push(Math.sin(2 * Math.PI * f0 * k / fs)); }
    return { t, y, ya, ts, ys, fa, seen, nyq: fs / 2, ok: f0 <= fs / 2 + 1e-9, span, blur };
  }

  // 10. Configuration space (configuration_spaces.py): the book's map, arm angle across and
  // elevator height up, scaled to a robot (its +-3/4 pi rad and 5 m become +-135 deg and 60 in;
  // the notch, +-pi/4 and 2 m, becomes +-45 deg and 24 in).
  const CS = { aMax: 135, hMax: 60, nA: 45, nH: 24, mA: 8, mH: 4, armDegPerSec: 180, liftInPerSec: 40 };
  const csBad = (a, h) => Math.abs(a) < CS.nA && h < CS.nH;
  const csOut = (a, h) => Math.abs(a) > CS.aMax || h < 0 || h > CS.hMax;
  function csCrosses(pts) {
    for (let s = 0; s + 1 < pts.length; s++) {
      const [p0, p1] = [pts[s], pts[s + 1]];
      for (let k = 0; k <= 400; k++) { const u = k / 400; if (csBad(p0.a + (p1.a - p0.a) * u, p0.h + (p1.h - p0.h) * u)) return true; }
    }
    return false;
  }
  function csPath(st, gl, mode) {
    const dedupe = pts => pts.filter((q, i) => !i || Math.abs(q.a - pts[i - 1].a) > 1e-9 || Math.abs(q.h - pts[i - 1].h) > 1e-9);
    if (mode === "straight" || !csCrosses([st, gl])) {
      if (mode !== "one") return [st, gl];
      const arm = [st, { a: gl.a, h: st.h }, gl], lift = [st, { a: st.a, h: gl.h }, gl];
      return dedupe(!csCrosses(arm) ? arm : lift);
    }
    const clear = CS.nH + CS.mH, corner = side => ({ a: side * (CS.nA + CS.mA), h: clear });
    if (mode === "together") {      // the book's x -> a -> b -> r: both joints at once, around the corners
      const pts = [st];
      if (Math.abs(st.a) >= CS.nA && st.h < clear) pts.push(corner(Math.sign(st.a)));
      if (Math.abs(gl.a) >= CS.nA && gl.h < clear) pts.push(corner(Math.sign(gl.a)));
      pts.push(gl);
      return dedupe(pts);
    }
    const H = Math.max(st.h, clear);   // one joint at a time: raise, swing, lower
    return dedupe([st, { a: st.a, h: H }, { a: gl.a, h: H }, gl]);
  }
  function configSpace(p) {
    const st = { a: p.sa, h: p.sh }, gl = { a: p.ga, h: p.gh };
    const path = csPath(st, gl, p.mode), straightCrosses = csCrosses([st, gl]), crosses = csCrosses(path);
    let time = 0, near = Infinity, nearTxt = "";
    for (let s = 0; s + 1 < path.length; s++) {
      const [p0, p1] = [path[s], path[s + 1]];
      time += Math.max(Math.abs(p1.a - p0.a) / CS.armDegPerSec, Math.abs(p1.h - p0.h) / CS.liftInPerSec);
      for (let k = 0; k <= 200; k++) {
        const u = k / 200, a = p0.a + (p1.a - p0.a) * u, h = p0.h + (p1.h - p0.h) * u;
        const over = h - CS.nH, beside = Math.abs(a) - CS.nA, c = Math.max(over, beside);
        if (c < near) { near = c; nearTxt = over >= beside ? `${f(over, 1)} in above` : `${f(beside, 1)} deg beside`; }
      }
    }
    return { path, crosses, straightCrosses, time, near, nearTxt, startBad: csBad(st.a, st.h), goalBad: csBad(gl.a, gl.h) };
  }

  // 11. Flywheel MPC (flywheel_mpc.py): the book's flywheel, a linear MPC planning N steps of its
  // 0.1 s sample period (the book's is one step) with the cost Q = 1/9.42^2, R = 1/12^2 and the
  // volts boxed in. One box-constrained quadratic program a step, solved here by coordinate descent
  // (exact for one step: the clipped optimum). Beside it, LQR with the same weights plus feedforward.
  function flywheelMpc(p) {
    const dt = 0.005, Ts = 0.1, N = Math.max(1, Math.round(p.N)), pl = flyPlant("book"), vmax = p.vmax;
    const Q = 1 / (9.42 * 9.42), Rw = 1 / 144;
    const z = zoh1(pl.a, pl.b, Ts), ad = z.Ad, bd = z.Bd;
    // x_j = ad^j x + sum_{i<j} ad^(j-1-i) bd u_i, j = 1..N
    const G = Array.from({ length: N }, (_, j) => Array.from({ length: N }, (_, i) => (i <= j ? Math.pow(ad, j - i) * bd : 0)));
    const H = Array.from({ length: N }, (_, i) => Array.from({ length: N }, (_, k) =>
      Q * G.reduce((s, row) => s + row[i] * row[k], 0) + (i === k ? Rw : 0)));
    const sim = zoh1(pl.a, pl.b, dt);
    const K = lqr([[sim.Ad]], [[sim.Bd]], [9.42], [12])[0][0];
    const target = 9000 / RPM;
    const t = range(0, 10.2, dt), r = t.map(x => stepRef(x, target));
    const out = { t, r, x: [], u: [], xl: [], ul: [], K, N, iters: 0 };
    // the linear part of the cost is q = rk*alpha - x*beta, so it costs N per step, not N^2
    const alpha = new Float64Array(N), beta = new Float64Array(N), Hd = H.map(row => Float64Array.from(row));
    for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
      alpha[i] += Q * G[j][i]; beta[i] += Q * G[j][i] * Math.pow(ad, j + 1);
    }
    let x = 0, u = 0, xl = 0, ul = 0;
    const plan = new Float64Array(N), q = new Float64Array(N);
    for (let k = 0; k < t.length; k++) {
      const rk = r[k], rn = r[Math.min(k + 1, t.length - 1)];
      x = sim.Ad * x + sim.Bd * u;
      xl = sim.Ad * xl + sim.Bd * ul;
      for (let i = 0; i < N; i++) q[i] = rk * alpha[i] - x * beta[i];
      plan.copyWithin(0, 1);                              // warm start: last plan, shifted
      for (let sweep = 0; sweep < 60; sweep++) {
        let moved = 0;
        for (let i = 0; i < N; i++) {
          const Hi = Hd[i];
          let s = q[i];
          for (let m = 0; m < N; m++) if (m !== i) s -= Hi[m] * plan[m];
          const v = clamp(s / Hi[i], -vmax, vmax);
          moved = Math.max(moved, Math.abs(v - plan[i])); plan[i] = v;
        }
        out.iters++;
        if (moved < 1e-7) break;                          // a ten-millionth of a volt
      }
      u = plan[0];
      ul = clamp((rn - sim.Ad * rk) / sim.Bd + K * (rk - xl), -vmax, vmax);
      out.x.push(x); out.u.push(u); out.xl.push(xl); out.ul.push(ul);
    }
    const on = Math.round(0.1 / dt), off = Math.round(5.1 / dt);
    const reach = xs => { for (let k = on; k < off; k++) if (xs[k] >= 0.98 * target) return t[k] - 0.1; return null; };
    out.target = target;
    out.spinMpc = reach(out.x); out.spinLqr = reach(out.xl);
    out.peakU = Math.max(...out.u.map(Math.abs));
    out.maxDiffPct = Math.max(...out.x.map((v, k) => Math.abs(v - out.xl[k]))) / target * 100;
    out.endMpc = out.x[off - 1]; out.endLqr = out.xl[off - 1];
    return out;
  }

  // 12. A motor, first order vs second order (figs/dc_motor_first_order.py, dc_motor_second_order.py):
  // the same volts stepped onto a motor, once ignoring the coil's inductance and once with it. The
  // book's motor is its own example; the REV motors come from REV's published figures, with the
  // inertia on the shaft and the inductance assumed (REV publishes neither).
  const LBIN2 = 0.0002926397;          // kg m^2 per lb in^2
  const MOTOR_BOOK = { J: 3.2284e-6, b: 3.5077e-6, Ke: 0.0181, Kt: 0.0181, R: 0.0902, L: 230e-6 };
  function motorConsts(preset) {
    if (preset === "book") return { b: MOTOR_BOOK.b, Ke: MOTOR_BOOK.Ke, Kt: MOTOR_BOOK.Kt, R: MOTOR_BOOK.R };
    const m = REV[preset], { R, Kt, Kv } = motor(m), wf = m.freeRpm / RPM;
    return { R, Kt, Ke: 1 / Kv, b: Kt * m.freeA / wf };    // friction that eats the free current at free speed
  }
  function expm(M) {                     // scaling and squaring a Taylor series
    const n = M.length, nm = Math.max(...M.map(r => r.reduce((s, v) => s + Math.abs(v), 0)));
    const sq = Math.max(0, Math.ceil(Math.log2(nm / 0.5)));
    const A = scale(M, 1 / Math.pow(2, sq));
    let E = eye(n), term = eye(n);
    for (let k = 1; k <= 14; k++) { term = scale(mul(term, A), 1 / k); E = add(E, term); }
    for (let k = 0; k < sq; k++) E = mul(E, E);
    return E;
  }
  function motorOrder(p) {
    const c = motorConsts(p.preset), J = p.preset === "book" && p.load <= 0.0111 ? MOTOR_BOOK.J : p.load * LBIN2;
    const L = p.uH * 1e-6, V = p.volts;
    const tauM = c.R * J / (c.Kt * c.Ke), tauE = L / c.R;
    const a1 = -(c.Kt * c.Ke / (c.R * J) + c.b / J), b1 = c.Kt / (c.R * J);
    const A2 = [[-c.b / J, c.Kt / J], [-c.Ke / L, -c.R / L]], B2 = [[0], [1 / L]];
    const run = (window, steps) => {
      const dt = window / steps, z1 = zoh1(a1, b1, dt);
      const E = expm([[A2[0][0] * dt, A2[0][1] * dt, B2[0][0] * dt], [A2[1][0] * dt, A2[1][1] * dt, B2[1][0] * dt], [0, 0, 0]]);
      let w1 = 0, x2 = [0, 0];
      const o = { t: [0], w1: [0], w2: [0], i1: [V / c.R], i2: [0] };
      for (let k = 1; k <= steps; k++) {
        w1 = z1.Ad * w1 + z1.Bd * V;
        x2 = [E[0][0] * x2[0] + E[0][1] * x2[1] + E[0][2] * V, E[1][0] * x2[0] + E[1][1] * x2[1] + E[1][2] * V];
        o.t.push(k * dt); o.w1.push(w1); o.w2.push(x2[0]); o.i1.push((V - c.Ke * w1) / c.R); o.i2.push(x2[1]);
      }
      return o;
    };
    const slow = run(5 * Math.max(tauM, tauE), 1500), fast = run(Math.min(12 * tauE, 5 * Math.max(tauM, tauE)), 900);
    const iStall = V / c.R, peak2 = Math.max(...fast.i2);
    const reach = fast.t[fast.i2.findIndex((v, k) => v >= 0.9 * Math.max(fast.i1[k], 1e-9))] ?? null;
    const wFree = slow.w1[slow.w1.length - 1] || 1;
    let after = 0;
    for (let k = 0; k < slow.t.length; k++) if (slow.t[k] >= 5 * tauE) after = Math.max(after, Math.abs(slow.w2[k] - slow.w1[k]) / wFree * 100);
    return { slow, fast, tauM, tauE, ratio: tauM / tauE, iStall, peak2, reach, afterPct: after, wFree, J, L };
  }

  const sim = { kiFF, kiDefaultKp, delayGain, lqrElevator, profiles, zohRate, kalmanWalls, odometryArcs, responseTypes,
    trapezoidProfile, sCurveProfile, lqr, dare, zoh1, zohPos, discretize, flywheelPlant, elevatorPlant, motor, REV,
    BOOK_FLY_MOTOR, BOOK_ELEV_MOTOR, twist, generateZoh, plantInv, aliasFreq, aliasing, csCrosses, csPath, configSpace,
    flywheelMpc, motorOrder, motorConsts, expm };

  // ================================================================ drawing
  const f = (v, d = 2) => (v == null || !isFinite(v) ? "–" : Number(v).toFixed(d));
  const escH = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function ticks(lo, hi, n = 4) {
    if (!(hi > lo)) { hi = lo + 1; }
    const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) || raw;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
    return { out, step };
  }
  const tickTxt = (v, step) => (step >= 1 ? String(Math.round(v)) : v.toFixed(Math.min(3, Math.ceil(-Math.log10(step)))));
  let uid = 0;
  // One or more stacked panels sharing a time axis (or one x-y panel). Each panel: { label, lines,
  // ylim? }; each line: { name, x?, y, cls: "s0".."s4" | "sp" | "bad" | "ok", dash?, dots?, band? }.
  function plot(width, panels, xs, xLabel, opt = {}) {
    const W = Math.max(280, Math.round(width)), padL = 58, padR = 12, padT = 8, gap = 30;
    const ph = opt.panelH || (W < 520 ? 120 : 140);
    const H = padT + panels.length * ph + (panels.length - 1) * gap + 34;
    const id = "trc" + (++uid);
    let svg = "", defs = "";
    let xlo = Infinity, xhi = -Infinity;
    panels.forEach(pn => pn.lines.forEach(l => (l.x || xs).forEach(v => { if (isFinite(v)) { xlo = Math.min(xlo, v); xhi = Math.max(xhi, v); } })));
    if (opt.xlim) [xlo, xhi] = opt.xlim;
    let xt = ticks(xlo, xhi, W < 520 ? 4 : 6);
    const X = v => padL + (v - xlo) / (xhi - xlo || 1) * (W - padL - padR);
    panels.forEach((pn, i) => {
      const top = padT + i * (ph + gap), bot = top + ph;
      let lo = Infinity, hi = -Infinity;
      if (pn.ylim) [lo, hi] = pn.ylim;
      else pn.lines.forEach(l => {
        const ys = l.band ? l.y.concat(l.band.lo, l.band.hi) : l.y;
        ys.forEach(v => { if (isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
      });
      if (!isFinite(lo)) { lo = 0; hi = 1; }
      if (hi - lo < 1e-9) { lo -= 1; hi += 1; }
      const padY = pn.ylim ? 0 : (hi - lo) * 0.08; lo -= padY; hi += padY;
      if (pn.equal) {           // an x-y panel: the same scale both ways
        const sx = (W - padL - padR) / (xhi - xlo), sy = ph / (hi - lo);
        if (sy > sx) { const mid = (hi + lo) / 2, half = ph / sx / 2; lo = mid - half; hi = mid + half; }
        else { const mid = (xhi + xlo) / 2, half = (W - padL - padR) / sy / 2; xlo = mid - half; xhi = mid + half; xt = ticks(xlo, xhi, W < 520 ? 4 : 6); }
      }
      const yt = ticks(lo, hi, 3);
      const Y = v => bot - (clamp(v, lo - (hi - lo), hi + (hi - lo)) - lo) / (hi - lo) * ph;
      defs += `<clipPath id="${id}-${i}"><rect x="${padL}" y="${top}" width="${W - padL - padR}" height="${ph}"/></clipPath>`;
      svg += `<rect class="tr-frame" x="${padL}" y="${top}" width="${W - padL - padR}" height="${ph}"/>`;
      yt.out.forEach(v => { if (v >= lo && v <= hi) svg += `<line class="tr-grid" x1="${padL}" x2="${W - padR}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}"/><text class="tr-tick" x="${padL - 5}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${tickTxt(v, yt.step)}</text>`; });
      xt.out.forEach(v => { if (v >= xlo && v <= xhi) svg += `<line class="tr-grid" y1="${top}" y2="${bot}" x1="${X(v).toFixed(1)}" x2="${X(v).toFixed(1)}"/>`; });
      if (i === panels.length - 1 || pn.xlabels) xt.out.forEach(v => { if (v >= xlo && v <= xhi) svg += `<text class="tr-tick" x="${X(v).toFixed(1)}" y="${bot + 15}" text-anchor="middle">${tickTxt(v, xt.step)}</text>`; });
      svg += `<text class="tr-axis" x="14" y="${(top + bot) / 2}" transform="rotate(-90 14 ${(top + bot) / 2})" text-anchor="middle">${escH(pn.label)}</text>`;
      let body = "";
      pn.lines.forEach(l => {
        const lx = l.x || xs, n = l.y.length, stride = Math.max(1, Math.floor(n / 900));
        if (l.band) {
          let up = "", dn = "";
          for (let k = 0; k < n; k += stride) up += `${k ? "L" : "M"}${X(lx[k]).toFixed(1)},${Y(l.band.hi[k]).toFixed(1)}`;
          for (let k = n - 1; k >= 0; k -= stride) dn += `L${X(lx[k]).toFixed(1)},${Y(l.band.lo[k]).toFixed(1)}`;
          body += `<path class="tr-band tr-f-${l.cls}" d="${up}${dn}Z"/>`;
        }
        if (l.dots) {
          for (let k = 0; k < n; k++) if (isFinite(l.y[k])) body += `<circle class="tr-dot tr-f-${l.cls}" cx="${X(lx[k]).toFixed(1)}" cy="${Y(l.y[k]).toFixed(1)}" r="2.6"/>`;
          return;
        }
        let d = "", pen = false;
        for (let k = 0; k < n; k += stride) {
          const v = l.y[k];
          if (!isFinite(v)) { pen = false; continue; }
          d += `${pen ? "L" : "M"}${X(lx[k]).toFixed(1)},${Y(v).toFixed(1)}`; pen = true;
        }
        body += `<path class="tr-line tr-s-${l.cls}${l.dash ? " tr-dash" : ""}${l.thin ? " tr-thin" : ""}" d="${d}"/>`;
      });
      svg += `<g clip-path="url(#${id}-${i})">${body}</g>`;
    });
    svg += `<text class="tr-axis" x="${(padL + W - padR) / 2}" y="${H - 4}" text-anchor="middle">${escH(xLabel)}</text>`;
    return `<svg class="tr-plot" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${escH(opt.aria || "")}"><defs>${defs}</defs>${svg}</svg>`;
  }
  function legend(items) {
    return `<ul class="tr-legend">${items.map(([name, cls, dash]) =>
      `<li><svg width="22" height="10" aria-hidden="true"><line class="tr-line tr-s-${cls}${dash ? " tr-dash" : ""}" x1="1" x2="21" y1="5" y2="5"/></svg>${escH(name)}</li>`).join("")}</ul>`;
  }

  const REF_RESP = {};

  // ================================================================ the trainers
  // Each: title, defaults(), controls [{ id, label, type: range|log|check|select, ... }], view(p, width).
  const DEFS = {
    ki_ff: {
      title: "kI or feedforward?",
      intro: "A flywheel told to spin up. Try kP alone, then add kI, then turn on feedforward instead.",
      defaults: () => ({ preset: "book", kp: kiDefaultKp("book"), ki: 0, clamp: true, ff: false, target: 33 }),
      controls: [
        { id: "preset", label: "Flywheel", type: "select", options: [["book", "Book example flywheel"], ["vortex", "NEO Vortex, direct drive"]],
          set: p => { p.kp = kiDefaultKp(p.preset); } },
        { id: "kp", label: "kP (volts per rad/s)", type: "range", min: 0, max: 0.3, step: 0.001, fmt: v => f(v, 3) },
        { id: "ki", label: "kI (volts per rad)", type: "range", min: 0, max: 0.3, step: 0.001, fmt: v => f(v, 3) },
        { id: "ff", label: "Feedforward (kV from the model)", type: "check" },
        { id: "clamp", label: "Cap the stored error at 12 V", type: "check" },
        { id: "target", label: "Target, % of top speed", type: "range", min: 10, max: 90, step: 1, fmt: v => v + "%" },
      ],
      view(p, w) {
        const o = kiFF(p);
        const ki = p.ki > 0, ff = p.ff;
        const notice = !ki && !ff ? `kP alone stops ${f(o.leftoverPct, 1)}% short: kP only pushes while there is an error, so some error has to stay to hold the speed.`
          : ff && !ki ? `Feedforward gives the holding volts up front, so kP has nothing left to hold: ${f(Math.abs(o.leftoverPct), 1)}% off, no kI needed.`
          : o.overshootPct > 2 ? `kI gets there but overshoots ${f(o.overshootPct, 1)}%: the error it stored on the way up has to be paid back.`
          : `kI creeps the last bit in: ${f(Math.abs(o.leftoverPct), 1)}% off at 5 s, settled in ${f(o.settle, 2)} s.`;
        const rpm = o.x.map(v => v * RPM), rr = o.r.map(v => v * RPM);
        return {
          readouts: [["Target", f(o.R * RPM, 0) + " rpm"], ["Short at 5 s", f(o.leftoverPct, 1) + "%"], ["Overshoot", f(o.overshootPct, 1) + "%"], ["LQR's kP", f(o.lqrK, 3)]],
          svg: plot(w, [
            { label: "Speed (rpm)", lines: [{ name: "Setpoint", y: rr, cls: "sp", dash: true }, { name: "Speed", y: rpm, cls: "s0" }] },
            { label: "Volts", ylim: [-13, 13], lines: [{ y: o.uff, cls: "s3", thin: true }, { y: o.up, cls: "s1", thin: true }, { y: o.ui, cls: "s2", thin: true }, { y: o.u, cls: "s0" }] },
          ], o.t, "Time (s)", { aria: notice }),
          legend: legend([["Setpoint", "sp", true], ["Speed / volts sent", "s0"], ["Feedforward part", "s3"], ["kP part", "s1"], ["kI part", "s2"]]),
          notice,
        };
      },
    },

    delay_gain: {
      title: "Delay vs gain",
      intro: "The same loop, with its speed reading arriving late. Slide the delay, then the aggressiveness.",
      defaults: () => ({ plant: "flywheel", delayMs: 80, aggr: 1, comp: false, bump: false, src: "custom" }),
      controls: [
        { id: "plant", label: "Mechanism", type: "select", options: [["flywheel", "Book example flywheel"], ["drive", "Drive wheel speed"]] },
        { id: "src", label: "Where the delay comes from", type: "select",
          options: [["custom", "The slider"], ["rio", "roboRIO hold, 10 ms"], ["vortex", "Flex 10 x 2, 5.5 ms"],
            ["flexdef", "Flex default, 82 ms"], ["neo", "MAX + NEO default, 128 ms"]],
          set: p => { const m = { rio: 10, vortex: 5.5, flexdef: 81.5, neo: 128 }; if (m[p.src] != null) p.delayMs = m[p.src]; } },
        { id: "delayMs", label: "Delay (ms)", type: "range", min: 0, max: 150, step: 0.5, fmt: v => f(v, 1) + " ms", set: p => { p.src = "custom"; } },
        { id: "aggr", label: "Aggressiveness", type: "log", min: 0.25, max: 4, fmt: v => f(v, 2) + "x" },
        { id: "comp", label: "Latency compensation", type: "check" },
        { id: "bump", label: "A ball hits it at 3 s", type: "check" },
      ],
      view(p, w) {
        const o = delayGain(p), P = DELAY_PLANTS[p.plant];
        const notice = p.delayMs < 1 ? "No delay: the feedback acts on fresh readings, so it can push hard and stay calm."
          : p.comp ? `Compensation cuts kP from ${f(o.K, 3)} to ${f(o.Kc, 3)}: calmer, but the bump at 3 s pulls it ${f(o.bumpDip, 1)}% down. Fix the delay first.`
          : o.ringPct > 1 ? `${f(p.delayMs, 1)} ms late, kP ${f(o.K, 3)} keeps swinging ${f(o.ringPct, 1)}% after 2 s: the push arrives after the wheel has already moved on.`
          : `${f(p.delayMs, 1)} ms late: overshoot ${f(o.overshootPct, 1)}%. Try more aggressiveness or more delay and watch it ring.`;
        return {
          readouts: [["kP", f(o.K, 4)], ["kP compensated", f(o.Kc, 4)], ["Overshoot", f(o.overshootPct, 1) + "%"], ["Still swinging", f(o.ringPct, 1) + "%"]],
          svg: plot(w, [
            { label: P.label, lines: [{ y: o.r.map(v => v * P.k), cls: "sp", dash: true }, { y: o.x.map(v => v * P.k), cls: "s0" }] },
            { label: "Volts", ylim: [-13, 13], lines: [{ y: o.ucmd, cls: "s1", thin: true }, { y: o.uapp, cls: "s3" }] },
          ], o.t, "Time (s)", { aria: notice }),
          legend: legend([["Setpoint", "sp", true], [p.plant === "drive" ? "Wheel speed" : "Flywheel speed", "s0"], ["Volts asked for", "s1"], ["Volts arriving (late)", "s3"]]),
          notice,
        };
      },
    },

    lqr_elevator: {
      title: "LQR: tolerances to gains",
      intro: "Say how far off is too far, how fast is too fast, and how many volts you'll spend. LQR does the rest.",
      defaults: () => ({ preset: "book", qPosIn: 0.02 * IN, qVelIn: 0.4 * IN, rV: 12, ff: true, gravity: false, kg: false, mode: "step" }),
      controls: [
        { id: "preset", label: "Elevator", type: "select", options: [["book", "Book example, 15 lb"], ["neo", "2 NEO V1.1, 15 lb"]] },
        { id: "qPosIn", label: "Position error that's too much", type: "log", min: 0.05, max: 8, fmt: v => f(v, 2) + " in" },
        { id: "qVelIn", label: "Speed error that's too much", type: "log", min: 2, max: 200, fmt: v => f(v, 1) + " in/s" },
        { id: "rV", label: "Volts you'll spend", type: "range", min: 1, max: 12, step: 0.5, fmt: v => f(v, 1) + " V" },
        { id: "mode", label: "Move", type: "select", options: [["step", "Jump 60 in"], ["profile", "Profiled 60 in"]] },
        { id: "ff", label: "Feedforward", type: "check" },
        { id: "gravity", label: "Gravity on", type: "check" },
        { id: "kg", label: "kG (gravity's volts)", type: "check" },
      ],
      view(p, w) {
        const o = lqrElevator(p);
        const notice = p.gravity && !p.kg ? `Gravity with no kG: kP has to hold the weight, so it sags ${f(o.errIn, 2)} in. kG ${f(o.kG, 3)} V fixes that.`
          : `kP ${f(o.K[0] / IN, 2)} V per in, kD ${f(o.K[1] / IN, 3)} V per in/s. Halve the position tolerance and its cost goes up four times.`;
        return {
          readouts: [["kP", f(o.K[0] / IN, 2) + " V/in"], ["kD", f(o.K[1] / IN, 3) + " V/(in/s)"], ["Overshoot", f(o.overshootPct, 1) + "%"], ["Peak volts", f(o.peakV, 1)]],
          svg: plot(w, [
            { label: "Height (in)", lines: [{ y: o.r.map(v => v * IN), cls: "sp", dash: true }, { y: o.x.map(v => v * IN), cls: "s0" }] },
            { label: "Volts", ylim: [-13, 13], lines: [{ y: o.u, cls: "s1" }] },
          ], o.t, "Time (s)", { aria: notice }),
          legend: legend([["Setpoint", "sp", true], ["Height", "s0"], ["Volts", "s1"]]),
          notice,
        };
      },
    },

    profiles: {
      title: "Trapezoid vs S-curve",
      intro: "Two plans for the same move. The S-curve ramps its acceleration; the trapezoid switches it at once.",
      defaults: () => ({ goal: 6, maxV: 8, maxA: 16, jerkT: 0.2 }),
      controls: [
        { id: "goal", label: "Move", type: "range", min: 0.5, max: 20, step: 0.5, fmt: v => f(v, 1) + " ft" },
        { id: "maxV", label: "Max speed", type: "range", min: 1, max: 15, step: 0.5, fmt: v => f(v, 1) + " ft/s" },
        { id: "maxA", label: "Max acceleration", type: "range", min: 2, max: 40, step: 1, fmt: v => f(v, 0) + " ft/s²" },
        { id: "jerkT", label: "S-curve: time to full acceleration", type: "range", min: 0, max: 1, step: 0.05, fmt: v => (v ? f(v, 2) + " s" : "0 (trapezoid)") },
      ],
      view(p, w) {
        const o = profiles(p), extra = o.sc.total - o.tr.total;
        const notice = p.jerkT === 0 ? "Time 0 is a trapezoid: what MAXMotion plans. A good feedforward follows its corners almost exactly."
          : `The S-curve takes ${f(extra, 2)} s longer (${f(o.sc.total, 2)} s vs ${f(o.tr.total, 2)} s) to keep jerk at ${f(o.peakJerkS, 0)} ft/s³ instead of a jump.`
            + (o.capped ? ` (This move only has room for ${f(o.jerkT, 2)} s of ramp.)` : "");
        const panels = (k, lab) => ({ label: lab, lines: [{ x: o.tr.t, y: o.tr[k], cls: "s0" }, { x: o.sc.t, y: o.sc[k], cls: "s2", dash: true }] });
        return {
          readouts: [["Trapezoid", f(o.tr.total, 2) + " s"], ["S-curve", f(o.sc.total, 2) + " s"], ["Peak S-curve jerk", p.jerkT ? f(o.peakJerkS, 0) + " ft/s³" : "–"]],
          svg: plot(w, [panels("x", "Position (ft)"), panels("v", "Speed (ft/s)"), panels("a", "Accel (ft/s²)")], o.tr.t, "Time (s)",
            { aria: notice, panelH: w < 520 ? 90 : 100 }),
          legend: legend([["Trapezoid", "s0"], ["S-curve", "s2", true]]),
          notice,
        };
      },
    },

    zoh_rate: {
      title: "Loop rate and the hold",
      intro: "A computer takes turns: it reads, decides, then holds that output until its next turn.",
      defaults: () => ({ mode: "hold", ts: 100, tc: 20, T: 0.1 }),
      controls: [
        { id: "mode", label: "Show", type: "select", options: [["hold", "Held readings"], ["period", "Controller period"], ["method", "Simulator step"]] },
        { id: "ts", label: "Time between readings", type: "range", min: 10, max: 200, step: 5, fmt: v => v + " ms", when: p => p.mode === "hold" },
        { id: "tc", label: "Controller period", type: "select", options: [[1, "1 ms (a SPARK)"], [5, "5 ms"], [10, "10 ms"], [20, "20 ms (the roboRIO)"], [50, "50 ms"], [100, "100 ms"]], num: true, when: p => p.mode === "period" },
        { id: "T", label: "Simulator step", type: "select", options: [[0.1, "0.1 s"], [0.05, "0.05 s"], [0.01, "0.01 s"]], num: true, when: p => p.mode === "method" },
      ],
      view(p, w) {
        const o = zohRate(p), toIn = a => a.map(v => v * IN);
        if (o.mode === "hold") {
          const notice = `Held for ${p.ts} ms, the reading is ${f(p.ts / 2, 0)} ms late on average: half a turn, before any other delay.`;
          return { readouts: [["Average lateness", f(p.ts / 2, 0) + " ms"]], notice, legend: legend([["The elevator", "s0"], ["What a reader taking turns sees", "s2"]]),
            svg: plot(w, [{ label: "Height (in)", lines: [{ y: toIn(o.truth.x), cls: "s0" }, { y: toIn(o.held), cls: "s2" }] }], o.truth.t, "Time (s)", { aria: notice, xlim: [0, 1.2] }) };
        }
        if (o.mode === "period") {
          const notice = `At ${p.tc} ms the gains are worked out for that period, so it still lands, but each push is held ${p.tc} ms and the move is coarser.`;
          return { readouts: [["Turns a second", f(1000 / p.tc, 0)]], notice, legend: legend([["1 ms loop", "sp", true], [`${p.tc} ms loop`, "s0"]]),
            svg: plot(w, [{ label: "Height (in)", lines: [{ x: o.ref.t, y: toIn(o.ref.x), cls: "sp", dash: true }, { x: o.run.t, y: toIn(o.run.x), cls: "s0" }] }], o.run.t, "Time (s)", { aria: notice, xlim: [0, 1.2] }) };
        }
        const blew = !(o.eulerPeak < 10);
        const notice = blew ? `Forward Euler at ${p.T} s blows up: one big straight-line step overshoots the elevator's own fast dynamics. The exact hold (ZOH) never does.`
          : `At ${p.T} s every method is close; forward Euler is the worst. Simulators use the exact hold or RK4.`;
        const L = (m, cls, dash) => ({ x: o.runs[m].t, y: toIn(o.runs[m].x), cls, dash });
        return { readouts: [["Forward Euler's peak", blew ? "off the chart" : f(o.eulerPeak * IN, 0) + " in"]], notice,
          legend: legend([["Exact hold (ZOH)", "s0"], ["Forward Euler", "bad"], ["Backward Euler", "s1", true], ["Bilinear", "s3", true]]),
          svg: plot(w, [{ label: "Height (in)", ylim: [-20, 100], lines: [L("euler", "bad"), L("backward", "s1", true), L("bilinear", "s3", true), L("zoh", "s0")] }],
            o.runs.zoh.t, "Time (s)", { aria: notice }) };
      },
    },

    kalman_walls: {
      title: "Kalman filter: a robot between walls",
      intro: "Two noisy sensors: one reads the robot's distance from a corner, one its distance to a wall. The filter blends them with the physics.",
      defaults: () => ({ r: 10, qVel: 0.1, p0Scale: 1, hide: false, smooth: false }),
      controls: [
        { id: "r", label: "How noisy the sensors are (R)", type: "log", min: 0.1, max: 100, fmt: v => f(v, 1) },
        { id: "qVel", label: "How much the robot's speed wanders (Q)", type: "range", min: 0, max: 1, step: 0.01, fmt: v => f(v, 2) },
        { id: "p0Scale", label: "How unsure it starts", type: "log", min: 0.1, max: 10, fmt: v => f(v, 2) + "x" },
        { id: "hide", label: "Lose the wall sensor (samples 40-60)", type: "check" },
        { id: "smooth", label: "Smooth afterward (as a log review would)", type: "check" },
      ],
      view(p, w) {
        const o = kalmanWalls(p), cmIn = a => a.map(v => v / 2.54);
        const band = (m, s) => ({ lo: m.map((v, i) => (v - 2 * s[i]) / 2.54), hi: m.map((v, i) => (v + 2 * s[i]) / 2.54) });
        const notice = `Each reading alone is good to ${f(Math.sqrt(p.r) / 2.54, 2)} in; blended, the robot's estimate ends good to ${f(o.finalRobotSd / 2.54, 2)} in and the wall's to ${f(o.finalWallSd / 2.54, 2)} in.`
          + (p.hide ? " With the wall sensor gone the wall's band widens, then shrinks when it's back." : "");
        return {
          readouts: [["Robot ±", f(o.finalRobotSd / 2.54, 3) + " in"], ["Wall ±", f(o.finalWallSd / 2.54, 3) + " in"], ["One reading ±", f(Math.sqrt(p.r) / 2.54, 2) + " in"]],
          svg: plot(w, [
            { label: "Robot (in)", lines: [{ y: cmIn(o.y1), cls: "s2", dots: true }, { y: cmIn(o.robot), cls: "s0", band: band(o.robot, o.robotSd) }] },
            { label: "Wall (in)", lines: [{ y: cmIn(o.wallMeas), cls: "s2", dots: true }, { y: cmIn(o.wall), cls: "s3", band: band(o.wall, o.wallSd) }] },
          ], o.t, "Sample (one a second)", { aria: notice }),
          legend: legend([["Readings", "s2"], ["Robot estimate ±2σ", "s0"], ["Wall estimate ±2σ", "s3"]]),
          notice,
        };
      },
    },

    odometry_arcs: {
      title: "Odometry: straight lines vs arcs",
      intro: "A robot drives an S-bend. Two odometry updates see the same wheel distances and heading changes each loop.",
      defaults: () => ({ dtMs: 20, wMax: 1.2, length: 8, slip: 0 }),
      controls: [
        { id: "dtMs", label: "Loop period", type: "range", min: 5, max: 100, step: 5, fmt: v => v + " ms" },
        { id: "wMax", label: "Hardest turn", type: "range", min: 0, max: 4, step: 0.1, fmt: v => f(v * 180 / Math.PI, 0) + " deg/s" },
        { id: "length", label: "Path length", type: "range", min: 3, max: 15, step: 0.5, fmt: v => f(v * FT, 0) + " ft" },
        { id: "slip", label: "Wheel slip in the middle third", type: "range", min: 0, max: 10, step: 0.5, fmt: v => f(v, 1) + "%" },
      ],
      view(p, w) {
        const o = odometryArcs(p), ft = a => a.map(v => v * FT);
        const notice = p.slip > 0 ? `${f(p.slip, 1)}% slip puts it ${f(o.maxX * IN, 1)} in off even with arcs: slip outweighs the formula (straight lines: ${f(o.maxE * IN, 1)} in).`
          : `At ${p.dtMs} ms, straight lines cut each bend, up to ${f(o.maxE * IN, 2)} in off; arcs stay within ${f(o.maxX * IN, 3)} in.`;
        return {
          readouts: [["Straight lines, worst", f(o.maxE * IN, 2) + " in"], ["Arcs, worst", f(o.maxX * IN, 3) + " in"]],
          svg: plot(w, [
            { label: "Field y (ft)", equal: true, xlabels: true, lines: [{ x: ft(o.est.euler.x), y: ft(o.est.euler.y), cls: "bad" }, { x: ft(o.est.exp.x), y: ft(o.est.exp.y), cls: "s0" }, { x: ft(o.truth.x), y: ft(o.truth.y), cls: "sp", dash: true }] },
          ], ft(o.truth.x), "Field x (ft)", { aria: notice, panelH: w < 520 ? 150 : 170 })
            + plot(w, [{ label: "Error (in)", lines: [{ x: o.est.t, y: o.est.errE.map(v => v * IN), cls: "bad" }, { x: o.est.t, y: o.est.errX.map(v => v * IN), cls: "s0" }] }], o.est.t, "Time (s)", { panelH: 90 }),
          legend: legend([["True path", "sp", true], ["Straight-line update", "bad"], ["Arc update (pose exponential)", "s0"]]),
          notice,
        };
      },
    },

    response_types: {
      title: "Response types",
      intro: "One mechanism, one knob: the gain. Watch it go from creeping to ringing.",
      defaults: () => ({ K: 6.268 }),
      controls: [
        { id: "K", label: "Gain", type: "log", min: 0.5, max: 200, fmt: v => f(v, v < 10 ? 2 : 0) },
      ],
      view(p, w) {
        const o = responseTypes(p);
        const kind = o.zeta > 1.02 ? "Overdamped: it creeps up and never passes the target." : o.zeta < 0.98 ? `Underdamped: it overshoots ${f(o.overshootPct, 1)}% and rings.` : "Critically damped: the quickest rise that never passes the target.";
        const ref = K => REF_RESP[K] || (REF_RESP[K] = responseTypes({ K }, 0.0005));
        return {
          readouts: [["Damping ratio ζ", f(o.zeta, 2)], ["Overshoot", f(o.overshootPct, 1) + "%"], ["Rise 10-90%", o.rise1090 == null ? "never" : f(o.rise1090, 2) + " s"], ["Settles (2%)", f(o.settle, 2) + " s"]],
          svg: plot(w, [{ label: "Output", lines: [{ y: o.t.map(() => 1), cls: "sp", dash: true },
            { x: ref(3).t, y: ref(3).y, cls: "s1", thin: true }, { x: ref(120).t, y: ref(120).y, cls: "s2", thin: true }, { y: o.y, cls: "s0" }] }],
          o.t, "Time (s)", { aria: kind }),
          legend: legend([["Target", "sp", true], ["Your gain", "s0"], ["Gain 3 (overdamped)", "s1"], ["Gain 120 (rings)", "s2"]]),
          notice: kind,
        };
      },
    },

    aliasing: {
      title: "Fake wiggles from slow sampling",
      intro: "A wave, read at a fixed rate. Raise its frequency past half the reading rate and watch a slower fake wave appear.",
      defaults: () => ({ src: "book", freq: 1.5, rate: 2 }),
      controls: [
        { id: "src", label: "Example", type: "select",
          options: [["book", "Book: 1.5 Hz, read at 2 Hz"], ["log", "40 Hz in a 20 ms log"], ["spark", "40 Hz, read every 1 ms"], ["custom", "The sliders"]],
          set: p => { const m = { book: [1.5, 2], log: [40, 50], spark: [40, 1000] }[p.src]; if (m) [p.freq, p.rate] = m; } },
        { id: "freq", label: "The wave's frequency", type: "log", min: 0.2, max: 500, fmt: v => f(v, v < 10 ? 2 : 1) + " Hz", set: p => { p.src = "custom"; } },
        { id: "rate", label: "Readings a second", type: "log", min: 1, max: 1000, fmt: v => f(v, v < 10 ? 1 : 0) + " Hz (" + f(1000 / v, v > 100 ? 1 : 0) + " ms)", set: p => { p.src = "custom"; } },
      ],
      view(p, w) {
        const o = aliasing(p);
        const notice = o.ok ? `${f(p.freq, 2)} Hz is under half the reading rate (${f(o.nyq, 1)} Hz): the readings trace the real wave.`
          : o.seen < 1e-6 ? `${f(p.freq, 2)} Hz is a whole multiple of the reading rate: every reading lands on the same point, so the wave looks still.`
          : `${f(p.freq, 2)} Hz is past half the reading rate (${f(o.nyq, 1)} Hz), so the readings show a fake ${f(o.seen, 2)} Hz wave. Read faster, or smooth it before reading.`;
        return {
          readouts: [["Half the reading rate", f(o.nyq, 1) + " Hz"], ["The readings show", f(o.seen, 2) + " Hz"], ["Real", f(p.freq, 2) + " Hz"]],
          svg: plot(w, [{ label: "Signal", ylim: [-1.25, 1.25], lines: [
            o.blur ? { y: o.t.map(() => NaN), band: { lo: o.t.map(() => -1), hi: o.t.map(() => 1) }, cls: "s0" } : { y: o.y, cls: "s0", thin: true },
            ...(o.ok ? [] : [{ y: o.ya, cls: "s1", dash: true }]),
            { x: o.ts, y: o.ys, cls: "sp", dots: true }] }], o.t, "Time (s)", { aria: notice }),
          legend: legend([[o.blur ? "Real wave (too fast to draw: a band)" : "Real wave", "s0"], ["Readings", "sp"], ...(o.ok ? [] : [["What the readings show", "s1", true]])]),
          notice,
        };
      },
    },

    config_space: {
      title: "Arm and elevator: the safe map",
      intro: "Every point is one pose: arm angle across, elevator height up. The red notch is where the arm hits the chassis.",
      defaults: () => ({ sa: -57, sh: 6, ga: 57, gh: 6, mode: "together" }),
      controls: [
        { id: "mode", label: "How it moves", type: "select",
          options: [["straight", "Straight line"], ["together", "Around the corners"], ["one", "One joint at a time"]] },
        { id: "sa", label: "Start: arm", type: "range", min: -135, max: 135, step: 1, fmt: v => v + " deg" },
        { id: "sh", label: "Start: height", type: "range", min: 0, max: 60, step: 1, fmt: v => v + " in" },
        { id: "ga", label: "Goal: arm", type: "range", min: -135, max: 135, step: 1, fmt: v => v + " deg" },
        { id: "gh", label: "Goal: height", type: "range", min: 0, max: 60, step: 1, fmt: v => v + " in" },
      ],
      view(p, w) {
        const o = configSpace(p), xs = o.path.map(q => q.a), ys = o.path.map(q => q.h);
        const notice = o.startBad || o.goalBad ? `The ${o.startBad ? "start" : "goal"} is inside the notch: a pose the robot can't be in. Move it out.`
          : o.crosses ? "The straight move cuts through the notch: both ends are safe, but the arm would hit the chassis on the way."
          : p.mode === "one" ? `One joint at a time: ${f(o.time, 2)} s, slower but each piece is simple to check. It clears the notch by ${o.nearTxt}.`
          : o.straightCrosses ? `Around the corners, both joints moving: ${f(o.time, 2)} s. It clears by only ${o.nearTxt}: a loop that lags its plan could clip the corner.`
          : `Nothing in the way: straight there in ${f(o.time, 2)} s.`;
        const box = { x: [-135, 135, 135, -135, -135], y: [0, 0, 60, 60, 0] };
        return {
          readouts: [["Move time", f(o.time, 2) + " s"], ["Closest to the notch", o.crosses ? "crosses it" : o.nearTxt], ["Waypoints", String(Math.max(0, o.path.length - 2))]],
          svg: plot(w, [{ label: "Elevator height (in)", ylim: [-4, 64], lines: [
            { x: [-45, 45], y: [24, 24], band: { lo: [0, 0], hi: [24, 24] }, cls: "bad", thin: true },
            { x: box.x, y: box.y, cls: "ok", thin: true },
            ...(o.straightCrosses && p.mode !== "straight" ? [{ x: [p.sa, p.ga], y: [p.sh, p.gh], cls: "bad", dash: true, thin: true }] : []),
            { x: xs, y: ys, cls: o.crosses ? "bad" : "s0" },
            { x: xs, y: ys, cls: o.crosses ? "bad" : "s0", dots: true },
            { x: [p.sa, p.ga], y: [p.sh, p.gh], cls: "sp", dots: true }] }],
          xs, "Arm angle (deg)", { aria: notice, xlim: [-150, 150], panelH: w < 520 ? 170 : 200 }),
          legend: legend([["Path", o.crosses ? "bad" : "s0"], ["Start and goal", "sp"], ["Notch: arm hits the chassis", "bad"], ["Allowed poses", "ok"]]),
          notice,
        };
      },
    },

    flywheel_mpc: {
      title: "Model predictive control",
      intro: "The book's flywheel, spun to 9000 rpm by an MPC that plans ahead with the volts boxed in, beside LQR plus feedforward.",
      defaults: () => ({ N: 1, vmax: 12, cmp: true }),
      controls: [
        { id: "N", label: "Steps it plans ahead (0.1 s each)", type: "range", min: 1, max: 8, step: 1, fmt: v => v + (v > 1 ? " steps" : " step") },
        { id: "vmax", label: "Volt limit", type: "range", min: 2, max: 12, step: 0.5, fmt: v => f(v, 1) + " V" },
        { id: "cmp", label: "Show LQR plus feedforward", type: "check" },
      ],
      view(p, w) {
        const o = flywheelMpc(p), rpm = a => a.map(v => v * RPM);
        const notice = p.vmax < 12 && o.spinMpc != null ? `With ${f(p.vmax, 1)} V allowed, MPC never asks for more (peak ${f(o.peakU, 2)} V): it spins up in ${f(o.spinMpc, 2)} s, within its limit.`
          : `MPC and LQR plus feedforward differ by at most ${f(o.maxDiffPct, 1)}% of the target: for a plain flywheel they are nearly the same controller. MPC earns its cost when there are limits to respect.`;
        const lines = [{ y: rpm(o.r), cls: "sp", dash: true }];
        if (p.cmp) lines.push({ y: rpm(o.xl), cls: "s1", thin: true });
        lines.push({ y: rpm(o.x), cls: "s0" });
        const ul = p.cmp ? [{ y: o.ul, cls: "s1", thin: true }] : [];
        return {
          readouts: [["MPC to 98%", o.spinMpc == null ? "never" : f(o.spinMpc, 2) + " s"], ["LQR + FF to 98%", o.spinLqr == null ? "never" : f(o.spinLqr, 2) + " s"],
            ["MPC's peak", f(o.peakU, 2) + " V"], ["Most apart", f(o.maxDiffPct, 1) + "%"]],
          svg: plot(w, [
            { label: "Speed (rpm)", lines },
            { label: "Volts", ylim: [-13, 13], lines: ul.concat([{ y: o.u, cls: "s0" }, { y: o.t.map(() => p.vmax), cls: "bad", dash: true, thin: true }, { y: o.t.map(() => -p.vmax), cls: "bad", dash: true, thin: true }]) },
          ], o.t, "Time (s)", { aria: notice }),
          legend: legend([["Setpoint", "sp", true], ["MPC", "s0"], ...(p.cmp ? [["LQR + feedforward", "s1"]] : []), ["Volt limit", "bad", true]]),
          notice,
        };
      },
    },

    motor_order: {
      title: "A motor: with and without its coil's lag",
      intro: "The same volts stepped onto a motor. The simple model lets current jump at once; the full one lets the coil's inductance slow it.",
      defaults: () => ({ preset: "NEO V1.1", uH: 50, load: 0.5, volts: 12 }),
      controls: [
        { id: "preset", label: "Motor", type: "select",
          options: [["NEO V1.1", "NEO V1.1"], ["NEO 2.0", "NEO 2.0"], ["NEO Vortex", "NEO Vortex"], ["NEO 550", "NEO 550"], ["book", "Book example motor"]],
          set: p => { if (p.preset === "book") { p.uH = 230; p.load = 0.011; } else if (p.load <= 0.0111) { p.load = 0.5; p.uH = 50; } } },
        { id: "uH", label: "Coil inductance (assumed: REV publishes none)", type: "log", min: 5, max: 1000, fmt: v => f(v, 0) + " µH" },
        { id: "load", label: "Inertia on the shaft", type: "log", min: 0.011, max: 50, fmt: v => f(v, v < 1 ? 3 : 1) + " lb·in²" },
        { id: "volts", label: "Volts stepped on", type: "range", min: 1, max: 12, step: 0.5, fmt: v => f(v, 1) + " V" },
      ],
      view(p, w) {
        const o = motorOrder(p), ms = a => a.map(v => v * 1000), rpm = a => a.map(v => v * RPM);
        const notice = o.ratio > 20 ? `The current builds in about ${f(3 * o.tauE * 1000, 2)} ms (inductance / resistance = ${f(o.tauE * 1000, 2)} ms); the speed takes about ${f(3 * o.tauM * 1000, 0)} ms. The coil is ${f(o.ratio, 0)} times quicker, so FRC models leave it out.`
          : `Here the coil's lag (${f(o.tauE * 1000, 2)} ms) is slower than the spin-up (${f(o.tauM * 1000, 2)} ms): with almost nothing on the shaft, inductance matters, and the simple model is off.`;
        return {
          readouts: [["Coil's time constant", f(o.tauE * 1000, 3) + " ms"], ["Spin-up time constant", f(o.tauM * 1000, 1) + " ms"], ["Ratio", f(o.ratio, 0) + "x"], ["Speeds differ after", f(o.afterPct, 2) + "%"]],
          svg: plot(w, [{ label: "Speed (rpm)", lines: [{ y: rpm(o.slow.w1), cls: "s1", dash: true }, { y: rpm(o.slow.w2), cls: "s0" }] }], ms(o.slow.t), "Time (ms)", { aria: notice, panelH: w < 520 ? 110 : 120 })
            + plot(w, [{ label: "Current (A)", lines: [{ y: o.fast.i1, cls: "s1", dash: true }, { y: o.fast.i2, cls: "s0" }] }], ms(o.fast.t), "Time (ms), the first moments", { panelH: w < 520 ? 110 : 120 }),
          legend: legend([["Without inductance (first order)", "s1", true], ["With inductance (second order)", "s0"]]),
          notice,
        };
      },
    },
  };

  // ================================================================ controls and mounting
  const LOGN = 1000;
  const toSlider = (c, v) => (c.type === "log" ? Math.round(Math.log(v / c.min) / Math.log(c.max / c.min) * LOGN) : v);
  const fromSlider = (c, s) => (c.type === "log" ? c.min * Math.pow(c.max / c.min, s / LOGN) : Number(s));
  function controlHtml(name, c, p) {
    const id = `tr-${name}-${c.id}-${uid}`;
    if (c.type === "check") return `<label class="tr-ctl tr-check"><input type="checkbox" data-c="${c.id}" ${p[c.id] ? "checked" : ""}> ${escH(c.label)}</label>`;
    if (c.type === "select") return `<label class="tr-ctl" for="${id}"><span class="tr-lab">${escH(c.label)}</span>
      <select id="${id}" data-c="${c.id}" data-tip="learn.trainer-pick">${c.options.map(([v, l]) => `<option value="${escH(v)}" ${String(v) === String(p[c.id]) ? "selected" : ""}>${escH(l)}</option>`).join("")}</select></label>`;
    const min = c.type === "log" ? 0 : c.min, max = c.type === "log" ? LOGN : c.max, step = c.type === "log" ? 1 : c.step;
    return `<label class="tr-ctl" for="${id}"><span class="tr-lab">${escH(c.label)} <output class="mono">${escH(c.fmt ? c.fmt(p[c.id]) : p[c.id])}</output></span>
      <input type="range" id="${id}" data-c="${c.id}" min="${min}" max="${max}" step="${step}" value="${toSlider(c, p[c.id])}" aria-label="${escH(c.label)}"></label>`;
  }

  function mountOne(el) {
    const name = el.dataset.trainer, def = DEFS[name];
    if (!def || el.dataset.mounted) return;
    el.dataset.mounted = "1";
    uid++;
    let p = def.defaults(), frame = 0;
    const by = id => def.controls.find(c => c.id === id);
    el.innerHTML = `<div class="tr-head"><b>Try it: ${escH(def.title)}</b><button class="btn small" data-reset>Reset</button></div>
      <p class="small muted tr-intro">${escH(def.intro)}</p><div class="tr-ctls"></div><div class="tr-read"></div>
      <div class="tr-out"></div><div class="tr-leg"></div><p class="tr-notice" aria-live="polite"></p>
      <p class="small muted tr-credit">Ported from the Python examples in Tyler Veness's <a href="https://github.com/calcmogul/controls-engineering-in-frc" target="_blank" rel="noopener">Controls Engineering in FRC</a> (BSD license).</p>`;
    const ctls = el.querySelector(".tr-ctls");
    const drawControls = () => { ctls.innerHTML = def.controls.filter(c => !c.when || c.when(p)).map(c => controlHtml(name, c, p)).join(""); };
    const draw = () => {
      frame = 0;
      const w = Math.min(el.querySelector(".tr-out").clientWidth || el.clientWidth || 600, 900);
      let v;
      try { v = def.view(p, w); } catch (err) { v = { svg: "", notice: "This trainer couldn't run: " + err.message, readouts: [] }; }
      el.querySelector(".tr-read").innerHTML = (v.readouts || []).map(([k, x]) => `<span>${escH(k)} <b class="mono">${escH(x)}</b></span>`).join("");
      el.querySelector(".tr-out").innerHTML = v.svg;
      el.querySelector(".tr-leg").innerHTML = v.legend || "";
      el.querySelector(".tr-notice").textContent = v.notice || "";
    };
    const later = () => { if (!frame) frame = (window.requestAnimationFrame || (fn => setTimeout(fn, 16)))(draw); };
    el.addEventListener("input", e => {
      const id = e.target.dataset && e.target.dataset.c, c = id && by(id);
      if (!c) return;
      if (c.type === "check") p[id] = e.target.checked;
      else if (c.type === "select") p[id] = c.num ? Number(e.target.value) : e.target.value;
      else {
        p[id] = fromSlider(c, e.target.value);
        const out = e.target.closest(".tr-ctl").querySelector("output");
        if (out) out.textContent = c.fmt ? c.fmt(p[id]) : p[id];
      }
      if (c.set) c.set(p);
      if (c.set || c.type === "select") drawControls();    // dependent controls move, or appear
      later();
    });
    el.addEventListener("click", e => {
      if (!e.target.closest("[data-reset]")) return;
      p = def.defaults(); drawControls(); later();
    });
    drawControls();
    draw();
    if (window.ResizeObserver) {
      let lastW = 0;
      new ResizeObserver(() => { const w = el.clientWidth; if (Math.abs(w - lastW) > 8) { lastW = w; later(); } }).observe(el);
    }
  }
  function mount(root) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll(".trainer[data-trainer]").forEach(mountOne);
  }

  return { mount, NAMES: Object.keys(DEFS), DEFS, sim };
})();

if (typeof module !== "undefined" && module.exports) module.exports = Trainers;
