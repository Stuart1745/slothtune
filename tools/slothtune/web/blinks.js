// What each device's status light means: every color and pattern, from the makers' own pages
// (each device names its source), drawn as a small light that blinks the way the real one does.
//
// Used three ways: the Wiring tab's device cards, a card on hover over anything marked
// data-blink="<device>" (the Motors table), and Troubleshoot's Status lights view, where each row
// also says what to do. With the robot connected, the rows its state says should be showing now
// are marked.
"use strict";

const Blinks = (() => {
  // The colors as the eye sees them; a light that is off is a dark ring.
  const C = { red: "#ff3b30", green: "#22c55e", blue: "#2f6bff", yellow: "#ffd400", cyan: "#00d5ff",
              magenta: "#ff2bd6", white: "#ffffff", orange: "#ff8a00", amber: "#ffb000" };
  const WORD = { blink: "blinking", slow: "blinking slowly", fast: "blinking fast", solid: "solid", off: "off",
                 count2: "2 blinks, then a pause", count3: "3 blinks, then a pause", count4: "4 blinks, then a pause",
                 sweep: "sweeping back and forth", double: "2 blinks every 2 s at both ends, over the rest" };
  const TURN = { slow: ", slowly", fast: ", fast" };
  // The same, shorter, for a hover card: "Cyan, blinking or solid", "Orange/yellow, slow".
  const SHORT = { solid: "solid", blink: "blinking", slow: "slow blink", fast: "fast blink", count2: "2 blinks", count3: "3 blinks", count4: "4 blinks",
                  sweep: "sweeping", double: "double blink at the ends" };

  // A light: its colors ("orange/yellow" takes turns between the two) and its pattern; ``bar`` draws it
  // as a strip of lights (a Luma P2's LED bar) instead of one.
  const L = (c, p = "solid", bar = false) => ({ c: c ? c.split("/") : [], p: c ? p : "off", bar });

  // The 2027 Driver Station calls Test mode Utility: the words follow the project's year (/api/state).
  const utility = () => (((typeof App !== "undefined" && App.state) || {}).year || 0) >= 2027;
  const testWord = () => utility() ? "utility" : "test";
  // A row's words, said now: some follow the year (testWord).
  const say = v => typeof v === "function" ? v() : v;

  // A row: looks (one or two, e.g. blinking and solid), what it means (m), what to do (d), where to
  // go for it (go: a symptom, a tab, or the network check), and an id the robot's state can match.
  const row = (looks, m, extra = {}) => ({ looks: Array.isArray(looks) ? looks : [looks], m, ...extra });

  const BRUSHED = "Every motor on these robots is brushless: set the motor type to brushless in the code before running it.";
  const sparkRows = flex => [
    { title: "Running", rows: [
      row([L("cyan", "blink"), L("cyan")], "Brushless, brake mode. Blinking: nothing is commanding it, normal while the robot is disabled. Solid: enabled, output zero.", { id: "brake", s: "Brake mode. Blinking: idle, normal when disabled. Solid: enabled, at zero." }),
      row([L("magenta", "blink"), L("magenta")], "Brushless, coast mode. Blinking: nothing commanding it. Solid: enabled, output zero.", { id: "coast", s: "Coast mode. Blinking: idle. Solid: enabled, at zero." }),
      row([L("green", "blink"), L("green")], "Driving forward. Blinking: part power. Solid: full power.", { s: "Forward: part power, or full.", id: "fwd" }),
      row([L("red", "blink"), L("red")], "Driving in reverse. Blinking: part power. Solid: full power.", { s: "Reverse: part power, or full.", id: "rev" }),
      row(L("green/white", "blink"), "Forward limit switch pressed: it won't drive forward.", { s: "Forward limit switch pressed.", d: "Nothing touching the switch? Check the switch and its wire." }),
      row(L("red/white", "blink"), "Reverse limit switch pressed: it won't drive in reverse.", { s: "Reverse limit switch pressed.", d: "Nothing touching the switch? Check the switch and its wire." }),
      row([L("blue", "blink"), L("blue")], "Brushed mode, brake. Blinking: nothing commanding it.", { s: "Brushed mode: wrong for a NEO.", d: BRUSHED }),
      row([L("yellow", "blink"), L("yellow")], "Brushed mode, coast. Blinking: nothing commanding it.", { s: "Brushed mode: wrong for a NEO.", d: BRUSHED }),
    ] },
    { title: "Identify, firmware, recovery", rows: [
      row(L("white/magenta", "fast"), "Identify: someone pressed Identify for this one in REV Hardware Client.", { s: "Identify (REV Hardware Client)." }),
      flex ? row(L("white/yellow", "blink"), "Updating its firmware over CAN.", { s: "Updating firmware: leave it powered.", d: "Leave it powered until it finishes." })
        : row([L("white/yellow", "blink"), L("green/magenta", "blink")], "Updating its firmware over CAN (white and yellow from firmware 1.5.0; green and magenta on 1.4.0).",
          { s: "Updating firmware: leave it powered.", d: "Leave it powered until it finishes." }),
      row(L("white/blue", "blink"), "A firmware update over CAN is retrying.", { s: "Firmware update retrying.", d: "Run the update again in REV Hardware Client." }),
      row(L(null), "No light: no power, or in USB firmware update or Recovery Mode, or its firmware didn't load.",
        { s: "No power, firmware recovery, or bad firmware.", d: "Check its power first: its PDH port's breaker and its leads. Powered and still dark: recover it in REV Hardware Client (Recovery Mode).",
          go: { tab: "wiring" }, id: "dark" }),
    ] },
    { title: "Faults: orange and a second color, slow", rows: [
      row(L("orange/blue", "slow"), "12 V missing: it has only USB power, so the motor won't drive.", { s: "12 V missing: USB power only.", d: "Normal on USB at the bench. On the robot: its power leads and PDH breaker." }),
      row(L("orange/magenta", "slow"), "Sensor fault: the motor's sensor isn't read right.",
        { s: "Sensor fault: its sensor cable or motor type.", d: "Check the sensor cable is plugged in and undamaged, and that the code sets the right motor type.", id: "sensor fault" }),
      row(L("orange/cyan", "slow"), "Gate driver fault: the controller's own electronics reported a fault.",
        { s: "Gate driver fault: power cycle; then REV.", d: "Power cycle the robot. If it comes back, contact REV.", id: "gate driver fault" }),
      row(L("orange/yellow", "slow"), "CAN fault: it was on the CAN bus and lost it.",
        { s: "CAN fault: check the CAN wiring.", d: "Check the CAN wiring along the bus.", go: { tab: "wiring" }, id: "CAN fault" }),
      ...(flex ? [row(L("orange/green", "slow"), "Too hot: the motor or the controller stopped to cool. It clears itself once cool.",
        { s: "Too hot: cooling; clears itself.", d: "Let it cool. The Motors tab shows its temperature and what drew the current.", go: { tab: "motors" }, id: "over temperature" })] : []),
    ] },
  ];

  const REV_MAX = { title: "REV: SPARK MAX status LED", url: "https://docs.revrobotics.com/brushless/spark-max/status-led" };
  const REV_FLEX = { title: "REV: SPARK Flex status LED", url: "https://docs.revrobotics.com/brushless/spark-flex/status-led" };
  const WPILIB = { title: "WPILib: status light quick reference", url: "https://docs.wpilib.org/en/stable/docs/hardware/hardware-basics/status-lights-ref.html" };
  const REDUX = { title: "Redux Robotics: Canandgyro LED codes", url: "https://docs.reduxrobotics.com/canandgyro/led-codes/" };
  const KAUAI = { title: "Kauai Labs: navX-sensor LED test procedure", url: "https://www.kauailabs.com/support/navx-mxp/kb/faq.php?id=50" };
  const LIMELIGHT = { title: "Limelight: SystemCore specifications (alpha)", url: "https://downloads.limelightvision.io/documents/systemcore_specifications_june15_2025_alpha.pdf" };
  const BLINKIN = { title: "REV: Blinkin troubleshooting, status LED patterns", url: "https://docs.revrobotics.com/rev-crossover-products/blinkin/troubleshooting" };
  const PV_LEDS = { title: "PhotonVision: status LEDs (latest docs)", url: "https://docs.photonvision.org/en/latest/docs/troubleshooting/status-leds.html" };
  const LUMASWITCH = { title: "Luma: LumaSwitch 2 wiring", url: "https://docs.luma.vision/lumaswitch2/wiring/" };
  const P2_POWER = "Check its power: on PoE, its PoE module is fitted and its switch port's red PoE light is on; on its Weidmuller connector, its PDH fuse (5 or 10 A). Never a VRM, never passive PoE.";
  const NAMES = ["CAL", "S1", "S2"];
  // Decision 759: the access point's address is this robot's, where the team is known (/api/state's robot_team:
  // the number typed at the top while that robot is wanted, else the project's), as a check says it (746).
  // With no team known it stays the pattern.
  const teamNet = () => {
    const t = parseInt(((typeof App !== "undefined" && App.state) || {}).robot_team, 10);
    return t > 0 && t <= 25599 ? `10.${Math.floor(t / 100)}.${t % 100}` : "10.TE.AM";
  };
  const atHome = () => `At home that is the access point radio (${teamNet()}.4).`;
  const BATTERY = "A radio set up as the access point turns its Wi-Fi off when it sees a robot battery: power it from its own supply.";

  const DEVICES = {
    "SPARK MAX": { pic: "SPARK MAX", light: "One status light, in the middle of the case.", source: REV_MAX, groups: sparkRows(false) },
    "SPARK Flex": { pic: "SPARK Flex", light: "One status light, on the SPARK Flex beside its USB-C port.", source: REV_FLEX, groups: sparkRows(true) },
    "roboRIO": { pic: "roboRIO", light: "A row of lights by the USB ports: Power, Status, Radio, Comm, Mode and RSL.", source: WPILIB, groups: [
      { title: "Power", rows: [
        row(L("green"), "Power is good."),
        row(L("amber"), "Brownout protection tripped: its outputs are off.", { s: "Browned out: its outputs are off.", d: "The battery sagged too low: charge or swap it, and check the main breaker and leads.", go: { symptom: "cuts_out" } }),
        row(L("red"), "Power fault: a short on one of its user power rails (the pins that power sensors).", { s: "A short on its sensor power pins.", d: "Unplug what's on its DIO, PWM, analog and MXP pins until it turns green." }),
      ] },
      { title: "Status", rows: [
        row(L("amber"), "On while it boots, then off: normal."),
        row(L("amber", "count2"), "Software error.", { d: "Reimage the roboRIO (roboRIO Imaging Tool)." }),
        row(L("amber", "count3"), "Safe Mode.", { d: "Restart it; reimage it if this keeps happening." }),
        row(L("amber", "count4"), "Its software crashed twice without rebooting.", { s: "Crashed twice: reboot it.", d: "Reboot it; reimage it if this keeps happening." }),
        row(L("amber", "fast"), "Flashing all the time, or on and never going off: an unrecoverable error.", { s: "Flashing, or never off: unrecoverable.", d: "Reimage it." }),
      ] },
      { title: "Comm", rows: [
        row(L(null), "No communication with a Driver Station.", { s: "No Driver Station.", go: { symptom: "no_comms" } }),
        row(L("red"), "A Driver Station is connected, but no robot code is running.", { s: "Driver Station, but no robot code.", go: { symptom: "no_robot_code" } }),
        row(L("red", "blink"), "E-stopped.", { d: "Restart the robot code to clear an E-stop: Driver Station, Diagnostics tab, Restart Robot Code. If it stays, Reboot roboRIO.", id: "estop" }),
        row(L("green"), "Talking to the Driver Station."),
      ] },
      { title: "Mode", rows: [
        row(L(null), "Outputs off: disabled, or browned out.", { id: "DISABLED", s: "Disabled, or browned out." }),
        row(L("orange"), "Enabled in autonomous.", { id: "AUTO" }),
        row(L("green"), "Enabled in teleop.", { id: "TELEOP" }),
        row(L("red"), () => `Enabled in ${testWord()} mode.`, { id: "TEST" }),
      ] },
      { title: "Radio and RSL", rows: [
        row(L(null), "Radio: not used."),
        row(L("amber", "blink"), "RSL: does what the robot signal light does (see RSL).", { s: "RSL: as the robot signal light." }),
      ] },
    ] },
    "SystemCore": { pic: "SystemCore", light: "Power, Mode and Status lights, and a small screen showing its addresses, faults and team number.", source: LIMELIGHT,
      caution: "From Limelight's alpha specification (June 2025, revised October 2025), marked subject to change: the lights may differ on the robots we get. WPILib has no SystemCore light reference yet.",
      groups: [
      { title: "Power", rows: [
        row(L("green"), "Power is good."),
        row(L(null), "No power, or the power connected backwards.", { d: "Check its power wiring and the polarity." }),
      ] },
      { title: "Mode", rows: [
        row(L("yellow"), "On, disabled.", { id: "DISABLED" }),
        row(L("yellow", "blink"), "On and ENABLED: the robot can move.", { id: "enabled" }),
        row(L(null), "No power."),
      ] },
      { title: "Status", rows: [
        row(L(null), "No faults."),
        row(L("red"), "A hardware fault not yet cleared, brownout protection on, or a display fault.",
          { s: "A fault: read its screen.", d: "Read the fault on its screen. A power-rail overcurrent clears when it is power cycled." }),
        row(L("red", "blink"), "A fault in its display.", { s: "Display fault." }),
      ] },
    ] },
    "RSL": { pic: null, light: "The robot signal light: the orange light on the robot that everyone can see.", source: WPILIB, groups: [
      { title: "The light", rows: [
        row(L("orange"), "Robot on, disabled.", { id: "DISABLED" }),
        row(L("orange", "blink"), "Robot on and ENABLED: it can move. Stay clear.", { id: "enabled" }),
        row(L(null), "Robot off, the robot controller not powered, or the light not wired right.", { d: "Robot on and still off: check the light's wires at the robot controller's RSL port." }),
      ] },
    ] },
    "VH-109 radio": { pic: null, light: "Four lights on the end: Power, SYS, 2.4 GHz and 6 GHz.", source: WPILIB, groups: [
      { title: "Power", rows: [
        row(L("green"), "On, or starting up."),
        row(L(null), "No power.", { d: "Check its power: the cable from the Radio Power Module, and the module's own power." }),
      ] },
      { title: "SYS", rows: [
        row(L("green"), () => "Reaches the field. " + atHome()),
        row(L("green", "blink"), () => "Can't reach the field (blinking once a second). " + atHome(),
          { d: "Check the access point radio is on and set up for this team.", go: { netcheck: true } }),
        row(L("green", "fast"), "Its firmware is being written (20 times a second).", { d: "Leave it powered until it finishes." }),
        row(L("green", "fast"), "First boot, after new firmware or a reset (50 times a second).", { d: "Wait." }),
        row(L(null), "Booting up."),
      ] },
      { title: "2.4 GHz", rows: [
        row(L("green"), "Wi-Fi is on."),
        row(L("green", "fast"), "Blinking fast with SYS blinking: it sees a battery, so its Wi-Fi is off.", { d: BATTERY }),
      ] },
      { title: "6 GHz", rows: [
        row(L("blue"), "6 GHz link made."),
        row(L("blue", "fast"), "Blinking fast with SYS blinking: it sees a battery, so its Wi-Fi is off.", { d: BATTERY }),
      ] },
    ] },
    "REV PDH": { pic: "REV PDH", light: "A status light by the CAN connector, and one light beside each channel.", source: WPILIB, groups: [
      { title: "Status", rows: [
        row(L("blue"), "On, not talking to the roboRIO yet.", { d: "Normal until the robot code starts. Staying blue: check the CAN wiring to the PDH.", go: { tab: "wiring" } }),
        row(L("green"), "Talking to the roboRIO."),
        row(L("magenta", "blink"), "Keep-alive timeout: the roboRIO stopped talking to it.", { d: "Check the CAN wiring, and that the robot code is running.", go: { tab: "wiring" } }),
        row(L("cyan"), "Connected to REV Hardware Client."),
        row(L("orange/blue", "blink"), "Low battery.", { d: "Charge or swap the battery.", go: { symptom: "cuts_out" } }),
        row(L("orange/yellow", "blink"), "CAN fault.", { d: "Check the CAN wiring and the PDH's TERM switch.", go: { tab: "wiring" } }),
        row(L("orange/cyan", "blink"), "Hardware fault."),
        row(L("orange/red", "blink"), "Fail-safe."),
        row(L("orange/magenta", "blink"), "Over current: the whole PDH drew too much."),
      ] },
      { title: "Each channel", rows: [
        row(L(null), "Has voltage and works."),
        row(L("red"), "No voltage, and a fault: a tripped or missing breaker.", { d: "Check that channel's breaker." }),
        row(L("red", "blink"), "A fault earlier (sticky): its breaker tripped.", { d: "Check that channel's breaker." }),
      ] },
    ] },
    "navX": { pic: null, light: "Four lights on the board: 3.3V (red), CAL (orange), and S1 and S2 (green).", source: KAUAI, groups: [
      { title: "Power", rows: [
        row(L("red"), "3.3V on: it has power."),
        row(L(null), "3.3V off: no power.", { d: "On the MXP port: if the roboRIO's Power light is red too, two MXP pins are shorted. Look for a ground pin touching a power or signal pin; the navX's lid prevents it." }),
      ] },
      { title: "CAL, S1 and S2 together", rows: [
        row([L("orange"), L("green"), L("green")], "For about a second after it starts: a light check. Normal.", { n: NAMES, s: "Starting up: a light check." }),
        row([L("orange", "fast"), L(null), L("green")], "Self-test. Staying like this: it isn't still or flat, or a sensor failed.",
          { n: NAMES, s: "Self-test: hold it still and flat.", d: "Hold the robot still with the navX flat, top up. Still like this after several seconds: a sensor chip is faulty." }),
        row([L("orange", "fast"), L(null), L(null)], "Self-test failed: it can't talk to a sensor chip on its own board.",
          { n: NAMES, s: "Self-test failed: hardware.", d: "A hardware fault: replace the navX." }),
        row([L("orange", "slow"), L("green"), L("green")], "The gyro is calibrating.",
          { n: NAMES, s: "Calibrating: keep it still.", d: "Keep the robot still and flat until CAL goes off: about a second on a navX2, up to about 15 s on an older navX.", id: "calibrating" }),
        row([L(null), L("green"), L("green")], "Working normally.", { n: NAMES, s: "Working.", id: "ok" }),
        row([L("green", "blink"), L("green", "blink")], "S1 and S2 blinking in turn: sometimes a self-test failure.", { n: ["S1", "S2"], s: "Sometimes a self-test failure." }),
        row(L(null), "S1 off while it runs: no signals from its sensor chips.", { n: ["S1"], s: "No signals from its sensors.", d: "A hardware fault." }),
        row(L(null), "S2 off after it has started: its processor can't talk to its sensor chips.", { n: ["S2"], s: "Can't reach its sensors.", d: "A hardware fault." }),
      ] },
      { title: "CAL, after its CAL button (OmniMount)", rows: [
        row(L("orange", "blink"), "Held 5 s: flashes for a second, then off. OmniMount setup accepted.", { n: ["CAL"], s: "OmniMount setup accepted.", d: "Press RESET to start OmniMount calibration." }),
        row(L("orange", "slow"), "OmniMount calibrating, about 15 s.", { n: ["CAL"], s: "OmniMount calibrating.", d: "Hold still, with one board axis pointing straight up." }),
        row(L("orange", "fast"), "OmniMount error: it's moving, or no board axis points straight up.", { n: ["CAL"], s: "OmniMount: moving, or tilted.", d: "Fix both; CAL changes to a slow flash." }),
        row(L("orange", "blink"), "Held 10 s: a brief flash. Factory gyro recalibration requested.", { n: ["CAL"], s: "Factory recalibration asked for.", d: "Press RESET, then hold it still and level." }),
      ] },
    ] },
    "Blinkin": { pic: null, light: "A Status light, and two lights by the strip connector that show which strip it drives: 12V and 5V.", source: BLINKIN, groups: [
      { title: "Status", rows: [
        row(L("blue"), "Running, and it hears a PWM signal: the code picks its pattern.", { n: ["Status"], s: "Running, hears the PWM signal.", id: "signal" }),
        row(L("blue", "blink"), "Running, and it hears no PWM signal: it shows its own no-signal pattern.",
          { n: ["Status"], s: "No PWM signal: its own pattern.", id: "no signal",
            d: "Normal while the robot is disabled: the roboRIO keeps its PWM outputs off. Enabled, check the PWM cable (its signal wire on the S pin), the port number in the code, and that the Blinkin and the roboRIO share a ground." }),
        row(L("blue/magenta", "blink"), "Solid blue with a magenta blink: it has just heard a new pattern command.",
          { n: ["Status"], s: "A new pattern command.", d: "With some commands the magenta lasts until the next one." }),
        row(L("yellow"), "Setup mode, hearing a PWM signal.", { n: ["Status"], s: "Setup mode.",
          d: "Hold Mode and Strip Select about 6 s to save and leave setup mode; hold Mode alone to leave without saving." }),
        row(L("yellow", "blink"), "Setup mode, no PWM signal.", { n: ["Status"], s: "Setup mode, no signal.",
          d: "Hold Mode and Strip Select about 6 s to save and leave setup mode; hold Mode alone to leave without saving." }),
      ] },
      { title: "12V and 5V: the strip it drives", rows: [
        row(L("blue"), "12V on: it drives a 12 V strip (not addressable: every LED the same color).", { n: ["12V"], s: "Driving a 12 V strip." }),
        row(L("blue"), "5V on: it drives a 5 V addressable strip (WS2812).", { n: ["5V"], s: "Driving a 5 V addressable strip." }),
        row([L("blue"), L("blue")], "Both on at once: its settings are in a bad state.", { n: ["12V", "5V"], s: "Both on: settings in a bad state.",
          d: "Factory reset it: power off, hold Mode and Strip Select, power on, wait about 2 s, let go." }),
        row(L(null), "Neither on, the strip dark: no power, or the wrong strip selected.", { n: ["12V"], s: "No strip selected.",
          d: "Check its 12 V supply (XT30). With power, hold Strip Select until the light for your strip comes on." }),
      ] },
    ] },
    "Canandgyro": { pic: null, light: "One light on the case.", source: REDUX, groups: [
      { title: "The light", rows: [
        row(L("green", "slow"), "Working, and sees the robot controller on the CAN bus.", { id: "ok" }),
        row(L("red", "slow"), "Doesn't see the robot controller, or another CAN fault.", { d: "Check its CAN wiring.", go: { tab: "wiring" }, id: "CAN error" }),
        row(L("yellow"), "Calibrating: it works, less accurately until it finishes.", { d: "Keep the robot still until it finishes (about 7 s). Calibrate tab, Gyro: Calibrate it, to do it again.", id: "calibrating" }),
        row(L("blue", "blink"), "Firmware update (DFU) in progress."),
        row(L("blue"), "A firmware update failed.", { d: "Update it again with Redux Alchemist." }),
        row(L("red/yellow", "blink"), "Hardware fault.", { d: "Power cycle it. If it comes back, contact Redux Robotics.", id: "hardware fault" }),
        row(L("red/blue", "blink"), "CAN ID conflict: another device has its CAN ID.", { d: "Give one of them a new CAN ID.", id: "CAN ID conflict" }),
      ] },
    ] },
    "Luma P2": { pic: "Luma P2", light: "An LED bar under the name, on the lens side, run by PhotonVision.", source: PV_LEDS,
      caution: "PhotonVision added the P2's LED bar in December 2026, after its last release: until the camera runs a PhotonVision release that has it, the bar may stay dark or not match this table.",
      groups: [
      { title: "The LED bar", rows: [
        row(L("green", "sweep", true), "Running, with no targets in sight.", { s: "Running: no targets seen." }),
        row(L("blue", "solid", true), "Running, and it sees targets.", { s: "Sees targets." }),
        row(L("yellow", "double", true), "NetworkTables is down: the camera can't reach the robot code. The yellow blinks twice at both ends of the bar, over the green or blue.",
          { s: "NetworkTables down: can't reach the robot code.", d: "Check its Ethernet cable to the switch, the switch's cable to the radio, the team number on its PhotonVision page, and that the robot code is running.", go: { netcheck: true } }),
        row(L("red", "blink", true), "Starting up, or a fault: PhotonVision isn't running.",
          { s: "Starting, or a fault: not running.", d: "Give it a minute after power-on. Still red: open its PhotonVision page (port 5800) and read its logs; flash it again if it never starts." }),
        row(L(null, "off", true), "No power, or a fault before PhotonVision started.", { s: "No power, or it failed to start.", d: P2_POWER, go: { tab: "wiring" } }),
      ] },
    ] },
    "LumaSwitch 2": { pic: null, light: "A light by each Ethernet port, and a red PoE light for each of its four PoE ports.", source: LUMASWITCH, groups: [
      { title: "Every port's light", rows: [
        row(L("white", "blink"), "Each blinks once at power-on: the switch has power and works. (Luma doesn't say their color.)",
          { s: "One blink at power-on: powered and working.", d: "No blink at power-on: check its feed from the PDH, its Wago and its 15 to 20 A fuse.", go: { tab: "wiring" } }),
      ] },
      { title: "A port's PoE light", rows: [
        row(L("red"), "On: that port is powering a device over PoE.", { n: ["PoE"], s: "Powering a device." }),
        row(L("red", "blink"), "Blinking: a fault on that port.", { n: ["PoE"], s: "A fault on that port.",
          d: "Unplug that port's cable and plug it in again. Use a store-bought Ethernet cable: a hand-made one isn't allowed and can damage the camera. Still blinking: try the camera on another PoE port." }),
        row(L(null), "Off with a camera plugged in: no PoE on that port. PoE starts only when a device that takes it is plugged in.",
          { n: ["PoE"], s: "No PoE: the device doesn't take it.", d: "A Luma P2 takes PoE only with its PoE module fitted. The fifth port, by the power input, never has PoE: it's the radio's." }),
      ] },
    ] },
  };
  const ORDER = ["SPARK MAX", "SPARK Flex", "roboRIO", "SystemCore", "RSL", "VH-109 radio", "REV PDH", "navX", "Canandgyro", "Blinkin", "Luma P2", "LumaSwitch 2"];

  /** A light drawn as a dot that blinks like the real one (still, half and half, for reduced motion). */
  function dot(l) {
    if (l.p === "off") return `<span class="led off${l.bar ? " bar" : ""}" aria-hidden="true"></span>`;
    const [a, b] = l.c;
    const kind = b ? "alt" : l.p === "solid" ? "solid" : "blink";
    return `<span class="led ${kind} ${l.p}${l.bar ? " bar" : ""}" style="--a:${C[a]};--b:${C[b || a]}" aria-hidden="true"></span>`;
  }
  /** The same in words, which every row carries: colors are hard to tell apart, and some can't. */
  function words(l) {
    if (l.p === "off") return "Off";
    const c = l.c.map((x, i) => i ? x : x[0].toUpperCase() + x.slice(1)).join(" and ");
    return l.c.length > 1 ? `${c}, in turn${TURN[l.p] || ""}` : `${c}, ${WORD[l.p]}`;
  }
  const named = (r, i, w) => r.n && r.n[i] ? `${r.n[i]}: ${w[0].toLowerCase()}${w.slice(1)}` : w;
  const look = r => r.looks.map((l, i) => `<span class="led-look">${dot(l)}<span>${esc(named(r, i, words(l)))}</span></span>`).join("");
  function shortWords(r) {
    if (r.n) return r.looks.map((l, i) => `${r.n[i]} ${l.p === "off" ? "off" : l.p === "solid" ? "on" : SHORT[l.p]}`).join(", ");
    const name = l => l.p === "off" ? "Off" : l.c.map((x, i) => i ? x : x[0].toUpperCase() + x.slice(1)).join("/");
    const same = r.looks.every(l => name(l) === name(r.looks[0]));
    const pat = l => l.p === "off" ? "" : l.c.length > 1 ? "in turn" + (TURN[l.p] || "").replace("slowly", "slow") : SHORT[l.p];
    if (same) return name(r.looks[0]) + (r.looks[0].p === "off" ? "" : ", " + r.looks.map(pat).join(" or "));
    return r.looks.map(l => name(l) + (l.p === "off" ? "" : ", " + pat(l))).join(" or ");
  }
  const NOW = `<span class="chip warn" data-tip="lights.now" data-quiet>now</span>`;
  const lookShort = (r, on) => `<span class="led-look">${r.looks.map(dot).join("")}<span>${esc(shortWords(r))}</span>${on ? NOW : ""}</span>`;

  /**
   * Which rows the robot's state says should be showing now: ``{mode, flags, present}`` (mode
   * from the Live data, flags a controller's fault words, present 0 when it's gone from the bus).
   */
  function nowIds(name, ctx = {}) {
    const ids = new Set();
    // The 2027 Driver Station's Utility mode is 2026's Test: one row for both (testWord says which).
    const mode = ctx.mode === "UTILITY" ? "TEST" : ctx.mode;
    if (name === "roboRIO" && mode) {
      if (mode === "ESTOP") ids.add("estop");
      else if (["DISABLED", "AUTO", "TELEOP", "TEST"].includes(mode)) ids.add(mode);
    }
    // A Blinkin hears the roboRIO's PWM only while the robot is enabled.
    if (name === "Blinkin" && mode) ids.add(mode === "DISABLED" ? "no signal" : ["AUTO", "TELEOP", "TEST"].includes(mode) ? "signal" : "");
    if ((name === "RSL" || name === "SystemCore") && mode) ids.add(mode === "DISABLED" ? "DISABLED" : ["AUTO", "TELEOP", "TEST"].includes(mode) ? "enabled" : "");
    // A gyro's own report (the Live data's gyro: type, connected, ready or calibrating, faults).
    const g = ctx.gyro || [];
    if ((name === "Canandgyro" || name === "navX") && g[0] === name) {
      ids.add(g[2] === "calibrating" ? "calibrating" : g[1] === "connected" && !g[3] ? "ok" : "");
      ctx = { ...ctx, flags: [ctx.flags, g[3]].filter(Boolean).join(", ") };
    }
    const f = String(ctx.flags || "");
    ["CAN fault", "sensor fault", "gate driver fault", "over temperature", "hardware fault", "CAN ID conflict", "CAN error"]
      .forEach(w => { if (f.includes(w)) ids.add(w); });
    // A SPARK's faults as the robot words them: "faults: sensor (encoder or hall cable), CAN".
    const at = f.indexOf("faults:");
    if (at >= 0) {
      const list = f.slice(at + 7);
      if (/\bsensor \(|\bmotor type\b/.test(list)) ids.add("sensor fault");
      if (/\bgate driver\b/.test(list)) ids.add("gate driver fault");
      if (/(^|[\s,])CAN($|[\s,;])/.test(list)) ids.add("CAN fault");
    }
    if (ctx.present === 0) ids.add("dark");
    // A SPARK with nothing wrong: which way it drives now, else its idle mode (blinking disabled,
    // solid enabled at zero).
    if ((name === "SPARK MAX" || name === "SPARK Flex") && ctx.present === 1 && !ids.size) {
      if (Number.isFinite(ctx.duty) && Math.abs(ctx.duty) > 0.02) ids.add(ctx.duty > 0 ? "fwd" : "rev");
      else {
        const idle = String(ctx.idle || "").replace(/^k/i, "").toLowerCase();
        if (idle === "brake" || idle === "coast") ids.add(idle);
      }
    }
    ids.delete("");
    return ids;
  }

  /**
   * One device's lights as a table: ``compact`` for a hover card (no what-to-do column), else
   * Troubleshoot's full table with what to do and where to go.
   */
  function table(name, { compact = false, ctx = {}, only = false } = {}) {
    const d = DEVICES[name];
    if (!d) return "";
    const now = nowIds(name, ctx);
    // Connected and heard: only what it should be showing now. Not connected, not on the bus, or
    // nothing to tell from: every code.
    const just = only && now.size > 0;
    const rows = g => g.rows.filter(r => !just || (r.id && now.has(r.id))).map(r => {
      const on = r.id && now.has(r.id);
      const go = r.go ? `<button class="btn small" data-light-go='${esc(JSON.stringify(r.go))}' data-tip="lights.go" data-quiet>${
        r.go.tab ? `Open ${esc(r.go.tab[0].toUpperCase() + r.go.tab.slice(1))}` : r.go.netcheck ? "Check the networks" : "Open that problem"}</button>` : "";
      return `<tr class="${on ? "now" : ""}"><td class="led-cell">${compact ? lookShort(r, on) : look(r) + (on ? `<span class="chip warn" data-tip="lights.now" data-quiet>should show now</span>` : "")}</td>
        <td>${esc(say(compact ? r.s || r.m : r.m))}</td>
        ${compact ? "" : `<td>${r.d ? esc(r.d) : ""}${go ? `<div>${go}</div>` : ""}</td>`}</tr>`;
    }).join("");
    return `${d.caution ? `<p class="callout warn small lights-caution">${esc(d.caution)}</p>` : ""}<table class="t lights${compact ? " compact" : ""}">${compact ? "" : `<thead><tr><th>Light</th><th>What it means</th><th>What to do</th></tr></thead>`}
      ${d.groups.map(g => { const R = rows(g); return R ? `<tbody><tr class="lights-group"><th colspan="${compact ? 2 : 3}">${esc(g.title)}</th></tr>${R}</tbody>` : ""; }).join("")}</table>
      ${just ? `<p class="small muted lights-only">What it should be showing now. Every code: when the robot isn't connected or this isn't heard on the bus, or Troubleshoot, Status lights.</p>` : ""}`;
  }
  const source = name => {
    const s = (DEVICES[name] || {}).source;
    return s ? `<a href="${s.url}" target="_blank" rel="noopener">${esc(s.title)}</a>` : "";
  };

  // A card on hover, focus or tap over anything marked data-blink="<device>".
  let pop = null, popFor = null;
  function show(el) {
    const name = el.dataset.blink;
    if (!DEVICES[name]) return;
    if (!pop) {
      pop = document.createElement("div");
      pop.className = "dcard lights-card";
      pop.setAttribute("role", "tooltip");
      document.body.appendChild(pop);
    }
    popFor = el;
    const ctx = Object.assign({}, el._blinkCtx || {}, motorCtx(el.dataset.motor));
    const only = showsNow(name, ctx);
    pop.innerHTML = `<div class="dcard-head"><b>${esc(name)}: ${only ? "its status light now" : "its status light"}</b><span class="small muted">${esc(DEVICES[name].light)}</span></div>
      ${table(name, { compact: true, ctx: { ...liveCtx(), ...ctx }, only })}<p class="dcard-credit">From ${source(name)}.</p>`;
    pop.hidden = false;
    const b = el.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    let x = b.right + 10;
    if (x + w > innerWidth - 8) x = Math.max(8, b.left - w - 10);
    pop.style.left = x + "px";
    pop.style.top = Math.min(Math.max(8, b.top - 20), innerHeight - h - 8) + "px";
  }
  function hide(el) {
    if (pop && (!el || popFor === el)) { pop.hidden = true; popFor = null; }
  }
  const liveMode = () => (App.connected() && App.live && App.live.live && App.live.live.mode) || null;
  /** A watched motor's live state for its light: on the bus, faults, output, idle mode. */
  function motorCtx(motor) {
    const live = App.connected() && App.live && App.live.live;
    const r = motor && live && (live.motors || []).find(x => x.name === motor);
    return r ? { present: r.present, flags: r.flags, duty: r.duty, idle: (r.settings || {}).idle } : {};
  }
  /**
   * Whether to show only what it should be showing now: connected, and a device on the CAN bus
   * heard on it (the robot controller and signal light by the robot's mode, a gyro by its report).
   */
  function onlyNow(name, ctx = {}) {
    if (!App.connected()) return false;
    if (["roboRIO", "SystemCore", "RSL"].includes(name)) return !!liveMode();
    if (name === "Canandgyro" || name === "navX") return ((liveCtx().gyro || [])[0]) === name;
    return ctx.present === 1;
  }
  /** Whether a light's table shows only what it should be showing now: connected, heard, and its state says. */
  const showsNow = (name, ctx = {}) => onlyNow(name, ctx) && nowIds(name, { ...liveCtx(), ...ctx }).size > 0;
  /** What the connected robot says, for marking rows: its mode and its gyro's report. */
  const liveCtx = () => ({ mode: liveMode(), gyro: (App.connected() && App.live && App.live.live && App.live.live.gyro) || [] });
  document.addEventListener("mouseover", e => { const el = e.target.closest && e.target.closest("[data-blink]"); if (el && el !== popFor) show(el); });
  // Not for a finger's mouseout: the card it just opened can land under it (touch.js).
  document.addEventListener("mouseout", e => {
    if (typeof Touch !== "undefined" && Touch.fromTouch(e)) return;
    const el = e.target.closest && e.target.closest("[data-blink]"); if (el && !el.contains(e.relatedTarget)) hide(el);
  });
  document.addEventListener("focusin", e => { const el = e.target.closest && e.target.closest("[data-blink]"); if (el) show(el); });
  document.addEventListener("focusout", e => { const el = e.target.closest && e.target.closest("[data-blink]"); if (el) hide(el); });
  // Touch (touch.js): a press and hold shows it too (a hold sends no mouseover), and the next touch
  // anywhere else puts it away (nor does it send a mouseout).
  document.addEventListener("slothtune:press", e => { const el = e.target.closest && e.target.closest("[data-blink]"); if (el) { e.preventDefault(); show(el); } });
  document.addEventListener("pointerdown", e => { if (e.pointerType === "touch" && popFor && !popFor.contains(e.target) && !(pop && pop.contains(e.target))) hide(); }, true);
  // Closing the card takes the key, so app.js sends no ABORT for it unless a test runs.
  document.addEventListener("keydown", e => { if (e.key === "Escape") { if (pop && !pop.hidden) e.preventDefault(); hide(); } });

  /** Where a row's "go" leads: a symptom, a tab, or the network check. */
  function go(g) {
    if (g.symptom) Trouble.open(g.symptom);
    else if (g.netcheck) App.checkNetworks();
    else if (g.tab) App.show(g.tab);
  }

  return { DEVICES, ORDER, table, dot, words, source, nowIds, go, liveMode, liveCtx, onlyNow, showsNow, motorCtx, testWord, has: name => !!DEVICES[name] };
})();
