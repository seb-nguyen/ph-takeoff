"""Shared fixtures for the backend tests.

Run from backend/:  .venv/Scripts/python -m pytest      (Windows)
                    .venv/bin/python -m pytest          (macOS / Linux)
"""

import copy
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:  # so `import app` works from any working directory
    sys.path.insert(0, str(BACKEND_DIR))


def pin_factors(f: dict) -> dict:
    """Overwrite every factor the math tests use with the value it was hand-checked against.

    These are the factors.toml defaults at the time the tests were written.
    Pinning them means someone tuning factors.toml later (a different waste %,
    a new price) doesn't silently break tests whose expected numbers are
    worked out by hand in the comments.
    """
    f["chb"].update(pieces_per_m2=12.5, waste=0.05, laying_mortar_class="B")
    f["chb"]["sizes"]["4in"].update(thickness_m=0.10, mortar_m3_per_m2=0.0435)
    f["chb"]["sizes"]["6in"].update(thickness_m=0.15, mortar_m3_per_m2=0.0844)
    f["mortar"]["classes"]["A"].update(cement_bags_per_m3=18.0, sand_m3_per_m3=1.0)
    f["mortar"]["classes"]["B"].update(cement_bags_per_m3=12.0, sand_m3_per_m3=1.0)
    f["plaster"].update(thickness_m=0.016, mortar_class="B")
    f["rebar"].update(bar_length_m=6.0, vertical_m_per_m2=2.13, horizontal_m_per_m2=1.80, waste=0.05)
    f["concrete"]["classes"]["A"].update(cement_bags_per_m3=9.0, sand_m3_per_m3=0.50, gravel_m3_per_m3=1.0)
    f["concrete"]["classes"]["B"].update(cement_bags_per_m3=7.5, sand_m3_per_m3=0.50, gravel_m3_per_m3=1.0)
    f["footing"].update(width_m=0.60, thickness_m=0.20, concrete_class="A")
    f["openings"]["cluster_tolerance_m"] = 0.20
    f["columns"].update(concrete_class="A", main_bars=4, main_bar_mm=16, tie_spacing_m=0.15, cover_m=0.04,
                        splice_m=0.60, hook_m=0.075, min_size_m=0.10, max_size_m=1.50)
    prices = {"CHB4": 16.0, "CHB6": 22.0, "CEMENT": 265.0, "SAND": 1500.0, "GRAVEL": 1700.0, "REBAR10": 210.0,
              "REBAR12": 310.0, "REBAR16": 550.0}
    for code, price in prices.items():
        f["items"][code]["price"] = price
    return f


@pytest.fixture
def factors() -> dict:
    """A fresh, pinned copy of the default factors (safe to modify in a test)."""
    from app.factors import load_factors

    return pin_factors(copy.deepcopy(load_factors()))
