"""HTTP API (API_CONTRACT.md section 1): DXF -> takeoff -> bill of materials -> Excel.

Stateless: the browser re-sends the DXF with every request, so nothing is stored.
"""
import os
import re
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ValidationError

from .bom import BomLine, compute_bom, cost_summary, summarize
from .dxf_reader import Drawing, read_dxf
from .excel import build_workbook
from .factors import current_specs, load_factors, with_overrides
from .models import Settings, Units
from .takeoff import Takeoff, compute_takeoff, polyline_length

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FACTORS = load_factors()  # read once: edit factors.toml, then restart the server

app = FastAPI(title="PH Takeoff API")


@app.middleware("http")
async def reject_large_uploads(request: Request, call_next):
    """Refuse oversized bodies up front: Starlette would otherwise spool the
    whole multipart upload to disk before the endpoint's own 20 MB check runs."""
    # shortcut: trusts Content-Length (browsers always send it); a chunked body is still capped in _read_drawing.
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_UPLOAD_BYTES + 64 * 1024:  # + room for multipart headers
        return JSONResponse({"detail": "The file is larger than 20 MB."}, status_code=413)
    return await call_next(request)


# Added after the size check so CORS is the outer layer and its headers reach even a 413.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()] or ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],  # lets the browser read the export filename
)

# Endpoints are plain `def` on purpose: FastAPI runs them in a thread pool, so
# CPU-heavy DXF parsing doesn't block the event loop.


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/defaults")
def defaults():
    return {
        "settings": Settings().model_dump(),
        "items": [
            {"code": code, "description": i["description"], "unit": i["unit"], "unit_price": i["price"]}
            for code, i in FACTORS["items"].items()
        ],
        "chb_sizes": [
            {"code": code, "label": s["label"], "thickness_m": s["thickness_m"]}
            for code, s in FACTORS["chb"]["sizes"].items()
        ],
        # The project specs and markups as factors.toml sets them, and the choices for each.
        "specs": current_specs(FACTORS),
        "markups": FACTORS["markups"],
        "spec_options": {
            "mortar_classes": [{"code": c, "mix": m["mix"]} for c, m in FACTORS["mortar"]["classes"].items()],
            "concrete_classes": [{"code": c, "mix": m["mix"]} for c, m in FACTORS["concrete"]["classes"].items()],
            "rebar_vertical_spacings": list(FACTORS["rebar"]["vertical_options"]),
            "rebar_horizontal_every": list(FACTORS["rebar"]["horizontal_options"]),
            "column_bar_sizes": sorted(int(code[5:]) for code in FACTORS["items"] if re.fullmatch(r"REBAR\d+", code)),
        },
    }


@app.get("/api/samples")
def samples():
    return {"samples": _sample_names()}


@app.get("/api/samples/{name}")
def sample(name: str):
    # Only names from the listing are served, which also rules out path traversal.
    if any(bad in name for bad in ("/", "\\", "..")) or name not in _sample_names():
        raise HTTPException(404, f"Sample '{name}' not found.")
    return FileResponse(_samples_dir() / name, media_type="application/dxf", filename=name)


@app.post("/api/parse")
def parse(file: UploadFile, units: Units = Form("auto")):
    drawing = _read_drawing(file, units)
    layers: dict[str, list] = {}  # name -> [entity_count, total_length_m]
    for p in drawing.polylines:
        layer = layers.setdefault(p.layer, [0, 0.0])
        layer[0] += 1
        layer[1] += polyline_length(p)
    xs = [x for p in drawing.polylines for x, _ in p.points]
    ys = [y for p in drawing.polylines for _, y in p.points]
    return {
        "filename": file.filename,
        "units": drawing.units,
        "units_source": drawing.units_source,
        "bounds": {"min_x": round(min(xs), 3), "min_y": round(min(ys), 3),
                   "max_x": round(max(xs), 3), "max_y": round(max(ys), 3)},
        "layers": [
            {"name": name, "entity_count": count, "total_length_m": round(length, 3)}
            for name, (count, length) in sorted(layers.items())
        ],
        "geometry": [
            {"layer": p.layer, "points": [[round(x, 3), round(y, 3)] for x, y in p.points], "closed": p.closed}
            for p in drawing.polylines
        ],
    }


