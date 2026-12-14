"""Wall lengths/areas and openings from the drawing (API_CONTRACT.md 3.2)."""
import math
from collections import defaultdict
from dataclasses import dataclass

from .dxf_reader import Polyline
from .models import Settings

Point = tuple[float, float]

# Drawn wall thickness often includes plaster/finish, so an end cap can be a
# bit longer than the CHB itself.
END_CAP_SLACK_M = 0.05


@dataclass
class Opening:
    layer: str
    kind: str  # "door" | "window"
    width_m: float
    height_m: float
    center: Point
    wall_layer: str | None

    @property
    def area_m2(self) -> float:
        return self.width_m * self.height_m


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


@dataclass
class Takeoff:
    walls: list[WallResult]
    openings: list[Opening]
    warnings: list[str]


def polyline_length(p: Polyline) -> float:
    return sum(math.dist(a, b) for a, b in _segments(p))


def cluster_openings(polylines: list[Polyline], tol_m: float) -> list[tuple[float, Point]]:
    """Group polylines whose bounding boxes are within tol_m of each other
    (transitively), e.g. a door leaf and its swing arc, into one opening.
    Returns (width, centre) per opening: the longer side and the centre of the
    group's bounding box, in order of each group's first polyline."""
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
            if boxes[j][0] - boxes[i][2] > tol_m:
                break
            dx = max(boxes[j][0] - boxes[i][2], boxes[i][0] - boxes[j][2], 0.0)
            dy = max(boxes[j][1] - boxes[i][3], boxes[i][1] - boxes[j][3], 0.0)
            if math.hypot(dx, dy) <= tol_m + 1e-9:  # epsilon: a gap of exactly tol_m counts
                parent[root(i)] = root(j)

    groups: dict[int, list[Point]] = defaultdict(list)
    for i, p in enumerate(polylines):
        groups[root(i)].extend(p.points)
    result = []
    for points in groups.values():
        x0, y0, x1, y1 = _bbox(points)
        result.append((max(x1 - x0, y1 - y0), ((x0 + x1) / 2, (y0 + y1) / 2)))
    return result


def compute_takeoff(polylines: list[Polyline], settings: Settings, factors: dict) -> Takeoff:
    by_layer: dict[str, list[Polyline]] = defaultdict(list)
    for p in polylines:
        by_layer[p.layer].append(p)

    warnings = [
        f"Layer '{sel.layer}' was not found in the drawing."
        for sel in [*settings.wall_layers, *settings.opening_layers]
        if sel.layer not in by_layer
    ]
    if not settings.wall_layers:
        warnings.append("No wall layers selected: no wall quantities were computed.")
    if not settings.opening_layers:
        warnings.append("No opening layers selected: openings were not subtracted.")

    # Each opening goes to the wall layer whose nearest segment is closest to its centre.
    wall_segments = [
        (sel.layer, seg)
        for sel in settings.wall_layers
        for p in by_layer.get(sel.layer, [])
        for seg in _segments(p)
    ]
    tol = factors["openings"]["cluster_tolerance_m"]
    openings = []
    for sel in settings.opening_layers:
        height = settings.door_height_m if sel.kind == "door" else settings.window_height_m
        height = min(height, settings.wall_height_m)  # an opening can't be taller than its wall
        for width, center in cluster_openings(by_layer.get(sel.layer, []), tol):
            nearest = min(wall_segments, key=lambda ws: _distance_to_segment(center, *ws[1]), default=None)
            wall_layer = nearest[0] if nearest else None  # None: no wall layer to subtract from
            openings.append(Opening(sel.layer, sel.kind, width, height, center, wall_layer))

    walls = []
    for sel in settings.wall_layers:
        layer_polys = by_layer.get(sel.layer, [])
        if settings.wall_mode == "double_line":
            # Both faces are drawn; half the total is the centreline length.
            # End caps (jambs, wall ends) are not wall length, so leave them out.
            cap_m = factors["chb"]["sizes"][sel.chb_size]["thickness_m"] + END_CAP_SLACK_M
            drawn = sum(_face_length(p, cap_m) for p in layer_polys) / 2
        else:
            drawn = sum(polyline_length(p) for p in layer_polys)
        own = [o for o in openings if o.wall_layer == sel.layer]
        gross_length = drawn
        if settings.openings_break_walls:
            # Wall lines stop at openings: add the gaps back so the wall above a
            # door / below a window is counted before the opening is subtracted.
            gross_length += sum(o.width_m for o in own)
        gross_area = gross_length * settings.wall_height_m
        openings_area = sum(o.area_m2 for o in own)
        walls.append(WallResult(
            sel.layer, sel.chb_size, drawn, gross_length, settings.wall_height_m,
            gross_area, openings_area, max(gross_area - openings_area, 0.0),
        ))
    return Takeoff(walls, openings, warnings)


def _face_length(p: Polyline, cap_m: float) -> float:
    """Length of a double-line wall polyline without its end caps.

    An end cap is a segment no longer than cap_m that is square to its
    neighbours (or has none): the line drawn across the wall at a door/window
    jamb or a wall end. Counted, each opening would add a wall thickness.
    Chords of a curved wall are short too, but nearly parallel to their
    neighbours, so they are kept.
    """
    segs = _segments(p)
    n = len(segs)
    total = 0.0
    for i, seg in enumerate(segs):
        length = math.dist(*seg)
        neighbours = [(i - 1) % n, (i + 1) % n] if p.closed else [j for j in (i - 1, i + 1) if 0 <= j < n]
        is_cap = length <= cap_m and all(_abs_cos(seg, segs[j]) < 0.5 for j in neighbours if j != i)
        if not is_cap:
            total += length
    return total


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


def _distance_to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    # Projection of p onto the segment, clamped to its ends (`or 1`: zero-length segment).
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1)
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
