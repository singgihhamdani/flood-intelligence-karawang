"""Transparent local Pareto sensitivity calibration for N5 10 m Dual-Pol hotspots.

Evaluates controlled parameter sets directly against local N4 10 m COGs, N2 FABDEM/river E3
rasters, official RTRW 2025 polygons, official 309 village boundaries (D-01), and verified
BPBD D-10 records — with ZERO GEE re-runs and STRICT Recall buffers (100 m exact / 250 m approx).

Outputs:
  - data/inbox/fip_n5_hotspots_v1/calibration_report.json
  - Summary Pareto comparison table to stdout

Usage:
    uv run --project services/api python scripts/data/calibrate_n5_thresholds.py
"""

from __future__ import annotations

import gc
import json
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.geoprocessing.gee.hotspot_vectorize import (
    PreloadedN4Inputs,
    preload_n4_vectorize_inputs,
    validate_hotspots_against_bpbd,
    vectorize_hotspots_from_n4_cogs,
)

N4_DIR = REPO_ROOT / "data" / "inbox" / "fip_n4_s1_archive_v1"
N2_DIR = REPO_ROOT / "data" / "inbox" / "fip_n2_dem_fabdem"
RTRW_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d14_d15_rtrw_land_context" / "karawang_rtrw2025_land_context.gpkg"
)
VILLAGES_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d01_pemda_boundaries" / "karawang_admin_ajudikasi.gpkg"
)
BPBD_CSV = (
    REPO_ROOT / "data" / "inbox" / "d10_bpbd_flood_events" / "karawang_bpbd_flood_events.csv"
)
OUT_REPORT = REPO_ROOT / "data" / "inbox" / "fip_n5_hotspots_v1" / "calibration_report.json"


def _build_2023_2025_preloaded(base: PreloadedN4Inputs, chunk_path: Path) -> PreloadedN4Inputs:
    """Create a 2023-2025 temporal-matched control view from the 3-year N4 chunk."""
    with rasterio.open(chunk_path) as src:
        det_3y = src.read(1).astype(np.int32)
        first_3y = src.read(2).astype(np.int32)
        last_3y = src.read(3).astype(np.int32)

    # Approximate 3-year observation count from 9-year total (uniform 12-day S1 cadence).
    obs_3y = np.rint(base.obs_arr.astype(np.float32) * np.float32(3.0 / 9.0)).astype(np.uint16)
    valid = obs_3y > 0
    freq_3y = np.full(base.shape, np.float32(-9999.0), dtype=np.float32)
    np.divide(det_3y.astype(np.float32), obs_3y.astype(np.float32), out=freq_3y, where=valid)
    freq_3y = np.where(valid, np.clip(freq_3y, np.float32(0.0), np.float32(1.0)), np.float32(-9999.0))
    return replace(
        base,
        obs_arr=obs_3y,
        det_arr=det_3y,
        freq_arr=freq_3y,
        valid_freq=valid,
        first_arr=first_3y,
        last_arr=last_3y,
    )


