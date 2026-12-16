"""Terrarium Terrain-RGB tile encoder for MapLibre GL 3D terrain (ADR-030)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from numpy.typing import NDArray
from rio_tiler.errors import TileOutsideBounds
from rio_tiler.io.rasterio import Reader
from rio_tiler.utils import render

_TERRARIUM_OFFSET = 32768.0
_MIN_ELEV_M = -32768.0
_MAX_ELEV_M = 32767.996


def encode_terrarium_rgb(
    elevation_m: NDArray[np.float64],
    valid_mask: NDArray[np.bool_] | None = None,
) -> NDArray[np.uint8]:
    """Encode a 2D elevation array (meters) into a (3, H, W) uint8 Terrarium RGB array.

    Formula (Mapzen / AWS Terrarium standard, MapLibre `encoding: "terrarium"`):
        v = elevation_m + 32768.0
        R = floor(v / 256)
        G = floor(v) mod 256
        B = floor((v - floor(v)) * 256)

    Masked or non-finite pixels are filled with 0.0 m (sea level) so DEM edges transition
    smoothly into the surrounding flat plane without vertical cliff artifacts.
    """
    if elevation_m.ndim != 2:
        raise ValueError(f"Expected 2D elevation array, got shape {elevation_m.shape}")

    is_valid = np.isfinite(elevation_m)
    if valid_mask is not None:
        is_valid = is_valid & valid_mask

    clean_elev = np.where(is_valid, elevation_m, 0.0)
    clamped = np.clip(clean_elev, _MIN_ELEV_M, _MAX_ELEV_M)
    shifted = clamped + _TERRARIUM_OFFSET

    red = np.floor(shifted / 256.0)
    rem = shifted - (red * 256.0)
    green = np.floor(rem)
    blue = np.floor((rem - green) * 256.0)

    rgb = np.stack(
        [
            np.clip(red, 0.0, 255.0).astype(np.uint8),
            np.clip(green, 0.0, 255.0).astype(np.uint8),
            np.clip(blue, 0.0, 255.0).astype(np.uint8),
        ],
        axis=0,
    )
    return rgb


def decode_terrarium_rgb(rgb: NDArray[np.uint8]) -> NDArray[np.float64]:
    """Decode a (3, H, W) uint8 Terrarium RGB array back into elevation meters."""
    if rgb.ndim != 3 or rgb.shape[0] != 3:
        raise ValueError(f"Expected (3, H, W) Terrarium RGB array, got shape {rgb.shape}")
    r = rgb[0].astype(np.float64)
    g = rgb[1].astype(np.float64)
    b = rgb[2].astype(np.float64)
    result: NDArray[np.float64] = (r * 256.0 + g + b / 256.0) - _TERRARIUM_OFFSET
    return result


@lru_cache(maxsize=4)
def _flat_sea_level_png(tilesize: int = 256) -> bytes:
    """Cached flat 0.0 m Terrarium PNG (rgb(128, 0, 0)) returned for out-of-bounds tiles."""
    zeros = np.zeros((tilesize, tilesize), dtype=np.float64)
    rgb = encode_terrarium_rgb(zeros)
    return bytes(render(rgb, img_format="PNG"))


def render_terrarium_tile_png(
    cog_path: str,
    *,
    z: int,
    x: int,
    y: int,
    tilesize: int = 256,
) -> bytes:
    """Read a DEM COG tile and return a lossless Terrarium Terrain-RGB PNG."""
    try:
        with Reader(cog_path) as src:
            tile = src.tile(x, y, z, tilesize=tilesize, resampling_method="bilinear")
    except TileOutsideBounds:
        return _flat_sea_level_png(tilesize)

    elev = np.asarray(tile.data[0], dtype=np.float64)
    valid_mask = np.asarray(tile.mask > 0, dtype=np.bool_)
    rgb = encode_terrarium_rgb(elev, valid_mask=valid_mask)
    return bytes(render(rgb, img_format="PNG"))
