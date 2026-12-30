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
from app.geoprocessing.vector.ingest import verify_import_manifest
from app.modules.areas.models import AdministrativeArea
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import (
    _clean_str,
    _get_region,
    _parse_iso_datetime,
    _record_checks,
    _register_versioned_asset,
    _upsert_dataset,
    _upsert_map_layer,
)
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
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.storage.base import StorageBackend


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
    in_semp_raw = phys.get("in_river_sempadan")
    semp_pct_raw = phys.get("river_sempadan_overlap_pct")
    dem_src_raw = phys.get("dem_source")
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
        in_river_sempadan=in_semp_raw if isinstance(in_semp_raw, bool) else None,
        river_sempadan_overlap_pct=(
            float(semp_pct_raw) if isinstance(semp_pct_raw, (int, float)) else None
        ),
        dem_source=str(dem_src_raw) if isinstance(dem_src_raw, str) else None,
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
    dataset_slug: str = "karawang-flood-events-reported",
    dataset_name: str = "Histori Kejadian Banjir Karawang (BPBD & Input Analis)",
    provider: str = "BPBD Kabupaten Karawang / BNPB DIBI / Input Manual Analis",
    source_reference: str = "D-10 · BPBD Kab. Karawang & input manual",
    prototype_source: bool = False,
    limitations: str | None = None,
    asset_id: UUID | None = None,
) -> Any:
    """Register/activate karawang-flood-events dataset & layer once at least one event exists."""
    dataset = _upsert_dataset(
        db,
        slug=dataset_slug,
        name=dataset_name,
        description=(
            "Catatan kejadian banjir historis BPBD (survei lapangan & rekap 2023–2025) "
            "dan input manual analis/operator dengan pencatatan presisi lokasi & waktu jujur."
        ),
        provider=provider,
        source_type="file_delivery",
        source_reference=source_reference,
        source_url=None,
        data_type="vector",
        data_origin="reported",
        layer_group="flood_events_detection",
        spatial_resolution_m=None,
        resolution_note="Presisi lokasi bervariasi per laporan (regency/district/village/exact)",
        temporal_resolution="event",
        temporal_coverage_start=datetime.fromisoformat("2023-01-01T00:00:00+00:00"),
        temporal_coverage_end=utc_now(),
        native_crs="EPSG:4326",
        units=None,
        license_text="Internal Pemerintah Daerah Kabupaten Karawang (BPBD)",
        license_url=None,
        citation="BPBD Kabupaten Karawang & catatan internal platform.",
        limitations=limitations
        or (
            "Laporan tingkat kabupaten/kecamatan/desa tidak merepresentasikan titik presisi rumah "
            "dan tidak otomatis mengonfirmasi titik rawan genangan individual."
        ),
        visibility="internal",
        prototype_source=prototype_source,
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
        name="Histori Kejadian Banjir (BPBD & Input Manual)",
        group_code="flood_events_detection",
        dataset=dataset,
        current_asset_id=asset_id,
        layer_type="geojson",
        source_config={
            "endpoint": "/api/v1/flood-events?format=geojson&limit=2000",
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
    return dataset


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
    reported_at: datetime | None = None,
    import_asset_id: UUID | None = None,
    activate_layer: bool = True,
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
        reported_at=reported_at or now,
        reported_depth_cm=reported_depth_cm,
        reported_impacts=reported_impacts or {},
        verification_status=verification_status,
        verified_by=actor_user_id if verification_status == "verified" else None,
        verified_at=now if verification_status == "verified" else None,
        data_origin="reported",
        import_asset_id=import_asset_id,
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
    if activate_layer:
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
    csv_path: Path | None,
    *,
    region_code: str = "karawang",
    actor_user_id: UUID | None = None,
    manifest_path: Path | None = None,
    storage: StorageBackend | None = None,
    app_env: str = "local",
    force: bool = False,
) -> dict[str, Any]:
    """Import historical flood events from a structured CSV or manifest (D-10 / PD-13).

    Idempotent by (region_id, source_type, source_reference): existing records are skipped
    without creating duplicate events or E2 evidence links.
    """
    verified = None
    csv_artifact = None
    if manifest_path is not None:
        verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
        region_code = verified.region_code
        csv_artifact = next((a for a in verified.artifacts if a.asset_type == "csv"), None)
        if csv_artifact is None:
            raise FileNotFoundError(f"Manifest {manifest_path} tidak memiliki artifak CSV.")
        resolved_csv = csv_artifact.path
    else:
        if csv_path is None:
            raise ValueError("Wajib menyertakan --csv atau --manifest untuk import-events.")
        resolved_csv = csv_path

    if not resolved_csv.is_file():
        raise FileNotFoundError(f"Berkas CSV kejadian banjir tidak ditemukan: {resolved_csv}")

    region = _get_region(db, region_code)

    job = None
    asset_id: UUID | None = None
    dataset_id: UUID | None = None
    if verified is not None and csv_artifact is not None and storage is not None:
        job = start_job(
            db,
            job_type="event_import",
            parameters={
                "dataset_slug": verified.dataset_slug,
                "sha256": csv_artifact.sha256,
            },
            requested_by=actor_user_id,
            force=force,
        )
        src_meta = verified.raw.get("source") or {}
        acquired_at = _parse_iso_datetime(verified.raw.get("downloaded_at"))
        dataset = ensure_flood_events_layer_active(
            db,
            actor_user_id=actor_user_id,
            dataset_slug=verified.dataset_slug,
            dataset_name=_clean_str(src_meta.get("dataset_title"))
            or "Arsip Kejadian Banjir Historis BPBD Kabupaten Karawang",
            provider=str(src_meta.get("provider", "BPBD Kabupaten Karawang")),
            source_reference=_clean_str(src_meta.get("source_reference")) or verified.dataset_id,
            prototype_source=verified.prototype_source,
            limitations=verified.limitations,
        )
        asset = _register_versioned_asset(
            db,
            storage,
            dataset=dataset,
            asset_key="karawang_bpbd_flood_events",
            asset_type="csv",
            source_path=csv_artifact.path,
            app_env=app_env,
            sha256=csv_artifact.sha256,
            size_bytes=csv_artifact.size_bytes,
            crs_epsg=4326,
            source_crs="EPSG:4326",
            bbox_wgs84=None,
            resolution_m=None,
            acquisition_start=datetime.fromisoformat("2023-01-01T00:00:00+00:00"),
            acquisition_end=acquired_at,
            acquired_at=acquired_at,
            job_id=job.id,
            parameters={"region_code": region_code},
            raster_metadata=None,
            actor_user_id=actor_user_id,
        )
        asset_id = asset.id
        dataset_id = dataset.id
        ensure_flood_events_layer_active(
            db,
            actor_user_id=actor_user_id,
            dataset_slug=verified.dataset_slug,
            dataset_name=dataset.name,
            provider=dataset.provider,
            source_reference=dataset.source_reference or verified.dataset_id,
            prototype_source=verified.prototype_source,
            limitations=verified.limitations,
            asset_id=asset.id,
        )
        log_job_step(
            db,
            job_id=job.id,
            step="import_csv_rows",
            message=f"Memuat kejadian banjir dari {csv_artifact.filename} dengan idempotensi.",
            progress=30.0,
        )

    try:
        all_areas = (
            db.execute(
                select(AdministrativeArea).where(
                    AdministrativeArea.region_id == region.id,
                    AdministrativeArea.is_current.is_(True),
                )
            )
            .scalars()
            .all()
        )
        area_by_code = {a.code: a.id for a in all_areas}
        area_by_id = {a.id: a for a in all_areas}
        area_by_name = {(a.level, a.name.strip().lower()): a.id for a in all_areas}
        village_by_pair: dict[tuple[str, str], UUID] = {}
        for a in all_areas:
            if a.level == "village" and a.parent_id and a.parent_id in area_by_id:
                parent_name = area_by_id[a.parent_id].name.strip().lower()
                village_by_pair[(parent_name, a.name.strip().lower())] = a.id

        existing_keys = {
            (str(st), str(sr))
            for st, sr in db.execute(
                select(FloodEvent.source_type, FloodEvent.source_reference).where(
                    FloodEvent.region_id == region.id
                )
            ).all()
        }

        created_count = 0
        skipped_existing = 0
        linked_hotspots_set: set[UUID] = set()
        promoted_hotspots_set: set[UUID] = set()

        with resolved_csv.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                title = (row.get("title") or "").strip()
                start_raw = (row.get("event_start") or "").strip()
                if not title or not start_raw:
                    continue

                source_type = (row.get("source_type") or "bnpb").strip()
                source_ref = (row.get("source_reference") or resolved_csv.name).strip()
                if (source_type, source_ref) in existing_keys:
                    skipped_existing += 1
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
                rep_raw = (row.get("reported_at") or "").strip()
                reported_at = None
                if rep_raw:
                    reported_at = datetime.fromisoformat(rep_raw.replace("Z", "+00:00"))
                    if reported_at.tzinfo is None:
                        reported_at = reported_at.replace(tzinfo=UTC)

                loc_precision = (row.get("location_precision") or "regency").strip()
                admin_code = (row.get("admin_code") or "").strip()
                admin_name = (row.get("admin_name") or "").strip().lower()
                district_name = (row.get("district_name") or "").strip().lower()
                admin_area_id = area_by_code.get(admin_code)
                if (
                    admin_area_id is None
                    and loc_precision == "village"
                    and district_name
                    and admin_name
                ):
                    admin_area_id = village_by_pair.get((district_name, admin_name))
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
                    source_type=source_type,
                    source_reference=source_ref,
                    source_url=(row.get("source_url") or None),
                    reported_depth_cm=depth_cm,
                    reported_impacts=impacts,
                    verification_status=(row.get("verification_status") or "unverified").strip(),
                    actor_user_id=actor_user_id,
                    reported_at=reported_at,
                    import_asset_id=asset_id,
                    activate_layer=(job is None),
                )
                existing_keys.add((source_type, source_ref))
                created_count += 1
                linked_hotspots_set.update(summary.linked_hotspot_ids)
                promoted_hotspots_set.update(summary.promoted_hotspot_ids)

        result_payload: dict[str, Any] = {
            "events_created": created_count,
            "events_skipped_idempotent": skipped_existing,
            "linked_hotspots_total": len(linked_hotspots_set),
            "promoted_hotspots_total": len(promoted_hotspots_set),
        }
        if job is not None and verified is not None and dataset_id is not None:
            _record_checks(
                db,
                dataset_id=dataset_id,
                asset_id=asset_id,
                job_id=job.id,
                checks=list(verified.checks),
            )
            result_payload["job_id"] = str(job.id)
            result_payload["dataset_id"] = str(dataset_id)
            result_payload["asset_id"] = str(asset_id)
            complete_job(db, job, result_summary=result_payload)
        return result_payload
    except Exception as exc:
        if job is not None:
            fail_job(db, job, error_code=type(exc).__name__, error_message=str(exc))
        raise


