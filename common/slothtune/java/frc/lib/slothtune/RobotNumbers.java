package frc.lib.slothtune;

import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.IntegerSubscriber;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringPublisher;
import edu.wpi.first.networktables.StringSubscriber;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Decision 308: the robot's physical numbers, kept on the robot so they travel with it.
 *
 * <p>Its weight, its turning inertia, and each mechanism's physics, limits and measured model are
 * written by whichever laptop found them. Each laptop keeps them in its copy of the robot code
 * ({@code slothtune.json}); this file on the robot is where laptops meet, with no internet: a laptop
 * that connects reads it, takes the numbers that are better or newer than its own, and sends back
 * the merged file. The laptop does the merging; the robot only keeps the file and says what it has.
 *
 * <p>The file sits beside the robot program ({@code /home/lvuser}), where a code deploy never
 * writes, so deploying from a laptop with older numbers never loses the robot's. It is written to a
 * temporary file and moved into place, off the robot loop, so a power-off mid-write leaves the old
 * file whole.
 */
final class RobotNumbers {
  static final String FILE_NAME = "slothtune-robot-numbers.json";
  /** A few kilobytes is typical; anything near this is not robot numbers. */
  static final int MAX_CHARS = 262_144;

  private final Path file;
  private final long bootId;
  private final StringPublisher json;
  private final StringSubscriber write;
  private final IntegerSubscriber writeBootId;
  private final IntegerSubscriber writeSeq;
  private final IntegerPublisher ackSeq;
  private final StringPublisher ackMessage;
  // Held so it stays published for the life of the robot program.
  private final StringPublisher where;
  /** Null writes on the caller's thread (the tests). */
  private final ExecutorService writer;
  private long lastSeq;
  /** The file as kept now, for the robot's own readers (the carpet correction). */
  private volatile String kept = "";

  /**
   * @param file where the numbers are kept, or null to keep them only until the program restarts
   * @param inline true to write on the caller's thread (tests), false to write off the robot loop
   */
  RobotNumbers(NetworkTableInstance nt, long bootId, Path file, boolean inline) {
    this.file = file;
    this.bootId = bootId;
    json = nt.getStringTopic(SlothTuneTopics.NUMBERS_JSON).publish();
    where = nt.getStringTopic(SlothTuneTopics.NUMBERS_WHERE).publish();
    write = nt.getStringTopic(SlothTuneTopics.NUMBERS_WRITE).subscribe("");
    writeBootId = nt.getIntegerTopic(SlothTuneTopics.NUMBERS_WRITE_BOOT_ID).subscribe(0);
    writeSeq = nt.getIntegerTopic(SlothTuneTopics.NUMBERS_WRITE_SEQ).subscribe(0);
    ackSeq = nt.getIntegerTopic(SlothTuneTopics.NUMBERS_ACK_SEQ).publish();
    ackMessage = nt.getStringTopic(SlothTuneTopics.NUMBERS_ACK_MESSAGE).publish();
    writer = inline ? null : Executors.newSingleThreadExecutor(r -> {
      Thread t = new Thread(r, "slothtune-robot-numbers");
      t.setDaemon(true);
      return t;
    });
    where.set(file == null ? "(kept until the robot program restarts)" : file.toAbsolutePath().toString());
    kept = read();
    json.set(kept);
    ackMessage.set("");
    ackSeq.set(0);
    lastSeq = writeSeq.get();
  }

  /** The numbers as the robot keeps them now: "" for none. Safe from any thread. */
  String text() {
    return kept;
  }

  /** The file as it is now: "" when there is none yet, or it doesn't read as a JSON object. */
  private String read() {
    if (file == null || !Files.isRegularFile(file)) {
      return "";
    }
    try {
      String text = Files.readString(file, StandardCharsets.UTF_8);
      return problem(text) == null ? text : "";
    } catch (IOException e) {
      return "";
    }
  }

  /** Why {@code text} can't be kept, or null when it can. */
  static String problem(String text) {
    if (text == null || text.isBlank()) {
      return "Nothing to save.";
    }
    if (text.length() > MAX_CHARS) {
      return "Not saved: " + text.length() + " characters is far more than robot numbers take.";
    }
    try {
      if (!(MiniJson.parse(text) instanceof Map)) {
        return "Not saved: it isn't a JSON object.";
      }
    } catch (IllegalArgumentException e) {
      return "Not saved: it doesn't read as JSON (" + e.getMessage() + ").";
    }
    return null;
  }

  /** Call every robot loop: takes a save the laptop sent. Never throws. */
  void poll() {
    long seq = writeSeq.get();
    if (seq == lastSeq) {
      return;
    }
    lastSeq = seq;
    if (writeBootId.get() != bootId) {
      answer(seq, "Ignored: that was sent to an earlier boot of the robot.");
      return;
    }
    String text = write.get();
    String why = problem(text);
    if (why != null) {
      answer(seq, why);
      return;
    }
    if (writer == null) {
      answer(seq, save(text));
    } else {
      writer.execute(() -> answer(seq, save(text)));
    }
  }

  private String save(String text) {
    if (file != null) {
      try {
        Path dir = file.toAbsolutePath().getParent();
        if (dir != null) {
          Files.createDirectories(dir);
        }
        Path tmp = file.resolveSibling(file.getFileName() + ".tmp");
        Files.writeString(tmp, text, StandardCharsets.UTF_8);
        try {
          Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (AtomicMoveNotSupportedException e) {
          Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING);
        }
      } catch (IOException | RuntimeException e) {
        return "Not saved on the robot: " + e.getMessage();
      }
    }
    kept = text;
    json.set(text);
    return file == null ? "Kept until the robot program restarts: this robot keeps no file."
        : "Saved on the robot.";
  }

  private void answer(long seq, String message) {
    ackMessage.set(message);
    ackSeq.set(seq);
  }
}
