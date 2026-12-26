"""Router for /api/v1/hotspots: list, GeoJSON, summary, detail, review, and village ranking."""

from __future__ import annotations

import json
from typing import Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.responses import ApiResponse, PaginatedResponse, PaginationMeta
from app.modules.audit.service import record_audit_log
from app.modules.auth.dependencies import (
    require_csrf,
    require_internal_read_access,
    require_permission,
)
from app.modules.auth.permissions import Permission
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.events.service import _recompute_hotspot_evidence_state
from app.modules.hotspots.classifier import validate_review_transition
from app.modules.hotspots.models import InundationHotspot, InundationHotspotReview
from app.modules.hotspots.schemas import (
    EvidenceClass,
    HotspotAreaOverlapOut,
    HotspotDetailOut,
    HotspotEvidenceItemOut,
    HotspotExposedFacilityOut,
    HotspotExposureSummaryOut,
    HotspotListItemOut,
    HotspotReviewCreateIn,
    HotspotReviewCreateOut,
    HotspotReviewItemOut,
    HotspotSummaryOut,
    LandContext,
    ReviewStatus,
    VillageEvidenceProfile,
    VillageRankingItemOut,
)

router = APIRouter(prefix="/hotspots", tags=["hotspots"])


def _format_frequency_label(
    det_count: int | None, obs_count: int | None, freq_ratio: float | None
) -> str | None:
    if det_count is None or obs_count is None:
        return None
    pct = freq_ratio * 100.0 if freq_ratio is not None else (det_count / max(obs_count, 1)) * 100.0
    return f"Terdeteksi pada {det_count} dari {obs_count} akuisisi ({pct:.1f}%)"


def _parse_exposure_summary(raw: Any) -> HotspotExposureSummaryOut:
    if not isinstance(raw, dict) or not raw:
        return HotspotExposureSummaryOut()
    return HotspotExposureSummaryOut(
        buildings_count=(
            int(raw["buildings_count"]) if raw.get("buildings_count") is not None else None
        ),
        building_area_m2=(
            float(raw["building_area_m2"]) if raw.get("building_area_m2") is not None else None
        ),
        population_estimated=(
            float(raw["population_estimated"])
            if raw.get("population_estimated") is not None
            else None
        ),
        facilities_count=(
            int(raw["facilities_count"]) if raw.get("facilities_count") is not None else None
        ),
        facility_breakdown={
            str(k): int(v)
            for k, v in (raw.get("facility_breakdown") or {}).items()
            if v is not None
        },
        is_estimate=bool(raw.get("is_estimate", True)),
        source_note=str(
            raw.get("source_note")
            or "Perkiraan non-resmi: Open Buildings v3, WorldPop 100 m (2020), OSM."
        ),
    )


def _row_to_hotspot_item(row: Any) -> HotspotListItemOut:
    obs_c = int(row["observation_count"]) if row["observation_count"] is not None else None
    det_c = int(row["detection_count"]) if row["detection_count"] is not None else None
    freq_r = round(float(row["frequency_ratio"]), 4) if row["frequency_ratio"] is not None else None
    area_m2 = round(float(row["area_m2"]), 2)
    return HotspotListItemOut(
        id=str(row["id"]),
        hotspot_code=str(row["hotspot_code"]),
        evidence_class=cast(EvidenceClass, row["evidence_class"]),
        review_status=cast(ReviewStatus, row["review_status"]),
        land_context=cast(LandContext, row["land_context"]),
        within_region=bool(row["within_region"]),
        area_m2=area_m2,
        area_ha=round(area_m2 / 10000.0, 2),
        observation_count=obs_c,
        detection_count=det_c,
        frequency_ratio=freq_r,
        frequency_label=_format_frequency_label(det_c, obs_c, freq_r),
        first_detected_at=(
            row["first_detected_at"].isoformat() if row["first_detected_at"] else None
        ),
        last_detected_at=(row["last_detected_at"].isoformat() if row["last_detected_at"] else None),
        reported_event_count=int(row["reported_event_count"] or 0),
        primary_village=row["primary_village"],
        primary_district=row["primary_district"],
        centroid=[round(float(row["cx"]), 6), round(float(row["cy"]), 6)],
        bbox=[round(float(v), 6) for v in row["bbox"]],
        land_fractions={
            str(k): float(v) for k, v in (row["land_fractions"] or {}).items() if v is not None
        },
        physical_indicators=dict(row["physical_indicators"] or {}),
        exposure_summary=_parse_exposure_summary(row["exposure_summary"]),
        flags=list(row["flags"] or []),
        explanation=str(row["explanation"]),
    )


