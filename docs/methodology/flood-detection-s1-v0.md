# Metodologi Deteksi Anomali Genangan Sentinel-1 (`flood-detection-s1-v0`)

| Atribut | Nilai |
|---|---|
| **Kode Metodologi** | `s1_flood_detection` |
| **Versi** | `v0-prototype` |
| **Status Validasi** | `unvalidated` |
| **Wilayah Pilot** | Wilayah Deteksi Kabupaten Karawang (batas admin + buffer 3 km, `EPSG:32748`, grid 20 m) |
| **Periode Arsip** | Baseline musiman: `2017-01-01` s.d. `2023-12-17` · Jendela deteksi 3 tahun: `2023-12-17` s.d. `2026-12-16` |
| **Rujukan Keputusan** | `ADR-025`, `ADR-028`, `ADR-033`, `ADR-035` |
| **Implementasi** | `notebooks/04_s1_archive.ipynb`, `services/api/app/geoprocessing/gee/sentinel1.py` |

---

## 1. Tujuan & Prinsip Desain

Metodologi ini mengekstrak arsip **indikasi anomali air permukaan terbuka** berbasis citra radar **Sentinel-1 SAR (C-band, mode IW, polarisasi VV)** selama 3 tahun terakhir sebagai **bukti E1 (indikasi satelit)** untuk pemetaan titik rawan genangan.

Radar SAR menembus tutupan awan tropis saat musim hujan sehingga jauh lebih konsisten dibandingkan citra optik. Namun karena Kabupaten Karawang didominasi **sawah beririgasi teknis** dan **tambak pesisir**, deteksi ambang backscatter tunggal sangat rentan *false positive*. Oleh karena itu `v0-prototype` menerapkan **baseline musiman per *relative orbit*** serta **masking & penandaan konteks tutupan lahan** (`ADR-025`).

---

## 2. Sumber Data & Lisensi

| Dataset | Koleksi GEE | Resolusi Asli | Peran | Lisensi |
|---|---|---|---|---|
| **Sentinel-1 GRD (PD-07)** | `COPERNICUS/S1_GRD` (`IW`, `VV`, `10 m`) | 10 m (ekspor 20 m) | Sinyal backscatter radar utama | Copernicus Open |
| **ESA WorldCover (PD-06)** | `ESA/WorldCover/v200` (`Map`, 2021) | 10 m | Konteks permukiman (`50`), sawah (`40`), air (`80`), mangrove (`95`) | CC BY 4.0 |
| **JRC Global Surface Water (PD-06)** | `JRC/GSW1_4/GlobalSurfaceWater` | 30 m | Masker badan air permanen (`occurrence`) & tambak musiman (`seasonality`) | CC BY 4.0 |
| **Copernicus DEM GLO-30** | `COPERNICUS/DEM/GLO30` | 30 m | Masker lereng curam (`>= 15°`) pencegah bayangan radar di selatan Karawang | Copernicus Open |

---

## 3. Alur & Aturan Deteksi (`v0-prototype`)

### 3.1. Masker Pengganggu & Konteks Lahan (PD-06)

Sebelum analisis radar, dibentuk masker eksklusi (`water_exclude_mask_20m_32748.tif`) dan raster konteks lahan (`land_context_20m_32748.tif`) pada grid 20 m `EPSG:32748`:

1. **Air permanen (dikecualikan):** `JRC occurrence >= 75%` **ATAU** `WorldCover == 80`.
2. **Tambak/perairan pesisir musiman (dikecualikan):** `JRC seasonality >= 6 bulan/tahun` **ATAU** `WorldCover == 95` (mangrove/pesisir pasang surut).
3. **Lereng curam (dikecualikan):** `slope GLO-30 >= 15°` untuk mencegah *radar shadow* pada perbukitan selatan Karawang terbaca sebagai air.
4. **Sawah & permukiman (TIDAK dihapus diam-diam):** Piksel `WorldCover == 40` (sawah/pertanian) dan `WorldCover == 50` (permukiman) **tetap diproses** dan dikodekan secara eksplisit pada `land_context` (`1 = permukiman`, `2 = sawah/pertanian`, `3 = tambak/air permanen`, `4 = lainnya`) agar analis dapat menyaring dan menilai konteks setiap lokasi secara transparan.

### 3.2. Pra-pemrosesan & Baseline Musiman per *Relative Orbit*

1. Filter seluruh akuisisi `COPERNICUS/S1_GRD` beririsan AOI dengan `instrumentMode == "IW"`, `VV` tersedia, `resolution_meters == 10`, dan `relativeOrbitNumber_start` tidak null.
2. Pada setiap citra mentah (masih pada proyeksi UTM 10 m aslinya), terapkan filter *speckle* median melingkar berjari-jari **$r = 30\text{ m}$** untuk menghasilkan $\text{VV}_{\text{filt}}$.
3. Setiap akuisisi diberi label musim monsun Jawa Barat:
   - **Basah (`wet`):** November – April (bulan 11, 12, 1, 2, 3, 4)
   - **Kemarau (`dry`):** Mei – Oktober (bulan 5–10)
