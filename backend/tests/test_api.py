"""HTTP API (API_CONTRACT.md sections 1 and 2), through FastAPI's TestClient.

These tests check the wiring and the response shapes. The math itself is
pinned down in test_takeoff.py / test_bom.py / test_samples.py; here BOM
numbers are compared with the backend's own functions run on the live
factors.toml, so retuning factors.toml doesn't break them.
"""

import io
import json
from pathlib import Path

import ezdxf
import openpyxl
import pytest
from fastapi.testclient import TestClient
from pytest import approx

from app.bom import compute_bom
from app.dxf_reader import read_dxf
from app.factors import load_factors
from app.main import app
from app.models import Settings
from app.takeoff import compute_takeoff

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
SIMPLE_ROOM = (SAMPLES_DIR / "simple-room.dxf").read_bytes()

client = TestClient(app)

# simple-room.dxf: one 6" wall layer, one door, one window (see samples/README.md)
ROOM_SETTINGS = {
    "project_name": "Test room",
    "wall_layers": [{"layer": "A-WALL", "chb_size": "6in"}],
    "opening_layers": [{"layer": "A-DOOR", "kind": "door"}, {"layer": "A-WINDOW", "kind": "window"}],
}


def upload(data=SIMPLE_ROOM, filename="simple-room.dxf"):
    return {"file": (filename, data, "application/dxf")}


def post(path, settings=None, data=SIMPLE_ROOM, filename="simple-room.dxf"):
    form = {"settings": json.dumps(ROOM_SETTINGS if settings is None else settings)}
    return client.post(path, files=upload(data, filename), data=form)


# --- simple GETs ---------------------------------------------------------------
def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_defaults():
    r = client.get("/api/defaults")
    assert r.status_code == 200
    body = r.json()
    assert body["settings"] == Settings().model_dump()
    assert body["settings"]["wall_height_m"] == 3.0
    f = load_factors()
    # items in factors.toml file order, with their default prices
    assert [i["code"] for i in body["items"]] == ["CHB4", "CHB6", "CEMENT", "SAND", "GRAVEL", "REBAR10",
                                                   "REBAR12", "REBAR16", "REBAR20"]
    for item in body["items"]:
        source = f["items"][item["code"]]
        assert item == {"code": item["code"], "description": source["description"],
                        "unit": source["unit"], "unit_price": source["price"]}
    assert body["chb_sizes"] == [
        {"code": "4in", "label": f["chb"]["sizes"]["4in"]["label"], "thickness_m": 0.10},
        {"code": "6in", "label": f["chb"]["sizes"]["6in"]["label"], "thickness_m": 0.15},
    ]


def test_samples_list():
    r = client.get("/api/samples")
    assert r.status_code == 200
    names = r.json()["samples"]
    assert names == sorted(p.name for p in SAMPLES_DIR.glob("*.dxf"))
    assert {"simple-room.dxf", "bungalow-2br.dxf", "cabin-meters.dxf"} <= set(names)


def test_get_sample_file():
    r = client.get("/api/samples/simple-room.dxf")
    assert r.status_code == 200
    assert r.content == SIMPLE_ROOM


@pytest.mark.parametrize("name", [
    "..%5Cbackend%5Capp%5Cfactors.toml",    # ..\backend\app\factors.toml (Windows separator)
    "..%2Fbackend%2Fapp%2Ffactors.toml",    # ../backend/app/factors.toml
    "%2E%2E%2FPLAN.md",                      # ../PLAN.md
    "..",
    "README.md",                             # exists in samples/, but isn't a sample DXF
    "no-such-plan.dxf",
])
def test_get_sample_rejects_anything_but_a_listed_sample(name):
    r = client.get(f"/api/samples/{name}")
    assert r.status_code in (400, 404)
    assert b"[chb]" not in r.content and b"# PH Takeoff" not in r.content


# --- parse ---------------------------------------------------------------------------
def test_parse_simple_room():
    r = client.post("/api/parse", files=upload())
    assert r.status_code == 200
    body = r.json()
    assert body["filename"] == "simple-room.dxf"
    assert (body["units"], body["units_source"]) == ("mm", "header")
    assert body["bounds"] == approx({"min_x": 0.0, "min_y": 0.0, "max_x": 4.15, "max_y": 3.15})
    # only layers with geometry, sorted by name (text and dimension layers are left out)
    assert [x["name"] for x in body["layers"]] == ["A-DOOR", "A-FURN", "A-WALL", "A-WINDOW"]
    wall = next(x for x in body["layers"] if x["name"] == "A-WALL")
    # both faces minus the gaps: 14.60 + 13.40 - 4.20 = 23.80 m in 2 polylines + 6 lines
    assert wall == {"name": "A-WALL", "entity_count": 8, "total_length_m": 23.8}
    assert len(body["geometry"]) == sum(x["entity_count"] for x in body["layers"])
    for g in body["geometry"]:
        assert set(g) == {"layer", "points", "closed"}
        for x, y in g["points"]:
            assert x == round(x, 3) and y == round(y, 3)  # metres, 3 decimals


