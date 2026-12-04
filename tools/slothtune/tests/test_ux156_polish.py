"""Decision 156, the polish slice of the 11-26 re-score: page weight and design-system drift.

* Page weight: the tool's own files go out gzipped when the browser asks (1.30 MB -> 0.42 MB per
  load, measured), and every script defers, so the page draws before the 1.2 MB of scripts run.
* Wiring fetched its 2 MB drawing twice (the wires' fetch and a picture drawn before they came): one
  copy now, shared.
* Design drift: the row edge only on rows (a picked part kind is a box: a ring), the drawing's
  caption on the paper tokens, a .row.spread class instead of 28 inline styles.
* Stragglers: running text wraps "pretty" (no lone last word), headings "balance".
* Systems at 1536x740: the gains' first row was cut at the column's foot; Save settings joined the
  top-speed row, and a cut column fades at its foot until it is scrolled to the end.
"""

import gzip
import http.client
import os
import re
import threading
import unittest
from http.server import ThreadingHTTPServer

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def raw(name):
    with open(os.path.join(WEB, name), "rb") as fh:
        return fh.read()


class GzipStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from slothtune import server
        cls.server = server
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.port = cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path, enc="gzip, deflate, br"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", path, headers={"Accept-Encoding": enc} if enc is not None else {})
            r = c.getresponse()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
        finally:
            c.close()

    def test_the_page_is_gzipped_and_keeps_its_token(self):
        st, h, body = self.get("/")
        self.assertEqual(st, 200)
        self.assertEqual(h.get("content-encoding"), "gzip")
        self.assertEqual(h.get("vary"), "Accept-Encoding")
        self.assertEqual(h.get("cache-control"), "no-store")
        page = gzip.decompress(body).decode("utf-8")
        self.assertIn(f'<meta name="slothtune-token" content="{self.server.TOKEN}">', page)
        self.assertNotIn("<!--STAGES-->", page, "the stage bar is written in before it is squeezed")
        self.assertEqual(int(h["content-length"]), len(body))

    def test_scripts_styles_and_the_drawing_round_trip(self):
        for path, cache in (("/app.js", "no-cache"), ("/learn.js", "no-cache"), ("/style.css", "no-cache"),
                            ("/img/frc-control-system-layout-rev.svg", self.server.IMG_CACHE)):
            st, h, body = self.get(path)
            self.assertEqual((path, st, h.get("content-encoding")), (path, 200, "gzip"))
            self.assertEqual(h.get("cache-control"), cache, path)
            self.assertEqual(gzip.decompress(body), raw(path.lstrip("/")), path)
            self.assertLess(len(body), len(raw(path.lstrip("/"))) / 2, path)
        # Asked twice, squeezed once: the same bytes come back from the cache.
        self.assertEqual(self.get("/learn.js")[2], self.get("/learn.js")[2])

    def test_an_unchanged_script_is_a_304(self):
        """Decision 208: kept, checked every load; the same file comes back as 304 with no body, its tag
        tells gzipped from plain, and the page (it carries the token) is never kept."""
        st, h, body = self.get("/app.js")
        tag = h.get("etag")
        self.assertTrue(tag and tag.endswith('-gz"'), tag)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", "/app.js", headers={"Accept-Encoding": "gzip", "If-None-Match": tag})
            r = c.getresponse()
            self.assertEqual((r.status, r.read()), (304, b""))
            c.request("GET", "/app.js", headers={"If-None-Match": tag})   # plain this time: a new answer
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), raw("app.js"))
        finally:
            c.close()
        self.assertNotIn("etag", self.get("/")[1])

    def test_only_when_asked(self):
        for enc in (None, "identity", "gzip;q=0", "br"):
            st, h, body = self.get("/app.js", enc)
            self.assertEqual(st, 200)
            self.assertNotIn("content-encoding", h, enc)
            self.assertEqual(h.get("vary"), "Accept-Encoding", "a cache keeps the two apart")
            self.assertEqual(body, raw("app.js"))
        st, h, body = self.get("/", None)
        self.assertIn(self.server.TOKEN, body.decode("utf-8"))

    def test_pictures_already_squeezed_go_as_they_are(self):
        pngs = [os.path.join(d, f)[len(WEB) + 1:].replace(os.sep, "/") for d, _, fs in os.walk(os.path.join(WEB, "img"))
                for f in fs if f.endswith((".png", ".jpg", ".webp"))]
        if not pngs:
            self.skipTest("no bitmap in img/")
        st, h, body = self.get("/" + pngs[0])
        self.assertEqual(st, 200)
        self.assertNotIn("content-encoding", h)

    def test_accepts_gzip(self):
        a = self.server.accepts_gzip
        self.assertTrue(a("gzip, deflate, br, zstd"))
        self.assertTrue(a("br;q=1.0, gzip;q=0.8"))
        self.assertTrue(a("*"))
        self.assertFalse(a(""))
        self.assertFalse(a("gzip;q=0"))
        self.assertFalse(a("deflate, br"))


