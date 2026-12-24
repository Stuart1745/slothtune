"""Stuart 12-21: a full Google Classroom with quizzes. tools/classroom/Code.gs fills the class.

It runs in Google Apps Script, so here node runs it against stand-ins for Google's services that record every
call. What they can't show is Google's own behavior: README.md lists what to look at on the first real run."""
import json
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CODE = os.path.join(ROOT, "tools", "classroom", "Code.gs")

FAKES = r"""
const fs = require("fs"), crypto = require("crypto");
const calls = [], props = {}, forms = {}, logs = [];
let ids = 0, now = 0, tick = 0, pageCode = 200, classes = [{ id: "c1", name: "Robotics 1", courseState: "ACTIVE", alternateLink: "https://classroom/c1" }], who = "teacher" + "@rawrobotics.org";
const lesson = k => ({ key: k, title: "Lesson " + k, url: "https://team.rawrobotics.org/learn/" + k });
const q = (k, n) => ({ lesson: k, q: "Question " + k + n + "?", choices: ["w", "x", "y", "z"], answer: n % 4, why: "Because of " + k + n + "." });
const doc = { format: 2, courses: [{ id: "robotics1", units: ["u01", "u02"].map((id, i) => ({ id, title: "T" + i, summary: "S" + i,
  lessons: [lesson(id + "a"), lesson(id + "b")], quizzes: [{ title: "T" + i, questions: [q(id + "a", 0), q(id + "a", 1), q(id + "b", 2)] }],
  tasks: [{ title: "Find it", prompt: "Find the main breaker." }] })) }] };
global.console = Object.assign({}, console, { log: s => logs.push(String(s)) });
const say = x => process.stdout.write(JSON.stringify(x));
const make = kind => (body, course) => { if (failOn && failOn === kind) { failOn = null; throw new Error("boom"); }
  calls.push({ kind, course, body }); return { id: kind + ++ids, topicId: kind + ids }; };
let failOn = null;
Date.now = () => (now += tick);
global.Classroom = { Courses: { list: () => ({ courses: classes }),
  create: b => { if (failOn === "class") { failOn = null; throw new Error("boom"); } calls.push({ kind: "class", body: b });
    const c = { id: "new", name: b.name, courseState: "PROVISIONED", alternateLink: "https://classroom/new" }; classes.push(c); return c; },
  patch: (b, id, opt) => { if (failOn === "on") { failOn = null; throw new Error("boom"); } calls.push({ kind: "on", body: b, id, opt });
    return Object.assign(classes.find(c => c.id === id), b); },
  Topics: { create: make("topic") },
  CourseWorkMaterials: { create: make("read") },
  CourseWork: { create: make("work"), patch: (body, course, id, opt) => calls.push({ kind: "patch", body, id, opt }) } } };
global.UrlFetchApp = { fetch: u => ({ getResponseCode: () => u.includes("rawrobotics") ? pageCode : 200, getContentText: () => JSON.stringify(doc) }) };
global.Session = { getEffectiveUser: () => ({ getEmail: () => who }) };
global.LockService = { getScriptLock: () => ({ tryLock: () => true, releaseLock() {} }) };
global.PropertiesService = { getScriptProperties: () => ({ getProperty: k => props[k] || null, setProperty: (k, v) => { props[k] = v; } }) };
global.Utilities = { DigestAlgorithm: { SHA_256: 1 }, Charset: { UTF_8: 1 }, base64Encode: b => b,
  computeDigest: (a, s) => crypto.createHash("sha256").update(s).digest("base64") };
class Item { constructor() { this.o = {}; } createChoice(v, ok) { return { v, ok }; } }
for (const m of ["setTitle", "setChoices", "setPoints", "setRequired", "setFeedbackForCorrect", "setFeedbackForIncorrect"]) Item.prototype[m] = function (v) { this.o[m] = v; return this; };
class Form { constructor(id) { this.id = id; this.items = []; this.o = {}; this.responses = []; }
  getId() { return this.id; } getPublishedUrl() { return "https://forms/" + this.id; } getItems() { return this.items.slice(); }
  deleteItem(i) { this.items.splice(this.items.indexOf(i), 1); } getResponses() { return this.responses; }
  addMultipleChoiceItem() { const i = new Item(); this.items.push(i); return i; } }
for (const m of ["setTitle", "setDescription", "setIsQuiz", "setCollectEmail", "setLimitOneResponsePerUser", "setShuffleQuestions"]) Form.prototype[m] = function (v) { this.o[m] = v; return this; };
global.FormApp = { create: t => { const f = new Form("f" + ++ids); forms[f.id] = f; calls.push({ kind: "form" }); return f; }, openById: id => forms[id],
  createFeedback: () => { const f = {}; const b = { setText: t => (f.text = t, b), addLink: (u, t) => (f.link = [u, t], b), build: () => f }; return b; } };
const { check, build, forget, CONFIG } = new Function(fs.readFileSync(process.argv[1], "utf8") + "; return { check, build, forget, CONFIG };")();
const shipped = CONFIG.units; CONFIG.units = 12;
const count = () => calls.reduce((n, c) => (n[c.kind] = (n[c.kind] || 0) + 1, n), {});
const fails = f => { try { f(); return ""; } catch (e) { return e.message; } };
"""


