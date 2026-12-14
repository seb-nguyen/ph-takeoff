"""Wall lengths, areas and openings (API_CONTRACT.md section 3.2).

Polylines are built by hand here (in metres, as read_dxf returns them), so
these tests don't depend on DXF parsing. Every expected number is worked out
in a comment next to it. Wall height is the default 3.0 m unless a test says
otherwise; door height 2.1 m, window height 1.2 m.
"""

import math

from pytest import approx

from app.dxf_reader import Polyline
from app.models import OpeningLayer, Region, Settings, WallLayer
from app.takeoff import cluster_openings, compute_takeoff, detect_wall_mode, polyline_length

TOL = 0.20  # factors["openings"]["cluster_tolerance_m"]


# --- helpers: geometry as the DXF reader would deliver it --------------------
def line(layer, *points, closed=False):
    return Polyline(layer=layer, points=[(float(x), float(y)) for x, y in points], closed=closed)


def door(layer, hinge, width, segments=12):
    """A door symbol: open leaf from the hinge along +y, and a flattened
    90-degree swing arc from the closed position (+x) to the open one.
    Together they fill a width x width square with its corner at the hinge."""
    hx, hy = hinge
    leaf = line(layer, (hx, hy), (hx, hy + width))
    arc = line(layer, *[
        (hx + width * math.cos(a), hy + width * math.sin(a))
        for a in (i * (math.pi / 2) / segments for i in range(segments + 1))
    ])
    return [leaf, arc]


def window(layer, a, b, thickness=0.15):
    """A window symbol: 3 parallel lines from a to b (an axis-aligned wall
    centreline), at both wall faces and in the middle."""
    (ax, ay), (bx, by) = a, b
    nx, ny = (0.0, 1.0) if ay == by else (1.0, 0.0)  # unit normal to the wall
    return [line(layer, (ax + nx * d, ay + ny * d), (bx + nx * d, by + ny * d))
            for d in (-thickness / 2, 0.0, thickness / 2)]


def settings(walls=(), openings=(), **kwargs):
    """Settings from (layer, chb_size) and (layer, kind) pairs."""
    return Settings(
        wall_layers=[WallLayer(layer=layer, chb_size=size) for layer, size in walls],
        opening_layers=[OpeningLayer(layer=layer, kind=kind) for layer, kind in openings],
        **kwargs,
    )


def wall_numbers(w):
    return (w.drawn_length_m, w.gross_length_m, w.gross_area_m2, w.openings_area_m2, w.net_area_m2)


# --- polyline_length ---------------------------------------------------------
def test_polyline_length_open():
    # (0,0) -> (3,0) -> (3,4): 3 + 4 = 7
    assert polyline_length(line("W", (0, 0), (3, 0), (3, 4))) == approx(7.0)


def test_polyline_length_closed_adds_segment_back_to_start():
    # 2 x 1 rectangle: open path 2 + 1 + 2 = 5; closed adds the last side (1): 6
    corners = [(0, 0), (2, 0), (2, 1), (0, 1)]
    assert polyline_length(line("W", *corners)) == approx(5.0)
    assert polyline_length(line("W", *corners, closed=True)) == approx(6.0)


def test_polyline_length_multi_segment_with_diagonals():
    # (0,0)->(3,4) = 5, (3,4)->(3,10) = 6, (3,10)->(-5,4) = sqrt(64 + 36) = 10: total 21
    assert polyline_length(line("W", (0, 0), (3, 4), (3, 10), (-5, 4))) == approx(21.0)


# --- wall mode ---------------------------------------------------------------
def test_double_line_halves_line_length_centerline_does_not(factors):
    # One 5 m wall drawn as its two faces 0.15 m apart: 10 m of line in total.
    faces = [line("W", (0, 0), (5, 0)), line("W", (0, 0.15), (5, 0.15))]

    w = compute_takeoff(faces, settings([("W", "6in")], wall_mode="double_line"), factors).walls[0]
    assert (w.layer, w.chb_size, w.height_m) == ("W", "6in", 3.0)
    # double_line: 10 / 2 = 5 m; gross area 5 x 3.0 = 15 m2; no openings
    assert wall_numbers(w) == approx((5.0, 5.0, 15.0, 0.0, 15.0))

    w = compute_takeoff(faces, settings([("W", "6in")], wall_mode="centerline"), factors).walls[0]
    # centerline: every line is a wall: 10 m; 10 x 3.0 = 30 m2
    assert wall_numbers(w) == approx((10.0, 10.0, 30.0, 0.0, 30.0))


