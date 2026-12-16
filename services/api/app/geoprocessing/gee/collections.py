"""Verified Google Earth Engine collection IDs, bands, and license metadata."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GeeCollectionSpec:
    """Verified metadata for an Earth Engine collection or image asset."""

    asset_id: str
    asset_kind: str  # "ImageCollection" | "Image" | "FeatureCollection"
    name: str
    primary_band: str | None
    resolution_m: float | None
    native_crs: str
    license: str
    citation: str
    aggregation_tz: str | None = None
    notes: str = ""


HYDROBASINS_L7 = GeeCollectionSpec(
    asset_id="WWF/HydroSHEDS/v1/Basins/hybas_7",
    asset_kind="FeatureCollection",
    name="WWF HydroSHEDS HydroBASINS Level 7",
    primary_band=None,
    resolution_m=None,
    native_crs="EPSG:4326",
    license="HydroSHEDS Free for Academic & Commercial Use (with attribution)",
    citation=(
        "Lehner, B., & Grill, G. (2013). Global river hydrography and network routing. "
        "Hydrological Processes, 27(15), 2171-2186."
    ),
    notes="Batas sub-DAS hasil model global; sumber non-resmi untuk prototype (ADR-035).",
)

HYDROBASINS_L8 = GeeCollectionSpec(
    asset_id="WWF/HydroSHEDS/v1/Basins/hybas_8",
    asset_kind="FeatureCollection",
    name="WWF HydroSHEDS HydroBASINS Level 8",
    primary_band=None,
    resolution_m=None,
    native_crs="EPSG:4326",
    license="HydroSHEDS Free for Academic & Commercial Use (with attribution)",
    citation=(
        "Lehner, B., & Grill, G. (2013). Global river hydrography and network routing. "
        "Hydrological Processes, 27(15), 2171-2186."
    ),
    notes="Sub-DAS lebih rinci (level 8) untuk pengelompokan hulu/waduk/hilir DAS Citarum.",
)

COPERNICUS_GLO30 = GeeCollectionSpec(
    asset_id="COPERNICUS/DEM/GLO30",
    asset_kind="ImageCollection",
    name="Copernicus DEM GLO-30",
    primary_band="DEM",
    resolution_m=30.0,
    native_crs="EPSG:4326",
    license="Copernicus DEM License (Free and Open)",
    citation="European Space Agency (ESA) / Airbus — Copernicus DEM GLO-30 (EGM2008).",
    notes="Resolusi nominal 30 m; keterbatasan pada dataran banjir Karawang yang sangat datar.",
)

MERIT_HYDRO = GeeCollectionSpec(
    asset_id="MERIT/Hydro/v1_0_1",
    asset_kind="Image",
    name="MERIT Hydro v1.0.1 (HAND band: hnd)",
    primary_band="hnd",
    resolution_m=90.0,
    native_crs="EPSG:4326",
    license="CC-BY-NC 4.0 / ODbL 1.0 (Non-commercial — sesuai kategori proyek PROTOTYPE_PLAN §10)",
    citation=(
        "Yamazaki, D. et al. (2019). MERIT Hydro: A high-resolution global hydrography map. "
        "Water Resources Research, 55, 5053-5073."
    ),
    notes="Resolusi ±90 m (3 arcsec); kasar untuk skala desa dan wilayah irigasi berkanal.",
)

CHIRPS_V3_SAT = GeeCollectionSpec(
    asset_id="UCSB-CHC/CHIRPS/V3/DAILY_SAT",
    asset_kind="ImageCollection",
    name="CHIRPS V3 Daily (IMERG satellite partitioning)",
    primary_band="precipitation",
    resolution_m=5566.0,
    native_crs="EPSG:4326",
    license="Public Domain (UCSB Climate Hazards Center)",
    citation=(
        "Funk, C. et al. (2015/2025). Climate Hazards Center InfraRed Precipitation "
        "with Station data (CHIRPS V3)."
    ),
    aggregation_tz="UTC",
    notes=(
        "Estimasi satelit ~0.05° (±5.5 km); batas hari mengikuti definisi produk CHIRPS (ADR-013)."
    ),
)

CHIRPS_V3_RNL = GeeCollectionSpec(
    asset_id="UCSB-CHC/CHIRPS/V3/DAILY_RNL",
    asset_kind="ImageCollection",
    name="CHIRPS V3 Daily (ERA5 reanalysis partitioning)",
    primary_band="precipitation",
    resolution_m=5566.0,
    native_crs="EPSG:4326",
    license="Public Domain (UCSB Climate Hazards Center)",
    citation=(
        "Funk, C. et al. (2015/2025). Climate Hazards Center InfraRed Precipitation "
        "with Station data (CHIRPS V3)."
    ),
    aggregation_tz="UTC",
    notes="Estimasi satelit + partisi ERA5 ~0.05° (±5.5 km); batas hari mengikuti definisi produk.",
)

CHIRPS_V2_DAILY = GeeCollectionSpec(
    asset_id="UCSB-CHG/CHIRPS/DAILY",
    asset_kind="ImageCollection",
    name="CHIRPS V2 Daily (fallback)",
    primary_band="precipitation",
    resolution_m=5566.0,
    native_crs="EPSG:4326",
    license="Public Domain (UCSB Climate Hazards Center)",
    citation=(
        "Funk, C. et al. (2015). The climate hazards infrared precipitation with stations "
        "(CHIRPS). Scientific Data, 2, 150066."
    ),
    aggregation_tz="UTC",
    notes="Fallback apabila CHIRPS V3 tidak tersedia pada rentang tanggal yang diminta.",
)
