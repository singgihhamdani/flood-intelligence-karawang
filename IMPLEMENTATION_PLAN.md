# IMPLEMENTATION PLAN — Flood Intelligence Platform (Pilot Kabupaten Karawang)

| Item | Detail |
|---|---|
| Versi dokumen | 0.3 (revisi Karawang — **disetujui pemilik produk 16 Des 2026**; implementasi dimulai dari Phase 0) |
| Sumber kebutuhan | PRD v1.1 = `PRD_Flood_Intelligence_Kota_Medan.md` v1.0 + [PRD_ADDENDUM_01_KARAWANG.md](PRD_ADDENDUM_01_KARAWANG.md) |
| Dokumen terkait | [ARCHITECTURE.md](ARCHITECTURE.md) · [DATABASE_DESIGN.md](DATABASE_DESIGN.md) · [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md) · [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md) · [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md) |

> **Catatan adaptasi wilayah:** rencana ini disusun untuk karakteristik Kabupaten Karawang (banjir luapan sungai di DAS Citarum yang dipengaruhi operasi waduk, dataran sawah beririgasi, tambak di pesisir utara). Karakteristik setiap kota/kabupaten berbeda; penerapan ke wilayah lain memerlukan penyesuaian konfigurasi, data, metode, dan validasi sesuai [REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md).

> **Prototype lebih dulu:** sebelum rencana MVP penuh ini, dikerjakan irisan vertikal sesuai [PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md) (ADR-036). Prototype memakai stack dan skema yang sama; komponen yang ditunda (Celery/Redis, S3, manajemen pengguna, dll.) ditambahkan saat melanjutkan rencana ini.

---

## 1. Ringkasan Analisis

### 1.1 Inti produk
Platform geospasial pendukung keputusan (bukan sistem peringatan resmi) untuk Kabupaten Karawang dengan konteks hidrologis seluruh DAS Citarum. Fitur inti MVP adalah **Titik Rawan Genangan**: lokasi dengan bukti berulang atau indikasi kuat tergenang, yang dibangun dari arsip Sentinel-1, laporan kejadian, dan indikator fisik — transparan, dapat ditelusuri, dan dapat direview.

### 1.2 Kebutuhan fungsional → fase

| ID | Kebutuhan | Prioritas | Fase |
|---|---|---|---|
| FR-01 | Authentication & User Management | Must | 2 |
| FR-02 | Dashboard Overview | Must | 1 (kontrak jujur) → 4 (data nyata) |
| FR-03 | Map Explorer (2D/3D, 9 grup layer) | Must | 1 → 3 |
| FR-04 | Data Catalog & Layer Management | Must | 2 |
| FR-05 | Rainfall Monitoring (per sub-DAS & kecamatan) | Must | 3 → 4 |
| FR-06 | Terrain Analysis (+ HAND) | Must | 3 |
| FR-07 | Satellite Flood Detection (baseline musiman, penanganan sawah/tambak) | Must | 3 → 4 |
| FR-08 | Historical Flood Events | Must | 4 |
| FR-09 | Exposure di titik rawan | Should | 4 |
| FR-10 | Risk Assessment per desa | Should | 4 |
| FR-11 | Forecasting & Model Results | Later | 5 |
| FR-12 | Early Warning Workflow | Later | 5 |
| FR-13 | Data Processing Jobs | Must | 2 → 3 |
| FR-14 | Reporting & Export | Should | 4 |
| FR-15 | Audit & Data Quality | Must | 2 → semua fase |
| **FR-16** | **Titik Rawan Genangan** | **Must** | 3 (arsip) → 4 |
| **FR-17** | **3D Scenario Viewer** (A/B; C di Phase 5) | Should/Could | 3 (terrain) → 4 → 5 |
| — | Observasi muka air & operasi waduk | Should (bila data ada) | 4 |

### 1.3 NFR → pendekatan

| NFR | Pendekatan |
|---|---|
| Performance | Lazy-load layer; raster via TiTiler/COG; vektor besar via MVT; pemrosesan berat di worker/GEE; frame 3D di-preload; target p95 API ringan ≤ 2 s diukur di Milestone R |
| Availability & recovery | Healthcheck, log terpusat, backup + uji restore (Milestone R) |
| Security | Sesi HttpOnly, Argon2id, RBAC backend, secret server-side, rate limit, DB tidak publik, TiTiler allowlist, audit |
| Usability | White theme, map-centric tanpa scroll pada 1366×768, status = ikon + label, state empty/loading/error/unavailable |
| Maintainability | Modular monolith, migration, automated tests, dataset card, konfigurasi wilayah sebagai data |

