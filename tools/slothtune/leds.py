"""LED controllers on the Live tab (decisions 134-136): what each registered device is asked to show,
named and drawn, and the patterns "Try a pattern" offers.

Two kinds come from the robot library (common/slothtune/java/.../LedDevice.java):

* ``BLINKIN``: a REV Blinkin LED Driver (REV-11-1105) on a PWM port, driven as a SPARK. Its value,
  -0.99 to 0.99 in steps of 0.02, picks one of 100 patterns from REV's table: docs.revrobotics.com,
  REV Crossover, Blinkin LED Driver, LED Pattern Tables (REV-11-1105-LED-Patterns.pdf). A Blinkin
  can't report what it shows, so this is what the code asked for. Its colors here are a drawing:
  the named colors as CSS draws them, Color 1 and 2 as the factory set them (Sky Blue 0x0080FF and
  Gold 0xFFEA00, REV's factory defaults); a team that turned the knobs has its own.
* ``STRIP``: an addressable strip driven by WPILib's AddressableLED. Its colors are the code's buffer,
  sent as ``rrggbb`` an LED (at most 120, sampled evenly from a longer strip).
* ``PDH``: a REV PDH's switchable channel powering a 12 V strip, ``on`` or ``off`` (12 V, up to 15 A,
  about ten changes a second at most: docs.revrobotics.com/ion-control/pdh/specs). The PDH says
  which it is, so this one reports back. In the simulator it is ``unread``: WPILib's simulator
  doesn't model the switch and always reads it off.
* ``LIMELIGHT``: a Limelight camera's LEDs, its ``ledMode``: ``pipeline`` (0, the pipeline's own
  setting), ``off`` (1), ``blink`` (2), ``on`` (3) (docs.limelightvision.io, Complete NetworkTables
  API). Its heartbeat says whether the camera is answering. The LL3G, LL3A and LL4 have no
  illumination LEDs (docs.limelightvision.io, hardware comparison).
* ``CONNECTORX``: a Lumyn Labs ConnectorX or ConnectorX Animate (docs.lumynlabs.com) through the
  copy-paste adapter in docs/LEDS.md: drawn and tried like a strip, and it says whether it is connected.

A device that can say something back about itself sends ``ok|words`` or ``bad|words``
(LedDevice.reported); the page shows that apart from what the code asks for.

Another kind shows its name, its line of info and its value as text until it is taught here.
"""

import math

from . import contract as C

DEFAULT_TRY_S = 5     # LedBoard.DEFAULT_TRY_S

