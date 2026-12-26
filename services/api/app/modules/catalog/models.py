"""SQLAlchemy ORM models for data catalog, assets, layers, QA, methodologies, and runs."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    Float,
    ForeignKey,
    Index,
    Integer,
    Interval,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

LAYER_GROUP_SQL = (
    "'administrative', 'rivers_hydrology', 'elevation_terrain', 'rainfall', "
    "'satellite_imagery', 'flood_events_detection', 'inundation_hotspots', "
    "'buildings_population', 'risk_exposure'"
)
DATA_ORIGIN_SQL = "'observed', 'reported', 'satellite_estimate', 'processed', 'modeled', 'demo'"
DATASET_STATUS_SQL = "'draft', 'processing', 'available', 'stale', 'failed', 'archived'"


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('gee_collection', 'file_delivery', 'external_api', "
            "'open_data_download', 'field_survey', 'derived', 'notebook', 'demo')",
            name="source_type_valid",
        ),
        CheckConstraint(
            "data_type IN ('raster', 'vector', 'tabular', 'timeseries')",
            name="data_type_valid",
        ),
        CheckConstraint(f"data_origin IN ({DATA_ORIGIN_SQL})", name="data_origin_valid"),
        CheckConstraint(
            f"layer_group IS NULL OR layer_group IN ({LAYER_GROUP_SQL})",
            name="layer_group_valid",
        ),
        CheckConstraint(f"status IN ({DATASET_STATUS_SQL})", name="status_valid"),
        CheckConstraint(
            "quality_status IN ('unchecked', 'passed', 'warning', 'failed')",
            name="quality_status_valid",
        ),
        CheckConstraint("visibility IN ('internal', 'public')", name="visibility_valid"),
        CheckConstraint("is_demo = (data_origin = 'demo')", name="is_demo_matches_origin"),
        CheckConstraint(
            "NOT (prototype_source AND visibility = 'public')",
            name="prototype_not_public",
        ),
        CheckConstraint("length(trim(license)) > 0", name="license_non_empty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_type: Mapped[str] = mapped_column(Text, nullable=False)
    data_origin: Mapped[str] = mapped_column(Text, nullable=False)
    layer_group: Mapped[str | None] = mapped_column(Text, nullable=True)
    spatial_coverage: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=True
    )
    spatial_resolution_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    temporal_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    temporal_coverage_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    temporal_coverage_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    native_crs: Mapped[str | None] = mapped_column(Text, nullable=True)
    units: Mapped[str | None] = mapped_column(Text, nullable=True)
    license: Mapped[str] = mapped_column(Text, nullable=False)
    license_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    citation: Mapped[str | None] = mapped_column(Text, nullable=True)
    usage_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    quality_status: Mapped[str] = mapped_column(Text, nullable=False, default="unchecked")
    visibility: Mapped[str] = mapped_column(Text, nullable=False, default="internal")
    prototype_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expected_update_interval: Mapped[timedelta | None] = mapped_column(Interval, nullable=True)
    last_acquired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    assets: Mapped[list[DataAsset]] = relationship("DataAsset", back_populates="dataset")
    layers: Mapped[list[MapLayer]] = relationship("MapLayer", back_populates="dataset")
    quality_checks: Mapped[list[DataQualityCheck]] = relationship(
        "DataQualityCheck", back_populates="dataset"
    )


class DataAsset(Base):
    __tablename__ = "data_assets"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('cog', 'geojson', 'geoparquet', 'geopackage', "
            "'shapefile_zip', 'csv', 'pdf', 'image', 'gee_reference')",
            name="asset_type_valid",
        ),
        CheckConstraint(
            "asset_type = 'gee_reference' OR storage_uri IS NOT NULL",
            name="storage_uri_required",
        ),
        CheckConstraint(
            "status IN ('processing', 'available', 'failed', 'superseded', 'archived')",
            name="status_valid",
        ),
        UniqueConstraint("dataset_id", "asset_key", "version", name="uq_data_assets_version"),
        Index(
            "uq_data_assets_current",
            "dataset_id",
            "asset_key",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
        Index("ix_data_assets_dataset_id", "dataset_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    asset_key: Mapped[str] = mapped_column(Text, nullable=False)
    time_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    asset_type: Mapped[str] = mapped_column(Text, nullable=False)
    storage_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    crs_epsg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_crs: Mapped[str | None] = mapped_column(Text, nullable=True)
    bbox: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=True
    )
    resolution_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    acquisition_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acquisition_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    produced_by_job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("processing_jobs.id"), nullable=True
    )
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    raster_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="processing")
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    dataset: Mapped[Dataset] = relationship("Dataset", back_populates="assets")


class MapLayer(Base):
    __tablename__ = "map_layers"
    __table_args__ = (
        CheckConstraint(f"group_code IN ({LAYER_GROUP_SQL})", name="group_code_valid"),
        CheckConstraint(
            "layer_type IN ('geojson', 'vector_tiles', 'raster_tiles', 'gee_tiles')",
            name="layer_type_valid",
        ),
        CheckConstraint("default_opacity >= 0.0 AND default_opacity <= 1.0", name="opacity_range"),
        CheckConstraint(f"status IN ({DATASET_STATUS_SQL})", name="status_valid"),
        CheckConstraint("visibility IN ('internal', 'public')", name="visibility_valid"),
        CheckConstraint(
            "published_at IS NULL OR status = 'available'", name="published_requires_available"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str] = mapped_column(Text, nullable=False)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    current_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id"), nullable=True
    )
    layer_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    style: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    legend: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_temporal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    temporal_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    default_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_opacity: Mapped[float] = mapped_column(Float, nullable=False, default=0.8)
    min_zoom: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_zoom: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    visibility: Mapped[str] = mapped_column(Text, nullable=False, default="internal")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    dataset: Mapped[Dataset] = relationship("Dataset", back_populates="layers")
    current_asset: Mapped[DataAsset | None] = relationship("DataAsset")


class DataQualityCheck(Base):
    __tablename__ = "data_quality_checks"
    __table_args__ = (
        CheckConstraint(
            "check_type IN ('null_values', 'duplicates', 'geometry_validity', 'crs', "
            "'extent', 'date_range', 'attribute_consistency', 'nodata_ratio', "
            "'cog_validity', 'freshness', 'value_range', 'manifest')",
            name="check_type_valid",
        ),
        CheckConstraint("result IN ('passed', 'warning', 'failed')", name="result_valid"),
        Index("ix_data_quality_checks_dataset_checked", "dataset_id", "checked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="SET NULL"), nullable=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    check_type: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str] = mapped_column(Text, nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Double, nullable=True)
    threshold: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    dataset: Mapped[Dataset] = relationship("Dataset", back_populates="quality_checks")


class Methodology(Base):
    __tablename__ = "methodologies"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_methodologies_code_version"),
        CheckConstraint("status IN ('draft', 'active', 'deprecated')", name="status_valid"),
        CheckConstraint(
            "validation_status IN ('unvalidated', 'partially_validated', 'validated')",
            name="validation_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    parameters_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    default_parameters: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    validation_status: Mapped[str] = mapped_column(Text, nullable=False, default="unvalidated")
    validation_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        CheckConstraint(
            "analysis_type IN ('terrain', 'hand', 'rainfall_aggregation', 'flood_detection', "
            "'inundation_frequency', 'inundation_hotspots', 'exposure', 'risk_assessment', "
            "'hand_scenario', 'hydrodynamic_2d', 'aoi_setup', 'hydro_units')",
            name="analysis_type_valid",
        ),
        CheckConstraint(
            "status IN ('running', 'completed', 'failed', 'archived')", name="status_valid"
        ),
        CheckConstraint(
            "data_origin IN ('processed', 'modeled', 'satellite_estimate')",
            name="data_origin_valid",
        ),
        CheckConstraint(
            "validation_status IN ('unvalidated', 'partially_validated', 'validated')",
            name="validation_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_type: Mapped[str] = mapped_column(Text, nullable=False)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    methodology_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("methodologies.id"), nullable=False
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("processing_jobs.id"), nullable=True
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    aoi: Mapped[Any | None] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="running")
    data_origin: Mapped[str] = mapped_column(Text, nullable=False, default="processed")
    validation_status: Mapped[str] = mapped_column(Text, nullable=False, default="unvalidated")
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )


class AnalysisRunInput(Base):
    __tablename__ = "analysis_run_inputs"

    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="RESTRICT"), primary_key=True
    )
    input_role: Mapped[str] = mapped_column(Text, nullable=False)
