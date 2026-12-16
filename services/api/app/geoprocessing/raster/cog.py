"""Cloud Optimized GeoTIFF (COG) writer and validator (ADR-024, ARCHITECTURE §7.2)."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.crs import CRS
from rasterio.transform import Affine
from rio_cogeo.cogeo import cog_translate, cog_validate
from rio_cogeo.profiles import cog_profiles


@dataclass(frozen=True)
class CogValidationResult:
    """Validation summary produced by `rio-cogeo` and rasterio metadata checks."""

    is_valid: bool
    crs_epsg: int | None
    width: int
    height: int
    dtype: str
    nodata: float | None
    errors: list[str]
    warnings: list[str]


OverviewResampling = Literal[
    "nearest",
    "bilinear",
    "cubic",
    "cubic_spline",
    "lanczos",
    "average",
    "mode",
    "gauss",
    "rms",
]


def write_cog(
    array: NDArray[Any],
    *,
    output_path: Path,
    transform: Affine,
    crs: CRS | int | str,
    nodata: float | int,
    band_description: str | None = None,
    blocksize: int = 512,
    overview_resampling: OverviewResampling = "average",
) -> CogValidationResult:
    """Write a 2D numpy array as a validated DEFLATE-compressed COG (512x512 blocks)."""
    if array.ndim != 2:
        raise ValueError(f"Expected 2D raster array, got shape {array.shape}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_crs = crs if isinstance(crs, CRS) else CRS.from_user_input(crs)
    height, width = array.shape
    dtype_str = str(array.dtype)

    # Predictor=3 for floating point, predictor=2 for integer types
    predictor = 3 if np.issubdtype(array.dtype, np.floating) else 2

    with tempfile.TemporaryDirectory(prefix="fip_cog_") as tmp_dir:
        tmp_tif = Path(tmp_dir) / "raw.tif"
        with rasterio.open(
            tmp_tif,
            "w",
            driver="GTiff",
            height=height,
            width=width,
            count=1,
            dtype=dtype_str,
            crs=resolved_crs,
            transform=transform,
            nodata=nodata,
            compress="deflate",
            predictor=predictor,
        ) as dst:
            dst.write(array, 1)
            if band_description:
                dst.set_band_description(1, band_description)

        profile = dict(cog_profiles.get("deflate"))  # type: ignore[no-untyped-call]
        profile.update(
            {
                "blockxsize": blocksize,
                "blockysize": blocksize,
                "predictor": predictor,
            }
        )
        cog_translate(
            str(tmp_tif),
            str(output_path),
            profile,
            overview_resampling=overview_resampling,
            quiet=True,
        )

    return validate_cog(output_path)


def validate_cog(path: Path) -> CogValidationResult:
    """Validate an existing GeoTIFF against Cloud Optimized GeoTIFF specifications."""
    is_valid, errors, warnings = cog_validate(str(path), quiet=True)
    with rasterio.open(path) as ds:
        epsg = ds.crs.to_epsg() if ds.crs else None
        return CogValidationResult(
            is_valid=bool(is_valid),
            crs_epsg=epsg,
            width=int(ds.width),
            height=int(ds.height),
            dtype=str(ds.dtypes[0]),
            nodata=float(ds.nodata) if ds.nodata is not None else None,
            errors=list(errors),
            warnings=list(warnings),
        )
