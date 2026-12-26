"""N6 Exposure input importer (Open Buildings + WorldPop) & PostGIS EPSG:32748 overlay engine."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import rasterio
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon, shape
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.geoprocessing.vector.ingest import ImportValidationError, verify_import_manifest
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import (
    _ensure_methodology,
    _get_region,
    _register_n4_and_n6_raster_layers,
    _register_versioned_asset,
    _upsert_dataset,
    _upsert_map_layer,
)
from app.modules.catalog.models import AnalysisRun, AnalysisRunInput, DataAsset, Dataset
from app.modules.hotspots.classifier import (
    build_hotspot_explanation,
    classify_land_context,
    derive_hotspot_flags,
)
from app.modules.hotspots.models import InundationHotspot
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.storage.base import StorageBackend


def sync_exposure_inputs_admin_areas(db: Session, region_id: UUID) -> tuple[int, int]:
    """Re-align buildings and population_grids admin_area_id to current D-01 villages."""
    bldg_res = db.execute(
        text(
            """
            UPDATE public.buildings b
            SET admin_area_id = matched.area_id
            FROM (
                SELECT
                    b0.id AS bldg_id,
                    v.id AS area_id
                FROM public.buildings b0
                LEFT JOIN LATERAL (
                    SELECT aa.id
                    FROM public.administrative_areas aa
                    WHERE aa.region_id = :rid
                      AND aa.level = 'village'
                      AND aa.is_current = true
                      AND ST_Intersects(aa.geom, ST_PointOnSurface(b0.geom))
                    ORDER BY ST_Covers(aa.geom, ST_PointOnSurface(b0.geom)) DESC, aa.code ASC
                    LIMIT 1
                ) v ON true
                WHERE b0.region_id = :rid
                  AND b0.admin_area_id IS DISTINCT FROM v.id
            ) matched
            WHERE b.id = matched.bldg_id
            """
        ),
        {"rid": str(region_id)},
    )
    pop_res = db.execute(
        text(
            """
            UPDATE public.population_grids p
            SET admin_area_id = matched.area_id
            FROM (
                SELECT
                    p0.id AS pop_id,
                    v.id AS area_id
                FROM public.population_grids p0
                LEFT JOIN LATERAL (
                    SELECT aa.id
                    FROM public.administrative_areas aa
                    WHERE aa.region_id = :rid
                      AND aa.level = 'village'
                      AND aa.is_current = true
                      AND ST_Intersects(aa.geom, ST_PointOnSurface(p0.geom))
                    ORDER BY ST_Covers(aa.geom, ST_PointOnSurface(p0.geom)) DESC, aa.code ASC
                    LIMIT 1
                ) v ON true
                WHERE p0.region_id = :rid
                  AND p0.admin_area_id IS DISTINCT FROM v.id
            ) matched
            WHERE p.id = matched.pop_id
            """
        ),
        {"rid": str(region_id)},
    )
    db.flush()
    return (
        int(getattr(bldg_res, "rowcount", 0) or 0),
        int(getattr(pop_res, "rowcount", 0) or 0),
    )


_BUILDING_BATCH_SIZE = 5000
_POP_BATCH_SIZE = 10000


@dataclass(frozen=True)
class ExposureImportResult:
    job_id: UUID
    dataset_id: UUID
    buildings_loaded: int
    population_cells_loaded: int
    layers_updated: list[str]


@dataclass(frozen=True)
class ExposureComputeResult:
    analysis_run_id: UUID
    hotspots_updated: int
    villages_with_exposure: int
    aoi_buildings_settlement_mixed: int
    aoi_population_settlement_mixed: float
    aoi_facilities_settlement_mixed: int
    aoi_buildings_all_active: int
    aoi_population_all_active: float
    aoi_facilities_all_active: int
    layers_updated: list[str]


def _bulk_insert_buildings(
    db: Session,
    *,
    region_id: UUID,
    asset_id: UUID,
    geojson_path: Path,
) -> int:
    """Stream Google Open Buildings GeoJSON features into buildings in safe batches."""
    raw = json.loads(geojson_path.read_text(encoding="utf-8"))
    features = raw.get("features") or []
    if not features:
        raise ImportValidationError(
            "empty-buildings", f"Berkas bangunan '{geojson_path.name}' tidak memiliki fitur."
        )

    # Clear old rows for this exact asset if re-importing same asset version.
    insert_sql = text(
        """
        INSERT INTO public.buildings (
            region_id, geom, area_m2, building_type, confidence,
            source_asset_id, source_feature_id, in_active_hotspot
        ) VALUES (
            :region_id,
            ST_Multi(ST_MakeValid(ST_GeomFromText(:wkt, 4326))),
            :area_m2,
            :building_type,
            :confidence,
            :source_asset_id,
            :source_feature_id,
            false
        )
        ON CONFLICT (source_asset_id, source_feature_id) DO NOTHING
        """
    )

    loaded = 0
    batch: list[dict[str, Any]] = []
    for idx, feat in enumerate(features, start=1):
        geom_raw = feat.get("geometry")
        if not geom_raw:
            continue
        geom_obj = shape(geom_raw)
        if geom_obj.is_empty:
            continue
        if isinstance(geom_obj, Polygon):
            wkt = MultiPolygon([geom_obj]).wkt
        elif isinstance(geom_obj, MultiPolygon):
            wkt = geom_obj.wkt
        else:
            continue

        props = feat.get("properties") or {}
        fid = str(feat.get("id") or props.get("full_plus_code") or f"bldg-{idx}")
        area_val = props.get("area_in_meters")
        conf_val = props.get("confidence")
        batch.append(
            {
                "region_id": str(region_id),
                "wkt": wkt,
                "area_m2": float(area_val) if area_val is not None else None,
                "building_type": props.get("building_type"),
                "confidence": float(conf_val) if conf_val is not None else None,
                "source_asset_id": str(asset_id),
                "source_feature_id": fid,
            }
        )
        if len(batch) >= _BUILDING_BATCH_SIZE:
            db.execute(insert_sql, batch)
            loaded += len(batch)
            batch.clear()

    if batch:
        db.execute(insert_sql, batch)
        loaded += len(batch)
        batch.clear()

    # Fill missing area_m2 from metric projection and join village admin_area_id via GiST index.
    db.execute(
        text(
            """
            UPDATE public.buildings b
            SET area_m2 = COALESCE(b.area_m2, ST_Area(ST_Transform(b.geom, r.metric_epsg)))
            FROM public.regions r
            WHERE b.source_asset_id = :asset_id
              AND r.id = b.region_id
              AND b.area_m2 IS NULL
            """
        ),
        {"asset_id": str(asset_id)},
    )
    db.execute(
        text(
            """
            UPDATE public.buildings b
            SET admin_area_id = a.id
            FROM public.administrative_areas a
            WHERE b.source_asset_id = :asset_id
              AND b.admin_area_id IS NULL
              AND a.region_id = :region_id
              AND a.level = 'village'
              AND a.is_current = true
              AND ST_Intersects(a.geom, ST_PointOnSurface(b.geom))
            """
        ),
        {"asset_id": str(asset_id), "region_id": str(region_id)},
    )
    return loaded


def _bulk_insert_worldpop_grid(
    db: Session,
    *,
    region_id: UUID,
    asset_id: UUID,
    raster_path: Path,
    reference_year: int = 2020,
) -> int:
    """Vectorize positive WorldPop 100 m COG cells inside Karawang into public.population_grids."""
    with rasterio.open(raster_path) as src:
        arr = src.read(1).astype(np.float64, copy=False)
        transform = src.transform
        nodata = src.nodata
        src_crs = src.crs
        cell_size_m = float(abs(transform.a))

    valid = np.isfinite(arr) & (arr > 0.0)
    if nodata is not None and math.isfinite(float(nodata)):
        valid &= arr != float(nodata)

    rows_idx, cols_idx = np.nonzero(valid)
    if len(rows_idx) == 0:
        return 0

    pops = arr[rows_idx, cols_idx]
    # Compute 4 corners in source CRS (EPSG:32748) for all valid cells vectorized.
    x0 = transform.c + cols_idx * transform.a
    y0 = transform.f + rows_idx * transform.e
    x1 = x0 + transform.a
    y1 = y0 + transform.e

    transformer = Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True)
    lon00, lat00 = transformer.transform(x0, y0)
    lon10, lat10 = transformer.transform(x1, y0)
    lon11, lat11 = transformer.transform(x1, y1)
    lon01, lat01 = transformer.transform(x0, y1)

    # Clear prior grid rows for this region so re-import doesn't duplicate cells.
    db.execute(
        text("DELETE FROM public.population_grids WHERE region_id = :region_id"),
        {"region_id": str(region_id)},
    )

    insert_sql = text(
        """
        INSERT INTO public.population_grids (
            region_id, geom, population, reference_year, cell_size_m, source_asset_id
        ) VALUES (
            :region_id,
            ST_GeomFromText(:wkt, 4326),
            :population,
            :reference_year,
            :cell_size_m,
            :source_asset_id
        )
        """
    )

    loaded = 0
    batch: list[dict[str, Any]] = []
    for i in range(len(pops)):
        wkt = (
            f"POLYGON(("
            f"{lon00[i]:.6f} {lat00[i]:.6f},"
            f"{lon10[i]:.6f} {lat10[i]:.6f},"
            f"{lon11[i]:.6f} {lat11[i]:.6f},"
            f"{lon01[i]:.6f} {lat01[i]:.6f},"
            f"{lon00[i]:.6f} {lat00[i]:.6f}))"
        )
        batch.append(
            {
                "region_id": str(region_id),
                "wkt": wkt,
                "population": float(pops[i]),
                "reference_year": int(reference_year),
                "cell_size_m": cell_size_m,
                "source_asset_id": str(asset_id),
            }
        )
        if len(batch) >= _POP_BATCH_SIZE:
            db.execute(insert_sql, batch)
            loaded += len(batch)
            batch.clear()

    if batch:
        db.execute(insert_sql, batch)
        loaded += len(batch)
        batch.clear()

    # Keep only cells intersecting regency/admin_aoi (if available) to trim outer 3 km buffer cells
    # and assign dominant village admin_area_id.
    has_admin_aoi = bool(
        db.execute(
            text("SELECT admin_aoi IS NOT NULL FROM public.regions WHERE id = :rid"),
            {"rid": str(region_id)},
        ).scalar_one()
    )
    if has_admin_aoi:
        db.execute(
            text(
                """
                DELETE FROM public.population_grids p
                USING public.regions r
                WHERE p.region_id = :rid
                  AND r.id = :rid
                  AND NOT ST_Intersects(p.geom, r.admin_aoi)
                """
            ),
            {"rid": str(region_id)},
        )

    db.execute(
        text(
            """
            UPDATE public.population_grids p
            SET admin_area_id = a.id
            FROM public.administrative_areas a
            WHERE p.source_asset_id = :asset_id
              AND p.admin_area_id IS NULL
              AND a.region_id = :region_id
              AND a.level = 'village'
              AND a.is_current = true
              AND ST_Intersects(a.geom, ST_PointOnSurface(p.geom))
            """
        ),
        {"asset_id": str(asset_id), "region_id": str(region_id)},
    )

    final_count = int(
        db.execute(
            text("SELECT COUNT(*) FROM public.population_grids WHERE region_id = :rid"),
            {"rid": str(region_id)},
        ).scalar_one()
    )
    return final_count


def import_exposure_inputs(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> ExposureImportResult:
    """Import N6 Google Open Buildings v3 + WorldPop 100 m into PostGIS & TiTiler catalog."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)

    checksum_bundle = ",".join(f"{a.filename}:{a.sha256[:12]}" for a in verified.artifacts)
    job = start_job(
        db,
        job_type="exposure_analysis",
        parameters={
            "target": "n6_exposure_inputs",
            "dataset_slug": verified.dataset_slug,
            "checksums": checksum_bundle,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name="Input Paparan Non-Resmi: Google Open Buildings v3 & WorldPop 100 m",
            description=(
                "Jejak bangunan Google Open Buildings v3 (confidence >= 0,65) di sekitar "
                "hotspot Karawang (+ buffer 200 m) dan grid penduduk WorldPop 100 m (2020)."
            ),
            provider="Google Research Open Buildings v3 & WorldPop (University of Southampton)",
            source_type="notebook",
            source_reference="PD-11 / PD-12 · Open Buildings v3 & WorldPop IDN 2020",
            source_url="https://sites.research.google/open-buildings/",
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="buildings_population",
            spatial_resolution_m=100.0,
            resolution_note="Bangunan ~0,5 m (ML confidence >= 0,65); WorldPop 100 m (EPSG:32748)",
            temporal_resolution="static",
            temporal_coverage_start=None,
            temporal_coverage_end=None,
            native_crs="EPSG:32748",
            units="buildings / persons_estimated",
            license_text="CC BY 4.0 / ODbL 1.0 (Perkiraan Publik Non-Resmi)",
            license_url=None,
            citation="Sirko et al. (2021) Open Buildings v3; WorldPop Global Project 2020.",
            limitations=verified.limitations,
            visibility=verified.visibility,
            prototype_source=verified.prototype_source,
            bbox_wgs84=next((a.bbox_wgs84 for a in verified.artifacts if a.bbox_wgs84), None),
            acquired_at=None,
            actor_user_id=requested_by,
        )

        asset_by_filename: dict[str, DataAsset] = {}
        for art in verified.artifacts:
            asset = _register_versioned_asset(
                db,
                storage,
                dataset=dataset,
                asset_key=Path(art.filename).stem,
                asset_type=art.asset_type,
                source_path=art.path,
                app_env=app_env,
                sha256=art.sha256,
                size_bytes=art.size_bytes,
                crs_epsg=art.crs_epsg,
                source_crs=f"EPSG:{art.crs_epsg}" if art.crs_epsg else None,
                bbox_wgs84=art.bbox_wgs84,
                resolution_m=art.resolution_m,
                acquisition_start=None,
                acquisition_end=None,
                acquired_at=None,
                job_id=job.id,
                parameters=dict(verified.raw.get("parameters") or {}),
                raster_metadata=art.raster_metadata,
                actor_user_id=requested_by,
            )
            asset_by_filename[art.filename] = asset

        layers_updated: list[str] = []
        buildings_loaded = 0
        pop_cells_loaded = 0

        # 1. Load Google Open Buildings GeoJSON -> public.buildings
        bldg_art = next((a for a in verified.artifacts if a.asset_type == "geojson"), None)
        if bldg_art is not None:
            bldg_asset = asset_by_filename[bldg_art.filename]
            log_job_step(
                db,
                job_id=job.id,
                step="load_buildings",
                message=f"Memuat poligon bangunan dari {bldg_art.filename} ke public.buildings.",
                progress=30.0,
            )
            # Replace previous buildings for this region so MVT tiles never contain duplicate sets.
            db.execute(
                text("DELETE FROM public.buildings WHERE region_id = :rid"),
                {"rid": str(region.id)},
            )
            buildings_loaded = _bulk_insert_buildings(
                db, region_id=region.id, asset_id=bldg_asset.id, geojson_path=bldg_art.path
            )
            db.execute(text("ANALYZE public.buildings"))

            bldg_layer = _upsert_map_layer(
                db,
                slug="karawang-buildings-openbuildings",
                name="Jejak Bangunan (Open Buildings v3 · 3D Tematik)",
                group_code="buildings_population",
                dataset=dataset,
                current_asset_id=bldg_asset.id,
                layer_type="vector_tiles",
                source_config={
                    "tile_url_template": "/api/v1/tiles/buildings/{z}/{x}/{y}.pbf",
                    "source_layer": "buildings",
                    "geometry_type": "polygon",
                    "extrusion_height_m": 4.5,
                    "height_note": "Tinggi indikatif default 4,5 m (estimasi, bukan data LiDAR).",
                },
                style={
                    "fillColor": "#64748B",
                    "hotspotColor": "#EA580C",
                    "lineColor": "#334155",
                },
                legend={
                    "title": "Bangunan (Open Buildings v3 · Non-resmi)",
                    "items": [
                        {
                            "label": "Bangunan dalam titik rawan aktif (3D tinggi default 4,5 m)",
                            "color": "#EA580C",
                            "swatch": "fill",
                        },
                        {
                            "label": "Bangunan sekitar hotspot (buffer 200 m)",
                            "color": "#64748B",
                            "swatch": "fill",
                        },
                    ],
                },
                default_visible=False,
                default_opacity=0.82,
                min_zoom=13.0,
                max_zoom=20.0,
                sort_order=80,
                actor_user_id=requested_by,
            )
            layers_updated.append(bldg_layer.slug)

        # 2. Load WorldPop 100 m COG -> public.population_grids + TiTiler layer
        wp_art = next((a for a in verified.artifacts if a.asset_type == "cog"), None)
        if wp_art is not None:
            wp_asset = asset_by_filename[wp_art.filename]
            log_job_step(
                db,
                job_id=job.id,
                step="load_worldpop",
                message=f"Memvektorisasi grid WorldPop 100 m dari {wp_art.filename}.",
                progress=70.0,
            )
            ref_year = int((verified.raw.get("parameters") or {}).get("worldpop_year", 2020))
            pop_cells_loaded = _bulk_insert_worldpop_grid(
                db,
                region_id=region.id,
                asset_id=wp_asset.id,
                raster_path=wp_art.path,
                reference_year=ref_year,
            )
            db.execute(text("ANALYZE public.population_grids"))
            layers_updated.extend(
                _register_n4_and_n6_raster_layers(
                    db,
                    dataset=dataset,
                    asset_by_filename=asset_by_filename,
                    actor_user_id=requested_by,
                )
            )

        dataset.status = "available"
        dataset.quality_status = "warning"  # prototype_source=True, modeled estimate
        db.flush()

        record_audit_log(
            db,
            action="exposure_inputs.imported",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "buildings_loaded": buildings_loaded,
                "population_cells_loaded": pop_cells_loaded,
                "layers_updated": layers_updated,
            },
        )

        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "buildings_loaded": buildings_loaded,
                "population_cells_loaded": pop_cells_loaded,
                "layers_updated": layers_updated,
            },
        )
        return ExposureImportResult(
            job_id=job.id,
            dataset_id=dataset.id,
            buildings_loaded=buildings_loaded,
            population_cells_loaded=pop_cells_loaded,
            layers_updated=layers_updated,
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise


def compute_hotspot_and_village_exposure(
    db: Session,
    *,
    region_code: str = "karawang",
    requested_by: UUID | None = None,
) -> ExposureComputeResult:
    """Compute EPSG:32748 exposure per hotspot & per village using ST_Union (no double-counting).

    Safe to re-run after importing hotspots/buildings/population or after analyst reviews!
    """
    region = _get_region(db, region_code)
    epsg = int(region.metric_epsg)

    methodology = _ensure_methodology(
        db,
        code="exposure_overlay",
        version="v0-prototype",
        limitations=(
            "Estimasi publik non-resmi (Open Buildings v3, WorldPop 2020, fasilitas OSM); "
            "bukan angka korban terdampak aktual."
        ),
        doc_path="docs/methodology/inundation-hotspots-v0.md",
        parameters={
            "metric_epsg": epsg,
            "building_rule": "point_on_surface",
            "population_rule": "areal_proportion_on_st_union",
            "facility_rule": "point_intersects_hotspot",
        },
    )

    # Archive prior completed exposure runs so latest run is unambiguous.
    db.execute(
        text(
            """
            UPDATE public.analysis_runs
            SET status = 'archived'
            WHERE region_id = :rid
              AND analysis_type = 'exposure'
              AND status = 'completed'
            """
        ),
        {"rid": str(region.id)},
    )

    run = AnalysisRun(
        analysis_type="exposure",
        region_id=region.id,
        methodology_id=methodology.id,
        parameters={
            "metric_epsg": epsg,
            "scopes": ["settlement_and_mixed", "all_active"],
            "double_count_guard": "ST_Union per village & AOI",
        },
        status="running",
        data_origin="modeled",
        validation_status="unvalidated",
        limitations=(
            "Estimasi paparan non-resmi berbasis Google Open Buildings v3, WorldPop 100 m (2020), "
            "dan fasilitas OSM; tidak menyertakan estimasi kedalaman atau kerugian rupiah."
        ),
        created_by=requested_by,
    )
    db.add(run)
    db.flush()

    # Re-align buildings & population grids to current village boundaries (handles D-01 upgrades).
    sync_exposure_inputs_admin_areas(db, region.id)

    # Attach current input assets for full lineage (both prototype & official active datasets).
    input_assets = (
        db.execute(
            select(DataAsset)
            .join(Dataset, Dataset.id == DataAsset.dataset_id)
            .where(
                DataAsset.is_current.is_(True),
                Dataset.status.in_(["available", "stale"]),
                Dataset.slug.in_(
                    [
                        "karawang-inundation-hotspot-candidates",
                        "karawang-exposure-inputs",
                        "karawang-critical-facilities-hybrid",
                        "karawang-critical-facilities-osm",
                        "karawang-admin-boundaries-pemda",
                        "karawang-rtrw2025-land-context",
                        "karawang-flood-events-bpbd",
                    ]
                ),
            )
        )
        .scalars()
        .all()
    )
    for asset in input_assets:
        db.add(
            AnalysisRunInput(
                analysis_run_id=run.id,
                asset_id=asset.id,
                input_role=asset.asset_key,
            )
        )
    db.flush()

    # Build subdivided hotspot temp table (<= 64 vertices/piece, strictly disjoint partition)
    # so spatial joins against 107k buildings & 190k WorldPop cells run in seconds with exact math.
    db.execute(text("DROP TABLE IF EXISTS _tmp_hs_sub"))
    db.execute(
        text(
            """
            CREATE TEMP TABLE _tmp_hs_sub (
                hotspot_id UUID NOT NULL,
                within_region BOOLEAN NOT NULL,
                review_status TEXT NOT NULL,
                geom geometry(Geometry, 4326) NOT NULL
            ) ON COMMIT DROP
            """
        )
    )
    db.execute(
        text(
            """
            INSERT INTO _tmp_hs_sub (hotspot_id, within_region, review_status, geom)
            SELECT
                h.id,
                h.within_region,
                h.review_status,
                ST_Subdivide(h.geom, 64)
            FROM public.inundation_hotspots h
            WHERE h.region_id = :rid
              AND h.is_current = true
            """
        ),
        {"rid": str(region.id)},
    )
    db.execute(text("CREATE INDEX ON _tmp_hs_sub USING gist (geom)"))
    db.execute(text("ANALYZE _tmp_hs_sub"))

    # 1. Update buildings.in_active_hotspot for fast thematic MVT 3D rendering!
    db.execute(
        text(
            """
            UPDATE public.buildings b
            SET in_active_hotspot = EXISTS (
                SELECT 1
                FROM _tmp_hs_sub hs
                WHERE hs.within_region = true
                  AND hs.review_status != 'rejected'
                  AND ST_Intersects(hs.geom, ST_PointOnSurface(b.geom))
            )
            WHERE b.region_id = :rid
            """
        ),
        {"rid": str(region.id)},
    )

    # 2. Compute per-hotspot exposure_summary (buildings, area, population areal-prop, facilities).
    db.execute(
        text(
            """
            WITH active_hs AS (
                SELECT id
                FROM public.inundation_hotspots
                WHERE region_id = :rid
                  AND is_current = true
            ),
            bldg_matches AS (
                SELECT DISTINCT
                    hs.hotspot_id,
                    b.id AS bldg_id,
                    b.area_m2
                FROM _tmp_hs_sub hs
                JOIN public.buildings b
                  ON b.region_id = :rid
                 AND ST_Intersects(hs.geom, ST_PointOnSurface(b.geom))
            ),
            bldg_agg AS (
                SELECT
                    hotspot_id,
                    COUNT(*)::int AS buildings_count,
                    COALESCE(SUM(area_m2), 0.0) AS building_area_m2
                FROM bldg_matches
                GROUP BY hotspot_id
            ),
            pop_agg AS (
                SELECT
                    hs.hotspot_id,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN ST_Contains(hs.geom, p.geom) THEN p.population
                                ELSE p.population * LEAST(
                                    1.0,
                                    ST_Area(
                                        ST_Transform(ST_Intersection(p.geom, hs.geom), :epsg)
                                    ) / NULLIF(ST_Area(ST_Transform(p.geom, :epsg)), 0.0)
                                )
                            END
                        ),
                        0.0
                    ) AS population_estimated
                FROM _tmp_hs_sub hs
                JOIN public.population_grids p
                  ON p.region_id = :rid
                 AND ST_Intersects(p.geom, hs.geom)
                GROUP BY hs.hotspot_id
            ),
            fac_matches AS (
                SELECT DISTINCT
                    hs.hotspot_id,
                    f.id AS fac_id,
                    f.facility_type
                FROM _tmp_hs_sub hs
                JOIN public.critical_facilities f
                  ON f.region_id = :rid
                 AND f.is_current = true
                 AND ST_Intersects(hs.geom, f.geom)
            ),
            fac_types AS (
                SELECT
                    hotspot_id,
                    facility_type,
                    COUNT(*)::int AS cnt
                FROM fac_matches
                GROUP BY hotspot_id, facility_type
            ),
            fac_agg AS (
                SELECT
                    hotspot_id,
                    SUM(cnt)::int AS facilities_count,
                    jsonb_object_agg(facility_type, cnt) AS facility_breakdown
                FROM fac_types
                GROUP BY hotspot_id
            )
            UPDATE public.inundation_hotspots h
            SET exposure_summary = jsonb_build_object(
                'buildings_count', COALESCE(ba.buildings_count, 0),
                'building_area_m2', ROUND(COALESCE(ba.building_area_m2, 0.0)::numeric, 1),
                'population_estimated', ROUND(COALESCE(pa.population_estimated, 0.0)::numeric, 1),
                'facilities_count', COALESCE(fa.facilities_count, 0),
                'facility_breakdown', COALESCE(fa.facility_breakdown, '{}'::jsonb),
                'is_estimate', true,
                'source_note', 'Perkiraan non-resmi: Open Buildings v3, WorldPop 100 m (2020), OSM.'
            )
            FROM active_hs ah
            LEFT JOIN bldg_agg ba ON ba.hotspot_id = ah.id
            LEFT JOIN pop_agg pa ON pa.hotspot_id = ah.id
            LEFT JOIN fac_agg fa ON fa.hotspot_id = ah.id
            WHERE h.id = ah.id
            """
        ),
        {"rid": str(region.id), "epsg": epsg},
    )

    hotspots_updated = int(
        db.execute(
            text(
                "SELECT COUNT(*) FROM public.inundation_hotspots "
                "WHERE region_id = :rid AND is_current = true"
            ),
            {"rid": str(region.id)},
        ).scalar_one()
    )

    # 2b. Re-evaluate land_context with exposed_buildings_count (>= 10 buildings rescues rural
    #     floodplain mega-polygons from pure cropland/aquaculture into 'mixed').
    current_hs = (
        db.execute(
            select(InundationHotspot).where(
                InundationHotspot.region_id == region.id,
                InundationHotspot.is_current.is_(True),
            )
        )
        .scalars()
        .all()
    )
    for hs in current_hs:
        exp_sum = hs.exposure_summary or {}
        bldg_cnt = int(exp_sum.get("buildings_count") or 0)
        lf = dict(hs.land_fractions or {})
        fs = float(lf.get("frac_settlement") or 0.0)
        fc = max(float(lf.get("frac_cropland") or 0.0), float(lf.get("rtrw_kp2b_cropland") or 0.0))
        fa = max(float(lf.get("frac_aquaculture") or 0.0), float(lf.get("rtrw_aquaculture") or 0.0))
        fo = float(lf.get("frac_other") or 0.0)

        new_ctx = classify_land_context(
            frac_settlement=fs,
            frac_cropland=fc,
            frac_aquaculture=fa,
            frac_other=fo,
            exposed_buildings_count=bldg_cnt,
        )
        if new_ctx != hs.land_context:
            phys = hs.physical_indicators or {}
            hm = float(phys["hand_mean_m"]) if phys.get("hand_mean_m") is not None else None
            sm = float(phys["slope_mean_deg"]) if phys.get("slope_mean_deg") is not None else None
            dr = (
                float(phys["distance_to_river_min_m"])
                if phys.get("distance_to_river_min_m") is not None
                else None
            )
            new_flags = derive_hotspot_flags(
                observation_count=hs.observation_count,
                land_context=new_ctx,
                frac_settlement=fs,
                frac_cropland=fc,
                frac_aquaculture=fa,
                hand_mean_m=hm,
                distance_to_river_min_m=dr,
                slope_mean_deg=sm,
            )
            hs.land_context = new_ctx
            hs.flags = new_flags
            hs.explanation = build_hotspot_explanation(
                evidence_class=hs.evidence_class,
                land_context=new_ctx,
                observation_count=hs.observation_count,
                detection_count=hs.detection_count,
                frequency_ratio=hs.frequency_ratio,
                reported_event_count=hs.reported_event_count,
                hand_mean_m=hm,
                slope_mean_deg=sm,
                distance_to_river_min_m=dr,
                flags=new_flags,
                review_status=hs.review_status,
            )
    db.flush()

    # 3. Record exposed critical_facilities in exposure_features for detailed hotspot lists.
    db.execute(
        text(
            """
            INSERT INTO public.exposure_features (
                analysis_run_id, hotspot_id, admin_area_id,
                feature_table, feature_id, feature_subtype
            )
            SELECT DISTINCT
                CAST(:run_id AS uuid),
                hs.hotspot_id,
                f.admin_area_id,
                'critical_facilities',
                f.id::text,
                f.facility_type
            FROM _tmp_hs_sub hs
            JOIN public.critical_facilities f
              ON f.region_id = :rid
             AND f.is_current = true
             AND ST_Intersects(hs.geom, f.geom)
            WHERE hs.within_region = true
              AND hs.review_status != 'rejected'
            ON CONFLICT DO NOTHING
            """
        ),
        {"run_id": str(run.id), "rid": str(region.id)},
    )

    # 4. Precompute exact village total population once via subdivided village polygons.
    db.execute(text("DROP TABLE IF EXISTS _tmp_village_totals"))
    db.execute(
        text(
            """
            CREATE TEMP TABLE _tmp_village_totals (
                admin_area_id UUID PRIMARY KEY,
                total_bldg DOUBLE PRECISION NOT NULL,
                total_barea DOUBLE PRECISION NOT NULL,
                total_pop DOUBLE PRECISION NOT NULL,
                total_fac DOUBLE PRECISION NOT NULL
            ) ON COMMIT DROP
            """
        )
    )
    db.execute(text("DROP TABLE IF EXISTS _tmp_v_sub"))
    db.execute(
        text(
            """
            CREATE TEMP TABLE _tmp_v_sub (
                admin_area_id UUID NOT NULL,
                geom geometry(Geometry, 4326) NOT NULL
            ) ON COMMIT DROP
            """
        )
    )
    db.execute(
        text(
            """
            INSERT INTO _tmp_v_sub (admin_area_id, geom)
            SELECT id, ST_Subdivide(geom, 64)
            FROM public.administrative_areas
            WHERE region_id = :rid
              AND level = 'village'
              AND is_current = true
            """
        ),
        {"rid": str(region.id)},
    )
    db.execute(text("CREATE INDEX ON _tmp_v_sub USING gist (geom)"))
    db.execute(text("ANALYZE _tmp_v_sub"))

    db.execute(
        text(
            """
            WITH villages AS (
                SELECT id FROM public.administrative_areas
                WHERE region_id = :rid AND level = 'village' AND is_current = true
            ),
            tb AS (
                SELECT admin_area_id, COUNT(*)::double precision AS cnt,
                       COALESCE(SUM(area_m2), 0.0) AS area
                FROM public.buildings
                WHERE region_id = :rid AND admin_area_id IS NOT NULL
                GROUP BY admin_area_id
            ),
            tp AS (
                SELECT
                    vs.admin_area_id,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN ST_Contains(vs.geom, p.geom) THEN p.population
                                ELSE p.population * LEAST(
                                    1.0,
                                    ST_Area(
                                        ST_Transform(ST_Intersection(p.geom, vs.geom), :epsg)
                                    ) / NULLIF(ST_Area(ST_Transform(p.geom, :epsg)), 0.0)
                                )
                            END
                        ),
                        0.0
                    ) AS pop
                FROM _tmp_v_sub vs
                JOIN public.population_grids p
                  ON p.region_id = :rid
                 AND ST_Intersects(p.geom, vs.geom)
                GROUP BY vs.admin_area_id
            ),
            tf AS (
                SELECT admin_area_id, COUNT(*)::double precision AS cnt
                FROM public.critical_facilities
                WHERE region_id = :rid AND is_current = true AND admin_area_id IS NOT NULL
                GROUP BY admin_area_id
            )
            INSERT INTO _tmp_village_totals (
                admin_area_id, total_bldg, total_barea, total_pop, total_fac
            )
            SELECT
                v.id,
                COALESCE(tb.cnt, 0.0),
                COALESCE(tb.area, 0.0),
                COALESCE(tp.pop, 0.0),
                COALESCE(tf.cnt, 0.0)
            FROM villages v
            LEFT JOIN tb ON tb.admin_area_id = v.id
            LEFT JOIN tp ON tp.admin_area_id = v.id
            LEFT JOIN tf ON tf.admin_area_id = v.id
            """
        ),
        {"rid": str(region.id), "epsg": epsg},
    )

    # 5. Compute village-level & AOI exposure_results using ST_Union + ST_Subdivide
    #    (ZERO double-counting!) for BOTH scopes: 'settlement_and_mixed' and 'all_active'.
    uncertainty_meta = json.dumps(
        {
            "is_estimate": True,
            "prototype_source": True,
            "note": (
                "Perkiraan non-resmi (Open Buildings v3 confidence >= 0,65 pada buffer 200 m "
                "hotspot, WorldPop 100 m 2020 proporsi luas, fasilitas OSM); dihitung pada "
                "ST_Union poligon aktif EPSG:32748 agar bebas hitung ganda."
            ),
        }
    )

    scope_totals: dict[str, tuple[int, float, int]] = {}
    for land_scope in ("settlement_and_mixed", "all_active"):
        land_filter = (
            "AND (h.land_context NOT IN ('cropland', 'aquaculture') "
            "OR h.evidence_class = 'confirmed')"
            if land_scope == "settlement_and_mixed"
            else ""
        )

        db.execute(text("DROP TABLE IF EXISTS _tmp_vh_sub"))
        db.execute(
            text(
                """
                CREATE TEMP TABLE _tmp_vh_sub (
                    admin_area_id UUID NOT NULL,
                    geom geometry(Geometry, 4326) NOT NULL
                ) ON COMMIT DROP
                """
            )
        )
        db.execute(
            text(
                f"""
                WITH village_union AS (
                    SELECT
                        v.id AS admin_area_id,
                        ST_CollectionExtract(
                            ST_MakeValid(ST_Intersection(v.geom, ST_Union(h.geom))),
                            3
                        ) AS hazard_geom
                    FROM public.administrative_areas v
                    JOIN public.inundation_hotspot_areas ha ON ha.admin_area_id = v.id
                    JOIN public.inundation_hotspots h ON h.id = ha.hotspot_id
                    WHERE v.region_id = :rid
                      AND v.level = 'village'
                      AND v.is_current = true
                      AND h.region_id = :rid
                      AND h.is_current = true
                      AND h.within_region = true
                      AND h.review_status != 'rejected'
                      {land_filter}
                    GROUP BY v.id, v.geom
                )
                INSERT INTO _tmp_vh_sub (admin_area_id, geom)
                SELECT
                    admin_area_id,
                    ST_Subdivide(hazard_geom, 64)
                FROM village_union
                WHERE hazard_geom IS NOT NULL AND NOT ST_IsEmpty(hazard_geom)
                """
            ),
            {"rid": str(region.id)},
        )
        db.execute(text("CREATE INDEX ON _tmp_vh_sub USING gist (geom)"))
        db.execute(text("ANALYZE _tmp_vh_sub"))

        db.execute(
            text(
                """
                WITH active_villages AS (
                    SELECT DISTINCT admin_area_id FROM _tmp_vh_sub
                ),
                bldg_m AS (
                    SELECT DISTINCT
                        vh.admin_area_id,
                        b.id AS bldg_id,
                        b.area_m2
                    FROM _tmp_vh_sub vh
                    JOIN public.buildings b
                      ON b.region_id = :rid
                     AND b.admin_area_id = vh.admin_area_id
                     AND ST_Intersects(vh.geom, ST_PointOnSurface(b.geom))
                ),
                exp_bldg AS (
                    SELECT
                        admin_area_id,
                        COUNT(*)::double precision AS exp_cnt,
                        COALESCE(SUM(area_m2), 0.0) AS exp_area
                    FROM bldg_m
                    GROUP BY admin_area_id
                ),
                exp_pop AS (
                    SELECT
                        vh.admin_area_id,
                        COALESCE(
                            SUM(
                                CASE
                                    WHEN ST_Contains(vh.geom, p.geom) THEN p.population
                                    ELSE p.population * LEAST(
                                        1.0,
                                        ST_Area(
                                            ST_Transform(ST_Intersection(p.geom, vh.geom), :epsg)
                                        ) / NULLIF(ST_Area(ST_Transform(p.geom, :epsg)), 0.0)
                                    )
                                END
                            ),
                            0.0
                        ) AS exp_pop
                    FROM _tmp_vh_sub vh
                    JOIN public.population_grids p
                      ON p.region_id = :rid
                     AND ST_Intersects(p.geom, vh.geom)
                    GROUP BY vh.admin_area_id
                ),
                exp_fac AS (
                    SELECT
                        vh.admin_area_id,
                        COUNT(DISTINCT f.id)::double precision AS exp_cnt
                    FROM _tmp_vh_sub vh
                    JOIN public.critical_facilities f
                      ON f.region_id = :rid
                     AND f.is_current = true
                     AND f.admin_area_id = vh.admin_area_id
                     AND ST_Intersects(vh.geom, f.geom)
                    GROUP BY vh.admin_area_id
                )
                INSERT INTO public.exposure_results (
                    analysis_run_id, admin_area_id, hazard_basis, land_scope,
                    exposure_type, facility_type, value, unit, total_in_area,
                    uncertainty, validation_status
                )
                SELECT
                    CAST(:run_id AS uuid), av.admin_area_id, 'inundation_hotspots', :land_scope,
                    'buildings', NULL,
                    LEAST(
                        COALESCE(eb.exp_cnt, 0.0),
                        COALESCE(vt.total_bldg, COALESCE(eb.exp_cnt, 0.0))
                    ),
                    'count', COALESCE(vt.total_bldg, 0.0), CAST(:unc AS jsonb), 'unvalidated'
                FROM active_villages av
                LEFT JOIN exp_bldg eb ON eb.admin_area_id = av.admin_area_id
                LEFT JOIN _tmp_village_totals vt ON vt.admin_area_id = av.admin_area_id
                UNION ALL
                SELECT
                    CAST(:run_id AS uuid), av.admin_area_id, 'inundation_hotspots', :land_scope,
                    'building_area', NULL,
                    LEAST(
                        COALESCE(eb.exp_area, 0.0),
                        COALESCE(vt.total_barea, COALESCE(eb.exp_area, 0.0))
                    ),
                    'm2', COALESCE(vt.total_barea, 0.0), CAST(:unc AS jsonb), 'unvalidated'
                FROM active_villages av
                LEFT JOIN exp_bldg eb ON eb.admin_area_id = av.admin_area_id
                LEFT JOIN _tmp_village_totals vt ON vt.admin_area_id = av.admin_area_id
                UNION ALL
                SELECT
                    CAST(:run_id AS uuid), av.admin_area_id, 'inundation_hotspots', :land_scope,
                    'population', NULL,
                    LEAST(
                        COALESCE(ep.exp_pop, 0.0),
                        COALESCE(vt.total_pop, COALESCE(ep.exp_pop, 0.0))
                    ),
                    'persons_estimated',
                    COALESCE(vt.total_pop, 0.0),
                    CAST(:unc AS jsonb),
                    'unvalidated'
                FROM active_villages av
                LEFT JOIN exp_pop ep ON ep.admin_area_id = av.admin_area_id
                LEFT JOIN _tmp_village_totals vt ON vt.admin_area_id = av.admin_area_id
                UNION ALL
                SELECT
                    CAST(:run_id AS uuid), av.admin_area_id, 'inundation_hotspots', :land_scope,
                    'facilities', NULL,
                    LEAST(
                        COALESCE(ef.exp_cnt, 0.0),
                        COALESCE(vt.total_fac, COALESCE(ef.exp_cnt, 0.0))
                    ),
                    'count', COALESCE(vt.total_fac, 0.0), CAST(:unc AS jsonb), 'unvalidated'
                FROM active_villages av
                LEFT JOIN exp_fac ef ON ef.admin_area_id = av.admin_area_id
                LEFT JOIN _tmp_village_totals vt ON vt.admin_area_id = av.admin_area_id
                """
            ),
            {
                "run_id": str(run.id),
                "rid": str(region.id),
                "epsg": epsg,
                "land_scope": land_scope,
                "unc": uncertainty_meta,
            },
        )

        # 5b. AOI-wide sum across all non-overlapping villages (exact partition of Karawang!).
        totals_row = (
            db.execute(
                text(
                    """
                    SELECT
                        COALESCE(
                            SUM(value) FILTER (WHERE exposure_type = 'buildings'), 0.0
                        ) AS bldg_val,
                        COALESCE(
                            SUM(total_in_area) FILTER (WHERE exposure_type = 'buildings'), 0.0
                        ) AS bldg_tot,
                        COALESCE(
                            SUM(value) FILTER (WHERE exposure_type = 'building_area'), 0.0
                        ) AS barea_val,
                        COALESCE(
                            SUM(total_in_area) FILTER (WHERE exposure_type = 'building_area'), 0.0
                        ) AS barea_tot,
                        COALESCE(
                            SUM(value) FILTER (WHERE exposure_type = 'population'), 0.0
                        ) AS pop_val,
                        COALESCE(
                            SUM(total_in_area) FILTER (WHERE exposure_type = 'population'), 0.0
                        ) AS pop_tot,
                        COALESCE(
                            SUM(value) FILTER (WHERE exposure_type = 'facilities'), 0.0
                        ) AS fac_val,
                        COALESCE(
                            SUM(total_in_area) FILTER (WHERE exposure_type = 'facilities'), 0.0
                        ) AS fac_tot
                    FROM public.exposure_results
                    WHERE analysis_run_id = :run_id
                      AND land_scope = :land_scope
                      AND admin_area_id IS NOT NULL
                    """
                ),
                {"run_id": str(run.id), "land_scope": land_scope},
            )
            .mappings()
            .one()
        )

        for exp_type, unit, val_key, tot_key in (
            ("buildings", "count", "bldg_val", "bldg_tot"),
            ("building_area", "m2", "barea_val", "barea_tot"),
            ("population", "persons_estimated", "pop_val", "pop_tot"),
            ("facilities", "count", "fac_val", "fac_tot"),
        ):
            db.execute(
                text(
                    """
                    INSERT INTO public.exposure_results (
                        analysis_run_id, admin_area_id, hazard_basis, land_scope,
                        exposure_type, facility_type, value, unit, total_in_area,
                        uncertainty, validation_status
                    ) VALUES (
                        CAST(:run_id AS uuid), NULL, 'inundation_hotspots', :land_scope,
                        :exp_type, NULL, :val, :unit, :tot, CAST(:unc AS jsonb), 'unvalidated'
                    )
                    """
                ),
                {
                    "run_id": str(run.id),
                    "land_scope": land_scope,
                    "exp_type": exp_type,
                    "val": float(totals_row[val_key]),
                    "unit": unit,
                    "tot": float(totals_row[tot_key]),
                    "unc": uncertainty_meta,
                },
            )

        scope_totals[land_scope] = (
            int(round(float(totals_row["bldg_val"]))),
            round(float(totals_row["pop_val"]), 1),
            int(round(float(totals_row["fac_val"]))),
        )

    villages_with_exposure = int(
        db.execute(
            text(
                """
                SELECT COUNT(DISTINCT admin_area_id)
                FROM public.exposure_results
                WHERE analysis_run_id = :run_id
                  AND land_scope = 'all_active'
                  AND admin_area_id IS NOT NULL
                """
            ),
            {"run_id": str(run.id)},
        ).scalar_one()
    )

    sm_bldg, sm_pop, sm_fac = scope_totals["settlement_and_mixed"]
    all_bldg, all_pop, all_fac = scope_totals["all_active"]

    run.status = "completed"
    run.summary = {
        "hotspots_updated": hotspots_updated,
        "villages_with_exposure": villages_with_exposure,
        "settlement_and_mixed": {
            "buildings": sm_bldg,
            "population_estimated": sm_pop,
            "facilities": sm_fac,
        },
        "all_active": {
            "buildings": all_bldg,
            "population_estimated": all_pop,
            "facilities": all_fac,
        },
    }

    # Activate karawang-village-exposure map layer (linked to exposure dataset if present).
    exp_dataset = (
        db.execute(
            select(Dataset).where(
                Dataset.slug.in_(
                    ["karawang-exposure-inputs", "karawang-inundation-hotspot-candidates"]
                )
            )
        )
        .scalars()
        .first()
    )
    layers_updated: list[str] = []
    if exp_dataset is not None:
        layer = _upsert_map_layer(
            db,
            slug="karawang-village-exposure",
            name="Estimasi Paparan per Desa (Permukiman & Campuran)",
            group_code="risk_exposure",
            dataset=exp_dataset,
            current_asset_id=None,
            layer_type="geojson",
            source_config={
                "endpoint": (
                    "/api/v1/exposure/villages?land_scope=settlement_and_mixed&format=geojson"
                ),
                "geometry_type": "polygon",
            },
            style={
                "fillColor": "#FB923C",
                "fillOpacity": 0.48,
                "lineColor": "#9A3412",
                "lineWidth": 1.0,
                "classProperty": "exposure_band",
                "classColors": {
                    "none": "#F8FAFC",
                    "low": "#FEF08A",
                    "moderate": "#FB923C",
                    "high": "#DC2626",
                },
            },
            legend={
                "title": "Estimasi Bangunan Terpapar per Desa (Non-resmi)",
                "unit": "bangunan",
                "items": [
                    {"label": "1–25 bangunan (rendah)", "color": "#FEF08A", "swatch": "fill"},
                    {"label": "26–150 bangunan (sedang)", "color": "#FB923C", "swatch": "fill"},
                    {"label": "> 150 bangunan (tinggi)", "color": "#DC2626", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.72,
            sort_order=90,
            actor_user_id=requested_by,
        )
        layers_updated.append(layer.slug)

    db.execute(text("ANALYZE public.exposure_results"))
    db.execute(text("ANALYZE public.exposure_features"))

    record_audit_log(
        db,
        action="exposure.computed",
        entity_type="analysis_run",
        entity_id=str(run.id),
        actor_user_id=requested_by,
        details=run.summary,
    )

    return ExposureComputeResult(
        analysis_run_id=run.id,
        hotspots_updated=hotspots_updated,
        villages_with_exposure=villages_with_exposure,
        aoi_buildings_settlement_mixed=sm_bldg,
        aoi_population_settlement_mixed=sm_pop,
        aoi_facilities_settlement_mixed=sm_fac,
        aoi_buildings_all_active=all_bldg,
        aoi_population_all_active=all_pop,
        aoi_facilities_all_active=all_fac,
        layers_updated=layers_updated,
    )
