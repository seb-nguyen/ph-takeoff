"""Build the sample DXF floor plans in this folder.

    python samples/generate_samples.py        # needs ezdxf (backend/requirements.txt)

Re-runnable: it overwrites the .dxf files next to this script. Every plan is
defined from a few named dimensions (millimetres) so the expected takeoff in
samples/README.md can be checked by hand.

The plans copy common architectural drafting habits on purpose:

* walls are two lines (both faces) that STOP at door and window openings
  (cabin-meters.dxf instead uses single centrelines, also with gaps);
* a door is a block INSERT: leaf line + 90-degree swing arc drawn on layer
  "0" inside the block, so they take the layer of the INSERT;
* a window is 3 parallel lines, or a rectangle plus a glass line, spanning
  the wall thickness;
* room names, furniture, grid lines and dimensions sit on their own layers,
  which the user must leave as "ignore" in the layer picker.
"""

import math
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

HERE = Path(__file__).resolve().parent

# No timestamps / random GUIDs in the files, so re-runs don't change them.
ezdxf.options.write_fixed_meta_data_for_testing = True


# -----------------------------------------------------------------------------
# Openings and cutting wall lines at them
# -----------------------------------------------------------------------------
@dataclass
class Opening:
    """A door or window gap in a straight wall, as a plan rectangle in mm.

    The rectangle runs jamb to jamb along the wall and face to face across
    it; every wall line running through it is cut. Doors also say which jamb
    the leaf hangs on (W/E in a horizontal wall, S/N in a vertical one) and
    which way it swings (N/S, or E/W).
    """

    kind: str  # "door" | "window"
    x0: float
    y0: float
    x1: float
    y1: float
    hinge: str = ""
    swing: str = ""

    @property
    def along_x(self) -> bool:  # True if the opening is in a horizontal wall
        return (self.x1 - self.x0) >= (self.y1 - self.y0)


def in_h_wall(kind, y_centre, thickness, x_start, width, **door):
    """Opening in a horizontal wall, from x_start to x_start + width."""
    return Opening(kind, x_start, y_centre - thickness / 2, x_start + width, y_centre + thickness / 2, **door)


def in_v_wall(kind, x_centre, thickness, y_start, width, **door):
    """Opening in a vertical wall, from y_start to y_start + width."""
    return Opening(kind, x_centre - thickness / 2, y_start, x_centre + thickness / 2, y_start + width, **door)


def segment_minus_openings(a, b, openings):
    """The parts of the axis-aligned segment a->b outside every opening.

    Only openings in a wall parallel to the segment cut it, so a wall that
    runs *into* another wall at a T-junction is never cut by mistake.
    """
    horizontal = a[1] == b[1]
    k = 0 if horizontal else 1  # coordinate that varies along the segment
    fixed = a[1 - k]
    lo, hi = sorted((a[k], b[k]))
    holes = []
    for o in openings:
        if o.along_x != horizontal:
            continue
        o_lo, o_hi, band_lo, band_hi = (o.x0, o.x1, o.y0, o.y1) if horizontal else (o.y0, o.y1, o.x0, o.x1)
        if band_lo <= fixed <= band_hi and o_lo < hi and o_hi > lo:
            holes.append((max(o_lo, lo), min(o_hi, hi)))
    parts, start = [], lo
    for h_lo, h_hi in sorted(holes):
        if h_lo > start:
            parts.append((start, h_lo))
        start = max(start, h_hi)
    if start < hi:
        parts.append((start, hi))

    def pt(t):
        return (t, fixed) if horizontal else (fixed, t)

    segs = [(pt(s), pt(e)) for s, e in parts]
    if a[k] > b[k]:  # keep the a->b direction
        segs = [(q, p) for p, q in reversed(segs)]
    return segs


