# Metodologi Topografi, Indikator Fisik E3 & Terrain 3D (`terrain-v0`)

| Atribut | Nilai |
|---|---|
| **Kode Metodologi** | `terrain_and_hand` |
| **Versi** | `v0-prototype` |
| **Status Validasi** | `unvalidated` |
| **Wilayah Pilot** | Kabupaten Karawang (cakupan hidrologis DAS Citarum + DAS lokal; cakupan deteksi batas Karawang + buffer 3 km) |
| **CRS Metrik Analisis** | `EPSG:32748` (WGS 84 / UTM Zone 48S) |
| **Rujukan Keputusan** | `ADR-014`, `ADR-025`, `ADR-028`, `ADR-030`, `ADR-033`, `ADR-035` |
| **Implementasi** | `notebooks/02_dem_terrain.ipynb`, `services/api/app/geoprocessing/gee/pipelines.py`, `services/api/app/geoprocessing/raster/terrain.py`, `services/tiler/tiler/terrain.py` |

---

## 1. Tujuan & Batasan Cakupan

Metodologi ini menghasilkan indikator kerawanan fisik berbasis topografi (**bukti E3**) dan permukaan elevasi **3D Tingkat A** untuk membantu interpretasi titik rawan genangan di Kabupaten Karawang.

> **Bukan model hidrodinamika:** Indikator E3 **tidak** menghitung kedalaman genangan (meter), kecepatan aliran, ataupun debit limpasan/runoff ($Q$). Indikator ini hanya menunjukkan apakah suatu lokasi berada pada dataran rendah, cekungan lokal, dekat saluran/sungai, atau memiliki ketinggian relatif rendah terhadap jaringan drainase.

---

## 2. Sumber Data & Lisensi

| Dataset | Sumber / Koleksi | Resolusi Asli | Lisensi | Status Resmi |
|---|---|---|---|---|
| **DEM Elevasi (PD-03)** | `COPERNICUS/DEM/GLO30` (ESA / Airbus, datum vertikal EGM2008) | ±30 m | Copernicus DEM License (Free & Open) | Non-resmi nasional (global terbuka) |
| **HAND (PD-04)** | `MERIT/Hydro/v1_0_1` band `hnd` (Yamazaki et al., 2019) | ±90 m (3 arcsec) | **CC-BY-NC 4.0 / ODbL 1.0 (Non-komersial)** | Non-resmi (produk riset global) |
| **Jaringan Sungai (PD-09)** | OpenStreetMap (`waterway` lines via Overpass/Geofabrik) | Skala jalan/sungai OSM | ODbL 1.0 | Non-resmi (`prototype_source=True`) |

Seluruh raster disimpan sebagai **Cloud Optimized GeoTIFF (COG)** pada proyeksi metrik `EPSG:32748` dengan nodata terdeklarasi (`-9999.0` untuk float32; `0` untuk hillshade uint8) dan *overviews* internal untuk penyajian tile cepat oleh TiTiler.

---

## 3. Rumus & Prosedur Pengolahan

### 3.1. Kemiringan Lereng (*Slope*, derajat)

Dihitung pada grid 30 m (`EPSG:32748`) menggunakan operator gradien 3×3 **Horn (1981)** (setara dengan `ee.Terrain.slope` pada proyeksi metrik lokal):

$$\frac{\partial z}{\partial x} = \frac{(z_{NE} + 2z_E + z_{SE}) - (z_{NW} + 2z_W + z_{SW})}{8\,\Delta x}, \qquad \frac{\partial z}{\partial y} = \frac{(z_{SW} + 2z_S + z_{SE}) - (z_{NW} + 2z_N + z_{NE})}{8\,\Delta y}$$

$$\text{slope}^\circ = \arctan\!\left(\sqrt{\left(\frac{\partial z}{\partial x}\right)^2 + \left(\frac{\partial z}{\partial y}\right)^2}\right) \times \frac{180}{\pi}$$

### 3.2. Hillshade (Visualisasi Relief)

Dihitung dengan formulasi **Burrough & McDonnell (1998)** menggunakan sudut azimut matahari $315^\circ$ (barat laut) dan elevasi matahari $45^\circ$, disekalakan ke `uint8` (`0..255`). Hanya digunakan untuk bantuan visual peta 2D/3D, bukan sebagai masukan klasifikasi.

### 3.3. Elevasi Relatif Lokal (*Local Relative Elevation*, 500 m)

Mengukur apakah piksel berada lebih rendah (cekungan lokal / nilai negatif) atau lebih tinggi (punggungan / nilai positif) terhadap rata-rata elevasi di sekitarnya dalam kernel cakram berjari-jari $R = 500\text{ m}$:

