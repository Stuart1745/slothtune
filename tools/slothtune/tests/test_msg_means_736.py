"""Decision 736: in Robot messages, a message the tool knows says what it means and names its walk.

The watch on Troubleshoot's first page explains the first six things the robot reports and sends people to
Robot messages for the rest. That list had each message's own words, its count and its times: a person was
left to work out what "timed out while waiting for Periodic Status 0" asks of them. A message one of the
tool's patterns knows now carries what it means, the likely cause, what to try and the problems to walk
through, said once for each kind. The list is drawn again every two seconds; with links in it, a list whose
rows have not changed keeps them and only its times and counts are written again. The page's own functions are
run here in node on made-up messages."""

import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from slothtune import diagnose as D, server, watch

TOOL = Path(__file__).resolve().parents[1]
JS = (TOOL / "web" / "trouble.js").read_text(encoding="utf-8")
PART = JS[JS.index("  const ago = s => s < 60"):JS.index("  async function loadMessages(fresh = false) {")]
SCRIPT = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n"
          "let current = null;\n" + PART
          + "const [reply, here] = JSON.parse(process.argv[1]);\ncurrent = here ? { id: here } : null;\n"
            "const html = messagesHtml(reply);\nconsole.log(JSON.stringify({ html, key: html.replace(NOW, '$1') }));")

TIMED_OUT = "[REV] SPARK MAX 12 timed out while waiting for Periodic Status 0"
NOT_HEARD = "CAN frame not received from device 14"
SAGGED = "Brownout detected"
NEW = "Something nobody has seen before"


def message(text, count=3, last=2.0, level="error", ongoing=True):
    m = {"level": level, "text": text, "where": "", "source": "console", "count": count, "recent": count,
         "first_ago_s": 120.0, "last_ago_s": last, "ongoing": ongoing, "repeating": count >= 3}
    k = watch.known(text)
    if k:
        m["known"] = k
    return m


