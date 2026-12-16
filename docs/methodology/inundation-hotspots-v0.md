# Metodologi Pemetaan & Klasifikasi Titik Rawan Genangan (`inundation-hotspots-v0`)

| Atribut | Nilai |
|---|---|
| **Kode Metodologi** | `inundation_hotspots` |
| **Versi** | `v0-prototype` |
| **Status Validasi** | `unvalidated` |
| **Wilayah Pilot** | Kabupaten Karawang (`EPSG:32748`, MMU 5.000 m² / 0,5 ha) |
| **Rujukan Keputusan** | `ADR-025`, `ADR-028`, `ADR-029`, `ADR-031`, `ADR-033`, `ADR-035` |
| **Implementasi** | `notebooks/05_hotspot_polygons.ipynb`, `notebooks/07_qc_leafmap.ipynb`, `services/api/app/geoprocessing/gee/sentinel1.py` |

---

## 1. Tujuan & Prinsip Transparansi Bukti

Metodologi ini membentuk **poligon kandidat titik rawan genangan** dan mengklasifikasikannya berdasarkan **jenis bukti** (**E1 / E2 / E3**) serta **konteks tutupan lahan** (`ADR-025`, `PROTOTYPE_PLAN.md` §1).

Prinsip utama:
- **Setiap titik rawan wajib membawa jejak bukti yang jujur.** Poligon yang baru berasal dari radar satelit tanpa verifikasi laporan/lapangan **tidak boleh** diberi label *"Terkonfirmasi"*.
- **Tidak ada skor risiko komposit buram atau prediksi kedalaman.** Pengguna melihat langsung angka observasi satelit, indikator fisik E3, konteks lahan, dan status tinjauan analis.

---

## 2. Pembentukan Poligon Kandidat dari Arsip Sentinel-1 (N5)

Dari raster arsip `N4` pada grid 20 m (`EPSG:32748`), piksel kandidat dipilih apabila memenuhi seluruh kriteria berikut:

| Parameter `v0-prototype` | Nilai Default | Alasan Teknis |
|---|---|---|
| `min_detections` | `>= 3` kali | Menghindari anomali tunggal sesaat / derau radar acak |
| `min_frequency_ratio` | `>= 0.05` (5%) | Memastikan anomali cukup berulang relatif terhadap jumlah observasi |
| `min_observations` | `>= 10` akuisisi | Menjamin stabilitas penyebut `obs_count` pada tepi lintasan satelit |
| `min_mapping_unit_m2` (MMU) | `>= 5.000 m²` (0,5 ha) | Saringan konektivitas 8-tetangga ($\ge 12$ piksel 20 m) untuk membuang *salt-and-pepper noise* |

Setiap poligon kandidat yang lolos saringan MMU diperkaya secara otomatis pada sisi GEE dan/atau PostGIS dengan atribut berikut:
1. **Ringkasan radar (E1):** `obs_count_mean`, `detect_count_mean`, `detect_count_max`, `freq_ratio_mean`, `first_detected_yyyymmdd`, `last_detected_yyyymmdd`.
2. **Konteks lahan:** `frac_settlement`, `frac_cropland`, `frac_aquaculture`, `frac_other` (dari `land_context_20m_32748.tif`).
3. **Indikator fisik topografi (E3):** `hand_mean_m`, `dem_mean_m`, `slope_mean_deg`, serta pada tahap impor PostGIS (P4) `distance_to_river_m` dan `local_rel_elev_m`.
4. **Cakupan administrasi & paparan estimasi (P4):** relasi kecamatan/desa (`PD-01`), estimasi jumlah bangunan Google Open Buildings v3 (`PD-11`), estimasi penduduk WorldPop (`PD-12`), dan jumlah fasilitas kritis OSM (`PD-10`) yang beririsan — seluruhnya bertanda **perkiraan non-resmi**.

---

## 3. Kerangka 3 Jenis Bukti (E1 / E2 / E3) & Klasifikasi Status

| Kode Bukti | Sumber | Makna |
|---|---|---|
| **E1 — Indikasi Satelit** | Arsip anomali Sentinel-1 (`N4` & `N5`) | Terdapat anomali air permukaan berulang pada citra radar 3 tahun terakhir |
| **E2 — Laporan / Catatan Kejadian** | Laporan historis BPBD / media terverifikasi / input analis (bila tersedia) | Terdapat catatan kejadian genangan/banjir yang diverifikasi manusia |
| **E3 — Indikasi Fisik Topografi** | HAND MERIT rendah, cekungan lokal (`local_rel_elev < 0`), jarak dekat sungai (`PD-09`) | Kondisi fisik mendukung akumulasi air permukaan |

Aturan penentuan kategori awal titik rawan (`hotspot_category` / `evidence_tier`):

| Kategori | Kondisi Bukti | Label UI (Bahasa Indonesia) |
|---|---|---|
| `confirmed` | **E1 + E2** (atau E2 terverifikasi lapangan oleh analis) | **Terkonfirmasi** |
| `satellite_indicated` | **E1** saja (atau **E1 + E3**) tanpa E2 | **Terindikasi Satelit (Belum Terverifikasi)** |
| `reported` | **E2** saja tanpa deteksi E1 (mis. genangan urban cepat surut) | **Tercatat Laporan** |
| `topographic_potential` | **E3** saja (opsional, tidak digabung dengan E1/E2) | **Potensi Topografi** |

> **Penting:** Pada tahap prototype awal sebelum entri kejadian E2 dimasukkan oleh analis, seluruh kandidat dari N5 otomatis berstatus **`satellite_indicated` (*Terindikasi Satelit — Belum Terverifikasi*)** dan `review_status = 'pending'`.

---

## 4. Penandaan Konteks Lahan Dominan (`dominant_land_context`)

Untuk mencegah sawah irigasi tercampur secara menyesatkan dengan permukiman:

1. `settlement` — apabila `frac_settlement >= 0.25` (prioritas tinjauan tinggi karena menyentuh permukiman/infrastruktur).
2. `cropland` — apabila tidak memenuhi syarat `settlement` dan `frac_cropland >= 0.50` (indikasi genangan pada sawah/lahan pertanian; tetap ditampilkan tetapi dapat difilter terpisah di UI).
3. `aquaculture` — apabila `frac_aquaculture >= 0.30` (tepi tambak/pesisir yang perlu ditinjau ekstra hati-hati).
4. `mixed_or_other` — kombinasi tutupan lahan lain.

---

## 5. Alur Tinjauan Analis (*Human-in-the-Loop*)

Pada aplikasi (Tahap P4–P5), setiap poligon kandidat memiliki `review_status`:
- `pending` — keluaran otomatis N5, belum ditinjau.
- `verified` — diverifikasi oleh peran `analyst` / `admin` dengan catatan & sumber rujukan (dapat menaikkan kategori menjadi `confirmed` bila disertai bukti E2).
- `needs_field_check` — ditandai butuh pengecekan lapangan/koordinasi BPBD.
- `dismissed` — ditandai *false positive* (mis. genangan tanam padi rutin atau tambak baru); tetap tersimpan untuk jejak audit (`audit_logs`), tidak muncul di daftar aktif.

---

## 6. Keterbatasan & Larangan Interpretasi (`unvalidated`)

1. **Bukan peta resmi rawan banjir BPBD/BNPB:** Seluruh keluaran bertanda `v0-prototype` / `unvalidated` dan tidak boleh digunakan sebagai dasar tunggal peringatan dini atau penetapan tata ruang resmi.
2. **Bias terhadap area terbuka:** Poligon kandidat lebih mudah terbentuk di lahan terbuka, pinggiran permukiman, dan persawahan dibandingkan gang sempit di pusat kota padat.
3. **Paparan bangunan & penduduk adalah perkiraan non-resmi:** Hitungan bangunan (`Google Open Buildings v3`) dan penduduk (`WorldPop 100 m`) yang beririsan poligon kandidat **bukan** angka korban terdampak aktual dan tidak setara dengan data resmi BPS/Dinas Sosial.
4. **Ketergantungan ambang v0:** Nilai `min_detections=3`, `min_frequency=0.05`, dan `MMU=5.000 m²` adalah tebakan awal rekayasa yang harus dikalibrasi ulang menggunakan `notebooks/07_qc_leafmap.ipynb` dan data kejadian lapangan.

---

## 7. Rencana Peningkatan ke `v1-validated`

- Memasukkan katalog kejadian banjir historis resmi **BPBD Kabupaten Karawang** (per desa/kecamatan & titik lokasi) sebagai lapisan bukti **E2**.
- Melakukan kalibrasi ambang N4–N5 dan mengukur akurasi deteksi silang terhadap kejadian E2 (target: memisahkan *false positive* sawah dengan presisi terukur).
- Mengganti lapisan paparan non-resmi dengan data bangunan/penduduk resmi daerah yang memiliki izin penggunaan yang jelas.
