"""Reinforced concrete columns: found on a column layer, scheduled, and costed.
Expected numbers are worked out by hand in the comments, from the pinned
factors (conftest.py): Class A concrete (9 bags, 0.5 m3 sand, 1.0 m3 gravel
per m3), 4-16 mm main bars + 0.60 m splice, 10 mm ties @ 0.15 m with 40 mm
cover and two 75 mm hooks, 6.0 m commercial bars.
"""
import math

import pytest
from pytest import approx

from app.bom import _bars, compute_bom, summarize, tie_length_m
from app.dxf_reader import Polyline
from app.factors import with_overrides
from app.models import ColumnLayer, Settings, Specs, WallLayer
from app.takeoff import Column, compute_takeoff, find_columns


def rect(layer, x0, y0, w, d, turn_deg=0.0):
    """A closed w x d rectangle from (x0, y0), turned about its centre."""
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    cx, cy = x0 + w / 2, y0 + d / 2
    corners = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    return Polyline(layer, [(cx + x * c - y * s, cy + x * s + y * c) for x, y in corners], True)


def circle(layer, cx, cy, r, n=64):
    return Polyline(layer, [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n))
                            for k in range(n)], True)


def line(layer, a, b):
    return Polyline(layer, [a, b], False)


# Three 250 x 250 columns (one with a cross drawn in it, one turned 30 degrees), one 400 x 300, one
# round 300; a 50 mm tag (too small) and a grid line through the first row (too long) on the same layer.
SCENE = [
    rect("COL", 0, 0, 0.25, 0.25),
    rect("COL", 5, 0, 0.25, 0.25), line("COL", (5, 0), (5.25, 0.25)), line("COL", (5, 0.25), (5.25, 0)),
    rect("COL", 10, 0, 0.25, 0.25, turn_deg=30),
    rect("COL", 0, 5, 0.40, 0.30),
    circle("COL", 5, 5, 0.15),
    rect("COL", 8, 8, 0.05, 0.05),
    line("COL", (-1, 0.125), (12, 0.125)),
]


def takeoff(factors, polylines=SCENE, **kwargs):
    return compute_takeoff(polylines, Settings(column_layers=[ColumnLayer(layer="COL")], **kwargs), factors)


def test_finds_the_columns_and_skips_tags_and_grid_lines(factors):
    t = takeoff(factors)
    assert len(t.columns) == 5
    assert any("2 shapes not counted as columns" in w for w in t.warnings)


def test_measures_each_column_in_its_own_direction(factors):
    by_center = {tuple(round(v, 3) for v in c.center): c for c in takeoff(factors).columns}
    plain, crossed, turned = by_center[0.125, 0.125], by_center[5.125, 0.125], by_center[10.125, 0.125]
    for col in (plain, crossed, turned):  # the cross lines and the turn don't change the size
        assert (col.shape, col.width_m, col.depth_m) == ("rect", approx(0.25), approx(0.25))
    assert turned.angle_deg % 90 == approx(30)
    big = by_center[0.2, 5.15]
    assert (big.width_m, big.depth_m, big.angle_deg) == (approx(0.40), approx(0.30), 0)
    rnd = by_center[5.0, 5.0]
    assert (rnd.shape, rnd.width_m) == ("round", approx(0.30, abs=0.001))


def test_column_schedule_largest_first(factors):
    t = takeoff(factors)
    # sections: 400 x 300 = 0.12 m2, round 300 = 0.0707 m2, 250 x 250 = 0.0625 m2; height = wall height 3.0
    assert [(c.mark, c.shape, c.count) for c in t.column_types] == [("C1", "rect", 1), ("C2", "round", 1),
                                                                    ("C3", "rect", 3)]
    assert t.column_types[0].volume_m3 == approx(0.36)
    assert t.column_types[2].volume_m3 == approx(3 * 0.0625 * 3.0)
    assert {c.mark for c in t.columns} == {"C1", "C2", "C3"}


def test_column_height_defaults_to_the_wall_height(factors):
    assert {c.height_m for c in takeoff(factors).columns} == {3.0}
    assert {c.height_m for c in takeoff(factors, wall_height_m=2.7).columns} == {2.7}
    assert {c.height_m for c in takeoff(factors, column_height_m=3.5).columns} == {3.5}


