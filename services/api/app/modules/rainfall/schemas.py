"""Pydantic schemas for /api/v1/rainfall endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ZoneKind = Literal["hydrological_unit", "administrative_area"]


class RainfallZoneSummaryOut(BaseModel):
    zone_id: str
    zone_code: str
    zone_name: str
    zone_kind: ZoneKind
    role: str | None = None
    role_label: str | None = None
    latest_date: str | None = None
    latest_day_mm: float | None = None
    rolling_3d_mm: float | None = None
    rolling_7d_mm: float | None = None
    rolling_30d_mm: float | None = None
    intensity_class: str = "dry"
    bbox: list[float] | None = None


class RainfallZonesListOut(BaseModel):
    data_origin: Literal["satellite_estimate"] = "satellite_estimate"
    source_name: str
    aggregation_tz: str
    archive_start: str | None = None
    archive_end: str | None = None
    reservoir_notice: str
    subbasins: list[RainfallZoneSummaryOut]
    districts: list[RainfallZoneSummaryOut]


class RainfallPointOut(BaseModel):
    date: str
    mean_mm: float
    max_mm: float | None = None
    min_mm: float | None = None
    rolling_3d_mm: float
    rolling_7d_mm: float
    rolling_30d_mm: float


class RainfallStatsOut(BaseModel):
    days_count: int
    total_mm: float
    mean_daily_mm: float
    max_daily_mm: float
    max_daily_date: str | None = None
    rainy_days_ge_1mm: int
    heavy_rain_days_ge_50mm: int


class RainfallTimeseriesOut(BaseModel):
    zone_id: str
    zone_code: str
    zone_name: str
    zone_kind: ZoneKind
    role: str | None = None
    role_label: str | None = None
    data_origin: Literal["satellite_estimate"] = "satellite_estimate"
    source_name: str
    aggregation_tz: str
    start_date: str | None = None
    end_date: str | None = None
    reservoir_notice: str
    stats: RainfallStatsOut
    series: list[RainfallPointOut]


class RainfallRoleCompareSeriesOut(BaseModel):
    role: str
    role_label: str
    zone_count: int
    total_mm: float
    max_daily_mm: float
    daily: list[dict[str, float | str]]


class RainfallCompareOut(BaseModel):
    data_origin: Literal["satellite_estimate"] = "satellite_estimate"
    aggregation_tz: str
    start_date: str | None = None
    end_date: str | None = None
    reservoir_notice: str
    groups: list[RainfallRoleCompareSeriesOut]
