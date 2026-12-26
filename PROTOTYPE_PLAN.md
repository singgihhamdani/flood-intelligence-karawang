# PROTOTYPE PLAN — Flood Intelligence Platform (Kabupaten Karawang)

| Item | Detail |
|---|---|
| Versi | 0.3 — disinkronkan pasca-integrasi data resmi Pemda/BPBD & audit 25 Des 2026 |
| Tanggal | 25 Desember 2026 *(baseline awal 16 Des 2026)* |
| Dasar | [PRD_Flood_Intelligence_Kabupaten_Karawang.md](PRD_Flood_Intelligence_Kabupaten_Karawang.md) (PRD v1.1 mandiri), [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), ADR-001 s.d. ADR-039 |
| Lingkungan | Local development (laptop RAM ±8 GB), Git lokal, akun GEE milik pemilik produk |
| Data | Sumber publik (sebagian non-resmi) sesuai [DATA_REQUIREMENTS.md §9](docs/DATA_REQUIREMENTS.md) — **berlabel prototype, tidak untuk publikasi** |

> Prototype adalah **irisan vertikal** dari platform penuh: dibangun dengan stack, skema data, dan prinsip yang sama sehingga kodenya **tidak dibuang** saat lanjut ke MVP. Yang dikurangi adalah cakupan fitur dan infrastruktur, bukan kualitas data.

---

## 1. Tujuan Prototype

Menjawab satu pertanyaan utama secara end-to-end dengan data nyata yang tersedia publik:

> **"Di mana titik rawan genangan di Kabupaten Karawang, seberapa kuat buktinya, dan apa yang terpapar di sana?"**

Prototype berhasil bila pengguna dapat:
1. Membuka peta Karawang (2D/3D) dengan batas kecamatan/desa dan DAS Citarum.
2. Melihat **titik rawan genangan** hasil arsip Sentinel-1, dengan kelas bukti, frekuensi, tanggal deteksi, dan konteks lahan (permukiman/sawah/tambak).
3. Membuka detail titik rawan: alasan klasifikasi, indikator fisik, **paparan** (bangunan, penduduk estimasi, fasilitas).
4. Memberi review (konfirmasi/tolak) dengan alasan yang tercatat.
5. Melihat **peringkat desa** dan **curah hujan per sub-DAS** untuk periode tertentu.
6. Melihat **katalog data**: sumber, periode, resolusi, lisensi, label "non-resmi (prototype)".

### Bukan tujuan prototype
- Deployment VPS, HTTPS, backup produksi.
- Forecasting, early warning, model hidraulika, angka kedalaman genangan.
- Ingest otomatis terjadwal (hujan harian) dan job yang dipicu dari UI.
- Manajemen pengguna lengkap, publikasi layer publik.
- Risk index per desa (diganti peringkat desa berbasis titik rawan + paparan yang transparan).

---

## 2. Cakupan: Prototype vs MVP

