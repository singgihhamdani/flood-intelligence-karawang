"""Shared GEE pipeline builders for N1 (HydroBASINS), N2 (DEM/HAND), and N3 (CHIRPS)."""

from __future__ import annotations

from typing import Any

from app.geoprocessing.gee.collections import (
    CHIRPS_V2_DAILY,
    CHIRPS_V3_RNL,
    CHIRPS_V3_SAT,
    COPERNICUS_GLO30,
    HYDROBASINS_L7,
    HYDROBASINS_L8,
    MERIT_HYDRO,
)

# Reference coordinates for Citarum cascade reservoirs (Saguling, Cirata, Jatiluhur)
CITARUM_RESERVOIR_POINTS: tuple[tuple[str, float, float], ...] = (
    ("Saguling", 107.367, -6.912),
    ("Cirata", 107.367, -6.700),
    ("Jatiluhur", 107.389, -6.526),
)


def select_hydrobasins_for_region(
    ee_mod: Any,
    admin_geom: Any,
    *,
    level: int = 8,
    include_full_main_basins: bool = True,
) -> Any:
    """Select HydroBASINS sub-basins intersecting `admin_geom` plus full upstream MAIN_BAS.

    Using HydroBASINS `MAIN_BAS` captures the entire Citarum basin (Bandung highlands ->
    reservoir cascade -> Karawang outlet) as well as local basins crossing Karawang
    (e.g. Cilamaya) without omitting upstream headwaters (ADR-028).
    """
    spec = HYDROBASINS_L8 if level == 8 else HYDROBASINS_L7
    basins = ee_mod.FeatureCollection(spec.asset_id)

    intersecting = basins.filterBounds(admin_geom)
    if not include_full_main_basins:
        return intersecting

    main_bas_ids = intersecting.aggregate_array("MAIN_BAS").distinct()
    return basins.filter(ee_mod.Filter.inList("MAIN_BAS", main_bas_ids))


def build_terrain_and_hand_images(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    local_relief_radius_m: int = 500,
) -> dict[str, Any]:
    """Build Copernicus GLO-30 terrain derivatives and MERIT Hydro HAND clipped to `aoi_geom`."""
    dem_col = (
        ee_mod.ImageCollection(COPERNICUS_GLO30.asset_id)
        .filterBounds(aoi_geom)
        .select(COPERNICUS_GLO30.primary_band)
    )
    native_proj = dem_col.first().projection()

    # Preserve native 30 m projection after mosaic() so ee.Terrain.slope/hillshade and focal_mean
    # do not fall back to GEE's default 1-degree projection (which masks out outputs).
    dem_unclipped = dem_col.mosaic().setDefaultProjection(native_proj).toFloat()
    dem = dem_unclipped.clip(aoi_geom).rename("dem_m")
    slope = ee_mod.Terrain.slope(dem_unclipped).clip(aoi_geom).toFloat().rename("slope_deg")
    hillshade = ee_mod.Terrain.hillshade(dem_unclipped).clip(aoi_geom).toUint8().rename("hillshade")

    # Local relative elevation: negative values indicate local depressions (cekungan)
    focal_mean = dem_unclipped.focal_mean(
        radius=local_relief_radius_m,
        units="meters",
        kernelType="circle",
    )
    local_rel_elev = (
        dem_unclipped.subtract(focal_mean).clip(aoi_geom).toFloat().rename("local_rel_elev_m")
    )

    hand = (
        ee_mod.Image(MERIT_HYDRO.asset_id)
        .select(MERIT_HYDRO.primary_band)
        .clip(aoi_geom)
        .toFloat()
        .rename("hand_m")
    )

    return {
        "dem": dem,
        "slope": slope,
        "hillshade": hillshade,
        "local_rel_elev": local_rel_elev,
        "hand": hand,
    }


