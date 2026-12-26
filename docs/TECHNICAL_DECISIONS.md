# TECHNICAL DECISIONS (ADR Log)

Keputusan teknis yang melengkapi [PRD_Flood_Intelligence_Kabupaten_Karawang.md](../PRD_Flood_Intelligence_Kabupaten_Karawang.md) (PRD v1.1 mandiri; menggantikan PRD v1.0 & Addendum 01). **Status: Accepted** — ADR-001 s.d. ADR-036 disetujui pada 16 Desember 2026; **ADR-037 s.d. ADR-039** ditambahkan berdasarkan keputusan audit 25 Desember 2026. Revisi Karawang yang dibuat sebelum persetujuan ditandai *(rev. Karawang)*. Perubahan keputusan dicatat sebagai ADR baru yang menggantikan/memperjelas (*supersedes / refines*) ADR lama — ADR lama tidak dihapus.

Format: Konteks → Keputusan → Konsekuensi → Alternatif yang ditolak.

---

### ADR-001 — Struktur monorepo
- **Konteks:** PRD §6.5 meminta pemisahan frontend, API, GIS processing, dan infrastruktur.
- **Keputusan:** Satu repository: `apps/web` (Next.js), `services/api` (FastAPI + worker), `services/tiler` (TiTiler kustom), `infra/`, `docs/`. Tanpa monorepo tool (Turborepo/Nx) karena hanya ada satu aplikasi JS.
- **Konsekuensi:** Setup sederhana; CI dijalankan per direktori. Bila nanti ada paket JS bersama, pnpm workspace dapat ditambahkan.
- **Ditolak:** Repo terpisah per service (overhead koordinasi untuk tim kecil).

### ADR-002 — Satu codebase Python untuk API, worker, scheduler; SQLAlchemy sinkron + psycopg 3
- **Konteks:** API dan worker memakai model data dan konfigurasi yang sama. GeoPandas/Rasterio bersifat sinkron.
- **Keputusan:** Satu paket `app` dan satu image; service dibedakan oleh perintah (`uvicorn`, `celery worker`, `celery beat`). SQLAlchemy 2 mode **sinkron** dengan driver psycopg 3 untuk API dan worker; endpoint FastAPI sinkron berjalan di threadpool.
- **Konsekuensi:** Satu driver, satu pola sesi, kompatibel dengan GeoPandas (`to_postgis`). Image API ikut memuat library GIS (lebih besar) — diterima demi konsistensi. Beban pengguna internal diperkirakan rendah sehingga mode sinkron memadai; dievaluasi ulang bila uji beban menunjukkan sebaliknya.
- **Ditolak:** Async (asyncpg) di API + sync di worker (dua driver, dua pola sesi, kompleksitas tanpa kebutuhan beban yang terbukti).

### ADR-003 — Celery + Redis; database sebagai sumber kebenaran status job
- **Konteks:** FR-13 membutuhkan status job, retry aman tanpa duplikasi, log, dan jadwal (ingest hujan, cek freshness).
- **Keputusan:** Celery (worker + beat) dengan broker Redis. Status, parameter, log, dan error disimpan di `processing_jobs`/`processing_logs`. `idempotency_key` unik untuk job aktif/selesai; output memakai key storage deterministik dan upsert. Antrean terpisah `default`, `gis`, `gee` (konkurensi `gee` dibatasi).
- **Konsekuensi:** Celery cukup berat tetapi matang, mendukung retry, time limit, routing antrean, dan penjadwalan bawaan.
- **Ditolak:** RQ/Dramatiq (perlu scheduler tambahan), FastAPI BackgroundTasks (tidak tahan restart, berjalan di proses API).

### ADR-004 — Autentikasi: sesi opaque dari FastAPI, cookie HttpOnly, same-origin
- **Konteks:** FR-01 meminta session aman dan validasi di backend. PRD §6.3 meminta secret hanya di server.
- **Keputusan:** FastAPI adalah otoritas autentikasi. Password Argon2id (`argon2-cffi`). Login menghasilkan token acak; hash-nya disimpan di `user_sessions`; token dikirim sebagai cookie `HttpOnly; Secure; SameSite=Lax`. CSRF via double-submit cookie. Browser memanggil `/api/*` pada origin yang sama (rewrites Next.js di local, Caddy di produksi). Rate limiting login via Redis (implementasi kecil internal).
- **Konsekuensi:** Sesi dapat dicabut seketika (logout, nonaktif pengguna); tidak ada token di `localStorage`; tidak perlu CORS terbuka. Setiap request memerlukan lookup sesi (murah, terindeks).
- **Ditolak:** JWT stateless (sulit dicabut), Auth.js di Next.js (otoritas ganda; validasi tetap harus di backend).