def test_parse_units_override():
    r = client.post("/api/parse", files=upload(), data={"units": "m"})
    assert r.status_code == 200
    body = r.json()
    assert (body["units"], body["units_source"]) == ("m", "user")
    assert body["bounds"]["max_x"] == approx(4150.0)  # the mm numbers read as metres


def test_parse_cabin_guesses_metres():
    data = (SAMPLES_DIR / "cabin-meters.dxf").read_bytes()
    r = client.post("/api/parse", files=upload(data, "cabin-meters.dxf"))
    assert r.status_code == 200
    body = r.json()
    assert (body["units"], body["units_source"]) == ("m", "guessed")
    assert body["bounds"] == approx({"min_x": 0.0, "min_y": 0.0, "max_x": 5.05, "max_y": 4.05})


# --- estimate ---------------------------------------------------------------------------
def test_estimate_simple_room():
    r = post("/api/estimate")
    assert r.status_code == 200
    body = r.json()
    assert set(body) >= {"units", "walls", "openings", "bom", "materials", "totals", "warnings"}
    assert body["units"] == "mm"

    # walls: the hand-checked takeoff from samples/README.md
    assert body["walls"] == [{
        "layer": "A-WALL", "chb_size": "6in", "drawn_length_m": 11.9, "gross_length_m": 14.0,
        "height_m": 3.0, "gross_area_m2": 42.0, "openings_area_m2": 3.33, "net_area_m2": 38.67, "footing": True,
        "wall_mode": "double_line",
    }]
    assert body["detected_wall_modes"] == {"A-WALL": "double_line"}
    assert body["totals"]["net_wall_area_m2"] == approx(38.67)
    door, window = sorted(body["openings"], key=lambda o: o["layer"])
    assert (door["layer"], door["kind"], door["wall_layer"]) == ("A-DOOR", "door", "A-WALL")
    assert (door["width_m"], door["height_m"], door["area_m2"]) == approx((0.9, 2.1, 1.89))
    assert door["center"] == approx([1.45, 0.6], abs=0.01)  # centre rounding is not specified
    assert (window["layer"], window["kind"], window["wall_layer"]) == ("A-WINDOW", "window", "A-WALL")
    assert (window["width_m"], window["height_m"], window["area_m2"]) == approx((1.2, 1.2, 1.44))
    assert window["center"] == approx([2.1, 3.075], abs=0.01)
    # spans on the 0.15 m wall's centreline; a span's direction follows the wall segment
    assert (door["span"], door["thickness_m"]) == ([[1.0, 0.075], [1.9, 0.075]], 0.15)
    assert (sorted(window["span"]), window["thickness_m"]) == ([[1.5, 3.075], [2.7, 3.075]], 0.15)

    # bom: same lines as running the backend's functions with the live factors
    f = load_factors()
    settings = Settings(**ROOM_SETTINGS)
    expected = compute_bom(compute_takeoff(read_dxf(SIMPLE_ROOM).polylines, settings, f), settings, f)
    assert [(b["section"], b["code"], b["quantity"], b["unit_price"]) for b in body["bom"]] == \
        [(ln.section, ln.code, approx(ln.quantity), ln.unit_price) for ln in expected]
    for b in body["bom"]:
        assert set(b) == {"section", "code", "description", "unit", "quantity", "unit_price", "amount"}
        assert b["amount"] == approx(round(b["quantity"] * b["unit_price"], 2))

    # materials: bom aggregated by code; grand total = sum of bom amounts
    codes = list(dict.fromkeys(b["code"] for b in body["bom"]))
    assert [m["code"] for m in body["materials"]] == codes
    for m in body["materials"]:
        assert m["quantity"] == approx(sum(b["quantity"] for b in body["bom"] if b["code"] == m["code"]))
        assert m["amount"] == approx(sum(b["amount"] for b in body["bom"] if b["code"] == m["code"]))
    assert body["totals"]["grand_total"] == approx(round(sum(b["amount"] for b in body["bom"]), 2))


