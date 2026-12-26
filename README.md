# Flood Intelligence Platform — Kabupaten Karawang

Platform geospasial pendukung keputusan untuk memetakan **titik rawan genangan**, paparan permukiman dan fasilitas, serta konteks curah hujan per sub-DAS di **Kabupaten Karawang** (dengan cakupan hidrologis seluruh DAS Citarum dan DAS lokal terkait).

> **Status saat ini: Prototype Lengkap (Tahap P0–P5 — Pilot Kabupaten Karawang).** Data publik non-resmi yang digunakan pada tahap prototype diberi label jelas (`Prototype — data non-resmi`), terkunci `internal` (ADR-035), dan tidak untuk publikasi resmi (lihat [PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md), [docs/demo/README.md](docs/demo/README.md), dan [docs/demo/LEMBAR_KETERBATASAN_PROTOTYPE.md](docs/demo/LEMBAR_KETERBATASAN_PROTOTYPE.md)).

## Struktur Repositori

```text
flood-intelligence/
├── apps/web/               # Frontend Next.js (App Router, TypeScript, Tailwind, shadcn/ui)
├── services/api/           # Backend FastAPI, Alembic, geoprocessing, CLI runner
├── services/tiler/         # TiTiler kustom dengan allowlist asset dari PostGIS
├── config/regions/         # Konfigurasi wilayah berbasis data (default: karawang)
├── infra/postgres/init/    # Inisialisasi ekstensi PostGIS dan role database
├── scripts/                # Quality gate lokal (check.ps1) dan skrip akuisisi data
├── docs/                   # Keputusan teknis (ADR), kebutuhan data, adaptasi wilayah, runbook
└── data/inbox/             # Staging file unduhan lokal (git-ignored)
```

## Quick Start (Development Lokal — Profil Prototype)

Prasyarat: Docker Desktop (WSL2), Node.js 22 LTS + `pnpm`, Python 3.12 + `uv`. Panduan lengkap tersedia di [docs/runbooks/local-setup.md](docs/runbooks/local-setup.md).

1. **Salin konfigurasi environment:**
   ```powershell
   Copy-Item .env.example .env
   ```
2. **Jalankan 3 container prototype (`db`, `api`, `tiler`):**
   ```powershell
   docker compose up -d --build
   ```
3. **Jalankan migrasi Alembic baseline:**
   ```powershell
   docker compose exec api alembic upgrade head
   ```
4. **Verifikasi health & readiness:**
   - API liveness: `http://127.0.0.1:8000/api/v1/health`
   - API readiness (DB + PostGIS + storage): `http://127.0.0.1:8000/api/v1/health/ready`
   - Tiler liveness/readiness: `http://127.0.0.1:8081/health` dan `http://127.0.0.1:8081/health/ready`
5. **Jalankan frontend Next.js di host (ADR-034):**
   ```powershell
   cd apps/web
   pnpm install
   pnpm dev
   ```
   Buka `http://127.0.0.1:3000`.
6. **Jalankan quality gate lokal (ADR-035) & smoke test demo:**
   ```powershell
   .\scripts\check.ps1
   # Tambahkan -WithIntegration bila container db aktif, -WithE2E bila server web & API aktif
   pnpm --dir apps\web test:e2e
   ```
7. **Reset cepat database sebelum/sesudah demo:**
   ```powershell
   .\scripts\reset-demo-db.ps1 -Mode Soft
   # Atau -Mode Full untuk mengimpor ulang seluruh manifest aktif dari data/inbox/
   ```

## Fitur Operasional Utama

