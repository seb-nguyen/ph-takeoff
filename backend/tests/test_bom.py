"""Bill of materials formulas (API_CONTRACT.md section 3.4).

Takeoffs are built directly from WallResult objects, so these tests only
exercise bom.py. Factors come from the pinned `factors` fixture (conftest.py),
so every expected number below is worked out by hand in its comment and
doesn't change when someone tunes factors.toml.

The standard takeoff used by most tests:

    EXT  6" CHB  gross length 20 m  net area 50 m2
    INT  4" CHB  gross length 16 m  net area 40 m2
    -> A_4in = 40, A_6in = 50, A = 90 m2, L = 36 m
"""

import re
from pathlib import Path

from pytest import approx

from app.bom import BomLine, compute_bom, summarize
from app.factors import load_factors
from app.models import Settings
from app.takeoff import Takeoff, WallResult

MASONRY, REBAR, PLASTER, FOOTING = "Masonry (CHB laying)", "Reinforcement", "Plastering", "Wall footing"


def wall(layer, chb_size, gross_length, net_area, height=3.0):
    """A WallResult as compute_takeoff would build it (bom.py reads CHB size,
    net area and gross length)."""
    gross_area = gross_length * height
    return WallResult(layer=layer, chb_size=chb_size, drawn_length_m=gross_length,
                      gross_length_m=gross_length, height_m=height, gross_area_m2=gross_area,
                      openings_area_m2=gross_area - net_area, net_area_m2=net_area)


def takeoff(*walls):
    return Takeoff(walls=list(walls), openings=[], warnings=[])


STANDARD = takeoff(wall("EXT", "6in", 20.0, 50.0), wall("INT", "4in", 16.0, 40.0))


def lines_by_key(lines):
    """{(section, code): line}; also checks no (section, code) appears twice."""
    keyed = {(ln.section, ln.code): ln for ln in lines}
    assert len(keyed) == len(lines)
    return keyed


def qty(lines, section, code):
    return lines_by_key(lines)[(section, code)].quantity


