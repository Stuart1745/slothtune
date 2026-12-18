package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

/** Decision 320: the radio asked on its own thread, its answer recorded from the robot loop, on change only. */
class RadioStatusTest {
  private String answer = "{\"status\": \"ok\"}";
  private boolean down;
  private final AtomicInteger asked = new AtomicInteger();
  private final RadioStatus.Fetcher fetcher = url -> {
    asked.incrementAndGet();
    if (down) {
      throw new IOException("timed out");
    }
    return answer;
  };

  @Test
  void theRadioIsTenTeamAmOne() {
    assertEquals("http://10.17.45.1/status", RadioStatus.url(1745));
    assertEquals("http://10.2.54.1/status", RadioStatus.url(254));
    assertEquals("http://10.0.1.1/status", RadioStatus.url(1));
  }

  @Test
  void nothingInSimulationOrWithoutATeam() {
    assertNull(RadioStatus.create(true, 1745, fetcher, true), "the simulator has no radio to ask");
    assertNull(RadioStatus.create(false, 0, fetcher, true), "no team number: no address to ask");
    assertEquals(0, asked.get(), "never asked");
  }

  @Test
  void thePollerOnlyStoresAndTheLoopRecordsOnChange() throws Exception {
    RadioStatus r = RadioStatus.create(false, 1745, fetcher, false);
    List<RadioStatus.Result> got = new ArrayList<>();
    List<Thread> on = new ArrayList<>();
    java.util.function.Consumer<RadioStatus.Result> sink = x -> {
      got.add(x);
      on.add(Thread.currentThread());
    };
    assertFalse(r.record(sink), "nothing asked yet: nothing to record");

    Thread poller = new Thread(r::poll, "radio poller");
    poller.start();
    poller.join();
    assertTrue(got.isEmpty(), "the poller's thread records nothing itself");

    assertTrue(r.record(sink));
    assertEquals(List.of(new RadioStatus.Result(true, "{\"status\": \"ok\"}")), got);
    assertSame(Thread.currentThread(), on.get(0), "recorded on the loop's thread");
    assertFalse(r.record(sink), "the same answer again: nothing new");

    r.poll();  // asked again, the same answer: a new object but nothing changed
    assertFalse(r.record(sink));
    assertEquals(1, got.size());

    down = true;
    r.poll();
    assertTrue(r.record(sink));
    assertEquals(new RadioStatus.Result(false, ""), got.get(1), "no answer: not connected, no page");
    r.poll();
    assertFalse(r.record(sink), "still down: recorded once");

    down = false;
    answer = "{\"status\": \"ok\", \"uptime\": 2}";
    r.poll();
    assertTrue(r.record(sink));
    assertTrue(got.get(2).connected());
    assertEquals(3, got.size());
  }

  @Test
  void aLongPageIsCut() {
    answer = "x".repeat(RadioStatus.MAX_CHARS + 500);
    RadioStatus r = RadioStatus.create(false, 1745, fetcher, false);
    r.poll();
    List<RadioStatus.Result> got = new ArrayList<>();
    r.record(got::add);
    assertEquals(RadioStatus.MAX_CHARS, got.get(0).body().length());
  }

  @Test
  void aThrowingFetchIsNotConnected() {
    RadioStatus r = RadioStatus.create(false, 1745, url -> {
      throw new IllegalStateException("bad url");
    }, false);
    r.poll();
    List<RadioStatus.Result> got = new ArrayList<>();
    r.record(got::add);
    assertFalse(got.get(0).connected());
  }
}
