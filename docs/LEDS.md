# LED controllers on the Live tab

Sloth Tune's Live tab draws each LED controller the robot code registers. Each one shows what the
code asks it to show. A device that can say something back about itself also shows that, on its own
line. **Try a pattern** shows something else for up to 15 s, then hands the LEDs back to the team's
code. Nothing moves, so it needs no deadman, and it is refused during a match. On a read-only link
(robot code without Sloth Tune's library) the panel isn't shown at all.

| Device | In the robot code | What the Live tab shows | Reports back? |
|---|---|---|---|
| REV Blinkin LED Driver (REV-11-1105), PWM | `tune.led("Name", new Spark(9))` | The pattern the code sets, by its name in REV's table | No |
| Addressable strip (WPILib `AddressableLED`) | `tune.led("Name", led, buffer)` | The buffer's colors, LED by LED | No |
| REV PDH switchable channel | `tune.led("Name", pdh)` | On or off | Yes: the PDH says whether the switch is on |
| Limelight camera LEDs | `tune.led("Name", LedDevice.limelight("limelight"))` | Its `ledMode`: pipeline, off, blink, on | Only whether the camera is answering (its `hb` heartbeat) |
| Lumyn Labs ConnectorX / ConnectorX Animate | The adapter below | The buffer's colors, LED by LED | Yes: connected or not |

## REV PDH switchable channel

The switchable channel gives 12 V and up to 15 A to whatever is wired to it, so put a 12 V strip on
it, never a 5 V addressable one
([REV's PDH specs](https://docs.revrobotics.com/ion-control/pdh/specs)). It takes about ten changes
a second at most, so:

- set it once (at startup, or when the state you show changes), not every robot loop;
- a try sets it once when it starts and once when it hands back.

If the code sets it every loop, the code wins over a try, and the panel shows the PDH reporting the
code's state. Only a REV PDH has a switchable channel. Registering anything else shows nothing, and
the Driver Station says why.

```java
PowerDistribution pdh = new PowerDistribution(1, PowerDistribution.ModuleType.kRev);
pdh.setSwitchableChannel(true);
tune.led("Under-glow", pdh);
```

## Limelight LEDs

The team's code sets the camera's `ledMode` on NetworkTables:

- 0 leaves the LEDs to the pipeline's own setting;
- 1 is off, 2 blinking, 3 on.

These values are from
[Limelight's NetworkTables API](https://docs.limelightvision.io/docs/docs-limelight/apis/complete-networktables-api).
A try sets `ledMode` and then puts back the code's value. If the code never set one, it puts back 0.
The camera can't say what its LEDs show. Its heartbeat (`hb`, one more every frame) says whether it
is answering at all.

The Limelight 3G, 3A and 4 have no illumination LEDs
([hardware comparison](https://docs.limelightvision.io/docs/docs-limelight/getting-started/hardware-comparison)),
so a try changes nothing on those. PhotonVision numbers its LED modes differently, and this kind is
for a Limelight only.

```java
tune.led("Camera", LedDevice.limelight("limelight"));   // the camera's NetworkTables name
```

## Lumyn Labs ConnectorX (adapter)

Sloth Tune's library doesn't depend on Lumyn's vendor library, so every robot builds without it. A
team with a ConnectorX installs Lumyn's vendordep and copies this adapter into its own code. The
adapter drives one of the ConnectorX's LED zones as a strip, which gives it the Live drawing and
the strip's tries (color, rainbow, walk, off). It also reports whether the board is connected,
through `LedDevice.reporting(...)`.

**Checked against Lumyn's library:** this adapter compiles, with every javac warning on, against
`LumynLabs-java` 2026.1.2 and 2026.2.0 (Lumyn's 2026 releases) and Sloth Tune's library on WPILib
2026.2.1. The names come from those jars: `Connect` and `IsConnected` start with a capital letter,
and a zone comes from `cx.leds.createDirectLED(zone, count)`. It has not run on a real ConnectorX
yet.

What Lumyn's docs say
([Getting Started with WPILib](https://docs.lumynlabs.com/programming-guide/getting-started-wpilib.html),
[Connecting to devices](https://docs.lumynlabs.com/programming-guide/connecting-to-devices.html),
[DirectLED](https://docs.lumynlabs.com/programming-guide/directled.html)):

- **Connecting:** `Connect` returns at once and connects in the background. It returns whether it
  connected; the adapter ignores that and reports `IsConnected()` on the panel instead.
- **On SystemCore:** UART doesn't connect yet; use USB.
- **Zones:** each one is named in Lumyn Studio, and the name and LED count here must match it.
- **Errors:** connection and error events also appear as WPILib alerts.
- **A ConnectorX Animate:** it has the same `leds.createDirectLED`. Change `ConnectorX` to
  `ConnectorXAnimate` (the import and the field); that version compiles against both releases too.

```java
import com.lumynlabs.connection.usb.USBPort;
import com.lumynlabs.devices.ConnectorX;
import com.lumynlabs.domain.led.DirectLED;
import edu.wpi.first.wpilibj.AddressableLEDBuffer;
import frc.lib.slothtune.LedDevice;
import frc.lib.slothtune.SlothTune;

/** One LED zone of a Lumyn Labs ConnectorX, driven like a strip and shown on Sloth Tune's Live tab. */
public final class ConnectorXLeds {
  private final ConnectorX cx = new ConnectorX();
  private final DirectLED zone;
  private final AddressableLEDBuffer buffer;

  /** {@code zoneId} is the zone's name in Lumyn Studio; {@code count} is its number of LEDs. */
  public ConnectorXLeds(String zoneId, int count) {
    cx.Connect(USBPort.kUSB1);
    zone = cx.leds.createDirectLED(zoneId, count);
    buffer = new AddressableLEDBuffer(count);
  }

  /** The colors to show: fill it, for example with {@code LEDPattern.applyTo(buffer())}, then {@link #send()}. */
  public AddressableLEDBuffer buffer() {
    return buffer;
  }

  /** Sends the buffer to the ConnectorX. Call it every loop, after filling the buffer. */
  public void send() {
    zone.update(buffer);
  }

  /** Shows the zone on the Live tab, which can try a color, rainbow, walk or off on it. */
  public void tuneWith(SlothTune tune, String name) {
    LedDevice strip = new LedDevice.Strip(buffer, zone::update);
    tune.led(name, LedDevice.reporting(strip, "CONNECTORX", "USB 1, zone " + zone.getZoneId(),
        () -> cx.IsConnected() ? "ok|connected" : "bad|not connected"));
  }
}
```

The team's code fills `buffer()` and calls `send()` every loop, as it would `setData` on a WPILib
strip. A try draws in a buffer of its own and sends it after the team's code each loop, so the try
shows until it hands back. A report that throws shows as `bad|` on the panel instead of stopping
the robot code.

## Another kind

A kind of your own implements `LedDevice` and gives:

- its `kind()` word;
- `code()` and `shown()` in its own words;
- `refuse`, `showTry` and `handBack` for tries;
- optionally `reported()`, as `ok|words` or `bad|words`.

The Live tab shows an unknown kind's value as text until `tools/slothtune/leds.py` and
`web/leds.js` learn to draw it.