### ADR-005 — RBAC: role di database, permission di kode
- **Keputusan:** Tabel `roles`/`user_roles` sesuai PRD; pemetaan role → permission di `auth/permissions.py` dengan unit test matriks. Dependency FastAPI `require_permission("...")`.
- **Konsekuensi:** Perubahan permission melalui code review dan test, bukan perubahan data runtime. Tabel `permissions` dapat ditambahkan bila administrator perlu role kustom.

### ADR-006 — Kebijakan CRS *(rev. Karawang)*
- **Keputusan:** Vektor disimpan EPSG:4326. CRS metrik **diambil dari konfigurasi wilayah** (`regions.metric_epsg`); untuk Karawang dan seluruh DAS Citarum: **EPSG:32748 (WGS 84 / UTM 48S)**. Raster analisis 10–30 m disimpan di CRS metrik wilayah; raster iklim global di CRS asli; file tanpa CRS ditolak; CRS asli dicatat.
- **Konsekuensi:** Interoperabilitas web sederhana; luas/panjang akurat; wilayah lain cukup mengganti konfigurasi (mis. Medan EPSG:32647). Tidak ada kode EPSG metrik yang di-hardcode.

### ADR-007 — COG di object storage + TiTiler kustom berbasis allowlist
- **Konteks:** TiTiler bawaan menerima parameter `url` arbitrer (risiko SSRF/pembacaan file tak terduga).
- **Keputusan:** Aplikasi tiler kecil di atas `titiler.core` dengan *path dependency* yang me-resolve `asset_id`/`layer_id` → `storage_uri` dari database (role `fip_tiler` read-only). Colormap/rescale dari `map_layers.style`.
- **Konsekuensi:** Sedikit kode tambahan; keamanan dan konsistensi legenda lebih baik.

### ADR-008 — Integrasi GEE: service account server-side; hasil analisis dipersist sebagai COG
- **Keputusan:** Kredensial service account di-mount sebagai Docker secret pada `worker` (dan `api` hanya bila fitur quick-look diaktifkan). Hasil analisis selalu diunduh/diekspor menjadi COG dan didaftarkan sebagai `data_assets`. Tile GEE `getMapId` hanya untuk pratinjau citra dan diberi label pratinjau.
- **Konsekuensi:** Reproducible, tidak bergantung token tile kedaluwarsa, tetap tersaji ketika GEE tidak tersedia. Butuh ruang storage dan waktu ekspor. Batas ukuran unduhan GEE ditangani dengan pemotongan tile atau `Export` ke Cloud Storage (membutuhkan bucket GCS — keputusan terbuka).

### ADR-009 — Penyajian vektor: GeoJSON untuk layer kecil, MVT PostGIS untuk layer besar
- **Keputusan:** GeoJSON (disederhanakan) untuk batas administrasi, sungai, kejadian, kandidat genangan, fasilitas. MVT via `ST_AsMVT` di endpoint FastAPI untuk bangunan dan sel populasi.
- **Konsekuensi:** Tanpa service tambahan. Martin dipertimbangkan hanya bila uji performa menunjukkan kebutuhan.

### ADR-010 — Klasifikasi asal data dan kebijakan DEMO DATA
- **Keputusan:** Atribut `data_origin` ∈ {`observed`, `reported`, `satellite_estimate`, `processed`, `modeled`, `demo`} pada dataset dan hasil, ditampilkan sebagai badge. Data demo diblokir di produksi (`ALLOW_DEMO_DATA=false`), wajib berlabel **DEMO DATA**, dan berbentuk sintetis yang jelas.
- **Konsekuensi:** Memenuhi PRD §7 tentang pemisahan observasi/olahan/estimasi secara teknis, bukan hanya konvensi.

### ADR-011 — Enum sebagai TEXT + CHECK
- **Keputusan:** Tidak memakai tipe `ENUM` PostgreSQL; gunakan `TEXT` + `CHECK`, dicerminkan oleh `enum.StrEnum` Python dan union type TypeScript hasil generate OpenAPI.
- **Konsekuensi:** Penambahan/penghapusan nilai cukup dengan migrasi constraint.

### ADR-012 — Strategi primary key
- **Keputusan:** UUID v4 (`gen_random_uuid()`) untuk entitas bisnis yang dirujuk lintas sistem/URL; `BIGINT IDENTITY` untuk tabel volume tinggi/append-only.
- **Konsekuensi:** ID tidak dapat ditebak di URL; tabel log tetap ringkas.

