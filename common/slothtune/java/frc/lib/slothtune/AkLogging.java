package frc.lib.slothtune;

import edu.wpi.first.math.geometry.Pose2d;
import edu.wpi.first.math.geometry.Rotation2d;
import edu.wpi.first.math.kinematics.SwerveModuleState;
import edu.wpi.first.hal.PowerDistributionJNI;
import edu.wpi.first.hal.PowerDistributionVersion;
import edu.wpi.first.wpilibj.CAN;
import edu.wpi.first.wpilibj.DriverStation;
import edu.wpi.first.wpilibj.PowerDistribution;
import edu.wpi.first.wpilibj.RobotBase;
import edu.wpi.first.wpilibj.RuntimeType;
import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.littletonrobotics.conduit.ConduitApi;
import org.littletonrobotics.junction.Logger;
import org.littletonrobotics.junction.networktables.NT4Publisher;
import org.littletonrobotics.junction.wpilog.WPILOGWriter;

/**
 * AdvantageKit on both robots: every match logged to a USB stick (or a roboRIO 2's SD card), and
 * everything streamed live to AdvantageScope. The only class in the library that knows AdvantageKit exists.
 *
 * <p>What AdvantageKit records on its own once started: the Driver Station (mode, joysticks),
 * {@code SystemStats} (battery voltage and current, brownouts, and the CAN bus's utilization,
 * bus-off, TX-full and receive/transmit error counts) and {@code PowerDistribution} (every PDH
 * channel's current, the PDH voltage, faults and sticky faults). Those are the raw signals the
 * CAN and power fault finding reads.
 *
 * <p>What this adds every loop, under AdvantageKit's {@code RealOutputs}:
 *
 * <ul>
 *   <li>{@code SwerveStates/Measured} and {@code SwerveStates/Setpoints}: AdvantageScope's Swerve
 *       tab draws these;
 *   <li>{@code Odometry/Robot}: its Field tab draws this;
 *   <li>{@code Motors/<name>/...}: every motor the guard watches - stage, heat, temperature,
 *       current, limit, the controller's own supply voltage, and any failure it has flagged; and its
 *       SPARK's own fault and warning words, sticky ones too ({@link StickyLog});
 *   <li>{@code SlothTune/Boot/Report}: once, what each SPARK still remembered from the run before;
 *       with {@code SlothTune/Boot/Rio} and {@code SlothTune/Boot/Pdh}, the roboRIO's and the PDH's
 *       health as it stood then ({@link HealthLog}), and {@code SlothTune/Boot/Settings}, the
 *       settings each SPARK said it had;
 *   <li>{@code SlothTune/Can/Silent}: the CAN devices not heard for a tenth of a second, when the
 *       CAN listener is switched on ({@link CanHeard});
 *   <li>{@code SlothTune/Can/Quiet}: each CAN device's quiet spells, counted, and the longest, so an
 *       interruption too short to see live is still in the log ({@link CanHeard});
 *   <li>{@code SlothTune/Can/Frames}: how often each SPARK sends each of its status frames, for a
 *       bus-load budget ({@link CanFrames});
 *   <li>{@code SlothTune/Test}: which tuning test, if any, was running;
 *   <li>{@code SlothTune/Commands/Active} and {@code Ended}: which commands were running, and how
 *       each scheduled one ended ({@link CommandLog}), only when they change.
 * </ul>
 *
 * <p>Where logs go: a USB stick when one is plugged in ({@code /U/logs}). Without one, a roboRIO 2
 * logs to its SD card ({@code /home/lvuser/logs}), deleting its oldest logs first so the card keeps
 * {@value #SD_KEEP_FREE_MB} MB free, and not logging at all if it cannot keep
 * {@value #SD_MIN_FREE_MB} MB free. A roboRIO 1 has no SD card - only a small internal flash that
 * the operating system needs - so without a stick it only streams live. WPILib's own
 * DataLogManager picks the same folders; AdvantageKit's logs are bigger, so this keeps more space
 * free than its 50 MB.
 */