def select_chirps_daily_collection(
    ee_mod: Any,
    *,
    start_date: str,
    end_date: str,
    prefer_v3: str = "sat",
) -> tuple[Any, str]:
    """Select CHIRPS V3 daily (SAT or RNL) with automatic fallback to CHIRPS V2 daily."""
    candidates = (
        [CHIRPS_V3_SAT.asset_id, CHIRPS_V2_DAILY.asset_id]
        if prefer_v3 == "sat"
        else [CHIRPS_V3_RNL.asset_id, CHIRPS_V2_DAILY.asset_id]
    )
    for asset_id in candidates:
        try:
            col = (
                ee_mod.ImageCollection(asset_id)
                .filterDate(start_date, end_date)
                .select("precipitation")
            )
            count = int(col.size().getInfo())
            if count > 0:
                return col, asset_id
        except Exception:
            continue
    raise RuntimeError(
        f"No CHIRPS daily images found between {start_date} and {end_date} across {candidates}"
    )


def compute_chirps_daily_zonal_table(
    ee_mod: Any,
    *,
    chirps_collection: Any,
    zones_fc: Any,
    zone_id_prop: str,
    zone_name_prop: str,
    zone_kind: str,
    scale_m: int = 5566,
) -> Any:
    """Compute daily zonal rainfall statistics (mean, max, min, valid count) per zone."""
    reducer = (
        ee_mod.Reducer.mean()
        .combine(ee_mod.Reducer.max(), sharedInputs=True)
        .combine(ee_mod.Reducer.min(), sharedInputs=True)
        .combine(ee_mod.Reducer.count(), sharedInputs=True)
    )

    def _per_image(img: Any) -> Any:
        date_str = img.date().format("YYYY-MM-dd")
        reduced = img.reduceRegions(
            collection=zones_fc,
            reducer=reducer,
            scale=scale_m,
            tileScale=4,
        )

        def _format_feature(feat: Any) -> Any:
            return ee_mod.Feature(
                None,
                {
                    "date_utc": date_str,
                    "zone_kind": zone_kind,
                    "zone_id": feat.get(zone_id_prop),
                    "zone_name": feat.get(zone_name_prop),
                    "mean_mm": feat.get("mean"),
                    "max_mm": feat.get("max"),
                    "min_mm": feat.get("min"),
                    "valid_pixel_count": feat.get("count"),
                },
            )

        return reduced.map(_format_feature)

    return chirps_collection.map(_per_image).flatten()


def start_cog_export_to_drive(
    ee_mod: Any,
    *,
    image: Any,
    description: str,
    drive_folder: str,
    file_name_prefix: str,
    region: Any,
    scale_m: float,
    crs: str = "EPSG:32748",
    nodata: float = -9999.0,
) -> Any:
    """Start a Cloud Optimized GeoTIFF export task to Google Drive."""
    task = ee_mod.batch.Export.image.toDrive(
        image=image.unmask(nodata),
        description=description,
        folder=drive_folder,
        fileNamePrefix=file_name_prefix,
        region=region,
        scale=scale_m,
        crs=crs,
        maxPixels=1e10,
        fileFormat="GeoTIFF",
        formatOptions={"cloudOptimized": True, "noData": nodata},
    )
    task.start()
    return task


def start_table_export_to_drive(
    ee_mod: Any,
    *,
    collection: Any,
    description: str,
    drive_folder: str,
    file_name_prefix: str,
    file_format: str = "CSV",
    selectors: list[str] | None = None,
) -> Any:
    """Start a FeatureCollection export task (CSV or GeoJSON) to Google Drive."""
    kwargs: dict[str, Any] = {
        "collection": collection,
        "description": description,
        "folder": drive_folder,
        "fileNamePrefix": file_name_prefix,
        "fileFormat": file_format,
    }
    if selectors is not None:
        kwargs["selectors"] = selectors
    task = ee_mod.batch.Export.table.toDrive(**kwargs)
    task.start()
    return task
