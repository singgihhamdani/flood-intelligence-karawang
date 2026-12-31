# Product Knowledge — Flood Intelligence Platform untuk Pemerintah Daerah (Pemda)

> **Platform Geospasial Pendukung Keputusan Kerawanan Genangan, Paparan Aset, & Konteks Hidrologi Wilayah**  
> **Versi Dokumen:** 2.4 (Diperbarui 31 Desember 2026: Infiltrasi Spasial SCS Curve Number Tanah USDA, Komparasi Alih Fungsi Lahan RTRW 2025, Validasi Spasial CSI, & DEMNAS Resmi BIG 8 m)  
> **Studi Kasus Pilot Berjalan:** Pemerintah Kabupaten Karawang & DAS Citarum *(16/16 dataset aktif: DEMNAS Resmi BIG 8 m, Tanah USDA SCS-CN, batas 309 desa, 5.674 segmen sungai utuh, Sempadan Sungai RTRW 2025 K09B, 301 kejadian BPBD, arsip Sentinel-1 9 tahun, CHIRPS 10 tahun, dan 2 skenario pembanding SFINCS 2D)*

---

## 1. Ringkasan Eksekutif

Pemerintah Daerah (khususnya **BPBD, Bappeda, Dinas PUPR, Dinas Pertanian, Dinkes/Disdik, dan Diskominfo / Walidata Satu Data**) sering menghadapi tiga kendala utama dalam pengelolaan risiko banjir:

1. **Data tersebar dan sulit diverifikasi lintas instansi:** Batas desa, laporan kejadian lapangan, arsip curah hujan, peta topografi, jaringan irigasi/drainase, dan data fasilitas berada di sistem terpisah tanpa rujukan spasial yang konsisten.
2. **Peringatan palsu (*false positive*) pada peta deteksi otomatis:** Di daerah agraris atau pesisir seperti Karawang, genangan rutin sawah irigasi dan tambak sering terbaca sebagai "banjir" sehingga menenggelamkan titik rawan permukiman yang sebenarnya prioritas.
3. **Klaim sistem yang melebihi ketersediaan data (*overpromising*):** Banyak dashboard menampilkan angka perkiraan kedalaman air, *lead time*, atau "skor risiko" tertutup tanpa model hidrodinamika terkalibrasi maupun catatan ketidakpastian.

**Flood Intelligence Platform** hadir sebagai **sistem pendukung keputusan (*decision support system*) berbasis bukti geospasial** yang **dirancang khusus untuk tata kelola Pemda**:

- **Wilayah Dapat Di-Custom (*Config-Driven Multi-Wilayah*):** Satu mesin platform yang sama dapat dikonfigurasi untuk **Kabupaten, Kota, Provinsi, maupun Kawasan DAS/Lokal tertentu** (CRS UTM lokal, datum vertikal `EGM2008`, zona waktu WIB/WITA/WIT, hierarki kelurahan/desa, serta profil ancaman banjir daerah).
- **Berbasis Bukti Transparan (E1 + E2 + E3):** Setiap poligon titik rawan menggabungkan bukti observasi satelit (**E1**, arsip 9 tahun Sentinel-1 `2017-2025`), laporan kejadian lapangan berpresisi lokasi (**E2**, arsip resmi BPBD), dan indikator topografi/sempadan (**E3**, menggunakan **DEMNAS Resmi BIG 8 m `Float32` + HAND Internal** serta zona resmi **Sempadan Sungai RTRW 2025 `K09B`**) disertai kalimat alasan yang dapat diaudit.
- **Anti-Bias Sawah & Hitung Ganda:** Memisahkan sawah irigasi (`KP2B/LP2B` RTRW 2025) dan tambak secara default dari permukiman, serta menghitung paparan bangunan, penduduk, dan fasilitas kritis bebas hitung ganda (`ST_Union` pada CRS metrik resmi daerah).
- **Operasional Verifikasi & Audit End-to-End:** Mendukung **CRUD & verifikasi fasilitas penting** (satuan & massal), **pencatatan & verifikasi kejadian banjir (E2)** dengan pembaruan bukti hotspot otomatis, **Replay Historis banjir & hujan di peta (FR-17 Tingkat B)**, ekspor **CSV & GeoJSON**, serta **preservasi `manual_override` (ADR-038)** agar kerja verifikasi lapangan petugas tidak pernah tertimpa saat impor ulang data resmi.
- **Kejujuran Data (*Truthful UI*):** Bila suatu data instansi (mis. pos muka air sungai/waduk atau model hidrodinamika 2D) belum tersedia, platform menampilkannya secara jujur (*"Data belum tersedia"*) beserta kebutuhan datanya — tidak pernah mengarang angka fiktif.

---

## 2. Arsitektur Adaptasi Wilayah: *Custom* untuk Karakteristik Setiap Pemda

Mengikuti [Panduan Adaptasi Wilayah](../REGIONAL_ADAPTATION.md), **kode inti platform dipakai ulang sepenuhnya**, sementara **konfigurasi wilayah, data, parameter deteksi, dan kelembagaan** disesuaikan per Pemda mitra:

```text
[Sumber Data Resmi Daerah & Publik]
  ├─ Batas Admin Resmi (Pemda / BIG) ──────────┐
  ├─ Sungai, Irigasi & Drainase (BIG / PUPR) ──┤
  ├─ DEM Bare-Earth (FABDEM / DEMNAS BIG) ─────┼──▶ [QA & Katalog PostGIS] ──▶ [Analisis Bukti E1/E2/E3]
  ├─ Curah Hujan (CHIRPS 2017+ / BMKG) ────────┤        (SHA-256 + Audit)        + Paparan ST_Union
  ├─ Arsip Radar Sentinel-1 (Multi-Tahun) ─────┤                                        │
  └─ Kejadian BPBD + RTRW + Fasilitas/Aset ────┘                                        ▼
                                                                             [Web Portal Internal Pemda]
                                                                       Peta 2D/3D · Replay Historis · CRUD & Verifikasi
                                                                       Peringkat Desa · Ekspor CSV/GeoJSON · Audit Admin
```

### Contoh Penyesuaian Lintas Tipe Daerah di Indonesia

| Aspek Konfigurasi | Kabupaten Agraris–Industri *(Pilot: Karawang)* | Kota Pesisir / Metropolitan *(Mis. Semarang / Makassar / Medan)* | Wilayah Aliran Sungai Lereng / Hulu |
|---|---|---|---|
| **Tipologi Banjir Utama** | Luapan sungai utama (Citarum–Cibeet + *backwater* Karangligar), operasi waduk/bendung, genangan permukiman & rob pesisir (*compound flooding*) | Genangan drainase perkotaan, pasang surut/rob, luapan sungai kota | Banjir bandang cepat, cekungan lembah sungai |
| **Hierarki Wilayah** | Kabupaten → 30 Kecamatan → **309 Desa/Kelurahan** | Kota → Kecamatan → **Kelurahan** | Kabupaten/Kota → Kecamatan → Desa |
| **CRS Metrik & Datum** | UTM Zone 48S (`EPSG:32748`) · Datum `EGM2008` | Zona UTM setempat · `EGM2008` | Zona UTM setempat · `EGM2008` |
| **Zona Waktu Tampilan** | WIB (`Asia/Jakarta`) | WIB / WITA / WIT sesuai wilayah | WIB / WITA / WIT sesuai wilayah |
| **Penanganan Bias Satelit (*Confounder*)** | Pemisahan default **sawah irigasi KP2B/LP2B** & **tambak** pesisir (RTRW 2025) | Penanda **kawasan padat bangunan** (*double-bounce* radar) & area pelabuhan/mangrove | Penanda **kemiringan lereng curam** (*radar shadow*) |
| **Mitra Instansi Terkait** | BPBD, Bappeda, Dinas PUPR, Dinkes/Disdik, BBWS Citarum, PJT II (Jatiluhur–Curug–Walahar), BMKG | BPBD Kota, Dinas PU/SDA, Bappeda, BMKG, Pelindo/Maritim | BPBD, BPDAS/KLHK, Dinas PUPR, BMKG |

---

## 3. Manfaat Nyata per Perangkat Daerah (OPD)

| Perangkat Daerah | Masalah Harian yang Terbantu | Fitur Platform yang Digunakan |
|---|---|---|
| **BPBD Daerah** | Memverifikasi laporan banjir, memutar ulang kronologi banjir antar-musim, dan memetakan titik evakuasi & faskes terpapar | **Replay Historis (`/map`, FR-17 Tingkat B)**, **CRUD & Verifikasi Kejadian Banjir (`/flood-history`)**, **Daftar & Review Titik Rawan**, **Peta 3D** |
| **Bappeda** | Menentukan prioritas alokasi anggaran desa/kelurahan berbasis angka paparan mentah yang dapat dipertanggungjawabkan | **Peringkat Desa Transparan** (tanpa indeks buram), **Ringkasan Eksekutif**, **Ekspor CSV/GeoJSON**, keterlacakan sumber data |
| **Dinas PUPR / SDA** | Menganalisis konteks topografi *bare-earth* (elevasi, lereng, cekungan lokal, jarak ke sungai/irigasi) dan beban hujan sub-DAS 2017–2026 | **DEM Bare-Earth & Indikator E3**, **Monitor Curah Hujan Sub-DAS (`2017–2026`, 3/7/30 hari)**, **Peta Jaringan Sungai, Irigasi & Drainase (`5.674` segmen)** |
| **Dinkes / Disdik / OPD Teknis** | Memverifikasi lokasi RS, Puskesmas, Klinik, Sekolah, dan kantor layanan publik secara bertahap | **Antrean Verifikasi Fasilitas (`/facilities`)** satuan & massal, **Edit/Geser Pin langsung di `/map`**, pelindungan `manual_override` |
| **Dinas Kominfo / Walidata Satu Data** | Memastikan tata kelola data spasial aman (hak akses internal, log audit, manajemen akun OPD, pemeriksaan CRS & kualitas data) | **Katalog Data & QA Otomatis** (SHA-256, `visibility=internal`), **Manajemen Pengguna RBAC & Penampil Log Audit (`/admin`)** |

---

## 4. Tur Fitur Lengkap & Status Data Aktual *(Pilot Kabupaten Karawang, 31 Desember 2026)*

Pilot Kabupaten Karawang saat ini mengintegrasikan **14/14 dataset aktif**, memadukan **data resmi Pemda, BIG, dan BPBD** (10/10 lembar **DEMNAS Resmi BIG v1.0 8 m `Float32` + HAND Internal**, batas 309 desa, `5.674` segmen sungai/irigasi/drainase utuh tanpa pemotongan, **Sempadan Sungai RTRW 2025 `K09B` sebanyak `1.296` poligon / `7.202 ha`**, `301` kejadian banjir terverifikasi BPBD, konteks lahan sawah KP2B & tambak RTRW 2025, `65` fasilitas Pemda/BPBD) dengan **data satelit, cuaca live, dan pemodelan 2D** (Sentinel-1 Dual-Pol `VV+VH` 10 m arsip penuh `2017-2025` sebanyak `1.123` scene terkalibrasi lokal, CHIRPS V3 `2017-2026` sebanyak `434.520` baris harian, prakiraan cuaca live 7 hari BMKG + Open-Meteo, simulasi 2D/3D Deltares SFINCS v2.5.0 pada `235.861` sel aktif, Open Buildings v3, WorldPop 100 m, dan `1.903` fasilitas OSM dalam antrean verifikasi).

### 4.1 Dashboard Ringkasan Eksekutif (`/overview`)

Menyajikan kondisi data wilayah dalam satu layar ringkas bagi pimpinan OPD: jumlah titik rawan terkonfirmasi E1+E2 (`11` lokasi terkonfirmasi BPBD dari `530` kandidat aktif non-sawah di dalam wilayah; `2.000` poligon sawah koridor dipisahkan; `0` poligon tambak berkat eksklusi keras RTRW 2025), catatan `301` kejadian historis terverifikasi BPBD, puncak curah hujan 7 hari sub-DAS, **5 Desa Teratas** lengkap dengan jumlah kejadian E2 BPBD, antrean review analis, dan status kesiapan layanan database/storage secara waktu nyata.

![Dashboard Overview Kabupaten Karawang](assets/01-overview-dashboard.png)

---

### 4.2 Eksplorasi Peta 2D, Highlight Seleksi, & Replay Historis (`/map`)

Menampilkan batas resmi Kabupaten, 30 Kecamatan, dan 309 Desa bersamaan dengan **batas DAS Citarum & Sub-DAS hingga hulu**, **`5.674` segmen sungai/irigasi/drainase resmi**, titik rawan, `1.968` fasilitas penting, dan `301` kejadian banjir dalam 9 grup layer terstruktur. Dilengkapi:

- **Highlight Seleksi Visual & Deep-Link Otomatis:** Mengklik desa (`Z ≥ 10`), fasilitas, kejadian banjir, atau titik rawan menyorot geometri terpilih secara jelas di peta dan membuka kartu Inspector. Menekan *"Lihat di Peta"* dari `/hotspots`, `/facilities`, atau `/flood-history` otomatis membuka `/map`, menyalakan layer terkait, mengarahkan kamera, dan menyorot objek terpilih.
- **Replay Historis Banjir & Curah Hujan (FR-17 Tingkat B):** Tombol **Replay Historis** di toolbar membuka pemutar linimasa kronologis **18 bulan kejadian banjir terverifikasi BPBD (`2023–2026`)** lengkap dengan histogram bulanan interaktif, mode **`Bulan Aktif`** vs **`Kumulatif`**, tombol **Fokus** (zoom ke sebaran bulan aktif), serta total & puncak harian curah hujan **CHIRPS V3** (mis. puncak banjir Februari 2023: `81` kejadian, `77` desa terdampak, hujan `386,3 mm/bulan`). *Sesuai PRD v1.1 (Opsi A), Tingkat B berfokus pada replay data historis nyata — tanpa skenario luasan berbasis HAND yang tidak valid di dataran aluvial berkanal bertanggul.*
- **Tambah & Edit Data Langsung di Peta:** Operator/analis berwenang dapat menambah titik fasilitas atau laporan banjir baru, menggeser pin koordinat, mengedit atribut, dan memverifikasi langsung dari panel Inspector.

![Peta 2D Kabupaten Karawang, DAS Citarum, Sungai, dan Titik Rawan](assets/02-map-2d-karawang-citarum.png)

---

### 4.3 Visualisasi Terrain 3D DEMNAS Resmi BIG 8 m, SFINCS 2D SCS-CN, & Komparasi Alih Fungsi Lahan (`/map` & `/scenarios`)

Memvisualisasikan relief topografi 3D langsung dari **DEMNAS Resmi BIG v1.0 (`Float32`, 8 m, `EGM2008`)** beserta perhitungan **HAND Internal** dari jaringan sungai resmi `D-09` (menutup 100% *Sunset Gate* lisensi non-komersial ADR-037), disajikan melalui TiTiler Terrarium. Pada modul **`/scenarios` (FR-17 Tingkat C)**, solver perairan dangkal 2D **Deltares SFINCS v2.5.0** berjalan pada `235.861` sel aktif (grid 100 m, 96 jam Feb 2023) dengan infiltrasi native **SCS Curve Number Method B** dari tekstur tanah **OpenLandMap USDA (`62,6%` HSG D, `36,8%` HSG C)** dan membandingkan **2 skenario**:
- **Skenario Eksisting (`WorldCover`):** `37.981 ha` genangan `> 0,10 m`, `19.713 ha > 0,50 m`, validasi spasial eksploratif **`CSI 50,1%`** terhadap arsip Sentinel-1 10 m serta mencakup **`33/33` titik GPS survei BPBD** (`114/116` desa banjir terverifikasi BPBD).
- **Skenario Alih Fungsi Lahan RTRW 2025 (`+40.474 ha` zona terbangun):** menurunkan kapasitas retensi tanah $S_{\max}$ zona konversi sebesar **`65,6%`** (`CN` naik `80,95` ke `92,49`) dan menambah luas genangan `> 0,10 m` sebesar **`+544 ha` (`+1,43%`)** serta genangan dalam `> 0,50 m` sebesar **`+976 ha` (`+4,95%`)** di **`65` desa** (tambahan terbesar: Wanasari Kec. Telukjambe Barat `+157 ha`, Kalihurip Kec. Cikampek `+129 ha`, dan Tegallega Kec. Ciampel `+123 ha`). Kedua skenario tetap berstatus jujur **non-operasional / belum terkalibrasi** sampai data debit resmi BBWS (`D-11`/`D-20`) dan penampang tanggul (`D-21`) masuk.

![Visualisasi 3D Terrain dan Ekstrusi Bangunan pada Poligon Titik Rawan](assets/03-map-3d-hotspot-buildings.png)

---

### 4.4 Analisis Titik Rawan 10 m Terkalibrasi, Verifikasi E2, & Review Ber-Audit (`/hotspots`)

Poligon kandidat dihasilkan dari arsip penuh **Sentinel-1 Dual-Pol `VV+VH` 10 m (`2017-2025`, `1.123` scene)** dengan kalibrasi lokal berbasis koridor peri-urban (`100 m`), bantaran sungai resmi RBI/DPUPR (`HAND ≤ 2 m`, jarak sungai `≤ 120 m`), MMU adaptif (`1.500 m²` permukiman / `10.000 m²` sawah), serta eksklusi keras tambak RTRW 2025 (`0` poligon tambak). Hasilnya memisahkan `2.000` poligon sawah dari `530` titik rawan aktif permukiman/campuran/lainnya di dalam Kab. Karawang (`2.530` total dalam wilayah; total luas `10.502,6 ha`, 64% lebih ramping dari baseline awal `29.136 ha`). Evaluasi terhadap `33` titik survei GPS presisi BPBD (`≤ 100 m` ketat) dan `309` poligon desa resmi mencatat kenaikan Recall `+57%` (`21,2%` ke `33,3%`) dan F1-score (`20,1%` ke `36,7%`), dengan status jujur tetap **`v1-candidate` (`unvalidated`)** hingga arsip BPBD `2017-2022` dan verifikasi lapangan lengkap. Setiap poligon menampilkan:

- **Kalimat Alasan Klasifikasi & Riwayat Satelit (E1):** berlabel eksplisit **statistik deskriptif historis, bukan probabilitas banjir**.
- **Fusi Bukti Lapangan BPBD (E2):** `301` kejadian terverifikasi BPBD tertaut (`2.160` tautan bukti) dengan aturan presisi ketat (`exact`/`street ≤ 100 m`, `approximate ≤ 250 m` untuk promosi `11` lokasi `Terkonfirmasi E1+E2`; laporan tingkat `village`/`district` disimpan sebagai konteks tanpa auto-promote).
- ***Flags* Kehati-hatian Otomatis & Indikator Fisik (E3):** HAND, elevasi bare-earth FABDEM, kemiringan lereng, elevasi relatif lokal 500 m, dan jarak minimum ke sungai resmi RBI/DPUPR, plus estimasi bangunan, penduduk, dan fasilitas penting.
- **Review Ber-Audit & Ekspor:** Konfirmasi/penolakan mewajibkan alasan yang tersimpan *append-only* di `inundation_hotspot_reviews` & `audit_logs`, serta mendukung **ekspor CSV & GeoJSON**.

![Halaman Titik Rawan Genangan: Daftar Filter, Alasan Klasifikasi, Flags, E3, dan Paparan](assets/04-hotspots-detail-audit.png)

---

### 4.5 Peringkat Desa / Kelurahan Transparan Berimbang E1 + E2 (`/hotspots?tab=ranking`, FR-10)

Mengurutkan desa/kelurahan berdasarkan **angka mentah paparan yang dapat diaudit** (jumlah titik rawan E1, **jumlah kejadian banjir terverifikasi BPBD E2**, profil bukti, luas area ha, estimasi bangunan, estimasi penduduk, dan fasilitas) tanpa menggabungkannya ke skor risiko komposit. Peringkat permukiman kini mencakup **`195` desa** (`59` desa dukungan gabungan `E1+E2`, **`57` desa bersejarah banjir BPBD `E2` saja** seperti Sukamakmur dan Mekarmulya yang sebelumnya tidak muncul karena *urban blind spot* radar C-band, serta `79` desa indikasi satelit `E1` saja; total `285` desa pada cakupan seluruh poligon aktif). Perhitungan paparan menggunakan `ST_Union` pada `EPSG:32748` agar bebas hitung ganda, dan tombol **Lihat di Peta** langsung menerbangkan kamera 3D sekaligus menyorot batas desa terpilih.

![Tabel Peringkat Desa Transparan Berbasis Indikator Paparan](assets/05-village-ranking-transparent.png)

---

### 4.6 Manajemen Histori Banjir (`/flood-history`), Verifikasi Fasilitas (`/facilities`), & Administrasi (`/admin`)

- **Histori Kejadian Banjir (`/flood-history`):** Tabel lengkap manajemen `301` kejadian banjir BPBD & laporan manual (cari, filter status/presisi, tambah, edit, verifikasi, hapus, fokus di peta, dan ekspor CSV/GeoJSON). Setiap perubahan status verifikasi otomatis menghitung ulang tautan bukti E2 pada hotspot terkait.
- **Antrean Verifikasi Fasilitas (`/facilities`):** Memudahkan Dinkes, Disdik, dan BPBD meninjau `1.903` fasilitas OSM `unverified` (pencarian teks, filter kategori/status, verifikasi satuan maupun **verifikasi massal / bulk verify**, fokus di peta, dan ekspor CSV/GeoJSON). Data yang sudah diverifikasi/diedit petugas otomatis ditandai `manual_override` agar tidak tertimpa saat re-import data resmi (ADR-038).
- **Manajemen Pengguna & Penampil Log Audit (`/admin`):** Khusus peran `admin` — mengelola akun pengguna OPD beserta perannya (`admin`, `analyst`, `operator`, `viewer`), menonaktifkan akun, dan menelusuri seluruh riwayat mutasi `audit_logs` (aktor, aksi, waktu WIB, detail perubahan).

---

### 4.7 Pemantauan Curah Hujan Sub-DAS Hulu vs Hilir (`2017–2026`, `/rainfall`)

Menampilkan seri waktu curah hujan harian **CHIRPS V3 arsip penuh 2017–2026 (`434.520` baris harian mencakup banjir besar Citarum 2020–2021)** beserta akumulasi kalender **3 hari, 7 hari, dan 30 hari** untuk seluruh `10` sub-DAS (Hulu, Zona Waduk, Hilir, DAS Lokal) dan `30` kecamatan. Platform menyertakan catatan kehati-hatian hidrologis bahwa hujan hulu di DAS berwaduk (Saguling–Cirata–Jatiluhur) dimoderasi oleh operasi waduk sehingga tidak dapat dibaca secara naif sebagai indikator langsung banjir di hilir.

![Grafik Curah Hujan Sub-DAS Citarum & Perbandingan Hulu–Waduk–Hilir](assets/06-rainfall-citarum-analysis.png)

---

### 4.8 Katalog Data, Pemeriksaan Kualitas (QA), & Keterlacakan (`/data`)

Setiap dataset yang masuk ke platform melalui *pipeline* impor tercatat lengkap beserta penyedia, versi non-destruktif, CRS asli, resolusi, cakupan tanggal, lisensi, **checksum SHA-256**, dan hasil QA otomatis. Label **`Resmi`**, **`Non-resmi (prototype)`**, **`Estimasi satelit`**, atau **`Laporan`** terus melekat pada setiap dataset untuk menjaga tata kelola *Satu Data*.

![Katalog Data & Pemeriksaan Kualitas QA di PostGIS](assets/07-data-catalog-qa.png)

---

## 5. Ruang Lingkup Kerja Sama & Tahapan Implementasi untuk Pemda

Platform dibangun dengan arsitektur **irisan vertikal siap tumbuh** sesuai [PRD v1.1](../../PRD_Flood_Intelligence_Kabupaten_Karawang.md):

| Tahap Penawaran | Fokus Hasil untuk Pemda | Prasyarat dari Pemda |
|---|---|---|
| **Paket 1 — Pilot & Adaptasi Wilayah Daerah** | Konfigurasi wilayah & CRS UTM lokal, impor batas resmi desa–kecamatan, sungai/irigasi/drainase, arsip kejadian BPBD, DEM bare-earth, curah hujan 2017+, arsip Sentinel-1, paparan, Peta 2D/3D, Replay Historis, CRUD & Verifikasi Fasilitas/Kejadian | Batas administrasi resmi desa/kelurahan, kesepakatan wilayah DAS, arsip kejadian awal BPBD, & penunjukan narahubung OPD |
| **Paket 2 — Operasional Daerah (`MVP / v1-validated`)** | Instalasi di server/VPS Diskominfo (HTTPS, RBAC antar-OPD), **DEMNAS resmi BIG (`Float32`, ±8 m) + HAND internal** (menghapus ketergantungan non-komersial), validasi kuantitatif arsip Sentinel-1 dual-pol 10 m (`2017+`, MMU adaptif `1.500–2.000 m²` permukiman / `5.000–10.000 m²` sawah; target `Recall ≥ 70%`, `Precision ≥ 65%`, `FPR sawah ≤ 15%`), integrasi data resmi Dinkes/Disdik/BPS & penakar hujan BMKG | Server/VPS Pemda, DEMNAS BIG `Float32`, arsip kejadian lengkap BPBD (termasuk 2020–2021), data faskes/sekolah/penduduk resmi, & data TMA 5 simpul kritis (BBWS/PJT II) |
| **Paket 3 — Pemodelan Hidrodinamika 2D & Peringatan Dini (*FR-17 Tingkat C — Opsional*)** | Simulasi *compound flooding* skala kabupaten (kedalaman $h(t)$ & kecepatan $v(t)$ per langkah waktu) menggunakan kontrak output *engine-agnostic* — **SFINCS (`HydroMT-SFINCS`)** sebagai mesin utama terotomasi sekaligus mendukung **impor resmi hasil HEC-RAS 2D** dari BBWS/konsultan — serta dukungan alur *early warning* sesuai SOP BPBD | DTM/LiDAR perkotaan, penampang sungai & elevasi tanggul/saluran irigasi (`D-21`), data debit/TMA (`D-11`/`D-20`), pasang surut (`D-25`), aturan operasi waduk (`D-24`), & SOP otorisasi BPBD |

---

## 6. Tata Kelola Lisensi (*Sunset Gate* ADR-037), Keamanan, & Kedaulatan Data

1. **Peralihan dari Data Prototype ke Data Resmi & *Sunset Gate* Lisensi (ADR-037 — TERTUTUP PADA PILOT KARAWANG):**
   - Pilot Karawang telah mengintegrasikan seluruh data resmi inti (`D-01` batas 309 desa, `D-03` **10/10 lembar DEMNAS Resmi BIG 8 m `Float32` + HAND Internal**, `D-09` 5.674 segmen sungai + **Sempadan Sungai RTRW 2025 `K09B`**, `D-10` 301 kejadian BPBD, `D-14`/`D-15` sawah KP2B & tambak RTRW, `D-18` parsial). Komponen non-komersial **FABDEM 30 m (`CC-BY-NC-SA 4.0`)** dan **MERIT Hydro HAND 90 m (`CC-BY-NC 4.0`)** telah **resmi diganti 100%** sehingga gerbang lisensi ADR-037 untuk Karawang telah terpenuhi.
   - **Tahap validasi operasional berikutnya:** Melengkapi data resmi instansi yang tersisa (batas DAS KLHK `D-02`, pelengkap BPBD 2020-2021 `D-10`, TMA 5 simpul BBWS/PJT II `D-11`, penakar hujan BMKG `D-12`, faskes Dinkes/Disdik `D-18`, serta penampang tanggul `D-21` untuk kalibrasi SFINCS 2D). Lihat daftar permintaan resmi pada [PERMINTAAN_DATA_PEMDA.md](PERMINTAAN_DATA_PEMDA.md).
2. **Keamanan, Audit, & Preservasi Kerja Lapangan (ADR-038):**
   - Autentikasi berbasis sesi terenkripsi (*cookie HttpOnly* + proteksi CSRF), kata sandi `Argon2id`, kontrol akses 4 peran (`admin`, `analyst`, `operator`, `viewer`), tabel review & `audit_logs` permanen (*append-only*), serta perlindungan `manual_override` saat re-import data resmi.
   - Seluruh dataset daerah default terkunci `visibility=internal` dan dapat dipasang 100% *on-premise* di infrastruktur server Diskominfo milik Pemda.
3. **Pembaruan Materi Penawaran & PDF:**
   - Versi HTML siap cetak tersedia di [PRODUCT_KNOWLEDGE_PEMDA.html](PRODUCT_KNOWLEDGE_PEMDA.html) (klik tombol **"Cetak / Simpan sebagai PDF (A4)"** untuk memperbarui berkas PDF). Untuk daerah klien baru, seluruh tangkapan layar dapat diambil ulang otomatis menggunakan [capture-product-screenshots.mjs](file:///u:/Project/flood-intelligence/apps/web/scripts/capture-product-screenshots.mjs).
