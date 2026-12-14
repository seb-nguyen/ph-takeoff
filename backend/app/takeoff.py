"""Wall lengths/areas and openings from the drawing (API_CONTRACT.md 3.2)."""
import math
from collections import defaultdict
from dataclasses import dataclass, field

from .dxf_reader import Polyline
from .models import Settings

Point = tuple[float, float]

# Drawn wall thickness often includes plaster/finish, so an end cap can be a
# bit longer than the CHB itself.
END_CAP_SLACK_M = 0.05
# Openings of one kind whose widths are this close are one type in the
# schedule (D1, W2...): frames and drawing noise make a 0.90 door measure 0.89-0.92.
TYPE_TOLERANCE_M = 0.03


@dataclass
class Opening:
    layer: str
    kind: str  # "door" | "window"
    width_m: float
    height_m: float
    center: Point
    wall_layer: str | None
    span: tuple[Point, Point] | None = None  # the gap on the wall's centreline
    thickness: float | None = None  # wall thickness at the opening
    mark: str | None = None  # its type in the schedule: D1, W2...

    @property
    def area_m2(self) -> float:
        return self.width_m * self.height_m


@dataclass
class OpeningType:
    """One row of the door and window schedule."""
    mark: str
    kind: str
    width_m: float  # mean width of its openings
    height_m: float
    count: int
    area_m2: float  # all its openings together


@dataclass
class Column:
    """A reinforced concrete column: one shape on a column layer."""
    layer: str
    shape: str  # "rect" | "round"
    width_m: float  # the longer side; a round column's diameter
    depth_m: float  # the shorter side; equal to width_m when round
    center: Point
    angle_deg: float  # direction of its width, from the drawing's x axis (0 when round)
    height_m: float
    mark: str | None = None  # its type in the column schedule: C1, C2...

    @property
    def section_m2(self) -> float:
        return math.pi / 4 * self.width_m ** 2 if self.shape == "round" else self.width_m * self.depth_m

    @property
    def volume_m3(self) -> float:
        return self.section_m2 * self.height_m


@dataclass
class ColumnType:
    """One row of the column schedule."""
    mark: str
    shape: str
    width_m: float  # mean of its columns
    depth_m: float
    height_m: float
    count: int
    volume_m3: float  # all its columns together


@dataclass
class WallResult:
    layer: str
    chb_size: str
    drawn_length_m: float
    gross_length_m: float
    height_m: float
    gross_area_m2: float
    openings_area_m2: float
    net_area_m2: float
    footing: bool = True  # a footing runs under this layer's walls
    wall_mode: str = "double_line"  # how this layer was measured


@dataclass
class Takeoff:
    walls: list[WallResult]
    openings: list[Opening]
    warnings: list[str]
    opening_types: list[OpeningType] = field(default_factory=list)
    # Wall layer -> the drawing style its geometry shows ("double_line" | "centerline"), None if unclear.
    detected_wall_modes: dict[str, str | None] = field(default_factory=dict)
    columns: list[Column] = field(default_factory=list)
    column_types: list[ColumnType] = field(default_factory=list)


def polyline_length(p: Polyline) -> float:
    return sum(math.dist(a, b) for a, b in _segments(p))


def cluster_openings(polylines: list[Polyline], tol_m: float) -> list[tuple[float, Point]]:
    """Group polylines whose bounding boxes are within tol_m of each other
    (transitively), e.g. a door leaf and its swing arc, into one opening.
    Returns (width, centre) per opening: the longer side and the centre of the
    group's bounding box, in order of each group's first polyline."""
    return [(max(x1 - x0, y1 - y0), ((x0 + x1) / 2, (y0 + y1) / 2))
            for x0, y0, x1, y1 in _cluster_boxes(polylines, tol_m)]


def _cluster_boxes(polylines: list[Polyline], tol_m: float) -> list[tuple[float, float, float, float]]:
    """Bounding box of each opening (see cluster_openings)."""
    return [_bbox(points) for points in _clusters(polylines, tol_m)]


