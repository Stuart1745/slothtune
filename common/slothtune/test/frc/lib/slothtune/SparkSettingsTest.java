package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

/** A SPARK's settings as published: what it reported at startup, and what was changed live since. */
class SparkSettingsTest {

  @Test
  void startupSettingsThenTheLiveOnes() {
    Map<String, String> m = new LinkedHashMap<>();
    m.put("idle", "brake");
    m.put("kP", "0.01");
    Set<String> live = new LinkedHashSet<>();
    assertEquals("idle=brake;kP=0.01", SparkChannel.join(m, live));
    m.put("kP", "0.02");
    live.add("kP");
    assertEquals("idle=brake;kP=0.02;live=kP", SparkChannel.join(m, live));
  }

  /** Decision 556: a zero that came with an error is not said to be the SPARK's setting. */
  @Test
  void aReadThatEndedInAnErrorIsListed() {
    boolean[] error = {false};
    SparkChannel.Asked out = new SparkChannel.Asked(() -> error[0]);
    SparkChannel.putNum(out, "kI", () -> 0, false);
    error[0] = true;
    SparkChannel.putNum(out, "kP", () -> 0, false);
    SparkChannel.putNum(out, "rampS", () -> 0, true);
    error[0] = false;
    SparkChannel.put(out, "idle", () -> "brake");
    assertEquals(java.util.List.of("kP", "rampS"), out.unsure);
    assertEquals("{kI=0, kP=0, idle=brake}", out.toString());
    SparkChannel.Asked quiet = new SparkChannel.Asked(() -> {
      throw new IllegalStateException("closed");
    });
    SparkChannel.putNum(quiet, "kP", () -> 0.5, false);
    assertEquals(java.util.List.of(), quiet.unsure);
  }

  @Test
  void theClearFaultsFrameIsWpilibsOwn() {
    // HAL_ClearREVPDHStickyFaults: PDH_CLEAR_FAULTS_FRAME_ID 0x8051b80, API from bits 6-15.
    assertEquals(110, AkLogging.PDH_CLEAR_FAULTS_API);
    assertEquals(5, AkLogging.REV_MANUFACTURER);
    assertEquals(8, AkLogging.POWER_DISTRIBUTION);
  }
}
