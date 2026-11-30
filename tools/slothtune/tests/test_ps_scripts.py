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

    def test_robot_day_never_moves_the_robot(self):
        day = read("robot_day.ps1")
        for cmd in ("'run'", "'override'", "'enable'", "'sim', 'on'", "fakeds"):
            self.assertNotIn(cmd, day)
        self.assertIn("Nothing here moves the robot.", day)


if __name__ == "__main__":
    unittest.main()