@app.post("/api/estimate")
def estimate(file: UploadFile, settings: str = Form(...)):
    _, drawing, takeoff, lines, factors = _run(file, settings)
    net_area = sum(w.net_area_m2 for w in takeoff.walls)
    return {
        "units": drawing.units,
        "walls": [{k: _round3(v) for k, v in asdict(w).items()} for w in takeoff.walls],
        "openings": [
            {"layer": o.layer, "kind": o.kind, "width_m": _round3(o.width_m), "height_m": _round3(o.height_m),
             "area_m2": _round3(o.area_m2), "wall_layer": o.wall_layer, "center": [_round3(c) for c in o.center],
             "span": [[_round3(c) for c in p] for p in o.span] if o.span else None,
             "thickness_m": _round3(o.thickness), "mark": o.mark}
            for o in takeoff.openings
        ],
        "opening_types": [{k: _round3(v) for k, v in asdict(t).items()} for t in takeoff.opening_types],
        "detected_wall_modes": takeoff.detected_wall_modes,
        "columns": [{**{k: _round3(v) for k, v in asdict(c).items()}, "center": [_round3(v) for v in c.center],
                     "volume_m3": _round3(c.volume_m3)} for c in takeoff.columns],
        "column_types": [{k: _round3(v) for k, v in asdict(t).items()} for t in takeoff.column_types],
        "bom": [asdict(line) for line in lines],
        "materials": [{k: v for k, v in asdict(m).items() if k != "section"} for m in summarize(lines)],
        "totals": {
            "net_wall_area_m2": _round3(net_area),
            "grand_total": round(sum(line.amount for line in lines), 2),
        },
        "cost_summary": cost_summary(sum(line.amount for line in lines), factors["markups"], net_area),
        "warnings": takeoff.warnings,
    }


@app.post("/api/export")
def export(file: UploadFile, settings: str = Form(...)):
    s, _, takeoff, lines, factors = _run(file, settings)
    filename = file.filename or "drawing.dxf"
    xlsx = build_workbook(takeoff, lines, summarize(lines), s, factors, filename)
    # Keep the header ASCII-safe (Starlette encodes headers as latin-1).
    stem = re.sub(r"[^\w .-]", "_", Path(filename).stem, flags=re.ASCII) or "drawing"
    return Response(xlsx, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{stem}-estimate.xlsx"'})


def _run(file: UploadFile, raw_settings: str) -> tuple[Settings, Drawing, Takeoff, list[BomLine], dict]:
    """Shared by estimate and export: validate settings, read the DXF, compute.
    Also returns the factors used: factors.toml with the request's specs and markups."""
    settings = _parse_settings(raw_settings)
    try:
        factors = with_overrides(FACTORS, settings)
    except ValueError as e:
        raise HTTPException(400, f"Invalid settings: {e}") from e
    drawing = _read_drawing(file, settings.units)
    takeoff = compute_takeoff(drawing.polylines, settings, factors)
    return settings, drawing, takeoff, compute_bom(takeoff, settings, factors), factors


def _parse_settings(raw: str) -> Settings:
    try:
        return Settings.model_validate_json(raw)
    except ValidationError as e:  # also raised for invalid JSON
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'settings'}: {err['msg']}" for err in e.errors())
        raise HTTPException(400, f"Invalid settings: {problems}") from e


def _read_drawing(file: UploadFile, units: str) -> Drawing:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)  # one byte past the limit is enough to know
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 20 MB.")
    try:
        return read_dxf(data, units)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # untrusted file: any ezdxf failure is the file's fault, not a server error
        raise HTTPException(400, "This DXF file could not be processed. Try re-exporting it from your CAD program.") from e


def _samples_dir() -> Path:
    # Looked up per request so SAMPLES_DIR can be set after import (e.g. in tests).
    return Path(os.getenv("SAMPLES_DIR") or Path(__file__).resolve().parents[2] / "samples")


def _sample_names() -> list[str]:
    folder = _samples_dir()
    return sorted(p.name for p in folder.glob("*.dxf") if p.is_file()) if folder.is_dir() else []


def _round3(value):
    return round(value, 3) if isinstance(value, float) else value
