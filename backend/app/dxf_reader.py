"""Reads a DXF floor plan into flat polylines in metres (API_CONTRACT.md 3.1)."""
import io
from dataclasses import dataclass

from ezdxf import path, recover
from ezdxf.document import Drawing as DxfDocument
from ezdxf.lldxf.tagger import binary_tags_loader

UNIT_SCALE = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048}
INSUNITS = {1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}  # DXF $INSUNITS codes we accept
SUPPORTED = {"LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"}
MAX_DEVIATION_M = 0.01  # curves are flattened to within 1 cm of the true shape
MAX_EXTENT_M = 10_000.0  # larger than any building site; guards the flattening above
BINARY_SENTINEL = b"AutoCAD Binary DXF\r\n\x1a\x00"


@dataclass
class Polyline:
    layer: str
    points: list[tuple[float, float]]  # metres
    closed: bool = False


@dataclass
class Drawing:
    units: str  # resolved unit, a key of UNIT_SCALE
    units_source: str  # "header" | "guessed" | "user"
    polylines: list[Polyline]


def read_dxf(data: bytes, units: str = "auto") -> Drawing:
    if units != "auto" and units not in UNIT_SCALE:
        raise ValueError(f"Unknown units '{units}'. Use one of: auto, {', '.join(UNIT_SCALE)}.")
    doc = _load(data)

    # Every supported entity becomes one or more ezdxf Paths (still in drawing units).
    paths = [
        (layer, sub)
        for layer, entity in _primitives(doc.modelspace(), parent_layer=None)
        for sub in path.make_path(entity).sub_paths()
        if len(sub)  # skip empty paths, e.g. a POLYLINE without vertices
    ]
    if not paths:
        raise ValueError(
            "No lines, polylines, arcs or circles were found in the drawing's model space."
        )

    header_units = INSUNITS.get(doc.header.get("$INSUNITS", 0))
    if units != "auto":
        source = "user"
    elif header_units:
        units, source = header_units, "header"
    else:
        units, source = _guess_units(paths), "guessed"

    scale = UNIT_SCALE[units]
    # Refuse absurd extents before flattening: one arc with a huge radius
    # would otherwise be split into billions of points and exhaust memory.
    size = path.bbox(p for _, p in paths).size
    if max(size.x, size.y) * scale > MAX_EXTENT_M:
        raise ValueError(
            f"The drawing is over {MAX_EXTENT_M / 1000:.0f} km across, which is not a floor plan. "
            "Check the drawing units or remove stray far-away objects."
        )
    polylines = []
    for layer, p in paths:
        # The flattening tolerance is in drawing units, so convert the 1 cm limit.
        points = [(v.x * scale, v.y * scale) for v in p.flattening(MAX_DEVIATION_M / scale)]
        closed = len(points) > 2 and p.is_closed
        if closed:
            points.pop()  # the closing segment is implied by `closed`
        if len(points) >= 2:
            polylines.append(Polyline(layer, points, closed))
    return Drawing(units, source, polylines)


def _load(data: bytes) -> DxfDocument:
    try:
        if data.startswith(BINARY_SENTINEL):  # ezdxf.recover only parses ASCII DXF
            doc = DxfDocument.load(binary_tags_loader(data))
            doc.audit()
            return doc
        # recover detects the text encoding and repairs common structural flaws.
        doc, _auditor = recover.read(io.BytesIO(data))
        return doc
    except Exception as e:  # ezdxf raises many different types on garbage input
        raise ValueError(
            "This file could not be read as a DXF drawing. "
            "Export it from your CAD program as DXF (DWG files are not supported)."
        ) from e


def _primitives(entities, parent_layer):
    """Yield (layer, entity) for supported entities, exploding block references
    recursively. As in AutoCAD, block contents on layer "0" take the INSERT's layer."""
    for e in entities:
        layer = e.dxf.layer
        if parent_layer and layer == "0":
            layer = parent_layer
        kind = e.dxftype()
        if kind == "INSERT":
            # A MINSERT is a grid of copies; virtual_entities() alone gives only the first.
            for copy in e.multi_insert() if e.mcount > 1 else [e]:
                yield from _primitives(copy.virtual_entities(), layer)
        elif kind == "MLINE":  # AutoCAD's multiline, a common way to draw double-line walls
            yield from _primitives(e.virtual_entities(), layer)
        elif kind in SUPPORTED and not (kind == "POLYLINE" and (e.is_polygon_mesh or e.is_poly_face_mesh)):
            yield layer, e


def _guess_units(paths) -> str:
    """No usable $INSUNITS: guess from the size. A house is ~10 m across,
    i.e. ~10,000 in mm or ~1,000 in cm (thresholds from the contract)."""
    size = path.bbox(p for _, p in paths).size
    extent = max(size.x, size.y)
    return "mm" if extent > 2000 else "cm" if extent > 200 else "m"
