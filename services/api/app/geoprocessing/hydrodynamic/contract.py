"""Engine-agnostic 2D hydrodynamic scenario manifest contract (PRD v1.1 FR-17 Tier C).

Supports standardized Float32 Cloud-Optimized GeoTIFF outputs produced by:
  - Deltares SFINCS (primary automated compound-flooding engine)
  - HEC-RAS 2D (official BBWS Citarum / consultant GeoTIFF imports)
  - ANUGA / other 2D shallow-water engines
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

EngineType = Literal["sfincs", "hec_ras_2d", "anuga", "other"]
ScenarioCategory = Literal[
    "historical_event",
    "design_return_period",
    "compound_flooding",
    "intervention_test",
    "exploratory_prototype",
]
CalibrationStatus = Literal["uncalibrated", "partially_calibrated", "calibrated_validated"]


class ScenarioFrameArtifact(BaseModel):
    """Single hydrodynamic simulation time-step raster pair."""

    frame_index: int = Field(ge=0)
    step_time: datetime
    offset_hours: float = Field(ge=0.0)
    depth_filename: str = Field(min_length=1)
    depth_sha256: str = Field(min_length=64, max_length=64)
    velocity_filename: str | None = None
    velocity_sha256: str | None = None
    inundated_area_ha: float | None = Field(default=None, ge=0.0)
    max_depth_m: float | None = Field(default=None, ge=0.0)


class HydrodynamicScenarioManifest(BaseModel):
    """Engine-agnostic manifest imported by `python -m app.cli import-scenario`."""

    schema_version: Literal["1.0"] = "1.0"
    slug: str = Field(min_length=3, max_length=120, pattern=r"^[a-z0-9][a-z0-9_-]+$")
    title: str = Field(min_length=3, max_length=240)
    description: str | None = None
    region_code: str = "karawang"
    engine_type: EngineType
    engine_version: str = Field(min_length=1, max_length=80)
    scenario_category: ScenarioCategory
    calibration_status: CalibrationStatus = "uncalibrated"
    is_operational: bool = False
    grid_resolution_m: float = Field(gt=0.0)
    crs_epsg: int = 32748
    vertical_datum: str = "EGM2008"
    wet_depth_threshold_m: float = Field(default=0.05, ge=0.0, le=1.0)
    simulation_start: datetime
    simulation_end: datetime
    timestep_seconds: int = Field(default=3600, gt=0)
    boundary_conditions: dict[str, Any] = Field(default_factory=dict)
    assumptions: str = Field(min_length=10)
    limitations: str = Field(min_length=10)
    validation_metrics: dict[str, Any] = Field(default_factory=dict)
    summary_stats: dict[str, Any] = Field(default_factory=dict)
    max_depth_filename: str = Field(min_length=1)
    max_depth_sha256: str = Field(min_length=64, max_length=64)
    max_velocity_filename: str | None = None
    max_velocity_sha256: str | None = None
    max_hazard_filename: str | None = None
    max_hazard_sha256: str | None = None
    frames: list[ScenarioFrameArtifact] = Field(default_factory=list)
    provider: str = "Flood Intelligence Platform — Simulasi Hidrodinamika 2D"
    license: str = "Non-komersial (prototype berbasis FABDEM CC-BY-NC-SA 4.0; ADR-037)"
    citation: str | None = None
    visibility: Literal["internal", "public"] = "internal"
    prototype_source: bool = True
    executed_at: datetime | None = None
    executed_by: str = "hydrodynamic-runner"
    git_commit: str | None = None

    @model_validator(mode="after")
    def _enforce_scientific_guardrails(self) -> HydrodynamicScenarioManifest:
        if self.is_operational and self.calibration_status != "calibrated_validated":
            raise ValueError(
                "Skenario tidak boleh berstatus is_operational=True sebelum "
                "calibration_status='calibrated_validated' (PRD v1.1 FR-17 Tingkat C)."
            )
        if self.prototype_source and self.visibility == "public":
            raise ValueError(
                "Skenario dengan prototype_source=True wajib bervisibilitas 'internal'."
            )
        if self.simulation_end < self.simulation_start:
            raise ValueError("simulation_end tidak boleh lebih awal dari simulation_start.")
        if self.max_velocity_filename and not self.max_velocity_sha256:
            raise ValueError("max_velocity_sha256 wajib diisi bila max_velocity_filename ada.")
        if self.max_hazard_filename and not self.max_hazard_sha256:
            raise ValueError("max_hazard_sha256 wajib diisi bila max_hazard_filename ada.")
        return self


def load_scenario_manifest(path: Path) -> HydrodynamicScenarioManifest:
    """Load and strictly validate a hydrodynamic scenario manifest JSON file."""
    return HydrodynamicScenarioManifest.model_validate_json(path.read_text(encoding="utf-8"))


def write_scenario_manifest(manifest: HydrodynamicScenarioManifest, path: Path) -> Path:
    """Serialize a validated hydrodynamic scenario manifest to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path
