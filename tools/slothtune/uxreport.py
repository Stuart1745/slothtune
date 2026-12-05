"""Decision 210: what the UX log (web/uxlog.js -> uxlog/<date>.jsonl) says about how the page is used.

    py -3.12 tools/slothtune uxreport                 today's log
    py -3.12 tools/slothtune uxreport --day 2026-12-05
    py -3.12 tools/slothtune uxreport --all --json    every day, as one JSON object (for an agent)

Sections: the screens it ran on (resolution, window, scaling, input), time on each tab, the most
pressed controls, back-and-forth between two screens (a sign one job is split across them), repeated
sequences of three actions (workflows), rage clicks (3 on one control in a second), dead clicks (on
something that isn't a control), panels that had to scroll, and every error, refusal and toast.
"""
import collections
import glob
import json
import os

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uxlog")
PINGPONG_S = 20     # A -> B -> A within this many seconds counts as back-and-forth
IDLE_S = 300        # a gap longer than this between events isn't time spent on a tab


def load(day=None, all_days=False, folder=DIR):
    """The events, oldest first: one day's file (default today), or every file."""
    import time
    files = sorted(glob.glob(os.path.join(folder, "*.jsonl"))) if all_days else [
        os.path.join(folder, (day or time.strftime("%Y-%m-%d")) + ".jsonl")]
    out = []
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
        except OSError:
            pass
    # Within a page load (sid), the page's own clock and order; page loads by when they arrived.
    first = {}
    for e in out:
        first.setdefault(e.get("sid"), e.get("t", 0))
    out.sort(key=lambda e: (first.get(e.get("sid"), 0), e.get("sid") or "", e.get("n", 0)))
    return out


def _label(e):
    return e.get("what") or e.get("id") or e.get("tip") or e.get("kind") or "?"


def report(events):
    """A summary dict of the events (see the module doc)."""
    by_sid = collections.OrderedDict()
    for e in events:
        by_sid.setdefault(e.get("sid"), []).append(e)

    screens = collections.Counter()
    for e in events:
        if e.get("e") == "start":
            screens[(e.get("screen"), e.get("window"), e.get("dpr"), "touch" if e.get("touch") else "mouse",
                     "dark" if e.get("dark") else "light")] += 1
    resizes = collections.Counter(e.get("window") for e in events if e.get("e") == "resize")

    # Time on each tab: from one event to the next in the same page load, idle gaps left out.
    tab_s = collections.Counter()
    for evs in by_sid.values():
        for a, b in zip(evs, evs[1:]):
            gap = (b.get("ms", 0) - a.get("ms", 0)) / 1000
            if 0 <= gap <= IDLE_S and a.get("tab") and a.get("e") != "hidden":
                tab_s[a["tab"]] += gap

    clicks = collections.Counter((e.get("tab"), _label(e)) for e in events if e.get("e") == "click")
    # Back-and-forth: A -> B -> A, quickly.
    pingpong = collections.Counter()
    for evs in by_sid.values():
        moves = [(e.get("ms", 0), e.get("from"), e.get("to")) for e in evs if e.get("e") == "screen" and e.get("from") != e.get("to")]
        for (t1, a, b), (t2, b2, c) in zip(moves, moves[1:]):
            if a and b == b2 and c == a and (t2 - t1) / 1000 <= PINGPONG_S:
                pingpong[tuple(sorted((a, b)))] += 1
    # Workflows: the same three actions (screen changes and clicks) in a row, more than once.
    seqs = collections.Counter()
    for evs in by_sid.values():
        acts = [f"{e.get('tab')}:{_label(e)}" if e.get("e") == "click" else f"-> {e.get('to')}"
                for e in evs if e.get("e") in ("click", "screen")]
        for i in range(len(acts) - 2):
            seqs[tuple(acts[i:i + 3])] += 1

    def listed(kind, key):
        c = collections.Counter(key(e) for e in events if e.get("e") == kind)
        return [{"what": k, "count": n} for k, n in c.most_common(20)]

    scrolls = collections.Counter()
    deepest = {}
    for e in events:
        if e.get("e") == "scroll":
            k = (e.get("tab"), e.get("el"))
            scrolls[k] += 1
            deepest[k] = max(deepest.get(k, 0), e.get("pct") or 0)

    return {
        "events": len(events), "page_loads": len(by_sid),
        "screens": [{"screen": s, "window": w, "scale": d, "input": i, "scheme": c, "loads": n}
                    for (s, w, d, i, c), n in screens.most_common()],
        "resized_to": [{"window": w, "count": n} for w, n in resizes.most_common(10)],
        "minutes_per_tab": {k: round(v / 60, 1) for k, v in tab_s.most_common()},
        "top_clicks": [{"tab": t, "what": w, "count": n} for (t, w), n in clicks.most_common(25)],
        "back_and_forth": [{"between": list(k), "count": n} for k, n in pingpong.most_common(10)],
        "workflows": [{"steps": list(k), "count": n} for k, n in seqs.most_common(15) if n > 1],
        "rage_clicks": listed("rage-click", lambda e: f"{e.get('tab')}: {_label(e)}"),
        "dead_clicks": listed("dead-click", lambda e: f"{e.get('tab')}: {e.get('kind')}.{e.get('cls') or ''} {e.get('what') or ''}".strip()),
        "scrolled_panels": [{"tab": t, "panel": p, "times": n, "deepest_pct": deepest[(t, p)]}
                            for (t, p), n in scrolls.most_common(15)],
        "errors": listed("js-error", lambda e: f"{e.get('msg')} ({e.get('at') or ''})"),
        "refused": listed("refused", lambda e: f"{e.get('tab')}: {e.get('msg')}"),
        "api_refused": listed("api-refused", lambda e: f"{e.get('path')}: {e.get('code') or ''} {e.get('msg') or ''}".strip()),
        "api_slow": listed("api-slow", lambda e: e.get("path")),
        # Decision 241: the page itself frozen (a long task), by how long.
        "page_frozen": listed("page-frozen", lambda e: f"{(e.get('ms') or 0) // 500 * 0.5:g}+ s"),
        "toasts": listed("toast", lambda e: e.get("msg")),
        "dialogs": listed("dialog", lambda e: e.get("title")),
        "keys": listed("key", lambda e: e.get("key")),
        "spaces_while_connected": sum(1 for e in events if e.get("e") == "space"),
        "robot_modes": listed("robot-mode", lambda e: f"{e.get('was') or '?'} -> {e.get('mode')}"),
        "runs": listed("run", lambda e: f"{e.get('test')} {e.get('outcome') or ''} ({e.get('env') or ''})"),
    }


