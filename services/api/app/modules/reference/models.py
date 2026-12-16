"""SQLAlchemy ORM models for rivers, critical_facilities, buildings, and population_grids."""

from __future__ import annotations

import uuid
from datetime import datetime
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
    Identity,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class River(Base):
    __tablename__ = "rivers"
    __table_args__ = (
        CheckConstraint("ST_IsValid(geom)", name="geom_valid"),
        UniqueConstraint("source_asset_id", "source_feature_id", name="uq_rivers_asset_feature"),
        Index("ix_rivers_region_current", "region_id", "is_current"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    river_class: Mapped[str | None] = mapped_column(Text, nullable=True)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTILINESTRING", srid=4326, spatial_index=True), nullable=False
    )
    length_m: Mapped[float | None] = mapped_column(Double, nullable=True)
    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id"), nullable=False
    )
    source_feature_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    attributes: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CriticalFacility(Base):
    __tablename__ = "critical_facilities"
    __table_args__ = (
        CheckConstraint(
            "facility_type IN ('school', 'hospital', 'puskesmas', 'clinic', "
            "'fire_station', 'police', 'government_office', 'evacuation_site', 'other')",
            name="facility_type_valid",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'verified')",
            name="verification_status_valid",
        ),
        UniqueConstraint(
            "source_asset_id", "source_feature_id", name="uq_critical_facilities_asset_feature"
        ),
        Index("ix_critical_facilities_region_type", "region_id", "facility_type"),
        Index("ix_critical_facilities_admin_area_id", "admin_area_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    facility_type: Mapped[str] = mapped_column(Text, nullable=False)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    admin_area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("administrative_areas.id"), nullable=True
    )
    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id"), nullable=False
    )
    source_feature_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(Text, nullable=False, default="unverified")
    attributes: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Building(Base):
    __tablename__ = "buildings"
    __table_args__ = (
        UniqueConstraint("source_asset_id", "source_feature_id", name="uq_buildings_asset_feature"),
        Index("ix_buildings_admin_area_id", "admin_area_id"),
        Index("ix_buildings_source_asset_id", "source_asset_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False
    )
    area_m2: Mapped[float | None] = mapped_column(Double, nullable=True)
    building_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    admin_area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("administrative_areas.id"), nullable=True
    )
    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id"), nullable=False
    )
    source_feature_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    in_active_hotspot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PopulationGrid(Base):
    __tablename__ = "population_grids"
    __table_args__ = (
        Index("ix_population_grids_admin_area_id", "admin_area_id"),
        Index("ix_population_grids_source_asset_id", "source_asset_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=False
    )
    population: Mapped[float] = mapped_column(Double, nullable=False)
    reference_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    cell_size_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    admin_area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("administrative_areas.id"), nullable=True
    )
    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
