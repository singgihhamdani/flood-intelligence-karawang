# ARCHITECTURE — Flood Intelligence Platform (Pilot Kabupaten Karawang)

| Item | Detail |
|---|---|
| Versi dokumen | 0.3 (revisi Karawang — disetujui pemilik produk 16 Des 2026) |
| Sumber kebutuhan | [PRD_Flood_Intelligence_Kabupaten_Karawang.md](PRD_Flood_Intelligence_Kabupaten_Karawang.md) (PRD v1.1 mandiri — menggantikan addendum terdahulu) |
| Dokumen terkait | [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), [DATABASE_DESIGN.md](DATABASE_DESIGN.md), [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md), [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md), [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md) |

> Dokumen ini menjelaskan arsitektur logis dan fisik. Keputusan teknis yang **tidak** dinyatakan eksplisit di PRD diberi rujukan `ADR-xxx` dan dijelaskan di [TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md). Seluruh ADR berstatus *Accepted* (16 Des 2026).

---

## 1. Prinsip Arsitektur

1. **Data-truthful by design** — setiap angka, layer, dan hasil analisis membawa metadata: sumber, periode, resolusi, waktu pembaruan, metode, `data_origin`, dan status verifikasi. Kontrak API memaksa hal ini (indikator tanpa data → `status: "unavailable"`, bukan angka 0).
2. **Pemisahan observasi, olahan, estimasi, dan laporan** — dikodekan sebagai atribut `data_origin` di level dataset dan hasil (ADR-010).
3. **Pemrosesan berat tidak pernah berjalan di request HTTP** — semua proses GEE/raster/overlay besar menjadi *background job* dengan job ID (FR-13).
4. **Raster besar di object storage (COG), metadata di PostGIS** — database hanya menyimpan URI, checksum, CRS, bbox, dan lineage.
5. **Backend adalah satu-satunya otoritas keamanan** — RBAC divalidasi di API; frontend hanya menyesuaikan tampilan.
6. **Modular monolith** — satu codebase backend dengan modul per domain; tidak memecah menjadi microservices pada MVP (beban dan tim kecil).
7. **Reproducible & traceable** — setiap hasil olahan dapat ditelusuri ke input asset, versi metodologi, parameter, dan job yang membuatnya.
8. **Portabel local → VPS** — konfigurasi berbasis environment variable; Docker Compose identik secara struktur antara local dan produksi.
9. **Region-agnostic** — batas, AOI, CRS metrik, zona waktu, dan parameter metode adalah data konfigurasi wilayah (`regions`), bukan kode (ADR-027). Wilayah aktif pilot: **Kabupaten Karawang**.

---

## 2. Konteks Sistem

```mermaid
flowchart LR
    subgraph EXT["Sumber Data Eksternal"]
        GEE["Google Earth Engine · SRTM, GLO-30, CHIRPS, IMERG, Sentinel-1/2, WorldCover, JRC GSW"]
        AGENCY["Instansi · BPBD Karawang, BNPB, BMKG, BBWS Citarum, PJT II, BIG, BPS, Pemkab"]
        OPEN["Data terbuka · OSM, WorldPop, Open Buildings"]
    end

    subgraph PLATFORM["Flood Intelligence Platform"]
        WEB["web · Next.js + MapLibre"]
        API["api · FastAPI"]
        WORKER["worker + scheduler · Celery (GIS/GEE jobs)"]
        TILER["tiler · TiTiler (custom)"]
        DB[("db · PostgreSQL + PostGIS")]
        REDIS[("redis · broker / rate limit")]
        S3[("object storage · S3-compatible, COG")]
    end

    USER["Pengguna · Admin, Analyst, Operator, Decision Maker, Public (opsional)"]

    USER -->|HTTPS| WEB
    WEB -->|/api/v1| API
    WEB -->|raster tiles| TILER
    API --> DB
    API --> REDIS
    API -->|enqueue job| REDIS
    REDIS --> WORKER
    WORKER --> DB
    WORKER --> S3
    WORKER -->|service account| GEE
    TILER -->|read COG| S3
    TILER -->|resolve layer→URI| DB
    AGENCY -->|file delivery / import| API
    OPEN -->|import job| WORKER
```

---

## 3. Komponen dan Tanggung Jawab

| Service (Compose) | Teknologi | Tanggung jawab | Terekspos publik? |
|---|---|---|---|
| `web` | Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, MapLibre GL JS, TanStack Query | Dashboard, Map Explorer, layer manager, visualisasi, filter, UI manajemen pengguna/data | Ya (via reverse proxy) |
| `api` | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, GeoAlchemy2, Alembic | REST API `/api/v1`, autentikasi & RBAC, katalog data, query spasial ringan, MVT vector tiles, pembuatan job, audit log | Ya, hanya path `/api/*` |
| `worker` | Celery, GeoPandas, Rasterio, GDAL (via wheel), Shapely, pyproj, earthengine-api, rio-cogeo | Akuisisi GEE, pemrosesan DEM/hujan/Sentinel-1, import vektor, QA data, overlay exposure, risk scoring | Tidak |
| `scheduler` | Celery beat | Jadwal ingest hujan, pengecekan freshness (stale), housekeeping | Tidak |
| `tiler` | TiTiler (aplikasi kustom tipis di atas `titiler.core`) | Menyajikan tile raster COG berdasarkan `layer_id`/`asset_id` yang terdaftar (bukan URL bebas) | Ya, hanya path `/tiles/*` |
| `db` | PostgreSQL 17 + PostGIS 3.5 (versi dipin di Phase 0) | Data administratif, katalog, observasi, kejadian, hasil analisis, pengguna, audit | Tidak (jaringan internal saja) |
| `redis` | Redis 7 | Broker Celery, rate limiting login, cache ringan | Tidak |
| `storage` | S3-compatible (local: MinIO/alternatif, prod: self-hosted atau managed) | COG, GeoJSON/GeoParquet hasil olahan, file sumber asli, bukti kejadian | Tidak langsung (akses via presigned URL / tiler) |
| `proxy` (prod) | Caddy | TLS otomatis, routing `/`, `/api`, `/tiles`, security headers, kompresi | Ya (satu-satunya pintu masuk) |

