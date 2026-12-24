"""Decision 353 (Stuart 12-19): the lessons for students outside Sloth Tune.

The team's site (and, through it, Google Classroom) shows Sloth Tune's lessons. web/learn.js stays the one
place they are written; this writes them out as plain data, lessons.json, which the site reads from this
public repo's main branch. Data, not code: nothing on the other side ever runs learn.js.

Run `py -3.12 tools/slothtune lessons` after changing a lesson; test_lessons_export_353 fails until it is.
"""
import html
import json
import os
import re
import subprocess

from . import course_export

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
OUT = os.path.join(HERE, "lessons.json")
FORMAT = 1

# learn.js is browser code: load it in node with the page's globals stubbed, and keep only its data.
_LOADER = r"""
const fs = require("fs");
const P = new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => "" : P, apply: () => P, construct: () => P });
global.document = P; global.window = global; global.App = P; global.$ = () => null; global.$$ = () => [];
global.localStorage = { getItem() { return null; }, setItem() {} };
global.addEventListener = () => {}; global.matchMedia = () => ({ matches: false, addEventListener() {} });
const [Learn, TEKS] = eval(process.argv.slice(1).map(f => fs.readFileSync(f, "utf8")).join("\n") + "\n;[Learn, TEKS]");
process.stdout.write(JSON.stringify({ L: Learn.L, UNITS: Learn.UNITS, LINK: Learn.LINK, TEKS }));
"""

# What a lesson's text may hold. The site re-checks it; this keeps the two sides honest.
KEEP = ("title", "short", "body", "tables", "credit", "see", "try")


# Every entity becomes the character it stands for (the site shows text, not a browser's entity table); only the
# four that keep HTML text unambiguous stay.
_ENTITY = re.compile(r"&(#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
KEPT_ENTITIES = {"lt", "gt", "amp", "quot"}


def _plain(x):
    if isinstance(x, str):
        return _ENTITY.sub(lambda m: m.group(0) if m.group(1) in KEPT_ENTITIES else html.unescape(m.group(0)), x)
    if isinstance(x, list):
        return [_plain(v) for v in x]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    return x


def _figure(f):
    return {k: f[k] for k in ("src", "alt", "caption", "credit", "year") if f.get(k) is not None}


def load():
    raw = subprocess.run(["node", "-e", _LOADER, os.path.join(WEB, "teks.js"), os.path.join(WEB, "learn.js")],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return json.loads(raw)


def build(data=None):
    data = data or load()
    lessons, quiz = {}, course_export.questions()
    for key, les in data["L"].items():
        out = {k: les[k] for k in KEEP if les.get(k) not in (None, "", [])}
        figs = ([les["figure"]] if les.get("figure") else []) + list(les.get("figures") or [])
        if figs:
            out["figures"] = [_figure(f) for f in figs]
        links = [{"url": data["LINK"][x][0], "label": data["LINK"][x][1]} for x in les.get("links", []) if x in data["LINK"]]
        if links:
            out["links"] = links
        if les.get("trainer"):
            out["trainer"] = True   # an interactive trainer: only in Sloth Tune itself
        lessons[key] = _plain(out)
        if key in quiz:
            lessons[key]["quiz"] = quiz[key]     # plain text, not HTML: shown exactly as written
    return {
        "format": FORMAT,
        "source": "https://github.com/Stuart1745/slothtune/blob/main/tools/slothtune/web/learn.js",
        "images": "tools/slothtune/web/",
        "chapters": [{"id": u["id"], "title": _plain(u["title"]), "lessons": u["lessons"]} for u in data["UNITS"]],
        "lessons": lessons,
    }


def text(doc=None):
    return json.dumps(doc or build(), ensure_ascii=False, indent=1) + "\n"


def write(path=OUT):
    body = text()
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    return path
