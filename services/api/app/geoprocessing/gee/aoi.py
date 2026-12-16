"""AOI construction and GeoJSON <-> Earth Engine conversion helpers (ADR-028)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry import MultiPolygon, Polygon


def _ensure_multipolygon(geom: Any) -> Any:
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    return geom


def build_detection_aoi_gdf(
    admin_gdf: gpd.GeoDataFrame,
    *,
    metric_epsg: int = 32748,
    buffer_km: float = 3.0,
) -> gpd.GeoDataFrame:
    """Build the detection AOI (admin boundary + metric buffer) in WGS 84 (ADR-028)."""
    if admin_gdf.crs is None:
        raise ValueError("Input admin_gdf must define a CRS (ADR-006).")
    if buffer_km < 0:
        raise ValueError("buffer_km must be non-negative.")

    metric = admin_gdf.to_crs(epsg=metric_epsg)
    dissolved = metric.dissolve().reset_index(drop=True)
    buffered_geom = dissolved.geometry.buffer(buffer_km * 1000.0)
    area_km2 = float(buffered_geom.area.iloc[0] / 1_000_000.0)

    out_wgs84 = gpd.GeoDataFrame(
        {
            "aoi_scope": ["detection"],
            "buffer_km": [buffer_km],
            "metric_epsg": [metric_epsg],
            "area_km2": [round(area_km2, 2)],
        },
        geometry=buffered_geom,
        crs=f"EPSG:{metric_epsg}",
    ).to_crs(epsg=4326)
    out_wgs84["geometry"] = out_wgs84.geometry.apply(_ensure_multipolygon)
    return out_wgs84


def geojson_to_ee_geometry(ee_mod: Any, geojson_path: Path) -> Any:
    """Load a GeoJSON FeatureCollection/Feature/Geometry file into an `ee.Geometry`."""
    payload = json.loads(geojson_path.read_text(encoding="utf-8"))
    geo_type = payload.get("type")
    if geo_type == "FeatureCollection":
        geoms = [ee_mod.Geometry(feat["geometry"]) for feat in payload.get("features", [])]
        if not geoms:
            raise ValueError(f"GeoJSON FeatureCollection is empty: {geojson_path}")
        if len(geoms) == 1:
            return geoms[0]
        return ee_mod.FeatureCollection([ee_mod.Feature(g) for g in geoms]).geometry()
    if geo_type == "Feature":
        return ee_mod.Geometry(payload["geometry"])
    return ee_mod.Geometry(payload)


def geojson_to_ee_feature_collection(
    ee_mod: Any,
    geojson_path: Path,
    *,
    keep_properties: tuple[str, ...] | None = None,
) -> Any:
    """Convert a local GeoJSON FeatureCollection into an `ee.FeatureCollection`."""
    payload = json.loads(geojson_path.read_text(encoding="utf-8"))
    if payload.get("type") != "FeatureCollection":
        raise ValueError(f"Expected FeatureCollection in {geojson_path}, got {payload.get('type')}")

    features = []
    for raw in payload.get("features", []):
        props = dict(raw.get("properties") or {})
        if keep_properties is not None:
            props = {k: props.get(k) for k in keep_properties}
        features.append(ee_mod.Feature(ee_mod.Geometry(raw["geometry"]), props))

    if not features:
        raise ValueError(f"GeoJSON FeatureCollection is empty: {geojson_path}")
    return ee_mod.FeatureCollection(features)