Catatan: `api`, `worker`, dan `scheduler` memakai **image Docker yang sama** dengan perintah berbeda (ADR-002), sehingga model data, skema, dan konfigurasi tidak terduplikasi.

---

## 4. Alur Data Utama

### 4.1 Pipeline akuisisi & pemrosesan raster (contoh: DEM / hujan / Sentinel-1)

```mermaid
sequenceDiagram
    autonumber
    actor U as Analyst
    participant W as web
    participant A as api
    participant Q as redis (queue)
    participant K as worker
    participant G as Google Earth Engine
    participant S as object storage
    participant D as PostGIS
    participant T as tiler

    U->>W: Pilih dataset + periode + AOI
    W->>A: POST /api/v1/processing-jobs
    A->>D: INSERT processing_jobs (queued, idempotency_key)
    A->>Q: enqueue(job_id)
    A-->>W: 202 Accepted {job_id}
    K->>Q: ambil job
    K->>D: status=running, log
    K->>G: filter koleksi + clip AOI + komputasi
    G-->>K: hasil (download terpotong / export)
    K->>K: tulis COG, validasi CRS/nodata/COG
    K->>S: upload COG (key berversi)
    K->>D: INSERT data_assets, data_quality_checks, lineage
    K->>D: status=completed (atau failed + error)
    W->>A: GET /processing-jobs/{id} (polling)
    W->>A: GET /layers (layer baru status available)
    W->>T: GET /tiles/{layer_id}/{z}/{x}/{y}.png
    T->>D: resolve layer_id → storage_uri (allowlist)
    T->>S: range request COG
    T-->>W: tile PNG/WebP
```

### 4.2 Deteksi indikasi genangan dan verifikasi

```mermaid
stateDiagram-v2
    [*] --> satellite_detected: job deteksi Sentinel-1 selesai
    satellite_detected --> under_review: analyst/operator membuka review
    under_review --> verified: bukti pendukung cukup
    under_review --> rejected: bukan genangan (false positive)
    under_review --> unknown: bukti tidak cukup
    unknown --> under_review: bukti baru tersedia
    verified --> under_review: koreksi (wajib alasan, tercatat audit)
    rejected --> under_review: koreksi (wajib alasan, tercatat audit)
```

- Hasil deteksi **tidak pernah** otomatis menjadi `flood_events`. Analyst dapat *menautkan* deteksi ke kejadian yang sudah dilaporkan sebagai bukti, tetapi keduanya tetap entitas terpisah (FR-07, FR-08).
- Setiap transisi status disimpan di `flood_detection_reviews` (append-only) dan `audit_logs`.

### 4.3 Autentikasi (same-origin)

```mermaid
sequenceDiagram
    participant B as Browser
    participant P as proxy / Next.js rewrite
    participant A as api
    participant D as PostGIS
    B->>P: POST /api/v1/auth/login {email, password}
    P->>A: forward
    A->>A: rate limit (redis), verifikasi Argon2id
    A->>D: INSERT user_sessions (token_hash), audit_logs
    A-->>B: Set-Cookie: fip_session (HttpOnly, Secure, SameSite=Lax) + fip_csrf
    B->>P: GET /api/v1/... (cookie otomatis)
    P->>A: forward
    A->>D: validasi session + role
    A-->>B: 200 / 401 / 403
```

- Browser selalu memanggil API pada **origin yang sama** (`/api/*`): di local via `rewrites` Next.js, di produksi via Caddy. Tidak perlu CORS terbuka dan cookie tetap first-party (ADR-004).
- Request yang mengubah data (POST/PUT/PATCH/DELETE) wajib membawa header `X-CSRF-Token` yang cocok dengan cookie `fip_csrf` (double-submit).

---

## 5. Arsitektur Frontend

### 5.1 Struktur routing (App Router)

| Route | Halaman | Fase |
|---|---|---|
| `/login` | Login | 2 |
| `/` → `/overview` | Dashboard Overview | 1 (kontrak), 4 (data nyata) |
| `/map` | Map Explorer (2D/3D, Tingkat A) | 1 (UI), 3 (terrain 3D) |
| `/hotspots` | **Titik Rawan Genangan** + review | 4 |
| `/scenarios` | 3D Scenario Viewer (replay & skenario Tingkat B; Tingkat C di Phase 5) | 4–5 |
| `/rainfall` | Rainfall Monitoring | 4 |
| `/flood-detection` | Flood Detection + review | 4 |
| `/flood-history` | Flood History (kejadian) | 4 |
| `/risk` | Risk & Exposure | 4 |
| `/forecasting` | Forecasting — *Coming later* | 5 |
| `/early-warning` | Early Warning — *Coming later* | 5 |
| `/data` | Data Management (katalog, job, kualitas) | 2 |
| `/admin` | Administration (pengguna, role, audit) | 2 |

Route group `(app)` memakai layout dengan sidebar + topbar; `(auth)` memakai layout polos. Urutan navigasi mengikuti PRD §10.3 dengan tambahan **Titik Rawan Genangan** setelah Map Explorer dan **Scenario Viewer** sebelum Forecasting.

### 5.2 Pengelolaan state

| Jenis state | Mekanisme | Alasan |
|---|---|---|
| Server state (data API) | TanStack Query | Caching, retry, invalidasi, polling status job |
| Filter global (wilayah, periode) | URL search params | Dapat dibagikan/di-bookmark, sinkron antarhalaman |
| State peta (layer aktif, opacity, basemap, fitur terpilih) | Zustand store (`map-store`) | Dipakai bersama oleh canvas peta, layer manager, legenda, inspector tanpa prop drilling |
| Form | react-hook-form + zod (pola shadcn `Form`) | Validasi tipe-aman di sisi klien (backend tetap memvalidasi) |