# REV's table, in order: (value, kind of pattern, name). The pattern number is its place, 1-100.
BLINKIN = [
    (-0.99, "Fixed palette", "Rainbow, Rainbow Palette"),
    (-0.97, "Fixed palette", "Rainbow, Party Palette"),
    (-0.95, "Fixed palette", "Rainbow, Ocean Palette"),
    (-0.93, "Fixed palette", "Rainbow, Lava Palette"),
    (-0.91, "Fixed palette", "Rainbow, Forest Palette"),
    (-0.89, "Fixed palette", "Rainbow with Glitter"),
    (-0.87, "Fixed palette", "Confetti"),
    (-0.85, "Fixed palette", "Shot, Red"),
    (-0.83, "Fixed palette", "Shot, Blue"),
    (-0.81, "Fixed palette", "Shot, White"),
    (-0.79, "Fixed palette", "Sinelon, Rainbow Palette"),
    (-0.77, "Fixed palette", "Sinelon, Party Palette"),
    (-0.75, "Fixed palette", "Sinelon, Ocean Palette"),
    (-0.73, "Fixed palette", "Sinelon, Lava Palette"),
    (-0.71, "Fixed palette", "Sinelon, Forest Palette"),
    (-0.69, "Fixed palette", "Beats per Minute, Rainbow Palette"),
    (-0.67, "Fixed palette", "Beats per Minute, Party Palette"),
    (-0.65, "Fixed palette", "Beats per Minute, Ocean Palette"),
    (-0.63, "Fixed palette", "Beats per Minute, Lava Palette"),
    (-0.61, "Fixed palette", "Beats per Minute, Forest Palette"),
    (-0.59, "Fixed palette", "Fire, Medium"),
    (-0.57, "Fixed palette", "Fire, Large"),
    (-0.55, "Fixed palette", "Twinkles, Rainbow Palette"),
    (-0.53, "Fixed palette", "Twinkles, Party Palette"),
    (-0.51, "Fixed palette", "Twinkles, Ocean Palette"),
    (-0.49, "Fixed palette", "Twinkles, Lava Palette"),
    (-0.47, "Fixed palette", "Twinkles, Forest Palette"),
    (-0.45, "Fixed palette", "Color Waves, Rainbow Palette"),
    (-0.43, "Fixed palette", "Color Waves, Party Palette"),
    (-0.41, "Fixed palette", "Color Waves, Ocean Palette"),
    (-0.39, "Fixed palette", "Color Waves, Lava Palette"),
    (-0.37, "Fixed palette", "Color Waves, Forest Palette"),
    (-0.35, "Fixed palette", "Larson Scanner, Red"),
    (-0.33, "Fixed palette", "Larson Scanner, Gray"),
    (-0.31, "Fixed palette", "Light Chase, Red"),
    (-0.29, "Fixed palette", "Light Chase, Blue"),
    (-0.27, "Fixed palette", "Light Chase, Gray"),
    (-0.25, "Fixed palette", "Heartbeat, Red"),
    (-0.23, "Fixed palette", "Heartbeat, Blue"),
    (-0.21, "Fixed palette", "Heartbeat, White"),
    (-0.19, "Fixed palette", "Heartbeat, Gray"),
    (-0.17, "Fixed palette", "Breath, Red"),
    (-0.15, "Fixed palette", "Breath, Blue"),
    (-0.13, "Fixed palette", "Breath, Gray"),
    (-0.11, "Fixed palette", "Strobe, Red"),
    (-0.09, "Fixed palette", "Strobe, Blue"),
    (-0.07, "Fixed palette", "Strobe, Gold"),
    (-0.05, "Fixed palette", "Strobe, White"),
    (-0.03, "Color 1", "End to End Blend to Black"),
    (-0.01, "Color 1", "Larson Scanner"),
    (0.01, "Color 1", "Light Chase"),
    (0.03, "Color 1", "Heartbeat Slow"),
    (0.05, "Color 1", "Heartbeat Medium"),
    (0.07, "Color 1", "Heartbeat Fast"),
    (0.09, "Color 1", "Breath Slow"),
    (0.11, "Color 1", "Breath Fast"),
    (0.13, "Color 1", "Shot"),
    (0.15, "Color 1", "Strobe"),
    (0.17, "Color 2", "End to End Blend to Black"),
    (0.19, "Color 2", "Larson Scanner"),
    (0.21, "Color 2", "Light Chase"),
    (0.23, "Color 2", "Heartbeat Slow"),
    (0.25, "Color 2", "Heartbeat Medium"),
    (0.27, "Color 2", "Heartbeat Fast"),
    (0.29, "Color 2", "Breath Slow"),
    (0.31, "Color 2", "Breath Fast"),
    (0.33, "Color 2", "Shot"),
    (0.35, "Color 2", "Strobe"),
    (0.37, "Color 1 and 2", "Sparkle, Color 1 on Color 2"),
    (0.39, "Color 1 and 2", "Sparkle, Color 2 on Color 1"),
    (0.41, "Color 1 and 2", "Color Gradient, Color 1 and 2"),
    (0.43, "Color 1 and 2", "Beats per Minute, Color 1 and 2"),
    (0.45, "Color 1 and 2", "End to End Blend, Color 1 to 2"),
    (0.47, "Color 1 and 2", "End to End Blend"),
    (0.49, "Color 1 and 2", "Color 1 and Color 2, no blending (setup pattern)"),
    (0.51, "Color 1 and 2", "Twinkles, Color 1 and 2"),
    (0.53, "Color 1 and 2", "Color Waves, Color 1 and 2"),
    (0.55, "Color 1 and 2", "Sinelon, Color 1 and 2"),
    (0.57, "Solid color", "Hot Pink"),
    (0.59, "Solid color", "Dark Red"),
    (0.61, "Solid color", "Red"),
    (0.63, "Solid color", "Red Orange"),
    (0.65, "Solid color", "Orange"),
    (0.67, "Solid color", "Gold"),
    (0.69, "Solid color", "Yellow"),
    (0.71, "Solid color", "Lawn Green"),
    (0.73, "Solid color", "Lime"),
    (0.75, "Solid color", "Dark Green"),
    (0.77, "Solid color", "Green"),
    (0.79, "Solid color", "Blue Green"),
    (0.81, "Solid color", "Aqua"),
    (0.83, "Solid color", "Sky Blue"),
    (0.85, "Solid color", "Dark Blue"),
    (0.87, "Solid color", "Blue"),
    (0.89, "Solid color", "Blue Violet"),
    (0.91, "Solid color", "Violet"),
    (0.93, "Solid color", "White"),
    (0.95, "Solid color", "Gray"),
    (0.97, "Solid color", "Dark Gray"),
    (0.99, "Solid color", "Black"),
]

