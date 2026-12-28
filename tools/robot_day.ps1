<#
.SYNOPSIS
  Gets this laptop ready for one robot in one command, one line per check (decision 171).

.DESCRIPTION
  In order:
   1. Driver Station team number (tools/robot_switch.ps1, which also explains what to do when it is open),
      then the space guard (tools/space_guard.ps1), started after the Driver Station unless -NoGuard.
   2. Network: the robot and the internet (VPN) at the same time (slothtune netcheck).
   3. Software versions against the season's newest (slothtune versions).
   4. The robot's swerve config (slothtune lint).
   5. With -Deploy: builds and deploys the robot code with Sloth Tune's library (slothtune robot deploy);
      Gradle's output goes to a log file, named on the line.
   6. With -Deploy or -Wait: waits for the robot code, then reads its battery, mode and motor guard.
   7. Starts Sloth Tune on that robot (or opens it if it is already running), unless -NoApp.

  Each line starts [ OK ], [WARN] or [FAIL]; the details of a check are in Sloth Tune or the command named.
  Nothing here moves the robot.

.PARAMETER Robot
  The robot's folder in this repo: "Black team" (9990) or "Peashooter" (1745).

.PARAMETER Deploy
  Build and deploy the robot code, then wait for it.

.PARAMETER Replace
  With -Deploy: also when the robot has settings, or another robot's code, that this Sloth Tune did not put
  there (decision 545). A copy of what it runs is kept on this laptop either way.

.PARAMETER Wait
  Wait for the robot code (already deployed) and read it.

.PARAMETER WaitSeconds
  How long to wait for the robot code (default 90: a roboRIO takes about a minute after a deploy).

.PARAMETER Fix
  Passed to the network check's fix: run as Administrator to give the robot adapter the higher metric.

.PARAMETER NoApp
  Don't start Sloth Tune.

.PARAMETER NoGuard
  Don't start the space guard (spaces typed in VS Code or Claude would e-stop the robot again).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\robot_day.ps1 -Robot Peashooter -Deploy
#>
param([Parameter(Mandatory = $true)][string]$Robot, [switch]$Deploy, [switch]$Replace, [switch]$Wait, [int]$WaitSeconds = 90,
      [switch]$Fix, [switch]$NoApp, [switch]$NoGuard)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$tool = Join-Path $repo 'tools\slothtune'
$script:bad = 0
$script:known = 0

function Line([string]$level, [string]$text) {
    $tag = @{ ok = '[ OK ]'; warn = '[WARN]'; fail = '[FAIL]' }[$level]
    $color = @{ ok = 'Green'; warn = 'Yellow'; fail = 'Red' }[$level]
    if ($level -eq 'fail') { $script:bad++ }
    Write-Host "$tag $text" -ForegroundColor $color
}

function Slothtune([string[]]$cmd, [string]$errLog) {
    # One JSON object on stdout; anything else (Gradle) goes to $errLog or is dropped.
    $all = @($cmd) + @('--json', '--project', $Robot)
    # Review 12-02: Windows PowerShell 5.1 (the docs' 'powershell ...') turns the first line a native
    # program writes to stderr into an error, and 'Stop' then kills the script mid-deploy (Gradle writes
    # there under --json). 'Continue' here, in this function only, keeps that output in $errLog.
    $ErrorActionPreference = 'Continue'
    if ($errLog) { $raw = & py -3.12 $tool @all 2> $errLog } else { $raw = & py -3.12 $tool @all 2> $null }
    $text = ($raw | Out-String).Trim()
    if (-not $text) { return $null }
    try { return $text | ConvertFrom-Json } catch { return $null }
}

function Titles($items, [int]$max = 3) {
    $t = @($items | Select-Object -First $max | ForEach-Object { $_.title })
    $more = @($items).Count - $t.Count
    $s = $t -join '; '
    if ($more -gt 0) { $s += "; and $more more" }
    return $s
}

$prefs = Join-Path $repo "$Robot\.wpilib\wpilib_preferences.json"
if (-not (Test-Path $prefs)) {
    $robots = Get-ChildItem $repo -Directory | Where-Object { Test-Path (Join-Path $_.FullName '.wpilib\wpilib_preferences.json') } | ForEach-Object Name
    Write-Host "No robot called '$Robot' in $repo. Robots here: $($robots -join ', ')" -ForegroundColor Red
    exit 2
}