public final class AkLogging {
  static final String USB_LOGS = "/U/logs";
  static final String SD_LOGS = "/home/lvuser/logs";
  static final long SD_KEEP_FREE_MB = 1000;
  static final long SD_MIN_FREE_MB = 300;
  static final int KEEP_NEWEST = 10;
  private static final long MB = 1_000_000L;
  private static final int SPACE_CHECK_LOOPS = 1500;
  private static final long LOW_SPACE_MB = 150;

  private static boolean started;
  private static String logFolder;
  private static int loops;
  private static boolean warnedLowSpace;
  private static final Map<String, String[]> KEYS = new HashMap<>();

  private AkLogging() {}

  /**
   * Starts AdvantageKit. Call it first in {@code Robot}'s constructor; {@code Robot} must extend
   * {@code LoggedRobot}.
   *
   * @return where the logs go, in a sentence
   */
  public static String start(String project) {
    if (started) {
      return "AdvantageKit was already started.";
    }
    Logger.recordMetadata("ProjectName", project);
    Logger.recordMetadata("SlothTuneProtocol", Integer.toString(SlothTuneTopics.PROTOCOL_VERSION));
    // WPILib 2027 moves the field's zero from the blue corner to the middle of the field and turns it
    // around, and a pose in a log doesn't say which it is. Change this to "center" in the 2027 port.
    Logger.recordMetadata("FieldFrame", "corner");
    String where;
    if (RobotBase.isReal()) {
      File usb = new File("/U");
      String folder = chooseFolder(usb.isDirectory() && usb.canWrite(), RobotBase.getRuntimeType());
      if (USB_LOGS.equals(folder)) {
        where = "Logging every match to the USB stick (" + USB_LOGS + ") and streaming to AdvantageScope.";
      } else if (SD_LOGS.equals(folder)) {
        File dir = new File(SD_LOGS);
        dir.mkdirs();
        List<File> gone = pruneOldLogs(dir, SD_KEEP_FREE_MB * MB, KEEP_NEWEST, dir.getUsableSpace());
        for (File f : gone) {
          System.out.println("[slothtune] Deleted old log " + f.getName() + " to keep the SD card from filling.");
        }
        long freeMb = dir.getUsableSpace() / MB;
        if (freeMb >= SD_MIN_FREE_MB) {
          where = "No USB stick: logging every match to the roboRIO 2's SD card (" + SD_LOGS + ", "
              + freeMb + " MB free" + (gone.isEmpty() ? "" : ", " + gone.size() + " oldest logs deleted")
              + ") and streaming to AdvantageScope. To download them, set AdvantageScope's roboRIO log"
              + " folder to " + SD_LOGS + ".";
        } else {
          folder = null;
          where = "No USB stick, and the SD card has only " + freeMb + " MB free (logging needs "
              + SD_MIN_FREE_MB + " MB): streaming live to AdvantageScope, but no match log is kept."
              + " Insert a FAT32 USB stick to keep logs.";
          DriverStation.reportWarning("[AdvantageKit] " + where, false);
        }
      } else {
        where = "No USB stick in the roboRIO 1 (it has no SD card to log to): streaming live to"
            + " AdvantageScope, but no match log is kept. Insert a FAT32 USB stick to keep logs.";
        if (revLoggingOff(folder, RobotBase.getRuntimeType()) && stopRevLogging()) {
          where += " REVLib's own logging is off too, so it cannot fill the roboRIO's storage.";
        }
        DriverStation.reportWarning("[AdvantageKit] " + where, false);
      }
      if (folder != null) {
        Logger.addDataReceiver(new WPILOGWriter(folder));
        logFolder = folder;
      }
    } else {
      // Off by default so simulation never fills a disk; set AKIT_SIM_LOG to a folder to keep logs
      // from a simulated run, e.g. to test the post-match summary.
      String simLog = System.getenv("AKIT_SIM_LOG");
      if (simLog != null && !simLog.isBlank()) {
        Logger.addDataReceiver(new WPILOGWriter(simLog));
        logFolder = simLog;
        where = "Simulation: logging to " + simLog + " and streaming to AdvantageScope.";
      } else {
        where = "Simulation: streaming live to AdvantageScope; nothing is saved.";
      }
    }
    Logger.addDataReceiver(new NT4Publisher());
    Logger.recordMetadata("LogDestination", where);
    Logger.start();
    started = true;
    System.out.println("[slothtune] " + where);
    return where;
  }

