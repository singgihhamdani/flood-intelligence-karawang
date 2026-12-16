"""Compute local COG terrain derivatives (slope, hillshade, local_rel_elev) from N2 DEM.

Usage:
    uv run --project services/api python scripts/data/compute_n2_derivatives.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.geoprocessing.gee.manifest import (
    ManifestArtifact,
    load_manifest,
    sha256_file,
    write_manifest,
)
from app.geoprocessing.raster.cog import validate_cog
from app.geoprocessing.raster.terrain import (
    generate_distance_to_river_cog,
    generate_terrain_derivatives_from_dem,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate validated slope, hillshade, local relative elevation, and "
            "distance-to-river COGs from N2 DEM and PD-09 OSM rivers."
        )
    )
    parser.add_argument(
        "--folder",
        type=Path,
        default=Path("data/inbox/fip_n2_dem_terrain"),
        help="N2 folder containing dem_glo30_detection_30m_32748.tif and manifest.json",
    )
    parser.add_argument(
        "--rivers-gpkg",
        type=Path,
        default=Path("data/inbox/pd09_osm_rivers/karawang_osm_rivers.gpkg"),
        help="PD-09 OSM rivers GeoPackage used to compute distance_to_river_m COG",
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

    dist_river_filename = "dist_river_detection_30m_32748.tif"
    dist_river_path = folder / dist_river_filename
    if args.rivers_gpkg.is_file():
        print(
            f"[N2] Computing distance-to-river COG (30 m, EPSG:32748) from {args.rivers_gpkg}...",
            flush=True,
        )
        summaries["dist_river"] = generate_distance_to_river_cog(
            dem_path,
            args.rivers_gpkg,
            output_path=dist_river_path,
            rivers_layer="rivers",
        )
    else:
        print(f"  [WARN] Rivers file not found at {args.rivers_gpkg}; skipping dist_river COG.")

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
            dist_river_filename,
        }
        updated_artifacts = []
        seen_names: set[str] = set()
        missing_files: list[str] = []

        for art in manifest.artifacts:
            seen_names.add(art.filename)
            art_path = folder / art.filename
            if art_path.is_file():
                cog_res = validate_cog(art_path)
                note = art.notes
                if (
                    art.filename in local_computed
                    and "app.geoprocessing.raster.terrain" not in note
                ):
                    note = (
                        f"{note} Dihitung lokal (Horn 3x3 / FFT circular focal mean) "
                        "dari dem_glo30_detection_30m_32748.tif via app.geoprocessing.raster.terrain."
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

        if dist_river_path.is_file() and dist_river_filename not in seen_names:
            cog_res = validate_cog(dist_river_path)
            updated_artifacts.append(
                ManifestArtifact(
                    filename=dist_river_filename,
                    asset_type="cog",
                    crs_epsg=32748,
                    sha256=sha256_file(dist_river_path),
                    size_bytes=dist_river_path.stat().st_size,
                    band_names=["dist_river_m"],
                    nodata=-9999.0,
                    resolution_m=30.0,
                    notes=(
                        "Jarak Euclidean ke jaringan sungai & saluran OSM PD-09 (meter, 30 m, "
                        "EPSG:32748) via app.geoprocessing.raster.terrain untuk indikator fisik E3."
                    ),
                )
            )
            print(
                f"  [MANIFEST+] {dist_river_filename}: COG={cog_res.is_valid}, "
                f"{dist_river_path.stat().st_size / (1024 * 1024):.2f} MB",
                flush=True,
            )

        params = dict(manifest.parameters)
        params["local_derivatives_computed"] = sorted(
            f for f in local_computed if (folder / f).is_file()
        )
        updated = manifest.model_copy(update={"artifacts": updated_artifacts, "parameters": params})
        write_manifest(updated, manifest_path)
        if missing_files:
            print(f"  [INFO] Still pending download from Drive: {missing_files}", flush=True)
        else:
            print("  [OK] All N2 artifacts present, COG-validated, and checksummed!", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