def text(r):
    """The report as lines for a person."""
    out = [f"{r['events']} events, {r['page_loads']} page loads."]

    def sec(title, rows, fmt):
        if rows:
            out.append("")
            out.append(title)
            out.extend("  " + fmt(x) for x in rows)
    sec("Screens", r["screens"], lambda s: f"{s['screen']} screen, {s['window']} window, scale {s['scale']}, {s['input']}, {s['scheme']}: {s['loads']} load(s)")
    sec("Resized to", r["resized_to"], lambda s: f"{s['window']} x{s['count']}")
    sec("Minutes on each screen", list(r["minutes_per_tab"].items()), lambda kv: f"{kv[0]}: {kv[1]}")
    sec("Most pressed", r["top_clicks"], lambda c: f"{c['count']:4d}  {c['tab']}: {c['what']}")
    sec("Back and forth (A -> B -> A within 20 s)", r["back_and_forth"], lambda p: f"{p['count']:4d}  {' <-> '.join(p['between'])}")
    sec("Repeated sequences", r["workflows"], lambda w: f"{w['count']:4d}  " + "  |  ".join(w["steps"]))
    for key, title in (("rage_clicks", "Rage clicks"), ("dead_clicks", "Dead clicks"), ("errors", "Page errors"),
                       ("refused", "Refused on the page"), ("api_refused", "Refused by the tool"), ("api_slow", "Slow answers (>2 s)"),
                       ("toasts", "Toasts"), ("dialogs", "Dialogs opened"), ("keys", "Keys"), ("robot_modes", "Robot mode changes"),
                       ("runs", "Runs")):
        sec(title, r[key], lambda x: f"{x['count']:4d}  {x['what']}")
    sec("Panels that had to scroll", r["scrolled_panels"], lambda s: f"{s['times']:4d}  {s['tab']}: {s['panel']} (to {s['deepest_pct']}%)")
    if r["spaces_while_connected"]:
        out.append("")
        out.append(f"Space pressed while connected: {r['spaces_while_connected']} (the Driver Station e-stops on it)")
    return "\n".join(out)