def test_double_line_wall_with_door_gap(factors):
    # A 5 m wall, both faces stopped at a 0.9 m door from x = 2.0 to 2.9.
    polys = [
        line("W", (0, 0), (2, 0)), line("W", (2.9, 0), (5, 0)),
        line("W", (0, 0.15), (2, 0.15)), line("W", (2.9, 0.15), (5, 0.15)),
        *door("D", (2.0, 0.15), 0.9),
    ]
    s = settings([("W", "6in")], [("D", "door")], wall_mode="double_line")
    w = compute_takeoff(polys, s, factors).walls[0]
    # lines 2.0 + 2.1 + 2.0 + 2.1 = 8.2 -> drawn 4.1; gross 4.1 + 0.9 = 5.0; 5.0 x 3.0 = 15.0
    # door 0.9 x 2.1 = 1.89; net 15.0 - 1.89 = 13.11
    assert wall_numbers(w) == approx((4.1, 5.0, 15.0, 1.89, 13.11))


def test_double_line_ignores_jamb_and_end_cap_lines(factors):
    # Same wall, now with the 0.15 m lines architects draw across the wall at
    # both jambs and both wall ends. They are not wall length.
    faces = [
        line("W", (0, 0), (2, 0)), line("W", (2.9, 0), (5, 0)),
        line("W", (0, 0.15), (2, 0.15)), line("W", (2.9, 0.15), (5, 0.15)),
    ]
    caps = [line("W", (x, 0), (x, 0.15)) for x in (0, 2, 2.9, 5)]
    s = settings([("W", "6in")], [("D", "door")], wall_mode="double_line")
    w = compute_takeoff(faces + caps + door("D", (2.0, 0.15), 0.9), s, factors).walls[0]
    # caps dropped: 8.2 / 2 = 4.1 (counting them would give (8.2 + 0.6) / 2 = 4.4)
    assert wall_numbers(w) == approx((4.1, 5.0, 15.0, 1.89, 13.11))


def test_double_line_closed_wall_pieces_drop_their_short_sides(factors):
    # The wall drawn as two closed rectangles either side of the door gap.
    pieces = [
        line("W", (0, 0), (2, 0), (2, 0.15), (0, 0.15), closed=True),
        line("W", (2.9, 0), (5, 0), (5, 0.15), (2.9, 0.15), closed=True),
    ]
    w = compute_takeoff(pieces, settings([("W", "6in")], wall_mode="double_line"), factors).walls[0]
    # long sides only: (2 + 2 + 2.1 + 2.1) / 2 = 4.1
    assert w.drawn_length_m == approx(4.1)


def test_double_line_keeps_short_chords_of_a_curved_wall(factors):
    # A quarter-circle face, R = 2 m, flattened into 40 chords of ~0.079 m:
    # each is shorter than an end cap but runs in line with its neighbours.
    arc = line("W", *[(2 * math.cos(a), 2 * math.sin(a))
                      for a in (i * (math.pi / 2) / 40 for i in range(41))])
    w = compute_takeoff([arc], settings([("W", "4in")], wall_mode="double_line"), factors).walls[0]
    assert w.drawn_length_m == approx(polyline_length(arc) / 2)


# --- cluster_openings ----------------------------------------------------------
def test_cluster_door_leaf_and_arc_is_one_opening():
    clusters = cluster_openings(door("D", (1.0, 2.0), 0.9), TOL)
    assert len(clusters) == 1
    width, centre = clusters[0]
    # leaf + arc fill the 0.9 x 0.9 square from the hinge (1.0, 2.0) to (1.9, 2.9)
    assert width == approx(0.9)
    assert centre == approx((1.45, 2.45))


def test_cluster_three_parallel_window_lines_is_one_opening():
    clusters = cluster_openings(window("G", (2.0, 0.0), (3.2, 0.0)), TOL)
    assert len(clusters) == 1
    width, centre = clusters[0]
    # bounding box 1.2 x 0.15: the width is the longer side
    assert width == approx(1.2)
    assert centre == approx((2.6, 0.0))