| Area | Prototype *(aktual P0–P5 + CRUD Operasional)* | Ditunda ke MVP |
|---|---|---|
| Frontend | Shell + navigasi; halaman **Overview**, **Map Explorer 2D/3D** (termasuk highlight seleksi & CRUD peta), **Titik Rawan Genangan**, **Histori Kejadian (`/flood-history`)**, **Verifikasi Fasilitas (`/facilities`)**, **Curah Hujan**, **Katalog Data**, **Audit & Admin (`/admin`)**; menu lanjutan *Coming later* | Risk Assessment indeks penuh (`FR-10`), Manajemen Pengguna UI, 3D Scenario Viewer Tingkat B (*Replay Historis*) |
| Autentikasi | Login/logout, sesi HttpOnly, role `admin`/`analyst`/`operator`/`viewer`; pengguna dibuat via CLI; penampil `audit_logs` di `/admin` untuk `admin` | UI manajemen pengguna, rate limit lanjutan (Redis), *maker–checker* opsional |
| Pemrosesan berat | **Notebook Colab + GEE** → ekspor + manifest (ADR-033) | Otomasi worker (Phase 3B) |
| Job di platform | **Runner CLI** (`python -m app.cli ...`) memakai service & tabel `processing_jobs`/`processing_logs` yang sama | Celery + Redis + scheduler, job dari UI |
| Penyimpanan raster | **Volume filesystem** (`file://`) di balik abstraksi storage yang sama | Object storage S3 (MinIO/managed) |
| Penyajian raster | TiTiler kustom (allowlist asset) membaca COG dari volume | Sama, membaca dari S3 |
| Vektor besar | MVT dari PostGIS untuk bangunan | Sama |
| Kejadian banjir | Arsip resmi **BPBD Karawang (`D-10`: 33 titik GPS + 268 rekap 2023–2025)** + CRUD & verifikasi penuh di `/flood-history` & `/map` | Lampiran bukti foto/surat lapangan & workflow *maker–checker* |
| Fasilitas penting | Data hibrida (`D-18`: 65 resmi Pemda/BPBD + 1.903 OSM) + **CRUD, geser pin, & verifikasi satuan/massal** (`/facilities` & `/map`) | Penggantian seluruh faskes/sekolah OSM dengan data resmi Dinkes & Disdik |
| Titik rawan | Ekstraksi + kelas bukti (E1/E2/E3) + konteks lahan RTRW 2025 + review + peringkat desa | Validasi formal **`v1-validated`** (arsip penuh ≥ 2017, dual-pol, MMU adaptif) |
| Exposure | Bangunan, penduduk (estimasi), fasilitas di titik rawan & per desa | Ruas jalan (`D-19`), ekspor laporan PDF |
| Curah hujan | CHIRPS harian → zonal per sub-DAS & kecamatan (tabel + grafik) | IMERG, pembanding stasiun (`D-12`), konteks TMA/waduk (`D-11`) & pasang surut (`D-25`) |
| 3D | Terrain dari DEM (TiTiler terrain-RGB), titik rawan, batas, bangunan 3D, preset kamera (Tingkat A) | **Replay Historis** (Tingkat B, tanpa skenario HAND — ADR-037), **SFINCS / HEC-RAS 2D** (Tingkat C) |
| QA data | Validasi import (CRS, geometri, extent, manifest, COG) + tampilan hasil QA di katalog | Freshness terjadwal |
| Kualitas kode | Quality gate lokal `scripts/check.ps1` | CI remote |

---

## 3. Arsitektur Prototype

```mermaid
flowchart LR
    subgraph CLOUD["Google (akun pemilik produk)"]
        GEE["Google Earth Engine"]
        COLAB["Notebook Colab (dari repo notebooks/)"]
        DRIVE["Google Drive (hasil ekspor + manifest)"]
    end

    subgraph LAPTOP["Laptop developer"]
        INBOX["data/inbox (file unduhan)"]
        WEB["web: Next.js dev (host, Node 22)"]
        subgraph DOCKER["Docker Compose (3 container)"]
            API["api: FastAPI + CLI runner"]
            DB[("db: PostgreSQL + PostGIS")]
            TILER["tiler: TiTiler kustom"]
            VOL[("volume: COG & file asli")]
        end
    end

    PUBLIC["Sumber publik: HDX COD-AB, Overpass OSM, BNPB DIBI"]

    COLAB -->|perintah| GEE
    GEE -->|Export task| DRIVE
    DRIVE -->|unduh manual| INBOX
    PUBLIC -->|scripts/data| INBOX
    INBOX -->|cli import + QA| API
    API --> DB
    API --> VOL
    TILER --> VOL
    TILER -->|resolve asset| DB
    WEB -->|/api rewrite| API
    WEB -->|raster & terrain tiles| TILER
```

- Hanya **3 container** (`db`, `api`, `tiler`) + Next.js di host → muat di RAM ±8 GB (ADR-034, ADR-036).
- Struktur repo mengikuti [ARCHITECTURE.md §11](ARCHITECTURE.md); folder untuk komponen MVP (worker, storage S3) dibuat saat dibutuhkan.

### 3.1 Pembagian peran dalam alur Colab

