"""N5 Inundation Hotspot importer with local N2 E3 raster enrichment & PostGIS area linking."""

from __future__ import annotations

import contextlib
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import rasterio
from geoalchemy2.elements import WKTElement
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from shapely import wkb
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.ops import transform as shapely_transform
from shapely.validation import make_valid
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.geoprocessing.vector.ingest import ImportValidationError, verify_import_manifest
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import (
    _ensure_methodology,
    _get_region,
    _register_versioned_asset,
    _upsert_dataset,
    _upsert_map_layer,
)
from app.modules.catalog.models import AnalysisRun, AnalysisRunInput, DataAsset, Dataset
from app.modules.hotspots.classifier import (
    build_hotspot_explanation,
    classify_evidence_class,
    classify_land_context,
    derive_hotspot_flags,
    has_physical_e3_support,
)
from app.modules.hotspots.models import InundationHotspot
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.storage.base import StorageBackend


@dataclass(frozen=True)
class HotspotImportResult:
    job_id: UUID
    analysis_run_id: UUID
    dataset_id: UUID
    hotspots_loaded: int
    within_region_count: int
    settlement_or_mixed_count: int
    layers_updated: list[str]


def _parse_yyyymmdd(val: Any) -> datetime | None:
    if val is None:
        return None
    try:
        ival = int(float(val))
    except (TypeError, ValueError):
        return None
    if ival < 19900101 or ival > 21000101:
        return None
    s = str(ival)
    try:
        return datetime(int(s[0:4]), int(s[4:6]), int(s[6:8]), tzinfo=UTC)
    except ValueError:
        return None


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _sample_raster_zonal(
    src: rasterio.DatasetReader,
    geom_metric: Any,
    *,
    stat: str = "mean",
) -> float | None:
    """Compute windowed raster statistic inside a metric polygon geometry."""
    minx, miny, maxx, maxy = geom_metric.bounds
    # Skip if completely outside raster extent
    if (
        maxx <= src.bounds.left
        or minx >= src.bounds.right
        or maxy <= src.bounds.bottom
        or miny >= src.bounds.top
    ):
        return None
    try:
        win = from_bounds(minx, miny, maxx, maxy, transform=src.transform)
        win = win.round_offsets().round_lengths()
        # Clamp window to raster bounds
        col_off = max(0, int(win.col_off))
        row_off = max(0, int(win.row_off))
        col_end = min(src.width, int(win.col_off + win.width))
        row_end = min(src.height, int(win.row_off + win.height))
        if col_end <= col_off or row_end <= row_off:
            return None
        clamped = rasterio.windows.Window(
            col_off=col_off,
            row_off=row_off,
            width=col_end - col_off,
            height=row_end - row_off,
        )
        arr = src.read(1, window=clamped).astype(np.float64, copy=False)
        win_transform = src.window_transform(clamped)
        mask_inside = ~geometry_mask(
            [geom_metric.__geo_interface__],
            out_shape=arr.shape,
            transform=win_transform,
            invert=False,
            all_touched=True,
        )
        valid = mask_inside & np.isfinite(arr)
        if src.nodata is not None and math.isfinite(float(src.nodata)):
            valid &= arr != float(src.nodata)
        if not np.any(valid):
            return None
        vals = arr[valid]
        if stat == "min":
            return round(float(np.min(vals)), 3)
        return round(float(np.mean(vals)), 3)
    except Exception:
        return None


