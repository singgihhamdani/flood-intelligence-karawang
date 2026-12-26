"""SQLAlchemy ORM models for flood_scenarios and flood_scenario_frames (FR-17 Tier C)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class FloodScenario(Base):
    __tablename__ = "flood_scenarios"
    __table_args__ = (
        CheckConstraint(
            "engine_type IN ('sfincs', 'hec_ras_2d', 'anuga', 'other')",
            name="engine_valid",
        ),
        CheckConstraint(
            "scenario_category IN ("
            "'historical_event', 'design_return_period', 'compound_flooding', "
            "'intervention_test', 'exploratory_prototype')",
            name="category_valid",
        ),
        CheckConstraint(
            "calibration_status IN ("
            "'uncalibrated', 'partially_calibrated', 'calibrated_validated')",
            name="calibration_valid",
        ),
        CheckConstraint(
            "NOT is_operational OR calibration_status = 'calibrated_validated'",
            name="operational_validated",
        ),
        CheckConstraint("grid_resolution_m > 0", name="grid_pos"),
        CheckConstraint("timestep_seconds > 0", name="timestep_pos"),
        CheckConstraint("simulation_end >= simulation_start", name="sim_window"),
        CheckConstraint("visibility IN ('internal', 'public')", name="visibility_valid"),
        CheckConstraint(
            "NOT (prototype_source AND visibility = 'public')",
            name="prototype_not_public",
        ),
        Index(
            "ix_flood_scenarios_region_current",
            "region_id",
            "is_current",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="RESTRICT"), nullable=False
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    engine_type: Mapped[str] = mapped_column(Text, nullable=False)
    engine_version: Mapped[str] = mapped_column(Text, nullable=False)
    scenario_category: Mapped[str] = mapped_column(Text, nullable=False)
    calibration_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="uncalibrated"
    )
    is_operational: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    grid_resolution_m: Mapped[float] = mapped_column(Float, nullable=False)
    crs_epsg: Mapped[int] = mapped_column(Integer, nullable=False, default=32748)
    vertical_datum: Mapped[str] = mapped_column(Text, nullable=False, default="EGM2008")
    simulation_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    simulation_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timestep_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=3600)
    boundary_conditions: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    assumptions: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    validation_metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    summary_stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    village_impacts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    max_depth_asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="RESTRICT"), nullable=False
    )
    max_velocity_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="SET NULL"), nullable=True
    )
    max_hazard_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="SET NULL"), nullable=True
    )
    bbox: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=True
    )
    visibility: Mapped[str] = mapped_column(Text, nullable=False, default="internal")
    prototype_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    frames: Mapped[list[FloodScenarioFrame]] = relationship(
        "FloodScenarioFrame",
        back_populates="scenario",
        cascade="all, delete-orphan",
        order_by="FloodScenarioFrame.frame_index.asc()",
    )


class FloodScenarioFrame(Base):
    __tablename__ = "flood_scenario_frames"
    __table_args__ = (
        UniqueConstraint("scenario_id", "frame_index", name="uq_flood_scenario_frames_idx"),
        CheckConstraint("frame_index >= 0", name="idx_nonneg"),
        Index("ix_flood_scenario_frames_scenario_idx", "scenario_id", "frame_index"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scenario_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("flood_scenarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    frame_index: Mapped[int] = mapped_column(Integer, nullable=False)
    step_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    offset_hours: Mapped[float] = mapped_column(Float, nullable=False)
    depth_asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="RESTRICT"), nullable=False
    )
    velocity_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="SET NULL"), nullable=True
    )
    inundated_area_ha: Mapped[float | None] = mapped_column(Double, nullable=True)
    max_depth_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    scenario: Mapped[FloodScenario] = relationship("FloodScenario", back_populates="frames")
