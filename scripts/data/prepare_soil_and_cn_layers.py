"""Build Karawang USDA Hydrologic Soil Group (HSG A-D), Ks (mm/hr), and SCS Curve Number
COGs for baseline existing land cover vs RTRW 2025 land-use change scenario.

Implements the SCS Curve Number methodology (USGS 2007; Zeng et al. 2017; HEC-RAS 2023)
using:
  - OpenLandMap USDA Soil Texture 0 cm (250 m, CC-BY-SA 4.0)
  - ESA WorldCover 10 m / 20 m existing land context (N4)
  - Official Kabupaten Karawang RTRW 2025 Pola Ruang (D-14/D-15: builtup_rtrw, KP2B, aquaculture)

Outputs `data/inbox/fip_n2b_soil_cn/`:
  - `soil_hsg_karawang_20m_32748.tif` (uint8: 1=A, 2=B, 3=C, 4=D)
  - `soil_ks_mmhr_20m_32748.tif` (float32: saturated hydraulic conductivity mm/hr)
  - `cn_baseline_existing_20m_32748.tif` (float32: SCS Curve Number AMC-II existing)
  - `cn_rtrw2025_landuse_change_20m_32748.tif` (float32: SCS Curve Number RTRW 2025 build-out)
  - `manifest.json` (SHA-256 checksums & land-use conversion summary)

Usage:
    uv run --project services/api python scripts/data/prepare_soil_and_cn_layers.py
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")

import geopandas as gpd
import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.crs import CRS
from rasterio.features import geometry_mask, rasterize
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.geoprocessing.gee.manifest import sha256_file
from app.geoprocessing.raster.cog import write_cog

DEFAULT_SOIL_TIF = (
    REPO_ROOT
    / "data"
    / "data"
    / "sol_texture.class_usda.tt_m_250m_b0..0cm_1950..2017_v0.2.tif"
)
DEFAULT_ADMIN_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d01_pemda_boundaries" / "karawang_admin_ajudikasi.gpkg"
)
DEFAULT_RTRW_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d14_d15_rtrw_land_context" / "karawang_rtrw2025_land_context.gpkg"
)
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "inbox" / "fip_n2b_soil_cn"

TARGET_EPSG = 32748
TARGET_RES_M = 20.0
AOI_BUFFER_M = 2500.0
NODATA_F32 = -9999.0
NODATA_U8 = 0

# OpenLandMap USDA texture DN -> HSG code (1=A, 2=B, 3=C, 4=D) per Zeng (2017) & HEC-RAS (2023)
USDA_TO_HSG: dict[int, int] = {
    12: 1,  # Sand -> A
    11: 1,  # Loamy sand -> A
    10: 1,  # Sandy loam / coarse -> A
    9: 2,   # Sandy loam / Silt -> B
    8: 2,   # Silt loam -> B
    7: 2,   # Loam -> B
    6: 3,   # Sandy clay loam -> C
    5: 4,   # Silty clay loam -> D
    4: 4,   # Clay loam -> D
    3: 4,   # Sandy clay -> D
    2: 4,   # Silty clay -> D
    1: 4,   # Clay -> D
}

# Saturated hydraulic conductivity Ks (mm/hr) per HSG (HEC-RAS 2023 / USDA midpoint)
HSG_TO_KS_MMHR: dict[int, float] = {
    1: 7.6,  # HSG A
    2: 5.7,  # HSG B (midpoint 3.8 - 7.6)
    3: 2.5,  # HSG C (midpoint 1.3 - 3.8)
    4: 1.3,  # HSG D
}

# SCS Curve Number (AMC-II) matrix by (land_context_class, hsg_code) per USGS (2007)
# land_context_class: 1=built-up, 2=irrigated cropland/sawah, 3=water/aquaculture, 4=other/veg
CN_TABLE: dict[tuple[int, int], float] = {
    # Urban and Built-up Land
    (1, 1): 81.0,
    (1, 2): 88.0,
    (1, 3): 91.0,
    (1, 4): 93.0,
    # Irrigated Cropland and Pasture (Sawah)
    (2, 1): 62.0,
    (2, 2): 71.0,
    (2, 3): 78.0,
    (2, 4): 81.0,
    # Water bodies & permanent aquaculture ponds
    (3, 1): 98.0,
    (3, 2): 98.0,
    (3, 3): 98.0,
    (3, 4): 98.0,
    # Mixed vegetation / dryland / other
    (4, 1): 45.0,
    (4, 2): 66.0,
    (4, 3): 77.0,
    (4, 4): 83.0,
}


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


def _resolve_land_context_tif() -> Path:
    for rel in (
        "data/inbox/fip_n4_s1_archive_v1/land_context_10m_32748.tif",
        "data/inbox/fip_n4_s1_archive/land_context_20m_32748.tif",
    ):
        cand = REPO_ROOT / rel
        if cand.is_file():
            return cand
    raise FileNotFoundError("Raster land_context N4 tidak ditemukan di data/inbox/.")


def _compute_cn_grid(
    lc: NDArray[np.uint8],
    hsg: NDArray[np.uint8],
    valid: NDArray[np.bool_],
) -> NDArray[np.float32]:
    cn = np.full(lc.shape, np.nan, dtype=np.float32)
    for (lc_code, hsg_code), cn_val in CN_TABLE.items():
        mask = valid & (lc == lc_code) & (hsg == hsg_code)
        cn[mask] = np.float32(cn_val)
    # Fallback for any valid pixel whose land_context was 0 (outside WorldCover edge)
    missing = valid & (~np.isfinite(cn))
    if np.any(missing):
        for hsg_code in (1, 2, 3, 4):
            m = missing & (hsg == hsg_code)
            cn[m] = np.float32(CN_TABLE[(4, hsg_code)])
    return cn


def _cn_to_smax_mm(cn: NDArray[np.float32]) -> NDArray[np.float32]:
    """Potential maximum soil retention S_max in mm: 25.4 * (1000 / CN - 10)."""
    safe_cn = np.clip(cn, 30.0, 99.5)
    return (25.4 * (1000.0 / safe_cn - 10.0)).astype(np.float32)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build Karawang USDA HSG, Ks, and SCS Curve Number COGs."
    )
    parser.add_argument("--soil-tif", type=Path, default=DEFAULT_SOIL_TIF)
    parser.add_argument("--admin-gpkg", type=Path, default=DEFAULT_ADMIN_GPKG)
    parser.add_argument("--rtrw-gpkg", type=Path, default=DEFAULT_RTRW_GPKG)
    parser.add_argument("--land-context-tif", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    soil_tif = args.soil_tif.resolve()
    admin_gpkg = args.admin_gpkg.resolve()
    rtrw_gpkg = args.rtrw_gpkg.resolve()
    lc_tif = (args.land_context_tif or _resolve_land_context_tif()).resolve()
    output_dir = args.output_dir.resolve()

    if not soil_tif.is_file():
        print(f"ERROR: Soil texture GeoTIFF not found: {soil_tif}", file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    dst_crs = CRS.from_epsg(TARGET_EPSG)

    print("[1/4] Building 20 m EPSG:32748 Karawang grid from D-01 boundary ...")
    adm = gpd.read_file(admin_gpkg, layer="adm2_regency").to_crs(dst_crs)
    regency_geom = adm.geometry.union_all()
    aoi_geom = regency_geom.buffer(AOI_BUFFER_M)
    minx, miny, maxx, maxy = aoi_geom.bounds

    snap = 20.0
    minx = float(np.floor(minx / snap) * snap)
    miny = float(np.floor(miny / snap) * snap)
    maxx = float(np.ceil(maxx / snap) * snap)
    maxy = float(np.ceil(maxy / snap) * snap)

    width = int(round((maxx - minx) / TARGET_RES_M))
    height = int(round((maxy - miny) / TARGET_RES_M))
    transform = Affine(TARGET_RES_M, 0.0, minx, 0.0, -TARGET_RES_M, maxy)

    aoi_mask = geometry_mask(
        [aoi_geom], out_shape=(height, width), transform=transform, invert=True, all_touched=True
    )
    regency_mask = geometry_mask(
        [regency_geom],
        out_shape=(height, width),
        transform=transform,
        invert=True,
        all_touched=True,
    )
    print(f"  Grid: {width} x {height} ({TARGET_RES_M:.0f} m) | regency px={int(regency_mask.sum()):,}")

    print("[2/4] Reprojecting OpenLandMap USDA Soil Texture -> HSG (A-D) & Ks (mm/hr) ...")
    soil_usda = np.zeros((height, width), dtype=np.uint8)
    with rasterio.open(soil_tif) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=soil_usda,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=transform,
            dst_crs=dst_crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
        )

    hsg = np.zeros((height, width), dtype=np.uint8)
    for usda_dn, hsg_code in USDA_TO_HSG.items():
        hsg[soil_usda == usda_dn] = np.uint8(hsg_code)
    # Fill tiny coastal/fringe pixels inside AOI with dominant Karawang alluvial HSG D (4)
    hsg[aoi_mask & (hsg == 0)] = np.uint8(4)
    hsg[~aoi_mask] = np.uint8(NODATA_U8)

    ks = np.full((height, width), NODATA_F32, dtype=np.float32)
    for hsg_code, ks_val in HSG_TO_KS_MMHR.items():
        ks[hsg == hsg_code] = np.float32(ks_val)

    print("[3/4] Computing SCS Curve Number (Baseline WorldCover vs RTRW 2025 Land-Use Change) ...")
    lc_existing = np.zeros((height, width), dtype=np.uint8)
    with rasterio.open(lc_tif) as src:
        reproject(
            source=rasterio.band(src, 1),
            destination=lc_existing,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=0,
            dst_transform=transform,
            dst_crs=dst_crs,
            dst_nodata=0,
            resampling=Resampling.mode,
        )

    rtrw_gdf = gpd.read_file(rtrw_gpkg, layer="land_context").to_crs(dst_crs)

    def _rasterize_zone(zone_name: str) -> NDArray[np.bool_]:
        sub = rtrw_gdf.loc[rtrw_gdf["zone_class"].astype(str) == zone_name]
        shapes = [
            (g.__geo_interface__, 1)
            for g in sub.geometry
            if g is not None and not g.is_empty
        ]
        if not shapes:
            return np.zeros((height, width), dtype=bool)
        return rasterize(
            shapes,
            out_shape=(height, width),
            transform=transform,
            fill=0,
            dtype="uint8",
            all_touched=True,
        ).astype(bool)

    rtrw_builtup = _rasterize_zone("builtup_rtrw")
    rtrw_aqua = _rasterize_zone("aquaculture")

    # Baseline existing: WorldCover land context + ensure official aquaculture ponds are class 3
    lc_base = lc_existing.copy()
    lc_base[rtrw_aqua & (lc_base != 1)] = np.uint8(3)

    # RTRW 2025 build-out scenario: non-water pixels inside builtup_rtrw convert to built-up (1)
    lc_rtrw = lc_base.copy()
    converted_mask = regency_mask & rtrw_builtup & (lc_base != 1) & (lc_base != 3)
    lc_rtrw[rtrw_builtup & (lc_base != 3)] = np.uint8(1)

    cn_base = _compute_cn_grid(lc_base, hsg, aoi_mask)
    cn_rtrw = _compute_cn_grid(lc_rtrw, hsg, aoi_mask)

    cn_base_out = np.where(aoi_mask & np.isfinite(cn_base), cn_base, np.float32(NODATA_F32)).astype(
        np.float32
    )
    cn_rtrw_out = np.where(aoi_mask & np.isfinite(cn_rtrw), cn_rtrw, np.float32(NODATA_F32)).astype(
        np.float32
    )

    # Compute exact Karawang regency quantitative land-use & soil stats
    px_area_ha = (TARGET_RES_M * TARGET_RES_M) / 10000.0
    land_nonwater = regency_mask & (lc_base != 3)
    converted_ha = round(float(converted_mask.sum()) * px_area_ha, 1)
    converted_from_crop_ha = round(float((converted_mask & (lc_base == 2)).sum()) * px_area_ha, 1)
    converted_from_other_ha = round(float((converted_mask & (lc_base == 4)).sum()) * px_area_ha, 1)
    existing_builtup_ha = round(float((regency_mask & (lc_base == 1)).sum()) * px_area_ha, 1)
    rtrw_total_builtup_ha = round(float((regency_mask & (lc_rtrw == 1)).sum()) * px_area_ha, 1)

    mean_cn_base = round(float(np.nanmean(cn_base[land_nonwater])), 2)
    mean_cn_rtrw = round(float(np.nanmean(cn_rtrw[land_nonwater])), 2)
    mean_cn_conv_before = round(float(np.nanmean(cn_base[converted_mask])), 2)
    mean_cn_conv_after = round(float(np.nanmean(cn_rtrw[converted_mask])), 2)

    smax_base_mm = _cn_to_smax_mm(cn_base)
    smax_rtrw_mm = _cn_to_smax_mm(cn_rtrw)
    mean_smax_base_mm = round(float(np.nanmean(smax_base_mm[land_nonwater])), 2)
    mean_smax_rtrw_mm = round(float(np.nanmean(smax_rtrw_mm[land_nonwater])), 2)
    conv_smax_before_mm = round(float(np.nanmean(smax_base_mm[converted_mask])), 2)
    conv_smax_after_mm = round(float(np.nanmean(smax_rtrw_mm[converted_mask])), 2)
    conv_smax_drop_pct = round(
        ((conv_smax_before_mm - conv_smax_after_mm) / max(conv_smax_before_mm, 0.1)) * 100.0, 1
    )

    hsg_reg = hsg[regency_mask]
    hsg_tot = max(int(hsg_reg.size), 1)
    hsg_pct = {
        label: round(float((hsg_reg == code).sum()) / hsg_tot * 100.0, 2)
        for code, label in ((1, "A"), (2, "B"), (3, "C"), (4, "D"))
    }

    print("[4/4] Writing validated Cloud-Optimized GeoTIFFs & manifest.json ...")
    artifacts_meta: list[dict[str, Any]] = []
    cog_specs: list[tuple[str, NDArray[Any], float | int, str, str, str]] = [
        (
            "soil_hsg_karawang_20m_32748.tif",
            hsg,
            NODATA_U8,
            "hsg_code",
            "nearest",
            "Kelompok Tanah Hidrologi USDA (1=A, 2=B, 3=C, 4=D) dari OpenLandMap 0 cm.",
        ),
        (
            "soil_ks_mmhr_20m_32748.tif",
            ks,
            NODATA_F32,
            "ks_mm_hr",
            "average",
            "Konduktivitas hidrolik jenuh tanah Ks (mm/jam) per HSG (HEC-RAS 2023).",
        ),
        (
            "cn_baseline_existing_20m_32748.tif",
            cn_base_out,
            NODATA_F32,
            "cn_baseline",
            "average",
            "SCS Curve Number (AMC-II) kondisi tutupan lahan eksisting (ESA WorldCover + USDA HSG).",
        ),
        (
            "cn_rtrw2025_landuse_change_20m_32748.tif",
            cn_rtrw_out,
            NODATA_F32,
            "cn_rtrw2025",
            "average",
            "SCS Curve Number (AMC-II) skenario alih fungsi kawasan permukiman/industri RTRW 2025.",
        ),
    ]

    for fname, arr, nodata, band_name, ov_resamp, notes in cog_specs:
        out_path = output_dir / fname
        val = write_cog(
            arr,
            output_path=out_path,
            transform=transform,
            crs=dst_crs,
            nodata=nodata,
            band_description=band_name,
            overview_resampling=ov_resamp,
        )
        if not val.is_valid:
            raise RuntimeError(f"COG validation failed for {fname}: {val.errors}")
        artifacts_meta.append(
            {
                "filename": fname,
                "asset_type": "cog",
                "crs_epsg": TARGET_EPSG,
                "sha256": sha256_file(out_path),
                "size_bytes": out_path.stat().st_size,
                "band_names": [band_name],
                "nodata": float(nodata),
                "resolution_m": TARGET_RES_M,
                "notes": notes,
            }
        )
        print(f"  [OK] {fname} ({out_path.stat().st_size / 1e6:.2f} MB)")

    landuse_change_summary: dict[str, Any] = {
        "existing_builtup_ha": existing_builtup_ha,
        "rtrw2025_builtup_ha": rtrw_total_builtup_ha,
        "converted_to_builtup_ha": converted_ha,
        "converted_from_cropland_ha": converted_from_crop_ha,
        "converted_from_other_veg_ha": converted_from_other_ha,
        "mean_cn_karawang_baseline": mean_cn_base,
        "mean_cn_karawang_rtrw2025": mean_cn_rtrw,
        "delta_cn_karawang": round(mean_cn_rtrw - mean_cn_base, 2),
        "mean_cn_converted_zone_before": mean_cn_conv_before,
        "mean_cn_converted_zone_after": mean_cn_conv_after,
        "mean_smax_karawang_baseline_mm": mean_smax_base_mm,
        "mean_smax_karawang_rtrw2025_mm": mean_smax_rtrw_mm,
        "mean_smax_converted_before_mm": conv_smax_before_mm,
        "mean_smax_converted_after_mm": conv_smax_after_mm,
        "smax_retention_drop_in_converted_zone_pct": conv_smax_drop_pct,
        "hsg_area_pct": hsg_pct,
    }

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "dataset_id": "N2B-SOIL-CN",
        "dataset_slug": "karawang-soil-usda-scs-cn",
        "region_code": "karawang",
        "aoi_scope": "detection",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "processed",
        "methodology_code": "scs_cn_infiltration",
        "methodology_version": "v1-usda-rtrw2025",
        "validation_status": "unvalidated",
        "notebook_id": "N2B",
        "notebook_path": "scripts/data/prepare_soil_and_cn_layers.py",
        "git_commit": _git_short_sha(),
        "crs_epsg": TARGET_EPSG,
        "executed_at": datetime.now(tz=UTC).isoformat(),
        "executed_by": "scripts/data/prepare_soil_and_cn_layers.py",
        "source_collections": [
            {
                "collection_id": "OpenLandMap/SOL/SOL_TEXTURE-CLASS_USDA-TT_M/v02",
                "name": "OpenLandMap USDA Soil Texture Class (0 cm, 250 m)",
                "license": "CC-BY-SA 4.0",
                "citation": "Hengl, T. (2018). Soil texture classes (USDA system) for 6 soil depths at 250 m. Zenodo 10.5281/zenodo.2525817.",
                "resolution_m": 250.0,
                "notes": "Dipetakan ke Hydrologic Soil Group (HSG A-D) & Ks per Zeng (2017) dan HEC-RAS (2023).",
            },
            {
                "collection_id": "ESA/WorldCover/v200",
                "name": "ESA WorldCover 10 m & RTRW Kabupaten Karawang 2025 (D-14/D-15)",
                "license": "CC-BY 4.0 & Internal Pemkab Karawang",
                "citation": "Zanaga et al. (2022) & Pemkab Karawang RTRW 2025 (1:50.000).",
                "resolution_m": 20.0,
                "notes": "Dasar pemetaan SCS Curve Number (USGS 2007) kondisi eksisting vs alih fungsi zona terbangun RTRW 2025.",
            },
        ],
        "parameters": {
            "target_res_m": TARGET_RES_M,
            "target_epsg": TARGET_EPSG,
            "amc_condition": "AMC-II",
            "hsg_ks_mmhr": HSG_TO_KS_MMHR,
            "landuse_change_summary": landuse_change_summary,
        },
        "artifacts": artifacts_meta,
        "limitations": (
            "Tekstur tanah global OpenLandMap beresolusi 250 m (dapat ditingkatkan ke peta tanah "
            "semi-detail 1:50.000 BBSDLP Kementan saat tersedia). Curve Number (AMC-II) mewakili "
            "kondisi kelembapan tanah rata-rata untuk perbandingan relatif antar-skenario tutupan lahan."
        ),
    }

    mf_path = output_dir / "manifest.json"
    mf_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("\n=== SOIL HSG & SCS CURVE NUMBER SUMMARY ===")
    print(json.dumps(landuse_change_summary, indent=2))
    print(f"[DONE] Manifest: {mf_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
