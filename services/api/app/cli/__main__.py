"""Unified CLI entrypoint: `python -m app.cli <command>` (PROTOTYPE_PLAN §2 & §6 P2)."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from collections.abc import Sequence
from pathlib import Path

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
from app.modules.jobs.service import IdempotentJobExistsError
from app.storage.filesystem import FilesystemStorageBackend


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
        help="Import Colab/GEE external manifest (N0-N6: AOI, HydroBASINS, DEM/HAND, CHIRPS).",
    )
    p_ext.add_argument("--manifest", required=True, type=Path)
    p_ext.add_argument("--force", action="store_true")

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
    except (ImportValidationError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
