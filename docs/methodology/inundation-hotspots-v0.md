# Metodologi Pemetaan & Klasifikasi Titik Rawan Genangan (`inundation-hotspots-v0`)

| Atribut | Nilai |
|---|---|
| **Kode Metodologi** | `inundation_hotspots` |
| **Versi Aktif** | `v1-candidate` *(meningkat dari `v0-prototype` 20 m 3 tahun ke arsip penuh 10 m 2017–2025 Dual-Pol terkalibrasi)* |
| **Status Validasi** | `unvalidated` *(jujur ditahan di `v1-candidate` karena ketiga target `v1-validated` PRD v1.1 §9.2 belum seluruhnya terpenuhi)* |
| **Wilayah Pilot** | Kabupaten Karawang (`EPSG:32748`, MMU adaptif `1.500 m²` permukiman / `10.000 m²` sawah) |
| **Rujukan Keputusan** | `ADR-025`, `ADR-028`, `ADR-029`, `ADR-031`, `ADR-033`, `ADR-035`, `ADR-038`, `ADR-039` |
| **Implementasi** | `services/api/app/geoprocessing/gee/hotspot_vectorize.py`, `scripts/data/run_local_n5_v1.py`, `scripts/data/calibrate_n5_thresholds.py`, `notebooks/05_hotspot_polygons.ipynb`, `services/api/app/modules/hotspots/classifier.py` |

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

Aturan penentuan kelas bukti titik rawan (`evidence_class`, selaras `classifier.py`):

| `evidence_class` | Kondisi Bukti | Label UI (Bahasa Indonesia) |
|---|---|---|
| `confirmed` | **E1 + E2 presisi terverifikasi** (atau dikonfirmasi melalui review analis berdasar bukti lapangan) | **Terkonfirmasi (E1 + E2 / Verifikasi Analis)** |
| `satellite_indicated` | **E1** saja (atau **E1 + E3**) tanpa E2 presisi terverifikasi | **Terindikasi Satelit (E1, Belum Terverifikasi)** |
| `reported` | **E2** saja tanpa deteksi E1 (mis. genangan urban cepat surut) | **Dilaporkan (E2)** |
| `topographic_potential` | **E3** saja (opsional, tidak digabung dengan E1/E2) | **Potensi Topografis (E3 saja)** |

### 3.1. Aturan Pencocokan Spasial E1–E2 (Normatif — `classifier.py`)

| `location_precision` (E2) | Radius / Mekanisme Tautan | Promosi Otomatis ke `confirmed` |
|---|---|---|
| `exact` / `street` | Buffer spasial `<= 100 m` (`EPSG:32748`) | **Ya**, bila `verification_status == 'verified'` |
| `approximate` | Buffer spasial `<= 250 m` (`EPSG:32748`) | **Ya**, bila `verification_status == 'verified'` |
| `village` | Tautan konteks tingkat desa (`admin_area_id`) | **Tidak** (mencegah promosi massal seluruh poligon desa) |
| `district` / `regency` | Tidak ditautkan ke poligon hotspot individual | **Tidak** |
| *(status `rejected`)* | Tidak ditautkan | **Tidak** |

> **Status awal:** Poligon keluaran otomatis N5 sebelum ada E2 presisi terverifikasi berstatus `evidence_class = 'satellite_indicated'` dan `review_status = 'unreviewed'`.

---

## 4. Penandaan Konteks Lahan Dominan (`land_context`)

Untuk mencegah sawah irigasi dan tambak tercampur secara menyesatkan dengan permukiman (diperkaya poligon resmi RTRW 2025 `D-14`/`D-15` pada `land_enrichment.py`):

1. `settlement` — apabila `frac_settlement >= 0.25` (prioritas tinjauan tinggi karena menyentuh permukiman/infrastruktur).
2. `cropland` — apabila `frac_cropland >= 0.50` dan tidak dominan permukiman (indikasi genangan pada sawah/KP2B; difilter terpisah dari tampilan default).
3. `aquaculture` — apabila `frac_aquaculture >= 0.30` (tambak/pergaraman pesisir utara yang perlu ditinjau ekstra hati-hati).
4. `mixed` — campuran permukiman dengan tutupan lahan lain (`0.05 <= frac_settlement < 0.25` atau kombinasi campuran).
5. `other` — tutupan lahan lain di luar kategori di atas.

---

## 5. Alur Tinjauan Analis (*Human-in-the-Loop* — `review_status`)

Seluruh enum dan transisi pada aplikasi dikunci oleh state machine di `classifier.py` (selaras PRD v1.1 FR-16):
- `unreviewed` — keluaran otomatis N5, belum ditinjau.
- `under_review` — sedang dalam pemeriksaan analis/koordinasi lapangan BPBD.
- `confirmed` — dikonfirmasi oleh peran `analyst` / `operator` / `admin` dengan alasan wajib & sumber rujukan (menaikkan `evidence_class` menjadi `confirmed`).
- `rejected` — ditandai *false positive* (mis. genangan tanam padi rutin atau tambak); tetap tersimpan untuk jejak audit (`audit_logs` & `inundation_hotspot_reviews`), dikeluarkan dari daftar aktif default.