- **Peta Interaktif 2D/3D (`/map`)**: Terrain DEM GLO-30, bangunan 3D (Open Buildings v3), batas desa resmi Pemkab Karawang (`309` desa), jaringan sungai/irigasi/drainase (`5.674` segmen), titik rawan genangan E1/E2/E3, dan kejadian banjir BPBD.
- **CRUD & Verifikasi Fasilitas Penting & Kejadian Banjir (`/map`, `/facilities`, `/flood-history`, `/admin`)**: pengguna berwenang (`analyst` / `admin` / `operator`) dapat memverifikasi (satuan maupun massal), mengedit atribut & menggeser titik di peta, menambah data baru langsung dari peta atau tabel manajemen, menghapus/menonaktifkan titik tidak valid dengan hitung ulang bukti hotspot E2, serta menelusuri jejak audit (`audit_logs`) di halaman `/admin`.
- **Titik Rawan Genangan (`/hotspots`)**: pemisahan konteks lahan (Permukiman, Sawah KP2B, Tambak RTRW 2025), review analis berjejak audit, serta peringkat desa transparan.
- **Pemantauan Curah Hujan (`/rainfall`) & Katalog Data (`/data`)**: agregasi CHIRPS V3 per sub-DAS & kecamatan serta penelusuran metadata/QA/checksum dataset (`12/13` dataset aktif).

## Dokumen Utama

- [PRD_Flood_Intelligence_Kabupaten_Karawang.md](PRD_Flood_Intelligence_Kabupaten_Karawang.md) — **PRD v1.1 Mandiri (Spesifikasi Produk, FR-01 s.d. FR-17, NFR, & Acceptance Criteria Terukur)**
- [docs/DATA_SOURCES_MATRIX.md](docs/DATA_SOURCES_MATRIX.md) — **Matriks Sumber Data Aktif: Data Resmi (Pemda/BIG/RTRW 2025/BPBD) vs Data Open-Source / Satelit**
- [docs/datasets/pemda-karawang-official-datasets.md](docs/datasets/pemda-karawang-official-datasets.md) — Dataset cards integrasi 5 paket data resmi Pemda, BIG RBI, RTRW 2025 & BPBD Karawang
- [PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md) — Rencana irisan vertikal prototype (P0–P5)
- [docs/product-knowledge/PRODUCT_KNOWLEDGE_PEMDA.md](docs/product-knowledge/PRODUCT_KNOWLEDGE_PEMDA.md) — Materi Product Knowledge penawaran Pemda (beserta versi cetak [HTML](docs/product-knowledge/PRODUCT_KNOWLEDGE_PEMDA.html) & PDF)
- [docs/product-knowledge/PERMINTAAN_DATA_PEMDA.md](docs/product-knowledge/PERMINTAAN_DATA_PEMDA.md) — Daftar permintaan data resmi & templat serah terima menuju production-ready Pemda
- [docs/linkedin/LINKEDIN_POST.md](docs/linkedin/LINKEDIN_POST.md) — Copywriting & aset visual LinkedIn (carousel PDF `1080×1350`, multi-image `1080×1080`, cover `1200×627`)
- [docs/demo/README.md](docs/demo/README.md) — Panduan demo 9 langkah untuk audiens internal & BPBD/instansi
- [docs/demo/LEMBAR_KETERBATASAN_PROTOTYPE.md](docs/demo/LEMBAR_KETERBATASAN_PROTOTYPE.md) — Lembar keterbatasan non-teknis 1 halaman (siap cetak A4)
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) — Rencana lengkap menuju MVP & Phase 5 lanjutan
- [ARCHITECTURE.md](ARCHITECTURE.md) — Arsitektur logis, fisik, dan konvensi API
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md) — Skema fisik PostGIS, role DB, dan strategi migrasi
- [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md) — Log ADR-001 s.d. ADR-036
- [docs/TUTORIAL_MENJALANKAN_APLIKASI.md](docs/TUTORIAL_MENJALANKAN_APLIKASI.md) — **Tutorial lengkap menjalankan, menguji, dan mereset aplikasi via terminal**
- [docs/runbooks/local-setup.md](docs/runbooks/local-setup.md) — Runbook setup lokal Windows + Docker Desktop
