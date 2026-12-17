# Product Knowledge — Flood Intelligence Platform untuk Pemerintah Daerah (Pemda)

> **Platform Geospasial Pendukung Keputusan Kerawanan Genangan, Paparan Aset, & Konteks Hidrologi Wilayah**
> **Versi Dokumen:** 1.0 (Penawaran Pemda — Arsitektur *Config-Driven Multi-Wilayah*)
> **Studi Kasus Pilot Berjalan:** Pemerintah Kabupaten Karawang & DAS Citarum *(Status: Prototype / Data Publik Non-Resmi — lihat Catatan Lisensi & Batasan)*

---

## 1. Ringkasan Eksekutif

Pemerintah Daerah (khususnya **BPBD, Bappeda, Dinas PUPR, dan Dinas Kominfo / Walidata**) sering menghadapi tiga kendala utama dalam pengelolaan risiko banjir:

1. **Data tersebar dan sulit diverifikasi lintas instansi:** Batas desa, laporan kejadian lapangan, arsip curah hujan, peta topografi, dan data penduduk berada di sistem terpisah tanpa rujukan spasial yang konsisten.
2. **Peringatan palsu (*false positive*) pada peta deteksi otomatis:** Di daerah agraris atau pesisir, genangan rutin sawah irigasi dan tambak sering terbaca sebagai "banjir" sehingga menenggelamkan titik rawan permukiman yang sebenarnya prioritas.
3. **Klaim sistem yang melebihi ketersediaan data (*overpromising*):** Banyak dashboard menampilkan angka perkiraan kedalaman air, *lead time*, atau "skor risiko" tertutup tanpa model hidraulika terkalibrasi maupun catatan ketidakpastian.

**Flood Intelligence Platform** hadir sebagai **sistem pendukung keputusan (*decision support system*) berbasis bukti geospasial** yang **dirancang khusus untuk kebutuhan tata kelola Pemda**:

- **Wilayah Dapat Di-Custom (*Config-Driven Multi-Wilayah*):** Satu mesin platform yang sama dapat dikonfigurasi untuk **Kabupaten, Kota, Provinsi, maupun Kawasan DAS/Lokal tertentu** (sistem koordinat UTM daerah, zona waktu WIB/WITA/WIT, hierarki kelurahan/desa, serta profil ancaman banjir spesifik daerah).
- **Berbasis Bukti Transparan (E1 + E2 + E3):** Setiap poligon titik rawan menggabungkan bukti observasi satelit (**E1**), laporan kejadian lapangan berpresisi lokasi (**E2**), dan indikator topografi/sungai (**E3**) disertai kalimat alasan yang dapat diaudit.
- **Anti-Bias Sawah & Hitung Ganda:** Memisahkan lahan sawah/tambak secara default dari permukiman, serta menghitung paparan bangunan, penduduk, dan fasilitas kritis bebas hitung ganda (`ST_Union` pada CRS metrik resmi daerah).
- **Kejujuran Data (*Truthful UI*):** Bila suatu data instansi (mis. pos muka air sungai atau arsip kejadian) belum tersedia, platform menampilkannya secara jujur (*"Data belum tersedia"*) beserta kebutuhan datanya — tidak pernah mengarang angka fiktif.

---

## 2. Arsitektur Adaptasi Wilayah: *Custom* untuk Karakteristik Setiap Pemda

Mengikuti [Panduan Adaptasi Wilayah](../REGIONAL_ADAPTATION.md), **kode inti platform dipakai ulang sepenuhnya**, sementara **konfigurasi wilayah, data, parameter deteksi, dan kelembagaan** disesuaikan per Pemda mitra:

```text
[Sumber Data Daerah & Publik]
  ├─ Batas Admin Resmi (BIG / Bappeda) ────────┐
  ├─ Batas DAS & Sub-DAS (KLHK / BBWS) ─────────┤
  ├─ DEM / DEMNAS / LiDAR & Sungai ─────────────┼──▶ [QA & Katalog PostGIS] ──▶ [Analisis Bukti E1/E2/E3]
  ├─ Curah Hujan (BMKG / CHIRPS / IMERG) ───────┤         (Audit Trail)          + Paparan Bebas Hitung Ganda
  ├─ Arsip Radar Sentinel-1 (Multi-Tahun) ──────┤                                       │
  └─ Laporan BPBD + Bangunan + Populasi ────────┘                                       ▼
                                                                             [Web Portal Internal Pemda]
                                                                       Peta 2D/3D · Review · Peringkat Desa
```

### Contoh Penyesuaian Lintas Tipe Daerah di Indonesia

| Aspek Konfigurasi | Kabupaten Agraris–Industri *(Contoh Pilot: Karawang)* | Kota Pesisir / Metropolitan *(Mis. Kota Medan / Semarang / Makassar)* | Wilayah Aliran Sungai Lereng / Hulu |
|---|---|---|---|
| **Tipologi Banjir Utama** | Luapan sungai utama (Citarum–Cibeet), pengaruh operasi waduk, genangan permukiman & rob pesisir | Genangan drainase perkotaan, pasang surut/rob, luapan sungai kota | Banjir bandang cepat, cekungan lembah sungai |
| **Hierarki Wilayah** | Kabupaten → Kecamatan → **Desa/Kelurahan** | Kota → Kecamatan → **Kelurahan** | Kabupaten/Kota → Kecamatan → Desa |
| **CRS Metrik Otomatis** | UTM Zone 48S (`EPSG:32748`) | UTM Zone 47N (`EPSG:32647`) / Zona UTM setempat | Sesuai zona UTM wilayah klien |
| **Zona Waktu Tampilan** | WIB (`Asia/Jakarta`) | WIB / WITA / WIT sesuai wilayah | WIB / WITA / WIT sesuai wilayah |
| **Penanganan Bias Satelit (*Confounder*)** | Pemisahan default **sawah irigasi** & **tambak** pesisir | Penanda **kawasan padat bangunan** (*double-bounce* radar) & area pelabuhan/mangrove | Penanda **kemiringan lereng curam** (*radar shadow*) |
| **Mitra Instansi Terkait** | BPBD, Bappeda, Dinas PUPR, BBWS, Pengelola Waduk, BMKG | BPBD Kota, Dinas PU/SDA, Bappeda, BMKG, Pelindo/Maritim | BPBD, BPDAS/KLHK, Dinas PUPR, BMKG |

---

## 3. Manfaat Nyata per Perangkat Daerah (OPD)

| Perangkat Daerah | Masalah Harian yang Terbantu | Fitur Platform yang Digunakan |
|---|---|---|
| **BPBD Daerah** | Memverifikasi laporan banjir warga & memetakan titik langganan banjir untuk prioritas logistik/evakuasi | **Daftar & Review Titik Rawan** ber-audit, **Input Kejadian Manual E2** dengan tingkat presisi lokasi, **Peta 3D** |
| **Bappeda** | Menentukan prioritas alokasi anggaran desa/kelurahan berbasis jumlah bangunan & penduduk terpapar | **Peringkat Desa Transparan** (tanpa indeks buram), **Ringkasan Eksekutif**, keterlacakan sumber data |
| **Dinas PUPR / SDA** | Menganalisis konteks topografi (elevasi, kemiringan, jarak ke sungai) dan beban hujan sub-DAS hulu vs hilir | **Indikator Fisik E3 (HAND/DEM)**, **Monitor Curah Hujan Sub-DAS (3/7/30 hari)**, **Peta Jaringan Sungai & DAS** |
| **Dinas Kominfo / Walidata Satu Data** | Memastikan tata kelola data spasial aman (hak akses internal, log audit, pemeriksaan CRS & kualitas data) | **Katalog Data & QA Otomatis** (checksum SHA-256, visibilitas `internal`), **Autentikasi RBAC & Log Audit** |

---

## 4. Tur Fitur Lengkap *(Studi Kasus Pilot: Kabupaten Karawang)*

> *Seluruh tangkapan layar di bawah diambil langsung dari sistem berjalan menggunakan data nyata publik pada pilot Kabupaten Karawang (bukan data dummy).*

### 4.1 Dashboard Ringkasan Eksekutif (`/overview`)

Menyajikan kondisi data wilayah dalam satu layar ringkas bagi pimpinan OPD: jumlah titik rawan terkonfirmasi vs terindikasi satelit, estimasi bangunan terpapar pada area permukiman/campuran (`280` bangunan pada pilot), puncak curah hujan 7 hari sub-DAS, **5 Desa Teratas**, antrean review analis, dan status kesiapan layanan database/storage secara waktu nyata. Fitur yang datanya belum diimpor (contoh: arsip kejadian banjir resmi BPBD) secara jujur berstatus **"Data belum tersedia"**.

![Dashboard Overview Kabupaten Karawang](assets/01-overview-dashboard.png)

---

### 4.2 Eksplorasi Peta 2D & Konteks Hidrologis DAS (`/map`)

Menampilkan cakupan administratif lengkap (**30 kecamatan, 309 desa** pada pilot Karawang) sekaligus **batas DAS & Sub-DAS hingga hulu** dalam 9 grup layer terstruktur (*Batas Administrasi*, *Sungai & Hidrologi*, *Elevasi & Topografi*, *Curah Hujan*, *Citra Satelit*, *Kejadian*, *Titik Rawan*, *Bangunan & Fasilitas*, *Paparan*). Dilengkapi pengaturan transparansi (*opacity*) per layer, pencarian cepat wilayah (`Ctrl + K`), serta **Legenda** dan **Metadata** langsung di atas peta.

![Peta 2D Kabupaten Karawang, DAS Citarum, Sungai, dan Titik Rawan](assets/02-map-2d-karawang-citarum.png)

---

### 4.3 Visualisasi Terrain 3D & Bangunan Terdampak (`/map` Mode 3D)

Memvisualisasikan permukaan topografi menggunakan DEM (30 m pada pilot; mendukung **DEMNAS BIG ±8 m** atau **LiDAR Pemda**) lengkap dengan **preset kamera kawasan strategis** (mis. pesisir utara, koridor sungai utama, sudut miring, atau tampak atas) dan faktor *terrain exaggeration*. Pada tingkat zoom detail (`Z ≥ 13`), tapak bangunan dimuat melalui **PostGIS Vector Tiles (MVT)** dalam bentuk **ekstrusi 3D berlabel tinggi default indikatif (`4,5 m`, bukan LiDAR)** — membedakan bangunan di dalam poligon titik rawan (oranye) dari bangunan sekitar (abu-abu), serta otomatis turun ke mode 2D bila perangkat pengguna memiliki akselerasi WebGL yang lemah.

![Visualisasi 3D Terrain dan Ekstrusi Bangunan pada Poligon Titik Rawan](assets/03-map-3d-hotspot-buildings.png)

---

### 4.4 Analisis Titik Rawan, *Flag* Kehati-hatian, & Review Ber-Audit (`/hotspots`)

Memisahkan poligon sawah irigasi (`1.546` poligon) dari area prioritas permukiman & campuran (`434` titik rawan pada pilot) agar pengambil keputusan tidak terdistraksi genangan pertanian rutin. Setiap poligon menampilkan:

- **Kalimat Alasan Klasifikasi & Riwayat Satelit (E1):** mis. *"Terdeteksi pada 30 dari 201 akuisisi (14,7%)"* — berlabel eksplisit **statistik deskriptif historis, bukan probabilitas banjir**.
- ***Flags* Kehati-hatian Otomatis:** sebagai contoh pada `KRW-HS-0013` (Desa Kalihurip), sistem menandai otomatis **"Kawasan padat (sensitivitas radar terbatas)"** dan **"HAND > 10 m & jauh sungai (cek atap datar/kolam)"** untuk mengingatkan petugas lapangan agar tidak langsung mengklaim genangan sebelum verifikasi.
- **Indikator Fisik (E3) & Paparan Estimasi:** HAND, elevasi, kemiringan lereng, jarak minimum ke sungai, jumlah bangunan, luas atap, perkiraan penduduk (proporsi grid 100 m), dan fasilitas penting.
- **Review & Pencatatan Kejadian Manual (E2):** Petugas berwenang (*analyst/operator*) dapat mengonfirmasi atau menolak titik rawan dengan alasan wajib yang tersimpan permanen (*append-only* di `inundation_hotspot_reviews` & `audit_logs`). Laporan dengan presisi tingkat kabupaten/kecamatan (seperti rekap DIBI) otomatis dijaga agar tidak sembarangan menaikkan status poligon lokal menjadi *Terkonfirmasi*.

![Halaman Titik Rawan Genangan: Daftar Filter, Alasan Klasifikasi, Flags, E3, dan Paparan](assets/04-hotspots-detail-audit.png)

---

### 4.5 Peringkat Desa / Kelurahan Transparan (`/hotspots?tab=ranking`)

Mengurutkan desa/kelurahan berdasarkan **angka mentah paparan yang dapat diaudit** (jumlah titik rawan, luas area ha, estimasi bangunan, estimasi penduduk, dan jumlah fasilitas) tanpa menggabungkannya ke "indeks skor buram". Perhitungan dilakukan menggunakan operasi spasial `ST_Union` pada sistem koordinat metrik sehingga bangunan di dua poligon beririsan tidak pernah dihitung ganda. Tombol **Terbang** langsung membawa peta 3D ke desa terpilih.

![Tabel Peringkat Desa Transparan Berbasis Indikator Paparan](assets/05-village-ranking-transparent.png)

---

### 4.6 Pemantauan Curah Hujan Sub-DAS Hulu vs Hilir (`/rainfall`)

Menampilkan seri waktu curah hujan harian beserta akumulasi kalender **3 hari, 7 hari, dan 30 hari** per **sub-DAS** dan per **kecamatan**, lengkap dengan ringkasan perbandingan antar-zona (Hulu, Zona Waduk, Hilir, dan DAS Lokal). Platform menyertakan catatan kehati-hatian hidrologis yang relevan bagi Pemda: pada DAS berwaduk (seperti Saguling–Cirata–Jatiluhur di Citarum), curah hujan lebat di hulu dimoderasi oleh operasi waduk sehingga tidak dapat dibaca secara naif sebagai indikator langsung banjir di hilir.

![Grafik Curah Hujan Sub-DAS Citarum & Perbandingan Hulu–Waduk–Hilir](assets/06-rainfall-citarum-analysis.png)

---

### 4.7 Katalog Data, Pemeriksaan Kualitas (QA), & Keterlacakan (`/data`)

Setiap dataset yang masuk ke platform melalui *pipeline* impor tercatat lengkap beserta penyedia, versi, sistem koordinat asli (`CRS`), resolusi, cakupan tanggal, lisensi, ringkasan **checksum SHA-256**, dan hasil pemeriksaan QA (validitas geometri, duplikasi, batas cakupan wilayah, serta konsistensi raster COG). Label **`Non-resmi (prototype)`**, **`Estimasi model`**, atau **`Laporan`** terus melekat pada setiap dataset untuk menjaga tata kelola *Satu Data*.

![Katalog Data & Pemeriksaan Kualitas QA di PostGIS](assets/07-data-catalog-qa.png)

---

## 5. Ruang Lingkup Kerja Sama & Tahapan Implementasi untuk Pemda

Platform dibangun dengan arsitektur **irisan vertikal siap tumbuh** (bukan prototipe sekali pakai), sehingga kode yang berjalan di tahap uji coba tetap digunakan penuh saat naik ke sistem operasional Pemda:

| Tahap Penawaran | Fokus Hasil untuk Pemda | Prasyarat dari Pemda |
|---|---|---|
| **Paket 1 — Pilot & Adaptasi Wilayah Daerah** | Konfigurasi platform untuk kabupaten/kota/DAS Pemda (CRS UTM lokal, batas kecamatan–desa, sub-DAS, arsip satelit Sentinel-1 3 tahun, curah hujan historis, paparan, & peta 2D/3D) + lokakarya verifikasi BPBD/Bappeda | Batas administrasi resmi desa/kelurahan, kesepakatan wilayah DAS, & penunjukan narahubung OPD (BPBD/Bappeda/Kominfo) |
| **Paket 2 — Operasional Daerah (MVP)** | Instalasi pada VPS/server Diskominfo ber-HTTPS, manajemen akun & hak akses per OPD, penjadwalan otomatis (*worker* ingest hujan harian & pembaruan deteksi pasca-kejadian), modul riwayat kejadian lengkap + bukti foto lapangan, indeks risiko desa terkalibrasi lokal | Server/VPS (atau cloud Pemda), data kejadian banjir resmi BPBD untuk validasi lapangan, penakar hujan/BMKG lokal (bila ada) |
| **Paket 3 — Integrasi Lanjutan (*Opsional / Bergantung Data*)** | Integrasi telemetri tinggi muka air sungai/waduk (BBWS/PJT), visualisasi hasil model hidraulika terkalibrasi (mis. HEC-RAS 2D — kedalaman & waktu tiba air), serta dukungan alur *early warning* sesuai SOP resmi | Data geometri/penampang sungai & tanggul, aturan operasi waduk, model hidraulika terkalibrasi, & penetapan SOP otorisasi peringatan BPBD |

---

## 6. Tata Kelola Lisensi, Keamanan, & Prasyarat Penawaran Resmi

1. **Peralihan dari Data Prototype ke Data Resmi & Lisensi Komersial:**
   - Studi kasus Karawang pada dokumen ini menggunakan sebagian data publik non-resmi (seperti HDX COD-AB, OpenStreetMap, Google Open Buildings v3, WorldPop 100 m) serta **MERIT Hydro HAND (90 m)** yang berlisensi **non-komersial**.
   - Untuk kontrak implementasi **resmi/komersial Pemda**, dataset berlisensi non-komersial **diganti** menggunakan batas resmi **BIG (Ina-Geoportal)**, **DEMNAS BIG (±8 m)** atau **DEM/LiDAR daerah** (untuk menghitung HAND internal tanpa MERIT Hydro), data fasilitas & kependudukan Pemda/BPS, serta arsip kejadian resmi BPBD.
2. **Keamanan & Kepemilikan Data Daerah:**
   - Autentikasi berbasis sesi terenkripsi (*cookie HttpOnly* + proteksi CSRF), kata sandi `Argon2id`, kontrol akses peran (`admin`, `analyst`, `operator`, `viewer`), dan tabel audit/review yang tidak dapat dimodifikasi atau dihapus secara historis (*append-only*).
   - Seluruh dataset daerah default terkunci `visibility=internal` (hanya diakses pengguna Pemda yang berwenang) dan dapat dipasang sepenuhnya di infrastruktur server Diskominfo / on-premise milik Pemda.
3. **Pembaruan Materi Penawaran untuk Daerah Lain:**
   - Setelah konfigurasi wilayah baru dimasukkan, seluruh tangkapan layar pada dokumen ini dapat diambil ulang secara otomatis dalam resolusi tinggi menggunakan skrip [capture-product-screenshots.mjs](file:///u:/Project/flood-intelligence/apps/web/scripts/capture-product-screenshots.mjs).
