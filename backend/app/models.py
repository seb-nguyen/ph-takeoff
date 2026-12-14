"""Request models (API_CONTRACT.md section 2)."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

ChbSize = Literal["4in", "6in"]
Units = Literal["auto", "mm", "cm", "m", "in", "ft"]

# A unit price in PHP: negatives are rejected, and so is Infinity/NaN, which
# would otherwise pass validation and break JSON serialisation of the amounts.
Price = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class WallLayer(BaseModel):
    layer: str
    chb_size: ChbSize = "4in"


class OpeningLayer(BaseModel):
    layer: str
    kind: Literal["door", "window"]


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
