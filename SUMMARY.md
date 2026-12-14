# Summary

**Repo:** https://github.com/seb-nguyen/ph-takeoff (public, MIT)

## What was built

PH Takeoff turns a DXF floor plan into a CHB wall bill of materials and a
peso cost estimate in a few seconds.

- **Upload or try a sample** (3 included). The plan is drawn on screen with
  detected doors and windows circled.
- **Layer picker:** each layer gets one role (ignore / wall 4" / wall 6" /
  door / window). Roles are pre-guessed from English and Filipino layer names
  (WALL, PADER, PINTO, BINTANA…) but never hardcoded.
- **Takeoff:** wall lengths for double-line or centerline drawings (jamb and
  end-cap lines are recognized and skipped), openings clustered from their
  geometry and subtracted from the nearest wall, with the gap added back
  where wall lines stop at openings.
- **Bill of materials** in four sections: CHB laying (blocks, cement, sand),
  reinforcement (10 mm bars), plastering, and a wall footing (the gravel).
  Every factor lives in one commented file, `backend/app/factors.toml`, with
  its source.
- **Editable PHP price table**, remembered in the browser, with live totals.
- **Excel export** like a contractor's estimate: roman-numeral sections,
  live `Qty × Unit cost` formulas, subtotals, grand total, plus Materials
  Summary, Takeoff and Factors sheets so every number can be audited.

**Added in the second round** (autonomous, committed locally, not pushed yet):

- **Project specs** in the app: mortar and concrete classes, plaster
  thickness, rebar spacing (Fajardo Table 2-4 rows), bar length, waste,
  footing size, and column bars/ties. Changes are marked and remembered.
- **Project cost:** labor, contingency, overhead and profit, and VAT on top of
  materials, with a cost per m² and a split bar; editable rates in Excel too.
- **Door and window schedule** (D1, W1…) with a height per type, marks on
  the plan, hover to find them.
- **Per-layer walls:** own height, footing switch and drawing style; the app
  detects a layer drawn in the other style and offers a one-click fix.
- **RC columns:** found on a column layer (square, rectangular, turned or
  round), scheduled (C1, C2…), and costed by cutting list.
- **Plan tools:** wheel zoom, pan, and a measure tool that snaps to line ends.
- **3D view** shows columns; click anything for its numbers.
- **Project files** (`.takeoff.json`) and roles remembered across drawings.
- **Printed report** (or PDF) of the results.
- Openings in **diagonal walls** are measured along the wall.

**Stack:** FastAPI + ezdxf + openpyxl (backend), React + Vite (frontend),
stateless API, so it fits free tiers (Render + Vercel).

**Quality:** 214 backend tests (135 at the first release), all passing, with hand-checked expected
values (arithmetic in the comments) for every formula and for all 3 samples.
The tests were checked by planting 30 typical bugs; every one is caught.
A fresh reviewer agent audited the math and code; 9 of its 10 findings were
fixed with regression tests (see PLAN.md, "Integration log").

**How it was built:** lead + 4 parallel agents (backend, frontend, data &
tests, docs) against a written API contract (API_CONTRACT.md), then
integration and an independent review. Every decision taken without you is
listed in PLAN.md under "Decisions". 41 small commits, all authored by your
GitHub account, no co-author lines.

## Run it locally

```bash
# Backend (terminal 1)
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload   # http://localhost:8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev                     # http://localhost:5173

# Tests
cd backend && python -m pytest
```

Then open http://localhost:5173 and pick a sample. Tip: for
`cabin-meters.dxf`, set **Wall drawing style → Centerline** (that sample is
drawn with centerlines on purpose).

## What's left for you

See [TODO.md](TODO.md): sign in to Render and Vercel (about 15 minutes,
step by step in docs/DEPLOY.md), add the live link to the README, and have
an engineer check the factors below.

## Factors to double-check with an engineer

All are in `backend/app/factors.toml`, tagged `VERIFY`. Sources and a worked
example are in `docs/MATERIAL_FACTORS.md`. Values come from Fajardo's
*Simplified Construction Estimate* as best recalled, so confirm them against
the book: table numbers and values vary slightly between editions.

| Factor | Value | Why check |
|---|---|---|
| Mortar per m² of 4" CHB wall (laying + filling cells) | 0.0435 m³ | From Fajardo Table 2-2; drives cement and sand for masonry |
| Mortar per m² of 6" CHB wall | 0.0844 m³ | Same |
| Laying mortar class | B (1:3, 12 bags/m³) | Your spec may call for a different mix |
| Plaster thickness per face | 16 mm | 12–20 mm in practice |
| Plaster mortar class | B (1:3) | Some specs use Class A on exterior faces |
| Vertical bars | 2.13 m/m² (10 mm @ 0.60 m) | Spacing must come from the structural plans |
| Horizontal bars | 1.80 m/m² (every 3rd course) | Same |
| Rebar diameter / waste | 10 mm / 5% | Same |
| CHB waste | 5% | 3–10% is typical |
| Wall footing | 0.60 × 0.20 m, Class A, under every wall with its footing switch on | Real sizes come from the structural plans; interior partitions often get a smaller footing |
| Columns | Class A, 4-16 mm bars + 0.60 m splice, 10 mm ties @ 0.15 m | From the structural plans' column schedule |
| Markups | Labor 40%, contingency 5%, overhead and profit 10%, VAT 12% | Labor should come from a local rate per m²; VAT only for VAT-registered contractors |
| Unit prices | Rough 2025 Metro Manila prices | Placeholders: replace with supplier quotes |

Also note: no waste is added to cement, sand or gravel (Fajardo's values are
net), and tie wire, footing rebar, formwork, column footings, beams and slabs
are out of scope.

## Known limitations (also in the README)

Materials for CHB walls and RC columns only; labor is a percentage, not a
rate; opening heights are set per type because a plan has no heights; two
openings within 0.20 m of each other (e.g. two doors meeting at a room
corner) merge into one; columns don't reduce the wall area.