### ADR-013 — Zona waktu
- **Keputusan:** Simpan `TIMESTAMPTZ` (UTC). Tampilkan WIB (Asia/Jakarta, UTC+7). Agregasi harian mencatat `aggregation_tz`: produk harian CHIRPS mengikuti definisi hari produk; agregasi IMERG dihitung per hari WIB.
- **Konsekuensi:** Mencegah salah tafsir "hujan tanggal X" antar-sumber; perbedaan definisi hari ditampilkan di metadata.

### ADR-014 — State management frontend
- **Keputusan:** TanStack Query (server state), Zustand (state peta lintas komponen), URL search params (filter global), react-hook-form + zod (form). Tipe API dihasilkan dari OpenAPI FastAPI (`openapi-typescript`).
- **Konsekuensi:** Kontrak frontend–backend tervalidasi saat build; tidak ada duplikasi definisi tipe manual.

### ADR-015 — Basemap
- **Keputusan:** Local/Phase 1: style vektor terang tanpa API key (mis. OpenFreeMap "Positron"/"Bright") — sesuai larangan API key di frontend. Basemap citra: kandidat dengan lisensi yang diverifikasi terlebih dahulu. Produksi: opsi self-host PMTiles ekstrak wilayah (Protomaps) di object storage untuk menghilangkan ketergantungan pihak ketiga.
- **Konsekuensi:** Perlu verifikasi syarat penggunaan setiap penyedia basemap sebelum produksi; atribusi wajib ditampilkan.

### ADR-016 — Object storage berbasis S3 API
- **Keputusan:** Kode hanya bergantung pada S3 API (boto3). Local: server S3-compatible dalam container (MinIO dengan image yang dipin, atau alternatif seperti SeaweedFS/Garage bila distribusi/lisensi MinIO tidak sesuai — diverifikasi di Phase 0). Produksi: self-hosted di VPS atau managed S3-compatible (keputusan PRD §15 butir 2).
- **Konsekuensi:** Penyedia dapat diganti melalui environment variable tanpa perubahan kode.

### ADR-017 — Package manager & tooling
- **Keputusan:** Python 3.12 + `uv` (lockfile); Node.js LTS + `pnpm`. Lint/format: Ruff (Python), ESLint + Prettier (TS). Type check: mypy, `tsc --noEmit`. Test: pytest, Vitest; Playwright untuk e2e mulai Phase 4.
- **Konsekuensi:** Build reproducible dan cepat. Versi persis dipin di Phase 0 setelah uji kompatibilitas (Next.js ↔ shadcn/ui ↔ Tailwind; rasterio/GDAL wheel ↔ Python).

### ADR-018 — Konvensi API
- **Keputusan:** `/api/v1`; respons `{data, meta}`; error RFC 9457; pagination limit/offset (maks 500); filter spasial terbatas (`bbox`/`area_id`); `202 + job_id` untuk operasi panjang; GeoJSON EPSG:4326 dengan presisi 6 desimal.

### ADR-019 — Observability
- **Keputusan:** structlog (JSON) dengan `request_id`/`user_id`/`job_id`; endpoint liveness/readiness; healthcheck di setiap service Compose.

### ADR-020 — Penempatan autentikasi dan milestone kesiapan produksi
- **Konteks:** Urutan fase pada instruksi tidak menyebut autentikasi (FR-01, *Must*) maupun uji backup (acceptance MVP).
- **Keputusan:** Autentikasi & RBAC dikerjakan di awal Phase 2 (bersama skema identitas). Ditambahkan **Milestone R — Production Readiness** setelah Phase 4 (deploy VPS staging, TLS, backup + uji restore, monitoring).
- **Konsekuensi:** Phase 1 berjalan tanpa login (local saja, tidak dideploy publik).

### ADR-021 — Bahasa UI dan cakupan responsif (tidak berubah untuk Karawang; target resolusi minimum 1366×768 untuk perangkat instansi diadopsi dari rencana pilot sebelumnya)
- **Konteks:** PRD §6.4 menyebut desktop, tablet, dan mobile; instruksi menyebut desktop dan tablet.
- **Keputusan:** UI berbahasa Indonesia, nama menu mengikuti PRD §10.3. Desktop & tablet dioptimalkan penuh; mobile *read-friendly* (dashboard & peta dapat dibaca) tanpa optimasi workflow review/administrasi.
- **Status:** Accepted (16 Des 2026).

### ADR-022 — Tabel fase lanjutan dimigrasi saat fasenya aktif
- **Keputusan:** `water_level_observations`, `discharge_observations`, `model_runs`, `warnings`, `warning_approvals`, `warning_history` didesain sekarang, dimigrasi di Phase 5.
- **Konsekuensi:** Tidak ada skema mati; desain tetap memastikan kompatibilitas.