def cut_path(points, openings, closed=False):
    """Split a path wherever it runs through an opening. Returns point lists."""
    pts = list(points) + ([points[0]] if closed else [])
    pieces = []
    for a, b in zip(pts, pts[1:]):
        for p, q in segment_minus_openings(a, b, openings):
            if pieces and pieces[-1][-1] == p:
                pieces[-1].append(q)
            else:
                pieces.append([p, q])
    if closed and len(pieces) > 1 and pieces[-1][-1] == pieces[0][0]:
        pieces[0] = pieces.pop()[:-1] + pieces[0]  # join the piece that wraps past the start
    return pieces


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# -----------------------------------------------------------------------------
# A DXF sheet with drawing helpers. All inputs are mm; `unit` converts to
# drawing units (1 for mm drawings, 0.001 for drawings in metres).
# -----------------------------------------------------------------------------
class Sheet:
    def __init__(self, insunits: int, unit: float = 1.0, layers: dict | None = None):
        self.doc = ezdxf.new("R2013", setup=True, units=insunits)
        self.doc.header["$INSUNITS"] = insunits
        self.msp = self.doc.modelspace()
        self.unit = unit
        for name, (color, linetype) in (layers or {}).items():
            self.doc.layers.add(name, color=color, linetype=linetype)

    def p(self, pt):
        return (pt[0] * self.unit, pt[1] * self.unit)

    # --- plain geometry ------------------------------------------------------
    def line(self, layer, a, b):
        self.msp.add_line(self.p(a), self.p(b), dxfattribs={"layer": layer})

    def poly(self, layer, pts, closed=False):
        self.msp.add_lwpolyline([self.p(q) for q in pts], close=closed, dxfattribs={"layer": layer})

    def circle(self, layer, centre, r):
        self.msp.add_circle(self.p(centre), r * self.unit, dxfattribs={"layer": layer})

    def text(self, layer, s, at, height=200):
        t = self.msp.add_text(s, height=height * self.unit, dxfattribs={"layer": layer})
        t.set_placement(self.p(at), align=TextEntityAlignment.MIDDLE_CENTER)

    def dim(self, layer, base, a, b, angle=0):
        d = self.msp.add_linear_dim(
            base=self.p(base), p1=self.p(a), p2=self.p(b), angle=angle, dimstyle="EZDXF",
            override={"dimtxt": 200 * self.unit, "dimasz": 150 * self.unit, "dimexo": 100 * self.unit,
                      "dimexe": 100 * self.unit, "dimdec": 0},
            dxfattribs={"layer": layer},
        )
        d.render()

    # --- walls ---------------------------------------------------------------
    def wall_path(self, layer, points, openings, closed=False, as_lines=False):
        """Draw one wall line (a face or a centreline), cut at the openings.

        Pieces become LWPOLYLINEs, or separate LINEs when as_lines=True
        (drafters use both). An uncut closed loop stays one closed LWPOLYLINE.
        """
        pieces = cut_path(points, openings, closed)
        if closed and len(pieces) == 1 and pieces[0][0] == pieces[0][-1] and not as_lines:
            self.poly(layer, pieces[0][:-1], closed=True)
            return
        for piece in pieces:
            if as_lines or len(piece) == 2:
                for a, b in zip(piece, piece[1:]):
                    self.line(layer, a, b)
            else:
                self.poly(layer, piece)

    # --- openings ------------------------------------------------------------
    def door(self, layer, o: Opening, block_style="per_width"):
        """Insert a door block in opening `o` (leaf open at 90 degrees, swing arc).

        The block is drawn with the hinge at (0,0), the closed leaf along +x
        and the open leaf along +y. Rotation and mirroring put it in place.
        block_style "per_width": one block per door width (DOOR900, ...);
        "scaled": one 1-metre block scaled to the width (common in metric files).
        """
        width = max(o.x1 - o.x0, o.y1 - o.y0)
        if o.along_x:
            hinge = (o.x0 if o.hinge == "W" else o.x1, o.y1 if o.swing == "N" else o.y0)
            closed = (1, 0) if o.hinge == "W" else (-1, 0)
            leaf = (0, 1) if o.swing == "N" else (0, -1)
        else:
            hinge = (o.x1 if o.swing == "E" else o.x0, o.y0 if o.hinge == "S" else o.y1)
            closed = (0, 1) if o.hinge == "S" else (0, -1)
            leaf = (1, 0) if o.swing == "E" else (-1, 0)
        # A left-handed (closed, leaf) pair needs a mirrored block (xscale = -1).
        mirrored = closed[0] * leaf[1] - closed[1] * leaf[0] < 0
        if mirrored:
            closed = (-closed[0], -closed[1])
        rotation = math.degrees(math.atan2(closed[1], closed[0])) % 360

        if block_style == "scaled":
            name, size, scale = "PINTO-1M", 1000, width / 1000
        else:
            name, size, scale = f"DOOR{round(width)}", width, 1.0
        if name not in self.doc.blocks:
            blk = self.doc.blocks.new(name)
            r = size * self.unit
            blk.add_line((0, 0), (0, r), dxfattribs={"layer": "0"})  # open leaf
            blk.add_arc((0, 0), r, 0, 90, dxfattribs={"layer": "0"})  # swing
        self.msp.add_blockref(name, self.p(hinge), dxfattribs={
            "layer": layer, "rotation": rotation,
            "xscale": -scale if mirrored else scale, "yscale": scale,
        })

    def window(self, layer, o: Opening, style="3lines"):
        """Window symbol filling opening `o`: 3 parallel lines, or a rectangle + glass line."""
        if o.along_x:
            ym = (o.y0 + o.y1) / 2
            glass = [((o.x0, ym), (o.x1, ym))]
            faces = [((o.x0, o.y0), (o.x1, o.y0)), ((o.x0, o.y1), (o.x1, o.y1))]
        else:
            xm = (o.x0 + o.x1) / 2
            glass = [((xm, o.y0), (xm, o.y1))]
            faces = [((o.x0, o.y0), (o.x0, o.y1)), ((o.x1, o.y0), (o.x1, o.y1))]
        if style == "rect":
            self.poly(layer, rect(o.x0, o.y0, o.x1, o.y1), closed=True)
        else:
            for a, b in faces:
                self.line(layer, a, b)
        for a, b in glass:
            self.line(layer, a, b)

    def save(self, name):
        self.doc.saveas(HERE / name)
        print("wrote", HERE / name)


