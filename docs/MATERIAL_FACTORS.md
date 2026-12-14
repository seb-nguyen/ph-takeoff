# Material factors

Every number PH Takeoff multiplies by lives in
[`backend/app/factors.toml`](../backend/app/factors.toml). This page lists
each value with its meaning, unit, source and whether it needs checking.
It also shows how the values combine into a bill of materials, with a worked
example you can check by hand.

To change a factor, edit `factors.toml` and restart the backend. No code
changes are needed. The Excel export's **Factors** sheet records the values
used for each estimate, so you can audit any estimate later.

> **These are reference values, not a design.** Values marked **VERIFY**
> should be confirmed by a licensed civil engineer for each project. Footing
> size, rebar spacing and mortar class belong to the structural plans and
> specifications, not to this file.

## Sources

| Tag | Source |
|-----|--------|
| [Fajardo] | Max B. Fajardo Jr., *Simplified Construction Estimate*, 5138 Merchandising, Quezon City. The standard estimating reference in Philippine engineering schools and among contractors. Its tables assume **40 kg** cement bags. Table numbers and some values differ slightly between editions. |
| [PNS] | Philippine National Standards: PNS 16 (concrete hollow blocks), PNS 49 (deformed steel bars). |
| [Geometry] | Derived directly from dimensions. No outside source needed. |
| [Practice] | Common Philippine contractor practice. No single published source. |

## Factor reference

### Cement

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `cement.bag_kg` | 40.0 | kg | Weight of one cement bag. Every bag count in this file assumes 40 kg bags. Informational only: no formula reads it. | [PNS] / [Fajardo] | No |

### Concrete hollow blocks (CHB)

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `chb.pieces_per_m2` | 12.5 | pcs/m² | Blocks per m² of wall. The nominal face is 0.40 × 0.20 m = 0.08 m², and 1 / 0.08 = 12.5. Same figure as Fajardo Table 2-1. | [Geometry] | No |
| `chb.waste` | 0.05 | fraction | Allowance for breakage and cutting (5%). | [Practice] | **Yes**: 3–10% is typical |
| `chb.laying_mortar_class` | `"B"` | mortar class | Mortar class used to lay the blocks and fill the cells (Class B, 1:3). | [Practice] | **Yes**: check the specs |
| `chb.sizes.4in.thickness_m` | 0.10 | m | Nominal thickness of a 4" block (10 × 20 × 40 cm). The API reports it with the CHB sizes. No quantity formula reads it. | [PNS] PNS 16 | No |
| `chb.sizes.4in.mortar_m3_per_m2` | 0.0435 | m³/m² | Mortar for laying **and** filling the cells, per m² of 4" wall. | [Fajardo] Table 2-2 | **Yes** |
| `chb.sizes.6in.thickness_m` | 0.15 | m | Nominal thickness of a 6" block (15 × 20 × 40 cm). The API reports it with the CHB sizes. No quantity formula reads it. | [PNS] PNS 16 | No |
| `chb.sizes.6in.mortar_m3_per_m2` | 0.0844 | m³/m² | Mortar for laying **and** filling the cells, per m² of 6" wall. | [Fajardo] Table 2-2 | **Yes** |

Because the cells are filled with mortar, the walls themselves use no gravel.
All gravel in the estimate comes from the wall footing.

### Mortar mixes (per 1 m³ of mortar, 40 kg bags)

From Fajardo's Chapter 1 mortar proportion table. Sand is about 1.0 m³ per m³
of mortar for every class, because the cement fills the voids between sand
grains.

| Key | Mix | Cement (bags/m³) | Sand (m³/m³) | Source | VERIFY |
|-----|-----|------------------|--------------|--------|--------|
| `mortar.classes.A` | 1:2 | 18.0 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |
| `mortar.classes.B` | 1:3 | 12.0 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |
| `mortar.classes.C` | 1:4 | 9.0 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |
| `mortar.classes.D` | 1:5 | 7.5 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |

Class B is used for both CHB laying and plaster by default. The other classes
are there so you can switch `laying_mortar_class` or `plaster.mortar_class`
without adding numbers.

