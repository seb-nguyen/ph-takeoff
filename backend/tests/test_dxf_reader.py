"""Reading DXF bytes into metre polylines (API_CONTRACT.md section 3.1).

Each test builds a tiny DXF in memory with ezdxf, so the geometry under test
is right there in the test.
"""

import io
import math

import ezdxf
import pytest
from pytest import approx

from app.dxf_reader import UNIT_SCALE, read_dxf


# --- helpers -------------------------------------------------------------------
def new_doc(insunits=4):
    """A new DXF document with the given $INSUNITS (4 = mm, 6 = m, 0 = unitless)."""
    doc = ezdxf.new("R2013", setup=True, units=insunits)
    return doc, doc.modelspace()


def dxf_bytes(doc) -> bytes:
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def on(drawing, layer):
    return [p for p in drawing.polylines if p.layer == layer]


def segments(p):
    pts = list(p.points)
    if p.closed:
        pts.append(pts[0])
    return list(zip(pts, pts[1:]))


def length(p):
    return sum(math.dist(a, b) for a, b in segments(p))


def total_length(drawing, layer):
    return sum(length(p) for p in on(drawing, layer))


def pts(p):
    return [tuple(pt) for pt in p.points]


def all_points(polylines):
    return [tuple(pt) for p in polylines for pt in p.points]


# --- units -----------------------------------------------------------------------
def test_unit_scale_table():
    assert UNIT_SCALE == {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048}


def test_mm_header_scales_to_metres():
    doc, msp = new_doc(insunits=4)
    msp.add_line((1000, 2000), (6000, 2000), dxfattribs={"layer": "W"})
    d = read_dxf(dxf_bytes(doc))
    assert (d.units, d.units_source) == ("mm", "header")
    (p,) = on(d, "W")
    assert pts(p) == [approx((1.0, 2.0)), approx((6.0, 2.0))]  # 1000 mm = 1 m


@pytest.mark.parametrize("insunits, unit", [(1, "in"), (2, "ft"), (4, "mm"), (5, "cm"), (6, "m")])
def test_every_header_unit(insunits, unit):
    doc, msp = new_doc(insunits=insunits)
    msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "W"})
    d = read_dxf(dxf_bytes(doc))
    assert (d.units, d.units_source) == (unit, "header")
    # 100 drawing units, e.g. 100 in x 0.0254 = 2.54 m
    assert total_length(d, "W") == approx(100 * UNIT_SCALE[unit])


@pytest.mark.parametrize("extent, unit, metres", [
    (8, "m", 8.0),        # largest extent 8 <= 200 -> metres
    (900, "cm", 9.0),     # 200 < 900 <= 2000 -> centimetres
    (9000, "mm", 9.0),    # 9000 > 2000 -> millimetres
])
def test_units_guessed_from_extent_when_header_is_unitless(extent, unit, metres):
    doc, msp = new_doc(insunits=0)
    msp.add_line((0, 0), (extent, 0), dxfattribs={"layer": "W"})
    msp.add_line((0, 0), (0, extent / 2), dxfattribs={"layer": "W"})
    d = read_dxf(dxf_bytes(doc))
    assert (d.units, d.units_source) == (unit, "guessed")
    assert total_length(d, "W") == approx(metres * 1.5)


def test_units_guessed_when_header_is_missing():
    doc, msp = new_doc(insunits=0)
    del doc.header["$INSUNITS"]
    msp.add_line((0, 0), (0, 7500), dxfattribs={"layer": "W"})  # tall plan: 7500 > 2000 -> mm
    d = read_dxf(dxf_bytes(doc))
    assert (d.units, d.units_source) == ("mm", "guessed")
    assert total_length(d, "W") == approx(7.5)


def test_user_units_override_the_header():
    doc, msp = new_doc(insunits=4)  # header says mm ...
    msp.add_line((0, 0), (5000, 0), dxfattribs={"layer": "W"})
    d = read_dxf(dxf_bytes(doc), units="cm")  # ... the user says cm
    assert (d.units, d.units_source) == ("cm", "user")
    assert total_length(d, "W") == approx(50.0)  # 5000 cm = 50 m


def test_user_units_override_the_guess():
    doc, msp = new_doc(insunits=0)
    msp.add_line((0, 0), (12, 0), dxfattribs={"layer": "W"})  # would be guessed as metres
    d = read_dxf(dxf_bytes(doc), units="ft")
    assert (d.units, d.units_source) == ("ft", "user")
    assert total_length(d, "W") == approx(12 * 0.3048)


# --- entity types ------------------------------------------------------------------------
def test_lwpolyline_open_and_closed():
    doc, msp = new_doc(insunits=6)
    msp.add_lwpolyline([(0, 0), (4, 0), (4, 3)], dxfattribs={"layer": "OPEN"})
    msp.add_lwpolyline([(0, 0), (4, 0), (4, 3), (0, 3)], close=True, dxfattribs={"layer": "CLOSED"})
    d = read_dxf(dxf_bytes(doc))
    assert total_length(d, "OPEN") == approx(7.0)     # 4 + 3
    assert total_length(d, "CLOSED") == approx(14.0)  # 2 x (4 + 3): the closing side counts