### 5.3 Modul peta

- MapLibre dibungkus dalam komponen *client-only* (`dynamic(..., { ssr: false })`) karena membutuhkan `window`.
- **Layer registry** berasal dari API `/api/v1/layers` (Phase 2+). Frontend tidak menyimpan daftar layer produksi secara hardcoded.
- Satu adapter per `layer_type`: `geojson`, `vector_tiles` (MVT dari API), `raster_tiles` (TiTiler), `gee_tiles` (quick-look). Penambahan layer = konfigurasi data, bukan kode baru.
- Komponen peta: `MapCanvas`, `BasemapSwitcher`, `LayerManager` (9 grup: 8 grup PRD + Titik Rawan Genangan), `LayerItem` (toggle, opacity, status, loading/error), `Legend` (dinamis dari `legend` JSON), `LayerMetadataPanel`, `FeatureInspector`, `AreaSearch`, `TimeFilter` (untuk layer temporal), `ScaleBar`, `ResetViewControl`.
- Initial view: extent wilayah aktif dari `regions.default_view`. Sebelum batas resmi diimpor, digunakan bbox perkiraan Kabupaten Karawang (sekitar 107,08–107,65°BT, 6,60–5,93°LS, dari data pilot sebelumnya) yang **diberi catatan sebagai perkiraan**. Tombol beralih ke extent DAS Citarum.
- Mode 3D: `raster-dem` terrain dari DEM platform (via TiTiler), exaggeration dapat diatur, preset kamera (miring, dari atas, fokus wilayah), pitch dibatasi saat performa perangkat rendah (ADR-030).

### 5.4 Design system

- Token warna (PRD §10.2) didefinisikan sebagai CSS variables dan dipetakan ke tema Tailwind/shadcn:

| Token | Nilai | Penggunaan |
|---|---|---|
| `--background` | `#FFFFFF` | Latar utama |
| `--surface` | `#F8FAFC` | Panel, sidebar, latar kartu sekunder |
| `--foreground` | `#0F172A` | Teks utama |
| `--muted-foreground` | `#64748B` | Teks sekunder, metadata |
| `--primary` | `#2563EB` | Aksi utama, seleksi, fokus |
| `--border` | `#E2E8F0` | Garis pemisah |
| `--success` | `#16A34A` | Status baik/valid |
| `--warning` | `#D97706` | Perhatian/stale |
| `--danger` | `#DC2626` | Gagal/risiko tinggi |

- Font: Inter (via `next/font`, self-hosted saat build — tanpa request ke pihak ketiga saat runtime).
- **Satu sumber kebenaran status** (`lib/status/`): pemetaan setiap enum status (dataset, layer, job, verifikasi, kelas risiko, `data_origin`) ke `{label, warna, ikon}`. Komponen `StatusBadge` selalu menampilkan **ikon + label teks**, tidak hanya warna (PRD §6.4).
- Komponen bersama (dibangun sekali, dipakai ulang): `PageHeader`, `IndicatorCard` (nilai + unit + periode + sumber + waktu pembaruan + state *unavailable*), `DataStateBoundary` (loading / empty / error / unavailable), `DataOriginBadge` (Observasi / Estimasi satelit / Hasil olahan / Laporan / **DEMO DATA**), `SourceFootnote`, `FilterBar`, `DataTable` (TanStack Table via shadcn), `ChartCard` (Recharts via shadcn charts).
- Palet kelas risiko dan curah hujan memakai *sequential ramp* yang ramah buta warna (mis. ramp biru untuk hujan, kuning→merah untuk risiko) dan selalu disertai label kelas.

### 5.5 Arah UX

- **Overview** disusun berdasarkan prioritas keputusan, bukan dinding KPI: (1) strip status data & waktu pembaruan, (2) peta ringkas Karawang dengan **titik rawan genangan** dan desa prioritas, (3) indikator utama (hujan per sub-DAS & lokal, muka air/waduk bila ada, kandidat genangan terbaru, kejadian terverifikasi, exposure di titik rawan) masing-masing dengan sumber & periode, (4) aktivitas pemrosesan dan item yang menunggu review.
- **Map Explorer** full-bleed (map-centric, tanpa scroll halaman pada 1366×768): panel layer di kiri (dapat diciutkan), inspector/metadata di kanan, filter waktu di bawah, pencarian wilayah via command palette (Ctrl+K). Angka memakai `tabular-nums`.
- Desktop dan tablet adalah target utama; di mobile tampilan tetap dapat dibaca (panel menjadi *sheet*), tetapi workflow review/administrasi tidak dioptimalkan (lihat ADR-021).

---

## 6. Arsitektur Backend

### 6.1 Lapisan per modul (Clean Architecture proporsional)

```
router (HTTP, validasi skema, dependency auth)
   └── service (aturan bisnis, state machine, otorisasi tingkat objek)
         └── repository (query SQLAlchemy/PostGIS)
               └── models (ORM, GeoAlchemy2)
schemas (Pydantic: request/response)  ← dipakai router & service
```

- Modul domain: `auth`, `users`, `audit`, `regions`, `areas`, `hydrology` (DAS/sub-DAS), `reference` (sungai, fasilitas, bangunan, populasi), `catalog` (datasets, assets, layers, quality), `jobs`, `rainfall`, `observations` (muka air & waduk), `terrain`, `imagery` (scene Sentinel), `flood_events`, `flood_detections`, `hotspots`, `exposure`, `risk`, `scenarios` (3D Tingkat B), `overview`, kemudian `models` dan `warnings` (Phase 5).
- Paket `geoprocessing/` berisi logika GIS murni (fungsi yang dapat diuji tanpa HTTP/DB): `gee/`, `raster/`, `vector/`, `qa/`, `pipelines/`. Task Celery di `workers/tasks/` hanya mengorkestrasi: memuat parameter → memanggil pipeline → menyimpan asset/QA/lineage → memperbarui status.

