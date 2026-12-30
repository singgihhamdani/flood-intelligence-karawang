"""P1 static-contract layer registry (9 groups, honest unavailable states until P2 DB catalog)."""

from __future__ import annotations

from typing import Any

from app.modules.catalog.schemas import LayerGroupOut, LayerLegend, LegendItem, MapLayerOut

LAYER_GROUPS: tuple[LayerGroupOut, ...] = (
    LayerGroupOut(
        code="administrative",
        label="Batas Administrasi",
        description="Batas kabupaten, kecamatan, dan desa/kelurahan Kabupaten Karawang.",
        sort_order=1,
    ),
    LayerGroupOut(
        code="rivers_hydrology",
        label="Sungai & Hidrologi",
        description="DAS/sub-DAS Citarum, DAS lokal, jaringan sungai, dan saluran.",
        sort_order=2,
    ),
    LayerGroupOut(
        code="elevation_terrain",
        label="Elevasi & Topografi",
        description="DEM, kemiringan lereng, hillshade, elevasi relatif lokal, dan HAND.",
        sort_order=3,
    ),
    LayerGroupOut(
        code="rainfall",
        label="Curah Hujan",
        description="Estimasi curah hujan harian satelit per sub-DAS dan kecamatan.",
        sort_order=4,
    ),
    LayerGroupOut(
        code="satellite_imagery",
        label="Citra Satelit & Tutupan Lahan",
        description="Tutupan lahan (sawah, permukiman) dan masker air permanen/tambak.",
        sort_order=5,
    ),
    LayerGroupOut(
        code="flood_events_detection",
        label="Kejadian & Deteksi Genangan",
        description="Laporan kejadian banjir historis dan kandidat deteksi Sentinel-1.",
        sort_order=6,
    ),
    LayerGroupOut(
        code="inundation_hotspots",
        label="Titik Rawan Genangan",
        description="Lokasi dengan bukti berulang atau indikasi kuat genangan (FR-16).",
        sort_order=7,
    ),
    LayerGroupOut(
        code="buildings_population",
        label="Bangunan, Populasi & Fasilitas",
        description="Jejak bangunan, sebaran estimasi penduduk, dan fasilitas penting.",
        sort_order=8,
    ),
    LayerGroupOut(
        code="risk_exposure",
        label="Paparan & Kerentanan",
        description="Estimasi paparan dan peringkat desa berbasis titik rawan.",
        sort_order=9,
    ),
)

_BASELINE_LAYERS: tuple[MapLayerOut, ...] = (
    MapLayerOut(
        id="layer-admin-boundaries",
        slug="karawang-admin-boundaries",
        name="Batas Kabupaten, Kecamatan & Desa Karawang",
        group_code="administrative",
        layer_type="geojson",
        status="unavailable",
        data_origin="reported",
        prototype_source=True,
        source_provider="HDX COD-AB Indonesia (BPS / OCHA)",
        source_reference="PD-01 · cod-ab-idn",
        resolution_note="Skala batas administrasi hingga level desa/kelurahan (ADM4)",
        period_note="Edisi 2020–2025",
        license="CC BY-IGO",
        limitations="Sumber publik non-resmi untuk prototype; bukan batas resmi BIG/Kemendagri.",
        unavailable_reason="Menunggu migrasi skema & impor CLI PD-01 pada tahap P2.",
        default_opacity=0.85,
        sort_order=10,
        legend=LayerLegend(
            title="Batas Administrasi",
            items=[
                LegendItem(label="Batas Kabupaten", color="#0F172A", swatch="line"),
                LegendItem(label="Batas Kecamatan", color="#334155", swatch="line"),
                LegendItem(label="Batas Desa/Kelurahan", color="#94A3B8", swatch="line"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-hydro-units",
        slug="citarum-hydrological-units",
        name="Batas DAS Citarum & Sub-DAS (+ DAS Lokal)",
        group_code="rivers_hydrology",
        layer_type="geojson",
        status="unavailable",
        data_origin="processed",
        prototype_source=True,
        source_provider="WWF HydroSHEDS HydroBASINS Level 8 (via GEE)",
        source_reference="PD-02 · WWF/HydroSHEDS/v1/Basins/hybas_8",
        resolution_note="Sub-DAS model global level 8",
        period_note="Statis",
        license="HydroSHEDS Free with Attribution",
        limitations="Batas model global (non-resmi), bukan batas DAS resmi KLHK/BBWS.",
        unavailable_reason="Menunggu migrasi tabel hydrological_units & impor N1 pada tahap P2.",
        default_opacity=0.75,
        sort_order=20,
        legend=LayerLegend(
            title="Peran Sub-DAS",
            items=[
                LegendItem(label="Hulu DAS Citarum", color="#4F46E5", swatch="fill"),
                LegendItem(
                    label="Zona Waduk (Saguling–Cirata–Jatiluhur)", color="#D97706", swatch="fill"
                ),
                LegendItem(label="Hilir DAS Citarum & Cibeet", color="#2563EB", swatch="fill"),
                LegendItem(label="DAS Lokal Karawang", color="#0D9488", swatch="fill"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-osm-rivers",
        slug="karawang-rivers-osm",
        name="Jaringan Sungai & Saluran",
        group_code="rivers_hydrology",
        layer_type="geojson",
        status="unavailable",
        data_origin="reported",
        prototype_source=True,
        source_provider="OpenStreetMap contributors (Overpass)",
        source_reference="PD-09",
        resolution_note="Vektor garis sungai, kanal, saluran irigasi",
        period_note="Snapshot prototype",
        license="ODbL 1.0",
        limitations="Kelengkapan saluran irigasi & nama sungai OSM bervariasi antar-wilayah.",
        unavailable_reason="Menunggu migrasi tabel rivers & impor CLI PD-09 pada tahap P2.",
        default_opacity=0.85,
        sort_order=21,
        legend=LayerLegend(
            title="Jaringan Air",
            items=[
                LegendItem(label="Sungai utama (river)", color="#0284C7", swatch="line"),
                LegendItem(label="Kanal / saluran (canal/drain)", color="#38BDF8", swatch="line"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-sempadan-sungai-rtrw",
        slug="karawang-sempadan-sungai-rtrw",
        name="Sempadan Sungai (RTRW 2025)",
        group_code="rivers_hydrology",
        layer_type="geojson",
        status="unavailable",
        data_origin="reported",
        prototype_source=False,
        source_provider="Pemerintah Kabupaten Karawang — Rencana Pola Ruang RTRW 2025 (1:50.000)",
        source_reference="RTRW 2025 · KSMPDN=K09B (Sempadan Sungai)",
        resolution_note="Skala 1:50.000 (1.296 poligon pada 30 kecamatan)",
        period_note="RTRW 2025",
        license="Internal Pemerintah Daerah Kabupaten Karawang",
        limitations=(
            "Zona regulasi tata ruang sempadan sungai skala 1:50.000, bukan batas fisik genangan "
            "hidrodinamika atau batas persil kadastral."
        ),
        unavailable_reason="Menunggu impor CLI import-sempadan-sungai.",
        default_opacity=0.72,
        sort_order=22,
        legend=LayerLegend(
            title="Sempadan Sungai (RTRW 2025)",
            items=[
                LegendItem(
                    label="Zona Sempadan Sungai · K09B (7.202 ha)",
                    color="#0D9488",
                    swatch="fill",
                ),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-dem-glo30",
        slug="karawang-dem-glo30",
        name="DEM Elevasi (Copernicus GLO-30)",
        group_code="elevation_terrain",
        layer_type="raster_tiles",
        status="unavailable",
        data_origin="processed",
        prototype_source=False,
        source_provider="ESA / Airbus Copernicus DEM GLO-30",
        source_reference="PD-03 · COPERNICUS/DEM/GLO30",
        resolution_note="30 m (EPSG:32748); dasar terrain 3D Tingkat A",
        period_note="Statis (EGM2008)",
        license="Copernicus DEM License",
        limitations=(
            "Resolusi 30 m memiliki keterbatasan pada dataran banjir Karawang yang sangat datar."
        ),
        unavailable_reason=(
            "Menunggu registrasi COG ke katalog & aktivasi terrain-RGB TiTiler di P2–P3."
        ),
        default_opacity=0.75,
        sort_order=30,
        legend=LayerLegend(
            title="Elevasi",
            unit="mdpl",
            items=[
                LegendItem(
                    label="< 5 m (pesisir / dataran rendah)", color="#1D4ED8", swatch="fill"
                ),
                LegendItem(label="5–25 m (dataran banjir)", color="#60A5FA", swatch="fill"),
                LegendItem(label="25–150 m (perbukitan rendah)", color="#A3E635", swatch="fill"),
                LegendItem(label="> 150 m (perbukitan selatan)", color="#CA8A04", swatch="fill"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-hand-merit",
        slug="karawang-hand-merit",
        name="HAND — Tinggi Relatif terhadap Drainase (MERIT Hydro)",
        group_code="elevation_terrain",
        layer_type="raster_tiles",
        status="unavailable",
        data_origin="processed",
        prototype_source=False,
        source_provider="MERIT Hydro v1.0.1 (Yamazaki et al.)",
        source_reference="PD-04 · MERIT/Hydro/v1_0_1 (band hnd)",
        resolution_note="±90 m (3 arcsec, EPSG:32748)",
        period_note="Statis",
        license="CC-BY-NC 4.0 / ODbL 1.0 (Non-komersial)",
        limitations=(
            "Resolusi 90 m kasar untuk skala desa dan tidak memodelkan kanal irigasi rinci."
        ),
        unavailable_reason="Menunggu registrasi COG HAND ke katalog pada tahap P2–P3.",
        default_opacity=0.7,
        sort_order=31,
        legend=LayerLegend(
            title="HAND",
            unit="m",
            items=[
                LegendItem(
                    label="0–2 m (sangat rendah terhadap drainase)", color="#1E3A8A", swatch="fill"
                ),
                LegendItem(label="2–5 m (rendah)", color="#3B82F6", swatch="fill"),
                LegendItem(label="> 5 m (relatif tinggi)", color="#E2E8F0", swatch="fill"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-rainfall-chirps",
        slug="karawang-rainfall-chirps",
        name="Curah Hujan Harian CHIRPS per Sub-DAS & Kecamatan",
        group_code="rainfall",
        layer_type="geojson",
        status="unavailable",
        data_origin="satellite_estimate",
        prototype_source=False,
        source_provider="UCSB Climate Hazards Center (CHIRPS V3 Daily SAT)",
        source_reference="PD-05 · UCSB-CHC/CHIRPS/V3/DAILY_SAT",
        resolution_note="±5,5 km (0,05°); agregasi harian UTC",
        period_note="3 tahun terakhir (2023-12 s.d. 2026-10)",
        license="Public Domain",
        limitations=(
            "Estimasi berbasis satelit (bukan penakar hujan BMKG); hujan hulu DAS Citarum "
            "dimoderasi kaskade waduk Saguling–Cirata–Jatiluhur."
        ),
        unavailable_reason="Menunggu migrasi tabel rainfall_observations & impor CSV N3 di P4.",
        is_temporal=True,
        default_opacity=0.7,
        sort_order=40,
        legend=LayerLegend(
            title="Curah Hujan Harian",
            unit="mm/hari",
            items=[
                LegendItem(label="0–5 mm (ringan)", color="#DBEAFE", swatch="fill"),
                LegendItem(label="5–20 mm (sedang)", color="#60A5FA", swatch="fill"),
                LegendItem(label="20–50 mm (lebat)", color="#2563EB", swatch="fill"),
                LegendItem(label="> 50 mm (sangat lebat)", color="#1E3A8A", swatch="fill"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-landcover-water-mask",
        slug="karawang-landcover-water-mask",
        name="Tutupan Lahan (Sawah/Permukiman) & Masker Air/Tambak",
        group_code="satellite_imagery",
        layer_type="raster_tiles",
        status="unavailable",
        data_origin="processed",
        prototype_source=False,
        source_provider="ESA WorldCover & JRC Global Surface Water (via GEE)",
        source_reference="PD-06",
        resolution_note="10–30 m (EPSG:32748)",
        period_note="Arsip referensi",
        license="CC BY 4.0 / European Commission JRC",
        limitations=(
            "Genangan sawah irigasi dan tambak pesisir utara ditandai sebagai confounder radar."
        ),
        unavailable_reason="Menunggu pengolahan Notebook N4 & impor COG pada tahap P3.",
        default_opacity=0.65,
        sort_order=50,
        legend=LayerLegend(
            title="Konteks Lahan & Masker",
            items=[
                LegendItem(label="Permukiman / terbangun", color="#DC2626", swatch="fill"),
                LegendItem(
                    label="Lahan sawah (flag irigasi musiman)", color="#65A30D", swatch="fill"
                ),
                LegendItem(label="Air permanen / tambak (masker)", color="#0284C7", swatch="fill"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-flood-events",
        slug="karawang-flood-events",
        name="Histori Kejadian Banjir (BNPB DIBI & Input Manual)",
        group_code="flood_events_detection",
        layer_type="geojson",
        status="unavailable",
        data_origin="reported",
        prototype_source=True,
        source_provider="BNPB DIBI & catatan analyst (prototype)",
        source_reference="PD-13",
        resolution_note="Presisi lokasi dicatat jujur (kabupaten/kecamatan/desa/titik)",
        period_note="3 tahun terakhir",
        license="Publik / Internal Prototype",
        limitations=(
            "Laporan tingkat kabupaten/kecamatan tidak merepresentasikan titik presisi rumah."
        ),
        unavailable_reason="Menunggu migrasi flood_events & impor PD-13 pada tahap P4.",
        is_temporal=True,
        default_opacity=0.9,
        sort_order=60,
        legend=LayerLegend(
            title="Status Kejadian",
            items=[
                LegendItem(label="Terverifikasi", color="#16A34A", swatch="point"),
                LegendItem(label="Belum diverifikasi", color="#D97706", swatch="point"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-inundation-hotspots",
        slug="karawang-inundation-hotspots",
        name="Titik Rawan Genangan (Bukti E1/E2/E3)",
        group_code="inundation_hotspots",
        layer_type="geojson",
        status="unavailable",
        data_origin="processed",
        prototype_source=True,
        source_provider="Olahan arsip Sentinel-1 + laporan + indikator fisik (v0-prototype)",
        source_reference="PD-07 / PD-08 · metodologi v0-prototype (unvalidated)",
        resolution_note="Efektif 10–20 m (Sentinel-1); bukan probabilitas/prediksi banjir",
        period_note="Jendela analisis 3 tahun terakhir (baseline musiman 2017–2023)",
        license="Internal Prototype",
        limitations=(
            "Belum divalidasi dengan data lapangan BPBD; genangan singkat dapat terlewat jadwal "
            "lintasan Sentinel-1; deteksi di kawasan padat kurang andal."
        ),
        unavailable_reason=(
            "Menunggu pengolahan Notebook N4–N5 & klasifikasi bukti E1/E2/E3 di P3–P4."
        ),
        default_opacity=0.85,
        sort_order=70,
        legend=LayerLegend(
            title="Kelas Bukti Titik Rawan",
            items=[
                LegendItem(label="Terkonfirmasi (E1 + E2)", color="#DC2626", swatch="fill"),
                LegendItem(label="Terindikasi satelit (E1)", color="#EA580C", swatch="fill"),
                LegendItem(label="Dilaporkan (E2)", color="#D97706", swatch="fill"),
                LegendItem(label="Potensi topografis (E3 saja)", color="#64748B", swatch="fill"),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-buildings-mvt",
        slug="karawang-buildings-openbuildings",
        name="Jejak Bangunan (Google Open Buildings v3)",
        group_code="buildings_population",
        layer_type="vector_tiles",
        status="unavailable",
        data_origin="modeled",
        prototype_source=True,
        source_provider="Google Research Open Buildings v3 (via GEE)",
        source_reference="PD-11 · GOOGLE/Research/open-buildings/v3/polygons",
        resolution_note="Poligon hasil estimasi ML (disajikan sebagai MVT PostGIS)",
        period_note="Rilis v3",
        license="CC BY 4.0 / ODbL (diverifikasi saat impor)",
        limitations="Hasil deteksi machine learning citra satelit; memiliki skor confidence.",
        unavailable_reason="Menunggu ekspor Notebook N6 & endpoint MVT PostGIS pada tahap P3–P4.",
        min_zoom=12.0,
        default_opacity=0.75,
        sort_order=80,
        legend=LayerLegend(
            title="Bangunan (Estimasi ML)",
            items=[LegendItem(label="Poligon bangunan", color="#475569", swatch="fill")],
        ),
    ),
    MapLayerOut(
        id="layer-facilities-osm",
        slug="karawang-critical-facilities-osm",
        name="Fasilitas Penting (Sekolah, RS, Puskesmas, Kantor)",
        group_code="buildings_population",
        layer_type="geojson",
        status="unavailable",
        data_origin="reported",
        prototype_source=True,
        source_provider="OpenStreetMap contributors (Overpass)",
        source_reference="PD-10",
        resolution_note="Titik lokasi (centroid untuk bangunan poligon)",
        period_note="Snapshot prototype",
        license="ODbL 1.0",
        limitations="Kelengkapan fasilitas OSM bervariasi antar-desa dan berstatus unverified.",
        unavailable_reason="Menunggu migrasi critical_facilities & impor CLI PD-10 pada tahap P2.",
        default_opacity=0.95,
        sort_order=81,
        legend=LayerLegend(
            title="Fasilitas Penting",
            items=[
                LegendItem(
                    label="Rumah sakit / Puskesmas / Klinik", color="#DC2626", swatch="point"
                ),
                LegendItem(label="Sekolah", color="#2563EB", swatch="point"),
                LegendItem(
                    label="Kantor pemerintahan / Pemadam / Polisi", color="#0F172A", swatch="point"
                ),
            ],
        ),
    ),
    MapLayerOut(
        id="layer-exposure-villages",
        slug="karawang-village-exposure",
        name="Estimasi Paparan per Desa",
        group_code="risk_exposure",
        layer_type="geojson",
        status="unavailable",
        data_origin="modeled",
        prototype_source=True,
        source_provider="Overlay PostGIS EPSG:32748 (v0-prototype)",
        source_reference="PD-08 + PD-11 + PD-12 + PD-10",
        resolution_note="Ringkasan agregat per desa/kelurahan",
        period_note="Mengikuti periode titik rawan",
        license="Internal Prototype",
        limitations=(
            "Estimasi paparan (bukan probabilitas risiko/kerugian); "
            "bergantung kelengkapan data publik."
        ),
        unavailable_reason="Menunggu perhitungan overlay paparan pada tahap P4.",
        default_opacity=0.75,
        sort_order=90,
        legend=LayerLegend(
            title="Indikasi Paparan Desa",
            items=[
                LegendItem(label="Rendah", color="#FEF08A", swatch="fill"),
                LegendItem(label="Sedang", color="#FB923C", swatch="fill"),
                LegendItem(label="Tinggi", color="#DC2626", swatch="fill"),
            ],
        ),
    ),
)


def build_demo_grid_layer() -> MapLayerOut:
    """Explicitly labeled synthetic 1 km test grid (ONLY exposed when ALLOW_DEMO_DATA=true)."""
    return MapLayerOut(
        id="layer-demo-grid-1km",
        slug="demo-karawang-test-grid-1km",
        name="DEMO — Grid Uji Sintetis Karawang",
        group_code="administrative",
        layer_type="geojson",
        status="available",
        data_origin="demo",
        prototype_source=True,
        is_demo=True,
        visibility="internal",
        source_provider="Generator Sintetis Pengembangan (ADR-010)",
        source_reference="DATA_REQUIREMENTS.md §8",
        resolution_note="Grid uji sintetis (BUKAN data banjir atau batas nyata)",
        period_note="Sintetis (pengujian UI)",
        license="Internal Dev Only",
        limitations="DEMO DATA sintetis hanya untuk menguji kontrol peta saat development.",
        default_visible=False,
        default_opacity=0.45,
        sort_order=99,
        source_config={"endpoint": "/api/v1/layers/demo-karawang-test-grid-1km/geojson"},
        style={"fillColor": "#9333EA", "lineColor": "#6B21A8"},
        legend=LayerLegend(
            title="DEMO DATA (Uji UI)",
            items=[
                LegendItem(label="Sel grid uji sintetis (DEMO)", color="#9333EA", swatch="fill")
            ],
        ),
    )


def build_demo_grid_geojson() -> dict[str, Any]:
    """Generate a deterministic synthetic 4x4 grid inside Karawang approximate bbox."""
    min_lon, min_lat, max_lon, max_lat = 107.18, -6.48, 107.54, -6.12
    cols, rows = 4, 4
    dlon = (max_lon - min_lon) / cols
    dlat = (max_lat - min_lat) / rows
    features: list[dict[str, Any]] = []
    idx = 1
    for r in range(rows):
        for c in range(cols):
            x0 = round(min_lon + c * dlon, 6)
            y0 = round(min_lat + r * dlat, 6)
            x1 = round(x0 + dlon, 6)
            y1 = round(y0 + dlat, 6)
            features.append(
                {
                    "type": "Feature",
                    "id": f"demo-cell-{idx}",
                    "properties": {
                        "cell_code": f"DEMO-{r + 1}-{c + 1}",
                        "label": f"DEMO — Sel Uji {idx}",
                        "data_origin": "demo",
                        "is_demo": True,
                        "note": "Data sintetis pengujian kontrol peta (bukan data nyata).",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
                    },
                }
            )
            idx += 1
    return {"type": "FeatureCollection", "features": features}


def get_p1_layer_registry(*, allow_demo_data: bool) -> list[MapLayerOut]:
    """Return P1 contract layers; appends synthetic demo grid ONLY if allow_demo_data=True."""
    layers = list(_BASELINE_LAYERS)
    if allow_demo_data:
        layers.append(build_demo_grid_layer())
    return layers
