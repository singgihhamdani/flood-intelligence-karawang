"""Enrich active inundation hotspots with official RTRW 2025 land context (D-14 & D-15)."""

from __future__ import annotations

import gc
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")

import geopandas as gpd
from shapely import prepare as shapely_prepare
from shapely import wkb
from shapely.ops import unary_union
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.geoprocessing.vector.ingest import (
    ImportValidationError,
    prepare_vector_geodataframe,
    verify_import_manifest,
)
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import (
    _clean_str,
    _get_region,
    _parse_iso_datetime,
    _record_checks,
    _region_expected_bbox,
    _register_versioned_asset,
    _upsert_dataset,
)
from app.modules.hotspots.classifier import (
    build_hotspot_explanation,
    classify_land_context,
    derive_hotspot_flags,
)
from app.modules.hotspots.models import InundationHotspot
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.storage.base import StorageBackend


def refresh_hotspots_river_distance(db: Session, region_id: UUID, metric_epsg: int = 32748) -> int:
    """Recompute physical_indicators.distance_to_river_min_m against current public.rivers."""
    rows = db.execute(
        text(
            """
            SELECT
                h.id,
                (
                    SELECT ROUND(
                        MIN(
                            ST_Distance(
                                ST_Transform(h.geom, :epsg),
                                ST_Transform(r.geom, :epsg)
                            )
                        )::numeric,
                        1
                    )::double precision
                    FROM public.rivers r
                    WHERE r.region_id = h.region_id
                      AND r.is_current = true
                      AND r.geom && ST_Expand(h.geom, 0.05)
                ) AS min_dist_m
            FROM public.inundation_hotspots h
            WHERE h.region_id = :rid
              AND h.is_current = true
            """
        ),
        {"rid": str(region_id), "epsg": metric_epsg},
    ).all()

    updated = 0
    for hid_raw, dist_val in rows:
        if not isinstance(dist_val, (int, float)):
            continue
        hs = db.get(InundationHotspot, UUID(str(hid_raw)))
        if hs is None:
            continue
        phys = dict(hs.physical_indicators or {})
        new_dist = round(float(dist_val), 1)
        old_dist = phys.get("distance_to_river_min_m")
        if old_dist is not None and abs(float(old_dist) - new_dist) < 0.1:
            continue

        phys["distance_to_river_min_m"] = new_dist
        phys["distance_to_river_source"] = "public.rivers (is_current=true, EPSG:32748)"
        hs.physical_indicators = phys

        lf = dict(hs.land_fractions or {})
        fs = float(lf.get("frac_settlement") or 0.0)
        fc = max(float(lf.get("frac_cropland") or 0.0), float(lf.get("rtrw_kp2b_cropland") or 0.0))
        fa = max(float(lf.get("frac_aquaculture") or 0.0), float(lf.get("rtrw_aquaculture") or 0.0))
        hm = float(phys["hand_mean_m"]) if phys.get("hand_mean_m") is not None else None
        sm = float(phys["slope_mean_deg"]) if phys.get("slope_mean_deg") is not None else None

        new_flags = derive_hotspot_flags(
            observation_count=hs.observation_count,
            land_context=hs.land_context,
            frac_settlement=fs,
            frac_cropland=fc,
            frac_aquaculture=fa,
            hand_mean_m=hm,
            distance_to_river_min_m=new_dist,
            slope_mean_deg=sm,
        )
        hs.flags = new_flags
        hs.explanation = build_hotspot_explanation(
            evidence_class=hs.evidence_class,
            land_context=hs.land_context,
            observation_count=hs.observation_count,
            detection_count=hs.detection_count,
            frequency_ratio=hs.frequency_ratio,
            reported_event_count=hs.reported_event_count,
            hand_mean_m=hm,
            slope_mean_deg=sm,
            distance_to_river_min_m=new_dist,
            flags=new_flags,
            review_status=hs.review_status,
        )
        updated += 1

    db.flush()
    return updated


@dataclass(frozen=True)
class LandEnrichmentResult:
    job_id: UUID
    dataset_id: UUID
    asset_id: UUID
    hotspots_evaluated: int
    reclassified_count: int
    by_land_context: dict[str, int]
    area_links_refreshed: int