class ScriptsDefer(unittest.TestCase):
    HTML = read("index.html")

    def test_every_script_defers_in_its_order(self):
        tags = re.findall(r"<script[^>]*>", self.HTML)
        self.assertGreater(len(tags), 25)
        for t in tags:
            self.assertRegex(t, r'^<script src="[^"]+" defer>$', "a parser-blocking script holds the first paint")
        names = [re.search(r'src="([^"]+)"', t).group(1) for t in tags]
        # The order the page was written in: data and helpers before the screens that use them.
        for a, b in (("app.js", "tips.js"), ("tips.js", "learn.js"), ("learn.js", "motors.js"),
                     ("frcmap.js", "wiring.js"), ("installers.js", None)):
            if b:
                self.assertLess(names.index(a), names.index(b), (a, b))
        self.assertEqual(names[-1], "installers.js")

    def test_the_tool_starts_at_domcontentloaded(self):
        # Deferred scripts run before DOMContentLoaded, so app.js's start still finds every screen.
        self.assertIn('window.addEventListener("DOMContentLoaded", async () => {', read("app.js"))


class DrawingFetchedOnce(unittest.TestCase):
    JS = read("frcmap.js")

    def test_one_fetch_of_the_drawing(self):
        self.assertEqual(self.JS.count("fetch(SRC)"), 1, "only loadArt fetches it")
        self.assertNotIn("${artUrl || SRC}", self.JS, "a picture drawn before the copy came fetched it again")
        self.assertIn('loadArt().catch(() => null).then(() => img.setAttribute("href", artUrl || SRC));', self.JS)
        sheet = self.JS.split("async function drawSheet() {")[1].split("\n  }\n")[0]
        self.assertIn("await loadArt()", sheet)


def rule(css, sel):
    m = re.search(r"(?m)^" + re.escape(sel) + r" \{([^}]*)\}", css)
    return m.group(1) if m else None


class DesignDrift(unittest.TestCase):
    CSS = read("style.css")

    def test_the_edge_only_on_rows(self):
        # A part kind is a rounded box: picked, a 2 px ring all the way round, never the 4 px edge.
        pk = rule(self.CSS, ".part-kind.on")
        self.assertNotIn("--mark-w", pk)
        self.assertIn("inset 0 0 0 1px var(--accent)", pk)
        # A mechanism is picked the way a rail item is. Decision 160: "you are here" is one style, the
        # accent tint with a 2 px accent ring all the way round (it was the left edge on square corners).
        sm = rule(self.CSS, ".sys-mech.on")
        self.assertEqual(sm, rule(self.CSS, ".rail-item.on"))
        self.assertIn("background: var(--here-bg)", sm)
        self.assertNotIn("--mark-w", sm)

    def test_the_drawings_caption_uses_the_paper_tokens(self):
        for sel in (".frcmap figcaption", ".frcmap figcaption a", ".frc-notours-t"):
            self.assertNotRegex(rule(self.CSS, sel), r"#[0-9a-fA-F]{3,6}\b", sel)
        self.assertIn("--paper-muted: #4a5663;", self.CSS)

    def test_no_inline_space_between(self):
        self.assertIn(".row.spread { justify-content: space-between; }", self.CSS)
        for f in sorted(os.listdir(WEB)):
            if not f.endswith(".js") or f == "learn.js":  # learn.js: another branch's file this round
                continue
            self.assertNotRegex(read(f), r'style="[^"]*justify-content:\s*space-between', f)


class Stragglers(unittest.TestCase):
    CSS = read("style.css")

    def test_running_text_pretty_headings_balanced(self):
        pretty = re.search(r"(?m)^([^{}\n]+)\{ text-wrap-style: pretty; \}", self.CSS)
        self.assertTrue(pretty)
        for sel in ("p", "li", ".small", ".hint", ".callout", ".why", "figcaption"):
            self.assertIn(sel, [s.strip() for s in pretty.group(1).split(",")], sel)
        self.assertRegex(self.CSS, r"(?m)^h1, h2, h3, h4 \{ text-wrap-style: balance; \}")
        # The longhand only: the shorthand would also set wrapping back on where a rule says nowrap.
        self.assertNotRegex(self.CSS, r"text-wrap:\s*(pretty|balance)")


class SystemsGainsOnScreen(unittest.TestCase):
    JS = read("systems.js")
    CSS = read("style.css")

    def test_save_settings_shares_the_top_speed_row(self):
        row = self.JS.split('id="sys-vmax"')[1].split("</div>")[0]
        self.assertIn('id="sys-amax"', row)
        self.assertIn('id="sys-save"', row, "its own row pushed the gains' first row under the column's foot")

    def test_a_cut_column_says_there_is_more(self):
        block = self.CSS.split("  .sys { height: var(--work-h);")[1].split("\n}\n")[0]
        self.assertIn(".sys-cols > .panel { max-height: 100%; overflow-y: auto; }", block)
        # Decision 160: the cue is every scroll region's now (test_ux160_layout), Systems' columns among them.
        self.assertIn(".sys-cols > .panel", self.CSS.split("@keyframes more-below")[0].split(":where(")[-1])


if __name__ == "__main__":
    unittest.main()
