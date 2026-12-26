"""One order for the whole app (decision 89): the six stages a robot is brought up in, from the
session's PHASES, and the tools for each, in the order they are used. The top bar, the Day page,
the Guide's headings and each tool's "Next" all read it, so they can't disagree again.

A tool is a label and a ``go``: where the page takes a person (HowTo.go follows it), a tab, a tab's
panel, a Guide step or the battery picker. A tab can serve more than one stage (Calibrate measures
the robot in bring-up, its inertia in tuning, its cameras at a field); its first stage is its home.
"""

from __future__ import annotations

import html
import json

from . import progress
from . import session

# The bar's short names; the session keeps the full titles.
# Stage 1 is "Get connected", not "Connect": the header's button that links to the robot is Connect,
# and a stage tab with the same word as that button read as the button (decision 154).
SHORT = {"connect": "Get connected", "bringup": "Bring-up", "tuning": "Tuning", "testing": "Testing",
         "field": "Field calibration", "trouble": "Troubleshoot"}

TOOLS = {
    # The Get connected stage's one tool is its button: the screen carries the stage's name, so
    # "1 Get connected" never opens a screen called something else.
    "connect": [("Get connected", {"tab": "config"}, "tab.config")],
    "bringup": [("Design check", {"tab": "bringup"}, "tab.bringup"),
                ("Motors", {"tab": "motors"}, "tab.motors"),
                ("Wiring", {"tab": "wiring"}, "tab.wiring"),
                ("Guide", {"guide": "health"}, "stage.steps"),
                ("Joysticks", {"tab": "controllers"}, "tab.controllers"),
                ("Calibrate", {"tab": "calibrate", "panel": "cal-positions"}, "tab.calibrate")],
    "tuning": [("Guide", {"guide": "steer-blocks"}, "stage.steps"),
               ("Tune drive train", {"tab": "tune"}, "tab.tune"),
               ("Systems", {"tab": "systems"}, "tab.systems"),
               ("Mass and inertia", {"tab": "calibrate", "panel": "cal-moi"}, "stage.cal-moi")],
    "testing": [("Guide", {"guide": "spin"}, "stage.steps"),
                ("Accuracy", {"tab": "calibrate", "panel": "cal-accuracy"}, "stage.cal-accuracy")],
    # Decision 298: the A Check, before and after every match; at an event it's used most, so first.
    "field": [("Field map", {"tab": "calibrate", "panel": "cal-fieldmap"}, "stage.cal-fieldmap"),
              # Decision 387 (Stuart 12-24): our own practice field: its ceiling camera, elements and tape.
              ("Practice field", {"tab": "calibrate", "panel": "cal-pfcam"}, "stage.cal-pfcam"),
              ("Cameras", {"tab": "calibrate", "panel": "cal-lens"}, "stage.cal-cameras"),
              ("Field tags", {"tab": "calibrate", "panel": "cal-field"}, "stage.cal-field"),
              ("PathPlanner", {"tab": "config", "panel": "pp-panel"}, "stage.pp"),
              # "…": it opens a dialog, not a screen (decision 208), as Save… and Auto-tune… do.
              # The A Check, before and after each match (decision 298), was this stage's last tool as
              # "Match checks": it is the bar's own Checklist button now (decision 438).
              ("Batteries…", {"battery": True}, "stage.batteries")],
    "trouble": [("Troubleshoot", {"tab": "trouble"}, "tab.trouble")],
}
# Always there, whatever the stage: the robot as it is now, and every run so far.
UTILITIES = [("Live", {"tab": "live"}, "tab.live"), ("Runs", {"tab": "runs"}, "tab.runs"),
             # Decision 309: team numbers, the robot controller, the radio and the WPILib tools.
             ("Utilities", {"tab": "util"}, "tab.util")]

