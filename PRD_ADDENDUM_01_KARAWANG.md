# [SUPERSEDED] PRD ADDENDUM 01 — Perubahan Wilayah Pilot ke Kabupaten Karawang

> **DOKUMEN DIARSIPKAN (`SUPERSEDED` — 25 Desember 2026):** Seluruh ketentuan dalam addendum ini telah digabungkan, diperbarui, dan dipromosikan ke PRD v1.1 mandiri: **[PRD_Flood_Intelligence_Kabupaten_Karawang.md](PRD_Flood_Intelligence_Kabupaten_Karawang.md)**.
> Gunakan dokumen mandiri tersebut sebagai rujukan tunggal (*single source of truth*). Berkas ini dipertahankan hanya sebagai arsip historis keputusan peralihan pilot 16 Desember 2026.

| Item | Detail |
|---|---|
| Status dokumen | **SUPERSEDED** — digantikan oleh [PRD_Flood_Intelligence_Kabupaten_Karawang.md](PRD_Flood_Intelligence_Kabupaten_Karawang.md) |
| Versi efektif | **Digantikan oleh PRD v1.1 Mandiri (Karawang)** |
| Tanggal | 16 Desember 2026 |
| Status | Disetujui pemilik produk (16 Desember 2026) |
| Dasar perubahan | Keputusan pemilik produk: (1) fokus wilayah Kabupaten Karawang, (2) cakupan hidrologis seluruh DAS Citarum hingga Bandung, (3) fokus pada **titik rawan genangan**, bukan analisis pertanian, (4) platform harus dapat diadaptasi ke wilayah lain dengan penyesuaian |

> Sesuai PRD §17, perubahan ruang lingkup dicatat sebagai revisi dokumen. PRD v1.0 **tidak diubah** dan tetap menjadi rujukan untuk semua ketentuan yang tidak disebut di addendum ini. Bila ada konflik, addendum ini yang berlaku.

---

## A. Ringkasan Perubahan

| PRD v1.0 | Berubah menjadi (v1.1) |
|---|---|
| Wilayah pilot: Kota Medan | **Kabupaten Karawang, Jawa Barat** |
| Satu wilayah analisis (batas kota, DAS opsional) | **Tiga wilayah analisis**: administratif (Karawang), deteksi (Karawang + buffer), hidrologis (**seluruh DAS Citarum hingga Bandung** + DAS lokal yang melintasi Karawang) |
| Hierarki: kota → kecamatan → kelurahan | **Kabupaten → kecamatan → desa/kelurahan** |
| Fokus: permukiman dan wilayah terdampak | Fokus: **titik rawan genangan** + paparan permukiman dan fasilitas di titik tersebut |
| Fitur inti deteksi: per kejadian | Ditambah **FR-16 Titik Rawan Genangan** (berbasis bukti historis berulang) sebagai fitur inti MVP |
| Air muka/debit: Later | **Tampilan data observasi muka air & operasi waduk: Should** (bila data tersedia). Prediksi tetap Later |
| Visualisasi 2D | Ditambah **FR-17 3D Scenario Viewer** bertingkat (A/B di MVP, C setelah model hidraulika tervalidasi) |
| Single-region | **Konfigurasi wilayah tidak di-hardcode**; adaptasi ke wilayah lain mengikuti [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md) |

---

## B. Wilayah dan Ruang Lingkup (menggantikan PRD §3.1)

### B.1 Tiga wilayah analisis

| Wilayah | Cakupan | Dipakai untuk |
|---|---|---|
| **Administratif** | Kabupaten Karawang: kecamatan dan desa/kelurahan | Filter, laporan, exposure, ringkasan per desa, risiko |
| **Deteksi** | Kabupaten Karawang + buffer (usulan 2–5 km; final ditetapkan saat Phase 3) | Pemrosesan Sentinel-1 resolusi 10 m, titik rawan genangan |
| **Hidrologis** | Seluruh **DAS Citarum** (hulu di Bandung, kaskade waduk Saguling–Cirata–Jatiluhur, hilir hingga muara) **ditambah DAS lokal yang melintasi Karawang tetapi bukan bagian DAS Citarum** (mis. Cilamaya di sisi timur — perlu konfirmasi) | Pemantauan hujan per sub-DAS, terrain dan konteks hidrologi, data muka air & waduk |

