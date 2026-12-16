"""SQLAlchemy ORM model for rainfall_observations (DATABASE_DESIGN §3.4)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    Double,
    Float,
    ForeignKey,
    Identity,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RainfallObservation(Base):
    __tablename__ = "rainfall_observations"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_assets.id", ondelete="SET NULL"), nullable=True
    )
    observation_kind: Mapped[str] = mapped_column(Text, nullable=False)
    station_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    admin_area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("administrative_areas.id", ondelete="CASCADE"),
        nullable=True,
    )
    hydrological_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hydrological_units.id", ondelete="CASCADE"),
        nullable=True,
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    aggregation: Mapped[str] = mapped_column(Text, nullable=False)
    aggregation_tz: Mapped[str] = mapped_column(Text, nullable=False, default="UTC")
    statistic: Mapped[str] = mapped_column(Text, nullable=False)
    value_mm: Mapped[float] = mapped_column(Double, nullable=False)
    valid_pixel_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_origin: Mapped[str] = mapped_column(Text, nullable=False)
    quality_flag: Mapped[str] = mapped_column(Text, nullable=False, default="ok")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