def main() -> int:
    t_start = time.perf_counter()
    print("[1/3] Preloading N4 10 m COGs + N2 FABDEM E3 + RTRW 2025 masks once ...", flush=True)
    pre_with_rtrw = preload_n4_vectorize_inputs(N4_DIR, n2_dir=N2_DIR, rtrw_gpkg=RTRW_GPKG)
    pre_no_rtrw = replace(
        pre_with_rtrw, rtrw_aquaculture=None, rtrw_builtup=None, rtrw_cropland=None
    )
    print(
        f"  Loaded in {time.perf_counter() - t_start:.1f}s | shape={pre_with_rtrw.shape} | "
        f"n2={pre_with_rtrw.used_n2_rasters}",
        flush=True,
    )

    detect_raster = N4_DIR / "s1_detect_count_10m_32748.tif"
    chunk_2023_2025 = N4_DIR / "s1_detect_dates_2023_2025_10m_32748.tif"

    experiments: list[dict[str, Any]] = [
        {
            "name": "01_baseline_uniform_0.05_legacy_eval",
            "preloaded": pre_no_rtrw,
            "use_villages": False,
            "cache_key": "baseline_0.05",
            "params": {
                "min_detections": 3,
                "min_frequency": 0.05,
                "min_obs": 10,
                "adaptive_mmu": True,
                "mmu_settlement_m2": 1500.0,
                "mmu_cropland_m2": 5000.0,
                "apply_e3_physical_guard": False,
                "simplify_tolerance_m": 0.0,
            },
        },
        {
            "name": "02_baseline_uniform_0.05_village_eval",
            "reuse_cache_key": "baseline_0.05",
            "use_villages": True,
            "params": {
                "min_detections": 3,
                "min_frequency": 0.05,
                "min_obs": 10,
                "adaptive_mmu": True,
                "mmu_settlement_m2": 1500.0,
                "mmu_cropland_m2": 5000.0,
                "apply_e3_physical_guard": False,
                "simplify_tolerance_m": 0.0,
            },
        },
        {
            "name": "03_corridor_peri100_riv120_c0.030_1ha",
            "preloaded": pre_with_rtrw,
            "use_villages": True,
            "params": {
                "min_detections": 4,
                "min_detections_cropland": 12,
                "min_freq_settlement": 0.012,
                "min_freq_cropland": 0.030,
                "min_freq_cropland_river": 0.075,
                "min_freq_cropland_midfield": 0.100,
                "min_freq_other": 0.018,
                "min_obs": 10,
                "adaptive_mmu": True,
                "mmu_settlement_m2": 1500.0,
                "mmu_cropland_m2": 10000.0,
                "rtrw_builtup_promote_other": False,
                "apply_floodplain_corridor_mask": True,
                "peri_urban_buffer_m": 100.0,
                "peri_urban_max_hand_m": 3.5,
                "peri_urban_max_dist_river_m": 200.0,
                "river_corridor_max_hand_m": 2.0,
                "river_corridor_max_dist_river_m": 120.0,
                "simplify_tolerance_m": 5.0,
            },
        },
        {
            "name": "04_corridor_peri100_riv120_c0.025_1ha",
            "preloaded": pre_with_rtrw,
            "use_villages": True,
            "params": {
                "min_detections": 4,
                "min_detections_cropland": 10,
                "min_freq_settlement": 0.012,
                "min_freq_cropland": 0.025,
                "min_freq_cropland_river": 0.070,
                "min_freq_cropland_midfield": 0.100,
                "min_freq_other": 0.018,
                "min_obs": 10,
                "adaptive_mmu": True,
                "mmu_settlement_m2": 1500.0,
                "mmu_cropland_m2": 10000.0,
                "rtrw_builtup_promote_other": False,
                "apply_floodplain_corridor_mask": True,
                "peri_urban_buffer_m": 100.0,
                "peri_urban_max_hand_m": 3.5,
                "peri_urban_max_dist_river_m": 200.0,
                "river_corridor_max_hand_m": 2.0,
                "river_corridor_max_dist_river_m": 120.0,
                "simplify_tolerance_m": 5.0,
            },
        },
        {
            "name": "05_corridor_peri100_riv100_c0.025_r0.035",
            "preloaded": pre_with_rtrw,
            "use_villages": True,
            "params": {
                "min_detections": 4,
                "min_detections_cropland": 10,
                "min_freq_settlement": 0.010,
                "min_freq_cropland": 0.025,
                "min_freq_cropland_river": 0.035,
                "min_freq_cropland_midfield": 0.100,
                "min_freq_other": 0.015,
                "min_obs": 10,
                "adaptive_mmu": True,
                "mmu_settlement_m2": 1500.0,
                "mmu_cropland_m2": 10000.0,
                "rtrw_builtup_promote_other": False,
                "apply_floodplain_corridor_mask": True,
                "peri_urban_buffer_m": 100.0,
                "peri_urban_max_hand_m": 3.5,
                "peri_urban_max_dist_river_m": 200.0,
                "river_corridor_max_hand_m": 1.5,
                "river_corridor_max_dist_river_m": 100.0,
                "simplify_tolerance_m": 5.0,
            },
        },
        {
            "name": "06_corridor_peri100_riv120_c0.025_0.5ha",
            "preloaded": pre_with_rtrw,
            "use_villages": True,
            "params": {
                "min_detections": 4,
                "min_detections_cropland": 10,
                "min_freq_settlement": 0.010,
                "min_freq_cropland": 0.025,
                "min_freq_cropland_river": 0.035,
                "min_freq_cropland_midfield": 0.100,
                "min_freq_other": 0.015,
                "min_obs": 10,
                "adaptive_mmu": True,
                "mmu_settlement_m2": 1500.0,
                "mmu_cropland_m2": 5000.0,
                "rtrw_builtup_promote_other": False,
                "apply_floodplain_corridor_mask": True,
                "peri_urban_buffer_m": 100.0,
                "peri_urban_max_hand_m": 3.5,
                "peri_urban_max_dist_river_m": 200.0,
                "river_corridor_max_hand_m": 1.5,
                "river_corridor_max_dist_river_m": 100.0,
                "simplify_tolerance_m": 5.0,
            },
        },
    ]

    if chunk_2023_2025.is_file():
        experiments.append(
            {
                "name": "07_control_2023_2025_matched",
                "preloaded": None,
                "lazy_chunk": chunk_2023_2025,
                "use_villages": True,
                "params": {
                    "min_detections": 2,
                    "min_detections_cropland": 5,
                    "min_freq_settlement": 0.012,
                    "min_freq_cropland": 0.025,
                    "min_freq_cropland_river": 0.045,
                    "min_freq_cropland_midfield": 0.100,
                    "min_freq_other": 0.018,
                    "min_obs": 10,
                    "adaptive_mmu": True,
                    "mmu_settlement_m2": 1500.0,
                    "mmu_cropland_m2": 10000.0,
                    "rtrw_builtup_promote_other": False,
                    "apply_floodplain_corridor_mask": True,
                    "peri_urban_buffer_m": 100.0,
                    "peri_urban_max_hand_m": 3.5,
                    "peri_urban_max_dist_river_m": 200.0,
                    "river_corridor_max_hand_m": 1.5,
                    "river_corridor_max_dist_river_m": 100.0,
                    "simplify_tolerance_m": 5.0,
                },
            }
        )

    print(f"[2/3] Running {len(experiments)} calibration configurations ...", flush=True)
    header = (
        f"{'Experiment':40s} | {'Polys':>5s} | {'SettM':>5s} | {'Crop':>4s} | "
        f"{'AreaHa':>8s} | {'Rec33':>6s} | {'RecSAR':>6s} | {'Prec':>6s} | {'F1':>6s} | "
        f"{'CrFPR':>6s} | {'Sec':>5s} | {'Status':>12s}"
    )
    print(header, flush=True)
    print("-" * len(header), flush=True)

    results: list[dict[str, Any]] = []
    cached_results: dict[str, Any] = {}
    for exp in experiments:
        t0 = time.perf_counter()
        pre_in = None
        if exp.get("reuse_cache_key"):
            res = cached_results.pop(exp["reuse_cache_key"])
        else:
            pre_in = (
                _build_2023_2025_preloaded(pre_with_rtrw, exp["lazy_chunk"])
                if exp.get("lazy_chunk") is not None
                else exp["preloaded"]
            )
            res = vectorize_hotspots_from_n4_cogs(
                N4_DIR,
                preloaded=pre_in,
                **exp["params"],
            )
            if exp.get("cache_key"):
                cached_results[exp["cache_key"]] = res
        val = validate_hotspots_against_bpbd(
            res.gdf_wgs84,
            BPBD_CSV,
            admin_villages_gpkg=VILLAGES_GPKG if exp["use_villages"] else None,
            n4_detect_count_raster=detect_raster,
            metric_epsg=32748,
        )
        elapsed = round(time.perf_counter() - t0, 1)

        def _pct(v: float | None) -> str:
            return f"{v * 100:5.1f}%" if v is not None else "   N/A"

        print(
            f"{exp['name']:40s} | {res.kept_polygon_count:5d} | "
            f"{val.settlement_mixed_polygons:5d} | {val.cropland_polygons:4d} | "
            f"{res.total_area_ha:8.1f} | {_pct(val.recall_precise):>6s} | "
            f"{_pct(val.recall_sar_detectable):>6s} | {_pct(val.precision_settlement_mixed):>6s} | "
            f"{_pct(val.f1_settlement_mixed):>6s} | {_pct(val.cropland_fpr):>6s} | "
            f"{elapsed:5.1f} | {val.recommended_methodology_version:>12s}",
            flush=True,
        )
        results.append(
            {
                "name": exp["name"],
                "elapsed_sec": elapsed,
                "use_official_village_polygons": exp["use_villages"],
                "params": exp["params"],
                "vectorize_stats": {
                    "candidate_pixel_count": res.candidate_pixel_count,
                    "raw_polygon_count": res.raw_polygon_count,
                    "kept_polygon_count": res.kept_polygon_count,
                    "total_area_ha": res.total_area_ha,
                    "rtrw_mask_applied": res.rtrw_mask_applied,
                    "e3_guard_dropped_count": res.e3_guard_dropped_count,
                },
                "validation": val.to_dict(),
            }
        )
        del res, pre_in
        gc.collect()

    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    report_payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "n4_dir": str(N4_DIR.relative_to(REPO_ROOT)),
        "n2_dir": str(N2_DIR.relative_to(REPO_ROOT)),
        "rtrw_gpkg": str(RTRW_GPKG.relative_to(REPO_ROOT)),
        "villages_gpkg": str(VILLAGES_GPKG.relative_to(REPO_ROOT)),
        "bpbd_csv": str(BPBD_CSV.relative_to(REPO_ROOT)),
        "strict_recall_buffers_m": {"exact_street": 100.0, "approximate": 250.0},
        "experiments": results,
    }
    OUT_REPORT.write_text(json.dumps(report_payload, indent=2) + "\n", encoding="utf-8")
    print(f"\n[3/3] Saved calibration report: {OUT_REPORT} (total {time.perf_counter() - t_start:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
