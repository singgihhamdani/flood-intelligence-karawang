# Dataset Cards — Integrasi Data Resmi Pemda, BIG RBI, RTRW 2025 & BPBD Karawang

Dokumen ini mencatat metadata sumber, cakupan, hasil QA, lisensi, dan keterbatasan untuk 5 paket data lokal (`data/data/`) yang telah diimpor ke PostGIS melalui pipeline manifest ber-checksum SHA-256.

---

## 1. `D-01` — Batas Administrasi Kabupaten Karawang (`karawang-admin-boundaries-pemda`)
- **Sumber:** Pemerintah Kabupaten Karawang — Peta Dasar RTRW (`BATAS_ADMINISTRASI_AR.shp`, Ajudikasi 2015).
- **Cakupan:** `1` Kabupaten, `30` Kecamatan, `309` Desa/Kelurahan (`EPSG:4326`, dimensi `Z` dikonversi ke 2D).
- **Lisensi & Visibilitas:** Internal Pemkab Karawang (`visibility=internal`, `prototype_source=false`).
- **QA & Pemrosesan:** Pembaruan geometri *in-place* berdasarkan kode wilayah agar seluruh foreign key historis terjaga. `297` desa cocok nama langsung, `12` desa cocok deterministik lewat tumpang-tindih spasial *IoU* dalam kecamatan yang sama (`309/309`). Satu poligon `Area Tidak Terdefinisi` (`OBJECTID=4936`, Kec. Pangkalan) digabungkan ke batas kecamatan/kabupaten dan tidak dihitung sebagai entitas desa.

## 2. `D-09` & `D-22` — Jaringan Sungai RBI 25K, Irigasi & Drainase (`karawang-rivers-rbi-dpupr`)
- **Sumber:** BIG Peta RBI 1:25.000 (`Sungai_RBI25K.shp`, `2.761` segmen), DPUPR Kab. Karawang RTRW 2025 (`_LN_SR_SDA_2025`, `2.525` segmen irigasi primer/sekunder/tersier & pengendalian banjir), serta DPUPR & Masterplan Drainase (`_LN_SR_PRASARANALAIN_2025`, `388` segmen drainase primer/sekunder).
- **Cakupan:** `5.674` segmen (`6.004,34 km` pada `EPSG:32748`). Pipa distribusi air minum PDAM (`10.680` segmen) dikecualikan.
- **Lisensi & Visibilitas:** Internal Pemkab Karawang / BIG RBI (`visibility=internal`, `prototype_source=false`).
- **Keterbatasan:** Belum mencakup penampang melintang sungai (*cross-section*) untuk pemodelan hidraulika 2D.

## 3. `D-18` — Fasilitas Penting & Titik Evakuasi Hibrida (`karawang-critical-facilities-hybrid`)
- **Sumber:** Resmi terverifikasi (`65` titik, `verification_status='verified'`): `31` Kantor Pemerintahan (`Kantor_Pemerintahan.shp`), `8` Tempat Evakuasi Bencana BPBD 2020 (GDB RTRW 2025), `6` Gardu Induk PLN, dan `20` simpul transportasi (stasiun, terminal, pelabuhan). Dilengkapi `1.903` titik RS, puskesmas, klinik, sekolah, polisi, dan damkar dari OSM (`verification_status='unverified'`; `25` titik OSM duplikat dalam radius `75 m` dari aset resmi dihapus).
- **Lisensi & Visibilitas:** Internal Pemkab Karawang + ODbL 1.0 pelengkap OSM (`visibility=internal`, `prototype_source=true` hingga faskes Dinkes & sekolah Disdik tersedia resmi).

## 4. `D-14` & `D-15` — Konteks Lahan Resmi RTRW 2025 (`karawang-rtrw2025-land-context`)
- **Sumber:** Basis Data Peta RTRW Kabupaten Karawang 2025 skala 1:50.000 (`_3215_50KB_AR_PR_KABUPATENKARAWANG_2025`).
- **Cakupan:** `93` poligon Tambak/Perikanan Budi Daya & Pergaraman (`8.217,34 ha`), `774` poligon KP2B / Kawasan Tanaman Pangan (`91.456,30 ha`), dan `1.051` poligon Permukiman & Industri (`59.105,62 ha`).
- **Penggunaan:** Memperkaya `land_fractions` dan `land_context` pada seluruh `2.702` titik rawan Sentinel-1 sehingga tambak pesisir utara terklasifikasi jujur sebagai `aquaculture` (`Tambak / Pesisir`) dan sawah resmi KP2B terpisah dari permukiman.

## 5. `D-10` — Arsip Kejadian Banjir Historis BPBD (`karawang-flood-events-bpbd`)
- **Sumber:** BPBD Kabupaten Karawang — `33` titik survei lapangan berkoordinat asli (`Data_Bencana/Titik_Banjir.shp` + kedalaman bersih `Titik_Kejadian_Banjir.shp`) dan `268` catatan rekap kejadian banjir 2023–2025 (`Kejadian_Banjir_Rekap_2023_2025_centroid_desa_tabel.csv`).
- **Aturan Kejujuran Data:**
  - `33` titik survei lapangan: `location_precision='exact'` (buffer E2 ketat `≤ 100 m`), `time_precision='unknown'` karena `Waktu_Lapo` (`2026-07-02`) merupakan waktu pencatatan survei, bukan tanggal kejadian banjir.
  - `265` rekap desa: `location_precision='village'` (menautkan konteks E2 desa tanpa otomatis mengonfirmasi seluruh poligon satelit desa), `time_precision='date'` (2025), `'month'` (2023), atau `'year'` (2024).
  - `3` baris rekap tanpa kecocokan desa (`KARAWANG TIMUR`, `Mujiah`, `Pangasinan`): disimpan jujur pada tingkat kecamatan (`location_precision='district'`).
