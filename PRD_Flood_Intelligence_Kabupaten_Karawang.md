# PRODUCT REQUIREMENTS DOCUMENT (PRD)

## Flood Intelligence Platform — Kabupaten Karawang

| Informasi | Detail |
|---|---|
| Nama produk | **Flood Intelligence Platform** |
| Nama repositori | `flood-intelligence` |
| Versi dokumen | **1.1 (Mandiri — Konsolidasi PRD v1.0 + Addendum 01 + Keputusan Audit 25 Des 2026)** |
| Status | **Baseline Aktif — Disetujui Pemilik Produk** |
| Tanggal efektif | 25 Desember 2026 *(konsolidasi dari v1.0 15 Des 2026 & Addendum 01 16 Des 2026)* |
| Wilayah pilot | **Kabupaten Karawang, Jawa Barat** (cakupan hidrologis seluruh DAS Citarum + DAS lokal terkait) |
| Kategori penggunaan | **Non-komersial** hingga serah terima Pemda (wajib *sunset gate* lisensi non-komersial sebelum kontrak/produksi) |
| Deployment awal | Local development (profil prototype 3 container + web host), dilanjutkan VPS |
| Pendekatan data | Data sekunder/publik & resmi instansi terlebih dahulu; sensor/model hidrodinamika pada fase lanjutan |
| Tema antarmuka | White theme (*Modern Geospatial Intelligence — Light Interface*) |
| Pengguna utama | BPBD Kab. Karawang, Bappeda / Dinas PUPR Karawang, mitra validasi BBWS Citarum & Perum Jasa Tirta II |

> **Status Konsolidasi Dokumen:** Dokumen ini adalah **PRD v1.1 mandiri** yang menggabungkan seluruh ketentuan inti PRD v1.0 (dari riwayat Git sebelum arsip pilot Kota Medan dihapus), seluruh ketentuan [PRD_ADDENDUM_01_KARAWANG.md](PRD_ADDENDUM_01_KARAWANG.md) (kini berstatus *superseded*), serta seluruh keputusan final audit & konfirmasi ambang validasi pemilik produk per 25 Desember 2026. Tidak ada lagi rujukan aktif ke dokumen pilot Medan v1.0 maupun butir tertunda.

---

## 1. Ringkasan Eksekutif

**Flood Intelligence Platform** adalah platform pemantauan dan analisis risiko banjir berbasis geospasial untuk **Kabupaten Karawang** dengan konteks hidrologis **seluruh DAS Citarum** (hulu Bandung hingga muara) dan DAS lokal yang melintasi Karawang. Sistem mengintegrasikan penginderaan jauh (Sentinel-1 SAR), curah hujan (CHIRPS/IMERG), topografi (DEM/HAND), batas administrasi resmi, jaringan sungai/irigasi/drainase, arsip kejadian banjir, fasilitas penting, serta data paparan untuk memetakan **titik rawan genangan**, menganalisis paparan permukiman dan fasilitas, serta menyiapkan fondasi menuju pemodelan hidrodinamika 2D dan dukungan peringatan dini.

Pengembangan dilakukan bertahap melalui irisan vertikal prototype ([PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md)) menuju MVP dan fase lanjutan ([IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)). Kemampuan simulasi hidrodinamika 2D (kedalaman/kecepatan) dan peringatan dini operasional hanya dibuka setelah data observasi memadai tersedia dan model terkalibrasi serta tervalidasi.

Sistem **bukan** pengganti otoritas kebencanaan, prakiraan resmi, sensor hidrologi, maupun survei lapangan. Setiap indikator dan layer wajib menampilkan sumber, periode, resolusi, metode, asal data (`data_origin`), serta status verifikasi.

### 1.1 Visi Produk

Menyediakan satu platform geospasial pendukung keputusan yang transparan, dapat diaudit, dan dapat diadaptasi antar-wilayah untuk memetakan titik rawan genangan, konteks hidrologis hulu–hilir, serta paparan permukiman dan fasilitas di Kabupaten Karawang.

### 1.2 Tujuan Produk

1. Mengintegrasikan data kebencanaan, hidrologi, satelit, dan paparan Kabupaten Karawang dalam satu platform geospasial.
2. Memetakan **titik rawan genangan** (`FR-16`) berbasis fusi bukti transparan (observasi satelit E1, laporan kejadian E2, indikasi topografi E3) dengan penanganan *confounder* sawah irigasi dan tambak.
3. Menampilkan curah hujan per sub-DAS dan kecamatan serta konteks infrastruktur hidrologi hulu–hilir tanpa menyederhanakan moderasi waduk secara keliru.
4. Mengestimasi paparan bangunan, penduduk, fasilitas penting, dan ruas jalan pada titik rawan genangan.
5. Menyediakan alur kerja operasional verifikasi & CRUD data lapangan (review titik rawan, verifikasi/edit fasilitas penting, pengelolaan histori kejadian banjir) dengan jejak audit *append-only*.
6. Menyediakan fondasi arsitektur *engine-agnostic* menuju pemodelan hidrodinamika 2D *compound flooding* (`FR-17` Tingkat C) dan alur kerja peringatan dini (`FR-12`).
7. Menjamin seluruh konfigurasi wilayah bersifat berbasis data (*region-agnostic*) agar dapat diadaptasi ke kabupaten/kota lain mengikuti [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md).

### 1.3 Bukan Tujuan MVP

- Menggantikan peringatan resmi BPBD/BMKG atau instansi berwenang.
- Menjamin prediksi banjir secara real-time.
- Menghasilkan angka kedalaman genangan, kecepatan aliran, *lead time*, atau efek intervensi tanpa model hidrodinamika 2D yang terkalibrasi dan tervalidasi (`FR-17` Tingkat C).
- Mengklaim semua area gelap pada citra radar SAR sebagai banjir (khususnya genangan sawah irigasi rutin dan tambak pesisir).
- Melakukan analisis kerugian pertanian, estimasi luas sawah terdampak, atau kalender tanam (bukan fitur MVP).
- Mengendalikan sensor atau perangkat IoT pada fase pertama.
- Menjadi sistem *dispatch* atau manajemen evakuasi penuh.
- Membawa mekanisme *lookup matrix* proxy kedalaman/lead time atau data mock TMA dari prototipe pilot lama (`U:\Project\Banjir` / `PLAN_EWS_MAPLIBRE.md`).

