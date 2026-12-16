"""Compute local COG terrain derivatives (slope, hillshade, local_rel_elev) from N2 DEM.

Usage:
    uv run --project services/api python scripts/data/compute_n2_derivatives.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.geoprocessing.gee.manifest import load_manifest, sha256_file, write_manifest
from app.geoprocessing.raster.cog import validate_cog
from app.geoprocessing.raster.terrain import generate_terrain_derivatives_from_dem


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate validated slope, hillshade, and local relative elevation COGs from N2 DEM."
    )
    parser.add_argument(
        "--folder",
        type=Path,
        default=Path("data/inbox/fip_n2_dem_terrain"),
        help="N2 folder containing dem_glo30_detection_30m_32748.tif and manifest.json",
    )
    parser.add_argument("--radius-m", type=float, default=500.0)
    args = parser.parse_args()

    folder: Path = args.folder
    dem_path = folder / "dem_glo30_detection_30m_32748.tif"
    if not dem_path.is_file():
        raise FileNotFoundError(f"DEM file not found: {dem_path}")

    print(f"[N2] Computing local terrain COG derivatives from {dem_path}...", flush=True)
    summaries = generate_terrain_derivatives_from_dem(
        dem_path,
        slope_path=folder / "slope_deg_detection_30m_32748.tif",
        hillshade_path=folder / "hillshade_detection_30m_32748.tif",
        local_rel_elev_path=folder / "local_rel_elev_detection_30m_32748.tif",
        local_relief_radius_m=args.radius_m,
    )

    for key, summary in summaries.items():
        print(
            f"  [OK] {key:14s}: {summary.output_path.name} "
            f"(COG={summary.validation.is_valid}, EPSG:{summary.validation.crs_epsg}, "
            f"valid={summary.valid_pixel_ratio * 100:.1f}%, "
            f"min={summary.min_value}, median={summary.median_value}, max={summary.max_value})",
            flush=True,
        )

    # Update manifest.json with exact checksums for every present file and record local computation note
    manifest_path = folder / "manifest.json"
    if manifest_path.is_file():
        manifest = load_manifest(manifest_path)
        local_computed = {
            "slope_deg_detection_30m_32748.tif",
            "hillshade_detection_30m_32748.tif",
            "local_rel_elev_detection_30m_32748.tif",
        }
        updated_artifacts = []
        missing_files: list[str] = []

        for art in manifest.artifacts:
            art_path = folder / art.filename
            if art_path.is_file():
                cog_res = validate_cog(art_path)
                note = art.notes
                if art.filename in local_computed and "local Horn/FFT" not in note:
                    note = (
                        f"{note} Dihitung lokal (Horn 3x3 / FFT circular focal mean) "
                        f"dari dem_glo30_detection_30m_32748.tif via app.geoprocessing.raster.terrain."
                    )
                updated_artifacts.append(
                    art.model_copy(
                        update={
                            "sha256": sha256_file(art_path),
                            "size_bytes": art_path.stat().st_size,
                            "notes": note,
                        }
                    )
                )
                print(
                    f"  [MANIFEST] {art.filename}: COG={cog_res.is_valid}, "
                    f"{art_path.stat().st_size / (1024 * 1024):.2f} MB",
                    flush=True,
                )
            else:
                missing_files.append(art.filename)
                updated_artifacts.append(art)

        params = dict(manifest.parameters)
        params["local_derivatives_computed"] = sorted(local_computed)
        updated = manifest.model_copy(update={"artifacts": updated_artifacts, "parameters": params})
        write_manifest(updated, manifest_path)
        if missing_files:
            print(f"  [INFO] Still pending download from Drive: {missing_files}", flush=True)
        else:
            print("  [OK] All N2 artifacts present, COG-validated, and checksummed!", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