# Layer colours (ACI): 7 white, 1 red, 2 yellow, 3 green, 4 cyan, 8 grey, 9 light grey
CONT, CENTER = "Continuous", "CENTER"


# -----------------------------------------------------------------------------
# 1. simple-room.dxf: one room, mm, 6" walls on A-WALL
# -----------------------------------------------------------------------------
def simple_room():
    LX, LY = 4000, 3000  # wall centreline size
    T = 150              # 6" CHB wall
    DOOR_X, DOOR_W = 1000, 900  # door in the south wall, x 1000..1900
    WIN_X, WIN_W = 1500, 1200   # window in the north wall, x 1500..2700

    s = Sheet(insunits=4, layers={
        "A-WALL": (7, CONT), "A-DOOR": (3, CONT), "A-WINDOW": (4, CONT),
        "A-FURN": (8, CONT), "A-ANNO-TEXT": (2, CONT), "A-ANNO-DIMS": (1, CONT),
    })
    door = in_h_wall("door", T / 2, T, DOOR_X, DOOR_W, hinge="W", swing="N")
    win = in_h_wall("window", LY + T / 2, T, WIN_X, WIN_W)
    openings = [door, win]

    # Outer corner at (0,0): outer face 4150 x 3150, inner face 3850 x 2850.
    s.wall_path("A-WALL", rect(0, 0, LX + T, LY + T), openings, closed=True)
    s.wall_path("A-WALL", rect(T, T, LX, LY), openings, closed=True, as_lines=True)
    s.door("A-DOOR", door)
    s.window("A-WINDOW", win, style="3lines")

    # Noise: furniture, room name, dimensions
    s.poly("A-FURN", rect(2300, 900, 3850, 2900), closed=True)      # double bed
    s.poly("A-FURN", rect(2450, 2450, 3050, 2800), closed=True)     # pillows
    s.poly("A-FURN", rect(3100, 2450, 3700, 2800), closed=True)
    s.circle("A-FURN", (2000, 2650), 200)                           # side table
    s.text("A-ANNO-TEXT", "BEDROOM", (1300, 2000), height=250)
    s.text("A-ANNO-TEXT", "3.85 x 2.85", (1300, 1650), height=150)
    s.dim("A-ANNO-DIMS", (0, -700), (0, 0), (LX + T, 0))
    s.dim("A-ANNO-DIMS", (-700, 0), (0, 0), (0, LY + T), angle=90)
    s.save("simple-room.dxf")


