"""Loads the conversion factors and default prices (API_CONTRACT.md 3.3), and
applies the specs and markups a user sets in the app on top of them."""
import copy
import tomllib
from pathlib import Path

from .models import Settings

DEFAULT_PATH = Path(__file__).with_name("factors.toml")

# Specs field -> where it lives in factors.toml.
SPEC_KEYS = {
    "chb_waste": ("chb", "waste"),
    "laying_mortar_class": ("chb", "laying_mortar_class"),
    "plaster_thickness_m": ("plaster", "thickness_m"),
    "plaster_mortar_class": ("plaster", "mortar_class"),
    "rebar_vertical_spacing": ("rebar", "vertical_spacing"),
    "rebar_horizontal_every": ("rebar", "horizontal_every"),
    "rebar_bar_length_m": ("rebar", "bar_length_m"),
    "rebar_waste": ("rebar", "waste"),
    "footing_width_m": ("footing", "width_m"),
    "footing_thickness_m": ("footing", "thickness_m"),
    "footing_concrete_class": ("footing", "concrete_class"),
    "column_concrete_class": ("columns", "concrete_class"),
    "column_main_bars": ("columns", "main_bars"),
    "column_main_bar_mm": ("columns", "main_bar_mm"),
    "column_tie_spacing_m": ("columns", "tie_spacing_m"),
}


def load_factors(path: str | Path | None = None) -> dict:
    with open(path or DEFAULT_PATH, "rb") as f:
        return tomllib.load(f)


def current_specs(factors: dict) -> dict:
    """The Specs fields as factors.toml sets them (the app's starting values)."""
    return {field: factors[section][key] for field, (section, key) in SPEC_KEYS.items()}


def with_overrides(factors: dict, settings: Settings) -> dict:
    """A copy of the factors with the request's specs and markups applied.
    Raises ValueError for a mortar/concrete class, rebar spacing or column bar
    size that factors.toml doesn't have."""
    f = copy.deepcopy(factors)
    for field, value in settings.specs.model_dump(exclude_none=True).items():
        section, key = SPEC_KEYS[field]
        f[section][key] = value
    _check(f["chb"]["laying_mortar_class"], f["mortar"]["classes"], "mortar class")
    _check(f["plaster"]["mortar_class"], f["mortar"]["classes"], "mortar class")
    _check(f["footing"]["concrete_class"], f["concrete"]["classes"], "concrete class")
    _check(f["columns"]["concrete_class"], f["concrete"]["classes"], "concrete class")
    _check(f"REBAR{f['columns']['main_bar_mm']}", f["items"], "column bar item")
    r = f["rebar"]
    # A spacing picks its row of Fajardo Table 2-4. Only when one is set: tests
    # and hand-tuned files may change the m/m2 values directly.
    if settings.specs.rebar_vertical_spacing is not None:
        r["vertical_m_per_m2"] = _check(r["vertical_spacing"], r["vertical_options"], "vertical bar spacing")
    if settings.specs.rebar_horizontal_every is not None:
        r["horizontal_m_per_m2"] = _check(r["horizontal_every"], r["horizontal_options"], "horizontal bar spacing")
    f["markups"].update(settings.markups.model_dump(exclude_none=True))
    return f


def _check(code: str, options: dict, what: str):
    if code not in options:
        raise ValueError(f"Unknown {what} '{code}'. Use one of: {', '.join(options)}.")
    return options[code]
