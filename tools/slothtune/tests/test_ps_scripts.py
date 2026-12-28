"""The laptop's PowerShell scripts (tools/*.ps1): ASCII, they parse, and robot_day uses robot_switch as it is
written (decision 171)."""
import glob
import json
import os
import shutil
import subprocess
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = sorted(glob.glob(os.path.join(TOOLS, "*.ps1")))
SHELL = shutil.which("pwsh") or shutil.which("powershell")


def read(name):
    with open(os.path.join(TOOLS, name), encoding="ascii") as fh:
        return fh.read()


class PsScriptsTest(unittest.TestCase):
    def test_there_are_scripts(self):
        names = {os.path.basename(p) for p in SCRIPTS}
        self.assertTrue({"robot_day.ps1", "robot_switch.ps1", "robot_preflight.ps1"} <= names, names)

    def test_every_script_stays_ascii_for_windows_powershell(self):
        # Windows PowerShell 5.1 reads a UTF-8 file without a byte-order mark as the local code page.
        for p in SCRIPTS:
            with open(p, "rb") as fh:
                bad = [i for i, b in enumerate(fh.read()) if b > 127]
            self.assertEqual(bad[:5], [], os.path.basename(p))

    @unittest.skipUnless(SHELL, "no PowerShell on this machine")
    def test_every_script_parses(self):
        cmd = ("$out = @{}; foreach ($p in ($env:ST_PS_SCRIPTS | ConvertFrom-Json)) { $e = $null; "
               "[void][System.Management.Automation.Language.Parser]::ParseFile($p, [ref]$null, [ref]$e); "
               "$out[$p] = @($e | ForEach-Object { $_.Message }) }; $out | ConvertTo-Json -Depth 3")
        r = subprocess.run([SHELL, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True,
                           timeout=120, env=dict(os.environ, ST_PS_SCRIPTS=json.dumps(SCRIPTS)))
        self.assertEqual(r.returncode, 0, r.stderr)
        errors = {os.path.basename(k): v for k, v in json.loads(r.stdout).items() if v}
        self.assertEqual(errors, {})

    def test_robot_day_calls_robot_switch_with_parameters_it_has(self):
        day, switch = read("robot_day.ps1"), read("robot_switch.ps1")
        self.assertIn("robot_switch.ps1') -Robot $Robot -NoApp -SkipPreflight", day)
        params = switch[switch.index("param("):].split("\n", 1)[0]
        for p in ("$Robot", "$NoApp", "$SkipPreflight"):
            self.assertIn(p, params)

    def test_robot_day_says_why_a_deploy_stopped(self):
        # Decision 549: the deploy stops and asks (545); the script showed "failed" and an empty Gradle log.
        day = read("robot_day.ps1")
        with open(os.path.join(TOOLS, "slothtune", "cli.py"), encoding="utf-8") as fh:
            self.assertIn('code="ROBOT_DIFFERS"', fh.read())
        shell = shutil.which("powershell") or SHELL
        if not shell:
            self.skipTest("no PowerShell on this machine")
        step = day[day.index("# --- 5. Deploy"):day.index("# --- 6. ")]
        cmd = ("$Deploy = $true; $Replace = $REPLACE; $Robot = 'X'; function Line($l, $t) { Write-Host \"$l $t\" }; "
               "function Slothtune($c, $log) { Write-Host ('ran ' + ($c -join ' ')); [pscustomobject]@{ ok = $false; "
               "code = 'ROBOT_DIFFERS'; error = \"Stopped: other settings`n  Steering kP\" } }\n") + step
        for replace, ran in (("false", "ran robot deploy\n"), ("true", "ran robot deploy --replace\n")):
            r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", cmd.replace("$REPLACE", "$" + replace)],
                               capture_output=True, text=True, timeout=120)
            self.assertIn(ran, r.stdout.replace("\r", ""), r.stderr)
            self.assertIn("fail Deploy: stopped before changing the robot", r.stdout)
            self.assertIn("Steering kP", r.stdout)
            self.assertNotIn("Gradle", r.stdout)

    def test_robot_day_survives_stderr_in_every_powershell(self):
        # Review 12-02: under Windows PowerShell 5.1 with 'Stop', the first stderr line of a native program
        # (Gradle, under --json) was a terminating error, and robot_day -Deploy died mid-deploy.
        shells = [s for s in (shutil.which("powershell"), shutil.which("pwsh")) if s]
        if not shells:
            self.skipTest("no PowerShell on this machine")
        if not shutil.which("py"):
            self.skipTest("no Windows py launcher (robot_day.ps1 runs Sloth Tune through it)")
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            noisy = os.path.join(d, "noisy.py")
            with open(noisy, "w", encoding="ascii") as fh:
                fh.write("import sys" + chr(10) + "sys.stderr.write('gradle output' + chr(10))" + chr(10)
                         + "print('{\"ok\": true}')" + chr(10))
            cmd = ("$ErrorActionPreference = 'Stop'; $Robot = 'X'; $tool = $env:ST_NOISY; "
                   "$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:ST_DAY, [ref]$null, [ref]$null); "
                   "$f = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] "
                   "-and $n.Name -eq 'Slothtune' }, $true); . ([scriptblock]::Create($f.Extent.Text)); "
                   "$r = Slothtune @('status') $env:ST_LOG; 'ok=' + $r.ok")
            for sh in shells:
                log = os.path.join(d, "err.log")
                env = dict(os.environ, ST_NOISY=noisy, ST_DAY=os.path.join(TOOLS, "robot_day.ps1"), ST_LOG=log)
                r = subprocess.run([sh, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                                   text=True, timeout=120, env=env)
                self.assertIn("ok=True", r.stdout, f"{os.path.basename(sh)}: {r.stdout} {r.stderr}")
                with open(log, "rb") as fh:
                    raw = fh.read()   # 5.1 writes a redirect as UTF-16, 7 as UTF-8
                text = raw.decode("utf-16") if raw[:2] in (bytes((255, 254)), bytes((254, 255))) else raw.decode(
                    "utf-8", "replace")
                self.assertIn("gradle output", text, os.path.basename(sh))

    def test_robot_day_never_moves_the_robot(self):
        day = read("robot_day.ps1")
        for cmd in ("'run'", "'override'", "'enable'", "'sim', 'on'", "fakeds"):
            self.assertNotIn(cmd, day)
        self.assertIn("Nothing here moves the robot.", day)


if __name__ == "__main__":
    unittest.main()