# The Guide's steps by stage, in the Guide's own order.
GUIDE = {"connect": "connect", "health": "bringup", "hand": "bringup", "offsets": "bringup",
         "directions": "bringup", "geometry": "bringup", "steer-blocks": "tuning", "steer-floor": "tuning",
         "slip": "tuning", "ff": "tuning", "drive": "tuning", "spin": "testing", "straight": "testing",
         "sticks": "testing", "heading": "testing", "profile": "testing", "commit": "testing"}

# Where each session step is done in the app; None: only the session's own check covers it.
STEP_GO = {
    "network": {"tab": "trouble", "panel": "tr-net"}, "link": {"connect": True}, "config": {"tab": "config"},
    "versions": None, "battery": {"battery": True}, "deadman": {"tab": "live"},
    "controllers": {"tab": "motors"}, "can": {"tab": "wiring"}, "health": {"guide": "health"},
    "hand-wheels": {"guide": "hand"}, "hand-steer": {"guide": "hand"}, "hand-gyro": {"guide": "hand"},
    "offsets": {"guide": "offsets"}, "directions": {"guide": "directions"}, "joysticks": {"tab": "controllers"},
    "pdh": {"tab": "wiring"},
    "steer-blocks": {"guide": "steer-blocks"}, "steer-floor": {"guide": "steer-floor"}, "slip": {"guide": "slip"},
    "ff": {"guide": "ff"}, "drive": {"guide": "drive"}, "systems": {"tab": "systems"},
    "spin": {"guide": "spin"}, "straight": {"guide": "straight"}, "heading": {"guide": "heading"},
    "maneuver": {"tab": "calibrate", "panel": "cal-accuracy"}, "sticks": {"guide": "sticks"},
    "weight": {"tab": "calibrate", "panel": "cal-moi"}, "pathplanner": {"tab": "config", "panel": "pp-panel"},
    "vision": {"tab": "calibrate", "panel": "cal-camera"}, "venue": {"tab": "calibrate", "panel": "cal-field"},
    "watch": {"tab": "live"},
    "fault-encoder": {"tab": "trouble"}, "fault-controller": {"tab": "trouble"},
    "fault-deadman": {"tab": "trouble"}, "fault-link": {"tab": "trouble"}, "diagnose": {"tab": "trouble"},
}


def step_ids():
    """ONE short ID for each of Day's steps (decision 161): its stage's number, a dot, its place in
    that stage on Day. "2.3" is Bring-up's third step, Sensor health. Numbers, not letters: the bar
    already numbers the stages 1 to 6, and three of them start with T (Tuning, Testing, Troubleshoot).
    Day, the Guide, every tool's rail, each Next and the command line all show this one, served from
    here; nothing else numbers a step."""
    out = {}
    for i, (k, _) in enumerate(session.PHASES):
        mine = [st.id for st in session.STEPS if st.phase == k]
        out.update({sid: f"{i + 1}.{n + 1}" for n, sid in enumerate(mine)})
    return out


IDS = step_ids()


def id_range(sids):
    """Several of Day's steps as one: "2.4–2.6" (in Day's order), or the one ID."""
    nums = [IDS[s] for s in sids if s in IDS]
    if not nums:
        return ""
    return nums[0] if len(nums) == 1 else f"{nums[0]}–{nums[-1]}"


def labeled(sid):
    """A Day step as every page names it: its ID and its title, "2.7 Wheel offsets"."""
    return f"{IDS[sid]} {session.BY_ID[sid].title}"


def tool_name(go):
    """The tool a ``go`` opens, as the top bar names it: an exact match first (Accuracy), else the
    first tool on that tab (Calibrate's camera panel is Calibrate)."""
    if not go:
        return None
    if "guide" in go:
        return "Guide"
    if go.get("connect"):
        return "Connect"
    every =[(lab, g) for k, _ in session.PHASES for lab, g, _ in TOOLS[k]] + [(lab, g) for lab, g, _ in UTILITIES]
    hit = next((lab for lab, g in every if g == go), None)
    if hit or not go.get("tab"):
        return (hit or ("Batteries" if go.get("battery") else "")).rstrip("…") or None
    return next((lab for lab, g in every if g.get("tab") == go["tab"]), None)


