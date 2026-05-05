"""Load YAML configuration."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

from air_controller.mapping import Calibration, MappingConfig


def _bundled_default_yaml() -> str:
    """Load packaged default.yaml (works on Python 3.8 without importlib.resources.files)."""
    here = Path(__file__).resolve().parent
    p = here / "config" / "default.yaml"
    if not p.is_file():
        raise FileNotFoundError(f"Missing bundled config: {p}")
    return p.read_text(encoding="utf-8")


def deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> None:
    """Merge overlay into base in place (nested dicts)."""
    for k, v in overlay.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            deep_merge(base[k], v)
        else:
            base[k] = copy.deepcopy(v)


def load_config(path: Path | None, *, profile: Path | None = None) -> dict[str, Any]:
    if path is not None:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(p)
        with p.open("r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    else:
        cfg = yaml.safe_load(_bundled_default_yaml())

    if profile is not None:
        pp = Path(profile)
        if not pp.is_file():
            raise FileNotFoundError(f"Profile not found: {pp}")
        with pp.open("r", encoding="utf-8") as f:
            prof = yaml.safe_load(f) or {}
        deep_merge(cfg, prof)

    return cfg


def save_profile(
    path: Path,
    *,
    calibration: Calibration,
    mapping: MappingConfig,
    gestures: dict[str, Any],
) -> None:
    """Write calibration + mapping + gesture overrides for later --profile merge."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "calibration": calibration.to_dict(),
        "mapping": mapping.to_dict(),
        "gestures": gestures,
    }
    with p.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, default_flow_style=False)