  /** Whether {@link #start} ran: in unit tests it never does, and nothing is recorded. */
  public static boolean isStarted() {
    return started;
  }

  // The REV PDH's clear-faults frame (WPILib's HAL_ClearREVPDHStickyFaults, PDHFrames.h):
  // manufacturer REV, device type power distribution, API 110 (extended id 0x8051b80), no data.
  static final int REV_MANUFACTURER = 5;
  static final int POWER_DISTRIBUTION = 8;
  static final int PDH_CLEAR_FAULTS_API = (0x8051b80 >> 6) & 0x3FF;

  /**
   * Clears the PDH's sticky faults: the same empty CAN frame WPILib's {@code clearStickyFaults}
   * sends, on a CAN handle of our own (AdvantageKit holds the PDH's, and a second
   * {@code PowerDistribution} would be refused; CAN handles are not exclusive). Its CAN id and type
   * come from AdvantageKit's Conduit. False before {@link #start}, or with no REV PDH.
   */
  public static boolean clearPdhStickyFaults() {
    if (!started) {
      return false;
    }
    ConduitApi c = ConduitApi.getInstance();
    if (c.getPDPChannelCount() <= 0 || c.getPDPType() != PowerDistribution.ModuleType.kRev.value) {
      return false;
    }
    try (CAN can = new CAN(c.getPDPModuleId(), REV_MANUFACTURER, POWER_DISTRIBUTION)) {
      can.writePacket(new byte[0], PDH_CLEAR_FAULTS_API);
      return true;
    } catch (RuntimeException e) {
      return false;
    }
  }

  /**
   * Every PDH channel's current this loop, amps: the same snapshot AdvantageKit logs, read through
   * its Conduit layer, because a second {@code PowerDistribution} handle would be refused. Empty
   * before {@link #start}.
   */
  public static double[] pdhCurrents() {
    if (!started) {
      return new double[0];
    }
    ConduitApi c = ConduitApi.getInstance();
    double[] out = new double[Math.max(0, c.getPDPChannelCount())];
    for (int i = 0; i < out.length; i++) {
      out[i] = c.getPDPChannelCurrent(i);
    }
    return out;
  }

  /**
   * The PDH's input voltage and total current this loop, {@code {volts, amps}}: the battery as the
   * robot sees it, read the same way as {@link #pdhCurrents}. Empty before {@link #start} or with
   * no PDH on the bus.
   */
  public static double[] pdhPower() {
    if (!started) {
      return new double[0];
    }
    ConduitApi c = ConduitApi.getInstance();
    if (c.getPDPChannelCount() <= 0) {
      return new double[0];
    }
    return new double[] {c.getPDPVoltage(), c.getPDPTotalCurrent()};
  }

  private static final long[] NO_WORDS = new long[0];

  /**
   * Decision 434: the REV PDH's two fault words, {@code {happening now, sticky}}, from the snapshot
   * AdvantageKit's Conduit takes each loop (it already asked the PDH; this asks nothing more). The
   * bits are as Conduit packs them ({@link HealthLog#pdhNames}). Empty before {@link #start} or with
   * no REV PDH. Conduit keeps the last words of a PDH that has gone quiet.
   */
  public static long[] pdhFaultWords() {
    if (!started) {
      return NO_WORDS;
    }
    ConduitApi c = ConduitApi.getInstance();
    if (c.getPDPChannelCount() <= 0 || c.getPDPType() != PowerDistribution.ModuleType.kRev.value) {
      return NO_WORDS;
    }
    return new long[] {c.getPDPFaults(), c.getPDPStickyFaults()};
  }