# --- structure ---------------------------------------------------------------
def test_sections_and_lines_in_contract_order(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    assert [(ln.section, ln.code) for ln in lines] == [
        (MASONRY, "CHB4"), (MASONRY, "CHB6"), (MASONRY, "CEMENT"), (MASONRY, "SAND"),
        (REBAR, "REBAR10"),
        (PLASTER, "CEMENT"), (PLASTER, "SAND"),
        (FOOTING, "CEMENT"), (FOOTING, "SAND"), (FOOTING, "GRAVEL"),
    ]


def test_description_and_unit_come_from_items(factors):
    factors["items"]["CHB4"]["description"] = "Test block, 4 inch"
    lines = compute_bom(STANDARD, Settings(), factors)
    for ln in lines:
        assert ln.description == factors["items"][ln.code]["description"]
        assert ln.unit == factors["items"][ln.code]["unit"]
    assert lines[0].description == "Test block, 4 inch"


# --- 1. Masonry ----------------------------------------------------------------
def test_chb_pieces_for_a_4in_and_6in_mix(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    assert qty(lines, MASONRY, "CHB4") == 525  # 40 m2 * 12.5 * 1.05 = 525.0 exactly -> 525
    assert qty(lines, MASONRY, "CHB6") == 657  # 50 m2 * 12.5 * 1.05 = 656.25 -> ceil 657


def test_chb_sizes_are_summed_per_size(factors):
    # two 6" layers: A_6in = 30 + 20 = 50 m2 -> 50 * 12.5 * 1.05 = 656.25 -> 657
    t = takeoff(wall("A", "6in", 12.0, 30.0), wall("B", "6in", 8.0, 20.0))
    lines = compute_bom(t, Settings(), factors)
    assert qty(lines, MASONRY, "CHB6") == 657
    assert (MASONRY, "CHB4") not in lines_by_key(lines)


def test_laying_mortar_cement_and_sand(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    # V = 40 * 0.0435 + 50 * 0.0844 = 1.74 + 4.22 = 5.96 m3 (class B mortar)
    assert qty(lines, MASONRY, "CEMENT") == 72          # 5.96 * 12 = 71.52 -> 72 bags
    assert qty(lines, MASONRY, "SAND") == approx(5.96)  # 5.96 * 1.0 = 5.96 m3


def test_laying_mortar_class_comes_from_factors(factors):
    factors["chb"]["laying_mortar_class"] = "A"
    lines = compute_bom(STANDARD, Settings(), factors)
    assert qty(lines, MASONRY, "CEMENT") == 108  # 5.96 * 18 (class A) = 107.28 -> 108
    assert qty(lines, PLASTER, "CEMENT") == 35   # plaster still uses its own class B


# --- 2. Reinforcement --------------------------------------------------------------
def test_rebar(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    # 90 m2 * (2.13 + 1.80) * 1.05 / 6.0 = 90 * 3.93 * 1.05 / 6 = 61.8975 -> 62 bars
    assert qty(lines, REBAR, "REBAR10") == 62


def test_rebar_uses_bar_length(factors):
    factors["rebar"]["bar_length_m"] = 12.0
    lines = compute_bom(STANDARD, Settings(), factors)
    assert qty(lines, REBAR, "REBAR10") == 31  # 90 * 3.93 * 1.05 / 12 = 30.94875 -> 31


# --- 3. Plastering ------------------------------------------------------------------
def test_plaster_two_faces(factors):
    lines = compute_bom(STANDARD, Settings(plaster_faces=2), factors)
    # V = 90 m2 * 2 faces * 0.016 m = 2.88 m3 (class B)
    assert qty(lines, PLASTER, "CEMENT") == 35          # 2.88 * 12 = 34.56 -> 35
    assert qty(lines, PLASTER, "SAND") == approx(2.88)


def test_plaster_one_face(factors):
    lines = compute_bom(STANDARD, Settings(plaster_faces=1), factors)
    # V = 90 * 1 * 0.016 = 1.44 m3
    assert qty(lines, PLASTER, "CEMENT") == 18          # 1.44 * 12 = 17.28 -> 18
    assert qty(lines, PLASTER, "SAND") == approx(1.44)


def test_plaster_mortar_class_comes_from_factors(factors):
    factors["plaster"]["mortar_class"] = "A"
    lines = compute_bom(STANDARD, Settings(), factors)
    assert qty(lines, PLASTER, "CEMENT") == 52  # 2.88 * 18 = 51.84 -> 52
    assert qty(lines, MASONRY, "CEMENT") == 72  # laying mortar unchanged (class B)


def test_plaster_faces_zero_skips_section(factors):
    lines = compute_bom(STANDARD, Settings(plaster_faces=0), factors)
    assert PLASTER not in {ln.section for ln in lines}
    assert {ln.section for ln in lines} == {MASONRY, REBAR, FOOTING}


# --- 4. Wall footing --------------------------------------------------------------------
def test_footing(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    # V = L * width * thickness = 36 m * 0.60 * 0.20 = 4.32 m3 (class A concrete)
    assert qty(lines, FOOTING, "CEMENT") == 39            # 4.32 * 9 = 38.88 -> 39
    assert qty(lines, FOOTING, "SAND") == approx(2.16)    # 4.32 * 0.5 = 2.16
    assert qty(lines, FOOTING, "GRAVEL") == approx(4.32)  # 4.32 * 1.0 = 4.32


def test_footing_concrete_class_comes_from_factors(factors):
    factors["footing"]["concrete_class"] = "B"
    lines = compute_bom(STANDARD, Settings(), factors)
    assert qty(lines, FOOTING, "CEMENT") == 33  # 4.32 * 7.5 = 32.4 -> 33


def test_no_footing_skips_section_and_gravel(factors):
    lines = compute_bom(STANDARD, Settings(include_footing=False), factors)
    assert FOOTING not in {ln.section for ln in lines}
    assert "GRAVEL" not in {ln.code for ln in lines}


# --- rounding ------------------------------------------------------------------------------
def test_rounding_is_up_not_to_nearest(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    assert qty(lines, MASONRY, "CHB6") == 657   # 656.25: round() would give 656
    assert qty(lines, REBAR, "REBAR10") == 62   # 61.8975


def test_m3_rounds_up_to_two_decimals(factors):
    # A_4in = 10 m2 with 0.0123 m3 mortar per m2 -> V = 0.123 m3 -> sand ceil2 = 0.13 (round() gives 0.12)
    factors["chb"]["sizes"]["4in"]["mortar_m3_per_m2"] = 0.0123
    lines = compute_bom(takeoff(wall("W", "4in", 5.0, 10.0)), Settings(), factors)
    assert qty(lines, MASONRY, "SAND") == approx(0.13)


def test_epsilon_keeps_whole_numbers_whole(factors):
    # 8 m2 * 12.5 * 1.10 = 110 exactly, but in floating point 8 * 12.5 * 1.1 is
    # 110.00000000000001, which a plain ceil() turns into 111.
    factors["chb"]["waste"] = 0.10
    lines = compute_bom(takeoff(wall("W", "4in", 4.0, 8.0)), Settings(), factors)
    assert qty(lines, MASONRY, "CHB4") == 110


def test_epsilon_keeps_m3_on_the_cent(factors):
    # 1 m2 * 0.07 m3/m2 = 0.07 m3 exactly, but 0.07 * 100 is 7.000000000000001
    # in floating point, which a plain ceil(x * 100) / 100 turns into 0.08.
    factors["chb"]["sizes"]["4in"]["mortar_m3_per_m2"] = 0.07
    lines = compute_bom(takeoff(wall("W", "4in", 1.0, 1.0)), Settings(), factors)
    assert qty(lines, MASONRY, "SAND") == approx(0.07)
    assert qty(lines, MASONRY, "CEMENT") == 1  # 0.07 * 12 = 0.84 -> 1 bag


def test_rounding_happens_per_line(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    # cement per line: 71.52 -> 72, 34.56 -> 35, 38.88 -> 39: 146 bags.
    # (Rounding the total instead would give ceil(144.96) = 145.)
    assert sum(ln.quantity for ln in lines if ln.code == "CEMENT") == 146


# --- prices and amounts -------------------------------------------------------------------
STANDARD_AMOUNTS = [
    (MASONRY, "CHB4", 525, 16.0, 8400.00),      # 525 * 16
    (MASONRY, "CHB6", 657, 22.0, 14454.00),     # 657 * 22
    (MASONRY, "CEMENT", 72, 265.0, 19080.00),   # 72 * 265
    (MASONRY, "SAND", 5.96, 1500.0, 8940.00),   # 5.96 * 1500
    (REBAR, "REBAR10", 62, 210.0, 13020.00),    # 62 * 210
    (PLASTER, "CEMENT", 35, 265.0, 9275.00),    # 35 * 265
    (PLASTER, "SAND", 2.88, 1500.0, 4320.00),   # 2.88 * 1500
    (FOOTING, "CEMENT", 39, 265.0, 10335.00),   # 39 * 265
    (FOOTING, "SAND", 2.16, 1500.0, 3240.00),   # 2.16 * 1500
    (FOOTING, "GRAVEL", 4.32, 1700.0, 7344.00),  # 4.32 * 1700
]
STANDARD_GRAND_TOTAL = 98408.00  # sum of the amounts above


def test_quantities_prices_and_amounts_with_default_prices(factors):
    lines = compute_bom(STANDARD, Settings(), factors)
    actual = [(ln.section, ln.code, ln.quantity, ln.unit_price, ln.amount) for ln in lines]
    assert len(actual) == len(STANDARD_AMOUNTS)
    for got, want in zip(actual, STANDARD_AMOUNTS):
        assert got[:2] == want[:2]
        assert got[2:] == approx(want[2:])
    assert sum(ln.amount for ln in lines) == approx(STANDARD_GRAND_TOTAL)


def test_price_override_beats_default_and_unknown_codes_are_ignored(factors):
    s = Settings(prices={"CEMENT": 250.0, "NOT_A_CODE": 1.0})
    lines = compute_bom(STANDARD, s, factors)
    cement = [ln for ln in lines if ln.code == "CEMENT"]
    assert [ln.unit_price for ln in cement] == [250.0, 250.0, 250.0]
    assert [ln.amount for ln in cement] == approx([18000.0, 8750.0, 9750.0])  # 72, 35, 39 bags * 250
    # everything else keeps its factors.toml price
    assert lines_by_key(lines)[(MASONRY, "CHB6")].unit_price == 22.0
    assert "NOT_A_CODE" not in {ln.code for ln in lines}


def test_amount_is_rounded_to_cents(factors):
    lines = compute_bom(STANDARD, Settings(prices={"CEMENT": 10.333}), factors)
    assert lines_by_key(lines)[(MASONRY, "CEMENT")].amount == approx(743.98, abs=1e-9)  # 72 * 10.333 = 743.976


# --- zero quantities ---------------------------------------------------------------------------
def test_zero_quantity_lines_are_omitted(factors):
    lines = compute_bom(takeoff(wall("EXT", "6in", 20.0, 50.0)), Settings(), factors)
    assert "CHB4" not in {ln.code for ln in lines}  # no 4" walls -> no CHB4 line at all
    assert all(ln.quantity > 0 for ln in lines)


def test_empty_takeoff_gives_empty_bom(factors):
    assert compute_bom(takeoff(), Settings(), factors) == []


# --- summarize (the materials table) -------------------------------------------------------------
def test_summarize_aggregates_by_code_in_order_of_first_appearance(factors):
    materials = summarize(compute_bom(STANDARD, Settings(), factors))
    assert [m.code for m in materials] == ["CHB4", "CHB6", "CEMENT", "SAND", "REBAR10", "GRAVEL"]
    assert all(m.section == "" for m in materials)
    m = {x.code: x for x in materials}
    assert m["CEMENT"].quantity == 146                  # 72 + 35 + 39
    assert m["CEMENT"].amount == approx(38690.00)       # 19080 + 9275 + 10335
    assert m["CEMENT"].unit_price == 265.0
    assert m["CEMENT"].unit == "bags"
    assert m["SAND"].quantity == approx(11.0)           # 5.96 + 2.88 + 2.16
    assert m["SAND"].amount == approx(16500.00)         # 8940 + 4320 + 3240
    assert m["GRAVEL"].quantity == approx(4.32)
    assert m["CHB4"].quantity == 525
    # the grand total is the same whether summed by line or by material
    assert sum(x.amount for x in materials) == approx(STANDARD_GRAND_TOTAL)


def test_summarize_hand_made_lines():
    lines = [
        BomLine("S1", "CEMENT", "Cement", "bags", 10, 265.0, 2650.0),
        BomLine("S1", "SAND", "Sand", "m3", 1.25, 1500.0, 1875.0),
        BomLine("S2", "CEMENT", "Cement", "bags", 4, 265.0, 1060.0),
    ]
    materials = summarize(lines)
    assert [(m.section, m.code) for m in materials] == [("", "CEMENT"), ("", "SAND")]
    assert (materials[0].quantity, materials[0].amount) == approx((14, 3710.0))  # 10 + 4, 2650 + 1060
    assert (materials[1].quantity, materials[1].amount) == approx((1.25, 1875.0))
    assert (lines[0].section, lines[0].quantity) == ("S1", 10)  # the input lines are left alone
    assert summarize([]) == []


# --- factors.toml -------------------------------------------------------------------------------
def test_default_factors_file_has_every_key_the_math_needs():
    f = load_factors()  # the real file, not pinned
    for key in ("pieces_per_m2", "waste", "laying_mortar_class"):
        assert key in f["chb"]
    for size in ("4in", "6in"):
        assert {"label", "thickness_m", "mortar_m3_per_m2"} <= set(f["chb"]["sizes"][size])
    for cls in (f["chb"]["laying_mortar_class"], f["plaster"]["mortar_class"]):
        assert {"cement_bags_per_m3", "sand_m3_per_m3"} <= set(f["mortar"]["classes"][cls])
    assert {"thickness_m", "mortar_class"} <= set(f["plaster"])
    assert {"bar_length_m", "vertical_m_per_m2", "horizontal_m_per_m2", "waste"} <= set(f["rebar"])
    assert {"width_m", "thickness_m", "concrete_class"} <= set(f["footing"])
    concrete = f["concrete"]["classes"][f["footing"]["concrete_class"]]
    assert {"cement_bags_per_m3", "sand_m3_per_m3", "gravel_m3_per_m3"} <= set(concrete)
    assert f["openings"]["cluster_tolerance_m"] > 0
    # every BOM item exists, with the unit its rounding rule expects and a sane price
    units = {"CHB4": "pcs", "CHB6": "pcs", "CEMENT": "bags", "SAND": "m3", "GRAVEL": "m3", "REBAR10": "pcs"}
    for code, unit in units.items():
        item = f["items"][code]
        assert item["unit"] == unit
        assert item["description"]
        assert item["price"] > 0


def test_load_factors_from_a_custom_path(tmp_path):
    default = load_factors()
    # a copy of the shipped file with one value changed
    text = (Path(__file__).resolve().parents[1] / "app" / "factors.toml").read_text(encoding="utf-8")
    custom = tmp_path / "factors.toml"
    custom.write_text(re.sub(r"(?m)^pieces_per_m2\s*=\s*[\d.]+", "pieces_per_m2 = 99.0", text), encoding="utf-8")
    assert load_factors(custom)["chb"]["pieces_per_m2"] == 99.0
    assert load_factors(str(custom))["chb"]["pieces_per_m2"] == 99.0
    # loading a custom file doesn't change the defaults
    assert load_factors()["chb"]["pieces_per_m2"] == default["chb"]["pieces_per_m2"]

