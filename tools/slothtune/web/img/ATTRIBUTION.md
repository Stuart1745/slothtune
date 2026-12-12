# Images

## frc-control-system-layout-rev.svg

"FRC Control System - REV" (v3.30 RV), by FRC Team 3161 for the WPILib documentation:
<https://docs.wpilib.org/en/stable/docs/controls-overviews/control-system-hardware.html>, file
<https://docs.wpilib.org/en/stable/_images/frc-control-system-layout-rev.svg> (served 2025-02-10).

Licensed under the Creative Commons Attribution 4.0 International License
(<https://creativecommons.org/licenses/by/4.0/>), as is all of the WPILib documentation
(<https://github.com/wpilibsuite/frc-docs/blob/main/license.txt>).

The file here is the original, unchanged. The tool modifies it as it shows it (`../frcmap.js`): it
crops to one area (the PDH, the CAN bus, the main power, the controllers), dims the parts these
robots don't use (pneumatics, Talon SRX, Koors 40, Krakens, the servo), dims everything but the
part a check is about, draws outlines and labels on top (a PDH port's motor and current, where
to probe the CAN bus), and brightens the CAN wiring. Every view says so under it, with the
credit and the license.

## parts/: one part each

From "FRC Control System Diagrams" by FRC Team 3161 (stefacep),
<https://github.com/stefacep/FRC-Control-System-Diagrams>, folder `Individual Components/SVG`
(fetched 2026-10-14, repository updated 2026-10-04). Licensed under the Creative Commons
Attribution 4.0 International License (<https://creativecommons.org/licenses/by/4.0/>). Logos on
some of the drawings belong to their respective owners.

The files are unchanged; only their names are:

| Here | Original |
|---|---|
| `spark-max.svg` | `REV Spark MAX.svg` |
| `spark-flex-on-neo-vortex.svg` | `NEO Vortex.svg` (a SPARK Flex docked on a NEO Vortex) |
| `neo-1.1.svg` | `Neo 1.1.svg` |
| `neo-2.0.svg` | `Neo 2.svg` |
| `neo-550.svg` | `Neo 550.svg` |
| `roborio-2.svg` | `RoboRIO 2.0.svg` |
| `systemcore.svg` | `Systemcore.svg` |
| `pdh.svg` | `PDH (No Fuses).svg` |

The Wiring tab's device cards and the Motors tab show them, credited under each.

Two lesson figures draw on the same set, credited under each: `power/pdh-tour.svg` holds `PDH (No Fuses).svg`
unchanged and scaled, with our outlines and labels; `lesson/breaker_sizing.svg` holds `120A Fuse.svg` unchanged and
scaled (fetched 2026-12-11), beside our own cut-open drawing of a 40 A channel breaker.

`luma-p1.svg` is ours, drawn for this tool in the same style: the Luma P1's lens side, every size
taken from Luma's public drawing ("P1 Assembly Public Drawing", <https://docs.luma.vision/p1/files/P1%20Assembly%20Public%20Drawing.pdf>). The name on it is
the camera's own engraving, as Luma draws it.

`luma-p2.svg` is ours too, drawn the same way from Luma's public P2 drawing ("P2 Assembly Public
Drawing", <https://docs.luma.vision/p2/files/P2%20Assembly%20Public%20Drawing.pdf>): the same case
size and holes as the P1, with the P2's name, its LED bar and the + and - by its power input.

## fields/: the field from above

`fields/field26.png` is PathPlanner's 2026 REBUILT field picture, `images/field26.png` from
<https://github.com/mjansen4857/pathplanner> (fetched 2026-10-14), by Michael Jansen and the
PathPlanner contributors, under the MIT License (`fields/LICENSE-PathPlanner.txt`). Here it is at
half its size (1754 x 907 px, so 100 px a meter with PathPlanner's 0.5 m margin) and reduced to
256 colors. The Live tab places the robot on it the way PathPlanner's `field_image.dart` and
`path_painter_util.dart` do. A new season's field: add PathPlanner's new picture the same way and
a line for it in `FIELD_PICS` (`../live.js`); until then the Live tab draws the field plain.

## crimp/ and wire/: drawn for this tool

The crimp drawings (Molex SL, Anderson Powerpole, Anderson SB50: good and bad crimps, orientation
and polarity) and the wire-gauge drawing are original schematics made for Sloth Tune, not copies of
anyone's photos or drawings. Their facts come from, and the lessons link: Molex's SL hand-tool
specification and Quality Crimp Handbook; Anderson Power Products' Powerpole and SB50 data and
assembly sheets; West Mountain Radio's Powerpole crimping manual; frcelectrical.org (Making
Connections, Battery); CTRE's CAN troubleshooting; WPILib's battery and wiring pages; and the 2026
FRC game manual (R609, R622, R624). Copper resistance and diameters: the standard AWG table.

## motor/ and sensor/: drawn for this tool, animated

The motor and sensor drawings (brushed and brushless motors, inrunner and outrunner, pole pairs; the
Hall effect, quadrature and magnetic encoders, the MEMS gyro, limit switches, break beams, time of
flight) are original animated schematics made for Sloth Tune. Their facts come from, and the lessons
link: REV Robotics' product pages and docs, WCP's and CTRE's docs, Redux Robotics' Canandgyro docs,
WPILib's sensor pages, PhotonVision's docs, Adafruit, ST's VL53L1X data sheet, the 2026 FRC game
manual, and Wikipedia for the physics.

## lesson/team_numbers.svg and lesson/radio_program.svg: drawn for this tool

Original schematics made for Sloth Tune (decision 309), not copies of anyone's drawings or photos.
Their facts come from, and the lessons cite and link:

- WPILib documentation, CC BY 4.0 (https://docs.wpilib.org): IP Configurations; WPILib Commands in
  Visual Studio Code; FRC Driver Station Powered by NI LabVIEW; roboRIO Team Number Setter; Imaging
  your roboRIO 1 and 2; Programming your Radio.
- Vivid-Hosting's FRC radio documentation (https://frc-radio.vivid-hosting.net): Programming Your
  Radio At Home, Firmware Releases, Upgrading Firmware, LED Status Indications.
- frc-radio-api by Patrick Fairbank, MIT license (https://github.com/patfair/frc-radio-api): the
  network names, the team number, name-ending and password limits, and the checksum check.

The Utilities tab's commands copy WPILib's roboRIO Team Number Setter (allwpilib v2026.1.1,
roborioteamnumbersetter/src/main/native/cpp/DeploySession.cpp, WPILib's BSD license) and talk to
the radio through frc-radio-api's documented endpoints.

## Spectrum 3847

The lessons What a motor's numbers mean, Brushed and brushless motors, and How an encoder counts are
adapted in part from Spectrum (FRC 3847)'s training curriculum, used with credit: C2.3 Beginner
Motors for FRC and C2.4 Encoders & Spark Max Controls
(https://docs.google.com/document/d/e/2PACX-1vQk_ghFBN7682QI_17lbBCx8V_RXNomQRR7er-UIzlllsbdpO4RWOQAVnGFZAEypeNm2grS2G9oxFMp/pub).
Each of those lessons says so and links Spectrum's slides and video.


## y2027/: the 2027 robot (decision 280)

The new FIRST Driver Station, screenshots from the WPILib documentation's "FIRST Driver Station"
page by the WPILib contributors (frc-docs,
<https://docs.wpilib.org/en/latest/docs/software/firstdriverstation/first-driver-station-introduction.html>),
folder `source/docs/software/firstdriverstation/images/driver-station/` of
<https://github.com/wpilibsuite/frc-docs> (branch main, fetched 2026-12-08). Licensed under the
Creative Commons Attribution 4.0 International License (<https://creativecommons.org/licenses/by/4.0/>),
as is all of the WPILib documentation (<https://github.com/wpilibsuite/frc-docs/blob/main/license.txt>).
The files are unchanged; only their names are:

| Here | Original | Shows |
|---|---|---|
| `ds-status-panel.png` | `status-panel.png` | The status pane, with the docs' numbered callouts |
| `ds-control-tab.png` | `control-tab.png` | The Control tab (the rocket), the whole window |
| `ds-gamepad-tab.png` | `gamepad-tab.png` | The Gamepad tab, which replaces the USB tab |
| `ds-settings-team.png` | `settings-tab(1).png` | The Settings tab (the gear): Team Number |
| `ds-settings-restart.png` | `settings-tab(2).png` | The Settings tab: Restart Robot Code, Reboot Robot |
| `ds-reporting-tab.png` | `reporting-tab.png` | The Reporting tab, which replaces Diagnostics |
| `first-ds-icon.png` | `first-ds-icon.png` | The Driver Station's icon on a desktop and in the Start menu |

`systemcore.png` is "SystemCore", from the WPILib documentation's control system hardware page
(<https://docs.wpilib.org/en/latest/docs/controls-overviews/control-system-hardware.html>), file
`source/docs/controls-overviews/images/control-system-hardware/systemcore.png` of the same
repository (fetched 2026-12-08), CC BY 4.0. Unchanged.

FIRST, the FIRST logo and FIRST Driver Station are trademarks of FIRST. The logo on SystemCore and
the icon is shown as FIRST's documentation shows it and is never altered; the CC BY 4.0 license
covers the screenshots and pictures, not the trademarks in them.

`primer-2027.png` is from "The FRC Control System - A Primer" ("Basic FRC Control System", FRCCSD-PR,
V.4.000PR.TBT, its SystemCore edition), by FRC Team 3161 (stefacep), printed and distributed by Thriftybot:
<https://github.com/stefacep/FRC-Control-System-Diagrams>, file `PNG/FRCCSD-PR.png` at commit
91492465 (2026-10-04, fetched 2026-12-08), the same drawing as its `SVG/FRCCSD-PR.svg`. Licensed under
the Creative Commons Attribution 4.0 International License
(<https://creativecommons.org/licenses/by/4.0/>). Logos on some of the drawings belong to their
respective owners. Changed: cropped to its title, signal light, radio, SystemCore, sensors, PDH,
breakers and battery (its Motor Controllers panel and 120 A breaker panel left out: the panel shows
another vendor's motor; its legend strip and title badge, whose credit is given here and under
every view, also fall outside), scaled from 10800 to 2000 px wide and reduced to 256 colors. The PNG is used
because the 3.7 MB SVG holds the panel left out. Every view of it says so under it.

The Lessons (`../learn.js`: Robot modes, The 2027 FIRST Driver Station, Deadman, The robot's
network, The Canandgyro, Moving to SystemCore in 2027), the Guide's and Day's Driver Station steps,
and the Trouble tab's roboRIO and radio views (`../frcmap.js`) show them, credited under each.

## brand/

Sloth Tune's own logo (a sloth between two tuning forks), made for this project: `logo-light.png` and
`logo-dark.png` with the name, `mark-light.png` / `mark-dark.png` without it (the header and the
browser tab: `app.js` picks one by the color scheme), and `icon-512.png` for the installer. Transparent backgrounds; the dark
mark's forks are the light mark's, made light.