def test_cluster_window_in_vertical_wall():
    (width, centre), = cluster_openings(window("G", (5.0, 1.0), (5.0, 2.0)), TOL)
    # bounding box 0.15 x 1.0 -> width 1.0
    assert width == approx(1.0)
    assert centre == approx((5.0, 1.5))


def test_cluster_two_far_apart_openings_stay_separate():
    polys = door("D", (0.0, 0.0), 0.9) + door("D", (5.0, 0.0), 0.8)
    clusters = sorted(cluster_openings(polys, TOL), key=lambda c: c[1][0])
    assert [w for w, _ in clusters] == approx([0.9, 0.8])
    assert clusters[0][1] == approx((0.45, 0.45))
    assert clusters[1][1] == approx((5.4, 0.4))


def test_cluster_is_transitive():
    # Three 0.5 m pieces in a row with 0.15 m gaps: A-B and B-C are within
    # 0.2 m, A-C are 0.8 m apart, yet all three are one opening, x 0 to 1.8.
    polys = [line("G", (0, 0), (0.5, 0)), line("G", (0.65, 0), (1.15, 0)), line("G", (1.3, 0), (1.8, 0))]
    (width, centre), = cluster_openings(polys, TOL)
    assert width == approx(1.8)
    assert centre == approx((0.9, 0.0))


def test_cluster_hub_joins_pieces_that_dont_touch_each_other():
    # A hub line (0,0)-(1,0) with one piece 0.1 m above its left end and one
    # 0.1 m below its right end. The two pieces are 0.7 m apart, but both touch
    # the hub, so all three are one opening: bbox x 0..1, y -0.5..0.5.
    polys = [
        line("G", (0, 0), (1, 0)),
        line("G", (0.1, 0.1), (0.1, 0.5)),
        line("G", (0.8, -0.1), (1.0, -0.5)),
    ]
    (width, centre), = cluster_openings(polys, TOL)
    assert width == approx(1.0)
    assert centre == approx((0.5, 0.0))


def test_cluster_gap_larger_than_tolerance_splits():
    # Same three pieces with 0.3 m gaps (> 0.2): three separate openings of 0.5 m.
    polys = [line("G", (0, 0), (0.5, 0)), line("G", (0.8, 0), (1.3, 0)), line("G", (1.6, 0), (2.1, 0))]
    clusters = cluster_openings(polys, TOL)
    assert sorted(w for w, _ in clusters) == approx([0.5, 0.5, 0.5])


def test_cluster_nothing_gives_nothing():
    assert cluster_openings([], TOL) == []


# --- openings in compute_takeoff ----------------------------------------------
# A 6 m centreline wall with a 0.9 m door gap (x 2.0-2.9) and a 1.2 m window
# gap (x 3.5-4.7): line length 2.0 + 0.6 + 1.3 = 3.9 m.
WALL_WITH_GAPS = [line("W", (0, 0), (2, 0)), line("W", (2.9, 0), (3.5, 0)), line("W", (4.7, 0), (6, 0))]
OPENINGS = door("D", (2.0, 0.0), 0.9) + window("G", (3.5, 0.0), (4.7, 0.0))


def test_openings_break_walls_adds_widths_back(factors):
    s = settings([("W", "4in")], [("D", "door"), ("G", "window")], wall_mode="centerline")
    t = compute_takeoff(WALL_WITH_GAPS + OPENINGS, s, factors)
    # drawn 3.9; gross 3.9 + 0.9 + 1.2 = 6.0 (the full wall); 6.0 x 3.0 = 18.0
    # openings: door 0.9 x 2.1 = 1.89, window 1.2 x 1.2 = 1.44 -> 3.33; net 18.0 - 3.33 = 14.67
    assert wall_numbers(t.walls[0]) == approx((3.9, 6.0, 18.0, 3.33, 14.67))


def test_openings_break_walls_off_keeps_drawn_length(factors):
    s = settings([("W", "4in")], [("D", "door"), ("G", "window")], wall_mode="centerline",
                 openings_break_walls=False)
    t = compute_takeoff(WALL_WITH_GAPS + OPENINGS, s, factors)
    # gross = drawn = 3.9; 3.9 x 3.0 = 11.7; net 11.7 - 3.33 = 8.37
    assert wall_numbers(t.walls[0]) == approx((3.9, 3.9, 11.7, 3.33, 8.37))