# The factory's Color 1 and Color 2 (REV's Blinkin Factory Default Values).
COLOR1, COLOR2 = "#0080ff", "#ffea00"
# Named colors as CSS draws them; "Blue Green" has no CSS name.
NAMED = {"Hot Pink": "#ff69b4", "Dark Red": "#8b0000", "Red": "#ff0000", "Red Orange": "#ff4500",
         "Orange": "#ffa500", "Gold": "#ffd700", "Yellow": "#ffff00", "Lawn Green": "#7cfc00",
         "Lime": "#00ff00", "Dark Green": "#006400", "Green": "#008000", "Blue Green": "#0d98ba",
         "Aqua": "#00ffff", "Sky Blue": "#87ceeb", "Dark Blue": "#00008b", "Blue": "#0000ff",
         "Blue Violet": "#8a2be2", "Violet": "#ee82ee", "White": "#ffffff", "Gray": "#808080",
         "Dark Gray": "#a9a9a9", "Black": "#000000"}
# The fixed palettes, drawn from a handful of their colors.
PALETTES = {
    "Rainbow": ["#ff0000", "#ff8000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#8000ff", "#ff00ff"],
    "Party": ["#5500ab", "#84007c", "#b5004b", "#e5001b", "#e81700", "#b84700", "#ab7700", "#abab00"],
    "Ocean": ["#191970", "#00008b", "#000080", "#0000ff", "#008b8b", "#008080", "#40e0d0", "#87ceeb"],
    "Lava": ["#000000", "#800000", "#8b0000", "#ff0000", "#ff8c00", "#ffd700", "#ffffff"],
    "Forest": ["#006400", "#556b2f", "#008000", "#2e8b57", "#6b8e23", "#228b22", "#90ee90", "#7cfc00"],
}
# How each pattern moves, from the first words of its name: the page animates the drawing to match.
MOTION = [("Rainbow with Glitter", "twinkle"), ("Rainbow", "wave"), ("Confetti", "twinkle"), ("Shot", "shot"),
          ("Sinelon", "scan"), ("Beats per Minute", "pulse"), ("Fire", "flicker"), ("Twinkles", "twinkle"),
          ("Color Waves", "wave"), ("Larson Scanner", "scan"), ("Light Chase", "chase"), ("Heartbeat", "pulse"),
          ("Breath", "breath"), ("Strobe", "strobe"), ("Sparkle", "twinkle")]

# A strip's tries (LedDevice.Strip): a few colors at half brightness (a long strip at full white draws
# more current than its supply may give), a rainbow, a walk along it, and off.
STRIP_TRIES = [
    ("#800000", "Red"), ("#008000", "Green"), ("#000080", "Blue"), ("#806000", "Gold"), ("#808080", "White"),
    ("rainbow", "Rainbow, moving"),
    ("walk", "Walk: the first LED red, one white LED walking along: checks its length and direction"),
    ("off", "Off"),
]

# How the page draws each kind: a Blinkin's pattern, LED-by-LED colors, an on/off switch, a camera's mode.
STYLE = {"BLINKIN": "blinkin", "STRIP": "strip", "CONNECTORX": "strip", "PDH": "switch", "LIMELIGHT": "camera"}
# What each kind calls itself on the page.
LABEL = {"BLINKIN": "Blinkin", "STRIP": "LED strip", "CONNECTORX": "Lumyn ConnectorX", "PDH": "PDH switchable channel",
         "LIMELIGHT": "Limelight LEDs"}
