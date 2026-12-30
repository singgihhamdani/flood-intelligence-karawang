# Daftar Permintaan Data Resmi — Menuju Production-Ready Pemda

> **Dokumen Pendamping Implementasi:** Flood Intelligence Platform  
> **Target Audiens:** Pemerintah Daerah Mitra (**BPBD, Bappeda, Dinas PUPR/SDA, Diskominfo / Walidata Satu Data, Dinas Pertanian, Dinkes, Disdik, Dukcapil**) & Instansi Vertikal/Pengelola Wilayah (**BIG, KLHK/BPDAS, BBWS, Pengelola Waduk, BMKG, BPS**)  
> **Sifat Konfigurasi:** *Multi-Wilayah (Config-Driven)*: gunakan formulir ini untuk Kabupaten, Kota, Provinsi, maupun Kawasan DAS mana pun dengan mengisi Profil Wilayah di Bagian 1. Status pada kolom kanan mencerminkan progres aktual **Pilot Kabupaten Karawang** (per 31 Desember 2026).  
> **Rujukan Teknis:** [PRD_Flood_Intelligence_Kabupaten_Karawang.md](../../PRD_Flood_Intelligence_Kabupaten_Karawang.md) · [DATA_REQUIREMENTS.md](../DATA_REQUIREMENTS.md) · [DATA_SOURCES_MATRIX.md](../DATA_SOURCES_MATRIX.md) · [REGIONAL_ADAPTATION.md](../REGIONAL_ADAPTATION.md) · [LEMBAR_KETERBATASAN_PROTOTYPE.md](../demo/LEMBAR_KETERBATASAN_PROTOTYPE.md)

---

## 1. Profil Wilayah Pemda Mitra *(Diisi saat Rapat Kickoff)*

| Parameter Konfigurasi (`regions`) | Isian Pemda Mitra | Contoh Pilot Acuan *(Kab. Karawang)* |
|---|---|---|
| **Nama Daerah & Provinsi** | `[Kabupaten/Kota ..., Provinsi ...]` | Kabupaten Karawang, Jawa Barat |
| **Tipe & Hierarki Administrasi** | `[Kabupaten/Kota]` → Kecamatan → `[Desa/Kelurahan]` | Kabupaten → 30 Kecamatan → 309 Desa/Kelurahan |
| **Zona Waktu Operasional** | `[WIB (Asia/Jakarta) / WITA / WIT]` | WIB (`Asia/Jakarta`, UTC+7) |
| **CRS Metrik & Datum Vertikal** | `[Zona UTM setempat + EGM2008]` | `EPSG:32748` (UTM 48S) · Datum vertikal: **`EGM2008`** |
| **Tipologi Banjir Utama** | `[Luapan sungai / drainase kota / rob / compound flooding]` | Fluvial (Citarum–Cibeet + *backwater* Karangligar), pluvial perkotaan, rob & ***compound flooding*** pesisir utara |
| **Cakupan DAS & Simpul Hidrologi Kritis** | `[DAS hulu–hilir, waduk/bendung, DAS lokal]` | Seluruh DAS Citarum (Saguling–Cirata–Jatiluhur → **Bendung Curug** → **Bendung Walahar** → **Konfluensi Citarum–Cibeet** → Tanjungpura–Muara) + DAS lokal (Cilamaya, Ciasem/pembuang utara) |
| **Instansi Pengampu / Walidata Pemda** | `[Nama Dinas Kominfo / Bappeda / BPBD]` | BPBD, Bappeda, Dinas PUPR, Dinkes, Disdik, Diskominfo Kab. Karawang |
| **BBWS / Pengelola Sumber Air Terkait** | `[Nama BBWS & pengelola waduk/bendung]` | BBWS Citarum & Perum Jasa Tirta II |
| **Periode Arsip Historis yang Disepakati** | `[Prototype: 3 thn; Target v1-validated: ≥ 6–8 thn]` | **Sudah aktif: arsip penuh 9 tahun Sentinel-1 (`2017–2025`, `1.123` scene) & CHIRPS V3 (`2017–2026`, `3.621` hari)**; menunggu pelengkap arsip kejadian BPBD 2020–2021 untuk `v1-validated` |

---

## 2. Mengapa Data Resmi Dibutuhkan untuk Naik dari Prototype ke Production?