### 1.4 Temuan & penanganan

| # | Temuan | Penanganan |
|---|---|---|
| 1 | Autentikasi (Must) tidak ada di urutan fase instruksi | Awal Phase 2 (ADR-020) |
| 2 | Uji backup = acceptance MVP, tidak ada di Phase 0–4 | Milestone R setelah Phase 4 |
| 3 | Sawah musiman & tambak menyerupai banjir pada radar | Metode baseline musiman + mask/flag (ADR-025) — **risiko metodologis terbesar** |
| 4 | Hujan hulu DAS dimoderasi waduk | Ringkasan per sub-DAS, tidak satu angka; label keterbatasan (ADR-028) |
| 5 | Wilayah besar + arsip multi-tahun → batas unduhan GEE | Arsip diproses sebagai task ekspor GEE dari notebook Colab; GCS untuk otomasi (ADR-032, ADR-033) |
| 6 | Pekerjaan pilot sebelumnya memakai proxy kedalaman/lead time | Tidak dibawa; diganti FR-16 & FR-17 bertingkat (ADR-031) |
| 7 | Data pekerjaan sebelumnya adalah olahan sendiri | **Tidak digunakan** (keputusan pemilik); semua data diperoleh ulang dari sumber terverifikasi |
| 8 | Batas kecamatan/desa & batas DAS belum ada | Track pengumpulan data dimulai sekarang; batas administrasi kini menjadi **ketergantungan kritis** Phase 3 |
| 9 | Mesin developer RAM ±8 GB | Profil sumber daya development (ADR-034) |

---

## 2. Pemetaan Fase

| Fase eksekusi | Roadmap PRD §12 | Fokus Karawang |
|---|---|---|
| Phase 0 — Foundation | 0 + sebagian 1 | Repo, Docker, API, PostGIS, konfigurasi wilayah |
| Phase 1 — Core App & UI | 2 | Shell, Map Explorer map-centric, siap 3D |
| Phase 2 — Data Mgmt & DB | sisa 1 + katalog | Auth, katalog, job, QA, wilayah admin + DAS, import data lama |
| Phase 3 — Geo Processing | 3 | **3A** notebook/Colab: DEM/HAND, hujan DAS, arsip Sentinel-1 + mask → import bermanifest. **3B** otomasi worker: ingest hujan rutin, deteksi on-demand |
| Phase 4 — Monitoring & Analysis | 4 + 5 | **Titik rawan**, kejadian, deteksi + review, hujan, muka air, exposure, risk, 3D A/B |
| Milestone R — Production Readiness | sebagian 7 | VPS, TLS, backup, monitoring |
| Phase 5 — Advanced (bergerbang) | 6 + 7 | Model hidraulika (3D C), forecasting, early warning — atau integrasi sistem yang sudah ada |

---

## 3. Rencana per Fase

Setiap fase diakhiri **laporan fase** (pekerjaan selesai, file/modul, hasil uji, kendala, keputusan teknis, pekerjaan tersisa). Fase berikutnya tidak dimulai sebelum exit criteria terpenuhi.

### PHASE 0 — Project Foundation

