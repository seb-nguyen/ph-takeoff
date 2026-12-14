"""Loads the conversion factors and default prices (API_CONTRACT.md 3.3)."""
import tomllib
from pathlib import Path

DEFAULT_PATH = Path(__file__).with_name("factors.toml")


def load_factors(path: str | Path | None = None) -> dict:
    with open(path or DEFAULT_PATH, "rb") as f:
        return tomllib.load(f)
