// Learn tab (Stuart 12-10: "a tab called learn that has all the tooltip lessons in a
// lesson/studyguide/text book style format"). Every lesson the dotted words open, read as a book:
// chapters in teaching order (Learn.UNITS: the hardware first, then control, feedforward before
// feedback), each lesson a page with Previous and Next that run on across chapters, a chapter's own
// page that lists what it covers, a study guide of every key idea on one page, and a search. The
// pages are the lessons' own words and drawings (Learn.article): one text, two ways to read it. A
// word underlined inside a page turns to its page here, rather than opening the side drawer.
"use strict";

const Book = (() => {
  const root = $("#tab-learn");
  const READ_KEY = "slothtune.book.read", AT_KEY = "slothtune.book.at";
  let at = null;          // "" (the cover), "guide" (the study guide), "unit:<id>", or a lesson key
  let query = "";

  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage blocked */ } },
  };
  const readSet = () => new Set(store.get(READ_KEY, []));
  function markRead(key) {
    const s = readSet();
    if (s.has(key)) return;
    s.add(key);
    store.set(READ_KEY, [...s]);
  }

  const units = () => Learn.UNITS.map((u, i) => ({ ...u, n: i + 1, name: u.title.replace(/^\d+\.\s*/, ""),
    lessons: u.lessons.filter(k => Learn.L[k]) }));
  const order = () => units().flatMap(u => u.lessons);
  // The appendix (the Texas standards, teks.js) is for looking things up: it has no chapter number and is not
  // counted as reading.
  const toRead = () => units().filter(u => !u.appendix).flatMap(u => u.lessons);
  const label = u => u.appendix ? "Appendix" : `Chapter ${u.n}`;
  const named = u => u.appendix ? u.name : `${label(u)}: ${u.name}`;
  const unitOf = key => units().find(u => u.lessons.includes(key));
  const plain = html => String(html || "").replace(/<[^>]+>/g, " ").replace(/&[a-z]+;/g, " ");
  const textOf = k => { const l = Learn.L[k]; return `${l.title} ${l.short} ${plain((l.body || []).join(" "))}`.toLowerCase(); };
  const locked = u => u.locked && !Learn.secondOrderReady();

  // ------------------------------------------------------------------ the contents rail
  function contents() {
    const read = readSet(), all = toRead();
    const done = all.filter(k => read.has(k)).length;
    const q = query.trim().toLowerCase();
    const hits = q ? order().filter(k => textOf(k).includes(q)) : null;
    const row = k => `<li><button class="rail-item${k === at ? " on" : ""}${read.has(k) ? " done" : ""}" data-book="${k}"${k === at ? ` aria-current="page"` : ""}>
        <span class="n" aria-hidden="true">${read.has(k) ? "✓" : ""}</span>
        <span>${esc(Learn.L[k].title)}${read.has(k) ? `<span class="sr-only"> (read)</span>` : ""}</span></button></li>`;
    const list = hits ? (hits.length ? `<h3 class="rail-group">${hits.length} page${hits.length === 1 ? "" : "s"} mention "${esc(query.trim())}"</h3><ol class="rail">${hits.map(row).join("")}</ol>`
      : `<p class="small muted">No page mentions "${esc(query.trim())}".</p>`)
      : units().map(u => {
        const mine = u.lessons.filter(k => read.has(k)).length;
        const open = at === "unit:" + u.id || u.lessons.includes(at);
        return `<details class="bk-unit"${open ? " open" : ""}><summary><span class="bk-unit-name">${u.appendix ? "" : `${u.n}. `}${esc(u.name)}</span>
            ${u.appendix ? "" : `<span class="rail-count">${mine} of ${u.lessons.length}</span>`}</summary>
          <button class="btn small bk-chapter" data-book="unit:${u.id}" data-tip="book.chapter">${label(u)} overview</button>
          <ol class="rail">${u.lessons.map(row).join("")}</ol></details>`;
      }).join("");
    return `<nav class="panel rail-panel bk-rail" aria-label="Learn: contents">
        <div class="rail-head"><h2 data-tip="tab.learn">Learn</h2><span class="rail-count">${done} of ${all.length} read</span></div>
        <div class="bk-bar" role="progressbar" aria-label="Pages read" aria-valuemin="0" aria-valuemax="${all.length}" aria-valuenow="${done}">
          <span style="width:${all.length ? Math.round(100 * done / all.length) : 0}%"></span></div>
        <label class="bk-search" data-tip="book.search"><span class="sr-only">Search the lessons</span>
          <input id="bk-q" type="search" placeholder="Search: kP, CAN, brownout..." value="${esc(query)}" autocomplete="off"></label>
        <div class="row"><button class="btn small${at === "" ? " on" : ""}" data-book="" data-tip="book.cover">How to use this</button>
          <button class="btn small${at === "guide" ? " on" : ""}" data-book="guide" data-tip="book.guide">Study guide</button></div>
        ${list}</nav>`;
  }

  // ------------------------------------------------------------------ the pages
  function cover() {
    const read = readSet(), all = toRead();
    const next = all.find(k => !read.has(k));
    const last = store.get(AT_KEY, null);
    const resume = last && Learn.L[last] ? last : next;
    return `<h2 tabindex="-1">Sloth Tune's textbook</h2>
      <p class="learn-short">Everything the dotted words in Sloth Tune explain, in one place, in the order to learn it.</p>
      <p>The book starts with the hardware: motors, sensors, power and CAN, the network and the joysticks. Then it covers
        running tests safely, swerve, calibrating and the mechanisms. After that comes control, the way WPILib teaches it:
        what a control loop is, feedforward first, then feedback, how to read a step response, and how Sloth Tune's
        tuners pick gains.</p>
      <div class="bk-how">
        <div class="callout"><b>Read a chapter.</b> Each chapter opens with what it covers. Every page ends with
          <b>Next</b>, which runs on into the following chapter.</div>
        <div class="callout"><b>Study for a test.</b> The <b>Study guide</b> puts every page's key idea on one page,
          chapter by chapter. Cover the right column and say it yourself.</div>
        <div class="callout"><b>Look one thing up.</b> Search finds every page that mentions a word. An underlined
          word inside a page turns to its own page.</div>
        <div class="callout"><b>Check the standards.</b> The <button class="link-btn" data-book="teks_gaps">appendix</button> lists every
          Texas standard for each class, the lessons that introduce and teach it, and what is missing.</div>
      </div>
      <p class="small muted">A page you have opened is ticked on this laptop. Chapter ${(units().find(u => u.locked) || units().slice(-1)[0]).n} (motion profiles) is for after
        steering and drive pass their first-order goals in the Checklist, but you can read ahead.</p>
      <div class="row">${resume ? `<button class="btn primary" data-book="${resume}" data-tip="book.continue">${last && Learn.L[last] ? "Continue" : "Start"}: ${esc(Learn.L[resume].title)} →</button>` : ""}
        <button class="btn" data-book="unit:${units()[0].id}">Chapter 1 overview</button></div>`;
  }

  function chapter(u) {
    const read = readSet();
    const first = u.lessons.find(k => !read.has(k)) || u.lessons[0];
    return `<div class="muted small">${u.appendix ? "Appendix" : `Chapter ${u.n} of ${units().filter(x => !x.appendix).length}`}</div>
      <h2 tabindex="-1">${esc(u.name)}</h2>
      ${locked(u) ? `<div class="callout info">This chapter is for after steering and drive pass their first-order goals in the Checklist. You can still read ahead.</div>` : ""}
      <p class="small muted">In this ${u.appendix ? "appendix" : "chapter"}: ${u.lessons.length} pages. Each line is the page's key idea.</p>
      <ol class="bk-toc">${u.lessons.map(k => `<li><button class="link-btn" data-book="${k}">${esc(Learn.L[k].title)}</button>
        ${read.has(k) ? `<span class="chip good">read</span>` : ""}<div class="small">${esc(Learn.L[k].short)}</div></li>`).join("")}</ol>
      <div class="row"><button class="btn primary" data-book="${first}">${read.has(first) ? "Start" : u.lessons.some(k => read.has(k)) ? "Go on" : "Start"}: ${esc(Learn.L[first].title)} →</button></div>`;
  }

  function lesson(key) {
    const all = order(), i = all.indexOf(key), u = unitOf(key);
    const prev = all[i - 1], next = all[i + 1];
    const nu = next && unitOf(next);
    return `<div class="muted small"><button class="link-btn" data-book="unit:${u.id}">${esc(named(u))}</button>
        · page ${u.lessons.indexOf(key) + 1} of ${u.lessons.length}</div>
      <article class="bk-article">${Learn.article(key)}</article>
      <div class="row spread bk-turn">
        ${prev ? `<button class="btn" data-book="${prev}" data-tip="book.prev">← ${esc(Learn.L[prev].title)}</button>` : "<span></span>"}
        ${next ? `<button class="btn primary" data-book="${next}" data-tip="book.next">${nu && nu !== u ? `${label(nu)}: ` : "Next: "}${esc(Learn.L[next].title)} →</button>`
          : `<button class="btn" data-book="guide">The end. The study guide →</button>`}</div>`;
  }

  function guide() {
    return `<h2 tabindex="-1">Study guide</h2>
      <p class="small muted">Every page's key idea, chapter by chapter. Cover the right column and say it in your own
        words, then check. A title opens its page.</p>
      ${units().filter(u => !u.appendix).map(u => `<section class="bk-guide-unit"><h3>${esc(named(u))}</h3>
        <dl class="bk-guide">${u.lessons.map(k => `<dt><button class="link-btn" data-book="${k}">${esc(Learn.L[k].title)}</button></dt>
          <dd>${esc(Learn.L[k].short)}</dd>`).join("")}</dl></section>`).join("")}`;
  }

  function page() {
    if (at === "guide") return guide();
    if (at && at.startsWith("unit:")) {
      const u = units().find(x => "unit:" + x.id === at);
      if (u) return chapter(u);
    }
    if (at && Learn.L[at] && unitOf(at)) return lesson(at);
    return cover();
  }

  // ------------------------------------------------------------------ drawing and moving
  function paint(focus) {
    if (!root) return;
    const rail = root.querySelector(".bk-rail");
    const railTop = rail ? rail.scrollTop : 0;
    const typing = document.activeElement && document.activeElement.id === "bk-q";
    const caret = typing ? document.activeElement.selectionStart : null;
    root.innerHTML = `<div class="jobs bk">${contents()}<div class="job-area"><div class="panel bk-page" id="bk-page">${page()}</div></div></div>`;
    if (typeof Trainers !== "undefined") Trainers.mount(root);   // a lesson's try-it simulators
    const r = root.querySelector(".bk-rail");
    if (r) r.scrollTop = railTop;
    if (typing) {
      const q = $("#bk-q", root);
      q.focus();
      if (caret != null) q.setSelectionRange(caret, caret);
    } else if (focus) {
      const h = root.querySelector("#bk-page h2");
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
      const cur = root.querySelector(".bk-rail [aria-current]");
      if (cur) cur.scrollIntoView({ block: "nearest" });
    }
  }

  function go(where) {
    at = where == null ? "" : String(where);
    if (Learn.L[at]) { markRead(at); store.set(AT_KEY, at); }
    paint(true);
    const p = $("#bk-page", root);
    if (p) p.scrollTop = 0;
  }

  if (root) {
    root.addEventListener("click", e => {
      // A dotted word inside a page turns to its page, instead of opening the side drawer.
      const term = e.target.closest("#bk-page [data-learn]");
      if (term && Learn.L[term.dataset.learn]) { e.preventDefault(); e.stopPropagation(); go(term.dataset.learn); return; }
      const b = e.target.closest("[data-book]");
      if (b) { e.preventDefault(); go(b.dataset.book); return; }
      Learn.figButton(e);
    });
    root.addEventListener("keydown", e => {
      const term = e.target.closest && e.target.closest("#bk-page [data-learn]");
      if (term && (e.key === "Enter" || e.key === " ") && Learn.L[term.dataset.learn]) { e.preventDefault(); go(term.dataset.learn); }
    });
    root.addEventListener("input", e => {
      if (e.target.id !== "bk-q") return;
      query = e.target.value;
      paint(false);
    });
  }

  // The bar's Learn button, after 6 Troubleshoot (stages.py nav_html), opens the tab; app.js marks it.
  App.on("tab", t => {
    if (t === "learn") { if (at == null) at = ""; paint(false); }
  });
  return { go, order, get at() { return at; } };
})();