  /** The REV PDH's CAN id as AdvantageKit found it; -1 before {@link #start} or with no REV PDH. */
  public static int pdhCanId() {
    if (!started) {
      return -1;
    }
    ConduitApi c = ConduitApi.getInstance();
    if (c.getPDPChannelCount() <= 0 || c.getPDPType() != PowerDistribution.ModuleType.kRev.value) {
      return -1;
    }
    return c.getPDPModuleId();
  }

  /**
   * Decision 433: how often each SPARK sends each status frame ({@link CanFrames}), each
   * {@code name|canId|periods}, under {@code SlothTune/Can/Frames}; at startup and when one changes.
   */
  static void recordCanFrames(String[] lines) {
    if (started) {
      Logger.recordOutput("SlothTune/Can/Frames", lines);
    }
  }

  /**
   * Decisions 428, 429: each CAN device's quiet spells ({@link CanHeard}), triples of device, count
   * and the longest that has ended in seconds, under {@code SlothTune/Can/Quiet}; written when they
   * change, so a short interruption is in the match log.
   */
  static void recordCanQuiet(double[] triples) {
    if (started) {
      Logger.recordOutput("SlothTune/Can/Quiet", triples);
    }
  }

  /**
   * Decision 429: the CAN devices that have gone quiet ({@link CanHeard}), each {@code device|name},
   * under {@code SlothTune/Can/Silent}; written when the list changes.
   */
  static void recordCanSilent(String[] devices) {
    if (started) {
      Logger.recordOutput("SlothTune/Can/Silent", devices);
    }
  }

  private static volatile String pdhFirmware = "";
  private static volatile boolean pdhFirmwareAsking;
  private static int pdhFirmwareAsks;
  static final int PDH_FIRMWARE_ASKS = 3;

  /**
   * Decision 434: the REV PDH's firmware version, "1.2.3"; empty until known. The PDH only says when
   * asked, and WPILib's call waits up to a tenth of a second for the answer, so the asking is done
   * on a thread of its own, never in the robot loop: this returns at once with what is known so far.
   * Asked only on a real robot with a REV PDH that is powered (its voltage has been read), at most
   * {@value #PDH_FIRMWARE_ASKS} times, on the handle AdvantageKit already holds. Not run on a robot.
   */
  public static String pdhFirmware() {
    if (!started || !pdhFirmware.isEmpty() || pdhFirmwareAsking || pdhFirmwareAsks >= PDH_FIRMWARE_ASKS
        || !RobotBase.isReal()) {
      return pdhFirmware;
    }
    ConduitApi c = ConduitApi.getInstance();
    if (c.getPDPChannelCount() <= 0 || c.getPDPType() != PowerDistribution.ModuleType.kRev.value
        || !(c.getPDPVoltage() > 1.0)) {
      return "";
    }
    pdhFirmwareAsks++;
    pdhFirmwareAsking = true;
    int handle = c.getPDPHandle();
    Thread asker = new Thread(() -> {
      try {
        PowerDistributionVersion v = PowerDistributionJNI.getVersion(handle);
        if (v != null && (v.firmwareMajor != 0 || v.firmwareMinor != 0 || v.firmwareFix != 0)) {
          pdhFirmware = v.firmwareMajor + "." + v.firmwareMinor + "." + v.firmwareFix;
        }
      } catch (RuntimeException | LinkageError e) {
        // It didn't answer: the version stays unknown, and it is asked again later.
      } finally {
        pdhFirmwareAsking = false;
      }
    }, "slothtune-pdh-version");
    asker.setDaemon(true);
    asker.start();
    return "";
  }

  /** The folder match logs are written to, or null when none are kept. */
  public static String logFolder() {
    return logFolder;
  }

  /**
   * Where to keep match logs: the USB stick if one is writable, else a roboRIO 2's SD card, else
   * nowhere (null) - a roboRIO 1's internal flash is too small to share with the operating system.
   */
  static String chooseFolder(boolean usbWritable, RuntimeType type) {
    if (usbWritable) {
      return USB_LOGS;
    }
    return type == RuntimeType.kRoboRIO2 ? SD_LOGS : null;
  }