> Seluruh hasil review dan catatan analis dilindungi kebijakan preservasi **`manual_override`** (ADR-038) agar tidak tertimpa saat impor ulang.

---

## 6. Keterbatasan & Larangan Interpretasi (`unvalidated`)

1. **Bukan peta resmi rawan banjir BPBD/BNPB:** Seluruh keluaran bertanda `v0-prototype` / `unvalidated` dan tidak boleh digunakan sebagai dasar tunggal peringatan dini atau penetapan tata ruang resmi.
2. **Bias terhadap area terbuka:** Poligon kandidat lebih mudah terbentuk di lahan terbuka, pinggiran permukiman, dan persawahan dibandingkan gang sempit di pusat kota padat.
3. **Paparan bangunan & penduduk adalah perkiraan non-resmi:** Hitungan bangunan (`Google Open Buildings v3`) dan penduduk (`WorldPop 100 m`) yang beririsan poligon kandidat **bukan** angka korban terdampak aktual dan tidak setara dengan data resmi BPS/Dinas Sosial.
4. **Ketergantungan ambang v0:** Nilai `min_detections=3`, `min_frequency=0.05`, dan `MMU=5.000 m²` adalah tebakan awal rekayasa yang harus dikalibrasi ulang menggunakan `notebooks/07_qc_leafmap.ipynb` dan data kejadian lapangan.

---

## 7. Kalibrasi Lokal Arsip Penuh 10 m (`2017–2025`) & Evaluasi Kuantitatif BPBD D-10 (`v1-candidate`)

Pada peningkatan ke arsip penuh **Sentinel-1 Dual-Pol `VV+VH` 10 m (`2017–2025`, `1.123` scene)** yang digabungkan dengan **FABDEM 30 m Bare-Earth DTM**, **Jaringan Sungai/Saluran Resmi RBI + DPUPR (`D-09`)**, **Masker Tambak & KP2B RTRW 2025 (`D-14/15`)**, serta **309 Poligon Desa Resmi (`D-01`)**, dilakukan kalibrasi sensitivitas lokal 7 skenario (`scripts/data/calibrate_n5_thresholds.py`, tersimpan pada `data/inbox/fip_n5_hotspots_v1/calibration_report.json`) dengan aturan ketat **tanpa memperlebar buffer evaluasi Recall (`≤ 100 m` untuk titik `exact`/`street`, `≤ 250 m` untuk `approximate`)**.

### 7.1. Temuan Diagnostik Fisika SAR & Tata Ruang Karawang
1. **Ambang seragam `0,05` terbalik secara fisika:** Pada grid 10 m, distribusi `freq_ratio` pada permukiman jauh lebih rendah (p50 `0,0072`, p95 `0,0399`) dibanding sawah irigasi PJT II (p50 `0,0394`, p95 `0,0685`), sehingga ambang tunggal `0,05` menghapus >95% piksel permukiman (`Recall = 21,2%`) sambil meloloskan `3.678` poligon sawah (`29.136 ha`).
2. **`builtup_rtrw` RTRW 2025 adalah rencana pola ruang 20 tahun, bukan tutupan fisik:** Audit piksel menunjukkan **`75,5%` (`489.753` piksel)** anomali air di dalam poligon `builtup_rtrw` saat ini secara fisik masih berupa **sawah aktif** (`ESA WorldCover = cropland`, terutama di koridor rencana industri Klari, Ciampel, Tirtamulya, Cikampek). Oleh sebab itu, RTRW 2025 digunakan untuk **eksklusi keras tambak (`aquaculture`)** dan **penguatan sawah `cropland_kp2b`**, sementara tutupan fisik permukiman tetap mengacu pada **ESA WorldCover 10 m** (bukan ditimpa `builtup_rtrw`).
3. **Korelasi kuat banjir Karawang dengan sungai & cincin peri-urban:** **`32 dari 33` (`97,0%`)** titik survei GPS presisi BPBD berjarak `≤ 175 m` dari sungai/saluran resmi RBI/DPUPR (`HAND ≤ 3,7 m`), dan sinyal genangan radar paling jelas muncul pada **cincin peri-urban `100 m` di tepi permukiman** serta **bantaran sungai rendah** (seperti Karangligar, Srijaya, Tambaksumur, Langensari, Bayur Kidul/Lor, Sumurgede, Sukajaya, Pusakajaya Utara).
4. **Batas atas fisik C-band SAR pada permukiman padat:** **`11 dari 33` (`33,3%`)** titik GPS presisi BPBD tidak memiliki satu pun piksel anomali SAR `det ≥ 3, freq ≥ 0,01` dalam radius `100 m` akibat *double-bounce* atap/dinding bangunan padat dan genangan drainase cepat surut di antara interval lintasan 12 hari Sentinel-1.

