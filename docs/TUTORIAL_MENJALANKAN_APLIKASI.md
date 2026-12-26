# Panduan Lengkap Menjalankan Aplikasi (Untuk Pemula / Awam)

Panduan ini ditulis langkah demi langkah dengan bahasa sederhana agar siapa pun bisa menyalakan **Flood Intelligence Platform (Kabupaten Karawang)** di laptop Windows tanpa bingung.

---

## Mengenal Komponen Aplikasi (Secara Singkat)

Aplikasi ini terdiri dari **2 bagian utama** yang harus menyala bersamaan:
1. **Mesin Belakang (Backend — berjalan di Docker Desktop):**
   - `db` *(Database)*: tempat menyimpan seluruh data peta, batas desa, titik banjir, dan fasilitas.
   - `api` *(Server Data)*: jembatan yang mengambil dan menyimpan data (termasuk saat Anda edit/verifikasi fasilitas).
   - `tiler` *(Peta 3D)*: pembuat gambar elevasi/terrain 3D.
2. **Tampilan Web (Frontend — berjalan di Terminal Antigravity):**
   - `web` *(Next.js)*: halaman web yang Anda buka di browser (`http://localhost:3000`).

> **Intinya:** Nyalakan **Docker Desktop** dulu → nyalakan **Mesin Belakang** di Terminal 1 → nyalakan **Tampilan Web** di Terminal 2 → buka **Browser**.

---

## Persiapan Sebelum Mulai (Cek Sekali Saja)

Pastikan aplikasi berikut sudah terpasang di laptop Anda:
- **Docker Desktop** (untuk menjalankan database & server backend)
- **Node.js (v22)** dan **pnpm** (untuk menjalankan tampilan web)
- **Antigravity** (editor tempat kita membuka folder proyek dan terminal)

---

## Langkah 1 — Buka dan Nyalakan Docker Desktop

1. Tekan tombol **Windows** di keyboard, ketik **Docker Desktop**, lalu klik untuk membukanya.
2. Tunggu 30–60 detik sampai tulisan di pojok kiri bawah jendela Docker Desktop berubah menjadi hijau (**Engine running**).
3. **Jangan tutup (Quit) Docker Desktop** selama Anda memakai aplikasi. Anda boleh meminimalkan (*minimize*) jendelanya.

> **Tanda berhasil:** Ikon paus Docker di taskbar pojok kanan bawah sudah tidak berkedip/animasi lagi, dan status di dalam aplikasi bertuliskan **Engine running**.

---

## Langkah 2 — Buka Proyek & Terminal di Antigravity

1. Buka aplikasi **Antigravity**.
2. Pastikan folder proyek `U:\Project\flood-intelligence` sudah terbuka (bisa lewat menu **File → Open Folder...** lalu pilih `U:\Project\flood-intelligence`).
3. Buka terminal bawaan Antigravity dengan salah satu cara ini:
   - Klik menu di atas: **Terminal → New Terminal**, **atau**
   - Tekan shortcut keyboard: `` Ctrl + ` `` (tombol `Ctrl` + tombol di sebelah kiri angka `1`).
4. Akan muncul panel terminal **PowerShell** di bagian bawah layar, misalnya:
   ```text
   PS U:\Project\flood-intelligence>
   ```
   Pastikan alamat folder-nya berada di `U:\Project\flood-intelligence`. Jika belum, ketik perintah ini lalu tekan **Enter**:
   ```powershell
   Set-Location U:\Project\flood-intelligence
   ```

---

## Langkah 3 — Setup Pertama Kali (Hanya Perlu Sekali)

> Jika sebelumnya aplikasi ini **sudah pernah dijalankan** di laptop ini, Anda boleh langsung lompat ke **Langkah 4**.

Ketik perintah berikut satu per satu di terminal Antigravity, lalu tekan **Enter** di setiap perintah:

### 3.1 Salin file pengaturan awal (`.env`)
```powershell
Copy-Item .env.example .env
```
*(Jika muncul pesan file sudah ada, abaikan saja dan lanjut ke 3.2.)*

### 3.2 Bangun dan nyalakan 3 mesin backend di Docker
```powershell
docker compose up -d --build
```
- Proses pertama kali biasanya memakan waktu **2–5 menit** karena Docker mengunduh paket yang dibutuhkan.
- Tunggu sampai kursor kembali ke `PS U:\Project\flood-intelligence>`.

### 3.3 Cek apakah ketiga mesin sudah sehat (`healthy`)
```powershell
docker compose ps
```
> **Tanda berhasil:** Pada kolom `STATUS`, ketiga layanan (`db`, `api`, `tiler`) bertuliskan **Up ... (healthy)**. Jika masih `starting`, tunggu 10–15 detik lalu ketik `docker compose ps` lagi.

### 3.4 Siapkan struktur tabel database (Migrasi)
```powershell
docker compose exec api alembic upgrade head
```

### 3.5 Cek apakah server API sudah siap
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready | ConvertTo-Json -Depth 5
```
> **Tanda berhasil:** Muncul teks JSON dengan `"status": "ready"`.

### 3.6 (Opsional) Buat akun login & isi data awal
Jika database masih kosong dan file data sudah tersedia di folder `data/inbox/`:
```powershell
.\scripts\reset-demo-db.ps1 -Mode Full
```
Atau jika hanya ingin membuat 1 akun admin untuk login:
```powershell
docker compose exec api python -m app.cli bootstrap-admin --email admin@karawang.local --name "Admin Karawang" --password "KarawangAdmin#2026"
```

### 3.7 Pasang paket tampilan web (Frontend)
Masuk ke folder `apps\web` dan pasang paketnya:
```powershell
Set-Location U:\Project\flood-intelligence\apps\web
pnpm install
```
Tunggu hingga selesai (1–2 menit pada pertama kali).

---

## Langkah 4 — Menjalankan Aplikasi Sehari-hari (Cepat)

Setiap kali Anda baru menyalakan laptop dan ingin memakai aplikasi, cukup lakukan **3 langkah singkat** ini:

1. **Buka Docker Desktop** dan tunggu sampai statusnya hijau (**Engine running**).
2. **Di Terminal 1 Antigravity** (untuk menyalakan Backend):
   ```powershell
   Set-Location U:\Project\flood-intelligence
   docker compose up -d
   docker compose ps
   ```
   Pastikan ketiganya (`db`, `api`, `tiler`) sudah **healthy**.
3. **Buka Terminal 2 di Antigravity** — klik ikon tanda tambah **`+`** di pojok kanan atas panel terminal Antigravity, lalu jalankan tampilan web:
   ```powershell
   Set-Location U:\Project\flood-intelligence\apps\web
   pnpm dev
   ```
   > **Tanda berhasil:** Muncul tulisan:
   > ```text
   > ▲ Next.js ...
   > - Local: http://localhost:3000
   > ✓ Ready in ...
   > ```
   > **Penting:** Biarkan Terminal 2 ini tetap terbuka selama Anda menggunakan aplikasi.

---

## Langkah 5 — Membuka Aplikasi & Login di Browser

1. Buka browser (**Google Chrome** atau **Microsoft Edge**).
2. Ketik alamat ini di kolom alamat browser, lalu tekan **Enter**:
   - Halaman Utama: `http://localhost:3000`
   - Langsung ke Peta Interaktif: `http://localhost:3000/map`
3. Untuk bisa **memverifikasi, mengedit, menggeser titik, atau menambah fasilitas** di peta:
   - Klik tombol **Masuk** di pojok kanan atas layar.
   - Masukkan salah satu akun lokal berikut:
     | Peran | Email | Kata Sandi | Kegunaan |
     |---|---|---|---|
     | **Analyst** | `analyst@karawang.local` | `KarawangAnalyst#2026` | Verifikasi & edit fasilitas, review titik rawan, input kejadian banjir |
     | **Admin** | `admin@karawang.local` | `KarawangAdmin#2026` | Semua hak Analyst + administrasi |
     | **Viewer** | `viewer@karawang.local` | `KarawangViewer#2026` | Hanya melihat peta & data (tidak bisa edit) |
