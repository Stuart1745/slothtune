// The hand test and the straight check (decision 116, from the FRC mentor and UX reviews), as pure
// functions of live frames so they can be tested without a page.
//
// Hand test: the tool names one corner at a time, "Roll FL", then "Turn FL", and watches every
// corner's numbers. Rolling all four at once (the hand check) shows each one's direction but can't
// show a swap; one at a time, the corner whose numbers move is the corner that file really drives.
// Each step ends when a corner moves 0.05 m (2.0 in) of wheel or 20° of steering (the hand check's
// min_travel, advisor.py), or after 20 s, and its verdict shows for a moment before the next.
//
// Straight check: every wheel set straight should read 0° within 1° (session.py, diagnose.py); near
// 180° the module was turned with its bevel gear the other way.
"use strict";

const HandTest = (() => {
  const WHEEL_M = 0.05, STEER_DEG = 20, TIMEOUT_S = 20, SHOW_S = 1.5, STRAIGHT_DEG = 1, HALF_TURN = 170;
  // Before each corner every wheel must be still this long: one still rolling from the last step
  // would move first and be blamed for the next corner.
  const CALM_S = 0.4, CALM_M = 0.002, CALM_DEG = 0.5;
  const IN_PER_M = 39.3701;
  const short = n => ({ frontleft: "FL", frontright: "FR", backleft: "BL", backright: "BR" }[n] || n);

  // kinds: ["wheel"], ["steer"] or both, in that order; every corner for each.
  function create(names, kinds) {
    return { names: names.slice(), kinds: kinds.slice(), steps: kinds.flatMap(k => names.map(n => ({ kind: k, name: n }))),
      at: 0, base: null, prev: null, acc: null, t0: null, shownAt: null, results: [], done: false,
      waiting: true, calmPrev: null, calmSince: null };
  }

  const amount = (kind, x) => kind === "wheel" ? `${signed(x * IN_PER_M, 1)} in` : `${signed(x, 0)}°`;

  // What one finished step means, for the corner the person was told to move (target). what: "ok", "swap",
  // "back" or "nothing", for the checks that ask about one of them (decision 768).
  function judge(s, step, mover, net, timedOut) {
    const t = s.names.indexOf(step.name), T = short(step.name), verb = step.kind === "wheel" ? "Rolled" : "Turned";
    const r = { kind: step.kind, name: step.name, mover: mover >= 0 ? s.names[mover] : null, net };
    const part = step.kind === "wheel" ? "drive" : "angle";
    if (timedOut) {
      return { ...r, what: "nothing", state: "warn", badge: "nothing", text: `${T}: nothing moved in ${TIMEOUT_S} s. Is its ${step.kind === "wheel" ? "drive" : "absolute"} encoder read?` };
    }
    if (mover !== t) {
      const M = short(s.names[mover]);
      return { ...r, what: "swap", state: "bad", badge: `${M} moved`,
        text: `${verb} ${T}, ${M} moved ${amount(step.kind, net)}: the ${part} IDs in ${step.name}.json and ${s.names[mover]}.json are swapped.` };
    }
    if (net < 0) {
      return { ...r, what: "back", state: "bad", badge: amount(step.kind, net),
        text: step.kind === "wheel"
          ? `${T} counts backwards: flip inverted.drive in ${step.name}.json.`
          : `${T}'s angle went down turning counter-clockwise: flip absoluteEncoderInverted in ${step.name}.json.` };
    }
    return { ...r, what: "ok", state: "ok", badge: amount(step.kind, net), text: `${T} ${step.kind === "wheel" ? "rolled" : "turned"} ${amount(step.kind, net)}, the right way.` };
  }

  // One live frame (live.pos in meters, live.steer in degrees) at time t, in seconds.
  function step(s, live, t) {
    if (s.done) return s;
    if (s.shownAt != null) {
      if (t - s.shownAt < SHOW_S) return s;
      s.at++; s.shownAt = null; s.base = null; s.waiting = true; s.calmPrev = null;
      if (s.at >= s.steps.length) { s.done = true; return s; }
    }
    const st = s.steps[s.at], wheel = st.kind === "wheel";
    const vals = wheel ? live.pos : live.steer;
    if (!vals || vals.length !== s.names.length || vals.some(x => !Number.isFinite(x))) return s;
    if (s.base == null) {
      if (s.calmPrev == null) { s.calmPrev = vals.slice(); s.calmSince = t; return s; }
      const moving = vals.some((x, i) => Math.abs(wheel ? x - s.calmPrev[i] : wrap180(x - s.calmPrev[i])) > (wheel ? CALM_M : CALM_DEG));
      s.calmPrev = vals.slice();
      if (moving) { s.calmSince = t; return s; }
      if (t - s.calmSince < CALM_S) return s;
      s.waiting = false; s.calmPrev = null;
      s.base = vals.slice(); s.prev = vals.slice(); s.acc = vals.map(() => 0); s.t0 = t;
      return s;
    }
    for (let i = 0; i < vals.length; i++) s.acc[i] += wheel ? vals[i] - s.prev[i] : wrap180(vals[i] - s.prev[i]);
    s.prev = vals.slice();
    let mover = -1, big = 0;
    s.acc.forEach((x, i) => { if (Math.abs(x) > big) { big = Math.abs(x); mover = i; } });
    if (big >= (wheel ? WHEEL_M : STEER_DEG)) {
      s.results.push(judge(s, st, mover, s.acc[mover], false));
      s.shownAt = t;
    } else if (t - s.t0 >= TIMEOUT_S) {
      s.results.push(judge(s, st, -1, 0, true));
      s.shownAt = t;
    }
    return s;
  }

  // What to tell the person now.
  function prompt(s) {
    if (s.done) return null;
    const st = s.steps[s.at], T = short(st.name);
    if (s.shownAt != null) return s.results[s.results.length - 1].text;
    if (s.waiting) return "Let go: waiting for every wheel to stop.";
    return st.kind === "wheel"
      ? `Roll ${T}: its top toward the front, one turn. Only ${T}.`
      : `Turn ${T} counter-clockwise from above, a quarter turn. Only ${T}.`;
  }

  // The newest verdict for each corner and kind: [{state, badge, text}] in names order.
  function marks(s, kind) {
    return s.names.map(n => {
      const r = s.results.filter(x => x.name === n && x.kind === kind).pop();
      return r ? { state: r.state, text: r.badge } : null;
    });
  }

  function summary(s) {
    const bad = s.results.filter(r => r.state !== "ok");
    if (!bad.length) return { state: "ok", text: "Every corner moved alone, and the right way." };
    return { state: bad.some(r => r.state === "bad") ? "bad" : "warn", text: bad.map(r => r.text).join(" ") };
  }

  // Every wheel set straight: [{state, text, note, said}] for each corner (text for its badge, note
  // for the sentence under the drawing, said for a screen reader: the same verdict without the
  // reading, which changes every frame).
  function straight(steer, names) {
    return steer.map((a, i) => {
      const T = short((names || [])[i] || "");
      if (!Number.isFinite(a)) return { state: "idle", text: "–", note: "", said: "" };
      const off = wrap180(a);
      if (Math.abs(off) > HALF_TURN) {
        return { state: "bad", text: `${signed(off, 0)}°`, note: `${T} reads half a turn out: set its bevel gear to the LEFT like the others, or its offset is 180° out.`,
          said: `${T} reads half a turn out.` };
      }
      const ok = Math.abs(off) <= STRAIGHT_DEG;
      return { state: ok ? "ok" : "bad", text: `${signed(off, 1)}°`, note: ok ? "" : `${T} reads ${signed(off, 1)}° set straight: capture its offset again.`,
        said: ok ? "" : `${T} is not straight: capture its offset again.` };
    });
  }

  return { create, step, prompt, marks, summary, straight, WHEEL_M, STEER_DEG, TIMEOUT_S, STRAIGHT_DEG };
})();