### Plastering

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `plaster.thickness_m` | 0.016 | m | Plaster thickness per face (16 mm). | [Fajardo] | **Yes**: 12–20 mm in practice, thicker on uneven walls |
| `plaster.mortar_class` | `"B"` | mortar class | Mortar class used for plaster (Class B, 1:3). | [Practice] | **Yes**: some specs call for Class A on exterior faces |

The number of plastered faces (0, 1 or 2; default 2) is a setting in the
app, not a factor.

### CHB wall reinforcement

Fajardo Table 2-4 gives meters of bar per m² of CHB wall, with laps already
included:

| Vertical spacing | m/m² | | Horizontal spacing | m/m² |
|------------------|------|-|--------------------|------|
| 0.40 m | 2.93 | | every 2 courses | 2.70 |
| **0.60 m** | **2.13** | | **every 3 courses** | **1.80** |
| 0.80 m | 1.60 | | every 4 courses | 1.35 |

The defaults (in bold) are the middle rows. To change the spacing, copy
another row's figure into `factors.toml`.

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `rebar.diameter_mm` | 10 | mm | Bar diameter for CHB wall reinforcement. Informational: the bar item is `REBAR10`. | [Practice] | **Yes**: check the structural plans |
| `rebar.bar_length_m` | 6.0 | m | Commercial bar length sold in PH hardware stores (7.5, 9 and 12 m also exist). | [Practice] | No |
| `rebar.vertical_m_per_m2` | 2.13 | m/m² | Vertical bars at 0.60 m on center, laps included. | [Fajardo] Table 2-4 | **Yes**: check spacing on the plans |
| `rebar.horizontal_m_per_m2` | 1.80 | m/m² | Horizontal bars every 3rd course (0.60 m), laps included. | [Fajardo] Table 2-4 | **Yes**: check spacing on the plans |
| `rebar.waste` | 0.05 | fraction | 5% cutting allowance on top of the lap-inclusive table values. | [Practice] | **Yes** |

### Concrete mixes (per 1 m³ of concrete, 40 kg bags)

From Fajardo's Chapter 1 concrete proportion table. Gravel is 3/4" crushed
gravel.

| Key | Mix | Cement (bags/m³) | Sand (m³/m³) | Gravel (m³/m³) | Source | VERIFY |
|-----|-----|------------------|--------------|----------------|--------|--------|
| `concrete.classes.AA` | 1:1.5:3 | 12.0 | 0.50 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |
| `concrete.classes.A` | 1:2:4 | 9.0 | 0.50 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |
| `concrete.classes.B` | 1:2.5:5 | 7.5 | 0.50 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |
| `concrete.classes.C` | 1:3:6 | 6.0 | 0.50 | 1.0 | [Fajardo] Ch. 1 | No (edition differences possible) |

### Wall footing

A continuous footing under every selected wall. It can be turned off in the
app.

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `footing.width_m` | 0.60 | m | Footing width. Typical for 1–2 storey residential CHB walls. | [Practice] | **Yes**: footing size comes from the structural plans |
| `footing.thickness_m` | 0.20 | m | Footing thickness. | [Practice] | **Yes**: check the structural plans |
| `footing.concrete_class` | `"A"` | concrete class | Class A (1:2:4) concrete for footings. | [Practice] | **Yes** |

### Reinforced concrete columns

Only for layers given the **Column (RC)** role. The structural plans' column
schedule is the real source for every value here; the defaults are a
typical 1–2 storey residence. Concrete class, number and size of main bars
and tie spacing can be set per project in the app's Specs.

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `columns.concrete_class` | `"A"` | concrete class | Class A (1:2:4) concrete for columns. | [Practice] | **Yes** |
| `columns.main_bars` | 4 | bars | Vertical bars per column. | [Practice] | **Yes**: from the column schedule |
| `columns.main_bar_mm` | 16 | mm | Main bar size; needs a `REBAR<mm>` item. | [Practice] | **Yes** |
| `columns.tie_spacing_m` | 0.15 | m | 10 mm ties along the column. Ties are often closer near the ends, which this doesn't model. | [Practice] | **Yes** |
| `columns.cover_m` | 0.04 | m | Clear concrete cover to the ties. | [NSCP] | No |
| `columns.splice_m` | 0.60 | m | Added to each main bar for its lap splice or anchorage (about 40 bar diameters for 16 mm). | [Practice] | **Yes** |
| `columns.hook_m` | 0.075 | m | Each of a tie's two 135° hooks. | [Practice] | No |
| `columns.min_size_m` / `max_size_m` | 0.10 / 1.50 | m | Shapes on a column layer outside this range are not columns (tags, grid bubbles, outlines). | [Practice] | No |

