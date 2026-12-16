"""Flood events service: manual creation, PD-13 import, and precision-guarded hotspot E2 linking."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from geoalchemy2.elements import WKTElement
from shapely.geometry import Point, shape
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.modules.areas.models import AdministrativeArea
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import _get_region, _upsert_dataset, _upsert_map_layer
from app.modules.events.models import FloodEvent, FloodEventArea
from app.modules.hotspots.classifier import (
    build_hotspot_explanation,
    classify_evidence_class,
    evaluate_event_hotspot_link_rule,
    has_physical_e3_support,
)
from app.modules.hotspots.models import (
    InundationHotspot,
    InundationHotspotEvidence,
)


@dataclass(frozen=True)
class EventLinkSummary:
    event_id: UUID
    linked_area_count: int
    linked_hotspot_ids: list[UUID]
    promoted_hotspot_ids: list[UUID]
    link_policy_note: str


def _recompute_hotspot_evidence_state(db: Session, hotspot: InundationHotspot) -> bool:
    """Recompute reported_event_count, evidence_class, and explanation for one hotspot.

    Returns True if evidence_class became 'confirmed'.
    """
    rows = db.execute(
        text(
            """
            SELECT
                fe.location_precision,
                fe.verification_status
            FROM public.inundation_hotspot_evidence he
            JOIN public.flood_events fe ON fe.id = he.flood_event_id
            WHERE he.hotspot_id = :hotspot_id
              AND he.evidence_type = 'flood_event'
              AND fe.verification_status != 'rejected'
            """
        ),
        {"hotspot_id": str(hotspot.id)},
    ).all()

    reported_count = len(rows)
    has_verified_precise_e2 = False
    for loc_precision, ver_status in rows:
        rule = evaluate_event_hotspot_link_rule(str(loc_precision), str(ver_status))
        if rule.can_promote_confirmed:
            has_verified_precise_e2 = True
            break

    has_e1 = (hotspot.detection_count or 0) > 0
    phys = hotspot.physical_indicators or {}
    hand_mean = phys.get("hand_mean_m")
    slope_mean = phys.get("slope_mean_deg")
    local_rel = phys.get("local_rel_elev_mean_m")
    dist_river = phys.get("distance_to_river_min_m")
    has_e3 = has_physical_e3_support(
        hand_mean_m=float(hand_mean) if hand_mean is not None else None,
        slope_mean_deg=float(slope_mean) if slope_mean is not None else None,
        local_rel_elev_mean_m=float(local_rel) if local_rel is not None else None,
        distance_to_river_min_m=float(dist_river) if dist_river is not None else None,
    )

    new_class = classify_evidence_class(
        has_satellite_e1=has_e1,
        has_verified_precise_e2=has_verified_precise_e2,
        has_any_e2_report=reported_count > 0,
        has_physical_e3=has_e3,
        review_status=hotspot.review_status,
    )
    hotspot.reported_event_count = reported_count
    hotspot.evidence_class = new_class
    hotspot.explanation = build_hotspot_explanation(
        evidence_class=new_class,
        land_context=hotspot.land_context,
        observation_count=hotspot.observation_count,
        detection_count=hotspot.detection_count,
        frequency_ratio=hotspot.frequency_ratio,
        reported_event_count=reported_count,
        hand_mean_m=float(hand_mean) if hand_mean is not None else None,
        slope_mean_deg=float(slope_mean) if slope_mean is not None else None,
        distance_to_river_min_m=float(dist_river) if dist_river is not None else None,
        flags=list(hotspot.flags or []),
        review_status=hotspot.review_status,
    )
    db.flush()
    return new_class == "confirmed"


def link_flood_event_to_areas_and_hotspots(
    db: Session,
    event: FloodEvent,
    *,
    explicit_admin_area_ids: list[UUID] | None = None,
    linked_by: UUID | None = None,
) -> EventLinkSummary:
    """Link a flood event to administrative areas and (if precision allows) hotspots."""
    area_ids: set[UUID] = set(explicit_admin_area_ids or [])

    # Always link intersecting areas when geometry is precise/spatial.
    if event.location_precision in {"exact", "street", "approximate"} or not area_ids:
        matched_area_rows = db.execute(
            text(
                """
                SELECT a.id
                FROM public.administrative_areas a
                JOIN public.flood_events fe ON fe.id = :event_id
                WHERE a.region_id = fe.region_id
                  AND a.is_current = true
                  AND ST_Intersects(a.geom, fe.geom)
                """
            ),
            {"event_id": str(event.id)},
        ).all()
        for (aid,) in matched_area_rows:
            area_ids.add(UUID(str(aid)))

    for aid in area_ids:
        existing_link = db.execute(
            select(FloodEventArea).where(
                FloodEventArea.flood_event_id == event.id,
                FloodEventArea.admin_area_id == aid,
            )
        ).scalar_one_or_none()
        if existing_link is None:
            relation = (
                "reported"
                if explicit_admin_area_ids and aid in explicit_admin_area_ids
                else "intersects"
            )
            db.add(
                FloodEventArea(
                    flood_event_id=event.id,
                    admin_area_id=aid,
                    relation=relation,
                )
            )
    db.flush()

    rule = evaluate_event_hotspot_link_rule(event.location_precision, event.verification_status)
    linked_hotspot_ids: list[UUID] = []
    promoted_hotspot_ids: list[UUID] = []

    if rule.can_link_hotspot:
        if rule.spatial_buffer_m is not None:
            hs_rows = db.execute(
                text(
                    """
                    SELECT h.id
                    FROM public.inundation_hotspots h
                    JOIN public.flood_events fe ON fe.id = :event_id
                    JOIN public.regions r ON r.id = h.region_id
                    WHERE h.region_id = fe.region_id
                      AND h.is_current = true
                      AND h.review_status != 'rejected'
                      AND ST_DWithin(
                          ST_Transform(h.geom, r.metric_epsg),
                          ST_Transform(fe.geom, r.metric_epsg),
                          :buffer_m
                      )
                    """
                ),
                {"event_id": str(event.id), "buffer_m": float(rule.spatial_buffer_m)},
            ).all()
        elif rule.match_by_village and area_ids:
            hs_rows = db.execute(
                text(
                    """
                    SELECT DISTINCT ha.hotspot_id
                    FROM public.inundation_hotspot_areas ha
                    JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                    JOIN public.inundation_hotspots h ON h.id = ha.hotspot_id
                    WHERE a.id = ANY(:area_ids)
                      AND a.level = 'village'
                      AND h.is_current = true
                      AND h.review_status != 'rejected'
                    """
                ),
                {"area_ids": list(area_ids)},
            ).all()
        else:
            hs_rows = []

        for (hid_raw,) in hs_rows:
            hid = UUID(str(hid_raw))
            existing_ev = db.execute(
                select(InundationHotspotEvidence).where(
                    InundationHotspotEvidence.hotspot_id == hid,
                    InundationHotspotEvidence.flood_event_id == event.id,
                )
            ).scalar_one_or_none()
            if existing_ev is None:
                db.add(
                    InundationHotspotEvidence(
                        hotspot_id=hid,
                        evidence_type="flood_event",
                        flood_event_id=event.id,
                        note=rule.note,
                        linked_by=linked_by,
                    )
                )
                db.flush()
            hotspot = db.get(InundationHotspot, hid)
            if hotspot is not None:
                linked_hotspot_ids.append(hid)
                if _recompute_hotspot_evidence_state(db, hotspot):
                    promoted_hotspot_ids.append(hid)

    return EventLinkSummary(
        event_id=event.id,
        linked_area_count=len(area_ids),
        linked_hotspot_ids=linked_hotspot_ids,
        promoted_hotspot_ids=promoted_hotspot_ids,
        link_policy_note=rule.note,
    )


def ensure_flood_events_layer_active(
    db: Session,
    *,
    actor_user_id: UUID | None = None,
) -> None:
    """Register/activate karawang-flood-events dataset & layer once at least one event exists."""
    dataset = _upsert_dataset(
        db,
        slug="karawang-flood-events-reported",
        name="Histori Kejadian Banjir Karawang (BNPB DIBI & Input Analis)",
        description=(
            "Catatan kejadian banjir historis dan input manual analis/operator dengan "
            "pencatatan presisi lokasi jujur (kabupaten/kecamatan/desa/titik)."
        ),
        provider="BNPB DIBI / BPBD / Input Manual Analis (Prototype)",
        source_type="file_delivery",
        source_reference="PD-13 · BNPB DIBI & input manual prototype",
        source_url="https://dibi.bnpb.go.id/",
        data_type="vector",
        data_origin="reported",
        layer_group="flood_events_detection",
        spatial_resolution_m=None,
        resolution_note="Presisi lokasi bervariasi per laporan (regency/district/village/exact)",
        temporal_resolution="event",
        temporal_coverage_start=None,
        temporal_coverage_end=utc_now(),
        native_crs="EPSG:4326",
        units=None,
        license_text="Publik / Internal Prototype",
        license_url=None,
        citation="BNPB DIBI & catatan internal prototype Kabupaten Karawang.",
        limitations=(
            "Laporan tingkat kabupaten/kecamatan tidak merepresentasikan titik presisi rumah "
            "dan tidak otomatis mengonfirmasi titik rawan genangan individual."
        ),
        visibility="internal",
        prototype_source=True,
        bbox_wgs84=None,
        acquired_at=utc_now(),
        actor_user_id=actor_user_id,
    )
    dataset.status = "available"
    dataset.quality_status = "passed"
    db.flush()

    _upsert_map_layer(
        db,
        slug="karawang-flood-events",
        name="Histori Kejadian Banjir (BNPB DIBI & Input Manual)",
        group_code="flood_events_detection",
        dataset=dataset,
        current_asset_id=None,
        layer_type="geojson",
        source_config={
            "endpoint": "/api/v1/flood-events?format=geojson",
            "geometry_type": "point",
        },
        style={
            "circleRadius": 6,
            "classProperty": "verification_status",
            "classColors": {
                "verified": "#16A34A",
                "under_review": "#2563EB",
                "unverified": "#D97706",
                "rejected": "#94A3B8",
            },
        },
        legend={
            "title": "Status Kejadian Banjir",
            "items": [
                {"label": "Terverifikasi", "color": "#16A34A", "swatch": "point"},
                {"label": "Sedang direview", "color": "#2563EB", "swatch": "point"},
                {"label": "Belum diverifikasi", "color": "#D97706", "swatch": "point"},
            ],
        },
        default_visible=False,
        default_opacity=0.92,
        is_temporal=True,
        sort_order=60,
        actor_user_id=actor_user_id,
    )


def create_flood_event(
    db: Session,
    *,
    region_code: str,
    title: str,
    event_start: datetime,
    event_end: datetime | None,
    time_precision: str,
    location_precision: str,
    lon: float | None,
    lat: float | None,
    geojson_geometry: dict[str, Any] | None,
    admin_area_id: UUID | None,
    location_description: str | None,
    description: str | None,
    source_type: str,
    source_reference: str,
    source_url: str | None,
    reported_depth_cm: float | None,
    reported_impacts: dict[str, Any] | None,
    verification_status: str,
    actor_user_id: UUID | None,
    request_id: str | None = None,
) -> tuple[FloodEvent, EventLinkSummary]:
    """Create a flood_event record with honest geometry & precision-guarded E2 linking."""
    region = _get_region(db, region_code)

    explicit_area_ids: list[UUID] = []
    geom_wkt: WKTElement
    if geojson_geometry is not None:
        geom_obj = shape(geojson_geometry)
        if not geom_obj.is_valid:
            geom_obj = geom_obj.buffer(0)
        geom_wkt = WKTElement(geom_obj.wkt, srid=4326)
        if admin_area_id is not None:
            explicit_area_ids.append(admin_area_id)
    elif lon is not None and lat is not None:
        geom_wkt = WKTElement(Point(lon, lat).wkt, srid=4326)
        if admin_area_id is not None:
            explicit_area_ids.append(admin_area_id)
    elif admin_area_id is not None:
        area = db.get(AdministrativeArea, admin_area_id)
        if area is None:
            raise ValueError("admin_area_id tidak ditemukan pada administrative_areas.")
        centroid_wkt: str = str(
            db.execute(
                text(
                    "SELECT ST_AsText(ST_PointOnSurface(geom)) "
                    "FROM public.administrative_areas WHERE id = :aid"
                ),
                {"aid": str(admin_area_id)},
            ).scalar_one()
        )
        geom_wkt = WKTElement(centroid_wkt, srid=4326)
        explicit_area_ids.append(admin_area_id)
    else:
        raise ValueError(
            "Lokasi kejadian wajib menyediakan koordinat (lon/lat), geometri GeoJSON, "
            "atau admin_area_id."
        )

    now = utc_now()
    event = FloodEvent(
        region_id=region.id,
        title=title.strip(),
        event_start=event_start,
        event_end=event_end,
        time_precision=time_precision,
        geom=geom_wkt,
        location_precision=location_precision,
        location_description=location_description,
        description=description,
        source_type=source_type,
        source_reference=source_reference.strip(),
        source_url=source_url,
        reported_at=now,
        reported_depth_cm=reported_depth_cm,
        reported_impacts=reported_impacts or {},
        verification_status=verification_status,
        verified_by=actor_user_id if verification_status == "verified" else None,
        verified_at=now if verification_status == "verified" else None,
        data_origin="reported",
        is_demo=False,
        created_by=actor_user_id,
    )
    db.add(event)
    db.flush()

    link_summary = link_flood_event_to_areas_and_hotspots(
        db,
        event,
        explicit_admin_area_ids=explicit_area_ids,
        linked_by=actor_user_id,
    )
    ensure_flood_events_layer_active(db, actor_user_id=actor_user_id)

    record_audit_log(
        db,
        action="flood_event.created",
        entity_type="flood_event",
        entity_id=str(event.id),
        actor_user_id=actor_user_id,
        request_id=request_id,
        details={
            "title": event.title,
            "location_precision": event.location_precision,
            "verification_status": event.verification_status,
            "linked_hotspots": len(link_summary.linked_hotspot_ids),
            "promoted_hotspots": len(link_summary.promoted_hotspot_ids),
        },
    )
    return event, link_summary


def import_flood_events_csv(
    db: Session,
    csv_path: Path,
    *,
    region_code: str = "karawang",
    actor_user_id: UUID | None = None,
) -> dict[str, Any]:
    """Import historical flood events from a structured CSV (PD-13 subset)."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"Berkas CSV kejadian banjir tidak ditemukan: {csv_path}")

    region = _get_region(db, region_code)
    area_by_code = {
        a.code: a.id
        for a in db.execute(
            select(AdministrativeArea).where(
                AdministrativeArea.region_id == region.id,
                AdministrativeArea.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    }
    area_by_name = {
        (a.level, a.name.strip().lower()): a.id
        for a in db.execute(
            select(AdministrativeArea).where(
                AdministrativeArea.region_id == region.id,
                AdministrativeArea.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    }

    created_count = 0
    linked_hotspots_total = 0
    promoted_hotspots_total = 0

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            title = (row.get("title") or "").strip()
            start_raw = (row.get("event_start") or "").strip()
            if not title or not start_raw:
                continue
            event_start = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
            if event_start.tzinfo is None:
                event_start = event_start.replace(tzinfo=UTC)
            end_raw = (row.get("event_end") or "").strip()
            event_end = None
            if end_raw:
                event_end = datetime.fromisoformat(end_raw.replace("Z", "+00:00"))
                if event_end.tzinfo is None:
                    event_end = event_end.replace(tzinfo=UTC)

            loc_precision = (row.get("location_precision") or "regency").strip()
            admin_code = (row.get("admin_code") or "").strip()
            admin_name = (row.get("admin_name") or "").strip().lower()
            admin_area_id = area_by_code.get(admin_code)
            if admin_area_id is None and admin_name:
                target_level = (
                    loc_precision
                    if loc_precision in {"regency", "district", "village"}
                    else "regency"
                )
                admin_area_id = area_by_name.get((target_level, admin_name))

            lon = float(row["lon"]) if (row.get("lon") or "").strip() else None
            lat = float(row["lat"]) if (row.get("lat") or "").strip() else None
            depth_raw = (row.get("reported_depth_cm") or "").strip()
            depth_cm = float(depth_raw) if depth_raw else None
            impacts_raw = (row.get("reported_impacts_json") or "").strip()
            impacts = json.loads(impacts_raw) if impacts_raw else {}

            _, summary = create_flood_event(
                db,
                region_code=region_code,
                title=title,
                event_start=event_start,
                event_end=event_end,
                time_precision=(row.get("time_precision") or "date").strip(),
                location_precision=loc_precision,
                lon=lon,
                lat=lat,
                geojson_geometry=None,
                admin_area_id=admin_area_id,
                location_description=(row.get("location_description") or None),
                description=(row.get("description") or None),
                source_type=(row.get("source_type") or "bnpb").strip(),
                source_reference=(row.get("source_reference") or csv_path.name).strip(),
                source_url=(row.get("source_url") or None),
                reported_depth_cm=depth_cm,
                reported_impacts=impacts,
                verification_status=(row.get("verification_status") or "unverified").strip(),
                actor_user_id=actor_user_id,
            )
            created_count += 1
            linked_hotspots_total += len(summary.linked_hotspot_ids)
            promoted_hotspots_total += len(summary.promoted_hotspot_ids)

    return {
        "events_created": created_count,
        "linked_hotspots_total": linked_hotspots_total,
        "promoted_hotspots_total": promoted_hotspots_total,
    }
