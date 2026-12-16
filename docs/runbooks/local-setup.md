# Runbook Setup Lokal — Flood Intelligence Platform (Prototype)

Panduan ini menyiapkan lingkungan development lokal pada **Windows + Docker Desktop (WSL2)** dengan profil sumber daya ringan untuk laptop RAM ±8 GB (ADR-034, ADR-036).

---

## 1. Prasyarat

| Komponen | Versi target | Cek |
|---|---|---|
| Docker Desktop (engine WSL2) | Compose v2+ | `docker compose version` |
| Node.js | 22 LTS | `node --version` |
| pnpm | 10.x | `pnpm --version` |
| Python | 3.12 | `python --version` |
| uv | 0.11+ | `uv --version` |
| Git | 2.40+ | `git --version` |

> **Batas memori WSL2 (laptop RAM ±8 GB — ADR-034):** buat atau sesuaikan `%USERPROFILE%\.wslconfig` agar WSL2 tidak menghabiskan RAM host:
> ```ini
> [wsl2]
> memory=4GB
> processors=4
> swap=2GB
> ```
> Setelah mengubah `.wslconfig`, jalankan `wsl --shutdown` lalu nyalakan ulang Docker Desktop.

> **Penyimpanan disk (ADR-034):** raster COG dan database disimpan pada Docker volume (`pgdata`, `storage_data`) di disk virtual Docker (biasanya drive `C:`), bukan di repositori. File mentah di `data/inbox/` diabaikan oleh Git dan sebaiknya dibersihkan setelah diimpor.

---

## 2. Profil Prototype (3 Container + Web di Host)

| Layanan | Lokasi | Port lokal (`127.0.0.1`) | Batas memori |
|---|---|---|---|
| `db` (PostgreSQL 17 + PostGIS 3.5) | Container | `5433` (internal `5432`) | 768 MB |
| `api` (FastAPI + Alembic + CLI) | Container | `8000` | 1024 MB |
| `tiler` (TiTiler allowlist) | Container | `8081` | 768 MB |
| `web` (Next.js App Router) | **Host (Node 22)** | `3000` | — |

Semua port container hanya di-bind ke `127.0.0.1` dan tidak terekspos ke jaringan luar.

---

## 3. Langkah Setup Awal

### 3.1 Siapkan berkas `.env`

Dari direktori root repositori:

```powershell
Copy-Item .env.example .env
```

Nilai bawaan di `.env.example` aman untuk development lokal. Jangan pernah meng-commit `.env`.

### 3.2 Nyalakan 3 container prototype

```powershell
docker compose up -d --build
```

Pantau status hingga seluruh container berstatus `healthy`:

```powershell
docker compose ps
```

Inisialisasi pertama akan otomatis:
- Membuat ekstensi `postgis`, `citext`, dan `pg_trgm`.
- Membuat role database terpisah: `fip_migrator`, `fip_app`, dan `fip_tiler`.
- Membuat database uji terpisah `fip_test` untuk pengujian migrasi & integrasi.

### 3.3 Jalankan migrasi Alembic baseline

```powershell
docker compose exec api alembic upgrade head
```

### 3.4 Verifikasi health & readiness

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health | ConvertTo-Json -Depth 5
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready | ConvertTo-Json -Depth 5
Invoke-RestMethod http://127.0.0.1:8081/health | ConvertTo-Json -Depth 5
Invoke-RestMethod http://127.0.0.1:8081/health/ready | ConvertTo-Json -Depth 5
```

Pastikan `api` `/health/ready` mengembalikan `"status": "ready"` dengan `database.status == "ok"` (memuat versi PostGIS 3.5 dan ekstensi `postgis`, `citext`, `pg_trgm`), `storage.status == "ok"`, dan `region.metric_epsg == 32748`.

Dokumentasi OpenAPI lokal tersedia di: `http://127.0.0.1:8000/api/v1/docs`.

### 3.5 Jalankan frontend Next.js di host

```powershell
Set-Location apps/web
pnpm install
pnpm dev
```

Buka `http://127.0.0.1:3000`. Next.js meneruskan request `/api/*` ke `http://127.0.0.1:8000/api/*` dan `/tiles/*` ke `http://127.0.0.1:8081/tiles/*` pada origin yang sama (ADR-004).

---

## 4. Quality Gate Lokal (ADR-035)

Sebelum commit, jalankan seluruh pemeriksaan lokal (compose config, ruff, mypy, pytest, eslint, `tsc --noEmit`, `next build`):

```powershell
.\scripts\check.ps1
```

Untuk menyertakan uji integrasi DB & siklus migrasi Alembic `upgrade head -> downgrade base -> upgrade head` terhadap `fip_test` (membutuhkan container `db` aktif):

```powershell
.\scripts\check.ps1 -WithIntegration
```

---

## 5. Perintah Operasional Harian

| Kebutuhan | Perintah |
|---|---|
| Melihat log JSON terstruktur | `docker compose logs -f api tiler` |
| Menghentikan container (data tetap aman) | `docker compose down` |
| Reset total database & storage volume | `docker compose down -v` lalu `docker compose up -d` |
| Uji koneksi role `fip_app` di PostGIS | `docker compose exec db psql -U fip_app -d fip -c "SELECT PostGIS_Full_Version();"` |
| Jalankan pytest API di container | `docker compose exec api pytest -m "not integration"` |

---

## 6. Pemecahan Masalah Umum

- **Script `01-init-db.sh` gagal dengan error `\r` (`bad interpreter`):** pastikan berkas memakai akhir baris `LF` sesuai `.gitattributes`. Bila volume `pgdata` terlanjur dibuat dalam kondisi setengah jalan, jalankan `docker compose down -v` lalu `docker compose up -d`.
- **Port `5432`, `8000`, `8081`, atau `3000` sudah dipakai:** ubah `DB_PORT`, `API_PORT`, atau `TILER_PORT` di `.env` dan sesuaikan `API_INTERNAL_URL`/`TILER_INTERNAL_URL`.
- **Peringatan hardlink `uv` di Windows (cache di `C:`, repo di `U:`):** atur `$env:UV_LINK_MODE = "copy"` (sudah diatur otomatis di `scripts/check.ps1`).
- **Endpoint `/api/v1/health/ready` mengembalikan `503`:** periksa field `checks` pada respons RFC 9457 untuk melihat komponen mana (`database`, `storage`, `region`) yang bermasalah.
