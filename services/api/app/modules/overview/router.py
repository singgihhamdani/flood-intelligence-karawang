"""Router for GET /api/v1/overview (live catalog freshness + honest P4 indicator states)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db
from app.core.region_config import RegionConfig
from app.core.responses import ApiResponse
from app.modules.auth.dependencies import require_internal_read_access
from app.modules.auth.service import AuthenticatedPrincipal
from app.modules.overview.schemas import (
    OverviewFreshness,
    OverviewIndicator,
    OverviewOut,
    OverviewPendingReviews,
    OverviewRegionRef,
    OverviewTopVillages,
)

router = APIRouter(tags=["overview"])


@router.get("/overview", response_model=ApiResponse[OverviewOut])
def get_overview(
    request: Request,
    _principal: AuthenticatedPrincipal | None = Depends(require_internal_read_access),
    db: Session = Depends(get_db),
) -> ApiResponse[OverviewOut]:
    """Return overview with live catalog freshness and honest unavailable states."""
    region: RegionConfig = request.app.state.region_config
    settings: Settings = request.app.state.settings

    available_datasets = 0
    last_updated_iso: str | None = None
    if isinstance(request.app.state.db_engine, Engine):
        try:
            row = (
                db.execute(
                    text(
                        """
                        SELECT
                            COUNT(*) FILTER (
                                WHERE status IN ('available', 'stale') AND is_demo = false
                            ) AS available_count,
                            MAX(COALESCE(last_processed_at, updated_at)) FILTER (
                                WHERE status IN ('available', 'stale') AND is_demo = false
                            ) AS last_updated
                        FROM public.datasets
                        """
                    )
                )
                .mappings()
                .first()
            )
            if row is not None:
                available_datasets = int(row["available_count"] or 0)
                last_dt = row["last_updated"]
                if isinstance(last_dt, datetime):
                    last_updated_iso = last_dt.isoformat()
        except SQLAlchemyError:
            db.rollback()

    freshness_status: Literal["available", "stale", "unavailable"] = (
        "available" if available_datasets > 0 else "unavailable"
    )
    freshness_note = (
        f"{available_datasets} dari 13 dataset prototype telah diimpor dan lolos QA di PostGIS."
        if available_datasets > 0
        else "Belum ada dataset terimpor ke PostGIS (tahap P1; impor aktif mulai P2)."
    )

    indicators = [
        OverviewIndicator(
            key="hotspots_confirmed",
            label="Titik Rawan Terkonfirmasi",
            status="unavailable",
            value=None,
            unit="lokasi",
            unavailable_reason=(
                "Data belum tersedia — memerlukan impor titik rawan Sentinel-1 (PD-08) "
                "dan laporan kejadian banjir (PD-13) di P4."
            ),
        ),
        OverviewIndicator(
            key="hotspots_satellite_indicated",
            label="Titik Rawan Terindikasi Satelit",
            status="unavailable",
            value=None,
            unit="lokasi",
            unavailable_reason=(
                "Data belum tersedia — memerlukan pengolahan arsip Sentinel-1 "
                "(Notebook N4–N5, PD-07/PD-08) di P3–P4."
            ),
        ),
        OverviewIndicator(
            key="exposure_buildings",
            label="Estimasi Bangunan di Titik Rawan",
            status="unavailable",
            value=None,
            unit="bangunan",
            unavailable_reason=(
                "Data belum tersedia — memerlukan titik rawan (PD-08) dan "
                "Google Open Buildings v3 (PD-11) di P4."
            ),
        ),
        OverviewIndicator(
            key="rainfall_subbasin_latest",
            label="Curah Hujan Harian Sub-DAS Citarum",
            status="unavailable",
            value=None,
            unit="mm/hari",
            unavailable_reason=(
                "CSV CHIRPS N3 terdaftar di Katalog Data; tabel seri waktu rainfall_observations "
                "dan grafik harian aktif pada tahap P4."
            ),
        ),
        OverviewIndicator(
            key="flood_events_verified",
            label="Kejadian Banjir Tercatat",
            status="unavailable",
            value=None,
            unit="kejadian",
            unavailable_reason=(
                "Data belum tersedia — memerlukan impor rekap BNPB DIBI atau "
                "input manual analyst (PD-13) di P4."
            ),
        ),
    ]

    return ApiResponse(
        data=OverviewOut(
            region=OverviewRegionRef(
                code=region.code,
                name=region.name,
                metric_epsg=region.metric_epsg,
                timezone=region.timezone,
            ),
            prototype_mode=settings.app_env != "production",
            prototype_notice=(
                "Mode Prototype — dataset fondasi Karawang tampil dari sumber publik non-resmi "
                "(ADR-035). Indikator titik rawan, paparan, dan kejadian tetap berstatus belum "
                "tersedia hingga P4; tidak ada angka kedalaman atau prediksi."
            ),
            freshness=OverviewFreshness(
                status=freshness_status,
                last_updated_at=last_updated_iso,
                available_datasets=available_datasets,
                total_planned_datasets=13,
                note=freshness_note,
            ),
            indicators=indicators,
            top_villages=OverviewTopVillages(
                status="unavailable",
                items=[],
                unavailable_reason=(
                    "Peringkat desa membutuhkan batas desa (PD-01), titik rawan genangan (PD-08), "
                    "dan estimasi paparan (PD-11/PD-12) di P4."
                ),
            ),
            pending_reviews=OverviewPendingReviews(
                status="unavailable",
                count=None,
                unavailable_reason=(
                    "Antrean review aktif setelah titik rawan genangan diimpor di P4."
                ),
            ),
        )
    )
