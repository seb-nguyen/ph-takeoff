# PH Takeoff

**Upload a DXF floor plan, tag the wall, door and window layers, and get a
bill of materials and peso cost estimate for CHB walls in seconds. The result
exports to a contractor-style Excel file.**

![PH Takeoff screenshot](docs/screenshot.png)

## The problem

In the Philippines, most quantity takeoff for small and mid-size building
projects is still done by hand. An estimator:

1. measures every wall on the printed or PDF plan,
2. subtracts the doors and windows,
3. multiplies the areas by factors from Fajardo's *Simplified Construction
   Estimate*, and
4. types the results into Excel.

A two-bedroom bungalow takes hours. A missed wall, a double-counted door or a
wrong factor silently changes the bid.

PH Takeoff reads the CAD drawing the architect already made and does the
measuring and the arithmetic. It shows every intermediate number (lengths,
areas, openings, factors) so the estimator can check the work instead of
redoing it.

**Who it's for:** Philippine contractors, quantity surveyors and estimators
pricing CHB masonry work, and engineering students learning estimating with
Fajardo.

## Features

- **DXF upload** (up to 20 MB), or one click to load a bundled sample plan.
- **Plan preview** drawn as SVG, plus a list of layers with their entity
  counts and total line lengths. Scroll to zoom at the pointer, pan with the
  Pan tool or the middle mouse button, and read the cursor's coordinates in
  metres.
- **Measure tool.** Click two points to check a dimension against the
  drawing (and so the drawing units) before trusting the takeoff. Points
  snap to line ends and to lines; the distance and its Δx/Δy are shown.
- **3D view.** One click raises the plan to wall height. Walls are colored by
  CHB size, the wall above doors and around windows is filled back in (the
  same add-back the takeoff uses), and doors and windows are see-through
  panes. Click a wall to see its layer's working (drawn length + openings ×
  height − openings = net area), or an opening to see width × height. Window
  heads are lined up with door heads, since a plan has no sill heights.
- **Area to count.** Real drawing files often hold several views side by
  side: the same plan twice, a roof plan, other floors. Drag a box on the
  plan and only the lines inside it are counted (a line counts if the
  center of its bounding box is inside). The 3D view and the Excel file
  follow the box.
- **Layer roles.** Give each layer one role: ignore, wall 4" CHB, wall 6" CHB,
  column, door or window. The app pre-selects roles by guessing from common English,
  Filipino and Spanish layer names (`WALL`/`PADER`, `COLUMN`/`HALIGI`, `DOOR`/`PINTO`,
  `WINDOW`/`BINTANA`, and so on). You can change any of them, and the
  browser remembers your choice for that layer name, so the next drawing
  from the same office starts with the right roles.
- **Project files.** Save the drawing and every choice made about it
  (roles, settings, specs, opening heights, prices, markups) as one
  `.takeoff.json` file. Open it later, or send it to a colleague, and the
  estimate comes back exactly as it was.
- **Units** come from the DXF header (`$INSUNITS`) or are guessed from the
  drawing size. You can override them with mm, cm, m, in or ft.
- **Wall modes:** double-line (both wall faces drawn, the architect's usual
  style) or centerline, set for the drawing and overridable per wall layer.
  The app checks each wall layer's geometry (do its lines have a parallel
  partner a wall's thickness away?) and warns when a layer looks drawn in
  the other style, which would halve or double its length, with a one-click
  fix.
- **Automatic openings.** Doors and windows are detected from geometry and
  subtracted from the nearest wall.
- **Door and window schedule.** Openings are grouped into types (D1, D2…,
  W1, W2…) by kind and width, labeled on the plan, with a count and area per
  type. A plan has no heights, so each type's height can be set from the
  plans' schedule (a 0.60 m toilet window, a 2.40 m main door). Point at a
  row to find its openings on the plan.
- **Per-layer walls.** Each wall layer can have its own height (lower
  partitions, a higher firewall) and its own footing switch (interior
  partitions often sit on the slab with no footing).
- **Reinforced concrete columns.** Give the column layer the Column role and
  each column on it is found (an outline, with or without hatch or cross
  lines; square, rectangular, turned or round), grouped into a column
  schedule (C1 250 × 250, C2 ⌀ 300…) and costed: concrete, main bars and
  10 mm ties. The bars are counted by cutting list, as they are bought (a
  3.6 m main bar takes a whole 6 m bar). Concrete class, bar count and size,
  and tie spacing are project specs; column height defaults to the wall
  height. Columns show on the plan with their marks and stand in the 3D view.
- **Bill of materials** in up to five sections:
  - masonry: 4"/6" CHB, plus cement and sand for laying
  - 10 mm rebar
  - plaster: cement and sand
  - wall footing: cement, sand and gravel
  - RC columns: cement, sand, gravel, main bars and ties
