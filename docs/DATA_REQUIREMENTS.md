# DATA REQUIREMENTS — Flood Intelligence Platform (Pilot Kabupaten Karawang)

| Item | Detail |
|---|---|
| Versi dokumen | 0.4 (revisi audit 25 Des 2026 — sinkron dengan PRD v1.1 mandiri & data resmi Pemda/BPBD) |
| Sumber | [PRD_Flood_Intelligence_Kabupaten_Karawang.md](../PRD_Flood_Intelligence_Kabupaten_Karawang.md) (PRD v1.1 mandiri) |
| Status umum | **Tahap Prototype + Integrasi Awal Data Resmi Pemda/BPBD Karawang.** Dataset `D-01`, `D-09/D-22`, `D-10`, `D-14/D-15`, dan sebagian `D-18` telah berstatus `Tersedia` (lihat [DATA_SOURCES_MATRIX.md](DATA_SOURCES_MATRIX.md) & [pemda-karawang-official-datasets.md](datasets/pemda-karawang-official-datasets.md)). Raster indeks bahaya banjir 30 m dari pekerjaan sebelumnya tetap **tidak digunakan** (§2). |

> Aturan: bila data tidak tersedia, aplikasi menampilkan **"Data belum tersedia"** beserta kebutuhan datanya. Tidak ada data pengganti fiktif. Data uji hanya boleh berupa **DEMO DATA** sintetis berlabel jelas.

---

## 1. Status Legend

| Status | Arti |
|---|---|
| `Perlu verifikasi` | Kandidat sumber diketahui (umumnya koleksi GEE/data terbuka); ketersediaan, periode, band, lisensi, resolusi efektif harus dicek |
| `Perlu diperoleh` | Harus diminta/diunduh dari instansi atau penyedia |
| `Tersedia` | Sudah diperoleh, lolos QA, terdaftar di katalog dengan metadata lengkap |

---

## 2. Data Olahan Pribadi dari Pekerjaan Sebelumnya — Tidak Digunakan

Data olahan sendiri di `U:\Project\Banjir` (batas 30 kecamatan RTRW 2021 hasil olah ulang, raster indeks bahaya banjir 30 m `Indeks_Banjir_update.tif` / `GFI_Original.tif`, data bulanan 3 pos hujan olahan pribadi, serta *lookup matrix* proxy kedalaman/lead time dan data mock TMA) **tidak digunakan** di platform ini (ADR-031).

> **Klarifikasi aset resmi Pemda (`D-18`):** `31` titik kantor pemerintahan yang aktif di layer fasilitas (`Kantor_Pemerintahan.shp`) diambil langsung dari paket Peta Dasar RTRW resmi Pemkab Karawang (`data/data/a. Batas Administrasi/`), **bukan** dari berkas olahan pribadi `U:\Project\Banjir`, dan dilengkapi audit checksum SHA-256 pada [pemda-karawang-official-datasets.md](datasets/pemda-karawang-official-datasets.md).

---

## 3. Inventaris Kebutuhan Data

### 3.1 Data dasar (blocking Phase 2–3)

