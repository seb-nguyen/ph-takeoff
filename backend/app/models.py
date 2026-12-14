"""Request models (API_CONTRACT.md section 2)."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

ChbSize = Literal["4in", "6in"]
WallMode = Literal["double_line", "centerline"]
Units = Literal["auto", "mm", "cm", "m", "in", "ft"]

# A unit price in PHP: negatives are rejected, and so is Infinity/NaN or an
# absurd value whose amount would overflow to Infinity and break the JSON.
Price = Annotated[float, Field(ge=0, le=10_000_000, allow_inf_nan=False)]


class WallLayer(BaseModel):
    layer: str
    chb_size: ChbSize = "4in"
    height_m: float | None = Field(None, gt=0, le=20)  # None: Settings.wall_height_m
    footing: bool = True  # interior partitions often sit on the slab, without a footing
    wall_mode: WallMode | None = None  # None: Settings.wall_mode (a drawing can mix styles by layer)


class OpeningLayer(BaseModel):
    layer: str
    kind: Literal["door", "window"]


class ColumnLayer(BaseModel):
    """A layer whose closed shapes are reinforced concrete columns."""
    layer: str


class OpeningHeight(BaseModel):
    """The height of one opening type: every opening of this kind whose width is
    within takeoff.TYPE_TOLERANCE_M of width_m (the schedule's type width)."""
    kind: Literal["door", "window"]
    width_m: float = Field(gt=0, le=20)
    height_m: float = Field(gt=0, le=10)


class Region(BaseModel):
    """Area of the drawing to count, in metres (same space as /api/parse geometry)."""
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    @model_validator(mode="after")
    def not_empty(self):
        if self.max_x <= self.min_x or self.max_y <= self.min_y:
            raise ValueError("region max_x/max_y must be greater than min_x/min_y")
        return self


Fraction = Annotated[float, Field(ge=0, le=0.5, allow_inf_nan=False)]  # a waste allowance: 0.05 = 5%
Percent = Annotated[float, Field(ge=0, le=200, allow_inf_nan=False)]


class Specs(BaseModel):
    """Project specs set in the app, overriding factors.toml (None keeps the
    file's value). Class codes and rebar spacings must exist in factors.toml;
    that is checked when they are applied (factors.with_overrides)."""
    chb_waste: Fraction | None = None
    laying_mortar_class: str | None = None
    plaster_thickness_m: float | None = Field(None, gt=0, le=0.05)
    plaster_mortar_class: str | None = None
    rebar_vertical_spacing: str | None = None  # metres, a key of rebar.vertical_options: "0.40"
    rebar_horizontal_every: str | None = None  # courses, a key of rebar.horizontal_options: "3"
    rebar_bar_length_m: float | None = Field(None, gt=0, le=12)
    rebar_waste: Fraction | None = None
    footing_width_m: float | None = Field(None, gt=0, le=3)
    footing_thickness_m: float | None = Field(None, gt=0, le=1)
    footing_concrete_class: str | None = None
    column_concrete_class: str | None = None
    column_main_bars: int | None = Field(None, ge=4, le=24)
    column_main_bar_mm: int | None = None  # needs a REBAR<mm> item in factors.toml
    column_tie_spacing_m: float | None = Field(None, ge=0.05, le=0.50)


class Markups(BaseModel):
    """Labor and markups on the materials cost (factors.toml [markups]); None keeps the file's value."""
    labor_pct: Percent | None = None
    contingency_pct: Percent | None = None
    overhead_profit_pct: Percent | None = None
    vat_pct: Percent | None = None


class Settings(BaseModel):
    project_name: str = Field("Untitled project", max_length=200)
    units: Units = "auto"
    wall_mode: WallMode = "double_line"
    wall_height_m: float = Field(3.0, gt=0, le=20)
    wall_layers: list[WallLayer] = []
    opening_layers: list[OpeningLayer] = []
    column_layers: list[ColumnLayer] = []
    column_height_m: float | None = Field(None, gt=0, le=20)  # None: wall_height_m
    openings_break_walls: bool = True
    door_height_m: float = Field(2.1, gt=0, le=10)
    window_height_m: float = Field(1.2, gt=0, le=10)
    opening_heights: list[OpeningHeight] = []  # per opening type; others use door/window_height_m
    plaster_faces: int = Field(2, ge=0, le=2)
    include_footing: bool = True
    prices: dict[str, Price] = {}  # code -> PHP per unit; missing codes use factors.toml
    region: Region | None = None  # None: the whole drawing
    specs: Specs = Specs()
    markups: Markups = Markups()

    @model_validator(mode="after")
    def one_role_per_layer(self):
        # A layer listed twice would be counted twice; the UI never sends that, the API must refuse it.
        names = [sel.layer for sel in [*self.wall_layers, *self.opening_layers, *self.column_layers]]
        if repeated := sorted({n for n in names if names.count(n) > 1}):
            raise ValueError(f"each layer can have only one role; repeated: {', '.join(repeated)}")
        return self
