  /**
   * SystemCore's CAN streams: for each of its five ports, a session for every SPARK's status 0 frame and one for
   * the PDH's status frames. Reading one copies out what its queue holds; nothing is sent on a bus.
   */
  static final class Hal implements Source {
    /** Type 2 (motor controller), REV, API class 46, index 0, any device number. */
    static final int SPARK_ID = (MOTOR_CONTROLLER << 24) | (REV << 16) | (SPARK_STATUS_CLASS << 10);
    static final int SPARK_MASK = 0x1FFFFFC0;
    /** Type 8 (power distribution), REV, API class 6, any index (the read drops all but 0-4). */
    static final int PDH_ID = (POWER_DISTRIBUTION << 24) | (REV << 16) | (PDH_STATUS_CLASS << 10);
    static final int PDH_MASK = 0x1FFFFC00;
    /** Frames each queue can hold between reads: about a third of a second of a full robot's. */
    private static final int SPARK_QUEUE = 512;
    private static final int PDH_QUEUE = 128;
    private static final CANPort[] PORTS = {CANPort.CAN_S0, CANPort.CAN_S1, CANPort.CAN_S2, CANPort.CAN_S3, CANPort.CAN_S4};
    private final CANStreamMessage[] buffer = new CANStreamMessage[256];
    private final List<Integer> sessions = new ArrayList<>();

    Hal() {
      for (int i = 0; i < buffer.length; i++) {
        buffer[i] = new CANStreamMessage();
      }
    }

    @Override
    public boolean open() {
      for (CANPort p : PORTS) {
        try {
          sessions.add(CANJNI.openCANStreamSession(p.value, SPARK_ID, SPARK_MASK, SPARK_QUEUE));
          sessions.add(CANJNI.openCANStreamSession(p.value, PDH_ID, PDH_MASK, PDH_QUEUE));
        } catch (RuntimeException | LinkageError e) {
          // A port nothing is plugged into: the others are still listened to.
        }
      }
      return !sessions.isEmpty();
    }

    @Override
    public int read(int[] ids) {
      int at = 0;
      for (int s : sessions) {
        at = take(s, ids, at);
        if (at < 0) {
          return at;
        }
      }
      return at;
    }

    private int take(int session, int[] ids, int at) {
      int room = Math.min(buffer.length, ids.length - at);
      if (room <= 0) {
        return at;
      }
      int got;
      try {
        got = CANJNI.readCANStreamSession(session, buffer, room);
      } catch (CANStreamOverflowException e) {
        got = e.getMessagesRead();  // the queue overflowed: what was read is still good
      } catch (RuntimeException e) {
        return -1;
      }
      int end = at;
      for (int i = 0; i < Math.min(got, room); i++) {
        ids[end++] = buffer[i].messageId;
      }
      return end;
    }

    @Override
    public void close() {
      for (int s : sessions) {
        try {
          CANJNI.closeCANStreamSession(s);
        } catch (RuntimeException | LinkageError e) {
          // Nothing more to do: it is not read again.
        }
      }
      sessions.clear();
    }
  }