### ADR-023 — HAND dan flow direction dimajukan ke Phase 3 *(rev. Karawang; diperjelas oleh ADR-037)*
- **Konteks:** FR-06 menyatakan flow accumulation memerlukan hydrological conditioning. Untuk banjir dataran banjir Karawang, HAND (*Height Above Nearest Drainage*) adalah indikator fisik penting bagi titik rawan (E3) dan skenario 3D Tingkat B.
- **Keputusan:** Pemilihan metode dilakukan di awal Phase 3 dengan uji banding: (a) HAND dihitung dari DEM terkondisi (DEMNAS/GLO-30) dengan library conditioning lokal (kandidat WhiteboxTools atau pysheds — dipilih satu, dengan alasan tertulis), atau (b) produk HAND global (mis. MERIT Hydro 90 m) sebagai pendekatan awal setelah lisensi dicek. Jaringan drainase acuan memakai sungai resmi (D-09) bila tersedia, karena saluran irigasi di dataran Karawang mempengaruhi aliran.
- **Konsekuensi:** Tidak ada hasil hidrologi dari DEM yang belum dikondisikan; keterbatasan HAND di wilayah sangat datar dan berkanal dicatat di metodologi.

### ADR-024 — GDAL melalui wheel binding
- **Keputusan:** GDAL digunakan melalui wheel `rasterio`/`pyogrio` (sudah membundel GDAL); COG ditulis dengan `rio-cogeo`. Image `osgeo/gdal` hanya ditambahkan bila ada kebutuhan CLI GDAL yang tidak tercakup.
- **Konsekuensi:** Build image cepat dan menghindari konflik versi GDAL sistem vs wheel.

### ADR-025 — Metode deteksi genangan Sentinel-1 v1 (draft) *(rev. Karawang; diperjelas oleh ADR-039)*
- **Konteks:** Sawah irigasi di Karawang digenangi secara musiman (masa olah tanah/tanam) dan tambak di pesisir utara berisi air semi-permanen; keduanya tampak seperti air pada radar.
- **Keputusan (usulan):**
  1. **Deteksi anomali terhadap baseline musiman multi-tahun** pada polarisasi VV (VH pendukung), per orbit relatif: backscatter tanggal analisis dibandingkan dengan statistik (median/simpangan) akuisisi **pada periode musim yang sama** di tahun-tahun sebelumnya, sehingga genangan sawah yang "normal" untuk musimnya tidak terdeteksi sebagai anomali.
  2. Pembanding pre/post pada orbit relatif yang sama sebagai bukti tambahan untuk deteksi per kejadian.
  3. Speckle filter; ambang anomali terdokumentasi (parameter wilayah).
  4. Mask air permanen (JRC GSW); mask/flag **tambak** (JRC seasonality + data tambak D-15 bila ada); flag **sawah** (WorldCover/Dynamic World, LP2B bila ada); mask lereng curam (Karawang selatan); flag kawasan terbangun; minimum mapping unit.
  5. Output kandidat berstatus `satellite_detected` dengan `confidence_class` berbasis aturan.
- **Konsekuensi:** Lebih berat komputasinya (butuh arsip multi-tahun) tetapi menjadi dasar FR-16. Tidak ada klaim akurasi sebelum validasi terhadap kejadian terverifikasi. Didokumentasikan di `docs/methodology/flood-detection-s1-v1.md`.

### ADR-026 — Metode risk index v1 (draft) *(rev. Karawang; diperjelas oleh ADR-039)*
- **Keputusan (usulan):** Indeks berbasis indikator per **desa**: komponen *hazard* (bukti titik rawan genangan: luas, frekuensi, kelas bukti; indikator topografis), *exposure* (bangunan, populasi, fasilitas di titik rawan), *vulnerability* (bila data tersedia). Normalisasi min-max, bobot transparan dan **berlabel provisional** sampai disepakati pemangku kepentingan; komponen hilang dicatat, tidak diisi nol. Diberi label "indeks kerentanan/indikasi", bukan probabilitas banjir.
- **Konsekuensi:** Memenuhi FR-10 (transparan, berversi, dapat dijelaskan).

---

## ADR tambahan — Revisi Karawang

