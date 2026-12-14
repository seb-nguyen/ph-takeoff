"""Bill of materials from the takeoff (API_CONTRACT.md 3.4).

Every multiplier comes from factors.toml; the comments name the factor keys.
"""
import math
from dataclasses import dataclass, replace

from .models import Settings
from .takeoff import Takeoff

EPS = 1e-9  # float noise guard: 12.000000001 bags must stay 12, not 13
CHB_CODES = {"4in": "CHB4", "6in": "CHB6"}  # chb_size -> item code


@dataclass
class BomLine:
    section: str
    code: str
    description: str
    unit: str
    quantity: float
    unit_price: float
    amount: float


def compute_bom(takeoff: Takeoff, settings: Settings, factors: dict) -> list[BomLine]:
    f = factors
    lines: list[BomLine] = []

    def add(section: str, code: str, raw_quantity: float) -> None:
        item = f["items"][code]
        quantity = _round_up(raw_quantity, item["unit"])
        if quantity > 0:  # zero lines are omitted
            price = settings.prices.get(code, item["price"])
            lines.append(BomLine(section, code, item["description"], item["unit"],
                                 quantity, price, round(quantity * price, 2)))

    def add_mix(section: str, volume_m3: float, mix: dict) -> None:
        """Cement, sand (and gravel, for concrete mixes) for a volume of mortar/concrete."""
        add(section, "CEMENT", volume_m3 * mix["cement_bags_per_m3"])
        add(section, "SAND", volume_m3 * mix["sand_m3_per_m3"])
        if "gravel_m3_per_m3" in mix:  # only concrete classes have gravel
            add(section, "GRAVEL", volume_m3 * mix["gravel_m3_per_m3"])

    chb = f["chb"]
    area_by_size = {
        size: sum(w.net_area_m2 for w in takeoff.walls if w.chb_size == size)
        for size in chb["sizes"]
    }
    area = sum(w.net_area_m2 for w in takeoff.walls)  # A
    length = sum(w.gross_length_m for w in takeoff.walls if w.footing)  # L: walls that sit on a footing

    # I. Masonry: blocks plus mortar for laying and filling cells (chb.*, mortar.classes.*).
    section = "Masonry (CHB laying)"
    for size, a in area_by_size.items():
        add(section, CHB_CODES[size], a * chb["pieces_per_m2"] * (1 + chb["waste"]))
    mortar_m3 = sum(a * chb["sizes"][size]["mortar_m3_per_m2"] for size, a in area_by_size.items())
    add_mix(section, mortar_m3, f["mortar"]["classes"][chb["laying_mortar_class"]])

    # II. Reinforcement: metres of bar per m2 of wall, sold in commercial lengths (rebar.*).
    r = f["rebar"]
    bar_m = area * (r["vertical_m_per_m2"] + r["horizontal_m_per_m2"]) * (1 + r["waste"])
    add("Reinforcement", "REBAR10", bar_m / r["bar_length_m"])

    # III. Plaster on 0, 1 or 2 faces (plaster.*).
    if settings.plaster_faces:
        p = f["plaster"]
        add_mix("Plastering", area * settings.plaster_faces * p["thickness_m"],
                f["mortar"]["classes"][p["mortar_class"]])

    # IV. Continuous footing under the walls that have one, the only source of gravel (footing.*).
    if settings.include_footing:
        ft = f["footing"]
        add_mix("Wall footing", length * ft["width_m"] * ft["thickness_m"],
                f["concrete"]["classes"][ft["concrete_class"]])

    # V. Reinforced concrete columns (columns.*): concrete, main bars and ties,
    # the bars by cutting list: whole pieces cut from each commercial bar.
    if takeoff.columns:
        c, bar_m = f["columns"], f["rebar"]["bar_length_m"]
        section = "Columns (RC)"
        add_mix(section, sum(col.volume_m3 for col in takeoff.columns),
                f["concrete"]["classes"][c["concrete_class"]])
        main_cut = takeoff.columns[0].height_m + c["splice_m"]  # all columns share one height
        add(section, f"REBAR{c['main_bar_mm']}", _bars(main_cut, c["main_bars"] * len(takeoff.columns), bar_m))
        ties: dict[float, int] = {}  # tie length -> how many
        for col in takeoff.columns:
            cut = round(tie_length_m(col, c), 4)
            ties[cut] = ties.get(cut, 0) + math.floor(col.height_m / c["tie_spacing_m"] + EPS) + 1
        add(section, "REBAR10", sum(_bars(cut, n, bar_m) for cut, n in ties.items()))
    return lines


def tie_length_m(col, c: dict) -> float:
    """One tie: the column's perimeter inside the cover, plus two hooks."""
    w, d = col.width_m - 2 * c["cover_m"], col.depth_m - 2 * c["cover_m"]
    around = math.pi * w if col.shape == "round" else 2 * (w + d)
    return around + 2 * c["hook_m"]


def _bars(cut_m: float, count: int, bar_m: float) -> float:
    """Commercial bars needed for `count` pieces of cut_m: as many whole pieces
    as fit in each bar, the offcut left over. A piece longer than a bar is
    spliced from several, counted by length."""
    if cut_m <= bar_m + EPS:
        return math.ceil(count / math.floor(bar_m / cut_m + EPS) - EPS)
    return count * cut_m / bar_m


def summarize(lines: list[BomLine]) -> list[BomLine]:
    """The "materials" table: lines merged by code, in order of first appearance."""
    by_code: dict[str, BomLine] = {}
    for line in lines:
        if line.code in by_code:
            total = by_code[line.code]
            # Round the sums so 0.1 + 0.2 m3 shows as 0.3, not 0.30000000000000004.
            total.quantity = round(total.quantity + line.quantity, 2)
            total.amount = round(total.amount + line.amount, 2)
        else:
            by_code[line.code] = replace(line, section="")
    return list(by_code.values())


def cost_summary(materials_total: float, markups: dict, net_area_m2: float) -> dict:
    """Materials to total project cost, the way PH contractors build a price
    (factors.toml [markups]). Each amount is rounded to centavos, like the
    BOM lines; the frontend's costs.js repeats this for instant edits."""
    pct = {k: markups[k] for k in ("labor_pct", "contingency_pct", "overhead_profit_pct", "vat_pct")}
    a = round(materials_total, 2)
    labor = round(a * pct["labor_pct"] / 100, 2)
    direct = round(a + labor, 2)
    contingency = round(direct * pct["contingency_pct"] / 100, 2)
    overhead_profit = round(direct * pct["overhead_profit_pct"] / 100, 2)
    subtotal = round(direct + contingency + overhead_profit, 2)
    vat = round(subtotal * pct["vat_pct"] / 100, 2)
    total = round(subtotal + vat, 2)
    return {
        **pct, "materials": a, "labor": labor, "direct_cost": direct, "contingency": contingency,
        "overhead_profit": overhead_profit, "subtotal": subtotal, "vat": vat, "total": total,
        "cost_per_m2": round(total / net_area_m2, 2) if net_area_m2 > 0 else None,
    }


def _round_up(quantity: float, unit: str) -> float:
    """Buy whole pieces and bags; order m3 to the next 0.01 (always up)."""
    if unit == "m3":
        return math.ceil((quantity - EPS) * 100) / 100
    return math.ceil(quantity - EPS)
