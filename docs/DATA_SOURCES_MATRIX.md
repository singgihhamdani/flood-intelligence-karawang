# Matriks Sumber Data — Data Resmi (Real Pemda/BPBD/BIG) vs Data Open-Source

Dokumen ini menjadi rujukan tunggal (*single source of truth*) mengenai komposisi sumber data yang **aktif digunakan di database PostGIS** pada **Flood Intelligence Platform — Kabupaten Karawang**, membedakan secara transparan antara:
- **Data Resmi / Real Instansi (`Pemda / BPBD / BIG / DPUPR / RTRW 2025`)** — berstatus `prototype_source=false` dan `visibility=internal`.
- **Data Hibrida (`Resmi + Pelengkap Open-Source`)** — mencantumkan status `verified` vs `unverified` per fitur.
- **Data Observasi Satelit Publik (`ESA Copernicus / CHIRPS`)** — memang dirancang sebagai sumber satelit operasional.
- **Data Open-Source Prototype (`Non-resmi`)** — digunakan sementara sampai data resmi instansi tersedia.

---

## 1. Matriks Status Aktif per Layer & Modul Aplikasi

| Modul / Layer di Aplikasi | Kode | Kategori Sumber | Sumber Aktif di PostGIS | Skala / Volume Aktif | Status Validasi |
|---|---|---|---|---|---|
| **Batas Kabupaten, Kecamatan & Desa** (`karawang-admin-boundaries`) | `D-01` | **RESMI PEMDA** | Pemkab Karawang — Peta Dasar RTRW (`BATAS_ADMINISTRASI_AR.shp`, Ajudikasi 2015) | `1` Kab, `30` Kec, `309` Desa (`EPSG:4326`, 2D) | Terverifikasi (`passed`, menggantikan HDX) |
| **Jaringan Sungai, Irigasi & Drainase** (`karawang-rivers-osm`) | `D-09`, `D-22` | **RESMI BIG & PEMDA** | BIG Peta RBI 1:25.000 (`2.761`) + Irigasi DPUPR RTRW 2025 (`2.525`) + Drainase Primer/Sekunder DPUPR (`388`) | `5.674` segmen (`6.004,34 km`) | Terverifikasi (`passed`, menggantikan OSM) |
| **Arsip Kejadian Banjir Historis** (`karawang-flood-events`) | `D-10` | **RESMI BPBD** | BPBD Kab. Karawang: `33` titik survei GPS asli (`Titik_Banjir.shp` + kedalaman bersih `Titik_Kejadian_Banjir.shp`) + `268` rekap kejadian 2023–2025 | `301` kejadian (`33` exact, `265` desa, `3` kecamatan) | Terverifikasi (`passed`, mengaktifkan bukti E2 `confirmed`) |
| **Konteks Lahan Sawah & Tambak** (`karawang-rtrw2025-land-context`) | `D-14`, `D-15` | **RESMI PEMDA** | Basis Data Peta RTRW Kab. Karawang 2025 (`_3215_50KB_AR_PR_KABUPATENKARAWANG_2025`, skala 1:50.000) | `93` poligon Tambak/Pergaraman (`8.217 ha`), `774` KP2B/Pangan (`91.456 ha`), `1.051` Permukiman/Industri | Terverifikasi (`passed`, memperkaya konteks lahan hotspot) |
| **Fasilitas Penting & Evakuasi** (`karawang-critical-facilities-osm`) | `D-18` | **HIBRIDA (RESMI + OSM)** | **Resmi (`65`, `verified`):** `31` Kantor Pemda, `8` Tempat Evakuasi BPBD 2020, `6` Gardu Induk, `20` Stasiun/Terminal/Pelabuhan.<br>**Open-Source (`1.903`, `unverified`):** RS, Puskesmas, Klinik, Sekolah, Polisi, Damkar (OSM). | `1.968` titik (deduplikasi radius `75 m`) | Parsial (`65` verified, `1.903` unverified menunggu Dinkes/Disdik) |
| **Deteksi Genangan & Titik Rawan** (`karawang-s1-inundation-frequency`, `karawang-inundation-hotspots`) | `D-06`, `D-08` | **SATELIT PUBLIK + OLAHAN E1/E2/E3** | ESA Copernicus Sentinel-1 GRD **Dual-Pol `VV+VH` arsip penuh 9 tahun (`2017–2025`, `10 m`, `1.123` scene)** + ESA WorldCover + dikalibrasi dengan **FABDEM Bare-Earth (`D-03`)**, **Sungai Resmi RBI/DPUPR (`D-09`)**, **Masker Tambak/KP2B RTRW 2025 (`D-14/15`)**, dan **Bukti BPBD (`D-10`)** | `2.721` poligon kandidat (`2.530` di dalam Kab. Karawang, `10.502,6 ha`, MMU adaptif `1.500 m²` permukiman / `10.000 m²` sawah) | Terkalibrasi lokal (`v1-candidate`, `unvalidated`; Recall `33,3%`, Precision `40,9%`, F1 `36,7%`), **`11` lokasi terkonfirmasi E1+E2 BPBD** |
| **Curah Hujan Harian & Sub-DAS** (`karawang-rainfall-chirps`) | `D-04` | **SATELIT PUBLIK** | UCSB CHIRPS V3 Daily SAT (~5,5 km, agregasi zonal per sub-DAS & kecamatan) | Arsip harian penuh **`2017–2026`** (`3.621` hari, `434.520` baris; `10` sub-DAS + `30` kecamatan) | Estimasi satelit (belum dikalibrasi penakar hujan BMKG/BBWS) |
| **Batas DAS Citarum & Sub-DAS** (`citarum-hydrological-units`) | `D-02` | **OPEN-SOURCE PROTOTYPE** | WWF HydroSHEDS HydroBASINS Level 8 (mencakup hulu Bandung–Waduk–Hilir Karawang + DAS lokal) | Sub-DAS penuh hulu–hilir | Non-resmi (`prototype_source=true`) |
| **Elevasi DEM 3D, Lereng, Hillshade & HAND** (`karawang-dem-glo30`, `karawang-hand-merit`) | `D-03` | **OPEN-SOURCE PROTOTYPE (BARE-EARTH)** | **FABDEM 30 m Bare-Earth DTM** (`fathomdem.tif`, `float32`, `CC-BY-NC-SA 4.0`, bangunan & kanopi dihilangkan — menggantikan Copernicus GLO-30 DSM) & MERIT Hydro HAND (90 m, `CC-BY-NC 4.0`); jarak sungai dari RBI/DPUPR (`D-09`) | COG `EPSG:32748` | Non-komersial (`v0.2-fabdem`); **sunset gate ADR-037** wajib diganti DEMNAS resmi BIG (`Float32`, ±8 m) sebelum komersialisasi/serah terima |
| **Jejak Bangunan 3D** (`karawang-buildings-openbuildings`) | `D-16` | **OPEN-SOURCE PROTOTYPE** | Google Research Open Buildings v3 (`confidence ≥ 0,65`, ekstrusi default `4,5 m` non-LiDAR) | Poligon MVT di sekitar hotspot | Estimasi ML non-resmi (`prototype_source=true`) |
| **Estimasi Populasi Grid** (`karawang-worldpop-100m`) | `D-17` | **OPEN-SOURCE PROTOTYPE** | WorldPop Global Project 100 m (2020) | Grid 100 m (`EPSG:32748`) | Estimasi model non-resmi (`prototype_source=true`) |
| **Simulasi Hidrodinamika 2D/3D (FR-17 Tingkat C)** (`karawang-sfincs-feb2023-pilot`) | `FR-17C` | **SIMULASI EKSPLORASI (PROTOTYPE)** | Solver nyata **Deltares SFINCS v2.5.0** pada grid 100 m berbasis **FABDEM 30 m (`D-03`)** + **Sungai RBI/DPUPR (`D-09`)** + **WorldCover 10 m Manning** + **Hujan CHIRPS V3 Feb 2023 (`D-04`)** + batas pasang Laut Jawa & debit hulu eksploratif (engine-agnostic; mendukung impor **HEC-RAS 2D** via `package_hecras_2d.py`) | `17` frame langkah waktu 6-jam (`depth_max`, `velocity_max`, `depth_t000..t016` Float32 COG `EPSG:32748`) | **`uncalibrated` (`is_operational=false`)** — menunggu debit/TMA resmi BBWS (`D-11/D-20`), penampang tanggul (`D-21`), dan pasang surut BIG (`D-25`) |

> **Dataset Lama yang Sudah Diarsipkan (`status = 'archived'`):** `karawang-admin-boundaries-hdx-cod-ab` (HDX), `karawang-rivers-osm` (OSM), dan `karawang-critical-facilities-osm` (OSM murni) tetap tersimpan sebagai riwayat audit tetapi tidak lagi dipakai pada layer peta maupun penghitung dataset aktif.

---

## 2. Katalog Berkas Lokal `data/data/` — Mana yang Dipakai vs Dikecualikan

### A. Berkas yang **Dipakai** (Diimpor Resmi ke PostGIS)
1. `a. Batas Administrasi/BATAS_ADMINISTRASI_AR.shp` → **`D-01`** (309 desa Ajudikasi + 1 poligon `Area Tidak Terdefinisi` di Kec. Pangkalan digabung ke batas kecamatan/kabupaten).
2. `c) Jaringan Prasarana Eksisting/4) Jaringan Sumber Daya Air/a) Sumber Air/Sungai_RBI25K.shp` → **`D-09`**.
3. `Basis Data Peta RTRW Kabupaten Karawang.gdb`:
   - `_3215_50KB_LN_SR_SDA_KABUPATENKARAWANG_2025` (Irigasi Primer/Sekunder/Tersier DPUPR 2020) → **`D-09`**.
   - `_3215_50KB_LN_SR_PRASARANALAIN_KABUPATENKARAWANG_2025` (khusus `Jaringan Drainase Primer` & `Sekunder`, mengecualikan `10.680` pipa PDAM) → **`D-22`**.
   - `_3215_50KB_PT_SR_PRASARANALAIN_KABUPATENKARAWANG_2025` (khusus `Tempat Evakuasi Bencana` BPBD 2020) → **`D-18`**.
   - `_3215_50KB_PT_SR_TRANSPORTASI_KABUPATENKARAWANG_2025` (Stasiun, Terminal, Pelabuhan) → **`D-18`**.
   - `_3215_50KB_AR_PR_KABUPATENKARAWANG_2025` (KP2B/Tanaman Pangan, Perikanan Budi Daya, Pergaraman, Permukiman/Industri) → **`D-14` & `D-15`**.
4. `a. Batas Administrasi/Kantor_Pemerintahan.shp` & `.../e) Gardu Induk/Gardu_Induk.shp` → **`D-18`**.
5. `Data_Bencana/Titik_Banjir.shp` (33 titik GPS asli) + `2_Lokasi_Historis_Bencana/Titik_Kejadian_Banjir.shp` (kedalaman bersih) + `Kejadian_Banjir_Rekap_2023_2025_centroid_desa_tabel.csv` (268 baris rekap BPBD 2023–2025) → **`D-10`**.
6. `1_Peta_Bahaya/fathomdem.tif` (FABDEM 30 m bare-earth DTM, `float32`, `EPSG:3395`, `CC-BY-NC-SA 4.0`) → dikonversi ke COG `EPSG:32748` + turunan lereng, hillshade, elevasi relatif lokal 500 m, dan jarak sungai RBI/DPUPR via `scripts/data/prepare_fabdem_terrain.py` untuk meningkatkan DEM prototipe dari GLO-30 DSM ke bare-earth DTM (tetap tunduk pada sunset gate ADR-037 ke DEMNAS resmi BIG `Float32`).

### B. Berkas yang **Sengaja Dikecualikan** (Alasan Teknis & Tata Kelola)
| Berkas di `data/data/` | Alasan Pengecualian |
|---|---|
| `1_Peta_Bahaya/Indeks_Banjir_update.tif` & `GFI_Original.tif` | Dikecualikan sesuai [DATA_REQUIREMENTS.md §2](DATA_REQUIREMENTS.md) dan evaluasi ROC-AUC lokasi kejadian vs non-kejadian sebesar `0,382` (rata-rata `0,462 ± 0,068` — belum membedakan lokasi banjir vs bukan banjir). |
| `indonesia-geospasial.com DEMNAS_jawabali/DEMJAWABALI1.jp2` | Dikecualikan karena format JPEG2000 *lossy* (`Creversible=false`), tipe data `int16` (pembulatan elevasi 1 meter berundak), artefak *ringing* `-32768`, dan ukuran blok raksasa tidak cocok untuk hidrolika dataran rendah; diganti permintaan DEMNAS resmi BIG `Float32` GeoTIFF. |
| `a) Fisik dan Sosial/05) .../Daerah_Aliran_Sungai_AR.shp` | Hanya memuat 4 poligon DAS makro yang terpotong batas administratif Kab. Karawang (tanpa sub-DAS dan tanpa wilayah hulu Citarum hingga Bandung–Waduk). |
| `a) Fisik dan Sosial/10) .../Jumlah_dan_Kepadatan_Penduduk_AR.shp` | Hanya tingkat kecamatan (30 baris) dengan data tahun 2015 & proyeksi 2031; belum tingkat desa terbaru BPS/Dukcapil. |
| `.../e) Jaringan Evakuasi Bencana/rawan_banjir.shp` | Hanya 30 poligon batas kecamatan yang seluruhnya dilabeli seragam `'Resiko Banjir'` (sumber 2006). |
| `Bangunan_Irigasi_2018.shp`, `Saluran_Irigasi_2018.shp`, `DI_Sawah_Irigasi_2018.shp` | Tidak memiliki file proyeksi `.prj` (`missing-crs`, ditolak QA ADR-006) dan sudah digantikan versi lebih mutakhir ber-CRS lengkap di GDB RTRW 2025. |
| `28` tabel `T_1_*` s.d. `T_8_*` di dalam GDB | Tabel internal *topology dirty areas / errors* ArcGIS, bukan layer tematik. |

---

## 3. Peta Jalan Penggantian Data Open-Source yang Tersisa (Menuju 100% Resmi Pemda)

Untuk menggantikan komponen open-source yang masih tersisa (lihat formulir permintaan resmi pada [PERMINTAAN_DATA_PEMDA.md](product-knowledge/PERMINTAAN_DATA_PEMDA.md)):

1. **`D-02` Batas DAS & Sub-DAS Citarum Hulu–Hilir:** Minta poligon DAS/Sub-DAS resmi dari **KLHK (BPDAS / SIGAP)** atau **BBWS Citarum** untuk menggantikan `HydroBASINS L8`.
2. **`D-03` DEM Resolusi Tinggi (Sunset Gate ADR-037):** Unduh **DEMNAS resmi BIG (`Float32` GeoTIFF, ±8 m)** dari portal Tanah Air BIG (atau survei DTM/LiDAR daerah) untuk menggantikan `FABDEM (30 m, CC-BY-NC-SA 4.0)` sekaligus menghitung **HAND internal** (menghapus ketergantungan lisensi non-komersial `FABDEM` dan `MERIT Hydro CC-BY-NC 4.0`).
3. **`D-11` & `D-12` Observasi Lapangan:** Data seri waktu **Pos TMA Sungai & Operasi/Outflow Waduk** (**BBWS Citarum & PJT II**) serta **Penakar Hujan Harian/Jam** (**BMKG & BBWS**) untuk kalibrasi CHIRPS dan membuka modul monitoring/skenario HAND.
4. **`D-16`, `D-17`, `D-18` Paparan Resmi:** Tapak bangunan resmi (**ATR-BPN / Dinas PUPR / PBB**), jumlah penduduk terbaru per desa (**BPS / Dukcapil**), serta titik resmi RS/Puskesmas (**Dinkes**) dan Sekolah (**Disdik**).