def test_estimate_price_override():
    r = post("/api/estimate", {**ROOM_SETTINGS, "prices": {"CHB6": 25.0, "UNKNOWN": 5.0}})
    assert r.status_code == 200
    chb6 = next(b for b in r.json()["bom"] if b["code"] == "CHB6")
    assert chb6["unit_price"] == 25.0
    assert chb6["amount"] == approx(round(chb6["quantity"] * 25.0, 2))


def test_estimate_without_wall_layers_warns():
    r = post("/api/estimate", {"opening_layers": ROOM_SETTINGS["opening_layers"]})
    assert r.status_code == 200
    body = r.json()
    assert body["walls"] == []
    assert all(o["wall_layer"] is None for o in body["openings"])
    assert body["warnings"]


# --- export ---------------------------------------------------------------------------------
def test_export_xlsx():
    r = post("/api/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert 'filename="simple-room-estimate.xlsx"' in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Estimate", "Materials Summary", "Takeoff", "Door & Window Schedule", "Factors"]
    values = {c.value for row in wb["Estimate"].iter_rows() for c in row if c.value is not None}
    assert "BILL OF MATERIALS AND COST ESTIMATE" in values
    assert {"TOTAL MATERIALS COST", "PROJECT COST SUMMARY", "GRAND TOTAL (F + G)"} <= values
    assert any(isinstance(v, str) and "Test room" in v for v in values)
    assert any(isinstance(v, str) and v.startswith("=") for v in values)  # amounts are formulas


def test_excel_formulas_give_the_same_totals_as_the_api():
    settings = {**ROOM_SETTINGS, "markups": {"labor_pct": 35, "contingency_pct": 7.5, "vat_pct": 0}}
    summary = post("/api/estimate", settings).json()["cost_summary"]
    ws = openpyxl.load_workbook(io.BytesIO(post("/api/export", settings).content))["Estimate"]
    row_of = {ws.cell(r, 2).value: r for r in range(1, ws.max_row + 1)}
    value = lambda label: excel_value(ws, f"F{row_of[label]}")
    assert value("TOTAL MATERIALS COST") == approx(summary["materials"])
    assert value("Labor (% of A)") == approx(summary["labor"])
    assert value("Direct cost (A + B)") == approx(summary["direct_cost"])
    assert value("VAT (% of F)") == 0
    assert value("GRAND TOTAL (F + G)") == approx(summary["total"])
    # the rates sit in column E as fractions, so they can be edited in Excel
    assert ws.cell(row_of["Contingency (% of C)"], 5).value == approx(0.075)


def excel_value(ws, ref):
    """Evaluate a cell the way Excel would, for the few functions the estimate uses
    (+, *, SUM over cells and ranges, ROUND). openpyxl itself doesn't calculate."""
    import re
    value = ws[ref].value
    if not (isinstance(value, str) and value.startswith("=")):
        return value or 0

    def rng(a, b):
        return [excel_value(ws, f"{a[0]}{r}") for r in range(int(a[1:]), int(b[1:]) + 1)]
    expr = re.sub(r"([A-Z]\d+):([A-Z]\d+)", r'*rng("\1","\2")', value[1:])
    expr = re.sub(r'(?<!")\b([A-Z]\d+)\b(?!")', r'excel_value(ws,"\1")', expr)
    expr = expr.replace("SUM(", "_sum(").replace("ROUND(", "round(")
    return eval(expr, {"excel_value": excel_value, "ws": ws, "rng": rng,
                       "_sum": lambda *xs: sum(x for v in xs for x in (v if isinstance(v, list) else [v])),
                       "round": round})


# --- bad input ---------------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/api/parse", "/api/estimate", "/api/export"])
def test_unreadable_file_is_400(path):
    r = post(path, data=b"this is not a dxf", filename="broken.dxf")
    assert r.status_code == 400
    assert r.json()["detail"]


@pytest.mark.parametrize("path", ["/api/estimate", "/api/export"])
def test_negative_price_is_rejected(path):
    r = post(path, {**ROOM_SETTINGS, "prices": {"CHB6": -5.0}})
    assert r.status_code in (400, 422)