  /**
   * Whether to turn REVLib's own status logging off (decision 458): only on a roboRIO 1 with nowhere
   * to keep a log. Without a USB stick REVLib writes its .revlog files to /home/lvuser/logs, which on
   * a roboRIO 1 is the small internal storage the operating system shares: it filled one to 7 MB
   * free, where REVLib stops logging anyway. A roboRIO 2 keeps it: that folder is on its SD card.
   */
  static boolean revLoggingOff(String folder, RuntimeType type) {
    return folder == null && type == RuntimeType.kRoboRIO;
  }

  /**
   * Turns REVLib's automatic status logging off. REV: it must be called before any other REVLib
   * function, which is why {@link #start} is the first line of {@code Robot}'s constructor.
   *
   * @return false when this REVLib has no such call
   */
  private static boolean stopRevLogging() {
    try {
      com.revrobotics.util.StatusLogger.disableAutoLogging();
      return true;
    } catch (Throwable e) {
      return false;
    }
  }

  /**
   * Deletes the oldest {@code .wpilog} files in {@code dir} until {@code wantFreeBytes} are free,
   * always keeping the newest {@code keepNewest}: WPILib's DataLogManager rule, with a bigger
   * margin.
   *
   * @param usableBytes the free space now
   * @return the files deleted, oldest first
   */
  static List<File> pruneOldLogs(File dir, long wantFreeBytes, int keepNewest, long usableBytes) {
    List<File> deleted = new ArrayList<>();
    File[] logs = dir.listFiles((d, name) -> name.toLowerCase(Locale.ROOT).endsWith(".wpilog"));
    if (logs == null || usableBytes >= wantFreeBytes) {
      return deleted;
    }
    Arrays.sort(logs, Comparator.comparingLong(File::lastModified));
    long free = usableBytes;
    for (int i = 0; i < logs.length - keepNewest && free < wantFreeBytes; i++) {
      long size = logs[i].length();
      if (logs[i].delete()) {
        deleted.add(logs[i]);
        free += size;
      }
    }
    return deleted;
  }

  /**
   * The robot's checks (ModuleWatch): each one's count of episodes this session, under
   * {@code SlothTune/Watch/<module, motor or Robot>/<check>}, for the post-match summary.
   */
  static void recordWatch(List<ModuleWatch.Flag> flags) {
    if (!started) {
      return;
    }
    // Each count when it changes (and once at the start): a log keeps a value until the next one,
    // and a quiet loop then builds no keys and boxes no numbers.
    for (int i = 0; i < flags.size(); i++) {
      ModuleWatch.Flag f = flags.get(i);
      if (f.count != f.loggedCount) {
        f.loggedCount = f.count;
        Logger.recordOutput(f.logKey, f.count);
      }
    }
  }

  /**
   * Decision 320: the radio's answer, {@code Radio/Connected} and {@code Radio/Status}, from the robot
   * loop only and only when it changed ({@link RadioStatus#record}). After the match reads a stretch
   * of not connected while the log runs on as the radio rebooting, not the roboRIO.
   */
  static void recordRadio(boolean connected, String body) {
    if (started) {
      Logger.recordOutput("Radio/Connected", connected);
      Logger.recordOutput("Radio/Status", body == null ? "" : body);
    }
  }

  private static final FaultLog.Sink FAULT_SINK = new FaultLog.Sink() {
    @Override
    public void count(String key, int count) {
      Logger.recordOutput("SlothTune/Faults/Counts/" + key, count);
    }

    @Override
    public void lists(String[] seen, String[] active) {
      Logger.recordOutput("SlothTune/Faults/Seen", seen);
      Logger.recordOutput("SlothTune/Faults/Active", active);
    }
  };

  /**
   * Decision 321: each Robot Health fault's count, and the Seen and Active lists, only what changed
   * ({@link FaultLog}), for After the match: when each began, how often, and its trend.
   */
  static void recordFaults(FaultLog faults) {
    if (started) {
      faults.drain(FAULT_SINK);
    }
  }