| # | Pekerjaan |
|---|---|
| 0.1 | Dokumen baseline (selesai di tahap ini, termasuk Addendum Karawang & Regional Adaptation) |
| 0.2 | Inisialisasi repo **`flood-intelligence`** (git init, branch `main`): `.gitignore`, `.gitattributes` (LF untuk skrip — penting di Windows), `.editorconfig`, `README.md` |
| 0.3 | Pin versi: Node LTS, Next.js, Tailwind, shadcn/ui, Python 3.12, PostgreSQL/PostGIS, Redis, TiTiler, storage |
| 0.4 | `docker-compose.yml`: `web`, `api`, `worker`, `scheduler`, `tiler`, `db`, `redis`, `storage`; profil `core`/`geo`; healthcheck; port lokal di `127.0.0.1`; batas memori per container (ADR-034). Saat development `web` dijalankan di host (Node 22) |
| 0.5 | Init PostGIS (ekstensi, role `fip_migrator`/`fip_app`/`fip_tiler`) & init bucket storage |
| 0.6 | Backend skeleton: config fail-fast, log JSON, error RFC 9457, `/health` & `/health/ready`, OpenAPI |
| 0.7 | Alembic baseline (ekstensi + trigger `set_updated_at`) |
| 0.8 | Worker skeleton (Celery, antrean `default/gis/gee`, task ping) & tiler skeleton |
| 0.9 | Frontend skeleton (Next.js App Router, TS strict, Tailwind, shadcn/ui, token desain, Inter, rewrites `/api`) |
| 0.10 | Konfigurasi wilayah awal: `DEFAULT_REGION_CODE=karawang`, berkas seed konfigurasi wilayah (CRS EPSG:32748, zona waktu, bbox perkiraan berlabel) |
| 0.11 | `.env.example`, **quality gate lokal** `scripts/check.ps1` (lint, typecheck, test, build, `docker compose config`) + pre-commit hook opsional (Git lokal, ADR-035), `docs/runbooks/local-setup.md` (Docker Desktop + WSL2), kerangka `docker-compose.prod.yml` + `Caddyfile` |
| 0.12 | Skrip unduh sumber publik prototype (`scripts/data/`: HDX COD-AB, Overpass OSM) dengan pencatatan URL, tanggal unduh, checksum — eksekusi impornya di Phase 2 |

**Pengujian:** `docker compose config`; semua container healthy; pytest health/readiness/config; koneksi DB + `postgis_full_version()`; Alembic up/down; ruff, mypy; ESLint, `tsc --noEmit`, `next build`; ping Celery.
**Exit criteria:** stack berjalan mengikuti runbook; readiness hijau; `scripts/check.ps1` lulus.

---

### PHASE 1 — Core Application & UI

| # | Pekerjaan |
|---|---|
| 1.1 | Registry status terpusat + `StatusBadge`, `DataOriginBadge` (ikon + label) |
| 1.2 | Komponen bersama: `PageHeader`, `IndicatorCard`, `DataStateBoundary`, `SourceFootnote`, `ChartCard`, `DataTable` |
| 1.3 | App shell: sidebar (menu PRD + Titik Rawan Genangan + Scenario Viewer; Forecasting & Early Warning *Coming later*), topbar dengan indikator kesegaran data & command palette pencarian wilayah (Ctrl+K), layout map-centric tanpa scroll pada 1366×768 |
| 1.4 | Filter global wilayah (kecamatan/desa, sub-DAS) + periode, tersimpan di URL |
| 1.5 | Kontrak `/overview` (indikator berstatus; `unavailable` selama belum ada data) |
| 1.6 | Halaman Overview memakai kontrak 1.5 |
| 1.7 | Kontrak `/layers` (registry sementara, 9 grup, status jujur) |
| 1.8 | Map Explorer: MapLibre client-only, navigasi, reset view (bbox perkiraan Karawang berlabel), toggle extent DAS, basemap switcher, layer manager, legenda, metadata panel, inspector, time filter, **kerangka mode 3D** (kontrol pitch/terrain, aktif setelah DEM tersedia) |
| 1.9 | DEMO DATA sintetis (grid uji 1 km) untuk menguji kontrol peta — berlabel, hanya bila `ALLOW_DEMO_DATA=true` |
| 1.10 | Halaman lain berupa kerangka dengan state *unavailable* yang menjelaskan data yang dibutuhkan |

**Pengujian:** `tsc`, ESLint, `next build`; Vitest (registry status, format WIB/satuan, parser filter, map-store); component test (`IndicatorCard` unavailable tidak pernah menampilkan angka); pytest kontrak `/overview` & `/layers`; smoke test browser.
**Exit criteria:** navigasi & peta interaktif berfungsi; tidak ada angka hardcoded.

---

### PHASE 2 — Data Management & Database

**2A — Identity, RBAC, Audit:** migration identitas & audit (append-only); login/logout/me (Argon2id, cookie sesi, CSRF, rate limit); `require_permission` + test matriks; manajemen pengguna; CLI `bootstrap-admin`; UI login, proteksi route, Administration.

**2B — Wilayah, katalog, job, QA**

