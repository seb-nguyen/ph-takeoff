"""End to end on the sample plans: read_dxf -> compute_takeoff -> compute_bom.

Every expected number here is worked out by hand in samples/README.md
(settings: wall height 3.0 m, door 2.1 m, window 1.2 m, wall lines stop at
openings, 2 plaster faces, footing on; pinned default factors).
"""

from pathlib import Path

import pytest
from pytest import approx

from app.bom import compute_bom, summarize
from app.dxf_reader import read_dxf
from app.models import ColumnLayer, OpeningLayer, Settings, WallLayer
from app.takeoff import compute_takeoff, polyline_length

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
MASONRY, REBAR, PLASTER, FOOTING = "Masonry (CHB laying)", "Reinforcement", "Plastering", "Wall footing"

CASES = {
    "simple-room.dxf": dict(
        units=("mm", "header"),
        layers={"A-DOOR", "A-FURN", "A-WALL", "A-WINDOW"},
        wall_mode="double_line",
        wall_layers=[("A-WALL", "6in")],
        opening_layers=[("A-DOOR", "door"), ("A-WINDOW", "window")],
        # layer: (line length, drawn, gross length, gross area, openings area, net area)
        walls={"A-WALL": (23.80, 11.90, 14.00, 42.00, 3.33, 38.67)},
        # (layer, kind, width, centre, assigned wall)
        openings=[
            ("A-DOOR", "door", 0.90, (1.45, 0.60), "A-WALL"),
            ("A-WINDOW", "window", 1.20, (2.10, 3.075), "A-WALL"),
        ],
        # (section, code, quantity, amount)
        bom=[
            (MASONRY, "CHB6", 508, 11176.00),
            (MASONRY, "CEMENT", 40, 10600.00),
            (MASONRY, "SAND", 3.27, 4905.00),
            (REBAR, "REBAR10", 27, 5670.00),
            (PLASTER, "CEMENT", 15, 3975.00),
            (PLASTER, "SAND", 1.24, 1860.00),
            (FOOTING, "CEMENT", 16, 4240.00),
            (FOOTING, "SAND", 0.84, 1260.00),   # 1.6800000000000002 * 0.5: the epsilon case
            (FOOTING, "GRAVEL", 1.68, 2856.00),
        ],
        materials={"CEMENT": 71, "SAND": 5.35},
        grand_total=46542.00,
    ),
    "bungalow-2br.dxf": dict(
        units=("mm", "header"),
        layers={"A-DOOR", "A-FURN", "A-GRID", "A-WALL-EXT", "A-WALL-INT", "A-WINDOW", "S-COLS"},
        wall_mode="double_line",
        wall_layers=[("A-WALL-EXT", "6in"), ("A-WALL-INT", "4in")],
        opening_layers=[("A-DOOR", "door"), ("A-WINDOW", "window")],
        walls={
            "A-WALL-EXT": (52.80, 26.40, 36.00, 108.00, 13.05, 94.95),
            "A-WALL-INT": (28.50, 14.25, 16.55, 49.65, 4.83, 44.82),
        },
        openings=[
            ("A-DOOR", "door", 0.90, (3.05, 0.60), "A-WALL-EXT"),     # D1 main door
            ("A-DOOR", "door", 0.80, (9.60, 1.40), "A-WALL-EXT"),     # D5 kitchen, rotated block
            ("A-DOOR", "door", 0.80, (3.40, 5.05), "A-WALL-INT"),     # D2 bedroom 1, mirrored block
            ("A-DOOR", "door", 0.70, (4.55, 5.00), "A-WALL-INT"),     # D3 T&B
            ("A-DOOR", "door", 0.80, (6.20, 5.05), "A-WALL-INT"),     # D4 bedroom 2
            ("A-WINDOW", "window", 1.20, (1.20, 0.075), "A-WALL-EXT"),   # WS1
            ("A-WINDOW", "window", 1.50, (7.25, 0.075), "A-WALL-EXT"),   # WS2
            ("A-WINDOW", "window", 1.00, (10.075, 3.10), "A-WALL-EXT"),  # WE1
            ("A-WINDOW", "window", 1.20, (2.00, 8.075), "A-WALL-EXT"),   # WN1
            ("A-WINDOW", "window", 0.60, (4.80, 8.075), "A-WALL-EXT"),   # WN2
            ("A-WINDOW", "window", 1.20, (7.80, 8.075), "A-WALL-EXT"),   # WN3
            ("A-WINDOW", "window", 1.20, (0.075, 6.40), "A-WALL-EXT"),   # WW1
        ],
        bom=[
            (MASONRY, "CHB4", 589, 9424.00),
            (MASONRY, "CHB6", 1247, 27434.00),
            (MASONRY, "CEMENT", 120, 31800.00),
            (MASONRY, "SAND", 9.97, 14955.00),
            (REBAR, "REBAR10", 97, 20370.00),
            (PLASTER, "CEMENT", 54, 14310.00),
            (PLASTER, "SAND", 4.48, 6720.00),
            (FOOTING, "CEMENT", 57, 15105.00),
            (FOOTING, "SAND", 3.16, 4740.00),
            (FOOTING, "GRAVEL", 6.31, 10727.00),
        ],
        materials={"CEMENT": 231, "SAND": 17.61},
        grand_total=155585.00,
    ),
    "cabin-meters.dxf": dict(
        units=("m", "guessed"),
        layers={"BINTANA", "MUWEBLES", "PADER", "PINTO"},
        wall_mode="centerline",
        wall_layers=[("PADER", "4in")],
        opening_layers=[("PINTO", "door"), ("BINTANA", "window")],
        walls={"PADER": (17.10, 17.10, 22.00, 66.00, 7.41, 58.59)},
        openings=[
            ("PINTO", "door", 0.90, (1.45, 0.50), "PADER"),        # main door, scaled block
            ("PINTO", "door", 0.80, (3.45, 1.40), "PADER"),        # kwarto door, scaled + mirrored
            ("BINTANA", "window", 1.20, (1.50, 4.00), "PADER"),
            ("BINTANA", "window", 1.00, (4.10, 4.00), "PADER"),
            ("BINTANA", "window", 1.00, (5.00, 2.00), "PADER"),
        ],
        bom=[
            (MASONRY, "CHB4", 769, 12304.00),
            (MASONRY, "CEMENT", 31, 8215.00),
            (MASONRY, "SAND", 2.55, 3825.00),
            (REBAR, "REBAR10", 41, 8610.00),
            (PLASTER, "CEMENT", 23, 6095.00),
            (PLASTER, "SAND", 1.88, 2820.00),
            (FOOTING, "CEMENT", 24, 6360.00),
            (FOOTING, "SAND", 1.32, 1980.00),
            (FOOTING, "GRAVEL", 2.64, 4488.00),
        ],
        materials={"CEMENT": 78, "SAND": 5.75},
        grand_total=54697.00,
    ),
}