| Langkah | Pelaksana |
|---|---|
| Menulis notebook + modul GEE bersama + format manifest | Agent (di repo `notebooks/`, `services/api/app/geoprocessing/gee/`) |
| Menjalankan notebook di Colab dengan akun GEE, memantau task ekspor | **Pemilik produk** |
| Mengunduh hasil dari Drive ke `data/inbox/` | **Pemilik produk** (atau agent bila diberi akses file) |
| Import, QA, registrasi katalog, penyajian | Agent (CLI) |

---

## 4. Data Prototype

| # | Data | Sumber | Diambil lewat | Keluaran | Label |
|---|---|---|---|---|---|
| PD-01 | Batas kabupaten, kecamatan, desa Karawang | HDX COD-AB Indonesia | `scripts/data/fetch_hdx_boundaries` → filter Karawang | GeoPackage → `administrative_areas` | Non-resmi (prototype) |
| PD-02 | Batas DAS Citarum + sub-DAS (+ DAS lokal, mis. Cilamaya) | HydroBASINS (GEE) | Notebook N1 | GeoJSON + manifest → `hydrological_units` | Non-resmi (prototype) |
| PD-03 | DEM Karawang & DAS | Copernicus GLO-30 (GEE) | Notebook N2 | COG EPSG:32748 (+ slope, hillshade) | Data publik |
| PD-04 | Indikator fisik E3 | **HAND MERIT Hydro** (GEE `MERIT/Hydro/v1_0_1`, band `hnd`, ±90 m; lisensi non-komersial — sesuai kategori proyek) + turunan PD-03 + sungai OSM | Notebook N2 | COG HAND, elevasi relatif lokal, jarak ke sungai | Hasil olahan (HAND: data publik non-komersial) |
| PD-05 | Curah hujan harian | CHIRPS (GEE; V3 bila tersedia, fallback V2) | Notebook N3 | CSV zonal per sub-DAS & kecamatan + manifest → `rainfall_observations` | Estimasi satelit |
| PD-06 | Tutupan lahan & air permanen | WorldCover, Dynamic World, JRC GSW (GEE) | Notebook N4 | COG mask/konteks | Data publik |
| PD-07 | Arsip Sentinel-1: baseline musiman, jumlah observasi, jumlah anomali | `COPERNICUS/S1_GRD` (GEE) | Notebook N4 | COG frekuensi & observasi + manifest | Hasil olahan |
| PD-08 | Poligon kandidat titik rawan | Turunan PD-07 | Notebook N5 (`reduceToVectors`) | GeoJSON + manifest → `inundation_hotspots` (diklasifikasi di platform) | Hasil olahan |
| PD-09 | Sungai | OSM via Overpass (bbox Karawang) | `scripts/data/fetch_overpass` | GeoPackage → `rivers` | Non-resmi (prototype) |
| PD-10 | Fasilitas penting | OSM via Overpass | `scripts/data/fetch_overpass` | GeoPackage → `critical_facilities` | Non-resmi (prototype) |
| PD-11 | Bangunan (area titik rawan + buffer) | Google Open Buildings v3 (GEE) | Notebook N6 | GeoJSON/GeoParquet → `buildings` | Data publik (estimasi ML) |
| PD-12 | Populasi grid 100 m | WorldPop (GEE) | Notebook N6 | COG → `population_grids` | Estimasi model |
| PD-13 | Kejadian banjir | BNPB DIBI + input manual analyst | Unduh/rekap manual → CSV templat | `flood_events` | Laporan (presisi dicatat) |

> **Status Pembaruan Data Aktual:** Pada implementasi terkini, PD-01 (batas administrasi), PD-09 (sungai/irigasi/drainase), PD-13 (kejadian banjir), konteks lahan sawah/tambak (`D-14`/`D-15`), dan sebagian PD-10 (`65` fasilitas resmi) **telah digantikan/diperkaya oleh data resmi Pemda Karawang, BIG RBI 25K, RTRW 2025, dan BPBD Karawang** (`12/13` dataset aktif). Rincian aktual sumber resmi vs open-source merujuk ke [docs/DATA_SOURCES_MATRIX.md](docs/DATA_SOURCES_MATRIX.md).

Ukuran perkiraan seluruh data prototype < 3 GB; file mentah di `data/inbox/` (git-ignored), COG di volume Docker (drive C:).

---

## 5. Notebook Colab

| ID | Notebook | Isi | Keluaran |
|---|---|---|---|
| N0 | `00_setup_and_aoi.ipynb` | Autentikasi GEE, upload batas Karawang (PD-01) sebagai asset/FeatureCollection, definisi wilayah deteksi (buffer) | Asset AOI + manifest |
| N1 | `01_hydrological_units.ipynb` | Seleksi/gabung HydroBASINS untuk DAS Citarum, sub-DAS, DAS lokal | GeoJSON + manifest |
| N2 | `02_dem_terrain.ipynb` | GLO-30 clip → COG 32748, slope, hillshade, elevasi relatif lokal, jarak ke sungai, HAND MERIT Hydro (resampling dicatat) | COG + manifest |
| N3 | `03_rainfall_chirps.ipynb` | CHIRPS harian → zonal mean per sub-DAS & kecamatan untuk periode arsip | CSV + manifest |
| N4 | `04_s1_archive.ipynb` | Koleksi S1 per orbit relatif, speckle filter, baseline musiman (per bulan/musim, multi-tahun), anomali per akuisisi, mask air permanen/tambak, flag sawah/terbangun, raster jumlah observasi & deteksi | COG frekuensi + manifest |
| N5 | `05_hotspot_polygons.ipynb` | Ambang frekuensi + minimum mapping unit → poligon + statistik per poligon (jumlah obs/deteksi, tanggal pertama/terakhir, fraksi tutupan lahan) | GeoJSON + manifest |
| N6 | `06_exposure_inputs.ipynb` | Open Buildings di titik rawan + buffer; WorldPop Karawang | GeoJSON/COG + manifest |
| N7 | `07_qc_leafmap.ipynb` | Pemeriksaan visual hasil N2–N6 dengan Leafmap; prototipe style 3D | Catatan QA |

Setiap notebook: sel parameter di awal, memanggil modul `geoprocessing/gee` bersama, menulis manifest JSON (ADR-033), tanpa kredensial tertulis.

---

## 6. Tahapan Prototype

Estimasi untuk 1 developer/agent; waktu eksekusi notebook di GEE bergantung antrean task dan dijalankan paralel oleh pemilik produk.

### P0 — Fondasi ringan (±2–3 hari)
- Git lokal (`main`), `.gitignore`, `.gitattributes`, `.editorconfig`, README, `.env.example`.
- `docker-compose.yml` profil prototype: `db` (PostGIS), `api`, `tiler`; batas memori; port `127.0.0.1`.
- Backend skeleton (config fail-fast, log JSON, error RFC 9457, `/health`, `/health/ready`), Alembic baseline.
- Tiler skeleton (allowlist asset).
- Next.js skeleton di host (TS strict, Tailwind, shadcn/ui, token desain, Inter, rewrite `/api`).
- `scripts/check.ps1` (lint, typecheck, test, build, compose config); `docs/runbooks/local-setup.md`.

**Uji/terima:** semua container healthy; readiness hijau (DB + PostGIS); `check.ps1` lulus; halaman web tampil.

### P1 — Shell UI & Map Explorer (±3–4 hari)
- Registry status + `StatusBadge`, `DataOriginBadge` (termasuk label **"Non-resmi (prototype)"**), `IndicatorCard`, `DataStateBoundary`.
- App shell map-centric (1366×768 tanpa scroll), sidebar (menu prototype aktif, lainnya *Coming later*), command palette pencarian wilayah.
- Map Explorer: MapLibre, basemap tanpa API key, layer manager 9 grup, legenda, metadata panel, inspector, reset view (bbox perkiraan berlabel), kerangka 3D.
- Kontrak `/overview` & `/layers` dengan state *unavailable* jujur.

**Uji/terima:** `tsc`, ESLint, `next build`, Vitest (status registry, format WIB, map-store); peta interaktif tanpa angka hardcoded.

### P2 — Inti data, import, auth minimal (±4–5 hari)
- Migration subset skema: identitas (`users`, `roles`, `user_roles`, `user_sessions`, `audit_logs`), `regions`, `administrative_areas`, `hydrological_units`, `rivers`, `critical_facilities`, `buildings`, `population_grids`, katalog (`datasets`, `data_assets`, `map_layers`, `data_quality_checks`), `processing_jobs`, `processing_logs`, `methodologies`, `analysis_runs`, `analysis_run_inputs`.
- Auth minimal: login/logout/me, Argon2id, cookie + CSRF, `require_permission`; CLI `create-user`; seed 3 role.
- Storage abstraction backend `file://`.
- **CLI runner** (`python -m app.cli import-vector|import-external|...`) yang mencatat `processing_jobs`/`processing_logs`.
- Import vektor (tolak tanpa CRS, reproyeksi, validasi/perbaikan geometri tercatat, dedupe, cek extent) & `external_import` (validasi manifest, CRS 32748, extent, nodata, COG).
- Skrip `scripts/data/`: HDX COD-AB (PD-01), Overpass (PD-09, PD-10) dengan pencatatan URL/tanggal/checksum.
- Import PD-01, PD-09, PD-10 → peta menampilkan Karawang, kecamatan, desa, sungai, fasilitas dari data bersumber.
- API `/regions/current`, `/areas` (+ pencarian), `/layers`, `/datasets`; halaman **Katalog Data** (read-only: metadata, versi, QA, label).

**Uji/terima:** pytest (auth 401/403/CSRF, permission matrix, import fixture: geometri invalid, tanpa CRS, di luar AOI, duplikat, manifest invalid ditolak), migration up/down; peta Karawang tampil dari data import.

### P3 — Notebook & pengolahan GEE (±5–7 hari, paralel dengan P1–P2)
- Modul `geoprocessing/gee` bersama + pembuat manifest + template notebook.
- N0–N3 lebih dulu (AOI, DAS, DEM, hujan), lalu N4–N6 (arsip S1, titik rawan, input exposure), N7 QA.
- Dokumen metodologi draft: `terrain-v0.md`, `flood-detection-s1-v0.md`, `inundation-hotspots-v0.md` (versi **v0-prototype**, `validation_status=unvalidated`).
- Import hasil: PD-02 → sub-DAS; PD-03/04 → COG + layer; PD-05 → `rainfall_observations`; PD-06/07 → layer konteks & frekuensi; terrain-RGB aktif → **mode 3D berfungsi**.

**Uji/terima:** unit test modul raster (fixture sintetis: CRS, nodata, COG valid, zonal stats dengan jawaban diketahui); validasi manifest; DEM, terrain 3D, sub-DAS, dan raster frekuensi tampil dengan metadata & lineage.

### P4 — Titik Rawan, Paparan, Hujan (±5–6 hari)
- Migration `inundation_hotspots`, `inundation_hotspot_areas`, `inundation_hotspot_evidence`, `inundation_hotspot_reviews`, `rainfall_observations`, `flood_events` (subset kolom), `exposure_results`, `exposure_features`.
- Import PD-08 → klasifikasi di platform: kelas bukti (E1 satelit; E2 dari kejadian sesuai presisi lokasi; E3 indikator fisik), konteks lahan, flag, kalimat alasan.
- Import PD-11/12 → exposure per titik rawan & per desa (PostGIS, CRS 32748).
- Import kejadian PD-13 + form input manual sederhana (analyst) → tautan ke titik rawan.
- Halaman **Titik Rawan Genangan**: peta + daftar + filter (kelas bukti, konteks lahan, kecamatan/desa), detail (frekuensi, tanggal, indikator, paparan, bukti, alasan), **review** dengan alasan wajib + audit, **peringkat desa**.
- Halaman **Curah Hujan**: grafik harian & akumulasi 3/7/30 hari per sub-DAS (dikelompokkan hulu/zona waduk/hilir/lokal) dan per kecamatan, label estimasi & keterbatasan hulu–hilir.
- **Overview** ringkas dari data nyata (jumlah titik rawan per kelas, desa teratas, status data & waktu pembaruan).

**Uji/terima:** aturan kelas bukti (fixture kombinasi E1/E2/E3), tautan kejadian per presisi lokasi, exposure dengan geometri sintetis (jumlah diketahui), state machine review, filter API.

### P5 — 3D, poles, demo (±3–4 hari)
- Map 3D: titik rawan & batas di atas terrain, exaggeration, preset kamera (miring, dari atas, fokus pesisir utara/koridor Citarum), fallback 2D bila WebGL lemah.
- Bangunan 3D (fill-extrusion, tinggi default berlabel) di area titik rawan.
- Pemeriksaan state *empty/loading/error/unavailable* di semua halaman; aksesibilitas dasar; `tabular-nums`.
- Playwright smoke test untuk skenario demo (§7).
- Paket demo untuk **dua audiens** (internal dan BPBD/instansi): README demo, data siap, skrip reset database dari data import, **lembar keterbatasan 1 halaman** berbahasa non-teknis (apa arti titik rawan, apa yang bukan, sumber data, status prototype), dan banner "Prototype — data non-resmi" di aplikasi.

**Uji/terima:** skenario demo berjalan tanpa error; `check.ps1` + Playwright lulus.

**Total perkiraan: ±4–5 minggu kerja**, bergantung waktu eksekusi notebook dan iterasi metode deteksi.

---

## 7. Skenario Demo & Kriteria Penerimaan

1. Login sebagai `analyst`.
2. Overview: jumlah titik rawan per kelas bukti, 5 desa teratas, status & waktu pembaruan data, label prototype.
3. Map Explorer: Karawang dalam 3D; nyalakan batas desa, DAS Citarum, sungai, titik rawan; ubah opacity; lihat legenda & metadata layer.
4. Filter titik rawan: konteks lahan = permukiman, kelas bukti ≥ terindikasi satelit.
5. Klik satu titik rawan → detail: frekuensi (mis. "terdeteksi pada X dari Y akuisisi"), tanggal pertama/terakhir, konteks lahan, indikator fisik, bangunan/penduduk estimasi/fasilitas terpapar, alasan klasifikasi.
6. Review: konfirmasi atau tolak dengan alasan → status berubah, tercatat di audit.
7. Peringkat desa → klik desa → peta terbang ke desa tersebut.
8. Curah hujan: pilih periode kejadian → grafik per sub-DAS (hulu vs hilir) dan kecamatan.
9. Katalog Data: setiap dataset menampilkan sumber, periode, resolusi, lisensi, QA, dan label non-resmi/estimasi.

**Kriteria penerimaan:**
- Semua angka berasal dari data yang diimpor dan dapat ditelusuri ke dataset, manifest, notebook (commit), dan metodologi.
- Tidak ada angka kedalaman, lead time, atau prediksi.
- Data non-resmi dan estimasi berlabel jelas di setiap tampilan.
- Fitur tanpa data menampilkan "Data belum tersedia" beserta kebutuhannya.
- `scripts/check.ps1` dan smoke test Playwright lulus.

---

## 8. Metodologi v0 (prototype) — Ringkas

| Komponen | v0-prototype | Keterbatasan yang ditampilkan |
|---|---|---|
| Deteksi anomali S1 | VV (VH pendukung pada v1), per orbit relatif; **jendela deteksi kejadian 3 tahun terakhir**, sedangkan **baseline musiman tetap memanfaatkan arsip penuh sejak 2017** di GEE (bila komputasi memungkinkan) agar tidak bias oleh anomali El Niño | Belum divalidasi; jeda lintas naik ke 12 hari pasca kegagalan Sentinel-1B (Des 2021); jendela 3 tahun melewatkan banjir besar 2020–2021 (wajib arsip penuh ≥ 2017 pada `v1-validated`) |
| Sawah | Flag dari WorldCover/Dynamic World; baseline musiman meredam genangan irigasi rutin | Genangan sawah tidak rutin masih dapat terdeteksi |
| Tambak | Mask dari JRC GSW (air musiman/permanen) di pesisir | Tambak baru/kering dapat lolos |
| Titik rawan | Jumlah deteksi ≥ ambang + minimum mapping unit; kelas bukti E1/E2/E3 | Kelas `confirmed` jarang selama data kejadian hanya presisi kabupaten/kecamatan |
| Indikator fisik | HAND MERIT Hydro (±90 m), elevasi relatif lokal, jarak ke sungai OSM | HAND 90 m kasar untuk skala desa; DEM 30 m di dataran datar |
| Paparan | Bangunan (centroid di poligon), penduduk (proporsi luas sel WorldPop), fasilitas OSM | Estimasi; kelengkapan data publik bervariasi |

