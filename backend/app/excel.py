"""Contractor-style Excel estimate (API_CONTRACT.md 3.5).

Amounts and totals are live Excel formulas, so a contractor can change a
quantity or price in the sheet and everything re-totals, like a hand-made one.
"""
import io
from datetime import date, datetime, timedelta, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .bom import BomLine
from .models import Settings
from .takeoff import Takeoff

PESO = '"₱"#,##0.00'
PH_TIME = timezone(timedelta(hours=8), "PHT")  # servers run on UTC; the PH has no DST
PESO_F = {6: PESO}  # totals rows: only the Amount column (F) has a value
NUMBER = "#,##0.00"
QTY_FORMAT = {"m3": "#,##0.00"}  # pcs and bags are whole numbers: "#,##0"
BOLD = Font(bold=True)
CENTER = Alignment(horizontal="center")
THIN = Side(style="thin")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
SECTION_FILL = PatternFill("solid", fgColor="F2F2F2")
ROMAN = ("I", "II", "III", "IV")  # contract 3.4 has exactly four sections
COST_HEADER = ["Item", "Description", "Qty", "Unit", "Unit Cost (PHP)", "Amount (PHP)"]
COST_WIDTHS = [16, 46, 12, 8, 18, 20]
DISCLAIMER = (
    "Note: Quantities are estimates computed from the drawing and the factors on the "
    "'Factors' sheet. They must be checked by a licensed civil engineer before use "
    "for procurement or bidding."
)