def _clusters(polylines: list[Polyline], tol_m: float) -> list[list[Point]]:
    """The points of each opening (see cluster_openings)."""
    boxes = [_bbox(p.points) for p in polylines]
    parent = list(range(len(boxes)))  # union-find forest

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # Sweep in order of min x: once a box starts more than tol_m to the right
    # of box i, no later box can be close to i, so stop comparing.
    order = sorted(range(len(boxes)), key=lambda i: boxes[i][0])
    for k, i in enumerate(order):
        for j in order[k + 1 :]:
            if boxes[j][0] - boxes[i][2] > tol_m + 1e-9:  # same epsilon as the test below
                break
            dx = max(boxes[j][0] - boxes[i][2], boxes[i][0] - boxes[j][2], 0.0)
            dy = max(boxes[j][1] - boxes[i][3], boxes[i][1] - boxes[j][3], 0.0)
            if math.hypot(dx, dy) <= tol_m + 1e-9:  # epsilon: a gap of exactly tol_m counts
                parent[root(i)] = root(j)

    groups: dict[int, list[Point]] = defaultdict(list)
    for i, p in enumerate(polylines):
        groups[root(i)].extend(p.points)
    return list(groups.values())


def compute_takeoff(polylines: list[Polyline], settings: Settings, factors: dict) -> Takeoff:
    if r := settings.region:
        # Bounding-box centre, not fully inside: a wall poking past the box edge still counts,
        # a stray line reaching in from a neighbouring view doesn't.
        boxes = [(p, _bbox(p.points)) for p in polylines]
        polylines = [p for p, (x0, y0, x1, y1) in boxes
                     if r.min_x <= (x0 + x1) / 2 <= r.max_x and r.min_y <= (y0 + y1) / 2 <= r.max_y]
    by_layer: dict[str, list[Polyline]] = defaultdict(list)
    for p in polylines:
        by_layer[p.layer].append(p)

    warnings = [
        f"Layer '{sel.layer}' was not found {'inside the selected area' if settings.region else 'in the drawing'}."
        for sel in [*settings.wall_layers, *settings.opening_layers, *settings.column_layers]
        if sel.layer not in by_layer
    ]
    if settings.region and settings.wall_layers and not any(sel.layer in by_layer for sel in settings.wall_layers):
        warnings.append("No wall lines inside the selected area.")
    if not settings.wall_layers:
        warnings.append("No wall layers selected: no wall quantities were computed.")
    if not settings.opening_layers:
        warnings.append("No opening layers selected: openings were not subtracted.")
    if polylines:
        x0, y0, x1, y1 = _bbox([pt for p in polylines for pt in p.points])
        size = max(x1 - x0, y1 - y0)
        if not 2 <= size <= 300:  # a wrong $INSUNITS (e.g. inches on a mm drawing) scales everything
            warnings.append(f"The drawing is {size:,.1f} m across. If that's not right, set the drawing units.")

    # Each opening goes to the wall layer with the segment nearest its bounding
    # box. Not its centre: a door's centre sits half a swing inside the room,
    # often closer to a partition than to its own wall, whose faces stop at
    # the jambs on the box's edge. Ties (to the mm) go to the nearest centre.
    wall_segments = [
        (sel.layer, seg)
        for sel in settings.wall_layers
        for p in by_layer.get(sel.layer, [])
        for seg in _segments(p)
    ]
    chb_thickness = {sel.layer: factors["chb"]["sizes"][sel.chb_size]["thickness_m"] for sel in settings.wall_layers}
    wall_height = {sel.layer: sel.height_m or settings.wall_height_m for sel in settings.wall_layers}
    tol = factors["openings"]["cluster_tolerance_m"]
    openings = []
    for sel in settings.opening_layers:
        for points in _clusters(by_layer.get(sel.layer, []), tol):
            box = x0, y0, x1, y1 = _bbox(points)
            center = ((x0 + x1) / 2, (y0 + y1) / 2)
            nearest = min(wall_segments, default=None, key=lambda ws: (
                round(_box_distance(box, *ws[1]), 3), _distance_to_segment(center, *ws[1])))
            wall_layer = nearest[0] if nearest else None  # None: no wall layer to subtract from
            span = thickness = None
            # The longer side of the box: right for any opening in a horizontal or vertical wall,
            # even where the only wall line touching it is the one across its end (a closet's bifold door).
            width = max(x1 - x0, y1 - y0)
            if nearest:
                ref = _wall_direction(box, nearest, wall_segments)
                along_width, span, thickness = _span(points, (wall_layer, ref), wall_segments, chb_thickness[wall_layer])
                if _is_diagonal(ref):  # the box of an opening in a diagonal wall overstates it
                    width = along_width
            # An opening can't be taller than the wall it is in.
            height = min(_opening_height(sel.kind, width, settings), wall_height.get(wall_layer, settings.wall_height_m))
            openings.append(Opening(sel.layer, sel.kind, width, height, center, wall_layer, span, thickness))

    mode_of = {sel.layer: sel.wall_mode or settings.wall_mode for sel in settings.wall_layers}
    detected = {sel.layer: detect_wall_mode(by_layer.get(sel.layer, [])) for sel in settings.wall_layers}
    for layer, mode in detected.items():
        if mode and mode != mode_of[layer]:
            effect = "half" if mode == "centerline" else "double"
            warnings.append(f"Layer '{layer}' looks drawn {MODE_WORDS[mode]}, but is measured {MODE_WORDS[mode_of[layer]]}: "
                            f"its walls may be counted at {effect} their length. Check its drawing style.")

    walls = []
    for sel in settings.wall_layers:
        height = wall_height[sel.layer]
        layer_polys = by_layer.get(sel.layer, [])
        if mode_of[sel.layer] == "double_line":
            # Both faces are drawn; half the total is the centreline length.
            # End caps (jambs, wall ends) are not wall length, so leave them out.
            cap_m = factors["chb"]["sizes"][sel.chb_size]["thickness_m"] + END_CAP_SLACK_M
            drawn = _face_length(layer_polys, cap_m) / 2
        else:
            drawn = sum(polyline_length(p) for p in layer_polys)
        own = [o for o in openings if o.wall_layer == sel.layer]
        gross_length = drawn
        if settings.openings_break_walls:
            # Wall lines stop at openings: add the gaps back so the wall above a
            # door / below a window is counted before the opening is subtracted.
            gross_length += sum(o.width_m for o in own)
        gross_area = gross_length * height
        openings_area = sum(o.area_m2 for o in own)
        walls.append(WallResult(
            sel.layer, sel.chb_size, drawn, gross_length, height,
            gross_area, openings_area, max(gross_area - openings_area, 0.0), sel.footing, mode_of[sel.layer],
        ))
    columns = []
    column_height = settings.column_height_m or settings.wall_height_m
    for sel in settings.column_layers:
        found, skipped = find_columns(by_layer.get(sel.layer, []), factors["columns"])
        columns += [Column(sel.layer, *shape, column_height) for shape in found]
        if skipped:
            c = factors["columns"]
            warnings.append(f"Layer '{sel.layer}': {skipped} shape{'s' if skipped > 1 else ''} not counted as "
                            f"column{'s' if skipped > 1 else ''} (under {c['min_size_m']:.2f} m or over "
                            f"{c['max_size_m']:.2f} m across).")
    return Takeoff(walls, openings, warnings, opening_schedule(openings), detected,
                   columns, column_schedule(columns))


