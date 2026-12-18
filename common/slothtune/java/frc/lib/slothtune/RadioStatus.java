package frc.lib.slothtune;

import edu.wpi.first.wpilibj.Notifier;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Consumer;

/**
 * Decision 320 (Stuart 12-18, from DogLog's ExtrasLogger): the robot asks its own radio how it is,
 * {@code http://10.TE.AM.1/status}, every {@value #PERIOD_S} s on a background thread, and the match
 * log keeps the answer: {@code Radio/Connected} (did it answer) and {@code Radio/Status} (what it
 * said). A radio that stops answering for about a minute while the roboRIO keeps logging rebooted;
 * a log that just ends was the roboRIO (After the match tells them apart).
 *
 * <p>Two threads, one rule: {@link #poll} runs on its own {@link Notifier} and only stores its result;
 * {@link #record} runs in the robot loop and is the only place anything is logged or published,
 * because AdvantageKit's {@code Logger.recordOutput} belongs to the main thread. It hands on a result
 * only when it differs from the last, so a quiet radio costs the loop one reference compare.
 *
 * <p>Never in simulation: there is no radio, and {@link #create} returns null.
 */
final class RadioStatus {
  /** DogLog's period: not a multiple of the 20 ms loop or of a second, so it never beats with them. */
  static final double PERIOD_S = 5.81;
  static final int TIMEOUT_MS = 1000;
  /** The radio's status page is a short JSON; a log line longer than this is cut. */
  static final int MAX_CHARS = 2000;

  /** One answer: whether the radio answered, and its status page (empty when it didn't). */
  record Result(boolean connected, String body) {}

  /** Fetches a URL's body, throwing when there is no answer in time. */
  interface Fetcher {
    String get(String url) throws IOException;
  }

  private final String url;
  private final Fetcher fetcher;
  private final AtomicReference<Result> latest = new AtomicReference<>();
  private Result recorded;
  private Notifier notifier;

  RadioStatus(int team, Fetcher fetcher) {
    this.url = url(team);
    this.fetcher = fetcher;
  }

  /**
   * The robot's radio poller, started; null in simulation or without a team number (no radio to ask).
   */
  static RadioStatus create(boolean simulation, int team, Fetcher fetcher, boolean start) {
    if (simulation || team <= 0) {
      return null;
    }
    RadioStatus r = new RadioStatus(team, fetcher);
    if (start) {
      r.notifier = new Notifier(r::poll);
      r.notifier.setName("SlothTune radio");
      r.notifier.startPeriodic(PERIOD_S);
    }
    return r;
  }

  /** {@code http://10.17.45.1/status} for team 1745: the robot radio's own address. */
  static String url(int team) {
    return "http://10." + team / 100 + "." + team % 100 + ".1/status";
  }

  String url() {
    return url;
  }

  /** Background thread: asks the radio and stores the answer. Never logs, never throws. */
  void poll() {
    Result r;
    try {
      String body = fetcher.get(url);
      r = new Result(true, cap(body == null ? "" : body.trim()));
    } catch (IOException | RuntimeException e) {
      r = new Result(false, "");
    }
    latest.set(r);
  }

  /**
   * Robot loop: hands the newest answer to {@code sink} when it differs from the last one handed on.
   *
   * @return whether it handed one on
   */
  // The == is on purpose: the same object means the poller has stored nothing new since the last
  // loop (the cheap check every 20 ms); a new object is then compared by value.
  @SuppressWarnings("ReferenceEquality")
  boolean record(Consumer<Result> sink) {
    Result r = latest.get();
    if (r == null || r == recorded) {
      return false;
    }
    Result was = recorded;
    recorded = r;
    if (was != null && was.equals(r)) {
      return false;
    }
    sink.accept(r);
    return true;
  }

  void stop() {
    if (notifier != null) {
      notifier.stop();
      notifier.close();
      notifier = null;
    }
  }

  static String cap(String s) {
    return s.length() <= MAX_CHARS ? s : s.substring(0, MAX_CHARS);
  }

  /** A plain HTTP GET with a {@value #TIMEOUT_MS} ms limit to connect and to read. */
  static String httpGet(String url) throws IOException {
    HttpURLConnection c = (HttpURLConnection) URI.create(url).toURL().openConnection();
    c.setConnectTimeout(TIMEOUT_MS);
    c.setReadTimeout(TIMEOUT_MS);
    c.setUseCaches(false);
    try {
      int code = c.getResponseCode();
      if (code < 200 || code >= 300) {
        return "HTTP " + code;  // it answered: the radio is there, its page just isn't (older firmware)
      }
      try (InputStream in = c.getInputStream()) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[1024];
        int n;
        while ((n = in.read(buf)) > 0 && out.size() < 4 * MAX_CHARS) {
          out.write(buf, 0, n);
        }
        return out.toString(StandardCharsets.UTF_8);
      }
    } finally {
      c.disconnect();
    }
  }
}