$$\Delta z_{\text{lokal}}(x, y) = z(x, y) - \frac{\sum_{(u,v)\in \mathcal{D}_{500}} w(u,v)\,z(u,v)}{\sum_{(u,v)\in \mathcal{D}_{500}} w(u,v)}$$

dengan $w(u,v) \in \{0,1\}$ menandai piksel DEM valid di dalam cakram $R = 500\text{ m}$. Nilai negatif persisten mengindikasikan cekungan topografi lokal yang berpotensi menahan limpasan air.

### 3.4. HAND (*Height Above Nearest Drainage*, 90 m)

Diambil langsung dari `MERIT/Hydro/v1_0_1` band `hnd` dan diekspor pada resolusi aslinya (**90 m**, `EPSG:32748`) tanpa di-upsample semu ke 30 m agar pengguna tidak keliru mengira ketelitian HAND lebih halus dari aslinya.

### 3.5. Jarak ke Sungai / Saluran (`distance_to_river_m`, 30 m)

Dihitung secara eksak pada grid `EPSG:32748` (30 m) terhadap seluruh geometri sungai/saluran aktif (`PD-09`) yang dirasterisasi ke grid DEM menggunakan **Transformasi Jarak Euclidean 2D Eksak (Felzenszwalb & Huttenlocher, 2012)** yang dapat dipisahkan (*separable parabola lower-envelope*):

$$d(x, y) = \sqrt{\min_{(x_0, y_0) \in \mathcal{R}} \left[ ((x - x_0)\,\Delta x)^2 + ((y - y_0)\,\Delta y)^2 \right]}$$

dengan $\mathcal{R}$ adalah himpunan piksel jaringan sungai/saluran (`all_touched=True`). Jarak dinyatakan dalam **meter** pada CRS metrik `EPSG:32748`.

### 3.6. Encoding Terrain-RGB 3D (TiTiler Terrarium, Tingkat A)

Untuk mode 3D interaktif MapLibre GL (`ADR-030` Tingkat A), layanan `services/tiler` mengubah tile COG `dem_glo30_detection_30m_32748.tif` secara *on-the-fly* menjadi PNG lossless format **Terrarium** (`encoding: "terrarium"`):

$$v = \text{clip}(z, -32768, 32767.996) + 32768$$

$$R = \lfloor v / 256 \rfloor, \quad G = \lfloor v \rfloor \bmod 256, \quad B = \lfloor (v - \lfloor v \rfloor) \times 256 \rfloor$$

Dekode ulang oleh GPU MapLibre: $z = (R \times 256 + G + B / 256) - 32768$ (presisi vertikal $\approx 0{,}0039\text{ m}$). Piksel nodata atau tile di luar cakupan DEM diisi datar $0{,}0\text{ m}$ (`rgb(128, 0, 0)`) agar tepi wilayah tidak menimbulkan artefak tebing vertikal.

---

## 4. Keterbatasan Penting (`unvalidated`)

1. **Dataran banjir Karawang sangat datar:** Bagian utara dan tengah Karawang merupakan dataran aluvial pantai dengan elevasi 0–15 m dpl. Kesalahan vertikal GLO-30 (±2–4 m) dan artefak kanopi bangunan/vegetasi (DSM, bukan bare-earth DTM murni) membuat selisih ketinggian skala sentimeter hingga 1 meter tidak tertangkap.
2. **Resolusi HAND ±90 m & sistem irigasi buatan:** MERIT Hydro memodelkan drainase alami global pada ~90 m dan **tidak** memodelkan tanggul, pintu air, pompa, maupun jaringan kanal irigasi teknis Citarum (Saluran Induk Tarum Barat/Utara/Timur) secara rinci.
3. **Kelengkapan jaringan sungai OSM:** `distance_to_river_m` bergantung pada kelengkapan pemetaan `waterway` di OpenStreetMap; saluran drainase perkotaan/tersier yang belum terpetakan dapat menyebabkan nilai jarak tampak lebih besar daripada kenyataan di lapangan.
4. **Lisensi MERIT Hydro:** Bersifat **non-komersial** (`CC-BY-NC 4.0`); apabila platform kelak digunakan secara komersial, HAND harus dihitung ulang dari DEMNAS / LiDAR resmi BIG atau sumber berlisensi terbuka penuh.

---

## 5. Rencana Peningkatan ke `v1-validated`

- Mengganti DEM GLO-30 dengan **DEMNAS** (±8 m) atau **DTM LiDAR** resmi BIG untuk kawasan permukiman dan koridor Citarum.
- Mengganti jaringan sungai OSM dengan **RBI (BIG)** dan skema saluran irigasi/tanggul resmi **BBWS Citarum**.
- Memvalidasi profil elevasi terhadap titik kontrol geodesi / elevasi tanggul dan memisahkan analisis kanal buatan dari drainase alami.