| # | Kebutuhan | Kandidat sumber | Format | Penggunaan | Prioritas | Status | Fase |
|---|---|---|---|---|---|---|---|
| D-01 | Batas kabupaten, kecamatan, **desa/kelurahan** Karawang | BIG (Ina-Geoportal), BPS, Pemkab Karawang | GeoPackage/Shapefile + `.prj` | Wilayah administratif, AOI deteksi, filter, agregasi per desa | **Must — kritis** | **Tersedia** (Ajudikasi 2015, kode wilayah dipadankan) | 2 |
| D-02 | **Batas DAS Citarum & sub-DAS** + DAS lokal yang melintasi Karawang (Cilamaya, Ciasem/Cikaranggelam, pembuang utara) | KLHK / BPDAS, BBWS Citarum; alternatif prototype: HydroBASINS L8 | Poligon | Wilayah hidrologis, ringkasan hujan per sub-DAS | **Must — kritis** | **Tersedia (Prototype — HydroBASINS L8)**; resmi KLHK/BBWS perlu diperoleh | 2 |
| D-03 | DEM & HAND | **Target resmi/v1:** **DEMNAS BIG** (±8 m, datum EGM2008) untuk Karawang & HAND internal; **aktif prototype:** `COPERNICUS/DEM/GLO30` (30 m) + `MERIT/Hydro/v1_0_1` (90 m, `CC-BY-NC 4.0`) | GeoTIFF COG (`EPSG:32748`) | Terrain 3D (Tingkat A), slope, hillshade, indikator fisik E3 | Must | **Tersedia (Prototype — GLO-30 & MERIT)**; **DEMNAS BIG wajib sebelum produksi/komersial** | 3 |
| D-04 | Curah hujan historis | `UCSB-CHC/CHIRPS/V3/DAILY_SAT` (±0,05°) | Koleksi GEE → CSV zonal | Hujan harian per sub-DAS & kecamatan (prototype: 3 thn; v1: arsip penuh ≥ 2017) | Must | **Tersedia (Satelit — CHIRPS V3, 3 thn)** | 3 |
| D-05 | Estimasi hujan temporal rapat | `NASA/GPM_L3/IMERG_V07` (±0,1°, 30 menit) | Koleksi GEE | Hujan sub-harian (MVP) | Should | Perlu verifikasi (jenis run & latensi) | 3B–4 |
| D-06 | Citra radar | `COPERNICUS/S1_GRD` (10 m, VV/VH) | Koleksi GEE → COG | Arsip deteksi untuk titik rawan & deteksi per kejadian (baseline ≥ 2017; v1: arsip penuh ≥ 2017 dual-pol) | Must | **Tersedia (Satelit — S1 GRD, v0-prototype)** | 3 |
| D-07 | Air permukaan permanen/musiman | `JRC/GSW1_4/GlobalSurfaceWater` | Koleksi GEE → COG | Mask air permanen; membantu identifikasi tambak | Must | **Tersedia (Publik — JRC GSW 1.4)** | 3 |
| D-08 | Tutupan lahan | `ESA/WorldCover/v200` (10 m); `GOOGLE/DYNAMICWORLD/V1` | Koleksi GEE → COG | Konteks lahan titik rawan & flag deteksi (diperkaya RTRW 2025 D-14/D-15) | Must (untuk penanganan sawah) | **Tersedia (Publik — WorldCover v200)** | 3 |
| D-09 | Sungai, saluran irigasi utama, waduk | BIG (RBI), BBWS Citarum, PJT II; pelengkap OSM | Garis/poligon | Layer hidrologi, indikator jarak ke sungai, konteks | Must | **Tersedia** (RBI 25K + Irigasi & Drainase RTRW 2025) | 2–3 |

### 3.2 Data monitoring & kejadian (Phase 4)

| # | Kebutuhan | Kandidat sumber | Penggunaan | Prioritas | Status |
|---|---|---|---|---|---|
| D-10 | Kejadian banjir/genangan historis | BPBD Kab. Karawang, BNPB (DIBI); pelengkap berconfidence rendah: berita | Bukti E2 titik rawan, validasi deteksi, Flood History | Must | **Tersedia** (BPBD 33 titik lapangan + 268 rekap 2023–2025) |
| D-11 | **Muka air sungai (TMA) & operasi waduk/bendung** — pos simpul wajib: **Outflow Waduk Jatiluhur**, **Bendung Curug** (bagi Tarum Barat/Utara/Timur), **Bendung Walahar**, **Cibeet (Karangligar/Cariu)**, dan **Citarum Tanjungpura** | BBWS Citarum, Perum Jasa Tirta II | Seri waktu (CSV/API) + metadata datum vertikal | Tampilan observasi TMA & outflow, konteks *backwater* Citarum–Cibeet, validasi kejadian, input Tingkat C | **Should** (naik dari Later) | Perlu diperoleh |
| D-12 | Penakar hujan harian/jam | BMKG, BBWS Citarum, PJT II (pos di DAS Citarum) | Seri waktu | Validasi CHIRPS/IMERG harian | Should | Perlu diperoleh |
| D-13 | Citra optik | `COPERNICUS/S2_SR_HARMONIZED` | Koleksi GEE | Bukti pendukung review (bila tidak berawan) | Should | Perlu verifikasi |
| D-14 | Peta lahan sawah / LP2B | Kementan / Dinas Pertanian / BIG / RTRW 2025 | Poligon | Mask sawah yang lebih akurat daripada tutupan lahan global | Should | **Tersedia** (RTRW 2025 KP2B & LP2B) |
| D-15 | Peta tambak | KKP / BIG / RTRW 2025 | Poligon | Mask tambak pesisir utara | Should | **Tersedia** (RTRW 2025 Perikanan Budi Daya & Pergaraman) |
| D-25 | **Pasang surut pesisir utara Karawang** *(dimajukan konteks ke Phase 4)* | BIG (stasiun pasang surut terdekat) / Pushidrosal | Seri waktu + datum vertikal (MSL/LWS → EGM2008) | Konteks pembeda rob vs luapan sungai di pesisir utara (Phase 4) & batas hilir *compound flooding* SFINCS (Phase 5) | Should (konteks Phase 4) / Must (Phase 5) | Perlu diperoleh |

