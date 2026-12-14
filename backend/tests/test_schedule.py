"""Door and window schedule (takeoff.opening_schedule), heights per opening
type, and the per-layer wall height and footing (API_CONTRACT.md 3.2)."""

from pytest import approx

from app.bom import compute_bom
from app.models import OpeningHeight, OpeningLayer, Settings, WallLayer
from app.takeoff import Opening, compute_takeoff, opening_schedule
from tests.test_bom import FOOTING, qty, takeoff, wall
from tests.test_takeoff import door, line, window


def opening(kind, width, height=2.1):
    return Opening("L", kind, width, height, (0.0, 0.0), None)


# --- grouping into types -----------------------------------------------------------------------
def test_close_widths_are_one_type_widest_first():
    doors = [opening("door", w) for w in (0.80, 0.91, 0.90, 0.89, 0.70)]
    windows = [opening("window", w, 1.2) for w in (0.60, 1.20, 1.21)]
    types = opening_schedule(doors + windows)
    assert [(t.mark, t.count) for t in types] == [("D1", 3), ("D2", 1), ("D3", 1), ("W1", 2), ("W2", 1)]
    assert types[0].width_m == approx(0.90)  # mean of 0.91, 0.90, 0.89
    assert types[0].area_m2 == approx((0.91 + 0.90 + 0.89) * 2.1)
    assert [o.mark for o in doors] == ["D2", "D1", "D1", "D1", "D3"]
    assert [o.mark for o in windows] == ["W2", "W1", "W1"]


def test_type_tolerance_is_measured_from_the_widest():
    # 0.90 and 0.87 are 0.03 apart: one type. 0.86 is 0.04 from the widest: a new type,
    # even though it is only 0.01 from 0.87 (no chaining).
    types = opening_schedule([opening("door", w) for w in (0.90, 0.87, 0.86)])
    assert [(t.mark, t.count) for t in types] == [("D1", 2), ("D2", 1)]


def test_same_width_different_heights_are_different_types():
    types = opening_schedule([opening("door", 0.9, 2.1), opening("door", 0.9, 2.4)])
    assert [(t.mark, t.height_m) for t in types] == [("D1", 2.4), ("D2", 2.1)]


def test_no_openings_no_schedule():
    assert opening_schedule([]) == []


# --- heights per type ----------------------------------------------------------------------------
# Two doors on one centreline wall: 0.90 m at x = 1 and 0.70 m at x = 4; wall 6 m with gaps.
WALL = [line("W", (0, 0), (1, 0)), line("W", (1.9, 0), (4, 0)), line("W", (4.7, 0), (6, 0))]
DOORS = door("D", (1.0, 0.0), 0.9) + door("D", (4.0, 0.0), 0.7)


def run(factors, **kwargs):
    s = Settings(wall_layers=[WallLayer(layer="W", chb_size="4in", **kwargs.pop("wall", {}))],
                 opening_layers=[OpeningLayer(layer="D", kind="door")], wall_mode="centerline", **kwargs)
    return compute_takeoff(WALL + DOORS, s, factors)


def test_a_type_height_applies_to_its_doors_only(factors):
    t = run(factors, opening_heights=[OpeningHeight(kind="door", width_m=0.91, height_m=2.4)])
    by_width = {round(o.width_m, 2): o for o in t.openings}
    assert by_width[0.9].height_m == 2.4  # 0.91 listed, 0.90 measured: within 0.03
    assert by_width[0.7].height_m == 2.1  # the default door height
    # openings area: 0.9 x 2.4 + 0.7 x 2.1 = 2.16 + 1.47 = 3.63
    assert t.walls[0].openings_area_m2 == approx(3.63)
    assert [(x.mark, x.height_m) for x in t.opening_types] == [("D1", 2.4), ("D2", 2.1)]


def test_a_type_height_for_windows_leaves_doors_alone(factors):
    t = run(factors, opening_heights=[OpeningHeight(kind="window", width_m=0.9, height_m=0.6)])
    assert {o.height_m for o in t.openings} == {2.1}


def test_the_nearest_listed_width_wins(factors):
    # the 0.90 door is 0.02 from 0.88 and 0.01 from 0.91; the 0.70 door matches neither
    heights = [OpeningHeight(kind="door", width_m=0.88, height_m=2.0),
               OpeningHeight(kind="door", width_m=0.91, height_m=2.4)]
    t = run(factors, opening_heights=heights)
    assert sorted((round(o.width_m, 2), o.height_m) for o in t.openings) == [(0.7, 2.1), (0.9, 2.4)]


# --- per-layer wall height and footing --------------------------------------------------------
def test_a_layer_height_overrides_the_wall_height(factors):
    t = run(factors, wall={"height_m": 2.4})
    w = t.walls[0]
    # drawn 1 + 2.1 + 1.3 = 4.4; gross 4.4 + 0.9 + 0.7 = 6.0 m (the full wall) x 2.4 = 14.4 m2
    assert (w.height_m, w.gross_area_m2) == approx((2.4, 14.4))
    # openings stay 2.1 high, under the 2.4 m wall: 14.4 - (0.9 + 0.7) x 2.1 = 14.4 - 3.36 = 11.04
    assert w.net_area_m2 == approx(11.04)


def test_doors_are_capped_at_their_own_walls_height(factors):
    t = run(factors, wall={"height_m": 2.0})  # a low wall: the 2.1 m doors are cut to 2.0
    assert {o.height_m for o in t.openings} == {2.0}
    assert t.walls[0].openings_area_m2 == approx((0.9 + 0.7) * 2.0)


def test_footing_only_under_layers_that_have_one(factors):
    # EXT 20 m with a footing, INT 16 m without: L = 20; V = 20 x 0.60 x 0.20 = 2.4 m3
    # class A: cement 2.4 x 9 = 21.6 -> 22 bags; sand 1.2; gravel 2.4
    t = takeoff(wall("EXT", "6in", 20.0, 50.0), wall("INT", "4in", 16.0, 40.0))
    t.walls[1].footing = False
    lines = compute_bom(t, Settings(), factors)
    assert qty(lines, FOOTING, "CEMENT") == 22
    assert (qty(lines, FOOTING, "SAND"), qty(lines, FOOTING, "GRAVEL")) == approx((1.2, 2.4))


def test_footing_flag_is_carried_into_the_takeoff(factors):
    assert run(factors, wall={"footing": False}).walls[0].footing is False
    assert run(factors).walls[0].footing is True


def test_window_heights_in_a_double_line_wall(factors):
    # the window helper's 3 lines are one opening of width 1.2
    s = Settings(wall_layers=[WallLayer(layer="W")], opening_layers=[OpeningLayer(layer="G", kind="window")],
                 wall_mode="centerline", opening_heights=[OpeningHeight(kind="window", width_m=1.2, height_m=1.5)])
    t = compute_takeoff([line("W", (0, 0), (1, 0)), line("W", (2.2, 0), (4, 0)),
                         *window("G", (1.0, 0.0), (2.2, 0.0))], s, factors)
    assert [(o.mark, o.width_m, o.height_m) for o in t.openings] == [("W1", approx(1.2), 1.5)]
