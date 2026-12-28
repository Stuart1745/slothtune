package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.hal.HAL;
import edu.wpi.first.networktables.NetworkTableInstance;
import java.io.OutputStream;
import java.io.PrintStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.StringJoiner;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * Decision 588: no single wrong value in slothtune.json may stop the robot code. Every setting the
 * library reads, and every one in this robot's own file, is given ten wrong values, one at a time.
 */
class SettingSlipsTest {
  static final Object[] SLIPS = {null, "x", true, -1.0, 0.0, 99.0, 1e12, 0.5, List.of(), Map.of()};

  static String json(Object o) {
    if (o instanceof Map<?, ?> m) {
      StringJoiner j = new StringJoiner(",", "{", "}");
      m.forEach((k, v) -> j.add("\"" + k + "\":" + json(v)));
      return j.toString();
    }
    if (o instanceof List<?> l) {
      StringJoiner j = new StringJoiner(",", "[", "]");
      l.forEach(v -> j.add(json(v)));
      return j.toString();
    }
    return o instanceof String s ? "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", " ") + "\""
        : String.valueOf(o);
  }

  record Slip(String at, String text) {}

  @SuppressWarnings("unchecked")
  static void slips(Object root, Object o, String at, List<Slip> out) {
    if (o instanceof Map) {
      Map<String, Object> m = (Map<String, Object>) o;
      for (String k : List.copyOf(m.keySet())) {
        if (k.startsWith("_")) {
          continue;
        }
        Object was = m.get(k);
        for (Object v : SLIPS) {
          m.put(k, v);
          out.add(new Slip(at + "/" + k + "=" + json(v), json(root)));
        }
        m.put(k, was);
        slips(root, was, at + "/" + k, out);
      }
    } else if (o instanceof List) {
      List<Object> l = (List<Object>) o;
      for (int i = 0; i < l.size(); i++) {
        Object was = l.get(i);
        for (Object v : SLIPS) {
          l.set(i, v);
          out.add(new Slip(at + "/" + i + "=" + json(v), json(root)));
        }
        l.set(i, was);
        slips(root, was, at + "/" + i, out);
      }
    }
  }

  static final String ALL = "{\"steerFeedback\":\"motor\",\"currentSensors\":{\"a\":{\"mode\":\"rise\",\"thresholdA\":5,\"holdS\":0.1,\"ignoreS\":0.2,\"baseline\":[[0,1],[1,2]]}},"
      + "\"holds\":{\"a\":{\"currentA\":10,\"duty\":0.1}},\"canandgyro\":{\"apply\":true,\"yawFramePeriodMs\":10,\"statusFramePeriodMs\":100},"
      + "\"encoderAutoSync\":{\"enabled\":true,\"deadbandDeg\":1},\"driveVelocityFilter\":{\"periodMs\":8,\"depth\":2},"
      + "\"driveFeedforward\":{\"frontleft\":{\"kS\":0.1,\"kV\":2,\"kA\":0.1}},\"podGains\":{\"frontleft\":{\"steer\":{\"p\":0.01,\"i\":0,\"d\":0,\"iz\":0},\"drive\":{\"p\":0.01}}},"
      + "\"systems\":{\"Arm\":{\"min\":0,\"max\":1,\"maxVelocity\":1,\"maxAccel\":1,\"gains\":{\"p\":1},\"model\":{\"kS\":1,\"measured\":\"x\"},"
      + "\"gravity\":{\"from\":0,\"to\":1,\"with\":\"B\",\"with_from\":0,\"with_to\":1,\"volts\":[[1,2],[1,2]]},\"keepout\":{\"with\":\"B\",\"from\":0,\"to\":1,\"min\":[0,0],\"max\":[1,1]}},\"B\":{\"min\":0,\"max\":1}},"
      + "\"angularVelocityCompensation\":{\"teleop\":true,\"auto\":true,\"coefficient\":0.1},\"chassisDiscretization\":{\"teleop\":true,\"auto\":true,\"dtSeconds\":0.02},"
      + "\"headingCorrection\":{\"enabled\":true,\"deadband\":0.01},\"operator\":{\"driverPort\":0,\"deadmanPort\":1,\"deadmanButton\":6,\"overrideAxes\":[0,1,4],\"overrideThreshold\":0.2},"
      + "\"motors\":{\"guard\":true,\"enforcePolicy\":true,\"drive\":\"NEO 2.0\"},\"advantageScopeTuning\":false,\"canHeard\":false,"
      + "\"brownoutGuard\":{\"enabled\":true,\"floorV\":7,\"startV\":8,\"hysteresisV\":0.3,\"restoreS\":1,\"driveMinA\":20,\"mechanismMinA\":10,\"order\":[\"mechanisms\",\"drive\"],\"never\":[\"a\"]},"
      + "\"batteries\":[\"A\",\"B\"],\"batteryGrades\":{\"A\":\"good\"},\"cameras\":{\"c\":{\"x\":0,\"y\":0,\"z\":1,\"roll\":0,\"pitch\":0,\"yaw\":0}},"
      + "\"vision\":{\"cameras\":[\"c\"],\"feedPoseEstimator\":true,\"field\":\"welded\"},"
      + "\"testLimits\":{\"defaultSpeedCapMps\":1,\"maxSpeedCapMps\":3,\"blocksSpeedCapMps\":2,\"minStartVoltsField\":11,\"minStartVoltsBlocks\":11,\"impactMps2\":12,\"blocksYawRateDps\":20,\"liftMinMpsPerAmpS\":1,\"carryAmps\":6}}";

  /** Reads the text and starts the library on it, over WPILib's own Driver Station code. */
  private static void start(String text) {
    SlothTuneConfig c = SlothTuneConfig.parse(text);
    RobotSignals signals = new RobotSignals.Wpilib(c.driverPort, c.overrideAxes, c.deadmanPort, c.deadmanButton);
    signals.driverStickMax();
    signals.controllerDeadman();
    // WPILib divides the speeds by it: 0 gives "not a number", and that goes to the motors.
    assertTrue(c.chassisDiscretizationDtS > 0, "a time step of " + c.chassisDiscretizationDtS);
    try (NetworkTableInstance nt = NetworkTableInstance.create()) {
      SlothTune tune = new SlothTune(new FakeDrivetrain(), nt, signals, () -> 100.0, "test robot", c, true,
          new SlothTuneHarnessTest.Ownership(), true);
      tune.system("Arm", TunableSystem.Kind.PIVOT);
      tune.system("B", TunableSystem.Kind.PIVOT);
      tune.periodic();
      tune.periodic();
    }
  }

  @Test
  void noSingleWrongSettingStopsTheRobotCode() throws Exception {
    assertTrue(HAL.initialize(500, 0));
    List<String> stopped = new ArrayList<>();
    int tried = 0;
    PrintStream out = System.out;
    Path own = Path.of("src/main/deploy/swerve/slothtune.json");   // the 2027 test build has no robot files
    for (String text : Files.exists(own) ? List.of(ALL, Files.readString(own)) : List.of(ALL)) {
      Object root = MiniJson.parse(text);
      List<Slip> slips = new ArrayList<>();
      slips(root, root, "", slips);
      System.setOut(new PrintStream(OutputStream.nullOutputStream()));
      try {
        for (Slip s : slips) {
          tried++;
          try {
            start(s.text());
          } catch (Throwable e) {
            stopped.add(s.at() + ": " + e);
          }
        }
      } finally {
        System.setOut(out);
      }
    }
    assertTrue(tried > 1000, "only " + tried + " tried");
    assertEquals(List.of(), stopped);
  }

  @Test
  void aRefusedValueIsSaidAndTheRestStillCounts() {
    SlothTuneConfig c = SlothTuneConfig.parse("{\"operator\": {\"driverPort\": 6, \"deadmanPort\": -1, \"deadmanButton\": 40},"
        + " \"chassisDiscretization\": {\"teleop\": true, \"dtSeconds\": 0},"
        + " \"podGains\": {\"frontleft\": {\"steer\": {\"p\": -0.01, \"d\": 0.5}}}, \"testLimits\": {\"maxSpeedCapMps\": 3}}");
    assertEquals(0, c.driverPort);
    assertEquals(1, c.deadmanPort);
    assertEquals(6, c.deadmanButton);
    assertEquals(0.02, c.chassisDiscretizationDtS, 1e-12);
    double[] steer = c.podGains.get("frontleft").get("steer");
    assertTrue(Double.isNaN(steer[0]), "a negative gain keeps the shared one");
    assertEquals(0.5, steer[2], 1e-12);
    assertEquals(3, c.maxSpeedCapMps, 1e-12);
    assertEquals(5, c.warnings.size(), c.warnings.toString());
    assertTrue(c.warnings.contains("operator.driverPort must be 0 to 5; got 6. Using 0."), c.warnings.toString());
  }

  @Test
  void aHiddenMarkAtTheStartDoesNotDropEverySetting(@TempDir Path dir) throws Exception {
    Path file = dir.resolve("slothtune.json");
    Files.writeString(file, "\uFEFF{\"canHeard\": true}");
    SlothTuneConfig c = SlothTuneConfig.load(file);
    assertTrue(c.canHeard);
    assertFalse(c.warnings.stream().anyMatch(w -> w.contains("Could not read")), c.warnings.toString());
  }
}