### 3.3 Data exposure (Phase 4)

| # | Kebutuhan | Kandidat sumber | Penggunaan | Prioritas | Status |
|---|---|---|---|---|---|
| D-16 | Footprint bangunan | Pemkab Karawang (resmi); **aktif prototype:** Google Open Buildings v3 (`confidence ≥ 0,65`) | Exposure bangunan di titik rawan; konteks lahan permukiman; bangunan 3D | Should | **Tersedia (Prototype — Open Buildings v3)**; resmi Pemda perlu diperoleh |
| D-17 | Populasi | BPS per desa (resmi); **aktif prototype:** WorldPop 100 m (2020) | Exposure penduduk (estimasi) | Should | **Tersedia (Prototype — WorldPop 100 m)**; resmi BPS per desa perlu diperoleh |
| D-18 | Fasilitas penting | Pemkab; Kemenkes (RS/puskesmas); data sekolah; OSM | Exposure fasilitas | Should | **Parsial (Hibrida)** — 65 titik resmi Pemda/BPBD + OSM faskes/sekolah |
| D-19 | Jaringan jalan | OSM; Pemkab/PUPR | Ruas jalan tergenang di titik rawan | Could | Perlu diperoleh |

### 3.4 Data fase lanjutan (Phase 5 — gerbang model & peringatan)

| # | Kebutuhan | Kandidat sumber | Penggunaan |
|---|---|---|---|
| D-20 | Debit & lengkung debit (rating curve) | BBWS Citarum, PJT II | Kalibrasi HEC-HMS |
| D-21 | Geometri & penampang sungai, elevasi tanggul & saluran irigasi bertanggul | BBWS Citarum / PJT II / survei | Model 2D **SFINCS** (*subgrid levees/weirs*) & **HEC-RAS 2D** (Citarum hilir, Curug–Walahar–Cibeet) |
| D-22 | Jaringan drainase & saluran irigasi detail (dimensi & struktur pintu air) | Pemkab, PJT II | Model drainase/genangan lokal & *subgrid structures* SFINCS *(garis eksisting RTRW sudah tersedia di D-09)* |
| D-23 | DEM detail perkotaan (LiDAR/DTM *bare-earth*) | BIG / Pemkab / survei | Simulasi kedalaman & kecepatan (FR-17 Tingkat C) |
| D-24 | Aturan operasi waduk & bendung (Jatiluhur, Curug, Walahar) | PJT II / BBWS | Skenario pelepasan waduk & bagi air irigasi |
| D-25 | Pasang surut & potensi *land subsidence* pesisir utara | BIG / Pushidrosal / InSAR | Batas hilir *compound flooding* SFINCS (konteks dasar dimajukan ke Phase 4) |
| D-26 | Data kerentanan sosial-ekonomi | BPS | Komponen vulnerability risk (FR-10) |
| D-27 | Sistem pemantauan/peringatan yang sudah ada di DAS Citarum | BBWS Citarum, PJT II, BMKG | Integrasi (hindari duplikasi) |

> **Sunset Gate Lisensi Non-Komersial (Keputusan 25 Des 2026):** Proyek saat ini berkategori **non-komersial** hingga serah terima Pemda sehingga `MERIT Hydro` (`CC-BY-NC 4.0`) boleh dipakai khusus pada tahap prototype/riset internal. **Wajib sebagai syarat *go-live* produksi atau kontrak/pengadaan instansi:** mengganti `MERIT Hydro` dengan HAND internal yang dihitung dari **DEMNAS BIG (±8 m)** (atau DTM resmi) agar bebas hambatan lisensi non-komersial.

---

## 4. Keterbatasan yang Wajib Ditampilkan

| Dataset | Keterbatasan |
|---|---|
| CHIRPS | Grid ±5,5 km; estimasi, bukan pengukuran langsung; tidak menggambarkan variasi antar-desa |
| IMERG | Grid ±10 km; estimasi; latensi bergantung jenis run |
| Hujan hulu DAS | Hubungan dengan banjir di Karawang dimoderasi operasi waduk — **tidak boleh dibaca sebagai indikator langsung banjir hilir** |
| DEM 30 m | Model permukaan (memuat bangunan/vegetasi); kesalahan vertikal beberapa meter — sebanding dengan relief dataran Karawang |
| Sentinel-1 | Genangan singkat dapat terlewat di antara lintasan; sawah tergenang & tambak menyerupai banjir; kawasan padat kurang andal |
| Titik rawan genangan | Ringkasan bukti historis, **bukan probabilitas atau prediksi** |
| Hasil olahan notebook (Colab) | Sah dipakai bila disertai manifest (versi notebook, parameter, koleksi, periode) dan lolos QA import (ADR-033) |
| Populasi grid | Estimasi model, bukan jumlah warga aktual |

---

## 5. Kriteria Penerimaan Data

Sebelum `Tersedia`, setiap dataset wajib memiliki: identitas sumber, lisensi (boleh "belum diverifikasi" hanya untuk penggunaan internal), **CRS terdefinisi** (file tanpa CRS ditolak), cakupan spasial/temporal, resolusi, QA lulus (geometri, extent terhadap AOI, nilai kosong, duplikasi, rentang tanggal, rentang nilai fisik), dan dataset card di `docs/datasets/<slug>.md`.

### 5.1 Templat import kejadian banjir (D-10)

| Kolom | Wajib | Keterangan |
|---|---|---|
| `title` | ✔ | Judul singkat |
| `event_start` | ✔ | ISO 8601; WIB bila zona waktu tidak disebut |
| `event_end` | | |
| `time_precision` | ✔ | `exact` / `date` / `month` / `year` / `unknown` (`unknown` bila hanya tanggal pencatatan survei, bukan tanggal banjir) |
| `latitude`+`longitude` **atau** `geometry_wkt` **atau** `desa_code` | ✔ (salah satu) | Bila hanya nama desa → `location_precision=village` |
| `location_precision` | ✔ | `exact` / `approximate` / `street` / `village` / `district` |
| `location_description` | | Dusun/RT/RW/jalan |
| `source_type` | ✔ | `bpbd` / `bnpb` / `pemda` / `field_survey` / `news_media` / `community` / `other` |
| `source_reference` | ✔ | Nomor laporan / judul dokumen / judul berita |
| `source_url` | | |
| `reported_depth_cm` | | Hanya bila disebut sumber |
| `reported_impacts` | | Angka dampak sebagaimana dilaporkan sumber |
| `description` | | |

### 5.2 Muka air, waduk/bendung (`D-11`), & pasang surut (`D-25`)
Kode & nama pos, koordinat (`EPSG:4326`), **simpul hidrologi** (`jatiluhur_outflow`, `curug`, `walahar`, `cibeet`, `tanjungpura`, `coastal_tide`), **datum vertikal asli** (lokal/MSL/LWS) **beserta offset konversi ke `EGM2008`**, elevasi nol papan duga, interval pencatatan, satuan, ambang status resmi (bila ada, beserta instansi penetapnya), penanda data hilang, dan zona waktu (`Asia/Jakarta`).

---

## 6. Matriks Ketergantungan Fitur ↔ Data

| Fitur | Data wajib | Perilaku bila belum ada |
|---|---|---|
| Peta Karawang & DAS | D-01, D-02 | Basemap + bbox perkiraan berlabel; layer "Data belum tersedia" |
| Filter desa | D-01 (desa) | Filter hanya sampai kecamatan, dengan keterangan |
| Terrain & 3D Tingkat A | D-03 | 3D dinonaktifkan dengan keterangan |
| Hujan per sub-DAS / kecamatan | D-02 / D-01, D-04/D-05 | "Data belum tersedia" |
| **Titik rawan genangan** | D-01, D-06, D-07, D-08 (+D-03 untuk E3, D-10 untuk kelas `confirmed`) | Tanpa D-10: kelas maksimum `satellite_indicated`; tanpa D-03: E3 tidak dihitung |
| Deteksi per kejadian | D-06, D-07, D-08 | Job tidak dapat dijalankan; alasan ditampilkan |
| Muka air & waduk | D-11 | Panel "Data belum tersedia" + instansi sumber |
| Exposure | D-16/D-17/D-18 + titik rawan | Per jenis exposure "Data belum tersedia" |
| Risk per desa | D-01 desa, titik rawan, ≥1 exposure | Komponen hilang dicantumkan |
| 3D Tingkat B (Replay Historis) | D-06/FR-07 terverifikasi, D-10 (+ D-11/D-04 opsional konteks) | Opsi dinonaktifkan *(tanpa skenario luasan HAND — ADR-037)* |
| 3D Tingkat C (*Compound Flooding* SFINCS / HEC-RAS import), forecasting, peringatan | D-03 (DEMNAS)/D-23, D-20–D-25, metode & validasi, otorisasi | "Coming later" + daftar prasyarat |

---

## 7. Rencana Pengumpulan Data (track paralel — mulai sekarang)

| Langkah | Target |
|---|---|
| Konfirmasi Google Cloud project + registrasi Earth Engine (kategori penggunaan) — **disiapkan pemilik produk**. Bucket GCS + service account baru dibutuhkan untuk otomasi Phase 3B | Sebelum Phase 3A |
| Permintaan batas desa resmi (BIG/BPS/Pemkab) | Sebelum Phase 2 selesai |
| Permintaan batas DAS/sub-DAS Citarum (KLHK/BPDAS/BBWS) | Sebelum Phase 2 selesai |
| Registrasi & unduh DEMNAS area Karawang | Phase 3 |
| Penetapan periode arsip Sentinel-1 & hujan | Sebelum Phase 3 |
| Permintaan data kejadian (BPBD Karawang, BNPB) dengan templat §5.1 | Sebelum Phase 4 |
| Permintaan data muka air & operasi waduk (BBWS Citarum, PJT II) | Sebelum Phase 4 |
| Pemeriksaan lisensi bangunan/populasi | Sebelum Phase 4 |
| Inventaris sistem pemantauan/peringatan yang sudah ada di DAS Citarum (D-27) | Sebelum Phase 5 |

---

## 8. Kebijakan DEMO DATA

- Hanya untuk menguji fungsi UI sebelum data nyata tersedia.
- Sintetis dan jelas tidak menyerupai data nyata (mis. grid uji 1 km di atas bbox Karawang). **Tidak ada** titik rawan, kejadian, atau genangan palsu.
- `data_origin='demo'`, `is_demo=true`, nama diawali `DEMO —`, badge **DEMO DATA**; dimuat lewat CLI eksplisit; diblokir bila `ALLOW_DEMO_DATA=false`.

---

## 9. Sumber Unduhan Publik untuk Prototype

Keputusan pemilik produk (16 Des 2026): **untuk keperluan prototype boleh memakai sumber publik non-resmi** (ADR-035). Setiap dataset dari sumber ini diberi label **"Sumber non-resmi (prototype)"**, berstatus `visibility=internal`, tidak boleh dipublikasikan, dan diganti saat data resmi tersedia. ID koleksi GEE dan ketentuan lisensi **diverifikasi ulang saat dipakai** dan dicatat di dataset card.

### 9.1 Rekomendasi per kebutuhan