Catatan penting:
- Banjir di Karawang dipengaruhi hujan lokal, anak sungai yang tidak dikendalikan waduk (mis. Cibeet), dan **operasi waduk** di Citarum. Hujan di hulu Bandung tidak berbanding lurus dengan banjir di Karawang karena diredam/diatur oleh kaskade waduk. Karena itu hujan ditampilkan **per sub-DAS** dan tidak digabung menjadi satu angka DAS.
- Pemrosesan Sentinel-1 10 m **tidak** dilakukan untuk seluruh DAS (volume besar, bukan fokus). Pemetaan titik rawan di cekungan Bandung dapat menjadi ekstensi kemudian.

### B.2 Tipe genangan yang relevan

| Tipe | Relevansi di Karawang |
|---|---|
| Luapan sungai (Citarum, Cibeet, dan sungai lain) | Utama |
| Genangan lokal/drainase di permukiman dan kawasan perkotaan | Penting |
| Genangan pesisir/rob (pesisir utara) | Perlu dikonfirmasi dengan data |
| Genangan sawah musiman (irigasi) | **Bukan banjir** — sumber false positive yang harus ditangani metode |
| Tambak di pesisir utara | **Bukan banjir** — permukaan air semi-permanen yang harus dikecualikan |

---

## C. Pertanian: Posisi dalam Produk

Mengikuti keputusan pemilik produk, **analisis pertanian bukan fitur MVP**. Namun karena Karawang didominasi sawah beririgasi, aspek pertanian **tetap wajib ditangani secara teknis**:

1. **Wajib (metode):** genangan sawah musiman dan tambak diperlakukan sebagai *confounder* dalam deteksi Sentinel-1 — melalui baseline musiman multi-tahun, mask/flag lahan sawah dan tambak. Tanpa ini, peta titik rawan akan dipenuhi false positive di sawah.
2. **Konteks (layer):** tutupan lahan (termasuk sawah) tersedia sebagai layer referensi dan setiap titik rawan diberi atribut **konteks lahan** (`permukiman`, `sawah`, `tambak`, `campuran`, `lainnya`).
3. **Tampilan default:** titik rawan di **permukiman, jalan, dan fasilitas** ditonjolkan; titik rawan di sawah dapat ditampilkan melalui filter dengan label "perlu verifikasi — dapat merupakan genangan irigasi".
4. **Tidak termasuk MVP:** estimasi luas sawah terdampak, kerugian panen, kalender tanam sebagai fitur. Dapat ditambahkan kemudian bila diminta (mis. untuk Dinas Pertanian).

---

## D. Kebutuhan Fungsional — Perubahan dan Tambahan

### FR-03 (diubah) — Map Explorer
- Initial view: Kabupaten Karawang. Dapat beralih ke tampilan DAS Citarum.
- Grup layer ditambah: **9. Inundation Hotspots** (Titik Rawan Genangan). Grup *Rivers & Hydrology* memuat batas DAS/sub-DAS, sungai, waduk, dan pos pengamatan.
- Peta mendukung mode 3D (terrain dari DEM) sebagai dasar FR-17.

### FR-05 (diubah) — Rainfall Monitoring
- Ringkasan per **sub-DAS** (wilayah hidrologis) dan per **kecamatan** (wilayah administratif).
- Pos hujan pembanding diperoleh dari BMKG/BBWS Citarum/PJT II (data pos hujan olahan sebelumnya tidak digunakan).
- Prakiraan hujan pihak ketiga (BMKG atau penyedia lain) **Could**: hanya ditampilkan sebagai "prakiraan dari <penyedia>", bukan prediksi platform, dan setelah ketentuan lisensi penyedia diverifikasi.

### FR-07 (diubah) — Satellite Flood Detection
Ditambah ketentuan metode:
- Baseline **musiman multi-tahun** (bukan hanya satu citra sebelum kejadian) untuk membedakan genangan sawah musiman dari anomali banjir.
- Mask air permanen dan flag/mask **tambak**.
- Flag **lahan sawah** pada kandidat.
- Pasangan citra dari orbit relatif yang sama.

### FR-08 (diubah) — Historical Flood Events
- Sumber utama: BPBD Kabupaten Karawang, BNPB. Filter kecamatan dan **desa**.
- Kejadian dapat ditautkan ke titik rawan genangan sebagai bukti.

### FR-09 (diubah) — Exposure Analysis
- Exposure dihitung terhadap **titik rawan genangan** (default) atau kandidat/kejadian tertentu.
- Jenis exposure MVP: bangunan, penduduk (estimasi grid), fasilitas penting, ruas jalan (bila data tersedia). **Sawah tidak termasuk MVP.**
- Ringkasan per kecamatan dan desa.

