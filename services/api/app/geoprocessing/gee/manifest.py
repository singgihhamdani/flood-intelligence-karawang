"""Manifest schema, checksum finalization, and validation for notebook exports (ADR-033)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

DataOrigin = Literal[
    "observed",
    "reported",
    "satellite_estimate",
    "processed",
    "modeled",
    "demo",
]
AssetType = Literal[
    "cog",
    "geojson",
    "geoparquet",
    "geopackage",
    "shapefile_zip",
    "csv",
    "pdf",
    "image",
    "gee_reference",
]


class ManifestSourceCollection(BaseModel):
    """Provenance record for an upstream GEE collection or public dataset."""

    collection_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    license: str = Field(..., min_length=1)
    citation: str = ""
    date_range: str | None = None
    resolution_m: float | None = None
    notes: str = ""


class ManifestArtifact(BaseModel):
    """Single exported file tracked inside a notebook export manifest."""

    filename: str = Field(..., min_length=1)
    asset_type: AssetType
    crs_epsg: int | None = None
    sha256: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    band_names: list[str] = Field(default_factory=list)
    nodata: float | None = None
    resolution_m: float | None = None
    notes: str = ""


class ExportManifest(BaseModel):
    """Strict manifest contract required for `external_import` (ADR-033)."""

    schema_version: Literal["1.0"] = "1.0"
    dataset_id: str = Field(..., min_length=1)
    dataset_slug: str = Field(..., min_length=1)
    region_code: str = Field(..., min_length=1)
    aoi_scope: Literal["admin", "detection", "hydro"]
    prototype_source: bool = True
    visibility: Literal["internal", "public"] = "internal"
    data_origin: DataOrigin
    methodology_code: str = Field(..., min_length=1)
    methodology_version: str = Field(..., min_length=1)
    validation_status: Literal["unvalidated", "partially_validated", "validated"] = "unvalidated"
    notebook_id: str = Field(..., min_length=1)
    notebook_path: str = Field(..., min_length=1)
    git_commit: str = Field(..., min_length=1)
    crs_epsg: int = Field(..., ge=1000)
    executed_at: str = Field(..., min_length=1)
    executed_by: str = Field(..., min_length=1)
    period_start: str | None = None
    period_end: str | None = None
    aggregation_tz: str | None = None
    source_collections: list[ManifestSourceCollection] = Field(..., min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[ManifestArtifact] = Field(..., min_length=1)
    limitations: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def enforce_prototype_visibility_guard(self) -> ExportManifest:
        if self.prototype_source and self.visibility == "public":
            raise ValueError(
                "Prototype datasets (prototype_source=true) cannot have visibility='public' "
                "(ADR-035)."
            )
        return self


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using streaming 1 MB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(manifest: ExportManifest, path: Path) -> Path:
    """Serialize and write an ExportManifest as formatted UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def load_manifest(path: Path) -> ExportManifest:
    """Load and validate an ExportManifest from JSON (raises ValueError/ValidationError)."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ExportManifest.model_validate(raw)


def finalize_manifest_checksums(
    folder: Path, manifest_filename: str = "manifest.json"
) -> ExportManifest:
    """Populate sha256 and size_bytes for all downloaded artifacts in `folder`."""
    manifest_path = folder / manifest_filename
    manifest = load_manifest(manifest_path)

    updated_artifacts: list[ManifestArtifact] = []
    for artifact in manifest.artifacts:
        artifact_path = folder / artifact.filename
        if not artifact_path.is_file():
            raise FileNotFoundError(
                f"Expected artifact listed in manifest not found: {artifact_path}"
            )
        updated_artifacts.append(
            artifact.model_copy(
                update={
                    "sha256": sha256_file(artifact_path),
                    "size_bytes": artifact_path.stat().st_size,
                }
            )
        )

    finalized = manifest.model_copy(update={"artifacts": updated_artifacts})
    write_manifest(finalized, manifest_path)
    return finalized


def validate_manifest_folder(
    folder: Path,
    *,
    manifest_filename: str = "manifest.json",
    require_checksums: bool = True,
) -> ExportManifest:
    """Validate manifest schema, file presence, and SHA-256 checksums for an import folder."""
    manifest_path = folder / manifest_filename
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest file missing in import folder: {manifest_path}")

    manifest = load_manifest(manifest_path)

    for artifact in manifest.artifacts:
        artifact_path = folder / artifact.filename
        if not artifact_path.is_file():
            raise FileNotFoundError(f"Missing manifest artifact: {artifact_path}")
        if require_checksums:
            if not artifact.sha256:
                raise ValueError(
                    f"Artifact {artifact.filename!r} is missing sha256 checksum in manifest."
                )
            actual = sha256_file(artifact_path)
            if actual != artifact.sha256:
                raise ValueError(
                    f"Checksum mismatch for {artifact.filename!r}: "
                    f"expected {artifact.sha256}, got {actual}"
                )

    return manifest
