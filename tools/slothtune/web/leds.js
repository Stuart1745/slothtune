// LED controllers on the Live tab (decisions 134-136): each LED device the robot code registered,
// drawn like the real thing, with what the code asks it to show, and "Try a pattern" for a few
// seconds before the robot hands it back to the team's code.
//
// A Blinkin (REV-11-1105) is named from REV's pattern table (leds.py) and drawn from its colors,
// moving the way the pattern moves; it can't report what it shows, so this is what the code asked
// for. A strip (WPILib AddressableLED, or a Lumyn ConnectorX through its adapter) is drawn from its
// buffer's colors, LED by LED. A REV PDH's switchable channel is on or off; a Limelight's LEDs are a
// mode. What a device says back about itself (a PDH's switch, a camera answering, a ConnectorX
// connected) is a line of its own, apart from what the code asks for. Another kind shows its value
// as text.
"use strict";

const Leds = (() => {
  let patterns = null;   // /api/leds/patterns, fetched the first time the try dialog opens
  const MOTIONS = ["wave", "twinkle", "shot", "scan", "pulse", "flicker", "chase", "breath", "strobe"];

  /** A Blinkin pattern as a strip: its colors as a gradient, moving like the pattern (style.css). */
  function blinkinStrip(p) {
    if (!p) return `<div class="led-strip led-unset" role="img" aria-label="No pattern set yet"></div>`;
    const c = p.colors.length > 1 ? `linear-gradient(to right, ${p.colors.concat(p.colors[0]).join(", ")})` : p.colors[0];
    const m = MOTIONS.includes(p.motion) ? p.motion : "still";
    return `<div class="led-strip ${m}" style="--g:${c}" role="img" aria-label="${esc(p.name)}"></div>`;
  }

  /** A strip's LEDs, each its own color. */
  function cells(colors) {
    if (!colors.length) return `<div class="led-strip led-unset" role="img" aria-label="No colors yet"></div>`;
    return `<div class="led-cells" style="--n:${colors.length}" role="img" aria-label="${colors.length} LEDs">`
      + colors.map(c => `<i style="background:${c}"></i>`).join("") + `</div>`;
  }

  const patternWords = p => !p ? "Not set yet" : `${p.number}. ${p.name}${p.between ? " (between two patterns: the nearest)" : ""}`;

  /** What one side (the code's, or what is sent now) looks like: the drawing and its words. */
  function look(d, side) {
    const s = d[side] || {};
    const style = d.style || (d.kind === "BLINKIN" ? "blinkin" : d.kind === "STRIP" ? "strip" : "text");
    if (style === "blinkin") {
      return { draw: blinkinStrip(s.pattern), words: patternWords(s.pattern), value: s.text ? `SPARK ${s.text}` : "" };
    }
    if (style === "strip") {
      const lit = (s.colors || []).filter(c => c !== "#000000").length;
      return { draw: cells(s.colors || []), words: `${lit} of ${(s.colors || []).length} lit`, value: "" };
    }
    if (style === "switch") {
      // "unread": WPILib's simulator doesn't model the PDH's switch, so it can't say on or off.
      if (s.text === "unread") return { draw: "", words: "Not read in the simulator", value: "" };
      const on = s.text === "on";
      return { draw: `<div class="led-strip ${on ? "led-on" : "led-off"}" role="img" aria-label="${on ? "On" : "Off"}"></div>`,
        words: s.text ? (on ? "On" : "Off") : "Not read yet", value: "" };
    }
    if (style === "camera") {
      return { draw: "", words: s.words || "Not set by the code (its pipeline's own setting)", value: s.text ? `ledMode ${s.text}` : "" };
    }
    return { draw: "", words: s.text || "–", value: "" };
  }

  /** What the device says back about itself, apart from what the code asks for: "" when it can't. */
  function reportLine(d) {
    const r = d.reported;
    if (!r) return "";
    return `<span class="${r.ok ? "" : "bad-ink"}">${r.ok ? "✓" : "⚠"} It reports: ${esc(r.text)}</span>`;
  }

  const kindLabel = d => d.label || (d.kind === "BLINKIN" ? "Blinkin" : d.kind === "STRIP" ? "LED strip" : d.kind);
  const key = list => list.map(d => `${d.name}|${d.kind}|${d.info}`).join(";");

  /** The Live tab's LEDs panel: hidden when the code registered none. */
  function paintLive(panel, list) {
    list = list || [];
    setHidden(panel, !list.length);
    if (!list.length) { panel._key = null; return; }
    const box = $("#live-leds", panel);
    const k = key(list);
    if (panel._key !== k) {
      panel._key = k;
      box.innerHTML = list.map((d, i) => `<div class="led-dev" data-led="${i}">
          <div class="row led-head"><b>${esc(d.name)}</b><span class="small muted">${Learn.link(kindLabel(d), 1)} · ${esc(d.info)}</span>
            <span class="chip warn" data-led-left hidden data-tip="live.leds-trying"></span>
            <span class="led-btns"><button class="btn small" data-led-back hidden data-needs-library data-tip="live.leds-back">Hand back</button>
            <button class="btn small" data-led-try data-needs-library data-tip="live.leds-try">Try a pattern…</button></span></div>
          <div data-led-draw></div>
          <div class="small led-words"><span data-led-words></span> <span class="muted mono" data-led-value></span></div>
          <div class="small" data-led-report data-tip="live.leds-reported" hidden></div>
          <div class="small muted" data-led-code hidden></div></div>`).join("");
      $$("[data-led-try]", box).forEach(b => b.onclick = () => openTry(list[+b.closest("[data-led]").dataset.led].name));
      $$("[data-led-back]", box).forEach(b => b.onclick = () => handBack(list[+b.closest("[data-led]").dataset.led].name));
      paintLive._list = list;
    }
    paintLive._list = list;
    list.forEach((d, i) => {
      const row = $(`[data-led="${i}"]`, box);
      const trying = d.try_left > 0;
      const now = look(d, trying ? "shown" : "code");
      const draw = $("[data-led-draw]", row);
      if (draw._h !== now.draw) { draw._h = now.draw; draw.innerHTML = now.draw; }
      // Live repaints this at the poll rate: write only what changed (a screen at rest writes nothing).
      const put = (el, t) => { if (el.textContent !== t) el.textContent = t; };
      put($("[data-led-words]", row), (trying ? "Trying: " : "") + now.words);
      put($("[data-led-value]", row), now.value == null ? "" : String(now.value));
      const rep = $("[data-led-report]", row), line = reportLine(d);
      setHidden(rep, !line);
      if (rep._h !== line) { rep._h = line; rep.innerHTML = line; }
      const left = $("[data-led-left]", row);
      setHidden(left, !trying);
      put(left, trying ? `${Math.ceil(d.try_left)} s left` : "");
      setHidden($("[data-led-back]", row), !trying);
      const code = $("[data-led-code]", row);
      setHidden(code, !trying);
      put(code, trying ? `The code asks for: ${look(d, "code").words}` : "");
    });
  }

  async function handBack(name) {
    const r = await App.api("/api/leds/try", { name, pattern: "" });  // needs-library: [data-led-back]
    App.toast(r.message || r.error || "No answer.", 5000);
  }

  function current(name) {
    return ((App.live && App.live.leds) || paintLive._list || []).find(d => d.name === name);
  }

  async function openTry(name) {
    const d = current(name);
    if (!d) return;
    if (!patterns) {
      const r = await App.api("/api/leds/patterns");
      if (!r.ok) { App.toast(r.error || "The tool couldn't list the patterns.", 5000); return; }
      patterns = r;
    }
    let pick;
    const style = d.style || (d.kind === "BLINKIN" ? "blinkin" : d.kind === "STRIP" ? "strip" : "text");
    const radios = (list, note) => `<fieldset class="led-choices" data-tip="live.leds-pattern"><legend class="small">Show</legend>
          ${list.map((p, i) => `<label class="small"><input type="radio" name="led-pat" value="${esc(p.pattern)}"${i ? "" : " checked"}> ${esc(p.label)}</label>`).join("")}
        </fieldset><p class="small muted">${note}</p>`;
    if (style === "switch") {
      pick = radios(patterns.switch || [], "The PDH's switchable channel gives 12 V, up to 15 A, to whatever is wired to it, and the PDH says back whether it is on. It takes about ten changes a second at most, so the try sets it once, and once again when it hands back.");
    } else if (style === "camera") {
      pick = radios(patterns.camera || [], "The camera can't say what its LEDs show: watch them. The Limelight 3G, 3A and 4 have no illumination LEDs at all, so nothing changes on those.");
    } else if (style === "blinkin") {
      const groups = [];
      patterns.blinkin.forEach(p => {
        let g = groups.find(x => x.type === p.type);
        if (!g) groups.push(g = { type: p.type, list: [] });
        g.list.push(p);
      });
      const cur = ((d.code || {}).pattern || {}).value;
      pick = `<label class="small" data-tip="live.leds-pattern">Pattern
          <select id="led-pat">${groups.map(g => `<optgroup label="${esc(g.type)}">${g.list.map(p =>
            `<option value="${p.value}"${p.value === cur ? " selected" : ""}>${p.number}. ${esc(p.name)} (${p.value})</option>`).join("")}</optgroup>`).join("")}</select></label>
        <div id="led-preview"></div>
        <p class="small muted">Colors are drawn from REV's pattern names; Color 1 and Color 2 as the factory set them (sky blue and gold). Turning the Blinkin's knobs changes those, and its speed and brightness.</p>
        <p class="small">On a real robot the roboRIO keeps its PWM outputs off while the robot is disabled, so a Blinkin shows its own no-signal pattern until the robot is enabled.</p>`;
    } else if (style === "strip") {
      pick = `<fieldset class="led-choices" data-tip="live.leds-pattern"><legend class="small">Show</legend>
          ${patterns.strip.map((p, i) => `<label class="small"><input type="radio" name="led-pat" value="${esc(p.pattern)}"${i ? "" : " checked"}>
            ${p.pattern.startsWith("#") ? `<i class="led-swatch" style="background:${p.pattern}"></i>` : ""}${esc(p.label)}</label>`).join("")}
          <label class="small"><input type="radio" name="led-pat" value="custom"> Another color <input type="color" id="led-color" value="#800080" data-tip="live.leds-color"></label>
        </fieldset>
        <p class="small muted">An addressable strip runs while the robot is disabled too. A bright color on a long strip draws a lot of current: these are at half brightness.</p>
        ${d.kind === "CONNECTORX" ? `<p class="small muted">A ConnectorX shows it only while it is connected: the panel says whether it is.</p>` : ""}`;
    } else {
      App.toast(`The tool can't try patterns on a ${d.kind} yet.`, 5000);
      return;
    }
    App.modal(`<h2>Try a pattern on ${esc(d.name)}</h2>
      <p class="small">The robot shows it for the time you pick, then goes back to what the team's code asks for. It moves nothing, so it needs no deadman; it is refused during a match.</p>
      ${pick}
      <label class="small" data-tip="live.leds-seconds">For <input type="number" id="led-s" min="1" max="${patterns.max_s}" step="1" value="${patterns.default_s}" style="width:4em"> s</label>
      <div class="row" style="justify-content:flex-end">
        <button class="btn" id="led-cancel" data-tip="live.leds-cancel">Cancel</button>
        <button class="btn primary" id="led-go" data-needs-library data-tip="live.leds-go" autofocus>Try it</button></div>`, root => {
      const sel = $("#led-pat", root);
      const preview = () => {
        if (!sel) return;
        const p = patterns.blinkin.find(x => x.value === sel.value);
        $("#led-preview", root).innerHTML = blinkinStrip(p);
      };
      if (sel) { sel.onchange = preview; preview(); }
      const color = $("#led-color", root);
      if (color) color.oninput = () => { $('input[name="led-pat"][value="custom"]', root).checked = true; };
      $("#led-cancel", root).onclick = () => App.closeModal();
      $("#led-go", root).onclick = async () => {
        let pattern = sel ? sel.value : ($('input[name="led-pat"]:checked', root) || {}).value;
        if (pattern === "custom") pattern = color.value;
        const seconds = Math.max(1, Math.min(patterns.max_s, +$("#led-s", root).value || patterns.default_s));
        App.closeModal();
        const r = await App.api("/api/leds/try", { name: d.name, pattern, seconds });  // needs-library: #led-go
        App.toast(r.message || r.error || "No answer.", r.ok ? 5000 : 8000);
      };
    });
  }

  return { paintLive, blinkinStrip, cells, look, openTry };
})();