  /** Decision 440: where {@link CommandLog}'s lists go, read by After the match's timeline. */
  static final String COMMANDS_KEY = "SlothTune/Commands/";

  /**
   * Decision 440: the commands running now, each {@code path|needs|kinds}, when the list changed
   * ({@link CommandLog}).
   */
  static void recordCommandsActive(String[] entries) {
    if (started) {
      Logger.recordOutput(COMMANDS_KEY + "Active", entries);
    }
  }

  /**
   * Decision 440: the scheduled commands that ended this loop, each {@code seq|element|how|by}; the
   * counter in front makes every write different, so none is dropped as a repeat.
   */
  static void recordCommandsEnded(String[] entries) {
    if (started) {
      Logger.recordOutput(COMMANDS_KEY + "Ended", entries);
    }
  }

  private static final Map<String, String[]> FAULT_KEYS = new HashMap<>();

  /**
   * Decision 431: one motor's fault and warning words as its SPARK sends them, and the names of the
   * bits set, under {@code Motors/<name>/}: {@code Faults}, {@code StickyFaults}, {@code Warnings},
   * {@code StickyWarnings}, and each with {@code Names} for the String[] ({@link StickyLog}).
   */
  static void recordMotorFaults(String name, int[] words, String[][] names) {
    if (!started) {
      return;
    }
    String[] k = FAULT_KEYS.computeIfAbsent(name, n -> {
      String b = "Motors/" + n + "/";
      return new String[] {b + "Faults", b + "StickyFaults", b + "Warnings", b + "StickyWarnings",
          b + "FaultNames", b + "StickyFaultNames", b + "WarningNames", b + "StickyWarningNames"};
    });
    for (int w = 0; w < 4; w++) {
      Logger.recordOutput(k[w], words[w]);
      Logger.recordOutput(k[4 + w], names[w]);
    }
  }

  /** Decision 437: where the boot report goes: what the last run left behind, logged once. */
  static final String BOOT_KEY = "SlothTune/Boot/";

  /**
   * Decision 437: the boot report, once: each motor as {@code name|present|firmware|stickyFaults|
   * stickyWarnings}, as its SPARK was found when the code started ({@link StickyLog#bootReport}).
   */
  static void recordBoot(String[] motors) {
    if (started) {
      Logger.recordOutput(BOOT_KEY + "Report", motors);
    }
  }

  /**
   * Decision 556: with the boot report, once: the settings each SPARK said it had as the code
   * started, {@code name|name=value;name=value} ({@link SlothTuneTopics#MOTORS_SETTINGS}). A SPARK
   * that missed one of its settings is in the match's own log this way.
   */
  static void recordBootSettings(String[] settings) {
    if (started) {
      Logger.recordOutput(BOOT_KEY + "Settings", settings);
    }
  }

  /**
   * Decisions 430, 434: with the boot report, once: the roboRIO's numbers and the PDH's entries as
   * they stood then, in the shapes of {@code /SlothTune/Health/Rio} and {@code Pdh}
   * ({@link HealthLog}). The rail fault counts are since the roboRIO powered on, so they carry over
   * from the run before.
   */
  static void recordBootHealth(double[] rio, String[] pdh) {
    if (started) {
      Logger.recordOutput(BOOT_KEY + "Rio", rio);
      Logger.recordOutput(BOOT_KEY + "Pdh", pdh);
    }
  }

  /** Decision 341: the brownout guard's keys, read by After the match (logsummary.py). */
  static final String BROWNOUT_KEY = "SlothTune/Brownout/";

  private static final BrownoutGuard.Sink BROWNOUT_SINK = new BrownoutGuard.Sink() {
    @Override
    public void mode(String mode) {
      Logger.recordOutput(BROWNOUT_KEY + "Mode", mode);
    }

    @Override
    public void trims(double driveCapA, double mechanismCapA, String reason) {
      Logger.recordOutput(BROWNOUT_KEY + "DriveCapA", driveCapA);
      Logger.recordOutput(BROWNOUT_KEY + "MechanismCapA", mechanismCapA);
      Logger.recordOutput(BROWNOUT_KEY + "Reason", reason == null ? "" : reason);
    }

    @Override
    public void estimate(double restV, double ohms, double predictedV) {
      Logger.recordOutput(BROWNOUT_KEY + "RestVolts", restV);
      Logger.recordOutput(BROWNOUT_KEY + "Ohms", ohms);
      Logger.recordOutput(BROWNOUT_KEY + "PredictedVolts", predictedV);
    }
  };