Bars are counted by **cutting list**, the way they are bought: as many whole
pieces as fit in one `rebar.bar_length_m` bar, the offcut unused. A 3.6 m
main bar takes a whole 6.0 m bar; seven 0.83 m ties fit in one. So there is
no separate waste allowance for columns.

### Openings

| Key | Value | Unit | What it is | Source | VERIFY |
|-----|-------|------|------------|--------|--------|
| `openings.cluster_tolerance_m` | 0.20 | m | Entities on a door/window layer that are closer than this belong to one opening. Examples: a door leaf and its swing arc, or a window's three parallel lines. | [Practice] | No |

Door and window **heights** are app settings (defaults 2.10 m and 1.20 m),
not factors, because a floor plan has no heights.

### Items and default unit prices (PHP)

Rough Metro Manila hardware prices (2025). They exist so the demo shows a
realistic total; use your own supplier quotes. You can override any price in
the app, and the browser remembers your prices.

| Code | Description | Unit | Default price (PHP) | VERIFY |
|------|-------------|------|---------------------|--------|
| `CHB4` | 4" CHB (10 x 20 x 40 cm) | pcs | 16.00 | **Yes** |
| `CHB6` | 6" CHB (15 x 20 x 40 cm) | pcs | 22.00 | **Yes** |
| `CEMENT` | Portland cement, 40 kg bag | bags | 265.00 | **Yes** |
| `SAND` | Washed sand | m3 | 1,500.00 | **Yes** |
| `GRAVEL` | Crushed gravel, 3/4" | m3 | 1,700.00 | **Yes** |
| `REBAR10` | 10 mm deformed bar, 6.0 m | pcs | 210.00 | **Yes** |
| `REBAR12` | 12 mm deformed bar, 6.0 m | pcs | 310.00 | **Yes** |
| `REBAR16` | 16 mm deformed bar, 6.0 m | pcs | 550.00 | **Yes** |
| `REBAR20` | 20 mm deformed bar, 6.0 m | pcs | 860.00 | **Yes** |

## How the factors are used

Notation: `A_s` is the net wall area (m²) of walls with CHB size `s`; `A` is
the total net wall area; `L` is the total gross wall length (m), measured
along the wall centerline with door and window widths included.

| Section | Line | Formula |
|---------|------|---------|
| I. Masonry (CHB laying) | `CHB4` / `CHB6` | `A_s × pieces_per_m2 × (1 + chb.waste)` |
| | `CEMENT` | `V × cement_bags_per_m3` of the laying mortar class, with `V = Σ A_s × mortar_m3_per_m2[s]` |
| | `SAND` | `V × sand_m3_per_m3` of the laying mortar class |
| II. Reinforcement | `REBAR10` | `A × (vertical_m_per_m2 + horizontal_m_per_m2) × (1 + rebar.waste) / bar_length_m` |
| III. Plastering | `CEMENT` | `V × cement_bags_per_m3` of the plaster mortar class, with `V = A × faces × plaster.thickness_m` |
| | `SAND` | `V × sand_m3_per_m3` of the plaster mortar class |
| IV. Wall footing | `CEMENT` | `V × cement_bags_per_m3` of the footing concrete class, with `V = L × footing.width_m × footing.thickness_m` |
| | `SAND` | `V × sand_m3_per_m3` |
| | `GRAVEL` | `V × gravel_m3_per_m3` |
| V. Columns (RC) | `CEMENT`, `SAND`, `GRAVEL` | as for the footing, of the column concrete class, with `V = Σ section × H` (`π/4 × d²` for a round column) |
| | `REBAR<main_bar_mm>` | cutting list: `main_bars` pieces of `H + splice_m` per column |
| | `REBAR10` | cutting list: `floor(H / tie_spacing_m) + 1` ties per column, each `2 × (w + d − 4 × cover_m) + 2 × hook_m` (`π × (d − 2 × cover_m) + 2 × hook_m` round) |