class Builder(unittest.TestCase):
    def run_js(self, body):
        out = subprocess.run(["node", "-e", FAKES + body, CODE], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        return json.loads(out.stdout)

    def test_the_first_run_fills_one_unit_to_look_at(self):
        r = self.run_js("CONFIG.units = shipped; const a = build(); const n = count(); CONFIG.units = 12; const b = build(); say({ shipped, a, n, b, all: count() });")
        self.assertEqual((r["shipped"], r["n"]["topic"], r["all"]["topic"]), (1, 1, 2))

    def test_check_changes_nothing(self):
        r = self.run_js("const p = check(); say({ p, n: calls.length, props, forms });")
        self.assertEqual(len(r["p"]), 12)            # topic, reading, form, questions, assignment, task; twice
        self.assertEqual((r["n"], r["props"], r["forms"]), (0, {}, {}))

    def test_a_build_makes_every_item_once_as_a_draft(self):
        r = self.run_js("const a = build(), n = count(); const b = build(); say({ a, b, n, again: count(), calls });")
        self.assertEqual(r["a"], {"done": True, "did": 12})
        self.assertEqual(r["b"], {"done": True, "did": 0}, "a second run finds nothing to do")
        self.assertEqual(r["n"], {"topic": 2, "read": 2, "form": 2, "work": 4})
        self.assertEqual(r["n"], r["again"])
        for c in r["calls"]:
            if c["kind"] in ("read", "work"):
                self.assertEqual(c["body"]["state"], "DRAFT", "students see nothing until the teacher posts it")
                self.assertTrue(c["body"]["topicId"].startswith("topic"))
        self.assertEqual({c["body"]["workType"] for c in r["calls"] if c["kind"] == "work"},
                         {"ASSIGNMENT", "SHORT_ANSWER_QUESTION"})
        quiz = next(c["body"] for c in r["calls"] if c["kind"] == "work" and c["body"]["workType"] == "ASSIGNMENT")
        self.assertNotIn("maxPoints", quiz, "383: practice, so Classroom calls it ungraded")
        self.assertIn("practice", quiz["title"])
        self.assertIn("doesn't count toward a grade", quiz["description"])
        self.assertTrue(quiz["materials"][0]["link"]["url"].startswith("https://forms/"))

    def test_the_quiz_marks_the_right_answer_and_says_why(self):
        r = self.run_js("build(); say(Object.values(forms)[0]);")
        self.assertTrue(r["o"]["setIsQuiz"])
        self.assertFalse(r["o"]["setLimitOneResponsePerUser"], "383: practice can be taken again")
        self.assertEqual(len(r["items"]), 3)
        for n, it in enumerate(r["items"]):
            right = [i for i, c in enumerate(it["o"]["setChoices"]) if c["ok"]]
            self.assertEqual(right, [n])
            self.assertEqual(it["o"]["setPoints"], 1)
            self.assertIn("Because of", it["o"]["setFeedbackForIncorrect"]["text"])
            self.assertIn("/learn/", it["o"]["setFeedbackForIncorrect"]["link"][0])

    def test_a_unit_with_two_quizzes_gets_two_forms_and_two_assignments_once(self):
        """Decision 384: more than 20 questions is two quizzes."""
        r = self.run_js("const u = doc.courses[0].units[0]; u.quizzes = [1, 2].map(k => ({ title: 'T0, part ' + k + ' of 2', questions: [q('u01' + 'ab'[k - 1], k)] }));"
                        "build(); const n = count(); build(); say({ n, again: count(), titles: calls.filter(c => c.kind === 'work').map(c => c.body.title),"
                        " links: calls.filter(c => c.kind === 'work' && c.body.materials).map(c => c.body.materials[0].link.url), items: Object.values(forms).map(f => f.items.length) });")
        self.assertEqual(r["n"], {"topic": 2, "read": 2, "form": 3, "work": 5})
        self.assertEqual(r["n"], r["again"])
        self.assertIn("Unit 1 practice quiz: T0, part 2 of 2", r["titles"])
        self.assertEqual(len(set(r["links"])), 3, "each assignment opens its own form")
        self.assertEqual(r["items"], [1, 1, 3])

    def test_a_changed_quiz_is_rewritten_in_place_unless_answered(self):
        r = self.run_js("build(); const f = Object.values(forms); f[1].responses = [1, 2];"
                        "doc.courses[0].units.forEach(u => { u.quizzes[0].questions[0].q = 'New words here?'; });"
                        "const b = build(); say({ b, n: count(), first: f[0].items.map(i => i.o.setTitle),"
                        " second: f[1].items.map(i => i.o.setTitle), logs });")
        self.assertEqual(r["n"]["form"], 2, "same form, same link")
        self.assertEqual(r["b"]["did"], 1)
        self.assertEqual(len(r["first"]), 3)
        self.assertIn("New words here?", r["first"])
        self.assertNotIn("New words here?", r["second"], "2 students answered it: left as it is")
        self.assertTrue(any("2 student(s) already answered" in s for s in r["logs"]))

    def test_a_run_cut_short_carries_on_without_a_second_copy(self):
        r = self.run_js("tick = 60000; const first = build(); let runs = 1, last; do { last = build(); } while (!last.done && ++runs < 30);"
                        "say({ first, last, n: count() });")
        self.assertFalse(r["first"]["done"])
        self.assertTrue(r["last"]["done"])
        self.assertEqual(r["n"], {"topic": 2, "read": 2, "form": 2, "work": 4})

    def test_google_failing_midway_doesnt_make_a_second_copy(self):
        r = self.run_js("failOn = 'work'; const e = fails(build); const b = build(); say({ e, b, n: count() });")
        self.assertEqual(r["e"], "boom")
        self.assertEqual(r["n"], {"topic": 2, "read": 2, "form": 2, "work": 4})

    def test_a_changed_task_is_patched_and_a_changed_reading_list_is_the_teachers(self):
        r = self.run_js("build(); const u = doc.courses[0].units[0]; u.tasks[0].prompt = 'Now sketch it.'; u.lessons.pop(); u.quizzes[0].questions.pop();"
                        "build(); say({ n: count(), patch: calls.filter(c => c.kind === 'patch'), logs });")
        self.assertEqual(r["n"]["read"], 2)
        self.assertEqual(r["patch"][0]["opt"], {"updateMask": "title,description"})
        self.assertTrue(any("reading list changed" in s for s in r["logs"]))

    def test_it_stops_before_making_anything_when_something_is_off(self):
        r = self.run_js("const out = {}; pageCode = 307; out.pages = fails(build); pageCode = 200;"
                        "const keep = classes; classes = [...keep, ...keep]; out.two = fails(build); classes = keep;"
                        "doc.courses[0].units[0].quizzes[0].questions[0].answer = 4; out.bad = fails(build); doc.format = 3; out.format = fails(build);"
                        "say({ out, n: calls.length });")
        self.assertIn("not live yet", r["out"]["pages"])
        self.assertIn("2 classes named", r["out"]["two"])
        self.assertIn("broken question", r["out"]["bad"])
        self.assertIn("newest Code.gs", r["out"]["format"])
        self.assertEqual(r["n"], 0)

    def test_it_makes_the_class_when_there_is_none_and_only_once(self):
        r = self.run_js("classes = []; const p = check(), quiet = calls.length; build(); build(); say({ p, quiet, n: count(), calls });")
        self.assertEqual(r["p"][0], 'Make the class "Robotics 1"')
        self.assertEqual(r["quiet"], 0, "check makes nothing")
        self.assertEqual((r["n"]["class"], r["n"]["on"], r["n"]["topic"]), (1, 1, 2))
        self.assertEqual(r["calls"][0]["body"]["ownerId"], "me")
        self.assertEqual((r["calls"][1]["body"], r["calls"][1]["opt"]), ({"courseState": "ACTIVE"}, {"updateMask": "courseState"}))

    def test_a_class_made_but_not_turned_on_is_finished_next_time(self):
        r = self.run_js("classes = []; failOn = 'class'; const no = fails(build); failOn = 'on'; const half = fails(build); build(); say({ no, half, n: count() });")
        self.assertIn("check that Classroom is on", r["no"])
        self.assertIn("not turned on", r["half"])
        self.assertEqual((r["n"]["class"], r["n"]["on"], r["n"]["topic"]), (1, 1, 2))

    def test_a_personal_account_is_refused(self):
        r = self.run_js("classes = []; who = 'someone' + '@gmail.com'; say({ c: fails(check), b: fails(build), n: calls.length });")
        self.assertIn("@rawrobotics.org", r["c"])
        self.assertIn("@rawrobotics.org", r["b"])
        self.assertEqual(r["n"], 0)

    def test_a_filled_class_that_went_missing_isnt_made_again(self):
        r = self.run_js("build(); classes = []; const e = fails(build); say({ e, n: count() });")
        self.assertIn("gone or renamed", r["e"])
        self.assertNotIn("class", r["n"])

    def test_it_never_fills_a_second_class(self):
        r = self.run_js("build(); classes = [{ id: 'c2', name: 'Robotics 1', courseState: 'ACTIVE', alternateLink: '' }]; const e = fails(build); say({ e, n: count() });")
        self.assertIn("another class", r["e"])
        self.assertEqual(r["n"]["topic"], 2)

    def test_it_asks_for_no_more_than_it_needs_and_deletes_nothing(self):
        with open(os.path.join(os.path.dirname(CODE), "appsscript.json"), encoding="utf-8") as fh:
            scopes = json.load(fh)["oauthScopes"]
        self.assertFalse([s for s in scopes if "rosters" in s or "profile" in s or s.endswith("/drive")], "no student list, no Drive")
        with open(CODE, encoding="utf-8") as fh:
            code = fh.read()
        self.assertNotRegex(code, r"\.(remove|setTrashed)\(|state: 'PUBLISHED'")


if __name__ == "__main__":
    unittest.main()
