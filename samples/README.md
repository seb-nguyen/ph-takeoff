# Sample floor plans

Three small DXF floor plans to try the app with ("Try a sample") and to test
it end to end. `backend/tests/test_samples.py` asserts every number on this
page, so if you change a plan, update this page and the test together.

Regenerate the files with:

```
python samples/generate_samples.py      # needs ezdxf (backend/requirements.txt)
```

The plans use different layer names, units and wall styles on purpose: that
is what the layer picker and the unit detection are for.

## How the expected numbers were worked out

Settings for every number below: wall height **3.0 m**, door height
**2.1 m**, window height **1.2 m**, "wall lines stop at openings" **on**,
plaster **2 faces**, wall footing **on**, default factors and prices from
`backend/app/factors.toml`.

Per wall layer (API_CONTRACT.md section 3.2):

- **line length** = total length of all lines on the layer
- **drawn length** = line length / 2 for double-line walls (two faces per
  wall), or the line length itself for centrelines
- **gross length** = drawn length + widths of the openings on that wall (the
  wall lines stop at openings, so the gaps are added back)
- **gross area** = gross length x 3.0; **net area** = gross area - openings area

Each opening's width is the longer side of the bounding box of its lines (a
door leaf + swing arc is a w x w square; a window spans w x wall thickness),
and it belongs to the wall layer with the nearest line segment to its centre.

BOM formulas are in API_CONTRACT.md section 3.4. Rounding: pcs and bags round
**up** to a whole number, m3 rounds **up** to 0.01; amount = qty x price.

---

## 1. `simple-room.dxf`: one room, every number checkable by hand

| | |
|---|---|
| Units | millimetres, `$INSUNITS = 4` (read from the header) |
| Wall style | double line (both faces), lines stop at the openings |
| Walls | `A-WALL`: all 150 mm, pick **6" CHB** |
| Openings | `A-DOOR`: 1 door block, 0.90 m. `A-WINDOW`: 1 window as 3 parallel lines, 1.20 m |
| Noise (ignore) | `A-FURN` (bed, pillows, side table circle), `A-ANNO-TEXT` (room name), `A-ANNO-DIMS` (2 dimensions) |

Geometry: wall centreline 4.00 x 3.00 m, walls 0.15 m thick, outer corner at
(0, 0). Outer face 4.15 x 3.15 m, inner face 3.85 x 2.85 m. Door in the south
wall at x = 1.00 to 1.90 (hinge on the left, swings in). Window in the north
wall at x = 1.50 to 2.70.

Layers with geometry: `A-DOOR`, `A-FURN`, `A-WALL`, `A-WINDOW` (text and
dimensions are not geometry). Drawing bounds: (0, 0) to (4.15, 3.15).

