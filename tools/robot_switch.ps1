<#
.SYNOPSIS
  Switches this laptop to one robot: the Driver Station's team number, the two-network check, Sloth Tune.

.DESCRIPTION
  The setup it is for (docs/ROBOT_DAY.md, "The laptop on two networks"): the laptop's own Wi-Fi on the
  school network with the VPN on it, so Claude keeps working, and the robot on Ethernet (a cable from
  the laptop or its USB Ethernet adapter to the robot's radio). Moving to the other robot is then:

   1. The Ethernet cable goes to the other robot's radio. Its radio hands this laptop an address on
      that robot's network (10.TE.AM.x) by itself.
   2. The Driver Station's team number changes. This script writes it when the Driver Station is
      closed (it rewrites its own settings file when it exits, so an edit made while it runs is lost);
      when it is open, it says to change it on the Setup tab (the gear). The 2027 FIRST Driver Station
      (SystemCore) the same, in its own settings file, when it has one (its Settings tab when open).
   3. tools/robot_preflight.ps1 checks both networks for that team: robot traffic by the robot
      adapter, everything else (and the VPN) by the Wi-Fi.
   4. Sloth Tune opens on that robot (or, if it is already running, says to pick the robot there).

  The team number comes from the robot's own .wpilib/wpilib_preferences.json, so a robot added to this
  repo works too.

.PARAMETER Robot
  The robot's folder in this repo: "Black team" (9990) or "Peashooter" (1745).

.PARAMETER Fix
  Passed to robot_preflight.ps1: run as Administrator to give the robot adapter the higher metric, so
  the radio never carries the internet (the VPN drops if it does).

.PARAMETER NoApp
  Don't start Sloth Tune.

.PARAMETER SkipPreflight
  Don't run robot_preflight.ps1 (tools/robot_day.ps1 runs its own network check).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\robot_switch.ps1 -Robot "Black team"
#>
param([Parameter(Mandatory = $true)][string]$Robot, [switch]$Fix, [switch]$NoApp, [switch]$SkipPreflight)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$prefs = Join-Path $repo "$Robot\.wpilib\wpilib_preferences.json"
if (-not (Test-Path $prefs)) {
    $robots = Get-ChildItem $repo -Directory | Where-Object { Test-Path (Join-Path $_.FullName '.wpilib\wpilib_preferences.json') } | ForEach-Object Name
    Write-Host "No robot called '$Robot' in $repo. Robots here: $($robots -join ', ')" -ForegroundColor Red
    exit 2
}
$prefsJson = Get-Content $prefs -Raw | ConvertFrom-Json
$team = [int]$prefsJson.teamNumber
# "2026", or "2027_alpha7": 2027 robots run on a SystemCore, driven by the FIRST Driver Station.
$is2027 = "$($prefsJson.projectYear)" -match '^20(2[7-9]|[3-9][0-9])'

$te = [math]::Floor($team / 100); $am = $team % 100
Write-Host ""
Write-Host "== $Robot, team ${team}: robot network 10.$te.$am.x (radio 10.$te.$am.1, robot 10.$te.$am.2)" -ForegroundColor Cyan

# --- 1. The Driver Station's team number
$ini = Join-Path $env:PUBLIC 'Documents\FRC\FRC DS Data Storage.ini'
$dsOpen = Get-Process -Name 'DriverStation' -ErrorAction SilentlyContinue
# Decision 222 (12-05): the Driver Station writes TeamNumber = "9990", quoted; the unquoted-only pattern
# read that as no line at all, and an open Driver Station was told to change what it already had.
$teamLine = '(?m)^(\s*TeamNumber\s*=\s*"?)(\d+)("?\s*)$'
$dsTeam = $null
if (Test-Path $ini) { $m = [regex]::Match((Get-Content $ini -Raw), $teamLine); if ($m.Success) { $dsTeam = [int]$m.Groups[2].Value } }
if ($dsOpen -and $dsTeam -eq $team) {
    Write-Host "Driver Station team number is already $team." -ForegroundColor Green
} elseif ($dsOpen) {
    Write-Host "Driver Station is open: set Team Number to $team on its Setup tab (the gear)$(if ($dsTeam) { "; it has $dsTeam" })." -ForegroundColor Yellow
} elseif (-not (Test-Path $ini)) {
    if (-not $is2027) { Write-Host "Driver Station has never been set up here: open it once, set Team Number to $team (Setup tab), close it." -ForegroundColor Yellow }
} else {
    $text = Get-Content $ini -Raw
    $nl = if ($text -match "`r`n") { "`r`n" } else { "`n" }
    if ($null -ne $dsTeam) {
        if ($dsTeam -eq $team) {
            Write-Host "Driver Station team number is already $team." -ForegroundColor Green
        } else {
            Copy-Item $ini "$ini.before-switch" -Force
            $text = [regex]::Replace($text, $teamLine, "`${1}$team`${3}")
            [System.IO.File]::WriteAllText($ini, $text)
            Write-Host "Driver Station team number set to $team (was $dsTeam; the old file is beside it, .before-switch)." -ForegroundColor Green
        }
    } else {
        Write-Host "The Driver Station's settings file has no TeamNumber line: set Team Number to $team on its Setup tab." -ForegroundColor Yellow
    }
}

# --- 1b. The FIRST Driver Station's team number (2027, SystemCore)
# Its settings file and TeamNumber (a string) are in its GitHub docs (docs/Settings.md); its program's
# process name isn't, so "open" is a guess (FirstDriverStation*), unverified until one runs here. Only
# that one value is changed, as text, so the rest of the file (its 64-bit op mode numbers) stays exact.
$fdsJson = Join-Path $env:PUBLIC 'Documents\FIRSTDriverStation\DriverStationSettings.json'
$fdsOpen = Get-Process -Name 'FirstDriverStation*' -ErrorAction SilentlyContinue
$fdsLine = '("TeamNumber"\s*:\s*")([^"]*)(")'
if (Test-Path $fdsJson) {
    $text = Get-Content $fdsJson -Raw
    $m = [regex]::Match($text, $fdsLine)
    if (-not $m.Success) {
        Write-Host "The FIRST Driver Station's settings have no TeamNumber: set Team Number to $team on its Settings tab (the gear)." -ForegroundColor Yellow
    } elseif ($m.Groups[2].Value -eq "$team") {
        Write-Host "FIRST Driver Station team number is already $team." -ForegroundColor Green
    } elseif ($fdsOpen) {
        Write-Host "FIRST Driver Station is open: set Team Number to $team on its Settings tab (the gear); it has $($m.Groups[2].Value)." -ForegroundColor Yellow
    } else {
        Copy-Item $fdsJson "$fdsJson.before-switch" -Force
        $text = [regex]::Replace($text, $fdsLine, "`${1}$team`${3}")
        [System.IO.File]::WriteAllText($fdsJson, $text)
        Write-Host "FIRST Driver Station team number set to $team (was $($m.Groups[2].Value); the old file is beside it, .before-switch)." -ForegroundColor Green
    }
} elseif ($is2027) {
    Write-Host "FIRST Driver Station has never been set up here: open it once, set Team Number to $team (Settings tab), close it." -ForegroundColor Yellow
}

# --- 2. Both networks, for this team
if (-not $SkipPreflight) {
    Write-Host ""
    $pre = Join-Path $PSScriptRoot 'robot_preflight.ps1'
    $preArgs = @{ Team = $team }
    if ($Fix) { $preArgs.Fix = $true }
    & $pre @preArgs
}

# --- 3. Sloth Tune on this robot
if (-not $NoApp) {
    Write-Host ""
    $running = Get-NetTCPConnection -LocalPort 1745 -State Listen -ErrorAction SilentlyContinue
    if ($running) {
        Write-Host "Sloth Tune is already running (http://127.0.0.1:1745/): pick '$Robot' in its robot picker." -ForegroundColor Yellow
        Start-Process "http://127.0.0.1:1745/"
    } else {
        Write-Host "Starting Sloth Tune on $Robot..." -ForegroundColor Cyan
        Start-Process -FilePath (Join-Path $repo 'Sloth Tune.cmd') -ArgumentList @('--project', "`"$Robot`"") -WorkingDirectory $repo
    }
}
