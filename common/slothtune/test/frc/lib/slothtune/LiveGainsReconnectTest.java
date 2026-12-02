package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.networktables.DoubleEntry;
import edu.wpi.first.networktables.DoublePublisher;
import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.NetworkTableInstance;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * Decision 178: a gain tried live and never saved must not come back by itself after the robot program
 * restarts. NetworkTables clients send their last values again when they reconnect: the laptop's into
 * the Gains boxes, AdvantageScope's into /Tuning.
 */
class LiveGainsReconnectTest {
  private static final long BOOT = 4242;
  private NetworkTableInstance nt;
  private FakeDrivetrain io;
  private LiveGains gains;

  @BeforeEach
  void setUp() {
    nt = NetworkTableInstance.create();
    io = new FakeDrivetrain();
    gains = new LiveGains(nt, io, SlothTuneConfig.parse("{\"advantageScopeTuning\": true}"), BOOT);
  }

  @AfterEach
  void tearDown() {
    nt.close();
  }

  private DoubleEntry tuning(String key) {
    return nt.getDoubleTopic(SlothTuneTopics.TUNING + key).getEntry(Double.NaN);
  }

  private String status() {
    return nt.getStringTopic(SlothTuneTopics.GAINS_APPLY_STATUS).subscribe("").get();
  }

  @Test
  void anAdvantageScopeValueArrivingAsItConnectsIsSnappedBack() {
    double running = io.steerPid[0];
    gains.peers(List.of("AdvantageScope@10.17.45.5:50000"), 10.0);
    tuning("Steer/kP").set(running * 3);           // its value from before the reboot, sent again
    gains.pollTuning(null);
    assertEquals(running, io.steerPid[0], 1e-12, "never reached the motors");
    assertEquals(running, tuning("Steer/kP").get(), 1e-12, "AdvantageScope shows what is running");
    assertTrue(status().contains("sent again"), status());
  }

  @Test
  void anEditOnceConnectedApplies() {
    double running = io.steerPid[0];
    gains.peers(List.of("AdvantageScope@10.17.45.5:50000"), 10.0);
    gains.peers(List.of("AdvantageScope@10.17.45.5:50000"), 10.0 + LiveGains.RECONNECT_GRACE_S + 0.1);
    tuning("Steer/kP").set(running * 2);
    gains.pollTuning(null);
    assertEquals(running * 2, io.steerPid[0], 1e-12);
  }

  @Test
  void reconnectingStartsTheGraceAgain() {
    double running = io.steerPid[0];
    gains.peers(List.of("AdvantageScope@10.17.45.5:50000"), 10.0);
    gains.peers(List.of(), 20.0);                                    // the Wi-Fi drops
    gains.peers(List.of("AdvantageScope@10.17.45.5:50123"), 21.0);   // and it comes back
    tuning("Steer/kP").set(running * 3);
    gains.pollTuning(null);
    assertEquals(running, io.steerPid[0], 1e-12);
  }

  @Test
  void aLaptopValueFromBeforeTheRebootNeverRidesAlongWithTheNextChange() {
    double steer = io.steerPid[0];
    double drive = io.drivePid[0];
    DoublePublisher driveKp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Drive/kP").publish();
    DoublePublisher steerKp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    IntegerPublisher seq = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    // The laptop reconnects after the reboot and sends its last values again: an unsaved Drive kP, the
    // apply that carried it, and the old robot program's boot id.
    driveKp.set(drive * 5);
    boot.set(BOOT - 1);
    seq.set(100);
    gains.poll(null);
    assertEquals(drive, io.drivePid[0], 1e-12, "ignored: it was for the earlier program");
    // Then a real change of Steer kP only.
    steerKp.set(steer * 2);
    boot.set(BOOT);
    seq.set(101);
    gains.poll(null);
    assertEquals(steer * 2, io.steerPid[0], 1e-12, "the change asked for");
    assertEquals(drive, io.drivePid[0], 1e-12, "and the old Drive kP did not come with it");
  }
}