def test_opening_fields(factors):
    s = settings([("W", "4in")], [("D", "door"), ("G", "window")], wall_mode="centerline")
    t = compute_takeoff(WALL_WITH_GAPS + OPENINGS, s, factors)
    by_kind = {o.kind: o for o in t.openings}
    assert set(by_kind) == {"door", "window"} and len(t.openings) == 2
    d, g = by_kind["door"], by_kind["window"]
    assert (d.layer, d.wall_layer, g.layer, g.wall_layer) == ("D", "W", "G", "W")
    assert (d.width_m, d.height_m, d.area_m2) == approx((0.9, 2.1, 1.89))  # 0.9 x 2.1
    assert (g.width_m, g.height_m, g.area_m2) == approx((1.2, 1.2, 1.44))  # 1.2 x 1.2
    assert d.center == approx((2.45, 0.45))
    assert g.center == approx((4.1, 0.0))


def test_opening_heights_come_from_settings(factors):
    s = settings([("W", "4in")], [("D", "door"), ("G", "window")], wall_mode="centerline",
                 door_height_m=2.4, window_height_m=1.5)
    t = compute_takeoff(WALL_WITH_GAPS + OPENINGS, s, factors)
    by_kind = {o.kind: o for o in t.openings}
    assert by_kind["door"].area_m2 == approx(2.16)    # 0.9 x 2.4
    assert by_kind["window"].area_m2 == approx(1.8)   # 1.2 x 1.5
    assert t.walls[0].openings_area_m2 == approx(3.96)


def test_opening_height_capped_at_wall_height(factors):
    s = settings([("W", "4in")], [("D", "door"), ("G", "window")], wall_mode="centerline",
                 wall_height_m=2.0)
    t = compute_takeoff(WALL_WITH_GAPS + OPENINGS, s, factors)
    by_kind = {o.kind: o for o in t.openings}
    # the 2.1 m door is capped at the 2.0 m wall: 0.9 x 2.0 = 1.8; the 1.2 m window fits
    assert by_kind["door"].height_m == approx(2.0)
    assert by_kind["door"].area_m2 == approx(1.8)
    assert by_kind["window"].height_m == approx(1.2)
    # gross 6.0 x 2.0 = 12.0; openings 1.8 + 1.44 = 3.24; net 8.76
    assert wall_numbers(t.walls[0]) == approx((3.9, 6.0, 12.0, 3.24, 8.76))


def test_each_opening_goes_to_the_wall_layer_with_the_nearest_segment(factors):
    polys = [
        line("EXT", (0, 0), (10, 0)),          # long wall; its END POINTS are far from the door
        line("INT", (6, 1), (6, 5)),           # its end point (6, 1) is nearer the door than EXT's
        line("FURN", (4.9, 0.4), (5.1, 0.4)),  # touching the door, but not a wall layer: ignored
        *door("D", (4.55, 0.0), 0.9),          # centre (5.0, 0.45)
        *window("G", (6.0, 5.5), (6.0, 6.7)),  # centre (6.0, 6.1)
    ]
    # Door centre (5.0, 0.45): 0.45 from the EXT segment (perpendicular foot (5, 0)),
    # sqrt(1.0^2 + 0.55^2) = 1.14 from INT -> EXT. (Nearest *vertex* would wrongly say INT.)
    # Window centre (6.0, 6.1): 1.1 from INT's end (6, 5), 6.1 from EXT -> INT.
    s = settings([("INT", "4in"), ("EXT", "6in")], [("D", "door"), ("G", "window")], wall_mode="centerline")
    t = compute_takeoff(polys, s, factors)

    assert {o.kind: o.wall_layer for o in t.openings} == {"door": "EXT", "window": "INT"}
    # walls come back in the order of the settings, not sorted
    assert [w.layer for w in t.walls] == ["INT", "EXT"]
    w_int, w_ext = t.walls
    # INT: drawn 4.0; gross 4.0 + 1.2 = 5.2; 5.2 x 3 = 15.6; window 1.44; net 14.16
    assert wall_numbers(w_int) == approx((4.0, 5.2, 15.6, 1.44, 14.16))
    # EXT: drawn 10.0; gross 10.0 + 0.9 = 10.9; 10.9 x 3 = 32.7; door 1.89; net 30.81
    assert wall_numbers(w_ext) == approx((10.0, 10.9, 32.7, 1.89, 30.81))


