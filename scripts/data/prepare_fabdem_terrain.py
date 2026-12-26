"""Convert local FABDEM bare-earth DTM (fathomdem.tif) into validated N2 COGs & manifest.

Reprojects and clips `data/data/1_Peta_Bahaya/fathomdem.tif` (EPSG:3395, float32, 30 m)
onto the exact Karawang detection grid (EPSG:32748, 30 m), generates local Horn 3x3
slope, hillshade, 500 m circular local relative elevation, and Euclidean distance to
official RBI/DPUPR rivers (`data/inbox/d09_pemda_hydrology/karawang_rivers_rbi_dpupr.gpkg`),
copies HAND MERIT Hydro 90 m into the bundle, and writes a SHA-256 `manifest.json`.

License note: FABDEM is CC-BY-NC-SA 4.0 (non-commercial) and MERIT Hydro is CC-BY-NC 4.0.
Both are permitted for the non-commercial prototype and subject to the ADR-037 sunset gate
requiring official BIG DEMNAS Float32 prior to commercial/production handover.

Usage:
    uv run --project services/api python scripts/data/prepare_fabdem_terrain.py
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.geoprocessing.gee.manifest import sha256_file
from app.geoprocessing.raster.cog import validate_cog, write_cog
from app.geoprocessing.raster.terrain import (
    generate_distance_to_river_cog,
    generate_terrain_derivatives_from_dem,
)

DEFAULT_SOURCE_DEM = REPO_ROOT / "data" / "data" / "1_Peta_Bahaya" / "fathomdem.tif"
DEFAULT_REF_N2_DIR = REPO_ROOT / "data" / "inbox" / "fip_n2_dem_terrain"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "inbox" / "fip_n2_dem_fabdem"
DEFAULT_RIVERS_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d09_pemda_hydrology" / "karawang_rivers_rbi_dpupr.gpkg"
)
FALLBACK_RIVERS_GPKG = (
    REPO_ROOT / "data" / "inbox" / "pd09_osm_rivers" / "karawang_rivers_osm.gpkg"
)

NODATA_F32 = -9999.0


def _git_short_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_ROOT),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _reproject_fabdem_to_detection_grid(
    source_dem: Path,
    reference_dem: Path,
    output_dem: Path,
) -> dict[str, Any]:
    """Warp FABDEM (EPSG:3395) onto the exact Karawang detection grid (EPSG:32748, 30 m)."""
    with rasterio.open(reference_dem) as ref:
        dst_crs = ref.crs
        dst_transform = ref.transform
        dst_width = ref.width
        dst_height = ref.height
        ref_arr = ref.read(1).astype(np.float32)
        ref_nodata = ref.nodata
        if ref_nodata is not None:
            ref_valid = np.isfinite(ref_arr) & (ref_arr != ref_nodata)
        else:
            ref_valid = np.isfinite(ref_arr)

    dst_arr = np.full((dst_height, dst_width), NODATA_F32, dtype=np.float32)

    with rasterio.open(source_dem) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=dst_arr,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            dst_nodata=NODATA_F32,
            resampling=Resampling.bilinear,
        )

    # Preserve exact detection AOI footprint from reference N2 grid.
    dst_arr = np.where(ref_valid & np.isfinite(dst_arr) & (dst_arr != NODATA_F32), dst_arr, NODATA_F32)
    dst_arr = dst_arr.astype(np.float32)

    validation = write_cog(
        dst_arr,
        output_path=output_dem,
        transform=dst_transform,
        crs=dst_crs,
        nodata=NODATA_F32,
        band_description="dem_m",
        overview_resampling="average",
    )
    if not validation.is_valid:
        raise RuntimeError(f"FABDEM COG validation failed: {validation.errors}")

    valid_mask = dst_arr != NODATA_F32
    valid_vals = dst_arr[valid_mask]
    ref_vals = ref_arr[ref_valid]
    both_valid = valid_mask & ref_valid
    diff_vals = dst_arr[both_valid] - ref_arr[both_valid]

    return {
        "width": dst_width,
        "height": dst_height,
        "crs_epsg": validation.crs_epsg or 32748,
        "valid_pixel_ratio": round(float(np.mean(valid_mask)), 4),
        "fabdem_min_m": round(float(np.min(valid_vals)), 3),
        "fabdem_p05_m": round(float(np.percentile(valid_vals, 5)), 3),
        "fabdem_median_m": round(float(np.median(valid_vals)), 3),
        "fabdem_p95_m": round(float(np.percentile(valid_vals, 95)), 3),
        "fabdem_max_m": round(float(np.max(valid_vals)), 3),
        "glo30_median_m": round(float(np.median(ref_vals)), 3),
        "diff_fabdem_minus_glo30_median_m": round(float(np.median(diff_vals)), 3),
        "diff_fabdem_minus_glo30_mean_m": round(float(np.mean(diff_vals)), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert FABDEM fathomdem.tif into validated N2 COGs & manifest."
    )
    parser.add_argument("--source-dem", type=Path, default=DEFAULT_SOURCE_DEM)
    parser.add_argument("--ref-n2-dir", type=Path, default=DEFAULT_REF_N2_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--rivers-gpkg", type=Path, default=DEFAULT_RIVERS_GPKG)
    args = parser.parse_args()

    source_dem = args.source_dem.resolve()
    ref_n2_dir = args.ref_n2_dir.resolve()
    output_dir = args.output_dir.resolve()
    ref_dem = ref_n2_dir / "dem_glo30_detection_30m_32748.tif"
    ref_hand = ref_n2_dir / "hand_merit_detection_90m_32748.tif"

    if not source_dem.is_file():
        print(f"ERROR: Source FABDEM not found: {source_dem}", file=sys.stderr)
        return 1
    if not ref_dem.is_file():
        print(f"ERROR: Reference GLO-30 DEM not found: {ref_dem}", file=sys.stderr)
        return 1

    rivers_gpkg = args.rivers_gpkg.resolve()
    rivers_source_label = "RBI 25K / DPUPR Karawang (D-09)"
    if not rivers_gpkg.is_file():
        rivers_gpkg = FALLBACK_RIVERS_GPKG.resolve()
        rivers_source_label = "OSM PD-09"
    if not rivers_gpkg.is_file():
        print(f"ERROR: Rivers GPKG not found: {rivers_gpkg}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    fabdem_cog = output_dir / "dem_fabdem_detection_30m_32748.tif"

    print(f"[1/4] Reprojecting & clipping FABDEM ({source_dem.name}) -> {fabdem_cog.name} ...")
    dem_stats = _reproject_fabdem_to_detection_grid(source_dem, ref_dem, fabdem_cog)
    print(
        f"  FABDEM COG valid ({dem_stats['width']}x{dem_stats['height']}, "
        f"valid={dem_stats['valid_pixel_ratio']*100:.1f}%, "
        f"min={dem_stats['fabdem_min_m']} m, median={dem_stats['fabdem_median_m']} m, "
        f"max={dem_stats['fabdem_max_m']} m; "
        f"mean(FABDEM - GLO30)={dem_stats['diff_fabdem_minus_glo30_mean_m']} m)"
    )

    print("[2/4] Computing Horn 3x3 slope, hillshade, and 500 m local relative elevation ...")
    slope_path = output_dir / "slope_deg_detection_30m_32748.tif"
    hillshade_path = output_dir / "hillshade_detection_30m_32748.tif"
    local_rel_path = output_dir / "local_rel_elev_detection_30m_32748.tif"
    derivs = generate_terrain_derivatives_from_dem(
        fabdem_cog,
        slope_path=slope_path,
        hillshade_path=hillshade_path,
        local_rel_elev_path=local_rel_path,
        local_relief_radius_m=500.0,
    )
    for key, summary in derivs.items():
        if not summary.validation.is_valid:
            raise RuntimeError(f"COG validation failed for {key}: {summary.validation.errors}")
        print(
            f"  {summary.output_path.name}: valid={summary.valid_pixel_ratio*100:.1f}%, "
            f"min={summary.min_value}, median={summary.median_value}, max={summary.max_value}"
        )

    print(f"[3/4] Computing Euclidean distance to rivers ({rivers_source_label}) ...")
    dist_path = output_dir / "dist_river_detection_30m_32748.tif"
    dist_summary = generate_distance_to_river_cog(
        fabdem_cog,
        rivers_gpkg,
        output_path=dist_path,
    )
    if not dist_summary.validation.is_valid:
        raise RuntimeError(f"COG validation failed for dist_river: {dist_summary.validation.errors}")
    print(
        f"  {dist_path.name}: valid={dist_summary.valid_pixel_ratio*100:.1f}%, "
        f"min={dist_summary.min_value} m, median={dist_summary.median_value} m, "
        f"max={dist_summary.max_value} m"
    )

    print("[4/4] Packaging HAND MERIT Hydro & writing SHA-256 manifest.json ...")
    artifacts: list[dict[str, Any]] = [
        {
            "filename": fabdem_cog.name,
            "asset_type": "cog",
            "crs_epsg": 32748,
            "sha256": sha256_file(fabdem_cog),
            "size_bytes": fabdem_cog.stat().st_size,
            "band_names": ["dem_m"],
            "nodata": NODATA_F32,
            "resolution_m": 30.0,
            "notes": (
                "FABDEM bare-earth DTM 30 m wilayah deteksi Karawang (EPSG:32748, float32). "
                "Konversi dari fathomdem.tif (EPSG:3395) dengan resampling bilinear; "
                "bangunan & kanopi pohon telah dihilangkan (University of Bristol / Fathom)."
            ),
        },
        {
            "filename": derivs["slope"].output_path.name,
            "asset_type": "cog",
            "crs_epsg": 32748,
            "sha256": sha256_file(derivs["slope"].output_path),
            "size_bytes": derivs["slope"].output_path.stat().st_size,
            "band_names": ["slope_deg"],
            "nodata": NODATA_F32,
            "resolution_m": 30.0,
            "notes": (
                "Kemiringan lereng dalam derajat dari FABDEM bare-earth DTM (30 m, EPSG:32748). "
                "Dihitung lokal (Horn 3x3) via app.geoprocessing.raster.terrain."
            ),
        },
        {
            "filename": derivs["hillshade"].output_path.name,
            "asset_type": "cog",
            "crs_epsg": 32748,
            "sha256": sha256_file(derivs["hillshade"].output_path),
            "size_bytes": derivs["hillshade"].output_path.stat().st_size,
            "band_names": ["hillshade"],
            "nodata": 0.0,
            "resolution_m": 30.0,
            "notes": (
                "Hillshade bare-earth untuk visualisasi relief (uint8, 30 m, EPSG:32748). "
                "Dihitung lokal dari FABDEM via app.geoprocessing.raster.terrain."
            ),
        },
        {
            "filename": derivs["local_rel_elev"].output_path.name,
            "asset_type": "cog",
            "crs_epsg": 32748,
            "sha256": sha256_file(derivs["local_rel_elev"].output_path),
            "size_bytes": derivs["local_rel_elev"].output_path.stat().st_size,
            "band_names": ["local_rel_elev_m"],
            "nodata": NODATA_F32,
            "resolution_m": 30.0,
            "notes": (
                "Elevasi relatif lokal bare-earth (FABDEM - rata-rata radius 500 m; "
                "negatif = cekungan, 30 m, EPSG:32748)."
            ),
        },
        {
            "filename": dist_path.name,
            "asset_type": "cog",
            "crs_epsg": 32748,
            "sha256": sha256_file(dist_path),
            "size_bytes": dist_path.stat().st_size,
            "band_names": ["dist_river_m"],
            "nodata": NODATA_F32,
            "resolution_m": 30.0,
            "notes": (
                f"Jarak Euclidean ke jaringan sungai & saluran {rivers_source_label} "
                "(meter, 30 m, EPSG:32748) untuk indikator fisik E3."
            ),
        },
    ]

    if ref_hand.is_file():
        hand_dest = output_dir / ref_hand.name
        shutil.copy2(ref_hand, hand_dest)
        hand_val = validate_cog(hand_dest)
        if not hand_val.is_valid:
            raise RuntimeError(f"Copied HAND COG invalid: {hand_val.errors}")
        artifacts.append(
            {
                "filename": hand_dest.name,
                "asset_type": "cog",
                "crs_epsg": 32748,
                "sha256": sha256_file(hand_dest),
                "size_bytes": hand_dest.stat().st_size,
                "band_names": ["hand_m"],
                "nodata": NODATA_F32,
                "resolution_m": 90.0,
                "notes": (
                    "HAND MERIT Hydro v1.0.1 (resolusi asli ~90 m, lisensi non-komersial "
                    "CC-BY-NC 4.0; indikator konteks fisik E3)."
                ),
            }
        )

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "dataset_id": "PD-03-04",
        "dataset_slug": "karawang-dem-glo30-and-hand-merit",
        "region_code": "karawang",
        "aoi_scope": "hydro",
        "prototype_source": True,
        "visibility": "internal",
        "data_origin": "processed",
        "methodology_code": "terrain_and_hand",
        "methodology_version": "v0.2-fabdem",
        "validation_status": "unvalidated",
        "notebook_id": "N2",
        "notebook_path": "scripts/data/prepare_fabdem_terrain.py",
        "git_commit": _git_short_sha(),
        "crs_epsg": 32748,
        "executed_at": datetime.now(UTC).isoformat(),
        "executed_by": "prepare_fabdem_terrain.py",
        "period_start": None,
        "period_end": None,
        "aggregation_tz": None,
        "source_collections": [
            {
                "collection_id": "FABDEM/v1-2",
                "name": "FABDEM (Forest And Buildings removed Copernicus DEM, 30 m Bare-Earth DTM)",
                "license": "CC-BY-NC-SA 4.0 (Non-Commercial — prototype only; ADR-037 sunset gate)",
                "citation": (
                    "Hawker, L. et al. (2022). A 30 m global map of elevation with forests "
                    "and buildings removed. Environmental Research Letters, 17(2), 024016."
                ),
                "date_range": None,
                "resolution_m": 30.0,
                "notes": (
                    "Bare-earth DTM 30 m (float32, kanopi & bangunan dihilangkan dari GLO-30). "
                    "Lebih akurat dari GLO-30 DSM untuk dataran banjir aluvial Karawang; "
                    "wajib diganti DEMNAS resmi BIG Float32 sebelum komersialisasi/serah terima."
                ),
            },
            {
                "collection_id": "MERIT/Hydro/v1_0_1",
                "name": "MERIT Hydro v1.0.1 (HAND band: hnd)",
                "license": "CC-BY-NC 4.0 / ODbL 1.0 (Non-commercial — ADR-037 sunset gate)",
                "citation": (
                    "Yamazaki, D. et al. (2019). MERIT Hydro: A high-resolution global "
                    "hydrography map. Water Resources Research, 55, 5053-5073."
                ),
                "date_range": None,
                "resolution_m": 90.0,
                "notes": "Resolusi ±90 m; hanya digunakan sebagai indikator konteks fisik E3.",
            },
        ],
        "parameters": {
            "dem_source": "FABDEM",
            "source_file": str(source_dem.relative_to(REPO_ROOT)).replace("\\", "/"),
            "dem_scale_m": 30,
            "hand_scale_m": 90,
            "local_relief_radius_m": 500,
            "target_crs": "EPSG:32748",
            "rivers_source": rivers_source_label,
            "dem_stats": dem_stats,
        },
        "artifacts": artifacts,
        "limitations": (
            "FABDEM adalah bare-earth DTM 30 m (float32, CC-BY-NC-SA 4.0 non-komersial) yang "
            "menghilangkan bias kanopi dan bangunan dari Copernicus GLO-30, namun resolusi "
            "horizontalnya masih 30 m sehingga tanggul saluran irigasi sempit dan drainase mikro "
            "belum tergambar rinci. Sesuai ADR-037, FABDEM dan HAND MERIT Hydro (~90 m, CC-BY-NC) "
            "hanya untuk prototipe non-komersial dan wajib diganti DEMNAS resmi BIG (±8 m Float32) "
            "sebelum serah terima produksi atau penggunaan komersial."
        ),
    }

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Manifest written: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
