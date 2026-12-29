package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.revrobotics.spark.ClosedLoopSlot;
import com.revrobotics.spark.SparkBase.ControlType;
import com.revrobotics.spark.SparkClosedLoopController.ArbFFUnits;
import com.revrobotics.spark.SparkLowLevel.MotorType;
import com.revrobotics.spark.SparkMax;
import edu.wpi.first.hal.HAL;
import org.junit.jupiter.api.Test;

/** Decision 520: the closed-loop mode a mechanism's code runs its SPARK in. */
class SystemControlTest {
  @Test
  void aModeTheCodeDeclaresIsTheOneReported() {
    assertTrue(HAL.initialize(500, 0));
    try (SparkMax spark = new SparkMax(57, MotorType.kBrushless)) {
      TunableSystem s = new TunableSystem("Elbow", TunableSystem.Kind.PIVOT);
      s.spark = spark;
      spark.getClosedLoopController().setSetpoint(1, ControlType.kPosition, ClosedLoopSlot.kSlot0, 0.4, ArbFFUnits.kVoltage);
      // Whatever REVLib remembers of that call (2026.0.5: nothing), what the code declares wins.
      s.control(ControlType.kPosition).noteControl();
      assertEquals("Position", s.control);
      assertEquals(ControlType.kPosition, s.controlType());
    }
  }

  @Test
  void itSaysWhatItsSparkWasTold() {
    assertTrue(HAL.initialize(500, 0));
    TunableSystem none = new TunableSystem("Bare", TunableSystem.Kind.PIVOT);
    assertTrue(Double.isNaN(none.told()), "no SPARK to ask");
    try (SparkMax spark = new SparkMax(59, MotorType.kBrushless)) {
      TunableSystem s = new TunableSystem("Arm", TunableSystem.Kind.PIVOT);
      s.spark = spark;
      s.control(ControlType.kPosition);
      assertTrue(Double.isFinite(s.told()), "a number the tool can check against the goals");
      assertTrue(Double.isNaN(s.sparkSpeed()), "the guard watches no such SPARK");
      new SparkChannel(spark, true);
      assertTrue(Double.isFinite(s.sparkSpeed()), "its speed, in the units its kV is volts for");
      s.control(ControlType.kMAXMotionPositionControl);
      assertTrue(Double.isFinite(s.told()));
    }
  }

  @Test
  void withNothingDeclaredItIsWhatRevLibRemembers() {
    assertTrue(HAL.initialize(500, 0));
    try (SparkMax spark = new SparkMax(58, MotorType.kBrushless)) {
      TunableSystem s = new TunableSystem("Wheel", TunableSystem.Kind.FLYWHEEL);
      s.spark = spark;
      spark.getClosedLoopController().setSetpoint(100, ControlType.kVelocity);
      s.noteControl();
      assertEquals("Velocity", s.control);
      spark.setVoltage(2);   // as the measuring run drives it
      s.noteControl();
      assertEquals("Velocity", s.control, "a test that drives the motor itself doesn't change it");
    }
  }
}