def _linked_hotspot_ids_for_event(db: Session, event_id: UUID) -> set[UUID]:
    rows: list[Any] = list(
        db.execute(
            text(
                """
                SELECT DISTINCT hotspot_id
                FROM public.inundation_hotspot_evidence
                WHERE flood_event_id = :eid
                """
            ),
            {"eid": str(event_id)},
        )
        .scalars()
        .all()
    )
    return {UUID(str(hid)) for hid in rows}


def _recompute_hotspot_ids(db: Session, hotspot_ids: set[UUID]) -> int:
    count = 0
    for hid in hotspot_ids:
        hotspot = db.get(InundationHotspot, hid)
        if hotspot is not None:
            _recompute_hotspot_evidence_state(db, hotspot)
            count += 1
    return count


def update_flood_event(
    db: Session,
    event: FloodEvent,
    *,
    title: str | None = None,
    event_start: datetime | None = None,
    event_end: datetime | None = None,
    time_precision: str | None = None,
    location_precision: str | None = None,
    lon: float | None = None,
    lat: float | None = None,
    location_description: str | None = None,
    description: str | None = None,
    source_type: str | None = None,
    source_reference: str | None = None,
    source_url: str | None = None,
    reported_depth_cm: float | None = None,
    verification_status: str | None = None,
    verification_note: str | None = None,
    actor_user_id: UUID | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
) -> EventLinkSummary:
    """Update a flood event, re-link spatial areas/hotspots as needed, and record audit log."""
    if (lon is None) != (lat is None):
        raise ValueError("Koordinat lon dan lat harus dikirim bersamaan saat mengubah lokasi.")

    before_snapshot = {
        "title": event.title,
        "event_start": event.event_start.isoformat(),
        "location_precision": event.location_precision,
        "verification_status": event.verification_status,
        "reported_depth_cm": event.reported_depth_cm,
        "source_type": event.source_type,
        "source_reference": event.source_reference,
    }

    prev_hotspots = _linked_hotspot_ids_for_event(db, event.id)
    now = utc_now()
    spatial_changed = False

    if title is not None:
        cleaned = title.strip()
        if len(cleaned) < 3:
            raise ValueError("Judul kejadian minimal 3 karakter.")
        event.title = cleaned
    if event_start is not None:
        event.event_start = event_start
    if event_end is not None:
        if event_end < event.event_start:
            raise ValueError("Waktu selesai kejadian tidak boleh lebih awal dari waktu mulai.")
        event.event_end = event_end
    if time_precision is not None:
        event.time_precision = time_precision
    if location_precision is not None and location_precision != event.location_precision:
        event.location_precision = location_precision
        spatial_changed = True
    if lon is not None and lat is not None:
        event.geom = WKTElement(f"POINT({lon} {lat})", srid=4326)
        spatial_changed = True
    if location_description is not None:
        event.location_description = _clean_str(location_description)
    if description is not None:
        event.description = _clean_str(description)
    if source_type is not None:
        event.source_type = source_type
    if source_reference is not None:
        cleaned_ref = source_reference.strip()
        if len(cleaned_ref) < 2:
            raise ValueError("Rujukan sumber minimal 2 karakter.")
        event.source_reference = cleaned_ref
    if source_url is not None:
        event.source_url = _clean_str(source_url)
    if reported_depth_cm is not None:
        event.reported_depth_cm = reported_depth_cm
    if verification_note is not None:
        event.verification_note = _clean_str(verification_note)
    if verification_status is not None:
        event.verification_status = verification_status
        if verification_status in {"verified", "rejected"}:
            event.verified_by = actor_user_id
            event.verified_at = now
        elif verification_status == "unverified":
            event.verified_by = None
            event.verified_at = None

    event.updated_at = now
    db.flush()

    if spatial_changed:
        db.execute(
            text("DELETE FROM public.flood_event_areas WHERE flood_event_id = :eid"),
            {"eid": str(event.id)},
        )
        db.execute(
            text("DELETE FROM public.inundation_hotspot_evidence WHERE flood_event_id = :eid"),
            {"eid": str(event.id)},
        )
        db.flush()

    summary = link_flood_event_to_areas_and_hotspots(db, event, linked_by=actor_user_id)
    unlinked_hotspots = prev_hotspots - {UUID(str(h)) for h in summary.linked_hotspot_ids}
    if unlinked_hotspots:
        _recompute_hotspot_ids(db, unlinked_hotspots)
    # Also ensure already-linked hotspots recompute when status changed to rejected/unverified
    still_linked = prev_hotspots - unlinked_hotspots
    if still_linked:
        _recompute_hotspot_ids(db, still_linked)

    record_audit_log(
        db,
        action="flood_event.update",
        entity_type="flood_event",
        entity_id=str(event.id),
        actor_user_id=actor_user_id,
        request_id=request_id,
        ip_address=ip_address,
        details={
            "before": before_snapshot,
            "after": {
                "title": event.title,
                "event_start": event.event_start.isoformat(),
                "location_precision": event.location_precision,
                "verification_status": event.verification_status,
                "reported_depth_cm": event.reported_depth_cm,
                "source_type": event.source_type,
                "source_reference": event.source_reference,
                "verification_note": event.verification_note,
            },
        },
    )
    return summary