# -----------------------------------------------------------------------------
# 2. bungalow-2br.dxf: 2-bedroom bungalow, mm, 6" exterior + 4" interior walls
# -----------------------------------------------------------------------------
def bungalow():
    LX, LY = 10_000, 8_000   # exterior wall centreline size (outer face 10150 x 8150)
    TE, TI = 150, 100        # exterior 6" CHB, interior 4" CHB
    Y_HALL = 4600            # centreline of the long interior wall (living zone | bedroom zone)
    X_TB_W, X_TB_E = 4000, 5600  # centrelines of the T&B side walls

    s = Sheet(insunits=4, layers={
        "A-WALL-EXT": (7, CONT), "A-WALL-INT": (9, CONT), "A-DOOR": (3, CONT),
        "A-WINDOW": (4, CONT), "A-FURN": (8, CONT), "A-GRID": (1, CENTER),
        "A-ANNO-TEXT": (2, CONT), "A-ANNO-DIMS": (1, CONT), "A-FLOR-PATT": (8, CONT),
        "S-COLS": (6, CONT),
    })
    s_wall, e_wall, n_wall, w_wall = TE / 2, LX + TE / 2, LY + TE / 2, TE / 2  # ext centrelines
    ext = [
        in_h_wall("window", s_wall, TE, 600, 1200),                           # WS1 living
        in_h_wall("door", s_wall, TE, 2600, 900, hinge="W", swing="N"),       # D1 main door
        in_h_wall("window", s_wall, TE, 6500, 1500),                          # WS2 dining
        in_v_wall("door", e_wall, TE, 1000, 800, hinge="S", swing="W"),       # D5 kitchen door
        in_v_wall("window", e_wall, TE, 2600, 1000),                          # WE1 kitchen
        in_h_wall("window", n_wall, TE, 1400, 1200),                          # WN1 bedroom 1
        in_h_wall("window", n_wall, TE, 4500, 600),                           # WN2 T&B
        in_h_wall("window", n_wall, TE, 7200, 1200),                          # WN3 bedroom 2
        in_v_wall("window", w_wall, TE, 5800, 1200),                          # WW1 bedroom 1
    ]
    int_ = [
        in_h_wall("door", Y_HALL, TI, 3000, 800, hinge="E", swing="N"),       # D2 bedroom 1 (mirrored block)
        in_h_wall("door", Y_HALL, TI, 4200, 700, hinge="W", swing="N"),       # D3 T&B
        in_h_wall("door", Y_HALL, TI, 5800, 800, hinge="W", swing="N"),       # D4 bedroom 2
    ]
    openings = ext + int_

    # Exterior: outer face as polylines, inner face as polylines.
    s.wall_path("A-WALL-EXT", rect(0, 0, LX + TE, LY + TE), openings, closed=True)
    s.wall_path("A-WALL-EXT", rect(TE, TE, LX, LY), openings, closed=True)
    # Interior walls: both faces as LINEs, running between the inner faces of
    # the walls they meet (clear span; the exterior inner face is not trimmed).
    for off in (-TI / 2, TI / 2):
        s.wall_path("A-WALL-INT", [(TE, Y_HALL + off), (LX, Y_HALL + off)], openings, as_lines=True)
        for xc in (X_TB_W, X_TB_E):
            s.wall_path("A-WALL-INT", [(xc + off, Y_HALL + TI / 2), (xc + off, LY)], openings, as_lines=True)

    for o in openings:
        if o.kind == "door":
            s.door("A-DOOR", o)
        else:
            s.window("A-WINDOW", o, style="rect")

    # RC columns on S-COLS: 250 x 250 at the 4 corners and where the interior walls meet the
    # exterior ones, flush with the outer face; 200 x 200 at the 2 interior T-junctions. Each is
    # an outline with a solid hatch (the hatch is not geometry, as in AutoCAD).
    C, CI, OX, OY = 250, 200, LX + TE, LY + TE
    cols = [rect(0, 0, C, C), rect(OX - C, 0, OX, C), rect(OX - C, OY - C, OX, OY), rect(0, OY - C, C, OY),
            rect(0, Y_HALL - C / 2, C, Y_HALL + C / 2), rect(OX - C, Y_HALL - C / 2, OX, Y_HALL + C / 2),
            rect(X_TB_W - C / 2, OY - C, X_TB_W + C / 2, OY), rect(X_TB_E - C / 2, OY - C, X_TB_E + C / 2, OY)]
    cols += [rect(x - CI / 2, Y_HALL - CI / 2, x + CI / 2, Y_HALL + CI / 2) for x in (X_TB_W, X_TB_E)]
    for outline in cols:
        s.poly("S-COLS", outline, closed=True)
        fill = s.msp.add_hatch(color=6, dxfattribs={"layer": "S-COLS"})
        fill.paths.add_polyline_path([s.p(q) for q in outline], is_closed=True)

    # Noise: grid, furniture, fixtures, floor pattern, text, dimensions
    for i, x in enumerate((w_wall, X_TB_W, X_TB_E, e_wall)):
        s.line("A-GRID", (x, -1500), (x, LY + TE + 1500))
        s.circle("A-GRID", (x, -1900), 400)
        s.text("A-ANNO-TEXT", str(i + 1), (x, -1900), height=300)
    for name, y in zip("ABC", (s_wall, Y_HALL, n_wall)):
        s.line("A-GRID", (-1500, y), (LX + TE + 1500, y))
        s.circle("A-GRID", (-1900, y), 400)
        s.text("A-ANNO-TEXT", name, (-1900, y), height=300)

    s.poly("A-FURN", rect(400, 5300, 2300, 6800), closed=True)         # bed, bedroom 1
    s.poly("A-FURN", rect(7600, 5600, 9500, 7100), closed=True)        # bed, bedroom 2
    s.poly("A-FURN", rect(500, 2700, 2600, 3500), closed=True)         # sofa
    s.poly("A-FURN", rect(1000, 1700, 2100, 2300), closed=True)        # coffee table
    s.circle("A-FURN", (6500, 2500), 600)                              # dining table
    for dx, dy in ((-900, 0), (900, 0), (0, -900), (0, 900)):          # 4 chairs
        s.circle("A-FURN", (6500 + dx, 2500 + dy), 220)
    s.poly("A-FURN", [(9999, 1900), (9400, 1900), (9400, 4400), (9999, 4400)])  # kitchen counter
    s.msp.add_ellipse((4800, 7450), major_axis=(0, 300), ratio=0.65, dxfattribs={"layer": "A-FURN"})  # WC bowl
    s.poly("A-FURN", rect(4550, 7750, 5050, 7950), closed=True)        # WC tank
    s.msp.add_spline([(800, 4000), (1200, 4250), (1000, 3900), (1300, 3800)], dxfattribs={"layer": "A-FURN"})  # plant
    hatch = s.msp.add_hatch(color=8, dxfattribs={"layer": "A-FLOR-PATT"})  # T&B floor tiles
    hatch.paths.add_polyline_path(rect(4050, 4650, 5550, 7000), is_closed=True)
    hatch.set_pattern_fill("ANSI37", scale=20)

    for label, at in (("LIVING", (2000, 1200)), ("DINING / KITCHEN", (7400, 3600)),
                      ("BEDROOM 1", (1800, 7300)), ("T&B", (4800, 6400)), ("BEDROOM 2", (7800, 7500))):
        s.text("A-ANNO-TEXT", label, at, height=250)
    s.dim("A-ANNO-DIMS", (0, -800), (0, 0), (LX + TE, 0))
    s.dim("A-ANNO-DIMS", (LX + TE + 800, 0), (LX + TE, 0), (LX + TE, LY + TE), angle=90)
    s.save("bungalow-2br.dxf")