def test_net_area_is_never_negative(factors):
    # A 0.5 m stub of wall next to a 3 m window, gaps NOT added back:
    # gross 0.5 x 3.0 = 1.5 m2, window 3.0 x 1.2 = 3.6 m2 -> net max(1.5 - 3.6, 0) = 0
    polys = [line("W", (0, 0), (0.5, 0)), *window("G", (1.0, 0.0), (4.0, 0.0))]
    s = settings([("W", "4in")], [("G", "window")], wall_mode="centerline", openings_break_walls=False)
    w = compute_takeoff(polys, s, factors).walls[0]
    assert w.gross_area_m2 == approx(1.5)
    assert w.openings_area_m2 == approx(3.6)
    assert w.net_area_m2 == 0.0


# --- missing layers: warnings, not errors -------------------------------------
def test_missing_wall_layer_gives_zero_wall_and_warning(factors):
    polys = [line("W", (0, 0), (4, 0))]
    s = settings([("W", "4in"), ("GHOST", "6in")], wall_mode="centerline")
    t = compute_takeoff(polys, s, factors)
    assert [w.layer for w in t.walls] == ["W", "GHOST"]
    assert t.walls[0].net_area_m2 == approx(12.0)  # 4 x 3.0, unaffected
    ghost = t.walls[1]
    assert ghost.chb_size == "6in"
    assert wall_numbers(ghost) == (0, 0, 0, 0, 0)
    assert any("GHOST" in w for w in t.warnings)


def test_missing_opening_layer_gives_warning_not_error(factors):
    polys = [line("W", (0, 0), (4, 0))]
    s = settings([("W", "4in")], [("NOPE", "window")], wall_mode="centerline")
    t = compute_takeoff(polys, s, factors)
    assert t.openings == []
    assert t.walls[0].net_area_m2 == approx(12.0)
    assert any("NOPE" in w for w in t.warnings)


def test_no_wall_layers_leaves_openings_unassigned_with_warning(factors):
    s = settings([], [("D", "door")])
    t = compute_takeoff(door("D", (0.0, 0.0), 0.9), s, factors)
    assert t.walls == []
    assert len(t.openings) == 1
    assert t.openings[0].wall_layer is None
    assert t.openings[0].width_m == approx(0.9)
    assert (t.openings[0].span, t.openings[0].thickness) == (None, None)
    assert t.warnings


# --- review fixes ----------------------------------------------------------------
def test_end_caps_detected_across_separate_lines_and_kept_on_exploded_curves(factors):
    # An exploded drawing: every segment its own LINE. A quarter-circle wall
    # face (R = 2 m, 40 chords) must keep its length; nothing here is a cap.
    pts = [(2 * math.cos(a), 2 * math.sin(a)) for a in (i * (math.pi / 2) / 40 for i in range(41))]
    chords = [line("W", a, b) for a, b in zip(pts, pts[1:])]
    w = compute_takeoff(chords, settings([("W", "4in")], wall_mode="double_line"), factors).walls[0]
    assert w.drawn_length_m == approx(sum(polyline_length(c) for c in chords) / 2)


def test_short_face_piece_in_line_with_its_neighbours_is_kept(factors):
    # One 3 m face split into 1.41 + 0.18 + 1.41 m LINEs; the 0.18 m piece is short but in line.
    face = [line("W", (0, 0), (1.41, 0)), line("W", (1.41, 0), (1.59, 0)), line("W", (1.59, 0), (3, 0))]
    w = compute_takeoff(face, settings([("W", "6in")], wall_mode="double_line"), factors).walls[0]
    assert w.drawn_length_m == approx(1.5)


def test_cap_drawn_at_chb_plus_plaster_is_a_cap_even_far_from_origin(factors):
    # 4" CHB drawn 150 mm thick (100 + 2 x 25 mm plaster): right on the 0.10 + 0.05 limit,
    # where float noise at y = 12.345 m used to push it over.
    y0 = 12.345
    faces = [line("W", (0, y0), (5, y0)), line("W", (0, y0 + 0.15), (5, y0 + 0.15))]
    caps = [line("W", (x, y0), (x, y0 + 0.15)) for x in (0, 5)]
    w = compute_takeoff(faces + caps, settings([("W", "4in")], wall_mode="double_line"), factors).walls[0]
    assert w.drawn_length_m == approx(5.0)


