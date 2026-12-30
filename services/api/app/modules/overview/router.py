"""Router for GET /api/v1/overview (live P4 PostGIS data + honest unavailable fallbacks)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.region_config import RegionConfig
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.overview.schemas import (
    OverviewFreshness,
    OverviewIndicator,
    OverviewOut,
    OverviewPendingReviews,
    OverviewRegionRef,
    OverviewTopVillages,
    OverviewVillageRankItem,
)

router = APIRouter(tags=["overview"])


@router.get("/overview", response_model=ApiResponse[OverviewOut])
def get_overview(
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[OverviewOut]:
    """Return overview with live Karawang hotspots, exposure, CHIRPS, and honest fallbacks."""
    region: RegionConfig = request.app.state.region_config
    settings: Settings = request.app.state.settings

    available_datasets = 0
    last_updated_iso: str | None = None

    hs_total_in_region = 0
    hs_confirmed_non_crop = 0
    hs_sat_non_crop = 0
    hs_cropland_active = 0
    hs_aquaculture_active = 0
    hs_pending_non_crop = 0
    hs_pending_all = 0
    hs_period_label: str | None = None
    hs_updated_iso: str | None = None

    exp_available = False
    exp_buildings_sm: int | None = None
    exp_updated_iso: str | None = None

    rain_available = False
    rain_latest_7d_max: float | None = None
    rain_latest_date_str: str | None = None

    events_count = 0
    events_updated_iso: str | None = None

    top_villages_items: list[OverviewVillageRankItem] = []

    if isinstance(request.app.state.db_engine, Engine):
        try:
            ds_row = (
                db.execute(
                    text(
                        """
                        SELECT
                            COUNT(*) FILTER (
                                WHERE status IN ('available', 'stale') AND is_demo = false
                            ) AS available_count,
                            MAX(COALESCE(last_processed_at, updated_at)) FILTER (
                                WHERE status IN ('available', 'stale') AND is_demo = false
                            ) AS last_updated
                        FROM public.datasets
                        """
                    )
                )
                .mappings()
                .first()
            )
            if ds_row is not None:
                available_datasets = int(ds_row["available_count"] or 0)
                last_dt = ds_row["last_updated"]
                if isinstance(last_dt, datetime):
                    last_updated_iso = last_dt.isoformat()

            # 1. Hotspots summary inside Karawang (separating settlement/mixed from pure cropland)
            hs_row = (
                db.execute(
                    text(
                        """
                        SELECT
                            COUNT(*) AS total_in_region,
                            COUNT(*) FILTER (
                                WHERE review_status != 'rejected'
                                  AND evidence_class = 'confirmed'
                            ) AS confirmed_sm,
                            COUNT(*) FILTER (
                                WHERE review_status != 'rejected'
                                  AND land_context NOT IN ('cropland', 'aquaculture')
                                  AND evidence_class = 'satellite_indicated'
                            ) AS sat_sm,
                            COUNT(*) FILTER (
                                WHERE review_status != 'rejected'
                                  AND land_context = 'cropland'
                                  AND evidence_class != 'confirmed'
                            ) AS cropland_active,
                            COUNT(*) FILTER (
                                WHERE review_status != 'rejected'
                                  AND land_context = 'aquaculture'
                                  AND evidence_class != 'confirmed'
                            ) AS aquaculture_active,
                            COUNT(*) FILTER (
                                WHERE review_status IN ('unreviewed', 'under_review')
                                  AND (
                                      land_context NOT IN ('cropland', 'aquaculture')
                                      OR evidence_class = 'confirmed'
                                  )
                            ) AS pending_sm,
                            COUNT(*) FILTER (
                                WHERE review_status IN ('unreviewed', 'under_review')
                            ) AS pending_all,
                            MIN(h.first_detected_at) AS min_first,
                            MAX(h.last_detected_at) AS max_last,
                            MAX(h.updated_at) AS max_upd
                        FROM public.inundation_hotspots h
                        JOIN public.regions r ON r.id = h.region_id
                        WHERE r.code = :region_code
                          AND h.is_current = true
                          AND h.within_region = true
                        """
                    ),
                    {"region_code": region.code},
                )
                .mappings()
                .first()
            )
            if hs_row is not None and int(hs_row["total_in_region"] or 0) > 0:
                hs_total_in_region = int(hs_row["total_in_region"])
                hs_confirmed_non_crop = int(hs_row["confirmed_sm"] or 0)
                hs_sat_non_crop = int(hs_row["sat_sm"] or 0)
                hs_cropland_active = int(hs_row["cropland_active"] or 0)
                hs_aquaculture_active = int(hs_row["aquaculture_active"] or 0)
                hs_pending_non_crop = int(hs_row["pending_sm"] or 0)
                hs_pending_all = int(hs_row["pending_all"] or 0)
                if hs_row["min_first"] and hs_row["max_last"]:
                    hs_period_label = (
                        f"{hs_row['min_first'].strftime('%Y-%m')} s.d. "
                        f"{hs_row['max_last'].strftime('%Y-%m')}"
                    )
                if isinstance(hs_row["max_upd"], datetime):
                    hs_updated_iso = hs_row["max_upd"].isoformat()

            # 2. Exposure summary (settlement_and_mixed AOI total)
            exp_row = (
                db.execute(
                    text(
                        """
                        SELECT er.value, ar.created_at
                        FROM public.exposure_results er
                        JOIN public.analysis_runs ar ON ar.id = er.analysis_run_id
                        JOIN public.regions r ON r.id = ar.region_id
                        WHERE r.code = :region_code
                          AND ar.analysis_type = 'exposure'
                          AND ar.status = 'completed'
                          AND er.admin_area_id IS NULL
                          AND er.land_scope = 'settlement_and_mixed'
                          AND er.exposure_type = 'buildings'
                        ORDER BY ar.created_at DESC
                        LIMIT 1
                        """
                    ),
                    {"region_code": region.code},
                )
                .mappings()
                .first()
            )
            if exp_row is not None:
                exp_available = True
                exp_buildings_sm = int(round(float(exp_row["value"] or 0.0)))
                if isinstance(exp_row["created_at"], datetime):
                    exp_updated_iso = exp_row["created_at"].isoformat()

            # 3. CHIRPS latest 7-day peak across Citarum & local sub-basins
            rain_row = (
                db.execute(
                    text(
                        """
                        WITH max_d AS (
                            SELECT MAX(period_start) AS latest_ts
                            FROM public.rainfall_observations
                            WHERE hydrological_unit_id IS NOT NULL
                              AND aggregation = 'daily'
                              AND statistic = 'mean'
                        ),
                        per_zone AS (
                            SELECT
                                ro.hydrological_unit_id,
                                SUM(ro.value_mm) AS sum_7d
                            FROM public.rainfall_observations ro
                            CROSS JOIN max_d
                            WHERE max_d.latest_ts IS NOT NULL
                              AND ro.hydrological_unit_id IS NOT NULL
                              AND ro.aggregation = 'daily'
                              AND ro.statistic = 'mean'
                              AND ro.period_start > max_d.latest_ts - INTERVAL '7 days'
                              AND ro.period_start <= max_d.latest_ts
                            GROUP BY ro.hydrological_unit_id
                        )
                        SELECT
                            (SELECT latest_ts FROM max_d) AS latest_ts,
                            MAX(sum_7d) AS peak_7d_mm
                        FROM per_zone
                        """
                    )
                )
                .mappings()
                .first()
            )
            if rain_row is not None and rain_row["latest_ts"] is not None:
                rain_available = True
                rain_latest_7d_max = round(float(rain_row["peak_7d_mm"] or 0.0), 1)
                rain_latest_date_str = rain_row["latest_ts"].strftime("%Y-%m-%d")

            # 4. Flood events count
            ev_row = (
                db.execute(
                    text(
                        """
                        SELECT
                            COUNT(*) FILTER (WHERE fe.verification_status != 'rejected') AS cnt,
                            MAX(fe.updated_at) AS max_upd
                        FROM public.flood_events fe
                        JOIN public.regions r ON r.id = fe.region_id
                        WHERE r.code = :region_code
                          AND fe.is_demo = false
                        """
                    ),
                    {"region_code": region.code},
                )
                .mappings()
                .first()
            )
            if ev_row is not None:
                events_count = int(ev_row["cnt"] or 0)
                if isinstance(ev_row["max_upd"], datetime):
                    events_updated_iso = ev_row["max_upd"].isoformat()

            # 5. Top 5 villages (E1 settlement/mixed + verified E2 BPBD balanced per FR-10)
            if hs_total_in_region > 0 or events_count > 0:
                v_rows = (
                    db.execute(
                        text(
                            """
                            WITH latest_exp_run AS (
                                SELECT ar.id
                                FROM public.analysis_runs ar
                                JOIN public.regions r ON r.id = ar.region_id
                                WHERE r.code = :region_code
                                  AND ar.analysis_type = 'exposure'
                                  AND ar.status = 'completed'
                                ORDER BY ar.created_at DESC
                                LIMIT 1
                            ),
                            hs AS (
                                SELECT
                                    ha.admin_area_id,
                                    COUNT(DISTINCT h.id)::int AS hotspot_count,
                                    COALESCE(SUM(ha.overlap_m2), 0.0) AS hotspot_area_m2
                                FROM public.inundation_hotspot_areas ha
                                JOIN public.inundation_hotspots h ON h.id = ha.hotspot_id
                                JOIN public.regions r ON r.id = h.region_id
                                WHERE r.code = :region_code
                                  AND h.is_current = true
                                  AND h.within_region = true
                                  AND h.review_status != 'rejected'
                                  AND (
                                      h.land_context NOT IN ('cropland', 'aquaculture')
                                      OR h.evidence_class = 'confirmed'
                                  )
                                GROUP BY ha.admin_area_id
                            ),
                            ev AS (
                                SELECT
                                    fea.admin_area_id,
                                    COUNT(DISTINCT fe.id)::int AS verified_event_count
                                FROM public.flood_event_areas fea
                                JOIN public.flood_events fe ON fe.id = fea.flood_event_id
                                JOIN public.regions r ON r.id = fe.region_id
                                WHERE r.code = :region_code
                                  AND fe.is_demo = false
                                  AND fe.verification_status = 'verified'
                                GROUP BY fea.admin_area_id
                            ),
                            combined AS (
                                SELECT
                                    COALESCE(hs.admin_area_id, ev.admin_area_id) AS admin_area_id,
                                    COALESCE(hs.hotspot_count, 0)::int AS hotspot_count,
                                    COALESCE(hs.hotspot_area_m2, 0.0) AS hotspot_area_m2,
                                    COALESCE(ev.verified_event_count, 0)::int
                                        AS verified_event_count
                                FROM hs
                                FULL OUTER JOIN ev ON ev.admin_area_id = hs.admin_area_id
                            )
                            SELECT
                                v.id AS area_id,
                                v.name AS village_name,
                                COALESCE(d.name, '-') AS district_name,
                                c.hotspot_count,
                                c.hotspot_area_m2,
                                c.verified_event_count,
                                er_bldg.value AS exp_bldg,
                                er_pop.value AS exp_pop,
                                er_fac.value AS exp_fac,
                                ARRAY[
                                    ST_XMin(v.geom), ST_YMin(v.geom),
                                    ST_XMax(v.geom), ST_YMax(v.geom)
                                ] AS bbox
                            FROM combined c
                            JOIN public.administrative_areas v ON v.id = c.admin_area_id
                            LEFT JOIN public.administrative_areas d ON d.id = v.parent_id
                            LEFT JOIN public.exposure_results er_bldg
                              ON er_bldg.analysis_run_id = (SELECT id FROM latest_exp_run)
                             AND er_bldg.admin_area_id = v.id
                             AND er_bldg.land_scope = 'settlement_and_mixed'
                             AND er_bldg.exposure_type = 'buildings'
                            LEFT JOIN public.exposure_results er_pop
                              ON er_pop.analysis_run_id = (SELECT id FROM latest_exp_run)
                             AND er_pop.admin_area_id = v.id
                             AND er_pop.land_scope = 'settlement_and_mixed'
                             AND er_pop.exposure_type = 'population'
                            LEFT JOIN public.exposure_results er_fac
                              ON er_fac.analysis_run_id = (SELECT id FROM latest_exp_run)
                             AND er_fac.admin_area_id = v.id
                             AND er_fac.land_scope = 'settlement_and_mixed'
                             AND er_fac.exposure_type = 'facilities'
                            WHERE v.level = 'village' AND v.is_current = true
                            ORDER BY
                                COALESCE(er_bldg.value, 0) DESC,
                                c.verified_event_count DESC,
                                c.hotspot_area_m2 DESC
                            LIMIT 5
                            """
                        ),
                        {"region_code": region.code},
                    )
                    .mappings()
                    .all()
                )
                for vr in v_rows:
                    hs_cnt = int(vr["hotspot_count"])
                    ev_cnt = int(vr["verified_event_count"])
                    v_profile: Literal["e1_and_e2", "e1_only", "e2_reported_only"] = (
                        "e1_and_e2"
                        if hs_cnt > 0 and ev_cnt > 0
                        else "e2_reported_only"
                        if ev_cnt > 0
                        else "e1_only"
                    )
                    top_villages_items.append(
                        OverviewVillageRankItem(
                            area_id=str(vr["area_id"]),
                            village_name=str(vr["village_name"]),
                            district_name=str(vr["district_name"]),
                            hotspot_count=hs_cnt,
                            hotspot_area_ha=round(float(vr["hotspot_area_m2"]) / 10000.0, 2),
                            verified_event_count=ev_cnt,
                            evidence_profile=v_profile,
                            exposed_buildings=(
                                int(round(float(vr["exp_bldg"])))
                                if vr["exp_bldg"] is not None
                                else None
                            ),
                            exposed_population=(
                                round(float(vr["exp_pop"]), 1)
                                if vr["exp_pop"] is not None
                                else None
                            ),
                            exposed_facilities=(
                                int(round(float(vr["exp_fac"])))
                                if vr["exp_fac"] is not None
                                else None
                            ),
                            bbox=[round(float(v), 5) for v in vr["bbox"]] if vr["bbox"] else None,
                        )
                    )
        except SQLAlchemyError:
            db.rollback()

    freshness_status: Literal["available", "stale", "unavailable"] = (
        "available" if available_datasets > 0 else "unavailable"
    )
    freshness_note = (
        f"{available_datasets} dataset prototype telah diimpor dan tercatat QA di PostGIS."
        if available_datasets > 0
        else "Belum ada dataset terimpor ke PostGIS."
    )

    indicators = [
        OverviewIndicator(
            key="hotspots_confirmed",
            label="Titik Rawan Terkonfirmasi",
            status="available" if hs_total_in_region > 0 else "unavailable",
            value=hs_confirmed_non_crop if hs_total_in_region > 0 else None,
            unit="lokasi",
            period=hs_period_label,
            source="Terverifikasi E1+E2 (BPBD) / review analis",
            data_origin="processed" if hs_total_in_region > 0 else None,
            prototype_source=True,
            updated_at=hs_updated_iso,
            unavailable_reason=(
                None if hs_total_in_region > 0 else "Menunggu impor titik rawan Sentinel-1 (PD-08)."
            ),
        ),
        OverviewIndicator(
            key="hotspots_satellite_indicated",
            label="Terindikasi Satelit (Permukiman/Campuran)",
            status="available" if hs_total_in_region > 0 else "unavailable",
            value=hs_sat_non_crop if hs_total_in_region > 0 else None,
            unit="lokasi",
            period=hs_period_label,
            source=(
                f"Sentinel-1 E1 (+ {hs_cropland_active:,} sawah, "
                f"{hs_aquaculture_active:,} tambak terpisah)"
                if hs_total_in_region > 0
                else None
            ),
            data_origin="processed" if hs_total_in_region > 0 else None,
            prototype_source=True,
            updated_at=hs_updated_iso,
            unavailable_reason=(
                None if hs_total_in_region > 0 else "Menunggu impor kandidat titik rawan (N5)."
            ),
        ),
        OverviewIndicator(
            key="exposure_buildings",
            label="Estimasi Bangunan di Titik Rawan",
            status="available" if exp_available else "unavailable",
            value=exp_buildings_sm if exp_available else None,
            unit="bangunan",
            period="Permukiman & Campuran (ST_Union)",
            source="Open Buildings v3 (perkiraan non-resmi)",
            data_origin="modeled" if exp_available else None,
            prototype_source=True,
            updated_at=exp_updated_iso,
            unavailable_reason=(
                None
                if exp_available
                else "Menunggu impor Open Buildings (PD-11) & perhitungan paparan EPSG:32748."
            ),
        ),
        OverviewIndicator(
            key="rainfall_subbasin_latest",
            label="Puncak Hujan 7 Hari Sub-DAS Citarum",
            status="available" if rain_available else "unavailable",
            value=rain_latest_7d_max if rain_available else None,
            unit="mm/7h",
            period=f"s.d. {rain_latest_date_str} UTC" if rain_latest_date_str else None,
            source="CHIRPS V3 Daily SAT (~5,5 km)",
            data_origin="satellite_estimate" if rain_available else None,
            prototype_source=False,
            updated_at=last_updated_iso if rain_available else None,
            unavailable_reason=(
                None if rain_available else "Menunggu impor CSV harian CHIRPS (N3)."
            ),
        ),
        OverviewIndicator(
            key="flood_events_verified",
            label="Kejadian Banjir Tercatat",
            status="available" if events_count > 0 else "unavailable",
            value=events_count if events_count > 0 else None,
            unit="kejadian",
            period="Arsip & input analis" if events_count > 0 else None,
            source="BPBD Kab. Karawang / input manual analis" if events_count > 0 else None,
            data_origin="reported" if events_count > 0 else None,
            prototype_source=False,
            updated_at=events_updated_iso,
            unavailable_reason=(
                None
                if events_count > 0
                else (
                    "Belum ada catatan kejadian diimpor (PD-13) — analis dapat menambahkan "
                    "kejadian manual melalui halaman Titik Rawan Genangan."
                )
            ),
        ),
    ]

    return ApiResponse(
        data=OverviewOut(
            region=OverviewRegionRef(
                code=region.code,
                name=region.name,
                metric_epsg=region.metric_epsg,
                timezone=region.timezone,
            ),
            prototype_mode=settings.app_env != "production",
            prototype_notice=(
                "Mode Prototype Hibrida (v1-candidate, unvalidated): menggabungkan data resmi "
                "Pemkab Karawang, BIG, RTRW 2025, dan BPBD (batas 309 desa, DEMNAS BIG 8 m & "
                "HAND internal, 5.674 segmen sungai/irigasi/drainase, Sempadan Sungai K09B, "
                "konteks sawah/tambak, 301 kejadian banjir) dengan data satelit dan publik "
                "(Sentinel-1 Dual-Pol 10 m 2017-2025, CHIRPS V3 2017-2026, HydroBASINS, "
                "Open Buildings, WorldPop, dan pelengkap OSM). Tanpa angka kedalaman prediksi, "
                "lead time, atau probabilitas."
            ),
            freshness=OverviewFreshness(
                status=freshness_status,
                last_updated_at=last_updated_iso,
                available_datasets=available_datasets,
                total_planned_datasets=max(14, available_datasets),
                note=freshness_note,
            ),
            indicators=indicators,
            top_villages=OverviewTopVillages(
                status="available" if top_villages_items else "unavailable",
                items=top_villages_items,
                unavailable_reason=(
                    None
                    if top_villages_items
                    else (
                        "Peringkat desa membutuhkan batas desa (PD-01), titik rawan (PD-08), "
                        "dan estimasi paparan (PD-11/PD-12)."
                    )
                ),
            ),
            pending_reviews=OverviewPendingReviews(
                status="available" if hs_total_in_region > 0 else "unavailable",
                count=hs_pending_non_crop if hs_total_in_region > 0 else None,
                total_including_cropland=hs_pending_all if hs_total_in_region > 0 else None,
                unavailable_reason=(
                    None
                    if hs_total_in_region > 0
                    else "Antrean review aktif setelah kandidat titik rawan genangan diimpor."
                ),
            ),
        )
    )
