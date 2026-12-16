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

SENTINEL1_GRD = GeeCollectionSpec(
    asset_id="COPERNICUS/S1_GRD",
    asset_kind="ImageCollection",
    name="Sentinel-1 SAR GRD (IW, VV/VH, C-band)",
    primary_band="VV",
    resolution_m=10.0,
    native_crs="EPSG:4326",
    license="Copernicus Sentinel Data Terms (Free and Open)",
    citation="European Space Agency (ESA) — Copernicus Sentinel-1 SAR GRD Collection.",
    aggregation_tz="UTC",
    notes=(
        "Diproses per relative orbit dan musim (basah/kemarau) terhadap baseline multi-tahun "
        "pada grid ekspor 20 m EPSG:32748; hanya mendeteksi anomali air permukaan terbuka "
        "(ADR-025, unvalidated)."
    ),
)

WORLDCOVER_V200 = GeeCollectionSpec(
    asset_id="ESA/WorldCover/v200",
    asset_kind="ImageCollection",
    name="ESA WorldCover 10 m v200 (2021)",
    primary_band="Map",
    resolution_m=10.0,
    native_crs="EPSG:4326",
    license="CC BY 4.0 (ESA WorldCover consortium)",
    citation=(
        "Zanaga, D. et al. (2022). ESA WorldCover 10 m 2021 v200. "
        "https://doi.org/10.5281/zenodo.7254221"
    ),
    notes="Digunakan sebagai konteks tutupan lahan (permukiman, sawah/lahan pertanian, perairan).",
)

DYNAMIC_WORLD = GeeCollectionSpec(
    asset_id="GOOGLE/DYNAMICWORLD/V1",
    asset_kind="ImageCollection",
    name="Google Dynamic World V1 (10 m near-real-time land cover)",
    primary_band="label",
    resolution_m=10.0,
    native_crs="EPSG:4326",
    license="CC BY 4.0 (Google / World Resources Institute)",
    citation=(
        "Brown, C. F. et al. (2022). Dynamic World, Near real-time global 10 m land use "
        "land cover mapping. Scientific Data, 9, 251."
    ),
    notes="Opsional untuk verifikasi visual dinamika tutupan lahan/sawah musiman (N7).",
)

JRC_GSW = GeeCollectionSpec(
    asset_id="JRC/GSW1_4/GlobalSurfaceWater",
    asset_kind="Image",
    name="JRC Global Surface Water v1.4 (30 m)",
    primary_band="occurrence",
    resolution_m=30.0,
    native_crs="EPSG:4326",
    license="European Commission JRC Open Data (CC BY 4.0)",
    citation=(
        "Pekel, J.-F. et al. (2016). High-resolution mapping of global surface water and "
        "its long-term changes. Nature, 540, 418-422."
    ),
    notes="Masking badan air permanen (occurrence >= 75%) dan penandaan tambak/perairan musiman.",
)

OPEN_BUILDINGS_V3 = GeeCollectionSpec(
    asset_id="GOOGLE/Research/open-buildings/v3/polygons",
    asset_kind="FeatureCollection",
    name="Google Open Buildings v3 Polygons",
    primary_band=None,
    resolution_m=0.5,
    native_crs="EPSG:4326",
    license="CC BY 4.0 / ODbL 1.0 (Google Research Open Buildings)",
    citation=(
        "Sirko, W. et al. (2021). Continental-scale building detection from high resolution "
        "satellite imagery. arXiv:2107.12283 (Open Buildings v3)."
    ),
    notes=(
        "Digunakan sebagai estimasi jejak bangunan non-resmi di sekitar kandidat hotspot "
        "(confidence >= 0.65); bukan data resmi catatan sipil/IMB."
    ),
)

WORLDPOP_GP_100M = GeeCollectionSpec(
    asset_id="WorldPop/GP/100m/pop",
    asset_kind="ImageCollection",
    name="WorldPop Global Project Population Data (100 m, Unconstrained)",
    primary_band="population",
    resolution_m=100.0,
    native_crs="EPSG:4326",
    license="CC BY 4.0 (WorldPop, University of Southampton)",
    citation=(
        "WorldPop (www.worldpop.org - School of Geography and Environmental Science, "
        "University of Southampton). Global High Resolution Population Denominators Project."
    ),
    notes=(
        "Grid estimasi kepadatan penduduk 100 m; selalu tampilkan sebagai perkiraan non-resmi "
        "dan jangan disetarakan dengan sensus resmi BPS."
    ),
)
