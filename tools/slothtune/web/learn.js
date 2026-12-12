// Learn: every control-theory word in the tool explains itself. Hover (or focus) anything with a
// dotted underline for a short answer; click it, or "Lessons" in the header, for the full lesson.
// Written for high school students who have done the basic training. It follows WPILib's own
// teaching order - feedforward first, then feedback - and its words, so what a student learns
// here matches the docs they will read next.
"use strict";

const Learn = (() => {
  const W = "https://docs.wpilib.org/en/stable/docs/software/advanced-controls/";
  const LINK = {
    pid: [W + "introduction/introduction-to-pid.html", "WPILib: Introduction to PID"],
    ff: [W + "introduction/introduction-to-feedforward.html", "WPILib: Introduction to DC motor feedforward"],
    issues: [W + "introduction/common-control-issues.html", "WPILib: Common control loop tuning issues"],
    turret: [W + "introduction/tuning-turret.html", "WPILib: Tuning a turret position controller (interactive)"],
    flywheel: [W + "introduction/tuning-flywheel.html", "WPILib: Tuning a flywheel velocity controller (interactive)"],
    combine: [W + "controllers/combining-feedforward-feedback.html", "WPILib: Combining feedforward and feedback"],
    pidc: [W + "controllers/pidcontroller.html", "WPILib: PIDController"],
    trap: [W + "controllers/trapezoidal-profiles.html", "WPILib: Trapezoidal motion profiles"],
    profiled: [W + "controllers/profiled-pidcontroller.html", "WPILib: ProfiledPIDController"],
    mmpos: ["https://docs.revrobotics.com/revlib/spark/closed-loop/maxmotion-position-control", "REV: MAXMotion position control"],
    mmvel: ["https://docs.revrobotics.com/revlib/spark/closed-loop/maxmotion-velocity-control", "REV: MAXMotion velocity control"],
    revunits: ["https://docs.revrobotics.com/revlib/spark/closed-loop/units", "REV: closed-loop units"],
    revvel: ["https://docs.revrobotics.com/revlib/spark/closed-loop/velocity-control-mode", "REV: velocity control mode"],
    sysid: [W + "system-identification/introduction.html", "WPILib: Introduction to system identification"],
    statespace: [W + "state-space/state-space-intro.html", "WPILib: Introduction to state-space control (LQR)"],
    lqrwiki: ["https://en.wikipedia.org/wiki/Linear%E2%80%93quadratic_regulator", "Wikipedia: Linear-quadratic regulator"],
    olswiki: ["https://en.wikipedia.org/wiki/Ordinary_least_squares", "Wikipedia: Ordinary least squares"],
    simc: ["https://skoge.folk.ntnu.no/publications/2003/tuningPID/", "Skogestad: Simple analytic rules for PID tuning (SIMC)"],
    filterpsa: ["https://www.chiefdelphi.com/t/psa-rev-spark-default-velocity-filtering-is-still-really-bad-for-flywheels/514567",
      "Chief Delphi: REV SPARK default velocity filtering is still really bad for flywheels (2026)"],
    vcompstory: ["https://www.chiefdelphi.com/t/inconsistent-sparkmax-velocity-control/456497",
      "Chief Delphi: inconsistent SPARK velocity control (one team's shooter fixed by voltage compensation and a retune)"],
    canwiki: ["https://en.wikipedia.org/wiki/CAN_bus", "Wikipedia: CAN bus"],
    canaddr: ["https://docs.wpilib.org/en/stable/docs/software/can-devices/can-addressing.html", "WPILib: FRC CAN device specifications"],
    candevs: ["https://docs.wpilib.org/en/stable/docs/software/can-devices/index.html", "WPILib: CAN devices"],
    netbasics: ["https://docs.wpilib.org/en/stable/docs/networking/networking-introduction/networking-basics.html", "WPILib: Networking basics"],
    netip: ["https://docs.wpilib.org/en/stable/docs/networking/networking-introduction/ip-configurations.html", "WPILib: IP configurations"],
    ntintro: ["https://docs.wpilib.org/en/stable/docs/software/networktables/networktables-intro.html", "WPILib: What is NetworkTables"],
    nttopics: ["https://docs.wpilib.org/en/stable/docs/software/networktables/tables-and-topics.html", "WPILib: NetworkTables tables and topics"],
    ntpubsub: ["https://docs.wpilib.org/en/stable/docs/software/networktables/publish-and-subscribe.html", "WPILib: Publishing and subscribing to a topic"],
    ntnet: ["https://docs.wpilib.org/en/stable/docs/software/networktables/networktables-networking.html", "WPILib: NetworkTables networking"],
    ascope: ["https://docs.advantagescope.org/", "AdvantageScope documentation"],
    elastic: ["https://frc-elastic.gitbook.io/docs", "Elastic dashboard documentation"],
    frccan: ["https://frcelectrical.org/FRC-Control-System/#can-controller-area-network", "FRC Electrical: CAN"],
    frcterm: ["https://frcelectrical.org/FRC-Control-System/#terminating-resistors", "FRC Electrical: terminating resistors"],
    frcpower: ["https://frcelectrical.org/FRC-Control-System/#power-distribution", "FRC Electrical: power distribution"],
    frcradio: ["https://frcelectrical.org/FRC-Control-System/#robot-radio-20", "FRC Electrical: the robot radio"],
    vivid: ["https://frc-radio.vivid-hosting.net/", "Vivid-Hosting: the FRC radio (programming, firmware, lights)"],
    vividhome: ["https://frc-radio.vivid-hosting.net/overview/programming-your-radio-at-home", "Vivid-Hosting: Programming Your Radio At Home"],
    vividfw: ["https://frc-radio.vivid-hosting.net/overview/firmware-releases", "Vivid-Hosting: Firmware Releases"],
    vividup: ["https://frc-radio.vivid-hosting.net/overview/upgrading-firmware", "Vivid-Hosting: Upgrading Firmware"],
    vividled: ["https://frc-radio.vivid-hosting.net/overview/led-status-indications", "Vivid-Hosting: LED Status Indications"],
    rio2image: ["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/roborio2-imaging.html", "WPILib: Imaging your roboRIO 2"],
    rtnssrc: ["https://github.com/wpilibsuite/allwpilib/tree/v2026.1.1/roborioteamnumbersetter", "The roboRIO Team Number Setter's source (allwpilib v2026.1.1)"],
    vscodecmds: ["https://docs.wpilib.org/en/stable/docs/software/vscode-overview/wpilib-commands-vscode.html", "WPILib: WPILib Commands in Visual Studio Code"],
    dsni: ["https://docs.wpilib.org/en/stable/docs/software/driverstation/driver-station.html", "WPILib: FRC Driver Station Powered by NI LabVIEW"],
    radioprog: ["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/radio-programming.html", "WPILib: Programming your Radio"],
    radioapi: ["https://github.com/patfair/frc-radio-api", "frc-radio-api (Patrick Fairbank, MIT): the program the radio runs"],
    rioteam: ["https://docs.wpilib.org/en/stable/docs/software/wpilib-tools/roborio-team-number-setter/index.html", "WPILib: roboRIO Team Number Setter"],
    rioimage: ["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/imaging-your-roborio.html", "WPILib: Imaging your roboRIO 1"],
    frcconn: ["https://frcelectrical.org/Making-Connections/", "FRC Electrical: making connections (crimps, Wagos, Powerpoles)"],
    frcbatt: ["https://frcelectrical.org/Battery/", "FRC Electrical: the battery"],
    mkes17: ["https://revrobotics.com/content/docs/ES17-12_User_Guide.pdf", "MK: ES17-12 battery datasheet"],
    bulead: ["https://batteryuniversity.com/article/bu-201-how-does-the-lead-acid-battery-work", "Battery University: how the lead-acid battery works"],
    busoc: ["https://batteryuniversity.com/article/bu-903-how-to-measure-state-of-charge", "Battery University: measuring state of charge"],
    bucharge: ["https://batteryuniversity.com/article/bu-403-charging-lead-acid", "Battery University: charging lead-acid"],
    bulithium: ["https://batteryuniversity.com/article/bu-409-charging-lithium-ion", "Battery University: charging lithium-ion"],
    ftcbatt: ["https://ftc-docs.firstinspires.org/tech_tips/tech-tips/tech-tip-battery-care/tech-tip-battery-care.html", "FTC docs: battery care (NiMH)"],
    gm0rig: ["https://game-manual-0.readthedocs.io/en/stable/docs/linear-motion-guide/rigging.html", "Game Manual 0: rigging continuous and cascade lifts"],
    firstlift: ["https://www.firstinspires.org/hubfs/lms/frc-guided-experience/m2/l4-extenders-lift-reach-climb-pdf.pdf", "FIRST: extenders - lift, reach, climb"],
    firstshoot: ["https://www.firstinspires.org/hubfs/lms/frc-guided-experience/m2/l3-launchers-placers-pdf.pdf", "FIRST: launchers and placers"],
    firstintake: ["https://www.firstinspires.org/hubfs/lms/frc-guided-experience/m2/l2-game-piece-intakes-pdf.pdf", "FIRST: game piece intakes"],
    wpielev: [W + "introduction/tuning-elevator.html", "WPILib: Tuning an elevator position controller (interactive)"],
    wpiarm: [W + "introduction/tuning-vertical-arm.html", "WPILib: Tuning a vertical arm position controller (interactive)"],
    revff: ["https://docs.revrobotics.com/revlib/spark/closed-loop/feed-forward-control", "REV: feed forward control (kG and kCos)"],
    recalcfly: ["https://www.reca.lc/flywheel", "ReCalc: flywheel calculator"],
    frcmanual: ["https://firstfrc.blob.core.windows.net/frc2026/Manual/2026GameManual.pdf", "2026 FRC game manual (robot rules R609, R621-R624)"],
    awgwiki: ["https://en.wikipedia.org/wiki/American_wire_gauge", "Wikipedia: American wire gauge"],
    wpiwiring: ["https://docs.wpilib.org/en/stable/docs/hardware/hardware-basics/wiring-best-practices.html", "WPILib: wiring best practices"],
    wpibatt: ["https://docs.wpilib.org/en/stable/docs/hardware/hardware-basics/robot-battery.html", "WPILib: the robot battery"],
    ctrecan: ["https://v6.docs.ctr-electronics.com/en/stable/docs/troubleshooting/canbus-troubleshooting.html", "CTRE: CAN bus troubleshooting"],
    molexcrimp: ["https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/2931/Quality%20Crimp%20Handbook.pdf", "Molex: Quality Crimp Handbook"],
    pptools: ["https://www.westmountainradio.com/pdf/PWRcrimpmanual.pdf", "West Mountain Radio: Powerpole crimping manual"],
    ppwiki: ["https://en.wikipedia.org/wiki/Anderson_Powerpole", "Wikipedia: Anderson Powerpole (red right, tongue top)"],
    sb50sheet: ["https://www.farnell.com/datasheets/3046067.pdf", "Anderson: SB50 data sheet (contacts and wire sizes)"],
    cdintake: ["https://www.chiefdelphi.com/t/intake-questions/520682", "Chief Delphi: intake questions (how much to squeeze, 2026)"],
    wagohow: ["https://www.wago.com/us/221-handling-instructions", "WAGO: 221 lever nut handling instructions"],
    revwago: ["https://www.revrobotics.com/rev-15-2491/", "REV: WAGO 221 Inline Splicing Connector, 12 AWG (REV-19-2491-PK50)"],
    wago2401: ["https://www.revrobotics.com/content/docs/REV-19-2490-DS.pdf", "WAGO 221-2401 data sheet (REV's copy)"],
    wagopp45: ["https://www.youtube.com/watch?v=4QVwAT4vd4g", "REV video: WAGO 221-2401 and PP45 comparison, 80 A"],
    wpiwiring26: ["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-1/intro-to-frc-robot-wiring.html", "WPILib: wiring the 2026 robot (KitBot)"],
    spectrum: ["https://docs.google.com/document/d/e/2PACX-1vQk_ghFBN7682QI_17lbBCx8V_RXNomQRR7er-UIzlllsbdpO4RWOQAVnGFZAEypeNm2grS2G9oxFMp/pub", "Spectrum 3847: FRC training curriculum"],
    spmotors: ["https://www.youtube.com/watch?v=vWKKIhUcTzw", "Spectrum 3847: Beginner Motors for FRC (video)"],
    spmotorslides: ["https://docs.google.com/presentation/d/1mY7ZgkHr2y7-nbhTbuT59DtMnN5ITxR3q-kx6YO6MyI/edit", "Spectrum 3847: Beginner Motors for FRC (slides)"],
    spencoders: ["https://www.youtube.com/watch?v=JDbronOFiq4", "Spectrum 3847: Encoders and SPARK MAX controls (video)"],
    spencslides: ["https://docs.google.com/presentation/d/10xCSBSIu5IWV512JZb0nliRcEJuR14BiA8ekJI2pXa4/edit", "Spectrum 3847: Encoders and SPARK MAX controls (slides)"],
    revneo: ["https://www.revrobotics.com/rev-21-1650/", "REV: NEO V1.1 (specs)"],
    revneo2: ["https://docs.revrobotics.com/brushless/neo/2.0", "REV: NEO 2.0"],
    revvortex: ["https://docs.revrobotics.com/brushless/neo/vortex", "REV: NEO Vortex"],
    revconfig: ["https://codedocs.revrobotics.com/java/com/revrobotics/spark/config/sparkbaseconfig", "REV: SPARK configuration (smart and secondary current limits)"],
    revvortexspec: ["https://www.revrobotics.com/rev-21-1652/", "REV: NEO Vortex (specs, pole pairs)"],
    revfaq: ["https://docs.revrobotics.com/brushless/home/faq", "REV: brushless FAQ (the Vortex is an outrunner)"],
    wikibrushed: ["https://en.wikipedia.org/wiki/Brushed_DC_electric_motor", "Wikipedia: brushed DC motor"],
    wikibldc: ["https://en.wikipedia.org/wiki/Brushless_DC_electric_motor", "Wikipedia: brushless DC motor"],
    wikioutrunner: ["https://en.wikipedia.org/wiki/Outrunner", "Wikipedia: outrunner"],
    wikisync: ["https://en.wikipedia.org/wiki/Synchronous_motor", "Wikipedia: synchronous motor (speed and pole pairs)"],
    cdneo42: ["https://www.chiefdelphi.com/t/neo-550-encoder-is-it-absolute/440419", "Chief Delphi: why a NEO counts 42 a turn"],
    wikihall: ["https://en.wikipedia.org/wiki/Hall_effect_sensor", "Wikipedia: Hall-effect sensor"],
    revmaglimit: ["https://docs.revrobotics.com/rev-crossover-products/sensors/magnetic-limit-switch", "REV: Magnetic Limit Switch"],
    wpienc: ["https://docs.wpilib.org/en/stable/docs/hardware/sensors/encoders-hardware.html", "WPILib: encoders (hardware)"],
    wpiencsw: ["https://docs.wpilib.org/en/stable/docs/software/hardware-apis/sensors/encoders-software.html", "WPILib: encoders (software)"],
    revtbe: ["https://docs.revrobotics.com/rev-crossover-products/sensors/tbe", "REV: Through Bore Encoder"],
    ctrecancoder: ["https://v5.docs.ctr-electronics.com/en/stable/ch12a_BringUpCANCoder.html", "CTRE: bringing up a CANcoder (magnet and offset)"],
    ctrecancoder6: ["https://v6.docs.ctr-electronics.com/en/stable/docs/hardware-reference/cancoder/index.html", "CTRE: CANcoder (Phoenix 6; its LED and magnet strength)"],
    wikimems: ["https://en.wikipedia.org/wiki/Vibrating_structure_gyroscope", "Wikipedia: vibrating structure (MEMS) gyroscope"],
    wpigyro: ["https://docs.wpilib.org/en/stable/docs/hardware/sensors/gyros-hardware.html", "WPILib: gyroscopes"],
    reduxgyro: ["https://docs.reduxrobotics.com/canandgyro/", "Redux Robotics: Canandgyro"],
    navxcal: ["https://pdocs.kauailabs.com/navx-mxp/guidance/gyroaccelcalibration/", "Kauai Labs: navX gyro and accelerometer calibration"],
    yagslmodule: ["https://github.com/BroncBotz3481/YAGSL/blob/main/swervelib/SwerveModule.java", "YAGSL: SwerveModule (encoder sync and the drive feedforward; 2025.7 source, same in 2026.4.1)"],
    yagslflex: ["https://github.com/BroncBotz3481/YAGSL/blob/main/swervelib/motors/SparkFlexSwerve.java", "YAGSL: SparkFlexSwerve (speed filter and CAN message rates; 2025.7 source, same in 2026.4.1)"],
    syscorespec: ["https://downloads.limelightvision.io/documents/systemcore_specifications_june15_2025_alpha.pdf", "Limelight: SystemCore specifications (June 2025 alpha)"],
    wpiprox: ["https://docs.wpilib.org/en/stable/docs/hardware/sensors/proximity-switches.html", "WPILib: proximity switches (NO and NC)"],
    wpidio: ["https://docs.wpilib.org/en/latest/docs/hardware/sensors/digital-inputs-hardware.html", "WPILib: digital inputs (roboRIO and SystemCore)"],
    wikiphoto: ["https://en.wikipedia.org/wiki/Photoelectric_sensor", "Wikipedia: photoelectric (break-beam) sensors"],
    adabeam: ["https://learn.adafruit.com/ir-breakbeam-sensors", "Adafruit: IR break-beam sensors"],
    wikitof: ["https://en.wikipedia.org/wiki/Time-of-flight_camera", "Wikipedia: time of flight"],
    canrange: ["https://v6.docs.ctr-electronics.com/en/stable/docs/hardware-reference/canrange/index.html", "CTRE: CANrange"],
    revdist: ["https://docs.revrobotics.com/rev-crossover-products/sensors/2m-distance", "REV: 2m Distance Sensor"],
    revpdh: ["https://docs.revrobotics.com/ion-control/pdh/specs", "REV: PDH specs (current sensing)"],
    wikicurrent: ["https://en.wikipedia.org/wiki/Current_sensing", "Wikipedia: current sensing"],
    wpiapriltag: ["https://docs.wpilib.org/en/stable/docs/software/vision-processing/apriltag/apriltag-intro.html", "WPILib: what AprilTags are"],
    pv3d: ["https://docs.photonvision.org/en/latest/docs/apriltag-pipelines/3D-tracking.html", "PhotonVision: 3D tracking and ambiguity"],
    pvmultitag: ["https://docs.photonvision.org/en/latest/docs/apriltag-pipelines/multitag.html", "PhotonVision: MultiTag"],
    wikipull: ["https://en.wikipedia.org/wiki/Pull-up_resistor", "Wikipedia: pull-up resistor"],
    wpidebounce: ["https://docs.wpilib.org/en/stable/docs/software/advanced-controls/filters/debouncer.html", "WPILib: Debouncer"],
    wikibounce: ["https://en.wikipedia.org/wiki/Switch#Contact_bounce", "Wikipedia: contact bounce"],
    wikiaccel: ["https://en.wikipedia.org/wiki/Accelerometer", "Wikipedia: accelerometer"],
    wikidivider: ["https://en.wikipedia.org/wiki/Voltage_divider", "Wikipedia: voltage divider"],
    cefrc: ["https://file.tavsys.net/control/controls-engineering-in-frc.pdf", "Tyler Veness: Controls Engineering in FRC (free book, PDF, CC BY-SA 4.0); the lessons paraphrase its ideas"],
    cefrcgh: ["https://github.com/calcmogul/controls-engineering-in-frc", "Controls Engineering in FRC on GitHub: the book's source and its Python examples"],
    ssobs: [W + "state-space/state-space-observers.html", "WPILib: State observers and Kalman filters"],
    poseest: [W + "state-space/state-space-pose-estimators.html", "WPILib: Pose estimators (odometry plus vision)"],
    swkin: ["https://docs.wpilib.org/en/stable/docs/software/kinematics-and-odometry/swerve-drive-kinematics.html", "WPILib: Swerve drive kinematics"],
    wpichassis: ["https://docs.wpilib.org/en/stable/docs/software/kinematics-and-odometry/intro-and-chassis-speeds.html", "WPILib: Introduction to kinematics and the ChassisSpeeds class"],
    revmaxswerve: ["https://www.revrobotics.com/rev-21-3005/", "REV: MAXSwerve module (REV-21-3005): gear ratios and free speeds"],
    swodom: ["https://docs.wpilib.org/en/stable/docs/software/kinematics-and-odometry/swerve-drive-odometry.html", "WPILib: Swerve drive odometry"],
    choreo: ["https://choreo.autos/", "Choreo: time-optimal paths for FRC drivetrains"],
    aliaswiki: ["https://en.wikipedia.org/wiki/Aliasing", "Wikipedia: Aliasing"],
    nmwiki: ["https://en.wikipedia.org/wiki/Nelder%E2%80%93Mead_method", "Wikipedia: Nelder-Mead method"],
    bowiki: ["https://en.wikipedia.org/wiki/Bayesian_optimization", "Wikipedia: Bayesian optimization"],
    navx_install: ["https://pdocs.kauailabs.com/navx-mxp/installation/roborio-installation/", "Kauai Labs: installing the navX on the roboRIO's MXP port"],
    navx_specs: ["https://pdocs.kauailabs.com/navx-mxp/technical-specifications/", "Kauai Labs: navX2-MXP specifications (yaw drift)"],
    navx_omni: ["https://pdocs.kauailabs.com/navx-mxp/installation/omnimount/", "Kauai Labs: OmniMount (mounting the navX)"],
    yagsl_gyros: ["https://yagsl.yassrobotics.com/reference/hardware/gyroscopes", "YAGSL 2027: gyroscopes (canandgyro_can; no SPI navX)"],
    sc_intro: ["https://docs.wpilib.org/en/2027/docs/software/systemcore-info/systemcore-introduction.html", "WPILib 2027: Systemcore introduction"],
    sc_removed: ["https://docs.wpilib.org/en/latest/docs/yearly-overview/removed-features.html", "WPILib 2027: removed features (no SPI on Systemcore)"],
    sc_imu: ["https://robotpy.readthedocs.io/projects/robotpy/en/latest/wpilib/OnboardIMU.html", "WPILib (RobotPy docs): OnboardIMU, Systemcore's built-in IMU"],
    fds_intro: ["https://docs.wpilib.org/en/latest/docs/software/firstdriverstation/first-driver-station-introduction.html", "WPILib 2027: the FIRST Driver Station, tab by tab"],
    fds_blog: ["https://wpilib.org/blog/the-2027-first-driver-station", "WPILib blog: the 2027 FIRST Driver Station"],
    wpi_hw: ["https://docs.wpilib.org/en/latest/docs/controls-overviews/control-system-hardware.html", "WPILib: the control system hardware (SystemCore)"],
    primer3161: ["https://github.com/stefacep/FRC-Control-System-Diagrams", "Team 3161: FRC Control System Diagrams (the primer, drawn for SystemCore)"],
    yagsl_modules: ["https://yagsl.yassrobotics.com/explanation/module-behaviors", "YAGSL: module behaviors (cosine compensation, auto-sync, external feedback, skew)"],
    yagsl_schema: ["https://yagsl.yassrobotics.com/upgrading-from-2026-to-2027", "YAGSL: upgrading from 2026 to 2027 (every renamed and removed JSON setting)"],
    yagsl_setup: ["https://config.yagsl.com/beta", "YAGSL: Guided Setup (beta), builds a 2027 swerve folder step by step"],
    yagsl_discord: ["https://discord.gg/yass", "YAGSL's Discord: ask the people who write YAGSL"],
    yagsldrive: ["https://github.com/BroncBotz3481/YAGSL/blob/main/swervelib/SwerveDrive.java", "YAGSL: SwerveDrive (heading correction is in drive(); 2025.7 source, the same calls in 2026.4.1)"],
    yagslexample: ["https://github.com/BroncBotz3481/YAGSL-Example/blob/main/src/main/java/frc/robot/subsystems/swervedrive/SwerveSubsystem.java", "YAGSL's example robot: SwerveSubsystem (where it turns heading correction on and off)"],
    yagsl_drift: ["https://yagsl.yassrobotics.com/reference/swerve-drift-causes", "YAGSL: swerve drive drift, causes and tuning order"],
    revabs: ["https://docs.revrobotics.com/brushless/spark-max/encoders/absolute", "REV: absolute encoders on the SPARK MAX"],
    pp_config: ["https://pathplanner.dev/robot-config.html", "PathPlanner: Robot Config"],
    pp_build: ["https://pathplanner.dev/pplib-build-an-auto.html", "PathPlannerLib: build an auto (AutoBuilder, path-following PID, build at startup)"],
    pp_follow: ["https://pathplanner.dev/pplib-follow-a-single-path.html", "PathPlannerLib: follow a single path (the warmup command)"],
    brk_pdh: ["https://docs.revrobotics.com/ion-control/pdh/overview", "REV: Power Distribution Hub overview (channels, USB-to-CAN)"],
    brk_rev: ["https://docs.revrobotics.com/ion-control/pdh/specs/rev-ato-auto-resetting-breakers", "REV: ATO auto-resetting breakers (how they trip)"],
    brk_ds: ["https://www.revrobotics.com/content/docs/REV-11-1860-1863-DS.pdf", "REV: auto-resetting breaker datasheet (hold and trip times)"],
    brk_ctre: ["https://v6.docs.ctr-electronics.com/en/stable/docs/hardware-reference/talonfx/improving-performance-with-current-limits.html", "CTRE: stator (motor) and supply (battery) current"],
    brk_pdhled: ["https://docs.revrobotics.com/ion-control/pdh/status-led", "REV: PDH status lights (a tripped channel)"],
    fw_rhc2: ["https://docs.revrobotics.com/rev-hardware-client-2/rhc2/overview", "REV: REV Hardware Client 2"],
    fw_rhc2trouble: ["https://docs.revrobotics.com/rev-hardware-client-2/rhc2/troubleshooting", "REV: Hardware Client 2 troubleshooting (2026 firmware, updating over CAN)"],
    fw_recovery: ["https://docs.revrobotics.com/rev-hardware-client-2/rhc2/recovery", "REV: Recovery Mode"],
    fw_revlib: ["https://docs.revrobotics.com/revlib/install/changelog", "REV: REVLib changelog (2026.0.5 warns about old firmware)"],
    fw_releases: ["https://github.com/REVrobotics/REV-Software-Binaries/releases", "REV: firmware releases and their notes (tagged sm- for SPARK MAX, sf- for SPARK Flex: 26.1.5, 26.1.6, 27.0.0)"],
    fw_led: ["https://docs.revrobotics.com/brushless/spark-max/status-led", "REV: SPARK MAX status lights (updating, recovery)"],
    // 12-11: math, mechanisms (two-jointed arms, conveyors, handoffs), the Canandgyro, Ramsete.
    mif_solve: ["https://www.mathsisfun.com/algebra/equations-solving.html", "Math Is Fun: Solving Equations"],
    mif_circle: ["https://www.mathsisfun.com/geometry/circle.html", "Math Is Fun: Circle"],
    mif_trig: ["https://www.mathsisfun.com/sine-cosine-tangent.html", "Math Is Fun: Sine, Cosine and Tangent"],
    mif_pyth: ["https://www.mathsisfun.com/pythagoras.html", "Math Is Fun: Pythagorean Theorem"],
    mif_rad: ["https://www.mathsisfun.com/geometry/radians.html", "Math Is Fun: Radians"],
    mif_unit: ["https://www.mathsisfun.com/geometry/unit-circle.html", "Math Is Fun: Unit Circle"],
    mif_vec: ["https://www.mathsisfun.com/algebra/vectors.html", "Math Is Fun: Vectors"],
    mif_dot: ["https://www.mathsisfun.com/algebra/vectors-dot-product.html", "Math Is Fun: Dot Product"],
    mif_cross: ["https://www.mathsisfun.com/algebra/vectors-cross-product.html", "Math Is Fun: Cross Product"],
    atan2wiki: ["https://en.wikipedia.org/wiki/Atan2", "Wikipedia: atan2"],
    wpicoord: ["https://docs.wpilib.org/en/stable/docs/software/basic-programming/coordinate-system.html", "WPILib: Coordinate system"],
    wpipose: [W + "geometry/pose.html", "WPILib: Translation, Rotation, and Pose"],
    osx_vec: ["https://openstax.org/books/precalculus-2e/pages/8-8-vectors", "OpenStax: Precalculus 2e, 8.8 Vectors (free textbook)"],
    osx_angvel: ["https://openstax.org/books/university-physics-volume-1/pages/10-3-relating-angular-and-translational-quantities", "OpenStax: University Physics Volume 1, 10.3 Relating angular and translational quantities"],
    osx_torque: ["https://openstax.org/books/university-physics-volume-1/pages/10-6-torque", "OpenStax: University Physics Volume 1, 10.6 Torque"],
    osmatrix: ["https://openstax.org/books/precalculus-2e/pages/9-5-matrices-and-matrix-operations", "OpenStax Precalculus 2e: Matrices and matrix operations"],
    osinverse: ["https://openstax.org/books/precalculus-2e/pages/9-7-solving-systems-with-inverses", "OpenStax Precalculus 2e: Solving systems with inverses"],
    b3matmul: ["https://www.3blue1brown.com/lessons/matrix-multiplication", "3Blue1Brown: Matrix multiplication as composition (Essence of Linear Algebra)"],
    b3det: ["https://www.3blue1brown.com/lessons/determinant", "3Blue1Brown: The determinant (Essence of Linear Algebra)"],
    b3inverse: ["https://www.3blue1brown.com/lessons/inverse-matrices", "3Blue1Brown: Inverse matrices, column space and null space (Essence of Linear Algebra)"],
    b3cross: ["https://www.3blue1brown.com/lessons/cross-products", "3Blue1Brown: Cross products (Essence of Linear Algebra)"],
    swkinsrc: ["https://github.com/wpilibsuite/allwpilib/blob/v2026.1.1/wpimath/src/main/java/edu/wpi/first/math/kinematics/SwerveDriveKinematics.java", "WPILib source: SwerveDriveKinematics (v2026.1.1), the matrix it builds"],
    wpixform: ["https://docs.wpilib.org/en/stable/docs/software/advanced-controls/geometry/transformations.html", "WPILib: Transformations"],
    wpitf2d: ["https://github.wpilib.org/allwpilib/docs/release/java/edu/wpi/first/math/geometry/Transform2d.html", "WPILib API: Transform2d (Java)"],
    wpirot2d: ["https://github.wpilib.org/allwpilib/docs/release/java/edu/wpi/first/math/geometry/Rotation2d.html", "WPILib API: Rotation2d (Java)"],
    filterpykf: ["https://filterpy.readthedocs.io/en/latest/kalman/KalmanFilter.html", "FilterPy: KalmanFilter (P starts as the identity)"],
    kfnetmulti: ["https://www.kalmanfilter.net/multiExamples.html", "KalmanFilter.NET: Multivariate Kalman filter examples"],
    osderiv: ["https://openstax.org/books/calculus-volume-1/pages/3-1-defining-the-derivative", "OpenStax Calculus Volume 1: 3.1 Defining the derivative (secant lines become the tangent; CC BY-NC-SA)"],
    osrates: ["https://openstax.org/books/calculus-volume-1/pages/3-4-derivatives-as-rates-of-change", "OpenStax Calculus Volume 1: 3.4 Derivatives as rates of change (speed and acceleration)"],
    osareas: ["https://openstax.org/books/calculus-volume-1/pages/5-1-approximating-areas", "OpenStax Calculus Volume 1: 5.1 Approximating areas (adding up thin rectangles)"],
    osdefint: ["https://openstax.org/books/calculus-volume-1/pages/5-2-the-definite-integral", "OpenStax Calculus Volume 1: 5.2 The definite integral (area, signed area, distance from speed)"],
    wpipidsrc: ["https://github.wpilib.org/allwpilib/docs/release/cpp/_p_i_d_controller_8h_source.html", "WPILib PIDController source (2026.2.2 when checked): the derivative and integral lines"],
    wpifilters: [W + "filters/introduction.html", "WPILib: Introduction to filters (more noise reduction, more delay)"],
    arm997: ["https://www.chiefdelphi.com/uploads/short-url/ipfu4voDsMnjTR8p8qLZy04LNet.pdf", "FRC 997: 2-Jointed Arm Control System for FRC (2023, PDF)"],
    armdyn: ["https://www.chiefdelphi.com/t/whitepaper-two-jointed-arm-dynamics/423060", "Chief Delphi: Two Jointed Arm Dynamics whitepaper (2023)"],
    arm6328: ["https://github.com/Mechanical-Advantage/RobotCode2023/tree/main/src/main/java/org/littletonrobotics/frc2023/subsystems/arm", "FRC 6328 Mechanical Advantage: 2023 two-jointed arm code (kinematics, dynamics, absolute encoders)"],
    gm0belt: ["https://game-manual-0.readthedocs.io/en/stable/docs/power-transmission/belt.html", "Game Manual 0: timing belts (tension and wrap)"],
    revroundbelt: ["https://www.revrobotics.com/ion-round-belt-system", "REV: ION round belt system (6 mm polyurethane, cut about 8% short)"],
    revbelts: ["https://docs.revrobotics.com/ion-build/motion/belts-and-pulleys", "REV: ION belts and pulleys (RT25 and round belt)"],
    idx1138: ["https://1138programming.github.io/design/IndexersandStorages.html", "FRC 1138: indexers and storages"],
    cdindexsense: ["https://www.chiefdelphi.com/t/sensor-for-power-cell-intake/373743", "Chief Delphi: sensors for a ball conveyor (2020)"],
    cdbeamir: ["https://www.chiefdelphi.com/t/break-beam-issues/380973", "Chief Delphi: break beams fooled on the field (2020)"],
    cdrollspeed: ["https://www.chiefdelphi.com/t/intake-speed-vs-robot-speed/518361", "Chief Delphi: intake speed vs robot speed (surface speed math, 2026)"],
    cdrollmatch: ["https://www.chiefdelphi.com/t/2020-intake-compression-and-speed/386269", "Chief Delphi: 2020 intake compression and speed (rollers at different speeds)"],
    cd8013: ["https://www.chiefdelphi.com/t/frc-8013-2024-build-thread/460266?page=2", "Chief Delphi: FRC 8013 2024 build thread (two beam breaks, the transfer)"],
    cd3467: ["https://www.chiefdelphi.com/t/team-3467-2024-build-blog/445350?page=4", "Chief Delphi: FRC 3467 2024 build blog (beam breaks in intake and feeder)"],
    cd3161: ["https://www.chiefdelphi.com/t/tronic-titans-3161-build-thread-open-alliance-2024/447265", "Chief Delphi: FRC 3161 2024 build thread (roller gaps, flipping, feeding at speed)"],
    wpicompose: ["https://docs.wpilib.org/en/stable/docs/software/commandbased/command-compositions.html", "WPILib: command compositions (sequences, until, withTimeout)"],
    cg_specs: ["https://docs.reduxrobotics.com/canandgyro/electrical-specs/", "Redux Robotics: Canandgyro specifications (drift, range, power, CAN)"],
    cg_leds: ["https://docs.reduxrobotics.com/canandgyro/led-codes/", "Redux Robotics: Canandgyro LED codes"],
    cg_cal: ["https://docs.reduxrobotics.com/canandgyro/programming/calibrating/", "Redux Robotics: calibrating the Canandgyro (keep it still, at least 7 s)"],
    cg_prog: ["https://docs.reduxrobotics.com/canandgyro/programming/", "Redux Robotics: programming the Canandgyro (getYaw, setYaw, isCalibrating)"],
    cg_faults: ["https://docs.reduxrobotics.com/canandgyro/programming/faults/", "Redux Robotics: Canandgyro faults (Power Cycle, sticky faults)"],
    cg_issues: ["https://docs.reduxrobotics.com/canandgyro/known-issues/", "Redux Robotics: Canandgyro known issues (pitch and roll settling)"],
    cg_shop: ["https://shop.reduxrobotics.com/products/boron-canandgyro", "Redux Robotics: Boron Canandgyro product page (18 mm tall, 1 in hole pattern)"],
    alch_id: ["https://docs.reduxrobotics.com/alchemist/can-id-setup/", "Redux Robotics: setting a CAN ID in Alchemist (Blink LEDs, ID conflicts)"],
    alch_install: ["https://docs.reduxrobotics.com/alchemist/installation/", "Redux Robotics: installing Alchemist and connecting it to the robot (CANLink)"],
    wpiramsete: [W + "trajectories/ramsete.html", "WPILib: Ramsete controller (deprecated; what b and zeta do, their defaults)"],
    ramseteapi: ["https://github.wpilib.org/allwpilib/docs/release/java/edu/wpi/first/math/controller/RamseteController.html", "WPILib API: RamseteController (deprecated since 2025, for removal)"],
    ltvuni: ["https://github.wpilib.org/allwpilib/docs/release/java/edu/wpi/first/math/controller/LTVUnicycleController.html", "WPILib API: LTVUnicycleController, the recommended replacement"],
    ramsetepdf: ["https://file.tavsys.net/control/ramsete-unicycle-controller.pdf", "Tyler Veness: Ramsete Unicycle Controller (the formula, step by step, and its units)"],
    ramsetepaper: ["https://www.diag.uniroma1.it/~labrob/pub/papers/RAMSETE_Chap_LNCIS270.pdf", "De Luca, Oriolo and Vendittelli: Control of Wheeled Mobile Robots: An Experimental Overview (2001, the original controller, section 5.3)"],
    diffkin: ["https://docs.wpilib.org/en/stable/docs/software/kinematics-and-odometry/differential-drive-kinematics.html", "WPILib: Differential drive kinematics (v and omega to left and right wheel speeds)"],
  };

  // The course, in teaching order. "units" in a lesson tie it to the numbers the tool shows.
  // Chapters in the order a new team member meets them (Stuart 12-10: "make more sense to a new
  // freshman"): running it safely first, then what a control loop is (Stuart 12-10: "move up what a control
  // loop is"), so every later chapter has the idea to hang on, then the hardware they touch (power, connectors, motors, CAN,
  // sensors), then mechanisms, swerve and calibrating, then control - feedforward before feedback, as
  // WPILib teaches it. Each chapter starts with the basics and ends with the deeper pages; Next follows it.
  const UNITS = [
    { id: "safety", title: "1. Start here: running the robot safely", lessons: ["robot_mode", "environment", "deadman", "simulator", "first_ds_2027", "systemcore_2027"] },
    { id: "basics", title: "2. What a control loop is", lessons: ["control_loop", "setpoint", "measurement", "error", "control_effort"] },
    { id: "power", title: "3. Power: the battery and where its power goes", lessons: ["lead_acid", "battery", "battery_charging", "battery_types", "power_path", "pdh", "breaker_sizing", "wire_gauge", "wire_loss",
      "battery_current"] },
    { id: "wiring", title: "4. Wiring it well: connectors and build quality", lessons: ["crimp_powerpole", "crimp_sb50", "crimp_molex_sl", "wago_lever", "wiggle_test", "build_quality", "after_match"] },
    { id: "motors", title: "5. Motors: how they work", lessons: ["motor_basics", "brushed_brushless", "inrunner_outrunner", "pole_pairs", "motor_efficiency", "motor_model", "motor_inventory", "coast_mode"] },
    { id: "motorcare", title: "6. Keeping motors alive", lessons: ["current_limit", "stall", "heat_estimate", "derate", "thermal_override"] },
    { id: "can", title: "7. The CAN bus: how the parts talk", lessons: ["can_bus", "can_termination", "frc_can_id", "spark_firmware", "can_heartbeat", "can_frame", "can_arbitration", "can_load", "can_fd"] },
    { id: "network", title: "8. The robot's network and NetworkTables", lessons: ["robot_network", "team_numbers", "roborio_team", "roborio_imaging", "systemcore_team", "radio_program", "radio_firmware", "networktables", "nt_topics", "nt_timing", "dashboards"] },
    { id: "controllers", title: "9. The drive team's joysticks", lessons: ["deadband", "stick_drift", "button_bounce"] },
    { id: "sensors", title: "10. Sensors: switches, beams and distance", lessons: ["pull_resistor", "limit_switch", "contact_bounce", "break_beam", "time_of_flight", "hall_effect", "current_sensing"] },
    { id: "encoders", title: "11. Encoders: measuring how far it turned", lessons: ["encoder_quadrature", "encoder_magnetic", "motor_encoder", "absolute_encoder", "gear_ratio", "inversion", "offset", "backlash", "quantization", "aliasing",
      "velocity_filter", "encoder_sync", "steer_on_absolute"] },
    { id: "gyros", title: "12. Gyros: which way the robot faces", lessons: ["gyro", "gyro_mems", "accelerometer", "canandgyro"] },
    { id: "mechs", title: "13. Mechanisms: what each kind is", lessons: ["mech_roller", "mech_conveyor", "mech_handoff", "mech_flywheel", "mech_arm", "mech_multi_arm", "mech_elevator", "configuration_space", "design_for_control"] },
    { id: "swerve", title: "14. Swerve drive", lessons: ["swerve_module", "swerve_kinematics", "yagsl", "field_relative", "odometry", "pose_exponential", "module_flip", "carpet_scrub", "yagsl_compensation", "heading_correction", "ramsete", "nonholonomic_followers"] },
    { id: "calibrate", title: "15. Calibrating: what each step does and why", lessons: ["hand_check", "bevel_gear", "straight_edge", "hold_still", "redeploy", "wheel_size", "slip_current", "moment_of_inertia", "pathplanner_model",
      "pathplanner_settings"] },
    { id: "vision", title: "16. Cameras and the field", lessons: ["apriltag_detect", "camera_mount", "vision_pose", "noise_basics", "kalman_filter", "pose_fusion", "field_survey"] },
    { id: "ff", title: "17. Feedforward: answer before the question", lessons: ["feedforward", "kS", "kV", "kA", "kG", "plant_inversion", "r_squared"] },
    { id: "fb", title: "18. Feedback: fix what feedforward missed", lessons: ["feedback", "kP", "kD", "kI", "integral_windup", "iZone", "rev_units"] },
    { id: "read", title: "19. Reading a step response", lessons: ["step_response", "dead_time", "zero_order_hold", "delay_margin", "rise_time", "overshoot", "settling_time", "steady_state_error", "oscillation", "poles", "kalman_smoother"] },
    { id: "limits", title: "20. When the motor can't do what it's told", lessons: ["saturation", "voltage_sag", "traction", "ramp_rate"] },
    { id: "model", title: "21. Measure, then compute: model-based tuning", lessons: ["model_tuning", "system_id", "quick_sysid", "hold_band", "least_squares", "state_space", "lqr", "simc", "latency_compensation", "disturbance_estimate", "spark_modes", "maxmotion_limits", "voltage_compensation",
      "check_runs", "sim_vs_real", "what_if", "discretization", "bode_sysid"] },
    { id: "autotune", title: "22. Auto-tuning: how the tuner picks gains", lessons: ["tune_order", "auto_tune", "drive_levels", "tune_score", "score_noise", "explore_grid", "advice_rules", "model_seed", "nelder_mead",
      "bayes_search"] },
    { id: "profile", title: "23. Second order: motion profiles (after first-order tuning works)", locked: true, lessons: ["motion_profile", "trapezoid_profile", "cruise_velocity", "max_acceleration", "ff_uses_setpoint", "maxmotion_position", "maxmotion_velocity",
      "allowed_profile_error", "profiled_pid", "holonomic_follower", "trajectory_optimization", "mpc"] },
    // Stuart 12-11: "something on the math ... at the sophomore in high school level": algebra and trig,
    // vectors, matrices and transformations, then the calculus under PID. A chapter to read any time.
    { id: "math", title: "24. The math behind it: algebra to calculus", lessons: ["math_algebra_trig", "math_vector_sum", "math_dot_product",
      "math_cross_product", "math_matrix", "math_transform", "math_field_to_motors", "math_determinant", "math_identity", "math_derivative", "math_integral"] },
  ];

  // Decision 280: the official 2027 pictures (img/y2027/, every one credited in img/ATTRIBUTION.md).
  // A figure with year: 2027 is the 2027 SystemCore robot's; it shows only while the robot project's
  // year is 2027 or unknown (year()), and its caption says it is 2027's. FIRST's logo on the icon and
  // on SystemCore is FIRST's trademark: shown as it is, never changed.
  const CC = `<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>`;
  const BY_FDS = `From WPILib's <a href="${LINK.fds_intro[0]}" target="_blank" rel="noopener">FIRST Driver Station</a> page, ${CC}.`;
  const BY_HW = `From WPILib's <a href="${LINK.wpi_hw[0]}" target="_blank" rel="noopener">control system hardware</a> page, ${CC}. FIRST and the FIRST logo are trademarks of FIRST.`;
  const BY_PRIMER = `From <a href="${LINK.primer3161[0]}" target="_blank" rel="noopener">The FRC Control System - A Primer</a> by Team 3161, ${CC}: cropped, its motor-controller panel left out.`;
  const Y27 = {
    status: { src: "img/y2027/ds-status-panel.png", year: 2027, credit: BY_FDS,
      alt: "The FIRST Driver Station's status pane: three lights at the left and three more in the middle (green bars when good, one red), the battery at 12.23 V, the words TeleOperated Disabled, the mode buttons Tele, Auto, Util and Match, the team station Red 1, Team 1 at IP 172.30.0.1, and the Enable and Disabled buttons.",
      caption: "On a 2027 SystemCore robot: the FIRST Driver Station's status pane - its lights, the battery, the mode (Tele, Auto, Util), Enable and Disabled." },
    control: { src: "img/y2027/ds-control-tab.png", year: 2027, credit: BY_FDS,
      alt: "The whole FIRST Driver Station window on its first tab, Control (a rocket): drop-downs to pick the TeleOperated, Autonomous and Utility OpModes, a column of red status lights, the battery, the match timer, the Enable and Disabled buttons, and a battery graph on the right.",
      caption: "On a 2027 SystemCore robot: the Control tab (the rocket) picks each mode's OpMode." },
    gamepad: { src: "img/y2027/ds-gamepad-tab.png", year: 2027, credit: BY_FDS,
      alt: "The FIRST Driver Station's Gamepad tab: a list of controllers with 0 - Xbox 360 Controller at the top, up and down arrow buttons to move it, a Locked switch, and a drawing of the controller showing which buttons and sticks are pressed.",
      caption: "On a 2027 SystemCore robot: the Gamepad tab replaces the USB tab. The number before a controller is its port; drag it, or use the arrows, to change it." },
    team: { src: "img/y2027/ds-settings-team.png", year: 2027, credit: BY_FDS,
      alt: "The FIRST Driver Station's Settings tab, a gear: boxes for Team Number, Window Mode and Game Data, and switches for Team Number Required, Allow Joysticks in Auto, Enable Gamepad Slot Shortcuts and Use WiFi Static Address.",
      caption: "On a 2027 SystemCore robot: the team number goes in the Settings tab (the gear)." },
    restart: { src: "img/y2027/ds-settings-restart.png", year: 2027, credit: BY_FDS,
      alt: "Further down the FIRST Driver Station's Settings tab: buttons for Restart Robot Code, Stop Robot Code, Reboot Robot, Reset Times To FTC, Reset Times To FRC, About FIRST Driver Station, and Keyboard Shortcuts.",
      caption: "On a 2027 SystemCore robot: Restart Robot Code and Reboot Robot are in the Settings tab." },
    reporting: { src: "img/y2027/ds-reporting-tab.png", year: 2027, credit: BY_FDS,
      alt: "The FIRST Driver Station's Reporting tab: a CAN line for buses 0 to 4, the laptop's battery, CPU and memory, and a Versions box naming the Driver Station, WPILib and SystemCore versions; in the middle, the status lights green but FMS and the gamepad.",
      caption: "On a 2027 SystemCore robot: the Reporting tab replaces Diagnostics - versions, the CAN buses and the laptop." },
    icon: { src: "img/y2027/first-ds-icon.png", year: 2027, credit: `${BY_FDS} FIRST and the FIRST logo are trademarks of FIRST.`,
      alt: "The FIRST Driver Station's icon, a white game controller on green, as a desktop shortcut and as an app in the Start menu.",
      caption: "Its icon: a game controller on green." },
    systemcore: { src: "img/y2027/systemcore.png", year: 2027, credit: BY_HW,
      alt: "The Limelight SystemCore from the front: power in at the top left, the BRIDGE and LINK ports, CAN bus 0 to 4, status lights PWR, MODE and STATUS beside a small screen, an Ethernet port, USB 0 to 3, I2C 0 and 1, the RSL port, and SMART I/O 0 to 5 along the bottom.",
      caption: "On a 2027 robot: SystemCore, with five CAN buses (0-4), six Smart I/O ports and no MXP port." },
    primer: { src: "img/y2027/primer-2027.png", year: 2027, credit: BY_PRIMER,
      alt: "A wiring diagram of a basic 2027 robot: the robot signal light, the radio powered over Ethernet, SystemCore wired to them and to a limit switch, an analog encoder and a USB camera, the CAN bus running to a REV Power Distribution Hub, its high and low current channels with breakers and fuses, and the battery.",
      caption: "What's on a 2027 robot: SystemCore, the radio, the signal light, sensors, the PDH and the battery." },
  };
  // A lesson about 2027 itself shows its pictures whatever the robot's year: the same, untagged.
  const any = f => Object.assign({}, f, { year: undefined });

  const L = {
    control_loop: { title: "A control loop", short: "Measure, compare with what you want, push to close the gap, repeat - a thousand times a second on a SPARK.",
      figure: { src: "img/lesson/control_loop.svg", alt: "A dot travels round a ring of three stops, measure, compare and push, lighting each in turn, while a wheel in the middle turns a little closer to its dashed setpoint heading after every push.", caption: "Measure, compare, push, repeat: 1000 times a second on a SPARK MAX." },
      body: [
        "Every motor here is controlled the same way. You say what you want (the <b>setpoint</b>). A sensor says what is happening (the <b>measurement</b>). The difference is the <b>error</b>. The controller turns the error, plus what it already knows about the motor, into a voltage (the <b>control effort</b>).",
        "Then it measures again and does it all again. On a SPARK MAX the steering loop runs 1000 times a second inside the motor controller, which is why it can be quick and precise.",
        "Two halves do the work. <b>Feedforward</b> uses physics to guess the voltage before any error shows up. <b>Feedback</b> (PID) fixes whatever error is left. WPILib teaches feedforward first, and so does this tool.",
        "Each turn of the loop holds its output until the next, so a loop is on average half a turn late: about 0.5 ms on a SPARK, about 10 ms in 20 ms robot code. A loop that is fine at 1 ms can ring at 20 ms with the same gains."],
      links: ["pid", "ff", "cefrc"] },
    setpoint: { title: "Setpoint", short: "What you want: the angle a wheel should point, or the speed it should spin. WPILib also calls it the reference, r(t).",
      figure: { src: "img/lesson/setpoint.svg", alt: "A graph drawn left to right: the dashed blue setpoint line jumps suddenly from start to target, and the solid orange measured line follows it up.", caption: "The setpoint is the dashed line; a step test jumps it suddenly." },
      body: ["The target. On the graphs it is the dashed line. In a step test the tool jumps the setpoint suddenly, because a sudden jump shows everything about how a loop behaves in one picture."], links: ["pid"] },
    measurement: { title: "Measurement", short: "What the sensor says is really happening right now - WPILib's process variable, y(t). The controller only knows what its sensor tells it.",
      figure: { src: "img/lesson/measurement.svg", alt: "A smooth gray line shows what really happens and a solid orange staircase shows what the sensor reports: it starts rising a little late and moves in steps.", caption: "The measurement is the solid line: a little late and a little coarse." },
      body: ["The solid line on the graphs. Every sensor is a little late and a little coarse (see quantization and the speed filter). The controller cannot react to anything faster than its sensor can see."], links: ["pid"] },
    error: { title: "Error", short: "Setpoint minus measurement: how far off it is, and which way. Everything feedback does starts here.",
      figure: { src: "img/lesson/error.svg", alt: "A red bar spans the gap between the dashed setpoint and the orange measured line as it climbs, goes a little past and settles, while a lower graph draws that gap, the error, from large and positive through slightly negative to zero.", caption: "Error = setpoint − measurement: how far off, and which way." },
      body: ["Error = setpoint - measurement. Positive means 'not there yet' in the positive direction.",
        "On the 'What the controller did' graph, every feedback term is built from the error: P from its size, D from how fast it changes, I from how long it has lasted."], links: ["pid"] },
    control_effort: { title: "Control effort", short: "What the controller sends to the motor - here, volts. More volts, more push. It can never be more than the battery has.",
      figure: { src: "img/lesson/control_effort.svg", alt: "A green volts line rises, flattens at the dashed battery line while the controller asks for more, then comes down, and a push arrow beside a motor grows and shrinks with it.", caption: "More volts, more push, but never more than the battery has." },
      body: ["The output, u(t). A SPARK thinks in duty cycle (a fraction of a set voltage: 12 V with YAGSL's voltage compensation, else the battery's); this tool shows volts so the parts add up and you can compare with the battery line.",
        "When the controller asks for more than the battery has, the motor is <b>saturated</b>: see that lesson."], links: ["pid", "issues"] },

    feedforward: { title: "Feedforward", short: "The voltage physics says you need, sent right away, before any error appears. Done well, it does most of the work.",
      figure: { src: "img/lesson/feedforward.svg", alt: "As the dashed setpoint speed ramps up, a large gray feedforward volts area rises at the same moment and carries most of the volts, while a thin blue feedback sliver adds the little left over and the measured speed follows closely.", caption: "Feedforward answers from the setpoint at once and does most of the work." },
      body: [
        "A motor needs a predictable voltage to do a job: a little to get going (kS), more the faster it spins (kV), more again to speed up (kA). WPILib writes it as <code>V = kS·sgn(v) + kV·v + kA·a</code>.",
        "Feedforward uses the <b>setpoint</b>, not the measurement. It does not wait for something to go wrong; it answers before the question. That is why a drive wheel with a measured feedforward is within a few percent of its target before PID does anything.",
        "The drive_ff test measures kS, kV and kA for each module. Steering uses feedback only in YAGSL.",
        "Feedforward cannot make a loop shake, ring or run away. Controls Engineering in FRC shows why: whether a loop is stable depends only on how it reacts to what it measures, and true feedforward never reads the sensor, only the plan. Wrong feedforward makes a mechanism lag, miss or overshoot the plan, but it can't start an oscillation. So when something oscillates, look at the feedback gains and the delay first."],
      see: "On the drive graphs, the gray FF line carries most of the voltage while holding a speed.", links: ["ff", "combine", "flywheel", "cefrc"] },
    kS: { title: "kS - static friction", short: "Volts it takes just to get the mechanism moving. Below kS nothing happens.",
      figure: { src: "img/lesson/kS.svg", alt: "Volts rise slowly while the wheel's speed stays at zero below a dashed kS line; once the volts pass kS the wheel on the carpet breaks free and turns, and it stops again when they drop back below.", caption: "Below kS nothing happens; kS is the volts to break free." },
      body: ["Bearings, gears and carpet grip all resist the start of motion. kS is the voltage that just overcomes them, in volts. It points the way you want to go and does not depend on speed.",
        "A module needing much more kS than the others is binding: a rubbing wheel, debris, or a misaligned pinion.",
        "That guarantee holds only while kS is pointed by the plan's direction (the setpoint's speed). Point it by the error instead and it reads the sensor: it has quietly become feedback, a full-size push that flips every time the mechanism crosses its target. That is why an error-signed kS hunts back and forth, and why the tool sets kS to 0 in plain Position mode."], links: ["ff", "cefrc"] },
    kV: { title: "kV - volts per speed", short: "Extra volts for each m/s of speed (the code's units), mostly the motor's back-EMF. Holding a speed takes kS + kV x speed; kV is the part that grows with speed.",
      figure: { src: "img/lesson/kV.svg", alt: "A dot slides up a straight line of volts against speed while a wheel beside it spins faster and a green volts bar rises with it.", caption: "To hold a faster speed takes more volts: kV × speed, a straight line." },
      body: ["A spinning motor is also a generator, pushing back against the battery (back-EMF). To hold a speed you must out-push it, and the push-back grows in a straight line with speed. kV is that slope, in volts per m/s: the code's units, so the number here is the number in the file.",
        "The speed in kV is the speed the code reports, worked out from the motor's own turns with the gear ratio and wheel size in the files. So kV follows those configured numbers: fix a wrong ratio in the files and the measured kV changes with it, while the real gearing never shows. With the files fixed, what moves kV is the motor itself (a different motor fitted, or magnets weakened by heat) or, on carpet, a wheel whose real size has changed."], links: ["ff"] },
    kA: { title: "kA - volts per acceleration", short: "Extra volts to speed up, for each m/s² of acceleration (the code's units). It reflects how heavy the robot is.",
      figure: { src: "img/lesson/kA.svg", alt: "While the speed ramps up the green volts line sits a shaded step above the dashed kV × speed line, and the extra drops away once the speed holds steady.", caption: "kA adds extra volts only while speeding up." },
      body: ["Speeding up a robot takes force, and force takes current, and current takes voltage. kA is in volts per m/s² (the code's units). On blocks it is tiny (just a wheel); on the floor it carries a quarter of the robot.",
        "YAGSL's module loop uses kA whenever it isn't 0: each loop it hands WPILib's feedforward the speed it asked for last loop and the speed asked for next (calculateWithVelocities), so speeding up gets kA's extra volts. Its default is 0. Measuring it also tells you how hard the robot can accelerate."], links: ["ff", "yagslmodule"] },
    kG: { title: "kG - gravity (kCos for an arm)", short: "Volts to hold the mechanism up against gravity. An elevator's is the same everywhere; an arm's is kG x cos(angle): most when level, none straight up.",
      figure: { src: "img/lesson/kG.svg", alt: "An elevator carriage moves between heights with its volts bar unchanged, while an arm swings from level to straight up and its volts bar shrinks from full to empty.", caption: "Elevator: the same kG everywhere. Arm: kG × cos(angle), most when level." },
      body: ["Gravity pulls the same way all the time, so the volts to hold against it are added whatever else the loop does. For an elevator that is one number: kG. For an arm it depends on the angle: level, all of the weight hangs on the motor; straight up, none does.",
        "REV calls the arm's version <b>kCos</b>: the SPARK multiplies it by the cosine of the arm's angle, so the encoder must read 0 when the arm is level (and kCosRatio must turn its readings into turns of the arm). Use kG or kCos, never both: the tool sets the other one to 0.",
        "Before it applies kCos, the tool checks REV's angle (the SPARK's position x kCosRatio) against the angle the measuring run saw. More than 5 degrees apart and it leaves kCos alone and says what kCosRatio and zero it needs: kCos at the wrong angle pushes the arm the wrong amount everywhere.",
        "kG sits in the middle of the hold band: a little more and it rises, a little less and it sags.",
        "You can predict kG before measuring it. For an elevator, the volts to hold still are the weight's pull turned into motor current, times the motor's resistance: (resistance x drum radius x mass x g) / (gear ratio x torque per amp). For an arm, use the distance to its center of mass (half the length for a plain bar) in place of the drum radius, times cos(angle). A measured kG far from this means a spring or cable is helping, the gearing isn't what the files say, or it is heavier than you think."],
      links: ["ff", "cefrc"] },

    feedback: { title: "Feedback (PID)", short: "Measures the error and pushes to shrink it. It fixes what feedforward got wrong - bumps, friction, wear.",
      figure: { src: "img/lesson/feedback.svg", alt: "A three-step loop (measure, find the error, push) above a graph where a bump knocks the measured position off its target and the feedback push, zero while on target, jumps up and brings it back.", caption: "Feedback only pushes once something is wrong, and pushes to shrink the error." },
      body: ["Feedback looks at the error and responds. Its three classic terms are P, I and D. WPILib's one-line summary: P drives the position error to zero, D drives the velocity error to zero, and I drives the accumulated error to zero.",
        "Feedback alone works, but it only pushes once something is already wrong. With good feedforward, feedback can stay gentle - which means less noise, less buzzing, less heat."], links: ["pid", "combine", "cefrc"] },
    kP: { title: "kP - the spring", short: "Push = kP x error. Like a spring: the further from the target, the harder it pulls. More kP is faster, until it overshoots or buzzes.",
      figure: { src: "img/lesson/kP.svg", alt: "A block tied to its target by a spring: pulled out twice as far, its push toward the target is twice as big, and a straight-line graph of push against error.", caption: "Push = kP × error: twice the error, twice the push." },
      body: [
        "P is proportional: twice the error, twice the push. WPILib calls it a software spring - Hooke's law.",
        "Too little: slow, and on carpet the wheel stops a few degrees short because the small push near the target cannot beat friction. Too much: overshoot, ringing, and an angry buzz from a coarse sensor.",
        "In REV units kP is duty cycle per unit of error: steering kP 0.01 means 1% of 12 V per degree (YAGSL's voltage compensation), so 10° of error gives 0.1 x 12 V = 1.2 V."],
      see: "On 'What the controller did', the P line is big just after a step and fades as the error closes.", try: "Practice pod, Steering, floor: try kP 0.005, 0.01 and 0.03 and compare rise time and what is left over.",
      links: ["pid", "turret"] },
    kD: { title: "kD - the damper", short: "Push = kD x how fast the error changes. Like a shock absorber: it brakes the motion as the target gets close, so it does not overshoot.",
      figure: { src: "img/lesson/kD.svg", alt: "Two blocks driven to a target with the same kP: with P only it shoots past and swings back; with P and D a braking push grows as it closes in fast and it stops on the target, and a graph shows the D push pointing opposite the P push.", caption: "D brakes harder the faster the error is closing." },
      body: [
        "D reacts to the error's rate of change. As the mechanism rushes toward the target the error shrinks quickly, and D pushes back - a damper.",
        "It lets you use more kP without overshoot. Too much D amplifies sensor noise into buzzing, because noise changes quickly.",
        "REV's kD acts on the change in error over one 1 ms controller step, not per second, so a REV kD is 1000 times WPILib's per-second number for the same damping. Change it by factors of two and watch the result.",
        "kD belongs on position loops (steering, arms, elevators). A speed loop (flywheel, roller, drive wheel) rarely needs it: Controls Engineering in FRC works the math and finds kP alone sets a flywheel's response."],
      see: "On 'What the controller did', the D line points opposite the P line as the target nears: that is braking.", links: ["pid", "pidc", "cefrc"] },
    zero_order_hold: { title: "Why a slow loop is a late loop", short: "A controller holds each output until its next turn, so on average it acts half a turn late: about 0.5 ms on a SPARK, about 10 ms in 20 ms robot code.",
      figure: { src: "img/lesson/zero_order_hold.svg", alt: "A smooth curve of what the loop wants is drawn left to right. A fine staircase that changes every millisecond hugs it. A coarse staircase that changes only every 20 ms trails it; a dashed copy of the curve shifted half a step to the right runs through the middle of each stair, showing the hold makes the slow loop about half a step late on average.", caption: "A loop holds its output until its next turn; a slow loop's stairs trail the curve." },
      trainer: "zoh_rate", body: ["A digital controller works in turns. It reads the sensor, computes a voltage, then holds that voltage fixed until its next turn. That hold is called a <b>zero-order hold</b>, and on average it makes the controller half a turn late.",
        "A SPARK takes a turn every 1 ms, so it gives up about half a millisecond. Robot code takes a turn every 20 ms, so it gives up about 10 ms before the CAN bus or a speed filter adds anything. Being late eats into the loop's safety margin, and the faster the mechanism, the more it hurts.",
        "That is why steering and flywheel loops run on the SPARK while slower planning runs on the robot controller. A loop that was fine at 1 ms can ring at 20 ms with the same gains: slide the loop period below and watch."],
      links: ["cefrc"] },
    delay_margin: { title: "How much delay a loop can take", short: "Every loop has a margin before it starts swinging on its own. Each source of delay spends some of it; when it runs out, it oscillates whatever the gains.",
      figure: { src: "img/lesson/delay_margin.svg", alt: "A bar labeled phase margin starts full. Three chunks are eaten off it in turn: the controller's hold, the speed filter, and the CAN bus, leaving a thin sliver. Below, a step response is drawn after each bite: smooth at first, then overshooting, then ringing on and on once the margin is nearly gone.", caption: "Each source of lag eats some of the margin; with none left, the loop rings." },
      trainer: "delay_gain", body: ["Every loop has a safety margin before it starts swinging on its own. <b>Phase margin</b> measures it as how much extra lag the loop can absorb. Delay spends that margin steadily, and the faster the loop tries to respond, the more each millisecond costs.",
        "An ideal LQR loop with every state measured starts with a generous margin (60 degrees, and its gain could halve without going unstable). Real loops spend part of it on the controller's hold, the speed filter and CAN messages. When the margin runs out, the mechanism oscillates no matter how carefully the gains were chosen.",
        "The fixes: cut the delay (a shorter speed filter, the loop on the SPARK), or ask less of the loop (gentler gains, a slower response). Sloth Tune measures the delay first for exactly this reason."],
      links: ["cefrc"] },
    quick_sysid: { title: "Measuring kS, kV, kA by hand", short: "Raise the volts until it just moves (kS); apply one voltage and note its top speed (kV) and how fast it sped up at the start (kA).",
      figure: { src: "img/lesson/quick_sysid.svg", still: true, alt: "A speed-versus-time curve rises from zero and levels off at a top speed v. A tangent line at the start shows the starting acceleration a. An inset shows the fixed voltage step u.", caption: "One fixed voltage from rest: the top speed gives kV, the starting slope kA." },
      body: ["The measuring run fits kS, kV and kA from thousands of samples. The hand version is rougher, but it shows what each number means:",
        "1. Turn the voltage up slowly from zero; where the mechanism first moves is <b>kS</b>. 2. Apply one fixed voltage u, well above kS, from rest; note the top speed v it settles at and how fast it was speeding up at the very start, a. 3. <b>kV</b> = (u - kS) / v. 4. <b>kA</b> = (u - kS - kV x speed then) / a, which at the very start is just (u - kS) / a.",
        "The start acceleration is the hard part: Controls Engineering in FRC suggests the biggest jump between two neighboring speed samples, divided by the time between them. A very light, fast mechanism can have a kA so small it hardly matters. Use this as a sanity check when the tool's fit looks odd."],
      links: ["cefrc", "sysid"] },
    motor_model: { title: "From datasheet to model", trainer: "motor_order", short: "A motor is a coil with resistance plus a built-in generator. Four datasheet numbers give its constants, and from them a mechanism's kV and kA before it is built.",
      figure: { src: "img/lesson/motor_model.svg", still: true, alt: "A circuit: the battery's voltage drives current through the coil's resistance R and a generator whose back-voltage grows with speed. The current, times torque per amp, makes the torque that turns the gear.", caption: "Volts split into current x R (torque, heat) and back-EMF (speed)." },
      body: ["A motor is a coil with resistance R and a generator built in. The voltage you apply splits in two: current x R (which makes torque, and heat) and the back-voltage from spinning (speed / the motor's speed-per-volt). Torque is current x torque-per-amp.",
        "From those two facts come the motor's whole speed-torque line and a mechanism's feedforward kV and kA. All the constants come from four datasheet numbers: stall torque, stall current, free speed and free current. Two motors on one gearbox act like one motor with twice the stall torque and current.",
        "Knowing these lets you predict kV and kA before you build, and spot a measured value that can't be right. The coil also has inductance, but it makes the current lag the voltage by only fractions of a millisecond, so FRC models leave it out."],
      links: ["cefrc"] },
    design_for_control: { title: "Build it to be controllable", short: "Good hardware makes control easy: little slack, spare push, sensors where they matter. A neat mechanical answer beats a big software one.",
      figure: { src: "img/lesson/design_for_control.svg", alt: "A seesaw starts tipped toward a box labeled clever code. Three blocks drop onto the other side one at a time: little slack in the gears, motors with spare push, and sensors where they matter. The seesaw tips toward the hardware side.", caption: "Good hardware outweighs clever code." },
      body: ["FRC is mainly a mechanical contest, and software usually gets the least testing time. Good hardware makes control easy: little slack in the gears, motors and ratios with spare push to fix mistakes, and sensors placed where they measure what matters.",
        "If a mechanism only needs two positions, a simpler actuator with hard stops may beat a motor with a feedback loop. Plan a manual fallback for anything automated, in case a sensor fails.",
        "Controls Engineering in FRC's rule of thumb: prefer a neat mechanical answer to a big software one, and be wary of designs that only work when a loop is perfect."],
      links: ["cefrc"] },
    configuration_space: { title: "Safe moves for arm and elevator", trainer: "config_space", short: "Map every arm angle and elevator height; mark the poses that collide; then move through waypoints that stay in the safe region.",
      figure: { src: "img/lesson/configuration_space.svg", still: true, alt: "A rectangle of allowed poses, arm angle across and elevator height up, with a forbidden notch at the bottom middle where the arm would hit the chassis. A straight dashed line from the start to the goal cuts through the notch; a solid path rises, crosses above the notch, and comes down to the goal.", caption: "Every point is one pose. Go around the forbidden notch through waypoints." },
      body: ["Draw a map with the arm's angle across and the elevator's height up: every point is one pose of the robot. Some regions are forbidden, past the limits, or where the arm would hit the chassis unless the elevator is high enough.",
        "Moving straight from one pose to another can cut through a forbidden region even when both ends are safe. The fix is waypoints: raise the elevator, swing the arm, then lower. Moving the joints together along a diagonal is fastest, but tracking error can clip a corner; one safe segment at a time is slower but robust.",
        "The same map makes a good unit test: check that every move your state machine can make stays in the safe region."],
      links: ["cefrc"] },
    plant_inversion: { title: "Feedforward from the model (going deeper)", short: "kS, kV, kA and kG are one case of a general idea: ask the model which voltage turns this step's setpoint into the next one, and send exactly that.",
      figure: { src: "img/lesson/plant_inversion.svg", alt: "Three small graphs in a row joined by arrows. The planned speed, a trapezoid, goes into a box labeled the model run backwards, which gives the volts: kS plus kV times speed plus kA times acceleration, a trapezoid with steps at its corners. The volts go into the mechanism, and its speed comes out matching the plan, because the two boxes cancel.", caption: "Run the model backwards to get the volts; the mechanism runs them forwards." },
      body: ["kS, kV, kA and kG are a special case of a general idea. Ask the model which voltage turns this step's setpoint into the next step's, and send exactly that. When the setpoint isn't changing, the answer is just the voltage that holds it there.",
        "Two cautions: never use it on a mechanism that is unstable by itself (stabilize it with feedback first), and a model that is a little off makes the feedforward a little off. Feedback cleans up the rest."],
      links: ["cefrc", "combine"] },
    state_space: { title: "State: the numbers that describe a mechanism (going deeper)", short: "A mechanism's state is the shortest list of numbers that predicts its future. State-space form writes the physics as two tables, A and B.",
      figure: { src: "img/lesson/state_space.svg", alt: "An elevator carriage moves up and back. Beside it a two-row state holds position and speed. Arrows light up in turn: volts push the speed (table B), speed changes the position, and speed slows itself through back-EMF and friction (table A). The rule at the bottom: how fast the state changes equals A times the state plus B times the volts.", caption: "An elevator's state is its position and speed; two tables, A and B, say how they change." },
      body: ["A mechanism's <b>state</b> is the shortest list of numbers that, with the inputs, predicts its future: an elevator's is its position and speed, a flywheel's just its speed.",
        "State-space form writes the physics as: how fast each state changes = a table A times the state + a table B times the volts. LQR, Kalman filters and plant inversion all work on those two tables. Controls Engineering in FRC builds them for a flywheel, an elevator and an arm from motor constants, which is how Sloth Tune goes from kV and kA to gains."],
      links: ["cefrc", "statespace"] },
    latency_compensation: { title: "Predicting past a delay (going deeper)", short: "If you know how stale a reading is, use the model to predict where the mechanism is now. It helps position loops; for fast speed loops with long delays it backfires.",
      figure: { src: "img/lesson/latency_compensation.svg", alt: "A mechanism's position is drawn over time up to now. The reading the loop has is a dot some way behind now, where it was when it was measured. A dashed prediction arrow from that dot, worked out with the model and the volts sent since, lands on where the mechanism really is now.", caption: "The reading is old; the model predicts where it is now." },
      body: ["If you know how stale a reading is, use the model to predict where the mechanism is now and control that. Controls Engineering in FRC derives it exactly.",
        "It works well for position loops: an elevator with 50 ms of lag recovers nicely. For fast speed loops with long delays it backfires: the compensated gain shrinks until the loop barely corrects anything. Measure the delay (filters count), remove what you can, then compensate for the rest. Try it with the delay trainer in How much delay a loop can take."],
      links: ["cefrc"] },
    disturbance_estimate: { title: "Estimating the unknown push (going deeper)", short: "Instead of an integrator, estimate the missing voltage as one more state and subtract it. It reacts to a ball dragging a flywheel without winding up.",
      figure: { src: "img/lesson/disturbance_estimate.svg", alt: "Top: a flywheel's speed. The model expects it to hold steady, but a ball hits and the measured speed dips. The gap between them is shaded. Bottom: the estimated extra push rises to match the ball's drag, the controller adds those volts, and the measured speed climbs back to the model's.", caption: "Model vs measured: the gap becomes an estimated push, and the loop cancels it." },
      body: ["Instead of an integrator that adds up error, Controls Engineering in FRC prefers to estimate the voltage that is missing. The model is compared with what really happened, and the difference becomes one extra state for the estimator; the controller subtracts that estimated push.",
        "It reacts to things like a ball dragging a flywheel, but it doesn't wind up or fight the planned motion the way kI does. For something fully predictable, like gravity, a plain kG is still simpler and just as good."],
      links: ["cefrc"] },
    discretization: { title: "Turning physics into loop steps (going deeper)", short: "Physics changes smoothly; computers take steps. The simplest step can blow up a simulation; RK4 or the exact conversion never does.",
      figure: { src: "img/lesson/discretization.svg", alt: "A smooth curve rises to a target. Exact steps land right on it. Short simple steps (forward Euler) follow it closely. Long simple steps overshoot to the other side of the target, further each time: the simulation explodes.", caption: "With a step too long for a fast mechanism, the simple step swings wider every time." },
      body: ["Physics describes smooth change; computers take steps. The simplest step, forward Euler, adds rate x dt. With a fast mechanism and a long step it can overshoot so badly the simulation explodes: Controls Engineering in FRC's elevator does at a 0.1 s step.",
        "Better are RK4, or for linear models the exact zero-order-hold conversion, which never goes unstable. Gains worked out for a digital loop also differ from smooth-time ones, approaching them as the step shrinks. Compare the methods in the loop-rate trainer in Why a slow loop is a late loop."],
      links: ["cefrc"] },
    noise_basics: { title: "Noise, average and spread", short: "Every reading is the truth plus a little random error. Average many and you land near the truth; the spread (standard deviation) says how much to trust one.",
      figure: { src: "img/lesson/noise_basics.svg", still: true, alt: "A bell curve centered on the true value, with the band within one standard deviation shaded; below it, a strip of jittery reading dots clusters around the middle.", caption: "Readings scatter around the truth; about two in three land within one standard deviation." },
      body: ["Every sensor reading is the true value plus a little random error, the <b>noise</b>. Average many readings and the average (the mean) lands close to the truth. The spread around it is the <b>variance</b>, and its square root is the <b>standard deviation</b>.",
        "Most sensor noise follows the bell-shaped normal curve, because many small independent errors add up that way: about two readings in three land within one standard deviation of the mean.",
        "Knowing a sensor's spread is what lets an estimator decide how much to trust it. Estimators need the noise to average out to zero: noise that leans one way is a <b>bias</b> (a camera mounted a little crooked), and no filter removes it. Calibrate it out."],
      links: ["cefrc"] },
    kalman_filter: { title: "Blending guesses: the Kalman filter", short: "Keep a best guess and how unsure it is. Each loop: predict with the physics (less sure), then correct toward a measurement by how much each side is trusted (more sure).",
      figure: { src: "img/lesson/kalman_filter.svg", alt: "Along a line of positions, the filter's guess is a bell curve. Predicting with the physics moves it and makes it wider. A measurement arrives as a second, narrower bell nearby. The blend is a third bell, narrower than both, sitting between them and closer to the more certain one.", caption: "The guess spreads as it is predicted; a reading pulls it in; the blend is surer than either." },
      trainer: "kalman_walls", body: ["A Kalman filter keeps a best guess and a measure of how unsure it is, and repeats two steps every loop. <b>Predict:</b> move the guess forward with the physics model; being unsure grows, because the model is never perfect. <b>Correct:</b> when a measurement arrives, pull the guess toward it by an amount set by how unsure each side is; being unsure shrinks again.",
        "A very noisy sensor barely moves the guess; a precise one pulls it most of the way. Two settings control it: Q, how much you distrust the model, and R, how much you distrust the sensor. In Controls Engineering in FRC's example of a robot between two walls, the blended estimate ends up several times more precise than any one noisy reading. Try it below."],
      links: ["cefrc", "ssobs"] },
    pose_fusion: { title: "Odometry plus cameras", short: "Odometry is smooth but drifts; a tag sighting doesn't drift but is noisy and late. A pose estimator blends them, trusting each by its standard deviations.",
      figure: { src: "img/lesson/pose_fusion.svg", still: true, alt: "A true path across the field; a dashed odometry path drifting away from it; tag sightings as dots near the true path, with short arrows pulling a solid estimate line back onto it.", caption: "Odometry drifts; each tag sighting pulls the estimate back toward the truth." },
      body: ["Odometry is smooth and fast, but it drifts as the wheels slip. A camera that sees an AprilTag knows where the robot is with no drift, but each sighting is noisy and arrives late.",
        "A pose estimator blends them: odometry carries the estimate every loop, and each believable tag sighting pulls it back toward the truth. How hard each pulls depends on the trust numbers you give it (standard deviations): far, blurry or single-tag sightings get less. When no tag is in view, it just skips the camera that loop.",
        "The math is a Kalman filter made for curved motion (Controls Engineering in FRC uses the extended and unscented kinds). WPILib's pose estimators do it for you; your job is honest standard deviations and a well-measured camera mount."],
      links: ["cefrc", "poseest"] },
    swerve_kinematics: { title: "From robot motion to four wheels", short: "Each module's velocity is the robot's velocity plus the spin's push at that corner. Back the other way, the robot's motion is the best fit to all four wheels.",
      figure: { src: "img/lesson/swerve_kinematics.svg", still: true, alt: "A top-down square chassis with four modules. At each corner a blue arrow shows the robot's velocity forward, an orange arrow shows the spin's push at right angles to the line from the center, and a green arrow joins them tip to tail into that wheel's speed and direction.", caption: "Each wheel: the robot's velocity plus the spin's push at that corner." },
      body: ["To drive in a direction while spinning, each module needs its own speed and angle. Its velocity is the robot's velocity plus a sideways push from the spin: that push points at right angles to the line from the robot's center to the module, and grows with the distance.",
        "Add the two arrows: the result's length is the wheel speed and its direction the module angle. Going the other way (four wheel readings to the robot's motion) has more equations than unknowns, so the code takes the best fit and the wheels effectively vote.",
        "The center of rotation doesn't have to be the middle of the robot: moving it is how a robot spins around a corner."],
      links: ["cefrc", "swkin"] },
    pose_exponential: { title: "Odometry on arcs", short: "In one loop a turning robot moves along a little arc. The pose exponential is the exact formula for where that arc ends, and it doesn't cut corners.",
      figure: { src: "img/lesson/pose_exponential.svg", alt: "A robot drives around an arc, top-down. Every loop the odometry updates. Going straight and then turning, each step leaves along the old heading, so its dots drift outside the arc. The arc formula, the pose exponential, puts every dot right on the arc.", caption: "A turning robot moves on an arc; straight-then-turn steps drift off it." },
      trainer: "odometry_arcs", body: ["In one 20 ms loop, a robot that is turning moves along a little arc, not a straight line. The simple update pretends it went straight and then turned, which cuts every corner slightly.",
        "The <b>pose exponential</b> is the exact formula for where an arc of a given length and turn ends up, and WPILib uses it inside its odometry. On an S-shaped path, the straight-line method's error grows on each bend while the arc method stays near zero. Shorter loops shrink the straight-line error too, but wheel slip usually matters more than either: try the slip slider below."],
      links: ["cefrc", "swodom"] },
    holonomic_follower: { title: "Following a path with swerve", short: "A swerve robot moves in x, y and rotation independently, so following a path is three simple loops on top of the path's own speeds.",
      figure: { src: "img/lesson/holonomic_follower.svg", still: true, alt: "Block diagram: the path's planned speed feeds a sum; the x error, the y error and the heading error each go through a kP box into the same sum; the sum becomes chassis speeds that go to the swerve modules.", caption: "The path's speed, plus three simple corrections: x, y and heading." },
      body: ["A swerve robot can move in x, y and rotation independently, so following a path is three simple loops. Take the path's planned speed as a feedforward, then add a proportional correction for the x error, one for the y error and one for the heading error, all measured on the field.",
        "Those corrected speeds go through the swerve math to the modules, where each wheel's own speed loop tracks them. Turning field directions into robot directions is a rotation in code you never tune. That is why PathPlanner's holonomic controller is just a translation PID and a rotation PID."],
      links: ["cefrc", "pp_follow"] },
    aliasing: { title: "Fake wiggles from slow sampling", trainer: "aliasing", short: "A signal sampled fewer than twice per wiggle shows up as a slower, fake wiggle. A 20 ms log can't show anything above 25 Hz.",
      figure: { src: "img/lesson/aliasing.svg", alt: "Two panels side by side, drawn in step by one sweeping cursor. Left: the real wave wiggles 1.5 times a second, with a dot at each reading, taken twice a second. Right: only those same dots, and the slow dashed wave they seem to show, 0.5 wiggles a second.", caption: "The same dots tell two stories: read a wiggle at least twice per wiggle to see it." },
      body: ["A signal must be sampled at least twice per wiggle to be seen correctly; half the sample rate is the <b>Nyquist limit</b>. Anything faster folds down and shows up as a slower, fake wiggle.",
        "Controls Engineering in FRC's picture: a 1.5 Hz wave sampled twice a second looks exactly like a 0.5 Hz one. On a robot, a log written every 20 ms can't show vibrations above 25 Hz, and a 40 Hz buzz would masquerade as 10 Hz. To see fast behavior, log on the device at a high rate, or smooth the signal before sampling it."],
      links: ["cefrc", "aliaswiki"] },
    trajectory_optimization: { title: "Fastest legal path (Choreo's idea) (going deeper)", short: "An optimizer searches every path and speed plan for the best one that obeys the robot's physics and limits. Choreo does this for drivetrains.",
      figure: { src: "img/lesson/trajectory_optimization.svg", alt: "Three stacked graphs drawn in together over time. Acceleration: full on, then zero, then full reverse. Speed: a ramp up to the speed cap, flat, then a ramp down. Position: an S-shaped rise that arrives at the goal. A cursor sweeps across all three.", caption: "Fastest to the goal with speed and acceleration capped: a trapezoid." },
      body: ["A trajectory optimizer searches over every possible path and speed plan for the best one by some score, usually the fastest, while obeying the robot's physics, motor limits and keep-out zones. Choreo does this for drivetrains using the robot's mass, inertia and motors, so its paths are drivable on the first try.",
        "The price is time: solving takes too long to redo mid-match, unlike PathPlanner's quicker method. Even a one-dimensional version shows the idea: get to a point as fast as possible with speed and acceleration capped, and the answer is a trapezoid profile."],
      links: ["cefrc", "choreo"] },
    mpc: { title: "Model predictive control (going deeper)", trainer: "flywheel_mpc", short: "Plan the best moves for the next second or two, apply only the first, then plan again. Because it plans, it can respect limits plain feedback ignores.",
      figure: { src: "img/lesson/mpc.svg", still: true, alt: "A time axis with a shaded planning window starting at now; a fan of planned moves inside the window, of which only the first short segment is drawn solid; the window slides forward each loop.", caption: "Plan the next second or two, use only the first step, then plan again." },
      body: ["Model predictive control (MPC) re-plans every loop: it plans the best moves for the next second or two, applies only the first, then plans again with fresh measurements. Because it plans, it can respect limits (12 V, keep-out circles) that plain feedback ignores.",
        "Making it fast enough takes a longer planning step than the control step, a loose tolerance, a warm start from last loop's plan and a time limit. For a simple flywheel Controls Engineering in FRC shows MPC behaves just like LQR plus feedforward; its advantage is limits and obstacles."],
      links: ["cefrc"] },
    poles: { title: "Poles: the loop's personality (going deeper)", short: "A few numbers, the poles, sum up how a loop behaves: how fast it settles, whether it rings, whether it runs away.",
      figure: { src: "img/lesson/poles.svg", still: true, alt: "The unit circle with three sample poles: one inside on the real axis with a smooth step response, a complex pair inside with a ringing response, and one outside the circle with a growing response.", caption: "Where a digital loop's poles sit says how it behaves." },
      body: ["Every loop's behavior is summed up by a few numbers called <b>poles</b>. In a digital loop, poles closer to the middle of the unit circle settle faster; a pair with a sideways part means oscillation; outside the circle means it runs away.",
        "Pole placement picks them directly; LQR picks them for you from your error and effort limits. Pushing poles too far makes the voltage spike: Controls Engineering in FRC's motor example shows the effort jumping as one pole moves toward the center."],
      links: ["cefrc"] },
    nonholonomic_followers: { title: "Why swerve doesn't need Ramsete (going deeper)", short: "A tank drive can't slide sideways, so it needs special followers like Ramsete. A swerve can, so three plain loops do better.",
      figure: { src: "img/lesson/nonholonomic_followers.svg", alt: "Two panels, top-down. Left: a tank-drive robot below its path line can't move sideways, so it turns toward the path, drives back onto it in a curve, and straightens out. Right: a swerve robot the same distance off simply slides straight sideways onto the path.", caption: "Off the path sideways: a tank drive must turn to fix it, a swerve just slides." },
      body: ["A tank-style drive can't slide sideways, so it needs special path followers: Ramsete, or Controls Engineering in FRC's time-varying (LTV) controllers. They steer the error away by turning; their gains change with speed, and at a standstill they can't fix a sideways error at all.",
        "A swerve can simply move sideways, so the book's advice is the opposite: independent controllers per direction (see Following a path with swerve). A nonholonomic follower on a swerve would only do worse."],
      links: ["cefrc"] },
    kalman_smoother: { title: "Cleaning logs after the match (going deeper)", short: "A filter only knows the past; after the match you know the future too. A smoother sweeps back through the log to improve every earlier guess.",
      figure: { src: "img/lesson/kalman_smoother.svg", alt: "Noisy readings from a match log are dots. The filter's line is drawn left to right, jittery and a little behind. Then a backward sweep runs right to left, leaving a smooth line that follows the truth more closely, because it can use the readings that came later.", caption: "The filter runs forward through the log; the smoother sweeps back and smooths it." },
      body: ["A filter only knows the past. After the match you know the future too. A <b>smoother</b> runs the filter forward, then sweeps backward through the log, using later readings to improve earlier guesses.",
        "The result is smoother and more certain than anything the robot could know live: a good tool for analyzing logs (how fast did the robot really go?), but not for control. The Kalman trainer in Blending guesses has a smoother switch."],
      links: ["cefrc"] },
    bode_sysid: { title: "Sine-wave system ID (Bode) (going deeper)", short: "Wiggle a mechanism with sine waves of rising speed, record how big its answer is at each, and draw it: a Bode plot. Models and LQR usually do better in FRC.",
      figure: { src: "img/lesson/bode_sysid.svg", alt: "Top: three pairs of sine waves, slow, medium and fast. In each the input wiggle is the same size; the mechanism's answer gets smaller and later as the wiggle speeds up. Bottom: each pair adds a point to a graph of answer size against wiggle speed, and a curve through the points stays flat, then falls.", caption: "Wiggle it faster and faster; its answer shrinks. Plot the size: a Bode plot." },
      body: ["Another way to learn a mechanism is to wiggle it with sine waves of rising speed, record how big its answer is at each speed, and draw the result: a <b>Bode plot</b>. Classical control designs from that plot.",
        "Controls Engineering in FRC uses models and LQR instead, because FRC mechanisms are well described by kS, kV and kA. It keeps the classical words (poles, margins) because they explain what the modern tools do."],
      links: ["cefrc"] },
    kI: { title: "kI - the grudge", trainer: "ki_ff", short: "Push = kI x error added up over time. It keeps growing while any error remains. Powerful, risky, and usually not needed.",
      figure: { src: "img/lesson/kI.svg", alt: "A close-up of a mechanism stuck just short of its target: the small error is added up over time, and the I push keeps climbing until it closes the last degree, then holds steady.", caption: "A small error that never goes away eventually gets a big push." },
      body: [
        "I adds up the error over time, so a small error that never goes away eventually gets a big push. That can close the last degree on carpet.",
        "WPILib's advice: integral gain is generally not recommended for FRC, and steady error usually means the feedforward is wrong. If you use it, keep it tiny and use an IZone.",
        "The danger is <b>integral windup</b>: during a big move the sum grows huge and makes it overshoot.",
        "An integrator is the last tool to reach for, not the first. Controls Engineering in FRC advises skipping it in FRC unless there is a strong reason: a motion profile, a measured feedforward and a plain kP remove most leftover error more predictably. If a mechanism always stops a little short in the same direction, the feedforward is usually missing something (friction kS, gravity kG, or a wrong kV): fix that first, and keep kI for pushes nobody can predict."], links: ["pid", "issues", "cefrc"] },
    integral_windup: { title: "Integral windup", short: "During a big move the I term piles up error it doesn't need, then overshoots while it 'unwinds'.",
      figure: { src: "img/lesson/integral_windup.svg", alt: "After a big jump in the target the measured position climbs toward it while the I term climbs far above full output; it reaches the target, is carried past, and comes back as the I term unwinds.", caption: "I piles up during the big move, then carries it past the target." },
      body: ["After a big setpoint change the error is large for a while, and I keeps adding it up - more than any useful output. When the target is reached, all that stored push carries it past.",
        "WPILib's fixes: reduce kI (ideally to zero), limit the integrator, or use an IZone so I only acts close to the target.",
        "The book's own PI example caps the stored sum so it never holds more than full voltage's worth (12 V divided by kI). With a tiny kI the flywheel creeps up on its target; with one twenty times larger it gets there fast and overshoots. Done right, P does most of the work and I only a small part."], links: ["issues", "cefrc"] },
    iZone: { title: "IZone", short: "I only works when the error is smaller than this. Far from the target, the integrator is cleared, so it can't wind up.",
      figure: { src: "img/lesson/iZone.svg", alt: "A position closing on its target with a band 3 degrees either side: outside the band the I term stays cleared at zero; inside it, I adds up the error and closes the last bit.", caption: "With an IZone of 3°, I only adds up error within 3° of the target." },
      body: ["A guard for kI. With an IZone of 3°, the integrator only adds up error within 3° of the target; anything bigger resets it to zero. That keeps I for the last little bit, where friction stops P."], links: ["issues", "pidc"] },
    rev_units: { title: "REV's units", short: "A SPARK's output is a fraction of a set voltage (12 V with compensation on, else the battery's); its kD and kI act per 1 ms step. That's why REV gains look different from WPILib's.",
      figure: { src: "img/lesson/rev_units.svg", alt: "A battery partly filled to show the duty cycle, then a one-second timeline zoomed into 1 ms steps with a highlight stepping across them while the I sum grows once per step, and the conversions to WPILib's per-second gains.", caption: "REV counts in fractions of full output (12 V with compensation) and per 1 ms step: kD is 1000× WPILib's, kI 1/1000." },
      body: ["kP: duty cycle per unit of error (degrees for steering, m/s for drive: the code's units). Multiply by the compensation voltage to get volts (12 V on our swerve: YAGSL turns it on), or by the battery's volts if compensation is off.",
        "kD: duty per unit of error change over one 1 ms step - so a REV kD equals 1000 times WPILib's per-second kD. kI: duty per unit of error, added once per 1 ms step - 1/1000 of WPILib's per-second kI.",
        "The tool converts everything to volts on its graphs so the terms can be compared."], links: ["pidc"] },

    step_response: { title: "A step response", trainer: "response_types", short: "Jump the setpoint and watch: delay, speed, overshoot, settling and what's left over tell you almost everything about a loop.",
      figure: { src: "img/lesson/step_response.svg", alt: "Animated graph of a step response: the measured line follows a jump in the setpoint, and dead time, rise time, overshoot, settling and the error left over are marked in turn.", caption: "One step shows delay, speed, overshoot, settling and what's left over." },
      body: ["Each number has a usual cause:",
        "<b>Dead time</b> - communication and friction, not gains. <b>Rise time</b> - mostly kP and how hard the motor can push. <b>Overshoot</b> - too much kP for the damping. <b>Settling</b> - overshoot plus ringing. <b>Left over</b> - friction beating a small P, or a wrong feedforward.",
        "Hover the shaded areas on the graph: each is one of these, measured on your robot.",
        "There are three shapes of step response. Underdamped swings past the target and rings before settling; overdamped creeps up without ever passing it; critically damped is the quickest rise that never passes it. In Controls Engineering in FRC's example, a gain of 3 is overdamped, about 6.3 is critical, and 120 rings hard: try it below."], links: ["turret", "cefrc"] },
    dead_time: { title: "Dead time", short: "The gap between the command and the first movement. Gains can't remove it, and it limits how aggressive any gain can be.",
      figure: { src: "img/lesson/dead_time.svg", alt: "Animated graph: the setpoint jumps but the measured line stays flat through a shaded dead-time stretch, while three steps light up in turn, then it starts to move.", caption: "Dead time: the gap between the command and the first movement." },
      body: ["The setpoint has to reach the controller, current has to build in the windings, and friction has to let go. Until then nothing moves.",
        "A loop with more delay must be gentler, or it reacts to old news and oscillates. That is why the tool measures it first.",
        "A digital controller works in turns: it computes a voltage, then holds it until its next turn (a zero-order hold). On average that makes every command half a turn late. A SPARK taking a turn every 1 ms loses about 0.5 ms; robot code at 20 ms loses about 10 ms before anything else is counted. Delay steals the loop's safety margin, and the faster the mechanism, the more each millisecond costs: one big reason the fast loops belong on the SPARK.",
        "Gains can't remove a delay; Controls Engineering in FRC shows that \"seeing through\" it with a model shrinks the gains of a fast loop until it barely corrects anything. Shorten the delay at its source first (a shorter speed filter on a SPARK)."], links: ["issues", "cefrc"] },
    rise_time: { title: "Rise time", short: "Time from 10% to 90% of the way to the target. Quicker = more kP, or the motor is giving all it has.",
      figure: { src: "img/lesson/rise_time.svg", alt: "Animated graph: the measured line rises toward the target, and the shaded stretch between crossing 10% and 90% of the way is marked as the rise time.", caption: "Rise time counts only the stretch from 10% to 90% of the way." },
      body: ["Measured between 10% and 90% so the delay and the slow finish don't hide the speed of the move. If the motor is saturated during the rise, more kP won't make it faster - only more voltage, current or less load can.",
        "Books define rise time differently. Ours, the usual industrial one, is 10% to 90% of the way; Controls Engineering in FRC uses the time until it first reaches the target. Both are fine: compare like with like. A rise that is a straight line means the motor was flat out (saturated), and no gain makes that faster."],
      links: ["cefrc"] },
    overshoot: { title: "Overshoot", short: "How far it goes past the target, as a percent of the step. Steering overshoot sends the robot sideways for a moment.",
      figure: { src: "img/lesson/overshoot.svg", alt: "Animated graph: the measured line rises past the target before coming back, with the part above the target shaded and bracketed as the overshoot next to the full step.", caption: "Overshoot: how far past the target, as a percent of the step." },
      body: ["The spring (kP) stored too much energy for the damper (kD) to absorb. Add kD, lower kP, or, on drive, measure the feedforward so P can be gentler."] },
    settling_time: { title: "Settling time", short: "How long until it stays inside the band (shaded) around the target. Ringing and slow finishes both make it long.",
      figure: { src: "img/lesson/settling_time.svg", alt: "Animated graph: the measured line rings in and out of a shaded band around the target until it stays inside, and the time until then is bracketed as the settling time.", caption: "Settling time: until it stays inside the band around the target." },
      body: ["The band is 2% of the step, or a fixed small amount for tiny steps. 'Never settles' means it either keeps swinging or stops outside the band."] },
    steady_state_error: { title: "Steady-state error", short: "What's left when it stops moving. On carpet: a small P near the target can't beat the wheel's grip.",
      figure: { src: "img/lesson/steady_state_error.svg", alt: "Animated graph: the measured line stops short of the target as a bar for P's push shrinks below what friction needs, leaving a shaded gap labeled left over.", caption: "Near the target P is small; if friction needs more, it stops short." },
      body: ["Near the target P is small, because the error is small. If friction needs more than P provides, the motion stops short and stays there.",
        "Fixes, in order: measure or fix the feedforward (kS, kV, kG) first; then a little more kP (on a speed loop more kP only shrinks the gap, it never closes it); last, a tiny kI with an IZone. That is the order Controls Engineering in FRC teaches. Each degree of steering error is about 2 in of drift per 10 ft."], links: ["issues"] },
    oscillation: { title: "Oscillation", short: "Swinging back and forth past the target. Too much spring for the damping and the delay.",
      figure: { src: "img/lesson/oscillation.svg", alt: "Animated graph: the measured line keeps swinging over and under the target, with each swing shaded as it is drawn.", caption: "Oscillation: each correction overshoots the other way." },
      body: ["Each correction is so strong, or so late, that it overshoots the other way. Lower kP, add kD, or reduce delay (for a speed loop, a shorter speed filter: our Vortex drive's is already about 6 ms; a position loop on the SPARK doesn't read the speed filter). A fast buzz rather than a slow swing is usually sensor coarseness times a high gain."] },

    saturation: { title: "Saturation", short: "Asking for more than the motor can give. While flat out, the gains don't matter - the loop behaves as if they were smaller.",
      figure: { src: "img/lesson/saturation.svg", alt: "Animated graph: the asked output leaps above the 12 V battery line while what the motor gave stays pinned flat at 12 V, even when more kP asks for more.", caption: "Flat out, the motor gives all it can: more kP changes nothing." },
      body: ["The battery has about 12 V, and the current limit caps the current. When P+D+FF asks for more, the motor gives all it can and no more.",
        "WPILib: a saturated mechanism behaves as if the control gains were smaller. So raising kP during a saturated stretch changes nothing. To be faster there, change the hardware - gearing, current limit, a bigger motor - or ask for less.",
        "You can spot it on a graph: while the motor is flat out, the volts trace is a flat line at the battery, and the speed climbs along the motor's own full-power curve (a position climbs at a steady slope once it is at top speed). That slope is the mechanism's limit, not a gain's choice. While saturated the controller acts as if its gain were smaller, because what it asks for is clipped, so more kP changes nothing there."],
      see: "Red shading on 'What the controller did': the asked line is above the battery line.", links: ["issues", "cefrc"] },
    current_limit: { title: "Current limit", short: "The most current the SPARK lets the motor draw. It protects the motor and the wheels' grip, and caps acceleration.",
      figure: { src: "img/lesson/current_limit.svg", alt: "As a NEO V1.1 speeds up from a stop, its current is held flat at the 60 A limit while the SPARK turns the voltage down, instead of starting far higher; a bar chart lists the team limits: NEO 550 20 A, NEO V1.1 60 A, NEO 2.0 and Vortex 80 A.", caption: "The SPARK holds current at the limit by turning the voltage down." },
      body: ["Current makes torque, torque makes acceleration - and heat. The smart current limit holds current to a set value by turning the voltage down. The team policy: NEO 550 20 A, NEO V1.1 60 A, NEO 2.0 and Vortex 80 A.",
        "On a drive motor, a limit above what the carpet can hold just spins the wheel.",
        "There are two ways to limit current. A reactive limit measures the current and turns the voltage down once it is over; a predictive one estimates the current from the speed and the planned voltage and trims the voltage before it gets there. A reactive limit always overshoots a little, for at least one loop. REV describes the SPARK's smart current limit as turning its output voltage down so the motor's phase current doesn't pass the limit, and lets the limit fall in a straight line from a stall value (at 0 rpm) to a free-speed value as the motor speeds up; REV doesn't say whether it measures or predicts. A second, higher limit, the secondary current limit, is a plain on/off one: past it, the SPARK switches its output off for a moment. Sloth Tune's predictions cap the volts at the limit x the motor's resistance, on top of its back-EMF."],
      links: ["revconfig", "cefrc"] },
    traction: { title: "Traction", short: "The most push the carpet can pass from a wheel to the robot: grip times the weight on that wheel. Past it, the wheel spins.",
      figure: { src: "img/lesson/traction.svg", alt: "Animated: as the push a wheel is asked for grows past grip times weight, the wheel breaks loose and spins while the push reaching the robot drops.", caption: "Past grip × weight, the wheel spins and pushes less." },
      body: ["A wheel pushes the robot through friction with the carpet. The most it can pass on is the grip (the coefficient of friction) times the weight pressing that wheel down. Push harder and the wheel breaks loose and spins.",
        "A spinning wheel pushes less, not more - sliding friction is lower than gripping friction. It also wears the tread, and the encoder counts distance the robot never traveled, so odometry drifts.",
        "Each corner carries a different share of the weight, so each slips at a different push. The lightest corner slips first."] },
    voltage_sag: { title: "Voltage sag", short: "The battery voltage drops while current flows. The SPARKs make up for it until there aren't enough volts left; then the robot is slower than asked.",
      figure: { src: "img/lesson/voltage_sag.svg", alt: "Animated graph: battery volts dip each time current flows, and when drawing hard they sag below the 10 V full stick needs, so the robot is slower than asked.", caption: "Under load the battery sags; below what is asked, nothing can push harder." },
      body: ["A tired battery or a robot drawing hard (all four drive motors accelerating) can sag below 10 V. Below 6.75 V SystemCore browns out and cuts the motors, and recovers at 7.5 V; a roboRIO 2 uses the same 6.75 V by default, and a roboRIO 1 is fixed at 6.8 V.",
        "YAGSL turns on the SPARKs' voltage compensation at 12 V: a duty of 0.5 means 6 V on a full battery or a tired one, so the same gains do the same thing. That holds until the battery sags below what is asked - full stick needs about 10 V at these motors - and then nothing can push harder. Tests refuse to start on a low battery because every number would change."],
      links: ["issues", "combine", "frcbatt"] },
    deadband: { title: "Deadband", short: "Stick readings this close to center count as zero, so a stick that doesn't quite center can't drive the robot by itself.",
      figure: { src: "img/lesson/deadband.svg", alt: "A graph of robot speed against stick reading, flat at zero inside a band from -0.1 to 0.1 and climbing from zero outside it, with a stick knob that wiggles inside the band while the robot stays still, then pushes outside it to drive.", caption: "Inside the deadband the stick counts as zero; outside it, speed starts from zero." },
      body: ["Every stick rests a little off center, and worn ones more. The robot code ignores anything inside the deadband: Peashooter ignores 0.1, Black team 0.08.",
        "Too small and a drifting stick creeps the robot; too big and the stick has a wide dead spot, so the driver must push further before anything happens. Both robots use WPILib's applyDeadband, which rescales what is outside the deadband, so the speed starts from zero at its edge instead of jumping (a hand-written \"if under 0.1, make it 0\" would jump). The joystick check measures each controller and recommends the smallest safe deadband.",
        "Both robots apply it to the driving stick's distance from center: a round deadband. Applied to each axis on its own it makes a cross-shaped dead zone instead, and a gentle diagonal push can leave one axis at zero, so the robot snaps to straight lines near center. The turning stick has one axis, so it is deadbanded on its own."] },
    stick_drift: { title: "Stick drift", short: "A stick that reads a little pushed when nobody touches it. Wear and dirt make it worse over a season.",
      figure: { src: "img/lesson/stick_drift.svg", alt: "A thumbstick that nobody is touching settles off center, outside its deadband, after a hard flick, and a robot lined up on a target creeps sideways on its own and misses.", caption: "A stick that rests outside the deadband creeps the robot by itself." },
      body: ["Check every joystick at the start of an event and after it's dropped. If a stick rests outside the deadband, the robot creeps on its own - in a precise line-up, that's a miss.",
        "A stick can rest fine and still come back off center after a hard flick, which is why the check flicks each stick and watches where the spring leaves it.",
        "Xbox joysticks have no gyro, and the Driver Station doesn't read the gyro in a PlayStation joystick, so the drift that matters to the robot is the sticks'."] },
    button_bounce: { title: "Button bounce", short: "A worn button can make and break contact more than once in one press: the robot sees a double-tap.",
      figure: { src: "img/lesson/button_bounce.svg", alt: "One press of a finger on a worn button is read by the robot as two presses with a release shorter than 30 ms between them, so an intake toggle turns on and straight back off.", caption: "One press of a worn button can read as a double-tap; a toggle ends where it started." },
      body: ["A toggle - intake on, intake off - flips twice and ends where it started. The check counts each press and flags any press that comes back less than 30 ms after a release, faster than a person can press.",
        "The laptop sees the joystick every few milliseconds, so the shortest bounces can slip between readings; a joystick that bounces at all is worth replacing. What bounce is, and how code debounces it: see contact bounce."] },
    battery: { title: "The battery", short: "A \"12 V\" battery reads about 12.7 to 13 V charged and at rest, and less under load. How far it drops per amp - its sag, in milliohms - tells a healthy battery from a tired one.",
      figure: { src: "img/lesson/battery.svg", alt: "A battery drawn as a steady 12.7 V behind 20 milliohms (the battery plus its connector and leads) powers the motors; when they pull 150 A, current flows and a bar of the volts at its terminals drops from 12.7 V to 9.7 V, 3 V lost on the way, and a scale below grades sag as good up to 20 milliohms, practice up to 28, retire above.", caption: "20 mΩ × 150 A = 3 V lost on the way: 12.7 V at rest becomes 9.7 V." },
      body: ["The team's batteries are MK ES17-12s (REV sells them): 12 V nominal, 18 Ah when drained slowly over 20 hours but only about 6 Ah at 54 A, and about 12 mΩ inside when new (its datasheet). A match pulls 100 to 200 A in bursts.",
        "The voltage drops by resistance times current: 20 mΩ at 150 A is 3 V gone, so 12.7 V at rest becomes 9.7 V. The robot measures the battery together with everything between it and the PDH - the Anderson connector, the leads, the main breaker - so a healthy battery reads a few milliohms more here than on a battery tester.",
        "So each battery gets a number written on it, and after every swap the drive team picks that number: the Battery chip here, or the Battery drop-down on the Driver Station dashboard. Every test and match log then measures that battery, and over a season the tired ones show: good up to 20 mΩ, practice up to 28, retire above. A loose Anderson connector or breaker bolt looks exactly like a tired battery, so check those first.",
        "Charge: at rest (an hour off the charger, motors off) about 12.7 V or more is charged and 12.5 to 12.7 partly. Under 12.5 V, swap it and charge it: WPILib's line before a match, and the tool's everywhere."], links: ["frcbatt", "wpibatt"] },
    ramp_rate: { title: "Ramp rate", short: "Limits how quickly the output can change. In YAGSL it also slows every correction the closed loop makes.",
      figure: { src: "img/lesson/ramp_rate.svg", alt: "Animated graph: the asked output jumps to full and back, while the ramp-limited output slopes up over 0.25 s and back down, leaving shaded lag.", caption: "A 0.25 s ramp: 0 to full output takes a quarter second." },
      body: ["A ramp of 0.25 s means 0 to full output takes a quarter second. For drive it can smooth starts. For steering it adds lag to every correction, so many teams run 0 there.",
        "Our robots run 0.25 s on steering because lower made their steering jitter. That is the steadiest number found so far, not a rule: with other gains or modules a lower ramp may hold steady and line up faster. The tool flags a steering ramp above 0.25 s (more lag than anything found to help) and notes one below it (watch for jitter)."] },

    quantization: { title: "Quantization", short: "A sensor counts in steps. The steering NEO 550's built-in sensor has 42 counts per turn, so speeds and small moves look jumpy; the Vortex drive's reads 7168.",
      figure: { src: "img/lesson/quantization.svg", alt: "A dial with 42 count marks: the true angle turns smoothly while the sensor's reading jumps from mark to mark, drawing a staircase under the smooth curve, and the speed worked out from the counts jumps between zero and spikes.", caption: "42 counts a turn: the reading moves in steps, and speed from it jumps." },
      body: ["The steering NEO 550's hall sensors give 42 counts per motor turn; through MAXSwerve's 46.42:1 steering gears that is about 0.18° of module angle per count. Fine for position. For speed it is coarse, so the SPARK averages - which adds delay (see the speed filter).",
        "The drive is finer: a NEO Vortex on a SPARK Flex reads its built-in encoder at 7168 counts a turn (REV), so its speed steps are far smaller.",
        "A high kP times a jumpy measurement makes a buzz.",
        "A sensor read every T seconds can't see anything that changes faster than once every 2T (the Nyquist limit). Faster wiggles don't vanish: they show up as slower, fake ones (aliasing). A 40 Hz vibration logged every 20 ms looks like a 10 Hz wobble, one more reason the tool logs on the robot at 100 to 200 rows a second."],
      links: ["revvortex", "cefrc"] },
    velocity_filter: { title: "Speed filter", short: "The SPARK works out speed from encoder counts over a window of time and averages several windows. Smoother means later: about half the time it averages over.",
      figure: { src: "img/lesson/velocity_filter.svg", alt: "A speed ramps up; a shaded block of eight 32 ms windows slides along, and the SPARK's reading, the average inside the block, traces the same ramp about 128 ms later. A note below: our drive, a Vortex on a SPARK Flex, is set to 10 ms, depth 2, about 6 ms late.", caption: "A NEO's default, 8 windows of 32 ms, is about 128 ms late; our Vortex drive's setting is about 6 ms late." },
      body: ["Speed is counts per time, so the SPARK counts over a window (REVLib's <b>measurement period</b>, in ms) and averages several windows (its <b>average depth</b>). An average is late by about half the time it spans, and a loop that reads a late speed must push gently, or it reacts to old news.",
        "The two kinds work differently (REV doesn't document it; a 2026 Chief Delphi PSA measured it). A <b>quadrature</b> encoder - the Vortex's own, on a SPARK Flex - takes a fresh window every millisecond and averages depth of them, overlapping: about (period + depth - 1) / 2 ms late. The device default, 100 ms and depth 64, is about 82 ms late. A NEO's <b>hall sensors</b> on a SPARK MAX take windows end to end: about period x depth / 2. The default, 32 ms and depth 8, is 128 ms late.",
        "On our robots the drive is a NEO Vortex on a SPARK Flex, and YAGSL already sets its filter to 10 ms, depth 2: about 6 ms late. The steering NEO 550 on its SPARK MAX steers by position, so its speed filter doesn't hold the steering back.",
        "A flywheel loop then reacts to a speed from a tenth of a second ago, so it can only use a much weaker kP. The PSA's advice: about a 10 ms window (10 ms, depth 2 on a Flex: 6 ms late). A NEO counts only 42 times a turn, so one count in a 16 ms window is about 90 RPM: its reading jumps in 90 RPM steps, and a shorter window jumps more. The tool suggests 16 ms, depth 1 (8 ms late).",
        "A position loop on the SPARK never reads this speed, so the filter matters for flywheels and rollers, not arms and elevators. REVLib's own docs give different defaults, so the tool never trusts one: the measuring run reads each SPARK's settings and times its speed reading against its position (SysId calls this the measurement delay).",
        "Two rules from Controls Engineering in FRC give the lag of any speed reading. A speed worked out as (this position - last position) / T is late by half of T. Averaging the last N such readings, T apart, adds (N - 1) x T / 2 more. In general an average is as late as the average age of what it averages. The SPARK formulas above are those two rules: end-to-end windows give period x depth / 2, overlapping 1 ms windows (period + depth - 1) / 2."],
      links: ["filterpsa", "revvel", "yagslflex", "cefrc"] },
    hall_effect: { title: "The Hall effect", short: "A magnet pushes the moving charges in a chip sideways, making a small voltage. Motors use it to find their rotor; switches use it to see a magnet.",
      figure: { src: "img/sensor/hall-effect.svg", alt: "Current through a thin plate; a magnet comes near and pushes the moving charges to one side, and a meter across the plate reads a voltage", caption: "The closer the magnet, the bigger the sideways voltage." },
      body: ["Send a current through a thin plate and bring a magnet near: its field pushes the moving charges toward one edge, and a small voltage appears across the plate, growing with the field. That is the Hall effect.",
        "A Hall sensor either reports that voltage (how strong the field is) or switches on and off with it (a magnet is near, or not). Some switches answer one pole, some either pole, some latch until the other pole comes by.",
        "A NEO has three, set 120 electrical degrees apart, so its controller knows where the rotor is and when to switch the coils. They are also its built-in encoder: 42 counts a turn, counted from wherever it was at power-on.",
        "REV's Magnetic Limit Switch is one too: it sees either pole of its magnet about 0.4 in (10 mm) from its top, 0.2 in (5 mm) from its side. And a magnetic absolute encoder is a grid of them reading a spinning magnet."],
      links: ["wikihall", "revmaglimit"] },
    encoder_quadrature: { title: "How an encoder counts (quadrature)", short: "Two sensors read a striped disk a quarter stripe apart. Which one changes first says the direction; counting every change says how far.",
      figure: { src: "img/sensor/encoder-quadrature.svg", alt: "A striped disk turning past two sensors, A and B, a quarter cycle apart, and their two square waves; which leads says the direction", caption: "A leads B one way, B leads A the other." },
      body: ["An encoder counts turns, and parts of turns, of a shaft. The simplest is a striped disk and a light sensor that reads 1 on a dark stripe and 0 on a light one (a NEO uses magnets instead of light). Each change is an <b>edge</b>: 0 to 1 is rising, 1 to 0 falling.",
        "More stripes means finer steps, like more pixels on a screen: 12 stripes is 12 ticks a turn.",
        "One sensor can't tell direction: forward and backward show the same pattern. Two sensors, a quarter stripe apart, can: together they step through four states (quad is four), in one order going forward and the other going back.",
        "Counting every edge of both (4X) is finest: REV's Through Bore makes 2048 cycles a turn, 8192 counts. WPILib warns that counting every edge makes a speed reading jumpier.",
        "Speed is distance over time: time a set number of ticks, or count the ticks in a set time. A SPARK counts over a window and averages - see the speed filter. And an encoder like this only counts from where it started: it doesn't know where it is at power-on."],
      links: ["spencoders", "spencslides", "wpienc", "wpiencsw"], credit: "Adapted in part from Spectrum 3847's training curriculum: Encoders and SPARK MAX Controls (C2.4)." },
    encoder_magnetic: { title: "How a magnetic absolute encoder works", short: "A magnet magnetized across its face spins over a chip of Hall sensors that reads which way its field points: the angle, even right after power-on.",
      figure: { src: "img/sensor/encoder-magnetic.svg", alt: "A disc magnet, north on one half and south on the other, spinning over a sensor chip; the angle readout follows it, and a pulse's width grows with the angle", caption: "The chip reads the field's direction; the pulse width carries the angle." },
      body: ["A small disc magnet, magnetized across its diameter (north on one half, south on the other), sits on the end of the shaft, just above a chip with a grid of Hall sensors. As the shaft turns, the field over the chip turns with it, and the chip works out the angle from which way it points.",
        "It reads the angle itself, not a count of changes, so it knows where it is the moment it powers on: an <b>absolute</b> encoder. REV's Through Bore, CTRE's CANcoder (12-bit, 4096 counts a turn) and Thrifty's encoders all work this way. The team's Through Bore V2s (12-bit) read the field with an MA600, a magnetoresistive chip rather than Hall sensors, to the same end; the V1 used Hall sensors.",
        "Many send the angle as a <b>duty cycle</b>: a pulse every period, high for a share of it that says the angle (the Through Bore V1: about 976 Hz, 10-bit; V2: 1 kHz, 12-bit). WPILib's DutyCycleEncoder knows the angle at boot, and can tell when it is unplugged: the pulses stop. Into a SPARK's data port it is the absolute encoder input; a V2 needs REVLib's V2 setting (AbsoluteEncoderConfig.Presets.REV_ThroughBoreEncoderV2), because its pulse runs 3.9 to 998 µs of each 1,000 where a V1's runs 1 to 1024 of 1,025.",
        "The magnet must be centered and close. A CANcoder's light shows it: green when the field is right, orange when it is marginal, red when the magnet is too far or too strong.",
        "On most, the zero is wherever the magnet happened to sit when it was mounted; a Through Bore V2's is set at the factory to the notch on its case (and lost if it is taken apart). Either way the code needs an <b>offset</b> for the mechanism's own zero. Set it so the jump from 360 back to 0 falls outside the mechanism's travel."],
      links: ["revtbe", "ctrecancoder", "ctrecancoder6", "wpienc"] },
    motor_encoder: { title: "Motor encoder", short: "The sensor inside the steering motor. Quick and fine, but it only knows how far it turned since power-on.",
      figure: { src: "img/lesson/motor_encoder.svg", alt: "A steering motor with its encoder inside spins many times through a gearbox while the steering module turns only a quarter turn; a row of boxes counts each motor turn, while the module's turn fills only part of one box.", caption: "It counts the motor's turns, not the module's, from power-on." },
      body: ["On our robots it is the steering NEO 550's own hall sensor, read by its SPARK MAX. YAGSL's steering loop uses it by default and copies the absolute encoder's angle into it once, at boot. If the gear ratio is wrong or a pinion slips, it drifts from the truth and stays wrong until the next boot: encoder auto-sync, off by default in YAGSL and on our robots, re-aligns it while the robot is still once it is turned on."],
      links: ["yagslmodule"] },
    absolute_encoder: { title: "Absolute encoder", short: "The sensor on the module itself: knows the real angle at power-on, every time. It updates slower than the motor encoder, and a 10-bit one is coarser: about 0.35° a count against the steering NEO 550's 0.18° through MAXSwerve's steering gears (a 12-bit one, about 0.09°, is finer).",
      figure: { src: "img/lesson/absolute_encoder.svg", alt: "A steering module is turned by hand while the power is off; each time the power comes back on, the absolute encoder's dial points at the wheel's real angle at once.", caption: "Power on, and it already knows the angle." },
      body: ["On MAXSwerve it is the through-bore encoder on the steering axle. It is what offsets are measured against, and the truth the motor encoder is checked against."] },
    offset: { title: "Offset", short: "The absolute encoder reading when the wheel points straight ahead. One degree wrong is about 2 in of drift per 10 ft.",
      figure: { src: "img/lesson/offset.svg", alt: "With the wheel squared to a straight-edge, the encoder's raw reading points off at a random angle: that reading is the offset, and subtracting it swings the code's angle to zero; as the wheel steers both needles turn together. Below, to scale, a path one degree off drifts about 2 in over 10 ft.", caption: "Offset: the raw reading when the wheel points straight. Subtract it." },
      body: ["Each encoder is mounted at a random angle, so the code needs to know where 'straight' is for each module. Capture them with every wheel squared to a straight-edge, all bevel gears facing the same way. Copied or rounded offsets are the most common swerve fault."] },
    inversion: { title: "Inversion", short: "Whether positive means forward (or counter-clockwise) for a motor or sensor. One wrong sign and a module runs away or fights the others.",
      figure: { src: "img/lesson/inversion.svg", alt: "Two steering modules get the same positive output toward a target counter-clockwise: with the sign wrong the wheel turns clockwise and spins away; with the sign flipped it turns onto the target.", caption: "One wrong sign: positive output turns it the wrong way, and it runs away." },
      body: ["Every motor and encoder has a direction. The hand check turns things by hand, with the robot on and disabled and the motors coasting, and checks each sign agrees with the code."] },
    gear_ratio: { title: "Gear ratio", short: "Motor turns per wheel (or module) turn. If the code's number is wrong, every distance and speed is wrong by the same factor.",
      figure: { src: "img/lesson/gear_ratio.svg", alt: "A motor spins 5.5 times while the wheel turns once, with two counter bars filling together; below, a module built with a 14T pinion while the code says 5.50 reports a shorter distance than its 12T neighbor.", caption: "12T pinion: 5.50 motor turns for every wheel turn." },
      body: ["MAXSwerve drive is 3 x spur / pinion: 12T 5.50:1, 13T 5.08:1, 14T 4.71:1. A module built with a different pinion reports a different distance from its neighbors while driving straight - the tool watches for that."] },
    backlash: { title: "Backlash: the slack in the gears", short: "Gears, belts and keyed shafts need a little play to turn freely. Backlash is how far the output can rock while the motor holds still. A little is normal; slack that grows means something is working loose.",
      figure: { src: "img/lesson/backlash.svg", alt: "Two meshed gear teeth with a small gap between them; the motor-side tooth turns a little before it touches the output tooth. Below, a chart of slack measured each session stays near 0.45 degrees for three sessions, then climbs to 1.1 degrees, marked: a set screw backing out.", caption: "Steady slack is the build; slack that climbs is something coming loose." },
      body: ["Between a motor and what it moves are gear teeth, belt teeth, hex shafts in hex bores and set screws. Each needs a hair of clearance, so when the motor reverses it turns a little before the output follows. That gap, measured at the output, is the backlash.",
        "Sloth Tune measures it from tests the robot already runs. The steering: the absolute encoder sits on the module after the gears and the motor's encoder before them, so the gap between them flips by the slack whenever the wheel turns back. The drive: the floor test pushes each wheel gently one way and then the other against the carpet. A mechanism with its own sensor after the gears (a through-bore on an arm's pivot) shows its slack the same way in its system test; one read only through its motor's encoder can't show it.",
        "What matters most is the trend. A module that read 0.45° all season and now reads 1.1° has changed: usually a bolt or set screw backing out (one without blue thread-locker), a pulley or gear sliding on its shaft, a cracked hub, or worn teeth. Find it before it falls apart in a match: robot off, hold the output and rock it, and watch which part moves first.",
        "Backlash also hurts control: a loop closed on the output pushes the motor from one side of the slack to the other, so the output rocks (hunting). That is why the steering loop reads the motor's encoder and the absolute encoder only sets it at boot.",
        "Design for control: cut gearbox slack and choose motors and ratios that leave spare push to correct errors. No software fixes a seized gearbox or a thrown chain; a simple, reliable mechanism with simple code beats a clever loop on shaky hardware (see Build it to be controllable)."], links: ["revabs", "cefrc"] },
    encoder_sync: { title: "Encoder auto-sync", short: "Turned on, it re-aligns the steering motor's encoder to the absolute encoder whenever the robot is still. It is off by default in YAGSL and on our robots: the copy happens once, at boot.",
      figure: { src: "img/lesson/encoder_sync.svg", alt: "With auto-sync turned on, the motor encoder's needle drifts from the absolute encoder's while the module steers; when the module stops with a small gap inside the deadband it is left alone, and when the gap is past the deadband it snaps back, traced on a graph of the gap over time.", caption: "Turned on, it sets the motor encoder back to the absolute encoder when the robot is still." },
      body: ["At boot YAGSL copies the absolute encoder's angle into the steering motor's encoder once; after that the steering loop trusts the motor encoder alone. Auto-sync is off by default in YAGSL and on our robots, so a slip or a wrong ratio stays until the next boot.",
        "Turned on, YAGSL checks each time the robot has sat still for a few loops: if a module's two encoders differ by more than the deadband (3 degrees unless set), it copies the absolute angle in again. That fixes slow drift during a match, and the deadband stops it fighting tiny disagreements. Sloth Tune can turn it on, with its own deadband, through slothtune.json's encoderAutoSync."],
      links: ["yagslmodule"] },

    hand_check: { title: "The hand check", short: "With the robot on but disabled and the motors coasting, turn things by hand and check every sensor counts the way the code expects.",
      figure: { src: "img/lesson/hand_check.svg", alt: "With the robot on and disabled, motors coasting, a swerve module is turned by hand counter-clockwise, one way only, while two markers, the steering motor encoder and the absolute encoder, move together toward plus, and a green box says they agree 1.00 to 1.", caption: "Disabled and turned by hand: every sensor should count the way the code expects." },
      body: ["Every later test assumes it knows which way is positive. Turning a wheel or a module by hand, with the robot on but disabled and the motors coasting, tests each direction safely: the sensors are powered and report, but nothing can run away. Turn each one way only: rocked back and forth, the tool can't tell which way it counts and says AMBIGUOUS.",
        "It also compares the steering motor's encoder with the absolute encoder: they should agree 1.00 to 1. A different number means the gear ratio in the code is not the module's real one."] },
    motor_efficiency: { title: "Power in, power out, and heat", short: "Electrical power in (volts x amps) = mechanical power out (torque x speed) + the power lost as heat. Heat is the power that didn't become motion.",
      figure: { src: "img/lesson/motor_efficiency.svg", alt: "A blue power-in arrow (volts × amps) enters a NEO V1.1 at 12 V and splits into a green power-out arrow (torque × speed) that turns a wheel and a wavy red heat arrow rising from the windings, cycling from spinning free (1.8 A, about 22 W in, almost nothing out, wheel fastest) to its most power at half its free speed (about half out, the rest heat) to stalled (105 A, about 1,260 W in, nothing out, all of it heat, wheel still and windings glowing).", caption: "Whatever goes in comes out as work or heat; at its most power about half is heat, and stalled it all is." },
      body: ["A motor turns electrical power into mechanical power, never all of it. <b>Power in</b> is volts x amps. <b>Power out</b> is torque x speed: in watts, ft·lb x RPM ÷ 7.04 (or N·m x radians a second). What goes in and doesn't come out is lost, and nearly all of it becomes heat: <b>power in = power out + heat</b>.",
        "Most of the loss is the windings' resistance: current pushing through copper loses current squared x resistance. That is why heat grows with current squared - twice the current, four times the heat. The rest is bearing friction, magnetic losses in the iron and the controller's switching.",
        "<b>Efficiency</b> is power out ÷ power in. A motor is most efficient at a light load, spinning a little below its free speed. At its most power (half its free speed) only about half of what goes in comes out as work; the rest is heat. Stalled, it does no work at all, so everything going in is heat.",
        "A NEO V1.1 at 12 V: spinning free it draws about 1.8 A, so about 22 W in and almost nothing out. Stalled it draws 105 A: about 1,260 W in, nothing out, and all 1,260 W heating a motor the size of a soda can. That is why a stall cooks a motor in seconds, and why current limits matter.",
        "So a hot motor is not simply one that carried a lot of current: it is one that lost a lot of power for a long time - pushing hard at low speed, stalled against something, or geared too fast for its load.",
        "A motor's output power traces an upside-down parabola against speed: zero at stall, zero at free speed, greatest at half the free speed."],
      links: ["spmotors", "revneo", "cefrc"] },
    coast_mode: { title: "Coast mode", short: "Motors spin freely instead of braking, so you can turn wheels by hand. Used only while disabled, and always put back.",
      figure: { src: "img/lesson/coast_mode.svg", alt: "A wheel barely moves when pushed in brake mode, with the motor's windings shorted, then spins freely in coast mode with them open; a timeline shows brake, coast only for the capture while disabled, then brake put back.", caption: "Brake resists being turned; coast spins freely. Coast is only for the capture, while disabled." },
      body: ["In brake mode the controller shorts the motor's windings, which makes it resist being turned. For a hand check or an offset capture you need to turn things freely, so the tool sets coast for the capture and restores brake after - even if the capture is stopped early. Coast is never left on while enabled."] },
    bevel_gear: { title: "Bevel gear direction", short: "A MAXSwerve wheel looks straight two ways, 180° apart. Which way the bevel gear faces decides which is 'forward'.",
      figure: { src: "img/lesson/bevel_gear.svg", alt: "A robot seen from above with four modules: three have the bevel gear on the robot's left and green arrows driving forwards; the front-right one has it on the right and a red arrow driving backwards, until it is turned 180° to bevel gear left and captured again.", caption: "Capture every module with its bevel gear facing the robot's left." },
      body: ["Straight ahead and straight backwards look identical from above. The difference is the bevel gear's side. Capture every module with its bevel gear facing the robot's LEFT.",
        "If one module is captured the other way, its offset is 180° off: it drives backwards whenever the others drive forwards - the 'one wheel drives backwards' symptom in disguise."] },
    straight_edge: { title: "Why a straight-edge", short: "Eyes are good to 2-3°, which is 4-6 in of drift per 10 ft. A straight-edge across a pair of wheels gets well under a degree.",
      figure: { src: "img/lesson/straight_edge.svg", alt: "A robot seen from above: a straight-edge is held against the front pair of crooked wheels, which line up with it, and two orange measurements from the frame rail to the edge come out the same at both ends; then the same for the back pair.", caption: "Square the edge to the frame, then hold it against each pair: well under a degree." },
      body: ["One degree of offset error is about 2 in of sideways drift for every 10 ft the robot drives. A level or a piece of extrusion held against both wheels of the front pair, then the back pair, lines them up far better than eyes can.",
        "Square the edge to the frame first: measure from the frame rail to the edge at both ends and make the two the same. An edge that is skewed lines the two wheels up with each other, but not with the robot, and both get the same wrong offset."] },
    hold_still: { title: "Why hold still", short: "The capture averages a few seconds of readings and checks they agree. A wheel that moved gives a blurred average, so it asks again.",
      figure: { src: "img/lesson/hold_still.svg", alt: "Two charts fill in with encoder readings over a few seconds: held still, they only flicker, the spread is tiny and the offset is saved; bumped partway, they jump, the average is blurred, the spread is too big and the capture asks again.", caption: "A still wheel gives readings that agree; a bumped one gives a blurred average." },
      body: ["Averaging removes the encoder's last-bit flicker. Checking the spread catches a bumped wheel. Both make the offset the real position, not a moment's guess."] },
    redeploy: { title: "Why redeploy", short: "Offsets and gains live in JSON files the robot reads once, at startup. Changing the files does nothing until the code is deployed and restarted.",
      figure: { src: "img/lesson/redeploy.svg", alt: "The tool writes new values into the JSON files on the laptop, deploying copies the file to the roboRIO or SystemCore, and only when the robot code restarts and reads the file does it use the new values.", caption: "New files do nothing until they are deployed and the robot code restarts." },
      body: ["The tool writes the robot project's files on the laptop. Deploying copies them to the robot; the robot reads them when its code starts. That is also why 'Apply live' changes vanish at the next restart: only the files are permanent - and the commit makes them the team's."] },

    slip_current: { title: "Slip current", short: "The drive current at which a wheel breaks loose. The drive current limit belongs just below it - measured on your carpet, not guessed.",
      figure: { src: "img/lesson/slip_current.svg", alt: "A robot with its bumper against a wall pushes harder and harder: the drive current climbs while the wheel stays still, then the wheel breaks loose, its speed jumps and its current is cut; the highest current is marked as the breakaway current, with a green limit line at 90% of it.", caption: "Raise the push until a wheel slips; the drive current limit goes just below that current." },
      body: ["Motor current makes torque, torque makes the wheel push. So 'the push where the wheel slips' is a current, and the drive current limit can be set right under it.",
        "The test: a bumper flat against a wall so the robot cannot move, then a slowly rising push. While the wheels grip, they stay still and the current climbs. The moment a wheel slips, its encoder speed jumps. The highest current before that is its breakaway current, and that wheel is cut at once to spare the tread.",
        "The limit is set to 90% of the weakest corner: carpets differ between venues and tread wears. It never goes above the team's policy for the motor. Before the test, the Config tab estimates it from the robot's weight (saved in the Calibrate tab: the inspection weight plus bumpers and battery). For example, our Vortexes on a 121 lb robot give about 69 A, under the 80 A policy; a heavier robot presses its wheels down harder and slips at a higher current. Current above the slip point only spins the wheels."] },

    swerve_module: { title: "Swerve module", short: "Two loops per corner: steering (an angle) and drive (a speed). Eight loops for the robot.",
      figure: { src: "img/lesson/swerve_module.svg", alt: "A swerve robot's four wheels steer together to a dashed target angle, then one wheel, shown close up, spins to drive, with steering labeled a position loop and drive a velocity loop.", caption: "Every corner steers to an angle and drives at a speed: eight loops in all." },
      body: ["The steering loop is a position loop, like WPILib's turret tutorial. The drive loop is a velocity loop, like its flywheel tutorial. Tune steering first: a drive loop can't be judged while the wheel points the wrong way.",
        "Each module's velocity is the robot's velocity plus the spin's push at that corner (turn rate x distance from the center, at right angles to it). Going back the other way, the robot's motion is the best fit to what all four wheels report, so one slipping wheel is outvoted rather than trusted."], links: ["turret", "flywheel", "cefrc"] },
    carpet_scrub: { title: "Carpet scrub", short: "On carpet a standing wheel grips while it turns, so steering needs far more push near the target than on blocks.",
      figure: { src: "img/lesson/carpet_scrub.svg", alt: "Two wheels seen from above steer toward the same dashed target with the same gains: in the air the wheel reaches it, while on carpet red friction arrows resist the turn and the wheel stops a few degrees short.", caption: "Carpet friction stops block-tuned steering a few degrees short: finish steering on the floor." },
      body: ["Turning a wheel in place twists its tread against the carpet. That friction is much larger than in the air, so gains tuned on blocks usually stop a few degrees short on the floor. Always finish steering on the floor."] },
    module_flip: { title: "Module optimization", short: "A wheel never turns more than 90°; past that it turns the short way and drives backwards instead.",
      figure: { src: "img/lesson/module_flip.svg", alt: "Two wheels must send the robot the same way: one turns the long way, 170 degrees, and drives forward, while the other turns only 10 degrees and drives backward instead.", caption: "Pointing 170° the other way is the same as pointing 10° and driving in reverse." },
      body: ["Pointing 170° the other way is the same as pointing 10° and driving in reverse. YAGSL does this automatically, so steering never needs to move far."] },
    environment: { title: "Where the robot is", short: "On blocks: the wheels spin and the robot stays put. On the floor: it really drives. Simulator: the computer. The tool's safety rules change with it.",
      figure: { src: "img/lesson/environment.svg", alt: "Three rows: a robot on a block spinning its wheels without moving, a robot driving back and forth inside a dashed space budget on the floor, and a small robot driving on a laptop screen, each with its own safety rules.", caption: "On blocks, on the floor or in the simulator: the safety rules change with where the robot is." },
      body: ["On blocks the gyro and accelerometer must NOT see the chassis move, and no wheel may work like it carries weight - if either happens, the robot is not on blocks and the test stops. On the field a space budget is enforced and an impact stops everything. Both need a deadman held: \"on blocks\" is only what someone told the tool."] },
    deadman: { title: "Deadman", short: "Hold it and the robot may move; let go and it stops. Held by someone watching the robot: the tester's joystick bumper is best.",
      figures: [{ src: "img/lesson/deadman.svg", alt: "A finger presses and lets go of a game controller's right bumper; a wheel spins only while the bumper is held and stops when it is released, and a timeline shows the wheel speed is up only while it is held.", caption: "Hold it and the robot may move; let go and it stops." },
        Y27.gamepad],
      body: ["Every test that moves a motor needs it held, on blocks and on the floor: the tester's joystick right bumper (Driver Station port 1), or the Hold to run button on screen, pressed with the mouse or a finger.",
        "Which controller is port 1: the Driver Station's USB tab on a roboRIO robot (2026 and before); on a 2027 SystemCore robot, the FIRST Driver Station's Gamepad tab, where the number before each controller is its port.",
        "No keyboard key does it: in the Driver Station the space bar is E-STOP, even when its window isn't in front, so a key on that laptop would stop the robot instead of running it.",
        "Prefer the bumper: the person holding it can stand where they see every wheel. Hold to run is for when the laptop sits beside the robot and whoever holds it can see the wheels too; the tool runs only on this laptop, not on a phone."] },
    r_squared: { title: "R² (how well a fit fits)", short: "How well the fitted model explains the measured points: 1.00 is perfect; under 0.95 something else pushed on the wheel.",
      figure: { src: "img/lesson/r_squared.svg", alt: "Two scatter plots of volts against speed fill in point by point and get a fitted line: on the left every point hugs the line (R² near 1.00); on the right some points sit well above it with red gaps (R² under 0.95).", caption: "Points close to the line: R² near 1.00. Under 0.95, something else pushed." },
      body: ["The feedforward test fits SysId's model to every sample: each next speed from the speed now, the volts and friction's direction (the same physics as volts = kS·sgn(v) + kV·v + kA·a). R² says how much of the measured motion that model explains.",
        "A slipping wheel, a bump in the carpet, a cable catching or someone touching the robot all add pushes the model can't explain, and R² drops. Re-run it on clear carpet.",
        "The bar depends on the test. On the floor the tool accepts 0.95: a whole robot on carpet crosses seams and scrubs, and four wheels push one frame, so even a good run scatters a little. A mechanism's fit (the Systems tab) wants 0.98: one motor moves the same parts along the same path every time, so anything under that is something real, such as a cable, a spring or slack."], links: ["ff"] },
    robot_mode: { title: "Robot modes", short: "Disabled: nothing can move. Enabled: motors follow the code. E-stopped: off until the robot restarts. Only the Driver Station changes the mode.",
      figures: [{ src: "img/lesson/robot_mode.svg", alt: "Three mode cards, Disabled, Enabled and E-stopped, with a highlight that moves from Disabled to Enabled (where the wheel spins) when the Driver Station enables, to E-stopped on the space bar, and back to Disabled only by rebooting the robot, beside a box showing that Sloth Tune never switches the mode.", caption: "Only the Driver Station changes the mode; e-stop lasts until the robot restarts." },
        Y27.status],
      body: ["The Driver Station decides the mode, never this tool. Disabled is the safe state: the robot controller (roboRIO or SystemCore) sends no motor commands, which is why the hand check and the offsets are done disabled. Enabled lets the code drive the motors, which every tuning test needs.",
        "E-stop is final: the robot stays off until it is rebooted. In the Driver Station, Enter disables and the space bar e-stops. This tool's ABORT button and Esc stop a test without e-stopping the robot.",
        "On a 2027 SystemCore robot the FIRST Driver Station does the same job: its modes are Tele, Auto and Util (Utility, where Test was), beside Enable and Disabled. Enter still disables and the space bar still e-stops; WPILib adds that holding Esc and I together for 1 s resets an e-stop. See The 2027 FIRST Driver Station."],
      links: ["fds_intro"] },
    first_ds_2027: { title: "The 2027 FIRST Driver Station", short: "A 2027 SystemCore robot is driven from FIRST's new Driver Station, not NI's: the same job, new tabs. Gamepad replaces USB, Reporting replaces Diagnostics, and Settings (the gear) holds the team number and Restart Robot Code.",
      figures: [any(Y27.status), any(Y27.control), any(Y27.gamepad), any(Y27.restart), any(Y27.reporting), any(Y27.icon)],
      body: ["The Driver Station is the program on the drive team's laptop that enables and disables the robot and sends it the controllers. A roboRIO robot (2026 and before) keeps NI's Driver Station; a SystemCore robot (2027) needs the new FIRST Driver Station.",
        "<b>The status pane</b> sits in the middle and never goes away: lights for FMS, the DS, the radio and robot pings, the connection, the robot code and the gamepads; the battery voltage; and a status line such as \"No Robot Communication\" or \"Voltage Brownout\". Beside it are the modes (Tele, Auto, Util and Match) and Enable and Disabled. Util, Utility, is where Test mode was.",
        "<b>The tabs on the left</b>, top to bottom: <b>Control</b> (the rocket) picks the OpMode for each mode. <b>Gamepad</b> replaces the USB tab: the number before a controller is its port; drag it up or down, or use the arrows, to change it. Dragging it locks it in that slot, and Locked unticked frees it. <b>Settings</b> (the gear) has the Team Number, and Restart Robot Code and Reboot Robot. <b>Reporting</b> replaces Diagnostics: the versions, the CAN buses, and the laptop's battery, CPU and memory.",
        "<b>Keys:</b> the space bar e-stops (it acts only while the robot is enabled), Enter disables, and the three keys above Enter, [ ] and \\, held together enable. Holding Esc and I for 1 s resets an e-stop. On a real field the keys are ignored: use the team station's E-Stop button."],
      links: ["fds_intro", "fds_blog"] },
    odometry: { title: "Odometry", short: "Where the robot thinks it is, worked out from how far each wheel rolled and which way the gyro says it faces.",
      figure: { src: "img/lesson/odometry.svg", alt: "A robot drives a curve while a dashed outline of where odometry thinks it is follows it, drifting ahead after a wheel slips, until a camera sighting of an AprilTag pulls the estimate back onto the robot.", caption: "Odometry adds up wheel motion and gyro heading, and its errors add up too." },
      body: ["Every 20 ms the code adds up each module's wheel turns (times π × the wheel's diameter) and angle, plus the gyro's heading, and moves its estimate of the robot's position. WPILib's directions: x is forward, y is left, and counter-clockwise turns are positive.",
        "Errors add up. A wheel 2% smaller than the code thinks makes odometry read every distance 2% long, so the robot really stops 2% short, and a slipping wheel counts ground it never covered. AprilTags can correct the estimate whenever a camera sees one.",
        "The simple update pretends the robot drove straight since the last loop, then turned; real robots curve while they drive, so that guess drifts on every bend. The better update treats each loop's motion as a short arc, with an exact formula for where the arc ends (the pose exponential). WPILib's odometry uses it. Controls Engineering in FRC shows its error staying far below the straight-line method on an S-shaped path, and warns that wheel slip and scrub matter more than either formula."],
      links: ["cefrc"] },
    field_relative: { title: "Field-relative driving", short: "Push the stick away from you and the robot goes away from you, whichever way it faces.",
      figure: { src: "img/lesson/field_relative.svg", alt: "With the stick pushed away from the driver while the robot turns half a turn, the field-relative robot goes straight away from the driver and the robot-relative one curves around toward wherever its front points.", caption: "Push away from you and the robot goes away from you, whichever way it faces." },
      body: ["The code turns the stick's direction, as the driver sees it, into the robot's own directions using the gyro heading. That only works if the heading is right: a gyro that counts backwards, or a heading zeroed while the robot faced sideways, sends every push the wrong way.",
        "Robot-relative driving skips the gyro: forward is wherever the robot's front points. Trying both is a quick way to tell a gyro problem from a module problem."] },
    vision_pose: { title: "Vision pose", short: "A camera that sees an AprilTag works out where the robot is, and the code blends that into odometry.",
      figure: { src: "img/lesson/vision_pose.svg", alt: "On a field seen from above, a robot's camera sees a tag at a known spot on the wall; that says where the camera is, the camera mount takes it back to the robot's center, and odometry's dashed estimate is pulled toward this vision pose.", caption: "From the tag's known spot, back through the camera mount, to where the robot is." },
      body: ["Every tag's place on the field is known, so seeing one tells the camera where it is and, from the camera's mount, where the robot is. The code accepts a sighting only when it is believable: close enough, clear enough, and not far from where odometry already puts the robot. The Live tab counts the ones it rejects.",
        "A camera mount measured wrong moves every sighting by the same mistake, which is why the Calibrate tab measures it.",
        "Blending a camera's pose into odometry is a weighting problem: each source gets a trust weight from how noisy it is, and the blend leans toward the more trusted one. A far, noisy tag sighting nudges the estimate; a clear, close one pulls hard. With no tag in view the estimator just skips the camera that loop (see Blending guesses: the Kalman filter)."],
      links: ["cefrc"] },
    simulator: { title: "The simulator", short: "Your robot code running on this laptop with pretend physics. Safe for learning the tool; its numbers are never the real robot's.",
      figure: { src: "img/lesson/simulator.svg", alt: "The same robot code goes to a laptop simulator, whose graph draws a smooth curve up to the setpoint, and to the real robot, whose graph draws the same rise jagged with noise.", caption: "The same code with pretend physics: safe for learning, never the real robot's numbers." },
      body: ["The simulator runs the same robot code against a physics model of the drivetrain. Nothing real moves, so it is a good place to learn what each test does and to check code changes.",
        "YAGSL drives the simulated modules with its own controller, so your gains have no effect there: a simulator run proves the test and the tools work, not the tuning. Its physics is a model (no backlash, no real carpet), so simulator runs never tick a Guide step."] },
    wheel_size: { title: "Wheel size", short: "The code turns wheel turns into distance with the wheel's diameter, and worn tread is smaller than the 3 inches on the drawing.",
      figure: { src: "img/lesson/wheel_size.svg", alt: "A robot is pushed from a start tape to an end tape 117.6 in away while a blue odometry bar grows a little faster, ending at 120.0 in, 2% past the orange tape bar; above, a worn wheel is drawn smaller than the 3 in on the drawing.", caption: "Tape says 117.6 in, odometry says 120.0 in: the wheels are 2% smaller than the code thinks." },
      body: ["One wheel turn moves the robot π times the diameter, so a wheel 2% smaller than the code thinks makes every distance, speed and auto 2% off. Tread wears through a season, so the real diameter shrinks.",
        "The Calibrate tab measures it with a push over a taped distance, and the Straight line test checks it: if the tape says 117.6 in where odometry says 120.0 in, the wheels are 2% smaller than the code thinks."] },
    what_if: { title: "The 'what if' prediction", short: "A small model learned from your own run, re-run with new gains. Good for direction and rough size; the robot has the final word.",
      figure: { src: "img/lesson/what_if.svg", alt: "Four steps light up in turn while a graph draws your measured run, then the model's replay with the same gains almost on top of it, then a faster prediction with your new gains.", caption: "The closer the replay matches, the more you can trust it; the robot has the final word." },
      body: ["The tool fits kS, kV and kA to the step you ran, then replays that run on the model with the same gains. How closely the replay matches tells you how far to trust the prediction.",
        "Then it runs the same setpoints with your new gains, using the SPARK's own controller rules. It leaves out backlash, battery sag and grip changes, so treat a big change as a hint and run it for real.",
        "To step a model forward in time, the plain step (new = old + rate x dt, forward Euler) is the easy choice, but it can blow up on a fast mechanism with big steps. RK4 (four looks per step) is the usual accurate choice, and for a linear model the exact zero-order-hold conversion is best. Sloth Tune's predictions step every 1 ms, small enough that the simple step stays accurate."],
      links: ["cefrc"] },

    motor_basics: { title: "What a motor's numbers mean", short: "Volts set how fast it can spin; amps make its torque, and its heat. Every motor has a free speed, a stall torque, and its most power halfway between.",
      figure: { src: "img/lesson/motor_basics.svg", alt: "A NEO V1.1's speed falls in a straight line from 5676 rpm free speed to zero at its 1.92 ft·lb stall torque, with most power, 406 W, at half speed and half torque; a moving dot shows power out peaking in the middle while heat grows to its most at stall.", caption: "Speed and torque trade off along a straight line; most power is halfway, most heat is at stall." },
      body: ["Spin a motor with no load at 12 V and it reaches its <b>free speed</b>. Hold it still and it pulls its <b>stall current</b> and makes its <b>stall torque</b>. In between, speed and torque trade off along a straight line: the harder it pushes, the slower it turns.",
        "It makes the most power at half its free speed and half its stall torque. Volts decide how fast it can go; current makes the torque. Heat is the power lost on the way, mostly in the windings, and it grows as current squared. A stalled motor does no work, so everything going in becomes heat.",
        "<b>Kv</b> says how many rpm each volt buys: a NEO's 473 rpm a volt times 12 V is its 5676 rpm free speed.",
        "REV's numbers at 12 V: NEO V1.1 5676 rpm, 105 A and 1.92 ft·lb (2.6 N·m) at stall as REV measured it, 406 W peak. NEO 2.0 5676 rpm, 150 A, 2.77 ft·lb (3.75 N·m), 540 W. NEO 550 11000 rpm, 100 A, 0.72 ft·lb (0.97 N·m), 279 W. NEO Vortex 6784 rpm, 211 A, 2.66 ft·lb (3.6 N·m), 640 W.",
        "Idle, a controller can short the windings (<b>brake</b>: the motor resists being turned) or leave them open (<b>coast</b>: it spins freely). Ramping and current limits trade a little quickness for less heat and fewer brownouts.",
        "Three numbers describe a motor, all from its datasheet: torque per amp (stall torque / stall current), the coil's resistance (volts / stall current), and speed per volt (free speed / (volts - free current x resistance)). Several identical motors on one gearbox act like one motor with that many times the stall torque and current. Don't mix up a motor's speed per volt (rpm per volt, big) with the feedforward kV (volts per unit of speed, small): after gearing and units they are roughly upside-down versions of each other."],
      links: ["spmotors", "spmotorslides", "revneo", "revvortex", "cefrc"], credit: "Adapted in part from Spectrum 3847's training curriculum: Beginner Motors for FRC (C2.3)." },
    brushed_brushless: { title: "Brushed and brushless motors", short: "Both push a magnet around with electromagnets. A brushed motor switches its coils with brushes rubbing a commutator; a brushless one lets its controller switch them, from sensors that say where the rotor is.",
      figures: [
        { src: "img/motor/motor-brushed.svg", alt: "A brushed motor turning: magnets outside, the rotor coil inside, the commutator flipping its current every half turn under the brushes. Green arrows on the coil sides show the magnets' push, longest under the magnets and gone between them; a graph below traces it through one turn, dropping to zero twice.", caption: "Brushed: the brushes and commutator flip the coil's current every half turn. The green push isn't steady: it drops to zero twice a turn." },
        { src: "img/motor/motor-brushless.svg", alt: "A brushless motor turning: three phases of stator coils switched in turn while three Hall sensors report the rotor's position. Green arrows on the rotor show the coils' turning push; a graph below traces it through one turn, rippling about 13 percent at each of six switches but never reaching zero.", caption: "Brushless (drawn as an inrunner; ours are outrunners): the controller switches the three phases from where the Hall sensors say the rotor is. Its push ripples at each switch but never stops." }],
      body: ["A <b>brushed</b> motor's coils are on the part that spins. Brushes press on a segmented ring (the commutator) that flips the current in each coil as it turns, so it keeps turning the same way. Easy to drive - give it volts - but the brushes wear and spark, and the commutator heats.",
        "A <b>brushless</b> motor turns that inside out: the coils sit still (the stator) and the magnets spin, inside the coils (an inrunner) or around them (an outrunner, like ours). Nothing rubs, so its controller must switch the coils itself, in turn, at the right moment. To do that it must know where the rotor is.",
        "Sensored motors tell it: a NEO has three Hall sensors. Sensorless controllers guess from the voltage the spinning magnets make, which a motor standing still doesn't make - so they struggle to start. That is why REV says a NEO will not spin without its sensor cable.",
        "<b>The push isn't steady.</b> Watch the green arrows: the magnets push hardest on a coil while it passes them, and not at all between them. One brushed coil's push drops to zero twice a turn. The brushless motor's six switches keep its push between about 87% and 100%: a ripple, never a stop. Real motors have many coils and poles, so the dips overlap and the push is smoother still; what is left is called <b>torque ripple</b>, and you can sometimes hear it as a hum.",
        "<b>Ours are all brushless</b> - the NEO Vortexes that drive, the NEO 550s that steer and the other NEOs - and outrunners too (next lesson). Why FRC went brushless: more power for the weight, more efficient, nothing to wear but the bearings, coils that don't spin, so their heat has a fixed path out, and the built-in sensor that counts how far and how fast it turned. The 2026 rules still allow brushed motors such as the CIM, Mini-CIM, BAG and 775pro (R501); a SPARK MAX drives either kind.",
        "For control, a NEO behaves just like a brushed motor: with the switching FRC controllers use, brushless and brushed motors follow the same equations, so the same kS, kV and kA model fits both."],
      links: ["spmotors", "wikibrushed", "wikibldc", "cefrc"], credit: "Adapted in part from Spectrum 3847's training curriculum: Beginner Motors for FRC (C2.3)." },
    inrunner_outrunner: { title: "Inrunners and outrunners", short: "Which part spins: an inrunner's magnets turn inside its coils; an outrunner's magnets are on an outer can that turns around them. Our motors are brushless outrunners.",
      figure: { src: "img/motor/motor-in-out-runner.svg", alt: "An inrunner beside an outrunner: the inrunner's rotor turns inside its coils, the outrunner's outer can turns around them", caption: "Only the magnets turn: inside the coils, or on a can around them." },
      body: ["An <b>inrunner</b> has its magnet rotor inside the coils: it spins fast, with little torque, so it needs gearing.",
        "An <b>outrunner</b> has its magnets on a can that turns around the coils. It usually has more magnet poles, so it turns slower and makes more torque.",
        "<b>Our motors are brushless outrunners:</b> the NEO Vortexes that drive, the NEO 550s that steer and the other NEOs. REV calls the NEO V1.1, NEO 2.0, NEO 550 and NEO Vortex outrunners; WCP calls the Kraken X60 and X44 outrunners too.",
        "The Vortex's rotor and the NEO 2.0's outer can spin where you can reach them: keep wires and zip-tie tails clear (REV)."],
      links: ["wikioutrunner", "revneo2", "revfaq"] },
    pole_pairs: { title: "Pole pairs", short: "A rotor's magnets come in north-south pairs. Each pair needs one full electrical cycle from the controller, so a 7-pair motor goes through 7 cycles a turn.",
      figure: { src: "img/motor/motor-pole-pairs.svg", alt: "A rotor of seven north-south magnet pairs turning once while the controller's electrical wave goes through seven cycles", caption: "One mechanical turn, seven electrical cycles: 6 Hall states each, 42 counts." },
      body: ["The rotor's magnets alternate north, south, north... One north-south pair is a <b>pole pair</b>. To carry the rotor past one pair, the controller goes through one electrical cycle: all three phases, in turn.",
        "So the electrical frequency is rpm x pole pairs / 60. REV lists the Vortex at 7 pole pairs: at its 6784 rpm free speed the SPARK Flex runs about 791 electrical cycles a second.",
        "Three Hall sensors give 6 states in each electrical cycle. Six states times 7 pole pairs is 42: the NEO's built-in encoder counts 42 a turn. (REV publishes the 42; the 7 pole pairs come from a Chief Delphi explanation.)",
        "On a SPARK Flex the Vortex's own encoder reads 7168 counts a turn, far finer. More poles generally mean more torque and less top speed for the same volts - one reason outrunners have more."],
      links: ["wikisync", "revvortexspec", "cdneo42"] },
    heat_estimate: { title: "Heat estimate", short: "The guard's estimate of how hot the windings are, from the current. The only warning fast enough for a NEO 550.",
      figure: { src: "img/lesson/heat_estimate.svg", alt: "A NEO 550's windings heat up at 40 A while its outside sensor barely warms; on a graph the heat estimate tracks the windings, and the sensor lags tens of seconds behind, reading about 40 °C when the windings die.", caption: "The heat estimate follows the windings; a NEO 550's sensor lags tens of seconds." },
      body: ["Heat is the power a motor loses: power in minus power out. Most of it is the windings' resistance, current squared times resistance, so twice the current is four times the heat. The guard integrates it with a model fitted to REV's own burn-out tests. The temperature sensor on a NEO 550 sits outside the windings and lags them by tens of seconds - REV saw one die at 40 A while reading about 40 °C."] },
    derate: { title: "Derate", short: "The guard halves a hot motor's current limit so it can cool while still working.",
      figure: { src: "img/lesson/derate.svg", alt: "When a motor's temperature reaches the line its current limit is halved, a square shows half the current makes a quarter of the heat, and the motor keeps turning, slower, until it cools 10 degrees below the line.", caption: "Half the current, a quarter of the heat: the motor cools while still working." },
      body: ["Half the current is a quarter of the heat. The motor keeps working, slower, until it cools 10 degrees (or 10 points) below the line. Nothing is saved to the controller's flash."] },
    stall: { title: "Stall", short: "At the current limit but not turning: a jam, or pushing into a hard stop. All heat, no work.",
      figure: { src: "img/lesson/stall.svg", alt: "A motor drives an arm into a hard stop and keeps pushing: at the current limit but not turning, all its power becomes heat, and a stall timer warns at 3 s, derates, then cuts it at its limit.", caption: "At the limit but not turning: all heat, no work. The stall timer warns, derates, then cuts." },
      body: ["A stalled motor turns all its power into heat. The stall timer warns at 3 s, derates, and cuts it after its limit. Drive motors are exempt: they stall in every pushing match, and the heat estimate guards them."] },
    thermal_override: { title: "Thermal override", short: "For the end of a match: hold a heat shutoff at half current for up to 20 s. Never lifts a stall cut.",
      figure: { src: "img/lesson/thermal_override.svg", alt: "Without the override a heat shutoff turns the motor off; with it the motor is held at half current for up to 20 s, never past a sensor 10 °C over shutoff or a 95% heat estimate, and a stall cut is never lifted.", caption: "The override holds a heat shutoff at half current for up to 20 s; it never lifts a stall cut." },
      body: ["Sometimes losing the motor costs more than the motor. The override holds a heat SHUTOFF at DERATE instead, for at most 20 s, and never past a sensor 10 °C over shutoff or a 95% heat estimate."] },

    can_bus: { title: "The CAN bus", short: "One pair of twisted wires (CAN-H in the bus's own color, yellow on the first; CAN-L always green) daisy-chained through every controller. Every device hears every message.",
      figure: { src: "img/lesson/can_bus.svg", alt: "One twisted pair, CAN-H in the bus's own color (never green) and CAN-L green, runs from the roboRIO or SystemCore through three SPARKs to the PDH at the far end with a terminator at each end, and a message from one device spreads both ways, lighting a light at every device as it hears it.", caption: "One pair through every device: every device hears every message." },
      body: ["Each controller has a CAN ID and two CAN connections joined inside it, so the cable passes straight through - even when the controller has no power. The chain runs from the robot controller (roboRIO or SystemCore) to the far end, usually the PDH.",
        "That pass-through is the key to finding faults. One device missing while its neighbors are heard means that device (its power, or the controller). Everything past one point missing together means the cable or a plug at that point.",
        "CAN has no idea of position, so the order along the cable can't be read from the robot: someone checks it by eye once, and the map remembers it."], links: ["frccan"] },
    can_termination: { title: "CAN termination", short: "A 120 ohm resistor at each end of the CAN chain stops signals echoing back. Exactly two: about 60 ohms measured across the bus, power off.",
      figure: { src: "img/lesson/can_termination.svg", alt: "On a cable with no terminator at the far end a signal bump bounces back off the open end and garbles the next bit, on a cable with a 120 ohm terminator at each end every bump is soaked up, and a table lists meter readings across CAN-H and CAN-L with power off: about 60 ohms good, 120 one end missing, 40 one too many, near 0 a short.", caption: "Exactly two 120 Ω terminators: about 60 Ω across the bus, power off." },
      body: ["A fast signal reaching the open end of a wire bounces back and garbles the next bits. A 120 ohm terminator at each end soaks it up. A roboRIO has one built in; SystemCore's alpha spec sheet lists one built in too (check the SystemCore docs); the PDH has one you switch on.",
        "With every device powered off, a multimeter across CAN-H and CAN-L reads both in parallel: about 60 ohms. 120 means one end is missing (or the cable is broken between you and it); 40 means one too many; near zero is a short.",
        "To tell a missing terminator from one that is fitted but not working, measure at the far end twice: with its terminator in, then out. 60 then 120: both work. 120 then 120: the far one does nothing (a switch not fully across, a terminator not seated). 120 then OL: the far one works and the cable back to the robot controller is broken.",
        "Bad termination shows up as CAN errors and, at worst, the bus shutting itself down (bus-off)."], links: ["frcterm", "syscorespec"] },
    power_path: { title: "The power path", short: "Battery, main breaker, PDH, a breaker per port, then the leads to each controller. Every joint adds a little resistance; a bad one adds a lot.",
      figure: { src: "img/lesson/power_path.svg", alt: "Current flows from the battery through the main breaker to the PDH, then through a breaker on each port to three motor controllers on red wires and back on black, with every joint drawn as a small resistor; a loose joint on the third feed makes its controller warn of a low supply, then reboot and drop off the CAN bus.", caption: "Every joint adds a little resistance; a bad one adds a lot." },
      body: ["Current flows from the battery through the main breaker to the PDH, out through a port's breaker and along two leads to the controller, and back. Every crimp, Wago and screw terminal on the way is a small resistor.",
        "Resistance turns current into lost voltage (V = I x R). A good feed loses about 0.6 V at 40 A. A loose joint can lose several volts: the controller sees a low supply, warns, and if it drops too far it reboots - vanishing from the CAN bus while it restarts.",
        "The tool compares the voltage each controller sees with the PDH's, at the current the PDH measured on that port, to estimate each feed's resistance. One controller rebooting points at its own feed; many at once points upstream, at the battery or main breaker."], links: ["frcpower", "frcconn"] },
    wire_gauge: { title: "Wire gauge (AWG)", short: "A wire's gauge says how thick its copper is: a smaller number is thicker. FRC's rules set the thinnest wire each circuit may use.",
      figures: [{ src: "img/wire/wire-gauge-anim.svg", alt: "The same 150 A flows through a 6 AWG and a 4 AWG battery lead, copper drawn to scale: the thinner 6 AWG glows warm with heat rising off it and loses 0.24 V and 36 W, while the thicker 4 AWG stays cooler, losing 0.15 V and 22 W.", caption: "Same current, thinner copper: more volts lost and more heat. A smaller number is thicker." },
        { src: "img/wire/wire-gauge.svg", alt: "FRC's wire gauges from 4 to 22 AWG, copper drawn to scale, each with its resistance a foot, the rule it meets, and the volts and heat lost on a typical run",
        caption: "Copper to scale. The loss is worked out and back, as the Wiring tab's wire calculator does." }],
      body: ["AWG (American Wire Gauge) counts backward: 4 AWG is thick, 22 AWG thin. Every 3 gauges thicker doubles the copper and halves the resistance; every 6 doubles the diameter.",
        "FRC's rules (2026 game manual) set the thinnest wire each circuit may use: the battery, its SB connector, the main breaker and the power distribution board are joined with 6 AWG or larger (R609); a 31-40 A breaker's circuit needs 12 AWG, 21-30 A 14 AWG, 6-20 A 18 AWG, and signal wire, CAN included, 28 AWG (R622, Table 8-4). Thicker is always allowed.",
        "Positive wire is red, yellow, white, brown, or black with a stripe; negative is black or blue (R624).",
        "This team's battery leads are 4 AWG: thicker than R609 asks, so they lose less. The tight spot is the SB50's contact, made for 6 AWG: the SB50 lesson has the checks that matter.",
        "FRC teams use silicone-insulated wire: many fine strands (CTRE's 12 AWG has 600), very flexible, rated to 200 °C (392 °F). More strands bend tighter and survive vibration longer. Silicone is soft, so keep it off sharp edges: it rubs through."],
      links: ["frcmanual", "awgwiki", "wpiwiring"] },
    crimp_molex_sl: { title: "Crimping a Molex SL (CAN)", short: "The CAN bus's 2-pin plug. A good crimp grips bare copper in one place and the insulation in another; CAN-H (the wire that isn't green) goes on pin 1, the one the triangle marks.",
      figures: [
        { src: "img/crimp/molex-sl-steps.svg", alt: "An animated Molex SL crimp in six steps that light up in turn: strip 0.100-0.125 in, lay the terminal and wire in the Molex 63811-8700 tool with bare copper under the conductor crimp, squeeze the jaws closed, check the crimp (nothing in the contact, copper only in the conductor crimp, copper and insulation in the window, the insulation crimp on the insulation), push it into the housing until it latches with CAN-H (not green) in pin 1 by the triangle and green CAN-L in pin 2, then tug each wire.", caption: "Strip, load, crimp, check, latch, tug: CAN-H (not green) in pin 1." },
        { src: "img/crimp/molex-sl-crimp.svg", alt: "A Molex SL terminal crimped well, labeled front to back, and four bad crimps", caption: "Good, front to back; then the four bad crimps teams make most." },
        { src: "img/crimp/molex-sl-polarity.svg", alt: "The Molex SL housing's face: the triangle marks pin 1, CAN-H (the bus's color) on pin 1, green CAN-L on pin 2, and a mated pair", caption: "Pin 1, CAN-H (the bus's color, never green), is the one the triangle on the housing marks. The same on every plug on the robot." }],
      body: ["The terminal (Molex 16-02-0103) takes 22-24 AWG wire, crimped with Molex's 63811-8700 tool. Strip 0.100-0.125 in (2.5-3.2 mm).",
        "Front to back, a good crimp has: the contact, with nothing in it; the conductor crimp, wrapped round bare strands only, its seam closed; the strands poking 0-0.04 in (0-1.0 mm) past it, never into the contact; a small flare at its back (the bellmouth); a window where both bare copper and the end of the insulation show; and the insulation crimp, holding the insulation.",
        "Bad crimps are the most common cause of intermittent connection issues (CTRE): insulation under the conductor crimp, strands outside the barrel, the wire pushed into the contact, or a terminal that isn't latched and backs out when the plug goes in. On the robot that is a device that drops off the CAN bus when the robot moves: the wiggle test finds it.",
        "Tug each wire, one at a time. A good 24 AWG crimp holds at least 5 lb (22 N); 22 AWG, 8 lb (Molex's pull test).",
        "Pin 1 is marked by a small triangle on the housing. CAN-H goes there: it is the bus's own color (yellow, white, light blue or purple on this team's buses), never green. CAN-L, green on every bus, goes on pin 2. The same on every plug on the robot: swapped CAN-H and CAN-L is a common failure. With the robot off, about 60 Ω between CAN-H and CAN-L says both terminators are there (the termination check)."],
      links: ["frcconn", "ctrecan", "molexcrimp"] },
    crimp_powerpole: { title: "Crimping an Anderson Powerpole", short: "The red and black plugs on motor controllers and the PDH. Crimp bare copper only, click the contact in with its hook against the spring, and red right, tongue top.",
      figures: [
        { src: "img/crimp/powerpole-steps.svg", alt: "An animated Powerpole crimp in six steps that light up in turn: strip 5/16 in, put the contact in a Powerpole crimp tool with the wire up to the wire stop, squeeze the jaws closed on bare copper only, check that the insulation stops just short of the barrel, push the contact into the housing with its hooked edge toward the flat spring until it clicks, then tug it and push it from the front; beside it, red right, tongue top.", caption: "Bare copper only, hooked edge to the spring until it clicks, red right, tongue top." },
        { src: "img/crimp/powerpole-crimp.svg", alt: "A Powerpole contact crimped well, and the bad crimps teams make", caption: "Good: bare copper in the barrel, insulation just short of it. Then the bad ones." },
        { src: "img/crimp/powerpole-polarity.svg", alt: "A red and black Powerpole pair seen from the mating face: red on the right, tongues on top, and a mated pair", caption: "Red right, tongue top: built that way, every pair on the robot mates with every other." }],
      body: ["Contacts: 30 A for 16-12 AWG, 45 A for 14-10 AWG; FRC motor leads are usually 12 AWG. Strip 5/16 in (7.9 mm) and crimp with a Powerpole tool: Anderson warns that other tools give high-resistance joints or bent contacts that won't seat.",
        "A good crimp grips bare strands only, with the insulation stopping just short of the barrel and the wire not past the wire stop. Bad ones: insulation under the crimp, a long bare gap, strands poking toward the mating end, a spread tab, or solder (it is brittle and cracks under vibration).",
        "The contact goes in one way only, its hooked edge toward the flat spring in the housing. Push it until it clicks; it should then float a little. Push it back from the front: a seated contact holds 20 lb.",
        "Red is +, black is -. Looking at the mating face: red on the right, tongues on top (red right, tongue top). Built that way, every pair on the robot mates with every other. Slide the two housings' dovetails together; snapping them on sideways breaks them.",
        "A bad Powerpole crimp is a small resistor carrying a motor's current: it heats, and the motor controller browns out or the motor cuts out under load."],
      links: ["frcconn", "pptools", "ppwiki"] },
    wago_lever: { title: "WAGO lever nuts and lever terminals", short: "Lift the lever, push the stripped wire straight in until it stops, close the lever, look through the clear side, then tug.",
      figure: { src: "img/crimp/wago-lever.svg", alt: "A WAGO lever nut: the lever lifts, a stripped wire slides in to the back wall, the lever closes on it; the strip gauge, a checklist, and six bad connections", caption: "Strip to the gauge, all the way in, lever flush: then look and tug." },
      body: ["A WAGO 221 lever nut joins wires without a tool. Its orange lever opens a spring clamp; the stripped wire goes straight in until it reaches the back; closing the lever presses the copper onto a metal bar inside. The housing is clear so you can see the wire went all the way in.",
        "Strip 0.43 in (11 mm): the strip gauge is printed on its side. The team's are WAGO 221-2401 inline splicing connectors (REV-19-2491-PK50): one wire in each end, each with its own lever, copper only. They take 20-12 AWG solid wire and 18-12 AWG stranded or fine-stranded. Don't tin or twist the strands first (WPILib).",
        "Check each one: copper at the back wall, insulation just inside the entry, no copper or stray strands outside, the lever flush with the housing - then tug the wire. The bad ones: not fully in (it heats and cuts out), insulation in the clamp (no contact), bare copper or a stray strand outside (a short), the lever left up, or a wire too big or small for it.",
        "A splice must be rated for its circuit. REV, which sells ours for FRC, rates them \"for robot circuits up to 12 AWG\": the wire a 31-40 A breaker needs (R622), so a 40 A motor channel. REV also compared them with Powerpole PP45s at 80 A. (WAGO's own datasheet rates the part to building-wiring standards: 32 A IEC, 20 A UL.) After hard use, feel each one: a warm splice is a bad connection.",
        "Many FRC devices have lever or latching terminals built in, with the same rules and their own strip length: the REV PDH's (latching WAGO terminals; its high-current channels take 24-8 AWG, stripped 0.43-0.51 in), the REV Pneumatic Hub's and Radio Power Module's (26-14 AWG, 0.31-0.35 in) and CTRE's PDP 2.0 (lever-actuated, up to 10 AWG, 3/8 in).",
        "The 2026 rules never name WAGO, but allow connectors and splices rated for their circuit (R623), want one wire per power distribution terminal with any extras joined in an insulated terminal block or splice (R618), and want wiring visible for inspection (R613)."],
      links: ["wagohow", "revwago", "wago2401", "wagopp45", "wpiwiring26", "frcconn", "revpdh"] },
    mech_elevator: { title: "Elevators: continuous and cascade", short: "An elevator lifts a carriage up stages that slide inside each other. Continuous rigging moves one stage at a time; cascade moves them all at once, twice as fast and twice as hard to pull.",
      figure: { src: "img/mech/elevator-rigging.svg", alt: "Two two-stage elevators side by side: continuous, where the carriage climbs its stage before the stage rises, and cascade, where both move at once and the carriage goes twice as fast; rope-pull meters show the continuous pull stepping up when stage 2 lifts and the cascade pull staying high", caption: "Same parts, same height: only the rope routing differs." },
      body: ["An elevator lifts a carriage straight up. The simplest is one stage: a carriage riding up fixed uprights, pulled by a chain, belt or rope. To reach higher than the robot is tall it adds stages that slide inside each other, and the rope routing - the <b>rigging</b> - decides how they move.",
        "<b>Continuous:</b> one rope runs from the drum over the top of each stage to the carriage. Usually one stage moves at a time: the carriage climbs to the top of its stage, then that stage starts to rise. The carriage moves at rope speed, so the drum winds in the whole travel. Which stage moves first is really decided by friction and weight, so it can change from run to run.",
        "<b>Cascade:</b> each stage has its own rope from the stage below it, so every stage moves at once, and the carriage goes twice as fast as stage 2 (with three stages, three times). The drum turns half as far for the same height but pulls twice as hard: like an extra 2:1 reduction. More rope tension, but fewer jams; the center of gravity rises faster, so the robot tips sooner.",
        "<b>For tuning:</b> a one-stage or cascade elevator needs the same push to hold still at every height: one kG (WPILib's elevator feedforward, kG + kS + kV x speed + kA x acceleration). A continuous one lifts more weight once the next stage starts to rise, so it needs more volts to hold up high than down low: check its hold at both ends. Constant-force springs take weight off and keep it the same everywhere; surgical tubing doesn't, because its pull fades as it shortens.",
        "REV's kG is for elevators and is never used together with kCos (that one is for arms). The model-based tune finds kG by searching for the volts that hold it still.",
        "Its kG can be predicted from the carriage's mass, the drum's radius, the gear ratio and the motor (see kG - gravity); a measured kG far from that is a clue something is off."],
      links: ["gm0rig", "firstlift", "wpielev", "revff", "cefrc"] },
    mech_arm: { title: "Arms (pivots)", short: "An arm swings on a pivot. Gravity twists it hardest when it sticks out level and not at all when it points straight up or down, so the push that holds it follows the angle: kCos x cos(angle).",
      figure: { src: "img/mech/arm-pivot.svg", alt: "An arm swinging from its lower hard stop past straight up, with gravity always pulling straight down from its center of mass, a gravity-torque bar that is biggest when level and flips sign past vertical, and a cosine plot with a dot riding it", caption: "Most twist when level, none straight up, and the other way past it." },
      body: ["An arm turns about a pivot to reach angles: a wrist, a shooter's pivot, a climber's hook. Gravity always pulls its center of mass straight down, but how hard that twists the joint depends on the angle: most when the arm sticks out level, nothing when it points straight up or down, and the other way once it swings past straight up.",
        "The twist is the arm's weight times the level distance from the pivot to its center of mass, so it follows cos(angle). WPILib's arm feedforward is kG x cos(angle) + kS + kV x speed + kA x acceleration, with 0 meaning level. REV calls that gravity term kCos: the SPARK's angle must read 0 when the center of mass is level, and kCosRatio turns its reading into turns of the arm.",
        "Read the angle from an absolute encoder on the joint itself (like the REV Through Bore), so the arm knows where it is at power-on and backlash in the gears can't fool it.",
        "A counterweight or gas spring carries part of the weight, so the motor works less and kCos is smaller. Holding level is a load the motor carries the whole time it holds: gear it so that hold is a small share of what the motor can give, or it heats while it waits. With two joints, each joint's load depends on both angles, so one kCos per joint isn't enough.",
        "Before it sets kCos, the tool checks that REV's angle matches the measured one (within 5 degrees), and keeps kG at 0 for an arm.",
        "A plain bar swinging about one end has a moment of inertia of one third x mass x length squared, and its kG can be predicted from the motor and the gearing (see kG - gravity)."],
      links: ["wpiarm", "revff", "firstlift", "cefrc"] },
    mech_flywheel: { title: "Flywheel shooters", short: "A heavy wheel spun up to a speed launches the piece. The piece takes energy from it, so the wheel dips, and the loop brings it back before the next shot.",
      figure: { src: "img/mech/flywheel-shooter.svg", alt: "A flywheel spins up to its setpoint, a feeder pushes a piece under the hood, the piece flies out and the wheel speed dips then recovers; a dashed curve shows a heavier wheel spinning up slower", caption: "Spin up, feed, dip, recover: feed the next one only once it is back." },
      body: ["A shooter spins its wheel up to a set speed before the piece is fed in. The hood (or a second wheel) squeezes the piece against the spinning wheel, and it leaves at about the wheel's surface speed. A hood puts backspin on it; two wheels at the same speed shoot it without spin, and at different speeds with some. More hood wrap gives a flatter shot.",
        "Each shot takes energy from the wheel, so it slows - the dip - until the motor catches it up. A heavier wheel (more inertia) dips less but takes longer to spin up. Feed only once it is back at its setpoint, or the shots fall short.",
        "There is no gravity to hold, so no kG or kCos: kV x speed does most of the work and kS beats friction. WPILib's flywheel tuning shows feedforward alone takes a while to recover after a shot, while feedforward plus kP recovers quickly. kD rarely helps a speed loop.",
        "ReCalc's flywheel calculator estimates spin-up time, recovery time and the dip for a wheel and its motors.",
        "A flywheel's speed loop doesn't need kD. A flywheel has one thing to control, its speed, and kP alone sets how fast it answers. kD would fight every change of speed, including the speed-up you want after a shot drains the wheel, so it can slow the recovery. Let kV and kS carry most of the voltage and kP the rest; Sloth Tune's auto-tune even tries kP alone first."],
      links: ["flywheel", "firstshoot", "recalcfly", "cefrc"] },
    mech_roller: { title: "Rollers and intakes", short: "Spinning wheels squeeze a piece to pull it in, and run backward to spit it out. A beam break, or the motor's current, says when it has one.",
      figure: { src: "img/mech/roller-intake.svg", alt: "Top and bottom compliant rollers pull a ball past a beam break, hold it, then spit it out backward; below, the motor-current trace spikes at start-up, jumps when the wheels squeeze the piece, and the beam-break trace shows blocked while the piece is inside", caption: "The current jumps when it grabs a piece; the beam break sees the piece itself." },
      body: ["An intake grabs a piece by squeezing it between spinning wheels: touch it, own it. Compliant (squishy) wheels grip; a lower durometer is squishier. How much to squeeze depends on how stiff the piece and wheels are: Chief Delphi's usual start is 1/4 to 1 in, 1/2 in first, settled by prototyping; too much bogs the rollers down. Run backward, the same rollers spit the piece out or place it.",
        "Knowing it has a piece: a beam break across the path sees the piece itself. The motor's current also jumps when the wheels squeeze a piece, but it spikes at every start too, so check it only after spin-up and wait about 100 ms to be sure. Some teams found the jump too small against the noise and used a beam break instead.",
        "A roller is a speed loop like a flywheel, with much less inertia: kV and kS do most of it, and kP keeps it at speed while it squeezes. Many rollers simply run at a set voltage.",
        "The Systems tab measures the current the motor holds with each piece in, and puts the threshold halfway between the lowest of those and the most the empty motor drew."],
      links: ["firstintake", "cdintake"] },
    lead_acid: { title: "How a lead-acid battery works", short: "Six cells of lead plates in acid. Discharging turns both plates into lead sulfate and the acid toward water, and pushes electrons out of the - terminal, through the motors, back into +.",
      figure: { src: "img/power/battery-discharge.svg", alt: "One cell cut open: a lead plate and a lead dioxide plate in sulfuric acid; sulfate leaves the acid for both plates while electrons flow out of the minus terminal, through a motor and back into plus; readouts show the voltage with no load and pulling 100 A", caption: "Discharging: sulfate leaves the acid for both plates, and electrons flow out through the load." },
      body: ["A 12 V lead-acid battery is six cells in a row, each about 2.12 V when full (6 x 2.12 = 12.7 V). Each cell has a negative plate of lead and a positive plate of lead dioxide, in sulfuric acid.",
        "<b>Discharging:</b> at the negative plate, lead takes sulfate from the acid, becomes lead sulfate and lets go of two electrons. They flow out of the - terminal, through the motors and back into the + terminal, where the lead dioxide takes them and some sulfate and also becomes lead sulfate. Both plates end up lead sulfate and the acid mostly water, which is why a flat battery has a lower voltage.",
        "At rest its voltage says how full it is: about 12.65 V full, 12.24 V half, 11.89 V empty (Battery University's table for flooded batteries, after a day's rest; an AGM like ours reads a little higher: WPILib says 12.7 to 13.5 V full). Under load it reads lower: the battery has a small resistance inside, about 0.012 ohm when new, so 100 A loses 1.2 V before the current even leaves it.",
        "The faster you drain it, the less it gives: 18 Ah spread over 20 hours, but only 6.3 Ah at 54 A (the MK datasheet; Peukert's effect). Some of it comes back if it rests.",
        "Ours are <b>AGM</b> (absorbent glass mat): the acid is soaked into a fiberglass mat so it can't spill, and the gases from charging recombine inside; a valve lets pressure out only if it is overcharged. The rules require exactly one sealed lead-acid battery (R601).",
        "What wears them out: sitting partly charged (the lead sulfate hardens: sulfation), running them flat, heat (every 15 °F, about 8 °C, hotter halves their life) and drops, which bend the plates. Store them charged, and carry them by the case, never the cables."],
      links: ["bulead", "busoc", "wpibatt", "mkes17"] },
    battery_charging: { title: "Charging a battery", short: "A charger pushes current back the other way, turning the lead sulfate back into lead and lead dioxide: a steady current first, then a held voltage while the current tapers, then a gentle float.",
      figure: { src: "img/power/battery-charge.svg", alt: "The same cell on a charger: electrons move from plus to minus through the charger, the plates turn back and the acid gets stronger; a graph shows the bulk, absorption and float stages, with the voltage rising to 14.4 to 15 V while the current steps down and tapers", caption: "Bulk, absorption, float: the current tapers as the battery fills." },
      body: ["Charging runs the chemistry backward. The charger pulls electrons out of the + plate and pushes them into the - plate, the lead sulfate on both turns back into lead and lead dioxide, and the sulfate goes back into the acid, which gets stronger.",
        "<b>Bulk:</b> a steady current puts back about 70%. An FRC charger may average at most 6 A (R604); the MK battery takes up to 5.4 A.",
        "<b>Absorption:</b> the charger holds about 14.4 to 15.0 V. As the battery's own voltage climbs toward it, less current flows: the current tapers. It is full when the current is down to a few percent of its amp-hours.",
        "<b>Float:</b> 13.5 to 13.8 V keeps it topped up without overcharging. Overcharging boils water out of a sealed battery that can't be refilled.",
        "Let a battery cool before charging it (WPILib: about 15 minutes after a match), and let it rest before judging its voltage: fresh off the charger it reads high. A charger needs the Anderson SB connector (R603). In FRC use a battery lasts about 400 cycles (WPILib)."],
      links: ["bucharge", "wpibatt", "frcmanual"] },
    battery_types: { title: "Battery types: lead-acid, NiCd, LiPo, LiFePO4, Li-ion", short: "Lead-acid is heavy but cheap and tough, and it is the only kind that may run an FRC robot. Lithium types hold far more energy for their weight, but need care and a BMS.",
      figure: { src: "img/power/battery-types.svg", alt: "Five cards compare lead-acid AGM, NiCd, LiPo, LiFePO4 and Li-ion: volts per cell, an energy-per-kilogram bar, main uses and one thing to watch out for; below, why lithium needs a BMS and the 2026 battery rules", caption: "Volts per cell, energy for the weight, uses, and one watch-out each." },
      body: ["<b>Lead-acid (AGM):</b> 2 V a cell, 35 to 40 Wh/kg (watt-hours per kilogram; 1 kg is 2.2 lb). Heavy and cheap - ours, the MK ES17-12, is about 12.9 lb (5.86 kg) for 216 Wh - and it gives huge bursts of current. Cars, backup power, and every FRC robot.",
        "<b>NiCd</b> (nickel-cadmium): 1.2 V a cell. Power tools and emergency lights. It loses capacity (\"memory\") if it is always topped up, and cadmium is toxic, so recycle it. Its cousin <b>NiMH</b> (no cadmium) runs FTC robots, in 12 V packs.",
        "<b>LiPo</b> (lithium polymer): 3.7 V a cell, 4.2 V full; three in series (3S) make 11.1 V. Very light for its power: drones and RC models. A puncture, overcharge or over-discharge can make it swell and burn.",
        "<b>LiFePO4</b> (\"LiFe\", lithium iron phosphate): 3.2 V a cell; four make 12.8 V, a drop-in for 12 V lead-acid in solar and RV systems. The safest lithium type, but it still needs a BMS.",
        "<b>Li-ion:</b> 3.6 V a cell, 4.2 V full. Laptops (like the Driver Station), phones, power tools and electric cars. It charges at a steady current, then a held 4.2 V, and is never floated; a damaged cell can overheat on its own (thermal runaway).",
        "Every lithium cell must stay inside its voltage window, and cells in a series pack drift apart, so a <b>battery management system</b> (BMS) balances them and cuts off the charge. On the robot, only the one lead-acid battery may power it (R601, R605); USB power banks of 100 Wh or less, and batteries built into COTS computers or cameras, may power only those computing devices (R602)."],
      links: ["bulithium", "ftcbatt", "frcmanual", "mkes17"] },
    crimp_sb50: { title: "The battery's SB50 (with 4 AWG)", short: "The big red battery connector. Every strand in the barrel, each contact snapped over its spring, red wire to +.",
      figures: [
        { src: "img/crimp/sb50-steps.svg", alt: "An animated SB50 crimp on this team's 4 AWG wire in six steps that light up in turn: strip 9/16 in keeping every strand, push the wire into the barrel until the insulation butts up to it, crimp in the 25 die, check for strands outside and a split or flared barrel, push on the contact with the notched side of its tongue to the spring until it snaps, then tug it and push it from the front; beside it, red wire to +.", caption: "Every strand in the barrel, snapped over the spring, red wire to +." },
        { src: "img/crimp/sb50-crimp.svg", alt: "An SB50 contact crimped on 4 AWG wire, and the four ways that goes wrong", caption: "This team's 4 AWG in the 6 AWG contact: the checks that matter." },
        { src: "img/crimp/sb50-polarity.svg", alt: "Two red SB50 housings about to mate: red wire to red, black to black, each contact's notched tongue against its spring", caption: "Genderless: two identical halves mate. Polarity is the wire color: red to +." }],
      body: ["FRC batteries carry a red (or pink) SB50, and only red and pink mate with red (R609). The housing is genderless: two identical halves mate. It has no + or - mark, so polarity is the wire color: red to the battery's +, black to -. Wire every SB50 on the team the same way, and check a charger's polarity with a multimeter.",
        "Strip 9/16 in (14 mm). Anderson's contact for 6 AWG has a 0.22 in (5.59 mm) barrel; there is no SB50 contact for 4 AWG (Anderson's 4 AWG connector is the SB120). This team runs 4 AWG in its SB50s: legal, since R609 asks for 6 AWG or larger, and the thicker copper loses less. The barrel is the tight spot, so every crimp gets checked.",
        "What goes wrong with 4 AWG in that barrel: strands trimmed to make it fit (less copper), strands left outside (a hot spot, or a short), a barrel split or flared by forcing it or the wrong die (frcelectrical.org lists the 25 die for 4 AWG), or a contact that won't snap over its spring and pushes back out when the plugs mate.",
        "Seat each contact with the notched side of its tongue against the spring, pushing on the contact, not the insulation, until it snaps over the end of the spring; then tug. A seated contact holds 50 lb.",
        "Check each one: a pull test, push the contact back from the front, and feel the connector after a match: warm means resistance. A loose battery connection makes the robot reboot or drop off the field for 30 seconds or more (WPILib). Hold the connector with clips or zip ties so the lugs can't move."],
      links: ["wpibatt", "frcbatt", "sb50sheet"] },
    wire_loss: { title: "Resistance, length and lost power", short: "Every wire is a small resistor. Longer or thinner means more resistance; more current through it means volts lost on the way and heat in the wire.",
      figure: { src: "img/lesson/wire_loss.svg", alt: "Current flows out on the red wire and back on the black along a 3 ft, 12 AWG lead from a PDH at 12 V to a controller: at 40 A, 0.38 V is lost so the controller sees 11.6 V and the wire makes 15 W of heat, and at a stalled NEO's 105 A the current dots speed up, 1 V is lost and the wire glows hot.", caption: "Volts lost = I × R; heat = I² × R, so double the current makes four times the heat." },
      body: ["A wire's resistance grows with its length and shrinks with its thickness: R = resistivity x length / area. A foot of 12 AWG copper is about 1.6 milliohms (mΩ); a foot of 4 AWG, about 0.25 mΩ.",
        "Current goes out along one wire and comes back along the other, so a lead 3 ft long is 6 ft of wire. That 12 AWG pair: 6 x 1.6 = 9.5 mΩ.",
        "<b>Volts lost</b> = current x resistance (Ohm's law, V = I x R). At 40 A that pair loses 0.38 V: the motor controller sees 11.6 V when the PDH has 12. At a stalled NEO's 105 A it loses 1 V.",
        "<b>Power lost</b> = current squared x resistance (P = I² x R), and it all becomes heat in the wire: 40 A through 9.5 mΩ is 15 W, spread along it. Double the current and the heat goes up four times. That is why a stalled motor's leads get hot fast.",
        "What changes it: <b>twice the length</b>, twice the volts lost and twice the heat. <b>Three gauges thicker</b> (every 3 gauges doubles the copper), half of both. A warm wire also has a little more resistance: copper adds about 0.4% for every degree C.",
        "The battery leads carry the whole robot's current, so they matter most. At 200 A, 2 ft of 6 AWG each way (1.6 mΩ) loses 0.32 V and makes 63 W of heat; 4 AWG (1.0 mΩ) loses 0.2 V and makes 40 W.",
        "A bad crimp or a loose bolt can add more resistance than all the wire put together: the same V = I x R and I² x R, at one small spot that gets hot."],
      try: "On the Wiring tab's wire calculator, put in your longest motor lead at a stalled NEO's current, then try one gauge thinner and twice the length.",
      links: ["frcpower", "frcconn"] },
    motor_inventory: { title: "Motors and controllers", short: "A SPARK MAX and a SPARK Flex, or a NEO and a Vortex, look alike in code but aren't. The code must create the controller that's really there, and know which motor it drives.",
      figure: { src: "img/lesson/motor_inventory.svg", alt: "A SPARK MAX on the CAN bus sends 'I'm a SPARK MAX' back to the code, which gets a green check; below, a NEO V1.1, NEO 2.0, Vortex and NEO 550 spin at 473, 473, 565 and 917 rpm per volt, and the two NEOs spin alike.", caption: "The controller reports what it is; the motor can't, so someone has to say." },
      body: ["The controller is the box on the CAN bus: a SPARK MAX or a SPARK Flex. Each one reports which it is, so the robot can check the code created the right one.",
        "The motor is what the controller drives: a NEO, a NEO 2.0, a Vortex, a NEO 550. A controller can't tell which, so someone has to say - and it matters: free speed, torque per amp, the current limit and how fast it heats all differ.",
        "One measurement can tell: how fast a motor spins per volt. A NEO turns about 473 rpm per volt, a Vortex 565, a NEO 550 917. The feedforward test measures exactly that for the drive motors. A NEO V1.1 and a NEO 2.0 spin alike, so those only a person can tell apart."] },
    gyro: { title: "The gyro", short: "Measures how fast the robot turns and adds it up into a heading. Field-relative driving, odometry and every auto depend on that heading.",
      figure: { src: "img/lesson/gyro.svg", alt: "A robot turns one full turn while the gyro's turning-rate graph fills in slice by slice and the heading graph below, the sum of those slices, climbs to one full turn.", caption: "Heading: every little turn added up since the gyro was zeroed." },
      body: ["A gyro measures turning rate and integrates it: heading is the sum of every little turn since it was zeroed. Small errors add up. A gyro that reads 1% short is 3.6 degrees off after one full turn, and 36 degrees after ten.",
        "Mount it near the robot's center (seen from above), level and firmly. Every part of a rigid robot turns by the same angle, but near the edges the gyro also feels the robot swinging round, which costs accuracy: Redux says the middle of the robot for its Canandgyro (Boron), and the same goes for the navX our robots use today. It must calibrate while the robot is completely still after power-on (a navX2 takes about 1 s, an original navX-MXP about 15 s), and then be checked: a minute standing still shows drift; full turns back to a line show scale.",
        "AprilTags fix heading whenever they are seen, so a camera hides a small gyro error. Without one, the gyro is all the robot has."],
      links: ["wpigyro", "reduxgyro", "navxcal"] },
    gyro_mems: { title: "How a gyro works", short: "A tiny mass in the chip vibrates; when the robot turns, the Coriolis effect pushes it sideways in step with its vibration, and the size of that wiggle is the turn rate.",
      figure: { src: "img/sensor/gyro-mems.svg", alt: "A vibrating mass on springs in a chip; when the chip turns, the mass also wiggles sideways in step with its vibration, and the heading changes only while it turns", caption: "The sideways wiggle's size is the turn rate; heading is that rate added up." },
      body: ["Inside a MEMS gyro a tiny mass is kept vibrating back and forth on springs. When the chip turns, the Coriolis effect pushes the moving mass sideways - one way as it swings out, the other way as it swings back, because the push follows its motion. So turning adds a small sideways wiggle in step with the vibration.",
        "The push is the mass's speed times the turn rate, so the size of that wiggle says how fast the chip is turning, and which way it goes compared with the vibration says which direction. The chip measures it the way it measures everything in there: comb-like fingers on the mass move closer to or farther from fixed ones, and the change in capacitance between them is read as motion.",
        "So a gyro measures turn rate. Heading is that rate added up over time - and every tiny error adds up with it, so a gyro <b>drifts</b>. Temperature changes it too, which is why it calibrates sitting still.",
        "Its partner, the accelerometer, feels gravity and so corrects tilt - but gravity says nothing about which way the robot faces, so heading drift is the gyro's alone. AprilTag sightings are what correct heading.",
        "Our robots' gyro today is a navX on the roboRIO's MXP port, both in one (an IMU). It calibrates as it powers up, and Kauai Labs says to hold it still: about 1 s on a navX2, about 15 s on an original navX-MXP. After about 2 s with no motion it takes the heading it sees as zero.",
        "SystemCore, the 2027 robot controller, has no MXP port, so from 2027 the gyro is the Redux Canandgyro, also an IMU. It calibrates when it powers up still (its light yellow); Redux says to leave it still at least 7 s. It drifts about 0.2 degrees an hour standing still and 0.25 degrees a minute moving, and reads up to 2000 degrees a second over CAN."],
      links: ["wikimems", "wpigyro", "navxcal", "reduxgyro"] },
    accelerometer: { title: "How an accelerometer works", short: "A tiny mass on springs inside the chip lags when it speeds up and sags toward gravity; the chip measures how far it moved.",
      figure: { src: "img/sensor/accelerometer.svg", alt: "A proof mass on springs in a chip: at rest it sags 1 g, speeding up it lags behind, braking it swings ahead, tilted it sags sideways, with two axis readouts", caption: "Speeding up and tilting look the same to it: both push the mass sideways." },
      body: ["Inside a MEMS accelerometer a tiny mass (the proof mass) hangs on springs. Speed the chip up and the mass lags behind, stretching the springs; slow it down and the mass swings ahead. Comb-like fingers on the mass sit between fixed ones, and the chip reads how the gaps change (the capacitance) as how far the mass moved: that is the acceleration.",
        "Gravity pulls on the mass too, so standing still it reads 1 g, pointing up - the support holding it against gravity. In free fall it would read zero. Tip the chip and part of gravity points sideways: that is how it measures tilt (pitch and roll).",
        "Gravity says nothing about which way the robot faces, so an accelerometer can't correct a gyro's heading. Together they make an IMU (inertial measurement unit): the navX on our robots today is one, and so is the Redux Canandgyro planned for 2027 (SystemCore), reading up to 16 g.",
        "On the robot: a sudden spike is a hit - the tool's impact stop watches for one - and a steady sideways reading while still means the robot is tipping. It measures acceleration, not speed: adding it up into a speed drifts even faster than a gyro's heading."],
      links: ["wikiaccel", "reduxgyro"] },
    pull_resistor: { title: "Pull-up and pull-down resistors", short: "A resistor that gently holds an input high (pull-up) or low (pull-down) when nothing else drives it, so a switch has something to switch against.",
      figure: { src: "img/sensor/pull-resistor.svg", alt: "A floating input reading at random; a pull-up circuit and a pull-down circuit, each with a switch closing and opening and the reading changing", caption: "Same switch, opposite readings: a roboRIO pulls up, SystemCore pulls down." },
      body: ["An input pin connected to nothing - <b>floating</b> - picks up stray electrical noise and reads high or low at random. A resistor from the pin to the supply (a <b>pull-up</b>) or to ground (a <b>pull-down</b>) gives it a steady reading when nothing else is connected.",
        "A switch then overrides it: with a pull-up, closing a switch to ground pulls the pin low; with a pull-down, closing a switch to the supply pulls it high. The resistor is large, so only a tiny current flows while the switch is closed.",
        "The two robot controllers differ. A roboRIO's digital inputs have pull-ups inside: wire a switch between signal and ground, and it reads true when open, false when closed. SystemCore's Smart I/O ports (3.3 V) have pull-downs instead: wire a switch between signal and 3.3 V, and it reads false when open, true when closed (WPILib).",
        "So the same switch reads the opposite way on the two, and code written for one reads backwards on the other. WPILib warns that sensors made for the roboRIO's ports may not work on SystemCore's without different wiring.",
        "Some sensors can only pull a line low (an open-collector or open-drain output, like a common break-beam receiver): they need a pull-up to read high. A roboRIO has one; on SystemCore's pull-down ports such a sensor needs its own - check its docs."],
      links: ["wpidio", "wikipull"] },
    limit_switch: { title: "Touch and magnetic limit switches", short: "A switch the mechanism presses, or a magnet sensor it passes. Which way it reads depends on the controller: see pull-up and pull-down resistors.",
      figure: { src: "img/sensor/limit-switch.svg", alt: "A lever switch wired to a roboRIO input with its pull-up resistor: normally open and normally closed, what each reads pressed and not, and a magnetic limit switch seeing a magnet", caption: "Drawn on a roboRIO (pull-up). Wire it normally closed and a broken wire reads as pressed: the safe way to fail." },
      body: ["A limit switch tells the robot a mechanism has reached the end of its travel. A touch switch is pressed by the mechanism; a magnetic one sees a magnet on it go by.",
        "A <b>normally open</b> switch closes when pressed; a <b>normally closed</b> one opens when pressed. On a roboRIO (pull-ups) a normally open switch reads true when free and false when pressed; on SystemCore (pull-downs, the switch wired to 3.3 V) it reads the other way.",
        "WPILib calls normally closed safer: a broken or unplugged wire looks exactly like the switch being pressed, on either controller, so the mechanism stops instead of driving through its limit.",
        "Metal contacts bounce when they close - see contact bounce - so code that counts presses should debounce.",
        "A magnetic limit switch has no contacts to wear or bounce: REV's uses Hall sensors that see either pole of its magnet about 0.4 in (10 mm) away, and pulls its output low when it does."],
      links: ["wpiprox", "wpidio", "revmaglimit"] },
    contact_bounce: { title: "Contact bounce, and debouncing", short: "Metal contacts are springy: one press hits, bounces apart and hits again a few times in a few thousandths of a second, so the input sees several changes.",
      figure: { src: "img/sensor/contact-bounce.svg", alt: "A springy contact blade hitting a fixed contact and bouncing apart three times; beside it, the raw reading flipping seven times and the debounced reading changing once", caption: "One press, seven raw changes; the debounced reading changes once, after it holds steady." },
      body: ["When two metal contacts snap together they don't just stop. They are springy, so they hit, spring apart and hit again, smaller each time, like a dropped ball. It is all over in a few thousandths of a second - far too quick to see or feel.",
        "A person presses once, but the input reads closed, open, closed, open... Code that toggles something on every change - intake on, intake off - may flip it several times and end wherever the bounce stops. Code that counts presses counts too many.",
        "A robot loop reads its inputs once every 20 ms, so it usually misses most of a bounce, but it can still catch one reading mid-bounce. Anything that counts every edge (a counter, or an interrupt) sees all of it.",
        "<b>Debouncing</b> fixes it: only believe a new reading once it has stayed the same for a moment. WPILib's Debouncer does that (for example, a change must last 50 ms), and a command Trigger can debounce too.",
        "Magnetic (Hall) and optical sensors have no metal contacts, so they don't bounce this way. A Hall switch held right at its trigger distance could flicker instead; built-in hysteresis prevents that (REV's magnetic limit switch: about 0.2 in, 5 mm)."],
      links: ["wpidebounce", "wikibounce"] },
    break_beam: { title: "Break-beam sensors", short: "A beam of light across a gap; a game piece breaking it says the piece is there.",
      figure: { src: "img/sensor/break-beam.svg", alt: "An infrared emitter and receiver across a gap; a ball rolls through and breaks the beam, and the output changes", caption: "Beam clear: high. Beam broken: low." },
      body: ["A <b>through-beam</b> sensor has an emitter on one side and a receiver on the other; a piece between them blocks the beam. A <b>retroreflective</b> one has both on one side and a reflector across the gap; a <b>diffuse</b> one sees light bounced off the piece itself.",
        "A common one (Adafruit's 3 mm infrared pair) sees about 10 in (25 cm). Its receiver can only pull its line low (open collector), which it does when the beam is broken: on a roboRIO input (with its pull-up) it reads false when blocked. On SystemCore's pull-down ports it needs its own pull-up - see pull-up and pull-down resistors.",
        "Sunlight can blind an infrared receiver, and shiny or dark pieces change what the reflective kinds see. Aim through-beams across the piece's path where nothing else crosses."],
      links: ["wikiphoto", "adabeam", "wpidio"] },
    time_of_flight: { title: "Time-of-flight distance sensors", short: "It fires a pulse of invisible light and times the echo: distance = speed of light x time / 2.",
      figure: { src: "img/sensor/time-of-flight.svg", alt: "A light pulse leaving the sensor, reaching a target and coming back while a timer counts; distance is the speed of light times the time, halved", caption: "Light is fast: 3.3 ft (1 m) away is a round trip of under 7 billionths of a second." },
      body: ["The sensor sends a short pulse of infrared laser light and measures how long until it comes back. The light went there and back, so the distance is the speed of light times the time, divided by 2.",
        "The light is fast, so the chip times it to billionths of a second. Bright light and dark targets shorten the range: ST's VL53L1X chip reaches about 11.8 ft (360 cm) on a white target in the dark but about 29 in (73 cm) in strong light.",
        "In FRC: Grapple's LaserCAN reaches up to about 13 ft (4 m), over CAN at 10-50 Hz. CTRE's CANrange reads about 0.4 in to 9.8 ft (1-300 cm), over CAN at up to 100 Hz, and can stand in for a beam break or limit switch. Playing With Fusion's reaches up to about 13 ft (4 m), over CAN at 50 Hz, and REV's 2m Distance Sensor about 2 in to 6.6 ft (5-200 cm), over I2C.",
        "Its beam spreads into a cone (a field of view), so mount it where the cone sees only the target, not the floor or the robot's own frame."],
      links: ["wikitof", "canrange", "revdist"] },
    current_sensing: { title: "How current and voltage are sensed", short: "Current: the tiny voltage across a very small resistor in the path. Voltage: two resistors scale it down to what a converter chip can read. Both end as numbers from an ADC.",
      figures: [{ src: "img/power/sense-current.svg", alt: "Current through a tiny shunt resistor makes a small voltage, an amplifier makes it bigger, and an ADC turns it into a number of amps", caption: "Current: V = I x R across a very small resistor, amplified, then counted." },
        { src: "img/power/sense-voltage.svg", alt: "A battery feeding a motor sags from 12.8 V to 9 V; two resistors divide it by 4 so the ADC never sees more than 3.3 V, and the code multiplies by 4 again", caption: "Voltage: two resistors scale it under the ADC's 3.3 V; the code scales it back." }],
      body: ["Chips can only measure voltages, and only small ones, with an <b>ADC</b> (analog-to-digital converter) that turns a voltage into a number in steps - more bits, finer steps. Everything else is about turning what you want to know into a small voltage.",
        "<b>Current:</b> put a tiny resistor (a shunt, thousandths of an ohm) in the path. By Ohm's law the voltage across it is the current times its resistance: 40 A through 0.001 ohm is just 0.04 V. A current-sense amplifier makes that bigger, and the ADC reads it. The other way is a Hall-effect sensor that feels the current's magnetic field, with nothing in the path. REV doesn't say which its parts use.",
        "The PDH reports each big channel 0-127.9 A in 0.125 A steps and each small one 0-31.94 A in 0.0625 A steps (REV doesn't say how it senses them). A SPARK senses the current in its motor's phases, so its current limit limits the motor's current - not what the PDH sees, which below full output is less (see battery-side current).",
        "<b>Voltage:</b> a battery's 13 V is too much for an ADC's input, so two resistors in series - a voltage divider - scale it down first (the output is the input times R2 / (R1 + R2)), and the code multiplies the reading back up.",
        "That is how the robot controller (roboRIO or SystemCore), the PDH and each SPARK report the battery voltage they see. Each sees it after its own wires and joints, so under load they read a little differently - the gaps are the power path's losses."],
      links: ["revpdh", "wikicurrent", "wikidivider"] },
    apriltag_detect: { title: "How a camera finds a tag", short: "It finds the tag's black square, reads its pattern of squares, and from where the four corners land in the picture works out where the camera must be.",
      figure: { src: "img/lesson/apriltag_detect.svg", alt: "In a camera picture of an AprilTag, the black square is outlined, its four corners are marked, the 6 by 6 squares inside are read row by row for the tag's number, and lines from the corners lead back to the camera.", caption: "Find the black square, read its 6 by 6 squares, and use the four corners." },
      body: ["The camera's picture goes to gray, gets smaller to save time, and is split into black and white; the processor looks for four-sided shapes, then reads the grid of squares inside each (6 by 6 in FRC's tag family) to get the tag's number.",
        "Knowing the tag's real size and the camera's lens (its calibration), the four corners' places in the picture say where the camera is relative to the tag. Two different poses can put the corners in almost the same spots - <b>ambiguity</b>: PhotonVision suggests ignoring single tags with ambiguity over 0.2.",
        "Seeing several tags at once (MultiTag) removes it, using where every tag is on the field - so the field layout must be accurate (see Surveying the field's tags).",
        "Keep exposure as low as the picture allows: a blurred tag is a wrong tag. Global-shutter cameras take the whole picture at one instant; rolling-shutter ones scan it row by row, which skews a moving tag."],
      links: ["wpiapriltag", "pv3d", "pvmultitag"] },
    pathplanner_model: { title: "PathPlanner's copy of the robot", short: "PathPlanner plans every auto from its own description of the robot. If it describes a different robot, the paths ask for things this one can't do.",
      figure: { src: "img/lesson/pathplanner_model.svg", alt: "PathPlanner's file and the robot code list the same robot details, but the gearing was changed only in the code; on the path below, the real robot falls behind where the path wants it, and an orange error gap grows while the path controller chases it.", caption: "PathPlanner plans from its own copy of the robot; nothing keeps it in step with the code." },
      body: ["To plan a path, PathPlanner works out how fast each wheel can speed up and how fast the robot can turn: from the motor, the gearing, the wheel size, the module positions, the current limit, the mass and the moment of inertia. It keeps all of that in its own file, not in the code.",
        "Nothing keeps the two in step. Change the gearing in YAGSL and forget PathPlanner, and every auto is planned for the old robot: the robot falls behind the path, and the path controller chases the error.",
        "The same goes for names: an auto that calls a named command the code never registered just skips that step, with only a console warning."] },
    moment_of_inertia: { title: "Moment of inertia", short: "Mass says how hard a robot is to push; moment of inertia says how hard it is to turn. Weight far from the center (bumpers, battery) counts much more than weight near it.",
      figure: { src: "img/lesson/moment_of_inertia.svg", alt: "Two robots seen from above get the same twist: the one with its weights near the center spins up quickly and turns a full circle, while the one with the same weights out at the bumpers spins up slowly and turns much less.", caption: "Weight far from the center makes a robot much harder to start and stop turning." },
      body: ["Turning, every bit of the robot moves in a circle. A pound at the bumper moves fast and takes a lot to speed up; a pound at the center barely moves. Moment of inertia adds that up: mass times distance squared, in lb·in² here (PathPlanner and the files keep kg·m²).",
        "PathPlanner needs it to know how quickly the robot can start and stop rotating. Too small and autos ask for turns the robot can't make; too big and they turn timidly.",
        "It can't be weighed, so the tool measures it: spinning in place with every wheel along its circle, the voltage needed to speed up the spin (angular kA) against the voltage needed to speed up a straight push (linear kA) gives it, with the mass and the module radius: MOI = mass x radius x kA(turning) / kA(straight)."] },
    camera_mount: { title: "Where the camera sits", short: "Vision turns a tag in the picture into a robot pose through one fixed transform: robot center to camera lens. If that is wrong, every vision pose is wrong by the same amount, or worse.",
      figure: { src: "img/lesson/camera_mount.svg", alt: "From above and from the side, orange measurements show where the camera sits from the robot center, forward, sideways and up, and its view swings to the angle and tilt it points at; below, a ray 1° off lands about 2 in away at 10 ft and nearly 3 in at 13 ft.", caption: "Where the camera sits and which way it points; an angle error grows with distance." },
      body: ["The camera knows where the tag is relative to itself. The field layout knows where the tag is on the field. Chaining them gives where the camera is on the field, and the mount takes that back to the robot's center.",
        "A position error moves every pose by the same distance. An angle error is worse: it grows with distance, about 2 in per 10 ft for each degree, so a tag 13 ft away puts the pose nearly 3 in off for one degree of tilt the code doesn't know about.",
        "Measuring the mount with a tape is hard - where exactly is the center of a lens, and how much is it tilted? A tag on a wall at a measured spot gives the answer from the camera itself, and doing it from several spots shows how well the tape measurements agree."] },
    field_survey: { title: "Surveying the field's tags", short: "Localization trusts every AprilTag to be exactly where the official layout says. People hang them, so measure where they really are.",
      figure: { src: "img/lesson/field_survey.svg", alt: "A camera frame slides along a wall of four tags, linking each pair it sees; the group is fitted onto the dashed official spots, orange lines show how far each tag is off, and only the tag that moved outside its noise circle is updated.", caption: "Tags seen together are tied into a group and fitted to the official layout; only real moves change." },
      body: ["Two tags in the same camera frame fix where they sit relative to each other, whatever the robot's own position. Many frames tie whole groups of tags together; each group is then fitted onto the official layout, and what is left over is how far each tag really is from its place.",
        "Every measurement has noise, so a tag is only changed when it moved by clearly more than its own uncertainty - three times it, and its uncertainty is never taken as under about 0.3 in, so at least about 0.8 in. Noise must never move a tag.",
        "Anything more than about 12 in off is refused: that is a misread or a tag on the wrong bracket, not something to copy into the robot. And a whole structure moved as one piece looks right this way: its tags still agree with each other."] },
    battery_current: { title: "Battery-side current", short: "The PDH measures the current a controller takes from the battery. Below full speed that is much less than the current in the motor.",
      figure: { src: "img/lesson/battery_current.svg", alt: "A controller at 25% output, drawn as a switch, connects the motor to the battery a quarter of the time while the motor's current keeps circulating through the controller the rest of the time, and scrolling graphs show 20 A pulses from the battery averaging 5 A against a steady 20 A in the motor.", caption: "Battery current = motor current × output: 20 A × 25% = 5 A at the PDH port." },
      body: ["A motor controller is a fast switch. At 25% output it connects the motor to the battery a quarter of the time; the rest of the time the motor's current keeps circulating through the controller, not the battery.",
        "Power in equals power out (minus a little heat), so battery current = motor current x output fraction. A drive motor pulling 20 A at 25% output takes only about 5 A from its PDH port.",
        "That is why the PDH port finder looks for which channel <i>rises</i>, not for the motor's own number, and why a motor stalled at low output can be hot while its breaker never notices."] },
    wiggle_test: { title: "The wiggle test", short: "With the robot on and disabled, gently move each cable and plug in turn while a tool watches for errors. The step that makes something happen is where the bad connection is.",
      figure: { src: "img/lesson/wiggle_test.svg", alt: "With the robot on and disabled, each CAN plug from the roboRIO or SystemCore past three SPARKs is wiggled in turn while an error chart is drawn, and steps 1, 2 and 4 stay quiet but wiggling plug 3 makes the two SPARKs past it drop off the bus and the errors spike, marking the bad connection.", caption: "Wiggle one plug at a time; the step that makes errors is the bad connection." },
      body: ["Loose plugs and cracked wires usually work fine when nothing moves, and fail when the robot hits something. Wiggling recreates that one place at a time.",
        "The tool watches every controller (did it drop off the bus, reboot, or see its supply dip?) and the CAN bus's error counters. Because the counters recover within milliseconds, the robot counts every loop that saw an error, so a glitch too short for a person to notice still shows.",
        "Go in order along the CAN chain, then each controller's power leads, then the main power. Keep hands out while the robot is enabled."], links: ["frcconn"] },
    after_match: { title: "After the match: reading the logs for what to fix", short: "The robot records what went wrong in every match. Read the last several together: what is new, what is getting worse, what comes every match. Each issue's evidence says where it came from; its causes are listed most likely first.",
      body: ["<b>Start from what the robot recorded, not a guess.</b> Match checks, Post-flight, <b>After the match</b> reads the robot's last matches: its own match logs (brownouts, CAN dropouts, controllers that rebooted, breakers, the motor guard, the robot's swerve checks, long loops), Build quality's measurements from the same logs (wiring resistance, flickers, dropouts after hits, drag, heat), and this laptop's Driver Station log for each match (the link to the robot).",
        "<b>Getting the logs.</b> Sloth Tune's robot library writes a log every match, to a USB stick in the roboRIO or else to a roboRIO 2's SD card. When the robot is back, connected and disabled, Sloth Tune signs in to it the way AdvantageScope downloads logs and copies the newest ones it doesn't have yet. Never while the robot is enabled.",
        "<b>One match is a hint; several are a pattern.</b> Each issue shows a small box for every match, oldest to newest, with how many times it happened. Its trend word reads them: <b>New</b> (only in the last match: what changed?), <b>Getting worse</b> (more often lately: something working loose or wearing), <b>Every match</b> (built in: fix it properly), <b>Again</b>, <b>Getting better</b> (less often lately: did a fix work?), <b>Once</b>, and <b>Gone lately</b> (not in the last two: fixed, or waiting).",
        "<b>Trends: the numbers, not just the faults.</b> A crimp going bad shows as its wiring's resistance creeping up long before the motor cuts out. Trends follows the robot's numbers match by match (the lowest battery voltage, CAN errors a minute, long loops, hits and jams) and each motor's wiring resistance, how much harder it works than the same motors on the other modules, and how hot it got. Each says Worse, Better or Steady: the newest match against the middle of the ones before it.",
        "<b>Hits and jams: damage that happened at one moment.</b> A hard hit is the robot losing speed in an instant without the driver asking for it; a jam is a mechanism or steering motor powered and pulling current but not turning. When something goes wrong within 5 seconds after one (a motor drops off the CAN bus, a controller reboots, a breaker trips, a module starts steering wrong), it is marked <b>Damage?</b> and named: look first at what was hit.",
        "<b>Check the evidence.</b> Every line says which match, when in it (auto or teleop, seconds in), what was seen, and which file it came from: the match log, the Driver Station log, or Build quality. If the evidence doesn't match what the drive team felt, say so in the notes.",
        "<b>Then the causes, most likely first.</b> Common causes first, then less common, then rare: check the cheap, likely ones before taking the robot apart. Each has its check (how to tell) and its fix. Where to look comes from the robot's wiring map: the PDH port, the CAN plug before the first device that dropped.",
        "<b>What the logs can't see.</b> A loose bolt with no electrical sign, worn tread, a cracked plate: the Post-flight list's look-and-touch checks are still a person's. A clean report is not a clean robot."],
      credit: "Method: Sloth Tune's own (decision 310), built on its match summary, Build quality and Driver Station log readers.",
      links: [] },
    build_quality: { title: "How the robot's records show how it's built", short: "A loose crimp, a cable with no strain relief or a bolt backing out rarely fails at once: it leaves marks in what the robot records, match after match. Troubleshoot's Build quality reads them.",
      figure: { src: "img/lesson/build_quality.svg", alt: "Left, four bars for the four drive motors' power wiring: three lose about 20 milliohms, one loses 80 and is marked: a loose joint. Right, a match timeline with a hit marked at 34 seconds and, a moment later, a motor dropping off the CAN bus and rebooting, marked: a plug with no strain relief.", caption: "Compare a part with its twins, and look at what follows a hit." },
      body: ["Robots are built fast, and the same few things fail over and over: crimps that hold by the insulation, WAGO levers not fully closed, plugs with no strain relief, CAN wires rubbing on the frame, bolts with no thread-locker. Each of those works on the bench and fails when the robot is hit or shakes.",
        "The robot already records what gives them away. Each motor's supply voltage against the PDH's, per amp, is the resistance of its power wiring: a good feed loses about 20 milliohms, a bad joint two to four times that. A supply that dips for an instant while the PDH holds is a connection that opens. A device that drops off the CAN bus or reboots a moment after a hit is a plug or lead that moved. CAN errors that come only while the robot moves are a CAN wire that moves.",
        "Mechanical looseness shows too. Four swerve modules are twins: one drawing more current than the others at the same speed, or running hotter, is rubbing or binding. Slack in the gears that grows from one session to the next (see Backlash) is a bolt, set screw or pulley working loose.",
        "Each finding says what was seen, what it usually means, what to check and where. One log is a hint; the same mark in several logs is a pattern. And logs can't see everything: thread-locker, a frayed wire or a cracked part still need eyes and hands."], links: ["frcconn"] },
    motion_profile: { title: "Motion profile", short: "Instead of jumping the setpoint, move it smoothly along a planned path of position, speed and acceleration.",
      figure: { src: "img/lesson/motion_profile.svg", alt: "A gray dashed step setpoint jumps straight from start to target, while a blue dashed profile setpoint slides there smoothly along an S; markers on two rails jump and glide to match.", caption: "A step says be there now; a profile slides the setpoint there smoothly." },
      body: ["A step asks for the impossible: be there now. A profile asks for something the mechanism can actually do: speed up at a set rate, cruise, slow down. Feedback then only has to follow, so it can be stiffer without overshoot, and current spikes vanish.",
        "This is 'second order' control: the plan limits both velocity and acceleration. Do it after the first-order loops (feedforward and PID) work - a profile on top of a badly tuned loop just hides the problem.",
        "The two common shapes are the trapezoid (acceleration switches on and off) and the S-curve (acceleration ramps, limiting jerk). For FRC motors the trapezoid is almost always enough."], links: ["trap", "profiled", "cefrc"] },
    trapezoid_profile: { title: "Trapezoidal profile", trainer: "profiles", short: "Speed up at max acceleration, cruise at max velocity, slow down at max acceleration. On a speed-time graph it's a trapezoid.",
      figure: { src: "img/lesson/trapezoid_profile.svg", alt: "The setpoint's speed ramps up, holds flat, and ramps down in a trapezoid while its position, drawn below, follows an S; an inset shows a short move making a triangle.", caption: "Speed: up, cruise, down, a trapezoid. Position: an S." },
      body: ["WPILib's TrapezoidProfile takes Constraints (max velocity, max acceleration) and gives the setpoint state at each time step. Short moves never reach cruise speed and make a triangle instead.",
        "WPILib's examples calculate each step from the previous setpoint, not the measurement, so the plan stays smooth.",
        "A trapezoid changes acceleration instantly: full on, zero, full reverse. An S-curve ramps the acceleration instead. How fast acceleration changes is jerk: a trapezoid's is unlimited at each corner, an S-curve's capped. Sudden jerk shakes a long or springy mechanism.",
        "Controls Engineering in FRC's verdict for FRC: S-curves are rarely needed. A motor's speed answers voltage almost at once (its coil lags by microseconds), so feedforward follows a trapezoid's corners almost exactly. Smooth it only if an arm visibly wobbles at the end of a move."], links: ["trap", "cefrc"] },
    cruise_velocity: { title: "Cruise velocity", short: "The top speed of the profile's flat middle. Keep it well below what the mechanism can really do: the tool plans about two-thirds of free speed.",
      figure: { src: "img/lesson/cruise_velocity.svg", alt: "Two speed graphs: on the left the profile's flat top sits at about 64% of free speed and the measured speed keeps up; on the right the flat top is above free speed and the measured speed falls short, a red gap.", caption: "Cruise velocity is the flat top: the tool plans about 64% of free speed, leaving the rest for feedback." },
      body: ["If the cruise velocity is above what the motor can reach, the profile asks for the impossible and the loop saturates again.",
        "The tool plans with 80% of the volts and cruises at 80% of the top speed those volts give: about 64% of free speed, a little less with friction or gravity to hold (see MAXMotion's limits from the model). The rest is kept for feedback to catch up. In MAXMotion it is in RPM, scaled by the velocity conversion factor."], links: ["mmpos"] },
    max_acceleration: { title: "Max acceleration", short: "How fast the profile speeds up and slows down. Too high and you are back to saturation and current spikes.",
      figure: { src: "img/lesson/max_acceleration.svg", alt: "Two speed graphs with the profile's slopes highlighted: gentle slopes on the left that the measured speed follows, steep slopes on the right that it cannot follow, leaving red gaps.", caption: "Max acceleration is the slope: too steep and the motor saturates." },
      body: ["The current limit, and the volts left once it is moving, set the real maximum acceleration. Measure it (kA tells you), then use a margin. In MAXMotion it is in RPM per second, scaled by the conversion factor."], links: ["mmpos"] },
    ff_uses_setpoint: { title: "Feedforward uses the setpoint", short: "Feed the profile's planned speed and acceleration to the feedforward - not the measured ones.",
      figure: { src: "img/lesson/ff_uses_setpoint.svg", alt: "A clean dashed planned speed and a wobbly, late measured speed are drawn; in the diagram below only the plan feeds the feedforward (check mark), the measured speed is crossed out, and feedforward plus feedback makes the volts.", caption: "Feedforward reads the plan's speed: exact and on time, not noisy and late." },
      body: ["WPILib's examples add feedforward and feedback, computing feedforward from the setpoint. Measured values are noisy and late; the plan is exact and on time.",
        "The model-based feedforward looks one step ahead: what voltage turns this setpoint into the next one? When the setpoint isn't changing, that is just the voltage to hold it. YAGSL handing WPILib's feedforward both this loop's and the next loop's speed is the same idea."], links: ["combine", "cefrc"] },
    maxmotion_position: { title: "MAXMotion position", short: "REV's profile, run inside the SPARK: a trapezoid toward the target whose setpoint steps every 10 ms, followed by a 1 kHz PID.",
      figure: { src: "img/lesson/maxmotion_position.svg", alt: "Your code on the roboRIO or SystemCore sends the target to the SPARK, which plans a trapezoid (its setpoint stepping every 10 ms) and follows it with a 1 kHz PID while the mechanism slides to the target.", caption: "The SPARK plans the trapezoid and follows it itself: its setpoint steps every 10 ms, a 1 kHz PID." },
      body: ["Set cruise velocity, max acceleration and an allowed profile error, then command kMAXMotionPositionControl. The SPARK can add kS, kV, kA and gravity (kG for an elevator, kCos for an arm) itself. REV warns: coming from Smart Motion, retune PID from scratch. In REVLib 2026 the only profile shape is trapezoidal.",
        "MAXMotion offers only the trapezoid shape, and per Controls Engineering in FRC that is fine for FRC. If an arm wobbles when a move ends, lower the maximum acceleration first."], links: ["mmpos", "cefrc"] },
    maxmotion_velocity: { title: "MAXMotion velocity", short: "REV's acceleration-limited speed control inside the SPARK: it ramps to a new speed at your max acceleration.",
      figure: { src: "img/lesson/maxmotion_velocity.svg", alt: "You ask for a new speed in one jump, but the SPARK's dashed setpoint ramps up to it and back down at the max acceleration, and a flywheel spins up and down with the measured speed.", caption: "Ask for a new speed; the SPARK ramps there at your max acceleration." },
      body: ["For flywheels and rollers: smoother spin-up, less current, more consistent shots. It runs continuously, so never use it on something with hard stops. For a drivetrain, limiting each wheel separately can bend the robot's path while accelerating; a chassis-level limiter keeps the wheels in step."], links: ["mmvel"] },
    allowed_profile_error: { title: "Allowed profile error", short: "If the mechanism gets this far off the plan (behind or ahead), MAXMotion re-plans from where it really is.",
      figure: { src: "img/lesson/allowed_profile_error.svg", alt: "The measured position falls behind the dashed plan until it reaches the edge of a shaded band, the allowed profile error; there MAXMotion re-plans, starting a new plan from where the mechanism really is.", caption: "Get this far off the plan and MAXMotion re-plans from where it really is." },
      body: ["Small: re-plans often, consistent motion, harder to see a bad tune. Large: shows the tune honestly but can lurch when it finally re-plans."], links: ["mmpos"] },
    profiled_pid: { title: "ProfiledPIDController", short: "WPILib's PID with a built-in trapezoid: you give a goal, it follows the moving setpoint.",
      figure: { src: "img/lesson/profiled_pid.svg", alt: "A fixed dotted goal line sits at the top while the dashed setpoint moves along an S toward it and the measured position chases the moving setpoint, with a red bar showing the gap.", caption: "You set the goal; the PID chases the moving setpoint toward it." },
      body: ["The goal is where you want to end up; getSetpoint() is where the plan says to be now - feed its velocity to the feedforward. It runs on the robot controller (roboRIO or SystemCore) once every 20 ms loop, so it suits slower mechanisms better than a 1 kHz steering loop."], links: ["profiled"] },

    // ---------------------------------------------------------------- CAN in depth
    can_frame: { title: "A CAN message", short: "An ID that says who sent it and what it is, up to 8 bytes of data, and a checksum. Every device hears every message and keeps the ones it wants.",
      figure: { src: "img/lesson/can_frame.svg", alt: "A CAN message drawn as a strip of ID, length, up to 8 bytes of data, a 15-bit CRC checksum and an ack bit is sent bit by bit from left to right, a listener sets the ack bit, and on the bus below the roboRIO or SystemCore keeps it because it listens for that ID while another SPARK ignores it.", caption: "ID, length, up to 8 bytes, checksum, ack: a broadcast each device keeps or ignores." },
      body: ["CAN sends bits as a voltage <i>difference</i> between two wires: CAN-H up and CAN-L down for a 0, both resting for a 1. Twisting the two wires together makes motor noise push both the same way, so the difference doesn't change - that is why CAN survives a robot full of motors.",
        "A message (a <b>frame</b>) is: the ID, the length, up to 8 bytes of data, a 15-bit checksum (CRC) so a garbled message is thrown away and sent again automatically, and an acknowledge bit that any listener sets to say it heard a good message. FRC's bus runs at 1 megabit a second: a full message takes about 0.13 ms.",
        "Nobody addresses a message to anyone. A SPARK's status message goes to the whole bus; the robot controller keeps it because REVLib told it to listen for that ID. That is a <i>broadcast</i> network, like a group chat, not a phone call."],
      links: ["canwiki", "candevs", "frccan"] },
    can_arbitration: { title: "Who talks first (arbitration)", short: "When two devices start at once, the lower ID wins and its message arrives undamaged: a 0 bit on the wire always beats a 1.",
      figure: { src: "img/lesson/can_arbitration.svg", alt: "The heartbeat from the roboRIO or SystemCore (device type 1) and a SPARK's status (type 2) send their IDs bit by bit at the same moment, match for three bits, and on the fourth the SPARK sends a 1 but hears the wire's 0, so it stops to try again after while the heartbeat carries on undamaged.", caption: "A 0 always beats a 1, so the lower ID wins and nothing is lost." },
      body: ["A 0 is <b>dominant</b>: one device driving the wires apart beats any number leaving them at rest. Each sender listens to the wire as it sends its ID; the moment it sends a 1 but hears a 0, it knows someone with a lower ID is talking, stops, and tries again after.",
        "So nothing is lost and no time is wasted: the most important (lowest) ID always gets through first. FRC puts the device type at the front of the ID, so the robot controller's heartbeat (type 1) beats every motor controller (type 2) to the wire.",
        "The catch: when the bus is busy, the high IDs wait. A bus near full makes some devices' messages late - see <span class=\"term\" tabindex=\"0\" data-learn=\"can_load\">CAN bus load</span>."],
      links: ["canwiki"] },
    frc_can_id: { title: "FRC's CAN ID", short: "FRC splits the 29-bit ID into device type, manufacturer, which message, and device number. The \"CAN ID\" you set on a SPARK is just the device number.",
      figure: { src: "img/lesson/frc_can_id.svg", alt: "A strip of 29 cells split into device type (5 bits), manufacturer (8), which message (10) and device number (6), filled in for a SPARK at number 5 sending its status 0, with a highlight stepping through the parts and stopping on the device number, the only part you set as a SPARK's CAN ID.", caption: "The “CAN ID” you set on a SPARK is only the device number, the last 6 bits." },
      body: ["From the front (most important) end: <b>device type</b>, 5 bits (2 is a motor controller, 4 a gyro, 8 power distribution, 9 pneumatics); <b>manufacturer</b>, 8 bits (1 NI, 4 CTRE, 5 REV, 11 Playing With Fusion, 14 Redux); which message it is, 10 bits (FRC calls this the API; here it just means the message's number: a SPARK's status 0, a setpoint); and <b>device number</b>, 6 bits (0 to 63).",
        "That is why a REV motor controller and a CTRE motor controller can both be number 5, and why a SPARK and the PDH can share a number: their types or makers differ. Two SPARKs at the same number collide - both answer to the same messages, and the robot sees one device behaving strangely.",
        "Most devices ship as number 0 (the REV PH and PDH as 1). Give every device its own number before it goes on the robot. Number 63 is usually kept for messages to every device of that kind."],
      links: ["canaddr", "canwiki"] },
    can_heartbeat: { title: "The robot's heartbeat", short: "Every 20 ms the robot controller broadcasts a heartbeat that says enabled or not. A motor controller that misses it for 100 ms stops itself.",
      figure: { src: "img/lesson/can_heartbeat.svg", alt: "Slowed down, the roboRIO or SystemCore sends a heartbeat dot down the CAN cable every 20 ms past three SPARKs whose timers reset each time one arrives, and when the cable breaks after the first SPARK the two past the break hear nothing for 100 ms and stop their motors while the first keeps running.", caption: "No heartbeat for 100 ms and a motor controller stops itself; a break stops only the ones past it." },
      body: ["The universal heartbeat carries the match time and number, the alliance color, autonomous or teleop, and the one bit that matters most: whether motors may run.",
        "If it stops arriving - the robot program froze, the robot controller rebooted, or a CAN cable broke - each motor controller that stops hearing it acts as if the robot was disabled within a tenth of a second. A broken cable stops only the controllers past the break. That is a safety rule, and also why a cable fault looks like a motor that randomly stops.",
        "The tool's wiring map uses the same idea: a controller it stops hearing is drawn missing, and everything past one break in the chain goes missing together."],
      links: ["canaddr"] },
    can_load: { title: "CAN bus load", short: "1 Mbit/s carries about 7,500 full-size messages a second. Every controller's status messages add up; past about 80% busy, messages start arriving late.",
      figure: { src: "img/lesson/can_load.svg", alt: "Twenty SPARK tiles light one by one, each adding about 2.7% to a bus-busy bar until twenty fill about 54%, then more messages push the bar past a line at about 80% where messages start arriving late.", caption: "Each swerve SPARK uses about 2.7% of the bus; past about 80% busy, messages arrive late." },
      body: ["A swerve SPARK under YAGSL sends at least its applied output every 10 ms, its faults every 20 ms and its encoder position every 20 ms: about 200 messages a second, about 2.7% of the bus. Twenty like that is over half the bus, about 54%. The Driver Station shows the bus's use as CAN utilization.",
        "When the bus is nearly full, arbitration (who talks first: the lower ID) makes the higher IDs wait: their data arrives late and jittery. Waiting is not an error. Errors come from the wires: a loose plug, a bad terminator, noise. A controller that sees too many goes <b>bus-off</b>: it stops talking for a moment, then rejoins. A busy bus makes a weak spot show sooner, which is why the load test runs it busy.",
        "The CAN load test runs the bus busy on purpose and counts errors. A measuring run speeds up just the motors it measures (to every 10 ms) and puts them back after."],
      links: ["candevs", "frccan", "yagslflex"] },
    can_fd: { title: "CAN FD and more buses", short: "CAN FD sends the data part of a message faster and up to 64 bytes at a time. FD needs every device on that bus to speak FD.",
      figure: { src: "img/lesson/can_fd.svg", alt: "On one time line a classic CAN message carries up to 8 bytes while a CAN FD message sends its ID at the same speed and then up to 64 bytes at a faster bit rate, and below, every device on an FD bus speaks FD while SystemCore has five CAN buses of its own, each able to run FD.", caption: "Same arbitration, then faster data and up to 64 bytes; every device on that bus must speak FD." },
      body: ["CAN FD (flexible data rate) keeps the same arbitration (the lower ID talks first) as classic CAN, then switches to a faster bit rate for the data, and allows up to 64 bytes instead of 8. Every device on an FD bus must support FD.",
        "SystemCore, the 2027 robot controller, has five CAN buses of its own, each able to run FD, with a 120 ohm terminator built in (Limelight's alpha spec sheet; check the SystemCore docs before counting on it). CTRE's CANivore (an FD bus over USB) runs on SystemCore in WPILib's alpha testing; whether it is legal in 2027 is the 2027 game manual's to say. More buses split the load: the drivetrain on one, mechanisms on another.",
        "Our 2027 buses will still run classic CAN: the Canandgyro speaks CAN 2.0B and not FD (Redux), and REV documents no CAN FD for the SPARK MAX or Flex, so any bus carrying them stays classic. FD only helps on a bus where every device speaks it.",
        "The wiring map supports several buses: each has a name, a cable color and its own two terminators."],
      links: ["canwiki", "candevs", "reduxgyro", "syscorespec"] },

    // ---------------------------------------------------------------- the network and NetworkTables
    robot_network: { title: "The robot's network", short: "The radio makes a small network: the robot controller at 10.TE.AM.2 and the Driver Station, dashboards, coprocessors and this laptop on it.",
      figures: [{ src: "img/lesson/robot_network.svg", alt: "The radio in the middle of the robot's network, wired to the robot controller (roboRIO or SystemCore) at 10.17.45.2 and a coprocessor, with the Driver Station laptop and this laptop connected to it, while messages pass through the radio from one to another.", caption: "Team 1745 is 10.17.45.x: robot controller .2, radio .1, laptops get theirs automatically." },
        Y27.team],
      body: ["Your team number sets the addresses: team 1745 is 10.17.45.x. The robot controller is at .2 (a roboRIO also answers to roboRIO-1745-FRC.local, a 2027 SystemCore to robot.local), the radio at .1, and the laptops get addresses automatically: from the radio at home and in the pits (.200 to .219), from the field on the field (.20 to .199).",
        "A laptop on the robot's network and the internet at once (Wi-Fi plus a cable, or a VPN) has to choose which network each message goes to. Get that wrong and the tool can't reach the robot, or the internet stops. Check the networks reads it all and says what to fix.",
        "Everything on this network talks with IP: the Driver Station's control packets, NetworkTables, camera streams and this tool."],
      links: ["netbasics", "netip", "frcradio"] },
    team_numbers: { title: "One team number, everywhere", short: "The team number is the robot's address, so it must be the same in the robot code, the Driver Station, the robot controller and the radio. One different and that link finds nothing.",
      figure: { src: "img/lesson/team_numbers.svg", alt: "Five boxes all holding team 1745: the robot code in VS Code, the Driver Station's Setup tab, the radio at 10.17.45.1, the robot controller named roboRIO-1745-FRC at 10.17.45.2, and a laptop given 10.17.45.200 by the radio. Arrows show the deploy and the Driver Station finding the controller. Below: the team number is the address, 10.TE.AM.x.", caption: "Team 1745 is 10.17.45.x everywhere: one different number and its arrow finds nothing.",
        credit: `Drawn for Sloth Tune from WPILib's <a href="${"https://docs.wpilib.org/en/stable/docs/networking/networking-introduction/ip-configurations.html"}" target="_blank" rel="noopener">IP Configurations</a> page (CC BY 4.0).` },
      body: ["<b>The team number is the address.</b> Team 1745's robot network is 10.17.45.x: the last two digits, and the rest. 254 is 10.2.54.x, 12345 is 10.123.45.x. The radio is 10.TE.AM.1 and the roboRIO 10.TE.AM.2. A laptop gets its address from the radio at home and in the pits (10.TE.AM.200 to .219), and from the field's network on the field (.20 to .199). (WPILib, IP Configurations.)",
        "<b>Where it is set, and how:</b>",
        "<b>1. The robot code.</b> In WPILib VS Code press Ctrl+Shift+P and run <b>WPILib: Set Team Number</b>, which \"is used to modify the team number associated with a project\" (WPILib, WPILib Commands in Visual Studio Code). The project keeps it in <code>.wpilib/wpilib_preferences.json</code>, as <code>teamNumber</code>; deploys look for that team's roboRIO.",
        "<b>2. The Driver Station.</b> NI's Driver Station: \"click the Setup tab then enter your team number in the team number box\" (WPILib, FRC Driver Station Powered by NI LabVIEW). The 2027 FIRST Driver Station keeps it in its Settings tab. Wrong here: the Driver Station looks for another team's robot and never connects.",
        "<b>3. The robot controller.</b> A roboRIO is named roboRIO-TEAM-FRC. The roboRIO Imaging Tool sets the number while it images a roboRIO 1; WPILib's roboRIO Team Number Setter, or Utilities here, sets it any time over USB. Either way it takes effect after a reboot (WPILib, roboRIO Team Number Setter; Imaging your roboRIO 1).",
        "<b>4. The radio.</b> Programmed with the team number, it is 10.TE.AM.1, hands out the team's addresses, and broadcasts the team's networks (Programming the radio). At an event the Vivid-Hosting Radio Kiosk programs it (Vivid-Hosting, Programming Your Radio At Home).",
        "<b>5. Sloth Tune's Team box.</b> It fills in from the robot code; Connect looks for that team's robot first.",
        "Utilities, <b>Read them all</b>, reads every one side by side (the robot code, the Driver Station, the controller over USB or the network, the radio, and the network this laptop is on) and names the ones that differ."],
      credit: "Sources: WPILib documentation (IP Configurations; WPILib Commands in Visual Studio Code; FRC Driver Station Powered by NI LabVIEW; roboRIO Team Number Setter; Imaging your roboRIO 1), CC BY 4.0; Vivid-Hosting's FRC radio documentation.",
      links: ["netip", "vscodecmds", "dsni", "rioteam", "radioprog", "vividhome"] },
    roborio_team: { title: "Setting a roboRIO's team number", short: "WPILib's roboRIO Team Number Setter, and Utilities here, sign in to the roboRIO over USB and rename it roboRIO-TEAM-FRC. It takes effect after a reboot.",
      figure: { src: "img/parts/roborio-2.svg", alt: "A roboRIO 2.0 seen from above, its ports along the edges.", caption: "A roboRIO 2.0.",
        credit: `From <a href="https://github.com/stefacep/FRC-Control-System-Diagrams" target="_blank" rel="noopener">FRC Control System Diagrams</a> by FRC Team 3161, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>.` },
      body: ["A roboRIO keeps its team in its name, <b>roboRIO-TEAM-FRC</b>, and is 10.TE.AM.2 on the robot's network (WPILib, IP Configurations).",
        "<b>Plug in its USB cable.</b> WPILib: \"Connect to the roboRIO over USB to use the tool, as this is the simplest method when the team number hasn't been set.\" Over USB it answers at 172.22.11.2.",
        "<b>Then:</b> Utilities, Read them all, type the team in the Robot controller box, <b>Set team number</b>, and reboot it: the new number takes effect after the reboot (WPILib, roboRIO Team Number Setter). Sloth Tune sends the same commands as WPILib's own tool (its source, allwpilib v2026.1.1, DeploySession.cpp): it signs in as <code>admin</code> with the blank password and writes the name with NI's <code>nirtcfg</code>.",
        "<b>Blink its light</b> blinks the roboRIO's Radio light \"a few times to help identify the roboRIO\" (WPILib): which one is this, with two on the bench?",
        "<b>Web server.</b> The roboRIO runs a web server for NI's tools that \"takes memory away from the robot program\"; but \"the Imaging Tool will not be able to connect to the roboRIO when the Web Server is disabled\" (WPILib, roboRIO Team Number Setter).",
        "Disable the robot first: renaming or rebooting stops the robot code. Then set the same number in the Driver Station, VS Code and the radio (One team number, everywhere)."],
      credit: "Sources: WPILib documentation (roboRIO Team Number Setter; IP Configurations), CC BY 4.0; the Team Number Setter's source code, allwpilib v2026.1.1 (WPILib's BSD license).",
      links: ["rioteam", "rtnssrc", "netip"] },
    roborio_imaging: { title: "Imaging a roboRIO", short: "A roboRIO runs NI's operating system, its image, and each season has its own. A roboRIO 1 is imaged with NI's roboRIO Imaging Tool over USB; a roboRIO 2 from its microSD card.",
      figure: { src: "img/parts/roborio-2.svg", alt: "A roboRIO 2.0 seen from above, its ports along the edges.", caption: "A roboRIO 2.0: its image lives on its microSD card.",
        credit: `From <a href="https://github.com/stefacep/FRC-Control-System-Diagrams" target="_blank" rel="noopener">FRC Control System Diagrams</a> by FRC Team 3161, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>.` },
      body: ["The <b>image</b> is the roboRIO's operating system. The roboRIO Imaging Tool and the season's image \"are installed with the NI FRC Game Tools\" (WPILib, Imaging your roboRIO 1). Check the networks (Get connected) compares the robot's image with the code's year.",
        "<b>A roboRIO 1</b> (WPILib, Imaging your roboRIO 1): over USB, run NI's <b>roboRIO Imaging Tool</b> (the Tools bar here starts it, when Game Tools is installed). Pick the roboRIO, enter the team number, select <b>Format Target</b>, select the image, and click <b>Reformat</b>. Then reboot it with its Reset button so the new team number takes effect.",
        "<b>A roboRIO 2</b> (WPILib, Imaging your roboRIO 2): its image lives on its microSD card. Find the SD image with the Imaging Tool's SD button, write it to the card with balenaEtcher, and put the card back. \"The image writing process above does not set a team number\": set it afterwards over USB, with Utilities here or the roboRIO Team Number Setter.",
        "The Imaging Tool needs the roboRIO's web server: turn it back on (Utilities) if it was turned off."],
      credit: "Sources: WPILib documentation (Imaging your roboRIO 1; Imaging your roboRIO 2; roboRIO Team Number Setter), CC BY 4.0.",
      links: ["rioimage", "rio2image", "rioteam"] },
    systemcore_team: { title: "SystemCore's team number (2027)", short: "SystemCore replaces the roboRIO in 2027. WPILib hasn't published how its team number is set, so Sloth Tune doesn't set it yet.",
      figures: [Y27.team],
      body: ["A 2027 robot runs on <b>SystemCore</b> instead of a roboRIO (Moving to SystemCore in 2027).",
        "How its team number is set is SystemCore's own, and the WPILib documentation Sloth Tune was checked against (December 2026) doesn't say. Until it does, Sloth Tune doesn't set it, rather than guess.",
        "The other places stay: the robot code (WPILib: Set Team Number), the radio, and the Driver Station, which in 2027 is FIRST's: the team number is in its Settings tab (the picture)."],
      credit: "Sources: WPILib documentation (the FIRST Driver Station page, its picture), CC BY 4.0.",
      links: ["fds_intro", "vscodecmds"] },
    radio_program: { title: "Programming the radio", short: "Plug into the VH-109's DS port, open 192.168.69.1, and set the team number, the mode and the two Wi-Fi passwords. At events the kiosk programs it instead.",
      figure: { src: "img/lesson/radio_program.svg", alt: "A laptop's cable in the radio's DS port, not its RIO port, opening http://192.168.69.1, with the settings the page takes; below, re-flashing in four steps: the file and its SHA-256, the upload that refuses a wrong checksum, 2 to 3 minutes flashing with a do-not-unplug warning, and done when PWR is solid and SYS blinks slowly.", caption: "Cable in the DS port; the page at 192.168.69.1.",
        credit: `Drawn for Sloth Tune from WPILib's <a href="https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/radio-programming.html" target="_blank" rel="noopener">Programming your Radio</a> (CC BY 4.0) and Vivid-Hosting's <a href="https://frc-radio.vivid-hosting.net/overview/upgrading-firmware" target="_blank" rel="noopener">Upgrading Firmware</a> pages.` },
      body: ["The robot's radio is a <b>Vivid-Hosting VH-109</b>. It runs <b>frc-radio-api</b> (by Patrick Fairbank, MIT license), whose own page programs it.",
        "<b>1. Plug the laptop into the radio's DS port</b>, not the RIO port. Open <b>http://192.168.69.1</b> (or radio.local). If the laptop gets no address, give it 192.168.69.2, mask 255.255.255.0 (WPILib, Programming your Radio).",
        "<b>2. Read it:</b> Utilities, Read them all, shows its team, mode and firmware version (its <code>/status</code>).",
        "<b>3. Program it:</b> the team number, the mode (<b>on the robot</b>; access point is for a practice field's radio), an optional name ending, and the 6 GHz and 2.4 GHz Wi-Fi passwords (WPILib, Programming your Radio). The radio's program accepts team numbers 1 to 25499, a name ending of up to 8 letters and digits, and passwords of 8 to 16 letters and digits (frc-radio-api's own checks).",
        "It then names its 6 GHz network after the team (1745, or 1745-ending) and its 2.4 GHz network FRC- and the same (frc-radio-api). The 2.4 GHz network follows DIP switch 3, and broadcasts only until a 6 GHz connection is made (Vivid-Hosting, Programming Your Radio At Home).",
        "The passwords go to the radio and nowhere else: Sloth Tune never keeps them. Write them where the team keeps its passwords.",
        "<b>At an event</b>: \"At competition, configuration will be done by a provided computer\", and this manual configuration \"should not be used\" there (WPILib). That computer is the Vivid-Hosting Radio Kiosk."],
      credit: "Sources: WPILib documentation (Programming your Radio), CC BY 4.0; Vivid-Hosting's FRC radio documentation (Programming Your Radio At Home); frc-radio-api source code (MIT).",
      links: ["radioprog", "vividhome", "radioapi"] },
    radio_firmware: { title: "Re-flashing the radio", short: "Download the firmware and its SHA-256 from Vivid-Hosting's Firmware Releases page, upload both, and leave the radio powered for 2 to 3 minutes until SYS blinks slowly.",
      figure: { src: "img/lesson/radio_program.svg", alt: "The radio's DS port and the four steps of re-flashing: the file and its checksum, the upload, 2 to 3 minutes flashing with a do-not-unplug warning, and done.", caption: "Re-flashing: file and checksum, upload, wait, done.",
        credit: `Drawn for Sloth Tune from Vivid-Hosting's <a href="https://frc-radio.vivid-hosting.net/overview/upgrading-firmware" target="_blank" rel="noopener">Upgrading Firmware</a> and <a href="https://frc-radio.vivid-hosting.net/overview/led-status-indications" target="_blank" rel="noopener">LED Status Indications</a> pages.` },
      body: ["\"Radios must be updated to at least 2.0.0 to be used at official events in the 2026 FIRST FRC Competition season\" (Vivid-Hosting, Firmware Releases). Utilities, Read them all, shows the radio's version.",
        "<b>1. Get the file and its checksum.</b> The Firmware Releases page lists the <b>Radio Variant</b> file and its <b>SHA-256</b>, a 64-character fingerprint of the file. Download the file, copy the checksum.",
        "<b>2. Upload both</b> from the radio's DS port: Utilities, pick the file, paste the checksum, Flash. The radio's program compares the file with the checksum before it flashes anything, and refuses a mismatch (frc-radio-api's firmware upload).",
        "<b>3. Wait about 2 to 3 minutes.</b> \"DO NOT power cycle the radio while it's upgrading\" (Vivid-Hosting, Upgrading Firmware). PWR stays solid and SYS blinks fast, 20 times a second, while the firmware is written (LED Status Indications).",
        "<b>4. Done</b> when PWR is solid and SYS blinks slowly, about once a second (Upgrading Firmware). Read it again: the version shows the new number.",
        "Then program it again if it lost its settings (team number, passwords)."],
      credit: "Sources: Vivid-Hosting's FRC radio documentation (Firmware Releases; Upgrading Firmware; LED Status Indications); frc-radio-api source code (MIT).",
      links: ["vividfw", "vividup", "vividled", "radioapi"] },
    networktables: { title: "NetworkTables", short: "The robot's shared bulletin board: the robot code publishes named values, and every dashboard on the Driver Station laptop, a coprocessor, and this tool can read them.",
      figure: { src: "img/lesson/networktables.svg", alt: "The robot program, the server, keeps a bulletin board of named values that its code publishes; copies go out to three clients (the Driver Station laptop, this tool and a coprocessor), and a request this tool publishes comes back to the robot code.", caption: "One server on the robot; dashboards, coprocessors and this tool are its clients." },
      body: ["It is <b>publish and subscribe</b>: a program that has something to say publishes it to a named <b>topic</b>; anything that wants it subscribes. Neither needs to know the other exists.",
        "The robot program is the <b>server</b>; everything else is a <b>client</b> that connects to it by team number: dashboards on the Driver Station laptop, programs on a coprocessor, this tool. (The Driver Station window itself doesn't show them.) Since 2023 it is version 4 (NT4), which runs over a WebSocket on port 5810.",
        "This tool is a NetworkTables client: the robot's Sloth Tune code publishes under /SlothTune (live readings, test results, gains) and the tool subscribes; the tool publishes its requests (start a test, the deadman, a gain change) and the robot subscribes to those."],
      links: ["ntintro", "ntpubsub", "ntnet"] },
    nt_topics: { title: "Topics and tables", short: "A topic is one named value with a fixed type, named like a file path: /SlothTune/Systems/Names. Tables are just the folders.",
      figure: { src: "img/lesson/nt_topics.svg", alt: "The name /SlothTune/Systems/Names split into three parts that light up in turn with their places in a folder tree: two tables, which are folders, and the topic Names, whose type, string array, never changes.", caption: "A topic is named like a file path; tables are just the folders." },
      body: ["A topic's type never changes: boolean, integer, float, double, string or raw bytes (which also carry struct and protobuf values), or an array of boolean, integer, float, double or string. The name's slashes make a tree, the way folders hold files: /SlothTune holds Systems, which holds Names.",
        "An <b>entry</b> is a subscriber and a publisher on one topic together. Every value is stamped with the time it was published, in microseconds, so a reader can tell old news from new.",
        "Some topics are <i>persistent</i> (the server saves them to a file and restores them after a restart). Sloth Tune's gains are not: a live gain is lost at restart until the tool saves it into the robot's files (YAGSL's pidfproperties.json for the shared steering and drive PID, physicalproperties.json for ramp rates, slothtune.json for pod gains, the speed filter, feedforward, skew, auto-sync and mechanisms) and the robot code is deployed again."],
      links: ["nttopics", "ntintro"] },
    nt_timing: { title: "How fresh a value is", short: "Values are batched and sent about every 100 ms unless the sender or the reader asks for faster; each carries the time it was published.",
      figure: { src: "img/lesson/nt_timing.svg", alt: "A graph where the dashboard's line follows the robot's value in steps and a little behind, changing once per batch about every 100 ms, and never showing a quick dip that came and went between two batches.", caption: "Values go out in batches about every 100 ms, so a dashboard runs a little behind." },
      body: ["Sending every change instantly would flood the network, so NetworkTables collects changes and sends them in batches. A subscriber (a dashboard, this tool) can ask the robot to send faster, or to send every value rather than only the latest (sendAll).",
        "That is why the tool's tests record on the robot itself, most on their own timer at 100 or 200 rows a second (faster than the 20 ms robot loop), and send the whole run afterwards: a 100 ms dashboard rate would miss everything a step response shows. The live graphs get the newest 600 ms of rows (at most 64) each time, so none is missed.",
        "When something on a dashboard looks a little behind, that is usually why. AdvantageKit logs record every loop on the robot for the same reason."],
      links: ["ntpubsub", "ntnet"] },
    dashboards: { title: "Dashboards", short: "Elastic and AdvantageScope are NetworkTables clients: they draw whatever topics the robot publishes. (Shuffleboard, the older one, leaves WPILib in 2027.)",
      figure: { src: "img/lesson/dashboards.svg", alt: "One value published by the robot, shown at the same moment by three dashboards: a big bar in Elastic, a scrolling graph in AdvantageScope, and a scale with a should-be band in this tool.", caption: "Elastic, AdvantageScope and this tool draw the same topics, each its own way." },
      body: ["Elastic is the drive team's dashboard: big, simple widgets during a match. Sloth Tune's alerts and the battery line appear there.",
        "AdvantageScope is for engineers: graphs and 3D field views, live or from a log file afterwards (a WPILib or AdvantageKit log).",
        "This tool is a dashboard too, but it also reads the robot's code and files on this laptop, which is how it can say not only what a number is but what it should be."],
      links: ["elastic", "ascope", "ntintro"] },

    // ---------------------------------------------------------------- model-based tuning
    model_tuning: { title: "Measure, then compute", short: "Instead of guessing gains and trying again, measure how the mechanism answers known volts, fit its physics, and work the gains out from them.",
      figure: { src: "img/lesson/model_tuning.svg", alt: "Four numbered steps light up in turn: measure the motion from a known volts step, fit kS, kV, kA and kG, compute the gains by math, then check them with a step test against the old gains.", caption: "Measure once, fit four numbers, compute every gain, then check it." },
      body: ["Round-by-round tuning changes one gain, runs, looks, changes again: slow, and it can wander. Model-based tuning measures once: the robot drives the motor by voltage and records how the mechanism moves. From that it fits four numbers - friction (kS), back-EMF (kV), inertia (kA) and gravity (kG) - and every gain follows from them by math.",
        "Then it checks: a step test with the computed gains, compared with the step test it ran first on the gains it already had. It trims one setting (how hard to push), keeps the best, and puts the old gains back if the model can't beat them.",
        "This is what WPILib's SysId does, and what top teams publish; the tool runs it end to end and says at each step what it found."],
      links: ["sysid", "ff", "cefrc", "cefrcgh"] },
    system_id: { title: "The measuring run", short: "The mechanism's own control code is set aside (the robot program keeps running) and the tool drives the motor by voltage, recording how it moves: slow sweeps show friction and back-EMF, quick steps show inertia.",
      figure: { src: "img/lesson/system_id.svg", alt: "Two volts-and-speed graphs drawn in turn: a slow volts sweep whose speed follows gently, showing friction and back-EMF, then a sudden volts step whose speed shoots up, showing inertia.", caption: "Known volts in, motion recorded: slow sweeps show kS and kV, quick steps show kA." },
      body: ["System identification means learning a system's equation from data. The mechanism's equation is <b>V = kS x direction + kV x speed + kA x acceleration + kG</b> (for an arm, kG x cos(angle)): give it known volts, record the speed and acceleration, and the numbers can be found.",
        "A slow sweep keeps acceleration near zero, so the volts show friction and back-EMF; a quick step makes acceleration large, so the volts show inertia. SysId calls these the quasistatic (slow) and dynamic (quick) tests. Gravity shows in both: going up an elevator needs kG extra volts; going down it gets kG for free.",
        "It runs on blocks with the deadman held, stays inside the mechanism's limits, slows it before each end, and stops on its own if the motor turns the wrong way, jams or goes too fast.",
        "There is a hand version of the measuring run, rougher but good for understanding: see Measuring kS, kV, kA by hand."],
      links: ["sysid", "ff", "cefrc"] },
    hold_band: { title: "The hold band", short: "Between the volts where it starts to move up and where it starts to move down, friction holds it still. The middle is gravity (kG); half the width is friction (kS).",
      figure: { src: "img/lesson/hold_band.svg", alt: "A volts marker slides along a line: in a shaded middle band the elevator carriage holds still, above it the carriage creeps up, below it the carriage slides down; brackets mark kG at the middle and kS as half the width.", caption: "The middle of the band is kG; half its width is kS." },
      body: ["The measuring run first finds this band with a seesaw: still, it raises the volts slowly; moving, it turns them back against the motion. Where motion starts from rest is an edge of the band. (Getting something moving can take a little more than keeping it moving, so this band can be a bit wider than the fitted kS says.)",
        "An arm's gravity changes with its angle (strongest level, none straight up), so its band moves as it turns. The first two sweeps, one each way at the same slow speed, map it everywhere: at each angle the average of the two is gravity, because friction and back-EMF push equally the opposite way each time.",
        "When the measuring run slows the arm before a limit, it uses that map. Past straight up an arm's gravity pulls the other way, and a run that didn't know would carry it into its stop."],
      links: ["ff"] },
    least_squares: { title: "Fitting the model (least squares)", short: "Hundreds of samples, a few unknowns: least squares finds the numbers that make the model's predictions closest to what was measured.",
      figure: { src: "img/lesson/least_squares.svg", alt: "A blue line tilts through a cloud of orange dots while red squares on each dot's miss grow and shrink; a bar of the squared misses added up is lowest when the line settles on the best fit.", caption: "The best line makes the squared misses add up to the least." },
      body: ["Each robot loop gives one equation: the speed next loop depends on the speed now, the volts, friction's direction and gravity. Least squares finds the one set of numbers that misses all of them by the least, adding up each miss squared - squared so misses above and below don't cancel, and big misses count most.",
        "R² of 99% means the model's guess of each next speed is very close to what was measured. The next speed is always close to this one, so R² runs high, and the bar is high too: below 98%, something the model leaves out (a spring, slack, a cable pulling) is in there; below 90%, the tool throws the run out.",
        "The robot changes the volts only once a loop (every 20 ms). So the tool takes speed from how far the mechanism moved during each loop, and lets the fit use the loop before's volts too. Taking speed across two loops would blur in the next loop's volts and make kA come out too big.",
        "Least squares has a one-line answer: stack every sample as a row of a table X and the results as a column y, and the best-fit numbers are (X-transpose X) inverse times X-transpose y. Put x squared, x and 1 in the columns and the same trick finds the best parabola."],
      links: ["olswiki", "sysid", "cefrc"] },
    lqr: { title: "LQR: position gains from the model", trainer: "lqr_elevator", short: "The linear-quadratic regulator picks the kP and kD that best balance two costs: how far off you'll accept being, and how many volts you'll spend fixing it.",
      figure: { src: "img/lesson/lqr.svg", alt: "A cursor slides along a cost graph: pushing softer makes the red cost of being off grow, pushing harder makes the green cost of volts grow, and their total is least at LQR's kP and kD.", caption: "LQR picks the kP and kD where being off plus volts spent costs the least." },
      body: ["Think of braking for a stop sign: too soft and you miss the line, too hard and you jolt everyone. You say what a miss costs and what effort costs, and LQR finds the gains that make the total least, using the model's own physics. 'Quadratic' means each miss is squared, so big misses count far more.",
        "Bryson's rule (SysId uses it too) turns two limits into those costs: the biggest miss you'd accept, and the most volts you'd spend. The tool says missing by 2% of the move is as bad as using 7 volts, and a speed error of a quarter of cruise counts too.",
        "It plans for the SPARK's own loop: 1000 times a second, seeing the mechanism about 2 ms late. Before trusting the gains, the tool runs the model with them (the delay and the SPARK's mode included); if that rings, it softens them a step at a time until it doesn't.",
        "One catch: the SPARK's D term acts on each encoder count at once. A NEO's sensor counts only 42 times a turn, so the full kD would pulse the motor hard at every count - a buzz you can hear. The tool measures the count from the measuring run, holds kD so one count kicks the output by at most a quarter, and softens kP to suit.",
        "The intuition: name the biggest error you can live with and the most volts you are willing to spend, and LQR finds the best gains between them. That recipe is Bryson's rule: each cost is one over its limit squared, so halving a limit makes it four times as important.",
        "With every state measured and no delay, an LQR loop has a built-in margin: its gain could double, or halve, and it would still be stable, and it takes 60 degrees of extra lag. Delay, speed filters and estimating states instead of measuring them all eat into that margin, which is why the tool re-checks the gains in a simulation that includes the SPARK's delay."],
      links: ["statespace", "lqrwiki", "cefrc", "cefrcgh"] },
    simc: { title: "SIMC: speed-loop gains", short: "Skogestad's rule for a speed loop: as quick as the speed reading's delay allows, and no quicker.",
      figure: { src: "img/lesson/simc.svg", alt: "A speed curve and a late speed reading are drawn after a volts step, with brackets on the reading's delay and the two-thirds time constant, then the SIMC formulas for kP, the integral time and kI light up.", caption: "SIMC sets a speed loop as quick as the reading's delay allows, and no quicker." },
      body: ["A speed loop can only react to what it reads, and a SPARK's speed reading is late (its filter). Skogestad's SIMC rule sets the loop's response time equal to that delay: kP = kA / (2 x delay). The integral time is the shorter of two: the mechanism's time constant (kA / kV, about how long it takes to get two-thirds of the way to a new speed) or 8 x the delay; kI is kP divided by it. These come out in volts per unit of speed; the tool turns them into REV's units (÷ the compensation voltage, per the SPARK's speed unit, kI per 1 ms step) before it sends them.",
        "Skogestad shows this is firm but safe: the gain could roughly triple before the loop would swing on its own. LQR, which SysId uses, gives a speed loop almost no gain once a real filter's delay is counted, so the tool uses SIMC for flywheels and rollers.",
        "An integral that strong would wind up over a whole spin-up and shoot far past the speed, so the tool also sets REV's <b>iZone</b>: the integral counts only within a tenth of the speed. And match code sets a shooter's speed at once, so it checks a jump straight to speed too, softening the gains until that overshoots by no more than 15%.",
        "The shorter the delay, the higher the gains it can use: that is why the <span class=\"term\" tabindex=\"0\" data-learn=\"velocity_filter\">speed filter</span> matters so much for a flywheel.",
        "A loop can try to see through a known delay: predict where the mechanism will be once the delay has passed and act on that. Controls Engineering in FRC shows the catch: for a fast mechanism with a long delay (a flywheel at 1 ms with 80 ms of filter lag, a drive wheel with 40 ms) the gains shrink until the loop is almost feedforward alone and fights bumps poorly. Remove the delay at its source first; that is why the tool suggests a shorter speed filter."],
      links: ["simc", "flywheel", "cefrc"] },
    spark_modes: { title: "Which gains a SPARK uses", short: "kV works only where the SPARK knows a target speed, and kA only in MAXMotion. So the tool computes for Position: kP, kD and gravity (kS stays 0); Velocity: kP, kI, kS and kV; MAXMotion: kS, kV and kA (plus gravity for position) on top of PID.",
      figure: { src: "img/lesson/spark_modes.svg", alt: "A table of three SPARK modes and seven gains fills in row by row: Position gets kP, kD and kG; Velocity uses kP, kI, kS and kV; MAXMotion uses PID plus kS, kV, kA and, for position, kG.", caption: "Each SPARK mode uses only some gains." },
      body: ["REV applies kV only where it knows a target speed (Velocity and MAXMotion), and kA only in MAXMotion, the one mode that plans an acceleration. In plain Position mode the SPARK gets only a position, so a measured kV does nothing there: kP has to carry the mechanism along. (Code that sends its own feedforward with each position can still use kV, but in the code, not the SPARK.)",
        "The robot tells the tool which mode the code last ran each SPARK in, and the tool computes only the gains that mode uses. A shooter that idles at zero output between shots still counts as Velocity once it has shot.",
        "One exception: in plain Position the SPARK has no target speed to point kS with. It is reported to push kS by the error's sign, and a kS pushed that way makes a mechanism dither or hunt around its target. WPILib's advice: sign kS by a motion profile's speed - MAXMotion, or a profile on the robot controller (roboRIO or SystemCore) sending its feedforward. So in plain Position the tool sets kS to 0, and kP carries it.",
        "kP, kI and kD are in REV's units (output fraction per unit of error; kD and kI per 1 ms step). kS and kG are in volts. kV is volts per unit of speed and kA volts per unit of acceleration; REV's speed unit is RPM unless the code's velocity conversion factor changes it.",
        "Why it matters: feedforward can't make a loop unstable because it never reads the sensor (Controls Engineering in FRC). A kS pointed by the error does read it, so it is really feedback, and a big, jumpy one."],
      links: ["revunits", "mmpos", "revvel", "cefrc"] },
    maxmotion_limits: { title: "MAXMotion's limits from the model", short: "Plan with 80% of the compensation voltage (set just under the battery the robot really has), then take 80% of the top speed that gives: the cruise speed and acceleration the motor can deliver, with the rest kept for feedback.",
      figure: { src: "img/lesson/maxmotion_limits.svg", alt: "A battery bar fills to 80%, an arrow turns that into a top speed whose bar fills to 80% for cruise, and a speed-time profile is drawn cruising at that level below the dashed top speed.", caption: "80% of the volts, then 80% of the top speed: the rest is kept for feedback." },
      body: ["Top speed is where the volts run out: (volts - kS - kG) / kV. The tool plans with 80% of the compensation voltage (set just under the lowest battery the measuring run saw), then takes 80% of that speed as cruise.",
        "Acceleration is limited twice: by the volts left at cruise, and by the current limit (a motor at its limit can only push so hard). The smaller wins, less 20%.",
        "A short move speeds up then slows down at once - a triangle on a speed-time graph - so cruise is capped at the top speed a triangle reaches over a typical move."],
      links: ["mmpos", "trap"] },
    voltage_compensation: { title: "Voltage compensation", short: "The SPARK scales its output to a set voltage (REV: nominal voltage), so the motor gets the same volts whether the battery is fresh or tired, as long as the volts asked for stay below what the battery has.",
      figure: { src: "img/lesson/voltage_compensation.svg", alt: "As a battery drains from fresh to tired, the motor's volts bar shrinks and the shot falls short with compensation off, but stays the same and on target with compensation on.", caption: "With compensation on, a tired battery gives the motor the same volts." },
      body: ["Without it, the same output fraction gives fewer volts on a tired battery: a shooter tuned on a fresh battery shoots short at the end of a match. A team on Chief Delphi fixed exactly that by turning compensation on and retuning.",
        "The tool sets it 0.3 to 0.8 V under the lowest battery voltage the measuring run saw, rounded to a half volt, never above 12 V or below 9 V. A match pulls harder than one mechanism on blocks, so near full output late in a match it can still fall short.",
        "With it on, the gains mean the same thing on every battery, so a tune done on Saturday still holds on Sunday.",
        "The math is one line: volts sent = volts wanted x (nominal voltage / battery voltage now). It can only make up for a sagging battery while the boosted request still fits under what the battery has; past that, the motor is saturated."],
      links: ["vcompstory", "revunits", "cefrc"] },
    check_runs: { title: "Check runs: how hard to push", short: "The model leaves one choice open: how hard to push. Check runs try softer and harder and keep whichever does best, never past half or double.",
      figure: { src: "img/lesson/check_runs.svg", alt: "Four small step tests appear in turn: the old gains, the model's own at 1.00x, a ringing 1.6x, and a clean run between the two that is kept, with dots on a scale fenced at half and double.", caption: "Try softer and harder, never past half or double, and keep the best." },
      body: ["First a step test with the gains it already has: the baseline the model must beat. Then the model's gains, judged the same way (overshoot, settling, how far it was left behind). The panel's How hard column shows each: 1.00x is the model's own, 0.6x softer, 1.6x harder.",
        "If the check overshot or rang more than the model said, or buzzed while it held still (its output jumping about while the position didn't move), it goes softer; if it was clean, harder; then once between the two best. Four checks at most.",
        "A flywheel or roller starts with kP alone (the panel says P only): with good feedforward a speed loop rarely needs kI, and kI is the part that winds up and overshoots. If kP alone meets every goal, it stops there. If not, it tries the model's PI gains at the same push, keeps whichever did better, and trims only that one.",
        "It ends on the best. If that doesn't beat the baseline, it keeps the gains it started with. If even the best still rings, it puts them back and says why: the model and the mechanism disagree, and a person should look."],
      links: ["sysid"] },
    sim_vs_real: { title: "Why the simulator's gains differ", short: "REVLib's simulated SPARK runs its loop once per 20 ms robot loop instead of every millisecond and applies kD far harder than a real one, so the simulator gets softer, kP-only gains.",
      figure: { src: "img/lesson/sim_vs_real.svg", alt: "Two timelines of a moving mechanism: the real SPARK's loop looks every 1 ms and tracks it closely, while the simulator's looks once per 20 ms and sees a staircase up to 20 ms late.", caption: "The simulator's SPARK loop runs once per 20 ms, so its gains are softer and kP only." },
      body: ["On a real SPARK the position loop runs 1000 times a second. In the simulator it runs once per robot loop, so it sees the mechanism 10 to 20 ms late (holding each output for a whole loop alone costs half a loop on average), and gains built for 1 ms ring. The tool computes for the simulator's real period.",
        "Its simulated encoder also glitches when the output jumps, which makes the inertia it measures come out large, and any kD made the Examples elevator misbehave. So the simulator's gains use kP alone.",
        "Use the simulator to practice the steps; the numbers that count come from the robot."],
      links: ["sysid"] },

    // ---------------------------------------------------------------- auto-tuning (decision 261)
    tune_order: { title: "Tune everything: why this order", short: "Configuration first, then feedforward, drive PID and steering on blocks, then the same on the floor, then spin, straight line and slip: each stage stands on the one before.",
      figure: { src: "img/lesson/tune_order.svg", alt: "Six numbered boxes light in turn: on blocks, configuration, feedforward, drive PID and steering; a pause to put the robot on the floor; then on the floor, feedforward, drive and steering again, and spin, straight line and slip.", caption: "Each stage stands on the one before; one Save writes them all." },
      body: ["<b>Configuration first.</b> A motor turning the wrong way or a wrong gear ratio spoils every test after it, so Tune everything checks them before anything spins and offers the fix.",
        "<b>Feedforward before PID.</b> Feedforward does most of the work of reaching a speed; the PID only fixes what it missed. Tuned the other way round, the PID would learn to do feedforward's job, badly.",
        "<b>Blocks, then the floor.</b> On blocks the wheels are free and nothing can drive away, so the first, roughest rounds are safe. On the floor the robot's weight presses on the wheels: grip and load change, so feedforward, drive and steering are tuned again, starting from the blocks' best.",
        "<b>Spin, straight line and slip last.</b> They check the whole robot rather than one loop: does it turn the amount it thinks, drive straight, and where do the wheels start to slip.",
        "This order matches Controls Engineering in FRC's hand-tuning recipe for position loops: zero every gain, raise kP until it starts to swing, then raise kD as far as it goes without jitter. Tuning against a trapezoid profile is easier, because you can watch both position and speed track."],
      links: ["combine", "yagsl_drift", "cefrc"] },
    auto_tune: { title: "One round of the auto-tuner", short: "Set the gains, run the test, score it, pick the next gains: round after round, every pod at once, until each pod meets every goal 3 rounds in a row.",
      figure: { src: "img/lesson/auto_tune.svg", alt: "Four boxes around a loop light in turn three times while a round counter counts up: set the gains, run the test, score it, pick the next. Then a green Done box lights: every goal met three rounds in a row.", caption: "Set, run, score, pick: until every goal holds 3 rounds in a row." },
      body: ["A <b>round</b> is one test with one set of gains on each pod. The tuner scores each pod's run, then picks that pod's next gains. Each pod is tuned on its own: a pod that is done stops changing while the others carry on.",
        "<b>Done</b> means every goal met three rounds in a row on the same gains. One good round can be luck; three is the gains.",
        "<b>Safety rules it never breaks:</b> a gain never moves more than double or half in one round, it waits for the deadman like any test, and it stops to ask you every few rounds. Let go of the deadman and it pauses; Continue runs that round again.",
        "At the end every pod goes back to its <b>best</b> gains, which may not be the last ones tried. They are live on the robot until it restarts: Save writes them to its files."],
      links: ["pid"] },
    // Decisions 266-269 (Stuart 12-07): every tuning check at three driving levels.
    drive_levels: { title: "Three driving levels: gentle, normal, flat out", short: "Every tuning check runs three sizes: small light corrections, everyday driving, and full stick. Gains that are good at one size can be wrong at another, so a goal counts only when every level meets it.",
      figure: { src: "img/lesson/drive_levels.svg", alt: "Three columns, gentle, normal and flat out, each with a steering test and a drive speed test on the same scales. Gentle: 2 to 5 degree corrections and slow speeds; normal: 10 to 90 degree steps and everyday speeds; flat out: 90 to 170 degree swings and the robot's top speed, which the wheel reaches only as far as the battery lets it. Under each, the goals it judges.", caption: "Same robot, same gains, three sizes of move. Each level judges what shows at its size." },
      body: ["A robot doesn't only drive at one speed. A driver lines up a shot with tiny nudges of the stick, crosses the field at everyday speed, and slams the stick to race back. The same gains behave differently at each, so every tuning check runs all three.",
        "<b>Gentle</b>: 2 to 5 degree steering corrections and 0.8 to 1.6 ft/s. Small moves are where friction and gear slack show: the wheel stops a little short, or hunts back and forth. It judges the small-step error, the jitter once settled, and overshoot past 1 degree.",
        "<b>Normal</b>: the steps the tests always used, 10 to 90 degrees and everyday speeds. It judges every goal.",
        "<b>Flat out</b>: 90 to 170 degree swings and the robot's top speed (13.5 ft/s on both robots; on the floor only as fast as your clear floor allows). Here the motor runs out of volts before the loop runs out of gain, and a loop that winds up while it waits overshoots when it gets there. It judges rise and settling time (longer goals for a 170 degree swing), overshoot, and how much of the top speed every wheel reaches: 90% or more.",
        "<b>A goal is met only when every level meets it.</b> The auto-tuner runs every level each round (3 runs at each with Average of 3), scores the round as their average, and follows the advice of the level that did worst."],
      links: ["issues"] },
    tune_score: { title: "The score: points for each goal", short: "Each goal gets an equal share of 100 points. A goal that is met earns all of its share; one that is missed earns how close it came. 100 only when every goal is met.",
      figure: { src: "img/lesson/tune_score.svg", alt: "Five columns, one per steering goal, each worth 20 points, fill in turn: four goals met fill green, settling time missed at 0.45 s against 0.30 s fills two thirds in orange, 13 of 20. The total reads 93.", caption: "Four goals met, one two-thirds of the way: 20 + 20 + 13 + 20 + 20 = 93." },
      body: ["Each test has its goals: for steering, rise time, overshoot, settling time, the small-step error and jitter; for drive, response delay, overshoot, the steady speed error, the spread between pods and speed jitter. Five goals, 20 points each.",
        "A goal that is met earns its 20. One that is missed earns the goal divided by what was measured: settling in 0.45 s against a goal of 0.30 s is 0.30 / 0.45, two thirds, so 13 points. Close misses still count, so a change that helps a little shows up as a higher score.",
        "<b>100 only when every goal is met.</b> A run that misses one tops out at 99, so 100 always means done, never nearly.",
        "The tuner itself steers by the <b>cost</b>, a related number where lower is better: it adds up how far each measure is from its goal, with extra for ringing, and keeps counting past a met goal so it can still tell good from better. The score is for you to read; the cost is for the math."],
      links: ["issues"] },
    score_noise: { title: "Why the same gains score differently", short: "Run the very same gains again and the score moves, often by 8 to 15 points: the battery, the carpet, the timing of each loop. Averaging several runs judges the gains, not the luck.",
      figure: { src: "img/lesson/score_noise.svg", alt: "On one number line, six runs of the same gains land at 84, 86, 89, 91, 93 and 97, 13 points apart; on a second, the averages of three runs each land at 89 and 91, 2 points apart.", caption: "One run each: 13 points apart. Average of 3: 2 points apart." },
      body: ["No two runs are the same. The battery sags a little more each run, a wheel sits on a different patch of carpet, and the robot's 20 ms loop and the SPARK's 1 ms loop line up differently every time. On Black team the same gains scored 8 to 15 points apart.",
        "A tuner that trusts one run chases that noise: it 'improves' on a lucky run, then gets worse. <b>Average of 3</b> runs every round's gains three times and judges their average, so a change has to really help to win.",
        "Two more defenses: the feedforward stage takes the <b>median</b> of 12 runs, so one odd run can't move it, and a round where the battery couldn't give the volts asked for (<b>clipped</b>) never counts at all."],
      links: ["vcompstory"] },
    explore_grid: { title: "Explore first: a grid of tries", short: "Before the advice, try kP and kD at half, the same and double, nine combinations, and start from the best: the nearest dip isn't always the deepest.",
      figure: { src: "img/lesson/explore_grid.svg", alt: "A three by three grid of kP at half, the same and double against kD at half, the same and double fills in with scores one at a time, starting from 82 in the middle; the best, 94 at double kP and double kD, is outlined in green.", caption: "Nine tries, coarse and wide; the advice starts from the best." },
      body: ["Fine steps from where you start find the bottom of the <i>nearest</i> dip. If a better setting is a few doublings away, small steps may never get there. A coarse look first, wide apart, finds the right valley; then small steps find its bottom.",
        "Explore tries every mix of kP and kD at half, the same and double: nine rounds, eight of them new. It costs time, so it is used with the Advice method; the Smart method's model does the same job without spending rounds."],
      links: ["turret"] },
    advice_rules: { title: "Advice: one rule at a time", short: "The advisor reads each run like a coach (overshot: more kD; slow to rise: more kP) and changes one gain. When that stops helping, it tries each gain up and down around the best, in smaller steps each time.",
      figure: { src: "img/lesson/advice_rules.svg", alt: "On a map of kP across and kD up, a path steps from the start: up for more kD, right for more kP, up a little more; then plus-shaped tries of each gain up and down, each smaller, close in on the bottom of the bowl.", caption: "One rule per round; then smaller and smaller tries around the best." },
      body: ["The advisor knows what each gain does. Overshoot or ringing: more kD or less kP. Slow to rise: more kP. Left short of the target: kI, or check friction. It changes <b>one gain at a time</b>, so the next run shows what that one change did.",
        "Rules run out. After three rounds without a new best, it switches to a <b>search</b>: back to the best gains, each gain tried a step up and a step down, and the steps shrink each time around until nothing nearby is better.",
        "It is easy to follow and explain, which makes it a good teacher. It is slow when runs are noisy, because one unlucky run can send a rule the wrong way."],
      links: ["turret", "flywheel"] },
    model_seed: { title: "Smart, step 1: a model of each pod", short: "From the first run, the tuner fits a model of the pod (how strongly it answers, how quickly, how late), tries forty sets of gains on the model in a second, and starts the robot near the best.",
      figure: { src: "img/lesson/model_seed.svg", alt: "The first run's orange line with a dashed blue model fitted almost on top; then forty quick tries drawn as thin gray lines on the model with the best in green; then the pick goes to the robot, never past double or half of now.", caption: "Fit the model, try forty gains on it, start near the best." },
      body: ["Every test is also a measurement. From the pod's first run the tuner fits three numbers: how much the pod moves for a volt (its <b>gain</b>), how quickly it gets there (its <b>lag</b>), and how long before it starts to move (its <b>delay</b>). With them it can replay that run on the model.",
        "On the model a try takes a moment, not a round. It runs forty sets of gains there, scores each with the same advisor that scores the robot, and picks the best using the <span class=\"term\" tabindex=\"0\" data-learn=\"nelder_mead\">Nelder-Mead</span> search.",
        "The model is good but not perfect: its ranking of gains agrees well with the robot's (a correlation of 0.68), not exactly. So its pick is only a starting point, sent at most double or half of the gains now, and real runs take over."],
      links: ["sysid", "simc"] },
    nelder_mead: { title: "Nelder-Mead: the triangle that walks downhill", short: "Three tries of two gains make a triangle. Its worst corner flips across the other two, stretches further when that is better still, and pulls in when it isn't, walking the triangle down to the lowest cost.",
      figure: { src: "img/lesson/nelder_mead.svg", alt: "On a map of kP and kD, a triangle of three tries walks from the upper left toward the bottom of a bowl: its worst corner flips over (orange), stretches (green), and near the bottom it shrinks (purple), leaving faint trails.", caption: "Flip the worst corner; stretch if better, shrink if not." },
      body: ["Picture the cost of every pair of kP and kD as a bowl: the bottom is the best tune. Nelder-Mead finds the bottom without knowing the bowl's shape, using only the cost at the points it tries.",
        "With two gains it keeps three tries, a triangle. Each step it takes the <b>worst</b> corner and <b>reflects</b> it through the middle of the other two, downhill. If the new corner is better than all of them, it <b>expands</b> further that way; if it is worse, it <b>shrinks</b> the triangle toward the best corner. The triangle tumbles downhill and tightens at the bottom.",
        "It needs many tries, so the tuner runs it on the model, where forty tries take under a second. On the robot each try would be a whole round."],
      links: ["nmwiki"] },
    bayes_search: { title: "Smart, step 2: a search that learns from every round", short: "A best guess of the cost for every gain, drawn smoothly through every round so far with a band for how unsure it is. The next round goes where a better result is most expected.",
      figure: { src: "img/lesson/bayes_search.svg", alt: "A graph of cost against kP: orange dots for rounds, a blue best-guess line with a pale band of uncertainty, and below a purple expected-improvement curve whose peak picks the next round; the new dot lands there and the band narrows.", caption: "Guess, measure where it might be better, guess again." },
      body: ["After the model's start, the robot's own rounds take over. The tuner keeps every round's gains and cost and draws a smooth <b>best guess</b> through them (a Gaussian process). It doesn't pass exactly through each dot, because single runs are noisy, and around it is a <b>band</b>: narrow near rounds already run, wide where nothing has been tried.",
        "For the next round it asks, at each nearby setting: how much better than the best so far might this be? That is the <b>expected improvement</b>. It is high where the guess is low (likely good) and where the band is wide (might hide something better). The peak picks the next gains, never more than double or half of the best.",
        "At the end it keeps the gains where the blue line is lowest, not the single luckiest run. That is how it stays steady when the same gains score differently run to run."],
      links: ["bowiki"] },
    canandgyro: { title: "The Canandgyro", short: "The team's gyro from 2027: a Redux Canandgyro on CAN. It calibrates as it powers on (solid yellow light), so keep the robot still a few seconds until its light blinks green.",
      figures: [{ src: "img/lesson/canandgyro.svg", alt: "One CAN bus runs from SystemCore (or a roboRIO) to a SPARK, to the Canandgyro with CAN ID 12, and on to a PDH whose 120 ohm terminator ends it. Below, the Canandgyro seen from above, Z axis up, and a heading dial. A cursor moves along a timeline after power-on: its light is solid yellow while it calibrates and the robot must be kept still, and the dial's gray needle wanders because it is less accurate; then the light blinks green slowly; then the robot code sets the yaw to 0 and a green needle points at 0. A key lists its other light codes: slow red blink, red and yellow in turn, red and blue in turn, blinking blue and solid blue.", caption: "Power on, keep still while the light is yellow; slow green blink means calibrated and on the CAN bus." },
        Object.assign({}, Y27.systemcore, { caption: "On a 2027 robot: the Canandgyro goes on one of SystemCore's five CAN buses (0-4). SystemCore has no MXP port, so the navX has nowhere to go." })],
      body: [
        "The Canandgyro, from Redux Robotics (who also call it the Boron), is the team's gyro from 2027. It is an IMU: a gyro and an accelerometer with their own processor, which works out the robot's heading (yaw) and sends it over CAN. Redux: it reads turns up to 2000° a second and up to 16 g, and it is under 3/4 in tall. On an older robot the gyro is a navX on the roboRIO's 34-pin MXP port; the Canandgyro replaces it because SystemCore has no MXP port (and no SPI, which the navX talked through it).",
        "<b>Wiring.</b> It takes 4.3 to 16 V, about 40 mA, into its screwless terminal block (or its solder pads), and it is protected against wiring power backwards. Its CAN terminals join the robot's CAN bus like every other device: daisy-chained one device to the next, with a 120 Ω terminator at the end of the bus. It talks plain CAN 2.0B at 1 Mbps, not CAN FD.",
        "<b>Its CAN ID.</b> Every Redux device ships as ID 0, and Redux says to pick another. Set it in <b>Alchemist</b>, Redux's hardware tool for Windows, Mac or Linux: deploy robot code that has ReduxLib (that starts its CANLink server), connect by team number, press Blink LEDs to find the device, type the new ID under Device Overview and press Save. Two Redux devices with the same ID flash red and blue in turn and stop working until one is changed; Alchemist shows them in red. The team's swervedrive.json uses ID 12.",
        "<b>Mounting.</b> Redux prints its three axes on the top of the case. Mount it flat with its Z axis pointing up, to the sky: it is tuned to be most precise about Z. Put it near the middle of the robot seen from above; near the edges it feels the robot swinging round as it turns, which costs accuracy. Redux doesn't recommend mounting it on an arm. Yaw is always the turn about gravity. It fits a 1 in hole pattern.",
        "<b>Keep the robot still at power-on.</b> As it starts, its light turns solid yellow while it calibrates. It works then, but less accurately. Once it has sat unmoving for a few seconds the light changes to a slow green blink: calibrated, and it sees the robot controller on the CAN bus. Its other codes: slow red blink, it can't see the roboRIO or another CAN fault; red and yellow in turn, a hardware fault; red and blue in turn, a CAN ID conflict; blinking blue, a firmware update; solid blue, an update that failed (update it again in Alchemist).",
        "<b>Calibrating again.</b> Code can start it (<code>startCalibration()</code>), and so can Alchemist's Calibrate button and Sloth Tune's Calibrate it. Redux: the gyro must stay still, and allow at least 7 s. <code>isCalibrating()</code> is true while the light is yellow; Redux suggests re-zeroing the heading after it finishes, with <code>setYaw(0)</code>. In Java, <code>getYaw()</code> reads in rotations, not degrees.",
        "<b>Drift and accuracy.</b> Redux's typical figures: 0.2° an hour standing still, 0.25° a minute while moving, both after calibrating. Its yaw scale is within 0.03%, so a full turn reads within about 0.1° of 360°. Pitch and roll are less exact: Redux says they can take up to a minute to settle within 0.1°, and keep turning them over and over and they drift. Check yours: a minute standing still shows drift, full turns back to a line show scale.",
        "<b>In the code.</b> YAGSL needs the ReduxLib vendor library. In swervedrive.json, 2026 on the roboRIO: <code>\"imu\": {\"type\": \"canandgyro\", \"id\": 12, \"canbus\": \"\"}, \"invertedIMU\": false</code>. 2027, on SystemCore: <code>\"gyro\": {\"type\": \"canandgyro_can\", \"id\": 12, \"canbus\": \"\"}, \"gyroAxis\": \"yaw\", \"gyroInvert\": false</code>, where <code>canbus</code> \"\" is port S0 and \"0\" to \"4\" are S0 to S4. Turn the robot left by hand: the heading must go up (counterclockwise); if it goes down, flip the invert. ReduxLib 2027 opens the gyro only through Linux's SocketCAN, so a Canandgyro crashes the simulator on a Windows laptop: give the simulator another gyro type. Then open Calibrate: Gyro to see it working: connected or calibrating, its temperature, firmware and faults (\"restarted\" means it lost power at some point), with Calibrate it, Blink its light, Clear its sticky faults, and its report rates."],
      links: ["reduxgyro", "cg_specs", "cg_leds", "cg_cal", "cg_prog", "cg_faults", "cg_issues", "cg_shop", "alch_id", "alch_install", "frccan", "yagsl_gyros", "yagsl_schema", "sc_removed", "syscorespec", "navx_install"] },
    systemcore_2027: { title: "Moving to SystemCore in 2027", short: "SystemCore replaces the roboRIO in 2027: no MXP port or SPI (so the navX goes), several CAN buses, inputs with pull-downs and a 3.3 V power pin, and an IMU of its own.",
      figures: [any(Y27.systemcore), any(Y27.primer)], figure: { src: "img/lesson/systemcore_2027.svg", alt: "Two columns. Left, a navX on the roboRIO's MXP port lifts off and is crossed out; the roboRIO has one CAN bus. Right, SystemCore has an IMU inside, no MXP or SPI, and five CAN buses with messages moving along them, and a Canandgyro appears on the first. Below, a switch on a digital input opens and closes: on the roboRIO, pulled up to 3.3 V, open reads high; on SystemCore's Smart I/O, pulled down, open reads low.", caption: "The navX comes off; CAN buses multiply; an open input reads low, not high." },
      body: [
        "In 2027 the robot controller changes from the roboRIO to <b>SystemCore</b>. WPILib: it runs on a Raspberry Pi Compute Module 5, with a separate RP2350 chip running its I/O ports.",
        "The pictures: SystemCore as WPILib shows it, and Team 3161's primer of what a basic 2027 robot holds - SystemCore, the radio, the signal light, sensors, the PDH and the battery. The PDH, the SPARKs, the radio and the battery stay what they are today. The drive team's laptop changes too: The 2027 FIRST Driver Station.",
        "<b>No MXP port and no SPI.</b> WPILib 2027: SystemCore doesn't support SPI, and the SPI gyros WPILib used to support are gone with it. The navX plugs into the MXP and talks SPI, so it comes off. The team's 2027 gyro is the Redux Canandgyro, a CAN device.",
        "<b>An IMU on board.</b> SystemCore has its own IMU, which WPILib reads as <code>OnboardIMU</code>. You tell it how SystemCore is mounted: flat, or on its edge (landscape or portrait).",
        "<b>Several CAN buses.</b> Its spec (still an alpha) lists 5 CAN interfaces, CAN FD-capable, each with a built-in 120 Ω terminator. Each bus's CAN-H wire gets its own color, never green; CAN-L is always green. In code, every CAN device names its bus with a <code>CANPort</code>.",
        "<b>Pull-downs and a 3.3 V power pin.</b> SystemCore's Smart I/O power pin gives 3.3 V, where the roboRIO's DIO power pin gave 5 V, and each port has a pull-down resistor (its spec: 6 ports, 4.7 kΩ). The roboRIO had pull-ups (to 3.3 V). So an open input now reads low.",
        "That flips switch wiring. On SystemCore a switch goes between the signal and the power pin: open reads low, closed reads high. WPILib warns that sensors made for the roboRIO's inputs may need different wiring.",
        "<b>Some things are gone.</b> On SystemCore, WPILib 2027 has no relays, analog outputs, counters, interrupts or analog gyros.",
        "<b>The gyro in swervedrive.json.</b> 2026, on the roboRIO: <code>\"imu\": {\"type\": \"canandgyro\", \"id\": 12, \"canbus\": \"\"}, \"invertedIMU\": false</code>. 2027, for SystemCore only: <code>\"gyro\": {\"type\": \"canandgyro_can\", \"id\": 12, \"canbus\": \"\"}, \"gyroAxis\": \"yaw\", \"gyroInvert\": false</code>. Each year's YAGSL skips the other's names without a word. In 2027 <code>canbus</code> counts: \"\" is port S0, \"0\" to \"4\" are S0 to S4. ReduxLib 2027 opens the gyro only through Linux's SocketCAN, so a Canandgyro crashes the simulator on a Windows laptop: give the simulator another gyro type.",
        "For the team: the navX comes off and the Canandgyro goes on; each subsystem names its CAN bus; every limit switch and sensor on an input is rewired and checked again; and the code moves to WPILib, REVLib and YAGSL 2027 once the vendors' libraries are out (docs/MIGRATION_2027.md)."],
      links: ["sc_intro", "syscorespec", "sc_removed", "wpidio", "sc_imu", "reduxgyro", "yagsl_schema", "yagsl_setup", "wpi_hw", "primer3161"] },
    steer_on_absolute: { title: "Steering on the absolute encoder", short: "Which sensor the SPARK's steering loop reads. YAGSL's default is the NEO 550's own encoder, copied from the absolute encoder at boot; useExternalFeedbackSensor() makes it read the absolute encoder itself.",
      figure: { src: "img/lesson/steer_on_absolute.svg", alt: "Two swerve modules seen from above, each with its NEO 550 beside it and a blue ring on the sensor its steering loop reads. A gear skips in both. Left, the loop reads the motor encoder: the wheel is knocked 25 degrees and stays there in red, because the loop still sees 0, until the encoder is copied again. Right, the loop reads the absolute encoder on the steering axle: it sees the wheel move and turns it straight back.", caption: "Reading the motor encoder, a skip goes unseen; reading the absolute encoder, it is fixed at once." },
      body: [
        "Each MAXSwerve module has two sensors that know its angle: the <b>motor encoder</b> inside the NEO 550, and the <b>absolute encoder</b> (REV's Through Bore) on the steering axle, plugged into the same SPARK MAX. The steering loop inside the SPARK reads only one of them.",
        "<b>YAGSL's default (2026.4.1):</b> the loop reads the motor encoder. At boot YAGSL reads the absolute encoder once and copies that angle into the motor encoder. After that the loop never looks at the absolute encoder.",
        "That works until something gets between them. A skipped gear tooth, a slipping pinion or a bad read at boot leaves the motor encoder sure of the wrong angle. The loop holds that wrong angle, and the module points off until the angle is copied again.",
        "<b>useExternalFeedbackSensor()</b> changes the sensor. It pushes each module's offset into its SPARK and switches the SPARK's steering loop to the absolute encoder. Now the loop reads the wheel's real angle, so a skip is seen and fixed at once.",
        "It needs two settings together. The angle conversion factor must be <b>360</b>: the absolute encoder turns once per turn of the wheel, so 360 turns its reading into degrees. And Sloth Tune's <code>steerFeedback</code> must be \"absolute\", so the robot code calls useExternalFeedbackSensor(). The config check flags one without the other: factor 360 alone leaves every module off by its own offset.",
        "<b>The cost:</b> the absolute encoder is coarser (about 0.35° a count, against the NEO 550's 0.18° through MAXSwerve's gears) and updates more slowly. And if its cable comes loose, the loop loses its sensor. Try it on blocks first, then run the steering test again.",
        "<b>The other fix</b> keeps the motor encoder and turns on <b>encoder auto-sync</b>: whenever the module is still and the two disagree by more than the deadband, YAGSL copies the absolute angle in again.",
        "In YAGSL 2026.8 and later, an absolute encoder plugged into the SPARK is always the loop's sensor, and there is no factor 360 to set. This lesson is about 2026.4.1, which the robots use."],
      links: ["yagsl_modules", "yagsl_schema", "revabs", "revtbe"] },
    yagsl: { title: "YAGSL", short: "Yet Another Generic Swerve Library: the swerve code our robots use. It reads every module's motors, encoders, offsets and gains from JSON files in the deploy folder, and drives the four modules from one speed command.",
      body: ["The robot code says how fast to go and turn; YAGSL works out each module's angle and wheel speed and sends them to the SPARKs. What it knows about the robot comes from the files in <span class=\"mono\">src/main/deploy/swerve</span>: one per module, plus the drive's own settings and gains.",
        "So most swerve problems are a line in those files: a CAN ID in the wrong module's file, an offset, a motor counting the wrong way. Sloth Tune reads the same files, checks them against the robot, and writes its fixes back to them.",
        "YAGSL also applies some corrections on its own, between the speed asked for and the wheels: see its skew and cosine compensation.",
        "<b>Starting a 2027 robot?</b> YAGSL's Guided Setup builds the whole folder step by step: each module's motors, encoder, location and offset, the gearing and the gains. It checks the files as you go, and Sloth Tune checks the same rules, such as which encoders each steering controller can read. Stuck on YAGSL itself? Ask on YAGSL's Discord."],
      links: ["yagsl_setup", "yagsl_modules", "yagsl_schema", "yagsl_discord"] },
    // UX 154: PDH, like YAGSL and CAN FD, is explained where the screens first use the word.
    pdh: { title: "PDH: the Power Distribution Hub", short: "REV's Power Distribution Hub: the battery feeds it through the main breaker, and it feeds each motor controller through that port's own breaker, on ports 0 to 23. It measures each port's current and reports it over CAN.",
      body: ["Every motor controller's power leads run to one PDH port, each with its own breaker sized to the wire. The PDH measures the current on every port and sends it over the CAN bus, so the code (and Sloth Tune) can see which port feeds which motor and how hard it works.",
        "It also has one switchable channel, 12 V at up to 15 A, that the code turns on and off: LED strips often hang there. Its TERM switch puts a CAN terminator at its end of the bus."],
      links: ["brk_pdh", "revpdh"] },
    yagsl_compensation: { title: "YAGSL's skew and cosine compensation", short: "Two corrections between the speed asked for and the wheels. Cosine compensation slows a wheel that is still turning; skew (angular velocity) compensation keeps drive-while-spinning paths straight.",
      figure: { src: "img/lesson/yagsl_compensation.svg", alt: "Top, a wheel turns from 90 degrees off its target to pointing at it, while the speed sent grows from none to the full speed asked for: the asked speed times the cosine of how far off it is. Bottom, two robots drive right along a dashed line while spinning one full turn: without skew correction the path bows away in red; with it the robot stays on the line in green.", caption: "Cosine: speed × cos(how far off). Skew: aim a little ahead of the spin." },
      body: [
        "<b>Cosine compensation</b> scales each wheel's speed by the cosine of how far it still is from the angle it should point. On target: all of the speed. 60° off: half. 90° off: none.",
        "Why: a wheel that is still turning would push partly sideways. YAGSL: driving it at full speed then wastes power and skids the wheel. Slowing it until it lines up keeps its push going the way it was asked.",
        "In YAGSL 2026.4.1 it is on by default (<code>useCosineCompensator</code> in each module's file), and <code>setCosineCompensator()</code> turns it on or off. YAGSL warns it can look odd in simulation, where wheels don't slip like real ones. (The linked YAGSL pages describe the 2026.8 rewrite, which can differ from 2026.4.1.)",
        "<b>Skew:</b> drive in a straight line while spinning, and the real path bows away from the line. Some of it stays even when everything is tuned, from the loop's delay.",
        "<b>Skew (angular velocity) compensation</b> aims the drive a little ahead of the spin. YAGSL takes the gyro's turn rate, multiplies it by a coefficient, and turns the asked direction by that much. A bigger coefficient leads more.",
        "It is off until you set it: <code>setAngularVelocityCompensation(teleop, auto, coefficient)</code>, with teleop and auto turned on separately. Sloth Tune applies it from <code>angularVelocityCompensation</code> in slothtune.json.",
        "To find the coefficient, drive straight while spinning and change it until the path straightens: the Tune tab's Gains, Skew correction (Chassis/AngVelCoeff), in 0.02 steps (the tool suggests -0.15 to 0.15 and the robot takes up to ±0.3; it is in seconds: the gyro's turn rate times it is how far ahead it aims). If the bow gets worse, flip its sign.",
        "Tune steering first. Slow steering also bends the path, and no coefficient fixes that."],
      links: ["yagsl_modules", "yagsl_drift"] },
    heading_correction: { title: "Heading correction: YAGSL's heading hold", short: "With it on, YAGSL keeps the robot facing the same way while it drives with the turn stick centered, using its heading PID. Off unless the code or slothtune.json turns it on.",
      figure: { src: "img/lesson/heading_correction.svg", alt: "Animated top view of two swerve robots driving up the field with the turn stick at 0. A bump twists both 10 deg: with heading correction off it stays 10 deg off; with it on, the heading PID turns it back, and when the driver turns, the held heading follows and is then held.", caption: "A bump twists the robot; heading correction turns it back to the held heading." },
      body: [
        "Drive straight with the turn stick centered and a robot can still twist a little: a weak corner, a bump, the carpet's grain. <b>Heading correction</b> notices and turns it back.",
        "<b>How YAGSL does it</b> (2026.4.1, in <code>SwerveDrive.drive()</code>): every loop, if the turn asked for is under a small deadband (0.01 rad/s) and the robot is asked to move (over 0.01 m/s), it replaces the turn with what its <b>heading PID</b> asks for to face the heading it was holding. Turning, or standing still, it only remembers the heading it has now: let go of the turn stick and that is the heading it holds.",
        "<b>The heading PID</b> is in <code>controllerproperties.json</code>, under <code>heading</code> (p, i, d). It reads the error in radians, the short way round (359° to 1° is 2°), and YAGSL multiplies its answer by the robot's top turn speed. So kP 0.4 asks for 40% of top turn speed for a 1 radian (57°) error, and about 7% for 10°. kD is per radian per second of change.",
        "The same PID also turns the robot to face a direction in YAGSL's drive-by-angle control, where a stick points the way the robot should face. YAGSL's example robot leaves heading correction off for turn-rate driving and notes it is meant for that kind of control; our robots drive with a turn-rate stick set to exactly 0 inside its deadband, so it does hold there when turned on.",
        "<b>It is off by default.</b> <code>setHeadingCorrection(true)</code> turns it on (with a second number, the deadband). Sloth Tune can set it from <code>\"headingCorrection\": {\"enabled\": true}</code> in slothtune.json, and the Tune tab's Heading correction gain turns it on or off live.",
        "<b>Not in autos that use setChassisSpeeds.</b> It is only in <code>drive()</code>; PathPlanner's autos on Peashooter drive through <code>setChassisSpeeds</code>, so there PathPlanner's own rotation PID holds the heading.",
        "<b>Tune it last.</b> Heading correction covers up a drivetrain fault (an offset a degree out, one weak corner) rather than fixing it, which is why Sloth Tune's Straight line test switches it off for its run. Pass the straight line first, then tune this.",
        "<b>Tuning it:</b> the Tune tab's Heading test drives out about 10 ft and back; a second into each leg the heading to hold jumps 10°, turned by the heading PID just as heading correction would. Goals: there in half a second (10-90%), past it by no more than 10%, steady inside 1° within a second, under 3/4° off after. Too slow: raise kP. Swings past: add kD, or lower kP. Auto-tune does those steps round by round.",
        "<b>Tune everything turns it on</b> at the end, but only when the straight line met every goal with it off and the heading PID met every goal; its Save writes the switch too. Either one missed: it says which and leaves it as it was."],
      links: ["yagsldrive", "yagslexample", "yagsl_drift"] },
    pathplanner_settings: { title: "PathPlanner's settings and the first auto", short: "PathPlanner plans from its own Robot Config, which must match the robot; the path-following PID lives in the code; and its classes should load at boot, or the first auto after a boot fails.",
      figure: { src: "img/lesson/pathplanner_settings.svg", alt: "A card lists PathPlanner's Robot Config: drive gearing, wheel radius, module offsets, drive motor and current limit must match the code; mass, MOI, wheel grip and true max drive speed are measured on the robot. Below, two timelines run from boot through disabled to auto. Built in autonomousInit with no warmup, the robot waits while PathPlanner loads its classes and falls behind the path's target. Built at boot with the warmup, the classes load while disabled and the robot follows on time.", caption: "Match the config to the robot, and let the classes load while the robot waits." },
      body: [
        "PathPlanner keeps its own description of the robot, the <b>Robot Config</b>, in its settings file, and the code loads it with <code>RobotConfig.fromGUISettings()</code>. Nothing keeps it in step with YAGSL's files: see \"PathPlanner's copy of the robot\".",
        "<b>Copy these from the code:</b> drive gearing (a reduction, so more than 1), wheel radius, drive motor, drive current limit, and the module offsets, which PathPlanner says must be the same ones the code's kinematics use. PathPlanner asks for meters and kilograms: a 3 in wheel has a radius of 1.5 in, 0.0381 m.",
        "<b>Measure these on the robot:</b> mass, with bumpers and battery; moment of inertia; the wheels' grip (COF), from the vendor or tuned until the wheels stop slipping; and the <b>true max drive speed</b>, driving straight as fast as it goes on a charged battery. PathPlanner: if you can't measure it, use about 85% of the module's free speed.",
        "The true max drive speed is not just a speed cap. PathPlanner: it tells it how much motor torque can really be used to speed the robot up.",
        "<b>The path-following PID</b> is in the code, not the file: <code>PPHolonomicDriveController</code> takes one PID for translation and one for rotation, and pushes the robot back onto the path when it drifts. PathPlanner's example uses kP 5.0 for both (meters per second per meter of error for translation, radians per second per radian for rotation).",
        "<b>The first auto after a boot.</b> PathPlanner: the first path command after a boot can be much slower than later ones, because every class it uses has to load (that's how Java works). Building an auto also reads its files. Done when auto starts, the robot sits still, then lurches after the path.",
        "<b>The fix</b>, as Peashooter does it: build the auto once when the code starts (PathPlanner: create all of your autos when code starts), and schedule <code>FollowPathCommand.warmupCommand()</code> at startup. It follows a made-up path in the background and never drives the robot.",
        "If the first auto after a boot doesn't run at all, check the robot's own auto pick (its chooser starts again on its default at every boot) and that the code had finished starting before Practice began. Sloth Tune's Troubleshoot covers all of this under \"The first auto after a boot fails or doesn't run; the second works\", and its config check flags an auto built late or a missing warmup.",
        "Controls Engineering in FRC places path tools on a ladder: model-free methods just steer toward the goal; PathPlanner draws a smooth curve and times it with a speed trapezoid within your limits, fast enough to re-plan mid-match; Choreo solves a full optimization with the robot's mass, inertia and motor limits for the quickest path it can really drive, but too slowly to re-plan on the fly. Either way, a path is only as good as the robot description it is given."],
      links: ["pp_config", "pp_build", "pp_follow", "cefrc"] },
    breaker_sizing: { title: "Breakers and current limits", short: "The 120 A main breaker shuts the robot off; each PDH channel's breaker protects its wire; the wire is sized to the breaker; the SPARK's current limit protects the motor. They work on different currents.",
      figure: { src: "img/lesson/breaker_sizing.svg", alt: "The power path from battery through the 120 A main breaker, the PDH with a 40 A channel breaker, a 12 AWG wire and a SPARK to the motor, numbered 1 to 4 with what each protects. Below, a motor held at an 80 A limit draws a battery current that grows with the duty cycle, past a dashed 40 A breaker line. Last, three heat bars for a 40 A breaker: at 40 A it holds, at 54 A it trips in about 70 s, at 80 A in about 18 s and then resets.", caption: "The breaker protects the wire; the current limit protects the motor." },
      body: [
        "Every robot has one <b>120 A main breaker</b> between the battery and the PDH (R609). It must be quick and safe to reach from outside the robot, because it is how the robot is turned off (R612).",
        "Each PDH channel has its own breaker, and each motor controller gets a channel to itself, with a breaker of 40 A at most (R621, Table 8-3). REV's PDH has 20 high-current channels for these, plus 3 low-current channels (15 A) and 1 switchable one.",
        "<b>The breaker protects the wire.</b> So the wire is sized to the breaker, not to the motor: a 31-40 A breaker needs 12 AWG or thicker, 21-30 A 14 AWG, 6-20 A 18 AWG (R622). The main path, battery to PDH, is 6 AWG or thicker (R609); the team's 4 AWG is thicker still.",
        "Every part of a channel's path must be rated for it too (R623). The team's WAGO splices (221-2401) are: REV rates them \"for robot circuits up to 12 AWG\", the wire of a 40 A channel.",
        "<b>A breaker trips on heat, not at an exact current.</b> REV: its rating is the most current at which it is guaranteed <i>not</i> to trip. REV's 40 A breaker holds 40 A for at least 30 minutes; at 54 A it trips in 30 s to 30 minutes (about 70 s); at 80 A, in 5 to 60 s (about 18 s). It resets itself once it cools.",
        "<b>The current limit protects the motor.</b> The SPARK's smart current limit caps the motor's current, which makes its torque and its heat. Team limits: NEO 550 20 A, NEO V1.1 60 A, NEO 2.0 and Vortex 80 A.",
        "<b>They watch different currents.</b> The breaker carries the battery's current; the limit holds the motor's. CTRE: battery current is about motor current × duty cycle. So an 80 A limit at 25% duty takes only about 20 A from the battery; at full duty the two are the same.",
        "That is why an 80 A limit can live on a 40 A breaker: short pushes over 40 A are what the breaker allows. A long hard push, like a stalled mechanism or a pushing match, heats it until it trips, and that motor stops until it cools. The PDH shows that channel's light red: solid while it is off, blinking if it tripped earlier."],
      links: ["frcmanual", "brk_pdh", "revpdh", "brk_rev", "brk_ds", "brk_ctre", "brk_pdhled"] },
    spark_firmware: { title: "SPARK firmware", short: "The program inside each SPARK. Update it with REV Hardware Client 2, keep it on 2026 firmware (26.x) while the code uses REVLib 2026, and check it after every swap.",
      figure: { src: "img/lesson/spark_firmware.svg", alt: "A laptop running REV Hardware Client 2 is plugged by USB into the PDH, which passes the update over the CAN bus to four SPARKs in turn; each one's light blinks white and yellow, then a green check and its version appear: 26.1.6 on a SPARK Flex, 26.1.5 on a SPARK MAX. Below, REVLib 2026 matches firmware 26.x, while firmware 27.0.0, for 2027, drops the conversion factors 2026 code uses; then three ways to check the firmware.", caption: "One USB cable reaches every SPARK on the CAN bus; keep them on 26.x for 2026 code." },
      body: [
        "Firmware is the program inside each SPARK MAX and SPARK Flex: its control loops, its limits, how it talks on CAN. REVLib, in the robot code, talks to it, so the two must be from the same year.",
        "<b>Update with REV Hardware Client 2</b> (RHC2) on a laptop. Plug one device in by USB-C; RHC2 finds it, downloads the newest firmware and updates it. Through that device (the bridge) it can update every SPARK on the CAN bus. The PDH works as a USB-to-CAN bridge too.",
        "RHC2 needs 2026 firmware (26.x) or newer, on the bridge too. A device on 2025 firmware or older shows as outdated and is updated through <b>Recovery Mode</b>: hold its Mode button while plugging in USB. Recovery erases its settings, so set them again after. The old REV Hardware Client can't become RHC2; install RHC2 separately.",
        "<b>Match it to REVLib.</b> The robots use REVLib 2026, which expects 2026 firmware; REVLib 2026.0.5 warns about any SPARK that isn't on it. The newest 2026 firmware is 26.1.5 for the SPARK MAX (March 12, 2026) and 26.1.6 for the SPARK Flex (March 16, 2026).",
        "<b>Don't jump ahead.</b> REV released firmware 27.0.0 on October 29, 2026. Its notes say it removes the position and velocity conversion factors, which YAGSL 2026 uses on every module. (YAGSL 2027, for SystemCore, has none: its physicalproperties.json gives <code>\"gearing\"</code>, the gear ratios and the wheel diameter in inches, where 2026 gave <code>\"conversionFactors\"</code>.) Keep 26.x until the code moves to REVLib 2027: RHC2's Update page lets you pick the version.",
        "<b>While it updates</b>, a SPARK's light blinks white and yellow (updating over CAN) or stays dark (USB update or Recovery Mode). Leave it powered until it finishes. White and blue means the update is retrying.",
        "<b>Check it:</b> RHC2 shows each device's firmware on its Summary page, and Sloth Tune's Motors tab lists every controller's firmware once the robot is connected, and flags one on 27.x as an error. Check after every controller swap, and update between events, not at one."],
      links: ["fw_rhc2", "fw_rhc2trouble", "fw_recovery", "fw_revlib", "fw_releases", "fw_led", "brk_pdh"] },
    math_algebra_trig: { title: "Algebra and trig for robots", short: "Solve for the number you don't know by doing the same thing to both sides. In a right triangle, an arm's height is its length x sin(angle) and its reach is its length x cos(angle).",
      figure: { src: "img/math/algebra-trig.svg", alt: "An arm 2.25 ft long turns about a pivot from 20 to 70 degrees and back. It is the long side of a right triangle: a blue reach leg along the floor shrinks as an orange height leg straight up grows, and a panel shows the angle in degrees and radians, the height and the reach.", caption: "Height = length x sin θ, reach = length x cos θ." },
      body: ["<b>Solving for an unknown.</b> A formula connects numbers; when one is missing, undo what is done to it, doing the same thing to both sides of the = so they stay equal, then check the answer. A drive wheel's speed is: speed = motor RPM ÷ G ÷ 60 x π x d. RPM is turns per minute, G is the gear ratio (motor turns per wheel turn), ÷ 60 turns minutes into seconds, and π x d is how far the wheel rolls in one turn (its circumference, d the diameter). To get G alone, multiply both sides by G and divide both by the speed: G = motor RPM x π x d ÷ (60 x speed).",
        "Worked example: a NEO's free speed is 5676 RPM, the wheel is 4 in across (π x 4 in = 12.57 in = 1.047 ft per turn), and you want 15 ft/s. G = 5676 x 1.047 ÷ (60 x 15) = 5944 ÷ 900, about 6.6 to 1. Free speed means nothing attached, so the loaded robot will be slower than 15 ft/s.",
        "<b>SOH-CAH-TOA.</b> In a right triangle (one corner is 90°), the longest side is the <b>hypotenuse</b>. Pick one of the other angles, θ (theta): the side across from it is the <b>opposite</b>, the side touching it is the <b>adjacent</b>. Then sin θ = opposite ÷ hypotenuse, cos θ = adjacent ÷ hypotenuse and tan θ = opposite ÷ adjacent. An arm is the hypotenuse: its height above the pivot is the opposite side and its reach out from the pivot is the adjacent side, so height = length x sin θ and reach = length x cos θ. A 2.25 ft arm raised 30° has height 2.25 x 0.5 = 1.125 ft (13.5 in) and reach 2.25 x 0.866 = 1.95 ft (23.4 in).",
        "<b>Degrees and radians.</b> Both measure angles. One radian is the angle you get by wrapping one radius around the circle; 180° = π radians, so 1 radian is about 57.3°. To convert, degrees x π ÷ 180 = radians. WPILib labels angles both ways, from -180° to 180°, and its swerve example gives spin in radians per second, so convert before you mix them.",
        "<b>The Pythagorean theorem.</b> In a right triangle, the two short sides squared add up to the long side squared: a² + b² = c², so c = √(a² + b²). A swerve module 11 in forward and 11 in left of the robot's center sits √(11² + 11²) = √242 = 15.6 in from it; WPILib's module locations are measured from that center. It also checks the arm: 1.125² + 1.95² = 5.06 = 2.25².",
        "<b>atan2, which way it points.</b> Going backwards, from x and y parts to an angle, use atan2(y, x): y goes first. It gives the angle from the +x direction, from -180° to 180°, and unlike tan⁻¹(y ÷ x) it can tell opposite directions apart. On a WPILib robot +x is forward, +y is left and counterclockwise is positive. A target 4 ft behind and 3 ft left is atan2(3, -4) = 143°: turn left 143°. tan⁻¹(3 ÷ -4) says -37°, pointing the wrong way."],
      links: ["mif_solve", "mif_circle", "revneo", "mif_trig", "mif_rad", "mif_pyth", "atan2wiki", "wpicoord", "swkin"] },
    math_vector_sum: { title: "Vectors and adding them", short: "A vector has a size and a direction, or an x part and a y part. Add vectors tip to tail, or add the x parts and the y parts: same answer.",
      figure: { src: "img/math/vector-sum.svg", alt: "Top-down robot with a blue arrow forward 12 ft/s and an orange arrow left 5 ft/s. The orange arrow slides so its tail sits on the blue tip, a green arrow draws from the robot to the orange tip (13 ft/s, the sum), then a table adds the x parts and y parts.", caption: "Tip to tail, or x plus x and y plus y: the same sum." },
      body: ["A <b>vector</b> is an amount with a direction: 12 ft/s forward is a vector, 12 ft/s alone is just a speed. It is drawn as an arrow: its length is the size and it points the way. You can also write it as its <b>x part</b> and <b>y part</b> (its components), like (12, 5). On a WPILib robot, x is forward and y is left.",
        "<b>Tip to tail.</b> To add two vectors, slide the second so its tail sits on the first one's tip. The sum is the arrow from the first tail to the last tip. A swerve robot driving forward at 12 ft/s while strafing left at 5 ft/s really moves along that sum arrow across the field.",
        "<b>By components.</b> Add the x parts together and the y parts together. Forward (12, 0) plus strafe (0, 5) is (12 + 0, 0 + 5) = (12, 5). The order doesn't matter: strafe then forward ends at the same tip.",
        "<b>Size and direction back from the parts.</b> The x and y parts are the legs of a right triangle, so the size comes from the Pythagorean theorem: √(12² + 5²) = √169 = 13 ft/s. The direction is atan2(5, 12) = 22.6° left of forward. That is what WPILib's ChassisSpeeds holds: a forward speed, a sideways speed and a spin.",
        "<b>Each swerve wheel is a sum too.</b> A module's vector is the robot's velocity plus a turning part. Spinning at ω (omega) radians per second moves a point r feet from the center at r x ω ft/s along its circle, at right angles to the line from the center; this is one place radians are required. Worked example: the robot drives 12 ft/s forward and spins left at 2 rad/s. The front-left module, 11 in forward and 11 in left, is 15.6 in = 1.30 ft out, so its turning part is 1.30 x 2 = 2.59 ft/s, pointing back and to the left at 45°: (-1.83, 1.83) ft/s. Its wheel vector is (12 - 1.83, 0 + 1.83) = (10.17, 1.83): √(10.17² + 1.83²) = 10.3 ft/s, pointed atan2(1.83, 10.17) = 10.2° left of forward. See From robot motion to four wheels."],
      links: ["mif_vec", "osx_vec", "wpicoord", "swkin", "osx_angvel", "wpipose"] },
    math_dot_product: { title: "Dot product: how much goes along", short: "a·b = ax·bx + ay·by = |a| |b| cos θ. It measures how much of one vector goes along another: positive under 90°, zero at 90°, negative past 90°.",
      figure: { src: "img/math/dot-product.svg", alt: "A blue velocity arrow of 10 ft/s turns from pointing at a target to pointing straight away and back, while its shadow on the line to the target shrinks from 10 ft/s, through 0 at right angles, to -10 ft/s, green while positive and red while negative, with the numbers worked out beside it.", caption: "The shadow along b: a·b = 10 x cos θ." },
      body: ["The <b>dot product</b> of two vectors a and b is one number, not a vector. With parts: a·b = ax·bx + ay·by, where ax is a's x part, by is b's y part, and so on, and a dot between two numbers means multiply. With sizes: a·b = |a| x |b| x cos θ, where |a| is a's length and θ is the angle between them. Both give the same number.",
        "<b>It measures how much goes along.</b> Shine a light straight down onto b: a's shadow on b is |a| x cos θ long. If b has length 1 (it only gives a direction), a·b is exactly that shadow. The robot's velocity dotted with a length-1 arrow toward a target is how fast the robot is closing on the target.",
        "Worked example: the robot moves at (12, 5) ft/s, and a target is 30 ft forward and 40 ft left. The target is √(30² + 40²) = 50 ft away, so the length-1 direction to it is (30 ÷ 50, 40 ÷ 50) = (0.6, 0.8). Then a·b = 12 x 0.6 + 5 x 0.8 = 7.2 + 4 = 11.2 ft/s: of its 13 ft/s, the robot closes on the target at 11.2 ft/s.",
        "<b>The sign tells the angle.</b> cos θ is positive under 90°, zero at exactly 90° and negative between 90° and 180° (on the unit circle, cos is the x part). So a·b > 0: they point roughly the same way. a·b = 0: at right angles. a·b < 0: more than 90° apart. Driving sideways to a target gives 0 ft/s toward it, however fast you go.",
        "<b>Swerve module flip.</b> Dot the way the wheel points with the way it must drive. If the answer is negative, the wheel points more than 90° away, so it is faster to reverse the wheel and turn the short way. WPILib's example: the wheel points at -89° and the robot asks for 90°, 179° apart; its optimize step drives the wheel backward at -90° instead, a 1° turn. See Module optimization.",
        "<b>Facing or not.</b> An AprilTag faces out of its printed side. Dot that facing direction with the direction from the tag to the camera: positive means the camera is in front of the tag; zero or negative means the camera sees it edge on or from behind."],
      links: ["mif_dot", "osx_vec", "mif_unit", "swkin", "mif_pyth"] },
    math_cross_product: { title: "Cross product: left or right, and torque", short: "In 2D, a×b = ax·by - ay·bx = |a| |b| sin θ. Its sign tells left from right, its size is the parallelogram's area, and torque = r × F.",
      figure: { src: "img/math/cross-product.svg", alt: "An arm turns from level on the right, through straight up, to level on the left and back, with its weight pulling straight down from its center of mass. A purple parallelogram with sides r and F shows the size of r × F; a torque bar and the numbers show it is -15 lb·ft (clockwise) when level on the right, zero straight up, and +15 lb·ft (counterclockwise) when level on the left.", caption: "Torque = r × F: most when level, none straight up, and the sign flips." },
      body: ["The <b>cross product</b> of two flat (2D) vectors is one signed number: a×b = ax·by - ay·bx, which also equals |a| x |b| x sin θ, where θ is the angle you turn from a to b, counterclockwise positive. Watch the order: b×a is the same size with the opposite sign.",
        "<b>The sign tells left from right.</b> Positive means b is counterclockwise from a (to its left); negative means clockwise (to its right); zero means they are in line. To turn toward a target, cross the robot's heading with the direction to the target. Worked example: facing (1, 0), with a target at (4, 3) ft: 1 x 3 - 0 x 4 = 3, positive, so turn left. WPILib also counts counterclockwise as positive, and atan2(3, 4) = 36.9° says how far. The dot product, 1 x 4 + 0 x 3 = 4 > 0, says the target is in front.",
        "<b>The size is an area.</b> |a×b| is the area of the parallelogram whose sides are a and b. It is biggest when they are at right angles (sin 90° = 1) and zero when they line up (sin 0° = 0).",
        "<b>Torque = r × F.</b> Torque is a twist. r is the arrow from the pivot to where the force pushes, F is the force, and counterclockwise torque is positive. An arm's weight acts at its center of mass. Worked example: the center of mass is 1.5 ft out and the arm weighs 10 lb. Level to the right, r = (1.5, 0) ft and F = (0, -10) lb, so r × F = 1.5 x (-10) - 0 x 0 = -15 lb·ft: a clockwise twist pulling the arm down. Raised 60°, r = (0.75, 1.30) ft and the torque is 0.75 x (-10) - 1.30 x 0 = -7.5 lb·ft, half as much. Straight up, r and F are in line and the torque is 0. That is why an arm's gravity feedforward follows cos(angle); see Arms (pivots).",
        "<b>In 3D</b>, the cross product of two vectors is a third vector at right angles to both. Its length is the same parallelogram area, and the right-hand rule gives its direction: point your index finger along a and your middle finger along b, and your thumb points along a × b. The flat version above is just the part that sticks straight out of the floor."],
      links: ["mif_cross", "osx_torque", "wpicoord", "mif_trig"] },
    math_matrix: { title: "Matrices: grids of numbers that do math in one step", short: "A matrix is a grid of numbers. Times a vector, each row meets the column: multiply matching numbers and add. Swerve uses one to turn the robot's motion into each wheel's.",
      figure: { src: "img/math/matrix.svg", alt: "A 2 by 2 matrix with rows 2, 1 and 1, 3 times the vector 3, 2. Row 1 lights up with the vector: 2 times 3 plus 1 times 2 is 6 plus 2, which is 8. Then row 2: 1 times 3 plus 3 times 2 is 3 plus 6, which is 9. The result 8, 9 builds one number at a time. Below: the same math as the equations 2x + 1y = 8 and 1x + 3y = 9, a note that order matters, and the swerve rows 1, 0, minus y and 0, 1, x.", caption: "Each row times the column gives one number of the answer." },
      body: ["A <b>matrix</b> is a grid of numbers in rows (across) and columns (down). Its size is rows × columns. Write down where each swerve module sits from the robot's center, one row per module with its x (ft, + forward) and y (ft, + left): front-left (1, 1), front-right (1, -1), back-left (-1, 1), back-right (-1, -1). That is a 4 × 2 matrix: 4 rows, 2 columns.",
        "<b>Adding</b> two matrices of the same size adds the numbers in matching spots. WPILib lets you spin a swerve robot around a point other than its center. Move that point 1 ft forward and every module's x drops by 1: the two front rows [1 1; 1 -1] minus [1 0; 1 0] give [0 1; 0 -1], so the front modules now sit right on the new center line.",
        "<b>Matrix times vector</b>: a vector here is a column of numbers, like a speed (vx, vy). Each row of the matrix meets the column: multiply the first numbers, multiply the second numbers, and add. With rows (2, 1) and (1, 3) times (3, 2): row 1 gives 2×3 + 1×2 = 8 and row 2 gives 1×3 + 3×2 = 9, so the answer is (8, 9). One row, one answer.",
        "That is the same as two equations at once. Say 2 bearings and 1 hex shaft weigh 8 oz, and 1 bearing and 3 shafts weigh 9 oz: 2b + 1s = 8 and 1b + 3s = 9. The matrix holds the numbers in front of b and s, the vector holds the unknowns, and the answer holds 8 and 9. The vector (3, 2) works in both, so a bearing is 3 oz and a shaft 2 oz.",
        "Two matrices can multiply too (row of the first times column of the second), but <b>order matters</b>: A × B is usually not B × A. With A = [1 1; 0 1] and B = [1 0; 1 1], A × B = [2 1; 1 1] but B × A = [1 1; 1 2]. On a robot, turning 90° then driving 2 ft does not end where driving 2 ft then turning does. The right-hand matrix is the step done first.",
        "<b>Swerve kinematics</b> is one matrix. For a module at x, y (ft) and a robot moving vx, vy (ft/s) while spinning at ω (omega, radians per second; 1 rad/s is about 57°/s): module vx = 1×vx + 0×vy - y×ω and module vy = 0×vx + 1×vy + x×ω. Front-left at (1, 1), robot going 4 ft/s forward and spinning 2 rad/s: module vx = 4 - 1×2 = 2 ft/s, module vy = 0 + 1×2 = 2 ft/s, so that wheel goes about 2.8 ft/s, angled 45°. WPILib's SwerveDriveKinematics stacks those two rows for every module into one matrix (it works in meters; the math is the same). Going back from four wheel readings to the robot has more equations than unknowns, so it takes the best fit."],
      links: ["osmatrix", "b3matmul", "swkin", "swkinsrc"] },
    math_transform: { title: "Transformations: turn and slide", short: "A transformation moves every point by the same rule: slide it (translation) or turn it (rotation). A pose is a position plus a heading, and a 2 × 2 rotation matrix does the turning.",
      figure: { src: "img/math/transform.svg", alt: "A square robot drives across a field grid in feet, turning as it slides: from (2, 2) facing 0°, to (5, 4) facing 45°, to (7, 7) facing 90°. Its own forward and left arrows turn with it, while a blue stick arrow, pushed away from the driver, keeps pointing the same way on the field. At each stop a panel shows the pose, the rotation matrix's numbers and the stick turned into the robot's own directions: 4 ft/s forward at 0°, 2.83 forward and 2.83 to its right at 45°, and 4 to its right at 90°.", caption: "The robot turns and slides; its arrows turn with it; the stick keeps pointing away from the driver." },
      body: ["A <b>transformation</b> is a rule that moves every point the same way. A <b>translation</b> slides: add the same (x, y) to every point. Slide a robot 2 ft along field x and 1 ft along field y, and a bumper corner at (3 ft, 4 ft) ends up at (5, 5). Odometry is a long string of small slides and turns.",
        "A <b>rotation</b> turns points around the origin by an angle θ (theta). WPILib counts angles counterclockwise as positive, with 0° along +x. The rotation matrix is R(θ) = [cos θ, -sin θ; sin θ, cos θ]. Turn the arrow (4, 0) by 90°: cos 90° = 0 and sin 90° = 1, so R × (4, 0) = (0×4 - 1×0, 1×4 + 0×0) = (0, 4). By 45° (cos and sin are both about 0.71) it is (2.83, 2.83): the same 4 ft long, pointed halfway.",
        "A <b>pose</b> is a position plus a heading: where the robot is and which way it faces. WPILib's Pose2d is a Translation2d (x, y) plus a Rotation2d (the heading). A robot at x = 5 ft, y = 4 ft facing 45° has the pose (5 ft, 4 ft, 45°). WPILib uses a pose for the robot on the field and also for things seen from the robot, like a vision target.",
        "<b>Field-relative driving</b> is a rotation. The stick says where to go on the field; the modules need it in the robot's own forward and left. So the code turns the stick arrow backward by the gyro angle, R(-θ). Facing 90° with the stick pushed 4 ft/s along field +x: R(-90°) = [0 1; -1 0], so (4, 0) becomes (0, -4): 0 forward and 4 ft/s to the robot's right, which is exactly field +x. A gyro that counts the wrong way turns every push the wrong way.",
        "A <b>Transform2d</b> is a step taken from a pose: a slide plus a turn, measured in the robot's own directions. WPILib adds one to a pose by turning the step by the pose's heading, then adding. From (5, 4) facing 90°, a step 2 ft forward turns into (0, 2), so the robot lands at (5, 6), still facing 90°. A camera's mount is a Transform2d too: if the camera sits 1 ft in front of the center and a tag says the camera is at (6, 4) facing 0°, undoing the mount puts the robot's center at (5, 4). WPILib notes Transform2d is how vision data turns into the robot's position on the field."],
      links: ["wpixform", "wpipose", "wpicoord", "wpitf2d", "b3matmul"] },
    math_field_to_motors: { title: "From a move on the field to every motor", short: "Turn the field move into the robot's frame, add each wheel's turning part, take each wheel's angle and speed, then turn those into a steering angle and a drive motor's rpm and volts.",
      figure: { src: "img/math/field-to-motors.svg", alt: "A swerve robot facing 30 degrees is asked for 8 ft/s toward red while turning left 90 degrees a second. Step by step: the move becomes 6.93 ft/s forward and 4.0 right in the robot's frame; at each wheel a blue move arrow and a purple turning arrow add to a green arrow; the wheels steer to their arrows; a table gives each wheel's angle, steering motor turns, speed, drive motor rpm and volts.", caption: "One move, four wheels: each gets its own angle and speed, then its motors' numbers." },
      body: ["The driver's stick, or an auto path, asks for a move on the <b>field</b>: \"8 ft/s toward the red wall, and turn left 90° a second.\" Each of the four wheels needs two numbers to do its part: which way to point (<b>steering</b>) and how fast to spin (<b>propulsion</b>, the drive motor). Every 20 ms the code works them out in the same few steps. Here they are on one example, with the robot facing 30°.",
        "<b>1. Field to robot.</b> The move is in field directions, but the wheels are bolted to the robot. So turn the move by minus the robot's heading (<span class=\"term\" tabindex=\"0\" data-learn=\"math_transform\">a rotation</span>): forward = vx cos θ + vy sin θ = 8 x 0.866 = <b>6.93 ft/s</b>; left = -vx sin θ + vy cos θ = -8 x 0.5 = -4.0, that is <b>4.0 ft/s to the right</b>. The turn, 90°/s = 1.571 rad/s, is the same in both frames. WPILib: <code>ChassisSpeeds.fromFieldRelativeSpeeds</code>.",
        "<b>2. Each wheel: the move plus the turn.</b> When a robot moves and turns at once, every point on it gets the move plus a turning part, ω × r: the turn rate times the distance out to that point, at right angles to the line out to it (<span class=\"term\" tabindex=\"0\" data-learn=\"math_cross_product\">the cross product</span>). Here each wheel sits 11 in (0.917 ft) forward or back and left or right of the center, so the turning part is 1.571 x 0.917 = 1.44 ft/s along each axis: its forward part is -ω x (how far left the wheel is), its left part ω x (how far forward). Front left: (6.93 - 1.44, -4.0 + 1.44) = (5.49, -2.56).",
        "Written for all four wheels at once that is one <span class=\"term\" tabindex=\"0\" data-learn=\"math_matrix\">matrix</span> times (vx, vy, ω): two rows per wheel, [1 0 -y] and [0 1 x]. WPILib: <code>SwerveDriveKinematics.toSwerveModuleStates</code>.",
        "<b>3. Each wheel's angle and speed.</b> From the wheel's (forward, left) arrow: angle = atan2(left, forward) and speed = √(forward² + left²) (<span class=\"term\" tabindex=\"0\" data-learn=\"math_algebra_trig\">trig</span> and <span class=\"term\" tabindex=\"0\" data-learn=\"math_vector_sum\">adding vectors</span>). Front left: atan2(-2.56, 5.49) = <b>-25.0°</b>, √(5.49² + 2.56²) = <b>6.06 ft/s</b>. Front right -17.0° at 8.75 ft/s, back left -44.7° at 7.73, back right -33.0° at 9.98: the wheel farthest out on the turning side goes fastest.",
        "<b>Two checks before the motors.</b> Too fast: if any wheel's speed is over the top speed (14.6 ft/s here), all four are scaled down by the same amount, so the robot still moves the way it was asked, only slower (<code>desaturateWheelSpeeds</code>). The short way round: a wheel more than 90° from its new angle points the other way and spins backward instead (<span class=\"term\" tabindex=\"0\" data-learn=\"module_flip\">the module flip</span>, <code>SwerveModuleState.optimize</code>).",
        "<b>4. The steering motor.</b> On a MAXSwerve the steering SPARK holds the angle read by the absolute encoder on the module (a Through Bore, turning 1:1 with the wheel), so its setpoint is the angle itself: -25.0°. To get there its NEO 550 turns 46.42 times for each turn of the wheel (9424:203 gearing): straight ahead to -25.0° is -25.0 ÷ 360 x 46.42 = <b>-3.22 motor turns</b>. Minus is clockwise, seen from above.",
        "<b>5. The drive motor.</b> A 3 in wheel rolls π x 3 in = 9.42 in (0.785 ft) a turn. 6.06 ft/s ÷ 0.785 ft = 7.72 wheel turns a second, 463 rpm; through the 5.08:1 gearing the NEO spins <b>2,350 rpm</b>. Our robots use other MAXSwerve pinions: Peashooter's 5.50:1 makes that 2,546 rpm and Black team's 4.71:1 2,180 rpm. (The code works in meters per second; the module's conversion factor does this division.) The SPARK gets that speed as its setpoint plus a <span class=\"term\" tabindex=\"0\" data-learn=\"feedforward\">feedforward</span> voltage, about kS + kV x speed = 0.15 + 0.82 x 6.06 = <b>5.1 V</b>, and its speed PID adds the little that is left. (kV here is 12 V over the 14.6 ft/s free speed; Sloth Tune measures the real one.)",
        "<b>In the code.</b> YAGSL's <code>driveFieldOriented</code> (or <code>drive</code> with field-relative on) runs every step above each loop, then sends each module its angle and speed. Odometry runs the chain backward: from the four wheels' measured angles and speeds to the robot's move, a best fit, since eight numbers give three."],
      links: ["swkin", "wpichassis", "wpixform", "revmaxswerve", "yagsldrive", "yagsl_modules", "swodom"] },
    math_determinant: { title: "The determinant: how much area changes", short: "For a 2 × 2 matrix [a b; c d] the determinant is ad - bc: how many times bigger areas get. Negative means flipped; 0 means squashed flat, with no inverse and no single answer.",
      figure: { src: "img/math/determinant.svg", alt: "The matrix's first column v = (2, 1) is a fixed blue arrow; its second column w moves. Together they make the parallelogram the unit square becomes. w = (-1, 1): ad - bc = 3. w slides to (1, 2): slanted but still 3. w swings to (2, 1), the same direction as v: 0, squashed flat onto one line. w moves to (1, -1): -3, the same size but flipped, drawn red. A bar tracks the area from 3 through 0 to -3.", caption: "Area 3, slanted and still 3, flat at 0, flipped at -3." },
      body: ["Every 2 × 2 matrix [a b; c d] has a number called its <b>determinant</b>: ad - bc. It says how many times bigger every area gets when the matrix moves the points. A matrix that stretches a field drawing 3 times wide and 2 times tall, [3 0; 0 2], has determinant 3×2 - 0×0 = 6: a 1 ft square on the drawing now covers 6 square feet.",
        "Watch the <b>unit square</b> (1 by 1). The matrix's first column is where its corner (1, 0) lands and the second column is where (0, 1) lands, so the square becomes a parallelogram with those two arrows as sides, and its area is the determinant. [2 1; 1 2] gives 2×2 - 1×1 = 3. Slanting the shape without changing its height keeps the area: [2 -1; 1 1] also gives 2×1 - (-1)×1 = 3.",
        "A <b>negative</b> determinant means the shape got flipped over, like turning a sheet of paper face down; the size is the number without its sign. [2 1; 1 -1] gives 2×(-1) - 1×1 = -3: three times the area, flipped. Mirroring y, [1 0; 0 -1], gives -1. That is what a gyro that counts clockwise (WPILib's convention is counterclockwise) does to every angle until you flip its sign back.",
        "A determinant of <b>0</b> means everything got squashed onto one line (or one point), and nothing can undo that: the matrix has <b>no inverse</b>. For equations, it means there is no single answer. Say you want a robot's x and y and one sensor reads x + y = 5, while a second, mounted the same way, reads 2x + 2y = 10. That is the same fact twice: [1 1; 2 2] has 1×2 - 1×2 = 0, and (2, 3) and (4, 1) both fit. A sensor aimed another way, x - y = 1, gives [1 1; 1 -1] with determinant -2, and only x = 3, y = 2 works.",
        "The <b>2D cross product</b> of two arrows (a, c) and (b, d) is the same ad - bc: the signed area of the parallelogram they make, positive when the second arrow is counterclockwise from the first. Robot code uses the sign to tell left from right: facing along (1, 0) with a target in the direction (3, 2), 1×2 - 3×0 = 2 is positive, so the target is to the left."],
      links: ["b3det", "b3inverse", "b3cross", "osinverse", "wpicoord"] },
    math_identity: { title: "The identity matrix: the one that changes nothing", short: "The identity matrix I has 1s on the diagonal and 0s everywhere else. Multiplying by it changes nothing, like multiplying by 1: it means no turn, the starting point for transforms, and what a matrix times its inverse gives.",
      figure: { src: "img/math/identity.svg", alt: "An arrow v = (3, 2) on a grid. Times the identity matrix (1, 0; 0, 1), row by row it gives 3 and 2 again, so it stays put. Then the 90° rotation matrix (0, -1; 1, 0) turns it to (-2, 3), and its inverse, the -90° rotation (0, 1; -1, 0), turns it back to (3, 2): the inverse times the rotation is the identity.", caption: "Times I, nothing moves; a turn and its inverse together are I." },
      body: ["The <b>identity matrix</b> I has 1s on the diagonal from top-left to bottom-right and 0s everywhere else: for 2 × 2, I = [1 0; 0 1]. Multiplying by it changes nothing, the way multiplying a number by 1 does. I × (3, 2) = (1×3 + 0×2, 0×3 + 1×2) = (3, 2). A swerve speed of (4 ft/s, 1 ft/s) times I is still (4, 1).",
        "<b>No rotation</b> is the identity. Put θ = 0° into the rotation matrix: cos 0° = 1 and sin 0° = 0, so R(0°) = [1 0; 0 1] = I. That is why a new Rotation2d in WPILib starts at 0°: it is the turn that does nothing. A field-relative robot facing 0° drives exactly where the stick points, because the field and the robot agree.",
        "The identity is where transforms <b>start</b>. WPILib's Transform2d() with nothing in it is the identity transform: it maps a pose to itself, so a robot at (5 ft, 4 ft, 90°) plus it is still at (5 ft, 4 ft, 90°). Steps added on top of it build up a robot's or a camera's transform, the same way a running total starts at 0.",
        "A matrix times its <b>inverse</b> is I: the inverse undoes it. Turn 90° with [0 -1; 1 0], then -90° with [0 1; -1 0]: row by row the product is [0×0 + (-1)×(-1), 0×1 + (-1)×0; 1×0 + 0×(-1), 1×1 + 0×0] = [1 0; 0 1]. For any 2 × 2, the inverse of [a b; c d] is 1/(ad - bc) times [d -b; -c a]: [2 1; 1 1] has ad - bc = 1, so its inverse is [1 -1; -1 2]. When ad - bc is 0 that fraction can't be done, which is why a determinant of 0 means no inverse. WPILib's Transform2d.inverse() undoes a transform, which is how a camera's mount can be taken back off to find the robot's center.",
        "A <b>Kalman filter</b> keeps a table P of how unsure it is about each number it tracks, such as position and speed. The diagonal holds how unsure it is about each one; the spots off the diagonal hold how their errors are linked. Starting P as a number times I says: equally unsure about each, and no links yet. FilterPy, a Python Kalman filter library, starts P as I, and its example multiplies it by 1000 to say very unsure: P = [1000 0; 0 1000]. Each measurement then shrinks it (see Blending guesses: the Kalman filter)."],
      links: ["osinverse", "b3inverse", "wpirot2d", "wpitf2d", "filterpykf", "kfnetmulti"] },
    math_derivative: { title: "Derivatives: how fast it is changing", short: "A derivative is a rate of change: the slope at one moment. Speed is the derivative of position. PID's D term pushes on the error's derivative.",
      figure: { src: "img/math/derivative.svg", alt: "An elevator's position curve rising 40 inches in 2 seconds. A straight line joins a point at 0.6 s to a second point that slides closer, and its slope, rise over run, reads 13.0, then 21.0, 27.6 and 33.1 in/s. When the gap is gone the line just touches the curve at 36.1 in/s. Then that touching line rides along the curve while the speed graph below is traced: high where the curve is steep, zero where it is flat.", caption: "Shrink the gap between the two points and the slope settles on one number: the speed at that moment." },
      body: [
        "Slope is <b>rise over run</b>. An elevator that climbs 12 in during 0.5 s moved 12 ÷ 0.5 = 24 in/s on average. On a graph of position against time, that is the slope of the straight line joining the two moments, called a <b>secant</b> line. The rise is the change in position (in) and the run is the change in time (s).",
        "An average hides the details: the elevator sped up and then slowed down inside that half second. So shrink the gap. In the figure, the point at 0.6 s is joined to a point 1.2 s later (slope 13.0 in/s), then 0.6 s later (21.0), 0.3 s (27.6) and 0.1 s (33.1). The slopes settle toward one number, 36.1 in/s. That number is the slope at a single moment, the <b>derivative</b>, and the line with that slope just touches the curve: the <b>tangent</b> line.",
        "Speed is the derivative of position: how fast the position changes. Acceleration is the derivative of speed: how fast the speed changes. Find the slope at every moment of the elevator's position graph and you get its speed graph (the bottom of the figure): high where the elevator moves fast, zero once it stops at the top. The units come from rise over run: in ÷ s = in/s for speed, and (in/s) ÷ s = in/s² for acceleration.",
        "Robot code can't shrink the gap to nothing. It reads the sensor once a loop, every 20 ms (0.02 s), so its smallest gap is one loop. WPILib's PIDController does exactly this with the <b>error</b> (target minus measured): rate = (this error - last error) ÷ 0.02 s. Example: last loop an elevator was 10.0 in from its target, this loop 9.6 in. Rate = (9.6 - 10.0) ÷ 0.02 = -20 in/s: the error is shrinking 20 in every second. Because it compares this loop with the last, the answer describes the middle of that 20 ms, so it is about 10 ms old.",
        "Dividing by a small time makes small things big: dividing by 0.02 is the same as multiplying by 50. Say an arm is holding perfectly still but its sensor jitters by 0.05 in from one loop to the next. The code's rate is 0.05 ÷ 0.02 = 2.5 in/s of motion that never happened, and it changes sign every loop. Smoothing helps, but WPILib notes that the more a filter cuts noise, the more delay it adds: see the <span class=\"term\" tabindex=\"0\" data-learn=\"velocity_filter\">speed filter</span>.",
        "PID's D push is <span class=\"term\" tabindex=\"0\" data-learn=\"kD\">kD</span> × the error's rate of change. As the elevator rushes toward its target the error shrinks fast, its rate is a big negative number, and D pushes back against the motion, like the damper on a door closer: the faster it moves, the harder D brakes. With kD = 0.01 V per in/s, the -20 in/s above gives 0.01 × -20 = -0.2 V, a light brake. The same kD turns the 2.5 in/s of jitter into 0.025 V that flips every loop, which is why too much kD makes a mechanism buzz."],
      links: ["osderiv", "osrates", "pid", "pidc", "wpipidsrc", "wpifilters", "cefrc"] },

    math_integral: { title: "Integrals: adding up the area", short: "An integral adds something up over time: the area under its curve. Robot code adds one thin slice, error × 0.02 s, every loop. PID's I term pushes on that total.",
      figure: { src: "img/math/integral.svg", alt: "An arm's error stays at 2 inches, then falls to zero. Every 20 ms loop a thin purple rectangle, error times 0.02 s, fills in under the error curve. Below, the running sum climbs as a staircase and an I push bar beside it grows with it; when the error reaches zero the sum and the push stop growing and hold at 2.02 inch-seconds and 1.01 V. A footer names P, I and D as now, past and future.", caption: "Each loop adds one slice. When the error is gone, the sum stops growing and the I push holds steady." },
      body: [
        "An <b>integral</b> adds a quantity up over time. Drive a robot at 5 ft/s for 3 s and it goes 5 × 3 = 15 ft. On a graph of speed against time that is a rectangle 5 ft/s tall and 3 s wide, and its area, 15 ft, is the distance. Distance is the integral of speed: the reverse of the <span class=\"term\" tabindex=\"0\" data-learn=\"math_derivative\">derivative</span>, where speed was the derivative of position.",
        "When the speed changes, chop the time into thin slices. Each slice is nearly a rectangle, height × width, so add up all the slices and you have the area under the curve. A drive wheel speeding up from 0 to 10 ft/s works the same way: slice its speed graph into 0.1 s pieces, add speed × 0.1 s for each, and you have how far it rolled. Thinner slices fit the curve better.",
        "Robot code gets its slices for free: one per loop, 0.02 s wide. Every loop WPILib's PIDController adds <b>error × 0.02 s</b> to a running total. Worked example: an arm sags 2 in below its target and stays there for 1 s. At 50 loops a second that is 50 slices of 2 in × 0.02 s = 0.04 in·s each (inch-seconds: inches times seconds), so the total is 50 × 0.04 = 2 in·s: the same as one rectangle 2 in tall and 1 s wide.",
        "PID's I push is <span class=\"term\" tabindex=\"0\" data-learn=\"kI\">kI</span> × that total. A small error that stays, a <b>steady-state error</b> such as an arm sagging under gravity because P's push near the target is too small to hold it up, makes the total climb every loop, so the I push grows until it lifts the arm. Then the error is zero, the slices have no height, and the total stops changing: the I push holds steady and now holds the arm up by itself. In the figure, kI = 0.5 V per in·s turns a total of 2.02 in·s into 1.01 V. If the arm overshoots, the error flips sign, those slices count as negative, and the total shrinks.",
        "The danger is <span class=\"term\" tabindex=\"0\" data-learn=\"integral_windup\">integral windup</span>. After a big move the error is large for a long time and the motor is already at full power, so more push does nothing, but the total keeps growing anyway. When the arm reaches its target, all that stored push carries it past, and it overshoots until the total unwinds. WPILib's fixes: a small kI (zero if you can), clearing the total when far from the target (an <span class=\"term\" tabindex=\"0\" data-learn=\"iZone\">IZone</span>), or a cap on it. For sag WPILib says a feedforward is almost always better: gravity is predictable.",
        "P, I and D look at the same error three ways: <b>now, past and future</b>. P pushes on the error now, how far off the arm is this loop. I pushes on the past, every slice added up. D pushes on where the error is heading, its slope. WPILib and Controls Engineering in FRC both mention this classic picture, then describe the terms another way: P drives the position error to zero, D the speed error, and I the added-up error."],
      links: ["osareas", "osdefint", "pid", "pidc", "issues", "wpipidsrc", "cefrc"] },
    mech_multi_arm: { title: "Two-jointed arms", short: "A shoulder and an elbow (or an arm and a wrist) fold small and reach far. Each joint's gravity load depends on both angles, so the code works out each joint's gravity push itself.",
      figure: { src: "img/mech/arm-two-joint.svg", alt: "A two-jointed arm unfolds from stowed inside the frame perimeter to hold a piece at a high goal inside the extension limit, then folds back; red gravity arrows hang from each link's center of mass; two bars on one scale show the shoulder's gravity torque far bigger than the elbow's; at the goal a dashed elbow-down pose reaches the same point; a joint-angle map shades the poses that hit something and a dot rides a straight path through the safe region", caption: "The shoulder carries both links, the elbow only its own. The same point has two answers." },
      body: ["A two-jointed arm has a shoulder on the robot and an elbow partway out (or an arm and a wrist). It folds inside the frame and still reaches high. <b>Forward kinematics</b> turns the two angles into where the end is; <b>inverse kinematics</b> goes the other way, from a goal point to the two angles. FRC 997's arm paper and FRC 6328's 2023 arm code both do it with plain trigonometry.",
        "<b>Gravity, joint by joint.</b> Measure the shoulder angle from level and the elbow angle from the upper arm. The elbow holds only the forearm: the forearm's weight x the distance from the elbow to its center of mass x cos(shoulder angle + elbow angle). The shoulder holds both: cos(shoulder angle) x (the upper arm's weight x its center-of-mass distance + the forearm's weight x the upper arm's length), plus the elbow's term. Both depend on both angles; as Chief Delphi's two-jointed arm dynamics whitepaper puts it, the two joints' feedforwards are not independent. In the figure's example (upper arm 3 lb and 24 in, forearm 2 lb and 20 in), the shoulder needs 104 in-lb with everything level and the elbow at most 20 in-lb. Fast moves add more terms (each link's inertia, and how the swinging links push on each other); 6328's code works out the whole model for each setpoint.",
        "<b>REV's kCos is for one joint.</b> It multiplies by the cosine of that one mechanism's own position (0 = level), so it can't see the other joint. Leave kCos at 0, compute each joint's gravity torque in code from both angles, turn it into volts for that motor and gearbox (997: volts = torque x the maximum voltage / (motor stall torque x gear ratio)), and pass that as the SPARK's arbitrary feedforward, in volts, with each setpoint. Feedback per joint cleans up what the model misses, like friction. See Arms (pivots) for the one-joint version.",
        "<b>Plan the move in joint angles.</b> Draw the map from Safe moves for arm and elevator, with the shoulder angle across and the elbow angle up, and shade every pose that hits the robot or the floor or reaches past the extension limit. The rules limit how far a robot reaches and from how many sides: 997's floor intake had to pull in before its arm scored out the front. Moving both joints together along a straight line in the map is fastest; moving one joint first (fold, then swing) is slower but easy to check. 997 found paths between waypoints with Dijkstra's algorithm and limited each joint's speed and acceleration on its own. 6328 used planned paths for big moves, went straight only for small ones, and shut the arm off if a joint fell more than 20 degrees behind.",
        "<b>Two answers for one point.</b> Most points the arm can reach have two answers: elbow up and elbow down, with opposite elbow angles. Points at the very edge of reach have one, and points farther than the two links' total length (or closer than their difference) have none. Pick one answer and stay with it; going from one to the other swings the elbow through straight, so plan that as its own move. 6328's code mirrors a goal that is behind the shoulder, solves it in front, and checks each answer with forward kinematics before using it.",
        "<b>An absolute encoder on each joint.</b> 997 points out that the motors' own encoders sit behind a large gear reduction with lash, and forget their position at power-off. Read each angle at the joint instead: 6328 read a duty-cycle absolute encoder on each joint and set the motor encoders from them at startup. REV's Through Bore Encoder has that absolute (duty cycle) output."],
      links: ["arm997", "armdyn", "arm6328", "revff", "revtbe"] },
    mech_conveyor: { title: "Conveyors and indexers", short: "A belt carries pieces in a row from the intake toward the shooter. Beam breaks keep them spaced and say when the row is full; a motor pulling hard without turning is a jam.",
      figure: { src: "img/mech/conveyor-belt.svg", alt: "A belt conveyor with a motor on the drive pulley, an idler pulley and a tensioner; each piece the entry beam break sees moves the belt one space, until the first reaches the end beam break and the row holds; one piece is fed to the shooter, then the next jams; below, the motor current shows short start spikes, a low running current and the jam held over 20 A for 0.3 s while the belt speed is zero", caption: "One space per piece, the end sensor stops the row, and a jam is current without motion." },
      body: ["A conveyor carries pieces along a path inside the robot; when it also spaces them and feeds them out one at a time, it is an <b>indexer</b>. A belt holds the piece on top and bottom, so you control it the whole way from intake to shooter. FRC 1138's notes give the cost: belts are heavy and can be wrecked in a high-contact match.",
        "<b>Belts.</b> <i>Round</i> polyurethane belt looks like a cord and rides in rollers with a channel; REV's ION round belt is 6 mm (0.24 in) thick, cut to length and heat-welded into a loop, and REV pitches it for intakes and conveyors. <i>Flat</i> polyurethane belts (polybelt), usually 1 to 2 in wide, ride on crowned pulleys whose raised middle keeps them centered, and weld the same way. <i>Timing</i> belts have teeth, so they can't slip, but come only in set lengths, so the pulleys need an exact center distance or a tensioner. REV's RT25 timing belt has a 1/4 in pitch, the same as #25 chain.",
        "<b>Tension.</b> Cut a welded belt short so it stretches tight: REV says about 8% short, FIRST's intake guide about 10%. Game Manual 0 warns that a loose timing belt skips teeth or falls off, and one that is too tight can burn out the motor. Wrap at least 90 degrees around each pulley, 180 or more if you can. A tensioner, a pulley you can slide against the belt, takes up slack you can't design out.",
        "<b>Speed.</b> The belt moves at the pulley's surface speed: pi x diameter x revolutions per second. A 1.5 in pulley at 600 RPM (10 a second) moves the belt 3.14 x 1.5 x 10 = 47 in/s, about 3.9 ft/s. One Chief Delphi team measured 2 in wheels at 32 revolutions a second as about 17 ft/s. The same RPM on a bigger pulley moves faster. Many conveyors simply run at a set voltage; REV's velocity control holds a set speed instead, the same speed loop as a roller (kV and kS, plus some kP).",
        "<b>Spacing with beam breaks.</b> A beam break at the entry sees each new piece; the belt moves one space, far enough for the next one to fit, and stops. A second beam break at the end sees the first piece arrive: the row is full, so stop taking more (FRC 3468's plan on Chief Delphi, 2020). Run a debouncer on each sensor so one flicker isn't read as a piece. On the field, stray light has fooled IR beam breaks that worked in the pit: teams shielded them, kept the emitter and receiver under about 10 in apart, and checked the match log.",
        "<b>Jams.</b> A jammed belt is powered but not turning, so its current climbs toward stall. Sloth Tune's after-the-match check calls it a jam when a mechanism motor is powered at 3 V or more, pulling 20 A or more, turning under 60 RPM, for 0.3 s or more. The 0.3 s matters: every start pulls a short spike past 20 A too. Your code can use the same test to stop the belt before the motor heats or a piece is chewed. A conveyor that takes pieces in faster than it lets them out jams too (Chief Delphi, 2020 intake compression and speed)."],
      links: ["idx1138", "firstintake", "revroundbelt", "revbelts", "gm0belt", "cdrollspeed", "revvel", "cdindexsense", "wpidebounce", "cdbeamir", "cdrollmatch"] },
    mech_handoff: { title: "Handoffs", short: "One mechanism passes a piece to the next. Start the receiver first, let the giver push, and stop the giver the moment the receiver's sensor sees the piece.",
      figure: { src: "img/mech/handoff.svg", alt: "An intake hands a long flat piece to a shooter's feeder: the feeder's rollers start first, the intake's rollers push the piece across, both pairs hold it during the overlap at the same surface speed, the intake's beam break clears, the feeder's beam break trips and both motors stop; a timing diagram below shows the feeder motor, intake motor, intake sensor and feeder sensor with steps 1, 2 and 3", caption: "Receiver first, then the giver; the receiver's sensor says stop." },
      body: ["Some robots pass a piece from the intake to the part that scores it, a shooter's feeder or an arm's claw: a <b>handoff</b> (FRC 1138's notes). For a moment both hold the piece: the <b>overlap</b>, from one pinch point to the next. The two sets of rollers must be closer together than the piece is long, or it drops into the gap: FRC 3161 found its note couldn't cross a large gap between its feed and intake rollers at a shallow angle, and FRC 8013 pushed its elevator out a full note's width so the note would clear into the shooter.",
        "<b>Match the surface speeds in the overlap.</b> Both pairs grip the piece at once, so if one moves faster it drags the piece against the other: it squeezes, scuffs or twists. FRC 3161 traced notes flipping to a gap that let the note dip and to rollers running at different speeds. Work out each surface speed from its diameter and RPM (see Conveyors and indexers); the same gearing on a bigger roller is faster. Match them, or make the receiver a little faster so it pulls; Chief Delphi posters warn that a front roller faster than the one behind it brings pieces in faster than they leave, which jams.",
        "<b>A sensor on each side.</b> The giver's sensor clearing says the piece left; the receiver's sensor tripping says it arrived. FRC 3467 put beam breaks in both its intake and its feeder in 2024, after finding that watching for current spikes was slower and less dependable. FRC 8013 used one on its end effector and one in its shooter.",
        "<b>The order.</b> (1) Start the receiver first, so it is already at speed when the piece reaches it; FRC 3161 fed a note as soon as its shooter wheels reached their target RPM. (2) The giver pushes the piece across. (3) The moment the receiver's sensor sees the piece, stop the giver (and the receiver too, if it holds the piece there); FRC 8013 moved on the moment its shooter's beam break tripped. Stopping the giver then is what keeps a second piece from following the first in. Write it as a small state machine, or a WPILib command sequence that waits for each sensor.",
        "<b>Timeouts.</b> A step that waits for a sensor that never trips waits forever: WPILib warns that if a command in a sequence never finishes, the next one never starts. Give each step a time limit (withTimeout, or until with a timer) a few times longer than a normal handoff, and when it runs out, stop both mechanisms and tell the driver.",
        "<b>What goes wrong.</b> <i>Stuck halfway:</i> the giver's sensor is clear but the receiver's never trips, so the piece sits in the gap; back both off and try again, or give the driver control. <i>Double feed:</i> the giver kept running after the receiver had its piece and pushed a second one in. <i>Speed mismatch:</i> the piece scuffs, flips or comes out crooked, and a shooter fed crooked shoots wide; FRC 3161 found even small feed differences changed its shots. Beam breaks can be fooled by stray light on the field too (see Conveyors and indexers)."],
      links: ["idx1138", "cd3161", "cd8013", "cd3467", "cdrollmatch", "wpicompose"] },
    ramsete: { title: "What a Ramsete controller is (going deeper)", short: "Ramsete steers a tank drive back onto its path. It measures the miss from the robot's own seat, then changes how fast it drives and how fast it turns.",
      figure: { src: "img/lesson/ramsete.svg", alt: "Top view. A tank-drive robot starts behind and to the right of a target point that moves along a curved path. Its miss is drawn from the robot's own seat: a red leg straight ahead, a green leg out to its left, and a purple dashed arrow for the direction the path wants it to face. Ramsete turns it hard toward the path and speeds it up; the legs shrink to nothing as it merges and rides along with the target. A faint robot with a larger b merges sooner. Readouts show the three errors, Ramsete's speed and turn rate, and the left and right wheel speeds.", caption: "Ahead, sideways and heading, measured from the robot's seat; Ramsete answers with speed and turn rate." },
      body: ["A tank drive (WPILib calls it a differential drive) can't slide sideways. When it is off to the side of its path, the only fix is to turn toward the path and drive back onto it. Ramsete is a controller built for exactly that job, and you will still meet it in WPILib's docs and in older robot code.",
        "Every loop it takes four things: the robot's pose from odometry, and from the trajectory the pose the robot should be at right now, the speed v it should be driving and the turn rate omega it should be turning. It returns a corrected v and omega (in WPILib, a ChassisSpeeds whose sideways part is always zero). Differential drive kinematics turns those two into wheel speeds: the left side gets v minus omega times half the track width, the right side v plus it, and each side's own velocity loop chases its number.",
        "In words: Ramsete measures the miss from the robot's own seat, split three ways: how far the target is <b>ahead</b>, how far it is off to the <b>side</b>, and how far the robot's <b>heading</b> is from the path's. Being behind or ahead changes the speed. Being off to the side or pointed wrong changes the turn rate. How hard it corrects grows with how fast the path is moving.",
        "As a formula (in meters, radians and seconds; _d means the path's own value): v = v_d cos(heading error) + k (ahead error), and omega = omega_d + k (heading error) + b v_d sinc(heading error) (sideways error), where sinc(x) = sin(x)/x and the gain k = 2 zeta sqrt(omega_d&#178; + b v_d&#178;). Notice the sideways term is multiplied by v_d and k shrinks with it: on a path that is standing still, Ramsete can't fix a sideways miss at all. In the figure it even turns past the path's direction on purpose (the heading error swings to about -13 deg) to cut back in, then straightens out.",
        "It has two knobs. WPILib says a larger <b>b</b> makes it close the gap more aggressively, like a proportional term, and a larger <b>zeta</b> (kept between 0 and 1) gives more damping. The defaults, b = 2.0 and zeta = 0.7, are well tested when your distances are in meters, so most teams never change them; the faint robot in the figure uses b = 5 and merges sooner. These knobs only shape the corrected speeds: the wheels still need their own feedforward and PID to follow them.",
        "Its status today: WPILib's Ramsete page says it has been deprecated and points you to the LTV Unicycle Controller, which has more intuitive tuning, and the API marks RamseteController deprecated since 2025 and due for removal. LTVUnicycleController takes the same inputs and returns the same v and omega, but you tune it by saying how much error you will accept in x, y and heading and how much speed and turn rate you will spend fixing it. Controls Engineering in FRC now teaches these time-varying (LTV) controllers for tank drives instead (sections 8.7 and 8.8).",
        "A swerve needs none of this. It can slide sideways, so Controls Engineering in FRC's advice (section 8.6.3) is that controllers built for drives that can't slide should not be used on ones that can: they give worse results. A swerve follows a path with three plain loops on x, y and heading (see Following a path with swerve, and Why swerve doesn't need Ramsete)."],
      links: ["wpiramsete", "ramseteapi", "ltvuni", "diffkin", "ramsetepdf", "ramsetepaper", "cefrc"] },
  };

  // Phrases in plain text that link to a lesson, longest first. Used for guide steps and advice.
  const TERMS = [
    ["AWG", "wire_gauge"], ["Powerpole", "crimp_powerpole"], ["SB50", "crimp_sb50"], ["Anderson connector", "crimp_sb50"], ["Molex", "crimp_molex_sl"], ["WAGO", "wago_lever"], ["lever nut", "wago_lever"], ["lead-acid", "lead_acid"], ["AGM", "lead_acid"], ["sulfation", "lead_acid"],
    ["LiPo", "battery_types"], ["LiFePO4", "battery_types"], ["BMS", "battery_types"], ["cascade", "mech_elevator"], ["rigging", "mech_elevator"],
    ["efficiency", "motor_efficiency"], ["Hall sensor", "hall_effect"], ["quadrature", "encoder_quadrature"], ["Coriolis", "gyro_mems"], ["accelerometer", "accelerometer"], ["pull-up", "pull_resistor"],
    ["pull-down", "pull_resistor"], ["debounc", "contact_bounce"], ["bounce", "contact_bounce"], ["limit switch", "limit_switch"],
    ["break-beam", "break_beam"], ["beam break", "break_beam"], ["time-of-flight", "time_of_flight"], ["pole pair", "pole_pairs"],
    ["brushless", "brushed_brushless"], ["outrunner", "inrunner_outrunner"], ["free speed", "motor_basics"], ["stall torque", "motor_basics"],
    ["static friction", "kS"], ["feedforward", "feedforward"], ["dead time", "dead_time"], ["rise time", "rise_time"],
    ["overshoot", "overshoot"], ["settling", "settling_time"], ["left over", "steady_state_error"], ["stops short", "steady_state_error"],
    ["steady-state error", "steady_state_error"], ["oscillat", "oscillation"], ["ringing", "oscillation"], ["saturat", "saturation"], ["flat out", "saturation"],
    ["current limit", "current_limit"], ["ramp rate", "ramp_rate"], ["windup", "integral_windup"], ["wind up", "integral_windup"], ["IZone", "iZone"],
    ["absolute encoder", "absolute_encoder"], ["motor encoder", "motor_encoder"], ["offsets", "offset"], ["offset", "offset"], ["inverted", "inversion"],
    ["inversion", "inversion"], ["gear ratio", "gear_ratio"], ["gearing", "gear_ratio"], ["speed filter", "velocity_filter"], ["velocity filter", "velocity_filter"],
    ["auto-sync", "encoder_sync"], ["deadman", "deadman"], ["on blocks", "environment"], ["carpet", "carpet_scrub"], ["setpoint", "setpoint"],
    ["kP", "kP"], ["kD", "kD"], ["kI", "kI"], ["kS", "kS"], ["kV", "kV"], ["kA", "kA"], ["kG", "kG"], ["kCos", "kG"], ["PID", "feedback"], ["battery", "voltage_sag"],
    ["motion profile", "motion_profile"], ["trapezoid", "trapezoid_profile"], ["MAXMotion", "maxmotion_position"], ["heat estimate", "heat_estimate"],
    ["derate", "derate"], ["stall", "stall"], ["bevel gear", "bevel_gear"], ["straight-edge", "straight_edge"],
    ["coast", "coast_mode"], ["redeploy", "redeploy"], ["slip current", "slip_current"], ["traction", "traction"], ["slip", "traction"], ["CAN bus", "can_bus"],
    ["terminator", "can_termination"], ["termination", "can_termination"], ["power leads", "power_path"], ["PDH port", "power_path"], ["battery side", "battery_current"], ["camera mount", "camera_mount"], ["moment of inertia", "moment_of_inertia"], ["field survey", "field_survey"], ["wiggle test", "wiggle_test"], ["keep the wheels still", "hold_still"], ["hand check", "hand_check"],
    ["system identification", "system_id"], ["measuring run", "system_id"], ["least squares", "least_squares"], ["LQR", "lqr"], ["SIMC", "simc"],
    ["voltage compensation", "voltage_compensation"], ["hold band", "hold_band"], ["Nelder-Mead", "nelder_mead"], ["expected improvement", "bayes_search"], ["Gaussian process", "bayes_search"], ["Explore first", "explore_grid"], ["NetworkTables", "networktables"], ["arbitration", "can_arbitration"],
    ["CAN FD", "can_fd"], ["bus load", "can_load"], ["dashboard", "dashboards"],
    ["useExternalFeedbackSensor", "steer_on_absolute"], ["steerFeedback", "steer_on_absolute"], ["angular velocity compensation", "yagsl_compensation"], ["cosine compensation", "yagsl_compensation"], ["AngVelCoeff", "yagsl_compensation"], ["heading correction", "heading_correction"], ["Set Team Number", "team_numbers"], ["Team Number Setter", "roborio_team"], ["Imaging Tool", "roborio_imaging"], ["VH-109", "radio_program"], ["setHeadingCorrection", "heading_correction"], ["heading PID", "heading_correction"], ["REV Hardware Client", "spark_firmware"], ["SPARK firmware", "spark_firmware"], ["Robot Config", "pathplanner_settings"], ["warmupCommand", "pathplanner_settings"], ["warmup", "pathplanner_settings"], ["main breaker", "breaker_sizing"], ["breaker", "breaker_sizing"], ["FIRST Driver Station", "first_ds_2027"], ["Gamepad tab", "first_ds_2027"], ["Smart I/O", "systemcore_2027"], ["SystemCore", "systemcore_2027"], ["Canandgyro", "canandgyro"], ["navX", "canandgyro"], ["MXP", "systemcore_2027"], ["skew", "yagsl_compensation"], ["YAGSL", "yagsl"], ["PDH", "pdh"],
  ];

  // ---------------------------------------------------------------- the hover card
  const tip = document.createElement("div");
  tip.className = "learn-tip";
  tip.setAttribute("role", "tooltip");
  tip.id = "learn-tip";
  tip.hidden = true;
  document.body.appendChild(tip);
  let hideTimer = null, anchor = null;

  // Decision 280: the robot project's FRC year, when the app knows it (App.state.year or
  // project_year: 2027, "2027" or "2027_alpha7"), else null. Unknown, a picture for one year shows
  // beside the other's, each labeled with its year.
  function year() {
    const s = (typeof App !== "undefined" && App.state) || {};
    const y = parseInt(String(s.year ?? s.project_year ?? ""), 10);
    return y > 2000 && y < 3000 ? y : null;
  }
  const forYear = f => {
    const y = year();
    return !f.year || y == null || (f.year >= 2027 ? y >= 2027 : y < 2027);
  };
  // A small 2027 picture beside a Guide or Day step that uses the Driver Station ("status",
  // "gamepad"...): it opens The 2027 FIRST Driver Station. Nothing on a robot known to be older.
  function pic27(k) {
    const f = Y27[k];
    if (!f || !forYear(f)) return "";
    return `<figure class="pic27"><button type="button" class="pic27-b" data-lesson="first_ds_2027" data-tip-text="Opens the lesson: The 2027 FIRST Driver Station">
        <img src="${esc(f.src)}" alt="${esc(f.alt)}" loading="lazy"></button>
      <figcaption class="small muted">${esc(f.caption)} <span class="fig-credit">${f.credit}</span></figcaption></figure>`;
  }

  // A lesson's figures (drawings, each {src, alt, caption}): full size in the lesson; the first, small,
  // on a hover card, so a tip about a crimp shows the crimp.
  // A lesson may have both: its own drawing (figure) first, then the rest (figures), each for this
  // robot's year (decision 280: a 2027 picture hides on a robot known to be from before 2027).
  const figuresOf = l => !l ? [] : [...(l.figure ? [l.figure] : []), ...(l.figures || [])].filter(forYear);
  // The drawings animate and loop (Stuart 12-10: "make all animated graphics loop"; decision 121 had
  // them play once). WCAG 2.2.2 wants motion that runs past 5 s to be pausable, so each has Pause, which
  // shows the drawing's own still frame, and Replay, which starts it again from the beginning. Each holds
  // still on its own when the computer is set to reduce motion (Chromium passes that into an SVG in an <img>).
  // A lesson's own figures load at once (an open lesson with several pictures left the lower ones
  // unloaded until scrolled to); a hover card's thumbnail waits until it shows.
  const figEl = (f, cls, lazy = true) => `<img class="${cls}" src="${esc(f.src)}" alt="${esc(f.alt)}"${lazy ? ` loading="lazy"` : ""}>`;
  const thumb = l => {
    const f = figuresOf(l)[0];
    return f ? `<figure class="lt-fig">${figEl(f, "learn-thumb")}${f.caption ? `<figcaption>${esc(f.caption)}</figcaption>` : ""}</figure>` : "";
  };
  // A card with a drawing is wide, not tall: the words on the left, the drawing and its caption on
  // the right. One without stays a narrow column.
  // In touch mode (touch.js) the card ends in a Close button: a tap outside the card would also
  // press whatever is under that finger.
  const layout = (text, fig) => {
    tip.classList.toggle("wide", !!fig);
    // Always drawn, shown by the mode (style.css .if-touch): a card stays right when the hand changes.
    const close = `<div class="learn-foot if-touch"><button class="btn small" data-learn-close>Close</button></div>`;
    return fig ? `<div class="lt-text">${text}${close}</div>${fig}` : text + close;
  };
  function card(key, extra) {
    const l = L[key];
    if (!l) return layout(extra ? `<div>${esc(extra)}</div>` : "", "");
    return layout(`${extra ? `<div class="learn-extra">${esc(extra)}</div>` : ""}
      <div class="learn-title">${esc(l.title)}</div><div>${esc(l.short)}</div>
      <button class="learn-more" data-lesson="${esc(key)}">Lesson →</button>`, thumb(l));
  }

  // A control's tip: what it does, how it works, and its lesson when there is one. "now" is a
  // live line some controls add (data-tip-now), such as the battery's last measurement.
  function tipCard(t, now) {
    const [what, how, key] = t;
    const l = key && L[key];
    return layout(`${now ? `<div class="learn-extra">${esc(now)}</div>` : ""}<div class="learn-what">${esc(what)}</div>
      ${how ? `<div class="learn-how">${esc(how)}</div>` : ""}
      ${l ? `<button class="learn-more" data-lesson="${esc(key)}">Lesson: ${esc(l.title)} →</button>` : ""}`, l ? thumb(l) : "");
  }
  // data-tip-text: a card of its own words, for a mark drawn with its numbers in it (the field survey's
  // tags): an SVG <title> shows only to a resting mouse, never to a finger.
  const TIP_SEL = "[data-learn], [data-tip], [data-tip-text]";
  const tipOf = el => (typeof TIPS !== "undefined" && el.dataset.tip && TIPS[el.dataset.tip])
    || (el.dataset.tipText ? [el.dataset.tipText, "", null] : null);

  // Below the thing it describes, or above it when there's no room below: never over it, or the
  // card would take the click meant for the control (it flipped above the control's bottom edge).
  function place(x, below, above = below) {
    tip.style.left = "0px"; tip.style.top = "0px";
    const r = tip.getBoundingClientRect();
    const vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
    let left = Math.min(Math.max(8, x - r.width / 2), vw - r.width - 8);
    let top = below + 14;
    if (top + r.height > vh - 8) top = Math.max(8, above - r.height - 14);
    tip.style.left = left + window.scrollX + "px";
    tip.style.top = top + window.scrollY + "px";
  }

  // The card on screen, by what it explains. The same card again (the page repainted the control under
  // the mouse, a live line changed, the mouse moved along a graph) keeps its drawing, so the drawing's
  // animation runs on instead of starting over: only the live line changes.
  let shown = null;
  const keep = (sig, extra) => {
    if (tip.hidden || sig !== shown) return false;
    const x = tip.querySelector(".learn-extra");
    if (x && extra) { x.textContent = extra; return true; }
    return !x && !extra;
  };

  // Decision 154: while a test runs no card opens (a lesson card covered the gains column during a
  // live test), except the one line on a control that is off for it: why it is off (app.js).
  const busy = () => typeof App !== "undefined" && !!App.busy;
  function showFor(el) {
    cancelShow();
    // Explain on (decision 156): the line at the foot already says what a control does, so its card
    // would say it twice. A lesson term (no tip of its own) keeps its card: that is where its lesson is.
    if (explainOn && tipOf(el)) return;
    // Decision 261 (Stuart 12-07: tips "when you are running an auto tune"): the auto-tune panel's own
    // cards (data-tip-live) open mid-test: reading them is all a person does while the rounds run.
    const live = el.hasAttribute("data-tip-live");
    if (busy() && !live && !el.hasAttribute("data-test-locked")) return;
    const t = tipOf(el), key = el.dataset.learn;
    if (!t && !L[key] && !busy()) return;
    clearTimeout(hideTimer);
    anchor = el;
    el.setAttribute("aria-describedby", "learn-tip");
    if (busy() && !live) {
      if (keep("busy", el.dataset.tipNow)) return;
      shown = "busy";
      tip.innerHTML = layout(`<div class="learn-extra">${esc(el.dataset.tipNow || "A test is running.")}</div>`, "");
      tip.hidden = false;
      const rb = el.getBoundingClientRect();
      place(rb.left + rb.width / 2, rb.bottom, rb.top);
      return;
    }
    // Decision 219: an icon chip's whole words (data-say, app.js setChip) lead its live line.
    const now = [el.dataset.say, el.dataset.tipNow].filter(Boolean).join(". ");
    const sig = t ? "tip:" + (el.dataset.tip || el.dataset.tipText) : "learn:" + key, extra = t ? now : el.dataset.learnText;
    if (keep(sig, extra)) return;
    shown = sig;
    tip.innerHTML = t ? tipCard(t, extra) : card(key, extra);
    tip.hidden = false;
    // Inside a [data-tip-clear] row (Tune's pickers), the card opens below the whole row, or above it,
    // so it never covers the toggles next to the one it explains.
    const r = el.getBoundingClientRect(), clear = el.closest("[data-tip-clear]");
    // Inside a [data-tip-side] block (Tune's gain boxes), the card opens beside the whole block, level
    // with the field: below it, it covered the next row's boxes (kD under kP) while you typed.
    // Inside a dialog it opens beside the whole dialog: below a button it hid the buttons next to it.
    const side = el.closest("[data-tip-side]") || el.closest(".modal-box");
    if (side) { placeBeside(side.getBoundingClientRect(), r.top); return; }
    const b = clear ? clear.getBoundingClientRect() : r;
    place(r.left + r.width / 2, b.bottom, b.top);
  }

  // Right of the block, or left of it when the screen has no room on the right; never over it.
  function placeBeside(box, y) {
    tip.style.left = "0px"; tip.style.top = "0px";
    const r = tip.getBoundingClientRect();
    const vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
    let left = box.right + 14;
    if (left + r.width > vw - 8) left = box.left - r.width - 14;
    if (left < 8) { place(box.left + box.width / 2, box.bottom, box.top); return; }
    const top = Math.min(Math.max(8, y), vh - r.height - 8);
    tip.style.left = left + window.scrollX + "px";
    tip.style.top = top + window.scrollY + "px";
  }

  // For things drawn on a canvas: a lesson key plus the specific sentence about this moment.
  function showAt(key, clientX, clientY, extra) {
    if (busy()) { if (shown && shown !== "busy") hide(); return; }
    clearTimeout(hideTimer);
    anchor = null;
    if (keep("learn:" + key, extra)) return;
    shown = "learn:" + key;
    tip.innerHTML = card(key, extra);
    tip.hidden = false;
    place(clientX, clientY);
  }

  function hideSoon() {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => {
      tip.hidden = true;
      if (anchor) anchor.removeAttribute("aria-describedby");
      anchor = null; shown = null;
    }, 220);
  }
  function hide() { cancelShow(); clearTimeout(hideTimer); tip.hidden = true; anchor = null; shown = null; }

  // Decision 154: a card waits for the pointer to rest (HOVER_MS), so sweeping across the page opens
  // nothing; leaving first cancels it. Once a card is up, the next control's shows at once. Keyboard
  // focus waits only FOCUS_MS: Tab is deliberate.
  const HOVER_MS = 500, FOCUS_MS = 150;
  let showTimer = null, pending = null;
  function showSoon(el, ms) {
    if (pending === el) return;
    clearTimeout(showTimer);
    pending = el;
    showTimer = setTimeout(() => { pending = null; if (el.isConnected) showFor(el); }, ms);
  }
  function cancelShow() { clearTimeout(showTimer); showTimer = null; pending = null; }

  // A touch screen: a phone's (hover: none), or the laptop's touch mode (touch.js: a finger was the
  // last thing used). finger(e): a mouse event that a finger's tap made (its compatibility mouseover
  // and mousedown), which must not open a card over the control that finger just pressed.
  const touch = () => (typeof Touch !== "undefined" && Touch.on()) || !!(window.matchMedia && matchMedia("(hover: none)").matches);
  const finger = e => typeof Touch !== "undefined" && Touch.fromTouch(e);
  // With a mouse, the card lets clicks through to the control beneath it (style.css), so a card that
  // sits over the next control never takes its click. While the pointer is inside the card, though,
  // the card stays: it doesn't switch to the control beneath, so its lesson link can be reached.
  const inCard = (x, y) => {
    if (tip.hidden) return false;
    const r = tip.getBoundingClientRect();
    return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  };
  // Decision 156: a card opens for a pointer that moved onto a control, never for a control that
  // moved under a resting pointer. Connect reflows the header and the browser then reports a
  // mouseover at the very spot of the last mousemove: the Robot mode card popped over the stage bar.
  let lastX = null, lastY = null;
  document.addEventListener("mousemove", e => { lastX = e.clientX; lastY = e.clientY; }, true);
  document.addEventListener("mouseover", e => {
    if (!touch() && inCard(e.clientX, e.clientY)) { clearTimeout(hideTimer); return; }
    if (finger(e)) return;   // a tap: its card comes from a press and hold (below), or a tap on a term
    if (!touch() && e.clientX === lastX && e.clientY === lastY) { cancelShow(); return; }
    const el = e.target.closest && e.target.closest(TIP_SEL);
    if (el) {
      if (el === anchor) clearTimeout(hideTimer);
      else if (!tip.hidden && !touch()) showFor(el);   // a card is up: the next one at once
      else showSoon(el, HOVER_MS);
    } else if (!e.target.closest || !e.target.closest(".learn-tip")) { cancelShow(); if (anchor) hideSoon(); }
  });
  // The pointer left the window before the card's delay ran out: nothing opens.
  document.addEventListener("mouseout", e => { if (!e.relatedTarget) cancelShow(); });
  // Keyboard focus shows the card; a mouse click on a button or tab does not (it would sit over
  // the page until something else took focus). Text fields always count: you are about to type.
  // Not on a touch screen: a tap on a field focused it and opened a card over the tabs, which then
  // took the next tap. There a tap on a term (the click handler below) still shows its card.
  document.addEventListener("focusin", e => {
    if (touch()) return;
    if (typeof Touch !== "undefined" && Touch.recent()) return;   // a tap's focus, before touch mode is on
    const el = e.target.closest && e.target.closest(TIP_SEL);
    if (el && (e.target.matches(":focus-visible") || e.target.matches("input:not([type=checkbox]), textarea"))) showSoon(el, FOCUS_MS);
  });
  document.addEventListener("mousedown", e => {
    cancelShow();   // a click is not a rest: the card that was waiting does not open over the page
    if (finger(e)) return;   // a tap: the click below decides
    if (anchor && e.target.closest && e.target.closest(TIP_SEL) === anchor) hide();
    // A click through the card, onto the control beneath, is done with the card.
    else if (!touch() && inCard(e.clientX, e.clientY) && !(e.target.closest && e.target.closest(".learn-tip"))) hide();
  });
  // A finger moves focus with every tap and hold: the hold that opens a card blurs the control tapped
  // before it, which must not shut that new card. By touch the card goes by Close or a tap elsewhere.
  document.addEventListener("focusout", e => {
    if (typeof Touch !== "undefined" && Touch.recent()) return;
    if (e.target.closest && e.target.closest(TIP_SEL)) { cancelShow(); hideSoon(); }
  });
  tip.addEventListener("mouseenter", () => clearTimeout(hideTimer));
  tip.addEventListener("mouseleave", e => { if (!finger(e)) hideSoon(); });
  // Esc also aborts any running test (app.js); that is deliberate, since stopping is always safe.
  // Closing a card takes the key (preventDefault), so app.js sends no ABORT for it unless a test runs.
  document.addEventListener("keydown", e => { if (e.key === "Escape") { if (!tip.hidden) e.preventDefault(); hide(); closeDrawer(); } });
  document.addEventListener("click", e => {
    if (e.target.closest && e.target.closest("[data-learn-close]")) { hide(); return; }
    const more = e.target.closest && e.target.closest("[data-lesson]");
    if (more) { e.preventDefault(); hide(); open(more.dataset.lesson); return; }
    const el = e.target.closest && e.target.closest(TIP_SEL);
    if (!el) { if (!e.target.closest || !e.target.closest(".learn-tip")) hide(); return; }
    // Inputs and buttons keep their job; their tip shows on hover, on focus, on a press and hold, and
    // in Explain mode. A tap never both presses a control and opens its card.
    // Measured from what was pressed, not from the block with the tip: a radio (or its label) inside a
    // fieldset with a tip selects, and opens nothing.
    const ctl = e.target.closest("input, select, button, textarea, a[href], label");
    if (el.matches("input, select, button, textarea") || el.closest("button") || (ctl && el.contains(ctl))) {
      // A finger on another control is done with the card it held open (no mousedown came first).
      if (!tip.hidden && el !== anchor && (touch() || e.pointerType === "touch")) hide();
      return;
    }
    if (el.closest("label")) {
      // A lesson term inside a label: by touch its tap shows its card instead of ticking the label's
      // box; a click keeps the label's job (the term's card comes on hover).
      if ((touch() || e.pointerType === "touch") && el.matches(".term, [data-learn]")) { e.preventDefault(); showFor(el); }
      return;
    }
    // A tap on a touch screen shows the card (it has the lesson link); a click on a term opens the lesson.
    if (touch() || e.pointerType === "touch" || !L[el.dataset.learn]) { showFor(el); return; }
    hide(); open(el.dataset.learn);
  });
  // Touch (touch.js): a press and hold on anything with a card shows it, or with Explain on, its
  // label; the click that follows the hold is dropped, so holding a button never presses it.
  document.addEventListener("slothtune:press", e => {
    if (e.defaultPrevented) return;
    const el = e.target.closest && e.target.closest(TIP_SEL);
    if (!el || el.closest(".learn-tip, .explain-line") || e.target.closest("[data-blink]")) return;   // blinks.js has its own
    e.preventDefault();
    if (explainOn && (tipOf(el) || el.hasAttribute("data-test-locked"))) explainFor(el);
    else showFor(el);
  });

  // ---------------------------------------------------------------- the lesson drawer
  const drawer = document.createElement("aside");
  drawer.className = "learn-drawer";
  drawer.setAttribute("aria-label", "Control theory lessons");
  drawer.hidden = true;
  document.body.appendChild(drawer);
  // Expand: the lesson takes most of the screen (its drawings at full size); Shrink puts it back at
  // the side. Remembered for this viewer; Esc or the close button hides it either way.
  try { drawer.classList.toggle("wide", localStorage.getItem("slothtune.learn.wide") === "on"); } catch (e) { /* storage blocked */ }
  const wideBtn = () => {
    const on = drawer.classList.contains("wide");
    return `<button class="btn small" data-lwide="1" aria-pressed="${on}">${on ? "Shrink" : "Expand"}</button>`;
  };

  function lessonHtml(key) {
    const unit = UNITS.find(u => u.lessons.includes(key));
    const idx = unit ? unit.lessons.indexOf(key) : -1;
    const next = unit && unit.lessons[idx + 1];
    return `<div class="row spread">
        <button class="btn small" data-lindex="1">← All lessons</button>
        <span class="row">${wideBtn()}<button class="btn small" data-lclose="1" aria-label="Close lessons">✕</button></span></div>
      ${unit ? `<div class="muted small">${esc(unit.title)}</div>` : ""}
      ${article(key)}
      ${next ? `<button class="btn" data-lesson="${esc(next)}">Next: ${esc(L[next].title)} →</button>` : ""}
      <p class="small muted">Esc closes this, and also stops any running test.</p>`;
  }

  // A lesson's own words and drawings: the drawer shows them, and so does the Learn tab (book.js).
  function article(key) {
    const l = L[key];
    if (!l) return "";
    return `<h2>${esc(l.title)}</h2>
      <p class="learn-short">${esc(l.short)}</p>
      ${figuresOf(l).map(f => `<figure class="learn-fig"><a href="${esc(f.src)}" target="_blank" rel="noopener">${figEl(f, "learn-fig-art", false)}</a>
        <div class="row learn-fig-foot">${f.caption || f.credit ? `<figcaption class="small muted">${f.caption ? esc(f.caption) : ""}${f.credit ? ` <span class="fig-credit">${f.credit}</span>` : ""}</figcaption>` : ""}
          ${/\.svg$/i.test(f.src) && !f.still ? `<button class="btn small" data-pause aria-pressed="false" data-tip="learn.pause">Pause</button>
            <button class="btn small" data-replay data-tip="learn.replay">Replay</button>` : ""}</div></figure>`).join("")}
      ${(l.body || []).map(p => `<p>${p}</p>`).join("")}
      ${[].concat(l.trainer || []).map(t => `<div class="trainer" data-trainer="${esc(t)}"></div>`).join("")}
      ${l.see ? `<div class="callout"><b>On the graphs:</b> ${esc(l.see)}</div>` : ""}
      ${l.try ? `<div class="callout"><b>Try it:</b> ${esc(l.try)}</div>` : ""}
      ${(l.links || []).length ? `<div class="small"><b>Read more</b><ul>${l.links.map(k => `<li><a href="${LINK[k][0]}" target="_blank" rel="noopener">${esc(LINK[k][1])}</a></li>`).join("")}</ul></div>` : ""}
      ${l.credit ? `<p class="small muted">${esc(l.credit)}</p>` : ""}`;
  }

  function indexHtml() {
    return `<div class="row spread"><h2>Lessons</h2>
        <span class="row">${wideBtn()}<button class="btn small" data-lclose="1" aria-label="Close lessons">✕</button></span></div>
      <p class="small muted">From the hardware up: motors, sensors and wiring first, then the network, driving and testing safely, calibrating, and then control - feedforward before feedback, as WPILib teaches it. Every underlined word in the tool opens one of these.</p>
      ${UNITS.map(u => `<div class="learn-unit ${u.locked && !secondOrderReady() ? "locked" : ""}"><h3>${esc(u.title)}</h3>
        ${u.locked && !secondOrderReady() ? `<p class="small muted">Unlocks once steering and drive pass their first-order goals in the Checklist. You can still read ahead.</p>` : ""}
        <div class="learn-list">${u.lessons.map(k => `<button class="chip learn-chip" data-lesson="${k}">${esc(L[k].title)}</button>`).join("")}</div></div>`).join("")}`;
  }

  function secondOrderReady() { return typeof Guide !== "undefined" && !!Guide.firstOrderDone && Guide.firstOrderDone(); }

  // A drawing's Pause and Replay, in the drawer and in the Learn tab (book.js). Pause shows the
  // drawing's own still frame: its reduce-motion rule made to apply always, loaded from a copy of the
  // file (a drawing in an <img> can't be paused from outside). Replay, or Play, loads the file afresh,
  // so its story starts from the beginning. True when the click was one of them.
  const plain = src => String(src || "").replace(/[?].*$/, "");
  function figButton(e) {
    const t = e.target.closest && e.target.closest("[data-replay], [data-pause]");
    if (!t) return false;
    const fig = t.closest("figure"), img = fig && fig.querySelector("img"), pause = fig && fig.querySelector("[data-pause]");
    if (!img) return false;
    const play = () => {
      if (img.dataset.file) { URL.revokeObjectURL(img.src); img.src = img.dataset.file; delete img.dataset.file; }
      img.src = plain(img.getAttribute("src")) + "?r=" + Date.now();
      if (pause) { pause.textContent = "Pause"; pause.setAttribute("aria-pressed", "false"); }
    };
    if (t.hasAttribute("data-replay") || img.dataset.file) { play(); return true; }
    const file = plain(img.getAttribute("src"));
    fetch(file).then(r => r.text()).then(svg => {
      const still = svg.replace(/@media\s*\(prefers-reduced-motion:\s*reduce\)/g, "@media all");
      img.dataset.file = file;
      img.src = URL.createObjectURL(new Blob([still], { type: "image/svg+xml" }));
      pause.textContent = "Play";
      pause.setAttribute("aria-pressed", "true");
    }).catch(() => {});
    return true;
  }
  drawer.addEventListener("click", figButton);

  // Decision 156 (WCAG 2.4.11): nothing that takes focus sits hidden under the drawer. At the side,
  // on a laptop, the screen gives up the drawer's width (body.learn-side in style.css) and keeps
  // working beside it: read a lesson while you tune. Expanded, it covers the screen, so the screen
  // behind it is inert; the header and the stage bar above it stay live (ABORT, Hold to run). On a
  // phone it is the whole screen, so it is a dialog like #modal: all else inert but the pinned ABORT,
  // Tab stays inside, Esc closes it and focus goes back to what opened it.
  const PHONE = window.matchMedia ? matchMedia("(max-width: 600px)") : { matches: false };
  const STAYS_LIVE = ["abort-pin", "modal", "toast", "learn-tip", "explain-line"];
  function drawerMode() {
    const shown = !drawer.hidden, phone = shown && PHONE.matches;
    const wide = shown && !phone && drawer.classList.contains("wide");
    document.body.classList.toggle("learn-side", shown && !phone && !wide);
    if (phone) { drawer.setAttribute("role", "dialog"); drawer.setAttribute("aria-modal", "true"); }
    else { drawer.removeAttribute("role"); drawer.removeAttribute("aria-modal"); }
    const behind = phone ? [...document.body.children].filter(el => el !== drawer && el.tagName !== "SCRIPT" && !STAYS_LIVE.includes(el.id))
      : wide ? [document.querySelector("main")] : [];
    document.querySelectorAll("[data-drawer-inert]").forEach(el => {
      if (!behind.includes(el)) { el.inert = false; delete el.dataset.drawerInert; }
    });
    behind.forEach(el => { if (el && !el.inert) { el.inert = true; el.dataset.drawerInert = "1"; } });
  }
  if (PHONE.addEventListener) PHONE.addEventListener("change", drawerMode);
  // A dialog keeps Tab inside it: from the last control to the first, and back (as app.js does #modal).
  document.addEventListener("keydown", e => {
    if (e.key !== "Tab" || drawer.getAttribute("aria-modal") !== "true" || drawer.hidden) return;
    const all = [...drawer.querySelectorAll("button, [href], input, select, textarea, summary, [tabindex]:not([tabindex='-1'])")]
      .filter(el => !el.disabled && el.getClientRects().length);
    if (!all.length) return;
    const first = all[0], last = all[all.length - 1], at = document.activeElement;
    if (e.shiftKey && (at === first || !drawer.contains(at))) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (at === last || !drawer.contains(at))) { e.preventDefault(); first.focus(); }
  });

  let opener = null;
  function open(key) {
    if (drawer.hidden) opener = document.activeElement;
    drawer.innerHTML = key && L[key] ? lessonHtml(key) : indexHtml();
    if (typeof Trainers !== "undefined") Trainers.mount(drawer);   // a lesson's try-it simulators
    drawer.hidden = false;
    drawerMode();
    drawer.scrollTop = 0;
    const first = drawer.querySelector("h2");
    if (first) { first.tabIndex = -1; first.focus(); }
  }
  function closeDrawer() {
    if (drawer.hidden) return;
    drawer.hidden = true;
    drawerMode();
    // Back to what opened it. Lessons in the Help menu is hidden once the menu closes, so its focus()
    // does nothing and focus fell to the page: then Help itself takes it.
    if (opener && document.contains(opener)) opener.focus();
    if (opener && document.activeElement !== opener) {
      const help = document.getElementById("help");
      if (help && opener.closest && opener.closest(".help-menu")) help.focus();
    }
    opener = null;
  }
  drawer.addEventListener("click", e => {
    if (e.target.closest("[data-lclose]")) closeDrawer();
    else if (e.target.closest("[data-lindex]")) open(null);
    else if (e.target.closest("[data-lwide]")) {
      const on = !drawer.classList.contains("wide");
      drawer.classList.toggle("wide", on);
      drawerMode();
      try { localStorage.setItem("slothtune.learn.wide", on ? "on" : "off"); } catch (err) { /* storage blocked */ }
      $$("[data-lwide]", drawer).forEach(b => { b.textContent = on ? "Shrink" : "Expand"; b.setAttribute("aria-pressed", String(on)); });
    }
  });

  // ---------------------------------------------------------------- helpers for other tabs
  // Escapes plain text and underlines the first mention of each known term.
  function link(text, max = 4) {
    let html = esc(text);
    const used = new Set();
    let count = 0;
    for (const [phrase, key] of TERMS) {
      if (count >= max || used.has(key) || !L[key]) continue;
      const re = new RegExp(`(^|[^\\w>])(${phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\w*)`, phrase.length <= 3 ? "" : "i");
      const m = re.exec(html);
      if (!m) continue;
      // Not inside a tag we already inserted.
      const before = html.slice(0, m.index);
      if ((before.match(/<span/g) || []).length !== (before.match(/<\/span>/g) || []).length) continue;
      const at = m.index + m[1].length;
      html = html.slice(0, at) + `<span class="term" tabindex="0" data-learn="${key}">${m[2]}</span>` + html.slice(at + m[2].length);
      used.add(key); count++;
    }
    return html;
  }
  const term = (key, text) => `<span class="term" tabindex="0" data-learn="${key}">${esc(text || (L[key] && L[key].title) || key)}</span>`;
  // A lesson chip shows the lesson's one-line answer on hover and opens the lesson on a click.
  const chips = keys => keys.filter(k => L[k]).map(k => `<button class="chip learn-chip" data-lesson="${k}" data-learn="${k}">${esc(L[k].title)}</button>`).join("");

  // ---------------------------------------------------------------- Explain mode
  // Decision 154: one line says what the control under the pointer, or the one with keyboard focus,
  // does: the first sentence of its tip, at once (no card delay). It used to print that line under
  // every control, which pushed Tune's top bar from 76 to 441 px and Run off the screen. Decision 160:
  // the line sat at the foot of the screen, up to 900 px from the control it was about; now it is a
  // small label next to that control (under it, or over it when there is no room), position: fixed, so
  // still nothing on the page moves when Explain is turned on or off. It never covers ABORT or a
  // graph (it goes to the other side, or waits), and while a test runs it shows only on a control that
  // is off for the test, saying why. The cards still open on hover and focus, with the lesson.
  let explainOn = false;
  try { explainOn = localStorage.getItem("slothtune.explain") === "on"; } catch (e) { /* storage blocked */ }
  const xline = document.createElement("div");
  xline.className = "explain-line";
  xline.id = "explain-line";
  xline.hidden = true;
  document.body.appendChild(xline);
  // How to ask, by the hand in use: a finger presses and holds (a tap would press the control).
  const IDLE = () => "<b>Explain is on.</b> <span class=\"if-mouse\">Point at any control, or Tab to it: this line says what it does.</span>"
    + "<span class=\"if-touch\">Press and hold any control: this line says what it does. A hold never presses it.</span>";
  // Where the label must never sit: ABORT (each of its three) and the graphs a person is reading.
  const AVOID = "#abort, #abort-pin, #banner-abort, canvas.plot";
  let xAnchor = null;
  function hideLine() { xAnchor = null; if (!xline.hidden) xline.hidden = true; }
  /** Puts the label under ``el`` (or over it), inside the screen, clear of ABORT and the graphs. */
  function placeLine(el) {
    if (!explainOn || !el || !el.isConnected || !el.getClientRects().length) { hideLine(); return; }
    if (busy() && !el.hasAttribute("data-tip-live") && !el.hasAttribute("data-test-locked")) { hideLine(); return; }
    xAnchor = el;
    xline.hidden = false;
    xline.style.left = "0px"; xline.style.top = "0px";
    const r = el.getBoundingClientRect(), w = xline.offsetWidth, h = xline.offsetHeight;
    const vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
    const left = Math.min(Math.max(8, r.left), vw - w - 8);
    const avoid = [...document.querySelectorAll(AVOID)].filter(a => a.getClientRects().length).map(a => a.getBoundingClientRect());
    const clear = top => top >= 4 && top + h <= vh - 4
      && !avoid.some(a => left < a.right && left + w > a.left && top < a.bottom && top + h > a.top);
    const top = [r.bottom + 6, r.top - h - 6].find(clear);
    if (top == null) { hideLine(); return; }
    xline.style.left = left + "px";
    xline.style.top = top + "px";
  }
  // A control's name as a person reads it: its own words, not the choices of a select inside it.
  function nameOf(el) {
    let s = el.getAttribute("aria-label") || "";
    if (!s) {
      const c = el.cloneNode(true);
      c.querySelectorAll("select, input, textarea, .unit, .per-fps, svg").forEach(x => x.remove());
      s = c.textContent;
    }
    s = s.replace(/\s+/g, " ").trim();
    return s.length > 48 ? s.slice(0, 47) + "…" : s;
  }
  function explainFor(el) {
    const t = tipOf(el), key = el.dataset.learn;
    // A lesson term opens its card instead (showFor): the line goes back to saying how it works.
    if (!t && !el.hasAttribute("data-test-locked")) { hideLine(); return; }
    const what = el.hasAttribute("data-test-locked") ? el.dataset.tipNow : t ? t[0] : L[key] ? L[key].short : "";
    if (!what) { hideLine(); return; }
    const name = nameOf(el) || (L[key] && L[key].title) || "";
    const html = `${name ? `<b>${esc(name)}:</b> ` : ""}${esc(what)}`;
    if (xline._html !== html) { xline._html = html; xline.innerHTML = html; }
    placeLine(el);
  }
  const pointAt = e => {
    if (!explainOn) return;
    // A tap's compatibility mouseover, or the focus a tap gives a button: the finger pressed it, so the
    // label waits for a press and hold (the slothtune:press listener above).
    if (e.type === "mouseover" ? finger(e) : (typeof Touch !== "undefined" && Touch.recent() && !e.target.matches(":focus-visible"))) return;
    const el = e.target.closest && e.target.closest(TIP_SEL);
    if (el && !el.closest(".explain-line")) explainFor(el);
    // The pointer on nothing with a tip: the label goes, unless it is for the control with focus.
    else if (e.type === "mouseover" && xAnchor && xAnchor !== document.activeElement) hideLine();
  };
  document.addEventListener("mouseover", pointAt);
  document.addEventListener("focusin", pointAt);
  document.addEventListener("focusout", e => { if (explainOn && e.target === xAnchor) hideLine(); });
  // A scrolled or resized page carries the control away: the label follows it.
  const follow = () => { if (explainOn && xAnchor && !xline.hidden) placeLine(xAnchor); };
  document.addEventListener("scroll", follow, { capture: true, passive: true });
  window.addEventListener("resize", follow);
  function setExplain(on, say = true) {
    explainOn = on;
    try { localStorage.setItem("slothtune.explain", on ? "on" : "off"); } catch (e) { /* storage blocked */ }
    document.body.classList.toggle("explain", on);
    const b = document.getElementById("explain");
    // Decision 219: an icon button; its name (and the tip's live line) says on or off.
    if (b) { b.setAttribute("aria-pressed", String(on)); b.setAttribute("aria-label", on ? "Explain: on" : "Explain: off"); b.dataset.say = on ? "Explain is on" : "Explain is off"; }
    xline._html = IDLE();
    xline.innerHTML = xline._html;
    // Turned on: the label says how it works, under the button just pressed. Off: it goes.
    if (on && b && say) placeLine(b); else hideLine();
  }
  const explainBtn = document.getElementById("explain");
  if (explainBtn) explainBtn.onclick = () => setExplain(!explainOn);
  setExplain(explainOn, false);

  // A test starting (app.js) or a graph taking over closes the card, and the Explain label with it.
  const hideAll = () => { hide(); if (!xAnchor || !xAnchor.hasAttribute("data-test-locked")) hideLine(); };
  // Decision 261 (Stuart 12-07: "tool tips and explanations for the scores"): a score in words, goal
  // by goal, as advisor.score() makes it: each goal an equal share of 100; a met goal earns all of its
  // share, a missed one the goal over the value (or the value over the goal); one missed caps it at 99.
  function credit(t) {
    if (t.met) return 1;
    const v = t.value, g = t.target;
    if (typeof v !== "number" || !isFinite(v) || typeof g !== "number" || !isFinite(g)) return 0;
    if (t.lower_is_better !== false) return v > 0 ? Math.max(0, Math.min(1, g / v)) : 0;
    return g > 0 ? Math.max(0, Math.min(1, v / g)) : 0;
  }
  const UNIT_WORD = { "%": "%", deg: "°", "ft/s": " ft/s", in: " in", "deg/min": "°/min" };
  function scoreWhy(T, score) {
    if (!T || !T.length) return score != null ? `Score ${score}.` : "";
    const share = 100 / T.length;
    const parts = T.map(t => {
      const m = /^(.*?) \(([^)]*)\)$/.exec(t.name || "");
      const name = m ? m[1] : t.name, u = m ? UNIT_WORD[m[2]] || "" : "";
      const n = v => v == null || !isFinite(v) ? (t.lower_is_better === false ? "none" : "never") : t.unit === "s"
        ? (Math.abs(v) < 1 ? `${Math.round(v * 1000)} ms` : `${+(+v).toPrecision(3)} s`) : `${+(+v).toPrecision(3)}${u}`;
      return `${name} ${Math.round(credit(t) * share)} of ${Math.round(share)}${t.met ? "" : ` (${n(t.value)}, goal ${t.lower_is_better === false ? "at least" : "under"} ${n(t.target)})`}`;
    });
    const missed = T.filter(t => !t.met).length;
    return `${score != null ? `Score ${score}: ` : ""}${parts.join("; ")}.${missed ? ` ${missed} goal${missed > 1 ? "s" : ""} missed, so at most 99.` : " Every goal met."}`;
  }

  return { L, UNITS, LINK, open, article, figButton, showAt, hide: hideAll, link, term, chips, setExplain, scoreWhy, year, pic27, Y27, secondOrderReady };
})();
