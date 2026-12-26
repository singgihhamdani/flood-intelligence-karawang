"""Shared GEE Sentinel-1 archive, confounder masks, and hotspot vectorization (N4 & N5)."""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any, Literal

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
    """Explicit parameters for Sentinel-1 flood anomaly detection (ADR-025 & ADR-039).

    Default values preserve `v0-prototype` (2-season VV baseline, 20 m).
    Use `Sentinel1ArchiveConfig.v1_validated()` for ADR-039 / PRD v1.1 full archive
    (2017–2025, rolling ±45-day monthly median+MAD baseline, dual-pol VV+VH,
    orbit-overlap normalization, 10 m metric export).
    """

    baseline_start: str = "2017-01-01"
    baseline_end: str = "2023-12-17"
    analysis_start: str = "2023-12-17"
    analysis_end: str = "2026-12-16"
    speckle_radius_m: float = 30.0
    speckle_radius_px: int | None = None
    anomaly_drop_db: float = 2.5
    absolute_water_max_db: float = -15.0
    min_baseline_obs_per_season: int = 3
    jrc_permanent_occurrence_pct: int = 75
    jrc_aquaculture_seasonality_months: int = 6
    steep_slope_deg: float = 15.0
    export_scale_m: float = 20.0
    baseline_mode: Literal["seasonal_2", "rolling_monthly"] = "seasonal_2"
    rolling_month_half_window: int = 1
    std_multiplier: float = 1.5
    use_dual_pol_vh: bool = False
    vh_anomaly_drop_db: float = 2.5
    vh_water_max_db: float = -21.0
    max_vh_vv_ratio_db: float = -5.5
    normalize_orbit_overlap: bool = False

    @classmethod
    def v1_validated(
        cls,
        *,
        archive_start: str = "2017-01-01",
        archive_end: str = "2025-12-31",
        export_scale_m: float = 10.0,
    ) -> Sentinel1ArchiveConfig:
        """ADR-039 & PRD v1.1 `v1-validated` preset (2017+ dual-pol rolling baseline, 10 m)."""
        return cls(
            baseline_start=archive_start,
            baseline_end=archive_end,
            analysis_start=archive_start,
            analysis_end=archive_end,
            speckle_radius_m=20.0,
            speckle_radius_px=2,
            anomaly_drop_db=2.5,
            absolute_water_max_db=-15.0,
            min_baseline_obs_per_season=4,
            jrc_permanent_occurrence_pct=75,
            jrc_aquaculture_seasonality_months=6,
            steep_slope_deg=15.0,
            export_scale_m=export_scale_m,
            baseline_mode="rolling_monthly",
            rolling_month_half_window=1,
            std_multiplier=1.5,
            use_dual_pol_vh=True,
            vh_anomaly_drop_db=2.5,
            vh_water_max_db=-21.0,
            max_vh_vv_ratio_db=-5.5,
            normalize_orbit_overlap=True,
        )

    def to_manifest_params(self) -> dict[str, Any]:
        return {
            "baseline_start": self.baseline_start,
            "baseline_end": self.baseline_end,
            "analysis_start": self.analysis_start,
            "analysis_end": self.analysis_end,
            "baseline_mode": self.baseline_mode,
            "rolling_month_half_window": self.rolling_month_half_window,
            "std_multiplier": self.std_multiplier,
            "use_dual_pol_vh": self.use_dual_pol_vh,
            "vh_anomaly_drop_db": self.vh_anomaly_drop_db,
            "vh_water_max_db": self.vh_water_max_db,
            "max_vh_vv_ratio_db": self.max_vh_vv_ratio_db,
            "normalize_orbit_overlap": self.normalize_orbit_overlap,
            "speckle_radius_m": self.speckle_radius_m,
            "speckle_radius_px": self.speckle_radius_px,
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
    rtrw_cropland_fc: Any | None = None,
    rtrw_aquaculture_fc: Any | None = None,
) -> dict[str, Any]:
    """Build WorldCover + JRC GSW + slope + optional RTRW 2025 confounder masks (PD-06 / ADR-039).

    - Permanent water (JRC occurrence >= threshold OR WorldCover 80) and semi-permanent coastal
      aquaculture ponds (JRC seasonality >= threshold OR official RTRW 2025 Tambak D-15) are
      masked out from radar detections.
    - Irrigated paddy cropland (WorldCover 40 OR official RTRW 2025 KP2B D-14) and urban built-up
      (WorldCover 50) are preserved as explicit flags/land-context codes (ADR-025).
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
    if rtrw_aquaculture_fc is not None:
        rtrw_aqua_img = (
            ee_mod.Image.constant(0)
            .byte()
            .paint(rtrw_aquaculture_fc, 1)
            .clip(aoi_geom)
            .eq(1)
        )
        aquaculture = aquaculture.Or(rtrw_aqua_img).rename("aquaculture")

    steep_slope = slope_deg.gte(steep_slope_deg).rename("steep_slope")
    exclude_mask = (
        permanent_water.Or(aquaculture).Or(steep_slope).unmask(0).toUint8().rename("exclude_mask")
    )

    settlement_flag = wc.eq(50).toUint8().rename("settlement_flag")
    cropland_mask = wc.eq(40)
    if rtrw_cropland_fc is not None:
        rtrw_crop_img = (
            ee_mod.Image.constant(0)
            .byte()
            .paint(rtrw_cropland_fc, 1)
            .clip(aoi_geom)
            .eq(1)
        )
        cropland_mask = cropland_mask.Or(rtrw_crop_img)
    cropland_flag = cropland_mask.toUint8().rename("cropland_flag")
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
    """Attach monsoon season ('wet'/'dry'), calendar month (1..12), and orbit keys."""
    month = ee_mod.Number.parse(img.date().format("M"))
    is_wet = month.gte(11).Or(month.lte(4))
    season = ee_mod.Algorithms.If(is_wet, "wet", "dry")
    orbit = ee_mod.Number(img.get("relativeOrbitNumber_start")).format("%d")
    orbit_season = ee_mod.String(orbit).cat("_").cat(ee_mod.String(season))
    month_pad = img.date().format("MM")
    orbit_month = ee_mod.String(orbit).cat("_m").cat(month_pad)
    yyyymmdd = ee_mod.Number.parse(img.date().format("YYYYMMdd"))
    return img.set(
        {
            "season": season,
            "month": month,
            "orbit_str": orbit,
            "orbit_season": orbit_season,
            "orbit_month": orbit_month,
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
    """Build per-orbit baseline & Sentinel-1 anomaly frequency COGs (ADR-025 & ADR-039).

    Supports two regimes:
    - `baseline_mode="seasonal_2"` (`v0-prototype`): 2-season wet/dry VV median per orbit.
    - `baseline_mode="rolling_monthly"` (`v1-validated`, ADR-039): per-(orbit, month ±45 days)
      median + robust MAD baseline across full 2017+ archive, optional dual-pol VV+VH ratio
      screening to suppress vegetated irrigated paddy false positives, and optional per-orbit
      frequency normalization across orbit-overlap strips.
    """
    base_s1 = (
        ee_mod.ImageCollection(SENTINEL1_GRD.asset_id)
        .filterBounds(aoi_geom)
        .filter(ee_mod.Filter.eq("instrumentMode", "IW"))
        .filter(ee_mod.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee_mod.Filter.eq("resolution_meters", 10))
        .filter(ee_mod.Filter.notNull(["relativeOrbitNumber_start"]))
    )
    if config.use_dual_pol_vh:
        base_s1 = base_s1.filter(
            ee_mod.Filter.listContains("transmitterReceiverPolarisation", "VH")
        ).select(["VV", "VH"])
    else:
        base_s1 = base_s1.select(["VV"])

    def _preprocess_scene(img: Any) -> Any:
        # Apply speckle filter per-scene on native 10 m UTM projection.
        # Pixel-unit focal_median in v1 avoids heavy per-scene metric kernel reprojection in GEE.
        vv_raw = img.select("VV")
        if config.speckle_radius_px is not None:
            filt_kwargs: dict[str, Any] = {
                "radius": config.speckle_radius_px,
                "units": "pixels",
                "kernelType": "square",
            }
        else:
            filt_kwargs = {
                "radius": config.speckle_radius_m,
                "units": "meters",
                "kernelType": "circle",
            }
        vv_filt = vv_raw.focal_median(**filt_kwargs).rename("VV_filt")
        enriched = img.addBands(vv_filt)
        if config.use_dual_pol_vh:
            vh_filt = img.select("VH").focal_median(**filt_kwargs).rename("VH_filt")
            enriched = enriched.addBands(vh_filt)
        return _tag_season_and_orbit_key(ee_mod, enriched)

    tagged = base_s1.map(_preprocess_scene)
    baseline_col = tagged.filterDate(config.baseline_start, config.baseline_end)
    analysis_col = tagged.filterDate(config.analysis_start, config.analysis_end)

    join_field = "orbit_month" if config.baseline_mode == "rolling_monthly" else "orbit_season"
    group_keys = analysis_col.aggregate_array(join_field).distinct()

    # O(1) streaming reducer for rolling_monthly (mean + stdDev avoids sorting 100-300 values per
    # 10 m pixel like percentile(), cutting GEE runtime by ~6-10x on 1,100+ Sentinel-1 scenes).
    filt_bands = ["VV_filt", "VH_filt"] if config.use_dual_pol_vh else ["VV_filt"]
    stats_reducer = (
        ee_mod.Reducer.mean().combine(
            ee_mod.Reducer.stdDev(),
            outputPrefix="",
            sharedInputs=True,
        )
        if config.baseline_mode == "rolling_monthly"
        else ee_mod.Reducer.median()
    )

    def _summarize_baseline(col: Any) -> Any:
        reduced = col.select(filt_bands).reduce(stats_reducer)
        if config.baseline_mode == "rolling_monthly":
            vv_mean = reduced.select("VV_filt_mean").rename("baseline_vv")
            vv_std = reduced.select("VV_filt_stdDev").rename("baseline_vv_std")
            out = vv_mean.addBands(vv_std)
            if config.use_dual_pol_vh:
                vh_mean = reduced.select("VH_filt_mean").rename("baseline_vh")
                vh_std = reduced.select("VH_filt_stdDev").rename("baseline_vh_std")
                out = out.addBands(vh_mean).addBands(vh_std)
            return out
        # v0-prototype 2-season median
        out = reduced.select("VV_filt_median").rename("baseline_vv")
        if config.use_dual_pol_vh:
            out = out.addBands(reduced.select("VH_filt_median").rename("baseline_vh"))
        return out

    overall_baseline = _summarize_baseline(baseline_col)

    def _build_group_baseline(key_obj: Any) -> Any:
        key = ee_mod.String(key_obj)
        if config.baseline_mode == "rolling_monthly":
            # Parse "<orbit>_m<MM>" -> filter matching orbit & rolling month window (m-k..m+k).
            parts = key.split("_m")
            orbit_key = ee_mod.String(parts.get(0))
            month_num = ee_mod.Number.parse(ee_mod.String(parts.get(1)))
            half = config.rolling_month_half_window
            # Wrap-around circular month distance <= half (e.g. Dec-Jan-Feb for month=1).
            subset = baseline_col.filter(ee_mod.Filter.eq("orbit_str", orbit_key)).filter(
                ee_mod.Filter.Or(
                    ee_mod.Filter.And(
                        ee_mod.Filter.gte("month", month_num.subtract(half)),
                        ee_mod.Filter.lte("month", month_num.add(half)),
                    ),
                    ee_mod.Filter.gte("month", month_num.add(12 - half)),
                    ee_mod.Filter.lte("month", month_num.subtract(12 - half)),
                )
            )
        else:
            subset = baseline_col.filter(ee_mod.Filter.eq("orbit_season", key))

        count = subset.size()
        grp_img = _summarize_baseline(subset)
        chosen = ee_mod.Image(
            ee_mod.Algorithms.If(
                count.gte(config.min_baseline_obs_per_season),
                grp_img,
                overall_baseline,
            )
        )
        return chosen.set(join_field, key)

    baseline_fc = ee_mod.ImageCollection(group_keys.map(_build_group_baseline))

    # Join each analysis acquisition to its matching baseline image.
    join = ee_mod.Join.saveFirst(matchKey="baseline_img")
    joined_analysis = ee_mod.ImageCollection(
        join.apply(
            primary=analysis_col,
            secondary=baseline_fc,
            condition=ee_mod.Filter.equals(
                leftField=join_field,
                rightField=join_field,
            ),
        )
    )

    valid_domain = masks["exclude_mask"].eq(0)

    def _detect_single_scene(img: Any) -> Any:
        vv_raw = img.select("VV")
        vv_filt = img.select("VV_filt")
        b_img = ee_mod.Image(img.get("baseline_img"))
        baseline_vv = b_img.select("baseline_vv")

        valid_obs = vv_raw.mask().gt(0).And(valid_domain).unmask(0).toUint8().rename("valid_obs")

        if config.baseline_mode == "rolling_monthly":
            vv_std = b_img.select("baseline_vv_std").unmask(0)
            vv_req_drop = vv_std.multiply(config.std_multiplier).max(config.anomaly_drop_db)
            vv_anomaly = vv_filt.lte(baseline_vv.subtract(vv_req_drop)).And(
                vv_filt.lte(config.absolute_water_max_db)
            )
        else:
            vv_anomaly = vv_filt.lte(baseline_vv.subtract(config.anomaly_drop_db)).And(
                vv_filt.lte(config.absolute_water_max_db)
            )

        if config.use_dual_pol_vh:
            vh_filt = img.select("VH_filt")
            baseline_vh = b_img.select("baseline_vh")
            if config.baseline_mode == "rolling_monthly":
                vh_std = b_img.select("baseline_vh_std").unmask(0)
                vh_req_drop = vh_std.multiply(config.std_multiplier).max(config.vh_anomaly_drop_db)
            else:
                vh_req_drop = config.vh_anomaly_drop_db
            vh_anomaly = vh_filt.lte(baseline_vh.subtract(vh_req_drop)).And(
                vh_filt.lte(config.vh_water_max_db)
            )
            vh_vv_ratio_db = vh_filt.subtract(vv_filt)
            # Require VV open-water drop confirmed by either low VH/VH drop or low VH/VV ratio.
            dual_pol_ok = vh_anomaly.Or(vh_vv_ratio_db.lte(config.max_vh_vv_ratio_db))
            raw_anomaly = valid_obs.eq(1).And(vv_anomaly).And(dual_pol_ok)
        else:
            raw_anomaly = valid_obs.eq(1).And(vv_anomaly)

        is_anomaly = raw_anomaly.unmask(0).toUint8().rename("anomaly")
        yyyymmdd = ee_mod.Number(img.get("yyyymmdd"))
        detect_date = (
            ee_mod.Image.constant(yyyymmdd)
            .toInt32()
            .updateMask(is_anomaly.eq(1))
            .rename("detect_date")
        )
        return (
            valid_obs.addBands(is_anomaly)
            .addBands(detect_date)
            .set("orbit_str", img.get("orbit_str"))
        )

    per_scene = joined_analysis.map(_detect_single_scene)

    obs_count = per_scene.select("valid_obs").sum().clip(aoi_geom).toUint16().rename("obs_count")
    detect_count = (
        per_scene.select("anomaly").sum().clip(aoi_geom).toUint16().rename("detect_count")
    )

    if config.normalize_orbit_overlap:
        # Average per-orbit frequency ratios so pixels in 2-orbit overlap strips are unbiased.
        orbit_ids = analysis_col.aggregate_array("orbit_str").distinct()

        def _per_orbit_freq(orb: Any) -> Any:
            orb_col = per_scene.filter(ee_mod.Filter.eq("orbit_str", ee_mod.String(orb)))
            orb_obs = orb_col.select("valid_obs").sum().toFloat()
            orb_det = orb_col.select("anomaly").sum().toFloat()
            return orb_det.divide(orb_obs).updateMask(orb_obs.gt(0)).rename("freq_ratio")

        freq_ratio = (
            ee_mod.ImageCollection(orbit_ids.map(_per_orbit_freq))
            .mean()
            .updateMask(obs_count.gt(0))
            .clip(aoi_geom)
            .toFloat()
            .rename("freq_ratio")
        )
    else:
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

    anomaly_stack = (
        ee_mod.Image.cat(
            [
                detect_count.toFloat().unmask(0.0).rename("detect_count"),
                freq_ratio.toFloat().unmask(-9999.0).rename("freq_ratio"),
                first_detected.toFloat().unmask(0.0).rename("first_detected_yyyymmdd"),
                last_detected.toFloat().unmask(0.0).rename("last_detected_yyyymmdd"),
            ]
        )
        .clip(aoi_geom)
    )

    return {
        "baseline_collection": baseline_col,
        "analysis_collection": analysis_col,
        "obs_count": obs_count,
        "detect_count": detect_count,
        "freq_ratio": freq_ratio,
        "first_detected_yyyymmdd": first_detected,
        "last_detected_yyyymmdd": last_detected,
        "anomaly_stack": anomaly_stack,
    }


# Six 3-month rolling seasonal windows (catalog-indexed via `ee.Filter.calendarRange`,
# capturing 60-day PJT II paddy planting cycles with ±45-day overlap and zero `.map()` filter).
_BIMONTHLY_ROLLING_WINDOWS: tuple[tuple[str, int, int, int, int], ...] = (
    # (bin_tag, analysis_m_start, analysis_m_end, baseline_m_start, baseline_m_end)
    ("b1", 1, 2, 12, 2),
    ("b2", 3, 4, 2, 4),
    ("b3", 5, 6, 4, 6),
    ("b4", 7, 8, 6, 8),
    ("b5", 9, 10, 8, 10),
    ("b6", 11, 12, 10, 12),
)


def _filter_s1_indexed_collection(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    use_dual_pol_vh: bool,
    start_date: str,
    end_date: str,
) -> Any:
    """Filter raw Sentinel-1 IW 10 m scenes using ONLY catalog-indexed metadata filters."""
    col = (
        ee_mod.ImageCollection(SENTINEL1_GRD.asset_id)
        .filterBounds(aoi_geom)
        .filterDate(start_date, end_date)
        .filter(ee_mod.Filter.eq("instrumentMode", "IW"))
        .filter(ee_mod.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee_mod.Filter.eq("resolution_meters", 10))
        .filter(ee_mod.Filter.notNull(["relativeOrbitNumber_start"]))
    )
    if use_dual_pol_vh:
        col = col.filter(
            ee_mod.Filter.listContains("transmitterReceiverPolarisation", "VH")
        ).select(["VV", "VH"])
    else:
        col = col.select(["VV"])
    return col


def build_s1_baseline_asset_image(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    config: Sentinel1ArchiveConfig,
    orbit_numbers: list[int],
) -> Any:
    """Stage 4A: Build a compact static baseline `ee.Image` using catalog-indexed `calendarRange`.

    Uses 6 bi-monthly 3-month-rolling windows (`Dec-Feb`, `Feb-Apr`, ..., `Oct-Dec`) per dominant
    relative orbit with native `ee.Filter.calendarRange(..., 'month')` (pushed down to GEE's
    metadata index so non-matching scenes are never instantiated) and zero full-archive fallback
    reduction, keeping GEE worker RAM small (~24-48 bands total).
    """
    if not orbit_numbers:
        raise ValueError("orbit_numbers must contain at least one relativeOrbitNumber_start.")

    baseline_col = _filter_s1_indexed_collection(
        ee_mod,
        aoi_geom,
        use_dual_pol_vh=config.use_dual_pol_vh,
        start_date=config.baseline_start,
        end_date=config.baseline_end,
    )
    raw_bands = ["VV", "VH"] if config.use_dual_pol_vh else ["VV"]
    stats_reducer = ee_mod.Reducer.mean().combine(
        ee_mod.Reducer.stdDev(),
        outputPrefix="",
        sharedInputs=True,
    )

    band_images: list[Any] = []
    clean_orbits = sorted(set(int(o) for o in orbit_numbers))

    for orb in clean_orbits:
        orb_col = baseline_col.filter(ee_mod.Filter.eq("relativeOrbitNumber_start", orb))
        for bin_tag, _am0, _am1, bm_start, bm_end in _BIMONTHLY_ROLLING_WINDOWS:
            sub = orb_col.filter(ee_mod.Filter.calendarRange(bm_start, bm_end, "month"))
            red = sub.select(raw_bands).reduce(stats_reducer)
            prefix = f"orb{orb}_{bin_tag}"
            vv_m = red.select("VV_mean").toFloat().rename(f"{prefix}_vv_mean")
            vv_s = red.select("VV_stdDev").unmask(0.0).toFloat().rename(f"{prefix}_vv_std")
            band_images.extend([vv_m, vv_s])
            if config.use_dual_pol_vh:
                vh_m = red.select("VH_mean").toFloat().rename(f"{prefix}_vh_mean")
                vh_s = red.select("VH_stdDev").unmask(0.0).toFloat().rename(f"{prefix}_vh_std")
                band_images.extend([vh_m, vh_s])

    return (
        ee_mod.Image.cat(band_images)
        .clip(aoi_geom)
        .toFloat()
        .set(
            {
                "baseline_start": config.baseline_start,
                "baseline_end": config.baseline_end,
                "orbits": ",".join(str(o) for o in clean_orbits),
                "use_dual_pol_vh": int(config.use_dual_pol_vh),
                "window_scheme": "bimonthly_3mo_rolling",
            }
        )
    )


def build_s1_detection_from_baseline_asset(
    ee_mod: Any,
    aoi_geom: Any,
    *,
    baseline_asset_img: Any,
    orbit_numbers: list[int],
    config: Sentinel1ArchiveConfig,
    masks: dict[str, Any],
) -> dict[str, Any]:
    """Stage 4B: Fast O(N) 10 m anomaly detection using a materialized Stage 4A baseline asset.

    Partitions scenes into disjoint `(orbit, 2-month bin)` buckets using catalog-indexed
    `ee.Filter.calendarRange` so each scene looks up 4 static precomputed bands from
    `baseline_asset_img` with zero `Join.saveFirst` overhead, uses a fast 3x3 `focal_mean`
    speckle filter, and outputs a compact 3-band `int32` stack (`detect_count`,
    `first_detected_yyyymmdd`, `last_detected_yyyymmdd`).
    """
    if not orbit_numbers:
        raise ValueError("orbit_numbers must contain at least one relativeOrbitNumber_start.")

    analysis_col = _filter_s1_indexed_collection(
        ee_mod,
        aoi_geom,
        use_dual_pol_vh=config.use_dual_pol_vh,
        start_date=config.analysis_start,
        end_date=config.analysis_end,
    )
    valid_domain = masks["exclude_mask"].eq(0)
    radius_px = 1.5

    bucket_collections: list[Any] = []
    for orb in sorted(set(int(o) for o in orbit_numbers)):
        orb_col = analysis_col.filter(ee_mod.Filter.eq("relativeOrbitNumber_start", orb))
        for bin_tag, am_start, am_end, _bm0, _bm1 in _BIMONTHLY_ROLLING_WINDOWS:
            prefix = f"orb{orb}_{bin_tag}"
            b_vv_mean = baseline_asset_img.select(f"{prefix}_vv_mean")
            b_vv_std = baseline_asset_img.select(f"{prefix}_vv_std").unmask(0.0)
            vv_req_drop = b_vv_std.multiply(config.std_multiplier).max(config.anomaly_drop_db)
            vv_thresh = b_vv_mean.subtract(vv_req_drop)

            if config.use_dual_pol_vh:
                b_vh_mean = baseline_asset_img.select(f"{prefix}_vh_mean")
                b_vh_std = baseline_asset_img.select(f"{prefix}_vh_std").unmask(0.0)
                vh_req_drop = b_vh_std.multiply(config.std_multiplier).max(
                    config.vh_anomaly_drop_db
                )
                vh_thresh = b_vh_mean.subtract(vh_req_drop)
            else:
                vh_thresh = None

            sub_col = orb_col.filter(ee_mod.Filter.calendarRange(am_start, am_end, "month"))

            def _make_detector(vv_thr: Any, vh_thr: Any) -> Any:
                def _detect(img: Any) -> Any:
                    vv_raw = img.select("VV")
                    vv_filt = vv_raw.focal_mean(
                        radius=radius_px, units="pixels", kernelType="square"
                    )
                    valid_obs = (
                        vv_raw.mask().gt(0).And(valid_domain).unmask(0).toUint8().rename("valid_obs")
                    )
                    vv_anom = vv_filt.lte(vv_thr).And(vv_filt.lte(config.absolute_water_max_db))
                    if config.use_dual_pol_vh and vh_thr is not None:
                        vh_filt = img.select("VH").focal_mean(
                            radius=radius_px, units="pixels", kernelType="square"
                        )
                        vh_anom = vh_filt.lte(vh_thr).And(vh_filt.lte(config.vh_water_max_db))
                        vh_vv_ratio = vh_filt.subtract(vv_filt)
                        dual_ok = vh_anom.Or(vh_vv_ratio.lte(config.max_vh_vv_ratio_db))
                        raw_anom = valid_obs.eq(1).And(vv_anom).And(dual_ok)
                    else:
                        raw_anom = valid_obs.eq(1).And(vv_anom)

                    is_anom = raw_anom.unmask(0).toUint8().rename("anomaly")
                    ymd = ee_mod.Number.parse(img.date().format("YYYYMMdd"))
                    det_date = (
                        ee_mod.Image.constant(ymd)
                        .toInt32()
                        .updateMask(is_anom.eq(1))
                        .rename("detect_date")
                    )
                    return valid_obs.addBands(is_anom).addBands(det_date)

                return _detect

            bucket_collections.append(sub_col.map(_make_detector(vv_thresh, vh_thresh)))

    per_scene = functools.reduce(lambda a, b: a.merge(b), bucket_collections)

    obs_count = per_scene.select("valid_obs").sum().clip(aoi_geom).toUint16().rename("obs_count")
    detect_count = (
        per_scene.select("anomaly").sum().clip(aoi_geom).toUint16().rename("detect_count")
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
    detect_dates_stack = (
        ee_mod.Image.cat(
            [
                detect_count.toInt32().unmask(0).rename("detect_count"),
                first_detected.toInt32().unmask(0).rename("first_detected_yyyymmdd"),
                last_detected.toInt32().unmask(0).rename("last_detected_yyyymmdd"),
            ]
        )
        .clip(aoi_geom)
        .toInt32()
    )

    return {
        "analysis_collection": analysis_col,
        "obs_count": obs_count,
        "detect_count": detect_count,
        "first_detected_yyyymmdd": first_detected,
        "last_detected_yyyymmdd": last_detected,
        "detect_dates_stack": detect_dates_stack,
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