def run(name, factors):
    case = CASES[name]
    drawing = read_dxf((SAMPLES_DIR / name).read_bytes())
    settings = Settings(
        wall_mode=case["wall_mode"],
        wall_layers=[WallLayer(layer=layer, chb_size=size) for layer, size in case["wall_layers"]],
        opening_layers=[OpeningLayer(layer=layer, kind=kind) for layer, kind in case["opening_layers"]],
    )
    takeoff = compute_takeoff(drawing.polylines, settings, factors)
    return case, drawing, takeoff, compute_bom(takeoff, settings, factors)


@pytest.mark.parametrize("name", CASES)
def test_sample_reads_with_expected_units_and_layers(name, factors):
    case, drawing, _, _ = run(name, factors)
    assert (drawing.units, drawing.units_source) == case["units"]
    # text, dimensions and hatches are not geometry, so their layers don't show up
    assert {p.layer for p in drawing.polylines} == case["layers"]
    for layer, (line_length, *_) in case["walls"].items():
        total = sum(polyline_length(p) for p in drawing.polylines if p.layer == layer)
        assert total == approx(line_length, abs=1e-6)


@pytest.mark.parametrize("name", CASES)
def test_sample_walls(name, factors):
    case, _, takeoff, _ = run(name, factors)
    assert [w.layer for w in takeoff.walls] == [layer for layer, _ in case["wall_layers"]]
    for w, (_, size) in zip(takeoff.walls, case["wall_layers"]):
        _, drawn, gross, gross_area, openings_area, net = case["walls"][w.layer]
        assert w.chb_size == size
        assert w.height_m == 3.0
        assert (w.drawn_length_m, w.gross_length_m, w.gross_area_m2, w.openings_area_m2, w.net_area_m2) == \
            approx((drawn, gross, gross_area, openings_area, net), abs=1e-6)


@pytest.mark.parametrize("name", CASES)
def test_sample_openings(name, factors):
    case, _, takeoff, _ = run(name, factors)
    assert len(takeoff.openings) == len(case["openings"])
    for layer, kind, width, centre, wall in case["openings"]:
        matches = [o for o in takeoff.openings
                   if o.layer == layer and abs(o.center[0] - centre[0]) < 1e-6 and abs(o.center[1] - centre[1]) < 1e-6]
        assert len(matches) == 1, f"expected one {kind} on {layer} centred at {centre}"
        o = matches[0]
        assert (o.kind, o.wall_layer) == (kind, wall)
        assert o.width_m == approx(width, abs=1e-6)
        assert o.height_m == (2.1 if kind == "door" else 1.2)


@pytest.mark.parametrize("name", CASES)
def test_sample_bom(name, factors):
    case, _, _, lines = run(name, factors)
    assert [(ln.section, ln.code) for ln in lines] == [(s, c) for s, c, _, _ in case["bom"]]
    for ln, (_, _, quantity, amount) in zip(lines, case["bom"]):
        assert ln.quantity == approx(quantity, abs=1e-9), f"{ln.section} / {ln.code}"
        assert ln.amount == approx(amount, abs=1e-6), f"{ln.section} / {ln.code}"
    assert round(sum(ln.amount for ln in lines), 2) == approx(case["grand_total"])
    materials = {m.code: m.quantity for m in summarize(lines)}
    for code, quantity in case["materials"].items():
        assert materials[code] == approx(quantity, abs=1e-9)


def test_bungalow_columns(factors):
    """samples/README.md, bungalow-2br "Columns": S-COLS set to Column, as the app guesses it."""
    drawing = read_dxf((SAMPLES_DIR / "bungalow-2br.dxf").read_bytes())
    settings = Settings(column_layers=[ColumnLayer(layer="S-COLS")])
    takeoff = compute_takeoff(drawing.polylines, settings, factors)
    assert [(c.mark, c.width_m, c.depth_m, c.count, c.volume_m3) for c in takeoff.column_types] == [
        ("C1", approx(0.25), approx(0.25), 8, approx(1.5)), ("C2", approx(0.20), approx(0.20), 2, approx(0.24))]
    lines = [(ln.code, ln.quantity, ln.amount) for ln in compute_bom(takeoff, settings, factors)]
    assert lines == [("CEMENT", 16, 4240.0), ("SAND", approx(0.87), approx(1305.0)), ("GRAVEL", approx(1.74), approx(2958.0)),
                     ("REBAR16", 40, 22000.0), ("REBAR10", 29, 6090.0)]
    assert round(sum(amount for *_, amount in lines), 2) == 36593.00