### 6.2 Konvensi API

- Prefix `/api/v1`; dokumentasi OpenAPI otomatis di `/api/v1/docs` (dapat dimatikan/diproteksi di produksi).
- Respons daftar: `{ "data": [...], "meta": { "total", "limit", "offset" } }`; detail: `{ "data": {...} }`.
- Error: format RFC 9457 `application/problem+json` (`type`, `title`, `status`, `detail`, `instance`, `request_id`, `errors[]` untuk validasi).
- Pagination wajib untuk daftar (default `limit=50`, maksimum `500`). Filter spasial dibatasi (`bbox` atau `area_id`; tidak menerima geometri arbitrer berukuran besar di query string).
- Filter waktu memakai ISO 8601 dengan offset zona waktu.
- GeoJSON dikembalikan sebagai `FeatureCollection` dengan geometri EPSG:4326 dan presisi koordinat dibatasi (6 desimal ≈ 0,1 m).
- Operasi panjang → `202 Accepted` + `job_id`.

### 6.3 Daftar endpoint (baseline PRD §11 + pelengkap)

| Method | Endpoint | Deskripsi | Role minimum | Fase |
|---|---|---|---|---|
| GET | `/health`, `/health/ready` | Liveness / readiness (DB, PostGIS, Redis, storage) | publik/internal | 0 |
| POST | `/auth/login`, `/auth/logout` | Sesi | publik / login | 2 |
| GET | `/auth/me` | Profil & role | login | 2 |
| GET/POST/PATCH | `/users`, `/users/{id}` | Kelola pengguna & role | admin | 2 |
| GET | `/audit-logs` | Jejak audit | admin | 2 |
| GET | `/overview` | Ringkasan dashboard (indikator berstatus) | viewer | 1 (stub jujur), 4 |
| GET | `/areas`, `/areas/{id}`, `/areas/search` | Batas administrasi (GeoJSON/list/pencarian) | viewer | 2 |
| GET/POST/PATCH/DELETE | `/facilities`, `/facilities/{id}`, `/facilities/{id}/verify`, `/facilities/bulk-verify` | Daftar, input manual, edit/geser koordinat, verifikasi satuan/massal, & soft-delete fasilitas penting (`audit_logs`) | viewer (baca) / analyst (tulis) | 2–4 |
| GET | `/regions/current` | Konfigurasi wilayah aktif (AOI, bbox, CRS metrik, zona waktu) | viewer | 2 |
| GET | `/hydrological-units` | DAS/sub-DAS (GeoJSON) | viewer | 2 |
| GET | `/layers`, `/layers/{id}` | Katalog layer + metadata | viewer | 1 (registry), 2 |
| GET/POST/PATCH | `/datasets`, `/datasets/{id}`, `/datasets/{id}/assets` | Katalog dataset & versi | analyst | 2 |
| GET | `/datasets/{id}/quality-checks` | Hasil QA | analyst | 2 |
| POST | `/data-imports` | Upload file vektor/tabular → job import | analyst | 2 |
| POST | `/processing-jobs` | Membuat job pemrosesan | analyst | 2–3 |
| GET | `/processing-jobs`, `/processing-jobs/{id}`, `/processing-jobs/{id}/logs` | Status & log job | analyst/operator | 2 |
| POST | `/processing-jobs/{id}/retry`, `/cancel` | Retry aman / batalkan | analyst | 2 |
| GET | `/vector-tiles/{layer}/{z}/{x}/{y}.mvt` | MVT dari PostGIS (layer besar) | viewer | 3 |
| GET | `/rainfall` | Seri waktu & agregasi curah hujan (per sub-DAS / kecamatan) | viewer | 4 |
| GET | `/water-levels`, `/reservoirs` | Observasi muka air & operasi waduk (bila data tersedia) | viewer | 4 |
| GET | `/inundation-hotspots`, `/inundation-hotspots/{id}` | Titik rawan genangan + bukti | viewer | 4 |
| POST | `/inundation-hotspots/{id}/review` | Review titik rawan | operator/analyst | 4 |
| GET | `/terrain-tiles/{z}/{x}/{y}.png` (via tiler) | Terrain-RGB untuk 3D | viewer | 3 |
| GET/POST | `/scenarios` | Replay kejadian & skenario HAND indikatif (job) | viewer / analyst | 4 |
| GET | `/imagery/sentinel1/scenes` | Katalog akuisisi Sentinel-1 untuk AOI | analyst | 3 |
| GET/POST/PATCH/DELETE | `/flood-events`, `/flood-events/{id}`, `/flood-events/{id}/verify` | Histori kejadian banjir, verifikasi, & recompute bukti hotspot E2 (`audit_logs`) | viewer (baca) / operator (tulis) | 4 |
| GET | `/flood-detections` | Kandidat genangan | viewer | 4 |
| POST | `/flood-detections/{id}/review` | Verifikasi hasil deteksi | operator/analyst | 4 |
| GET | `/exposure` | Hasil exposure | viewer | 4 |
| GET | `/risk-assessments` | Hasil penilaian risiko + komponen | viewer | 4 |
| GET | `/methodologies` | Versi metode analisis | viewer | 3 |
| GET | `/exports/{resource}` (`.csv` / `.geojson`) | Ekspor | analyst | 4 |
| GET | `/model-runs` | Hasil model | analyst | 5 |
| GET/POST | `/warnings`, `/warnings/{id}/transition` | Workflow peringatan | sesuai matriks | 5 |

### 6.4 RBAC