- **Project specs in the app.** Set CHB waste, the laying and plaster mortar
  classes, plaster thickness, rebar spacing (vertical @ 0.40/0.60/0.80 m,
  horizontal every 2/3/4 courses, from Fajardo Table 2-4), commercial bar
  length and waste, and the footing size and concrete class. Each change is
  marked, remembered by the browser and used in the Excel file, so the
  factors can be matched to each project's plans without editing a file.
- **Editable unit prices.** Prices change by region, supplier and month, so
  the defaults are labeled as rough samples. Type in your supplier's prices.
  The browser remembers them, and the estimate and Excel file use them.
- **Project cost.** The materials total is taken to a contract price the way
  PH contractors build one: labor (% of materials), contingency and
  overhead & profit (% of direct cost), and VAT, with the cost per m² of
  wall. Every rate is editable; set any to 0. A bar shows how the total
  splits.
- **Printed report.** Print the results (or save them as PDF) as a clean
  report: project, drawing and date, the plan with its opening marks, the
  takeoff, the schedule, the bill of materials and the project cost.
- **Excel export** with five sheets:
  - **Estimate**: sections numbered I, II, III, live `=Qty*UnitCost` formulas,
    subtotals, the materials total, and a project cost summary whose rates
    are editable cells
  - **Materials Summary**
  - **Takeoff**: walls, openings and the column schedule
  - **Door & Window Schedule**
  - **Factors**: every factor and setting used, so any estimate can be audited
- **Transparent factors.** Every number lives in one TOML file with its
  source. See [docs/MATERIAL_FACTORS.md](docs/MATERIAL_FACTORS.md).
- **Stateless API.** Nothing is stored on the server; the browser re-sends
  the drawing with each request.

## How it works

```mermaid
flowchart LR
    A["DXF file"] --> B["ezdxf: read modelspace,<br/>flatten to polylines in meters"]
    B --> C["Layer roles:<br/>wall 4in / wall 6in / door / window"]
    C --> D["Wall length per layer<br/>(double-line ÷ 2, or centerline)"]
    C --> E["Openings: cluster entities,<br/>width = longer side of bounding box"]
    E --> F["Assign each opening<br/>to the nearest wall layer"]
    D --> G["Gross length = drawn + opening widths<br/>Net area = gross length × height − openings"]
    F --> G
    G --> H["Bill of materials<br/>(Fajardo factors, factors.toml)"]
    H --> I["JSON → React UI"]
    H --> J["openpyxl → Excel"]
```

