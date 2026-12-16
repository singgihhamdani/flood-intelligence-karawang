"""Unit tests for GEE export manifest contract and metric AOI buffering (ADR-028, ADR-033)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import geopandas as gpd
import pytest
from pydantic import ValidationError
from shapely.geometry import box

from app.geoprocessing.gee.aoi import build_detection_aoi_gdf
from app.geoprocessing.gee.manifest import (
    ExportManifest,
    ManifestArtifact,
    ManifestSourceCollection,
    finalize_manifest_checksums,
    validate_manifest_folder,
    write_manifest,
)


def _sample_manifest(
    *,
    prototype_source: bool = True,
    visibility: Literal["internal", "public"] = "internal",
    filename: str = "dem_glo30.tif",
    sha256: str | None = None,
) -> ExportManifest:
    return ExportManifest(
        dataset_id="PD-03",
        dataset_slug="karawang-dem-glo30",
        region_code="karawang",
        aoi_scope="hydro",
        prototype_source=prototype_source,
        visibility=visibility,
        data_origin="processed",
        methodology_code="terrain_basic",
        methodology_version="v0-prototype",
        validation_status="unvalidated",
        notebook_id="N2",
        notebook_path="notebooks/02_dem_terrain.ipynb",
        git_commit="c8f0cbc",
        crs_epsg=32748,
        executed_at="2026-12-16T08:00:00Z",
        executed_by="owner",
        source_collections=[
            ManifestSourceCollection(
                collection_id="COPERNICUS/DEM/GLO30",
                name="Copernicus DEM GLO-30",
                license="Copernicus DEM License",
                resolution_m=30.0,
            )
        ],
        parameters={"scale_m": 30, "crs": "EPSG:32748"},
        artifacts=[
            ManifestArtifact(
                filename=filename,
                asset_type="cog",
                crs_epsg=32748,
                sha256=sha256,
                nodata=-9999.0,
                resolution_m=30.0,
            )
        ],
        limitations="DEM 30 m terbatas pada dataran banjir Karawang yang sangat datar.",
    )


def test_manifest_blocks_public_visibility_for_prototype_source() -> None:
    with pytest.raises(ValidationError, match="visibility='public'"):
        _sample_manifest(prototype_source=True, visibility="public")


def test_manifest_finalize_and_validate_checksums(tmp_path: Path) -> None:
    artifact_file = tmp_path / "dem_glo30.tif"
    artifact_file.write_bytes(b"synthetic-cog-payload")

    manifest = _sample_manifest(sha256=None)
    write_manifest(manifest, tmp_path / "manifest.json")

    with pytest.raises(ValueError, match="missing sha256"):
        validate_manifest_folder(tmp_path, require_checksums=True)

    finalized = finalize_manifest_checksums(tmp_path)
    assert finalized.artifacts[0].sha256 is not None
    assert finalized.artifacts[0].size_bytes == len(b"synthetic-cog-payload")

    validated = validate_manifest_folder(tmp_path, require_checksums=True)
    assert validated.dataset_slug == "karawang-dem-glo30"

    # Tampering with the file must fail checksum verification
    artifact_file.write_bytes(b"tampered-payload")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        validate_manifest_folder(tmp_path, require_checksums=True)


def test_build_detection_aoi_buffers_in_metric_crs() -> None:
    # 10 km x 10 km box around central Karawang (~107.35E, -6.30S)
    admin_gdf = gpd.GeoDataFrame(
        {"name": ["Karawang"]},
        geometry=[box(107.30, -6.35, 107.40, -6.25)],
        crs="EPSG:4326",
    )
    detection_gdf = build_detection_aoi_gdf(admin_gdf, metric_epsg=32748, buffer_km=3.0)

    assert detection_gdf.crs is not None
    assert detection_gdf.crs.to_epsg() == 4326
    assert detection_gdf["aoi_scope"].iloc[0] == "detection"
    assert detection_gdf["metric_epsg"].iloc[0] == 32748

    admin_area_km2 = float(admin_gdf.to_crs(epsg=32748).geometry.area.iloc[0] / 1_000_000.0)
    det_area_km2 = float(detection_gdf["area_km2"].iloc[0])
    # Buffering an ~11 km x 11 km square by 3 km should markedly increase area (~280 vs ~122 km2)
    assert det_area_km2 > admin_area_km2 * 1.8


def test_build_detection_aoi_rejects_missing_crs() -> None:
    admin_gdf = gpd.GeoDataFrame({"name": ["NoCRS"]}, geometry=[box(107.3, -6.35, 107.4, -6.25)])
    with pytest.raises(ValueError, match="CRS"):
        build_detection_aoi_gdf(admin_gdf)
