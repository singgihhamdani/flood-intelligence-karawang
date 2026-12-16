# REGIONAL ADAPTATION GUIDE — Menerapkan Platform ke Wilayah Lain

| Item | Detail |
|---|---|
| Versi | 0.1 |
| Wilayah acuan | Kabupaten Karawang (pilot) |
| Prinsip | **Kode dapat dipakai ulang; konfigurasi, data, metode, dan validasi harus disesuaikan per wilayah.** |

> Setiap kota/kabupaten memiliki karakteristik banjir, bentang lahan, ketersediaan data, dan kelembagaan yang berbeda. Hasil analisis dan parameter metode dari satu wilayah **tidak boleh** langsung dipakai di wilayah lain tanpa penyesuaian dan validasi ulang.

---

## 1. Yang Dapat Dipakai Ulang Tanpa Perubahan

- Seluruh stack dan arsitektur (Next.js, MapLibre, FastAPI, PostGIS, Celery, TiTiler, object storage).
- Skema database (semua entitas utama memiliki `region_id`).
- Katalog data, job framework, QA, audit, RBAC.
- Komponen UI, sistem status, state *unavailable*, label asal data.
- Kerangka pipeline (DEM, hujan, Sentinel-1, titik rawan, exposure) — **dengan parameter per wilayah**.

## 2. Yang Wajib Disesuaikan

| # | Aspek | Contoh perbedaan | Tempat penyesuaian |
|---|---|---|---|
| 1 | **Tipologi banjir** | Karawang: luapan sungai + operasi waduk. Kota pesisir: rob. Kota padat: drainase perkotaan. Wilayah lereng: banjir bandang | Prioritas fitur, metode, indikator risiko |
| 2 | **Jenis & hierarki wilayah** | Kota (kecamatan → kelurahan) vs kabupaten (kecamatan → desa/kelurahan) | `administrative_areas.level`, label UI |
| 3 | **Wilayah hidrologis** | DAS besar dengan waduk (Citarum) vs DAS kecil perkotaan | `regions.hydro_aoi`, `hydrological_units` |
| 4 | **Sistem koordinat metrik** | Karawang: UTM 48S (EPSG:32748). Medan: UTM 47N (EPSG:32647). Wilayah lain mengikuti zona UTM-nya | `regions.metric_epsg` |
| 5 | **Zona waktu** | WIB / WITA / WIT | `regions.timezone` |
| 6 | **Sumber data & instansi** | BBWS dan pengelola waduk berbeda; BPBD, Pemda, stasiun BMKG berbeda | Katalog dataset, dataset card |
| 7 | **Confounder deteksi satelit** | Sawah irigasi & tambak (Karawang); kawasan padat bangunan (kota besar); mangrove, lahan gambut, rawa | Mask/flag dan parameter metode deteksi |
| 8 | **Parameter metode** | Ambang perubahan backscatter, minimum mapping unit, baseline musiman, ambang frekuensi titik rawan | `regions.settings` + versi `methodologies` |
| 9 | **Kualitas DEM** | Ketersediaan DEMNAS/LiDAR; wilayah datar vs berbukit | Pilihan dataset DEM, keputusan HAND |
| 10 | **Revisit & orbit Sentinel-1** | Jumlah lintasan dan orbit relatif berbeda per wilayah | Konfigurasi pipeline, catatan keterbatasan |
| 11 | **Bobot risiko** | Disepakati dengan pemangku kepentingan lokal | Versi metodologi risk index |
| 12 | **Validasi** | Data kejadian lokal untuk mengukur kesesuaian deteksi | `methodologies.validation_summary` per wilayah |
| 13 | **Kelembagaan & otorisasi** | Siapa yang berwenang memverifikasi kejadian dan menerbitkan peringatan | Role, workflow review/peringatan |
| 14 | **Kebijakan akses publik** | Data apa yang boleh dipublikasikan | `visibility` dataset/layer |

## 3. Daftar Periksa Onboarding Wilayah Baru

**A. Kajian awal**
- [ ] Profil tipologi banjir dan riwayat kejadian utama (dari sumber resmi).
- [ ] Penetapan tiga wilayah analisis: administratif, deteksi, hidrologis.
- [ ] Identifikasi instansi pemilik data dan mekanisme perolehan data.
- [ ] Identifikasi confounder tutupan lahan untuk deteksi satelit.

**B. Konfigurasi**
- [ ] Baris `regions` baru: batas AOI, `metric_epsg`, zona waktu, bbox awal, `settings`.
- [ ] Import batas administrasi resmi dan batas DAS/sub-DAS.
- [ ] Dataset card untuk setiap sumber data wilayah tersebut.

**C. Metode**
- [ ] Salin metodologi sebagai **versi baru khusus wilayah** (bukan memakai ulang parameter wilayah lain).
- [ ] Uji coba parameter deteksi pada beberapa kejadian yang diketahui.
- [ ] Dokumentasikan keterbatasan khusus wilayah.

**D. Validasi & rilis**
- [ ] Validasi titik rawan/deteksi terhadap kejadian terverifikasi lokal; simpan hasilnya.
- [ ] Review oleh pengguna lokal (BPBD/instansi terkait).
- [ ] Baru kemudian layer dipublikasikan untuk wilayah tersebut.

## 4. Contoh Perbandingan: Karawang vs Medan

| Aspek | Kabupaten Karawang (pilot) | Kota Medan (rencana awal PRD v1.0) |
|---|---|---|
| Tipologi utama | Luapan sungai (Citarum, Cibeet), pengaruh operasi waduk, genangan lokal, potensi pesisir | Banjir perkotaan/drainase, luapan sungai perkotaan, rob di pesisir utara |
| Hierarki | Kabupaten → kecamatan → desa/kelurahan | Kota → kecamatan → kelurahan |
| Wilayah hidrologis | DAS Citarum besar, kaskade waduk | DAS-DAS yang melintasi kota |
| CRS metrik | EPSG:32748 (UTM 48S) | EPSG:32647 (UTM 47N) |
| Confounder Sentinel-1 | Sawah irigasi musiman, tambak | Kawasan padat bangunan (double bounce, bayangan radar) |
| Kecocokan Sentinel-1 | Relatif baik di area terbuka, dengan penanganan sawah/tambak | Terbatas di kawasan padat |
| Instansi kunci | BPBD Kab. Karawang, BBWS Citarum, Perum Jasa Tirta II | BPBD Kota Medan, BBWS Sumatera II, Pemko Medan |
| Luas wilayah administratif | Lebih luas (kabupaten) | Lebih kecil (kota) |

Angka luas dan jumlah wilayah tidak dicantumkan di sini; gunakan sumber resmi saat onboarding.
