"""Shared GEE exposure input builders: Google Open Buildings v3 & WorldPop 100 m (N6)."""

from __future__ import annotations

from typing import Any

from app.geoprocessing.gee.collections import OPEN_BUILDINGS_V3, WORLDPOP_GP_100M


def build_open_buildings_for_aoi(
    ee_mod: Any,
    target_geom: Any,
    *,
    min_confidence: float = 0.65,
    buffer_m: float = 200.0,
) -> Any:
    """Filter Google Open Buildings v3 polygons intersecting `target_geom` (+ optional buffer).

    For laptop-scale prototype imports (PROTOTYPE_PLAN §4 PD-11), `target_geom` should be the
    dissolved hotspot candidates (+ 200 m buffer) so building footprint exports stay compact
    and relevant to inundation exposure analysis.
    """
    search_geom = target_geom.buffer(buffer_m, 10) if buffer_m > 0 else target_geom
    buildings = (
        ee_mod.FeatureCollection(OPEN_BUILDINGS_V3.asset_id)
        .filterBounds(search_geom)
        .filter(ee_mod.Filter.gte("confidence", min_confidence))
    )

    def _keep_core_props(feat: Any) -> Any:
        return ee_mod.Feature(
            feat.geometry(),
            {
                "full_plus_code": feat.get("full_plus_code"),
                "confidence": feat.get("confidence"),
                "area_in_meters": feat.get("area_in_meters"),
            },
        )

    return buildings.map(_keep_core_props)


def select_latest_worldpop_indonesia(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    country_code: str = "IDN",
) -> tuple[Any, int]:
    """Select the most recent WorldPop 100 m population raster for Indonesia clipped to AOI."""
    col = (
        ee_mod.ImageCollection(WORLDPOP_GP_100M.asset_id)
        .filter(ee_mod.Filter.eq("country", country_code))
        .sort("year", False)
    )
    latest = col.first()
    year = int(latest.get("year").getInfo())
    pop_img = latest.select("population").clip(aoi_geom).toFloat().rename("population")
    return pop_img, year