**Takeoff, `A-WALL` (6")**

```
line length   outer face 2 x (4.15 + 3.15) = 14.60
              inner face 2 x (3.85 + 2.85) = 13.40
              minus the gaps in both faces  2 x (0.90 + 1.20) = 4.20
              14.60 + 13.40 - 4.20 = 23.80 m       (8 entities: 2 polylines + 6 lines)
drawn length  23.80 / 2 = 11.90 m
gross length  11.90 + 0.90 + 1.20 = 14.00 m        (= centreline perimeter 2 x (4 + 3))
gross area    14.00 x 3.0 = 42.00 m2
openings      door 0.90 x 2.10 = 1.89, window 1.20 x 1.20 = 1.44 -> 3.33 m2
net area      42.00 - 3.33 = 38.67 m2
```

| Opening layer | Kind | Width | Centre (m) | Wall |
|---|---|---|---|---|
| A-DOOR | door | 0.90 | (1.45, 0.60) | A-WALL |
| A-WINDOW | window | 1.20 | (2.10, 3.075) | A-WALL |

**BOM** (A_6in = 38.67 m2, A = 38.67 m2, L = 14.00 m)

| Section | Code | Arithmetic | Qty | Amount (PHP) |
|---|---|---|---|---|
| Masonry (CHB laying) | CHB6 | 38.67 x 12.5 x 1.05 = 507.54 | 508 pcs | 508 x 22 = 11,176.00 |
| Masonry (CHB laying) | CEMENT | V = 38.67 x 0.0844 = 3.263748 m3; x 12 = 39.16 | 40 bags | 40 x 265 = 10,600.00 |
| Masonry (CHB laying) | SAND | 3.263748 x 1.0 | 3.27 m3 | 3.27 x 1500 = 4,905.00 |
| Reinforcement | REBAR10 | 38.67 x (2.13 + 1.80) x 1.05 / 6.0 = 26.60 | 27 pcs | 27 x 210 = 5,670.00 |
| Plastering | CEMENT | V = 38.67 x 2 x 0.016 = 1.23744 m3; x 12 = 14.85 | 15 bags | 15 x 265 = 3,975.00 |
| Plastering | SAND | 1.23744 x 1.0 | 1.24 m3 | 1.24 x 1500 = 1,860.00 |
| Wall footing | CEMENT | V = 14.00 x 0.60 x 0.20 = 1.68 m3; x 9 = 15.12 | 16 bags | 16 x 265 = 4,240.00 |
| Wall footing | SAND | 1.68 x 0.5 = 0.84 (see note) | 0.84 m3 | 0.84 x 1500 = 1,260.00 |
| Wall footing | GRAVEL | 1.68 x 1.0 (see note) | 1.68 m3 | 1.68 x 1700 = 2,856.00 |
| | | | **Grand total** | **46,542.00** |

Note: in floating point `14.0 * 0.6 * 0.2` is `1.6800000000000002`, so a
plain `ceil(x * 100) / 100` would give 0.85 and 1.69. The contract's `1e-9`
epsilon keeps them at 0.84 and 1.68.

Materials summary: CHB6 508 pcs; CEMENT 40 + 15 + 16 = 71 bags (18,815.00);
SAND 3.27 + 1.24 + 0.84 = 5.35 m3 (8,025.00); REBAR10 27 pcs; GRAVEL 1.68 m3.

---

## 2. `bungalow-2br.dxf`: realistic 2-bedroom bungalow

| | |
|---|---|
| Units | millimetres, `$INSUNITS = 4` (header) |
| Wall style | double line, lines stop at the openings |
| Walls | `A-WALL-EXT`: exterior, 150 mm, pick **6" CHB**. `A-WALL-INT`: interior, 100 mm, pick **4" CHB** |
| Openings | `A-DOOR`: 5 door blocks. `A-WINDOW`: 7 windows, each a rectangle + glass line |
| Columns | `S-COLS`: 10 RC columns, each an outline + solid HATCH. The app guesses **Column**; set it to Ignore to match the wall-only numbers below |
| Noise (ignore) | `A-GRID` (grid lines crossing the walls + bubbles), `A-FURN` (beds, sofa, dining set, counter, WC as ELLIPSE, plant as SPLINE), `A-ANNO-TEXT`, `A-ANNO-DIMS`, `A-FLOR-PATT` (HATCH) |

Geometry: exterior wall centreline 10.00 x 8.00 m, outer corner at (0, 0),
so the outer face is 10.15 x 8.15 m and the inner face 9.85 x 7.85 m. Inside:

- a long interior wall (centreline y = 4.60) across the full width, between
  the living/dining zone (south) and the bedroom zone (north);
- two short interior walls (centrelines x = 4.00 and x = 5.60) from the long
  wall to the north wall, enclosing the T&B.

Interior walls run between the faces of the walls they meet (clear span); the
exterior inner face is not trimmed at those T-junctions.

| Opening | Wall | Position | Width |
|---|---|---|---|
| D1 main door | south (ext) | x 2.60 to 3.50, swings in | 0.90 |
| D5 kitchen door | east (ext) | y 1.00 to 1.80, rotated block | 0.80 |
| D2 bedroom 1 door | long interior wall | x 3.00 to 3.80, **mirrored** block | 0.80 |
| D3 T&B door | long interior wall | x 4.20 to 4.90 | 0.70 |
| D4 bedroom 2 door | long interior wall | x 5.80 to 6.60 | 0.80 |
| WS1 living | south | x 0.60 to 1.80 | 1.20 |
| WS2 dining | south | x 6.50 to 8.00 | 1.50 |
| WE1 kitchen | east | y 2.60 to 3.60 | 1.00 |
| WN1 bedroom 1 | north | x 1.40 to 2.60 | 1.20 |
| WN2 T&B | north | x 4.50 to 5.10 | 0.60 |
| WN3 bedroom 2 | north | x 7.20 to 8.40 | 1.20 |
| WW1 bedroom 1 | west | y 5.80 to 7.00 | 1.20 |

Layers with geometry: `A-DOOR` (10 = 5 leaves + 5 arcs), `A-FURN` (13),
`A-GRID` (14), `A-WALL-EXT` (18), `A-WALL-INT` (12), `A-WINDOW` (14),
`S-COLS` (10; the hatches are not geometry).

**Takeoff, `A-WALL-EXT` (6")**

```
openings in it  doors 0.90 + 0.80 = 1.70
                windows 1.20 + 1.50 + 1.00 + 1.20 + 0.60 + 1.20 + 1.20 = 7.90
                total width 9.60 m
line length     outer face 2 x (10.15 + 8.15) = 36.60
                inner face 2 x (9.85 + 7.85)  = 35.40
                minus the gaps in both faces 2 x 9.60 = 19.20
                36.60 + 35.40 - 19.20 = 52.80 m
drawn length    52.80 / 2 = 26.40 m
gross length    26.40 + 9.60 = 36.00 m             (= centreline perimeter 2 x (10 + 8))
gross area      36.00 x 3.0 = 108.00 m2
openings        doors 1.70 x 2.10 = 3.57, windows 7.90 x 1.20 = 9.48 -> 13.05 m2
net area        108.00 - 13.05 = 94.95 m2
```

**Takeoff, `A-WALL-INT` (4")**

```
openings in it  doors 0.80 + 0.70 + 0.80 = 2.30 m
line length     long wall: 2 faces x (9.85 - 2.30) = 15.10
                T&B walls: 2 walls x 2 faces x 3.35 = 13.40   (3.35 = 8.00 - 4.65)
                15.10 + 13.40 = 28.50 m
drawn length    28.50 / 2 = 14.25 m
gross length    14.25 + 2.30 = 16.55 m             (= clear spans 9.85 + 3.35 + 3.35)
gross area      16.55 x 3.0 = 49.65 m2
openings        2.30 x 2.10 = 4.83 m2
net area        49.65 - 4.83 = 44.82 m2
```

Every opening goes to the wall it sits in. Centres (m), the nearest wall and
its distance:

| Opening | Centre | Wall (distance) |
|---|---|---|
| D1 | (3.05, 0.60) | A-WALL-EXT (0.636) |
| D5 | (9.60, 1.40) | A-WALL-EXT (0.566) |
| D2 | (3.40, 5.05) | A-WALL-INT (0.550) |
| D3 | (4.55, 5.00) | A-WALL-INT (0.495) |
| D4 | (6.20, 5.05) | A-WALL-INT (0.550) |
| WS1 | (1.20, 0.075) | A-WALL-EXT (0.605) |
| WS2 | (7.25, 0.075) | A-WALL-EXT (0.754) |
| WE1 | (10.075, 3.10) | A-WALL-EXT (0.506) |
| WN1 | (2.00, 8.075) | A-WALL-EXT (0.605) |
| WN2 | (4.80, 8.075) | A-WALL-EXT (0.309; nearest interior line is 0.754 away) |
| WN3 | (7.80, 8.075) | A-WALL-EXT (0.605) |
| WW1 | (0.075, 6.40) | A-WALL-EXT (0.605) |

**BOM** (A_4in = 44.82, A_6in = 94.95, A = 139.77 m2, L = 36.00 + 16.55 = 52.55 m)

| Section | Code | Arithmetic | Qty | Amount (PHP) |
|---|---|---|---|---|
| Masonry (CHB laying) | CHB4 | 44.82 x 12.5 x 1.05 = 588.26 | 589 pcs | 589 x 16 = 9,424.00 |
| Masonry (CHB laying) | CHB6 | 94.95 x 12.5 x 1.05 = 1246.22 | 1247 pcs | 1247 x 22 = 27,434.00 |
| Masonry (CHB laying) | CEMENT | V = 44.82 x 0.0435 + 94.95 x 0.0844 = 1.94967 + 8.01378 = 9.96345 m3; x 12 = 119.56 | 120 bags | 120 x 265 = 31,800.00 |
| Masonry (CHB laying) | SAND | 9.96345 x 1.0 | 9.97 m3 | 9.97 x 1500 = 14,955.00 |
| Reinforcement | REBAR10 | 139.77 x 3.93 x 1.05 / 6.0 = 96.13 | 97 pcs | 97 x 210 = 20,370.00 |
| Plastering | CEMENT | V = 139.77 x 2 x 0.016 = 4.47264 m3; x 12 = 53.67 | 54 bags | 54 x 265 = 14,310.00 |
| Plastering | SAND | 4.47264 x 1.0 | 4.48 m3 | 4.48 x 1500 = 6,720.00 |
| Wall footing | CEMENT | V = 52.55 x 0.60 x 0.20 = 6.306 m3; x 9 = 56.75 | 57 bags | 57 x 265 = 15,105.00 |
| Wall footing | SAND | 6.306 x 0.5 = 3.153 | 3.16 m3 | 3.16 x 1500 = 4,740.00 |
| Wall footing | GRAVEL | 6.306 x 1.0 | 6.31 m3 | 6.31 x 1700 = 10,727.00 |
| | | | **Grand total** | **155,585.00** |

Materials summary: CHB4 589; CHB6 1247; CEMENT 120 + 54 + 57 = 231 bags
(61,215.00); SAND 9.97 + 4.48 + 3.16 = 17.61 m3 (26,415.00); REBAR10 97;
GRAVEL 6.31 m3.

**Columns** (`S-COLS` set to Column; column height = wall height 3.0 m;
`[columns]` defaults: Class A, 4-16 mm main bars + 0.60 m splice, 10 mm ties
@ 0.15 m, 40 mm cover, 75 mm hooks; bars by cutting list from 6.0 m bars)

| Mark | Size | Qty | Where | Concrete |
|---|---|---|---|---|
| C1 | 250 x 250 | 8 | 4 corners; W and E walls at y = 4.60; N wall at x = 4.00 and 5.60 (flush with the outer face) | 8 x 0.0625 x 3.0 = 1.50 m3 |
| C2 | 200 x 200 | 2 | interior T-junctions at (4.00, 4.60) and (5.60, 4.60) | 2 x 0.04 x 3.0 = 0.24 m3 |

| Section | Code | Working | Qty | Amount (PHP) |
|---|---|---|---|---|
| Columns (RC) | CEMENT | V = 1.74 m3; x 9 = 15.66 | 16 bags | 16 x 265 = 4,240.00 |
| Columns (RC) | SAND | 1.74 x 0.5 = 0.87 | 0.87 m3 | 0.87 x 1500 = 1,305.00 |
| Columns (RC) | GRAVEL | 1.74 x 1.0 | 1.74 m3 | 1.74 x 1700 = 2,958.00 |
| Columns (RC) | REBAR16 | 10 columns x 4 = 40 bars of 3.0 + 0.6 = 3.6 m, one per 6.0 m bar | 40 pcs | 40 x 550 = 22,000.00 |
| Columns (RC) | REBAR10 | ties: 3.0 / 0.15 + 1 = 21 per column. C1: 2 x (0.17 + 0.17) + 0.15 = 0.83 m, 7 per bar, 168 ties = 24 bars. C2: 2 x (0.12 + 0.12) + 0.15 = 0.63 m, 9 per bar, 42 ties = 4.67 -> 5 bars | 29 pcs | 29 x 210 = 6,090.00 |
| | | | **Columns total** | **36,593.00** |

With the columns, the grand total is 155,585.00 + 36,593.00 = **192,178.00**.

---

## 3. `cabin-meters.dxf`: Filipino layer names, metres, no units header

| | |
|---|---|
| Units | **metres**, `$INSUNITS = 0` (unitless), so the app must **guess**: largest extent 5.05 <= 200 -> metres |
| Wall style | **centrelines** (single lines), with gaps at the openings: pick wall mode "centerline" |
| Walls | `PADER` (wall): pick **4" CHB** |
| Openings | `PINTO` (door): 2 inserts of one 1-metre door block scaled to 0.9 and 0.8 (one mirrored). `BINTANA` (window): 3 windows, one as 3 lines, two as rectangle + glass line, 0.10 m deep |
| Noise (ignore) | `MUWEBLES` (furniture: bed, table circle), `TEKSTO` (room names SALA, KWARTO) |

Geometry: wall centreline 5.00 x 4.00 m with a partition at x = 3.00 between
the sala (west) and the kwarto (east), from the south wall to the north wall.

| Opening | Wall | Position | Width | Centre |
|---|---|---|---|---|
| main door | south | x 1.00 to 1.90 | 0.90 | (1.45, 0.50) |
| kwarto door | partition | y 1.00 to 1.80 | 0.80 | (3.45, 1.40) |
| sala window | north | x 0.90 to 2.10 | 1.20 | (1.50, 4.00) |
| kwarto window | north | x 3.60 to 4.60 | 1.00 | (4.10, 4.00) |
| kwarto window | east | y 1.50 to 2.50 | 1.00 | (5.00, 2.00) |

Layers with geometry: `BINTANA` (7), `MUWEBLES` (2), `PADER` (6), `PINTO` (4).
Drawing bounds: (0, 0) to (5.05, 4.05).

**Takeoff, `PADER` (4", centreline mode)**

```
line length   south 5.00 - 0.90 = 4.10
              east  4.00 - 1.00 = 3.00
              north 5.00 - 1.20 - 1.00 = 2.80
              west  4.00
              partition 4.00 - 0.80 = 3.20
              4.10 + 3.00 + 2.80 + 4.00 + 3.20 = 17.10 m
drawn length  17.10 m                               (centrelines: not halved)
gross length  17.10 + 0.90 + 0.80 + 1.20 + 1.00 + 1.00 = 22.00 m   (= 2 x (5 + 4) + 4)
gross area    22.00 x 3.0 = 66.00 m2
openings      doors (0.90 + 0.80) x 2.10 = 3.57, windows (1.20 + 1.00 + 1.00) x 1.20 = 3.84 -> 7.41 m2
net area      66.00 - 7.41 = 58.59 m2
```

**BOM** (A_4in = 58.59 m2, A = 58.59 m2, L = 22.00 m)

| Section | Code | Arithmetic | Qty | Amount (PHP) |
|---|---|---|---|---|
| Masonry (CHB laying) | CHB4 | 58.59 x 12.5 x 1.05 = 768.99 | 769 pcs | 769 x 16 = 12,304.00 |
| Masonry (CHB laying) | CEMENT | V = 58.59 x 0.0435 = 2.548665 m3; x 12 = 30.58 | 31 bags | 31 x 265 = 8,215.00 |
| Masonry (CHB laying) | SAND | 2.548665 x 1.0 | 2.55 m3 | 2.55 x 1500 = 3,825.00 |
| Reinforcement | REBAR10 | 58.59 x 3.93 x 1.05 / 6.0 = 40.30 | 41 pcs | 41 x 210 = 8,610.00 |
| Plastering | CEMENT | V = 58.59 x 2 x 0.016 = 1.87488 m3; x 12 = 22.50 | 23 bags | 23 x 265 = 6,095.00 |
| Plastering | SAND | 1.87488 x 1.0 | 1.88 m3 | 1.88 x 1500 = 2,820.00 |
| Wall footing | CEMENT | V = 22.00 x 0.60 x 0.20 = 2.64 m3; x 9 = 23.76 | 24 bags | 24 x 265 = 6,360.00 |
| Wall footing | SAND | 2.64 x 0.5 = 1.32 | 1.32 m3 | 1.32 x 1500 = 1,980.00 |
| Wall footing | GRAVEL | 2.64 x 1.0 | 2.64 m3 | 2.64 x 1700 = 4,488.00 |
| | | | **Grand total** | **54,697.00** |

Materials summary: CHB4 769; CEMENT 31 + 23 + 24 = 78 bags (20,670.00); SAND
2.55 + 1.88 + 1.32 = 5.75 m3 (8,625.00); REBAR10 41; GRAVEL 2.64 m3.

---

## Drafting details the plans include on purpose

- **Gaps at openings**: wall lines stop at every door and window, as
  architects draw them. Turning "wall lines stop at openings" off would lose
  the wall above each door and window.
- **Door blocks** are INSERTs with the leaf and arc on layer `0` inside the
  block: plain (simple-room, bungalow D1, D3, D4), rotated 90 degrees
  (bungalow D5), mirrored with a negative X scale (bungalow D2, cabin kwarto
  door) and scaled from a 1-metre block (cabin).
- **Noise geometry** the user must leave unselected: grid lines that cross
  the walls, furniture with circles, an ellipse and a spline, a hatch, text
  and dimensions.
- **Mixed entity types** for walls: LWPOLYLINEs and LINEs.
