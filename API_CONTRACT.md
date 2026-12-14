# API Contract

The single source of truth for how the frontend and backend talk, and for the
backend's internal Python interfaces that the tests import. **Do not change a
name, field or formula here without the lead's say-so.**

- All lengths are **metres**, areas **m²**, volumes **m³**, money **PHP**.
- All JSON keys are `snake_case`.
- The API is **stateless**: the browser keeps the uploaded `File` and sends it
  again with every `estimate` / `export` call. Nothing is stored server-side
  (fits Render's free tier, which sleeps and restarts).
- Errors: any non-2xx response has the FastAPI shape `{"detail": "<message>"}`
  (validation errors: `detail` is FastAPI's list). The frontend shows
  `detail` to the user.
- Base path: every route lives under `/api`.

---

## 1. Endpoints

### `GET /api/health`
`200 {"status": "ok"}`

### `GET /api/defaults`
Everything the UI needs before a file is uploaded.

```json
{
  "settings": { ...Settings with its default values (section 2)... },
  "items": [
    {"code": "CHB4", "description": "4\" CHB (10 x 20 x 40 cm)", "unit": "pcs", "unit_price": 16.0}
  ],
  "chb_sizes": [
    {"code": "4in", "label": "4\" CHB (10 x 20 x 40 cm)", "thickness_m": 0.10},
    {"code": "6in", "label": "6\" CHB (15 x 20 x 40 cm)", "thickness_m": 0.15}
  ]
}
```
`items` come from `[items.*]` in `backend/app/factors.toml`, in file order.
`chb_sizes` come from `[chb.sizes.*]`.

### `GET /api/samples`
`200 {"samples": ["bungalow-2br.dxf", "simple-room.dxf", ...]}` (sorted
filenames of `*.dxf` in the repo's `/samples` folder; `[]` if the folder is
missing, e.g. on a deploy that doesn't ship it).

### `GET /api/samples/{name}`
Returns the DXF file (`application/dxf`). `404` if not found. The name must be
a plain filename from the list above (reject anything with `/`, `\` or `..`).

### `POST /api/parse`
`multipart/form-data`:

| field   | type   | required | notes |
|---------|--------|----------|-------|
| `file`  | file   | yes      | `.dxf`, max 20 MB (`413` if larger) |
| `units` | string | no       | `auto` (default) \| `mm` \| `cm` \| `m` \| `in` \| `ft` |

`200`:
```json
{
  "filename": "bungalow-2br.dxf",
  "units": "mm",
  "units_source": "header",
  "bounds": {"min_x": 0.0, "min_y": 0.0, "max_x": 10.15, "max_y": 8.15},
  "layers": [
    {"name": "A-WALL-EXT", "entity_count": 12, "total_length_m": 73.2}
  ],
  "geometry": [
    {"layer": "A-WALL-EXT", "points": [[0.0, 0.0], [10.15, 0.0]], "closed": false}
  ]
}
```
- `units_source`: `"header"` (from `$INSUNITS`), `"guessed"` (header missing or
  unitless; see 3.1) or `"user"` (the `units` field was not `auto`).
- `layers`: only layers that have geometry, sorted by name.
  `entity_count` = number of polylines on that layer after flattening (3.1);
  `total_length_m` = sum of their lengths, rounded to 3 decimals.
- `geometry`: every flattened polyline, coordinates in metres rounded to 3
  decimals. Y is up (DXF convention), so the frontend flips it when drawing.
- `400` with a readable `detail` if the file is not a readable DXF or has no
  supported geometry.

### `POST /api/estimate`
`multipart/form-data`:

| field      | type   | required | notes |
|------------|--------|----------|-------|
| `file`     | file   | yes      | the same DXF |
| `settings` | string | yes      | JSON-encoded `Settings` (section 2) |

`200`:
```json
{
  "units": "mm",
  "walls": [
    {
      "layer": "A-WALL-EXT", "chb_size": "6in",
      "drawn_length_m": 34.1, "gross_length_m": 36.0, "height_m": 3.0,
      "gross_area_m2": 108.0, "openings_area_m2": 5.67, "net_area_m2": 102.33
    }
  ],
  "openings": [
    {
      "layer": "A-DOOR", "kind": "door", "width_m": 0.9, "height_m": 2.1,
      "area_m2": 1.89, "wall_layer": "A-WALL-EXT", "center": [2.0, 0.07],
      "span": [[1.55, 0.075], [2.45, 0.075]], "thickness_m": 0.15
    }
  ],
  "bom": [
    {
      "section": "Masonry (CHB laying)", "code": "CHB6",
      "description": "6\" CHB (15 x 20 x 40 cm)", "unit": "pcs",
      "quantity": 1344, "unit_price": 22.0, "amount": 29568.0
    }
  ],
  "materials": [
    {"code": "CEMENT", "description": "Portland cement, 40 kg bag", "unit": "bags",
     "quantity": 120, "unit_price": 265.0, "amount": 31800.0}
  ],
  "totals": {"net_wall_area_m2": 102.33, "grand_total": 123456.78},
  "warnings": ["No opening layers selected: openings were not subtracted."]
}
```
- `walls`: one entry per selected wall layer, in the order given in settings.
  Numbers rounded to 3 decimals for output (calculations use full precision).
- `openings`: one entry per detected opening (3.2). `wall_layer` is `null` if
  no wall layer is selected.
- `span`: the opening's gap as a segment `[[x0, y0], [x1, y1]]` on its wall's
  centreline (m); `thickness_m`: the wall's thickness there (drawn face
  distance, or the CHB thickness if only one line is drawn). Both `null` when
  `wall_layer` is.
- `bom`: lines grouped by section, in the section order of 3.4. Lines with
  quantity 0 are omitted.
- `materials`: `bom` aggregated by `code`, in order of first appearance;
  `quantity` = sum of the line quantities, `amount` = sum of line amounts.
  This is the table whose unit prices the user edits.
- `totals.grand_total` = sum of all `bom` amounts, rounded to 2 decimals.
- `400` if `settings` is not valid JSON or fails validation (`422` is also
  acceptable for pydantic validation errors), or if the DXF is unreadable.

### `POST /api/export`
Same request as `/api/estimate`. Response: the Excel workbook,
`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, with
`Content-Disposition: attachment; filename="<dxf name without .dxf>-estimate.xlsx"`.
Layout in 3.5.

### CORS
Allowed origins come from env `ALLOWED_ORIGINS` (comma-separated). Unset or
empty means `*`. `Content-Disposition` must be in `expose_headers`.

---

## 2. `Settings` (request body, pydantic v2, `backend/app/models.py`)

```python
from typing import Literal
from pydantic import BaseModel, Field

ChbSize = Literal["4in", "6in"]
Units = Literal["auto", "mm", "cm", "m", "in", "ft"]

class WallLayer(BaseModel):
    layer: str
    chb_size: ChbSize = "4in"

class OpeningLayer(BaseModel):
    layer: str
    kind: Literal["door", "window"]

class Region(BaseModel):            # metres, same space as /api/parse geometry
    min_x: float
    min_y: float
    max_x: float                     # must be > min_x
    max_y: float                     # must be > min_y

class Settings(BaseModel):
    project_name: str = Field("Untitled project", max_length=200)
    units: Units = "auto"
    wall_mode: Literal["double_line", "centerline"] = "double_line"
    wall_height_m: float = Field(3.0, gt=0, le=20)
    wall_layers: list[WallLayer] = []
    opening_layers: list[OpeningLayer] = []
    openings_break_walls: bool = True
    door_height_m: float = Field(2.1, gt=0, le=10)
    window_height_m: float = Field(1.2, gt=0, le=10)
    plaster_faces: int = Field(2, ge=0, le=2)
    include_footing: bool = True
    prices: dict[str, float] = {}   # code -> PHP per unit; missing codes use factors.toml
    region: Region | None = None    # only count geometry inside this area; None = whole drawing
```
- Negative prices are rejected (`400`/`422`).
- Unknown price codes are ignored.
- Wall thickness is set by `chb_size` (4in = 100 mm, 6in = 150 mm).
- `region`: a polyline (on any layer) is counted when its bounding-box centre is inside the region, edges included; an empty or inverted region is `400`. If no selected wall layer has lines inside it, a warning says so.

---

## 3. Backend internals (tests import these exact names)

Run tests from `backend/`: `.venv/Scripts/python -m pytest` (Windows) or
`.venv/bin/python -m pytest`. Tests import `from app.<module> import ...`.

### 3.1 `app/dxf_reader.py`
```python
from dataclasses import dataclass

UNIT_SCALE = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048}

@dataclass
class Polyline:
    layer: str
    points: list[tuple[float, float]]   # metres
    closed: bool = False

@dataclass
class Drawing:
    units: str          # resolved unit, a key of UNIT_SCALE
    units_source: str   # "header" | "guessed" | "user"
    polylines: list[Polyline]

def read_dxf(data: bytes, units: str = "auto") -> Drawing: ...
    # Raises ValueError("...readable message...") if unreadable or no geometry.
```
- Reads modelspace. Supported: `LINE`, `LWPOLYLINE`, `POLYLINE` (2D), `ARC`,
  `CIRCLE`, `ELLIPSE`, `SPLINE`, and `INSERT` (block references, recursively
  decomposed; a sub-entity on layer `"0"` takes the INSERT's layer). Curves are
  flattened to points (≤ 1 cm deviation). Text, hatches, dimensions, points
  and everything else are ignored.
- Units: `$INSUNITS` 1=in, 2=ft, 4=mm, 5=cm, 6=m → `units_source="header"`.
  Otherwise guess from the largest drawing extent in drawing units:
  `> 2000` → mm, `> 200` → cm, else m → `units_source="guessed"`.
  A non-`auto` `units` argument wins → `units_source="user"`.

### 3.2 `app/takeoff.py`
```python
@dataclass
class Opening:
    layer: str
    kind: str                 # "door" | "window"
    width_m: float
    height_m: float
    center: tuple[float, float]
    wall_layer: str | None
    span: tuple[tuple[float, float], tuple[float, float]] | None = None
    thickness: float | None = None
    @property
    def area_m2(self) -> float: return self.width_m * self.height_m

@dataclass
class WallResult:
    layer: str
    chb_size: str
    drawn_length_m: float
    gross_length_m: float
    height_m: float
    gross_area_m2: float
    openings_area_m2: float
    net_area_m2: float

@dataclass
class Takeoff:
    walls: list[WallResult]
    openings: list[Opening]
    warnings: list[str]

def polyline_length(p: Polyline) -> float: ...
def cluster_openings(polylines: list[Polyline], tol_m: float) -> list[tuple[float, tuple[float, float]]]: ...
def compute_takeoff(polylines: list[Polyline], settings: Settings, factors: dict) -> Takeoff: ...
```
Formulas (normative):
- `polyline_length` = sum of segment lengths; a `closed` polyline adds the
  segment from the last point back to the first.
- **Drawn length** of a wall layer = sum of `polyline_length` of its polylines;
  divided by 2 when `wall_mode == "double_line"` (two faces per wall, so half
  the total is the centreline length). In double-line mode, end caps are left
  out first: a segment no longer than the layer's CHB thickness + 0.05 m that
  is square to its neighbouring segments (|cos| < 0.5) or has none, i.e. the
  short lines across the wall at jambs and wall ends.
- **Opening detection** (`cluster_openings`, applied per opening layer):
  polylines whose axis-aligned bounding boxes are within `tol_m` of each other
  (gap ≤ tol, transitively) form one opening. Opening width = the larger side
  of the cluster's bounding box; centre = the bbox centre. `tol_m` comes from
  `factors["openings"]["cluster_tolerance_m"]`.
- **Opening height** = `door_height_m` or `window_height_m` by kind, capped at
  `wall_height_m`. Area = width × height.
- **Assignment**: each opening belongs to the selected wall layer with the
  segment nearest its centre (point-to-segment distance). No wall layers
  selected → `wall_layer = None`, nothing is subtracted, and a warning is added.
- **Gross length** = drawn length + (sum of widths of the openings assigned to
  that layer, if `openings_break_walls`). Rationale: architects stop wall lines
  at doors/windows, so the gap must be added back before the opening area is
  subtracted (otherwise the wall above a door is lost).
- Gross area = gross length × `wall_height_m`.
- Openings area = sum of assigned openings' areas.
- Net area = `max(gross − openings, 0)`.
- A selected layer that doesn't exist in the drawing → a wall with zeros and a
  warning (not an error).

### 3.3 `app/factors.py`
```python
def load_factors(path: str | Path | None = None) -> dict: ...  # tomllib; default backend/app/factors.toml
```

### 3.4 `app/bom.py`
```python
@dataclass
class BomLine:
    section: str
    code: str
    description: str
    unit: str
    quantity: float
    unit_price: float
    amount: float

def compute_bom(takeoff: Takeoff, settings: Settings, factors: dict) -> list[BomLine]: ...
def summarize(lines: list[BomLine]) -> list[BomLine]: ...   # the "materials" table; section = ""
```
Notation: `A_s` = sum of net areas of walls with CHB size `s`; `A` = total net
area; `L` = sum of gross lengths; `f` = factors; `price(code)` =
`settings.prices.get(code, f["items"][code]["price"])`.

Rounding: `pcs` and `bags` → `ceil` to a whole number; `m3` → `ceil` to 2
decimals. Use a `1e-9` epsilon so `12.000000001` doesn't become 13.
`amount = round(quantity * unit_price, 2)`. Rounding happens per line.

Sections, in this order, and their lines in this order:

1. **`Masonry (CHB laying)`**
   - `CHB4` = ceil(`A_4in` × `f.chb.pieces_per_m2` × (1 + `f.chb.waste`))
   - `CHB6` = same with `A_6in`
   - mortar volume `V = Σ_s A_s × f.chb.sizes[s].mortar_m3_per_m2`;
     mix `m = f.mortar.classes[f.chb.laying_mortar_class]`
   - `CEMENT` = ceil(V × m.cement_bags_per_m3); `SAND` = ceil2(V × m.sand_m3_per_m3)
2. **`Reinforcement`**
   - `REBAR10` = ceil(A × (`vertical_m_per_m2` + `horizontal_m_per_m2`) × (1 + `f.rebar.waste`) / `bar_length_m`)
3. **`Plastering`** (skipped if `plaster_faces == 0`)
   - `V = A × plaster_faces × f.plaster.thickness_m`; mix = `f.mortar.classes[f.plaster.mortar_class]`
   - `CEMENT` = ceil(V × cement); `SAND` = ceil2(V × sand)
4. **`Wall footing`** (skipped if `include_footing` is false)
   - `V = L × f.footing.width_m × f.footing.thickness_m`; mix = `f.concrete.classes[f.footing.concrete_class]`
   - `CEMENT` = ceil(V × cement); `SAND` = ceil2(V × sand); `GRAVEL` = ceil2(V × gravel)

Description and unit of every line come from `f.items[code]`.

### 3.5 `app/excel.py`
```python
def build_workbook(takeoff: Takeoff, lines: list[BomLine], materials: list[BomLine],
                   settings: Settings, factors: dict, source_filename: str) -> bytes: ...
```
Sheets, in order:
1. **`Estimate`**: title "BILL OF MATERIALS AND COST ESTIMATE", then Project
   (`settings.project_name`), Source drawing, Date (today), Wall height. Table
   columns `Item | Description | Qty | Unit | Unit Cost (PHP) | Amount (PHP)`.
   Each section is a bold header row numbered I, II, III…; its lines are
   numbered 1, 2, 3…; `Amount` is an Excel formula `=C{r}*E{r}`; each section
   ends with a `Subtotal` row `=SUM(...)`; the sheet ends with `GRAND TOTAL`
   summing the subtotals. Peso format `"₱"#,##0.00`, borders, frozen header,
   sensible column widths, landscape, fit to one page wide. Footer note:
   quantities are estimates and must be checked by a licensed engineer.
2. **`Materials Summary`**: the `materials` table (Qty, Unit, Unit Cost, Amount
   formula, Total).
3. **`Takeoff`**: walls table (Layer, CHB, Drawn length, Gross length, Height,
   Gross area, Openings area, Net area, with totals) and openings table
   (Layer, Kind, Width, Height, Area, Wall layer).
4. **`Factors`**: every factor used (key, value) plus the settings, so the
   estimate can be audited.

---

## 4. Frontend ↔ backend wiring

- Backend base URL: `import.meta.env.VITE_API_URL` (e.g.
  `https://ph-takeoff-api.onrender.com`), default `""` so calls go to
  `/api/...` on the same origin. In dev, Vite proxies `/api` →
  `http://localhost:8000`.
- `settings` is sent with `FormData.append("settings", JSON.stringify(settings))`.
- The frontend may recompute `amount = quantity × unit_price` locally for
  instant feedback while the user types prices; the backend is the source of
  truth on the next estimate/export.