| Kebutuhan | Pilihan prototype (direkomendasikan) | Alternatif / pembanding | Jalur resmi (gratis, paralel) | Catatan |
|---|---|---|---|---|
| D-01 Batas kabupaten, kecamatan, desa | **HDX — Indonesia Subnational Administrative Boundaries (COD-AB)**, admin 0–4 (sampai desa/kelurahan), Shapefile/GDB/GeoJSON. https://data.humdata.org/dataset/indonesia-subnational-administrative-boundaries | OSM batas administrasi (Overpass untuk bbox Karawang) sebagai pembanding geometri | **BIG Ina-Geoportal** https://tanahair.indonesia.go.id — registrasi akun gratis, menu *Unduh Data* (batas wilayah desa/kelurahan) | Cek tahun edisi & lisensi pada metadata resource HDX (umumnya CC BY; sebagian COD memakai varian CC BY-IGO). geoBoundaries untuk Indonesia umumnya hanya sampai ADM2, sehingga tidak cukup |
| D-02 Batas DAS Citarum & sub-DAS | **HydroBASINS** di GEE (`WWF/HydroSHEDS/v1/Basins/hybas_<level>`): gabungkan poligon level 7–8 yang membentuk DAS Citarum; atau delineasi dari arah aliran HydroSHEDS dengan titik outlet di muara Citarum (notebook Colab) | DAS lokal (mis. Cilamaya) dengan cara yang sama | **KLHK — Geoportal SIGAP**, layer Daerah Aliran Sungai (web service ArcGIS/WMS, diekspor via QGIS) | HydroBASINS boleh untuk penggunaan komersial dengan atribusi (Lehner & Grill 2013); batasnya hasil model global, tidak persis sama dengan batas DAS resmi |
| D-03 DEM | `COPERNICUS/DEM/GLO30` / `USGS/SRTMGL1_003` di GEE | — | **DEMNAS BIG** (±8 m), registrasi gratis di Ina-Geoportal | DEMNAS sangat disarankan untuk Karawang yang datar |
| D-09 Sungai & saluran | **OSM `waterway=*`** (Overpass untuk bbox Karawang; Geofabrik Java bila perlu cakupan DAS) | HydroRIVERS di GEE untuk skala DAS | BIG RBI (Ina-Geoportal); BBWS Citarum | Ekstrak Geofabrik Java ±0,9 GB (PBF) / ±2,2 GB (SHP) — terlalu besar untuk drive U:, gunakan Overpass atau simpan di C: |
| D-16 Bangunan | **Google Open Buildings v3** di GEE (`GOOGLE/Research/open-buildings/v3/polygons`, ada skor confidence) | OSM `building=*`; Overture Maps | Pemkab Karawang | Lisensi CC BY 4.0 / ODbL — verifikasi di katalog |
| D-17 Populasi | **WorldPop** 100 m di GEE (`WorldPop/GP/100m/pop`) | GHSL GHS-POP di GEE | BPS (jumlah penduduk per kecamatan/desa sebagai pembanding) | Estimasi model, bukan pencacahan |
| D-18 Fasilitas penting | **OSM** (`amenity=hospital/clinic/school/townhall`, `healthcare=*`) via Overpass | — | Kemenkes, data sekolah, Pemkab | Kelengkapan OSM bervariasi, perlu dicek |
| D-10 Kejadian banjir | **BNPB DIBI** (https://dibi.bnpb.go.id) — rekap kejadian per kabupaten | Berita (confidence rendah) | BPBD Kabupaten Karawang | Umumnya tingkat kabupaten/kecamatan; presisi lokasi dicatat jujur |
| D-04–D-08 | Koleksi GEE sesuai §3.1 | — | — | Akun GEE pemilik produk sudah siap |

### 9.2 Cara pengambilan
- **Sumber GEE** (DEM, HydroBASINS, Open Buildings, WorldPop, CHIRPS, IMERG, Sentinel-1, JRC, WorldCover): diproses dan diekspor dari notebook Colab bersama manifest (ADR-033).
- **Sumber file** (HDX, OSM/Overpass): diunduh oleh skrip di `scripts/data/` (URL, tanggal unduh, dan checksum dicatat), dipotong ke wilayah Karawang/DAS, lalu diimpor lewat job `vector_import`. File mentah tidak disimpan di Git.
- **Jalur resmi** (BIG, KLHK, DEMNAS) memerlukan login/registrasi oleh pemilik produk. Bila diunduh, file dapat diserahkan untuk diimpor dan menggantikan data prototype.