def guide_for(sid):
    """The Guide step a Day step is walked in: the one its STEP_GO names, the Guide's Connect step for
    the whole Get connected stage, else None (it is done in a tool, and the Guide points there)."""
    go = STEP_GO.get(sid) or {}
    if go.get("guide") in GUIDE:
        return go["guide"]
    if session.BY_ID[sid].phase == "connect":
        return "connect"
    return None


def stages():
    """The stages in order: id, number, short name, the session's title, tools."""
    return [{"id": k, "n": i + 1, "short": SHORT[k], "title": title,
             "tools": [{"label": lab, "go": go, "tip": tip} for lab, go, tip in TOOLS[k]]}
            for i, (k, title) in enumerate(session.PHASES)]


def home(tab):
    """The first stage a tab serves (None for a utility or a tab no stage lists)."""
    for k, _ in session.PHASES:
        if any(go.get("tab") == tab for _, go, _ in TOOLS[k]):
            return k
    return None


def flat():
    """Every stage's tools, in order: (stage, label, go)."""
    return [(k, lab, go) for k, _ in session.PHASES for lab, go, _ in TOOLS[k]]


def chain(tabs):
    """The tabs among ``tabs`` in the order the stages first use them: the tools' checklist order."""
    out = []
    for _, _, go in flat():
        t = go.get("tab")
        if t in tabs and t not in out:
            out.append(t)
    return out


def after(tab):
    """What comes after a tool once its own jobs are done: the next tool, in its stage or the next
    one, that isn't this tab. {"go", "label"}, or None at the very end."""
    tools = flat()
    first = next((i for i, (_, _, go) in enumerate(tools) if go.get("tab") == tab), None)
    if first is None:
        return None
    for k, lab, go in tools[first + 1:]:
        if go.get("tab") != tab:
            stage = dict(session.PHASES)[k]
            here = tools[first][0]
            cross = f"Next stage: {SHORT[k]}" + ("" if lab == SHORT[k] else f" ({lab})")
            return {"go": go, "label": f"Next: {lab}" if k == here else cross,
                    "stage": k, "stage_title": stage}
    return None


def stage_of_tool(tab):
    """A tool tab's place in its home stage: {"stage", "n", "of", "title", "tools", "index"}."""
    k = home(tab)
    if k is None:
        return None
    tools = TOOLS[k]
    idx = next(i for i, (_, go, _) in enumerate(tools) if go.get("tab") == tab)
    n = [p for p, _ in session.PHASES].index(k) + 1
    return {"stage": k, "n": n, "of": len(session.PHASES), "title": SHORT[k],
            "tools": [lab for lab, _, _ in tools], "index": idx}


def bar_tools(k):
    """A stage's tools as the top bar shows them. The Guide (every step, stage by stage) is "Guide
    steps" in a stage's row (decision 206; named "Steps", then "Guide steps" by 282, Stuart 12-08:
    "Steps" alone didn't say where it goes; "Checklist steps" from 293 until 438 gave that name to the
    match forms; Stuart 12-04: "4 Testing" showed only Accuracy while 4.1, 4.2 and 4.4 are walked on
    its pages), opening the Guide on that stage's steps, in its place in the order."""
    return [("Guide steps", go, "stage.steps") if "guide" in go else (lab, go, tip) for lab, go, tip in TOOLS[k]]