def drawn(messages, here=None):
    out = subprocess.run(["node", "-e", SCRIPT, json.dumps([{"connected": True, "messages": messages}, here])],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


def link(sid):
    return (f'<button class="linkbtn" data-open="{sid}" data-tip="trouble.msg-open" data-quiet>'
            f'{D.BY_ID[sid]["title"].replace("&", "&amp;")}</button>')


class Known(unittest.TestCase):
    def test_every_kind_of_message_it_knows_names_a_problem_that_exists(self):
        for _pattern, title, cause, fix, syms in watch.MESSAGES:
            self.assertTrue(syms and all(s in D.BY_ID for s in syms), title)
            self.assertTrue(title and cause and fix, title)

    def test_what_a_known_message_carries(self):
        k = watch.known(TIMED_OUT)
        self.assertEqual(k["title"], "A CAN device stopped answering")
        self.assertEqual(k["problems"], [{"id": s, "title": D.BY_ID[s]["title"]} for s in ("motor_dead", "cuts_out")])
        self.assertTrue(k["cause"].startswith("A loose or cut CAN wire"))
        self.assertTrue(k["fix"].startswith("Open the Wiring tab"))
        self.assertEqual(watch.known(NOT_HEARD)["title"], k["title"])       # two messages, one kind
        self.assertIsNone(watch.known(NEW))
        self.assertIsNone(watch.known(None))

    def test_the_list_of_messages_carries_it(self):
        class Tally:
            since = 0.0

            def summary(self):
                return [{"level": "error", "text": TIMED_OUT, "count": 4}, {"level": "warn", "text": NEW, "count": 1}]
        with mock.patch.object(server.S, "robotlog", Tally()), mock.patch.object(server.S, "link", None), \
                mock.patch.object(server.S, "console", None):
            r = server.api_robotlog()
        self.assertEqual([m["text"] for m in r["messages"]], [TIMED_OUT, NEW])
        self.assertEqual(r["messages"][0]["known"], watch.known(TIMED_OUT))
        self.assertNotIn("known", r["messages"][1])


class List(unittest.TestCase):
    def test_a_known_message_says_what_it_means_and_names_its_walk(self):
        html = drawn([message(TIMED_OUT), message(NEW, count=1, level="warn")])["html"]
        k = watch.known(TIMED_OUT)
        self.assertIn(f'<div class="small tr-msg-known"><b>What it means:</b> {k["title"]}. <b>Likely:</b> {k["cause"]} '
                      f'<b>Try:</b> {k["fix"]}</div>', html)
        self.assertIn('<div class="small tr-msg-walk"><span>Walk through it:</span>' + link("motor_dead") + link("cuts_out")
                      + "</div>", html)
        # Under its own message, in the same cell; a message no pattern knows is as it was.
        first, second = html.split("</tr>")[:2]
        self.assertIn("tr-msg-known", first)
        self.assertLess(first.index("data-msg-now>first"), first.index("tr-msg-known"))
        self.assertNotIn("tr-msg-known", second)
        self.assertNotIn("tr-msg-walk", second)

    def test_a_second_message_of_the_same_kind_does_not_say_it_all_again(self):
        html = drawn([message(TIMED_OUT), message(NOT_HEARD), message(SAGGED)])["html"]
        rows = html.split("</tr>")
        self.assertIn('<div class="small tr-msg-known"><b>What it means:</b> A CAN device stopped answering, as above.</div>',
                      rows[1])
        self.assertNotIn("Likely:", rows[1])
        self.assertNotIn("tr-msg-walk", rows[1])
        # Another kind says its own.
        self.assertIn("<b>What it means:</b> The battery voltage sagged (a brownout). <b>Likely:</b>", rows[2])
        self.assertEqual(html.count("tr-msg-walk"), 2)

    def test_beside_a_problems_question_that_problem_is_not_named_again(self):
        html = drawn([message(TIMED_OUT), message(SAGGED)], here="cuts_out")["html"]
        self.assertIn(link("motor_dead"), html)
        self.assertNotIn('data-open="cuts_out"', html)
        # The sag names only that problem: it still says what it means, with no empty row of links.
        self.assertIn("The battery voltage sagged (a brownout). <b>Likely:</b>", html)
        self.assertEqual(html.count("tr-msg-walk"), 1)

    def test_only_the_times_and_counts_are_written_again(self):
        a = drawn([message(TIMED_OUT, count=3, last=2.0), message(NEW, count=1, last=40.0)])
        b = drawn([message(TIMED_OUT, count=9, last=0.5), message(NEW, count=1, last=42.0)])
        self.assertNotEqual(a["html"], b["html"])
        self.assertEqual(a["key"], b["key"])
        self.assertEqual(a["html"].count("data-msg-now"), 4)          # the times and the count of each row
        self.assertNotIn("9×", b["key"])
        self.assertNotIn(" s ago", b["key"])
        # A new message, or one that stopped, is a new list.
        self.assertNotEqual(a["key"], drawn([message(TIMED_OUT), message(NEW, count=1), message(SAGGED)])["key"])
        self.assertNotEqual(a["key"], drawn([message(TIMED_OUT, ongoing=False), message(NEW, count=1, last=40.0)])["key"])

    def test_both_lists_keep_their_rows_and_their_links_work(self):
        self.assertIn("    putMsgs(list, html);\n", JS)
        self.assertIn("    putMsgs(box, html);\n", JS)
        self.assertNotIn("_h !== html", JS)
        put = JS[JS.index("  function putMsgs(box, html) {"):JS.index("  async function loadMessages(fresh = false) {")]
        self.assertIn("    if (box._k === key) {", put)
        # Beside a question the link hands over, so the problem it opens leads back to the check (698).
        self.assertIn('    $$("[data-open]", box).forEach(b => b.onclick = () => handTo(b.dataset.open));\n', put)
        hand = JS[JS.index("  async function handTo(id) {"):JS.index("  function backToCheck() {")]
        self.assertIn("    if (k && c.id !== id) {", hand)          # with no problem open it only opens
        self.assertIn("    return open(id);", hand)
        self.assertLess(put.index("      return;"), put.index("    box.innerHTML = html;"))

    def test_a_long_list_scrolls_inside_itself_and_never_the_page(self):
        # By finger the heading over the list is taller than the 110 px the list allowed for: with what a
        # message means under it, a handful of messages scrolled the page. The view is laid out like the
        # other first-page views: the list takes what the heading leaves.
        self.assertIn('"msgs"', JS.split("const LIST_VIEWS = ")[1].split(";")[0])
        css = (TOOL / "web" / "style.css").read_text(encoding="utf-8")
        home = css[css.index("  .ts-home { height: var(--work-h); grid-template-rows: auto auto minmax(0, 1fr); }"):]
        self.assertIn("  .ts-home > .tr-msgs { align-self: start; max-height: 100%; min-height: 0; }\n", home[:1500])
        self.assertIn(".tr-msgs { max-height: calc(var(--work-h) - 110px); overflow: auto; }", css)   # it still scrolls

    def test_its_tip_and_its_styles(self):
        self.assertIn('"trouble.msg-open": ["Opens the problem this message usually belongs to',
                      (TOOL / "web" / "tips.js").read_text(encoding="utf-8"))
        css = (TOOL / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".tr-msg-walk { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 14px; }", css)
        self.assertIn(':root[data-input="touch"] .tr-msg-walk .linkbtn { min-height: 44px; }', css)


if __name__ == "__main__":
    unittest.main()