@pytest.mark.parametrize("settings", [
    "not json at all",
    json.dumps({"wall_height_m": 0}),            # must be > 0
    json.dumps({"plaster_faces": 3}),            # 0..2
    json.dumps({"wall_layers": [{"layer": "A-WALL", "chb_size": "8in"}]}),
])
def test_invalid_settings_are_rejected(settings):
    r = client.post("/api/estimate", files=upload(), data={"settings": settings})
    assert r.status_code in (400, 422)


def test_file_over_20_mb_is_413():
    r = client.post("/api/parse", files=upload(b"0" * (20 * 1024 * 1024 + 1), "huge.dxf"))
    assert r.status_code == 413


# --- review fixes ----------------------------------------------------------------------------
@pytest.mark.parametrize("roles", [
    {"wall_layers": [{"layer": "A-WALL", "chb_size": "6in"}] * 2},             # counted twice
    {"wall_layers": [{"layer": "A-WALL"}], "opening_layers": [{"layer": "A-WALL", "kind": "door"}]},
])
def test_a_layer_can_have_only_one_role(roles):
    assert post("/api/estimate", {**ROOM_SETTINGS, **roles}).status_code == 400


def test_absurd_price_is_rejected_not_a_500():
    # 1e306 x 1247 pcs overflows to Infinity, which JSON can't carry.
    assert post("/api/estimate", {**ROOM_SETTINGS, "prices": {"CHB6": 1e306}}).status_code == 400


def test_user_text_starting_with_equals_stays_text_in_excel():
    r = post("/api/export", {**ROOM_SETTINGS, "project_name": "=HYPERLINK(\"http://x\")"})
    cell = openpyxl.load_workbook(io.BytesIO(r.content))["Estimate"]["B3"]
    assert (cell.value, cell.data_type) == ('=HYPERLINK("http://x")', "s")


def test_oversized_body_is_refused_from_its_content_length():
    r = client.post("/api/parse", content=b"x", headers={"content-length": str(30 * 1024 * 1024)})
    assert r.status_code == 413

# --- region ------------------------------------------------------------------------------------
def test_region_with_max_below_min_is_rejected():
    region = {"min_x": 5, "min_y": 0, "max_x": 1, "max_y": 10}
    assert post("/api/estimate", {**ROOM_SETTINGS, "region": region}).status_code == 400


def test_region_round_trips_through_estimate():
    whole = post("/api/estimate").json()
    around = {"min_x": -100, "min_y": -100, "max_x": 100, "max_y": 100}  # simple-room is ~4 x 3 m at the origin
    body = post("/api/estimate", {**ROOM_SETTINGS, "region": around}).json()
    assert (body["walls"], body["totals"]) == (whole["walls"], whole["totals"])

    far = {"min_x": 500, "min_y": 500, "max_x": 501, "max_y": 501}
    body = post("/api/estimate", {**ROOM_SETTINGS, "region": far}).json()
    assert body["totals"]["net_wall_area_m2"] == 0
    assert "No wall lines inside the selected area." in body["warnings"]


# --- specs and the project cost ------------------------------------------------------------------
def test_defaults_carry_the_specs_and_their_choices():
    body = client.get("/api/defaults").json()
    f = load_factors()
    assert body["specs"]["laying_mortar_class"] == f["chb"]["laying_mortar_class"]
    assert body["specs"]["rebar_vertical_spacing"] == f["rebar"]["vertical_spacing"]
    assert body["markups"] == f["markups"]
    options = body["spec_options"]
    assert [c["code"] for c in options["mortar_classes"]] == list(f["mortar"]["classes"])
    assert {"code": "A", "mix": "1:2:4"} in options["concrete_classes"]
    assert options["rebar_vertical_spacings"] == ["0.40", "0.60", "0.80"]
    assert options["rebar_horizontal_every"] == ["2", "3", "4"]


def test_specs_change_the_estimate():
    base = post("/api/estimate").json()
    denser = post("/api/estimate", {**ROOM_SETTINGS, "specs": {"rebar_vertical_spacing": "0.40"}}).json()
    rebar = lambda body: next(m["quantity"] for m in body["materials"] if m["code"] == "REBAR10")
    assert rebar(denser) > rebar(base)
    assert denser["walls"] == base["walls"]  # specs change materials, not the takeoff


def test_unknown_mortar_class_is_400():
    r = post("/api/estimate", {**ROOM_SETTINGS, "specs": {"laying_mortar_class": "Z"}})
    assert r.status_code == 400
    assert "Unknown mortar class 'Z'" in r.json()["detail"]