---

## 2. Latar Belakang dan Permasalahan

Informasi untuk memahami risiko banjir di Kabupaten Karawang tersebar di banyak instansi dan format: curah hujan satelit/pos hujan, citra radar Sentinel-1, DEM, batas desa, jaringan sungai/irigasi teknis, data operasi waduk dan bendung, catatan kejadian BPBD/BNPB, serta data bangunan dan fasilitas penting.

Pertanyaan inti yang dijawab platform:
- Di mana **titik rawan genangan** di Kabupaten Karawang dan seberapa kuat bukti pendukungnya (E1/E2/E3)?
- Bagaimana kondisi curah hujan per sub-DAS (hulu Bandung, zona waduk, hilir Karawang, DAS lokal) dan per kecamatan?
- Permukiman, penduduk estimasi, dan fasilitas penting mana yang terpapar di titik rawan tersebut?
- Apa sumber data, periode, resolusi, metode, dan status verifikasi dari setiap angka dan layer?
- Bagaimana petugas dapat memverifikasi, mengoreksi, atau menolak indikasi secara teraudit?

---

## 3. Ruang Lingkup Produk & Hidrologi Karawang

### 3.1 Tiga Wilayah Analisis

| Wilayah | Cakupan | Dipakai untuk |
|---|---|---|
| **Administratif** | Kabupaten Karawang (`1` kabupaten, `30` kecamatan, `309` desa/kelurahan) | Filter, laporan, exposure, ringkasan & peringkat per desa, manajemen fasilitas & kejadian |
| **Deteksi** | Kabupaten Karawang + buffer (`3 km`, dikonfigurasi di `regions.settings`) | Pemrosesan Sentinel-1 SAR (10–20 m), ekstraksi titik rawan genangan |
| **Hidrologis** | Seluruh **DAS Citarum** (hulu Bandung, kaskade waduk, hilir hingga muara) **ditambah DAS lokal** yang melintasi Karawang di luar DAS Citarum (termasuk **Cilamaya**, serta sub-DAS/saluran pembuang pesisir utara seperti **Ciasem / Cikaranggelam / kali afvour pantai** sesuai batas DAS resmi) | Pemantauan curah hujan per sub-DAS, terrain & konteks hidrologi, observasi muka air & operasi waduk |

### 3.2 Simpul Infrastruktur Hidrologi Hilir Kritis

Dinamika banjir di Kabupaten Karawang **tidak** berbanding lurus dengan hujan di hulu Bandung karena diregulasi oleh kaskade waduk dan infrastruktur irigasi teknis. Platform dan pengumpulan data `D-11` wajib memetakan simpul-simpul kritis berikut:

1. **Kaskade Waduk Hulu–Tengah:** Saguling, Cirata, dan **Jatiluhur (Ir. H. Djuanda)** — *outflow* / pelepasan waduk (Perum Jasa Tirta II).
2. **Bendung Curug:** Simpul pembagi air utama dari Citarum ke Saluran Induk **Tarum Barat, Tarum Utara, dan Tarum Timur** serta pengatur debit ke hilir Karawang.
3. **Bendung Walahar:** Simpul kontrol hidrolik hilir sebelum sungai memasuki dataran rendah perkotaan Karawang.
4. **Konfluensi Sungai Citarum–Cibeet (Telukjambe Barat / Karangligar):** Titik pertemuan sungai utama dengan anak sungai **Cibeet** (tidak terbendung waduk); tingginya muka air Citarum menimbulkan efek ***backwater*** yang menahan aliran Cibeet dan memicu banjir kronis di Karangligar dan sekitarnya.
5. **Koridor Hilir Tanjungpura–Muara & Pesisir Utara:** Kawasan dataran aluvial sangat landai (`0–15 m dpl`) yang dipotong tanggul sungai, saluran irigasi bertanggul (*elevated canals*), jalan tol Jakarta–Cikampek, dan saluran pembuang (*afvour*) menuju Laut Jawa.

> Pemrosesan Sentinel-1 resolusi detail tidak dilakukan untuk seluruh cekungan Bandung (volume besar, bukan fokus pilot). Peringkasan hujan dilakukan **per sub-DAS**, tidak digabung menjadi satu angka DAS tunggal.

### 3.3 Tipologi Genangan & Confounder di Karawang

| Tipe | Relevansi & Penanganan di Karawang |
|---|---|
| **Luapan sungai (Fluvial)** — Citarum, Cibeet, Cilamaya, & anak sungai | Utama — dipengaruhi hujan lokal, debit Cibeet, operasi Jatiluhur/Curug/Walahar, dan efek *backwater* |
| **Genangan lokal / drainase (Pluvial)** — kawasan perkotaan & industri | Penting — sering berdurasi singkat (< 24 jam) dan terjadi di area padat; rawan *blind spot* SAR sehingga bergantung kuat pada bukti E2 |
| **Genangan pesisir (Rob)** — pesisir utara (Pakisjaya–Batujaya–Cibuaya–Cilamaya) | Perlu konteks pasang surut (`D-25`) sejak Phase 4 untuk membedakan rob dari luapan sungai |
| ***Compound Flooding* (Banjir Majemuk)** | **Kritis di pesisir & hilir:** interaksi debit sungai + hujan lokal + pasang maksimum (*spring tide*) + potensi penurunan muka tanah (*land subsidence*) yang menghambat pembuangan gravitasi; menjadi target utama simulasi 2D **SFINCS** di `FR-17` Tingkat C |
| **Genangan sawah irigasi musiman (IP200–IP300)** | **Bukan banjir** — *confounder* utama SAR akibat jadwal golongan air irigasi PJT II; wajib ditangani lewat baseline musiman, masker/flag RTRW/LP2B (`D-14`), dan filter default permukiman |
| **Tambak pesisir utara** | **Bukan banjir** — permukaan air semi-permanen; wajib dikecualikan/diflag lewat JRC GSW & peta tambak RTRW (`D-15`) |

### 3.4 Posisi Pertanian dalam Produk

Analisis pertanian **bukan fitur MVP** (tidak mencakup estimasi luas sawah terdampak, kerugian panen, atau kalender tanam). Namun karena Karawang didominasi sawah beririgasi, aspek pertanian **wajib ditangani secara teknis**:
1. Sawah irigasi dan tambak diperlakukan sebagai *confounder* pada metode deteksi Sentinel-1 (`FR-07`, ADR-025/039).
2. Tutupan lahan & konteks lahan resmi RTRW 2025 (`D-14`/`D-15`) menjadi layer referensi dan atribut `land_context` setiap titik rawan (`settlement`, `cropland`, `aquaculture`, `mixed`, `other`).
3. Tampilan default menonjolkan titik rawan pada `settlement` dan `mixed`; titik di `cropland` dapat dilihat melalui filter terpisah dengan label peringatan genangan irigasi.

### 3.5 Ruang Lingkup Bertahap

- **Prototype (P0–P5 + CRUD Operasional):** Irisan vertikal penuh dengan stack & skema produksi — Overview, Map Explorer 2D/3D (Tingkat A), Titik Rawan Genangan + Review, Histori Kejadian Banjir (CRUD & Verifikasi), Antrean Verifikasi & CRUD Fasilitas Penting, Curah Hujan per sub-DAS/kecamatan, Katalog Data + QA, dan Penampil Audit Log (`/admin`).
- **MVP (Phase 3B–4 Penuh + Milestone R):** Otomasi worker Celery/Redis, object storage S3, metodologi SAR & hotspot **`v1-validated`** (arsip penuh sejak 2017), data resmi `D-02` (DAS KLHK/BBWS), `D-03` (**DEMNAS BIG ±8 m** menggantikan `MERIT Hydro` non-komersial), `D-11` (TMA & outflow waduk/bendung), `D-12` (pos hujan pembanding), `D-25` (pasang surut konteks), Risk Assessment per desa (`FR-10`), `FR-17` Tingkat B (*Replay Historis*), manajemen pengguna & lampiran bukti lapangan, serta deploy VPS staging/produksi + uji restore backup.
- **Fase Lanjutan (Phase 5):** Pemodelan hidrologi (HEC-HMS / terkopel), pemodelan hidrodinamika 2D *compound flooding* **`FR-17` Tingkat C** (**SFINCS / HydroMT-SFINCS** utama + impor resmi **HEC-RAS 2D** BBWS), pemodelan drainase perkotaan (EPA SWMM), integrasi sensor AWLR/IoT real-time, `FR-11` (Forecasting), dan `FR-12` (Early Warning Workflow setelah SOP & otorisasi instansi disepakati).
- **Di Luar Ruang Lingkup MVP:** Pengadaan/pemasangan sensor fisik, survei topografi/penampang menyeluruh, otomatisasi keputusan evakuasi, publikasi peringatan resmi tanpa otorisasi instansi, dan klaim kerugian ekonomi tanpa metodologi pendukung.

---

## 4. Pengguna, Instansi, dan Hak Akses

### 4.1 Pemangku Kepentingan Kabupaten Karawang

| Instansi / Peran | Kebutuhan Utama | Risiko Salah Tafsir yang Harus Dimitigasi |
|---|---|---|
| **BPBD Kabupaten Karawang** | Pengguna operasional utama: titik rawan, histori kejadian, verifikasi lapangan, fasilitas/titik evakuasi | Membaca `freq_ratio` sebagai probabilitas banjir atau mempublikasikan titik `satellite_indicated` sebagai data resmi |
| **Bappeda / Dinas PUPR Karawang** | Perencanaan prioritas penanganan drainase/tanggul berbasis paparan desa | Mengandalkan peringkat desa berbasis E1 tanpa memperhatikan *urban blind spot* SAR di kelurahan padat & sifat estimasi non-resmi paparan |
| **BBWS Citarum & Perum Jasa Tirta II** | Penyedia data TMA, debit, operasi waduk/bendung (`D-11`); mitra validasi teknis | Atribusi keliru banjir hilir semata-mata ke pelepasan waduk Jatiluhur tanpa menyandingkan hujan lokal & debit Cibeet |
| **Dinas Pertanian** | Opsional — bukan pengguna MVP | — |

### 4.2 Role Sistem & Prinsip RBAC

| Role Sistem | Kebutuhan | Hak Akses Utama |
|---|---|---|
| `admin` | Mengelola sistem, pengguna, & audit | Seluruh fitur, manajemen pengguna/role, akses `audit_logs`, publikasi layer |
| `analyst` | Mengolah, memverifikasi, & mengaudit data spasial | Katalog dataset, import, job, review hotspot, CRUD & verifikasi fasilitas & kejadian, ekspor |
| `operator` | Memantau kondisi & mencatat/memverifikasi kejadian lapangan | Dashboard, peta, CRUD & verifikasi kejadian banjir (`manage_events`), review titik rawan (`review_detections`) |
| `viewer` *(termasuk Decision Maker)* | Melihat ringkasan, peta, & laporan | Akses baca dashboard, peta, layer `internal`, laporan |
| `public` *(opsional, fase produksi)* | Melihat informasi publik | Hanya layer berstatus `visibility=public` (diblokir untuk data `prototype_source=true`) |

Prinsip akses:
- RBAC divalidasi di backend FastAPI (`auth/permissions.py`), bukan hanya disembunyikan di UI.
- Seluruh aksi mutasi (login/logout, review hotspot, CRUD/verifikasi fasilitas & kejadian, import, publikasi) tercatat di tabel `audit_logs` (*append-only*).
- Data hasil edit/verifikasi manual petugas (`manual_override`) **wajib dilindungi** agar tidak tertimpa saat re-import dataset resmi baru (**ADR-038**).
- Publikasi peringatan (`FR-12`) memerlukan workflow persetujuan dan otorisasi instansi resmi.

---

## 5. Kebutuhan Fungsional

Prioritas memakai **MoSCoW** (`Must`, `Should`, `Could`, `Later`).

### FR-01 — Authentication & User Management (Must)
- Login/logout berbasis sesi opaque cookie `HttpOnly; SameSite=Lax`, hashing **Argon2id**, dan proteksi CSRF *double-submit* (ADR-004).
- Menyediakan role `admin`, `analyst`, `operator`, dan `viewer`; administrator mengelola pengguna dan role (via CLI di prototype, UI lengkap di MVP).
- Seluruh validasi izin dilakukan di backend.