  /**
   * Decision 341: the brownout guard's mode once, each trim when it changes (DriveCapA and
   * MechanismCapA, 0 when none, and why), and its battery estimate five times a second.
   */
  static void recordBrownout(BrownoutGuard guard) {
    if (started) {
      guard.drain(BROWNOUT_SINK);
    }
  }

  /** Where {@link #recordAuto} logs: After the match's Compare autos reads it (decision 322). */
  static final String AUTO_KEY = "SlothTune/Auto";

  /**
   * Says which auto is about to run: call it from {@code autonomousInit} with the auto's name (as
   * PathPlanner or the dashboard's chooser calls it), so the match log names it. Sloth Tune's After
   * the match then compares only the matches that ran the same auto (decision 322). A blank name
   * logs nothing; before {@link #start} nothing is logged. Returns the name as logged.
   */
  public static String recordAuto(String name) {
    String n = name == null ? "" : name.trim();
    if (started && !n.isEmpty()) {
      Logger.recordOutput(AUTO_KEY, n);
    }
    return n;
  }

  /**
   * Decision 396: the tags the cameras see together, ten numbers a tag as {@code LIVE_VISION_SIGHTINGS}
   * has them, and which camera saw each. After the match finds a tag hung in the wrong place from them.
   */
  static void recordTags(double[] tags, String[] cameras) {
    if (started) {
      Logger.recordOutput("SlothTune/Vision/Cameras", cameras);
      Logger.recordOutput("SlothTune/Vision/Tags", tags);
    }
  }

  /**
   * Decision 569: where a camera that saw two or more tags puts the robot, {@code {x m, y m, heading deg}}. After
   * the match reads the last ones before auto: where the robot was set down, before Reset Odom says otherwise. One
   * tag alone is left out: its heading is a guess.
   */
  static void recordVisionPose(double[] p) {
    if (started) {
      Logger.recordOutput("SlothTune/Vision/Pose", new Pose2d(p[0], p[1], Rotation2d.fromDegrees(p[2])));
    }
  }

  /** Which battery is in ("" until picked), every loop, for the post-match summary. */
  static void recordBattery(String id) {
    if (started) {
      Logger.recordOutput("SlothTune/Battery", id);
    }
  }

  /**
   * Every live gain, whenever one changes (and once at the start), so a match log says what the
   * robot was running, and why it changed: {@code SlothTune/Gains/Reason} is the person's or the
   * agent's reason ("Tune tab, advice: ...", "edited in AdvantageScope: Steer/kP"). Under
   * {@code RealOutputs/SlothTune/Gains/}.
   */
  static void recordGains(Map<String, Double> gains, String reason) {
    if (!started) {
      return;
    }
    for (Map.Entry<String, Double> e : gains.entrySet()) {
      Logger.recordOutput("SlothTune/Gains/" + e.getKey(), e.getValue());
    }
    Logger.recordOutput("SlothTune/Gains/Reason", reason == null ? "" : reason);
  }

  /** Warns once if the disk being logged to runs low during a long session. */
  private static void checkSpace() {
    if (logFolder == null || warnedLowSpace || ++loops < SPACE_CHECK_LOOPS) {
      return;
    }
    loops = 0;
    long freeMb = new File(logFolder).getUsableSpace() / MB;
    if (freeMb < LOW_SPACE_MB) {
      warnedLowSpace = true;
      DriverStation.reportWarning("[AdvantageKit] Only " + freeMb + " MB left where logs are kept ("
          + logFolder + "). Download and delete old logs; restarting the robot code also clears the"
          + " oldest on a roboRIO 2's SD card.", false);
    }
  }