| Permission | admin | analyst | operator | viewer | public (opsional) |
|---|:-:|:-:|:-:|:-:|:-:|
| Lihat dashboard, peta, layer `internal` | ✔ | ✔ | ✔ | ✔ | – |
| Lihat layer `public` yang dipublikasikan | ✔ | ✔ | ✔ | ✔ | ✔ |
| Kelola dataset, import, jalankan job | ✔ | ✔ | – | – | – |
| Publikasikan layer | ✔ | ✔ | – | – | – |
| Catat/ubah kejadian banjir | ✔ | ✔ | ✔ | – | – |
| Review deteksi satelit & titik rawan genangan | ✔ | ✔ | ✔ | – | – |
| Jalankan exposure/risk | ✔ | ✔ | – | – | – |
| Kelola pengguna & role, lihat audit | ✔ | – | – | – | – |
| Workflow peringatan (Phase 5) | ditetapkan setelah mekanisme otorisasi instansi disepakati | | | | |

Role disimpan di database (`roles`, `user_roles`); pemetaan role → permission didefinisikan di kode (`auth/permissions.py`) dan diuji dengan unit test matriks (ADR-005). Role *Decision Maker* di PRD dipetakan ke `viewer` dengan akses laporan; dapat dipisah menjadi role tersendiri bila kebutuhan aksesnya berbeda.

### 6.5 Background jobs

- Celery + Redis sebagai broker; **tabel `processing_jobs` adalah sumber kebenaran status**, bukan result backend Celery (ADR-003).
- Idempotensi: `idempotency_key = hash(job_type + parameter ternormalisasi)`. Job aktif/selesai dengan kunci yang sama tidak dibuat ulang; retry memakai job yang sama (`attempt + 1`). Penulisan asset memakai key object storage deterministik + `INSERT ... ON CONFLICT` sehingga retry tidak menduplikasi data.
- Antrean dipisah: `default` (ringan), `gis` (raster/vektor berat), `gee` (dibatasi konkurensinya untuk menghormati kuota GEE).
- Setiap task menulis `processing_logs` per langkah, menyimpan `error_code`/`error_message` bila gagal, dan memiliki batas waktu (`soft_time_limit`).

---

## 7. Arsitektur Geospasial

### 7.1 Kebijakan sistem koordinat (ADR-006)

| Penggunaan | CRS | Catatan |
|---|---|---|
| Penyimpanan vektor di PostGIS | **EPSG:4326** (WGS 84) | Semua kolom `geometry(<type>, 4326)` dengan SRID eksplisit + GiST index |
| Perhitungan metrik (luas, panjang, buffer, overlay exposure) | **CRS metrik wilayah** (`regions.metric_epsg`); Karawang & DAS Citarum: **EPSG:32748** (WGS 84 / UTM zone 48S) | Karawang (±107,1–107,7°BT, ±6°LS) dan DAS Citarum berada di zona UTM 48 belahan selatan |
| Raster hasil analisis resolusi 10–30 m (DEM, slope, HAND, mask/frekuensi Sentinel-1) | CRS metrik wilayah (EPSG:32748) | Ukuran piksel metrik konsisten, luas piksel akurat |
| Raster iklim global (CHIRPS, IMERG) | CRS asli (EPSG:4326) | Tidak di-resample berlebihan agar tidak terkesan lebih detail dari aslinya |
| Tampilan peta web | EPSG:3857 | Ditangani MapLibre/TiTiler saat tiling |
| Data instansi (DGN95/SRGI2013/UTM lokal) | Dibaca dari `.prj`/metadata | Direproyeksi saat ingest; CRS asli dicatat di `data_assets.source_crs`. File tanpa CRS **ditolak** (tidak diasumsikan) |

### 7.2 Kebijakan raster

- Format: Cloud Optimized GeoTIFF; blok 512×512, overview internal, kompresi DEFLATE (predictor sesuai tipe data), nilai `nodata` eksplisit, tipe data minimal yang memadai.
- Setiap COG divalidasi (`rio cogeo validate`) dan dicatat: CRS, resolusi, bbox, dtype, nodata, statistik band, checksum SHA-256.
- Konvensi key object storage:

```
s3://<bucket>/<env>/<dataset_slug>/v<version>/<YYYY>/<MM>/<DD>/<asset_name>.tif
s3://<bucket>/<env>/sources/<dataset_slug>/<upload_id>/<original_filename>   # file asli, immutable
s3://<bucket>/<env>/evidence/<flood_event_id>/<file>                          # bukti kejadian
```

- File tidak pernah ditimpa; versi baru → key baru, asset lama ditandai `superseded` (FR-15: jejak lama tidak dihapus).

### 7.3 Kebijakan vektor (ADR-009)

| Ukuran layer | Penyajian |
|---|---|
| Kecil (batas administrasi, sungai utama, kejadian, kandidat genangan per periode, fasilitas) | GeoJSON dari API, disederhanakan sesuai zoom bila perlu (`ST_SimplifyPreserveTopology`) |
| Besar (footprint bangunan, sel populasi) | Mapbox Vector Tiles dari PostGIS (`ST_AsMVT`) melalui endpoint API dengan `Cache-Control` |

Martin (tile server khusus) hanya dipertimbangkan bila pengujian performa membuktikan endpoint MVT di FastAPI tidak memadai.

### 7.4 Integrasi Google Earth Engine (ADR-008)

- Autentikasi **server-side** dengan service account (file JSON di-mount sebagai Docker secret; tidak di repository, tidak di frontend, tidak di image).
- Dua mode keluaran:
  1. **Persisted (default untuk analisis):** hasil di-*clip* ke AOI → diunduh/diekspor → COG di object storage → TiTiler. Reproducible, tidak bergantung pada token tile GEE yang kedaluwarsa, dan dapat ditelusuri.
  2. **Quick-look (eksplorasi):** tile GEE `getMapId` dibuat oleh backend untuk pratinjau citra; ditandai sebagai pratinjau, tidak dipakai sebagai dasar analisis tersimpan.
- AOI mengikuti tiga wilayah analisis (ADR-028): **deteksi** (Karawang + buffer) untuk Sentinel-1 10 m; **hidrologis** (seluruh DAS Citarum + DAS lokal) untuk hujan dan DEM 30 m; **administratif** untuk agregasi.
- **Pemrosesan arsip berat dijalankan dari notebook Colab** (komputasi tetap di server GEE) dan hasilnya diekspor ke Drive/GCS bersama manifest, lalu diimpor melalui job `external_import` (ADR-033). Otomasi rutin di worker (Phase 3B) memakai ekspor GCS → object storage platform (ADR-032).
- Logika GEE berada di modul Python bersama yang dipanggil oleh notebook maupun worker, sehingga metode tidak bercabang. Unduhan langsung hanya untuk produk kecil.
- Konkurensi job GEE dibatasi (antrean `gee`), dengan retry + exponential backoff untuk error kuota.

### 7.5 Penyajian raster (ADR-007)

- TiTiler dijalankan sebagai **aplikasi kustom tipis** yang menerima `asset_id`/`layer_id`, lalu me-resolve URI dari database (allowlist). Endpoint generik `?url=` tidak diekspos untuk mencegah SSRF dan pembacaan file arbitrer.
- Colormap dan rescale disimpan di konfigurasi `map_layers.style`, sehingga legenda di frontend dan render di tiler berasal dari definisi yang sama.
- Tile dikirim dengan `Cache-Control` (asset immutable → cache panjang).

### 7.6 Klasifikasi asal data (ADR-010)

| `data_origin` | Arti | Contoh | Label UI |
|---|---|---|---|
| `observed` | Pengukuran langsung | Penakar hujan BMKG, AWLR | Observasi |
| `reported` | Laporan pihak/instansi | Kejadian banjir BPBD, berita | Laporan |
| `satellite_estimate` | Estimasi berbasis satelit | CHIRPS, IMERG | Estimasi satelit |
| `processed` | Turunan dari data lain via metode terdokumentasi | Slope, mask kandidat genangan | Hasil olahan |
| `modeled` | Keluaran model/simulasi | Exposure, risk index, HEC-RAS | Estimasi model |
| `demo` | Data uji pengembangan | Grid uji UI | **DEMO DATA** |

Data `demo` hanya dapat dimuat bila `ALLOW_DEMO_DATA=true` (default `false` di produksi) dan selalu tampil dengan badge **DEMO DATA**.

### 7.7 Arsitektur 3D Scenario Viewer (ADR-030)

```mermaid
flowchart LR
    DEM["DEM COG (DEMNAS / GLO-30)"] --> TT["tiler: terrain-RGB"]
    TT --> TER["MapLibre raster-dem + setTerrain"]
    HS["Titik rawan, batas, sungai, bangunan"] --> DRAPE["Layer vektor di atas terrain"]
    S1["Mask deteksi per tanggal (COG)"] --> FR["Frame animasi (time_index)"]
    HAND["HAND COG + muka air observasi"] --> SC["Job skenario HAND (indikatif)"]
    SC --> FR
    MODEL["Hasil HEC-RAS 2D per langkah waktu (Phase 5)"] --> FR
    FR --> PLAYER["Player: slider waktu, play, preload frame"]
    TER --> VIEW["3D Scenario Viewer"]
    DRAPE --> VIEW
    PLAYER --> VIEW
```

| Tingkat | Sumber frame | Angka yang boleh tampil |
|---|---|---|
| A — Data nyata | Tidak ada animasi; layer statis di atas terrain | Atribut data sumber |
| B — Replay & skenario indikatif | Mask Sentinel-1 per tanggal; luasan HAND per tinggi muka air | Tanggal citra, luas deteksi (berlabel deteksi satelit), label "indikasi luasan" — **tanpa kedalaman** |
| C — Simulasi hidraulika | Raster hasil model tervalidasi | Kedalaman, kecepatan, luas, durasi, efek intervensi — beserta ketidakpastian & metrik validasi |

Frame disajikan dari COG via tiler, dimuat lebih dulu (preload) untuk animasi lancar. Efek hujan/kilat opsional (layer WebGL kustom), dapat dimatikan dan mengikuti `prefers-reduced-motion`.

---

## 8. Keamanan

- HTTPS untuk semua akses publik (Caddy, sertifikat otomatis).
- Secret hanya di server: `.env` (tidak di-commit), Docker secrets untuk kredensial GEE dan storage. Frontend hanya menerima variabel `NEXT_PUBLIC_*` yang tidak sensitif.
- Password di-hash dengan **Argon2id**; sesi berupa token acak opaque (hanya hash-nya yang disimpan), dapat dicabut, berbatas waktu.
- Rate limiting login & endpoint sensitif via Redis.
- Database, Redis, storage, worker tidak terekspos ke jaringan publik; hanya `proxy` yang membuka port 80/443.
- Role database terpisah: `fip_migrator` (DDL), `fip_app` (DML, tanpa UPDATE/DELETE pada `audit_logs`), `fip_readonly` (opsional untuk analitik).
- Upload file: validasi ekstensi + MIME + ukuran maksimum, diproses di worker (bukan di proses API), disimpan dengan nama yang dibangkitkan sistem.
- Security headers (CSP yang mengizinkan sumber tile yang terdaftar, HSTS, X-Content-Type-Options, Referrer-Policy).
- Audit: login, perubahan pengguna/role, publikasi layer, perubahan status verifikasi, import/hapus/arsip data, dan (Phase 5) seluruh transisi peringatan.

---

## 9. Deployment

### 9.1 Local development

```mermaid
flowchart TB
    subgraph host["Laptop developer (Docker Desktop / WSL2)"]
        web["web :3000 · next dev (hot reload)"]
        api["api :8000 · uvicorn --reload"]
        worker["worker"]
        scheduler["scheduler"]
        tiler["tiler :8081"]
        db[("db :5432")]
        redis[("redis :6379")]
        storage[("storage :9000 / console :9001")]
    end
    web -- rewrites /api --> api
    web -- /tiles --> tiler
    api --> db & redis
    worker --> db & redis & storage
    tiler --> db & storage
```