def _open_local_n2_rasters(
    db: Session, storage: StorageBackend
) -> dict[str, tuple[UUID, rasterio.DatasetReader]]:
    """Open live N2 terrain/E3 COGs from storage if available in the catalog."""
    desired_keys = {
        "dem_demnas_detection_8m_32748": "dem",
        "dem_fabdem_detection_30m_32748": "dem",
        "dem_glo30_detection_30m_32748": "dem",
        "hand_demnas_detection_8m_32748": "hand",
        "hand_merit_detection_90m_32748": "hand",
        "slope_deg_detection_8m_32748": "slope",
        "slope_deg_detection_30m_32748": "slope",
        "local_rel_elev_detection_8m_32748": "local_rel_elev",
        "local_rel_elev_detection_30m_32748": "local_rel_elev",
        "dist_river_detection_30m_32748": "dist_river",
    }
    assets = (
        db.execute(
            select(DataAsset)
            .join(Dataset, Dataset.id == DataAsset.dataset_id)
            .where(
                Dataset.slug == "karawang-dem-glo30-and-hand-merit",
                DataAsset.is_current.is_(True),
                DataAsset.status == "available",
                DataAsset.asset_key.in_(list(desired_keys.keys())),
            )
        )
        .scalars()
        .all()
    )

    def _priority(a: DataAsset) -> int:
        k = a.asset_key.lower()
        if "demnas" in k or "_8m_" in k:
            return 0
        if "fabdem" in k:
            return 1
        return 2

    # Prefer official BIG DEMNAS 8 m + internal HAND over FABDEM/GLO-30/MERIT.
    assets_sorted = sorted(assets, key=_priority)
    opened: dict[str, tuple[UUID, rasterio.DatasetReader]] = {}
    for asset in assets_sorted:
        if not asset.storage_uri:
            continue
        short_name = desired_keys[asset.asset_key]
        if short_name in opened:
            continue
        try:
            local_path = storage.resolve_local_path(asset.storage_uri)
            if local_path.is_file():
                opened[short_name] = (asset.id, rasterio.open(local_path))
        except Exception:
            continue
    return opened