1. **Read and flatten.** [ezdxf](https://ezdxf.mozman.de/) reads the drawing's
   modelspace and turns `LINE`, `LWPOLYLINE`, `POLYLINE`, `ARC`, `CIRCLE`,
   `ELLIPSE`, `SPLINE` and block references (`INSERT`, decomposed
   recursively) into simple polylines in meters. Curves are flattened to
   within 1 cm. Text, hatches and dimensions are ignored.
2. **Layer roles.** You tell the app which layers are walls (and their CHB
   size), doors and windows. Picking the CHB size also sets the wall
   thickness: 100 mm for 4", 150 mm for 6".
3. **Wall length.** In double-line mode, the length of all lines on a wall
   layer is halved. Both faces of each wall are drawn, so half the total is
   the centerline length. For a rectangular room this is exact: the average
   of the inner and outer perimeters equals the centerline perimeter. In
   centerline mode, the length is used as-is.
4. **Openings.** On each door/window layer, entities whose bounding boxes lie
   within 0.20 m of each other are grouped as one opening, such as a door leaf
   plus its swing arc, or a window's three parallel lines. The opening's width
   is the longer side of the group's bounding box. Its height comes from the
   door or window height setting. Each opening is assigned to the wall layer
   whose nearest segment is closest to the opening's center.
5. **Add the gaps back, then subtract.** Architects stop wall lines at doors
   and windows. So the app first adds each opening's width back to the wall
   length, then subtracts the opening's area. This keeps the wall above a door
   (you can turn this off). For example, a 4.00 m wall with a 0.90 m door,
   3.00 m high:

   | | Calculation | Result |
   |-|-------------|--------|
   | Drawn length | | 3.10 m |
   | Gross area | (3.10 + 0.90) × 3.00 | 12.00 m² |
   | Net area | 12.00 − 0.90 × 2.10 | **10.11 m²** |
   | Without the add-back (wrong) | 3.10 × 3.00 − 1.89 | 7.41 m² |

6. **Bill of materials.** The net area per CHB size drives the factors from
   [`factors.toml`](backend/app/factors.toml), mostly from Fajardo (40 kg
   cement bags):

   | Item | Formula (defaults) |
   |------|--------------------|
   | CHB | net area × 12.5 pcs/m² × 1.05 waste |
   | Laying + cell-fill mortar | net area × 0.0435 m³/m² (4") or 0.0844 m³/m² (6"), Class B 1:3 → 12 bags cement + 1.0 m³ sand per m³ |
   | 10 mm rebar | net area × (2.13 + 1.80) m/m² × 1.05 ÷ 6 m bars |
   | Plaster | net area × faces × 0.016 m, Class B mortar |
   | Wall footing | gross length × 0.60 × 0.20 m, Class A 1:2:4 → 9 bags cement, 0.5 m³ sand, 1.0 m³ gravel per m³ |

   Each line is rounded up: pieces and bags to whole numbers, m³ to 0.01.
   [docs/MATERIAL_FACTORS.md](docs/MATERIAL_FACTORS.md) lists every factor
   with its source, and works through 10 m² of 4" and 6" wall by hand.
7. **Export.** [openpyxl](https://openpyxl.readthedocs.io/) writes the
   workbook with real Excel formulas, so the contractor can keep editing
   prices in Excel.

The full API and formula specification is in
[API_CONTRACT.md](API_CONTRACT.md). The design decisions and scope are in
[PLAN.md](PLAN.md).

## Tech stack

| Layer | Tools |
|-------|-------|
| Backend | Python 3.12, FastAPI, Uvicorn, pydantic v2, ezdxf, openpyxl, `tomllib` |
| Frontend | React 19, Vite, plain CSS, SVG plan preview, three.js 3D view (loaded only when opened; no UI or state libraries) |
| Tests | pytest, httpx (FastAPI `TestClient`) |
| Hosting | Render (API, free tier), Vercel (static frontend, free tier) |

## Repository layout

```
ph-takeoff/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI routes under /api
│   │   ├── models.py          Settings model (pydantic)
│   │   ├── dxf_reader.py      DXF → polylines in meters, unit detection
│   │   ├── takeoff.py         wall lengths, opening clustering, net areas
│   │   ├── bom.py             bill of materials and rounding
│   │   ├── excel.py           Excel workbook (openpyxl)
│   │   ├── factors.py         loads factors.toml
│   │   └── factors.toml       every factor and default price, with sources
│   ├── tests/                 pytest suite
│   ├── requirements.txt       pinned runtime dependencies
│   └── requirements-dev.txt   + pytest, httpx
├── frontend/                  React + Vite app
├── samples/                   sample DXF plans and generate_samples.py
├── docs/
│   ├── DEPLOY.md              Render + Vercel step by step
│   └── MATERIAL_FACTORS.md    factor reference and worked example
├── API_CONTRACT.md            endpoints, settings and formulas
├── PLAN.md                    decisions and scope
└── render.yaml                Render Blueprint for the API
```

## Try it

Three sample plans live in [`samples/`](samples/). In the app, choose one
from the sample list (or upload it), check the layer roles, and run the
estimate.

| File | What it exercises |
|------|-------------------|
| `simple-room.dxf` | A single room. Small enough to check the numbers by hand. |
| `bungalow-2br.dxf` | The typical case: a two-bedroom bungalow with exterior and interior walls, doors and windows, drawn double-line, and 10 RC columns (two sizes) on `S-COLS`. |
| `cabin-meters.dxf` | A harder case. Its layers have Filipino names: `PADER` (wall), `PINTO` (door) and `BINTANA` (window). The role guesser recognizes them. It is drawn in meters with **no units header**, so the app has to guess the units. Its walls are drawn as **centerlines**: the app notices and offers to measure `PADER` as centerlines in one click. |

## Run locally

You need **Python 3.12** (3.11 or newer works, because the app uses
`tomllib`) and **Node.js 20.19+ or 22.12+** (required by Vite).

### Backend (http://localhost:8000)

Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

If PowerShell refuses to run `Activate.ps1`, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use
`.venv\Scripts\activate.bat` from `cmd`.

macOS / Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Check it at http://localhost:8000/api/health.

### Frontend (http://localhost:5173)

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to `http://localhost:8000`,
so no environment variables are needed locally.

### Tests

With the backend virtual environment active:

```bash
cd backend
python -m pytest
```

### Regenerate the sample DXFs

From the repository root, with the backend virtual environment active
(the script uses ezdxf):

```bash
python samples/generate_samples.py
```

## Editing factors and prices

- **Factors** (blocks per m², mortar per m², mix proportions, rebar spacing,
  plaster thickness, footing size, waste allowances, markups) live in
  [`backend/app/factors.toml`](backend/app/factors.toml). Edit the file and
  restart the backend. No code changes are needed. The values engineers
  change most often per project can also be set in the app (**4. Specs** and
  **Project cost**) without touching the file.
- **Default prices** are in the same file under `[items.*]`. They are rough
  2025 Metro Manila placeholders.
- **Your own prices** can be typed straight into the materials table in the
  app. The browser remembers them, and they are used in the Excel export.

## Deploy

The API runs on Render's free tier, either through the included
[`render.yaml`](render.yaml) Blueprint or as a manual web service with root
directory `backend`. The frontend runs on Vercel's free tier with root
directory `frontend`.

Set two environment variables:

- `VITE_API_URL` on Vercel: the Render URL. It is read at build time, so
  redeploy after setting it.
- `ALLOWED_ORIGINS` on Render: the Vercel URL, for CORS.

Step-by-step instructions and troubleshooting are in
[docs/DEPLOY.md](docs/DEPLOY.md).

## Tested on real drawings

The bundled samples were generated by a script, so they are clean by
construction. To see how the app copes with drawings made by other people,
it was run on two free AutoCAD sample files from Autodesk (not included in
this repository), converted from DWG to DXF:

| Drawing | What happened | What changed |
|---------|---------------|--------------|
| `house_plan` (US house, inches) | The same floor plan appears twice in the file, so every wall was counted twice. `ELIGHTWALL` (wall-mounted lights) was guessed as a wall. | Added the area box: the wall length halved, as expected. Electrical layers are no longer guessed as walls. |
| `home_floor_plan` (3-storey house, mm, 194 layers, 49,000 lines) | Three floors, a roof and a site plan side by side were all counted together. The role pickers were squeezed unreadable by long layer names. Doors and windows sit on layers like `F_FITT`, so none were found. | The area box counts one floor at a time. The role picker keeps its width. Openings on such layers must be assigned by hand. |

## Known limitations

PH Takeoff is a focused MVP. Know these limits before you trust a number:

- **Materials for CHB walls and RC columns only.** There is no formwork, tie
  wire, footing rebar or column footings. Beams, slabs, roofing, finishes,
  and the doors and windows themselves are not estimated. Labor is a
  percentage of the materials cost, not a measured rate.
- **Columns don't reduce the wall area.** Walls are measured from their own
  lines; where wall lines run through a column, its width is counted as CHB
  too. Column ties are spaced evenly (no closer spacing at the ends).
- **A plan has no heights.** Door and window heights come from the settings,
  per opening type at most: openings of the same kind within 3 cm in width
  share one height.
- **Walls are assumed full height and single storey.** Each wall layer has
  one height. The app does not handle gables, parapets, walls of varying
  height within a layer, or multi-storey buildings.
- **Openings are found by clustering geometry** on the opening layers.
  Openings that touch, or sit within 0.20 m of each other, merge into one
  (e.g. a door beside a window on the same layer). In horizontal and
  vertical walls the width is the longer side of the opening's bounding box;
  in diagonal walls it is measured along the wall.
- **Each opening is assigned to the wall layer nearest its center.** If an
  opening sits near a junction of two wall layers with different CHB sizes,
  it may be subtracted from the wrong one.
- **Double-line mode assumes both faces of every wall are drawn** on the
  chosen layers, and that those layers contain nothing else. A wall drawn
  with one face only is counted at half its length. Furniture, grid lines or
  column outlines on a wall layer are counted as wall. Short jamb and
  end-cap lines across the wall (up to the CHB thickness + 5 cm) are
  recognized and left out; caps drawn thicker than that are counted.
- **Unit guessing.** When `$INSUNITS` is missing, the units are guessed from
  the drawing size: a largest extent over 2000 drawing units means mm, over
  200 means cm, otherwise m. An unusual drawing can be misread. Check the
  detected units and override them if needed.
- **Curved walls are approximated** by short straight segments (within
  1 cm).
- **Large drawings are slow.** The API is stateless, so the whole file is
  re-read on every change: a 14 MB drawing takes about 20 seconds each time.
- **Openings need recognizable layers.** Doors and windows on layers named
  for something else (fittings, furniture) are not found until you assign
  those layers by hand, and then everything else on them is treated as an
  opening too.
- **DXF only.** DWG files must be saved as DXF first. Only modelspace is
  read. Text, hatches, dimensions, paperspace layouts and external
  references are ignored.
- **One footing size.** The footing (0.60 × 0.20 m by default) has one size
  for the whole estimate. It can be switched off per wall layer, but not
  sized per layer.
- **The factors are reference values** from Fajardo and common practice, not
  a structural design. Mortar, plaster and concrete carry no waste
  allowance. The values marked VERIFY in
  [docs/MATERIAL_FACTORS.md](docs/MATERIAL_FACTORS.md) should be confirmed
  for each project.
- **Free-tier hosting** sleeps when idle. The first request after a quiet
  period takes about 30–60 seconds.

## Disclaimer

PH Takeoff produces **estimates**. All quantities and costs must be checked
by a licensed civil engineer against the approved plans and specifications
before they are used for bidding, purchasing or construction. The authors
accept no liability for decisions made from its output.

## License

MIT