Plastering is skipped when the number of plastered faces is 0. The footing is
skipped when it is turned off, and the columns when no layer has the Column
role. Lines with a quantity of 0 are left out. Column ties and wall bars are
both `REBAR10`, so the materials summary adds them up.

The footing uses the **gross** length, so it runs under door openings too.
Rebar, plaster and blocks use the **net** area, so door and window openings
are excluded.

### Rounding

Rounding happens **per line**, after the full-precision calculation:

- `pcs` and `bags`: rounded **up** to a whole number.
- `m3`: rounded **up** to 0.01 m³.
- A tiny tolerance (1e-9) stops floating-point noise from rounding up, so
  12.000000001 bags stays 12, not 13.
- `amount = round(quantity × unit price, 2)`.

The **Materials Summary** adds up the rounded line quantities by item code.
Each section's line can be bought on its own, so the total can be up to one
bag (or 0.01 m³) per line higher than rounding the overall total once. The
worked example below shows this.

### Effective rates per m² of wall

These rates come straight from the defaults. They make it easier to compare
against your own references.

| Per | Quantity | Derivation |
|-----|----------|------------|
| m² of wall | 13.125 CHB | 12.5 × 1.05 |
| m² of 4" wall | 0.522 bags cement, 0.0435 m³ sand (laying) | 0.0435 × 12; 0.0435 × 1.0 |
| m² of 6" wall | 1.0128 bags cement, 0.0844 m³ sand (laying) | 0.0844 × 12; 0.0844 × 1.0 |
| m² of wall | 4.1265 m of 10 mm bar = 0.68775 bars of 6 m | (2.13 + 1.80) × 1.05; ÷ 6 |
| m² of wall, per plastered face | 0.192 bags cement, 0.016 m³ sand | 0.016 × 12; 0.016 × 1.0 |
| m of wall (footing) | 0.12 m³ concrete = 1.08 bags cement, 0.06 m³ sand, 0.12 m³ gravel | 0.60 × 0.20; × 9; × 0.5; × 1.0 |

## Worked example

**Wall:** one straight wall, 4.00 m long × 2.50 m high, with no openings.
That gives a net area of **10.00 m²** and a gross length of **4.00 m**.

**Settings:** wall height 2.50 m, plaster on 2 faces, footing on, default
factors and prices.

### 10 m² of 4" CHB wall

**1. Blocks**

```
CHB4   = 10 × 12.5 × (1 + 0.05) = 131.25            → ceil → 132 pcs
```

**2. Laying mortar** (Class B: 12 bags, 1.0 m³ sand per m³)

```
V      = 10 × 0.0435              = 0.435 m³
CEMENT = 0.435 × 12               = 5.22            → ceil   → 6 bags
SAND   = 0.435 × 1.0              = 0.435           → ceil2  → 0.44 m³
```

**3. Rebar**

```
meters = 10 × (2.13 + 1.80) × 1.05 = 41.265 m
REBAR10 = 41.265 / 6.0             = 6.8775          → ceil  → 7 pcs
```

**4. Plaster, both faces** (Class B)

```
V      = 10 × 2 × 0.016           = 0.32 m³
CEMENT = 0.32 × 12                = 3.84            → ceil   → 4 bags
SAND   = 0.32 × 1.0               = 0.32            → ceil2  → 0.32 m³
```

**5. Wall footing** (Class A: 9 bags, 0.50 m³ sand, 1.0 m³ gravel per m³)

```
V      = 4.00 × 0.60 × 0.20       = 0.48 m³
CEMENT = 0.48 × 9                 = 4.32            → ceil   → 5 bags
SAND   = 0.48 × 0.50              = 0.24            → ceil2  → 0.24 m³
GRAVEL = 0.48 × 1.0               = 0.48            → ceil2  → 0.48 m³
```

**Bill of materials (default prices)**

| Section | Item | Qty | Unit | Unit price | Amount (PHP) |
|---------|------|----:|------|-----------:|-------------:|
| I. Masonry | CHB4 | 132 | pcs | 16.00 | 2,112.00 |
| | CEMENT | 6 | bags | 265.00 | 1,590.00 |
| | SAND | 0.44 | m3 | 1,500.00 | 660.00 |
| II. Reinforcement | REBAR10 | 7 | pcs | 210.00 | 1,470.00 |
| III. Plastering | CEMENT | 4 | bags | 265.00 | 1,060.00 |
| | SAND | 0.32 | m3 | 1,500.00 | 480.00 |
| IV. Wall footing | CEMENT | 5 | bags | 265.00 | 1,325.00 |
| | SAND | 0.24 | m3 | 1,500.00 | 360.00 |
| | GRAVEL | 0.48 | m3 | 1,700.00 | 816.00 |
| | | | | **Grand total** | **9,873.00** |

