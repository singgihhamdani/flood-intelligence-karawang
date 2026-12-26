"""Run local N5 hotspot vectorization (adaptive MMU) & BPBD D-10 validation from N4 10 m COGs.

Produces:
  - data/inbox/fip_n5_hotspots_v1/inundation_hotspot_candidates.geojson
  - data/inbox/fip_n5_hotspots_v1/validation_summary.json
  - data/inbox/fip_n5_hotspots_v1/manifest.json (with final SHA-256)

Usage:
    uv run --project services/api python scripts/data/run_local_n5_v1.py
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.geoprocessing.gee.collections import (
    COPERNICUS_GLO30,
    JRC_GSW,
    MERIT_HYDRO,
    SENTINEL1_GRD,
    WORLDCOVER_V200,
)
from app.geoprocessing.gee.hotspot_vectorize import (
    validate_hotspots_against_bpbd,
    vectorize_hotspots_from_n4_cogs,
)
from app.geoprocessing.gee.manifest import (
    ExportManifest,
    ManifestArtifact,
    ManifestSourceCollection,
    load_manifest,
    sha256_file,
    write_manifest,
)

DEFAULT_N4_DIR = REPO_ROOT / "data" / "inbox" / "fip_n4_s1_archive_v1"
DEFAULT_N2_DIR = REPO_ROOT / "data" / "inbox" / "fip_n2_dem_fabdem"
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "inbox" / "fip_n5_hotspots_v1"
DEFAULT_BPBD_CSV = (
    REPO_ROOT / "data" / "inbox" / "d10_bpbd_flood_events" / "karawang_bpbd_flood_events.csv"
)
DEFAULT_RTRW_GPKG = (
    REPO_ROOT
    / "data"
    / "inbox"
    / "d14_d15_rtrw_land_context"
    / "karawang_rtrw2025_land_context.gpkg"
)
DEFAULT_VILLAGES_GPKG = (
    REPO_ROOT / "data" / "inbox" / "d01_pemda_boundaries" / "karawang_admin_ajudikasi.gpkg"
)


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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Local N5 hotspot vectorization (adaptive MMU) & BPBD D-10 validation."
    )
    parser.add_argument("--n4-dir", type=Path, default=DEFAULT_N4_DIR)
    parser.add_argument("--n2-dir", type=Path, default=DEFAULT_N2_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--bpbd-csv", type=Path, default=DEFAULT_BPBD_CSV)
    parser.add_argument("--rtrw-gpkg", type=Path, default=DEFAULT_RTRW_GPKG)
    parser.add_argument("--no-rtrw", action="store_true")
    parser.add_argument("--villages-gpkg", type=Path, default=DEFAULT_VILLAGES_GPKG)
    parser.add_argument("--min-detections", type=int, default=4)
    parser.add_argument("--min-detections-settlement", type=int, default=None)
    parser.add_argument("--min-detections-cropland", type=int, default=10)
    parser.add_argument("--min-frequency", type=float, default=0.05)
    parser.add_argument("--min-freq-settlement", type=float, default=0.012)
    parser.add_argument("--min-freq-cropland", type=float, default=0.025)
    parser.add_argument("--min-freq-cropland-river", type=float, default=0.070)
    parser.add_argument("--min-freq-cropland-midfield", type=float, default=0.100)
    parser.add_argument("--min-freq-other", type=float, default=0.018)
    parser.add_argument("--min-obs", type=int, default=10)
    parser.add_argument("--mmu-settlement-m2", type=float, default=1500.0)
    parser.add_argument("--mmu-cropland-m2", type=float, default=10000.0)
    parser.add_argument(
        "--floodplain-corridor", action=argparse.BooleanOptionalAction, default=True
    )
    parser.add_argument("--peri-urban-buffer-m", type=float, default=100.0)
    parser.add_argument("--peri-urban-max-hand", type=float, default=3.5)
    parser.add_argument("--peri-urban-max-dist-river", type=float, default=200.0)
    parser.add_argument("--river-corridor-max-hand", type=float, default=2.0)
    parser.add_argument("--river-corridor-max-dist-river", type=float, default=120.0)
    parser.add_argument("--e3-guard", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--e3-cropland-max-hand", type=float, default=2.5)
    parser.add_argument("--e3-cropland-max-dist-river", type=float, default=400.0)
    parser.add_argument("--e3-cropland-extreme-freq", type=float, default=None)
    parser.add_argument("--simplify-m", type=float, default=5.0)
    args = parser.parse_args()

    n4_dir = args.n4_dir.resolve()
    n2_dir = args.n2_dir.resolve()
    out_dir = args.out_dir.resolve()
    bpbd_csv = args.bpbd_csv.resolve()
    rtrw_gpkg = None if args.no_rtrw else (args.rtrw_gpkg.resolve() if args.rtrw_gpkg.is_file() else None)
    villages_gpkg = args.villages_gpkg.resolve() if args.villages_gpkg.is_file() else None

    n4_params: dict[str, object] = {}
    n4_mf = n4_dir / "manifest.json"
    if n4_mf.is_file():
        n4_params = dict(load_manifest(n4_mf).parameters)

    vector_scale_m = float(n4_params.get("export_scale_m") or 10.0)  # type: ignore[arg-type]

    t0 = time.perf_counter()
    print(
        f"[1/3] Vectorizing N4 ({n4_dir.name}, {vector_scale_m:.0f} m) | "
        f"sett>={args.min_freq_settlement}, crop>={args.min_freq_cropland}, "
        f"rtrw={'yes' if rtrw_gpkg else 'no'}, e3_guard={args.e3_guard}, "
        f"simplify={args.simplify_m}m ..."
    )
    res = vectorize_hotspots_from_n4_cogs(
        n4_dir,
        n2_dir=n2_dir if n2_dir.is_dir() else None,
        rtrw_gpkg=rtrw_gpkg,
        min_detections=args.min_detections,
        min_detections_settlement=args.min_detections_settlement,
        min_detections_cropland=args.min_detections_cropland,
        min_frequency=args.min_frequency,
        min_freq_settlement=args.min_freq_settlement,
        min_freq_cropland=args.min_freq_cropland,
        min_freq_cropland_river=args.min_freq_cropland_river,
        min_freq_cropland_midfield=args.min_freq_cropland_midfield,
        min_freq_other=args.min_freq_other,
        min_obs=args.min_obs,
        adaptive_mmu=True,
        mmu_settlement_m2=args.mmu_settlement_m2,
        mmu_cropland_m2=args.mmu_cropland_m2,
        rtrw_builtup_promote_other=False,
        apply_floodplain_corridor_mask=args.floodplain_corridor,
        peri_urban_buffer_m=args.peri_urban_buffer_m,
        peri_urban_max_hand_m=args.peri_urban_max_hand,
        peri_urban_max_dist_river_m=args.peri_urban_max_dist_river,
        river_corridor_max_hand_m=args.river_corridor_max_hand,
        river_corridor_max_dist_river_m=args.river_corridor_max_dist_river,
        apply_e3_physical_guard=args.e3_guard,
        e3_cropland_max_hand_m=args.e3_cropland_max_hand,
        e3_cropland_max_dist_river_m=args.e3_cropland_max_dist_river,
        e3_cropland_extreme_freq=args.e3_cropland_extreme_freq,
        simplify_tolerance_m=args.simplify_m,
    )
    print(
        f"  Done in {time.perf_counter() - t0:.1f}s | pixels={res.candidate_pixel_count:,} | "
        f"raw_polys={res.raw_polygon_count:,} | kept_polys={res.kept_polygon_count:,} | "
        f"e3_dropped={res.e3_guard_dropped_count:,} | "
        f"total_area={res.total_area_ha:,.2f} ha | n2={res.used_n2_rasters}"
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    geojson_path = out_dir / "inundation_hotspot_candidates.geojson"
    res.gdf_wgs84.to_file(geojson_path, driver="GeoJSON")
    file_sha = sha256_file(geojson_path)
    file_size = geojson_path.stat().st_size
    print(f"  GeoJSON saved: {geojson_path.name} ({file_size / (1024 * 1024):.2f} MB)")

    print("[2/3] Running quantitative validation against official BPBD D-10 ...")
    detect_raster = n4_dir / f"s1_detect_count_{round(vector_scale_m)}m_32748.tif"
    val = validate_hotspots_against_bpbd(
        res.gdf_wgs84,
        bpbd_csv,
        admin_villages_gpkg=villages_gpkg,
        n4_detect_count_raster=detect_raster if detect_raster.is_file() else None,
        metric_epsg=32748,
    )
    val_dict = val.to_dict()
    val_path = out_dir / "validation_summary.json"
    val_path.write_text(json.dumps(val_dict, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(val_dict, indent=2))

    print("[3/3] Writing SHA-256 manifest.json ...")
    manifest = ExportManifest(
        dataset_id="PD-08",
        dataset_slug="karawang-inundation-hotspot-candidates",
        region_code="karawang",
        aoi_scope="detection",
        prototype_source=False,
        visibility="internal",
        data_origin="processed",
        methodology_code="inundation_hotspots",
        methodology_version=val.recommended_methodology_version,
        validation_status=val.recommended_validation_status,
        notebook_id="N5",
        notebook_path="scripts/data/run_local_n5_v1.py",
        git_commit=_git_short_sha(),
        crs_epsg=4326,
        executed_at=datetime.now(UTC).isoformat(),
        executed_by="run_local_n5_v1.py",
        source_collections=[
            ManifestSourceCollection(
                collection_id=SENTINEL1_GRD.asset_id,
                name=SENTINEL1_GRD.name,
                license=SENTINEL1_GRD.license,
                citation=SENTINEL1_GRD.citation,
                resolution_m=10.0,
            ),
            ManifestSourceCollection(
                collection_id=WORLDCOVER_V200.asset_id,
                name=WORLDCOVER_V200.name,
                license=WORLDCOVER_V200.license,
                citation=WORLDCOVER_V200.citation,
                resolution_m=10.0,
            ),
            ManifestSourceCollection(
                collection_id=JRC_GSW.asset_id,
                name=JRC_GSW.name,
                license=JRC_GSW.license,
                citation=JRC_GSW.citation,
                resolution_m=30.0,
            ),
            ManifestSourceCollection(
                collection_id=MERIT_HYDRO.asset_id,
                name=MERIT_HYDRO.name,
                license=MERIT_HYDRO.license,
                citation=MERIT_HYDRO.citation,
                resolution_m=90.0,
            ),
            ManifestSourceCollection(
                collection_id=COPERNICUS_GLO30.asset_id,
                name="FABDEM 30 m Bare-Earth DTM (CC-BY-NC-SA 4.0) / GLO-30",
                license="CC-BY-NC-SA 4.0 (Non-commercial prototype; ADR-037 sunset gate)",
                citation=COPERNICUS_GLO30.citation,
                resolution_m=30.0,
            ),
        ],
        parameters={
            **{k: v for k, v in n4_params.items() if k != "gee_task_ids"},
            "min_detections": args.min_detections,
            "min_detections_settlement": args.min_detections_settlement,
            "min_detections_cropland": args.min_detections_cropland,
            "min_frequency_ratio": args.min_frequency,
            "min_freq_settlement": args.min_freq_settlement,
            "min_freq_cropland": args.min_freq_cropland,
            "min_freq_cropland_river": args.min_freq_cropland_river,
            "min_freq_cropland_midfield": args.min_freq_cropland_midfield,
            "min_freq_other": args.min_freq_other,
            "min_observations": args.min_obs,
            "adaptive_mmu": True,
            "mmu_settlement_m2": args.mmu_settlement_m2,
            "mmu_cropland_m2": args.mmu_cropland_m2,
            "rtrw_mask_applied": res.rtrw_mask_applied,
            "rtrw_builtup_promote_other": False,
            "apply_floodplain_corridor_mask": args.floodplain_corridor,
            "peri_urban_buffer_m": args.peri_urban_buffer_m,
            "peri_urban_max_hand_m": args.peri_urban_max_hand,
            "peri_urban_max_dist_river_m": args.peri_urban_max_dist_river,
            "river_corridor_max_hand_m": args.river_corridor_max_hand,
            "river_corridor_max_dist_river_m": args.river_corridor_max_dist_river,
            "apply_e3_physical_guard": args.e3_guard,
            "e3_cropland_max_hand_m": args.e3_cropland_max_hand,
            "e3_cropland_max_dist_river_m": args.e3_cropland_max_dist_river,
            "e3_cropland_extreme_freq": args.e3_cropland_extreme_freq,
            "e3_guard_dropped_count": res.e3_guard_dropped_count,
            "simplify_tolerance_m": args.simplify_m,
            "vector_scale_m": vector_scale_m,
            "processing_crs": "EPSG:32748",
            "processing_mode": "local_cog_vectorize_10m_calibrated_context_adaptive",
            "used_n2_rasters": res.used_n2_rasters,
            "kept_polygon_count": res.kept_polygon_count,
            "total_area_ha": res.total_area_ha,
            "validation_summary": val_dict,
        },
        artifacts=[
            ManifestArtifact(
                filename="inundation_hotspot_candidates.geojson",
                asset_type="geojson",
                crs_epsg=4326,
                sha256=file_sha,
                size_bytes=file_size,
                resolution_m=vector_scale_m,
                notes=(
                    "Poligon kandidat titik rawan genangan dari Sentinel-1 Dual-Pol VV+VH 10 m "
                    "(arsip penuh 2017-2025, MMU adaptif 1.500 m² permukiman / 5.000 m² sawah) "
                    "diperkaya E3 FABDEM & divalidasi terhadap BPBD D-10."
                ),
            )
        ],
        limitations=(
            "Poligon kandidat bersumber dari deteksi anomali Sentinel-1 Dual-Pol VV+VH 10 m "
            "(2017-2025) yang dievaluasi terhadap arsip BPBD D-10. Genangan drainase singkat "
            "atau kawasan urban sangat padat tetap membutuhkan verifikasi lapangan (E2)."
        ),
    )
    write_manifest(manifest, out_dir / "manifest.json")
    print(f"[OK] Manifest written: {out_dir / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
