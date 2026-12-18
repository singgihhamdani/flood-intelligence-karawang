# Konten & Panduan Upload LinkedIn — Flood Intelligence Platform

> **Credit Proyek:** **Singgih Hamdani Ma'ruf**  
> **Folder Aset Visual:** `docs/linkedin/`  
> **Skrip Generator Ulang:** `pnpm --dir apps/web run screenshots:linkedin` ([build-linkedin-kit.mjs](../../apps/web/scripts/build-linkedin-kit.mjs))

---

## 1. Rekomendasi Paket Visual & Dimensi LinkedIn

Semua aset telah dirender pada dimensi tepat sesuai standar feed LinkedIn (masing-masing gambar `< 5 MB`, PDF `< 100 MB`):

| Format Upload di LinkedIn | File yang Diunggah | Dimensi & Rasio | Kapan Dipilih? |
|---|---|---|---|
| **Document / Carousel Post *(Paling Direkomendasikan)*** | [LINKEDIN_CAROUSEL_1080x1350.pdf](LINKEDIN_CAROUSEL_1080x1350.pdf) | `1080 × 1350 px` (`4:5`, 10 halaman identik) | Terbaik untuk menampilkan seluruh alur fitur tanpa auto-crop acak LinkedIn dan tampil maksimal di layar HP. |
| **Carousel PNG Individual** | `carousel-4x5/slide-01-cover.png` s.d. `slide-10-roadmap-credit.png` | `1080 × 1350 px` (`4:5`) | Untuk pratinjau manual, cross-post Instagram, atau disusun ulang ke PowerPoint/Canva. |
| **Multi-Image Post (Galeri Grid)** | `feed-1080x1080/01-cover.png` s.d. `06-roadmap-credit.png` | `1080 × 1080 px` (`1:1`, 6 gambar) | Jika ingin upload sebagai galeri foto biasa (bukan PDF) agar grid desktop & mobile tidak terpotong aneh. |
| **Single Image / Featured / Article Cover** | [feed-1200x627-cover.png](feed-1200x627-cover.png) | `1200 × 627 px` (`1.91:1`) | Cocok untuk bagian **Featured**, **Projects**, sampul artikel LinkedIn, atau thumbnail tautan/OG image. |

> **Saran judul saat mengunggah Document PDF di LinkedIn:**  
> `Flood Intelligence Platform — Prototype Showcase (Singgih Hamdani Ma'ruf)`

---

## 2. Caption Siap Pakai — Versi Bahasa Indonesia *(Utama)*

<!-- POST_ID_START -->
Banyak dashboard banjir terlihat meyakinkan, tetapi sering terjebak pada tiga masalah: sawah irigasi terbaca banjir (false positive), skor risiko tertutup tanpa alasan, atau angka kedalaman air yang muncul tanpa model hidraulika.

Untuk menjawabnya, saya membangun prototype Flood Intelligence Platform — WebGIS pendukung keputusan untuk memetakan titik rawan genangan, paparan permukiman, dan konteks hidrologi DAS secara transparan.

Pilot awal (P0–P5) mencakup Kab. Karawang (30 kecamatan, 309 desa) dan seluruh DAS Citarum, dengan arsitektur config-driven multi-wilayah sehingga satu kode inti bisa diadaptasi ke kabupaten/kota/DAS lain tanpa hardcode zona UTM atau parameter lokal.

Fitur utama yang sudah berjalan:
• Bukti transparan (E1+E2+E3): gabungkan arsip radar Sentinel-1 3 tahun (baseline musiman), laporan kejadian berpresisi lokasi, dan indikator fisik (HAND/DEM/lereng/jarak sungai) beserta flag kehati-hatian otomatis.
• Pemisahan sawah default: dari 1.980 poligon kandidat di Karawang, 1.546 poligon sawah dipisahkan dari 434 permukiman & campuran.
• Peta 2D & 3D WebGIS: 9 grup layer, Terrain-RGB dari DEM sendiri via TiTiler kustom (allowlist DB), ekstrusi bangunan PostGIS MVT (tinggi indikatif 4,5 m, bukan LiDAR), plus fallback otomatis 2D bila WebGL lemah.
• Peringkat desa bebas hitung ganda: memakai ST_Union (EPSG:32748) pada angka mentah paparan (280 estimasi bangunan aktif) + review analis ber-audit append-only.
• Hujan sub-DAS: 126.000 baris CHIRPS V3 (akumulasi 3/7/30 hari) terpisah antara Hulu, Zona Waduk Saguling–Cirata–Jatiluhur, Hilir, dan DAS Lokal.
• Truthful UI: data yang belum ada tampil jujur "Data belum tersedia" tanpa angka fiktif.

