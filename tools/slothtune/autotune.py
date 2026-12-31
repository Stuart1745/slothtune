"""The auto-tuner: each pod's own steering or drive gains, tuned by running the test, reading the
advice for that pod, applying it to that pod alone, and running again.

The loop :mod:`rehearse` proves against the model, on the real robot. On blocks every wheel turns
freely, and on the floor the robot rolls on all four, so the pods always run together: each round
is one test of every pod, and each pod is judged on its own (:func:`advisor.pod_doc`) and changed
on its own (its ``Pod/<module>/...`` gains; a shared gain would overwrite every pod's). A pod that
is finished keeps its gains while the rest go on.

It never runs unattended. Every round is a test, and a test waits for the deadman, so a person
holds it for the whole tune. Letting go stops that round and pauses the tuner; it carries on from
the same round when the person presses Continue. It stops for good on ABORT, a refused or failed
run, Stop, or when every pod is finished. Each pod finishes on its own when:

* it meets every goal (score 100, or the advice is to save);
* the advice isn't a change to its own gains (a limit, a configuration fix, a test other than the
  drive feedforward): a person's call, said in its reason. A setting every pod shares (a ramp
  rate, the velocity filter) is changed only when every pod still tuning asks for the same change,
  once, for all of them; the drive feedforward is measured (on the floor) for every pod at once;
* the same advice comes back with nothing left to change;
* two rounds in a row don't beat its best cost, or it has had ``max_rounds`` rounds.

The smart search (decisions 255 and 392) first runs the starting gains until it knows how much rounds
differ with nothing changed, and at the end runs its best gains against the starting ones again. It
says "better" only past that noise; otherwise the starting gains stay.

Every change is the advisor's, which never more than doubles or halves a gain in one step. At the
end each pod is put back on the gains it ran its best round with (lowest cost). Nothing is written
to a file: the result is offered for Save gains, which previews the change as usual.

:class:`SystemTune` does the same for one mechanism on the Systems tab: its step test, the one
change its report asks for (:func:`systems.tune_next`) to its own gains, a round at a time, ending
on its best round. Its Save writes the gains to slothtune.json, which the robot applies at startup.

:class:`ModelTune` is the model-based way (decision 75): one measuring run (``system_id``), the
gains worked out from the fitted model applied together, then the step test as a check, trimming the
one setting the model leaves open (how hard the loop pushes) by the checks' cost, at most four times.
"""

from __future__ import annotations

import math
import statistics
import threading
import time

from . import advisor, optimize, plant, rehearse, systems
from . import levels as LV

MAX_ROUNDS = 8          # a mechanism's tune (SystemTune), and the server's default for it
# Decision 180 (Stuart 12-03): the drive train's tune goes on until every pod meets its goals, and
# asks a person every CHECK_EVERY rounds whether to keep going. POD_MAX_ROUNDS is only a ceiling.
POD_MAX_ROUNDS = 40
CONFIRM_ROUNDS = 3     # decision 249: every goal met this many rounds in a row before a pod is done
CHECK_EVERY = 5
# Decision 640: a steering kD under its kP looks less than 1 ms ahead: it does nothing, and scaling it (or 0)
# never brings it to where it does. The smart search wakes it at the advisor's own first value, kP x 5, and
# kI at kP / 100 with a 3 deg IZone, when the model says it is worth a tenth of the cost or the search stalls.
WAKE_KD, WAKE_KI, WAKE_IZONE = 5.0, 0.01, 3.0
WAKE_GAIN = 0.1
WAKE_STALL = 4
NOISE_ROUNDS = 3       # decision 392: rounds on the starting gains, at most, to measure how much rounds differ
CHECK_ROUNDS = 4       # decision 392: the end's reruns: best, starting, starting, best
EXPLORE_FACTORS = (0.5, 1.0, 2.0)   # decision 182: the coarse spread around the start
SEARCH_STEP = 1.5       # decision 182: the search's first step, x1.5 up or down
SEARCH_MIN_STEP = 1.06  # it stops when the step would be smaller than this (6%)
MAX_REPEATS = 5        # repeat and average: runs of the same gains per round, at most
STALL = 3              # decision 180: one noisy round (same gains, 4% then 17% overshoot) no longer ends a pod
# Decision 401 (Black team 12-05): runs that began with 12.0 V or more on the bus scored the same steering
# gains within 0.21 of each other; runs that began lower, within 0.56 to 0.83. A tune on a tired battery
# chases that. Once for each battery, before the next run, it stops and asks for a charged one.
BATT_REST_MIN_V = 12.0   # under this before a run starts ...
BATT_DROP_V = 0.6        # ... or this far under where this battery started the tune
BATT_BACK_V = 0.3        # a rest this far above the last run's is a battery that was swapped in
# Decision 414 (Stuart 12-24: "an option to keep tuning until everything is in tolerance"): no question
# every few rounds, and these in place of the usual ceiling. It still ends for a pod that stops getting
# closer: some goals a robot can't meet (a ramp's lag, its gear slack), and it says which.
UNTIL_MAX_ROUNDS = 120
UNTIL_STALL = 15         # rounds without a pod's cost getting lower by more than its noise
# Decision 405 (Black team 12-05: the same nine-point spread ran five times from scratch, about 135 runs):
# a smart tune reads this robot's earlier runs of the same test, in the same place and with every other
# setting the same, and its search counts them as tried. The newest PRIOR_MAX, no older than PRIOR_DAYS.
PRIOR_MAX, PRIOR_DAYS = 40, 21
# Decision 415 (Black team 12-05: the runs took 20 of the session's 222 minutes and the gaps between
# back-to-back rounds 1.7 s each; 189 minutes went to nine stops, and after each the tune began again at
# its first round). On a real robot a run the robot stops or refuses pauses the tune: Continue runs the
# same round again, the tune's gains put back if the robot restarted. STOP_TRIES stopped runs in a row
# end it, as one did before; a person's ABORT still ends it at once.
STOP_TRIES = 3
TESTS = {"steer": "steer_step", "drive": "drive_step"}
PID = ("kP", "kI", "kD", "IZone")
LOOP_KEY = {"steer": "Steer", "drive": "Drive"}


def ff_measured(gains):
    """A measured drive feedforward is on the robot: some wheel has a kS (YAGSL's default has none)."""
    return any(isinstance(v, (int, float)) and v > 0 for k, v in (gains or {}).items() if k.endswith("/kS"))


def _close(a, b):
    """Two settings are the same: both missing, or numbers within a part in a million."""
    if a is None or b is None:
        return (a or 0) == (b or 0)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
    return a == b


def pod_gains(gains, pod):
    """The gains as one pod runs them: its own PID in place of the shared names."""
    g = dict(gains)
    for loop in ("Steer", "Drive"):
        for k in PID:
            v = gains.get(f"Pod/{pod}/{loop}/{k}")
            if v is not None:
                g[f"{loop}/{k}"] = v
    return g


def typical(reports):
    """Decision 180, repeat and average: several runs of the same gains as one result. Returns the
    index of the typical run (its cost nearest the runs' median: its advice is followed), the runs'
    mean cost, and their mean score (at most 99 unless every run met every goal). One run: itself."""
    costs = [(i, r["cost"]) for i, r in enumerate(reports)
             if isinstance(r.get("cost"), (int, float)) and math.isfinite(r["cost"])]
    scores = [r["score"] for r in reports if isinstance(r.get("score"), (int, float))]
    if not costs:
        return 0, reports[0].get("cost"), reports[0].get("score")
    values = sorted(c for _, c in costs)
    mid = len(values) // 2
    median = values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2
    i = min(costs, key=lambda ic: (abs(ic[1] - median), ic[0]))[0]
    score = None
    if scores:
        score = round(sum(scores) / len(scores))
        if not all(s >= 100 for s in scores):
            score = min(score, 99)
    return i, sum(c for _, c in costs) / len(costs), score


def goals_of(rep):
    """Decision 261 (Stuart 12-07: "tool tips and explanations for the scores"): a report's goals, small,
    for a round's hover card: [name, value, target, met, lower_is_better, unit]."""
    out = []
    for t in rep.get("targets") or []:
        v = t.get("value")
        out.append([t.get("name"), v if isinstance(v, (int, float)) and math.isfinite(v) else None, t.get("target"),
                    bool(t.get("met")), t.get("lower_is_better", True) is not False, t.get("unit")])
    return out


def own_change(values, pod):
    """The advice as this pod's own gains, or None when it changes a gain every pod shares."""
    out = {}
    for k, v in values.items():
        loop, _, name = k.partition("/")
        if loop in ("Steer", "Drive") and name in PID:
            out[f"Pod/{pod}/{k}"] = v
        elif k.startswith(f"FF/{pod}/"):
            out[k] = v
        else:
            return None
    return out


class Pod:
    def __init__(self, name):
        self.name = name
        self.rounds = []          # {round, gains, score, cost, advice, run}
        self.status = "tuning"    # tuning, done, stopped
        self.reason = ""
        self.best = None          # the round with the lowest cost
        self.stalls = 0
        self.seen = set()
        self.want_ff = False
        self.shared = None
        self.tried = []           # its steering kP probes, oldest first
        # Decision 182: how it picks its next gains. "advice" (the advisor's), "explore" (a coarse
        # spread around the start, first), "search" (each gain up and down from its best, when the
        # advice stops helping).
        self.mode = "advice"
        self.met = 0              # decision 249: rounds in a row that met every goal
        self.beyond = 0           # decision 655: rounds in a row whose only misses no gain of this tune changes
        self.history = []         # decision 255: (searched gains, cost) of every round, for the Bayesian search
        self.seed = None          # decision 255: the model's suggestion (False: none to be had)
        self.within = []          # decision 392: each round's own spread, [(variance of its average, dof)]
        self.starts = 0           # decision 392: rounds spent on the starting gains, to measure the noise
        self.met_gains = None     # the gains that met every goal, round after round
        self.met_costs = []       # what they cost each of those rounds
        self.check = None         # decision 392: the end's reruns, {winner, start, costs}
        self.keep = None          # decision 392: the gains it ends on
        self.verdict = None       # decision 392: is what it found better than what it started on?
        self.prior = []           # decision 405: (searched gains, cost) from this robot's earlier runs
        self.floors = {}          # decision 640: {a gain the search woke: the value under which it does nothing}
        self.izone = None         # decision 640: (its IZone's name, what it was) once the search has set it
        self.low = None           # decision 414: its lowest cost so far, and the round it came in
        self.low_round = 0
        self.grid = []            # explore: the spread's points still to run
        self.search = None        # search: {"step", "tried", "last"}

    def to_json(self):
        noise = self.noise()
        return {"pod": self.name, "status": self.status, "reason": self.reason, "rounds": self.rounds,
                "best": self.best, "noise": round(noise[0], 3) if noise else None, "verdict": self.verdict}

    def noise(self):
        """Decision 392: how far one round's cost lands from the next on the same gains, (sd, dof) or None.
        Decision 454: until this tune's own rounds have measured it, this robot's earlier runs do."""
        return self.own_noise() or self.prior_noise()

    def own_noise(self):
        """The noise this tune's own rounds measured, (sd, dof) or None."""
        return optimize.noise_of([(h[0], h[1]) for h in self.history], self.within)

    def prior_noise(self):
        """Decision 454: the noise from this robot's earlier runs (decision 405's: same place, same other
        settings, scored as today's are), where the same gains ran more than once. (sd, dof), or None when
        too few repeat."""
        return optimize.noise_of(self.prior) if self.prior else None

    def repeats_exactly(self):
        """The starting gains ran more than once and cost exactly the same: a model, not a robot."""
        same = [h[1] for h in self.history if h[1] is not None and h[0] == self.history[0][0]]
        return len(same) > 1 and max(same) - min(same) < 1e-9

    def noise_sd(self):
        if self.repeats_exactly():
            return 0.0
        n = self.noise()
        return n[0] if n else None

    def pick(self):
        """The tried gains the search estimates best, the noise averaged out: (gains, its round) or None."""
        counted = [h for h in self.history if h[1] is not None]
        if not counted:
            return None
        g = optimize.best_by_mean([(h[0], h[1]) for h in counted], list(counted[-1][0]), self.noise_sd(), self.floors)
        return g, next(h[2] for h in counted if h[0] is g)


class _Loop:
    """Starting, pausing on a let-go deadman, continuing and stopping: what every tuner shares.
    ``runner.run(test)`` gives ``(document, outcome, why)``."""

    def _init_loop(self, runner, max_rounds):
        self.runner, self.max_rounds = runner, max_rounds
        self.round = 0
        self.state = "ready"      # ready, running, paused, finished, stopped
        self.message = ""
        self._go = threading.Event()
        self._stop = False
        self.thread = None
        self.stopped_run = None   # decision 403: (document, why) of a run the robot stopped part-way

    def start(self):
        self.state = "running"
        self.thread = threading.Thread(target=self._safe_run, name="slothtune-autotune", daemon=True)
        self.thread.start()

    def resume(self, finish=False):
        """Continue after the deadman was let go: the same round again. ``finish`` (decision 392): answer the
        every-few-rounds question with "check the best gains and end" instead of more rounds."""
        if self.state == "paused":
            self._check_then_end = bool(finish and getattr(self, "asking", False))
            self.state = "running"
            self._go.set()

    def stop(self, why="Stopped."):
        self._stop = True
        self.message = why
        self._go.set()

    def _hold(self):
        """Waits at a pause for Continue or Stop. Decision 743: the flag is cleared after the wait. It was
        cleared before it, after the state had turned "paused": a Continue or Stop pressed in that gap set the
        flag, the clear wiped it out, and the tune waited for ever, showing "paused" after Stop or "running"
        after Continue. A Stop pressed while a round still ran now also passes the next pause."""
        self._go.wait()
        self._go.clear()

    def _safe_run(self):
        # Decision 244 (Stuart 12-05: "after the auto tune I would like a popup telling me what the best
        # options are and for it to ask me to apply those constants"): the gains it started from.
        if getattr(self, "before", None) is None:
            try:
                self.before = dict(self.runner.gains())
            except Exception:  # noqa: BLE001 - a runner that can't say leaves the popup without a before
                self.before = {}
        try:
            self.run()
        except Exception as e:  # noqa: BLE001 - the page must hear about any failure
            self.state, self.message = "stopped", f"The tuner stopped on an error: {e}"
        ended = getattr(self, "on_end", None)   # decision 415: the server keeps what a stopped tune had reached
        if ended:
            try:
                ended(self)
            except Exception:  # noqa: BLE001 - keeping it is a help, never a reason to fail
                pass

    TUNED = ("Steer/", "Drive/", "FF/", "Pod/", "Heading/")

    def changes(self):
        """Decision 244: each tuned gain it changed, before and now (the robot runs the best at the end)."""
        before = getattr(self, "before", None) or {}
        if self.state not in ("finished", "stopped") or not before:
            return []
        now = self.runner.gains()
        out = []
        for k in sorted(set(before) | set(now)):
            a, b = before.get(k), now.get(k)
            if not k.startswith(self.TUNED) or not isinstance(b, (int, float)):
                continue
            if a is None or abs(float(a) - float(b)) > 1e-9 * max(1.0, abs(float(a))):
                out.append({"key": k, "before": a, "after": b})
        return out

    def problems(self):
        """Decision 245: what a pod stopped on that is a fault, not a gain (each reason once)."""
        seen, out = set(), list(getattr(self, "ff_found", []))
        for p in getattr(self, "pods", []):
            r = p.reason or ""
            if p.status == "stopped" and r and "rounds without" not in r and "Stopped" not in r and r not in seen:
                seen.add(r)
                out.append({"title": f"{p.name}: {r}", "why": "", "fix": None, "source": getattr(self, "loop", "")})
        return out

    def _test(self, test, what, args=None):
        """Runs one test, waiting out a let-go deadman: the run's document, or None to stop. ``args``:
        the test's arguments (decision 266: its driving level); None runs it as it always ran."""
        while not self._stop:
            self.message = f"Round {self.round + 1}: {what}. Keep holding the deadman."
            held = self._held()   # decision 415: the gains this round runs on
            waits = bool(getattr(self.runner, "waits", False))
            try:
                doc, outcome, why = self.runner.run(test, args) if args else self.runner.run(test)
            except Exception as e:  # noqa: BLE001 - on a real robot a run that fell over is a stop to wait out
                if not waits:
                    raise
                doc, outcome, why = None, "ABORTED", f"the laptop lost the run ({str(e)[:120]})"
            if self._stop:
                return None
            if outcome == "DONE":
                self._stops = 0
                self._battery(doc)   # decision 401
                return None if self._stop else doc
            if "deadman" not in (why or "").lower():
                self.stopped_run = (doc, why)   # decision 403: what it measured before it stopped
                if waits and self._wait_out(outcome, why, held):
                    continue                     # decision 415: the same round again
                if not self._stop:
                    again = f" ({STOP_TRIES} in a row)" if getattr(self, "_stops", 0) >= STOP_TRIES else ""
                    self.state, self.message = "stopped", f"Stopped: the run ended {outcome.lower()}{again}: {why}"
                return None
            # Let go: wait for the person, then the same round (repeat and average: the same run of it) again.
            part = what.rpartition(", ")[2] if ", run " in what else ""
            self.state, self.message = "paused", (f"Paused: the deadman was let go. Hold it again and press "
                                                  f"Continue to run round {self.round + 1}{', ' + part + ',' if part else ''} again.")
            self._hold()
        return None

    def _held(self):
        """The tuned gains the robot runs now, kept beside the runner too: what to put back after a restart."""
        try:
            g = self.runner.gains() or {}
        except Exception:  # noqa: BLE001 - no robot to ask: nothing to hold
            g = {}
        held = {k: v for k, v in g.items() if k.startswith(self.TUNED) and isinstance(v, (int, float)) and math.isfinite(v)}
        if held:
            try:
                self.runner.held = held
                boot = getattr(self.runner, "boot", None)
                self.runner.held_boot = boot() if boot else None
            except Exception:  # noqa: BLE001 - a runner that can't keep it: the tune still has its own copy
                pass
        return held

    def _wait_out(self, outcome, why, held):
        """Decision 415: a run the robot stopped or refused, on a real robot. Waits for the person to fix what
        stopped it and press Continue: True runs the same round again. False ends the tune as before: a
        person's ABORT, the STOP_TRIES-th stopped run in a row, or Stop pressed while it waited. A refusal
        (nothing moved) never counts toward the tries."""
        if advisor.stopped_by_person(why or ""):
            return False
        refused = outcome == "REFUSED"
        if not refused:
            self._stops = getattr(self, "_stops", 0) + 1
            if self._stops >= STOP_TRIES:
                return False
        said = (why or "the robot gave no reason").strip()
        said += "" if said[-1:] in ".!?)" else "."
        last = (f" That is {self._stops} in a row: one more ends the tune."
                if not refused and self._stops == STOP_TRIES - 1 else "")
        did = "refused" if refused else "stopped"
        self.state, self.message = "paused", (
            f"Paused: the robot {did} round {self.round + 1}: {said} Fix that, then press Continue to run the round "
            "again: the tune keeps every round it has run, and puts its gains back if the robot restarted. Stop "
            f"ends it on its best gains.{last}")
        self._hold()
        if self._stop or not self._ready(held):
            return False
        notes = getattr(self, "notes", None)
        if notes is not None:
            notes.append(f"Round {self.round + 1} was {did} ({said[:100]}); it waited, then ran the round again.")
        return True

    def _ready(self, want):
        """After a pause the robot may have restarted (a new battery, new code, a brownout) and come back on
        its saved gains: waits until it is connected, then puts back the tune's own. False: stopped."""
        while not self._stop:
            up = getattr(self.runner, "connected", None)
            try:
                now = self.runner.gains() or {}
            except Exception:  # noqa: BLE001 - no robot to ask
                now = {}
            if (up is not None and not up()) or (want and not now):
                self.state, self.message = "paused", ("Paused: the robot isn't connected. Connect, set where the "
                                                      "robot is, then press Continue.")
                self._hold()
                continue
            back = {k: v for k, v in want.items() if not _close(now.get(k), v)}
            if back:
                self.runner.apply(back, "Auto-tune: back on its own gains after the robot restarted")
                notes = getattr(self, "notes", None)
                if notes is not None:
                    notes.append(f"Round {self.round + 1}: the robot restarted on its saved gains; the tune's own "
                                 f"{len(back)} were put back.")
            return True
        return False

    def _battery(self, doc):
        """Decision 401: the battery from run to run, on a real robot. Under BATT_REST_MIN_V before a run
        starts, or BATT_DROP_V under where it began, the tune waits once (for each battery) for a charged
        one. A new battery restarts the robot, which comes back on its saved gains: the tune's own are
        put back before it goes on."""
        from . import battery
        if not isinstance(doc, dict) or doc.get("practice") or doc.get("env") in ("SIM", "PRACTICE") \
                or isinstance(self.runner, PracticeRunner):
            return
        rest = battery.rest_from_run(doc)
        if not math.isfinite(rest):
            return
        b = getattr(self.runner, "batt", None)
        if b is None:
            b = {"start": rest, "last": rest, "asked": False, "swaps": 0, "low_runs": 0}
            try:
                self.runner.batt = b
            except AttributeError:
                return
        if rest - b["last"] >= BATT_BACK_V and b["asked"]:
            b.update(start=rest, asked=False, swaps=b["swaps"] + 1)
        b["last"] = rest
        dropped = b["start"] - rest >= BATT_DROP_V
        if rest >= BATT_REST_MIN_V and not dropped:
            return
        b["low_runs"] += 1
        if b["asked"]:
            return
        b["asked"] = True
        want = {k: v for k, v in (self.runner.gains() or {}).items()
                if k.startswith(self.TUNED) and isinstance(v, (int, float))}
        notes = getattr(self, "notes", None)
        if notes is not None:
            notes.append(f"Round {self.round + 1}: the battery read {rest:.1f} V before the run"
                         + (f" ({b['start']:.1f} V when the tune began)" if dropped else "")
                         + "; rounds on a tired battery score unevenly.")
        msg = (f"Paused: the battery reads {rest:.1f} V before a run"
               + (f", down from {b['start']:.1f} V" if dropped else "")
               + ". The same gains score unevenly on a tired battery, and the tune would chase that. Put in a "
               "charged battery (the robot restarts: connect, and set where it is), then press Continue. "
               "Continue also carries on with this battery.")
        self.state, self.message = "paused", msg
        self._hold()
        if not self._stop:
            self._ready(want)


