package frc.lib.slothtune;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * The robot's wiring, as the laptop's Wiring tab saved it to {@code deploy/wiring.json}: which PDH
 * port feeds each motor, and the order devices sit along each CAN cable. Robot Health alerts use it
 * to say where to look: a power fault names the PDH port, a CAN fault the devices either side on the
 * cable. A chain whose order nobody has confirmed on the robot is the code's guess (sorted by CAN
 * ID), so its neighbors are never named.
 *
 * <p>Decision 274: a SystemCore has up to five CAN buses (ports S0 to S4), each read on its own. Each
 * bus here says which port it is plugged into, so a cut or a bus's errors are judged on that bus.
 */
final class WiringMap {
  static final WiringMap NONE = new WiringMap(Map.of(), List.of(), "roboRIO");

  /** One CAN bus: its devices from the robot controller's end, and the port it is plugged into. */
  static final class Bus {
    final String name;
    final String label;
    final String color;
    /** The robot controller's CAN port: SystemCore's S0-S4 as 0-4 (WPILib 2027's CANPort numbers); 0 on a roboRIO. */
    final int port;
    final boolean confirmed;
    final List<String> chain;

    Bus(String name, String label, String color, int port, boolean confirmed, List<String> chain) {
      this.name = name;
      this.label = label;
      this.color = color;
      this.port = port;
      this.confirmed = confirmed;
      this.chain = List.copyOf(chain);
    }

    /** What people call it: "Drive train", else the name the code uses. */
    String called() {
      return !label.isEmpty() ? label : !name.isEmpty() ? name : "CAN";
    }
  }

  private final Map<String, Integer> pdhPorts;
  private final List<Bus> buses;
  private final String controller;

  private WiringMap(Map<String, Integer> pdhPorts, List<Bus> buses, String controller) {
    this.pdhPorts = pdhPorts;
    this.buses = buses;
    this.controller = controller;
  }

  /** The deployed map, or {@link #NONE} if there isn't one or it can't be read. */
  static WiringMap load(Path file) {
    try {
      return Files.exists(file) ? parse(Files.readString(file)) : NONE;
    } catch (IOException | RuntimeException e) {
      return NONE;
    }
  }

  @SuppressWarnings("unchecked")
  static WiringMap parse(String text) {
    Object root;
    try {
      root = MiniJson.parse(text);
    } catch (IllegalArgumentException e) {
      return NONE;  // a map that can't be read is no map: the alerts just don't say where
    }
    if (!(root instanceof Map)) {
      return NONE;
    }
    Map<String, Object> m = (Map<String, Object>) root;
    Map<String, Integer> ports = new HashMap<>();
    if (m.get("pdhPorts") instanceof Map<?, ?> p) {
      for (Map.Entry<?, ?> e : p.entrySet()) {
        if (e.getValue() instanceof Number n) {
          ports.put(String.valueOf(e.getKey()), n.intValue());
        }
      }
    }
    List<Bus> buses = new ArrayList<>();
    if (m.get("buses") instanceof List<?> list) {
      for (Object b : list) {
        if (b instanceof Map<?, ?> bus && bus.get("chain") instanceof List<?> chain) {
          List<String> names = new ArrayList<>();
          chain.forEach(x -> names.add(String.valueOf(x)));
          buses.add(new Bus(text(bus.get("name")), text(bus.get("label")), text(bus.get("color")),
              port(bus.get("port"), buses.size()), Boolean.TRUE.equals(bus.get("orderConfirmed")), names));
        }
      }
    }
    String ctl = text(m.get("controller"));
    return new WiringMap(ports, buses, ctl.isEmpty() ? "roboRIO" : ctl);
  }

  private static String text(Object o) {
    return o == null ? "" : String.valueOf(o).trim();
  }

  /** "S1" or 1 is port 1; a bus that doesn't say is numbered by its place in the map. */
  static int port(Object o, int place) {
    if (o instanceof Number n) {
      return n.intValue();
    }
    String s = text(o).toUpperCase(java.util.Locale.ROOT);
    if (s.matches("S[0-9]")) {
      return s.charAt(1) - '0';
    }
    return place;
  }

  /** Every bus in the map, from the first; empty with no map. */
  List<Bus> buses() {
    return buses;
  }

  /** The bus a device's chain is on, or null if the map doesn't list it. */
  Bus busOf(String name) {
    for (Bus b : buses) {
      if (b.chain.contains(name)) {
        return b;
      }
    }
    return null;
  }

  /** "roboRIO" or "SystemCore": the end of every chain, as the map names the robot controller. */
  String controller() {
    return controller;
  }

  /** " (PDH port 7)", or "" if the port isn't mapped. */
  String power(String name) {
    Integer port = pdhPorts.get(name);
    return port == null ? "" : " (PDH port " + port + ")";
  }

  /** " (on the CAN cable between A and B)", or "" if the order isn't confirmed. */
  String can(String name) {
    Bus b = busOf(name);
    if (b == null || !b.confirmed) {
      return "";
    }
    List<String> chain = b.chain;
    int i = chain.indexOf(name);
    String before = i > 0 ? chain.get(i - 1) : null;
    String after = i + 1 < chain.size() ? chain.get(i + 1) : null;
    if (before != null && after != null) {
      return " (on the CAN cable between " + before + " and " + after + ")";
    }
    return before != null ? " (on the CAN cable after " + before + ", at the far end)"
        : after != null ? " (first on the CAN cable, before " + after + ")" : "";
  }
}