def import_inundation_hotspots(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> HotspotImportResult:
    """Import N5 candidate hotspot polygons, enrich E3 from local N2 COGs, and link areas."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)

    geojson_art = next((a for a in verified.artifacts if a.asset_type == "geojson"), None)
    if geojson_art is None:
        raise ImportValidationError(
            "missing-geojson", "Manifest hotspot N5 tidak memiliki artifak GeoJSON."
        )

    job = start_job(
        db,
        job_type="hotspot_import",
        parameters={
            "dataset_slug": verified.dataset_slug,
            "sha256": geojson_art.sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    n2_rasters: dict[str, tuple[UUID, rasterio.DatasetReader]] = {}
    try:
        raw_fc = json.loads(geojson_art.path.read_text(encoding="utf-8"))
        features = raw_fc.get("features") or []
        if not features:
            raise ImportValidationError(
                "empty-hotspots", "GeoJSON kandidat hotspot tidak memiliki fitur."
            )

        log_job_step(
            db,
            job_id=job.id,
            step="register_dataset_and_run",
            message=f"Mendaftarkan dataset N5 ({len(features)} poligon kandidat) & lineage run.",
            progress=15.0,
        )

        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name="Titik Rawan Genangan Kabupaten Karawang (Kandidat E1/E2/E3)",
            description=(
                "Poligon kandidat titik rawan genangan dari arsip Sentinel-1 3 tahun (N4–N5, "
                "MMU >= 5.000 m²) yang diperkaya indikator fisik E3 (HAND, DEM, lereng, elevasi "
                "relatif lokal, jarak sungai) dan siap untuk tinjauan analis."
            ),
            provider="Olahan Sentinel-1 + ESA WorldCover + MERIT Hydro + Copernicus GLO-30",
            source_type="notebook",
            source_reference="PD-08 · N5 inundation_hotspot_candidates.geojson (v0-prototype)",
            source_url=None,
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="inundation_hotspots",
            spatial_resolution_m=20.0,
            resolution_note="Poligon MMU 5.000 m² dari grid Sentinel-1 20 m (EPSG:32748)",
            temporal_resolution="3-year archive",
            temporal_coverage_start=None,
            temporal_coverage_end=None,
            native_crs="EPSG:4326",
            units="m2 / ratio",
            license_text="Copernicus Sentinel & CC-BY-NC 4.0 (MERIT Hydro) — Non-komersial",
            license_url=None,
            citation="ESA Sentinel-1 GRD, ESA WorldCover v200, MERIT Hydro v1.0.1, Copernicus DEM.",
            limitations=verified.limitations,
            visibility=verified.visibility,
            prototype_source=verified.prototype_source,
            bbox_wgs84=geojson_art.bbox_wgs84,
            acquired_at=None,
            actor_user_id=requested_by,
        )

        asset = _register_versioned_asset(
            db,
            storage,
            dataset=dataset,
            asset_key=Path(geojson_art.filename).stem,
            asset_type="geojson",
            source_path=geojson_art.path,
            app_env=app_env,
            sha256=geojson_art.sha256,
            size_bytes=geojson_art.size_bytes,
            crs_epsg=4326,
            source_crs="EPSG:4326",
            bbox_wgs84=geojson_art.bbox_wgs84,
            resolution_m=20.0,
            acquisition_start=None,
            acquisition_end=None,
            acquired_at=None,
            job_id=job.id,
            parameters=dict(verified.raw.get("parameters") or {}),
            raster_metadata=None,
            actor_user_id=requested_by,
        )

        methodology = _ensure_methodology(
            db,
            code="inundation_hotspots",
            version=str(verified.raw.get("methodology_version") or "v0-prototype"),
            limitations=verified.limitations,
            doc_path="docs/methodology/inundation-hotspots-v0.md",
            parameters=dict(verified.raw.get("parameters") or {}),
        )

        analysis_run = AnalysisRun(
            analysis_type="inundation_hotspots",
            region_id=region.id,
            methodology_id=methodology.id,
            job_id=job.id,
            parameters={
                **(verified.raw.get("parameters") or {}),
                "notebook_id": verified.raw.get("notebook_id"),
                "git_commit": verified.raw.get("git_commit"),
            },
            status="running",
            data_origin="processed",
            validation_status=str(verified.raw.get("validation_status") or "unvalidated"),
            limitations=verified.limitations,
            created_by=requested_by,
        )
        db.add(analysis_run)
        db.flush()

        db.add(
            AnalysisRunInput(
                analysis_run_id=analysis_run.id,
                asset_id=asset.id,
                input_role="hotspot_candidates_n5",
            )
        )

        n2_rasters = _open_local_n2_rasters(db, storage)
        for short_name, (n2_asset_id, _) in n2_rasters.items():
            db.add(
                AnalysisRunInput(
                    analysis_run_id=analysis_run.id,
                    asset_id=n2_asset_id,
                    input_role=f"terrain_e3_{short_name}",
                )
            )
        db.flush()

        log_job_step(
            db,
            job_id=job.id,
            step="enrich_and_classify",
            message=(
                f"Mengklasifikasi {len(features)} poligon (E1/E3) dengan "
                f"{len(n2_rasters)} COG N2 lokal."
            ),
            progress=40.0,
        )

        to_metric = Transformer.from_crs(
            "EPSG:4326", f"EPSG:{region.metric_epsg}", always_xy=True
        ).transform

        # Non-destructive versioning: mark prior current hotspots as historical.
        db.execute(
            text(
                "UPDATE public.inundation_hotspots "
                "SET is_current = false "
                "WHERE region_id = :region_id AND is_current = true"
            ),
            {"region_id": str(region.id)},
        )

        parsed_records: list[dict[str, Any]] = []
        min_first_dt: datetime | None = None
        max_last_dt: datetime | None = None

        for feat in features:
            raw_geom = feat.get("geometry")
            if not raw_geom:
                continue
            geom = shape(raw_geom)
            if geom.is_empty:
                continue
            if not geom.is_valid:
                geom = make_valid(geom)
            if geom.is_empty:
                continue
            if isinstance(geom, Polygon):
                multi_geom = MultiPolygon([geom])
            elif isinstance(geom, MultiPolygon):
                multi_geom = geom
            elif hasattr(geom, "geoms"):
                polys = [g for g in geom.geoms if isinstance(g, Polygon) and not g.is_empty]
                if not polys:
                    continue
                multi_geom = MultiPolygon(polys)
            else:
                continue

            props = feat.get("properties") or {}
            geom_metric = shapely_transform(to_metric, multi_geom)
            area_m2 = float(geom_metric.area)
            if area_m2 <= 0:
                continue
            centroid_pt = multi_geom.representative_point()

            obs_mean = _safe_float(props.get("obs_count_mean"))
            det_mean = _safe_float(props.get("detect_count_mean"))
            det_max = _safe_float(props.get("detect_count_max"))
            freq_ratio = _safe_float(props.get("freq_ratio_mean"))

            obs_count = int(round(obs_mean)) if obs_mean is not None else None
            if det_mean is not None:
                det_count = max(1, int(round(det_mean)))
            elif det_max is not None:
                det_count = int(round(det_max))
            else:
                det_count = None
            if obs_count is not None and det_count is not None and det_count > obs_count:
                det_count = obs_count
            if freq_ratio is not None:
                freq_ratio = max(0.0, min(1.0, freq_ratio))

            first_dt = _parse_yyyymmdd(props.get("first_detected_yyyymmdd"))
            last_dt = _parse_yyyymmdd(props.get("last_detected_yyyymmdd"))
            if first_dt and (min_first_dt is None or first_dt < min_first_dt):
                min_first_dt = first_dt
            if last_dt and (max_last_dt is None or last_dt > max_last_dt):
                max_last_dt = last_dt

            frac_settlement = _safe_float(props.get("frac_settlement")) or 0.0
            frac_cropland = _safe_float(props.get("frac_cropland")) or 0.0
            frac_aquaculture = _safe_float(props.get("frac_aquaculture")) or 0.0
            frac_other = _safe_float(props.get("frac_other")) or 0.0

            land_context = classify_land_context(
                frac_settlement=frac_settlement,
                frac_cropland=frac_cropland,
                frac_aquaculture=frac_aquaculture,
                frac_other=frac_other,
            )

            # Sample local N2 COGs in EPSG:32748, falling back to GeoJSON attributes if absent.
            hand_mean = (
                _sample_raster_zonal(n2_rasters["hand"][1], geom_metric, stat="mean")
                if "hand" in n2_rasters
                else None
            )
            if hand_mean is None:
                hand_mean = _safe_float(props.get("hand_mean_m"))

            dem_mean = (
                _sample_raster_zonal(n2_rasters["dem"][1], geom_metric, stat="mean")
                if "dem" in n2_rasters
                else None
            )
            if dem_mean is None:
                dem_mean = _safe_float(props.get("dem_mean_m"))

            slope_mean = (
                _sample_raster_zonal(n2_rasters["slope"][1], geom_metric, stat="mean")
                if "slope" in n2_rasters
                else None
            )
            if slope_mean is None:
                slope_mean = _safe_float(props.get("slope_mean_deg"))

            local_rel_mean = (
                _sample_raster_zonal(n2_rasters["local_rel_elev"][1], geom_metric, stat="mean")
                if "local_rel_elev" in n2_rasters
                else _safe_float(props.get("local_rel_elev_mean_m"))
            )
            dist_river_min = (
                _sample_raster_zonal(n2_rasters["dist_river"][1], geom_metric, stat="min")
                if "dist_river" in n2_rasters
                else _safe_float(props.get("distance_to_river_min_m"))
            )

            flags = derive_hotspot_flags(
                observation_count=obs_count,
                land_context=land_context,
                frac_settlement=frac_settlement,
                frac_cropland=frac_cropland,
                frac_aquaculture=frac_aquaculture,
                hand_mean_m=hand_mean,
                distance_to_river_min_m=dist_river_min,
                slope_mean_deg=slope_mean,
            )

            has_e1 = (det_count or 0) > 0
            has_e3 = has_physical_e3_support(
                hand_mean_m=hand_mean,
                slope_mean_deg=slope_mean,
                local_rel_elev_mean_m=local_rel_mean,
                distance_to_river_min_m=dist_river_min,
            )
            evidence_class = classify_evidence_class(
                has_satellite_e1=has_e1,
                has_verified_precise_e2=False,
                has_any_e2_report=False,
                has_physical_e3=has_e3,
                review_status="unreviewed",
            )
            explanation = build_hotspot_explanation(
                evidence_class=evidence_class,
                land_context=land_context,
                observation_count=obs_count,
                detection_count=det_count,
                frequency_ratio=freq_ratio,
                reported_event_count=0,
                hand_mean_m=hand_mean,
                slope_mean_deg=slope_mean,
                distance_to_river_min_m=dist_river_min,
                flags=flags,
                review_status="unreviewed",
            )

            physical_indicators = {
                "hand_mean_m": hand_mean,
                "dem_mean_m": dem_mean,
                "slope_mean_deg": slope_mean,
                "local_rel_elev_mean_m": local_rel_mean,
                "distance_to_river_min_m": dist_river_min,
                "e3_supported": has_e3,
                "detect_count_max": int(round(det_max)) if det_max is not None else det_count,
            }

            parsed_records.append(
                {
                    "multi_geom": multi_geom,
                    "centroid_pt": centroid_pt,
                    "area_m2": round(area_m2, 2),
                    "evidence_class": evidence_class,
                    "observation_count": obs_count,
                    "detection_count": det_count,
                    "frequency_ratio": freq_ratio,
                    "first_detected_at": first_dt,
                    "last_detected_at": last_dt,
                    "land_context": land_context,
                    "land_fractions": {
                        "frac_settlement": round(frac_settlement, 4),
                        "frac_cropland": round(frac_cropland, 4),
                        "frac_aquaculture": round(frac_aquaculture, 4),
                        "frac_other": round(frac_other, 4),
                    },
                    "physical_indicators": physical_indicators,
                    "flags": flags,
                    "explanation": explanation,
                    "sort_priority": (
                        0
                        if land_context == "settlement"
                        else (1 if land_context != "cropland" else 2),
                        -(freq_ratio or 0.0),
                        -area_m2,
                    ),
                }
            )

        # Deterministic hotspot_code ordering: settlement & highest frequency first!
        parsed_records.sort(key=lambda r: r["sort_priority"])

        log_job_step(
            db,
            job_id=job.id,
            step="insert_hotspots",
            message=f"Menyimpan {len(parsed_records)} poligon ke inundation_hotspots.",
            progress=70.0,
        )

        objects: list[InundationHotspot] = []
        for idx, rec in enumerate(parsed_records, start=1):
            objects.append(
                InundationHotspot(
                    region_id=region.id,
                    analysis_run_id=analysis_run.id,
                    hotspot_code=f"KRW-HS-{idx:04d}",
                    geom=WKTElement(rec["multi_geom"].wkt, srid=4326),
                    centroid=WKTElement(rec["centroid_pt"].wkt, srid=4326),
                    area_m2=rec["area_m2"],
                    evidence_class=rec["evidence_class"],
                    observation_count=rec["observation_count"],
                    detection_count=rec["detection_count"],
                    frequency_ratio=rec["frequency_ratio"],
                    first_detected_at=rec["first_detected_at"],
                    last_detected_at=rec["last_detected_at"],
                    reported_event_count=0,
                    land_context=rec["land_context"],
                    land_fractions=rec["land_fractions"],
                    physical_indicators=rec["physical_indicators"],
                    exposure_summary={},
                    flags=rec["flags"],
                    explanation=rec["explanation"],
                    review_status="unreviewed",
                    within_region=True,
                    is_current=True,
                )
            )
        db.add_all(objects)
        db.flush()

        log_job_step(
            db,
            job_id=job.id,
            step="link_admin_areas",
            message="Menghitung irisan wilayah kecamatan & desa (EPSG:32748).",
            progress=85.0,
        )

        # Populate inundation_hotspot_areas in EPSG:32748 for regency/district/village.
        db.execute(
            text(
                """
                INSERT INTO public.inundation_hotspot_areas (hotspot_id, admin_area_id, overlap_m2)
                SELECT
                    h.id,
                    a.id,
                    ST_Area(ST_Transform(ST_Intersection(h.geom, a.geom), :epsg))
                FROM public.inundation_hotspots h
                JOIN public.administrative_areas a
                  ON a.region_id = h.region_id
                 AND a.is_current = true
                 AND ST_Intersects(h.geom, a.geom)
                WHERE h.analysis_run_id = :run_id
                  AND ST_Area(ST_Transform(ST_Intersection(h.geom, a.geom), :epsg)) > 1.0
                ON CONFLICT (hotspot_id, admin_area_id) DO UPDATE
                    SET overlap_m2 = EXCLUDED.overlap_m2
                """
            ),
            {"run_id": str(analysis_run.id), "epsg": int(region.metric_epsg)},
        )

        # Mark within_region accurately based on regency boundary overlap (buffer polygons = false).
        has_regency = int(
            db.execute(
                text(
                    "SELECT COUNT(*) FROM public.administrative_areas "
                    "WHERE region_id = :rid AND level = 'regency' AND is_current = true"
                ),
                {"rid": str(region.id)},
            ).scalar_one()
        )
        if has_regency > 0:
            db.execute(
                text(
                    """
                    UPDATE public.inundation_hotspots h
                    SET within_region = EXISTS (
                        SELECT 1
                        FROM public.inundation_hotspot_areas ha
                        JOIN public.administrative_areas a ON a.id = ha.admin_area_id
                        WHERE ha.hotspot_id = h.id
                          AND a.level = 'regency'
                          AND ha.overlap_m2 > 1.0
                    )
                    WHERE h.analysis_run_id = :run_id
                    """
                ),
                {"run_id": str(analysis_run.id)},
            )

        stats_row = (
            db.execute(
                text(
                    """
                SELECT
                    COUNT(*) AS total_cnt,
                    COUNT(*) FILTER (WHERE within_region = true) AS in_region_cnt,
                    COUNT(*) FILTER (
                        WHERE within_region = true AND land_context != 'cropland'
                    ) AS non_crop_cnt
                FROM public.inundation_hotspots
                WHERE analysis_run_id = :run_id
                """
                ),
                {"run_id": str(analysis_run.id)},
            )
            .mappings()
            .one()
        )

        within_region_count = int(stats_row["in_region_cnt"])
        non_crop_count = int(stats_row["non_crop_cnt"])

        dataset.temporal_coverage_start = min_first_dt
        dataset.temporal_coverage_end = max_last_dt
        dataset.status = "available"
        dataset.quality_status = "warning"  # unvalidated v0-prototype

        analysis_run.period_start = min_first_dt
        analysis_run.period_end = max_last_dt
        analysis_run.status = "completed"
        analysis_run.summary = {
            "total_polygons": len(parsed_records),
            "within_region_count": within_region_count,
            "settlement_and_mixed_count": non_crop_count,
            "n2_e3_rasters_used": sorted(n2_rasters.keys()),
        }

        layer = _upsert_map_layer(
            db,
            slug="karawang-inundation-hotspots",
            name="Titik Rawan Genangan (Permukiman & Campuran, E1/E2/E3)",
            group_code="inundation_hotspots",
            dataset=dataset,
            current_asset_id=asset.id,
            layer_type="geojson",
            source_config={
                "endpoint": (
                    "/api/v1/hotspots?format=geojson&within_region=true"
                    "&land_context=settlement_and_mixed&limit=5000"
                ),
                "geometry_type": "polygon",
            },
            style={
                "fillColor": "#EA580C",
                "fillOpacity": 0.45,
                "lineColor": "#9A3412",
                "lineWidth": 1.6,
                "classProperty": "evidence_class",
                "classColors": {
                    "confirmed": "#DC2626",
                    "satellite_indicated": "#EA580C",
                    "reported": "#D97706",
                    "topographic_potential": "#64748B",
                },
            },
            legend={
                "title": "Kelas Bukti Titik Rawan (Permukiman & Campuran)",
                "items": [
                    {"label": "Terkonfirmasi (E1 + E2)", "color": "#DC2626", "swatch": "fill"},
                    {"label": "Terindikasi satelit (E1)", "color": "#EA580C", "swatch": "fill"},
                    {"label": "Dilaporkan (E2)", "color": "#D97706", "swatch": "fill"},
                    {"label": "Potensi topografis (E3 saja)", "color": "#64748B", "swatch": "fill"},
                ],
            },
            default_visible=True,
            default_opacity=0.85,
            sort_order=70,
            actor_user_id=requested_by,
        )

        db.execute(text("ANALYZE public.inundation_hotspots"))
        db.execute(text("ANALYZE public.inundation_hotspot_areas"))

        record_audit_log(
            db,
            action="hotspots.imported",
            entity_type="analysis_run",
            entity_id=str(analysis_run.id),
            actor_user_id=requested_by,
            details={
                "dataset_slug": dataset.slug,
                "total_polygons": len(parsed_records),
                "within_region_count": within_region_count,
                "settlement_and_mixed_count": non_crop_count,
                "n2_e3_rasters_used": sorted(n2_rasters.keys()),
            },
        )

        complete_job(
            db,
            job,
            result_summary={
                "analysis_run_id": str(analysis_run.id),
                "dataset_id": str(dataset.id),
                "hotspots_loaded": len(parsed_records),
                "within_region_count": within_region_count,
                "settlement_and_mixed_count": non_crop_count,
                "layers_updated": [layer.slug],
            },
        )
        return HotspotImportResult(
            job_id=job.id,
            analysis_run_id=analysis_run.id,
            dataset_id=dataset.id,
            hotspots_loaded=len(parsed_records),
            within_region_count=within_region_count,
            settlement_or_mixed_count=non_crop_count,
            layers_updated=[layer.slug],
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise
    finally:
        for _, reader in n2_rasters.values():
            with contextlib.suppress(Exception):
                reader.close()


@dataclass(frozen=True)
class HotspotE3EnrichmentResult:
    """Summary of non-destructive E3 physical indicator re-enrichment on active hotspots."""

    job_id: UUID
    region_code: str
    hotspots_updated: int
    n2_rasters_used: list[str]
    dem_source: str
    mean_dem_before_m: float | None
    mean_dem_after_m: float | None
    mean_slope_before_deg: float | None
    mean_slope_after_deg: float | None
    median_dist_river_before_m: float | None
    median_dist_river_after_m: float | None


def re_enrich_hotspots_physical_e3(
    db: Session,
    storage: StorageBackend,
    *,
    region_code: str = "karawang",
    requested_by: UUID | None = None,
    force: bool = False,
) -> HotspotE3EnrichmentResult:
    """Recompute E3 physical indicators on active hotspots from current N2 COGs (non-destructive).

    Preserves `review_status`, `evidence_class`, `land_context`, `land_fractions`,
    `exposure_summary`, `flags`, E2 evidence links, and all analyst reviews.
    """
    region = _get_region(db, region_code)
    n2_rasters = _open_local_n2_rasters(db, storage)
    if not n2_rasters:
        raise ImportValidationError(
            "missing-n2-rasters",
            "Tidak ditemukan raster N2 aktif (DEM/slope/HAND/dist_river) di katalog.",
        )

    asset_ids_map = {k: str(v[0]) for k, v in n2_rasters.items()}
    dem_asset = (
        db.execute(select(DataAsset).where(DataAsset.id == n2_rasters["dem"][0]))
        .scalar_one_or_none()
        if "dem" in n2_rasters
        else None
    )
    dem_key = dem_asset.asset_key.lower() if dem_asset is not None else ""
    if "demnas" in dem_key:
        dem_source = "DEMNAS Resmi BIG 8 m (EGM2008)"
    elif "fabdem" in dem_key:
        dem_source = "FABDEM 30 m Bare-Earth DTM"
    else:
        dem_source = "Copernicus GLO-30"

    job = start_job(
        db,
        job_type="quality_check",
        parameters={
            "operation": "hotspot_e3_enrichment",
            "region_code": region_code,
            "n2_assets": asset_ids_map,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        rows: list[Any] = list(
            db.execute(
                select(InundationHotspot, func.ST_AsBinary(InundationHotspot.geom))
                .where(
                    InundationHotspot.region_id == region.id,
                    InundationHotspot.is_current.is_(True),
                )
            ).all()
        )
        if not rows:
            raise ImportValidationError(
                "no-active-hotspots",
                f"Tidak ada hotspot aktif untuk wilayah '{region_code}'.",
            )

        log_job_step(
            db,
            job_id=job.id,
            step="sample_n2_rasters",
            message=(
                f"Menghitung ulang indikator fisik E3 pada {len(rows)} hotspot dari {dem_source}."
            ),
            progress=20.0,
        )

        to_metric = Transformer.from_crs(
            "EPSG:4326", f"EPSG:{region.metric_epsg}", always_xy=True
        ).transform

        dem_before: list[float] = []
        dem_after: list[float] = []
        slope_before: list[float] = []
        slope_after: list[float] = []
        dist_before: list[float] = []
        dist_after: list[float] = []

        now_iso = utc_now().isoformat()
        updated_count = 0

        for hs, geom_wkb in rows:
            old_phys = dict(hs.physical_indicators or {})
            if isinstance(old_phys.get("dem_mean_m"), (int, float)):
                dem_before.append(float(old_phys["dem_mean_m"]))
            if isinstance(old_phys.get("slope_mean_deg"), (int, float)):
                slope_before.append(float(old_phys["slope_mean_deg"]))
            if isinstance(old_phys.get("distance_to_river_min_m"), (int, float)):
                dist_before.append(float(old_phys["distance_to_river_min_m"]))

            geom_wgs = wkb.loads(bytes(geom_wkb))
            geom_metric = shapely_transform(to_metric, geom_wgs)

            hand_mean = (
                _sample_raster_zonal(n2_rasters["hand"][1], geom_metric, stat="mean")
                if "hand" in n2_rasters
                else _safe_float(old_phys.get("hand_mean_m"))
            )
            dem_mean = (
                _sample_raster_zonal(n2_rasters["dem"][1], geom_metric, stat="mean")
                if "dem" in n2_rasters
                else _safe_float(old_phys.get("dem_mean_m"))
            )
            slope_mean = (
                _sample_raster_zonal(n2_rasters["slope"][1], geom_metric, stat="mean")
                if "slope" in n2_rasters
                else _safe_float(old_phys.get("slope_mean_deg"))
            )
            local_rel_mean = (
                _sample_raster_zonal(n2_rasters["local_rel_elev"][1], geom_metric, stat="mean")
                if "local_rel_elev" in n2_rasters
                else _safe_float(old_phys.get("local_rel_elev_mean_m"))
            )
            dist_river_min = (
                _sample_raster_zonal(n2_rasters["dist_river"][1], geom_metric, stat="min")
                if "dist_river" in n2_rasters
                else _safe_float(old_phys.get("distance_to_river_min_m"))
            )

            if dem_mean is not None:
                dem_after.append(dem_mean)
            if slope_mean is not None:
                slope_after.append(slope_mean)
            if dist_river_min is not None:
                dist_after.append(dist_river_min)

            has_e3 = has_physical_e3_support(
                hand_mean_m=hand_mean,
                slope_mean_deg=slope_mean,
                local_rel_elev_mean_m=local_rel_mean,
                distance_to_river_min_m=dist_river_min,
            )

            new_phys = {
                **old_phys,
                "hand_mean_m": hand_mean,
                "dem_mean_m": dem_mean,
                "slope_mean_deg": slope_mean,
                "local_rel_elev_mean_m": local_rel_mean,
                "distance_to_river_min_m": dist_river_min,
                "e3_supported": has_e3,
                "dem_source": dem_source,
                "e3_enriched_at": now_iso,
            }
            in_sempadan = (
                bool(new_phys["in_river_sempadan"])
                if isinstance(new_phys.get("in_river_sempadan"), bool)
                else None
            )
            sempadan_pct = _safe_float(new_phys.get("river_sempadan_overlap_pct"))
            hs.physical_indicators = new_phys
            hs.explanation = build_hotspot_explanation(
                evidence_class=hs.evidence_class,
                land_context=hs.land_context,
                observation_count=hs.observation_count,
                detection_count=hs.detection_count,
                frequency_ratio=hs.frequency_ratio,
                reported_event_count=hs.reported_event_count,
                hand_mean_m=hand_mean,
                slope_mean_deg=slope_mean,
                distance_to_river_min_m=dist_river_min,
                flags=list(hs.flags or []),
                review_status=hs.review_status,
                in_river_sempadan=in_sempadan,
                river_sempadan_overlap_pct=sempadan_pct,
                dem_source=dem_source,
            )
            hs.updated_at = utc_now()
            updated_count += 1

        db.flush()
        db.execute(text("ANALYZE public.inundation_hotspots"))

        def _mean_or_none(vals: list[float]) -> float | None:
            return round(float(np.mean(vals)), 3) if vals else None

        def _median_or_none(vals: list[float]) -> float | None:
            return round(float(np.median(vals)), 3) if vals else None

        mean_dem_before = _mean_or_none(dem_before)
        mean_dem_after = _mean_or_none(dem_after)
        mean_slope_before = _mean_or_none(slope_before)
        mean_slope_after = _mean_or_none(slope_after)
        median_dist_before = _median_or_none(dist_before)
        median_dist_after = _median_or_none(dist_after)

        summary: dict[str, Any] = {
            "region_code": region_code,
            "hotspots_updated": updated_count,
            "n2_rasters_used": sorted(n2_rasters.keys()),
            "dem_source": dem_source,
            "mean_dem_before_m": mean_dem_before,
            "mean_dem_after_m": mean_dem_after,
            "mean_slope_before_deg": mean_slope_before,
            "mean_slope_after_deg": mean_slope_after,
            "median_dist_river_before_m": median_dist_before,
            "median_dist_river_after_m": median_dist_after,
        }

        record_audit_log(
            db,
            action="hotspots.e3_re_enriched",
            entity_type="region",
            entity_id=str(region.id),
            actor_user_id=requested_by,
            details=summary,
        )

        complete_job(db, job, result_summary=summary)
        return HotspotE3EnrichmentResult(
            job_id=job.id,
            region_code=region_code,
            hotspots_updated=updated_count,
            n2_rasters_used=sorted(n2_rasters.keys()),
            dem_source=dem_source,
            mean_dem_before_m=mean_dem_before,
            mean_dem_after_m=mean_dem_after,
            mean_slope_before_deg=mean_slope_before,
            mean_slope_after_deg=mean_slope_after,
            median_dist_river_before_m=median_dist_before,
            median_dist_river_after_m=median_dist_after,
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise
    finally:
        for _, reader in n2_rasters.values():
            with contextlib.suppress(Exception):
                reader.close()
