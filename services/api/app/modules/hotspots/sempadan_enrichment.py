"""Import official RTRW 2025 Sempadan Sungai (KSMPDN=K09B) & enrich active hotspots."""

from __future__ import annotations

import gc
import os
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")

import geopandas as gpd
from shapely import prepare as shapely_prepare
from shapely import wkb
from shapely.ops import unary_union
from sqlalchemy import select, text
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
    _upsert_map_layer,
)
from app.modules.catalog.models import MapLayer
from app.modules.hotspots.classifier import build_hotspot_explanation
from app.modules.hotspots.models import InundationHotspot
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.storage.base import StorageBackend

SEMPADAN_DATASET_SLUG = "karawang-rtrw2025-sempadan-sungai"
SEMPADAN_LAYER_SLUG = "karawang-sempadan-sungai-rtrw"
SEMPADAN_DISPLAY_ASSET_KEY = "karawang_rtrw2025_sempadan_sungai_display"
DEPRECATED_DIST_RIVER_LAYER_SLUG = "karawang-dist-river-30m"


@dataclass(frozen=True)
class SempadanEnrichmentResult:
    job_id: UUID
    dataset_id: UUID
    gpkg_asset_id: UUID
    geojson_asset_id: UUID
    layer_slug: str
    sempadan_feature_count: int
    hotspots_evaluated: int
    hotspots_in_sempadan: int
    deprecated_dist_river_layer: bool


