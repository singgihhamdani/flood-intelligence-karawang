"""Unit & endpoint tests for TiTiler Terrarium Terrain-RGB 3D tile encoding (ADR-030)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from tiler.config import TilerSettings
from tiler.main import create_app
from tiler.resolver import AssetAllowlistResolver, AssetNotAllowedError
from tiler.terrain import decode_terrarium_rgb, encode_terrarium_rgb


def test_terrarium_rgb_round_trip_precision_and_nodata_fill() -> None:
    elev = np.array(
        [
            [-12.5, 0.0, 4.25],
            [125.75, 1842.33, np.nan],
        ],
        dtype=np.float64,
    )
    mask = np.array([[True, True, True], [True, True, False]], dtype=np.bool_)

    rgb = encode_terrarium_rgb(elev, valid_mask=mask)
    assert rgb.shape == (3, 2, 3)
    assert rgb.dtype == np.uint8

    # Sea level 0.0 m must encode to exact R=128, G=0, B=0
    assert tuple(int(c) for c in rgb[:, 0, 1]) == (128, 0, 0)
    # Masked NaN must also fill cleanly to sea level 0.0 m
    assert tuple(int(c) for c in rgb[:, 1, 2]) == (128, 0, 0)

    decoded = decode_terrarium_rgb(rgb)
    expected = np.array([[-12.5, 0.0, 4.25], [125.75, 1842.33, 0.0]], dtype=np.float64)
    # Terrarium 24-bit resolution is 1/256 m (~0.0039 m)
    assert np.allclose(decoded, expected, atol=0.005)


def test_terrain_endpoint_serves_png_for_allowed_dem_and_rejects_unregistered(
    tmp_path: Path,
) -> None:
    # Create a tiny EPSG:3857 / EPSG:4326 synthetic DEM GeoTIFF over Karawang (~107.35, -6.30)
    dem_path = tmp_path / "dem_karawang.tif"
    transform = from_origin(107.1, -6.0, 0.01, 0.01)
    data = np.full((60, 60), 25.5, dtype=np.float32)
    with rasterio.open(
        dem_path,
        "w",
        driver="GTiff",
        height=60,
        width=60,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(data, 1)

    allowed_id = uuid4()
    unknown_id = uuid4()

    resolver = MagicMock(spec=AssetAllowlistResolver)

    def _resolve(asset_id: UUID) -> str:
        if asset_id == allowed_id:
            return str(dem_path)
        raise AssetNotAllowedError(f"Asset {asset_id} not allowed.")

    resolver.resolve_asset_path.side_effect = _resolve
    settings = TilerSettings(
        app_env="local",
        tiler_database_url="postgresql+psycopg://fip_tiler:pass@db:5432/fip",
        storage_local_root=tmp_path,
    )
    app = create_app(settings=settings, resolver=resolver)

    with TestClient(app) as client:
        # Tile covering Karawang at z=10 (x=817, y=529)
        resp = client.get(f"/tiles/assets/{allowed_id}/terrain/10/817/529.png")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "image/png"
        assert resp.content[:4] == b"\x89PNG"

        # Tile outside Karawang bounds returns flat 0 m PNG (no 404 holes in MapLibre 3D)
        resp_oob = client.get(f"/tiles/assets/{allowed_id}/terrain/10/0/0.png")
        assert resp_oob.status_code == 200
        assert resp_oob.content[:4] == b"\x89PNG"

        # Invalid zoom returns 400
        resp_bad = client.get(f"/tiles/assets/{allowed_id}/terrain/25/0/0.png")
        assert resp_bad.status_code == 400

        # Unregistered asset UUID returns 404 (allowlist enforcement, ADR-007)
        resp_404 = client.get(f"/tiles/assets/{unknown_id}/terrain/10/817/529.png")
        assert resp_404.status_code == 404


def test_terrarium_rejects_non_2d_input() -> None:
    with pytest.raises(ValueError, match="2D elevation array"):
        encode_terrarium_rgb(np.zeros((1, 4, 4), dtype=np.float64))


def test_finite_mask_reader_and_204_outside_bounds(tmp_path: Path) -> None:
    """Float COGs with nodata=-9999 but NaN clipped pixels must mask NaNs transparently."""
    dem_path = tmp_path / "dem_nan_edge.tif"
    transform = from_origin(107.1, -6.0, 0.01, 0.01)
    data = np.full((60, 60), np.nan, dtype=np.float32)
    data[10:50, 10:50] = 45.0
    with rasterio.open(
        dem_path,
        "w",
        driver="GTiff",
        height=60,
        width=60,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=-9999.0,
    ) as dst:
        dst.write(data, 1)

    allowed_id = uuid4()
    resolver = MagicMock(spec=AssetAllowlistResolver)
    resolver.resolve_asset_path.return_value = str(dem_path)
    settings = TilerSettings(
        app_env="local",
        tiler_database_url="postgresql+psycopg://fip_tiler:pass@db:5432/fip",
        storage_local_root=tmp_path,
    )
    app = create_app(settings=settings, resolver=resolver)

    with TestClient(app) as client:
        # In-bounds tile containing NaN margin renders cleanly as PNG without RuntimeWarning
        resp_in = client.get(
            f"/tiles/assets/{allowed_id}/tiles/WebMercatorQuad/10/817/529.png"
            "?rescale=0,120&colormap_name=terrain"
        )
        assert resp_in.status_code == 200
        assert resp_in.headers["content-type"] == "image/png"

        # Out-of-bounds raster tile returns 204 No Content (clean empty tile for MapLibre)
        resp_oob = client.get(
            f"/tiles/assets/{allowed_id}/tiles/WebMercatorQuad/10/0/0.png"
            "?rescale=0,120&colormap_name=terrain"
        )
        assert resp_oob.status_code == 204