### 7.2. Parameter Terkalibrasi Aktif (`04_corridor_peri100_riv120_c0.025_1ha`)

| Parameter Kalibrasi N5 (10 m Dual-Pol) | Nilai Aktif | Peran Fisik |
|---|---|---|
| `min_detections` / `min_detections_cropland` | `4` / `10` akuisisi | Saringan derau acak pada 9 tahun arsip (`median 686` observasi/piksel) |
| `min_freq_settlement` / `min_freq_other` | `0,012` / `0,018` | Sensitivitas tinggi pada tepi permukiman & sempadan/jalan terbuka |
| `min_freq_cropland` (koridor peri-urban `100 m`, `HAND ≤ 3,5 m`, sungai `≤ 200 m`) | `0,025` | Menangkap genangan tepi desa & pertemuan sungai (termasuk Karangligar) |
| `min_freq_cropland_river` (`HAND ≤ 2,0 m`, sungai `≤ 120 m`) | `0,070` | Menangkap banjir bantaran ekstrem (mis. Pusakajaya Utara) |
| `min_freq_cropland_midfield` (sawah tengah hamparan) | `0,100` | Menekan genangan irigasi rutin PJT II jauh dari desa & sungai |
| `MMU` adaptif (`mmu_settlement_m2` / `mmu_cropland_m2`) | `1.500 m²` / `10.000 m²` | Sesuai PRD v1.1 §FR-16 & ADR-039 |
| `exclude_rtrw_aquaculture` & `simplify_tolerance_m` | `True` & `5,0 m` (`EPSG:32748`) | Bebas poligon tambak RTRW; ukuran GeoJSON turun `71,9 MB → 15,15 MB` |

### 7.3. Ringkasan Hasil Validasi Kuantitatif (BPBD D-10 + 309 Poligon Desa D-01)

| Konfigurasi | Poligon | `Sett/Mix` (Kab.) | `Crop` (Kab.) | Total Luas (ha) | Recall (`33` GPS, `≤100m`) | Precision (`Sett/Mix`) | F1-Score | Cropland FPR | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Baseline seragam `0,05` (evaluasi centroid lama) | 3.863 | 63 | 3.678 | 29.136,0 | 21,2% (`7/33`) | 19,1% | 20,1% | 78,5% | `v1-candidate` |
| Baseline seragam `0,05` (evaluasi poligon desa resmi) | 3.863 | 39 | 3.157 | 29.136,0 | 21,2% (`7/33`) | 43,6% | 28,5% | 58,7% | `v1-candidate` |
| **Aktif Terkalibrasi (`04_corridor_peri100_riv120_c0.025_1ha`)** | **2.721** | **335** | **2.006** | **10.502,6** | **33,3% (`11/33`)** | **40,9%** | **36,7%** | **59,1%** | **`v1-candidate`** |
| Kontrol temporal `2023–2025` (sepadan rentang BPBD) | 3.044 | 154 | 2.619 | 15.222,3 | 33,3% (`11/33`) | 32,5% | 32,9% | 58,2% | `v1-candidate` |

### 7.4. Mengapa Status Tetap `v1-candidate` (`unvalidated`) & Syarat Menuju `v1-validated`
Sesuai prinsip kejujuran ilmiah PRD v1.1 §9.2, metodologi **belum dinaikkan ke `v1-validated`** karena target `Recall ≥ 70%`, `Precision ≥ 65%`, dan `Cropland FPR ≤ 15%` belum seluruhnya terpenuhi secara empiris. Dua penghambat utama yang terukur langsung dari data:
1. **Kesenjangan cakupan arsip BPBD D-10:** Katalog kejadian resmi saat ini hanya mencakup `112` dari `309` desa (`36,2%`) untuk tahun `2023–2025` tanpa arsip banjir besar **`2017–2022`** (termasuk banjir besar Februari 2020 & 2021), sehingga anomali nyata tahun 2017–2022 maupun genangan lokal non-darurat tercatat sebagai *uncorroborated*.
2. **Keterbatasan fisik radar C-band di perkotaan padat:** `11/33` titik survei berada pada *urban blind spot* SAR sehingga tidak dapat dideteksi dari E1 saja dan wajib diseimbangkan dengan kelas bukti `reported` (E2 terverifikasi) serta pemodelan hidrodinamika 2D (Tingkat C SFINCS/HEC-RAS 2D) dan verifikasi lapangan analis.

Langkah lanjut untuk mencapai `v1-validated`:
- Melengkapi arsip kejadian banjir resmi **BPBD Kabupaten Karawang tahun `2017–2022`** beserta koordinat lapangan presisi (`exact`/`street`).
- Melaksanakan peninjauan analis (*human-in-the-loop*) pada poligon prioritas permukiman/campuran (`review_status = confirmed / rejected`).
- Mengganti lapisan paparan non-resmi (`Open Buildings v3`, `WorldPop 2020`, faskes/sekolah OSM) dengan data resmi Pemkab/BPS/Dinkes/Disdik.