CHEVRON = ('<svg class="tray-chev" viewBox="0 0 8 12" width="7" height="11" focusable="false">'
           '<path d="M2 1.5 6.5 6 2 10.5" fill="none" stroke="currentColor" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def nav_html():
    """The top bar: the Checklist (the Pre-flight and Post-flight forms), the six stages, then the open
    stage's tools, then Live and Runs.
    The tools come after EVERY stage button (decision 154): opening a stage used to insert its tools
    after it and push the later stages along, so the button being aimed at moved. Written into the
    page by the server, so the order lives only here."""
    def opens(go):
        if set(go) == {"tab"}:
            return f'data-tab="{go["tab"]}"'
        return f'data-go="{html.escape(json.dumps(go, separators=(",", ":")))}"'

    def tray_name(short):
        """The stage's name in its tray; "Field calibration" gives up its second word on a small laptop."""
        first, _, rest = short.partition(" ")
        return html.escape(first) + (f'<span class="tray-more"> {html.escape(rest)}</span>' if first == "Field" else html.escape(" " + rest if rest else ""))

    def tool(lab, go, tip):
        return f'<button {opens(go)} data-tip="{tip}">{html.escape(lab)}</button>'
    # Decision 438 (Stuart 12-26, "change the checklist to be the pre and post check list forms"): the
    # bar's Checklist is the A Check, before and after a match. The page that had the name (293: Day
    # and the Guide, one page) is the Guide, reached from each stage's "Guide steps".
    parts = ['<button data-tab="match" class="guide-b" data-tip="tab.match">Checklist</button>']
    boxes = []
    for s in stages():
        tools = bar_tools(s["id"])
        # One tool named as the stage: the stage's button is the tool (no second button of the same job).
        single = len(tools) == 1 and tools[0][0] == s["short"]
        guide = " ".join(g for g, k in GUIDE.items() if k == s["id"])
        box = f"tools-{s['id']}"
        parts.append(f'<div class="stage{" single" if single else ""}" data-stage="{s["id"]}" data-label="{s["n"]}. {html.escape(s["short"])}" '
                     f'data-n="{s["n"]}" data-short="{html.escape(s["short"])}" data-guide="{guide}">'
                     f'<button class="stage-b" data-stage-btn="{s["id"]}" data-tip="stage.{s["id"]}"'
                     + (f' {opens(tools[0][1])}' if single else f' aria-controls="{box}" aria-expanded="false"') + '>'
                     f'<span class="sn">{s["n"]}</span> <span class="sname">{html.escape(s["short"])}</span></button></div>')
        if not single:
            # The tray opens with the stage's own number disc and name, then a chevron: "2 Bring-up >"
            # in the stage's color (Stuart 12-09: a different color, so they read as the stage's parts).
            # aria-hidden: the group's label says it already.
            head = (f'<span class="tray-h" aria-hidden="true"><span class="sn">{s["n"]}</span>'
                    f'<span class="tray-name">{tray_name(s["short"])}</span>{CHEVRON}</span>')
            boxes.append(f'<span class="stage-tools" id="{box}" data-for="{s["id"]}" data-short="{html.escape(s["short"])}" role="group" '
                         f'aria-label="{html.escape(s["short"])}: its tools">{head}{"".join(tool(*t) for t in tools)}</span>')
    # Learn (Stuart 12-10: "after the troubleshoot but have no number"): every lesson as a book, for
    # any stage, so it follows the six stages with no number disc of its own.
    parts.append('<button data-tab="learn" class="guide-b learn-b" data-tip="tab.learn">Learn</button>')
    util = "".join(tool(lab, go, tip) for lab, go, tip in UTILITIES)
    parts += boxes
    parts.append(f'<span class="nav-util">{util}</span>')
    return "\n  ".join(parts)


def day(record=None, states=None):
    """The Day page: every session step by stage, with its state from the robot's one record
    (``states``: session.states, decision 146; without it, the session record's own), where in the
    app it is done, and the command that checks it; and the one step to do next. A session in the
    simulator is practice: the page shows the robot's record beside it, never the simulator's own
    results as done (decision 158; server._day_states)."""
    if states is None:
        states = {s.id: record.state(s.id) for s in session.STEPS} if record else {}
    sim = bool(record is not None and getattr(record, "sim", False))
    out, nxt = [], None
    for k, title in session.PHASES:
        steps = []
        for st in session.STEPS:
            if st.phase != k:
                continue
            e = states.get(st.id)
            state = (e or {}).get("verdict") if isinstance(e, dict) else e
            # n: its place in its stage; num: its one ID everywhere ("2.3", decision 161).
            steps.append({"id": st.id, "n": len(steps) + 1, "num": IDS[st.id], "title": st.title, "where": st.where,
                          "do": st.do, "passes": st.passes, "tool": tool_name(STEP_GO.get(st.id)),
                          "optional": st.optional, "state": state, "go": STEP_GO.get(st.id),
                          # Who set it: "day", "mark" (a person), "check", "guide", "run".
                          "by": (e or {}).get("by") if isinstance(e, dict) else None,
                          # Decision 423: "Passed 12-03, failing since 12-05", and its last verdicts once
                          # there is more than one, newest first.
                          "regress": progress.regression(e),
                          "history": progress.history_rows(e) if len(progress.history(e)) > 1 else [],
                          "person": st.check is None,
                          "command": f"py -3.12 tools/slothtune session check {st.id}"
                          if st.check else f"py -3.12 tools/slothtune session mark {st.id} pass"})
            if nxt is None and state not in session.DONE and not st.optional:
                nxt = dict(steps[-1], stage=k, stage_title=title)
        counted = [s for s in steps if not s["optional"]]
        out.append({"id": k, "n": len(out) + 1, "short": SHORT[k], "title": title, "steps": steps,
                    "done": sum(1 for s in counted if s["state"] in session.DONE), "of": len(counted)})
    if nxt:
        here = next(s for s in out if s["id"] == nxt["stage"])
        # guide: the Guide step it is walked in, so the Guide opens on Day's Next (None: done in a tool).
        nxt.update(stage_short=here["short"], of=here["of"], guide=guide_for(nxt["id"]))
    rec = None
    if record:
        d = record.data
        rec = {"project": d.get("project"), "who": d.get("who"), "started": d.get("started"),
               "file": record.path, "sim": sim}
    return {"session": rec, "stages": out, "next": nxt, "guide": guide_steps()}


def guide_steps():
    """Each Guide step and the session steps it covers, so the Guide names its steps as Day does (one
    list: session.STEPS). A step that is one session step takes that step's title; ``covers`` lists
    the session steps it is where to do (STEP_GO); a step with none (connecting, measuring the robot,
    saving) keeps the Guide's own title.

    The Guide is a view of Day's list (decision 154): each step says where it is on Day, by Day's IDs
    (decision 161). ``num`` is the ID of the one Day step it is, or the range of those it covers
    ("2.4–2.6"; its Connect step walks the whole stage, "1.1–1.6"); a Guide step of its own has none.
    ``n`` is a covered step's place in its stage, ``of`` the stage's count of required steps."""
    out = {}
    for gid, k in GUIDE.items():
        mine = [st.id for st in session.STEPS if st.phase == k]
        of = sum(1 for st in session.STEPS if st.phase == k and not st.optional)
        covers = [st.id for st in session.STEPS if STEP_GO.get(st.id) == {"guide": gid}]
        one = session.BY_ID[gid].title if covers == [gid] else None
        walks = [sid for sid in mine if guide_for(sid) == gid]
        out[gid] = {"stage": k, "short": SHORT[k], "of": of, "num": id_range(walks),
                    "covers": [{"id": c, "title": session.BY_ID[c].title, "n": mine.index(c) + 1, "num": IDS[c]}
                               for c in covers],
                    # Decision 206: the Day steps walked on this page, so the Guide can list the rest of
                    # its stage's steps (done in a tool) under the same IDs Day shows.
                    "walks": walks,
                    "title": one}
    return out
