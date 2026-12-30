"""Router for GET /api/v1/rainfall/zones, /timeseries, and /compare (CHIRPS V3 daily)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.rainfall.forecast_service import (
    get_weather_forecast,
    get_weather_overview_summary,
)
from app.modules.rainfall.schemas import (
    RainfallCompareOut,
    RainfallPointOut,
    RainfallRoleCompareSeriesOut,
    RainfallStatsOut,
    RainfallTimeseriesOut,
    RainfallZonesListOut,
    RainfallZoneSummaryOut,
    WeatherForecastOut,
    WeatherOverviewSummaryOut,
)

router = APIRouter(prefix="/rainfall", tags=["rainfall"])

_SOURCE_NAME = "CHIRPS V3 Daily SAT (±5,5 km, agregasi harian UTC — Estimasi Satelit)"
_RESERVOIR_NOTICE = (
    "CHIRPS adalah estimasi curah hujan berbasis satelit (bukan penakar hujan BMKG). "
    "Hujan di hulu DAS Citarum dimoderasi kaskade waduk Saguling–Cirata–Jatiluhur sehingga "
    "tidak berbanding lurus secara langsung dengan genangan di hilir Kabupaten Karawang."
)
_ROLE_LABELS: dict[str, str] = {
    "upstream": "Hulu DAS Citarum",
    "reservoir_zone": "Zona Waduk (Saguling–Cirata–Jatiluhur)",
    "downstream": "Hilir DAS Citarum & Cibeet",
    "local": "DAS Lokal Karawang",
}
_ROLE_ORDER: dict[str, int] = {
    "upstream": 1,
    "reservoir_zone": 2,
    "downstream": 3,
    "local": 4,
}


def _classify_7d_intensity(mm_7d: float | None) -> str:
    if mm_7d is None or mm_7d < 2.0:
        return "dry"
    if mm_7d < 20.0:
        return "light"
    if mm_7d < 70.0:
        return "moderate"
    if mm_7d < 150.0:
        return "heavy"
    return "very_heavy"


def _archive_bounds(db: Session) -> tuple[date | None, date | None]:
    row = (
        db.execute(
            text(
                """
                SELECT
                    MIN(period_start)::date AS min_d,
                    MAX(period_start)::date AS max_d
                FROM public.rainfall_observations
                WHERE aggregation = 'daily' AND statistic = 'mean'
                """
            )
        )
        .mappings()
        .first()
    )
    if not row or row["min_d"] is None or row["max_d"] is None:
        return None, None
    return row["min_d"], row["max_d"]


@router.get("/zones", response_model=None)
def list_rainfall_zones(
    request: Request,
    zone_kind: Literal["all", "hydrological_unit", "administrative_area"] = Query(default="all"),
    reference_date: date | None = Query(default=None),
    format: Literal["json", "geojson"] = Query(default="json"),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[RainfallZonesListOut] | dict[str, Any]:
    """List CHIRPS sub-basin & district zones with latest day and rolling 3/7/30d totals."""
    min_d, max_d = _archive_bounds(db)
    ref_d = reference_date or max_d
    region_code = request.app.state.region_config.code

    ref_ts = (
        datetime(ref_d.year, ref_d.month, ref_d.day, tzinfo=UTC)
        if ref_d is not None
        else datetime.now(UTC)
    )

    subbasins: list[RainfallZoneSummaryOut] = []
    districts: list[RainfallZoneSummaryOut] = []
    geojson_features: list[dict[str, Any]] = []

    if zone_kind in {"all", "hydrological_unit"}:
        rows = (
            db.execute(
                text(
                    """
                    WITH obs AS (
                        SELECT
                            hydrological_unit_id,
                            MAX(period_start) FILTER (WHERE period_start <= :ref_ts) AS latest_ts,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start = :ref_ts
                            ), 0.0) AS day_mm,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start > :ref_ts - INTERVAL '3 days'
                                  AND period_start <= :ref_ts
                            ), 0.0) AS r3_mm,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start > :ref_ts - INTERVAL '7 days'
                                  AND period_start <= :ref_ts
                            ), 0.0) AS r7_mm,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start > :ref_ts - INTERVAL '30 days'
                                  AND period_start <= :ref_ts
                            ), 0.0) AS r30_mm
                        FROM public.rainfall_observations
                        WHERE hydrological_unit_id IS NOT NULL
                          AND aggregation = 'daily'
                          AND statistic = 'mean'
                          AND period_start > :ref_ts - INTERVAL '31 days'
                          AND period_start <= :ref_ts
                        GROUP BY hydrological_unit_id
                    )
                    SELECT
                        hu.id,
                        hu.code,
                        hu.name,
                        hu.role,
                        obs.latest_ts,
                        obs.day_mm,
                        obs.r3_mm,
                        obs.r7_mm,
                        obs.r30_mm,
                        ARRAY[
                            ST_XMin(hu.geom), ST_YMin(hu.geom),
                            ST_XMax(hu.geom), ST_YMax(hu.geom)
                        ] AS bbox,
                        CASE WHEN :want_geojson
                             THEN ST_AsGeoJSON(ST_SimplifyPreserveTopology(hu.geom, 0.001), 5)
                             ELSE NULL END AS geom_json
                    FROM public.hydrological_units hu
                    JOIN public.regions r ON r.id = hu.region_id
                    LEFT JOIN obs ON obs.hydrological_unit_id = hu.id
                    WHERE r.code = :region_code
                      AND hu.is_current = true
                    ORDER BY hu.role ASC, hu.code ASC
                    """
                ),
                {
                    "region_code": region_code,
                    "ref_ts": ref_ts,
                    "want_geojson": format == "geojson",
                },
            )
            .mappings()
            .all()
        )
        for r in rows:
            r7 = round(float(r["r7_mm"]), 2) if r["latest_ts"] is not None else None
            intensity = _classify_7d_intensity(r7)
            item = RainfallZoneSummaryOut(
                zone_id=str(r["id"]),
                zone_code=str(r["code"]),
                zone_name=str(r["name"]),
                zone_kind="hydrological_unit",
                role=r["role"],
                role_label=_ROLE_LABELS.get(str(r["role"] or ""), "Sub-DAS"),
                latest_date=r["latest_ts"].strftime("%Y-%m-%d") if r["latest_ts"] else None,
                latest_day_mm=round(float(r["day_mm"]), 2) if r["latest_ts"] else None,
                rolling_3d_mm=round(float(r["r3_mm"]), 2) if r["latest_ts"] else None,
                rolling_7d_mm=r7,
                rolling_30d_mm=round(float(r["r30_mm"]), 2) if r["latest_ts"] else None,
                intensity_class=intensity,
                bbox=[round(float(v), 5) for v in r["bbox"]] if r["bbox"] else None,
            )
            subbasins.append(item)
            if format == "geojson" and r["geom_json"]:
                geojson_features.append(
                    {
                        "type": "Feature",
                        "id": item.zone_id,
                        "properties": {
                            "zone_id": item.zone_id,
                            "zone_code": item.zone_code,
                            "name": item.zone_name,
                            "role": item.role_label,
                            "latest_date": item.latest_date,
                            "latest_day_mm": item.latest_day_mm,
                            "rolling_7d_mm": item.rolling_7d_mm,
                            "rolling_30d_mm": item.rolling_30d_mm,
                            "intensity_class": item.intensity_class,
                            "data_origin": "satellite_estimate",
                        },
                        "geometry": json.loads(r["geom_json"]),
                    }
                )

        subbasins.sort(key=lambda z: (_ROLE_ORDER.get(z.role or "", 99), z.zone_name))

    if zone_kind in {"all", "administrative_area"}:
        rows = (
            db.execute(
                text(
                    """
                    WITH obs AS (
                        SELECT
                            admin_area_id,
                            MAX(period_start) FILTER (WHERE period_start <= :ref_ts) AS latest_ts,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start = :ref_ts
                            ), 0.0) AS day_mm,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start > :ref_ts - INTERVAL '3 days'
                                  AND period_start <= :ref_ts
                            ), 0.0) AS r3_mm,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start > :ref_ts - INTERVAL '7 days'
                                  AND period_start <= :ref_ts
                            ), 0.0) AS r7_mm,
                            COALESCE(SUM(value_mm) FILTER (
                                WHERE period_start > :ref_ts - INTERVAL '30 days'
                                  AND period_start <= :ref_ts
                            ), 0.0) AS r30_mm
                        FROM public.rainfall_observations
                        WHERE admin_area_id IS NOT NULL
                          AND aggregation = 'daily'
                          AND statistic = 'mean'
                          AND period_start > :ref_ts - INTERVAL '31 days'
                          AND period_start <= :ref_ts
                        GROUP BY admin_area_id
                    )
                    SELECT
                        a.id,
                        a.code,
                        a.name,
                        obs.latest_ts,
                        obs.day_mm,
                        obs.r3_mm,
                        obs.r7_mm,
                        obs.r30_mm,
                        ARRAY[
                            ST_XMin(a.geom), ST_YMin(a.geom),
                            ST_XMax(a.geom), ST_YMax(a.geom)
                        ] AS bbox,
                        CASE WHEN :want_geojson
                             THEN ST_AsGeoJSON(COALESCE(a.geom_display, a.geom), 5)
                             ELSE NULL END AS geom_json
                    FROM public.administrative_areas a
                    JOIN public.regions r ON r.id = a.region_id
                    LEFT JOIN obs ON obs.admin_area_id = a.id
                    WHERE r.code = :region_code
                      AND a.level = 'district'
                      AND a.is_current = true
                    ORDER BY a.name ASC
                    """
                ),
                {
                    "region_code": region_code,
                    "ref_ts": ref_ts,
                    "want_geojson": format == "geojson",
                },
            )
            .mappings()
            .all()
        )
        for r in rows:
            r7 = round(float(r["r7_mm"]), 2) if r["latest_ts"] is not None else None
            intensity = _classify_7d_intensity(r7)
            item = RainfallZoneSummaryOut(
                zone_id=str(r["id"]),
                zone_code=str(r["code"]),
                zone_name=str(r["name"]),
                zone_kind="administrative_area",
                role="district",
                role_label="Kecamatan Karawang",
                latest_date=r["latest_ts"].strftime("%Y-%m-%d") if r["latest_ts"] else None,
                latest_day_mm=round(float(r["day_mm"]), 2) if r["latest_ts"] else None,
                rolling_3d_mm=round(float(r["r3_mm"]), 2) if r["latest_ts"] else None,
                rolling_7d_mm=r7,
                rolling_30d_mm=round(float(r["r30_mm"]), 2) if r["latest_ts"] else None,
                intensity_class=intensity,
                bbox=[round(float(v), 5) for v in r["bbox"]] if r["bbox"] else None,
            )
            districts.append(item)
            if format == "geojson" and r["geom_json"]:
                geojson_features.append(
                    {
                        "type": "Feature",
                        "id": item.zone_id,
                        "properties": {
                            "zone_id": item.zone_id,
                            "zone_code": item.zone_code,
                            "name": item.zone_name,
                            "role": item.role_label,
                            "latest_date": item.latest_date,
                            "latest_day_mm": item.latest_day_mm,
                            "rolling_7d_mm": item.rolling_7d_mm,
                            "rolling_30d_mm": item.rolling_30d_mm,
                            "intensity_class": item.intensity_class,
                            "data_origin": "satellite_estimate",
                        },
                        "geometry": json.loads(r["geom_json"]),
                    }
                )

    if format == "geojson":
        return {"type": "FeatureCollection", "features": geojson_features}

    return ApiResponse(
        data=RainfallZonesListOut(
            source_name=_SOURCE_NAME,
            aggregation_tz="UTC",
            archive_start=min_d.isoformat() if min_d else None,
            archive_end=max_d.isoformat() if max_d else None,
            reservoir_notice=_RESERVOIR_NOTICE,
            subbasins=subbasins,
            districts=districts,
        )
    )


@router.get("/timeseries", response_model=ApiResponse[RainfallTimeseriesOut])
def get_rainfall_timeseries(
    zone_kind: Literal["hydrological_unit", "administrative_area"] = Query(...),
    zone_id: UUID = Query(...),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    days: int = Query(default=90, ge=7, le=5000),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[RainfallTimeseriesOut]:
    """Return daily CHIRPS values and exact calendar-window rolling 3/7/30-day accumulations."""
    if zone_kind == "hydrological_unit":
        zone_row = (
            db.execute(
                text(
                    "SELECT id, code, name, role FROM public.hydrological_units "
                    "WHERE id = :zid AND is_current = true"
                ),
                {"zid": str(zone_id)},
            )
            .mappings()
            .first()
        )
        zone_col = "hydrological_unit_id"
    else:
        zone_row = (
            db.execute(
                text(
                    "SELECT id, code, name, 'district'::text AS role "
                    "FROM public.administrative_areas WHERE id = :zid AND is_current = true"
                ),
                {"zid": str(zone_id)},
            )
            .mappings()
            .first()
        )
        zone_col = "admin_area_id"

    if zone_row is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Zona curah hujan '{zone_id}' tidak ditemukan.",
            error_code="rainfall-zone-not-found",
        )

    min_d, max_d = _archive_bounds(db)
    resolved_end = end_date or max_d
    resolved_start = start_date or (
        (resolved_end - timedelta(days=days - 1)) if resolved_end is not None else None
    )
    if min_d is not None and resolved_start is not None and resolved_start < min_d:
        resolved_start = min_d

    series: list[RainfallPointOut] = []
    if resolved_start is not None and resolved_end is not None:
        # Look back 30 calendar days before start_date so rolling 30d window is exact on day 1!
        lookback_ts = datetime(
            resolved_start.year, resolved_start.month, resolved_start.day, tzinfo=UTC
        ) - timedelta(days=30)
        start_ts = datetime(
            resolved_start.year, resolved_start.month, resolved_start.day, tzinfo=UTC
        )
        end_ts = datetime(resolved_end.year, resolved_end.month, resolved_end.day, tzinfo=UTC)

        rows = (
            db.execute(
                text(
                    f"""
                    WITH daily_pivot AS (
                        SELECT
                            period_start,
                            MAX(value_mm) FILTER (WHERE statistic = 'mean') AS mean_mm,
                            MAX(value_mm) FILTER (WHERE statistic = 'max') AS max_mm,
                            MAX(value_mm) FILTER (WHERE statistic = 'min') AS min_mm
                        FROM public.rainfall_observations
                        WHERE {zone_col} = :zid
                          AND aggregation = 'daily'
                          AND period_start >= :lookback_ts
                          AND period_start <= :end_ts
                        GROUP BY period_start
                    ),
                    windowed AS (
                        SELECT
                            period_start,
                            COALESCE(mean_mm, 0.0) AS mean_mm,
                            max_mm,
                            min_mm,
                            SUM(COALESCE(mean_mm, 0.0)) OVER (
                                ORDER BY period_start
                                RANGE BETWEEN INTERVAL '2 days' PRECEDING AND CURRENT ROW
                            ) AS r3_mm,
                            SUM(COALESCE(mean_mm, 0.0)) OVER (
                                ORDER BY period_start
                                RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW
                            ) AS r7_mm,
                            SUM(COALESCE(mean_mm, 0.0)) OVER (
                                ORDER BY period_start
                                RANGE BETWEEN INTERVAL '29 days' PRECEDING AND CURRENT ROW
                            ) AS r30_mm
                        FROM daily_pivot
                    )
                    SELECT period_start, mean_mm, max_mm, min_mm, r3_mm, r7_mm, r30_mm
                    FROM windowed
                    WHERE period_start >= :start_ts
                    ORDER BY period_start ASC
                    """
                ),
                {
                    "zid": str(zone_id),
                    "lookback_ts": lookback_ts,
                    "start_ts": start_ts,
                    "end_ts": end_ts,
                },
            )
            .mappings()
            .all()
        )
        for row in rows:
            series.append(
                RainfallPointOut(
                    date=row["period_start"].strftime("%Y-%m-%d"),
                    mean_mm=round(float(row["mean_mm"]), 2),
                    max_mm=round(float(row["max_mm"]), 2) if row["max_mm"] is not None else None,
                    min_mm=round(float(row["min_mm"]), 2) if row["min_mm"] is not None else None,
                    rolling_3d_mm=round(float(row["r3_mm"]), 2),
                    rolling_7d_mm=round(float(row["r7_mm"]), 2),
                    rolling_30d_mm=round(float(row["r30_mm"]), 2),
                )
            )

    total_mm = round(sum(p.mean_mm for p in series), 2)
    max_pt = max(series, key=lambda p: p.mean_mm) if series else None
    stats = RainfallStatsOut(
        days_count=len(series),
        total_mm=total_mm,
        mean_daily_mm=round(total_mm / len(series), 2) if series else 0.0,
        max_daily_mm=max_pt.mean_mm if max_pt else 0.0,
        max_daily_date=max_pt.date if max_pt else None,
        rainy_days_ge_1mm=sum(1 for p in series if p.mean_mm >= 1.0),
        heavy_rain_days_ge_50mm=sum(1 for p in series if p.mean_mm >= 50.0),
    )

    role_val = str(zone_row["role"] or "")
    role_label = (
        _ROLE_LABELS.get(role_val, "Sub-DAS")
        if zone_kind == "hydrological_unit"
        else "Kecamatan Karawang"
    )
    return ApiResponse(
        data=RainfallTimeseriesOut(
            zone_id=str(zone_row["id"]),
            zone_code=str(zone_row["code"]),
            zone_name=str(zone_row["name"]),
            zone_kind=zone_kind,
            role=role_val or None,
            role_label=role_label,
            source_name=_SOURCE_NAME,
            aggregation_tz="UTC",
            start_date=resolved_start.isoformat() if resolved_start else None,
            end_date=resolved_end.isoformat() if resolved_end else None,
            reservoir_notice=_RESERVOIR_NOTICE,
            stats=stats,
            series=series,
        )
    )


@router.get("/compare", response_model=ApiResponse[RainfallCompareOut])
def compare_subbasin_roles(
    request: Request,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    days: int = Query(default=60, ge=7, le=5000),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[RainfallCompareOut]:
    """Compare daily rainfall averages across Upstream, Reservoir Zone, Downstream, and Local."""
    min_d, max_d = _archive_bounds(db)
    resolved_end = end_date or max_d
    resolved_start = start_date or (
        (resolved_end - timedelta(days=days - 1)) if resolved_end is not None else None
    )
    if min_d is not None and resolved_start is not None and resolved_start < min_d:
        resolved_start = min_d
    region_code = request.app.state.region_config.code

    groups: list[RainfallRoleCompareSeriesOut] = []
    if resolved_start is not None and resolved_end is not None:
        start_ts = datetime(
            resolved_start.year, resolved_start.month, resolved_start.day, tzinfo=UTC
        )
        end_ts = datetime(resolved_end.year, resolved_end.month, resolved_end.day, tzinfo=UTC)
        rows = (
            db.execute(
                text(
                    """
                    SELECT
                        COALESCE(hu.role, 'local') AS role,
                        ro.period_start,
                        COUNT(DISTINCT hu.id)::int AS zone_count,
                        AVG(ro.value_mm) AS avg_mm
                    FROM public.rainfall_observations ro
                    JOIN public.hydrological_units hu ON hu.id = ro.hydrological_unit_id
                    JOIN public.regions r ON r.id = hu.region_id
                    WHERE r.code = :region_code
                      AND ro.aggregation = 'daily'
                      AND ro.statistic = 'mean'
                      AND ro.period_start >= :start_ts
                      AND ro.period_start <= :end_ts
                    GROUP BY COALESCE(hu.role, 'local'), ro.period_start
                    ORDER BY role ASC, ro.period_start ASC
                    """
                ),
                {"region_code": region_code, "start_ts": start_ts, "end_ts": end_ts},
            )
            .mappings()
            .all()
        )

        by_role: dict[str, dict[str, Any]] = {}
        for row in rows:
            role_key = str(row["role"])
            bucket = by_role.setdefault(
                role_key,
                {
                    "zone_count": int(row["zone_count"]),
                    "daily": [],
                    "total_mm": 0.0,
                    "max_daily_mm": 0.0,
                },
            )
            mm = round(float(row["avg_mm"]), 2)
            bucket["daily"].append(
                {"date": row["period_start"].strftime("%Y-%m-%d"), "mean_mm": mm}
            )
            bucket["total_mm"] = round(bucket["total_mm"] + mm, 2)
            if mm > bucket["max_daily_mm"]:
                bucket["max_daily_mm"] = mm

        for role_key in sorted(by_role.keys(), key=lambda k: _ROLE_ORDER.get(k, 99)):
            b = by_role[role_key]
            groups.append(
                RainfallRoleCompareSeriesOut(
                    role=role_key,
                    role_label=_ROLE_LABELS.get(role_key, role_key),
                    zone_count=b["zone_count"],
                    total_mm=b["total_mm"],
                    max_daily_mm=b["max_daily_mm"],
                    daily=b["daily"],
                )
            )

    return ApiResponse(
        data=RainfallCompareOut(
            aggregation_tz="UTC",
            start_date=resolved_start.isoformat() if resolved_start else None,
            end_date=resolved_end.isoformat() if resolved_end else None,
            reservoir_notice=_RESERVOIR_NOTICE,
            groups=groups,
        )
    )


@router.get("/forecast", response_model=ApiResponse[WeatherForecastOut])
def get_rainfall_weather_forecast(
    station: str = Query(default="karawang_barat"),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
) -> ApiResponse[WeatherForecastOut]:
    """Return 7-day hourly/daily weather & rainfall forecast (BMKG Public API + Open-Meteo)."""
    return ApiResponse(data=get_weather_forecast(station))


@router.get("/forecast/summary", response_model=ApiResponse[WeatherOverviewSummaryOut])
def get_rainfall_weather_summary(
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
) -> ApiResponse[WeatherOverviewSummaryOut]:
    """Return compact downstream (Karawang) vs upstream (Bandung) 24h weather summary."""
    return ApiResponse(data=get_weather_overview_summary())
