# Notebook Google Colab & Google Earth Engine (`notebooks/`)

Notebook di direktori ini menjalankan pemrosesan arsip berat di server **Google Earth Engine (GEE)** menggunakan akun GEE milik pemilik produk, lalu mengekspor hasilnya ke **Google Drive** bersama berkas `manifest.json` untuk diimpor ke platform melalui `external_import` (ADR-033, [PROTOTYPE_PLAN.md §5](../PROTOTYPE_PLAN.md)).

> **Kebijakan keamanan (ADR-033):** tidak ada kredensial/secret tertulis di notebook. Autentikasi memakai `ee.Authenticate()` interaktif milik pengguna di Colab.

---

## Daftar Lengkap Notebook Prototype (N0–N7)

| ID | Notebook | Input | Keluaran (di Google Drive) | Data Prototype |
|---|---|---|---|---|
| **N0** | `00_setup_and_aoi.ipynb` | PD-01 (`karawang_admin_aoi.geojson`) | `MyDrive/fip_n0_aoi/` (`karawang_admin_aoi.geojson`, `karawang_detection_aoi.geojson`, `manifest.json`) | AOI Wilayah |
| **N1** | `01_hydrological_units.ipynb` | Output N0 + HydroBASINS (`WWF/HydroSHEDS/v1/Basins/hybas_8`) | `MyDrive/fip_n1_hydro_units/` (`hydrological_units.geojson`, `karawang_hydro_aoi.geojson`, `manifest.json`) | **PD-02** |
| **N2** | `02_dem_terrain.ipynb` | Output N0 & N1 + `COPERNICUS/DEM/GLO30` + `MERIT/Hydro/v1_0_1` | `MyDrive/fip_n2_dem_terrain/` (COG `EPSG:32748`: DEM, slope, hillshade, elevasi relatif lokal, HAND + `manifest.json`) | **PD-03, PD-04** |
| **N3** | `03_rainfall_chirps.ipynb` | Output N1 + PD-01 (`karawang_districts.geojson`) + CHIRPS V3/V2 | `MyDrive/fip_n3_rainfall_chirps/` (CSV harian **arsip penuh sejak 2017** per sub-DAS & kecamatan + `manifest.json`) | **PD-05** |
| **N4** | `04_s1_archive.ipynb` | Output N0 + `COPERNICUS/S1_GRD` (Dual-Pol `VV+VH`) + `WorldCover v200` + `JRC GSW` + opsional RTRW 2025 | `MyDrive/fip_n4_s1_archive/` (7 COG `EPSG:32748` **10 m** `v1-validated` / 20 m `v0-prototype`, **rolling monthly baseline ±45 hari + MAD** arsip 2017–2025, normalisasi orbit-overlap + `manifest.json`) | **PD-06, PD-07** |
| **N4b** | `04b_s1_archive_chunked.ipynb` | Output N0 + Baseline Asset `v2` (dari N4) | `MyDrive/fip_n4_s1_archive/` (**3 task paralel 10 m**: `2017–2019`, `2020–2022`, `2023–2025` — 3× lebih ringan, otomatis digabung & dipecah saat N5 berjalan) | **PD-06, PD-07** |
| **N5** | `05_hotspot_polygons.ipynb` | Output N4 + N2 (FABDEM/GLO-30) + BPBD D-10 (dari bundle) | `MyDrive/fip_n5_hotspots/` (`inundation_hotspot_candidates.geojson` dengan **MMU adaptif `1.500 m²` permukiman / `5.000 m²` sawah**, `validation_summary.json` vs BPBD D-10, `manifest.json`) | **PD-08** |
| **N6** | `06_exposure_inputs.ipynb` | Output N0 + Output N5 (buffer 200 m) + `Google Open Buildings v3` + `WorldPop 100 m` | `MyDrive/fip_n6_exposure_inputs/` (`karawang_open_buildings_hotspots.geojson`, `worldpop_karawang_100m_32748.tif`, `manifest.json`) | **PD-11, PD-12** |
| **N7** | `07_qc_leafmap.ipynb` | Output N0, N4, N5, N6 di Google Drive | Visual QA interaktif (Leafmap/OpenStreetMap), ringkasan statistik, & checklist pra-impor (tanpa ekspor baru) | **QA Visual** |

---

## Cara Menjalankan di Google Colab (Repo Git Lokal)

Karena repositori memakai **Git lokal tanpa remote** (ADR-035), gunakan paket kecil `fip_colab_bundle.zip` agar Colab dapat mengimpor modul Python bersama `app.geoprocessing.gee` tanpa duplikasi kode:

### 1. Perbarui bundle Colab di laptop (wajib setiap kali modul `app/geoprocessing/gee` berubah)

```powershell
.\scripts\pack_colab_bundle.ps1
```

Perintah ini menghasilkan `data/inbox/fip_colab_bundle.zip` (format path POSIX `/` aman untuk Linux/Colab) berisi modul `app/geoprocessing/gee` (termasuk `sentinel1.py` dan `exposure.py`), `config/regions/karawang.json`, dan batas PD-01 Karawang.

### 2. Unggah ke Google Drive

Pastikan struktur folder berikut tersedia di Google Drive Anda (timpa `fip_colab_bundle.zip` dengan versi terbaru):

```text
MyDrive/
├── flood-intelligence/
│   ├── code/
│   │   └── fip_colab_bundle.zip          <-- unggah/timpa versi terbaru
│   └── notebooks/
│       ├── 00_setup_and_aoi.ipynb
│       ├── 01_hydrological_units.ipynb
│       ├── 02_dem_terrain.ipynb
│       ├── 03_rainfall_chirps.ipynb
│       ├── 04_s1_archive.ipynb           <-- baru di P3
│       ├── 05_hotspot_polygons.ipynb     <-- baru di P3
│       ├── 06_exposure_inputs.ipynb      <-- baru di P3
│       └── 07_qc_leafmap.ipynb           <-- baru di P3
├── fip_n0_aoi/                           <-- keluaran N0
├── fip_n1_hydro_units/                   <-- keluaran N1
├── fip_n2_dem_terrain/                   <-- keluaran N2
├── fip_n3_rainfall_chirps/               <-- keluaran N3
├── fip_n4_s1_archive/                    <-- otomatis dibuat N4
├── fip_n5_hotspots/                      <-- otomatis dibuat N5
└── fip_n6_exposure_inputs/               <-- otomatis dibuat N6
```

### 3. Urutan Eksekusi N4 → N5 → N6 → N7 di Google Colab

1. **N4 (`04_s1_archive.ipynb`)**: isi `GEE_PROJECT` & `EXECUTED_BY` pada sel Parameter, lalu `Runtime -> Run all`. Tunggu 7 task ekspor COG di GEE selesai (`COMPLETED`).
2. **N5 (`05_hotspot_polygons.ipynb`)**: isi `GEE_PROJECT` & `EXECUTED_BY`, lalu `Runtime -> Run all`. Notebook otomatis membaca parameter dari `fip_n4_s1_archive/manifest.json`. Tunggu task `fip_n5_inundation_hotspot_candidates` berstatus `COMPLETED` sehingga `inundation_hotspot_candidates.geojson` muncul di `MyDrive/fip_n5_hotspots/`.
3. **N6 (`06_exposure_inputs.ipynb`)**: jalankan **setelah N5 selesai** (karena Open Buildings v3 dibatasi pada poligon hotspot N5 + buffer 200 m). Tunggu 2 task ekspor (`karawang_open_buildings_hotspots` dan `worldpop_karawang_100m_32748`) berstatus `COMPLETED`.
4. **N7 (`07_qc_leafmap.ipynb`)**: jalankan untuk inspeksi visual poligon hotspot vs permukiman/sawah/tambak dan cek kewajaran bangunan & populasi sebelum unduh ke laptop.

### 4. Unduh hasil ke `data/inbox/`, finalisasi checksum, dan impor via CLI

Setelah seluruh task selesai dan lolos QA N7, unduh folder hasil dari `MyDrive/` ke `data/inbox/`:

- `MyDrive/fip_n4_s1_archive/` → `data/inbox/fip_n4_s1_archive/`
- `MyDrive/fip_n5_hotspots/` → `data/inbox/fip_n5_hotspots/`
- `MyDrive/fip_n6_exposure_inputs/` → `data/inbox/fip_n6_exposure_inputs/`

Finalisasi checksum SHA-256 pada `manifest.json`:

```powershell
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/fip_n4_s1_archive
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/fip_n5_hotspots
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/fip_n6_exposure_inputs
```

Lalu impor arsip raster N4 langsung ke katalog & TiTiler (N5 & N6 diimpor penuh pada Tahap P4):

```powershell
docker compose exec api uv run python -m app.cli import-external /data/inbox/fip_n4_s1_archive
```
