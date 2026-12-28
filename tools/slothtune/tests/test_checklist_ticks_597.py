"""Decision 597: the match checklist ticks itself only on what it knows (web/match.js, run in Node)."""
import json
import os
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def run_js(body):
    with open(os.path.join(WEB, "match.js"), encoding="utf-8") as fh:
        js = fh.read()
    live = js[js.index("  function liveOf(k) {"):js.index("  const items = () =>")]
    pit = js[js.index("  function pitState() {"):js.index("  function pitLevel(")]
    head = ("const App = { live: { live: { mode: 'DISABLED' } }, connected: () => true }; const data = { live_words: { controller: 'yes' } };\n"
            "const cur = {}; let pitBusy = false, logRead = null, battery = null, autoState = null; const fmt = String;\n")
    out = subprocess.run(["node", "-e", head + live + pit + body], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class Ticks(unittest.TestCase):
    def test_a_controller_nobody_reported_isnt_ticked(self):
        got = run_js("console.log(JSON.stringify([true, false, null, undefined].map(v => { App.live.deadman_controller = v; "
                     "return liveOf('controller'); })));")
        self.assertEqual([x["ok"] for x in got], [True, False, None, None])
        self.assertIn("USB tab", got[2]["text"])

    def test_the_pit_test_ticks_only_when_every_mechanism_moved(self):
        ok = lambda n, **k: {"name": n, "level": "ok", "text": "done", **k}   # noqa: E731
        two = [ok("Steering"), ok("Drive wheels")]
        cases = [two + [ok("Arm")], two + [ok("Arm", skipped=True)], two]
        got = run_js(f"console.log(JSON.stringify({json.dumps(cases)}.map(r => {{ cur.pit = {{ env: 'BLOCKS', stopped: null, results: r }}; "
                     "return liveOf('pit'); })));")
        self.assertEqual([x["ok"] for x in got], [True, None, None])
        self.assertIn("1 skipped: move it by hand", got[1]["text"])
        self.assertIn("names no mechanisms", got[2]["text"])


if __name__ == "__main__":
    unittest.main()
