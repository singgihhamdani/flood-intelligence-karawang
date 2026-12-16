"""Router for GET /api/v1/overview (honest P1 contract until P2-P4 data import)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.config import Settings
from app.core.region_config import RegionConfig
from app.core.responses import ApiResponse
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
def get_overview(request: Request) -> ApiResponse[OverviewOut]:
    """Return decision-support overview indicators with honest unavailable states."""
    region: RegionConfig = request.app.state.region_config
    settings: Settings = request.app.state.settings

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
                "Data belum tersedia di database — memerlukan impor CHIRPS harian "
                "(PD-05) dan batas sub-DAS (PD-02) di P2–P4."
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
                "Mode Prototype — seluruh indikator belum memiliki data terimpor di database. "
                "Tidak ada angka simulasi atau kedalaman genangan yang ditampilkan."
            ),
            freshness=OverviewFreshness(
                status="unavailable",
                last_updated_at=None,
                available_datasets=0,
                total_planned_datasets=13,
                note="Belum ada dataset terimpor ke PostGIS (tahap P1; impor aktif mulai P2).",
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