### FR-02 — Dashboard Overview (Must)
- Menampilkan ringkasan titik rawan genangan per kelas bukti, jumlah kejadian banjir, ringkasan curah hujan, 5 desa teratas berdasarkan paparan transparan, status dataset terimpor, serta waktu pembaruan WIB.
- Dilarang menampilkan angka placeholder seolah data aktual; jika belum tersedia, tampilkan status **"Data belum tersedia"** beserta prasyaratnya. Setiap indikator menyertakan periode dan sumber data.

### FR-03 — Map Explorer (Must)
- Peta utama berbasis **MapLibre GL JS** dengan tampilan awal Kabupaten Karawang dan preset kamera cepat (Karawang, DAS Citarum, Pesisir Utara, Koridor Citarum, Miring 3D, Dari Atas 2D).
- Fitur wajib: navigasi, *basemap switcher* (tanpa API key di frontend), *layer manager* 9 grup, toggle visibilitas, *opacity*, legenda dinamis, *feature inspector* + **highlight seleksi** (titik/garis/poligon, termasuk seleksi desa pada `Z ≥ 10`), pencarian wilayah (`Ctrl+K`), filter waktu (layer temporal), dan panel metadata lengkap.
- Mendukung mode **3D** (terrain dari DEM COG via TiTiler Terrarium + ekstrusi bangunan berlabel tinggi default, dengan *auto-fallback* 2D bila WebGL lemah).
- Mendukung interaksi **CRUD & verifikasi langsung dari peta** bagi role berwenang: verifikasi cepat, edit atribut, geser pin *draggable*, tambah titik fasilitas/kejadian baru, dan nonaktifkan/hapus dengan *live refresh* layer.
- **9 Grup Layer:** (1) Administrative Boundaries, (2) Rivers & Hydrology (DAS/sub-DAS, sungai, irigasi/drainase, waduk, bendung & pos pengamatan), (3) Elevation & Terrain, (4) Rainfall, (5) Satellite Imagery, (6) Flood Events & Detection, (7) **Inundation Hotspots**, (8) Buildings, Population & Facilities, (9) Risk & Exposure.

### FR-04 — Data Catalog & Layer Management (Must)
- Katalog menampilkan nama, sumber, tipe, cakupan, resolusi, periode, tanggal akuisisi/pemrosesan, lisensi, checksum SHA-256, `data_origin`, status kualitas (`QA`), dan label `prototype_source`.
- Status dataset/layer: `draft`, `processing`, `available`, `stale`, `failed`, `archived`.
- Layer `failed` tidak boleh aktif; dataset dengan `prototype_source=true` dikunci `visibility=internal` dan diblokir dari publikasi publik (ADR-035).
- Menyimpan riwayat versi asset (`superseded_by_id`) tanpa menghapus jejak lama.

### FR-05 — Rainfall Monitoring (Must)
- Sumber awal: **CHIRPS** (harian historis, agregasi zonal per sub-DAS & kecamatan) dan **GPM IMERG** (sub-harian, MVP); data pos hujan **BMKG / BBWS Citarum / PJT II** (`D-12`) sebagai pembanding/validasi.
- Ringkasan ditampilkan **per sub-DAS** (dikelompokkan hulu, zona waduk, hilir, lokal) dan **per kecamatan**, dengan akumulasi harian, 3 hari, 7 hari, dan 30 hari.
- Wajib menyertakan penanda estimasi satelit, `aggregation_tz`, dan peringatan moderasi kaskade waduk Saguling–Cirata–Jatiluhur (hujan hulu tidak langsung setara banjir hilir).
- Prakiraan hujan pihak ketiga (BMKG/penyedia lain) berprioritas **Could**: hanya ditampilkan berlabel *"prakiraan dari `<penyedia>`"* setelah lisensi diverifikasi.

### FR-06 — Terrain Analysis & Indikator Fisik E3 (Must)
- Sumber awal: Copernicus GLO-30 (30 m, prototype) → wajib upgrade ke **DEMNAS BIG (±8 m)** / DTM LiDAR (`D-03`/`D-23`) untuk `v1-validated` dan menggantikan `MERIT Hydro` berlisensi non-komersial.
- Turunan: elevasi, *slope*, *hillshade*, *local relative elevation* (cekungan lokal), jarak ke sungai/saluran resmi (`D-09`), dan **HAND** (terbatas sebagai indikator fisik E3; ADR-023/037).
- Catatan wajib: DEM global 30 m adalah DSM dengan galat vertikal beberapa meter—hasil terrain adalah indikator fisik konteks, **bukan** prediksi genangan atau kedalaman.

### FR-07 — Satellite Flood Detection (Must)
- Sumber: **Sentinel-1 GRD** (10 m, melalui GEE) dengan pasangan/pengelompokan per *relative orbit* yang sama.
- Ketentuan metode:
  - **Baseline musiman multi-tahun** (bukan citra tunggal pra-kejadian): pada prototype, jendela deteksi 3 tahun terakhir dengan baseline tetap memanfaatkan arsip penuh sejak **2017** di GEE (bila beban komputasi memungkinkan) agar tidak bias oleh anomali El Niño; untuk **`v1-validated`** wajib arsip penuh sejak **2017** (mencakup banjir besar 2020–2021), baseline *rolling window* ±30–45 hari / bulanan, dual-pol **VV+VH** (`VH/VV`), dan normalisasi *orbit overlap* (ADR-039).
  - Masking/flagging eksplisit air permanen (JRC GSW), **tambak** (`D-15`), **sawah irigasi** (`D-14`/WorldCover), lereng curam (`>= 15°`), dan kawasan terbangun.
- Status hasil deteksi per kejadian: `satellite_detected`, `under_review`, `verified`, `rejected`, `unknown`.
- Batasan wajib tampil: jeda lintas satelit (6–12 hari pasca-Sentinel-1B) melewatkan banjir drainase singkat; *double-bounce* kawasan permukiman padat menurunkan sensitivitas VV; hasil satelit bukan laporan kejadian resmi.