def import_and_enrich_sempadan_sungai(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> SempadanEnrichmentResult:
    """Import official RTRW 2025 Sempadan Sungai (K09B), replace distance-to-river layer,
    and enrich every active hotspot with official Sempadan Sungai overlap indicators."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)

    gpkg_artifact = next((a for a in verified.artifacts if a.asset_type == "geopackage"), None)
    geojson_artifact = next((a for a in verified.artifacts if a.asset_type == "geojson"), None)
    if gpkg_artifact is None or geojson_artifact is None:
        raise ImportValidationError(
            "sempadan-manifest-missing-artifacts",
            "Manifest Sempadan Sungai wajib menyertakan 1 artefak geopackage "
            "dan 1 artefak geojson.",
        )

    job = start_job(
        db,
        job_type="vector_import",
        parameters={
            "target": "rtrw_sempadan_sungai",
            "dataset_slug": verified.dataset_slug,
            "sha256": gpkg_artifact.sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        src_meta = verified.raw.get("source") or {}
        expected_bbox = _region_expected_bbox(db, region, scope="admin")
        gdf_raw = gpd.read_file(gpkg_artifact.path, layer="sempadan_sungai")
        prep = prepare_vector_geodataframe(
            gdf_raw,
            geometry_family="polygon",
            metric_epsg=region.metric_epsg,
            expected_extent_bbox=expected_bbox,
            dedupe_column="source_feature_id",
            required_columns=("ksmpdn_code", "sempadan_label"),
        )
        all_checks = list(verified.checks) + prep.checks
        acquired_at = _parse_iso_datetime(verified.raw.get("downloaded_at"))
        feature_count = len(prep.gdf)

        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name=_clean_str(src_meta.get("dataset_title")) or "Sempadan Sungai (RTRW 2025)",
            description=_clean_str(src_meta.get("description"))
            or (
                "Poligon resmi Ketentuan Khusus Kawasan Sempadan Sungai (KSMPDN=K09B) dari "
                "Rencana Pola Ruang RTRW Kabupaten Karawang 2025."
            ),
            provider=str(src_meta.get("provider", "Pemkab Karawang (RTRW 2025)")),
            source_type="file_delivery",
            source_reference=_clean_str(src_meta.get("source_reference")) or verified.dataset_id,
            source_url=None,
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="rivers_hydrology",
            spatial_resolution_m=None,
            resolution_note="Skala 1:50.000 (RTRW Kabupaten Karawang 2025 · KSMPDN=K09B)",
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

        gpkg_asset = _register_versioned_asset(
            db,
            storage,
            dataset=dataset,
            asset_key="karawang_rtrw2025_sempadan_sungai",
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
            parameters={"metric_epsg": region.metric_epsg, "ksmpdn_code": "K09B"},
            raster_metadata=None,
            actor_user_id=requested_by,
        )

        geojson_asset = _register_versioned_asset(
            db,
            storage,
            dataset=dataset,
            asset_key=SEMPADAN_DISPLAY_ASSET_KEY,
            asset_type="geojson",
            source_path=geojson_artifact.path,
            app_env=app_env,
            sha256=geojson_artifact.sha256,
            size_bytes=geojson_artifact.size_bytes,
            crs_epsg=4326,
            source_crs="EPSG:4326",
            bbox_wgs84=prep.bbox_wgs84,
            resolution_m=None,
            acquisition_start=None,
            acquisition_end=acquired_at,
            acquired_at=acquired_at,
            job_id=job.id,
            parameters={"simplified_deg": 0.00012, "ksmpdn_code": "K09B"},
            raster_metadata=None,
            actor_user_id=requested_by,
        )

        qa_summary = verified.raw.get("qa_summary") or {}
        total_area_ha = qa_summary.get("total_area_ha")
        area_label = (
            f" ({float(total_area_ha):,.0f} ha)".replace(",", ".")
            if isinstance(total_area_ha, (int, float))
            else ""
        )

        layer = _upsert_map_layer(
            db,
            slug=SEMPADAN_LAYER_SLUG,
            name="Sempadan Sungai (RTRW 2025)",
            group_code="rivers_hydrology",
            dataset=dataset,
            current_asset_id=geojson_asset.id,
            layer_type="geojson",
            source_config={
                "endpoint": "/api/v1/hydrological-units/sempadan-sungai?format=geojson",
                "geometry_type": "polygon",
            },
            style={
                "fillColor": "#0D9488",
                "fillOpacity": 0.28,
                "lineColor": "#0F766E",
                "lineWidth": 1.3,
            },
            legend={
                "title": "Sempadan Sungai (RTRW 2025)",
                "items": [
                    {
                        "label": f"Zona Sempadan Sungai · K09B{area_label}",
                        "color": "#0D9488",
                        "swatch": "fill",
                    }
                ],
            },
            default_visible=False,
            default_opacity=0.72,
            sort_order=22,
            actor_user_id=requested_by,
        )

        # Archive legacy distance-to-river raster layer so Map Explorer & layers registry drop it.
        deprecated_dist = False
        old_dist_layer = db.execute(
            select(MapLayer).where(MapLayer.slug == DEPRECATED_DIST_RIVER_LAYER_SLUG)
        ).scalar_one_or_none()
        if old_dist_layer is not None and old_dist_layer.status != "archived":
            old_dist_layer.status = "archived"
            old_dist_layer.published_at = None
            old_dist_layer.default_visible = False
            deprecated_dist = True

        log_job_step(
            db,
            job_id=job.id,
            step="enrich_hotspots_sempadan",
            message=(
                f"Menghitung irisan {feature_count} poligon Sempadan Sungai (K09B) terhadap "
                "hotspot aktif pada EPSG:32748."
            ),
            progress=40.0,
        )

        gdf_metric = prep.gdf.to_crs(epsg=region.metric_epsg)
        semp_df = gdf_metric[["geometry"]].explode(index_parts=False).reset_index(drop=True)
        del gdf_raw, prep, gdf_metric
        gc.collect()

        semp_geoms = semp_df.geometry.tolist()
        for g in semp_geoms:
            shapely_prepare(g)
        semp_sindex = semp_df.sindex if len(semp_df) > 0 else None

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

        in_sempadan_count = 0
        batch_size = 200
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

                overlap_m2 = 0.0
                if semp_sindex is not None:
                    cand_idx = list(semp_sindex.intersection(geom_m.bounds))
                    if cand_idx:
                        inter_parts = [
                            geom_m.intersection(semp_geoms[i])
                            for i in cand_idx
                            if semp_geoms[i].intersects(geom_m)
                        ]
                        if inter_parts:
                            overlap_m2 = float(unary_union(inter_parts).area)

                overlap_pct = round(min(100.0, (overlap_m2 / hs_area) * 100.0), 1)
                overlap_ha = round(overlap_m2 / 10000.0, 2)
                in_semp = overlap_m2 > 0.0
                if in_semp:
                    in_sempadan_count += 1

                phys = dict(hs.physical_indicators or {})
                phys["in_river_sempadan"] = in_semp
                phys["river_sempadan_overlap_pct"] = overlap_pct
                phys["river_sempadan_overlap_ha"] = overlap_ha
                phys["river_sempadan_source"] = (
                    "RTRW Kab. Karawang 2025 (KSMPDN=K09B · Sempadan Sungai)"
                )
                hs.physical_indicators = phys
                hand_v = phys.get("hand_mean_m")
                slope_v = phys.get("slope_mean_deg")
                dist_v = phys.get("distance_to_river_min_m")
                dem_src = phys.get("dem_source")
                hs.explanation = build_hotspot_explanation(
                    evidence_class=hs.evidence_class,
                    land_context=hs.land_context,
                    observation_count=hs.observation_count,
                    detection_count=hs.detection_count,
                    frequency_ratio=hs.frequency_ratio,
                    reported_event_count=hs.reported_event_count,
                    hand_mean_m=float(hand_v) if isinstance(hand_v, (int, float)) else None,
                    slope_mean_deg=float(slope_v) if isinstance(slope_v, (int, float)) else None,
                    distance_to_river_min_m=(
                        float(dist_v) if isinstance(dist_v, (int, float)) else None
                    ),
                    flags=list(hs.flags or []),
                    review_status=hs.review_status,
                    in_river_sempadan=in_semp,
                    river_sempadan_overlap_pct=overlap_pct,
                    dem_source=str(dem_src) if isinstance(dem_src, str) else None,
                )

            db.flush()
            for obj in batch_orm_objs:
                db.expunge(obj)
            del batch_rows, batch_orm_objs

        quality_status = _record_checks(
            db,
            dataset_id=dataset.id,
            asset_id=gpkg_asset.id,
            job_id=job.id,
            checks=all_checks,
        )
        dataset.quality_status = quality_status
        dataset.status = "available"

        record_audit_log(
            db,
            actor_user_id=requested_by,
            action="dataset.import_sempadan_sungai",
            entity_type="dataset",
            entity_id=str(dataset.id),
            details={
                "dataset_slug": dataset.slug,
                "layer_slug": layer.slug,
                "sempadan_feature_count": feature_count,
                "hotspots_evaluated": len(hs_ids),
                "hotspots_in_sempadan": in_sempadan_count,
                "deprecated_dist_river_layer": deprecated_dist,
            },
        )

        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "layer_slug": layer.slug,
                "sempadan_feature_count": feature_count,
                "hotspots_evaluated": len(hs_ids),
                "hotspots_in_sempadan": in_sempadan_count,
                "deprecated_dist_river_layer": deprecated_dist,
            },
        )
        db.commit()

        return SempadanEnrichmentResult(
            job_id=job.id,
            dataset_id=dataset.id,
            gpkg_asset_id=gpkg_asset.id,
            geojson_asset_id=geojson_asset.id,
            layer_slug=layer.slug,
            sempadan_feature_count=feature_count,
            hotspots_evaluated=len(hs_ids),
            hotspots_in_sempadan=in_sempadan_count,
            deprecated_dist_river_layer=deprecated_dist,
        )
    except Exception as exc:
        db.rollback()
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        db.commit()
        raise
