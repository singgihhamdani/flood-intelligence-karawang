"""Database-backed vector and external manifest import service (PROTOTYPE_PLAN P2)."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import UUID

import geopandas as gpd
from geoalchemy2.elements import WKTElement
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.geoprocessing.vector.ingest import (
    ImportValidationError,
    QualityCheckRecord,
    VerifiedArtifact,
    VerifiedManifest,
    prepare_vector_geodataframe,
    verify_import_manifest,
)
from app.modules.areas.models import AdministrativeArea
from app.modules.audit.service import record_audit_log
from app.modules.catalog.models import (
    AnalysisRun,
    DataAsset,
    DataQualityCheck,
    Dataset,
    MapLayer,
    Methodology,
)
from app.modules.hydrology.models import HydrologicalUnit
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.modules.reference.models import CriticalFacility, River
from app.modules.regions.models import Region
from app.storage.base import StorageBackend

# Broad safety envelope for Jawa Barat / Citarum hydro scope during extent sanity checks.
_KARAWANG_FALLBACK_BBOX: tuple[float, float, float, float] = (106.8, -7.4, 108.2, -5.7)


@dataclass(frozen=True)
class ImportSummary:
    job_id: UUID
    dataset_id: UUID
    dataset_slug: str
    quality_status: str
    assets_registered: int
    features_loaded: int
    layers_updated: list[str]


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text_val = str(value).strip()
    return text_val if text_val and text_val.lower() != "nan" else None


def _parse_iso_datetime(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _bbox_wkt(bbox: tuple[float, float, float, float]) -> WKTElement:
    return WKTElement(box(*bbox).wkt, srid=4326)


def _geom_wkt(geom: Any) -> WKTElement:
    return WKTElement(geom.wkt, srid=4326)


def _get_region(db: Session, region_code: str) -> Region:
    region = db.execute(select(Region).where(Region.code == region_code)).scalar_one_or_none()
    if region is None:
        raise ImportValidationError(
            "region-not-found",
            f"Wilayah '{region_code}' belum terdaftar pada tabel regions.",
        )
    return region


def _region_expected_bbox(
    db: Session, region: Region, *, scope: str = "admin"
) -> tuple[float, float, float, float]:
    col = "hydro_view" if scope == "hydro" else "default_view"
    row = db.execute(
        text(
            f"""
            SELECT ST_XMin({col}), ST_YMin({col}), ST_XMax({col}), ST_YMax({col})
            FROM public.regions
            WHERE id = :region_id AND {col} IS NOT NULL
            """
        ),
        {"region_id": str(region.id)},
    ).first()
    if row is None or any(v is None for v in row):
        return _KARAWANG_FALLBACK_BBOX
    # Allow a 0.25 degree tolerance buffer around configured view extent for boundary/river edges.
    return (float(row[0]) - 0.25, float(row[1]) - 0.25, float(row[2]) + 0.25, float(row[3]) + 0.25)


def _upsert_dataset(
    db: Session,
    *,
    slug: str,
    name: str,
    description: str,
    provider: str,
    source_type: str,
    source_reference: str | None,
    source_url: str | None,
    data_type: str,
    data_origin: str,
    layer_group: str | None,
    spatial_resolution_m: float | None,
    resolution_note: str | None,
    temporal_resolution: str | None,
    temporal_coverage_start: datetime | None,
    temporal_coverage_end: datetime | None,
    native_crs: str | None,
    units: str | None,
    license_text: str,
    license_url: str | None,
    citation: str | None,
    limitations: str,
    visibility: str,
    prototype_source: bool,
    bbox_wgs84: tuple[float, float, float, float] | None,
    acquired_at: datetime | None,
    actor_user_id: UUID | None,
) -> Dataset:
    now = utc_now()
    dataset = db.execute(select(Dataset).where(Dataset.slug == slug)).scalar_one_or_none()
    if dataset is None:
        dataset = Dataset(
            slug=slug,
            name=name,
            description=description,
            provider=provider,
            source_type=source_type,
            source_reference=source_reference,
            source_url=source_url,
            data_type=data_type,
            data_origin=data_origin,
            layer_group=layer_group,
            spatial_coverage=_bbox_wkt(bbox_wgs84) if bbox_wgs84 else None,
            spatial_resolution_m=spatial_resolution_m,
            resolution_note=resolution_note,
            temporal_resolution=temporal_resolution,
            temporal_coverage_start=temporal_coverage_start,
            temporal_coverage_end=temporal_coverage_end,
            native_crs=native_crs,
            units=units,
            license=license_text,
            license_url=license_url,
            citation=citation,
            limitations=limitations,
            status="processing",
            quality_status="unchecked",
            visibility=visibility,
            prototype_source=prototype_source,
            last_acquired_at=acquired_at or now,
            last_processed_at=now,
            is_demo=(data_origin == "demo"),
            created_by=actor_user_id,
        )
        db.add(dataset)
        db.flush()
        return dataset

    dataset.name = name
    dataset.description = description
    dataset.provider = provider
    dataset.source_type = source_type
    dataset.source_reference = source_reference
    dataset.source_url = source_url
    dataset.data_type = data_type
    dataset.data_origin = data_origin
    dataset.layer_group = layer_group
    if bbox_wgs84 is not None:
        dataset.spatial_coverage = _bbox_wkt(bbox_wgs84)
    dataset.spatial_resolution_m = spatial_resolution_m
    dataset.resolution_note = resolution_note
    dataset.temporal_resolution = temporal_resolution
    dataset.temporal_coverage_start = temporal_coverage_start
    dataset.temporal_coverage_end = temporal_coverage_end
    dataset.native_crs = native_crs
    dataset.units = units
    dataset.license = license_text
    dataset.license_url = license_url
    dataset.citation = citation
    dataset.limitations = limitations
    dataset.visibility = visibility
    dataset.prototype_source = prototype_source
    dataset.last_acquired_at = acquired_at or now
    dataset.last_processed_at = now
    db.flush()
    return dataset


def _register_versioned_asset(
    db: Session,
    storage: StorageBackend,
    *,
    dataset: Dataset,
    asset_key: str,
    asset_type: str,
    source_path: Path,
    app_env: str,
    sha256: str,
    size_bytes: int,
    crs_epsg: int | None,
    source_crs: str | None,
    bbox_wgs84: tuple[float, float, float, float] | None,
    resolution_m: float | None,
    acquisition_start: datetime | None,
    acquisition_end: datetime | None,
    acquired_at: datetime | None,
    job_id: UUID,
    parameters: dict[str, Any] | None,
    raster_metadata: dict[str, Any] | None,
    actor_user_id: UUID | None,
) -> DataAsset:
    """Persist immutable file copy and record non-destructive versioned DataAsset (FR-15)."""
    max_version = db.execute(
        select(func.max(DataAsset.version)).where(
            DataAsset.dataset_id == dataset.id,
            DataAsset.asset_key == asset_key,
        )
    ).scalar_one()
    next_version = (int(max_version) + 1) if max_version is not None else 1

    prev_current = db.execute(
        select(DataAsset).where(
            DataAsset.dataset_id == dataset.id,
            DataAsset.asset_key == asset_key,
            DataAsset.is_current.is_(True),
        )
    ).scalar_one_or_none()

    relative_key = f"{app_env}/{dataset.slug}/v{next_version}/{source_path.name}"
    storage_uri = storage.put_file(relative_key, source_path)

    if prev_current is not None:
        prev_current.is_current = False
        prev_current.status = "superseded"
        db.flush()

    now = utc_now()
    asset = DataAsset(
        dataset_id=dataset.id,
        version=next_version,
        asset_key=asset_key,
        asset_type=asset_type,
        storage_uri=storage_uri,
        checksum_sha256=sha256,
        size_bytes=size_bytes,
        crs_epsg=crs_epsg,
        source_crs=source_crs,
        bbox=_bbox_wkt(bbox_wgs84) if bbox_wgs84 else None,
        resolution_m=resolution_m,
        acquisition_start=acquisition_start,
        acquisition_end=acquisition_end,
        acquired_at=acquired_at or now,
        processed_at=now,
        produced_by_job_id=job_id,
        parameters=parameters,
        raster_metadata=raster_metadata,
        status="available",
        is_current=True,
        created_by=actor_user_id,
    )
    db.add(asset)
    db.flush()

    if prev_current is not None:
        prev_current.superseded_by_id = asset.id
        db.flush()

    return asset


def _record_checks(
    db: Session,
    *,
    dataset_id: UUID,
    asset_id: UUID | None,
    job_id: UUID,
    checks: list[QualityCheckRecord],
) -> str:
    overall = "passed"
    for chk in checks:
        db.add(
            DataQualityCheck(
                dataset_id=dataset_id,
                asset_id=asset_id,
                job_id=job_id,
                check_type=chk.check_type,
                result=chk.result,
                metric_value=chk.metric_value,
                threshold=chk.threshold,
                details=chk.details,
            )
        )
        if chk.result == "failed":
            overall = "failed"
        elif chk.result == "warning" and overall != "failed":
            overall = "warning"
    db.flush()
    return overall


def _upsert_map_layer(
    db: Session,
    *,
    slug: str,
    name: str,
    group_code: str,
    dataset: Dataset,
    current_asset_id: UUID | None,
    layer_type: str,
    source_config: dict[str, Any],
    style: dict[str, Any],
    legend: dict[str, Any],
    default_visible: bool = False,
    default_opacity: float = 0.8,
    min_zoom: float = 0.0,
    max_zoom: float = 20.0,
    sort_order: int = 50,
    is_temporal: bool = False,
    actor_user_id: UUID | None = None,
) -> MapLayer:
    now = utc_now()
    layer = db.execute(select(MapLayer).where(MapLayer.slug == slug)).scalar_one_or_none()
    if layer is None:
        layer = MapLayer(
            slug=slug,
            name=name,
            group_code=group_code,
            dataset_id=dataset.id,
            current_asset_id=current_asset_id,
            layer_type=layer_type,
            source_config=source_config,
            style=style,
            legend=legend,
            is_temporal=is_temporal,
            default_visible=default_visible,
            default_opacity=default_opacity,
            min_zoom=min_zoom,
            max_zoom=max_zoom,
            sort_order=sort_order,
            status="available",
            visibility=dataset.visibility,
            published_at=now,
            published_by=actor_user_id,
            created_by=actor_user_id,
        )
        db.add(layer)
        db.flush()
        return layer

    prev_dataset_id = layer.dataset_id
    layer.name = name
    layer.group_code = group_code
    layer.dataset_id = dataset.id
    layer.current_asset_id = current_asset_id
    layer.layer_type = layer_type
    layer.source_config = source_config
    layer.style = style
    layer.legend = legend
    layer.is_temporal = is_temporal
    layer.default_visible = default_visible
    layer.default_opacity = default_opacity
    layer.min_zoom = min_zoom
    layer.max_zoom = max_zoom
    layer.sort_order = sort_order
    layer.status = "available"
    layer.visibility = dataset.visibility
    layer.published_at = now
    layer.published_by = actor_user_id
    db.flush()

    if prev_dataset_id != dataset.id:
        remaining = int(
            db.execute(
                select(func.count())
                .select_from(MapLayer)
                .where(MapLayer.dataset_id == prev_dataset_id)
            ).scalar_one()
        )
        if remaining == 0:
            prev_ds = db.get(Dataset, prev_dataset_id)
            if prev_ds is not None and prev_ds.status in {"available", "stale"}:
                prev_ds.status = "archived"
                db.flush()

    return layer


def _ensure_methodology(
    db: Session,
    *,
    code: str,
    version: str,
    limitations: str,
    doc_path: str | None,
    parameters: dict[str, Any],
) -> Methodology:
    row = db.execute(
        select(Methodology).where(Methodology.code == code, Methodology.version == version)
    ).scalar_one_or_none()
    if row is not None:
        return row
    row = Methodology(
        code=code,
        version=version,
        name=f"{code} ({version})",
        doc_path=doc_path,
        default_parameters=parameters,
        limitations=limitations,
        status="active",
        validation_status="unvalidated",
    )
    db.add(row)
    db.flush()
    return row


def import_admin_boundaries(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> ImportSummary:
    """Import PD-01 HDX COD-AB Karawang administrative boundaries into PostGIS."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=False)
    region = _get_region(db, verified.region_code)
    gpkg_artifact = next(
        (a for a in verified.artifacts if a.asset_type == "geopackage"),
        None,
    )
    if gpkg_artifact is None:
        raise ImportValidationError(
            "artifact-missing", "Manifest PD-01 tidak memiliki artifak GeoPackage."
        )

    job = start_job(
        db,
        job_type="vector_import",
        parameters={
            "target": "admin_boundaries",
            "dataset_slug": verified.dataset_slug,
            "sha256": gpkg_artifact.sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        src_meta = verified.raw.get("source") or {}
        expected_bbox = _region_expected_bbox(db, region, scope="admin")
        log_job_step(
            db,
            job_id=job.id,
            step="read_layers",
            message=f"Membaca dan memvalidasi 3 level batas dari {gpkg_artifact.filename}.",
            progress=20.0,
        )

        prepared_levels: dict[str, Any] = {}
        all_checks: list[QualityCheckRecord] = list(verified.checks)
        for level_key, gpkg_layer in (
            ("regency", "adm2_regency"),
            ("district", "adm3_districts"),
            ("village", "adm4_villages"),
        ):
            gdf_raw = gpd.read_file(gpkg_artifact.path, layer=gpkg_layer)
            prep = prepare_vector_geodataframe(
                gdf_raw,
                geometry_family="polygon",
                metric_epsg=region.metric_epsg,
                expected_extent_bbox=expected_bbox,
                dedupe_column="code",
                required_columns=("code", "name", "level"),
                simplify_tolerance_deg=0.0002,
            )
            prepared_levels[level_key] = prep
            for chk in prep.checks:
                all_checks.append(
                    QualityCheckRecord(
                        check_type=chk.check_type,
                        result=chk.result,
                        metric_value=chk.metric_value,
                        threshold=chk.threshold,
                        details={"admin_level": level_key, **chk.details},
                    )
                )

        regency_prep = prepared_levels["regency"]
        acquired_at = _parse_iso_datetime(verified.raw.get("downloaded_at"))
        dataset_name = (
            _clean_str(src_meta.get("dataset_title"))
            or "Batas Administrasi Kabupaten Karawang (HDX COD-AB)"
        )
        dataset_desc = _clean_str(src_meta.get("description")) or (
            "Batas kabupaten (1), kecamatan (30), dan desa/kelurahan (309) Kabupaten Karawang."
        )
        source_ref = (
            _clean_str(src_meta.get("source_reference"))
            or f"{verified.dataset_id} · {verified.dataset_slug}"
        )
        source_type_val = _clean_str(src_meta.get("source_type")) or (
            "open_data_download" if verified.prototype_source else "file_delivery"
        )
        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name=dataset_name,
            description=dataset_desc,
            provider=str(src_meta.get("provider", "HDX COD-AB Indonesia")),
            source_type=source_type_val,
            source_reference=source_ref,
            source_url=_clean_str(src_meta.get("dataset_page_url")),
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="administrative",
            spatial_resolution_m=None,
            resolution_note="Batas administrasi kabupaten, kecamatan, hingga desa/kelurahan (ADM4)",
            temporal_resolution="static",
            temporal_coverage_start=datetime.fromisoformat("2015-01-01T00:00:00+00:00"),
            temporal_coverage_end=datetime.fromisoformat("2025-10-30T23:59:59+00:00"),
            native_crs=regency_prep.source_crs,
            units=None,
            license_text=str(src_meta.get("license", "CC BY-IGO")),
            license_url=_clean_str(src_meta.get("license_url")),
            citation=_clean_str(src_meta.get("original_source")),
            limitations=verified.limitations,
            visibility=verified.visibility,
            prototype_source=verified.prototype_source,
            bbox_wgs84=regency_prep.bbox_wgs84,
            acquired_at=acquired_at,
            actor_user_id=requested_by,
        )

        asset = _register_versioned_asset(
            db,
            storage,
            dataset=dataset,
            asset_key="karawang_admin_boundaries",
            asset_type="geopackage",
            source_path=gpkg_artifact.path,
            app_env=app_env,
            sha256=gpkg_artifact.sha256,
            size_bytes=gpkg_artifact.size_bytes,
            crs_epsg=4326,
            source_crs=regency_prep.source_crs,
            bbox_wgs84=regency_prep.bbox_wgs84,
            resolution_m=None,
            acquisition_start=dataset.temporal_coverage_start,
            acquisition_end=dataset.temporal_coverage_end,
            acquired_at=acquired_at,
            job_id=job.id,
            parameters={"metric_epsg": region.metric_epsg},
            raster_metadata=None,
            actor_user_id=requested_by,
        )

        log_job_step(
            db,
            job_id=job.id,
            step="load_postgis",
            message="Memuat batas kabupaten, kecamatan, dan desa ke administrative_areas.",
            progress=60.0,
        )

        valid_from_raw = _clean_str(verified.raw.get("valid_from"))
        valid_from = date.fromisoformat(valid_from_raw) if valid_from_raw else date(2025, 10, 30)
        code_to_id: dict[str, UUID] = {}
        total_loaded = 0

        for level_key in ("regency", "district", "village"):
            prep = prepared_levels[level_key]
            for _, row in prep.gdf.iterrows():
                code = str(row["code"]).strip()
                name = str(row["name"]).strip()
                parent_code = _clean_str(row.get("parent_code"))
                parent_id = code_to_id.get(parent_code) if parent_code else None
                attrs = {
                    k: _clean_str(v) if not isinstance(v, (bool, int, float)) else v
                    for k, v in row.items()
                    if k not in {"geometry", "_geom_display", "_computed_area_m2"}
                    and not (isinstance(v, float) and math.isnan(v))
                }
                existing = db.execute(
                    select(AdministrativeArea).where(
                        AdministrativeArea.region_id == region.id,
                        AdministrativeArea.code == code,
                        AdministrativeArea.is_current.is_(True),
                    )
                ).scalar_one_or_none()
                if existing is None:
                    area_obj = AdministrativeArea(
                        code=code,
                        name=name,
                        level=level_key,
                        village_type=None,
                        region_id=region.id,
                        parent_id=parent_id,
                        geom=_geom_wkt(row.geometry),
                        geom_display=_geom_wkt(row["_geom_display"]),
                        area_m2=float(row["_computed_area_m2"]),
                        source_asset_id=asset.id,
                        valid_from=valid_from,
                        is_current=True,
                        attributes=attrs,
                        created_by=requested_by,
                    )
                    db.add(area_obj)
                    db.flush()
                    code_to_id[code] = area_obj.id
                else:
                    existing.name = name
                    existing.parent_id = parent_id
                    existing.geom = _geom_wkt(row.geometry)
                    existing.geom_display = _geom_wkt(row["_geom_display"])
                    existing.area_m2 = float(row["_computed_area_m2"])
                    existing.source_asset_id = asset.id
                    existing.valid_from = valid_from
                    existing.is_current = True
                    existing.attributes = attrs
                    db.flush()
                    code_to_id[code] = existing.id
                total_loaded += 1

        # Update active region admin_aoi and exact default_view (no longer approximate!).
        dissolved = unary_union(list(regency_prep.gdf.geometry))
        if isinstance(dissolved, Polygon):
            dissolved = MultiPolygon([dissolved])
        region.admin_aoi = _geom_wkt(dissolved)
        region.default_view = _bbox_wkt(regency_prep.bbox_wgs84)
        updated_settings = dict(region.settings)
        updated_settings["default_view_is_approximate"] = False
        updated_settings["default_view_note"] = (
            f"Batas administratif terimpor dari {dataset.provider} ({verified.dataset_id})."
        )
        region.settings = updated_settings

        quality_status = _record_checks(
            db, dataset_id=dataset.id, asset_id=asset.id, job_id=job.id, checks=all_checks
        )
        dataset.quality_status = quality_status
        dataset.status = "available"

        layer = _upsert_map_layer(
            db,
            slug="karawang-admin-boundaries",
            name="Batas Kabupaten, Kecamatan & Desa Karawang",
            group_code="administrative",
            dataset=dataset,
            current_asset_id=asset.id,
            layer_type="geojson",
            source_config={
                "endpoint": "/api/v1/areas?level=district&format=geojson",
                "village_endpoint": "/api/v1/areas?level=village&format=geojson",
                "regency_endpoint": "/api/v1/areas?level=regency&format=geojson",
                "geometry_type": "polygon",
            },
            style={
                "fillColor": "#2563EB",
                "fillOpacity": 0.06,
                "lineColor": "#1E3A8A",
                "lineWidth": 1.6,
            },
            legend={
                "title": "Batas Administrasi",
                "items": [
                    {"label": "Batas Kabupaten", "color": "#0F172A", "swatch": "line"},
                    {"label": "Batas Kecamatan (30)", "color": "#1E3A8A", "swatch": "line"},
                    {"label": "Batas Desa/Kelurahan (309)", "color": "#64748B", "swatch": "line"},
                ],
            },
            default_visible=True,
            default_opacity=0.85,
            sort_order=10,
            actor_user_id=requested_by,
        )

        record_audit_log(
            db,
            action="dataset.imported",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "slug": dataset.slug,
                "asset_id": str(asset.id),
                "features_loaded": total_loaded,
                "quality_status": quality_status,
            },
        )

        db.execute(text("ANALYZE public.administrative_areas"))
        from app.modules.exposure.engine import sync_exposure_inputs_admin_areas

        sync_exposure_inputs_admin_areas(db, region.id)
        summary_payload = {
            "dataset_id": str(dataset.id),
            "asset_id": str(asset.id),
            "features_loaded": total_loaded,
            "quality_status": quality_status,
            "layers_updated": [layer.slug],
        }
        complete_job(db, job, result_summary=summary_payload)
        return ImportSummary(
            job_id=job.id,
            dataset_id=dataset.id,
            dataset_slug=dataset.slug,
            quality_status=quality_status,
            assets_registered=1,
            features_loaded=total_loaded,
            layers_updated=[layer.slug],
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise


def import_rivers(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> ImportSummary:
    """Import PD-09 OpenStreetMap rivers/canals GeoPackage into PostGIS."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)
    gpkg_artifact = verified.artifacts[0]

    job = start_job(
        db,
        job_type="vector_import",
        parameters={
            "target": "rivers",
            "dataset_slug": verified.dataset_slug,
            "sha256": gpkg_artifact.sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        src_meta = verified.raw.get("source") or {}
        expected_bbox = _region_expected_bbox(db, region, scope="admin")
        gdf_raw = gpd.read_file(gpkg_artifact.path, layer="rivers")
        prep = prepare_vector_geodataframe(
            gdf_raw,
            geometry_family="line",
            metric_epsg=region.metric_epsg,
            expected_extent_bbox=expected_bbox,
            dedupe_column="source_feature_id",
        )
        all_checks = list(verified.checks) + prep.checks
        acquired_at = _parse_iso_datetime(verified.raw.get("downloaded_at"))

        dataset_name = (
            _clean_str(src_meta.get("dataset_title"))
            or "Jaringan Sungai & Saluran Karawang (OSM Overpass)"
        )
        dataset_desc = (
            _clean_str(src_meta.get("description"))
            or "Jaringan sungai utama, kanal, dan saluran drainase/irigasi."
        )
        source_ref = (
            _clean_str(src_meta.get("source_reference"))
            or f"{verified.dataset_id} · {verified.dataset_slug}"
        )
        source_type_val = _clean_str(src_meta.get("source_type")) or (
            "open_data_download" if verified.prototype_source else "file_delivery"
        )
        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name=dataset_name,
            description=dataset_desc,
            provider=str(src_meta.get("provider", "OpenStreetMap contributors")),
            source_type=source_type_val,
            source_reference=source_ref,
            source_url=_clean_str(src_meta.get("source_url")),
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="rivers_hydrology",
            spatial_resolution_m=None,
            resolution_note="Vektor garis sungai, saluran irigasi, dan drainase (EPSG:4326)",
            temporal_resolution="static",
            temporal_coverage_start=None,
            temporal_coverage_end=acquired_at,
            native_crs=prep.source_crs,
            units="m",
            license_text=str(src_meta.get("license", "ODbL 1.0")),
            license_url=_clean_str(src_meta.get("license_url")),
            citation=_clean_str(src_meta.get("citation")) or "© OpenStreetMap contributors",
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
            asset_key="karawang_osm_rivers",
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
            step="load_postgis",
            message=f"Memuat {len(prep.gdf)} segmen sungai & saluran ke tabel rivers.",
            progress=65.0,
        )

        db.execute(
            text("UPDATE public.rivers SET is_current = false WHERE region_id = :rid"),
            {"rid": str(region.id)},
        )

        river_rows: list[River] = []
        for idx, row in prep.gdf.iterrows():
            src_id = _clean_str(row.get("source_feature_id")) or f"row-{idx}"
            river_rows.append(
                River(
                    region_id=region.id,
                    name=_clean_str(row.get("name")),
                    river_class=_clean_str(row.get("river_class")) or "stream",
                    geom=_geom_wkt(row.geometry),
                    length_m=float(row["_computed_length_m"]),
                    source_asset_id=asset.id,
                    source_feature_id=src_id,
                    attributes={
                        "intermittent": _clean_str(row.get("intermittent")),
                        "width": _clean_str(row.get("width")),
                        "source_layer": _clean_str(row.get("source_layer")),
                        "source_authority": _clean_str(row.get("source_authority")),
                        "prototype_source": verified.prototype_source,
                    },
                    is_current=True,
                )
            )
        db.add_all(river_rows)
        db.flush()

        quality_status = _record_checks(
            db, dataset_id=dataset.id, asset_id=asset.id, job_id=job.id, checks=all_checks
        )
        dataset.quality_status = quality_status
        dataset.status = "available"

        layer = _upsert_map_layer(
            db,
            slug="karawang-rivers-osm",
            name="Jaringan Sungai & Saluran",
            group_code="rivers_hydrology",
            dataset=dataset,
            current_asset_id=asset.id,
            layer_type="geojson",
            source_config={
                "endpoint": "/api/v1/rivers?format=geojson",
                "geometry_type": "line",
            },
            style={
                "lineColor": "#0284C7",
                "lineWidth": 2.0,
                "classProperty": "river_class",
                "classColors": {
                    "river": "#0369A1",
                    "canal": "#0EA5E9",
                    "stream": "#38BDF8",
                    "drain": "#7DD3FC",
                },
            },
            legend={
                "title": "Jaringan Air",
                "items": [
                    {"label": "Sungai utama (river)", "color": "#0369A1", "swatch": "line"},
                    {"label": "Kanal (canal)", "color": "#0EA5E9", "swatch": "line"},
                    {"label": "Anak sungai / drainase", "color": "#38BDF8", "swatch": "line"},
                ],
            },
            default_visible=False,
            default_opacity=0.85,
            sort_order=21,
            actor_user_id=requested_by,
        )

        record_audit_log(
            db,
            action="dataset.imported",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "slug": dataset.slug,
                "asset_id": str(asset.id),
                "features_loaded": len(river_rows),
            },
        )
        db.execute(text("ANALYZE public.rivers"))
        from app.modules.hotspots.land_enrichment import refresh_hotspots_river_distance

        refresh_hotspots_river_distance(db, region.id, metric_epsg=region.metric_epsg)
        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "asset_id": str(asset.id),
                "features_loaded": len(river_rows),
                "layers_updated": [layer.slug],
            },
        )
        return ImportSummary(
            job_id=job.id,
            dataset_id=dataset.id,
            dataset_slug=dataset.slug,
            quality_status=quality_status,
            assets_registered=1,
            features_loaded=len(river_rows),
            layers_updated=[layer.slug],
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise


def import_facilities(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> ImportSummary:
    """Import PD-10 OpenStreetMap critical facilities into PostGIS with village spatial join."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)
    gpkg_artifact = verified.artifacts[0]

    job = start_job(
        db,
        job_type="vector_import",
        parameters={
            "target": "critical_facilities",
            "dataset_slug": verified.dataset_slug,
            "sha256": gpkg_artifact.sha256,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        src_meta = verified.raw.get("source") or {}
        expected_bbox = _region_expected_bbox(db, region, scope="admin")
        gdf_raw = gpd.read_file(gpkg_artifact.path, layer="critical_facilities")
        prep = prepare_vector_geodataframe(
            gdf_raw,
            geometry_family="point",
            metric_epsg=region.metric_epsg,
            expected_extent_bbox=expected_bbox,
            dedupe_column="source_feature_id",
            required_columns=("facility_type",),
        )
        all_checks = list(verified.checks) + prep.checks
        acquired_at = _parse_iso_datetime(verified.raw.get("downloaded_at"))

        dataset_name = (
            _clean_str(src_meta.get("dataset_title")) or "Fasilitas Penting Karawang (OSM Overpass)"
        )
        dataset_desc = _clean_str(src_meta.get("description")) or (
            "Sekolah, rumah sakit, puskesmas, klinik, kantor pemerintahan, "
            "polisi, pemadam, dan titik evakuasi."
        )
        source_ref = (
            _clean_str(src_meta.get("source_reference"))
            or f"{verified.dataset_id} · {verified.dataset_slug}"
        )
        source_type_val = _clean_str(src_meta.get("source_type")) or (
            "open_data_download" if verified.prototype_source else "file_delivery"
        )
        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name=dataset_name,
            description=dataset_desc,
            provider=str(src_meta.get("provider", "OpenStreetMap contributors")),
            source_type=source_type_val,
            source_reference=source_ref,
            source_url=_clean_str(src_meta.get("source_url")),
            data_type="vector",
            data_origin=verified.data_origin,
            layer_group="buildings_population",
            spatial_resolution_m=None,
            resolution_note=(
                "Titik lokasi fasilitas penting & evakuasi (resmi Pemda/BPBD + pelengkap OSM)"
            ),
            temporal_resolution="static",
            temporal_coverage_start=None,
            temporal_coverage_end=acquired_at,
            native_crs=prep.source_crs,
            units=None,
            license_text=str(src_meta.get("license", "ODbL 1.0")),
            license_url=_clean_str(src_meta.get("license_url")),
            citation=_clean_str(src_meta.get("citation")) or "© OpenStreetMap contributors",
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
            asset_key="karawang_osm_facilities",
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
            step="load_postgis",
            message=f"Memuat {len(prep.gdf)} fasilitas penting & spatial join ke batas desa.",
            progress=60.0,
        )

        # ADR-038: preserve manually verified/edited/deactivated facilities across re-imports
        preserved_raw: list[Any] = list(
            db.execute(
                text(
                    """
                    SELECT source_feature_id
                    FROM public.critical_facilities
                    WHERE region_id = :rid
                      AND source_feature_id IS NOT NULL
                      AND COALESCE((attributes->>'manual_override')::boolean, false) = true
                    """
                ),
                {"rid": str(region.id)},
            )
            .scalars()
            .all()
        )
        preserved_source_ids: set[str] = {str(sid) for sid in preserved_raw}

        preserved_active_count = int(
            db.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM public.critical_facilities
                    WHERE region_id = :rid
                      AND is_current = true
                      AND COALESCE((attributes->>'manual_override')::boolean, false) = true
                    """
                ),
                {"rid": str(region.id)},
            ).scalar_one()
        )

        db.execute(
            text(
                """
                UPDATE public.critical_facilities
                SET is_current = false
                WHERE region_id = :rid
                  AND is_current = true
                  AND COALESCE((attributes->>'manual_override')::boolean, false) = false
                """
            ),
            {"rid": str(region.id)},
        )

        allowed_types = {
            "school",
            "hospital",
            "puskesmas",
            "clinic",
            "fire_station",
            "police",
            "government_office",
            "evacuation_site",
            "other",
        }
        fac_rows: list[CriticalFacility] = []
        skipped_manual_overrides = 0
        for idx, row in prep.gdf.iterrows():
            src_id = _clean_str(row.get("source_feature_id")) or f"row-{idx}"
            if src_id in preserved_source_ids:
                skipped_manual_overrides += 1
                continue
            raw_type = (_clean_str(row.get("facility_type")) or "other").lower()
            fac_type = raw_type if raw_type in allowed_types else "other"
            raw_ver = (_clean_str(row.get("verification_status")) or "unverified").lower()
            ver_status = raw_ver if raw_ver in {"verified", "unverified"} else "unverified"
            row_proto = ver_status != "verified"
            fac_rows.append(
                CriticalFacility(
                    region_id=region.id,
                    name=_clean_str(row.get("name")),
                    facility_type=fac_type,
                    geom=_geom_wkt(row.geometry),
                    source_asset_id=asset.id,
                    source_feature_id=src_id,
                    verification_status=ver_status,
                    attributes={
                        "osm_amenity": _clean_str(row.get("osm_amenity")),
                        "osm_healthcare": _clean_str(row.get("osm_healthcare")),
                        "osm_office": _clean_str(row.get("osm_office")),
                        "source_origin": _clean_str(row.get("source_origin")),
                        "sub_type": _clean_str(row.get("sub_type")),
                        "prototype_source": row_proto,
                    },
                    is_current=True,
                )
            )
        if fac_rows:
            db.add_all(fac_rows)
            db.flush()

        if preserved_active_count > 0 or skipped_manual_overrides > 0:
            log_job_step(
                db,
                job_id=job.id,
                step="preserve_manual_overrides",
                message=(
                    f"ADR-038: mempertahankan {preserved_active_count} fasilitas manual_override "
                    f"(melewati {skipped_manual_overrides} baris duplikat dari sumber)."
                ),
                progress=72.0,
            )

        # Deterministic LATERAL spatial join to current village boundaries (handles shared edges).
        db.execute(
            text(
                """
                UPDATE public.critical_facilities cf
                SET admin_area_id = matched.area_id
                FROM (
                    SELECT
                        f.id AS fac_id,
                        v.id AS area_id
                    FROM public.critical_facilities f
                    JOIN LATERAL (
                        SELECT aa.id
                        FROM public.administrative_areas aa
                        WHERE aa.region_id = :region_id
                          AND aa.level = 'village'
                          AND aa.is_current = true
                          AND ST_Intersects(aa.geom, f.geom)
                        ORDER BY ST_Covers(aa.geom, f.geom) DESC, aa.code ASC
                        LIMIT 1
                    ) v ON true
                    WHERE f.source_asset_id = :asset_id
                ) matched
                WHERE cf.id = matched.fac_id
                """
            ),
            {"asset_id": str(asset.id), "region_id": str(region.id)},
        )

        inside_count = int(
            db.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM public.critical_facilities
                    WHERE source_asset_id = :asset_id AND admin_area_id IS NOT NULL
                    """
                ),
                {"asset_id": str(asset.id)},
            ).scalar_one()
        )
        outside_buffer_count = len(fac_rows) - inside_count
        all_checks.append(
            QualityCheckRecord(
                check_type="attribute_consistency",
                result="warning" if outside_buffer_count > 0 else "passed",
                metric_value=float(inside_count),
                threshold="Spatial join to village polygons (buffer features flagged separately)",
                details={
                    "inside_admin_count": inside_count,
                    "outside_admin_buffer_count": outside_buffer_count,
                },
            )
        )

        quality_status = _record_checks(
            db, dataset_id=dataset.id, asset_id=asset.id, job_id=job.id, checks=all_checks
        )
        dataset.quality_status = quality_status
        dataset.status = "available"

        layer = _upsert_map_layer(
            db,
            slug="karawang-critical-facilities-osm",
            name="Fasilitas Penting (Sekolah, RS, Puskesmas, Kantor)",
            group_code="buildings_population",
            dataset=dataset,
            current_asset_id=asset.id,
            layer_type="geojson",
            source_config={
                "endpoint": "/api/v1/facilities?format=geojson",
                "geometry_type": "point",
            },
            style={
                "circleRadius": 4.5,
                "classProperty": "facility_type",
                "classColors": {
                    "hospital": "#DC2626",
                    "puskesmas": "#EF4444",
                    "clinic": "#F87171",
                    "school": "#2563EB",
                    "government_office": "#334155",
                    "police": "#1E293B",
                    "fire_station": "#EA580C",
                    "evacuation_site": "#16A34A",
                    "other": "#64748B",
                },
            },
            legend={
                "title": "Fasilitas Penting",
                "items": [
                    {"label": "RS / Puskesmas / Klinik", "color": "#DC2626", "swatch": "point"},
                    {"label": "Sekolah", "color": "#2563EB", "swatch": "point"},
                    {
                        "label": "Pemerintahan / Polisi / Damkar",
                        "color": "#334155",
                        "swatch": "point",
                    },
                    {"label": "Titik evakuasi", "color": "#16A34A", "swatch": "point"},
                ],
            },
            default_visible=False,
            default_opacity=0.95,
            sort_order=81,
            actor_user_id=requested_by,
        )

        record_audit_log(
            db,
            action="dataset.imported",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "slug": dataset.slug,
                "asset_id": str(asset.id),
                "features_loaded": len(fac_rows),
            },
        )
        db.execute(text("ANALYZE public.critical_facilities"))
        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "asset_id": str(asset.id),
                "features_loaded": len(fac_rows),
                "layers_updated": [layer.slug],
            },
        )
        return ImportSummary(
            job_id=job.id,
            dataset_id=dataset.id,
            dataset_slug=dataset.slug,
            quality_status=quality_status,
            assets_registered=1,
            features_loaded=len(fac_rows),
            layers_updated=[layer.slug],
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise


def _infer_external_dataset_meta(verified: VerifiedManifest) -> dict[str, Any]:
    raw = verified.raw
    cols = raw.get("source_collections") or []
    first_col = cols[0] if isinstance(cols, list) and cols else {}
    provider = str(first_col.get("name") or raw.get("executed_by") or "Colab + GEE Prototype")
    license_text = (
        " / ".join(
            sorted(
                {str(c.get("license")) for c in cols if isinstance(c, dict) and c.get("license")}
            )
        )
        or "Belum diverifikasi"
    )
    citation = (
        "; ".join(str(c.get("citation")) for c in cols if isinstance(c, dict) and c.get("citation"))
        or None
    )
    source_ref = f"{verified.dataset_id} · " + ", ".join(
        str(c.get("collection_id")) for c in cols if isinstance(c, dict) and c.get("collection_id")
    )

    slug = verified.dataset_slug
    if "hydro-units" in slug:
        return {
            "name": "Batas DAS Citarum & Sub-DAS (+ DAS Lokal, HydroBASINS L8)",
            "description": "Sub-DAS Citarum (hulu, zona waduk, hilir) dan DAS lokal Karawang.",
            "provider": provider,
            "source_reference": source_ref,
            "data_type": "vector",
            "layer_group": "rivers_hydrology",
            "analysis_type": "hydro_units",
            "resolution_note": "Sub-DAS HydroBASINS Level 8 (model global)",
            "temporal_resolution": "static",
            "license": license_text,
            "citation": citation,
            "units": None,
        }
    if "dem-glo30" in slug or "dem-fabdem" in slug or "dem-demnas" in slug:
        is_demnas = any(
            isinstance(c, dict)
            and (
                "demnas" in str(c.get("collection_id", "")).lower()
                or "demnas" in str(c.get("name", "")).lower()
            )
            for c in cols
        )
        if is_demnas:
            return {
                "name": "DEMNAS Resmi BIG (±8 m, Float32), Turunan Topografi & HAND Internal",
                "description": (
                    "Mosaik 10 lembar resmi DEMNAS BIG v1.0 Float32 (~8,35 m, EGM2008) pada "
                    "EPSG:32748: DEM elevasi 8 m, kemiringan lereng, hillshade, elevasi relatif "
                    "lokal 500 m, dan HAND internal berbasis jaringan sungai RBI/DPUPR (D-09)."
                ),
                "provider": (
                    "Badan Informasi Geospasial (BIG — DEMNAS v1.0) & Olahan Internal (D-09)"
                ),
                "source_reference": source_ref,
                "data_type": "raster",
                "layer_group": "elevation_terrain",
                "analysis_type": "terrain",
                "resolution_note": (
                    "DEMNAS BIG ±8 m (Float32, EGM2008) & HAND Internal 8 m (EPSG:32748)"
                ),
                "temporal_resolution": "static",
                "license": license_text,
                "citation": citation,
                "units": "m / deg",
            }
        is_fabdem = any(
            isinstance(c, dict)
            and (
                "fabdem" in str(c.get("collection_id", "")).lower()
                or "fabdem" in str(c.get("name", "")).lower()
            )
            for c in cols
        )
        if is_fabdem:
            return {
                "name": "DEM Bare-Earth FABDEM (30 m), Turunan Topografi & HAND MERIT Hydro",
                "description": (
                    "Kumpulan COG EPSG:32748 berbasis FABDEM bare-earth DTM 30 m (float32, "
                    "bangunan & kanopi dihilangkan): DEM elevasi, kemiringan lereng, hillshade, "
                    "elevasi relatif lokal 500 m, dan HAND MERIT 90 m."
                ),
                "provider": "University of Bristol / Fathom (FABDEM 30 m) & MERIT Hydro v1.0.1",
                "source_reference": source_ref,
                "data_type": "raster",
                "layer_group": "elevation_terrain",
                "analysis_type": "terrain",
                "resolution_note": (
                    "FABDEM bare-earth DTM 30 m (CC-BY-NC-SA 4.0); HAND ±90 m (EPSG:32748)"
                ),
                "temporal_resolution": "static",
                "license": license_text,
                "citation": citation,
                "units": "m / deg",
            }
        return {
            "name": "DEM Copernicus GLO-30, Turunan Topografi & HAND MERIT Hydro",
            "description": (
                "Kumpulan COG EPSG:32748: DEM 30 m, kemiringan lereng, hillshade, "
                "elevasi relatif lokal 500 m, dan HAND MERIT Hydro 90 m."
            ),
            "provider": "ESA Copernicus DEM GLO-30 & MERIT Hydro v1.0.1",
            "source_reference": source_ref,
            "data_type": "raster",
            "layer_group": "elevation_terrain",
            "analysis_type": "terrain",
            "resolution_note": "DEM/Slope/Hillshade 30 m; HAND ±90 m (EPSG:32748)",
            "temporal_resolution": "static",
            "license": license_text,
            "citation": citation,
            "units": "m / deg",
        }
    if "rainfall-chirps" in slug:
        return {
            "name": "Curah Hujan Harian CHIRPS V3 per Sub-DAS & Kecamatan",
            "description": "Estimasi curah hujan harian satelit CHIRPS V3 (3 tahun terakhir, UTC).",
            "provider": "UCSB Climate Hazards Center (CHIRPS V3 Daily SAT)",
            "source_reference": source_ref,
            "data_type": "timeseries",
            "layer_group": "rainfall",
            "analysis_type": "rainfall_aggregation",
            "resolution_note": "±5,5 km (0,05°); agregasi zonal harian UTC",
            "temporal_resolution": "daily",
            "license": license_text,
            "citation": citation,
            "units": "mm/day",
        }
    if "soil-usda-scs-cn" in slug:
        return {
            "name": "Tekstur Tanah USDA (HSG A-D) & SCS Curve Number (Eksisting vs RTRW 2025)",
            "description": (
                "Kumpulan COG 20 m EPSG:32748: kelompok tanah hidrologi (HSG A-D), konduktivitas "
                "hidrolik jenuh Ks (mm/jam), serta peta SCS Curve Number (AMC-II) kondisi tutupan "
                "lahan eksisting (WorldCover) dan skenario alih fungsi kawasan terbangun RTRW 2025."
            ),
            "provider": "OpenLandMap USDA Soil Texture (0 cm, 250 m), ESA WorldCover & RTRW 2025",
            "source_reference": source_ref,
            "data_type": "raster",
            "layer_group": "elevation_terrain",
            "analysis_type": "terrain",
            "resolution_note": "Grid 20 m EPSG:32748 (tanah asli 250 m, tutupan lahan 10-20 m)",
            "temporal_resolution": "static",
            "license": license_text,
            "citation": citation,
            "units": "CN / mm/hr",
        }
    if "s1-inundation-archive" in slug:
        return {
            "name": "Arsip Deteksi Anomali Genangan Sentinel-1 & Konteks Lahan (3 Tahun)",
            "description": (
                "Kumpulan COG 20 m EPSG:32748: konteks lahan (permukiman/sawah/tambak), masker "
                "eksklusi air permanen & lereng curam, jumlah observasi/deteksi Sentinel-1, serta "
                "rasio frekuensi pengamatan deskriptif (bukan probabilitas banjir)."
            ),
            "provider": "ESA Copernicus Sentinel-1 GRD, ESA WorldCover v200 & JRC GSW (via GEE)",
            "source_reference": source_ref,
            "data_type": "raster",
            "layer_group": "flood_events_detection",
            "analysis_type": "inundation_frequency",
            "resolution_note": "Grid ekspor 20 m (EPSG:32748); v0-prototype (unvalidated)",
            "temporal_resolution": "3-year archive (baseline 2017–2023)",
            "license": license_text,
            "citation": citation,
            "units": "ratio / count",
        }
    if "inundation-hotspot" in slug:
        return {
            "name": "Kandidat Poligon Titik Rawan Genangan Karawang (N5)",
            "description": (
                "Poligon kandidat titik rawan genangan berbasis arsip anomali Sentinel-1 "
                "(MMU >= 5.000 m²) dilengkapi fraksi konteks lahan dan indikator fisik E3."
            ),
            "provider": "Olahan Sentinel-1 + WorldCover + MERIT Hydro + GLO-30 (v0-prototype)",
            "source_reference": source_ref,
            "data_type": "vector",
            "layer_group": "inundation_hotspots",
            "analysis_type": "inundation_hotspots",
            "resolution_note": "Vektor poligon MMU 5.000 m² dari grid 20 m (unvalidated)",
            "temporal_resolution": "3-year archive",
            "license": license_text,
            "citation": citation,
            "units": "m² / ratio",
        }
    if "exposure-inputs" in slug:
        return {
            "name": "Input Paparan Non-Resmi: Google Open Buildings v3 & WorldPop 100 m",
            "description": (
                "Jejak bangunan Google Open Buildings v3 di sekitar kandidat hotspot (+ buffer "
                "200 m) dan grid estimasi penduduk WorldPop 100 m (perkiraan publik non-resmi)."
            ),
            "provider": "Google Research Open Buildings v3 & WorldPop (via GEE)",
            "source_reference": source_ref,
            "data_type": "vector",
            "layer_group": "buildings_population",
            "analysis_type": "exposure",
            "resolution_note": "Bangunan ~0,5 m (confidence >= 0,65); WorldPop 100 m EPSG:32748",
            "temporal_resolution": "static",
            "license": license_text,
            "citation": citation,
            "units": "buildings / persons",
        }
    return {
        "name": f"AOI Analisis Kabupaten Karawang ({verified.dataset_id})",
        "description": "Poligon AOI administratif dan wilayah deteksi buffer 3 km (EPSG:32748).",
        "provider": provider,
        "source_reference": source_ref,
        "data_type": "vector",
        "layer_group": "administrative",
        "analysis_type": "aoi_setup",
        "resolution_note": "Poligon AOI EPSG:4326 (buffer dihitung pada EPSG:32748)",
        "temporal_resolution": "static",
        "license": license_text,
        "citation": citation,
        "units": None,
    }


def _validate_rainfall_csv(artifact: VerifiedArtifact) -> list[QualityCheckRecord]:
    """Validate CHIRPS zonal rainfall CSV rows (non-negative values, non-empty dates)."""
    row_count = 0
    neg_count = 0
    null_count = 0
    min_date: str | None = None
    max_date: str | None = None

    with artifact.path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            row_count += 1
            date_val = (row.get("date_utc") or row.get("date") or "").strip()
            mean_raw = (row.get("mean_mm") or row.get("rainfall_mm") or "").strip()
            if not date_val or not mean_raw:
                null_count += 1
                continue
            if min_date is None or date_val < min_date:
                min_date = date_val
            if max_date is None or date_val > max_date:
                max_date = date_val
            try:
                val = float(mean_raw)
                if val < 0:
                    neg_count += 1
            except ValueError:
                null_count += 1

    if row_count == 0:
        raise ImportValidationError("empty-csv", f"CSV '{artifact.filename}' tidak memiliki baris.")
    if neg_count > 0:
        raise ImportValidationError(
            "invalid-value-range",
            f"CSV '{artifact.filename}' memiliki {neg_count} nilai curah hujan negatif.",
        )

    return [
        QualityCheckRecord(
            check_type="value_range",
            result="warning" if null_count > 0 else "passed",
            metric_value=float(row_count),
            threshold="rainfall >= 0 mm/day, 0 null rows",
            details={
                "filename": artifact.filename,
                "row_count": row_count,
                "null_rows": null_count,
                "negative_rows": neg_count,
            },
        ),
        QualityCheckRecord(
            check_type="date_range",
            result="passed",
            details={"filename": artifact.filename, "min_date": min_date, "max_date": max_date},
        ),
    ]


def _register_n2_raster_layers(
    db: Session,
    *,
    dataset: Dataset,
    asset_by_filename: dict[str, DataAsset],
    actor_user_id: UUID | None,
) -> list[str]:
    """Register live TiTiler COG layers for N2 DEM (DEMNAS/FABDEM/GLO-30), HAND, Slope."""
    is_demnas = "dem_demnas_detection_8m_32748.tif" in asset_by_filename
    is_fabdem = not is_demnas and "dem_fabdem_detection_30m_32748.tif" in asset_by_filename

    if is_demnas:
        dem_filename = "dem_demnas_detection_8m_32748.tif"
        dem_label = "DEMNAS Resmi BIG 8 m"
        deriv_label = "DEMNAS 8 m"
        slope_filename = "slope_deg_detection_8m_32748.tif"
        hillshade_filename = "hillshade_detection_8m_32748.tif"
    elif is_fabdem:
        dem_filename = "dem_fabdem_detection_30m_32748.tif"
        dem_label = "FABDEM 30 m Bare-Earth"
        deriv_label = "FABDEM 30 m"
        slope_filename = "slope_deg_detection_30m_32748.tif"
        hillshade_filename = "hillshade_detection_30m_32748.tif"
    else:
        dem_filename = "dem_glo30_detection_30m_32748.tif"
        dem_label = "Copernicus GLO-30"
        deriv_label = "GLO-30"
        slope_filename = "slope_deg_detection_30m_32748.tif"
        hillshade_filename = "hillshade_detection_30m_32748.tif"

    is_internal_hand = "hand_demnas_detection_8m_32748.tif" in asset_by_filename
    hand_filename = (
        "hand_demnas_detection_8m_32748.tif"
        if is_internal_hand
        else "hand_merit_detection_90m_32748.tif"
    )
    hand_name = (
        "HAND — Tinggi Relatif terhadap Drainase (Internal DEMNAS 8 m)"
        if is_internal_hand
        else "HAND — Tinggi Relatif terhadap Drainase (MERIT Hydro)"
    )
    hand_legend_title = "HAND Internal (DEMNAS 8 m)" if is_internal_hand else "HAND (MERIT Hydro)"

    specs: list[dict[str, Any]] = [
        {
            "filename": dem_filename,
            "slug": "karawang-dem-glo30",
            "name": f"DEM Elevasi ({dem_label})",
            "rescale": "0,120",
            "colormap": "terrain",
            "opacity": 0.72,
            "sort_order": 30,
            "legend": {
                "title": f"Elevasi ({dem_label})",
                "unit": "mdpl",
                "items": [
                    {
                        "label": "< 5 m (pesisir / dataran rendah)",
                        "color": "#1D4ED8",
                        "swatch": "fill",
                    },
                    {"label": "5–25 m (dataran banjir)", "color": "#60A5FA", "swatch": "fill"},
                    {"label": "25–120 m (perbukitan rendah)", "color": "#A3E635", "swatch": "fill"},
                    {"label": "> 120 m (perbukitan selatan)", "color": "#CA8A04", "swatch": "fill"},
                ],
            },
        },
        {
            "filename": hand_filename,
            "slug": "karawang-hand-merit",
            "name": hand_name,
            "rescale": "0,10",
            "colormap": "blues_r",
            "opacity": 0.7,
            "sort_order": 31,
            "legend": {
                "title": hand_legend_title,
                "unit": "m",
                "items": [
                    {
                        "label": "0–2 m (sangat rendah terhadap drainase)",
                        "color": "#1E3A8A",
                        "swatch": "fill",
                    },
                    {"label": "2–5 m (rendah)", "color": "#3B82F6", "swatch": "fill"},
                    {"label": "> 5 m (relatif tinggi)", "color": "#E2E8F0", "swatch": "fill"},
                ],
            },
        },
        {
            "filename": slope_filename,
            "slug": "karawang-slope-glo30",
            "name": f"Kemiringan Lereng (Turunan {deriv_label})",
            "rescale": "0,25",
            "colormap": "ylorrd",
            "opacity": 0.65,
            "sort_order": 32,
            "legend": {
                "title": "Kemiringan Lereng",
                "unit": "derajat",
                "items": [
                    {
                        "label": "0–2° (sangat datar / rentan genangan)",
                        "color": "#FEF08A",
                        "swatch": "fill",
                    },
                    {"label": "2–8° (landai)", "color": "#FB923C", "swatch": "fill"},
                    {"label": "> 8° (miring / perbukitan)", "color": "#DC2626", "swatch": "fill"},
                ],
            },
        },
        {
            "filename": hillshade_filename,
            "slug": "karawang-hillshade-glo30",
            "name": f"Hillshade Relief (Turunan {deriv_label})",
            "rescale": "1,255",
            "colormap": "gray",
            "opacity": 0.45,
            "sort_order": 33,
            "legend": {
                "title": "Hillshade Relief",
                "items": [
                    {"label": "Bayangan lereng", "color": "#475569", "swatch": "fill"},
                    {"label": "Permukaan terang", "color": "#E2E8F0", "swatch": "fill"},
                ],
            },
        },
    ]

    updated: list[str] = []
    for spec in specs:
        asset = asset_by_filename.get(spec["filename"])
        if asset is None:
            continue
        tile_url = (
            f"/tiles/assets/{asset.id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
            f"?rescale={spec['rescale']}&colormap_name={spec['colormap']}"
        )
        layer = _upsert_map_layer(
            db,
            slug=spec["slug"],
            name=spec["name"],
            group_code="elevation_terrain",
            dataset=dataset,
            current_asset_id=asset.id,
            layer_type="raster_tiles",
            source_config={
                "asset_id": str(asset.id),
                "tile_url_template": tile_url,
                "tile_size": 256,
            },
            style={
                "rescale": spec["rescale"],
                "colormap_name": spec["colormap"],
            },
            legend=spec["legend"],
            default_visible=False,
            default_opacity=spec["opacity"],
            sort_order=spec["sort_order"],
            actor_user_id=actor_user_id,
        )
        updated.append(layer.slug)
    cn_base_asset = asset_by_filename.get("cn_baseline_existing_20m_32748.tif")
    if cn_base_asset is not None:
        tile_url = (
            f"/tiles/assets/{cn_base_asset.id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
            "?rescale=55,98&colormap_name=ylorrd"
        )
        layer = _upsert_map_layer(
            db,
            slug="karawang-scs-cn-baseline",
            name="SCS Curve Number (CN) — Kondisi Eksisting (Tanah USDA)",
            group_code="elevation_terrain",
            dataset=dataset,
            current_asset_id=cn_base_asset.id,
            layer_type="raster_tiles",
            source_config={
                "asset_id": str(cn_base_asset.id),
                "tile_url_template": tile_url,
                "tile_size": 256,
            },
            style={"rescale": "55,98", "colormap_name": "ylorrd"},
            legend={
                "title": "SCS Curve Number (AMC-II)",
                "unit": "CN",
                "items": [
                    {"label": "< 75 (daya resap sedang)", "color": "#FEF08A", "swatch": "fill"},
                    {"label": "75-85 (sawah / lempung C-D)", "color": "#FB923C", "swatch": "fill"},
                    {"label": "88-93 (kawasan terbangun)", "color": "#DC2626", "swatch": "fill"},
                    {"label": "98 (badan air / tambak)", "color": "#7F1D1D", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.68,
            sort_order=35,
            actor_user_id=actor_user_id,
        )
        updated.append(layer.slug)

    cn_rtrw_asset = asset_by_filename.get("cn_rtrw2025_landuse_change_20m_32748.tif")
    if cn_rtrw_asset is not None:
        tile_url = (
            f"/tiles/assets/{cn_rtrw_asset.id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
            "?rescale=55,98&colormap_name=ylorrd"
        )
        layer = _upsert_map_layer(
            db,
            slug="karawang-scs-cn-rtrw2025",
            name="SCS Curve Number (CN) — Skenario Alih Fungsi RTRW 2025",
            group_code="elevation_terrain",
            dataset=dataset,
            current_asset_id=cn_rtrw_asset.id,
            layer_type="raster_tiles",
            source_config={
                "asset_id": str(cn_rtrw_asset.id),
                "tile_url_template": tile_url,
                "tile_size": 256,
            },
            style={"rescale": "55,98", "colormap_name": "ylorrd"},
            legend={
                "title": "SCS Curve Number (RTRW 2025)",
                "unit": "CN",
                "items": [
                    {"label": "< 75 (daya resap sedang)", "color": "#FEF08A", "swatch": "fill"},
                    {"label": "75-85 (sawah KP2B)", "color": "#FB923C", "swatch": "fill"},
                    {
                        "label": "88-93 (rencana terbangun RTRW)",
                        "color": "#DC2626",
                        "swatch": "fill",
                    },
                    {"label": "98 (badan air / tambak)", "color": "#7F1D1D", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.68,
            sort_order=36,
            actor_user_id=actor_user_id,
        )
        updated.append(layer.slug)

    return updated


def _register_n4_and_n6_raster_layers(
    db: Session,
    *,
    dataset: Dataset,
    asset_by_filename: dict[str, DataAsset],
    actor_user_id: UUID | None,
) -> list[str]:
    """Register live TiTiler COG layers for N4 (land context, S1 frequency) and N6 (WorldPop)."""
    updated: list[str] = []

    lc_asset = asset_by_filename.get("land_context_10m_32748.tif") or asset_by_filename.get(
        "land_context_20m_32748.tif"
    )
    if lc_asset is not None:
        discrete_cmap = (
            '{"1":[220,38,38,215],"2":[101,163,13,180],"3":[2,132,199,205],"4":[148,163,184,85]}'
        )
        tile_url = (
            f"/tiles/assets/{lc_asset.id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
            f"?colormap={quote(discrete_cmap, safe='')}"
        )
        layer = _upsert_map_layer(
            db,
            slug="karawang-landcover-water-mask",
            name="Tutupan Lahan (Sawah/Permukiman) & Masker Air/Tambak",
            group_code="satellite_imagery",
            dataset=dataset,
            current_asset_id=lc_asset.id,
            layer_type="raster_tiles",
            source_config={
                "asset_id": str(lc_asset.id),
                "tile_url_template": tile_url,
                "tile_size": 256,
            },
            style={"colormap": discrete_cmap},
            legend={
                "title": "Konteks Lahan & Masker (N4)",
                "items": [
                    {"label": "Permukiman / terbangun", "color": "#DC2626", "swatch": "fill"},
                    {
                        "label": "Sawah / pertanian (flag irigasi musiman)",
                        "color": "#65A30D",
                        "swatch": "fill",
                    },
                    {
                        "label": "Air permanen / tambak (dikecualikan)",
                        "color": "#0284C7",
                        "swatch": "fill",
                    },
                    {"label": "Tutupan lahan lain", "color": "#94A3B8", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.65,
            sort_order=50,
            actor_user_id=actor_user_id,
        )
        updated.append(layer.slug)

    freq_asset = asset_by_filename.get("s1_freq_ratio_10m_32748.tif") or asset_by_filename.get(
        "s1_freq_ratio_20m_32748.tif"
    )
    if freq_asset is not None:
        is_10m = "10m" in freq_asset.asset_key
        tile_url = (
            f"/tiles/assets/{freq_asset.id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
            "?rescale=0.02,0.5&colormap_name=ylorrd"
        )
        layer = _upsert_map_layer(
            db,
            slug="karawang-s1-inundation-frequency",
            name=(
                "Frekuensi Anomali Genangan Sentinel-1 (Dual-Pol 10 m, Arsip 2017+)"
                if is_10m
                else "Frekuensi Anomali Genangan Sentinel-1 (Deskriptif, 3 Tahun)"
            ),
            group_code="flood_events_detection",
            dataset=dataset,
            current_asset_id=freq_asset.id,
            layer_type="raster_tiles",
            source_config={
                "asset_id": str(freq_asset.id),
                "tile_url_template": tile_url,
                "tile_size": 256,
            },
            style={"rescale": "0.02,0.5", "colormap_name": "ylorrd"},
            legend={
                "title": "Frekuensi Deteksi S1 (Bukan Probabilitas)",
                "unit": "rasio",
                "items": [
                    {
                        "label": "0,02–0,10 (jarang terdeteksi)",
                        "color": "#FEF08A",
                        "swatch": "fill",
                    },
                    {"label": "0,10–0,25 (berulang)", "color": "#FB923C", "swatch": "fill"},
                    {"label": "> 0,25 (sering terdeteksi)", "color": "#DC2626", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.72,
            sort_order=61,
            actor_user_id=actor_user_id,
        )
        updated.append(layer.slug)

    wp_asset = asset_by_filename.get("worldpop_karawang_100m_32748.tif")
    if wp_asset is not None:
        tile_url = (
            f"/tiles/assets/{wp_asset.id}/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
            "?rescale=0,80&colormap_name=magma_r"
        )
        layer = _upsert_map_layer(
            db,
            slug="karawang-worldpop-100m",
            name="Estimasi Kepadatan Penduduk WorldPop 100 m (Non-resmi)",
            group_code="buildings_population",
            dataset=dataset,
            current_asset_id=wp_asset.id,
            layer_type="raster_tiles",
            source_config={
                "asset_id": str(wp_asset.id),
                "tile_url_template": tile_url,
                "tile_size": 256,
            },
            style={"rescale": "0,80", "colormap_name": "magma_r"},
            legend={
                "title": "Estimasi Penduduk (Non-resmi)",
                "unit": "jiwa/ha",
                "items": [
                    {"label": "0–10 jiwa/ha (jarang)", "color": "#FDE68A", "swatch": "fill"},
                    {"label": "10–40 jiwa/ha (sedang)", "color": "#EA580C", "swatch": "fill"},
                    {"label": "> 40 jiwa/ha (padat)", "color": "#4C1D95", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.65,
            sort_order=82,
            actor_user_id=actor_user_id,
        )
        updated.append(layer.slug)

    return updated


def import_external_manifest(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> ImportSummary:
    """Import Colab/GEE external manifest (N0 AOI, N1 Hydro, N2 DEM/HAND, N3 CHIRPS, N4-N6)."""
    region_hint = _KARAWANG_FALLBACK_BBOX
    verified = verify_import_manifest(
        manifest_path,
        expected_extent_bbox=region_hint,
        require_all_artifacts=False,
    )
    region = _get_region(db, verified.region_code)

    checksum_bundle = ",".join(f"{a.filename}:{a.sha256[:12]}" for a in verified.artifacts)
    job = start_job(
        db,
        job_type="external_import",
        parameters={
            "dataset_slug": verified.dataset_slug,
            "dataset_id": verified.dataset_id,
            "checksums": checksum_bundle,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        meta = _infer_external_dataset_meta(verified)
        period_start = _parse_iso_datetime(verified.raw.get("period_start"))
        period_end = _parse_iso_datetime(verified.raw.get("period_end"))
        executed_at = _parse_iso_datetime(verified.raw.get("executed_at"))
        first_bbox = next((a.bbox_wgs84 for a in verified.artifacts if a.bbox_wgs84), None)
        first_res = next((a.resolution_m for a in verified.artifacts if a.resolution_m), None)

        dataset = _upsert_dataset(
            db,
            slug=verified.dataset_slug,
            name=meta["name"],
            description=meta["description"],
            provider=meta["provider"],
            source_type="notebook",
            source_reference=meta["source_reference"],
            source_url=None,
            data_type=meta["data_type"],
            data_origin=verified.data_origin,
            layer_group=meta["layer_group"],
            spatial_resolution_m=first_res,
            resolution_note=meta["resolution_note"],
            temporal_resolution=meta["temporal_resolution"],
            temporal_coverage_start=period_start,
            temporal_coverage_end=period_end,
            native_crs=f"EPSG:{verified.raw.get('crs_epsg', 4326)}",
            units=meta["units"],
            license_text=meta["license"],
            license_url=None,
            citation=meta["citation"],
            limitations=verified.limitations,
            visibility=verified.visibility,
            prototype_source=verified.prototype_source,
            bbox_wgs84=first_bbox,
            acquired_at=executed_at,
            actor_user_id=requested_by,
        )

        log_job_step(
            db,
            job_id=job.id,
            step="register_assets",
            message=f"Mendaftarkan {len(verified.artifacts)} artifak ke storage & katalog.",
            progress=35.0,
        )

        all_checks: list[QualityCheckRecord] = list(verified.checks)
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
                acquisition_start=period_start,
                acquisition_end=period_end,
                acquired_at=executed_at,
                job_id=job.id,
                parameters={
                    "notebook_id": verified.raw.get("notebook_id"),
                    "git_commit": verified.raw.get("git_commit"),
                    "band_names": art.band_names,
                    "notes": art.notes,
                },
                raster_metadata=art.raster_metadata,
                actor_user_id=requested_by,
            )
            asset_by_filename[art.filename] = asset
            all_checks.extend(art.checks)
            if art.asset_type == "csv":
                all_checks.extend(_validate_rainfall_csv(art))

        features_loaded = 0
        layers_updated: list[str] = []

        # Hook N0: update regions.detection_aoi (and admin_aoi if empty).
        if "karawang_detection_aoi.geojson" in asset_by_filename:
            det_art = next(
                a for a in verified.artifacts if a.filename == "karawang_detection_aoi.geojson"
            )
            prep_det = prepare_vector_geodataframe(
                gpd.read_file(det_art.path),
                geometry_family="polygon",
                metric_epsg=region.metric_epsg,
                expected_extent_bbox=_region_expected_bbox(db, region, scope="admin"),
            )
            all_checks.extend(prep_det.checks)
            dissolved_det = unary_union(list(prep_det.gdf.geometry))
            if isinstance(dissolved_det, Polygon):
                dissolved_det = MultiPolygon([dissolved_det])
            region.detection_aoi = _geom_wkt(dissolved_det)
            features_loaded += len(prep_det.gdf)

        # Hook N1: import hydrological_units + update regions.hydro_aoi / hydro_view.
        if "hydrological_units.geojson" in asset_by_filename:
            hu_art = next(
                a for a in verified.artifacts if a.filename == "hydrological_units.geojson"
            )
            hu_asset = asset_by_filename["hydrological_units.geojson"]
            prep_hu = prepare_vector_geodataframe(
                gpd.read_file(hu_art.path),
                geometry_family="polygon",
                metric_epsg=region.metric_epsg,
                expected_extent_bbox=_region_expected_bbox(db, region, scope="hydro"),
                dedupe_column="code",
                required_columns=("code", "name", "level"),
            )
            all_checks.extend(prep_hu.checks)
            dataset.spatial_coverage = _bbox_wkt(prep_hu.bbox_wgs84)
            hu_asset.bbox = _bbox_wkt(prep_hu.bbox_wgs84)

            log_job_step(
                db,
                job_id=job.id,
                step="load_hydro_units",
                message=f"Memuat {len(prep_hu.gdf)} sub-DAS ke tabel hydrological_units.",
                progress=70.0,
            )

            allowed_roles = {"upstream", "reservoir_zone", "downstream", "local"}
            for _, row in prep_hu.gdf.iterrows():
                code = str(row["code"]).strip()
                role_raw = _clean_str(row.get("role"))
                role_val = role_raw if role_raw in allowed_roles else None
                attrs = {
                    "basin_group": _clean_str(row.get("basin_group")),
                    "HYBAS_ID": _clean_str(row.get("HYBAS_ID")),
                    "MAIN_BAS": _clean_str(row.get("MAIN_BAS")),
                    "NEXT_DOWN": _clean_str(row.get("NEXT_DOWN")),
                    "prototype_source": True,
                }
                existing_hu = db.execute(
                    select(HydrologicalUnit).where(
                        HydrologicalUnit.region_id == region.id,
                        HydrologicalUnit.code == code,
                    )
                ).scalar_one_or_none()
                if existing_hu is None:
                    db.add(
                        HydrologicalUnit(
                            region_id=region.id,
                            code=code,
                            name=str(row["name"]).strip(),
                            level=str(row["level"]).strip(),
                            role=role_val,
                            geom=_geom_wkt(row.geometry),
                            area_m2=float(row["_computed_area_m2"]),
                            source_asset_id=hu_asset.id,
                            is_current=True,
                            attributes=attrs,
                            created_by=requested_by,
                        )
                    )
                else:
                    existing_hu.name = str(row["name"]).strip()
                    existing_hu.level = str(row["level"]).strip()
                    existing_hu.role = role_val
                    existing_hu.geom = _geom_wkt(row.geometry)
                    existing_hu.area_m2 = float(row["_computed_area_m2"])
                    existing_hu.source_asset_id = hu_asset.id
                    existing_hu.is_current = True
                    existing_hu.attributes = attrs
                features_loaded += 1

            dissolved_hydro = unary_union(list(prep_hu.gdf.geometry))
            if isinstance(dissolved_hydro, Polygon):
                dissolved_hydro = MultiPolygon([dissolved_hydro])
            region.hydro_aoi = _geom_wkt(dissolved_hydro)
            region.hydro_view = _bbox_wkt(prep_hu.bbox_wgs84)
            updated_settings = dict(region.settings)
            updated_settings["hydro_view_is_approximate"] = False
            updated_settings["hydro_view_note"] = (
                "Batas hidrologis DAS Citarum & lokal terimpor dari HydroBASINS L8 (N1, non-resmi)."
            )
            region.settings = updated_settings

            hydro_layer = _upsert_map_layer(
                db,
                slug="citarum-hydrological-units",
                name="Batas DAS Citarum & Sub-DAS (+ DAS Lokal)",
                group_code="rivers_hydrology",
                dataset=dataset,
                current_asset_id=hu_asset.id,
                layer_type="geojson",
                source_config={
                    "endpoint": "/api/v1/hydrological-units?format=geojson",
                    "geometry_type": "polygon",
                },
                style={
                    "fillColor": "#2563EB",
                    "fillOpacity": 0.22,
                    "lineColor": "#1E40AF",
                    "lineWidth": 1.6,
                    "classProperty": "role",
                    "classColors": {
                        "upstream": "#4F46E5",
                        "reservoir_zone": "#D97706",
                        "downstream": "#2563EB",
                        "local": "#0D9488",
                    },
                },
                legend={
                    "title": "Peran Sub-DAS",
                    "items": [
                        {"label": "Hulu DAS Citarum", "color": "#4F46E5", "swatch": "fill"},
                        {
                            "label": "Zona Waduk (Saguling–Cirata–Jatiluhur)",
                            "color": "#D97706",
                            "swatch": "fill",
                        },
                        {
                            "label": "Hilir DAS Citarum & Cibeet",
                            "color": "#2563EB",
                            "swatch": "fill",
                        },
                        {"label": "DAS Lokal Karawang", "color": "#0D9488", "swatch": "fill"},
                    ],
                },
                default_visible=False,
                default_opacity=0.65,
                sort_order=20,
                actor_user_id=requested_by,
            )
            layers_updated.append(hydro_layer.slug)
            db.execute(text("ANALYZE public.hydrological_units"))

        # Hook N2 / N4 / N6: register live TiTiler COG layers when matching rasters are present.
        if any(a.asset_type == "cog" for a in verified.artifacts):
            layers_updated.extend(
                _register_n2_raster_layers(
                    db,
                    dataset=dataset,
                    asset_by_filename=asset_by_filename,
                    actor_user_id=requested_by,
                )
            )
            layers_updated.extend(
                _register_n4_and_n6_raster_layers(
                    db,
                    dataset=dataset,
                    asset_by_filename=asset_by_filename,
                    actor_user_id=requested_by,
                )
            )

        # Record Methodology & AnalysisRun lineage for notebook exports (ADR-033).
        meth_code = _clean_str(verified.raw.get("methodology_code"))
        meth_ver = _clean_str(verified.raw.get("methodology_version")) or "v0-prototype"
        if meth_code:
            methodology = _ensure_methodology(
                db,
                code=meth_code,
                version=meth_ver,
                limitations=verified.limitations,
                doc_path=_clean_str(verified.raw.get("notebook_path")),
                parameters=dict(verified.raw.get("parameters") or {}),
            )
            run = AnalysisRun(
                analysis_type=meta["analysis_type"],
                region_id=region.id,
                methodology_id=methodology.id,
                job_id=job.id,
                parameters={
                    **(verified.raw.get("parameters") or {}),
                    "notebook_id": verified.raw.get("notebook_id"),
                    "git_commit": verified.raw.get("git_commit"),
                },
                period_start=period_start,
                period_end=period_end,
                status="completed",
                data_origin=(
                    verified.data_origin
                    if verified.data_origin in {"processed", "modeled", "satellite_estimate"}
                    else "processed"
                ),
                validation_status=str(verified.raw.get("validation_status", "unvalidated")),
                summary={
                    "dataset_slug": dataset.slug,
                    "assets_registered": len(asset_by_filename),
                    "layers_updated": layers_updated,
                },
                limitations=verified.limitations,
                created_by=requested_by,
            )
            db.add(run)
            db.flush()

        first_asset_id = next(iter(asset_by_filename.values())).id
        quality_status = _record_checks(
            db, dataset_id=dataset.id, asset_id=first_asset_id, job_id=job.id, checks=all_checks
        )
        dataset.quality_status = quality_status
        dataset.status = "available"

        record_audit_log(
            db,
            action="dataset.external_imported",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "slug": dataset.slug,
                "assets_registered": len(asset_by_filename),
                "features_loaded": features_loaded,
                "layers_updated": layers_updated,
                "quality_status": quality_status,
            },
        )

        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "assets_registered": len(asset_by_filename),
                "features_loaded": features_loaded,
                "layers_updated": layers_updated,
                "quality_status": quality_status,
            },
        )
        return ImportSummary(
            job_id=job.id,
            dataset_id=dataset.id,
            dataset_slug=dataset.slug,
            quality_status=quality_status,
            assets_registered=len(asset_by_filename),
            features_loaded=features_loaded,
            layers_updated=layers_updated,
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise
