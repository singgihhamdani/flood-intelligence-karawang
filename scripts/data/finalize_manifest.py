"""Finalize SHA-256 checksums and validate a downloaded Colab/GEE export folder.

Usage:
    uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/n2_dem_terrain
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.geoprocessing.gee.manifest import (
    finalize_manifest_checksums,
    validate_manifest_folder,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compute SHA-256 checksums for downloaded Colab/GEE artifacts and validate manifest."
    )
    parser.add_argument("folder", type=Path, help="Folder inside data/inbox containing manifest.json")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Validate existing checksums without rewriting manifest.json.",
    )
    args = parser.parse_args()

    folder: Path = args.folder
    if args.check_only:
        manifest = validate_manifest_folder(folder, require_checksums=True)
        print(f"[OK] Validated {manifest.dataset_slug} ({len(manifest.artifacts)} artifacts).")
        return 0

    finalized = finalize_manifest_checksums(folder)
    validate_manifest_folder(folder, require_checksums=True)
    print(f"[OK] Finalized & validated {finalized.dataset_slug} in {folder}:")
    for art in finalized.artifacts:
        size_mb = (art.size_bytes or 0) / (1024 * 1024)
        print(f"  - {art.filename} ({art.asset_type}, {size_mb:.2f} MB, sha256={str(art.sha256)[:16]}...)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