class AutoTune(_Loop):
    """One tune of one loop. ``runner`` runs a test and applies gains (:class:`RobotRunner`, or
    :class:`PracticeRunner` for practice and the tests)."""

    def __init__(self, runner, loop, max_rounds=POD_MAX_ROUNDS, log=None, check_every=CHECK_EVERY, repeats=1,
                 explore=False, ff_first=False, method="advice", levels=None, ff_needed=False, until_met=False,
                 use_prior=False, ff_adapt=False):
        if loop not in TESTS:
            raise ValueError("The auto-tuner tunes steer or drive.")
        # Decision 414: keep going until every goal is met, with no question every few rounds.
        self.until_met = bool(until_met)
        if self.until_met:
            max_rounds, check_every = max(max_rounds, UNTIL_MAX_ROUNDS), 0
        self._init_loop(runner, max_rounds)
        # Decision 402: a drive PID is never tuned on a feedforward nobody measured (set for a real robot).
        self.ff_needed = bool(ff_needed) and loop == "drive"
        self.use_prior = bool(use_prior)   # decision 405
        self.prior_runs = 0
        # Decisions 266 and 268 (Stuart 12-07): each round runs every driving level asked for (gentle, normal,
        # flat out), ``repeats`` runs at each, and is judged level by level (_judge). None: one run of
        # the test as it always ran (normal, no level sent).
        self.levels = LV.parse(levels) if levels is not None else (LV.NORMAL,)
        self.leveled = levels is not None
        self.level_now = None
        self.loop, self.log = loop, log
        self.check_every, self._checked = check_every, 0
        # Decision 180, the second method: each round runs the same gains this many times and is
        # judged on them together (typical()), so one noisy run can't steer the tune.
        self.repeats = max(1, min(MAX_REPEATS, int(repeats or 1)))
        self.explore = bool(explore)   # decision 182: a coarse spread around the start first
        self.round_s = []              # decision 216: how long each round took, for "about N min left"
        self._explored_at = None       # decision 229: the round the spread ended (0 without one)
        # Decision 228 (Stuart 12-05: "do both PID and feedforward in 1 test? PIDF"): a drive tune on the
        # floor measures every pod's feedforward first (round 1), then tunes the PID on top of it; Save
        # writes both. On blocks the wheels carry nothing, so no feedforward comes out: PID only.
        self.ff_first = bool(ff_first) and loop == "drive"
        self.ff_adapt = bool(ff_adapt)   # decision 453: fewer feedforward runs when they agree (off unless asked)
        # Decision 255 (Stuart 12-05: "is there a better algorithm"): "smart" = the model's suggestion first,
        # then a Bayesian search on the real cost, noise averaged; "advice" = the advisor's rules (as before).
        self.method = method if method in ("smart", "advice") else "advice"
        if self.method == "smart":
            self.explore = False   # the model and the search replace the coarse spread
        # Decision 236 (Stuart 12-05: "the feedforward test is always running the drive speed test"): on
        # blocks it measures too, each free wheel's kS and kV, applied live so the PID is tuned on a
        # feedforward that matches the wheels as they sit; Save keeps the PID only (blocks numbers are
        # never kept by accident).
        self.ff_on_blocks = False
        self.pods = [Pod(m) for m in runner.modules()]
        self.notes = []           # what it did beyond each pod's own changes
        self.shared_seen = set()
        self.asking = False       # paused on the every-few-rounds question (not on a let-go deadman)
        self._check_then_end = False # decision 392: the answer was "check the best gains and end"
        self.check_left = 0       # decision 392: check rounds still to run at the end

    def to_json(self):
        return {"loop": self.loop, "state": self.state, "message": self.message, "round": self.round, "notes": self.notes,
                "levels": list(self.levels) if self.leveled else None, "level_now": self.level_now,
                "max_rounds": self.max_rounds, "check_every": self.check_every, "repeats": self.repeats,
                "explore": self.explore, "ff_first": self.ff_first, "ff_on_blocks": self.ff_on_blocks, "method": self.method,
                "until_met": self.until_met, "prior_runs": self.prior_runs, "ff_adapt": self.ff_adapt,
                "can_check": self.state == "paused" and self.asking and self.method == "smart",
                **self.progress(),
                "changes": self.changes(), "problems": self.problems(),
                "pods": [p.to_json() for p in self.pods],
                "best_gains": self.best_gains()}

    def progress(self):
        """Decision 216 (Stuart 12-05: "I'm not sure what cycle I'm on and how long it needs"): what the
        tuner is doing now and how much is left. ``phase`` is "explore" (the spread first: ``explore_left``
        of ``explore_total`` rounds still to run), "advice" or "search" (until every pod meets its goals:
        no count, it asks again at round ``next_check``); ``round_s`` is a typical round's seconds so far."""
        tuning = [p for p in self.pods if p.status == "tuning"]
        modes = {p.mode for p in tuning}
        phase = ("check" if self.check_left else "explore" if "explore" in modes else "search" if "search" in modes
                 else "noise" if self.method == "smart" and tuning and all(p.seed is None for p in tuning) and self.round
                 else "smart" if self.method == "smart" else "advice")
        left = max((len(p.grid) for p in tuning if p.mode == "explore"), default=0)
        total = getattr(self, "explore_total", 0) if self.explore else 0
        secs = sorted(self.round_s[-5:])
        # Decision 229: the question counts from the spread's end (never during it).
        base = self._explored_at if self._explored_at is not None else (total if phase == "explore" else 0)
        nxt = (base + ((max(0, self.round - base) // self.check_every) + 1) * self.check_every
               if self.check_every else None)
        return {"phase": phase, "explore_left": left, "explore_total": total, "next_check": nxt,
                "check_left": self.check_left, "check_total": CHECK_ROUNDS,
                "round_s": round(secs[len(secs) // 2], 1) if secs else None}

    def mine(self, pod):
        """The gain names this tune changes for a pod: its own PID for this loop (and, for drive, its
        feedforward). Only these are recorded, put back and saved."""
        return (f"Pod/{pod}/{LOOP_KEY[self.loop]}/",) + ((f"FF/{pod}/",) if self.loop == "drive" else ())

    def best_gains(self):
        """Each pod's own gains from its best round: what Save gains would write."""
        out = {}
        for p in self.pods:
            if p.best:
                out.update(p.best["gains"])
        return out

    # ------------------------------------------------------------------ the loop
    SIM_WORDS = "the simulator's wheels ignore these gains, so there is nothing to search"

    def _sim_round(self, test):
        """Decision 637: one round in the simulator, and no search. Its wheels run on its own controllers:
        202 runs on three simulators moved kP up to seven times over, and nothing changed."""
        gains = self.runner.gains()
        began = time.monotonic()
        docs = self._round_runs(test, gains)
        if docs is not None and not self._stop:
            for p in self.pods:
                p.best = self._record(p, docs, gains)[0]
                p.best["advice"] = None
                p.status, p.reason = "stopped", "One round: " + self.SIM_WORDS + "."
            self.round += 1
            self.round_s.append(time.monotonic() - began)
        if self.state != "stopped":
            self.state = "stopped" if self._stop else "finished"
            if not self._stop:
                self.message = ("Finished after one round: " + self.SIM_WORDS + ", and no gain was changed. To watch a tune "
                                "search, run it on the practice pods; the robot's own tune runs on the robot.")

    def run(self):
        test = TESTS[self.loop]
        if _in_sim(self.runner):
            self._sim_round(test)
            return
        ff_done = False
        if self.explore:
            self._plan_explore(self.runner.gains())
        if self.ff_needed and not self.ff_first and not ff_measured(self.runner.gains()):
            # Decision 402 (Black team 12-05: 44 drive runs moved kP on a default kV 17% off; no change beat luck).
            self.ff_first = True
            self.notes.append("No feedforward had been measured on this robot (no wheel has a kS), so it is measured "
                              "first: a PID tuned on a default kV is fitted to the wrong feedforward.")
        if self.ff_first:
            # Decision 248 (Stuart 12-05: "it only ran the feed forward test once"): the 12-run stage, each
            # wheel's median, in this tune's own rounds and pauses.
            self.ff_on_blocks = not self.runner.on_floor()
            ff = FeedforwardTune(self.runner, runs=FF_RUNS, adapt=self.ff_adapt)
            ff._test = self._test
            self.ff_stage = ff
            ff.run()
            self.ff_found = ff.problems()
            if ff.settled_at:
                self.notes.append(ff.settled_note())
            for p in self.pods:
                got = [q for q in ff.pods if q.best and (q.name == p.name or p.name == SharedTune.ALL)]
                if got:
                    p.rounds.append({"round": self.round + 1, "gains": {}, "score": None, "cost": None, "run": None,
                                     "advice": ("Feedforward on blocks, live only: " if self.ff_on_blocks else "Feedforward measured: ")
                                     + ", ".join(f"{k.split('/')[-2]} {k.split('/')[-1]} {v:.3g}" for q in got
                                                 for k, v in q.best["gains"].items() if k.endswith("/kV"))
                                     + f" (median of {ff.round} runs)"})
            if getattr(ff, "part_stop", None):
                for p in self.pods:
                    p.status, p.reason = "stopped", "Needs a person: a feedforward run was stopped part-way."
                self.state, self.message = "stopped", ff.message
                return
            if self._stop:
                self.state = "stopped"
                return
            if not any(q.best for q in ff.pods):
                # Decision 402: with no feedforward to tune on, the PID rounds would only fit the default kV.
                cut = self.stopped_run or ff.stopped_run
                why = (f"a run was stopped: {str(cut[1])[:120]}" if cut and cut[1] else
                       ff.message if ff.state == "stopped" and ff.message else "no wheel gave a feedforward fit")
                for p in self.pods:
                    p.status, p.reason = "stopped", f"Needs a person: the feedforward wasn't measured ({why})."
                self.state, self.message = "stopped", (
                    f"Stopped before the PID: the feedforward wasn't measured ({why}). Fix that and start again; a "
                    "PID tuned on a default kV is fitted to the wrong feedforward.")
                return
            self.notes.append(("On blocks: each free wheel's kS and kV, the median of %d runs, live only; the PID is tuned "
                               "on them. Save keeps the PID." if self.ff_on_blocks else
                               "Each wheel's kS, kV and kA, the median of %d runs; the PID is tuned on top, and Save "
                               "writes both.") % ff.round)
        if self.use_prior and self.method == "smart":
            self._load_prior(test)   # decision 405
        while not self._stop and any(p.status == "tuning" for p in self.pods):
            if self.round >= self.max_rounds:
                for p in self.pods:
                    if p.status == "tuning":
                        p.status, p.reason = "stopped", f"{self.max_rounds} rounds without meeting every goal." + self._missed(p)
                break
            if self.until_met:
                # Decision 414: a pod that has stopped getting closer ends, saying what it still misses.
                for p in self.pods:
                    if p.status == "tuning" and p.low is not None and self.round - p.low_round >= UNTIL_STALL:
                        p.status, p.reason = "stopped", (f"{UNTIL_STALL} rounds without getting closer: this is as near "
                                                         "as these gains bring it." + self._missed(p))
                if not any(p.status == "tuning" for p in self.pods):
                    break
            # Decision 229 (Stuart 12-05: "with doing the discovery for 9+ rounds can we remove the 5x cycle
            # watch"): the spread runs straight through; the every-few-rounds question counts from its end.
            exploring = any(p.status == "tuning" and p.mode == "explore" for p in self.pods)
            if not exploring and self._explored_at is None:
                self._explored_at = self.round
            since = self.round - (self._explored_at or 0)
            if (self.check_every and not exploring and since and since % self.check_every == 0
                    and self._checked != self.round):
                # Decision 180: every few rounds a person says whether to go on. Stop ends it on each
                # pod's best gains, as at any other stop.
                self._checked = self.round
                done = sum(p.status == "done" for p in self.pods)
                # Decision 653: the person asked whether to go on is told when nothing has got closer since
                # they were last asked ("closer" as decision 414 counts it: lower by more than a round's noise).
                tuning = [p for p in self.pods if p.status == "tuning"]
                flat = [self.round - p.low_round - 1 for p in tuning
                        if p.low is not None and p.low_round < self.round - self.check_every]
                stuck = "" if not tuning or len(flat) < len(tuning) else (
                    f" {'It hasn' + chr(39) + 't' if len(tuning) == 1 else 'None still tuning has'} got closer in the last "
                    f"{min(flat)} rounds: more rounds are unlikely to help."
                    + (self._collide(tuning[0]) if len(tuning) == 1 else ""))   # decision 659: and why
                self.state, self.message = "paused", (
                    f"{self.round} rounds done: {self._met_words(done)}.{stuck} Continue for "
                    f"{self.check_every} more rounds, or Stop: every pod goes back to its best gains."
                    + (f" Check and finish runs the best gains against the starting ones, {CHECK_ROUNDS} rounds, "
                       "then ends." if self.method == "smart" else ""))
                self.asking = True
                self._hold()
                self.asking = False
                if self._stop:
                    break
                if self._check_then_end:
                    for p in self.pods:
                        if p.status == "tuning":
                            p.status, p.reason = "stopped", f"Stopped by you after {self.round} rounds."
                    break
            gains = self.runner.gains()
            began = time.monotonic()
            want_ff = [p for p in self.pods if p.status == "tuning" and p.want_ff]
            if want_ff:
                changes = self._feedforward(want_ff, gains, ff_done)
                ff_done = True
            else:
                docs = self._round_runs(test, gains)
                if docs is None:
                    break
                changes = {}
                for p in self.pods:
                    if p.status == "tuning":
                        p.shared = None
                        changes.update(self._judge(p, docs if len(docs) > 1 else docs[0], gains) or {})
                changes.update(self._shared(gains))
            if self._stop or self.state == "stopped":
                break
            self.round += 1
            self.round_s.append(time.monotonic() - began)
            if changes:
                self.runner.apply(changes, f"Auto-tune {self.loop}, round {self.round}")
        if self.method == "smart":
            if not self._stop and self.state != "stopped":
                self._check_winners(test)
            for p in self.pods:
                self._decide(p)
        self._put_back_best()
        if self.until_met:
            for p in self.pods:   # decision 414: however a pod ended short, it says what it still misses
                if p.status == "stopped" and p.reason and "Still missed" not in p.reason:
                    p.reason += self._missed(p)
        if self.state != "stopped":
            done = sum(p.status == "done" for p in self.pods)
            kept = sum((p.verdict or {}).get("kept") == "start" for p in self.pods)
            self.state = "stopped" if self._stop else "finished"
            self.message = self.message if self._stop else self._finished(done, kept)

    def _met_words(self, done):
        return f"{done} of {len(self.pods)} pods meet every goal"

    def _saves(self):
        """Decision 641: what Save does with them: nothing on the practice pods."""
        return ("these are the practice pods' gains, not the robot's: nothing to save." if isinstance(getattr(self, "runner", None), PracticeRunner)
                else "Save gains writes them to the robot's files.")

    def _finished(self, done, kept):
        return (f"Finished: {self._met_words(done)}. "
                + (f"{kept} of {len(self.pods)} kept the gains it started on: nothing beat them by more than the "
                   "noise. " if kept else "")
                + "Each pod is back on its best gains; " + self._saves())

    def _missed(self, p):
        """Decision 414: the goals a pod's best round still misses, as words for its reason."""
        goals = [g for g in ((p.best or {}).get("goals") or []) if not g[3]]
        if not goals:
            return ""

        def num(v, unit):
            if not isinstance(v, (int, float)) or not math.isfinite(v):
                return "never"
            return f"{v * 1000:.0f} ms" if unit == "s" and abs(v) < 1 else f"{v:.3g}" + (" s" if unit == "s" else "")
        return " Still missed at its best: " + "; ".join(
            f"{g[0]} {num(g[1], g[5] if len(g) > 5 else None)} (goal {num(g[2], g[5] if len(g) > 5 else None)})" for g in goals) + "." + self._collide(p)

    LEVEL_WORDS = {LV.GENTLE: " in gentle driving", LV.NORMAL: " in normal driving", LV.FLAT_OUT: " flat out"}

    def _collide(self, p):
        """Decision 659 (a practice steering tune at the robots' 0.25 s ramp ran all 40 rounds, 120 runs, and
        ended "doesn't meet every goal" with no reason: gains quick enough for a 45-90 degree move went past
        on the flat-out swing, and gains that held the swing were too slow). What no gains this tune tried
        did together, as words after what its best round still misses: each round that met those goals,
        against the goal every one of them missed instead. "" when a round met the lot (no trade is shown),
        when the misses are beyond the gains anyway (decision 655), or with too few rounds to say."""
        if p.beyond >= CONFIRM_ROUNDS:
            return ""

        def groups(e):
            return e.get("levels") or [{"level": None, "goals": e.get("goals") or []}]

        def missed(e):
            order = sorted(groups(e), key=lambda q: q.get("score") if isinstance(q.get("score"), (int, float)) else -1)
            return [(q["level"], g[0]) for q in order for g in q["goals"] if not g[3]]

        best = p.best or {}
        want = missed(best)
        rounds = [e for e in p.rounds if not e.get("mixed") and not e.get("clipped") and (e.get("levels") or e.get("goals"))]
        if not want or len(rounds) < 3:
            return ""
        many = len(groups(best)) > 1

        def words(keys):
            by = {}
            for lv, name in keys:
                by.setdefault(lv, []).append(name.split(" (")[0])
            return ", and ".join(" and ".join(names) + (self.LEVEL_WORDS.get(lv, "") if many else "") for lv, names in by.items())

        def met(e, keys):
            have = {(q["level"], g[0]): g[3] for q in groups(e) for g in q["goals"]}
            return all(have.get(k) for k in keys)

        keys, got = want, [e for e in rounds if met(e, want)]
        if not got and len(want) > 1:
            keys, got = want[:1], [e for e in rounds if met(e, want[:1])]
        if not got:
            return f" None of its {len(rounds)} rounds met {words(keys)}."
        other = [[k for k in missed(e) if k not in keys] for e in got]
        if not all(other):
            return ""
        common = [k for k in other[0] if all(k in o for o in other)]
        if common:
            tail = f"missed {words(common[:2])}"
        else:
            count = {}
            for o in other:
                for k in o:
                    count[k] = count.get(k, 0) + 1
            k = max(count, key=count.get)
            tail = f"missed another goal, most often {words([k])} ({count[k]} of {len(got)})"
        lead = "the one round that met" if len(got) == 1 else f"each of the {len(got)} rounds that met"
        out = f" Nothing it tried did both: {lead} {words(keys)} {tail}."
        g = self.runner.gains() or {}
        ramp = g.get("Steer/RampS") or 0.0
        if self.loop == "steer" and ramp >= 0.1:
            # The advisor's own words for it (steer.ramp_lag): the ramp is the steadiest found, not a rule.
            out += (f" The {ramp:.2f} s steering ramp is part of that trade: a lower one may line up faster. Try it "
                    "live, watch for jitter, and keep it only if the wheels stay steady.")
        return out

    @staticmethod
    def _beyond(reps):
        """Decision 655: ``[(goal, why)]`` when every goal a round's runs still miss is one the advisor lays
        on something other than this tune's gains (the goal's ``beyond``); None when any miss is the gains'."""
        out = {}
        for r in reps:
            if (r.get("score") or 0) >= 100 or (r.get("next") and r["next"]["action"]["type"] == "save") or r.get("limited"):
                continue
            missed = [t for t in r.get("targets") or [] if not t.get("met")]
            if not missed or not all(t.get("beyond") for t in missed):
                return None
            out.update({t["name"]: t["beyond"] for t in missed})
        return list(out.items()) or None

    def _load_prior(self, test):
        """Decision 405: this robot's earlier runs of ``test`` (same place, every setting the search doesn't
        move the same), scored as today's rounds are, into each pod's ``prior`` for the search to count as
        tried. A runner with none to give (practice, the tests) leaves it empty."""
        read = getattr(self.runner, "prior_runs", None)
        if not read:
            return
        gains = self.runner.gains()
        try:
            docs = read(test)
        except Exception as e:  # noqa: BLE001 - earlier runs are a help, never a reason to stop
            self.notes.append(f"Earlier runs weren't read ({str(e)[:80]}); searching from this tune's own rounds.")
            return
        L = LOOP_KEY[self.loop] + "/"
        fixed = [k for k in gains if (k.startswith(L) and k.split("/", 1)[1] not in ("kP", "kI", "kD"))
                 or (self.loop == "drive" and k.startswith("FF/"))]
        ctx = self.runner.context(self.loop)
        used = 0
        for doc in docs:
            if self._stop:
                return
            then = doc.get("gains") or {}
            if any(not _close(then.get(k), gains.get(k)) for k in fixed) or (doc.get("args") or {}).get("level") not in (None, LV.NORMAL):
                continue
            took = False
            for p in self.pods:
                keys = self._search_keys(p, gains)
                mine, g = self._view(p, doc, then)
                if not keys or any(not isinstance(then.get(k), (int, float)) or then[k] <= 0 for k in keys):
                    continue
                if not self._same_other(p, keys, then, gains):
                    continue   # decision 640: a run with a kI this tune has none of says nothing of these gains
                try:
                    rep = advisor.analyze(mine, g, **ctx)
                except Exception:  # noqa: BLE001 - one unreadable run is skipped
                    continue
                if isinstance(rep.get("cost"), (int, float)) and not rep.get("mixed") and not _clipped(mine):
                    p.prior.append(({k: then[k] for k in keys}, rep["cost"]))
                    took = True
            used += took
            self.message = f"Reading this robot's earlier runs: {used} so far."
        self.prior_runs = used
        if used:
            self.notes.append(f"Starts from {used} earlier run{'' if used == 1 else 's'} on this robot (same place, same other "
                              "settings): the search counts them as tried, and its winner is still run again here "
                              "against the starting gains.")

    def _round_runs(self, test, gains, why=""):
        """One round's runs (every driving level, each ``repeats`` times), or None when it was stopped."""
        docs = []
        for lv in self.levels:
            self.level_now = lv if self.leveled else None
            for i in range(self.repeats):
                what = (f"{test} on every pod" + why + (f", {LV.word(lv).lower()}" if self.leveled else "")
                        + (f", run {i + 1} of {self.repeats}" if self.repeats > 1 else ""))
                d = self._test(test, what, LV.args_for(test, lv) if self.leveled else None)
                if d is None:
                    self.level_now = None
                    return None
                quiet = advisor.pods_frozen(d)
                if quiet:
                    # Decision 607: a pod the robot stopped hearing from scores nothing, and the search would go on
                    # to its last round. Nothing more runs until a person has looked at it.
                    self.level_now = None
                    self.state, self.message = "stopped", f"Stopped: {quiet['title']}. {quiet['why']}"
                    bad = quiet["part"] if isinstance(quiet["part"], list) else [quiet["part"]]
                    for p in self.pods:
                        if p.status == "tuning":
                            p.status, p.reason = "stopped", ("Needs a person: it stopped reporting during the test." if p.name in bad
                                                             else f"Stopped because {', '.join(bad)} stopped reporting.")
                    return None
                docs.append(dict(d, gains=gains, _level=lv) if self.leveled else dict(d, gains=gains))
        self.level_now = None
        return docs

    # ------------------------------------------------------------------ decision 392: is it really better?
    def _check_winners(self, test):
        """The best gains again, against the starting ones: winner, start, start, winner, so a battery
        running down weighs on both alike. A search picks the lowest of many noisy rounds, so the round
        that won it was partly luck; only runs made after the pick say what the gains are worth. A pod
        that met every goal several rounds in a row has had its reruns. Runs that repeat exactly (the
        practice pods) have no luck in them to check."""
        todo = []
        for p in self.pods:
            got, noise = p.pick(), p.noise()
            if p.status == "done" or not got or (noise and noise[0] < 1e-9) or p.starts and p.repeats_exactly():
                continue
            start = p.history[0][0]
            if any(abs(got[0][k] - start[k]) > 1e-9 * max(1.0, abs(start[k])) for k in start):
                p.check = {"winner": dict(got[0]), "start": dict(start), "costs": {"winner": [], "start": []}}
                todo.append(p)
        if not todo:
            return
        order = ("winner", "start", "start", "winner")[:CHECK_ROUNDS]
        for i, which in enumerate(order):
            self.check_left = len(order) - i
            now = self.runner.gains()
            want = {k: v for p in todo for k, v in p.check[which].items() if now.get(k) != v}
            if want:
                self.runner.apply(want, f"Auto-tune {self.loop}: check, the {'best' if which == 'winner' else 'starting'} gains")
            gains = self.runner.gains()
            began = time.monotonic()
            docs = self._round_runs(test, gains, f", check {i + 1} of {len(order)} ({'best' if which == 'winner' else 'starting'} gains)")
            if docs is None:
                break
            for p in todo:
                entry, cost = self._record(p, docs, gains)[:2]
                entry["check"] = which
                entry["advice"] = f"Check {i + 1} of {len(order)}: the {'best' if which == 'winner' else 'starting'} gains again"
                self._remember(p, gains, cost, entry)
                if cost is not None:
                    p.check["costs"][which].append(cost)
            self.round += 1
            self.round_s.append(time.monotonic() - began)
        self.check_left = 0

    def _decide(self, p):
        """What a smart tune keeps for a pod, and why: ``verdict`` = {result, kept, text, ...}. Better only
        when its reruns beat the starting gains by more than the measured noise allows (95%); otherwise
        the starting gains stay, unless the new ones meet every goal."""
        counted = [h for h in p.history if h[1] is not None]
        if not counted:
            return
        start = p.history[0][0]
        olds = [h[1] for h in counted if h[0] == start]
        noise = p.noise()
        same = lambda g: all(abs(g[k] - start[k]) <= 1e-9 * max(1.0, abs(start[k])) for k in start)  # noqa: E731
        pick, entry = p.pick()
        out = {"noise": noise[0] if noise else None, "kept": "new"}
        if p.status == "done" and p.met_gains:
            pick, entry = p.met_gains
            news = p.met_costs[1:]       # the first was the pick; the rest are its reruns
        else:
            check = p.check
            news = check["costs"]["winner"] if check else []
            if check:
                pick = check["winner"]
                entry = next(h[2] for h in counted if h[0] == pick)
        if same(pick):
            out.update(result="start", kept="start", text="The starting gains meet every goal: kept." if p.status == "done"
                       else "Nothing it tried looked better than the starting gains: kept.")
        elif news and olds and noise and (p.status == "done" or p.check["costs"]["start"]):
            diff, margin = optimize.compare(news, olds, noise)
            out.update(start=sum(olds) / len(olds), new=sum(news) / len(news), margin=margin, runs=[len(news), len(olds)])
            nums = (f"cost {out['new']:.3g} over {len(news)} rerun{'' if len(news) == 1 else 's'} against {out['start']:.3g} "
                    f"over {len(olds)}; {margin:.2g} apart is what luck alone can do")
            if diff < -margin:
                out.update(result="better", text=f"Better than the starting gains: {nums}.")
            elif p.status == "done":
                out.update(result="same", text=f"Meets every goal, but no clear gain over the starting gains: {nums}.")
            else:
                pick, entry = start, next(h[2] for h in counted if h[0] == start)
                out.update(result="worse" if diff > margin else "same", kept="start", text=(
                    f"Worse than the starting gains when run again: {nums}. The starting gains are kept." if diff > margin
                    else f"No clear gain over the starting gains: {nums}. The starting gains are kept."))
        elif noise and noise[0] < 1e-9 or p.repeats_exactly():
            out.update(result="better", text="Better than the starting gains: every run here repeats exactly, so there is no luck in it.")
        else:
            out.update(result="unchecked", text="Not checked: it ended before the best gains were run again against the starting ones, "
                       "so part of its score may be luck.")
        p.verdict, p.best, p.keep = out, entry, dict(pick)

    def _remember(self, p, gains, cost, entry):
        """One round into the search's history, and the best so far by its estimate, not the luckiest round."""
        keys = list(p.history[0][0]) if p.history else self._search_keys(p, gains)
        if not keys:
            return None
        cur = {k: gains[k] for k in keys}
        p.history.append((cur, cost, entry))
        got = p.pick()
        if got:
            p.best = got[1]
        return cur

    def _record(self, p, doc, gains):
        """One round of one pod, scored and recorded: ``(entry, cost, reps, docs, i, rep, normal)``, ``cost``
        None when the round doesn't count. ``doc`` is one run, or (repeat and average) a list of runs of
        the same gains, judged together by :func:`typical`."""
        docs = doc if isinstance(doc, list) else [doc]
        reps = []
        for d in docs:
            mine, g = self._view(p, d, gains)
            reps.append(advisor.analyze(mine, g, tried=p.tried, **self.runner.context(self.loop)))
        # Decision 268: the runs of each driving level are judged together (typical()), each level on its own
        # goals (decision 269); the round's cost is the levels' mean, its score theirs (99 at most until every
        # level meets every goal), and its advice comes from the level that scored worst - the way it drives
        # worst is the one to fix next. One level (or none): as before.
        groups = {}
        for k, d in enumerate(docs):
            groups.setdefault(d.get("_level"), []).append(k)
        per = []
        for lv in sorted(groups, key=lambda x: -1 if x is None else x):
            idx = groups[lv]
            j, c, s = typical([reps[k] for k in idx])
            per.append({"level": lv, "idx": idx, "i": idx[j], "cost": c, "score": s})
        if len(per) == 1:
            i, cost, score = per[0]["i"], per[0]["cost"], per[0]["score"]
        else:
            order = {LV.NORMAL: 0, LV.GENTLE: 1, LV.FLAT_OUT: 2}
            worst = min(per, key=lambda q: (q["score"] if isinstance(q["score"], (int, float)) else -1, order.get(q["level"], 3)))
            i = worst["i"]
            costs = [q["cost"] for q in per]
            cost = (sum(costs) / len(costs)) if all(isinstance(c, (int, float)) for c in costs) else None
            score = LV.combine([q["score"] for q in per])
        rep = reps[i]
        normal = next((q for q in per if q["level"] in (None, LV.NORMAL)), per[0])
        probe = reps[normal["i"]].get("probe") or rep.get("probe")
        if probe:
            p.tried.append(probe)   # this pod's kP so far: the advice brackets kP with them
        nxt = rep.get("next")
        entry = {"round": self.round + 1, "gains": {k: v for k, v in gains.items() if k.startswith(self.mine(p.name))},
                 "score": score, "cost": cost, "advice": nxt["title"] if nxt else None,
                 "run": docs[i].get("_run")}
        if len(reps) > 1:
            entry["costs"] = [r.get("cost") for r in reps]   # the spread: how noisy this round was
            entry["scores"] = [r.get("score") for r in reps]
        # Decision 261: each goal of the typical run, so the page can say how the score was earned.
        entry["goals"] = goals_of(rep)
        if per[0]["level"] is not None:
            # Decision 268: each level's own result, for the round's card: its score, its runs' scores, its goals.
            entry["levels"] = [{"level": q["level"], "score": q["score"], "cost": q["cost"],
                                "scores": [reps[k].get("score") for k in q["idx"]],
                                "goals": goals_of(reps[q["i"]]), "run": docs[q["i"]].get("_run")} for q in per]
            if len(per) > 1:
                entry["advice_level"] = rep.get("level", per[0]["level"])
        p.rounds.append(entry)
        if self.log:
            self.log(p.name, entry)
        # Decision 184: a round where the pods ran different gains is no measure of the gains recorded
        # for it: it is never the best and no stall; its advice (every pod on the shared gains) is taken.
        if any(r.get("mixed") for r in reps):
            entry["mixed"] = True
            cost = None
        # Decision 254 (Stuart 12-05: "battery compensation ... affects the score a bit"): a round whose
        # command asked for more than the sagging battery could give was clipped; its score is the
        # battery's, not the gains'. It never counts as a best nor steers the search.
        if any(d.get("_level") != LV.FLAT_OUT and _clipped(self._view(p, d, gains)[0]) for d in docs):
            entry["clipped"] = True
            entry["advice"] = (entry.get("advice") or "") + " (clipped: the battery couldn't give what it asked; not counted)"
            cost = None
        if cost is not None:
            # Decision 392: the runs inside the round say how far its average can be off.
            var = dof = 0
            for q in per:
                cs = [reps[k]["cost"] for k in q["idx"] if isinstance(reps[k].get("cost"), (int, float))]
                if len(cs) > 1:
                    m = sum(cs) / len(cs)
                    var += sum((c - m) ** 2 for c in cs) / (len(cs) - 1) / len(cs)
                    dof += len(cs) - 1
            if dof:
                p.within.append((var / len(per) ** 2, dof))
        return entry, cost, reps, docs, i, rep, normal

    def _judge(self, p, doc, gains):
        """One pod's report, recorded; returns the change to make for it, or None."""
        entry, cost, reps, docs, i, rep, normal = self._record(p, doc, gains)
        nxt = rep.get("next")
        cur = self._remember(p, gains, cost, entry) if self.method == "smart" else None
        if cost is not None:
            # Decision 414: "closer" is lower by more than a round's own noise (2% where it isn't measured).
            noise = p.noise_sd() if self.method == "smart" else None
            if p.low is None or cost < p.low - max(noise or 0.0, 0.02 * abs(p.low)):
                p.low, p.low_round = cost, self.round
        improved = cost is not None and (p.best is None or cost < p.best["cost"])
        if self.method == "smart":
            improved = False   # its best is the search's estimate (_remember), not the lowest single round
        if improved:
            p.best, p.stalls = entry, 0
        elif cost is not None:
            p.stalls += 1
        # Every goal met in every run of the round, not just a lucky one. Decision 249 (Stuart 12-05: "it only
        # ran ... the drive train speed once"): and on CONFIRM_ROUNDS rounds in a row, the same gains each
        # time, before the pod is done: one good round can be luck.
        if all((r.get("score") or 0) >= 100 or (r.get("next") and r["next"]["action"]["type"] == "save") or r.get("limited")
               for r in reps):
            p.met, p.beyond = p.met + 1, 0
            if cur:
                p.met_gains = (cur, entry)
                p.met_costs = (p.met_costs if p.met > 1 else []) + ([cost] if cost is not None else [])
            if p.met >= CONFIRM_ROUNDS:
                p.status, p.reason = "done", f"Meets every goal, {p.met} rounds in a row."
            else:
                entry["advice"] = f"Every goal met: the same gains again to confirm ({p.met} of {CONFIRM_ROUNDS})"
            return None
        p.met = 0
        # Decision 655 (found on the practice floor: a drive tune with the robots' 0.25 s ramp met every goal
        # but flat out's response delay, which the ramp sets, and spent all 12 rounds on it): when all a
        # round still misses is what the advisor lays on something this tune doesn't change, the same gains
        # run again to confirm, as a round that meets every goal does, and then the pod ends and says so.
        left = self._beyond(reps) if self.method == "smart" and cost is not None else None
        if left:
            p.beyond += 1
            if p.beyond >= CONFIRM_ROUNDS:
                p.status, p.reason = "stopped", (
                    f"All it still misses is something {self.loop} gains don't change: "
                    + "; ".join(f"{n} ({w})" for n, w in left) + ". The run's report has the advice.")
            else:
                entry["advice"] = ("All it still misses is beyond these gains: the same gains again to confirm "
                                   f"({p.beyond} of {CONFIRM_ROUNDS})")
            return None
        p.beyond = 0
        if self.method == "smart":
            seed_docs = [docs[k] for k in normal["idx"]] + [d for k, d in enumerate(docs) if k not in normal["idx"]]
            return self._smart_next(p, gains, seed_docs, cur, entry)
        if p.mode == "explore":
            return self._explore_next(p, gains)
        if p.mode == "search":
            return self._search_next(p, improved)
        if p.stalls >= STALL:
            return self._start_search(p, f"{STALL} rounds without beating its best")
        if nxt and self.loop == "drive" and nxt["action"]["type"] == "run" and nxt["action"].get("test") == "drive_ff":
            if docs[i].get("env") == "BLOCKS":
                p.status, p.reason = "stopped", (f"Needs a person: {nxt['title']}. The feedforward is measured on the floor "
                                                 "(Field), where the wheels carry the robot: run the drive auto-tune there.")
            else:
                p.want_ff = True   # the next round measures every pod's feedforward
            return None
        if not nxt:
            return self._start_search(p, "No more advice")
        if nxt["action"]["type"] != "gains":
            p.status, p.reason = "stopped", "Needs a person: " + nxt["title"]
            return None
        values = nxt["action"]["values"]
        change = self._own(values, p.name)
        if change is not None and not all(k.startswith(self.mine(p.name)) for k in change):
            change = None   # e.g. drive advice on a steer gain: not this tune's to change
        if change is None:
            if values and all(k.startswith(LOOP_KEY[self.loop] + "/") and k.split("/", 1)[1] not in PID for k in values):
                p.shared = (dict(values), nxt["title"])   # this loop's shared setting: decided once every pod is judged
            else:
                p.status, p.reason = "stopped", "Needs a person: the advice changes a gain every pod shares (" + nxt["title"] + ")."
            return None
        key = tuple(sorted(change.items()))
        if key in p.seen and all(gains.get(k) == v for k, v in change.items()):
            return self._start_search(p, "The same advice again, with nothing left to change")
        p.seen.add(key)
        return change

    # ------------------------------------------------------------------ explore and search (decision 182)
    def _search_keys(self, p, gains):
        """The gains the explore and search steps move for a pod: this loop's kP and kD (and kI once it
        is in use), by its own names. A gain at 0 is left alone: scaling can't move it."""
        prefix = self.mine(p.name)[0]
        keys = [prefix + n for n in ("kP", "kD", "kI") if (gains.get(prefix + n) or 0) > 0]
        if self.method == "smart" and self.loop == "steer" and self._kd_asleep(p, gains):
            keys = [k for k in keys if not k.endswith("/kD")]
        return keys

    # ------------------------------------------------------------------ decision 640: a gain that starts at 0
    def _kd_asleep(self, p, gains):
        L = self.mine(p.name)[0]
        return (gains.get(L + "kD") or 0.0) < (gains.get(L + "kP") or 0.0)

    def _same_other(self, p, keys, then, now):
        """An earlier run had the kD and kI the search isn't moving as they are now (or a kD asleep in both)."""
        L = self.mine(p.name)[0]
        return all(_close(then.get(L + n), now.get(L + n))
                   or n == "kD" and self.loop == "steer" and self._kd_asleep(p, then) and self._kd_asleep(p, now)
                   for n in ("kD", "kI") if L + n not in keys)

    def _wakes(self, p, gains, keys):
        """What could be brought in beside the gains being searched, least first: ``[{gain: value}]``. Steering
        only: a speed loop's kD and kI are left out on purpose."""
        L = self.mine(p.name)[0]
        kP = gains.get(L + "kP") or 0.0
        if self.loop != "steer" or kP <= 0:
            return []
        out = []
        kd = {L + "kD": kP * WAKE_KD} if L + "kD" not in keys else {}
        if kd:
            out.append(kd)
        if L + "kI" not in keys:
            ki = {L + "kI": kP * WAKE_KI}
            if not gains.get(L + "IZone"):
                ki[L + "IZone"] = WAKE_IZONE
            out.append(dict(kd, **ki))
        return out

    def _wake(self, p, add, gains, why):
        """Adds the gains of ``add`` to the pod's search: every round so far ran without them."""
        L = self.mine(p.name)[0]
        kP = p.history[0][0].get(L + "kP") or gains[L + "kP"]
        new = [k for k in add if not k.endswith("/IZone")]
        for k in new:
            p.floors[k] = kP if k.endswith("/kD") else kP / 1000
            for g in [h[0] for h in p.history] + [h[0] for h in p.prior]:
                g.setdefault(k, gains.get(k) or 0.0)
        if L + "IZone" in add and p.izone is None:
            p.izone = (L + "IZone", gains.get(L + "IZone") or 0.0)
        self.notes.append(f"Round {self.round + 1}, {p.name}: {' and '.join(k.rsplit('/', 1)[1] for k in new)} started at or near 0, where "
                          f"scaling never moves it, so the search brings {'it' if len(new) == 1 else 'them'} in: {why}.")

    def _stalled_wake(self, p, gains):
        """The search has stopped getting closer with a gain still asleep: the one its best round's missed
        goals ask for, from that round's gains. None when nothing is asleep or nothing is missed."""
        if self.round - p.low_round < WAKE_STALL or not p.best:
            return None
        goals = [g for q in p.best.get("levels") or [p.best] for g in q.get("goals") or [] if not g[3]]
        L = self.mine(p.name)[0]
        now = dict(gains, **p.best["gains"])
        wakes = self._wakes(p, now, list(p.history[0][0]))
        if any(g[0].startswith("small-step error") for g in goals):
            wakes = [w for w in wakes if L + "kI" in w]
        else:
            wakes = [w for w in wakes if L + "kI" not in w]
        if not goals or not wakes:
            return None
        self._wake(p, wakes[0], gains, f"{WAKE_STALL} rounds got no closer without")
        return dict({k: now[k] for k in p.history[0][0]}, **wakes[0])

    # ------------------------------------------------------------------ decision 255: model, then Bayesian
    def _smart_next(self, p, gains, docs, cur, entry):
        if not cur:
            return None
        keys = list(cur)
        if p.seed is None:
            # Decision 392: the starting gains again until their spread says how noisy a round is. Rounds of
            # several runs say it at once; runs that repeat exactly have nothing to measure.
            p.starts += 1
            if p.noise() is None and p.starts < NOISE_ROUNDS and not p.repeats_exactly():
                entry["advice"] = f"The same gains again, to measure how much rounds differ ({p.starts} of {NOISE_ROUNDS})"
                return None
            if p.starts < NOISE_ROUNDS and p.own_noise() is None and p.prior_noise() is not None and not p.repeats_exactly():
                # Decision 454: the rounds on the starting gains that measuring it again would have cost.
                note = ("How much rounds differ comes from this robot's earlier runs, so the starting gains ran "
                        f"{p.starts} time{'' if p.starts == 1 else 's'} instead of {NOISE_ROUNDS}. The winner is "
                        "still run again against them here.")
                if note not in self.notes:
                    self.notes.append(note)
            p.seed, add = False, {}
            self.message = f"Round {self.round + 1}: trying gains on a model of {p.name} first (up to half a minute). Keep holding the deadman."
            try:
                p.seed = self._model_seed(p, gains, docs[0], keys) or False
                for w in self._wakes(p, gains, keys):
                    got = self._model_seed(p, gains, docs[0], keys, w)
                    if got and got["model_cost_best"] < (1 - WAKE_GAIN) * (
                            p.seed["model_cost_best"] if p.seed else got["model_cost_start"]):
                        p.seed, add = got, w
            except Exception as e:  # noqa: BLE001 - no model: the search goes on from the robot alone
                self.notes.append(f"{p.name}: no model ({str(e)[:80]}); searching on the robot alone.")
            if p.seed:
                if add:
                    self._wake(p, add, gains, "the model of this robot's steering does better with "
                               + ("it" if len([k for k in add if not k.endswith("/IZone")]) == 1 else "them"))
                    cur = dict(cur, **add)
                nxt = optimize.clamp_step(p.seed["gains"], cur)
                entry["advice"] = ("Model: " + ", ".join(f"{k.rsplit('/', 1)[1]} {v:.3g}" for k, v in nxt.items())
                                   + f" (model cost {p.seed['model_cost_start']:.2f} -> {p.seed['model_cost_best']:.2f})")
                return dict({k: v for k, v in add.items() if k not in nxt},
                            **{k: v for k, v in nxt.items() if abs(v - (gains.get(k) or 0.0)) > 1e-12 * max(1.0, abs(v))}) or None
        woken = self._stalled_wake(p, gains)
        if woken:
            entry["advice"] = "Search: " + ", ".join(f"{k.rsplit('/', 1)[1]} {v:.3g}" for k, v in woken.items())
            return {k: v for k, v in woken.items() if gains.get(k) != v}
        nxt = optimize.next_gains([(h[0], h[1]) for h in p.history]
                                  + [h for h in p.prior if set(h[0]) == set(keys)], keys, noise_sd=p.noise_sd(), floors=p.floors)
        if not nxt:
            return None
        nxt = optimize.clamp_step(nxt, cur)
        entry["advice"] = "Search: " + ", ".join(f"{k.rsplit('/', 1)[1]} {v:.3g}" for k, v in nxt.items())
        return {k: v for k, v in nxt.items() if abs(v - cur[k]) > 1e-12 * max(1.0, abs(cur[k]))} or None

    def _model_seed(self, p, gains, doc, keys, add=None):
        """The gains that do best on models fitted to this round's run, scored by the advisor (as real
        runs are), searched within x4 of now. None when no model can be fitted. ``add`` (decision 640):
        gains to bring in, searched around the values given."""
        L = LOOP_KEY[self.loop]
        names = list(self.runner.modules())
        mods = list(range(len(names))) if p.name == SharedTune.ALL else [names.index(p.name)] if p.name in names else []
        now, add = dict(gains, **(add or {})), add or {}
        keys = keys + [k for k in add if k not in keys and not k.endswith("/IZone")]
        fixed = {f"{L}/{k.rsplit('/', 1)[1]}": v for k, v in add.items() if k.endswith("/IZone")}
        suf = [k.rsplit("/", 1)[1] for k in keys]

        def as_sim(vals):
            g = dict(gains, **fixed)
            for s, v in zip(suf, vals):
                g[f"{L}/{s}"] = v
            return g
        base_vals = [now[k] for k in keys]
        g0 = dict(gains, **{f"{L}/{s}": gains.get(k) or 0.0 for s, k in zip(suf, keys)})   # what the run ran on
        ctx = {}
        for m in mods:
            c, why = optimize.context(doc, g0, module=m)
            if not c:
                raise ValueError(why)
            ctx[m] = c
        if not ctx:
            return None
        context_kw = self.runner.context(self.loop)

        def cost_of(vals):
            g = as_sim(vals)
            sim = optimize.sim_doc(ctx, doc, g)
            mine, gv = self._view(p, sim, g)
            rep = advisor.analyze(mine, gv, **context_kw)
            return rep.get("cost") if rep.get("cost") is not None else 50.0

        x0 = [math.log(max(v, 1e-12)) for v in base_vals]
        lim = math.log(4.0)

        def f(x):
            return cost_of([math.exp(min(a + lim, max(a - lim, v))) for v, a in zip(x, x0)])

        start = cost_of([gains.get(k) or 0.0 for k in keys])
        bx, bf = optimize._nelder_mead(f, x0, step=math.log(1.6), evals=optimize.SEED_EVALS)
        bx = [min(a + lim, max(a - lim, v)) for v, a in zip(bx, x0)]
        if bf >= start:
            return None
        return {"gains": {k: math.exp(v) for k, v in zip(keys, bx)}, "model_cost_start": start, "model_cost_best": bf}

    def _plan_explore(self, gains):
        """Before the first round: each pod's coarse spread around where it starts, every searched gain
        at half, the same and double (3 x 3 with kP and kD, the start itself being round 1). The best
        point of it is where the advice then starts, so a better region a few steps away isn't missed
        for the nearest dip."""
        for p in self.pods:
            keys = self._search_keys(p, gains)[:2]
            pts = [{}]
            for k in keys:
                pts = [dict(pt, **{k: gains[k] * f}) for pt in pts for f in EXPLORE_FACTORS]
            start = {k: gains[k] for k in keys}
            p.grid = [pt for pt in pts if any(abs(pt[k] - start[k]) > 1e-15 for k in keys)]
            if p.grid:
                p.mode = "explore"
        # Decision 216: the spread's rounds, the start itself being the first.
        self.explore_total = max((len(p.grid) + 1 for p in self.pods if p.grid), default=0)

    def _explore_next(self, p, gains):
        """The next point of the spread; after the last, back to the best point found for the advice."""
        n = len(p.grid)
        if p.grid:
            pt = p.grid.pop(0)
            p.rounds[-1]["advice"] = "Explore: " + ", ".join(f"{k.rsplit('/', 1)[1]} {v:.3g}" for k, v in pt.items()) + f" ({n} left)"
            return pt
        p.mode, p.stalls = "advice", 0   # the spread's worse points aren't the advice's stalls
        best = {k: v for k, v in p.best["gains"].items() if k in self._search_keys(p, p.best["gains"])} if p.best else {}
        self.notes.append(f"Round {self.round + 1}, {p.name}: the spread's best was round {p.best['round'] if p.best else '?'}; "
                          "the advice goes on from there.")
        p.rounds[-1]["advice"] = f"Back to round {p.best['round']}'s gains, the spread's best" if p.best else None
        return {k: v for k, v in best.items() if gains.get(k) != v} or None

    def _start_search(self, p, why):
        """The advice stopped helping: search from the best round instead of stopping (Stuart 12-03:
        "if it gets worse, go the other way from the best and see if we can't make it better")."""
        if p.best is None or not self._search_keys(p, p.best["gains"]):
            p.status, p.reason = "stopped", why + "."
            return None
        p.mode, p.search = "search", {"step": SEARCH_STEP, "tried": set(), "last": None}
        self.notes.append(f"Round {self.round + 1}, {p.name}: {why}. Searching from round {p.best['round']}'s gains: "
                          "each gain up and down, smaller steps when neither way helps.")
        return self._search_next(p, False)

    def _search_next(self, p, improved):
        """Compass search around the best round: one gain, one way, a step at a time. A step that
        beats the best is taken again (and its way back is skipped); when no gain helps either way
        the step shrinks, and when it is down to SEARCH_MIN_STEP the pod stops on its best."""
        s, best = p.search, p.best["gains"]
        keys = self._search_keys(p, best)
        if improved and s["last"]:
            k, d = s["last"]
            s["tried"] = {(k, -d)}
            move = (k, d)
        else:
            if s["last"]:
                s["tried"].add(s["last"])
            move = None
            while move is None:
                left = [(k, d) for k in keys for d in (1, -1) if (k, d) not in s["tried"]]
                if left:
                    move = left[0]
                    break
                s["step"], s["tried"] = math.sqrt(s["step"]), set()
                if s["step"] < SEARCH_MIN_STEP:
                    p.status, p.reason = "stopped", (f"Searched each gain both ways down to {100 * (SEARCH_MIN_STEP - 1):.0f}% steps: "
                                                     f"nothing beats round {p.best['round']}. Back on its gains.")
                    return None
        s["last"] = move
        k, d = move
        change = {kk: best[kk] for kk in keys}
        change[k] = best[k] * s["step"] ** d
        p.rounds[-1]["advice"] = (f"Search: {k.rsplit('/', 1)[1]} {'up' if d > 0 else 'down'} to {change[k]:.3g} "
                                f"(x{s['step'] ** d:.2f} from round {p.best['round']})")
        return change

    def _view(self, p, doc, gains):
        """The run and the gains as this pod sees them: its own channels, its own PID."""
        return advisor.pod_doc(doc, p.name), pod_gains(gains, p.name)

    def _own(self, values, pod):
        """The advice as the gains this tune changes for a pod, or None when it is not its own."""
        return own_change(values, pod)

    def _shared(self, gains):
        """A setting every pod shares (a ramp rate, the velocity filter): changed only when every pod
        still tuning asks for the same change, and only once. Otherwise each pod that asked stops."""
        asking = [p for p in self.pods if p.status == "tuning" and p.shared]
        if not asking:
            return {}
        tuning = [p for p in self.pods if p.status == "tuning"]
        first = asking[0].shared[0]
        key = tuple(sorted(first.items()))
        if len(asking) == len(tuning) and all(p.shared[0] == first for p in asking) and key not in self.shared_seen                 and not all(gains.get(k) == v for k, v in first.items()):
            self.shared_seen.add(key)
            self.notes.append(f"Round {self.round + 1}: every pod asked for the same shared change ({asking[0].shared[1]}), "
                              "so it was made once, for all of them.")
            for p in asking:
                p.rounds[-1]["advice"] = "Shared, every pod: " + p.shared[1]
            return dict(first)
        for p in asking:
            p.status, p.reason = "stopped", "Needs a person: the advice changes a gain every pod shares (" + p.shared[1] + ")."
        return {}

    def _feedforward(self, pods, gains, already):
        """Drive advice to measure the feedforward: one drive_ff run for every pod, each pod given its
        own measured kS/kV/kA. Measured only on the floor (on blocks a wheel spins with no load, and
        the report gives none), and only once a tune."""
        if already:
            for p in pods:
                p.status, p.reason = "stopped", "Needs a person: it asked for the feedforward again after it was measured."
            return {}
        doc = self._test("drive_ff", "measuring every pod's feedforward (drive_ff)")
        if doc is None:
            return {}
        rep = advisor.analyze(dict(doc, gains=gains), gains, **self.runner.context(self.loop))
        nxt = rep.get("next")
        values = nxt["action"].get("values") or {} if nxt and nxt["action"]["type"] == "gains" else {}
        if not values and self.ff_on_blocks:
            values = self._blocks_ff(rep)
        changes = {}
        for p in pods:
            p.want_ff = False
            own = {k: v for k, v in values.items() if k.startswith(f"FF/{p.name}/")}
            if own:
                changes.update(own)
                p.rounds.append({"round": self.round + 1, "gains": {k: v for k, v in gains.items() if k.startswith(self.mine(p.name))},
                                 "score": None, "cost": None, "advice": ("Feedforward on blocks, live only: " if self.ff_on_blocks
                                                                         else "Feedforward measured: ") + ", ".join(
                                     f"{k.split('/')[-1]} {v:.3g}" for k, v in own.items()), "run": doc.get("_run")})
            else:
                p.status, p.reason = "stopped", ("Needs a person: the feedforward is measured on the floor (Field), "
                                                 "where the wheels carry the robot." if rep.get("env") == "BLOCKS" or doc.get("env") == "BLOCKS"
                                                 else "Needs a person: the feedforward test gave nothing for this pod"
                                                 + (f" ({nxt['title']})." if nxt else "."))
        return changes

    @staticmethod
    def _blocks_ff(rep):
        """Decision 236: each module's free-wheel kS and kV from a blocks drive_ff report (no gains advice)."""
        out = {}
        for name, fit in (rep.get("modules") or {}).items():
            if fit.get("ok") and fit.get("kV", 0) > 0:
                out[f"FF/{name}/kS"] = max(0.0, float(fit["kS"]))
                out[f"FF/{name}/kV"] = float(fit["kV"])
        return out

    def _put_back_best(self):
        """Every pod back on its best round's gains, where it isn't on them already. A smart tune's are what
        :meth:`_decide` kept: the ones that met every goal, or that beat the starting gains when run again."""
        now = self.runner.gains()
        back = {}
        for p in self.pods:
            if self.method == "smart" and p.keep:
                back.update({k: v for k, v in p.keep.items() if now.get(k) != v})
                kI = self.mine(p.name)[0] + "kI"
                if p.izone and not p.keep.get(kI) and now.get(p.izone[0]) != p.izone[1]:
                    back[p.izone[0]] = p.izone[1]   # decision 640: it ends without the kI that needed it
                continue
            if p.best:
                back.update({k: v for k, v in p.best["gains"].items() if now.get(k) != v})
        if back:
            self.runner.apply(back, f"Auto-tune {self.loop}: each pod back on its best gains")


class SharedTune(AutoTune):
    """Decision 180 (Stuart 12-03): the Whole drive train's auto-tune. One set of gains every pod
    shares (``Steer/kP`` ...), judged on the whole run as the Whole drive train screen judges it by
    hand, and changed for all four at once. Its rules are :class:`AutoTune`'s, with one "pod" that is
    every pod. Its first change puts every pod on the shared gains (the robot gives a shared PID
    change to every pod), so gains a pod had of its own are replaced: the page says so first."""

    ALL = "every pod"

    def __init__(self, runner, loop, **kw):
        super().__init__(runner, loop, **kw)
        self.pods = [Pod(self.ALL)]

    def to_json(self):
        return dict(super().to_json(), shared=True)

    def _met_words(self, done):      # decision 535: its one "pod" is every pod, never "0 of 1 pods"
        return "the gains every pod shares " + ("meet every goal" if done else "don't meet every goal")

    def _finished(self, done, kept):
        p = self.pods[0]
        return (f"Finished: {self._met_words(done)}.{'' if done else self._missed(p)}"
                f"{' ' + p.reason if not done and p.beyond >= CONFIRM_ROUNDS else ''} "
                + ("They are the ones it started on: nothing beat them by more than the noise. " if kept else "")
                + "Every pod is on the best ones; " + self._saves())

    def mine(self, pod):
        return (f"{LOOP_KEY[self.loop]}/",) + (("FF/",) if self.loop == "drive" else ())

    def _view(self, p, doc, gains):
        return doc, gains

    def _own(self, values, pod):
        return dict(values) if values and all(k.startswith(self.mine(pod)) for k in values) else None

    def own_pods(self, gains):
        """The pods whose own PID for this loop differs from the shared one."""
        L = LOOP_KEY[self.loop]
        return [m for m in self.runner.modules()
                if any(gains.get(f"Pod/{m}/{L}/{k}") is not None and gains.get(f"{L}/{k}") is not None
                       and abs(gains[f"Pod/{m}/{L}/{k}"] - gains[f"{L}/{k}"]) > 1e-12 for k in PID)]

    def run(self):
        # Decision 184 (Stuart 12-04: "fix it in the auto-tune too"): pods on gains of their own would
        # make the first round a mixed run that teaches nothing. Every pod goes on the shared gains
        # first (the robot gives a shared PID write to every pod), and the notes say so.
        gains = self.runner.gains()
        own = self.own_pods(gains)
        if own:
            L = LOOP_KEY[self.loop]
            shared = {f"{L}/{k}": gains[f"{L}/{k}"] for k in PID if isinstance(gains.get(f"{L}/{k}"), (int, float))}
            self.runner.apply(shared, f"Auto-tune {self.loop}: every pod on the shared gains first")
            self.notes.append(f"Before round 1: {', '.join(own)} ran {self.loop} gains of {'its' if len(own) == 1 else 'their'} own; "
                              "every pod was put on the shared ones so each round is one set of gains.")
        super().run()

    def _feedforward(self, pods, gains, already):
        """Every pod's feedforward from one drive_ff run: each module keeps its own measured kS/kV/kA
        (a feedforward is a property of each wheel), recorded as one round."""
        if already:
            for p in pods:
                p.status, p.reason = "stopped", "Needs a person: it asked for the feedforward again after it was measured."
            return {}
        doc = self._test("drive_ff", "measuring every pod's feedforward (drive_ff)")
        if doc is None:
            return {}
        rep = advisor.analyze(dict(doc, gains=gains), gains, **self.runner.context(self.loop))
        nxt = rep.get("next")
        values = nxt["action"].get("values") or {} if nxt and nxt["action"]["type"] == "gains" else {}
        ff = {k: v for k, v in values.items() if k.startswith("FF/")}
        if not ff and self.ff_on_blocks:
            ff = self._blocks_ff(rep)   # decision 236
        for p in pods:
            p.want_ff = False
            if ff:
                p.rounds.append({"round": self.round + 1, "gains": {k: v for k, v in gains.items() if k.startswith(self.mine(p.name))},
                                 "score": None, "cost": None, "advice": f"Feedforward measured for {len(ff)} gains", "run": doc.get("_run")})
            else:
                p.status, p.reason = "stopped", "Needs a person: the feedforward test gave nothing" + (f" ({nxt['title']})." if nxt else ".")
        return ff


# ---------------------------------------------------------------------------- runners


FF_RUNS = 12
KV_OFF = 0.10   # decisions 245 and 404: a wheel's kV this far from the one it started on is said
# Decision 453 (Stuart 12-26, as an option that stays off: on 12-05 he asked for 12 runs): with ``adapt``
# the feedforward stage stops before its last run once every wheel's numbers have settled. Never before
# FF_MIN_RUNS. A number has settled when the standard error of its median is inside its tolerance:
# (a share of the median, a floor in the number's own unit), whichever is larger.
FF_MIN_RUNS = 4
FF_SETTLED = {"kV": (0.005, 0.0), "kS": (0.0, 0.02), "kA": (0.05, 0.01)}


def ff_settled(fits, on_blocks=False):
    """Decision 453: one wheel's fits so far (each a dict with kS, kV and maybe kA): have its numbers
    settled? The spread is the larger of the robust one (1.4826 x the median absolute deviation) and the
    plain standard deviation, so a lucky close pair or one wild run both mean more runs, never fewer.
    The standard error of a median is 1.2533 x spread / sqrt(n). On blocks kA isn't kept, so it isn't
    asked for; on the floor it is, once any run has fitted one."""
    keys = ["kS", "kV"] + (["kA"] if not on_blocks and any("kA" in f for f in fits) else [])
    for k in keys:
        xs = [f[k] for f in fits if k in f]
        if len(xs) < FF_MIN_RUNS:
            return False
        med = _median(xs)
        spread = max(1.4826 * _median([abs(x - med) for x in xs]), statistics.stdev(xs))
        share, floor = FF_SETTLED[k]
        if 1.2533 * spread / math.sqrt(len(xs)) > max(share * abs(med), floor):
            return False
    return True


class FeedforwardTune(_Loop):
    """Decision 243 (Stuart 12-05: "I would like more than 1 feed forward test, I'd like the feedforward to
    be first ... the 12 tests for each type of test just like the steering test"): drive_ff ``runs`` times;
    each wheel gets the median of its fits (one noisy run can't move it). On the floor kS, kV and kA, the
    ones to keep; on blocks each free wheel's kS and kV, live only. Decision 245: a wheel whose fit says it
    runs backwards, or whose kV is far from what its gearing predicts (the kV the robot started on), is a
    configuration problem, said with the fix to make."""

    def __init__(self, runner, runs=FF_RUNS, flat_out=False, adapt=False):
        self._init_loop(runner, runs)
        self.loop, self.runs, self.flat_out = "ff", int(runs), bool(flat_out)
        # Decision 453: stop early once every wheel has settled (ff_settled). Off: every run, as before.
        self.adapt, self.settled_at = bool(adapt), None
        self.pods = [Pod(m) for m in runner.modules()]
        self.notes, self.found, self.on_blocks = [], [], False
        self.repeats, self.explore, self.check_every = 1, False, 0

    def to_json(self):
        return {"loop": "ff", "state": self.state, "message": self.message, "round": self.round,
                "max_rounds": self.runs, "check_every": 0, "repeats": 1, "explore": False,
                "phase": "feedforward", "ff_on_blocks": self.on_blocks, "notes": self.notes,
                "ff_adapt": self.adapt, "settled_at": self.settled_at,
                "pods": [p.to_json() for p in self.pods], "best_gains": {},
                "changes": self.changes(), "problems": self.problems()}

    def problems(self):
        return list(self.found)

    def settled_note(self):
        """Decision 453: what the stage says when it stopped early."""
        return (f"The feedforward settled after {self.settled_at} of {self.runs} runs: every wheel's runs agreed "
                "closely enough that more would not have moved its numbers.")

    def run(self):
        self.on_blocks = not self.runner.on_floor()
        start = self.runner.gains()
        fits = {p.name: [] for p in self.pods}
        part_why = None
        for i in range(self.runs):
            # Decision 269: with flat out in the tune, the ramp reaches up to flat out (the robot caps it).
            holder = getattr(self._test, "__self__", self)   # a drive tune lends this stage its own _test
            holder.stopped_run = None
            doc = self._test("drive_ff", f"feedforward run {i + 1} of {'up to ' if self.adapt else ''}{self.runs}",
                             LV.args_for("drive_ff", LV.FLAT_OUT) if self.flat_out else None)
            part = None
            if doc is None:
                # Decision 403: a run the robot stopped part-way may already have measured every wheel.
                part, why = holder.stopped_run or (None, "")
                if not isinstance(part, dict):
                    break
                rep = advisor.analyze(dict(part, gains=start, outcome=part.get("outcome") or "ABORTED",
                                           message=part.get("message") or str(why)),
                                      start, **self.runner.context("drive"))
                if not rep.get("partial_ff"):
                    break
                doc = part
                self.notes.append(f"Run {i + 1} was stopped ({str(why)[:90]}) but had already measured every wheel: "
                                  "its fit is kept.")
            else:
                rep = advisor.analyze(dict(doc, gains=start), start, **self.runner.context("drive"))
            mods = rep.get("modules") or {}
            for p in self.pods:
                f = mods.get(p.name) or {}
                if f.get("ok"):
                    fits[p.name].append(f)
                p.rounds.append({"round": i + 1, "gains": {}, "score": None, "cost": None, "run": doc.get("_run"),
                                 "advice": (f"kS {f['kS']:.3g}, kV {f['kV']:.3g}" + (f", kA {f['kA']:.3g}" if "kA" in f else "")
                                            if f.get("ok") else f"no fit: {f.get('reason', 'nothing measured')}")})
            self.round = i + 1
            if part is not None:
                part_why = str(why)
                break   # what stopped the run stops the stage; its fit is used
            if (self.adapt and self.pods and i + 1 < self.runs
                    and all(ff_settled(fits[p.name], self.on_blocks) for p in self.pods)):
                self.settled_at = i + 1   # decision 453: every wheel has settled; more runs wouldn't move them
                break
        if self._stop and not any(fits.values()):
            self.state = "stopped"
            return
        changes, off = {}, []
        for p in self.pods:
            fs = fits[p.name]
            if not fs:
                p.status, p.reason = "stopped", "no feedforward fit in any run"
                continue
            med = {k: _median([f[k] for f in fs if k in f]) for k in ("kS", "kV", "kA") if any(k in f for f in fs)}
            if self.on_blocks:
                med.pop("kA", None)
            for k, v in med.items():
                changes[f"FF/{p.name}/{k}"] = max(0.0, v) if k == "kS" else v
            p.status = "done"
            p.best = {"round": len(fs), "gains": {f"FF/{p.name}/{k}": v for k, v in med.items()}, "score": None}
            kv0 = start.get(f"FF/{p.name}/kV")
            if med.get("kV", 0) <= 0:
                self.found.append({"title": f"{p.name}: the drive wheel runs backwards to its command",
                                   "why": "Its feedforward fit came out negative: the motor's inversion is wrong for that module.",
                                   "fix": self.runner.invert_fix(p.name, "drive"), "source": "ff"})
            elif kv0 and abs(med["kV"] / kv0 - 1) > KV_OFF:
                off.append((p.name, med["kV"], kv0))
        # Decision 404 (Black team 12-05: kV 2.13 against a default 2.50, 14.7% off, passed a 15% bar that
        # blamed the gearing): the gear ratio and wheel size cancel in this comparison, since the speed was
        # worked out with the same numbers. What is left is the motor: which one it is, or drag on it.
        kvs = [p.best["gains"].get(f"FF/{p.name}/kV") for p in self.pods if p.best]
        sim = _in_sim(self.runner)          # decision 636: its motor model says nothing of this robot's motors
        ident, _ = ([], None) if sim or isinstance(self.runner, PracticeRunner) else advisor.motor_identity_findings(
            [v for v in kvs if v and v > 0], self.runner.context("drive"), blocks=self.on_blocks)
        wrong = next((f for f in ident if f["level"] == "error"), None)
        if wrong:
            self.found.append({"title": wrong["title"], "why": wrong["why"], "fix": None, "source": "ff"})
        else:
            for name, kv, kv0 in [] if sim else off:
                self.found.append({
                    "title": f"{name}: kV {kv:.3g} is {100 * (kv / kv0 - 1):+.0f}% from the {kv0:.3g} it started on",
                    "why": "The gear ratio and wheel size cancel in this comparison (the speed was worked out with the "
                           "same numbers), so it is the motor: a different motor type than the configuration says, or "
                           "drag (a binding module reads high; a slipping wheel reads low). The Motors tab shows what "
                           "each motor measures as.", "fix": None, "source": "ff"})
        if changes:
            self.runner.apply(changes, "Feedforward: the median of %d runs" % self.round
                              + (" (on blocks, live only)" if self.on_blocks else ""))
        self.notes.append(f"Feedforward: each wheel's median of {self.round} run(s)"
                          + (", on blocks: kS and kV of the free wheel, live only." if self.on_blocks else "."))
        if self.settled_at:
            self.notes.append(self.settled_note())
        elif self.adapt and self.round >= self.runs > FF_MIN_RUNS:
            self.notes.append(f"The feedforward didn't settle early (a wheel's runs still disagreed), so all "
                              f"{self.runs} runs were used.")
        measured = "Feedforward measured: " + ", ".join(
            f"{p.name} kV {p.best['gains'].get(f'FF/{p.name}/kV', 0):.3g}" for p in self.pods if p.best)
        # Decision 403: a run the robot stopped still stops the stage (find out why before more runs), with
        # what it measured applied: the next start tunes the PID on it.
        self.part_stop = part_why
        self.state = "stopped" if self._stop or part_why else "finished"
        self.message = (
            f"Stopped: run {self.round} ended early ({part_why[:120]}). It had already measured the feedforward, "
            f"which is on the robot now ({measured[22:]}). Fix what stopped it, then start again: the PID is tuned "
            "on this feedforward." if part_why else self.message if self._stop else measured)


def _clipped(doc, margin=0.95):
    """Decision 254: a run whose motor command reached what the sagging battery could give: the battery
    below the SPARK's compensation voltage (12 V) at that moment, and the motor's volts within ``margin``
    of the battery's, for 3 samples or more. At full output on a battery above the compensation voltage
    every battery gives the same: that is the loop's own limit, not the battery's."""
    ch = doc.get("channels") or {}
    bus = ch.get("vbus") or []
    comp = (doc.get("meta") or {}).get("comp_volts") or 12.0
    if not bus:
        return False
    for k, vs in ch.items():
        if not k.endswith(".volts"):
            continue
        hits = sum(1 for v, b in zip(vs, bus) if isinstance(v, (int, float)) and isinstance(b, (int, float))
                   and 1 < b < 0.99 * comp and abs(v) >= margin * b)
        if hits >= 3:
            return True
    return False


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])


BACKLASH_RUNS = 3


class BacklashMeasure(_Loop):
    """Decision 253 (Stuart 12-05: "should we measure the drive backlash first or early in that process?"):
    each drive gearbox's slack, drive_backlash ``runs`` times on the floor (the loaded wheel holds the
    motor; on blocks it can't be measured), each module's median. First on the floor: the drive advice
    reads the latest floor backlash run (advisor.robot_context) to tell a step that crosses the slack, or
    a wheel rattling across it, from a gain. A push that didn't turn a motor, or rolled a wheel, is a
    problem named with what to change."""

    def __init__(self, runner, runs=BACKLASH_RUNS):
        self._init_loop(runner, runs)
        self.loop, self.runs = "backlash", int(runs)
        self.pods = [Pod(m) for m in runner.modules()]
        self.notes, self.found, self.slack = [], [], {}

    def to_json(self):
        return {"loop": "backlash", "state": self.state, "message": self.message, "round": self.round,
                "max_rounds": self.runs, "check_every": 0, "repeats": 1, "explore": False, "phase": "backlash",
                "notes": self.notes, "pods": [p.to_json() for p in self.pods], "best_gains": {},
                "changes": [], "problems": list(self.found)}

    def problems(self):
        return list(self.found)

    def run(self):
        per = {p.name: [] for p in self.pods}
        seen = set()
        for i in range(self.runs):
            doc = self._test("drive_backlash", f"drive backlash run {i + 1} of {self.runs}")
            if doc is None:
                break
            rep = advisor.drive_backlash_report(doc)
            for name, m in (rep.get("modules") or {}).items():
                if name in per and m.get("wheel_deg") is not None:
                    per[name].append(float(m["wheel_deg"]))
            for f in rep.get("findings") or []:
                if f.get("level") == "warn" and f.get("title") not in seen:
                    seen.add(f["title"])
                    self.found.append({"title": f["title"], "why": f.get("why", ""), "fix": None, "source": "backlash"})
            for p in self.pods:
                p.rounds.append({"round": i + 1, "gains": {}, "score": None, "cost": None, "run": doc.get("_run"),
                                 "advice": (f"slack {per[p.name][-1]:.2f} deg at the wheel" if per[p.name] else "not measured")})
            self.round = i + 1
        for p in self.pods:
            if per[p.name]:
                self.slack[p.name] = _median(per[p.name])
                p.status, p.best = "done", {"round": self.round, "gains": {}, "score": None}
            else:
                p.status, p.reason = "stopped", "no backlash measured"
        self.state = "stopped" if self._stop else "finished"
        self.message = self.message if self._stop else "Drive backlash at the wheel: " + ", ".join(
            f"{n} {v:.2f} deg" for n, v in self.slack.items())


class MeasureStage(_Loop):
    """Decision 257 (Stuart 12-05: slip current, spin and straight line "auto tune as well"): a test that
    measures rather than tunes, run ``runs`` times; the advisor reads each run, the median is what is
    acted on, and every warning or error it finds is a problem for the popup. ``reposition`` pauses
    before each run after the first (straight line: back to the start mark). Slip: the median drive
    current limit it recommends is offered as the file change that sets it."""

    def __init__(self, runner, test, runs=3, reposition="", levels=None):
        # Decision 266: spin and straight line run at each driving level asked for, ``runs`` times each;
        # slip measures a limit, so it runs at one size whatever is asked.
        self.levels = LV.parse(levels) if levels is not None and test in LV.LEVELED else (None,)
        self._init_loop(runner, int(runs) * len(self.levels))
        self.loop, self.test, self.runs, self.reposition = test, test, int(runs), reposition
        self.pods = [Pod(SharedTune.ALL)]
        self.notes, self.found, self.values = [], [], []
        self.met = []            # decision 306: each run, every goal it is graded on met

    def all_met(self):
        """Every run read and every goal of each met (decision 306: the straight line, before heading
        correction may be turned on)."""
        return bool(self.met) and len(self.met) == self.round and all(self.met)

    def to_json(self):
        return {"loop": self.test, "state": self.state, "message": self.message, "round": self.round,
                "max_rounds": self.max_rounds, "check_every": 0, "repeats": 1, "explore": False, "phase": "measure",
                "notes": self.notes, "pods": [p.to_json() for p in self.pods], "best_gains": {},
                "changes": [], "problems": list(self.found)}

    def problems(self):
        return list(self.found)

    def _value(self, rep):
        if self.test == "slip":
            return rep.get("recommended_a")
        if self.test == "straight":
            m = rep.get("metrics") or rep
            return m.get("heading_change_deg")
        return rep.get("score")

    def run(self):
        seen = set()
        p = self.pods[0]
        plan = [(lv, k) for lv in self.levels for k in range(self.runs)]
        for i, (lv, k) in enumerate(plan):
            if i and self.reposition:
                self.state, self.message = "paused", self.reposition + " Then press Continue."
                self._hold()
                if self._stop:
                    break
                self.state = "running"
            said = f"{LV.word(lv).lower()}, " if lv is not None else ""
            doc = self._test(self.test, f"{self.test}, {said}run {k + 1} of {self.runs}",
                             LV.args_for(self.test, lv) if lv is not None else None)
            if doc is None:
                break
            rep = advisor.analyze(doc, self.runner.gains(), **self.runner.context("drive"))
            v = self._value(rep)
            if isinstance(v, (int, float)):
                self.values.append(float(v))
            goals = rep.get("targets") or []
            self.met.append(bool(goals) and all(g.get("met") for g in goals))
            for f in rep.get("findings") or []:
                if f.get("level") in ("warn", "error") and f.get("title") not in seen:
                    seen.add(f["title"])
                    self.found.append({"title": f["title"], "why": f.get("why", ""), "fix": None, "source": self.test})
            p.rounds.append({"round": i + 1, "gains": {}, "score": rep.get("score"), "cost": rep.get("cost"),
                             "run": doc.get("_run"), "advice": (rep.get("summary") or "")[:160],
                             **({"level": lv, "goals": goals_of(rep)} if lv is not None else {})})
            self.round = i + 1
        med = _median(self.values) if self.values else None
        if self.test == "slip" and med:
            fix = self.runner.current_limit_fix(int(round(med)))
            self.found.insert(0, {"title": f"Set the drive current limit to {int(round(med))} A (the median of {len(self.values)} slip runs)",
                                  "why": "Just below where the wheels start to slip on this carpet.", "fix": fix, "source": "slip"})
        p.status = "done" if self.values or self.round else "stopped"
        self.state = "stopped" if self._stop else "finished"
        if not self._stop:
            self.message = (f"{self.test}: " + (f"median {med:.3g} over {len(self.values)} run(s)" if med is not None
                                                 else f"{self.round} run(s)") + f"; {len(self.found)} to look at")


class FullTune(_Loop):
    """Decision 238 (Stuart 12-05: "a combined tuning with an auto tune, where it does each set in the
    correct order to get it tuned the best"): the drive train's auto-tunes, one after another, each
    starting from the best gains the one before left on the robot.

    1. Steering on blocks (explore first, then the advice).
    2. Drive PIDF on blocks: each free wheel's feedforward, live only, and the PID on it.
    3. A pause: the robot to the floor, Where set to On the floor.
    4. Drive PIDF on the floor: the feedforward to keep, and the PID on it.
    5. Steering on the floor: carpet loads the steering several times harder than air.

    A stage for the other place is skipped (started on the floor: no blocks stages). Every stage puts
    the robot back on its best gains as it ends, so at the end the robot runs the best of every stage;
    Save writes them (the feedforward only when the floor stage measured it). It looks to the page like
    one tuner: the stage now under way gives the rounds, the pods and the pauses."""

    # Decision 243 (Stuart 12-05: "I'd like the feedforward to be first ... the 12 tests for each type"):
    # in each place the feedforward (12 runs), then the drive PID and the steering (up to 12 rounds each).
    # Decision 245: the configuration is checked before anything moves.
    STAGES = (
        {"key": "config", "where": "any", "title": "Check the configuration", "config": True},
        {"key": "ff_blocks", "where": "blocks", "title": "Feedforward on blocks (12 runs, live only)", "ff": True},
        {"key": "drive_blocks", "where": "blocks", "title": "Drive PID on blocks", "loop": "drive", "explore": True},
        {"key": "steer_blocks", "where": "blocks", "title": "Steering on blocks", "loop": "steer", "explore": True},
        {"key": "move", "where": "floor", "title": "Move the robot to the floor", "move": True},
        {"key": "backlash_floor", "where": "floor", "title": "Drive backlash on the floor (3 runs)", "backlash": True},
        {"key": "ff_floor", "where": "floor", "title": "Feedforward on the floor (12 runs)", "ff": True},
        {"key": "drive_floor", "where": "floor", "title": "Drive PID on the floor", "loop": "drive", "explore": True},
        {"key": "steer_floor", "where": "floor", "title": "Steering on the floor", "loop": "steer"},
        # Decision 257: the checks that measure rather than tune, each run several times.
        {"key": "spin", "where": "floor", "title": "Spin in place (2 runs at each level)", "measure": "spin", "runs": 2},
        {"key": "straight", "where": "floor", "title": "Straight line (3 runs at each level)", "measure": "straight", "runs": 3,
         "reposition": "Put the robot back on its start mark, pointing the same way."},
        # Decision 305: YAGSL's heading PID, driving out and back; after the straight line, which checks
        # the drivetrain with no heading correction at all.
        {"key": "heading", "where": "floor", "title": "Heading hold on the floor (YAGSL's heading PID)", "heading": True},
        {"key": "wall", "where": "floor", "title": "Front bumper flat against a wall", "pause":
         "Put the front bumper flat against a solid wall, every wheel pointing into it."},
        {"key": "slip", "where": "floor", "title": "Slip current against the wall (3 runs)", "measure": "slip", "runs": 3},
    )

    def __init__(self, runner, shared=False, repeats=1, stage_rounds=12, explore=True, ff_runs=FF_RUNS, method="smart",
                 levels=None, until_met=False, use_prior=False, first_stage=0, earlier=None, flags=None,
                 ff_adapt=False):
        self._init_loop(runner, stage_rounds)
        self.ff_adapt = bool(ff_adapt)   # decision 453: fewer feedforward runs when they agree (off unless asked)
        self.until_met, self.use_prior = bool(until_met), bool(use_prior)   # decisions 414 and 405, for each tuning stage
        self.ff_none = {}        # decision 402: the places whose feedforward stage measured nothing
        self.levels = levels   # decision 266: every tuning stage at these driving levels (None: as before)
        self.method = method
        self.ff_runs = int(ff_runs)
        self.loop, self.shared, self.repeats = "full", bool(shared), repeats
        self.explore, self.stage_rounds = bool(explore), int(stage_rounds)
        self.stage = -1
        self.sub = None
        self.done = [{"title": s["title"], "state": "waiting", "summary": ""} for s in self.STAGES]
        self.ff_floor = False
        self.notes = []
        self.found = []          # decision 245: configuration problems, each with its fix if there is one
        self.straight_ok = None  # decision 306: every straight-line run met every goal (None: didn't run)
        self.heading_ok = None   # decision 306: the heading PID met every goal (None: didn't run)
        self.heading_on = False  # decision 306: this tune turned heading correction on
        # Decision 415: carrying on from a tune that stopped: its stage, what the stages before it said, and
        # what they had found out.
        self.first_stage = max(0, min(int(first_stage or 0), len(self.STAGES) - 1))
        for i, e in enumerate(earlier or []):
            if i < self.first_stage and i < len(self.done) and isinstance(e, dict) and e.get("state") in ("done", "skipped"):
                self.done[i].update(state=e["state"], summary=str(e.get("summary") or ""))
        if isinstance(flags, dict):
            for k in ("ff_floor", "straight_ok", "heading_ok"):
                if k in flags:
                    setattr(self, k, flags[k])
            if isinstance(flags.get("ff_none"), dict):
                self.ff_none.update(flags["ff_none"])

    def carry_flags(self):
        """Decision 415: what the stages so far found out that the later ones read."""
        return {"ff_floor": self.ff_floor, "straight_ok": self.straight_ok, "heading_ok": self.heading_ok,
                "ff_none": dict(self.ff_none)}

    @property
    def state(self):
        sub = getattr(self, "sub", None)
        return "paused" if sub is not None and sub.state == "paused" else self._state

    @state.setter
    def state(self, value):
        self._state = value

    # ------------------------------------------------------------------ what the page reads
    def to_json(self):
        sub = self.sub.to_json() if self.sub else {}
        msg = self.message if (self.state == "paused" and self.sub is None) or not sub else sub.get("message", "")
        here = f"Stage {self.stage + 1} of {len(self.STAGES)}: {self.STAGES[self.stage]['title']}. " if self.stage >= 0 else ""
        return dict(sub, full=True, loop=self.sub.loop if self.sub else "drive", state=self.state,
                    message=(here + msg) if self.state in ("running", "paused") else self.message,
                    stage=self.stage, stages=self.done, notes=self.notes + list(sub.get("notes") or []),
                    best_gains=self.best_gains(), ff_floor=self.ff_floor, ff_on_blocks=not self.ff_floor,
                    heading_on=self.heading_on,
                    changes=self.changes(), problems=self.problems(),
                    pods=sub.get("pods") or [], round=sub.get("round", 0), max_rounds=self.stage_rounds,
                    check_every=0, repeats=self.repeats, explore=self.explore,
                    levels=list(LV.parse(self.levels)) if self.levels is not None else None)

    def best_gains(self):
        return self.runner.gains() if self.state in ("finished", "stopped") else {}

    def problems(self):
        sub = self.sub.problems() if self.sub is not None else []
        seen, out = set(), []
        for p in self.found + sub:
            if p["title"] not in seen:
                seen.add(p["title"])
                out.append(p)
        return out

    def resume(self, finish=False):
        if self.sub is not None and self.sub.state == "paused":
            self.sub.resume(finish)
        elif self.state == "paused":
            self.state = "running"
            self._go.set()

    def stop(self, why="Stopped."):
        if self.sub is not None:
            self.sub.stop(why)
        super().stop(why)

    # ------------------------------------------------------------------ the stages
    def _on_floor(self):
        return bool(self.runner.on_floor())

    def run(self):
        for i, st in enumerate(self.STAGES):
            if self._stop:
                break
            if i < self.first_stage:
                # Decision 415: carried on from a tune that stopped: the stages before it stay as they ended.
                if self.done[i]["state"] == "waiting":
                    self.done[i].update(state="skipped", summary="before the tune this carries on from stopped")
                continue
            self.stage = i
            if st.get("move"):
                if not self._move_to_floor():
                    break
                continue
            if st.get("config"):
                # Decision 245: the configuration's own errors and warnings, each with its fix.
                cfg = [dict(f, source="config") for f in self.runner.config_problems()]
                self.found.extend(cfg)
                self.done[i].update(state="done", summary=f"{len(cfg)} to look at" if cfg else "nothing found")
                continue
            if (st["where"] == "floor") != self._on_floor():
                self.done[i].update(state="skipped", summary="the robot is " + ("on the floor" if self._on_floor() else "on blocks"))
                continue
            if (st.get("measure") or st.get("pause")) and isinstance(self.runner, PracticeRunner):
                self.done[i].update(state="skipped", summary="not on the practice pods")
                continue
            if st.get("pause"):
                # Decision 257: a stop for the person to set the robot up (the wall for the slip test).
                if not self._pause_for(st["pause"]):
                    break
                self.done[i]["state"] = "done"
                continue
            if st.get("backlash") and isinstance(self.runner, PracticeRunner):
                self.done[i].update(state="skipped", summary="the practice pods have no gearbox slack")
                continue
            if st.get("loop") == "drive" and self.ff_none.get(st["where"]) and not ff_measured(self.runner.gains()):
                # Decision 402 (Black team 12-05: every feedforward run was stopped, and 44 drive runs then
                # tuned kP on the default kV): no feedforward, no drive PID stage.
                self.done[i].update(state="skipped", summary="no feedforward was measured, and a PID tuned on a "
                                    "default kV is fitted to the wrong one: fix the feedforward stage first")
                continue
            if st.get("heading"):
                sub = HeadingTune(self.runner, max_rounds=self.stage_rounds)
            elif st.get("measure"):
                sub = MeasureStage(self.runner, st["measure"], runs=st.get("runs", 3), reposition=st.get("reposition", ""),
                                   levels=self.levels)
            elif st.get("backlash"):
                sub = BacklashMeasure(self.runner)
            elif st.get("ff"):
                sub = FeedforwardTune(self.runner, runs=self.ff_runs, adapt=self.ff_adapt,
                                      flat_out=self.levels is not None and LV.FLAT_OUT in LV.parse(self.levels))
            else:
                kind = SharedTune if self.shared else AutoTune
                sub = kind(self.runner, st["loop"], max_rounds=self.stage_rounds, check_every=0, repeats=self.repeats,
                           explore=bool(st.get("explore")) and self.explore and not (self.first_stage and i == self.first_stage),
                           method=self.method, levels=self.levels,
                           until_met=self.until_met, use_prior=self.use_prior)
            self.sub = sub
            self.done[i]["state"] = "running"
            sub.state = "running"
            sub._safe_run()
            res = sub.to_json()
            self.sub = None
            self.found.extend(sub.problems())
            best = [p["best"]["score"] for p in res["pods"] if p.get("best") and p["best"].get("score") is not None]
            met = sum(p["status"] == "done" for p in res["pods"])
            if st.get("measure") or st.get("heading"):
                summary = sub.message
            elif st.get("backlash"):
                summary = sub.message if sub.slack else "no backlash measured"
            elif st.get("ff"):
                kvs = [v for p in res["pods"] if p.get("best") for k, v in p["best"]["gains"].items() if k.endswith("/kV")]
                summary = (f"kV {min(kvs):.3g}-{max(kvs):.3g}, each wheel's median of {sub.round} run(s)"
                           + (" (settled early)" if sub.settled_at else "") if kvs else "no feedforward fit")
                self.ff_none[st["where"]] = not kvs
            elif _in_sim(self.runner):
                summary = "one round: " + sub.SIM_WORDS if best else "no score"
            else:
                low, high = (min(best), max(best)) if best else (None, None)
                summary = ("no score" if low is None else f"best {low}" if low == high else f"best {low}-{high}") + f", {sub._met_words(met)}"
                if res.get("shared") and not met:
                    summary += "." + sub._missed(sub.pods[0])
            self.done[i].update(state="stopped" if self._stop else "done", summary=summary)
            if st["key"] == "ff_floor":
                self.ff_floor = any(p.get("best") for p in res["pods"])
            if st["key"] == "straight":
                self.straight_ok = sub.all_met()
            if st.get("heading"):
                self.heading_ok = sub.pods[0].status == "done"
            if sub.state == "stopped" and not self._stop and "deadman" not in (sub.message or "").lower():
                # A stage that stopped on a fault (not a finished tune) ends the whole thing: say why.
                self.state, self.message = "stopped", f"Stage {i + 1} stopped: {sub.message}"
                return
        if self.state != "stopped":
            self.state = "stopped" if self._stop else "finished"
            ran = [d for d, s in zip(self.done, self.STAGES) if d["state"] == "done" and not s.get("move")
                   and not s.get("config") and not s.get("pause")]
            if not self._stop:
                self._decide_heading_correction()
            self.message = self.message if self._stop else (
                f"Finished: {len(ran)} stage(s) run in the simulator. It shows how Tune everything goes; none of its "
                "numbers belong in the robot's files." if _in_sim(self.runner) else
                f"Finished: {len(ran)} stage(s) tuned. The robot runs the best gains of each; Save writes them"
                + ("" if self.ff_floor else " (the PID: the feedforward is kept from the floor stage)") + "."
                + (" Heading correction is on: Save keeps it on." if self.heading_on else ""))

    def _decide_heading_correction(self):
        """Decision 306 (Stuart 12-10: "yes and include those in the tune all for the drive train"): at the
        end, with every stage done, heading correction is turned on when the straight line met every goal
        with it off (the drivetrain itself drives straight) and the heading PID met every goal. Last, so
        the wall and slip stages ran as before. The practice pods never turn it on (no straight line on
        them); a robot whose library has no switch (before decision 305) is left alone."""
        if isinstance(self.runner, PracticeRunner) or "Heading/Enabled" not in self.runner.gains():
            return
        if self.straight_ok and self.heading_ok:
            if self.runner.gains().get("Heading/Enabled") != 1.0:
                self.runner.apply({"Heading/Enabled": 1.0},
                                  "Tune everything: heading correction on (straight line and heading PID passed)")
            self.heading_on = True
            self.notes.append("Heading correction is on: the straight line met every goal without it and the heading "
                              "PID met every goal. Save writes it to slothtune.json, so the robot turns it on at boot.")
            return
        if self.straight_ok is None and self.heading_ok is None:
            return
        why = ("the straight line didn't run" if self.straight_ok is None
               else "the straight line missed a goal: fix what it found first" if not self.straight_ok
               else "the heading stage didn't run" if self.heading_ok is None
               else "the heading PID missed a goal")
        self.notes.append(f"Heading correction left as it was: {why}. It goes on only when both pass.")

    def _pause_for(self, what):
        """Waits for the person to set something up, then Continue (decision 257)."""
        self.done[self.stage]["state"] = "running"
        self.state, self.message = "paused", what + " Then press Continue."
        self._hold()
        if self._stop:
            return False
        self.state = "running"
        return True

    def _move_to_floor(self):
        """The pause between the blocks stages and the floor ones (practice pods: just moved)."""
        if self._on_floor():
            self.done[self.stage]["state"] = "skipped"
            return True
        if isinstance(self.runner, PracticeRunner):
            self.runner.surface = "floor"
            self.done[self.stage]["state"] = "done"
            return True
        if _in_sim(self.runner):
            self.runner.sim_floor = True   # decision 518: the simulator can't be set to On the floor; its robot drives
            self.done[self.stage].update(state="done", summary="the simulator's robot can drive already")
            return True
        self.done[self.stage]["state"] = "running"
        while not self._stop:
            self.state, self.message = "paused", (
                "The blocks stages are done. Put the robot on the floor (bumpers on, 6 ft clear all round), set "
                "Where: On the floor, then press Continue.")
            self._hold()
            if self._stop:
                return False
            if self._on_floor():
                self.state = "running"
                self.done[self.stage]["state"] = "done"
                return True
        return False


class HeadingTune(_Loop):
    """Decision 305 (Stuart 12-10: "add the heading correction in yagsl to the swerve tuning and auto
    tuning"): YAGSL's heading PID, the one heading correction holds the heading with, tuned on the
    floor. Each round is the heading test (out and back along a line, the heading to hold jumping
    10 deg on each leg), the advisor's first change to ``Heading/kP`` or ``Heading/kD``, and again; it
    ends on its best round (lowest cost). As the mechanism tuner: a change that makes a round much
    worse (``WORSE`` times the best cost) is backed out at once and not tried that way again; it
    finishes when every goal is met, and stops for a person when the advice isn't a gain, two rounds
    don't beat the best, or after ``max_rounds``. One set of gains for the whole robot, shown as one
    pod. Out and back ends at the start, so no round needs the robot carried back."""

    WORSE = 2.0
    PREFIX = "Heading/"
    NAME = "whole robot"

    def __init__(self, runner, max_rounds=12):
        self._init_loop(runner, max_rounds)
        self.loop = "heading"
        self.pods = [Pod(self.NAME)]
        self.banned = set()
        self.last = None
        self.ran = []

    def to_json(self):
        return {"loop": "heading", "state": self.state, "message": self.message, "round": self.round,
                "max_rounds": self.max_rounds, "check_every": 0, "repeats": 1, "explore": False,
                "phase": "heading", "notes": [], "pods": [p.to_json() for p in self.pods],
                "best_gains": self.best_gains(), "changes": self.changes(), "problems": self.problems()}

    def best_gains(self):
        p = self.pods[0]
        return dict(p.best["gains"]) if p.best else {}

    def _mine(self, gains):
        return {k: v for k, v in gains.items() if k.startswith(self.PREFIX) and k != "Heading/Enabled"}

    def _clamp(self, values):
        from .contract import GAIN_SPECS
        out = {}
        for k, v in values.items():
            if not k.startswith(self.PREFIX) or k not in GAIN_SPECS:
                continue
            lo, hi = GAIN_SPECS[k]
            out[k] = min(hi, max(lo, float(v)))
        return out

    def _finish(self, status, reason):
        p = self.pods[0]
        p.status, p.reason = status, reason

    def run(self):
        p = self.pods[0]
        seen = set()
        while not self._stop:
            if self.round >= self.max_rounds:
                self._finish("stopped", f"{self.max_rounds} rounds without meeting every goal.")
                break
            gains = self.runner.gains()
            if not any(k.startswith(self.PREFIX) for k in gains):
                self._finish("stopped", "The robot has no heading PID to tune (its Sloth Tune library is too old: deploy the current one).")
                break
            doc = self._test("heading", "the heading test, out and back")
            if doc is None:
                break
            rep = advisor.analyze(dict(doc, gains=gains), gains)
            cost = rep.get("cost")
            options = [f for f in rep.get("findings") or [] if f.get("action")]
            entry = {"round": self.round + 1, "gains": self._mine(gains), "score": rep.get("score"), "cost": cost,
                     "run": doc.get("_run"), "advice": None, "summary": rep.get("summary"), "options": options}
            p.rounds.append(entry)
            self.round += 1
            if cost is None:
                self._finish("stopped", "Needs a person: " + (rep.get("summary") or "this run can't be judged."))
                break
            worse = p.best is not None and self.last and cost > self.WORSE * p.best["cost"] + 0.5
            if worse:
                self.banned.add(self.last)
                self.runner.apply(p.best["gains"], f"Auto-tune heading: round {self.round} was worse, back to round {p.best['round']}'s gains")
                gains = dict(self.runner.gains(), **p.best["gains"])
                options = p.best["options"]
                entry["advice"] = f"Much worse: back to round {p.best['round']}'s gains, and {self.last[0].split('/')[-1]} that way is off the list."
            elif p.best is None or cost < p.best["cost"]:
                p.best, p.stalls = entry, 0
            else:
                p.stalls += 1
            if not worse and options and options[0]["action"]["type"] == "save":
                entry["advice"] = options[0]["title"]
                self._finish("done", "Meets every goal.")
                break
            if p.stalls >= STALL:
                self._finish("stopped", f"{STALL} rounds without beating its best: it goes back to round {p.best['round']}'s gains.")
                break
            nxt = next((o for o in options if o["action"]["type"] != "gains"
                        or len(o["action"]["values"]) != 1
                        or systems.change_key(o["action"]["values"], gains) not in self.banned), None)
            if not worse:
                entry["advice"] = nxt["title"] if nxt else None
            if not nxt or nxt["action"]["type"] != "gains":
                self._finish("stopped", "Needs a person: " + (nxt["title"] if nxt else "every change it could try made it worse."))
                break
            change = self._clamp(nxt["action"]["values"])
            if not change or all(gains.get(k) == v for k, v in change.items()):
                self._finish("stopped", f"Needs a person: {nxt['title']}, but the gain is already at the end of its range.")
                break
            key = tuple(sorted(change.items()))
            if key in seen:
                self._finish("stopped", "The same advice again, with nothing left to change.")
                break
            seen.add(key)
            self.last = systems.change_key(change, gains) if len(change) == 1 else None
            self.runner.apply(change, f"Auto-tune heading, round {self.round}")
        if p.best:
            now = self.runner.gains()
            back = {k: v for k, v in p.best["gains"].items() if now.get(k) != v}
            if back:
                self.runner.apply(back, "Auto-tune heading: back on its best gains")
        if self.state != "stopped":
            self.state = "stopped" if self._stop else "finished"
            if not self._stop:
                self.message = (f"Finished: {p.reason} " if p.reason else "Finished. ") + (
                    f"It is on round {p.best['round']}'s heading gains, its best; Save writes them to "
                    "controllerproperties.json." if p.best else "")


def _in_sim(runner):
    """Decision 518: the runner's robot is the simulator (the practice pods and the tests' runners say nothing)."""
    ask = getattr(runner, "in_sim", None)
    return bool(ask and ask())


class RobotRunner:
    """The connected robot, through the tool's session: each run saved like any other."""

    waits = True   # decision 415: a run the robot stops pauses the tune (the practice model and the tests: ends it)

    def __init__(self, session):
        self.s = session
        self.sim_floor = False   # decision 518: Tune everything's floor stages, in the simulator

    def connected(self):
        link = self.s.link
        return bool(link is not None and link.is_connected())

    def boot(self):
        """The robot's boot number: it changes when the robot restarts (and comes back on its saved gains)."""
        link = self.s.link
        return link.robot_info().get("boot_id") if link is not None else None

    def modules(self):
        return list(self.s.link.robot_info().get("modules") or [])

    def gains(self):
        # The robot can disconnect after a run ends while the page still asks how it went (12-14:
        # /api/autotune failed on None.gains()): no robot, no live gains to compare.
        link = self.s.link
        return link.gains() if link is not None else {}

    def run(self, test, args=None):
        res, doc, path = self.s.run_test_sync(test, "ALL", dict(args or {}))
        if doc is not None and path:
            doc = dict(doc, _run=path)
        return doc, res.outcome if res.accepted else "REFUSED", res.message

    def apply(self, values, reason):
        status, _ = self.s.link.set_gains(values, reason=reason)
        return status

    def prior_runs(self, test):
        """Decision 405: this robot's finished runs of ``test`` on every pod, in the place it is in now,
        newest first: at most PRIOR_MAX, none older than PRIOR_DAYS."""
        from . import runs
        if not self.s.project:
            return []
        # Decision 518: in the simulator only its own runs; the robot's say nothing about it.
        robot, env = self.s.project.name.lower(), "SIM" if self.in_sim() else "FIELD" if self.on_floor() else "BLOCKS"
        since, out = time.time() - PRIOR_DAYS * 86400.0, []
        day = time.strftime("%Y%m%d-%H%M%S", time.localtime(since))
        # Decision 416: every run of this test (not the newest 600 files of any kind), newest first, and
        # none read once they are older than PRIOR_DAYS (a run's name carries when it was saved).
        for r in runs.list_runs(None, test=test, robot=robot, env=env,
                                where=lambda r: not r.get("practice") and r.get("outcome") in (None, "DONE")
                                and (r.get("module") or "ALL") == "ALL"):
            if len(out) >= PRIOR_MAX or (r.get("saved") and str(r["saved"]) < day):
                break
            try:
                doc = runs.load(r["file"])
            except (OSError, ValueError):
                continue
            if doc.get("outcome") == "DONE" and (doc.get("started") or 0) >= since:
                out.append(doc)
        return out

    def current_limit_fix(self, amps):
        """Decision 257: the file change that sets the drive current limit."""
        return {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["currentLimit", "drive"], "value": int(amps)}

    def invert_fix(self, module, what):
        """Decision 245: the file change that flips a module's drive or angle motor inversion."""
        if not self.s.project or module not in self.s.project.module_names():
            return None
        m = self.s.project.module(module) or {}
        now = bool((m.get("inverted") or {}).get(what))
        return {"kind": "edit", "file": f"modules/{module}.json", "path": ["inverted", what], "value": not now}

    def config_problems(self):
        """Decision 245: the project's own errors and warnings (the Config tab's), each with its fix."""
        from . import yagslcfg
        if not self.s.project:
            return []
        self.s.reload_project()
        return [{"title": f.get("title"), "why": f.get("why") or f.get("detail") or "", "fix": f.get("fix"),
                 "level": f.get("level")} for f in yagslcfg.lint(self.s.project)
                if f.get("level") in ("error", "warn") and not f.get("known")]

    def on_floor(self):
        """Decision 228: the robot says it is on the floor (Field)."""
        return (self.s.link.environment() or {}).get("active") == "FIELD" or (self.sim_floor and self.in_sim())

    def in_sim(self):
        return (self.s.link.environment() or {}).get("active") == "SIM"

    def context(self, loop):
        lim = self.s.limits()
        return dict(current_limit=lim["steer" if loop == "steer" else "drive"], **advisor.robot_context(self.s.project))


class PracticeRunner:
    """Four practice pods (the model in :mod:`plant`), each on its own gains and its own small
    differences: for the Tune tab's practice target and for the tests."""

    def __init__(self, gains, surface="blocks", motor="vortex", modules=None):
        self.mods = list(modules or rehearse.MODULES)
        self.g = dict(gains)
        for m in self.mods:
            for loop in ("Steer", "Drive"):
                for k in PID:
                    self.g.setdefault(f"Pod/{m}/{loop}/{k}", self.g.get(f"{loop}/{k}", 0.0))
            self.g.setdefault(f"FF/{m}/kS", 0.0)
            self.g.setdefault(f"FF/{m}/kV", plant.nominal_kv(motor))
            self.g.setdefault(f"FF/{m}/kA", 0.0)
        # Decision 305: the heading PID, from YAGSL's example robot (controllerproperties.json).
        self.g.setdefault("Heading/kP", 0.4)
        self.g.setdefault("Heading/kI", 0.0)
        self.g.setdefault("Heading/kD", 0.01)
        self.g.setdefault("Heading/Enabled", 0.0)
        self.surface, self.motor, self.runs = surface, motor, 0

    def modules(self):
        return list(self.mods)

    def gains(self):
        return dict(self.g)

    def run(self, test, args=None):
        self.runs += 1
        if test == "heading":
            ch, meta = plant.heading_hold(kP=self.g["Heading/kP"], kI=self.g["Heading/kI"], kD=self.g["Heading/kD"],
                                          surface=self.surface)
            return ({"test": test, "channels": ch, "practice": True, "outcome": "DONE", "meta": meta,
                     "env": "FIELD" if self.surface == "floor" else "BLOCKS", "robot": {"modules": self.mods}},
                    "DONE", "")
        channels = {}
        level = LV.as_level((args or {}).get("level"))
        for i, m in enumerate(self.mods):
            g = pod_gains(self.g, m)
            if test == "steer_step":
                ch = plant.steer_step(rehearse.STEER_LEVELS[level], kP=g["Steer/kP"], kI=g.get("Steer/kI", 0), kD=g.get("Steer/kD", 0),
                                      i_zone=g.get("Steer/IZone", 0), ramp_s=g.get("Steer/RampS", 0),
                                      surface=self.surface, seed=1 + i)
            elif test == "drive_ff":
                ch = plant.drive_ff(surface=self.surface, quasi_s=6, max_v=10 if level == LV.FLAT_OUT else 6, meas_period_ms=g.get("Drive/VelPeriodMs") or 32,
                                    meas_depth=g.get("Drive/VelDepth") or 8, motor=self.motor)
            else:
                ch = plant.drive_step(rehearse.DRIVE_LEVELS[level], kP=g["Drive/kP"], kI=g.get("Drive/kI", 0), kD=g.get("Drive/kD", 0),
                                      ramp_s=g.get("Drive/RampS", 0), meas_period_ms=g.get("Drive/VelPeriodMs") or None,
                                      meas_depth=g.get("Drive/VelDepth") or None, surface=self.surface, motor=self.motor,
                                      ff=(g[f"FF/{m}/kS"], g[f"FF/{m}/kV"], g[f"FF/{m}/kA"]))
            for k, v in ch.items():
                if k.startswith("m0."):
                    channels[f"m{i}." + k[3:]] = v
                elif i == 0:
                    channels[k] = v
        env = "FIELD" if self.surface == "floor" else "BLOCKS"
        doc = {"test": test, "channels": channels, "practice": True, "env": env, "outcome": "DONE",
               "robot": {"modules": self.mods}, "meta": {"pod_motor": self.motor, "kv_nominal": plant.nominal_kv(self.motor)}}
        if args and "level" in args:
            doc["meta"]["level"] = level   # as the robot records it (decision 266)
        return doc, "DONE", ""

    def apply(self, values, reason):
        self.g.update(values)
        # As the robot does (LiveGains): a change to a shared PID applies that loop's whole shared PID to
        # every pod, whose own then reads the same.
        for loop in {k.partition("/")[0] for k in values if k.partition("/")[0] in ("Steer", "Drive") and k.partition("/")[2] in PID}:
            for m in self.mods:
                for name in PID:
                    self.g[f"Pod/{m}/{loop}/{name}"] = self.g.get(f"{loop}/{name}", 0.0)
        return "Applied."

    def current_limit_fix(self, amps):
        return None

    def invert_fix(self, module, what):
        return None

    def config_problems(self):
        return []

    def on_floor(self):
        return self.surface == "floor"

    def context(self, loop):
        return {}


# ---------------------------------------------------------------------------- one mechanism


class SystemTune(_Loop):
    """The auto-tuner for one mechanism: its step test each round, the first change its report
    offers (to its own ``Name/k`` gains, kept inside the robot's allowed range), and at the end the
    gains of its best round (lowest cost). A change that makes a round much worse than the best
    (``WORSE`` times its cost) is backed out at once, and that change, that way, isn't tried again:
    the next one the best round's report offered is. (A code that holds a position in the SPARK's
    own loop gives it no speed, so a kV there only pushes it off: the physics are right, the code
    can't use them.) It finishes when it meets every goal; it stops for a person when nothing it
    may try is left, the advice isn't a gain change, two rounds don't beat its best, or after
    ``max_rounds``. ``runner`` is a :class:`RobotSystemRunner` or a :class:`PracticeSystemRunner`."""

    WORSE = 2.0       # a step on the way (kG before kV) can cost more for a round; a wrong one costs far more

    def __init__(self, runner, name, max_rounds=MAX_ROUNDS):
        self._init_loop(runner, max_rounds)
        self.name = name
        self.rounds = []          # {round, gains, cost, score, advice, why, run}
        self.best = None
        self.status, self.reason = "tuning", ""
        self.stalls = 0
        self.seen = set()
        self.banned = set()       # (gain, "set"/"up"/"down") that made it much worse
        self.in_code = None       # decision 525: what the last run asked a person to check in the mechanism's code
        self.last = None          # the change made after the last round

    def to_json(self):
        return {"system": self.name, "state": self.state, "message": self.message, "round": self.round,
                "max_rounds": self.max_rounds, "status": self.status, "reason": self.reason,
                "rounds": self.rounds, "best": self.best, "best_gains": self.best_gains()}

    def best_gains(self):
        return dict(self.best["gains"]) if self.best else {}

    def _clamp(self, values):
        """The change kept inside the gains' allowed ranges, and to this mechanism's own gains."""
        ranges = self.runner.ranges()
        out = {}
        for k, v in values.items():
            if not k.startswith(self.name + "/"):
                continue
            lo, hi = ranges.get(k, (float("nan"), float("nan")))
            if lo == lo and v < lo:
                v = lo
            if hi == hi and v > hi:
                v = hi
            out[k] = v
        return out

    def _finish(self, status, reason):
        self.status, self.reason = status, reason

    def run(self):
        while not self._stop:
            if self.round >= self.max_rounds:
                self._finish("stopped", f"{self.max_rounds} rounds without meeting every goal.")
                break
            gains = self.runner.gains()
            doc = self._test("system_step", f"{self.name}'s step test")
            if doc is None:
                break
            rep = self.runner.report(dict(doc, gains=gains))
            cost = rep.get("cost")
            options = rep.get("options") or ([rep["next"]] if rep.get("next") else [])
            entry = {"round": self.round + 1, "gains": {k: v for k, v in gains.items() if k.startswith(self.name + "/")},
                     "cost": cost, "score": rep.get("score"), "advice": None, "why": None,
                     "summary": rep.get("summary"), "run": doc.get("_run"), "options": options}
            self.rounds.append(entry)
            self.round += 1
            if cost is None:
                self._finish("stopped", "Needs a person: " + (rep.get("summary") or "this run can't be judged."))
                break
            worse = self.best is not None and self.last and cost > self.WORSE * self.best["cost"] + 1
            if worse:
                # Back out at once, and don't try that change that way again: the best round's next offer.
                self.banned.add(self.last)
                gains = dict(self.runner.gains(), **self.best["gains"])
                self.runner.apply({k: v for k, v in self.best["gains"].items() if self.runner.gains().get(k) != v},
                                  f"Auto-tune {self.name}: round {self.round} was worse, back to round {self.best['round']}'s gains")
                options = self.best["options"]
                entry["advice"] = f"Much worse: back to round {self.best['round']}'s gains, and {self.last[0].split('/')[-1]} that way is off the list."
            elif self.best is None or cost < self.best["cost"]:
                self.best, self.stalls = entry, 0
            elif not (self.last and self.last[1] == "set"):
                self.stalls += 1   # a kG or kV it had none of is a step on the way (see WORSE), not a round wasted
            if not worse and options and options[0]["action"]["type"] == "save":
                entry["advice"] = options[0]["title"]
                self._finish("done", "Meets every goal.")
                break
            if self.stalls >= STALL:
                self._finish("stopped", f"{STALL} rounds without beating its best: it goes back to round {self.best['round']}'s gains.")
                break
            # Decision 525: a feedforward its own code holds is for a person to check, and no reason to stop
            # before kP was tried: said at the end, and the next change the tuner can make is made.
            self.in_code = next((o["title"] for o in options if o.get("in_code")), None)
            nxt = next((o for o in options if not o.get("in_code") and (o["action"]["type"] != "gains"
                        or systems.change_key(o["action"]["values"], gains) not in self.banned)), None)
            if nxt is None and self.in_code:
                self._finish("stopped", "Needs a person.")
                break
            if not worse:
                entry["advice"], entry["why"] = (nxt["title"], nxt.get("why")) if nxt else (None, None)
            if not nxt or nxt["action"]["type"] != "gains":
                self._finish("stopped", f"Needs a person: {nxt['title']}." if nxt else "Needs a person: every change it could try made it worse.")
                break
            if worse:
                entry["advice"] += f" Next: {nxt['title']}."
            change = self._clamp(nxt["action"]["values"])
            if not change or all(gains.get(k) == v for k, v in change.items()):
                self._finish("stopped", f"Needs a person: {nxt['title']}, but the gain is already at the end of its range.")
                break
            key = tuple(sorted(change.items()))
            if key in self.seen:
                self._finish("stopped", "The same advice again, with nothing left to change.")
                break
            self.seen.add(key)
            self.last = systems.change_key(change, gains)
            self.runner.apply(change, f"Auto-tune {self.name}, round {self.round}")
        if self.in_code and self.reason and self.status != "done":
            self.reason = f"{self.reason} {self.in_code}."
        if self.best:
            now = self.runner.gains()
            back = {k: v for k, v in self.best["gains"].items() if now.get(k) != v}
            if back:
                self.runner.apply(back, f"Auto-tune {self.name}: back on its best gains")
        if self.state != "stopped":
            self.state = "stopped" if self._stop else "finished"
            if not self._stop:
                self.message = (f"Finished: {self.reason} " if self.reason else "Finished. ") + (
                    f"It is on round {self.best['round']}'s gains, its best; Save writes them to slothtune.json."
                    if self.best else "")
        if self._stop and self.status == "tuning":
            self.status, self.reason = "stopped", self.message or "Stopped."


class ModelTune(_Loop):
    """Model-based auto-tune (decision 75) for one mechanism.

    1. Measure it: ``system_id`` on blocks, the robot's code paused, its SPARK run by voltage.
       (Decision 516: when its code hasn't closed its loop since it started, step 3's baseline runs before this.)
    2. Fit its physics and work every gain out from them at once (:func:`systems.id_report`): LQR
       for a position loop, SIMC for a speed loop, MAXMotion's limits, voltage compensation from the
       battery it held, only the gains the mode its code runs the SPARK in uses.
    3. Check: the step test with the gains it has first (the baseline: what the model must beat),
       then with the model's, each judged as every step test is (its cost).
    4. Trim the one setting the model leaves open, how hard the loop pushes (``aggressiveness``,
       half to double): a check that overshoots or rings more than the model said goes softer,
       one that is clean goes harder, then one between the two best. At most ``max_checks``.
       A speed loop (flywheel, roller) first checks kP alone (decision 302: with good feedforward a
       speed loop rarely needs kI, and kI is what winds up); short of every goal, it checks the PI
       gains too and trims only the better of the two.
    5. End on the best check's gains. A first check that meets every goal ends it at once; a
       best that doesn't beat the baseline, or still rings, puts back what it started on.

    Nothing is written to a file: Save writes the gains to slothtune.json as usual."""

    MAX_CHECKS = 4
    SOFT, HARD = 0.5, 2.0
    ACCEPT_OVERSHOOT = 15.0   # the best check must settle and overshoot no more than this (percent)

    def __init__(self, runner, name, max_checks=MAX_CHECKS):
        self._init_loop(runner, max_checks + 2)
        self.name = name
        self.max_checks = max_checks
        self.report = None
        self.checks = []
        self.best = None
        self.before = None
        self.baseline = None
        self.changed = False
        self.status, self.reason = "tuning", ""

    def to_json(self):
        r = self.report or {}
        return {"system": self.name, "mode": "model", "state": self.state, "message": self.message,
                "round": self.round, "max_rounds": self.max_rounds, "status": self.status, "reason": self.reason,
                "model": {k: r.get(k) for k in ("summary", "model", "shown", "fit", "delay_s", "filter", "volts_comp",
                                                 "findings", "current", "ratio_v", "applied_volts", "model_save")} if r else None,
                "run": r.get("_run"), "baseline": self.baseline, "checks": self.checks, "best": self.best,
                "best_gains": self.best_gains(), "before": self.before}

    def best_gains(self):
        best = self.best   # the tuning thread may clear it meanwhile
        return dict(best["gains"]) if best else {}

    def _finish(self, status, reason):
        self.status, self.reason = status, reason

    def _applied(self, values, reason):
        """Applies gains and makes sure the robot took them: its sentence, then the gains read back. A
        check on gains the robot refused would be judged as the model's. True when they took."""
        status = self.runner.apply(values, reason) or ""
        ok = (status.startswith("Applied") or status.startswith("Nothing changed")) and "REFUSED" not in status
        for _ in range(10 if ok else 0):
            now = self.runner.gains()
            if all(k in now and abs(now[k] - v) <= 1e-6 * max(1.0, abs(v)) for k, v in values.items()):
                return True
            time.sleep(0.1)
        self.message = f"Needs a person: the robot didn't take the gains ({status or 'no answer'})."
        self._finish("stopped", self.message)
        return False

    @staticmethod
    def _variant(integral):
        return "" if integral is None else ", P only" if not integral else ", PI"

    def _check(self, agg, integral=True):
        # Predicted on the check's own step test: its profile and its move (code units; the basis converts).
        args = getattr(self.runner, "args", None) or {}
        basis = dict(self.report["basis"], test={k: args.get(k) for k in ("vmax", "amax", "a", "b")})
        comp = systems.model_gains(basis, agg, integral=integral)
        said = f"the model's gains at {agg:g}x{self._variant(comp.get('integral'))}"
        self.changed = True
        if not self._applied(comp["apply"], f"Model-based tune {self.name}: {said}"):
            return None
        doc = self._test("system_step", f"check {len(self.checks) + 1}, {said}")
        if doc is None:
            return None
        rep = self.runner.report(dict(doc, gains=self.runner.gains()))
        moves = rep.get("moves") or []
        measured = {"overshoot_pct": max((m["overshoot_pct"] for m in moves), default=None),
                    "error_pct": max((abs(m["error_pct"]) for m in moves), default=None),
                    "settled": all(m["settle_s"] is not None for m in moves) if moves else None,
                    "settle_s": max((m["settle_s"] for m in moves if m["settle_s"] is not None), default=None),
                    "buzz_v": max((m.get("buzz_v") or 0 for m in moves), default=None)}
        entry = {"check": len(self.checks) + 1, "aggressiveness": agg, "integral": comp.get("integral"),
                 "gains": comp["apply"],
                 "cost": rep.get("cost"), "score": rep.get("score"), "summary": rep.get("summary"),
                 "measured": measured, "predicted": comp["predicted"], "run": doc.get("_run"),
                 "meets": bool((rep.get("options") or [{}])[0].get("action", {}).get("type") == "save"),
                 "limit": rep.get("limit")}   # decision 528: a limit it hit, which no gains get past
        self.checks.append(entry)
        self.round += 1
        if entry["cost"] is not None and (self.best is None or entry["cost"] < self.best["cost"]):
            self.best = entry
        return entry

    def _baseline(self):
        """The step test with the gains it has now: what the model's must beat."""
        doc = self._test("system_step", "the step test with the gains it has now")
        if doc is None:
            return None
        rep = self.runner.report(dict(doc, gains=self.runner.gains()))
        moves = rep.get("moves") or []
        self.baseline = {"check": 0, "cost": rep.get("cost"), "summary": rep.get("summary"), "run": doc.get("_run"),
                         "gains": dict(self.before),
                         "measured": {"overshoot_pct": max((m["overshoot_pct"] for m in moves), default=None),
                                      "error_pct": max((abs(m["error_pct"]) for m in moves), default=None),
                                      "settled": all(m["settle_s"] is not None for m in moves) if moves else None}}
        self.round += 1
        return self.baseline

    def _next_trim(self, integral=None):
        """The next aggressiveness: away from the first check toward what it lacked, then between.
        ``integral``: a speed loop trims only the variant (P only or PI) that did better."""
        mine = [c for c in self.checks if c.get("integral") == integral]
        tried = sorted(c["aggressiveness"] for c in mine)
        judged = [c for c in mine if c["cost"] is not None]
        if len(judged) == 1:
            c = judged[0]
            m, p = c["measured"], c["predicted"]
            rough = (m["settled"] is False or (m["overshoot_pct"] or 0) > (p.get("overshoot_pct") or 0) + 5
                     or (m.get("buzz_v") or 0) > systems.BUZZ_V)   # a buzz is kD too hard: softer
            return 0.6 if rough else 1.6
        by = sorted(judged, key=lambda c: c["cost"])
        a, b = by[0]["aggressiveness"], by[1]["aggressiveness"]
        if by[0]["aggressiveness"] in (min(tried), max(tried)):
            # The best is at an end: one more step past it, inside half to double.
            nxt = a * (a / b) if a != b else a * 1.25
            nxt = min(self.HARD, max(self.SOFT, nxt))
        else:
            nxt = math.sqrt(a * b)
        return None if any(abs(nxt - x) < 0.05 for x in tried) else round(nxt, 3)

    def run(self):
        self.before = {k: v for k, v in self.runner.gains().items() if k.startswith(self.name + "/")}
        try:
            self._run()
        except BaseException:
            # Whatever went wrong, the mechanism doesn't keep a check's untested gains.
            if self.before and self.changed:
                try:
                    now = self.runner.gains()
                    back = {k: v for k, v in self.before.items() if now.get(k) != v}
                    if back:
                        self.runner.apply(back, f"Model-based tune {self.name}: back to the gains it started with")
                except Exception:  # noqa: BLE001 - the original error is the one to report
                    pass
            raise

    def _open_so_far(self):
        """Decision 516: its code has run its SPARK only open loop since it started (a shooter at rest): which
        gains it uses isn't known until it runs. The step test makes its code run it."""
        ask = getattr(self.runner, "control_now", None)
        return bool(ask) and ask() in ("DutyCycle", "Voltage")

    def _run(self):
        # The baseline first then, not after: it has to be run either way, and the measuring run can use what it shows.
        doc = None if self._open_so_far() and self._baseline() is None else self._test("system_id", f"measuring {self.name}")
        if doc is None:
            # Decision 638: a mechanism the simulator has no physics for isn't jammed.
            cut = (self.stopped_run or (None,))[0]
            if cut and cut.get("env") == "SIM" and cut.get("test") == "system_id" \
                    and self.runner.id_report(cut).get("summary") == systems.SIM_STILL:
                self.message = "Stopped. " + systems.SIM_STILL
            if self.status == "tuning":
                self._finish("stopped", self.message or "Stopped.")
        else:
            rep = self.runner.id_report(doc)
            self.report = dict(rep, _run=doc.get("_run"))
            self.round += 1
            if not rep.get("basis"):
                self._finish("stopped", "Needs a person: " + (rep.get("summary") or "the run couldn't be fitted."))
            elif not rep["computed"]["apply"]:
                self._finish("stopped", "Needs a person: nothing to apply. " + (rep["computed"].get("note") or ""))
            elif self.baseline is None and self._baseline() is None:
                if not self._stop:
                    self._finish("stopped", self.message or "The baseline step test stopped part-way.")
            else:
                agg = 1.0
                speed = self.report["basis"]["kind"] not in ("ELEVATOR", "PIVOT")
                variant = False if speed else None   # a speed loop: kP alone first
                while not self._stop and len(self.checks) < self.max_checks and agg is not None:
                    entry = self._check(agg, integral=variant is not False)
                    if entry is None:
                        # The check stopped part-way (an abort, the deadman for good): a person's call.
                        if not self._stop:
                            self._finish("stopped", self.message or "A check run stopped part-way.")
                        break
                    if entry["cost"] is None:
                        self._finish("stopped", "Needs a person: " + (entry["summary"] or "the check run can't be judged."))
                        break
                    if entry["meets"] and len(self.checks) == 1:
                        self._finish("done", "The model's gains meet every goal on the first check"
                                             + (", on kP alone (kI 0)." if speed else "."))
                        break
                    if speed and len(self.checks) == 1:
                        variant = True    # kP alone fell short: the PI gains at the same push next
                        continue
                    if speed and len(self.checks) == 2:
                        if entry["meets"]:
                            self._finish("done", "kP alone fell short; the model's PI gains meet every goal.")
                            break
                        p_only, pi = self.checks
                        variant = pi["cost"] < p_only["cost"]   # trim whichever did better
                    agg = self._next_trim(variant if speed else None)
                base = self.baseline or {}
                if self.status == "tuning" and self.best and base.get("cost") is not None \
                        and self.best["cost"] >= base["cost"]:
                    self._finish("done", f"The gains it had (cost {base['cost']:.3g}) were already as good as the "
                                         f"model's best (cost {self.best['cost']:.3g}): it keeps them.")
                    self.best = None
                if self.status == "tuning" and self.best:
                    m = self.best["measured"]
                    band = 2.0 if self.report["basis"]["kind"] in ("ELEVATOR", "PIVOT") else 3.0
                    off = (m["error_pct"] or 0) > band
                    if (m["settled"] is False and off) or (m["overshoot_pct"] or 0) > self.ACCEPT_OVERSHOOT:
                        # Even the best check doesn't behave: the model is off for this mechanism. Put
                        # back what it started on rather than leave it on gains that ring.
                        p = self.best["predicted"]
                        self._finish("stopped", (
                            f"Needs a person: the best check still {'never settled' if m['settled'] is False else 'overshot'}"
                            f" ({m['overshoot_pct'] or 0:.0f}% against the model's {p.get('overshoot_pct') or 0:.0f}%), so "
                            "the model doesn't match it: something loose, a delay it didn't measure, or a filter. It is "
                            "back on the gains it started with."))
                        self.best = None
                    else:
                        self._finish("done", f"{len(self.checks)} checks: the best was {self.best['aggressiveness']:g}x"
                                             f"{self._variant(self.best.get('integral'))} (cost {self.best['cost']:.3g})."
                                             + (f" {self.best['limit']}." if self.best.get("limit") else ""))
        if self.best:
            now = self.runner.gains()
            back = {k: v for k, v in self.best["gains"].items() if now.get(k) != v}
            if back:
                self.runner.apply(back, f"Model-based tune {self.name}: back on its best check's gains")
        elif self.before and self.changed:
            # No check to keep (one stopped part-way, or none behaved): what it started on, every gain.
            now = self.runner.gains()
            back = {k: v for k, v in self.before.items() if now.get(k) != v}
            if back:
                self.runner.apply(back, f"Model-based tune {self.name}: back to the gains it started with")
        if self.state != "stopped":
            self.state = "stopped" if self._stop else "finished"
            if not self._stop:
                self.message = (f"Finished: {self.reason} " if self.reason else "Finished. ") + (
                    f"It is on check {self.best['check']}'s gains; Save writes them to slothtune.json." if self.best else "")
        if self._stop and self.status == "tuning":
            self.status, self.reason = "stopped", self.message or "Stopped."


class RobotSystemRunner:
    """One mechanism on the connected robot, through the tool's session: its live gains (and their
    allowed ranges) as the robot reports them, its step test with the Systems tab's arguments, and
    for the model-based tune its measuring run with ``id_args``."""

    def __init__(self, session, name, args, id_args=None):
        self.s, self.name, self.args, self.id_args = session, name, dict(args), dict(id_args or {})

    def _system(self):
        return systems.with_mode(self.s.project, next((x for x in self.s.link.systems() if x["name"] == self.name), None))

    def control_now(self):
        """The mode its code runs its SPARK in ("Position", ...): what the robot has seen since it started, or
        else what its code says (decision 520). "" when neither knows."""
        return self._system().get("control") or ""

    def gains(self):
        return {f"{self.name}/{k}": g["value"] for k, g in (self._system().get("gains") or {}).items()}

    def ranges(self):
        return {f"{self.name}/{k}": (g.get("min", float("nan")), g.get("max", float("nan")))
                for k, g in (self._system().get("gains") or {}).items()}

    def run(self, test):
        res, doc, path = self.s.run_test_sync(test, "ALL", self.id_args if test == "system_id" else self.args)
        if doc is not None and path:
            doc = dict(doc, _run=path)
        return doc, res.outcome if res.accepted else "REFUSED", res.message

    def report(self, doc):
        return advisor.analyze(doc, doc.get("gains"), **advisor.robot_context(self.s.project))

    def id_report(self, doc):
        return systems.id_report(doc, systems.settings(self.s.project).get(self.name), self._system(),
                                 systems.system_motor(self.s.link.motors().get("motors") or [], self._system()))

    def apply(self, values, reason):
        return self.s.link.set_system_gains(values)


class PracticeSystemRunner:
    """A made-up mechanism on its own gains, for the tests and practice: an elevator (meters, with
    gravity) or a flywheel (rad/s) as a DC motor with friction and inertia, run through the same
    step test the robot runs (a trapezoid move, then a hold, ``moves`` times). The controller sees
    the mechanism ``delay_s`` late, as a real one's sensor and loop do, so too much kP rings.
    ``position_only`` models code that gives its controller only a position (a SPARK in plain
    position mode): its kV multiplies the position, not a speed."""

    PLANTS = {"ELEVATOR": {"kS": 0.15, "kG": 0.45, "kV": 9.0, "kA": 0.35},
              "FLYWHEEL": {"kS": 0.2, "kG": 0.0, "kV": 0.021, "kA": 0.004}}
    ARGS = {"ELEVATOR": {"a": 0.2, "b": 0.8, "vmax": 0.6, "amax": 3.0, "hold_s": 1.0, "moves": 2},
            "FLYWHEEL": {"a": 200.0, "b": 400.0, "vmax": 400.0, "amax": 800.0, "hold_s": 1.5, "moves": 2}}

    # A SPARK in practice (``spark=True``): its gains in REV's units, run at 1 kHz in ``control`` mode;
    # its speed reading in RPM-like units (SPEED_UNITS per position unit a second) through a filter.
    SPEED_UNITS = 60.0
    FILTER_S = 0.02
    SPARK_GAINS = {"kP": (0, 1000), "kI": (0, 100), "kD": (0, 1e5), "kS": (0, 4), "kV": (0, 20), "kA": (0, 20),
                   "kG": (-12, 12), "kCos": (-12, 12), "mmCruise": (0, 1e6), "mmAccel": (0, 1e7), "vComp": (0, 13),
                   "iZone": (0, 1e6)}

    def __init__(self, name="Elevator", kind="ELEVATOR", gains=None, args=None, ranges=(0.0, 1000.0), delay_s=0.03,
                 position_only=False, spark=False, control=None):
        self.name, self.kind = name, kind
        self.g = {f"{name}/{k}": float(v) for k, v in (gains or {"kP": 4.0, "kD": 0.0, "kS": 0.0, "kV": 0.0, "kG": 0.0}).items()}
        self.args = dict(self.ARGS[kind], **(args or {}))
        self.p = dict(self.PLANTS[kind])
        self.lo, self.hi = ranges
        self.delay = max(0, round(delay_s / 0.01))
        self.position_only = position_only
        self.spark = spark
        self.control = control or ("Position" if kind == "ELEVATOR" else "Velocity")
        if spark:
            self.g = {f"{name}/{k}": 0.0 for k in self.SPARK_GAINS}
            self.g.update({f"{name}/{k}": float(v) for k, v in (gains or {"kP": 1.0}).items()})
        self.runs = 0

    def gains(self):
        return dict(self.g)

    def ranges(self):
        if self.spark:
            return {f"{self.name}/{k}": r for k, r in self.SPARK_GAINS.items()}
        return {k: (self.lo, self.hi) for k in self.g}

    def registered(self):
        """The robot's view of it, as :meth:`link.systems` gives it."""
        return {"name": self.name, "kind": self.kind, "units": "meters" if self.kind == "ELEVATOR" else "rad/s",
                "control": self.control, "min": 0.0, "max": 1.0,
                "gains": {k.split("/", 1)[1]: {"value": v, "min": self.ranges()[k][0], "max": self.ranges()[k][1]}
                          for k, v in self.g.items()}}

    def id_report(self, doc):
        return systems.id_report(doc, None, self.registered(),
                                 {"motor": "NEO V1.1", "limit_a": 40, "count": 1, "controller": "SPARK MAX"})

    def apply(self, values, reason):
        self.g.update(values)
        return "Applied."

    def report(self, doc):
        return systems.step_report(doc, None, doc.get("gains"))

    def _profile(self, x0, x1, vmax, amax, dt):
        """A trapezoid move from x0 to x1: [(position, speed)] each dt."""
        d, s = abs(x1 - x0), 1 if x1 >= x0 else -1
        ta = vmax / amax
        if amax * ta * ta > d:
            ta = (d / amax) ** 0.5
            vmax = amax * ta
        tc = (d - amax * ta * ta) / vmax if vmax else 0.0
        out, t, total = [], 0.0, 2 * ta + tc
        while t < total:
            if t < ta:
                p, v = 0.5 * amax * t * t, amax * t
            elif t < ta + tc:
                p, v = 0.5 * amax * ta * ta + vmax * (t - ta), vmax
            else:
                r = total - t
                p, v = d - 0.5 * amax * r * r, amax * r
            out.append((x0 + s * p, s * v))
            t += dt
        out.append((x1, 0.0))
        return out

    def _filtered(self, speeds):
        """A SPARK's speed reading: a moving average FILTER_S long, in its speed units."""
        n = max(1, int(round(self.FILTER_S / 0.001)))
        out, acc = [], []
        for v in speeds:
            acc.append(v)
            if len(acc) > n:
                acc.pop(0)
            out.append(sum(acc) / len(acc) * self.SPEED_UNITS)
        return out

    def _step_plant(self, x, v, u, h):
        P = self.p
        positional = self.kind == "ELEVATOR"
        grav = P["kG"] if positional else 0.0
        if v == 0 and abs(u - grav) <= P["kS"]:
            return x, 0.0
        acc = (u - grav - P["kS"] * (1 if (v or (u - grav)) > 0 else -1) - P["kV"] * v) / P["kA"]
        nv = v + acc * h
        if v and nv * v < 0:
            nv = 0.0
        return x + nv * h, nv

    def _identify(self):
        """system_id on the practice mechanism: its hold, slow ramps and quick steps each way, the
        volts held each 20 ms loop, a row a loop, as the robot records it."""
        P, h, loop = self.p, 0.001, 0.02
        positional = self.kind == "ELEVATOR"
        g0 = P["kG"] if positional else 0.0
        plan = []
        if positional:
            for sgn in (1, -1):
                plan += [(lambda s, sgn=sgn: g0 + sgn * (P["kS"] + 0.3 + 0.4 * s), 3.0, 2), (lambda s: g0, 0.6, 1)]
            for sgn in (1, -1):
                plan += [(lambda s, sgn=sgn: g0 + sgn * 3.0, 0.35, 3), (lambda s: g0, 0.6, 1)]
        else:
            plan += [(lambda s: min(8.0, 1.0 * s), 8.0, 2), (lambda s: max(0.0, 8.0 - 1.0 * s), 8.0, 2),
                     (lambda s: 4.0, 1.5, 3), (lambda s: 4.0 / 3, 1.5, 3), (lambda s: 0.0, 0.5, 1)]
        x, v, loops = (0.3 if positional else 0.0), 0.0, 0
        rows = {k: [] for k in ("t", "pos", "vel", "cmd", "volts0", "stage", "loop", "batt", "spos", "svel")}
        speeds = []
        for f, dur, stage in plan:
            k = 0
            while k * loop < dur - 1e-9:
                u = max(-12.0, min(12.0, f(k * loop)))
                for _ in range(int(round(loop / h))):
                    x, v = self._step_plant(x, v, u, h)
                    speeds.append(v)
                sv = self._filtered(speeds[-int(round(self.FILTER_S / h)):])[-1]
                for key, val in (("t", loops * loop), ("pos", x if positional else float("nan")), ("vel", v),
                                 ("cmd", u), ("volts0", u), ("stage", stage), ("loop", loops),
                                 ("batt", 12.4 - 0.08 * abs(u)), ("spos", x), ("svel", sv)):
                    rows[key].append(val)
                loops += 1
                k += 1
        units = "meters" if positional else "rad/s"
        return {"test": "system_id", "outcome": "DONE", "env": "PRACTICE", "practice": True, "channels": rows,
                "notes": [f"system: {self.name} ({self.kind}, {units})", "motor 0: practice (driven)"],
                "meta": {"min": 0.0, "max": 1.0, "lo": 0.05, "hi": 0.95, "vmax": self.args["vmax"]} if positional
                else {"vmax": self.args["vmax"]}}

    def _spark_step(self):
        """The step test with a SPARK's own loop: REV's units, 1 kHz, in ``control`` mode."""
        name, a, h = self.name, self.args, 0.001
        g = lambda k: self.g.get(f"{name}/{k}", 0.0)   # noqa: E731
        positional = self.kind == "ELEVATOR"
        vcomp = g("vComp") or 12.0
        x, v = (a["a"] if positional else 0.0), 0.0
        rows = {k: [] for k in ("t", "pos", "vel", "sp", "goal", "volts0", "svel")}
        start = x if positional else 0.0
        targets = [a["b"] if i % 2 == 0 else a["a"] for i in range(int(a["moves"]))]
        t, e_prev, integ = 0.0, None, 0.0
        speeds, held = [], None
        mm = self.control.startswith("MAXMotion")
        cruise = (g("mmCruise") / self.SPEED_UNITS) if g("mmCruise") else a["vmax"]
        accel = (g("mmAccel") / self.SPEED_UNITS) if g("mmAccel") else a["amax"]
        mp, mv = x, 0.0   # MAXMotion's own profile state, chasing the goal the code gives it
        for target in targets:
            prof = self._profile(start, target, a["vmax"], a["amax"], h)
            prof += [(target, 0.0)] * int(a["hold_s"] / h)
            prev_v = 0.0
            for i, (p_sp, v_sp) in enumerate(prof):
                acc_sp = (v_sp - prev_v) / h
                prev_v = v_sp
                if held is None or i % 20 == 0:
                    held = (p_sp, v_sp, acc_sp)   # the code's goal reaches the SPARK each 20 ms loop
                hp, hv, ha = held
                if mm and positional:
                    # MAXMotion: its own trapezoid toward that goal, never past cruise or acceleration.
                    gap = hp - mp
                    stop = mv * mv / (2 * accel) if accel > 0 else 0.0
                    want = (cruise if gap > 0 else -cruise) if abs(gap) > stop else 0.0
                    dv_ = max(-accel * h, min(accel * h, want - mv))
                    if abs(gap) < 1e-6 and abs(mv) < accel * h:
                        mp, mv, dv_ = hp, 0.0, 0.0
                    mv += dv_
                    mp += mv * h
                    hp, hv, ha = mp, mv, dv_ / h
                if positional:
                    e = hp - x
                    ff = g("kG")
                    if mm:
                        ff += g("kS") * (1 if hv > 0 else -1 if hv < 0 else 0) + g("kV") * hv + g("kA") * ha
                else:
                    # A flywheel's profile is of its speed: hp is the speed asked, hv how fast it ramps.
                    sv = self._filtered(speeds[-int(round(self.FILTER_S / h)):] or [0.0])[-1]
                    e = hp * self.SPEED_UNITS - sv
                    ff = g("kS") * (1 if hp > 0 else 0) + g("kV") * hp * self.SPEED_UNITS
                d = 0.0 if e_prev is None else e - e_prev
                e_prev = e
                # REV's iZone: outside it the integral is reset, so it can't wind up over a spin-up.
                integ = 0.0 if g("iZone") and abs(e) > g("iZone") else integ + e
                u = ff + vcomp * (g("kP") * e + g("kD") * d + g("kI") * integ)
                u = max(-12.0, min(12.0, u))
                x, v = self._step_plant(x, v, u, h)
                speeds.append(v)
                if i % 10 == 0:
                    for key, val in (("t", round(t, 4)), ("pos", x if positional else v), ("vel", v),
                                     ("sp", p_sp), ("goal", target), ("volts0", u),
                                     ("svel", self._filtered(speeds[-int(round(self.FILTER_S / h)):])[-1])):
                        rows[key].append(val)
                t += h
            start = target
        units = "meters" if positional else "rad/s"
        return {"test": "system_step", "outcome": "DONE", "env": "PRACTICE", "practice": True, "channels": rows,
                "notes": [f"system: {name} ({self.kind}, {units})"], "meta": {"min": 0.0, "max": 1.0} if positional else {},
                "mechanism": {"registered": {"control": self.control}}}

    def run(self, test):
        self.runs += 1
        if test == "system_id":
            return self._identify(), "DONE", ""
        if self.spark:
            return self._spark_step(), "DONE", ""
        name, a = self.name, self.args
        g = lambda k: self.g.get(f"{name}/{k}", 0.0)   # noqa: E731
        P, dt = self.p, 0.01
        positional = self.kind == "ELEVATOR"
        x = a["a"] if positional else 0.0
        v = 0.0
        t_ch, pos, vel, sp, goal, volts = [], [], [], [], [], []
        targets = [a["b"] if i % 2 == 0 else a["a"] for i in range(int(a["moves"]))]
        start = x if positional else 0.0
        t = 0.0
        seen = [(x, v)] * (self.delay + 1)    # what the controller sees: the mechanism, delay_s ago
        ff_speed = (lambda p_, v_: p_) if self.position_only else (lambda p_, v_: v_)   # noqa: E731
        for target in targets:
            for p_sp, v_sp in self._profile(start, target, a["vmax"], a["amax"], dt) + [(target, 0.0)] * int(a["hold_s"] / dt):
                xs, vs = seen[0]
                if positional:
                    u = g("kS") * (1 if v_sp > 0 else -1 if v_sp < 0 else 0) + g("kG") + g("kV") * ff_speed(p_sp, v_sp) \
                        + g("kP") * (p_sp - xs) + g("kD") * (v_sp - vs)
                else:
                    u = g("kS") * (1 if p_sp > 0 else 0) + g("kV") * p_sp + g("kP") * (p_sp - vs)
                u = max(-12.0, min(12.0, u))
                fr = P["kS"] * (1 if v > 1e-6 else -1 if v < -1e-6 else 0)
                acc = (u - P["kG"] - fr - P["kV"] * v) / P["kA"]
                if abs(v) < 1e-6 and abs(u - P["kG"]) <= P["kS"]:
                    acc = 0.0
                v += acc * dt
                x += v * dt
                seen = seen[1:] + [(x, v)]
                t_ch.append(round(t, 4))
                pos.append(x)
                vel.append(v)
                sp.append(p_sp)
                goal.append(target)
                volts.append(u)
                t += dt
            start = target
        units = "meters" if positional else "rad/s"
        doc = {"test": "system_step", "outcome": "DONE", "env": "PRACTICE", "practice": True,
               "channels": {"t": t_ch, "pos": pos if positional else vel, "vel": vel, "sp": sp, "goal": goal, "volts0": volts},
               "notes": [f"system: {name} ({self.kind}, {units})"],
               "meta": {"min": 0.0, "max": 1.0} if positional else {}}
        return doc, "DONE", ""


def wait(tune, timeout=600.0):
    """Waits for a tune to stop (the tests and the command line)."""
    end = time.time() + timeout
    while tune.thread and tune.thread.is_alive() and time.time() < end:
        time.sleep(0.05)
    return tune.to_json()