### ADR-027 — Konfigurasi wilayah sebagai data (region-agnostic)
- **Konteks:** Fokus pilot pindah dari Medan ke Karawang; pemilik produk ingin platform dapat dikembangkan ke wilayah lain dengan penyesuaian.
- **Keputusan:** Tabel `regions` menyimpan: kode, nama, tiga AOI (administratif, deteksi, hidrologis), `metric_epsg`, zona waktu, bbox awal, dan `settings` (parameter metode per wilayah). Entitas utama (wilayah administratif, unit hidrologi, dataset, kejadian, analysis run, titik rawan) memiliki `region_id`. Deployment pilot memakai satu wilayah aktif (`DEFAULT_REGION_CODE=karawang`); UI multi-wilayah tidak dibangun di MVP.
- **Konsekuensi:** Biaya kecil sekarang; onboarding wilayah baru = data + konfigurasi + validasi, bukan perubahan kode (lihat `docs/REGIONAL_ADAPTATION.md`). Nama repo ditetapkan **`flood-intelligence`** (keputusan pemilik produk, 16 Des 2026); rename folder lokal dilakukan oleh pemilik saat workspace ditutup agar tidak mengganggu sesi IDE.

### ADR-028 — Tiga wilayah analisis
- **Keputusan:** *Administratif* (Kabupaten Karawang), *deteksi* (Karawang + buffer) untuk pemrosesan Sentinel-1 10 m, *hidrologis* (seluruh DAS Citarum + DAS lokal yang melintasi Karawang) untuk hujan, terrain, dan konteks hidrologi. Hujan diringkas per sub-DAS (`hydrological_units`), bukan satu angka DAS.
- **Konsekuensi:** Volume pemrosesan radar tetap terkendali; pengaruh hulu tetap terlihat; hubungan hulu–hilir yang dimoderasi waduk tidak disederhanakan secara keliru.

### ADR-029 — Metode titik rawan genangan v1 (draft) *(diperjelas oleh ADR-039)*
- **Keputusan (usulan):**
  1. Dari arsip Sentinel-1 (wilayah deteksi), hitung per piksel: jumlah observasi valid dan jumlah deteksi anomali (ADR-025) → raster **frekuensi genangan** (COG).
  2. Ekstraksi poligon titik rawan: piksel dengan jumlah deteksi ≥ ambang (parameter wilayah) dan minimum mapping unit → poligon + centroid.
  3. Gabungkan bukti: E1 (frekuensi satelit), E2 (kejadian dalam radius/irisan sesuai presisi lokasi), E3 (HAND/elevasi relatif/cekungan/jarak sungai) → `evidence_class` ∈ {`confirmed`, `satellite_indicated`, `reported`, `topographic_potential`} dengan aturan tertulis.
  4. Atribut konteks lahan dari tutupan lahan + kepadatan bangunan → {`settlement`, `cropland`, `aquaculture`, `mixed`, `other`}.
  5. Setiap titik rawan menyimpan komponen bukti dan kalimat alasan klasifikasi; review manusia dapat mengonfirmasi/menolak.
- **Konsekuensi:** Output transparan dan dapat diaudit, bukan skor kotak hitam. Dokumen `docs/methodology/inundation-hotspots-v1.md` wajib ada sebelum layer dipublikasikan.

### ADR-030 — 3D Scenario Viewer bertingkat dengan terrain dari DEM sendiri *(Tingkat B & C diperbarui oleh ADR-037)*
- **Keputusan:** Terrain 3D memakai DEM COG milik platform yang disajikan TiTiler dengan encoding *terrain-RGB/terrarium* sebagai sumber `raster-dem` MapLibre (tanpa API key pihak ketiga). Tingkat A (data nyata) dan B (replay & skenario HAND indikatif) di Phase 4; Tingkat C (hasil model hidraulika per langkah waktu) di Phase 5. Frame animasi disimpan sebagai `data_assets` dengan `time_index`, di-pre-tile, dan dimuat di awal. Efek hujan/kilat (bila ada) memakai layer WebGL kustom yang dapat dimatikan dan menghormati `prefers-reduced-motion`. Leafmap dipakai di `notebooks/` untuk prototipe style 3D dan demo HTML berlabel.
- **Konsekuensi:** Tidak ada angka kedalaman, luas simulasi, lead time, atau efek intervensi sebelum Tingkat C tersedia. Prototipe `simulasi_karawang.html` menjadi rujukan visual, bukan rujukan angka.

### ADR-031 — Perlakuan terhadap pekerjaan pilot sebelumnya (`U:\Project\Banjir`)
- **Keputusan:** Aplikasi `ews-karawang` (Vite, statis) **dibekukan sebagai referensi/demo** dan tidak digabung secara kode; pola UI yang baik (layout map-centric 100vh, command palette pencarian wilayah, tabular numbers, target 1366×768) diadopsi ke frontend Next.js. **Seluruh data pekerjaan sebelumnya (olahan sendiri) tidak digunakan** — keputusan pemilik produk. *Lookup matrix* proxy kedalaman/lead time, data TMA mock, dan modul intervensi pompa heuristik tidak dibawa.
- **Konsekuensi:** Konsistensi dengan prinsip data PRD; modul intervensi dapat hadir kembali di Tingkat C dengan dasar model.