def build_workbook(takeoff: Takeoff, lines: list[BomLine], materials: list[BomLine],
                   settings: Settings, factors: dict, source_filename: str) -> bytes:
    wb = Workbook()
    net_area = sum(w.net_area_m2 for w in takeoff.walls)
    _estimate_sheet(wb.active, lines, settings, source_filename, factors["markups"], net_area)
    _materials_sheet(wb.create_sheet("Materials Summary"), materials)
    _takeoff_sheet(wb.create_sheet("Takeoff"), takeoff)
    _schedule_sheet(wb.create_sheet("Door & Window Schedule"), takeoff)
    _factors_sheet(wb.create_sheet("Factors"), settings, factors)
    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0  # 1 page wide, any length
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.oddFooter.center.text = "Estimate only - to be checked by a licensed engineer.  Page &P of &N"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _estimate_sheet(ws: Worksheet, lines: list[BomLine], settings: Settings, source: str,
                    markups: dict, net_area: float) -> None:
    ws.title = "Estimate"
    _title(ws, "BILL OF MATERIALS AND COST ESTIMATE", len(COST_HEADER))
    info = [("Project:", settings.project_name), ("Source drawing:", source),
            ("Date:", datetime.now(PH_TIME).date()), ("Wall height:", f"{settings.wall_height_m:.2f} m")]
    for r, (label, value) in enumerate(info, start=3):
        ws.cell(r, 1, label).font = BOLD
        cell = ws.cell(r, 2, value)
        _as_text(cell)
        cell.alignment = Alignment(horizontal="left")
        if isinstance(value, date):
            cell.number_format = "mmmm d, yyyy"
    _header(ws, 8, COST_HEADER, COST_WIDTHS)

    sections: dict[str, list[BomLine]] = {}
    for line in lines:
        sections.setdefault(line.section, []).append(line)
    r, subtotals = 9, []
    for numeral, (section, items) in zip(ROMAN, sections.items()):
        _row(ws, r, [numeral, section, None, None, None, None], bold=True, fill=SECTION_FILL)
        ws.cell(r, 1).alignment = CENTER
        first = r + 1
        for n, line in enumerate(items, start=1):
            r += 1
            _cost_row(ws, r, n, line)
        r += 1
        _row(ws, r, [None, "Subtotal", None, None, None, f"=SUM(F{first}:F{r - 1})"],
             bold=True, formats=PESO_F)
        subtotals.append(f"F{r}")
        r += 1
    materials_total = f"=SUM({','.join(subtotals)})" if subtotals else 0
    _row(ws, r, [None, "TOTAL MATERIALS COST", None, None, None, materials_total],
         bold=True, fill=HEADER_FILL, formats=PESO_F)
    r = _cost_summary(ws, r + 2, f"F{r}", markups, net_area)

    r += 2
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(COST_HEADER))
    ws.cell(r, 1, DISCLAIMER).font = Font(italic=True)
    ws.cell(r, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[r].height = 32
    ws.freeze_panes = "A9"  # keep the table header visible while scrolling
    ws.print_title_rows = "8:8"  # and repeat it on every printed page


def _cost_summary(ws: Worksheet, r: int, materials_cell: str, markups: dict, net_area: float) -> int:
    """Materials -> total project cost (bom.cost_summary), as live formulas.
    The rates sit in column E, so they can be changed in Excel. Returns the last row."""
    _row(ws, r, [None, "PROJECT COST SUMMARY", None, None, "Rate", None], bold=True, fill=SECTION_FILL)
    a, b, c, d, e, f, g, total, per_m2 = range(r + 1, r + 10)
    pct = {k: markups[k] / 100 for k in ("labor_pct", "contingency_pct", "overhead_profit_pct", "vat_pct")}
    rows = [
        (a, "A", "Materials (total above)", None, f"={materials_cell}"),
        (b, "B", "Labor (% of A)", pct["labor_pct"], f"=ROUND(F{a}*E{b},2)"),
        (c, "C", "Direct cost (A + B)", None, f"=F{a}+F{b}"),
        (d, "D", "Contingency (% of C)", pct["contingency_pct"], f"=ROUND(F{c}*E{d},2)"),
        (e, "E", "Overhead and profit (% of C)", pct["overhead_profit_pct"], f"=ROUND(F{c}*E{e},2)"),
        (f, "F", "Subtotal (C + D + E)", None, f"=F{c}+F{d}+F{e}"),
        (g, "G", "VAT (% of F)", pct["vat_pct"], f"=ROUND(F{f}*E{g},2)"),
    ]
    for row, key, label, rate, formula in rows:
        _row(ws, row, [key, label, None, None, rate, formula], bold=key in "CF", formats={5: "0.0%", 6: PESO})
        ws.cell(row, 1).alignment = CENTER
    _row(ws, total, [None, "GRAND TOTAL (F + G)", None, None, None, f"=F{f}+F{g}"],
         bold=True, fill=HEADER_FILL, formats=PESO_F)
    _row(ws, per_m2, [None, "Cost per m² of net wall area", round(net_area, 2), "m²", None,
                      f'=IF(C{per_m2}=0,"",ROUND(F{total}/C{per_m2},2))'], formats={3: NUMBER, 6: PESO})
    return per_m2


def _materials_sheet(ws: Worksheet, materials: list[BomLine]) -> None:
    _title(ws, "MATERIALS SUMMARY", len(COST_HEADER))
    _header(ws, 3, COST_HEADER, COST_WIDTHS)
    for n, line in enumerate(materials, start=1):
        _cost_row(ws, 3 + n, n, line)
    last = 3 + len(materials)
    _row(ws, last + 1, [None, "TOTAL", None, None, None, f"=SUM(F4:F{last})"],
         bold=True, fill=HEADER_FILL, formats=PESO_F)
    ws.freeze_panes = "A4"


def _takeoff_sheet(ws: Worksheet, takeoff: Takeoff) -> None:
    _title(ws, "QUANTITY TAKEOFF", 9)
    ws.cell(3, 1, "Walls").font = BOLD
    _header(ws, 4, ["Layer", "CHB", "Drawn length (m)", "Gross length (m)", "Height (m)",
                    "Gross area (m²)", "Openings area (m²)", "Net area (m²)", "Footing"],
            [24, 8, 18, 18, 12, 18, 20, 16, 10])
    numbers = {c: NUMBER for c in range(3, 9)}
    for r, w in enumerate(takeoff.walls, start=5):
        _row(ws, r, [w.layer, w.chb_size, w.drawn_length_m, w.gross_length_m, w.height_m,
                     w.gross_area_m2, w.openings_area_m2, w.net_area_m2, "Yes" if w.footing else "No"],
             formats=numbers)
        _as_text(ws.cell(r, 1))
    r = 5 + len(takeoff.walls)
    total = [f"=SUM({c}5:{c}{r - 1})" for c in "CD"] + [None] + [f"=SUM({c}5:{c}{r - 1})" for c in "FGH"]
    _row(ws, r, ["TOTAL", None, *total, None], bold=True, fill=HEADER_FILL, formats=numbers)

    r += 2
    ws.cell(r, 1, "Openings").font = BOLD
    _header(ws, r + 1, ["Layer", "Kind", "Width (m)", "Height (m)", "Area (m²)", "Wall layer", "Mark"])
    for r, o in enumerate(takeoff.openings, start=r + 2):
        _row(ws, r, [o.layer, o.kind, o.width_m, o.height_m, o.area_m2, o.wall_layer or "(none)", o.mark],
             formats={3: NUMBER, 4: NUMBER, 5: NUMBER})
        _as_text(ws.cell(r, 1))
        _as_text(ws.cell(r, 6))

    if takeoff.columns:
        r += 3
        ws.cell(r, 1, "Columns (RC)").font = BOLD
        _header(ws, r + 1, ["Mark", "Shape", "Width (m)", "Depth (m)", "Height (m)", "Qty", "Concrete (m³)"])
        first = r + 2
        for r, c in enumerate(takeoff.column_types, start=first):
            _row(ws, r, [c.mark, "Round" if c.shape == "round" else "Rectangular", round(c.width_m, 3),
                         round(c.depth_m, 3), c.height_m, c.count, round(c.volume_m3, 3)],
                 formats={3: NUMBER, 4: NUMBER, 5: NUMBER, 7: NUMBER})
        r += 1
        _row(ws, r, ["TOTAL", None, None, None, None, f"=SUM(F{first}:F{r - 1})", f"=SUM(G{first}:G{r - 1})"],
             bold=True, fill=HEADER_FILL, formats={7: NUMBER})


def _schedule_sheet(ws: Worksheet, takeoff: Takeoff) -> None:
    """Door and window schedule: one row per opening type, as on the plans' schedule sheet."""
    _title(ws, "DOOR AND WINDOW SCHEDULE", 6)
    _header(ws, 3, ["Mark", "Kind", "Width (m)", "Height (m)", "Qty", "Total area (m²)"], [10, 10, 12, 12, 8, 16])
    for r, o in enumerate(takeoff.opening_types, start=4):
        _row(ws, r, [o.mark, o.kind.capitalize(), round(o.width_m, 2), o.height_m, o.count, round(o.area_m2, 3)],
             formats={3: NUMBER, 4: NUMBER, 6: NUMBER})
        ws.cell(r, 1).alignment = CENTER
    last = 3 + len(takeoff.opening_types)
    _row(ws, last + 1, ["TOTAL", None, None, None, f"=SUM(E4:E{last})", f"=SUM(F4:F{last})"],
         bold=True, fill=HEADER_FILL, formats={6: NUMBER})
    ws.cell(last + 3, 1, "Widths are measured from the drawing; heights are the app's settings, "
                         "since a floor plan has none. Check both against the plans' schedule.").font = Font(italic=True)
    ws.freeze_panes = "A4"


def _factors_sheet(ws: Worksheet, settings: Settings, factors: dict) -> None:
    """Every input behind the numbers, so the estimate can be audited."""
    _title(ws, "SETTINGS AND FACTORS USED", 2)
    r = 3
    reg = settings.region
    area = f"x {reg.min_x:.2f}–{reg.max_x:.2f}, y {reg.min_y:.2f}–{reg.max_y:.2f}" if reg else "Whole drawing"
    # Specs and markups are left out here: the factors below already include them.
    shown = settings.model_dump(exclude={"region", "specs", "markups"}) | {"Counted area (m)": area}
    for heading, values in (("Settings", shown), ("Factors used (factors.toml + specs set in the app)", factors)):
        _header(ws, r, [heading, "Value"], [44, 50])
        for r, (key, value) in enumerate(_flatten(values), start=r + 1):
            _row(ws, r, [key, value])
            _as_text(ws.cell(r, 1))  # price codes come from the request
            _as_text(ws.cell(r, 2))
            ws.cell(r, 2).alignment = Alignment(horizontal="left")
        r += 2


def _as_text(cell) -> None:
    """Keep user text (project, file, layer names) as text: openpyxl would turn
    "=..." into a live formula, so a DXF layer named =HYPERLINK(...) can't inject one."""
    if isinstance(cell.value, str):
        cell.data_type = "s"


def _flatten(d: dict, prefix: str = ""):
    """{"chb": {"waste": 0.05}} -> ("chb.waste", 0.05); layer lists -> "A-WALL 6in; ..."."""
    for key, value in d.items():
        if isinstance(value, dict):
            yield from _flatten(value, f"{prefix}{key}.")
        elif isinstance(value, list):
            yield f"{prefix}{key}", "; ".join(" ".join(map(str, v.values())) for v in value) or "(none)"
        else:
            yield f"{prefix}{key}", value


def _title(ws: Worksheet, text: str, columns: int) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
    ws.cell(1, 1, text).font = Font(bold=True, size=14)
    ws.cell(1, 1).alignment = CENTER


def _header(ws: Worksheet, r: int, labels: list[str], widths: list[int] | None = None) -> None:
    _row(ws, r, labels, bold=True, fill=HEADER_FILL)
    for c in range(1, len(labels) + 1):
        ws.cell(r, c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        if widths:
            ws.column_dimensions[get_column_letter(c)].width = widths[c - 1]


def _cost_row(ws: Worksheet, r: int, n: int, line: BomLine) -> None:
    """Item | Description | Qty | Unit | Unit Cost | Amount (= Qty x Unit Cost)."""
    _row(ws, r, [n, line.description, line.quantity, line.unit, line.unit_price, f"=C{r}*E{r}"],
         formats={3: QTY_FORMAT.get(line.unit, "#,##0"), 5: PESO, 6: PESO})
    ws.cell(r, 1).alignment = CENTER


def _row(ws: Worksheet, r: int, values: list, *, bold: bool = False,
         fill: PatternFill | None = None, formats: dict[int, str] | None = None) -> None:
    """Write a bordered table row. `formats` maps column number -> number format."""
    for c, value in enumerate(values, start=1):
        cell = ws.cell(r, c, value)
        cell.border = BORDER
        if bold:
            cell.font = BOLD
        if fill:
            cell.fill = fill
        if formats and c in formats:
            cell.number_format = formats[c]