def find_columns(polylines: list[Polyline], c: dict) -> tuple[list[tuple], int]:
    """The columns on a column layer: shapes that touch (a column's outline and
    its hatch or cross lines) are one column. Each is measured in its own
    direction (the box of least area over its segments' directions), so a
    column turned on the plan keeps its size; a round one is a near-square
    whose outline fills about pi/4 of its box. Returns (shape, width, depth,
    centre, angle) per column, and how many shapes were too small or too
    large to be columns (tags, grid bubbles, outlines). Lines longer than
    max_size_m (grid lines on the layer) are dropped before grouping, so they
    can't join columns into one."""
    lo, hi = c["min_size_m"], c["max_size_m"]
    small_enough = [p for p in polylines if max(_extent(p.points)) <= hi + 1e-9]
    skipped = len(polylines) - len(small_enough)
    found = []
    for points in _clusters(small_enough, 0.005):
        segs = [s for s in zip(points, points[1:]) if math.dist(*s) > 1e-6]
        best = None
        for a, b in segs[:200] or [((0, 0), (1, 0))]:
            angle = math.atan2(b[1] - a[1], b[0] - a[0])
            ux, uy = math.cos(angle), math.sin(angle)
            us = [x * ux + y * uy for x, y in points]
            vs = [-x * uy + y * ux for x, y in points]
            box = (max(us) - min(us), max(vs) - min(vs))
            if best is None or box[0] * box[1] < best[0] * best[1] - 1e-9:
                mid_u, mid_v = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
                best = (*box, angle, (mid_u * ux - mid_v * uy, mid_u * uy + mid_v * ux))
        w, d, angle, center = best
        if w < d:
            w, d, angle = d, w, angle + math.pi / 2
        if d < lo - 1e-9:
            skipped += 1
            continue
        outline = max((p for p in small_enough if p.closed and set(p.points) <= set(points)),
                      key=lambda p: abs(_area(p.points)), default=None)
        round_ = (outline is not None and w - d <= 0.05 * w
                  and 0.70 <= abs(_area(outline.points)) / (w * d) <= 0.85)
        if round_:
            found.append(("round", w, w, center, 0.0))
        else:
            deg = math.degrees(angle) % 180
            found.append(("rect", w, d, center, 0.0 if math.isclose(deg, 180, abs_tol=1e-6) else round(deg, 3)))
    return found, skipped