### FR-08 — Historical Flood Events & Operational Verification (Must)
- Sumber utama: **BPBD Kabupaten Karawang** (`D-10`), BNPB DIBI, dan input lapangan petugas (`operator`/`analyst`/`admin`).
- Mendukung CRUD penuh (tambah, edit atribut & geser koordinat di peta, verifikasi `unverified`/`under_review`/`verified`/`rejected`, hapus) melalui halaman `/flood-history` dan panel Inspector `/map`, dengan pencatatan jujur `location_precision` (`exact`, `street`, `approximate`, `village`, `district`, `regency`) dan `time_precision` (`exact`, `date`, `month`, `year`, `unknown`).
- Setiap mutasi otomatis menghitung ulang tautan wilayah administratif, tautan bukti E2 ke titik rawan (`inundation_hotspot_evidence`), dan `evidence_class`, serta tercatat di `audit_logs`.
- Lampiran bukti foto/dokumen surat kejadian lapangan dan *maker–checker* opsional dijadwalkan pada MVP (ADR-038).

### FR-09 — Exposure Analysis & Critical Facilities Management (Should)
- Exposure dihitung terhadap **titik rawan genangan** (default) atau kejadian/kandidat tertentu pada CRS metrik `EPSG:32748` (bebas hitung ganda lewat `ST_Union`).
- Jenis exposure MVP: **bangunan**, **penduduk (estimasi grid)**, **fasilitas penting**, dan **ruas jalan** (bila `D-19` tersedia). **Sawah tidak termasuk MVP.**
- Menyediakan manajemen operasional **Fasilitas Penting** (`/facilities` & `/map`): verifikasi satuan dan massal (*bulk verify*), edit atribut & geser titik, tambah fasilitas manual, dan *soft-delete* (`is_current=false`) dengan penanda `manual_override` dan audit log.
- Setiap hasil exposure wajib mencantumkan sumber, metode overlay, tanggal analisis, status validasi, dan label bahwa angka estimasi bukan jumlah warga terdampak aktual.

### FR-10 — Risk Assessment & Peringkat Desa (Should)
- Unit analisis: **desa/kelurahan** (`309` desa).
- Pada prototype, disajikan sebagai **Peringkat Desa Transparan** berdasarkan metrik mentah (jumlah/luas titik rawan dan estimasi paparan); pada MVP, diperluas ke indeks komposit transparan dengan komponen *hazard*, *exposure*, dan *vulnerability* (`D-26`) berlabel *provisional* hingga bobot disepakati pemangku kepentingan (ADR-026).
- **Mitigasi Bias Urban SAR (Wajib):** Karena kawasan perkotaan padat mengalami *urban blind spot* SAR (*double-bounce* & banjir drainase singkat), metode `v1` wajib menyeimbangkan/memisahkan kontribusi bukti **E2 terverifikasi BPBD** terhadap E1, menetapkan aturan representasi kelas `reported` (E2 tanpa E1) agar tidak kalah pada metrik luas, dan menampilkan penanda keterbatasan ketercakupan urban pada peringkat desa.

### FR-11 — Forecasting & Model Results (Later — Phase 5)
- Menampilkan hasil model hidrologi/hidraulika (debit, kedalaman, kecepatan, *extent*) beserta skenario hujan/pasang/waduk, asumsi, versi model, ketidakpastian, dan metrik kalibrasi/validasi (NSE, RMSE, CSI).
- Dilarang dipublikasikan sebagai prediksi operasional sebelum dikalibrasi dan divalidasi dengan data observasi memadai.

### FR-12 — Early Warning Workflow (Later — Phase 5)
- Status: `Draft` → `Candidate` → `Under Review` → `Approved` → `Published` → `Expired` / `Cancelled`.
- Pembuatan kandidat berbasis aturan/model, persetujuan berjenjang oleh petugas berwenang, riwayat status, dan integrasi notifikasi hanya setelah SOP dan mekanisme otorisasi instansi ditetapkan.

### FR-13 — Data Processing Jobs (Must)
- Proses GEE/GIS berat dijalankan asinkron (CLI runner pada prototype; Celery + Redis pada MVP — ADR-003/036) menggunakan tabel `processing_jobs` dan `processing_logs` sebagai sumber kebenaran status (`queued`, `running`, `completed`, `failed`, `cancelled`).
- Mendukung *idempotency key* dan *retry* aman tanpa duplikasi data.

### FR-14 — Reporting & Export (Should)
- Ekspor CSV dan GeoJSON yang menyertakan metadata tanggal, sumber, versi metodologi, dan keterbatasan (ekspor PDF pada fase lanjutan).

### FR-15 — Audit & Data Quality (Must)
- Mencatat aktivitas sensitif (autentikasi, mutasi data, verifikasi, review, import, publikasi) pada tabel `audit_logs` (*append-only*, tidak dapat diubah/dihapus oleh role aplikasi) dan dapat ditelusuri oleh `admin` melalui `/admin`.
- Validasi QA otomatis pada setiap import: CRS terdefinisi (tolak tanpa CRS), validitas geometri, irisan extent terhadap AOI, nilai kosong, duplikasi, rentang tanggal, dan konsistensi COG.

### FR-16 — Titik Rawan Genangan / Inundation Hotspots (Must)

**Definisi:** Lokasi dengan bukti berulang atau indikasi kuat tergenang berdasarkan fusi bukti transparan. **Bukan** probabilitas banjir tahunan dan **bukan** prediksi.

**Tiga Sumber Bukti:**
1. **E1 — Observasi Satelit:** Frekuensi deteksi anomali dari arsip Sentinel-1 (`N_det / N_obs`) setelah eksklusi air permanen/tambak/lereng curam dan penanganan sawah musiman.
2. **E2 — Laporan Kejadian:** Catatan banjir BPBD/BNPB/survei lapangan yang menghormati `location_precision` dan `verification_status`.
3. **E3 — Indikasi Fisik Topografi:** HAND rendah, cekungan lokal (`local_rel_elev < 0`), dan kedekatan ke sungai/saluran (`distance_to_river_m`).

**Aturan Fusi Spasial E1–E2 (Normatif — selaras `classifier.py`):**

