"""Pure geoprocessing vector import & QA engine (no HTTP/DB dependencies, ADR-006)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from shapely import force_2d, make_valid
from shapely.geometry import (
    GeometryCollection,
    LineString,
    MultiLineString,
    MultiPoint,
    MultiPolygon,
    Point,
    Polygon,
    box,
)
from shapely.geometry.base import BaseGeometry

from app.geoprocessing.raster.cog import validate_cog

GeometryFamily = Literal["polygon", "line", "point"]
CheckResult = Literal["passed", "warning", "failed"]


class ImportValidationError(ValueError):
    """Raised when an imported vector, raster, or manifest fails hard QA gates."""

    def __init__(
        self,
        error_code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class QualityCheckRecord:
    """Structured QA result mapped directly to `data_quality_checks` rows."""

    check_type: str
    result: CheckResult
    metric_value: float | None = None
    threshold: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class PreparedVectorResult:
    """Validated EPSG:4326 GeoDataFrame plus metric columns, bbox, and QA records."""

    gdf: gpd.GeoDataFrame
    source_crs: str
    bbox_wgs84: tuple[float, float, float, float]
    checks: list[QualityCheckRecord]
    stats: dict[str, Any]


@dataclass(frozen=True)
class VerifiedArtifact:
    """Verified artifact file entry from an import manifest."""

    filename: str
    path: Path
    asset_type: str
    crs_epsg: int | None
    sha256: str
    size_bytes: int
    resolution_m: float | None
    band_names: list[str]
    nodata: float | None
    notes: str
    bbox_wgs84: tuple[float, float, float, float] | None = None
    raster_metadata: dict[str, Any] | None = None
    checks: tuple[QualityCheckRecord, ...] = ()


@dataclass(frozen=True)
class VerifiedManifest:
    """Validated manifest payload and verified on-disk artifacts."""

    manifest_path: Path
    raw: dict[str, Any]
    dataset_id: str
    dataset_slug: str
    region_code: str
    data_origin: str
    visibility: str
    prototype_source: bool
    limitations: str
    artifacts: list[VerifiedArtifact]
    skipped_optional_artifacts: list[str]
    checks: list[QualityCheckRecord]


def compute_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using streaming chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_geometry(geom: BaseGeometry, family: GeometryFamily) -> BaseGeometry | None:
    """Coerce a valid geometry into the target PostGIS type (MultiPolygon/MultiLineString/Point)."""
    if geom.is_empty:
        return None

    if family == "polygon":
        if isinstance(geom, Polygon):
            return MultiPolygon([geom])
        if isinstance(geom, MultiPolygon):
            polys = [p for p in geom.geoms if not p.is_empty]
            return MultiPolygon(polys) if polys else None
        if isinstance(geom, GeometryCollection):
            polys = []
            for part in geom.geoms:
                if isinstance(part, Polygon) and not part.is_empty:
                    polys.append(part)
                elif isinstance(part, MultiPolygon):
                    polys.extend(p for p in part.geoms if not p.is_empty)
            return MultiPolygon(polys) if polys else None
        return None

    if family == "line":
        if isinstance(geom, LineString):
            return MultiLineString([geom])
        if isinstance(geom, MultiLineString):
            lines = [ln for ln in geom.geoms if not ln.is_empty and len(ln.coords) >= 2]
            return MultiLineString(lines) if lines else None
        if isinstance(geom, GeometryCollection):
            lines = []
            for part in geom.geoms:
                if isinstance(part, LineString) and not part.is_empty and len(part.coords) >= 2:
                    lines.append(part)
                elif isinstance(part, MultiLineString):
                    lines.extend(ln for ln in part.geoms if not ln.is_empty and len(ln.coords) >= 2)
            return MultiLineString(lines) if lines else None
        return None

    if family == "point":
        if isinstance(geom, Point):
            return geom
        if isinstance(geom, MultiPoint) and len(geom.geoms) > 0:
            return Point(geom.geoms[0].x, geom.geoms[0].y)
        return geom.representative_point()

    return None


def prepare_vector_geodataframe(
    gdf: gpd.GeoDataFrame,
    *,
    geometry_family: GeometryFamily,
    metric_epsg: int,
    expected_extent_bbox: tuple[float, float, float, float] | None = None,
    dedupe_column: str | None = None,
    required_columns: tuple[str, ...] = (),
    simplify_tolerance_deg: float | None = None,
) -> PreparedVectorResult:
    """Validate, reproject, repair, deduplicate, and measure a vector GeoDataFrame.

    Hard rejections (raises ImportValidationError):
    - Missing CRS (`missing-crs`) — never assumes EPSG:4326 (ADR-006).
    - Missing required attribute columns (`missing-columns`).
    - Empty dataset after dropping null geometries (`empty-dataset`).
    - Unrepairable geometry incompatible with target geometry family (`invalid-geometry`).
    - Zero features intersecting expected region extent (`outside-aoi`).
    """
    checks: list[QualityCheckRecord] = []

    if gdf.crs is None:
        raise ImportValidationError(
            "missing-crs",
            "Dataset vektor tidak memiliki CRS/proyeksi eksplisit dan ditolak (ADR-006).",
        )
    source_crs = gdf.crs.to_string()
    checks.append(
        QualityCheckRecord(
            check_type="crs",
            result="passed",
            details={"source_crs": source_crs, "target_crs": "EPSG:4326"},
        )
    )

    missing_cols = [col for col in required_columns if col not in gdf.columns]
    if missing_cols:
        raise ImportValidationError(
            "missing-columns",
            f"Kolom wajib tidak ditemukan pada dataset vektor: {missing_cols}",
            details={"missing_columns": missing_cols},
        )

    total_raw = len(gdf)
    if total_raw == 0:
        raise ImportValidationError("empty-dataset", "Dataset vektor tidak memiliki fitur.")

    working = gdf.copy()
    null_geom_mask = working.geometry.isna() | working.geometry.is_empty
    null_geom_count = int(null_geom_mask.sum())
    if null_geom_count > 0:
        working = working.loc[~null_geom_mask].copy()
    checks.append(
        QualityCheckRecord(
            check_type="null_values",
            result="warning" if null_geom_count > 0 else "passed",
            metric_value=float(null_geom_count),
            threshold="0 null/empty geometries",
            details={"dropped_empty_geometries": null_geom_count, "raw_feature_count": total_raw},
        )
    )
    if len(working) == 0:
        raise ImportValidationError(
            "empty-dataset",
            "Seluruh geometri pada dataset vektor kosong atau null.",
        )

    # Reproject to canonical storage CRS EPSG:4326.
    if str(working.crs).upper() != "EPSG:4326":
        working = working.to_crs("EPSG:4326")

    # Validate & repair geometries explicitly, recording exact counts for QA transparency.
    invalid_found = 0
    repaired_count = 0
    unrepairable_count = 0
    stripped_to_2d_count = 0
    normalized_geoms: list[BaseGeometry | None] = []

    for geom in working.geometry:
        current: BaseGeometry = geom
        if getattr(current, "has_z", False) or getattr(current, "has_m", False):
            current = force_2d(current)
            stripped_to_2d_count += 1
        if not current.is_valid:
            invalid_found += 1
            current = make_valid(current)
            if current.is_valid:
                repaired_count += 1
        norm = _normalize_geometry(current, geometry_family)
        if norm is None or not norm.is_valid or norm.is_empty:
            unrepairable_count += 1
            normalized_geoms.append(None)
        else:
            normalized_geoms.append(norm)

    if unrepairable_count > 0:
        raise ImportValidationError(
            "invalid-geometry",
            f"{unrepairable_count} geometri tidak dapat diperbaiki menjadi tipe "
            f"'{geometry_family}' yang valid.",
            details={
                "invalid_found": invalid_found,
                "repaired": repaired_count,
                "unrepairable": unrepairable_count,
            },
        )

    working = working.set_geometry(
        gpd.GeoSeries(normalized_geoms, index=working.index, crs="EPSG:4326")
    )
    checks.append(
        QualityCheckRecord(
            check_type="geometry_validity",
            result="warning" if invalid_found > 0 else "passed",
            metric_value=float(invalid_found),
            threshold="0 invalid geometries (repaired via ST_MakeValid/make_valid)",
            details={
                "invalid_geometries_found": invalid_found,
                "invalid_geometries_repaired": repaired_count,
            },
        )
    )

    # Deduplication by canonical business/source key.
    duplicates_dropped = 0
    if dedupe_column and dedupe_column in working.columns:
        non_null_keys = working[dedupe_column].notna()
        dup_mask = non_null_keys & working.duplicated(subset=[dedupe_column], keep="first")
        duplicates_dropped = int(dup_mask.sum())
        sample_dups = (
            [str(v) for v in working.loc[dup_mask, dedupe_column].head(10).tolist()]
            if duplicates_dropped > 0
            else []
        )
        if duplicates_dropped > 0:
            working = working.loc[~dup_mask].copy()
        checks.append(
            QualityCheckRecord(
                check_type="duplicates",
                result="warning" if duplicates_dropped > 0 else "passed",
                metric_value=float(duplicates_dropped),
                threshold=f"0 duplicate keys on '{dedupe_column}'",
                details={
                    "dedupe_column": dedupe_column,
                    "duplicates_dropped": duplicates_dropped,
                    "sample_duplicate_keys": sample_dups,
                },
            )
        )

    # Extent validation against active region AOI / bbox.
    if expected_extent_bbox is not None:
        extent_box = box(*expected_extent_bbox)
        intersects_mask = working.geometry.intersects(extent_box)
        inside_count = int(intersects_mask.sum())
        outside_count = len(working) - inside_count
        if inside_count == 0:
            raise ImportValidationError(
                "outside-aoi",
                "Tidak ada satu pun fitur vektor yang beririsan dengan cakupan wilayah aktif.",
                details={
                    "expected_extent_bbox": list(expected_extent_bbox),
                    "dataset_bbox": [round(float(x), 6) for x in working.total_bounds],
                },
            )
        checks.append(
            QualityCheckRecord(
                check_type="extent",
                result="warning" if outside_count > 0 else "passed",
                metric_value=float(outside_count),
                threshold="All features intersect expected region extent",
                details={
                    "inside_count": inside_count,
                    "outside_count": outside_count,
                    "expected_extent_bbox": list(expected_extent_bbox),
                },
            )
        )

    # Metric calculations in region metric CRS (Karawang: EPSG:32748, ADR-006).
    metric_gdf = working.to_crs(epsg=metric_epsg)
    if geometry_family == "polygon":
        working["_computed_area_m2"] = metric_gdf.geometry.area.round(2)
    elif geometry_family == "line":
        working["_computed_length_m"] = metric_gdf.geometry.length.round(2)

    if simplify_tolerance_deg is not None and geometry_family == "polygon":
        display_geoms: list[BaseGeometry] = []
        for geom in working.geometry:
            simplified = geom.simplify(simplify_tolerance_deg, preserve_topology=True)
            if not simplified.is_valid:
                simplified = make_valid(simplified)
            norm_disp = _normalize_geometry(simplified, "polygon")
            display_geoms.append(norm_disp if norm_disp is not None else geom)
        working["_geom_display"] = display_geoms

    bounds = working.total_bounds
    bbox_wgs84 = (
        round(float(bounds[0]), 6),
        round(float(bounds[1]), 6),
        round(float(bounds[2]), 6),
        round(float(bounds[3]), 6),
    )

    stats: dict[str, Any] = {
        "raw_feature_count": total_raw,
        "valid_feature_count": len(working),
        "invalid_geometries_found": invalid_found,
        "invalid_geometries_repaired": repaired_count,
        "geometries_stripped_to_2d": stripped_to_2d_count,
        "duplicates_dropped": duplicates_dropped,
        "bbox_wgs84": list(bbox_wgs84),
        "metric_epsg": metric_epsg,
    }
    return PreparedVectorResult(
        gdf=working.reset_index(drop=True),
        source_crs=source_crs,
        bbox_wgs84=bbox_wgs84,
        checks=checks,
        stats=stats,
    )


def _inspect_cog_artifact(
    path: Path,
    *,
    expected_crs_epsg: int | None,
    expected_extent_bbox: tuple[float, float, float, float] | None,
) -> tuple[tuple[float, float, float, float], dict[str, Any], list[QualityCheckRecord]]:
    """Validate a COG raster artifact (COG compliance, CRS, extent, nodata ratio, stats)."""
    checks: list[QualityCheckRecord] = []

    cog_res = validate_cog(path)
    if not cog_res.is_valid:
        raise ImportValidationError(
            "invalid-cog",
            f"Raster '{path.name}' gagal validasi Cloud Optimized GeoTIFF: {cog_res.errors}",
            details={"filename": path.name, "errors": cog_res.errors},
        )
    checks.append(
        QualityCheckRecord(
            check_type="cog_validity",
            result="warning" if cog_res.warnings else "passed",
            details={"filename": path.name, "warnings": cog_res.warnings},
        )
    )

    with rasterio.open(path) as src:
        if src.crs is None:
            raise ImportValidationError(
                "missing-crs",
                f"Raster '{path.name}' tidak memiliki CRS eksplisit (ADR-006).",
            )
        actual_epsg = src.crs.to_epsg()
        if expected_crs_epsg is not None and actual_epsg != expected_crs_epsg:
            raise ImportValidationError(
                "crs-mismatch",
                f"CRS raster '{path.name}' adalah EPSG:{actual_epsg}, "
                f"diharapkan EPSG:{expected_crs_epsg}.",
            )
        checks.append(
            QualityCheckRecord(
                check_type="crs",
                result="passed",
                details={"filename": path.name, "crs_epsg": actual_epsg},
            )
        )

        w, s, e, n = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=16)
        bbox_wgs84 = (
            round(float(w), 6),
            round(float(s), 6),
            round(float(e), 6),
            round(float(n), 6),
        )

        if expected_extent_bbox is not None and not box(*bbox_wgs84).intersects(
            box(*expected_extent_bbox)
        ):
            raise ImportValidationError(
                "outside-aoi",
                f"Raster '{path.name}' berada di luar cakupan wilayah aktif.",
                details={"filename": path.name, "raster_bbox": list(bbox_wgs84)},
            )
        if expected_extent_bbox is not None:
            checks.append(
                QualityCheckRecord(
                    check_type="extent",
                    result="passed",
                    details={"filename": path.name, "bbox_wgs84": list(bbox_wgs84)},
                )
            )

        max_dim = max(src.width, src.height)
        if src.width * src.height > 4_000_000 and max_dim > 2048:
            scale = 2048.0 / float(max_dim)
            out_h = max(1, int(round(src.height * scale)))
            out_w = max(1, int(round(src.width * scale)))
            band = src.read(1, out_shape=(out_h, out_w), masked=True)
        else:
            band = src.read(1, masked=True)
        total_pixels = int(band.size)
        raw_data = np.asarray(band.data, dtype=np.float32)
        valid_mask = (~np.ma.getmaskarray(band)) & np.isfinite(raw_data)
        valid_pixels = int(np.count_nonzero(valid_mask))
        nodata_ratio = float(1.0 - (valid_pixels / total_pixels)) if total_pixels > 0 else 1.0
        if valid_pixels == 0:
            raise ImportValidationError(
                "empty-raster",
                f"Raster '{path.name}' memiliki 0 piksel valid (100% nodata).",
            )
        checks.append(
            QualityCheckRecord(
                check_type="nodata_ratio",
                result="warning" if nodata_ratio > 0.7 else "passed",
                metric_value=round(nodata_ratio, 4),
                threshold="nodata_ratio < 1.0 (warn > 0.70)",
                details={
                    "filename": path.name,
                    "valid_pixels": valid_pixels,
                    "total_pixels": total_pixels,
                    "valid_pixel_ratio": round(1.0 - nodata_ratio, 4),
                },
            )
        )

        compressed = raw_data[valid_mask].astype(np.float64, copy=False)
        p2, p98 = np.percentile(compressed, [2, 98])
        nodata_clean: float | None = None
        if src.nodata is not None:
            nd_val = float(src.nodata)
            if np.isfinite(nd_val):
                nodata_clean = nd_val
        raster_metadata: dict[str, Any] = {
            "width": src.width,
            "height": src.height,
            "count": src.count,
            "dtype": str(src.dtypes[0]),
            "nodata": nodata_clean,
            "res": [round(float(src.res[0]), 4), round(float(src.res[1]), 4)],
            "overviews": list(src.overviews(1)),
            "valid_pixel_ratio": round(1.0 - nodata_ratio, 4),
            "stats": {
                "min": round(float(np.min(compressed)), 4),
                "max": round(float(np.max(compressed)), 4),
                "mean": round(float(np.mean(compressed)), 4),
                "p2": round(float(p2), 4),
                "p98": round(float(p98), 4),
            },
        }
        return bbox_wgs84, raster_metadata, checks


def verify_import_manifest(
    manifest_path: Path,
    *,
    expected_region_code: str | None = None,
    expected_extent_bbox: tuple[float, float, float, float] | None = None,
    require_all_artifacts: bool = False,
) -> VerifiedManifest:
    """Validate an import manifest JSON and verify artifact checksums and raster COGs.

    Works for both script download manifests (PD-01/09/10) and Colab GEE manifests (N0-N6).
    Enforces ADR-035: `prototype_source=true` CANNOT be combined with `visibility='public'`.
    """
    if not manifest_path.is_file():
        raise ImportValidationError(
            "manifest-not-found",
            f"File manifest tidak ditemukan: {manifest_path}",
        )

    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImportValidationError(
            "manifest-invalid-json",
            f"Manifest bukan JSON yang valid: {exc}",
        ) from exc

    if not isinstance(raw, dict):
        raise ImportValidationError("manifest-invalid", "Root manifest harus berupa objek JSON.")

    required_keys = ("schema_version", "dataset_id", "dataset_slug", "region_code", "artifacts")
    missing = [k for k in required_keys if not raw.get(k)]
    if missing:
        raise ImportValidationError(
            "manifest-missing-fields",
            f"Field wajib tidak ada di manifest: {missing}",
            details={"missing_fields": missing},
        )

    region_code = str(raw["region_code"]).strip().lower()
    if expected_region_code and region_code != expected_region_code.lower():
        raise ImportValidationError(
            "region-mismatch",
            f"Manifest untuk wilayah '{region_code}', bukan wilayah aktif "
            f"'{expected_region_code}'.",
        )

    prototype_source = bool(raw.get("prototype_source", False))
    visibility = str(raw.get("visibility", "internal")).strip().lower()
    if visibility not in {"internal", "public"}:
        raise ImportValidationError(
            "invalid-visibility",
            f"Nilai visibility tidak valid: {visibility!r}.",
        )
    if prototype_source and visibility == "public":
        raise ImportValidationError(
            "prototype-public-forbidden",
            "Data berlabel prototype_source=true dilarang memiliki visibility='public' (ADR-035).",
        )

    data_origin = str(raw.get("data_origin", "processed")).strip().lower()
    valid_origins = {
        "observed",
        "reported",
        "satellite_estimate",
        "processed",
        "modeled",
        "demo",
    }
    if data_origin not in valid_origins:
        raise ImportValidationError(
            "invalid-data-origin",
            f"Nilai data_origin tidak valid: {data_origin!r}.",
        )

    raw_artifacts = raw.get("artifacts")
    if not isinstance(raw_artifacts, list) or len(raw_artifacts) == 0:
        raise ImportValidationError("manifest-no-artifacts", "Manifest tidak mencantumkan artifak.")

    base_dir = manifest_path.parent
    verified_artifacts: list[VerifiedArtifact] = []
    skipped_optional: list[str] = []
    checks: list[QualityCheckRecord] = [
        QualityCheckRecord(
            check_type="manifest",
            result="passed",
            details={
                "schema_version": str(raw["schema_version"]),
                "dataset_slug": str(raw["dataset_slug"]),
                "prototype_source": prototype_source,
                "visibility": visibility,
            },
        )
    ]

    for entry in raw_artifacts:
        if not isinstance(entry, dict) or not entry.get("filename"):
            raise ImportValidationError(
                "manifest-bad-artifact",
                "Entri artifak pada manifest tidak memiliki filename.",
            )
        filename = str(entry["filename"])
        expected_sha = entry.get("sha256")
        artifact_path = (base_dir / filename).resolve()
        if not artifact_path.is_relative_to(base_dir.resolve()):
            raise ImportValidationError(
                "artifact-path-traversal",
                f"Path artifak keluar dari direktori manifest: {filename!r}",
            )

        if not artifact_path.is_file():
            if not require_all_artifacts and expected_sha is None:
                skipped_optional.append(filename)
                continue
            raise ImportValidationError(
                "artifact-missing",
                f"File artifak tidak ditemukan di disk: {artifact_path}",
            )

        actual_sha = compute_sha256(artifact_path)
        if expected_sha and actual_sha.lower() != str(expected_sha).lower():
            raise ImportValidationError(
                "checksum-mismatch",
                f"Checksum SHA-256 tidak cocok untuk '{filename}' "
                f"(manifest={expected_sha}, disk={actual_sha}).",
            )
        actual_size = artifact_path.stat().st_size
        asset_type = str(entry.get("asset_type", "")).strip().lower()
        crs_epsg = int(entry["crs_epsg"]) if entry.get("crs_epsg") is not None else None
        resolution_m = (
            float(entry["resolution_m"]) if entry.get("resolution_m") is not None else None
        )
        band_names = [str(b) for b in (entry.get("band_names") or [])]
        nodata = float(entry["nodata"]) if entry.get("nodata") is not None else None
        notes = str(entry.get("notes") or "")

        bbox_wgs84: tuple[float, float, float, float] | None = None
        raster_metadata: dict[str, Any] | None = None
        artifact_checks: list[QualityCheckRecord] = []

        if asset_type == "cog":
            bbox_wgs84, raster_metadata, artifact_checks = _inspect_cog_artifact(
                artifact_path,
                expected_crs_epsg=crs_epsg,
                expected_extent_bbox=expected_extent_bbox,
            )

        verified_artifacts.append(
            VerifiedArtifact(
                filename=filename,
                path=artifact_path,
                asset_type=asset_type,
                crs_epsg=crs_epsg,
                sha256=actual_sha,
                size_bytes=actual_size,
                resolution_m=resolution_m,
                band_names=band_names,
                nodata=nodata,
                notes=notes,
                bbox_wgs84=bbox_wgs84,
                raster_metadata=raster_metadata,
                checks=tuple(artifact_checks),
            )
        )

    if not verified_artifacts:
        raise ImportValidationError(
            "no-verified-artifacts",
            "Tidak ada artifak yang tersedia di disk untuk diimpor.",
        )

    if skipped_optional:
        checks.append(
            QualityCheckRecord(
                check_type="attribute_consistency",
                result="warning",
                details={
                    "skipped_optional_artifacts": skipped_optional,
                    "note": "Artifak opsional tanpa checksum belum diunduh dari Google Drive.",
                },
            )
        )

    return VerifiedManifest(
        manifest_path=manifest_path.resolve(),
        raw=raw,
        dataset_id=str(raw["dataset_id"]),
        dataset_slug=str(raw["dataset_slug"]),
        region_code=region_code,
        data_origin=data_origin,
        visibility=visibility,
        prototype_source=prototype_source,
        limitations=str(raw.get("limitations") or "Sumber prototype; belum divalidasi lapangan."),
        artifacts=verified_artifacts,
        skipped_optional_artifacts=skipped_optional,
        checks=checks,
    )
