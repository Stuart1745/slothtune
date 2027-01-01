// The robot from above: every wheel where it points, the faint wheel where it was told to point,
// the speed arrows, and each corner's ring. Live draws one; a Troubleshoot check page draws another
// for its hand test (decision 116). A test mode marks each corner with one verdict: its ring's state
// and a large badge (a symbol, a signed number, its unit), and puts an accent bar under the corner
// to do next. Accent means "do this"; a state color always means a verdict.
"use strict";

const RobotView = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  };
  // Direction (deg, CCW from forward) to a screen-space rotation for an element drawn pointing up.
  const rot = deg => -deg;
  // An arrow up the wheel, as long as the speed is against the top speed (pointing back when negative).
  const ARROW = 70;
  function arrow(len) {
    if (!Number.isFinite(len) || Math.abs(len) < 2) return "";
    const s = Math.sign(len), tip = -len, head = Math.min(9, Math.abs(len) / 2);
    return `M 0 0 L 0 ${tip} M -6 ${tip + s * head} L 0 ${tip} L 6 ${tip + s * head}`;
  }
  // The robot's top module speed: from the robot, else the config check, else a NEO-ish 4.5 m/s.
  function topSpeed() {
    const r = (App.state && App.state.robot) || {}, lint = (App.lint && App.lint.summary) || {};
    return [r.max_module_speed, lint.max_module_speed_mps].find(v => Number.isFinite(v) && v > 0.5) || 4.5;
  }

  function create(svg) {
    const v = { pods: [], built: false, key: null, marks: {} };

    // Robot frame (+x forward, +y left) to screen (up, left): screen x = -y, screen y = -x.
    v.build = (locations, names) => {
      svg.innerHTML = "";
      const maxR = Math.max(0.2, ...locations.map(([x, y]) => Math.max(Math.abs(x), Math.abs(y))));
      const k = 120 / maxR;
      el("rect", { x: -150, y: -150, width: 300, height: 300, rx: 10, class: "frame" }, svg);
      el("text", { x: 0, y: -160, "text-anchor": "middle", class: "front" }, svg).textContent = "FRONT";
      const head = el("path", { d: "M 0 -30 L 0 30 M -10 -18 L 0 -30 L 10 -18", class: "head-arrow", "data-tip": "live.heading" }, svg);
      v.pods = locations.map(([x, y], i) => {
        const g = el("g", { transform: `translate(${-y * k} ${-x * k})` }, svg);
        const ring = el("circle", { r: 34, class: "pod-ring", "data-tip": "live.ring" }, g);
        // The setpoint as a ghost: a faint wheel where it was told to point, and a faint arrow for the
        // speed it was told; the black wheel and the solid arrow are what it really does.
        const ghost = el("rect", { x: -7, y: -22, width: 14, height: 44, rx: 3, class: "ghost-wheel", "data-tip": "live.ghost" }, g);
        const ghostVel = el("path", { d: "", class: "ghost-vel", "data-tip": "live.ghost-speed" }, g);
        const wheel = el("rect", { x: -7, y: -22, width: 14, height: 44, rx: 3, class: "wheel", "data-tip": "live.wheel" }, g);
        // The speed arrow sits on a casing in the panel color, so it reads against the dark wheel.
        const velCase = el("path", { d: "", class: "vel-case" }, g);
        const vel = el("path", { d: "", class: "vel ok", "data-tip": "live.speed" }, g);
        const front = x > 0;
        const lbl = el("text", { x: 0, y: (front ? -44 : 56), "text-anchor": "middle", class: "lbl" }, g);
        lbl.textContent = abbr(names[i]);
        // The corner to do next: an accent bar under its name.
        const target = el("rect", { x: -16, y: (front ? -40 : 60), width: 32, height: 4, rx: 2, class: "target" }, g);
        target.style.display = "none";
        // The angle and speed sit inside the frame on the corner's own side, clear of the frame line
        // (centered under the ring they ran over the frame at the corners).
        const px = -y * k, side = px < -1 ? -1 : px > 1 ? 1 : 0;
        const val = el("text", { x: side ? side * 144 - px : 0, y: (front ? 54 : -42),
          "text-anchor": side < 0 ? "start" : side > 0 ? "end" : "middle", class: "val" }, g);
        const badge = el("text", { x: 0, y: (front ? 62 : -46), "text-anchor": "middle", class: "verdict" }, g);
        badge.style.display = "none";
        return { ring, ghost, ghostVel, wheel, velCase, vel, val, badge, target };
      });
      v.pods.head = head;
      v.built = true;
      v.key = JSON.stringify([locations, names]);
      for (const i in v.marks) v.mark(+i, v.marks[i].state, v.marks[i].text);
    };

    // One corner's verdict: its ring's state and its badge (null clears both).
    v.mark = (i, state, text) => {
      if (state == null) delete v.marks[i]; else v.marks[i] = { state, text };
      const p = v.pods[i];
      if (!p) return;
      if (state == null) {
        p.ring.removeAttribute("data-state");
        p.badge.style.display = "none";
        p.val.style.display = "";
        return;
      }
      p.ring.setAttribute("data-state", state);
      p.badge.setAttribute("data-state", state);
      p.badge.textContent = text ? `${Verdict.GLYPH[state]} ${text}` : Verdict.GLYPH[state];
      p.badge.style.display = "";
      p.val.style.display = "none";
    };
    v.clearMarks = () => { for (const i of Object.keys(v.marks)) v.mark(+i, null); };
    v.target = i => v.pods.forEach((p, k) => { p.target.style.display = k === i ? "" : "none"; });

    // Every wheel, arrow and ring from a live frame. A corner with a mark keeps it: the test owns it.
    v.paint = (L, rulesOf) => {
      const live = L.live, n = (live.steer || []).length;
      if (!v.built || v.pods.length !== n || v.key !== JSON.stringify([L.locations, L.names])) v.build(L.locations, L.names);
      // Against the top speed, not the fastest wheel now: the arrows grow as the robot speeds up.
      const vmax = Math.max(topSpeed(), ...(live.v_sp || []).map(Math.abs), ...(live.v || []).map(Math.abs));
      for (let i = 0; i < n; i++) {
        const p = v.pods[i];
        const a = live.steer[i], sp = live.steer_sp[i], s = live.v[i], ssp = live.v_sp[i];
        // Written only when it changes: a robot at rest sends the same frame ten times a second.
        setAttr(p.wheel, "transform", `rotate(${rot(a)})`);
        setAttr(p.ghost, "transform", `rotate(${rot(isFinite(sp) ? sp : a)})`);
        if (p.ghost.style.display !== (isFinite(sp) ? "" : "none")) p.ghost.style.display = isFinite(sp) ? "" : "none";
        const len = Math.min(1, Math.abs(s) / vmax) * ARROW * Math.sign(s || 0);
        for (const line of [p.velCase, p.vel]) {
          setAttr(line, "d", arrow(len));
          setAttr(line, "transform", `rotate(${rot(a)})`);
        }
        const lenSp = isFinite(ssp) ? Math.min(1, Math.abs(ssp) / vmax) * ARROW * Math.sign(ssp || 0) : NaN;
        setAttr(p.ghostVel, "d", arrow(lenSp));
        setAttr(p.ghostVel, "transform", `rotate(${rot(isFinite(sp) ? sp : a)})`);
        // The monitor's own verdicts (monitor.py: its thresholds and hold times, the robot's too), so
        // the arrow never says WRONG WAY or behind while What looks wrong stays empty.
        const rules = rulesOf((L.names || [])[i]);
        setAttr(p.vel, "class", "vel " + (rules.has("drive_backwards") ? "bad" : rules.has("drive_lagging") ? "lag" : "ok"));
        if (!(i in v.marks)) {
          if (rules.size) setAttr(p.ring, "data-state", "bad");
          else p.ring.removeAttribute("data-state");
        }
        const word = `${fmt(a, 1)}°  ${U.speed(s)}`;
        if (p.val.textContent !== word) p.val.textContent = word;
      }
      setAttr(v.pods.head, "transform", `rotate(${rot(live.heading || 0)})`);
    };
    v.reset = () => { v.built = false; v.key = null; svg.innerHTML = ""; };
    return v;
  }

  return { create };
})();

// One hand test at a time, against the connected robot, for whichever screen shows it (Live, or a
// Troubleshoot check). The motors coast for it: the robot's capture test, as the Guide's hand check
// runs it, 120 s at most, so started again while the hand test goes on. Stop, ABORT or the last
// corner ends it.
const HandRun = (() => {
  let s = null, running = false, err = null;
  const listeners = [];
  const emit = () => listeners.forEach(f => { try { f(); } catch (e) { console.error(e); } });
  function coast() {
    if (!running) return;
    App.runTest("capture", "ALL", { duration_s: 120, coast: 1 })  // needs-library: [data-hand-go]
      .then(() => { if (running && s && !s.done) coast(); })
      .catch(e => { if (running) { err = String(e.message || e); running = false; emit(); } });
  }
  function start(kinds) {
    if (!App.connected()) { err = "Connect to the robot (or the simulator) first."; emit(); return; }
    // One at a time: a second start would ask for a second capture, which the robot refuses while
    // the first coasts on with nobody stopping it.
    if (running) { err = "A hand test is already running: stop it first."; emit(); return; }
    s = HandTest.create((App.live && App.live.names) || App.modules(), kinds);
    err = null; running = true;
    coast();
    emit();
  }
  function stop() {
    if (running) { running = false; App.api("/api/abort", {}).catch(() => {}); keep(); }
    emit();
  }
  // Decision 768: a test that ended is kept for the Troubleshoot checks it runs beside, and for the case
  // being worked. One stopped early only when it had found a swap or a wrong direction by then.
  function keep() {
    if (!s.done && !s.results.some(r => r.what === "swap" || r.what === "back")) return;
    App.api("/api/trouble/hand", { kinds: s.kinds, done: s.done, results: s.results.map(r => ({ kind: r.kind, name: r.name, what: r.what, text: r.text })) })
      .then(r => { if (r && r.kept) App.emit("hand", r); }).catch(() => {});
  }
  App.on("live", L => {
    if (!running || !L || !L.live) return;
    HandTest.step(s, L.live, performance.now() / 1000);
    if (s.done) { running = false; App.api("/api/abort", {}).catch(() => {}); keep(); }
    emit();
  });
  App.on("state", st => { if (running && !st.connected) { running = false; err = "The robot disconnected."; emit(); } });
  return { start, stop, on: f => listeners.push(f), now: () => ({ s, running, err }) };
})();