def column_schedule(columns: list[Column]) -> list[ColumnType]:
    """The column schedule: columns of one shape whose sides are within
    TYPE_TOLERANCE_M of the largest in their group are one type. Marks run
    C1, C2... largest first. Sets each column's mark."""
    groups: list[list[Column]] = []
    for col in sorted(columns, key=lambda c: (-c.section_m2, -c.width_m)):
        group = next((g for g in groups if g[0].shape == col.shape
                      and g[0].width_m - col.width_m <= TYPE_TOLERANCE_M + 1e-9
                      and abs(g[0].depth_m - col.depth_m) <= TYPE_TOLERANCE_M + 1e-9), None)
        if group:
            group.append(col)
        else:
            groups.append([col])
    types = []
    for n, group in enumerate(groups, start=1):
        for col in group:
            col.mark = f"C{n}"
        types.append(ColumnType(f"C{n}", group[0].shape, sum(c.width_m for c in group) / len(group),
                                sum(c.depth_m for c in group) / len(group), group[0].height_m,
                                len(group), sum(c.volume_m3 for c in group)))
    return types


def _extent(points: list[Point]) -> tuple[float, float]:
    x0, y0, x1, y1 = _bbox(points)
    return x1 - x0, y1 - y0


def _area(points: list[Point]) -> float:
    """Signed area of a closed outline (shoelace)."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


MODE_WORDS = {"double_line": "with both faces (double line)", "centerline": "as centerlines"}


def detect_wall_mode(polylines: list[Polyline]) -> str | None:
    """Whether a wall layer is drawn with both faces or as centerlines, from its
    geometry: the share of its length (segments of 0.25 m or more) that has a
    parallel line 5-40 cm away running alongside it, i.e. the wall's other
    face. Mostly paired: double line; mostly alone: centerlines; in between,
    or too little to judge: None."""
    segs = [s for p in polylines for s in _segments(p) if math.dist(*s) >= 0.25]
    total = sum(math.dist(*s) for s in segs)
    if total < 2.0:
        return None
    # Each segment is filed under every 0.5 m grid cell its box covers, so a
    # segment's partner is found by looking near its midpoint only.
    cell = 0.5
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, (a, b) in enumerate(segs):
        for gx in range(math.floor(min(a[0], b[0]) / cell) - 1, math.floor(max(a[0], b[0]) / cell) + 2):
            for gy in range(math.floor(min(a[1], b[1]) / cell) - 1, math.floor(max(a[1], b[1]) / cell) + 2):
                grid[gx, gy].append(i)
    paired = 0.0
    for i, (a, b) in enumerate(segs):
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        for j in grid[math.floor(mid[0] / cell), math.floor(mid[1] / cell)]:
            c, d = segs[j]
            if j != i and _abs_cos((a, b), (c, d)) > 0.995 and 0.05 <= _distance_to_segment(mid, c, d) <= 0.40 \
                    and _alongside(mid, c, d):
                paired += math.dist(a, b)
                break
    share = paired / total
    return "double_line" if share >= 0.6 else "centerline" if share <= 0.2 else None


def _alongside(p: Point, a: Point, b: Point) -> bool:
    """p projects onto the segment a-b itself, not past its ends."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1)
    return 0.0 <= t <= 1.0