**Materials summary:** CHB4 132 pcs · CEMENT 15 bags (6 + 4 + 5) · SAND
1.00 m³ (0.44 + 0.32 + 0.24) · REBAR10 7 pcs · GRAVEL 0.48 m³.

Per-line rounding in action: the unrounded cement is 5.22 + 3.84 + 4.32 =
13.38 bags, which would round to 14 if rounded once. Rounding each line gives
15.

### 10 m² of 6" CHB wall

Only the blocks and the laying mortar change. Rebar, plaster and footing do
not depend on the block size.

```
CHB6   = 10 × 12.5 × 1.05         = 131.25          → ceil   → 132 pcs
V      = 10 × 0.0844              = 0.844 m³
CEMENT = 0.844 × 12               = 10.128          → ceil   → 11 bags
SAND   = 0.844 × 1.0              = 0.844           → ceil2  → 0.85 m³
```

| Section | Item | Qty | Unit | Unit price | Amount (PHP) |
|---------|------|----:|------|-----------:|-------------:|
| I. Masonry | CHB6 | 132 | pcs | 22.00 | 2,904.00 |
| | CEMENT | 11 | bags | 265.00 | 2,915.00 |
| | SAND | 0.85 | m3 | 1,500.00 | 1,275.00 |
| II. Reinforcement | REBAR10 | 7 | pcs | 210.00 | 1,470.00 |
| III. Plastering | CEMENT | 4 | bags | 265.00 | 1,060.00 |
| | SAND | 0.32 | m3 | 1,500.00 | 480.00 |
| IV. Wall footing | CEMENT | 5 | bags | 265.00 | 1,325.00 |
| | SAND | 0.24 | m3 | 1,500.00 | 360.00 |
| | GRAVEL | 0.48 | m3 | 1,700.00 | 816.00 |
| | | | | **Grand total** | **12,605.00** |

**Materials summary:** CHB6 132 pcs · CEMENT 20 bags (11 + 4 + 5) · SAND
1.41 m³ (0.85 + 0.32 + 0.24) · REBAR10 7 pcs · GRAVEL 0.48 m³.

A 6" wall uses almost twice the laying mortar of a 4" wall (0.0844 vs 0.0435
m³/m²), because its cells are larger and are filled too.

## Values to double-check with an engineer

Check these against the project's plans, specifications and local practice
before you rely on an estimate:

1. **CHB waste** (`chb.waste` = 5%). Typical range 3–10%. It depends on
   block quality, handling and how many cuts the layout needs.
2. **Laying and filling mortar per m²** (0.0435 m³ for 4", 0.0844 m³ for 6").
   Fajardo's table values differ slightly between editions. Also confirm
   that the specs call for all cells to be filled.
3. **Laying mortar class** (Class B, 1:3).
4. **Plaster thickness** (16 mm per face) and **plaster mortar class**
   (Class B). Exterior faces may need Class A or a thicker coat.
5. **Rebar spacing** (vertical @ 0.60 m, horizontal every 3rd course) and
   **bar size** (10 mm). These come from the structural plans.
6. **Rebar waste** (5% on top of the lap-inclusive table values).
7. **Wall footing size** (0.60 × 0.20 m) and **concrete class** (Class A).
   This is the most project-specific value in the file: footing size depends
   on soil bearing capacity and loads, and only the structural plans can
   give it.
8. **Mortar and concrete proportion tables** (cement bags and sand/gravel per
   m³). Confirm them against the Fajardo edition you use.
9. **No waste on mortar, plaster or concrete.** Only blocks and rebar carry
   a waste allowance. Many estimators add 5–10% to cement and aggregates.
   To add it, increase the per-m³ values in the mix tables.
10. **Unit prices.** These are 2025 Metro Manila placeholders. Use current
    supplier quotes for your location.
