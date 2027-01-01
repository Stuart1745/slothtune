// Wiring tab: the robot's CAN chain and power feeds as a schematic, live health on it, and where to
// look when something is wrong. The map lives in the robot project (src/main/deploy/wiring.json).
"use strict";

const Wiring = (() => {
  const root = $("#tab-wiring");
  const SVGNS = "http://www.w3.org/2000/svg";
  let data = null, editing = null, demo = "", timer = null, focus = null, logAt = null;
  let mapFocus, mapFinding = null, ohmsDrawn = false;
  // Findings from this page's own tools (the wiggle test, the PDH finder), drawn on the map too.
  let extra = [];
  // How the robot's devices talk, for a student meeting CAN here: the lessons, in teaching order.
  const CAN_LESSONS = { learn: ["can_bus", "can_frame", "can_arbitration", "frc_can_id", "can_heartbeat", "can_load", "can_fd", "can_termination", "crimp_molex_sl"] };
  // Wire and its joints: what length, gauge and current cost, then each connector's crimp.
  const WIRE_LESSONS = { learn: ["wire_gauge", "wire_loss", "crimp_molex_sl", "crimp_powerpole", "crimp_sb50", "wago_lever"] };
  // Copper at 20 C, ohms per 1000 ft (the standard AWG table). A warm wire reads about 0.4% more a degree.
  const AWG_OHMS_KFT = { 4: 0.2485, 6: 0.3951, 8: 0.6282, 10: 0.9989, 12: 1.588, 14: 2.525, 16: 4.016, 18: 6.385,
                         20: 10.15, 22: 16.14, 24: 25.67 };

  root.innerHTML = `
    <div class="jobs" data-jobs="wiring">
      ${HowTo.slot("wiring")}
      <div class="job-area">
      <div class="panel">
        <div class="row spread">
          <h2 data-tip="wiring.title">Wiring</h2>
          <div class="row">
            <label class="small" data-tip="wiring.demo">See a practice fault
              <select id="w-demo"><option value="">Live robot</option></select></label>
            <button class="btn" id="w-clear" data-needs-library data-tip="wiring.clear-sticky">Clear sticky faults</button>
            <button class="btn" id="w-edit" data-tip="wiring.edit">Edit the map</button>
          </div>
        </div>
        <p class="hint" id="w-meta"></p>
        <div id="w-banner"></div>
        <div class="schematic-wrap"><svg id="w-svg" class="schematic" role="group" aria-label="CAN chain and power schematic, in cable order"></svg></div>
        <div class="row small muted" style="gap:14px">
          <span><span class="swatch can-h"></span><span class="term" tabindex="0" data-learn="can_bus">CAN-H / CAN-L</span>: CAN-H in each bus's cable color, CAN-L green on every bus; numbered in cable order from the robot controller</span>
          <span><span class="swatch ok"></span>heard on the bus</span>
          <span><span class="swatch warn"></span>had trouble</span>
          <span><span class="swatch bad"></span>missing, or a fault now</span>
          <span><span class="fault-key bad">✕</span>a fault now</span>
          <span><span class="fault-key warn">!</span>a sticky fault (Clear sticky faults clears it)</span>
          <span><span class="term" tabindex="0" data-learn="can_termination">Ω = terminator</span></span>
          <span class="if-mouse">Point at a box (or Tab to it) to see what the part is; click it (or press Enter) for its place on the robot below.</span>
          <span class="if-touch">Press and hold a box to see what the part is; tap it for its place on the robot below.</span>
        </div>
        <div class="row learn-row"><span class="small muted" data-tip="wiring.learn">How CAN works:</span>${Learn.chips(CAN_LESSONS.learn)}</div>
        <div id="w-detail" class="callout" hidden></div>
        <div id="w-detail-map" class="frc-slot"></div>
      </div>
      <!-- Its own section, shown only while editing: a long chain needs the whole work area. -->
      <div class="panel" id="w-editor" hidden></div>
      <div class="grid2">
        <div class="panel">
          <h3 data-tip="wiring.findings">Where to look</h3>
          <div id="w-findings"></div>
          <div id="w-where-map" class="frc-slot"></div>
        </div>
        <div class="stack">
          <div class="panel" id="w-ohms-panel">
            <h3 data-tip="wiring.ohms"><span class="term" tabindex="0" data-learn="can_termination">Termination check</span></h3>
            ${HowTo.steps({ need: "A multimeter. The robot <b>off</b>: a powered device makes the reading meaningless.",
              steps: ["Multimeter on ohms. At the bus's far end (named in the termination check), probes on CAN-H (the bus's color) and CAN-L (green).",
                "Read it with the far terminator in. Then take it out (the PDH's TERM switch OFF, or unplug the terminator) and read again; type OL if the meter shows OL.",
                "Put the terminator back, then press <b>Check</b>. With several buses, check each."],
              good: "about 60 Ω, then about 120 Ω: both terminators work." })}
            <div id="w-ohms-map" class="frc-slot"></div>
            <div id="w-ohms-bus"></div>
            <div class="row"><label class="row small" data-tip="wiring.ohms-in">Terminator in <input class="in-5" id="w-ohms" inputmode="decimal"> Ω</label>
              <label class="row small" data-tip="wiring.ohms-out">Out <input class="in-5" id="w-ohms2" inputmode="decimal"> Ω</label>
              <button class="btn" id="w-ohms-go" data-tip="wiring.ohms-go">Check</button></div>
            <div id="w-ohms-out" class="small"></div>
            <div class="row small" style="margin-top:6px"><button class="btn small" id="w-load" data-needs-library data-tip="wiring.load">Load the bus (robot on)…</button>
              <span class="muted">No meter: counts CAN errors with the bus busy. Clean proves little.</span></div>
            <div id="w-load-out" class="small"></div>
            ${HowTo.nextLine("ohms")}
          </div>
        </div>
      </div>
      <div class="panel">
        <h3 data-tip="wiring.pdh"><span class="term" tabindex="0" data-learn="pdh">PDH ports</span></h3>
        <div id="w-pdh-map" class="frc-slot"></div>
        <details class="small" ${matchMedia("(max-width: 600px)").matches ? "open" : ""}><summary data-tip="wiring.pdh-table">The ports as a table</summary><div id="w-pdh" class="pdh-grid"></div></details>
      </div>
      <!-- The cameras and their switch, from the design file's "network": shown only when it has one. -->
      <div class="panel" id="w-net" hidden>
        <h3 data-tip="wiring.net">Cameras: power and Ethernet</h3>
        <p class="hint" id="w-net-meta"></p>
        <div class="schematic-wrap"><svg id="w-net-svg" class="schematic net" role="group" aria-label="Camera power and Ethernet: the PDH, the LumaSwitch 2, the radio and each camera"></svg></div>
        <div class="row small muted" style="gap:14px">
          <span><span class="swatch pwr"></span>battery power from the PDH, through its fuse</span>
          <span><span class="swatch poe"></span>Ethernet with PoE (802.3at): power and data in one cable</span>
          <span><span class="swatch eth"></span>Ethernet, no power</span>
        </div>
        <div id="w-net-detail" class="callout" hidden></div>
        <div id="w-net-findings"></div>
      </div>
      <div class="panel" id="w-find">
        <div class="row spread">
          <h3 data-tip="wiring.find">Find the PDH ports</h3>
          <div class="row">
            <button class="btn moves" id="wf-pulse" data-needs-library data-tip="wiring.pulse" data-key-run aria-keyshortcuts="Control+Enter">Swerve motors: pulse on blocks</button>
            <button class="btn" id="wf-log" data-tip="wiring.fromlog">Every motor: from a practice log</button>
            <button class="btn" id="wf-practice" data-tip="wiring.practice">Practice</button>
          </div>
        </div>
        ${HowTo.block(`<p class="small">Fills in the port numbers from the robot instead of from labels. <b>On blocks</b>, the robot turns each swerve motor in turn (about 12 s, deadman held) and the port whose current rises is that motor's. <b>From a practice log</b>, each motor's current is matched to the PDH channel that rises and falls with it: no test needed, so it works for mechanisms too, as long as they ran on their own. The PDH measures the <span class="term" data-learn="battery_current">battery side</span>, so expect smaller numbers than the motor's own current.</p>
        <ol class="small"><li>Robot on blocks, connected; the tool set to On blocks.</li><li><b>Swerve motors: pulse on blocks</b>, deadman held, about 12 s.</li>
          <li>For mechanisms, <b>Every motor: from a practice log</b>, picking a log where they ran one at a time.</li><li>Use the ports found, then save the map and redeploy.</li></ol>`)}
        <div id="wf-logs"></div>
        <div id="wf-out"></div>
        ${HowTo.nextLine("pdh")}
      </div>
      <div class="panel" id="w-plug">
        <div class="row spread">
          <h3 data-tip="wiring.plug">One-plug check: prove the CAN order</h3>
          <div class="row">
            <button class="btn" id="wp-start" data-tip="wiring.plug-start">Start on the robot</button>
            <button class="btn" id="wp-practice" data-tip="wiring.practice">Practice</button>
          </div>
        </div>
        ${HowTo.block(`<p class="small">Every alert that names a cable trusts the order in the map. This proves it from the robot: pull <b>one</b> CAN plug, and everything past it goes silent while everything before it is still heard. If those are the devices the map puts past that plug, the map is right there.</p>
        <ol class="small"><li>Robot <b>on and disabled</b>, connected. Hands in the robot only while it is disabled.</li>
          <li>Pick a plug. The one in the middle of the chain tells the most.</li>
          <li>Pull that one CAN plug, wait two seconds, then <b>I pulled it: check</b>.</li>
          <li>Push it back in until it clicks. Every device should come back.</li></ol>`)}
        <div id="wp-body"></div>
        ${HowTo.nextLine("plug")}
      </div>
      <div class="panel" id="w-wire">
        <h3 data-tip="wiring.wire"><span class="term" tabindex="0" data-learn="wire_loss">Wire: length, gauge and lost power</span></h3>
        <div class="row learn-row" id="w-wire-learn"><span class="small muted" data-tip="wiring.wire-learn">How wire works:</span>${Learn.chips(WIRE_LESSONS.learn)}</div>
        <div class="row" style="gap:12px;align-items:flex-end">
          <label class="gain" data-tip="wiring.wire-gauge">Gauge<select id="wc-gauge">${Object.keys(AWG_OHMS_KFT).map(Number).sort((a, b) => a - b)
            .map(g => `<option value="${g}" ${g === 12 ? "selected" : ""}>${g} AWG</option>`).join("")}</select></label>
          <label class="gain" data-tip="wiring.wire-len">Length, one way<span class="row"><input class="in-6" id="wc-len" type="number" min="1" step="1" value="36"> in</span></label>
          <label class="gain" data-tip="wiring.wire-amps">Current<span class="row"><input class="in-6" id="wc-amps" type="number" min="0" step="1" value="40"> A</span></label>
          <div class="row" data-tip="wiring.wire-preset">
            <button class="btn small" data-wc="4,24,150">Battery leads</button>
            <button class="btn small" data-wc="12,36,40">A 40 A motor lead</button>
            <button class="btn small" data-wc="12,36,105">The same, a NEO stalled</button>
            <button class="btn small" data-wc="22,48,0.1">CAN wire</button></div>
        </div>
        <div id="wc-out" class="small" aria-live="polite"></div>
      </div>
      <div class="panel" id="w-wiggle">
        <div class="row spread">
          <h3 data-tip="wiring.wiggle"><span class="term" tabindex="0" data-learn="wiggle_test">Wiggle test</span></h3>
          <div class="row">
            <button class="btn" id="ww-start" data-tip="wiring.wiggle-start">Start on the robot</button>
            <button class="btn" id="ww-practice" data-tip="wiring.practice">Practice</button>
          </div>
        </div>
        ${HowTo.block(`<p class="small">Finds a loose plug or a cracked wire that only fails when it moves. Robot <b>on and disabled</b>: hands in the robot only while it is disabled. Go through the steps, gently wiggling each cable and plug for a few seconds; the tool watches the CAN bus and every controller, and says which step made something happen. With the robot's CAN listener on, the CAN part is one walk along the cable, and the tool names the cable that blinked.</p>`)}
        <div id="ww-body"></div>
        ${HowTo.nextLine("wiggle")}
      </div>
    </div></div>`;
  // A device's card is fixed to the screen. It lives on the page itself, not in the map's section: a
  // section that scrolls fades at its foot (decision 160, a mask), and a mask would cut the card off.
  {
    const card = document.createElement("div");
    card.id = "w-card"; card.className = "dcard"; card.setAttribute("role", "tooltip"); card.hidden = true;
    document.body.appendChild(card);
  }

  // ---------------------------------------------------------------- the wire calculator
  // A run of two wires (out and back): its resistance, the volts it loses (V = I x R) and the heat it
  // makes (P = I squared x R), beside every gauge FRC uses for the same run, so the trade is plain.
  function wireCalc() {
    const g = +$("#wc-gauge", root).value, inches = +$("#wc-len", root).value, amps = +$("#wc-amps", root).value;
    const out = $("#wc-out", root);
    if (!(inches > 0) || !(amps >= 0) || !AWG_OHMS_KFT[g]) { out.innerHTML = `<p class="muted">Give it a length and a current.</p>`; return; }
    const run = gg => { const r = AWG_OHMS_KFT[gg] / 1000 * (2 * inches / 12); return { g: gg, mohm: 1000 * r, v: amps * r, w: amps * amps * r }; };
    const me = run(g);
    const pct = 100 * me.v / 12;
    const num = (x, d) => x >= 100 ? fmt(x, 0) : x >= 10 ? fmt(x, 1) : fmt(x, d);
    out.innerHTML = `<p><b>${fmt(inches, 0)} in each way is ${fmt(2 * inches, 0)} in of ${g} AWG: ${num(me.mohm, 2)} mΩ.</b>
        At ${num(amps, 1)} A it loses <b>${num(me.v, 3)} V</b> (${fmt(pct, 1)}% of 12 V) and turns <b>${num(me.w, 2)} W</b> into heat in the wire.
        ${pct > 5 ? `<span class="warn-ink">More than 5% of the battery gone in the wire alone.</span>` : ""}</p>
      <table class="t small wc-table"><thead><tr><th data-tip="wiring.wc-gauge" data-quiet>Gauge</th><th class="num" data-tip="wiring.wc-ohms" data-quiet>Resistance</th><th class="num" data-tip="wiring.wc-volts" data-quiet>Volts lost</th><th class="num" data-tip="wiring.wc-heat" data-quiet>Heat</th></tr></thead><tbody>
      ${[4, 6, 8, 10, 12, 14, 18, 22].map(run).map(x => `<tr class="${x.g === g ? "on" : ""}"><td>${x.g} AWG${x.g === g ? " ←" : ""}</td>
        <td class="num mono">${num(x.mohm, 2)} mΩ</td><td class="num mono">${num(x.v, 3)} V</td><td class="num mono">${num(x.w, 2)} W</td></tr>`).join("")}
      </tbody></table>`;
  }
  ["#wc-gauge", "#wc-len", "#wc-amps"].forEach(s => $(s, root).addEventListener("input", wireCalc));
  $$("[data-wc]", root).forEach(b => b.onclick = () => {
    const [g, len, a] = b.dataset.wc.split(",");
    $("#wc-gauge", root).value = g;
    $("#wc-len", root).value = len;
    $("#wc-amps", root).value = a;
    wireCalc();
  });
  wireCalc();

  // ---------------------------------------------------------------- data
  // The timer's once-a-second check repaints only when the answer changed (a robot at rest, or none,
  // gives the same one); a refresh someone asked for always repaints.
  let lastSig = null;
  async function refresh(asked = true) {
    if (editing) return;
    const q = logAt ? `?log=${encodeURIComponent(logAt.path)}&t=${logAt.t}` : demo ? "?demo=" + encodeURIComponent(demo) : "";
    const d = await App.api("/api/wiring" + q);
    if (d.ok === false) { $("#w-meta", root).textContent = d.error; lastSig = null; return; }
    const sig = JSON.stringify(d);
    if (!asked && sig === lastSig && data) return;
    lastSig = sig;
    data = d;
    // A map saved before its buses had labels takes the design file's.
    (data.map.buses || []).forEach((b, i) => { if (!b.label && (data.bus_labels || [])[i]) b.label = data.bus_labels[i]; });
    paint();
  }

  function rowsByName() {
    const out = {};
    for (const r of ((data && data.snapshot) || {}).motors || []) out[r.name] = r;
    return out;
  }

  function highlighted() {
    const devs = new Map(), segs = [];
    for (const f of [...((data && data.findings) || []), ...extra]) {
      const w = f.where || {};
      for (const n of w.devices || []) devs.set(n, f.level === "error" ? "bad" : "warn");
      if (w.segment) segs.push({ a: w.segment[0], b: w.segment[1], f, cut: !!w.cut, guess: !!w.guess });
    }
    return { devs, segs };
  }

  // ---------------------------------------------------------------- schematic
  function el(tag, attrs, parent, text) {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }

  // The drawing fits what its section has left (a live alert above it takes some). Decision 160: at
  // 1536x740 the fifth row of boxes was cut with nothing saying so. paint() lays the boxes out for the
  // height the section has (svg._room): more boxes a row, fewer rows, drawn a little smaller, never
  // under 70%; only past that does the map scroll in its box (style.css: its fade says so). Measured
  // every repaint, as alerts come and go; a new room repaints once.
  function fitDrawing(svg, H, W) {
    svg._H = H; svg._W = W;
    const width = svg.clientWidth || W, room0 = svg._room || 0;
    const scale = Math.min(1, width / W, room0 > 0 ? Math.max(0.7, room0 / H) : 1);
    svg.style.height = Math.round(H * scale) + "px";
    const wrap = svg.parentElement, sec = svg.closest(".job-area > *");
    if (!sec || sec.classList.contains("job-off")) return;
    const max = parseFloat(getComputedStyle(sec).maxHeight);
    if (!Number.isFinite(max)) { if (svg._room) { svg._room = 0; paint(); } return; }
    const used = sec.scrollHeight + (wrap.scrollHeight - wrap.clientHeight) + (sec.offsetHeight - sec.clientHeight);
    const room = Math.floor(svg.getBoundingClientRect().height + max - used);
    if (Math.abs(room - (svg._room || 0)) > 4 && !svg._fitting) {
      svg._room = room;
      svg._fitting = true;
      try { paint(); } finally { svg._fitting = false; }
    }
  }

  // What people call a bus ("Drive train"), else the name the code uses.
  const labelOf = b => (b && (b.label || b.name)) || "CAN bus";
  // A bus's termination check, as last recorded: not checked, good, or a problem.
  function termOf(b) {
    const mk = (data.termination || {})[b.name];
    if (!mk) return { state: "none", short: "termination not checked" };
    return mk.result === "pass" ? { state: "ok", short: "terminators checked" }
      : { state: "bad", short: "terminator problem", detail: mk.detail };
  }
  const termChip = b => {
    const t = termOf(b);
    return `<span class="chip ${t.state === "ok" ? "good" : t.state === "bad" ? "bad" : "warn"}" data-tip="wiring.term-state">${esc(t.short)}</span>`;
  };
  // The far end of a bus, where its second terminator sits and where to measure.
  function farEnd(b) {
    const chain = (b && b.chain) || [];
    if (chain[chain.length - 1] === "PDH") return "the PDH: probe its CAN terminals; the terminator is its TERM switch";
    const last = [...chain].reverse().find(n => n !== "roboRIO" && n !== "PDH");
    return last ? `the free CAN plug after ${last}: the terminator plugs in there` : "the bus's far end";
  }

  // A bus's cable color: the CAN-H wire; CAN-L is green on every bus.
  const busColor = bi => (data.palette || {})[(data.bus_colors || [])[bi]] || "#e5b31b";
  const swatchOf = bi => `<span class="bus-swatch" style="--c:${esc(busColor(bi))}" aria-hidden="true"></span>`;

  function paint() {
    const m = data.map;
    const rows = rowsByName(), hl = highlighted(), live = !!(data.snapshot && data.snapshot.motors);
    // One bus in full; several, a short line each and the lengths' basis once.
    const count = b => b.chain.filter(n => n !== "roboRIO" && n !== "PDH").length;
    const L = bi => data.lengths[bi] || [0, 0, 0];
    // The design file keeps each segment in meters; a whole bus reads in feet, the way a cable run is measured.
    const ft = m => fmt(m * U.FT_PER_M, 1);
    const busLine = m.buses.length === 1
      ? `${count(m.buses[0])} devices on ${esc(labelOf(m.buses[0]))} · bus about ${ft(L(0)[0])} ft (${L(0)[1]} of ${L(0)[2]} segments measured; CAN allows about 130 ft)`
        + ` · ${termChip(m.buses[0])}`
      : m.buses.map((b, bi) => `${swatchOf(bi)}${esc(labelOf(b))}: ${count(b)} devices, about ${ft(L(bi)[0])} ft`).join(" · ")
        + ` (${m.buses.reduce((a, b, bi) => a + L(bi)[1], 0)} of ${m.buses.reduce((a, b, bi) => a + L(bi)[2], 0)} segments measured; CAN allows about 130 ft on each bus)`;
    const confirmed = m.buses.every(b => b.orderConfirmed);
    // The "·" stays with the chip after it: a wrap never starts a line with it (decision 204).
    $("#w-meta", root).innerHTML = `${esc(data.path)} · ${busLine}<span class="nowrap">&nbsp;·
      ${confirmed ? `<span class="chip good">order checked on the robot</span>` : `<span class="chip warn">order not checked yet</span>`}
      ${logAt ? `<span class="chip info">from the log at ${fmt(logAt.t, 2)} s <button class="btn small" id="w-live">back to live</button></span>`
        : data.demo ? `<span class="chip info">practice: ${esc(data.demos[data.demo])}</span>` : live ? "" : `<span class="chip">no live data</span>`}</span>`;
    const back = $("#w-live", root);
    if (back) back.onclick = () => { logAt = null; refresh(); };

    const svg = $("#w-svg", root);
    // Several buses draw smaller boxes, without the part's picture, so every bus fits on one screen.
    const multi = m.buses.length > 1;
    const Wa = Math.max(640, svg.clientWidth || 900), pad = 26, padY = multi ? 6 : pad;
    const [bw, bh, gx, gy] = multi ? [152, 64, 22, 26] : [196, 84, 36, 50];
    const fits = Math.max(2, Math.floor((Wa - 2 * pad + gx) / (bw + gx)));
    // Each bus its own snake of boxes (so the cable stays one line), one bus under the next, with its
    // name and cable color above it when there is more than one.
    const labelH = multi ? 22 : 0;
    const layout = perRow => {
      const slots = [], busTop = [];
      let y0 = padY;
      m.buses.forEach((b, bi) => {
        busTop.push(y0);
        y0 += labelH;
        b.chain.forEach((name, i) => {
          const r = Math.floor(i / perRow), c = i % perRow, col = r % 2 === 0 ? c : perRow - 1 - c;
          slots.push({ bi, i, name, x: pad + col * (bw + gx), y: y0 + r * (bh + gy) });
        });
        y0 += Math.ceil(b.chain.length / perRow) * (bh + gy) - gy + (bi < m.buses.length - 1 ? gy : 0);
      });
      const W = Math.max(Wa, 2 * pad + perRow * (bw + gx) - gx);
      return { perRow, slots, busTop, W, H: y0 + padY + (multi ? 14 : 0) };
    };
    // As many boxes a row as the width holds; when the section is short of height, more a row (drawn
    // smaller) until every row shows, down to 70%.
    const longest = Math.max(...m.buses.map(b => b.chain.length));
    let best = layout(fits);
    const room = svg._room || 0, scaleOf = o => Math.min(1, Wa / o.W, room > 0 ? room / o.H : 1);
    for (let per = fits + 1; room > 0 && scaleOf(best) < 1 && per <= longest; per++) {
      const o = layout(per);
      if (Wa / o.W < 0.7) break;
      if (scaleOf(o) > scaleOf(best) + 0.005) best = o;
    }
    const { slots, busTop, W, H } = best;
    const center = s0 => ({ x: s0.x + bw / 2, y: s0.y + bh / 2 });

    // What each box shows, worked out first: the drawing is rebuilt only when that changes.
    const details = {};
    const nodes = slots.map(({ name, i, bi }) => {
      const dev = data.devices[name] || {}, r = rows[name];
      let state = "unknown";
      if (r) state = r.present === 0 || r.flags ? "bad" : (r.dropouts || r.resets || r.brownouts || r.history) ? "warn" : "ok";
      if (hl.devs.has(name)) state = hl.devs.get(name);
      const word = { bad: r && r.present !== 0 && r.flags ? "FAULT NOW" : "MISSING NOW", warn: "had trouble", ok: "heard", unknown: "" }[state] || "";
      const port = m.pdhPorts[name];
      // What it is: what the controller says it is when the robot is connected, else what the code
      // created; the two disagreeing is a fault of its own (the Motors tab says how to fix it).
      const live = r && r.controller, coded = name === "roboRIO" ? "" : dev.type || dev.model || "";
      const type = live && coded && !coded.startsWith(live) ? `${live} (code: ${coded.split(" · ")[0]})` : (live && !coded ? live : coded);
      const typeBad = !!(live && coded && !coded.startsWith(live));
      details[name] = [type || dev.model, dev.can_id != null ? "CAN ID " + dev.can_id : null,
        port != null ? "PDH port " + port : (dev.kind === "controller" ? "PDH port not set" : null), dev.source,
        r ? `heard on the bus: ${r.present ? "yes" : "NO"}; dropped out ${r.dropouts || 0}×; rebooted ${r.resets || 0}×; low supply ${r.brownouts || 0}×` : null,
        r && Number.isFinite(r.bus_volts) ? `supply at the controller ${fmt(r.bus_volts, 2)} V` : null].filter(Boolean);
      // The part's own drawing; the PDH's top from the big drawing, a bitmap cut once.
      const own = name === "PDH" ? null : FrcMap.pic(partOf(name, dev));
      let pic = !multi && own ? own.src : null;
      if (!multi && name === "PDH") {
        pic = FrcMap.thumbCached("pdh_top");
        if (!pic) FrcMap.thumb("pdh_top");
      }
      const sub = name === "roboRIO" ? "120 Ω built in" : name === "PDH"
        ? `CAN ${dev.can_id} · term ${m.pdh.terminationOn ? "ON" : "OFF"}`
        : `CAN ${dev.can_id ?? "?"} · PDH ${port ?? "?"}`;
      const mark = r && (r.flags || r.present === 0) ? "bad" : r && (r.history || r.dropouts || r.resets || r.brownouts) ? "warn" : "";
      return { name, i, bi, state, word, pic, sub, type, typeBad, mark, ohm: name === "roboRIO" || (name === "PDH" && m.pdh.terminationOn) };
    });
    // The schematic repaints every second with the live data. Rebuilding it when nothing had changed
    // destroyed the box a person had tabbed to, and pressing Enter destroyed the box pressed.
    const key = JSON.stringify([W, best.perRow, focus, m.pdh.terminationOn, data.bus_colors, m.buses.map(b => [b.name, b.label]), data.termination,
      hl.segs.map(x => [x.a, x.b, x.f.title, x.cut, x.guess]),
      nodes.map(n => [n.name, n.state, n.word, n.sub, n.type, !!n.pic, n.ohm, n.mark]), data.controller]);
    if (key !== svg._key) {
      svg._key = key;
      const had = svg.contains(document.activeElement) ? document.activeElement.getAttribute("data-name") : null;
      svg.innerHTML = "";
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

      if (multi) {
        // Each bus's name over its two wires: its own color, and green.
        m.buses.forEach((b, bi) => {
          const y = busTop[bi];
          el("line", { x1: pad, y1: y + 9, x2: pad + 26, y2: y + 9, class: "wire can-case" }, svg);
          el("line", { x1: pad, y1: y + 9, x2: pad + 26, y2: y + 9, class: "wire can-h", style: `stroke:${busColor(bi)}` }, svg);
          el("line", { x1: pad, y1: y + 15, x2: pad + 26, y2: y + 15, class: "wire can-l" }, svg);
          const t = el("text", { x: pad + 34, y: y + 17, class: "bus-label" }, svg,
            `${labelOf(b)}${b.label && b.label !== b.name ? ` (${b.name})` : ""}: ${(data.bus_colors || [])[bi] || ""} and green${b.port ? `, port ${b.port}` : ""}`);
          // Its termination check, after the name.
          const tm = termOf(b), ts = el("tspan", { class: "term-" + tm.state, dx: 10 }, t, "· " + tm.short);
          ts.setAttribute("data-tip", "wiring.term-state");
        });
      }
      // The cable: CAN-H in the bus's color over a thin edge (a white or grey cable still shows on a
      // light page), CAN-L green, side by side.
      for (let k = 0; k + 1 < slots.length; k++) {
        if (slots[k].bi !== slots[k + 1].bi) continue;
        const a = center(slots[k]), b = center(slots[k + 1]), vertical = Math.abs(a.y - b.y) > 1;
        const at = off => ({ x1: a.x + (vertical ? off : 0), y1: a.y + (vertical ? 0 : off), x2: b.x + (vertical ? off : 0), y2: b.y + (vertical ? 0 : off) });
        el("line", Object.assign(at(-3), { class: "wire can-case" }), svg);
        el("line", Object.assign(at(-3), { class: "wire can-h", style: `stroke:${busColor(slots[k].bi)}` }), svg);
        el("line", Object.assign(at(3), { class: "wire can-l" }), svg);
      }
      for (const sg of hl.segs) {
        const k = slots.findIndex((x, j) => j + 1 < slots.length && slots[j + 1].bi === x.bi
          && ((x.name === sg.a && slots[j + 1].name === sg.b) || (x.name === sg.b && slots[j + 1].name === sg.a)));
        if (k < 0) continue;
        const a = center(slots[k]), b = center(slots[k + 1]);
        const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
        if (sg.cut) {
          // Decision 276: a break in the cable where the cut is: the wire drawn apart with a gap, solid
          // where the confirmed order places it, dashed with a "?" where it's only the map's guess.
          const g = el("g", { class: "cut" + (sg.guess ? " guess" : ""), role: "img",
            "aria-label": (sg.guess ? "The cut, if the map's order is right: " : "The cut: ") + sg.f.title }, svg);
          const vertical = Math.abs(a.y - b.y) > 1, gap = 9;
          const ux = vertical ? 0 : 1, uy = vertical ? 1 : 0, px = -uy, py = ux;
          el("line", { x1: mx - ux * gap, y1: my - uy * gap, x2: mx + ux * gap, y2: my + uy * gap, class: "cut-gap" }, g);
          for (const sgn of [-1, 1]) {
            const cx = mx + sgn * ux * gap, cy = my + sgn * uy * gap;
            el("line", { x1: cx - px * 12, y1: cy - py * 12, x2: cx + px * 12, y2: cy + py * 12, class: "cut-end" }, g);
          }
          if (sg.guess) el("text", { x: mx + px * 24, y: my + py * 24 + 5, "text-anchor": "middle", class: "cut-q" }, g, "?");
          continue;
        }
        const g = el("g", { class: "suspect", "aria-label": "Suspect cable: " + sg.f.title }, svg);
        el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "suspect-line" }, g);
        el("circle", { cx: mx, cy: my, r: 11, class: "suspect-dot" }, g);
        el("text", { x: mx, y: my + 4, "text-anchor": "middle", class: "suspect-mark" }, g, "!");
      }

      nodes.forEach(({ name, i, state, word, pic, sub, type, typeBad, ohm, mark }, k) => {
        const p = slots[k];
        const markWord = mark === "bad" ? ", a fault now" : mark === "warn" ? ", sticky faults" : "";
        const g = el("g", { class: "node " + state + (focus === name ? " focus" : ""), tabindex: 0, role: "button",
          "data-name": name, "aria-pressed": String(focus === name), "aria-label": `${i}. ${shown(name)}${word ? ", " + word : ""}${markWord}` }, svg);
        el("rect", { x: p.x - 4, y: p.y - 4, width: bw + 8, height: bh + 8, rx: 11, class: "ring" }, g);
        el("rect", { x: p.x, y: p.y, width: bw, height: bh, rx: 8, class: "box" }, g);
        if (pic) {
          // On a white tile, as FIRST draws it: a black SPARK Flex vanished on a dark box, a white MAX on a light one.
          el("rect", { x: p.x + bw - 64, y: p.y + 6, width: 58, height: bh - 12, rx: 4, class: "art-tile" }, g);
          el("image", { href: pic, x: p.x + bw - 62, y: p.y + 8, width: 54, height: bh - 16, preserveAspectRatio: "xMidYMid meet", class: "art" }, g);
        }
        const label = `${i}. ${shown(name)}`, cut = multi ? 20 : 19;
        const [y1, yt, y2, y3] = multi ? [17, 31, 45, 59] : [20, 37, 54, 72];
        el("text", { x: p.x + 10, y: p.y + y1, class: "nm" }, g, label.length > cut ? label.slice(0, cut - 1) + "…" : label);
        const tcut = pic ? 21 : 24;
        if (type) el("text", { x: p.x + 10, y: p.y + yt, class: "dtype" + (typeBad ? " bad" : "") }, g, type.length > tcut ? type.slice(0, tcut - 1) + "…" : type);
        el("text", { x: p.x + 10, y: p.y + y2, class: "sub" }, g, sub);
        if (word) el("text", { x: p.x + 10, y: p.y + y3, class: "state" }, g, word);
        if (ohm) el("text", { x: p.x + bw - (pic ? 80 : 20), y: p.y + y1, class: "ohm" }, g, "Ω");
        if (mark) {
          // Flashing on its corner: a red X for a fault now, an orange ! for one it remembers.
          const b = el("g", { class: "fault-badge " + mark }, g);
          el("circle", { cx: p.x + bw - 2, cy: p.y + 2, r: 10 }, b);
          el("text", { x: p.x + bw - 2, y: p.y + 7, "text-anchor": "middle" }, b, mark === "bad" ? "✕" : "!");
        }
        g.onclick = () => { focus = focus === name ? null : name; paint(); };
        // Its card on hover, and on keyboard focus too (not for a mouse click: that opens the details).
        // By touch (touch.js), a press and hold shows it: a tap opens the details, as a click does.
        g.onmouseenter = e => { if (typeof Touch === "undefined" || !Touch.fromTouch(e)) showCard(name, g); };
        g.onmouseleave = e => { if (typeof Touch === "undefined" || !Touch.fromTouch(e)) hideCard(); };
        g.addEventListener("slothtune:press", e => { e.preventDefault(); showCard(name, g); });
        g.onfocus = () => { if (g.matches(":focus-visible")) showCard(name, g); };
        g.onblur = hideCard;
        // Enter opens it. Not Space: on the Driver Station laptop Space is the E-STOP.
        g.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); g.onclick(); } if (e.key === "Escape") { e.preventDefault(); hideCard(); } };  // handled: no ABORT unless a test runs (app.js)
      });
      const pdhSlot = slots.find(x => x.name === "PDH");
      if (!m.pdh.terminationOn && pdhSlot) {
        el("text", { x: pdhSlot.x, y: pdhSlot.y + bh + 16, class: "warn-text" }, svg, "No terminator at this end: switch the PDH's termination ON");
      }
      // A bus that doesn't end at the PDH ends at a terminator someone has to fit.
      m.buses.forEach((b, bi) => {
        const ends = slots.filter(x => x.bi === bi), last = ends[ends.length - 1];
        if (multi && last && last.name !== "PDH" && ends.length > 1) {
          el("text", { x: last.x, y: last.y + bh + 16, class: "hint-text" }, svg, "End of the bus: a 120 Ω terminator goes here");
        }
      });
      // The same box keeps focus across a rebuild (a click, or its state changing).
      if (had) {
        const back = [...svg.querySelectorAll("[data-name]")].find(x => x.getAttribute("data-name") === had);
        if (back) back.focus({ preventScroll: true });
      }
      // And an open card follows its box into the new drawing.
      if (hoverName) hoverEl = [...svg.querySelectorAll("[data-name]")].find(x => x.getAttribute("data-name") === hoverName) || null;
    }
    fitDrawing(svg, H, W);
    // An open card shows the newest health each second.
    if (hoverName) { if (hoverEl && hoverEl.isConnected) showCard(hoverName, hoverEl); else hideCard(); }
    const det = $("#w-detail", root);
    det.hidden = !focus || !details[focus];
    if (focus && details[focus]) {
      const segs = hl.segs.filter(s => s.a === focus || s.b === focus);
      det.innerHTML = `<b>${esc(focus)}</b><ul style="margin:4px 0 0;padding-left:18px">${details[focus].map(x => `<li>${esc(x)}</li>`).join("")}
        ${segs.map(s => `<li class="bad-ink">Suspect cable next to it: ${esc(s.f.title)}. ${Learn.link(s.f.why, 2)}</li>`).join("")}</ul>`;
    }
    if (focus !== mapFocus) {
      mapFocus = focus;
      const slot = $("#w-detail-map", root);
      if (!focus) { slot.innerHTML = ""; slot._frc = null; }
      else FrcMap.render(slot, deviceView(focus));
    }
    paintPdh(rows);
    paintOhmsBus();
    paintFindings();
    paintNet();
  }

  // ---------------------------------------------------------------- cameras: power and Ethernet
  // The design's "network" (wiring.py: network): the LumaSwitch 2 fed from a PDH port through a Wago,
  // a camera on each PoE port, the radio on its fifth port (no PoE), and a camera on its Weidmuller
  // connector straight from the PDH. Not on CAN, so drawn here and not in the chain above. A camera's
  // box shows its status-light card on hover (blinks.js), as a controller's does.
  let netFocus = null;
  function paintNet() {
    const panel = $("#w-net", root), net = data && data.network;
    if (panel.hidden !== !net) panel.hidden = !net;
    if (!net) return;
    const sw = net.switch || null, cams = net.cameras || [], L = net.limits || {};
    // Each box's worst finding: a camera by its name, the switch by "switch".
    const lvl = {};
    for (const f of net.findings || []) {
      const st = f.level === "error" ? "bad" : f.level === "warn" ? "warn" : null, w = f.where || {};
      if (!st) continue;
      for (const k of w.devices || (w.network === "switch" ? ["switch"] : [])) if (lvl[k] !== "bad") lvl[k] = st;
    }
    // The gap from the PDH to the switch holds the feed's two labels (its port and fuse, the Wago).
    const W = 920, rowH = 46, x0 = 16, pdhW = 132, swX = 290, swW = 200, camX = 570, camW = 320, bh = 40;
    const onSwitch = n => cams.filter(c => c.power === "poe" && c.from === "switch" && c.port === n);
    const fromRadio = cams.filter(c => c.power === "poe" && c.from === "radio");
    const others = cams.filter(c => !(c.power === "poe" && (c.from === "switch" ? Number.isInteger(c.port) && c.port >= 1 && c.port <= (L.ports || 4) : c.from === "radio")));
    const top = 12, head = 50, ports = L.ports || 4;
    const rows = sw ? ports + 1 : 0;
    const swH = sw ? head + rows * rowH : 0;
    const extra = [...fromRadio, ...others];
    // The other cameras go under the switch and its budget line.
    const extraTop = top + (sw ? swH + 34 : 76);
    const H = extraTop + extra.length * rowH + 10;
    const fuse = (port, a) => `PDH ${port ?? "?"} · ${a != null ? a + " A" : "? A"} fuse`;
    const word = { bad: "NOT ALLOWED", warn: "check this", ok: "", unknown: "" };
    const camSub = c => c.power === "poe" ? `${c.label} · PoE${c.from === "radio" ? " from the radio" : ` port ${c.port ?? "?"}`}${c.drawW ? ` · ${c.drawW} W` : ""}`
      // Its fuse is on the wire's label: the whole line would run under the picture.
      : c.power === "weidmuller" ? `${c.label} · Weidmuller · PDH ${c.pdh_port ?? "?"}`
      : c.power === "vrm" ? `${c.label} · on a VRM` : c.power === "passive_poe" ? `${c.label} · passive 12 V PoE` : `${c.label} · power not set`;
    const key = JSON.stringify([net, netFocus]);
    const svg = $("#w-net-svg", root);
    if (svg._key !== key) {
      svg._key = key;
      svg.innerHTML = "";
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      svg.style.height = Math.round(H * Math.min(1, (svg.clientWidth || W) / W)) + "px";
      const node = (name, x, y, w, h, state, title, sub, opts = {}) => {
        const g = el("g", { class: `node ${state}${netFocus === name ? " focus" : ""}`, tabindex: 0, role: "button", "data-name": name,
          "aria-pressed": String(netFocus === name), "aria-label": `${title}: ${sub}${word[state] ? ", " + word[state] : ""}` }, svg);
        if (opts.blink) g.setAttribute("data-blink", opts.blink);
        el("rect", { x: x - 4, y: y - 4, width: w + 8, height: h + 8, rx: 11, class: "ring" }, g);
        el("rect", { x, y, width: w, height: h, rx: 8, class: "box" }, g);
        const pic = opts.pic && FrcMap.pic(opts.pic);
        if (pic) {
          el("rect", { x: x + w - 64, y: y + 4, width: 58, height: h - 8, rx: 4, class: "art-tile" }, g);
          el("image", { href: pic.src, x: x + w - 62, y: y + 6, width: 54, height: h - 12, preserveAspectRatio: "xMidYMid meet", class: "art" }, g);
        }
        el("text", { x: x + 10, y: y + 17, class: "nm" }, g, title + (word[state] ? ` · ${word[state]}` : ""));
        el("text", { x: x + 10, y: y + 33, class: "sub" }, g, sub);
        g.onclick = () => { netFocus = netFocus === name ? null : name; paintNet(); };
        // Enter opens it. Not Space: on the Driver Station laptop Space is the E-STOP.
        g.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); g.onclick(); } };
        return g;
      };
      const line = (pts, cls) => el("polyline", { points: pts.map(p => p.join(",")).join(" "), class: "wire " + cls, fill: "none" }, svg);
      const tag = (x, y, text, anchor = "middle") => el("text", { x, y, "text-anchor": anchor, class: "hint-text" }, svg, text);
      const pdhY = top + 8, pdhMid = pdhY + 28;
      // The switch: fed from the PDH through a Wago; four PoE ports and the radio's port.
      if (sw) {
        const sy = top, feedY = sy + 25;
        line([[x0 + pdhW, feedY], [swX, feedY]], "pwr");
        tag((x0 + pdhW + swX) / 2, feedY - 8, fuse(sw.pdh_port, sw.fuse));
        tag((x0 + pdhW + swX) / 2, feedY + 18, "Wago lever terminal");
        const g = node("switch", swX, sy, swW, swH, lvl.switch || "ok", sw.label,
          `${sw.used} of ${ports} PoE ports used`, { blink: "LumaSwitch 2" });
        for (let i = 0; i <= ports; i++) {
          const y = sy + head + i * rowH, mid = y + rowH / 2, radio = i === ports;
          el("rect", { x: swX + 10, y: y + 4, width: swW - 20, height: rowH - 8, rx: 5, class: "net-port" }, g);
          el("text", { x: swX + 20, y: mid + 5, class: "dtype" }, g, radio ? "Radio port (no PoE)" : `PoE port ${i + 1}: up to ${L.port_w || 30} W`);
          if (radio) {
            line([[swX + swW, mid], [camX, mid]], "eth");
            node("radio", camX, mid - bh / 2, camW, bh, "unknown", "Robot radio", "Ethernet from the switch's radio port", { blink: "VH-109 radio" });
            continue;
          }
          const on = onSwitch(i + 1);
          if (!on.length) { tag(camX + 10, mid + 5, "free", "start"); continue; }
          line([[swX + swW, mid], [camX, mid]], "poe");
          on.forEach((c, k) => node("cam:" + c.name, camX + k * 12, mid - bh / 2 + k * 6, camW, bh, lvl[c.name] || "ok", c.name, camSub(c),
            { blink: c.type === "luma_p2" ? "Luma P2" : null, pic: c.label }));
        }
        tag(swX + swW / 2, sy + swH + 18, sw.draw_w != null ? `PoE: ${sw.draw_w} of ${L.total_w || 90} W${sw.draw_known ? "" : ", some draws not set"}`
          : `PoE: draws not set (${L.total_w || 90} W in all)`);
      }
      // Cameras fed some other way: PoE from the radio, the Weidmuller from the PDH, and the refused ways.
      extra.forEach((c, k) => {
        const y = extraTop + k * rowH, mid = y + bh / 2;
        const st = lvl[c.name] || (c.power === "vrm" || c.power === "passive_poe" ? "bad" : "ok");
        if (c.power === "weidmuller") {
          line([[x0 + pdhW / 2, pdhY + 56], [x0 + pdhW / 2, mid], [camX, mid]], "pwr");
          tag(x0 + pdhW / 2 + 12, mid - 8, `${fuse(c.pdh_port, c.fuse)} to its Weidmuller connector`, "start");
        } else if (c.power === "poe" && c.from === "radio") {
          line([[camX + camW, top + head + ports * rowH + rowH / 2], [camX + camW + 20, top + head + ports * rowH + rowH / 2], [camX + camW + 20, mid], [camX + camW, mid]], "poe");
        }
        node("cam:" + c.name, camX, y, camW, bh, st, c.name, camSub(c), { blink: c.type === "luma_p2" ? "Luma P2" : null, pic: c.label });
      });
      node("PDH", x0, pdhY, pdhW, 56, "unknown", "PDH", "battery power", {});
      // The same box keeps focus across a rebuild.
      if (netFocus) { const b = [...svg.querySelectorAll("[data-name]")].find(x => x.getAttribute("data-name") === netFocus); if (b && document.activeElement === document.body) b.focus({ preventScroll: true }); }
    }
    const meta = sw ? `${esc(sw.label)}: ${sw.used} of ${ports} PoE ports used, ${sw.draw_w != null ? `${sw.draw_w} of ${L.total_w} W` : "power draw not set"}; up to ${L.port_w} W a port. `
      : "No switch in the design file. ";
    const metaEl = $("#w-net-meta", root), metaHtml = `${meta}From the design file's "network" section (docs/VISION_LUMA_PHOTONVISION.md, Powering a Luma P2).`;
    if (metaEl.innerHTML !== metaHtml) metaEl.innerHTML = metaHtml;
    // A box's facts, clicked.
    const det = $("#w-net-detail", root), c = netFocus && netFocus.startsWith("cam:") ? cams.find(x => "cam:" + x.name === netFocus) : null;
    const facts = c ? [["Camera", `${c.label}${c.address ? ` at ${c.address}` : ""}`],
      ["Power", c.power === "poe" ? `802.3at PoE ${c.from === "radio" ? "from the radio" : `from switch port ${c.port ?? "?"}`}; PoE module ${c.poeModule === true ? "fitted" : c.poeModule === false ? "NOT fitted" : "not said"}`
        : c.power === "weidmuller" ? `Weidmuller connector, ${fuse(c.pdh_port, c.fuse)} (Luma: ${(L.p2_fuses_a || [5, 10]).join(" or ")} A, ${(L.p2_volts || [3.3, 22.5]).join(" to ")} V)`
        : c.power === "vrm" ? "A VRM: never for a P2" : c.power === "passive_poe" ? "Passive 12 V PoE: can't power a P2" : "Not set"],
      ["Draw", c.drawW ? `${c.drawW} W` : "Not set: Luma doesn't publish a P2's"]]
      : netFocus === "switch" && sw ? [["Feed", `${fuse(sw.pdh_port, sw.fuse)} through a Wago lever terminal, 16 or 18 AWG (Luma: ${(L.switch_fuse_a || [15, 20]).join(" to ")} A for PoE)`],
        ["Ports", `${ports} PoE ports, up to ${L.port_w} W each and ${L.total_w} W together; the fifth, by the power input, is the radio's`],
        ["Lights", "Every port's light blinks once at power-on. A red PoE light: that port is powering something; blinking: a fault on it."]]
      : null;
    const detHtml = facts ? `<b>${esc(c ? c.name : sw.label)}</b><ul style="margin:4px 0 0;padding-left:18px">${facts.map(([k, v]) => `<li>${esc(k)}: ${esc(v)}</li>`).join("")}</ul>` : "";
    det.hidden = !facts;
    if (det._html !== detHtml) { det._html = detHtml; det.innerHTML = detHtml; }
    const F = net.findings || [];
    const fHtml = F.length ? `<div class="cfg-list">${F.map(f => `<div class="finding" data-level="${esc(f.level)}">
        <div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div>
        <div class="why">${Learn.link(f.why, 2)}</div></div>`).join("")}</div>`
      : `<p><span class="level ok">ok</span> The cameras' power checks out against Luma's wiring pages.</p>`;
    const fb = $("#w-net-findings", root);
    if (fb._html !== fHtml) { fb._html = fHtml; fb.innerHTML = fHtml; }
  }

  function deviceView(name) {
    const m = data.map, dev = data.devices[name] || {};
    if (name === "roboRIO") return { view: "rio", focus: [{ part: "rio_can", state: "here", label: "CAN: one end of the chain, 120 Ω inside" },
      { part: "rio_power", state: "here", label: "Power, from the PDH" }], alt: "The roboRIO's CAN and power connectors" };
    if (name === "PDH") return { view: "pdh", focus: [{ part: "pdh_can", state: "here", label: "CAN" },
      { part: "pdh_term", state: m.pdh.terminationOn ? "ok" : "bad", label: `TERM ${m.pdh.terminationOn ? "ON" : "OFF: switch it ON at the chain's end"}` },
      { part: "pdh_battery", state: "here", label: "Battery in" }], alt: "The PDH's CAN, termination and battery connections" };
    const f = FrcMap.deviceFocus(name, dev.model || dev.kind, m.pdhPorts[name], "here", dev.can_id != null ? `CAN ${dev.can_id}` : "");
    return { view: "controllers", focus: f, alt: `Where ${name} is powered from` };
  }

  // A finding on FIRST's drawing: the bus, the devices it names, their PDH ports.
  function findingView(f) {
    const w = f.where || {}, st = f.level === "error" ? "bad" : "warn";
    if (w.bus) return { view: "can", wires: "can", focus: [{ part: "rio_can", state: "here", label: "roboRIO: one end, 120 Ω inside" },
      { part: "pdh_can", state: st, label: "CAN at the PDH" }, { part: "pdh_term", state: st, label: "TERM switch" }],
      caption: "The CAN pair is brightened." };
    const devs = w.devices || [];
    const focus = devs.flatMap(d => FrcMap.deviceFocus(d, (data.devices[d] || {}).model, w.pdh_port != null && devs.length === 1 ? w.pdh_port : data.map.pdhPorts[d], st));
    if (w.segment) return { view: "can", wires: "can", focus: focus.filter(x => !x.part.startsWith("pdh_")),
      title: w.cut ? `${w.guess ? "If the map's order is right, the cut is" : "The cut is"} between ${w.segment[0]} and ${w.segment[1]}`
        : `Check the CAN plugs between ${w.segment[0]} and ${w.segment[1]}`, caption: "The CAN pair is brightened." };
    return { view: "controllers", focus };
  }

  function paintPdh(rows) {
    const m = data.map, cur = (((data.snapshot || {}).pdh) || {}).currents || [];
    const byPort = {};
    for (const [n, p] of Object.entries(m.pdhPorts)) (byPort[p] = byPort[p] || []).push(n);
    // The simulator has no PDH currents (zeros, or none): 24 empty bars at 0.0 A read as broken
    // (decision 160), so the bars and the zeros go and the line under the ports says why.
    const noAmps = App.practice() && !cur.some(a => Number.isFinite(a) && a !== 0);
    const cells = [];
    for (let p = 0; p < 24; p++) {
      const amps = cur[p], names = byPort[p] || [];
      const pct = Number.isFinite(amps) ? Math.min(100, amps / 40 * 100) : 0;
      cells.push(`<div class="pdh-port ${names.length ? "" : "unmapped"}">
        <span class="mono small">${p}${p >= 20 ? (p === 23 ? " switchable" : " low current") : ""}</span>
        <span class="small names">${esc(names.join(", ") || "nothing mapped")}</span>
        ${noAmps ? "" : `<div class="pdh-bar"><div style="width:${pct}%"></div></div>`}
        <span class="mono small">${Number.isFinite(amps) && !noAmps ? fmt(amps, 1) + " A" : ""}</span></div>`);
    }
    // The same ports on FIRST's drawing of the PDH: what each one feeds, and how hard.
    const bad = new Set((data.findings || []).filter(f => f.where && f.where.pdh_port != null).map(f => f.where.pdh_port));
    FrcMap.render($("#w-pdh-map", root), { view: "pdh", alt: "The PDH, each mapped port labeled with its motor",
      caption: Object.keys(byPort).length ? "Unmapped ports are faded." : "No ports mapped yet: Find the PDH ports, below, fills them in.",
      focus: Object.entries(byPort).map(([p, names]) => {
        const a = cur[p];
        return { part: "pdh_" + p, state: bad.has(+p) ? "bad" : Number.isFinite(a) && a >= 30 ? "warn" : "info",
          label: names.join(", ") + (Number.isFinite(a) && !noAmps ? ` · ${fmt(a, 0)} A` : "") };
      }) });
    $("#w-pdh", root).innerHTML = cells.join("") +
      `<p class="hint" style="grid-column:1/-1">${noAmps ? "No current data in the simulator: each port's bar shows on the real robot. " : ""}Ports 0-19 take 40 A breakers, 20-22 are low-current, 23 is switchable. ${noAmps ? "" : "Each bar is full at 40 A. "}Live currents come from AdvantageKit's PDH log.</p>`;
  }

  function paintFindings() {
    const F = [...extra, ...(data.findings || [])];
    if (mapFinding && !F.some(x => x.title === mapFinding)) { mapFinding = null; $("#w-where-map", root).innerHTML = ""; $("#w-where-map", root)._frc = null; }
    // Decision 270: every red finding, not only the bus's, shows above the chain, which every job
    // shows; "Where to look" opens the findings, which only their own job shows.
    const top = F.filter(f => (f.where && f.where.bus) || f.level === "error");
    const banner = top.length ? `<div class="callout bad row">${top.map(f => esc(f.title)).join(" · ")}
        <button class="btn small" id="w-banner-go" data-tip="wiring.banner-go">Where to look</button></div>` : "";
    const bn = $("#w-banner", root);
    if (bn._html !== banner) {
      bn._html = banner;
      bn.innerHTML = banner;
      const go = $("#w-banner-go", bn);
      if (go) go.onclick = () => {
        HowTo.select("wiring", sectionOf("#w-findings"), true);
        const h = $("#w-findings", root).previousElementSibling;
        if (h) h.scrollIntoView({ block: "nearest" });
      };
    }
    const html = F.length ? F.map(f => `<div class="finding">
        <div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div>
        <div class="why">${Learn.link(f.why, 3)}</div>
        ${f.fix ? `<div class="small"><b>Do:</b> ${Learn.link(f.fix, 2)}</div>` : ""}
        ${f.where ? `<div class="row"><button class="btn small ${mapFinding === f.title ? "primary" : ""}" data-show-map="${esc(f.title)}" data-tip="wiring.onrobot" data-quiet>${mapFinding === f.title ? "Shown below" : "Show on the drawing"}</button>
          ${f.where.reorder ? `<button class="btn small" data-reorder="${esc(f.title)}" data-tip="wiring.reorder">Fix the order from this</button>` : ""}</div>` : ""}</div>`).join("")
      : `<p class="hint">${data.snapshot && data.snapshot.motors ? "Nothing wrong with the CAN bus or the power feeds right now." : "Connect to a robot, or pick a practice fault above to see how a problem shows up."}</p>`;
    // Every second with the live data: rewritten only when it reads differently, so a button keeps
    // its focus and its tip.
    const box = $("#w-findings", root);
    if (box._html === html) return;
    const had = box.contains(document.activeElement) ? document.activeElement.getAttribute("data-show-map") : null;
    box._html = html;
    box.innerHTML = html;
    if (had) { const back = $$("[data-show-map]", box).find(x => x.dataset.showMap === had); if (back) back.focus({ preventScroll: true }); }
    $$("[data-show-map]", box).forEach(b => b.onclick = () => {
      const f = F.find(x => x.title === b.dataset.showMap);
      mapFinding = f ? f.title : null;
      if (f) FrcMap.render($("#w-where-map", root), findingView(f));
      paintFindings();
    });
    $$("[data-reorder]", box).forEach(b => b.onclick = () => {
      const f = F.find(x => x.title === b.dataset.reorder);
      if (f && f.where && f.where.reorder) openEditor(f.where.reorder);
    });
  }

  // ---------------------------------------------------------------- the map editor
  // The editor sits in another section than the drawing: show its section while editing, and the
  // drawing's again after.
  const sectionOf = sel => $(sel, root).closest(".job-area > *");
  // Decision 272: a cut that the map's order can't explain opens the editor with the order that fits
  // (the silent devices after the ones still heard), unconfirmed, for a student to check and save.
  let editNote = "";
  // Decision 277: the buses whose order changed while editing (the arrows, a drag, the bus list). Save
  // asks about each of these, and each bus never checked, whether its order was checked on the robot.
  let changed = new Set();
  function openEditor(reorder) {
    editing = JSON.parse(JSON.stringify(data.map));
    editNote = "";
    changed = new Set();
    const i = reorder ? editing.buses.findIndex(b => b.name === reorder.bus) : -1;
    if (i >= 0) {
      editing.buses[i].chain = reorder.chain.slice();
      editing.buses[i].orderConfirmed = false;
      changed.add(editing.buses[i]);
      editNote = "Moved the devices that went silent after the ones still heard, each in its old order. Check it on the robot: Save asks whether you did."
        + ((reorder.unsure || []).length ? ` The logs don't say whether ${reorder.unsure.join(" or ")} stayed: put ${reorder.unsure.length > 1 ? "each" : "it"} where you find it on the cable.` : "");
    }
    paintEditor();
    if (i >= 0) { const s = $(`#w-editor [data-busi="${i}"]`, root); if (s) s.scrollIntoView({ block: "nearest" }); }
    HowTo.select("wiring", sectionOf("#w-editor"));
    const h = $("#w-editor h3", root);
    h.setAttribute("tabindex", "-1");
    h.focus({ preventScroll: true });
    $("#w-editor", root).scrollIntoView({ block: "nearest" });
  }
  function closeEditor() {
    editing = null;
    editNote = "";
    $("#w-editor", root).hidden = true;
    HowTo.select("wiring", sectionOf("#w-svg"));
    refresh();
  }

  // Decision 278: every bus at once, one under the next, each marked with its cable's color (a band
  // down its left edge and the swatch by its name, the color in words in its Cable list), so a device
  // drags straight from one bus into another. The buses scroll inside the editor, never the page.
  const colorNow = (b, i) => b.color || (data.bus_colors || [])[i] || "yellow";
  const hexOf = (b, i) => (data.palette || {})[colorNow(b, i)] || "#e5d300";
  const swatchFor = (b, i) => `<span class="bus-swatch" style="--c:${esc(hexOf(b, i))}" aria-hidden="true"></span>`;
  const portOf = b => String(b.port || "").toUpperCase();
  function busSection(bus, bi) {
    const chain = bus.chain, palette = data.palette || {}, many = editing.buses.length > 1;
    const taken = editing.buses.map((b, i) => i === bi ? null : colorNow(b, i));
    const sc = data.controller === "systemcore";
    return `<section class="bus-edit bus-band" data-busi="${bi}" style="--c:${esc(hexOf(bus, bi))}" aria-labelledby="we-bus-${bi}">
      <div class="row small bus-head">
        <h4 id="we-bus-${bi}">${swatchFor(bus, bi)}${esc(labelOf(bus))}${sc ? ` <span class="mono">${esc(portOf(bus) || "S?")}</span>` : ""}</h4>
        <label class="row" data-tip="wiring.bus-label">Called <input class="in-9" data-we="label" value="${esc(bus.label || "")}" placeholder="Drive train"></label>
        <label class="row" data-tip="wiring.bus-name">In the code <input class="in-7" data-we="name" value="${esc(bus.name)}"></label>
        <label class="row" data-tip="wiring.bus-color">Cable <select data-we="color">${Object.keys(palette).map(c =>
          `<option value="${c}" ${colorNow(bus, bi) === c ? "selected" : ""} ${taken.includes(c) ? "disabled" : ""}>${c === "lightblue" ? "light blue" : c} / green</option>`).join("")}</select></label>
        ${sc ? `<label class="row" data-tip="wiring.bus-port">Port <select data-we="port"><option value="">?</option>${["S0", "S1", "S2", "S3", "S4"].map(p =>
          `<option ${portOf(bus) === p ? "selected" : ""} ${editing.buses.some((b, i) => i !== bi && portOf(b) === p) ? "disabled" : ""}>${p}</option>`).join("")}</select></label>` : ""}
        ${chain.includes("PDH") ? `<label class="row"><input type="checkbox" data-we="term" ${editing.pdh.terminationOn ? "checked" : ""}> The PDH's termination switch is ON</label>`
          : `<span class="muted">No PDH: its far end needs a 120 Ω terminator.</span>`}
      </div>
      ${chain.length < 2 ? `<p class="small muted">No devices on this bus yet. Drag one here from another bus, or pick this bus in the list beside it.</p>` : ""}
      <ol class="chain-edit" ${chain.length > 8 ? `style="grid-auto-flow:column;grid-template-rows:repeat(${Math.ceil(chain.length / 2)},auto)"` : ""}>${chain.map((n, i) => `<li data-i="${i}" ${FIXED.includes(n) ? "" : `data-dev="${esc(n)}"`}>
        ${FIXED.includes(n) ? "<span></span>" : `<span class="grip" aria-hidden="true" data-tip="wiring.drag">⠿</span>`}<span class="mono small">${i}</span><span>${esc(n)}</span>
        ${FIXED.includes(n) ? "<span></span><span></span>" : `<input type="number" min="0" max="23" placeholder="PDH" data-port="${esc(n)}" value="${editing.pdhPorts[n] ?? ""}" aria-label="PDH port for ${esc(n)}" data-tip="wiring.port">
        <span><button class="btn small" data-up="${i}" ${i <= 1 ? "disabled" : ""} aria-label="Move ${esc(n)} up">↑</button><button class="btn small" data-down="${i}" ${i >= chain.length - 1 || chain[i + 1] === "PDH" ? "disabled" : ""} aria-label="Move ${esc(n)} down">↓</button>
          ${many ? `<select data-move="${esc(n)}" aria-label="Bus for ${esc(n)}" data-tip="wiring.bus-move">${editing.buses.map((b, j) =>
            `<option value="${j}" ${j === bi ? "selected" : ""}>${esc(labelOf(b))}</option>`).join("")}</select>` : ""}</span>`}
      </li>`).join("")}</ol>
    </section>`;
  }

  function paintEditor() {
    const box = $("#w-editor", root);
    const palette = data.palette || {};
    // A repaint keeps the buses' scroll and, after an arrow, the focus on that device's arrow.
    const list0 = $(".bus-list", box), keep = list0 ? list0.scrollTop : 0;
    box.hidden = false;
    box.innerHTML = `<div class="row we-top"><h3>Edit the map</h3>
        <button class="btn small" id="we-add" data-tip="wiring.bus-add" ${editing.buses.length >= Object.keys(palette).length ? "disabled" : ""}>Add a bus</button></div>
      ${editNote ? `<div class="callout warn small">${esc(editNote)}</div>` : ""}
      <p class="small">Follow each CAN cable on the robot from the roboRIO and put the devices in the order you meet them: drag a row by its ⠿ (into another bus too), or use ↑ ↓. Then type the PDH port feeding each controller (it is printed next to each breaker).</p>
      <div class="bus-list">${editing.buses.map(busSection).join("")}</div>
      <div class="row"><button class="btn primary" id="we-save">Save to the robot project…</button><button class="btn" id="we-cancel">Cancel</button>
        <span class="small muted">Saved and redeployed, the map goes to the robot too: Robot Health alerts then name each motor's PDH port, and, once the order is checked, the plugs either side of it.</span></div>`;
    const list = $(".bus-list", box);
    list.scrollTop = keep;
    const busOf = el => +el.closest("[data-busi]").dataset.busi;
    const arrow = (b, to) => b.onclick = () => {
      const bi = busOf(b), i = +b.dataset[to < 0 ? "up" : "down"], name = editing.buses[bi].chain[i];
      const place = move(bi, i, bi, to < 0 ? i - 1 : i + 2);
      paintEditor();
      const row = rowOf(box, name), again = row && ($(to < 0 ? "[data-up]" : "[data-down]", row));
      (again && !again.disabled ? again : row && $(to < 0 ? "[data-down]" : "[data-up]", row))?.focus();
      sayDrag(`${name} moved to place ${place} on ${labelOf(editing.buses[bi])}.`);
    };
    $$("[data-up]", box).forEach(b => arrow(b, -1));
    $$("[data-down]", box).forEach(b => arrow(b, 1));
    $$("[data-port]", box).forEach(inp => inp.onchange = () => {
      if (inp.value === "") delete editing.pdhPorts[inp.dataset.port]; else editing.pdhPorts[inp.dataset.port] = +inp.value;
    });
    $$("[data-we]", box).forEach(el => el.onchange = () => {
      const bus = editing.buses[busOf(el)], v = el.value.trim();
      switch (el.dataset.we) {
        case "label": bus.label = v; break;
        case "name": bus.name = v || bus.name; break;
        case "color": bus.color = el.value; break;
        case "port": if (v) bus.port = v; else delete bus.port; break;
        case "term": editing.pdh.terminationOn = el.checked; return;
      }
      paintEditor();
    });
    $("#we-add", box).onclick = () => {
      const used = editing.buses.map((b, i) => colorNow(b, i));
      editing.buses.push({ name: "bus" + (editing.buses.length + 1), label: "", color: Object.keys(palette).find(c => !used.includes(c)) || "yellow",
        chain: ["roboRIO"], orderConfirmed: false, segmentLengthsM: {} });
      paintEditor();
      const s = $(`[data-busi="${editing.buses.length - 1}"]`, box);
      s.scrollIntoView({ block: "nearest" });
      $("[data-we=label]", s).focus({ preventScroll: true });
    };
    // A device moved to another bus goes to that bus's far end (before the PDH): check its place there.
    $$("[data-move]", box).forEach(sel => sel.onchange = () => {
      const bi = busOf(sel), to = +sel.value, name = sel.dataset.move;
      if (to === bi) return;
      const place = move(bi, editing.buses[bi].chain.indexOf(name), to, null);
      paintEditor();
      const back = $$("[data-move]", box).find(s => s.dataset.move === name);
      if (back) back.focus();
      sayDrag(`${name} moved to place ${place} on ${labelOf(editing.buses[to])}.`);
    });
    // Dragging a row (below): one set of handlers on the box, which a repaint keeps.
    box.onpointerdown = dragDown;
    box.onpointermove = dragMove;
    box.onpointerup = dragUp;
    box.onpointercancel = box.onlostpointercapture = () => dragCancel();
    sayBox();
    $("#we-cancel", box).onclick = closeEditor;
    $("#we-save", box).onclick = askThenSave;
  }

  // Decision 277: Save asks, in one dialog, about each bus whose order changed or was never checked,
  // whether someone followed its cable on the robot. Yes saves it checked (orderConfirmed: true, which
  // lets Robot Health and the cut finder name the plugs either side of a device); Not yet saves it
  // unchecked. A bus already checked and not changed keeps its check and isn't asked.
  function askThenSave() {
    const ask = editing.buses.map((b, i) => ({ b, i })).filter(({ b }) => changed.has(b) || !b.orderConfirmed);
    if (!ask.length) { save(); return; }
    App.modal(`<h2>Did you check this CAN cable order on the robot?</h2>
      <p class="small">For each bus: follow its cable from the roboRIO and see the devices come in the order the map has.</p>
      <div class="order-ask">${ask.map(({ b, i }) => `<fieldset class="order-q bus-band" style="--c:${esc(hexOf(b, i))}">
        <legend>${swatchFor(b, i)}${esc(labelOf(b))}${portOf(b) ? ` <span class="mono">${esc(portOf(b))}</span>` : ""}
          <span class="small muted">${b.chain.length - 1} after the roboRIO${changed.has(b) ? ", order changed" : ""}</span></legend>
        <label class="row"><input type="radio" name="we-ok-${i}" value="yes" data-tip="wiring.order-yes"> Yes, I followed the cable</label>
        <label class="row"><input type="radio" name="we-ok-${i}" value="no" data-tip="wiring.order-no"> Not yet</label>
      </fieldset>`).join("")}</div>
      <p class="small" id="we-ask-why" role="alert"></p>
      <div class="row"><button class="btn primary" id="we-ask-go">Next: see the changes</button><button class="btn" id="we-ask-cancel">Back to the map</button></div>`, m => {
      $("#we-ask-cancel", m).onclick = () => App.closeModal();
      $("#we-ask-go", m).onclick = () => {
        const answers = ask.map(({ i }) => { const r = $(`input[name="we-ok-${i}"]:checked`, m); return r ? r.value : null; });
        const first = answers.indexOf(null);
        if (first >= 0) {
          $("#we-ask-why", m).textContent = `Answer for ${labelOf(ask[first].b)} first: Yes or Not yet.`;
          $(`input[name="we-ok-${ask[first].i}"]`, m).focus();
          return;
        }
        ask.forEach(({ b }, k) => { b.orderConfirmed = answers[k] === "yes"; });
        App.closeModal();
        save();
      };
    });
  }
  async function save() {
    if (await App.previewAndSave({ kind: "wiring", map: editing }, "Save the wiring map")) closeEditor();
  }

  // ---------------------------------------------------------------- moving a device
  // The roboRIO heads every chain and the PDH ends its own: neither moves.
  const FIXED = ["roboRIO", "PDH"];
  // One move, however it is asked for (↑ ↓, the bus list, a drag), so each leaves the same map. The
  // device at place i on bus `from` goes in before place `at` of bus `to` as that chain reads now (null:
  // its far end, before the PDH). To another bus it leaves both buses' order unchecked. Returns its new
  // place, or -1 for nothing moved.
  function moveDevice(buses, from, i, to, at) {
    const a = buses[from], b = buses[to], name = a.chain[i];
    if (i < 1 || FIXED.includes(name)) return -1;
    a.chain.splice(i, 1);
    const end = b.chain[b.chain.length - 1] === "PDH" ? b.chain.length - 1 : b.chain.length;
    if (at == null) at = end;
    else if (a === b && at > i) at--;
    at = Math.max(1, Math.min(at, end));
    b.chain.splice(at, 0, name);
    if (a !== b) a.orderConfirmed = b.orderConfirmed = false;
    return at;
  }
  // The editor's moves: each marks the buses it changed, which Save then asks about (decision 277).
  function move(from, i, to, at) {
    const place = moveDevice(editing.buses, from, i, to, at);
    if (place >= 0) { changed.add(editing.buses[from]); changed.add(editing.buses[to]); }
    return place;
  }

  // ---------------------------------------------------------------- dragging a device
  // A device's row drags to its new place in the cable order, on its own bus or into another bus's
  // section. Pointer events, so a mouse, a pen and a finger take one path (HTML drag events never fire
  // for a finger). It is a drag only past DRAG_PX, so a tap or a click stays one; Esc puts it back.
  // ↑ ↓ and the bus list stay for the keyboard and a screen reader, and every move is said aloud.
  const DRAG_PX = 6;
  let drag = null;
  function sayBox() {
    let sr = document.getElementById("w-drag-say");
    if (!sr) {
      sr = document.createElement("p");
      sr.id = "w-drag-say";
      sr.className = "vw";
      sr.setAttribute("aria-live", "polite");
      document.body.appendChild(sr);
    }
    return sr;
  }
  function sayDrag(text) {
    const sr = sayBox();
    sr.textContent = "";   // the same words twice are still said twice
    setTimeout(() => { sr.textContent = text; }, 50);
  }
  const rowOf = (box, name) => $$("li[data-dev]", box).find(li => li.dataset.dev === name);
  const busIndexOf = name => editing.buses.findIndex(b => b.chain.includes(name));
  function clearAim(box) {
    $$(".drop-before, .drop-after, .drop-in", box).forEach(el => el.classList.remove("drop-before", "drop-after", "drop-in"));
  }

  function dragDown(e) {
    if (drag || !editing || (e.pointerType === "mouse" && e.button !== 0)) return;
    const li = e.target.closest("li[data-dev]");
    if (!li || e.target.closest("input, select, button, label")) return;
    e.preventDefault();   // no text selected, and the focus stays put
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, name: li.dataset.dev,
             from: busIndexOf(li.dataset.dev), on: false, target: null, ghost: null, raf: 0 };
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch (err) { /* the pointer is gone already */ }
  }

  function lift(box) {
    const li = rowOf(box, drag.name), r = li.getBoundingClientRect();
    // A copy of the row rides under the pointer; the row itself stays, dimmed, where it was.
    const ghost = document.createElement("ol");
    ghost.className = "chain-edit chain-ghost";
    ghost.setAttribute("aria-hidden", "true");
    ghost.style.left = r.left + "px";
    ghost.style.top = r.top + "px";
    ghost.style.width = r.width + "px";
    ghost.style.setProperty("--c", li.closest(".bus-edit").style.getPropertyValue("--c"));
    const copy = li.cloneNode(true);
    $$("[data-tip], [id]", copy).forEach(el => { el.removeAttribute("data-tip"); el.removeAttribute("id"); });
    $$("input, select, button", copy).forEach(el => { el.tabIndex = -1; });
    ghost.appendChild(copy);
    document.body.appendChild(ghost);
    document.documentElement.classList.add("chain-dragging");
    drag.ghost = ghost;
    drag.on = true;
    li.classList.add("drag-from");
    document.addEventListener("keydown", dragKey, true);
    edgeScroll(box);
  }

  // Five buses don't fit at once: held near the top or bottom of the buses' list, the drag scrolls it,
  // since a finger on a row drags rather than scrolls.
  function edgeScroll(box) {
    if (!drag || !drag.on) return;
    const list = $(".bus-list", box), r = list.getBoundingClientRect(), E = 36;
    const v = drag.ly < r.top + E ? -8 : drag.ly > r.bottom - E ? 8 : 0;
    if (v && list.scrollHeight > list.clientHeight) {
      const was = list.scrollTop;
      list.scrollTop += v;
      if (list.scrollTop !== was) aim(box, drag.lx, drag.ly);
    }
    drag.raf = requestAnimationFrame(() => edgeScroll(box));
  }

  function dragMove(e) {
    if (!drag || e.pointerId !== drag.id) return;
    drag.lx = e.clientX;
    drag.ly = e.clientY;
    if (!drag.on) {
      if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < DRAG_PX) return;
      lift(e.currentTarget);
    }
    e.preventDefault();
    drag.ghost.style.transform = `translate(${e.clientX - drag.x}px, ${e.clientY - drag.y}px)`;
    aim(e.currentTarget, e.clientX, e.clientY);
  }

  // Where a drop here would land: drag.target = { bus, at }, or null for nowhere (off the buses, or the
  // place it already has). The bus is the section under the pointer (the nearest one, between two),
  // and the place is above or below the middle of its nearest row, marked with a line.
  function aim(box, x, y) {
    clearAim(box);
    drag.target = null;
    const list = $(".bus-list", box), lr = list.getBoundingClientRect(), M = 24;
    if (x < lr.left - M || x > lr.right + M || y < lr.top - M || y > lr.bottom + M) return;
    const gap = rr => Math.hypot(Math.max(rr.left - x, 0, x - rr.right), Math.max(rr.top - y, 0, y - rr.bottom));
    const nearest = els => { let best = null, g0 = Infinity; for (const el of els) { const g = gap(el.getBoundingClientRect()); if (g < g0) { best = el; g0 = g; } } return best; };
    const sec = nearest($$(".bus-edit", list));
    if (!sec) return;
    const bi = +sec.dataset.busi, lis = $$("ol.chain-edit > li", sec), best = nearest(lis);
    const br = best.getBoundingClientRect(), chain = editing.buses[bi].chain;
    const end = chain[chain.length - 1] === "PDH" ? chain.length - 1 : chain.length;
    const at = Math.max(1, Math.min(+best.dataset.i + (y > br.top + br.height / 2 ? 1 : 0), end));
    const i = drag.from === bi ? chain.indexOf(drag.name) : -1;
    if (i >= 0 && (at === i || at === i + 1)) return;   // where it is already
    drag.target = { bus: bi, at };
    if (bi !== drag.from) sec.classList.add("drop-in");
    if (at < lis.length) lis[at].classList.add("drop-before"); else lis[lis.length - 1].classList.add("drop-after");
  }

  function endDrag() {
    const d = drag;
    drag = null;
    if (!d) return null;
    cancelAnimationFrame(d.raf);
    if (d.ghost) d.ghost.remove();
    document.documentElement.classList.remove("chain-dragging");
    document.removeEventListener("keydown", dragKey, true);
    const box = $("#w-editor", root);
    clearAim(box);
    $$(".drag-from", box).forEach(el => el.classList.remove("drag-from"));
    try { if (box.hasPointerCapture(d.id)) box.releasePointerCapture(d.id); } catch (err) { /* released */ }
    return d;
  }

  function dragUp(e) {
    if (!drag || e.pointerId !== drag.id) return;
    const d = endDrag();
    if (!d.on) return;   // a tap or a click, not a drag
    if (!d.target) { sayDrag(`${d.name} not moved.`); return; }
    const to = editing.buses[d.target.bus];
    const place = move(d.from, editing.buses[d.from].chain.indexOf(d.name), d.target.bus, d.target.at);
    paintEditor();
    const li = rowOf($("#w-editor", root), d.name);
    if (li) li.classList.add("landed");
    sayDrag(`${d.name} moved to place ${place} on ${labelOf(to)}.` + (d.target.bus !== d.from ? " Check the order of both buses on the robot." : ""));
  }

  function dragCancel() {
    const d = endDrag();
    if (d && d.on) sayDrag(`Move canceled. ${d.name} is back in its place.`);
  }
  // Esc took here sends no ABORT (app.js reads defaultPrevented), yet still stops a running test: it
  // is left to go on to app.js.
  function dragKey(e) {
    if (e.key !== "Escape") return;
    e.preventDefault();
    dragCancel();
  }

  // ---------------------------------------------------------------- a device's card
  // Hovering a box (or tabbing to it) shows what the part is, with FIRST's drawing of it, and
  // everything known about this one: where it sits, what feeds it, how it is doing.
  const WHAT = {
    "SPARK MAX": "REV's motor controller for one brushless motor. Battery power comes in from a PDH port; commands and its own reports go over the CAN bus; a small cable from the motor tells it the motor's position and speed.",
    "SPARK Flex": "REV's motor controller that bolts straight onto the back of a NEO Vortex (or onto a dock for other motors). Power from a PDH port, commands over the CAN bus.",
    "Talon FX": "CTRE's motor controller, built into the Kraken and Falcon motors. Power from a PDH port, commands over the CAN bus.",
    "REV PDH": "The Power Distribution Hub: it takes the battery's power and splits it to numbered ports, each through its own breaker. On the CAN bus it reports every port's current, and its TERM switch is the bus's far terminator.",
    "roboRIO": "The robot controller: it runs the robot code. One end of the CAN bus, with a 120 Ω terminator built in.",
    "Pigeon 2": "CTRE's gyro: which way the robot faces, for field-relative driving and odometry.",
    "CANcoder": "CTRE's absolute encoder: the wheel's steering angle, even straight after power-on.",
    "NavX": "A gyro on the roboRIO's MXP port: which way the robot faces.",
  };
  const MOTOR = {
    "NEO 550": "a small brushless motor; it overheats quickly above 20 A, so its current limit is low",
    "NEO Vortex": "REV's larger brushless motor; the SPARK Flex mounts on its back",
    "NEO": "REV's brushless motor (V1.1 or 2.0)",
    "Kraken X60": "WCP's brushless motor with a Talon FX inside",
  };
  // Which motor drawings a card shows: one NEO not yet told apart shows both kinds, to tell which it is.
  const MOTOR_PICS = { "NEO V1.1": ["NEO V1.1"], "NEO 2.0": ["NEO 2.0"], "NEO 550": ["NEO 550"],
                       "NEO": ["NEO V1.1", "NEO 2.0"], "NEO (V1.1 or 2.0?)": ["NEO V1.1", "NEO 2.0"] };
  /** The part a device is, as FrcMap.pic names it: the robot controller the design says, or the controller. */
  function partOf(name, dev, what) {
    if (name === "roboRIO") return data.controller === "systemcore" ? "SystemCore" : "roboRIO";
    if (name === "PDH") return "REV PDH";
    return FrcMap.pic(what) ? what : FrcMap.kindLabel(dev.model);
  }
  /** A box's name as people say it: the robot controller is a SystemCore when the design says so. */
  const shown = name => name === "roboRIO" ? partOf(name, {}) : name;
  const ordinal = n => n + (n % 10 === 1 && n % 100 !== 11 ? "st" : n % 10 === 2 && n % 100 !== 12 ? "nd" : n % 10 === 3 && n % 100 !== 13 ? "rd" : "th");

  function cardHtml(name) {
    const m = data.map, dev = data.devices[name] || {}, r = rowsByName()[name], dd = (data.design_devices || {})[name] || {};
    const type = name === "roboRIO" ? partOf(name, dev) : (dev.type || dev.model || "");
    const [ctl, motor] = type.split(" · ");
    const live = r && r.controller;
    // The part's drawing and its motor's beside it; a SPARK Flex is drawn docked on its Vortex already.
    const part = partOf(name, dev, live || ctl);
    const pics = [part, ...(part === "SPARK Flex" ? [] : MOTOR_PICS[motor] || [])]
      .map(k => FrcMap.pic(k) && { ...FrcMap.pic(k), cap: k }).filter(Boolean);
    // Its status light, every color and pattern; marked where its faults say it should be now.
    // The robot controller's lights are the design's controller's (a SystemCore's are its own).
    const light = name === "roboRIO" ? part : Blinks.has(live || ctl) ? live || ctl : Blinks.has(part) ? part : null;
    const bi = m.buses.findIndex(b => b.chain.includes(name)), bus = m.buses[bi];
    const at = bus ? bus.chain.indexOf(name) : -1;
    const before = at > 0 ? bus.chain[at - 1] : null, after = bus && at >= 0 && at < bus.chain.length - 1 ? bus.chain[at + 1] : null;
    const port = m.pdhPorts[name];
    const facts = [];
    if (dev.can_id != null) facts.push([`<span class="term" tabindex="0" data-learn="frc_can_id">CAN ID</span>`, String(dev.can_id)]);
    // The robot controller is where a bus starts (place 0); the devices count from 1 after it.
    if (bus) facts.push(["Bus", at === 0 ? `${swatchOf(bi)}${esc(labelOf(bus))}: it starts here${after ? `, then ${esc(shown(after))}` : ""}`
      : `${swatchOf(bi)}${esc(labelOf(bus))}, ${ordinal(at)} along it` + (before || after ? `: between ${esc(before ? shown(before) : "the start")} and ${esc(after ? shown(after) : "the far end")}` : "")]);
    if (port != null) facts.push(["Power", `PDH port ${port}${dd.breaker ? `, ${dd.breaker} A breaker` : ""}`]);
    else if (dev.kind === "controller") facts.push(["Power", `PDH port not set${dd.breaker ? ` (${dd.breaker} A breaker in the design)` : ""}`]);
    if (dd.subsystem) facts.push(["Part of", esc(dd.subsystem)]);
    if (dd.positive) facts.push(["Positive is", esc(dd.positive)]);
    if (live && ctl && !ctl.startsWith(live)) facts.push(["Code mismatch", `<span class="bad-ink">it says it is a ${esc(live)}; the code created a ${esc(ctl)}</span>`]);
    if (r && r.firmware) facts.push(["Firmware", esc(r.firmware)]);
    if (dev.source) facts.push(["In the code", `<span class="mono">${esc(dev.source)}</span>`]);
    let health = "";
    if (r) {
      const bad = [r.present === 0 ? "off the CAN bus now" : null, r.flags || null].filter(Boolean);
      const sticky = [r.history || null, r.dropouts ? `dropped off the bus ${r.dropouts}×` : null, r.resets ? `rebooted ${r.resets}×` : null,
        r.brownouts ? `low supply voltage ${r.brownouts}×` : null].filter(Boolean);
      health = `<div class="dcard-faults small"><h4>Faults</h4>
        ${bad.length ? `<p class="bad-ink"><b>✕ Now:</b> ${esc(bad.join("; "))}</p>`
          : `<p><span class="level ok">ok</span> heard on the bus, no faults now${Number.isFinite(r.bus_volts) ? ` · ${fmt(r.bus_volts, 2)} V at the controller` : ""}</p>`}
        ${sticky.length ? `<p class="warn-ink"><b>! Sticky</b> (since the code started, or the last Clear sticky faults): ${esc(sticky.join("; "))}</p>`
          : `<p class="muted">No sticky faults.</p>`}</div>`;
    }
    // Its settings as it reported them at startup: current limits, PID, feedforward, MAXMotion.
    const st = (r && r.settings) || {}, nm = v => typeof v === "number" ? String(+v.toPrecision(4)) : esc(String(v));
    // What was changed live since the code started (the Tune or Systems tab): marked where it shows.
    const liveSet = new Set(String(st.live || "").split(",").filter(Boolean));
    const mark = k => liveSet.has(k) ? `<sup class="live-mark">live</sup>` : "";
    const list = keys => keys.filter(([k]) => st[k] != null).map(([k, l]) => `${l} ${nm(st[k])}${mark(k)}`).join(" · ");
    const sets = [];
    const lim = [st.stallA != null ? `${nm(st.stallA)} A` : null, st.freeA ? `${nm(st.freeA)} A at speed` : null,
      st.secondaryA ? `secondary ${nm(st.secondaryA)} A` : null].filter(Boolean).join(" · ");
    const guardNow = r && Number.isFinite(r.limit) && st.stallA != null && Math.round(r.limit) !== Math.round(st.stallA)
      ? ` <span class="warn-ink">· ${nm(r.limit)} A now (the motor guard)</span>` : "";
    if (lim || guardNow) sets.push(["Current limit", lim + guardNow]);
    const mode = [st.idle ? esc(String(st.idle).replace(/^k/i, "").toLowerCase()) + " mode" : null, st.inverted === "yes" ? "inverted" : null,
      st.rampS ? `closed-loop ramp ${nm(st.rampS)} s${mark("rampS")}` : null,
      st.openRampS ? `open-loop ramp ${nm(st.openRampS)} s${mark("openRampS")}` : null].filter(Boolean).join(" · ");
    if (mode) sets.push(["Mode", mode]);
    for (const [title, keys] of [["PID", [["kP", "kP"], ["kI", "kI"], ["kD", "kD"], ["iZone", "I zone"], ["allowedErr", "allowed error"]]],
      ["Feedforward", [["kS", "kS"], ["kV", "kV"], ["kA", "kA"], ["kG", "kG"], ["kCos", "kCos"]]],
      ["MAXMotion", [["mmCruise", "cruise"], ["mmAccel", "accel"], ["mmError", "allowed error"]]]]) {
      const t = list(keys);
      if (t) sets.push([title, t]);
    }
    if (st.follows) sets.push(["Follows", `CAN ID ${nm(st.follows)}`]);
    const settingsHtml = name === "roboRIO" || name === "PDH" ? "" : `<div class="dcard-settings small"><h4>Its settings</h4>
      ${sets.length ? `<dl class="dcard-facts">${sets.map(([k, v]) => `<dt>${k}</dt><dd class="mono">${v}</dd>`).join("")}</dl>
        <p class="muted">As it reported them when the robot code started, in its own units (its conversion factors)${liveSet.size
          ? `; <sup class="live-mark">live</sup> marks a value changed since on the Tune or Systems tab, which it runs now (a restart puts the code's or slothtune.json's back)` : ""}.</p>`
        : `<p class="muted">${!App.connected() ? "Connect to read its PID, MAXMotion and current limits from it."
          : r ? "It didn't report them: robot code from before this tool read them, or a controller that won't say."
          : "The robot doesn't watch this one, so it can't read them."}</p>`}</div>`;
    const lightCtx = { mode: Blinks.liveMode(), flags: r && r.flags, present: r && r.present, duty: r && r.duty, idle: st.idle };
    const lightNow = !!light && Blinks.showsNow(light, lightCtx);
    return `<div class="dcard-main"><div class="dcard-head"><b>${esc(shown(name))}</b><span class="small muted">${esc(type)}</span></div>
      ${pics.length ? `<div class="dcard-pics">${pics.map(p => `<figure><img src="${p.src}" alt="${esc(p.alt)}" width="${p.w}" height="${p.h}">
        <figcaption>${esc(p.cap)}</figcaption></figure>`).join("")}</div>` : ""}
      ${WHAT[live || ctl] ? `<p class="small">${esc(WHAT[live || ctl])}${motor && MOTOR[motor] ? ` This one drives a ${esc(motor)}: ${esc(MOTOR[motor])}.` : ""}</p>` : ""}
      <dl class="dcard-facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
      ${health}
      ${settingsHtml}
      ${pics.length ? `<p class="dcard-credit">Drawings: FRC Control System Diagrams, by Team 3161, CC BY 4.0.</p>` : ""}</div>
      ${light ? `<div class="dcard-lights"><h4>${lightNow ? "Its status light now" : "Its status light"}</h4><p class="small muted">${esc(Blinks.DEVICES[light].light)}</p>
        ${Blinks.table(light, { compact: true, ctx: lightCtx, only: lightNow })}
        <p class="dcard-credit">From ${Blinks.source(light)}. Troubleshoot, Status lights: what to do for each.</p></div>` : ""}`;
  }

  let hoverName = null, hoverEl = null;
  function showCard(name, g) {
    const card = $("#w-card");
    hoverName = name;
    hoverEl = g;
    card.innerHTML = cardHtml(name);
    card.classList.toggle("wide", !!$(".dcard-lights", card));
    card.hidden = false;
    // Beside the box, on whichever side has room, kept on screen.
    const b = g.getBoundingClientRect(), w = card.offsetWidth, h = card.offsetHeight;
    let x = b.right + 10;
    if (x + w > innerWidth - 8) x = Math.max(8, b.left - w - 10);
    const y = Math.min(Math.max(8, b.top), innerHeight - h - 8);
    card.style.left = x + "px";
    card.style.top = y + "px";
  }
  function hideCard() { hoverName = null; hoverEl = null; $("#w-card").hidden = true; }
  // A card a finger held open goes at the next touch anywhere but its own box (a hold sends no
  // mouseleave). Not mid-hold: that touch is the one opening it.
  document.addEventListener("pointerdown", e => {
    if (e.pointerType === "touch" && hoverName && !(hoverEl && hoverEl.contains(e.target)) && !$("#w-card").contains(e.target)) hideCard();
  }, true);

  // ---------------------------------------------------------------- finding PDH ports
  const STATUS = { found: "found", none: "nothing rose", unclear: "unclear", together: "ran together", idle: "never ran" };
  const VERDICT = { same: "good", new: "info", differs: "warn" };

  async function findByPulse() {
    const out = $("#wf-out", root);
    $("#wf-logs", root).innerHTML = "";
    // Decision 160: refused beside the button until the next action, not in a toast; the button keeps
    // the focus while it runs (App.whileRunning), and the motors wait their second (App.runTest).
    const b = $("#wf-pulse", root);
    if (!App.connected()) { App.refuse(b, "Connect to the robot first (or try Practice)."); return; }
    if (!["BLOCKS", "SIM"].includes(App.env())) { App.refuse(b, 'Say where the robot is first: On blocks (the "Where" chip at the top).'); return; }
    out.innerHTML = `<div class="callout info">Every wheel off the ground. Enable the robot, then hold the deadman (the tester's joystick right bumper, or Hold to run on screen) for about 12 seconds while each swerve motor turns in turn.</div>`;
    await App.whileRunning(b, async () => {
      try {
        const doc = await App.runTest("pdh_map", "ALL", {});  // needs-library: #wf-pulse
        showFound(await App.api("/api/wiring/pdhfind?run=" + encodeURIComponent(doc._file)), "pulse");
      } catch (e) { out.innerHTML = `<p class="hint">${esc(e.message)}</p>`; }
    });
  }

  async function chooseLog() {
    let folder = "";
    try { folder = localStorage.getItem("slothtune.logfolder") || ""; } catch (e) { /* storage blocked */ }
    const box = $("#wf-logs", root);
    $("#wf-out", root).innerHTML = "";
    box.innerHTML = `<div class="row"><input id="wf-folder" style="min-width:22em" placeholder="Folder with .wpilog files" aria-label="Log folder" value="${esc(folder)}" data-tip="wiring.logfolder">
      <button class="btn" id="wf-browse" data-tip="runs.browse">Browse…</button>
      <button class="btn" id="wf-list">List logs</button></div><p class="hint">Best: a practice log where each mechanism ran on its own for a moment.</p><div id="wf-loglist"></div>`;
    const list = async () => {
      const f = $("#wf-folder", box).value;
      try { localStorage.setItem("slothtune.logfolder", f); } catch (e) { /* storage blocked */ }
      const r = await App.api("/api/logs?folder=" + encodeURIComponent(f));
      const ll = $("#wf-loglist", box);
      if (!r.ok) { ll.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
      ll.innerHTML = r.files.length ? `<div class="tblwrap"><table class="t"><tbody>${r.files.slice(0, 20).map(x => `<tr>
          <td class="mono small">${esc(x.name)}</td><td class="small">${new Date(x.mtime * 1000).toLocaleString()}</td>
          <td><button class="btn small" data-plog="${esc(x.path)}">Use this log</button></td></tr>`).join("")}</tbody></table></div>`
        : `<p class="hint">No .wpilog files in that folder.</p>`;
      $$("[data-plog]", ll).forEach(b => b.onclick = async () => {
        $("#wf-out", root).innerHTML = `<p class="hint">Matching currents in ${esc(b.dataset.plog)}…</p>`;
        showFound(await App.api("/api/wiring/pdhfind?log=" + encodeURIComponent(b.dataset.plog)), "log");
      });
    };
    $("#wf-list", box).onclick = list;
    $("#wf-browse", box).onclick = async () => {
      const f = await App.pickFolder($("#wf-folder", box).value);
      if (!f) return;
      $("#wf-folder", box).value = f;
      list();
    };
    if (folder) list();
  }

  function showFound(r, source) {
    const out = $("#wf-out", root);
    if (r.ok === false) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    const rows = r.rows || [], chain = new Set(data ? data.map.buses.flatMap(b => b.chain) : []);
    const usable = x => x.port != null && !r.practice && x.verdict !== "same" && chain.has(x.name);
    extra = (r.findings || []).filter(f => f.where);
    out.innerHTML = `
      ${r.practice ? `<div class="callout info">Practice data from a made-up robot, so nothing here can be saved. One motor is fed from somewhere else on purpose.</div>` : ""}
      ${rows.length ? `<div class="tblwrap"><table class="t fit-w" style="min-width:min(100%,640px)"><thead><tr><th>Motor</th><th data-tip="wiring.pf-found" data-quiet>Found port</th>
          <th>${source === "log" ? `<span class="term" data-learn="battery_current">Match</span>` : `<span class="term" data-learn="battery_current">Rise</span>`}</th>
          <th data-tip="wiring.pf-map" data-quiet>In the map</th><th></th><th>Use</th></tr></thead><tbody>
        ${rows.map((x, i) => `<tr><td>${esc(x.name)}</td>
          <td class="num">${x.port != null ? x.port : x.port_guess != null && x.status !== "none" ? `<span class="muted">${x.port_guess}?</span>` : "–"}</td>
          <td class="num small">${x.rise_a != null ? fmt(x.rise_a, 2) + " A" : x.corr != null ? fmt(x.corr, 2) : ""}</td>
          <td class="num">${x.mapped != null ? x.mapped : "–"}</td>
          <td><span class="chip ${x.status === "found" ? VERDICT[x.verdict] || "" : x.status === "idle" ? "" : "warn"}">${esc(x.status === "found" ? (x.verdict === "same" ? "matches the map" : x.verdict === "new" ? "new" : "differs from the map") : STATUS[x.status] || x.status)}</span></td>
          <td>${usable(x) ? `<input type="checkbox" data-use="${i}" checked aria-label="Use port ${x.port} for ${esc(x.name)}">` : x.port != null && !chain.has(x.name) && !r.practice ? `<span class="small muted">not in the map</span>` : ""}</td></tr>`).join("")}
        </tbody></table></div>` : ""}
      ${(r.findings || []).map(f => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div>
        <div class="why">${Learn.link(f.why, 2)}</div></div>`).join("")}
      ${r.plot && r.plot.t.length ? `<h4>What the PDH saw</h4><canvas id="wf-plot" role="img" style="width:100%;height:240px" aria-label="Plot: current on each PDH port during the motor pulses"></canvas>
        <p class="hint">Current on each PDH port, in amps. Each shaded span is one motor's pulse: the line that jumps inside it is that motor's port. <span class="if-mouse">Hover a span</span><span class="if-touch">Tap a span</span> for its numbers.</p>` : ""}
      ${rows.some(usable) ? `<button class="btn primary" id="wf-save">Save the ticked ports to the map…</button>` : ""}`;
    if (r.plot && r.plot.t.length) {
      // Tokens, so each line keeps 3:1+ on the panel in both themes (the old fixed orange was 2.61:1 on white).
      const cols = ["--s0", "--s1", "--s2", "--s3", "--accent", "--s4", "--muted"];
      const series = Object.entries(r.plot.channels).map(([p, y], i) => ({ x: r.plot.t, y, color: cols[i % cols.length], width: 1.4, label: "port " + p }));
      const notes = r.plot.pulses.map(s => ({ type: "vspan", x0: s.x0, x1: s.x1, learn: "battery_current",
        label: s.name.replace(/^(front|back)(left|right) /, (m, a, b) => a[0].toUpperCase() + b[0].toUpperCase() + " "),
        text: s.port != null ? `${s.name}: port ${s.port} rose ${fmt(s.rise_a, 2)} A` : `${s.name}: no port rose clearly` }));
      Plot.draw($("#wf-plot", out), { series, xlabel: "s", annotations: notes });
    }
    const save = $("#wf-save", out);
    if (save) save.onclick = async () => {
      const map = JSON.parse(JSON.stringify(data.map));
      $$("[data-use]", out).forEach(cb => { if (cb.checked) { const x = rows[+cb.dataset.use]; map.pdhPorts[x.name] = x.port; } });
      if (await App.previewAndSave({ kind: "wiring", map }, "Save PDH ports to the wiring map")) { extra = []; out.innerHTML = ""; refresh(); }
    };
    if (data) paint();
  }

  // ---------------------------------------------------------------- the wiggle test
  let wig = null;

  // sweep (decision 429): with the robot's CAN listener on, one walk along each CAN cable instead of a
  // step for each link. The listener sees a gap of a few hundredths of a second, and the server names
  // the cable each time something blinks (canheard.blinks), so nobody has to stop at each plug.
  function wiggleSteps(sweep) {
    const m = data.map, steps = [], many = m.buses.length > 1;
    for (const b of m.buses) {
      const chain = b.chain;
      if (sweep) {
        steps.push({ key: `sweep:${b.name}`, kind: "sweep", bus: b.name,
          text: `CAN${many ? ` (${esc(b.name)})` : ""}: walk the cable from <b>${esc(chain[0])}</b> to <b>${esc(chain[chain.length - 1])}</b>, wiggling every plug and every stretch of cable on the way. No need to stop at each one: the list names the cable each time something blinks.` });
        continue;
      }
      for (let i = 0; i + 1 < chain.length; i++) {
        steps.push({ key: `can:${chain[i]}|${chain[i + 1]}`, kind: "can", seg: [chain[i], chain[i + 1]],
          text: `CAN${many ? ` (${esc(b.name)})` : ""}: wiggle the cable and both plugs between <b>${esc(chain[i])}</b> and <b>${esc(chain[i + 1])}</b>.` });
      }
    }
    const devices = [...new Set(m.buses.flatMap(b => b.chain))].filter(n => n !== "roboRIO" && n !== "PDH");
    for (const n of devices) {
      const dev = data.devices[n] || {};
      if (dev.kind && dev.kind !== "controller") continue;
      const port = m.pdhPorts[n];
      steps.push({ key: `power:${n}`, kind: "power", dev: n,
        text: `Power: wiggle <b>${esc(n)}</b>'s power leads, from ${port != null ? `PDH port ${port} and its breaker` : "its PDH port"} to the controller.` });
    }
    steps.push({ key: "main", kind: "main", text: "Main power: wiggle the battery leads, the main breaker and the PDH's input lugs." });
    return steps;
  }

  function changes(prev, now) {
    const out = [], before = {};
    for (const r of prev.motors || []) before[r.name] = r;
    for (const r of now.motors || []) {
      const b = before[r.name];
      if (!b) continue;
      if (b.present && !r.present) out.push(`${r.name} went off the CAN bus`);
      if ((r.dropouts || 0) > (b.dropouts || 0)) out.push(`${r.name} dropped out`);
      if ((r.resets || 0) > (b.resets || 0)) out.push(`${r.name} lost power and rebooted`);
      if ((r.brownouts || 0) > (b.brownouts || 0)) out.push(`${r.name} saw low supply voltage`);
    }
    const a = prev.can || [], c = now.can || [];
    if (c.length > 5 && a.length > 5 && c[5] > a[5]) out.push(`CAN errors (${c[5] - a[5]} loops)`);
    if (c[1] > (a[1] || 0)) out.push("the CAN bus shut itself down (bus-off)");
    return out;
  }

  // Many polls make many small events: add up the CAN error loops, count repeats.
  function summarize(ev) {
    let loops = 0;
    const seen = new Map();
    for (const e of ev) {
      const m = /^CAN errors \((\d+) loops\)$/.exec(e);
      if (m) loops += +m[1]; else seen.set(e, (seen.get(e) || 0) + 1);
    }
    const out = loops ? [`CAN errors in ${loops} robot loop${loops === 1 ? "" : "s"}`] : [];
    for (const [t, n] of seen) out.push(n > 1 ? `${t} (${n} times)` : t);
    return out;
  }

  async function wiggleTick() {
    if (!wig || wig.busy) return;
    wig.busy = true;
    try {
      const step = wig.steps[wig.i], at = wig.i, sweep = step.kind === "sweep";
      const r = sweep ? await App.api(`/api/wiring/heard?prev=${encodeURIComponent(JSON.stringify(wig.counts))}${wig.practice ? "&practice=1" : ""}`)
        : wig.practice ? await App.api(`/api/wiring/wiggle?step=${encodeURIComponent(step.key)}`) : await App.api("/api/wiring");
      const snap = r.snapshot || {};
      if (!snap.motors) { wig.note = "No live data: is the robot connected?"; return; }
      if (sweep) {
        if (!r.on) { wig.note = "The robot's CAN listener stopped answering: it switches itself off if it slows the robot's loop. Stop, and start again for a step for each link."; return; }
        for (const b of r.blinks || []) {
          (wig.blinks[at] = wig.blinks[at] || []).push(b);
          (wig.events[at] = wig.events[at] || []).push(b.text);
          wig.flash = Date.now();
        }
        wig.counts = r.counts || wig.counts;
      }
      if (wig.last) {
        const seen = changes(wig.last, snap);
        if (seen.length) {
          (wig.events[wig.i] = wig.events[wig.i] || []).push(...seen);
          wig.flash = Date.now();
        }
      }
      wig.last = snap;
      wig.live = true;
      wig.note = "";
    } finally {
      if (wig) { wig.busy = false; paintWiggle(); }
    }
  }

  // fast: practice the one-walk test. On a robot it is used whenever the robot's CAN listener is on.
  async function startWiggle(practice, fast) {
    if (!data) return;
    if (!practice && !App.connected()) { App.toast("Connect to the robot first (or try Practice)."); return; }
    stopWiggle();
    demo = ""; logAt = null;
    if (practice) await App.api("/api/wiring/wiggle?reset=1");
    const h = practice ? (fast ? await App.api("/api/wiring/heard?practice=1&reset=1") : null) : await App.api("/api/wiring/heard");
    const sweep = !!(h && h.ok && h.on);
    wig = { practice, sweep, steps: wiggleSteps(sweep), i: 0, events: {}, blinks: {}, counts: sweep ? h.counts : null,
      last: null, note: "", flash: 0, busy: false };
    wig.timer = setInterval(wiggleTick, 250);
    paintWiggle();
  }

  function stopWiggle() {
    if (wig) clearInterval(wig.timer);
  }

  function wiggleFindings() {
    const F = [];
    wig.steps.forEach((s, i) => {
      const ev = wig.events[i];
      if (!ev || !ev.length) return;
      if (s.kind === "sweep") {
        // Each place that blinked, once, with how often and the longest gap.
        const places = new Map();
        for (const b of wig.blinks[i] || []) {
          const k = (b.segment || b.names).join("|");
          const e = places.get(k) || { b, n: 0, longest: 0 };
          e.n++; e.longest = Math.max(e.longest, b.longest || 0);
          places.set(k, e);
        }
        for (const { b, n, longest } of places.values()) {
          const title = b.segment ? `Wiggling made the CAN bus blink between ${b.segment[0]} and ${b.segment[1]}`
            : b.kind === "one" ? `Wiggling made ${b.names[0]} blink` : `Wiggling made ${b.names.length} devices blink, not in one run`;
          F.push({ level: "warn", title,
            why: `${b.text} Seen ${n === 1 ? "once" : `${n} times`}, the longest gap ${Math.round(longest * 1000)} ms. Reseat both plugs, check the pins are fully home and the latches catch, and look for a nicked or crushed wire; re-crimp or replace that cable.`,
            where: b.segment ? (b.guess ? { segment: b.segment, guess: true } : { segment: b.segment }) : { devices: b.names } });
        }
        const rest = summarize(ev.filter(e => !(wig.blinks[i] || []).some(b => b.text === e)));
        if (rest.length) F.push({ level: "warn", title: "Walking the CAN cable caused trouble",
          why: `${rest.slice(0, 6).join("; ")}${rest.length > 6 ? "; …" : ""}. It can't be placed from this: go back over the cable slowly and watch which plug it follows.`, where: { bus: true } });
        return;
      }
      const what = summarize(ev);
      const title = s.kind === "can" ? `Wiggling the CAN cable between ${s.seg[0]} and ${s.seg[1]} caused trouble`
        : s.kind === "power" ? `Wiggling ${s.dev}'s power leads caused trouble` : "Wiggling the main power caused trouble";
      const why = `${what.slice(0, 6).join("; ")}${what.length > 6 ? "; …" : ""}. ` + (s.kind === "can"
        ? "Reseat both plugs, check the pins are fully home and the latches catch, and look for a nicked or crushed wire; re-crimp or replace that cable."
        : s.kind === "power" ? "Check the leads are fully in the Wago or terminal, the crimps hold when tugged, and the breaker is seated firmly in its port."
        : "Tighten the battery and PDH lugs, check the main breaker's bolts, and look for a cracked battery terminal.");
      F.push({ level: "warn", title, why, where: s.kind === "can" ? { segment: s.seg } : s.kind === "power" ? { devices: [s.dev] } : { bus: true } });
    });
    return F;
  }

  function paintWiggle() {
    const box = $("#ww-body", root);
    if (!wig) { box.innerHTML = ""; box._ww = null; return; }
    // Built once per test; four times a second only the parts that read differently are rewritten.
    // Rebuilding it all lost focus on Next, snapped All steps shut and replaced the live region.
    if (!box._ww || box._ww.wig !== wig) {
      box.innerHTML = `<div data-ww="head"></div>
        <div class="wiggle-step" data-ww="card" aria-live="polite"></div>
        <div class="row" data-ww="buttons"><button class="btn" id="ww-back" data-tip="wiring.wiggle-back">◂ Back</button>
          <button class="btn primary" id="ww-next" data-tip="wiring.wiggle-next"></button>
          <button class="btn" id="ww-stop" data-tip="wiring.wiggle-stop">Stop</button></div>
        <details data-ww="all"><summary class="small">All steps</summary><ol class="small wiggle-list" data-ww="list"></ol></details>`;
      box._ww = { wig, html: {} };
      const q = id => $(id, box);
      q("#ww-back").onclick = () => { if (wig.i > 0) { wig.i--; paintWiggle(); } };
      q("#ww-next").onclick = () => {
        if (wig.i + 1 < wig.steps.length) { wig.i++; wig.last = null; paintWiggle(); return; }
        finishWiggle(true);
      };
      q("#ww-stop").onclick = () => finishWiggle(false);
      // The head is rewritten as it changes, so its one button is caught here, on the box.
      box.onclick = e => { if (e.target.closest("#ww-fast") && wig && wig.practice) startWiggle(true, !wig.sweep); };
    }
    const part = k => $(`[data-ww="${k}"]`, box);
    const set = (k, html) => { if (box._ww.html[k] !== html) { box._ww.html[k] = html; part(k).innerHTML = html; } };
    const s = wig.steps[wig.i], ev = wig.events[wig.i] || [];
    const done = wig.done;
    if (done) {
      const F = wiggleFindings();
      set("head", F.length ? `<p><b>${F.length} place${F.length > 1 ? "s" : ""} to fix</b>, marked on the map above.</p>`
        : `<p><b>Nothing moved anything.</b> If the fault still happens on the field, it may need the robot moving: try a practice match and the Match logs summary.</p>`);
    } else {
      // Decision 429: which of the two tests this is, and (in practice) a way to try the other.
      const how = wig.sweep
        ? "The robot's CAN listener is on, so this is the one-walk test: it sees a gap of a few hundredths of a second, and names the cable itself."
        : "A step for each link. With the robot's CAN listener on (<span class=\"mono\">canHeard</span> in the robot's slothtune.json) it becomes one walk along the cable.";
      set("head", `${wig.practice ? `<div class="callout info">Practice: a made-up robot with one loose CAN plug and one loose power lead. Find them. ${how}
          <button class="btn small" id="ww-fast" data-tip="wiring.wiggle-fast">${wig.sweep ? "Practice a step for each link" : "Practice the one-walk test"}</button></div>`
          : `<p class="small muted">${how}</p>`}
        ${data.map.buses.every(b => b.orderConfirmed) ? "" : `<div class="callout warn">The CAN order in the map has not been checked on the robot, and these steps follow it. Check it first (Edit the map), so each step names the cable you are holding.</div>`}`);
      set("card", `<div class="small muted">Step ${wig.i + 1} of ${wig.steps.length}</div>
        <div class="wiggle-text">${s.text}</div>
        <div class="small">${ev.length ? `<b>Seen during this step:</b> ${esc(summarize(ev).join("; "))}` : "Nothing seen yet. Keep wiggling for a few seconds."}</div>
        ${wig.note ? `<div class="small warn-text">${esc(wig.note)}</div>` : ""}`);
      part("card").classList.toggle("hot", Date.now() - wig.flash < 1500);
      $("#ww-back", box).disabled = wig.i === 0;
      $("#ww-next", box).textContent = wig.i + 1 < wig.steps.length ? "Next ▸" : "Finish";
    }
    part("card").hidden = done;
    part("buttons").hidden = done;
    if (done && !box._ww.opened) { box._ww.opened = true; part("all").open = true; }
    set("list", wig.steps.map((x, i) => {
      const e = wig.events[i] || [];
      return `<li class="${i === wig.i && !done ? "current" : ""}"><span class="chip ${e.length ? "warn" : i < wig.i || done ? "good" : ""}">${e.length ? "trouble" : i < wig.i || done ? "quiet" : "to do"}</span> ${x.text}</li>`;
    }).join(""));
  }

  function finishWiggle(completed) {
    stopWiggle();
    wig.done = true;
    extra = wiggleFindings();
    // Only a test that went through every step, watching a live robot, counts; Stop counts nothing.
    if (!wig.practice && completed && wig.live) {
      // Decision 766: Troubleshoot says these words on the check that asked for the test: how many more, too.
      const bads = extra.filter(f => f.level === "error" || f.level === "warn"), bad = bads[0];
      HowTo.mark("wiring", "wire_wiggle", !bad, bad ? `${bad.title}${bads.length > 1 ? `, and ${bads.length - 1} more finding${bads.length > 2 ? "s" : ""}` : ""}` : "Nothing dropped when a plug moved.");
    }
    paintWiggle();
    paint();
  }

  // ---------------------------------------------------------------- the one-plug check (decision 426)
  // Proves the map's CAN order from the robot: with one plug pulled, everything past it goes silent.
  // The server compares who is silent with who the map puts past that plug (wiring.plug_check). What
  // each plug said is kept for this visit; the last answer goes to the Guide.
  let plug = null;
  const plugBus = () => data.map.buses[plug.bus] || data.map.buses[0];
  function plugAsk(first) {
    const q = [`bus=${encodeURIComponent(plugBus().name)}`];
    if (first) q.push(`first=${encodeURIComponent(first)}`);
    if (plug.practice) q.push(`practice=${plug.wrong ? "wrong" : "1"}`);
    return App.api("/api/wiring/plug?" + q.join("&"));
  }
  async function plugSpots() {
    plug.busy = true; plug.check = null;
    paintPlug();
    const mine = plug, r = await plugAsk(null);
    if (plug !== mine) return;
    plug.busy = false;
    plug.error = r.ok ? "" : (r.error || "Couldn't read the robot.");
    plug.connected = !!r.connected;
    plug.spots = r.spots || [];
    if (!plug.spots.some(s => s.first === plug.first)) plug.first = (plug.spots[Math.floor(plug.spots.length / 2)] || {}).first || null;
    paintPlug();
  }
  async function startPlug(practice) {
    if (!data) return;
    plug = { practice, wrong: false, bus: 0, first: null, spots: [], check: null, seen: {}, busy: false, error: "", connected: false };
    await plugSpots();
  }
  async function plugCheck() {
    plug.busy = true;
    paintPlug();
    const mine = plug, r = await plugAsk(plug.first);
    if (plug !== mine) return;
    plug.busy = false;
    plug.check = r.ok ? r.check : { verdict: "cant", title: r.error || "Couldn't read the robot.", text: "" };
    if (r.ok && ["agrees", "differs"].includes(r.check.verdict)) {
      plug.seen[plug.bus + "|" + plug.first] = r.check.verdict;
      // Only a live robot counts: practice proves nothing about this robot's cable.
      if (!plug.practice) HowTo.mark("wiring", "wire_plug", r.check.verdict === "agrees", r.check.title);
    }
    paintPlug();
    const v = $("#wp-verdict", root);
    if (v) v.focus();
  }
  function paintPlug() {
    const box = $("#wp-body", root);
    if (!plug) { box.innerHTML = ""; return; }
    const B = data.map.buses, b = plugBus(), c = plug.check;
    const spot = plug.spots.find(s => s.first === plug.first);
    const said = s => plug.seen[plug.bus + "|" + s.first];
    const all = plug.spots.length > 0 && plug.spots.every(s => said(s) === "agrees");
    const tone = { agrees: "good", differs: "warn", none: "info", cant: "warn" };
    box.className = "wp-body";
    box.innerHTML = `<div class="wp-main">
      ${plug.practice ? `<div class="callout info">Practice: a made-up robot wired as this map says. Pick a plug and check it; tick the box to hide one mistake in the map and see what that looks like. Nothing is saved.</div>` : ""}
      ${plug.error ? `<div class="callout warn">${esc(plug.error)}</div>` : ""}
      ${!plug.spots.length && !plug.busy && !plug.error ? `<div class="callout warn">${plug.connected ? "The robot reports none of this bus's motor controllers, so there is nothing to check a plug against." : "Connect to the robot first: the check reads which motor controllers it still hears."}</div>` : ""}
      <div class="row" style="gap:12px;align-items:flex-end">
        ${B.length > 1 ? `<label class="gain" data-tip="wiring.plug-bus">Bus<select id="wp-bus">${B.map((x, i) => `<option value="${i}" ${i === plug.bus ? "selected" : ""}>${esc(labelOf(x))}</option>`).join("")}</select></label>` : ""}
        <label class="gain" data-tip="wiring.plug-first">Pull the CAN plug going into<select id="wp-first" ${plug.spots.length ? "" : "disabled"}>${plug.spots.map(s =>
          `<option value="${esc(s.first)}" ${s.first === plug.first ? "selected" : ""}>${esc(s.first)} (${s.past} past it)</option>`).join("")}</select></label>
        ${plug.practice ? `<label class="row small" data-tip="wiring.plug-wrong"><input type="checkbox" id="wp-wrong" ${plug.wrong ? "checked" : ""}> Hide a mistake in the map</label>` : ""}
        <button class="btn primary" id="wp-check" data-tip="wiring.plug-check" ${plug.busy || !spot ? "disabled" : ""}>I pulled it: check</button>
        <button class="btn" id="wp-stop" data-tip="wiring.plug-stop">Close</button>
      </div>
      ${spot ? `<p class="small">That plug is on the cable coming from <b>${esc(spot.before)}</b>. With it out, the map says ${spot.past} device${spot.past === 1 ? "" : "s"} the robot reports should go silent: <b>${esc(spot.first)}</b> and everything after it.${b.orderConfirmed ? "" : " The map's order has not been checked yet: this is how to check it."}</p>` : ""}
      ${c ? `<div class="callout ${tone[c.verdict] || "info"}" id="wp-verdict" tabindex="-1"><b>${esc(c.title)}</b>${c.text ? `<br>${esc(c.text)}` : ""}
          ${["agrees", "differs"].includes(c.verdict) ? `<br><b>Now push the plug back in</b> until it clicks: every device should come back.` : ""}
          ${c.reorder && !plug.practice ? `<div class="row"><button class="btn small" id="wp-reorder" data-tip="wiring.reorder">Fix the order from this</button></div>`
            : c.reorder ? `<br><span class="small muted">Practice: on the robot, a Fix the order from this button here opens the map with that order.</span>` : ""}</div>` : ""}</div>
      ${plug.spots.length ? `<details class="small" open><summary>Each plug on this bus, as checked this visit</summary>
          <ol class="small wiggle-list">${plug.spots.map(s => `<li><span class="chip ${said(s) === "agrees" ? "good" : said(s) === "differs" ? "warn" : ""}">${said(s) || "to do"}</span> into <b>${esc(s.first)}</b>, from ${esc(s.before)}</li>`).join("")}</ol>
          ${all ? `<p><b>Every plug agrees: the order is proven.</b>${b.orderConfirmed ? "" : " Edit the map and Save, and answer Yes when it asks whether the order was checked."}</p>` : ""}</details>` : ""}`;
    const on = (id, ev, fn) => { const el = $(id, box); if (el) el[ev] = fn; };
    on("#wp-bus", "onchange", e => { plug.bus = +e.target.value; plug.first = null; plugSpots(); });
    on("#wp-first", "onchange", e => { plug.first = e.target.value; plug.check = null; paintPlug(); });
    on("#wp-wrong", "onchange", e => { plug.wrong = e.target.checked; plug.check = null; paintPlug(); });
    on("#wp-check", "onclick", plugCheck);
    on("#wp-stop", "onclick", () => { plug = null; paintPlug(); });
    on("#wp-reorder", "onclick", () => openEditor(c.reorder));
  }

  // ---------------------------------------------------------------- controls
  $("#wp-start", root).onclick = () => startPlug(false);
  $("#wp-practice", root).onclick = () => startPlug(true);
  $("#w-clear", root).onclick = async () => {
    if (!App.connected()) { App.toast("Connect to the robot first: the faults are kept on the robot.", 6000); return; }
    const r = await App.api("/api/motors/clear-sticky", {});  // needs-library: #w-clear
    App.toast(r.message || r.error || "Done.", 9000);
  };
  $("#w-edit", root).onclick = () => { if (data) openEditor(); };
  $("#wf-pulse", root).onclick = findByPulse;
  $("#wf-log", root).onclick = chooseLog;
  $("#wf-practice", root).onclick = async () => { $("#wf-logs", root).innerHTML = ""; showFound(await App.api("/api/wiring/pdhfind?practice=1"), "pulse"); };
  $("#ww-start", root).onclick = () => startWiggle(false);
  $("#ww-practice", root).onclick = () => startWiggle(true);
  $("#w-demo", root).onchange = e => { demo = e.target.value; logAt = null; refresh(); };
  // Which bus the termination check is on, and where its far end is. Built only when the buses or
  // their results change: the tab repaints every second.
  let ohmsBus = 0;
  function paintOhmsBus() {
    const box = $("#w-ohms-bus", root), B = (data && data.map && data.map.buses) || [];
    if (ohmsBus >= B.length) ohmsBus = 0;
    const key = JSON.stringify([ohmsBus, B.map(b => [b.name, b.label, b.chain[b.chain.length - 1]]), data && data.termination]);
    if (box._key === key) return;
    box._key = key;
    const b = B[ohmsBus];
    box.innerHTML = !b ? "" : `${B.length > 1 ? `<div class="seg" style="width:max-content" role="group" aria-label="Bus to check">${B.map((x, i) =>
        `<button data-ob="${i}" class="${i === ohmsBus ? "on" : ""}" aria-pressed="${i === ohmsBus}" data-tip="wiring.ohms-bus">${esc(labelOf(x))}</button>`).join("")}</div>` : ""}
      <p class="small">${B.length > 1 ? `<b>${esc(labelOf(b))}</b>: ` : ""}measure at ${esc(farEnd(b))}. ${termChip(b)}</p>`;
    $$("[data-ob]", box).forEach(x => x.onclick = () => { ohmsBus = +x.dataset.ob; $("#w-ohms-out", root).innerHTML = ""; paintOhmsBus(); });
  }

  // The load test: errors that show only on a busy bus. A clean result proves little; the meter does.
  $("#w-load", root).onclick = async () => {
    const out = $("#w-load-out", root), b = $("#w-load", root);
    if (!App.connected()) { App.refuse(b, "Connect to the robot first: the robot on, disabled is fine."); return; }
    out.innerHTML = `<p class="muted">About 13 seconds: quiet, loaded, quiet again.</p>`;
    // Decision 160: locked the app's way while it runs (never disabled), so the keyboard focus stays.
    await App.whileRunning(b, async () => {
      try {
        const doc = await App.runTest("can_load", "ALL", {});  // needs-library: #w-load
        const rep = doc.report || {};
        out.innerHTML = `<p><b>${esc(rep.summary || "")}</b></p>${(rep.findings || []).map(f => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div><div class="why">${Learn.link(f.why, 3)}</div></div>`).join("")}`;
      } catch (e) {
        out.innerHTML = `<p class="bad-ink">${esc(e.message)}</p>`;
      }
    });
  };

  $("#w-ohms-go", root).onclick = async () => {
    const b = ((data && data.map && data.map.buses) || [])[ohmsBus];
    const v = await App.api("/api/wiring/termination", { ohms: $("#w-ohms", root).value, without: $("#w-ohms2", root).value, bus: b && b.name });
    $("#w-ohms-out", root).innerHTML = `<div class="finding"><div class="head"><span class="level ${v.level}">${v.level}</span><span class="title">${esc(v.title)}</span></div><div class="why">${Learn.link(v.why, 3)}</div></div>`;
    // Recorded per bus; readings that don't add up, or none, record nothing.
    if (v.level !== "info" && v.kind !== "odd" && b) {
      await HowTo.mark("wiring", "wire_ohms:" + b.name, v.level === "ok", v.title);
      refresh();
    }
  };

  App.on("tab", async t => {
    clearInterval(timer);
    if (t !== "wiring") { if (wig && !wig.done) { stopWiggle(); wig = null; paintWiggle(); } return; }
    if (!ohmsDrawn) {
      ohmsDrawn = true;
      FrcMap.render($("#w-ohms-map", root), { view: "can", wires: "can", alt: "Where the CAN bus is terminated and where to measure it",
        focus: [{ part: "rio_can", state: "here", label: "One end: the roboRIO, 120 Ω inside" },
          { part: "pdh_can", state: "here", label: "Measure here, at the far end" },
          { part: "pdh_term", state: "here", label: "The far terminator: TERM ON, then OFF" }] });
    }
    await refresh();
    if (data && data.demos && $("#w-demo", root).options.length === 1) {
      $("#w-demo", root).innerHTML = `<option value="">Live robot</option>` +
        Object.entries(data.demos).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    }
    timer = setInterval(() => refresh(false), 1000);
  });
  window.addEventListener("resize", () => { if (data && root.classList.contains("on")) paint(); });
  // Its section opened from the rail: fit at once, not at the next repaint.
  new ResizeObserver(() => { const svg = $("#w-svg", root); if (svg._H) fitDrawing(svg, svg._H, svg._W); })
    .observe($("#w-svg", root).closest(".job-area > *"));
  return {
    /** Shows the map as it was at a moment in a match log. */
    showLog(path, t) { logAt = { path, t }; App.show("wiring"); },
    /** Decision 507: the map's editor, with the order a match log's drop needs. ``reorder``: { bus, chain }. */
    async fixOrder(reorder) {
      logAt = null; demo = "";
      $("#w-demo", root).value = "";
      App.show("wiring");
      if (editing) { App.toast("The map is being edited: save or cancel that first.", 6000); return; }
      await refresh();
      const bus = ((data && data.map.buses) || []).find(b => b.name === reorder.bus);
      const names = c => [...c].sort().join("|");
      if (!bus || names(bus.chain) !== names(reorder.chain)) { App.toast("The map has changed since these logs were read: read them again first.", 7000); return; }
      openEditor(reorder);
    },
  };
})();
