// Decision 210 (Stuart 12-04: "what my monitor resolution is, what errors, what buttons, what
// consistent workflows I am doing, so we can find UX bugs and improvements"): a local log of how the
// page is used, read afterwards by `slothtune uxreport`. It goes only to this laptop's own server
// (tools/slothtune/uxlog/<date>.jsonl, never committed); it never records typed text, only which box
// changed (and a number box's, a list's or a checkbox's value). Off: Help > UX log.
const UxLog = (() => {
  const KEY = "slothtune.uxlog";
  let on = true;
  try { on = localStorage.getItem(KEY) !== "off"; } catch (e) { /* storage blocked: on */ }
  const sid = Math.random().toString(36).slice(2, 10);   // one page load
  const t0 = performance.now();
  let buf = [], seq = 0;

  const tabNow = () => { const t = document.querySelector("main section.tab.on"); return t ? t.id.slice(4) : ""; };
  const modalNow = () => { const m = document.getElementById("modal"); if (!m || m.hidden) return ""; const h = m.querySelector("h2"); return h ? h.textContent.trim().slice(0, 60) : "dialog"; };
  const words = s => String(s || "").replace(/\s+/g, " ").trim().slice(0, 80);

  /** One event. ``e``: what happened (short), ``d``: its details (small, never typed text). */
  function log(e, d = {}) {
    if (!on) return;
    buf.push({ e, ms: Math.round(performance.now() - t0), n: seq++, tab: tabNow(), modal: modalNow() || undefined, ...d });
    if (buf.length >= 200) flush();
  }

  function flush(leaving) {
    if (!buf.length || !on) return;
    const events = buf; buf = [];
    try {
      fetch("/api/uxlog", { method: "POST", keepalive: !!leaving,
        headers: { "Content-Type": "application/json", "X-SlothTune-Token": App.token },
        body: JSON.stringify({ sid, events }) }).catch(() => {});
    } catch (e) { /* the server is restarting: these few are lost */ }
  }
  setInterval(flush, 5000);
  addEventListener("pagehide", () => { log("leave"); flush(true); });
  document.addEventListener("visibilitychange", () => log(document.hidden ? "hidden" : "visible"));

  // ---------------------------------------------------------------- the screen
  function screenInfo() {
    const mq = q => !!(window.matchMedia && matchMedia(q).matches);
    return { screen: `${screen.width}x${screen.height}`, avail: `${screen.availWidth}x${screen.availHeight}`,
      window: `${innerWidth}x${innerHeight}`, dpr: devicePixelRatio, dark: mq("(prefers-color-scheme: dark)"),
      touch: document.documentElement.dataset.input === "touch", coarse: mq("(pointer: coarse)"),
      reduced: mq("(prefers-reduced-motion: reduce)"), contrast: mq("(forced-colors: active)"),
      browser: (navigator.userAgent.match(/(Edg|Chrome|Firefox|Safari)\/[\d.]+/) || [""])[0] };
  }
  log("start", screenInfo());
  let resizeT = 0;
  addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => log("resize", { window: `${innerWidth}x${innerHeight}`, dpr: devicePixelRatio }), 600); });

  // ---------------------------------------------------------------- what was pressed
  const ACTIVE = "button, a[href], summary, select, input, textarea, label, [role=button], [role=tab], [role=radio], [tabindex]:not([tabindex='-1'])";
  function describe(el) {
    const label = el.getAttribute("aria-label") || (el.matches("input, select, textarea") ? (el.labels && el.labels[0] ? el.labels[0].textContent : el.name || el.placeholder) : el.textContent);
    const area = el.closest("section.tab > *, #modal, header.top, .bar2, nav.tabs");
    return { what: words(label), id: el.id || undefined, tip: el.dataset.tip || undefined, kind: el.tagName.toLowerCase() + (el.type ? ":" + el.type : ""),
      cls: el.classList.contains("moves") ? "moves" : el.classList.contains("primary") ? "primary" : undefined,
      area: area ? (area.id || (area.className && String(area.className).split(" ")[0]) || area.tagName.toLowerCase()) : undefined };
  }
  let last = { el: null, at: 0, n: 0 };
  document.addEventListener("click", ev => {
    const el = ev.target.closest && ev.target.closest(ACTIVE);
    if (!el) {
      // A dead click: on words or a picture that looked pressable. Where, and what it was.
      const t = ev.target;
      log("dead-click", { what: words(t.textContent).slice(0, 40), kind: t.tagName.toLowerCase(), cls: (t.className && String(t.className).split(" ")[0]) || undefined, x: ev.clientX, y: ev.clientY });
      return;
    }
    if (el.matches("input:not([type=checkbox], [type=radio]), textarea, select")) return;   // focus, not a choice: "change" says it
    const now = performance.now();
    if (last.el === el && now - last.at < 1000) last.n++; else last = { el, at: now, n: 1 };
    last.at = now;
    log("click", { ...describe(el), x: ev.clientX, y: ev.clientY, pointer: ev.pointerType || undefined });
    if (last.n === 3) log("rage-click", describe(el));
  }, true);
  document.addEventListener("change", ev => {
    const el = ev.target;
    if (!el.matches || !el.matches("input, select, textarea")) return;
    const d = describe(el);
    d.key = el.dataset.key || undefined;
    // Only a value that can't be words someone typed: a number, a list's choice, a box ticked.
    if (el.type === "number" || el.type === "range") d.value = el.value === "" ? null : +el.value;
    else if (el.tagName === "SELECT") d.value = words(el.options[el.selectedIndex] ? el.options[el.selectedIndex].text : "");
    else if (el.type === "checkbox" || el.type === "radio") d.value = el.checked;
    log("change", d);
  }, true);
  // Keys that do something on their own; never letters typed into a box.
  document.addEventListener("keydown", ev => {
    const k = ev.key;
    if (k === "Escape" || (k === "Enter" && (ev.ctrlKey || ev.metaKey)) || ((k === "[" || k === "]") && !ev.target.matches("input, textarea"))) {
      log("key", { key: (ev.ctrlKey ? "Ctrl+" : "") + k, in: ev.target.id || ev.target.tagName.toLowerCase() });
    }
    // The space bar while connected: the Driver Station takes it as its e-stop (decision 202).
    if (k === " " && App.connected && App.connected()) log("space", { in: ev.target.id || ev.target.tagName.toLowerCase() });
  }, true);

  // ---------------------------------------------------------------- scrolling a panel
  // A panel that had to scroll (the page itself never should): which, and how far down it went.
  const scrolled = new Map();
  document.addEventListener("scroll", ev => {
    const el = ev.target === document ? document.scrollingElement : ev.target;
    if (!el || !el.scrollHeight) return;
    const name = el === document.scrollingElement ? "page" : (el.id || (el.className && String(el.className).split(" ").slice(0, 2).join(".")) || el.tagName.toLowerCase());
    const pct = Math.round(100 * (el.scrollTop + el.clientHeight) / el.scrollHeight);
    const s = scrolled.get(name);
    if (!s || pct > s.pct + 20) {
      scrolled.set(name, { pct });
      log("scroll", { el: name, pct, height: el.scrollHeight, view: el.clientHeight });
    }
  }, true);

  // ---------------------------------------------------------------- what the page said back
  function wrap(name, before) {
    const orig = App[name];
    if (typeof orig !== "function") return;
    App[name] = function (...a) { try { before.apply(this, a); } catch (e) { /* never break the page */ } return orig.apply(this, a); };
  }
  wrap("toast", msg => log("toast", { msg: words(msg) }));
  wrap("refuse", (el, msg) => log("refused", { msg: words(msg), ...(el && el.closest ? describe(el) : {}) }));
  wrap("modal", html => { const m = /<h2[^>]*>(.*?)<\/h2>/s.exec(html || ""); log("dialog", { title: words(m ? m[1].replace(/<[^>]+>/g, "") : "") }); });
  wrap("closeModal", () => { if (modalNow()) log("dialog-close", { title: modalNow() }); });
  wrap("show", (tab, picked) => log("screen", { to: tab, from: tabNow(), via: picked && picked.textContent ? words(picked.textContent) : undefined }));
  // Every answer: a refusal or failure, and a slow one (a person waits).
  const appApi = App.api;
  App.api = async function (path, body) {
    const at = performance.now();
    const quiet = path === "/api/state" || path === "/api/live" || path === "/api/uxlog";
    try {
      const r = await appApi.call(this, path, body);
      const took = Math.round(performance.now() - at);
      if (r && r.ok === false) log("api-refused", { path, code: r.code, msg: words(r.error || r.message), took });
      else if (!quiet && took > 2000) log("api-slow", { path, took });
      return r;
    } catch (e) {
      log("api-error", { path, msg: words(e && e.message) });
      throw e;
    }
  };
  App.on("run", doc => log("run", { test: doc && doc.test, outcome: doc && doc.outcome, env: doc && doc.env, score: doc && doc.report ? doc.report.score : undefined }));
  // Chrome's "ResizeObserver loop completed" is a notice about layout timing, not a fault: left out.
  addEventListener("error", ev => /ResizeObserver loop/.test(ev.message || "") || log("js-error", { msg: words(ev.message), at: `${(ev.filename || "").split("/").pop()}:${ev.lineno}` }));
  addEventListener("unhandledrejection", ev => log("js-error", { msg: words(ev.reason && (ev.reason.message || ev.reason)) }));
