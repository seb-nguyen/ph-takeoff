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
    README's limitations). Later rounds added labor as a markup and RC
    columns (decisions 16 and 21).
12. **Frontend:** plain React (JavaScript, not TypeScript, to keep it small) + CSS, SVG preview, no UI or state libraries.
    No frontend test runner; the math lives in the backend and is tested there.
13. **Samples** are served by the backend (`/api/samples`) so the "Try a
    sample" button works in production too.
14. **Double-line end caps.** Short lines across the wall (≤ CHB thickness +
    5 cm, square to their neighbours) are jambs/wall ends, not wall length,
    so they're left out. Found during integration; would otherwise add one
    wall thickness per opening.
15. **Specs and markups in the app** override `factors.toml` per request
    (`factors.with_overrides`); the file stays the source of defaults. Class
    codes, rebar spacings and bar sizes are checked against the file (`400`).
    Rebar spacing picks a row of Fajardo Table 2-4 rather than a free number.
16. **Markup defaults:** labor 40% of materials, contingency 5%, overhead and
    profit 10%, VAT 12%, all `[Practice]`/`VERIFY` in `[markups]`. Labor as a
    percentage is a stand-in until a per-m² labor rate is added.
17. **Opening types** group openings of one kind within 3 cm in width (and the
    same height); heights are set per type because a plan has none.
18. **Project files** are JSON (`*.takeoff.json`, version 1) holding the DXF
    as a data URL plus every choice; nothing goes to the server.
19. **Diagonal walls:** an opening's width is measured along its wall only
    when the wall is more than 2° off the axes. In horizontal/vertical walls
    the bounding box stays: a real drawing's closet bifold doors touch only
    the wall line across their end, which would misread their direction.
20. **Wall style is detected per layer** and only warned about, never
    switched silently; each wall layer can override the drawing's style.
21. **RC columns** are costed by cutting list (whole pieces per 6 m bar,
    offcuts unused), so they carry no waste factor; ties are evenly spaced;
    columns don't reduce wall area. Formwork and column footings are out of
    scope.
22. **No push.** The second (autonomous) round's commits stay local until the
    user approves a push, since pushing `main` redeploys.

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
- Second round (autonomous, 2026-12-14), local commits: project specs and
  markups → project cost; door and window schedule with per-type heights;
  per-layer wall height, footing and drawing style; zoom/pan/measure with
  snapping; project files and remembered roles; printed report and cost
  split bar; diagonal-wall opening widths; wall-style detection with a
  one-click fix; RC columns. 214 backend tests pass; oxlint clean; build
  passes. Checked in Edge via Playwright: bungalow ₱155,585.00 unchanged with
  columns ignored, ₱192,178.00 with them (hand-checked in samples/README.md);
  the real test drawings in `test-plans/` give the same widths as before.
