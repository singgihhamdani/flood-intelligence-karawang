# Panduan Demo Prototype — Flood Intelligence Platform (Kabupaten Karawang)

Panduan ini disiapkan untuk **Tahap P5** guna menjalankan demo end-to-end berbasis **data nyata publik** (tanpa data sintetis/dummy) bagi **dua audiens**: tim **internal** (teknis/produk/GIS) dan **BPBD / BBWS / PJT II / Pemkab Karawang** (instansi non-teknis & operasional).

- Lembar cetak 1 halaman untuk dibagikan ke audiens: [LEMBAR_KETERBATASAN_PROTOTYPE.md](LEMBAR_KETERBATASAN_PROTOTYPE.md)
- Rencana & kriteria penerimaan acuan: [PROTOTYPE_PLAN.md](../../PROTOTYPE_PLAN.md) (§6 P5 & §7)
- Skrip reset database cepat sebelum/sesudah demo: [reset-demo-db.ps1](../../scripts/reset-demo-db.ps1)

---

## 1. Persiapan Pra-Demo (5 Menit)

### 1.1 Nyalakan layanan lokal
Pastikan **Docker Desktop (WSL2)** aktif, lalu jalankan dari root repositori (`u:\Project\flood-intelligence`):

```powershell
# 1. Jalankan 3 container backend (db PostGIS, api FastAPI, tiler TiTiler)
docker compose up -d

# 2. Pastikan seluruh container healthy
docker compose ps

# 3. (Opsional) Reset cepat review/kejadian uji coba sebelumnya (~5 detik)
.\scripts\reset-demo-db.ps1 -Mode Soft

# 4. Jalankan frontend Next.js di host (ADR-034)
pnpm --dir apps\web dev
```

Buka browser (disarankan Chrome/Edge dengan resolusi **1366×768** atau lebih, akselerasi perangkat keras aktif untuk 3D):
`http://127.0.0.1:3000`

### 1.2 Verifikasi cepat sebelum presentasi
- `http://127.0.0.1:8000/api/v1/health/ready` mengembalikan `status: "ready"` (PostGIS + storage OK).
- Banner tipis di bagian paling atas aplikasi menampilkan **`Prototype — data non-resmi`** beserta tombol **`Keterbatasan`**.
- Di halaman `/overview`, tertera **`12/13 dataset terimpor`** (mencakup data resmi Pemda/BIG/RTRW 2025/BPBD serta data publik satelit; dataset observasi pos TMA/hujan resmi masih berstatus belum tersedia).

### 1.3 Akun Demo Lokal (Khusus Development)
Dibuat otomatis via CLI `python -m app.cli bootstrap-admin / create-user` (hash Argon2id, sesi cookie HttpOnly + CSRF):

| Peran | Email | Kata Sandi Lokal | Hak Utama |
|---|---|---|---|
| **Analyst** *(utama untuk demo)* | `analyst@karawang.local` | `KarawangAnalyst#2026` | Baca semua, review titik rawan, input kejadian manual (E2), verifikasi & CRUD fasilitas penting di peta |
| **Admin** | `admin@karawang.local` | `KarawangAdmin#2026` | Seluruh hak analyst + administrasi |
| **Viewer** | `viewer@karawang.local` | `KarawangViewer#2026` | Hanya baca (tombol review & input kejadian nonaktif) |

> **Catatan keamanan:** Kredensial di atas hanya untuk lingkungan lokal prototype. Jangan pernah dipakai di server publik/produksi.

---

## 2. Alur Demo 9 Langkah (`PROTOTYPE_PLAN.md §7`)

Durasi ideal: **15–20 menit** (plus 10 menit tanya jawab).

| # | Halaman | Aksi di Layar | Poin Pesan — Audiens Internal | Poin Pesan — Audiens BPBD / Instansi |
|---|---|---|---|---|
| **1** | `/login` | Masuk sebagai `analyst@karawang.local`. | Auth nyata: Argon2id, HttpOnly cookie, CSRF double-submit, RBAC per permission. | Akses dibatasi internal; setiap aksi verifikasi tercatat atas nama petugasnya. |
| **2** | `/overview` | Tunjukkan banner `Prototype — data non-resmi`, klik **`Keterbatasan`** lalu tutup. Tunjukkan KPI, 5 desa teratas, status `12/13 dataset`, dan waktu pembaruan WIB. | Zero-hardcode: seluruh KPI langsung dari PostgreSQL/PostGIS; fitur kosong jujur tampil *"Data belum tersedia"*. | Ringkasan cepat kondisi data. Tunjukkan dari awal bahwa ini alat bantu, bukan peta resmi atau peringatan dini. |
| **3** | `/map` | Aktifkan mode **3D**, geser *exaggeration* (mis. `2.0×`), coba **Preset Kamera** (`Pesisir Utara`, `Koridor Citarum`, `Miring (3D)`). Nyalakan batas desa, DAS Citarum, sungai, titik rawan, dan fasilitas penting. Klik satu fasilitas di peta untuk mendemokan **Verifikasi / Edit / Geser Titik** di panel Inspector, atau klik **Tambah Fasilitas** di toolbar. | TiTiler kustom Terrarium DEM GLO-30 + hillshade dinamis, PostGIS MVT bangunan (`Z ≥ 13`), Z-order deterministik, CRUD & verifikasi fasilitas berbasis RBAC + audit log + auto-assign desa PostGIS. | Peta interaktif 3D menampilkan konteks wilayah hingga hulu DAS Citarum. Petugas dapat langsung memverifikasi atau mengoreksi titik fasilitas (RS/klinik/evakuasi) dari peta. |
| **4** | `/hotspots` | Tunjukkan filter default *Permukiman & Campuran* (434 titik; 1.546 sawah dipisahkan). Ubah ke **Permukiman saja (`>=25%`)** dan kelas bukti **`≥ Terindikasi Satelit (E1/E2)`**. | Pemisahan `cropland` mencegah banjir false positive; klasifikasi deterministik E1/E2/E3 di backend. | Sawah irigasi Karawang yang rutin tergenang dipisahkan agar tim fokus ke permukiman dan fasilitas warga. |
| **5** | `/hotspots` *(detail)* | Klik satu titik (mis. **`KRW-HS-0013`** — Kalihurip, Cikampek). Tunjukkan frekuensi (*"terdeteksi pada X dari Y akuisisi"*), tanggal pertama/terakhir, indikator fisik (HAND/DEM/lereng/sungai), paparan estimasi (47 bangunan), alasan klasifikasi, dan **flag kehati-hatian**. | Exposure bebas hitung ganda (`ST_Union` + `ST_Subdivide` di `EPSG:32748`); lineage `methodology_code` & `analysis_run_id`. | Contoh kejujuran sistem: **`KRW-HS-0013`** otomatis diberi *flag* `HAND > 10 m` & kawasan padat — mengingatkan analis mengecek kemungkinan atap pabrik/kolam, bukan langsung mengklaim banjir! |
| **6** | `/hotspots` *(review)* | Pilih status (mis. *Sedang direview* atau *Tolak*), isi alasan (min. 5 karakter), klik **Simpan Keputusan Review**. Tunjukkan riwayat review bertambah. *(Opsional)* Klik **Lihat di Peta 3D** untuk melihat ekstrusi bangunan oranye/abu-abu di poligon. | Tabel `inundation_hotspot_reviews` & `audit_logs` bersifat *append-only* (trigger DB + `REVOKE UPDATE/DELETE`); state machine transisi terjaga. | Keputusan akhir selalu di tangan petugas/analis, bukan otomatis dari satelit. Semua alasan tersimpan sebagai jejak audit. |
| **7** | `/hotspots` *(tab Peringkat Desa)* | Buka tab **Peringkat Desa (Transparan)** (atau klik *Lihat seluruh peringkat desa* dari Overview). Ubah pengurutan (bangunan/penduduk/fasilitas). Klik **Terbang** pada satu desa (mis. Kalihurip / Mulyasejati). | Tanpa skor komposit "kotak hitam"; deep-link `?bbox=...&mode=3d&layers=...` langsung menyalakan layer relevan. | Peringkat terbuka berdasarkan angka mentah estimasi paparan sehingga mudah diaudit saat rapat prioritas. |
| **8** | `/rainfall` | Bandingkan **Sub-DAS** (hulu vs zona waduk vs hilir vs lokal) lalu ganti ke **Kecamatan**. Pilih rentang waktu (`90 Hari`, `1 Tahun`, atau tanggal khusus) dan toggle garis akumulasi 3/7/30 hari. | 126.000 baris CHIRPS V3, rolling `RANGE BETWEEN` kalender persis dengan lookback 30 hari, hari UTC dicatat eksplisit. | Tunjukkan peringatan **kaskade waduk Saguling–Cirata–Jatiluhur**: hujan hulu Bandung tidak langsung menjadi genangan Karawang tanpa mempertimbangkan operasi waduk. |
| **9** | `/data` | Tunjukkan ringkasan QA, klik salah satu dataset (mis. HDX atau Open Buildings) untuk melihat sumber, periode, resolusi, lisensi, checksum SHA-256, visibilitas `internal`, dan label *Non-resmi (prototype)*. *(Opsional)* Buka `/forecasting` atau `/early-warning` untuk memperlihatkan state *Coming later* yang jujur. | Katalog otomatis dari CLI + manifest JSON (ADR-033); ADR-035 mengunci dataset non-resmi ke `internal`. | Setiap angka dapat ditelusuri sumber dan keterbatasannya. Modul lanjutan seperti prakiraan/peringatan dini sengaja belum diaktifkan karena data resminya belum masuk. |

---

## 3. Penyesuaian Pesan per Audiens