def _load_hotspot_detail(db: Session, hotspot_id: UUID) -> HotspotDetailOut:
    row = (
        db.execute(
            text(
                """
                SELECT
                    h.id,
                    h.hotspot_code,
                    h.analysis_run_id,
                    h.evidence_class,
                    h.review_status,
                    h.land_context,
                    h.within_region,
                    h.area_m2,
                    h.observation_count,
                    h.detection_count,
                    h.frequency_ratio,
                    h.first_detected_at,
                    h.last_detected_at,
                    h.reported_event_count,
                    h.land_fractions,
                    h.physical_indicators,
                    h.exposure_summary,
                    h.flags,
                    h.explanation,
                    ST_X(h.centroid) AS cx,
                    ST_Y(h.centroid) AS cy,
                    ARRAY[
                        ST_XMin(h.geom), ST_YMin(h.geom),
                        ST_XMax(h.geom), ST_YMax(h.geom)
                    ] AS bbox,
                    m.code AS methodology_code,
                    m.version AS methodology_version,
                    ar.validation_status AS validation_status,
                    (
                        SELECT a.name
                        FROM public.inundation_hotspot_areas ha
                        JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                        WHERE ha.hotspot_id = h.id AND a.level = 'village'
                        ORDER BY ha.overlap_m2 DESC LIMIT 1
                    ) AS primary_village,
                    (
                        SELECT a.name
                        FROM public.inundation_hotspot_areas ha
                        JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                        WHERE ha.hotspot_id = h.id AND a.level = 'district'
                        ORDER BY ha.overlap_m2 DESC LIMIT 1
                    ) AS primary_district
                FROM public.inundation_hotspots h
                JOIN public.analysis_runs ar ON ar.id = h.analysis_run_id
                JOIN public.methodologies m ON m.id = ar.methodology_id
                WHERE h.id = :hid
                """
            ),
            {"hid": str(hotspot_id)},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Titik rawan '{hotspot_id}' tidak ditemukan.",
            error_code="hotspot-not-found",
        )

    base = _row_to_hotspot_item(row)

    area_rows = (
        db.execute(
            text(
                """
                SELECT a.id, a.code, a.name, a.level, ha.overlap_m2
                FROM public.inundation_hotspot_areas ha
                JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                WHERE ha.hotspot_id = :hid
                  AND a.level IN ('district', 'village')
                ORDER BY CASE a.level WHEN 'village' THEN 1 ELSE 2 END, ha.overlap_m2 DESC
                """
            ),
            {"hid": str(hotspot_id)},
        )
        .mappings()
        .all()
    )
    areas = [
        HotspotAreaOverlapOut(
            admin_area_id=str(a["id"]),
            code=str(a["code"]),
            name=str(a["name"]),
            level=str(a["level"]),
            overlap_ha=round(float(a["overlap_m2"]) / 10000.0, 2),
        )
        for a in area_rows
    ]

    fac_rows = (
        db.execute(
            text(
                """
                SELECT DISTINCT
                    f.id,
                    f.name,
                    f.facility_type,
                    a.name AS village_name
                FROM public.critical_facilities f
                JOIN public.inundation_hotspots h ON h.id = :hid
                LEFT JOIN public.administrative_areas a ON a.id = f.admin_area_id
                WHERE f.region_id = h.region_id
                  AND f.is_current = true
                  AND ST_Intersects(h.geom, f.geom)
                ORDER BY f.facility_type ASC, f.name ASC NULLS LAST
                LIMIT 50
                """
            ),
            {"hid": str(hotspot_id)},
        )
        .mappings()
        .all()
    )
    exposed_facilities = [
        HotspotExposedFacilityOut(
            id=str(f["id"]),
            name=f["name"],
            facility_type=str(f["facility_type"]),
            village_name=f["village_name"],
        )
        for f in fac_rows
    ]

    ev_rows = (
        db.execute(
            text(
                """
                SELECT
                    he.id,
                    he.evidence_type,
                    he.flood_event_id,
                    fe.title AS event_title,
                    fe.event_start,
                    fe.time_precision,
                    fe.location_precision,
                    fe.verification_status,
                    fe.source_reference,
                    he.note,
                    he.linked_at
                FROM public.inundation_hotspot_evidence he
                LEFT JOIN public.flood_events fe ON fe.id = he.flood_event_id
                WHERE he.hotspot_id = :hid
                ORDER BY he.linked_at DESC
                """
            ),
            {"hid": str(hotspot_id)},
        )
        .mappings()
        .all()
    )
    evidence = [
        HotspotEvidenceItemOut(
            id=str(e["id"]),
            evidence_type=str(e["evidence_type"]),
            flood_event_id=str(e["flood_event_id"]) if e["flood_event_id"] else None,
            event_title=e["event_title"],
            event_start=e["event_start"].isoformat() if e["event_start"] else None,
            time_precision=e["time_precision"],
            location_precision=e["location_precision"],
            verification_status=e["verification_status"],
            source_reference=e["source_reference"],
            note=e["note"],
            linked_at=e["linked_at"].isoformat(),
        )
        for e in ev_rows
    ]

    rev_rows = (
        db.execute(
            text(
                """
                SELECT
                    r.id,
                    r.reviewer_id,
                    u.full_name AS reviewer_name,
                    r.from_status,
                    r.to_status,
                    r.reason,
                    r.reviewed_at
                FROM public.inundation_hotspot_reviews r
                JOIN public.users u ON u.id = r.reviewer_id
                WHERE r.hotspot_id = :hid
                ORDER BY r.reviewed_at DESC
                """
            ),
            {"hid": str(hotspot_id)},
        )
        .mappings()
        .all()
    )
    reviews = [
        HotspotReviewItemOut(
            id=str(rv["id"]),
            reviewer_id=str(rv["reviewer_id"]),
            reviewer_name=str(rv["reviewer_name"]),
            from_status=cast(ReviewStatus, rv["from_status"]),
            to_status=cast(ReviewStatus, rv["to_status"]),
            reason=str(rv["reason"]),
            reviewed_at=rv["reviewed_at"].isoformat(),
        )
        for rv in rev_rows
    ]

    return HotspotDetailOut(
        **base.model_dump(),
        analysis_run_id=str(row["analysis_run_id"]),
        methodology_code=str(row["methodology_code"]),
        methodology_version=str(row["methodology_version"]),
        validation_status=str(row["validation_status"]),
        areas=areas,
        exposed_facilities=exposed_facilities,
        evidence=evidence,
        reviews=reviews,
    )


@router.get("/summary", response_model=ApiResponse[HotspotSummaryOut])
def get_hotspot_summary(
    request: Request,
    within_region: bool = Query(default=True),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[HotspotSummaryOut]:
    """Return transparent breakdown of active hotspots by land context, evidence, and review."""
    region_code = request.app.state.region_config.code
    within_clause = "AND h.within_region = true" if within_region else ""

    rows = (
        db.execute(
            text(
                f"""
                SELECT
                    h.evidence_class,
                    h.land_context,
                    h.review_status,
                    COUNT(*)::int AS cnt
                FROM public.inundation_hotspots h
                JOIN public.regions r ON r.id = h.region_id
                WHERE r.code = :region_code
                  AND h.is_current = true
                  {within_clause}
                GROUP BY h.evidence_class, h.land_context, h.review_status
                """
            ),
            {"region_code": region_code},
        )
        .mappings()
        .all()
    )

    total = 0
    active_total = 0
    settlement_mixed_active = 0
    cropland_active = 0
    by_ev: dict[str, int] = {
        "confirmed": 0,
        "satellite_indicated": 0,
        "reported": 0,
        "topographic_potential": 0,
    }
    by_lc: dict[str, int] = {
        "settlement": 0,
        "mixed": 0,
        "aquaculture": 0,
        "other": 0,
        "cropland": 0,
    }
    by_rev: dict[str, int] = {
        "unreviewed": 0,
        "under_review": 0,
        "confirmed": 0,
        "rejected": 0,
    }

    for r in rows:
        cnt = int(r["cnt"])
        total += cnt
        rev = str(r["review_status"])
        lc = str(r["land_context"])
        ev = str(r["evidence_class"])
        by_rev[rev] = by_rev.get(rev, 0) + cnt
        if rev != "rejected":
            active_total += cnt
            by_ev[ev] = by_ev.get(ev, 0) + cnt
            by_lc[lc] = by_lc.get(lc, 0) + cnt
            if lc in {"cropland", "aquaculture"} and ev != "confirmed":
                if lc == "cropland":
                    cropland_active += cnt
            else:
                settlement_mixed_active += cnt

    return ApiResponse(
        data=HotspotSummaryOut(
            within_region_total=total,
            active_total=active_total,
            settlement_and_mixed_active=settlement_mixed_active,
            cropland_active=cropland_active,
            by_evidence_class=by_ev,
            by_land_context=by_lc,
            by_review_status=by_rev,
            note=(
                "Poligon sawah irigasi dipisahkan dari konteks permukiman & campuran agar "
                "genangan musiman pertanian tidak mengaburkan prioritas tinjauan permukiman."
            ),
        )
    )


@router.get("/village-ranking", response_model=PaginatedResponse[VillageRankingItemOut])
def get_village_ranking(
    request: Request,
    land_scope: Literal["settlement_and_mixed", "all_active"] = Query(
        default="settlement_and_mixed"
    ),
    evidence_filter: Literal["all", "e1_and_e2", "e1_only", "e2_reported_only"] = Query(
        default="all"
    ),
    district_id: UUID | None = Query(default=None),
    sort_by: Literal[
        "buildings", "population", "facilities", "hotspot_area", "hotspot_count", "events"
    ] = Query(default="buildings"),
    limit: int = Query(default=50, ge=1, le=350),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[VillageRankingItemOut]:
    """Transparent E1+E2 balanced village ranking (FR-10, ADR-039; no composite risk score)."""
    region_code = request.app.state.region_config.code
    land_filter = (
        "AND (h.land_context NOT IN ('cropland', 'aquaculture') OR h.evidence_class = 'confirmed')"
        if land_scope == "settlement_and_mixed"
        else ""
    )
    district_filter = "AND v.parent_id = :district_id" if district_id is not None else ""
    evidence_clause = {
        "all": "",
        "e1_and_e2": "AND c.hotspot_count > 0 AND c.verified_event_count > 0",
        "e1_only": "AND c.hotspot_count > 0 AND c.verified_event_count = 0",
        "e2_reported_only": "AND c.hotspot_count = 0 AND c.verified_event_count > 0",
    }[evidence_filter]

    order_expr = {
        "buildings": (
            "COALESCE(er_bldg.value, 0) DESC, c.verified_event_count DESC, c.hotspot_area_m2 DESC"
        ),
        "population": (
            "COALESCE(er_pop.value, 0) DESC, c.verified_event_count DESC, c.hotspot_area_m2 DESC"
        ),
        "facilities": (
            "COALESCE(er_fac.value, 0) DESC, COALESCE(er_bldg.value, 0) DESC, "
            "c.verified_event_count DESC"
        ),
        "hotspot_area": (
            "c.hotspot_area_m2 DESC, COALESCE(er_bldg.value, 0) DESC, c.verified_event_count DESC"
        ),
        "hotspot_count": (
            "c.hotspot_count DESC, c.verified_event_count DESC, COALESCE(er_bldg.value, 0) DESC"
        ),
        "events": (
            "c.verified_event_count DESC, c.precise_event_count DESC, "
            "COALESCE(er_bldg.value, 0) DESC, c.hotspot_area_m2 DESC"
        ),
    }[sort_by]

    params: dict[str, Any] = {
        "region_code": region_code,
        "land_scope": land_scope,
        "limit": limit,
        "offset": offset,
    }
    if district_id is not None:
        params["district_id"] = str(district_id)

    base_cte = f"""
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
                COUNT(DISTINCT h.id) FILTER (WHERE h.evidence_class = 'confirmed')::int
                    AS confirmed_count,
                COALESCE(SUM(ha.overlap_m2), 0.0) AS hotspot_area_m2
            FROM public.inundation_hotspot_areas ha
            JOIN public.inundation_hotspots h ON h.id = ha.hotspot_id
            JOIN public.regions r ON r.id = h.region_id
            WHERE r.code = :region_code
              AND h.is_current = true
              AND h.within_region = true
              AND h.review_status != 'rejected'
              {land_filter}
            GROUP BY ha.admin_area_id
        ),
        ev AS (
            SELECT
                fea.admin_area_id,
                COUNT(DISTINCT fe.id)::int AS verified_event_count,
                COUNT(DISTINCT fe.id) FILTER (
                    WHERE fe.location_precision IN ('exact', 'street', 'approximate')
                )::int AS precise_event_count,
                MAX(fe.event_start) FILTER (WHERE fe.time_precision != 'unknown') AS latest_event_at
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
                COALESCE(hs.confirmed_count, 0)::int AS confirmed_count,
                COALESCE(hs.hotspot_area_m2, 0.0) AS hotspot_area_m2,
                COALESCE(ev.verified_event_count, 0)::int AS verified_event_count,
                COALESCE(ev.precise_event_count, 0)::int AS precise_event_count,
                ev.latest_event_at
            FROM hs
            FULL OUTER JOIN ev ON ev.admin_area_id = hs.admin_area_id
        )
    """

    total = int(
        db.execute(
            text(
                f"""
                {base_cte}
                SELECT COUNT(*)
                FROM combined c
                JOIN public.administrative_areas v ON v.id = c.admin_area_id
                WHERE v.level = 'village' AND v.is_current = true
                {district_filter}
                {evidence_clause}
                """
            ),
            params,
        ).scalar_one()
    )

    rows = (
        db.execute(
            text(
                f"""
                {base_cte}
                SELECT
                    v.id AS admin_area_id,
                    v.code AS village_code,
                    v.name AS village_name,
                    d.id AS district_id,
                    COALESCE(d.name, '-') AS district_name,
                    v.area_m2 AS village_area_m2,
                    ARRAY[
                        ST_XMin(v.geom), ST_YMin(v.geom),
                        ST_XMax(v.geom), ST_YMax(v.geom)
                    ] AS bbox,
                    c.hotspot_count,
                    c.confirmed_count,
                    c.hotspot_area_m2,
                    c.verified_event_count,
                    c.precise_event_count,
                    c.latest_event_at,
                    er_bldg.value AS exp_bldg,
                    er_bldg.total_in_area AS tot_bldg,
                    er_barea.value AS exp_barea,
                    er_pop.value AS exp_pop,
                    er_pop.total_in_area AS tot_pop,
                    er_fac.value AS exp_fac,
                    er_fac.total_in_area AS tot_fac
                FROM combined c
                JOIN public.administrative_areas v ON v.id = c.admin_area_id
                LEFT JOIN public.administrative_areas d ON d.id = v.parent_id
                LEFT JOIN public.exposure_results er_bldg
                  ON er_bldg.analysis_run_id = (SELECT id FROM latest_exp_run)
                 AND er_bldg.admin_area_id = v.id
                 AND er_bldg.land_scope = :land_scope
                 AND er_bldg.exposure_type = 'buildings'
                LEFT JOIN public.exposure_results er_barea
                  ON er_barea.analysis_run_id = (SELECT id FROM latest_exp_run)
                 AND er_barea.admin_area_id = v.id
                 AND er_barea.land_scope = :land_scope
                 AND er_barea.exposure_type = 'building_area'
                LEFT JOIN public.exposure_results er_pop
                  ON er_pop.analysis_run_id = (SELECT id FROM latest_exp_run)
                 AND er_pop.admin_area_id = v.id
                 AND er_pop.land_scope = :land_scope
                 AND er_pop.exposure_type = 'population'
                LEFT JOIN public.exposure_results er_fac
                  ON er_fac.analysis_run_id = (SELECT id FROM latest_exp_run)
                 AND er_fac.admin_area_id = v.id
                 AND er_fac.land_scope = :land_scope
                 AND er_fac.exposure_type = 'facilities'
                WHERE v.level = 'village' AND v.is_current = true
                {district_filter}
                {evidence_clause}
                ORDER BY {order_expr}, v.name ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        .mappings()
        .all()
    )

    items: list[VillageRankingItemOut] = []
    for idx, r in enumerate(rows, start=1):
        hs_cnt = int(r["hotspot_count"])
        ev_cnt = int(r["verified_event_count"])
        profile: VillageEvidenceProfile = (
            "e1_and_e2"
            if hs_cnt > 0 and ev_cnt > 0
            else "e2_reported_only"
            if ev_cnt > 0
            else "e1_only"
        )
        items.append(
            VillageRankingItemOut(
                rank=offset + idx,
                admin_area_id=str(r["admin_area_id"]),
                village_code=str(r["village_code"]),
                village_name=str(r["village_name"]),
                district_id=str(r["district_id"]) if r["district_id"] else None,
                district_name=str(r["district_name"]),
                village_area_km2=(
                    round(float(r["village_area_m2"]) / 1_000_000.0, 2)
                    if r["village_area_m2"] is not None
                    else None
                ),
                bbox=[round(float(v), 5) for v in r["bbox"]] if r["bbox"] else None,
                hotspot_count=hs_cnt,
                confirmed_count=int(r["confirmed_count"]),
                hotspot_area_ha=round(float(r["hotspot_area_m2"]) / 10000.0, 2),
                verified_event_count=ev_cnt,
                precise_event_count=int(r["precise_event_count"]),
                latest_event_at=(
                    r["latest_event_at"].isoformat() if r["latest_event_at"] is not None else None
                ),
                evidence_profile=profile,
                exposed_buildings=int(round(float(r["exp_bldg"])))
                if r["exp_bldg"] is not None
                else None,
                total_buildings_in_village=(
                    int(round(float(r["tot_bldg"]))) if r["tot_bldg"] is not None else None
                ),
                exposed_building_area_m2=(
                    round(float(r["exp_barea"]), 1) if r["exp_barea"] is not None else None
                ),
                exposed_population=round(float(r["exp_pop"]), 1)
                if r["exp_pop"] is not None
                else None,
                total_population_in_village=(
                    round(float(r["tot_pop"]), 1) if r["tot_pop"] is not None else None
                ),
                exposed_facilities=int(round(float(r["exp_fac"])))
                if r["exp_fac"] is not None
                else None,
                total_facilities_in_village=(
                    int(round(float(r["tot_fac"]))) if r["tot_fac"] is not None else None
                ),
                is_estimate=hs_cnt > 0,
                prototype_source=hs_cnt > 0,
            )
        )

    return PaginatedResponse(
        data=items,
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("", response_model=None)
def list_hotspots(
    request: Request,
    within_region: bool = Query(default=True),
    land_context: Literal[
        "settlement_and_mixed", "all", "settlement", "cropland", "aquaculture", "mixed", "other"
    ] = Query(default="settlement_and_mixed"),
    evidence_class: str | None = Query(default=None),
    review_status: str = Query(default="active"),
    admin_area_id: UUID | None = Query(default=None),
    min_frequency: float | None = Query(default=None, ge=0.0, le=1.0),
    q: str | None = Query(default=None),
    bbox: str | None = Query(default=None),
    sort_by: Literal["priority", "frequency", "area", "buildings", "population", "recent"] = Query(
        default="priority"
    ),
    format: Literal["json", "geojson"] = Query(default="json"),
    limit: int = Query(default=50, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> PaginatedResponse[HotspotListItemOut] | dict[str, Any]:
    """List or stream GeoJSON of current inundation hotspots with rich filters."""
    region_code = request.app.state.region_config.code
    clauses = ["r.code = :region_code", "h.is_current = true"]
    params: dict[str, Any] = {"region_code": region_code, "limit": limit, "offset": offset}

    if within_region:
        clauses.append("h.within_region = true")

    if land_context == "settlement_and_mixed":
        clauses.append(
            "(h.land_context NOT IN ('cropland', 'aquaculture') OR h.evidence_class = 'confirmed')"
        )
    elif land_context != "all":
        clauses.append("h.land_context = :land_context")
        params["land_context"] = land_context

    if evidence_class == "at_least_satellite":
        clauses.append("h.evidence_class IN ('confirmed', 'reported', 'satellite_indicated')")
    elif evidence_class:
        clauses.append("h.evidence_class = :evidence_class")
        params["evidence_class"] = evidence_class

    if review_status == "active":
        clauses.append("h.review_status != 'rejected'")
    elif review_status != "all":
        clauses.append("h.review_status = :review_status")
        params["review_status"] = review_status

    if admin_area_id is not None:
        clauses.append(
            "EXISTS (SELECT 1 FROM public.inundation_hotspot_areas ha "
            "WHERE ha.hotspot_id = h.id AND ha.admin_area_id = :admin_area_id)"
        )
        params["admin_area_id"] = str(admin_area_id)

    if min_frequency is not None:
        clauses.append("COALESCE(h.frequency_ratio, 0) >= :min_frequency")
        params["min_frequency"] = float(min_frequency)

    if q and q.strip():
        params["q_like"] = f"%{q.strip()}%"
        clauses.append(
            "("
            "h.hotspot_code ILIKE :q_like OR EXISTS ("
            "SELECT 1 FROM public.inundation_hotspot_areas ha "
            "JOIN public.administrative_areas a ON a.id = ha.admin_area_id "
            "WHERE ha.hotspot_id = h.id AND a.name ILIKE :q_like)"
            ")"
        )

    if bbox:
        try:
            minx, miny, maxx, maxy = (float(x) for x in bbox.split(","))
            clauses.append(
                "ST_Intersects(h.geom, ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326))"
            )
            params.update({"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy})
        except ValueError as exc:
            raise AppError(
                status_code=422,
                title="Validation Error",
                detail="Format parameter bbox harus 'minLon,minLat,maxLon,maxLat'.",
                error_code="invalid-bbox",
            ) from exc

    where_sql = " AND ".join(clauses)

    order_sql = {
        "priority": (
            "CASE h.evidence_class WHEN 'confirmed' THEN 0 WHEN 'reported' THEN 1 "
            "WHEN 'satellite_indicated' THEN 2 ELSE 3 END ASC, "
            "CASE h.land_context WHEN 'settlement' THEN 0 WHEN 'mixed' THEN 1 "
            "WHEN 'aquaculture' THEN 2 WHEN 'other' THEN 3 ELSE 4 END ASC, "
            "COALESCE((h.exposure_summary->>'buildings_count')::int, 0) DESC, "
            "COALESCE(h.frequency_ratio, 0) DESC"
        ),
        "frequency": "COALESCE(h.frequency_ratio, 0) DESC, h.area_m2 DESC",
        "area": "h.area_m2 DESC",
        "buildings": (
            "COALESCE((h.exposure_summary->>'buildings_count')::int, 0) DESC, "
            "COALESCE(h.frequency_ratio, 0) DESC"
        ),
        "population": (
            "COALESCE((h.exposure_summary->>'population_estimated')::double precision, 0) DESC, "
            "COALESCE(h.frequency_ratio, 0) DESC"
        ),
        "recent": "h.last_detected_at DESC NULLS LAST, h.hotspot_code ASC",
    }[sort_by]

    total = int(
        db.execute(
            text(
                f"SELECT COUNT(*) FROM public.inundation_hotspots h "
                f"JOIN public.regions r ON r.id = h.region_id WHERE {where_sql}"
            ),
            params,
        ).scalar_one()
    )

    want_geojson = format == "geojson"
    rows = (
        db.execute(
            text(
                f"""
                SELECT
                    h.id,
                    h.hotspot_code,
                    h.evidence_class,
                    h.review_status,
                    h.land_context,
                    h.within_region,
                    h.area_m2,
                    h.observation_count,
                    h.detection_count,
                    h.frequency_ratio,
                    h.first_detected_at,
                    h.last_detected_at,
                    h.reported_event_count,
                    h.land_fractions,
                    h.physical_indicators,
                    h.exposure_summary,
                    h.flags,
                    h.explanation,
                    ST_X(h.centroid) AS cx,
                    ST_Y(h.centroid) AS cy,
                    ARRAY[
                        ST_XMin(h.geom), ST_YMin(h.geom),
                        ST_XMax(h.geom), ST_YMax(h.geom)
                    ] AS bbox,
                    CASE WHEN :want_geojson
                         THEN ST_AsGeoJSON(h.geom, 6)
                         ELSE NULL END AS geom_json,
                    (
                        SELECT a.name
                        FROM public.inundation_hotspot_areas ha
                        JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                        WHERE ha.hotspot_id = h.id AND a.level = 'village'
                        ORDER BY ha.overlap_m2 DESC LIMIT 1
                    ) AS primary_village,
                    (
                        SELECT a.name
                        FROM public.inundation_hotspot_areas ha
                        JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                        WHERE ha.hotspot_id = h.id AND a.level = 'district'
                        ORDER BY ha.overlap_m2 DESC LIMIT 1
                    ) AS primary_district
                FROM public.inundation_hotspots h
                JOIN public.regions r ON r.id = h.region_id
                WHERE {where_sql}
                ORDER BY {order_sql}, h.hotspot_code ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            {**params, "want_geojson": want_geojson},
        )
        .mappings()
        .all()
    )

    if want_geojson:
        features = []
        for row in rows:
            item = _row_to_hotspot_item(row)
            features.append(
                {
                    "type": "Feature",
                    "id": item.id,
                    "properties": {
                        "id": item.id,
                        "hotspot_code": item.hotspot_code,
                        "evidence_class": item.evidence_class,
                        "review_status": item.review_status,
                        "land_context": item.land_context,
                        "area_ha": item.area_ha,
                        "frequency_label": item.frequency_label,
                        "frequency_ratio": item.frequency_ratio,
                        "primary_village": item.primary_village or "—",
                        "primary_district": item.primary_district or "—",
                        "buildings_count": item.exposure_summary.buildings_count,
                        "population_estimated": item.exposure_summary.population_estimated,
                        "facilities_count": item.exposure_summary.facilities_count,
                        "hand_mean_m": item.physical_indicators.get("hand_mean_m"),
                        "distance_to_river_min_m": item.physical_indicators.get(
                            "distance_to_river_min_m"
                        ),
                    },
                    "geometry": json.loads(row["geom_json"]),
                }
            )
        return {"type": "FeatureCollection", "features": features}

    items = [_row_to_hotspot_item(row) for row in rows]
    return PaginatedResponse(
        data=items,
        meta=PaginationMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/{hotspot_id}", response_model=ApiResponse[HotspotDetailOut])
def get_hotspot_detail(
    hotspot_id: UUID,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[HotspotDetailOut]:
    """Return full hotspot evidence, E3 terrain, exposure breakdown, and review history."""
    return ApiResponse(data=_load_hotspot_detail(db, hotspot_id))


@router.post(
    "/{hotspot_id}/reviews", response_model=ApiResponse[HotspotReviewCreateOut], status_code=201
)
def create_hotspot_review(
    hotspot_id: UUID,
    payload: HotspotReviewCreateIn,
    request: Request,
    _csrf: None = Depends(require_csrf),
    principal: AuthenticatedPrincipal = Depends(require_permission(Permission.REVIEW_DETECTIONS)),
    db: Session = Depends(get_db),
) -> ApiResponse[HotspotReviewCreateOut]:
    """Append an audited analyst/operator review and update hotspot status in one transaction."""
    hotspot = db.get(InundationHotspot, hotspot_id)
    if hotspot is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Titik rawan '{hotspot_id}' tidak ditemukan.",
            error_code="hotspot-not-found",
        )

    from_status = hotspot.review_status
    to_status = payload.to_status
    reason = payload.reason.strip()
    try:
        validate_review_transition(from_status, to_status, reason)
    except ValueError as exc:
        raise AppError(
            status_code=422,
            title="Validation Error",
            detail=str(exc),
            error_code="invalid-review-transition",
        ) from exc

    review = InundationHotspotReview(
        hotspot_id=hotspot.id,
        reviewer_id=principal.id,
        from_status=from_status,
        to_status=to_status,
        reason=reason,
    )
    db.add(review)
    hotspot.review_status = to_status
    db.flush()

    _recompute_hotspot_evidence_state(db, hotspot)

    # Keep MVT building thematic flag in sync if this hotspot enters or leaves 'rejected'.
    if from_status == "rejected" or to_status == "rejected":
        db.execute(
            text(
                """
                UPDATE public.buildings b
                SET in_active_hotspot = EXISTS (
                    SELECT 1
                    FROM public.inundation_hotspots h
                    WHERE h.region_id = b.region_id
                      AND h.is_current = true
                      AND h.within_region = true
                      AND h.review_status != 'rejected'
                      AND ST_Intersects(h.geom, ST_PointOnSurface(b.geom))
                )
                WHERE b.region_id = :rid
                  AND ST_Intersects(
                      (SELECT geom FROM public.inundation_hotspots WHERE id = :hid),
                      ST_PointOnSurface(b.geom)
                  )
                """
            ),
            {"rid": str(hotspot.region_id), "hid": str(hotspot.id)},
        )

    record_audit_log(
        db,
        action="hotspot.reviewed",
        entity_type="inundation_hotspot",
        entity_id=str(hotspot.id),
        actor_user_id=principal.id,
        request_id=getattr(request.state, "request_id", None),
        details={
            "hotspot_code": hotspot.hotspot_code,
            "from_status": from_status,
            "to_status": to_status,
            "evidence_class": hotspot.evidence_class,
            "reason": reason,
        },
    )
    db.commit()

    detail = _load_hotspot_detail(db, hotspot.id)
    review_out = next(
        (r for r in detail.reviews if r.id == str(review.id)),
        HotspotReviewItemOut(
            id=str(review.id),
            reviewer_id=str(principal.id),
            reviewer_name=principal.full_name,
            from_status=cast(ReviewStatus, from_status),
            to_status=to_status,
            reason=reason,
            reviewed_at=review.reviewed_at.isoformat(),
        ),
    )
    return ApiResponse(data=HotspotReviewCreateOut(review=review_out, hotspot=detail))