### FR-10 (diubah) — Risk Assessment
- Unit analisis awal: **desa**.
- Komponen hazard memakai bukti titik rawan genangan (frekuensi, kelas bukti) + indikator topografis.

### FR-16 (baru, Must) — Titik Rawan Genangan (Inundation Hotspots)

**Definisi:** lokasi yang memiliki bukti berulang atau indikasi kuat tergenang, ditentukan dari gabungan bukti yang transparan. **Bukan** probabilitas banjir dan **bukan** prediksi.

**Sumber bukti:**
1. **Observasi satelit (E1):** frekuensi deteksi genangan anomali dari arsip Sentinel-1 (setelah mask air permanen, tambak, dan penanganan sawah musiman).
2. **Laporan kejadian (E2):** kejadian BPBD/BNPB/survei lapangan, dengan memperhatikan presisi lokasi.
3. **Indikasi fisik (E3):** elevasi relatif rendah, HAND rendah, cekungan, jarak ke sungai/saluran.

**Kelas bukti setiap titik rawan:**

| Kelas | Syarat (draft, final di dokumen metodologi) |
|---|---|
| `confirmed` — Terkonfirmasi | E1 berulang **dan** E2 terverifikasi pada lokasi yang sama |
| `satellite_indicated` — Terindikasi satelit | E1 berulang, belum ada laporan |
| `reported` — Dilaporkan | E2 tanpa dukungan satelit (mis. genangan singkat di antara lintasan satelit) |
| `topographic_potential` — Potensi topografis | Hanya E3; ditampilkan terpisah dan berlabel jelas |

**Fitur:**
- Peta titik rawan (titik pada zoom jauh, poligon pada zoom dekat) dengan filter kelas bukti, konteks lahan, kecamatan/desa, dan periode.
- Detail titik rawan: frekuensi (jumlah deteksi / jumlah observasi valid), tanggal deteksi pertama/terakhir, kejadian tertaut, konteks lahan, indikator fisik, flag, alasan klasifikasi.
- Workflow review (analyst/operator): `unreviewed` → `under_review` → `confirmed` / `rejected`, dengan alasan wajib dan audit.
- Peringkat desa berdasarkan jumlah/luas titik rawan dan paparan di dalamnya.
- Ekspor CSV/GeoJSON dengan metadata metode.

**Batasan yang wajib ditampilkan:** jumlah dan waktu lintasan Sentinel-1 terbatas sehingga genangan singkat dapat terlewat; deteksi di kawasan padat bangunan kurang andal; resolusi efektif 10–20 m.

### FR-17 (baru) — 3D Scenario Viewer

| Tingkat | Isi | Prioritas | Syarat |
|---|---|---|---|
| **A — Visualisasi 3D data nyata** | Terrain 3D dari DEM, titik rawan, batas, sungai, bangunan | Should (Phase 4) | DEM tersedia |
| **B — Replay & skenario indikatif** | (1) Replay luas genangan hasil deteksi Sentinel-1 per tanggal kejadian; (2) skenario luasan berbasis HAND untuk tinggi muka air tertentu, berlabel "indikasi luasan, bukan prediksi", **tanpa angka kedalaman** | Could (Phase 4) | Deteksi terverifikasi; HAND; data muka air untuk skenario |
| **C — Simulasi hidraulika** | Kedalaman/kecepatan per langkah waktu, perbandingan sebelum/sesudah intervensi | Later (Phase 5) | Hasil model hidraulika (mis. HEC-RAS 2D) terkalibrasi & tervalidasi |

Ketentuan: angka kedalaman, luas tergenang hasil simulasi, lead time, dan efek intervensi **hanya** boleh ditampilkan dari Tingkat C. Efek visual (hujan, kilat) bersifat dekoratif dan dapat dimatikan.

---

## E. Pengguna (tambahan untuk PRD §4)

| Peran / instansi | Kebutuhan |
|---|---|
| BPBD Kabupaten Karawang | Pengguna operasional utama: titik rawan, kejadian, verifikasi |
| Bappeda / Dinas PUPR Karawang | Perencanaan, prioritas penanganan titik rawan |
| BBWS Citarum, Perum Jasa Tirta II | Penyedia data muka air & operasi waduk; mitra validasi |
| Dinas Pertanian | Opsional — bukan pengguna MVP |

Pemetaan role sistem (admin, analyst, operator, viewer) tidak berubah.

---

