package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.wpilibj.AddressableLEDBuffer;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** LED devices on the dashboard: what the code asks for, a try from the laptop, and the hand-back. */
class LedBoardTest {
  private static final long BOOT = 42;
  private NetworkTableInstance nt;
  private LedBoard board;
  private long seq;

  @BeforeEach
  void setUp() {
    nt = NetworkTableInstance.create();
    board = new LedBoard(nt, BOOT);
  }

  @AfterEach
  void tearDown() {
    nt.close();
  }

  private String strings(String topic, int i) {
    return nt.getStringArrayTopic(topic).subscribe(new String[0]).get()[i];
  }

  private String tryIt(String name, String pattern, double seconds, long boot, double now, boolean fms) {
    nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_BOOT_ID).publish().set(boot);
    nt.getStringTopic(SlothTuneTopics.LEDS_TRY_NAME).publish().set(name);
    nt.getStringTopic(SlothTuneTopics.LEDS_TRY_PATTERN).publish().set(pattern);
    nt.getDoubleTopic(SlothTuneTopics.LEDS_TRY_SECONDS).publish().set(seconds);
    nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_SEQ).publish().set(++seq);
    board.periodic(now, true, fms, false);
    assertEquals(seq, nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_ACK_SEQ).subscribe(0).get());
    return nt.getStringTopic(SlothTuneTopics.LEDS_TRY_ACK_MESSAGE).subscribe("").get();
  }

  @Test
  void aBlinkinShowsWhatTheCodeSetsAndATryHandsBack() {
    double[] out = {0.57};
    List<Double> sent = new ArrayList<>();
    board.add("Underglow", new LedDevice.Blinkin(() -> out[0], v -> { out[0] = v; sent.add(v); }, "PWM 9"));
    board.periodic(0, true, false, false);
    assertEquals("Underglow", strings(SlothTuneTopics.LEDS_NAMES, 0));
    assertEquals("BLINKIN", strings(SlothTuneTopics.LEDS_KINDS, 0));
    assertEquals("PWM 9", strings(SlothTuneTopics.LEDS_INFO, 0));
    assertEquals("0.57", strings(SlothTuneTopics.LEDS_CODE, 0));

    assertTrue(tryIt("Underglow", "-0.99", 3, 7, 0.2, false).startsWith("Ignored"), "another boot's");
    assertTrue(sent.isEmpty());
    assertTrue(tryIt("Underglow", "-0.99", 3, BOOT, 0.4, false).contains("for 3 s"));
    assertEquals(-0.99, out[0]);
    assertEquals("-0.99", strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertEquals("0.57", strings(SlothTuneTopics.LEDS_CODE, 0), "the code still asks for its own");

    out[0] = 0.61;   // the team's code sets another pattern during the try
    board.periodic(1.0, true, false, false);
    assertEquals(-0.99, out[0], "the try wins its loop");
    board.periodic(3.5, true, false, false);
    assertEquals(0.61, out[0], "handed back to what the code asked for last");
    assertEquals("0.61", strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertArrayEquals(new double[] {0}, nt.getDoubleArrayTopic(SlothTuneTopics.LEDS_TRY_LEFT).subscribe(new double[0]).get());
  }

  @Test
  void aTryIsRefusedInAMatchOrWhenItIsntAPattern() {
    double[] out = {0.57};
    board.add("Underglow", new LedDevice.Blinkin(() -> out[0], v -> out[0] = v, "PWM 9"));
    assertTrue(tryIt("Underglow", "0.57", 3, BOOT, 0, true).contains("FMS"));
    assertTrue(tryIt("Underglow", "0.56", 3, BOOT, 0.1, false).contains("100 values"));
    assertTrue(tryIt("Underglow", "1.01", 3, BOOT, 0.2, false).contains("100 values"));
    assertTrue(tryIt("Nope", "0.57", 3, BOOT, 0.3, false).contains("no LED device called Nope"));
    assertEquals(0.57, out[0]);
  }

  @Test
  void aBlinkinTryWhileDisabledSaysTheRoboRioKeepsPwmOff() {
    double[] out = {0.57};
    board.add("Underglow", new LedDevice.Blinkin(() -> out[0], v -> out[0] = v, "PWM 9"));
    nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_BOOT_ID).publish().set(BOOT);
    nt.getStringTopic(SlothTuneTopics.LEDS_TRY_NAME).publish().set("Underglow");
    nt.getStringTopic(SlothTuneTopics.LEDS_TRY_PATTERN).publish().set("0.77");
    nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_SEQ).publish().set(1);
    board.periodic(0, false, false, false);
    assertTrue(nt.getStringTopic(SlothTuneTopics.LEDS_TRY_ACK_MESSAGE).subscribe("").get().contains("PWM outputs off"));
  }

  @Test
  void blinkinValuesAreTheTablesHundredValues() {
    assertEquals(-0.99, LedDevice.Blinkin.parse("-0.99"));
    assertEquals(0.99, LedDevice.Blinkin.parse(" 0.99 "));
    assertEquals(0.01, LedDevice.Blinkin.parse("0.01"));
    assertTrue(Double.isNaN(LedDevice.Blinkin.parse("0.00")));
    assertTrue(Double.isNaN(LedDevice.Blinkin.parse("0.575")));
    assertTrue(Double.isNaN(LedDevice.Blinkin.parse("pink")));
    assertNull(new LedDevice.Blinkin(() -> 0, v -> { }, "").refuse("0.57"));
    assertNotNull(new LedDevice.Blinkin(() -> 0, v -> { }, "").refuse("0.58"));
  }

  @Test
  void aStripShowsItsBufferAndATryDrawsItsOwn() {
    AddressableLEDBuffer team = new AddressableLEDBuffer(4);
    for (int i = 0; i < 4; i++) {
      team.setRGB(i, 0, 0, 255);
    }
    List<AddressableLEDBuffer> sent = new ArrayList<>();
    LedDevice.Strip strip = new LedDevice.Strip(team, sent::add);
    board.add("Bumpers", strip);
    board.periodic(0, false, false, false);
    assertEquals("STRIP", strings(SlothTuneTopics.LEDS_KINDS, 0));
    assertEquals("4 LEDs", strings(SlothTuneTopics.LEDS_INFO, 0));
    assertEquals("0000ff".repeat(4), strings(SlothTuneTopics.LEDS_CODE, 0));

    assertTrue(tryIt("Bumpers", "#FF8000", 2, BOOT, 0.2, false).contains("Bumpers shows #FF8000"));
    assertEquals("ff8000".repeat(4), strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertEquals("0000ff".repeat(4), strings(SlothTuneTopics.LEDS_CODE, 0));
    assertTrue(tryIt("Bumpers", "walk", 2, BOOT, 0.4, false).contains("walk"));
    board.periodic(0.75, false, false, false);   // 0.35 s into the walk: LED 3
    assertEquals("800000" + "000000" + "000000" + "808080", strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertTrue(tryIt("Bumpers", "", 0, BOOT, 0.9, false).contains("back with the team's code"));
    assertSame(team, sent.get(sent.size() - 1), "the team's buffer is sent again");
    assertEquals("0000ff".repeat(4), strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertNotNull(strip.refuse("purple"));
    assertNull(strip.refuse("Rainbow"));
  }

  @Test
  void aPdhSwitchReportsBackAndATrySetsItOnceEachWay() {
    boolean[] on = {false};
    List<Boolean> sent = new ArrayList<>();
    board.add("Underglow", new LedDevice.Switch(() -> on[0], v -> { on[0] = v; sent.add(v); }, "CAN 1"));
    board.periodic(0, false, false, false);
    assertEquals("PDH", strings(SlothTuneTopics.LEDS_KINDS, 0));
    assertEquals("CAN 1", strings(SlothTuneTopics.LEDS_INFO, 0));
    assertEquals("off", strings(SlothTuneTopics.LEDS_CODE, 0));
    assertEquals("ok|off", strings(SlothTuneTopics.LEDS_REPORTED, 0));

    assertTrue(tryIt("Underglow", "on", 2, BOOT, 0.2, false).contains("Underglow shows on"));
    for (int i = 1; i <= 10; i++) {
      board.periodic(0.2 + 0.02 * i, false, false, false);
    }
    assertEquals(List.of(true), sent, "the switch is set once, not every loop (about 10 changes a second at most)");
    board.periodic(0.6, false, false, false);
    assertEquals("on", strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertEquals("off", strings(SlothTuneTopics.LEDS_CODE, 0));
    assertEquals("ok|on", strings(SlothTuneTopics.LEDS_REPORTED, 0));
    board.periodic(2.3, false, false, false);   // the try is over
    assertEquals(List.of(true, false), sent);
    board.periodic(2.5, false, false, false);
    assertEquals("off", strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertNotNull(tryIt("Underglow", "blink", 2, BOOT, 3, false));
    assertEquals(List.of(true, false), sent, "a try it can't show changes nothing");
  }

  @Test
  void aSwitchTheSimulatorCantReadNeverClaimsOnOrOff() {
    // WPILib's simulator ignores the switch and always reads it off, whatever the code set.
    List<Boolean> sent = new ArrayList<>();
    board.add("Underglow", new LedDevice.Switch(() -> false, sent::add, "CAN 1", false));
    board.periodic(0, false, false, false);
    assertEquals(LedDevice.Switch.NOT_READ, strings(SlothTuneTopics.LEDS_CODE, 0));
    assertEquals(LedDevice.Switch.NOT_READ, strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertTrue(strings(SlothTuneTopics.LEDS_REPORTED, 0).startsWith("ok|not read"));

    assertTrue(tryIt("Underglow", "on", 2, BOOT, 0.2, false).contains("Underglow shows on"));
    board.periodic(0.4, false, false, false);
    assertEquals("on", strings(SlothTuneTopics.LEDS_SHOWN, 0), "what the try sent");
    board.periodic(2.3, false, false, false);   // the try is over
    board.periodic(2.5, false, false, false);
    assertEquals(List.of(true), sent, "its own state isn't known, so the hand-back sets nothing");
    assertEquals(LedDevice.Switch.NOT_READ, strings(SlothTuneTopics.LEDS_SHOWN, 0));
  }

  @Test
  void aLimelightTryRestoresTheTeamsModeAndItsHeartbeatSaysIfItAnswers() {
    double[] mode = {1};
    double[] beat = {Double.NaN};
    double[] now = {0};
    List<Double> sent = new ArrayList<>();
    LedDevice.Limelight ll = new LedDevice.Limelight(() -> mode[0], v -> { mode[0] = v; sent.add(v); },
        () -> beat[0], () -> now[0], "limelight");
    board.add("Camera", ll);
    board.periodic(0, true, false, false);
    assertEquals("LIMELIGHT", strings(SlothTuneTopics.LEDS_KINDS, 0));
    assertEquals("off", strings(SlothTuneTopics.LEDS_CODE, 0));
    assertTrue(strings(SlothTuneTopics.LEDS_REPORTED, 0).startsWith("bad|no answer"));
    beat[0] = 10;
    now[0] = 0.5;
    assertEquals("ok|camera answering", ll.reported());
    now[0] = 2;
    assertTrue(ll.reported().startsWith("bad|"), "a heartbeat that stops is no answer");

    assertTrue(tryIt("Camera", "blink", 2, BOOT, 0.2, false).contains("Camera shows blink"));
    assertEquals(2.0, mode[0]);
    board.periodic(0.6, true, false, false);
    assertEquals("blink", strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertEquals("off", strings(SlothTuneTopics.LEDS_CODE, 0));
    assertTrue(tryIt("Camera", "", 0, BOOT, 0.8, false).contains("back with the team's code"));
    assertEquals(1.0, mode[0], "the team's mode is put back");
    assertNotNull(ll.refuse("strobe"));
    assertNull(ll.refuse("Pipeline"));
  }

  @Test
  void aReportingKindSaysItsOwnStateAndTriesThroughItsInnerDevice() {
    AddressableLEDBuffer team = new AddressableLEDBuffer(2);
    List<AddressableLEDBuffer> sent = new ArrayList<>();
    boolean[] connected = {false};
    board.add("Lights", LedDevice.reporting(new LedDevice.Strip(team, sent::add), "CONNECTORX", "USB 1, zone main",
        () -> connected[0] ? "ok|connected" : "bad|not connected"));
    board.periodic(0, false, false, false);
    assertEquals("CONNECTORX", strings(SlothTuneTopics.LEDS_KINDS, 0));
    assertEquals("USB 1, zone main", strings(SlothTuneTopics.LEDS_INFO, 0));
    assertEquals("bad|not connected", strings(SlothTuneTopics.LEDS_REPORTED, 0));
    connected[0] = true;
    assertTrue(tryIt("Lights", "#00ff00", 2, BOOT, 0.2, false).contains("Lights shows #00ff00"));
    assertEquals("00ff00".repeat(2), strings(SlothTuneTopics.LEDS_SHOWN, 0));
    assertEquals("ok|connected", strings(SlothTuneTopics.LEDS_REPORTED, 0));
    LedDevice broken = LedDevice.reporting(new LedDevice.Strip(team, sent::add), "CONNECTORX", "x",
        () -> { throw new IllegalStateException("no board"); });
    assertTrue(broken.reported().startsWith("bad|"));
  }

  @Test
  void aBlinkinOrStripReportsNothingBack() {
    assertEquals("", new LedDevice.Blinkin(() -> 0.57, v -> { }, "PWM 9").reported());
    assertEquals("", new LedDevice.Strip(new AddressableLEDBuffer(1), b -> { }).reported());
  }

  @Test
  void aLongStripIsSampledEvenly() {
    AddressableLEDBuffer b = new AddressableLEDBuffer(300);
    b.setRGB(0, 255, 0, 0);
    b.setRGB(299, 0, 255, 0);
    String hex = LedDevice.Strip.hex(b);
    assertEquals(6 * LedDevice.Strip.MAX_SHOWN, hex.length());
    assertTrue(hex.startsWith("ff0000"));
  }
}