| # | Pekerjaan |
|---|---|
| 2B.1 | Migration `regions`, `hydrological_units`, `administrative_areas` (kabupaten/kecamatan/desa), referensi lain, katalog (`datasets`, `data_assets` + `time_index`, `map_layers`), `processing_jobs/logs`, `data_quality_checks`, `methodologies`, `analysis_runs`, `analysis_run_inputs`, `area_statistics`, `monitoring_stations` |
| 2B.2 | Modul storage (S3, key convention, checksum) |
| 2B.3 | Job framework (idempotency, status, log, retry, cancel) + UI monitor job |
| 2B.4 | `POST /data-imports` → job `vector_import` (tolak tanpa CRS, reproyeksi 4326, validasi & perbaikan geometri tercatat, dedupe, cek extent vs AOI, simpan file asli) |
| 2B.5 | QA checks generik + tampilan hasil |
| 2B.6 | API `/regions/current`, `/areas`, `/hydrological-units`, `/datasets`, `/layers` (DB), `/processing-jobs` |
| 2B.7 | Freshness check terjadwal |
| 2B.8 | Halaman Data Management (katalog, versi, status, kualitas, job, log) |
| 2B.9 | Job `external_import` untuk hasil notebook (validasi manifest, CRS, extent, nodata, COG; registrasi `source_type='notebook'`) — ADR-033 |
| 2B.10 | Import batas kabupaten/kecamatan/desa (D-01) dan batas DAS/sub-DAS Citarum (D-02) **bila sudah diperoleh**; isi `regions.admin_aoi`, `detection_aoi` (buffer), `hydro_aoi`. Bila belum: status "Data belum tersedia" |
| 2B.11 | Script backup/restore awal |

**Pengujian:** unit & permission matrix; API test (401/403, CSRF, rate limit, validasi, pagination, format error); migration up/down; audit append-only; GIS fixture test (geometri invalid, tanpa CRS, CRS UTM 48S/DGN95 → 4326, di luar AOI, duplikat); idempotency job; koneksi per role DB.
**Exit criteria:** login & role end-to-end; data dapat diimport, divalidasi, dilihat di katalog; peta menampilkan Karawang (dan DAS bila D-02 ada) dari data bersumber.

---

### PHASE 3 — Geospatial Data Processing

**Prasyarat:** akun Google Earth Engine (dibuat pemilik produk); batas administrasi Karawang (D-01) untuk wilayah deteksi dan batas DAS (D-02) untuk wilayah hidrologis; periode arsip sesuai Addendum §J. Bucket GCS + service account hanya untuk 3B.

**3A — Pemrosesan berbasis notebook (Google Colab):** metode dikembangkan dan arsip diproses di GEE melalui notebook di `notebooks/` yang memanggil modul Python bersama (`geoprocessing/gee`); hasil diekspor (Drive/GCS) bersama manifest, lalu masuk lewat `external_import`.
**3B — Otomasi worker:** hanya proses rutin (ingest hujan terjadwal, freshness) dan job yang dipicu aplikasi (deteksi per kejadian), memakai modul yang sama.

Urutan internal: **DEM → HAND → hujan → arsip Sentinel-1**. DEM dikerjakan dulu sebagai *tracer bullet* untuk membuktikan rantai notebook → ekspor → import → COG → katalog → TiTiler → MapLibre (termasuk terrain 3D).

| # | Pekerjaan |
|---|---|
| 3.1 | Modul `gee` bersama (dipakai notebook & worker): auth (akun pengguna di Colab / service account di worker), koleksi, fungsi metode, ekspor task, pembuat manifest. Notebook template dengan sel parameter |
| 3.2 | Modul `raster`: COG writer/validator, reproyeksi, statistik, zonal stats per wilayah admin & sub-DAS |
| 3.3 | TiTiler kustom: resolusi asset dari DB, colormap dari style, **endpoint terrain-RGB** untuk 3D |
| 3.4 | DEM: DEMNAS (Karawang, bila diperoleh) + GLO-30/SRTM (seluruh DAS) → COG EPSG:32748 → slope, hillshade, ringkasan topografi per kecamatan/desa → **terrain 3D aktif di Map Explorer** (FR-17 A dasar) |
| 3.5 | **HAND & jaringan drainase** sesuai ADR-023 (uji banding metode, keputusan tertulis) → COG HAND |
| 3.6 | Hujan CHIRPS & IMERG untuk **seluruh wilayah hidrologis** → COG per langkah waktu + zonal per sub-DAS dan per kecamatan → `rainfall_observations`; backfill periode historis; jadwal ingest |
| 3.7 | Katalog scene Sentinel-1 untuk wilayah deteksi (`satellite_scenes`: tanggal, orbit relatif, polarisasi, cakupan) |
| 3.8 | Layer konteks & mask: JRC GSW (air permanen/musiman), WorldCover/Dynamic World (sawah, permukiman), mask tambak awal |
| 3.9 | **Baseline musiman Sentinel-1** per orbit relatif (statistik multi-tahun per periode musim) → COG; dan pipeline **anomali per akuisisi** untuk arsip (ADR-025) |
| 3.10 | Endpoint MVT PostGIS untuk layer vektor besar |
| 3.11 | Dokumen metodologi `terrain-v1.md`, `hand-v1.md`, `flood-detection-s1-v1.md` (draft) + dataset card |
| 3.12 | Notebook Leafmap: validasi visual hasil pipeline & prototipe style 3D |
| 3.13 | **3B:** ingest hujan terjadwal di worker (service account), job deteksi on-demand, ekspor GCS → object storage (ADR-032) |

