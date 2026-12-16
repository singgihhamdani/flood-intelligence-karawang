"""Shared GEE Sentinel-1 archive, confounder masks, and hotspot vectorization (N4 & N5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.geoprocessing.gee.collections import (
    COPERNICUS_GLO30,
    JRC_GSW,
    MERIT_HYDRO,
    SENTINEL1_GRD,
    WORLDCOVER_V200,
)

# Canonical discrete codes stored in `land_context_20m_32748.tif` (uint8)
LAND_CONTEXT_SETTLEMENT = 1
LAND_CONTEXT_CROPLAND = 2
LAND_CONTEXT_AQUACULTURE_WATER = 3
LAND_CONTEXT_OTHER = 4


@dataclass(frozen=True)
class Sentinel1ArchiveConfig:
    """Explicit v0-prototype parameters for Sentinel-1 seasonal anomaly detection (ADR-025)."""

    baseline_start: str = "2017-01-01"
    baseline_end: str = "2023-12-17"
    analysis_start: str = "2023-12-17"
    analysis_end: str = "2026-12-16"
    speckle_radius_m: float = 30.0
    anomaly_drop_db: float = 2.5
    absolute_water_max_db: float = -15.0
    min_baseline_obs_per_season: int = 3
    jrc_permanent_occurrence_pct: int = 75
    jrc_aquaculture_seasonality_months: int = 6
    steep_slope_deg: float = 15.0
    export_scale_m: float = 20.0

    def to_manifest_params(self) -> dict[str, Any]:
        return {
            "baseline_start": self.baseline_start,
            "baseline_end": self.baseline_end,
            "analysis_start": self.analysis_start,
            "analysis_end": self.analysis_end,
            "speckle_radius_m": self.speckle_radius_m,
            "anomaly_drop_db": self.anomaly_drop_db,
            "absolute_water_max_db": self.absolute_water_max_db,
            "min_baseline_obs_per_season": self.min_baseline_obs_per_season,
            "jrc_permanent_occurrence_pct": self.jrc_permanent_occurrence_pct,
            "jrc_aquaculture_seasonality_months": self.jrc_aquaculture_seasonality_months,
            "steep_slope_deg": self.steep_slope_deg,
            "export_scale_m": self.export_scale_m,
        }


def build_landcover_and_water_masks(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    jrc_permanent_occurrence_pct: int = 75,
    jrc_aquaculture_seasonality_months: int = 6,
    steep_slope_deg: float = 15.0,
) -> dict[str, Any]:
    """Build WorldCover + JRC GSW + GLO-30 slope confounder masks and land-context COG (PD-06).

    - Permanent water (JRC occurrence >= threshold OR WorldCover 80) and semi-permanent coastal
      aquaculture ponds (JRC seasonality >= threshold) are masked out from radar detections.
    - Irrigated paddy cropland (WorldCover 40) and urban built-up (WorldCover 50) are preserved
      as explicit flags/land-context codes rather than silently erased (ADR-025).
    - Steep southern hills (slope >= 15 deg) are masked out to avoid radar shadow false positives.
    """
    wc = (
        ee_mod.ImageCollection(WORLDCOVER_V200.asset_id)
        .first()
        .select("Map")
        .clip(aoi_geom)
        .unmask(0)
    )
    jrc = ee_mod.Image(JRC_GSW.asset_id).clip(aoi_geom)
    occ = jrc.select("occurrence").unmask(0)
    seas = jrc.select("seasonality").unmask(0)

    dem_col = (
        ee_mod.ImageCollection(COPERNICUS_GLO30.asset_id)
        .filterBounds(aoi_geom)
        .select(COPERNICUS_GLO30.primary_band)
    )
    dem_proj = dem_col.first().projection()
    dem = dem_col.mosaic().setDefaultProjection(dem_proj)
    slope_deg = ee_mod.Terrain.slope(dem).clip(aoi_geom).unmask(0)

    permanent_water = occ.gte(jrc_permanent_occurrence_pct).Or(wc.eq(80)).rename("perm_water")
    aquaculture = seas.gte(jrc_aquaculture_seasonality_months).Or(wc.eq(95)).rename("aquaculture")
    steep_slope = slope_deg.gte(steep_slope_deg).rename("steep_slope")
    exclude_mask = (
        permanent_water.Or(aquaculture).Or(steep_slope).unmask(0).toUint8().rename("exclude_mask")
    )

    settlement_flag = wc.eq(50).toUint8().rename("settlement_flag")
    cropland_flag = wc.eq(40).toUint8().rename("cropland_flag")
    aqua_or_water_flag = permanent_water.Or(aquaculture).toUint8().rename("aqua_water_flag")

    # Discrete land context raster: 1=settlement, 2=cropland, 3=aquaculture/water, 4=other
    land_context = (
        ee_mod.Image.constant(LAND_CONTEXT_OTHER)
        .where(cropland_flag.eq(1), LAND_CONTEXT_CROPLAND)
        .where(settlement_flag.eq(1), LAND_CONTEXT_SETTLEMENT)
        .where(aqua_or_water_flag.eq(1), LAND_CONTEXT_AQUACULTURE_WATER)
        .clip(aoi_geom)
        .toUint8()
        .rename("land_context")
    )

    return {
        "permanent_water": permanent_water.toUint8(),
        "aquaculture": aquaculture.toUint8(),
        "steep_slope": steep_slope.toUint8(),
        "exclude_mask": exclude_mask,
        "settlement_flag": settlement_flag,
        "cropland_flag": cropland_flag,
        "land_context": land_context,
    }


def _tag_season_and_orbit_key(ee_mod: Any, img: Any) -> Any:
    """Attach Indonesian monsoon season ('wet': Nov-Apr, 'dry': May-Oct) and orbit_season key."""
    month = ee_mod.Number.parse(img.date().format("M"))
    is_wet = month.gte(11).Or(month.lte(4))
    season = ee_mod.Algorithms.If(is_wet, "wet", "dry")
    orbit = ee_mod.Number(img.get("relativeOrbitNumber_start")).format("%d")
    orbit_season = ee_mod.String(orbit).cat("_").cat(ee_mod.String(season))
    yyyymmdd = ee_mod.Number.parse(img.date().format("YYYYMMdd"))
    return img.set(
        {
            "season": season,
            "orbit_season": orbit_season,
            "yyyymmdd": yyyymmdd,
        }
    )


def build_sentinel1_inundation_archive(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    config: Sentinel1ArchiveConfig,
    masks: dict[str, Any],
) -> dict[str, Any]:
    """Build per-orbit seasonal baseline & 3-year Sentinel-1 anomaly frequency COGs (PD-07).

    Implements ADR-025 (v0-prototype, unvalidated):
    1. Filter Sentinel-1 IW VV 10 m scenes covering `aoi_geom`.
    2. Compute per-(relative_orbit, wet/dry season) median VV on the reference baseline period
       (e.g. 2017-2023) to suppress routine wet-season paddy irrigation signals.
    3. For each analysis-window acquisition (last 3 years), apply a 30 m circular median speckle
       filter and flag pixels where:
          VV_filtered <= baseline_median_VV - anomaly_drop_db
          AND VV_filtered <= absolute_water_max_db
       outside permanent water, coastal aquaculture, and steep slopes (>= 15 deg).
    4. Aggregate into valid observation count, anomaly detection count, descriptive frequency
       ratio (detect_count / obs_count — NOT probability), and first/last detection dates.
    """
    base_s1 = (
        ee_mod.ImageCollection(SENTINEL1_GRD.asset_id)
        .filterBounds(aoi_geom)
        .filter(ee_mod.Filter.eq("instrumentMode", "IW"))
        .filter(ee_mod.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee_mod.Filter.eq("resolution_meters", 10))
        .filter(ee_mod.Filter.notNull(["relativeOrbitNumber_start"]))
        .select(["VV"])
    )

    def _preprocess_scene(img: Any) -> Any:
        # Apply circular median speckle filter per-scene on native 10 m UTM projection
        # before any temporal mosaicking/median so projection scale is preserved.
        vv_raw = img.select("VV")
        vv_filt = vv_raw.focal_median(
            radius=config.speckle_radius_m,
            units="meters",
            kernelType="circle",
        ).rename("VV_filt")
        return _tag_season_and_orbit_key(ee_mod, img.addBands(vv_filt))

    tagged = base_s1.map(_preprocess_scene)
    baseline_col = tagged.filterDate(config.baseline_start, config.baseline_end)
    analysis_col = tagged.filterDate(config.analysis_start, config.analysis_end)

    # Precompute per-(relativeOrbitNumber_start, season) baseline median VV images.
    orbit_season_keys = analysis_col.aggregate_array("orbit_season").distinct()
    overall_baseline_median = baseline_col.select("VV_filt").median().rename("baseline_vv")

    def _build_group_baseline(key_obj: Any) -> Any:
        key = ee_mod.String(key_obj)
        subset = baseline_col.filter(ee_mod.Filter.eq("orbit_season", key))
        count = subset.size()
        group_median = subset.select("VV_filt").median().rename("baseline_vv")
        chosen = ee_mod.Image(
            ee_mod.Algorithms.If(
                count.gte(config.min_baseline_obs_per_season),
                group_median,
                overall_baseline_median,
            )
        )
        return chosen.set("orbit_season", key)

    baseline_fc = ee_mod.ImageCollection(orbit_season_keys.map(_build_group_baseline))

    # Join each analysis acquisition to its matching (relative_orbit, season) baseline image.
    join = ee_mod.Join.saveFirst(matchKey="baseline_img")
    joined_analysis = ee_mod.ImageCollection(
        join.apply(
            primary=analysis_col,
            secondary=baseline_fc,
            condition=ee_mod.Filter.equals(
                leftField="orbit_season",
                rightField="orbit_season",
            ),
        )
    )

    valid_domain = masks["exclude_mask"].eq(0)

    def _detect_single_scene(img: Any) -> Any:
        vv_raw = img.select("VV")
        vv_filt = img.select("VV_filt")
        baseline_vv = ee_mod.Image(img.get("baseline_img")).select("baseline_vv")

        valid_obs = vv_raw.mask().gt(0).And(valid_domain).unmask(0).toUint8().rename("valid_obs")
        is_anomaly = (
            valid_obs.eq(1)
            .And(vv_filt.lte(baseline_vv.subtract(config.anomaly_drop_db)))
            .And(vv_filt.lte(config.absolute_water_max_db))
            .unmask(0)
            .toUint8()
            .rename("anomaly")
        )
        yyyymmdd = ee_mod.Number(img.get("yyyymmdd"))
        detect_date = (
            ee_mod.Image.constant(yyyymmdd)
            .toInt32()
            .updateMask(is_anomaly.eq(1))
            .rename("detect_date")
        )
        return valid_obs.addBands(is_anomaly).addBands(detect_date)

    per_scene = joined_analysis.map(_detect_single_scene)

    obs_count = per_scene.select("valid_obs").sum().clip(aoi_geom).toUint16().rename("obs_count")
    detect_count = (
        per_scene.select("anomaly").sum().clip(aoi_geom).toUint16().rename("detect_count")
    )
    freq_ratio = (
        detect_count.toFloat()
        .divide(obs_count.toFloat())
        .updateMask(obs_count.gt(0))
        .clip(aoi_geom)
        .toFloat()
        .rename("freq_ratio")
    )
    first_detected = (
        per_scene.select("detect_date")
        .min()
        .unmask(0)
        .clip(aoi_geom)
        .toInt32()
        .rename("first_detected_yyyymmdd")
    )
    last_detected = (
        per_scene.select("detect_date")
        .max()
        .unmask(0)
        .clip(aoi_geom)
        .toInt32()
        .rename("last_detected_yyyymmdd")
    )

    return {
        "baseline_collection": baseline_col,
        "analysis_collection": analysis_col,
        "obs_count": obs_count,
        "detect_count": detect_count,
        "freq_ratio": freq_ratio,
        "first_detected_yyyymmdd": first_detected,
        "last_detected_yyyymmdd": last_detected,
    }


def build_hotspot_candidate_polygons(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    obs_count_img: Any,
    detect_count_img: Any,
    freq_ratio_img: Any,
    first_date_img: Any,
    last_date_img: Any,
    land_context_img: Any,
    min_detections: int = 3,
    min_frequency: float = 0.05,
    min_obs: int = 10,
    min_mapping_unit_m2: float = 5000.0,
    scale_m: float = 20.0,
    crs: str = "EPSG:32748",
) -> Any:
    """Vectorize candidate inundation hotspots and enrich with radar, land, and E3 stats (N5)."""
    min_connected_pixels = max(1, round(min_mapping_unit_m2 / (scale_m * scale_m)))

    # Pin candidate mask to the target metric grid so connectedPixelCount evaluates exact
    # 20 m pixels rather than GEE's default 1-degree composite projection.
    raw_candidates = (
        detect_count_img.gte(min_detections)
        .And(freq_ratio_img.gte(min_frequency))
        .And(obs_count_img.gte(min_obs))
        .selfMask()
        .reproject(crs=crs, scale=scale_m)
    )
    connected = raw_candidates.connectedPixelCount(maxSize=256, eightConnected=True)
    sieved = raw_candidates.updateMask(connected.gte(min_connected_pixels)).toInt8()

    vectors = sieved.reduceToVectors(
        geometry=aoi_geom,
        crs=crs,
        scale=scale_m,
        geometryType="polygon",
        eightConnected=True,
        labelProperty="candidate_flag",
        bestEffort=True,
        maxPixels=1e10,
    )

    # Multi-band stats stack: radar + dates + land-cover binary indicators + HAND/DEM/Slope E3.
    dem_col = (
        ee_mod.ImageCollection(COPERNICUS_GLO30.asset_id)
        .filterBounds(aoi_geom)
        .select(COPERNICUS_GLO30.primary_band)
    )
    dem_proj = dem_col.first().projection()
    dem = dem_col.mosaic().setDefaultProjection(dem_proj).toFloat().rename("dem_m")
    slope = ee_mod.Terrain.slope(dem).toFloat().rename("slope_deg")
    hand = (
        ee_mod.Image(MERIT_HYDRO.asset_id)
        .select(MERIT_HYDRO.primary_band)
        .toFloat()
        .rename("hand_m")
    )

    frac_settlement = (
        land_context_img.eq(LAND_CONTEXT_SETTLEMENT).toFloat().rename("frac_settlement")
    )
    frac_cropland = land_context_img.eq(LAND_CONTEXT_CROPLAND).toFloat().rename("frac_cropland")
    frac_aquaculture = (
        land_context_img.eq(LAND_CONTEXT_AQUACULTURE_WATER).toFloat().rename("frac_aquaculture")
    )
    frac_other = land_context_img.eq(LAND_CONTEXT_OTHER).toFloat().rename("frac_other")

    valid_first = first_date_img.updateMask(first_date_img.gt(0)).rename("first_date")
    valid_last = last_date_img.updateMask(last_date_img.gt(0)).rename("last_date")

    mean_stack = ee_mod.Image.cat(
        [
            obs_count_img.toFloat().rename("obs_count"),
            detect_count_img.toFloat().rename("detect_count"),
            freq_ratio_img.toFloat().rename("freq_ratio"),
            frac_settlement,
            frac_cropland,
            frac_aquaculture,
            frac_other,
            hand,
            dem,
            slope,
        ]
    )

    enriched = mean_stack.reduceRegions(
        collection=vectors,
        reducer=ee_mod.Reducer.mean(),
        scale=scale_m,
        crs=crs,
        tileScale=4,
    )

    # Attach exact max detection count + min first_date + max last_date per candidate polygon.
    minmax_stack = ee_mod.Image.cat(
        [
            detect_count_img.toFloat().rename("detect_max"),
            valid_first.toFloat().rename("first_yyyymmdd"),
            valid_last.toFloat().rename("last_yyyymmdd"),
        ]
    )
    # GEE `combine(..., sharedInputs=True)` on multi-band images names outputs `<band>_<reducer>`,
    # e.g. `detect_max_max`, `first_yyyymmdd_min`, `last_yyyymmdd_max`.
    combined_reducer = ee_mod.Reducer.min().combine(
        ee_mod.Reducer.max(),
        outputPrefix="",
        sharedInputs=True,
    )
    enriched = minmax_stack.reduceRegions(
        collection=enriched,
        reducer=combined_reducer,
        scale=scale_m,
        crs=crs,
        tileScale=4,
    )

    def _finalize_candidate(feat: Any) -> Any:
        area_m2 = feat.geometry().area(maxError=1.0)
        return feat.set(
            {
                "area_m2": area_m2,
                "obs_count_mean": feat.get("obs_count"),
                "detect_count_mean": feat.get("detect_count"),
                "detect_count_max": feat.get("detect_max_max"),
                "freq_ratio_mean": feat.get("freq_ratio"),
                "first_detected_yyyymmdd": feat.get("first_yyyymmdd_min"),
                "last_detected_yyyymmdd": feat.get("last_yyyymmdd_max"),
                "hand_mean_m": feat.get("hand_m"),
                "dem_mean_m": feat.get("dem_m"),
                "slope_mean_deg": feat.get("slope_deg"),
            }
        )

    return enriched.map(_finalize_candidate).filter(
        ee_mod.Filter.gte("area_m2", min_mapping_unit_m2)
    )