def test_door_next_to_a_partition_goes_to_its_own_wall(factors):
    # Exterior wall faces at y = 0 and 0.15, stopped at a 0.9 m door from x = 0.3 to 1.2.
    # A partition starts at x = 0.10..0.20, closer to the door's centre (0.75, 0.6)
    # than the exterior faces are (their nearest points are the jambs).
    ext = [line("EXT", (-5, 0), (0.3, 0)), line("EXT", (1.2, 0), (6, 0)),
           line("EXT", (-5, 0.15), (0.3, 0.15)), line("EXT", (1.2, 0.15), (6, 0.15))]
    part = [line("INT", (0.1, 0.15), (0.1, 4)), line("INT", (0.2, 0.15), (0.2, 4))]
    s = settings([("EXT", "6in"), ("INT", "4in")], [("D", "door")])
    hinged_at_far_jamb = [
        line("D", (1.2, 0.15), (1.2, 1.05)),  # open leaf
        line("D", *[(1.2 - 0.9 * math.cos(a), 0.15 + 0.9 * math.sin(a))  # swing from x = 0.3
                    for a in (i * (math.pi / 2) / 12 for i in range(13))]),
    ]
    t = compute_takeoff(ext + part + hinged_at_far_jamb, s, factors)
    # centre to EXT jamb: hypot(0.45, 0.45) = 0.64 > centre to partition: 0.55,
    # but the door's box touches the EXT jamb (0) and is 0.10 from the partition.
    assert [o.wall_layer for o in t.openings] == ["EXT"]


def test_implausible_plan_size_warns_about_units(factors):
    # No house is 5 km across: the file's units are probably wrong.
    big = [line("W", (0, 0), (5000, 0))]
    t = compute_takeoff(big, settings([("W", "4in")], wall_mode="centerline"), factors)
    assert any("drawing units" in w for w in t.warnings)


# --- span: the opening's gap on the wall centreline, for the 3D view ---------------
def test_span_of_a_window_in_a_double_line_wall_is_on_the_centreline(factors):
    # Faces 0.17 apart (6" CHB plus plaster), stopped at a 1.2 m window from x = 2.0 to 3.2.
    polys = [
        line("W", (0, 0), (2, 0)), line("W", (3.2, 0), (5, 0)),
        line("W", (0, 0.17), (2, 0.17)), line("W", (3.2, 0.17), (5, 0.17)),
        line("W", (0, 3), (5, 3)),  # the far wall of the room: parallel, but not a face of this one
        *window("G", (2.0, 0.085), (3.2, 0.085), thickness=0.17),
    ]
    s = settings([("W", "6in")], [("G", "window")], wall_mode="double_line")
    o = compute_takeoff(polys, s, factors).openings[0]
    # midway between the faces y = 0.085; runs the window width; thickness = face distance
    assert [*o.span[0], *o.span[1]] == approx((2.0, 0.085, 3.2, 0.085))
    assert o.thickness == approx(0.17)


def test_span_of_a_door_with_its_swing_in_a_vertical_wall(factors):
    # Faces x = 0 and x = 0.15, stopped at a 0.9 m door from y = 2.0 to 2.9 swinging into +x.
    polys = [
        line("W", (0, 0), (0, 2)), line("W", (0, 2.9), (0, 5)),
        line("W", (0.15, 0), (0.15, 2)), line("W", (0.15, 2.9), (0.15, 5)),
        *door("D", (0.15, 2.0), 0.9),
    ]
    s = settings([("W", "6in")], [("D", "door")], wall_mode="double_line")
    o = compute_takeoff(polys, s, factors).openings[0]
    # the swing pokes 0.9 m into the room, but the span is the door width on x = 0.075
    assert [*o.span[0], *o.span[1]] == approx((0.075, 2.0, 0.075, 2.9))
    assert o.thickness == approx(0.15)