**Pengujian:** unit raster dengan fixture sintetis (CRS, nodata, COG valid, zonal stats dengan jawaban diketahui, agregasi hari WIB, perhitungan anomali terhadap baseline sintetis); validasi CRS & extent tiap asset; idempotensi; pencatatan error job; tiler menolak asset tak terdaftar; integration test GEE bertanda `gee` (manual).
**Exit criteria:** DEM + terrain 3D, hujan per sub-DAS/kecamatan, scene Sentinel-1, dan baseline musiman tampil/terdaftar dengan metadata dan lineage.

---

### PHASE 4 — Flood Monitoring & Analysis

Urutan mengikuti ketergantungan: titik rawan butuh arsip anomali (Phase 3); kelas `confirmed` butuh kejadian; exposure butuh titik rawan; risk butuh exposure.

| # | Pekerjaan |
|---|---|
| 4.1 | **Titik Rawan Genangan — tahap satelit:** dokumen `inundation-hotspots-v1.md` (ADR-029) → raster frekuensi genangan dari arsip → ekstraksi poligon + centroid → konteks lahan → indikator fisik (HAND, elevasi relatif, jarak sungai) → kelas awal `satellite_indicated` / `topographic_potential` |
| 4.2 | **Flood History:** import kejadian (templat DATA_REQUIREMENTS §5.1), input manual operator, bukti, daftar + peta + filter (tanggal, kecamatan, desa, status), workflow verifikasi |
| 4.3 | **Titik Rawan — penggabungan bukti:** tautan otomatis kejadian ↔ titik rawan (memperhatikan presisi lokasi) → kelas `confirmed` / `reported`; halaman `/hotspots` dengan filter kelas bukti & konteks lahan (default menonjolkan permukiman/jalan/fasilitas; sawah via filter berlabel), detail bukti & alasan, workflow review, peringkat desa |
| 4.4 | **Deteksi per kejadian:** job deteksi untuk tanggal kejadian (anomali + pre/post orbit sama) → kandidat `satellite_detected` dengan flag sawah/tambak → review UI (pre/post berdampingan, tautan kejadian) |
| 4.5 | **Rainfall Monitoring:** peta per tanggal, seri waktu per sub-DAS (dikelompokkan hulu / zona waduk / hilir / lokal) & per kecamatan, agregasi 1/3/7/30 hari, pembanding pos hujan harian bila D-12 ada; label estimasi & keterbatasan hulu–hilir |
| 4.6 | **Muka air & waduk (bila D-11 ada):** migration `water_level_observations`, `reservoir_observations`; import/adapter; grafik & status resmi **sebagaimana ditetapkan sumber**; bila tidak ada → panel "Data belum tersedia" + instansi sumber |
| 4.7 | **Exposure di titik rawan:** bangunan, penduduk (estimasi), fasilitas, ruas jalan (bila data) per kecamatan/desa + daftar fasilitas; label "estimasi paparan" |
| 4.8 | **Risk per desa:** `risk-index-v1.md` (ADR-026) — komponen, bobot provisional, komponen hilang, penjelasan |
| 4.9 | **3D Scenario Viewer Tingkat A & B:** titik rawan & layer lain di atas terrain; replay mask deteksi per tanggal kejadian; skenario luasan HAND indikatif (bila HAND & D-11 tersedia) — tanpa angka kedalaman |
| 4.10 | **Overview** terhubung ke data nyata; **export** CSV/GeoJSON dengan metadata |
| 4.11 | Validasi awal: kesesuaian titik rawan/deteksi vs kejadian terverifikasi → `validation_summary` (tanpa klaim akurasi bila sampel tidak memadai) |

**Pengujian:** aturan kelas bukti (fixture: kombinasi E1/E2/E3 → kelas yang diharapkan); ekstraksi poligon dari raster frekuensi sintetis; state machine review (titik rawan & deteksi); tautan kejadian dengan presisi lokasi berbeda; exposure dengan geometri sintetis; normalisasi risk; filter API; export memuat metadata; Playwright e2e (login → map 3D → titik rawan → review → exposure).
**Exit criteria:** peta titik rawan berjalan pada data nyata dengan kelas bukti, konteks lahan, dan lineage; fitur tanpa data menampilkan alasan jelas.

---

### MILESTONE R — Production Readiness (VPS)
Deploy staging (Ubuntu LTS, Compose prod, Caddy TLS); hardening (firewall, layanan internal tidak publik, security headers); backup terjadwal + **uji restore terdokumentasi**; monitoring & rotasi log; uji performa (p95 API, waktu muat peta 2D/3D, ukuran tile, kelancaran animasi pada perangkat instansi); runbook. Spesifikasi VPS ditetapkan dari hasil uji (volume Karawang + DAS lebih besar dari rencana awal).
**Exit criteria:** acceptance criteria PRD §13 + Addendum §H terpenuhi atau gap terdokumentasi.

---

### PHASE 5 — Advanced Features (bergerbang)

**Gerbang masuk:**
1. Data observasi: muka air & debit (D-11, D-20), aturan operasi waduk (D-24), geometri sungai/tanggul (D-21), DEM detail (D-23).
2. **Inventaris sistem pemantauan/peringatan yang sudah ada di DAS Citarum (D-27)** — keputusan integrasi vs membangun model sendiri.
3. Metode model & metrik validasi disepakati.
4. Mekanisme otorisasi peringatan dari instansi berwenang ditetapkan.

**Lingkup:** migration tabel lanjutan; import hasil HEC-HMS/HEC-RAS 2D (Citarum hilir, Cibeet) yang dijalankan di luar platform; **3D Scenario Viewer Tingkat C** (kedalaman/kecepatan per langkah waktu, sebelum/sesudah intervensi) dengan ketidakpastian & metrik validasi; `is_operational=false` sampai tervalidasi; workflow peringatan dengan persetujuan berjenjang; notifikasi hanya setelah mekanisme persetujuan disahkan.

---

## 4. Urutan Implementasi Teraman

```mermaid
flowchart LR
    P0["Phase 0 · Foundation + konfigurasi wilayah"] --> P1["Phase 1 · UI shell + Map siap 3D"]
    P1 --> P2A["Phase 2A · Auth, RBAC, Audit"]
    P2A --> P2B["Phase 2B · Katalog, Job, QA, import data lama"]
    P2B --> AOI{"Batas administrasi & DAS tersedia?"}
    AOI -->|ya| P3D["Phase 3A · DEM + terrain 3D (notebook)"]
    AOI -->|belum| WAIT["Phase 3 ditahan, kerjakan notebook uji metode pada bbox perkiraan tanpa publikasi"]
    WAIT --> P3D
    P3D --> P3H["Phase 3 · HAND"]
    P3H --> P3R["Phase 3 · Hujan seluruh DAS"]
    P3R --> P3S["Phase 3 · Arsip & baseline Sentinel-1 + mask"]
    P3S --> P4H["Phase 4 · Titik rawan (satelit)"]
    P4H --> P4E["Phase 4 · Kejadian + penggabungan bukti"]
    P4E --> P4D["Phase 4 · Deteksi per kejadian + review"]
    P4D --> P4X["Phase 4 · Hujan, muka air, exposure, risk, 3D A/B"]
    P4X --> R["Milestone R · VPS, backup, TLS"]
    R --> G{"Gerbang: data, sistem eksisting, metode, otorisasi"}
    G -->|terpenuhi| P5["Phase 5 · Model hidraulika, 3D C, peringatan"]
    DATA["Track paralel: data instansi + akun GEE"] -.-> AOI
    DATA -.-> P3D
    DATA -.-> P4E
    DATA -.-> G
```

Alasan:
1. **Katalog sebelum pipeline** — setiap data wajib terdaftar dengan lineage & QA.
2. **Batas administrasi adalah ketergantungan kritis** — menjadi AOI deteksi dan unit agregasi. Selama belum tersedia, notebook dapat dipakai untuk uji metode pada bbox perkiraan, tetapi hasilnya tidak dipublikasikan.
3. **DEM dulu** — data statis menguji rantai raster & terrain 3D dengan risiko rendah.
4. **Arsip Sentinel-1 + baseline musiman sebelum titik rawan** — tanpa penanganan sawah/tambak, hasil titik rawan tidak dapat dipercaya.
5. **Titik rawan sebelum exposure & risk** — keduanya memakai titik rawan sebagai layer bahaya.
6. **Produksi sebelum fitur prediksi**; Phase 5 diawali pengecekan sistem yang sudah ada di DAS Citarum.

---

## 5. Dependensi Teknis

### 5.1 Akun & akses

| Dependensi | Dibutuhkan | Status |
|---|---|---|
| Akun Google Earth Engine + Cloud project (kategori penggunaan sesuai) | Phase 3A | **Dibuat pemilik produk** |
| Bucket Google Cloud Storage + service account | Phase 3B | Disiapkan saat otomasi |
| GitHub | Phase 0 | Perlu konfirmasi |
| VPS, domain, object storage produksi | Milestone R | PRD §15 |

### 5.2 Lingkungan developer (Windows)
Docker Desktop + WSL2 (terpasang; engine perlu dinyalakan); Node 22, Python 3.12, uv, Git sudah tersedia; pnpm diaktifkan via `corepack`. RAM ±7,9 GB → profil sumber daya ADR-034 (web di host saat dev, batas memori container, profil Compose). Ruang kosong U: ±6,6 GB → raster besar disimpan di volume Docker (C:), bukan di repo. `.gitattributes` untuk line ending.

### 5.3 Library dan alasannya

**Frontend:** next, react, typescript (PRD) · tailwindcss, shadcn/ui, lucide-react (PRD; ikon bawaan shadcn) · maplibre-gl (PRD; termasuk terrain 3D) · @tanstack/react-query (server state, polling job) · zustand (state peta) · recharts via shadcn charts · @tanstack/react-table via shadcn · react-hook-form + zod · date-fns + @date-fns/tz (WIB) · cmdk via shadcn `Command` (command palette) · openapi-typescript (dev) · vitest, testing-library, playwright.

**Backend/GIS:** fastapi, uvicorn, pydantic v2, pydantic-settings · sqlalchemy 2, geoalchemy2, alembic, psycopg 3 · celery, redis · argon2-cffi · structlog · boto3 · earthengine-api · google-cloud-storage (menyalin hasil ekspor GEE dari GCS — ADR-032) · geopandas, pyogrio, shapely 2, pyproj · rasterio, rio-cogeo, numpy · titiler.core (service tiler) · httpx · pytest, ruff, mypy · library HAND/conditioning: **satu** dipilih di Phase 3 dengan ADR (ADR-023) · leafmap (notebooks saja).

Library lain hanya ditambahkan dengan alasan tertulis.

---

## 6. Risiko Teknis

