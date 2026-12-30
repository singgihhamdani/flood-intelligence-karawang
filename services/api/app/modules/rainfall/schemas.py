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


# ---------------------------------------------------------------------------
# Real-time 7-day Weather & Rainfall Forecast (Official BMKG + Open-Meteo)
# ---------------------------------------------------------------------------

WeatherCategory = Literal[
    "clear",
    "partly_cloudy",
    "cloudy",
    "fog",
    "drizzle",
    "rain",
    "heavy_rain",
    "thunderstorm",
]
UpstreamStatus = Literal["ok", "unavailable"]


class WeatherStationOut(BaseModel):
    id: str
    name: str
    short_name: str
    role: str
    role_label: str
    lat: float
    lon: float
    bmkg_adm4: str


class WeatherCurrentOut(BaseModel):
    observed_at: str
    temp_c: float | None = None
    humidity_pct: int | None = None
    precipitation_mm: float | None = None
    precipitation_prob_pct: int | None = None
    wind_speed_kmh: float | None = None
    weather_label: str
    weather_category: WeatherCategory
    bmkg_weather_desc: str | None = None
    rain_next_24h_mm: float | None = None
    max_prob_next_24h_pct: int | None = None


class WeatherHourlyPointOut(BaseModel):
    time: str
    temp_c: float | None = None
    humidity_pct: int | None = None
    precipitation_mm: float | None = None
    precipitation_prob_pct: int | None = None
    wind_speed_kmh: float | None = None
    weather_code: int | None = None
    weather_label: str
    weather_category: WeatherCategory


class WeatherDailyPointOut(BaseModel):
    date: str
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    precipitation_sum_mm: float | None = None
    precipitation_prob_max_pct: int | None = None
    wind_speed_max_kmh: float | None = None
    weather_code: int | None = None
    weather_label: str
    weather_category: WeatherCategory


class BmkgSlotOut(BaseModel):
    local_datetime: str
    weather_desc: str
    weather_category: WeatherCategory
    temp_c: float | None = None
    humidity_pct: int | None = None
    wind_speed_kmh: float | None = None
    wind_dir: str | None = None
    cloud_cover_pct: int | None = None


class WeatherForecastOut(BaseModel):
    station: WeatherStationOut
    stations: list[WeatherStationOut]
    fetched_at_wib: str
    timezone: str
    bmkg_status: UpstreamStatus
    bmkg_location_label: str | None = None
    open_meteo_status: UpstreamStatus
    source_attribution: str
    meteorological_notice: str
    current: WeatherCurrentOut | None = None
    hourly: list[WeatherHourlyPointOut]
    daily: list[WeatherDailyPointOut]
    bmkg_slots: list[BmkgSlotOut]


class WeatherOverviewStationOut(BaseModel):
    station_id: str
    station_name: str
    role_label: str
    bmkg_location_label: str | None = None
    temp_c: float | None = None
    humidity_pct: int | None = None
    wind_speed_kmh: float | None = None
    weather_label: str
    weather_category: WeatherCategory
    rain_next_24h_mm: float | None = None
    max_prob_next_24h_pct: int | None = None
    rain_24h_class: str
    rain_24h_label: str
    bmkg_status: UpstreamStatus
    open_meteo_status: UpstreamStatus


class WeatherOverviewSummaryOut(BaseModel):
    fetched_at_wib: str
    source_attribution: str
    meteorological_notice: str
    stations: list[WeatherOverviewStationOut]
