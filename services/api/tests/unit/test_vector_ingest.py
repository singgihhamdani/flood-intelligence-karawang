"""Unit tests for vector/manifest QA validation gates (PROTOTYPE_PLAN P2 acceptance criteria)."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import LineString, Point, Polygon

from app.geoprocessing.raster.cog import write_cog
from app.geoprocessing.vector.ingest import (
    ImportValidationError,
    compute_sha256,
    prepare_vector_geodataframe,
    verify_import_manifest,
)

KARAWANG_BBOX = (107.0, -6.7, 107.7, -5.9)


def test_vector_rejects_missing_crs() -> None:
    gdf = gpd.GeoDataFrame(
        {"code": ["K1"], "name": ["Test"]},
        geometry=[Polygon([(107.2, -6.3), (107.3, -6.3), (107.3, -6.2), (107.2, -6.2)])],
    )
    assert gdf.crs is None
    with pytest.raises(ImportValidationError) as exc_info:
        prepare_vector_geodataframe(
            gdf,
            geometry_family="polygon",
            metric_epsg=32748,
            expected_extent_bbox=KARAWANG_BBOX,
        )
    assert exc_info.value.error_code == "missing-crs"


def test_vector_repairs_invalid_bowtie_geometry_and_records_qa_warning() -> None:
    bowtie = Polygon([(107.2, -6.3), (107.3, -6.2), (107.3, -6.3), (107.2, -6.2), (107.2, -6.3)])
    assert not bowtie.is_valid
    gdf = gpd.GeoDataFrame(
        {"code": ["K1"], "name": ["Bowtie"]},
        geometry=[bowtie],
        crs="EPSG:4326",
    )
    res = prepare_vector_geodataframe(
        gdf,
        geometry_family="polygon",
        metric_epsg=32748,
        expected_extent_bbox=KARAWANG_BBOX,
        simplify_tolerance_deg=0.0002,
    )
    assert len(res.gdf) == 1
    assert res.gdf.geometry.iloc[0].is_valid
    assert res.gdf["_computed_area_m2"].iloc[0] > 0
    geom_check = next(c for c in res.checks if c.check_type == "geometry_validity")
    assert geom_check.result == "warning"
    assert geom_check.details["invalid_geometries_found"] == 1
    assert geom_check.details["invalid_geometries_repaired"] == 1


def test_vector_rejects_features_outside_aoi() -> None:
    # Point in Medan (North Sumatra), far outside Karawang bbox.
    gdf = gpd.GeoDataFrame(
        {"source_feature_id": ["node/1"], "facility_type": ["school"]},
        geometry=[Point(98.67, 3.59)],
        crs="EPSG:4326",
    )
    with pytest.raises(ImportValidationError) as exc_info:
        prepare_vector_geodataframe(
            gdf,
            geometry_family="point",
            metric_epsg=32748,
            expected_extent_bbox=KARAWANG_BBOX,
        )
    assert exc_info.value.error_code == "outside-aoi"


def test_vector_deduplicates_and_reprojects_from_utm48s() -> None:
    # Two features in EPSG:32748 inside Karawang, with duplicate source_feature_id.
    gdf_wgs = gpd.GeoDataFrame(
        {"source_feature_id": ["node/10", "node/10"], "facility_type": ["hospital", "hospital"]},
        geometry=[Point(107.3, -6.3), Point(107.31, -6.31)],
        crs="EPSG:4326",
    ).to_crs(epsg=32748)

    res = prepare_vector_geodataframe(
        gdf_wgs,
        geometry_family="point",
        metric_epsg=32748,
        expected_extent_bbox=KARAWANG_BBOX,
        dedupe_column="source_feature_id",
    )
    assert len(res.gdf) == 1
    assert "32748" in res.source_crs
    dup_check = next(c for c in res.checks if c.check_type == "duplicates")
    assert dup_check.result == "warning"
    assert dup_check.details["duplicates_dropped"] == 1


def test_manifest_rejects_prototype_public_visibility_and_bad_checksum(tmp_path: Path) -> None:
    sample_file = tmp_path / "sample.geojson"
    sample_file.write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")
    manifest_file = tmp_path / "manifest.json"

    # Case 1: ADR-035 prototype_source=true with visibility=public must be rejected.
    manifest_file.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "dataset_id": "PD-01",
                "dataset_slug": "test-slug",
                "region_code": "karawang",
                "prototype_source": True,
                "visibility": "public",
                "data_origin": "reported",
                "artifacts": [
                    {
                        "filename": "sample.geojson",
                        "asset_type": "geojson",
                        "crs_epsg": 4326,
                        "sha256": compute_sha256(sample_file),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ImportValidationError) as exc_pub:
        verify_import_manifest(manifest_file)
    assert exc_pub.value.error_code == "prototype-public-forbidden"

    # Case 2: Checksum mismatch rejected.
    manifest_file.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "dataset_id": "PD-01",
                "dataset_slug": "test-slug",
                "region_code": "karawang",
                "prototype_source": True,
                "visibility": "internal",
                "data_origin": "reported",
                "artifacts": [
                    {
                        "filename": "sample.geojson",
                        "asset_type": "geojson",
                        "crs_epsg": 4326,
                        "sha256": "0" * 64,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ImportValidationError) as exc_sha:
        verify_import_manifest(manifest_file)
    assert exc_sha.value.error_code == "checksum-mismatch"


def test_manifest_validates_cog_and_rejects_non_cog(tmp_path: Path) -> None:
    transform = from_origin(750000.0, 9310000.0, 30.0, 30.0)
    data = np.full((64, 64), 12.5, dtype=np.float32)

    valid_cog = tmp_path / "dem_valid.tif"
    write_cog(data, transform=transform, crs="EPSG:32748", output_path=valid_cog, nodata=-9999.0)

    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "dataset_id": "PD-03",
                "dataset_slug": "test-dem",
                "region_code": "karawang",
                "prototype_source": False,
                "visibility": "internal",
                "data_origin": "processed",
                "artifacts": [
                    {
                        "filename": "dem_valid.tif",
                        "asset_type": "cog",
                        "crs_epsg": 32748,
                        "sha256": compute_sha256(valid_cog),
                        "resolution_m": 30.0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    verified = verify_import_manifest(manifest_file, expected_extent_bbox=KARAWANG_BBOX)
    assert len(verified.artifacts) == 1
    assert verified.artifacts[0].raster_metadata is not None
    assert verified.artifacts[0].raster_metadata["stats"]["mean"] == pytest.approx(12.5)

    # Non-COG striped GeoTIFF larger than one 512x512 block must fail COG validation.
    plain_tif = tmp_path / "plain.tif"
    large_data = np.full((600, 600), 12.5, dtype=np.float32)
    with rasterio.open(
        plain_tif,
        "w",
        driver="GTiff",
        height=600,
        width=600,
        count=1,
        dtype="float32",
        crs="EPSG:32748",
        transform=transform,
        nodata=-9999.0,
        tiled=False,
    ) as dst:
        dst.write(large_data, 1)

    manifest_file.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "dataset_id": "PD-03",
                "dataset_slug": "test-dem",
                "region_code": "karawang",
                "prototype_source": False,
                "visibility": "internal",
                "data_origin": "processed",
                "artifacts": [
                    {
                        "filename": "plain.tif",
                        "asset_type": "cog",
                        "crs_epsg": 32748,
                        "sha256": compute_sha256(plain_tif),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ImportValidationError) as exc_cog:
        verify_import_manifest(manifest_file, expected_extent_bbox=KARAWANG_BBOX)
    assert exc_cog.value.error_code == "invalid-cog"


def test_vector_strips_z_dimensions_to_2d() -> None:
    poly_z = Polygon(
        [(107.2, -6.3, 12.0), (107.3, -6.3, 12.0), (107.3, -6.2, 12.0), (107.2, -6.2, 12.0)]
    )
    line_z = LineString([(107.2, -6.3, 5.0), (107.25, -6.25, 4.0)])
    pt_z = Point(107.25, -6.25, 10.0)

    res_poly = prepare_vector_geodataframe(
        gpd.GeoDataFrame({"code": ["P1"]}, geometry=[poly_z], crs="EPSG:4326"),
        geometry_family="polygon",
        metric_epsg=32748,
        expected_extent_bbox=KARAWANG_BBOX,
    )
    assert not res_poly.gdf.geometry.iloc[0].has_z
    assert res_poly.stats["geometries_stripped_to_2d"] == 1

    res_line = prepare_vector_geodataframe(
        gpd.GeoDataFrame({"source_feature_id": ["L1"]}, geometry=[line_z], crs="EPSG:4326"),
        geometry_family="line",
        metric_epsg=32748,
        expected_extent_bbox=KARAWANG_BBOX,
    )
    assert not res_line.gdf.geometry.iloc[0].has_z
    assert res_line.stats["geometries_stripped_to_2d"] == 1

    res_pt = prepare_vector_geodataframe(
        gpd.GeoDataFrame({"facility_type": ["evacuation_site"]}, geometry=[pt_z], crs="EPSG:4326"),
        geometry_family="point",
        metric_epsg=32748,
        expected_extent_bbox=KARAWANG_BBOX,
    )
    assert not res_pt.gdf.geometry.iloc[0].has_z
    assert res_pt.stats["geometries_stripped_to_2d"] == 1