4. Kunci grup: `orbit_season = "<relativeOrbitNumber_start>_<season>"`. Pengelompokan per *relative orbit* menjaga geometri sudut datang (*incidence angle*) tetap seragam antara akuisisi dan baseline-nya.
5. Untuk setiap grup `orbit_season`, hitung median baseline multi-tahun $\tilde{\sigma}^0_{\text{base}}(x, y)$ pada periode `2017-01-01` s.d. `2023-12-17` (jatuh balik ke median baseline gabungan bila jumlah citra grup $< 3$).

### 3.3. Kriteria Anomali Piksel per Akuisisi

Pada jendela analisis 3 tahun (`2023-12-17` s.d. `2026-12-16`), sebuah piksel valid (di dalam swath radar dan di luar `exclude_mask`) ditandai sebagai **deteksi anomali genangan** apabila memenuhi **kedua** syarat berikut secara bersamaan:

$$\text{VV}_{\text{filt}}(x, y, t) \le \tilde{\sigma}^0_{\text{base}}(x, y, \text{orbit\_season}) - 2{,}5\text{ dB} \quad \land \quad \text{VV}_{\text{filt}}(x, y, t) \le -15{,}0\text{ dB}$$

Syarat penurunan relatif (`-2.5 dB`) terhadap baseline musiman menekan genangan rutin sawah irigasi pada musim tanam biasa, sedangkan ambang absolut (`<= -15.0 dB`) mencegah penurunan backscatter ringan pada permukaan kering ikut terdeteksi sebagai air.

### 3.4. Agregasi Arsip 3 Tahun

Dari seluruh akuisisi dalam jendela 3 tahun, dihitung 5 raster keluaran pada grid 20 m `EPSG:32748`:

- `s1_obs_count`: jumlah observasi valid $N_{\text{obs}}(x,y)$
- `s1_detect_count`: jumlah deteksi anomali $N_{\text{det}}(x,y)$
- `s1_freq_ratio`: **rasio frekuensi pengamatan deskriptif**
  $$f(x, y) = \frac{N_{\text{det}}(x, y)}{N_{\text{obs}}(x, y)}, \qquad N_{\text{obs}}(x, y) > 0$$
- `s1_first_detected_yyyymmdd` & `s1_last_detected_yyyymmdd`: tanggal deteksi pertama & terakhir (`YYYYMMDD`).

---

## 4. Keterbatasan & Larangan Interpretasi (`unvalidated`)

1. **`freq_ratio` BUKAN probabilitas banjir:** Nilai `0.15` berarti 15% dari jadwal lintas satelit Sentinel-1 dalam 3 tahun terakhir menunjukkan penurunan backscatter ekstrem di piksel tersebut — **bukan** peluang 15% terjadinya banjir per tahun atau periode ulang hidrologi.
2. **Jeda lintas satelit (~6–12 hari):** Banjir bandang atau genangan urban singkat (< 1 hari) yang surut sebelum satelit melintas **tidak akan terekam** (*false negative*).
3. **Kawasan permukiman padat & *double-bounce*:** Di area bangunan rapat, refleksi *double-bounce* dinding-air dan bayangan bangunan justru dapat menaikkan backscatter VV, sehingga genangan dangkal di jalan sempit/permukiman padat sering tidak terdeteksi oleh VV saja.
4. **Sawah irigasi & pengolahan lahan:** Perubahan jadwal tanam/penggenangan sawah di luar pola median 2017–2023 masih dapat memicu anomali. Gunakan atribut `land_context` / `frac_cropland` saat menafsirkan hasil.
5. **Tidak mengukur kedalaman air:** Sinyal SAR hanya mendeteksi indikasi keberadaan permukaan air datar, bukan kedalaman genangan (cm/m).

---

## 5. Rencana Peningkatan ke `v1-validated`

- Evaluasi sensitivitas ambang (`anomaly_drop_db`, `absolute_water_max_db`) dan penambahan rasio polarisasi `VH` / *coherence* interferometrik (untuk area urban padat) terhadap **kejadian banjir historis terverifikasi BPBD Karawang** (menghitung precision, recall, F1, dan confusion matrix).
- Integrasi deteksi optik bebas awan (Sentinel-2 MNDWI/NDWI) sebagai penguat silang saat cuaca cerah.
- Penyesuaian masker sawah/tambak dengan peta Lahan Baku Sawah (ATR/BPN) dan peta tutupan lahan resmi daerah.