- Profil Compose untuk menghemat resource laptop: `core` (db, redis, api) dan `geo` (worker, scheduler, tiler, storage). Saat development, Next.js dijalankan langsung di host (Node 22) karena RAM laptop ±8 GB; container `web` dipakai di produksi (ADR-034).
- Port DB/Redis/storage hanya di-bind ke `127.0.0.1` di local.
- Bucket dan role DB dibuat otomatis oleh init container/script saat pertama kali dijalankan.

### 9.2 Produksi (VPS)

- Ubuntu LTS + Docker Engine + Compose plugin.
- `docker-compose.yml` (basis) + `docker-compose.prod.yml` (override: image ter-build, tanpa bind-mount source, restart policy, resource limit, Caddy).
- Volume persisten: `pgdata`, `redisdata`, (storage bila self-hosted), `caddy_data`.
- Backup: `pg_dump -Fc` terjadwal ke object storage terpisah + uji restore berkala (acceptance criteria MVP). Kebijakan retensi menunggu keputusan (PRD §15 butir 8).
- Monitoring minimal: healthcheck container, log JSON terpusat (`docker logs` → rotasi; opsi Loki/Grafana bila diperlukan), pemantauan disk/RAM/CPU.
- Staging: struktur Compose yang sama dengan `.env` berbeda (PRD §8.5).

### 9.3 Environment variables (ringkas)

| Variabel | Service | Contoh / catatan |
|---|---|---|
| `APP_ENV` | api, worker, web | `local` / `staging` / `production` |
| `DATABASE_URL` | api, worker, tiler | `postgresql+psycopg://fip_app:***@db:5432/fip` |
| `DATABASE_MIGRATOR_URL` | api (migrate) | role DDL terpisah |
| `REDIS_URL` | api, worker | `redis://redis:6379/0` |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_REGION` | api, worker, tiler | kredensial server-side |
| `GEE_SERVICE_ACCOUNT`, `GEE_PROJECT`, `GEE_KEY_FILE`, `GEE_EXPORT_BUCKET` | worker | Hanya untuk otomasi Phase 3B; path ke Docker secret; bucket GCS (ADR-032). Notebook memakai autentikasi akun pemilik |
| `DEFAULT_REGION_CODE` | api, worker, web | `karawang` |
| `SESSION_TTL_HOURS`, `SESSION_COOKIE_SECURE` | api | `true` di produksi |
| `ALLOW_DEMO_DATA` | api, worker | `false` di produksi |
| `CORS_ALLOWED_ORIGINS` | api | kosong (same-origin) kecuali kebutuhan khusus |
| `API_INTERNAL_URL` | web (server) | `http://api:8000` untuk rewrites/SSR |
| `NEXT_PUBLIC_APP_ENV`, `NEXT_PUBLIC_DEFAULT_BASEMAP` | web | tidak sensitif |
| `LOG_LEVEL`, `LOG_FORMAT` | semua | `json` di staging/produksi |

Konfigurasi divalidasi saat startup (pydantic-settings / zod) — aplikasi gagal start bila variabel wajib tidak ada.

---

## 10. Observability

- Log terstruktur JSON (structlog) dengan `request_id`, `user_id`, `job_id`; header `X-Request-ID` diteruskan dari proxy → api → worker.
- Endpoint `/api/v1/health` (liveness) dan `/api/v1/health/ready` (cek DB + versi PostGIS, Redis, storage).
- Status job, log job, dan hasil QA dapat dilihat dari UI Data Management.
- Metrik performa API (p95) diukur pada lingkungan uji yang disepakati (PRD §6.1).

---

## 11. Struktur Direktori Proyek

```
flood-intelligence/                    # nama repo (ADR-027)
├── PRD_Flood_Intelligence_Kabupaten_Karawang.md  # PRD v1.1 mandiri (aktif)
├── PRD_ADDENDUM_01_KARAWANG.md       # arsip (superseded)
├── IMPLEMENTATION_PLAN.md
├── PROTOTYPE_PLAN.md                 # irisan vertikal prototype (ADR-036)
├── ARCHITECTURE.md
├── DATABASE_DESIGN.md
├── README.md                         # ringkas + quick start
├── .env.example                      # semua variabel, tanpa nilai rahasia
├── .gitignore / .gitattributes / .editorconfig
├── docker-compose.yml                # basis (local)
├── docker-compose.prod.yml           # override produksi (VPS)
├── Makefile                          # shortcut opsional (perintah compose tetap didokumentasikan)
│
├── apps/
│   └── web/                          # Next.js (App Router, TypeScript)
│       ├── Dockerfile
│       ├── package.json / pnpm-lock.yaml / tsconfig.json / next.config.ts
│       ├── components.json           # konfigurasi shadcn/ui
│       ├── public/
│       └── src/
│           ├── app/
│           │   ├── (auth)/login/
│           │   ├── (app)/layout.tsx  # shell: sidebar + topbar
│           │   ├── (app)/overview/
│           │   ├── (app)/map/
│           │   ├── (app)/hotspots/
│           │   ├── (app)/scenarios/
│           │   ├── (app)/rainfall/
│           │   ├── (app)/flood-detection/
│           │   ├── (app)/flood-history/
│           │   ├── (app)/risk/
│           │   ├── (app)/forecasting/
│           │   ├── (app)/early-warning/
│           │   ├── (app)/data/
│           │   └── (app)/admin/
│           ├── components/
│           │   ├── ui/               # komponen shadcn (generated, tidak diubah sembarangan)
│           │   ├── layout/           # AppSidebar, Topbar, PageHeader
│           │   ├── data-display/     # IndicatorCard, DataTable, ChartCard, SourceFootnote
│           │   ├── feedback/         # DataStateBoundary, StatusBadge, DataOriginBadge
│           │   └── filters/          # FilterBar, AreaCombobox, DateRangePicker
│           ├── features/             # per domain: api hooks + komponen khusus
│           │   ├── map/              # MapCanvas, LayerManager, Legend, Inspector, Terrain3D, adapters/
│           │   ├── hotspots/
│           │   ├── scenarios/        # player animasi, preload frame, preset kamera
│           │   ├── overview/
│           │   ├── rainfall/
│           │   ├── flood-events/
│           │   ├── flood-detections/
│           │   ├── exposure-risk/
│           │   ├── catalog/
│           │   ├── jobs/
│           │   └── admin/
│           ├── lib/
│           │   ├── api/              # client fetch, error handling, generated OpenAPI types
│           │   ├── status/           # registry status → label/warna/ikon
│           │   ├── format/           # angka, tanggal (WIB), satuan
│           │   └── config/           # validasi env (zod)
│           ├── stores/               # map-store (Zustand)
│           └── styles/globals.css    # design tokens
│
├── services/
│   ├── api/                          # Python: API + worker + scheduler (satu image)
│   │   ├── Dockerfile
│   │   ├── pyproject.toml / uv.lock
│   │   ├── alembic.ini
│   │   ├── migrations/               # Alembic versions
│   │   ├── app/
│   │   │   ├── main.py               # FastAPI factory
│   │   │   ├── core/                 # config, database, security, logging, errors, pagination
│   │   │   ├── api/v1/router.py      # agregasi router modul
│   │   │   ├── modules/
│   │   │   │   ├── auth/  users/  audit/  regions/
│   │   │   │   ├── areas/  hydrology/  reference/  catalog/  jobs/
│   │   │   │   ├── rainfall/  observations/  terrain/  imagery/
│   │   │   │   ├── flood_events/  flood_detections/  hotspots/
│   │   │   │   ├── exposure/  risk/  scenarios/  overview/
│   │   │   │   └── (models/ warnings/ — Phase 5)
│   │   │   │       # tiap modul: models.py, schemas.py, repository.py, service.py, router.py
│   │   │   ├── geoprocessing/
│   │   │   │   ├── gee/              # auth, client wrapper, collections, download/export
│   │   │   │   ├── raster/           # COG writer/validator, terrain, zonal stats
│   │   │   │   ├── vector/           # import, reprojection, validity, dedupe, overlay
│   │   │   │   ├── qa/               # data quality checks
│   │   │   │   └── pipelines/        # dem.py, hand.py, rainfall.py, sentinel1.py, hotspots.py, exposure.py, risk.py, scenarios.py
│   │   │   ├── storage/              # S3 client, key conventions, checksum
│   │   │   ├── workers/              # celery_app.py, beat schedule, tasks/
│   │   │   └── cli/                  # bootstrap admin, seed roles, seed demo (guarded)
│   │   └── tests/
│   │       ├── unit/  api/  gis/  integration/
│   │       └── fixtures/             # raster & vektor sintetis kecil (CRS/geometri uji)
│   │
│   └── tiler/                        # TiTiler kustom (resolusi layer_id → COG)
│       ├── Dockerfile
│       ├── pyproject.toml
│       └── tiler/main.py
│
├── infra/
│   ├── postgres/init/                # extensions & roles (idempoten)
│   ├── storage/init/                 # pembuatan bucket
│   ├── caddy/Caddyfile
│   └── scripts/                      # backup.sh, restore.sh, healthcheck helpers
│
├── docs/
│   ├── DATA_REQUIREMENTS.md
│   ├── TECHNICAL_DECISIONS.md
│   ├── REGIONAL_ADAPTATION.md
│   ├── methodology/                  # flood-detection-s1-v1.md, inundation-hotspots-v1.md, terrain-v1.md, hand-v1.md, exposure-v1.md, risk-index-v1.md
│   ├── datasets/                     # dataset card per sumber data
│   └── runbooks/                     # local-setup.md, deployment-vps.md, backup-restore.md
│
├── notebooks/                        # Colab/Leafmap: pengembangan metode & pemrosesan arsip GEE (memanggil modul geoprocessing/gee, menghasilkan manifest — ADR-033)
├── scripts/
│   ├── check.ps1                     # quality gate lokal: lint, typecheck, test, build, compose config (ADR-035)
│   └── data/                         # skrip unduh sumber publik (HDX, Overpass) + pencatatan URL/tanggal/checksum
├── data/                             # git-ignored; staging file lokal (raw/, interim/) + README
└── .github/workflows/ci.yml          # DITUNDA — ditambahkan saat repo remote dibuat (Git lokal, ADR-035)
```

Alasan struktur:

- `apps/` vs `services/` memisahkan aplikasi yang dilihat pengguna dari layanan backend (PRD §6.5 Maintainability).
- Modul backend per domain menjaga file tetap kecil dan tanggung jawab jelas; `geoprocessing/` dapat diuji tanpa HTTP/DB.
- `features/` di frontend mengelompokkan kode per domain, sementara `components/` hanya berisi komponen yang benar-benar dipakai lintas domain — mencegah duplikasi komponen.
- `notebooks/` dan `data/` tidak masuk build produksi.

---

## 12. Keterbatasan Arsitektur yang Disadari

- Modular monolith + satu VPS memiliki batas skala; dipilih sesuai PRD (tim kecil, deployment VPS awal). Worker dapat dipindah ke host lain tanpa perubahan kode bila beban meningkat.
- Pemrosesan bergantung pada ketersediaan & kuota GEE; data yang sudah diproses tetap dapat disajikan dari object storage walau GEE tidak tersedia.
- Akurasi analisis dibatasi oleh resolusi data global (DEM 30 m di dataran sangat datar, CHIRPS ±5 km, IMERG ±10 km) dan oleh jadwal lintasan Sentinel-1; dibahas di [DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md).
- Wilayah hidrologis (seluruh DAS Citarum) membuat volume data hujan & DEM lebih besar; pemrosesan radar 10 m sengaja dibatasi pada wilayah deteksi.