def verify_flood_event(
    db: Session,
    event: FloodEvent,
    *,
    verification_status: str,
    verification_note: str | None = None,
    actor_user_id: UUID | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
) -> EventLinkSummary:
    """Update flood event verification status and recompute linked hotspot evidence."""
    from_status = event.verification_status
    prev_hotspots = _linked_hotspot_ids_for_event(db, event.id)
    now = utc_now()

    event.verification_status = verification_status
    if verification_note is not None:
        event.verification_note = _clean_str(verification_note)
    if verification_status in {"verified", "rejected"}:
        event.verified_by = actor_user_id
        event.verified_at = now
    elif verification_status == "unverified":
        event.verified_by = None
        event.verified_at = None
    event.updated_at = now
    db.flush()

    summary = link_flood_event_to_areas_and_hotspots(db, event, linked_by=actor_user_id)
    all_affected = prev_hotspots | {UUID(str(h)) for h in summary.linked_hotspot_ids}
    if all_affected:
        _recompute_hotspot_ids(db, all_affected)

    record_audit_log(
        db,
        action="flood_event.verify",
        entity_type="flood_event",
        entity_id=str(event.id),
        actor_user_id=actor_user_id,
        request_id=request_id,
        ip_address=ip_address,
        details={
            "from_status": from_status,
            "to_status": verification_status,
            "verification_note": event.verification_note,
        },
    )
    return summary


def delete_flood_event(
    db: Session,
    event: FloodEvent,
    *,
    reason: str | None = None,
    actor_user_id: UUID | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
) -> int:
    """Delete a flood event and recompute all previously linked hotspots."""
    prev_hotspots = _linked_hotspot_ids_for_event(db, event.id)
    snapshot = {
        "title": event.title,
        "event_start": event.event_start.isoformat(),
        "location_precision": event.location_precision,
        "verification_status": event.verification_status,
        "source_type": event.source_type,
        "source_reference": event.source_reference,
        "reason": _clean_str(reason),
    }
    event_id_str = str(event.id)

    db.execute(
        text("DELETE FROM public.inundation_hotspot_evidence WHERE flood_event_id = :eid"),
        {"eid": event_id_str},
    )
    db.delete(event)
    db.flush()

    recomputed = _recompute_hotspot_ids(db, prev_hotspots)

    record_audit_log(
        db,
        action="flood_event.delete",
        entity_type="flood_event",
        entity_id=event_id_str,
        actor_user_id=actor_user_id,
        request_id=request_id,
        ip_address=ip_address,
        details=snapshot,
    )
    return recomputed