# --- 1. Driver Station team number (robot_switch prints its own line or two)
& (Join-Path $PSScriptRoot 'robot_switch.ps1') -Robot $Robot -NoApp -SkipPreflight

# --- 1b. Space guard (decision 214, Stuart 12-05): on 12-05 nothing had started it, and a space typed
# into VS Code e-stopped the robot. It must start AFTER the Driver Station (Windows asks the newest
# keyboard hook first), so one started before the Driver Station's latest start is started again.
if (-not $NoGuard) {
    $ds = Get-Process -Name DriverStation -ErrorAction SilentlyContinue | Sort-Object StartTime -Descending | Select-Object -First 1
    $guards = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='pwsh.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'space_guard\.ps1' })
    if (-not $ds) {
        Line warn 'Space guard: the Driver Station is not open; open it, then run this again so the guard starts after it'
    } else {
        $stale = @($guards | Where-Object { $_.CreationDate -lt $ds.StartTime })
        $fresh = @($guards | Where-Object { $_.CreationDate -ge $ds.StartTime })
        foreach ($g in $stale) { Stop-Process -Id $g.ProcessId -Force -ErrorAction SilentlyContinue }
        if ($fresh) {
            Line ok "Space guard: on (started after the Driver Station)"
        } else {
            # Quoted (12-05): a path with a space ("Stuart Rampy") split into two arguments and the
            # guard never started, while this line said it had. Its output goes to the UX log folder.
            $glog = Join-Path $tool ("uxlog\space_guard-{0}.log" -f (Get-Date -Format 'yyyy-MM-dd'))
            New-Item -ItemType Directory -Force (Split-Path $glog) | Out-Null
            Start-Process powershell -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                "`"$(Join-Path $PSScriptRoot 'space_guard.ps1')`"") -WindowStyle Hidden -RedirectStandardOutput $glog -RedirectStandardError "$glog.err"
            Line ok ("Space guard: {0}: spaces typed in VS Code or Claude no longer e-stop the robot" -f
                $(if ($stale) { 'started again after the Driver Station restarted' } else { 'started' }))
        }
    }
}

# --- 2. Network
$net = Slothtune @('netcheck')
if (-not $net) {
    Line fail "Network: the check didn't run (py -3.12 tools\slothtune netcheck --project `"$Robot`")"
} else {
    $fails = @($net.checks | Where-Object { $_.level -eq 'fail' })
    $warns = @($net.checks | Where-Object { $_.level -eq 'warn' })
    if ($fails) { Line fail "Network: $(Titles $fails)" }
    elseif ($warns) { Line warn "Network: $(Titles $warns)" }
    else { Line ok "Network: robot adapter $($net.robot_adapter), internet by $($net.internet_adapter)" }
    if ($Fix -and $net.fix) {
        Write-Host "       As Administrator: $($net.fix)" -ForegroundColor Yellow
    }
}

# --- 3. Versions
$ver = Slothtune @('versions')
if (-not $ver) { Line fail 'Versions: the check did not run (py -3.12 tools\slothtune versions)' }
else {
    $fails = @($ver.checks | Where-Object { $_.level -eq 'fail' })
    $warns = @($ver.checks | Where-Object { $_.level -eq 'warn' })
    if ($fails) { Line fail "Versions: $(Titles $fails)" }
    elseif ($warns) { Line warn "Versions: $(Titles $warns)" }
    else { Line ok 'Versions: every library is the newest for its year' }
}

# --- 4. Swerve config
$lint = Slothtune @('lint')
if (-not $lint) { Line fail 'Config: the check did not run (py -3.12 tools\slothtune lint)' }
else {
    $f = @($lint.projects.$Robot.findings)
    $errs = @($f | Where-Object { $_.level -eq 'error' -and -not $_.known })
    $knownErrs = @($f | Where-Object { $_.level -eq 'error' -and $_.known })
    $warns = @($f | Where-Object { $_.level -eq 'warn' })
    if ($errs) { Line fail "Config: $(Titles $errs)" }
    elseif ($warns) { Line warn "Config: $(Titles $warns)" }
    else { Line ok 'Config: no new problems found' }
    # Decision 175: failures the team has seen and will fix later (slothtune.json knownFailures) still
    # print as failures, but don't hold up Ready.
    foreach ($k in $knownErrs) {
        Write-Host "[FAIL] Config, known (to fix later): $($k.title)" -ForegroundColor Red
        $script:known++
    }
}

# --- 5. Deploy
if ($Deploy) {
    $log = Join-Path $env:TEMP ("slothtune-deploy-{0}.log" -f ($Robot -replace '\W', ''))
    Write-Host "       Deploying $Robot (about a minute)..." -ForegroundColor Cyan
    $dep = Slothtune (@('robot', 'deploy') + $(if ($Replace) { @('--replace') } else { @() })) $log
    if ($dep -and $dep.ok) { Line ok "Deploy: done (Gradle's output: $log)" }
    elseif ($dep -and $dep.code -eq 'ROBOT_DIFFERS') {
        # Decision 549: nothing was built, so the log says nothing: the reason is in the answer.
        Line fail 'Deploy: stopped before changing the robot'
        "$($dep.error)" -split '\r?\n' | ForEach-Object { Write-Host "       $_" }
        Write-Host '       (For this script: -Replace.)'
    } else {
        Line fail "Deploy: failed (Gradle's output: $log)"
        Get-Content $log -Tail 12 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "       $_" }
    }
}