def enrich_hotspots_with_rtrw_land_context(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> LandEnrichmentResult:
    """Intersect active hotspots with official RTRW 2025 KP2B/Tambak polygons & refresh areas."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)
    gpkg_artifact = verified.artifacts[0]

    job = start_job(
        db,
        job_type="quality_check",
        parameters={
            "target": "rtrw_land_context_enrichment",
            "dataset_slug": verified.dataset_slug,
            "sha256": gpkg_artifact.sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        src_meta = verified.raw.get("source") or {}
        expected_bbox = _region_expected_bbox(db, region, scope="admin")
        gdf_raw = gpd.read_file(gpkg_artifact.path, layer="land_context")
        prep = prepare_vector_geodataframe(
            gdf_raw,
            geometry_family="polygon",
            metric_epsg=region.metric_epsg,
            expected_extent_bbox=expected_bbox,
            dedupe_column="source_feature_id",
            required_columns=("zone_class",),
        )
        all_checks = list(verified.checks) + prep.checks
        acquired_at = _parse_iso_datetime(verified.raw.get("downloaded_at"))

        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name=_clean_str(src_meta.get("dataset_title"))
            or "Konteks Lahan Resmi RTRW 2025 (KP2B & Tambak)",
            description=_clean_str(src_meta.get("description"))
            or "Poligon resmi Pola Ruang RTRW 2025 untuk pemisahan sawah KP2B & tambak.",
            provider=str(src_meta.get("provider", "Pemkab Karawang (RTRW 2025)")),
            source_type="file_delivery",
            source_reference=_clean_str(src_meta.get("source_reference")) or verified.dataset_id,
            source_url=None,
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="inundation_hotspots",
            spatial_resolution_m=None,
            resolution_note="Skala 1:50.000 (RTRW Kabupaten Karawang 2025)",
            temporal_resolution="static",
            temporal_coverage_start=None,
            temporal_coverage_end=acquired_at,
            native_crs=prep.source_crs,
            units="ha",
            license_text=str(src_meta.get("license", "Internal Pemkab Karawang")),
            license_url=None,
            citation=_clean_str(src_meta.get("citation")),
            limitations=verified.limitations,
            visibility=verified.visibility,
            prototype_source=verified.prototype_source,
            bbox_wgs84=prep.bbox_wgs84,
            acquired_at=acquired_at,
            actor_user_id=requested_by,
        )

        asset = _register_versioned_asset(
            db,
            storage,
            dataset=dataset,
            asset_key="karawang_rtrw2025_land_context",
            asset_type="geopackage",
            source_path=gpkg_artifact.path,
            app_env=app_env,
            sha256=gpkg_artifact.sha256,
            size_bytes=gpkg_artifact.size_bytes,
            crs_epsg=4326,
            source_crs=prep.source_crs,
            bbox_wgs84=prep.bbox_wgs84,
            resolution_m=None,
            acquisition_start=None,
            acquisition_end=acquired_at,
            acquired_at=acquired_at,
            job_id=job.id,
            parameters={"metric_epsg": region.metric_epsg},
            raster_metadata=None,
            actor_user_id=requested_by,
        )

        log_job_step(
            db,
            job_id=job.id,
            step="compute_rtrw_overlaps",
            message="Menghitung irisan hotspot aktif terhadap poligon Tambak (D-15) & KP2B (D-14).",
            progress=35.0,
        )

        gdf_metric = prep.gdf.to_crs(epsg=region.metric_epsg)
        aqua_df = (
            gdf_metric[gdf_metric["zone_class"] == "aquaculture"][["geometry"]]
            .explode(index_parts=False)
            .reset_index(drop=True)
        )
        kp2b_df = (
            gdf_metric[gdf_metric["zone_class"] == "cropland_kp2b"][["geometry"]]
            .explode(index_parts=False)
            .reset_index(drop=True)
        )
        builtup_df = (
            gdf_metric[gdf_metric["zone_class"] == "builtup_rtrw"][["geometry"]]
            .explode(index_parts=False)
            .reset_index(drop=True)
        )
        # Release full source GeoDataFrames immediately to stay well below container RAM limits.
        del gdf_raw, prep, gdf_metric
        gc.collect()

        aqua_geoms = aqua_df.geometry.tolist()
        kp2b_geoms = kp2b_df.geometry.tolist()
        builtup_geoms = builtup_df.geometry.tolist()
        for g in aqua_geoms:
            shapely_prepare(g)
        for g in kp2b_geoms:
            shapely_prepare(g)
        for g in builtup_geoms:
            shapely_prepare(g)
        aqua_sindex = aqua_df.sindex if len(aqua_df) > 0 else None
        kp2b_sindex = kp2b_df.sindex if len(kp2b_df) > 0 else None
        builtup_sindex = builtup_df.sindex if len(builtup_df) > 0 else None

        # Fetch only hotspot IDs first, then stream geometries & ORM rows in small batches
        # to prevent memory spikes inside memory-capped Docker API containers.
        hs_ids = [
            str(r[0])
            for r in db.execute(
                text(
                    """
                    SELECT id
                    FROM public.inundation_hotspots
                    WHERE region_id = :rid AND is_current = true
                    ORDER BY id
                    """
                ),
                {"rid": str(region.id)},
            ).all()
        ]

        reclassified = 0
        counts_by_ctx: dict[str, int] = {}
        batch_size = 200

        def _overlap_fraction(
            geom_m: Any, hs_area: float, sindex: Any, geoms: list[Any]
        ) -> float:
            if sindex is None:
                return 0.0
            cand_idx = list(sindex.intersection(geom_m.bounds))
            if not cand_idx:
                return 0.0
            inter_parts = [
                geom_m.intersection(geoms[i])
                for i in cand_idx
                if geoms[i].intersects(geom_m)
            ]
            if not inter_parts:
                return 0.0
            return min(1.0, float(unary_union(inter_parts).area) / hs_area)

        for offset in range(0, len(hs_ids), batch_size):
            batch_ids = hs_ids[offset : offset + batch_size]
            batch_rows = db.execute(
                text(
                    """
                    SELECT id, ST_AsBinary(ST_Transform(geom, :epsg)) AS geom_wkb
                    FROM public.inundation_hotspots
                    WHERE id = ANY(CAST(:ids AS uuid[]))
                    """
                ),
                {"epsg": region.metric_epsg, "ids": batch_ids},
            ).all()

            batch_orm_objs: list[InundationHotspot] = []
            for hid_raw, geom_bytes in batch_rows:
                hs = db.get(InundationHotspot, UUID(str(hid_raw)))
                if hs is None:
                    continue
                batch_orm_objs.append(hs)
                if not isinstance(geom_bytes, (bytes, bytearray, memoryview)):
                    continue
                geom_m = wkb.loads(bytes(geom_bytes))
                hs_area = float(geom_m.area)
                if hs_area <= 0:
                    continue

                frac_aqua_rtrw = _overlap_fraction(geom_m, hs_area, aqua_sindex, aqua_geoms)
                frac_kp2b_rtrw = _overlap_fraction(geom_m, hs_area, kp2b_sindex, kp2b_geoms)
                frac_builtup_rtrw = _overlap_fraction(
                    geom_m, hs_area, builtup_sindex, builtup_geoms
                )

                lf: dict[str, Any] = dict(hs.land_fractions or {})
                fs_wc = float(lf.get("frac_settlement") or 0.0)
                fc_wc = float(lf.get("frac_cropland") or 0.0)
                fa_wc = float(lf.get("frac_aquaculture") or 0.0)
                fo = float(lf.get("frac_other") or 0.0)

                # Record RTRW 2025 zoning overlap for transparency, without overwriting
                # physical WorldCover rice fields with future builtup_rtrw zoning.
                eff_aqua = max(fa_wc, round(frac_aqua_rtrw, 4))
                eff_crop = max(fc_wc, round(frac_kp2b_rtrw, 4))
                lf["rtrw_aquaculture"] = round(frac_aqua_rtrw, 4)
                lf["rtrw_kp2b_cropland"] = round(frac_kp2b_rtrw, 4)
                lf["rtrw_builtup"] = round(frac_builtup_rtrw, 4)
                lf["frac_aquaculture"] = round(eff_aqua, 4)
                lf.pop("aquaculture", None)

                exp_summary = hs.exposure_summary or {}
                est_buildings = int(exp_summary.get("estimated_buildings") or 0)
                new_ctx = classify_land_context(
                    frac_settlement=fs_wc,
                    frac_cropland=eff_crop,
                    frac_aquaculture=eff_aqua,
                    frac_other=fo,
                    exposed_buildings_count=est_buildings,
                )
                if new_ctx != hs.land_context:
                    reclassified += 1

                phys = hs.physical_indicators or {}
                hand_mean = (
                    float(phys["hand_mean_m"]) if phys.get("hand_mean_m") is not None else None
                )
                slope_mean = (
                    float(phys["slope_mean_deg"])
                    if phys.get("slope_mean_deg") is not None
                    else None
                )
                dist_river = (
                    float(phys["distance_to_river_min_m"])
                    if phys.get("distance_to_river_min_m") is not None
                    else None
                )

                new_flags = derive_hotspot_flags(
                    observation_count=hs.observation_count,
                    land_context=new_ctx,
                    frac_settlement=fs_wc,
                    frac_cropland=eff_crop,
                    frac_aquaculture=eff_aqua,
                    hand_mean_m=hand_mean,
                    distance_to_river_min_m=dist_river,
                    slope_mean_deg=slope_mean,
                )

                hs.land_fractions = lf
                hs.land_context = new_ctx
                hs.flags = new_flags
                hs.explanation = build_hotspot_explanation(
                    evidence_class=hs.evidence_class,
                    land_context=new_ctx,
                    observation_count=hs.observation_count,
                    detection_count=hs.detection_count,
                    frequency_ratio=hs.frequency_ratio,
                    reported_event_count=hs.reported_event_count,
                    hand_mean_m=hand_mean,
                    slope_mean_deg=slope_mean,
                    distance_to_river_min_m=dist_river,
                    flags=new_flags,
                    review_status=hs.review_status,
                )
                counts_by_ctx[new_ctx] = counts_by_ctx.get(new_ctx, 0) + 1

            db.flush()
            for hs_obj in batch_orm_objs:
                db.expunge(hs_obj)
            del batch_rows, batch_orm_objs

        del aqua_df, kp2b_df, builtup_df, aqua_geoms, kp2b_geoms, builtup_geoms
        gc.collect()

        # Refresh inundation_hotspot_areas against updated D-01 administrative boundaries
        log_job_step(
            db,
            job_id=job.id,
            step="refresh_area_links",
            message="Menyegarkan tautan irisan titik rawan terhadap batas desa D-01 terbaru.",
            progress=80.0,
        )
        db.execute(
            text(
                """
                DELETE FROM public.inundation_hotspot_areas ha
                USING public.inundation_hotspots h
                WHERE ha.hotspot_id = h.id
                  AND h.region_id = :rid
                  AND h.is_current = true
                """
            ),
            {"rid": str(region.id)},
        )
        db.execute(
            text(
                """
                INSERT INTO public.inundation_hotspot_areas (hotspot_id, admin_area_id, overlap_m2)
                SELECT
                    h.id,
                    a.id,
                    ROUND(
                        ST_Area(
                            ST_Intersection(
                                ST_Transform(h.geom, :epsg),
                                ST_Transform(a.geom, :epsg)
                            )
                        )::numeric,
                        2
                    )::double precision AS overlap_m2
                FROM public.inundation_hotspots h
                JOIN public.administrative_areas a
                  ON a.region_id = h.region_id
                 AND a.is_current = true
                 AND ST_Intersects(h.geom, a.geom)
                WHERE h.region_id = :rid
                  AND h.is_current = true
                """
            ),
            {"rid": str(region.id), "epsg": region.metric_epsg},
        )
        # Re-sync within_region flag against current D-01 regency polygon
        db.execute(
            text(
                """
                UPDATE public.inundation_hotspots h
                SET within_region = EXISTS (
                    SELECT 1
                    FROM public.administrative_areas a
                    WHERE a.region_id = h.region_id
                      AND a.level = 'regency'
                      AND a.is_current = true
                      AND ST_Intersects(a.geom, h.geom)
                )
                WHERE h.region_id = :rid AND h.is_current = true
                """
            ),
            {"rid": str(region.id)},
        )
        area_links_count = int(
            db.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM public.inundation_hotspot_areas ha
                    JOIN public.inundation_hotspots h ON h.id = ha.hotspot_id
                    WHERE h.region_id = :rid AND h.is_current = true
                    """
                ),
                {"rid": str(region.id)},
            ).scalar_one()
        )

        quality_status = _record_checks(
            db, dataset_id=dataset.id, asset_id=asset.id, job_id=job.id, checks=all_checks
        )
        dataset.quality_status = quality_status
        dataset.status = "available"

        record_audit_log(
            db,
            action="hotspots.land_context_enriched",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "hotspots_evaluated": len(hs_ids),
                "reclassified_count": reclassified,
                "by_land_context": counts_by_ctx,
                "area_links_refreshed": area_links_count,
            },
        )
        db.execute(text("ANALYZE public.inundation_hotspots"))
        db.execute(text("ANALYZE public.inundation_hotspot_areas"))

        result = LandEnrichmentResult(
            job_id=job.id,
            dataset_id=dataset.id,
            asset_id=asset.id,
            hotspots_evaluated=len(hs_ids),
            reclassified_count=reclassified,
            by_land_context=counts_by_ctx,
            area_links_refreshed=area_links_count,
        )
        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "asset_id": str(asset.id),
                "hotspots_evaluated": result.hotspots_evaluated,
                "reclassified_count": result.reclassified_count,
                "by_land_context": result.by_land_context,
                "area_links_refreshed": result.area_links_refreshed,
            },
        )
        return result
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise
