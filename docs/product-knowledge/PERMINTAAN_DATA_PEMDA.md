# Daftar Permintaan Data Resmi — Menuju Production-Ready Pemda

> **Dokumen Pendamping Implementasi:** Flood Intelligence Platform  
> **Target Audiens:** Pemerintah Daerah Mitra (**BPBD, Bappeda, Dinas PUPR/SDA, Diskominfo / Walidata Satu Data, Dinas Pertanian, Dukcapil**) & Instansi Vertikal/Pengelola Wilayah (**BIG, KLHK/BPDAS, BBWS, Pengelola Waduk, BMKG, BPS**)  
> **Sifat Konfigurasi:** *Multi-Wilayah (Config-Driven)* — gunakan formulir ini untuk Kabupaten, Kota, Provinsi, maupun Kawasan DAS mana pun dengan mengisi Profil Wilayah di Bagian 1.  
> **Rujukan Teknis:** [DATA_REQUIREMENTS.md](../DATA_REQUIREMENTS.md) · [REGIONAL_ADAPTATION.md](../REGIONAL_ADAPTATION.md) · [LEMBAR_KETERBATASAN_PROTOTYPE.md](../demo/LEMBAR_KETERBATASAN_PROTOTYPE.md)

---

## 1. Profil Wilayah Pemda Mitra *(Diisi saat Rapat Kickoff)*

| Parameter Konfigurasi (`regions`) | Isian Pemda Mitra | Contoh Pilot Acuan *(Kab. Karawang)* |
|---|---|---|
| **Nama Daerah & Provinsi** | `[Kabupaten/Kota ..., Provinsi ...]` | Kabupaten Karawang, Jawa Barat |
| **Tipe & Hierarki Administrasi** | `[Kabupaten/Kota]` → Kecamatan → `[Desa/Kelurahan]` | Kabupaten → 30 Kecamatan → 309 Desa/Kelurahan |
| **Zona Waktu Operasional** | `[WIB (Asia/Jakarta) / WITA / WIT]` | WIB (`Asia/Jakarta`, UTC+7) |
| **Sistem Koordinat Metrik Lokal** | `[Zona UTM setempat, mis. EPSG:32748]` | `EPSG:32748` (WGS 84 / UTM Zone 48S) |
| **Tipologi Banjir Utama** | `[Luapan sungai / drainase kota / rob / banjir bandang]` | Luapan sungai (Citarum–Cibeet), pengaruh waduk, genangan lokal & pesisir |
| **Cakupan DAS / Sub-DAS Terkait** | `[Nama DAS utama hulu–hilir & DAS lokal]` | Seluruh DAS Citarum hingga hulu Bandung + DAS lokal (mis. Cilamaya) |
| **Instansi Pengampu / Walidata Pemda** | `[Nama Dinas Kominfo / Bappeda / BPBD]` | BPBD, Bappeda, Dinas PUPR, Diskominfo Kab. Karawang |
| **BBWS / Pengelola Sumber Air Terkait** | `[Nama BBWS & pengelola waduk/bendung]` | BBWS Citarum & Perum Jasa Tirta II |
| **Periode Arsip Historis yang Disepakati** | `[Rentang tahun acuan, minimal 3 tahun terakhir]` | Arsip Sentinel-1 & curah hujan 3 tahun (`2023–2026`) |

---

## 2. Mengapa Data Resmi Dibutuhkan untuk Naik dari Prototype ke Production?

Pada tahap **prototype**, platform telah berjalan menggunakan data publik (seperti HDX COD-AB, HydroBASINS, OpenStreetMap, Google Open Buildings v3, WorldPop 100 m, CHIRPS V3, Sentinel-1, serta MERIT Hydro HAND 90 m). Untuk berstatus **Production-Ready (Operasional Resmi Pemda)**, pengumpulan data resmi pada daftar ini bertujuan untuk:

