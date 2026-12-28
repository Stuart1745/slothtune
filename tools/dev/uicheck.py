"""Does every tab fit the laptop's screens, in mouse and touch mode, light and dark? (decision 169)

    py -3.12 tools/dev/uicheck.py                    starts its own app on a free port, checks, stops it
    py -3.12 tools/dev/uicheck.py --connect          also connects that app to a simulator already running
    py -3.12 tools/dev/uicheck.py --port 1745        checks an app already running instead
    py -3.12 tools/dev/uicheck.py --shots DIR        saves a screenshot of every tab that doesn't fit

The sizes are the two the UI must fit with no page scroll and no sideways scroll: 1920x940 (the laptop's
own 1920x1080 panel, less the browser) and 1536x740 (125% scaling). One line per size, mode and scheme;
a failing line names each tab and how far it overflows (down x across, in px). Page errors are listed.
In light, every page inside a tab is opened too (decision 580: Troubleshoot's Status lights scrolled the page
and only its first page was ever looked at). While they are, whatever the page sends is refused, so a
check never changes a setting.
The app it starts uses a scratch checklist file, so nothing on record changes.
"""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402

SIZES = ((1920, 940), (1536, 740))
TABS = "[...document.querySelectorAll('main section.tab')].map(s => s.id.slice(4))"
FIT = "() => [document.scrollingElement.scrollHeight - innerHeight, document.scrollingElement.scrollWidth - innerWidth]"


# The buttons that switch what a tab shows: each group's, but not a motion button's.
INSIDE = """tab => [...document.querySelectorAll('#tab-' + tab + ' .seg button')].filter(b => b.offsetParent && !b.disabled
  && !b.classList.contains('moves')).map(b => [b.id, JSON.stringify(b.dataset), b.innerText.trim().split('\\n')[0].slice(0, 30)])"""
PRESS = """([tab, id, data, text]) => { const b = [...document.querySelectorAll('#tab-' + tab + ' .seg button')].find(b => b.offsetParent
  && b.id === id && JSON.stringify(b.dataset) === data && b.innerText.trim().startsWith(text)); if (b) b.click(); return !!b; }"""


def inside(pg, tab, fails):
    """Opens every page inside ``tab``, and the ones inside those, and adds each that doesn't fit to ``fails``."""
    done = set()
    for _ in range(60):
        todo = [x for x in pg.evaluate(INSIDE, tab) if tuple(x) not in done]
        if not todo:
            return
        done.add(tuple(todo[0]))
        pg.evaluate(PRESS, [tab, *todo[0]])
        pg.wait_for_timeout(150)
        down, across = pg.evaluate(FIT)
        if down > 0 or across > 0:
            fails.append((f"{tab} > {todo[0][2]}", down, across))


def refuse(route):
    if route.request.method == "GET":
        route.continue_()
    else:
        route.fulfill(status=200, content_type="application/json", body='{"ok": false, "error": "The page check sends nothing."}')


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_app(port, project):
    code = ("import os, runpy, sys, tempfile\n"
            "from slothtune import progress\n"
            "progress.PATH = os.path.join(tempfile.mkdtemp(prefix='slothtune-uicheck-'), 'guide_progress.json')\n"
            f"sys.argv = ['slothtune', 'gui', '--port', '{port}', '--no-browser', '--project', {project!r}]\n"
            "runpy.run_module('slothtune', run_name='__main__')\n")
    # SLOTHTUNE_UXLOG=0: a check's app is not a person's, so it keeps no UX log and never shares logs
    # (decisions 291, 292), even where this laptop has sharing on.
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=D.TOOLS, env=dict(os.environ, PYTHONPATH=D.TOOLS, SLOTHTUNE_UXLOG="0"),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 30
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            return proc
        except OSError:
            time.sleep(0.2)
    proc.kill()
    raise RuntimeError("the app didn't start in 30 s")


def check(port, connect, shots, schemes, modes):
    from playwright.sync_api import sync_playwright

    s = D.Steps()
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for w, h in SIZES:
            for mode in modes:
                for scheme in schemes:
                    ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme,
                                        has_touch=mode == "touch")
                    # Decision 210: a check's clicks are not a person's: the UX log stays off.
                    ctx.add_init_script("try { localStorage.setItem('slothtune.uxlog', 'off'); } catch (e) {}")
                    pg = ctx.new_page()
                    pg.on("pageerror", lambda e: errors.append(str(e)[:160]))
                    pg.goto(f"http://127.0.0.1:{port}/", wait_until="load")
                    pg.wait_for_timeout(1200)
                    pg.evaluate("document.getElementById('modal') && App.closeModal && App.closeModal()")
                    if connect and not pg.evaluate("App.connected && App.connected()"):
                        pg.select_option("#target", "sim")
                        pg.click("#connect")
                        pg.wait_for_timeout(4000)
                    if mode == "touch":
                        pg.evaluate("document.documentElement.dataset.input = 'touch'")
                    bad = []
                    for tab in pg.evaluate(TABS):
                        pg.evaluate(f"App.show('{tab}')")
                        pg.wait_for_timeout(250)
                        down, across = pg.evaluate(FIT)
                        if down > 0 or across > 0:
                            bad.append(f"{tab} {down}x{across}")
                            if shots:
                                os.makedirs(shots, exist_ok=True)
                                pg.screenshot(path=os.path.join(shots, f"{tab}_{w}x{h}_{mode}_{scheme}.png"))
                    if scheme == "light":
                        fails = []
                        ctx.route("**/api/**", refuse)
                        for tab in pg.evaluate(TABS):
                            pg.evaluate(f"App.show('{tab}')")
                            pg.wait_for_timeout(200)
                            inside(pg, tab, fails)
                        bad += [f"{name} {down}x{across}" for name, down, across in fails]
                    where = f"{w}x{h} {mode:5s} {scheme:5s}" + (" connected" if connect else "")
                    s.line("fail" if bad else "ok", f"{where}: " + ("; ".join(bad) if bad else "every tab fits"))
                    ctx.close()
        b.close()
    if errors:
        s.line("fail", f"Page errors ({len(errors)}): " + " | ".join(sorted(set(errors))[:3]))
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, help="an app already running (default: start one)")
    ap.add_argument("--project", default="Peashooter", help="the robot the started app opens on")
    ap.add_argument("--connect", action="store_true", help="connect to the simulator first (start one yourself)")
    ap.add_argument("--shots", help="folder for screenshots of tabs that don't fit")
    ap.add_argument("--schemes", default="light,dark")
    ap.add_argument("--modes", default="mouse,touch")
    a = ap.parse_args(argv)
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("[FAIL] Playwright isn't installed: py -3.12 -m pip install playwright; py -3.12 -m playwright install chromium")
        return 2
    proc = None
    port = a.port
    try:
        if not port:
            port = free_port()
            proc = start_app(port, a.project)
        s = check(port, a.connect, a.shots and os.path.abspath(a.shots), a.schemes.split(","), a.modes.split(","))
    finally:
        if proc:
            proc.kill()
            proc.wait(10)
    return s.done("Every tab fits.")


if __name__ == "__main__":
    sys.exit(main())