// The hand test and the straight check on a drawing: the one-line result, each corner's mark, the
// corner to do next, and Start/Stop. Live's modes and a Troubleshoot check draw the same panel.
const RobotPanels = (() => {
  const say = (el, html) => { if (el._h !== html) { el._h = html; el.innerHTML = html; } };
  const RANK = { bad: 3, warn: 2, ok: 1 };
  // What a screen reader hears: not the result line itself (it carries readings that change ten times
  // a second), but its own polite region beside it, told only when the words change, and at most
  // once every 2 s, the last words winning.
  const QUIET_MS = 2000;
  function announce(resultEl, text) {
    let sr = resultEl._sr;
    if (!sr) {
      sr = resultEl._sr = document.createElement("p");
      sr.className = "sr-status";
      sr.setAttribute("aria-live", "polite");
      resultEl.after(sr);
    }
    if (sr._want === text) return;
    sr._want = text;
    const put = () => { sr._timer = null; sr._at = performance.now(); if (sr.textContent !== sr._want) sr.textContent = sr._want; };
    if (sr._timer) return;
    const wait = QUIET_MS - (performance.now() - (sr._at || -QUIET_MS));
    if (wait <= 0) put(); else sr._timer = setTimeout(put, wait);
  }

  // The controls change a few times a test, not with every frame: rebuilt only when their text does,
  // so a click on Stop isn't lost to a rebuild under the mouse, and focus stays on it.
  function controls(ctlEl, html, bind) {
    if (ctlEl._h === html) return;
    ctlEl._h = html;
    ctlEl.innerHTML = html;
    bind();
  }
  function hand(view, resultEl, ctlEl, kinds) {
    const { s, running, err } = HandRun.now();
    const ours = s && s.kinds.join() === kinds.join();
    if (running && ours) {
      const st = s.steps[s.at];
      say(resultEl, esc(HandTest.prompt(s) || ""));
      announce(resultEl, HandTest.prompt(s) || "");
      view.target(s.shownAt == null && !s.waiting ? s.names.indexOf(st.name) : null);
      HandTest.marks(s, st.kind).forEach((m, i) => view.mark(i, m ? m.state : null, m ? m.text : null));
      controls(ctlEl, `<span class="small muted">${s.at + 1} of ${s.steps.length} · ${st.kind === "wheel" ? "wheels" : "steering"}</span>
        <button class="btn small" data-hand-stop data-tip="live.hand-stop">Stop</button>`,
        () => { $("[data-hand-stop]", ctlEl).onclick = () => HandRun.stop(); });
      return;
    }
    if (running) {
      // Another screen's hand test: say so, and offer only its Stop.
      say(resultEl, Verdict.html("idle", "A hand test is running on another screen."));
      announce(resultEl, "A hand test is running on another screen.");
      controls(ctlEl, `<button class="btn small" data-hand-stop data-tip="live.hand-stop">Stop it</button>`,
        () => { $("[data-hand-stop]", ctlEl).onclick = () => HandRun.stop(); });
      return;
    }
    view.target(null);
    if (ours && s.results.length) {
      // Each corner's worst verdict across what was moved.
      s.names.forEach((n, i) => {
        const r = s.results.filter(x => x.name === n).sort((a, b) => RANK[b.state] - RANK[a.state])[0];
        view.mark(i, r ? r.state : null, r ? r.badge : null);
      });
      const sum = HandTest.summary(s);
      say(resultEl, Verdict.html(sum.state, esc(s.done ? sum.text : "Stopped. " + sum.text)));
      announce(resultEl, s.done ? sum.text : "Stopped. " + sum.text);
    } else {
      say(resultEl, err ? Verdict.html("warn", esc(err)) : "");
      announce(resultEl, err || "");
    }
    const what = kinds.length > 1 ? "each wheel rolled, then each module turned" : kinds[0] === "wheel" ? "each wheel rolled" : "each module turned";
    controls(ctlEl, `<button class="btn primary" data-hand-go data-needs-library data-tip="live.hand-go">${ours ? "Start again" : "Start the hand test"}</button>
      <span class="hint">Disabled; wheels straight, bevel gears LEFT. Then ${what}, one corner at a time.</span>`,
      () => { $("[data-hand-go]", ctlEl).onclick = () => { view.clearMarks(); HandRun.start(kinds); }; });
  }

  function straight(view, resultEl, L) {
    const r = HandTest.straight(L.live.steer || [], L.names || []);
    r.forEach((m, i) => view.mark(i, m.state, m.text));
    const notes = r.map(m => m.note).filter(Boolean), allOk = r.length && r.every(m => m.state === "ok");
    say(resultEl, notes.length ? Verdict.html("bad", esc(notes.join(" "))) : allOk
      ? Verdict.html("ok", "Every wheel reads straight within 1°.") : "");
    announce(resultEl, notes.length ? r.map(m => m.said).filter(Boolean).join(" ") : allOk ? "Every wheel reads straight within 1°." : "");
  }

  const STRAIGHT_HINT = `<span class="hint">Disabled; every wheel straight against a straight-edge, bevel gears LEFT; hold still.</span>`;
  return { hand, straight, STRAIGHT_HINT };
})();
