# Notebook Google Colab & Google Earth Engine (`notebooks/`)

Notebook di direktori ini menjalankan pemrosesan arsip berat di server **Google Earth Engine (GEE)** menggunakan akun GEE milik pemilik produk, lalu mengekspor hasilnya ke **Google Drive** bersama berkas `manifest.json` untuk diimpor ke platform melalui `external_import` (ADR-033, [PROTOTYPE_PLAN.md §5](../PROTOTYPE_PLAN.md)).

> **Kebijakan keamanan (ADR-033):** tidak ada kredensial/secret tertulis di notebook. Autentikasi memakai `ee.Authenticate()` interaktif milik pengguna di Colab.

---

## Daftar Notebook Tahap Awal (N0–N3)

| ID | Notebook | Input | Keluaran (di Google Drive) | Data Prototype |
|---|---|---|---|---|
| **N0** | `00_setup_and_aoi.ipynb` | PD-01 (`karawang_admin_aoi.geojson`) | `MyDrive/fip_n0_aoi/` (`karawang_admin_aoi.geojson`, `karawang_detection_aoi.geojson`, `manifest.json`) | AOI Wilayah |
| **N1** | `01_hydrological_units.ipynb` | Output N0 + HydroBASINS (`WWF/HydroSHEDS/v1/Basins/hybas_8`) | `MyDrive/fip_n1_hydro_units/` (`hydrological_units.geojson`, `karawang_hydro_aoi.geojson`, `manifest.json`) | **PD-02** |
| **N2** | `02_dem_terrain.ipynb` | Output N0 & N1 + `COPERNICUS/DEM/GLO30` + `MERIT/Hydro/v1_0_1` | `MyDrive/fip_n2_dem_terrain/` (COG `EPSG:32748`: DEM, slope, hillshade, elevasi relatif lokal, HAND + `manifest.json`) | **PD-03, PD-04** |
| **N3** | `03_rainfall_chirps.ipynb` | Output N1 + PD-01 (`karawang_districts.geojson`) + CHIRPS V3/V2 | `MyDrive/fip_n3_rainfall_chirps/` (CSV harian per sub-DAS & per kecamatan + `manifest.json`) | **PD-05** |

Notebook lanjutan (**N4–N7**: arsip Sentinel-1, poligon kandidat titik rawan, Google Open Buildings + WorldPop, QA Leafmap) akan ditambahkan di tahap P3 berikutnya.

---

## Cara Menjalankan di Google Colab (Repo Git Lokal)

Karena repositori memakai **Git lokal tanpa remote** (ADR-035), gunakan paket kecil `fip_colab_bundle.zip` agar Colab dapat mengimpor modul Python bersama `app.geoprocessing.gee` tanpa duplikasi kode:

### 1. Buat bundle Colab di laptop (sekali, atau saat modul `gee` diperbarui)

```powershell
.\scripts\pack_colab_bundle.ps1
```

Perintah ini menghasilkan `data/inbox/fip_colab_bundle.zip` (±1–3 MB) yang berisi modul `app/geoprocessing/gee`, `config/regions/karawang.json`, dan batas PD-01 Karawang.

### 2. Unggah ke Google Drive

Buat struktur folder berikut di Google Drive Anda:

```text
MyDrive/
├── flood-intelligence/
│   ├── code/
│   │   └── fip_colab_bundle.zip    <-- unggah ke sini
│   └── notebooks/
│       ├── 00_setup_and_aoi.ipynb  <-- unggah 4 notebook ini
│       ├── 01_hydrological_units.ipynb
│       ├── 02_dem_terrain.ipynb
│       └── 03_rainfall_chirps.ipynb
├── fip_n0_aoi/                     <-- otomatis dibuat saat N0 dijalankan
├── fip_n1_hydro_units/             <-- otomatis dibuat saat N1 dijalankan
├── fip_n2_dem_terrain/             <-- otomatis dibuat saat N2 dijalankan (syarat GEE Export: folder top-level)
└── fip_n3_rainfall_chirps/         <-- otomatis dibuat saat N3 dijalankan
```

### 3. Jalankan berurutan di Google Colab

1. Buka `00_setup_and_aoi.ipynb` dari Google Drive dengan **Google Colaboratory**.
2. Pada **sel Parameter** (sel kode pertama), isi `GEE_PROJECT = "<project-id-cloud-gee-anda>"` dan `EXECUTED_BY = "<nama-anda>"`.
3. Jalankan seluruh sel (`Runtime -> Run all`). Saat diminta, izinkan akses Google Drive dan selesaikan autentikasi GEE (`ee.Authenticate()`).
4. Ulangi berurutan untuk **N1** → **N2** → **N3**.
5. Pantau status task ekspor di tab **Tasks** pada [Google Earth Engine Code Editor](https://code.earthengine.google.com/) (atau sel monitor status di bagian akhir tiap notebook) hingga seluruhnya `COMPLETED`.

### 4. Unduh hasil ke `data/inbox/` dan finalisasi checksum

Setelah task ekspor selesai di Drive, unduh folder berikut dari root `MyDrive/` ke `data/inbox/` di laptop:

- `MyDrive/fip_n0_aoi/` → `data/inbox/n0_aoi/`
- `MyDrive/fip_n1_hydro_units/` → `data/inbox/n1_hydro_units/`
- `MyDrive/fip_n2_dem_terrain/` → `data/inbox/n2_dem_terrain/`
- `MyDrive/fip_n3_rainfall_chirps/` → `data/inbox/n3_rainfall_chirps/`

Lalu jalankan finalisasi checksum SHA-256 pada folder hasil ekspor GEE asinkron (`N2` & `N3`; `N0` & `N1` sudah memiliki checksum langsung dari Colab):

```powershell
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/n0_aoi --check-only
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/n1_hydro_units --check-only
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/n2_dem_terrain
uv run --project services/api python scripts/data/finalize_manifest.py data/inbox/n3_rainfall_chirps
```

Folder-folder tersebut siap diimpor ke PostGIS dan volume storage platform begitu CLI `external_import` (P2) selesai.
