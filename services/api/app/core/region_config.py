"""Region configuration loader (data-driven per ADR-027)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator


class RegionViewConfig(BaseModel):
    """Map view extent and center configuration for a region."""

    bbox: tuple[float, float, float, float]
    center: tuple[float, float]
    zoom: float = Field(gt=0, le=22)
    is_approximate: bool = True
    note: str = ""

    @field_validator("bbox")
    @classmethod
    def validate_bbox(
        cls,
        value: tuple[float, float, float, float],
    ) -> tuple[float, float, float, float]:
        min_lon, min_lat, max_lon, max_lat = value
        if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
            raise ValueError("Invalid WGS 84 bounding box coordinates")
        return value


class RegionConfig(BaseModel):
    """Region seed configuration loaded from config/regions/<code >.json."""

    code: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    province: str = Field(..., min_length=1)
    metric_epsg: int = Field(..., ge=1000)
    metric_crs_name: str = Field(..., min_length=1)
    timezone: str = Field(..., min_length=1)
    admin_hierarchy: list[str] = Field(..., min_length=1)
    default_view: RegionViewConfig
    hydro_view: RegionViewConfig
    settings: dict[str, Any] = Field(default_factory=dict)


def load_region_config(region_config_dir: Path, region_code: str) -> RegionConfig:
    """Load and validate the region JSON configuration file (fail-fast if missing)."""
    normalized = region_code.strip().lower()
    if not normalized or "/" in normalized or "\\" in normalized or ".." in normalized:
        raise ValueError(f"Invalid region code: {region_code!r}")

    config_path = region_config_dir / f"{normalized}.json"
    if not config_path.is_file():
        raise FileNotFoundError(
            f"Region configuration file not found for {normalized!r}: {config_path}"
        )

    raw_data = json.loads(config_path.read_text(encoding="utf-8"))
    config = RegionConfig.model_validate(raw_data)
    if config.code != normalized:
        raise ValueError(
            f"Region config code mismatch: expected {normalized!r}, got {config.code!r}"
        )
    return config
