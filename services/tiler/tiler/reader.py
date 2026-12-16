"""Custom rio-tiler Reader that masks non-finite (NaN/Inf) pixels cleanly."""

from __future__ import annotations

from typing import Any

import numpy as np
from rio_tiler.io.rasterio import Reader
from rio_tiler.models import ImageData


def mask_non_finite_image(image: ImageData) -> ImageData:
    """Mask NaN/Inf pixels in float rasters so clipped GEE COGs render transparently.

    Google Earth Engine float32 GeoTIFF exports frequently declare `nodata=-9999.0` in
    the header while writing IEEE `NaN` values outside the clip polygon. Without explicit
    non-finite masking, `rio-tiler` casts `NaN` to `0` (`RuntimeWarning`) and paints the
    outer area with the lowest colormap stop instead of alpha=0 transparency.
    """
    arr = image.array
    if arr.dtype.kind != "f":
        return image

    raw_data = np.asarray(arr.data)
    non_finite = ~np.isfinite(raw_data)
    if not bool(np.any(non_finite)):
        return image

    clean_data = np.where(non_finite, 0.0, raw_data).astype(raw_data.dtype, copy=False)
    existing_mask = np.ma.getmaskarray(arr)
    combined_mask = np.asarray(existing_mask | non_finite, dtype=np.bool_)
    image.array = np.ma.MaskedArray(clean_data, mask=combined_mask)
    return image


class FiniteMaskReader(Reader):
    """rio-tiler COG Reader that guarantees non-finite float pixels are transparent."""

    def tile(self, *args: Any, **kwargs: Any) -> ImageData:
        return mask_non_finite_image(super().tile(*args, **kwargs))

    def part(self, *args: Any, **kwargs: Any) -> ImageData:
        return mask_non_finite_image(super().part(*args, **kwargs))

    def preview(self, *args: Any, **kwargs: Any) -> ImageData:
        return mask_non_finite_image(super().preview(*args, **kwargs))
