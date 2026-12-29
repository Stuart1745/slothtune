// The timeline (decision 440): one match log as what the robot was doing. Lanes on one clock: the
// log's errors, warnings and alerts; the commands that were running, nested the way the robot code
// grouped them and colored by the mechanism they use; the motors working; the buttons held; and under
// them the battery, the current, the CAN bus, the loop time and the wheel speed. Pick a problem, or
// tap anywhere, and the card beside it says what was running then, what had just started and what
// had just ended. Above the card: what the problems bunch up under (decision 432), a place to look,
// never proof. The server reads the log (activity.py); this draws it.
//
//   Timeline.mount(el, doc, { key })
"use strict";

const Timeline = (() => {
  const ROW = 22, COLORS = 6, NEAR_S = 0.3;
  const LEVEL = { error: "Error", warn: "Warning", info: "Note" };
  const STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800];
  const HOW = { finished: "finished", interrupted: "interrupted", running: "still running when the log ended" };
  const MODE = { auto: "Auto", teleop: "Teleop", disabled: "Disabled" };
  // Each mark's shape says its level too, never the color alone: a diamond, a triangle, a dot.
  const GLYPH = { error: "M7 1.2 12.8 7 7 12.8 1.2 7z", warn: "M7 1.6 13 12.4H1z", info: "M7 3.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 1 0 0-7z" };
  const glyph = lv => `<svg viewBox="0 0 14 14" aria-hidden="true"><path d="${GLYPH[lv] || GLYPH.info}"/></svg>`;
  const secs = s => s >= 10 ? s.toFixed(0) : s >= 1 ? s.toFixed(1) : s.toFixed(2);

  const AROUND_S = 5, DRIVE_SHARE = 0.6;      // seconds kept each side of the driving; more of the log than this and it opens whole
  const DRAWN = 1500;                         // points a line is drawn with: a longer stretch keeps each slice's lowest or highest

  // Decision 625: the driving, when a robot was left on around a short drive; null when it is most of the log.
  function driving(phases, end) {
    const on = phases.filter(p => p[2] !== "disabled");
    if (!on.length) return null;
    const a = Math.max(0, on[0][0] - AROUND_S), b = Math.min(end, on[on.length - 1][1] + AROUND_S);
    return b - a < DRIVE_SHARE * end ? [a, b] : null;
  }

  // The points to draw of values[i0..i1): [where, value], never more than about DRAWN, and a slice's dip or spike stays.
  function thin(values, i0, i1, low) {
    const by = Math.max(1, Math.ceil((i1 - i0) / DRAWN)), out = [];
    for (let i = i0 - i0 % by; i < i1; i += by) {
      const some = values.slice(i, i + by).filter(v => v != null);
      out.push([i + by / 2, some.length ? (low ? Math.min(...some) : Math.max(...some)) : null]);
    }
    return out;
  }

  function mount(el, d, o = {}) {
    const key = o.key || "tl";
    const end = Math.max(d.end || 0, 1);
    const C = d.commands || { blocks: [], instants: [], needs: [], rows: 0, logged: false };
    const needs = C.needs || [], marks = d.marks || [], lanes = d.lanes || [], strips = d.strips || [];
    const phases = d.phases || [];
    let t0 = 0, t1 = end, at = null, noDefaults = true, mech = "", hot = null;
    const drive = driving(phases, end);
    if (drive) [t0, t1] = drive;

    const colorOf = b => { const i = needs.indexOf((b.needs || [])[0]); return i < 0 ? "n" : String(i % COLORS); };
    const pct = t => (t - t0) / (t1 - t0) * 100;
    const phaseAt = t => phases.find(p => t >= p[0] && t < p[1]) || phases[phases.length - 1] || null;
    const when = t => {
      const p = phaseAt(t);
      return p && p[2] !== "disabled" ? `${p[2]} +${(t - p[0]).toFixed(1)} s` : `${t.toFixed(1)} s into the log${p ? ", disabled" : ""}`;
    };
    const shown = b => !(noDefaults && b.idle) && (!mech || (b.needs || []).includes(mech));
    const span = (b, cls, row, text, tip) => {
      const a = Math.max(b.t0, t0), e = Math.min(b.t1, t1);
      if (e < t0 || a > t1 || (e <= a && b.t1 > b.t0)) return "";
      const l = pct(a), w = Math.max(pct(e) - l, 0.12);
      return `<span class="tl-b ${cls}" style="left:${l.toFixed(3)}%;width:${w.toFixed(3)}%;top:${row * ROW}px" data-tip-text="${esc(tip)}" data-quiet><span class="tl-tx">${esc(text)}</span></span>`;
    };
    const cursor = () => at != null && at >= t0 && at <= t1 ? `<i class="tl-cur" style="left:${pct(at).toFixed(3)}%"></i>` : "";

    // What was going on at a time: the same rule as activity.near.
    // Decision 575: the groups nobody named are left out of what is said (activity.said_of).
    const said = b => b.said || b.label;
    const once = xs => xs.filter((b, i) => xs.findIndex(x => said(x) === said(b)) === i);
    function nearAt(t) {
      const on = C.blocks.filter(b => b.t0 <= t && t < b.t1);
      const leaves = on.filter(b => !on.some(x => x !== b && x.label.startsWith(b.label + " > ")));
      const before = d.before_s || 1;
      return {
        commands: once(leaves.filter(b => !b.idle)),
        defaults: once(leaves.filter(b => b.idle)),
        began: on.filter(b => !b.unnamed && t - b.t0 <= before),
        ended: C.blocks.filter(b => !b.unnamed && t - b.t1 > 0 && t - b.t1 <= before),
        motors: lanes.filter(l => l.kind === "motor").map(l => [l, l.blocks.find(b => b.t0 <= t && t < b.t1)]).filter(x => x[1]),
        buttons: lanes.filter(l => l.kind === "button").flatMap(l => l.blocks.filter(b => b.t0 <= t && t < b.t1).map(b => `${b.name} (controller ${l.key.split(":")[1]})`)),
        tests: lanes.filter(l => l.kind === "test").flatMap(l => l.blocks.filter(b => b.t0 <= t && t < b.t1).map(b => b.name)),
      };
    }
    const bucketAt = t => Math.max(0, Math.min((d.buckets || 1) - 1, Math.floor(t / end * (d.buckets || 1))));

    function rulerHtml() {
      const step = STEPS.find(s => (t1 - t0) / s <= 12) || 3600;
      let ticks = "";
      for (let t = Math.ceil(t0 / step) * step; t <= t1 + 1e-9; t += step) {
        ticks += `<span class="tl-tick" style="left:${pct(t).toFixed(3)}%">${step < 1 ? t.toFixed(1) : t.toFixed(0)}</span>`;
      }
      const bands = phases.map(p => {
        const a = Math.max(p[0], t0), e = Math.min(p[1], t1);
        return e <= a ? "" : `<span class="tl-ph tl-ph-${p[2]}" style="left:${pct(a).toFixed(3)}%;width:${(pct(e) - pct(a)).toFixed(3)}%"><span class="tl-tx">${MODE[p[2]] || esc(p[2])}</span></span>`;
      }).join("");
      return `<div class="tl-row tl-axis"><span class="tl-l" data-tip="time.ruler">Seconds</span>
        <div class="tl-t tl-ruler" data-tip="time.ruler" data-quiet>${bands}${ticks}${cursor()}</div></div>`;
    }

    function marksHtml() {
      const rows = [-9, -9, -9];
      let out = "";
      marks.forEach((m, i) => {
        if (m.t < t0 || m.t > t1) return;
        const x = pct(m.t);
        let r = rows.findIndex(last => x - last >= 1.7);
        if (r < 0) r = rows.length - 1;
        rows[r] = x;
        const on = at != null && Math.abs(m.t - at) <= NEAR_S;
        const lit = hot && hot.some(t => Math.abs(t - m.t) <= NEAR_S);
        const words = `${LEVEL[m.level] || "Note"}, ${m.when}: ${m.text}${m.n > 1 ? ` (${m.n} times)` : ""}`;
        out += `<button class="tl-m tl-${m.level}${on ? " on" : ""}${lit ? " hot" : ""}" style="left:${x.toFixed(3)}%;top:${r * 18}px" data-m="${i}"
          aria-label="${esc(words)}" data-tip-text="${esc(words)}" data-quiet>${glyph(m.level)}</button>`;
      });
      const bad = marks.filter(m => m.level !== "info"), n = bad.length, here = bad.filter(m => m.t >= t0 && m.t <= t1).length;
      return `<div class="tl-row"><span class="tl-l" data-tip="time.problems">Problems <b class="tl-n">${n ? (here < n ? `${here} of ${n}` : n) : ""}</b></span>
        <div class="tl-t tl-marks">${out || (marks.length ? "" : `<span class="tl-none">None in this log.</span>`)}${cursor()}</div></div>`;
    }

    function commandsHtml() {
      if (!C.logged) {
        return `<div class="tl-row"><span class="tl-l" data-tip="time.commands">Commands</span>
          <div class="tl-t tl-off"><span class="tl-none">${esc(C.none || "Not in this log: the robot code needs Sloth Tune's newest library to list its commands.")}</span>${cursor()}</div></div>`;
      }
      const blocks = C.blocks.filter(b => shown(b) && b.t1 >= t0 && b.t0 <= t1);
      // Only the rows in use in this stretch are drawn: hidden defaults and commands outside it leave theirs.
      const used = [...new Set(blocks.map(b => b.row))].sort((a, b) => a - b);
      const rowOf = b => used.indexOf(b.row);
      const html = blocks.map(b => {
        const dur = b.t1 - b.t0;
        const tip = `${b.unnamed ? b.label : said(b)}: ${b.t0.toFixed(1)} to ${b.t1.toFixed(1)} s (${secs(dur)} s)`
          + (b.needs.length ? `, uses ${b.needs.join(", ")}` : ", uses no mechanism")
          + b.kinds.filter(k => C.kind_words && C.kind_words[k]).map(k => `; ${C.kind_words[k]}`).join("")
          + (b.how ? `; ${HOW[b.how] || b.how}${b.by ? ` by ${b.by}` : ""}` : "");
        const cls = `tl-c tl-c${colorOf(b)}${b.depth ? " tl-kid" : ""}${b.idle ? " tl-def" : ""}${b.how === "interrupted" ? " tl-int" : ""}`;
        return span(b, cls, rowOf(b), (b.step ? b.step + ". " : "") + b.name, tip);
      }).join("");
      const inst = (C.instants || []).filter(x => x.t >= t0 && x.t <= t1).map(x =>
        `<span class="tl-i" style="left:${pct(x.t).toFixed(3)}%" data-tip-text="${esc(`${x.name}: started and ${x.how} within one loop, ${when(x.t)}`)}" data-quiet></span>`).join("");
      return `<div class="tl-row"><span class="tl-l" data-tip="time.commands">Commands</span>
        <div class="tl-t tl-cmds" style="height:${Math.max(used.length, 1) * ROW + 2}px">${html || `<span class="tl-none">None running in this stretch${noDefaults ? " (default commands are hidden)" : ""}.</span>`}${inst}${cursor()}</div></div>`;
    }

    function laneHtml(l) {
      const blocks = l.blocks.filter(b => b.t1 >= t0 && b.t0 <= t1);
      const used = [...new Set(blocks.map(b => b.row))].sort((a, b) => a - b);
      return `<div class="tl-row"><span class="tl-l">${esc(l.label)}</span>
        <div class="tl-t" style="height:${Math.max(used.length, 1) * ROW + 2}px">${blocks.map(b => span(b, `tl-k-${l.kind}`, used.indexOf(b.row),
          l.kind === "motor" ? b.note.replace("up to ", "") : b.name,
          `${l.kind === "motor" ? l.label + " working" : b.name}: ${b.t0.toFixed(1)} to ${b.t1.toFixed(1)} s (${secs(b.t1 - b.t0)} s)${b.note ? ", " + b.note : ""}`)).join("")}${cursor()}</div></div>`;
    }

    function stripHtml(s) {
      const N = s.values.length, W = 1000, H = 30;
      const i0 = Math.max(0, Math.floor(t0 / end * N)), i1 = Math.min(N, Math.ceil(t1 / end * N));
      const vals = s.values.slice(i0, i1).filter(v => v != null);
      if (!vals.length) return "";
      const fixed = { battery: [6, 13.5], can: [0, 100], cpu: [0, 100] }[s.key];
      const lo = Math.min(fixed ? fixed[0] : 0, ...vals), hi = Math.max(fixed ? fixed[1] : (s.key === "loop" ? 40 : 1), ...vals);
      const y = v => (H - 2 - (v - lo) / (hi - lo || 1) * (H - 4)).toFixed(1);
      const lines = [];
      let cur = [];
      for (const [i, v] of thin(s.values, i0, i1, s.how === "min")) {
        if (v == null) { if (cur.length) lines.push(cur); cur = []; continue; }
        cur.push(`${(pct(i * end / N) * W / 100).toFixed(1)},${y(v)}`);
      }
      if (cur.length) lines.push(cur);
      const here = at != null ? s.values[bucketAt(at)] : null;
      const edge = s.how === "min" ? Math.min(...vals) : Math.max(...vals);
      const say = at != null ? (here == null ? "no reading" : `${fmt(here, here >= 100 ? 0 : 1)} ${s.unit}`)
        : `${s.how === "min" ? "low" : "high"} ${fmt(edge, edge >= 100 ? 0 : 1)} ${s.unit}`;
      return `<div class="tl-row"><span class="tl-l" data-tip="time.strip-${s.key}">${esc(s.label)} <span class="tl-v">${say}</span></span>
        <div class="tl-t tl-strip"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(s.label)} across this stretch, ${say}">
          ${s.key === "loop" ? `<line class="tl-ref" x1="0" x2="${W}" y1="${y(20)}" y2="${y(20)}"/>` : ""}
          ${lines.map(p => `<polyline points="${p.join(" ")}"/>`).join("")}</svg>${cursor()}</div></div>`;
    }

    function cardHtml() {
      const sus = d.suspects || [];
      // A Driver Station session (decision 473) has no commands, motors or buttons to bunch up under.
      const susHtml = d.source === "ds" ? "" : `<h3 data-tip="time.suspects">Where the problems bunch up</h3>` + (sus.length
        ? `<ul class="tl-sus">${sus.map((s, i) => `<li>${esc(s.text)} <button class="linkbtn" data-sus="${i}" data-tip="time.suspect-show" data-quiet>Show them</button></li>`).join("")}</ul>
           <p class="small muted">A place to look, never proof: the same problems can come from the battery, a hit or a loose plug whatever the code was doing.</p>`
        : `<p class="small muted">${(d.moments || 0) < 2 ? "Fewer than two problem moments while enabled: nothing to compare." : "No pattern: the problems don't bunch up under any one command, motor or button more than luck would."}</p>`);
      const cant = (d.cant_see || []).length ? `<h3>What this log can't show</h3><ul class="small tl-cant">${d.cant_see.map(c => `<li>${esc(c)}</li>`).join("")}</ul>` : "";
      // Decision 502: a 2027 robot's command scheduler times each command, every loop.
      const T = C.times, ms = v => v < 0.1 ? "&lt;0.1" : fmt(v, v >= 10 ? 0 : 1);
      const timesHtml = T ? `<h3 data-tip="time.command-times">What the commands cost</h3>
        <p class="small muted">${T.slow.length ? `${T.slow.length} loop${T.slow.length === 1 ? " was" : "s were"} late from the commands alone: see the Problems row.`
          : `At most ${ms(T.max_ms)} ms of a 20 ms loop: the commands never made it late.`}</p>
        <table class="t tl-times"><thead><tr><th>Command</th><th class="num">Mean</th><th class="num">Worst</th></tr></thead><tbody>${T.rows.slice(0, 5).map(r =>
          `<tr><td>${esc(r.label)}</td><td class="num">${ms(r.mean_ms)}</td><td class="num"><button class="linkbtn" data-goto="${r.max_at}" data-tip="time.command-worst" data-quiet>${ms(r.max_ms)}</button></td></tr>`).join("")}</tbody></table>
        <p class="small muted">In ms a loop, its steps not counted in a group's.${T.rows.length > 5 ? ` The ${T.rows.length - 5} others never took longer than these.` : ""}</p>` : "";
      if (at == null) {
        return `${susHtml}${timesHtml}<h3>What was running</h3><p class="small muted">Pick a problem on the Problems row, or tap anywhere on the timeline: this says what the robot was doing at that moment.</p>${cant}`;
      }
      const N = nearAt(at);
      const here = marks.filter(m => Math.abs(m.t - at) <= NEAR_S || (m.t <= at && at <= (m.t1 || m.t)));
      const ago = s => `${secs(Math.max(s, 0))} s before`;
      const list = (title, xs) => xs.length ? `<h4>${title}</h4><ul class="small">${xs.map(x => `<li>${x}</li>`).join("")}</ul>` : "";
      const nums = strips.map(s => { const v = s.values[bucketAt(at)]; return v == null ? "" : `<span class="chip">${esc(s.label)} ${fmt(v, v >= 100 ? 0 : 1)} ${esc(s.unit)}</span>`; }).join("");
      const running = !C.logged ? ""
        : N.commands.length ? list("Commands running", N.commands.map(b => `<b>${esc(said(b))}</b>${b.needs.length ? ` <span class="muted">uses ${esc(b.needs.join(", "))}</span>` : ""}`))
        : `<h4>Commands running</h4><p class="small muted">None${N.defaults.length ? ` but the default${N.defaults.length === 1 ? "" : "s"}: ${esc(N.defaults.map(said).join(", "))}` : ""}.</p>`;
      return `<h3 id="${key}-at" tabindex="-1">At ${esc(when(at))}</h3>
        ${here.length ? `<ul class="tl-here">${here.map(m => `<li><span class="level ${m.level === "error" ? "error" : m.level === "warn" ? "warn" : "info"}">${LEVEL[m.level] || "Note"}</span> ${esc(m.text)}${m.n > 1 ? ` <span class="muted">(${m.n} times in ${secs(m.t1 - m.t)} s)</span>` : ""}
            <span class="small muted">From ${esc(m.src || "the log")}.</span></li>`).join("")}</ul>`
          : `<p class="small muted">No problem logged at this moment.</p>`}
        ${running}
        ${list("Started in the second before", N.began.map(b => `${esc(said(b))} <span class="muted">${ago(at - b.t0)}</span>`))}
        ${list("Ended in the second before", N.ended.map(b => `${esc(said(b))} <span class="muted">${ago(at - b.t1)}${b.how ? ", " + (HOW[b.how] || b.how) : ""}${b.by ? " by " + esc(b.by) : ""}</span>`))}
        ${list("Sloth Tune test running", N.tests.map(esc))}
        ${list("Motors working", N.motors.map(([l, b]) => `${esc(l.label)}${b.note ? ` <span class="muted">${esc(b.note)} in this stretch</span>` : ""}`))}
        ${list("Buttons held", N.buttons.map(esc))}
        ${nums ? `<h4>The numbers then</h4><div class="tl-nums">${nums}</div>` : ""}
        <div class="row"><button class="btn small" data-zoom="near" data-tip="time.zoom-near">Zoom to this moment</button>
          <button class="btn small" data-zoom="clear" data-tip="time.clear">Clear</button></div>
        ${susHtml}${timesHtml}${cant}`;
    }

    const here = on => `aria-pressed="${on}"${on ? ' class="on"' : ""}`;

    function paint(focusCard) {
      const hasAuto = phases.some(p => p[2] === "auto"), hasTele = phases.some(p => p[2] === "teleop");
      const legend = needs.length ? `<div class="tl-legend" aria-label="The colors: which mechanism a command uses">${needs.map((n, i) =>
        `<span class="tl-key"><span class="tl-sw tl-c${i % COLORS}" aria-hidden="true"></span>${esc(n)}</span>`).join("")}<span class="tl-key"><span class="tl-sw tl-cn" aria-hidden="true"></span>no mechanism</span></div>` : "";
      el.innerHTML = `<div class="tl" data-key="${esc(key)}">
        <div class="tl-ctl">
          <div class="seg" role="group" aria-label="Show this stretch">
            <button data-zoom="all" data-tip="time.zoom-all" ${here(t0 <= 0 && t1 >= end)}>Whole log</button>
            ${drive ? `<button data-zoom="drive" data-tip="time.zoom-drive" ${here(t0 === drive[0] && t1 === drive[1])}>Driving</button>` : ""}
            ${hasAuto ? `<button data-zoom="auto" data-tip="time.zoom-phase">Auto</button>` : ""}
            ${hasTele ? `<button data-zoom="teleop" data-tip="time.zoom-phase">Teleop</button>` : ""}</div>
          <div class="seg" role="group" aria-label="Move and zoom">
            <button data-zoom="left" aria-label="Earlier" data-tip="time.pan">◀</button>
            <button data-zoom="out" aria-label="Zoom out" data-tip="time.zoom">−</button>
            <button data-zoom="in" aria-label="Zoom in" data-tip="time.zoom">+</button>
            <button data-zoom="right" aria-label="Later" data-tip="time.pan">▶</button></div>
          <div class="seg" role="group" aria-label="Step through the problems">
            <button data-step="-1" data-tip="time.step">Previous problem</button>
            <button data-step="1" data-tip="time.step">Next problem</button></div>
          ${C.logged ? `<label class="small tl-chk" data-tip="time.defaults"><input type="checkbox" id="${key}-def" data-tip="time.defaults"${noDefaults ? " checked" : ""}> Hide default commands</label>
            ${needs.length > 1 ? `<label class="small" data-tip="time.mech">Mechanism <select id="${key}-mech" data-tip="time.mech"><option value="">All</option>${needs.map(n => `<option${n === mech ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></label>` : ""}` : ""}
        </div>
        ${legend}
        <div class="tl-main">
          <div class="tl-plot" role="group" aria-label="The timeline, ${t0.toFixed(0)} to ${t1.toFixed(0)} seconds">
            ${rulerHtml()}${marksHtml()}${commandsHtml()}${lanes.map(laneHtml).join("")}${strips.map(stripHtml).join("")}
          </div>
          <aside class="tl-card" aria-label="What was running">${cardHtml()}</aside>
        </div></div>`;
      wire();
      if (focusCard) { const h = $(`#${key}-at`, el); if (h) h.focus({ preventScroll: true }); }
    }

    function zoomTo(a, b) {
      const w = Math.max(Math.min(b - a, end), Math.min(1, end));
      t0 = Math.max(0, Math.min(a, end - w));
      t1 = t0 + w;
    }
    function zoom(how) {
      const w = t1 - t0, mid = at != null && at >= t0 && at <= t1 ? at : (t0 + t1) / 2;
      if (how === "all") zoomTo(0, end);
      else if (how === "drive" && drive) [t0, t1] = drive;
      else if (how === "auto" || how === "teleop") {
        const ps = phases.filter(p => p[2] === how);
        zoomTo(Math.max(0, ps[0][0] - 1), Math.min(end, ps[ps.length - 1][1] + 1));
      } else if (how === "in") zoomTo(mid - w / 4, mid + w / 4);
      else if (how === "out") zoomTo(mid - w, mid + w);
      else if (how === "left") zoomTo(t0 - w / 2, t1 - w / 2);
      else if (how === "right") zoomTo(t0 + w / 2, t1 + w / 2);
      else if (how === "near" && at != null) zoomTo(at - 5, at + 5);
      else if (how === "clear") { at = null; hot = null; }
      paint();
    }
    function goTo(t, focus) {
      at = t;
      if (t < t0 || t > t1) { const w = t1 - t0; zoomTo(t - w / 2, t + w / 2); }
      paint(focus);
    }
    function step(dir) {
      const ts = marks.filter(m => m.level !== "info").map(m => m.t);
      if (!ts.length) return;
      const from = at == null ? (dir > 0 ? -1 : end + 1) : at;
      const next = dir > 0 ? ts.find(t => t > from + NEAR_S) : [...ts].reverse().find(t => t < from - NEAR_S);
      goTo(next != null ? next : dir > 0 ? ts[0] : ts[ts.length - 1], true);
    }

    function wire() {
      $$("[data-zoom]", el).forEach(b => b.onclick = () => zoom(b.dataset.zoom));
      $$("[data-step]", el).forEach(b => b.onclick = () => step(+b.dataset.step));
      $$("[data-sus]", el).forEach(b => b.onclick = () => { hot = d.suspects[+b.dataset.sus].t; goTo(hot[0], true); });
      $$("[data-goto]", el).forEach(b => b.onclick = () => goTo(+b.dataset.goto, true));
      const def = $(`#${key}-def`, el);
      if (def) def.onchange = () => { noDefaults = def.checked; paint(); };
      const me = $(`#${key}-mech`, el);
      if (me) me.onchange = () => { mech = me.value; paint(); };
      const plot = $(".tl-plot", el);
      const timeAt = (track, x) => { const r = track.getBoundingClientRect(); return t0 + Math.max(0, Math.min(1, (x - r.left) / (r.width || 1))) * (t1 - t0); };
      plot.onclick = e => {
        const m = e.target.closest("[data-m]");
        if (m) { goTo(marks[+m.dataset.m].t, true); return; }
        const track = e.target.closest(".tl-t");
        if (!track || track.classList.contains("tl-ruler")) return;
        goTo(timeAt(track, e.clientX));
      };
      // Drag along the seconds to zoom to that stretch; a tap there picks the moment.
      const ruler = $(".tl-ruler", el);
      let drag = null;
      ruler.onpointerdown = e => {
        drag = { x: e.clientX, band: document.createElement("i") };
        drag.band.className = "tl-band";
        ruler.append(drag.band);
        ruler.setPointerCapture(e.pointerId);
      };
      ruler.onpointermove = e => {
        if (!drag) return;
        const r = ruler.getBoundingClientRect(), a = Math.min(drag.x, e.clientX) - r.left, b = Math.max(drag.x, e.clientX) - r.left;
        drag.band.style.left = `${Math.max(0, a)}px`;
        drag.band.style.width = `${Math.max(0, Math.min(b, r.width) - Math.max(0, a))}px`;
      };
      ruler.onpointerup = e => {
        if (!drag) return;
        const a = timeAt(ruler, Math.min(drag.x, e.clientX)), b = timeAt(ruler, Math.max(drag.x, e.clientX)), far = Math.abs(e.clientX - drag.x) > 8;
        drag = null;
        if (far) { zoomTo(a, b); paint(); } else goTo(a);
      };
      ruler.onpointercancel = () => { if (drag) { drag.band.remove(); drag = null; } };
    }

    paint();
    return { goTo: t => goTo(t, false), zoom };
  }

  return { mount, driving, thin };
})();
