"""SQLAlchemy ORM models for inundation hotspots, areas, evidence, and append-only reviews."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, DateTime, Double, Float, ForeignKey, Integer, Text, Uuid, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class InundationHotspot(Base):
    __tablename__ = "inundation_hotspots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id"), nullable=False
    )
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="RESTRICT"), nullable=False
    )
    hotspot_code: Mapped[str] = mapped_column(Text, nullable=False)
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False
    )
    centroid: Mapped[Any] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    area_m2: Mapped[float] = mapped_column(Double, nullable=False)
    evidence_class: Mapped[str] = mapped_column(Text, nullable=False)
    observation_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detection_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frequency_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    first_detected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_detected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reported_event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    land_context: Mapped[str] = mapped_column(Text, nullable=False)
    land_fractions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    physical_indicators: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    exposure_summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    flags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(Text, nullable=False, default="unreviewed")
    within_region: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    area_links: Mapped[list[InundationHotspotArea]] = relationship(
        back_populates="hotspot", cascade="all, delete-orphan"
    )
    evidence_items: Mapped[list[InundationHotspotEvidence]] = relationship(
        back_populates="hotspot", cascade="all, delete-orphan"
    )
    reviews: Mapped[list[InundationHotspotReview]] = relationship(
        back_populates="hotspot", order_by="desc(InundationHotspotReview.reviewed_at)"
    )


class InundationHotspotArea(Base):
    __tablename__ = "inundation_hotspot_areas"

    hotspot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inundation_hotspots.id", ondelete="CASCADE"),
        primary_key=True,
    )
    admin_area_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("administrative_areas.id", ondelete="CASCADE"),
        primary_key=True,
    )
    overlap_m2: Mapped[float] = mapped_column(Double, nullable=False)

    hotspot: Mapped[InundationHotspot] = relationship(back_populates="area_links")


class InundationHotspotEvidence(Base):
    __tablename__ = "inundation_hotspot_evidence"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hotspot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inundation_hotspots.id", ondelete="CASCADE"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(Text, nullable=False)
    flood_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("flood_events.id", ondelete="CASCADE"), nullable=True
    )
    flood_detection_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    hotspot: Mapped[InundationHotspot] = relationship(back_populates="evidence_items")


class InundationHotspotReview(Base):
    """Append-only review history (UPDATE/DELETE blocked by trigger & role privileges)."""

    __tablename__ = "inundation_hotspot_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hotspot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inundation_hotspots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    from_status: Mapped[str] = mapped_column(Text, nullable=False)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    hotspot: Mapped[InundationHotspot] = relationship(back_populates="reviews")
