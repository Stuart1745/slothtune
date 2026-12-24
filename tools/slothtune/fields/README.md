# Official field layouts

Copied unchanged from WPILib 2026.2.1 (`edu.wpi.first.apriltag` in `apriltag-java-2026.2.1.jar`,
BSD license), so the field survey and its tests work without a WPILib install. Replace them when
WPILib publishes a corrected layout; the robot code itself always loads WPILib's own copy.

# Practice field files (`<year>-<game>.practice.json`, decision 329)

The practice field camera (Calibrate: Practice field camera) needs two things per season that no layout
gives: **floor marks** (points on the floor whose field position is known, where a floor target's
crosshair goes) and **elements** (the field's structures, each with its game tags and where its printed
marker sheet goes). They are data, one file per season, named like the layouts but ending
`.practice.json` so the field survey never reads one as a layout. Meters and degrees, WPILib's field
frame: x from the blue wall toward the red wall, y to the blue drivers' left.

- `frame` (decision 388): `"corner"` (left out: the same), zero at the blue corner and +x toward red, or
  `"center"`, zero at the middle of the field and +x toward blue, which is what a 2027 manual or WPILib
  file uses. `"center"` also needs `"field": {"length", "width"}` in meters. Write the numbers as the
  manual gives them and say which: the tool turns them (`fieldframe.py`).
- `marks`: `{"id", "alliance": "blue" | "red" | "both", "name", "x", "y", "how"}`. Prefer real tape
  crossings from the game manual's field drawings; a point measured from two walls works too.
- `lines` (decision 387): the tape on the carpet, `{"id", "alliance", "name", "color", "x0", "y0", "x1", "y1",
  "width", "how", "source"}`: the middle of the tape from end to end, its width in meters, and the manual
  section its numbers come from. The manual often gives a zone that includes its line: then the tape's far
  edge is at that number, and its middle half a width nearer.
- `elements`: `{"id", "alliance", "name", "tags": [...], "front_tag", "box": [x0, x1, y0, y1], "markers": [...]}`.
  The element's place comes from its tags in the layout the robot loads (the middle of the box round
  them, facing the way `front_tag` faces), so welded and AndyMark fields each get their own. An element
  with no tags gives `"pose": {"x", "y", "yaw_deg"}` instead. `box` (its own frame) is for drawing only.
- each marker: `{"id" (140-199, each its own), "x", "y", "yaw_deg", "z", "where"}` in the element's own
  frame: where the sheet's cut edge goes, and which way the sheet's words face (away from the element).
  `where` is printed on the sheet. `z` is 0 on the floor, or the height of a top the sheet lies on.
- `checked`: false until a person has checked every mark and marker against the game manual; `note`
  says what is left to check (the page shows it).

**2027:** after kickoff (January 2027), copy `2026-rebuilt.practice.json` to `2027-<game>.practice.json`,
load the season's layout on the Field map, and fill in the tape lines, the marks (tape crossings in the manual's field
drawings), each element's tags, front tag, box and marker places. `pfcam.check_season` (and the tests)
say what is missing.