def test_lwpolyline_bulge_is_an_arc():
    doc, msp = new_doc(insunits=6)
    # bulge 1 = a half circle from (0,0) to (2,0): length pi x 1 = 3.1416, not the 2.0 chord
    msp.add_lwpolyline([(0, 0, 0, 0, 1.0), (2, 0, 0, 0, 0)], format="xyseb", dxfattribs={"layer": "B"})
    d = read_dxf(dxf_bytes(doc))
    assert total_length(d, "B") == approx(math.pi, rel=0.01)


def test_polyline_2d():
    doc, msp = new_doc(insunits=6)
    msp.add_polyline2d([(0, 0), (3, 0), (3, 4)], dxfattribs={"layer": "P"})
    msp.add_polyline2d([(0, 0), (3, 0), (3, 4)], close=True, dxfattribs={"layer": "PC"})
    d = read_dxf(dxf_bytes(doc))
    assert total_length(d, "P") == approx(7.0)    # 3 + 4
    assert total_length(d, "PC") == approx(12.0)  # 3 + 4 + 5


def test_arc_flattened_length_close_to_true_arc_length():
    doc, msp = new_doc(insunits=4)  # mm
    msp.add_arc((0, 0), 2000, 0, 90, dxfattribs={"layer": "A"})  # quarter circle, r = 2 m
    d = read_dxf(dxf_bytes(doc))
    (p,) = on(d, "A")
    true_length = 2.0 * math.pi / 2  # r x angle = 3.1416 m
    assert length(p) == approx(true_length, rel=0.01)
    # the end points are exact (they decide a door's bounding box)
    ends = sorted([pts(p)[0], pts(p)[-1]])
    assert ends == [approx((0.0, 2.0), abs=1e-9), approx((2.0, 0.0), abs=1e-9)]
    for x, y in p.points:
        assert abs(math.hypot(x, y) - 2.0) <= 0.01  # every vertex within 1 cm of the arc


def test_circle_flattening_deviates_at_most_1cm():
    doc, msp = new_doc(insunits=6)  # metres
    msp.add_circle((3, 4), 1.0, dxfattribs={"layer": "C"})
    d = read_dxf(dxf_bytes(doc))
    polys = on(d, "C")
    assert total_length(d, "C") == approx(2 * math.pi, rel=0.01)
    # Within 1 cm of the true circle: every vertex, and the middle of every chord
    # (where a flattened curve strays furthest). Vertices need not be exactly on
    # the circle: ezdxf approximates arcs with Bezier curves before flattening.
    for p in polys:
        for (ax, ay), (bx, by) in segments(p):
            assert abs(math.hypot(ax - 3, ay - 4) - 1.0) <= 0.01
            mid = math.hypot((ax + bx) / 2 - 3, (ay + by) / 2 - 4)
            assert abs(mid - 1.0) <= 0.01 + 1e-9


def test_ellipse_and_spline_are_supported():
    doc, msp = new_doc(insunits=6)
    msp.add_ellipse((0, 0), major_axis=(2, 0), ratio=0.5, dxfattribs={"layer": "E"})
    msp.add_open_spline([(0, 10), (1, 10), (2, 10), (3, 10)], dxfattribs={"layer": "S"})
    d = read_dxf(dxf_bytes(doc))
    # ellipse a = 2, b = 1: Ramanujan perimeter pi(3(a+b) - sqrt((3a+b)(a+3b))) = pi(9 - sqrt(35)) = 9.688
    assert total_length(d, "E") == approx(math.pi * (9 - math.sqrt(35)), rel=0.01)
    # a spline over collinear control points is the straight line (0,10)-(3,10)
    assert total_length(d, "S") == approx(3.0, rel=0.001)


def test_text_dimensions_hatches_and_points_are_ignored():
    doc, msp = new_doc(insunits=6)
    msp.add_line((0, 0), (4, 0), dxfattribs={"layer": "W"})
    noise = {"layer": "NOISE"}
    msp.add_text("LIVING", height=0.25, dxfattribs=noise)
    msp.add_mtext("a note", dxfattribs=noise)
    msp.add_point((1, 1), dxfattribs=noise)
    hatch = msp.add_hatch(dxfattribs=noise)
    hatch.paths.add_polyline_path([(0, 0), (1, 0), (1, 1), (0, 1)], is_closed=True)
    msp.add_linear_dim(base=(0, -1), p1=(0, 0), p2=(4, 0), dimstyle="EZDXF", dxfattribs=noise).render()
    d = read_dxf(dxf_bytes(doc))
    assert {p.layer for p in d.polylines} == {"W"}


# --- block references ------------------------------------------------------------------------
def make_door_block(doc, name="DOOR", width=0.9):
    """Door block like the samples: leaf and swing arc on layer 0, a frame line on FRAME."""
    blk = doc.blocks.new(name)
    blk.add_line((0, 0), (0, width), dxfattribs={"layer": "0"})          # open leaf along +y
    blk.add_arc((0, 0), width, 0, 90, dxfattribs={"layer": "0"})         # swing
    blk.add_line((0, 0), (width, 0), dxfattribs={"layer": "FRAME"})      # keeps its own layer
    return blk