| # | Risiko | Kemungkinan | Dampak | Mitigasi |
|---|---|---|---|---|
| R-01 | Batas administrasi & DAS resmi terlambat | Tinggi | **Tinggi** (data kecamatan lama tidak dipakai) | Minta segera (BIG/BPS/Pemkab, KLHK/BBWS); uji metode notebook pada bbox perkiraan tanpa publikasi; interim hanya atas persetujuan |
| R-02 | **Sawah musiman & tambak menghasilkan false positive** | Tinggi | Tinggi | Baseline musiman, mask/flag, konteks lahan, review wajib, kelas bukti |
| R-03 | Kategori/kuota GEE tidak sesuai | Sedang | Tinggi | Konfirmasi eligibilitas; komputasi agregat di GEE; caching hasil sebagai COG; antrean `gee` |
| R-04 | Biaya & kompleksitas ekspor GCS (3B) | Sedang | Sedang | 3A memakai Drive; 3B ekspor hanya agregat; lifecycle bucket |
| R-05 | Genangan singkat terlewat lintasan Sentinel-1 | Tinggi | Sedang | Kelas `reported` untuk kejadian tanpa citra; tampilkan jumlah observasi |
| R-06 | Hujan hulu disalahartikan sebagai indikator langsung banjir hilir | Sedang | Tinggi | Ringkasan per sub-DAS berkelompok, label keterbatasan waduk |
| R-07 | DEM 30 m kurang informatif di dataran datar; HAND sulit di area berkanal | Tinggi | Sedang | DEMNAS; uji banding HAND; keterbatasan di metodologi |
| R-08 | Data muka air/waduk tidak dapat diperoleh | Sedang | Sedang | Panel "Data belum tersedia"; skenario HAND dinonaktifkan |
| R-09 | Hasil notebook tidak dapat direproduksi (parameter/versi tidak tercatat) | Sedang | Sedang | Manifest wajib, notebook di Git, modul GEE bersama, import menolak hasil tanpa manifest (ADR-033) |
| R-10 | Lisensi data membatasi publikasi | Sedang | Sedang | Kolom lisensi wajib; layer publik hanya dari dataset terverifikasi |
| R-11 | SSRF via TiTiler | Sedang | Tinggi | Tiler kustom allowlist (ADR-007) |
| R-12 | Resource VPS (data lebih besar, 3D, worker raster) | Sedang | Tinggi | Batas memori, konkurensi worker rendah, worker dapat dipindah host; uji di Milestone R |
| R-13 | Performa 3D/animasi di perangkat instansi | Sedang | Sedang | Preload frame, batas pitch, fallback 2D, uji pada 1366×768 |
| R-14 | Ekspektasi pengguna pada angka kedalaman (dari prototipe sebelumnya) | Tinggi | Tinggi | Tingkat A/B/C dikomunikasikan sejak awal; angka kedalaman hanya dari model tervalidasi |
| R-15 | Data demo bocor ke produksi | Rendah | Tinggi | `ALLOW_DEMO_DATA=false`, flag + CHECK, badge |
| R-16 | Kompatibilitas versi library | Sedang | Sedang | Pin versi di Phase 0, lockfile |
| R-17 | Duplikasi dengan sistem pemantauan yang sudah ada di DAS Citarum | Sedang | Sedang | Inventaris D-27 sebelum Phase 5; desain adapter |

---

## 7. Strategi Pengujian

| Jenis | Alat | Mulai |
|---|---|---|
| Build & typecheck frontend | `next build`, `tsc`, ESLint | 0 |
| Unit/component frontend | Vitest + Testing Library | 1 |
| Unit & API backend | pytest + TestClient terhadap DB uji | 0 |
| Database connection & migration | pytest + Alembic up/down | 0 |
| GIS data validation | fixture vektor/raster sintetis (geometri, CRS, extent, nodata, COG, anomali, frekuensi) | 2 |
| CRS validation | QA otomatis per asset + test reproyeksi ke/dari EPSG:32748 | 2 |
| Docker Compose validation | `docker compose config` + healthcheck | 0 |
| Integrasi GEE (notebook & worker) | pytest bertanda `gee` (manual, berkredensial) + uji validasi manifest | 3 |
| End-to-end | Playwright | 4 |
| Performa (API, tile, 3D) | Uji beban ringan + profil | R |

---

## 8. Definition of Done

Berfungsi end-to-end dengan data nyata yang tersedia (atau state *unavailable* yang jelas); validasi & otorisasi di backend; aksi sensitif teraudit; test lulus; metadata data (sumber, periode, resolusi, pembaruan, `data_origin`, status verifikasi/kelas bukti) tampil; dokumentasi (dataset card, metodologi, runbook, ADR) diperbarui.

---

## 9. Status Keputusan

Seluruh usulan disetujui pemilik produk pada 16 Desember 2026 (lihat Addendum §J dan [TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md)). Hal yang masih perlu dikonfirmasi tercantum di laporan percakapan terakhir dan akan dipindahkan ke sini setelah dijawab.

<!-- daftar lama dipertahankan sebagai riwayat -->
<details><summary>Daftar keputusan yang telah disetujui</summary>

1. Persetujuan PRD v1.1 (PRD v1.0 + Addendum 01 Karawang).
2. Penempatan autentikasi di Phase 2 dan Milestone R (ADR-020).
3. DAS lokal di luar DAS Citarum yang ikut dimasukkan (mis. Cilamaya) dan lebar buffer wilayah deteksi.
4. Periode arsip Sentinel-1 dan hujan.
5. Akun GEE (dibuat pemilik produk) — bucket GCS hanya untuk 3B.
6. Data lama tidak digunakan.
7. Status aplikasi `ews-karawang`: dibekukan sebagai referensi/demo (ADR-031).
8. Nama repo: `flood-intelligence` (ADR-027).
9. Object storage local & basemap (ADR-015, ADR-016); bahasa UI & cakupan responsif (ADR-021).

</details>