### ADR-032 — Jalur ekspor GEE: Drive/GCS untuk notebook, GCS untuk otomasi
- **Konteks:** Wilayah deteksi Karawang pada 10 m dan arsip Sentinel-1 multi-tahun jauh melampaui batas unduhan langsung GEE.
- **Keputusan:** Komputasi agregat arsip (frekuensi, baseline musiman) dilakukan di GEE dan diekspor sebagai task. **Phase 3A (notebook/Colab):** ekspor ke Google Drive (tanpa billing) atau GCS, lalu diimpor ke platform (ADR-033). **Phase 3B (otomasi worker):** ekspor ke bucket GCS, worker menyalin ke object storage platform, validasi COG, dan registrasi. Unduhan langsung hanya untuk produk kecil.
- **Konsekuensi:** Bucket GCS + service account tidak dibutuhkan di awal; baru wajib saat otomasi 3B. Biaya GCS kecil perlu dianggarkan saat itu.

### ADR-033 — Pemrosesan berbasis notebook (Google Colab) dengan manifest dan import terkontrol
- **Konteks:** Komputasi berat dijalankan oleh server GEE; Colab hanya klien. Pengembangan metode dan pemrosesan arsip satu kali lebih efisien secara interaktif. Colab tidak cocok untuk proses terjadwal (sesi terputus saat idle, batas durasi).
- **Keputusan:**
  1. **Colab/notebook** untuk eksplorasi, pengembangan & penyetelan metode, dan pemrosesan arsip berat yang jarang dijalankan (frekuensi genangan, baseline musiman Sentinel-1, DEM & HAND, backfill hujan).
  2. **Worker platform** untuk proses rutin terjadwal (hujan harian, freshness) dan job yang dipicu dari aplikasi (deteksi per kejadian).
  3. Notebook wajib disimpan di `notebooks/` (versi Git) dengan sel parameter; tanpa kredensial tertulis (`ee.Authenticate()` akun pemilik atau Colab Secrets).
  4. Setiap ekspor disertai **manifest JSON**: koleksi GEE + rentang tanggal, AOI, parameter, versi metodologi, commit notebook, waktu proses, pelaksana, CRS, daftar file + checksum.
  5. Hasil masuk melalui job `external_import` (Data Management): validasi manifest, CRS (EPSG:32748), extent, nodata, COG; registrasi `data_assets` dengan `datasets.source_type='notebook'` dan lineage ke metodologi.
  6. Logika inti GEE ditulis sebagai modul Python yang dapat dipanggil dari notebook **dan** dari worker, agar metode tidak bercabang saat dipindah ke otomasi.
- **Konsekuensi:** Phase 3 dapat dimulai lebih cepat dengan akun GEE pribadi pemilik produk; hasil tetap dapat ditelusuri dan diaudit. Hasil notebook tanpa manifest ditolak oleh import.

### ADR-034 — Profil sumber daya development lokal (RAM ±8 GB)
- **Konteks:** Mesin developer saat ini: RAM ±7,9 GB, 8 CPU logis; ruang kosong drive C: ±32 GB (lokasi default disk Docker), drive U: ±6,6 GB (lokasi repo).
- **Keputusan:** (1) Saat development, `web` (Next.js dev server) dijalankan **langsung di host** dengan Node 22 (lebih hemat RAM dan hot reload lebih cepat di Windows); di produksi tetap container. (2) Batas memori Docker Desktop ±4–5 GB; batas memori per container; konkurensi worker = 1; konfigurasi PostgreSQL untuk memori kecil. (3) Profil Compose `core` (db, redis, api) dan `geo` (worker, scheduler, tiler, storage) dinyalakan sesuai kebutuhan fase. (4) Raster besar tidak disimpan di repo/`data/` pada drive U:, melainkan di volume object storage (disk Docker di C:).
- **Konsekuensi:** Stack tetap dapat dijalankan di laptop saat ini; uji performa realistis dilakukan di VPS staging (Milestone R).