Semua metodologi berstatus `v0-prototype`, `unvalidated`, dan dinaikkan ke v1 di MVP setelah validasi dengan data BPBD.

---

## 9. Risiko Khusus Prototype

| Risiko | Mitigasi |
|---|---|
| False positive sawah/tambak masih tinggi | Iterasi parameter di N4/N5 dengan Leafmap; filter default permukiman; flag & review |
| Antrean/kuota task GEE memperlambat iterasi | Jendela analisis 3 tahun; uji parameter pada subset area dulu; ekspor agregat saja |
| Baseline musiman lemah bila hanya memakai 3 tahun | Baseline dihitung dari periode referensi lebih panjang (hanya statistik agregat, murah di GEE); jendela titik rawan tetap 3 tahun |
| Data kejadian publik (DIBI) terlalu kasar | Presisi lokasi dicatat jujur; input manual analyst untuk lokasi yang diketahui |
| RAM laptop | 3 container + Next.js di host; batas memori; import berukuran besar dijalankan bertahap |
| Ruang drive U: | File mentah dibersihkan setelah import; COG di volume Docker (C:) |
| Prototype dianggap hasil final | Label prototype di header aplikasi & katalog; catatan keterbatasan di demo |

---

## 10. Keputusan Tercatat (16 & 25 Desember 2026)

1. **Kategori penggunaan: non-komersial** hingga serah terima Pemda. Dataset berlisensi non-komersial (`MERIT Hydro`, `CC-BY-NC 4.0`) boleh dipakai khusus prototype, dengan ***sunset gate* wajib menggantinya dengan HAND internal berbasis DEMNAS BIG (±8 m)** sebelum rilis produksi/kontrak instansi.
2. **Periode arsip & baseline:** Prototype memakai **jendela deteksi 3 tahun terakhir**, namun perhitungan **baseline musiman sawah/tambak di GEE tetap memanfaatkan arsip penuh sejak 2017** (bila beban komputasi memungkinkan) agar tidak bias oleh anomali iklim. **Arsip penuh Sentinel-1 & CHIRPS sejak 2017** (mencakup banjir besar 2020–2021) menjadi syarat wajib naik ke `v1-validated` (ADR-039).
3. **Pelaksana notebook: pemilik produk** menjalankan notebook di Colab dan menaruh hasil unduhan di `data/inbox/`.
4. **Audiens demo: internal dan BPBD/instansi** — paket demo memuat lembar keterbatasan non-teknis dan banner prototype.
5. **Preservasi edit manual (`manual_override`):** Status verifikasi, review, dan catatan operator tidak boleh tertimpa saat re-import data resmi baru (ADR-038).

---

## 11. Transisi Prototype → MVP

Yang tinggal ditambahkan (mengikuti [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)): Celery + Redis + scheduler (Phase 3B), object storage S3, UI manajemen pengguna & lampiran bukti lapangan, deteksi per kejadian dari UI, IMERG, TMA simpul hilir (`D-11`: Jatiluhur/Curug/Walahar/Cibeet/Tanjungpura), pasang surut konteks (`D-25`), risk index per desa dengan mitigasi bias urban, **3D Tingkat B (*Replay Historis*, tanpa skenario HAND — ADR-037)**, penggantian data prototype tersisa (`D-02` KLHK/BBWS, **`D-03` DEMNAS BIG menggantikan MERIT Hydro**, Dinkes/Disdik/BPS), validasi metodologi **`v1-validated`** (arsip penuh ≥ 2017), dan Milestone R (VPS).
