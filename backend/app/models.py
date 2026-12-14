"""Request models (API_CONTRACT.md section 2)."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

ChbSize = Literal["4in", "6in"]
Units = Literal["auto", "mm", "cm", "m", "in", "ft"]

# A unit price in PHP: negatives are rejected, and so is Infinity/NaN or an
# absurd value whose amount would overflow to Infinity and break the JSON.
Price = Annotated[float, Field(ge=0, le=10_000_000, allow_inf_nan=False)]


class WallLayer(BaseModel):
    layer: str
    chb_size: ChbSize = "4in"


class OpeningLayer(BaseModel):
    layer: str
    kind: Literal["door", "window"]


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
    prices: dict[str, Price] = {}  # code -> PHP per unit; missing codes use factors.toml
    region: Region | None = None  # None: the whole drawing

    @model_validator(mode="after")
    def one_role_per_layer(self):
        # A layer listed twice would be counted twice; the UI never sends that, the API must refuse it.
        names = [sel.layer for sel in [*self.wall_layers, *self.opening_layers]]
        if repeated := sorted({n for n in names if names.count(n) > 1}):
            raise ValueError(f"each layer can have only one role; repeated: {', '.join(repeated)}")
        return self
