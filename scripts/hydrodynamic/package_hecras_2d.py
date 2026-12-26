"""Package official HEC-RAS 2D (or ANUGA/other) GeoTIFF flood rasters into FIP Tier C manifest.

Allows BBWS Citarum or hydraulic consultant GeoTIFF deliverables (Max Depth, optional Max Velocity,
optional time-step depth frames) in any CRS to be converted into strict `rio-cogeo` Float32 COGs
in EPSG:32748 with SHA-256 digests and an engine-agnostic `manifest.json` ready for:

  docker compose exec -T api python -m app.cli import-scenario --manifest <out_dir>/manifest.json
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
API_ROOT = REPO_ROOT / "services" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.geoprocessing.hydrodynamic.contract import (
    HydrodynamicScenarioManifest,
    ScenarioFrameArtifact,
    write_scenario_manifest,
)
from app.geoprocessing.hydrodynamic.converter import (
    convert_geotiff_to_scenario_cog,
    sha256_file,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Package HEC-RAS 2D / external 2D flood GeoTIFFs into a FIP scenario manifest."
    )
    parser.add_argument("--slug", required=True, help="Unique slug (e.g. citarum-hecras-q25-bbws)")
    parser.add_argument("--title", required=True, help="Human-readable scenario title")
    parser.add_argument("--depth-max", required=True, type=Path, help="Input max depth GeoTIFF (m)")
    parser.add_argument("--velocity-max", type=Path, default=None, help="Optional max velocity GeoTIFF (m/s)")
    parser.add_argument(
        "--frame-dir",
        type=Path,
        default=None,
        help="Optional directory of sorted time-step depth GeoTIFFs (*.tif)",
    )
    parser.add_argument(
        "--engine",
        choices=["hec_ras_2d", "sfincs", "anuga", "other"],
        default="hec_ras_2d",
    )
    parser.add_argument("--engine-version", default="HEC-RAS 6.x 2D")
    parser.add_argument(
        "--category",
        choices=[
            "historical_event",
            "design_return_period",
            "compound_flooding",
            "intervention_test",
            "exploratory_prototype",
        ],
        default="design_return_period",
    )
    parser.add_argument(
        "--calibration-status",
        choices=["uncalibrated", "partially_calibrated", "calibrated_validated"],
        default="uncalibrated",
    )
    parser.add_argument("--operational", action="store_true")
    parser.add_argument("--sim-start", default="2023-02-23T00:00:00+00:00")
    parser.add_argument("--timestep-seconds", type=int, default=3600)
    parser.add_argument("--provider", default="BBWS Citarum / Konsultan Hidraulika (HEC-RAS 2D)")
    parser.add_argument("--assumptions", default="Hasil pemodelan hidrodinamika 2D HEC-RAS eksternal yang distandardisasi ke Float32 COG EPSG:32748.")
    parser.add_argument("--limitations", default="Tunduk pada batasan kalibrasi dan asumsi batas debit dari laporan teknis sumber.")
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    depth_cog = out_dir / "depth_max.tif"
    stats, res_m = convert_geotiff_to_scenario_cog(
        args.depth_max, depth_cog, target_epsg=32748, wet_threshold_m=0.05
    )
    assert stats is not None

    vel_cog: Path | None = None
    if args.velocity_max is not None:
        vel_cog = out_dir / "velocity_max.tif"
        convert_geotiff_to_scenario_cog(
            args.velocity_max, vel_cog, target_epsg=32748, wet_threshold_m=0.01, is_velocity=True
        )

    sim_start = datetime.fromisoformat(args.sim_start).astimezone(UTC)
    frames: list[ScenarioFrameArtifact] = []
    if args.frame_dir is not None and args.frame_dir.is_dir():
        frame_files = sorted(args.frame_dir.glob("*.tif"))
        for idx, fpath in enumerate(frame_files):
            rel_name = f"frames/depth_t{idx:03d}.tif"
            fcog = out_dir / rel_name
            fstats, _ = convert_geotiff_to_scenario_cog(
                fpath, fcog, target_epsg=32748, wet_threshold_m=0.05
            )
            step_dt = sim_start + timedelta(seconds=idx * args.timestep_seconds)
            frames.append(
                ScenarioFrameArtifact(
                    frame_index=idx,
                    step_time=step_dt,
                    offset_hours=round((idx * args.timestep_seconds) / 3600.0, 2),
                    depth_filename=rel_name,
                    depth_sha256=sha256_file(fcog),
                    inundated_area_ha=fstats.inundated_area_ha_gt_005m if fstats else None,
                    max_depth_m=fstats.max_depth_m if fstats else None,
                )
            )

    sim_end = (
        frames[-1].step_time
        if frames
        else sim_start + timedelta(seconds=max(args.timestep_seconds, 3600))
    )

    manifest = HydrodynamicScenarioManifest(
        slug=args.slug,
        title=args.title,
        region_code="karawang",
        engine_type=args.engine,
        engine_version=args.engine_version,
        scenario_category=args.category,
        calibration_status=args.calibration_status,
        is_operational=bool(args.operational),
        grid_resolution_m=round(res_m, 2),
        crs_epsg=32748,
        vertical_datum="EGM2008",
        simulation_start=sim_start,
        simulation_end=sim_end,
        timestep_seconds=args.timestep_seconds,
        assumptions=args.assumptions,
        limitations=args.limitations,
        summary_stats=stats.to_dict(),
        max_depth_filename="depth_max.tif",
        max_depth_sha256=sha256_file(depth_cog),
        max_velocity_filename="velocity_max.tif" if vel_cog is not None else None,
        max_velocity_sha256=sha256_file(vel_cog) if vel_cog is not None else None,
        frames=frames,
        provider=args.provider,
        license="Sesuai lisensi dokumen sumber / instansi resmi",
        visibility="internal",
        prototype_source=(args.calibration_status != "calibrated_validated"),
        executed_at=datetime.now(tz=UTC),
        executed_by="scripts/hydrodynamic/package_hecras_2d.py",
    )

    mf_path = write_scenario_manifest(manifest, out_dir / "manifest.json")
    print(f"Manifest HEC-RAS 2D siap diimpor: {mf_path}")
    print(f"Max depth: {stats.max_depth_m:.3f} m | Area >0.1m: {stats.inundated_area_ha_gt_010m:.1f} ha | Frames: {len(frames)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
