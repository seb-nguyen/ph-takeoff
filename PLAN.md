# PH Takeoff: Plan

Upload a DXF floor plan, pick which layers are walls/doors/windows, and get a
bill of materials and PHP cost estimate for CHB walls in seconds, exported to
a contractor-style Excel file.

## Steps

- [x] 1. Repo setup: own git repo in `ph-takeoff/`, commit identity = the `seb-nguyen` GitHub account
- [x] 2. `PLAN.md`, `API_CONTRACT.md`, `backend/app/factors.toml`, pinned requirements, `render.yaml`
- [x] 3. Backend agent (`/backend` except `/backend/tests`)
- [x] 4. Frontend agent (`/frontend`)
- [x] 5. Data & tests agent (`/samples`, `/backend/tests`)
- [x] 6. Docs agent (`/docs`, `README.md`)
- [x] 7. Integration: all tests green, both servers up, sample DXF → estimate → Excel end to end
- [x] 8. Fresh reviewer agent checks math and code; fix findings
- [x] 9. Screenshot for the README
- [x] 10. Public GitHub repo created with `gh`, everything pushed
- [x] 11. `SUMMARY.md` (+ `TODO.md` for the deploy sign-ups)

## Folder ownership (no two agents edit the same file)

| Owner | Paths |
|-------|-------|
| Lead | `PLAN.md`, `API_CONTRACT.md`, `SUMMARY.md`, `TODO.md`, `render.yaml`, `.gitignore`, `backend/app/factors.toml`, `backend/requirements*.txt`, all git commits |
| Backend agent | `backend/app/**` (except `factors.toml`) |
| Frontend agent | `frontend/**` |
| Data & tests agent | `samples/**`, `backend/tests/**` |
| Docs agent | `README.md`, `docs/**` |

Agents don't commit; the lead commits each area in small commits so parallel
agents never fight over the git index.

## Decisions made without the user (AFK)

1. **Separate repo.** `ph-takeoff/` is its own git repo (published as a public
   GitHub repo) nested inside the private `engineering-stuff` repo folder.
2. **Commit author** is set per-repo to `seb-nguyen <331527976+seb-nguyen@users.noreply.github.com>`,
   GitHub's no-reply address for the logged-in account, so every commit is
   attributed to that account. No co-author lines.
3. **Stateless API.** The browser re-sends the DXF with each estimate/export.
   No server storage, so Render's free tier sleeping/restarting can't lose
   anything. Fine for typical floor plans (< a few MB).
4. **One role per layer.** The layer picker gives each layer one role:
   ignore / wall 4" CHB / wall 6" CHB / door / window. Picking the CHB size
   *is* setting the wall thickness (100 mm / 150 mm). Nothing is hardcoded;
   the UI only pre-selects roles by guessing from layer names (e.g. "WALL"),
   which the user can change.
5. **Double-line walls by default.** Architects draw both faces of a wall, so
   wall length = total line length / 2. A "centerline" mode is available.
6. **Openings.** Entities on an opening layer that touch (within 0.20 m) are
   one opening; width = longer side of its bounding box (works for door
   blocks with swing arcs and multi-line windows). Heights come from settings
   (door 2.10 m, window 1.20 m) because a plan view has no heights. Each
   opening is subtracted from the nearest wall layer. Since wall lines
   usually stop at openings, the opening width is added back to the wall
   length first (toggle: "wall lines stop at openings").
7. **Gravel** comes from a continuous wall footing (0.60 × 0.20 m, Class A
   concrete) under every selected wall. CHB cells are filled with mortar per
   Fajardo, so the walls themselves use no gravel. The footing can be turned off.
8. **Factors** come from Fajardo's *Simplified Construction Estimate* (40 kg
   bags), derived as "volume × mix proportion" so each number is traceable.
   No waste added to mortar/concrete (only CHB 5% and rebar 5%); flagged VERIFY.
9. **Rounding** per BOM line: pcs/bags rounded up to whole, m³ up to 0.01.
10. **Units** from `$INSUNITS`; if missing, guessed from the drawing size; the
    user can override.
11. **Materials only.** Labor, formwork, tie wire, footing rebar, slabs,
    columns, beams, finishes are out of scope for the MVP (listed in the
    README's limitations).
12. **Frontend:** plain React (JavaScript, not TypeScript, to keep it small) + CSS, SVG preview, no UI or state libraries.
    No frontend test runner; the math lives in the backend and is tested there.
13. **Samples** are served by the backend (`/api/samples`) so the "Try a
    sample" button works in production too.
14. **Double-line end caps.** Short lines across the wall (≤ CHB thickness +
    5 cm, square to their neighbours) are jambs/wall ends, not wall length,
    so they're left out. Found during integration; would otherwise add one
    wall thickness per opening.

## Integration log

- 122 backend tests pass.
- Both servers up (uvicorn :8000, Vite :5173). `bungalow-2br.dxf` through the
  Vite proxy: parse → estimate → export. Grand total ₱155,585.00 matches the
  hand-checked value in `samples/README.md`; the xlsx opens with all 4 sheets
  and live formulas.
- Frontend layer-name guess fixed: "dr"/"win" matched inside words like DRAWING.
- Fresh reviewer found 10 issues; fixed 9 with regression tests (135 tests
  now): end caps found across the whole layer (exploded drawings, float
  noise at the plaster limit), openings assigned by their bounding box (a
  door next to a partition went to the partition), MLINE/MINSERT read,
  absurd extents refused before flattening (memory), repeated layer roles
  and absurd prices rejected, oversized uploads refused from
  Content-Length, user text can't become an Excel formula, PH-time date,
  frontend stale results / failed re-parse / Object.groupBy. Not fixed: two
  doors sharing a room corner merge into one opening (rare; documented in
  the README limitations).
