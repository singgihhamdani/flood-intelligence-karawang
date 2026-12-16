"""CHIRPS daily zonal rainfall CSV importer into rainfall_observations (PROTOTYPE_PLAN P4)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.geoprocessing.vector.ingest import ImportValidationError, verify_import_manifest
from app.modules.areas.models import AdministrativeArea
from app.modules.audit.service import record_audit_log
from app.modules.catalog.importer import (
    _get_region,
    _upsert_map_layer,
    import_external_manifest,
)
from app.modules.catalog.models import DataAsset, Dataset
from app.modules.hydrology.models import HydrologicalUnit
from app.modules.jobs.service import complete_job, fail_job, log_job_step, start_job
from app.storage.base import StorageBackend

_BATCH_SIZE = 3000


@dataclass(frozen=True)
class RainfallImportResult:
    job_id: UUID
    dataset_id: UUID
    dataset_slug: str
    rows_upserted: int
    subbasin_zones_matched: int
    district_zones_matched: int
    unmatched_zones: list[str]
    layers_updated: list[str]


def _parse_utc_day(raw: str) -> tuple[datetime, datetime]:
    dt = datetime.strptime(raw.strip(), "%Y-%m-%d").replace(tzinfo=UTC)
    return dt, dt + timedelta(days=1)


_UPSERT_RAINFALL_SQL = text(
    """
    INSERT INTO public.rainfall_observations (
        dataset_id, asset_id, observation_kind, station_id,
        admin_area_id, hydrological_unit_id,
        period_start, period_end, aggregation, aggregation_tz,
        statistic, value_mm, valid_pixel_ratio, data_origin, quality_flag
    ) VALUES (
        :dataset_id, :asset_id, :observation_kind, :station_id,
        :admin_area_id, :hydrological_unit_id,
        :period_start, :period_end, :aggregation, :aggregation_tz,
        :statistic, :value_mm, :valid_pixel_ratio, :data_origin, :quality_flag
    )
    ON CONFLICT (
        dataset_id,
        observation_kind,
        COALESCE(station_id, admin_area_id, hydrological_unit_id),
        period_start,
        aggregation,
        statistic
    ) DO UPDATE SET
        value_mm = EXCLUDED.value_mm,
        valid_pixel_ratio = EXCLUDED.valid_pixel_ratio,
        asset_id = EXCLUDED.asset_id,
        quality_flag = EXCLUDED.quality_flag
    """
)


def _flush_batch(db: Session, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    db.execute(_UPSERT_RAINFALL_SQL, rows)
    return len(rows)


def import_rainfall_chirps(
    db: Session,
    storage: StorageBackend,
    manifest_path: Path,
    *,
    app_env: str = "local",
    requested_by: UUID | None = None,
    force: bool = False,
) -> RainfallImportResult:
    """Import CHIRPS V3 daily sub-basin & district zonal CSVs into rainfall_observations."""
    verified = verify_import_manifest(manifest_path, require_all_artifacts=True)
    region = _get_region(db, verified.region_code)

    # Ensure dataset & versioned CSV assets exist in catalog first.
    dataset = db.execute(
        select(Dataset).where(Dataset.slug == verified.dataset_slug)
    ).scalar_one_or_none()
    if dataset is None:
        import_external_manifest(
            db,
            storage,
            manifest_path,
            app_env=app_env,
            requested_by=requested_by,
            force=True,
        )
        dataset = db.execute(
            select(Dataset).where(Dataset.slug == verified.dataset_slug)
        ).scalar_one()

    checksum_bundle = ",".join(f"{a.filename}:{a.sha256[:12]}" for a in verified.artifacts)
    job = start_job(
        db,
        job_type="rainfall_ingest",
        parameters={
            "dataset_slug": verified.dataset_slug,
            "checksums": checksum_bundle,
        },
        requested_by=requested_by,
        force=force,
    )

    try:
        # Build lookup maps for hydrological units and districts.
        hydro_by_code = {
            hu.code: hu.id
            for hu in db.execute(
                select(HydrologicalUnit).where(
                    HydrologicalUnit.region_id == region.id,
                    HydrologicalUnit.is_current.is_(True),
                )
            )
            .scalars()
            .all()
        }
        admin_by_code = {
            area.code: area.id
            for area in db.execute(
                select(AdministrativeArea).where(
                    AdministrativeArea.region_id == region.id,
                    AdministrativeArea.is_current.is_(True),
                )
            )
            .scalars()
            .all()
        }

        if not hydro_by_code and not admin_by_code:
            raise ImportValidationError(
                "missing-zones",
                "Belum ada unit hidrologis (N1) atau kecamatan (PD-01) di PostGIS.",
            )

        assets = (
            db.execute(
                select(DataAsset).where(
                    DataAsset.dataset_id == dataset.id,
                    DataAsset.is_current.is_(True),
                )
            )
            .scalars()
            .all()
        )
        asset_by_stem = {a.asset_key: a for a in assets}

        aggregation_tz = str(verified.raw.get("aggregation_tz") or "UTC")
        rows_upserted = 0
        matched_hydro: set[str] = set()
        matched_admin: set[str] = set()
        unmatched_zones: set[str] = set()
        batch: list[dict[str, Any]] = []

        csv_artifacts = [a for a in verified.artifacts if a.asset_type == "csv"]
        if not csv_artifacts:
            raise ImportValidationError(
                "missing-csv", "Manifest curah hujan tidak memiliki artifak CSV."
            )

        for idx, art in enumerate(csv_artifacts, start=1):
            log_job_step(
                db,
                job_id=job.id,
                step=f"load_csv_{idx}",
                message=f"Memuat seri waktu harian dari {art.filename}.",
                progress=20.0 + (idx / len(csv_artifacts)) * 65.0,
            )
            asset = asset_by_stem.get(Path(art.filename).stem)
            asset_id = asset.id if asset is not None else None

            with art.path.open("r", encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    date_str = (row.get("date_utc") or row.get("date") or "").strip()
                    zone_kind = (row.get("zone_kind") or "").strip()
                    zone_id = (row.get("zone_id") or "").strip()
                    if not date_str or not zone_id:
                        continue

                    hydro_uuid: UUID | None = None
                    admin_uuid: UUID | None = None
                    if zone_kind == "hydrological_unit" or zone_id in hydro_by_code:
                        hydro_uuid = hydro_by_code.get(zone_id)
                        if hydro_uuid is not None:
                            matched_hydro.add(zone_id)
                    if hydro_uuid is None:
                        admin_uuid = admin_by_code.get(zone_id)
                        if admin_uuid is not None:
                            matched_admin.add(zone_id)

                    if hydro_uuid is None and admin_uuid is None:
                        unmatched_zones.add(zone_id)
                        continue

                    period_start, period_end = _parse_utc_day(date_str)
                    valid_px_raw = (row.get("valid_pixel_count") or "").strip()
                    valid_ratio: float | None = None
                    if valid_px_raw:
                        try:
                            valid_ratio = 1.0 if float(valid_px_raw) > 0 else 0.0
                        except ValueError:
                            valid_ratio = None

                    for stat_name, col_name in (
                        ("mean", "mean_mm"),
                        ("max", "max_mm"),
                        ("min", "min_mm"),
                    ):
                        raw_val = (row.get(col_name) or "").strip()
                        if not raw_val:
                            continue
                        val = float(raw_val)
                        if val < 0:
                            raise ImportValidationError(
                                "invalid-value-range",
                                f"Nilai hujan negatif ({val}) pada {art.filename} ({date_str}).",
                            )
                        batch.append(
                            {
                                "dataset_id": dataset.id,
                                "asset_id": asset_id,
                                "observation_kind": "grid_zonal",
                                "station_id": None,
                                "admin_area_id": admin_uuid,
                                "hydrological_unit_id": hydro_uuid,
                                "period_start": period_start,
                                "period_end": period_end,
                                "aggregation": "daily",
                                "aggregation_tz": aggregation_tz,
                                "statistic": stat_name,
                                "value_mm": val,
                                "valid_pixel_ratio": valid_ratio,
                                "data_origin": "satellite_estimate",
                                "quality_flag": "ok",
                            }
                        )
                        if len(batch) >= _BATCH_SIZE:
                            rows_upserted += _flush_batch(db, batch)
                            batch.clear()

        if batch:
            rows_upserted += _flush_batch(db, batch)
            batch.clear()

        # Activate karawang-rainfall-chirps layer in map_layers so Map Explorer can show zonal rain.
        first_asset_id = assets[0].id if assets else None
        layer = _upsert_map_layer(
            db,
            slug="karawang-rainfall-chirps",
            name="Curah Hujan Harian CHIRPS per Sub-DAS & Kecamatan",
            group_code="rainfall",
            dataset=dataset,
            current_asset_id=first_asset_id,
            layer_type="geojson",
            source_config={
                "endpoint": "/api/v1/rainfall/zones?zone_kind=hydrological_unit&format=geojson",
                "geometry_type": "polygon",
            },
            style={
                "fillColor": "#2563EB",
                "fillOpacity": 0.35,
                "lineColor": "#1D4ED8",
                "lineWidth": 1.4,
                "classProperty": "intensity_class",
                "classColors": {
                    "dry": "#E2E8F0",
                    "light": "#DBEAFE",
                    "moderate": "#60A5FA",
                    "heavy": "#2563EB",
                    "very_heavy": "#1E3A8A",
                },
            },
            legend={
                "title": "Akumulasi 7 Hari Terakhir (CHIRPS)",
                "unit": "mm/7 hari",
                "items": [
                    {"label": "< 10 mm (kering / ringan)", "color": "#DBEAFE", "swatch": "fill"},
                    {"label": "10–50 mm (sedang)", "color": "#60A5FA", "swatch": "fill"},
                    {"label": "50–150 mm (lebat)", "color": "#2563EB", "swatch": "fill"},
                    {"label": "> 150 mm (sangat lebat)", "color": "#1E3A8A", "swatch": "fill"},
                ],
            },
            default_visible=False,
            default_opacity=0.65,
            is_temporal=True,
            sort_order=40,
            actor_user_id=requested_by,
        )

        db.execute(text("ANALYZE public.rainfall_observations"))

        record_audit_log(
            db,
            action="rainfall.imported",
            entity_type="dataset",
            entity_id=str(dataset.id),
            actor_user_id=requested_by,
            details={
                "dataset_slug": dataset.slug,
                "rows_upserted": rows_upserted,
                "subbasin_zones_matched": len(matched_hydro),
                "district_zones_matched": len(matched_admin),
                "unmatched_zones": sorted(unmatched_zones),
            },
        )

        complete_job(
            db,
            job,
            result_summary={
                "dataset_id": str(dataset.id),
                "rows_upserted": rows_upserted,
                "subbasin_zones_matched": len(matched_hydro),
                "district_zones_matched": len(matched_admin),
                "layers_updated": [layer.slug],
            },
        )
        return RainfallImportResult(
            job_id=job.id,
            dataset_id=dataset.id,
            dataset_slug=dataset.slug,
            rows_upserted=rows_upserted,
            subbasin_zones_matched=len(matched_hydro),
            district_zones_matched=len(matched_admin),
            unmatched_zones=sorted(unmatched_zones),
            layers_updated=[layer.slug],
        )
    except Exception as exc:
        code = exc.error_code if isinstance(exc, ImportValidationError) else type(exc).__name__
        fail_job(db, job, error_code=code, error_message=str(exc))
        raise
