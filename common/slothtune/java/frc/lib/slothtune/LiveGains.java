package frc.lib.slothtune;

import edu.wpi.first.networktables.DoubleEntry;
import edu.wpi.first.networktables.DoublePublisher;
import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.IntegerSubscriber;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringPublisher;
import edu.wpi.first.networktables.StringSubscriber;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Gains that can be changed on the running robot from the laptop, without a redeploy.
 *
 * <p>The laptop writes any of the {@code /SlothTune/Gains/...} values, then bumps
 * {@code ApplySeq}. The robot applies the whole set together, once, so a P and a D changed at the
 * same moment land together rather than one loop apart.
 *
 * <p>With {@code "advantageScopeTuning": true} in slothtune.json, every gain is also published
 * under {@code /Tuning/SlothTune/...}, the table AdvantageScope's tuning mode edits. An edit there
 * goes through the same bounds; it is refused while a test is running (it would spoil the
 * measurement) or with the FMS attached, and the field then snaps back to what is really running.
 * Both views always show the same values, whoever changed them.
 *
 * <p>Three rules hold everywhere:
 *
 * <ul>
 *   <li><b>Never persisted.</b> Nothing here is written to a motor controller's flash. A power cycle
 *       or a restart puts back whatever the JSON files say. To keep a value, the laptop tool writes
 *       it into the JSON and you redeploy, so the repository is always the source of truth.
 *   <li><b>Bounded here, not just on the laptop.</b> A value outside {@link #SPECS} is refused for its
 *       whole group, so a mistyped decimal point from any client cannot reach a motor.
 *   <li><b>Echoed.</b> {@code Gains/Applied/...} always shows what the robot is actually running, so
 *       the laptop never has to assume a write landed.
 * </ul>
 *
 * <p>Units are the motor controller's own. On the SPARKs with YAGSL's conversion factors, steering
 * gains are duty cycle per degree and drive gains are duty cycle per (m/s). The derivative term on a
 * SPARK is per 1 ms controller step, not per second. These units change when REVLib drops
 * conversion factors in 2027; see {@code docs/MIGRATION_2027.md}.
 */
final class LiveGains {
  /** A tunable value and the range the robot will accept. */
  record Spec(String key, double min, double max, String group) {}

  static final List<Spec> SPECS = new ArrayList<>();

  private static void spec(String key, double min, double max, String group) {
    SPECS.add(new Spec(key, min, max, group));
  }

  static {
    spec("Steer/kP", 0, 0.2, "steerPid");
    spec("Steer/kI", 0, 0.01, "steerPid");
    spec("Steer/kD", 0, 2.0, "steerPid");
    spec("Steer/IZone", 0, 90, "steerPid");
    spec("Drive/kP", 0, 2.0, "drivePid");
    spec("Drive/kI", 0, 0.5, "drivePid");
    spec("Drive/kD", 0, 5.0, "drivePid");
    spec("Drive/IZone", 0, 5, "drivePid");
    spec("Steer/RampS", 0, 1.0, "ramp");
    spec("Drive/RampS", 0, 1.0, "ramp");
    spec("Drive/VelPeriodMs", 0, 64, "velFilter");
    spec("Drive/VelDepth", 0, 8, "velFilter");
    spec("Chassis/AngVelCoeff", -0.3, 0.3, "angVel");
    spec("EncoderSync/Enabled", 0, 1, "encSync");
    spec("EncoderSync/DeadbandDeg", 0.25, 10, "encSync");
    // Decision 305: YAGSL's heading PID (fraction of top turn speed per radian) and heading correction.
    spec("Heading/kP", 0, 3.0, "headingPid");
    spec("Heading/kI", 0, 1.0, "headingPid");
    spec("Heading/kD", 0, 0.5, "headingPid");
    spec("Heading/Enabled", 0, 1, "headingOn");
  }

  static final String[] POD_LOOPS = {"Steer", "Drive"};
  static final String[] PID_KEYS = {"kP", "kI", "kD", "IZone"};

  /** A pod's own gain: {@code Pod/frontleft/Steer/kP}. */
  static String podKey(String module, String loop, String k) {
    return "Pod/" + module + "/" + loop + "/" + k;
  }

  /** Bounds for every module's feedforward. */
  static final Spec FF_KS = new Spec("kS", 0, 1.5, "ff");

  static final Spec FF_KV = new Spec("kV", 0.5, 8.0, "ff");
  static final Spec FF_KA = new Spec("kA", 0, 4.0, "ff");

  private final DrivetrainIO io;
  private final long bootId;
  private final Map<String, Spec> specByKey = new LinkedHashMap<>();
  private final Map<String, DoubleEntry> requested = new LinkedHashMap<>();
  private final Map<String, DoublePublisher> applied = new LinkedHashMap<>();
  private final Map<String, Double> current = new LinkedHashMap<>();
  /** The groups {@link #onSpark} sent since the code started: at startup from slothtune.json, or live. */
  private final Set<String> sent = new LinkedHashSet<>();
  private final IntegerSubscriber applySeq;
  private final IntegerSubscriber applyBootId;
  private final StringSubscriber reasonSub;
  /** Why the gains last changed, for the match log: the laptop's reason, AdvantageScope, or the start. */
  private String reason = "the values in the files, at startup";
  private final IntegerPublisher appliedSeq;
  private final StringPublisher status;
  private long lastSeq;
  /** AdvantageScope's view, when the tuning bridge is on: the entries and what was last shown. */
  private final Map<String, DoubleEntry> tuning = new LinkedHashMap<>();
  private final Map<String, Double> shown = new LinkedHashMap<>();
  private final StringPublisher tuningStatus;
  /** Whether a gain changed since {@link #takeChanged} was last asked; true at the start. */
  private boolean changed = true;
  /**
   * Decision 178: how long after a client connects its AdvantageScope values are taken as re-sent, not
   * edited. A NetworkTables client sends its last values again when it (re)connects, and AdvantageScope
   * can't say which robot program an edit was for, so a value tried before a reboot came back live.
   */
  static final double RECONNECT_GRACE_S = 2.0;
  private final Set<String> peers = new HashSet<>();
  private double clockS;
  private double reconnectUntilS = Double.NEGATIVE_INFINITY;

  /**
   * The drive speed filter in force, so the tuner shows real numbers rather than 0 for "not set":
   * the robot's own setting if it has one, else what stands on the motor. YAGSL sets a SPARK's
   * quadrature window to 10 ms x 2, which a Vortex's encoder uses; a NEO's hall sensor keeps the
   * SPARK's 32 ms x 8 (the laptop's revspecs.drive_speed_sensor says the same).
   */
  static int[] driveFilterInForce(int periodMs, int depth, MotorKind kind) {
    if (periodMs > 0 && depth > 0) {
      return new int[] {periodMs, depth};
    }
    return kind == MotorKind.VORTEX ? new int[] {10, 2} : new int[] {32, 8};
  }

  LiveGains(NetworkTableInstance nt, DrivetrainIO io, SlothTuneConfig config, long bootId) {
    this.io = io;
    this.bootId = bootId;
    if (config.driveVelocityPeriodMs > 0 && config.driveVelocityDepth > 0) {
      sent.add("velFilter");
    }
    for (Map<String, double[]> pod : config.podGains.values()) {
      for (String loop : pod.keySet()) {
        sent.add(loop + "Pid:0");  // any one pod's: resend sends every pod its own
      }
    }
    for (Spec s : SPECS) {
      specByKey.put(s.key(), s);
    }
    for (int m = 0; m < io.moduleCount(); m++) {
      String base = "FF/" + io.moduleName(m) + "/";
      specByKey.put(base + "kS", new Spec(base + "kS", FF_KS.min(), FF_KS.max(), "ff:" + m));
      specByKey.put(base + "kV", new Spec(base + "kV", FF_KV.min(), FF_KV.max(), "ff:" + m));
      specByKey.put(base + "kA", new Spec(base + "kA", FF_KA.min(), FF_KA.max(), "ff:" + m));
    }
    // Each pod's own PID, within the same bounds as the shared one: Pod/<module>/Steer/kP and so on.
    for (int m = 0; m < io.moduleCount(); m++) {
      for (String loop : POD_LOOPS) {
        for (String k : PID_KEYS) {
          Spec shared = specByKey.get(loop + "/" + k);
          String key = podKey(io.moduleName(m), loop, k);
          specByKey.put(key, new Spec(key, shared.min(), shared.max(), loop.toLowerCase(Locale.ROOT) + "Pid:" + m));
        }
      }
    }

    double[] sp = io.steerPid();
    double[] dp = io.drivePid();
    double[] ramps = io.rampRates();
    current.put("Steer/kP", sp[0]);
    current.put("Steer/kI", sp[1]);
    current.put("Steer/kD", sp[2]);
    current.put("Steer/IZone", sp[3]);
    current.put("Drive/kP", dp[0]);
    current.put("Drive/kI", dp[1]);
    current.put("Drive/kD", dp[2]);
    current.put("Drive/IZone", dp[3]);
    current.put("Steer/RampS", ramps[0]);
    current.put("Drive/RampS", ramps[1]);
    int[] filter = driveFilterInForce(config.driveVelocityPeriodMs, config.driveVelocityDepth, io.driveMotorKind());
    current.put("Drive/VelPeriodMs", (double) filter[0]);
    current.put("Drive/VelDepth", (double) filter[1]);
    current.put("Chassis/AngVelCoeff", config.angularVelocityCoefficient);
    current.put("EncoderSync/Enabled", config.encoderAutoSync ? 1.0 : 0.0);
    current.put("EncoderSync/DeadbandDeg", config.encoderAutoSyncDeadbandDeg);
    double[] hp = io.headingPid();
    if (hp != null) {
      current.put("Heading/kP", hp[0]);
      current.put("Heading/kI", hp[1]);
      current.put("Heading/kD", hp[2]);
      current.put("Heading/Enabled", io.headingCorrection() ? 1.0 : 0.0);
    }
    for (int m = 0; m < io.moduleCount(); m++) {
      double[] ff = io.driveFeedforward(m);
      String base = "FF/" + io.moduleName(m) + "/";
      current.put(base + "kS", ff[0]);
      current.put(base + "kV", ff[1]);
      current.put(base + "kA", ff[2]);
    }
    for (int m = 0; m < io.moduleCount(); m++) {
      double[] s = io.steerPid(m);
      double[] d = io.drivePid(m);
      for (int k = 0; k < PID_KEYS.length; k++) {
        current.put(podKey(io.moduleName(m), "Steer", PID_KEYS[k]), s[k]);
        current.put(podKey(io.moduleName(m), "Drive", PID_KEYS[k]), d[k]);
      }
    }

    for (Map.Entry<String, Double> e : current.entrySet()) {
      DoubleEntry entry = nt.getDoubleTopic(SlothTuneTopics.GAINS + e.getKey()).getEntry(e.getValue());
      entry.set(e.getValue());
      requested.put(e.getKey(), entry);
      DoublePublisher pub = nt.getDoubleTopic(SlothTuneTopics.GAINS_APPLIED + e.getKey()).publish();
      pub.set(e.getValue());
      applied.put(e.getKey(), pub);
    }
    applySeq = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).subscribe(0);
    applyBootId = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).subscribe(0);
    reasonSub = nt.getStringTopic(SlothTuneTopics.GAINS_REASON).subscribe("");
    appliedSeq = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLIED_SEQ).publish();
    status = nt.getStringTopic(SlothTuneTopics.GAINS_APPLY_STATUS).publish();
    lastSeq = applySeq.get();
    appliedSeq.set(lastSeq);
    status.set("Running the gains from the JSON files.");
    if (config.advantageScopeTuning) {
      for (Map.Entry<String, Double> e : current.entrySet()) {
        DoubleEntry entry = nt.getDoubleTopic(SlothTuneTopics.TUNING + e.getKey()).getEntry(e.getValue());
        entry.set(e.getValue());
        tuning.put(e.getKey(), entry);
        shown.put(e.getKey(), e.getValue());
      }
      tuningStatus = nt.getStringTopic(SlothTuneTopics.TUNING + "Status").publish();
      tuningStatus.set("Edit a value to try it live. Not saved: use Save in Sloth Tune to keep it.");
    } else {
      tuningStatus = null;
    }
  }

  /**
   * Every gain, if any changed since the last call (and on the first call), else null. Asked from
   * the robot loop, so AdvantageKit records it in that loop's cycle.
   */
  Map<String, Double> takeChanged() {
    if (!changed) {
      return null;
    }
    changed = false;
    return Map.copyOf(current);
  }

  /** Why the gains last changed, a sentence for the match log. */
  String reason() {
    return reason;
  }

  /** Current value of a gain the robot is running. */
  double get(String key) {
    Double v = current.get(key);
    return v == null ? Double.NaN : v;
  }

  /**
   * Applies a new set if the laptop has asked for one. Call every loop.
   *
   * @param blockedReason why changes can't be applied right now (the FMS is attached, a test is
   *     running), or null when they can; the same gate as AdvantageScope's edits
   */
  void poll(String blockedReason) {
    long seq = applySeq.get();
    if (seq == lastSeq) {
      return;
    }
    lastSeq = seq;
    if (applyBootId.get() != bootId) {
      // Decision 178: and the boxes go back to what is running, so a value from before the reboot can't
      // ride along with the next real change.
      sync();
      status.set("Ignored a gain change meant for an earlier run of the robot program.");
      appliedSeq.set(seq);
      return;
    }
    if (blockedReason != null) {
      sync(); // the laptop's boxes go back to what is really running
      status.set("REFUSED: not applied while " + blockedReason + ".");
      appliedSeq.set(seq);
      return;
    }

    Map<String, Double> wanted = new LinkedHashMap<>();
    for (Map.Entry<String, DoubleEntry> e : requested.entrySet()) {
      wanted.put(e.getKey(), e.getValue().get());
    }
    String why = reasonSub.get().trim();
    reason = why.isEmpty() ? "from the laptop, no reason given"
        : why.length() > 200 ? why.substring(0, 200) : why;
    String msg = apply(wanted);
    appliedSeq.set(seq);
    status.set(msg);
  }

  /**
   * Who is connected, each loop before {@link #pollTuning}: a connection not here last loop starts
   * {@link #RECONNECT_GRACE_S} in which AdvantageScope's values are snapped back rather than applied.
   *
   * @param ids one per connection, unique to it (its name, address and port)
   * @param nowS the robot's clock, seconds
   */
  void peers(Collection<String> ids, double nowS) {
    clockS = nowS;
    boolean fresh = false;
    for (String id : ids) {
      if (!peers.contains(id)) {
        fresh = true;
      }
    }
    peers.clear();
    peers.addAll(ids);
    if (fresh) {
      reconnectUntilS = nowS + RECONNECT_GRACE_S;
    }
  }

  /**
   * Applies AdvantageScope's edits, if the tuning bridge is on and anything was edited. Call every
   * loop.
   *
   * @param blockedReason why edits can't be applied right now, or null when they can
   */
  void pollTuning(String blockedReason) {
    if (tuning.isEmpty()) {
      return;
    }
    Map<String, Double> wanted = new LinkedHashMap<>(current);
    List<String> edited = new ArrayList<>();
    for (Map.Entry<String, DoubleEntry> e : tuning.entrySet()) {
      double v = e.getValue().get();
      if (Double.compare(v, shown.get(e.getKey())) != 0) {
        wanted.put(e.getKey(), v);
        edited.add(e.getKey());
      }
    }
    if (edited.isEmpty()) {
      return;
    }
    String msg;
    if (clockS < reconnectUntilS) {
      msg = "Not applied (" + String.join(", ", edited) + "): it arrived as a client connected, so it is an old"
          + " value sent again, not an edit. Edit it again to try it.";
      sync();
    } else if (blockedReason != null) {
      msg = "Not applied (" + String.join(", ", edited) + "): " + blockedReason + ".";
      sync();
    } else {
      reason = "edited in AdvantageScope: " + String.join(", ", edited);
      msg = apply(wanted);
    }
    tuningStatus.set(msg);
    status.set(msg);
  }

  /**
   * Applies every group with a changed value, refusing a whole group if any value in it is out of
   * bounds, then shows what is really running everywhere. Returns the sentence for a person.
   */
  private String apply(Map<String, Double> wanted) {
    // Which groups changed, and which are out of bounds.
    Map<String, List<String>> changedGroups = new LinkedHashMap<>();
    List<String> refused = new ArrayList<>();
    for (Map.Entry<String, Double> e : wanted.entrySet()) {
      double now = current.get(e.getKey());
      double want = e.getValue();
      if (Double.compare(now, want) == 0) {
        continue;
      }
      Spec spec = specByKey.get(e.getKey());
      if (!Double.isFinite(want) || want < spec.min() || want > spec.max()) {
        refused.add(String.format("%s=%s is outside [%s, %s]", e.getKey(), want, spec.min(), spec.max()));
        changedGroups.computeIfAbsent(spec.group(), g -> new ArrayList<>()).add("!");
        continue;
      }
      changedGroups.computeIfAbsent(spec.group(), g -> new ArrayList<>()).add(e.getKey());
    }

    List<String> done = new ArrayList<>();
    for (Map.Entry<String, List<String>> g : changedGroups.entrySet()) {
      if (g.getValue().contains("!")) {
        continue; // a group with any out-of-range value is refused whole
      }
      DrivetrainIO.ApplyResult r = applyGroup(g.getKey(), wanted);
      if (r.ok()) {
        if (onSpark(g.getKey())) {
          sent.add(g.getKey());
        }
        for (Spec s : specByKey.values()) {
          if (s.group().equals(g.getKey())) {
            current.put(s.key(), wanted.get(s.key()));
          }
        }
        // The shared gains go to every pod: each pod's own now reads the same.
        if (g.getKey().equals("steerPid") || g.getKey().equals("drivePid")) {
          String loop = g.getKey().equals("steerPid") ? "Steer" : "Drive";
          for (int m = 0; m < io.moduleCount(); m++) {
            for (String k : PID_KEYS) {
              current.put(podKey(io.moduleName(m), loop, k), wanted.get(loop + "/" + k));
            }
          }
        }
        done.add(r.message());
      } else {
        refused.add(r.message());
      }
    }

    sync();
    if (!done.isEmpty()) {
      changed = true;
    }
    String msg = done.isEmpty() ? "Nothing changed." : "Applied: " + String.join("; ", done) + ".";
    if (!refused.isEmpty()) {
      msg += " REFUSED: " + String.join("; ", refused) + ".";
    }
    return msg + " Not saved: Save in the tool to keep it.";
  }

  /** Puts what is really running back on every view: the laptop's, the echo, AdvantageScope's. */
  private void sync() {
    for (Map.Entry<String, Double> e : current.entrySet()) {
      if (Double.compare(requested.get(e.getKey()).get(), e.getValue()) != 0) {
        requested.get(e.getKey()).set(e.getValue());
      }
      applied.get(e.getKey()).set(e.getValue());
      DoubleEntry t = tuning.get(e.getKey());
      if (t != null) {
        if (Double.compare(t.get(), e.getValue()) != 0) {
          t.set(e.getValue());
        }
        shown.put(e.getKey(), e.getValue());
      }
    }
  }

  /** Groups that live in a SPARK, sent without being saved in it: a restart of that SPARK loses them. */
  private static boolean onSpark(String group) {
    return group.startsWith("steerPid") || group.startsWith("drivePid") || group.equals("ramp") || group.equals("velFilter");
  }

  /** Whether any gain a SPARK would lose has been sent since the code started (decision 617). */
  boolean onSparks() {
    return !sent.isEmpty();
  }

  /** Sends them all again, each pod's own: "" when every one was taken, else what wasn't. */
  String resend() {
    Set<String> groups = new LinkedHashSet<>();
    for (String g : sent) {
      if (g.startsWith("steerPid") || g.startsWith("drivePid")) {
        for (int m = 0; m < io.moduleCount(); m++) {
          groups.add(g.substring(0, 8) + ":" + m);
        }
      } else {
        groups.add(g);
      }
    }
    List<String> wrong = new ArrayList<>();
    for (String g : groups) {
      DrivetrainIO.ApplyResult r = applyGroup(g, current);
      if (!r.ok()) {
        wrong.add(r.message());
      }
    }
    return String.join("; ", wrong);
  }

  private DrivetrainIO.ApplyResult applyGroup(String group, Map<String, Double> w) {
    if (group.startsWith("ff:")) {
      int m = Integer.parseInt(group.substring(3));
      String base = "FF/" + io.moduleName(m) + "/";
      return io.applyDriveFeedforward(m, w.get(base + "kS"), w.get(base + "kV"), w.get(base + "kA"));
    }
    if (group.startsWith("steerPid:") || group.startsWith("drivePid:")) {
      int m = Integer.parseInt(group.substring(group.indexOf(':') + 1));
      String n = io.moduleName(m);
      boolean steer = group.startsWith("steer");
      String loop = steer ? "Steer" : "Drive";
      double kP = w.get(podKey(n, loop, "kP"));
      double kI = w.get(podKey(n, loop, "kI"));
      double kD = w.get(podKey(n, loop, "kD"));
      double iz = w.get(podKey(n, loop, "IZone"));
      return steer ? io.applySteerPid(m, kP, kI, kD, iz) : io.applyDrivePid(m, kP, kI, kD, iz);
    }
    return switch (group) {
      case "steerPid" -> io.applySteerPid(
          w.get("Steer/kP"), w.get("Steer/kI"), w.get("Steer/kD"), w.get("Steer/IZone"));
      case "drivePid" -> io.applyDrivePid(
          w.get("Drive/kP"), w.get("Drive/kI"), w.get("Drive/kD"), w.get("Drive/IZone"));
      case "ramp" -> io.applyRampRates(w.get("Steer/RampS"), w.get("Drive/RampS"));
      case "velFilter" -> {
        int period = (int) Math.round(w.get("Drive/VelPeriodMs"));
        int depth = (int) Math.round(w.get("Drive/VelDepth"));
        if (period < 8 || depth < 1) {
          yield DrivetrainIO.ApplyResult.failed(
              "Drive velocity filter needs period >= 8 ms and depth >= 1; the controller's own"
                  + " default cannot be restored live, only by restarting");
        }
        yield io.applyDriveVelocityFilter(period, depth);
      }
      case "angVel" -> {
        double c = w.get("Chassis/AngVelCoeff");
        yield io.applyAngularVelocityCompensation(c != 0, c != 0, c);
      }
      case "encSync" -> io.applyEncoderAutoSync(
          w.get("EncoderSync/Enabled") != 0, w.get("EncoderSync/DeadbandDeg"));
      case "headingPid" -> io.applyHeadingPid(w.get("Heading/kP"), w.get("Heading/kI"), w.get("Heading/kD"));
      case "headingOn" -> io.applyHeadingCorrection(w.get("Heading/Enabled") != 0, io.headingCorrectionDeadband());
      default -> DrivetrainIO.ApplyResult.failed("unknown group " + group);
    };
  }
}
