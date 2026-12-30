"""Unified CLI entrypoint: `python -m app.cli <command>` (PROTOTYPE_PLAN §2 & §6 P2–P4)."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import UUID

from app.core.config import get_settings
from app.core.database import create_db_engine, create_session_factory
from app.core.logging import configure_logging
from app.geoprocessing.vector.ingest import ImportValidationError
from app.modules.auth.service import create_user_with_roles
from app.modules.catalog.importer import (
    ImportSummary,
    import_admin_boundaries,
    import_external_manifest,
    import_facilities,
    import_rivers,
)
from app.modules.events.service import import_flood_events_csv
from app.modules.exposure.engine import (
    compute_hotspot_and_village_exposure,
    import_exposure_inputs,
)
from app.modules.hotspots.importer import (
    import_inundation_hotspots,
    re_enrich_hotspots_physical_e3,
)
from app.modules.hotspots.land_enrichment import enrich_hotspots_with_rtrw_land_context
from app.modules.hotspots.sempadan_enrichment import import_and_enrich_sempadan_sungai
from app.modules.jobs.service import IdempotentJobExistsError
from app.modules.rainfall.importer import import_rainfall_chirps
from app.modules.scenarios.importer import import_hydrodynamic_scenario
from app.storage.filesystem import FilesystemStorageBackend


def _json_default(obj: Any) -> Any:
    if isinstance(obj, UUID):
        return str(obj)
    return str(obj)


def _print_summary(summary: ImportSummary) -> None:
    payload = {
        "status": "completed",
        "job_id": str(summary.job_id),
        "dataset_id": str(summary.dataset_id),
        "dataset_slug": summary.dataset_slug,
        "quality_status": summary.quality_status,
        "assets_registered": summary.assets_registered,
        "features_loaded": summary.features_loaded,
        "layers_updated": summary.layers_updated,
    }
    print(json.dumps(payload, indent=2))


def _resolve_password(raw_password: str | None) -> str:
    if raw_password:
        return raw_password
    entered = getpass.getpass("Password (min 8 chars): ")
    confirm = getpass.getpass("Confirm password: ")
    if entered != confirm:
        raise ValueError("Password confirmation does not match.")
    return entered


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Flood Intelligence Platform CLI runner (auth & data imports).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_admin = sub.add_parser("bootstrap-admin", help="Create initial admin user idempotently.")
    p_admin.add_argument("--email", required=True)
    p_admin.add_argument("--name", required=True)
    p_admin.add_argument("--password", default=None)

    p_user = sub.add_parser("create-user", help="Create a user with one or more roles.")
    p_user.add_argument("--email", required=True)
    p_user.add_argument("--name", required=True)
    p_user.add_argument(
        "--role",
        action="append",
        dest="roles",
        choices=["admin", "analyst", "operator", "viewer"],
        required=True,
    )
    p_user.add_argument("--password", default=None)
    p_user.add_argument("--idempotent", action="store_true")

    p_vec = sub.add_parser(
        "import-vector",
        help="Import a vector dataset manifest (admin|rivers|facilities) into PostGIS.",
    )
    p_vec.add_argument("--target", choices=["admin", "rivers", "facilities"], required=True)
    p_vec.add_argument("--manifest", required=True, type=Path)
    p_vec.add_argument("--force", action="store_true")

    p_ext = sub.add_parser(
        "import-external",
        help="Import Colab/GEE external manifest (N0-N4: AOI, HydroBASINS, DEM/HAND, S1).",
    )
    p_ext.add_argument("--manifest", required=True, type=Path)
    p_ext.add_argument("--force", action="store_true")

    p_rain = sub.add_parser(
        "import-rainfall",
        help="Load N3 CHIRPS daily sub-basin & district CSVs into rainfall_observations.",
    )
    p_rain.add_argument("--manifest", required=True, type=Path)
    p_rain.add_argument("--force", action="store_true")

    p_hs = sub.add_parser(
        "import-hotspots",
        help="Import N5 candidate hotspot polygons, enrich E3 from N2 COGs, and link areas.",
    )
    p_hs.add_argument("--manifest", required=True, type=Path)
    p_hs.add_argument("--force", action="store_true")

    p_exp_in = sub.add_parser(
        "import-exposure-inputs",
        help="Import N6 Google Open Buildings v3 and WorldPop 100 m into PostGIS.",
    )
    p_exp_in.add_argument("--manifest", required=True, type=Path)
    p_exp_in.add_argument("--force", action="store_true")

    p_exp_run = sub.add_parser(
        "compute-exposure",
        help="Compute EPSG:32748 exposure per hotspot & village (ST_Union, zero double-count).",
    )
    p_exp_run.add_argument("--region", default="karawang")

    p_events = sub.add_parser(
        "import-events",
        help="Import historical flood events CSV (D-10 / PD-13) with honest precision guard.",
    )
    p_events.add_argument("--csv", required=False, type=Path, default=None)
    p_events.add_argument("--manifest", required=False, type=Path, default=None)
    p_events.add_argument("--region", default="karawang")
    p_events.add_argument("--force", action="store_true")

    p_land = sub.add_parser(
        "enrich-hotspots-land-context",
        help="Enrich active hotspots with official RTRW 2025 KP2B (D-14) & Tambak (D-15) polygons.",
    )
    p_land.add_argument("--manifest", required=True, type=Path)
    p_land.add_argument("--force", action="store_true")

    p_semp = sub.add_parser(
        "import-sempadan-sungai",
        help="Import official RTRW 2025 Sempadan Sungai (K09B) layer & enrich active hotspots.",
    )
    p_semp.add_argument("--manifest", required=True, type=Path)
    p_semp.add_argument("--force", action="store_true")

    p_e3 = sub.add_parser(
        "enrich-hotspots-e3",
        help="Recompute E3 physical indicators on active hotspots from current N2 COGs.",
    )
    p_e3.add_argument("--region", default="karawang")
    p_e3.add_argument("--force", action="store_true")

    p_scen = sub.add_parser(
        "import-scenario",
        help="Import a 2D hydrodynamic scenario manifest (SFINCS / HEC-RAS 2D Float32 COGs).",
    )
    p_scen.add_argument("--manifest", required=True, type=Path)
    p_scen.add_argument("--force", action="store_true")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    settings = get_settings()
    configure_logging(log_level=settings.log_level, log_format="console")

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    storage = FilesystemStorageBackend(settings.storage_local_root)

    try:
        with session_factory() as db:
            if args.command == "bootstrap-admin":
                password = _resolve_password(args.password)
                user, created = create_user_with_roles(
                    db,
                    email=args.email,
                    full_name=args.name,
                    password=password,
                    role_codes=["admin"],
                    idempotent=True,
                )
                db.commit()
                print(
                    json.dumps(
                        {
                            "status": "created" if created else "already_exists",
                            "user_id": str(user.id),
                            "email": user.email,
                            "roles": sorted(link.role.code for link in user.role_links),
                        },
                        indent=2,
                    )
                )
                return 0

            if args.command == "create-user":
                password = _resolve_password(args.password)
                user, created = create_user_with_roles(
                    db,
                    email=args.email,
                    full_name=args.name,
                    password=password,
                    role_codes=args.roles,
                    idempotent=bool(args.idempotent),
                )
                db.commit()
                print(
                    json.dumps(
                        {
                            "status": "created" if created else "already_exists",
                            "user_id": str(user.id),
                            "email": user.email,
                            "roles": sorted(link.role.code for link in user.role_links),
                        },
                        indent=2,
                    )
                )
                return 0

            if args.command == "import-vector":
                if args.target == "admin":
                    summary = import_admin_boundaries(
                        db, storage, args.manifest, app_env=settings.app_env, force=args.force
                    )
                elif args.target == "rivers":
                    summary = import_rivers(
                        db, storage, args.manifest, app_env=settings.app_env, force=args.force
                    )
                else:
                    summary = import_facilities(
                        db, storage, args.manifest, app_env=settings.app_env, force=args.force
                    )
                _print_summary(summary)
                return 0

            if args.command == "import-external":
                summary = import_external_manifest(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                _print_summary(summary)
                return 0

            if args.command == "import-rainfall":
                rain_res = import_rainfall_chirps(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                print(
                    json.dumps(
                        {"status": "completed", **asdict(rain_res)}, indent=2, default=_json_default
                    )
                )
                return 0

            if args.command == "import-hotspots":
                hs_res = import_inundation_hotspots(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                print(
                    json.dumps(
                        {"status": "completed", **asdict(hs_res)}, indent=2, default=_json_default
                    )
                )
                return 0

            if args.command == "import-exposure-inputs":
                exp_in = import_exposure_inputs(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                print(
                    json.dumps(
                        {"status": "completed", **asdict(exp_in)}, indent=2, default=_json_default
                    )
                )
                return 0

            if args.command == "compute-exposure":
                exp_out = compute_hotspot_and_village_exposure(db, region_code=args.region)
                db.commit()
                print(
                    json.dumps(
                        {"status": "completed", **asdict(exp_out)}, indent=2, default=_json_default
                    )
                )
                return 0

            if args.command == "import-events":
                ev_out = import_flood_events_csv(
                    db,
                    args.csv,
                    region_code=args.region,
                    manifest_path=args.manifest,
                    storage=storage,
                    app_env=settings.app_env,
                    force=args.force,
                )
                db.commit()
                print(
                    json.dumps({"status": "completed", **ev_out}, indent=2, default=_json_default)
                )
                return 0

            if args.command == "enrich-hotspots-land-context":
                land_out = enrich_hotspots_with_rtrw_land_context(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                print(
                    json.dumps(
                        {"status": "completed", **asdict(land_out)},
                        indent=2,
                        default=_json_default,
                    )
                )
                return 0

            if args.command == "import-sempadan-sungai":
                semp_out = import_and_enrich_sempadan_sungai(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                print(
                    json.dumps(
                        {"status": "completed", **asdict(semp_out)},
                        indent=2,
                        default=_json_default,
                    )
                )
                return 0

            if args.command == "enrich-hotspots-e3":
                e3_out = re_enrich_hotspots_physical_e3(
                    db, storage, region_code=args.region, force=args.force
                )
                db.commit()
                print(
                    json.dumps(
                        {"status": "completed", **asdict(e3_out)},
                        indent=2,
                        default=_json_default,
                    )
                )
                return 0

            if args.command == "import-scenario":
                scen_out = import_hydrodynamic_scenario(
                    db, storage, args.manifest, app_env=settings.app_env, force=args.force
                )
                print(
                    json.dumps(
                        {"status": "completed", **asdict(scen_out)},
                        indent=2,
                        default=_json_default,
                    )
                )
                return 0

        return 1
    except IdempotentJobExistsError as exc:
        print(
            json.dumps(
                {
                    "status": "skipped_idempotent",
                    "existing_job_id": str(exc.existing_job.id),
                    "existing_status": exc.existing_job.status,
                    "message": str(exc),
                },
                indent=2,
            )
        )
        return 0
    except (ImportValidationError, ValueError, FileNotFoundError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
