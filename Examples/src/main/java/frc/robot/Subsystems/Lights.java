package frc.robot.Subsystems;

import static edu.wpi.first.units.Units.Percent;
import static edu.wpi.first.units.Units.Second;

import edu.wpi.first.wpilibj.AddressableLED;
import edu.wpi.first.wpilibj.AddressableLEDBuffer;
import edu.wpi.first.wpilibj.DriverStation;
import edu.wpi.first.wpilibj.LEDPattern;
import edu.wpi.first.wpilibj.PowerDistribution;
import edu.wpi.first.wpilibj.motorcontrol.Spark;
import edu.wpi.first.wpilibj.util.Color;
import edu.wpi.first.wpilibj2.command.SubsystemBase;
import frc.lib.slothtune.SlothTune;

/**
 * The robot's lights, written for this example (no past season had them): a REV Blinkin LED Driver
 * on PWM 9 and a 60-LED addressable strip on PWM 0, both showing the alliance color while enabled
 * and a moving pattern while disabled, and a 12 V under-glow strip on the REV PDH's switchable
 * channel (PDH on CAN 1, REV's default), switched on once at startup. Registered with Sloth Tune,
 * the Live tab draws what each is asked to show and can try a pattern on it for a few seconds.
 */
public class Lights extends SubsystemBase {

  /** REV's Blinkin pattern table (docs.revrobotics.com, Blinkin LED Pattern Tables): SPARK values. */
  private static final double BLINKIN_PARTY_WAVES = -0.43;  // 29: Color Waves, Party Palette
  private static final double BLINKIN_RED = 0.61;           // 81: Red
  private static final double BLINKIN_BLUE = 0.87;          // 94: Blue
  private static final double BLINKIN_GOLD = 0.67;          // 84: Gold

  private static final int STRIP_LENGTH = 60;

  // REV: create the Blinkin as a SPARK on its PWM port.
  private final Spark blinkin = new Spark(9);
  private final AddressableLED strip = new AddressableLED(0);
  private final AddressableLEDBuffer buffer = new AddressableLEDBuffer(STRIP_LENGTH);
  private final LEDPattern disabled = LEDPattern.rainbow(255, 128).scrollAtRelativeSpeed(Percent.per(Second).of(25));

  // The PDH's switchable channel takes about ten changes a second at most: set it once, not every loop.
  private final PowerDistribution pdh = new PowerDistribution(1, PowerDistribution.ModuleType.kRev);

  public Lights() {
    strip.setLength(STRIP_LENGTH);
    strip.setData(buffer);
    strip.start();
    pdh.setSwitchableChannel(true);
  }

  @Override
  public void periodic() {
    var alliance = DriverStation.getAlliance();
    boolean red = alliance.isPresent() && alliance.get() == DriverStation.Alliance.Red;
    boolean blue = alliance.isPresent() && alliance.get() == DriverStation.Alliance.Blue;
    if (DriverStation.isDisabled()) {
      blinkin.set(BLINKIN_PARTY_WAVES);
      disabled.applyTo(buffer);
    } else {
      blinkin.set(red ? BLINKIN_RED : blue ? BLINKIN_BLUE : BLINKIN_GOLD);
      LEDPattern.solid(red ? Color.kRed : blue ? Color.kBlue : Color.kGold).atBrightness(Percent.of(50)).applyTo(buffer);
    }
    strip.setData(buffer);
  }

  /** Shows both on the Live tab, which can try a pattern on each. */
  public void tuneWith(SlothTune tune) {
    tune.led("Blinkin", blinkin);
    tune.led("Strip", strip, buffer);
    tune.led("Under-glow", pdh);
  }
}