| `location_precision` (E2) | Aturan Tautan ke Hotspot (E1) | Promosi ke `confirmed` |
|---|---|---|
| `exact` / `street` | Tautan spasial buffer `<= 100 m` (`EPSG:32748`) | **Ya**, bila `verification_status = 'verified'` |
| `approximate` | Tautan spasial buffer `<= 250 m` (`EPSG:32748`) | **Ya**, bila `verification_status = 'verified'` |
| `village` | Ditautkan sebagai konteks E2 tingkat desa | **Tidak otomatis** (mencegah seluruh poligon desa terpromosi tanpa verifikasi lokasi) |
| `district` / `regency` | **Tidak ditautkan** ke poligon hotspot individual | **Tidak** |
| *(status `rejected`)* | **Tidak ditautkan** | **Tidak** |

**Kelas Bukti (`evidence_class`):**

| Kelas | Label UI | Syarat |
|---|---|---|
| `confirmed` | Terkonfirmasi | E1 berulang **dan** E2 presisi terverifikasi pada lokasi yang sama, atau dikonfirmasi melalui review analis berdasar bukti lapangan |
| `satellite_indicated` | Terindikasi Satelit | E1 berulang (`min_detections`, `min_frequency_ratio`, `min_observations`, lolos MMU), belum ada E2 presisi terverifikasi |
| `reported` | Dilaporkan | E2 presisi terverifikasi tanpa dukungan satelit E1 (mis. genangan drainase singkat / kawasan urban padat) |
| `topographic_potential` | Potensi Topografis | Hanya E3; ditampilkan terpisah dan berlabel jelas |

**Ketentuan MMU & Workflow Review:**
- **Prototype (`v0-prototype`):** Grid ekspor 20 m, `min_detections >= 3`, `min_frequency_ratio >= 0.05`, `min_observations >= 10`, MMU seragam `5.000 m²` (0,5 ha).
- **Target `v1-validated`:** Resolusi deteksi 10 m (speckle filter Lee/Refined Lee 5×5) dengan **MMU adaptif** berdasarkan konteks lahan: `1.500–2.000 m²` pada `settlement` (agar genangan koridor jalan/permukiman tidak terhapus) dan `5.000–10.000 m²` pada `cropland`/`other`.
- **Enum Review Resmi (`review_status`):** `unreviewed` → `under_review` → `confirmed` / `rejected` (transisi bolak-balik terkendali oleh state machine; alasan wajib & tercatat di `inundation_hotspot_reviews` dan `audit_logs`).
- **Enum Konteks Lahan Resmi (`land_context`):** `settlement`, `cropland`, `aquaculture`, `mixed`, `other`.

### FR-17 — 3D Scenario Viewer Bertingkat (Should / Could / Later)

| Tingkat | Isi & Fungsi | Prioritas | Syarat Teknis |
|---|---|---|---|
| **A — Visualisasi 3D Data Nyata** | Terrain 3D dari DEM COG (TiTiler Terrarium), titik rawan, batas administrasi, sungai, bangunan 3D (berlabel tinggi default indikatif non-LiDAR), preset kamera & *fallback* 2D | **Should** (Prototype P5 / MVP) | DEM COG tersedia (`D-03`) |
| **B — Replay Historis** *(Revisi Opsi A)* | Replay kronologis luas genangan hasil deteksi Sentinel-1 terverifikasi dan kejadian banjir historis BPBD (`D-10`) per tanggal kejadian, disandingkan dengan seri waktu hujan sub-DAS & observasi TMA (`D-11`) bila tersedia. **Tanpa skenario luasan berbasis HAND** karena dataran Karawang berkanal bertanggul. | **Could** (Phase 4 MVP) | Deteksi S1 terverifikasi (`FR-07`) & kejadian historis (`D-10`) |
| **C — Simulasi Hidrodinamika 2D (*Compound Flooding*)** | Peta kedalaman $h(t)$ dan kecepatan aliran $v(t)$ per langkah waktu untuk skenario *compound flooding* (debit hulu/Cibeet + hujan lokal + pasang surut + operasi waduk/tanggul) serta perbandingan pra/pasca intervensi. **Kontrak output *engine-agnostic*** (NetCDF/COG standar). **Engine utama terotomasi:** **SFINCS (`HydroMT-SFINCS`)** untuk skala kabupaten; **jalur impor resmi:** **HEC-RAS 2D** dari BBWS Citarum/konsultan (dan ANUGA opsional untuk *levee breach* lokal). | **Later** (Phase 5) | `DEMNAS`/LiDAR bare-earth (`D-03`/`D-23`), penampang & elevasi tanggul (`D-21`), data debit/TMA (`D-11`/`D-20`), pasang surut (`D-25`), serta laporan kalibrasi & validasi model |

> **Aturan Mutlak:** Angka kedalaman simulasi, kecepatan aliran, luas genangan skenario elevasi muka air, *lead time*, dan efek intervensi **hanya** boleh berasal dari **Tingkat C**. Efek visual dekoratif (hujan/kilat, bila ada) harus dapat dimatikan dan menghormati `prefers-reduced-motion`.

---

## 6. Kebutuhan Non-Fungsional (NFR)

### 6.1 Performance
- Memprioritaskan pemuatan ringkasan dan peta dasar; layer berat dimuat *on-demand* (lazy-load).
- Raster disajikan via tile COG (TiTiler) dan vektor padat via MVT (`ST_AsMVT`), tidak pernah mengirim raster resolusi penuh ke browser.
- Operasi spasial berat berjalan asinkron (CLI/Celery worker).
- Target waktu respons API ringan: **p95 ≤ 2 detik** pada lingkungan uji yang disepakati (diukur pada Milestone R).

### 6.2 Availability & Recovery
- Backup PostgreSQL terjadwal dan uji prosedur restore terverifikasi sebelum rilis produksi (Milestone R).
- Endpoint `/api/v1/health` (liveness) dan `/api/v1/health/ready` (cek DB, PostGIS, storage, Redis di MVP).
- Log terstruktur JSON (`structlog`) dengan `request_id`, `user_id`, dan `job_id`.

### 6.3 Security
- HTTPS wajib pada staging/produksi; rahasia dan kredensial GEE/DB/S3 hanya berada di server (tidak pernah di frontend atau Git).
- *Least privilege* role database terpisah (`fip_migrator`, `fip_app`, `fip_tiler`); database tidak diekspos ke jaringan publik.
- Validasi input, proteksi CSRF, RBAC backend, *rate limiting* endpoint sensitif, dan *allowlist* asset pada TiTiler (ADR-007).