def test_span_in_centerline_mode_is_on_the_line_with_chb_thickness(factors):
    s = settings([("W", "4in")], [("D", "door"), ("G", "window")], wall_mode="centerline")
    by_kind = {o.kind: o for o in compute_takeoff(WALL_WITH_GAPS + OPENINGS, s, factors).openings}
    assert [*by_kind["door"].span[0], *by_kind["door"].span[1]] == approx((2.0, 0.0, 2.9, 0.0))
    assert [*by_kind["window"].span[0], *by_kind["window"].span[1]] == approx((3.5, 0.0, 4.7, 0.0))
    assert by_kind["door"].thickness == by_kind["window"].thickness == approx(0.10)  # 4" CHB

# --- region: only geometry inside the area the user dragged ------------------------
def test_region_counts_one_of_two_identical_rooms(factors):
    # The same 4 x 3 centreline room twice, 10 m apart; centreline length 14 m each.
    room = [line("W", (0, 0), (4, 0), (4, 3), (0, 3), closed=True),
            line("W", (10, 0), (14, 0), (14, 3), (10, 3), closed=True)]
    s = settings([("W", "4in")], wall_mode="centerline", region=Region(min_x=-1, min_y=-1, max_x=5, max_y=4))
    assert compute_takeoff(room, s, factors).walls[0].drawn_length_m == approx(14.0)


def test_region_keeps_polylines_by_bounding_box_centre(factors):
    region = Region(min_x=0, min_y=0, max_x=10, max_y=10)
    polys = [
        line("W", (-4, 5), (1, 5)),   # 5 m, pokes 1 m in, centre x = -1.5: out
        line("W", (8, 2), (12, 2)),   # 4 m, crosses the edge, centre x = 10: on the edge, in
    ]
    s = settings([("W", "4in")], wall_mode="centerline", region=region)
    assert compute_takeoff(polys, s, factors).walls[0].drawn_length_m == approx(4.0)


def test_region_without_wall_lines_warns(factors):
    polys = [line("W", (0, 0), (4, 0))]
    s = settings([("W", "4in")], wall_mode="centerline", region=Region(min_x=50, min_y=50, max_x=60, max_y=60))
    t = compute_takeoff(polys, s, factors)
    assert t.walls[0].drawn_length_m == 0
    assert "No wall lines inside the selected area." in t.warnings
    assert "Layer 'W' was not found inside the selected area." in t.warnings