Tech stack: Next.js 16 (TS, Tailwind), MapLibre GL, FastAPI (Python 3.12), PostgreSQL 17 / PostGIS 3.5, TiTiler kustom, & Google Earth Engine.

Pengembangan selanjutnya (menuju production-ready):
1. Data resmi & validasi (v1): ganti data non-resmi & MERIT Hydro (CC-BY-NC 4.0) dengan batas BIG, DAS KLHK/BBWS, DEMNAS (±8 m) + HAND internal, arsip BPBD/BNPB, pos hujan BMKG, & peta LP2B/tambak.
2. Otomasi MVP: Celery + Redis, GEE Service Account + GCS, S3/MinIO, basemap PMTiles self-hosted, VPS HTTPS, monitoring, & uji backup/restore.
3. Lanjutan (bergerbang data): TMA sungai & waduk, model HEC-HMS/HEC-RAS 2D (DTM/LiDAR) untuk kedalaman 3D, serta early warning ber-SOP resmi.

Catatan: prototype riset non-komersial dengan data publik non-resmi — bukan peta resmi BPBD/BNPB, prediksi, atau peringatan dini. Sumber: Copernicus S1/GLO-30, WorldCover, JRC, CHIRPS V3, MERIT Hydro (NC), HDX COD-AB, HydroSHEDS, Open Buildings v3, WorldPop, & OSM.

Credit — Concept, Architecture & Development: Singgih Hamdani Ma'ruf

Geser slide untuk melihat tampilannya. Terbuka untuk diskusi GIS, hidrologi, & kolaborasi adaptasi wilayah!

#WebGIS #GIS #RemoteSensing #PostGIS #MapLibre #NextJS #FastAPI #GoogleEarthEngine #Geospatial #Indonesia
<!-- POST_ID_END -->

---

## 3. Caption Siap Pakai — Versi Bahasa Inggris *(Alternatif Global)*

<!-- POST_EN_START -->
Many flood dashboards look impressive, yet hit three practical issues: irrigated rice fields flagged as floods (false positives), black-box risk scores, and water depths shown without a calibrated hydraulic model.

To address those gaps, I built the Flood Intelligence Platform prototype — an evidence-based WebGIS decision-support tool for mapping recurring inundation hotspots, settlement exposure, and basin rainfall context.

The pilot (P0–P5) covers Karawang Regency (30 districts, 309 villages) and the Citarum River Basin on a config-driven, region-agnostic architecture so the same codebase adapts to other regions without hardcoding UTM zones or local parameters.

What's live in the prototype:
• Transparent evidence (E1+E2+E3): combines a 3-year Sentinel-1 SAR seasonal-baseline archive, precision-tagged flood reports, and physical indicators (HAND, DEM, slope, river distance) with caution flags.
• Default cropland separation: separates 1,546 cropland polygons from 434 settlement/mixed candidates in Karawang.
• 2D & 3D WebGIS: 9 layer groups, custom DB-allowlisted TiTiler Terrain-RGB, PostGIS MVT 3D building extrusions (indicative 4.5 m height, not LiDAR), and automatic 2D fallback on weaker WebGL devices.
• Double-count-free ranking: PostGIS ST_Union (EPSG:32748) on raw exposure metrics (280 estimated buildings in active areas) + append-only analyst review audit trail.
• Basin rainfall: 126,000 daily CHIRPS V3 rows (3/7/30-day totals) segmented across Upstream, Reservoir Zone (Saguling–Cirata–Jatiluhur), Downstream, and Local Basin.
• Truthful UI: missing data explicitly displays "Data not yet available" instead of synthetic numbers.

Stack: Next.js 16 (TS, Tailwind), MapLibre GL, FastAPI (Python 3.12), PostgreSQL 17 / PostGIS 3.5, custom TiTiler, & Google Earth Engine.

What's next toward production:
1. Official data & validation (v1): replace non-official sources & non-commercial MERIT Hydro (CC-BY-NC 4.0) with BIG boundaries, DEMNAS (~8 m) + internal HAND, KLHK/BBWS basins, BPBD/BNPB events, BMKG gauges, & cropland/aquaculture masks.
2. Automation (MVP): Celery + Redis, GEE Service Account + GCS, S3/MinIO, self-hosted PMTiles basemaps, HTTPS VPS, monitoring, & backup/restore drills.
3. Gated advanced stage: river gauge/reservoir telemetry, calibrated HEC-HMS/HEC-RAS 2D outputs (LiDAR/DTM) for 3D depth/lead-time, & SOP-authorized early warning.

Note: non-commercial research prototype using public non-official data — not an official map, forecast, or early warning system. Credits: Copernicus S1/GLO-30, WorldCover, JRC, CHIRPS V3, MERIT Hydro (NC), HDX, HydroSHEDS, Open Buildings v3, WorldPop, & OSM.

Credit — Concept, Architecture & Development: Singgih Hamdani Ma'ruf

Swipe for the walkthrough. Open to feedback from fellow GIS & hydrology practitioners!

#WebGIS #Geospatial #GIS #RemoteSensing #PostGIS #MapLibre #NextJS #FastAPI #GoogleEarthEngine
<!-- POST_EN_END -->

---

## 4. Deskripsi Singkat untuk LinkedIn Profile → *Projects*

> **Project Name:** Flood Intelligence Platform — Evidence-Based WebGIS (Prototype)  
> **Media yang dilampirkan:** [feed-1200x627-cover.png](feed-1200x627-cover.png) dan/atau [LINKEDIN_CAROUSEL_1080x1350.pdf](LINKEDIN_CAROUSEL_1080x1350.pdf)

<!-- PROJECT_DESC_START -->
Prototype platform WebGIS pendukung keputusan untuk memetakan titik rawan genangan, estimasi paparan permukiman, dan konteks curah hujan per sub-DAS menggunakan arsitektur config-driven multi-wilayah (studi kasus pilot: Kabupaten Karawang & DAS Citarum).

Fitur utama:
• Penggabungan bukti transparan E1 (arsip anomali radar Sentinel-1 3 tahun berbasis baseline musiman), E2 (laporan kejadian berpresisi lokasi), dan E3 (HAND/DEM/lereng/jarak sungai) dengan flag kehati-hatian otomatis serta alur review analis append-only.
• Pemisahan default poligon sawah irigasi (1.546) dari kandidat permukiman & campuran (434) untuk menekan false positive radar.
• Peta interaktif 2D & 3D (MapLibre GL): 9 grup layer, Terrain-RGB dari DEM sendiri melalui TiTiler kustom berbasis allowlist DB, ekstrusi bangunan via PostGIS MVT (tinggi indikatif 4,5 m, bukan LiDAR), dan fallback 2D otomatis.
• Peringkat desa transparan bebas hitung ganda (ST_Union pada EPSG:32748), pemantauan hujan CHIRPS V3 (126.000 baris, akumulasi 3/7/30 hari) terpisah antara hulu, zona waduk, hilir, dan DAS lokal, serta katalog QA otomatis (CRS, SHA-256, visibilitas internal).
• Prinsip Truthful UI: data yang belum tersedia ditampilkan jujur tanpa angka kedalaman atau probabilitas fiktif.

Tech stack: Next.js 16 (TypeScript, Tailwind CSS), MapLibre GL, FastAPI (Python 3.12), PostgreSQL 17 / PostGIS 3.5, TiTiler, dan Google Earth Engine.

Rencana lanjutan: penggantian data prototype & MERIT Hydro (CC-BY-NC 4.0) dengan data resmi BIG/DEMNAS/KLHK/BBWS/BPBD/BMKG, otomasi pipeline (Celery, Redis, GEE Service Account + GCS, S3/MinIO, PMTiles), serta gerbang lanjutan model hidraulika HEC-HMS/HEC-RAS 2D & early warning ber-SOP.

Status: Prototype non-komersial (bukan peta resmi BPBD/BNPB). Credit: Singgih Hamdani Ma'ruf.
<!-- PROJECT_DESC_END -->

---

## 5. Checklist Sebelum Menekan *Post*

- [ ] Unggah [LINKEDIN_CAROUSEL_1080x1350.pdf](LINKEDIN_CAROUSEL_1080x1350.pdf) sebagai **Document** (atau 6 gambar di `feed-1080x1080/` jika ingin galeri foto).
- [ ] Jangan membagikan tautan unduhan *raw dataset* non-resmi atau mengklaim tangkapan layar sebagai peta resmi pemerintah (sesuai ADR-035 & [LEMBAR_KETERBATASAN_PROTOTYPE.md](../demo/LEMBAR_KETERBATASAN_PROTOTYPE.md)).
- [ ] Teks caption di Bagian 2, 3, dan 4 sudah berupa teks polos (tanpa simbol Markdown `**`) dan berada di bawah batas karakter LinkedIn (3.000 karakter untuk feed post, 2.000 karakter untuk *Projects*), siap salin-tempel langsung.
- [ ] Pastikan nama credit **Singgih Hamdani Ma'ruf** tampil di caption dan footer slide.