## F. Data Inventory (menggantikan sebagian PRD §7)

Rincian lengkap di [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md). Perubahan utama:
- Instansi: BPBD Kab. Karawang, Pemkab Karawang, **BBWS Citarum**, **Perum Jasa Tirta II**, BMKG, BIG, BPS, KLHK/BPDAS (batas DAS).
- Data dari pekerjaan sebelumnya (`U:\Project\Banjir`) merupakan olahan sendiri dan **tidak digunakan** (keputusan pemilik produk). Semua data diperoleh ulang dari sumber yang dapat diverifikasi.
- Mekanisme *lookup matrix* proxy kedalaman dan lead time dari rencana pilot sebelumnya (`PLAN_EWS_MAPLIBRE.md`) **tidak dibawa** ke platform ini karena bertentangan dengan ketentuan PRD §1.3 dan FR-11. Penggantinya: FR-16 dan FR-17 Tingkat A–C.

---

## G. Arsitektur (tambahan untuk PRD §8)

- Sistem koordinat metrik: **EPSG:32748 (WGS 84 / UTM zone 48S)** — Karawang dan seluruh DAS Citarum berada di zona 48 belahan selatan.
- Konfigurasi wilayah (batas, CRS metrik, AOI, bbox awal, parameter metode) disimpan sebagai data konfigurasi, tidak di-hardcode.
- Volume data lebih besar dari rencana Medan (wilayah administratif ±6–7× lebih luas, ditambah DAS untuk data hujan/terrain). Pemrosesan arsip berat dijalankan di GEE melalui notebook (Colab) dan diimpor dengan manifest; otomasi rutin di worker memakai ekspor GCS (ADR-032, ADR-033).

---

## H. Acceptance Criteria (penyesuaian PRD §13)

- Peta MapLibre menampilkan **Kabupaten Karawang** dan batas **DAS Citarum** dengan sumber tercatat.
- Batas kecamatan dan **desa** tersedia dan sumbernya tercatat.
- Hujan dapat ditampilkan per sub-DAS dan per kecamatan dengan periode dan sumber.
- **Peta titik rawan genangan** tersedia dengan kelas bukti, konteks lahan, frekuensi, dan status review; dapat ditelusuri ke citra dan metode.
- Metode deteksi terdokumentasi termasuk penanganan sawah dan tambak.
- Tampilan 3D (Tingkat A) dapat menampilkan terrain dan titik rawan.

---

## I. Catatan Adaptasi Wilayah

**Karakteristik banjir, data, dan kelembagaan setiap kota/kabupaten berbeda.** Platform dirancang agar dapat dipakai ulang, tetapi pengembangan untuk wilayah lain **memerlukan penyesuaian** — minimal pada tipologi banjir, wilayah hidrologis, sistem koordinat, sumber data dan instansi, *confounder* deteksi satelit (sawah, tambak, kawasan padat, mangrove, dll.), parameter dan validasi metode, serta bobot risiko. Daftar periksa lengkap: [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md).

---

## J. Keputusan Tercatat (16 Desember 2026)

1. DAS lokal yang melintasi Karawang di luar DAS Citarum (mis. Cilamaya) **disertakan** dalam wilayah hidrologis; daftar final mengikuti batas DAS resmi yang diperoleh.
2. Buffer wilayah deteksi 2–5 km; nilai final ditetapkan di Phase 3A setelah uji.
3. Periode arsip Sentinel-1: sejak akuisisi tersedia konsisten di atas Karawang hingga sekarang; periode hujan mengikuti periode yang sama. Periode final dicatat di metodologi.
4. Data pekerjaan sebelumnya **tidak digunakan**.
5. Aplikasi `ews-karawang` dibekukan sebagai referensi/demo.
6. Nama repo: **`flood-intelligence`**.
7. Akun Google Earth Engine dibuat oleh pemilik produk; pemrosesan arsip melalui notebook Colab (ADR-033). Akun GEE sudah siap.
8. Repo memakai **Git lokal** dulu (tanpa remote/CI cloud) — ADR-035.
9. Untuk prototype, **sumber publik non-resmi diperbolehkan** dengan label jelas dan tanpa publikasi (ADR-035, DATA_REQUIREMENTS §9).
10. Kategori penggunaan proyek: **non-komersial**.
11. Prototype dikerjakan lebih dulu sesuai [PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md) (ADR-036): jendela analisis 3 tahun terakhir, notebook dijalankan pemilik produk, audiens demo internal dan BPBD/instansi.