4. Kembali ke halaman **Peta (`/map`)**, nyalakan layer **Fasilitas Penting**, lalu klik salah satu titik merah/biru/hijau di peta. Di panel kanan (**Inspector**) akan muncul tombol **Verifikasi**, **Edit**, dan ikon **Nonaktifkan**. Untuk menambah titik baru, klik tombol **Tambah Fasilitas** di toolbar atas peta.

---

## Langkah 6 — Cara Mematikan Aplikasi Setelah Selesai

Agar laptop tidak berat saat aplikasi sedang tidak dipakai:

1. **Matikan Tampilan Web (Frontend):**
   - Klik di dalam **Terminal 2** (yang sedang menjalankan `pnpm dev`).
   - Tekan tombol **`Ctrl + C`** di keyboard (jika ditanya `Terminate batch job (Y/N)?`, ketik `Y` lalu **Enter**).
2. **Matikan Mesin Belakang (Docker):**
   - Di **Terminal 1**, ketik:
     ```powershell
     Set-Location U:\Project\flood-intelligence
     docker compose down
     ```
   - *(Tenang: perintah ini **tidak menghapus data** Anda. Semua data verifikasi & edit tetap tersimpan aman.)*
3. Anda kini boleh menutup Antigravity dan Docker Desktop.

---

## Kamus Masalah Umum & Solusinya

| Masalah yang Muncul | Penyebab | Cara Mengatasi |
|---|---|---|
| `error during connect` / `dockerDesktopLinuxEngine` tidak ditemukan | Docker Desktop belum menyala | Buka **Docker Desktop**, tunggu sampai tulisan **Engine running** hijau, lalu ulangi perintah `docker compose up -d`. |
| Browser menampilkan **"This site can't be reached"** di `localhost:3000` | `pnpm dev` belum dijalankan atau sudah berhenti | Buka Terminal 2, jalankan `Set-Location U:\Project\flood-intelligence\apps\web` lalu `pnpm dev`. |
| Peta terbuka tapi data kosong / muncul error koneksi API | Container `api` atau `db` belum menyala/sehat | Jalankan `docker compose ps`. Jika belum menyala, jalankan `docker compose up -d`. |
| Tombol **Verifikasi / Edit / Tambah Fasilitas** tidak muncul di peta | Belum login, atau login memakai akun `Viewer` | Klik **Masuk** di pojok kanan atas dan login dengan akun `analyst@karawang.local` atau `admin@karawang.local`. |
| `Port 3000 is already in use` | Ada terminal lama yang masih menjalankan `pnpm dev` | Tutup terminal lama (tekan `Ctrl + C`), atau jalankan di port lain: `pnpm dev -- -p 3001` lalu buka `http://localhost:3001`. |
| Ingin melihat log error backend | — | Jalankan `docker compose logs --tail 100 api` di Terminal 1. |
| Ingin mengulang data uji coba demo tanpa hapus dataset | — | Jalankan `.\scripts\reset-demo-db.ps1 -Mode Soft` dari folder root proyek. |

---

## Perintah Tambahan (Khusus Developer / Pengujian)

Jika Anda sedang mengembangkan kode dan ingin memastikan tidak ada error sebelum commit:

```powershell
# Jalankan seluruh pemeriksaan otomatis (lint, typecheck, test, build)
Set-Location U:\Project\flood-intelligence
.\scripts\check.ps1

# Sertakan tes integrasi database (pastikan container db sedang menyala)
.\scripts\check.ps1 -WithIntegration
```

Pengujian per bagian:
```powershell
# Backend (Python / FastAPI)
Set-Location U:\Project\flood-intelligence\services\api
uv run ruff check app tests
uv run mypy app
uv run pytest tests/unit tests/api -v

# Frontend (Next.js / TypeScript)
Set-Location U:\Project\flood-intelligence\apps\web
pnpm lint
pnpm exec tsc --noEmit
pnpm test -- --run
pnpm build
```