// Decision 241: the page itself frozen for over half a second (a long task): the deadman's 100 ms
// heartbeat stops while it is, and the robot lets go after 0.5 s.
try {
  new PerformanceObserver(list => list.getEntries().forEach(en => {
    if (en.duration > 500) log("page-frozen", { ms: Math.round(en.duration) });
  })).observe({ type: "longtask", buffered: false });
} catch (e) { /* a browser without long tasks: nothing to watch */ }

  // The robot's own state changes, once each: what the person was looking at when it changed.
  let lastMode = "";
  setInterval(() => {
    const m = ((App.live || {}).live || {}).mode || "";
    if (m && m !== lastMode) { log("robot-mode", { mode: m, was: lastMode || undefined }); lastMode = m; }
  }, 1000);

  // Help > UX log: says whether it records, and turns it off or on (remembered on this laptop).
  const sw = document.getElementById("uxlog-t");
  const paintSw = () => { if (sw) sw.textContent = `UX log: ${on ? "on" : "off"}`; };
  paintSw();
  if (sw) sw.addEventListener("click", () => {
    if (on) { log("uxlog-off"); flush(); }
    api.set(!on);
    paintSw();
    App.toast(on ? "UX log on: how the page is used is kept on this laptop (uxlog folder), never typed text."
      : "UX log off: nothing more is kept.");
  });

  const api = {
    on: () => on,
    set(v) {
      on = !!v;
      try { localStorage.setItem(KEY, on ? "on" : "off"); } catch (e) { /* storage blocked */ }
      if (on) log("start", screenInfo());
    },
    log,
  };
  return api;
})();