### ADR-035 — Data publik non-resmi untuk prototype dan Git lokal
- **Konteks:** Data resmi (batas desa, batas DAS) memerlukan permintaan/registrasi; pemilik produk mengizinkan sumber publik non-resmi untuk prototype dan memilih Git lokal tanpa remote.
- **Keputusan:**
  1. Sumber publik non-resmi (HDX COD-AB, HydroBASINS, OSM, Open Buildings, WorldPop, dll. — lihat `docs/DATA_REQUIREMENTS.md` §9) boleh dipakai untuk prototype. Dataset diberi atribut `attributes.prototype_source=true`, label UI **"Sumber non-resmi (prototype)"**, `visibility=internal`, dan publikasi layer publik diblokir oleh validasi service. Saat data resmi tersedia, data prototype di-*supersede* (tidak dihapus).
  2. Repo memakai **Git lokal** (branch `main`). GitHub Actions ditunda; sebagai gantinya Phase 0 menyediakan **quality gate lokal** (`scripts/check.ps1`: lint, typecheck, test, build, `docker compose config`) dan pre-commit hook opsional. Konfigurasi CI ditambahkan saat repo remote dibuat.
- **Konsekuensi:** Prototype tidak terhambat perolehan data resmi; risiko data non-resmi tampil sebagai data resmi dicegah oleh label dan aturan publikasi. Tanpa remote, cadangan repo menjadi tanggung jawab lokal — disarankan backup folder berkala atau membuat remote private kemudian.

### ADR-036 — Profil infrastruktur prototype (Accepted, 16 Des 2026)
- **Konteks:** Pemilik produk meminta prototype terlebih dahulu; laptop RAM ±8 GB; pemrosesan berat sudah dipindahkan ke Colab/GEE (ADR-033).
- **Keputusan:** Selama prototype ([PROTOTYPE_PLAN.md](../PROTOTYPE_PLAN.md)):
  1. Hanya 3 container: `db`, `api`, `tiler`; Next.js di host.
  2. Job platform dijalankan oleh **runner CLI** yang memakai service dan tabel `processing_jobs`/`processing_logs` yang sama; Celery/Redis/scheduler ditambahkan di MVP tanpa mengubah service.
  3. Storage memakai backend **filesystem** (`file://`, volume Docker) di balik abstraksi storage yang sama dengan backend S3; MinIO/S3 di MVP.
  4. Autentikasi minimal (login, sesi, 3 role di-seed, pengguna via CLI) memakai desain final ADR-004/005.
  5. Metodologi berstatus `v0-prototype` dan `unvalidated`.
- **Konsekuensi:** Prototype ringan dan tetap sejalan dengan arsitektur final; tidak ada kode yang dibuang, hanya backend/adapter yang ditambah di MVP.

---

## ADR tambahan — Revisi Audit Lintas Dokumen (25 Desember 2026)

### ADR-037 — Pembatasan HAND pada Dataran Bertanggul & Kontrak Engine-Agnostic FR-17 Tingkat C *(memperbarui ADR-023 & ADR-030)*
- **Konteks:** Dataran tengah–utara Karawang sangat landai (`0–15 m dpl`) dan dipotong oleh jaringan saluran irigasi teknis bertanggul (*Saluran Induk Tarum Barat/Utara/Timur*), tanggul Citarum, dan tol Jakarta–Cikampek. Metode HAND (*bathtub static connectivity*) tidak dapat memodelkan tanggul, pintu air, maupun efek *impounding*. Selain itu, `HEC-RAS 2D` bersifat *Windows-centric* dan lambat untuk simulasi *compound flooding* skala seluruh kabupaten.
- **Keputusan:**
  1. **HAND dibatasi hanya sebagai indikator konteks fisik E3** dan **tidak digunakan** untuk membuat skenario luasan berbasis tinggi muka air di FR-17 Tingkat B.
  2. **FR-17 Tingkat B** difokuskan pada **Replay Historis** deteksi satelit Sentinel-1 terverifikasi dan catatan kejadian banjir BPBD (`D-10`) per tanggal kejadian.
  3. **FR-17 Tingkat C** ditetapkan **engine-agnostic** pada kontrak data (`model_runs` menyimpan raster COG / NetCDF standar untuk kedalaman $h(t)$ dan kecepatan $v(t)$ per langkah waktu, dilengkapi metrik kalibrasi NSE/RMSE/CSI).
  4. **SFINCS (`HydroMT-SFINCS`)** ditetapkan sebagai mesin simulasi utama terotomasi di Linux/Docker untuk skenario *compound flooding* skala kabupaten Karawang (fluvial + pluvial + pasang surut + *subgrid levees*), sambil tetap mendukung **impor hasil HEC-RAS 2D resmi** dari BBWS Citarum/konsultan (dan ANUGA opsional untuk *levee breach* lokal).
  5. **Sunset Gate Lisensi Non-Komersial:** `MERIT Hydro (CC-BY-NC 4.0)` wajib diganti dengan HAND internal berbasis **DEMNAS BIG (±8 m)** (datum vertikal `EGM2008`) sebelum rilis produksi atau kontrak komersial Pemda.