def test_columns_bill_of_materials(factors):
    t = takeoff(factors)
    lines = [ln for ln in compute_bom(t, Settings(), factors) if ln.section == "Columns (RC)"]
    q = {ln.code: ln.quantity for ln in lines}
    # concrete: 0.36 + pi/4 x 0.2998^2 x 3 (= 0.2118) + 0.5625 = 1.1343 m3
    #   cement 1.1343 x 9 = 10.21 -> 11 bags; sand x 0.5 = 0.567 -> 0.57 m3; gravel 1.1343 -> 1.14 m3
    assert (q["CEMENT"], q["SAND"], q["GRAVEL"]) == (11, approx(0.57), approx(1.14))
    # main bars: 5 columns x 4 = 20 pieces of 3.0 + 0.6 = 3.6 m, one per 6 m bar -> 20 bars of 16 mm
    assert q["REBAR16"] == 20
    # ties: 3.0 / 0.15 = 20 spaces -> 21 per column, by tie length:
    #   250 x 250: 2 x (0.17 + 0.17) + 2 x 0.075 = 0.83 m, 7 per bar; 63 ties -> 9 bars
    #   400 x 300: 2 x (0.32 + 0.22) + 0.15 = 1.23 m, 4 per bar; 21 ties -> 6 bars
    #   round 300: pi x 0.2198 + 0.15 = 0.84 m, 7 per bar; 21 ties -> 3 bars
    assert q["REBAR10"] == 9 + 6 + 3
    assert [ln.code for ln in lines] == ["CEMENT", "SAND", "GRAVEL", "REBAR16", "REBAR10"]


def test_column_ties_join_the_wall_bars_in_the_materials_summary(factors):
    walls = [Polyline("W", [(0, 0), (4, 0), (4, 3), (0, 3)], True)]
    s = Settings(wall_layers=[WallLayer(layer="W")], wall_mode="centerline", column_layers=[ColumnLayer(layer="COL")])
    lines = compute_bom(compute_takeoff(walls + SCENE, s, factors), s, factors)
    wall_bars = next(ln.quantity for ln in lines if ln.code == "REBAR10" and ln.section == "Reinforcement")
    assert next(m.quantity for m in summarize(lines) if m.code == "REBAR10") == wall_bars + 18


def test_no_columns_no_column_lines(factors):
    assert not any(ln.section == "Columns (RC)" for ln in compute_bom(takeoff(factors, polylines=[]), Settings(), factors))


def test_tie_and_cutting_helpers(factors):
    c = factors["columns"]
    assert tie_length_m(Column("C", "rect", 0.25, 0.25, (0, 0), 0, 3.0), c) == approx(0.83)
    assert tie_length_m(Column("C", "round", 0.30, 0.30, (0, 0), 0, 3.0), c) == approx(math.pi * 0.22 + 0.15)
    assert _bars(3.6, 20, 6.0) == 20  # one piece per bar, 2.4 m offcut each
    assert _bars(2.9, 20, 6.0) == 10  # two pieces per bar
    assert _bars(3.0, 3, 6.0) == 2  # exactly two fit: 1.5 bars -> 2
    assert _bars(6.6, 4, 6.0) == approx(4.4)  # longer than a bar: by length


@pytest.mark.parametrize("specs, code, count", [
    (dict(column_main_bar_mm=12), "REBAR12", 20),
    (dict(column_main_bars=6), "REBAR16", 30),
])
def test_column_specs(factors, specs, count, code):
    s = Settings(column_layers=[ColumnLayer(layer="COL")], specs=Specs(**specs))
    f = with_overrides(factors, s)
    lines = compute_bom(compute_takeoff(SCENE, s, f), s, f)
    assert next(ln.quantity for ln in lines if ln.code == code) == count


def test_column_tie_spacing_and_concrete_specs(factors):
    s = Settings(column_layers=[ColumnLayer(layer="COL")],
                 specs=Specs(column_tie_spacing_m=0.10, column_concrete_class="AA"))
    f = with_overrides(factors, s)
    q = {ln.code: ln.quantity for ln in compute_bom(compute_takeoff(SCENE, s, f), s, f)}
    # 31 ties per column: 93 / 7 = 14, 31 / 4 = 8, 31 / 7 = 5 -> 27 bars; Class AA 12 bags/m3: 13.6 -> 14
    assert (q["REBAR10"], q["CEMENT"]) == (27, 14)


def test_unknown_column_bar_size_is_refused(factors):
    with pytest.raises(ValueError, match="column bar item 'REBAR25'"):
        with_overrides(factors, Settings(specs=Specs(column_main_bar_mm=25)))


def test_a_layer_cant_be_both_wall_and_column():
    with pytest.raises(ValueError, match="only one role"):
        Settings(wall_layers=[WallLayer(layer="X")], column_layers=[ColumnLayer(layer="X")])


def test_find_columns_on_its_own():
    found, skipped = find_columns([rect("C", 0, 0, 0.3, 0.3)], {"min_size_m": 0.1, "max_size_m": 1.5})
    assert (len(found), skipped) == (1, 0)
    assert found[0][:3] == ("rect", approx(0.3), approx(0.3))