# --- 6. The robot itself
if ($Deploy -or $Wait) {
    Write-Host "       Waiting up to $WaitSeconds s for the robot code..." -ForegroundColor Cyan
    $st = Slothtune @('status', '--connect-timeout', "$WaitSeconds")
    if (-not $st -or $st.ok -eq $false) {
        Line fail "Robot: no robot code answered in $WaitSeconds s ($(if ($st) { $st.error } else { 'no reply' }))"
    } else {
        $volts = [double]$st.live.bus
        $level = if ($volts -lt 12.0) { 'warn' } else { 'ok' }
        Line $level ("Robot: {0} at {1}, {2}, battery {3:N1} V{4}" -f $st.robot.name, $st.robot.address, $st.live.mode, $volts,
            $(if ($volts -lt 12.0) { ' (charge it: 12.5 V or more for tuning)' } else { '' }))
        # Review 12-02: the USB and robot.local addresses reach whichever robot is plugged in, so name it.
        if ($st.readonly) {
            Line fail "Robot: its code has no Sloth Tune library (read-only): deploy with -Deploy"
        } elseif ($st.robot.name -and $st.robot.name -ne $Robot) {
            Line fail "Robot: this is '$($st.robot.name)', not '$Robot': plug into $Robot, or run with -Robot `"$($st.robot.name)`""
        }
        $flags = @($st.flags)
        if ($flags) { Line warn "Robot flags: $((@($flags | Select-Object -First 3 | ForEach-Object { $_.text })) -join '; ')" }
        $mot = Slothtune @('motors')
        if ($mot -and $mot.motors) {
            if ($mot.motors.guard_on) { Line ok 'Motor guard: on' }
            else { Line fail 'Motor guard: OFF in slothtune.json (no heat, stall or failure protection)' }
        } else {
            Line warn 'Motor guard: no answer from the robot; check Robot Health in Sloth Tune'
        }
    }
}

# --- 7. Sloth Tune
if (-not $NoApp) {
    $running = Get-NetTCPConnection -LocalPort 1745 -State Listen -ErrorAction SilentlyContinue
    if ($running) {
        Write-Host "       Sloth Tune is already running: pick '$Robot' in its robot picker." -ForegroundColor Cyan
        Start-Process 'http://127.0.0.1:1745/'
    } else {
        Write-Host "       Starting Sloth Tune on $Robot..." -ForegroundColor Cyan
        Start-Process -FilePath (Join-Path $repo 'Sloth Tune.cmd') -ArgumentList @('--project', "`"$Robot`"") -WorkingDirectory $repo
    }
}

Write-Host ''
if ($script:bad) { Write-Host "$($script:bad) check(s) failed: fix them, or decide they don't matter today, before the robot moves." -ForegroundColor Red; exit 1 }
if ($script:known) { Write-Host "Ready, with $($script:known) known failure(s) to fix later (slothtune.json knownFailures)." -ForegroundColor Yellow; exit 0 }
Write-Host 'Ready.' -ForegroundColor Green