- **Konsekuensi:** Mencegah peta skenario luasan HAND yang menyesatkan secara fisik; arsitektur Tingkat C siap diotomasi penuh di stack Python/Linux tanpa menolak produk standar PUPR (`HEC-RAS 2D`).
- **Ditolak:** Skenario luasan berbasis HAND 90 m di wilayah bertanggul; mengunci platform hanya pada HEC-RAS 2D.

### ADR-038 — Tata Kelola Edit Manual (`manual_override`), Rekonsiliasi Re-Import, & Transisi Operasional
- **Konteks:** Platform kini mendukung CRUD & verifikasi fasilitas penting (`/map`, `/facilities`), kejadian banjir (`/map`, `/flood-history`), dan review hotspot (`/hotspots`). Tanpa kebijakan tata kelola, impor ulang dataset resmi (Dinkes/Disdik/BPBD) berisiko menimpa hasil kerja lapangan operator.
- **Keputusan:**
  1. **Preservasi `manual_override` (Wajib):** Setiap record dengan `manual_override=true` (atau status verifikasi/review/catatan yang dibuat petugas) **tidak boleh ditimpa secara diam-diam** saat re-import data resmi baru. Impor ulang wajib melewatkan field yang telah diverifikasi manual atau memasukkannya ke antrean rekonsiliasi yang diaudit (`audit_logs`).
  2. **Review Berjenjang (*Maker–Checker*) & Bukti Lapangan (MVP):** Promosi status berdampak tinggi (`confirmed` pada hotspot/kejadian) disiapkan untuk mendukung verifikasi dua lapis opsional serta lampiran foto/nomor surat kejadian BPBD.
  3. **Transisi Akun GEE (Phase 3B):** Sebelum serah terima operasional ke Pemkab Karawang, autentikasi GEE wajib dipindahkan dari akun pribadi pemilik produk (ADR-033) ke akun/proyek Google Cloud resmi instansi.
- **Konsekuensi:** Pekerjaan lapangan petugas terjaga secara permanen lintas siklus pembaruan data; mengurangi risiko *single point of failure* akun pribadi.

### ADR-039 — Standar Validasi SAR & Hotspot `v1-validated` *(memperjelas ADR-025, ADR-026, ADR-029)*
- **Konteks:** Pada `v0-prototype`, baseline 2 musim (`wet`/`dry`) dengan VV tunggal belum cukup meredam pola tanam padi IP200–IP300 golongan air PJT II; kegagalan Sentinel-1B (Des 2021) menurunkan revisit ke 12 hari; jendela 3 tahun (2023–2026) melewatkan banjir besar 2020–2021; serta *double-bounce* + MMU 5.000 m² pada grid 20 m menimbulkan *urban blind spot* yang berpotensi membiaskan peringkat desa FR-10.
- **Keputusan:**
  1. **Prototype:** Tetap menggunakan jendela deteksi kejadian 3 tahun terakhir, namun perhitungan baseline musiman sawah/tambak di GEE tetap memanfaatkan **arsip penuh sejak 2017** (bila beban komputasi memungkinkan) untuk menekan bias anomali iklim (El Niño 2023–2024).
  2. **Syarat Wajib Naik ke `v1-validated`:**
     - Arsip penuh **Sentinel-1 & CHIRPS sejak 2017** (mencakup banjir besar Februari 2020 & Februari 2021).
     - Baseline musiman ***rolling window* ±30–45 hari / per bulan** (persentil P15/MAD) + **dual-pol `VV+VH`** (`VH/VV`) + integrasi masker sawah/tambak RTRW (`D-14`/`D-15`) sejak prapemrosesan radar + normalisasi *orbit overlap*.
     - **MMU adaptif** per konteks lahan (`1.500–2.000 m²` pada `settlement`, `5.000–10.000 m²` pada `cropland`/`other`, pada grid 10 m).
     - Aturan fusi E1–E2 normatif (`exact/street ≤ 100 m`, `approximate ≤ 250 m`, `village` konteks tanpa auto-promote) dan keseimbangan bobot bukti **E2 terverifikasi BPBD** pada peringkat desa FR-10 untuk memitigasi *urban blind spot* SAR.
- **Konsekuensi:** Menghilangkan ketidaksinkronan antara dokumen metodologi dan kode, sekaligus menetapkan syarat ilmiah terukur sebelum menaikkan status dari `v0-prototype` ke `v1-validated`.
