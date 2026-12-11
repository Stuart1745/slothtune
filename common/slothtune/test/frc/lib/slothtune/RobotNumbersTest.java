package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringPublisher;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** Decision 308: the robot keeps the robot numbers a laptop sends, in a file a deploy never touches. */
class RobotNumbersTest {
  private static final long BOOT = 4242;
  private NetworkTableInstance nt;
  private StringPublisher text;
  private IntegerPublisher boot;
  private IntegerPublisher seq;

  @TempDir Path dir;

  @BeforeEach
  void setUp() {
    nt = NetworkTableInstance.create();
    text = nt.getStringTopic(SlothTuneTopics.NUMBERS_WRITE).publish();
    boot = nt.getIntegerTopic(SlothTuneTopics.NUMBERS_WRITE_BOOT_ID).publish();
    seq = nt.getIntegerTopic(SlothTuneTopics.NUMBERS_WRITE_SEQ).publish();
  }

  @AfterEach
  void tearDown() {
    nt.close();
  }

  private String str(String topic) {
    return nt.getStringTopic(topic).subscribe("?").get();
  }

  private long ack() {
    return nt.getIntegerTopic(SlothTuneTopics.NUMBERS_ACK_SEQ).subscribe(-1).get();
  }

  private void send(String json, long bootId, long n) {
    text.set(json);
    boot.set(bootId);
    seq.set(n);
  }

  @Test
  void aSaveIsWrittenToTheFileAndPublished() throws Exception {
    Path f = dir.resolve(RobotNumbers.FILE_NAME);
    RobotNumbers n = new RobotNumbers(nt, BOOT, f, true);
    assertEquals("", str(SlothTuneTopics.NUMBERS_JSON), "nothing kept yet");
    assertEquals(f.toAbsolutePath().toString(), str(SlothTuneTopics.NUMBERS_WHERE));
    String doc = "{\"format\": 1, \"numbers\": {\"robotMassKg\": {\"value\": 58.2}}}";
    send(doc, BOOT, 7);
    n.poll();
    assertEquals(7, ack());
    assertEquals("Saved on the robot.", str(SlothTuneTopics.NUMBERS_ACK_MESSAGE));
    assertEquals(doc, Files.readString(f, StandardCharsets.UTF_8));
    assertEquals(doc, str(SlothTuneTopics.NUMBERS_JSON));
    assertFalse(Files.exists(dir.resolve(RobotNumbers.FILE_NAME + ".tmp")), "the temporary file is moved into place");
  }

  @Test
  void theFileIsReadBackAtTheNextBoot() throws Exception {
    Path f = dir.resolve(RobotNumbers.FILE_NAME);
    Files.writeString(f, "{\"format\": 1}", StandardCharsets.UTF_8);
    new RobotNumbers(nt, BOOT, f, true);
    assertEquals("{\"format\": 1}", str(SlothTuneTopics.NUMBERS_JSON));
  }

  @Test
  void aDamagedFileReadsAsNone() throws Exception {
    Path f = dir.resolve(RobotNumbers.FILE_NAME);
    Files.writeString(f, "{\"format\": ", StandardCharsets.UTF_8);
    new RobotNumbers(nt, BOOT, f, true);
    assertEquals("", str(SlothTuneTopics.NUMBERS_JSON));
  }

  @Test
  void aSaveSentToAnEarlierBootIsIgnored() throws Exception {
    Path f = dir.resolve(RobotNumbers.FILE_NAME);
    RobotNumbers n = new RobotNumbers(nt, BOOT, f, true);
    send("{\"format\": 1}", BOOT - 1, 3);
    n.poll();
    assertEquals(3, ack());
    assertTrue(str(SlothTuneTopics.NUMBERS_ACK_MESSAGE).startsWith("Ignored"));
    assertFalse(Files.exists(f));
  }

  @Test
  void onlyAJsonObjectIsKept() {
    assertNotNull(RobotNumbers.problem(""));
    assertNotNull(RobotNumbers.problem("[1, 2]"));
    assertNotNull(RobotNumbers.problem("{\"a\": "));
    assertNotNull(RobotNumbers.problem("{\"a\": \"" + "x".repeat(RobotNumbers.MAX_CHARS) + "\"}"));
    assertNull(RobotNumbers.problem("{\"a\": 1}"));
  }

  @Test
  void theSameSaveIsTakenOnce() throws Exception {
    Path f = dir.resolve(RobotNumbers.FILE_NAME);
    RobotNumbers n = new RobotNumbers(nt, BOOT, f, true);
    send("{\"format\": 1}", BOOT, 9);
    n.poll();
    Files.delete(f);
    n.poll();
    assertFalse(Files.exists(f), "no second write without a new sequence number");
  }

  @Test
  void withNoFileTheNumbersLastUntilTheProgramRestarts() {
    RobotNumbers n = new RobotNumbers(nt, BOOT, null, true);
    send("{\"format\": 1}", BOOT, 2);
    n.poll();
    assertEquals("{\"format\": 1}", str(SlothTuneTopics.NUMBERS_JSON));
    assertTrue(str(SlothTuneTopics.NUMBERS_ACK_MESSAGE).startsWith("Kept until"));
  }
}