# --- openings in diagonal walls are measured along the wall ----------------------------------------
def rotated(polylines, degrees):
    """The same geometry turned about the origin: lengths and widths don't change."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [Polyline(p.layer, [(x * c - y * s, x * s + y * c) for x, y in p.points], p.closed) for p in polylines]


def test_window_in_a_45_degree_wall_is_its_true_width(factors):
    # Centreline wall along 45 degrees, 1.5 m + a 0.9 m gap + 1.6 m; the window's 3 lines are 0.10 apart.
    u, n = (math.sqrt(0.5), math.sqrt(0.5)), (-math.sqrt(0.5), math.sqrt(0.5))
    at = lambda t, off=0.0: (t * u[0] + off * n[0], t * u[1] + off * n[1])
    polys = [line("W", at(0), at(1.5)), line("W", at(2.4), at(4.0)),
             *[line("G", at(1.5, off), at(2.4, off)) for off in (-0.05, 0.0, 0.05)]]
    s = settings([("W", "4in")], [("G", "window")], wall_mode="centerline")
    t = compute_takeoff(polys, s, factors)
    # the box's longer side would be (0.9 + 0.1) / sqrt(2) = 0.707; along the wall it is 0.9
    assert t.openings[0].width_m == approx(0.9)
    # gross 3.1 drawn + 0.9 = 4.0 x 3.0 = 12.0; minus 0.9 x 1.2 = 1.08 -> 10.92
    assert t.walls[0].net_area_m2 == approx(10.92)


# A horizontal double-line wall, faces y = 0 and 0.15 stopped at a 0.9 m door from x = 2.0 to 2.9,
# with end caps across the wall at both jambs and the door swinging into +y.
DOOR_SCENE = [
    line("W", (0, 0), (2, 0)), line("W", (2.9, 0), (5, 0)),
    line("W", (0, 0.15), (2, 0.15)), line("W", (2.9, 0.15), (5, 0.15)),
    line("W", (2, 0), (2, 0.15)), line("W", (2.9, 0), (2.9, 0.15)),
    *door("D", (2.0, 0.15), 0.9),
]


def test_door_in_a_rotated_double_line_wall_keeps_its_width_and_span(factors):
    s = settings([("W", "6in")], [("D", "door")], wall_mode="double_line")
    flat = compute_takeoff(DOOR_SCENE, s, factors).openings[0]
    assert flat.width_m == approx(0.9)
    turned = compute_takeoff(rotated(DOOR_SCENE, 30), s, factors).openings[0]
    assert (turned.width_m, turned.thickness) == approx((0.9, 0.15))
    # the span is the flat one turned by 30 degrees: on the centreline y = 0.075, x 2.0 to 2.9
    expected = rotated([line("x", (2.0, 0.075), (2.9, 0.075))], 30)[0].points
    assert sorted([*turned.span[0], *turned.span[1]]) == approx(sorted([*expected[0], *expected[1]]))


def test_span_follows_the_faces_not_the_end_cap_it_touches(factors):
    # The caps at the jambs touch the door's box as closely as the faces do; the wall runs along x.
    s = settings([("W", "6in")], [("D", "door")], wall_mode="double_line")
    o = compute_takeoff(DOOR_SCENE, s, factors).openings[0]
    assert sorted(o.span) == [approx((2.0, 0.075)), approx((2.9, 0.075))]


def test_bifold_door_touching_only_the_wall_across_its_end(factors):
    # A closet bifold: zigzag leaves 0.8 m along y and 0.3 m deep, in a gap of a vertical wall whose
    # faces stop 0.1 m short; the one wall line touching it runs along x across the opening's end.
    leaves = [line("D", (0.0, 0.0), (0.3, 0.2), (0.0, 0.4), (0.3, 0.6), (0.0, 0.8))]
    walls = [line("W", (-0.5, 0.85), (0.5, 0.85)), line("W", (0.0, -2.0), (0.0, -0.1))]
    s = settings([("W", "4in")], [("D", "door")], wall_mode="centerline")
    assert compute_takeoff(walls + leaves, s, factors).openings[0].width_m == approx(0.8)


# --- wall drawing style: detected from the geometry, settable per layer --------------------------
ROOM_FACES = [  # a 4 x 3 room drawn with both faces, 0.15 apart
    line("W", (0, 0), (4, 0), (4, 3), (0, 3), closed=True),
    line("W", (0.15, 0.15), (3.85, 0.15), (3.85, 2.85), (0.15, 2.85), closed=True),
]
ROOM_CENTERLINE = [line("W", (0, 0), (4, 0), (4, 3), (0, 3), closed=True)]


def test_detects_double_line_and_centerline_rooms():
    assert detect_wall_mode(ROOM_FACES) == "double_line"
    assert detect_wall_mode(ROOM_CENTERLINE) == "centerline"


def test_too_little_to_judge_is_none():
    assert detect_wall_mode([line("W", (0, 0), (1.5, 0))]) is None
    assert detect_wall_mode([]) is None


def test_parallel_lines_far_apart_are_not_faces():
    # two walls 3 m apart: parallel, but much farther than a wall's thickness
    assert detect_wall_mode([line("W", (0, 0), (5, 0)), line("W", (0, 3), (5, 3))]) == "centerline"


def test_a_layer_whose_style_disagrees_is_warned_about(factors):
    s = settings([("W", "4in")], wall_mode="double_line")
    t = compute_takeoff(ROOM_CENTERLINE, s, factors)
    assert t.detected_wall_modes == {"W": "centerline"}
    assert any("looks drawn as centerlines" in w and "half" in w for w in t.warnings)
    assert not any("looks drawn" in w for w in compute_takeoff(ROOM_FACES, s, factors).warnings)


def test_a_layer_can_be_measured_in_its_own_style(factors):
    # Global double line; this layer set to centerline: 14 m of centreline, not 7, and no warning.
    s = Settings(wall_layers=[WallLayer(layer="W", wall_mode="centerline")], wall_mode="double_line")
    t = compute_takeoff(ROOM_CENTERLINE, s, factors)
    assert (t.walls[0].drawn_length_m, t.walls[0].wall_mode) == (approx(14.0), "centerline")
    assert not any("looks drawn" in w for w in t.warnings)
