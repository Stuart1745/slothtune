@echo off
rem Switches this laptop to Peashooter: the Driver Station's team number, the check that the robot
rem (Ethernet) and the internet + VPN (Wi-Fi) both work, then Sloth Tune on that robot.
rem See tools\robot_switch.ps1 and docs\ROBOT_DAY.md (The laptop on two networks).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File tools\robot_switch.ps1 -Robot "Peashooter" %*
pause