def _opening_height(kind: str, width: float, settings: Settings) -> float:
    """The height set for this opening's type (the nearest listed width within
    TYPE_TOLERANCE_M), else the door / window height."""
    listed = [h for h in settings.opening_heights
              if h.kind == kind and abs(h.width_m - width) <= TYPE_TOLERANCE_M + 1e-9]
    if listed:
        return min(listed, key=lambda h: abs(h.width_m - width)).height_m
    return settings.door_height_m if kind == "door" else settings.window_height_m


def opening_schedule(openings: list[Opening]) -> list[OpeningType]:
    """The door and window schedule: openings of one kind and height whose widths
    are within TYPE_TOLERANCE_M of the widest in their group are one type.
    Marks run D1, D2... then W1, W2..., widest first. Sets each opening's mark."""
    types = []
    for kind, letter in (("door", "D"), ("window", "W")):
        groups: list[list[Opening]] = []
        for o in sorted((o for o in openings if o.kind == kind), key=lambda o: (-o.width_m, -o.height_m)):
            group = next((g for g in groups if g[0].width_m - o.width_m <= TYPE_TOLERANCE_M + 1e-9
                          and math.isclose(g[0].height_m, o.height_m)), None)
            if group:
                group.append(o)
            else:
                groups.append([o])
        for n, group in enumerate(groups, start=1):
            mark = f"{letter}{n}"
            for o in group:
                o.mark = mark
            types.append(OpeningType(mark, kind, sum(o.width_m for o in group) / len(group), group[0].height_m,
                                     len(group), sum(o.area_m2 for o in group)))
    return types


def _is_diagonal(seg: tuple[Point, Point]) -> bool:
    """More than 2 degrees off both drawing axes."""
    (a, b) = seg
    length = math.dist(a, b)
    return bool(length) and min(abs(b[0] - a[0]), abs(b[1] - a[1])) / length > math.sin(math.radians(2))


def _wall_direction(box, nearest, wall_segments) -> tuple[Point, Point]:
    """The segment that gives the wall's direction at an opening. The nearest
    segment can be a jamb's end cap, square to the wall; so of the layer's
    segments touching the opening (within 5 cm of the nearest), take the
    direction with the most length (the faces stopped at the jambs) and its
    longest segment."""
    layer, seg = nearest
    reach = _box_distance(box, *seg) + 0.05
    touching = [s for other, s in wall_segments
                if other == layer and math.dist(*s) > 0 and _box_distance(box, *s) <= reach]
    if not touching:
        return seg

    def weight(s):
        return sum(math.dist(*t) for t in touching if _abs_cos(s, t) > 0.99), math.dist(*s)
    return max(touching, key=weight)