# -----------------------------------------------------------------------------
# 3. cabin-meters.dxf: Filipino layer names, metres, NO units header,
#    walls as single centrelines with gaps at openings
# -----------------------------------------------------------------------------
def cabin():
    LX, LY = 5000, 4000  # wall centreline size, in mm (written to the file in metres)
    X_PART = 3000        # centreline of the partition: sala (west) | kwarto (east)
    T = 100              # implied wall thickness, used for the window symbols

    s = Sheet(insunits=0, unit=0.001, layers={
        "PADER": (7, CONT), "PINTO": (3, CONT), "BINTANA": (4, CONT),
        "MUWEBLES": (8, CONT), "TEKSTO": (2, CONT),
    })
    openings = [
        in_h_wall("door", 0, T, 1000, 900, hinge="W", swing="N"),       # main door, south wall
        in_v_wall("door", X_PART, T, 1000, 800, hinge="S", swing="E"),  # kwarto door, partition
        in_h_wall("window", LY, T, 900, 1200),                          # sala, north wall
        in_h_wall("window", LY, T, 3600, 1000),                         # kwarto, north wall
        in_v_wall("window", LX, T, 1500, 1000),                         # kwarto, east wall
    ]
    s.wall_path("PADER", rect(0, 0, LX, LY), openings, closed=True)
    s.wall_path("PADER", [(X_PART, 0), (X_PART, LY)], openings)
    for o in openings:
        if o.kind == "door":
            s.door("PINTO", o, block_style="scaled")
    s.window("BINTANA", openings[2], style="3lines")
    s.window("BINTANA", openings[3], style="rect")
    s.window("BINTANA", openings[4], style="rect")

    s.poly("MUWEBLES", rect(3300, 2600, 4800, 3800), closed=True)  # bed
    s.circle("MUWEBLES", (1500, 2500), 500)                        # table
    s.text("TEKSTO", "SALA", (1500, 3400), height=250)
    s.text("TEKSTO", "KWARTO", (4000, 2200), height=250)
    s.save("cabin-meters.dxf")


if __name__ == "__main__":
    # ezdxf's object order depends on Python's per-run string hashing; pin it so
    # every run writes byte-identical files (clean git diffs).
    if os.environ.get("PYTHONHASHSEED") != "0":
        sys.exit(subprocess.call([sys.executable, *sys.argv], env={**os.environ, "PYTHONHASHSEED": "0"}))
    simple_room()
    bungalow()
    cabin()