def test_insert_layer0_children_take_the_insert_layer():
    doc, msp = new_doc(insunits=6)
    make_door_block(doc)
    msp.add_blockref("DOOR", (10, 20), dxfattribs={"layer": "A-DOOR", "rotation": 90})
    d = read_dxf(dxf_bytes(doc))
    door, frame = on(d, "A-DOOR"), on(d, "FRAME")
    assert len(door) == 2   # leaf + arc moved to the INSERT's layer
    assert len(frame) == 1  # not on layer 0: stays on FRAME
    assert not on(d, "0")
    # rotated 90 degrees about (10, 20): block +x -> world +y, block +y -> world -x
    xs, ys = zip(*all_points(door))
    assert (min(xs), max(xs), min(ys), max(ys)) == approx((9.1, 10.0, 20.0, 20.9))
    assert sorted(pts(frame[0])) == [approx((10.0, 20.0)), approx((10.0, 20.9))]


def test_mirrored_insert():
    doc, msp = new_doc(insunits=6)
    make_door_block(doc)
    msp.add_blockref("DOOR", (0, 0), dxfattribs={"layer": "A-DOOR", "xscale": -1})
    d = read_dxf(dxf_bytes(doc))
    xs, ys = zip(*all_points(on(d, "A-DOOR")))
    # mirrored in x: the door now opens to the left of the hinge
    assert (min(xs), max(xs), min(ys), max(ys)) == approx((-0.9, 0.0, 0.0, 0.9), abs=1e-6)


def test_scaled_insert_in_mm_drawing():
    doc, msp = new_doc(insunits=4)
    make_door_block(doc, width=1000)  # a 1000 mm door block ...
    msp.add_blockref("DOOR", (2000, 0), dxfattribs={"layer": "A-DOOR", "xscale": 0.8, "yscale": 0.8})
    d = read_dxf(dxf_bytes(doc))
    xs, ys = zip(*all_points(on(d, "A-DOOR")))
    # ... scaled to 800 mm at x = 2000 mm: 2.0 to 2.8 m
    assert (min(xs), max(xs), min(ys), max(ys)) == approx((2.0, 2.8, 0.0, 0.8), abs=1e-6)


def test_nested_blocks_are_decomposed_recursively():
    doc, msp = new_doc(insunits=6)
    inner = doc.blocks.new("INNER")
    inner.add_line((0, 0), (1, 0), dxfattribs={"layer": "0"})
    outer = doc.blocks.new("OUTER")
    outer.add_blockref("INNER", (0, 1), dxfattribs={"layer": "0"})
    msp.add_blockref("OUTER", (5, 5), dxfattribs={"layer": "X"})
    d = read_dxf(dxf_bytes(doc))
    # layer 0 inside layer 0 inside an INSERT on X -> X; offsets add up: (5,5) + (0,1)
    (p,) = on(d, "X")
    assert sorted(pts(p)) == [approx((5.0, 6.0)), approx((6.0, 6.0))]


# --- errors -------------------------------------------------------------------------------------
@pytest.mark.parametrize("data", [
    b"",
    b"this is not a DXF file",
    bytes(range(256)) * 8,
])
def test_unreadable_bytes_raise_value_error(data):
    with pytest.raises(ValueError):
        read_dxf(data)


def test_dxf_without_supported_geometry_raises_value_error():
    doc, msp = new_doc(insunits=4)
    msp.add_text("only text here", dxfattribs={"layer": "TEXT"})
    with pytest.raises(ValueError):
        read_dxf(dxf_bytes(doc))


# --- review fixes ----------------------------------------------------------------
def test_mline_walls_are_read():
    # AutoCAD's multiline: one entity, drawn as two parallel lines (the default style).
    doc, msp = new_doc()
    msp.add_mline([(0, 0), (5000, 0)], dxfattribs={"layer": "WALL"})
    total = sum(math.dist(a, b) for p in on(read_dxf(dxf_bytes(doc)), "WALL") for a, b in segments(p))
    assert total == approx(10.0, abs=0.01)  # two 5 m faces


def test_minsert_gives_every_copy():
    doc, msp = new_doc()
    doc.blocks.new("BAR").add_line((0, 0), (1000, 0))
    msp.add_blockref("BAR", (0, 0), dxfattribs={"layer": "ARR"}).grid(size=(3, 1), spacing=(500, 0))
    assert len(on(read_dxf(dxf_bytes(doc)), "ARR")) == 3


def test_absurdly_large_drawing_is_refused_before_flattening():
    # Without the guard, this one circle is split into billions of points.
    doc, msp = new_doc()
    msp.add_circle((0, 0), radius=1e11, dxfattribs={"layer": "X"})
    with pytest.raises(ValueError, match="km across"):
        read_dxf(dxf_bytes(doc))