### Audiens A — Internal (Teknis / Produk / GIS)
- Tekankan bahwa prototype ini adalah **irisan vertikal** (kode, skema PostGIS 29 tabel, Alembic, auth, TiTiler, storage abstraction **tidak dibuang** saat lanjut ke MVP).
- Soroti efisiensi arsitektur lokal: hanya **3 container Docker** (`db`, `api`, `tiler`) + Next.js di host (~RAM 8 GB); pemrosesan berat S1/CHIRPS/DEM dijalankan via notebook Colab + GEE dengan kontrak manifest SHA-256.
- Tunjukkan quality gate (`.\scripts\check.ps1`) dan smoke test Playwright (`pnpm --dir apps\web test:e2e`).
- Diskusikan prioritas berikutnya: **Phase 3B** (Celery/Redis/S3) atau validasi data BPBD (Phase 4 penuh) sebelum membuka gerbang Phase 5 Advanced.

### Audiens B — BPBD / BBWS / PJT II / Pemkab Karawang
- Bagikan [LEMBAR_KETERBATASAN_PROTOTYPE.md](LEMBAR_KETERBATASAN_PROTOTYPE.md) (1 halaman cetak) **di awal sesi**.
- Hindari istilah backend (*PostGIS, MVT, TiTiler, SHA-256*); fokus pada manfaat kerja harian:
  1. Memisahkan sawah dari permukiman.
  2. Merekam verifikasi lapangan petugas (termasuk fitur **input kejadian manual** di tab *Kejadian Banjir E2*).
  3. Membandingkan desa secara transparan untuk survei awal.
- Tutup sesi dengan **daftar kebutuhan kolaborasi data resmi** (bagian 5 di lembar keterbatasan): batas desa BIG, arsip titik kejadian BPBD, pos hujan BMKG, dan tinggi muka air/pelepasan waduk BBWS/PJT II.

---

## 4. Antisipasi Pertanyaan (FAQ Singkat)

- **T: Apakah aplikasi ini sudah bisa dipakai untuk peringatan dini banjir besok?**
  **J:** Belum. Prototype hanya membaca arsip historis dan tidak terhubung ke sensor waktu nyata atau prakiraan cuaca. Modul *Forecasting* dan *Early Warning* sengaja dikunci (*Coming later*) hingga data resmi dan SOP tersedia.
- **T: Kenapa sebagian besar titik di Karawang berstatus *Terindikasi Satelit*, belum *Terkonfirmasi*?**
  **J:** Data BPBD yang sudah diimpor (`D-10`, 301 kejadian) membedakan 33 titik survei GPS presisi (`exact`, menghasilkan 10 lokasi *Terkonfirmasi* E1+E2) dari 268 rekap tingkat desa/kecamatan. Sistem sengaja tidak otomatis mengonfirmasi seluruh poligon satelit hanya dari rekap desa tanpa verifikasi analis atau titik koordinat presisi.
- **T: Bagaimana kalau laporan banjir hanya berupa rekap per kecamatan (mis. BNPB DIBI)?**
  **J:** Sistem tetap dapat menyimpannya sebagai konteks wilayah, tetapi **tidak** otomatis mengonfirmasi seluruh poligon titik rawan di kecamatan tersebut.
- **T: Kenapa di laptop tertentu mode 3D otomatis turun ke 2D?**
  **J:** Aplikasi mendeteksi keterbatasan akselerasi WebGL (mis. *software renderer* atau *context lost*) dan otomatis beralih ke 2D agar peta tetap stabil. Pengguna tetap bisa menekan tombol **`Tetap coba 3D`** bila ingin memaksa tampilan 3D.

---

## 5. Reset Database Setelah Demo

- **Reset cepat (~5 detik — disarankan):** Menghapus review, kejadian uji coba, audit log, dan sesi login; mengembalikan status hotspot ke `unreviewed` sambil mempertahankan 10 dataset terimpor (107k bangunan, 190k sel WorldPop, 126k baris CHIRPS):
  ```powershell
  .\scripts\reset-demo-db.ps1 -Mode Soft
  ```
- **Reset penuh (~6–10 menit — dari `data/inbox/`):** Mengosongkan seluruh tabel data, memastikan migrasi & 3 akun demo, lalu mengimpor ulang seluruh 10 manifest dari `data/inbox/` dan menghitung ulang paparan PostGIS:
  ```powershell
  .\scripts\reset-demo-db.ps1 -Mode Full
  ```
- **Simulasi tanpa mengubah data (*dry-run*):**
  ```powershell
  .\scripts\reset-demo-db.ps1 -Mode Soft -DryRun
  ```

---

## 6. Pemecahan Masalah Cepat

| Gejala | Penyebab Umum | Solusi |
|---|---|---|
| Banner `Offline` / gagal memuat `/api/v1/overview` | Docker Desktop belum berjalan | Buka Docker Desktop, jalankan `docker compose up -d`, tunggu `healthy`. |
| Peta tampil 2D dengan banner kuning WebGL | Akselerasi GPU browser mati / renderer perangkat lunak | Aktifkan *Hardware Acceleration* di Chrome/Edge atau klik `Tetap coba 3D`. |
| Port `3000` sudah terpakai | Sesi `pnpm dev` lama masih aktif | Hentikan terminal lama atau jalankan `pnpm --dir apps\web dev -- --port 3001`. |
| Tile DEM/3D tidak muncul | Container `tiler` belum siap atau `N2` belum diimpor | Cek `docker compose logs --tail=50 tiler` dan `http://127.0.0.1:8081/health/ready`. |