### 6.4 Usability & Accessibility
- Tema terang (*White theme*) sebagai default; layout peta optimal pada layar instansi **1366×768** tanpa scroll halaman; mobile *read-friendly* (ADR-021).
- Kontras minimum WCAG AA; status selalu memakai **ikon + label teks** (tidak mengandalkan warna saja).
- Seluruh kontrol interaktif dapat dioperasikan lewat keyboard (`Tab`, `Enter`/`Space`, `Escape`) dengan indikator fokus jelas.
- Wajib menyediakan 4 state UI: *loading*, *empty*, *error*, dan *unavailable* ("Data belum tersedia").

### 6.5 Maintainability
- Pemisahan bersih `apps/web`, `services/api`, `services/tiler`, `config/regions`, `infra/`.
- Migrasi skema terversi via Alembic, automated tests (`pytest`, `Vitest`, `Playwright`), quality gate lokal (`scripts/check.ps1`), dan pemisahan environment `local`/`staging`/`production`.

---

## 7. Standar Geospasial, Datum, & Kebijakan Data

Rincian inventaris dataset (`D-01` s.d. `D-27`) dan matriks sumber aktif dikelola di [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md) dan [docs/DATA_SOURCES_MATRIX.md](docs/DATA_SOURCES_MATRIX.md).

### 7.1 Sistem Koordinat & Datum Vertikal
- **Penyimpanan vektor & API GeoJSON:** `EPSG:4326` (presisi 6 desimal ≈ 0,1 m).
- **CRS metrik analisis & raster COG:** **`EPSG:32748` (WGS 84 / UTM Zone 48S)** — dibaca dari konfigurasi `regions.metric_epsg`, tidak di-hardcode (ADR-006).
- **Standarisasi Datum Vertikal (Wajib):** Seluruh permukaan elevasi digital (`GLO-30`, `DEMNAS BIG`) mengacu pada **EGM2008**. Data TMA pos sungai (`D-11`) dan pasang surut (`D-25`) yang menggunakan datum lokal, MSL, atau *Chart Datum (LWS)* **wajib** menyertakan metadata datum dan nilai offset konversi ke `EGM2008` sebelum dibandingkan dengan DEM/model.

### 7.2 Prinsip Penggunaan GEE & Resolusi
- GEE digunakan untuk penyaringan spasial/temporal, prapemrosesan, dan ekspor hasil analisis menjadi COG + manifest JSON ber-checksum SHA-256 (ADR-032, ADR-033); Leafmap digunakan di `notebooks/` untuk QC visual.
- Data olahan pribadi dari proyek pilot lama (`U:\Project\Banjir`, termasuk raster indeks bahaya 30 m dan *lookup matrix*) **tidak digunakan** (ADR-031).
- **Kebijakan Lisensi & *Sunset Gate*:** Kategori proyek saat ini **non-komersial**. Dataset berlisensi non-komersial seperti `MERIT Hydro (CC-BY-NC 4.0)` **wajib diganti** oleh HAND internal berbasis **DEMNAS BIG (±8 m)** sebelum rilis produksi, kontrak pengadaan Pemda, atau penggunaan komersial apa pun.

---

## 8. Arsitektur Teknis & Rancangan Data

Rincian arsitektur logis/fisik dan skema PostGIS lengkap merujuk ke [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_DESIGN.md](DATABASE_DESIGN.md), dan [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md) (ADR-001 s.d. ADR-039):
- **Stack:** Next.js App Router + TypeScript + Tailwind + shadcn/ui + MapLibre GL JS; FastAPI + SQLAlchemy 2 + psycopg 3 + GeoPandas/Rasterio; PostgreSQL 17 + PostGIS 3.5; TiTiler kustom; Celery + Redis + S3-compatible object storage (MVP); Docker Compose.
- **Konvensi API (`/api/v1`):** Respons `{data, meta}`, error RFC 9457 (`application/problem+json`), pagination (`limit` maks. 500), operasi berat `202 + job_id` (ADR-018).
- **Navigasi & UX:** Tema terang (`#FFFFFF` / `#F8FAFC` / `#0F172A` / `#2563EB`, font Inter, `tabular-nums`). Menu operasional aktif: Overview, Map Explorer, Titik Rawan Genangan, Histori Kejadian, Verifikasi Fasilitas, Curah Hujan, Katalog Data, Audit & Admin; menu fase lanjutan (3D Scenario Viewer B/C, Deteksi Satelit per kejadian, Risiko & Paparan indeks, Forecasting, Early Warning) ditandai jujur hingga prasyarat datanya tersedia.

---

## 9. Acceptance Criteria Terukur

### 9.1 Acceptance Criteria Prototype (P0–P5 + CRUD Operasional)
- **Platform & Kualitas:** Stack 3 container (`db`, `api`, `tiler`) + `web` host berjalan sehat (`/health/ready = ready`), migrasi Alembic `up/down` bersih, `scripts/check.ps1` (`ruff`, `mypy`, `pytest`, `eslint`, `tsc`, `vitest`, `next build`) dan smoke test Playwright lulus tanpa error.
- **Kejujuran Data:** 100% angka dan layer bersumber dari database/asset ber-manifest SHA-256 (nol angka hardcoded), nol angka kedalaman/lead time/prediksi, label `Prototype — data non-resmi` aktif pada sumber publik, dan state *"Data belum tersedia"* tampil jujur untuk dataset kosong.
- **Fungsionalitas Inti:** Peta 2D/3D Karawang (batas kabupaten/kecamatan/desa, DAS Citarum, sungai, titik rawan, fasilitas, kejadian banjir, highlight seleksi), review hotspot, CRUD & verifikasi fasilitas (satuan & massal), CRUD & verifikasi kejadian banjir (recompute E2 otomatis), grafik curah hujan per sub-DAS/kecamatan, dan penampil `audit_logs` untuk `admin` berjalan end-to-end.

