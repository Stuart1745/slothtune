@echo off
rem Sloth Tune: starts the app and opens it in the browser (http://127.0.0.1:1745/).
rem Leave this window open while you use it; close it to stop Sloth Tune.
rem The robots are in this repo, beside tools\ (or SLOTHTUNE_ROBOT_REPO): see docs\ROBOT_DAY.md.
cd /d "%~dp0"
py -3.12 tools\slothtune gui %*
if errorlevel 1 pause