def test_estimate_has_a_cost_summary_from_the_markups():
    body = post("/api/estimate", {**ROOM_SETTINGS, "markups": {"labor_pct": 0, "contingency_pct": 0,
                                                               "overhead_profit_pct": 0, "vat_pct": 0}}).json()
    s = body["cost_summary"]
    assert s["materials"] == s["total"] == body["totals"]["grand_total"]
    assert s["cost_per_m2"] == approx(s["total"] / body["totals"]["net_wall_area_m2"], abs=0.01)
    default = post("/api/estimate").json()["cost_summary"]
    assert default["labor_pct"] == load_factors()["markups"]["labor_pct"]
    assert default["total"] > default["materials"]


def test_negative_markup_is_rejected():
    assert post("/api/estimate", {**ROOM_SETTINGS, "markups": {"vat_pct": -12}}).status_code == 400


# --- door and window schedule ---------------------------------------------------------------------
def test_estimate_has_a_door_and_window_schedule():
    body = post("/api/estimate").json()
    assert body["opening_types"] == [
        {"mark": "D1", "kind": "door", "width_m": 0.9, "height_m": 2.1, "count": 1, "area_m2": 1.89},
        {"mark": "W1", "kind": "window", "width_m": 1.2, "height_m": 1.2, "count": 1, "area_m2": 1.44},
    ]
    assert sorted(o["mark"] for o in body["openings"]) == ["D1", "W1"]


def test_type_heights_and_layer_options_round_trip():
    settings = {**ROOM_SETTINGS,
                "wall_layers": [{"layer": "A-WALL", "chb_size": "6in", "height_m": 2.8, "footing": False}],
                "opening_heights": [{"kind": "window", "width_m": 1.2, "height_m": 0.6}]}
    body = post("/api/estimate", settings).json()
    assert (body["walls"][0]["height_m"], body["walls"][0]["footing"]) == (2.8, False)
    assert next(t for t in body["opening_types"] if t["mark"] == "W1")["height_m"] == 0.6
    assert not any(line["section"] == "Wall footing" for line in body["bom"])
    wb = openpyxl.load_workbook(io.BytesIO(post("/api/export", settings).content))
    rows = list(wb["Door & Window Schedule"].iter_rows(min_row=4, max_row=5, values_only=True))
    assert rows == [("D1", "Door", 0.9, 2.1, 1, 1.89), ("W1", "Window", 1.2, 0.6, 1, 0.72)]


# --- reinforced concrete columns ----------------------------------------------------------------
def column_drawing() -> bytes:
    """Two 250 x 250 columns and a 300 x 400 one on layer COL, in metres."""
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6
    for x0, y0, w, d in ((0, 0, 0.25, 0.25), (5, 0, 0.25, 0.25), (0, 4, 0.30, 0.40)):
        doc.modelspace().add_lwpolyline([(x0, y0), (x0 + w, y0), (x0 + w, y0 + d), (x0, y0 + d)], close=True,
                                        dxfattribs={"layer": "COL"})
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode()


def test_estimate_has_columns_and_their_schedule():
    r = post("/api/estimate", {"column_layers": [{"layer": "COL"}], "column_height_m": 2.8},
             data=column_drawing(), filename="cols.dxf")
    assert r.status_code == 200, r.text
    body = r.json()
    assert [(t["mark"], t["count"], t["width_m"], t["depth_m"]) for t in body["column_types"]] == [
        ("C1", 1, 0.4, 0.3), ("C2", 2, 0.25, 0.25)]
    assert body["column_types"][0]["volume_m3"] == 0.336  # 0.4 x 0.3 x 2.8
    first = next(c for c in body["columns"] if c["mark"] == "C1")
    assert (first["center"], first["angle_deg"], first["height_m"]) == ([0.15, 4.2], 90, 2.8)
    assert {line["section"] for line in body["bom"]} == {"Columns (RC)"}


def test_defaults_list_the_column_bar_sizes():
    assert client.get("/api/defaults").json()["spec_options"]["column_bar_sizes"] == [10, 12, 16, 20]


def test_export_has_the_column_schedule():
    r = post("/api/export", {"column_layers": [{"layer": "COL"}]}, data=column_drawing(), filename="cols.dxf")
    ws = openpyxl.load_workbook(io.BytesIO(r.content))["Takeoff"]
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    start = next(i for i, row in enumerate(rows) if row[0] == "Columns (RC)")
    assert rows[start + 2][:6] == ["C1", "Rectangular", 0.4, 0.3, 3.0, 1]
    assert rows[start + 4][0] == "TOTAL"
