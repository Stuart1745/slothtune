// Which hand is on the laptop (touchscreen support, 11-28). The team's laptop has a touch screen AND a
// trackpad (often a mouse too): its primary pointer is fine, so (pointer: coarse), which only a phone
// matches, never applied there. The page goes by the LAST input instead: a finger puts it in touch
// mode (<html data-input="touch">: 44 px targets, press and hold for a control's card), and a mouse,
// trackpad or pen that moves puts it back in mouse mode (the dense layout and hover cards).
//
// The switch waits for the gesture to end: a finger that pressed a small button presses THAT button,
// and only then does the page grow (switching on pointerdown moved the controls under the finger
// before the browser decided what the tap hit). A mouse switches as soon as it travels, before it
// can click anything.
//
// Three guards for a hand in a noisy shop (on any touch, whatever the mode):
//   - Press and hold asks what a control is (a "slothtune:press" event that learn.js and the drawings
//     answer with the control's card or Explain's label) and never presses it: the click after a hold
//     is dropped. Hold to run, fields and graphs keep their own press.
//   - A tap that drifted (a flick or a scroll that started on a button) presses nothing that moves a
//     motor or writes to the robot.
//   - A motor button that arrived under a finger mid-tap (a repaint) is not pressed by it.
"use strict";

const Touch = (() => {
  const root = document.documentElement;
  const KEY = "slothtune.input";
  const mq = q => !!(window.matchMedia && matchMedia(q).matches);
  const now = () => performance.now();
  // Remembered per viewer, so the next visit opens in the mode last used; a laptop with a touch screen
  // and nothing remembered starts in touch mode (the first trackpad move makes it dense, before any
  // click). A phone's primary pointer is a finger: touch.
  let mode = null;
  try { mode = localStorage.getItem(KEY); } catch (e) { /* storage blocked */ }
  if (mq("(pointer: coarse)")) mode = "touch";
  else if (mode !== "touch" && mode !== "mouse") mode = mq("(any-pointer: coarse)") ? "touch" : "mouse";
  root.dataset.input = mode;

  function set(m) {
    if (m === mode) return;
    mode = m;
    root.dataset.input = m;
    try { localStorage.setItem(KEY, m); } catch (e) { /* storage blocked */ }
    // Layouts that measure themselves (the header's chips, the drawings) measure again.
    window.dispatchEvent(new CustomEvent("slothtune:input", { detail: m }));
    requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
  }

  // ---------------------------------------------------------------- the mode
  const PRESS_MS = 550;    // a hold this long asks what the control is
  const SLOP = 10;         // px a finger may wander and still be holding still
  const DRIFT = 12;        // px of travel that make a tap a flick, for the controls that matter
  // A hand on the mouse or trackpad moves it this far within this long; a palm resting on the trackpad
  // jitters a few px now and then, which must not shrink the targets under the next tap.
  const MOUSE_TRAVEL = 16, MOUSE_WINDOW = 150;
  // Moves a motor, or writes to the robot: a flick or a stray finger must never press one of these.
  const DANGER = ".btn.moves, [data-needs-library], .moves";
  // Their own press: Hold to run is held, ABORT acts at once (app.js) and a held ABORT is still an
  // ABORT, a field selects, a graph scrubs, a select opens its list.
  const OWN_PRESS = "#hold, .hold, .abort, input, textarea, select, canvas, [contenteditable], .learn-drawer";
  let pending = null, settleTimer = null;
  let lastTouch = -1e9, mouseTravel = 0, travelAt = -1e9, mx = null, my = null;
  let g = null, last = null, pressTimer = null;

  const settle = () => {
    clearTimeout(settleTimer); settleTimer = null;
    if (pending) { const m = pending; pending = null; set(m); }
  };
  const settleSoon = ms => { clearTimeout(settleTimer); settleTimer = setTimeout(settle, ms); };

  function cancelPress() { clearTimeout(pressTimer); pressTimer = null; }

  document.addEventListener("pointerdown", e => {
    if (e.pointerType === "touch") {
      lastTouch = now();
      mouseTravel = 0;
      if (mode !== "touch") pending = "touch";
      if (!e.isPrimary) { cancelPress(); if (g) g.multi = true; return; }
      cancelPress();
      g = { x: e.clientX, y: e.clientY, id: e.pointerId, target: e.target, far: 0, long: false, multi: false };
      const t = e.target;
      if (t && t.closest && !t.closest(OWN_PRESS)) {
        const mine = g;
        pressTimer = setTimeout(() => {
          pressTimer = null;
          if (g !== mine || !t.isConnected) return;
          const ev = new CustomEvent("slothtune:press", { bubbles: true, cancelable: true, detail: { x: mine.x, y: mine.y } });
          t.dispatchEvent(ev);
          // Something answered (a card, Explain's label): the click after the hold is dropped. A hold
          // that showed nothing is an ordinary, slow press.
          mine.long = !!ev.defaultPrevented;
        }, PRESS_MS);
      }
    } else if (e.pointerType === "mouse" || e.pointerType === "pen") {
      // A click with no move first (a mouse nudged into place by a hand that then clicked).
      if (mode !== "mouse") pending = "mouse";
    }
  }, true);

  document.addEventListener("pointermove", e => {
    if (e.pointerType === "touch") {
      if (!g || e.pointerId !== g.id) return;
      g.far = Math.max(g.far, Math.hypot(e.clientX - g.x, e.clientY - g.y));
      if (g.far > SLOP) cancelPress();
      return;
    }
    if (e.pointerType !== "mouse" && e.pointerType !== "pen") return;
    if (now() - travelAt > MOUSE_WINDOW) { mouseTravel = 0; travelAt = now(); }
    if (mx != null) mouseTravel += Math.abs(e.clientX - mx) + Math.abs(e.clientY - my);
    mx = e.clientX; my = e.clientY;
    // Not while a test runs or counts down: ABORT and Hold to run keep their size under the finger.
    const busy = !!document.querySelector && !!document.querySelector("#banner:not([hidden])");
    if (mode !== "mouse" && !busy && mouseTravel >= MOUSE_TRAVEL && now() - lastTouch > 600) {
      if (e.buttons) pending = "mouse";   // mid-drag: once it lets go
      else { pending = null; set("mouse"); }
    }
  }, true);

  const ended = e => {
    if (e.pointerType === "touch") {
      lastTouch = now();
      cancelPress();
      if (g && e.pointerId === g.id) { last = g; g = null; }
    }
    // The click, if any, comes after this: switch once it has been handled.
    if (pending) settleSoon(e.type === "pointercancel" ? 0 : 500);
  };
  document.addEventListener("pointerup", ended, true);
  document.addEventListener("pointercancel", ended, true);

  const fromTouchClick = e => e.pointerType === "touch"
    || (e.pointerType == null && e.detail > 0 && now() - lastTouch < 800);
  // On the window, capturing: before any page handler (app.js's read-only guard included).
  window.addEventListener("click", e => {
    if (!fromTouchClick(e) || !last) return;
    const t = e.target, danger = t.closest && t.closest(DANGER);
    const why = last.long && !(t.closest && t.closest(OWN_PRESS)) ? "held"
      : danger && (last.far > DRIFT || last.multi) ? "drifted"
      : danger && !(last.target && danger.contains(last.target)) ? "moved" : null;
    if (why) {
      e.preventDefault();
      e.stopImmediatePropagation();
      root.dataset.touchDropped = why;   // for the tests and for anyone reading the page in DevTools
      // Said, so nobody just taps harder (the toast is the page's live region).
      if (why !== "held" && typeof App !== "undefined" && App.toast) App.toast("Not pressed: the finger slid or the button moved. Tap it again, holding still.", 4000);
    }
    last = null;
  }, true);
  window.addEventListener("click", () => { if (pending) setTimeout(settle, 0); });

  // A hold on a control on Windows ends in a right-click menu over it: not over a control.
  document.addEventListener("contextmenu", e => {
    if (now() - lastTouch > 1500) return;
    const t = e.target;
    if (t.closest && t.closest("input, textarea, [contenteditable]")) return;
    e.preventDefault();
  });

  // Number fields bring up the touch keyboard's number pad: inputmode, from what the field takes. A
  // field that may be negative (no min, or a min below 0) keeps the full keyboard, which has the minus
  // sign; a gain is never negative. Every field draws its own markup, so this marks them as they appear.
  function markFields(scope) {
    const els = scope.matches && scope.matches("input[type=number]") ? [scope] : scope.querySelectorAll ? scope.querySelectorAll("input[type=number]:not([inputmode])") : [];
    for (const el of els) {
      if (el.hasAttribute("inputmode")) continue;
      const step = el.getAttribute("step"), min = el.getAttribute("min");
      const whole = step != null && step !== "any" && Number.isInteger(+step);
      const positive = (min != null && +min >= 0) || el.matches("[data-key], [data-g], .gain input");
      if (!positive) continue;
      el.setAttribute("inputmode", whole ? "numeric" : "decimal");
      if (!el.hasAttribute("enterkeyhint")) el.setAttribute("enterkeyhint", "done");
    }
  }
  const watch = () => {
    markFields(document);
    new MutationObserver(list => {
      for (const r of list) for (const n of r.addedNodes) if (n.nodeType === 1) markFields(n);
    }).observe(document.body, { childList: true, subtree: true });
  };
  if (document.body) watch(); else document.addEventListener("DOMContentLoaded", watch);

  return {
    /** Whether the page is in touch mode (a finger was the last thing used). */
    on: () => mode === "touch",
    /** Whether a mouse event is a finger's (the compatibility mouseover, mousedown after a tap). */
    // Chrome marks a tap's own mouse events; the mouseover/mouseout it makes when the page changes under
    // a resting finger (a card opening there) are not marked, so anything within 800 ms of a touch counts.
    fromTouch: e => !!e && ((e.sourceCapabilities && e.sourceCapabilities.firesTouchEvents) || now() - lastTouch < 800),
    /** A finger touched the screen in the last ``ms``. */
    recent: (ms = 800) => now() - lastTouch < ms,
    set,
    markFields,
    DANGER,
  };
})();