  /**
   * Decision 274: each CAN bus's port and counters (SlothTuneTopics.WIRING_CAN_BUSES), so a match
   * log says which bus a cut or its errors were on.
   */
  static void recordCan(double[] buses) {
    if (started) {
      Logger.recordOutput("Wiring/CanBuses", buses);
    }
  }

  /** One loop's outputs, every motor's included, each module read here. */
  static void record(DrivetrainIO io, List<MotorGuard.Motor> motors, String test) {
    record(io, null, null, null, null, motors, test, -1);
  }

  /**
   * One loop's outputs. Called by {@link SlothTune#periodic}. Decision 318 (12-14, Sloth Tune's own
   * loop at 22-31 ms of every 20): the module angles, speeds and setpoints live data read this loop
   * (null to read them here), and each motor's thirteen outputs ten times a second, a fifth of the
   * motors each loop ({@code beat} counts loops; below 0, every motor every loop).
   */
  static void record(DrivetrainIO io, double[] steer, double[] driveV, double[] steerSp, double[] driveSp,
      List<MotorGuard.Motor> motors, String test, long beat) {
    if (!started) {
      return;
    }
    checkSpace();
    int n = io.moduleCount();
    SwerveModuleState[] measured = new SwerveModuleState[n];
    SwerveModuleState[] setpoints = new SwerveModuleState[n];
    for (int m = 0; m < n; m++) {
      double angle = has(steer, m) ? steer[m] : io.steerDeg(m);
      measured[m] = new SwerveModuleState(has(driveV, m) ? driveV[m] : io.driveMps(m), Rotation2d.fromDegrees(angle));
      double spV = has(driveSp, m) ? driveSp[m] : io.driveSetpointMps(m);
      double spA = has(steerSp, m) ? steerSp[m] : io.steerSetpointDeg(m);
      setpoints[m] = new SwerveModuleState(Double.isFinite(spV) ? spV : 0,
          Rotation2d.fromDegrees(Double.isFinite(spA) ? spA : angle));
    }
    Logger.recordOutput("SwerveStates/Measured", measured);
    Logger.recordOutput("SwerveStates/Setpoints", setpoints);
    double[] p = io.pose();
    Logger.recordOutput("Odometry/Robot", new Pose2d(p[0], p[1], Rotation2d.fromDegrees(p[2])));
    Logger.recordOutput("Drive/GyroYawDeg", io.headingDeg());
    int i = 0;
    for (MotorGuard.Motor m : motors) {
      if (beat >= 0 && (beat + i++) % 5 != 0) {
        continue;
      }
      String[] k = KEYS.computeIfAbsent(m.name, name -> {
        String b = "Motors/" + name + "/";
        return new String[] {b + "Stage", b + "HeatPct", b + "TempC", b + "Amps", b + "LimitA",
            b + "BusVolts", b + "Flags", b + "Present", b + "Dropouts", b + "Resets", b + "Brownouts",
            b + "Rpm", b + "AppliedVolts"};
      });
      Logger.recordOutput(k[0], m.stage().name());
      Logger.recordOutput(k[1], 100 * m.heatFraction());
      Logger.recordOutput(k[2], m.tempC());
      Logger.recordOutput(k[3], m.amps());
      Logger.recordOutput(k[4], m.activeLimitA());
      Logger.recordOutput(k[5], m.busVolts());
      Logger.recordOutput(k[6], m.flags());
      Logger.recordOutput(k[7], m.present());
      Logger.recordOutput(k[8], m.dropouts());
      Logger.recordOutput(k[9], m.resets());
      Logger.recordOutput(k[10], m.brownouts());
      // Speed and volts together say which motor it really is (rpm per volt) and how fast it got.
      Logger.recordOutput(k[11], m.rpm());
      Logger.recordOutput(k[12], m.appliedVolts());
    }
    Logger.recordOutput("SlothTune/Test", test);
  }

  private static boolean has(double[] a, int m) {
    return a != null && m < a.length;
  }
}