# A PDH switchable channel's tries (LedDevice.Switch), and a Limelight's (LedDevice.Limelight).
SWITCH_TRIES = [("on", "On"), ("off", "Off")]
CAMERA_MODES = {"pipeline": "Its pipeline's own setting", "off": "Off", "blink": "Blinking", "on": "On"}
CAMERA_TRIES = [("on", "On"), ("blink", "Blinking"), ("off", "Off"), ("pipeline", "Its pipeline's own setting")]


def _colors(kind, name):
    if kind == "Solid color":
        return [NAMED.get(name, "#808080")]
    if kind == "Color 1":
        return [COLOR1, "#000000"] if "Black" in name else [COLOR1]
    if kind == "Color 2":
        return [COLOR2, "#000000"] if "Black" in name else [COLOR2]
    if kind == "Color 1 and 2":
        return [COLOR1, COLOR2]
    for pal, cols in PALETTES.items():
        if pal + " Palette" in name:
            return cols
    if name.startswith(("Rainbow", "Confetti")):
        return PALETTES["Rainbow"]
    if name.startswith("Fire"):
        return ["#8b0000", "#ff4500", "#ffa500", "#ffd700"]
    word = name.split(", ")[-1]
    return [NAMED.get(word, "#808080")]


def _motion(name):
    return next((m for start, m in MOTION if name.startswith(start)), "still")


def blinkin_patterns():
    """Every Blinkin pattern: ``[{"number", "value", "type", "name", "colors", "motion"}]``."""
    return [{"number": i + 1, "value": f"{v:.2f}", "type": kind, "name": name,
             "colors": _colors(kind, name), "motion": _motion(name)}
            for i, (v, kind, name) in enumerate(BLINKIN)]


_BY_NUMBER = {p["number"]: p for p in blinkin_patterns()}


def blinkin(value):
    """A SPARK value the code set, as the pattern it picks: the table's entry plus ``between`` when
    the value sits off the table (the Blinkin takes the nearest pulse width), or None when unset."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    number = min(100, max(1, int(math.floor((v + 1.01) / 0.02 + 0.5))))
    p = dict(_BY_NUMBER[number])
    if abs(v * 100 - round(float(p["value"]) * 100)) > 0.5 + 1e-9:
        p["between"] = True
    return p


def strip_colors(hexes):
    """``rrggbb`` an LED as ``["#rrggbb", ...]``; anything not hex is skipped."""
    s = str(hexes or "")
    out = []
    for i in range(0, len(s) - 5, 6):
        h = s[i:i + 6]
        try:
            int(h, 16)
        except ValueError:
            continue
        out.append("#" + h.lower())
    return out


def reported(text):
    """What a device says back about itself (``ok|words`` / ``bad|words``) as ``{"ok", "text"}``, or
    None when it says nothing (a Blinkin, a strip, robot code older than the topic)."""
    s = str(text or "")
    if not s:
        return None
    state, _, words = s.partition("|")
    if state not in ("ok", "bad"):
        return {"ok": True, "text": s}
    return {"ok": state == "ok", "text": words}


def describe(raw):
    """The robot's LED devices (RobotLink.leds) as the page draws them: each with what the code
    asks for and what it is sent now, named (a Blinkin), as colors (a strip), on or off (a PDH
    switch) or a mode (a camera), what it says back about itself, and the seconds left of a try."""
    out = []
    for d in raw or []:
        kind = d.get("kind", "")
        style = STYLE.get(kind, "text")
        e = {"name": d.get("name", ""), "kind": kind, "style": style, "label": LABEL.get(kind, kind),
             "info": d.get("info", ""), "try_left": d.get("try_left") or 0,
             "reported": reported(d.get("reported", ""))}
        for key in ("code", "shown"):
            text = d.get(key, "")
            if style == "blinkin":
                e[key] = {"text": text, "pattern": blinkin(text)}
            elif style == "strip":
                e[key] = {"text": "", "colors": strip_colors(text)}
            elif style == "camera":
                e[key] = {"text": text, "words": CAMERA_MODES.get(text, "")}
            else:
                e[key] = {"text": text}
        out.append(e)
    return out


def patterns():
    """What "Try a pattern" offers each kind."""
    pick = lambda tries: [{"pattern": p, "label": label} for p, label in tries]
    return {"blinkin": blinkin_patterns(), "strip": pick(STRIP_TRIES), "switch": pick(SWITCH_TRIES),
            "camera": pick(CAMERA_TRIES), "max_s": C.LEDS_MAX_TRY_S, "default_s": DEFAULT_TRY_S}