def _span(points: list[Point], nearest, wall_segments, chb_m: float) -> tuple[float, tuple[Point, Point] | None, float | None]:
    """The opening's width measured along its wall, its gap on the wall's
    centreline, and the wall's thickness there. The width is the extent of
    the opening's points along the wall, true in a diagonal wall too (a door's
    swing projects onto its width). The faces are the
    layer's segments parallel to the given one, within a wall thickness of it
    and alongside the opening (1 m either way, so faces stopped at the jambs
    still count)."""
    layer, (a, b) = nearest
    length = math.dist(a, b)
    if not length:  # a repeated vertex has no direction
        x0, y0, x1, y1 = _bbox(points)
        return max(x1 - x0, y1 - y0), None, None
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    nx, ny = -uy, ux
    along = [(x - a[0]) * ux + (y - a[1]) * uy for x, y in points]
    tmin, tmax = min(along), max(along)
    offsets = [0.0]
    for other, (c, d) in wall_segments:
        if other != layer or _abs_cos((a, b), (c, d)) <= 0.99:
            continue
        off = (c[0] - a[0]) * nx + (c[1] - a[1]) * ny
        tc, td = ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in (c, d))
        if abs(off) <= chb_m + END_CAP_SLACK_M and min(tc, td) <= tmax + 1.0 and max(tc, td) >= tmin - 1.0:
            offsets.append(off)
    if max(offsets) - min(offsets) < 0.01:  # centreline mode, or only one face drawn
        mid, thickness = 0.0, chb_m
    else:
        mid, thickness = (min(offsets) + max(offsets)) / 2, max(offsets) - min(offsets)
    ends = tuple((a[0] + t * ux + mid * nx, a[1] + t * uy + mid * ny) for t in (tmin, tmax))
    return tmax - tmin, ends, thickness


def _face_length(polylines: list[Polyline], cap_m: float) -> float:
    """Total length of a double-line wall layer without its end caps.

    An end cap is a segment no longer than cap_m that meets other segments of
    the layer only at right angles: the line drawn across the wall at a
    door/window jamb or a wall end. Counted, each opening would add a wall
    thickness. Chords of a curved wall are short too, but run in line with the
    chords they meet, so they are kept; so is a short line touching nothing.
    Neighbours are found across the whole layer, as exploded drawings have
    every segment as a separate LINE.
    """
    segs = [s for p in polylines for s in _segments(p)]
    # shortcut: endpoints are matched after rounding to 1 mm, so two ends 0.4 mm apart can straddle a
    # rounding boundary and miss each other; snap with a spatial grid if sloppy drawings show up.
    at: dict[Point, list[int]] = defaultdict(list)
    for i, (a, b) in enumerate(segs):
        at[_mm(a)].append(i)
        at[_mm(b)].append(i)
    total = 0.0
    for i, (a, b) in enumerate(segs):
        length = math.dist(a, b)
        if length <= cap_m + 1e-6:  # 1e-6: a 150 mm cap on a 100 + 50 mm limit is still a cap
            neighbours = {j for end in (a, b) for j in at[_mm(end)] if j != i}
            if neighbours and all(_abs_cos(segs[i], segs[j]) < 0.5 for j in neighbours):
                continue
        total += length
    return total


def _mm(p: Point) -> Point:
    return round(p[0], 3), round(p[1], 3)


def _abs_cos(s: tuple[Point, Point], t: tuple[Point, Point]) -> float:
    """|cos| of the angle between two segments: 1 = parallel, 0 = square."""
    (a, b), (c, d) = s, t
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    norm = math.hypot(ux, uy) * math.hypot(vx, vy)
    return abs(ux * vx + uy * vy) / norm if norm else 0.0


def _segments(p: Polyline) -> list[tuple[Point, Point]]:
    points = p.points + p.points[:1] if p.closed else p.points
    return list(zip(points, points[1:]))


def _bbox(points: list[Point]) -> tuple[float, float, float, float]:
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def _box_distance(box: tuple[float, float, float, float], a: Point, b: Point) -> float:
    """Distance between a bounding box and a segment: the closest of the
    segment's ends to the box, or of the box's corners to the segment."""
    # shortcut: a segment crossing the box with both ends outside isn't 0; fine for walls, which end at jambs.
    x0, y0, x1, y1 = box
    ends = min(math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) for x, y in (a, b))
    corners = min(_distance_to_segment(c, a, b) for c in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)))
    return min(ends, corners)


def _distance_to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    # Projection of p onto the segment, clamped to its ends (`or 1`: zero-length segment).
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1)
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