### 9.2 Acceptance Criteria MVP (`v1-validated` & Production Readiness)
1. **Performa & Keandalan:** Respons API ringan **p95 ≤ 2,0 detik** pada VPS staging; backup & uji restore PostgreSQL + storage terverifikasi terdokumentasi (Milestone R).
2. **Kelengkapan Data Resmi & Lisensi:**
   - Batas administrasi (`D-01`), DAS/sub-DAS resmi (`D-02`), jaringan sungai/irigasi (`D-09`), dan arsip kejadian BPBD (`D-10`) berstatus `Tersedia` & lolos 100% QA.
   - **Zero dataset non-komersial:** `FABDEM (CC-BY-NC-SA 4.0)` dan `MERIT Hydro (CC-BY-NC 4.0)` telah digantikan oleh **DEMNAS resmi BIG (`Float32`, ±8 m)** (`D-03`) beserta HAND internalnya.
   - Minimal **4 dari 5 simpul TMA/outflow kritis** (`D-11`: Jatiluhur, Curug, Walahar, Cibeet, Tanjungpura) terdaftar lengkap dengan metadata datum vertikal `EGM2008` *(atau panel berstatus `unavailable` eksplisit bila belum ada PKS data)*.
3. **Validasi Metodologi SAR & Hotspot (`v1-validated`):**
   - Menggunakan arsip penuh Sentinel-1 & CHIRPS sejak **2017** (mencakup banjir besar 2020–2021) dengan *rolling baseline* dan dual-pol `VV+VH`.
   - Laporan `validation_summary` terhadap kejadian presisi terverifikasi BPBD (`D-10`) terpublikasi dengan target: **Recall ≥ 70%** pada kejadian banjir fluvial/terbuka berdurasi ≥ 24 jam, **Precision ≥ 65%** pada konteks `settlement`/`mixed`, dan **False Positive Rate (FPR) di sawah (`cropland`) ≤ 15%**.
4. **Tata Kelola & Audit:** 100% aksi mutasi tercatat di `audit_logs`, pengujian re-import membuktikan 0% record `manual_override` tertimpa tanpa rekonsiliasi, dan *role matrix* RBAC lulus uji otomatis 401/403/CSRF.

---

## 10. Adaptasi ke Wilayah Lain

Platform bersifat *region-agnostic* pada kode, tetapi penerapan ke kabupaten/kota lain **wajib** melalui penyesuaian konfigurasi wilayah (`regions`), sumber data/instansi, tipologi banjir, simpul infrastruktur hidrolik/tanggul, datum vertikal, *confounder* SAR (termasuk bias urban), dan validasi lokal mengikuti daftar periksa di [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md).

---

## 11. Log Keputusan Pemilik Produk

### Keputusan 16 Desember 2026 (Baseline Pilot Karawang)
1. DAS lokal yang melintasi Karawang di luar DAS Citarum (mis. Cilamaya) disertakan dalam wilayah hidrologis.
2. Buffer wilayah deteksi 2–5 km (ditetapkan `3 km` di `config/regions/karawang.json`).
3. Data olahan pekerjaan sebelumnya (`U:\Project\Banjir`) tidak digunakan; aplikasi `ews-karawang` dibekukan sebagai referensi.
4. Nama repositori: `flood-intelligence`; Git lokal digunakan pada tahap awal (ADR-035).
5. Akun GEE disiapkan pemilik produk; pemrosesan arsip berat melalui notebook Colab + manifest SHA-256 (ADR-033).
6. Sumber publik non-resmi diperbolehkan khusus prototype dengan label jelas dan terkunci `internal` (ADR-035).
7. Prototype dikerjakan lebih dulu sesuai [PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md) (ADR-036) untuk audiens demo internal dan BPBD/instansi.

### Keputusan 25 Desember 2026 (Hasil Audit Lintas Dokumen)
8. **PRD v1.1 Mandiri:** Konsolidasi menjadi `PRD_Flood_Intelligence_Kabupaten_Karawang.md`; `PRD_ADDENDUM_01_KARAWANG.md` diarsipkan (*superseded*).
9. **FR-17 Tingkat B (Opsi A):** HAND dibatasi sebagai indikator konteks fisik E3; Tingkat B berfokus pada *Replay Historis* deteksi satelit & kejadian terverifikasi; skenario luasan berbasis elevasi muka air ditangani pada Tingkat C.
10. **FR-17 Tingkat C (*Engine-Agnostic*):** Kontrak output standar raster/NetCDF $h(t), v(t)$; **SFINCS (HydroMT-SFINCS)** sebagai mesin simulasi utama terotomasi untuk *compound flooding* skala kabupaten + dukungan impor resmi **HEC-RAS 2D** dari BBWS Citarum/konsultan (ADR-037).
11. **Jendela Arsip & Baseline SAR:** Prototype mempertahankan jendela deteksi 3 tahun terakhir dengan baseline musiman memanfaatkan arsip penuh sejak 2017 di GEE (bila komputasi memungkinkan); arsip penuh Sentinel-1 & CHIRPS sejak 2017 (mencakup banjir 2020–2021) menjadi syarat wajib `v1-validated` (ADR-039).
12. **Lisensi Non-Komersial & Preservasi Edit Manual:** Proyek tetap non-komersial hingga serah terima Pemda; *sunset gate* wajib mengganti `MERIT Hydro (CC-BY-NC 4.0)` dengan HAND berbasis **DEMNAS BIG (±8 m)** sebelum rilis produksi/kontrak instansi; seluruh status verifikasi/review & catatan operator (`manual_override`) wajib dilindungi dari penimpaan saat re-import data resmi (ADR-038).

---

## 12. Referensi & Tata Kelola Dokumen

- **Dokumen Pendamping:** [PROTOTYPE_PLAN.md](PROTOTYPE_PLAN.md), [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_DESIGN.md](DATABASE_DESIGN.md), [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md), [docs/DATA_SOURCES_MATRIX.md](docs/DATA_SOURCES_MATRIX.md), [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md), [docs/REGIONAL_ADAPTATION.md](docs/REGIONAL_ADAPTATION.md).
- **Referensi Teknis Utama:** MapLibre GL JS, Next.js, FastAPI, PostgreSQL/PostGIS, TiTiler, Google Earth Engine, Leafmap, Deltares SFINCS & HydroMT-SFINCS, HEC-RAS 2D, HEC-HMS, EPA SWMM.
- **Batasan Dokumen:** PRD ini menetapkan kebutuhan produk dan kriteria penerimaan; dokumen ini tidak menggantikan SOP operasional/peringatan resmi instansi, laporan validasi model, maupun runbook keamanan/deployment. Setiap perubahan ruang lingkup atau metodologi dicatat melalui revisi versi dokumen dan ADR baru.
