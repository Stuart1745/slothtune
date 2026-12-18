package frc.lib.slothtune;

import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.PubSubOption;
import edu.wpi.first.networktables.StringPublisher;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.DoubleSupplier;

/**
 * Decision 333: a red line that newly appears in Robot Health ({@link DashboardAlerts}) also pops
 * up on the drive team's Elastic dashboard for a few seconds, so nobody has to be looking at the
 * alert list when it happens. The list stays the record; the pop-up only says "look".
 *
 * <p>The wire format is ElasticLib's ({@code elasticlib/Elastic.java} in
 * github.com/Gold872/elastic_dashboard, MIT, the same in 2026.1.2 and 2027 beta1): one JSON string
 * {@code {"level", "title", "description", "displayTime" (ms), "width", "height"}} on {@link #TOPIC},
 * published with sendAll and keepDuplicates so two equal pop-ups both arrive. It is written here,
 * not copied: ElasticLib needs Jackson (2026) or avaje-jsonb (2027) and this needs neither.
 *
 * <p>A flapping alert can't flood the screen: one pop-up per alert per {@link #REPEAT_S}. Yellow
 * lines don't pop up ({@link #WARNINGS_POP_UP}): they are history, read after the match. In the
 * JUnit tests nothing is published (the pop-ups are only recorded), and in simulation only when
 * the environment variable {@code SLOTHTUNE_ELASTIC_POPUPS} is {@code 1}.
 */
final class ElasticNotifier {
  /** Where Elastic listens for robot notifications (ElasticLib's notificationTopic). */
  static final String TOPIC = "/Elastic/RobotNotifications";
  /** How long a pop-up stays up. Elastic's own default is 3 s: a driver may be mid-move. */
  static final double DISPLAY_S = 6.0;
  /** The same alert pops up at most once in this long. */
  static final double REPEAT_S = 30.0;
  /** Yellow lines pop up too when true. Off: red means broken now, yellow is read after the match. */
  static final boolean WARNINGS_POP_UP = false;
  /** Elastic's default pop-up width, px; the height follows the text. */
  static final double WIDTH_PX = 350;
  /** A title longer than this is replaced by {@link #TITLE}. */
  static final int TITLE_MAX = 60;
  static final String TITLE = "Robot Health: fix before queuing";
  /** Pop-ups kept for tests when nothing is published. */
  static final int KEEP = 50;

  enum Level {
    INFO,
    WARNING,
    ERROR
  }

  /** One pop-up as sent. */
  record Notice(Level level, String title, String description, double atS) {}

  private final DoubleSupplier clock;
  private final StringPublisher out;
  private final Map<String, Double> lastS = new HashMap<>();
  /** The last {@link #KEEP} pop-ups, for tests and the log. */
  final List<Notice> sent = new ArrayList<>();

  /**
   * @param clock seconds, for the repeat limit
   * @param nt where to publish, or null to only record (tests)
   */
  ElasticNotifier(DoubleSupplier clock, NetworkTableInstance nt) {
    this.clock = clock;
    this.out = nt == null ? null
        : nt.getStringTopic(TOPIC).publish(PubSubOption.sendAll(true), PubSubOption.keepDuplicates(true));
  }

  /** Records what would pop up, publishes nothing: the JUnit tests' notifier. */
  static ElasticNotifier recordOnly(DoubleSupplier clock) {
    return new ElasticNotifier(clock, null);
  }

  /** Whether a simulated robot was asked to send pop-ups (they are always sent on a real one). */
  static boolean simulationAsked() {
    return "1".equals(System.getenv("SLOTHTUNE_ELASTIC_POPUPS"));
  }

  /**
   * An alert has just come on (it was not showing a moment ago).
   *
   * @param key the alert's key in {@link DashboardAlerts}, for the repeat limit
   * @return true if it popped up
   */
  boolean raised(String key, Level level, String text) {
    if (level == Level.INFO || (level == Level.WARNING && !WARNINGS_POP_UP)) {
      return false;
    }
    double now = clock.getAsDouble();
    Double last = lastS.get(key);
    if (last != null && now - last < REPEAT_S) {
      return false;
    }
    lastS.put(key, now);
    Notice n = new Notice(level, title(text), text, now);
    if (sent.size() >= KEEP) {
      sent.remove(0);
    }
    sent.add(n);
    if (out != null) {
      out.set(json(n));
    }
    return true;
  }

  /** The words before the alert's first ": " (who and what), when short enough to be a title. */
  static String title(String text) {
    int colon = text.indexOf(": ");
    return colon > 0 && colon <= TITLE_MAX ? text.substring(0, colon) : TITLE;
  }

  /** ElasticLib's JSON for one notification. */
  static String json(Notice n) {
    return "{\"level\":\"" + n.level().name() + "\",\"title\":" + quote(n.title())
        + ",\"description\":" + quote(n.description())
        + ",\"displayTime\":" + Math.round(DISPLAY_S * 1000)
        + ",\"width\":" + WIDTH_PX + ",\"height\":-1.0}";
  }

  static String quote(String s) {
    StringBuilder b = new StringBuilder(s.length() + 2).append('"');
    for (int i = 0; i < s.length(); i++) {
      char c = s.charAt(i);
      switch (c) {
        case '"' -> b.append("\\\"");
        case '\\' -> b.append("\\\\");
        case '\n' -> b.append("\\n");
        case '\r' -> b.append("\\r");
        case '\t' -> b.append("\\t");
        default -> {
          if (c < 0x20) {
            b.append(String.format("\\u%04x", (int) c));
          } else {
            b.append(c);
          }
        }
      }
    }
    return b.append('"').toString();
  }
}
