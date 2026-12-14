"""Specs set in the app (factors.with_overrides) and the project cost summary
(bom.cost_summary). Expected numbers are worked out by hand in the comments,
from the pinned factors (conftest.py) and test_bom's standard takeoff:

    EXT  6" CHB  gross length 20 m  net area 50 m2
    INT  4" CHB  gross length 16 m  net area 40 m2
    -> A = 90 m2, L = 36 m
"""

import pytest
from pytest import approx

from app.bom import compute_bom, cost_summary
from app.factors import current_specs, load_factors, with_overrides
from app.models import Markups, Settings, Specs
from tests.test_bom import FOOTING, MASONRY, PLASTER, REBAR, STANDARD, qty


def bom(factors, **specs):
    s = Settings(specs=Specs(**specs))
    return compute_bom(STANDARD, s, with_overrides(factors, s))


# --- specs -------------------------------------------------------------------------------------
def test_no_specs_changes_nothing(factors):
    assert with_overrides(factors, Settings()) == factors
    assert bom(factors) == compute_bom(STANDARD, Settings(), factors)


def test_with_overrides_leaves_the_input_alone(factors):
    before = repr(factors)
    with_overrides(factors, Settings(specs=Specs(chb_waste=0.10, footing_width_m=1.0)))
    assert repr(factors) == before


def test_chb_waste(factors):
    # 4": 40 x 12.5 x 1.10 = 550; 6": 50 x 12.5 x 1.10 = 687.5 -> 688
    lines = bom(factors, chb_waste=0.10)
    assert (qty(lines, MASONRY, "CHB4"), qty(lines, MASONRY, "CHB6")) == (550, 688)


def test_laying_mortar_class(factors):
    # V = 40 x 0.0435 + 50 x 0.0844 = 1.74 + 4.22 = 5.96 m3; class A: 18 bags/m3 -> 107.28 -> 108
    assert qty(bom(factors, laying_mortar_class="A"), MASONRY, "CEMENT") == 108


def test_plaster_thickness_and_class(factors):
    # V = 90 m2 x 2 faces x 0.020 = 3.6 m3; class A 18 bags -> 64.8 -> 65; sand 3.6
    lines = bom(factors, plaster_thickness_m=0.020, plaster_mortar_class="A")
    assert (qty(lines, PLASTER, "CEMENT"), qty(lines, PLASTER, "SAND")) == (65, approx(3.6))


def test_rebar_vertical_spacing_picks_its_table_row(factors):
    # 0.40 m: 2.93 m/m2 -> 90 x (2.93 + 1.80) x 1.05 / 6 = 74.4975 -> 75 bars (default 0.60: 62)
    assert qty(bom(factors, rebar_vertical_spacing="0.40"), REBAR, "REBAR10") == 75


def test_rebar_horizontal_every_two_courses(factors):
    # 2.70 m/m2 -> 90 x (2.13 + 2.70) x 1.05 / 6 = 76.0725 -> 77 bars
    assert qty(bom(factors, rebar_horizontal_every="2"), REBAR, "REBAR10") == 77


def test_rebar_bar_length_and_waste(factors):
    # 90 x 3.93 x 1.10 / 9 = 43.23 -> 44 bars
    assert qty(bom(factors, rebar_bar_length_m=9.0, rebar_waste=0.10), REBAR, "REBAR10") == 44


def test_footing_size_and_class(factors):
    # V = 36 x 0.50 x 0.25 = 4.5 m3; class B 7.5 bags -> 33.75 -> 34; sand 2.25; gravel 4.5
    lines = bom(factors, footing_width_m=0.50, footing_thickness_m=0.25, footing_concrete_class="B")
    assert qty(lines, FOOTING, "CEMENT") == 34
    assert (qty(lines, FOOTING, "SAND"), qty(lines, FOOTING, "GRAVEL")) == approx((2.25, 4.5))


@pytest.mark.parametrize("specs", [
    {"laying_mortar_class": "Z"}, {"plaster_mortar_class": "AA"}, {"footing_concrete_class": "D"},
    {"rebar_vertical_spacing": "0.50"}, {"rebar_horizontal_every": "5"},
])
def test_unknown_class_or_spacing_is_refused(factors, specs):
    with pytest.raises(ValueError, match="Unknown"):
        with_overrides(factors, Settings(specs=Specs(**specs)))


@pytest.mark.parametrize("specs", [{"chb_waste": -0.01}, {"chb_waste": 0.6}, {"plaster_thickness_m": 0},
                                   {"footing_width_m": 5}, {"rebar_bar_length_m": 20}])
def test_out_of_range_specs_are_refused(specs):
    with pytest.raises(ValueError):
        Specs(**specs)


def test_default_spacing_rows_match_the_default_bar_lengths():
    # factors.toml states the defaults twice (the m/m2 values and the chosen
    # table row); they must agree or the app would show one spacing and use another.
    r = load_factors()["rebar"]
    assert r["vertical_options"][r["vertical_spacing"]] == r["vertical_m_per_m2"]
    assert r["horizontal_options"][r["horizontal_every"]] == r["horizontal_m_per_m2"]


def test_current_specs_round_trips():
    f = load_factors()
    specs = current_specs(f)
    assert set(specs) == set(Specs.model_fields)
    assert with_overrides(f, Settings(specs=Specs(**specs))) == f


# --- cost summary ------------------------------------------------------------------------------
def test_cost_summary_hand_checked():
    markups = {"labor_pct": 40, "contingency_pct": 5, "overhead_profit_pct": 10, "vat_pct": 12}
    s = cost_summary(100_000, markups, net_area_m2=90)
    # B = 40% of 100,000; C = 140,000; D = 5% of C; E = 10% of C; F = 161,000; G = 12% of F
    assert (s["labor"], s["direct_cost"], s["contingency"], s["overhead_profit"]) == (40_000, 140_000, 7_000, 14_000)
    assert (s["subtotal"], s["vat"], s["total"]) == (161_000, 19_320, 180_320)
    assert s["cost_per_m2"] == 2003.56  # 180,320 / 90 = 2,003.555...
    assert s["labor_pct"] == 40


def test_cost_summary_rounds_each_amount_to_centavos():
    # labor 33.33 x 15% = 4.9995 -> 5.00; subtotal 38.33; VAT 38.33 x 12% = 4.5996 -> 4.60; total 42.93
    s = cost_summary(33.33, {"labor_pct": 15, "contingency_pct": 0, "overhead_profit_pct": 0, "vat_pct": 12}, 0)
    assert (s["labor"], s["subtotal"], s["vat"], s["total"]) == (5.0, 38.33, 4.6, 42.93)
    assert s["cost_per_m2"] is None  # no wall area


def test_markups_from_settings_override_the_file(factors):
    f = with_overrides(factors, Settings(markups=Markups(vat_pct=0, labor_pct=30)))
    assert (f["markups"]["vat_pct"], f["markups"]["labor_pct"]) == (0, 30)
    assert f["markups"]["contingency_pct"] == factors["markups"]["contingency_pct"]