Pada tahap **prototype**, platform telah berjalan menggunakan kombinasi data resmi Pemda/BIG/BPBD (termasuk **DEMNAS Resmi BIG 8 m `Float32` + HAND Internal**, batas 309 desa, `5.674` segmen sungai/irigasi, Sempadan Sungai RTRW 2025 `K09B`, dan `301` kejadian BPBD) dan data publik non-resmi (HydroBASINS, OpenStreetMap faskes/sekolah, Google Open Buildings v3, dan WorldPop 100 m). Untuk berstatus **Production-Ready (`v1-validated`, Operasional Resmi Pemda)**, pengumpulan data resmi pada daftar ini bertujuan untuk:

1. **Status *Sunset Gate* Lisensi Non-Komersial (ADR-037) — TERPENUHI PADA PILOT KARAWANG:** **`FABDEM 30 m (CC-BY-NC-SA 4.0)`** dan **`MERIT Hydro HAND (CC-BY-NC 4.0)`** telah resmi digantikan 100% oleh **10 lembar DEMNAS Resmi BIG v1.0 (`Float32`, ±8 m, `EGM2008`)** dan perhitungan **HAND Internal** berbasis jaringan sungai resmi `D-09`. Untuk Pemda mitra baru di luar Karawang, lembar DEMNAS BIG sesuai NLP daerah tetap menjadi syarat wajib tahap 1.
2. **Melengkapi Validasi Kuantitatif `v1-validated` (ADR-039):** Memperluas arsip kejadian banjir presisi BPBD (`D-10`, termasuk kejadian besar 2020–2021) serta data penakar hujan lapangan (`D-12`) untuk memvalidasi akurasi deteksi satelit dan memitigasi *urban blind spot* SAR di kelurahan padat.
3. **Menghadirkan Konteks Hidrologi Hulu–Hilir & Pesisir yang Utuh:** Data seri waktu TMA & outflow pada 5 simpul kritis (`D-11`) serta pasang surut (`D-25`) mencegah salah tafsir antara pengaruh pelepasan waduk Jatiluhur, efek *backwater* Cibeet, hujan lokal, dan rob pesisir.
4. **Kepatuhan Tata Kelola Satu Data & Preservasi Kerja Lapangan (ADR-038):** Seluruh dataset instansi dikunci default `visibility=internal`, dicek **CRS** & checksum **SHA-256**, dan setiap impor ulang data resmi **wajib mempertahankan hasil verifikasi/edit manual petugas (`manual_override`)** agar tidak tertimpa.

---

## 3. Ketentuan Teknis Penerimaan Berkas

Agar data dapat langsung masuk ke *pipeline* QA & katalog PostGIS tanpa olah ulang manual yang berisiko mengubah keaslian data:

- **Format vektor yang diterima:** GeoPackage (`.gpkg`, direkomendasikan), Shapefile lengkap (`.shp`, `.shx`, `.dbf`, **wajib `.prj`** dan `.cpg`), atau GeoJSON (`EPSG:4326`).
- **Format raster yang diterima:** GeoTIFF / Cloud-Optimized GeoTIFF (`.tif`) dengan nilai `NoData` yang jelas. **Khusus DEM (`D-03`):** wajib **GeoTIFF `Float32` *lossless* asli dari BIG** (hindari berkas JPEG2000 `.jp2` *lossy* bertipe `int16` dari mirror pihak ketiga karena pembulatan 1 meter merusak analisis dataran aluvial landai).
- **Format tabular yang diterima:** CSV (`UTF-8`) atau Excel (`.xlsx`) dengan nama kolom konsisten di baris pertama.
- **Wajib memiliki Sistem Koordinat (CRS) & Datum Vertikal:** Berkas spasial tanpa `.prj`/CRS **otomatis ditolak oleh QA sistem**. Data TMA (`D-11`) dan pasang surut (`D-25`) wajib mencantumkan datum vertikal asli (lokal/MSL/LWS) beserta offset konversi ke **`EGM2008`**.
- **Wajib disertai metadata ringkas sumber:** Nama instansi penyedia, tahun/versi rilis, cakupan wilayah/tanggal, serta keterangan klasifikasi keterbukaan (`internal Pemda` vs `publik`).

---

## 4. Daftar Permintaan Data — Tahap 1: Wajib untuk Production Operasional (`MVP / v1-validated`)

Keterangan status Pilot Karawang: `[x]` = sudah diterima & terimpor · `[~]` = diterima sebagian (butuh pelengkap) · `[ ]` = belum diterima / masih diminta.

| Kode | Nama Dataset | Instansi Sumber Utama | Format & Spesifikasi Minimum | Kegunaan Langsung di Platform | Status *(Karawang)* |
|---|---|---|---|---|---|
| **D-01** | **Batas Administrasi Resmi** (Kab/Kota, Kecamatan, **Desa/Kelurahan**) | Pemda (Bappeda / Bagian Tapem), **BIG (Ina-Geoportal)**, BPS | `.gpkg` / `.shp` (+`.prj`), poligon bersih tanpa *gap/overlap*, kode wilayah resmi Kemendagri/BPS | Dasar AOI deteksi, filter wilayah, dan agregasi paparan/peringkat desa | `[x]` **Terimpor** *(309 desa Ajudikasi Pemkab)* |
| **D-02** | **Batas DAS & Sub-DAS Resmi** *(Citarum hulu–hilir + DAS lokal Cilamaya/Ciasem/pembuang utara)* | **KLHK (BPDAS / Geoportal SIGAP)**, **BBWS Citarum** | `.gpkg` / `.shp` (+`.prj`), poligon berhierarki DAS → Sub-DAS lengkap dari hulu Bandung hingga muara | Menggantikan HydroBASINS L8; pengelompokan curah hujan hulu vs zona waduk vs hilir & DAS lokal | `[ ]` **Masih diminta** *(saat ini HydroBASINS L8)* |
| **D-03** | **DEMNAS BIG Resmi (±8 m)** *(Sunset Gate `FABDEM` & `MERIT Hydro`)* | **BIG (Ina-Geoportal / TanahAir)** · 10 NLP Karawang: `1209-23, 1209-24, 1209-51, 1209-52, 1209-53, 1209-54, 1209-61, 1209-63, 1210-21, 1210-22` | **GeoTIFF `Float32` asli** (bukan `.jp2` *lossy* `int16`), datum vertikal **`EGM2008`** | Menggantikan `FABDEM 30 m (CC-BY-NC-SA 4.0)` & **menutup gerbang lisensi non-komersial `MERIT Hydro (CC-BY-NC 4.0)`** lewat HAND internal + Terrain 3D resmi | `[x]` **Terimpor & Lolos Sunset Gate** *(10/10 NLP Float32, cakupan 100% + HAND Internal)* |
| **D-09** | **Jaringan Sungai, Saluran Irigasi Utama, Drainase, & Sempadan Sungai Resmi** | **BIG (Peta RBI 1:25.000)**, **BBWS Citarum**, Dinas PUPR/SDA, PJT II, **RTRW 2025 (`KSMPDN=K09B`)** | Garis & poligon (`.gpkg`/`.shp`), nama sungai/saluran, orde/hierarki aliran, poligon Sempadan Sungai | Layer hidrologi resmi (`5.674` segmen), evaluasi zona **Sempadan Sungai RTRW 2025 (`1.296` poligon, `7.202 ha`)**, dan pemisahan saluran irigasi bertanggul | `[x]` **Terimpor** *(5.674 segmen RBI/DPUPR + Sempadan Sungai K09B)* |
| **D-10** | **Arsip Kejadian Banjir & Genangan Historis** *(Minimal 2017–terkini, khususnya banjir besar 2020–2021 & 2026)* | **BPBD Kabupaten Karawang**, BNPB (DIBI), Kecamatan/Desa | CSV / Excel / GeoJSON sesuai **Lampiran A** (wajib: tanggal, `time_precision`, `location_precision`, sumber laporan) | **Kunci bukti E2:** validasi kuantitatif metodologi `v1-validated`, promosi status `Terkonfirmasi`, & modul `/flood-history` | `[~]` **Parsial** *(2023–2025 terimpor: 33 titik GPS + 268 rekap; **butuh arsip 2020–2021 & 2026**)* |
| **D-12** | **Data Penakar Hujan Lapangan** (Harian / Per Jam) | **BMKG**, **BBWS Citarum**, Perum Jasa Tirta II | CSV / Excel + metadata koordinat stasiun & zona waktu sesuai **Lampiran B** | Kalibrasi dan pembanding langsung terhadap estimasi curah hujan satelit (CHIRPS ±5,5 km & IMERG ±10 km) | `[ ]` **Masih diminta** |

> **Catatan data satelit & iklim (disiapkan Tim Teknis Platform):** `D-04` (**CHIRPS V3 harian arsip penuh `2017–2026` — `434.520` baris sudah terimpor**), `D-05` (IMERG 30 menit), `D-06` (Sentinel-1 GRD 10 m), `D-07` (JRC Surface Water), dan `D-08` (WorldCover/Dynamic World) diambil dari Google Earth Engine (GEE). Untuk **otomasi terjadwal harian di server production** (ADR-038), dibutuhkan **Akun Google Cloud (GEE Service Account) + Bucket GCS** milik proyek/instansi.

---

## 5. Daftar Permintaan Data — Tahap 2: Monitoring Simpul Hidrologi, Konteks Pesisir & Paparan (`Should`)

Data berikut melengkapi konteks operasional BPBD, Bappeda, Dinas PUPR, BBWS, dan PJT II:

| Kode | Nama Dataset | Instansi Sumber Utama | Format & Spesifikasi Minimum | Kegunaan Langsung di Platform | Status *(Karawang)* |
|---|---|---|---|---|---|
| **D-11** | **Observasi TMA Sungai & Operasi/Outflow Waduk/Bendung** — **5 simpul wajib Karawang:** *(1) Outflow Waduk Jatiluhur, (2) Bendung Curug (bagi Tarum Barat/Utara/Timur), (3) Bendung Walahar, (4) Cibeet (Karangligar/Cariu), (5) Citarum Tanjungpura* | **BBWS Citarum**, **Perum Jasa Tirta II** | CSV / JSON API + metadata pos (**kode, koordinat, simpul hidrologi, datum vertikal asli & offset ke `EGM2008`, ambang Siaga resmi**) sesuai **Lampiran B** | Menampilkan grafik TMA & outflow hulu–hilir, membaca efek *backwater* Citarum–Cibeet, mendukung **Replay Historis (FR-17 Tingkat B)**, dan syarat batas **Tingkat C** *(catatan: tidak digunakan untuk skenario luasan HAND — ADR-037)* | `[ ]` **Prioritas tinggi** |
| **D-25** | **Data Pasang Surut Pesisir Utara Karawang** *(dimajukan konteks ke Phase 4)* | **BIG** (stasiun pasang surut terdekat) / **Pushidrosal** | Seri waktu CSV + metadata **datum vertikal (MSL/LWS → offset `EGM2008`)** sesuai **Lampiran B** | Konteks pembeda genangan rob vs luapan sungai di pesisir utara (Phase 4) & syarat batas hilir *compound flooding* **SFINCS** (Phase 5) | `[ ]` **Masih diminta** |
| **D-14** | **Peta Lahan Pertanian Pangan Berkelanjutan (KP2B/LP2B) / Lahan Baku Sawah** | **Dinas Pertanian**, Bappeda, **Kementan / BIG** | Poligon (`.gpkg` / `.shp` + `.prj`) | Masking & penandaan sawah irigasi sejak prapemrosesan SAR (N4) | `[x]` **Terimpor** *(RTRW 2025 KP2B/LP2B)* |
| **D-15** | **Peta Tambak / Kawasan Perikanan Budi Daya & Pergaraman** | **KKP / Dinas Kelautan**, Bappeda, BIG | Poligon (`.gpkg` / `.shp` + `.prj`) | Masking area berair pesisir agar tidak menjadi *false positive* banjir | `[x]` **Terimpor** *(RTRW 2025 Tambak & Pergaraman)* |
| **D-16** | **Tapak Bangunan Resmi (*Building Footprints*)** | **Dinas PUPR / ATR-BPN (RDTR) / Bapenda (PBB) Pemda** | Poligon (`.gpkg` / `.shp`) — opsional atribut fungsi/jumlah lantai | Menggantikan estimasi Google Open Buildings v3 untuk akurasi jumlah aset & ekstrusi 3D | `[ ]` **Masih diminta** *(saat ini Open Buildings v3)* |
| **D-17** | **Data Jumlah Penduduk per Desa / Kelurahan Terbaru** | **BPS Kab. Karawang** (Desa Dalam Angka), **Dukcapil** | CSV / Excel ber-kode wilayah resmi desa (`309` desa) | Menggantikan/memvalidasi estimasi grid WorldPop 100 m (2020) pada paparan penduduk | `[ ]` **Masih diminta** *(saat ini WorldPop 2020)* |
| **D-18** | **Fasilitas Kritis & Titik Pengungsian Resmi** | **Dinkes** (RS, Puskesmas, Klinik), **Disdik** (Sekolah), **BPBD** (Titik Evakuasi) | Titik koordinat WGS 84 (`.gpkg`/CSV lat-lon) + jenis & kapasitas fasilitas | Menggantikan `1.903` titik faskes & sekolah OSM (`unverified`); catatan edit/verifikasi manual petugas tetap dilindungi (ADR-038) | `[~]` **Parsial** *(65 titik Pemda/BPBD terimpor; **butuh data resmi Dinkes & Disdik**)* |
| **D-19** | **Jaringan Jalan Resmi & Kelas Jalan** | **Dinas PUPR/BM**, BIG (RBI) | Garis (`.gpkg`/`.shp`), nama ruas, status jalan (Nasional/Provinsi/Kabupaten/Desa) | Mengidentifikasi ruas jalan berisiko terputus pada titik rawan genangan | `[~]` **Berkas RTRW tersedia lokal** *(siap diimpor & diverifikasi PUPR)* |
| **D-26** | **Indikator Kerentanan Sosial-Ekonomi per Desa/Kelurahan** | **BPS**, Bappeda, Dinas Sosial | CSV / Excel ber-kode desa (kelompok rentan, kemiskinan, kepadatan) | Mengisi komponen *vulnerability* pada indeks risiko desa (`FR-10`) | `[ ]` **Masih diminta** |

---

## 6. Daftar Permintaan Data — Tahap 3: Gerbang Simulasi Hidrodinamika 2D (`FR-17 Tingkat C`), Forecasting & Peringatan Dini (`Phase 5 — Opsional`)

Fitur prediksi **kedalaman genangan $h(t)$**, **kecepatan aliran $v(t)$**, **waktu tiba air (*lead time*)**, **simulasi skenario tanggul/pompa (FR-17 Tingkat C)**, dan **alur peringatan dini resmi (`FR-12`)** **hanya boleh diaktifkan** bila Pemda/mitra menyediakan prasyarat teknis berikut. Sesuai **ADR-037**, kontrak output Tingkat C bersifat *engine-agnostic* dengan **SFINCS (`HydroMT-SFINCS`)** sebagai mesin utama terotomasi untuk *compound flooding* skala kabupaten dan dukungan **impor resmi HEC-RAS 2D** dari BBWS Citarum/konsultan:

| Kode | Nama Dataset / Dokumen | Instansi Pemilik Data | Prasyarat untuk Fitur Lanjutan | Status |
|---|---|---|---|---|
| **D-20** | **Data Debit & Lengkung Debit (*Rating Curve*)** pos hidrometri | BBWS Citarum, PJT II | Kalibrasi & validasi model hidrologi (HEC-HMS / debit batas hulu SFINCS) | `[ ]` |
| **D-21** | **Geometri & Penampang Sungai (*Cross-Section*), Elevasi Tanggul Citarum, & Saluran Irigasi Bertanggul (Tarum Barat/Utara/Timur)** | BBWS Citarum, PJT II / konsultan survei | Input wajib *subgrid levees/weirs* **SFINCS** dan/atau **HEC-RAS 2D** | `[ ]` |
| **D-22** | **Dimensi Drainase Perkotaan & Struktur Pintu Air/Pompa** *(garis eksisting sudah ada di D-09)* | Dinas PUPR / SDA Pemda, PJT II | Pemodelan genangan lokal drainase & struktur *drainage/pump* SFINCS/SWMM | `[~]` *(garis ada; dimensi/pintu air belum)* |
| **D-23** | **DEM Detail / DTM *Bare-Earth* Perkotaan (LiDAR / Foto Udara resolusi sangat tinggi)** | BIG / Pemda / survei drone LiDAR | Syarat akurasi perhitungan kedalaman genangan (**3D Tingkat C**) di lahan sangat datar | `[ ]` |
| **D-24** | **Aturan Operasi Waduk & Bendung (*SOP / Rule Curve* Jatiluhur, Curug, Walahar)** | Perum Jasa Tirta II / BBWS Citarum | Simulasi skenario pelepasan debit waduk & bagi air irigasi ke hilir | `[ ]` |
| **D-27** | **Inventaris Sistem Peringatan Eksisting, Hasil Model HEC-RAS 2D Resmi (bila ada), & SOP Otorisasi** | **BPBD, BBWS Citarum, PJT II, BMKG** | Menghindari duplikasi sistem, impor model resmi BBWS, & penetapan pejabat pemberi persetujuan peringatan | `[ ]` |

---

## Lampiran A — Templat Import Kejadian Banjir (`D-10`)

Dapat disiapkan dalam format **CSV (`UTF-8`)** atau **Excel (`.xlsx`)**. Kolom berikut disesuaikan persis dengan skema validasi backend platform (`/api/v1/flood-events` dan [DATA_REQUIREMENTS.md §5.1](../DATA_REQUIREMENTS.md)):

| Nama Kolom | Wajib | Nilai yang Diperbolehkan / Format | Keterangan & Aturan Kejujuran Data |
|---|---|---|---|
| `title` | **Ya** | Teks (3–240 karakter) | Judul singkat kejadian, mis. `"Banjir Luapan Citarum Desa Karangligar"` |
| `event_start` | **Ya** | ISO 8601 (`YYYY-MM-DD` atau `YYYY-MM-DDTHH:MM:SS+07:00`) | Bila jam tidak tercatat, isi tanggal saja dan set `time_precision=date` |
| `event_end` | Tidak | ISO 8601 | Tanggal/jam surut bila tercatat |
| `time_precision` | **Ya** | `exact` \| `date` \| `month` \| `year` \| `unknown` | Ketepatan waktu catatan (`unknown` bila hanya tanggal pencatatan survei, bukan tanggal kejadian banjir) |
| `latitude` & `longitude` | Salah satu\* | Desimal WGS 84 (`-11.5..6.5`, `95.0..141.0`) | Titik koordinat lokasi genangan bila ada |
| `desa_code` / `nama_desa` | Salah satu\* | Kode resmi BPS/Kemendagri atau nama kecamatan + desa | \*Jika tidak ada titik koordinat, wajib isi kode/nama desa atau poligon WKT |
| `location_precision` | **Ya** | `exact` \| `approximate` \| `street` \| `village` \| `district` \| `regency` | **Penting:** hanya `exact`/`street` (buffer `≤ 100 m`) dan `approximate` (`≤ 250 m`) berstatus `verified` yang dapat menaikkan hotspot ke `confirmed`; laporan `village`/`district`/`regency` dicatat sebagai konteks wilayah tanpa auto-promote |
| `location_description` | Tidak | Teks (maks 400 karakter) | Nama dusun, RT/RW, perumahan, atau ruas jalan terdampak |
| `source_type` | **Ya** | `bpbd` \| `bnpb` \| `pemda` \| `field_survey` \| `news_media` \| `community` \| `other` | Asal pelaporan |
| `source_reference` | **Ya** | Teks (2–300 karakter) | Nomor surat laporan harian BPBD, ID DIBI, judul dokumen, atau judul berita |
| `source_url` | Tidak | URL | Tautan berita atau dokumen arsip daring bila ada |
| `reported_depth_cm` | Tidak | Angka (`0–1000`, satuan cm) | **Isi hanya bila tertulis di laporan sumber**, kosongkan jika tidak ada |
| `reported_impacts` | Tidak | Angka / ringkasan JSON (KK, jiwa, rumah terendam, fasilitas) | Dampak sebagaimana dilaporkan sumber resmi |
| `description` | Tidak | Teks | Catatan lapangan tambahan |

**Contoh pengisian CSV (`D-10`):**

```csv
title,event_start,event_end,time_precision,latitude,longitude,desa_code,location_precision,location_description,source_type,source_reference,reported_depth_cm,description
"Banjir Permukiman RW 03 Karangligar",2024-03-14T06:00:00+07:00,2024-03-16T18:00:00+07:00,exact,-6.318450,107.251320,3215010002,street,"Dusun Kampek RW 03, Telukjambe Barat",bpbd,"Lap. Harian BPBD Karawang No. 142/III/2024",85,"Terdampak 112 rumah / 340 jiwa"
"Rekap Genangan Kecamatan Telukjambe Barat",2024-01-01,,month,,,3215010,district,"Beberapa desa di Kec. Telukjambe Barat",bnpb,"BNPB DIBI ID-2024-3215-01",,"Rekap bulanan kabupaten; koordinat rinci belum tersedia"
```

---

## Lampiran B — Format Pos Muka Air, Waduk/Bendung, Penakar Hujan, & Pasang Surut (`D-11`, `D-12`, `D-25`)

### 1. Tabel Metadata Pos (Satu Baris per Stasiun/Pos)
Wajib diserahkan sekali agar sistem dapat memetakan pos dan menyelaraskan elevasi dengan benar:
- `station_code`: Kode unik resmi pos (dari BBWS/BMKG/PJT II/BIG/Pemda)
- `station_name`: Nama resmi pos / bendung / waduk / stasiun hujan / stasiun pasang surut
- `station_type`: `river_gauge` (TMA sungai) \| `reservoir` (waduk/bendung) \| `rain_gauge` (penakar hujan) \| `tide_gauge` (pasang surut)
- `hydro_node`: Simpul hidrologi (khusus Karawang: `jatiluhur_outflow` \| `curug` \| `walahar` \| `cibeet` \| `tanjungpura` \| `coastal_tide` \| `other`)
- `river_or_basin`: Nama sungai / sub-DAS lokasi pos
- `latitude`, `longitude`: Koordinat WGS 84 (`EPSG:4326`)
- `zero_datum_m`, `datum_name`, & **`egm2008_offset_m`**: Elevasi nol papan duga, nama datum vertikal asli (mis. `lokal` / `MSL` / `PP` / `LWS`), dan **offset konversi ke `EGM2008`** (wajib untuk `D-11` & `D-25` agar elevasi dapat dibandingkan sah dengan DEMNAS)
- `units`: Satuan pembacaan (mis. `cm`, `m`, `m3/s`, `mm`)
- `timezone`: `Asia/Jakarta` (WIB) / `Asia/Makassar` (WITA) / `Asia/Jayapura` (WIT)
- `thresholds_official`: Ambang batas resmi (**Normal / Siaga III / Siaga II / Siaga I**) beserta nomor dokumen/SK penetapnya *(kosongkan bila belum ada ketetapan resmi)*

### 2. Tabel Seri Waktu Observasi
- Kolom minimal: `station_code`, `observed_at` (ISO 8601 lengkap dengan zona waktu, mis. `2024-03-14T07:00:00+07:00`), `value`, `unit`, `quality_flag` (`valid` / `missing` / `suspect`).
- **Penting:** Data kosong/sensor mati harus ditulis kosong (`NULL` / `NA`) atau ditandai `missing` — **jangan pernah diisi angka `0`**, karena `0 mm` hujan atau `0 cm` muka air memiliki arti fisik berbeda dengan data hilang.

---

## Lampiran C — Pembagian Peran Pengumpulan Data *(Panduan Rapat Koordinasi)*

| Jalur Koordinasi | Pihak yang Mengurus | Data yang Dikejar *(Prioritas Tersisa)* |
|---|---|---|
| **Internal OPD Pemda** | **BPBD, Bappeda, Dinas PUPR, Dinkes, Disdik, Diskominfo (Walidata), Dukcapil/BPS** | `D-10` pelengkap arsip kejadian BPBD 2020–2021 & 2026, `D-16` tapak bangunan/RDTR, `D-17/26` penduduk per desa & sosial-ekonomi, `D-18` titik resmi RS/Puskesmas (Dinkes) & Sekolah (Disdik), `D-19` verifikasi jalan, `D-22` dimensi drainase & pintu air |
| **Instansi Vertikal Pusat/Daerah** *(Surat Permohonan Pemda + Tim Teknis)* | **KLHK/BPDAS**, **BBWS Citarum**, **Perum Jasa Tirta II**, **BMKG**, **BIG (Pasut)** | `D-02` batas DAS resmi KLHK/BBWS, `D-11` seri waktu 5 simpul TMA/outflow + datum vertikal, `D-12` penakar hujan BMKG/BBWS, `D-25` pasang surut BIG/Pushidrosal, `D-20/21/24/27` debit, penampang/elevasi tanggul, operasi waduk/bendung, & model HEC-RAS 2D resmi bila ada *(catatan: `D-03` DEMNAS BIG 8 m untuk Karawang sudah lengkap 10/10 NLP)* |
| **Tim Teknis Platform** | Tim pengembang / integrator | `D-04/D-05/D-06/D-07/D-08/D-13` (CHIRPS, IMERG, Sentinel-1 arsip ≥ 2017 via GEE), perhitungan HAND internal dari DEMNAS (`D-03`), QA geometri/CRS, preservasi `manual_override`, dan import terkontrol ke PostGIS |