1. **Menghapus ketergantungan lisensi non-komersial & non-resmi:** Khususnya mengganti batas non-resmi dengan batas **BIG/Pemda**, serta mengganti **MERIT Hydro HAND (`CC-BY-NC 4.0`, non-komersial)** dengan perhitungan HAND internal dari **DEMNAS BIG (±8 m)** atau **DTM/LiDAR daerah**.
2. **Membuka status verifikasi `Terkonfirmasi` (`confirmed`):** Tanpa arsip kejadian banjir resmi daerah (`D-10`), sistem hanya menampilkan indikasi satelit (*`satellite_indicated`*) atau laporan terpisah, belum tervalidasi silang sebagai titik rawan terkonfirmasi.
3. **Menghilangkan *false positive* sawah/tambak & kepadatan kota:** Peta lahan sawah baku/LP2B resmi, peta tambak, dan penakar hujan lapangan meningkatkan keakuratan deteksi jauh di atas data tutupan lahan global.
4. **Kepatuhan tata kelola Satu Data & keamanan:** Seluruh dataset instansi dikunci default `visibility=internal`, dicek **CRS**, divalidasi geometrinya, dicatat checksum **SHA-256**, dan tidak pernah dipublikasikan keluar tanpa otorisasi Walidata Pemda.

---

## 3. Ketentuan Teknis Penerimaan Berkas

Agar data dapat langsung masuk ke *pipeline* QA & katalog PostGIS tanpa olah ulang manual yang berisiko mengubah keaslian data:

- **Format vektor yang diterima:** GeoPackage (`.gpkg`, direkomendasikan), Shapefile lengkap (`.shp`, `.shx`, `.dbf`, **wajib `.prj`** dan `.cpg`), atau GeoJSON (`EPSG:4326`).
- **Format raster yang diterima:** GeoTIFF / Cloud-Optimized GeoTIFF (`.tif`) dengan nilai `NoData` yang jelas.
- **Format tabular yang diterima:** CSV (`UTF-8`) atau Excel (`.xlsx`) dengan nama kolom konsisten di baris pertama.
- **Wajib memiliki Sistem Koordinat (CRS):** Berkas spasial tanpa `.prj` atau metadata CRS **otomatis ditolak oleh QA sistem**.
- **Wajib disertai metadata ringkas sumber:** Nama instansi penyedia, tahun/versi rilis, cakupan wilayah/tanggal, serta keterangan batasan penggunaan/klasifikasi keterbukaan (`internal Pemda` vs `publik`).

---

## 4. Daftar Permintaan Data — Tahap 1: Wajib untuk Production Operasional (`MVP / v1`)

Data pada kelompok ini merupakan **prasyarat utama** untuk peluncuran operasional resmi Pemda:

| Kode | Nama Dataset | Instansi Sumber Utama | Format & Spesifikasi Minimum | Kegunaan Langsung di Platform | Status |
|---|---|---|---|---|---|
| **D-01** | **Batas Administrasi Resmi** (Kab/Kota, Kecamatan, **Desa/Kelurahan**) | Pemda (Bappeda / Bagian Tapem), **BIG (Ina-Geoportal)**, BPS | `.gpkg` / `.shp` (+`.prj`), poligon bersih tanpa *gap/overlap*, memuat **kode wilayah resmi (Kemendagri/BPS)** dan nama kecamatan/desa | Menggantikan batas prototype HDX; dasar AOI deteksi, filter wilayah, dan agregasi paparan/peringkat desa | `[ ]` |
| **D-02** | **Batas DAS & Sub-DAS Resmi** *(termasuk DAS lokal yang melintasi daerah)* | **KLHK (BPDAS / Geoportal SIGAP)**, **BBWS** | `.gpkg` / `.shp` (+`.prj`), poligon berhierarki DAS → Sub-DAS lengkap dari hulu ke muara | Menggantikan HydroBASINS global; pengelompokan curah hujan hulu vs zona waduk vs hilir | `[ ]` |
| **D-03** | **DEM Resolusi Menengah/Tinggi** untuk kawasan & DAS | **BIG (DEMNAS ±8 m)** untuk wilayah administrasi + **DTM/LiDAR** bila ada | GeoTIFF/COG + metadata datum vertikal (EGM2008 / geoid resmi) | Menggantikan DEM global 30 m di dataran datar, mengaktifkan **Terrain 3D akurat**, slope, & menghitung **HAND internal** (pengganti MERIT Hydro non-komersial) | `[ ]` |
| **D-09** | **Jaringan Sungai, Saluran Irigasi Utama, & Waduk/Situ Resmi** | **BIG (Peta RBI)**, **BBWS**, Dinas PUPR/SDA, Pengelola Irigasi/Waduk | Garis & poligon (`.gpkg`/`.shp`), nama sungai/saluran, orde/hierarki aliran | Menggantikan/melengkapi OSM; rujukan jarak sungai (E3) dan conditioning aliran untuk perhitungan HAND | `[ ]` |
| **D-10** | **Arsip Kejadian Banjir & Genangan Historis** *(Minimal 3–5 tahun terakhir)* | **BPBD Daerah**, BNPB (DIBI), Kecamatan/Desa | CSV / Excel / GeoJSON sesuai **Lampiran A** (wajib: tanggal, ketepatan lokasi/titik/desa, sumber laporan) + dokumentasi bila ada | **Kunci bukti E2:** memvalidasi titik rawan satelit hingga status `Terkonfirmasi` dan mengisi modul Riwayat Banjir | `[ ]` |
| **D-12** | **Data Penakar Hujan Lapangan** (Harian / Per Jam) | **BMKG**, **BBWS**, Pengelola Waduk, Dinas SDA | CSV / Excel + tabel koordinat stasiun & zona waktu sesuai **Lampiran B** | Kalibrasi dan pembanding langsung terhadap estimasi curah hujan satelit (CHIRPS ±5,5 km & IMERG ±10 km) | `[ ]` |

> **Catatan data satelit & iklim (disiapkan Tim Teknis Platform):** `D-04` (CHIRPS harian), `D-05` (IMERG 30 menit), `D-06` (Sentinel-1 GRD 10 m), `D-07` (JRC Surface Water), dan `D-08` (WorldCover/Dynamic World) diambil dari koleksi Google Earth Engine (GEE). Untuk **otomasi terjadwal harian di server production**, dibutuhkan **Akun Google Cloud (GEE Service Account) + Bucket GCS** milik proyek/instansi.

---

## 5. Daftar Permintaan Data — Tahap 2: Pengayaan Monitoring, Konteks Lahan & Paparan (`Should`)

Data berikut meningkatkan akurasi operasional BPBD, Bappeda, dan Dinas PUPR secara signifikan:

| Kode | Nama Dataset | Instansi Sumber Utama | Format & Spesifikasi Minimum | Kegunaan Langsung di Platform | Status |
|---|---|---|---|---|---|
| **D-11** | **Observasi Tinggi Muka Air (TMA) Sungai & Operasi/Outflow Waduk** | **BBWS**, Pengelola Waduk/Bendung, Dinas PUPR/SDA | CSV / JSON API + metadata pos (kode, koordinat, elevasi nol papan, satuan, ambang Siaga resmi) sesuai **Lampiran B** | Menampilkan grafik TMA & status bendung resmi, membaca efek waduk hulu–hilir, serta membuka **skenario 3D Tingkat B (HAND)** | `[ ]` |
| **D-14** | **Peta Lahan Pertanian Pangan Berkelanjutan (LP2B) / Lahan Baku Sawah** | **Dinas Pertanian**, Bappeda, **Kementan / BIG** | Poligon (`.gpkg` / `.shp` + `.prj`) | Memisahkan genangan irigasi sawah jauh lebih presisi dibanding tutupan lahan global | `[ ]` |
| **D-15** | **Peta Tambak / Kawasan Pesisir / Rawa / Gambut** *(sesuai karakter daerah)* | **KKP / Dinas Kelautan**, KLHK, BIG | Poligon (`.gpkg` / `.shp` + `.prj`) | Masking permanen area berair musiman/pesisir agar tidak menjadi *false positive* banjir | `[ ]` |
| **D-16** | **Tapak Bangunan Resmi (*Building Footprints*)** | **Dinas PUPR / ATR-BPN (RDTR) / Bapenda (PBB) Pemda** | Poligon (`.gpkg` / `.shp`) — opsional atribut fungsi/jumlah lantai | Menggantikan/melengkapi Google Open Buildings v3 untuk akurasi jumlah aset & ekstrusi 3D | `[ ]` |
| **D-17** | **Data Jumlah Penduduk per Desa / Kelurahan / RW** | **BPS Daerah** (Kecamatan/Desa Dalam Angka), **Dukcapil** | CSV / Excel ber-kode wilayah resmi (desa/kelurahan) | Pembanding resmi terhadap estimasi grid WorldPop 100 m pada perhitungan paparan penduduk | `[ ]` |
| **D-18** | **Fasilitas Kritis & Titik Pengungsian Resmi** | **BPBD**, Dinkes (RS/Puskesmas), Disdik (Sekolah), Dinas Sosial | Titik koordinat WGS 84 (`.gpkg`/CSV lat-lon) + jenis & kapasitas fasilitas | Menggantikan/melengkapi OSM pada perhitungan dampak dan peta prioritas evakuasi | `[ ]` |
| **D-19** | **Jaringan Jalan Resmi & Kelas Jalan** | **Dinas PUPR/BM**, BIG (RBI) | Garis (`.gpkg`/`.shp`), nama ruas, status jalan (Nasional/Provinsi/Kabupaten/Desa) | Mengidentifikasi ruas jalan berisiko terputus pada titik rawan genangan | `[ ]` |
| **D-26** | **Indikator Kerentanan Sosial-Ekonomi per Desa/Kelurahan** | **BPS**, Bappeda, Dinas Sosial | CSV / Excel ber-kode desa (mis. kelompok rentan, kemiskinan, kepadatan) | Mengisi komponen *vulnerability* pada indeks risiko desa agar tidak hanya memakai *hazard* & *exposure* | `[ ]` |

---

## 6. Daftar Permintaan Data — Tahap 3: Gerbang Simulasi Hidraulika, Forecasting & Peringatan Dini (`Phase 5 — Opsional`)

Fitur prediksi **kedalaman genangan (cm/m)**, **waktu tiba air (*lead time*)**, **simulasi skenario tanggul/pompa (3D Tingkat C)**, dan **alur peringatan dini resmi** **hanya boleh diaktifkan** bila Pemda/mitra menyediakan prasyarat teknis berikut:

| Kode | Nama Dataset / Dokumen | Instansi Pemilik Data | Prasyarat untuk Fitur Lanjutan | Status |
|---|---|---|---|---|
| **D-20** | **Data Debit & Lengkung Debit (*Rating Curve*)** pos hidrometri | BBWS, Pengelola Waduk | Kalibrasi & validasi model hidrologi (mis. HEC-HMS) | `[ ]` |
| **D-21** | **Geometri & Penampang Sungai (*Cross-Section*), Tanggul, Pintu Air** | BBWS / konsultan survei sungai | Input wajib model hidraulika 2D (mis. HEC-RAS 2D) | `[ ]` |
| **D-22** | **Jaringan Drainase & Saluran Irigasi Detail Perkotaan/Permukiman** | Dinas PUPR / SDA Pemda | Pemodelan genangan lokal akibat drainase tersumbat / hujan lokal | `[ ]` |
| **D-23** | **DEM Detail / DTM Perkotaan (LiDAR / Foto Udara resolusi sangat tinggi)** | BIG / Pemda / survei drone LiDAR | Syarat akurasi perhitungan kedalaman genangan (**3D Tingkat C**) di lahan datar | `[ ]` |
| **D-24** | **Aturan Operasi Waduk / Pintu Air (*SOP / Rule Curve*)** | Pengelola Waduk / BBWS | Simulasi skenario pelepasan debit waduk & dampak ke hilir | `[ ]` |
| **D-25** | **Data Pasang Surut Pesisir** *(khusus daerah pesisir/muara)* | **BIG / Pushidrosal** | Syarat batas hilir (*downstream boundary*) model hidraulika & genangan rob | `[ ]` |
| **D-27** | **Inventaris Sistem Peringatan Eksisting & SOP Otorisasi Resmi** | **BPBD, BBWS, BMKG** | Menghindari duplikasi sistem & menetapkan pejabat berwenang pemberi persetujuan peringatan | `[ ]` |

---

## Lampiran A — Templat Import Kejadian Banjir (`D-10`)

Dapat disiapkan dalam format **CSV (`UTF-8`)** atau **Excel (`.xlsx`)**. Kolom berikut disesuaikan persis dengan skema validasi backend platform (`/api/v1/flood-events` dan [DATA_REQUIREMENTS.md §5.1](../DATA_REQUIREMENTS.md)):

| Nama Kolom | Wajib | Nilai yang Diperbolehkan / Format | Keterangan & Aturan Kejujuran Data |
|---|---|---|---|
| `title` | **Ya** | Teks (3–240 karakter) | Judul singkat kejadian, mis. `"Banjir Luapan Citarum Desa Karangligar"` |
| `event_start` | **Ya** | ISO 8601 (`YYYY-MM-DD` atau `YYYY-MM-DDTHH:MM:SS+07:00`) | Bila jam tidak tercatat, isi tanggal saja dan set `time_precision=date` |
| `event_end` | Tidak | ISO 8601 | Tanggal/jam surut bila tercatat |
| `time_precision` | **Ya** | `exact` \| `date` \| `month` | Ketepatan waktu catatan |
| `latitude` & `longitude` | Salah satu\* | Desimal WGS 84 (`-11.5..6.5`, `95.0..141.0`) | Titik koordinat lokasi genangan bila ada |
| `desa_code` / `nama_desa` | Salah satu\* | Kode resmi BPS/Kemendagri atau nama kecamatan + desa | \*Jika tidak ada titik koordinat, wajib isi kode/nama desa atau poligon WKT |
| `location_precision` | **Ya** | `exact` \| `approximate` \| `street` \| `village` \| `district` \| `regency` | **Penting:** laporan berpresisi `district`/`regency` (seperti rekap DIBI) dicatat di tingkat wilayah, **tidak** otomatis menaikkan status poligon titik rawan lokal menjadi `confirmed` |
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

## Lampiran B — Format Pos Muka Air, Waduk, & Penakar Hujan (`D-11` & `D-12`)

### 1. Tabel Metadata Pos (Satu Baris per Stasiun/Pos)
Wajib diserahkan sekali agar sistem dapat memetakan pos dengan benar:
- `station_code`: Kode unik resmi pos (dari BBWS/BMKG/PJT/Pemda)
- `station_name`: Nama resmi pos / bendung / waduk / stasiun hujan
- `station_type`: `river_gauge` (TMA sungai) \| `reservoir` (waduk/bendung) \| `rain_gauge` (penakar hujan)
- `river_or_basin`: Nama sungai / sub-DAS lokasi pos
- `latitude`, `longitude`: Koordinat WGS 84 (`EPSG:4326`)
- `zero_datum_m` & `datum_name`: Elevasi nol papan duga (*jika tersedia*, mis. m+DPL / PP / LWS)
- `units`: Satuan pembacaan (mis. `cm`, `m`, `m3/s`, `mm`)
- `timezone`: `Asia/Jakarta` (WIB) / `Asia/Makassar` (WITA) / `Asia/Jayapura` (WIT)
- `thresholds_official`: Ambang batas resmi (**Normal / Siaga III / Siaga II / Siaga I**) beserta nomor dokumen/SK penetapnya *(kosongkan bila belum ada ketetapan resmi)*

### 2. Tabel Seri Waktu Observasi
- Kolom minimal: `station_code`, `observed_at` (ISO 8601 lengkap dengan zona waktu, mis. `2024-03-14T07:00:00+07:00`), `value`, `unit`, `quality_flag` (`valid` / `missing` / `suspect`).
- **Penting:** Data kosong/sensor mati harus ditulis kosong (`NULL` / `NA`) atau ditandai `missing` — **jangan pernah diisi angka `0`**, karena `0 mm` hujan atau `0 cm` muka air memiliki arti fisik berbeda dengan data hilang.

---

## Lampiran C — Pembagian Peran Pengumpulan Data *(Panduan Rapat Koordinasi)*

| Jalur Koordinasi | Pihak yang Mengurus | Data yang Dikejar |
|---|---|---|
| **Internal OPD Pemda** | **BPBD, Bappeda, Dinas PUPR, Diskominfo (Walidata), Dinas Pertanian, Dukcapil/BPS** | `D-01` batas desa Pemda, `D-10` arsip kejadian BPBD, `D-14` peta LP2B/sawah, `D-16` tapak bangunan/RDTR, `D-17/26` penduduk & sosial-ekonomi, `D-18/19` faskes/evakuasi/jalan, `D-22` drainase lokal |
| **Instansi Vertikal Pusat/Daerah** *(Surat Permohonan Pemda + Tim Teknis)* | **BIG**, **KLHK/BPDAS**, **BBWS**, **Pengelola Waduk**, **BMKG** | `D-01/D-03/D-09` batas resmi RBI & DEMNAS BIG, `D-02` batas DAS KLHK/BBWS, `D-11/D-20/D-21/D-24` TMA, debit, penampang sungai & operasi waduk BBWS, `D-12/D-27` penakar hujan BMKG & inventaris sistem eksisting, `D-25` pasang surut BIG/Pushidrosal |
| **Tim Teknis Platform** | Tim pengembang / integrator | `D-04/D-05/D-06/D-07/D-08/D-13` (CHIRPS, IMERG, Sentinel-1, JRC GSW, WorldCover, Sentinel-2 via GEE), perhitungan HAND internal dari DEMNAS (`D-03`), QA geometri/CRS, dan import terkontrol ke PostGIS |
